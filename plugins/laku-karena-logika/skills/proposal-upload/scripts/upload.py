#!/usr/bin/env python3
"""Unggah PDF penawaran (3 PDF proposal-managed/proposal-dedicated, atau 2 PDF proposal-website/proposal-onsite) ke bucket R2 Cloudflare di proposal.venturo.id.

  python3 upload.py domain [--bucket proposal]
  python3 upload.py info   --pdf <folder dan/atau file PDF ...>
  python3 upload.py unggah --pdf <folder dan/atau file PDF ...> [--bucket proposal] [--domain https://proposal.venturo.id]
  python3 upload.py cek    --url <url1> <url2> <url3>

domain : cek custom domain yang tersambung ke bucket. Kosong = semua link akan 404.
info   : baca teks PDF Penawaran → nama project, tanggal dokumen, tanggal berlaku (+14 hari),
         dan ada/tidaknya diskon di semua PDF set (kata "gratis" tidak dihitung diskon).
unggah : cek domain, lalu unggah set lengkap VEN-<Project>-<Tahun>-<Rev>.pdf, ...-Lampiran-Estimasi.pdf
         (Managed Service, proposal-managed) atau ...-Lampiran-Timeline-Pengerjaan.pdf (Dedicated Team, proposal-dedicated; opsional, format lama: -Lampiran-Rincian-Biaya),
         ...-Service-Agreement.pdf (revisi tertinggi) ke akar bucket dengan nama file apa adanya
         (URL = <domain>/<nama file>) lewat `npx wrangler@4 r2 object put --remote`, pasang robots.txt
         (Disallow: /), hapus objek revisi lama project yang sama, lalu catat di log tetap.
cek    : GET tiap URL: harus 200 dan application/pdf; X-Robots-Tag noindex diperiksa sebagai peringatan.

--pdf menerima satu atau beberapa folder dan/atau file PDF (mis. 3 PDF hasil proposal-managed dari sesi chat
sebelumnya yang tersimpan di lokasi berbeda).
Log unggahan disimpan di lokasi tetap ~/.venturo/proposal-upload.json (ubah dengan env PROPOSAL_UPLOAD_LOG),
karena wrangler tidak bisa menampilkan isi bucket dan revisi lama dikenali dari log ini.
Auth: login wrangler (`npx wrangler@4 login`) atau env CLOUDFLARE_API_TOKEN + CLOUDFLARE_ACCOUNT_ID.
"""
import argparse, datetime, difflib, json, os, re, shutil, subprocess, sys, tempfile, urllib.request

# Kode project semestinya huruf & angka saja; tanda hubung tetap diterima (non-greedy sampai -<Tahun>-<Rev>).
POLA = re.compile(r"^(VEN-([A-Za-z0-9-]+?)-(\d{4})-(\d{3}))(|-Lampiran-Estimasi|-Lampiran-Rincian-Biaya|-Lampiran-Timeline-Pengerjaan|-Service-Agreement-Website|-Service-Agreement-Onsite|-Service-Agreement-Project|-Service-Agreement)\.pdf$")
PERAN = {"": "P", "-Lampiran-Estimasi": "L", "-Lampiran-Rincian-Biaya": "L", "-Lampiran-Timeline-Pengerjaan": "L", "-Service-Agreement": "S",
         "-Service-Agreement-Website": "S", "-Service-Agreement-Onsite": "S",
         "-Service-Agreement-Project": "S"}
NAMA_PERAN = {"P": "Penawaran Layanan", "L": "Lampiran (Estimasi Fitur / Rincian Biaya / Timeline Pengerjaan)", "S": "Service Agreement"}
JENIS = {"": "Penawaran Layanan", "-Lampiran-Estimasi": "Lampiran Estimasi Fitur",
         "-Lampiran-Rincian-Biaya": "Lampiran Rincian Biaya",
         "-Lampiran-Timeline-Pengerjaan": "Lampiran Timeline Pengerjaan",
         "-Service-Agreement": "Service Agreement", "-Service-Agreement-Website": "Service Agreement Paket Website",
         "-Service-Agreement-Onsite": "Service Agreement Onsite Engineer",
         "-Service-Agreement-Project": "Service Agreement Dedicated Project"}
