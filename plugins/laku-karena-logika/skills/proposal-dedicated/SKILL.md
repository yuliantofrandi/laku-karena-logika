---
name: proposal-dedicated
description: "Membuat TIGA PDF penawaran Venturo model DEDICATED TEAM untuk klien yang membeli TENAGA — yang penting posisi, jumlah orang, dan berapa lama (outsourcing, man power, hire programmer) — (1) Penawaran Layanan Dedicated Team + form persetujuan dengan tanda tangan+stempel dan paraf CEO, berisi Tim & Periode (keahlian per posisi, jumlah orang, periode), Rincian Biaya per posisi, Pembayaran per bulan, Batasan, dan Persetujuan, (2) Lampiran Rincian Biaya (alur kerja sama, komponen biaya per orang, rencana kerja per fase bila ada brief), dan (3) Service Agreement Dedicated Team — tarif Long Term/Short Term + Engineering Kick-off, Paket Maintenance opsional di luar total, dibangun lewat generator scripts/build.py dari satu file data. Pakai saat diminta 'penawaran dedicated team', 'proposal dedicated', 'penawaran man power', 'hire programmer/tim dari Venturo', 'outsourcing tim/partner', 'respons RFI/tender', atau revisinya: 'kasih diskon', 'ubah DP', 'tambah orang', 'ubah durasi', 'revisi penawaran dedicated', 'ubah rate card'. Proyek yang dijual per fase/fitur pakai proposal-dedicated-project; kuota fitur bulanan pakai proposal-managed; programmer yang bekerja di kantor klien pakai proposal-onsite."
---

# Penawaran Dedicated Team → 3 PDF

Klien model ini membeli **orang**, bukan proyek. Penawaran harus langsung menjawab: **siapa, berapa orang, berapa lama, berapa biayanya**. Fase pekerjaan bukan bagian penawaran; bila klien punya brief, fase cukup di Lampiran.

Tiga PDF, satu nomor dokumen dan satu nomor revisi:
1. **Penawaran Layanan Dedicated Team**: penawaran sekaligus form persetujuan.
2. **Lampiran Rincian Biaya**: alur kerja sama, komponen biaya per orang, rencana kerja per fase (opsional), asumsi.
3. **Service Agreement Dedicated Team**: perjanjian induk 23 pasal.

**Format fase (lama)**: `references/format-fase.md`. Baca hanya untuk merevisi penawaran lama (data memakai `fase` + `alokasi`) atau RFI/tender yang meminta rincian per tahap (deteksi dan struktur responsnya ada di bagian 7 file itu). build.py mengenali format dari datanya.

## Rumus
**Biaya = tarif bulanan × orang × bulan.** Orang: 1 = 8 jam/hari, ½ = 4 jam, ¼ = 2 jam. Bulan: kelipatan ¼ (mulai tanggal 1, 8, 16, atau 23).

## 0. Alat
- Cek `python3 -c "import playwright"` dan `command -v pdftoppm`. Bila kurang, minta izin sebelum memasang (`python3 -m pip install playwright`, `python3 -m playwright install chromium`, `brew install poppler`).
- **Jangan jalankan skrip dengan `python3 -I`** (Playwright di user site-packages tidak terbaca).
- Folder hasil: yang disebut pengguna, atau `penawaran/` di working directory (`<output>`); HTML di `<output>/src`.
- `scripts/build.py <data.json> <output>/src` membangun `penawaran.html`, `lampiran.html`, `sla.html` dan memeriksa Total Investasi = Σ termin. `scripts/render.py <html> <out.pdf> "<No. dokumen>" ["<prefix footer>"]` mencetak PDF.
- Revisi = ubah data → build → render ulang ketiganya. Jangan mengedit HTML hasil build.

