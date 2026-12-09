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
      <div className="io-card in">
        <span className="k">
          <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2 8h8M7 4.5 10.5 8 7 11.5M13.5 3v10" /></svg>
          takes in
        </span>
        <ul>{input.map((x) => <li key={x}>{x}</li>)}</ul>
      </div>
      <span className="io-arrow" aria-hidden="true">
        <svg viewBox="0 0 16 16"><path d="M3 8h10M9.5 4.5 13 8l-3.5 3.5" /></svg>
      </span>
      <div className="io-card out">
        <span className="k">
          <svg viewBox="0 0 16 16" aria-hidden="true"><path d="M2.5 3v10M6 8h8M11 4.5 14.5 8 11 11.5" /></svg>
          gives back
        </span>
        <ul>{output.map((x) => <li key={x}>{x}</li>)}</ul>
      </div>
    </div>
  );
}

/**
 * Headline numbers as small bar comparisons. Each item: the big value, what it is, and optionally two bars
 * [name, number, text shown] drawn to the same scale: the first grey (before, or the thing compared against),
 * the second in colour (after, or the result).
 */
type Bar = [name: string, value: number, text: string];
export function Stats({ items }: { items: [string, string, [Bar, Bar]?][] }) {
  return (
    <div className="stats">
      {items.map(([v, l, bars]) => {
        const max = bars ? Math.max(bars[0][1], bars[1][1]) : 1;
        return (
          <div className="stat" key={l}>
            <div className="v">{v}</div>
            <div className="l">{l}</div>
            {bars ? (
              <div className="bars">
                {bars.map(([name, value, text], i) => (
                  <div className={`bar-row ${i ? "b" : "a"}`} key={name}>
                    <span className="name">{name}</span>
                    <span className="track">
                      <span className="fill" style={{ width: `${Math.max((value / max) * 100, 1.5)}%` }} />
                    </span>
                    <span className="num">{text}</span>
                  </div>
                ))}
              </div>
            ) : null}
          </div>
        );
      })}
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
