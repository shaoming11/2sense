import "./LeftRightCheck.css";

// The left/right check in three steps: the hands cross and the pipeline's label is in doubt;
// three sources that never saw that label say which side they see; the votes are counted.

import type { ReactNode } from "react";

type Pt = [number, number];

// Canonical 21-point hand (the same one OcclusionTypes draws): wrist at the origin, fingers pointing up,
// thumb on the left, which is a right hand seen from its back.
const HAND: Pt[] = [
  [0, 0],
  [-0.35, -0.15], [-0.6, -0.4], [-0.78, -0.62], [-0.92, -0.8],
  [-0.3, -0.9], [-0.34, -1.3], [-0.36, -1.55], [-0.38, -1.78],
  [-0.05, -0.95], [-0.05, -1.4], [-0.05, -1.68], [-0.05, -1.92],
  [0.2, -0.9], [0.24, -1.3], [0.26, -1.55], [0.28, -1.75],
  [0.42, -0.78], [0.5, -1.08], [0.55, -1.28], [0.58, -1.45],
];
const BONES: [number, number][] = [
  [0, 1], [1, 2], [2, 3], [3, 4], [0, 5], [5, 6], [6, 7], [7, 8], [0, 9], [9, 10], [10, 11], [11, 12],
  [0, 13], [13, 14], [14, 15], [15, 16], [0, 17], [17, 18], [18, 19], [19, 20], [5, 9], [9, 13], [13, 17],
];

/** The hand at a wrist position, scaled, turned by `deg` (clockwise on screen) and mirrored for a left hand. */
function place(wx: number, wy: number, s: number, deg: number, mirror = false): Pt[] {
  const a = (deg * Math.PI) / 180;
  const c = Math.cos(a);
  const sn = Math.sin(a);
  return HAND.map(([x0, y]) => {
    const x = mirror ? -x0 : x0;
    return [wx + (x * c - y * sn) * s, wy + (x * sn + y * c) * s];
  });
}

const FONT = "var(--font-sans)";
const LEFT = "var(--seen)"; // the overlays draw the left hand blue
const RIGHT = "var(--gpu)"; // and the right hand orange

function Hand({ pts, elbow, color, faint }: { pts: Pt[]; elbow: Pt; color: string; faint?: boolean }) {
  return (
    <g opacity={faint ? 0.45 : 1}>
      <line x1={elbow[0]} y1={elbow[1]} x2={pts[0][0]} y2={pts[0][1]} stroke={color} strokeWidth={9} strokeLinecap="round" opacity={0.22} />
      {BONES.map(([a, b], k) => (
        <line key={k} x1={pts[a][0]} y1={pts[a][1]} x2={pts[b][0]} y2={pts[b][1]} stroke={color} strokeWidth={1.5} strokeLinecap="round" />
      ))}
      {pts.map(([x, y], j) => (
        <circle key={j} cx={x} cy={y} r={2.6} fill={color} />
      ))}
    </g>
  );
}

function Panel({ x, n, title, caption, children }: { x: number; n: number; title: string; caption: string; children: ReactNode }) {
  return (
    <g>
      <rect x={x} y={8} width={280} height={252} rx={8} fill="#fff" stroke="var(--rule)" strokeWidth={1} />
      <circle cx={x + 28} cy={30} r={10} fill="var(--ink)" />
      <text x={x + 28} y={34.5} textAnchor="middle" fontFamily={FONT} fontSize={12} fontWeight={600} fill="#fff">
        {n}
      </text>
      <text x={x + 46} y={35} fontFamily={FONT} fontSize={15} fontWeight={600} fill="var(--ink)">
        {title}
      </text>
      {children}
      <text x={x + 140} y={246} textAnchor="middle" fontFamily={FONT} fontSize={12.5} fill="var(--muted)">
        {caption}
      </text>
    </g>
  );
}

function Tag({ x, y, w, text, fg, bg }: { x: number; y: number; w: number; text: string; fg: string; bg: string }) {
  return (
    <g>
      <rect x={x} y={y} width={w} height={22} rx={11} fill={bg} />
      <text x={x + w / 2} y={y + 15} textAnchor="middle" fontFamily={FONT} fontSize={12} fontWeight={600} fill={fg}>
        {text}
      </text>
    </g>
  );
}

function Source({ y, name, what, verdict }: { y: number; name: string; what: string; verdict: "right" | "left" | "none" }) {
  const pill =
    verdict === "right"
      ? { text: "right", fg: "#8a420a", bg: "#fbe7d3", w: 54 }
      : verdict === "left"
        ? { text: "left", fg: "#1d4ed8", bg: "#dbe7fd", w: 48 }
        : { text: "nothing here", fg: "var(--muted)", bg: "var(--surface)", w: 92 };
  return (
    <g>
      <rect x={326} y={y} width={248} height={50} rx={8} fill="var(--bg)" stroke="var(--rule)" strokeWidth={1} />
      <text x={340} y={y + 21} fontFamily={FONT} fontSize={14} fontWeight={600} fill="var(--ink)">
        {name}
      </text>
      <text x={340} y={y + 40} fontFamily={FONT} fontSize={11.5} fill="var(--muted)">
        {what}
      </text>
      <Tag x={574 - 10 - pill.w} y={y + 6} w={pill.w} text={pill.text} fg={pill.fg} bg={pill.bg} />
    </g>
  );
}

