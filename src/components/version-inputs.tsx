import { Link } from "@tanstack/react-router";
import { AlertTriangle, Database, Loader2, Upload } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Badge, Button } from "@/components/ui";
import { Section, SimpleTable, formatBytes, formatDate, td } from "@/components/version-kit";
import { useProvideInput, useVersionInputs } from "@/hooks/use-datatrace";
import { missingInputsOf } from "@/services/api";
import type { VersionInput } from "@/services/versions-api";

function StatusBadge({ status }: { status: VersionInput["status"] }) {
  if (status === "in_version") return <Badge tone="success">in this version</Badge>;
  if (status === "provided") return <Badge tone="info">provided</Badge>;
  return <Badge tone="warning">missing</Badge>;
}

function InputRow({
  projectId,
  versionId,
  input,
}: {
  projectId: string;
  versionId: string;
  input: VersionInput;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [pickerKey, setPickerKey] = useState(0); // remounts the file input to clear it after an upload
  const provide = useProvideInput(projectId, versionId);
  const d = input.dataset;

  function upload() {
    if (!file) return;
    provide.mutate(
      { path: input.path, file },
      {
        onSuccess: () => {
          toast.success(`${input.path} saved. It will be placed in the project before every run.`);
          setFile(null);
          setPickerKey((k) => k + 1);
        },
        onError: (e) => toast.error(e.message),
      },
    );
  }

  return (
    <tr>
      <td className={`${td} font-mono text-xs`}>
        {input.path}
        <p className="mt-0.5 font-sans text-[11px] text-muted-foreground">
          {input.source === "declared" ? "declared in datatrace.yaml" : "read by the code"}
        </p>
      </td>
      <td className={td}>
        <StatusBadge status={input.status} />
      </td>
      <td className={`${td} text-xs`}>
        {input.status === "in_version" ? (
          <span className="text-muted-foreground">Shipped inside the project files.</span>
        ) : d && d.version_number != null ? (
          <div>
            <Link
              to="/datasets/$datasetId"
              params={{ datasetId: String(d.id) }}
              className="font-medium text-primary hover:underline"
            >
              dataset v{d.version_number}
            </Link>
            <p className="font-mono text-muted-foreground">
              {d.content_hash?.slice(0, 12)} · {formatBytes(d.file_size)}
              {d.rows != null ? ` · ${d.rows.toLocaleString()} rows` : ""}
            </p>
            <p className="text-muted-foreground">uploaded {formatDate(d.created_at)}</p>
          </div>
        ) : (
          <span className="text-muted-foreground">Not provided yet.</span>
        )}
      </td>
      <td className={td}>
        {input.status !== "in_version" && (
          <div className="flex flex-wrap items-center gap-2">
            <input
              key={pickerKey}
              type="file"
              aria-label={`File for ${input.path}`}
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="block w-56 rounded-md border border-input bg-background p-1 text-xs file:mr-2 file:rounded file:border-0 file:bg-muted file:px-2 file:py-0.5"
            />
            <Button
              className="h-8"
              variant={input.status === "missing" ? "primary" : "secondary"}
              disabled={!file || provide.isPending}
              onClick={upload}
            >
              {provide.isPending ? (
                <Loader2 className="size-3.5 animate-spin" />
              ) : (
                <Upload className="size-3.5" />
              )}
              {input.status === "missing" ? "Upload" : "Replace"}
            </Button>
          </div>
        )}
      </td>
    </tr>
  );
}

/** "Input data" section of a version: the data files its code needs, and an upload for the ones the
 * project files don't contain (e.g. a GitHub repo without its dataset). Hidden when the code reads no data files. */
export function VersionInputsPanel({
  projectId,
  versionId,
  onRunAnyway,
  running,
}: {
  projectId: string;
  versionId: string;
  onRunAnyway: () => void;
  running: boolean;
}) {
  const { data: inputs = [], isLoading, error } = useVersionInputs(projectId, versionId);
  if (isLoading || error || inputs.length === 0) return null;
  const missing = inputs.filter((i) => i.status === "missing");

  return (
    <Section
      className="mt-5"
      title={
        <span className="inline-flex items-center gap-2">
          <Database className="size-4" /> Input data ({inputs.length})
        </span>
      }
    >
      {missing.length > 0 && (
        <div className="mb-4 flex flex-wrap items-start justify-between gap-3 rounded-md border border-warning/30 bg-warning/10 p-3 text-sm">
          <p className="flex items-start gap-2">
            <AlertTriangle className="mt-0.5 size-4 shrink-0 text-warning" />
            <span>
              This version's code reads {missing.map((m) => m.path).join(", ")}, but{" "}
              {missing.length === 1 ? "that file is" : "those files are"} not in the project. Upload{" "}
              {missing.length === 1 ? "it" : "them"} below before running. DataTrace keeps a
              fingerprinted copy and puts it at the same path before every run.
            </span>
          </p>
          <Button variant="ghost" className="h-8 text-xs" disabled={running} onClick={onRunAnyway}>
            Run anyway
          </Button>
        </div>
      )}
      <SimpleTable headers={["File", "Status", "Source", ""]}>
        {inputs.map((input) => (
          <InputRow key={input.path} projectId={projectId} versionId={versionId} input={input} />
        ))}
      </SimpleTable>
    </Section>
  );
}
