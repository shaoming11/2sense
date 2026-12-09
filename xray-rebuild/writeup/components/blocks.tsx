import type { ReactNode } from "react";

/** A figure: an image, a video, or a diagram (children). `wide` breaks out of the prose column. */
export function Figure({
  src,
  video,
  youtube,
  poster,
  alt = "",
  caption,
  wide,
  children,
}: {
  src?: string;
  video?: string;
  /** a YouTube video id: the player is embedded, not linked */
  youtube?: string;
  poster?: string;
  alt?: string;
  caption?: ReactNode;
  wide?: boolean;
  children?: ReactNode;
}) {
  return (
    <figure className={`figure${wide ? " wide" : ""}`}>
      {video ? (
        <video src={video} poster={poster} controls muted loop playsInline preload="metadata" />
      ) : youtube ? (
        <iframe
          src={`https://www.youtube-nocookie.com/embed/${youtube}`}
          title={alt || "YouTube video"}
          loading="lazy"
          allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share"
          referrerPolicy="strict-origin-when-cross-origin"
          allowFullScreen
        />
      ) : src ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={src} alt={alt} loading="lazy" />
      ) : (
        <div className="diagram">{children}</div>
      )}
      {caption ? <figcaption>{caption}</figcaption> : null}
    </figure>
  );
}

/** A visible placeholder for something not made yet (a clip, a number, a section). */
export function Todo({ children, kind = "todo" }: { children: ReactNode; kind?: string }) {
  return (
    <div className="todo">
      <span className="tag">{kind}</span>
      {children}
    </div>
  );
}

export function Callout({ label, children }: { label?: string; children: ReactNode }) {
  return (
    <div className="callout">
      {label ? <span className="label">{label}</span> : null}
      {children}
    </div>
  );
}

/** Input and output of a stage, side by side. */
export function IO({ input, output }: { input: string[]; output: string[] }) {
  return (
    <div className="io">
      <div>
        <span className="k">takes in</span>
        <ul>{input.map((x) => <li key={x}>{x}</li>)}</ul>
      </div>
      <div>
        <span className="k">gives back</span>
        <ul>{output.map((x) => <li key={x}>{x}</li>)}</ul>
      </div>
    </div>
  );
}

export function Stats({ items }: { items: [string, string][] }) {
  return (
    <div className="stats">
      {items.map(([v, l]) => (
        <div className="stat" key={l}>
          <div className="v">{v}</div>
          <div className="l">{l}</div>
        </div>
      ))}
    </div>
  );
}

export function Pill({ kind, children }: { kind: "gpu" | "local" | "miss" | "met" | "open"; children: ReactNode }) {
  return <span className={`pill ${kind}`}>{children}</span>;
}

/** One notebook entry: date, title, and observed → affected → changed → result. */
export function Entry({ date, title, children }: { date: string; title: string; children: ReactNode }) {
  return (
    <div className="entry">
      <div className="date">{date}</div>
      <h4>{title}</h4>
      {children}
    </div>
  );
}

/** A collapsed aside the reader can open: a tangent, an alternative that was tried, extra detail. */
export function More({ summary, children }: { summary: string; children: ReactNode }) {
  return (
    <details className="more">
      <summary>{summary}</summary>
      <div className="more-body">{children}</div>
    </details>
  );
}

export function TableWrap({ children }: { children: ReactNode }) {
  return <div className="table-wrap">{children}</div>;
}
