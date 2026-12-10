"""Endpoint Dashboard, Antrean & Penjadwalan, Statistik, dan Laporan/Ekspor.

RBAC: seluruh endpoint di sini untuk role 'admin' (Super Admin) dan
'admin_layanan' (Admin) - lihat deps.ROLES_MANAJEMEN_LAYANAN.

Data statistik SEMUA dihitung dari database (tanpa data dummy).

Revisi v3: laporan evaluasi konselor TIDAK lagi melalui persetujuan admin -
admin hanya melihat, membuka detail, dan mengunduh PDF. Keputusan admin
hanya berlaku untuk rekomendasi tindak lanjut (menu Persetujuan Tindak
Lanjut, tabel followup_recommendations).
"""
import csv
import io
import logging
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import (
    CounselingReport,
    Dass21Response,
    Followup,
    FollowupRecommendation,
    Petugas,
    Registration,
    Schedule,
    User,
)
from ..services import layanan as layanan_service
from ..services import options
from ..services import scheduling as sched_service
from ..services.report_pdf import build_report_pdf
from ..utils import iso_utc, utcnow
from .deps import (
    KELOMPOK_ANTREAN,
    KELOMPOK_ANTREAN_KUNCI,
    KELOMPOK_LABELS,
    ROLES_MANAJEMEN_LAYANAN,
    STATUS_ANTREAN_AKTIF,
    STATUS_LABELS,
    catat_audit,
    kelompok_dari_status,
    require_roles,
)

router = APIRouter(prefix="/api/admin", tags=["Dashboard & Statistik"])
logger = logging.getLogger("app.dashboard")

RISIKO_URUT = ["berat", "sedang", "ringan", "belum_skrining"]


def _query_kasus(db: Session):
    """Query dasar kasus + followup + dass (efisien, tanpa memuat pesan)."""
    return (
        db.query(Registration, Followup, Dass21Response)
        .outerjoin(Followup, Followup.registration_id == Registration.id)
        .outerjoin(Dass21Response, Dass21Response.registration_id == Registration.id)
    )


def _terapkan_filter(
    query,
    date_from: str | None,
    date_to: str | None,
    bulan: str | None,
    tahun: int | None,
    fakultas: str | None,
    prodi: str | None,
    status_pengguna: str | None,
    jenis_layanan: str | None,
    status: str | None,
    petugas_id: int | None,
    risiko: str | None = None,
):
    """Filter bersama untuk daftar antrean & ekspor (semua opsional)."""
    try:
        if date_from:
            query = query.filter(Registration.created_at >= datetime.strptime(date_from, "%Y-%m-%d"))
        if date_to:
            query = query.filter(
                Registration.created_at < datetime.strptime(date_to, "%Y-%m-%d") + timedelta(days=1)
            )
    except ValueError:
        raise HTTPException(422, "Format tanggal harus YYYY-MM-DD.")
    if bulan:
        try:
            y, m = bulan.split("-")
            awal = datetime(int(y), int(m), 1)
        except (ValueError, IndexError):
            raise HTTPException(422, "Format bulan harus YYYY-MM.")
        akhir = datetime(awal.year + (1 if awal.month == 12 else 0),
                         1 if awal.month == 12 else awal.month + 1, 1)
        query = query.filter(Registration.created_at >= awal, Registration.created_at < akhir)
    if tahun:
        query = query.filter(
            Registration.created_at >= datetime(int(tahun), 1, 1),
            Registration.created_at < datetime(int(tahun) + 1, 1, 1),
        )
    if fakultas:
        # Cocokkan penulisan baku maupun variasi lama (mis. "FISIP" -> FISIB).
        kode = options.normalisasi_fakultas(fakultas) or fakultas
        nama_lengkap = dict(options.FAKULTAS_NAMA).get(kode)
        kandidat = {fakultas.strip(), kode}
        kandidat |= {a for a, k in options.FAKULTAS_ALIASES.items() if k == kode}
        syarat = [Registration.fakultas.in_(list(kandidat))]
        if nama_lengkap:
            syarat.append(Registration.fakultas.ilike(f"%{nama_lengkap}%"))
        query = query.filter(or_(*syarat))
    if prodi:
        query = query.filter(Registration.program_studi == prodi)
    if status_pengguna:
        query = query.filter(Registration.status_pengguna == status_pengguna)
    if jenis_layanan:
        query = query.filter(Registration.jenis_layanan == jenis_layanan)
    if status:
        if status not in STATUS_LABELS:
            raise HTTPException(422, "Status antrean tidak dikenal.")
        query = query.filter(Followup.status == status)
    if petugas_id is not None:
        query = query.filter(Followup.petugas_id == petugas_id)
    return query, risiko  # risiko difilter pasca-load (turunan DASS+chat)


