import type { Attachment } from 'svelte/attachments';
import { prefersReducedMotion } from 'svelte/motion';

type Draw = (canvas: HTMLCanvasElement, seconds: number) => void;

/** Redraws a canvas when its size, or anything reactive that `draw` reads, changes. */
export function painted(draw: Draw): Attachment<HTMLCanvasElement> {
	return (canvas) => {
		const paint = () => canvas.clientWidth > 0 && draw(canvas, 0);
		$effect(() => void paint());
		const sizes = new ResizeObserver(paint);
		sizes.observe(canvas);
		return () => sizes.disconnect();
	};
}

/** Like `painted`, and also 20 times a second while it can be seen, unless the visitor wants less motion. */
export function animated(draw: Draw): Attachment<HTMLCanvasElement> {
	return (canvas) => {
		let seconds = 0;
		let seen = false;
		const paint = () => canvas.clientWidth > 0 && draw(canvas, seconds);
		$effect(() => void paint());
		const sizes = new ResizeObserver(paint);
		sizes.observe(canvas);
		const sight = new IntersectionObserver(([entry]) => (seen = entry.isIntersecting));
		sight.observe(canvas);
		$effect(() => {
			if (prefersReducedMotion.current) return;
			const timer = setInterval(() => {
				if (!seen || document.hidden) return;
				seconds += 0.05;
				paint();
			}, 50);
			return () => clearInterval(timer);
		});
		return () => {
			sizes.disconnect();
			sight.disconnect();
		};
	};
}

/** Sizes a canvas for sharp lines and clears it. One unit is one CSS pixel. */
export function sharp(canvas: HTMLCanvasElement): [CanvasRenderingContext2D, number, number] {
	const density = Math.min(2, devicePixelRatio || 1);
	const { clientWidth: width, clientHeight: height } = canvas;
	resize(canvas, Math.round(width * density), Math.round(height * density));
	const c = canvas.getContext('2d')!;
	c.setTransform(density, 0, 0, density, 0, 0);
	c.clearRect(0, 0, width, height);
	return [c, width, height];
}

/** Setting a canvas's size clears it, even to the same size. Returns whether it changed. */
export function resize(canvas: HTMLCanvasElement, width: number, height: number): boolean {
	if (canvas.width === width && canvas.height === height) return false;
	canvas.width = width;
	canvas.height = height;
	return true;
}

/** Runs from 0 to `seconds` in real time when played, and rests at the end. */
export class Replay {
	at = $state(Infinity);
	#frame = 0;

	constructor(readonly seconds: number) {}

	play = () => {
		cancelAnimationFrame(this.#frame);
		if (prefersReducedMotion.current) return;
		const start = performance.now();
		const go = (now: number) => {
			const at = Math.max(0, (now - start) / 1000);
			this.at = at < this.seconds ? at : Infinity;
			if (at < this.seconds) this.#frame = requestAnimationFrame(go);
		};
		go(start);
	};

	stop = () => cancelAnimationFrame(this.#frame);
}
