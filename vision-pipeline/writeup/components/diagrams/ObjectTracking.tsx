import "./ObjectTracking.css";

/**
 * Object tracking as a flow of real panels from one OakInk2 run (frame 360), each titled after the subsection
 * that explains it and linking there. Panels: public/media/obj/*.jpg, made from the run's saved masks, depth,
 * meshes and the final overlay.
 */
const COL = [8, 238, 468, 698];
const W = 196;
const IH = 111; // 848x480 frames at width 196
const R1 = 58;
const R2 = 300;

const F = "var(--font-sans)";
const MONO = "var(--font-mono)";

function Label({ x, y, n, text }: { x: number; y: number; n: number; text: string }) {
  return (
    <g>
      <circle cx={x + 8} cy={y - 4} r={8} fill="var(--ink)" />
      <text x={x + 8} y={y - 0.5} textAnchor="middle" fontSize={10.5} fontWeight={600} fill="#fff" fontFamily={MONO}>
        {n}
      </text>
      <text x={x + 22} y={y} fontSize={12} fill="var(--muted)" fontFamily={F}>
        {text}
      </text>
    </g>
  );
}

function Panel({ x, y, src, alt }: { x: number; y: number; src: string; alt: string }) {
  const id = `ot-clip-${x}-${y}`;
  return (
    <g>
      <clipPath id={id}>
        <rect x={x} y={y} width={W} height={IH} rx={7} />
      </clipPath>
      <image href={src} x={x} y={y} width={W} height={IH} preserveAspectRatio="xMidYMid slice" clipPath={`url(#${id})`}>
        <title>{alt}</title>
      </image>
      <rect x={x} y={y} width={W} height={IH} rx={7} fill="none" stroke="var(--rule)" />
    </g>
  );
}

function Caption({ x, y, title, href, lines }: { x: number; y: number; title: string; href: string; lines: string[] }) {
  return (
    <g>
      <a href={href} className="ot-link">
        <text x={x} y={y} fontSize={13.5} fontWeight={600} fontFamily={F} fill="var(--ink)" textDecoration="underline">
          {title}
        </text>
      </a>
      {lines.map((l, i) => (
        <text key={l} x={x} y={y + 16 + i * 15} fontSize={12} fontFamily={F} fill="var(--muted)">
          {l}
        </text>
      ))}
    </g>
  );
}