# ---------------------------------------------------------------- dashboard
@router.get("/dashboard")
def dashboard(admin=Depends(require_roles(ROLES_MANAJEMEN_LAYANAN)), db: Session = Depends(get_db)):
    """Statistik ringkas untuk halaman Dashboard admin (data aktual)."""
    hari_ini = sched_service.wib_today()

    total_reg = db.query(Registration).count()
    per_status_pengguna = dict(
        db.query(Registration.status_pengguna, func.count(Registration.id))
        .group_by(Registration.status_pengguna)
        .all()
    )

    per_status = dict(
        db.query(Followup.status, func.count(Followup.id)).group_by(Followup.status).all()
    )
    antrean_aktif = sum(per_status.get(s, 0) for s in STATUS_ANTREAN_AKTIF)
    perlu_tindak_lanjut = per_status.get("perlu_tindak_lanjut", 0)

    # Tingkat risiko semua kasus (memakai helper bersama).
    rows = _query_kasus(db).all()
    per_risiko = {"ringan": 0, "sedang": 0, "berat": 0, "belum_skrining": 0}
    per_fakultas: dict[str, int] = {}
    antrean_items = []
    for reg, followup, dass in rows:
        risiko = layanan_service.tingkat_risiko(reg, dass, followup)
        per_risiko[risiko] += 1
        fak = layanan_service.fakultas_label(reg)
        per_fakultas[fak] = per_fakultas.get(fak, 0) + 1
        if followup is None or followup.status in STATUS_ANTREAN_AKTIF:
            antrean_items.append(
                layanan_service.serialize_antrean(reg, followup, dass)
            )

    # Jadwal hari ini & mendatang (sesi aktif).
    jadwal_rows = (
        db.query(Schedule)
        .filter(Schedule.tanggal >= hari_ini, Schedule.status.in_(("terjadwal", "ditunda")))
        .order_by(Schedule.tanggal.asc(), Schedule.jam_mulai.asc())
        .all()
    )
    jadwal_hari_ini = sum(1 for s in jadwal_rows if s.tanggal == hari_ini)

    antrean_items.sort(key=layanan_service.urutan_antrean)
    jadwal_terdekat = []
    for s in jadwal_rows[:5]:
        reg = s.registration
        jadwal_terdekat.append({
            "schedule_id": s.id,
            "registration_id": s.registration_id,
            "nama": reg.nama if reg else "-",
            "tanggal": s.tanggal.isoformat(),
            "jam_mulai": s.jam_mulai,
            "metode": s.metode,
            "lokasi": s.lokasi,
            "konselor": s.petugas.nama if s.petugas else None,
            "status": s.status,
        })

    antrean_terbaru = (
        db.query(Registration)
        .order_by(Registration.created_at.desc())
        .limit(5).all()
    )
    return {
        "hari_ini": hari_ini.isoformat(),
        "total_pengguna": total_reg,
        "total_mahasiswa": per_status_pengguna.get("mahasiswa", 0),
        "total_dosen": per_status_pengguna.get("dosen", 0),
        "total_umum": per_status_pengguna.get("umum", 0),
        "total_permintaan_konseling": total_reg,
        "antrean_aktif": antrean_aktif,
        "konseling_selesai": per_status.get("selesai", 0),
        "kasus_dibatalkan": per_status.get("dibatalkan", 0),
        "per_tingkat_risiko": {
            "ringan": per_risiko["ringan"],
            "sedang": per_risiko["sedang"],
            "berat": per_risiko["berat"],
            "belum_skrining": per_risiko["belum_skrining"],
        },
        "perlu_tindak_lanjut": perlu_tindak_lanjut,
        "jadwal_hari_ini": jadwal_hari_ini,
        "jadwal_mendatang": len(jadwal_rows),
        "grafik_per_fakultas": dict(sorted(per_fakultas.items(), key=lambda kv: -kv[1])),
        "antrean_prioritas": antrean_items[:8],
        "antrean_terbaru": [
            {
                "registration_id": r.id,
                "nama": r.nama,
                "fakultas": layanan_service.fakultas_label(r),
                "jenis_layanan": r.jenis_layanan,
                "created_at": iso_utc(r.created_at),
            }
            for r in antrean_terbaru
        ],
        "jadwal_terdekat": jadwal_terdekat,
    }


# ---------------------------------------------------------------- antrean urgent/reguler
@router.get("/antrean")
def antrean(
    kategori: str = Query(default="reguler", pattern="^(urgent|reguler|semua)$"),
    kelompok: str | None = Query(default=None),
    status: str | None = Query(default=None),
    admin=Depends(require_roles(ROLES_MANAJEMEN_LAYANAN)),
    db: Session = Depends(get_db),
):
    """Antrean terpisah berdasarkan tingkat risiko & kelompok status.

    - urgent  : kasus risiko BERAT (krisis/DASS berat) - prioritas penanganan.
    - reguler : risiko ringan & sedang - berjalan sesuai urutan & jadwal.

    Papan kolom dashboard (revisi v8):
    - kelompok : belum_diatur | terjadwal | tindak_lanjut | selesai | dibatalkan.
    - status   : filter status persis (mis. selesai, dijadwalkan).
    Respons selalu memuat hitungan per status & per kelompok untuk papan kolom.
    """
    rows = _query_kasus(db).all()
    urgent, reguler, semua_items = [], [], []
    for reg, followup, dass in rows:
        status_val = followup.status if followup else "menunggu_ditinjau"
        item = layanan_service.serialize_antrean(reg, followup, dass)
        item["status_label"] = STATUS_LABELS.get(status_val, status_val)
        item["kelompok"] = kelompok_dari_status(status_val)
        semua_items.append(item)
        (urgent if item["tingkat_risiko"] == "berat" else reguler).append(item)

    urgent.sort(key=layanan_service.urutan_antrean)
    reguler.sort(key=layanan_service.urutan_antrean)
    semua_items.sort(key=layanan_service.urutan_antrean)
    kumpulan = {"urgent": urgent, "reguler": reguler}
    items = kumpulan.get(kategori, semua_items) if kategori != "semua" else semua_items

    # Hitungan papan kolom (dihitung dari seluruh kasus, tidak terpengaruh filter).
    per_status: dict[str, int] = {}
    per_kelompok = {k: 0 for k in KELOMPOK_ANTREAN_KUNCI}
    for it in semua_items:
        per_status[it["status"]] = per_status.get(it["status"], 0) + 1
        per_kelompok[it["kelompok"]] = per_kelompok.get(it["kelompok"], 0) + 1

    # Filter papan kolom (opsional, berlaku di atas filter kategori).
    if kelompok and kelompok != "semua":
        if kelompok not in KELOMPOK_ANTREAN:
            raise HTTPException(422, "Kelompok antrean tidak dikenal.")
        items = [it for it in items if it["kelompok"] == kelompok]
    if status:
        if status not in STATUS_LABELS:
            raise HTTPException(422, "Status antrean tidak dikenal.")
        items = [it for it in items if it["status"] == status]

    return {
        "total_urgent": len(urgent),
        "total_reguler": len(reguler),
        "kategori": kategori,
        "items": items,
        "status_opsi": [{"value": s, "label": STATUS_LABELS[s]} for s in STATUS_LABELS],
        "per_status": per_status,
        "kelompok": per_kelompok,
        "kelompok_opsi": [
            {"value": k, "label": KELOMPOK_LABELS[k]} for k in KELOMPOK_ANTREAN_KUNCI
        ],
        "meta": (
            "Antrean dipisah per kolom tahapan: Belum Diatur, Terjadwal, Tindak Lanjut, "
            "Selesai, Dibatalkan. Kasus URGENT (risiko berat) wajib ditinjau dan "
            "dijadwalkan terlebih dahulu."
        ),
    }


