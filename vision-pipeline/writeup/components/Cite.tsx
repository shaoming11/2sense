import fs from "node:fs";
import path from "node:path";
import { REFS } from "./refs";
import CiteRef from "./CiteRef";

/**
 * Citation numbers follow the order of each key's first <Cite k="..."> in the post.
 * Read from the MDX source at build time (server components only), so moving or adding a citation
 * renumbers everything, and the bibliography never drifts from the text.
 */
let ORDER: string[] | null = null;
function order(): string[] {
  if (ORDER) return ORDER;
  const src = fs.readFileSync(path.join(process.cwd(), "content", "writeup.mdx"), "utf8");
  const seen: string[] = [];
  for (const m of src.matchAll(/<Cite\s+k="([^"]+)"/g)) {
    for (const k of m[1].split(/\s+/)) {
      if (!REFS[k]) throw new Error(`<Cite k="${k}"> has no entry in components/refs.ts`);
      if (!seen.includes(k)) seen.push(k);
    }
  }
  ORDER = seen;
  return seen;
}

export function Cite({ k }: { k: string }) {
  const keys = k.split(/\s+/);
  const nums = keys.map((key) => ({ key, n: order().indexOf(key) + 1 })).sort((a, b) => a.n - b.n);
  return (
    <sup className="cite">
      [
      {nums.map(({ key, n }, i) => (
        <span key={key}>
          {i > 0 ? ", " : ""}
          <CiteRef n={n} href={`#ref-${key}`} title={REFS[key].title} authors={REFS[key].authors} note={REFS[key].note} />
        </span>
      ))}
      ]
    </sup>
  );
}

export function Bibliography() {
  return (
    <ol className="refs">
      {order().map((key) => {
        const r = REFS[key];
        return (
          <li key={key} id={`ref-${key}`}>
            {r.authors ? <>{r.authors}, </> : null}
            <em>{r.title}</em>
            {r.note ? <>, {r.note}</> : null}.{" "}
            {r.links.map(([label, url], i) => (
              <span key={url}>
                {i > 0 ? " · " : ""}
                <a href={url} target="_blank" rel="noopener noreferrer">
                  {label}
                </a>
              </span>
            ))}
          </li>
        );
      })}
    </ol>
  );
}
