import { AlertTriangle, CheckCircle2, Info, Loader2, XCircle } from "lucide-react";
import type { ReactNode } from "react";

type Tone = "info" | "success" | "warning" | "error";

const toneStyles: Record<Tone, string> = {
  info: "border-sky-200 bg-sky-50 text-sky-900",
  success: "border-emerald-200 bg-emerald-50 text-emerald-900",
  warning: "border-amber-200 bg-amber-50 text-amber-900",
  error: "border-rose-200 bg-rose-50 text-rose-900",
};

const toneIcons: Record<Tone, ReactNode> = {
  info: <Info className="size-5 shrink-0 text-sky-600" />,
  success: <CheckCircle2 className="size-5 shrink-0 text-emerald-600" />,
  warning: <AlertTriangle className="size-5 shrink-0 text-amber-600" />,
  error: <XCircle className="size-5 shrink-0 text-rose-600" />,
};

export function Alert({ tone = "info", title, children }: { tone?: Tone; title?: string; children?: ReactNode }) {
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`flex gap-3 rounded-xl border p-4 text-sm ${toneStyles[tone]}`}>
      {toneIcons[tone]}
      <div className="space-y-1">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className="leading-relaxed">{children}</div>}
      </div>
    </div>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-2">
      <Loader2 className="size-4 animate-spin" aria-hidden />
      {label}
    </span>
  );
}

export function Stat({
  label,
  value,
  hint,
  emphasis = false,
}: {
  label: string;
  value: ReactNode;
  hint?: ReactNode;
  emphasis?: boolean;
}) {
  return (
    <div className={`rounded-xl border p-4 ${emphasis ? "border-brand-200 bg-brand-50" : "border-slate-200 bg-white"}`}>
      <p className="text-xs font-medium text-slate-500">{label}</p>
      <p className={`mt-1 text-xl font-semibold tabular-nums ${emphasis ? "text-brand-800" : "text-slate-900"}`}>{value}</p>
      {hint && <p className="mt-1 text-xs text-slate-500">{hint}</p>}
    </div>
  );
}

export function SectionTitle({ eyebrow, title, children }: { eyebrow?: string; title: string; children?: ReactNode }) {
  return (
    <div className="mb-6 max-w-3xl">
      {eyebrow && <p className="eyebrow">{eyebrow}</p>}
      <h1 className="mt-1 text-2xl font-bold tracking-tight text-slate-900 sm:text-3xl">{title}</h1>
      {children && <p className="mt-2 text-slate-600">{children}</p>}
    </div>
  );
}

export function Steps({ steps, current }: { steps: string[]; current: number }) {
  return (
    <ol className="mb-8 grid grid-cols-2 gap-2 sm:grid-cols-4">
      {steps.map((step, index) => {
        const state = index < current ? "done" : index === current ? "active" : "todo";
        return (
          <li
            key={step}
            aria-current={state === "active" ? "step" : undefined}
            className={`flex items-center gap-3 rounded-xl border px-3 py-2.5 text-sm ${
              state === "active"
                ? "border-brand-500 bg-brand-50 font-semibold text-brand-800"
                : state === "done"
                  ? "border-slate-200 bg-white text-slate-600"
                  : "border-slate-200 bg-slate-50 text-slate-400"
            }`}
          >
            <span
              className={`flex size-6 shrink-0 items-center justify-center rounded-full text-xs font-bold ${
                state === "todo" ? "bg-slate-200 text-slate-500" : "bg-brand-700 text-white"
              }`}
            >
              {state === "done" ? "✓" : index + 1}
            </span>
            {step}
          </li>
        );
      })}
    </ol>
  );
}

export function Badge({ tone, children }: { tone: "pass" | "fail" | "neutral"; children: ReactNode }) {
  const styles = {
    pass: "bg-emerald-100 text-emerald-800",
    fail: "bg-rose-100 text-rose-800",
    neutral: "bg-slate-100 text-slate-600",
  }[tone];
  return <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-semibold ${styles}`}>{children}</span>;
}

export function Legend() {
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-slate-600">
      <span className="inline-flex items-center gap-1.5">
        <span className="size-3 rounded-sm bg-roi" /> ROI — anatomi, tidak disentuh
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="size-3 rounded-sm bg-roni" /> RONI — udara luar tubuh, tempat penyisipan
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="size-3 rounded-sm bg-marker" /> Marker/anotasi dikecualikan
      </span>
    </div>
  );
}