class PrioritasUpdate(BaseModel):
    """Set prioritas manual hasil peninjauan admin (None = kembali otomatis)."""

    prioritas: str | None = Field(default=None, pattern="^(darurat|tinggi|normal)$")


@router.patch("/registrations/{registration_id}/prioritas")
def set_prioritas(
    registration_id: int,
    payload: PrioritasUpdate,
    admin=Depends(require_roles(ROLES_MANAJEMEN_LAYANAN)),
    db: Session = Depends(get_db),
):
    """Admin mengatur prioritas antrean reguler berdasarkan hasil peninjauan."""
    followup = db.query(Followup).filter(Followup.registration_id == registration_id).first()
    if not followup:
        raise HTTPException(404, "Antrean tidak ditemukan.")
    followup.prioritas_override = payload.prioritas
    followup.assigned_admin_id = admin.id
    followup.updated_at = utcnow()
    catat_audit(db, admin, "ATUR_PRIORITAS", target=f"registration:{registration_id}",
                detail=f"prioritas={payload.prioritas or 'otomatis'}")
    db.commit()
    return {"status": "ok", "prioritas": followup.prioritas_override}


class TindakLanjutKasus(BaseModel):
    catatan: str | None = Field(default=None, max_length=2000)


@router.post("/registrations/{registration_id}/tindak-lanjut")
def pindah_tindak_lanjut(
    registration_id: int,
    payload: TindakLanjutKasus,
    admin=Depends(require_roles(ROLES_MANAJEMEN_LAYANAN)),
    db: Session = Depends(get_db),
):
    """Pindahkan pengguna ke antrean tindak lanjut (status perlu_tindak_lanjut)."""
    followup = db.query(Followup).filter(Followup.registration_id == registration_id).first()
    if not followup:
        raise HTTPException(404, "Antrean tidak ditemukan.")
    followup.status = "perlu_tindak_lanjut"
    if payload.catatan:
        followup.catatan_petugas = payload.catatan.strip()
    followup.assigned_admin_id = admin.id
    followup.updated_at = utcnow()
    catat_audit(db, admin, "ANTREAN_TINDAK_LANJUT", target=f"registration:{registration_id}")
    db.commit()
    return {
        "status": followup.status,
        "status_label": STATUS_LABELS[followup.status],
        "updated_at": iso_utc(followup.updated_at),
    }


# ---------------------------------------------------------------- statistik
def _seri_statistik(
    db: Session,
    jenis: str,
    date_from: str | None,
    date_to: str | None,
    bulan: str | None,
    tahun: int | None,
    fakultas: str | None,
    risiko: str | None = None,
):
    """Hitung satu seri statistik dari database (tanpa dummy).

    jenis: fakultas | risiko | status_pengguna | jenis_layanan | status_antrean |
           kategori (permasalahan inti dari laporan konseling) | periode
    """
    if jenis == "kategori":
        rows = (
            db.query(CounselingReport.permasalahan_inti, func.count(CounselingReport.id))
            .group_by(CounselingReport.permasalahan_inti)
            .all()
        )
        return [{"label": k or "Lainnya", "jumlah": v} for k, v in rows]

    if jenis == "periode":
        fmt = "%Y" if (tahun and not bulan and not date_from) else "%Y-%m"
        regs = db.query(Registration).all()
        hitung: dict[str, int] = {}
        for r in regs:
            if date_from:
                try:
                    if r.created_at < datetime.strptime(date_from, "%Y-%m-%d"):
                        continue
                except ValueError:
                    pass
            if date_to:
                try:
                    if r.created_at >= datetime.strptime(date_to, "%Y-%m-%d") + timedelta(days=1):
                        continue
                except ValueError:
                    pass
            if bulan and r.created_at.strftime("%Y-%m") != bulan:
                continue
            if tahun and r.created_at.year != tahun:
                continue
            kunci = r.created_at.strftime(fmt)
            hitung[kunci] = hitung.get(kunci, 0) + 1
        return [{"label": k, "jumlah": v} for k, v in sorted(hitung.items())]

    query = _query_kasus(db)
    query, risiko_filter = _terapkan_filter(
        query, date_from, date_to, bulan, tahun, fakultas, None, None, None, None,
        risiko,
    )
    if jenis == "fakultas":
        hitung: dict[str, int] = {}
        for reg, _fu, _d in query.all():
            fak = layanan_service.fakultas_label(reg)
            hitung[fak] = hitung.get(fak, 0) + 1
        return [{"label": k, "jumlah": v} for k, v in sorted(hitung.items(), key=lambda kv: -kv[1])]

    if jenis == "risiko":
        hitung = {r: 0 for r in ("ringan", "sedang", "berat", "belum_skrining")}
        for reg, fu, dass in query.all():
            risiko = layanan_service.tingkat_risiko(reg, dass, fu)
            if risiko_filter and risiko != risiko_filter:
                continue
            hitung[risiko] += 1
        return [{"label": layanan_service.RISIKO_LABEL[k], "jumlah": v} for k, v in hitung.items()]

    if jenis == "status_pengguna":
        rows = (
            db.query(Registration.status_pengguna, func.count(Registration.id))
            .group_by(Registration.status_pengguna)
            .all()
        )
        return [{"label": (k or "mahasiswa").capitalize(), "jumlah": v} for k, v in rows]

    if jenis == "jenis_layanan":
        rows = (
            db.query(Registration.jenis_layanan, func.count(Registration.id))
            .group_by(Registration.jenis_layanan)
            .all()
        )
        return [{"label": k or "-", "jumlah": v} for k, v in rows]

    if jenis == "status_antrean":
        rows = (
            db.query(Followup.status, func.count(Followup.id))
            .group_by(Followup.status)
            .all()
        )
        return [
            {"label": STATUS_LABELS.get(k, k or "Menunggu Peninjauan"), "jumlah": v}
            for k, v in rows
        ]

    raise HTTPException(422, "jenis tidak dikenal.")


