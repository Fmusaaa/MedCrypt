# PRD MedCrypt v2

Nov 11, 2026 · @musa

## Ringkasan & keputusan

**Keputusan: lanjutkan codebase Codex sebagai v2, jangan mulai dari nol.** Fondasi kriptonya sudah benar (AES-256-GCM, Argon2id, HKDF key separation, keyed Fisher–Yates LSB-1, output PNG lossless, tanpa penyimpanan sesi). Kekurangan yang ditemukan semuanya terlokalisasi di modul citra dan RONI, jadi cukup di-refactor.

MedCrypt adalah prototipe akademik yang mengenkripsi ekspertise radiologi pasien dengan AES-256-GCM, lalu menyisipkannya ke foto toraks hanya di area luar tubuh (RONI). Hasilnya citra yang membawa datanya sendiri, dengan area diagnostik identik bit-per-bit dan deteksi manipulasi bawaan.

PRD ini melayani dua tujuan sekaligus:

- **UAS Kriptografi (UDINUS):** aplikasi yang berjalan, laporan, dan demo.
- **Naskah jurnal:** desain eksperimen, metrik, dan klaim yang bisa diuji. Kontribusi utama: RONI berbasis anatomi toraks dan uji fidelitas diagnostik pada kasus nodul/massa, celah yang disebut belum pernah diuji oleh review D'Layla dkk. (2026).

## Latar belakang & masalah

Data pasien dan citra radiologi sering beredar terpisah atau dengan identitas terbuka di header DICOM. Pemisahan itu berisiko salah pasangan, dan header terbuka berisiko bocor.

- **Regulasi Indonesia.** UU No. 27/2022 (PDP) menggolongkan data kesehatan sebagai data pribadi spesifik. Permenkes No. 24/2022 mewajibkan rekam medis elektronik menjamin keamanan, keutuhan, kerahasiaan, dan ketersediaan data.
- **Praktik radiologi saat ini.** Citra mengalir dari modalitas ke PACS, lalu lewat DICOM Router Kemenkes ke SATUSEHAT. Data pasien melekat pada citra sepanjang alur itu.
- **Celah riset.** Review D'Layla dkk. (2026) atas 64 studi: metode hybrid kripto paling dominan (42,2%), tetapi 0% menguji akurasi diagnostik dan 91,7% klaim tidak didukung bukti.
- **Celah teknis.** Banyak skema memilih RONI sebagai "area gelap". Pada foto toraks, paru justru radiolusen (gelap), sehingga skema seperti itu menyisipkan data ke lapangan paru, tempat nodul dicari.

Masalah yang diselesaikan MedCrypt: bagaimana melekatkan data pasien terenkripsi pada foto toraks tanpa menyentuh satu piksel pun di area yang bisa memuat lesi, dan membuktikannya secara terukur.

## Tujuan, non-tujuan & research questions

Tujuan utama: membuktikan bahwa ekspertise radiologi terenkripsi dapat disisipkan ke foto toraks PA dengan ROI identik 100%, PSNR global > 50 dB, dan deteksi manipulasi 100%.

**Tujuan**

1. Kerahasiaan dan integritas data pasien dengan AES-256-GCM.
2. RONI berbasis siluet tubuh, sehingga paru, mediastinum, pleura, dan tulang toraks tidak tersentuh.
3. Citra terikat ke datanya: modifikasi ROI atau pemindahan payload ke citra lain terdeteksi.
4. Dukungan PNG 8-bit dan DICOM 16-bit, termasuk de-identifikasi header DICOM.
5. Evaluasi terukur yang bisa direproduksi untuk naskah jurnal.

**Non-tujuan**

- Bukan sistem klinis dan tidak diintegrasikan ke PACS atau SATUSEHAT.
- Tidak tahan kompresi lossy, resize, atau crop (LSB bersifat fragile).
- Tidak menangani USG, MRI, atau video fluoroskopi.
- Tidak memakai data pasien nyata; hanya dataset publik ter-de-identifikasi dan data sintetis.

**Research questions (jurnal)**

