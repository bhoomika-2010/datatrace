import { Link } from "@tanstack/react-router";
import {
  Box,
  Database,
  ExternalLink,
  FlaskConical,
  FolderGit2,
  Maximize,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { cn } from "@/lib/utils";
import type { Lineage, LineageEdge, LineageNode, LineageNodeType } from "@/services/api";

const NODE_W = 230;
const NODE_H = 88;
const COL_GAP = 130;
const ROW_GAP = 22;

export const TYPE_META: Record<
  LineageNodeType,
  { label: string; icon: typeof Box; card: string; dot: string; stroke: string }
> = {
  project_version: {
    label: "Project Version",
    icon: FolderGit2,
    card: "border-sky-400/60 bg-sky-50 dark:bg-sky-950/40",
    dot: "bg-sky-500",
    stroke: "#0ea5e9",
  },
  dataset_version: {
    label: "Dataset Version",
    icon: Database,
    card: "border-emerald-400/60 bg-emerald-50 dark:bg-emerald-950/40",
    dot: "bg-emerald-500",
    stroke: "#10b981",
  },
  training_run: {
    label: "Training Run",
    icon: FlaskConical,
    card: "border-violet-400/60 bg-violet-50 dark:bg-violet-950/40",
    dot: "bg-violet-500",
    stroke: "#8b5cf6",
  },
  model_version: {
    label: "Model Artifact",
    icon: Box,
    card: "border-orange-400/60 bg-orange-50 dark:bg-orange-950/40",
    dot: "bg-orange-500",
    stroke: "#f97316",
  },
};

const COLUMN: Record<LineageNodeType, number> = {
  project_version: 0,
  dataset_version: 0,
  training_run: 1,
  model_version: 2,
};
const COLUMN_TITLES = ["Inputs · code & data", "Training runs", "Outputs · models"];

type Positioned = LineageNode & { x: number; y: number };

function shortDate(value: string | null): string {
  if (!value) return "";
  const date = new Date(value.endsWith("Z") || value.includes("+") ? value : `${value}Z`);
  return (
    date.toLocaleDateString(undefined, { month: "short", day: "numeric" }) +
    " " +
    date.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })
  );
}

function headlineMetric(metrics: Record<string, number>): [string, number] | null {
  const key =
    ["accuracy", "f1", "roc_auc", "r2", "rmse", "loss"].find((k) => k in metrics) ??
    Object.keys(metrics)[0];
  return key ? [key, metrics[key]!] : null;
}

function fmt(value: number): string {
  if (Number.isInteger(value)) return value.toLocaleString();
  return Math.abs(value) <= 1 ? value.toFixed(3) : value.toFixed(2);
}

/** Layered layout: inputs → runs → outputs. Runs are ordered by version then id; other
 * columns are placed at the barycenter of the runs they connect to, then de-overlapped. */
