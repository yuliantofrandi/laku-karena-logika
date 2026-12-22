#!/usr/bin/env python3
"""Bangun 3 HTML penawaran Dedicated Team dari satu file data JSON.

  python3 build.py <data.json> <folder kerja>

Hasil di <folder kerja>: penawaran.html, lampiran.html, sla.html (+ aset yang dibutuhkan:
logo, bg, ttd, paraf, fonts). Render dengan scripts/render.py.

Yang dihitung otomatis (dan di-assert):
- Skema per posisi: Short Term bila rentang keterlibatan < 2 bulan (dari awal fase pertama sampai
  akhir fase terakhir ia terlibat), selain itu Long Term (bisa dipaksa dengan "skema" di data).
- Tarif dari PRICELIST (Long/Short Term), Engineering Kick-off = tarif Kick-off × alokasi tertinggi
  (hanya Long Term), biaya fase = tarif × orang × bulan.
- Timeline: satuan ¼ bulan (mulai tanggal 1, 8, 16, atau 23); fase harus berurutan tanpa celah.
  "periode_teks"/"durasi_teks" per fase hanya mengubah tampilan, hitungan tetap per slot.
- Paket Maintenance: fase "annual_support" dengan "maintenance_jam": 1–8 → satu baris Senior Engineer
  standby N jam/hari dengan tarif MAINTENANCE (tanpa alokasi posisi, tanpa Kick-off).
- Termin per bulan kalender (fase dengan "annual_support": true → "Maintenance n"), perjalanan dinas
  dibagi rata ke bulan tagih. Total Investasi = Kick-off + Σ fase + perjalanan = Total Pembayaran.

Dua format data:
- FORMAT TIM (utama, assets/contoh-data.json): setiap posisi punya "orang", "mulai", "bulan", "keahlian".
  Penawaran memuat Tim & Periode dan biaya per posisi; fase pekerjaan ("rencana") opsional → Lampiran Timeline
  Pengerjaan; tanpa "rencana" hanya 2 dokumen (penawaran.html dan sla.html).
- FORMAT FASE (lama, assets/contoh-data-fase.json): posisi + "fase" dengan "alokasi"; untuk revisi penawaran lama.
"""
import datetime as dt, html, json, math, os, re, shutil, sys

SKILL = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(SKILL, "assets")

# Pricelist (references/pricelist-dedicated.md). Senior & Pentester/DevOps memakai tarif yang sama,
# begitu juga Intermediate & UI/UX/QA/BA.
GRUP = {"Senior": "S", "Pentester/DevOps": "S", "Intermediate": "I", "UI/UX/QA/BA": "I"}
LABEL_LEVEL = {"Senior": "Senior", "Pentester/DevOps": "Pentester / DevOps",
               "Intermediate": "Intermediate", "UI/UX/QA/BA": "UI/UX / QA / BA"}
KICKOFF = {"S": 11_550_000, "I": 9_550_000}
TARIF = {("S", "Long Term"): 11_550_000, ("S", "Short Term"): 16_170_000,
         ("I", "Long Term"): 9_550_000, ("I", "Short Term"): 13_370_000}
KOMPONEN = [("Development Squad", 6_800_000, 5_500_000), ("Technical Lead", 1_030_000, 1_675_000),
            ("AI Subscription &amp; R&amp;D", 500_000, 500_000), ("Engineering Workspace", 500_000, 500_000),
            ("Engineering Management", 2_720_000, 1_375_000)]
ENABLEMENT = {"S": 4_620_000, "I": 3_820_000}
# Paket Maintenance (Senior Engineer standby, per bulan) — jam kerja per hari → tarif bulanan.
# Kuota jam diakumulasi per bulan. Sumber: slide "Pricelist - Maintenance" Venturo.
MAINTENANCE = {1: 1_450_000, 2: 2_900_000, 3: 4_350_000, 4: 5_800_000,
               5: 7_200_000, 6: 8_650_000, 7: 10_100_000, 8: 11_550_000}
TRAVEL_TARIF = {"tiket": 3_500_000, "penginapan": 3_000_000, "uang_saku": 3_000_000}
BULAN = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
BULAN_P = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September",
           "Oktober", "November", "Desember"]


def e(s): return html.escape(str(s), quote=False)
BLANK = "______________________"
def garis(v): return e(v) if v else BLANK
def rp(x):
    x = round(x * 2) / 2
    return "Rp" + (f"{int(x):,}" if x == int(x) else f"{x:,.1f}").replace(",", "#").replace(".", ",").replace("#", ".")
def frac(x):
    if x == 0: return "–"
    w, f = int(x), round(x - int(x), 2)
    s = {0: "", 0.25: "¼", 0.5: "½", 0.75: "¾"}.get(f)
    assert s is not None, f"pecahan tidak didukung: {x}"
    return (str(w) if w else "") + s if s else str(w)
def bold_prefix(t):  # "Judul: isi" → <b>Judul:</b> isi
    m = re.match(r"^([^:]{2,60}):\s(.+)$", t)
    return f"<b>{e(m.group(1))}:</b> {e(m.group(2))}" if m else e(t)


# ---------- waktu (slot ¼ bulan) ----------
def slot_dari(tgl):
    d = dt.date.fromisoformat(tgl)
    assert d.day in (1, 8, 16, 23), f"fase harus mulai tanggal 1, 8, 16, atau 23: {tgl}"
    return (d.year * 12 + d.month - 1) * 4 + (1, 8, 16, 23).index(d.day)
def slot_info(s):
    y, m = divmod(s // 4, 12)
    m += 1
    akhir = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)).day
    return y, m, [(1, 7), (8, 15), (16, 22), (23, akhir)][s % 4]
def periode(s0, s1):  # slot awal s0 .. slot akhir s1 (inklusif)
    y0, m0, (a, _) = slot_info(s0); y1, m1, (_, b) = slot_info(s1)
    if (y0, m0) == (y1, m1): return f"{a}–{b} {BULAN[m0-1]} {y0}"
    if y0 == y1: return f"{a} {BULAN[m0-1]} – {b} {BULAN[m1-1]} {y1}"
    return f"{a} {BULAN[m0-1]} {y0} – {b} {BULAN[m1-1]} {y1}"
def per_f(f): return f.get("periode_teks") or periode(f["s0"], f["s1"])
def tim_f(f):  # "3 orang" atau "Senior Engineer 4 jam/hari" untuk Paket Maintenance
    return f"Senior Engineer {f['maintenance_jam']} jam/hari" if f.get("maintenance_jam") else f"{frac(f['orang'])} orang"
def dur_f(f): return f.get("durasi_teks") or f"{frac(f['bulan'])} bulan"
def periode_bulan(y, m):
    akhir = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)).day
    return f"1–{akhir} {BULAN[m-1]} {y}", f"{akhir} {BULAN[m-1]} {y}"


def tarif_lembur(tarif, kali):
    """Tarif lembur per jam ke Klien: tarif bulanan ÷ 173 × pengali, dibulatkan ke atas ke kelipatan Rp5.000."""
    return math.ceil(tarif * kali / 173 / 5000) * 5000


def mode_tim(d): return "orang" in d["posisi"][0]
def tgl_slot(s):
    y, m, (a, _) = slot_info(s); return f"{y:04d}-{m:02d}-{a:02d}"


def siapkan_tim(d):
    """Format tim → segmen internal (d["fase"]) di setiap perubahan susunan tim, supaya hitungan termin sama."""
    assert not d.get("fase"), "format tim: fase pekerjaan ditulis di `rencana` (Lampiran), bukan `fase`"
    batas = set()
    for p in d["posisi"]:
        for k in ("orang", "mulai", "bulan", "keahlian"):
            assert p.get(k), f"posisi {p['nama']}: isi `{k}`"
        n = round(p["bulan"] * 4)
        assert abs(n - p["bulan"] * 4) < 1e-9, f"durasi harus kelipatan ¼ bulan: {p['nama']}"
        p["s0"] = slot_dari(p["mulai"]); p["s1"] = p["s0"] + n - 1
        batas |= {p["s0"], p["s1"] + 1}
    b = sorted(batas); d["fase"] = []
    for x, y in zip(b, b[1:]):
        al = {p["id"]: p["orang"] for p in d["posisi"] if p["s0"] <= x <= p["s1"]}
        assert al, f"tidak ada posisi yang aktif mulai {tgl_slot(x)}: periode tim harus bersambung"
        d["fase"].append({"nama": "Periode kerja", "mulai": tgl_slot(x), "bulan": (y - x) / 4, "alokasi": al})
    # Layanan lanjutan (opsional, di luar Total Investasi): default Paket Maintenance 1 jam/hari
    ml = d.setdefault("maintenance_opsi", {"jam": 1})
    if ml:
        assert ml["jam"] in MAINTENANCE, "maintenance_opsi.jam harus 1–8"
        y, m, (a, _) = slot_info(b[-1])
        ml["harga"] = MAINTENANCE[ml["jam"]]; ml["mulai"] = f"{a} {BULAN_P[m-1]} {y}"
    # Rencana kerja (opsional) → Lampiran Timeline Pengerjaan; fase boleh tumpang tindih, harus di dalam periode tim
    d["rencana"] = [dict(f, no=i) for i, f in enumerate(d.get("rencana") or [], 1)]
    for f in d["rencana"]:
        n = round(f["bulan"] * 4)
        assert n >= 1 and abs(n - f["bulan"] * 4) < 1e-9, f"durasi fase harus kelipatan ¼ bulan: {f['nama']}"
        f["s0"] = slot_dari(f["mulai"]); f["s1"] = f["s0"] + n - 1
        assert b[0] <= f["s0"] and f["s1"] < b[-1], f"fase {f['nama']} di luar periode tim"
        assert f.get("lingkup"), f"isi `lingkup` fase {f['nama']}"
    if d["rencana"]:
        assert d.get("alur", {}).get("langkah"), "ada `rencana`: isi `alur` (lajur + langkah) dari brief untuk diagram Alur Sistem"


