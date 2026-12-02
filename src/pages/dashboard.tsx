import { Link, useNavigate } from "@tanstack/react-router";
import {
  AlertTriangle,
  ArrowRight,
  Boxes,
  CheckCircle2,
  CircleDashed,
  Database,
  FlaskConical,
  FolderGit2,
  Github,
  Loader2,
  Plus,
  SquareStack,
  Upload,
  XCircle,
} from "lucide-react";
import { useRef, useState, type ReactNode } from "react";
import { CreateProjectDialog, type ProjectSource } from "@/components/create-project-dialog";
import { Button, Card, EmptyState } from "@/components/ui";
import { useDashboard } from "@/hooks/use-datatrace";
import { cn } from "@/lib/utils";
import type { DashboardData, DashboardLink, HeadlineMetric } from "@/services/versions-api";

// ---------------------------------------------------------------- formatting helpers

const PERCENT_METRICS = new Set([
  "accuracy",
  "acc",
  "f1",
  "f1_score",
  "precision",
  "recall",
  "roc_auc",
  "auc",
  "balanced_accuracy",
]);
const METRIC_LABELS: Record<string, string> = {
  accuracy: "Accuracy",
  acc: "Accuracy",
  f1: "F1",
  f1_score: "F1",
  roc_auc: "ROC AUC",
  auc: "AUC",
  r2: "R²",
  rmse: "RMSE",
  mae: "MAE",
  mse: "MSE",
  loss: "Loss",
  precision: "Precision",
  recall: "Recall",
};

export function metricLabel(key: string): string {
  return (
    METRIC_LABELS[key.toLowerCase()] ??
    key.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase())
  );
}

export function metricText(metric: HeadlineMetric): string {
  const { key, value } = metric;
  if (PERCENT_METRICS.has(key.toLowerCase())) {
    if (value >= 0 && value <= 1) return `${(value * 100).toFixed(1)}%`;
    if (value > 1 && value <= 100) return `${value.toFixed(1)}%`;
  }
  if (Number.isInteger(value)) return value.toLocaleString();
  return Math.abs(value) >= 100 ? value.toFixed(1) : value.toPrecision(3);
}

function toDate(value: string | null | undefined): Date | null {
  if (!value) return null;
  return new Date(/[zZ]|[+-]\d\d:\d\d$/.test(value) ? value : `${value}Z`);
}

