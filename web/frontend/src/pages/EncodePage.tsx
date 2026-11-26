import { ArrowLeft, ArrowRight, Download, FlaskConical, Lock, RotateCcw } from "lucide-react";
import { useState } from "react";
import { ApiError, api, base64ToBlob, downloadBlob, fileToPayload, type FilePayload } from "../api";
import { Dropzone } from "../components/Dropzone";
import { EMPTY_EXPERTISE, ExpertiseForm } from "../components/ExpertiseForm";
import { ImageViewer } from "../components/ImageViewer";
import { MIN_PASSWORD, PasswordInput, StrengthMeter } from "../components/PasswordFields";
import { Alert, Legend, SectionTitle, Spinner, Stat, Steps } from "../components/ui";
import { fmtBytes, fmtInt, fmtNum, fmtPsnr, fmtSeconds } from "../format";
import type { EncodeResult, Expertise, InspectResult } from "../types";

const STEPS = ["Pilih citra", "Tinjau mask", "Ekspertise", "Hasil"];

export function EncodePage() {
  const [step, setStep] = useState(0);
  const [file, setFile] = useState<File | null>(null);
  const [payload, setPayload] = useState<FilePayload | null>(null);
  const [inspection, setInspection] = useState<InspectResult | null>(null);
  const [approved, setApproved] = useState(false);
  const [expertise, setExpertise] = useState<Expertise>(EMPTY_EXPERTISE);
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [result, setResult] = useState<EncodeResult | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [seed, setSeed] = useState(0);

  const fail = (caught: unknown) => setError(caught instanceof ApiError ? caught.message : "Terjadi kesalahan yang tidak terduga.");

  async function choose(next: File) {
    setError(null);
    setBusy("Menghitung mask ROI/RONI…");
    try {
      const nextPayload = await fileToPayload(next);
      const inspected = await api.inspect(nextPayload);
      setFile(next);
      setPayload(nextPayload);
      setInspection(inspected);
      setApproved(false);
      setResult(null);
      setExpertise({ ...EMPTY_EXPERTISE, ...Object.fromEntries(Object.entries(inspected.form_defaults).filter(([, v]) => v)) });
      setStep(1);
    } catch (caught) {
      fail(caught);
    } finally {
      setBusy(null);
    }
  }

  async function loadSample(kind: "png" | "dicom") {
    setError(null);
    setBusy("Membuat fantom sintetis…");
    try {
      await choose(await api.sample(kind, seed));
    } catch (caught) {
      fail(caught);
      setBusy(null);
    }
  }

  async function encode() {
    if (!payload) return;
    setError(null);
    setBusy("Menurunkan kunci (Argon2id), mengenkripsi, dan menyisipkan…");
    try {
      const encoded = await api.encode(payload, expertise, password, approved);
      setResult(encoded);
      setPassword("");
      setRepeat("");
      setStep(3);
    } catch (caught) {
      fail(caught);
    } finally {
      setBusy(null);
    }
  }

  function restart() {
    setStep(0);
    setFile(null);
    setPayload(null);
    setInspection(null);
    setApproved(false);
    setExpertise(EMPTY_EXPERTISE);
    setResult(null);
    setError(null);
  }

  const passwordOk = password.length >= MIN_PASSWORD && password === repeat;
  const requiredOk = expertise.patient_name.trim() !== "" && expertise.medical_record_number.trim() !== "";

  return (
    <div>
      <SectionTitle eyebrow="Encode" title="Enkripsi dan sisipkan ekspertise">
        Citra diproses di memori server lokal; tidak ada citra, password, atau ekspertise yang disimpan.
      </SectionTitle>
      <Steps steps={STEPS} current={step} />

      {error && (
        <div className="mb-6">
          <Alert tone="error" title="Tidak dapat melanjutkan">
            {error}
          </Alert>
        </div>
      )}

      {step === 0 && (
        <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
          <div className="space-y-3">
            <Dropzone
              accept=".png,.bmp,.tif,.tiff,.dcm,image/png,image/bmp,image/tiff,application/dicom"
              hint="PNG, BMP, TIFF, atau DICOM (maks. 40 MB). JPEG ditolak karena lossy."
              file={file}
              onFile={choose}
            />
            {busy && (
              <p className="text-sm text-slate-600">
                <Spinner label={busy} />
              </p>
            )}
          </div>
          <div className="card p-6">
            <div className="flex items-center gap-2">
              <FlaskConical className="size-5 text-brand-700" aria-hidden />
              <h2 className="font-semibold text-slate-900">Coba dengan fantom sintetis</h2>
            </div>
            <p className="mt-2 text-sm text-slate-600">
              Gambar geometris dengan tata letak foto toraks PA — tidak memuat data pasien maupun anatomi nyata.
            </p>
            <label htmlFor="seed" className="field-label mt-4">
              Seed fantom
            </label>
            <input
              id="seed"
              type="number"
              min={0}
              max={9999}
              className="field"
              value={seed}
              onChange={(event) => setSeed(Math.max(0, Math.min(9999, Number(event.target.value) || 0)))}
            />
            <div className="mt-4 grid gap-2 sm:grid-cols-2">
              <button type="button" className="btn btn-secondary" disabled={!!busy} onClick={() => loadSample("png")}>
                Fantom PNG 8-bit
              </button>
              <button type="button" className="btn btn-secondary" disabled={!!busy} onClick={() => loadSample("dicom")}>
                Fantom DICOM 12-bit
              </button>
            </div>
          </div>
        </div>
      )}

      {step === 1 && inspection && (
        <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
          <div className="space-y-3">
            <ImageViewer
              images={[
                { key: "overlay", label: "Overlay mask", png: inspection.overlay_png, caption: "Hijau ROI · biru RONI · jingga marker." },
                { key: "original", label: "Citra asli", png: inspection.preview_png, caption: "Tampilan citra asli (8-bit untuk layar)." },
              ]}
            />
            <Legend />
          </div>
          <div className="space-y-4">
            <div className="grid grid-cols-2 gap-3">
              <Stat label="Cakupan ROI" value={`${fmtNum(inspection.mask.roi_coverage_percent, 1)}%`} />
              <Stat label="RONI" value={`${fmtNum(inspection.mask.roni_percent, 1)}%`} />
              <Stat label="Kapasitas body" value={fmtBytes(inspection.capacity_bytes)} emphasis hint="(piksel RONI − 304) / 8" />
              <Stat label="Piksel RONI" value={fmtInt(inspection.mask.roni_pixels)} />
            </div>
            <div className="card p-4 text-xs text-slate-600">
              <p>
                {inspection.image.width} × {inspection.image.height} px · {inspection.image.bits_stored}-bit ·{" "}
                {inspection.image.photometric} · {inspection.image.source_format}
              </p>
              <p className="mt-1">
                Threshold tubuh {inspection.mask.body_threshold}, threshold udara {inspection.mask.background_threshold}, margin{" "}
                {inspection.mask.margin_px} px, marker {fmtInt(inspection.mask.marker_pixels)} px.
              </p>
              {inspection.image.converted_to_grayscale && <p className="mt-1">Citra berwarna dikonversi ke grayscale satu kanal.</p>}
              {inspection.identity_tags_found.length > 0 && (
                <p className="mt-1">
                  DICOM: {inspection.identity_tags_found.length} tag identitas akan dipindahkan ke payload terenkripsi dan dikosongkan dari
                  header.
                </p>
              )}
            </div>
            {inspection.capacity_bytes === 0 ? (
              <Alert tone="error" title="RONI terlalu kecil">
                Siluet tubuh tidak terdeteksi atau kolimasi terlalu sempit, sehingga tidak ada udara luar tubuh untuk penyisipan.
              </Alert>
            ) : (
              <label className="flex items-start gap-3 rounded-xl border border-slate-200 bg-white p-4 text-sm">
                <input
                  type="checkbox"
                  className="mt-0.5 size-4 accent-brand-700"
                  checked={approved}
                  onChange={(event) => setApproved(event.target.checked)}
                />
                <span>
                  Saya sudah memeriksa overlay: seluruh anatomi berada di ROI (hijau) dan RONI (biru) hanya udara luar tubuh.
                  <span className="mt-1 block text-xs text-slate-500">Mask ini kandidat komputasi, bukan penilaian klinis.</span>
                </span>
              </label>
            )}
            <div className="flex justify-between gap-2">
              <button type="button" className="btn btn-ghost" onClick={restart}>
                <ArrowLeft className="size-4" /> Ganti citra
              </button>
              <button type="button" className="btn btn-primary" disabled={!approved} onClick={() => setStep(2)}>
                Setujui mask <ArrowRight className="size-4" />
              </button>
            </div>
          </div>
        </div>
      )}

      {step === 2 && inspection && (
        <form
          className="grid gap-6 lg:grid-cols-[1.6fr_1fr]"
          onSubmit={(event) => {
            event.preventDefault();
            if (passwordOk && requiredOk && !busy) void encode();
          }}
        >
          <div className="card p-6">
            <h2 className="mb-5 text-lg font-semibold text-slate-900">Form ekspertise radiologi</h2>
            <ExpertiseForm value={expertise} onChange={setExpertise} />
          </div>
          <div className="space-y-4">
            <div className="card space-y-4 p-6">
              <h2 className="font-semibold text-slate-900">Password enkripsi</h2>
              <div>
                <PasswordInput id="password" label="Password" value={password} onChange={setPassword} autoComplete="new-password" />
                <StrengthMeter password={password} />
              </div>
              <PasswordInput id="repeat" label="Ulangi password" value={repeat} onChange={setRepeat} autoComplete="new-password" />
              {repeat && password !== repeat && <p className="text-xs text-rose-600">Konfirmasi password tidak sama.</p>}
              <p className="text-xs leading-relaxed text-slate-500">
                Kunci diturunkan dengan Argon2id (64 MiB, t = 3) dan salt acak. Tanpa password ini, ekspertise tidak dapat dipulihkan.
              </p>
            </div>
            <div className="card p-4 text-xs text-slate-600">
              Kapasitas tersedia {fmtBytes(inspection.capacity_bytes)}; ekspertise dikompres zlib dan ditambah tag GCM 16 byte.
            </div>
            <div className="flex justify-between gap-2">
              <button type="button" className="btn btn-ghost" onClick={() => setStep(1)}>
                <ArrowLeft className="size-4" /> Mask
              </button>
              <button type="submit" className="btn btn-primary" disabled={!passwordOk || !requiredOk || !!busy}>
                {busy ? <Spinner label="Memproses…" /> : (
                  <>
                    <Lock className="size-4" /> Enkripsi dan sisipkan
                  </>
                )}
              </button>
            </div>
            {busy && <p className="text-xs text-slate-500">{busy}</p>}
          </div>
        </form>
      )}

      {step === 3 && result && <EncodeResultView result={result} onRestart={restart} />}
    </div>
  );
}