@router.get("/statistik")
def statistik(
    jenis: str = Query(default="fakultas", max_length=30),
    periode: str = Query(default="semua", pattern="^(semua|harian|bulanan|tahunan)$"),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    bulan: str | None = Query(default=None),
    tahun: int | None = Query(default=None),
    fakultas: str | None = Query(default=None),
    risiko: str | None = Query(default=None),
    admin=Depends(require_roles(ROLES_MANAJEMEN_LAYANAN)),
    db: Session = Depends(get_db),
):
    """Data grafik aktual untuk Statistik & Analisis (bar & pie dari data sama)."""
    if periode == "harian" and not date_from and not bulan:
        date_from = (sched_service.wib_today() - timedelta(days=13)).isoformat()
    if periode == "tahunan":
        tahun = tahun or sched_service.wib_today().year
    seri = _seri_statistik(db, jenis, date_from, date_to, bulan, tahun, fakultas, risiko)
    total = sum(x["jumlah"] for x in seri)
    return {
        "jenis": jenis,
        "periode": periode,
        "filter": {
            "date_from": date_from, "date_to": date_to, "bulan": bulan,
            "tahun": tahun, "fakultas": fakultas, "risiko": risiko,
        },
        "total": total,
        "seri": [
            {**x, "persen": round(x["jumlah"] * 100 / total, 1) if total else 0.0}
            for x in seri
        ],
    }


# ---------------------------------------------------------------- laporan evaluasi konseling (arsip, tanpa persetujuan)
STATUS_LAPORAN = ["terkirim", "menunggu_tinjauan", "disetujui", "perlu_revisi", "ditolak"]


@router.get("/reports")
def list_laporan(
    status: str | None = Query(default=None, pattern="^(terkirim|menunggu_tinjauan|disetujui|perlu_revisi|ditolak)$"),
    q: str | None = Query(default=None, max_length=120),
    admin=Depends(require_roles(ROLES_MANAJEMEN_LAYANAN)),
    db: Session = Depends(get_db),
):
    """Arsip laporan evaluasi konseling (tanpa alur persetujuan).

    Admin hanya melihat daftar; keputusan ada di menu Persetujuan Tindak Lanjut.
    Status lama (menunggu_tinjauan/dll.) tetap ditampilkan untuk data historis.
    """
    query = (
        db.query(CounselingReport)
        .options(joinedload(CounselingReport.registration), joinedload(CounselingReport.petugas))
        .order_by(CounselingReport.id.desc())
    )
    if status:
        query = query.filter(CounselingReport.status == status)
    if q:
        like = f"%{q.strip()}%"
        query = query.filter(
            (CounselingReport.nama_klien.ilike(like))
            | (CounselingReport.nim_nip.ilike(like))
            | (Petugas.nama.ilike(like))
        )
        query = query.outerjoin(Petugas, Petugas.id == CounselingReport.petugas_id)
    rekom_map = {
        rec.report_id: rec
        for rec in db.query(FollowupRecommendation)
        .order_by(FollowupRecommendation.id.desc()).all()
    }
    items = []
    for r in query.all():
        rec = rekom_map.get(r.id)
        items.append({
            "id": r.id,
            "registration_id": r.registration_id,
            "nama_klien": r.nama_klien,
            "nim_nip": r.nim_nip,
            "konselor": r.petugas.nama if r.petugas else (r.petugas_nama or "-"),
            "tanggal_pelaksanaan": r.tanggal_pelaksanaan.isoformat(),
            "waktu_pelaksanaan": r.waktu_pelaksanaan,
            "jenis_pelaksanaan": r.jenis_pelaksanaan,
            "permasalahan_inti": r.permasalahan_inti,
            "tindak_lanjut": r.tindak_lanjut,
            "status": r.status,
            "jumlah_revisi": len(r.revisions),
            "status_rekomendasi": rec.status if rec else None,
            "created_at": iso_utc(r.created_at),
        })
    return {"total": len(items), "items": items}


@router.get("/reports/{report_id}")
def detail_laporan(
    report_id: int,
    admin=Depends(require_roles(ROLES_MANAJEMEN_LAYANAN)),
    db: Session = Depends(get_db),
):
    """Detail laporan evaluasi (konselor, tanggal & jenis pelaksanaan, isi,
    status rekomendasi tindak lanjut, dan riwayat revisi)."""
    r = db.get(CounselingReport, report_id)
    if not r:
        raise HTTPException(404, "Laporan tidak ditemukan.")
    usulan = (
        db.query(FollowupRecommendation)
        .filter(FollowupRecommendation.report_id == r.id)
        .order_by(FollowupRecommendation.id.desc())
        .first()
    )
    return {
        "id": r.id,
        "registration_id": r.registration_id,
        "nama_klien": r.nama_klien,
        "nim_nip": r.nim_nip,
        "konselor": r.petugas.nama if r.petugas else (r.petugas_nama or "-"),
        "unit_penugasan": r.unit_penugasan,
        "tanggal_pelaksanaan": r.tanggal_pelaksanaan.isoformat(),
        "waktu_pelaksanaan": r.waktu_pelaksanaan,
        "jenis_pelaksanaan": r.jenis_pelaksanaan,
        "permasalahan_inti": r.permasalahan_inti,
        "permasalahan_inti_lain": r.permasalahan_inti_lain,
        "gambaran_permasalahan": r.gambaran_permasalahan,
        "penanganan_dilakukan": r.penanganan_dilakukan,
        "saran_diberikan": r.saran_diberikan,
        "tindak_lanjut": r.tindak_lanjut,
        "alasan_tindak_lanjut": r.alasan_tindak_lanjut,
        "rekomendasi_tindak_lanjut": r.rekomendasi_tindak_lanjut,
        "klien_masuk_antrean_lagi": r.klien_masuk_antrean_lagi,
        "konselor_sama": r.konselor_sama,
        "rekomendasi_ganti_konselor": r.rekomendasi_ganti_konselor,
        "alasan_ganti_konselor": r.alasan_ganti_konselor,
        "status": r.status,
        "catatan_admin": r.catatan_admin,
        "rekomendasi": (
            {"id": usulan.id, "status": usulan.status, "keputusan_catatan": usulan.keputusan_catatan}
            if usulan else None
        ),
        "riwayat_revisi": [
            {
                "revisi_no": rev.revisi_no,
                "keterangan": rev.keterangan,
                "editor": rev.editor_nama,
                "created_at": iso_utc(rev.created_at),
            }
            for rev in r.revisions
        ],
        "created_at": iso_utc(r.created_at),
    }


