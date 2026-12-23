<script lang="ts">
	import { SegmentedControl, SegmentedControlItem } from '@ui-sdk/svelte/segmented-control';
	import Layer from '#lib/Layer.svelte';
	import { crowd, servers } from '#lib/numbers.ts';
	import { painted, sharp } from '#lib/paint.svelte.ts';
	import Walkers from './Walkers.svelte';

	let players = $state('100');
	const cores = $derived(crowd[players]);

	const SPACES = 34;
	/** A face, its lit top and its bottom, for each server. */
	const colors = [
		['#ee3350', '#ff8a9b', '#a5152f'],
		['#e8e4e0', '#ffffff', '#a8a4a0'],
		['#8d8884', '#b5b0ab', '#5d5956']
	];

	/** A row of blocks, each a twentieth of a core. */
	const stack = (server: number) =>
		painted((canvas) => {
			const [c, width, height] = sharp(canvas);
			const size = Math.min(28, Math.floor(width / SPACES));
			const top = height - size + 1;
			c.fillStyle = '#00000040';
			for (let i = 0; i < SPACES; i++) c.fillRect(i * size + 1, top, size - 2, size - 2);
			const [face, light, dark] = colors[server];
			const rim = Math.max(2, Math.round(size / 8));
			const blocks = cores[server] * 20;
			for (let i = 0; i < blocks; i++) {
				const part = Math.max(2, (size - 2) * Math.min(1, blocks - i));
				c.fillStyle = face;
				c.fillRect(i * size + 1, top, part, size - 2);
				c.fillStyle = light;
				c.fillRect(i * size + 1, top, part, rim);
				c.fillStyle = dark;
				c.fillRect(i * size + 1, height - 1 - rim, part, rim);
			}
		});
</script>

<Layer id="crowd" seed={8} colors={{ ground: '#262422', dark: '#1e1c1b', light: '#302d2b', ore: '#a5152f' }}>
	{#snippet above()}<Walkers players={Number(players)} />{/snippet}
	<div class="intro">
		<h2>{players} players, {(cores[0] * 100).toFixed(0)}% of a core</h2>
		<p class="soft">
			Everyone up there walks in sight of everyone else, so every step goes out to every player. All three servers kept a full
			20 ticks a second.
		</p>
	</div>
	<div class="sizes">
		<span id="players">Players</span>
		<SegmentedControl aria-labelledby="players" bind:value={players}>
			{#each Object.keys(crowd) as size (size)}
				<SegmentedControlItem value={size}>{size}</SegmentedControlItem>
			{/each}
		</SegmentedControl>
	</div>
	{#each servers as name, i (name)}
		<div class="row">
			<span>{name}</span>
			<canvas {@attach stack(i)} aria-hidden="true"></canvas>
			<b>{cores[i].toFixed(3)}</b>
		</div>
	{/each}
	<p class="key">Each block is a twentieth of a cpu core.</p>
	<p class="soft note">
		Not yet an even fight. Mobs, weather and plant growth were off for all three, but the Java servers also check every move
		against blocks, let players push each other and keep the Nether and the End running. The measured Bloodcraft did none of
		that. We are measuring again with all three doing the same work.
	</p>
</Layer>

<style>
	.sizes {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 6px 14px;
		margin: 32px 0 22px;
	}
	canvas {
		height: 28px;
	}
	.key {
		margin-top: 14px;
	}
</style>
