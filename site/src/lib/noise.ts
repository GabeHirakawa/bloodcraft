/** A number from 0 to 1 that is always the same for the same place. */
export function noise(x: number, y: number): number {
	let h = (Math.imul(x, 374761393) + Math.imul(y, 668265263)) | 0;
	h = Math.imul(h ^ (h >>> 13), 1274126177);
	return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

/** Noise without steps between whole numbers, for hills. */
export function smoothNoise(x: number, y: number): number {
	const a = Math.floor(x);
	const b = Math.floor(y);
	const f = x - a;
	const g = y - b;
	const u = f * f * (3 - 2 * f);
	const v = g * g * (3 - 2 * g);
	const near = noise(a, b) * (1 - u) + noise(a + 1, b) * u;
	const far = noise(a, b + 1) * (1 - u) + noise(a + 1, b + 1) * u;
	return near * (1 - v) + far * v;
}

/** Random numbers that come in the same order for the same seed, so the server and the browser agree. */
export function seeded(seed: number): () => number {
	let i = 0;
	return () => noise(i++, seed);
}
