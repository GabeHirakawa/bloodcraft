import { source } from '#lib/links.ts';

export interface Page {
	/** Its address below /plugins, empty for the first page. */
	slug: string;
	name: string;
	/** For search engines, and under the heading of the generated page. */
	description: string;
	/** Its text in the repository. The reference has none, because it is made from the code. */
	file?: string;
	/** The color of its layer: the further down, the closer to the server's core. */
	ground: string;
}

export const pages: Page[] = [
	{
		slug: '',
		name: 'Your first plugin',
		description: 'Write a plugin for the Bloodcraft server, build it and see it greet you in the game.',
		file: 'docs/plugins.md',
		ground: '#5a5551'
	},
	{
		slug: 'events',
		name: 'Events and commands',
		description: 'How Bloodcraft plugins refuse what players do, add commands, save data and change the world.',
		file: 'docs/plugins/events.md',
		ground: '#4a4643'
	},
	{
		slug: 'packets',
		name: 'Packets',
		description: 'How Bloodcraft plugins see and change what the server and its clients say to each other.',
		file: 'docs/plugins/packets.md',
		ground: '#3b3835'
	},
	{
		slug: 'reference',
		name: 'Reference',
		description: 'Every event that a plugin can hear, and everything that it can ask of the server.',
		ground: '#2f2c2a'
	},
	{
		slug: 'format',
		name: 'Other languages',
		description: 'The bytes that pass between Bloodcraft and its plugins, for those written in Rust and other languages.',
		file: 'docs/plugins/format.md',
		ground: '#242120'
	},
	{
		slug: 'install',
		name: 'Install plugins',
		description: 'How to install, update and remove plugins on a Bloodcraft server.',
		file: 'docs/plugins/install.md',
		ground: '#191716'
	}
];

export const pathOf = (page: Page) => (page.slug ? `/plugins/${page.slug}` : '/plugins');

/** Code that a part of the reference is made from. A link to it leads there. */
export const reference: Record<string, string> = {
	'pkg/plugin_wire/wire.blood': 'events',
	'pkg/plugin/server.blood': 'functions',
	'pkg/plugin_wire/packets.blood': 'packet-events',
	'pkg/plugin/filtering.blood': 'packet-functions',
	'pkg/plugin/fields.blood': 'fields'
};

export const onGitHub = (path: string) => `${source}/blob/main/${path}`;
