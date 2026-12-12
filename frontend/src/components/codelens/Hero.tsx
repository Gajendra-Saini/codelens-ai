import { Code2, ShieldCheck, Sparkles } from "lucide-react";

const FEATURES = [
  { icon: Code2, label: "14-language AST parsing" },
  { icon: Sparkles, label: "Exact file & line citations" },
  { icon: ShieldCheck, label: "Zero-hallucination gate" },
];

export function Hero() {
  return (
    <div className="fade-up text-center">
      <span className="inline-flex items-center gap-2 rounded-full border border-border bg-surface/60 px-3 py-1 font-mono text-[11px] text-muted-foreground">
        <span className="size-1.5 rounded-full bg-primary" /> Retrieval-augmented code search
      </span>
      <h1 className="text-gradient mt-6 text-4xl font-semibold tracking-tight sm:text-5xl md:text-6xl md:leading-[1.08]">
        Ask about your Codebase
      </h1>
      <p className="mx-auto mt-5 max-w-md text-base text-muted-foreground">
        Connect a GitHub repository or upload your code and documents directly to ask questions.
      </p>
      <div className="mt-6 flex flex-wrap items-center justify-center gap-2">
        {FEATURES.map(({ icon: Icon, label }) => (
          <span
            key={label}
            className="inline-flex items-center gap-1.5 rounded-full border border-border/70 bg-surface/40 px-3 py-1 text-xs text-muted-foreground"
          >
            <Icon className="size-3.5 text-primary/80" />
            {label}
          </span>
        ))}
      </div>
    </div>
  );
}
