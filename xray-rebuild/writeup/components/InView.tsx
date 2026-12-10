"use client";

import { useEffect, useRef, type ReactNode } from "react";

/**
 * Holds the animations inside it at their first frame until the block scrolls into view, runs them while it is in
 * view, and pauses them when it leaves (components/diagrams/motion.css reads the two attributes).
 * With no JavaScript neither attribute is ever set, so the animations simply run from page load.
 */
export default function InView({ className, children }: { className?: string; children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const el = ref.current;
    if (!el || typeof IntersectionObserver === "undefined") return;
    el.setAttribute("data-armed", "");
    const io = new IntersectionObserver(([e]) => el.toggleAttribute("data-run", e.isIntersecting), { threshold: 0.3 });
    io.observe(el);
    return () => {
      io.disconnect();
      el.removeAttribute("data-armed");
      el.removeAttribute("data-run");
    };
  }, []);
  return (
    <div className={className} ref={ref}>
      {children}
    </div>
  );
}