export function layoutLineage(
  nodes: LineageNode[],
  edges: LineageEdge[],
): { nodes: Positioned[]; width: number; height: number } {
  const flow = edges.filter((e) => e.kind === "flow");
  const runs = nodes.filter((n) => n.type === "training_run");
  const versionNumber = (run: LineageNode) => {
    const source = flow.find((e) => e.target === run.id && e.source.startsWith("project_version:"));
    const v = source ? nodes.find((n) => n.id === source.source) : undefined;
    return v ? Number(v.title.replace(/\D+/g, "")) || 0 : Number.MAX_SAFE_INTEGER;
  };
  runs.sort((a, b) => versionNumber(a) - versionNumber(b) || a.entity_id - b.entity_id);
  const neighbours = (id: string) =>
    flow
      .filter((e) => e.source === id || e.target === id)
      .map((e) => (e.source === id ? e.target : e.source));
  const typeOrder = (n: LineageNode) => (n.type === "project_version" ? 0 : 1);

  /** Place a column at the barycenter of its neighbours in `ref`, then remove overlaps.
   * With keepOrder the given order is preserved (only spacing changes). */
  const place = (
    column: LineageNode[],
    ref: Map<string, number>,
    keepOrder = false,
  ): Map<string, number> => {
    const desired = column.map((n, index) => {
      const ys = neighbours(n.id)
        .map((id) => ref.get(id))
        .filter((y): y is number => y != null);
      return {
        n,
        index,
        y: ys.length ? ys.reduce((a, b) => a + b, 0) / ys.length : Number.POSITIVE_INFINITY,
      };
    });
    if (!keepOrder)
      desired.sort(
        (a, b) => a.y - b.y || typeOrder(a.n) - typeOrder(b.n) || a.n.entity_id - b.n.entity_id,
      );
    const out = new Map<string, number>();
    let next = 0;
    for (const { n, y } of desired) {
      const target = Number.isFinite(y) ? Math.max(y, next) : next;
      out.set(n.id, target);
      next = target + NODE_H + ROW_GAP;
    }
    return out;
  };

  // Sweep: runs (stacked) -> inputs at run barycenters -> runs re-centred on their inputs -> outputs.
  const stacked = new Map(runs.map((r, i) => [r.id, i * (NODE_H + ROW_GAP)]));
  const inputs = place(
    nodes.filter((n) => COLUMN[n.type] === 0),
    stacked,
  );
  const runY = runs.length ? place(runs, inputs, true) : stacked;
  const outputs = place(
    nodes.filter((n) => COLUMN[n.type] === 2),
    runY,
  );
  const positioned = nodes.map((n) => {
    const col = COLUMN[n.type];
    const y = col === 1 ? runY.get(n.id)! : col === 0 ? inputs.get(n.id)! : outputs.get(n.id)!;
    return { ...n, x: col * (NODE_W + COL_GAP) + 60, y: y + 40 };
  });
  const height = Math.max(...positioned.map((n) => n.y + NODE_H), 200) + 40;
  return { nodes: positioned, width: 3 * NODE_W + 2 * COL_GAP + 120, height };
}

/** All nodes reachable upstream and downstream along flow edges. */
export function connectedTo(id: string, edges: LineageEdge[]): Set<string> {
  const flow = edges.filter((e) => e.kind === "flow");
  const seen = new Set([id]);
  const walk = (start: string, dir: "up" | "down") => {
    const stack = [start];
    while (stack.length) {
      const current = stack.pop()!;
      for (const e of flow) {
        const next =
          dir === "down"
            ? e.source === current
              ? e.target
              : null
            : e.target === current
              ? e.source
              : null;
        if (next && !seen.has(next)) {
          seen.add(next);
          stack.push(next);
        }
      }
    }
  };
  walk(id, "up");
  walk(id, "down");
  return seen;
}

export function Legend() {
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
      {(Object.keys(TYPE_META) as LineageNodeType[]).map((type) => (
        <span key={type} className="inline-flex items-center gap-1.5">
          <span className={cn("size-2.5 rounded-sm", TYPE_META[type].dot)} />
          {TYPE_META[type].label}
        </span>
      ))}
      <span className="inline-flex items-center gap-1.5">
        <svg width="26" height="8">
          <line
            x1="0"
            y1="4"
            x2="26"
            y2="4"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeDasharray="4 3"
          />
        </svg>
        next version
      </span>
    </div>
  );
}

