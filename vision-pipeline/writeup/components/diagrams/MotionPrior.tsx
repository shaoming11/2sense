"use client";

// The motion prior: a small diffusion model that fills in hands the camera can't see.
// 1: what goes in (seen joints + camera, up, objects; no pixels) and what comes out.
// 2: the denoiser's architecture. 3: an animation of one gap being filled over 50 steps.
// Everything is synthetic and deterministic (no Math.random): the server render and the
// first client render are both the settled state; animation starts only in effects.

import { memo, useEffect, useRef, useState, useSyncExternalStore } from "react";

const FONT = "var(--font-sans)";
const MONO = "var(--font-mono)";

// Rounded to 0.1 so every attribute string is identical across JS engines.
const r1 = (v: number) => Math.round(v * 10) / 10;
const frac = (x: number) => x - Math.floor(x);
// Deterministic pseudo-noise in [-1, 1).
const hash = (x: number) => frac(Math.sin(x * 12.9898) * 43758.5453) * 2 - 1;

const N = 96;
type Span = readonly [number, number];
const GAP_L: Span = [30, 62]; // left hand hidden (inclusive)
const GAP_R: Span = [70, 90]; // right hand hidden (inclusive)
const inSpan = (i: number, g: Span) => i >= g[0] && i <= g[1];

// Animation timing: 50 steps in 6 s, hold 2 s, loop.
const STEPS = 50;
const STEP_MS = 120;
const RUN = STEPS * STEP_MS;
const CYCLE = RUN + 2000;

const svgStyle = { width: "100%", height: "auto", display: "block" } as const;

function Marker({ id }: { id: string }) {
  return (
    <marker id={id} viewBox="0 0 10 10" refX={9} refY={5} markerWidth={7} markerHeight={7} orient="auto">
      <path d="M 0 1 L 9 5 L 0 9" fill="none" stroke="var(--ink)" strokeWidth={1.5} />
    </marker>
  );
}

/* ------------------------------------------------------------------ */
/* 1 · what goes in, what comes out                                    */
/* ------------------------------------------------------------------ */

const TL_W = 330;
const CW = TL_W / N;
const IX0 = 118; // input timeline
const OX0 = 560; // output timeline
const ROWS = [
  { label: "left hand", y: 62, gap: GAP_L },
  { label: "right hand", y: 90, gap: GAP_R },
] as const;
const ROW_H = 22;
const LANES = [
  { label: "camera motion", y: 122, dims: "6+3" },
  { label: "up direction", y: 140, dims: "3" },
  { label: "object centres", y: 158, dims: "8" },
] as const;
const LANE_H = 12;
const cx = (x0: number, i: number) => r1(x0 + i * CW + 0.4);
const FRAMES = Array.from({ length: N }, (_, i) => i);

const CAM_D = FRAMES.map((i) => {
  const y = 128 + 2.6 * Math.sin(i * 0.31) + 1.4 * Math.sin(i * 0.93 + 1);
  return `${i === 0 ? "M" : "L"} ${r1(IX0 + (i + 0.5) * CW)} ${r1(y)}`;
}).join(" ");
const UP_TICKS = FRAMES.filter((i) => i % 8 === 4).map((i) => ({
  x: r1(IX0 + (i + 0.5) * CW),
  dx: r1(1.6 * Math.sin(i * 0.21)),
}));
const OBJ_DOTS = FRAMES.filter((i) => i % 3 === 1);

function HandRow({ x0, y, gap, out }: { x0: number; y: number; gap: Span; out: boolean }) {
  const gx = r1(x0 + gap[0] * CW);
  const gw = r1((gap[1] - gap[0] + 1) * CW);
  return (
    <g>
      {FRAMES.map((i) => {
        const hidden = inSpan(i, gap);
        if (hidden && !out) return null;
        return (
          <rect
            key={i}
            x={cx(x0, i)}
            y={y}
            width={2.6}
            height={ROW_H}
            rx={0.6}
            fill={hidden ? "var(--inferred)" : "var(--seen)"}
            fillOpacity={0.85}
          />
        );
      })}
      {!out && (
        <>
          <rect
            x={gx}
            y={y + 0.5}
            width={gw}
            height={ROW_H - 1}
            rx={3}
            fill="none"
            stroke="var(--muted)"
            strokeWidth={1}
            strokeDasharray="3 3"
          />
          <text x={r1(gx + gw / 2)} y={y + 15} textAnchor="middle" fontFamily={FONT} fontSize={12} fill="var(--muted)">
            hidden
          </text>
        </>
      )}
    </g>
  );
}

