import adapter from '@sveltejs/adapter-cloudflare';
import { sveltekit } from '@sveltejs/kit/vite';
import { defineConfig } from 'vite';

export default defineConfig({
	plugins: [
		sveltekit({
			adapter: adapter({ worker: false }),
			// One file holds the page, its code and its styles, so a visitor never gets half of an update.
			// Import no pictures or other files in the code, because their addresses get lost this way: use static/.
			output: { bundleStrategy: 'inline' },
			// Addresses inside the styles would otherwise be relative to a file that is now part of the page.
			paths: { relative: false },
			compilerOptions: {
				runes: ({ filename }) => (filename.split(/[/\\]/).includes('node_modules') ? undefined : true)
			},
			csp: {
				directives: {
					'default-src': ['self'],
					// The island is WebAssembly.
					'script-src': ['self', 'wasm-unsafe-eval'],
					'style-src': ['self', 'unsafe-inline'],
					'img-src': ['self', 'data:'],
					'object-src': ['none'],
					'base-uri': ['none'],
					'form-action': ['none']
				}
			}
		})
	],
	// The plugin guide and its examples are outside this folder.
	server: { fs: { allow: ['..'] } },
	// Fonts are better off as files of their own, which browsers keep.
	build: { assetsInlineLimit: 0 }
});