def hitung(d):
    if mode_tim(d): siapkan_tim(d)
    kode = d["nomor"].split("/")[1] if d["nomor"].count("/") >= 3 else ""
    assert re.fullmatch(r"[A-Za-z0-9]+", kode), f"kode project di nomor harus huruf & angka saja (tanpa spasi/tanda hubung): {d['nomor']}"
    pos = {p["id"]: p for p in d["posisi"]}
    fase, slot = [], None
    for i, f in enumerate(d["fase"]):
        s0 = slot_dari(f["mulai"]); n = round(f["bulan"] * 4)
        assert abs(n - f["bulan"] * 4) < 1e-9, f"durasi fase harus kelipatan ¼ bulan: {f['nama']}"
        assert slot is None or s0 == slot, f"fase {i+1} harus mulai tepat setelah fase sebelumnya"
        if f.get("maintenance_jam"):
            assert f.get("annual_support"), f"maintenance_jam hanya untuk fase annual_support: {f['nama']}"
            assert f["maintenance_jam"] in MAINTENANCE, f"maintenance_jam harus 1–8: {f['nama']}"
            assert not f.get("alokasi"), f"fase Paket Maintenance tidak memakai alokasi posisi: {f['nama']}"
            f = dict(f, alokasi={})
        for pid in f["alokasi"]: assert pid in pos, f"posisi {pid} tidak dikenal"
        fase.append(dict(f, no=i + 1, s0=s0, s1=s0 + n - 1)); slot = s0 + n
    for p in d["posisi"]:
        assert p["level"] in GRUP, f"level tidak dikenal: {p['level']}"
        ikut = [f for f in fase if f["alokasi"].get(p["id"], 0) > 0]
        assert ikut, f"posisi {p['nama']} tidak dipakai di fase mana pun"
        rentang = (ikut[-1]["s1"] - ikut[0]["s0"] + 1) / 4
        otomatis = "Short Term" if rentang < 2 else "Long Term"
        p["dipaksa"] = bool(p.get("skema")) and p["skema"] != otomatis
        p["skema"] = p.get("skema") or otomatis
        p["rentang"] = rentang
        p["maks"] = max(f["alokasi"].get(p["id"], 0) for f in fase)
        g = GRUP[p["level"]]
        p["tarif"] = TARIF[(g, p["skema"])]
        p["kickoff"] = KICKOFF[g] * p["maks"] if p["skema"] == "Long Term" else 0
    for f in fase:
        f["baris"] = [(pos[pid], a, pos[pid]["tarif"] * a * f["bulan"]) for pid, a in f["alokasi"].items() if a > 0]
        if f.get("maintenance_jam"):
            j = f["maintenance_jam"]
            mp = {"id": "_maint", "nama": f"Senior Engineer – Paket Maintenance {j} jam/hari", "skema": "Maintenance",
                  "tarif": MAINTENANCE[j], "orang_txt": f"{j} jam"}
            f["baris"] = [(mp, 1, MAINTENANCE[j] * f["bulan"])]
        f["biaya"] = sum(x[2] for x in f["baris"])
        f["orang"] = sum(x[1] for x in f["baris"])
    kick = sum(p["kickoff"] for p in d["posisi"])
    tr = d.get("perjalanan") or {}
    items = []
    for it in tr.get("items", []):
        tarif = it.get("tarif", TRAVEL_TARIF.get(it["jenis"]))
        qty = math.ceil(it["orang"] / 2) if it["jenis"] == "penginapan" else it["orang"]
        items.append(dict(it, tarif=tarif, qty=qty, total=tarif * qty * it["unit"]))
    travel = sum(i["total"] for i in items)
    # termin per bulan kalender
    bulan = {}
    for f in fase:
        for s in range(f["s0"], f["s1"] + 1):
            y, m, _ = slot_info(s)
            b = bulan.setdefault((y, m), {"biaya": 0.0, "fase": [], "annual": False, "slot": []})
            b["slot"].append(s)
            b["biaya"] += sum(p["tarif"] * a * 0.25 for p, a, _ in f["baris"])
            if f["no"] not in b["fase"]: b["fase"].append(f["no"])
            b["annual"] = b["annual"] or bool(f.get("annual_support"))
    tagih = [tuple(map(int, x.split("-"))) for x in tr.get("bulan_tagih", [])]
    for k in tagih: assert k in bulan, f"bulan tagih perjalanan {k} di luar periode"
    termin, nt, nm = [], 0, 0
    for (y, m) in sorted(bulan):
        b = bulan[(y, m)]
        nominal = b["biaya"] + (travel / len(tagih) if (y, m) in tagih else 0)
        if b["annual"] and len(b["fase"]) == 1:
            nm += 1; label = f"Maintenance {nm}"
        else:
            nt += 1
            fs = b["fase"]; label = f"Termin {nt}" + ("" if mode_tim(d) else " – Fase " + " &amp; ".join(map(str, fs)))
            if (y, m) in tagih: label += " + perjalanan dinas"
        per = periode(min(b["slot"]), max(b["slot"])); inv = periode_bulan(y, m)[1]
        termin.append((per, label, inv, nominal))
    total = kick + sum(f["biaya"] for f in fase) + travel
    assert abs(total - (kick + sum(t[3] for t in termin))) < 1, "Total Investasi ≠ Total Pembayaran"
    return fase, kick, items, travel, termin, total


def hero(d, eyebrow, judul, label_no):
    k = d["klien"]
    return f'''<section class="hero">
  <img class="logo" src="logo.png" alt="Venturo Expert Programmers">
  <div class="eyebrow">{eyebrow}</div>
  <h1>{judul}<br><span>{e(d["project"])}</span></h1>
  <div class="meta">
    <div class="card"><div class="kv"><b>{label_no}</b><span>{e(d["nomor"])}</span><b>Project</b><span>{e(d["project"])}</span><b>Tanggal</b><span>{e(d["tanggal"])}</span></div></div>
    <div class="card soft"><div class="lbl">Kepada Yth.</div><div class="to">{garis(k.get("penerima"))}</div><div>{e(k["instansi"])}</div><div style="color:var(--muted)">{garis(k.get("alamat"))}</div></div>
  </div>
'''


def dokumen(title, body):
    css = open(os.path.join(ASSETS, "dedicated.css")).read()
    return f'<!doctype html>\n<html lang="id"><head><meta charset="utf-8"><title>{title}</title>\n<style>\n{css}</style></head><body>\n{body}\n</body></html>\n'


SATUAN = ('<div class="unit"><b>Satuan.</b> Orang: 1 = penuh waktu (8 jam per hari kerja), ½ = 4 jam per hari kerja, '
          '¼ = 2 jam per hari kerja. Bulan: 1 = 4 minggu kerja, ½ = 2 minggu, ¼ = 1 minggu. Total = tarif per bulan × '
          'orang × bulan. Posisi Short Term hanya dilibatkan pada fase tertentu, memakai tarif short term, dan tanpa '
          'Engineering Kick-off.</div>')


SATUAN_TIM = ('<div class="unit"><b>Satuan.</b> Orang: 1 = penuh waktu (8 jam per hari kerja), ½ = 4 jam per hari kerja, '
              '¼ = 2 jam per hari kerja. Total = tarif per bulan × orang × bulan. Posisi yang terlibat kurang dari 2 bulan '
              'memakai tarif Short Term, tanpa Engineering Kick-off.</div>')


SATUAN_MAINT = ('<div class="unit"><b>Paket Maintenance.</b> Senior Engineer standby untuk maintenance setelah go-live '
                'dengan kuota jam kerja per hari (1–8 jam). Kuota jam diakumulasi per bulan: pekerjaan berat boleh melebihi '
                'jatah harian, asal total kuota bulanan tidak terlampaui.</div>')


