/** Turns the guide in `docs/` into pages. Runs when the site is built, never in a browser. */

import { Marked } from 'marked';
import { highlight } from './highlight';
import { onGitHub, pages, pathOf, reference } from './pages';

export interface Heading {
	id: string;
	text: string;
}

export interface Article {
	title: string;
	html: string;
	headings: Heading[];
}

const texts: Record<string, string> = import.meta.glob(
	['../../../../docs/plugins.md', '../../../../docs/plugins/*'],
	{ query: '?raw', import: 'default', eager: true }
);
const examples: Record<string, string> = import.meta.glob(
	'../../../../examples/**/*.blood',
	{ query: '?raw', import: 'default', eager: true }
);

const read = (path: string) => {
	const text = texts[`../../../../${path}`];
	if (text === undefined) throw new Error(`there is no ${path}`);
	return text;
};

const labels: Record<string, string> = { sh: 'Terminal', text: 'Console', blood: 'Blood', rust: 'Rust' };

/** The same however far it is indented. */
const flat = (code: string) => code.split('\n').map((line) => line.trim()).join('\n').trim();
const compiled = [...Object.values(examples), read('docs/plugins/greeter.rs')].map(flat);

/** Code in the guide has to be part of an example, because those are compiled and tested. */
function check(code: string, file: string) {
	if (!compiled.some((example) => example.includes(flat(code)))) {
		throw new Error(`${file} shows code that is in no example:\n${code}`);
	}
}

export const slug = (text: string) =>
	text.toLowerCase().replace(/[^\w\s-]/g, '').trim().replace(/\s+/g, '-');

/** Where a link in a file of the repository leads on this site. */
function target(href: string, file: string) {
	if (/^(https?:|#)/.test(href)) return href;
	const { pathname, hash } = new URL(href, `https://repository/${file}`);
	const path = pathname.slice(1);
	const page = pages.find((page) => page.file === path);
	if (page) return pathOf(page) + hash;
	if (path in reference) return `/plugins/reference#${reference[path]}`;
	return onGitHub(path);
}

/** Markdown on a page, from a file of the repository that its links are relative to. */
export function render(markdown: string, file: string) {
	const headings: Heading[] = [];
	const marked = new Marked({
		renderer: {
			heading({ tokens, depth, text }) {
				const id = slug(text);
				if (depth === 2) headings.push({ id, text });
				return `<h${depth} id="${id}"><a href="#${id}">${this.parser.parseInline(tokens)}</a></h${depth}>`;
			},
			link({ href, tokens }) {
				return `<a href="${target(href, file)}">${this.parser.parseInline(tokens)}</a>`;
			},
			code({ text, lang = '' }) {
				if (lang === 'chat') return `<p class="chat">${highlight(text, lang)}</p>`;
				if (lang === 'chain') {
					return `<ol class="chain">${text.split(', ').map((link) => `<li><span>${link}</span></li>`).join('')}</ol>`;
				}
				if (lang === 'signature' || lang === 'blood-code') return `<pre class="${lang}" tabindex="0"><code>${highlight(text, 'blood')}</code></pre>`;
				if (lang === 'blood' || lang === 'rust') check(text, file);
				const label = labels[lang] ?? lang;
				return `<figure class="${lang}"><figcaption>${label}</figcaption><pre tabindex="0"><code>${highlight(text, lang)}</code></pre></figure>`;
			},
			table(token) {
				const cells = (row: typeof token.header, tag: string) =>
					row.map((cell) => `<${tag}>${this.parser.parseInline(cell.tokens)}</${tag}>`).join('');
				const head = token.header.some((cell) => cell.text) ? `<thead><tr>${cells(token.header, 'th')}</tr></thead>` : '';
				const body = token.rows.map((row) => `<tr>${cells(row, 'td')}</tr>`).join('');
				return `<div class="table" tabindex="0" role="region" aria-label="Table"><table>${head}<tbody>${body}</tbody></table></div>`;
			}
		}
	});
	return { html: marked.parse(markdown, { async: false }), headings };
}

/** A file of the guide. Its first line is the title. */
export function article(file: string): Article {
	const [first, ...rest] = read(file).split('\n');
	return { title: first.replace(/^# /, ''), ...render(rest.join('\n'), file) };
}
