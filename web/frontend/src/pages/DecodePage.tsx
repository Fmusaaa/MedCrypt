import { CheckCircle2, KeyRound, RotateCcw } from "lucide-react";
import { useState } from "react";
import { ApiError, api, fileToPayload } from "../api";
import { Dropzone } from "../components/Dropzone";
import { FIELD_LABELS, SEX_LABELS } from "../components/ExpertiseForm";
import { PasswordInput } from "../components/PasswordFields";
import { Alert, SectionTitle, Spinner, Stat } from "../components/ui";
import { fmtBytes, fmtSeconds } from "../format";
import type { DecodeResult, Expertise } from "../types";

function show(value: unknown): string {
  return value === null || value === undefined || value === "" ? "—" : String(value);
}

function ReportField({ label, value }: { label: string; value: unknown }) {
  return (
    <div>
      <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{label}</dt>
      <dd className="mt-0.5 text-sm text-slate-900">{show(value)}</dd>
    </div>
  );
}

function Report({ expertise }: { expertise: Expertise }) {
  const exposure = [expertise.kv && `${expertise.kv} kV`, expertise.mas && `${expertise.mas} mAs`].filter(Boolean).join(" · ");
  return (
    <article className="card overflow-hidden">
      <header className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-50 px-6 py-4">
        <div>
          <p className="eyebrow">Ekspertise radiologi</p>
          <h2 className="mt-0.5 text-lg font-bold text-slate-900">
            Foto toraks {expertise.projection} · {expertise.position.toLowerCase()}
          </h2>
        </div>
        <span className="rounded-lg bg-white px-3 py-1 text-xs font-semibold text-slate-700 ring-1 ring-slate-200">{expertise.modality}</span>
      </header>
      <div className="grid gap-x-6 gap-y-4 border-b border-slate-200 px-6 py-5 sm:grid-cols-3">
        <ReportField label={FIELD_LABELS.patient_name} value={expertise.patient_name} />
        <ReportField label={FIELD_LABELS.medical_record_number} value={expertise.medical_record_number} />
        <ReportField label={FIELD_LABELS.accession_number} value={expertise.accession_number} />
        <ReportField label={FIELD_LABELS.birth_date} value={expertise.birth_date} />
        <ReportField label={FIELD_LABELS.sex} value={SEX_LABELS[expertise.sex] ?? expertise.sex} />
        <ReportField label="Faktor eksposi" value={exposure} />
      </div>
      <dl className="space-y-5 px-6 py-5">
        <ReportField label={FIELD_LABELS.clinical_info} value={expertise.clinical_info} />
        <div>
          <dt className="text-xs font-medium uppercase tracking-wide text-slate-500">{FIELD_LABELS.description}</dt>
          <dd className="mt-0.5 whitespace-pre-wrap text-sm leading-relaxed text-slate-900">{show(expertise.description)}</dd>
        </div>
        <div className="rounded-xl bg-brand-50 p-4">
          <dt className="text-xs font-semibold uppercase tracking-wide text-brand-800">{FIELD_LABELS.impression}</dt>
          <dd className="mt-1 whitespace-pre-wrap text-sm font-medium text-slate-900">{show(expertise.impression)}</dd>
          {expertise.icd10 && <p className="mt-2 text-xs text-brand-800">ICD-10: {expertise.icd10}</p>}
        </div>
      </dl>
    </article>
  );
}

export function DecodePage() {
  const [file, setFile] = useState<File | null>(null);
  const [password, setPassword] = useState("");
  const [result, setResult] = useState<DecodeResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function decode() {
    if (!file || !password) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      setResult(await api.decode(await fileToPayload(file), password));
      setPassword("");
    } catch (caught) {
      setError(caught instanceof ApiError ? caught.message : "Terjadi kesalahan yang tidak terduga.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <SectionTitle eyebrow="Decode" title="Ekstraksi dan dekripsi">
        Password salah atau citra yang berubah satu bit pun tidak pernah menghasilkan data sebagian — pesannya sama untuk semua
        penyebab.
      </SectionTitle>

      {!result ? (
        <form
          className="grid gap-6 lg:grid-cols-[1.4fr_1fr]"
          onSubmit={(event) => {
            event.preventDefault();
            void decode();
          }}
        >
          <Dropzone
            accept=".png,.dcm,image/png,application/dicom"
            hint="Citra stego PNG atau DICOM yang belum diubah."
            file={file}
            onFile={(next) => {
              setFile(next);
              setError(null);
            }}
          />
          <div className="card space-y-4 p-6">
            <div className="flex items-center gap-2">
              <KeyRound className="size-5 text-brand-700" aria-hidden />
              <h2 className="font-semibold text-slate-900">Password dekripsi</h2>
            </div>
            <PasswordInput id="decode-password" label="Password" value={password} onChange={setPassword} autoComplete="current-password" />
            <button type="submit" className="btn btn-primary w-full" disabled={!file || !password || busy}>
              {busy ? <Spinner label="Mengautentikasi…" /> : "Ekstrak dan dekripsi"}
            </button>
            {error && (
              <Alert tone="error" title="Dekripsi ditolak">
                {error}
              </Alert>
            )}
          </div>
        </form>
      ) : (
        <div className="space-y-6">
          <Alert tone="success" title="Payload terautentikasi">
            AES-GCM memverifikasi bahwa ekspertise dan seluruh citra tidak berubah sejak di-encode.
          </Alert>
          <div className="grid gap-6 lg:grid-cols-[1.6fr_1fr]">
            <Report expertise={result.expertise} />
            <div className="space-y-4">
              <div className="grid grid-cols-2 gap-3">
                <Stat label="Waktu proses" value={fmtSeconds(result.processing_seconds)} hint="Tanpa KDF" />
                <Stat label="Waktu KDF" value={fmtSeconds(result.kdf_seconds)} />
                <Stat label="Body terenkripsi" value={fmtBytes(result.body_bytes)} />
                <Stat label="Dibuat" value={new Date(result.created_at).toLocaleDateString("id-ID")} hint={result.created_at} />
              </div>
              {Object.keys(result.dicom_identity).length > 0 && (
                <div className="card overflow-hidden">
                  <h3 className="flex items-center gap-2 border-b border-slate-200 px-5 py-3 text-sm font-semibold text-slate-900">
                    <CheckCircle2 className="size-4 text-brand-700" /> Identitas dari header DICOM asal
                  </h3>
                  <dl className="divide-y divide-slate-100 text-sm">
                    {Object.entries(result.dicom_identity).map(([tag, value]) => (
                      <div key={tag} className="flex justify-between gap-4 px-5 py-2">
                        <dt className="font-mono text-xs text-slate-500">{tag}</dt>
                        <dd className="text-right text-slate-900">{value}</dd>
                      </div>
                    ))}
                  </dl>
                </div>
              )}
              <button
                type="button"
                className="btn btn-secondary w-full"
                onClick={() => {
                  setResult(null);
                  setFile(null);
                }}
              >
                <RotateCcw className="size-4" /> Decode citra lain
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