def penawaran(d, fase, kick, items, travel, termin, total):
    k = d["klien"]; vc = d.get("venturo_cloud"); tim = mode_tim(d); ml = tim and d.get("maintenance_opsi")
    tahun = d["tanggal"].split()[-1]
    h = hero(d, "Penawaran Layanan &amp; Persetujuan Kerja Sama", "Dedicated Team", "No.")
    h += f'  <p class="intro">Melalui penawaran ini, kami menegaskan kesiapan tim IT profesional kami yang berjumlah kurang lebih 100 orang untuk menyediakan tim pengembang yang bekerja khusus untuk {e(d["intro_untuk"])}. {"Klien memilih posisi, jumlah orang, dan lama kerja sama sesuai kebutuhan, sedangkan rekrutmen dan pengelolaan tim menjadi tanggung jawab Venturo." if tim else "Jumlah orang dan lamanya keterlibatan setiap posisi disesuaikan dengan kebutuhan setiap fase, sehingga biaya mengikuti beban kerja yang sebenarnya."}</p>\n</section>\n'
    # 1. Lingkup & timeline
    rows = "".join(
        f'<tr><td><span class="ph">Fase {f["no"]}</span> · <b>{e(f["nama"])}</b><ul class="sc">'
        + "".join(f"<li>{bold_prefix(x)}</li>" for x in f["lingkup"])
        + f'</ul></td><td style="white-space:nowrap">{per_f(f)}<br><span style="color:var(--subtle);font-size:8pt">'
        + f'{dur_f(f)} · {tim_f(f)}</span></td></tr>'
        for f in ([] if tim else fase))
    if tim:
        rows = "".join(
            f'<tr><td><b>{e(p["nama"])}</b><ul class="sc">'
            + "".join(f"<li>{e(x)}</li>" for x in p["keahlian"])
            + f'</ul></td><td class="c" style="white-space:nowrap"><b>{frac(p["orang"])} orang</b></td>'
            + f'<td style="white-space:nowrap">{periode(p["s0"], p["s1"])}<br><span style="color:var(--subtle);font-size:8pt">{frac(p["bulan"])} bulan</span></td></tr>'
            for p in d["posisi"])
        cat = d.get("catatan_tim", "Keahlian di atas adalah kualifikasi minimum setiap posisi dan dapat disesuaikan dengan kebutuhan Klien sebelum penandatanganan.")
        h += f'''<h2><i>1</i>Tim &amp; Periode</h2>
<table class="tim" style="break-inside:auto">
  <thead><tr><th>Posisi &amp; Keahlian</th><th class="c">Jumlah</th><th>Periode</th></tr></thead>
  <tbody>{rows}</tbody>
</table>
<p class="note" style="color:var(--muted)">{e(cat)}{" Alur sistem dan fase pengerjaan tercantum di Lampiran Timeline Pengerjaan." if d["rencana"] else ""}</p>
'''
    else: h += f'''<h2><i>1</i>Lingkup Pekerjaan &amp; Timeline</h2>
<table style="break-inside:auto">
  <thead><tr><th>Fase &amp; Lingkup Pekerjaan</th><th>Timeline</th></tr></thead>
  <tbody>{rows}</tbody>
</table>
<p class="note" style="color:var(--muted)">{e(d.get("catatan_lingkup", "Rincian fitur per fase tercantum di Lampiran Rincian Biaya & Rencana Kerja."))} Urutan fitur dapat disesuaikan dengan prioritas Klien selama total alokasi tim pada fase tersebut tetap.</p>
'''
    # 2. Rincian biaya
    def row(nama, tarif, orang, bulan, tot):
        return (f'<tr><td>{nama}</td><td class="r">{rp(tarif)}</td><td class="c">{orang}</td>'
                f'<td class="c{" z" if bulan == "–" else ""}">{bulan}</td><td class="r">{rp(tot)}</td></tr>')
    st = lambda p: e(p["nama"]) + (" (short term)" if p["skema"] == "Short Term" else "")
    grp = lambda t, sm: f'<tr class="grp"><td colspan="5">{t} <small>{sm}</small></td></tr>'
    body = "" if not kick else '<tbody style="break-inside:avoid">' + grp("Engineering Kick-off", "sekali bayar saat tanda tangan, posisi Long Term") + "".join(
        row(e(p["nama"]), KICKOFF[GRUP[p["level"]]], frac(p["maks"]), "–", p["kickoff"]) for p in d["posisi"] if p["kickoff"]) + "</tbody>"
    if tim:
        body += '<tbody style="break-inside:avoid">' + grp("Biaya Tim", "tarif bulanan setiap posisi") + "".join(
            row(st(p), p["tarif"], frac(p["orang"]), frac(p["bulan"]), p["tarif"] * p["orang"] * p["bulan"]) for p in d["posisi"]) + "</tbody>"
    for f in [] if tim else fase:
        body += '<tbody style="break-inside:avoid">' + grp(f"Fase {f['no']} · {e(f['nama'])}", per_f(f)) + "".join(
            row(st(p), p["tarif"], p.get("orang_txt") or frac(a), frac(f["bulan"]), t) for p, a, t in f["baris"]) + "</tbody>"
    if items:
        tr = d["perjalanan"]
        body += '<tbody style="break-inside:avoid">' + grp("Perjalanan Dinas", e(tr["judul"]) + "; kolom Bulan = jumlah unit") + "".join(
            row(e(i["nama"]), i["tarif"], frac(i["qty"]), frac(i["unit"]), i["total"]) for i in items) + "</tbody>"
    if d.get("diskon"):
        body += f'<tbody><tr class="sub"><td colspan="4">Total</td><td class="r">{rp(total)}</td></tr><tr class="sub disc"><td colspan="4">{e(d["diskon"]["nama"])}</td><td class="r">– {rp(d["diskon"]["nilai"])}</td></tr></tbody>'
        total_akhir = total - d["diskon"]["nilai"]
    else:
        total_akhir = total
    body += f'<tbody><tr class="grand"><td colspan="4">Total Investasi</td><td class="r">{rp(total_akhir)}</td></tr></tbody>'
    KO_LI = ('<li><b>Engineering Kick-off:</b> onboarding tim, kickoff &amp; roadmap, setup core Venturo, akses &amp; environment, serta transfer ilmu</li>' if kick else
             '<li><b>Project Enablement:</b> onboarding cepat ke proyek berjalan, pemahaman konteks dan jadwal proyek, penyiapan akses &amp; environment, serta transfer ilmu</li>')
    h += f'''<h2><i>2</i>Rincian Biaya</h2>
<table class="cost{" utuh" if tim and len(d["posisi"]) <= 8 else ""}">
  <thead><tr><th>Posisi / Item</th><th class="r">Tarif/Bulan</th><th class="c">Orang</th><th class="c">Bulan</th><th class="r">Total</th></tr></thead>
  {body}
</table>
{SATUAN_TIM if tim else SATUAN}{SATUAN_MAINT if any(f.get("maintenance_jam") for f in fase) else ""}
<div class="svc">
  <h3>Sudah termasuk dalam biaya</h3>
  <ul>
    {KO_LI}
    <li>Tim bekerja khusus untuk proyek Klien sesuai {"jumlah orang, periode," if tim else "alokasi setiap fase"} dan prioritas backlog Klien, didampingi Technical Lead dan Engineering Management Venturo</li>
    <li><b>Jaminan target:</b> bila target yang telah disepakati bersama tidak tercapai karena kendala dari sisi Venturo, Venturo menambah anggota tim dan/atau melakukan lembur tanpa biaya tambahan</li>
    <li>Penggantian anggota tim yang tidak sesuai kualifikasi tanpa biaya tambahan, serta dukungan teknis melalui WhatsApp</li>
    <li>Seluruh source code, basis data, konfigurasi, dan dokumentasi hasil pekerjaan menjadi milik Klien</li>
    <li>Gaji, BPJS, PPh 21, AI Subscription, dan Engineering Workspace tim ditanggung Venturo (rincian di {"tabel" if tim else "Lampiran, bagian"} Komponen Biaya per Orang)</li>
  </ul>
</div>
'''
    if vc:
        h += f'''<h3 style="font-size:10.5pt;margin:5mm 0 2mm;break-after:avoid">Layanan Berlangganan Bulanan <small style="font-weight:500;color:var(--subtle);font-size:8.5pt;margin-left:2mm">Di luar Total Investasi</small></h3>
<table>
  <thead><tr><th>Layanan</th><th>Periode</th><th class="r">Harga</th></tr></thead>
  <tbody><tr><td><b>Venturo Cloud – {e(vc["paket"])}</b><span class="d">{e(vc["deskripsi"])}</span></td><td style="white-space:nowrap">Mulai {e(vc["mulai"])}<br>per bulan</td><td class="r">{rp(vc["harga"])}<br><span style="color:var(--subtle);font-size:8pt">/bulan</span></td></tr></tbody>
</table>
'''
    if tim and d.get("lembur", True):
        unik = {(p["nama"], p["tarif"]): p for p in d["posisi"]}.values()
        lrows = "".join(f'<tr><td>{st(p)}</td><td class="r">{rp(tarif_lembur(p["tarif"], 1.5))}</td><td class="r">{rp(tarif_lembur(p["tarif"], 2))}</td><td class="r">{rp(tarif_lembur(p["tarif"], 2))}</td></tr>' for p in unik)
        h += f'''<div class="keep"><h3 style="font-size:10.5pt;margin:5mm 0 2mm">Tarif Lembur <small style="font-weight:500;color:var(--subtle);font-size:8.5pt;margin-left:2mm">Per orang per jam, di luar Total Investasi</small></h3>
<table class="cost">
  <thead><tr><th>Posisi</th><th class="r">Hari kerja, jam ke-1</th><th class="r">Hari kerja, jam berikutnya</th><th class="r">Sabtu, Minggu &amp; libur nasional*</th></tr></thead>
  <tbody>{lrows}</tbody>
</table>
<p class="note" style="color:var(--muted);font-size:8pt;margin-top:1.5mm">Lembur hanya dikerjakan atas permintaan dan persetujuan Klien, dan ditagih bersama invoice bulan tersebut. *Maksimal 8 jam per hari.</p></div>
'''
    if ml:
        h += f'''<div class="keep"><h3 style="font-size:10.5pt;margin:5mm 0 2mm">Layanan Lanjutan <small style="font-weight:500;color:var(--subtle);font-size:8.5pt;margin-left:2mm">Opsional, di luar Total Investasi</small></h3>
<table>
  <thead><tr><th>Layanan</th><th>Periode</th><th class="r">Harga</th></tr></thead>
  <tbody><tr><td><b>Paket Maintenance {ml["jam"]} jam/hari</b><span class="d">Senior Engineer standby setelah periode tim berakhir: perbaikan bug, update keamanan, dan penyesuaian kecil. Kuota jam diakumulasi per bulan.</span></td><td style="white-space:nowrap">Mulai {ml["mulai"]}<br>per bulan</td><td class="r">{rp(ml["harga"])}<br><span style="color:var(--subtle);font-size:8pt">/bulan</span></td></tr></tbody>
</table></div>
'''
    if tim:
        h += f'<div class="keep"><h3 style="font-size:10.5pt;margin:5mm 0 1mm">Komponen Biaya per Orang</h3>\n{komponen_biaya(d)}</div>\n'
    # 3. Pembayaran
    ada_travel = " Biaya perjalanan dinas termasuk dalam termin bulan kunjungan." if items else ""
    vc_li = (f'  <li>Venturo Cloud (bila dipilih pada bagian Persetujuan) ditagihkan setiap akhir bulan mulai {e(vc["tagih_mulai"])} dan berlanjut otomatis setiap bulan hingga salah satu pihak menghentikannya dengan pemberitahuan tertulis 30 (tiga puluh) hari sebelumnya.</li>\n' if vc else "")
    if ml:
        vc_li += '  <li>Paket Maintenance (bila dipilih pada bagian Persetujuan) ditagihkan setiap akhir bulan dan berlanjut otomatis hingga salah satu pihak menghentikannya dengan pemberitahuan tertulis 30 (tiga puluh) hari sebelumnya.</li>\n'
    dp, dp_label, termin = kick, "Down Payment – Engineering Kick-off", list(termin)
    if d.get("diskon"):  # diskon disebar rata ke termin; DP persentase dihitung dari termin setelah diskon
        per = d["diskon"]["nilai"] / len(termin)
        termin = [(a, b, c, n - per) for a, b, c, n in termin]
    dpt = d.get("dp_termin1")
    if dpt:
        a, b, c, n = termin[0]; dp = n * dpt["persen"] / 100
        dp_label = e(dpt["label"]); termin[0] = (a, b + f" (sisa {100 - dpt['persen']}%)", c, n - dp)
    assert abs(dp + sum(t[3] for t in termin) - total_akhir) < 1, "Σ termin ≠ Total Pembayaran"
    trows = "".join(f'<tr><td>{p}</td><td>{l}</td><td>{i}</td><td class="r">{rp(n)}</td></tr>' for p, l, i, n in termin)
    h += f'''<h2><i>3</i>Pembayaran</h2>
<ul>
  <li>Seluruh harga bersifat nett. Venturo belum berstatus Pengusaha Kena Pajak (PKP), sehingga tidak memungut PPN. PPh 23 ditanggung Klien.</li>
{(f"  <li>{e(dpt['keterangan'])}</li>" + chr(10)) if dpt else ("  <li>Engineering Kick-off dibayar sebagai Down Payment saat penandatanganan, sebelum periode kerja pertama dimulai.</li>" + chr(10) if dp else "")}  <li>Tagihan dikirim di akhir setiap bulan sesuai {"jumlah orang yang bekerja" if tim else "alokasi tim"} pada bulan tersebut dan wajib dibayarkan paling lambat H+14 (empat belas) dari tanggal invoice.{ada_travel}</li>
  <li>Apabila Klien tidak melakukan pembayaran sesuai jadwal, maka seluruh aktivitas pengembangan berhak dihentikan sementara, yang dapat berdampak pada mundurnya jadwal pekerjaan.</li>
{vc_li}</ul>
<div class="bank"><span>Rekening pembayaran</span><span><b>BCA 3680332222</b> a.n. PT Venturo Pro Indonesia</span></div>
<table class="cost{" utuh" if tim and len(termin) <= 12 else ""}">
  <thead><tr><th>Periode Kerja</th><th>Termin</th><th>Tgl Invoice</th><th class="r">Nominal</th></tr></thead>
  <tbody>{f'<tr><td>Penandatanganan</td><td>{dp_label}</td><td>Saat tanda tangan</td><td class="r">{rp(dp)}</td></tr>' if dp else ""}{trows}
  <tr class="grand"><td colspan="3">Total Pembayaran</td><td class="r">{rp(total_akhir)}</td></tr></tbody>
</table>
'''
    # 4. Batasan
    bat = list(d.get("batasan", []))
    if vc:
        bat.insert(0, "Server production di luar Venturo Cloud (apabila Klien memilih menyediakan server sendiri), serta domain")
    else:
        bat.insert(0, f"Server, perangkat keras, sistem operasi, jaringan, lisensi perangkat lunak pendukung, domain, dan sertifikat SSL untuk environment Testing/UAT dan Production disediakan {k['singkatan']}{'' if tim else ' (on-premise)'}. Environment Development dan staging memakai ekosistem Venturo")
    if items:
        bat.append("Perjalanan dinas di luar yang telah dianggarkan pada Rincian Biaya")
    bat += ["Lembur atas permintaan Klien di luar hari dan jam kerja normal, sesuai Tarif Lembur pada bagian Rincian Biaya dan setelah disetujui Klien" if tim and d.get("lembur", True) else
            "Lembur atas permintaan percepatan di luar hari dan jam kerja normal (Sabtu, Minggu, dan hari libur nasional), dengan biaya yang diajukan dan disetujui Klien sebelum pekerjaan dilakukan",
            "Penambahan atau pengurangan orang, perubahan posisi, serta perpanjangan periode dituangkan dalam penawaran atau addendum baru setelah disetujui kedua belah pihak" if tim else
            "Tambahan waktu kerja atau perubahan alokasi tim akibat penambahan fitur, perubahan lingkup, atau perubahan timeline atas permintaan Klien akan dituangkan dalam penawaran atau addendum baru setelah disetujui kedua belah pihak"]
    h += ('<div class="keep">\n<h2><i>4</i>Batasan dan Pengecualian</h2>\n<p style="margin:0 0 2mm">Harga yang tercantum belum termasuk biaya-biaya tambahan yang akan diajukan terlebih dahulu dan hanya berlaku setelah mendapatkan persetujuan dari Klien, yang meliputi antara lain:</p>\n<ul>\n'
          + "".join(f"  <li>{e(b)}</li>\n" for b in bat) + "</ul>\n</div>\n")
    # 5. Persetujuan
    cb = '<span style="display:inline-block;width:3.6mm;height:3.6mm;border:1px solid var(--ink);border-radius:.6mm;vertical-align:-.6mm;margin-right:2mm"></span>'
    opt = (f'<div class="opt" style="border:1px solid var(--border);border-radius:3mm;padding:3mm 4mm;margin:0 0 4mm"><div style="font-weight:600;margin-bottom:1.5mm">Pilihan Layanan Berlangganan Bulanan (centang salah satu):</div>'
           f'<div style="display:grid;grid-template-columns:118mm auto"><span>{cb}Venturo Cloud {e(vc["paket_singkat"])} {rp(vc["harga"])}/bulan mulai {e(vc["mulai_panjang"])}</span><span>{cb}Server disediakan Klien</span></div></div>\n' if vc else "")
    if ml:
        opt += (f'<div class="opt" style="border:1px solid var(--border);border-radius:3mm;padding:3mm 4mm;margin:0 0 4mm"><div style="font-weight:600;margin-bottom:1.5mm">Pilihan Layanan Lanjutan (centang salah satu):</div>'
                f'<div style="display:grid;grid-template-columns:118mm auto"><span>{cb}Paket Maintenance {ml["jam"]} jam/hari {rp(ml["harga"])}/bulan mulai {ml["mulai"]}</span><span>{cb}Tanpa Paket Maintenance</span></div></div>\n')
    ttd_n = k.get("ttd_nama"); ttd_j = k.get("ttd_jabatan")
    td = lambda v: f"<td><b>{e(v)}</b></td>" if v else '<td class="blank"></td>'
    h += f'''<div class="sign">
  <h2 style="margin-top:8mm"><i>5</i>Persetujuan</h2>
  <p class="agree">Dengan menandatangani dokumen ini, kedua belah pihak menyatakan bahwa mereka telah membaca, memahami, dan menyetujui seluruh syarat dan ketentuan yang tercantum dalam dokumen ini, yang merupakan bagian tidak terpisahkan dari dokumen Service Agreement Venturo.</p>
{opt}<p class="place">Ditandatangani di Malang, pada tanggal ____________________ {tahun}.</p>
  <div class="sg">
    <div class="sbox"><div class="party">Penyedia Layanan</div><div class="co">PT Venturo Pro Indonesia</div>
      <div class="area"><img class="ttd" src="ttd.png" alt=""></div>
      <table class="f"><tr><td>Nama</td><td><b>Yulianto Frandi</b></td></tr><tr><td>Jabatan</td><td>CEO</td></tr><tr><td>Tanggal</td><td>{e(d["tanggal"])}</td></tr></table></div>
    <div class="sbox"><div class="party">Klien</div><div class="co">{e(k["instansi"])}</div>
      <div class="area"><span class="stamp">Tanda tangan &amp; stempel</span></div>
      <table class="f"><tr><td>Nama</td>{td(ttd_n)}</tr><tr><td>Jabatan</td>{td(ttd_j)}</tr><tr><td>Tanggal</td><td class="blank"></td></tr></table></div>
  </div>
</div>'''
    return dokumen(d["file"], h), total_akhir


