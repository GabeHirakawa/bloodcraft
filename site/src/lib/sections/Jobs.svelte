<script lang="ts">
	import { onMount } from 'svelte';
	import { Button } from '@ui-sdk/svelte/button';
	import { Tabs, TabsList, TabsPanel, TabsTab } from '@ui-sdk/svelte/tabs';
	import Layer from '#lib/Layer.svelte';
	import { jobs, servers, startup } from '#lib/numbers.ts';
	import { Replay } from '#lib/paint.svelte.ts';

	const bars = ['#ee3350', '#f2efec', '#8d8884'];
	const most = Math.max(...jobs.flatMap((job) => job.cores));

	const LONGEST = Math.max(...startup);
	const boot = new Replay(LONGEST + 0.15);
	onMount(() => boot.stop);

	const waits = $derived(
		servers.map((name, i) => {
			const seconds = Math.min(boot.at, startup[i]);
			const text = seconds === startup[i] && seconds < 1 ? `${seconds} s` : `${seconds.toFixed(1)} s`;
			return { name, color: bars[i], share: seconds / LONGEST, text };
		})
	);
</script>

{#snippet line(name: string, color: string, share: number, text: string)}
	<div class="row">
		<span>{name}</span>
		<span class="rail"><i style:width="{Math.max(0.25, share * 100)}%" style:background={color}></i></span>
		<b>{text}</b>
	</div>
{/snippet}

<Layer id="jobs" seed={3} colors={{ ground: '#111010', dark: '#0b0a0a', light: '#1a1918', ore: '#a5152f', top: '#8d8884' }}>
	<div class="intro">
		<h2>Now add the rest of the game</h2>
		<p class="soft">
			Mobs, weather and loading land come on top of the players. The bars show how many cpu cores each server keeps busy, and
			shorter is better. All three still kept 20 ticks a second.
		</p>
	</div>
	<Tabs defaultValue={jobs[0].name} class="jobs">
		<TabsList aria-label="Kind of work">
			{#each jobs as { name } (name)}<TabsTab value={name}>{name}</TabsTab>{/each}
		</TabsList>
		{#each jobs as { name, what, cores } (name)}
			<TabsPanel value={name}>
				<div class="bars">
					{#each servers as server, i (server)}
						{@render line(server, bars[i], cores[i] / most, cores[i].toFixed(3))}
					{/each}
				</div>
				<p class="soft note">{what}</p>
			</TabsPanel>
		{/each}
	</Tabs>

	<div class="intro start">
		<h2>Up in less than a tick</h2>
		<p class="soft">
			Players can join a flat world {startup[0] * 1000} milliseconds after the program starts, and a tick is 50. With vanilla’s
			terrain loaded it takes 0.6 to 0.8 seconds.
		</p>
	</div>
	<div class="action">
		<Button class="button" onclick={boot.play}>Start all three</Button>
		<span class="soft">in real time</span>
	</div>
	{#each waits as { name, color, share, text } (name)}
		{@render line(name, color, share, text)}
	{/each}
</Layer>

<style>
	:global(.jobs) {
		margin-top: 32px;
	}
	.bars {
		margin-top: 18px;
	}
	.start {
		margin-top: 96px;
	}
	.rail {
		display: block;
		height: 24px;
		background: #00000059;
	}
	.rail i {
		display: block;
		height: 100%;
	}
</style>
