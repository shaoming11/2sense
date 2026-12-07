import Writeup from "@/content/writeup.mdx";
import Toc from "@/components/Toc";

export default function Page() {
  return (
    <main className="page">
      <header className="hero">
        <h1>motion capture that works under occlusion</h1>
        <p className="dek">
          i built a video pipeline that turns one egocentric camera into 3D hands, objects and a replay in simulation,
          and keeps tracking the hands when they are hidden.
        </p>
        <div className="byline">
          <span>shao</span>
          <span>december 2026</span>
        </div>
        <span className="status">v1 draft · pipeline still changing · numbers as of 7 dec 2026</span>
      </header>
      <Toc />
      <article className="prose">
        <Writeup />
      </article>
      <footer className="footer">built with open research code. MANO and SMPL-X are research-licensed: non-commercial.</footer>
    </main>
  );
}
