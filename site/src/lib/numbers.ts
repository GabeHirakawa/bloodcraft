/**
 * Every measured number on the page. When the servers are measured again, this is the file to change.
 * The tool and how to read it: tests/bench/README.md.
 */

export const servers = ['Bloodcraft', 'Paper', 'Vanilla'] as const;

/** One number for each of `servers`, in that order. */
type Each = readonly [number, number, number];

export const measured = 'December 29, 2026';

/** Cpu cores that a crowd of this many players takes. */
export const crowd: Record<string, Each> = {
	10: [0.015, 0.119, 0.109],
	50: [0.041, 0.231, 0.339],
	100: [0.077, 0.547, 0.762],
	200: [0.171, 1.12, 1.137]
};

/** Chunks a second for 20 players who fly over natural terrain. Paper with one terrain thread per core. */
export const newLand: Each = [695, 573, 288];

/** Cpu cores for heavier work, and what it is. */
export const jobs: { name: string; what: string; cores: Each }[] = [
	{
		name: '500 mobs',
		what: '100 players hover high above the same 500 mobs, which mostly stand still when nobody is close. It doesn’t show what busy mobs cost.',
		cores: [0.183, 1.143, 1.252]
	},
	{
		name: 'Everything on',
		what: '100 players over natural land, with each server’s normal rules: weather, growing plants and a few animals. Not quite equal: Bloodcraft held 48 mobs and other entities, Paper 100 and vanilla 71.',
		cores: [0.228, 1.724, 1.36]
	},
	{
		name: 'Sightseeing',
		what: '100 players fly over natural land that is already on the disk, so the server has to load and send it.',
		cores: [0.838, 1.54, 3.864]
	},
	{
		name: 'Ten sightseers',
		what: 'The same flight with only 10 players. Of all jobs with saved land, this is where Paper comes closest.',
		cores: [0.607, 0.811, 1.476]
	}
];

/** Seconds until players can join a flat world. */
export const startup: Each = [0.042, 7.495, 5.753];

/** Questions put to Mojang's server and ours: how many answers were the same, of how many. */
export const comparisons = [
	{ same: 333, of: 333, what: 'Who lives in structures, and exactly where they stand' },
	{ same: 300, of: 300, what: 'Where a new world starts to look for its spawn point' },
	{ same: 186, of: 186, what: 'Answers to /locate: the nearest village, temple or biome' },
	{ same: 55, of: 72, what: 'Animals on new land, over four seeds' },
	{ same: 9, of: 9, what: 'End gateways that lead to the same place' },
	{ same: 7, of: 8, what: 'Nether portal exits' }
];

export const scenarios = '185';
export const tests = '2,315';
/** Without generated files. */
export const lines = '207,496';

export const results = [
	['crowd of 10, cpu cores', '0.015', '0.119', '0.109'],
	['crowd of 50, cpu cores', '0.041', '0.231', '0.339'],
	['crowd of 100, cpu cores', '0.077', '0.547', '0.762'],
	['crowd of 200, cpu cores', '0.171', '1.120', '1.137'],
	['500 mobs and 100 players, cpu cores', '0.183', '1.143', '1.252'],
	['100 players with everything on, cpu cores', '0.228', '1.724', '1.360'],
	['100 fly over saved land, cpu cores', '0.838', '1.540', '3.864'],
	['10 fly over saved land, cpu cores', '0.607', '0.811', '1.476'],
	['20 fly into new land, chunks/s', '695', '573 tuned, 98 default', '288'],
	['the same, cpu cores', '3.831', '3.927 tuned, 1.318 default', '2.795'],
	['start on a flat world', '0.042 s', '7.5 s', '5.8 s'],
	['memory with a crowd of 100', '62 MB', '2,922 MB', '3,444 MB'],
	['memory with 20 in new land', '2,597 MB', '5,019 MB tuned', '4,811 MB']
];

export const caveats = [
	'Bloodcraft build 1020 (commit ef7eeeb), vanilla 26.4.1, Paper 26.4.1 build 83, which Paper marks as alpha. A stable build may do better.',
	'A dedicated server with a Ryzen 7 5700X. Four cores for the server, two for the simulated players. View distance 10.',
	'Every server kept up its 20 ticks a second in every test. The lowest median was 19.9, for Paper on its default setting in new land.',
	'Except with everything on, these were off on all three: mobs that spawn, plant growth, weather, wandering traders and the locator bar.',
	'With everything on, Bloodcraft held 48 mobs and other entities, Paper 100 and vanilla 71. In a repeat, most of the difference was items and falling gravel at the edge of the loaded land, which the Java servers keep without running them.',
	'Part of that difference is a fault in Bloodcraft: farm animals only appear within 128 blocks of a player, which vanilla doesn’t ask of them.',
	'Neither test with mobs shows what busy ones cost. The players were so high up that the 500 mobs mostly stood still, and that no monsters appeared with everything on.',
	'In new land the servers don’t get equally far, so they hold different amounts of land and animals.',
	'The Java servers fill the 4 GB heap they are given, so their memory shows what they take, not what they need.'
];
