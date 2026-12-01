# Ways to make the pads and connect them: notes from a conversation

**Written 2026-11-30. This changes no plans.** The user talked to someone who knows flexible circuits and asked for the points to be written down, with how each would be used on the glove and whether it is a cheap route. Nothing here is decided, bought or tried. The plan is still the hand-made test patch (`hardware/diy-pad/`), with the Voltera quote running beside it (`hardware/printed-pad/`).

How to read the tags: **[user]** is what the user reported from the conversation. **[src]** is something looked up, with the source at the bottom. **[est]** is general knowledge or memory that has not been checked. Prices not found are left blank on purpose.

## What was said (the user's notes, as given)

- A flex circuit (FPC) costs about 300 dollars for one sheet.
- Screen printing with ink, using photoresist: cover the screen material with a masking layer, cure it, and the area that was masked with a normal laser print is cleaned away. Then the actual screen printing.
- There is no one best solution for connections on flex circuits. They are flexible; you add stiffeners and they go into a connector. Semi-stretch or flex, semi-rigid.
- Alternative products: anisotropic film, z-axis tape. Silver particles spaced so they do not conduct sideways, only top to bottom between two things.
- Amphenol: an FPC flex connect system.
- Conductive adhesives.
- Added by the user a little later: "screen printing stencil something". Taken to mean printing through a cut stencil; the details were not given.

## 1. Flex circuit price

"About 300 dollars a sheet" **[user]** is in line with what was already found: about US$140 to 176 for everything combined on one sheet from JLCPCB and US$158 for one 200 x 100 mm piece from PCBWay **[src: `notebook.md`, 2026-11-25]**. Whether the 300 is US or Canadian dollars, and what size of sheet, was not said. It supports the earlier decision not to use flex for the pads. It does not change anything.

## 2. Screen printing the stripes yourself

**What it is.** A way to print the silver stripes by hand, instead of laying wires (the current plan) or paying Voltera to print them.

**How it works [user, with the steps filled in from general knowledge, est]:**

1. A screen is a fine mesh stretched on a frame.
2. Coat the mesh with a light-sensitive layer (the "photoresist"; screen printers call it emulsion) and let it dry in the dark.
3. Print the stripe pattern in black on clear film with an ordinary laser printer. Lay it on the screen.
4. Shine light on it. The emulsion hardens where the light reaches it. Under the black lines it stays soft.
5. Wash the screen. The soft parts rinse away, leaving open mesh in the shape of the stripes.
6. Lay the screen on the film, pour conductive ink along one edge and pull it across with a rubber blade. Ink goes through the open mesh only.
7. Lift the screen and cure the ink, usually with heat.

**How it would be used here.** One screen per pad piece (drive and sense), or several pieces on one screen. Print on PET film. The result is the same thing Voltera would deliver: stripes and leads in silver on film. The drawings in `hardware/printed-pad/out/` would be the artwork for step 3.

**Is it cheap?**

- The cost is mostly up front: a frame and mesh, emulsion, a blade, a light, and the ink. After that each extra print costs only ink and film. So it is cheap per pad if many are made, and not obviously cheap for one glove.
- Silver screen-printing inks for PET exist as catalogue products **[src: Sigma-Aldrich 901769, Ossila AG-510]**. No price was looked up. Silver ink is the item most likely to decide whether this is cheap.
- A carbon ink would be cheaper than silver and conducts much worse **[est]**. Not looked into.

**What could go wrong [est]:**