## 1. Data yang dibutuhkan
Tanyakan **sekali** di awal, hanya yang belum ada: posisi dan jumlah orang, durasi, tech stack/keahlian, penerima dan alamat klien.
- **Belum ada brief**: cari dulu penawaran lama klien yang sama bila ada aksesnya. Bila komposisi atau durasi diusulkan sendiri, laporkan sebagai asumsi.
- **Alamat klien**: alamat dari dokumen lama bisa sudah pindah; minta pengguna memastikan.
- **Nama/jabatan penanda tangan** yang tidak diketahui dikosongkan (`""`) dan tampil sebagai garis isian. **Jangan isi "Pimpinan".**
- **Nomor dokumen** `VEN/<Kode>/<Tahun>/<Rev>`: kode **huruf dan angka saja**, tanpa spasi atau tanda hubung (`proposal-upload` memecah nama file dengan tanda hubung).
- **Revisi**: yang belum dikirim ke klien boleh diperbaiki tanpa menaikkan nomor. Nomor naik bila isi/harga berubah setelah dikirim.
- **Tanggal mulai**: tanggal 1 bulan berikutnya setelah tanda tangan; tender ±2 bulan setelah tanggal dokumen.

## 2. Posisi & keahlian
- **Hanya jabatan yang ada di Venturo**: Software Engineer (Senior/Intermediate), AI Engineer, Pentester, DevOps, UI/UX, QA, BA. Spesialisasi ditulis setelah "–". `level`: `Senior`, `Intermediate`, `Pentester/DevOps`, `UI/UX/QA/BA`.
- Setiap posisi: `{id, nama, level, orang, mulai, bulan, keahlian}`. Orang dengan periode berbeda ditulis sebagai posisi terpisah. Periode tim harus bersambung (tanpa bulan kosong).
- **`keahlian`**: 3–4 butir berpola "Label: isi" (tanpa bold; hanya nama posisi dan jumlah yang ditebalkan, supaya fokus ke posisi yang ditawarkan), masing-masing maksimal 2 baris. Contoh label: Profil, Back End, Front End, Delivery, Kualitas.
- Tulis sebagai **kualifikasi minimum**, bukan profil orang tertentu, supaya anggota tim bisa diganti: "berpengalaman memimpin tim", bukan "Lead Engineer di Venturo".
- **Hindari janji mutlak** seperti "langsung produktif tanpa supervisi"; pakai "terbiasa bekerja mandiri bersama tim Klien".
- Tech stack mengikuti kebutuhan klien. Bila belum diketahui, jangan dikarang: tulis kemampuan umum dan isi `catatan_tim` bahwa tech stack disesuaikan sebelum tanda tangan.

## 3. Harga (`references/pricelist-dedicated.md`)
| | Senior Level | Intermediate Level |
|---|---|---|
| Jabatan | Senior Engineer · AI Engineer · DevOps/Pentester | Intermediate Engineer · UI/UX · BA · QA |
| Long Term / bulan | Rp11.550.000 | Rp9.550.000 |
| Short Term / bulan | Rp16.170.000 | Rp13.370.000 |
| Engineering Kick-off (Long Term) | Rp11.550.000 | Rp9.550.000 |

- **Skema otomatis** per posisi: durasi < 2 bulan = Short Term tanpa Kick-off; ≥ 2 bulan = Long Term + Kick-off × jumlah orang. Bisa dipaksa dengan `"skema"`; laporkan perbandingan yang dicetak build.py (`skema_dipaksa`).
- **Kick-off** ditagih sebagai Down Payment saat tanda tangan; sisanya tagihan akhir bulan, H+14.
- **DP persentase termin pertama**: `dp_termin1 = {persen, label, keterangan}`, dipakai bila tidak ada Kick-off tetapi pemilik ingin pembayaran di depan.
- **Paket Maintenance** (`maintenance_opsi: {"jam": 1–8}`): opsional, **di luar Total Investasi**, dengan pilihan centang di Persetujuan, mulai setelah periode tim berakhir. **Selalu dicantumkan**; default 1 jam/hari bila tidak diisi. `null` hanya bila pemilik meminta dihapus.
- **Tarif Lembur** dihitung otomatis per posisi, di luar Total Investasi: tarif bulanan ÷ 173 × pengali, dibulatkan ke atas ke kelipatan Rp5.000. Pengali: hari kerja jam ke-1 = 1,5×, jam berikutnya = 2×; Sabtu, Minggu, dan libur nasional = 2× (maks. 8 jam/hari). Rumusnya meminjam PP 35/2021, tetapi dasarnya tarif ke Klien, bukan upah karyawan. `"lembur": false` untuk menyembunyikannya. Lembur untuk mengejar target yang meleset karena Venturo tetap gratis (Jaminan target).
- **Diskon** hanya bila pemilik menyebutnya: `diskon = {nama, nilai}`, dengan nilai = (tarif − target bulanan) × orang × bulan.
- **Pajak**: harga nett, kalimat baku sudah di build.py (Venturo belum PKP). Jangan ada baris PPN atau tulisan "PPN tidak ditagihkan".
- **Perjalanan dinas** (hanya klien di luar Malang yang meminta kunjungan): `perjalanan = {judul, bulan_tagih, items}`; tarif dan hitungannya di pricelist, contoh isinya di `assets/contoh-data-fase.json`.
- **Server**: default disediakan Klien. Venturo Cloud (`references/venturo-cloud.md`) hanya bila klien membutuhkannya.

