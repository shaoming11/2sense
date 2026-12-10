"use client";

import { useEffect, useRef, useState } from "react";

type H = { id: string; text: string; level: number };

/**
 * The floating section bar, the contents list in the left margin and the right-edge progress ticks, built from the article's own headings
 * (h2, h3, h4 that are direct children of the article; notebook entry titles are not).
 * The bar shows the part being read, steps to the previous or next one, and opens the contents on a click:
 * every h2, with the h3s under the h2 being read and the h4s under the h3 being read.
 */
export default function Toc() {
  const [heads, setHeads] = useState<H[]>([]);
  const [active, setActive] = useState<string>("");
  const [shown, setShown] = useState(false); // past the title block
  const [open, setOpen] = useState(false);
  const bar = useRef<HTMLElement>(null);
  const list = useRef<HTMLOListElement>(null);

  useEffect(() => {
    const SEL = ".prose > h2[id], .prose > h3[id], .prose > h4[id]";
    const els = Array.from(document.querySelectorAll<HTMLElement>(SEL));
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setHeads(els.map((e) => ({ id: e.id, text: e.textContent ?? "", level: Number(e.tagName[1]) })));
    const onScroll = () => {
      // re-query each time: the article can re-render (hot reload) and leave old nodes detached
      const live = Array.from(document.querySelectorAll<HTMLElement>(SEL));
      let cur = live[0]?.id ?? "";
      // the part being read: the last heading scrolled past the top, or the first one sitting in the top of the window
      // (so a section title and the subsection right under it read as the section, not the subsection)
      for (const e of live) {
        const t = e.getBoundingClientRect().top;
        if (t >= 140) break;
        cur = e.id;
        if (t >= 0) break;
      }
      setActive(cur);
      setShown(!!live[0] && live[0].getBoundingClientRect().top < 140);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  // opening the contents brings the part being read into view inside the list
  useEffect(() => {
    const el = list.current;
    const cur = el?.querySelector<HTMLElement>("[data-here]");
    if (open && el && cur) el.scrollTop = cur.offsetTop - el.clientHeight / 2 + cur.offsetHeight / 2;
  }, [open]);

  // the contents close on Escape or a press anywhere else
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    const onDown = (e: PointerEvent) => !bar.current?.contains(e.target as Node) && setOpen(false);
    window.addEventListener("keydown", onKey);
    window.addEventListener("pointerdown", onDown);
    return () => {
      window.removeEventListener("keydown", onKey);
      window.removeEventListener("pointerdown", onDown);
    };
  }, [open]);

  const activeIdx = heads.findIndex((h) => h.id === active);
  const ancestor = (level: number) => {
    for (let i = activeIdx; i >= 0; i--) {
      if (heads[i].level === level) return heads[i].id;
      if (heads[i].level < level) return "";
    }
    return "";
  };
  const activeH2 = ancestor(2);
  const activeH3 = ancestor(3);

  const visible: H[] = [];
  let curH2 = "";
  let curH3 = "";
  for (const h of heads) {
    if (h.level === 2) {
      curH2 = h.id;
      curH3 = "";
      visible.push(h);
    } else if (h.level === 3) {
      curH3 = h.id;
      if (curH2 === activeH2) visible.push(h);
    } else if (curH2 === activeH2 && curH3 && curH3 === activeH3) visible.push(h);
  }

  const onPath = (id: string) => id === active || id === activeH2 || id === activeH3;
  const ticks = heads.filter((h) => h.level < 4);
  const tickActive = activeH3 || activeH2;
  const tickIdx = ticks.findIndex((h) => h.id === tickActive);

  const here = activeIdx >= 0 ? heads[activeIdx] : undefined; // the deepest heading being read
  // previous and next step through the main sections only (the top heading level the page has: h2 on the post)
  const topLevel = heads.reduce((m, h) => Math.min(m, h.level), 9);
  const mains = heads.filter((h) => h.level === topLevel);
  const mainIdx = mains.findIndex((h) => h.id === ancestor(topLevel));
  const go = (h?: H) => {
    if (!h) return;
    setOpen(false);
    document.getElementById(h.id)?.scrollIntoView({ block: "start" });
    history.replaceState(null, "", `#${h.id}`);
  };

  return (
    <>
      <nav ref={bar} className={`secnav${shown && here ? " shown" : ""}`} aria-label="contents">
        <button type="button" className="sn-arrow" aria-label="previous section" disabled={mainIdx <= 0} onClick={() => go(mains[mainIdx - 1])}>
          <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M10 3 5 8l5 5" /></svg>
        </button>
        <button type="button" className="sn-title" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
          <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M3 4.5h10M3 8h10M3 11.5h10" /></svg>
          <span>{here?.text}</span>
        </button>
        <button type="button" className="sn-arrow" aria-label="next section" disabled={mainIdx < 0 || mainIdx >= mains.length - 1} onClick={() => go(mains[mainIdx + 1])}>
          <svg viewBox="0 0 16 16" aria-hidden="true"><path d="m6 3 5 5-5 5" /></svg>
        </button>
        {/* always in the page so it can ease open and shut; data-lenis-prevent lets the wheel scroll it on a site
            that runs the Lenis smooth scroller, which otherwise takes every wheel event for the page */}
        <ol ref={list} className={`sn-list${open ? " open" : ""}`} aria-hidden={!open} data-lenis-prevent>
          {visible.map((h) => (
            <li key={h.id} className={h.level === 3 ? "sub" : h.level === 4 ? "sub2" : ""}>
              <a
                href={`#${h.id}`}
                className={onPath(h.id) ? "active" : ""}
                data-here={h.id === active ? "" : undefined}
                tabIndex={open ? 0 : -1}
                onClick={() => setOpen(false)}
              >
                {h.text}
              </a>
            </li>
          ))}
        </ol>
      </nav>
      <nav className="toc" aria-label="contents, in the margin">
        <ol>
          {visible.map((h) => (
            <li key={h.id} className={h.level === 3 ? "sub" : h.level === 4 ? "sub2" : ""}>
              <a href={`#${h.id}`} className={onPath(h.id) ? "active" : ""}>
                {h.text}
              </a>
            </li>
          ))}
        </ol>
      </nav>
      <div className="ticks" aria-hidden>
        {ticks.map((h, i) => (
          <a
            key={h.id}
            href={`#${h.id}`}
            title={h.text}
            className={[h.level === 3 ? "sub" : "", i < tickIdx ? "done" : "", i === tickIdx ? "active" : ""].join(" ")}
          />
        ))}
      </div>
    </>
  );
}
