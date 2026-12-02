import { Link, useLocation, useNavigate } from "@tanstack/react-router";
import { Bell, Boxes, Braces, ChevronDown, CircleUserRound, Database, FlaskConical, GitBranch, LayoutDashboard, Menu, Search, Settings, SquareStack, X } from "lucide-react";
import { useState, type ReactNode } from "react";
import { Button } from "@/components/ui";
import { currentProjectId, useMe, useProjects } from "@/hooks/use-datatrace";
import { useQueryClient } from "@tanstack/react-query";

const nav = [
  ["Dashboard", "/dashboard", LayoutDashboard], ["Projects", "/projects", Boxes], ["Datasets", "/datasets", Database],
  ["Experiments", "/experiments", FlaskConical], ["Lineage", "/lineage", GitBranch], ["Models", "/models", SquareStack],
  ["Integrate SDK", "/integrate", Braces], ["Settings", "/settings", Settings],
] as const;

export function AppShell({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false); const location = useLocation(); const navigate = useNavigate();
  const projects = useProjects();
  const queryClient = useQueryClient();
  const me = useMe();
  // Workspace-wide pages (dashboard, project list) are not scoped to one project.
  const workspaceScope = location.pathname === "/dashboard" || location.pathname === "/projects" || location.pathname === "/projects/" || location.pathname === "/settings";
  const projectName = workspaceScope ? "All projects" : projects.data?.find((p) => p.id === currentProjectId())?.name ?? "Select a project";
  const initials = (me.data?.name ?? "?").split(/\s+/).map((part) => part[0]).join("").slice(0, 2).toUpperCase();
  const title = nav.find(([, href]) => location.pathname.startsWith(href))?.[0] ?? "Project";
  function signOut() { for (const key of ["datatrace-session", "datatrace-token", "datatrace-project-id"]) localStorage.removeItem(key); queryClient.clear(); navigate({ to: "/login" }); }
  return <div className="min-h-screen bg-workspace">
    {open && <div className="fixed inset-0 z-30 bg-overlay/50 lg:hidden" onClick={() => setOpen(false)} />}
    <aside className={`fixed inset-y-0 left-0 z-40 flex w-64 flex-col bg-sidebar text-sidebar-foreground transition-transform lg:translate-x-0 ${open ? "translate-x-0" : "-translate-x-full"}`}>
      <div className="flex h-16 items-center justify-between border-b border-sidebar-border px-5"><Link to="/" className="flex items-center gap-2.5"><span className="grid size-8 place-items-center rounded-md bg-primary text-primary-foreground"><GitBranch className="size-4" /></span><span className="text-lg font-semibold">DataTrace</span></Link><Button variant="ghost" className="lg:hidden" onClick={() => setOpen(false)}><X className="size-4" /></Button></div>
      <div className="px-3 py-4"><p className="px-3 pb-2 text-[11px] font-semibold uppercase tracking-wider text-sidebar-muted">Workspace</p><nav className="space-y-1">{nav.map(([label, href, Icon]) => { const active = location.pathname === href || (href !== "/dashboard" && location.pathname.startsWith(href)); return <Link key={href} to={href} onClick={() => setOpen(false)} className={`flex h-10 items-center gap-3 rounded-md px-3 text-sm transition ${active ? "bg-sidebar-accent text-sidebar-accent-foreground" : "text-sidebar-muted hover:bg-sidebar-accent/60 hover:text-sidebar-foreground"}`}><Icon className="size-4" />{label}</Link>; })}</nav></div>
      <div className="mt-auto border-t border-sidebar-border p-4"><div className="mb-3 flex items-center gap-3"><span className="grid size-9 place-items-center rounded-full bg-primary text-xs font-semibold text-primary-foreground">{initials}</span><div className="min-w-0"><p className="truncate text-sm font-medium">{me.data?.name ?? "…"}</p><p className="truncate text-xs text-sidebar-muted">{me.data?.email ?? ""}</p></div></div><Button variant="ghost" className="w-full justify-start text-sidebar-muted hover:bg-sidebar-accent hover:text-sidebar-foreground" onClick={signOut}>Sign out</Button></div>
    </aside>
    <div className="lg:pl-64"><header className="sticky top-0 z-20 flex h-16 items-center gap-4 border-b border-border bg-background/95 px-4 backdrop-blur md:px-6"><Button variant="ghost" className="lg:hidden" onClick={() => setOpen(true)}><Menu className="size-5" /></Button><Link to="/projects" className="hidden items-center gap-2 border-r border-border pr-5 text-sm font-medium md:flex"><span className="text-xs font-normal text-muted-foreground">{workspaceScope ? "Workspace" : "Project"}</span>{projectName} <ChevronDown className="size-4 text-muted-foreground" /></Link><div className="relative max-w-md flex-1"><Search className="absolute left-3 top-2.5 size-4 text-muted-foreground" /><input className="h-9 w-full rounded-md border border-input bg-muted/50 pl-9 pr-3 text-sm outline-none focus:ring-2 focus:ring-ring" placeholder="Search runs, datasets, models…" /></div><Button variant="ghost" aria-label="Notifications"><Bell className="size-4" /></Button><Button variant="ghost" aria-label="Profile"><CircleUserRound className="size-5" /></Button></header>
      <main className="mx-auto max-w-[1500px] p-4 md:p-6"><div className="mb-5 flex items-center gap-2 text-xs text-muted-foreground"><span>{projectName}</span><span>/</span><span className="text-foreground">{title}</span></div>{children}</main>
    </div>
  </div>;
}