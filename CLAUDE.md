# Rules for working in this repo

Read these at the start of every chat. The user should not have to repeat them.

## Nothing is fixed

- The hardware is being redesigned as we go. The MCU, ADC scheme, mux and shift-register topology, pad layout, taxel counts, connectors, pulldown values and the parts list are all **working drafts**.
- Do not treat anything in `docs/hardware-design.md` or `docs/parts-list.md` as a constraint. They record the current thinking, not commitments. If a better option exists, propose it, even if it overturns an earlier choice or a row in the decision log.
- Do not ask the user to confirm that something can change. Assume it can.
- When the design changes, update the docs to match: rewrite the affected sections, redo the parts list, add a decision-log row saying what changed and why, bump the changelog. Do not leave stale parts or numbers behind.
- The original FlexiTac design is a reference point, not a requirement. Only the facts in `docs/reference-notes.md` are fixed, because they describe what someone else built.

## How the docs work

- `docs/HANDOFF.md`: **read this first in a new chat.** Where the project stands, what is open, what to do next. Update it at the end of any session that changes that.
- `docs/reference-notes.md`: facts about the original FlexiTac, each with a source.
- `docs/hardware-design.md`: the user's design and the reasoning. Each layer is previous / gap / fix / evaluate.
- `docs/parts-list.md`: follows the design doc. Every part has a source and a lead time.
- `docs/orders.md`: what has actually been bought: order numbers, charged totals, delivery status, arrival checks. Update it when the user orders or receives something, and keep the "ordered" marks in the parts list in step with it. No addresses, phone numbers or payment details in the repo.
- `docs/notebook.md`: a dated log of what was tried and what came of it, newest first, dead ends included. Screenshots go in `docs/notebook-img/`. Add an entry when the user asks for one.
- Tag numbers **[src]**, **[calc]**, **[est]** or **[bench]**. Never present an estimate or a remembered datasheet figure as checked. Do not invent prices, links or lead times.
- This will become a writeup about engineering principles (tradeoffs, evaluating designs, picking parts, first-principles reasoning). When a decision shows one of those, add it to the principles list in the design doc.
- Mark your own recommendations as "Proposed" until the user agrees.

## Setup

- `references/` is gitignored. Run `scripts/fetch_refs.sh` to restore the paper, the FlexiTac repo and the guide's Gerbers, schematics and BOMs.
