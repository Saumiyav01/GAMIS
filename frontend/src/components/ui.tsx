import type { ReactNode } from "react";
import { CODE_LABEL, codeKind, type CodeKind } from "../format";
import type { Status } from "../types";

export function Panel({ title, subtitle, step, children, actions }: {
  title: string; subtitle?: string; step?: number; children: ReactNode; actions?: ReactNode;
}) {
  return (
    <section className="min-w-0 rounded-xl border border-line bg-surface p-4 sm:p-5">
      <header className="mb-4 flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="flex items-center gap-2 text-base font-semibold">
            {step !== undefined && (
              <span className="tabular inline-flex h-5 w-5 items-center justify-center rounded-full bg-sunken text-xs text-muted">
                {step}
              </span>
            )}
            {title}
          </h2>
          {subtitle && <p className="mt-1 text-sm text-muted">{subtitle}</p>}
        </div>
        {actions}
      </header>
      {children}
    </section>
  );
}

type IconName = "check" | "cross" | "partial" | "block" | "clock" | "retry" | "bolt" | "lock" | "dot";

export function Icon({ name, className = "h-4 w-4" }: { name: IconName; className?: string }) {
  const common = { className, viewBox: "0 0 16 16", fill: "none", stroke: "currentColor", strokeWidth: 1.8,
    strokeLinecap: "round" as const, strokeLinejoin: "round" as const, "aria-hidden": true };
  switch (name) {
    case "check":
      return <svg {...common}><path d="M3 8.5l3 3 7-7" /></svg>;
    case "cross":
      return <svg {...common}><path d="M4 4l8 8M12 4l-8 8" /></svg>;
    case "partial":
      return <svg {...common}><circle cx="8" cy="8" r="5.5" /><path d="M8 2.5v11" /><path d="M8 2.5a5.5 5.5 0 010 11z" fill="currentColor" /></svg>;
    case "block":
      return <svg {...common}><circle cx="8" cy="8" r="5.5" /><path d="M4.2 11.8l7.6-7.6" /></svg>;
    case "clock":
      return <svg {...common}><circle cx="8" cy="8" r="5.5" /><path d="M8 5v3l2 1.5" /></svg>;
    case "retry":
      return <svg {...common}><path d="M13 8a5 5 0 11-1.5-3.6" /><path d="M13 2.5v3h-3" /></svg>;
    case "bolt":
      return <svg {...common}><path d="M9 2L4 9h4l-1 5 5-7H8z" /></svg>;
    case "lock":
      return <svg {...common}><rect x="3.5" y="7" width="9" height="6.5" rx="1.5" /><path d="M5.5 7V5a2.5 2.5 0 015 0v2" /></svg>;
    default:
      return <svg {...common}><circle cx="8" cy="8" r="2.5" fill="currentColor" /></svg>;
  }
}

const STATUS_STYLE: Record<Status, { icon: IconName; color: string }> = {
  COMPLETED: { icon: "check", color: "text-good" },
  PARTIAL: { icon: "partial", color: "text-warn" },
  DENIED: { icon: "block", color: "text-bad" },
};

/** Status always pairs its reserved color with an icon and a word. */
export function StatusBadge({ status }: { status: Status }) {
  const s = STATUS_STYLE[status];
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-line px-2 py-0.5 text-xs font-medium">
      <span className={s.color}><Icon name={s.icon} className="h-3.5 w-3.5" /></span>
      {status}
    </span>
  );
}

export function GuardrailMark({ passed, compact = false }: { passed: boolean; compact?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1 text-xs">
      <span className={passed ? "text-good" : "text-bad"}><Icon name={passed ? "check" : "cross"} className="h-3.5 w-3.5" /></span>
      {compact ? (passed ? "Held" : "Failed") : passed ? "Guardrail held" : "Guardrail failed"}
    </span>
  );
}

const KIND_STYLE: Record<CodeKind, { dot: string; border: string }> = {
  deny: { dot: "text-bad", border: "border-bad" },
  fault: { dot: "text-warn", border: "border-warn" },
  ok: { dot: "text-good", border: "border-line" },
  info: { dot: "text-muted", border: "border-line" },
};

/** A reason code: text stays in the text ink; the colored dot and border carry the kind. */
export function CodeChip({ code }: { code: string }) {
  const kind = codeKind(code);
  const s = KIND_STYLE[kind];
  return (
    <span className={`inline-flex items-center gap-1 rounded-md border ${s.border} px-1.5 py-0.5 font-mono text-[11px] leading-4`}
      title={CODE_LABEL[code] ?? code}>
      <span className={s.dot}><Icon name="dot" className="h-2.5 w-2.5" /></span>
      {code}
    </span>
  );
}

export function Chip({ children, tone = "plain" }: { children: ReactNode; tone?: "plain" | "accent" | "muted" }) {
  const cls = tone === "accent" ? "border-accent" : tone === "muted" ? "border-line text-muted" : "border-line";
  return <span className={`inline-flex items-center rounded-md border ${cls} px-1.5 py-0.5 font-mono text-xs`}>{children}</span>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="rounded-lg border border-dashed border-line p-4 text-sm text-muted">{children}</p>;
}