# ---------- Diagram alur sistem (Lampiran bagian 1; sama dengan proposal-managed) ----------
WARNA = dict(teal="#259ead", t7="#1b7a86", t8="#176a74", t50="#eaf6f7", ink="#1f2a2e", muted="#58585a",
             border="#c9d8da", s2="#f4f7f6", amber="#b8741a", amber_bg="#fdf5ea", amber_bd="#e2b46c")


def bungkus(teks, maks):
    """Pecah teks menjadi baris ≤ maks karakter (per kata)."""
    baris, cur = [], ""
    for w in str(teks).split():
        if cur and len(cur) + 1 + len(w) > maks:
            baris.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    return baris + ([cur] if cur else [])


def alur_svg(a):
    """SVG alur sistem: lajur (kolom) per aktor/sistem, langkah bernomor berurutan dengan panah,
    lajur eksternal bergaris putus oranye, sumber data di bawah, dan catatan gelap di akhir."""
    C = WARNA; W = 1000; GAP = 14; PAD = 16; HEAD = 54; ROWGAP = 34
    lajur = a["lajur"]; ids = [l["id"] for l in lajur]
    assert 2 <= len(lajur) <= 4, "alur: 2–4 lajur"
    bobot = [l.get("lebar", 0.8 if l.get("eksternal") else 1) for l in lajur]
    tot = sum(bobot); lebar_total = W - GAP * (len(lajur) - 1)
    x0, xs = 0, []
    for b in bobot:
        w = lebar_total * b / tot; xs.append((x0, w)); x0 += w + GAP
    langkah = a["langkah"]
    # baris: default berurutan; `"baris_sama": true` → satu baris dengan langkah sebelumnya
    r = -1
    for i, st in enumerate(langkah):
        assert st["lajur"] in ids, f"alur: lajur tidak dikenal '{st['lajur']}'"
        r = r if (st.get("baris_sama") and i) else r + 1
        st["_r"] = r
    nrow = r + 1
    # ukuran kotak per baris
    def isi(st):
        x, w = xs[ids.index(st["lajur"])]
        bw = w - 2 * PAD
        jt = bungkus(f'{st["_no"]}. {st["judul"]}', int(bw / 9.2))
        kt = bungkus(st.get("ket", ""), int(bw / 6.9)) if st.get("ket") else []
        return x + PAD, bw, jt, kt
    for i, st in enumerate(langkah):
        st["_no"] = i + 1
        st["_x"], st["_w"], st["_jt"], st["_kt"] = isi(st)
    tinggi = [0] * nrow
    for st in langkah:
        tinggi[st["_r"]] = max(tinggi[st["_r"]], 20 + 20 * len(st["_jt"]) + 16 * len(st["_kt"]) + 8)
    ytop = [HEAD + 8]
    for rr in range(1, nrow):
        ytop.append(ytop[-1] + tinggi[rr - 1] + ROWGAP)
    lane_bot = ytop[-1] + tinggi[-1] + 16
    o = []
    # lajur
    for (x, w), l in zip(xs, lajur):
        if l.get("eksternal"):
            o.append(f'<rect x="{x:.0f}" y="0" width="{w:.0f}" height="{lane_bot}" rx="14" fill="{C["amber_bg"]}" stroke="{C["amber_bd"]}" stroke-dasharray="7 6" stroke-width="1.5"/>')
            hc, sc = C["amber"], C["amber"]
        else:
            o.append(f'<rect x="{x:.0f}" y="0" width="{w:.0f}" height="{lane_bot}" rx="14" fill="{C["t50"] if l.get("sistem") else C["s2"]}"/>')
            hc, sc = C["t7"], C["muted"]
        cx = x + w / 2
        o.append(f'<text x="{cx:.0f}" y="25" text-anchor="middle" font-size="14" font-weight="700" letter-spacing="2" fill="{hc}">{e(l["nama"]).upper()}</text>')
        if l.get("ket"):
            o.append(f'<text x="{cx:.0f}" y="43" text-anchor="middle" font-size="11.5" fill="{sc}">{e(l["ket"])}</text>')
    # panah antar langkah berurutan
    def kotak(st):
        y = ytop[st["_r"]]; return st["_x"], y, st["_w"], tinggi[st["_r"]]
    def bebas(lj, r1, r2):  # tidak ada kotak di lajur lj pada baris di antara r1 dan r2 (eksklusif)
        return not any(s["lajur"] == lj and min(r1, r2) < s["_r"] < max(r1, r2) for s in langkah)
    def panah(d_, warna, putus=False, label=None, lx=0, ly=0):
        da = ' stroke-dasharray="6 5"' if putus else ""
        mk = "aa" if warna == C["amber"] else "at"
        o.append(f'<path d="{d_}" fill="none" stroke="{warna}" stroke-width="2.2"{da} marker-end="url(#{mk})"/>')
        if label:
            o.append(f'<text x="{lx:.0f}" y="{ly:.0f}" font-size="11.5" fill="{C["t7"]}">{e(label)}</text>')
    for a_, b_ in zip(langkah, langkah[1:]):
        ax, ay, aw, ah = kotak(a_); bx, by, bw, bh = kotak(b_)
        eks = any(l["id"] in (a_["lajur"], b_["lajur"]) and l.get("eksternal") for l in lajur)
        warna = C["amber"] if eks else C["t7"]; lab = b_.get("label")
        if a_["_r"] == b_["_r"]:
            y = ay + ah / 2
            celah = abs(bx - (ax + aw)) if bx > ax else abs(ax - (bx + bw))
            lab = lab if lab and len(lab) * 6.6 < celah - 6 else None
            if bx > ax:
                panah(f"M{ax + aw:.0f},{y:.0f} H{bx - 2:.0f}", warna, label=lab, lx=ax + aw + 3, ly=y - 7)
            else:
                panah(f"M{ax:.0f},{y:.0f} H{bx + bw + 2:.0f}", warna, label=lab, lx=bx + bw + 3, ly=y - 7)
        elif a_["lajur"] == b_["lajur"]:
            cx = ax + aw / 2
            panah(f"M{cx:.0f},{ay + ah:.0f} V{by - 2:.0f}", warna, label=lab, lx=cx + 8, ly=(ay + ah + by) / 2 + 4)
        else:
            sx = ax + aw / 2; tx = bx + bw / 2
            naik = b_["_r"] < a_["_r"]
            if naik:   # kembali ke atas: keluar dari sisi kotak, naik di celah lajur
                sisi = ax if tx < sx else ax + aw
                gx = sisi - PAD / 2 - GAP / 2 if tx < sx else sisi + PAD / 2 + GAP / 2
                ty = by + bh / 2
                ex = bx + bw + 4 if tx < sx else bx - 4
                panah(f"M{sisi:.0f},{ay + ah / 2:.0f} H{gx:.0f} V{ty:.0f} H{ex:.0f}", warna, putus=True, label=lab, lx=gx + 6, ly=(ay + ty) / 2)
            else:
                ya = ay + ah + ROWGAP / 2; yb = by - ROWGAP / 2
                yt = ya if bebas(b_["lajur"], a_["_r"], b_["_r"]) or not bebas(a_["lajur"], a_["_r"], b_["_r"]) else yb
                panah(f"M{sx:.0f},{ay + ah:.0f} V{yt:.0f} H{tx:.0f} V{by - 2:.0f}", warna, label=lab, lx=min(sx, tx) + 8, ly=yt - 6)
    # kotak langkah
    for st in langkah:
        x, y, w, h = kotak(st)
        eks = next(l for l in lajur if l["id"] == st["lajur"]).get("eksternal")
        if st.get("utama"):
            fill, bd, tc, kc = C["teal"], C["teal"], "#fff", "#eafafc"
        else:
            fill, bd, tc, kc = "#fff", (C["amber_bd"] if eks else C["teal"]), C["ink"], C["muted"]
        o.append(f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}" rx="10" fill="{fill}" stroke="{bd}" stroke-width="2"/>')
        isi_h = 20 * len(st["_jt"]) + 16 * len(st["_kt"])
        yy = y + (h - isi_h) / 2 + 14
        for t in st["_jt"]:
            o.append(f'<text x="{x + w / 2:.0f}" y="{yy:.0f}" text-anchor="middle" font-size="15" font-weight="700" fill="{tc}">{e(t)}</text>'); yy += 20
        yy += 2
        for t in st["_kt"]:
            o.append(f'<text x="{x + w / 2:.0f}" y="{yy:.0f}" text-anchor="middle" font-size="12" fill="{kc}">{e(t)}</text>'); yy += 16
    H = lane_bot
    # sumber data
    sumber = a.get("sumber") or []
    if sumber:
        y0 = H + 14; bh = 62; n = len(sumber)
        o.append(f'<rect x="0" y="{y0}" width="{W}" height="{bh + 28}" rx="14" fill="{C["s2"]}" stroke="#a9b5b7" stroke-dasharray="6 5" stroke-width="1.3"/>')
        o.append(f'<text x="22" y="{y0 + 30}" font-size="13" font-weight="700" letter-spacing="2" fill="{C["muted"]}">{e(a.get("sumber_judul", "Sumber data")).upper()}</text>')
        bw = min(300, (W - 200 - 24 * (n - 1)) / n); gx = 190 + ((W - 210) - (bw * n + 24 * (n - 1))) / 2
        for i, sb in enumerate(sumber):
            x = gx + i * (bw + 24); y = y0 + 14
            o.append(f'<rect x="{x:.0f}" y="{y}" width="{bw:.0f}" height="{bh}" rx="10" fill="#fff" stroke="#6b7072" stroke-width="1.8"/>')
            o.append(f'<text x="{x + bw / 2:.0f}" y="{y + 26}" text-anchor="middle" font-size="14" font-weight="700" fill="{C["ink"]}">{e(sb["nama"])}</text>')
            if sb.get("ket"):
                o.append(f'<text x="{x + bw / 2:.0f}" y="{y + 46}" text-anchor="middle" font-size="12" fill="{C["muted"]}">{e(sb["ket"])}</text>')
        H = y0 + bh + 28
    # catatan
    if a.get("catatan"):
        bar = bungkus(a["catatan"], 128); y0 = H + 14
        blok = 19 * (len(bar) - 1) + 13          # tinggi teks: jarak baris + tinggi huruf (font 13)
        hh = blok + 2 * 16                        # padding atas = bawah
        o.append(f'<rect x="0" y="{y0}" width="{W}" height="{hh}" rx="12" fill="{C["ink"]}"/>')
        for i, t in enumerate(bar):               # baseline = atas blok + tinggi huruf kapital (≈ 0,72 × 13)
            o.append(f'<text x="24" y="{y0 + 16 + 9.5 + 19 * i:.1f}" font-size="13" fill="#fff">{e(t)}</text>')
        H = y0 + hh
    defs = "<defs>" + "".join(f'<marker id="{i}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="4.2" markerHeight="4.2" markerUnits="strokeWidth" orient="auto">'
                              f'<path d="M0,0 L10,5 L0,10 z" fill="{c}"/></marker>' for i, c in (("at", C["t7"]), ("aa", C["amber"]))) + "</defs>"
    # tinggi maks agar muat di halaman 1 setelah hero; alur panjang diperkecil proporsional
    return (f'<svg viewBox="-2 -2 {W + 4} {H + 4}" width="100%" style="display:block;max-height:{a.get("tinggi_maks_mm", 148)}mm" xmlns="http://www.w3.org/2000/svg" font-family="M, sans-serif">'
            + defs + "".join(o) + "</svg>")