const Part1 = memo(function Part1() {
  return (
    <svg
      viewBox="0 0 900 306"
      style={svgStyle}
      role="img"
      aria-label="Input and output of the motion prior over a 96-frame window. Input: two hand rows, mostly blue where the hand is seen, with an empty dashed span where each hand is hidden (left hand frames 30 to 62, right hand frames 70 to 90), plus three thin lanes known on every frame: camera motion, up direction and object centres. No image goes in. Output: the same two rows with the hidden spans filled in magenta."
    >
      <defs>
        <Marker id="mp-arrow1" />
      </defs>
      <text x={10} y={24} fontFamily={FONT} fontSize={15} fontWeight={600} fill="var(--ink)">
        1 · what goes in, what comes out
      </text>
      <text x={IX0} y={50} fontFamily={FONT} fontSize={13} fill="var(--body)">
        in: 96 frames (9.6 s at 10 fps)
      </text>
      <text x={OX0} y={50} fontFamily={FONT} fontSize={13} fill="var(--body)">
        out: every frame, both hands
      </text>

      {/* hand rows: input and output */}
      {ROWS.map((r) => (
        <g key={r.label}>
          <text x={108} y={r.y + 15} textAnchor="end" fontFamily={FONT} fontSize={13} fill="var(--body)">
            {r.label}
          </text>
          <HandRow x0={IX0} y={r.y} gap={r.gap} out={false} />
          <HandRow x0={OX0} y={r.y} gap={r.gap} out />
        </g>
      ))}

      {/* condition lanes: known on every frame */}
      {LANES.map((l) => (
        <g key={l.label}>
          <text x={108} y={l.y + 10} textAnchor="end" fontFamily={FONT} fontSize={13} fill="var(--body)">
            {l.label}
          </text>
          <rect x={IX0} y={l.y} width={TL_W} height={LANE_H} rx={3} fill="var(--surface)" stroke="var(--rule)" />
          <text x={456} y={l.y + 10} fontFamily={MONO} fontSize={12} fill="var(--muted)">
            {l.dims}
          </text>
        </g>
      ))}
      <path d={CAM_D} fill="none" stroke="var(--muted)" strokeWidth={1} />
      <g stroke="var(--muted)" strokeWidth={1} fill="none">
        {UP_TICKS.map((t) => (
          <g key={t.x}>
            <line x1={t.x - t.dx} y1={149} x2={t.x + t.dx} y2={143} />
            <path d={`M ${r1(t.x + t.dx - 2)} ${145} L ${r1(t.x + t.dx)} ${142.5} L ${r1(t.x + t.dx + 2)} ${145}`} />
          </g>
        ))}
      </g>
      <g fill="var(--ink)" fillOpacity={0.55}>
        {OBJ_DOTS.map((i) => (
          <circle key={`a${i}`} cx={r1(IX0 + (i + 0.5) * CW)} cy={161.5} r={1.2} />
        ))}
        {OBJ_DOTS.filter((i) => i < 74).map((i) => (
          <circle key={`b${i}`} cx={r1(IX0 + (i + 0.5) * CW)} cy={166.5} r={1.2} />
        ))}
      </g>
      <text x={IX0} y={186} fontFamily={MONO} fontSize={12} fill="var(--muted)">
        frame 0
      </text>
      <text x={IX0 + TL_W} y={186} textAnchor="end" fontFamily={MONO} fontSize={12} fill="var(--muted)">
        95
      </text>

      {/* the model */}
      <line x1={458} y1={87} x2={550} y2={87} stroke="var(--ink)" strokeWidth={1.3} markerEnd="url(#mp-arrow1)" />
      <text x={503} y={78} textAnchor="middle" fontFamily={FONT} fontSize={13} fontWeight={600} fill="var(--ink)">
        motion prior
      </text>
      <text x={503} y={104} textAnchor="middle" fontFamily={FONT} fontSize={12} fill="var(--muted)">
        fills the gaps
      </text>

      {/* output legend + the no-pixels note */}
      <rect x={OX0} y={123} width={10} height={10} rx={2} fill="var(--seen)" fillOpacity={0.85} />
      <text x={OX0 + 16} y={132} fontFamily={FONT} fontSize={12.5} fill="var(--body)">
        seen
      </text>
      <rect x={OX0 + 60} y={123} width={10} height={10} rx={2} fill="var(--inferred)" fillOpacity={0.85} />
      <text x={OX0 + 76} y={132} fontFamily={FONT} fontSize={12.5} fill="var(--body)">
        filled in by the prior
      </text>
      <rect x={OX0} y={144} width={TL_W} height={44} rx={8} fill="var(--surface)" />
      <text x={OX0 + 14} y={162} fontFamily={FONT} fontSize={13.5} fontWeight={600} fill="var(--ink)">
        no pixels: only motion
      </text>
      <text x={OX0 + 14} y={179} fontFamily={FONT} fontSize={12.5} fill="var(--muted)">
        joints, camera and objects; never the image
      </text>

      {/* per-frame numbers */}
      <g fontFamily={MONO} fontSize={12} fill="var(--muted)">
        <text x={20} y={212}>
          in, per frame: 148 = seen joints 126 (zeros where hidden) + which hand is seen 2
        </text>
        <text x={156.8} y={230}>
          + camera motion 6+3 + up 3 + 2 objects × (centre 3 + present flag 1)
        </text>
        <text x={20} y={248}>
          out, per frame: 126 = 2 hands × 21 joints × 3, in that frame&apos;s camera coordinates
        </text>
      </g>
      <g fontFamily={FONT} fontSize={12.5} fill="var(--body)">
        <text x={20} y={276}>
          a window is 96 frames at 10 fps (every 3rd frame of 30 fps video). longer clips are cut into windows that
          overlap by half,
        </text>
        <text x={20} y={294}>
          filled in order, with what one window filled counting as known for the next; the frames in between are
          interpolated.
        </text>
      </g>
    </svg>
  );
});