@router.get("/reports/{report_id}/pdf")
def unduh_pdf_laporan(
    report_id: int,
    admin=Depends(require_roles(ROLES_MANAJEMEN_LAYANAN)),
    db: Session = Depends(get_db),
):
    """Unduh laporan evaluasi dalam bentuk PDF (arsip resmi)."""
    r = (
        db.query(CounselingReport)
        .options(joinedload(CounselingReport.petugas))
        .filter(CounselingReport.id == report_id)
        .first()
    )
    if not r:
        raise HTTPException(404, "Laporan tidak ditemukan.")
    usulan = (
        db.query(FollowupRecommendation)
        .filter(FollowupRecommendation.report_id == r.id)
        .order_by(FollowupRecommendation.id.desc())
        .first()
    )
    pdf_bytes = build_report_pdf(
        r,
        recommendation=usulan,
        revisions=list(r.revisions),
        dibuat_oleh=f"{admin.nama_lengkap or admin.username} (admin)",
    )
    catat_audit(db, admin, "UNDUH_PDF_LAPORAN", target=f"registration:{r.registration_id}",
                detail=f"laporan={r.id}")
    db.commit()
    filename = f"Laporan_Konseling_LP-{r.id:05d}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------- persetujuan tindak lanjut
STATUS_REKOMENDASI = ["menunggu_keputusan", "disetujui", "ditolak", "selesai_ditindaklanjuti"]
STATUS_REKOM_LABELS = {
    "menunggu_keputusan": "Menunggu Keputusan Admin",
    "disetujui": "Disetujui",
    "ditolak": "Ditolak",
    "selesai_ditindaklanjuti": "Selesai Ditindaklanjuti",
}


def _serialize_rekomendasi(rec: FollowupRecommendation) -> dict:
    """Serializer bersama daftar & detail rekomendasi tindak lanjut."""
    report = rec.report
    schedule = report.schedule if report else None
    return {
        "id": rec.id,
        "registration_id": rec.registration_id,
        "report_id": rec.report_id,
        "nama_klien": rec.registration.nama if rec.registration else (report.nama_klien if report else "-"),
        "nim_nip": report.nim_nip if report else (rec.registration.nim if rec.registration else None),
        "konselor_pengusul": rec.petugas_nama or (rec.petugas.nama if rec.petugas else "-"),
        "tanggal_pelaksanaan": (
            report.tanggal_pelaksanaan.isoformat() if report and report.tanggal_pelaksanaan
            else (schedule.tanggal.isoformat() if schedule else None)
        ),
        "jenis_pelaksanaan": report.jenis_pelaksanaan if report else (schedule.metode if schedule else None),
        "alasan_tindak_lanjut": rec.alasan_tindak_lanjut,
        "rekomendasi_tindak_lanjut": rec.rekomendasi_tindak_lanjut,
        "klien_masuk_antrean_lagi": rec.klien_masuk_antrean_lagi,
        "konselor_sama": rec.konselor_sama,
        "rekomendasi_ganti_konselor": rec.rekomendasi_ganti_konselor,
        "alasan_ganti_konselor": rec.alasan_ganti_konselor,
        "status": rec.status,
        "status_label": STATUS_REKOM_LABELS.get(rec.status, rec.status),
        "keputusan": {
            "catatan": rec.keputusan_catatan,
            "konselor_berikutnya_id": rec.konselor_berikutnya_id,
            "konselor_berikutnya_nama": (
                rec.konselor_berikutnya.nama if rec.konselor_berikutnya else None
            ),
            "tanggal_tindak_lanjut": (
                rec.tanggal_tindak_lanjut.isoformat() if rec.tanggal_tindak_lanjut else None
            ),
            "jam_tindak_lanjut": rec.jam_tindak_lanjut,
            "masuk_antrean_kembali": rec.masuk_antrean_kembali,
            "decided_by": rec.decider.nama_lengkap or rec.decider.username if rec.decider else None,
            "decided_at": iso_utc(rec.decided_at) if rec.decided_at else None,
        },
        "created_at": iso_utc(rec.created_at),
        "updated_at": iso_utc(rec.updated_at),
    }


class KeputusanTindakLanjut(BaseModel):
    """Keputusan admin atas rekomendasi tindak lanjut konselor.

    keputusan              : setujui | tolak
    catatan_keputusan      : catatan admin (wajib bila menolak)
    konselor_berikutnya_id : konselor penangani berikutnya (bila konselor diganti)
    tanggal/jam_tindak_lanjut + buat_jadwal : tentukan jadwal tindak lanjut sekaligus
    masukkan_antrean_kembali : klien masuk kembali ke antrean (default usulan konselor)
    """
    keputusan: str = Field(pattern="^(setujui|tolak)$")
    catatan_keputusan: str | None = Field(default=None, max_length=2000)
    konselor_berikutnya_id: int | None = None
    tanggal_tindak_lanjut: date | None = None
    jam_tindak_lanjut: str | None = Field(default=None, pattern=r"^\d{1,2}:\d{2}$")
    buat_jadwal: bool = False
    masukkan_antrean_kembali: bool | None = None


