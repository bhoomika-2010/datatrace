import { createFileRoute } from "@tanstack/react-router";
import { LandingPage } from "@/pages/landing";

// No head() here: the home route inherits title/description/og/twitter from
// __root.tsx, and ships no og:image so serve-time hosting can inject the
// project's social preview (explicit og:image or latest screenshot).
export const Route = createFileRoute("/")({
  head: () => ({ meta: [
    { title: "DataTrace — Reproducible ML Lineage" },
    { name: "description", content: "Track dataset versions, training runs, models and lineage." },
    { property: "og:title", content: "DataTrace — Reproducible ML Lineage" },
    { property: "og:description", content: "Track dataset versions, training runs, models and lineage." },
    { property: "og:type", content: "website" },
    { name: "twitter:card", content: "summary_large_image" },
  ]}),
  component: LandingPage,
});
