<script lang="ts">
	import { Collapsible, CollapsiblePanel, CollapsibleTrigger } from '@ui-sdk/svelte/collapsible';
	import { Tabs, TabsList, TabsPanel, TabsTab } from '@ui-sdk/svelte/tabs';
	import Copy from '#lib/Copy.svelte';
	import Layer from '#lib/Layer.svelte';
	import { latest, source, version } from '#lib/links.ts';
	import { caveats, lines, measured, results } from '#lib/numbers.ts';

	const download = `curl -fL -o bloodcraft ${latest}/bloodcraft-linux-$(uname -m) && chmod +x bloodcraft`;
	const worlds = [
		['Flat', './bloodcraft 0.0.0.0:25565'],
		['Vanilla terrain', './bloodcraft 0.0.0.0:25565 --server-jar server.jar --seed 2026'],
		['Survival', './bloodcraft 0.0.0.0:25565 --server-jar server.jar --survival']
	];
</script>

<Layer id="run" seed={6} colors={{ ground: '#060606', dark: '#0f0e0e', light: '#141313', top: '#8d8884' }}>
	<div class="intro">
		<h2>Run your own</h2>
		<p class="soft">
			One file of about 11 MB for Linux, and no Java. A new one comes out after changes pass the tests, and these links
			always give you the newest.
		</p>
	</div>
	<p class="action">
		<a class="button" href="{latest}/bloodcraft-linux-x86_64">Linux x86-64</a>
		<a class="button" href="{latest}/bloodcraft-linux-aarch64">Linux arm64</a>
		<a href="{latest}/SHA256SUMS">Checksums</a>
		<a href="{source}/releases">All builds</a>
	</p>
	<p class="soft needs">
		Needs Debian 12, Ubuntu 24.04 or another Linux with glibc 2.36 or later, the package <b>ca-certificates</b>, and a processor
		with AVX2 (most since 2013) or ARMv8.2. On a Mac, <a href={source}>build it from the code</a>.
	</p>

	<h3>Or in a terminal</h3>
	<Copy text={download} />
	<p class="then soft">
		This picks the right file for your machine. If you used a button instead, rename the file to <b>bloodcraft</b> and
		run <b>chmod +x bloodcraft</b>.
	</p>

	<h3>Then start it</h3>
	<Tabs defaultValue={worlds[0][0]}>
		<TabsList aria-label="Kind of world">
			{#each worlds as [name] (name)}<TabsTab value={name}>{name}</TabsTab>{/each}
		</TabsList>
		{#each worlds as [name, command] (name)}
			<TabsPanel value={name}><Copy text={command} /></TabsPanel>
		{/each}
	</Tabs>
	<p class="then soft">
		Add <b>localhost</b> as a server in Minecraft {version}. For vanilla’s terrain, put
		<a href="https://www.minecraft.net/download/server">Mojang’s server.jar</a> of the same version next to it. Bloodcraft
		only reads the numbers in it, and never runs it.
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
	.needs {
		max-width: 70ch;
	}
	b {
		white-space: nowrap;
	}
	.needs + h3,
	.then + h3 {
		margin-top: 40px;
	}
	.then {
		max-width: 70ch;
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
