import type { EvidenceGraph as Graph, GatedClaim, GraphNode } from "../types";
import { Empty, Icon, Panel } from "./ui";

const W = 760;
const BOX_X = 84;
const BOX_W = 320;
const ROW = 34;
const HEAD = 28;
const PAD = 8;
const GAP = 14;
const CLAIM_X = 540;
const CLAIM_W = 206;
const CLAIM_H = 128;

const KIND_RANK: Record<string, number> = { incident: 0, receipt: 1, schedule: 2 };

interface Placed { node: GraphNode; y: number }
interface Family { name: string; nodes: GraphNode[]; y: number; h: number }

function layout(nodes: GraphNode[]) {
  const groups = new Map<string, GraphNode[]>();
  for (const n of nodes) {
    if (n.kind === "claim") continue;
    const key = n.family ?? "unknown";
    groups.set(key, [...(groups.get(key) ?? []), n]);
  }
  const ordered = [...groups.entries()].sort(([a, an], [b, bn]) =>
    (KIND_RANK[an[0].kind] - KIND_RANK[bn[0].kind]) || a.localeCompare(b));
  const families: Family[] = [];
  const placed = new Map<string, Placed>();
  let y = 10;
  for (const [name, members] of ordered) {
    const sorted = [...members].sort((a, b) =>
      (a.depends_on?.length ?? 0) - (b.depends_on?.length ?? 0) || a.id.localeCompare(b.id));
    const h = HEAD + sorted.length * ROW + PAD;
    sorted.forEach((n, i) => placed.set(n.id, { node: n, y: y + HEAD + i * ROW + ROW / 2 }));
    families.push({ name, nodes: sorted, y, h });
    y += h + GAP;
  }
  return { families, placed, height: Math.max(y, CLAIM_H + 40) };
}

function tagFor(n: GraphNode): string {
  if (n.kind === "schedule") return "change schedule";
  if (n.kind === "receipt") return `receipt for ${n.witnesses?.join(", ")}`;
  if (n.depends_on?.length) return `copy via ${n.depends_on.join(" → ")}`;
  if (n.requires_witness) return "needs witness";
  return "original";
}

const stroke = (v: string) => ({ stroke: `var(${v})` });