def gantt(rencana):
    """Diagram batang timeline: satu baris per fase, kolom per bulan (satuan ¼ bulan)."""
    b0 = min(f["s0"] for f in rencana) // 4; b1 = max(f["s1"] for f in rencana) // 4; n = b1 - b0 + 1
    kol = "".join(f'<div style="text-align:center;border-left:.2mm solid var(--border)">{BULAN[b % 12]}{" " + str(b // 12) if b == b0 or b % 12 == 0 else ""}</div>' for b in range(b0, b1 + 1))
    garis_b = "".join('<div style="border-left:.2mm solid var(--border)"></div>' for _ in range(n))
    out = f'<div style="display:grid;grid-template-columns:58mm 1fr;font-size:8pt;color:var(--muted);font-weight:600;padding-bottom:1mm;border-bottom:.3mm solid var(--border)"><div>Fase</div><div style="display:grid;grid-template-columns:repeat({n},1fr)">{kol}</div></div>'
    for f in rencana:
        kiri = (f["s0"] - b0 * 4) / (n * 4) * 100; lebar = (f["s1"] - f["s0"] + 1) / (n * 4) * 100
        out += (f'<div style="display:grid;grid-template-columns:58mm 1fr;font-size:8.4pt;align-items:center;border-bottom:.2mm solid var(--border)"><div style="padding:1.6mm 2mm 1.6mm 0"><span class="ph">{f["no"]}</span> · {e(f["nama"])}</div>'
                f'<div style="position:relative;height:100%;min-height:7.5mm"><div style="position:absolute;inset:0;display:grid;grid-template-columns:repeat({n},1fr)">{garis_b}</div>'
                f'<div style="position:absolute;top:50%;transform:translateY(-50%);left:{kiri:.3f}%;width:{lebar:.3f}%;height:4mm;border-radius:1mm;background:var(--teal)"></div></div></div>')
    return f'<div class="keep" style="margin:0 0 4mm">{out}</div>'