/* ------------------------------------------------------------------ */
/* 2 · inside the denoiser                                             */
/* ------------------------------------------------------------------ */

const BY = 62; // block top
const BH = 106; // block height
const MID = BY + BH / 2;
const BLOCKS = {
  token: { x: 10, w: 146 },
  lin1: { x: 174, w: 76 },
  emb: { x: 268, w: 120 },
  tf: { x: 406, w: 230 },
  lin2: { x: 662, w: 76 },
  out: { x: 756, w: 134 },
} as const;
const centre = (b: { x: number; w: number }) => b.x + b.w / 2;
const ARROWS: [number, number][] = [
  [156, 174],
  [250, 268],
  [388, 406],
  [644, 662],
  [738, 756],
];
const PLAIN: { x: number; lines: string[] }[] = [
  { x: centre(BLOCKS.token), lines: ["each frame's noisy", "joints, plus what's", "known about it"] },
  { x: centre(BLOCKS.lin1), lines: ["mix into", "256 numbers"] },
  { x: centre(BLOCKS.emb), lines: ["tell each frame", "where it sits and", "how noisy it is"] },
  { x: centre(BLOCKS.tf), lines: ["a hidden frame can look at the", "seen frames before and after it", "(self-attention over all 96)"] },
  { x: centre(BLOCKS.lin2), lines: ["back to", "joint numbers"] },
  { x: centre(BLOCKS.out), lines: ["its guess at the", "clean motion of", "every frame"] },
];

// Eight frame tokens inside the transformer block; 3-5 are hidden.
const TOK = Array.from({ length: 8 }, (_, k) => ({ x: 424 + k * 27, c: 429 + k * 27, hidden: k >= 3 && k <= 5 }));
const arc = (a: number, b: number) => {
  const ca = TOK[a].c;
  const cb = TOK[b].c;
  const span = Math.abs(cb - ca);
  return `M ${ca} 131 Q ${r1((ca + cb) / 2)} ${r1(131 - span * 0.32)} ${cb} 131`;
};
const FOCUS_ARCS = [0, 1, 2, 3, 5, 6, 7].map((k) => arc(4, k));
const OTHER_ARCS = [arc(0, 2), arc(1, 6), arc(6, 7), arc(2, 3)];

function Block({ b }: { b: { x: number; w: number } }) {
  return <rect x={b.x} y={BY} width={b.w} height={BH} rx={8} fill="#fff" stroke="var(--rule)" strokeWidth={1.2} />;
}

