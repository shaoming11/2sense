// Three kinds of hidden hand, seen from the head camera: fully visible,
// occluded inside the frame (hand in a bag), and outside the frame altogether.
// The motion is in OcclusionTypes.css: panel 2's inferred part fades in and its dashes march; panel 3's hand sways.

import "./OcclusionTypes.css";
import type { ReactNode } from "react";

type Pt = [number, number];

// Canonical 21-point hand, wrist at the origin, fingers pointing up (-y).
// Units are roughly one palm width.
const HAND: Pt[] = [
  [0, 0], // 0 wrist
  [-0.35, -0.15], [-0.6, -0.4], [-0.78, -0.62], [-0.92, -0.8], // thumb
  [-0.3, -0.9], [-0.34, -1.3], [-0.36, -1.55], [-0.38, -1.78], // index
  [-0.05, -0.95], [-0.05, -1.4], [-0.05, -1.68], [-0.05, -1.92], // middle
  [0.2, -0.9], [0.24, -1.3], [0.26, -1.55], [0.28, -1.75], // ring
  [0.42, -0.78], [0.5, -1.08], [0.55, -1.28], [0.58, -1.45], // pinky
];

const BONES: [number, number][] = [
  [0, 1], [1, 2], [2, 3], [3, 4],
  [0, 5], [5, 6], [6, 7], [7, 8],
  [0, 9], [9, 10], [10, 11], [11, 12],
  [0, 13], [13, 14], [14, 15], [15, 16],
  [0, 17], [17, 18], [18, 19], [19, 20],
  [5, 9], [9, 13], [13, 17],
];

function place(wx: number, wy: number, s: number): Pt[] {
  return HAND.map(([x, y]) => [wx + x * s, wy + y * s]);
}

const FONT = "var(--font-sans)";

function Skeleton({
  pts,
  hidden,
  inf,
}: {
  pts: Pt[];
  hidden: (j: number) => boolean;
  inf?: { line?: string; dot?: string };
}) {
  return (
    <g>
      {BONES.map(([a, b], k) => {
        const h = hidden(a) || hidden(b);
        return (
          <line
            key={k}
            className={h ? inf?.line : undefined}
            x1={pts[a][0]}
            y1={pts[a][1]}
            x2={pts[b][0]}
            y2={pts[b][1]}
            stroke={h ? "var(--inferred)" : "var(--seen)"}
            strokeWidth={h ? 1.2 : 1.5}
            strokeDasharray={h ? "3 3" : undefined}
            strokeLinecap="round"
          />
        );
      })}
      {pts.map(([x, y], j) =>
        hidden(j) ? (
          <circle
            key={j}
            className={inf?.dot}
            cx={x}
            cy={y}
            r={3.4}
            fill="#fff"
            stroke="var(--inferred)"
            strokeWidth={1.3}
          />
        ) : (
          <circle key={j} cx={x} cy={y} r={3.4} fill="var(--seen)" />
        ),
      )}
    </g>
  );
}

function Panel({
  x,
  title,
  caption,
  children,
}: {
  x: number;
  title: string;
  caption: string;
  children: ReactNode;
}) {
  return (
    <g>
      <rect
        x={x}
        y={8}
        width={280}
        height={248}
        rx={8}
        fill="#fff"
        stroke="var(--rule)"
        strokeWidth={1}
      />
      <text
        x={x + 20}
        y={33}
        fontFamily={FONT}
        fontSize={15}
        fontWeight={600}
        fill="var(--ink)"
      >
        {title}
      </text>
      {children}
      <text
        x={x + 140}
        y={240}
        textAnchor="middle"
        fontFamily={FONT}
        fontSize={13}
        fill="var(--muted)"
      >
        {caption}
      </text>
    </g>
  );
}

function Frame({ x, w }: { x: number; w: number }) {
  return (
    <g>
      <rect
        x={x}
        y={46}
        width={w}
        height={166}
        rx={4}
        fill="var(--surface)"
        fillOpacity={0.5}
        stroke="var(--ink)"
        strokeWidth={1.5}
      />
      <text
        x={x + 8}
        y={62}
        fontFamily={FONT}
        fontSize={12}
        fill="var(--muted)"
      >
        image frame
      </text>
    </g>
  );
}

