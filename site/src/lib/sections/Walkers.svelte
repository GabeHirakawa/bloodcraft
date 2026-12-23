<!-- The surface: grass, and the players who walk on it. -->
<script lang="ts">
	import { noise, smoothNoise } from '#lib/noise.ts';
	import { animated, resize } from '#lib/paint.svelte.ts';

	let { players }: { players: number } = $props();

	const BLOCK = 5;
	const HEIGHT = 40;
	const SHIRTS = ['#ee3350', '#f2efec', '#ff9dab', '#8f1830'];
	const walkers = Array.from({ length: 200 }, (_, i) => ({
		at: noise(i, 1),
		speed: 0.0006 + noise(i, 2) * 0.0009,
		way: noise(i, 3) > 0.5 ? 1 : -1
	}));

	function walk() {
		for (const walker of walkers) {
			walker.at += walker.way * walker.speed;
			if (Math.random() < 0.006 || walker.at < 0 || walker.at > 1) walker.way *= -1;
			walker.at = Math.min(1, Math.max(0, walker.at));
		}
	}

	function draw(canvas: HTMLCanvasElement, seconds: number) {
		if (seconds > 0) walk();
		const width = Math.round(canvas.clientWidth / 3);
		resize(canvas, width, HEIGHT);
		const c = canvas.getContext('2d')!;
		c.clearRect(0, 0, width, HEIGHT);
		const box = (color: string, x: number, y: number, w: number, h: number) => {
			c.fillStyle = color;
			c.fillRect(x, y, w, h);
		};
		const ground = (x: number) => HEIGHT - 6 - Math.floor(smoothNoise(x / 70 + 3, 2) * 3.4) * BLOCK;
		for (let x = 0; x < width; x += BLOCK) {
			const y = ground(x);
			box('#262422', x, y, BLOCK, HEIGHT - y);
			box('#f2efec', x, y, BLOCK, 2);
			for (let i = x; i < x + BLOCK; i++) if (noise(i, 4) > 0.45) box('#b5b0ab', i, y + 2, 1, 1 + Math.floor(noise(i, 6) * 2));
		}
		walkers.slice(0, players).forEach((walker, i) => {
			const x = Math.round(3 + walker.at * (width - 10));
			const step = Math.floor(seconds * 6 + i) % 2;
			const hop = noise(i, 8) > 0.96 && step ? 2 : 0;
			const y = ground(Math.floor((x + 2) / BLOCK) * BLOCK) - hop;
			box('#050505', x - 1, y - 11, 6, 11);
			box('#f2efec', x, y - 10, 4, 3);
			box(SHIRTS[i % SHIRTS.length], x, y - 7, 4, 4);
			box('#8d8884', x, y - 3, 1, 2 + step);
			box('#8d8884', x + 3, y - 3, 1, 3 - step);
		});
	}
</script>

<canvas {@attach animated(draw)} aria-hidden="true"></canvas>

<style>
	canvas {
		position: absolute;
		bottom: 100%;
		height: 120px;
		margin-bottom: -1px;
		image-rendering: pixelated;
	}
</style>