const PART2_STATIC = (
  <>
    <defs>
      <Marker id="mp-arrow2" />
    </defs>
    <text x={10} y={24} fontFamily={FONT} fontSize={15} fontWeight={600} fill="var(--ink)">
      2 · inside the denoiser
    </text>
    <text x={10} y={44} fontFamily={FONT} fontSize={12.5} fill="var(--muted)">
      one call: from all 96 noisy frames plus what&apos;s known, guess the clean motion of every frame. filling calls
      it 50 times.
    </text>

    {/* token */}
    <Block b={BLOCKS.token} />
    <text x={centre(BLOCKS.token)} y={84} textAnchor="middle" fontFamily={FONT} fontSize={13} fontWeight={600} fill="var(--ink)">
      per-frame token
    </text>
    <text x={48.5} y={100} textAnchor="middle" fontFamily={FONT} fontSize={12} fill="var(--muted)">
      noisy
    </text>
    <text x={114.5} y={100} textAnchor="middle" fontFamily={FONT} fontSize={12} fill="var(--muted)">
      known
    </text>
    <rect x={18} y={104} width={61} height={20} rx={3} fill="var(--inferred)" fillOpacity={0.12} stroke="var(--inferred)" strokeWidth={1} />
    <rect x={79} y={104} width={71} height={20} rx={3} fill="var(--seen)" fillOpacity={0.1} stroke="var(--seen)" strokeWidth={1} />
    <text x={48.5} y={118} textAnchor="middle" fontFamily={MONO} fontSize={12} fill="var(--ink)">
      126
    </text>
    <text x={114.5} y={118} textAnchor="middle" fontFamily={MONO} fontSize={12} fill="var(--ink)">
      148
    </text>
    <text x={centre(BLOCKS.token)} y={142} textAnchor="middle" fontFamily={MONO} fontSize={12} fill="var(--muted)">
      × 96 frames
    </text>
    <text x={centre(BLOCKS.token)} y={160} textAnchor="middle" fontFamily={MONO} fontSize={12} fill="var(--muted)">
      [x_t ‖ cond]
    </text>

    {/* linear in */}
    <Block b={BLOCKS.lin1} />
    <text x={centre(BLOCKS.lin1)} y={108} textAnchor="middle" fontFamily={FONT} fontSize={13} fontWeight={600} fill="var(--ink)">
      linear
    </text>
    <text x={centre(BLOCKS.lin1)} y={128} textAnchor="middle" fontFamily={MONO} fontSize={12} fill="var(--muted)">
      274 → 256
    </text>

    {/* embeddings */}
    <Block b={BLOCKS.emb} />
    <g textAnchor="middle">
      <text x={centre(BLOCKS.emb)} y={84} fontFamily={FONT} fontSize={12.5} fontWeight={600} fill="var(--ink)">
        + frame position
      </text>
      <text x={centre(BLOCKS.emb)} y={100} fontFamily={MONO} fontSize={12} fill="var(--muted)">
        learned × 96
      </text>
      <text x={centre(BLOCKS.emb)} y={122} fontFamily={FONT} fontSize={12.5} fontWeight={600} fill="var(--ink)">
        + noise level t
      </text>
      <text x={centre(BLOCKS.emb)} y={138} fontFamily={MONO} fontSize={12} fill="var(--muted)">
        sinusoid → mlp
      </text>
    </g>

    {/* transformer, drawn as a stack of 6 */}
    <rect x={BLOCKS.tf.x + 8} y={BY - 8} width={BLOCKS.tf.w} height={BH} rx={8} fill="#fff" stroke="var(--rule)" strokeWidth={1.2} />
    <rect x={BLOCKS.tf.x + 4} y={BY - 4} width={BLOCKS.tf.w} height={BH} rx={8} fill="#fff" stroke="var(--rule)" strokeWidth={1.2} />
    <Block b={BLOCKS.tf} />
    <text x={centre(BLOCKS.tf)} y={84} textAnchor="middle" fontFamily={FONT} fontSize={13} fontWeight={600} fill="var(--ink)">
      transformer encoder × 6
    </text>
    <g fill="none" stroke="var(--muted)" strokeOpacity={0.45} strokeWidth={1}>
      {OTHER_ARCS.map((d) => (
        <path key={d} d={d} />
      ))}
    </g>
    {TOK.map((t) => (
      <rect
        key={t.x}
        x={t.x}
        y={132}
        width={10}
        height={10}
        rx={2}
        fill={t.hidden ? "#fff" : "var(--seen)"}
        fillOpacity={t.hidden ? 1 : 0.85}
        stroke={t.hidden ? "var(--inferred)" : "none"}
        strokeWidth={1.2}
        strokeDasharray={t.hidden ? "2 1.5" : undefined}
      />
    ))}
    <text x={centre(BLOCKS.tf)} y={160} textAnchor="middle" fontFamily={MONO} fontSize={12} fill="var(--muted)">
      4 heads · width 256 · ff 1024
    </text>

    {/* linear out */}
    <Block b={BLOCKS.lin2} />
    <text x={centre(BLOCKS.lin2)} y={108} textAnchor="middle" fontFamily={FONT} fontSize={13} fontWeight={600} fill="var(--ink)">
      linear
    </text>
    <text x={centre(BLOCKS.lin2)} y={128} textAnchor="middle" fontFamily={MONO} fontSize={12} fill="var(--muted)">
      256 → 126
    </text>

    {/* output x̂0, the hat drawn as a path */}
    <Block b={BLOCKS.out} />
    <text x={centre(BLOCKS.out) - 9} y={102} fontFamily={MONO} fontSize={17} fill="var(--ink)">
      x
    </text>
    <text x={centre(BLOCKS.out) + 1.5} y={106} fontFamily={MONO} fontSize={12} fill="var(--ink)">
      0
    </text>
    <path
      d={`M ${centre(BLOCKS.out) - 7.5} 89 L ${centre(BLOCKS.out) - 4} 85.5 L ${centre(BLOCKS.out) - 0.5} 89`}
      fill="none"
      stroke="var(--ink)"
      strokeWidth={1.2}
    />
    <text x={centre(BLOCKS.out)} y={126} textAnchor="middle" fontFamily={FONT} fontSize={13} fontWeight={600} fill="var(--ink)">
      clean joints
    </text>
    <text x={centre(BLOCKS.out)} y={146} textAnchor="middle" fontFamily={MONO} fontSize={12} fill="var(--muted)">
      96 × 126
    </text>

    {/* arrows */}
    {ARROWS.map(([a, b]) => (
      <line key={a} x1={a + 1} y1={MID} x2={b - 1} y2={MID} stroke="var(--ink)" strokeWidth={1.3} markerEnd="url(#mp-arrow2)" />
    ))}

    {/* plain-language one-liners */}
    <g fontFamily={FONT} fontSize={12.5} fill="var(--body)" textAnchor="middle">
      {PLAIN.map((p) =>
        p.lines.map((l, j) => (
          <text key={`${p.x}-${j}`} x={p.x} y={190 + j * 16}>
            {l}
          </text>
        )),
      )}
    </g>

    {/* training */}
    <line x1={10} y1={240} x2={890} y2={240} stroke="var(--rule)" strokeWidth={1} />
    <text x={10} y={262} fontFamily={FONT} fontSize={13} fontWeight={600} fill="var(--ink)">
      how it learned
    </text>
    <g fontFamily={FONT} fontSize={12.5} fill="var(--body)">
      <text x={10} y={281}>
        from motion-capture annotations: OakInk2 (626 sequences, the test ones held out) plus ARCTIC.
      </text>
      <text x={10} y={299}>
        a hand counts as seen on a frame when at least 11 of its 21 joints would land inside the image; on top of that,
        half the
      </text>
      <text x={10} y={317}>
        time a random 1–6 s span of one hand is hidden, so it also learns gaps the camera&apos;s view alone wouldn&apos;t
        make.
      </text>
    </g>
    <g fontFamily={MONO} fontSize={12} fill="var(--muted)">
      <text x={10} y={341}>
        loss: mse on clean joints (hidden hand-frames × 4) + mse on frame-to-frame differences
      </text>
      <text x={10} y={359}>
        adamw · lr 2e-4 · batch 128 · cosine noise schedule, 1000 levels
      </text>
    </g>
  </>
);

