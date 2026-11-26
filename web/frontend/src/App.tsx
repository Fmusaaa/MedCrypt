import { Lock, ShieldAlert, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { DecodePage } from "./pages/DecodePage";
import { EncodePage } from "./pages/EncodePage";
import { EvaluatePage } from "./pages/EvaluatePage";
import { HomePage } from "./pages/HomePage";
import { MethodPage } from "./pages/MethodPage";

const ROUTES = [
  { path: "", label: "Beranda" },
  { path: "encode", label: "Encode" },
  { path: "decode", label: "Decode" },
  { path: "evaluasi", label: "Evaluasi" },
  { path: "metode", label: "Metode" },
] as const;

type Route = (typeof ROUTES)[number]["path"];

function currentRoute(): Route {
  const path = window.location.hash.replace(/^#\/?/, "");
  return (ROUTES.find((route) => route.path === path)?.path ?? "") as Route;
}

export function navigate(path: Route) {
  window.location.hash = `/${path}`;
}

export default function App() {
  const [route, setRoute] = useState<Route>(currentRoute);
  // Bumping the key remounts every page, dropping all images, results and
  // form values held in React state. Nothing is stored anywhere else.
  const [session, setSession] = useState(0);

  useEffect(() => {
    const onHash = () => {
      setRoute(currentRoute());
      window.scrollTo({ top: 0 });
    };
    window.addEventListener("hashchange", onHash);
    return () => window.removeEventListener("hashchange", onHash);
  }, []);

  return (
    <div className="flex min-h-screen flex-col">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/90 backdrop-blur">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <a href="#/" className="flex items-center gap-2.5">
            <span className="flex size-9 items-center justify-center rounded-xl bg-brand-700 text-white">
              <Lock className="size-5" aria-hidden />
            </span>
            <span>
              <span className="block text-base font-bold leading-tight text-slate-900">MedCrypt</span>
              <span className="block text-[11px] leading-tight text-slate-500">Ekspertise terenkripsi di foto toraks</span>
            </span>
          </a>
          <nav aria-label="Navigasi utama" className="order-3 flex w-full gap-1 overflow-x-auto sm:order-none sm:w-auto">
            {ROUTES.map((item) => (
              <a
                key={item.path}
                href={`#/${item.path}`}
                aria-current={route === item.path ? "page" : undefined}
                className={`whitespace-nowrap rounded-lg px-3 py-2 text-sm font-medium transition ${
                  route === item.path ? "bg-brand-50 text-brand-800" : "text-slate-600 hover:bg-slate-100"
                }`}
              >
                {item.label}
              </a>
            ))}
          </nav>
          <button
            type="button"
            className="btn btn-ghost px-3 py-2 text-xs"
            onClick={() => {
              setSession((value) => value + 1);
              navigate("");
            }}
            title="Menghapus semua citra, hasil, dan isian form dari memori halaman ini"
            aria-label="Hapus sesi"
          >
            <Trash2 className="size-4" aria-hidden /> <span className="hidden sm:inline">Hapus sesi</span>
          </button>
        </div>
      </header>

      <div className="border-b border-amber-200 bg-amber-50">
        <p className="mx-auto flex max-w-6xl items-center gap-2 px-4 py-2 text-xs text-amber-900">
          <ShieldAlert className="size-4 shrink-0" aria-hidden />
          Prototipe akademik, bukan sistem klinis. Gunakan hanya dataset publik ter-de-identifikasi atau data sintetis.
        </p>
      </div>

      <main key={session} className="mx-auto w-full max-w-6xl flex-1 px-4 py-8 sm:py-10">
        {route === "" && <HomePage />}
        {route === "encode" && <EncodePage />}
        {route === "decode" && <DecodePage />}
        {route === "evaluasi" && <EvaluatePage />}
        {route === "metode" && <MethodPage />}
      </main>

      <footer className="border-t border-slate-200 bg-white">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-4 text-xs text-slate-500">
          <span>MedCrypt v2 · AES-256-GCM · Argon2id · HKDF-SHA256 · LSB-1 pada RONI anatomi</span>
          <span>Data hanya diproses di memori server lokal ini dan tidak disimpan.</span>
        </div>
      </footer>
    </div>
  );
}
