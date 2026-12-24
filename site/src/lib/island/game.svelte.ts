import { prefersReducedMotion } from 'svelte/motion';
import { resize } from '#lib/paint.svelte.ts';
import { Kind, kindOf } from './blocks';
import { asset } from '$app/paths';
import { tools } from './tools';
import { View } from './view';
import { World } from './world';

const TICK = 0.05;
/** Farther than any chunk, so that all of the land shows. */
const ALL = 99;
/** If nobody touches the island, the dam blows by itself after this many ticks. */
const SHOW_AFTER = 140;

/** The island on the page: time, what visitors do to it, and what the text around it says. */
export class Game {
	state: 'loading' | 'ready' | 'broken' = $state('loading');
	tool = $state(0);
	blown = $state(false);
	/** Milliseconds that a tick takes here, on average. */
	cost: number | null = $state(null);

	#world!: World;
	#view!: View;
	#canvas!: HTMLCanvasElement;
	#seed = 1;
	#grown = 0;
	#touched = false;
	/** Someone pressed the button before the island was ready. */
	#eager = false;
	#ticks = 0;

	#frame = 0;
	#clock = 0;
	#debt = 0;
	#skip = false;
	/** Seconds since the last touch, and the turn that a drag left. */
	#still = 0;
	#spin = 0;
	#held = false;