const Part2 = memo(function Part2({ pulse, level }: { pulse: number; level: number }) {
  return (
    <svg
      viewBox="0 0 900 372"
      style={svgStyle}
      role="img"
      aria-label="The denoiser, left to right: each of the 96 frames becomes a token made of its noisy joints (126 numbers) and what is known about it (148 numbers); a linear layer maps it to 256; a learned frame-position embedding and a noise-level embedding are added; a transformer encoder with 6 layers, 4 heads, width 256 and feed-forward 1024 lets every frame attend to every other frame, so a hidden frame can use the seen frames before and after it; a final linear layer maps back to 126 numbers, the estimate of the clean joints. Below: how it was trained."
    >
      {PART2_STATIC}
      <g fill="none" stroke="var(--inferred)" strokeWidth={1.1} strokeOpacity={r1(0.3 + 0.55 * pulse)}>
        {FOCUS_ARCS.map((d) => (
          <path key={d} d={d} />
        ))}
      </g>
      <text x={centre(BLOCKS.emb)} y={158} textAnchor="middle" fontFamily={MONO} fontSize={12} fill="var(--inferred)">
        now t ≈ {level}
      </text>
    </svg>
  );
});

/* ------------------------------------------------------------------ */
/* 3 · filling a gap, 50 steps                                         */
/* ------------------------------------------------------------------ */

