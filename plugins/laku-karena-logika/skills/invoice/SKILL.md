---
name: invoice
description: Membuat PDF INVOICE Venturo (A4, 1 halaman) dari kontrak/penawaran yang sudah deal atau dari instruksi tagihan — setup awal, termin, langganan bulanan (bisa beberapa bulan digabung jadi satu invoice), item bonus/gratis dengan harga coret — lengkap dengan logo, data klien (perusahaan + u.p.), rincian item dan periode, Total Tagihan, kalimat jatuh tempo H+14, rekening BCA, QRIS dinamis bernominal (otomatis, bila total ≤ Rp10 juta), dan tanda tangan Finance (Anik Wijayanti) — dibangun lewat generator scripts/build.py dari satu file data. Pakai saat diminta "buatkan invoice", "invoice setup awal", "invoice termin 2", "tagihan bulan depan", "invoice langganan", "gabungkan invoice", atau "buat invoice dari kontrak ini". Hanya PDF; tidak mendaftarkan invoice di Wizhub kecuali diminta.
---

# Invoice Venturo → PDF

Satu invoice = satu PDF A4 satu halaman, dibangun dari `data.json` → `build.py` → `render.py`. Gaya, data perusahaan, rekening, TTD, dan QRIS sudah ada di skill; yang diisi hanya data tagihan. **Revisi = ubah data → build → render ulang.**

## 0. Alat
- `python3 -c "import playwright, qrcode"` dan `command -v pdftoppm`. Bila kurang, minta izin sebelum memasang (`python3 -m pip install playwright qrcode`, `python3 -m playwright install chromium`, `brew install poppler`).
- **Jangan jalankan skrip dengan `python3 -I`.**
- Folder hasil: folder yang disebut pengguna, atau `invoice/` di working directory (`<output>`); folder kerja HTML `<output>/src-<nama>`.

## Aset & skrip (`<folder skill ini>/`)
- `scripts/build.py` — `python3 <folder skill ini>/scripts/build.py <data.json> <output>/src-<nama>` membangun `invoice.html` (+ css, logo, TTD, font, `qris.svg`). Menghitung nominal (qty × harga), Total, jatuh tempo, QRIS dinamis; meng-`assert` format nomor, bulan nomor = bulan tanggal invoice, 1–4 item, dan ada item berbayar.
- `scripts/render.py` — `python3 <folder skill ini>/scripts/render.py <invoice.html> "<output>/<file>.pdf"`.
- `assets/contoh-data.json` — format data (contoh: termin 2-3 langganan Data Saham, 2 bulan + bonus gratis). Salin lalu ganti isinya.
- Data tetap di `build.py`: PT Venturo Pro Indonesia (alamat, telp, email), rekening BCA 3680332222 a.n. PT. Venturo Pro Indonesia cabang Singosari, QRIS statis GoPay Merchant (NMID ID1026635169471, nama merchant "Auto Payment"), TTD Anik Wijayanti — Finance. Ubah di sana bila ada perubahan resmi.

## 1. Input
- Sumber: kontrak/penawaran (PDF/URL) atau instruksi pengguna. Dari kontrak ambil: nomor kontrak, nama klien, item & harga, jadwal tagih (sekali bayar / bulanan di muka / termin), aturan jatuh tempo (default H+14).
- Klien: `nama` (perusahaan bila ada, mis. PT …), `up` (orang yang dituju, mis. "Bapak Wisnu") bila tagihan ke perusahaan, `telp`, `alamat` opsional. Yang tidak ada di sumber ditanyakan **sekali**.
- **Nomor invoice** `INV/CB-01-<YYYYMM>/<NNNN>`: YYYYMM = bulan tanggal invoice; NNNN lanjut dari nomor terakhir bulan itu. Cek nomor terakhir di Wizhub (read-only, `whoami` → cari faktur/invoice) bila tersedia; bila tidak bisa dicek, sebutkan risiko bentrok di laporan. **Jangan membuat invoice di Wizhub tanpa diminta.**
- **Tanggal invoice** = tanggal tagih sesuai kontrak (mis. setup saat tanda tangan, langganan tiap tanggal mulai periode). Invoice bulan depan diberi tanggal awal periodenya; ingatkan untuk dikirim pada tanggal itu.

