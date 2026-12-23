import { noise } from './noise';

const letters: Record<string, string[]> = {
	B: ['#####.', '##..##', '##..##', '#####.', '##..##', '##..##', '#####.'],
	L: ['##....', '##....', '##....', '##....', '##....', '######', '######'],
	O: ['.####.', '######', '##..##', '##..##', '##..##', '######', '.####.'],
	D: ['####..', '#####.', '##..##', '##..##', '##..##', '#####.', '####..'],
	C: ['.#####', '######', '##....', '##....', '##....', '######', '.#####'],
	R: ['#####.', '##..##', '##..##', '#####.', '####..', '##.##.', '##..##'],
	A: ['.####.', '######', '##..##', '##..##', '######', '##..##', '##..##'],
	F: ['######', '######', '##....', '#####.', '##....', '##....', '##....'],
	T: ['######', '######', '..##..', '..##..', '..##..', '..##..', '..##..']
};

/** How many blocks run down from the bottom of a column. */
const drips: Record<number, number> = { 1: 2, 15: 1, 22: 1, 25: 3, 30: 2, 38: 1, 53: 1, 65: 3 };

/** From the lit top to the bottom of a drip. */
const tones = ['#ffd0d7', '#ff9dab', '#ff6b80', '#f54661', '#ee3350', '#dd2844', '#c71f3a', '#c71f3a', '#b51a33', '#a5152f'];

/** The name in blocks of 10 by 10, as paths from back to front. */
export function wordmark() {
	const blocks: [number, number][] = [];
	[...'BLOODCRAFT'].forEach((letter, n) =>
		letters[letter].forEach((row, y) => [...row].forEach((c, x) => c === '#' && blocks.push([n * 7 + x, y])))
	);
	for (const [x, length] of Object.entries(drips)) for (let i = 1; i <= length; i++) blocks.push([Number(x), 6 + i]);
	const taken = new Set(blocks.map(String));

	const faces = new Map<string, string>();
	for (const [x, y] of blocks) {
		// Some blocks are a little lighter or darker than their row.
		const luck = noise(x, y + 11);
		const shift = luck < 0.2 ? -1 : luck > 0.8 ? 1 : 0;
		const tone = tones[Math.max(0, Math.min(9, y + shift))];
		faces.set(tone, (faces.get(tone) ?? '') + `M${x * 10} ${y * 10}h10v10h-10z`);
	}
	const join = (draw: (x: number, y: number) => string) => blocks.map(([x, y]) => draw(x * 10, y * 10)).join('');
	return {
		undersides: join((x, y) => `M${x} ${y + 10}h10v7h-10z`),
		faces: [...faces],
		shine: join((x, y) => (taken.has(String([x / 10, y / 10 - 1])) ? '' : `M${x} ${y}h10v2h-10z`)),
		lines: join((x, y) => `M${x + 0.5} ${y + 0.5}h9v9h-9z`)
	};
}
