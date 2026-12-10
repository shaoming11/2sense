import "./GravityPlane.css";

// Gravity from video alone: track corners, triangulate them with the SLAM
// camera path, fit a plane, and call the plane's normal "up".

const SANS = "var(--font-sans)";

const PANEL_W = 196;
const PANEL_X = [12, 236, 460, 684];

// Corner features kept on the table / background (panel 1, local coords).
const KEPT: [number, number][] = [
  [30, 110], [52, 132], [40, 162], [74, 114], [92, 150], [64, 174],
  [108, 128], [28, 72], [60, 68], [118, 100], [100, 176], [150, 94],
  [170, 70], [136, 66],
];
// Corners that land on the hand: dropped.
const DROPPED: [number, number][] = [[146, 136], [157, 151], [165, 167], [141, 170]];

// Panel 2: cameras along the SLAM path and the 3D points they see.
const CAMS: { x: number; y: number; a: number }[] = [
  { x: 51, y: 163, a: -59 },
  { x: 98, y: 156, a: -86 },
  { x: 145, y: 163, a: -115 },
];
const PTS: [number, number][] = [[62, 76], [104, 64], [146, 82]];

// Panel 3: points on the table plane, and outliers off it.
const INLIERS: [number, number][] = [
  [60, 140], [90, 128], [120, 138], [150, 118], [100, 114], [74, 150], [40, 152], [130, 150],
];
const OUTLIERS: [number, number][] = [[46, 80], [132, 72], [160, 184]];

function Card({ n, title }: { n: number; title: string }) {
  return (
    <>
      <rect x={0} y={10} width={PANEL_W} height={232} rx={8} fill="#fff" stroke="var(--rule)" strokeWidth={1} />
      <circle cx={22} cy={34} r={11} fill="var(--ink)" />
      <text x={22} y={38.5} textAnchor="middle" fontSize={13} fontWeight={600} fill="#fff" fontFamily={SANS}>
        {n}
      </text>
      <text x={40} y={39} fontSize={14} fontWeight={600} fill="var(--ink)" fontFamily={SANS}>
        {title}
      </text>
    </>
  );
}

function Caption({ lines }: { lines: string[] }) {
  return (
    <text textAnchor="middle" fontSize={13} fill="var(--body)" fontFamily={SANS}>
      {lines.map((l, i) => (
        <tspan key={i} x={PANEL_W / 2} y={216 + i * 17}>
          {l}
        </tspan>
      ))}
    </text>
  );
}

