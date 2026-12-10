// Per-frame estimates jitter and are biased; solving over the whole clip
// removes the jitter but keeps the bias. Synthetic, deterministic signal.
// The lines draw themselves in when the figure scrolls into view (JitterDiagram.css).

import type { CSSProperties } from "react";
import "./JitterDiagram.css";

const FONT = "var(--font-sans)";
const MONO = "var(--font-mono)";

const N = 120;
const BIAS = 0.42;

// Deterministic pseudo-random in [0, 1): no Math.random, same on server and client.
const frac = (x: number) => x - Math.floor(x);
const noise = (i: number) => (frac(Math.sin((i + 1) * 12.9898) * 43758.5453) - 0.5) * 0.42;
const truthAt = (i: number) =>
  0.55 * Math.sin((2 * Math.PI * i) / 80 + 0.3) + 0.22 * Math.sin((2 * Math.PI * i) / 31 + 1);

const TRUTH = Array.from({ length: N }, (_, i) => truthAt(i));
const EST = TRUTH.map((t, i) => t + BIAS + noise(i));
// Gaussian smoothing (sigma 3 frames) of the per-frame estimates.
const SOLVED = EST.map((_, i) => {
  let s = 0;
  let w = 0;
  for (let k = -9; k <= 9; k++) {
    const j = i + k;
    if (j < 0 || j >= N) continue;
    const g = Math.exp(-(k * k) / 18);
    s += g * EST[j];
    w += g;
  }
  return s / w;
});

// Plot area.
const X0 = 70;
const X1 = 640;
const YT = 30;
const YB = 262;
const VMIN = -1.0;
const VMAX = 1.45;
// Rounded to 0.1 so every attribute string is identical across JS engines.
const r1 = (v: number) => Math.round(v * 10) / 10;
const X = (i: number) => r1(X0 + 8 + (i * (X1 - X0 - 16)) / (N - 1));
const Y = (v: number) => r1(YB - ((v - VMIN) / (VMAX - VMIN)) * (YB - YT));

const pathOf = (vals: number[]) =>
  vals.map((v, i) => `${i === 0 ? "M" : "L"} ${X(i)} ${Y(v)}`).join(" ");

const TRUTH_D = pathOf(TRUTH);
const EST_D = pathOf(EST);
const SOLVED_D = pathOf(SOLVED);

// Annotation anchors, read off the data.
const BI = 72; // frame where the bias bracket sits
const BX = X(BI);
const B_TRUTH_Y = Y(TRUTH[BI]);
const B_SOLVED_Y = Y(SOLVED[BI]);
const NI = 29; // a frame with a large per-frame error
const NX = X(NI);
const NY = Y(EST[NI]);

const TICKS = [0, 30, 60, 90, 120];

