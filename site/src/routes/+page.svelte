<script lang="ts">
	import DepthGauge from '#lib/DepthGauge.svelte';
	import Wordmark from '#lib/Wordmark.svelte';
	import Island from '#lib/island/Island.svelte';
	import Crowd from '#lib/sections/Crowd.svelte';
	import NewLand from '#lib/sections/NewLand.svelte';
	import Run from '#lib/sections/Run.svelte';
	import SameWorld from '#lib/sections/SameWorld.svelte';
	import Sky from '#lib/sections/Sky.svelte';
	import Ticks from '#lib/sections/Ticks.svelte';
	import Works from '#lib/sections/Works.svelte';
	import { source } from '#lib/numbers.ts';

	const title = 'Bloodcraft: a Minecraft server written in Blood';
	const description = 'A Minecraft server written from scratch in Blood. Play with its block rules in your browser.';
	const url = 'https://bloodcraft.dev/';
</script>

<svelte:head>
	<title>{title}</title>
	<meta name="description" content={description} />
	<link rel="canonical" href={url} />
	<meta property="og:type" content="website" />
	<meta property="og:site_name" content="Bloodcraft" />
	<meta property="og:url" content={url} />
	<meta property="og:title" content={title} />
	<meta property="og:description" content={description} />
	<meta property="og:image" content="{url}preview.png" />
	<meta property="og:image:type" content="image/png" />
	<meta property="og:image:width" content="1200" />
	<meta property="og:image:height" content="630" />
	<meta property="og:image:alt" content="Bloodcraft, a Minecraft server written in Blood. A river of blood falls off a floating island." />
	<meta name="twitter:card" content="summary_large_image" />
</svelte:head>

<div class="page">
	<header id="top">
		<Sky />
		<div class="content">
			<nav aria-label="Main">
				<a href="#crowd">Speed</a>
				<a href="#same">Same world</a>
				<a href="#works">What works</a>
				<a href="#run">Run it</a>
				<a href={source}>GitHub</a>
			</nav>
			<h1><Wordmark /></h1>
			<p>
				A Minecraft server written from scratch in <a href="https://blood-lang.org/">Blood</a>. Join it with the normal game.
			</p>
			<Island />
		</div>
	</header>
	<main>
		<Crowd />
		<NewLand />
		<Ticks />
		<SameWorld />
		<Works />
		<Run />
	</main>
	<DepthGauge surface="crowd" />
</div>

<style>
	.page {
		position: relative;
		overflow: clip;
	}
	header {
		position: relative;
		padding-bottom: 118px;
	}
	.content {
		position: relative;
		max-width: 1120px;
		margin: 0 auto;
		padding: 0 24px;
	}
	nav {
		display: flex;
		flex-wrap: wrap;
		justify-content: center;
		gap: 0 30px;
		padding-top: 14px;
	}
	nav a {
		display: inline-flex;
		align-items: center;
		min-height: 44px;
		color: #d6d1cc;
		font: 400 24px/1 var(--pixel);
		text-decoration: none;
	}
	nav a:hover {
		color: #fff;
	}
	.content > p {
		max-width: 42em;
		margin: 6px auto 0;
		font-size: 19px;
		line-height: 1.45;
		text-align: center;
		text-wrap: balance;
	}
	/* The crowd's layer starts right under the players, without a stepped edge. */
	main > :global(#crowd) {
		padding-top: 40px;
	}
	@media (max-width: 560px) {
		nav {
			gap: 0 12px;
		}
		nav a {
			font-size: 18px;
		}
	}
</style>
