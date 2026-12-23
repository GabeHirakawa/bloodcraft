export interface Tool {
	name: string;
	/** What it places. Without one it digs. */
	item?: string;
	hint: string;
	/** The light, red and gray pixels of its 8 by 8 picture. */
	light?: string;
	red?: string;
	gray?: string;
}

export const tools: Tool[] = [
	{
		name: 'Dig',
		hint: 'Tap a block to dig it, drag to turn the island.',
		light: 'M1 0h5v1h1v5h-1v-3h-1v-1h-1v-1h-3z',
		gray: 'M4 3h1v1h-1v1h-1v1h-1v1h-1v1h-1v-1h1v-1h1v-1h1v-1h1z'
	},
	{
		name: 'Stone',
		item: 'stone',
		hint: 'Tap to build with it.',
		light: 'M0 0h3v3h-3zM4 0h4v3h-4zM0 4h5v3h-5zM6 4h2v3h-2z',
		gray: 'M0 3h8v1h-8zM0 7h8v1h-8zM3 0h1v3h-1zM5 4h1v3h-1z'
	},
	{
		name: 'Sand',
		item: 'sand',
		hint: 'It falls until something holds it up.',
		light: 'M3 1h2v1h1v2h1v2h1v2h-8v-2h1v-2h1v-2h1z',
		gray: 'M3 3h1v1h-1zM5 5h1v1h-1zM2 6h1v1h-1z'
	},
	{
		name: 'Blood',
		item: 'water',
		hint: 'Pour it up high. It runs the way water does in the game.',
		red: 'M3 0h2v2h1v1h1v4h-1v1h-4v-1h-1v-4h1v-1h1z'
	},
	{
		name: 'TNT',
		item: 'tnt',
		hint: 'Stack it, then tap it with another tool to light it.',
		light: 'M0 3h8v2h-8z',
		red: 'M0 0h8v3h-8zM0 5h8v3h-8z'
	},
	{
		name: 'Redstone',
		item: 'redstone',
		hint: 'Lay a line from a lever to a lamp, or to TNT.',
		red: 'M3 0h2v2h-2zM1 3h2v2h-2zM5 3h2v2h-2zM3 5h2v3h-2zM0 6h1v1h-1zM7 1h1v1h-1z'
	},
	{
		name: 'Lever',
		item: 'lever',
		hint: 'Tap it again to switch it.',
		light: 'M5 0h2v1h-1v1h-1v1h-1v2h-1v-2h1v-2h1z',
		gray: 'M1 5h6v3h-6z'
	},
	{
		name: 'Lamp',
		item: 'redstone_lamp',
		hint: 'Lights up when redstone reaches it.',
		light: 'M3 3h2v2h-2z',
		red: 'M0 0h8v1h-8zM0 7h8v1h-8zM0 1h1v6h-1zM7 1h1v6h-1zM2 2h4v1h-4zM2 5h4v1h-4zM2 3h1v2h-1zM5 3h1v2h-1z'
	}
];
