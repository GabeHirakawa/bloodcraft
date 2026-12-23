import { noise, smoothNoise } from '#lib/noise.ts';
import { CELLS, Kind, SIZE, TALL, kindOf, look, names, sides, steps, type Cell, type KindName } from './blocks';

/** What pkg/island/exports.blood offers. A list goes in as where it is in memory and its length. */
interface Rules {
	memory: WebAssembly.Memory;
	__wasm_call_ctors?(): void;
	blood_alloc(size: number, align: number): number;
	blood_free(at: number): void;
	island_new(seed: number): bigint;
	island_close(island: bigint): void;
	island_state(text: number, length: number): number;
	island_block(state: number): number;
	island_look(state: number): number;
	island_set(island: bigint, x: number, y: number, z: number, state: number, quiet: number): void;
	island_place(island: bigint, x: number, y: number, z: number, face: number, yaw: number, pitch: number, item: number, length: number): number;
	island_use(island: bigint, x: number, y: number, z: number, face: number, lights: number): number;
	island_dig(island: bigint, x: number, y: number, z: number): number;
	island_tick(island: bigint): number;
	island_blocks(island: bigint, out: number, length: number): void;
	island_loose(island: bigint, out: number, length: number): number;
	island_blasts(island: bigint, out: number, length: number): number;
}

const GROUND = 20;
const LAKE = [21, 30];
// Far more sand and TNT than the island holds.
const MOST_LOOSE = 4000;
const MOST_BLASTS = 100;

/** The island. It builds the land, and Bloodcraft's own rules, compiled from Blood, do the rest. */
export class World {
	/** Ticks since it was built, and the milliseconds that they took. */
	age = 0;
	spent = 0;
	/** The lever that blows the dam. */
	readonly lever: Cell = [27, GROUND + 1, 39];

	readonly #charge = [-7, -6, -5].flatMap((a) => [-2, -3].map((b): Cell => [this.lever[0] + a, this.lever[1] + b, this.lever[2]]));
	#rules: Rules;
	#island: bigint | null = null;
	#version = -1;
	#cells: number;
	#loose: number;
	#blasts: number;
	#states = new Map<string, number>();
	#looks = new Map<number, number>([[0, 0]]);
	#kinds = new Map<number, number>();
	#id = {} as Record<KindName, number>;

	constructor(module: WebAssembly.Module, seed: number) {
		const rules = new WebAssembly.Instance(module, {}).exports as unknown as Rules;
		this.#rules = rules;
		rules.__wasm_call_ctors?.();
		this.#cells = this.#allocate(CELLS * 2);
		this.#loose = this.#allocate(MOST_LOOSE * 20);
		this.#blasts = this.#allocate(MOST_BLASTS * 12);
		for (const name of Object.keys(Kind) as KindName[]) {
			this.#id[name] = this.#state(names[name]);
			this.#kinds.set(rules.island_block(this.#id[name]), Kind[name]);
		}
		this.#learnFacings();
		this.build(seed);
	}