export default function GravityPlane() {
  return (
    <svg
      viewBox="0 0 900 290"
      role="img"
      aria-label="Finding which way is down from video alone: track corner features (dropping points on hands), triangulate them with the SLAM camera path, fit a plane through the points with RANSAC, and take the table normal as the up axis."
      style={{ width: "100%", height: "auto", display: "block" }}
    >
      <defs>
        <marker id="gp-arrow" viewBox="0 0 10 10" refX={9} refY={5} markerWidth={7} markerHeight={7} orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="var(--muted)" />
        </marker>
        <marker id="gp-arrow-seen" viewBox="0 0 10 10" refX={9} refY={5} markerWidth={6} markerHeight={6} orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="var(--seen)" />
        </marker>
        <marker id="gp-arrow-ink" viewBox="0 0 10 10" refX={9} refY={5} markerWidth={6} markerHeight={6} orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="var(--ink)" />
        </marker>
      </defs>

      {/* arrows between panels */}
      {PANEL_X.slice(0, 3).map((x, i) => (
        <line
          key={i}
          x1={x + PANEL_W + 4}
          y1={126}
          x2={x + PANEL_W + 24}
          y2={126}
          stroke="var(--muted)"
          strokeWidth={1.5}
          markerEnd="url(#gp-arrow)"
        />
      ))}

      {/* 1 track corners */}
      <g transform={`translate(${PANEL_X[0]} 0)`}>
        <Card n={1} title="track corners" />
        <rect x={14} y={54} width={168} height={132} rx={4} fill="#fff" stroke="var(--muted)" strokeWidth={1} />
        {/* table top, far edge */}
        <path d="M14 94 L182 88 L182 186 L14 186 Z" fill="var(--surface)" stroke="none" />
        <line x1={14} y1={94} x2={182} y2={88} stroke="var(--rule)" strokeWidth={1} />
        {KEPT.map(([x, y], i) => (
          <g key={i} className="gp-pt">
            <line x1={x} y1={y} x2={x - 9} y2={y + 3} stroke="var(--seen)" strokeOpacity={0.45} strokeWidth={1.5} strokeLinecap="round" />
            <circle cx={x} cy={y} r={2.5} fill="var(--seen)" />
          </g>
        ))}
        {/* hand */}
        <path
          d="M134 186 L134 156 Q134 146 142 146 L142 128 Q142 123 146 123 Q150 123 150 128 L150 144 L152 124 Q152 119 156 119 Q160 119 160 124 L159 144 L162 127 Q162 122 166 122 Q170 122 170 127 L168 150 Q174 146 177 150 L170 168 L168 186 Z"
          fill="var(--muted)"
          fillOpacity={0.15}
          stroke="var(--muted)"
          strokeWidth={1}
          strokeLinejoin="round"
        />
        <rect x={128} y={112} width={52} height={72} rx={3} fill="none" stroke="var(--muted)" strokeWidth={1} strokeDasharray="4 3" />
        {DROPPED.map(([x, y], i) => (
          <g key={i} stroke="var(--muted)" strokeWidth={1.25}>
            <circle cx={x} cy={y} r={2.5} fill="none" />
            <line x1={x - 4} y1={y - 4} x2={x + 4} y2={y + 4} />
            <line x1={x - 4} y1={y + 4} x2={x + 4} y2={y - 4} />
          </g>
        ))}
        <Caption lines={["KLT optical flow,", "points on hands dropped"]} />
      </g>

      {/* 2 triangulate */}
      <g transform={`translate(${PANEL_X[1]} 0)`}>
        <Card n={2} title="triangulate" />
        {CAMS.map((c, i) =>
          PTS.map(([px, py], j) => (
            <line
              className="gp-ray"
              key={`${i}-${j}`}
              x1={c.x}
              y1={c.y}
              x2={px}
              y2={py}
              stroke="var(--seen)"
              strokeOpacity={0.4}
              strokeWidth={1}
              strokeDasharray="3 3"
            />
          )),
        )}
        <path d="M20 176 Q98 136 176 176" fill="none" stroke="var(--muted)" strokeWidth={1.5} strokeDasharray="5 4" />
        {CAMS.map((c, i) => (
          <g key={i} transform={`translate(${c.x} ${c.y}) rotate(${c.a})`}>
            <rect x={-9} y={-6} width={13} height={12} rx={2} fill="#fff" stroke="var(--ink)" strokeWidth={1.25} />
            <path d="M4 -3 L10 -6 L10 6 L4 3 Z" fill="var(--ink)" />
          </g>
        ))}
        {PTS.map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r={4} fill="var(--seen)" />
        ))}
        <Caption lines={["with the SLAM camera path"]} />
      </g>

      {/* 3 fit a plane */}
      <g transform={`translate(${PANEL_X[2]} 0)`}>
        <Card n={3} title="fit a plane" />
        <g className="gp-plane">
          <path d="M20 158 L130 158 L178 108 L68 108 Z" fill="var(--seen)" fillOpacity={0.08} stroke="var(--seen)" strokeWidth={1.25} strokeLinejoin="round" />
        </g>
        {INLIERS.map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r={3} fill="var(--seen)" />
        ))}
        {OUTLIERS.map(([x, y], i) => (
          <circle key={i} cx={x} cy={y} r={3.5} fill="#fff" stroke="var(--muted)" strokeWidth={1.25} />
        ))}
        <text x={56} y={76} textAnchor="start" fontSize={12} fill="var(--muted)" fontFamily={SANS}>
          outliers
        </text>
        <Caption lines={["RANSAC through the points"]} />
      </g>

      {/* 4 world frame */}
      <g transform={`translate(${PANEL_X[3]} 0)`}>
        <Card n={4} title="world frame" />
        <path d="M20 170 L130 170 L178 120 L68 120 Z" fill="var(--surface)" stroke="var(--muted)" strokeWidth={1} strokeLinejoin="round" />
        <path d="M99 136 L108 136 L108 145" fill="none" stroke="var(--muted)" strokeWidth={1} />
        <line className="gp-ax-x" x1={99} y1={145} x2={146} y2={145} stroke="var(--ink)" strokeWidth={1.5} markerEnd="url(#gp-arrow-ink)" />
        <line className="gp-ax-y" x1={99} y1={145} x2={126} y2={117} stroke="var(--ink)" strokeWidth={1.5} markerEnd="url(#gp-arrow-ink)" />
        <line className="gp-ax-z" x1={99} y1={145} x2={99} y2={66} stroke="var(--seen)" strokeWidth={2} markerEnd="url(#gp-arrow-seen)" />
        <circle cx={99} cy={145} r={2.5} fill="var(--ink)" />
        <text className="gp-ax-lbl" x={108} y={74} fontSize={14} fontWeight={600} fill="var(--seen)" fontFamily={SANS}>
          z
        </text>
        <text className="gp-ax-lbl" x={150} y={150} fontSize={14} fontWeight={600} fill="var(--ink)" fontFamily={SANS}>
          x
        </text>
        <text className="gp-ax-lbl" x={130} y={115} fontSize={14} fontWeight={600} fill="var(--ink)" fontFamily={SANS}>
          y
        </text>
        <Caption lines={["z = table normal = up"]} />
      </g>

      <text x={450} y={274} textAnchor="middle" fontSize={13} fill="var(--muted)" fontFamily={SANS}>
        {"a flagged fit: gravity fit on each half of the clip; halves > 5° apart → don't trust it"}
      </text>
    </svg>
  );
}