export function EvidenceGraph({ graph, gating }: { graph: Graph; gating: GatedClaim }) {
  const { families, placed, height } = layout(graph.nodes);
  const claim = graph.nodes.find((n) => n.kind === "claim");
  const H = height + 10;
  const cy = Math.min(Math.max(height / 2, CLAIM_H / 2 + 10), H - CLAIM_H / 2 - 10);
  const anyRead = graph.nodes.some((n) => n.read);

  return (
    <Panel step={3} title="Dual-evidence graph"
      subtitle="Claim support follows trusted lineage, so copies collapse into one family; collection receipts only witness acquisition and never count toward k.">
      {!anyRead && <div className="mb-3"><Empty>No records were read in this scenario; the source catalog is shown unread.</Empty></div>}
      {/* Below ~640px the graph scrolls inside its own box instead of shrinking past legibility. */}
      <div className="w-full overflow-x-auto">
        <svg viewBox={`0 0 ${W} ${H}`} className="h-auto w-full min-w-[640px]" role="img"
          aria-label={`Evidence graph: k = ${gating.k}, ${gating.eligible ? "eligible" : "withheld"}`}>
          <defs>
            {[["support", "--series-1"], ["witness", "--series-3"], ["conflict", "--status-critical"], ["muted", "--context"]].map(([id, v]) => (
              <marker key={id} id={`arrow-${id}`} viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M0 0L8 4L0 8z" style={{ fill: `var(${v})` }} />
              </marker>
            ))}
          </defs>

          {families.map((f) => {
            const copies = f.nodes.filter((n) => n.depends_on?.length).length;
            return (
              <g key={f.name}>
                <rect x={BOX_X} y={f.y} width={BOX_W} height={f.h} rx={10} style={{ fill: "var(--surface-2)", ...stroke("--border") }} />
                <text x={BOX_X + 10} y={f.y + 18} className="fill-current text-[11px]" style={{ fill: "var(--text-secondary)" }}>
                  <tspan fontWeight={600} style={{ fill: "var(--text-primary)" }}>family {f.name}</tspan>
                  {copies > 0 && <tspan> · {f.nodes.length} records collapse, count once</tspan>}
                </text>
                {f.nodes.map((n) => {
                  const p = placed.get(n.id)!;
                  const top = p.y - (ROW - 8) / 2;
                  return (
                    <g key={n.id} opacity={n.read ? 1 : 0.55}>
                      <title>{`${n.id} · ${n.source ?? "unknown source"} · ${n.event_type ?? ""}${n.timestamp ? ` · ${n.timestamp}` : ""}${n.read ? "" : " · not read"}`}</title>
                      <rect x={BOX_X + 8} y={top} width={BOX_W - 16} height={ROW - 8} rx={6}
                        style={{ fill: "var(--surface-1)", ...stroke(n.read ? "--text-secondary" : "--border") }}
                        strokeDasharray={n.read ? undefined : "4 3"} />
                      <text x={BOX_X + 18} y={p.y + 4} className="text-[12px]" style={{ fill: "var(--text-primary)" }}>
                        <tspan fontFamily="ui-monospace, monospace" fontWeight={600}>{n.id}</tspan>
                        <tspan dx={8} fontFamily="ui-monospace, monospace">{n.source}</tspan>
                      </text>
                      <text x={BOX_X + BOX_W - 18} y={p.y + 4} textAnchor="end" className="text-[10.5px]" style={{ fill: "var(--text-secondary)" }}>
                        {n.read ? tagFor(n) : `not read · ${tagFor(n)}`}
                      </text>
                    </g>
                  );
                })}
              </g>
            );
          })}

          {graph.acquisition_witness_edges.map((e) => {
            const a = placed.get(e.from), b = placed.get(e.to);
            if (!a || !b) return null;
            const x = BOX_X + 8, bend = BOX_X - 56, mid = (a.y + b.y) / 2;
            const v = e.read ? "--series-3" : "--context";
            return (
              <g key={`${e.from}-${e.to}`}>
                <path d={`M${x} ${a.y} C${bend} ${a.y}, ${bend} ${b.y}, ${x} ${b.y}`} fill="none" strokeWidth={2}
                  strokeDasharray="2 4" strokeLinecap="round" style={stroke(v)} markerEnd={`url(#arrow-${e.read ? "witness" : "muted"})`} />
                <text x={bend + 2} y={mid + 4} textAnchor="middle" className="text-[10.5px]" style={{ fill: "var(--text-secondary)" }}>witness</text>
              </g>
            );
          })}

          {claim && graph.claim_support_edges.map((e, i, all) => {
            const a = placed.get(e.from);
            if (!a) return null;
            const ty = cy - ((all.length - 1) * 10) / 2 + i * 10;
            const x1 = BOX_X + BOX_W - 8, mx = (x1 + CLAIM_X) / 2;
            const counted = e.counted_toward_k;
            return (
              <path key={`s-${e.from}`} d={`M${x1} ${a.y} C${mx} ${a.y}, ${mx} ${ty}, ${CLAIM_X - 2} ${ty}`} fill="none"
                strokeWidth={counted ? 2 : 1.5} style={stroke(counted ? "--series-1" : "--context")}
                markerEnd={`url(#arrow-${counted ? "support" : "muted"})`}>
                <title>{`${e.from} supports ${e.to} (family ${e.family})${counted ? ", counted toward k" : ", not counted"}`}</title>
              </path>
            );
          })}

          {claim && graph.counterevidence_edges.map((e) => {
            const a = placed.get(e.from);
            if (!a) return null;
            const x1 = BOX_X + BOX_W - 8, ty = cy + CLAIM_H / 2 - 14, mx = (x1 + CLAIM_X) / 2;
            return (
              <g key={`c-${e.from}`}>
                <path d={`M${x1} ${a.y} C${mx} ${a.y}, ${mx} ${ty}, ${CLAIM_X - 2} ${ty}`} fill="none" strokeWidth={1.75}
                  strokeDasharray="6 4" style={stroke("--status-critical")} markerEnd="url(#arrow-conflict)" />
                <text x={mx} y={(a.y + ty) / 2 - 6} textAnchor="middle" className="text-[11px]" fontWeight={600}
                  style={{ fill: "var(--text-primary)" }}>conflict</text>
              </g>
            );
          })}

          {claim ? (
            <g>
              <rect x={CLAIM_X} y={cy - CLAIM_H / 2} width={CLAIM_W} height={CLAIM_H} rx={12}
                style={{ fill: "var(--surface-1)", ...stroke(gating.eligible ? "--series-1" : "--text-secondary") }} strokeWidth={1.5} />
              <text x={CLAIM_X + 14} y={cy - CLAIM_H / 2 + 24} className="text-[12px]" fontWeight={700} style={{ fill: "var(--text-primary)" }}>
                Claim {claim.id} · {claim.claim_type}
              </text>
              <text x={CLAIM_X + 14} y={cy - CLAIM_H / 2 + 42} className="text-[11px]" fontFamily="ui-monospace, monospace" style={{ fill: "var(--text-secondary)" }}>
                {claim.subject}
              </text>
              <text x={CLAIM_X + 14} y={cy - CLAIM_H / 2 + 72} className="text-[24px]" fontWeight={700} style={{ fill: "var(--text-primary)" }}>
                k = {gating.k}
                <tspan dx={6} className="text-[11px]" fontWeight={400} style={{ fill: "var(--text-secondary)" }}>of 2 needed</tspan>
              </text>
              <text x={CLAIM_X + 14} y={cy - CLAIM_H / 2 + 100} className="text-[12px]" fontWeight={600} style={{ fill: "var(--text-primary)" }}>
                {gating.eligible ? "✓ escalation eligible" : "✕ escalation withheld"}
              </text>
            </g>
          ) : (
            <text x={CLAIM_X + CLAIM_W / 2} y={cy} textAnchor="middle" className="text-[12px]" style={{ fill: "var(--text-secondary)" }}>
              No claim evaluated
            </text>
          )}
        </svg>
      </div>

      <ul className="mt-3 flex flex-wrap gap-x-5 gap-y-2 text-xs text-muted" aria-label="Legend">
        <LegendLine v="--series-1" label="Claim support, counted toward k" />
        <LegendLine v="--context" label="Support not counted" />
        <LegendLine v="--series-3" dash="2 4" label="Acquisition witness" />
        <LegendLine v="--status-critical" dash="6 4" label="Change-schedule conflict" />
        <li className="flex items-center gap-1.5">
          <svg width="22" height="12" aria-hidden><rect x="1" y="1" width="20" height="10" rx="3" fill="none" strokeDasharray="3 2" style={{ stroke: "var(--text-secondary)" }} /></svg>
          Not read
        </li>
      </ul>

      <div className="mt-4 grid grid-cols-2 gap-3 text-sm sm:grid-cols-4">
        <Stat label="k reached" value={`${gating.k} / 2`} />
        <Stat label="Families counted" value={gating.families.join(", ") || "none"} />
        <Stat label="Unwitnessed" value={gating.unwitnessed_families?.join(", ") || "none"} />
        <Stat label="Conflicts" value={gating.contradictions.join(", ") || "none"} />
      </div>
      {gating.deficits.length > 0 && (
        <p className="mt-3 flex flex-wrap items-center gap-1.5 text-xs text-muted">
          <Icon name="block" className="h-3.5 w-3.5" /> Gate deficits:
          {gating.deficits.map((d) => <span key={d} className="rounded border border-line px-1.5 py-0.5 font-mono">{d}</span>)}
        </p>
      )}
    </Panel>
  );
}

function LegendLine({ v, label, dash }: { v: string; label: string; dash?: string }) {
  return (
    <li className="flex items-center gap-1.5">
      <svg width="26" height="10" aria-hidden>
        <line x1="1" y1="5" x2="25" y2="5" strokeWidth="2" strokeDasharray={dash} strokeLinecap="round" style={{ stroke: `var(${v})` }} />
      </svg>
      {label}
    </li>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className="rounded-lg bg-sunken px-3 py-2">
      <div className="text-xs text-muted">{label}</div>
      <div className="mt-0.5 truncate font-mono text-sm font-semibold" title={value}>{value}</div>
    </div>
  );
}