- **RQ1:** Apakah RONI berbasis siluet tubuh menjaga ROI identik bit-per-bit, dibanding RONI berbasis threshold gelap dan embedding seluruh citra?
- **RQ2:** Berapa imperceptibility (PSNR, SSIM) dan kapasitas RONI pada foto toraks PA nyata?
- **RQ3:** Apakah posisi acak berbasis kunci menurunkan deteksi steganalisis (chi-square, RS) dibanding embedding sekuensial?
- **RQ4:** Apakah pengikatan AAD ke sidik jari citra mendeteksi 100% manipulasi ROI dan pemindahan payload?
- **RQ5:** Apakah keluaran model klasifikasi foto toraks identik antara citra asli dan citra stego pada kasus Nodule/Mass?

## Ruang lingkup klinis (radiologi toraks)

Scope utama adalah foto toraks proyeksi PA (foto standar), karena lesi keganasan toraks bisa muncul di hampir seluruh siluet tubuh. Acuannya materi Pengantar Radiologi dan Imaging Keganasan pada Toraks (dr. Lia Sasdesi Mangiri, SpRad(K)TR, FK UNWAHAS).

| Lokasi | Contoh lesi dari materi | Konsekuensi desain |
| --- | --- | --- |
| Parenkim paru | Metastasis milier < 2 mm, micronodul < 3 mm, nodul ≤ 30 mm, massa > 30 mm, cannonball > 40 mm | Paru yang radiolusen wajib masuk ROI |
| Mediastinum | Thymic mass, germ cell neoplasma, teratoma, aneurisma arkus aorta, limfadenopati | Mediastinum masuk ROI |
| Pleura | Mesothelioma | Tepi tubuh diberi margin dilasi |
| Tulang toraks | Metastasis litik costa, metastasis osteoblastik | Costa, klavikula, skapula, vertebra, humerus proksimal masuk ROI |
| Luar tubuh | Udara, area kolimasi, marker R/L | Satu-satunya RONI; marker radioopak dikecualikan |

**Modalitas**

| Modalitas | Status | Catatan |
| --- | --- | --- |
| Foto polos toraks (CR/DX), PA | Utama | PNG 8-bit dan DICOM |
| Foto toraks AP, lateral, RLD | Didukung | Metadata proyeksi tercatat di payload |
| CT toraks | Pengembangan | LSB = ±1 HU, tidak bermakna di window paru maupun bone window |
| USG, MRI, fluoroskopi | Di luar scope | Disebut di keterbatasan |

**Terminologi di UI dan payload** mengikuti materi: radioopak/radiolusen untuk foto polos, hiperdens/hipodens untuk CT.

Dalam istilah radiologi, perubahan LSB adalah artefak, yaitu perubahan yang bukan disebabkan anatomi. MedCrypt memperlakukannya sebagai artefak terkontrol: maksimal ±1 level intensitas dan hanya di luar tubuh.

## Arsitektur & alur sistem

Arsitekturnya encrypt-then-embed: tiga input diproses terpisah, lalu bertemu di satu langkah embedding yang hanya menulis ke indeks RONI.

&#91;embedded content: alur encode MedCrypt · 3 input, 3 proses, 1 embedding\]

Penerima membalik alur ini. Header publik dibaca tanpa kunci untuk mendapatkan salt dan nonce, kunci diturunkan ulang, dan mask dihitung ulang dari bit atas. AES-GCM lalu menolak dekripsi bila password salah, satu piksel ROI berubah, atau payload dipindah ke citra lain.

## Kebutuhan fungsional

Sembilan fitur; F1–F6 wajib untuk UAS, F7–F9 wajib untuk naskah jurnal.