function NodeCard({
  node,
  selected,
  dimmed,
  onClick,
}: {
  node: Positioned;
  selected: boolean;
  dimmed: boolean;
  onClick: () => void;
}) {
  const meta = TYPE_META[node.type];
  const Icon = meta.icon;
  const metric = node.type === "training_run" ? headlineMetric(node.metrics) : null;
  const statusTone =
    node.status === "Completed"
      ? "text-success"
      : node.status === "Failed"
        ? "text-destructive"
        : "text-primary";
  return (
    <button
      type="button"
      data-node={node.id}
      onClick={(e) => {
        e.stopPropagation();
        onClick();
      }}
      className={cn(
        "absolute rounded-lg border p-2.5 text-left shadow-sm transition",
        meta.card,
        selected && "ring-2 ring-primary ring-offset-1 ring-offset-background",
        dimmed && "opacity-30",
      )}
      style={{ left: node.x, top: node.y, width: NODE_W, height: NODE_H }}
    >
      <div className="flex items-center gap-1.5 text-[11px] font-medium text-muted-foreground">
        <Icon className="size-3.5" style={{ color: meta.stroke }} />
        {meta.label}
        {node.status && (
          <span className={cn("ml-auto font-semibold", statusTone)}>{node.status}</span>
        )}
      </div>
      <p className="mt-1 truncate text-sm font-semibold" title={node.title}>
        {node.title}
      </p>
      <p className="truncate text-xs text-muted-foreground" title={node.subtitle}>
        {metric ? (
          <span className="font-mono text-foreground">
            {metric[0]} {fmt(metric[1])}
          </span>
        ) : (
          node.subtitle
        )}
        {metric && node.subtitle ? <span> · {node.subtitle}</span> : null}
      </p>
      <p className="truncate text-[10px] text-muted-foreground">{shortDate(node.created_at)}</p>
    </button>
  );
}

function edgePath(a: Positioned, b: Positioned, history: boolean): string {
  if (history) {
    // Same column: arc around the left side of the column.
    const x = a.x,
      y1 = a.y + NODE_H / 2,
      y2 = b.y + NODE_H / 2;
    const bulge = Math.min(55, 18 + Math.abs(y2 - y1) / 6);
    return `M ${x} ${y1} C ${x - bulge} ${y1}, ${x - bulge} ${y2}, ${x} ${y2}`;
  }
  const x1 = a.x + NODE_W,
    y1 = a.y + NODE_H / 2,
    x2 = b.x,
    y2 = b.y + NODE_H / 2;
  const dx = (x2 - x1) / 2;
  return `M ${x1} ${y1} C ${x1 + dx} ${y1}, ${x2 - dx} ${y2}, ${x2} ${y2}`;
}

export function detailLinks(
  node: LineageNode,
  projectId: string,
): { label: string; to: string; params: Record<string, string> }[] {
  switch (node.type) {
    case "project_version":
      return [
        {
          label: "Open project version",
          to: "/projects/$projectId/versions/$versionId",
          params: { projectId, versionId: String(node.entity_id) },
        },
      ];
    case "dataset_version":
      return node.dataset_id
        ? [
            {
              label: "Open dataset",
              to: "/datasets/$datasetId",
              params: { datasetId: String(node.dataset_id) },
            },
          ]
        : [];
    case "training_run":
      return [
        { label: "Open run", to: "/experiments/$runId", params: { runId: String(node.entity_id) } },
        ...(node.execution_id
          ? [
              {
                label: "Execution logs",
                to: "/projects/$projectId/executions/$executionId",
                params: { projectId, executionId: String(node.execution_id) },
              },
            ]
          : []),
      ];
    case "model_version":
      return node.model_id
        ? [
            {
              label: "Open model",
              to: "/models/$modelId",
              params: { modelId: String(node.model_id) },
            },
          ]
        : [];
  }
}

