import { seeded } from './noise';

/** The width of a texture's tile. */
export const TILE = 480;
export const EDGE = { width: 960, height: 64 };

/** Paths for the dark and light flecks of a layer of stone, and for the ore at its sides. */
export function strata(seed: number) {
	const random = seeded(seed);
	const pick = <T>(from: T[]) => from[Math.floor(random() * from.length)];
	const cell = (from: number, to: number) => (from + Math.floor(random() * (to - from))) * 8;
	const dark = Array.from({ length: 46 }, () => fleck(cell(0, 60), cell(0, 60), pick([8, 16, 24])));
	const light = Array.from({ length: 40 }, () => fleck(cell(0, 60), cell(0, 60), pick([8, 16])));
	const ore = Array.from({ length: 5 }, () => {
		const [x, y] = [cell(2, 52), cell(2, 52)];
		return Array.from({ length: 6 }, () => fleck(x + cell(0, 5), y + cell(0, 5), 8)).join('');
	});
	return { dark: dark.join(''), light: light.join(''), ore: ore.join('') };
}

const fleck = (x: number, y: number, width: number) => `M${x} ${y}h${width}v8h-${width}z`;

/** Paths for the stepped top of a layer, which stands out into the one above: the blocks, and their lit tops. */
export function stairs(seed: number) {
	const random = seeded(seed);
	const block = 16;
	const count = EDGE.width / block;
	const heights: number[] = [];
	let height = 2;
	for (let i = 0; i < count; i++) {
		if (random() < 0.45) height = Math.max(1, Math.min(4, height + (random() < 0.5 ? -1 : 1)));
		heights.push(height);
	}
	// The tile has to meet itself.
	heights.fill(heights[0], -2);
	const top = (h: number) => EDGE.height - h * block;
	return {
		blocks: heights.map((h, i) => `M${i * block} ${top(h)}h${block}V${EDGE.height}h-${block}z`).join(''),
		tops: heights.map((h, i) => `M${i * block} ${top(h)}h${block}v6h-${block}z`).join('')
	};
}
