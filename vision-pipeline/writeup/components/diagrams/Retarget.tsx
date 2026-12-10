/**
 * The retarget-to-simulation flow (pipeline/stage7_scene.py), with crops from one clip's kinematic playback
 * (OakInk2 sweep 2 clip, public/media/sim/*.jpg).
 *
 * The loop (Retarget.css, one 12 s cycle) lights the steps in the order the text gives them and draws each arrow as its
 * step starts. The dashed, not-built parts stay still.
 */
import type { CSSProperties } from "react";
import "./Retarget.css";

const F = "var(--font-sans)";
const MONO = "var(--font-mono)";

// animation-delay for an overlay, in seconds from the start of the cycle
const at = (s: number) => ({ "--d": `${s}s` }) as CSSProperties;

// a ring around a box, lit for about 1 s starting at s
function Ring({ x, y, w, h, s, r = 8 }: { x: number; y: number; w: number; h: number; s: number; r?: number }) {
  return (
    <rect aria-hidden className="rt-ring" style={at(s)} x={x} y={y} width={w} height={h} rx={r} fill="none" stroke="var(--ink)" strokeWidth={2} />
  );
}

// an arrow drawn in over about 0.6 s starting at s, then faded (same geometry as the base arrow, pathLength 1)
function Draw({ d, s }: { d: string; s: number }) {
  return <path aria-hidden className="rt-draw" style={at(s)} pathLength={1} d={d} fill="none" stroke="var(--ink)" strokeWidth={1.6} />;
}

function Box({
  x, y, w, h, n, title, lines, dashed, ring,
}: { x: number; y: number; w: number; h: number; n?: number | string; title: string; lines: string[]; dashed?: boolean; ring?: number }) {
  return (
    <g>
      <rect x={x} y={y} width={w} height={h} rx={8} fill={dashed ? "none" : "#fff"} stroke="var(--rule)" strokeDasharray={dashed ? "5 4" : undefined} strokeWidth={dashed ? 1.4 : 1} />
      {ring !== undefined && <Ring x={x} y={y} w={w} h={h} s={ring} />}
      <text x={x + 12} y={y + 22} fontSize={13.5} fontWeight={600} fill={dashed ? "var(--muted)" : "var(--ink)"}>
        {n !== undefined ? <tspan fontFamily={MONO} fill="var(--muted)">{n} · </tspan> : null}
        {title}
      </text>
      {lines.map((l, i) => (
        <text key={l} x={x + 12} y={y + 41 + i * 16} fontSize={12} fill="var(--muted)">
          {l}
        </text>
      ))}
    </g>
  );
}

function Thumb({ x, y, w, h, src, alt }: { x: number; y: number; w: number; h: number; src: string; alt: string }) {
  const id = `rt-clip-${x}-${y}`;
  return (
    <g>
      <clipPath id={id}>
        <rect x={x} y={y} width={w} height={h} rx={6} />
      </clipPath>
      <image href={src} x={x} y={y} width={w} height={h} preserveAspectRatio="xMidYMid slice" clipPath={`url(#${id})`}>
        <title>{alt}</title>
      </image>
      <rect x={x} y={y} width={w} height={h} rx={6} fill="none" stroke="var(--rule)" />
    </g>
  );
}

function Branch({ y, n, title, lines, src, alt, ring }: { y: number; n: number; title: string; lines: string[]; src: string; alt: string; ring: number }) {
  const x = 394;
  return (
    <g>
      <rect x={x} y={y} width={320} height={105} rx={8} fill="#fff" stroke="var(--rule)" />
      <Ring x={x} y={y} w={320} h={105} s={ring} />
      <Thumb x={x + 8} y={y + 8} w={102} h={89} src={src} alt={alt} />
      <text x={x + 122} y={y + 24} fontSize={13.5} fontWeight={600} fill="var(--ink)">
        <tspan fontFamily={MONO} fill="var(--muted)">{n} · </tspan>
        {title}
      </text>
      {lines.map((l, i) => (
        <text key={l} x={x + 122} y={y + 44 + i * 16} fontSize={12} fill="var(--muted)">
          {l}
        </text>
      ))}
    </g>
  );
}

