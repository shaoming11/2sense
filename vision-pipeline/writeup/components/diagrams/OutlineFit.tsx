// Fitting a 3D mesh's drawn outline to a 2D segmentation mask, iteratively:
// render the mesh, compare its outline to the mask, adjust pose and scale.
// The motion is in OutlineFit.css: in each panel after the first, an outline travels from the previous panel's pose
// to this one, and lands on the static outline.

import "./OutlineFit.css";

const SANS = "var(--font-sans)";
const MONO = "var(--font-mono)";

const PANEL_W = 196;
const PANEL_X = [12, 236, 460, 684];
const PANEL_Y = 24;

// Eraser-like blob, centred on the origin. The same path is the target mask
// and (scaled, moved) the drawn outline of the mesh.
const BLOB =
  "M-58 -22 Q-60 -32 -48 -33 L50 -30 Q60 -29 59 -18 L57 22 Q56 32 45 32 L-46 31 Q-58 30 -58 20 Z";
const MASK = { x: 98, y: 112, r: -10 };

type Step = { title: string; overlap: string; x: number; y: number; r: number; s: number };
const STEPS: Step[] = [
  { title: "iter 0", overlap: "0.21", x: 72, y: 96, r: 4, s: 0.55 },
  { title: "iter 5", overlap: "0.44", x: 86, y: 104, r: -3, s: 0.76 },
  { title: "iter 20", overlap: "0.58", x: 95, y: 110, r: -8, s: 0.91 },
  { title: "converged", overlap: "0.63", x: 98, y: 112, r: -10, s: 0.985 },
];

function Panel({ step, first, ghost }: { step: Step; first: boolean; ghost?: string }) {
  return (
    <>
      <rect x={0} y={10} width={PANEL_W} height={212} rx={8} fill="#fff" stroke="var(--rule)" strokeWidth={1} />
      <text x={14} y={34} fontSize={14} fontWeight={600} fill="var(--ink)" fontFamily={SANS}>
        {step.title}
      </text>
      {/* target mask */}
      <path
        d={BLOB}
        transform={`translate(${MASK.x} ${MASK.y}) rotate(${MASK.r})`}
        fill="var(--seen)"
        fillOpacity={0.18}
        stroke="var(--seen)"
        strokeWidth={1}
      />
      {/* hand covering one corner: those pixels are ignored */}
      <ellipse
        cx={160}
        cy={84}
        rx={24}
        ry={12}
        transform="rotate(-35 160 84)"
        fill="var(--muted)"
        fillOpacity={0.3}
        stroke="var(--muted)"
        strokeWidth={1}
        strokeDasharray="3 2"
      />
      {/* drawn outline of the mesh at the current pose */}
      <path
        d={BLOB}
        transform={`translate(${step.x} ${step.y}) rotate(${step.r}) scale(${step.s})`}
        fill="none"
        stroke="var(--inferred)"
        strokeWidth={1.75}
        strokeLinejoin="round"
        vectorEffect="non-scaling-stroke"
      />
      {/* the previous step's outline, travelling to this one (its pose is in OutlineFit.css) */}
      {ghost && (
        <path
          className={ghost}
          aria-hidden="true"
          d={BLOB}
          fill="none"
          stroke="var(--inferred)"
          strokeWidth={1.75}
          strokeLinejoin="round"
          vectorEffect="non-scaling-stroke"
        />
      )}
      {first && (
        <text textAnchor="middle" fontSize={12} fill="var(--inferred)" fontFamily={SANS}>
          <tspan x={PANEL_W / 2} y={174}>
            drawn too small
          </tspan>
          <tspan x={PANEL_W / 2} y={189}>
            → placed too far
          </tspan>
        </text>
      )}
      <text x={PANEL_W / 2} y={209} textAnchor="middle" fontSize={13} fontFamily={SANS} fill="var(--muted)">
        overlap{" "}
        <tspan fontFamily={MONO} fill="var(--ink)">
          {step.overlap}
        </tspan>
      </text>
    </>
  );
}

export default function OutlineFit() {
  return (
    <svg
      viewBox="0 0 900 340"
      role="img"
      aria-label="Fitting a mesh outline to a segmentation mask over iterations: at iteration 0 the drawn outline is too small, so the object is placed too far away (overlap 0.21); it grows and shifts over iterations 5 and 20 (0.44, 0.58) until it matches the mask (0.63). The loss counts mask pixels not covered, drawn pixels outside the mask with hand pixels ignored, plus smoothness over time."
      style={{ width: "100%", height: "auto", display: "block" }}
    >
      <defs>
        <marker id="of-arrow" viewBox="0 0 10 10" refX={9} refY={5} markerWidth={7} markerHeight={7} orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="var(--muted)" />
        </marker>
        <marker id="of-arrow-ink" viewBox="0 0 10 10" refX={8} refY={5} markerWidth={6} markerHeight={6} orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="var(--ink)" />
        </marker>
      </defs>

      {/* legend */}
      <g fontFamily={SANS} fontSize={13} fill="var(--body)">
        <rect x={12} y={10} width={16} height={11} rx={3} fill="var(--seen)" fillOpacity={0.18} stroke="var(--seen)" strokeWidth={1} />
        <text x={34} y={20}>target mask</text>
        <line x1={140} y1={15.5} x2={160} y2={15.5} stroke="var(--inferred)" strokeWidth={1.75} />
        <text x={166} y={20}>drawn outline of the 3D mesh</text>
        <ellipse cx={398} cy={15.5} rx={9} ry={5} fill="var(--muted)" fillOpacity={0.3} stroke="var(--muted)" strokeWidth={1} strokeDasharray="3 2" />
        <text x={414} y={20}>hand pixels (ignored)</text>
      </g>

      {/* arrows between panels */}
      {PANEL_X.slice(0, 3).map((x, i) => (
        <line
          key={i}
          x1={x + PANEL_W + 4}
          y1={PANEL_Y + 112}
          x2={x + PANEL_W + 24}
          y2={PANEL_Y + 112}
          stroke="var(--muted)"
          strokeWidth={1.5}
          markerEnd="url(#of-arrow)"
        />
      ))}

      {STEPS.map((step, i) => (
        <g key={step.title} transform={`translate(${PANEL_X[i]} ${PANEL_Y})`}>
          <Panel step={step} first={i === 0} ghost={i === 0 ? undefined : `of-g${i}`} />
        </g>
      ))}

      {/* loss strip */}
      <rect x={12} y={258} width={876} height={74} rx={8} fill="var(--surface)" stroke="none" />
      <g fontFamily={SANS} fontSize={13} fill="var(--body)">
        <text x={28} y={282} fontWeight={600} fill="var(--ink)">
          minimise
        </text>
        <text x={104} y={282}>pixels of mask not covered</text>
        <text x={104} y={300}>+ drawn pixels outside mask (hand pixels ignored)</text>
        <text x={104} y={318}>+ smooth over time</text>
      </g>

      {/* render / compare / adjust cycle */}
      <g fill="none" stroke="var(--ink)" strokeWidth={1.5}>
        <path d="M541 288 A20 20 0 0 1 579 288" markerEnd="url(#of-arrow-ink)" />
        <path d="M579 302 A20 20 0 0 1 541 302" markerEnd="url(#of-arrow-ink)" />
      </g>
      <text fontFamily={SANS} fontSize={13} fill="var(--body)">
        <tspan x={598} y={291}>
          {"render → compare →"}
        </tspan>
        <tspan x={598} y={309}>
          {"adjust pose/scale → render"}
        </tspan>
      </text>
    </svg>
  );
}
