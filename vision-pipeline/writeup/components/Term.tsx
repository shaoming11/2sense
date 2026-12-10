"use client";

import { useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import { GLOSSARY } from "./glossary";

/** A term the reader can click to open a short plain-language explanation (from components/glossary.ts). */
export default function Term({ t, children }: { t: string; children?: ReactNode }) {
  const entry = GLOSSARY[t];
  const [open, setOpen] = useState(false);
  const [shift, setShift] = useState(0);
  const wrap = useRef<HTMLSpanElement>(null);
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

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (wrap.current && !wrap.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  if (!entry) throw new Error(`<Term t="${t}"> has no entry in components/glossary.ts`);

  return (
    <span className="term" ref={wrap}>
      <button
        type="button"
        className="term-btn"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => {
          setShift(0);
          setOpen((o) => !o);
        }}
      >
        {children ?? entry.name}
      </button>
      {open ? (
        <span className="term-box" id={id} role="note" ref={box} style={{ transform: `translateX(${shift}px)` }}>
          <span className="term-name">{entry.name}</span>
          {entry.body}
        </span>
      ) : null}
    </span>
  );
}
