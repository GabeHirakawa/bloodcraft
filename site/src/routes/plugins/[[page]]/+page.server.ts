import { error } from '@sveltejs/kit';
import { pages } from '#lib/docs/pages.ts';
import { referencePage } from '#lib/docs/reference.ts';
import { article } from '#lib/docs/render.ts';
import type { EntryGenerator, PageServerLoad } from './$types';

/** These pages are text, so they come without the site's code. */
export const csr = false;

export const entries: EntryGenerator = () => pages.map(({ slug }) => ({ page: slug || undefined }));

export const load: PageServerLoad = ({ params }) => {
	const at = pages.findIndex(({ slug }) => slug === (params.page ?? ''));
	if (at < 0) error(404);
	const { file } = pages[at];
	return { at, article: file ? article(file) : referencePage() };
};
