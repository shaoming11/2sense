// How every stage is evaluated: datasets give rgb video and mocap truth; only
// the video goes through the pipeline; the score compares estimate to truth.
// The swap test replaces one stage with truth to price that stage.
// The overlays (rings, dots, the fix line) are added for the loop in EvalLoop.css.

import type { CSSProperties } from "react";
import "./EvalLoop.css";

const SANS = "var(--font-sans)";

// animation-delay for an overlay, in seconds from the start of the cycle
const at = (s: number) => ({ "--d": `${s}s` }) as CSSProperties;

type Dataset = { name: string; lines: string[]; dim?: boolean };
const DATASETS: Dataset[] = [
  { name: "OakInk2", lines: ["head camera, hands, body,", "objects, action labels"] },
  { name: "ARCTIC", lines: ["bimanual, body, second dataset", "(nothing tuned on it)"] },
  { name: "DexYCB", lines: ["real depth sensor,", "reference only"], dim: true },
];
const CARD_X = 12;
const CARD_W = 260;
const CARD_H = 70;
const CARD_Y = [34, 114, 194];

const STAGES: string[][] = [["camera"], ["hands"], ["objects"], ["hidden", "hands"], ["labels"], ["sim"]];
const FRAME_X = 296;
const FRAME_W = 398;
const BOX_X0 = 306;
const BOX_W = 58;
const BOX_STEP = 64;
const SWAPPED = 2; // "objects"

function Chip({ x, y, w, label, color }: { x: number; y: number; w: number; label: string; color: string }) {
  return (
    <g>
      <rect x={x} y={y} width={w} height={18} rx={9} fill={color} fillOpacity={0.08} stroke={color} strokeWidth={1} />
      <text x={x + w / 2} y={y + 13} textAnchor="middle" fontSize={12} fill={color} fontFamily={SANS}>
        {label}
      </text>
    </g>
  );
}

function StageRow({ y, swap, lit }: { y: number; swap: boolean; lit?: "stages" | "swap" }) {
  const cy = y + 24;
  return (
    <g>
      <line x1={BOX_X0 + 10} y1={cy} x2={BOX_X0 + 5 * BOX_STEP + BOX_W - 10} y2={cy} stroke="var(--muted)" strokeWidth={1} />
      {STAGES.map((lines, i) => {
        const x = BOX_X0 + i * BOX_STEP;
        const isTruth = swap && i === SWAPPED;
        return (
          <g key={i}>
            {isTruth && <rect x={x} y={y} width={BOX_W} height={48} rx={8} fill="#fff" />}
            <rect
              x={x}
              y={y}
              width={BOX_W}
              height={48}
              rx={8}
              fill={isTruth ? "var(--truth)" : "#fff"}
              fillOpacity={isTruth ? 0.12 : 1}
              stroke={isTruth ? "var(--truth)" : "var(--body)"}
              strokeWidth={isTruth ? 1.5 : 1}
              strokeDasharray={isTruth ? "4 3" : undefined}
            />
            {lit === "stages" && (
              <rect aria-hidden className="ev-ring" style={at(1 + i * 0.9)} x={x} y={y} width={BOX_W} height={48} rx={8} fill="none" stroke="var(--seen)" strokeWidth={2} />
            )}
            {lit === "swap" && isTruth && (
              <rect aria-hidden className="ev-ring" style={at(8.3)} x={x} y={y} width={BOX_W} height={48} rx={8} fill="none" stroke="var(--truth)" strokeWidth={2} />
            )}
            {isTruth ? (
              <text textAnchor="middle" fontFamily={SANS}>
                <tspan x={x + BOX_W / 2} y={cy - 3} fontSize={12} fill="var(--muted)">
                  objects
                </tspan>
                <tspan x={x + BOX_W / 2} y={cy + 13} fontSize={13} fontWeight={600} fill="var(--truth)">
                  truth
                </tspan>
              </text>
            ) : (
              <text textAnchor="middle" fontSize={13} fill="var(--ink)" fontFamily={SANS}>
                {lines.map((l, j) => (
                  <tspan key={j} x={x + BOX_W / 2} y={cy + 4.5 + (j - (lines.length - 1) / 2) * 15}>
                    {l}
                  </tspan>
                ))}
              </text>
            )}
          </g>
        );
      })}
    </g>
  );
}

