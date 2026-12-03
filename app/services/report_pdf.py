"""Penyusun PDF Laporan Pelaksanaan Konseling (arsip resmi UPA BK UTM).

PDF dibuat di sisi server dengan ReportLab sehingga admin maupun konselor
penulis dapat mengunduh laporan yang SAMA (format arsip, tidak dapat diedit).
Dokumen memuat:
- kop identitas laporan (klien, konselor, tanggal/jenis pelaksanaan),
- isi evaluasi konseling,
- usulan tindak lanjut konselor,
- keputusan admin atas rekomendasi tindak lanjut (bila sudah diputuskan),
- riwayat revisi laporan (bila konselor pernah merevisi).

Teks berbahasa Indonesia aman dengan font bawaan (Helvetica/Latin-1).
"""
import json
from io import BytesIO
from datetime import datetime, timedelta, timezone

from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

WIB = timezone(timedelta(hours=7), name="WIB")

_JUDUL_KECIL = ("Helvetica-Bold", 10)
_BODY = ("Helvetica", 10)
_SMALL = ("Helvetica", 8.5)

_UNGU = (0.42, 0.27, 0.66)   # #6B46A8
_UNGU_TUA = (0.32, 0.19, 0.50)
_HIJAU = (0.18, 0.49, 0.20)
_ABUMUDA = (0.93, 0.91, 0.96)


def _bersih(text) -> str:
    """Amankan teks utk PDF (None -> '-', escape XML)."""
    if text is None:
        return "-"
    s = str(text)
    return (
        s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    )


def _paragraf(c: canvas.Canvas, x: float, y: float, lebar: float, teks: str,
              leading: float = 13.0) -> float:
    """Tulis paragraf word-wrap sederhana; kembalikan y setelah blok."""
    kata = _bersih(teks).split()
    if not kata:
        c.setFont(*_BODY)
        c.drawString(x, y, "-")
        return y - leading
    baris, sisa = [], ""
    for k in kata:
        uji = f"{sisa} {k}".strip()
        if c.stringWidth(uji, "Helvetica", 10) <= lebar:
            sisa = uji
        else:
            baris.append(sisa)
            sisa = k
    if sisa:
        baris.append(sisa)
    c.setFont(*_BODY)
    for b in baris:
        c.drawString(x, y, b)
        y -= leading
    return y


def _bagian(c: canvas.Canvas, y: float, judul: str) -> float:
    """Judul bagian dengan garis ungu di bawahnya."""
    c.setFillColorRGB(*_UNGU_TUA)
    c.setFont(*_JUDUL_KECIL)
    c.drawString(20 * mm, y, judul.upper())
    c.setStrokeColorRGB(*_UNGU)
    c.setLineWidth(0.8)
    c.line(20 * mm, y - 2.2 * mm, 190 * mm, y - 2.2 * mm)
    return y - 8.5 * mm


def _baris_kv(c: canvas.Canvas, y: float, kunci: str, nilai: str,
              x_label: float = 20 * mm, x_isi: float = 62 * mm) -> float:
    c.setFillColorRGB(0.25, 0.25, 0.28)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(x_label, y, kunci)
    c.setFillColorRGB(0.1, 0.1, 0.12)
    c.setFont(*_BODY)
    c.drawString(x_isi, y, nilai)
    return y - 6.2 * mm


def _label(c: canvas.Canvas, y: float, kunci: str) -> float:
    """Label field (tanpa nilai sebaris) - nilai ditulis lewat paragraf."""
    c.setFillColorRGB(0.25, 0.25, 0.28)
    c.setFont("Helvetica-Bold", 9.5)
    c.drawString(20 * mm, y, kunci)
    return y - 5.4 * mm


