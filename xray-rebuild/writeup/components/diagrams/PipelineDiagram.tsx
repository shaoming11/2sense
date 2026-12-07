type Where = "gpu" | "cpu" | "both";

const SANS = "var(--font-sans)";
const MONO = "var(--font-mono)";

function whereColor(where: Where) {
  if (where === "gpu") return "var(--gpu)";
  if (where === "cpu") return "var(--local)";
  return "var(--rule)";
}

function Step({
  x,
  y,
  w,
  h = 40,
  name,
  detail,
  where,
}: {
  x: number;
  y: number;
  w: number;
  h?: number;
  name: string;
  detail: string | string[];
  where: Where;
}) {
  const details = Array.isArray(detail) ? detail : [detail];
  const n = 1 + details.length;
  const block = 14 + 18 * (n - 1);
  const first = y + (h - block) / 2 + 11;
  const stroke = whereColor(where);
  return (
    <g>
      <rect
        x={x}
        y={y}
        width={w}
        height={h}
        rx={8}
        fill="#fff"
        stroke={stroke}
        strokeOpacity={where === "both" ? 1 : 0.55}
        strokeWidth={1}
      />
      {where === "both" ? (
        <>
          <rect x={x + 7} y={y + 8} width={3} height={(h - 16) / 2} rx={1.5} fill="var(--gpu)" />
          <rect x={x + 7} y={y + h / 2} width={3} height={(h - 16) / 2} rx={1.5} fill="var(--local)" />
        </>
      ) : (
        <rect x={x + 7} y={y + 8} width={3} height={h - 16} rx={1.5} fill={stroke} />
      )}
      <text x={x + 16} y={first} fontFamily={SANS} fontSize={12.5} fontWeight={600} fill="var(--ink)">
        {name}
      </text>
      <text
        x={x + w - 10}
        y={first}
        textAnchor="end"
        fontFamily={MONO}
        fontSize={11}
        fontWeight={500}
      >
        {where === "both" ? (
          <>
            <tspan fill="var(--gpu)">gpu</tspan>
            <tspan fill="var(--muted)">→</tspan>
            <tspan fill="var(--local)">cpu</tspan>
          </>
        ) : (
          <tspan fill={stroke}>{where}</tspan>
        )}
      </text>
      {details.map((d, i) => (
        <text
          key={i}
          x={x + 16}
          y={first + 18 * (i + 1)}
          fontFamily={SANS}
          fontSize={11}
          fill="var(--muted)"
        >
          {d}
        </text>
      ))}
    </g>
  );
}

function Panel({
  x,
  y,
  w,
  h,
  title,
}: {
  x: number;
  y: number;
  w: number;
  h: number;
  title: string;
}) {
  return (
    <g>
      <rect x={x} y={y} width={w} height={h} rx={10} fill="var(--surface)" />
      <text x={x + 12} y={y + 20} fontFamily={SANS} fontSize={13} fontWeight={600} fill="var(--ink)">
        {title}
      </text>
    </g>
  );
}

function Arrow({ x1, y1, x2, y2 }: { x1: number; y1: number; x2: number; y2: number }) {
  return (
    <line
      x1={x1}
      y1={y1}
      x2={x2}
      y2={y2}
      stroke="var(--muted)"
      strokeWidth={1.25}
      markerEnd="url(#pl-arrow)"
    />
  );
}

function EdgeLabel({
  x,
  y,
  children,
  anchor = "start",
}: {
  x: number;
  y: number;
  children: string;
  anchor?: "start" | "middle" | "end";
}) {
  return (
    <text x={x} y={y} textAnchor={anchor} fontFamily={SANS} fontSize={11} fill="var(--muted)">
      {children}
    </text>
  );
}

