<script lang="ts">
	import Layer from '#lib/Layer.svelte';
	import { comparisons, scenarios, tests } from '#lib/numbers.ts';
	import { painted, sharp } from '#lib/paint.svelte.ts';

	/** One square for each answer. Those that differ stay empty. */
	const grid = (same: number, of: number) =>
		painted((canvas) => {
			const size = of < 10 ? 26 : 12;
			const columns = Math.floor(canvas.clientWidth / size);
			canvas.style.height = `${Math.ceil(of / columns) * size}px`;
			const [c] = sharp(canvas);
			c.fillStyle = c.strokeStyle = '#0a0a0a';
			c.lineWidth = 1.5;
			for (let i = 0; i < of; i++) {
				const x = (i % columns) * size;
				const y = Math.floor(i / columns) * size;
				if (i < same) c.fillRect(x, y, size - 3, size - 3);
				else c.strokeRect(x + 0.75, y + 0.75, size - 4.5, size - 4.5);
			}
		});
</script>

<Layer id="same" seed={4} colors={{ ground: '#ee3350', dark: '#d62a46', light: '#f8506a', ore: '#ff9dab', top: '#ff8a9b', text: '#0a0a0a' }}>
	<div class="intro">
		<h2>Same seed, same world</h2>
		<p>
			We ask Mojang’s own server the same question and compare. Each square is one answer. Filled squares match. Empty ones
			don’t, and we show those too.
		</p>
	</div>
	<div class="grids">
		{#each comparisons as { same, of, what } (what)}
			<div>
				<p class="pixel">{same} <small>of {of}</small></p>
				<!-- svelte-ignore a11y_no_interactive_element_to_noninteractive_role -->
				<canvas {@attach grid(same, of)} role="img" aria-label="{same} of {of} the same"></canvas>
				<p>{what}</p>
			</div>
		{/each}
	</div>
	<div class="intro counts">
		<p><span class="pixel">{scenarios}</span><br />things players do, from chat to brewing, played by test players on both servers</p>
		<p><span class="pixel">{tests}</span><br />tests in Blood, run on every change</p>
	</div>
</Layer>

<style>
	.grids {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(270px, 100%), 1fr));
		gap: 44px 48px;
		margin-top: 44px;
	}
	.grids .pixel {
		font-size: 66px;
	}
	small {
		font-size: 34px;
	}
	canvas {
		height: 150px;
		margin: 8px 0 12px;
	}
	.counts {
		align-items: start;
		margin-top: 64px;
	}
	.counts .pixel {
		font-size: 84px;
	}
</style>
