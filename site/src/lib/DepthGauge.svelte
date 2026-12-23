<!-- How deep the reader is. The sky starts at 120, the surface is 64 and bedrock is -64, as in the game. -->
<script lang="ts">
	const [SKY, SURFACE, BEDROCK] = [120, 64, -64];

	let { surface }: { surface: string } = $props();
	let gauge: HTMLElement;
	let depth = $state(SKY);

	function measure() {
		const page = gauge.parentElement!;
		if (!page.clientWidth) return;
		const top = page.getBoundingClientRect().top;
		const ground = document.getElementById(surface)!.getBoundingClientRect().top - top;
		const here = gauge.getBoundingClientRect().top - top;
		const below = (here - ground) / Math.max(1, page.clientHeight - ground - gauge.offsetHeight);
		const y = here < ground ? SKY - ((SKY - SURFACE) * here) / ground : SURFACE - (SURFACE - BEDROCK) * below;
		depth = Math.max(BEDROCK, Math.round(y));
	}
</script>

<svelte:window onscroll={measure} onresize={measure} />

<div class="gauge" aria-hidden="true"><p bind:this={gauge}>Y {depth}</p></div>

<style>
	.gauge {
		position: absolute;
		top: 0;
		right: 20px;
		bottom: 0;
		pointer-events: none;
	}
	p {
		position: sticky;
		top: 44vh;
		padding: 6px 10px 8px;
		background: #050505cc;
		color: #fff;
		font: 400 26px/1 var(--pixel);
	}
	@media (max-width: 1320px) {
		.gauge {
			display: none;
		}
	}
</style>
