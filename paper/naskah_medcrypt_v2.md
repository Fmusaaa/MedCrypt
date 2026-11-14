---
title: "Penyisipan Ekspertise Radiologi Terenkripsi AES-256-GCM pada Foto Toraks dengan *Region of Non-Interest* Berbasis Siluet Tubuh"
subtitle: "Anatomy-Aware Encrypt-then-Embed Steganography for Electronic Patient Records in Chest Radiographs"
author:
  - "[Nama Penulis 1]^1^, [Nama Penulis 2]^1^, [Nama Pembimbing]^1^"
  - "^1^Program Studi [ ], Fakultas Ilmu Komputer, Universitas Dian Nuswantoro, Semarang"
  - "Email korespondensi: [ ]"
lang: id
---

> **STATUS DRAF (hapus sebelum submit).** Draf v0.1, 12 November 2026. Bagian metode, rancangan eksperimen, dan validasi pipeline sudah final terhadap kode (`github.com/Fmusaaa/MedCrypt`, commit `4754cf5`). **Semua angka hasil di naskah ini berasal dari 20 fantom sintetis dan hanya memvalidasi pipeline.** Hasil utama dari 200 citra NIH ChestX-ray14 dan RQ5 masih ditandai **[NIH]**/**[RQ5]** dan wajib diisi dari `results/nih/` sebelum submit. Abstrak dan kesimpulan ditulis dengan placeholder yang sama. Lihat daftar periksa di akhir naskah.

# Abstract

Patient data and radiographs often travel separately, or with identities exposed in DICOM headers, which risks mismatching and leakage. Hybrid crypto-steganographic schemes address this, yet a recent survey of 64 studies reports that none evaluated diagnostic accuracy, and many select the region of non-interest (RONI) as "dark" pixels, which in a chest radiograph are the radiolucent lung fields where nodules are sought. This paper proposes MedCrypt, an encrypt-then-embed scheme that encrypts a radiology report with AES-256-GCM (Argon2id and HKDF-SHA256 key derivation) and embeds it with keyed LSB-1 only in the air outside the body. The RONI is derived from the body silhouette (Otsu thresholding, largest component, hole filling, row/column span closure, 2% margin dilation, marker exclusion) computed from bit-0-cleared pixels, so the receiver reproduces it exactly. The AES-GCM associated data is a SHA-256 fingerprint of every pixel except the embedding bits, which binds the payload to its image. Four configurations (whole image sequential/keyed, naive dark-threshold RONI, anatomical RONI) were compared. On synthetic chest phantoms used to validate the pipeline, the anatomical RONI kept the region of interest bit-identical in 100% of embeddings and touched no lesion pixel, while the naive RONI touched the lesion in every lesion phantom from 1 KB upward at nearly identical PSNR (≈72 dB). All 240 manipulation and degradation attempts were rejected. Keyed positions removed the sequential chi-square signature, but RS analysis still detected the embedding rate. **[NIH: results on 200 NIH ChestX-ray14 PA images and diagnostic fidelity (RQ5) to be inserted.]**

**Keywords:** AES-GCM; steganografi citra medis; region of non-interest; foto toraks; Argon2id; DICOM

# Abstrak

Data pasien dan citra radiologi sering beredar terpisah atau dengan identitas terbuka di header DICOM, sehingga berisiko salah pasangan dan bocor. Skema hybrid kriptografi–steganografi menjawab masalah ini, tetapi survei terhadap 64 studi melaporkan tidak satu pun menguji akurasi diagnostik, dan banyak skema memilih *region of non-interest* (RONI) sebagai area gelap—padahal pada foto toraks area gelap adalah lapangan paru, tempat nodul dicari. Penelitian ini mengusulkan MedCrypt, skema *encrypt-then-embed* yang mengenkripsi ekspertise radiologi dengan AES-256-GCM (turunan kunci Argon2id dan HKDF-SHA256) dan menyisipkannya dengan LSB-1 berbasis kunci hanya di udara luar tubuh. RONI diturunkan dari siluet tubuh (threshold Otsu, komponen terbesar, pengisian lubang, penutupan rentang baris/kolom, dilasi margin 2%, pengecualian marker) yang dihitung dari piksel dengan bit 0 dinolkan, sehingga penerima memperoleh mask yang identik. *Associated data* AES-GCM berupa sidik jari SHA-256 seluruh piksel kecuali bit penyisipan, sehingga payload terikat pada citranya. Empat konfigurasi dibandingkan: seluruh citra sekuensial, seluruh citra acak berbasis kunci, RONI threshold gelap, dan RONI anatomi. Pada fantom toraks sintetis untuk validasi pipeline, RONI anatomi menjaga ROI identik bit-per-bit pada 100% penyisipan dan tidak menyentuh piksel lesi, sedangkan RONI naif menyentuh lesi pada seluruh fantom berlesi mulai payload 1 KB dengan PSNR yang hampir sama (≈72 dB). Seluruh 240 percobaan manipulasi dan perusakan ditolak. Posisi berbasis kunci menghilangkan jejak chi-square sekuensial, tetapi analisis RS tetap mendeteksi laju penyisipan. **[NIH: hasil pada 200 citra PA NIH ChestX-ray14 dan fidelitas diagnostik (RQ5) disisipkan di sini.]**

**Kata kunci:** AES-GCM; steganografi citra medis; *region of non-interest*; foto toraks; Argon2id; DICOM

# 1. Pendahuluan

Undang-Undang No. 27 Tahun 2022 tentang Pelindungan Data Pribadi menggolongkan data kesehatan sebagai data pribadi yang bersifat spesifik [1], dan Permenkes No. 24 Tahun 2022 mewajibkan rekam medis elektronik menjamin keamanan, keutuhan, kerahasiaan, dan ketersediaan data [2]. Dalam praktik radiologi, citra mengalir dari modalitas ke PACS lalu, melalui DICOM Router, ke platform SATUSEHAT [3]. Sepanjang alur itu, data pasien melekat pada citra dalam header DICOM yang tidak terenkripsi, sementara ekspertise radiolog sering disimpan atau dikirim terpisah. Pemisahan menimbulkan risiko salah pasangan citra–laporan, sedangkan header terbuka menimbulkan risiko kebocoran.

Steganografi citra medis menawarkan citra yang "membawa datanya sendiri". Survei D'Layla dkk. [4] terhadap 64 studi steganografi citra medis menemukan bahwa metode hybrid kriptografi–steganografi paling dominan (42,2%), tetapi tidak ada studi yang menguji akurasi diagnostik dan 91,7% klaim tidak didukung bukti empiris. Banyak skema berbasis *region of interest* (ROI) dan *region of non-interest* (RONI) [5]–[7] memilih RONI sebagai area dengan intensitas rendah. Pada foto toraks, asumsi itu keliru: parenkim paru bersifat radiolusen (gelap), sehingga skema seperti ini justru menyisipkan data ke lapangan paru, tempat nodul, micronodul, dan metastasis milier dicari.

Penelitian ini menjawab pertanyaan: *bagaimana melekatkan data pasien terenkripsi pada foto toraks tanpa menyentuh satu piksel pun di area yang dapat memuat lesi, dan bagaimana membuktikannya secara terukur?* Kontribusi penelitian ini adalah:

1. **RONI berbasis anatomi toraks.** RONI dibatasi pada udara di luar siluet tubuh; paru, mediastinum, pleura, dan tulang toraks seluruhnya masuk ROI. Mask dihitung hanya dari bit atas piksel, sehingga identik di sisi pengirim dan penerima tanpa perlu mengirim mask.
2. **Pengikatan kriptografis citra–data.** Sidik jari SHA-256 seluruh citra (kecuali bit penyisipan) dijadikan *associated data* AES-256-GCM, sehingga perubahan satu piksel ROI, perubahan header, atau pemindahan payload ke citra lain menyebabkan dekripsi ditolak tanpa membocorkan penyebabnya.
3. **Protokol evaluasi yang dapat direproduksi.** Empat konfigurasi pembanding, metrik fidelitas wilayah anatomi (MSE ROI, piksel lesi tersentuh), steganalisis chi-square dan RS, uji manipulasi dan fragilitas, serta uji fidelitas diagnostik dengan model klasifikasi pretrained, dijalankan dari satu perintah dengan kode terbuka.

Pertanyaan penelitian (RQ) yang dijawab adalah: **RQ1** apakah RONI berbasis siluet tubuh menjaga ROI identik bit-per-bit dibanding RONI threshold gelap dan penyisipan seluruh citra; **RQ2** berapa imperceptibility (PSNR, SSIM) dan kapasitas RONI; **RQ3** apakah posisi acak berbasis kunci menurunkan deteksi steganalisis dibanding penyisipan sekuensial; **RQ4** apakah pengikatan AAD mendeteksi 100% manipulasi dan pemindahan payload; dan **RQ5** apakah keluaran model klasifikasi foto toraks identik antara citra asli dan stego pada kasus Nodule/Mass.

# 2. Tinjauan Pustaka

**Skema hybrid kriptografi–steganografi.** Meng dkk. [8] mengusulkan skema *encryption-then-embedding* untuk citra medis yang memisahkan tahap enkripsi dan penyisipan. Khalifeh dkk. [9] menerapkan sistem berbasis steganografi untuk melindungi data pasien kanker payudara. Saidi dkk. [5] memakai Mask R-CNN untuk memisahkan wilayah citra medis sebelum penyisipan berkapasitas tinggi. Pada umumnya skema tersebut memakai cipher klasik atau cipher tanpa autentikasi, sehingga kerusakan payload tidak selalu terdeteksi secara kriptografis, dan evaluasinya berhenti pada PSNR/SSIM global.

**ROI/RONI pada citra medis.** Singh dkk. [6], [7] memisahkan ROI dan RONI untuk *watermarking* yang robust dan aman di lingkungan IoMT. Pemisahan wilayah lazimnya dilakukan dengan threshold intensitas atau segmentasi berbasis pembelajaran. Perbedaan utama penelitian ini adalah definisi RONI yang konservatif secara anatomis untuk foto toraks—hanya udara luar tubuh—serta metrik yang memeriksa piksel lesi, bukan hanya kualitas global.

**Primitif kriptografi.** AES-GCM [10] memberikan kerahasiaan dan autentikasi sekaligus melalui *authenticated encryption with associated data* (AEAD). Argon2id [11] adalah fungsi turunan kunci berbasis password yang *memory-hard*; OWASP merekomendasikan minimum 19 MiB memori, dua iterasi, dan paralelisme satu [12]. HKDF [13] memisahkan beberapa kunci independen dari satu kunci induk.

**Steganalisis LSB.** Serangan chi-square Westfeld–Pfitzmann [14] mendeteksi penyamaan pasangan nilai (2k, 2k+1) akibat penggantian LSB, dan sangat efektif terhadap penyisipan sekuensial. Analisis RS Fridrich dkk. [15] mengestimasi panjang pesan dari statistik kelompok piksel *regular* dan *singular*, sehingga sensitif terhadap laju penyisipan terlepas dari urutan posisi.

# 3. Metode

## 3.1 Arsitektur sistem

MedCrypt memakai arsitektur *encrypt-then-embed* dengan tiga masukan yang diproses terpisah—citra, ekspertise, dan password—lalu bertemu pada satu langkah penyisipan yang hanya menulis ke indeks RONI (Tabel 1). Implementasi berupa prototipe Python dengan antarmuka Streamlit dan modul inti yang dapat diuji terpisah. Seluruh data diproses di memori; tidak ada password, kunci, plaintext, atau citra yang ditulis ke disk.

**Tabel 1.** Alur encode MedCrypt.

| Masukan | Pemrosesan | Keluaran ke langkah penyisipan |
|---|---|---|
| Foto toraks (PNG/BMP/TIFF 8-bit, PNG 16-bit, DICOM 8/16-bit) | Konversi ke satu kanal grayscale; mask ROI/RONI dari bit atas; tinjauan overlay oleh operator | Daftar indeks RONI urutan raster |
| Ekspertise radiologi (identitas, No. RM, Accession Number, modalitas, proyeksi, posisi, kV, mAs, klinis, deskripsi, kesan, ICD-10) | Validasi field → JSON kanonik → kompresi zlib | Plaintext terkompresi |
| Password (≥ 12 karakter) | Salt acak 16 B → Argon2id → HKDF-SHA256 | $k_{enc}$, $k_{perm}$ |

## 3.2 Mask ROI/RONI anatomi

Mask dihitung hanya dari piksel yang bit 0-nya dinolkan. Karena penyisipan LSB-1 hanya mengubah bit 0, mask dari citra stego identik dengan mask dari citra asli, sehingga mask tidak perlu dikirim. Untuk citra dengan $B$ bit tersimpan (*Bits Stored*), citra kerja 8-bit adalah

$$g = \left( p \;\&\; \lnot 1 \right) \gg (B - 8),$$

dengan inversi $p \leftarrow (2^B-1)-p$ untuk data DICOM MONOCHROME1. Langkah berikutnya:

1. **Threshold tubuh.** $T_{body}$ dihitung dengan metode Otsu [16] menggunakan aritmetika bilangan bulat eksak (varians antarkelas dibandingkan sebagai pecahan bulat), sehingga hasilnya identik di semua platform. Foreground $F = g > T_{body}$.
2. **Siluet tubuh.** Komponen terhubung-8 terbesar dari $F$.
3. **Pengisian lubang**, sehingga paru yang radiolusen masuk ke dalam tubuh.
4. **Penutupan rentang baris/kolom.** Setiap baris dan kolom diisi di antara piksel tubuh pertama dan terakhirnya. Langkah ini mencegah paru "bocor" ke udara luar bila dinding dada lateral tampak gelap akibat overpenetrasi—kasus yang membuat pengisian lubang saja gagal.
5. **Dilasi margin** dengan elemen persegi $(2m+1)$, $m = \max(1, \mathrm{round}(0{,}02\,W))$, untuk melindungi pleura dan tepi costa (mesothelioma, metastasis costa).
6. **Pengecualian marker.** Komponen terang lain di luar tubuh (marker R/L, label) didilasi dan dikeluarkan dari RONI.
7. **Threshold latar.** $T_{bg}$ = Otsu atas piksel $g \le T_{body}$, memisahkan udara paparan langsung dari intensitas mirip paru.
8. **RONI** $= \lnot\mathrm{ROI} \wedge \lnot\mathrm{marker} \wedge (g \le T_{bg})$.

Mask ditampilkan sebagai overlay (ROI hijau, RONI biru, marker jingga) dan wajib disetujui operator sebelum penyisipan. Mask ini adalah kandidat hasil komputasi, bukan penilaian klinis. Gambar 1 membandingkan RONI anatomi dengan dua RONI pembanding.

![**Gambar 1.** Perbandingan RONI pada fantom toraks PA sintetis 1024 × 1024. (a) Seluruh citra; (b) threshold gelap naif yang memilih 96% lapangan paru; (c) RONI anatomi MedCrypt yang hanya memuat udara luar tubuh (biru), dengan marker R dikecualikan (jingga).](figures/fig1_mask_comparison.png)

## 3.3 Turunan kunci dan enkripsi

Kunci induk diturunkan dengan Argon2id dari password dan salt acak 16 byte. Profil bawaan memakai 64 MiB, $t=3$, $p=1$; profil minimum OWASP (19 MiB, $t=2$, $p=1$) dipakai pada eksperimen batch. Dua subkunci 256-bit dipisahkan dengan HKDF-SHA256:

$$k_{enc} = \mathrm{HKDF}(K, \texttt{"medcrypt/v2/aead"}), \qquad k_{perm} = \mathrm{HKDF}(K, \texttt{"medcrypt/v2/perm"}).$$

Dokumen ekspertise dienkripsi dengan AES-256-GCM memakai nonce acak 96 bit yang tidak pernah dipakai ulang dan tag 128 bit:

$$C \,\|\, \tau = \mathrm{AES\text{-}GCM}_{k_{enc}}(N,\; \mathrm{zlib}(\mathrm{JSON}),\; \mathrm{AAD}).$$

## 3.4 Pengikatan citra melalui AAD

Sidik jari citra yang menjadi AAD dihitung sebagai

$$\mathrm{AAD} = \mathrm{SHA\text{-}256}\big(\mathit{dom} \,\|\, H, W, B, \mathit{polaritas} \,\|\, h_{38} \,\|\, I \text{ dengan bit 0 dinolkan pada } P\big),$$

dengan $h_{38}$ header publik dan $P$ himpunan tepat posisi penyisipan (header dan body). Karena hanya bit 0 pada $P$ yang boleh berubah, sidik jari identik sebelum dan sesudah penyisipan sehingga tidak ada ketergantungan melingkar dengan ciphertext. Perubahan bit lain mana pun—piksel ROI, piksel RONI yang tidak dipakai, marker, bit atas piksel penyisipan, atau header—mengubah AAD, sehingga AES-GCM menolak dekripsi. Semua kegagalan autentikasi menghasilkan satu pesan yang sama ("password salah, atau citra/payload telah berubah"), sehingga penyerang tidak memperoleh oracle tentang penyebab kegagalan.

## 3.5 Header publik dan penyisipan

Header publik berukuran 38 byte (304 bit): MAGIC `MDC2` (4 B), versi (1 B), flags (1 B: kedalaman bit, mode mask, urutan posisi, profil KDF, polaritas), salt (16 B), nonce (12 B), dan panjang body (4 B, *big-endian*). Header disisipkan pada 304 piksel RONI pertama dalam urutan raster dan dapat dibaca tanpa kunci, karena salt dibutuhkan untuk menurunkan kunci. Header tidak memuat data pasien.

Body $C\|\tau$ disisipkan bit demi bit (MSB lebih dahulu) ke bit 0 piksel RONI sisanya pada posisi hasil *partial Fisher–Yates shuffle* [17] yang digerakkan oleh CSPRNG HMAC-SHA256 berbasis pencacah dengan kunci $k_{perm}$ dan *rejection sampling* untuk menghindari bias. Pada data 16-bit, hanya bit 0 di dalam *Bits Stored* yang diubah. Kapasitas body adalah

$$\mathrm{Kapasitas} = \left\lfloor \frac{|\mathrm{RONI}| - 304}{8} \right\rfloor \text{ byte}.$$

Keluaran hanya berupa PNG lossless atau DICOM tanpa kompresi (Explicit VR Little Endian). Untuk masukan DICOM, tag identitas pasien (antara lain PatientName, PatientID, PatientBirthDate, AccessionNumber, InstitutionName) dipindahkan ke payload terenkripsi lalu dikosongkan atau dihapus dari header, dan SOP Instance UID diganti.

## 3.6 Ekstraksi

Penerima menghitung ulang mask, membaca header dari 304 piksel RONI pertama, memeriksa MAGIC, versi, dan kesesuaian flag dengan citra, lalu memeriksa bahwa panjang body muat dalam RONI. Kunci diturunkan ulang, posisi body direkonstruksi, AAD dihitung ulang, lalu AES-GCM mendekripsi. Dekompresi zlib dibatasi 1 MiB dan skema dokumen divalidasi ulang secara ketat. Tidak ada plaintext parsial yang pernah dikembalikan.

# 4. Rancangan Eksperimen

## 4.1 Dataset

**Validasi pipeline.** 20 fantom toraks PA sintetis 1024 × 1024 berbit 8 (seed 2026), 10 di antaranya memuat nodul. Fantom adalah gambar geometris dengan tata letak intensitas foto toraks—udara hitam, siluet tubuh, paru radiolusen, mediastinum radioopak, costa, klavikula, marker R—dan derau. Fantom tidak memuat anatomi nyata; hasilnya hanya membuktikan bahwa pipeline dan logika kriteria penerimaan berjalan benar.

**Eksperimen utama [NIH].** 100 citra berlabel Nodule atau Mass dan 100 citra No Finding dari NIH ChestX-ray14 [18], seluruhnya *View Position* PA, satu citra per pasien, PNG 8-bit 1024 × 1024. Sampel diambil secara acak dengan seed 2026 dari `Data_Entry_2017.csv`; daftar nama berkas dicatat dalam `manifest.json`. Kotak lesi dari `BBox_List_2017.csv` dipakai untuk metrik lesi tersentuh.

## 4.2 Konfigurasi pembanding

**Tabel 2.** Konfigurasi eksperimen. Keempatnya memakai jalur kode encode/decode yang sama.

| Kode | Mask | Urutan posisi body |
|---|---|---|
| A | Seluruh citra | Sekuensial (raster) |
| B | Seluruh citra | Acak berbasis kunci |
| C | RONI threshold gelap naif ($g \le T_{body}$) | Acak berbasis kunci |
| D | RONI anatomi MedCrypt | Acak berbasis kunci |

Ukuran payload 256 B, 1 KB, 4 KB, dan kapasitas maksimum tiap konfigurasi. Payload eksperimen berupa byte acak (tanpa data pasien) dengan seed per (citra, konfigurasi, ukuran).

## 4.3 Metrik

- **Fidelitas wilayah (RQ1):** MSE ROI dan jumlah piksel ROI berubah, dihitung terhadap ROI anatomi untuk semua konfigurasi; persentase citra berlesi yang memiliki minimal satu piksel berubah di dalam kotak lesi.
- **Imperceptibility dan kapasitas (RQ2):** $\mathrm{PSNR} = 10\log_{10}\!\left(\mathrm{MAX}^2/\mathrm{MSE}\right)$ dengan $\mathrm{MAX} = 2^B-1$; SSIM [19]; kapasitas dalam byte dan bit per piksel (bpp).
- **Steganalisis (RQ3):** probabilitas penyisipan chi-square [14] pada seluruh citra dan nilai maksimum pada prefiks raster (1%, 2%, 5%, …, 100%); analisis RS [15] dengan mask $[0\,1\,1\,0]$ (estimasi laju dan statistik asimetri). Daya pembeda dinyatakan dengan AUC [20] pasangan citra asli vs stego; tingkat deteksi pada ambang $p \ge 0{,}95$ (chi-square) dan laju RS $\ge 0{,}05$.
- **Manipulasi dan fragilitas (RQ4):** password salah; pembalikan LSB dan perubahan nilai piksel ROI; pembalikan satu bit body, satu bit header, dan satu LSB RONI tak terpakai; pemindahan bidang LSB ke citra lain; JPEG Q95 dan Q75; resize 0,9×; derau Gaussian σ = 1; crop 1 piksel.
- **Fidelitas diagnostik (RQ5) [RQ5]:** probabilitas 14 patologi dari DenseNet-121 pretrained NIH pada pustaka TorchXRayVision [21], citra asli vs stego.

## 4.4 Kriteria penerimaan

Untuk konfigurasi D: MSE ROI = 0 pada 100% citra (RQ1); PSNR > 50 dB dan SSIM ≥ 0,999 pada payload 1 KB (RQ2); AUC D < AUC A (RQ3); 100% manipulasi dan perusakan ditolak tanpa ada data salah yang lolos (RQ4); label teratas sama pada 100% citra dan $\max|\Delta p| < 0{,}01$ (RQ5).

## 4.5 Lingkungan

Python 3.14, cryptography 50.0.2, argon2-cffi 25.1.0, NumPy 2.5.4, SciPy 1.18.1, scikit-image 0.26.0, pydicom 3.0.2; Apple M4. Seluruh versi dikunci di `requirements.lock`. Eksperimen dijalankan dengan:

```
python -m evaluation.run_protocol --images data/nih/images \
  --nih-data-entry data/nih/Data_Entry_2017.csv \
  --nih-bbox data/nih/BBox_List_2017.csv --seed 2026 --out results/nih --rq5
```

Salt dan nonce dibangkitkan acak pada setiap penyisipan sesuai protokol, sehingga posisi bit berbeda antar-eksekusi; seed mengendalikan pengambilan sampel, isi payload, dan pilihan uji manipulasi.

# 5. Hasil dan Pembahasan

> **Catatan draf.** Subbab 5.1–5.5 saat ini memuat hasil validasi pada 20 fantom sintetis. Untuk naskah final, tabel dan narasi diganti dengan hasil NIH; hasil fantom dapat dipertahankan sebagai validasi pipeline atau dipindah ke lampiran.

## 5.1 Fidelitas wilayah anatomi (RQ1)

Pada fantom, RONI anatomi rata-rata mencakup 35,2% citra dan ROI 64,4%. Konfigurasi D menghasilkan MSE ROI = 0 pada 80 dari 80 penyisipan (20 citra × 4 ukuran payload) dan tidak mengubah satu pun piksel di dalam kotak nodul (Tabel 3). Sebaliknya, RONI threshold gelap (C) memilih 96% lapangan paru (Gambar 1b) dan menyentuh nodul pada 70% fantom berlesi pada payload 256 B serta 100% mulai 1 KB. Penyisipan seluruh citra dengan posisi acak (B) menunjukkan pola yang sama. Konfigurasi A tidak menyentuh nodul pada payload kecil semata-mata karena mengisi baris teratas lebih dahulu; pada kapasitas maksimum, A menyentuh nodul di seluruh fantom berlesi.

**Tabel 3.** Fidelitas wilayah anatomi pada fantom (rata-rata 20 citra; lesi: persentase dari 10 fantom berlesi).

| Konfigurasi | Piksel ROI berubah (1 KB) | Piksel ROI berubah (4 KB) | Lesi tersentuh 256 B | Lesi tersentuh 1 KB | Lesi tersentuh maks |
|---|---:|---:|---:|---:|---:|
| A | 878 | 3.416 | 0% | 0% | 100% |
| B | 2.664 | 10.604 | 70% | 100% | 100% |
| C | 1.667 | 6.530 | 70% | 100% | 100% |
| **D** | **0** | **0** | **0%** | **0%** | **0%** |

Gambar 2 memperlihatkan peta beda pada payload 4 KB: jumlah piksel yang berubah hampir sama pada ketiga konfigurasi acak (sekitar 16.500), tetapi hanya D yang menempatkan seluruh perubahan di luar tubuh.

![**Gambar 2.** Peta beda pada fantom dengan payload 4 KB. Hitam: piksel berubah ±1; merah: piksel berubah di dalam ROI anatomi; hijau muda: ROI anatomi.](figures/fig2_difference_maps.png)

**[NIH]** Tabel 3 untuk 200 citra NIH, termasuk persentase lesi tersentuh dari kotak `BBox_List_2017.csv`, serta tingkat kegagalan mask hasil tinjauan overlay (misalnya kolimasi sempit, teks *burned-in*).

## 5.2 Imperceptibility dan kapasitas (RQ2)

Pada payload 1 KB, PSNR konfigurasi D minimal 71,92 dB dan SSIM minimal 0,99993, jauh di atas kriteria 50 dB dan 0,999 (Tabel 4). Temuan penting adalah bahwa PSNR dan SSIM hampir tidak berbeda antarkonfigurasi pada ukuran payload yang sama (71,97–72,01 dB pada 1 KB), padahal B dan C menyentuh lesi (Tabel 3). Dengan demikian, metrik kualitas global tidak dapat menunjukkan *di mana* distorsi terjadi—sejalan dengan temuan survei [4] bahwa klaim keamanan diagnostik umumnya tidak didukung bukti. Pada kapasitas maksimum, D justru memiliki PSNR tertinggi (55,69 dB) karena kapasitasnya paling kecil.

**Tabel 4.** Imperceptibility dan kapasitas pada fantom 1024 × 1024 (rata-rata 20 citra).

| Konfigurasi | Kapasitas (B) | PSNR 1 KB (dB) | SSIM min 1 KB | PSNR maks (dB) | SSIM min maks |
|---|---:|---:|---:|---:|---:|
| A | 131.034 | 71,97 | 0,99996 | 51,14 | 0,9932 |
| B | 131.034 | 72,01 | 0,99995 | 51,14 | 0,9932 |
| C | 76.882 | 71,98 | 0,99994 | 53,46 | 0,9953 |
| **D** | **46.150** (min 40.055) | **71,98** | **0,99993** | **55,69** | **0,9967** |

![**Gambar 3.** (a) PSNR rata-rata per konfigurasi dan ukuran payload; garis putus-putus = kriteria 50 dB. (b) Rata-rata piksel ROI anatomi yang berubah (skala log); konfigurasi D bernilai 0 pada semua ukuran.](figures/fig3_quality_roi.png)

Kapasitas RONI anatomi pada fantom (40–53 KB) jauh melampaui ukuran ekspertise terkompresi pada umumnya (sekitar 0,3–1 KB), sehingga pembatasan ke udara luar tubuh tidak mengorbankan fungsi. Ukuran PNG stego hanya sekitar 0,03% lebih besar daripada PNG asli pada payload 1 KB (rata-rata 557.368 vs 557.224 byte).

**[NIH]** Tabel 4 untuk citra NIH beserta distribusi kapasitas (histogram) dan jumlah citra yang kapasitasnya tidak mencukupi.

## 5.3 Steganalisis (RQ3)

Hasil RQ3 bernuansa dan dilaporkan apa adanya (Tabel 5, Gambar 4). Serangan chi-square pada prefiks raster membedakan penyisipan sekuensial (A) dengan AUC 1,000 mulai payload 1 KB, sedangkan konfigurasi dengan posisi berbasis kunci (B, C, D) tetap pada AUC 0,500, setara tebakan acak. Posisi acak berbasis kunci terbukti menghilangkan jejak penyisipan sekuensial. Sebaliknya, analisis RS mengestimasi laju penyisipan global dan tidak bergantung pada urutan posisi; AUC-nya meningkat dengan ukuran payload untuk semua konfigurasi dan mencapai 1,000 pada 4 KB. Konfigurasi D sedikit *lebih* terdeteksi oleh RS daripada A (0,908 vs 0,873 pada 1 KB), kemungkinan karena seluruh bit terkonsentrasi di latar yang halus. Kriteria "AUC D < AUC A" dengan demikian terpenuhi untuk chi-square prefiks pada 1 KB dan 4 KB, tetapi tidak untuk RS.

**Tabel 5.** AUC steganalisis pada fantom (citra asli vs stego; 0,5 = tebakan acak).

| Konfigurasi | χ² prefiks 256 B | χ² prefiks 1 KB | χ² prefiks 4 KB | RS 256 B | RS 1 KB | RS 4 KB |
|---|---:|---:|---:|---:|---:|---:|
| A | 0,500 | 1,000 | 1,000 | 0,638 | 0,873 | 1,000 |
| B | 0,500 | 0,500 | 0,500 | 0,613 | 0,839 | 1,000 |
| C | 0,500 | 0,500 | 0,500 | 0,628 | 0,840 | 1,000 |
| D | 0,500 | 0,500 | 0,500 | 0,668 | 0,908 | 1,000 |

![**Gambar 4.** AUC steganalisis per konfigurasi: (a) chi-square pada prefiks raster; (b) statistik asimetri analisis RS.](figures/fig4_steganalysis_auc.png)

Pada ambang keputusan tetap, tingkat deteksi tetap rendah untuk payload realistis: tidak ada citra D yang terdeteksi oleh chi-square prefiks ($p \ge 0{,}95$) hingga kapasitas maksimum, dan RS (laju $\ge 0{,}05$) mendeteksi 0% citra D pada 1 KB dan 55% pada 4 KB, tanpa positif palsu pada citra asli. Implikasinya, klaim yang dapat dipertanggungjawabkan adalah "posisi berbasis kunci menghilangkan jejak sekuensial", bukan "tidak terdeteksi". Kerahasiaan MedCrypt tidak bergantung pada ketakterdeteksian, karena keberadaan header publik memang terbuka; isi payload dilindungi oleh AES-256-GCM.

**[NIH]** Tabel 5 untuk citra NIH. Derau alami foto toraks nyata diperkirakan memengaruhi AUC RS; laporkan apa adanya.

## 5.4 Manipulasi dan fragilitas (RQ4)

Seluruh 240 percobaan pada 20 fantom ditolak (Tabel 6): 140 manipulasi dan 100 perusakan. Tidak ada satu pun data yang dikembalikan, baik data asli maupun data yang salah. Pemindahan bidang LSB ke citra lain ditolak karena sidik jari citra tujuan berbeda, sehingga payload tidak dapat "dicangkokkan" untuk memalsukan pasangan citra–laporan.

**Tabel 6.** Hasil uji manipulasi dan fragilitas (konfigurasi D, payload 1 KB).

| Kategori | Serangan | Ditolak |
|---|---|---:|
| Manipulasi | Password salah | 20/20 |
| | LSB piksel ROI dibalik | 20/20 |
| | Nilai piksel ROI diubah (bit 4) | 20/20 |
| | Satu bit body dibalik | 20/20 |
| | Satu bit header dibalik | 20/20 |
| | LSB RONI tak terpakai dibalik | 20/20 |
| | Payload dipindah ke citra lain | 20/20 |
| Fragilitas | JPEG Q95 | 20/20 |
| | JPEG Q75 | 20/20 |
| | Resize 0,9× | 20/20 |
| | Derau Gaussian σ = 1 | 20/20 |
| | Crop 1 piksel | 20/20 |
| | **Total** | **240/240** |

Sifat *fragile* ini disengaja: MedCrypt hanya mengklaim keutuhan pada penyimpanan dan transfer lossless, dan menjamin bahwa setiap kerusakan terdeteksi. Pemisahan "salah password" dari "citra berubah" sengaja tidak dilakukan agar tidak ada oracle bagi penyerang.

**[NIH]** Tabel 6 untuk citra NIH.

## 5.5 Fidelitas diagnostik (RQ5) [RQ5]

**[RQ5]** Persentase citra dengan label teratas sama dan nilai maksimum $|\Delta p|$ dari DenseNet-121 NIH untuk konfigurasi A–D, dipisah antara kelompok Nodule/Mass dan No Finding. Karena konfigurasi D tidak mengubah piksel tubuh tetapi mengubah latar, $\Delta p$ dapat tidak nol bila model sensitif terhadap latar; bandingkan dengan konfigurasi B dan C yang mengubah paru.

## 5.6 Kinerja

Pada citra 1024 × 1024 dengan profil KDF bawaan (Apple M4, median 5 percobaan), encode tanpa KDF membutuhkan 0,043 s dan decode tanpa KDF 0,042 s, jauh di bawah target 3 detik. Argon2id 64 MiB, $t=3$ membutuhkan 0,088 s; biaya ini disengaja untuk memperlambat tebakan password secara offline.

## 5.7 Keterbatasan

1. **Data.** Hasil dalam draf ini berasal dari fantom sintetis. **[NIH]** Generalisasi ke citra klinis bergantung pada eksperimen NIH, yang PNG-nya sudah di-*downsample* dan di-*window*.
2. **Mask.** Otsu dapat gagal pada pasien obesitas, paparan berlebih/kurang, atau kolimasi sempit; RONI kecil menurunkan kapasitas. Penutupan rentang dapat terlalu melindungi area cekung (misalnya antara lengan dan badan), yang hanya mengurangi kapasitas. Teks *burned-in* selain marker hanya ditangani sebagai komponen terang.
3. **Steganalisis.** Laju penyisipan dapat dideteksi analisis RS; LSB *matching* (±1) [22] adalah pekerjaan lanjutan.
4. **Fragilitas dan reversibilitas.** Payload hilang setelah kompresi lossy atau transformasi geometris (selalu terdeteksi), dan bit 0 RONI berubah permanen (di luar tubuh saja).
5. **De-identifikasi DICOM** hanya mencakup tag identitas langsung, belum profil kerahasiaan DICOM PS3.15 lengkap [23].
6. **Lingkup.** Prototipe akademik, bukan sistem klinis; tidak terintegrasi dengan PACS atau SATUSEHAT; USG, MRI, dan fluoroskopi di luar lingkup.

# 6. Kesimpulan

Penelitian ini mengusulkan MedCrypt, skema *encrypt-then-embed* yang menyisipkan ekspertise radiologi terenkripsi AES-256-GCM hanya ke udara di luar siluet tubuh pada foto toraks, dan mengikat payload ke citranya melalui sidik jari SHA-256 sebagai AAD. Pada validasi dengan fantom sintetis, RONI anatomi menjaga ROI identik bit-per-bit pada seluruh penyisipan dan tidak menyentuh piksel lesi, sementara RONI threshold gelap menyentuh lesi pada seluruh fantom berlesi dengan PSNR yang hampir sama. Hal ini menunjukkan bahwa PSNR/SSIM global tidak cukup untuk menilai keamanan diagnostik. Seluruh manipulasi dan perusakan ditolak tanpa kebocoran data. Posisi acak berbasis kunci menghilangkan jejak penyisipan sekuensial, tetapi tidak menyembunyikan laju penyisipan dari analisis RS. **[NIH/RQ5: kesimpulan pada 200 citra NIH ChestX-ray14 dan fidelitas diagnostik.]**

Pekerjaan lanjutan meliputi perluasan ke CT toraks (perubahan LSB setara ±1 HU), *reversible data hiding* agar RONI dapat dipulihkan, LSB *matching* untuk menurunkan deteksi RS, dukungan DICOM yang lebih lengkap, dan uji pembaca *blind* oleh mahasiswa kedokteran atau radiolog.

# Ketersediaan Kode dan Data

Kode sumber, rancangan protokol, dan hasil validasi tersedia di `https://github.com/Fmusaaa/MedCrypt`. NIH ChestX-ray14 tersedia untuk umum dari NIH Clinical Center [18]. Tidak ada data pasien yang dikumpulkan dalam penelitian ini.

# Daftar Pustaka

[1] Republik Indonesia, *Undang-Undang Nomor 27 Tahun 2022 tentang Pelindungan Data Pribadi*, 2022. [Online]. Tersedia: https://peraturan.bpk.go.id/Details/229798/uu-no-27-tahun-2022

[2] Kementerian Kesehatan RI, *Peraturan Menteri Kesehatan Nomor 24 Tahun 2022 tentang Rekam Medis*, 2022. [Online]. Tersedia: https://jdih.kemkes.go.id/storage/documents/pdfs/2022permenkes024.pdf

[3] Kementerian Kesehatan RI, "Dokumentasi SATUSEHAT: Modul interoperabilitas — alur data radiologi dan DICOM Router." [Online]. Tersedia: https://dokumentasisatusehat-stg.dto.kemkes.go.id/modul-interoperabilitas/rawat-jalan

[4] A. W. C. D'Layla, T. Ahmad, R. M. Ijtihadie, dan N. J. De La Croix, "A comprehensive survey on steganography of medical images," *Computer Science Review*, vol. 61, art. 100973, 2026, doi: 10.1016/j.cosrev.2026.100973.

[5] H. Saidi, O. Tibermacine, dan A. Elhadad, "High-capacity data hiding for medical images based on the mask-RCNN model," *Scientific Reports*, vol. 14, art. 7166, 2024, doi: 10.1038/s41598-024-55639-9.

[6] P. Singh *dkk.*, "Region-based hybrid medical image watermarking scheme for robust and secured transmission in IoMT," *IEEE Access*, 2022. **[lengkapi: nama penulis, volume, halaman, DOI]**

[7] P. Singh *dkk.*, "Ensuring integrity and security of medical image transmission in IoMT," *Scientific Reports*, 2025. **[lengkapi: nama penulis, volume, nomor artikel, DOI]**

[8] B. Meng, X. Yuan, Q. Zhang, C.-T. Lam, dan G. Huang, "Encryption-then-embedding-based hybrid data hiding scheme for medical images," *Journal of King Saud University – Computer and Information Sciences*, vol. 36, no. 1, art. 101932, 2024, doi: 10.1016/j.jksuci.2024.101932.

[9] S. Khalifeh *dkk.*, "Design and implementation of a steganography-based system that provides protection for breast cancer patient's data," dalam *Proc. CISS*, 2022. **[lengkapi: nama penulis, halaman, DOI]**


[10] M. Dworkin, "Recommendation for block cipher modes of operation: Galois/Counter Mode (GCM) and GMAC," NIST Special Publication 800-38D, 2007.

[11] A. Biryukov, D. Dinu, D. Khovratovich, dan S. Josefsson, "Argon2 memory-hard function for password hashing and proof-of-work applications," RFC 9106, IETF, 2021.

[12] OWASP Foundation, "Password Storage Cheat Sheet." [Online]. Tersedia: https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html

[13] H. Krawczyk dan P. Eronen, "HMAC-based extract-and-expand key derivation function (HKDF)," RFC 5869, IETF, 2010.

[14] A. Westfeld dan A. Pfitzmann, "Attacks on steganographic systems," dalam *Information Hiding (IH 1999)*, LNCS vol. 1768, Springer, 2000, hlm. 61–76.

[15] J. Fridrich, M. Goljan, dan R. Du, "Reliable detection of LSB steganography in color and grayscale images," dalam *Proc. ACM Workshop on Multimedia and Security*, 2001, hlm. 27–30.

[16] N. Otsu, "A threshold selection method from gray-level histograms," *IEEE Transactions on Systems, Man, and Cybernetics*, vol. 9, no. 1, hlm. 62–66, 1979.

[17] D. E. Knuth, *The Art of Computer Programming, Vol. 2: Seminumerical Algorithms*, ed. ke-3. Addison-Wesley, 1997.

[18] X. Wang, Y. Peng, L. Lu, Z. Lu, M. Bagheri, dan R. M. Summers, "ChestX-ray8: Hospital-scale chest X-ray database and benchmarks on weakly-supervised classification and localization of common thorax diseases," dalam *Proc. IEEE CVPR*, 2017, doi: 10.1109/CVPR.2017.369.

[19] Z. Wang, A. C. Bovik, H. R. Sheikh, dan E. P. Simoncelli, "Image quality assessment: From error visibility to structural similarity," *IEEE Transactions on Image Processing*, vol. 13, no. 4, hlm. 600–612, 2004.

[20] T. Fawcett, "An introduction to ROC analysis," *Pattern Recognition Letters*, vol. 27, no. 8, hlm. 861–874, 2006.

[21] J. P. Cohen *dkk.*, "TorchXRayVision: A library of chest X-ray datasets and models," dalam *Proc. Medical Imaging with Deep Learning (MIDL)*, PMLR vol. 172, 2022.

[22] J. Mielikainen, "LSB matching revisited," *IEEE Signal Processing Letters*, vol. 13, no. 5, hlm. 285–287, 2006.

[23] NEMA, *Digital Imaging and Communications in Medicine (DICOM) PS3.15: Security and System Management Profiles*.

[24] L. S. Mangiri, *Pengantar Radiologi* dan *Imaging Keganasan pada Toraks*, materi kuliah, Departemen Radiologi, FK UNWAHAS. **[rujuk di Bab 1 bila dipertahankan; materi kuliah biasanya tidak diterima sebagai pustaka jurnal]**

---

# Daftar Periksa Sebelum Submit (hapus dari naskah final)

- [ ] Jalankan eksperimen NIH (Subbab 4.5) dan ganti semua penanda **[NIH]**; perbarui abstrak dan kesimpulan.
- [ ] Pasang `torchxrayvision`, jalankan `--rq5`, isi Subbab 5.5.
- [ ] Tinjau overlay mask pada citra NIH; laporkan tingkat kegagalan mask.
- [ ] Verifikasi setiap referensi ke laman penerbit, terutama [4], [6], [7], [9] yang diambil dari PRD.
- [ ] Putuskan target jurnal (SINTA atau konferensi internasional) dan sesuaikan gaya sitasi, panjang, serta templat.
- [ ] Putuskan bahasa akhir naskah; bila jurnal internasional, terjemahkan seluruh naskah ke bahasa Inggris.
- [ ] Isi nama penulis, afiliasi, dan email; konfirmasi co-author (dosen Kriptografi UDINUS, masukan klinis FK UNWAHAS).
- [ ] Opsional: uji pembaca *blind* asli vs stego (≈ 50% diharapkan).
