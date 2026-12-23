<!-- A layer of the ground: a texture, ore at the sides, and a stepped edge that cuts into the layer above. -->
<script lang="ts">
	import type { Snippet } from 'svelte';
	import { EDGE, TILE, stairs, strata } from './strata';

	interface Colors {
		ground: string;
		dark: string;
		light: string;
		ore?: string;
		/** The lit top of the edge. Without it there is no edge. */
		top?: string;
		text?: string;
	}

	let { id, seed, colors, above, children }: { id: string; seed: number; colors: Colors; above?: Snippet; children: Snippet } = $props();

	const stone = $derived(strata(seed));
	const edge = $derived(stairs(seed));
</script>

<section {id} style:background={colors.ground} style:color={colors.text}>
	<svg class="texture" aria-hidden="true" shape-rendering="crispEdges">
		<pattern id="{id}-stone" width={TILE} height={TILE} patternUnits="userSpaceOnUse">
			<path fill={colors.dark} d={stone.dark} />
			<path fill={colors.light} d={stone.light} />
		</pattern>
		<rect width="100%" height="100%" fill="url(#{id}-stone)" />
	</svg>
	{#if colors.ore}
		<svg class="texture ore" aria-hidden="true" shape-rendering="crispEdges">
			<pattern id="{id}-ore" width={TILE} height={TILE} patternUnits="userSpaceOnUse">
				<path fill={colors.ore} d={stone.ore} />
			</pattern>
			<rect width="100%" height="100%" fill="url(#{id}-ore)" />
		</svg>
	{/if}
	{#if colors.top}
		<svg class="edge" aria-hidden="true" shape-rendering="crispEdges">
			<pattern id="{id}-edge" width={EDGE.width} height={EDGE.height} patternUnits="userSpaceOnUse">
				<path fill={colors.ground} d={edge.blocks} />
				<path fill={colors.top} d={edge.tops} />
			</pattern>
			<rect width="100%" height={EDGE.height} fill="url(#{id}-edge)" />
		</svg>
	{/if}
	{@render above?.()}
	<div class="content">{@render children()}</div>
</section>

<style>
	section {
		position: relative;
		padding: 76px 0 128px;
	}
	svg {
		position: absolute;
		left: 0;
		width: 100%;
		pointer-events: none;
	}
	.texture {
		inset: 0;
		height: 100%;
	}
	.edge {
		bottom: 100%;
		height: 64px;
		margin-bottom: -1px;
	}
	/* Ore only shows beside the text. */
	.ore {
		mask: linear-gradient(90deg, #000 calc(50% - 570px), #0000 0 calc(50% + 570px), #000 0);
	}
	.content {
		position: relative;
		max-width: 1120px;
		margin: 0 auto;
		padding: 0 24px;
	}
	@media (max-width: 1200px) {
		.ore {
			display: none;
		}
	}
	@media (max-width: 560px) {
		section {
			padding: 56px 0 112px;
		}
	}
</style>
