# X-Ray rebuild writeup

Next.js 16 + MDX. One page.

```bash
npm install
npm run dev -- --port 3460
```

## Where things live

| What | File |
|---|---|
| All the text | `content/writeup.mdx` (Markdown + a few components; LaTeX with `$...$` and `$$...$$`) |
| Components used in the text | `components/blocks.tsx`: `Figure` (image, video or diagram; `wide` breaks out of the column), `Todo` (visible placeholder), `Callout`, `IO` (stage input/output), `Stats`, `Pill`, `Entry` (notebook) |
| Citations | `components/refs.ts` holds every source; cite with `<Cite k="hawor" />` (or `k="a b"`). Numbers follow first citation in the post and the bibliography is generated from them (`components/Cite.tsx`); an uncited source is left out, an unknown key fails the build |
| Diagrams | `components/diagrams/*.tsx`, inline SVG, colours from the CSS variables in `app/globals.css` |
| Look | `app/globals.css` (tokens at the top: blue = seen, magenta = inferred, orange = GPU box, green = laptop) |
| Media | `public/media/` (own clips only, re-encoded with ffmpeg: h264, crf 28, faststart, no audio) |

Numbers in the text come from `../pipeline-spec.md`, `../presentation-notes.md` and `docs/notebook.md`, as of 7 Dec 2026. Update them there first.

To re-encode a new overlay:

```bash
ffmpeg -i in.mp4 -an -vf "scale='min(1280,iw)':-2" -c:v libx264 -crf 28 -preset slow -pix_fmt yuv420p -movflags +faststart public/media/name.mp4
```
