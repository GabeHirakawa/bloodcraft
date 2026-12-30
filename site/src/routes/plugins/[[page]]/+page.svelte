<script lang="ts">
	import { asset } from '$app/paths';
	import Layer from '#lib/Layer.svelte';
	import Wordmark from '#lib/Wordmark.svelte';
	import Article from '#lib/docs/Article.svelte';
	import { onGitHub, pages, pathOf } from '#lib/docs/pages.ts';
	import { source } from '#lib/links.ts';

	let { data } = $props();
	const page = $derived(pages[data.at]);
	const next = $derived(pages[data.at + 1]);
	const title = $derived(`${page.name}: Bloodcraft plugins`);
	const url = $derived(`https://bloodcraft.dev${pathOf(page)}`);
</script>

<svelte:head>
	<title>{title}</title>
	<meta name="description" content={page.description} />
	<link rel="canonical" href={url} />
	<meta property="og:type" content="article" />
	<meta property="og:site_name" content="Bloodcraft" />
	<meta property="og:url" content={url} />
	<meta property="og:title" content={title} />
	<meta property="og:description" content={page.description} />
	<meta property="og:image" content="https://bloodcraft.dev/preview.png" />
	<meta name="twitter:card" content="summary_large_image" />
	<script defer src={asset('copy.js')}></script>
</svelte:head>

{#snippet shaft()}
	<ol>
		{#each pages as other, i (other.slug)}
			<li>
				<a href={pathOf(other)} style:background={other.ground} aria-current={i === data.at ? 'page' : undefined}>{other.name}</a>
				{#if i === data.at && data.article.headings.length > 1}
					<ul>
						{#each data.article.headings as { id, text } (id)}<li><a href="#{id}">{text}</a></li>{/each}
					</ul>
				{/if}
			</li>
		{/each}
	</ol>
{/snippet}

<a class="skip" href="#text">Skip to the text</a>
<header>
	<a class="home" href="/" aria-label="Bloodcraft, home"><Wordmark /></a>
	<nav aria-label="Site">
		<a href="/#run">Download</a>
		<a href={source}>GitHub</a>
	</nav>
</header>
<Layer id="guide" seed={data.at + 11} colors={{ ground: '#0f0e0e', dark: '#0b0a0a', light: '#141312', top: page.ground }}>
	<div class="columns">
		<nav class="side" aria-label="Plugin guide">{@render shaft()}</nav>
		<details>
			<summary>Plugin guide</summary>
			<nav aria-label="Plugin guide">{@render shaft()}</nav>
		</details>
		<main id="text">
			<h1>{data.article.title}</h1>
			<Article html={data.article.html} />
			<footer>
				{#if next}<a class="button" href={pathOf(next)}>Next: {next.name}</a>{/if}
				{#if page.file}<a href={onGitHub(page.file)}>This page on GitHub</a>{/if}
			</footer>
		</main>
	</div>
</Layer>

<style>
	header,
	header nav {
		display: flex;
		align-items: center;
		justify-content: space-between;
	}
	header {
		gap: 24px;
		max-width: 1120px;
		margin: 0 auto;
		padding: 14px 24px 72px;
	}
	header nav {
		gap: 26px;
	}
	header nav a {
		display: inline-flex;
		align-items: center;
		min-height: 44px;
		color: #d6d1cc;
		font: 400 24px/1 var(--pixel);
		text-decoration: none;
	}
	header nav a:hover {
		color: #fff;
	}
	.home {
		flex: 0 1 210px;
	}
	.home :global(svg) {
		margin: 0;
	}
	.skip {
		position: absolute;
		left: 24px;
		z-index: 1;
		padding: 10px 16px;
		background: var(--paper);
		color: var(--ink);
	}
	.skip:not(:focus) {
		clip-path: inset(50%);
	}
	:global(#guide) {
		min-height: calc(100svh - 130px);
		padding-top: 48px;
	}
	.columns {
		display: grid;
		grid-template-columns: 236px minmax(0, 1fr);
		gap: 64px;
	}
	main {
		max-width: 760px;
	}
	h1 {
		margin-bottom: 26px;
		font: 400 clamp(50px, 6.4vw, 76px) / 0.86 var(--pixel);
		text-wrap: balance;
	}
	.side {
		position: sticky;
		top: 24px;
		align-self: start;
		max-height: calc(100vh - 48px);
		overflow-y: auto;
	}
	ol,
	ul {
		margin: 0;
		padding: 0;
		list-style: none;
	}
	ol > li > a {
		display: flex;
		align-items: center;
		min-height: 48px;
		padding: 4px 14px 7px;
		box-shadow: inset 0 3px #ffffff1a, inset 0 -3px #00000040;
		color: var(--paper);
		font: 400 24px/1 var(--pixel);
		text-decoration: none;
	}
	ol > li > a:hover {
		box-shadow: inset 0 3px #ffffff40, inset 0 -3px #00000040;
		color: #fff;
	}
	ol > li > a[aria-current] {
		box-shadow: inset 6px 0 var(--blood), inset 0 3px #ffffff1a, inset 0 -3px #00000040;
		padding-left: 20px;
	}
	ul {
		padding: 8px 0 12px 20px;
	}
	ul a {
		display: block;
		padding: 5px 0;
		color: var(--soft);
		font-size: 15px;
		text-decoration: none;
	}
	ul a:hover {
		color: #fff;
	}
	details {
		display: none;
	}
	footer {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		gap: 16px 28px;
		margin-top: 72px;
	}
	@media (max-width: 900px) {
		:global(#guide) {
			padding-top: 24px;
		}
		.columns {
			grid-template-columns: minmax(0, 1fr);
			gap: 36px;
		}
		.side {
			display: none;
		}
		details {
			display: block;
		}
		summary {
			display: flex;
			align-items: center;
			min-height: 48px;
			padding: 4px 16px 7px;
			background: var(--soil);
			font: 400 24px/1 var(--pixel);
			cursor: pointer;
		}
		summary::before {
			content: '+';
			width: 1em;
			color: var(--blood-light);
		}
		details[open] summary::before {
			content: '-';
		}
		ul a {
			padding: 10px 0;
		}
		main {
			max-width: none;
		}
	}
</style>