| ID | Fitur | Kriteria penerimaan | Prioritas |
| --- | --- | --- | --- |
| F1 | Input citra | PNG/BMP/TIFF dikonversi ke grayscale 1 kanal; DICOM dibaca via pydicom sesuai Bits Stored; JPEG ditolak sebagai output | UAS |
| F2 | Form ekspertise | Field: identitas, No. RM, Accession Number, modalitas, proyeksi (PA/AP/lateral/RLD), posisi (erect/supine/decubitus), kV, mAs, klinis, deskripsi, kesan, ICD-10 | UAS |
| F3 | Enkripsi | Ekspertise JSON → kompresi zlib → AES-256-GCM dengan kunci dari Argon2id; password minimal 12 karakter | UAS |
| F4 | Mask ROI/RONI anatomi | ROI = siluet tubuh + paru + margin dilasi; RONI = udara luar tubuh tanpa marker; mask identik sebelum dan sesudah embedding | UAS |
| F5 | Embedding | LSB-1, header publik di posisi raster, body di posisi acak berbasis kunci; error kapasitas yang jelas | UAS |
| F6 | Ekstraksi & dekripsi | Password benar → ekspertise tampil utuh; password salah atau citra diubah → pesan gagal autentikasi | UAS |
| F7 | De-identifikasi DICOM | Tag identitas pasien dipindah ke payload terenkripsi dan dikosongkan di header; output DICOM tetap terbaca viewer | Jurnal |
| F8 | Analisis citra | Tampilan asli, stego, difference map, overlay mask; metrik PSNR, SSIM, MSE ROI, cakupan ROI %, kapasitas | UAS |
| F9 | Evaluasi batch | Jalankan protokol evaluasi pada folder citra; ekspor CSV hasil dan grafik | Jurnal |

## Spesifikasi teknis kripto & stego

Semua turunan kunci berasal dari satu password lewat Argon2id, lalu dipisah dengan HKDF sehingga kunci enkripsi dan kunci permutasi tidak pernah sama.

**Kriptografi**

| Komponen | Pilihan | Parameter |
| --- | --- | --- |
| KDF password | Argon2id (argon2-cffi) | salt acak 16 B; m ≥ 19 MiB, t ≥ 2, p = 1 (batas minimum OWASP) |
| Pemisahan kunci | HKDF-SHA256 | info `medcrypt/v2/aead` → k\_enc 32 B; info `medcrypt/v2/perm` → k\_perm 32 B |
| Enkripsi | AES-256-GCM (cryptography) | nonce acak 12 B, tag 16 B, nonce tidak pernah dipakai ulang |
| AAD | SHA-256 sidik jari citra | hash dari bit atas piksel + shape + dtype + header publik |
| Plaintext | JSON ekspertise | dikompres zlib sebelum enkripsi |

**Header publik** (posisi raster di RONI, dibaca tanpa kunci karena salt dibutuhkan untuk menurunkan kunci)

| Field | Ukuran |
| --- | --- |
| MAGIC `MDC2` | 4 B |
| Versi | 1 B |
| Flags (bit depth, mode mask) | 1 B |
| Salt | 16 B |
| Nonce | 12 B |
| Panjang body | 4 B, big-endian |
| **Total** | 38 B = 304 bit |

**Mask ROI/RONI anatomi** (dihitung hanya dari bit atas, sehingga identik di sisi pengirim dan penerima)

1. Ambil bit atas: `img & 0xFE` (8-bit) atau `img & 0xFFFE` (16-bit), normalisasi ke 8-bit untuk thresholding.
2. Threshold Otsu → foreground; ambil komponen terhubung terbesar sebagai siluet tubuh.
3. `binary_fill_holes` agar paru yang radiolusen masuk ke dalam tubuh.
4. Dilasi dengan margin sekitar 2% lebar citra untuk melindungi pleura dan tepi costa.
5. Deteksi komponen terang di luar tubuh (marker R/L, label), dilasi, lalu keluarkan dari RONI.
6. RONI = bukan ROI, bukan marker, dan intensitas di bawah threshold background.

**Embedding**

- LSB-1 pada satu kanal grayscale. Untuk DICOM, hanya bit 0 di dalam Bits Stored.
- Body ditulis ke indeks RONI yang tersisa setelah header, diacak dengan Fisher–Yates (`numpy.random.Generator` yang di-seed dari k\_perm).
- Bit order MSB-first per byte. Kapasitas = (jumlah piksel RONI − 304) / 8 byte.
- Output hanya PNG lossless atau DICOM tanpa kompresi lossy.