const PX0 = 70;
const PX1 = 700;
const YT = 60;
const YB = 250;
const VMIN = -1.5;
const VMAX = 1.5;
const X = (i: number) => r1(PX0 + 10 + (i * (PX1 - PX0 - 20)) / (N - 1));
const Y = (v: number) => r1(YB - ((v - VMIN) / (VMAX - VMIN)) * (YB - YT));

const TAU = 2 * Math.PI;
const truth = (i: number) => 0.6 * Math.sin((TAU * i) / 64 + 0.5) + 0.28 * Math.sin((TAU * i) / 27 + 1.9);
const slope = (i: number) =>
  0.6 * (TAU / 64) * Math.cos((TAU * i) / 64 + 0.5) + 0.28 * (TAU / 27) * Math.cos((TAU * i) / 27 + 1.9);

// The gap in this plot is the left hand's: frames 30-62. A = last seen before, B = first seen after.
const A = GAP_L[0] - 1;
const B = GAP_L[1] + 1;
const H = B - A;
// Settled fill: cubic Hermite matching value and slope at both ends, plus a bump that is zero
// (with zero slope) at both ends, so it reads as motion rather than a straight bridge.
const settledAt = (i: number) => {
  const u = (i - A) / H;
  const u2 = u * u;
  const u3 = u2 * u;
  return (
    (2 * u3 - 3 * u2 + 1) * truth(A) +
    (u3 - 2 * u2 + u) * H * slope(A) +
    (-2 * u3 + 3 * u2) * truth(B) +
    (u3 - u2) * H * slope(B) +
    0.25 * Math.sin(Math.PI * u) ** 2 * Math.sin(TAU * u + 0.6)
  );
};
const GAP_IDX = Array.from({ length: GAP_L[1] - GAP_L[0] + 1 }, (_, k) => GAP_L[0] + k);
const SETTLED = GAP_IDX.map(settledAt);
const SEEN_IDX = FRAMES.filter((i) => !inSpan(i, GAP_L));
const SEEN_PTS = SEEN_IDX.map((i) => ({ i, x: X(i), y: Y(truth(i)) }));
const seg = (from: number, to: number) =>
  SEEN_PTS.filter((p) => p.i >= from && p.i <= to)
    .map((p, k) => `${k === 0 ? "M" : "L"} ${p.x} ${p.y}`)
    .join(" ");
const SEEN_D = `${seg(0, A)} ${seg(B, N - 1)}`;
const END_A = { x: X(A), y: Y(truth(A)) };
const END_B = { x: X(B), y: Y(truth(B)) };

// Weight on noise after k of 50 steps: 1 at the start (pure noise), 0 at the end.
const noiseWeight = (k: number) => Math.pow(Math.max(0, STEPS - k) / STEPS, 1.3);
// Pure noise for frame index j (in the gap) at step k: a fixed part plus a part that changes every step.
const noiseAt = (j: number, k: number) => 0.92 * (0.8 * hash(j + 1) + 0.35 * hash(j * 3.17 + k * 1.71 + 5));
const stateAt = (k: number) => {
  const w = noiseWeight(k);
  return SETTLED.map((s, j) => (1 - w) * s + w * noiseAt(j, k));
};

type Phase = { done: number; ease: number; flash: number };
function phaseOf(el: number): Phase {
  if (el >= RUN) return { done: STEPS, ease: 0, flash: 0 };
  const p = el / STEP_MS;
  const done = Math.floor(p);
  const f = p - done;
  const e = Math.min(1, f / 0.6);
  return { done, ease: e * e * (3 - 2 * e), flash: done === 0 ? 0 : Math.max(0, 1 - f / 0.5) };
}
const levelOf = (done: number) => Math.round((999 * (STEPS - done)) / STEPS);

const PLOT_TICKS = [0, 24, 48, 72, 95];

