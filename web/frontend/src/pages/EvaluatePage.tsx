import { BarChart3, Download, Play } from "lucide-react";
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ApiError, api, downloadBlob, fileToPayload } from "../api";
import { Dropzone } from "../components/Dropzone";
import { Alert, Badge, SectionTitle, Spinner } from "../components/ui";
import { fmtNum } from "../format";
import type { EvaluateResult, SummaryRow } from "../types";

const CONFIGS = ["A", "B", "C", "D"] as const;
const COLOURS: Record<string, string> = { A: "#9aa5b1", B: "#5b8def", C: "#e8963c", D: "#1f9d8a" };
const LABELS: Record<string, string> = {
  A: "A · seluruh citra, sekuensial",
  B: "B · seluruh citra, acak",
  C: "C · threshold gelap, acak",
  D: "D · RONI anatomi (MedCrypt)",
};
const ATTACK_LABELS: Record<string, string> = {
  wrong_password: "Password salah",
  roi_pixel_lsb_flip: "LSB piksel ROI dibalik",
  roi_pixel_value_change: "Nilai piksel ROI diubah",
  body_bit_flip: "Satu bit body dibalik",
  header_bit_flip: "Satu bit header dibalik",
  unused_roni_lsb_flip: "LSB RONI tak terpakai dibalik",
  payload_transplant_other_image: "Payload dipindah ke citra lain",
  payload_transplant_mirrored_image: "Payload dipindah ke citra cermin",
  jpeg_q95: "JPEG Q95",
  jpeg_q75: "JPEG Q75",
  "resize_0.9x": "Resize 0,9×",
  gaussian_noise_sigma1: "Derau Gaussian σ = 1",
  crop_1px: "Crop 1 piksel",
};

function labelOf(payload: string) {
  return payload === "max" ? "maks" : `${payload} B`;
}

function series(summary: SummaryRow[], key: string) {
  const labels = [...new Set(summary.map((row) => row.payload_label))].sort((a, b) =>
    a === "max" ? 1 : b === "max" ? -1 : Number(a) - Number(b),
  );
  return labels.map((label) => {
    const point: Record<string, string | number | null> = { payload: labelOf(label) };
    for (const config of CONFIGS) {
      const row = summary.find((item) => item.config === config && item.payload_label === label);
      const value = row?.[key];
      point[config] = typeof value === "number" ? value : null;
    }
    return point;
  });
}