- **Fine lines.** The stripes are 1 mm wide, which hand screen printing should manage. The leads in the Voltera drawing are 0.25 mm with 0.25 mm gaps, which is fine work for a hand-pulled screen. The leads would probably have to be redrawn wider, which makes the tails wider.
- **Curing heat.** PET softens with heat, so the ink has to be one that cures at a temperature the film survives **[src: search summary; check the ink's data sheet]**.
- It is a skill. The first few prints are likely to be scrap.
- The same open problems as the Voltera route remain: the leads need an insulating cover, and the tails still have to be joined to the board.

## 2b. Printing through a cut stencil

**What it is [est: the user's note was only "screen printing stencil something"].** The same idea as section 2 without the light-sensitive step. The stripe pattern is cut as slots in a thin sheet (plastic film or sticky vinyl). The sheet is laid on the film, ink is spread across it with a blade, and the sheet is lifted off.

**Here.** The university laser (Epilog Fusion M2) cannot cut copper but can cut thin plastic film, so the stencil could be made the same way as the acrylic jig **[est: not checked with the Rapid Prototyping Centre]**. The stripe drawings would be the cut file.

**Is it cheap?** Cheaper to start than a screen: no frame, mesh, emulsion or light. The ink is still the main cost and its price was not looked up.

**What could go wrong [est]:**

- Ink creeps under the edge of a stencil that is not stuck down, which blurs the lines. A sticky-backed stencil helps.
- The stencil for a finger pad is 32 slots with thin strips of film between them, which is floppy and easy to distort.
- 1 mm stripes are plausible. Leads 0.25 mm wide are about the width of the laser's own cut, so the leads would need to be much wider, or be wires joined to the stripes at the pad edge.

## 3. Connecting a flexible tail to the board

"No one best solution" **[user]**. The options named, and how each would apply here:

### 3a. Stiffener and a flat-cable socket

**What it is.** The end of the tail is thickened with a strip of stiff film so it can be pushed into a clamp-type socket on the board. This is what the flex pad designs and the flat-cable board (`hardware/forearm-board/`) already assumed.

**Here.** A printed-silver tail could be made the same way if the ink survives the socket's contacts and the tail end is the right thickness. That is question 7 of the Voltera enquiry. It would mean going back to a board with sockets instead of the hand-wired board's solder holes.

**Cheap?** The sockets are cheap parts already in the old parts list. The cost is a board redraw.

### 3b. Z-axis tape (anisotropic conductive tape or film)

**What it is.** A double-sided sticky tape filled with tiny conductive particles spaced apart from each other. Squeezed between two surfaces it conducts through its thickness, from one surface to the other, and not sideways along the tape **[user]**. So one strip laid across a whole row of contacts connects each contact to the one facing it without shorting neighbours together.

**Here.** It could join a printed tail (or a flex tail) straight onto a row of pads on the board, or onto a short piece of flat cable, with no socket and no solder. That would also be a way to make the join the short-tail version needs.

**Cheap?** For a test, yes: a 2 x 6 inch strip of 3M 9703 is US$6.95 from Adafruit; a 1/4 inch x 36 yard roll is about US$68 to US$92 **[src: distributor listings found by search on 2026-11-30, pages not opened one by one; prices differ between sellers]**.

**Limits [est: from memory of the 3M 9703 data sheet, must be checked before use]:**

- It needs a minimum gap between neighbouring contacts, about 0.4 mm, and a minimum contact area. The 0.25 mm gaps at the end of the drawn tails are too fine; the tail ends would have to fan out to a wider spacing.
- Each joint has more resistance than a soldered one. Probably harmless next to the Velostat, but not measured.
- It is a sticky tape, not a clamp. On a part that bends with the wrist the joint should be held down mechanically as well.
- There is also a heat-bonded kind (anisotropic conductive film) used in factories for display cables. It needs a hot press, so it is not a bench method.

### 3c. Amphenol flex connectors

Amphenol sells several families of flex-to-board connectors, among them FlexFast and FlexLock, where the flex is pushed directly into a board-mounted connector **[src: Mouser and Avnet product pages found by search]**. They are aimed at car electronics. Which product the person meant by "FPC flex connect system" is not known, and neither is whether any of them accepts printed silver on PET, or what they cost. Worth asking the person for the exact name.

### 3d. Conductive adhesive

**What it is.** A glue filled with silver that conducts in every direction, used in place of solder: a dot on each contact, then cure.

**Here.** It could bond each printed lead to a pad on the board. Because it conducts sideways too, every dot has to stay separate from its neighbour, which is slow by hand for 237 lines and risky at fine spacing **[est]**. It suits a few wide contacts better than a dense tail.

**Cheap?** Not looked up.

## 4. A Voltera NOVA on campus: the Waterloo Microfluidics Laboratory

The user was also given two names: "NOVA" and "Microfluidics lab, Carolyn Ren" **[user]**. Looked up 2026-11-30:

- **NOVA is Voltera's own printer**, the machine their printing service runs on. It writes ink directly from a nozzle onto film. Print area about 220 x 300 mm; minimum trace about 0.1 mm depending on ink and nozzle; Voltera does not publish its price **[src: voltera.io spec pages, via search]**.
- **The Waterloo Microfluidics Laboratory (WML)** is a research group in Mechanical and Mechatronics Engineering, directed by Professor Carolyn Ren. It works on microfluidic wearables such as soft-robotic compression sleeves **[src: the lab's site]**.
- **The lab works with Voltera and uses a Voltera printer** to make flexible electronics and soft sensors for its wearables **[src: University of Waterloo news story, 2026, as summarised by search; page not opened]**.

**How it would be used.** If the lab let the user print on its machine, or printed for them, the pad sheets could be made on campus instead of through Voltera's paid service. The drawings in `hardware/printed-pad/out/` are already sized for that machine's bed.

**Is it cheap?** Unknown. It depends on whether the lab gives access to a student outside the group, and who pays for ink and film. Nothing found says they do. The same design problems remain either way: an insulating cover over the leads, and the join to the board.

**Next step if wanted (Proposed, not done):** ask the lab, through the contact on its site, whether a student project can get a few sheets printed or get time on the printer. They also make soft sensors for wearables, so they may have a view on how to connect printed tails to a board.

## Side by side

| Option | What it would replace | Cost known? | Main doubt |
|---|---|---|---|
| Hand-laid wires (current plan) | n/a | About C$25 of wire and tape in the cart **[src: `HANDOFF.md`]** | Untested; 237 wires to solder |
| Voltera printing | Laying wires | No, awaiting a quote | Price; join to the board; leads need a cover |
| Screen printing it yourself | Voltera | No (ink price not found) | Up-front kit, fine leads, a skill to learn |
| Printing through a cut stencil | Voltera | No (ink price not found) | Blurred edges; leads too fine for it |
| Flex circuit | All of the above | Yes: US$140 to 176 quoted, "about 300" **[user]** | Already ruled out on price |
| Stiffener + socket | Soldering wires into the board | Sockets cheap; needs a board redraw | Whether printed silver survives a socket |
| Z-axis tape | Sockets and solder | Yes for a test strip: US$6.95 **[src]** | Minimum spacing; holding the joint down |
| Amphenol flex connector | Sockets | No | Which product; whether it takes printed ink |
| Conductive adhesive | Solder | No | Slow and easy to bridge at fine spacing |

## What this suggests (Proposed, not acted on)

- None of it is a reason to stop the hand-made test patch, which is nearly free and already under way.
- If printed pads go ahead (Voltera or screen printed), z-axis tape is the cheapest thing named for the join and is worth one small test strip.
- Add to the Voltera questions: whether their silver works with z-axis tape or a flat-cable socket.

## Sources

- Flex quotes: `docs/notebook.md`, entry of 2026-11-25.
- 3M 9703 prices: [Adafruit product 1656](https://www.adafruit.com/products/1656), [Hisco](https://www.hisco.com/Product/7000048795-31180), [EMS Diasum](https://www.emsdiasum.com/z-axis-electrically-conductive-3m-double-sided-tape-9703), [3M product page](https://3m.com/3M/en_US/p/d/b10167835).
- Amphenol: [FlexFast at Avnet](https://my.avnet.com/abacus/products/new-products/npi/amphenol-cs-flexfast-flex-to-board-connectors/), [FlexLock at Mouser](https://www.mouser.in/new/amphenol/amphenol-flexlock-connectors).
- NOVA and the lab: [Voltera NOVA specifications](https://www.voltera.io/product/specs), [Waterloo Microfluidics Laboratory](https://uwaterloo.ca/waterloo-microfluidics-laboratory/), [Waterloo news: soft-robotic wearables for cancer recovery](https://uwaterloo.ca/news/developing-soft-robotic-wearable-solutions-cancer-recovery).
- Silver screen inks: [Sigma-Aldrich 901769](https://sigmaaldrich.com/RE/en/product/aldrich/901769), [Ossila AG-510](https://www.ossila.com/products/ag-510-silver-paste), [Georgia Tech handout on screen printing with conductive ink](https://steam.ceismc.gatech.edu/wp-content/uploads/2024/07/Screenprinting-and-TEI.pdf).
