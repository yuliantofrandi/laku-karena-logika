#!/usr/bin/env python3
"""Bangun HTML invoice Venturo (A4, 1 halaman) dari satu file data JSON.

  python3 build.py <data.json> <folder kerja>

Hasil di <folder kerja>: invoice.html (+ invoice.css, logo, TTD, font, qris.svg bila ada).
Render dengan scripts/render.py.

Yang dihitung otomatis (dan di-assert):
- Nominal tiap item = qty × harga; item `gratis` tampil harga coret + "Gratis" dan tidak dijumlah.
- Total Tagihan = Σ item berbayar. Tanpa subtotal, terbilang, atau baris pajak.
- Jatuh tempo = tanggal invoice + 14 hari (atau `jatuh_tempo` di data).
- QRIS dinamis bernominal Total dari QRIS statis Venturo (tag 01 → 12, tag 54 = nominal, CRC dihitung ulang),
  hanya bila Total ≤ Rp10.000.000 (batas transaksi QRIS); di atasnya QRIS tidak dipasang.
- Nomor INV/CB-01-<YYYYMM>/<NNNN> dengan YYYYMM = bulan tanggal invoice.
Lihat assets/contoh-data.json untuk format data.
"""
import datetime as dt, html, json, os, re, shutil, sys

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(SKILL, "assets")

# Data perusahaan & rekening (template cetak Wizhub, company "Venturo Pro").
PERUSAHAAN = dict(nama="PT Venturo Pro Indonesia", alamat="Jl. Rinjani No. 26 Oro-Oro Dowo, Kota Malang",
                  kontak="085-646-385-385 · hello@venturo.id", kota="Malang")
BANK = [("Nama Bank", "BCA"), ("Nomor Rekening", "<b>3680332222</b>"),
        ("Nama Rekening", "PT. Venturo Pro Indonesia"), ("Cabang", "Singosari - Kab. Malang")]
TTD = dict(nama="Anik Wijayanti", jabatan="Finance", gambar="ttd_anik.png")
# QRIS statis merchant Venturo (GoPay Merchant, NMID ID1026635169471, nama merchant "Auto Payment").
QRIS_STATIS = ("00020101021126610014COM.GO-JEK.WWW01189360091432357572030210G2357572030303UMI"
               "51440014ID.CO.QRIS.WWW0215ID10266351694710303UMI5204899953033605802ID5912Auto Payment"
               "6006MALANG61056511162070703A0163048931")
QRIS_MAKS = 10_000_000
BLN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]


def e(s): return html.escape(str(s), quote=False)
def rp(x): return "Rp " + f"{round(x):,}".replace(",", ".")
def tgl(d): return f"{d.day:02d} {BLN[d.month - 1]} {d.year}"


def crc16(s):
    c = 0xFFFF
    for b in s.encode():
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) if c & 0x8000 else c << 1
            c &= 0xFFFF
    return f"{c:04X}"


def qris_dinamis(nominal):
    assert crc16(QRIS_STATIS[:-4]) == QRIS_STATIS[-4:], "CRC QRIS statis tidak cocok"
    body, tags, i = QRIS_STATIS[:-8], [], 0
    while i < len(body):
        t, n = body[i:i + 2], int(body[i + 2:i + 4])
        tags.append([t, body[i + 4:i + 4 + n]])
        i += 4 + n
    tags = [[t, "12" if t == "01" else v] for t, v in tags if t != "54"] + [["54", str(int(nominal))]]
    tags.sort(key=lambda x: x[0])
    s = "".join(f"{t}{len(v):02d}{v}" for t, v in tags) + "6304"
    return s + crc16(s)


def tulis_qr(payload, path):
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:
        sys.exit("Paket `qrcode` belum ada: python3 -m pip install qrcode")
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=2,
                      image_factory=qrcode.image.svg.SvgPathFillImage)
    q.add_data(payload)
    q.make(fit=True)
    q.make_image().save(path)


def baris(it, kontrak):
    qty, harga = it.get("qty", 1), it["harga"]
    ref = [it.get("periode")] + ([] if it.get("gratis") or not kontrak else [f"Sesuai Kontrak No. {kontrak}"])
    ref = " · ".join(e(r) for r in ref if r)
    calc = f'<span class="calc">{qty} × {rp(harga)}</span>' if qty > 1 else ""
    if it.get("gratis"):
        nom = f'<s class="coret">{rp(qty * harga)}</s>{calc}<b class="gratis">Gratis</b>'
    else:
        nom = rp(qty * harga) + calc
    return (f'<tr class="row"><td><b class="j">{e(it["judul"])}</b>'
            + (f'<span class="ref">{ref}</span>' if ref else "")
            + (f'<span class="desc">{e(it["deskripsi"])}</span>' if it.get("deskripsi") else "")
            + f'</td><td class="r">{nom}</td></tr>')