def lampiran_timeline(d):
    """Lampiran Timeline Pengerjaan (format tim, opsional): Alur Sistem, timeline & lingkup per fase, fitur per fase."""
    rencana, al = d["rencana"], d["alur"]
    h = hero(d, "Lampiran Penawaran Layanan", "Timeline Pengerjaan", "Lampiran")
    h += ('  <p class="intro">Lampiran ini menggambarkan alur sistem yang akan dibangun serta fase pengerjaannya. '
          'Biaya, jumlah orang, dan periode tim mengikuti Penawaran Layanan.</p>\n</section>\n')
    h += (f'<div class="keep"><h2><i>1</i>{e(al.get("judul", "Alur Sistem"))}</h2>\n'
          + (f'<p style="margin:0 0 3mm;color:var(--muted)">{e(al["pengantar"])}</p>\n' if al.get("pengantar") else "")
          + alur_svg(al) + "</div>\n")
    rows = "".join(
        f'<tr><td><span class="ph">Fase {f["no"]}</span> · <b>{e(f["nama"])}</b><ul class="sc">'
        + "".join(f"<li>{e(x)}</li>" for x in f["lingkup"])
        + f'</ul></td><td style="white-space:nowrap">{per_f(f)}<br><span style="color:var(--subtle);font-size:8pt">{dur_f(f)}</span></td></tr>' for f in rencana)
    h += f'''<h2 style="break-before:page"><i>2</i>Lingkup Pekerjaan &amp; Timeline</h2>
{gantt(rencana)}
<table class="tim" style="break-inside:auto">
  <thead><tr><th>Fase &amp; Lingkup Pekerjaan</th><th>Timeline</th></tr></thead>
  <tbody>{rows}</tbody>
</table>
'''
    no = 3
    if any(f.get("fitur") for f in rencana):
        h += f'<h2><i>{no}</i>Fitur per Fase</h2>\n' + (f'<p style="margin:0 0 2mm;color:var(--muted)">{e(d["catatan_kode"])}</p>\n' if d.get("catatan_kode") else "")
        no += 1
        for f in rencana:
            if not f.get("fitur"): continue
            fr = "".join(f'<tr><td style="white-space:nowrap"><b>{e(k)}</b></td><td><b>{e(j)}</b><span class="d">{e(x)}</span></td></tr>' for k, j, x in f["fitur"])
            h += (f'<div style="margin-bottom:4mm"><h3 style="font-size:10.5pt;margin:4mm 0 1mm;break-after:avoid"><span class="ph">Fase {f["no"]}</span> · {e(f["nama"])}</h3>\n'
                  f'<table class="sm" style="break-inside:auto"><thead><tr><th style="width:16mm">Kode</th><th>Fitur / Pekerjaan</th></tr></thead><tbody>{fr}</tbody></table></div>\n')
    li = ["Timeline disusun berdasarkan jumlah orang dan periode tim pada Penawaran Layanan. Perubahan jumlah orang atau lingkup dapat mengubah timeline.",
          "Urutan pekerjaan dapat disesuaikan dengan prioritas Klien selama jumlah orang dan periode tim tetap."] + d.get("asumsi", [])
    h += f'<div class="keep">\n<h2><i>{no}</i>Asumsi &amp; Catatan</h2>\n<ul>\n' + "".join(f"  <li>{e(x)}</li>\n" for x in li) + "</ul>\n</div>"
    return dokumen(d["file"] + "-Lampiran-Timeline-Pengerjaan", h)