@router.get("/tindak-lanjut")
def list_rekomendasi_tindak_lanjut(
    status: str | None = Query(default=None, pattern="^(menunggu_keputusan|disetujui|ditolak|selesai_ditindaklanjuti)$"),
    admin=Depends(require_roles(ROLES_MANAJEMEN_LAYANAN)),
    db: Session = Depends(get_db),
):
    """Daftar rekomendasi tindak lanjut dari konselor (menu khusus admin)."""
    query = (
        db.query(FollowupRecommendation)
        .options(
            joinedload(FollowupRecommendation.registration),
            joinedload(FollowupRecommendation.report),
            joinedload(FollowupRecommendation.petugas),
            joinedload(FollowupRecommendation.konselor_berikutnya),
        )
        .order_by(FollowupRecommendation.id.desc())
    )
    if status:
        query = query.filter(FollowupRecommendation.status == status)
    rows = query.all()
    ringkas = {s: 0 for s in STATUS_REKOMENDASI}
    for rec in db.query(FollowupRecommendation.status).all():
        ringkas[rec.status] = ringkas.get(rec.status, 0) + 1
    return {
        "ringkasan": ringkas,
        "total": len(rows),
        "items": [_serialize_rekomendasi(r) for r in rows],
    }


@router.get("/tindak-lanjut/{rec_id}")
def detail_rekomendasi_tindak_lanjut(
    rec_id: int,
    admin=Depends(require_roles(ROLES_MANAJEMEN_LAYANAN)),
    db: Session = Depends(get_db),
):
    """Detail rekomendasi tindak lanjut (termasuk ringkasan laporan asal)."""
    rec = db.get(FollowupRecommendation, rec_id)
    if not rec:
        raise HTTPException(404, "Rekomendasi tindak lanjut tidak ditemukan.")
    data = _serialize_rekomendasi(rec)
    if rec.report:
        data["laporan"] = {
            "id": rec.report.id,
            "permasalahan_inti": rec.report.permasalahan_inti,
            "gambaran_permasalahan": rec.report.gambaran_permasalahan,
            "penanganan_dilakukan": rec.report.penanganan_dilakukan,
            "saran_diberikan": rec.report.saran_diberikan,
            "tindak_lanjut": rec.report.tindak_lanjut,
        }
    followup = db.query(Followup).filter(
        Followup.registration_id == rec.registration_id
    ).first()
    data["status_kasus"] = followup.status if followup else None
    data["petugas_kasus"] = (
        followup.petugas.nama if followup and followup.petugas else None
    )
    return data


@router.patch("/tindak-lanjut/{rec_id}/keputusan")
def putuskan_tindak_lanjut(
    rec_id: int,
    payload: KeputusanTindakLanjut,
    admin=Depends(require_roles(ROLES_MANAJEMEN_LAYANAN)),
    db: Session = Depends(get_db),
):
    """Admin menyetujui/menolak rekomendasi tindak lanjut.

    Persetujuan HANYA berlaku untuk rekomendasi tindak lanjut, bukan untuk
    laporan evaluasi konselor. Bila disetujui:
    - klien dapat dimasukkan kembali ke antrean (status menunggu_penjadwalan),
    - konselor berikutnya dapat ditentukan (konselor sama / diganti),
    - jadwal tindak lanjut dapat dibuat langsung (Schedule baru).
    """
    rec = db.get(FollowupRecommendation, rec_id)
    if not rec:
        raise HTTPException(404, "Rekomendasi tindak lanjut tidak ditemukan.")
    if rec.status != "menunggu_keputusan":
        raise HTTPException(409, "Rekomendasi ini sudah diputuskan sebelumnya.")

    if payload.keputusan == "tolak" and not (payload.catatan_keputusan or "").strip():
        raise HTTPException(422, "Penolakan wajib disertai catatan keputusan.")

    konselor_baru = None
    if payload.konselor_berikutnya_id is not None:
        konselor_baru = db.get(Petugas, payload.konselor_berikutnya_id)
        if not konselor_baru:
            raise HTTPException(404, "Konselor berikutnya tidak ditemukan.")
        if not konselor_baru.aktif:
            raise HTTPException(422, "Konselor berikutnya tidak aktif.")

    followup = db.query(Followup).filter(
        Followup.registration_id == rec.registration_id
    ).first()

    rec.keputusan_catatan = (payload.catatan_keputusan or "").strip() or None
    rec.konselor_berikutnya_id = payload.konselor_berikutnya_id
    rec.tanggal_tindak_lanjut = payload.tanggal_tindak_lanjut
    rec.jam_tindak_lanjut = payload.jam_tindak_lanjut
    rec.decided_by = admin.id
    rec.decided_at = utcnow()
    rec.updated_at = utcnow()

    jadwal_dibuat = None
    if payload.keputusan == "setujui":
        rec.status = "disetujui"
        masuk_antrean = (
            payload.masukkan_antrean_kembali
            if payload.masukkan_antrean_kembali is not None
            else bool(rec.klien_masuk_antrean_lagi)
        )
        rec.masuk_antrean_kembali = masuk_antrean

        if masuk_antrean and followup is not None:
            # Konselor mengusulkan pergantian tapi admin belum memilih ganti -> wajib pilih.
            if rec.konselor_sama is False and konselor_baru is None and payload.konselor_berikutnya_id is None:
                raise HTTPException(
                    422,
                    "Konselor mengusulkan pergantian konselor. Pilih konselor berikutnya, "
                    "atau pertahankan konselor lama dengan mengisi pilihan manual.",
                )
            # Konselor berikutnya: pilihan admin > konselor pengusul (bila tetap sama).
            petugas_tujuan = konselor_baru or rec.petugas
            if petugas_tujuan is not None:
                followup.petugas_id = petugas_tujuan.id
                rec.konselor_berikutnya_id = petugas_tujuan.id  # catat siapa menangani lanjutan
            followup.status = "menunggu_penjadwalan"
            followup.assigned_admin_id = admin.id
            followup.updated_at = utcnow()

            if payload.buat_jadwal and payload.tanggal_tindak_lanjut and payload.jam_tindak_lanjut:
                if petugas_tujuan is None:
                    raise HTTPException(422, "Jadwal tindak lanjut butuh konselor penangani.")
                jenis_laporan = rec.report.jenis_pelaksanaan if rec.report else None
                jadwal = Schedule(
                    registration_id=rec.registration_id,
                    petugas_id=petugas_tujuan.id,
                    tanggal=payload.tanggal_tindak_lanjut,
                    jam_mulai=payload.jam_tindak_lanjut,
                    metode="Online" if jenis_laporan == "Online" else "Tatap Muka",
                    lokasi=None,
                    catatan=f"Sesi tindak lanjut dari rekomendasi #{rec.id}",
                    status="terjadwal",
                    created_by=admin.id,
                )
                db.add(jadwal)
                db.flush()
                jadwal_dibuat = jadwal.id
                followup.status = "dijadwalkan"
    else:
        rec.status = "ditolak"
        rec.masuk_antrean_kembali = False

    catat_audit(
        db, admin, "KEPUTUSAN_TINDAK_LANJUT", target=f"registration:{rec.registration_id}",
        detail=(
            f"rekomendasi={rec.id} keputusan={rec.status}"
            + (f" jadwal={jadwal_dibuat}" if jadwal_dibuat else "")
        ),
    )
    db.commit()
    logger.info("TINDAK-LANJUT diputuskan (rec=%s, %s).", rec.id, rec.status)
    return {
        "id": rec.id,
        "status": rec.status,
        "status_label": STATUS_REKOM_LABELS.get(rec.status, rec.status),
        "jadwal_dibuat": jadwal_dibuat,
        "status_kasus": followup.status if followup else None,
        "pesan": "Keputusan tersimpan dan tercatat pada riwayat penanganan klien.",
    }