LOG = os.environ.get("PROPOSAL_UPLOAD_LOG", os.path.expanduser("~/.venturo/proposal-upload.json"))
# Teks tiap revisi yang diunggah, untuk merangkum perubahan revisi berikutnya di pesan WA
TEKS = os.environ.get("PROPOSAL_UPLOAD_TEKS", os.path.join(os.path.dirname(LOG), "proposal-teks"))
LOG_LAMA = ".proposal-upload.json"          # lokasi lama (di folder PDF), tetap dibaca untuk migrasi
BULAN = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus",
         "September", "Oktober", "November", "Desember"]
DISKON = re.compile(r"\b(diskon|potongan|discount|promo)\b", re.I)


# ---------- input ----------
def daftar_pdf(paths):
    """Kumpulkan file PDF dari folder dan/atau file yang diberikan → {nama file: path}."""
    hasil = {}
    for p in paths:
        p = os.path.expanduser(p)
        if os.path.isdir(p):
            for f in os.listdir(p):
                if f.lower().endswith(".pdf"):
                    hasil.setdefault(f, os.path.join(p, f))
        elif os.path.isfile(p) and p.lower().endswith(".pdf"):
            hasil[os.path.basename(p)] = p
        else:
            print(f"PERINGATAN: {p} bukan folder atau file PDF — dilewati", file=sys.stderr)
    return hasil


def baca_log(files=()):
    log = json.load(open(LOG)) if os.path.exists(LOG) else {}
    for d in {os.path.dirname(f) for f in files}:                       # migrasi log lama di folder PDF
        if os.path.exists(os.path.join(d, LOG_LAMA)):
            for k, v in json.load(open(os.path.join(d, LOG_LAMA))).items():
                log.setdefault(k, v)
    return log


def tulis_log(log):
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    json.dump(log, open(LOG, "w"), ensure_ascii=False, indent=2)


def susun(a):
    files = daftar_pdf(a.pdf)
    set_ = {}
    for f, path in files.items():
        m = POLA.match(f)
        if m:
            set_.setdefault(m.group(1), {})[PERAN[m.group(5)]] = (m.group(5), path)
    # set Paket Website (proposal-website) dan Onsite Engineer (proposal-onsite) hanya 2 PDF: Penawaran + Service Agreement
    web = lambda v: "S" in v and v["S"][0] == "-Service-Agreement-Website"
    onsite = lambda v: "S" in v and v["S"][0] == "-Service-Agreement-Onsite"
    proyek_ded = lambda v: "S" in v and v["S"][0] == "-Service-Agreement-Project"   # proposal-dedicated-project
    # Dedicated Team tanpa brief: hanya Penawaran + Service Agreement. Lampiran wajib bila Penawaran menyebutnya.
    tanpa_lampiran = {k for k, v in set_.items() if set(v) == {"P", "S"} and v["S"][0] == "-Service-Agreement"
                      for t in [teks_pdf(v["P"][1])] if "Dedicated Team" in t and "Tim & Periode" in t and "Lampiran Timeline" not in t}
    ded_2pdf = lambda v: any(v is set_[k] for k in tanpa_lampiran)
    perlu = lambda v: ["P", "S"] if web(v) or onsite(v) or proyek_ded(v) or ded_2pdf(v) else ["P", "L", "S"]
    for k, v in set_.items():
        if any(x not in v for x in perlu(v)):
            kurang = [NAMA_PERAN[x] for x in perlu(v) if x not in v]
            print(f"PERINGATAN: set {k} tidak lengkap (kurang: {', '.join(kurang)}) — dilewati", file=sys.stderr)
    lengkap = {k: v for k, v in set_.items() if all(x in v for x in perlu(v))}
    if not lengkap:
        sys.exit("Tidak ada set lengkap (Penawaran + Lampiran-Estimasi/Lampiran-Rincian-Biaya + Service-Agreement, atau Penawaran + Service-Agreement-Website/-Onsite/-Project) dengan nomor revisi sama di: " + ", ".join(a.pdf))
    proyek = {POLA.match(k + ".pdf").group(2) for k in lengkap}
    if len(proyek) > 1:
        sys.exit("Ada lebih dari satu project yang lengkap: " + ", ".join(sorted(proyek)) + ". Sebutkan satu dengan --pdf berisi satu project.")
    nomor = max(lengkap, key=lambda k: int(k[-3:]))
    _, prj, thn, rev = POLA.match(nomor + ".pdf").groups()[:4]
    kunci_proyek = f"VEN-{prj}-{thn}"
    lama = baca_log(files.values()).get(kunci_proyek, {})
    objek = []
    for peran in perlu(lengkap[nomor]):
        akh, path = lengkap[nomor][peran]
        f = os.path.basename(path)
        objek.append({"jenis": JENIS[akh], "file": path, "kunci": f,
                      "url": f"{getattr(a, 'domain', 'https://proposal.venturo.id').rstrip('/')}/{f}"})
    hapus = [k for k in lama.get("objek", []) if k not in {o["kunci"] for o in objek}]
    model = ("Paket Website" if web(lengkap[nomor]) else "Onsite Engineer" if onsite(lengkap[nomor]) else
             "Dedicated Project" if proyek_ded(lengkap[nomor]) else
             "Dedicated Team" if nomor in tanpa_lampiran or lengkap[nomor]["L"][0] in ("-Lampiran-Rincian-Biaya", "-Lampiran-Timeline-Pengerjaan") else "Managed Service")
    lain = {k: {JENIS[akh]: path for akh, path in v.values()} for k, v in lengkap.items() if k != nomor and int(k[-3:]) < int(rev)}
    return {"nomor": f"VEN/{prj}/{thn}/{rev}", "nomor_file": nomor, "kunci_proyek": kunci_proyek, "model": model,
            "bucket": getattr(a, "bucket", "proposal"), "objek": objek, "hapus_revisi_lama": hapus, "set_lain": lain}