def komponen_biaya(d):
    """Tabel Komponen Biaya per Orang + kotak You Don't Need to Manage (Penawaran format tim, Lampiran format fase)."""
    pos = d["posisi"]
    grup = [g for g in ("S", "I") if d.get("tampilkan_semua_tarif", True) or any(GRUP[p["level"]] == g for p in pos)]
    nama_g = {"S": ("Senior Level", "Senior Engineer · AI Engineer · DevOps"), "I": ("Intermediate Level", "Intermediate Engineer · UI/UX · BA · QA")}
    th1 = "".join(f'<th class="c" colspan="2" style="white-space:nowrap;font-size:8pt;vertical-align:bottom;padding-bottom:1.2mm"><span style="display:block;font-weight:500;letter-spacing:.06em;text-transform:uppercase;font-size:7.5pt">{nama_g[g][0]}</span>{nama_g[g][1]}</th>' for g in grup)
    DESK = {"Engineering Kick-off": "Rekrutmen, onboarding, setup &amp; garansi", "Development Squad": "Engineer dedicated untuk proyek Anda",
            "Technical Lead": "Review teknis &amp; arahan arsitektur", "Engineering Management": "Kontinuitas layanan &amp; kualitas delivery",
            "Project Enablement Fee": "Kapasitas cadangan &amp; fleksibilitas kontrak"}
    nm = lambda n: f'<b>{n}</b>' + (f'<span class="d" style="white-space:nowrap;font-size:7.6pt">{DESK[n]}</span>' if n in DESK else "")
    seksi = lambda t: f'<tr class="sub"><td style="text-align:left;color:var(--t7);font-weight:700;letter-spacing:.06em;text-transform:uppercase;font-size:7.8pt">{t}</td>{kos}</tr>'
    th2 = "".join('<th class="r" style="padding-top:1.2mm">Long Term</th><th class="r" style="padding-top:1.2mm">Short Term</th>' for g in grup)
    kos = "<td></td>" * (2 * len(grup))
    TOT = "font-size:9.5pt;font-weight:800;color:var(--ink);border-radius:0"
    def baris(n, f):
        return f"<tr><td>{nm(n)}</td>" + "".join(f(g) for g in grup) + "</tr>"
    rows = (seksi("Sekali bayar")
            + baris("Engineering Kick-off", lambda g: f'<td class="r">{rp(KICKOFF[g])}</td><td class="r z">–</td>')
            + seksi("Biaya bulanan")
            + "".join(baris(n, lambda g, s=s, i=i: f'<td class="r">{rp(s if g == "S" else i)}</td>' * 2) for n, s, i in KOMPONEN)
            + baris("Project Enablement Fee", lambda g: f'<td class="r z">–</td><td class="r">{rp(ENABLEMENT[g])}</td>')
            + '<tr class="grand"><td>Total per Talent / Bulan</td>' + "".join(f'<td class="r" style="{TOT}">{rp(TARIF[(g, "Long Term")])}</td><td class="r" style="{TOT}">{rp(TARIF[(g, "Short Term")])}</td>' for g in grup) + "</tr>")
    return f'''<p style="margin:0 0 2mm;color:var(--muted)">Harga per talent, sudah termasuk seluruh biaya ketenagakerjaan. Long Term lebih hemat, Short Term lebih fleksibel.</p>
<style>
.rate thead tr:first-child th:not(:first-child),.rate thead tr:nth-child(2) th:nth-child(odd){{border-left:.3mm solid rgba(255,255,255,.45)}}
.rate thead tr:nth-child(2) th{{border-top:.3mm solid rgba(255,255,255,.45)}}
.rate tbody td:first-child{{border-left:.3mm solid var(--border)}}.rate tbody td:last-child{{border-right:.3mm solid var(--border)}}
.rate tbody td:nth-child(2),.rate tbody td:nth-child(4){{border-left:.3mm solid var(--border)}}
</style>
<table class="rate" style="table-layout:fixed;width:100%"><colgroup><col style="width:{196 - 32 * 2 * len(grup)}mm">{"<col style='width:32mm'>" * (2 * len(grup))}</colgroup>
  <thead><tr><th rowspan="2">Komponen<span style="display:block;font-weight:400;font-style:italic;font-size:6.3pt;line-height:1.35;opacity:.85;margin-top:.8mm">Long Term untuk kontrak minimal 2 bulan, makin hemat seiring durasi.</span></th>{th1}</tr><tr>{th2}</tr></thead>
  <tbody>{rows}</tbody>
</table>
<div class="svc" style="background:var(--t50);margin-top:3mm"><h3>You Don’t Need to Manage <small>Sudah termasuk dalam tarif, dikelola Venturo</small></h3>
<div style="display:grid;grid-template-columns:repeat(3,max-content);justify-content:space-between;gap:.8mm 6mm;font-size:8.5pt;white-space:nowrap">
<span>✓ Basic Salary &amp; THR</span><span>✓ BPJS Health &amp; Employment</span><span>✓ Income Tax (PPh 21) &amp; PKWT Compensation</span>
<span>✓ Benefits &amp; Allowances</span><span>✓ Employee Engagement Program</span><span>✓ Talent Development &amp; Performance Management</span></div></div>
'''


def lampiran(d, fase):
    pos = d["posisi"]
    h = hero(d, "Lampiran Penawaran Layanan", "Rincian Biaya &amp; Rencana Kerja", "Lampiran")
    h += f'  <p class="intro">Lampiran ini menggambarkan alur sistem yang akan dibangun, lalu merinci komponen biaya setiap posisi, alokasi tim pada setiap fase, serta fitur dan pekerjaan yang ditargetkan pada setiap fase{e(d.get("lampiran_intro_tambahan", ""))}.</p>\n</section>\n'
    al = d["alur"]
    h += (f'<div class="keep"><h2><i>1</i>{e(al.get("judul", "Alur Sistem"))}</h2>\n'
          + (f'<p style="margin:0 0 3mm;color:var(--muted)">{e(al["pengantar"])}</p>\n' if al.get("pengantar") else "")
          + alur_svg(al) + "</div>\n")
    h += f'''<h2 style="break-before:page;margin-top:2mm"><i>2</i>Komponen Biaya per Orang</h2>
{komponen_biaya(d)}{SATUAN}
'''
    mj = [f["maintenance_jam"] for f in fase if f.get("maintenance_jam")]
    if mj:
        sel_td = lambda j: ' style="background:var(--t50);font-weight:700"' if j in mj else ""
        kol = lambda js: "".join(f'<td class="c"{sel_td(j)}>{"Full-time " if j == 8 else ""}{j} jam/hari</td><td class="r"{sel_td(j)}>{rp(MAINTENANCE[j])}</td>' for j in js)
        prow = "".join(f"<tr>{kol([j, j + 4])}</tr>" for j in (1, 2, 3, 4))
        h += f'''<div class="keep">
<h3 style="font-size:10.5pt;margin:5mm 0 1mm">Paket Maintenance <small style="font-weight:500;color:var(--subtle);font-size:8.5pt;margin-left:2mm">Senior Engineer standby setelah go-live, biaya per bulan</small></h3>
<p style="margin:0 0 2mm;color:var(--muted)">Kuota jam diakumulasi per bulan. Pekerjaan berat boleh melebihi jatah harian, asal total kuota bulanan tidak terlampaui. 1–4 jam/hari untuk aplikasi yang sudah stabil; 5–8 jam/hari untuk aplikasi yang masih aktif dikembangkan. Paket yang ditawarkan ditandai.</p>
<table class="sm"><thead><tr><th class="c">Aplikasi Sudah Stabil</th><th class="r">Biaya / Bulan</th><th class="c">Aplikasi Aktif Dikembangkan</th><th class="r">Biaya / Bulan</th></tr></thead>
<tbody>{prow}</tbody></table>
</div>
'''
    kom = "".join(f'<tr><td>{e(p["nama"])}</td><td>{LABEL_LEVEL[p["level"]]} · {p["skema"]}</td><td class="c">{frac(p["maks"])}</td><td>{e(p["peran"])}</td></tr>' for p in pos)
    h += f'''<h2><i>3</i>Komposisi Tim &amp; Peran</h2>
<table style="break-inside:auto">
  <thead><tr><th>Posisi</th><th>Level &amp; Skema</th><th class="c">Alokasi Maks.</th><th>Peran</th></tr></thead>
  <tbody>{kom}</tbody>
</table>
'''
    fh = "".join(f'<th class="c">F{f["no"]}</th>' for f in fase)
    mat = "".join(f'<tr><td>{e(p["nama"])}</td>' + "".join(
        f'<td class="c">{frac(f["alokasi"].get(p["id"], 0))}</td>' if f["alokasi"].get(p["id"], 0) else '<td class="c z">–</td>' for f in fase) + "</tr>" for p in pos)
    if any(f.get("maintenance_jam") for f in fase):
        mat += '<tr><td>Senior Engineer – Paket Maintenance (jam/hari)</td>' + "".join(
            f'<td class="c">{f["maintenance_jam"]} jam</td>' if f.get("maintenance_jam") else '<td class="c z">–</td>' for f in fase) + "</tr>"
    mat += '<tr class="sub"><td style="text-align:left">Durasi (bulan)</td>' + "".join(f'<td class="c">{frac(f["bulan"])}</td>' for f in fase) + "</tr>"
    mat += '<tr class="grand"><td>Total Tim (orang)</td>' + "".join(
        f'<td class="c">{f["maintenance_jam"]} jam</td>' if f.get("maintenance_jam") else f'<td class="c">{frac(f["orang"])}</td>' for f in fase) + "</tr>"
    leg = " · ".join(f'F{f["no"]} {e(f.get("singkat", f["nama"]))}' for f in fase)
    h += f'''<div class="keep">
<h2><i>4</i>Alokasi Tim per Fase</h2>
<table class="sm">
  <thead><tr><th>Posisi (orang)</th>{fh}</tr></thead>
  <tbody>{mat}</tbody>
</table>
<p class="note" style="color:var(--muted);font-size:8pt">{leg}.</p>
</div>
'''
    pb = d.get("rencana_halaman_baru", len(pos) >= 6 or len(fase) >= 7)
    h += f'<h2 style="{"break-before:page" if pb else "break-after:avoid"}"><i>5</i>Rencana Kerja &amp; Fitur per Fase</h2>\n<p style="margin:0 0 2mm;color:var(--muted)">{e(d.get("catatan_kode", "Kode F dan NF mengikuti dokumen kebutuhan Klien; LP merujuk butir Lingkup Pekerjaan."))}</p>\n'
    for f in fase:
        rows = "".join(f'<tr><td style="white-space:nowrap"><b>{e(k)}</b></td><td><b>{e(j)}</b><span class="d">{e(r)}</span></td></tr>' for k, j, r in f.get("fitur", []))
        h += (f'<div style="margin-bottom:4mm"><h3 style="font-size:10.5pt;margin:4mm 0 1mm;break-after:avoid"><span class="ph">Fase {f["no"]}</span> · {e(f["nama"])} '
              f'<small style="font-weight:500;color:var(--subtle);font-size:8.5pt;margin-left:2mm">{per_f(f)} · {dur_f(f)} · {tim_f(f)}</small></h3>\n'
              f'<table class="sm" style="break-inside:auto"><thead><tr><th style="width:16mm">Kode</th><th>Fitur / Pekerjaan</th></tr></thead><tbody>{rows}</tbody></table></div>\n')
    st = [p for p in pos if p["skema"] == "Short Term"]
    st_txt = "; ".join(f'{e(p["nama"])} ({frac(p["rentang"])} bulan)' for p in st)
    h += f'''<div class="keep">
<h2><i>6</i>Asumsi &amp; Catatan</h2>
<ul>
  <li>Komposisi dan alokasi tim disusun dari kebutuhan pada dokumen Klien dan dapat disesuaikan bersama sebelum penandatanganan.</li>
{"  <li>Engineering Kick-off ditagih sekali untuk setiap posisi Long Term sesuai alokasi tertingginya (mis. alokasi tertinggi ½ orang = ½ × tarif Kick-off).</li>" + chr(10) if any(p["kickoff"] for p in pos) else ""}{f"  <li>Posisi Short Term: {st_txt}.</li>" + chr(10) if st else ""}  <li>Urutan fitur dapat disesuaikan dengan prioritas Klien selama total alokasi tim pada fase tersebut tetap.</li>
{"  <li>Paket Maintenance: kuota jam Senior Engineer diakumulasi per bulan; pekerjaan berat boleh melebihi jatah harian, asal total kuota bulanan tidak terlampaui.</li>" + chr(10) if any(f.get("maintenance_jam") for f in fase) else ""}{"".join(f"  <li>{e(x)}</li>{chr(10)}" for x in d.get("asumsi", []))}</ul>
</div>'''
    return dokumen(d["file"] + "-Lampiran-Rincian-Biaya", h)


