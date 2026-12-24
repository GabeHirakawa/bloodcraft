<!-- The world at the top of the page, with the hotbar under it. -->
<script lang="ts">
	import { Button } from '@ui-sdk/svelte/button';
	import { Game } from './game.svelte';
	import { asset } from '$app/paths';
	import { tools } from './tools';

	const game = new Game();
	const tool = $derived(tools[game.tool]);
	const cost = $derived(game.cost === null ? null : game.cost < 0.01 ? 'under 0.01' : game.cost.toFixed(2));
</script>

<div class="world">
	<img src={asset('island.png')} alt="" width="1000" height="860" fetchpriority="high" class={{ hidden: game.state === 'ready' }} />
	<!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_interactive_element_to_noninteractive_role -->
	<canvas
		{@attach game.start}
		class={{ hidden: game.state !== 'ready' }}
		tabindex={game.state === 'broken' ? -1 : 0}
		role="application"
		aria-label="A block world you can play with. Arrow keys turn it, Enter uses the tool on the block in the middle, 1 to 8 pick a tool."
	></canvas>
</div>

<div class="hotbar" role="group" aria-label="Tools">
	{#each tools as { name, light, red, gray }, i (name)}
		<button type="button" title={name} aria-label={name} aria-pressed={i === game.tool} onclick={() => game.choose(i)}>
			<svg aria-hidden="true" viewBox="0 0 8 8" shape-rendering="crispEdges">
				<path fill="#f2efec" d={light} />
				<path fill="#ff4a66" d={red} />
				<path fill="#8d8884" d={gray} />
			</svg>
		</button>
	{/each}
</div>
<p class="hint"><b>{tool.name}.</b> {tool.hint}</p>

<div class="actions">
	<Button class="button" onclick={game.act} disabled={game.state === 'broken'}>{game.blown ? 'New island' : 'Blow the dam'}</Button>
	<a class="button plain" href="#run">Run the server</a>
</div>
<p class="proof">
	{#if game.state === 'broken'}
		This browser can’t run the world, so here is a picture of it.
	{:else if game.state === 'loading' || cost === null}
		Loading the server’s own block rules…
	{:else}
		Not a video. These are the server’s own block rules, the same Blood code, running in your browser. A tick takes {cost} ms here.
	{/if}
</p>

<style>
	.world {
		position: relative;
		left: 50%;
		width: min(740px, 100% + 48px);
		aspect-ratio: 1000 / 860;
		margin: -22px 0 -34px;
		transform: translateX(-50%);
	}
	.world > * {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		image-rendering: pixelated;
	}
	img {
		pointer-events: none;
	}
	canvas {
		touch-action: pan-y;
		cursor: grab;
		user-select: none;
		-webkit-user-select: none;
		-webkit-tap-highlight-color: transparent;
	}
	.hidden {
		opacity: 0;
	}

	.hotbar {
		position: relative;
		display: grid;
		grid-template-columns: repeat(8, minmax(0, 56px));
		gap: 4px;
		width: max-content;
		max-width: 100%;
		margin: 0 auto;
		padding: 4px;
		background: #050505;
		box-shadow: 0 0 0 3px #6a6561;
	}
	.hotbar button {
		appearance: none;
		display: grid;
		place-items: center;
		width: 100%;
		height: 52px;
		padding: 0;
		border: 0;
		background: #2b2927;
		box-shadow: inset 3px 3px #171615, inset -3px -3px #4c4845;
		cursor: pointer;
	}
	.hotbar button:hover {
		background: #3a3735;
	}
	.hotbar button[aria-pressed='true'] {
		z-index: 1;
		outline: 4px solid #fff;
		outline-offset: 0;
	}
	.hotbar button:focus-visible {
		z-index: 2;
		outline: 4px solid var(--blood-light);
	}
	.hotbar svg {
		width: 28px;
		height: 28px;
	}

	.hint,
	.proof {
		margin: 14px auto 0;
		text-align: center;
		text-wrap: balance;
	}
	.hint {
		min-height: 54px;
		max-width: 34em;
	}
	.actions {
		display: flex;
		flex-wrap: wrap;
		justify-content: center;
		gap: 12px;
		margin-top: 8px;
	}
	.proof {
		min-height: 72px;
		max-width: 39em;
		margin-top: 18px;
		color: #d6d1cc;
		font-size: 15px;
	}

	@media (max-width: 560px) {
		.world {
			margin: -4px 0 -14px;
		}
		.hotbar {
			grid-template-columns: repeat(8, minmax(0, 1fr));
			gap: 2px;
			width: 100%;
			padding: 2px;
		}
		.hotbar button {
			height: 46px;
		}
		.hotbar svg {
			width: 24px;
			height: 24px;
		}
	}
</style>
