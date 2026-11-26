import { ArrowRight, FileLock2, Fingerprint, KeyRound, Layers, ScanLine, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";

function Feature({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <div className="card p-6">
      <span className="flex size-10 items-center justify-center rounded-xl bg-brand-50 text-brand-700">{icon}</span>
      <h3 className="mt-4 font-semibold text-slate-900">{title}</h3>
      <p className="mt-2 text-sm leading-relaxed text-slate-600">{children}</p>
    </div>
  );
}

function PipelineBox({ title, lines, tone }: { title: string; lines: string[]; tone: "input" | "core" }) {
  return (
    <div
      className={`rounded-xl border p-4 text-sm ${
        tone === "core" ? "border-brand-200 bg-brand-50 text-brand-900" : "border-slate-200 bg-white text-slate-700"
      }`}
    >
      <p className="font-semibold">{title}</p>
      <ul className="mt-2 space-y-1 text-xs leading-relaxed">
        {lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </div>
  );
}

export function HomePage() {
  return (
    <div className="space-y-16">
      <section className="grid items-center gap-10 lg:grid-cols-[1.15fr_1fr]">
        <div>
          <p className="eyebrow">Prototipe akademik · Kriptografi</p>
          <h1 className="mt-3 text-4xl font-bold leading-tight tracking-tight text-slate-900 sm:text-5xl">
            Ekspertise radiologi terenkripsi, tersimpan di dalam foto toraksnya sendiri.
          </h1>
          <p className="mt-5 max-w-xl text-lg leading-relaxed text-slate-600">
            MedCrypt mengenkripsi ekspertise dengan AES-256-GCM, lalu menyisipkannya <strong>hanya di udara luar tubuh</strong>.
            Paru, mediastinum, pleura, dan tulang toraks tetap identik bit-per-bit, dan setiap perubahan pada citra membuat
            dekripsi ditolak.
          </p>
          <div className="mt-8 flex flex-wrap gap-3">
            <a href="#/encode" className="btn btn-primary px-5 py-3">
              Mulai encode <ArrowRight className="size-4" aria-hidden />
            </a>
            <a href="#/metode" className="btn btn-secondary px-5 py-3">
              Pelajari metodenya
            </a>
          </div>
        </div>
        <div className="card p-6">
          <p className="text-sm font-semibold text-slate-900">Alur encrypt-then-embed</p>
          <div className="mt-4 grid gap-3 sm:grid-cols-3">
            <PipelineBox tone="input" title="Foto toraks" lines={["PNG / DICOM 16-bit", "Mask dari bit atas", "Tinjau overlay"]} />
            <PipelineBox tone="input" title="Ekspertise" lines={["Form radiologi", "JSON → zlib", "AES-256-GCM"]} />
            <PipelineBox tone="input" title="Password" lines={["≥ 12 karakter", "Argon2id 64 MiB", "HKDF → 2 kunci"]} />
          </div>
          <div className="my-3 flex justify-center text-slate-400" aria-hidden>
            ↓
          </div>
          <PipelineBox
            tone="core"
            title="Penyisipan LSB-1 hanya di RONI"
            lines={[
              "Header publik 38 byte di 304 piksel RONI pertama",
              "Body terenkripsi di posisi Fisher–Yates berbasis kunci",
              "AAD = sidik jari SHA-256 seluruh citra",
            ]}
          />
        </div>
      </section>

      <section>
        <h2 className="text-xl font-bold text-slate-900">Mengapa berbeda</h2>
        <div className="mt-6 grid gap-5 md:grid-cols-3">
          <Feature icon={<ScanLine className="size-5" />} title="RONI berbasis anatomi">
            Skema "area gelap" menyisipkan data ke paru yang radiolusen, tempat nodul dicari. MedCrypt memakai siluet tubuh
            sebagai ROI, sehingga hanya udara di luar tubuh yang membawa payload.
          </Feature>
          <Feature icon={<Fingerprint className="size-5" />} title="Terikat ke citranya">
            Sidik jari citra menjadi associated data AES-GCM. Satu piksel ROI berubah, header diubah, atau payload dipindah ke
            citra lain, dekripsi ditolak dengan satu pesan yang sama.
          </Feature>
          <Feature icon={<KeyRound className="size-5" />} title="Kriptografi standar">
            AES-256-GCM dari pustaka <code className="font-mono text-xs">cryptography</code>, Argon2id (salt acak 16 B), dan HKDF-SHA256
            yang memisahkan kunci enkripsi dari kunci permutasi. Tidak ada kripto buatan sendiri.
          </Feature>
          <Feature icon={<FileLock2 className="size-5" />} title="DICOM ter-de-identifikasi">
            Tag identitas pasien dipindahkan ke payload terenkripsi dan dikosongkan dari header. Berkas DICOM tetap terbaca
            viewer, dengan SOP Instance UID baru.
          </Feature>
          <Feature icon={<Layers className="size-5" />} title="Evaluasi yang dapat diulang">
            Empat konfigurasi pembanding, steganalisis chi-square dan RS, uji manipulasi dan fragilitas, semua diukur dari citra
            yang benar-benar di-encode.
          </Feature>
          <Feature icon={<ShieldCheck className="size-5" />} title="Tanpa penyimpanan">
            Citra, password, dan ekspertise hanya ada di memori selama permintaan berlangsung. Tombol "Hapus sesi" membersihkan
            semua yang ada di halaman ini.
          </Feature>
        </div>
      </section>

      <section className="card grid gap-6 p-6 md:grid-cols-2">
        <div>
          <h2 className="text-lg font-bold text-slate-900">Yang tidak diklaim</h2>
          <p className="mt-2 text-sm text-slate-600">Keterbatasan ini disengaja dan dilaporkan apa adanya.</p>
        </div>
        <ul className="space-y-2 text-sm text-slate-700">
          <li>• LSB bersifat fragile: JPEG, resize, crop, atau derau merusak payload — selalu terdeteksi, tidak pernah menghasilkan data salah.</li>
          <li>• Mask anatomi adalah kandidat komputasi yang wajib ditinjau, bukan penilaian klinis.</li>
          <li>• Analisis RS dapat mengestimasi laju penyisipan; posisi acak hanya menghilangkan jejak penyisipan sekuensial.</li>
          <li>• Bukan perangkat medis, tidak terintegrasi dengan PACS maupun SATUSEHAT.</li>
        </ul>
      </section>
    </div>
  );
}