# ---------- teks PDF ----------
JXA = ('ObjC.import("PDFKit"); function run(a){var d=$.PDFDocument.alloc.initWithURL($.NSURL.fileURLWithPath(a[0]));'
       ' var s=""; for(var i=0;i<d.pageCount;i++){s+=d.pageAtIndex(i).string.js+"\\n"} return s}')


def teks_pdf(path):
    """PDFKit macOS (bawaan) → pdftotext → pypdf."""
    if shutil.which("osascript"):
        p = subprocess.run(["osascript", "-l", "JavaScript", "-e", JXA, os.path.abspath(path)], capture_output=True, text=True)
        if p.returncode == 0 and p.stdout.strip():
            return p.stdout
    if shutil.which("pdftotext"):
        p = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, text=True)
        if p.returncode == 0:
            return p.stdout
    try:
        from pypdf import PdfReader
        return "\n".join(pg.extract_text() or "" for pg in PdfReader(path).pages)
    except ImportError:
        sys.exit("Tidak bisa membaca teks PDF: butuh macOS (PDFKit), pdftotext (poppler), atau pypdf.")


def tanggal(s):
    m = re.search(r"\b(\d{1,2})\s+(" + "|".join(BULAN) + r")\s+(\d{4})\b", s)
    return datetime.date(int(m.group(3)), BULAN.index(m.group(2)) + 1, int(m.group(1))) if m else None


BLN = r"(Januari|Februari|Maret|April|Mei|Juni|Juli|Agustus|September|Oktober|November|Desember|Jan|Feb|Mar|Apr|Jun|Jul|Agu|Sep|Okt|Nov|Des)"


def bulan_ke(nama):
    return [b[:3] for b in BULAN].index(nama[:3]) + 1


def mulai_kerja(s, tgl):
    """Tanggal paling awal sesudah tanggal dokumen yang tertulis sebagai awal periode kerja
    ("8–31 Jan 2027", "1 Jan – 28 Feb 2027", "1 Januari 2027")."""
    calon = []
    for m in re.finditer(r"\b(\d{1,2})\s+" + BLN + r"(?:\s+(\d{4}))?\s*[–-]\s*\d{1,2}\s+" + BLN + r"\s+(\d{4})\b", s):
        y = int(m.group(3) or m.group(5)) - (not m.group(3) and bulan_ke(m.group(2)) > bulan_ke(m.group(4)))
        calon.append((y, bulan_ke(m.group(2)), int(m.group(1))))
    for m in re.finditer(r"\b(\d{1,2})(?:\s*[–-]\s*\d{1,2})?\s+" + BLN + r"\s+(\d{4})\b", s):
        calon.append((int(m.group(3)), bulan_ke(m.group(2)), int(m.group(1))))
    hasil = []
    for y, mo, d in calon:
        try:
            t = datetime.date(y, mo, d)
        except ValueError:
            continue
        if t > tgl:
            hasil.append(t)
    return min(hasil) if hasil else None


def fmt(d):
    return f"{d.day} {BULAN[d.month - 1]} {d.year}"