	/** Attach this to the canvas. */
	start = (canvas: HTMLCanvasElement) => {
		this.#canvas = canvas;
		const gone = new AbortController();
		this.#open(gone.signal).catch((error) => {
			if (gone.signal.aborted) return;
			console.warn('The island cannot run here:', error);
			this.state = 'broken';
		});
		return () => {
			gone.abort();
			cancelAnimationFrame(this.#frame);
		};
	};

	/** Pulls the lever, or makes a new island once the dam is gone. */
	act = () => {
		this.#touched = true;
		if (this.state !== 'ready') this.#eager = true;
		else if (this.blown) this.#renew();
		else this.#blow();
	};

	choose = (tool: number) => {
		this.#touched = true;
		this.tool = tool;
	};

	async #open(signal: AbortSignal) {
		this.#view = new View(this.#canvas);
		const module = await WebAssembly.compileStreaming(fetch(asset('rules.wasm'), { signal }));
		signal.throwIfAborted();
		this.#world = new World(module, this.#seed);
		this.#grown = this.#calm ? ALL : 0;
		this.#view.load(this.#world, this.#grown);
		// A tap can come before the first frame, and needs the right shape to find its block.
		this.#fit(this.#canvas.getBoundingClientRect().width);
		this.#listen(signal);
		this.#run();
	}

	get #calm() {
		return prefersReducedMotion.current;
	}

	#run() {
		this.state = 'ready';
		this.#clock = performance.now();
		const next = (now: number) => {
			this.#frame = requestAnimationFrame(next);
			this.#pass(now);
		};
		this.#frame = requestAnimationFrame(next);
		if (this.#eager) this.act();
		this.#eager = false;
	}

	#pass(now: number) {
		const passed = Math.min(0.15, Math.max(0, (now - this.#clock) / 1000));
		this.#clock = now;
		const box = this.#canvas.getBoundingClientRect();
		if (!box.width || box.bottom < 0 || box.top > innerHeight) return;
		const cleared = this.#fit(box.width);

		let changed = false;
		for (this.#debt += passed; this.#debt >= TICK; this.#debt -= TICK) changed = this.#tick() || changed;
		if (this.#grown < 6) {
			this.#grown += passed * 3.4;
			changed = true;
		}
		if (changed) this.#view.load(this.#world, this.#grown);

		this.#still += passed;
		if (!this.#held) {
			this.#view.yaw += this.#spin;
			this.#spin *= 0.92;
			if (!this.#calm && this.#still > 12) this.#view.yaw += passed * 0.05;
		}
		// Half of the frames are enough, except while someone turns it.
		this.#skip = !this.#skip && !this.#held && !cleared;
		if (!this.#skip) this.#view.draw(this.#world, this.#calm ? 0 : now / 1000);
	}

	/** Returns whether the size changed, which empties the canvas. */
	#fit(shown: number): boolean {
		const width = Math.round(Math.min(480, Math.max(300, shown / 2)));
		return resize(this.#canvas, width, Math.round(width * 0.86));
	}

	#tick(): boolean {
		const world = this.#world;
		const changed = world.tick();
		const blasts = world.blasts();
		for (const blast of blasts) this.#view.explode(blast, blasts.length > 10 ? 16 : 50, this.#calm);
		this.#view.step(world);
		if (!this.#touched && !this.#calm && ++this.#ticks === SHOW_AFTER) this.#blow();
		if (world.age % 20 === 0) this.cost = world.spent / world.age;
		return changed;
	}

	#blow() {
		if (kindOf(this.#world.at(...this.#world.lever)) === Kind.lever) this.#world.use(this.#world.lever, 1);
		this.blown = true;
	}

	#renew() {
		this.#world.build(++this.#seed);
		this.#grown = this.#calm ? ALL : 0;
		this.#view.clearSparks();
		this.#view.load(this.#world, this.#grown);
		this.blown = false;
	}

	/** Uses the tool on whatever is there. Levers and TNT react to a tap by themselves. */
	#tap(x: number, y: number) {
		const [world, view] = [this.#world, this.#view];
		const hit = view.hit(world, x, y);
		if (!hit) return;
		const { item } = tools[this.tool];
		const { charge } = world;
		if (hit.kind === Kind.lever) {
			world.use(hit.cell, hit.face);
			if (world.charge < charge) this.blown = true;
		} else if (hit.kind === Kind.tnt && item !== 'tnt') {
			world.use(hit.cell, hit.face, true);
			if (world.charge < charge) this.blown = true;
		} else if (item) {
			world.place(hit.cell, hit.face, item, 180 - (view.yaw * 180) / Math.PI);
		} else if (hit.kind !== Kind.fluid) {
			world.dig(hit.cell);
			view.crumble(hit.cell, hit.kind);
		}
		view.load(world, this.#grown);
		view.pick = null;
	}

	#touch() {
		this.#touched = true;
		this.#still = 0;
		this.#spin = 0;
	}

	#listen(signal: AbortSignal) {
		const canvas = this.#canvas;
		const on = <K extends keyof HTMLElementEventMap>(name: K, react: (event: HTMLElementEventMap[K]) => void) =>
			canvas.addEventListener(name, react, { signal });
		const where = (event: PointerEvent): [number, number] => {
			const box = canvas.getBoundingClientRect();
			return [(event.clientX - box.left) / box.width, (event.clientY - box.top) / box.height];
		};
		let last: PointerEvent | null = null;
		let moved = 0;

		on('pointerdown', (event) => {
			if (event.button > 0 || last) return;
			last = event;
			moved = 0;
			this.#touch();
			// Touch does this by itself.
			if (event.pointerType !== 'touch') canvas.setPointerCapture(event.pointerId);
		});
		on('pointermove', (event) => {
			if (!last) {
				if (event.pointerType !== 'mouse') return;
				this.#view.pick = this.#view.hit(this.#world, ...where(event));
				canvas.style.cursor = this.#view.pick ? 'pointer' : 'grab';
				return;
			}
			if (event.pointerId !== last.pointerId) return;
			const [dx, dy] = [event.clientX - last.clientX, event.clientY - last.clientY];
			last = event;
			moved += Math.abs(dx) + Math.abs(dy);
			if (moved <= 6) return;
			this.#held = true;
			this.#still = 0;
			this.#spin = -dx * 0.0012;
			this.#view.pick = null;
			canvas.style.cursor = 'grabbing';
			// A finger that moves up or down scrolls the page.
			this.#view.turn(-dx * 0.007, event.pointerType === 'mouse' ? dy * 0.005 : 0);
		});
		const release = (event: PointerEvent) => {
			if (event.pointerId !== last?.pointerId) return;
			last = null;
			this.#held = false;
			canvas.style.cursor = 'grab';
			if (event.type === 'pointerup' && moved <= 6) this.#tap(...where(event));
		};
		on('pointerup', release);
		on('pointercancel', release);
		on('pointerleave', () => {
			if (!last) this.#view.pick = null;
		});

		on('keydown', (event) => {
			if (event.ctrlKey || event.metaKey || event.altKey) return;
			const number = Number(event.key);
			if (event.key === 'ArrowLeft') this.#view.turn(-0.12, 0);
			else if (event.key === 'ArrowRight') this.#view.turn(0.12, 0);
			else if (event.key === 'ArrowUp') this.#view.turn(0, 0.08);
			else if (event.key === 'ArrowDown') this.#view.turn(0, -0.08);
			else if (event.key === 'Enter' || event.key === ' ') this.#tap(0.5, 0.5);
			else if (number >= 1 && number <= tools.length) this.tool = number - 1;
			else return;
			event.preventDefault();
			this.#touch();
			this.#view.pick = this.#view.hit(this.#world, 0.5, 0.5);
		});
		on('blur', () => (this.#view.pick = null));

		canvas.addEventListener('webglcontextlost', (event) => {
			event.preventDefault();
			cancelAnimationFrame(this.#frame);
			this.state = 'loading';
		}, { signal });
		canvas.addEventListener('webglcontextrestored', () => {
			const { yaw, pitch } = this.#view;
			this.#view = new View(canvas);
			this.#view.yaw = yaw;
			this.#view.pitch = pitch;
			this.#view.load(this.#world, ALL);
			this.#run();
		}, { signal });
	}
}
