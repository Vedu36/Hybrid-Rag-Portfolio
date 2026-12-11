import type { Project, ProjectMotif } from "@/lib/site";
import { cn } from "@/lib/utils";

function Grid({ id }: { id: string }) {
  return (
    <g opacity="0.22">
      <defs>
        <pattern
          id={`art-grid-${id}`}
          width="32"
          height="32"
          patternUnits="userSpaceOnUse"
        >
          <path
            d="M 32 0 L 0 0 0 32"
            fill="none"
            stroke="currentColor"
            strokeWidth="0.5"
          />
        </pattern>
      </defs>
      <rect width="400" height="240" fill={`url(#art-grid-${id})`} />
    </g>
  );
}

function Database({ accent }: { accent: string }) {
  return (
    <>
      <g className="animate-drift motion-reduce:animate-none">
        {[0, 1, 2].map((index) => (
          <g key={index} transform={`translate(0 ${index * 44})`}>
            <ellipse
              cx="200"
              cy="110"
              rx="63"
              ry="20"
              fill="none"
              stroke={accent}
              strokeOpacity={0.5 - index * 0.1}
              strokeWidth="1"
            />
            <path
              d="M137 110v16c0 11 28 20 63 20s63-9 63-20v-16"
              fill="none"
              stroke={accent}
              strokeOpacity={0.25 - index * 0.04}
              strokeWidth="1"
            />
          </g>
        ))}
      </g>
      <g fill={accent}>
        <circle cx="150" cy="77" r="2.6" />
        <circle cx="250" cy="121" r="2.6" />
        <circle cx="173" cy="165" r="2.6" />
      </g>
      <path
        d="M150 77 L250 121 L173 165"
        fill="none"
        stroke={accent}
        strokeOpacity="0.32"
        strokeDasharray="3 5"
      />
    </>
  );
}

function Document({ accent }: { accent: string }) {
  return (
    <g className="animate-drift motion-reduce:animate-none">
      {[0, 1, 2].map((index) => (
        <g
          key={index}
          transform={`translate(${150 + index * 16} ${62 + index * 10}) rotate(${-5 + index * 4})`}
          opacity={0.42 + index * 0.2}
        >
          <rect
            width="110"
            height="138"
            rx="8"
            fill="#10120e"
            stroke={accent}
            strokeOpacity="0.7"
            strokeWidth="1"
          />
          <path
            d="M18 32h74M18 46h74M18 60h52"
            stroke={accent}
            strokeOpacity="0.3"
            strokeWidth="1"
          />
          <path
            d="M18 86h62M18 100h74M18 114h44"
            stroke={accent}
            strokeOpacity="0.18"
            strokeWidth="1"
          />
          <circle cx="58" cy="72" r="2" fill={accent} />
        </g>
      ))}
    </g>
  );
}

function Orbit({ accent }: { accent: string }) {
  return (
    <g>
      <g transform="translate(200 120)">
        <circle r="34" fill={accent} fillOpacity="0.1" />
        <circle r="34" fill="none" stroke={accent} strokeOpacity="0.35" />
        <circle r="6" fill={accent} />
        {[0, 1, 2].map((index) => (
          <g key={index} transform={`rotate(${index * 60})`}>
            <ellipse
              rx={74 + index * 22}
              ry={30 + index * 8}
              fill="none"
              stroke={accent}
              strokeOpacity={0.24 - index * 0.04}
              strokeWidth="1"
            />
            <circle
              cx={74 + index * 22}
              cy="0"
              r={2 + index * 0.5}
              fill={accent}
              fillOpacity="0.8"
            />
          </g>
        ))}
      </g>
    </g>
  );
}