export default function Retarget() {
  return (
    <svg
      viewBox="0 0 900 706"
      width="100%"
      role="img"
      aria-label="Retargeting to simulation: the pipeline's hands, camera path, table and objects are put into one gravity-aligned world and smoothed; then the hands become MuJoCo hands, an SMPL-X human is fitted so its wrists meet them, and rigid objects become boxes or meshes; deformable objects (a towel, a bag) are not in the scene yet; together they make one MuJoCo scene with a pose per frame, played back as video. A physics tracker is the next step and is not built."
      fontFamily={F}
    >
      <defs>
        <marker id="rt-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M0,1 L9,5 L0,9" fill="none" stroke="var(--muted)" strokeWidth={1.5} />
        </marker>
      </defs>

      {/* inputs */}
      <rect x={8} y={70} width={176} height={250} rx={8} fill="var(--surface)" />
      <Ring x={8} y={70} w={176} h={250} s={0} />
      <text x={20} y={94} fontSize={13.5} fontWeight={600} fill="var(--ink)">from the pipeline</text>
      {[
        ["var(--seen)", "hands (MANO),", "every frame"],
        ["var(--muted)", "camera path"],
        ["var(--muted)", "up + table plane"],
        ["var(--muted)", "body joints", "(from the head path)"],
        ["#29c7eb", "object points", "+ poses"],
      ].map(([c, a, b], i) => (
        <g key={a}>
          <circle cx={24} cy={120 + i * 40} r={4.5} fill={c} />
          <text x={36} y={124 + i * 40} fontSize={12.5} fill="var(--body)">{a}</text>
          {b ? <text x={36} y={139 + i * 40} fontSize={12} fill="var(--muted)">{b}</text> : null}
        </g>
      ))}

      {/* common steps */}
      <Box x={214} y={70} w={150} h={105} n={1} title="one world" lines={["z up, table top at", "z = 0; everything", "moved into it"]} ring={1.6} />
      <Box x={214} y={205} w={150} h={115} n={2} title="smooth" lines={["jumps are bridged,", "not followed; seen", "frames count 10×"]} ring={3.0} />

      {/* branches: the hands first, then the human, then the objects */}
      <Branch
        y={40}
        n={3}
        title="hands"
        lines={["a MuJoCo body per hand,", "a ball joint per joint;", "tips within 0.5 mm"]}
        src="/media/sim/hands.jpg"
        alt="a simulated hand gripping the jar"
        ring={4.6}
      />
      <Branch
        y={160}
        n={4}
        title="human"
        lines={["SMPL-X sized to the clip;", "its wrists solved onto", "the hands; stands still"]}
        src="/media/sim/human.jpg"
        alt="the simulated person at the table"
        ring={5.4}
      />
      <Branch
        y={280}
        n={5}
        title="objects"
        lines={["a box if the points fit", "one, else a closed mesh", "+ convex pieces to collide"]}
        src="/media/sim/objects.jpg"
        alt="the jar as a mesh in the simulated hand"
        ring={6.2}
      />

      {/* deformable objects: classified upstream, not in the sim yet */}
      <Box x={390} y={400} w={327} h={70} n={6} title="deformable objects" lines={["a towel or a bag: a cloth sheet over its footprint,", "held where the hand grasps it. Not built yet"]} dashed />

      {/* scene + next */}
      <Box x={744} y={160} w={148} h={105} n={7} title="the scene" lines={["one MuJoCo model", "per clip + a pose", "for every frame"]} ring={7.4} />
      <Box x={744} y={40} w={148} h={88} title="physics tracker" lines={["next step: not", "built yet"]} dashed />

      {/* arrows */}
      <g stroke="var(--muted)" strokeWidth={1.4} fill="none" markerEnd="url(#rt-arrow)">
        <path d="M187,122 H210" />
        <path d="M289,178 V201" />
        <path d="M367,262 C380,262 378,92 390,92" />
        <path d="M367,262 C380,262 380,212 390,212" />
        <path d="M367,262 C380,262 380,332 390,332" />
        <path d="M717,92 C732,92 728,200 740,200" />
        <path d="M717,212 H740" />
        <path d="M717,332 C732,332 728,226 740,226" />
        <path d="M818,268 V496" />
      </g>
      <path d="M818,157 V132" stroke="var(--muted)" strokeWidth={1.4} fill="none" strokeDasharray="4 4" markerEnd="url(#rt-arrow)" />
      <path d="M367,262 C380,262 376,435 386,435" stroke="var(--muted)" strokeWidth={1.4} fill="none" strokeDasharray="4 4" markerEnd="url(#rt-arrow)" />

      {/* the arrows drawn in as their step starts (same geometry as the arrows above, no marker) */}
      <Draw d="M187,122 H210" s={1.0} />
      <Draw d="M289,178 V201" s={2.2} />
      <Draw d="M367,262 C380,262 378,92 390,92" s={4.0} />
      <Draw d="M367,262 C380,262 380,212 390,212" s={4.8} />
      <Draw d="M367,262 C380,262 380,332 390,332" s={5.6} />
      <Draw d="M717,92 C732,92 728,200 740,200" s={6.8} />
      <Draw d="M717,212 H740" s={6.8} />
      <Draw d="M717,332 C732,332 728,226 740,226" s={6.8} />
      <Draw d="M818,268 V496" s={8.2} />

      {/* playback strip */}
      <text x={8} y={490} fontSize={13.5} fontWeight={600} fill="var(--ink)">
        playback
        <tspan fontWeight={400} fill="var(--muted)" fontSize={12}>{"  "}the source · the sim through the head camera · the sim from outside</tspan>
      </text>
      <Thumb x={8} y={502} w={884} h={167} src="/media/sim/strip.jpg" alt="kinematic playback: the source frame, the sim through the head camera, the sim from outside" />
      <Ring x={8} y={502} w={884} h={167} s={8.8} r={6} />
      <text x={8} y={692} fontSize={12} fill="var(--muted)">
        kinematic: the sim follows the poses rather than producing them. OakInk2 clip.
      </text>
    </svg>
  );
}
