"use client";

import { useId, useLayoutEffect, useRef, useState } from "react";

/**
 * One citation number. Hovering it (or tabbing to it) shows the reference in a small box, so the reader doesn't have
 * to jump to the bibliography to see what is being cited. Clicking still goes to the bibliography entry.
 */
export default function CiteRef({ n, href, title, authors, note }: { n: number; href: string; title: string; authors?: string; note?: string }) {
  const [open, setOpen] = useState(false);
  const [shift, setShift] = useState(0);
  const box = useRef<HTMLSpanElement>(null);
  const id = useId();

  // keep the box inside the viewport
  useLayoutEffect(() => {
    if (!open || !box.current) return;
    const r = box.current.getBoundingClientRect();
    const over = r.right - (window.innerWidth - 12);
    if (over > 0) setShift((s) => s - over);
    else if (r.left < 12) setShift((s) => s + (12 - r.left));
  }, [open]);

  const show = () => {
    setShift(0);
    setOpen(true);
  };
  const hide = () => setOpen(false);

  return (
    <span className="cite-ref" onMouseEnter={show} onMouseLeave={hide}>
      <a href={href} aria-describedby={open ? id : undefined} onFocus={show} onBlur={hide}>
        {n}
      </a>
      {open ? (
        <span className="term-box cite-box" id={id} role="tooltip" ref={box} style={{ transform: `translateX(${shift}px)` }}>
          <span className="term-name">{title}</span>
          {[authors, note].filter(Boolean).join(", ")}
        </span>
      ) : null}
    </span>
  );
}