	/** Lets one tick of the game pass. Returns whether a block changed. */
	tick(): boolean {
		const start = performance.now();
		const version = this.#rules.island_tick(this.#island!);
		this.spent += performance.now() - start;
		this.age++;
		if (version === this.#version) return false;
		this.#version = version;
		this.#read();
		return true;
	}

	/** How much TNT in the dam still waits for the lever. */
	get charge(): number {
		return this.#charge.filter((cell) => kindOf(this.at(...cell)) === Kind.tnt).length;
	}

	/** How the block there looks. Air is 0. */
	at(x: number, y: number, z: number): number {
		if (x < 0 || y < 0 || z < 0 || x >= SIZE || z >= SIZE || y >= TALL) return 0;
		return this.lookOf(this.states()[(y * SIZE + z) * SIZE + x]);
	}

	/** All blocks as of the last read: x, then z, then y. */
	states(): Uint16Array {
		return new Uint16Array(this.#rules.memory.buffer, this.#cells, CELLS);
	}

	lookOf(state: number): number {
		let seen = this.#looks.get(state);
		if (seen === undefined) {
			const told = this.#rules.island_look(state);
			const kind = (told & 255) === 2 ? Kind.fluid : (this.#kinds.get(this.#rules.island_block(state)) ?? Kind.stone);
			const strength = kind === Kind.fluid || kind === Kind.wire ? (told >>> 8) & 255 : told >>> 24;
			seen = look(kind, strength, 1);
			this.#looks.set(state, seen);
		}
		return seen;
	}

	/** Lit TNT and falling blocks, five numbers each: x, y, z, fuse, state. */
	loose(): Float32Array {
		const count = this.#rules.island_loose(this.#island!, this.#loose, MOST_LOOSE * 5);
		return new Float32Array(this.#rules.memory.buffer, this.#loose, count * 5);
	}

	/** Where something blew up since the last call. */
	blasts(): Cell[] {
		const count = this.#rules.island_blasts(this.#island!, this.#blasts, MOST_BLASTS * 3);
		const all = new Float32Array(this.#rules.memory.buffer, this.#blasts, count * 3);
		return Array.from({ length: count }, (_, i) => [all[i * 3], all[i * 3 + 1], all[i * 3 + 2]]);
	}

	dig([x, y, z]: Cell) {
		this.#rules.island_dig(this.#island!, x, y, z);
		this.#read();
	}

	/** Clicks on a block with an empty hand, or with flint and steel. */
	use([x, y, z]: Cell, face: number, lights = false) {
		this.#rules.island_use(this.#island!, x, y, z, face, lights ? 1 : 0);
		this.#read();
	}

	/** Uses an item on a block's side, by someone who looks that way. */
	place([x, y, z]: Cell, face: number, item: string, yaw: number) {
		if (item === 'water') {
			// The server leaves buckets to the game loop, so the page pours by itself.
			const [a, b, c] = steps[face];
			const to: Cell = [x + a, y + b, z + c];
			const there = kindOf(this.at(...to));
			if (there && there !== Kind.fluid && there !== Kind.wire) return;
			this.#put(...to, this.#id.fluid, true);
		} else {
			this.#withText(item, (at, length) => this.#rules.island_place(this.#island!, x, y, z, face, yaw, 30, at, length));
		}
		this.#read();
	}

	/** Makes new land. */
	build(seed: number) {
		if (this.#island !== null) this.#rules.island_close(this.#island);
		this.#island = this.#rules.island_new(seed);
		this.age = 0;
		this.spent = 0;
		this.#version = -1;
		this.#plantTrees(this.#shapeLand(seed), seed);
		this.#buildClock();
		this.#chargeDam();
		this.#read();
	}

	/** Returns where the grass has room for trees. */
	#shapeLand(seed: number): Cell[] {
		const { fluid, sand, grass, dirt, stone } = this.#id;
		const offset = seed * 31.7;
		const room: Cell[] = [];
		for (let z = 0; z < SIZE; z++) {
			for (let x = 0; x < SIZE; x++) {
				const middle = Math.hypot(x - 23.5, z - 23.5);
				const edge = 17.5 + smoothNoise(x / 5 + offset, z / 5) * 5.5;
				if (middle > edge) continue;
				const lake = Math.hypot(x - LAKE[0], z - LAKE[1]);
				const clock = Math.max(Math.abs(x - 31), Math.abs(z - 22));
				// Flat around the lake, the river's way out and the clock. Hills rise from there.
				const free = Math.min(lake - 8.2, Math.abs(x - LAKE[0]) < 7 && z > LAKE[1] ? 0 : 9, clock - 4);
				const hill = smoothNoise(x / 6.5 + offset, z / 6.5 + 9) * 17 - 5;
				const rise = Math.min(1, Math.max(0, free / 6)) * Math.min(1, Math.max(0, (40 - z) / 12));
				const top = Math.max(GROUND, GROUND + Math.round(hill * rise));
				const under = Math.pow(1 - middle / edge, 0.62) * 13 + smoothNoise(x / 2.6 + offset, z / 2.6 + 40) * 4.5;
				const bottom = Math.max(1, Math.round(GROUND - 2 - under));
				const depth = lake < 4.6 ? 4 : lake < 6.6 ? 3 : 0;
				for (let y = bottom; y <= top; y++) {
					if (depth && y > GROUND - depth) this.#put(x, y, z, fluid);
					else if (y === top) this.#put(x, y, z, lake < 7.9 && z < 36 ? sand : grass);
					else this.#put(x, y, z, y > top - 3 && y > bottom ? dirt : stone);
				}
				if (free > 1.5 && !depth && middle < edge - 2) room.push([x, top, z]);
			}
		}
		return room;
	}

	#plantTrees(room: Cell[], seed: number) {
		const order = (p: Cell) => noise(p[0] + seed * 7, p[2]);
		const trees: Cell[] = [];
		for (const spot of room.sort((a, b) => order(a) - order(b))) {
			const [x, ground, z] = spot;
			if (trees.length >= 7) break;
			if (z > 33 || trees.some((t) => Math.hypot(t[0] - x, t[2] - z) < 5)) continue;
			trees.push(spot);
			const tall = 4 + Math.floor(noise(x, z + 3) * 2);
			for (let y = ground + tall - 2; y <= ground + tall + 1; y++) {
				const reach = y > ground + tall - 1 ? 1 : 2;
				for (let a = -reach; a <= reach; a++) {
					for (let b = -reach; b <= reach; b++) {
						const corner = Math.abs(a) === reach && Math.abs(b) === reach;
						if (corner && (reach === 2 || y === ground + tall + 1)) continue;
						this.#put(x + a, y, z + b, this.#id.leaves);
					}
				}
			}
			for (let y = 1; y <= tall; y++) this.#put(x, ground + y, z, this.#id.log);
		}
	}

	/** Four repeaters in a ring that chase one pulse, with a lamp under each corner. */
	#buildClock() {
		const [x, z] = [30, 21];
		const repeater = (a: number, b: number, facing: string) =>
			this.#put(x + a, GROUND + 1, z + b, this.#state(`repeater[facing=${facing},delay=4]`), true);
		for (const [a, b] of [[0, 0], [2, 0], [2, 2], [0, 2]]) {
			this.#put(x + a, GROUND, z + b, this.#id.lamp);
			this.#put(x + a, GROUND + 1, z + b, this.#id.wire, true);
		}
		repeater(1, 0, 'west');
		repeater(2, 1, 'north');
		repeater(1, 2, 'east');
		repeater(0, 1, 'south');
		// Power for six ticks starts the pulse.
		this.#put(x, GROUND + 2, z, this.#id.source, true);
		for (let i = 0; i < 6; i++) this.#rules.island_tick(this.#island!);
		this.#put(x, GROUND + 2, z, 0, true);
	}

	/** TNT in the dam, and a line of redstone from there to the lever. */
	#chargeDam() {
		const [x, z] = [this.lever[0] - 6, this.lever[2]];
		for (const cell of this.#charge) this.#put(...cell, this.#id.tnt);
		for (let a = 0; a < 6; a++) {
			this.#put(x + a, GROUND, z, this.#id.stone);
			this.#put(x + a, GROUND + 1, z, this.#id.wire, true);
		}
		this.#put(x - 1, GROUND, z, this.#id.stone);
		this.#put(x + 6, GROUND, z, this.#id.stone);
		this.#put(...this.lever, this.#id.lever, true);
	}

	/** Levers and repeaters are the only blocks whose side matters. */
	#learnFacings() {
		for (const facing of sides.slice(2)) {
			const side = sides.indexOf(facing);
			for (const powered of [false, true]) {
				for (const [face, toward] of [['floor', 1], ['wall', side], ['ceiling', 0]] as const) {
					this.#looks.set(this.#state(`lever[face=${face},facing=${facing},powered=${powered}]`), look(Kind.lever, +powered, toward));
				}
				for (const delay of [1, 2, 3, 4]) {
					for (const locked of [false, true]) {
						const state = this.#state(`repeater[facing=${facing},delay=${delay},powered=${powered},locked=${locked}]`);
						this.#looks.set(state, look(Kind.repeater, +powered, side));
					}
				}
			}
		}
	}

	#put(x: number, y: number, z: number, state: number, reacts = false) {
		this.#rules.island_set(this.#island!, x, y, z, state, reacts ? 0 : 1);
	}

	#read() {
		this.#rules.island_blocks(this.#island!, this.#cells, CELLS);
	}

	#state(name: string): number {
		let state = this.#states.get(name);
		if (state === undefined) {
			state = this.#withText(name, (at, length) => this.#rules.island_state(at, length));
			this.#states.set(name, state);
		}
		return state;
	}

	/** Lends the rules a name from the game, such as `tnt`. */
	#withText<T>(name: string, use: (at: number, length: number) => T): T {
		const bytes = new TextEncoder().encode(`minecraft:${name}`);
		const at = this.#allocate(bytes.length);
		new Uint8Array(this.#rules.memory.buffer).set(bytes, at);
		const result = use(at, bytes.length);
		this.#rules.blood_free(at);
		return result;
	}

	#allocate(size: number): number {
		return this.#rules.blood_alloc(size, 16) >>> 0;
	}
}