## Kebutuhan non-fungsional

Aturan paling penting: tidak ada data pasien, password, atau citra yang tersimpan di luar memori sesi.

| Aspek | Kebutuhan |
| --- | --- |
| Privasi | Tidak ada penulisan ke disk atau log; tombol "Clear local session" menghapus seluruh state |
| Keamanan | Tidak ada kripto buatan sendiri; hanya library `cryptography` dan `argon2-cffi`; pesan error tidak membocorkan alasan spesifik kegagalan dekripsi |
| Kinerja | Encode atau decode citra 1024×1024 < 3 detik di MacBook Air M4, tidak termasuk waktu KDF |
| Reprodusibilitas | Versi library dikunci (`requirements.lock`); seed eksperimen dicatat; skrip evaluasi bisa dijalankan ulang dari satu perintah |
| Pengujian | Unit test pytest untuk round-trip, kunci salah, stabilitas mask, stabilitas sidik jari, ROI MSE = 0, kapasitas, penolakan JPEG |
| Kode | Modul terpisah: `crypto.py`, `roi.py`, `stego.py`, `dicom_io.py`, `metrics.py`, `app.py`; type hints dan docstring |
| Etika | Disclaimer "prototipe akademik, bukan sistem klinis" di setiap halaman; hanya data publik dan sintetis |

## Gap analysis implementasi saat ini

Temuan terbesar: pada demo 512×512 RGB, kapasitas body 97.556 B dari maksimum teoretis 98.304 B, artinya sekitar 99% citra dianggap RONI termasuk area tubuh.

| Area | Kondisi versi Codex | Target v2 | Tindakan |
| --- | --- | --- | --- |
| Stack kripto | AES-256-GCM, Argon2id, HKDF, keyed Fisher–Yates | Sama | Pertahankan |
| Privasi sesi | Tanpa penyimpanan, tombol clear session | Sama | Pertahankan |
| Mode citra | RGB 3 kanal | Grayscale 1 kanal, DICOM 16-bit | Ubah loader dan embedding |
| Mask RONI | Otsu "candidate RONI", \~99% citra | Siluet tubuh + fill holes + dilasi, RONI hanya luar tubuh | Tulis ulang `roi.py` |
| Marker R/L | Belum ditangani | Dikecualikan dari RONI | Tambah deteksi komponen terang |
| Form data | Data pasien umum | Form ekspertise radiologi (F2) | Ubah halaman Encode |
| DICOM | Belum ada | Baca/tulis + de-identifikasi header | Tambah `dicom_io.py` |
| Metrik | Kapasitas, embedding rate, ukuran file | + PSNR, SSIM, MSE ROI, cakupan ROI % | Tambah di Image analysis |
| Data uji | Citra sintetis elips | NIH ChestX-ray14 PA, kasus Nodule/Mass | Tambah loader dataset dan halaman Evaluation |

Catatan: ukuran PNG naik dari 3.964 B ke 12.011 B pada citra sintetis datar. Ini indikator steganalisis yang perlu diukur ulang pada foto toraks nyata.

## Protokol evaluasi & kriteria penerimaan

Evaluasi membandingkan empat konfigurasi pada 200 foto toraks PA dari NIH ChestX-ray14, sehingga setiap research question punya angka pembanding.

**Dataset**

- 100 citra berlabel Nodule atau Mass + 100 citra No Finding, semua View Position = PA, PNG 8-bit 1024×1024.
- Subset DICOM 16-bit (opsional) untuk uji F7.
- Daftar nama file dan seed pengambilan sampel dicatat agar bisa direproduksi.

**Konfigurasi pembanding**

| Kode | Mask | Urutan posisi |
| --- | --- | --- |
| A | Seluruh citra | Sekuensial |
| B | Seluruh citra | Acak berbasis kunci |
| C | RONI threshold gelap (naif) | Acak berbasis kunci |
| D | RONI anatomi MedCrypt | Acak berbasis kunci |

