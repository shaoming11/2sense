"use client";

import { useEffect, useState } from "react";

type H = { id: string; text: string; level: number };

/**
 * Left table of contents and right-edge progress ticks, built from the article's own headings
 * (h2, h3, h4 that are direct children of the article; notebook entry titles are not).
 * h3s show under the h2 being read, h4s under the h3 being read.
 */
export default function Toc() {
  const [heads, setHeads] = useState<H[]>([]);
  const [active, setActive] = useState<string>("");

  useEffect(() => {
    const SEL = ".prose > h2[id], .prose > h3[id], .prose > h4[id]";
    const els = Array.from(document.querySelectorAll<HTMLElement>(SEL));
    // eslint-disable-next-line react-hooks/set-state-in-effect
    setHeads(els.map((e) => ({ id: e.id, text: e.textContent ?? "", level: Number(e.tagName[1]) })));
    const onScroll = () => {
      // re-query each time: the article can re-render (hot reload) and leave old nodes detached
      const live = Array.from(document.querySelectorAll<HTMLElement>(SEL));
      let cur = live[0]?.id ?? "";
      for (const e of live) if (e.getBoundingClientRect().top < 140) cur = e.id;
      setActive(cur);
    };
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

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

  return (
    <>
      <nav className="toc" aria-label="contents">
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
