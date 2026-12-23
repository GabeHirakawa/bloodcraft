# bloodcraft.dev

The website, in SvelteKit, with behavior from [Vercel's UI SDK](https://ui-sdk.dev). The page is built ahead of
time, and Cloudflare hands out the files.

```sh
npm ci
npm run dev      # http://localhost:5173
npm run check    # types and accessibility
npm run build && npm run preview
```

- **Numbers** are all in [`src/lib/numbers.ts`](src/lib/numbers.ts). State what isn't equal between the
  servers wherever they are shown.
- **The island** at the top runs the server's own `blocks` and `physics` packages. They are compiled from
  [`pkg/island`](../pkg/island) to `src/lib/island/rules.wasm`, which is committed so that the site builds
  without Blood. Run `./build-rules.sh` after a change to `pkg/island`, or to pick up newer rules.
- **`static/og.png`**, the picture in link previews, and `src/lib/island/poster.png`, which shows until the
  island runs, are screenshots of the page.

## Publishing

`npm run build && npm run deploy` puts it on bloodcraft.dev. The deploy needs `CLOUDFLARE_API_TOKEN` with the
rights of the "Edit Cloudflare Workers" template. The Worker's name and domains are in `cloudflare.config.ts`.
