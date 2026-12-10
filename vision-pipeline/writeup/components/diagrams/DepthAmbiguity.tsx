// Why one camera cannot tell size from distance, and how two cameras can.
// The motion is in DepthAmbiguity.css: a hand slides along the viewing cone and the two rays draw in.

import "./DepthAmbiguity.css";

const FONT = "var(--font-sans)";

// A stylised hand silhouette (palm + four fingers + thumb) of total height h,
// centred on (cx, cy). Drawn twice: a thick dark pass, then a white fill pass
// on top, so only the outer outline shows.
function handParts(cx: number, cy: number, h: number) {
  const u = h / 1.7;
  const bottom = cy + h / 2;
  const palmTop = bottom - 0.8 * u;
  const fw = 0.19 * u;
  const fingers: [number, number][] = [
    [-0.33, 0.75],
    [-0.11, 0.9],
    [0.11, 0.82],
    [0.32, 0.6],
  ];
  return {
    palm: { x: cx - 0.45 * u, y: palmTop, w: 0.9 * u, h: 0.8 * u, r: 0.16 * u },
    fingers: fingers.map(([dx, len]) => ({
      x: cx + dx * u - fw / 2,
      y: palmTop - len * u,
      w: fw,
      h: len * u + 0.2 * u,
      r: fw / 2,
    })),
    thumb: {
      x: cx - 0.45 * u - 0.1 * u,
      y: palmTop + 0.05 * u,
      w: 0.2 * u,
      h: 0.6 * u,
      r: 0.1 * u,
      // rotate about its lower end so it splays outwards
      rot: `rotate(-35 ${cx - 0.45 * u} ${palmTop + 0.6 * u})`,
    },
  };
}

function Hand({
  cx,
  cy,
  h,
  stroke = "var(--ink)",
  fill = "#fff",
  sw = 1.2,
  vectorEffect,
}: {
  cx: number;
  cy: number;
  h: number;
  stroke?: string;
  fill?: string;
  sw?: number;
  vectorEffect?: "non-scaling-stroke";
}) {
  const p = handParts(cx, cy, h);
  const shapes = (paint: { fill: string; stroke?: string; strokeWidth?: number }) => (
    <g {...paint}>
      <rect x={p.palm.x} y={p.palm.y} width={p.palm.w} height={p.palm.h} rx={p.palm.r} vectorEffect={vectorEffect} />
      {p.fingers.map((f, i) => (
        <rect key={i} x={f.x} y={f.y} width={f.w} height={f.h} rx={f.r} vectorEffect={vectorEffect} />
      ))}
      <rect
        x={p.thumb.x}
        y={p.thumb.y}
        width={p.thumb.w}
        height={p.thumb.h}
        rx={p.thumb.r}
        transform={p.thumb.rot}
        vectorEffect={vectorEffect}
      />
    </g>
  );
  return (
    <g>
      {shapes({ fill: stroke, stroke, strokeWidth: sw * 2 })}
      {shapes({ fill })}
    </g>
  );
}

// Camera icon: body to the left of (cx, cy), lens pointing right, centre at (cx, cy).
function Camera({ cx, cy }: { cx: number; cy: number }) {
  return (
    <g stroke="var(--ink)" strokeWidth={1.3} fill="#fff" strokeLinejoin="round">
      <rect x={cx - 38} y={cy - 12} width={30} height={24} rx={4} />
      <path d={`M ${cx - 8} ${cy - 6} L ${cx} ${cy - 10} L ${cx} ${cy + 10} L ${cx - 8} ${cy + 6} Z`} />
      <rect x={cx - 32} y={cy - 17} width={10} height={5} rx={1.5} />
    </g>
  );
}

// ---- left panel geometry: one camera, one viewing cone ----
const C: [number, number] = [78, 130]; // camera centre
const K = 0.22; // cone half-height per unit distance
const half = (x: number) => K * (x - C[0]);
const CONE_END = 430;
const IMG_X = 145;
const SMALL_X = 205;
const BIG_X = 380;

