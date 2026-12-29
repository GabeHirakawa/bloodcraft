<script lang="ts">
	import { onMount } from 'svelte';
	import { Button } from '@ui-sdk/svelte/button';
	import Layer from '#lib/Layer.svelte';
	import { noise, smoothNoise } from '#lib/noise.ts';
	import { newLand } from '#lib/numbers.ts';
	import { Replay, painted, sharp } from '#lib/paint.svelte.ts';

	const COLUMNS = 28;
	const ROWS = 25;
	const names = ['Bloodcraft', 'Paper, tuned', 'Vanilla'];
	const squares = ['#ee3350', '#e8e4e0', '#8d8884'];
	const texts = ['#ff6b80', '#f2efec', '#bdb8b3'];

	/** Chunks arrive from the middle outward, a little out of order. */
	const order = Array.from({ length: COLUMNS * ROWS }, (_, i) => ({ x: i % COLUMNS, y: Math.floor(i / COLUMNS), i }))
		.map((cell) => ({ ...cell, far: Math.hypot(cell.x - (COLUMNS - 1) / 2, cell.y - (ROWS - 1) / 2) + noise(cell.i, 9) * 1.2 }))
		.sort((a, b) => a.far - b.far);

	const replay = new Replay(4);
	onMount(() => replay.stop);
	const counts = $derived(newLand.map((chunks) => Math.round(chunks * Math.min(1, replay.at / replay.seconds))));

	const map = (server: number) =>
		painted((canvas) => {
			const [c, width] = sharp(canvas);
			const size = width / COLUMNS;
			order.forEach(({ x, y }, i) => {
				const here = i < counts[server];
				c.globalAlpha = here ? 0.55 + 0.45 * smoothNoise(x / 4, y / 4) : 1;
				c.fillStyle = here ? squares[server] : '#4a4744';
				if (here) c.fillRect(x * size + 0.75, y * size + 0.75, size - 1.5, size - 1.5);
				else c.fillRect((x + 0.5) * size - 1, (y + 0.5) * size - 1, 2, 2);
			});
		});
</script>

<Layer id="land" seed={2} colors={{ ground: '#1b1a19', dark: '#161514', light: '#242221', ore: '#7d1a2e', top: '#f2efec' }}>
	<div class="intro">
		<h2>New land, made faster</h2>
		<p class="soft">
			20 players fly apart over hills, caves and villages. Each square is a chunk of 16 by 16 blocks that the server makes and sends
			within one second, so more squares means faster. It is the hardest job a server has, and the one where Bloodcraft’s lead is smallest.
		</p>
	</div>
	<div class="action">
		<Button class="button" onclick={replay.play}>Watch one second</Button>
		<span class="soft">in slow motion, the same for all three</span>
	</div>
	<div class="maps">
		{#each names as name, i (name)}
			<div>
				<!-- svelte-ignore a11y_no_interactive_element_to_noninteractive_role -->
				<canvas style:aspect-ratio="{COLUMNS} / {ROWS}" {@attach map(i)} role="img" aria-label="{name}: {newLand[i]} chunks in one second"></canvas>
				<p>{name} <span class="pixel" style:color={texts[i]}>{counts[i]}</span></p>
				<p class="soft unit">chunks a second</p>
			</div>
		{/each}
	</div>
	<p class="soft note">
		Paper gets one terrain thread per core here, which is not its default. On its default setting it sent 98. Bloodcraft
		and the tuned Paper both kept all four cores busy.
	</p>
</Layer>

<style>
	.maps {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(230px, 100%), 1fr));
		gap: 28px;
	}
	canvas {
		background: #0000004d;
	}
	.maps p {
		display: flex;
		justify-content: space-between;
		align-items: baseline;
		margin-top: 10px;
	}
	.maps .unit {
		justify-content: flex-end;
		margin-top: 0;
		font-size: 15px;
	}
	.maps span {
		font-size: 52px;
	}
</style>
