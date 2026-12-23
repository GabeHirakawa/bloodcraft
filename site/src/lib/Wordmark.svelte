<script lang="ts">
	import { wordmark } from './wordmark';

	const { undersides, faces, shine, lines } = wordmark();
</script>

<svg role="img" aria-label="Bloodcraft" viewBox="0 0 690 108" shape-rendering="crispEdges">
	<path fill="#4a0a18" d={undersides} />
	{#each faces as [tone, path] (tone)}
		<path fill={tone} d={path} />
	{/each}
	<path fill="#fff" opacity=".55" d={shine} />
	<path fill="none" stroke="#4a0a18" stroke-opacity=".35" d={lines} />
</svg>

<style>
	svg {
		display: block;
		width: min(660px, 100%);
		height: auto;
		margin: 10px auto 0;
	}
</style>
