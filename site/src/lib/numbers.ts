/**
 * Every measured number on the page. When the servers are measured again, this is the file to change.
 * The tool and how to read it: tests/bench/README.md.
 */

export const servers = ['Bloodcraft', 'Paper', 'Vanilla'] as const;

/** One number for each of `servers`, in that order. */
type Each = readonly [number, number, number];

export const measured = 'December 23, 2026';

/** Cpu cores that a crowd of this many players takes. */
export const crowd: Record<string, Each> = {
	10: [0.019, 0.257, 0.235],
	50: [0.035, 0.323, 0.294],
	100: [0.06, 0.623, 0.671],
	200: [0.121, 1.563, 1.689]
};

/** Chunks a second for 20 players who fly over natural terrain. Paper with one terrain thread per core. */
export const newLand: Each = [440, 197, 110];

/** Ticks a second with 100 players who fly over flat land. */
export const tickRate: Each = [20, 10.537, 7.371];

/** Seconds until players can join a flat world. */
export const startup: Each = [0.025, 10.147, 7.735];

/** Questions put to Mojang's server and ours: how many answers were the same, of how many. */
export const comparisons = [
	{ same: 333, of: 333, what: 'Who lives in structures, and exactly where they stand' },
	{ same: 300, of: 300, what: 'Where a new world starts to look for its spawn point' },
	{ same: 186, of: 186, what: 'Answers to /locate: the nearest village, temple or biome' },
	{ same: 55, of: 72, what: 'Animals on new land, over four seeds' },
	{ same: 9, of: 9, what: 'End gateways that lead to the same place' },
	{ same: 7, of: 8, what: 'Nether portal exits' }
];

export const scenarios = '78';
export const tests = '1,217';
export const lines = '127,891';

export const results = [
	['crowd of 100, cpu cores', '0.060', '0.623', '0.671'],
	['crowd of 200, cpu cores', '0.121', '1.563', '1.689'],
	['100 on natural terrain with mobs, weather and growth on, cpu cores', '0.139', '1.933', '1.946'],
	['100 fly over flat land, chunks/s', '3,699', '2,249', '1,026'],
	['the same, ticks/s', '20.0', '10.5', '7.4'],
	['20 fly over natural terrain, chunks/s', '440', '197 tuned', '110'],
	['the same after 45 s, chunks/s', '200', '0, see below', '78'],
	['start on a flat world', '0.025 s', '10.1 s', '7.7 s'],
	['memory with a crowd of 100', '38 MB', '2,823 MB', '3,291 MB']
];

export const caveats = [
	'Bloodcraft commit 1486cdc, vanilla 26.4.1, Paper 26.4.1 build 83, which Paper marks as alpha. A stable build may do better.',
	'One 4-core cloud machine, Xeon at 2.3 GHz. Three cores for the server, one for the simulated players. View distance 10.',
	'Bloodcraft does more now than it did then, which costs time. With mobs on it also had only part of the game’s mobs, so it had less to do.',
	'Natural terrain in the Java servers had every structure. That Bloodcraft build lacked some, such as mineshafts.',
	'Late in the long flight Paper sent no chunks at all. That looks like a fault in the alpha, not its speed.',
	'The Java servers fill the 4 GB heap they are given, so their memory shows what they take, not what they need.'
];

export const source = 'https://github.com/GabeHirakawa/bloodcraft';
