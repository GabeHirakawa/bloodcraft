<script lang="ts">
	import { onDestroy } from 'svelte';
	import { Button } from '@ui-sdk/svelte/button';
	import { Collapsible, CollapsiblePanel, CollapsibleTrigger } from '@ui-sdk/svelte/collapsible';
	import { Tabs, TabsList, TabsPanel, TabsTab } from '@ui-sdk/svelte/tabs';
	import Layer from '#lib/Layer.svelte';
	import { caveats, lines, measured, results, source } from '#lib/numbers.ts';

	const worlds = [
		['Flat', './bloodcraft 0.0.0.0:25565'],
		['Vanilla terrain', './bloodcraft 0.0.0.0:25565 --server-jar server.jar --seed 2026'],
		['Survival', './bloodcraft 0.0.0.0:25565 --server-jar server.jar --survival']
	];

	let copied = $state('');
	let timer: ReturnType<typeof setTimeout>;
	onDestroy(() => clearTimeout(timer));

	async function copy(command: string) {
		await navigator.clipboard.writeText(command);
		copied = command;
		clearTimeout(timer);
		timer = setTimeout(() => (copied = ''), 1600);
	}
</script>

<Layer id="run" seed={6} colors={{ ground: '#060606', dark: '#0f0e0e', light: '#141313', top: '#8d8884' }}>
	<div class="intro">
		<h2>Run it</h2>
		<p class="soft">
			The code and how to build it are <a href={source}>on GitHub</a>. It needs 64-bit Linux, or macOS 15 on Apple
			silicon. For vanilla’s terrain it reads the numbers from your own copy of Mojang’s server.jar, and never runs it.
		</p>
	</div>
	<Tabs defaultValue={worlds[0][0]} class="worlds">
		<TabsList aria-label="Kind of world">
			{#each worlds as [name] (name)}<TabsTab value={name}>{name}</TabsTab>{/each}
		</TabsList>
		{#each worlds as [name, command] (name)}
			<TabsPanel value={name}>
				<div class="command">
					<code>{command}</code>
					<Button class="button plain" onclick={() => copy(command)}>{copied === command ? 'Copied' : 'Copy'}</Button>
				</div>
			</TabsPanel>
		{/each}
	</Tabs>
	<p class="then">
		Then add <b>localhost</b> as a server in the game.
	</p>

	<div class="method">
		<h3>How we measured</h3>
		<p class="soft">{measured}. Medians of three rounds of 30 seconds.</p>
		<Collapsible>
			<CollapsibleTrigger>Every number, and what isn’t equal</CollapsibleTrigger>
			<CollapsiblePanel>
				<!-- svelte-ignore a11y_no_noninteractive_tabindex -->
				<div class="table" tabindex="0" role="region" aria-label="All results">
					<table>
						<thead>
							<tr><th scope="col">test</th><th scope="col">Bloodcraft</th><th scope="col">Paper</th><th scope="col">vanilla</th></tr>
						</thead>
						<tbody>
							{#each results as [test, ...values] (test)}
								<tr><th scope="row">{test}</th>{#each values as value, i (i)}<td>{value}</td>{/each}</tr>
							{/each}
						</tbody>
					</table>
				</div>
				<ul class="soft">
					{#each caveats as caveat (caveat)}<li>{caveat}</li>{/each}
				</ul>
			</CollapsiblePanel>
		</Collapsible>
	</div>

	<footer>
		<p class="pixel">You hit bedrock.</p>
		<p class="soft">{lines} lines of Blood, tests included. No garbage collector.</p>
		<p class="ways">
			<a class="button" href={source}>See the code</a>
			<a class="button plain" href="#top">Back to the surface</a>
		</p>
		<p class="soft legal">
			NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT.
		</p>
	</footer>
</Layer>

<style>
	:global(.worlds) {
		margin-top: 32px;
	}
	.command {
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
		flex: 1 1 260px;
		min-width: 0;
		font: 500 16px/1.5 ui-monospace, Menlo, Consolas, monospace;
		overflow-wrap: anywhere;
	}
	.then {
		margin-top: 18px;
	}
	.method {
		margin-top: 72px;
	}
	h3 {
		margin-bottom: 8px;
	}
	.table {
		margin: 8px 0 24px;
		overflow-x: auto;
	}
	table {
		width: 100%;
		min-width: 640px;
		border-collapse: collapse;
	}
	th,
	td {
		padding: 10px 12px 10px 0;
		border-bottom: 1px solid #373432;
		font-weight: 400;
		font-variant-numeric: tabular-nums;
		text-align: left;
	}
	thead th {
		width: 20%;
		color: var(--soft);
	}
	thead th:first-child {
		width: 40%;
	}
	td:nth-child(2) {
		color: var(--blood-light);
	}
	ul {
		display: flex;
		flex-direction: column;
		gap: 8px;
		max-width: 70ch;
		margin: 0;
		padding-left: 20px;
	}
	footer {
		margin-top: 96px;
		text-align: center;
	}
	footer .pixel {
		font-size: 40px;
		line-height: 1;
	}
	footer p + p {
		margin-top: 12px;
	}
	footer .ways {
		display: flex;
		flex-wrap: wrap;
		justify-content: center;
		gap: 12px;
		margin-top: 20px;
	}
	footer .legal {
		margin-top: 40px;
		font-size: 13px;
	}
</style>