// ---- right panel geometry: two cameras, one point ----
const CAM1: [number, number] = [530, 90];
const CAM2: [number, number] = [530, 175];
const P: [number, number] = [790, 133]; // point on the hand
const R_HAND_H = 110;
const R_HAND_CY = P[1] - 55 + (0.4 * R_HAND_H) / 1.7; // puts P at the palm centre

const chips = [
  { x: 250, w: 136, label: "known hand size" },
  { x: 400, w: 104, label: "table plane" },
  { x: 518, w: 190, label: "depth network (learned)" },
];

export default function DepthAmbiguity() {
  return (
    <svg
      viewBox="0 0 900 340"
      role="img"
      aria-label="Depth ambiguity. With one camera, a small hand near the camera and a big hand far away fill the same viewing cone and project to the same pixels. With two cameras a baseline B apart, rays from both meet at one point on the hand, and the disparity d gives depth Z = f times B over d. In mono the tie is broken by known hand size, the table plane, or a learned depth network."
    >
      <defs>
        <marker
          id="da-arrow"
          viewBox="0 0 10 10"
          refX={9}
          refY={5}
          markerWidth={7}
          markerHeight={7}
          orient="auto-start-reverse"
        >
          <path d="M 0 1 L 9 5 L 0 9" fill="none" stroke="var(--ink)" strokeWidth={1.5} />
        </marker>
      </defs>

      {/* ================= left: one camera ================= */}
      <rect x={10} y={8} width={435} height={250} rx={8} fill="#fff" stroke="var(--rule)" />
      <text x={30} y={33} fontFamily={FONT} fontSize={15} fontWeight={600} fill="var(--ink)">
        one camera
      </text>

      {/* viewing cone */}
      <path
        d={`M ${C[0]} ${C[1]} L ${CONE_END} ${C[1] - half(CONE_END)} L ${CONE_END} ${C[1] + half(CONE_END)} Z`}
        fill="var(--surface)"
        stroke="none"
      />
      <line x1={C[0]} y1={C[1]} x2={CONE_END} y2={C[1] - half(CONE_END)} stroke="var(--muted)" strokeWidth={1} />
      <line x1={C[0]} y1={C[1]} x2={CONE_END} y2={C[1] + half(CONE_END)} stroke="var(--muted)" strokeWidth={1} />

      {/* image plane with the projected silhouette */}
      <line x1={IMG_X} y1={C[1] - 22} x2={IMG_X} y2={C[1] + 22} stroke="var(--ink)" strokeWidth={1.5} />
      <Hand cx={IMG_X} cy={C[1]} h={2 * half(IMG_X)} stroke="var(--body)" fill="var(--body)" sw={0.5} />
      <text x={IMG_X} y={100} textAnchor="middle" fontFamily={FONT} fontSize={12} fill="var(--muted)">
        image
      </text>

      <Camera cx={C[0]} cy={C[1]} />
      <text x={56} y={164} textAnchor="middle" fontFamily={FONT} fontSize={12} fill="var(--muted)">
        camera
      </text>

      {/* the two hands, each exactly filling the cone */}
      <Hand cx={SMALL_X} cy={C[1]} h={2 * half(SMALL_X)} />
      <text x={SMALL_X} y={180} textAnchor="middle" fontFamily={FONT} fontSize={13} fill="var(--body)">
        small, near
      </text>
      <Hand cx={BIG_X} cy={C[1]} h={2 * half(BIG_X)} />
      <text x={BIG_X} y={220} textAnchor="middle" fontFamily={FONT} fontSize={13} fill="var(--body)">
        big, far
      </text>
      {/* a hand that travels along the cone, scaled about the camera so it fills the cone at every distance */}
      <g className="da-ghost" aria-hidden="true">
        <Hand cx={SMALL_X} cy={C[1]} h={2 * half(SMALL_X)} stroke="var(--seen)" vectorEffect="non-scaling-stroke" />
      </g>

      <text x={227} y={245} textAnchor="middle" fontFamily={FONT} fontSize={14} fontWeight={500} fill="var(--ink)">
        same pixels: small &amp; near = big &amp; far
      </text>

      {/* ================= right: two cameras ================= */}
      <rect x={455} y={8} width={435} height={250} rx={8} fill="#fff" stroke="var(--rule)" />
      <text x={475} y={33} fontFamily={FONT} fontSize={15} fontWeight={600} fill="var(--ink)">
        two cameras
      </text>

      <Hand cx={P[0]} cy={R_HAND_CY} h={R_HAND_H} />

      {/* rays from both camera centres to the same point */}
      <line className="da-ray" pathLength={1} x1={CAM1[0]} y1={CAM1[1]} x2={P[0]} y2={P[1]} stroke="var(--seen)" strokeWidth={1.3} />
      <line className="da-ray" pathLength={1} x1={CAM2[0]} y1={CAM2[1]} x2={P[0]} y2={P[1]} stroke="var(--seen)" strokeWidth={1.3} />
      <circle cx={P[0]} cy={P[1]} r={4.5} fill="var(--seen)" />

      <Camera cx={CAM1[0]} cy={CAM1[1]} />
      <Camera cx={CAM2[0]} cy={CAM2[1]} />

      {/* baseline B */}
      <g stroke="var(--ink)" strokeWidth={1.2}>
        <line x1={482} y1={CAM1[1]} x2={482} y2={CAM2[1]} />
        <line x1={477} y1={CAM1[1]} x2={487} y2={CAM1[1]} />
        <line x1={477} y1={CAM2[1]} x2={487} y2={CAM2[1]} />
      </g>
      <text x={470} y={137} textAnchor="middle" fontFamily={FONT} fontSize={15} fontStyle="italic" fill="var(--ink)">
        B
      </text>

      {/* depth Z */}
      <line
        className="da-z"
        x1={CAM1[0] + 4}
        y1={208}
        x2={P[0]}
        y2={208}
        stroke="var(--ink)"
        strokeWidth={1}
        markerStart="url(#da-arrow)"
        markerEnd="url(#da-arrow)"
      />
      <line className="da-z" x1={P[0]} y1={164} x2={P[0]} y2={214} stroke="var(--muted)" strokeWidth={1} strokeDasharray="3 3" />
      <rect x={652} y={198} width={20} height={20} fill="#fff" />
      <text x={662} y={213} textAnchor="middle" fontFamily={FONT} fontSize={15} fontStyle="italic" fill="var(--ink)">
        Z
      </text>

      <text x={672} y={245} textAnchor="middle" fontFamily={FONT} fontSize={14} fontWeight={500} fill="var(--ink)">
        disparity <tspan fontStyle="italic">d</tspan> → depth <tspan fontStyle="italic">Z</tspan> ={" "}
        <tspan fontStyle="italic">f</tspan>{"\u2009·\u2009"}<tspan fontStyle="italic">B</tspan> / <tspan fontStyle="italic">d</tspan>
      </text>

      {/* ================= strip: tie-breakers ================= */}
      <rect x={10} y={268} width={880} height={62} rx={8} fill="var(--surface)" stroke="var(--rule)" />
      <text x={30} y={304} fontFamily={FONT} fontSize={14} fill="var(--body)">
        what breaks the tie in mono:
      </text>
      {chips.map((c) => (
        <g key={c.label}>
          <rect x={c.x} y={284} width={c.w} height={30} rx={15} fill="#fff" stroke="var(--rule)" strokeWidth={1.2} />
          <text
            x={c.x + c.w / 2}
            y={303.5}
            textAnchor="middle"
            fontFamily={FONT}
            fontSize={13}
            fill="var(--ink)"
          >
            {c.label}
          </text>
        </g>
      ))}
    </svg>
  );
}
