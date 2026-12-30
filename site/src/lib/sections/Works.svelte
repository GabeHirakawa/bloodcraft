<script lang="ts">
	import Layer from '#lib/Layer.svelte';

	const works = [
		'Vanilla’s terrain, caves and every kind of structure',
		'The Nether and the End, with portals and the dragon fight',
		'Every animal and monster, up to the warden and the wither',
		'Villagers who work and trade, raids and patrols',
		'Taming, breeding, horses, boats and minecarts',
		'Redstone, pistons, water, lava, fire and weather',
		'Mining, crafting, brewing, enchanting and fishing',
		'Beacons, sculk, trial chambers, elytra and fireworks',
		'Commands, data packs, advancements and scoreboards',
		'Whitelist, bans, RCON and resource packs',
		'Worlds that the official server can open'
	];
	const missing = ['Plugins and mods made for other servers', 'New dimensions from data packs', 'Hardcore mode'];
</script>

<Layer id="works" seed={5} colors={{ ground: '#171615', dark: '#100f0f', light: '#201e1d', ore: '#a5152f', top: '#c9c5c0' }}>
	<h2>What’s in the chest</h2>
	<ul>
		{#each works as thing (thing)}<li>{thing}</li>{/each}
		<li><span>Plugins of its own, and <a href="/plugins" data-sveltekit-reload>a guide to write them</a></span></li>
	</ul>
	<h3>Not yet</h3>
	<ul class="missing">
		{#each missing as thing (thing)}<li>{thing}</li>{/each}
	</ul>
	<p class="soft note">
		It is early. Blood’s cryptography has had no audit, so don’t trust this server with a world you love.
	</p>
</Layer>

<style>
	h2 {
		margin-bottom: 30px;
	}
	h3 {
		margin: 36px 0 14px;
	}
	ul {
		display: grid;
		grid-template-columns: repeat(auto-fill, minmax(min(290px, 100%), 1fr));
		gap: 4px;
		margin: 0;
		padding: 4px;
		background: #050505;
		list-style: none;
	}
	li {
		display: flex;
		align-items: center;
		min-height: 76px;
		padding: 16px 16px 18px;
		background: var(--soil);
		box-shadow: inset 3px 3px #171615, inset -3px -3px #454240;
	}
	.missing li {
		background: #0e0d0d;
		box-shadow: none;
		color: #a8a4a0;
	}
</style>
