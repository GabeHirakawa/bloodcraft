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
- **The address to play on**, the game's version and the downloads are in [`src/lib/links.ts`](src/lib/links.ts).
- **The island** at the top runs the server's own `blocks` and `physics` packages. They are compiled from
  [`pkg/island`](../pkg/island) to `static/rules.wasm`, which is committed so that the site builds
  without Blood. Run `./build-rules.sh` after a change to `pkg/island`, or to pick up newer rules.
- **The plugin guide** at `/plugins` is [`docs/plugins.md`](../docs/plugins.md) and [`docs/plugins`](../docs/plugins), so
  change it there. The build fails if it shows Blood code that is in none of the [`examples`](../examples), which CI compiles
  and plays with. The reference is made from the comments in `pkg/plugin` and `pkg/plugin_wire`. A new page is one more
  line in [`src/lib/docs/pages.ts`](src/lib/docs/pages.ts).
- **`static/preview.png`**, the picture in link previews (apps keep it by its address, so rename it when it changes), and `static/island.png`, which shows until the
  island runs, are screenshots of the page.

## Publishing

Cloudflare builds `main` by itself and puts it on bloodcraft.dev: root directory `site`, build command
`npm run build`, deploy command `npm run deploy`. The Worker's name and domains are in `cloudflare.config.ts`.