function EncodeResultView({ result, onRestart }: { result: EncodeResult; onRestart: () => void }) {
  const metrics = result.metrics;
  return (
    <div className="space-y-6">
      <Alert tone="success" title="Payload terautentikasi berhasil disisipkan">
        {fmtInt(metrics.pixels_changed)} piksel RONI berubah tepat ±1 level; <strong>{fmtInt(metrics.roi_pixels_changed)} piksel ROI berubah</strong>.
        {result.deidentified && ` Header DICOM telah di-de-identifikasi (${result.identity_tags_moved.length} tag dipindahkan ke payload).`}
      </Alert>

      <div className="flex flex-wrap gap-3">
        <button
          type="button"
          className="btn btn-primary"
          onClick={() => downloadBlob(base64ToBlob(result.file.data_b64, result.file.mime), result.file.name)}
        >
          <Download className="size-4" /> Unduh {result.file.name}
        </button>
        <button type="button" className="btn btn-secondary" onClick={onRestart}>
          <RotateCcw className="size-4" /> Encode citra lain
        </button>
      </div>

      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="MSE ROI" value={fmtNum(metrics.roi_mse, 6)} emphasis hint="0 = ROI identik bit-per-bit" />
        <Stat label="PSNR" value={fmtPsnr(metrics.psnr_db)} hint="Seluruh citra" />
        <Stat label="SSIM" value={fmtNum(metrics.ssim, 6)} />
        <Stat label="Pemakaian kapasitas" value={`${fmtNum(metrics.embedding_rate_percent, 2)}%`} hint={`${fmtBytes(metrics.body_bytes)} dari ${fmtBytes(metrics.body_capacity_bytes)}`} />
      </div>

      <ImageViewer
        images={[
          { key: "original", label: "Asli", png: result.images.original_png, caption: "Citra asli." },
          { key: "stego", label: "Stego", png: result.images.stego_png, caption: "Citra stego — perbedaan ±1 level tidak terlihat mata." },
          { key: "difference", label: "Difference map", png: result.images.difference_png, caption: "Putih = piksel yang berubah. Seluruhnya berada di luar tubuh." },
          { key: "overlay", label: "Overlay mask", png: result.images.overlay_png, caption: "Hijau ROI · biru RONI · jingga marker." },
        ]}
      />

      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card overflow-hidden">
          <h3 className="border-b border-slate-200 px-5 py-3 text-sm font-semibold text-slate-900">Nilai terukur</h3>
          <dl className="divide-y divide-slate-100 text-sm">
            {[
              ["MSE seluruh citra", fmtNum(metrics.mse, 8)],
              ["Piksel berubah di luar RONI", fmtInt(metrics.non_roni_pixels_changed)],
              ["Dokumen terkompresi", fmtBytes(metrics.document_bytes)],
              ["Body terenkripsi (+ tag 16 B)", fmtBytes(metrics.body_bytes)],
              ["Bit per piksel", fmtNum(metrics.bpp, 6)],
              ["Waktu encode (tanpa KDF)", fmtSeconds(metrics.processing_seconds)],
              ["Waktu KDF Argon2id", fmtSeconds(metrics.kdf_seconds)],
              ["Ukuran berkas asal → stego", `${fmtBytes(metrics.cover_file_bytes)} → ${fmtBytes(metrics.stego_file_bytes)}`],
            ].map(([label, value]) => (
              <div key={label} className="flex justify-between gap-4 px-5 py-2.5">
                <dt className="text-slate-600">{label}</dt>
                <dd className="font-medium tabular-nums text-slate-900">{value}</dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="card overflow-hidden">
          <h3 className="border-b border-slate-200 px-5 py-3 text-sm font-semibold text-slate-900">Steganalisis (asli vs stego)</h3>
          <table className="w-full text-sm">
            <thead className="bg-slate-50 text-xs text-slate-500">
              <tr>
                <th className="px-5 py-2 text-left font-medium">Uji</th>
                <th className="px-3 py-2 text-right font-medium">Asli</th>
                <th className="px-5 py-2 text-right font-medium">Stego</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 tabular-nums">
              <tr>
                <td className="px-5 py-2.5 text-slate-600">Chi-square, seluruh citra (p)</td>
                <td className="px-3 py-2.5 text-right">{fmtNum(metrics.chi2_p_cover, 4)}</td>
                <td className="px-5 py-2.5 text-right">{fmtNum(metrics.chi2_p_stego, 4)}</td>
              </tr>
              <tr>
                <td className="px-5 py-2.5 text-slate-600">Chi-square, prefiks raster maks (p)</td>
                <td className="px-3 py-2.5 text-right">{fmtNum(metrics.chi2_prefix_cover, 4)}</td>
                <td className="px-5 py-2.5 text-right">{fmtNum(metrics.chi2_prefix_stego, 4)}</td>
              </tr>
              <tr>
                <td className="px-5 py-2.5 text-slate-600">RS, estimasi laju penyisipan</td>
                <td className="px-3 py-2.5 text-right">{fmtNum(metrics.rs_rate_cover, 4)}</td>
                <td className="px-5 py-2.5 text-right">{fmtNum(metrics.rs_rate_stego, 4)}</td>
              </tr>
            </tbody>
          </table>
          <p className="border-t border-slate-100 px-5 py-3 text-xs text-slate-500">
            Alat ukur klasik (Westfeld–Pfitzmann, Fridrich dkk.), bukan bukti ketakterdeteksian.
          </p>
        </div>
      </div>
    </div>
  );
}