@router.patch("/tindak-lanjut/{rec_id}/selesai")
def tandai_selesai_tindak_lanjut(
    rec_id: int,
    admin=Depends(require_roles(ROLES_MANAJEMEN_LAYANAN)),
    db: Session = Depends(get_db),
):
    """Tandai tindak lanjut yang disetujui sebagai selesai ditindaklanjuti."""
    rec = db.get(FollowupRecommendation, rec_id)
    if not rec:
        raise HTTPException(404, "Rekomendasi tindak lanjut tidak ditemukan.")
    if rec.status != "disetujui":
        raise HTTPException(409, "Hanya rekomendasi berstatus Disetujui yang dapat ditandai selesai.")
    rec.status = "selesai_ditindaklanjuti"
    rec.updated_at = utcnow()
    followup = db.query(Followup).filter(
        Followup.registration_id == rec.registration_id
    ).first()
    if followup is not None and followup.status in ("perlu_tindak_lanjut", "menunggu_penjadwalan"):
        followup.status = "selesai"
        followup.updated_at = utcnow()
    catat_audit(db, admin, "TINDAK_LANJUT_SELESAI", target=f"registration:{rec.registration_id}",
                detail=f"rekomendasi={rec.id}")
    db.commit()
    return {
        "id": rec.id,
        "status": rec.status,
        "status_label": STATUS_REKOM_LABELS["selesai_ditindaklanjuti"],
        "pesan": "Tindak lanjut ditandai selesai.",
    }


@router.get("/registrations/{registration_id}/riwayat")
def riwayat_penanganan(
    registration_id: int,
    admin=Depends(require_roles(ROLES_MANAJEMEN_LAYANAN)),
    db: Session = Depends(get_db),
):
    """Riwayat penanganan klien: audit log + jadwal + laporan konselor."""
    from ..models import AuditLog, Petugas  # noqa: F401

    reg = db.get(Registration, registration_id)
    if not reg:
        raise HTTPException(404, "Pendaftaran tidak ditemukan.")

    audit = (
        db.query(AuditLog)
        .filter(AuditLog.target == f"registration:{registration_id}")
        .order_by(AuditLog.id.desc())
        .limit(100)
        .all()
    )
    jadwal = (
        db.query(Schedule).filter(Schedule.registration_id == registration_id)
        .order_by(Schedule.tanggal.desc()).all()
    )
    laporan = (
        db.query(CounselingReport).filter(CounselingReport.registration_id == registration_id)
        .order_by(CounselingReport.id.desc()).all()
    )
    return {
        "registration_id": registration_id,
        "riwayat": [
            {
                "waktu": iso_utc(a.created_at),
                "aktor": a.actor_username,
                "role": a.actor_role,
                "aksi": a.action,
                "detail": a.detail,
            }
            for a in audit
        ],
        "jadwal": [
            {
                "id": s.id,
                "tanggal": s.tanggal.isoformat(),
                "jam_mulai": s.jam_mulai,
                "metode": s.metode,
                "status": s.status,
                "konselor": s.petugas.nama if s.petugas else None,
            }
            for s in jadwal
        ],
        "laporan": [
            {
                "id": r.id,
                "tanggal_pelaksanaan": r.tanggal_pelaksanaan.isoformat(),
                "permasalahan_inti": r.permasalahan_inti,
                "tindak_lanjut": r.tindak_lanjut,
                "status": r.status,
            }
            for r in laporan
        ],
    }


# ---------------------------------------------------------------- ekspor data
def _rows_ekspor(db: Session, params: dict):
    query = (
        db.query(Registration, Followup, Dass21Response)
        .outerjoin(Followup, Followup.registration_id == Registration.id)
        .outerjoin(Dass21Response, Dass21Response.registration_id == Registration.id)
        .order_by(Registration.created_at.asc())
    )
    query, risiko_filter = _terapkan_filter(
        query,
        params.get("date_from"), params.get("date_to"), params.get("bulan"),
        params.get("tahun"), params.get("fakultas"), params.get("prodi"),
        params.get("status_pengguna"), params.get("jenis_layanan"),
        params.get("status"), params.get("petugas_id"),
    )
    rows = query.all()
    if risiko_filter:
        rows = [
            (reg, fu, d) for reg, fu, d in rows
            if layanan_service.tingkat_risiko(reg, d, fu) == risiko_filter
        ]
    return rows


