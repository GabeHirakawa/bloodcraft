<!-- A red dusk with a square sun and far hills, dithered. -->
<script lang="ts">
	import { noise, smoothNoise } from '#lib/noise.ts';
	import { painted, resize } from '#lib/paint.svelte.ts';

	const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
	const GRAYS = [[10, 10, 10], [34, 33, 32], [72, 69, 66], [120, 115, 110]];
	const SUN = [150, 26, 48];
	const HALO = [90, 18, 32];
	const DUSK = [74, 15, 28];
	const STAR = [214, 209, 204];

	function draw(canvas: HTMLCanvasElement) {
		const width = Math.round(canvas.clientWidth / 3);
		const height = Math.round(canvas.clientHeight / 3);
		if (!resize(canvas, width, height)) return;
		const c = canvas.getContext('2d')!;
		const image = c.createImageData(width, height);
		const sun = Math.min(96, width * 0.42);
		const sunX = width / 2 + Math.min(width * 0.27, 130);
		const sunY = height * 0.36;
		const hill = (x: number, wide: number, offset: number, tall: number) =>
			Math.floor(smoothNoise(Math.floor(x / 5) / wide + offset, 1) * tall) * 5;

		function pixel(x: number, y: number, threshold: number, far: number, near: number): number[] {
			const slope = (top: number, crest: number, face: number) => {
				const light = (y - top < 2 ? crest : face) * (1 - (y - top) / (height * 0.3));
				return GRAYS[Math.max(0, Math.min(3, Math.floor(light + threshold)))];
			};
			if (y >= near) return slope(near, 1.6, 0.75);
			if (y >= far) return slope(far, 1.1, 0.4);
			const away = Math.max(Math.abs(x - sunX), Math.abs(y - sunY));
			if (away < sun / 2) return 0.62 - (0.45 * (y - sunY + sun / 2)) / sun > threshold ? SUN : GRAYS[0];
			if (away < sun * 1.1 && (1 - (away - sun / 2) / (sun * 0.6)) * 0.16 > threshold) return HALO;
			if ((y / height - 0.45) * 0.7 > threshold) return DUSK;
			// No stars behind the island.
			const beside = Math.abs(x - width / 2) > Math.min(width * 0.4, 125);
			return beside && y < height / 2 && noise(x, y + 50) > 0.998 ? STAR : GRAYS[0];
		}

		for (let x = 0; x < width; x++) {
			const far = height * 0.72 - hill(x, 9, 3, 11);
			const near = height * 0.85 - hill(x, 6, 40, 8);
			for (let y = 0; y < height; y++) {
				const threshold = (BAYER[(y & 3) * 4 + (x & 3)] + 0.5) / 16;
				image.data.set([...pixel(x, y, threshold, far, near), 255], (y * width + x) * 4);
			}
		}
		c.putImageData(image, 0, 0);
	}
</script>

<canvas {@attach painted(draw)} aria-hidden="true"></canvas>

<style>
	canvas {
		position: absolute;
		inset: 0;
		height: 100%;
		image-rendering: pixelated;
	}
</style>