// Panel 1: whole hand in view.
const P1 = place(150, 200, 56);
// Panel 2: same hand inside a bag; only the wrist and thumb base show.
const P2 = place(450, 200, 56);
const P2_HIDDEN = (j: number) => HAND[j][1] < -0.55;
// Panel 3: hand off to the right of the frame, holding the jar lid.
const P3 = place(848, 200, 48);

export default function OcclusionTypes() {
  return (
    <svg
      viewBox="0 0 900 300"
      role="img"
      aria-label="Three ways a hand can be hidden from the head camera: fully visible in the frame, occluded inside the frame by a bag, and outside the frame altogether. Observed joints are solid blue; inferred joints are hollow magenta with dashed bones."
    >
      {/* 1. visible */}
      <Panel x={10} title="visible" caption="0–50% hidden">
        <Frame x={30} w={240} />
        <Skeleton pts={P1} hidden={() => false} />
      </Panel>

      {/* 2. occluded in frame */}
      <Panel x={310} title="occluded in frame" caption="50–100% hidden">
        <Frame x={330} w={240} />
        <path
          d="M 380 160 C 360 120, 380 70, 440 64 C 500 58, 545 80, 540 125 C 536 165, 505 190, 462 188 C 440 187, 432 174, 418 172 C 400 170, 388 170, 380 160 Z"
          fill="var(--muted)"
          fillOpacity={0.28}
          stroke="var(--muted)"
          strokeWidth={1}
        />
        <text
          x={494}
          y={98}
          fontFamily={FONT}
          fontSize={12}
          fill="var(--body)"
        >
          bag
        </text>
        <Skeleton pts={P2} hidden={P2_HIDDEN} inf={{ line: "oc-p2-line", dot: "oc-p2-dot" }} />
      </Panel>

      {/* 3. out of frustum */}
      <Panel x={610} title="out of frustum" caption="out of view">
        <Frame x={630} w={160} />
        {/* jar, lid off, in view */}
        <rect
          x={680}
          y={140}
          width={60}
          height={64}
          rx={6}
          fill="#fff"
          stroke="var(--ink)"
          strokeWidth={1.3}
        />
        <ellipse
          cx={710}
          cy={140}
          rx={30}
          ry={6}
          fill="#fff"
          stroke="var(--ink)"
          strokeWidth={1.3}
        />
        <text
          x={710}
          y={180}
          textAnchor="middle"
          fontFamily={FONT}
          fontSize={12}
          fill="var(--muted)"
        >
          jar
        </text>
        {/* lid and hand, outside the frame; they sway together while unseen */}
        <g className="oc-drift">
          <ellipse
            className="oc-march"
            cx={846}
            cy={95}
            rx={26}
            ry={7}
            fill="none"
            stroke="var(--inferred)"
            strokeWidth={1.2}
            strokeDasharray="3 3"
          />
          <Skeleton pts={P3} hidden={() => true} inf={{ line: "oc-march" }} />
        </g>
        <text
          x={846}
          y={78}
          textAnchor="middle"
          fontFamily={FONT}
          fontSize={13}
          fill="var(--inferred)"
        >
          inferred
        </text>
      </Panel>

      {/* legend */}
      <g fontFamily={FONT} fontSize={13} fill="var(--body)">
        <circle cx={290} cy={281} r={4.5} fill="var(--seen)" />
        <text x={301} y={285.5}>
          observed
        </text>
        <line
          x1={384}
          y1={281}
          x2={414}
          y2={281}
          stroke="var(--inferred)"
          strokeWidth={1.2}
          strokeDasharray="3 3"
        />
        <circle
          cx={399}
          cy={281}
          r={4.5}
          fill="#fff"
          stroke="var(--inferred)"
          strokeWidth={1.3}
        />
        <text x={423} y={285.5}>
          inferred (hidden or out of view)
        </text>
      </g>
    </svg>
  );
}
