import { Link } from "@tanstack/react-router";
import { GitBranch, Plus } from "lucide-react";
import { useState } from "react";
import { PageHeader, StatusBadge } from "@/components/page-kit";
import { Button, Card, EmptyState, Loading } from "@/components/ui";
import { useProjects } from "@/hooks/use-datatrace";
import { CreateProjectDialog } from "@/components/create-project-dialog";

export function ProjectsPage() {
  const { data, isLoading, error } = useProjects();
  const [open, setOpen] = useState(false);
  if (isLoading) return <Loading />;
  if (error) return <EmptyState icon={<GitBranch />} title="Projects unavailable" body={error.message} />;
  return <><PageHeader title="Projects" description="Track datasets, runs and models by ML project." action={<Button onClick={() => setOpen(true)}><Plus className="size-4" />Create project</Button>} /><div className="grid gap-4 lg:grid-cols-2 xl:grid-cols-3">{data?.map(p => <Link key={p.id} to="/projects/$projectId" params={{ projectId: String(p.id) }} onClick={() => localStorage.setItem("datatrace-project-id", String(p.id))}><Card className="h-full p-5 transition hover:border-primary/40 hover:shadow-md"><div className="flex items-start justify-between"><div className="grid size-10 place-items-center rounded-md bg-primary/10 text-primary"><GitBranch className="size-5" /></div><StatusBadge status={p.status} /></div><h2 className="mt-4 font-semibold">{p.name}</h2><p className="mt-1 min-h-10 text-sm text-muted-foreground">{p.description}</p><p className="mt-4 font-mono text-xs text-muted-foreground">{p.repository}</p><div className="mt-5 grid grid-cols-3 border-t border-border pt-4 text-center"><div><p className="font-semibold">{p.datasets}</p><p className="text-xs text-muted-foreground">Datasets</p></div><div><p className="font-semibold">{p.runs}</p><p className="text-xs text-muted-foreground">Runs</p></div><div><p className="font-semibold">{p.models}</p><p className="text-xs text-muted-foreground">Models</p></div></div></Card></Link>)}</div><CreateProjectDialog open={open} onClose={() => setOpen(false)} /></>;
}