def build(d, out):
    m = re.fullmatch(r"INV/CB-01-(\d{4})(\d{2})/\d{4}", d["nomor"])
    assert m, f"nomor harus INV/CB-01-<YYYYMM>/<NNNN>: {d['nomor']}"
    t = dt.date.fromisoformat(d["tanggal"])
    assert (int(m[1]), int(m[2])) == (t.year, t.month), "YYYYMM di nomor harus sama dengan bulan tanggal invoice"
    due = dt.date.fromisoformat(d["jatuh_tempo"]) if d.get("jatuh_tempo") else t + dt.timedelta(days=14)
    assert due >= t, "jatuh tempo sebelum tanggal invoice"
    items = d["item"]
    assert 1 <= len(items) <= 4, "1–4 item supaya invoice tetap 1 halaman (gabungkan bulan dengan `qty`)"
    for it in items:
        assert it.get("judul") and it.get("harga", 0) > 0 and it.get("qty", 1) >= 1, f"item tidak lengkap: {it}"
    total = sum(it.get("qty", 1) * it["harga"] for it in items if not it.get("gratis"))
    assert total > 0, "tidak ada item berbayar"
    k = d["klien"]

    os.makedirs(out, exist_ok=True)
    pakai_qris = d.get("qris", True) and total <= QRIS_MAKS
    qr = ""
    if pakai_qris:
        tulis_qr(qris_dinamis(total), os.path.join(out, "qris.svg"))
        qr = ('<div class="qrs"><div class="qr"><img src="qris.svg" alt="QRIS"></div>'
              '<div class="cap">Atau scan QRIS</div></div>')

    klien = [f"<p><b>{e(k['nama'])}</b></p>"]
    if k.get("up"): klien.append(f"<p>u.p. {e(k['up'])}</p>")
    if k.get("alamat"): klien.append(f"<p>{e(k['alamat'])}</p>")
    if k.get("telp"): klien.append(f"<p>{e(k['telp'])}</p>")
    bank = "".join(f"<tr><td>{a}</td><td>: {b}</td></tr>" for a, b in BANK)
    P = PERUSAHAAN
    s = f"""<!DOCTYPE html>
<html lang="id"><head><meta charset="utf-8"><title>Invoice {e(d['nomor'])}</title>
<link rel="stylesheet" href="invoice.css"></head>
<body><div class="page">
  <div class="top">
    <img class="logo" src="logo.png" alt="Venturo">
    <div class="title"><h1>INVOICE <span class="no">{e(d['nomor'])}</span></h1></div>
  </div>
  <div class="parties">
    <div><h3>Info Perusahaan</h3><p><b>{P['nama']}</b></p><p class="nowrap">{P['alamat']}</p><p>{P['kontak']}</p></div>
    <div><h3>Tagihan Untuk</h3>{''.join(klien)}</div>
  </div>
  <table class="items">
    <thead><tr><th>Keterangan</th><th class="r">Nominal</th></tr></thead>
    <tbody>
      {''.join(baris(it, d.get('kontrak')) for it in items)}
      <tr class="total"><td>Total Tagihan</td><td class="r">{rp(total)}</td></tr>
    </tbody>
  </table>
  <div class="bottom">
    <div class="bank">
      <h3>Informasi Pembayaran</h3>
      <p class="duetxt">Mohon dibayar paling lambat <b>{tgl(due)}</b>.</p>
      <div class="payrow"><table class="bt">{bank}</table>{qr}</div>
    </div>
    <div class="sign">
      <div class="city">{P['kota']}, {tgl(t)}</div><div>Hormat kami</div>
      <div class="box"><img src="{TTD['gambar']}" alt=""></div>
      <div class="n">{TTD['nama']}</div><div class="r">{TTD['jabatan']}</div>
    </div>
  </div>
</div></body></html>
"""
    assert "{" not in s.split("<body>")[1].replace("{{", ""), "sisa placeholder"
    open(os.path.join(out, "invoice.html"), "w").write(s)
    for a in ("invoice.css", "logo.png", TTD["gambar"]):
        shutil.copy2(os.path.join(ASSETS, a), out)
    if not os.path.isdir(os.path.join(out, "fonts")):
        shutil.copytree(os.path.join(ASSETS, "fonts"), os.path.join(out, "fonts"))
    return dict(nomor=d["nomor"], tanggal=tgl(t), jatuh_tempo=tgl(due), klien=k["nama"],
                item={it["judul"]: ("Gratis" if it.get("gratis") else rp(it.get("qty", 1) * it["harga"])) for it in items},
                total=rp(total), qris="dinamis " + rp(total) if pakai_qris else
                ("tidak dipasang (total di atas Rp10.000.000)" if total > QRIS_MAKS else "tidak dipasang"))


def main():
    d = json.load(open(sys.argv[1]))
    print(json.dumps(build(d, sys.argv[2]), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