function DetailsPanel({
  node,
  edges,
  nodes,
  projectId,
  onClose,
  onSelect,
}: {
  node: LineageNode;
  edges: LineageEdge[];
  nodes: Map<string, LineageNode>;
  projectId: string;
  onClose: () => void;
  onSelect: (id: string) => void;
}) {
  const meta = TYPE_META[node.type];
  const inputs = edges
    .filter((e) => e.target === node.id)
    .map((e) => ({ e, n: nodes.get(e.source) }))
    .filter((x) => x.n);
  const outputs = edges
    .filter((e) => e.source === node.id)
    .map((e) => ({ e, n: nodes.get(e.target) }))
    .filter((x) => x.n);
  const value = (v: unknown) => (typeof v === "string" ? v : JSON.stringify(v));
  const Rel = ({
    title,
    items,
  }: {
    title: string;
    items: { e: LineageEdge; n?: LineageNode | undefined }[];
  }) =>
    items.length ? (
      <div>
        <p className="mb-1 text-xs font-semibold uppercase text-muted-foreground">{title}</p>
        <div className="space-y-1">
          {items.map(({ e, n }) => (
            <button
              key={e.id}
              type="button"
              onClick={() => onSelect(n!.id)}
              className="flex w-full items-center gap-2 rounded px-1.5 py-1 text-left text-sm hover:bg-muted"
            >
              <span className={cn("size-2 shrink-0 rounded-sm", TYPE_META[n!.type].dot)} />
              <span className="truncate">{n!.title}</span>
              <span className="ml-auto shrink-0 text-xs text-muted-foreground">
                {e.relationship}
              </span>
            </button>
          ))}
        </div>
      </div>
    ) : null;

  return (
    <aside className="flex max-h-full w-full flex-col overflow-hidden rounded-lg border border-border bg-card shadow-card">
      <div className="flex items-start gap-2 border-b border-border p-3">
        <span className={cn("mt-1 size-3 shrink-0 rounded-sm", meta.dot)} />
        <div className="min-w-0 flex-1">
          <p className="text-xs text-muted-foreground">{meta.label}</p>
          <p className="truncate font-semibold" title={node.title}>
            {node.title}
          </p>
          {node.status && (
            <p className="text-xs">
              {node.status}
              {node.duration_seconds != null ? ` · ${node.duration_seconds.toFixed(1)}s` : ""}
            </p>
          )}
        </div>
        <button
          type="button"
          aria-label="Close details"
          onClick={onClose}
          className="rounded p-1 text-muted-foreground hover:bg-muted"
        >
          <X className="size-4" />
        </button>
      </div>
      <div className="space-y-4 overflow-y-auto p-3">
        <div className="flex flex-wrap gap-2">
          {detailLinks(node, projectId).map((l) => (
            <Link
              key={l.label}
              to={l.to as never}
              params={l.params as never}
              className="inline-flex items-center gap-1 rounded-md border border-border px-2 py-1 text-xs font-medium text-primary hover:bg-muted"
            >
              <ExternalLink className="size-3" />
              {l.label}
            </Link>
          ))}
        </div>
        {Object.keys(node.metrics).length > 0 && (
          <div>
            <p className="mb-1 text-xs font-semibold uppercase text-muted-foreground">Metrics</p>
            <dl className="grid grid-cols-2 gap-x-3 gap-y-1 text-sm">
              {Object.entries(node.metrics).map(([k, v]) => (
                <div key={k} className="contents">
                  <dt className="truncate text-muted-foreground">{k}</dt>
                  <dd className="font-mono">{fmt(Number(v))}</dd>
                </div>
              ))}
            </dl>
          </div>
        )}
        <Rel title="Inputs" items={inputs} />
        <Rel title="Outputs" items={outputs} />
        <div>
          <p className="mb-1 text-xs font-semibold uppercase text-muted-foreground">Details</p>
          <dl className="space-y-1.5 text-sm">
            {Object.entries(node.details).map(([k, v]) => {
              const text = value(v);
              const isHash = /hash|commit/i.test(k) && text.length > 16;
              return (
                <div key={k}>
                  <dt className="text-xs text-muted-foreground">{k}</dt>
                  <dd className="break-all font-mono text-xs" title={text}>
                    {isHash ? `${text.slice(0, 16)}…` : text}
                  </dd>
                </div>
              );
            })}
          </dl>
        </div>
      </div>
    </aside>
  );
}