export default function PipelineDiagram() {
  return (
    <svg
      viewBox="0 0 900 732"
      role="img"
      aria-label="the x-ray pipeline: one egocentric rgb video goes through six stages (camera and world frame, hands, objects, hidden hands, labels, retarget) to an overlay video and a mujoco scene. each step is marked by where it runs, rented gpu box or cpu only, and every stage is scored against oakink2, arctic and dexycb ground truth."
    >
      <defs>
        <marker
          id="pl-arrow"
          viewBox="0 0 10 10"
          refX={9}
          refY={5}
          markerWidth={7}
          markerHeight={7}
          orient="auto-start-reverse"
        >
          <path d="M1,1 L9,5 L1,9" fill="none" stroke="var(--muted)" strokeWidth={1.5} strokeLinecap="round" strokeLinejoin="round" />
        </marker>
      </defs>

      {/* input */}
      <rect x={20} y={16} width={560} height={56} rx={8} fill="#fff" stroke="var(--ink)" strokeWidth={1.25} />
      <text x={34} y={39} fontFamily={SANS} fontSize={13} fontWeight={600} fill="var(--ink)">
        egocentric video · one rgb camera (no depth, no imu)
      </text>
      <text x={34} y={58} fontFamily={SANS} fontSize={12} fill="var(--muted)">
        intrinsics from iphone metadata or dataset calibration
      </text>
      <text x={566} y={39} textAnchor="end" fontFamily={MONO} fontSize={11} fill="var(--muted)">
        input
      </text>

      {/* legend */}
      <g fontFamily={SANS} fontSize={12} fill="var(--body)">
        <rect x={622} y={22} width={3} height={13} rx={1.5} fill="var(--gpu)" />
        <text x={634} y={33}>
          <tspan fontFamily={MONO} fontSize={11} fill="var(--gpu)">gpu</tspan>
          <tspan dx={6}>rented gpu box</tspan>
        </text>
        <rect x={622} y={40} width={3} height={13} rx={1.5} fill="var(--local)" />
        <text x={634} y={51}>
          <tspan fontFamily={MONO} fontSize={11} fill="var(--local)">cpu</tspan>
          <tspan dx={6}>cpu only (box or laptop)</tspan>
        </text>
        <line x1={618} y1={65} x2={650} y2={65} stroke="var(--muted)" strokeWidth={1.25} markerEnd="url(#pl-arrow)" />
        <text x={658} y={69}>data flow</text>
      </g>

      <Arrow x1={300} y1={72} x2={300} y2={99} />

      {/* 1 · camera & world frame */}
      <Panel x={20} y={100} w={860} h={82} title="1 · camera & world frame" />
      <Step x={32} y={130} w={270} name="hawor camera" detail="droid-slam + metric3d · metric path" where="gpu" />
      <Step x={315} y={130} w={270} name="metric depth" detail="metric3d, rescaled · depth per frame" where="both" />
      <Step x={598} y={130} w={270} name="gravity & table plane" detail="klt tracks → triangulate → ransac" where="cpu" />

      <Arrow x1={225} y1={182} x2={225} y2={213} />
      <EdgeLabel x={233} y={202}>camera path, depth</EdgeLabel>
      <Arrow x1={675} y1={182} x2={675} y2={213} />
      <EdgeLabel x={683} y={202}>camera path, depth, table plane</EdgeLabel>

      {/* 2 · hands */}
      <Panel x={20} y={214} w={410} h={182} title="2 · hands" />
      <Step x={32} y={244} w={187} name="hawor hands" detail="mano per frame" where="gpu" />
      <Step x={231} y={244} w={187} name="sam 2.1 masks" detail="hand outlines" where="gpu" />
      <Step x={32} y={294} w={187} name="mediapipe" detail="2d keypoints" where="cpu" />
      <Step x={231} y={294} w={187} name="hands23 boxes" detail="place missed hands" where="cpu" />
      <Step
        x={32}
        y={344}
        w={386}
        name="global solve (stage 6)"
        detail="2d + outline + smoothing + one shape + footprint depth"
        where="cpu"
      />

      {/* 3 · objects */}
      <Panel x={470} y={214} w={410} h={182} title="3 · objects" />
      <Step x={482} y={244} w={187} name="discover objects" detail="hands23 + sam 2" where="gpu" />
      <Step x={681} y={244} w={187} name="rigid / deformable" detail="classify each object" where="cpu" />
      <Step x={482} y={294} w={187} name="sam 3d objects" detail="mesh per object" where="gpu" />
      <Step x={681} y={294} w={187} name="megapose" detail="start pose" where="gpu" />
      <Step
        x={482}
        y={344}
        w={386}
        name="point tracker + mask fit"
        detail="follows the hands, sits on the table"
        where="cpu"
      />

      <Arrow x1={431} y1={364} x2={469} y2={364} />
      <EdgeLabel x={450} y={356} anchor="middle">hands</EdgeLabel>

      <Arrow x1={150} y1={396} x2={150} y2={427} />
      <EdgeLabel x={158} y={416}>hand poses</EdgeLabel>
      <Arrow x1={400} y1={396} x2={400} y2={427} />
      <Arrow x1={500} y1={396} x2={500} y2={427} />
      <Arrow x1={750} y1={396} x2={750} y2={427} />
      <EdgeLabel x={758} y={416}>object poses, meshes</EdgeLabel>

      {/* 4 · hidden hands */}
      <Panel x={20} y={428} w={260} h={132} title="4 · hidden hands (motion prior)" />
      <Step x={32} y={458} w={236} name="diffusion motion prior" detail="trained on oakink2 + arctic" where="cpu" />
      <Step x={32} y={508} w={236} name="free-space rule" detail="forearm keys · hidden grasp" where="cpu" />

      {/* 5 · labels */}
      <Panel x={320} y={428} w={260} h={132} title="5 · labels" />
      <Step x={332} y={458} w={236} name="contact segments" detail="hands23 + fingertip distance" where="cpu" />
      <Step x={332} y={508} w={236} name="action segments" detail="qwen3-vl 8b · open vocabulary" where="gpu" />

      {/* 6 · retarget */}
      <Panel x={620} y={428} w={260} h={132} title="6 · retarget" />
      <Step
        x={632}
        y={458}
        w={236}
        h={90}
        name="mujoco scene"
        detail={["mano hands → smpl-x human by ik", "objects as boxes or meshes"]}
        where="cpu"
      />

      <Arrow x1={281} y1={503} x2={319} y2={503} />
      <Arrow x1={581} y1={503} x2={619} y2={503} />

      <Arrow x1={380} y1={560} x2={380} y2={591} />
      <Arrow x1={750} y1={560} x2={750} y2={591} />

      {/* outputs */}
      <rect x={20} y={592} width={410} height={76} rx={8} fill="#fff" stroke="var(--ink)" strokeWidth={1.25} />
      <text x={34} y={614} fontFamily={SANS} fontSize={13} fontWeight={600} fill="var(--ink)">
        overlay video
      </text>
      <text x={416} y={614} textAnchor="end" fontFamily={MONO} fontSize={11} fill="var(--muted)">
        output
      </text>
      <text x={34} y={634} fontFamily={SANS} fontSize={12} fill="var(--body)">
        hand and object meshes, contact + action labels
      </text>
      <text x={34} y={653} fontFamily={SANS} fontSize={12} fill="var(--body)">
        <tspan fill="var(--seen)" fontWeight={600}>seen</tspan>
        <tspan dx={4}>vs</tspan>
        <tspan dx={4} fill="var(--inferred)" fontWeight={600}>inferred</tspan>
        <tspan>, frame by frame</tspan>
      </text>

      <rect x={470} y={592} width={410} height={76} rx={8} fill="#fff" stroke="var(--ink)" strokeWidth={1.25} />
      <text x={484} y={614} fontFamily={SANS} fontSize={13} fontWeight={600} fill="var(--ink)">
        mujoco scene
      </text>
      <text x={866} y={614} textAnchor="end" fontFamily={MONO} fontSize={11} fill="var(--muted)">
        output
      </text>
      <text x={484} y={634} fontFamily={SANS} fontSize={12} fill="var(--body)">
        smpl-x human + mano hands + objects
      </text>
      <text x={484} y={653} fontFamily={SANS} fontSize={12} fill="var(--body)">
        replaying the task in simulation
      </text>

      {/* ground truth band */}
      <rect
        x={20}
        y={688}
        width={860}
        height={30}
        rx={8}
        fill="none"
        stroke="var(--rule)"
        strokeWidth={1}
        strokeDasharray="4 4"
      />
      <text x={450} y={707} textAnchor="middle" fontFamily={SANS} fontSize={12} fill="var(--body)">
        <tspan>every stage is scored against</tspan>
        <tspan dx={4} fill="var(--ink)" fontWeight={600}>ground truth</tspan>
        <tspan>: oakink2 · arctic · dexycb</tspan>
      </text>
    </svg>
  );
}
