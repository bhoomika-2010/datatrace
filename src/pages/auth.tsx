import { Link, useNavigate } from "@tanstack/react-router";
import { GitBranch, Loader2 } from "lucide-react";
import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui";
import { api } from "@/services/api";

export function AuthPage({ signup = false }: { signup?: boolean }) {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(false);
  const [name, setName] = useState("Demo User");
  const [email, setEmail] = useState("demo@datatrace.com");
  const [password, setPassword] = useState("datatrace-demo");
  async function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!email.includes("@") || password.length < 8) { toast.error("Enter a valid email and an 8+ character password"); return; }
    setLoading(true);
    try {
      const result = signup ? await api.signup({ name, email, password }) : await api.login({ email, password });
      localStorage.setItem("datatrace-token", result.access_token);
      localStorage.setItem("datatrace-session", "demo");
      navigate({ to: "/dashboard" });
      toast.success(signup ? "Workspace created" : "Welcome back");
    } catch (error) { toast.error(error instanceof Error ? error.message : "Authentication failed"); }
    finally { setLoading(false); }
  }
  return <div className="grid min-h-screen bg-workspace lg:grid-cols-2">
    <div className="hidden bg-sidebar p-12 text-sidebar-foreground lg:flex lg:flex-col"><Link to="/" className="flex items-center gap-2 text-lg font-semibold"><span className="grid size-8 place-items-center rounded bg-primary"><GitBranch className="size-4" /></span>DataTrace</Link><div className="my-auto max-w-lg"><p className="font-mono text-sm text-primary">REPRODUCIBILITY, BUILT IN</p><h1 className="mt-4 text-4xl font-semibold">Know exactly how every model was made.</h1><p className="mt-4 text-sidebar-muted">Datasets, transformations, runs, metrics and model artifacts connected in one reliable lineage.</p></div></div>
    <div className="flex items-center justify-center p-6"><form onSubmit={submit} className="w-full max-w-sm"><Link to="/" className="mb-8 flex items-center gap-2 font-semibold lg:hidden"><GitBranch className="size-5 text-primary" />DataTrace</Link><h1 className="text-2xl font-semibold">{signup ? "Create your workspace" : "Welcome back"}</h1><p className="mt-1 text-sm text-muted-foreground">{signup ? "Start tracking reproducible ML runs." : "Sign in to your DataTrace workspace."}</p>{signup && <label className="mt-6 block text-sm font-medium">Display name<input value={name} onChange={e => setName(e.target.value)} className="mt-1.5 h-10 w-full rounded-md border border-input px-3" placeholder="Your name" /></label>}<label className="mt-5 block text-sm font-medium">Email<input value={email} onChange={e => setEmail(e.target.value)} type="email" className="mt-1.5 h-10 w-full rounded-md border border-input px-3" /></label><label className="mt-5 block text-sm font-medium">Password<input value={password} onChange={e => setPassword(e.target.value)} type="password" className="mt-1.5 h-10 w-full rounded-md border border-input px-3" /></label><Button className="mt-6 h-10 w-full" disabled={loading}>{loading && <Loader2 className="size-4 animate-spin" />}{signup ? "Create workspace" : "Sign in"}</Button><p className="mt-5 text-center text-sm text-muted-foreground">{signup ? "Already have an account?" : "New to DataTrace?"} <Link className="text-primary" to={signup ? "/login" : "/signup"}>{signup ? "Sign in" : "Create an account"}</Link></p></form></div>
  </div>;
}