def baris_teks(t):
    """Baris bermakna saja: tanpa footer (paraf, nomor halaman) dan spasi ganda."""
    out = []
    for x in t.splitlines():
        x = re.sub(r"\s+", " ", x).strip()
        if x and not re.search(r"^(Paraf |Halaman \d+ dari \d+)|Paraf Venturo|Paraf Klien", x):
            out.append(x)
    return out


def revisi_sebelumnya(r, teks):
    """Cari revisi sebelumnya project ini (arsip teks unggahan, lalu file di folder) dan bandingkan per dokumen.
    Mengembalikan (nomor revisi sebelumnya, sumber, {jenis: ["- baris lama", "+ baris baru", ...]}, baris berangka Rp yang berubah)
    atau (None, None, {}, [])."""
    rev = int(r["nomor_file"][-3:]); lama = None
    if os.path.isdir(TEKS):
        cal = [d for d in os.listdir(TEKS) if d.startswith(r["kunci_proyek"] + "-") and d[-3:].isdigit() and int(d[-3:]) < rev]
        if cal:
            n = max(cal, key=lambda d: int(d[-3:])); dirp = os.path.join(TEKS, n)
            lama = (n, "arsip unggahan", {f[:-4]: open(os.path.join(dirp, f)).read() for f in os.listdir(dirp) if f.endswith(".txt")})
    if not lama and r["set_lain"]:
        n = max(r["set_lain"], key=lambda k: int(k[-3:]))
        lama = (n, "file di folder", {j: teks_pdf(pth) for j, pth in r["set_lain"][n].items()})
    if not lama:
        return None, None, {}, []
    n, sumber, tl = lama
    beda, biaya = {}, []
    for j, t in teks.items():
        if j not in tl: continue
        d = [x for x in difflib.unified_diff(baris_teks(tl[j]), baris_teks(t), lineterm="", n=0)
             if x[:1] in "+-" and not x.startswith(("+++", "---"))]
        if d: beda[j] = d[:120] + (["… (dipotong)"] if len(d) > 120 else [])
        biaya += [x for x in d if "Rp" in x]          # perubahan harga tidak pernah ikut terpotong
    return n, sumber, beda, biaya


def info(a):
    r = susun(a)
    teks = {o["jenis"]: teks_pdf(o["file"]) for o in r["objek"]}
    utama = teks["Penawaran Layanan"]
    m = re.search(r"Project\s*[:\n ]\s*(.+)", utama)
    project = m.group(1).strip() if m else None
    m = re.search(r"Tanggal\s*[:\n ]\s*(\d{1,2}\s+\w+\s+\d{4})", utama)
    tgl = tanggal(m.group(1)) if m else tanggal(utama)
    temuan = {j: sorted({x.lower() for x in DISKON.findall(t)}) for j, t in teks.items()}
    out = {"nomor": r["nomor"], "model": r["model"], "project": project,
           "tanggal_dokumen": fmt(tgl) if tgl else None,
           "berlaku_hingga": fmt(tgl + datetime.timedelta(days=14)) if tgl else None,
           "ada_diskon": any(temuan.values()),
           "kata_diskon": {j: v for j, v in temuan.items() if v},
           "url": [o["url"] for o in r["objek"]]}
    n, sumber, beda, biaya = revisi_sebelumnya(r, teks)
    out["revisi_sebelumnya"] = n
    if n:
        out["sumber_pembanding"] = sumber
        out["perubahan_biaya"] = biaya
        out["perubahan"] = beda   # rangkum 2–4 poin untuk pesan WA (SKILL.md §5)
    if tgl:
        mk = mulai_kerja(utama, tgl); batas = tgl + datetime.timedelta(days=14)
        out["mulai_kerja"] = fmt(mk) if mk else None
        if mk and mk <= batas:
            out["peringatan_mulai_kerja"] = (f"Tanggal mulai kerja {fmt(mk)} jatuh sebelum/pada akhir masa berlaku {fmt(batas)}. "
                                             f"Ingatkan pemilik; di pesan WA minta konfirmasi sebelum {fmt(mk)}.")
    if not project or not tgl:
        print("PERINGATAN: nama project/tanggal tidak terbaca otomatis — periksa teks PDF.", file=sys.stderr)
    print(json.dumps(out, ensure_ascii=False, indent=2))


# ---------- R2 ----------
def npx(*args):
    return subprocess.run(["npx", "-y", "wrangler@4", *args], capture_output=True, text=True)