def build_report_pdf(
    report,
    recommendation=None,
    revisions: list | None = None,
    dibuat_oleh: str = "Sistem",
) -> bytes:
    """Susun PDF dari objek CounselingReport (dengan relasi ter-load).

    report           : CounselingReport ORM (registration/petugas/schedule boleh None).
    recommendation   : FollowupRecommendation terkait (opsional) - memuat keputusan admin.
    revisions        : daftar CounselingReportRevision (riwayat revisi).
    dibuat_oleh      : label pelaku unduh (username admin/konselor) untuk jejak.
    """
    buf = BytesIO()
    c = canvas.Canvas(buf, pagesize=A4)
    lebar_isi = 170 * mm
    revisions = revisions or []

    def _footer(dari_rev: bool = False):
        c.setStrokeColorRGB(*_ABUMUDA)
        c.setLineWidth(0.6)
        c.line(20 * mm, 16 * mm, 190 * mm, 16 * mm)
        c.setFillColorRGB(0.45, 0.45, 0.5)
        c.setFont(*_SMALL)
        c.drawString(
            20 * mm, 11 * mm,
            "UPA BK UTM - Dokumen arsip laporan konseling. Dihasilkan sistem otomatis.",
        )
        c.drawRightString(
            190 * mm, 11 * mm,
            f"Diunduh: {datetime.now(WIB).strftime('%d/%m/%Y %H:%M')} WIB oleh {dibuat_oleh}",
        )
        c.showPage()

    # ---------------- Kop ----------------
    c.setFillColorRGB(*_UNGU)
    c.rect(0, A4[1] - 34 * mm, A4[0], 34 * mm, stroke=0, fill=1)
    c.setFillColorRGB(1, 1, 1)
    c.setFont("Helvetica-Bold", 15)
    c.drawString(20 * mm, A4[1] - 14 * mm, "LAPORAN PELAKSANAAN KONSELING")
    c.setFont("Helvetica", 10)
    c.drawString(
        20 * mm, A4[1] - 21 * mm,
        "UPA BK (Unit Pelayanan Psikologi dan Bimbingan Konseling) - Universitas Trunojoyo Madura",
    )
    c.setFillColorRGB(*_HIJAU)
    c.circle(187 * mm, A4[1] - 17 * mm, 1.6 * mm, stroke=0, fill=1)  # titik hijau khas antena Lumi
    c.setFont("Helvetica-Oblique", 8)
    c.setFillColorRGB(0.92, 0.90, 0.97)
    c.drawRightString(
        183 * mm, A4[1] - 17.2 * mm,
        f"No. Laporan: LP-{report.id:05d}",
    )

    y = A4[1] - 44 * mm

    # ---------------- Identitas ----------------
    y = _bagian(c, y, "A. Identitas Pelaksanaan")
    y = _baris_kv(c, y, "Nama Klien", _bersih(report.nama_klien))
    y = _baris_kv(c, y, "NIM/NIP/Identitas", _bersih(report.nim_nip))
    y = _baris_kv(c, y, "Konselor Penangani", _bersih(report.petugas_nama or (report.petugas.nama if report.petugas else None)))
    y = _baris_kv(c, y, "Unit Penugasan", _bersih(report.unit_penugasan))
    y = _baris_kv(c, y, "Tanggal Pelaksanaan",
                  report.tanggal_pelaksanaan.strftime("%d/%m/%Y") if report.tanggal_pelaksanaan else "-")
    y = _baris_kv(c, y, "Waktu", _bersih(report.waktu_pelaksanaan) + " WIB")
    y = _baris_kv(c, y, "Jenis Pelaksanaan", _bersih(report.jenis_pelaksanaan))
    y = _baris_kv(c, y, "Permasalahan Inti",
                  _bersih(report.permasalahan_inti) +
                  (f" - {_bersih(report.permasalahan_inti_lain)}" if report.permasalahan_inti_lain else ""))
    y -= 3 * mm

    # ---------------- Isi evaluasi ----------------
    y = _bagian(c, y, "B. Isi Evaluasi Konseling")
    y = _label(c, y, "Gambaran Permasalahan")
    y = _paragraf(c, 20 * mm, y, lebar_isi, report.gambaran_permasalahan) - 2.5 * mm
    y = _label(c, y, "Penanganan yang Dilakukan")
    y = _paragraf(c, 20 * mm, y, lebar_isi, report.penanganan_dilakukan) - 2.5 * mm
    y = _label(c, y, "Saran / Rekomendasi kepada Klien")
    y = _paragraf(c, 20 * mm, y, lebar_isi, report.saran_diberikan) - 3 * mm

    # ---------------- Usulan tindak lanjut ----------------
    y = _bagian(c, y, "C. Usulan Tindak Lanjut Konselor")
    if (report.tindak_lanjut or "tidak").lower() == "ya":
        y = _baris_kv(c, y, "Membutuhkan Tindak Lanjut", "Ya")
        y = _label(c, y, "Alasan")
        y = _paragraf(c, 20 * mm, y, lebar_isi, report.alasan_tindak_lanjut or "-") - 2 * mm
        y = _label(c, y, "Rekomendasi Tindakan Selanjutnya")
        y = _paragraf(c, 20 * mm, y, lebar_isi, report.rekomendasi_tindak_lanjut or "-") - 2 * mm
        y = _baris_kv(c, y, "Perlu Masuk Antrean Kembali",
                      "Ya" if report.klien_masuk_antrean_lagi else "Tidak")
        y = _baris_kv(c, y, "Tetap Konselor yang Sama",
                      "Ya" if report.konselor_sama else "Tidak (usul konselor lain)")
        if report.konselor_sama is False:
            y = _baris_kv(c, y, "Rekomendasi Ganti Konselor", "Ya")
            if report.alasan_ganti_konselor:
                y = _label(c, y, "Alasan Pergantian")
                y = _paragraf(c, 20 * mm, y, lebar_isi, report.alasan_ganti_konselor) - 2 * mm
    else:
        y = _baris_kv(c, y, "Membutuhkan Tindak Lanjut", "Tidak")
    y -= 3 * mm

    # ---------------- Keputusan admin (bila ada) ----------------
    if recommendation is not None and recommendation.status != "menunggu_keputusan":
        y = _bagian(c, y, "D. Keputusan Admin - Persetujuan Tindak Lanjut")
        status_map = {
            "disetujui": "Disetujui",
            "ditolak": "Ditolak",
            "selesai_ditindaklanjuti": "Disetujui (selesai ditindaklanjuti)",
        }
        y = _baris_kv(c, y, "Keputusan", status_map.get(recommendation.status, recommendation.status))
        if recommendation.tanggal_tindak_lanjut:
            jam = f" {recommendation.jam_tindak_lanjut} WIB" if recommendation.jam_tindak_lanjut else ""
            y = _baris_kv(c, y, "Jadwal Tindak Lanjut",
                          recommendation.tanggal_tindak_lanjut.strftime("%d/%m/%Y") + jam)
        if recommendation.konselor_berikutnya is not None:
            y = _baris_kv(c, y, "Konselor Berikutnya", _bersih(recommendation.konselor_berikutnya.nama))
        if recommendation.keputusan_catatan:
            y = _label(c, y, "Catatan Keputusan")
            y = _paragraf(c, 20 * mm, y, lebar_isi, recommendation.keputusan_catatan) - 2 * mm
        y -= 3 * mm

    # ---------------- Riwayat revisi ----------------
    if revisions:
        y = _bagian(c, y, "E. Riwayat Revisi Laporan")
        for rev in revisions:
            c.setFont("Helvetica-Bold", 9.5)
            c.setFillColorRGB(0.25, 0.25, 0.28)
            snap = {}
            try:
                snap = json.loads(rev.snapshot or "{}")
            except Exception:  # noqa: BLE001 - snapshot rusak tetap jangan bikin PDF gagal
                snap = {}
            tgl_rev = rev.created_at.strftime("%d/%m/%Y %H:%M") if rev.created_at else "-"
            c.drawString(20 * mm, y, f"Revisi #{rev.revisi_no} - {tgl_rev} - oleh {_bersih(rev.editor_nama or '-')}")
            y -= 5.6 * mm
            if snap.get("tanggal_pelaksanaan"):
                c.setFont(*_SMALL)
                c.setFillColorRGB(0.4, 0.4, 0.45)
                c.drawString(24 * mm, y,
                             f"Versi sebelumnya: {snap.get('tanggal_pelaksanaan')} "
                             f"{snap.get('waktu_pelaksanaan', '')} ({snap.get('jenis_pelaksanaan', '-')}); "
                             f"permasalahan inti: {snap.get('permasalahan_inti', '-')}")
                y -= 5 * mm
            if rev.keterangan:
                c.setFont(*_SMALL)
                c.drawString(24 * mm, y, f"Catatan: {_bersih(rev.keterangan)}")
                y -= 5 * mm
            y -= 1.5 * mm
            if y < 40 * mm:
                _footer(dari_rev=True)
                y = A4[1] - 26 * mm

    # ---------------- Penutup ----------------
    c.setFillColorRGB(*_UNGU_TUA)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(20 * mm, y, "Status Arsip")
    y -= 6 * mm
    c.setFillColorRGB(0.1, 0.1, 0.12)
    c.setFont(*_BODY)
    c.drawString(
        20 * mm, y,
        "Laporan ini terkirim langsung oleh konselor dan tersimpan sebagai arsip resmi",
    )
    y -= 5 * mm
    c.drawString(20 * mm, y, "tanpa memerlukan persetujuan admin. Perubahan hanya dapat dilakukan")
    y -= 5 * mm
    c.drawString(20 * mm, y, "konselor penulis melalui mekanisme revisi berriwayat.")
    y -= 10 * mm

    _footer()
    c.save()
    return buf.getvalue()
