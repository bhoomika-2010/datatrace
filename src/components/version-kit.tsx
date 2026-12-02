import { ArrowDownRight, ArrowUpRight, ChevronDown, ChevronRight, Minus } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Badge } from "@/components/ui";
import { cn } from "@/lib/utils";

export function formatBytes(bytes?: number | null): string {
  if (bytes == null) return "-";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function formatSeconds(seconds?: number | null): string {
  if (seconds == null) return "-";
  if (seconds < 60) return `${seconds.toFixed(1)}s`;
  return `${Math.floor(seconds / 60)}m ${Math.round(seconds % 60)}s`;
}

export function formatDate(value?: string | null): string {
  if (!value) return "-";
  const date = new Date(value.endsWith("Z") || value.includes("+") ? value : `${value}Z`);
  return date.toLocaleString();
}

export function formatMetric(value?: number | null): string {
  if (value == null || Number.isNaN(value)) return "-";
  if (Number.isInteger(value) && Math.abs(value) >= 1) return value.toLocaleString();
  return Math.abs(value) < 1000 ? value.toFixed(4) : value.toFixed(1);
}

export function formatValue(value: unknown): string {
  if (value === undefined) return "—";
  if (value === null) return "—";
  if (typeof value === "string") return value;
  return JSON.stringify(value);
}

const LOWER_IS_BETTER = /(loss|error|mse|rmse|mae|mape|time|duration|latency)/i;

export function MetricDelta({ name, delta }: { name: string; delta: number | null }) {
  if (delta == null) return <span className="text-muted-foreground">—</span>;
  if (Math.abs(delta) < 1e-12)
    return (
      <span className="inline-flex items-center gap-1 text-muted-foreground">
        <Minus className="size-3.5" />0
      </span>
    );
  const better = LOWER_IS_BETTER.test(name) ? delta < 0 : delta > 0;
  const Icon = delta > 0 ? ArrowUpRight : ArrowDownRight;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 font-mono font-medium",
        better ? "text-success" : "text-destructive",
      )}
    >
      <Icon className="size-3.5" />
      {delta > 0 ? "+" : ""}
      {formatMetric(delta)}
    </span>
  );
}

export function ExecStatus({ status }: { status?: string | null }) {
  if (!status) return <span className="text-xs text-muted-foreground">Not run</span>;
  const tone =
    status === "completed"
      ? "success"
      : status === "failed"
        ? "warning"
        : status === "running"
          ? "info"
          : "neutral";
  return (
    <Badge tone={tone}>
      {status === "running" || status === "queued" ? (
        <span className="mr-1 inline-block size-1.5 animate-pulse rounded-full bg-current align-middle" />
      ) : null}
      {status}
    </Badge>
  );
}

export function ChangeCounts({
  added,
  modified,
  deleted,
}: {
  added: number;
  modified: number;
  deleted: number;
}) {
  return (
    <span className="inline-flex gap-2 font-mono text-xs">
      <span className="text-success">+{added}</span>
      <span className="text-primary">~{modified}</span>
      <span className="text-destructive">−{deleted}</span>
    </span>
  );
}

export function Section({
  title,
  children,
  action,
  className,
}: {
  title: ReactNode;
  children: ReactNode;
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("rounded-lg border border-border bg-card shadow-card", className)}>
      <div className="flex items-center justify-between gap-3 border-b border-border px-4 py-3">
        <h2 className="font-semibold">{title}</h2>
        {action}
      </div>
      <div className="p-4">{children}</div>
    </div>
  );
}

export function DiffView({ diff }: { diff: string }) {
  return (
    <pre className="max-h-[480px] overflow-auto rounded-md border border-border bg-muted/40 p-3 text-xs leading-5">
      {diff.split("\n").map((line, i) => (
        <div
          key={i}
          className={cn(
            "whitespace-pre",
            line.startsWith("+") && !line.startsWith("+++") && "bg-success/10 text-success",
            line.startsWith("-") && !line.startsWith("---") && "bg-destructive/10 text-destructive",
            line.startsWith("@@") && "text-primary",
          )}
        >
          {line || " "}
        </div>
      ))}
    </pre>
  );
}

export function Collapsible({
  title,
  children,
  defaultOpen = false,
}: {
  title: ReactNode;
  children: ReactNode;
  defaultOpen?: boolean;
}) {
  const [open, setOpen] = useState(defaultOpen);
  return (
    <div className="rounded-md border border-border">
      <button
        type="button"
        className="flex w-full items-center gap-2 px-3 py-2 text-left text-sm"
        onClick={() => setOpen(!open)}
      >
        {open ? (
          <ChevronDown className="size-4 shrink-0" />
        ) : (
          <ChevronRight className="size-4 shrink-0" />
        )}
        <span className="min-w-0 flex-1">{title}</span>
      </button>
      {open && <div className="border-t border-border p-3">{children}</div>}
    </div>
  );
}

export function KeyValueTable({
  rows,
  empty = "Nothing recorded.",
}: {
  rows: [string, ReactNode][];
  empty?: string;
}) {
  if (rows.length === 0) return <p className="text-sm text-muted-foreground">{empty}</p>;
  return (
    <dl className="grid grid-cols-[minmax(0,40%)_1fr] gap-x-4 gap-y-2 text-sm">
      {rows.map(([key, value]) => (
        <div key={key} className="contents">
          <dt className="truncate text-muted-foreground" title={key}>
            {key}
          </dt>
          <dd className="min-w-0 break-all font-mono">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

export function SimpleTable({
  headers,
  children,
  empty,
}: {
  headers: string[];
  children: ReactNode;
  empty?: string;
}) {
  const isEmpty = Array.isArray(children) && children.length === 0;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <thead className="border-b border-border text-xs uppercase text-muted-foreground">
          <tr>
            {headers.map((h) => (
              <th key={h} className="whitespace-nowrap px-3 py-2 font-medium">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">{children}</tbody>
      </table>
      {isEmpty && (
        <p className="p-4 text-center text-sm text-muted-foreground">
          {empty ?? "Nothing here yet."}
        </p>
      )}
    </div>
  );
}

export const td = "px-3 py-2.5 align-top";
