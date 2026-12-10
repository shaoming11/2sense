# X-Ray rebuild writeup

Next.js 16 + MDX. Two pages: the post (`/`) and its notebook (`/notebook`).

```bash
npm install
npm run dev -- --port 3460
```

## Where things live

| What | File |
|---|---|
| All the text | `content/writeup.mdx` (Markdown + a few components; LaTeX with `$...$` and `$$...$$`); the day-by-day entries are in `content/notebook.mdx`, shown at `/notebook` (`app/notebook/page.tsx`) |
| Components used in the text | `components/blocks.tsx`: `Figure` (image, video or diagram; `wide` breaks out of the column; `more` is the long part of a caption, folded until clicked), `Todo` (visible placeholder), `Callout`, `IO` (stage input/output), `Stats`, `Pill`, `Entry` (notebook), `More` (a folded aside) |
| Citations | `components/refs.ts` holds every source; cite with `<Cite k="hawor" />` (or `k="a b"`). Numbers follow first citation in the post and the bibliography is generated from them (`components/Cite.tsx`); an uncited source is left out, an unknown key fails the build. Hovering a number shows the reference (`components/CiteRef.tsx`) |
| Diagrams | `components/diagrams/*.tsx`, inline SVG, colours from the CSS variables in `app/globals.css` |
| Diagram motion | Each diagram loops a CSS animation kept in `Name.css` next to `Name.tsx`; the rules they all follow are at the top of `components/diagrams/motion.css` (the still picture is always the complete diagram). `components/InView.tsx` holds them until the figure is on screen. `python3 scripts/diagram_frames.py Name 0,2000,4000` saves stills of a diagram at those times |
| Look | `app/globals.css` (tokens at the top: blue = seen, magenta = inferred, orange = GPU box, green = laptop) |
| Media | `public/media/` (own clips only, re-encoded with ffmpeg: h264, crf 28, faststart, no audio) |

Numbers in the text come from `../pipeline-spec.md`, `../presentation-notes.md` and `docs/notebook.md`, as of 7 Dec 2026. Update them there first.

To re-encode a new overlay:

```bash
ffmpeg -i in.mp4 -an -vf "scale='min(1280,iw)':-2" -c:v libx264 -crf 28 -preset slow -pix_fmt yuv420p -movflags +faststart public/media/name.mp4
```

## The copy on the personal website

The post is also the `/mocap` page of the personal website (and `/mocap/notebook`). Copy it over with:

```bash
python3 scripts/port_to_site.py ~/Documents/GitHub/personal-website
```

It repoints media and component paths, nests the stylesheet inside `.xr`, and copies new media. It commits and pushes nothing. The
site's own `app/mocap/page.tsx`, `layout.tsx` and `notebook/page.tsx` are kept by hand there (title, dek, back links).
