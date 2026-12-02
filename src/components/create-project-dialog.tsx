import { useNavigate } from "@tanstack/react-router";
import { useQueryClient } from "@tanstack/react-query";
import { FolderPlus, Github, Loader2, Upload } from "lucide-react";
import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Button, Dialog } from "@/components/ui";
import { api } from "@/services/api";
import { versionsApi } from "@/services/versions-api";
import { cn } from "@/lib/utils";

export type ProjectSource = "none" | "zip" | "github";

const SOURCES: { key: ProjectSource; label: string; hint: string; icon: typeof Upload }[] = [
  { key: "zip", label: "Upload ZIP", hint: "Your ML project as a .zip", icon: Upload },
  { key: "github", label: "GitHub repository", hint: "Public https://github.com/…", icon: Github },
  {
    key: "none",
    label: "Empty project",
    hint: "Add code later or log runs via the SDK",
    icon: FolderPlus,
  },
];

/** Create a project and, optionally, import its first version (ZIP or GitHub) and run it. */
export function CreateProjectDialog({
  open,
  onClose,
  initialSource = "zip",
}: {
  open: boolean;
  onClose: () => void;
  initialSource?: ProjectSource;
}) {
  const navigate = useNavigate();
  const client = useQueryClient();
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");
  const [source, setSource] = useState<ProjectSource>(initialSource);
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [runNow, setRunNow] = useState(true);
  const [step, setStep] = useState<string | null>(null);

  useEffect(() => {
    if (open) setSource(initialSource);
  }, [open, initialSource]);

  const ready = name.trim() && (source === "none" || (source === "zip" ? file : url.trim()));

  async function submit() {
    if (!ready) return;
    let projectId: string | null = null;
    try {
      setStep("Creating project…");
      const project = await api.createProject({
        name: name.trim(),
        description: description.trim(),
      });
      projectId = String(project.id);
      localStorage.setItem("datatrace-project-id", projectId);
      let executionId: number | null = null;
      if (source !== "none") {
        setStep(source === "zip" ? "Uploading project…" : "Cloning repository…");
        const result =
          source === "zip"
            ? await versionsApi.uploadZip(projectId, file!, "Initial import", runNow)
            : await versionsApi.fromGitHub(
                projectId,
                { url: url.trim(), message: "Initial import" },
                runNow,
              );
        executionId = result.execution?.id ?? null;
        if (result.version.config_error)
          toast.warning(
            `Imported as Version 1, but it can't run yet: ${result.version.config_error}`,
          );
        else
          toast.success(
            `${name.trim()} created · Version 1 imported${executionId ? " · experiment started" : ""}`,
          );
      } else toast.success(`${name.trim()} created`);
      await client.invalidateQueries();
      reset();
      onClose();
      if (executionId)
        navigate({
          to: "/projects/$projectId/executions/$executionId",
          params: { projectId, executionId: String(executionId) },
        });
      else navigate({ to: "/projects/$projectId", params: { projectId } });
    } catch (error) {
      toast.error(error instanceof Error ? error.message : "Something went wrong");
      if (projectId) {
        await client.invalidateQueries();
        toast.info("The project was created; you can import code from its page.");
        reset();
        onClose();
        navigate({ to: "/projects/$projectId", params: { projectId } });
      }
    } finally {
      setStep(null);
    }
  }

  function reset() {
    setName("");
    setDescription("");
    setFile(null);
    setUrl("");
  }

  const input = "mt-1.5 h-10 w-full rounded-md border border-input bg-background px-3 text-sm";
  return (
    <Dialog open={open} onClose={() => !step && onClose()} title="Create project">
      <div className="space-y-4">
        <label className="block text-sm font-medium">
          Project name
          <input
            autoFocus
            value={name}
            onChange={(e) => setName(e.target.value)}
            className={input}
            placeholder="e.g. Customer Churn Prediction"
          />
        </label>
        <label className="block text-sm font-medium">
          Description <span className="font-normal text-muted-foreground">(optional)</span>
          <input
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className={input}
            placeholder="What does this model predict?"
          />
        </label>
        <div>
          <p className="text-sm font-medium">Start from</p>
          <div className="mt-1.5 grid gap-2 sm:grid-cols-3">
            {SOURCES.map(({ key, label, hint, icon: Icon }) => (
              <button
                key={key}
                type="button"
                onClick={() => setSource(key)}
                className={cn(
                  "rounded-md border p-2.5 text-left transition",
                  source === key
                    ? "border-primary bg-primary/5 ring-1 ring-primary"
                    : "border-border hover:border-primary/40",
                )}
              >
                <Icon className="size-4 text-primary" />
                <p className="mt-1 text-sm font-medium">{label}</p>
                <p className="text-xs text-muted-foreground">{hint}</p>
              </button>
            ))}
          </div>
        </div>
        {source === "zip" && (
          <label className="block text-sm font-medium">
            Project ZIP
            <input
              type="file"
              accept=".zip"
              onChange={(e) => setFile(e.target.files?.[0] ?? null)}
              className="mt-1.5 block w-full rounded-md border border-input bg-background p-2 text-sm file:mr-3 file:rounded file:border-0 file:bg-muted file:px-3 file:py-1"
            />
          </label>
        )}
        {source === "github" && (
          <label className="block text-sm font-medium">
            Repository URL
            <input
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              className={input}
              placeholder="https://github.com/owner/repo"
            />
          </label>
        )}
        {source !== "none" && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={runNow} onChange={(e) => setRunNow(e.target.checked)} />
            Run the first experiment right after importing
          </label>
        )}
        {source !== "none" && (
          <p className="text-xs text-muted-foreground">
            Include a <code className="font-mono">train.py</code> (or a{" "}
            <code className="font-mono">datatrace.yaml</code> naming the entrypoint) and write
            results to <code className="font-mono">artifacts/results.json</code>.
          </p>
        )}
        <Button className="w-full" onClick={submit} disabled={!ready || Boolean(step)}>
          {step ? (
            <>
              <Loader2 className="size-4 animate-spin" />
              {step}
            </>
          ) : source === "none" ? (
            "Create project"
          ) : (
            "Create project & import"
          )}
        </Button>
      </div>
    </Dialog>
  );
}