const PART3_STATIC = (
  <>
    <text x={10} y={24} fontFamily={FONT} fontSize={15} fontWeight={600} fill="var(--ink)">
      3 · filling a gap, 50 steps
    </text>
    {/* legend */}
    <line x1={470} y1={20} x2={490} y2={20} stroke="var(--seen)" strokeWidth={1.6} />
    <circle cx={480} cy={20} r={2.2} fill="var(--seen)" />
    <text x={498} y={24} fontFamily={FONT} fontSize={12.5} fill="var(--body)">
      seen (kept every step)
    </text>
    <line x1={656} y1={20} x2={676} y2={20} stroke="var(--inferred)" strokeWidth={1.6} />
    <circle cx={666} cy={20} r={2.2} fill="var(--inferred)" />
    <text x={684} y={24} fontFamily={FONT} fontSize={12.5} fill="var(--body)">
      being invented
    </text>
    <text x={10} y={44} fontFamily={FONT} fontSize={12.5} fill="var(--muted)">
      one coordinate of one fingertip over the window (illustrative): the seen part is fixed, the hidden part starts as
      noise
    </text>

    {/* hidden span */}
    <rect x={X(A + 0.5)} y={YT} width={r1(X(B - 0.5) - X(A + 0.5))} height={YB - YT} fill="var(--surface)" />
    <text x={X((A + B) / 2)} y={YT + 16} textAnchor="middle" fontFamily={FONT} fontSize={12.5} fill="var(--muted)">
      hidden from the camera
    </text>

    {/* axes */}
    <g stroke="var(--ink)" strokeWidth={1.2}>
      <line x1={PX0} y1={YT} x2={PX0} y2={YB} />
      <line x1={PX0} y1={YB} x2={PX1} y2={YB} />
    </g>
    {PLOT_TICKS.map((t) => (
      <g key={t}>
        <line x1={X(t)} y1={YB} x2={X(t)} y2={YB + 5} stroke="var(--ink)" strokeWidth={1} />
        <text x={X(t)} y={YB + 19} textAnchor="middle" fontFamily={MONO} fontSize={12} fill="var(--muted)">
          {t}
        </text>
      </g>
    ))}
    <text x={(PX0 + PX1) / 2} y={YB + 38} textAnchor="middle" fontFamily={FONT} fontSize={13} fill="var(--body)">
      frame (10 per second)
    </text>
    <text
      x={0}
      y={0}
      transform={`translate(48 ${(YT + YB) / 2}) rotate(-90)`}
      textAnchor="middle"
      fontFamily={FONT}
      fontSize={13}
      fill="var(--body)"
    >
      fingertip x
    </text>

    {/* seen curve */}
    <path d={SEEN_D} fill="none" stroke="var(--seen)" strokeWidth={1.6} strokeLinejoin="round" />
    <g fill="var(--seen)">
      {SEEN_PTS.map((p) => (
        <circle key={p.i} cx={p.x} cy={p.y} r={1.8} />
      ))}
    </g>

    {/* side column: what each step does */}
    <g fontFamily={FONT} fontSize={12.5} fill="var(--body)">
      <text x={724} y={184}>
        after every step the
      </text>
      <text x={724} y={201}>
        seen frames are written
      </text>
      <text x={724} y={218}>
        back, so the invented
      </text>
      <text x={724} y={235}>
        part has to meet them
      </text>
    </g>

    <text x={PX0} y={YB + 66} fontFamily={FONT} fontSize={12.5} fill="var(--muted)">
      on 16 held-out clips, retraining on OakInk2 + ARCTIC took hidden-hand error from 286 mm (ARCTIC-only) to 164 mm
    </text>
  </>
);

function Part3({ el }: { el: number }) {
  const { done, ease, flash } = phaseOf(el);
  const a = stateAt(done);
  const b = done < STEPS ? stateAt(done + 1) : a;
  const vals = a.map((v, j) => v + (b[j] - v) * ease);
  const w = noiseWeight(done + ease);
  const pts = GAP_IDX.map((i, j) => ({ x: X(i), y: Y(vals[j]) }));
  const d = [END_A, ...pts, END_B].map((p, k) => `${k === 0 ? "M" : "L"} ${p.x} ${p.y}`).join(" ");
  const shown = Math.max(0, STEPS - done);
  return (
    <svg
      viewBox="0 0 900 326"
      style={svgStyle}
      role="img"
      aria-label="One fingertip coordinate over the 96 frames. The seen frames are a fixed blue curve. In the hidden span, frames 30 to 62, the values start as scattered noise and over 50 denoising steps settle into a smooth magenta curve that joins the blue curve at both ends. After every step the seen frames are written back. On 16 held-out clips, retraining on OakInk2 and ARCTIC took the error on hidden hands from 286 mm (trained on ARCTIC only) to 164 mm."
    >
      {PART3_STATIC}

      {/* written back: a thin halo on the seen points, right after each step */}
      <g fill="none" stroke="var(--seen)" strokeWidth={1} opacity={r1(0.6 * flash)}>
        {SEEN_PTS.map((p) => (
          <circle key={p.i} cx={p.x} cy={p.y} r={3.6} />
        ))}
      </g>

      {/* being invented */}
      <path
        d={d}
        fill="none"
        stroke="var(--inferred)"
        strokeWidth={1.6}
        strokeLinejoin="round"
        strokeOpacity={r1(0.3 + 0.7 * (1 - w))}
      />
      <g fill="var(--inferred)">
        {pts.map((p, j) => (
          <circle key={j} cx={p.x} cy={p.y} r={2.2} />
        ))}
      </g>

      {/* readout */}
      <text x={724} y={84} fontFamily={FONT} fontSize={12.5} fill="var(--muted)">
        steps left
      </text>
      <text x={724} y={112} fontFamily={MONO} fontSize={22} fill="var(--ink)">
        {shown} / {STEPS}
      </text>
      <text x={724} y={136} fontFamily={MONO} fontSize={13} fill="var(--muted)">
        noise level ≈ {levelOf(done)}
      </text>
      <text x={724} y={154} fontFamily={MONO} fontSize={12} fill="var(--muted)">
        50 ddim steps
      </text>
    </svg>
  );
}

