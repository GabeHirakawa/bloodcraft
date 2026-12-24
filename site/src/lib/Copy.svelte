<!-- Text to take along, such as an address or a command, with a button that copies it. -->
<script lang="ts">
	import { onDestroy } from 'svelte';
	import { Button } from '@ui-sdk/svelte/button';

	let { text, main = false }: { text: string; /** The thing to do on the page, so in red. */ main?: boolean } = $props();

	let code: HTMLElement;
	let label = $state('Copy');
	let timer: ReturnType<typeof setTimeout>;
	onDestroy(() => clearTimeout(timer));

	async function copy() {
		try {
			await navigator.clipboard.writeText(text);
			label = 'Copied';
		} catch {
			// The browser forbids it, so select the text for the reader to copy.
			getSelection()?.selectAllChildren(code);
			label = 'Selected';
		}
		clearTimeout(timer);
		timer = setTimeout(() => (label = 'Copy'), 1600);
	}
</script>

<div class="copy">
	<code bind:this={code}>{text}</code>
	<Button class={main ? 'button' : 'button plain'} aria-label="{label} {text}" onclick={copy}>{label}</Button>
</div>

<style>
	.copy {
		display: flex;
		flex-wrap: wrap;
		align-items: center;
		justify-content: space-between;
		gap: 12px 20px;
		margin-top: 6px;
		padding: 16px 16px 16px 22px;
		background: var(--soil);
	}
	code {
		flex: 1 1 220px;
		min-width: 0;
		font: 500 16px/1.5 ui-monospace, Menlo, Consolas, monospace;
		overflow-wrap: anywhere;
	}
</style>