## 4. Struktur dokumen (dibangun build.py)
**Penawaran:** Hero → 1 Tim & Periode (Posisi & Keahlian | Jumlah | Periode) → 2 Rincian Biaya (Engineering Kick-off, Biaya Tim, Total Investasi; "Sudah termasuk dalam biaya"; Tarif Lembur; Layanan Lanjutan opsional) → 3 Pembayaran → 4 Batasan → 5 Persetujuan.

**Lampiran** (file tetap `…-Lampiran-Rincian-Biaya.pdf`): 1 Alur Kerja Sama → 2 Komponen Biaya per Orang (seluruh pricelist + Paket Maintenance) → [Rencana Kerja per Fase] → Asumsi & Catatan.
- **Alur Kerja Sama** memakai alur baku; isi `alur` hanya bila cara kerjanya berbeda (format sama dengan `assets/contoh-data-fase.json`).
- **`rencana`** diisi **hanya bila klien punya brief**: `[{nama, periode_teks, pekerjaan: [[judul, keterangan], …]}]`. Tanpa brief, hapus field ini; jangan mengarang fase.

**Batasan** (`batasan`): sebutkan peran yang tidak ditawarkan (mis. PM, BA, QA) dan layanan pihak ketiga. Server, lembur, serta penambahan/pengurangan orang dan perpanjangan ditambahkan otomatis.

**Service Agreement**: Pasal 3 otomatis berdasar posisi, jumlah orang, dan periode kerja. Perubahan pasal lain dikonfirmasi ke pengguna.

## 5. Langkah kerja
1. Salin `assets/contoh-data.json` → isi klien, posisi, batasan, `cek_tidak_boleh_ada` (nama klien contoh, "Pimpinan").
2. `python3 <folder skill ini>/scripts/build.py data.json <output>/src`; perbaiki data bila ada assert yang gagal.
3. Render:
```bash
python3 <folder skill ini>/scripts/render.py <output>/src/penawaran.html "<output>/VEN-<Kode>-<Tahun>-<Rev>.pdf" "VEN/<Kode>/<Tahun>/<Rev>"
python3 <folder skill ini>/scripts/render.py <output>/src/lampiran.html  "<output>/VEN-<Kode>-<Tahun>-<Rev>-Lampiran-Rincian-Biaya.pdf" "VEN/<Kode>/<Tahun>/<Rev>" "Lampiran Rincian Biaya"
python3 <folder skill ini>/scripts/render.py <output>/src/sla.html       "<output>/VEN-<Kode>-<Tahun>-<Rev>-Service-Agreement.pdf" "VEN/<Kode>/<Tahun>/<Rev>" "Service Agreement"
```
4. Verifikasi: `mkdir -p <output>/preview && pdftoppm -r 60 -png <pdf> <output>/preview/<nama>`, lalu lihat setiap halaman: tabel biaya utuh, tanpa halaman hampir kosong, TTD/paraf tampil, nomor dokumen konsisten.
5. Kirim 3 PDF. Laporan: posisi × orang × bulan, Kick-off, **Total Investasi**, tarif lembur, maintenance opsional, dan asumsi yang perlu dicek pemilik.
6. Unggah & pesan WhatsApp: skill `proposal-upload`.

## Yang tidak boleh dilakukan
- Menyusun Penawaran per fase, atau menulis fase yang tidak berasal dari brief klien.
- Memakai jabatan yang tidak ada di Venturo, atau harga di luar pricelist.
- Memasukkan Paket Maintenance atau lembur ke Total Investasi.
- Menampilkan diskon tanpa instruksi pemilik, atau menambahkan PPN.
- Menulis angka SLA, masa berlaku penawaran, atau kotak meterai di Penawaran.
- Memakai tanda hubung atau spasi di kode project nomor dokumen.
