import { noise } from '#lib/noise.ts';
import { CELLS, Kind, SIZE, TALL, isWhole, kindOf, shape, steps, type Cell } from './blocks';
import { cubeFragment, cubeVertex, landFragment, landVertex } from './shaders';
import type { World } from './world';

type Vector = [number, number, number];

const dot = (a: Vector, b: Vector) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a: Vector, b: Vector): Vector => [
	a[1] * b[2] - a[2] * b[1],
	a[2] * b[0] - a[0] * b[2],
	a[0] * b[1] - a[1] * b[0]
];
const unit = (v: Vector) => v.map((n) => n / Math.hypot(...v)) as Vector;

/** Column by column, as WebGL wants them. */
function multiply(a: Float32Array, b: Float32Array): Float32Array<ArrayBuffer> {
	const out = new Float32Array(16);
	for (let c = 0; c < 4; c++)
		for (let r = 0; r < 4; r++) for (let k = 0; k < 4; k++) out[c * 4 + r] += a[k * 4 + r] * b[c * 4 + k];
	return out;
}

const SUN = unit([-0.55, 0.95, 0.42]);
const MIDDLE: Vector = [23.5, 18, 24];
const DISTANCE = 65;
const MOST_SPARKS = 420;
const RED_KINDS: number[] = [Kind.fluid, Kind.tnt, Kind.leaves, Kind.wire, Kind.lamp, Kind.source];

interface Spark {
	at: Vector;
	speed: Vector;
	size: number;
	red: boolean;
	ticks: number;
}

export interface Hit {
	cell: Cell;
	face: number;
	kind: number;
}

/** Draws the world with WebGL 2, and finds the block under a point. */
export class View {
	yaw = 0.42;
	pitch = 0.47;
	pick: Hit | null = null;

	#gl: WebGL2RenderingContext;
	#land: WebGLProgram;
	#cube: WebGLProgram;
	#landShape: WebGLVertexArrayObject;
	#cubeShape: WebGLVertexArrayObject;
	#cubes: WebGLBuffer;
	#texture: WebGLTexture;
	#at: Record<string, WebGLUniformLocation | null> = {};
	#looks = new Uint32Array(CELLS);

	#eye: Vector = [0, 0, 0];
	#axes: [Vector, Vector, Vector] = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
	#scale = [1, 1];
	#projection = new Float32Array(16);
	#back = new Float32Array(16);

	/** Where it flashes: x, y, z and how bright. */
	#flashes: number[][] = [];
	#sparks: Spark[] = [];
	#shake = 0;