export default function JitterDiagram() {
  return (
    <svg
      viewBox="0 0 900 320"
      role="img"
      aria-label="Fingertip position over 120 frames. The ground truth is a thin dark line. Per-frame estimates jitter around it and also sit a constant offset above it. The solve over the whole clip is a smooth blue line that follows the truth's shape but keeps the same offset: smoothing removes frame-to-frame noise, not bias."
    >
      <defs>
        <marker
          id="ji-arrow"
          viewBox="0 0 10 10"
          refX={9}
          refY={5}
          markerWidth={7}
          markerHeight={7}
          orient="auto"
        >
          <path d="M 0 1 L 9 5 L 0 9" fill="none" stroke="var(--ink)" strokeWidth={1.5} />
        </marker>
      </defs>

      {/* axes */}
      <g stroke="var(--ink)" strokeWidth={1.2}>
        <line x1={X0} y1={YT} x2={X0} y2={YB} />
        <line x1={X0} y1={YB} x2={X1} y2={YB} />
      </g>
      {TICKS.map((t) => (
        <g key={t}>
          <line x1={X(t)} y1={YB} x2={X(t)} y2={YB + 5} stroke="var(--ink)" strokeWidth={1} />
          <text x={X(t)} y={YB + 19} textAnchor="middle" fontFamily={MONO} fontSize={12} fill="var(--muted)">
            {t}
          </text>
        </g>
      ))}
      <text x={(X0 + X1) / 2} y={YB + 42} textAnchor="middle" fontFamily={FONT} fontSize={13} fill="var(--body)">
        frame
      </text>
      <text
        x={0}
        y={0}
        transform={`translate(44 ${(YT + YB) / 2}) rotate(-90)`}
        textAnchor="middle"
        fontFamily={FONT}
        fontSize={13}
        fill="var(--body)"
      >
        fingertip position
      </text>

      {/* per-frame estimate: noisy and biased */}
      <path className="jd-est dg-once" pathLength={1} d={EST_D} fill="none" stroke="var(--muted)" strokeWidth={1} strokeOpacity={0.45} />
      {EST.map((v, i) => (
        <circle key={i} className="jd-dot dg-once" style={{ "--i": i } as CSSProperties} cx={X(i)} cy={Y(v)} r={2} fill="var(--muted)" fillOpacity={0.8} />
      ))}

      {/* ground truth */}
      <path className="jd-truth dg-once" pathLength={1} d={TRUTH_D} fill="none" stroke="var(--truth)" strokeWidth={1.2} />

      {/* solved over the whole clip: smooth, still biased */}
      <path className="jd-solved dg-once" pathLength={1} d={SOLVED_D} fill="none" stroke="var(--seen)" strokeWidth={1.6} strokeLinejoin="round" />

      {/* bias bracket */}
      <g className="jd-note b dg-once">
      <g stroke="var(--ink)" strokeWidth={1.2}>
        <line x1={BX} y1={B_SOLVED_Y + 3} x2={BX} y2={B_TRUTH_Y - 3} />
        <line x1={BX - 5} y1={B_SOLVED_Y + 3} x2={BX + 5} y2={B_SOLVED_Y + 3} />
        <line x1={BX - 5} y1={B_TRUTH_Y - 3} x2={BX + 5} y2={B_TRUTH_Y - 3} />
      </g>
      <line
        x1={BX}
        y1={222}
        x2={BX}
        y2={B_TRUTH_Y + 4}
        stroke="var(--ink)"
        strokeWidth={1}
        markerEnd="url(#ji-arrow)"
      />
      <text x={BX - 14} y={238} fontFamily={FONT} fontSize={13} fill="var(--ink)">
        bias stays (smoothing can’t fix it)
      </text>
      </g>

      {/* noise callout */}
      <g className="jd-note dg-once">
      <line
        x1={286}
        y1={52}
        x2={NX + 5}
        y2={NY - 3}
        stroke="var(--ink)"
        strokeWidth={1}
        markerEnd="url(#ji-arrow)"
      />
      <text x={292} y={56} fontFamily={FONT} fontSize={13} fill="var(--ink)">
        frame-to-frame noise
      </text>
      </g>

      {/* legend */}
      <g fontFamily={FONT} fontSize={13} fill="var(--body)">
        <line x1={668} y1={52} x2={698} y2={52} stroke="var(--truth)" strokeWidth={1.2} />
        <text x={708} y={56.5}>ground truth</text>

        <line x1={668} y1={80} x2={698} y2={80} stroke="var(--muted)" strokeOpacity={0.45} strokeWidth={1} />
        <circle cx={671} cy={82} r={2} fill="var(--muted)" />
        <circle cx={683} cy={76} r={2} fill="var(--muted)" />
        <circle cx={695} cy={81} r={2} fill="var(--muted)" />
        <text x={708} y={84.5}>per-frame estimate</text>

        <line x1={668} y1={108} x2={698} y2={108} stroke="var(--seen)" strokeWidth={1.6} />
        <text x={708} y={112.5}>solved over whole clip</text>
      </g>
    </svg>
  );
}
