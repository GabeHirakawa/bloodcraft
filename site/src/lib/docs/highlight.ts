/** Colors for code, as spans with the classes of `Article.svelte`. Knows as much of each language as these pages need. */

const escape = (text: string) => text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

const words = {
	blood: 'as assert catch const defer else enum export extern fail fails false fn for if in is let match move mut namespace needs priv provide pub return service struct test true try while',
	rust: 'as const else extern false fn for if in let match mut pub return static struct true unsafe use while'
};

// In this order, since a word in a comment is no keyword.
const token = /(?<comment>\/\/[^\n]*)|(?<string>b?"(?:\\.|[^"\\])*")|(?<mark>@\w+|#\[[^\]]*\])|(?<number>\b\d[\w.]*)|(?<type>\b[A-Z]\w*)|(?<word>\b[a-z_]\w*)/g;

function colored(code: string, keywords: Set<string>) {
	let html = '';
	let at = 0;
	for (const match of code.matchAll(token)) {
		const [kind] = Object.entries(match.groups!).find(([, text]) => text !== undefined)!;
		html += escape(code.slice(at, match.index));
		const text = escape(match[0]);
		const plain = kind === 'word' && !keywords.has(match[0]);
		html += plain ? text : `<span class="${kind}">${text}</span>`;
		at = match.index + match[0].length;
	}
	return html + escape(code.slice(at));
}

export function highlight(code: string, language: string) {
	if (language === 'blood' || language === 'rust') return colored(code, new Set(words[language].split(' ')));
	return escape(code);
}