HEADER_EKSPOR = [
    "id", "tanggal_daftar", "nama", "identitas", "status_pengguna", "fakultas",
    "program_studi", "jenis_kelamin", "no_whatsapp", "no_telepon_darurat",
    "jenis_layanan", "status_antrean", "konselor", "tingkat_risiko",
    "skor_depresi", "skor_kecemasan", "skor_stres",
]


def _baris_ekspor(reg, fu, d):
    risiko = layanan_service.tingkat_risiko(reg, d, fu)
    return [
        reg.id, iso_utc(reg.created_at), reg.nama, layanan_service.identitas_klien(reg),
        (reg.status_pengguna or "mahasiswa"), layanan_service.fakultas_label(reg),
        reg.program_studi or "", reg.jenis_kelamin or "",
        reg.no_whatsapp or reg.kontak, reg.no_telepon_darurat or "",
        reg.jenis_layanan, (fu.status if fu else "menunggu_ditinjau"),
        (fu.petugas.nama if fu and fu.petugas else ""),
        layanan_service.RISIKO_LABEL.get(risiko, risiko),
        d.skor_depresi if d else "", d.skor_kecemasan if d else "", d.skor_stres if d else "",
    ]


@router.get("/export/data")
def ekspor_data(
    format: str = Query(default="csv", pattern="^(csv|xlsx)$"),
    tipe: str = Query(default="registrations", pattern="^(registrations|konseling|statistik)$"),
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    bulan: str | None = Query(default=None),
    tahun: int | None = Query(default=None),
    fakultas: str | None = Query(default=None),
    prodi: str | None = Query(default=None),
    status_pengguna: str | None = Query(default=None),
    jenis_layanan: str | None = Query(default=None),
    status: str | None = Query(default=None),
    risiko: str | None = Query(default=None),
    petugas_id: int | None = Query(default=None),
    admin=Depends(require_roles(ROLES_MANAJEMEN_LAYANAN)),
    db: Session = Depends(get_db),
):
    """Ekspor data terfilter: seluruh data atau hasil filter (CSV/XLSX).

    - tipe=registrations : seluruh pendaftaran + status antrean.
    - tipe=konseling     : riwayat jadwal sesi konseling.
    - tipe=statistik     : ringkasan agregat per fakultas/risiko/layanan.
    Setiap ekspor dicatat di audit log (tanpa isi data sensitif).
    """
    params = {
        "date_from": date_from, "date_to": date_to, "bulan": bulan, "tahun": tahun,
        "fakultas": fakultas, "prodi": prodi, "status_pengguna": status_pengguna,
        "jenis_layanan": jenis_layanan, "status": status, "petugas_id": petugas_id,
        "risiko": risiko,
    }

    if tipe == "registrations":
        rows = _rows_ekspor(db, params)
        data = [HEADER_EKSPOR] + [_baris_ekspor(r, f, d) for r, f, d in rows]
        nama_file = "data_pengguna"
    elif tipe == "konseling":
        q = (
            db.query(Schedule)
            .options(joinedload(Schedule.registration), joinedload(Schedule.petugas))
            .order_by(Schedule.tanggal.asc())
        )
        if params.get("date_from") or params.get("date_to"):
            try:
                if params.get("date_from"):
                    q = q.filter(Schedule.tanggal >= datetime.strptime(params["date_from"], "%Y-%m-%d").date())
                if params.get("date_to"):
                    q = q.filter(Schedule.tanggal <= datetime.strptime(params["date_to"], "%Y-%m-%d").date())
            except ValueError:
                raise HTTPException(422, "Format tanggal harus YYYY-MM-DD.")
        data = [[
            "schedule_id", "tanggal", "jam_mulai", "durasi_menit", "metode", "lokasi",
            "status", "klien", "identitas", "konselor",
        ]] + [
            [
                s.id, s.tanggal.isoformat(), s.jam_mulai, s.durasi_menit, s.metode,
                s.lokasi or "", s.status,
                s.registration.nama if s.registration else "-",
                layanan_service.identitas_klien(s.registration) if s.registration else "-",
                s.petugas.nama if s.petugas else "-",
            ]
            for s in q.all()
        ]
        nama_file = "riwayat_konseling"
    else:  # statistik
        data = [["kategori", "jenis_statistik", "label", "jumlah"]]
        for jenis in ("fakultas", "risiko", "jenis_layanan", "status_pengguna", "status_antrean"):
            for x in _seri_statistik(db, jenis, date_from, date_to, bulan, tahun, fakultas, risiko):
                data.append(["statistik", jenis, x["label"], x["jumlah"]])
        nama_file = "statistik"

    catat_audit(db, admin, "EKSPOR_DATA", target=f"ekspor:{tipe}",
                detail=f"format={format} baris={len(data) - 1}")
    db.commit()

    if format == "csv":
        buf = io.StringIO()
        buf.write("\ufeff")
        w = csv.writer(buf)
        w.writerows(data)
        return Response(
            content=buf.getvalue(),
            media_type="text/csv; charset=utf-8",
            headers={"Content-Disposition": f'attachment; filename="{nama_file}.csv"'},
        )

    # XLSX via openpyxl
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill

    wb = Workbook()
    ws = wb.active
    ws.title = nama_file[:31]
    header_fill = PatternFill("solid", fgColor="F0EAFA")
    for i, baris in enumerate(data):
        ws.append(baris)
        if i == 0:
            for c in ws[i + 1]:
                c.font = Font(bold=True)
                c.fill = header_fill
    # lebar kolom sederhana
    for col in ws.columns:
        panjang = max((len(str(c.value)) for c in col if c.value is not None), default=8)
        ws.column_dimensions[col[0].column_letter].width = min(max(panjang + 2, 10), 40)

    out = io.BytesIO()
    wb.save(out)
    return Response(
        content=out.getvalue(),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="{nama_file}.xlsx"'},
    )