**Ukuran payload:** 256 B, 1 KB, 4 KB, dan kapasitas maksimum tiap konfigurasi.

**Uji per research question**

| RQ | Uji | Metrik | Kriteria penerimaan (konfigurasi D) |
| --- | --- | --- | --- |
| RQ1 | Perbandingan mask | MSE ROI, cakupan ROI %, % lesi tersentuh | MSE ROI = 0 pada 100% citra |
| RQ2 | Imperceptibility & kapasitas | PSNR, SSIM, kapasitas (B), bpp | PSNR > 50 dB, SSIM ≥ 0,999 pada payload 1 KB |
| RQ3 | Steganalisis | Chi-square dan RS: tingkat deteksi, AUC | AUC D < AUC A |
| RQ4 | Manipulasi | Ubah 1 piksel ROI, ubah 1 bit body, pindah payload ke citra lain, password salah | Dekripsi ditolak 100% |
| RQ4 | Robustness (fragility) | JPEG Q95/Q75, resize 0,9×, noise Gaussian σ = 1, crop 1 px | Kerusakan terdeteksi 100%, tidak ada data salah yang lolos |
| RQ5 | Fidelitas diagnostik | Probabilitas model pretrained NIH (misal torchxrayvision DenseNet-121) asli vs stego | Label teratas sama 100%; maks \|Δp\| < 0,01 |

Uji pembaca opsional: 3–5 mahasiswa kedokteran menebak secara blind mana citra asli dari pasangan asli–stego. Hasil yang diharapkan mendekati tebakan acak (≈ 50%).

## Roadmap

Empat fase selama sekitar 6 minggu: fitur UAS selesai di minggu 3, fitur jurnal di minggu 4–6. Setiap fase baru dimulai setelah gate-nya lolos.

&#91;embedded content: roadmap MedCrypt v2 · 4 fase, 4 gate\]

Pertanyaan terbuka: tanggal UAS belum diketahui. Jika jaraknya kurang dari 3 minggu, fase UI radiologi dipangkas ke form ekspertise dan metrik saja.

## Risiko & keterbatasan

Risiko terbesar adalah mask anatomi yang gagal pada citra dengan kolimasi sempit, karena RONI bisa terlalu kecil untuk payload.

| Risiko | Dampak | Mitigasi |
| --- | --- | --- |
| Kolimasi sempit, tubuh memenuhi frame | Kapasitas RONI tidak cukup | Error kapasitas yang jelas; laporkan distribusi kapasitas di dataset; kompresi zlib |
| Otsu gagal pada citra pasien obesitas atau over/under-exposure | Siluet tubuh salah | Uji visual overlay mask di 200 citra; catat tingkat kegagalan sebagai temuan |
| Burned-in annotation selain marker (label, tanggal) | Data tersisip di atas teks | Pengecualian komponen terang; sebut di keterbatasan |
| LSB fragile | Payload hilang setelah JPEG, resize, crop | Klaim dibatasi untuk penyimpanan dan transfer lossless; GCM menjamin kerusakan terdeteksi |
| LSB tidak reversible | Bit 0 di RONI berubah permanen | Hanya di luar tubuh; reversible data hiding sebagai pekerjaan lanjutan |
| Model RQ5 sensitif terhadap perubahan background | Δp tidak nol | Laporkan apa adanya; bandingkan dengan konfigurasi A–C |
| Waktu terbatas sebelum UAS | Fitur jurnal belum selesai | F1–F6 dan F8 diprioritaskan; F7 dan F9 menyusul untuk naskah |

## Rencana publikasi jurnal

Naskah diposisikan sebagai artikel riset terapan dengan tiga kontribusi: RONI berbasis anatomi toraks, pengikatan kriptografis citra–data, dan uji fidelitas diagnostik pada kasus Nodule/Mass.

**Kandidat judul**

- *Anatomy-Aware Encrypt-then-Embed Steganography for Electronic Patient Records in Chest Radiographs*
- *Penyisipan Ekspertise Radiologi Terenkripsi AES-256-GCM pada Foto Toraks dengan Region of Non-Interest Berbasis Siluet Tubuh*

