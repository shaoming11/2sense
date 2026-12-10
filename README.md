# touchy

Tactile sensing + video for simulation. Builds on [FlexiTac](https://flexitac.github.io/) (arXiv 2604.28156), with the readout hardware redesigned to cover a whole human hand from one board.

## Where things are

| Path | What it is |
|---|---|
| [docs/HANDOFF.md](docs/HANDOFF.md) | Start here: current state, the open problem, next steps |
| [docs/hardware-design.md](docs/hardware-design.md) | The living design doc: requirements, architecture, each layer as previous / gap / fix / evaluate, open decisions, decision log, engineering principles |
| [docs/parts-list.md](docs/parts-list.md) | What to buy, from where, and how long it takes to arrive |
| [docs/orders.md](docs/orders.md) | What has been bought: order numbers, what was paid, delivery status, what to check on arrival |
| [hardware/rev1-reader/](hardware/rev1-reader/) | Rev 1 reading board: `gen_board.py` writes the KiCad board, `build.sh` checks it and rebuilds the PCBWay files in `fab/`. Its README has the order settings and the checks to do before ordering. A bench board with six connectors that will not be ordered (decision 6): it is the starting point for the glove board, which is not drawn yet |
| [hardware/fpc/](hardware/fpc/) | Hand sensor FPCs: one design file per pad in `designs/`, and `generate.py`, which runs FlexiTac's generator on them and writes Gerbers and 1:1 print sheets to `build/` (gitignored, generator output). `overview.py` draws all six pads in place on a hand outline, 1:1 on one A4 page (`build/overview_hand.pdf`) |
| [docs/reference-notes.md](docs/reference-notes.md) | What the original FlexiTac does, fact by fact with sources |
| [references/guide-doc/guide-summary.md](references/guide-doc/guide-summary.md) | Summary of the FlexiTac fabrication guide and its BOM |
| `references/` (gitignored) | Downloaded paper, FlexiTac repo, Gerbers, schematics, BOMs |
| [scripts/fetch_refs.sh](scripts/fetch_refs.sh) | Re-downloads everything in `references/` |
| [vision-pipeline/](vision-pipeline/) | A separate project in this repo: one head-camera video in, 3D hands, objects, contact and action labels and a MuJoCo replay out. Its README explains it from scratch. Called `xray-rebuild/` until 2026-12-10 |

## Conventions

- `reference-notes.md` holds facts about their design. `hardware-design.md` holds my design and the reasoning. Keep them separate.
- Every number in the design doc is tagged **[src]**, **[calc]**, **[est]** or **[bench]**. An estimate stays an estimate until a datasheet page or a measurement replaces it.
- Each design change gets a line in the decision log: what was chosen, over what, why, and what would reverse it.

## Licence note

FlexiTac hardware files, firmware and generator are CC BY-NC 4.0 (Columbia University). They are not committed here.