export function relativeTime(value: string | null | undefined): string {
  const date = toDate(value);
  if (!date) return "—";
  const seconds = Math.round((Date.now() - date.getTime()) / 1000);
  if (seconds < 45) return "just now";
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} hour${hours === 1 ? "" : "s"} ago`;
  const days = Math.round(hours / 24);
  if (days === 1) return "yesterday";
  if (days < 7) return `${days} days ago`;
  return date.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    year: date.getFullYear() === new Date().getFullYear() ? undefined : "numeric",
  });
}

function fullTime(value: string | null | undefined): string {
  return toDate(value)?.toLocaleString() ?? "";
}

function greeting(name: string): string {
  const hour = new Date().getHours();
  const part = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
  return name ? `${part}, ${name.split(" ")[0]}` : part;
}

// ---------------------------------------------------------------- small pieces

const STATUS_STYLE: Record<
  string,
  { label: string; className: string; icon: typeof CheckCircle2 }
> = {
  succeeded: {
    label: "Succeeded",
    className: "border-success/30 bg-success/10 text-success",
    icon: CheckCircle2,
  },
  failed: {
    label: "Failed",
    className: "border-destructive/30 bg-destructive/10 text-destructive",
    icon: XCircle,
  },
  running: {
    label: "Running",
    className: "border-primary/30 bg-primary/10 text-primary",
    icon: Loader2,
  },
};

function StatusPill({ status }: { status: string }) {
  const style = STATUS_STYLE[status] ?? {
    label: status,
    className: "border-border bg-muted text-muted-foreground",
    icon: CircleDashed,
  };
  const Icon = style.icon;
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium",
        style.className,
      )}
    >
      <Icon className={cn("size-3", status === "running" && "animate-spin")} />
      {style.label}
    </span>
  );
}

function rememberProject(projectId?: number) {
  if (projectId != null) localStorage.setItem("datatrace-project-id", String(projectId));
}

function ActivityLink({
  link,
  projectId,
  children,
  className,
}: {
  link: DashboardLink | null;
  projectId: number;
  children: ReactNode;
  className?: string;
}) {
  const onClick = () => rememberProject(projectId);
  if (!link) return <div className={className}>{children}</div>;
  switch (link.type) {
    case "project":
      return (
        <Link
          to="/projects/$projectId"
          params={{ projectId: String(link.project_id) }}
          onClick={onClick}
          className={className}
        >
          {children}
        </Link>
      );
    case "version":
      return (
        <Link
          to="/projects/$projectId/versions/$versionId"
          params={{ projectId: String(link.project_id), versionId: String(link.version_id) }}
          onClick={onClick}
          className={className}
        >
          {children}
        </Link>
      );
    case "execution":
      return (
        <Link
          to="/projects/$projectId/executions/$executionId"
          params={{ projectId: String(link.project_id), executionId: String(link.execution_id) }}
          onClick={onClick}
          className={className}
        >
          {children}
        </Link>
      );
    case "run":
      return (
        <Link
          to="/experiments/$runId"
          params={{ runId: String(link.run_id) }}
          onClick={onClick}
          className={className}
        >
          {children}
        </Link>
      );
    case "dataset":
      return (
        <Link
          to="/datasets/$datasetId"
          params={{ datasetId: String(link.dataset_id) }}
          onClick={onClick}
          className={className}
        >
          {children}
        </Link>
      );
    case "model":
      return (
        <Link
          to="/models/$modelId"
          params={{ modelId: String(link.model_id) }}
          onClick={onClick}
          className={className}
        >
          {children}
        </Link>
      );
  }
}

function SummaryCard({
  label,
  value,
  detail,
  icon,
  tone,
  onClick,
}: {
  label: string;
  value: number;
  detail: string;
  icon: ReactNode;
  tone?: "danger" | "success";
  onClick?: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="rounded-lg border border-border bg-card p-4 text-left shadow-card transition hover:border-primary/40 hover:shadow-md"
    >
      <div className="flex items-center justify-between text-sm text-muted-foreground">
        {label}
        <span
          className={cn(
            "grid size-8 place-items-center rounded-md",
            tone === "danger" && value > 0
              ? "bg-destructive/10 text-destructive"
              : tone === "success"
                ? "bg-success/10 text-success"
                : "bg-primary/10 text-primary",
          )}
        >
          {icon}
        </span>
      </div>
      <p
        className={cn(
          "mt-2 text-2xl font-semibold",
          tone === "danger" && value > 0 && "text-destructive",
        )}
      >
        {value.toLocaleString()}
      </p>
      <p className="mt-0.5 text-xs text-muted-foreground">{detail}</p>
    </button>
  );
}

// ---------------------------------------------------------------- sections

type Project = DashboardData["projects"][number];

function ProjectCard({ project }: { project: Project }) {
  const status = project.latest_status;
  const result = project.latest_result;
  const projectId = String(project.id);
  return (
    <Card className="flex flex-col p-4 transition hover:border-primary/40 hover:shadow-md">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <Link
            to="/projects/$projectId"
            params={{ projectId }}
            onClick={() => rememberProject(project.id)}
            className="block truncate font-semibold hover:text-primary"
          >
            {project.name}
          </Link>
          <p className="mt-0.5 line-clamp-2 min-h-8 text-xs text-muted-foreground">
            {project.description || "No description"}
          </p>
        </div>
        {status ? (
          <StatusPill status={status.status} />
        ) : (
          <span className="shrink-0 text-xs text-muted-foreground">No experiments yet</span>
        )}
      </div>

      <div className="mt-3 grid grid-cols-2 gap-3 rounded-md bg-muted/40 p-3 text-sm">
        <div>
          <p className="text-xs text-muted-foreground">Latest result</p>
          {result ? (
            <p className="mt-0.5 font-semibold">
              {metricLabel(result.key)} <span className="font-mono">{metricText(result)}</span>
            </p>
          ) : (
            <p className="mt-0.5 text-muted-foreground">—</p>
          )}
          {result?.version_number && (
            <p className="text-xs text-muted-foreground">from Version {result.version_number}</p>
          )}
        </div>
        <div>
          <p className="text-xs text-muted-foreground">Latest version</p>
          {project.latest_version ? (
            <Link
              to="/projects/$projectId/versions/$versionId"
              params={{ projectId, versionId: String(project.latest_version.id) }}
              onClick={() => rememberProject(project.id)}
              className="mt-0.5 block font-semibold hover:text-primary"
            >
              Version {project.latest_version.version_number}
            </Link>
          ) : (
            <p className="mt-0.5 text-muted-foreground">No code uploaded</p>
          )}
          {project.latest_version && (
            <p className="text-xs text-muted-foreground">
              {relativeTime(project.latest_version.created_at)}
            </p>
          )}
        </div>
      </div>

      {status?.status === "failed" && status.error && (
        <p className="mt-2 line-clamp-1 text-xs text-destructive" title={status.error}>
          {status.version_number ? `Version ${status.version_number}: ` : ""}
          {status.error}
        </p>
      )}

      <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-3">
        <span className="text-xs text-muted-foreground" title={fullTime(project.last_activity)}>
          Active {relativeTime(project.last_activity)}
        </span>
        <div className="flex gap-2">
          {status?.status === "failed" && status.execution_id && (
            <Link
              to="/projects/$projectId/executions/$executionId"
              params={{ projectId, executionId: String(status.execution_id) }}
              onClick={() => rememberProject(project.id)}
            >
              <Button variant="secondary" className="h-8 whitespace-nowrap text-xs">
                Inspect failure
              </Button>
            </Link>
          )}
          <Link
            to="/projects/$projectId"
            params={{ projectId }}
            onClick={() => rememberProject(project.id)}
          >
            <Button className="h-8 whitespace-nowrap text-xs">
              {project.latest_version ? "Open project" : "Upload code"}
              <ArrowRight className="size-3.5" />
            </Button>
          </Link>
        </div>
      </div>
    </Card>
  );
}

const ACTIVITY_ICON: Record<string, typeof Boxes> = {
  project_created: Boxes,
  version_created: FolderGit2,
  execution_started: Loader2,
  execution_succeeded: CheckCircle2,
  execution_failed: XCircle,
  run_logged: FlaskConical,
  dataset_version_created: Database,
  model_registered: SquareStack,
};
type ActivityFilter = "all" | "experiments" | "failed";

function ActivityFeed({
  activity,
  filter,
  setFilter,
}: {
  activity: DashboardData["activity"];
  filter: ActivityFilter;
  setFilter: (f: ActivityFilter) => void;
}) {
  const experimentKinds = new Set([
    "execution_started",
    "execution_succeeded",
    "execution_failed",
    "run_logged",
  ]);
  const shown = activity
    .filter((a) =>
      filter === "all"
        ? true
        : filter === "failed"
          ? a.status === "failed"
          : experimentKinds.has(a.kind),
    )
    .slice(0, 15);
  return (
    <Card className="flex flex-col">
      <div className="flex items-center justify-between gap-2 border-b border-border px-4 py-3">
        <h2 className="font-semibold">Recent activity</h2>
        <div className="flex rounded-md border border-border p-0.5 text-xs">
          {(["all", "experiments", "failed"] as const).map((f) => (
            <button
              key={f}
              type="button"
              onClick={() => setFilter(f)}
              className={cn(
                "rounded px-2 py-1 capitalize",
                filter === f
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {f}
            </button>
          ))}
        </div>
      </div>
      {shown.length === 0 ? (
        <p className="p-6 text-center text-sm text-muted-foreground">
          {filter === "failed" ? "No failed experiments. 🎉" : "No activity yet."}
        </p>
      ) : (
        <ol className="divide-y divide-border">
          {shown.map((a) => {
            const Icon = ACTIVITY_ICON[a.kind] ?? CircleDashed;
            const metric = a.link && "metric" in a.link ? a.link.metric : undefined;
            return (
              <li key={a.id}>
                <ActivityLink
                  link={a.link}
                  projectId={a.project_id}
                  className="flex gap-3 px-4 py-3 transition hover:bg-muted/50"
                >
                  <span
                    className={cn(
                      "mt-0.5 grid size-7 shrink-0 place-items-center rounded-full",
                      a.status === "failed"
                        ? "bg-destructive/10 text-destructive"
                        : a.status === "succeeded"
                          ? "bg-success/10 text-success"
                          : a.status === "running"
                            ? "bg-primary/10 text-primary"
                            : "bg-muted text-muted-foreground",
                    )}
                  >
                    <Icon className={cn("size-3.5", a.status === "running" && "animate-spin")} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="text-sm">
                      <span className="font-medium">{a.project_name}</span>{" "}
                      <span className="text-muted-foreground">—</span>{" "}
                      {a.title.replace(" · ", " — ")}
                    </p>
                    {(a.detail || metric) && (
                      <p
                        className={cn(
                          "truncate text-xs",
                          a.status === "failed" ? "text-destructive" : "text-muted-foreground",
                        )}
                        title={a.detail}
                      >
                        {[
                          metric ? `${metricLabel(metric.key)} ${metricText(metric)}` : "",
                          a.detail,
                        ]
                          .filter(Boolean)
                          .join(" · ")}
                      </p>
                    )}
                  </div>
                  <time className="shrink-0 text-xs text-muted-foreground" title={fullTime(a.at)}>
                    {relativeTime(a.at)}
                  </time>
                </ActivityLink>
              </li>
            );
          })}
        </ol>
      )}
    </Card>
  );
}

// ---------------------------------------------------------------- page

export function DashboardPage() {
  const { data, isLoading, error, refetch } = useDashboard();
  const navigate = useNavigate();
  const [dialog, setDialog] = useState<{ open: boolean; source: ProjectSource }>({
    open: false,
    source: "zip",
  });
  const [filter, setFilter] = useState<ActivityFilter>("all");
  const activityRef = useRef<HTMLDivElement>(null);
  const openDialog = (source: ProjectSource) => setDialog({ open: true, source });
  const showActivity = (f: ActivityFilter) => {
    setFilter(f);
    activityRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const header = (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-4">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">
          {data ? greeting(data.user.name) : "Dashboard"}
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Here's what's happening across your ML projects.
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="secondary" onClick={() => openDialog("github")}>
          <Github className="size-4" />
          Import from GitHub
        </Button>
        <Button variant="secondary" onClick={() => openDialog("zip")}>
          <Upload className="size-4" />
          Upload ZIP
        </Button>
        <Button onClick={() => openDialog("none")}>
          <Plus className="size-4" />
          New project
        </Button>
      </div>
    </div>
  );
  const dialogEl = (
    <CreateProjectDialog
      open={dialog.open}
      initialSource={dialog.source}
      onClose={() => setDialog((d) => ({ ...d, open: false }))}
    />
  );

  if (isLoading)
    return (
      <>
        {header}
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[0, 1, 2, 3].map((i) => (
            <div key={i} className="h-24 animate-pulse rounded-lg bg-muted" />
          ))}
        </div>
        <div className="mt-6 grid gap-4 lg:grid-cols-2">
          {[0, 1].map((i) => (
            <div key={i} className="h-52 animate-pulse rounded-lg bg-muted" />
          ))}
        </div>
        {dialogEl}
      </>
    );
  if (error || !data)
    return (
      <>
        {header}
        <EmptyState
          icon={<AlertTriangle className="mx-auto" />}
          title="Couldn't load your dashboard"
          body={error?.message ?? "Unknown error"}
        />
        <div className="mt-3 text-center">
          <Button variant="secondary" onClick={() => refetch()}>
            Try again
          </Button>
        </div>
        {dialogEl}
      </>
    );

  const { summary, projects, activity, attention } = data;

  if (projects.length === 0)
    return (
      <>
        {header}
        <Card className="mx-auto max-w-2xl p-8 text-center">
          <Boxes className="mx-auto size-10 text-primary" />
          <h2 className="mt-4 text-lg font-semibold">Create your first project</h2>
          <p className="mx-auto mt-2 max-w-md text-sm text-muted-foreground">
            A project holds every version of your ML code, the datasets it trained on, its
            experiments and the models they produced. Import your code to run the first experiment.
          </p>
          <div className="mt-6 flex flex-wrap justify-center gap-2">
            <Button onClick={() => openDialog("zip")}>
              <Upload className="size-4" />
              Upload a ZIP
            </Button>
            <Button variant="secondary" onClick={() => openDialog("github")}>
              <Github className="size-4" />
              Import from GitHub
            </Button>
            <Button variant="ghost" onClick={() => openDialog("none")}>
              Start empty
            </Button>
          </div>
        </Card>
        {dialogEl}
      </>
    );

  const noRuns = summary.runs_total === 0;
  return (
    <>
      {header}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <SummaryCard
          label="Projects"
          value={summary.projects}
          detail="View all projects"
          icon={<Boxes className="size-4" />}
          onClick={() => navigate({ to: "/projects" })}
        />
        <SummaryCard
          label="Experiments this week"
          value={summary.runs_this_week}
          detail={
            summary.running ? `${summary.running} running now` : `${summary.runs_total} in total`
          }
          icon={<FlaskConical className="size-4" />}
          onClick={() => showActivity("experiments")}
        />
        <SummaryCard
          label="Successful runs"
          value={summary.succeeded}
          tone="success"
          detail={`${summary.succeeded_this_week} this week`}
          icon={<CheckCircle2 className="size-4" />}
          onClick={() => showActivity("experiments")}
        />
        <SummaryCard
          label="Failed runs"
          value={summary.failed}
          tone="danger"
          detail={`${summary.failed_this_week} this week`}
          icon={<XCircle className="size-4" />}
          onClick={() => showActivity("failed")}
        />
      </div>

      {attention.length > 0 && (
        <Card className="mt-5 border-destructive/30">
          <div className="flex items-center gap-2 border-b border-border px-4 py-3">
            <AlertTriangle className="size-4 text-destructive" />
            <h2 className="font-semibold">Needs attention</h2>
            <span className="text-xs text-muted-foreground">
              Latest experiment failed and hasn't succeeded since
            </span>
          </div>
          <ul className="divide-y divide-border">
            {attention.map((f) => (
              <li
                key={f.execution_id}
                className="flex flex-wrap items-center gap-3 px-4 py-2.5 text-sm"
              >
                <span className="font-medium">{f.project_name}</span>
                <span className="text-muted-foreground">
                  {f.version_number ? `Version ${f.version_number}` : ""} · {relativeTime(f.at)}
                </span>
                <span
                  className="min-w-0 flex-1 truncate font-mono text-xs text-destructive"
                  title={f.error}
                >
                  {f.error}
                </span>
                <Link
                  to="/projects/$projectId/executions/$executionId"
                  params={{ projectId: String(f.project_id), executionId: String(f.execution_id) }}
                  onClick={() => rememberProject(f.project_id)}
                  className="text-sm font-medium text-primary"
                >
                  Inspect logs →
                </Link>
              </li>
            ))}
          </ul>
        </Card>
      )}

      <div className="mt-6 grid gap-6 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <section>
          <div className="mb-3 flex items-center justify-between">
            <h2 className="font-semibold">My projects</h2>
            <Link to="/projects" className="text-sm text-primary">
              View all projects →
            </Link>
          </div>
          {noRuns && (
            <Card className="mb-4 flex flex-wrap items-center justify-between gap-3 border-primary/30 bg-primary/5 p-4">
              <div>
                <p className="font-medium">No experiments yet</p>
                <p className="text-sm text-muted-foreground">
                  Open a project, upload its code and press Run to execute your first experiment.
                </p>
              </div>
              <Link
                to="/projects/$projectId"
                params={{ projectId: String(projects[0]!.id) }}
                onClick={() => rememberProject(projects[0]!.id)}
              >
                <Button>
                  Run an experiment
                  <ArrowRight className="size-4" />
                </Button>
              </Link>
            </Card>
          )}
          <div className="grid gap-4 md:grid-cols-2">
            {projects.slice(0, 6).map((p) => (
              <ProjectCard key={p.id} project={p} />
            ))}
          </div>
          {projects.length > 6 && (
            <p className="mt-3 text-center text-sm">
              <Link to="/projects" className="text-primary">
                +{projects.length - 6} more projects
              </Link>
            </p>
          )}
        </section>
        <section ref={activityRef} className="scroll-mt-20">
          <ActivityFeed activity={activity} filter={filter} setFilter={setFilter} />
        </section>
      </div>
      {dialogEl}
    </>
  );
}
