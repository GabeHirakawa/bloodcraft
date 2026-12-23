import { defineConfig } from 'cf/config';

// The page is built ahead of time, so Cloudflare only hands out files and there is no code to run.
export default defineConfig({
	worker: {
		name: 'bloodcraft-site',
		compatibilityDate: '2026-12-23',
		domains: ['bloodcraft.dev', 'www.bloodcraft.dev']
	}
});