**Struktur naskah (IMRaD)**

1. Pendahuluan: regulasi PDP dan RME, alur PACS–SATUSEHAT, celah dari D'Layla dkk. (2026).
2. Tinjauan pustaka: hybrid kripto-stego (Meng dkk. 2024; Khalifeh dkk. 2022), RoI/RoNI (Singh dkk. 2022, 2025).
3. Metode: arsitektur, KDF dan AEAD, algoritma mask anatomi, embedding berbasis kunci.
4. Eksperimen: dataset, konfigurasi A–D, metrik.
5. Hasil dan pembahasan: RQ1–RQ5, termasuk kegagalan mask dan fragility.
6. Kesimpulan dan pekerjaan lanjutan: CT, reversible data hiding, DICOM penuh.

**Keputusan terbuka**

- [ ] Target jurnal: nasional SINTA (informatika atau informatika medis) atau konferensi internasional.
- [ ] Bahasa naskah: Indonesia atau Inggris.
- [ ] Pembimbing dan co-author: dosen Kriptografi UDINUS, dan apakah meminta masukan klinis dari dosen radiologi FK UNWAHAS.

## Referensi

**Literatur**

- D'Layla, A. W. C., Ahmad, T., Ijtihadie, R. M., & De La Croix, N. J. (2026). A comprehensive survey on steganography of medical images. *Computer Science Review, 61*, 100973. [doi:10.1016/j.cosrev.2026.100973](https://doi.org/10.1016/j.cosrev.2026.100973)
- Meng, B., Yuan, X., Zhang, Q., Lam, C.-T., & Huang, G. (2024). Encryption-then-embedding-based hybrid data hiding scheme for medical images. *JKSU-CIS, 36*(1), 101932. [doi:10.1016/j.jksuci.2024.101932](https://doi.org/10.1016/j.jksuci.2024.101932)
- Khalifeh, S., dkk. (2022). [Design and implementation of a steganography-based system that provides protection for breast cancer patient's data](https://consensus.app/papers/details/243e1ab1fe225e9fbbe23f98fae5cd05/). *CISS 2022*.
- Singh, P., dkk. (2022). [Region-based hybrid medical image watermarking scheme for robust and secured transmission in IoMT](https://consensus.app/papers/details/5969540934de590f9b339ff47b74152f/). *IEEE Access*.
- Singh, P., dkk. (2025). [Ensuring integrity and security of medical image transmission in IoMT](https://consensus.app/papers/details/59ab3a6691165698a71edd71a21bc94a/). *Scientific Reports*.
- Saidi, H., Tibermacine, O., & Elhadad, A. (2024). High-capacity data hiding for medical images based on the mask-RCNN model. *Scientific Reports, 14*, 7166. [doi:10.1038/s41598-024-55639-9](https://doi.org/10.1038/s41598-024-55639-9)
- Wang, X., dkk. (2017). ChestX-ray8: Hospital-scale chest X-ray database. *CVPR 2017*. [doi:10.1109/CVPR.2017.369](https://doi.org/10.1109/CVPR.2017.369)

**Regulasi & standar**

- [UU No. 27 Tahun 2022 tentang Pelindungan Data Pribadi](https://peraturan.bpk.go.id/Details/229798/uu-no-27-tahun-2022)
- [Permenkes No. 24 Tahun 2022 tentang Rekam Medis](https://jdih.kemkes.go.id/storage/documents/pdfs/2022permenkes024.pdf)
- [Dokumentasi SATUSEHAT: alur data radiologi dan DICOM Router](https://dokumentasisatusehat-stg.dto.kemkes.go.id/modul-interoperabilitas/rawat-jalan)
- [OWASP Password Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html)
- [cryptography: Authenticated encryption](https://cryptography.io/en/latest/hazmat/primitives/aead/)

**Materi kuliah**

- Mangiri, L. S. *Pengantar Radiologi* dan *Imaging Keganasan pada Toraks*. Departemen Radiologi, FK UNWAHAS.
