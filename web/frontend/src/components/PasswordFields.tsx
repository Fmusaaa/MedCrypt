import { Eye, EyeOff } from "lucide-react";
import { useState } from "react";

export const MIN_PASSWORD = 12;

/** A length/variety heuristic for guidance only; it is not an entropy estimate. */
export function passwordStrength(password: string): { score: 0 | 1 | 2 | 3; label: string } {
  if (password.length < MIN_PASSWORD) return { score: 0, label: `Minimal ${MIN_PASSWORD} karakter` };
  const classes = [/[a-z]/, /[A-Z]/, /\d/, /[^A-Za-z0-9]/].filter((pattern) => pattern.test(password)).length;
  if (password.length >= 20 || (password.length >= 16 && classes >= 3)) return { score: 3, label: "Kuat" };
  if (password.length >= 14 || classes >= 3) return { score: 2, label: "Cukup" };
  return { score: 1, label: "Memenuhi batas minimum" };
}

export function PasswordInput({
  id,
  label,
  value,
  onChange,
  autoComplete,
}: {
  id: string;
  label: string;
  value: string;
  onChange: (value: string) => void;
  autoComplete: string;
}) {
  const [visible, setVisible] = useState(false);
  return (
    <div>
      <label htmlFor={id} className="field-label">
        {label}
      </label>
      <div className="relative">
        <input
          id={id}
          type={visible ? "text" : "password"}
          className="field pr-10"
          value={value}
          autoComplete={autoComplete}
          spellCheck={false}
          onChange={(event) => onChange(event.target.value)}
        />
        <button
          type="button"
          onClick={() => setVisible((shown) => !shown)}
          className="absolute inset-y-0 right-0 flex w-10 items-center justify-center text-slate-500 hover:text-slate-700"
          aria-label={visible ? "Sembunyikan password" : "Tampilkan password"}
        >
          {visible ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
        </button>
      </div>
    </div>
  );
}

export function StrengthMeter({ password }: { password: string }) {
  const { score, label } = passwordStrength(password);
  const colours = ["bg-rose-500", "bg-amber-500", "bg-sky-500", "bg-emerald-500"];
  return (
    <div className="mt-2">
      <div className="flex gap-1" aria-hidden>
        {[0, 1, 2].map((index) => (
          <span key={index} className={`h-1.5 flex-1 rounded-full ${password && index < Math.max(score, 1) ? colours[score] : "bg-slate-200"}`} />
        ))}
      </div>
      <p className="mt-1 text-xs text-slate-500">{password ? label : `Minimal ${MIN_PASSWORD} karakter. Password tidak pernah disimpan.`}</p>
    </div>
  );
}