function Pipeline({ accent }: { accent: string }) {
  const nodes = [
    { x: 92, y: 120 },
    { x: 168, y: 78 },
    { x: 168, y: 162 },
    { x: 252, y: 120 },
    { x: 320, y: 82 },
  ];
  return (
    <g className="animate-drift motion-reduce:animate-none">
      <path
        d="M92 120 L168 78 L252 120 L320 82 M92 120 L168 162 L252 120"
        fill="none"
        stroke={accent}
        strokeOpacity="0.35"
        strokeWidth="1"
        strokeDasharray="4 5"
      />
      {nodes.map((node, index) => (
        <g key={`${node.x}-${node.y}`}>
          <circle
            cx={node.x}
            cy={node.y}
            r={index === 3 ? 16 : 11}
            fill="#10120e"
            stroke={accent}
            strokeOpacity={index === 3 ? 0.9 : 0.45}
          />
          <circle
            cx={node.x}
            cy={node.y}
            r={index === 3 ? 4 : 2.5}
            fill={accent}
          />
        </g>
      ))}
    </g>
  );
}

function Shield({ accent }: { accent: string }) {
  return (
    <g transform="translate(200 120)">
      <path
        d="M0 -70 L56 -42 L56 26 C56 57 28 76 0 88 C-28 76 -56 57 -56 26 L-56 -42 Z"
        fill={accent}
        fillOpacity="0.05"
        stroke={accent}
        strokeOpacity="0.5"
        strokeWidth="1.2"
      />
      <path
        d="M0 -42 L34 -24 L34 20 C34 41 18 54 0 62 C-18 54 -34 41 -34 20 L-34 -24 Z"
        fill="none"
        stroke={accent}
        strokeOpacity="0.22"
        strokeDasharray="3 4"
      />
      <path
        d="M-16 0 L-4 13 L20 -14"
        fill="none"
        stroke={accent}
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="0" cy="-55" r="2" fill={accent} />
      <circle cx="48" cy="32" r="2" fill={accent} fillOpacity="0.6" />
      <circle cx="-48" cy="32" r="2" fill={accent} fillOpacity="0.6" />
    </g>
  );
}

function Pixels({ accent }: { accent: string }) {
  return (
    <g className="animate-drift motion-reduce:animate-none">
      {Array.from({ length: 8 }).map((_, x) =>
        Array.from({ length: 5 }).map((__, y) => {
          const opacity =
            (x * 7 + y * 3) % 5 === 0 ? 0.52 : (x + y) % 3 === 0 ? 0.22 : 0.07;
          return (
            <rect
              key={`${x}-${y}`}
              x={126 + x * 19}
              y={72 + y * 19}
              width="14"
              height="14"
              rx="2"
              fill={accent}
              fillOpacity={opacity}
            />
          );
        }),
      )}
      <rect
        x="164"
        y="91"
        width="52"
        height="52"
        rx="4"
        fill="none"
        stroke={accent}
        strokeOpacity="0.8"
      />
    </g>
  );
}

const motifRenderers: Record<
  ProjectMotif,
  (props: { accent: string }) => React.ReactNode
> = {
  database: Database,
  document: Document,
  orbit: Orbit,
  pipeline: Pipeline,
  shield: Shield,
  pixels: Pixels,
};

export function ProjectArtwork({
  project,
  className,
}: {
  project: Project;
  className?: string;
}) {
  const Motif = motifRenderers[project.motif];
  return (
    <div
      className={cn(
        "relative isolate overflow-hidden bg-ink-soft text-paper/40",
        className,
      )}
      aria-hidden="true"
    >
      <div
        className="absolute inset-0 opacity-60"
        style={{
          background: `radial-gradient(circle at 55% 45%, ${project.accent}22, transparent 55%)`,
        }}
      />
      <svg
        viewBox="0 0 400 240"
        className="relative h-full w-full"
        role="presentation"
      >
        <Grid id={project.slug} />
        <Motif accent={project.accent} />
      </svg>
      <div className="absolute inset-x-0 bottom-0 h-24 bg-gradient-to-t from-ink-soft to-transparent" />
      <span className="absolute left-5 top-5 font-mono text-[0.625rem] uppercase tracking-[0.2em] text-paper/35">
        {project.category}
      </span>
      <span className="absolute right-5 top-5 font-mono text-[0.625rem] uppercase tracking-[0.2em] text-paper/35">
        {project.year}
      </span>
    </div>
  );
}