export function LineageGraph({
  data,
  projectId,
  height = 560,
  initialSelected,
  showHistory = true,
  toolbar,
}: {
  data: Lineage;
  projectId: string;
  height?: number;
  initialSelected?: string;
  showHistory?: boolean;
  toolbar?: ReactNode;
}) {
  const edges = useMemo(
    () => data.edges.filter((e) => showHistory || e.kind === "flow"),
    [data.edges, showHistory],
  );
  const layout = useMemo(() => layoutLineage(data.nodes, data.edges), [data.nodes, data.edges]);
  const byId = useMemo(() => new Map(layout.nodes.map((n) => [n.id, n])), [layout.nodes]);
  const [selected, setSelected] = useState<string | undefined>(initialSelected);
  const [view, setView] = useState({ x: 0, y: 0, k: 1 });
  const viewport = useRef<HTMLDivElement>(null);
  const drag = useRef<{ x: number; y: number; vx: number; vy: number } | null>(null);

  useEffect(() => {
    setSelected(initialSelected);
  }, [initialSelected, data]);
  const highlighted = useMemo(
    () => (selected && byId.has(selected) ? connectedTo(selected, edges) : null),
    [selected, edges, byId],
  );

  const fit = useCallback(() => {
    const el = viewport.current;
    if (!el) return;
    const w = el.clientWidth,
      h = el.clientHeight;
    const k = Math.min(1.1, Math.max(0.25, Math.min(w / layout.width, h / layout.height)));
    setView({ k, x: (w - layout.width * k) / 2, y: Math.max(0, (h - layout.height * k) / 2) });
  }, [layout.width, layout.height]);
  useLayoutEffect(() => {
    fit();
    const el = viewport.current;
    if (!el || typeof ResizeObserver === "undefined") return;
    let width = el.clientWidth;
    const observer = new ResizeObserver(() => {
      if (Math.abs(el.clientWidth - width) > 8) {
        width = el.clientWidth;
        fit();
      }
    });
    observer.observe(el);
    return () => observer.disconnect();
  }, [fit]);

  const zoomAt = useCallback((factor: number, cx?: number, cy?: number) => {
    const el = viewport.current;
    if (!el) return;
    const px = cx ?? el.clientWidth / 2,
      py = cy ?? el.clientHeight / 2;
    setView((v) => {
      const k = Math.min(2.5, Math.max(0.2, v.k * factor));
      return { k, x: px - ((px - v.x) * k) / v.k, y: py - ((py - v.y) * k) / v.k };
    });
  }, []);

  useEffect(() => {
    const el = viewport.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const rect = el.getBoundingClientRect();
      zoomAt(e.deltaY < 0 ? 1.1 : 1 / 1.1, e.clientX - rect.left, e.clientY - rect.top);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [zoomAt]);

  const selectedNode = selected ? byId.get(selected) : undefined;

  return (
    <div className="flex flex-col gap-3 lg:flex-row" style={{ height: undefined }}>
      <div className="min-w-0 flex-1 overflow-hidden rounded-lg border border-border bg-card shadow-card">
        <div className="flex flex-wrap items-center gap-2 border-b border-border px-3 py-2">
          <Legend />
          <div className="ml-auto flex items-center gap-1">
            {toolbar}
            <button
              type="button"
              aria-label="Zoom out"
              onClick={() => zoomAt(1 / 1.2)}
              className="rounded p-1.5 text-muted-foreground hover:bg-muted"
            >
              <ZoomOut className="size-4" />
            </button>
            <span className="w-10 text-center text-xs text-muted-foreground">
              {Math.round(view.k * 100)}%
            </span>
            <button
              type="button"
              aria-label="Zoom in"
              onClick={() => zoomAt(1.2)}
              className="rounded p-1.5 text-muted-foreground hover:bg-muted"
            >
              <ZoomIn className="size-4" />
            </button>
            <button
              type="button"
              aria-label="Fit graph to screen"
              onClick={fit}
              className="inline-flex items-center gap-1 rounded px-2 py-1 text-xs text-muted-foreground hover:bg-muted"
            >
              <Maximize className="size-3.5" />
              Fit
            </button>
          </div>
        </div>
        <div
          ref={viewport}
          className="relative cursor-grab touch-none overflow-hidden bg-graph active:cursor-grabbing"
          style={{ height }}
          onPointerDown={(e) => {
            if ((e.target as HTMLElement).closest("[data-node]")) return;
            drag.current = { x: e.clientX, y: e.clientY, vx: view.x, vy: view.y };
            (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
          }}
          onPointerMove={(e) => {
            const d = drag.current;
            if (d) setView((v) => ({ ...v, x: d.vx + e.clientX - d.x, y: d.vy + e.clientY - d.y }));
          }}
          onPointerUp={(e) => {
            const d = drag.current;
            drag.current = null;
            if (d && Math.abs(e.clientX - d.x) + Math.abs(e.clientY - d.y) < 4)
              setSelected(undefined);
          }}
        >
          <div
            className="absolute left-0 top-0 origin-top-left"
            style={{
              width: layout.width,
              height: layout.height,
              transform: `translate(${view.x}px, ${view.y}px) scale(${view.k})`,
            }}
          >
            {COLUMN_TITLES.map((title, i) => (
              <p
                key={title}
                className="absolute top-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground"
                style={{ left: i * (NODE_W + COL_GAP) + 60 }}
              >
                {title}
              </p>
            ))}
            <svg
              className="pointer-events-none absolute inset-0"
              width={layout.width}
              height={layout.height}
            >
              <defs>
                {(["flow", "hl"] as const).map((id) => (
                  <marker
                    key={id}
                    id={`arrow-${id}`}
                    viewBox="0 0 10 10"
                    refX="9"
                    refY="5"
                    markerWidth="7"
                    markerHeight="7"
                    orient="auto-start-reverse"
                  >
                    <path
                      d="M 0 0 L 10 5 L 0 10 z"
                      fill={id === "hl" ? "var(--color-primary)" : "#94a3b8"}
                    />
                  </marker>
                ))}
              </defs>
              {edges.map((e) => {
                const a = byId.get(e.source),
                  b = byId.get(e.target);
                if (!a || !b) return null;
                const history = e.kind === "history";
                const on = highlighted
                  ? highlighted.has(e.source) && highlighted.has(e.target) && !history
                  : false;
                const dim = highlighted && !on;
                return (
                  <g key={e.id} opacity={dim ? 0.15 : 1}>
                    <path
                      d={edgePath(a, b, history)}
                      fill="none"
                      stroke={
                        on ? "var(--color-primary)" : history ? "#94a3b8" : TYPE_META[a.type].stroke
                      }
                      strokeOpacity={on ? 1 : 0.7}
                      strokeWidth={on ? 2.5 : 1.6}
                      strokeDasharray={history ? "5 4" : undefined}
                      markerEnd={`url(#arrow-${on ? "hl" : "flow"})`}
                    />
                  </g>
                );
              })}
            </svg>
            {layout.nodes.map((n) => (
              <NodeCard
                key={n.id}
                node={n}
                selected={n.id === selected}
                dimmed={Boolean(highlighted && !highlighted.has(n.id))}
                onClick={() => setSelected(n.id === selected ? undefined : n.id)}
              />
            ))}
          </div>
          <p className="pointer-events-none absolute bottom-2 left-3 text-[11px] text-muted-foreground">
            Drag to pan · scroll to zoom · click a node for details
          </p>
        </div>
      </div>
      {selectedNode && (
        <div className="lg:w-80 lg:shrink-0" style={{ maxHeight: height + 45 }}>
          <DetailsPanel
            node={selectedNode}
            edges={data.edges}
            nodes={byId}
            projectId={projectId}
            onClose={() => setSelected(undefined)}
            onSelect={setSelected}
          />
        </div>
      )}
    </div>
  );
}