/* ------------------------------------------------------------------ */
/* the component                                                       */
/* ------------------------------------------------------------------ */

const RM = "(prefers-reduced-motion: reduce)";
const subscribeRM = (cb: () => void) => {
  const m = window.matchMedia(RM);
  m.addEventListener("change", cb);
  return () => m.removeEventListener("change", cb);
};
const getRM = () => window.matchMedia(RM).matches;
const getRMServer = () => false;

export default function MotionPrior() {
  const reduced = useSyncExternalStore(subscribeRM, getRM, getRMServer);
  const [choice, setChoice] = useState<boolean | null>(null);
  const playing = choice ?? !reduced;
  const [inView, setInView] = useState(false);
  // Starts settled (= the server render and the reduced-motion view).
  const [el, setEl] = useState(RUN);
  const elRef = useRef(RUN);
  const fresh = useRef(true);
  const rootRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const node = rootRef.current;
    if (!node || typeof IntersectionObserver === "undefined") return;
    const io = new IntersectionObserver(([e]) => setInView(e.isIntersecting), { threshold: 0.1 });
    io.observe(node);
    return () => io.disconnect();
  }, []);

  useEffect(() => {
    if (!playing || !inView) return;
    let raf = 0;
    let last = -1;
    const tick = (now: number) => {
      if (fresh.current) {
        // first run: start from pure noise
        fresh.current = false;
        elRef.current = 0;
      }
      const dt = last < 0 ? 0 : Math.min(50, now - last);
      last = now;
      elRef.current = (elRef.current + dt) % CYCLE;
      setEl(elRef.current);
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [playing, inView]);

  const toggle = () => {
    if (!playing && elRef.current >= RUN) {
      // replay from noise rather than from the hold
      fresh.current = false;
      elRef.current = 0;
      setEl(0);
    }
    setChoice(!playing);
  };

  const { done, flash } = phaseOf(el);

  return (
    <div ref={rootRef}>
      <Part1 />
      <div style={{ borderTop: "1px solid var(--rule)", margin: "18px 0" }} />
      <Part2 pulse={flash} level={levelOf(done)} />
      <div style={{ borderTop: "1px solid var(--rule)", margin: "18px 0" }} />
      <Part3 el={el} />
      <div
        style={{
          display: "flex",
          alignItems: "center",
          gap: 12,
          marginTop: 10,
          fontFamily: FONT,
          fontSize: 13,
          color: "var(--muted)",
        }}
      >
        <button
          type="button"
          onClick={toggle}
          aria-label={playing ? "pause the animation" : "play the animation"}
          style={{
            display: "inline-flex",
            alignItems: "center",
            gap: 6,
            padding: "3px 12px",
            border: "1px solid var(--rule)",
            borderRadius: 99,
            background: "#fff",
            color: "var(--ink)",
            fontFamily: FONT,
            fontSize: 13,
            cursor: "pointer",
          }}
        >
          <svg width={10} height={10} viewBox="0 0 10 10" aria-hidden="true" style={{ display: "block", width: 10, height: 10, minWidth: 0, borderRadius: 0 }}>
            {playing ? (
              <g fill="var(--ink)">
                <rect x={1} y={1} width={3} height={8} rx={0.5} />
                <rect x={6} y={1} width={3} height={8} rx={0.5} />
              </g>
            ) : (
              <path d="M 2 1 L 9 5 L 2 9 Z" fill="var(--ink)" />
            )}
          </svg>
          {playing ? "pause" : "play"}
        </button>
        <span style={{ fontFamily: MONO, fontSize: 12.5 }}>
          steps left {Math.max(0, STEPS - done)} / {STEPS} · noise level ≈ {levelOf(done)}
        </span>
      </div>
    </div>
  );
}