// Panel 1. The right arm comes in from the bottom right and reaches across to the left; the left arm the other way.
const A = place(112, 150, 33, -38); // the hand under test: really the right hand
const B = place(188, 154, 33, 38, true); // the other one: really the left hand

export default function LeftRightCheck() {
  return (
    <svg
      viewBox="0 0 900 270"
      role="img"
      aria-label="The left/right check in three steps. One: the hands cross, and the pipeline has labelled the hand that reached across from the right as left. Two: three sources that never saw that label are asked which side they see: Hands23 says right, MediaPipe has nothing on this frame, HaWoR says right. Three: two say right and none say left, so the frame is marked disputed."
    >
      <defs>
        <marker id="lr-arrow" viewBox="0 0 10 10" refX={9} refY={5} markerWidth={7} markerHeight={7} orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="var(--ink)" />
        </marker>
      </defs>

      {/* 1. the hands cross */}
      <Panel x={10} n={1} title="the hands cross" caption="is this one still the left hand?">
        <rect x={30} y={48} width={240} height={170} rx={4} fill="var(--surface)" fillOpacity={0.5} stroke="var(--ink)" strokeWidth={1.5} />
        <text x={38} y={64} fontFamily={FONT} fontSize={12} fill="var(--muted)">
          image frame
        </text>
        <Hand pts={B} elbow={[62, 216]} color={RIGHT} faint />
        <g className="lr-hand">
          <Hand pts={A} elbow={[238, 216]} color={LEFT} />
        </g>
        <g className="lr-tag">
          <line x1={150} y1={78} x2={104} y2={104} stroke={LEFT} strokeWidth={1} />
          <Tag x={150} y={58} w={108} text="pipeline: left" fg="#1d4ed8" bg="#dbe7fd" />
        </g>
      </Panel>

      <line x1={292} y1={134} x2={307} y2={134} stroke="var(--ink)" strokeWidth={1.4} markerEnd="url(#lr-arrow)" />

      {/* 2. three sources that never saw the label */}
      <Panel x={310} n={2} title="ask three other models" caption="none of them saw the pipeline's label">
        <g className="lr-row">
          <Source y={50} name="Hands23" what="its left/right for the box on this hand" verdict="right" />
        </g>
        <g className="lr-row lr-r2">
          <Source y={108} name="MediaPipe" what="handedness of the keypoints on it" verdict="none" />
        </g>
        <g className="lr-row lr-r3">
          <Source y={166} name="HaWoR" what="its label for the hand it drew here" verdict="right" />
        </g>
      </Panel>

      <line x1={592} y1={134} x2={607} y2={134} stroke="var(--ink)" strokeWidth={1.4} markerEnd="url(#lr-arrow)" />

      {/* 3. count */}
      <Panel x={610} n={3} title="count the votes" caption="reported per frame; nothing is relabelled yet">
        <text x={634} y={76} fontFamily={FONT} fontSize={13} fill="var(--body)">
          agree with “left”
        </text>
        <circle cx={800} cy={72} r={7} fill="none" stroke="var(--rule)" strokeWidth={1.5} />
        <circle cx={822} cy={72} r={7} fill="none" stroke="var(--rule)" strokeWidth={1.5} />
        <text x={862} y={77} textAnchor="end" fontFamily={FONT} fontSize={15} fontWeight={600} fill="var(--ink)">
          0
        </text>
        <text x={634} y={106} fontFamily={FONT} fontSize={13} fill="var(--body)">
          say “right”
        </text>
        <g className="lr-vote">
          <circle cx={800} cy={102} r={7} fill={RIGHT} />
          <circle cx={822} cy={102} r={7} fill={RIGHT} />
          <text x={862} y={107} textAnchor="end" fontFamily={FONT} fontSize={15} fontWeight={600} fill="var(--ink)">
            2
          </text>
        </g>
        <line x1={634} y1={124} x2={866} y2={124} stroke="var(--rule)" strokeWidth={1} />
        <g className="lr-dis">
          <rect x={634} y={138} width={232} height={44} rx={10} fill="#f6e3e3" />
          <text x={750} y={158} textAnchor="middle" fontFamily={FONT} fontSize={15} fontWeight={600} fill="#8b2020">
            disputed
          </text>
          <text x={750} y={174} textAnchor="middle" fontFamily={FONT} fontSize={11.5} fill="#8b2020">
            more say the other side than agree
          </text>
        </g>
        <text x={750} y={206} textAnchor="middle" fontFamily={FONT} fontSize={12} fill="var(--muted)">
          otherwise the label stands
        </text>
      </Panel>
    </svg>
  );
}