function Chart({
  title,
  data,
  unit,
  reference,
  log = false,
  domain,
}: {
  title: string;
  data: Record<string, string | number | null>[];
  unit?: string;
  reference?: number;
  log?: boolean;
  domain?: [number, number];
}) {
  const zeroConfigs = CONFIGS.filter((config) => data.length > 0 && data.every((point) => point[config] === 0));
  const missing = data.some((point) => CONFIGS.some((config) => point[config] === null));
  // A log axis cannot show 0; plot 0 as 0.5 and say so in the tooltip.
  const plotted = log
    ? data.map((point) => Object.fromEntries(Object.entries(point).map(([k, v]) => [k, typeof v === "number" ? Math.max(v, 0.5) : v])))
    : data;
  return (
    <div className="card p-5">
      <h3 className="text-sm font-semibold text-slate-900">{title}</h3>
      <div className="mt-4 h-64">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={plotted} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
            <XAxis dataKey="payload" tick={{ fontSize: 12, fill: "#475569" }} />
            <YAxis
              scale={log ? "log" : "auto"}
              domain={log ? [0.5, "auto"] : domain ?? ["auto", "auto"]}
              allowDecimals={!domain || domain[1] <= 1}
              allowDataOverflow={log}
              tick={{ fontSize: 12, fill: "#475569" }}
              width={56}
              tickFormatter={(value: number) => (log ? (value < 1 ? "0" : Intl.NumberFormat("id-ID", { notation: "compact" }).format(value)) : fmtNum(value, value < 2 ? 2 : 0))}
            />
            <Tooltip
              formatter={(value: number, name: string) => [
                log && value <= 0.5 ? "0" : `${fmtNum(value, value < 2 ? 3 : 1)}${unit ? ` ${unit}` : ""}`,
                LABELS[name] ?? name,
              ]}
            />
            <Legend formatter={(value: string) => <span className="text-xs text-slate-600">{value}</span>} />
            {reference !== undefined && <ReferenceLine y={reference} stroke="#334155" strokeDasharray="4 4" />}
            {CONFIGS.map((config) => (
              <Bar key={config} dataKey={config} fill={COLOURS[config]} radius={[3, 3, 0, 0]} />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      {(log && zeroConfigs.length > 0) || missing ? (
        <p className="mt-2 text-xs text-slate-500">
          {log && zeroConfigs.length > 0 && (
            <strong className="text-brand-800">
              Konfigurasi {zeroConfigs.join(", ")} bernilai 0 pada semua ukuran payload (tidak tampak pada skala log).{" "}
            </strong>
          )}
          {missing && "Batang yang tidak ada = kapasitas citra tidak cukup untuk payload tersebut."}
        </p>
      ) : null}
    </div>
  );
}

export function EvaluatePage() {
  const [source, setSource] = useState<"synthetic" | "files">("synthetic");
  const [count, setCount] = useState(6);
  const [size, setSize] = useState(512);
  const [seed, setSeed] = useState(2026);
  const [includeMax, setIncludeMax] = useState(false);
  const [files, setFiles] = useState<File[]>([]);
  const [result, setResult] = useState<EvaluateResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      const payloads = source === "files" ? await Promise.all(files.map((file) => fileToPayload(file))) : [];
      setResult(await api.evaluate({ source, count, size, seed, include_max: includeMax, files: payloads }));
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Terjadi kesalahan yang tidak terduga.");
    } finally {
      setBusy(false);
    }
  }

  const tamperSummary = result
    ? Object.entries(
        result.tamper.reduce<Record<string, { rejected: number; total: number; category: string }>>((acc, row) => {
          const entry = (acc[row.attack] ??= { rejected: 0, total: 0, category: row.category });
          entry.total += 1;
          entry.rejected += row.rejected ? 1 : 0;
          return acc;
        }, {}),
      )
    : [];

  return (
    <div>
      <SectionTitle eyebrow="Evaluasi" title="Protokol evaluasi A–D">
        Membandingkan empat konfigurasi penyisipan. Semua angka diukur dari citra yang benar-benar di-encode pada eksekusi ini.
        Untuk 200 citra NIH ChestX-ray14 gunakan CLI <code className="font-mono text-sm">python -m evaluation.run_protocol</code>.
      </SectionTitle>

      <div className="grid gap-6 lg:grid-cols-[1fr_1.3fr]">
        <form
          className="card space-y-4 p-6"
          onSubmit={(event) => {
            event.preventDefault();
            void run();
          }}
        >
          <div role="radiogroup" aria-label="Sumber dataset" className="grid grid-cols-2 gap-2">
            {(["synthetic", "files"] as const).map((option) => (
              <button
                key={option}
                type="button"
                role="radio"
                aria-checked={source === option}
                onClick={() => setSource(option)}
                className={`rounded-xl border px-3 py-2 text-sm font-medium ${
                  source === option ? "border-brand-500 bg-brand-50 text-brand-800" : "border-slate-200 text-slate-600"
                }`}
              >
                {option === "synthetic" ? "Fantom sintetis" : "Unggah citra"}
              </button>
            ))}
          </div>
          {source === "synthetic" ? (
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor="count" className="field-label">
                  Jumlah fantom
                </label>
                <input id="count" type="number" min={2} max={40} className="field" value={count} onChange={(e) => setCount(Number(e.target.value))} />
              </div>
              <div>
                <label htmlFor="size" className="field-label">
                  Ukuran (px)
                </label>
                <select id="size" className="field" value={size} onChange={(e) => setSize(Number(e.target.value))}>
                  {[256, 512, 1024].map((value) => (
                    <option key={value} value={value}>
                      {value} × {value}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          ) : (
            <Dropzone
              accept=".png,.bmp,.tif,.tiff,.dcm"
              hint="2–20 citra publik ter-de-identifikasi (PNG/BMP/TIFF/DICOM)."
              file={files[0] ?? null}
              onFile={(file) => setFiles([file])}
              multiple
              onFiles={setFiles}
            />
          )}
          {source === "files" && files.length > 0 && <p className="text-xs text-slate-500">{files.length} citra dipilih.</p>}
          <div>
            <label htmlFor="eval-seed" className="field-label">
              Seed eksperimen
            </label>
            <input id="eval-seed" type="number" min={0} className="field" value={seed} onChange={(e) => setSeed(Number(e.target.value))} />
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input type="checkbox" className="size-4 accent-brand-700" checked={includeMax} onChange={(e) => setIncludeMax(e.target.checked)} />
            Sertakan payload kapasitas maksimum (lebih lama)
          </label>
          <button type="submit" className="btn btn-primary w-full" disabled={busy || (source === "files" && files.length < 2)}>
            {busy ? <Spinner label="Menjalankan protokol…" /> : (
              <>
                <Play className="size-4" /> Jalankan protokol
              </>
            )}
          </button>
          {error && <Alert tone="error">{error}</Alert>}
        </form>

        <div className="card p-6">
          <h2 className="font-semibold text-slate-900">Konfigurasi pembanding</h2>
          <ul className="mt-4 space-y-3 text-sm">
            {CONFIGS.map((config) => (
              <li key={config} className="flex items-start gap-3">
                <span className="mt-0.5 size-3.5 shrink-0 rounded" style={{ background: COLOURS[config] }} />
                <span className="text-slate-700">{LABELS[config]}</span>
              </li>
            ))}
          </ul>
          <p className="mt-5 text-xs leading-relaxed text-slate-500">
            Payload 256 B, 1 KB, 4 KB (dan opsional kapasitas maksimum) berupa byte acak — tanpa data pasien. Uji manipulasi
            dijalankan pada konfigurasi D dengan payload 1 KB.
          </p>
        </div>
      </div>

      {result && (
        <div className="mt-10 space-y-8">
          {result.manifest.dataset.includes("synthetic") && (
            <Alert tone="warning" title="Dataset fantom sintetis">
              Hasil ini membuktikan bahwa pipeline berjalan benar, bukan hasil untuk naskah jurnal.
            </Alert>
          )}

          <section>
            <h2 className="mb-4 flex items-center gap-2 text-lg font-bold text-slate-900">
              <BarChart3 className="size-5 text-brand-700" /> Kriteria penerimaan (konfigurasi D)
            </h2>
            <div className="grid gap-3 md:grid-cols-2">
              {result.acceptance.map((check, index) => (
                <div key={`${check.rq}-${index}`} className="card p-4">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-xs font-bold text-slate-500">{check.rq}</span>
                    <Badge tone={check.status === "pass" ? "pass" : check.status === "fail" ? "fail" : "neutral"}>
                      {check.status === "pass" ? "Lolos" : check.status === "fail" ? "Tidak lolos" : "Tidak dievaluasi"}
                    </Badge>
                  </div>
                  <p className="mt-2 text-sm font-medium text-slate-900">{check.criterion}</p>
                  <p className="mt-1 text-xs text-slate-600">{check.measured}</p>
                </div>
              ))}
            </div>
          </section>

          <section className="grid gap-6 lg:grid-cols-2">
            <Chart title="Piksel ROI anatomi berubah (rata-rata, log)" data={series(result.summary, "roi_pixels_changed_mean")} log />
            <Chart title="PSNR rata-rata (garis = 50 dB)" data={series(result.summary, "psnr_db_mean")} unit="dB" reference={50} domain={[40, 80]} />
            <Chart title="AUC chi-square prefiks raster (0,5 = acak)" data={series(result.summary, "auc_chi2_p_prefix_max")} reference={0.5} domain={[0, 1]} />
            <Chart title="AUC analisis RS (0,5 = acak)" data={series(result.summary, "auc_rs_asymmetry")} reference={0.5} domain={[0, 1]} />
          </section>

          {tamperSummary.length > 0 && (
            <section className="card overflow-hidden">
              <h2 className="border-b border-slate-200 px-5 py-3 text-sm font-semibold text-slate-900">Uji manipulasi dan fragilitas (RQ4)</h2>
              <table className="w-full text-sm">
                <thead className="bg-slate-50 text-xs text-slate-500">
                  <tr>
                    <th className="px-5 py-2 text-left font-medium">Serangan</th>
                    <th className="px-3 py-2 text-left font-medium">Kategori</th>
                    <th className="px-5 py-2 text-right font-medium">Ditolak</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {tamperSummary.map(([attack, entry]) => (
                    <tr key={attack}>
                      <td className="px-5 py-2.5 text-slate-700">{ATTACK_LABELS[attack] ?? attack}</td>
                      <td className="px-3 py-2.5 text-slate-500">{entry.category === "manipulation" ? "Manipulasi" : "Fragilitas"}</td>
                      <td className="px-5 py-2.5 text-right">
                        <Badge tone={entry.rejected === entry.total ? "pass" : "fail"}>
                          {entry.rejected}/{entry.total}
                        </Badge>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )}

          <section className="card p-5">
            <h2 className="text-sm font-semibold text-slate-900">Ekspor hasil</h2>
            <p className="mt-1 text-xs text-slate-500">
              Seed {result.manifest.seed} · profil KDF {result.manifest.kdf_profile} · {result.manifest.image_count} citra ·{" "}
              {result.manifest.dataset}
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              {(
                [
                  ["results", "results.csv", "text/csv"],
                  ["summary", "summary.csv", "text/csv"],
                  ["tamper", "tamper.csv", "text/csv"],
                  ["manifest", "manifest.json", "application/json"],
                ] as const
              ).map(([key, name, mime]) => (
                <button
                  key={key}
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => downloadBlob(new Blob([result.csv[key]], { type: mime }), `medcrypt_${name}`)}
                >
                  <Download className="size-4" /> {name}
                </button>
              ))}
            </div>
          </section>
        </div>
      )}
    </div>
  );
}