def sla(d):
    k = d["klien"]; vc = d.get("venturo_cloud")
    s = open(os.path.join(ASSETS, "sa-dedicated.html")).read()
    blank = "______________________"
    td = lambda v: f"<td><b>{e(v)}</b></td>" if v else '<td class="blank"></td>'
    isi = {"FILE": d["file"], "NOMOR": e(d["nomor"]), "TANGGAL": e(d["tanggal"]), "KLIEN": e(k["instansi"]),
           "ALAMAT": garis(k.get("alamat")), "TAHUN": d["tanggal"].split()[-1],
           "TTD_NAMA": e(k.get("ttd_nama") or blank), "TTD_JABATAN": e(k.get("ttd_jabatan") or blank),
           "TTD_NAMA_TD": td(k.get("ttd_nama")), "TTD_JABATAN_TD": td(k.get("ttd_jabatan")),
           "PRODUCTION_VC": ", atau melalui layanan Venturo Cloud apabila dipilih Klien pada Penawaran Layanan." if vc else ".",
           "TERMINASI_VC": "<li>Penghentian Venturo Cloud mengikuti ketentuan pemberitahuan 30 (tiga puluh) hari sebagaimana diatur dalam Penawaran Layanan.</li>" if vc else ""}
    for kk, v in isi.items():
        assert "{{" + kk + "}}" in s, kk
        s = s.replace("{{" + kk + "}}", v)
    assert "{{" not in s, re.findall(r"\{\{\w+\}\}", s)
    if mode_tim(d):  # Pasal 3: dasar kerja sama = posisi, jumlah orang, dan periode kerja
        for a, b in ((", dan fase pengerjaan. Komposisi dan alokasi tim per fase, rencana fitur, periode kerja,", ", jumlah orang, dan periode kerja. Komposisi tim, periode kerja,"),
                     (" beserta Lampiran Rincian Biaya &amp; Rencana Kerja (", (" beserta Lampiran Timeline Pengerjaan (" if d["rencana"] else " ("))):
            assert a in s, a; s = s.replace(a, b)
    if not any(p.get("kickoff") for p in d["posisi"]):  # tanpa Kick-off: hilangkan rujukannya
        ko = ", termasuk Engineering Kick-off,"
        assert ko in s; s = s.replace(ko, "")
    return s


def banding(p, fase):
    """Perbandingan total satu posisi di kedua skema (termasuk Kick-off) bila skemanya dipaksa."""
    g = GRUP[p["level"]]; ob = sum(f["alokasi"].get(p["id"], 0) * f["bulan"] for f in fase)
    tot = {sk: TARIF[(g, sk)] * ob + (KICKOFF[g] * p["maks"] if sk == "Long Term" else 0) for sk in ("Long Term", "Short Term")}
    lain = "Short Term" if p["skema"] == "Long Term" else "Long Term"
    return f"{p['nama']}: {p['skema']} (dipaksa) {rp(tot[p['skema']])} vs {lain} {rp(tot[lain])} (termasuk Kick-off)"


def main():
    data, out = sys.argv[1], sys.argv[2]
    d = json.load(open(data))
    assert mode_tim(d) or d.get("alur", {}).get("langkah"), "isi `alur` (lajur + langkah) untuk diagram Alur Sistem di Lampiran"
    os.makedirs(out, exist_ok=True)
    fase, kick, items, travel, termin, total = hitung(d)
    p, total_akhir = penawaran(d, fase, kick, items, travel, termin, total)
    l = lampiran(d, fase) if not mode_tim(d) else lampiran_timeline(d) if d["rencana"] else None; s = sla(d)
    if l is None and os.path.exists(os.path.join(out, "lampiran.html")): os.remove(os.path.join(out, "lampiran.html"))
    for nama, isi in (("penawaran.html", p), ("lampiran.html", l), ("sla.html", s)):
        if isi is None: continue
        for sisa in d.get("cek_tidak_boleh_ada", []):
            assert sisa not in isi, f"sisa teks '{sisa}' di {nama}"
        assert "PPN tidak ditagihkan" not in isi
        open(os.path.join(out, nama), "w").write(isi)
    for a in ("logo.png", "bg_flat.jpg", "ttd.png", "paraf.png"):
        shutil.copy2(os.path.join(ASSETS, a), out)
    if not os.path.isdir(os.path.join(out, "fonts")):
        shutil.copytree(os.path.join(ASSETS, "fonts"), os.path.join(out, "fonts"))
    print(json.dumps({"nomor": d["nomor"], "kickoff": rp(kick), "tim": rp(sum(f["biaya"] for f in fase)),
                      "perjalanan_dinas": rp(travel), "total_investasi": rp(total_akhir),
                      "posisi": [f"{p['nama']}: {frac(p['maks'])} orang × {frac(p['rentang'])} bulan · {p['skema']}" for p in d["posisi"]],
                      "lampiran": ("Timeline Pengerjaan" if d["rencana"] else "tidak ada (tanpa brief)") if mode_tim(d) else "Rincian Biaya & Rencana Kerja",
                      "maintenance_opsi": d.get("maintenance_opsi"),
                      "lembur_per_jam": {p["nama"]: [rp(tarif_lembur(p["tarif"], k)) for k in (1.5, 2)] for p in d["posisi"]} if mode_tim(d) and d.get("lembur", True) else None,
                      "fase": [] if mode_tim(d) else [f"F{f['no']} {f['nama']}: {periode(f['s0'], f['s1'])} · {tim_f(f)} · {rp(f['biaya'])}" for f in fase],
                      "short_term": [f"{p['nama']} ({frac(p['rentang'])} bln)" for p in d["posisi"] if p["skema"] == "Short Term"],
                      "termin": len(termin),
                      "skema_dipaksa": [banding(p, fase) for p in d["posisi"] if p["dipaksa"]]}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
