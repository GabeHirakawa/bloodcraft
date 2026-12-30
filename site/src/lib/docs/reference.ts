/** The reference, made from the code and its comments, so that it cannot say anything else. */

import type { Article } from './render';
import { render } from './render';

const code: Record<string, string> = import.meta.glob(
	['../../../../pkg/plugin/*.blood', '../../../../pkg/plugin_wire/*.blood'],
	{ query: '?raw', import: 'default', eager: true }
);

function lines(path: string) {
	const text = code[`../../../../${path}`];
	if (text === undefined) throw new Error(`there is no ${path}`);
	return text.split('\n');
}

interface Item {
	/** As in the code, without what is the same everywhere. */
	code: string;
	comment: string;
}

const comment = (line: string) => line.match(/^\s*\/\/\/ ?(.*)$/)?.[1];

/** The variants of an enum. */
function variants(path: string, name: string): Item[] {
	const all = lines(path);
	const start = all.indexOf(`pub enum ${name} {`);
	if (start < 0) throw new Error(`${path} has no ${name}`);
	const items: Item[] = [];
	let said: string[] = [];
	for (const line of all.slice(start + 1, all.indexOf('}', start))) {
		const more = comment(line);
		if (more !== undefined) said.push(more);
		else {
			items.push({ code: `.${line.trim()}`, comment: said.join('\n') });
			said = [];
		}
	}
	return items;
}

/** The public functions of a file whose names match. */
function functions(path: string, wanted = /^/): Item[] {
	const items: Item[] = [];
	let said: string[] = [];
	for (const line of lines(path)) {
		const more = comment(line);
		if (more !== undefined) {
			said.push(more);
			continue;
		}
		const signature = line.match(/^pub fn ([\w.]+\(.*?)( needs \{ Server \})?( fails \{ \w+ \})? \{/);
		if (signature && wanted.test(signature[1])) {
			items.push({ code: signature[1] + (signature[3] ?? ''), comment: said.join('\n') });
		}
		said = [];
	}
	if (!items.length) throw new Error(`${path} has no functions`);
	return items;
}

const list = (items: Item[], prefix = '') =>
	items.map((item) => `\`\`\`signature\n${prefix}${item.code}\n\`\`\`\n\n${item.comment}`).join('\n\n');

/** The names of the events that come before they happen. */
function refusable() {
	const wire = lines('pkg/plugin_wire/wire.blood').join('\n');
	const bits = Number(wire.match(/const REFUSABLE: u32 = (0x\w+)/)![1]);
	const topics = wire.match(/pub enum Topic \{ (.*) \}/)![1].split(', ');
	return topics.filter((_, i) => bits & (1 << i));
}

export function referencePage(): Article {
	const events = variants('pkg/plugin_wire/wire.blood', 'Event');
	const before = refusable();
	const asks = (item: Item) => before.includes(item.code.match(/\w+/)![0]);
	const markdown = `
This page is made from the code of the toolkit. \`Refused\` says why the server did not do something.

## Events

### Before it happens

A plugin can refuse these.

${list(events.filter(asks))}

### Afterwards, and everything else

${list(events.filter((item) => !asks(item)))}

## Functions

What a plugin can ask of the server.

${list(functions('pkg/plugin/server.blood'), 'plugin.')}

## Player condition

What \`plugin.look\` answers.

\`\`\`blood-code
${struct('pkg/plugin_wire/wire.blood', 'Condition')}
\`\`\`

## Packet events

What the half beside the network hears. [Packets](../../docs/plugins/packets.md) explains it.

${list(variants('pkg/plugin_wire/packets.blood', 'PacketEvent'))}

## Packet functions

What that half can ask of the server.

${list(functions('pkg/plugin/filtering.blood'), 'plugin.')}

## Fields

What reads and builds packets.

${list(functions('pkg/plugin/fields.blood'), 'plugin.')}
`;
	return { title: 'Reference', ...render(markdown, 'pkg/plugin/server.blood') };
}

function struct(path: string, name: string) {
	const all = lines(path);
	const start = all.indexOf(`pub struct ${name} {`);
	return all.slice(start, all.indexOf('}', start) + 1).join('\n').replaceAll('    pub ', '    ');
}