export default function EvalLoop() {
  const truthX = BOX_X0 + SWAPPED * BOX_STEP + BOX_W / 2;
  return (
    <svg
      viewBox="0 0 900 368"
      role="img"
      aria-label="Evaluation loop: three datasets (OakInk2, ARCTIC, DexYCB) each give rgb video and mocap truth. Only the video goes through the six-stage pipeline (camera, hands, objects, hidden hands, labels, sim); the truth bypasses it to the score, which reports error per stage and per frame class (seen, missed, out of view). The swap test replaces one stage with ground truth; the drop in final error is what that stage costs. Fix the costliest stage, re-run, repeat. Tuned on 8 clips, tested on 16 clips nothing was shaped on."
      style={{ width: "100%", height: "auto", display: "block" }}
    >
      <defs>
        <marker id="ev-arrow-seen" viewBox="0 0 10 10" refX={9} refY={5} markerWidth={7} markerHeight={7} orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="var(--seen)" />
        </marker>
        <marker id="ev-arrow-truth" viewBox="0 0 10 10" refX={9} refY={5} markerWidth={7} markerHeight={7} orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="var(--truth)" />
        </marker>
        <marker id="ev-arrow-ink" viewBox="0 0 10 10" refX={9} refY={5} markerWidth={7} markerHeight={7} orient="auto-start-reverse">
          <path d="M0 0 L10 5 L0 10 z" fill="var(--ink)" />
        </marker>
      </defs>

      {/* datasets */}
      <text x={CARD_X} y={22} fontSize={13} fill="var(--muted)" fontFamily={SANS}>
        datasets
      </text>
      {DATASETS.map((d, i) => {
        const y = CARD_Y[i];
        return (
          <g key={d.name} opacity={d.dim ? 0.75 : 1}>
            <rect
              x={CARD_X}
              y={y}
              width={CARD_W}
              height={CARD_H}
              rx={8}
              fill="#fff"
              stroke="var(--rule)"
              strokeWidth={1}
              strokeDasharray={d.dim ? "4 3" : undefined}
            />
            <text x={CARD_X + 12} y={y + 23} fontSize={14} fontWeight={600} fill="var(--ink)" fontFamily={SANS}>
              {d.name}
            </text>
            <Chip x={CARD_X + 98} y={y + 10} w={66} label="rgb video" color="var(--seen)" />
            <Chip x={CARD_X + 170} y={y + 10} w={80} label="mocap truth" color="var(--truth)" />
            <text fontSize={12} fill="var(--body)" fontFamily={SANS}>
              {d.lines.map((l, j) => (
                <tspan key={j} x={CARD_X + 12} y={y + 44 + j * 15}>
                  {l}
                </tspan>
              ))}
            </text>
          </g>
        );
      })}
      {/* bracket gathering the three datasets */}
      <path d="M275 40 H282 V258 H275" fill="none" stroke="var(--muted)" strokeWidth={1} />
      {/* a video dot drops from the datasets into the pipeline */}
      <circle aria-hidden className="ev-video" cx={282} cy={44} r={3.5} fill="var(--seen)" />

      {/* feedback loop: score -> pipeline */}
      <path d="M820 50 C820 26 560 26 560 50" fill="none" stroke="var(--ink)" strokeWidth={1.25} markerEnd="url(#ev-arrow-ink)" />
      <path aria-hidden className="ev-fix" pathLength={1} d="M820 50 C820 26 560 26 560 50" fill="none" stroke="var(--seen)" strokeWidth={2.25} />
      <text x={690} y={18} textAnchor="middle" fontSize={13} fill="var(--ink)" fontFamily={SANS}>
        fix the stage that costs most, re-run, repeat
      </text>

      {/* pipeline */}
      <rect x={FRAME_X} y={50} width={FRAME_W} height={90} rx={8} fill="var(--surface)" stroke="var(--rule)" strokeWidth={1} />
      <text x={FRAME_X + 10} y={70} fontSize={12} fill="var(--muted)" fontFamily={SANS}>
        pipeline · sees rgb video only
      </text>
      <StageRow y={80} swap={false} lit="stages" />

      {/* rgb video in, estimate out */}
      <line x1={282} y1={104} x2={295} y2={104} stroke="var(--seen)" strokeWidth={1.5} markerEnd="url(#ev-arrow-seen)" />
      <line x1={694} y1={104} x2={717} y2={104} stroke="var(--seen)" strokeWidth={1.5} markerEnd="url(#ev-arrow-seen)" />
      <circle aria-hidden className="ev-hop1" cx={694} cy={104} r={3.5} fill="var(--seen)" />

      {/* truth bypass */}
      <line x1={282} y1={160} x2={717} y2={160} stroke="var(--truth)" strokeWidth={1.5} markerEnd="url(#ev-arrow-truth)" />
      <circle aria-hidden className="ev-truth" cx={282} cy={160} r={3.5} fill="var(--truth)" />
      <text x={500} y={154} fontSize={12} fill="var(--truth)" fontFamily={SANS}>
        mocap truth skips the pipeline
      </text>

      {/* score */}
      <rect x={718} y={50} width={170} height={130} rx={8} fill="#fff" stroke="var(--ink)" strokeWidth={1.25} />
      <rect aria-hidden className="ev-ring" style={at(6.2)} x={718} y={50} width={170} height={130} rx={8} fill="none" stroke="var(--ink)" strokeWidth={2} />
      <g fontFamily={SANS} fontSize={13} fill="var(--body)">
        <text x={730} y={74} fontSize={14} fontWeight={600} fill="var(--ink)">
          score
        </text>
        <text x={730} y={96}>
          <tspan fill="var(--seen)">estimate</tspan> vs <tspan fill="var(--truth)">truth</tspan>
        </text>
        <text x={730} y={116}>→ error per stage,</text>
        <text x={730} y={134}>per frame class:</text>
        <text x={730} y={154}>
          <tspan fill="var(--seen)">seen</tspan> / <tspan fill="var(--inferred)">missed</tspan> /
        </text>
        <text x={730} y={170} fill="var(--muted)">
          out of view
        </text>
      </g>

      {/* swap test */}
      <rect x={FRAME_X} y={196} width={FRAME_W} height={90} rx={8} fill="var(--surface)" stroke="var(--rule)" strokeWidth={1} />
      <text x={FRAME_X + 10} y={216} fontSize={13} fontWeight={600} fill="var(--ink)" fontFamily={SANS}>
        swap test
      </text>
      <StageRow y={226} swap={true} lit="swap" />
      <line x1={truthX} y1={161} x2={truthX} y2={225} stroke="var(--truth)" strokeWidth={1.25} strokeDasharray="4 3" markerEnd="url(#ev-arrow-truth)" />
      <circle aria-hidden className="ev-down" cx={truthX} cy={161} r={3.5} fill="var(--truth)" />
      <line x1={694} y1={250} x2={717} y2={250} stroke="var(--seen)" strokeWidth={1.5} markerEnd="url(#ev-arrow-seen)" />
      <circle aria-hidden className="ev-hop2" cx={694} cy={250} r={3.5} fill="var(--seen)" />
      <rect x={718} y={196} width={170} height={90} rx={8} fill="#fff" stroke="var(--ink)" strokeWidth={1.25} />
      <rect aria-hidden className="ev-ring" style={at(9.8)} x={718} y={196} width={170} height={90} rx={8} fill="none" stroke="var(--ink)" strokeWidth={2} />
      <g fontFamily={SANS} fontSize={13} fill="var(--body)">
        <text x={730} y={220} fontWeight={600} fill="var(--ink)">
          final error drops
        </text>
        <text x={730} y={246}>by Δ = the cost of</text>
        <text x={730} y={264}>the objects stage</text>
      </g>
      <text fontSize={13} fill="var(--body)" fontFamily={SANS}>
        <tspan x={FRAME_X} y={310}>
          {"replace one stage with ground truth → how much does the final error drop?"}
        </tspan>
        <tspan x={FRAME_X} y={328}>
          {"that's what the stage costs"}
        </tspan>
      </text>

      <text x={CARD_X} y={356} fontSize={13} fill="var(--muted)" fontFamily={SANS}>
        {"tuned on 8 clips → tested on 16 clips nothing was shaped on"}
      </text>
    </svg>
  );
}