export default function ObjectTracking() {
  const cx = (c: number) => COL[c] + W / 2;
  const cap1 = R1 + IH + 20;
  const cap2 = R2 + IH + 20;
  return (
    <svg
      viewBox="0 0 900 520"
      width="100%"
      role="img"
      aria-label="Object tracking on one frame: the input frame; masks of the handled objects from Hands23 and SAM 2; each object classified rigid or deformable; a metric depth map; 3D meshes from SAM 3D Objects; the pose of each object drawn back onto the video; and the output data per object."
      fontFamily={F}
    >
      <style>{`.ot-link text { cursor: pointer; text-decoration-color: var(--rule); } .ot-link:hover text { fill: var(--inferred); }`}</style>
      <defs>
        <marker id="ot-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,1 L9,5 L0,9" fill="none" stroke="var(--muted)" strokeWidth={1.5} />
        </marker>
      </defs>

      {/* row 1 */}
      <Label x={COL[0]} y={R1 - 12} n={1} text="the video" />
      <Panel x={COL[0]} y={R1} src="/media/obj/frame.jpg" alt="input frame: two hands holding a jar and its lid" />
      <Caption x={COL[0]} y={cap1} title="input" href="#object-tracking" lines={["one frame of the clip", "(OakInk2, frame 360)"]} />

      <Label x={COL[1]} y={R1 - 12} n={2} text="masks" />
      <Panel x={COL[1]} y={R1} src="/media/obj/masks.jpg" alt="the jar (cyan) and lid (amber) masked" />
      <Caption
        x={COL[1]}
        y={cap1}
        title="which objects are handled"
        href="#which-objects-are-handled-hands23--sam-2"
        lines={["Hands23 finds what's touched,", "SAM 2 outlines it every frame"]}
      />

      <Label x={COL[2]} y={R1 - 12} n={5} text="mesh" />
      <rect x={COL[2]} y={R1} width={W} height={IH} rx={7} fill="#fff" />
      <Panel x={COL[2]} y={R1} src="/media/obj/mesh.jpg" alt="3D meshes of the jar and lid" />
      <Caption x={COL[2]} y={cap1} title="shape" href="#shape-sam-3d-objects" lines={["SAM 3D Objects: a full mesh", "from one clean, hand-free frame"]} />

      <Label x={COL[3]} y={R1 - 12} n={6} text="pose, drawn back on" />
      <Panel x={COL[3]} y={R1} src="/media/obj/pose.jpg" alt="the jar's mesh points drawn at its estimated pose on the frame" />
      <Caption
        x={COL[3]}
        y={cap1}
        title="pose"
        href="#pose-megapose-to-start-then-follow-points"
        lines={["MegaPose starts it, then points", "on the object are followed"]}
      />

      {/* row 2 */}
      <Label x={COL[0]} y={R2 - 12} n={4} text="depth map" />
      <Panel x={COL[0]} y={R2} src="/media/obj/depth.jpg" alt="metric depth map: near is red, far is blue" />
      <Caption x={COL[0]} y={cap2} title="depth" href="#camera-and-world-frame" lines={["Metric3D, metres per pixel;", "wrong on glass (the test tube)"]} />

      <Label x={COL[1]} y={R2 - 12} n={3} text="rigid or deformable?" />
      <rect x={COL[1]} y={R2} width={W} height={IH} rx={7} fill="#fff" stroke="var(--rule)" />
      {[
        { c: "#29c7eb", t: "jar → rigid", s: "mesh + pose" },
        { c: "#ffab3d", t: "lid → rigid", s: "mesh + pose" },
        { c: "var(--muted)", t: "towel → deformable", s: "mask + depth only" },
      ].map((r, i) => (
        <g key={r.t}>
          <circle cx={COL[1] + 16} cy={R2 + 24 + i * 33} r={5} fill={r.c} />
          <text x={COL[1] + 28} y={R2 + 28 + i * 33} fontSize={13} fontWeight={600} fill="var(--ink)">
            {r.t}
          </text>
          <text x={COL[1] + 28} y={R2 + 42 + i * 33} fontSize={11.5} fill="var(--muted)" fontFamily={MONO}>
            {r.s}
          </text>
        </g>
      ))}
      <Caption
        x={COL[1]}
        y={cap2}
        title="classify"
        href="#classify-as-rigid-or-deformable"
        lines={["only rigid things become solid", "bodies in the simulation"]}
      />

      <Label x={COL[3]} y={R2 - 12} n={7} text="output, per object" />
      <rect x={COL[3]} y={R2} width={W} height={150} rx={7} fill="var(--surface)" />
      {[
        ["found_0", "jar"],
        ["class", "rigid"],
        ["mesh", "13.7×13.1×12.4 cm"],
        ["mask", "776 frames"],
        ["pose", "776 × 4×4"],
        ["held", "776 × yes/no"],
        ["rests on", "table plane"],
      ].map(([k, v], i) => (
        <text key={k} x={COL[3] + 12} y={R2 + 22 + i * 18} fontSize={11.5} fontFamily={MONO} fill={i === 0 ? "var(--ink)" : "var(--body)"}>
          <tspan fill="var(--muted)">{k.padEnd(9, " ")}</tspan>
          {v}
        </text>
      ))}

      {/* the order of the stages: each numbered panel's outline lights in turn (ObjectTracking.css) */}
      {[
        [COL[0], R1, IH, 1],
        [COL[1], R1, IH, 2],
        [COL[1], R2, IH, 3],
        [COL[0], R2, IH, 4],
        [COL[2], R1, IH, 5],
        [COL[3], R1, IH, 6],
        [COL[3], R2, 150, 7],
      ].map(([x, y, h, n]) => (
        <rect
          key={n}
          className={`ot-hl ot-h${n}`}
          x={x - 4}
          y={y - 4}
          width={W + 8}
          height={h + 8}
          rx={9}
          fill="none"
          stroke="var(--ink)"
          strokeWidth={2}
          aria-hidden="true"
        />
      ))}

      {/* arrows */}
      <g stroke="var(--muted)" strokeWidth={1.4} fill="none" markerEnd="url(#ot-arrow)">
        <path d={`M${COL[0] + W + 3},${R1 + IH / 2} H${COL[1] - 4}`} />
        <path d={`M${COL[2] + W + 3},${R1 + IH / 2} H${COL[3] - 4}`} />
        <path d={`M${cx(0)},${cap1 + 40} V${R2 - 30}`} />
        <path d={`M${cx(1)},${cap1 + 40} V${R2 - 30}`} />
        <path d={`M${COL[1] + W + 3},${R2 + IH / 2} C${COL[2] + 30},${R2 + IH / 2} ${cx(2) - 40},${R2 - 20} ${cx(2) - 40},${cap1 + 42}`} />
        <path d={`M${cx(3)},${cap1 + 40} V${R2 - 30}`} />
        {/* depth feeds shape (size) and pose (distance) */}
        <path d={`M${cx(0)},${cap2 + 40} V${490} H${cx(2) + 30} V${cap1 + 42}`} />
        <path d={`M${cx(2) + 30},${490} H${COL[3] - 17} V${R1 + IH - 14} H${COL[3] - 4}`} />
      </g>
      <text x={cx(1) + 18} y={508} fontSize={12} fill="var(--muted)" textAnchor="middle">
        depth sets each object&apos;s size and distance
      </text>
    </svg>
  );
}
