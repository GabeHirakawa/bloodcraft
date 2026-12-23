/** The size of the island's box, as in pkg/island/yard.blood. */
export const SIZE = 48;
export const TALL = 40;
export const CELLS = SIZE * SIZE * TALL;

export type Cell = [number, number, number];

/** What the page can draw. The shader knows these numbers too. Whole cubes come first, up to `source`. */
export const Kind = {
	grass: 1,
	dirt: 2,
	stone: 3,
	sand: 4,
	log: 5,
	leaves: 6,
	tnt: 7,
	lamp: 8,
	source: 9,
	fluid: 10,
	wire: 11,
	lever: 12,
	repeater: 13
} as const;

export type KindName = keyof typeof Kind;

export const names: Record<KindName, string> = {
	grass: 'grass_block',
	dirt: 'dirt',
	stone: 'stone',
	sand: 'sand',
	log: 'oak_log',
	leaves: 'oak_leaves[persistent=true]',
	tnt: 'tnt',
	lamp: 'redstone_lamp',
	source: 'redstone_block',
	fluid: 'water',
	wire: 'redstone_wire',
	lever: 'lever[face=floor]',
	repeater: 'repeater'
};

/** The sides of a block, in the game's order. */
export const sides = ['down', 'up', 'north', 'south', 'west', 'east'];
export const steps: Cell[] = [
	[0, -1, 0],
	[0, 1, 0],
	[0, 0, -1],
	[0, 0, 1],
	[-1, 0, 0],
	[1, 0, 0]
];

/** How a block looks, in one number: its kind, its strength or whether it is on, and where it faces. */
export const look = (kind: number, strength: number, facing: number) => kind | (strength << 8) | (facing << 16);
export const kindOf = (look: number) => look & 255;
export const strengthOf = (look: number) => (look >> 8) & 255;
export const facingOf = (look: number) => (look >> 16) & 255;
export const isWhole = (kind: number) => kind > 0 && kind <= Kind.source;

/** From one corner to the other, inside its cell. Null for a whole cube. `bounds` in the shader does the same. */
export function shape(block: number, above: number): number[] | null {
	const strength = strengthOf(block);
	const facing = facingOf(block);
	switch (kindOf(block)) {
		case Kind.fluid:
			return [0, 0, 0, 1, strength >= 8 || kindOf(above) === Kind.fluid ? 1 : strength / 9, 1];
		case Kind.wire:
			return [0, 0, 0, 1, 0.07, 1];
		case Kind.repeater:
			return [0, 0, 0, 1, 0.16, 1];
		case Kind.lever:
			return [
				[0.32, 0.45, 0.32, 0.68, 1, 0.68],
				[0.32, 0, 0.32, 0.68, 0.55, 0.68],
				[0.32, 0.2, 0.6, 0.68, 0.8, 1],
				[0.32, 0.2, 0, 0.68, 0.8, 0.4],
				[0.6, 0.2, 0.32, 1, 0.8, 0.68],
				[0, 0.2, 0.32, 0.4, 0.8, 0.68]
			][facing];
		default:
			return null;
	}
}
