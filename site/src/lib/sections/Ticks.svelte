<script lang="ts">
	import { onMount } from 'svelte';
	import { prefersReducedMotion } from 'svelte/motion';
	import { Button } from '@ui-sdk/svelte/button';
	import Layer from '#lib/Layer.svelte';
	import { servers, startup, tickRate } from '#lib/numbers.ts';
	import { Replay, animated, sharp } from '#lib/paint.svelte.ts';

	const LAMPS = 20;
	/** The rows start over together after this many seconds. */
	const ROUND = 4;

	const lamps = (rate: number) =>
		animated((canvas, seconds) => {
			const [c, width, height] = sharp(canvas);
			const still = prefersReducedMotion.current;
			const lit = still ? Math.round(rate) : Math.min(LAMPS, Math.floor((seconds % ROUND) * rate) + 1);
			const gap = width / LAMPS;
			const size = Math.min(34, Math.floor(gap - 3));
			const rim = Math.max(2, Math.round(size / 7));
			const y = (height - size) / 2;
			const wire = (color: string, length: number) => {
				c.fillStyle = color;
				c.fillRect(size / 2, height / 2 - 2, length, 4);
			};
			wire('#4a1420', width - gap);
			wire('#ff4a66', Math.max(0, (lit - 1) * gap));
			for (let i = 0; i < LAMPS; i++) {
				const on = i < lit;
				const colors = on ? ['#ee3350', i === lit - 1 ? '#ffffff' : '#ffc2cb', '#ff8a9b'] : ['#262422', '#363331', '#1a1918'];
				colors.forEach((color, inset) => {
					c.fillStyle = color;
					c.fillRect(i * gap + inset * rim, y + inset * rim, size - 2 * inset * rim, size - 2 * inset * rim);
				});
			}
		});

	const LONGEST = Math.max(...startup);
	const bars = ['#ee3350', '#f2efec', '#8d8884'];
	const boot = new Replay(LONGEST + 0.15);
	onMount(() => boot.stop);

	const waits = $derived(
		servers.map((name, i) => {
			const seconds = Math.min(boot.at, startup[i]);
			const text = seconds === startup[i] && seconds < 1 ? `${seconds} s` : `${seconds.toFixed(1)} s`;
			return { name, color: bars[i], width: `${Math.max(0.25, (seconds / LONGEST) * 100)}%`, text };
		})
	);
</script>

<Layer id="ticks" seed={3} colors={{ ground: '#111010', dark: '#0b0a0a', light: '#1a1918', ore: '#a5152f', top: '#8d8884' }}>
	<div class="intro">
		<h2>20 ticks make a second</h2>
		<p class="soft">
			Each lamp is one tick, and a full row is one second in the game. All three start together. When a server can’t keep up,
			the whole world runs in slow motion. Here 100 players fly apart over flat land.
		</p>
	</div>
	<div class="rows">
		{#each servers as name, i (name)}
			<div class="row">
				<span>{name}</span>
				<canvas {@attach lamps(tickRate[i])} aria-hidden="true"></canvas>
				<b>{tickRate[i].toFixed(1)}</b>
			</div>
		{/each}
	</div>
	<p class="soft note">
		Ticks a second, on the right. Flat land suits Bloodcraft: it builds flat chunks directly, and the Java servers run their
		whole terrain generator for them.
	</p>

	<div class="intro start">
		<h2>Up in half a tick</h2>
		<p class="soft">
			From starting the program until players can join a flat world: {startup[0] * 1000} milliseconds. With vanilla’s terrain
			loaded it takes 0.7 seconds.
		</p>
	</div>
	<div class="action">
		<Button class="button" onclick={boot.play}>Start all three</Button>
		<span class="soft">in real time</span>
	</div>
	{#each waits as { name, color, width, text } (name)}
		<div class="row">
			<span>{name}</span>
			<span class="rail"><i style:width style:background={color}></i></span>
			<b>{text}</b>
		</div>
	{/each}
</Layer>

<style>
	.rows {
		margin-top: 34px;
	}
	canvas {
		height: 40px;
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
