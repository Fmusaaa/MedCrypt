import type { ReactNode } from "react";
import { SectionTitle } from "../components/ui";

const HEADER = [
  { field: "MAGIC “MDC2”", bytes: 4, colour: "bg-slate-700" },
  { field: "Versi", bytes: 1, colour: "bg-slate-500" },
  { field: "Flags", bytes: 1, colour: "bg-slate-400" },
  { field: "Salt", bytes: 16, colour: "bg-brand-600" },
  { field: "Nonce", bytes: 12, colour: "bg-sky-600" },
  { field: "Panjang body", bytes: 4, colour: "bg-amber-500" },
];

const MASK_STEPS = [
  ["Bit atas", "Bit 0 setiap piksel dinolkan, lalu diturunkan ke 8 bit. Karena penyisipan hanya mengubah bit 0, mask dari citra stego identik dengan mask dari citra asli."],
  ["Threshold Otsu", "Otsu dengan aritmetika bilangan bulat eksak memisahkan tubuh (terang) dari udara (gelap), identik di semua platform."],
  ["Siluet tubuh", "Komponen terhubung terbesar dipilih sebagai tubuh."],
  ["Isi lubang", "Paru yang radiolusen berada di dalam tubuh, sehingga ikut menjadi ROI."],
  ["Penutupan rentang", "Setiap baris dan kolom diisi di antara tepi tubuh, agar paru tidak ‘bocor’ ke udara luar bila dinding dada lateral gelap."],
  ["Dilasi margin 2%", "Melindungi pleura dan tepi costa (mesothelioma, metastasis costa)."],
  ["Kecualikan marker", "Komponen terang lain di luar tubuh — marker R/L, label — dikeluarkan dari RONI."],
  ["Threshold udara", "Otsu kedua memisahkan udara paparan langsung dari intensitas mirip paru. RONI = udara luar tubuh saja."],
] as const;

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="card p-6">
      <h2 className="text-lg font-bold text-slate-900">{title}</h2>
      <div className="mt-4 space-y-3 text-sm leading-relaxed text-slate-700">{children}</div>
    </section>
  );
}

function Code({ children }: { children: ReactNode }) {
  return <pre className="overflow-x-auto rounded-xl bg-slate-900 p-4 font-mono text-xs leading-relaxed text-slate-100">{children}</pre>;
}

export function MethodPage() {
  const total = HEADER.reduce((sum, part) => sum + part.bytes, 0);
  return (
    <div>
      <SectionTitle eyebrow="Metode" title="Cara kerja MedCrypt v2">
        Arsitektur encrypt-then-embed: kriptografi standar untuk kerahasiaan dan integritas, steganografi LSB-1 yang hanya
        menulis ke udara luar tubuh.
      </SectionTitle>

      <div className="space-y-6">
        <Block title="1. Mask ROI/RONI anatomi">
          <ol className="grid gap-3 md:grid-cols-2">
            {MASK_STEPS.map(([title, text], index) => (
              <li key={title} className="flex gap-3 rounded-xl border border-slate-200 p-4">
                <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-brand-700 text-xs font-bold text-white">
                  {index + 1}
                </span>
                <span>
                  <span className="block font-semibold text-slate-900">{title}</span>
                  <span className="text-slate-600">{text}</span>
                </span>
              </li>
            ))}
          </ol>
          <p className="text-xs text-slate-500">
            Skema "area gelap" memilih lapangan paru yang radiolusen sebagai RONI — tempat nodul dicari. MedCrypt memperlakukan seluruh
            siluet tubuh sebagai ROI. Mask tetap kandidat komputasi dan wajib ditinjau sebelum penyisipan.
          </p>
        </Block>

        <Block title="2. Turunan kunci dan enkripsi">
          <Code>
            {`master = Argon2id(password, salt16, 64 MiB, t=3, p=1)      → 32 byte
k_enc  = HKDF-SHA256(master, "medcrypt/v2/aead")           → 32 byte
k_perm = HKDF-SHA256(master, "medcrypt/v2/perm")           → 32 byte

body   = AES-256-GCM(k_enc, nonce12, zlib(JSON ekspertise), AAD)   ‖ tag 16 byte`}
          </Code>
          <p>
            Password minimal 12 karakter. Salt dan nonce dibangkitkan acak setiap penyisipan, sehingga citra dan password yang sama
            tetap menghasilkan ciphertext dan posisi bit yang berbeda. Kunci enkripsi tidak pernah dipakai untuk menentukan posisi.
          </p>
        </Block>

        <Block title="3. Header publik 38 byte">
          <div className="flex h-10 w-full overflow-hidden rounded-lg">
            {HEADER.map((part) => (
              <div
                key={part.field}
                className={`${part.colour} flex items-center justify-center text-[10px] font-semibold text-white`}
                style={{ width: `${(part.bytes / total) * 100}%` }}
                title={`${part.field}: ${part.bytes} byte`}
              >
                {part.bytes >= 4 ? `${part.bytes} B` : ""}
              </div>
            ))}
          </div>
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs">
            {HEADER.map((part) => (
              <span key={part.field} className="inline-flex items-center gap-1.5">
                <span className={`size-3 rounded-sm ${part.colour}`} />
                {part.field} ({part.bytes} B)
              </span>
            ))}
          </div>
          <p>
            Header disisipkan di 304 piksel RONI pertama (urutan raster) dan dapat dibaca tanpa kunci, karena salt dibutuhkan untuk
            menurunkan kunci. Header tidak memuat data pasien; integritasnya dijamin oleh AAD.
          </p>
        </Block>

        <Block title="4. Pengikatan citra lewat AAD">
          <Code>
            {`AAD = SHA-256( domain ‖ H, W, bit depth, polaritas ‖ header38 ‖
               seluruh piksel, dengan bit 0 dinolkan HANYA pada posisi penyisipan )`}
          </Code>
          <p>
            Hanya bit 0 pada posisi penyisipan yang boleh berubah, sehingga sidik jari sama sebelum dan sesudah penyisipan. Perubahan
            satu bit di tempat lain — piksel ROI, header, atau payload yang dipindah ke citra lain — mengubah AAD, dan AES-GCM menolak
            dekripsi. Pesan kegagalannya selalu sama, sehingga penyerang tidak tahu bagian mana yang gagal.
          </p>
        </Block>

        <Block title="5. Penyisipan LSB-1">
          <p>
            Body ditulis bit demi bit (MSB lebih dahulu) ke bit 0 piksel RONI sisanya, pada posisi hasil Fisher–Yates parsial yang
            digerakkan CSPRNG HMAC-SHA256 berkunci <code className="font-mono">k_perm</code>. Setiap piksel berubah paling banyak ±1 level.
            Untuk DICOM 16-bit, hanya bit 0 di dalam <em>Bits Stored</em> yang diubah.
          </p>
          <Code>{`kapasitas body = ⌊(jumlah piksel RONI − 304) / 8⌋ byte`}</Code>
          <p>Keluaran hanya PNG lossless atau DICOM tanpa kompresi. JPEG ditolak sebagai masukan maupun keluaran.</p>
        </Block>
      </div>
    </div>
  );
}
