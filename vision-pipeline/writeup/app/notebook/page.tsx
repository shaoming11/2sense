import type { Metadata } from "next";
import Link from "next/link";
import Notebook from "@/content/notebook.mdx";
import Toc from "@/components/Toc";

export const metadata: Metadata = {
  title: "Notebook · Motion capture that works under occlusion",
  description: "The day-by-day log behind the writeup: what I noticed, what it broke, what I changed, and how much it moved.",
};

export default function Page() {
  return (
    <main className="page">
      <Link className="back" href="/">
        <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M14 8H2M7 3 2 8l5 5" /></svg>
        The writeup
      </Link>
      <header className="hero">
        <h1>Notebook</h1>
        <p className="dek">The day-by-day log behind &ldquo;Motion capture that works under occlusion&rdquo;.</p>
        <div className="byline">
          <span>Shaoming Wu</span>
          <span>3 to 7 Dec 2026</span>
        </div>
      </header>
      <Toc />
      <article className="prose">
        <Notebook />
      </article>
      <footer className="footer">built with open research code. MANO and SMPL-X are research-licensed: non-commercial.</footer>
    </main>
  );
}