## 2. Item & harga
- `item = [{judul, periode?, deskripsi?, qty?, harga, gratis?}]`, maksimal 4 item.
- `judul` satu baris (mis. "Setup Awal (sekali bayar) – Langganan …", "Langganan Data Saham Realtime", "Langganan Tuai Auto Order (1 akun)"). `periode` mis. "Periode 8 Des 2026 s.d. 7 Jan 2027"; build.py menambahkan "· Sesuai Kontrak No. <kontrak>" pada item berbayar. `deskripsi` satu–dua kalimat isi layanan.
- **Pisahkan komponen** yang harganya berbeda di kontrak (mis. Data Saham Rp5 jt dan Tuai Rp1 jt) bila pengguna minta rincian.
- **Beberapa bulan dalam satu invoice**: satu item per komponen dengan `qty` = jumlah bulan dan `periode` "… (2 bulan)"; nominal tampil "Rp10.000.000" + "2 × Rp5.000.000".
- **Bonus/gratis**: `gratis: true`, `harga` = nilai normal per satuan (harga coret dari pengguna, jangan menebak), `qty` bila per bulan. Tampil harga coret + "Gratis" hijau, tidak dijumlah. Contoh aturan Data Saham: gratis 1 bulan data historis mundur untuk setiap 1 bulan langganan data (harga coret Rp1.500.000/bulan); periode bonus dihitung mundur dari awal periode langganan.
- Harga nett. **Tidak ada** subtotal, terbilang, baris PPN/PPh, atau catatan pajak (sudah di kontrak).

## 3. Tampilan (dibangun build.py — jangan diubah tanpa instruksi)
Header: logo kiri, "INVOICE" + nomor di bawahnya (2 baris, sejajar logo) → **Info Perusahaan** | **Tagihan Untuk** (nama tebal, u.p., telp) → tabel Keterangan/Nominal → **Total Tagihan** → **Informasi Pembayaran**: kalimat *"Mohon dibayar paling lambat <tgl>."* (tanggal merah), tabel rekening 4 baris (Nama Bank, Nomor Rekening, Nama Rekening, Cabang) dengan QRIS kecil di kanan berkaption "Atau scan QRIS" → kanan bawah: "Malang, <tgl invoice>", "Hormat kami", TTD, Anik Wijayanti / Finance.
- Tidak ada catatan berita transfer/bukti bayar (Venturo cek mutasi harian), tidak ada NPWP, tidak ada tanggal invoice ganda.
- **QRIS**: dinamis dengan nominal = Total (otomatis). Total > Rp10.000.000 → QRIS tidak dipasang (batas transaksi QRIS), pembayaran lewat transfer saja. `"qris": false` untuk mematikan.

## 4. Langkah kerja
1. Baca sumber → susun `data.json` (salin `assets/contoh-data.json`): `nomor`, `tanggal` (YYYY-MM-DD), `jatuh_tempo` opsional, `kontrak`, `klien`, `item`, `file`.
2. `python3 <folder skill ini>/scripts/build.py data.json <output>/src-<nama>` — perbaiki data bila assert gagal.
3. `python3 <folder skill ini>/scripts/render.py <output>/src-<nama>/invoice.html "<output>/<file>.pdf"`.
4. Verifikasi: `mkdir -p <output>/preview && pdftoppm -r 70 -png <pdf> <output>/preview/<nama>` — 1 halaman, angka & tanggal benar, TTD tampil. Bila QRIS dipasang, pastikan QR terbaca dan memuat nominal (mis. dengan OpenCV `QRCodeDetector` pada render 300 dpi) bila alatnya tersedia.
5. Kirim PDF (SendUserFile). Laporan singkat: nomor, periode, item & total, jatuh tempo, status QRIS, dan yang perlu dicek pemilik (nomor belum dicek ke Wizhub, item/aturan yang tidak ada di kontrak, perubahan periode dari jadwal kontrak, tagihan ke PT padahal kontrak atas nama perorangan).
6. Nama file: `Invoice <Setup Awal | Termin N | Termin N-M> - <Kode kontrak dengan "-">.pdf`, mis. `Invoice Termin 2-3 - VEN-DataSaham-2026-001.pdf`. Saat invoice digabung, hapus file invoice terpisah yang digantikannya agar tidak tertagih dobel.

## Yang tidak boleh dilakukan
- Menebak harga coret/bonus, nomor invoice, atau data klien yang tidak ada di sumber.
- Mendaftarkan, mengirim, atau mengubah invoice di Wizhub atau mengirim pesan ke klien tanpa diminta.
- Menambahkan subtotal untuk 1 item, terbilang, PPN, catatan pajak, NPWP, atau catatan berita transfer.
- Memasang QRIS untuk total di atas Rp10.000.000, atau mengganti QRIS/rekening dengan data yang tidak diberikan pemilik.
- Menjalankan skrip dengan `python3 -I`.