def wr(*args):
    p = npx("r2", "object", *args, "--remote")
    if p.returncode != 0:
        sys.exit(f"GAGAL: wrangler r2 object {' '.join(args)}\n{p.stdout[-800:]}\n{p.stderr[-800:]}")


def cek_domain(bucket):
    p = npx("r2", "bucket", "domain", "list", bucket)
    out = p.stdout + p.stderr
    ada = p.returncode == 0 and "no custom domains" not in out.lower()
    dom = re.findall(r"domain:\s*(\S+)", out)
    return ada, dom, out


def domain(a):
    ada, dom, out = cek_domain(a.bucket)
    print(out.strip()[-1200:])
    print("\nOK: domain tersambung " + ", ".join(dom) if ada else
          "\nBELUM ADA custom domain — semua link proposal.venturo.id akan 404. Lihat setup di SKILL.md §0.")
    sys.exit(0 if ada else 1)


def unggah(a):
    ada, dom, _ = cek_domain(a.bucket)
    if not ada:
        print("PERINGATAN: bucket belum punya custom domain — file tetap diunggah, tapi link akan 404 "
              "sampai proposal.venturo.id disambungkan (SKILL.md §0).", file=sys.stderr)
    r = susun(a)
    for o in r["objek"]:
        wr("put", f"{r['bucket']}/{o['kunci']}", "--file", o["file"], "--content-type", "application/pdf",
           "--content-disposition", f'inline; filename="{os.path.basename(o["file"])}"',
           "--cache-control", "public, max-age=3600")
        print(f"unggah  {o['url']}")
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as t:
        t.write("User-agent: *\nDisallow: /\n")
    wr("put", f"{r['bucket']}/robots.txt", "--file", t.name, "--content-type", "text/plain; charset=utf-8")
    os.unlink(t.name)
    for k in r["hapus_revisi_lama"]:
        wr("delete", f"{r['bucket']}/{k}")
        print(f"hapus   {k}")
    arsip = os.path.join(TEKS, r["nomor_file"]); os.makedirs(arsip, exist_ok=True)
    for o in r["objek"]:
        open(os.path.join(arsip, o["jenis"] + ".txt"), "w").write(teks_pdf(o["file"]))
    log = baca_log([o["file"] for o in r["objek"]])
    log[r["kunci_proyek"]] = {"nomor": r["nomor_file"], "bucket": r["bucket"],
                             "objek": [o["kunci"] for o in r["objek"]], "url": [o["url"] for o in r["objek"]]}
    tulis_log(log)
    print(json.dumps({"nomor": r["nomor"], "domain_tersambung": ada, "log": LOG,
                      "unggah": [{"jenis": o["jenis"], "url": o["url"]} for o in r["objek"]],
                      "hapus_revisi_lama": r["hapus_revisi_lama"]}, ensure_ascii=False, indent=2))


def cek(a):
    gagal = False
    for u in a.url:
        try:
            req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 proposal-upload"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                ct, xr = resp.headers.get("Content-Type", ""), resp.headers.get("X-Robots-Tag", "")
                ok = resp.status == 200 and "application/pdf" in ct
                print(f"{'OK  ' if ok else 'GAGAL'} {resp.status} {ct:<16} {u}")
                if ok and "noindex" not in xr:
                    print("      PERINGATAN: tanpa X-Robots-Tag noindex (pasang Transform Rule, lihat SKILL.md)")
                gagal |= not ok
        except Exception as e:
            print(f"GAGAL {e} {u}"); gagal = True
    if gagal:
        print("Bila PDF 404 tapi robots.txt 200, kemungkinan domain belum tersambung ke R2 (masih ke server lama).")
    sys.exit(1 if gagal else 0)


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
sub = ap.add_subparsers(dest="cmd", required=True)
d = sub.add_parser("domain"); d.add_argument("--bucket", default="proposal")
i = sub.add_parser("info"); i.add_argument("--pdf", nargs="+", required=True)
s = sub.add_parser("unggah"); s.add_argument("--pdf", nargs="+", required=True)
s.add_argument("--bucket", default="proposal"); s.add_argument("--domain", default="https://proposal.venturo.id")
c = sub.add_parser("cek"); c.add_argument("--url", nargs="+", required=True)
a = ap.parse_args()
{"domain": domain, "info": info, "unggah": unggah, "cek": cek}[a.cmd](a)
