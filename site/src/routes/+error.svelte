<script lang="ts">
	import { page } from '$app/state';
	import Wordmark from '#lib/Wordmark.svelte';
</script>

<svelte:head><title>{page.status}: Bloodcraft</title></svelte:head>

<main>
	<a href="/"><Wordmark /></a>
	<h1 class="pixel">{page.status === 404 ? 'This chunk was never generated.' : 'Something broke.'}</h1>
	<p><a class="button" href="/">Back to spawn</a></p>
</main>

<style>
	main {
		display: grid;
		align-content: center;
		gap: 32px;
		min-height: 100svh;
		padding: 24px;
		text-align: center;
	}
	h1 {
		font-size: clamp(40px, 7vw, 72px);
		font-weight: 400;
		text-wrap: balance;
	}
</style>