	constructor(readonly canvas: HTMLCanvasElement) {
		const gl = canvas.getContext('webgl2', { antialias: false, powerPreference: 'low-power' });
		if (!gl) throw new Error('This browser has no WebGL 2');
		this.#gl = gl;
		this.#land = this.#program(landVertex, landFragment);
		this.#cube = this.#program(cubeVertex, cubeFragment);
		for (const name of ['cells', 'back', 'proj', 'eye', 'sun', 'res', 'time', 'pick', 'boom'])
			this.#at[name] = gl.getUniformLocation(this.#land, name);
		for (const name of ['proj', 'sun']) this.#at[`cube ${name}`] = gl.getUniformLocation(this.#cube, name);

		this.#landShape = gl.createVertexArray();
		gl.bindVertexArray(this.#landShape);
		gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
		gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
		this.#attribute(this.#land, 'p', 2, 0, 0, 0);

		this.#cubeShape = gl.createVertexArray();
		gl.bindVertexArray(this.#cubeShape);
		gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
		gl.bufferData(gl.ARRAY_BUFFER, unitCube(), gl.STATIC_DRAW);
		this.#attribute(this.#cube, 'v', 3, 24, 0, 0);
		this.#attribute(this.#cube, 'normal', 3, 24, 12, 0);
		this.#cubes = gl.createBuffer();
		gl.bindBuffer(gl.ARRAY_BUFFER, this.#cubes);
		this.#attribute(this.#cube, 'a', 4, 28, 0, 1);
		this.#attribute(this.#cube, 'b', 3, 28, 16, 1);

		this.#texture = gl.createTexture();
		gl.bindTexture(gl.TEXTURE_3D, this.#texture);
		for (const filter of [gl.TEXTURE_MIN_FILTER, gl.TEXTURE_MAG_FILTER]) gl.texParameteri(gl.TEXTURE_3D, filter, gl.NEAREST);
		gl.texStorage3D(gl.TEXTURE_3D, 1, gl.RGBA8UI, SIZE, TALL, SIZE);
	}

	/** Takes over the blocks. `grown` is how far from the middle the land shows, in chunks of 8. */
	load(world: World, grown: number) {
		const gl = this.#gl;
		const states = world.states();
		for (let z = 0; z < SIZE; z++) {
			for (let x = 0; x < SIZE; x++) {
				const [a, b] = [x >> 3, z >> 3];
				const shows = Math.hypot(a - 2.5, b - 2.5) + noise(a, b + 5) * 0.8 < grown;
				for (let y = 0; y < TALL; y++)
					this.#looks[(z * TALL + y) * SIZE + x] = shows ? world.lookOf(states[(y * SIZE + z) * SIZE + x]) : 0;
			}
		}
		const bytes = new Uint8Array(this.#looks.buffer);
		gl.bindTexture(gl.TEXTURE_3D, this.#texture);
		gl.texSubImage3D(gl.TEXTURE_3D, 0, 0, 0, 0, SIZE, TALL, SIZE, gl.RGBA_INTEGER, gl.UNSIGNED_BYTE, bytes);
	}

	turn(yaw: number, pitch: number) {
		this.yaw += yaw;
		this.pitch = Math.min(1.35, Math.max(0.12, this.pitch + pitch));
	}

	/** The first block under a point of the canvas, from 0 to 1 each way. */
	hit(world: World, px: number, py: number): Hit | null {
		this.#aim();
		const [right, up, toward] = this.#axes;
		const a = (px * 2 - 1) / this.#scale[0];
		const b = (1 - py * 2) / this.#scale[1];
		const eye = this.#eye;
		const way = unit([0, 1, 2].map((i) => right[i] * a + up[i] * b - toward[i]) as Vector).map((n) => n || 1e-6);
		const limits = [SIZE, TALL, SIZE];
		const faceOf = (axis: number) => [way[0] > 0 ? 4 : 5, way[1] > 0 ? 0 : 1, way[2] > 0 ? 2 : 3][axis];
		let start = 0;
		let end = Infinity;
		let axis = 1;
		for (let i = 0; i < 3; i++) {
			const one = -eye[i] / way[i];
			const other = (limits[i] - eye[i]) / way[i];
			if (Math.min(one, other) > start) {
				start = Math.min(one, other);
				axis = i;
			}
			end = Math.min(end, Math.max(one, other));
		}
		if (start >= end) return null;
		const cell = eye.map((v, i) => Math.floor(v + way[i] * (start + 1e-4))) as Cell;
		const next = cell.map((v, i) => (v + (way[i] > 0 ? 1 : 0) - eye[i]) / way[i]);
		while (cell.every((v, i) => v >= 0 && v < limits[i])) {
			const block = world.at(...cell);
			if (block) {
				const box = shape(block, world.at(cell[0], cell[1] + 1, cell[2]));
				if (!box) return { cell, face: faceOf(axis), kind: kindOf(block) };
				let enter = -Infinity;
				let leave = Infinity;
				let through = 1;
				for (let i = 0; i < 3; i++) {
					const one = (cell[i] + box[i] - eye[i]) / way[i];
					const other = (cell[i] + box[i + 3] - eye[i]) / way[i];
					if (Math.min(one, other) > enter) {
						enter = Math.min(one, other);
						through = i;
					}
					leave = Math.min(leave, Math.max(one, other));
				}
				if (enter <= leave) return { cell, face: faceOf(through), kind: kindOf(block) };
			}
			axis = next[0] < next[1] && next[0] < next[2] ? 0 : next[1] < next[2] ? 1 : 2;
			next[axis] += Math.abs(1 / way[axis]);
			cell[axis] += Math.sign(way[axis]);
		}
		return null;
	}

	/** A blast. When `calm`, only a weak flash. */
	explode([x, y, z]: Cell, sparks: number, calm: boolean) {
		this.#flashes.push([x, y + 0.5, z, calm ? 0.5 : 2.2]);
		if (calm) return;
		this.#shake = Math.min(1.2, this.#shake + 0.6);
		this.#burst([x, y + 0.5, z], sparks, 0.6, () => Math.random() < 0.4);
	}

	/** The crumbs of a block that was dug. */
	crumble([x, y, z]: Cell, kind: number) {
		this.#burst([x + 0.5, y + 0.5, z + 0.5], 10, 0.16, () => RED_KINDS.includes(kind));
	}

	clearSparks() {
		this.#sparks = [];
		this.#flashes = [];
	}

	/** Moves sparks and fades flashes by one tick. */
	step(world: World) {
		for (const flash of this.#flashes) flash[3] *= 0.8;
		this.#flashes = this.#flashes.filter((flash) => flash[3] > 0.04);
		this.#shake = this.#shake > 0.02 ? this.#shake * 0.82 : 0;
		for (const spark of this.#sparks) {
			spark.ticks--;
			spark.speed[1] -= 0.035;
			for (let i = 0; i < 3; i++) {
				const to = [...spark.at] as Vector;
				to[i] += spark.speed[i];
				if (!isWhole(kindOf(world.at(Math.floor(to[0]), Math.floor(to[1]), Math.floor(to[2]))))) {
					spark.at = to;
					continue;
				}
				spark.speed[i] *= -0.25;
				if (i === 1) {
					spark.speed[0] *= 0.7;
					spark.speed[2] *= 0.7;
				}
			}
		}
		this.#sparks = this.#sparks.filter((spark) => spark.ticks > 0 && spark.at[1] > -4);
	}

	draw(world: World, seconds: number) {
		const gl = this.#gl;
		const { width, height } = this.canvas;
		this.#aim();
		gl.viewport(0, 0, width, height);
		gl.clearColor(0, 0, 0, 0);
		gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
		gl.enable(gl.DEPTH_TEST);
		gl.depthFunc(gl.LEQUAL);

		gl.useProgram(this.#land);
		gl.bindVertexArray(this.#landShape);
		gl.bindTexture(gl.TEXTURE_3D, this.#texture);
		gl.uniform1i(this.#at.cells, 0);
		gl.uniformMatrix4fv(this.#at.back, false, this.#back);
		gl.uniformMatrix4fv(this.#at.proj, false, this.#projection);
		gl.uniform3fv(this.#at.eye, this.#eye);
		gl.uniform3fv(this.#at.sun, SUN);
		gl.uniform2f(this.#at.res, width, height);
		gl.uniform1f(this.#at.time, seconds % 600);
		gl.uniform4i(this.#at.pick, ...(this.pick?.cell ?? ([0, 0, 0] as Cell)), this.pick ? 1 : 0);
		const flashes = new Float32Array(16);
		this.#flashes.slice(-4).forEach((flash, i) => flashes.set(flash, i * 4));
		gl.uniform4fv(this.#at.boom, flashes);
		gl.drawArrays(gl.TRIANGLES, 0, 3);

		const cubes = this.#looseCubes(world);
		if (!cubes.length) return;
		gl.useProgram(this.#cube);
		gl.bindVertexArray(this.#cubeShape);
		gl.bindBuffer(gl.ARRAY_BUFFER, this.#cubes);
		gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(cubes), gl.DYNAMIC_DRAW);
		gl.uniformMatrix4fv(this.#at['cube proj'], false, this.#projection);
		gl.uniform3fv(this.#at['cube sun'], SUN);
		gl.drawArraysInstanced(gl.TRIANGLES, 0, 36, cubes.length / 7);
	}

	#looseCubes(world: World): number[] {
		const cubes: number[] = [];
		const loose = world.loose();
		for (let i = 0; i < loose.length; i += 5) {
			const [x, y, z, fuse] = loose.subarray(i, i + 4);
			if (fuse < 0) {
				cubes.push(x, y + 0.5, z, 0.98, 1.05, 0, 0);
				continue;
			}
			// Lit TNT blinks, faster near the end, and swells just before.
			const white = fuse < 20 ? fuse % 4 < 2 : fuse % 10 < 5;
			const size = fuse < 10 ? 1 + (10 - fuse) * 0.03 : 0.98;
			cubes.push(x, y + 0.5, z, size, white ? 1.2 : 0.62, white ? 0 : 1, white ? 1 : 0);
		}
		for (const spark of this.#sparks) cubes.push(...spark.at, spark.size, 0.95, spark.red ? 1 : 0, 0.5);
		return cubes;
	}

	#burst([x, y, z]: Vector, count: number, power: number, red: () => boolean) {
		const near = () => (Math.random() - 0.5) * 0.8;
		const big = power > 0.3;
		for (let i = 0; i < count && this.#sparks.length < MOST_SPARKS; i++) {
			const angle = Math.random() * 2 * Math.PI;
			const out = Math.random() * power;
			this.#sparks.push({
				at: [x + near(), y + near(), z + near()],
				speed: [Math.cos(angle) * out, (0.4 + Math.random()) * power, Math.sin(angle) * out],
				size: big ? 0.16 + Math.random() * 0.3 : 0.14,
				red: red(),
				ticks: big ? 26 + Math.random() * 26 : 14 + Math.random() * 8
			});
		}
	}

	/** Works out the camera from the angles and the canvas. */
	#aim() {
		const { width, height } = this.canvas;
		const flat = Math.cos(this.pitch);
		const toward: Vector = [Math.sin(this.yaw) * flat, Math.sin(this.pitch), Math.cos(this.yaw) * flat];
		const right = unit(cross([0, 1, 0], toward));
		const up = cross(toward, right);
		const shaken = () => (Math.random() - 0.5) * this.#shake;
		const eye = toward.map((v, i) => MIDDLE[i] + v * DISTANCE + shaken()) as Vector;
		const zoom = Math.min(1, width / height / 1.05) / Math.tan(0.34);
		const [sx, sy] = [(zoom * height) / width, zoom];
		const [near, far] = [8, 140];
		// prettier-ignore
		const view = new Float32Array([
			right[0], up[0], toward[0], 0,
			right[1], up[1], toward[1], 0,
			right[2], up[2], toward[2], 0,
			-dot(right, eye), -dot(up, eye), -dot(toward, eye), 1
		]);
		// prettier-ignore
		const lens = new Float32Array([
			sx, 0, 0, 0,
			0, sy, 0, 0,
			0, 0, (far + near) / (near - far), -1,
			0, 0, (2 * far * near) / (near - far), 0
		]);
		this.#projection = multiply(lens, view);
		this.#eye = eye;
		this.#axes = [right, up, toward];
		this.#scale = [sx, sy];
		// The way back, from a point of the screen to one that lies 100 blocks away.
		for (let i = 0; i < 3; i++) {
			this.#back[i] = (right[i] * 100) / sx;
			this.#back[4 + i] = (up[i] * 100) / sy;
			this.#back[12 + i] = eye[i] - toward[i] * 100;
		}
		this.#back[15] = 1;
	}

	#program(vertex: string, fragment: string): WebGLProgram {
		const gl = this.#gl;
		const program = gl.createProgram();
		for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]] as const) {
			const shader = gl.createShader(type);
			// Null when the context is lost, which the page hears about by itself.
			if (!shader) continue;
			gl.shaderSource(shader, source);
			gl.compileShader(shader);
			if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS) && !gl.isContextLost())
				throw new Error(gl.getShaderInfoLog(shader) ?? 'A shader did not compile');
			gl.attachShader(program, shader);
		}
		gl.linkProgram(program);
		return program;
	}

	#attribute(program: WebGLProgram, name: string, size: number, stride: number, offset: number, divisor: number) {
		const gl = this.#gl;
		const at = gl.getAttribLocation(program, name);
		if (at < 0) return;
		gl.enableVertexAttribArray(at);
		gl.vertexAttribPointer(at, size, gl.FLOAT, false, stride, offset);
		gl.vertexAttribDivisor(at, divisor);
	}
}

/** Two triangles for each side, every corner with the side's normal. */
function unitCube(): Float32Array<ArrayBuffer> {
	const corners = [[-0.5, -0.5], [0.5, -0.5], [0.5, 0.5], [-0.5, -0.5], [0.5, 0.5], [-0.5, 0.5]];
	const all = steps.flatMap((normal) => {
		const axis = normal.findIndex(Boolean);
		return corners.flatMap(([a, b]) => {
			const corner = [0, 0, 0];
			corner[axis] = normal[axis] / 2;
			corner[(axis + 1) % 3] = a;
			corner[(axis + 2) % 3] = b;
			return [...corner, ...normal];
		});
	});
	return new Float32Array(all);
}
