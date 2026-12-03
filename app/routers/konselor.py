"""Endpoint dashboard & laporan konselor (role 'konselor').

Prinsip akses data: konselor HANYA dapat melihat klien yang ditugaskan
kepadanya (Followup.petugas_id == petugas milik akun konselor ini).

Alur laporan evaluasi (revisi v3): laporan yang dikirim konselor LANGSUNG
tersimpan sebagai arsip (status 'terkirim') tanpa memerlukan persetujuan
admin. Rekomendasi tindak lanjut otomatis dibuat pada FollowupRecommendation
dan diputuskan admin lewat menu Persetujuan Tindak Lanjut. Konselor dapat
merevisi laporannya sendiri; setiap revisi disimpan sebagai riwayat.
"""
import json
import logging
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, joinedload

from ..database import get_db
from ..models import (
    CounselingReport,
    CounselingReportRevision,
    Dass21Response,
    Followup,
    FollowupRecommendation,
    Registration,
    Schedule,
)
from ..services import layanan as layanan_service
from ..services import scheduling as sched_service
from ..services.dass21_scoring import SEVERITY_DISCLAIMER, classify_subscale
from ..services.options import JENIS_PELAKSANAAN, PERMASALAHAN_INTI
from ..services.report_pdf import build_report_pdf
from ..utils import iso_utc, utcnow
from .deps import ROLE_LABELS, catat_audit, get_current_konselor

router = APIRouter(prefix="/api/konselor", tags=["Konselor"])
logger = logging.getLogger("app.konselor")


def _petugas_akun(db: Session, user):
    """Baris petugas milik akun konselor (dibuat saat akun dibuat admin)."""
    from ..models import Petugas

    petugas = db.query(Petugas).filter(Petugas.user_id == user.id).first()
    if not petugas:
        raise HTTPException(
            403,
            "Akun konselor belum terhubung ke data penugasan. Hubungi admin UPA BK.",
        )
    return petugas


@router.get("/me")
def profil_saya(user=Depends(get_current_konselor), db: Session = Depends(get_db)):
    petugas = _petugas_akun(db, user)
    return {
        "username": user.username,
        "role": user.role,
        "role_label": ROLE_LABELS.get(user.role, user.role),
        "nama_lengkap": user.nama_lengkap,
        "email": user.email,
        "petugas_id": petugas.id,
        "unit_penugasan": petugas.unit_penugasan,
        "peran": petugas.peran,
        "aktif": petugas.aktif,
    }


def _klien_ditugaskan(db: Session, petugas_id: int):
    """Semua kasus yang ditugaskan ke konselor ini (join followup+dass)."""
    return (
        db.query(Registration, Followup, Dass21Response)
        .join(Followup, Followup.registration_id == Registration.id)
        .outerjoin(Dass21Response, Dass21Response.registration_id == Registration.id)
        .filter(Followup.petugas_id == petugas_id)
        .order_by(Registration.created_at.asc())
        .all()
    )


@router.get("/dashboard")
def dashboard(user=Depends(get_current_konselor), db: Session = Depends(get_db)):
    """Dashboard konselor: jadwal, klien ditugaskan, riwayat, tindak lanjut."""
    petugas = _petugas_akun(db, user)
    hari_ini = sched_service.wib_today()

    jadwal_rows = (
        db.query(Schedule)
        .options(joinedload(Schedule.registration))
        .filter(Schedule.petugas_id == petugas.id, Schedule.tanggal >= hari_ini,
                Schedule.status.in_(("terjadwal", "ditunda")))
        .order_by(Schedule.tanggal.asc(), Schedule.jam_mulai.asc())
        .all()
    )
    riwayat_jadwal = (
        db.query(Schedule)
        .options(joinedload(Schedule.registration))
        .filter(Schedule.petugas_id == petugas.id, Schedule.status.in_(("selesai", "dibatalkan")))
        .order_by(Schedule.tanggal.desc())
        .limit(20)
        .all()
    )

    klien_items, perlu_tl = [], []
    for reg, followup, dass in _klien_ditugaskan(db, petugas.id):
        status = followup.status if followup else "menunggu_ditinjau"
        item = {
            "registration_id": reg.id,
            "nama": reg.nama,
            "identitas": layanan_service.identitas_klien(reg),
            "status_pengguna": reg.status_pengguna or "mahasiswa",
            "fakultas": layanan_service.fakultas_label(reg),
            "program_studi": reg.program_studi,
            "jenis_layanan": reg.jenis_layanan,
            "tingkat_risiko": layanan_service.tingkat_risiko(reg, dass, followup),
            "status": status,
            "tanggal_daftar": iso_utc(reg.created_at),
        }
        klien_items.append(item)
        if status in ("perlu_tindak_lanjut", "perlu_ditinjau_segera"):
            perlu_tl.append(item)

    laporan_rows = (
        db.query(CounselingReport)
        .filter(CounselingReport.petugas_id == petugas.id)
        .order_by(CounselingReport.id.desc())
        .all()
    )
    return {
        "hari_ini": hari_ini.isoformat(),
        "unit_penugasan": petugas.unit_penugasan,
        "jadwal_mendatang": [
            {
                "schedule_id": s.id,
                "registration_id": s.registration_id,
                "nama": s.registration.nama if s.registration else "-",
                "tanggal": s.tanggal.isoformat(),
                "jam_mulai": s.jam_mulai,
                "durasi_menit": s.durasi_menit,
                "metode": s.metode,
                "lokasi": s.lokasi,
                "status": s.status,
                "sudah_dilaporkan": db.query(CounselingReport.id)
                .filter(CounselingReport.schedule_id == s.id).count() > 0,
            }
            for s in jadwal_rows
        ],
        "klien_ditugaskan": klien_items,
        "klien_perlu_tindak_lanjut": perlu_tl,
        "riwayat_konseling": [
            {
                "schedule_id": s.id,
                "nama": s.registration.nama if s.registration else "-",
                "tanggal": s.tanggal.isoformat(),
                "jam_mulai": s.jam_mulai,
                "status": s.status,
            }
            for s in riwayat_jadwal
        ],
        "laporan_saya": [
            {
                "id": r.id,
                "nama_klien": r.nama_klien,
                "tanggal_pelaksanaan": r.tanggal_pelaksanaan.isoformat(),
                "status": r.status,
                "catatan_admin": r.catatan_admin,
            }
            for r in laporan_rows
        ],
    }


@router.get("/klien/{registration_id}")
def detail_klien(
    registration_id: int,
    user=Depends(get_current_konselor),
    db: Session = Depends(get_db),
):
    """Detail klien - HANYA bila ditugaskan ke konselor ini (privasi data)."""
    petugas = _petugas_akun(db, user)
    followup = (
        db.query(Followup)
        .filter(Followup.registration_id == registration_id, Followup.petugas_id == petugas.id)
        .first()
    )
    if not followup:
        raise HTTPException(403, "Klien ini tidak ditugaskan kepada Anda.")
    reg = followup.registration
    dass = reg.dass21
    dass_payload = None
    if dass:
        dass_payload = {
            "skor": {
                "depresi": dass.skor_depresi,
                "kecemasan": dass.skor_kecemasan,
                "stres": dass.skor_stres,
            },
            "kategori_umum": {
                "depresi": classify_subscale("depresi", dass.skor_depresi),
                "kecemasan": classify_subscale("kecemasan", dass.skor_kecemasan),
                "stres": classify_subscale("stres", dass.skor_stres),
            },
            "catatan_kategori": SEVERITY_DISCLAIMER,
        }
    jadwal = (
        db.query(Schedule).filter(Schedule.registration_id == reg.id)
        .order_by(Schedule.tanggal.desc()).all()
    )
    return {
        "registration_id": reg.id,
        "nama": reg.nama,
        "identitas": layanan_service.identitas_klien(reg),
        "status_pengguna": reg.status_pengguna or "mahasiswa",
        "fakultas": layanan_service.fakultas_label(reg),
        "program_studi": reg.program_studi,
        "jenis_kelamin": reg.jenis_kelamin,
        "jenis_layanan": reg.jenis_layanan,
        "keluhan": reg.keluhan,
        "status": followup.status,
        "dass21": dass_payload,
        "jadwal": [
            {
                "id": s.id,
                "tanggal": s.tanggal.isoformat(),
                "jam_mulai": s.jam_mulai,
                "metode": s.metode,
                "lokasi": s.lokasi,
                "status": s.status,
            }
            for s in jadwal
        ],
        "meta_akses": "Data klien hanya dapat diakses oleh konselor yang ditugaskan.",
    }


# ---------------------------------------------------------------- formulir laporan
class LaporanKonseling(BaseModel):
    """Payload formulir laporan pelaksanaan konseling (dari dashboard konselor)."""

    registration_id: int
    schedule_id: int | None = None
    tanggal_pelaksanaan: date
    waktu_pelaksanaan: str = Field(pattern=r"^\d{1,2}:\d{2}$")
    jenis_pelaksanaan: str
    permasalahan_inti: str
    permasalahan_inti_lain: str | None = Field(default=None, max_length=120)
    gambaran_permasalahan: str = Field(min_length=5, max_length=8000)
    penanganan_dilakukan: str = Field(min_length=5, max_length=8000)
    saran_diberikan: str = Field(min_length=5, max_length=8000)
    tindak_lanjut: str = Field(pattern="^(ya|tidak)$")
    alasan_tindak_lanjut: str | None = Field(default=None, max_length=4000)
    rekomendasi_tindak_lanjut: str | None = Field(default=None, max_length=4000)
    klien_masuk_antrean_lagi: bool | None = None
    konselor_sama: bool | None = None
    alasan_ganti_konselor: str | None = Field(default=None, max_length=2000)


class RevisiLaporan(BaseModel):
    """Payload revisi laporan oleh konselor penulis (riwayat tetap disimpan)."""

    tanggal_pelaksanaan: date
    waktu_pelaksanaan: str = Field(pattern=r"^\d{1,2}:\d{2}$")
    jenis_pelaksanaan: str
    permasalahan_inti: str
    permasalahan_inti_lain: str | None = Field(default=None, max_length=120)
    gambaran_permasalahan: str = Field(min_length=5, max_length=8000)
    penanganan_dilakukan: str = Field(min_length=5, max_length=8000)
    saran_diberikan: str = Field(min_length=5, max_length=8000)
    tindak_lanjut: str = Field(pattern="^(ya|tidak)$")
    alasan_tindak_lanjut: str | None = Field(default=None, max_length=4000)
    rekomendasi_tindak_lanjut: str | None = Field(default=None, max_length=4000)
    klien_masuk_antrean_lagi: bool | None = None
    konselor_sama: bool | None = None
    alasan_ganti_konselor: str | None = Field(default=None, max_length=2000)
    keterangan_revisi: str | None = Field(default=None, max_length=500)


def _validasi_isi(payload) -> None:
    """Validasi bersama isi laporan baru & revisi."""
    if payload.jenis_pelaksanaan not in JENIS_PELAKSANAAN:
        raise HTTPException(422, "Jenis pelaksanaan harus: " + ", ".join(JENIS_PELAKSANAAN) + ".")
    if payload.permasalahan_inti not in PERMASALAHAN_INTI:
        raise HTTPException(422, "Permasalahan inti tidak dikenal.")
    if payload.permasalahan_inti == "Lainnya" and not (payload.permasalahan_inti_lain or "").strip():
        raise HTTPException(422, "Pilih 'Lainnya' wajib diisi manual.")

    if payload.tindak_lanjut == "ya":
        if not (payload.alasan_tindak_lanjut or "").strip():
            raise HTTPException(422, "Alasan membutuhkan tindak lanjut wajib diisi.")
        if not (payload.rekomendasi_tindak_lanjut or "").strip():
            raise HTTPException(422, "Rekomendasi tindak lanjut wajib diisi.")
        if payload.klien_masuk_antrean_lagi is None:
            raise HTTPException(422, "Tentukan apakah klien perlu masuk kembali ke antrean.")
        if payload.klien_masuk_antrean_lagi and payload.konselor_sama is None:
            raise HTTPException(422, "Tentukan apakah klien tetap ditangani konselor yang sama.")


def _buat_atau_sesuaikan_rekomendasi(
    db: Session,
    laporan: CounselingReport,
    payload,
    petugas,
) -> FollowupRecommendation | None:
    """Sinkronisasi usulan tindak lanjut dengan isi laporan terbaru.

    - tindak_lanjut=ya  : buat/ubah usulan (hanya bila masih menunggu keputusan
      admin - usulan yang sudah diputuskan tidak disentuh).
    - tindak_lanjut=tidak: usulan yang masih menunggu dibatalkan otomatis
      (status ditolak, catatan jelas); usulan yang sudah diputuskan tetap.
    """
    eksisting = (
        db.query(FollowupRecommendation)
        .filter(FollowupRecommendation.report_id == laporan.id)
        .order_by(FollowupRecommendation.id.desc())
        .first()
    )

    if payload.tindak_lanjut != "ya":
        if eksisting and eksisting.status == "menunggu_keputusan":
            eksisting.status = "ditolak"
            eksisting.keputusan_catatan = (
                "Dibatalkan otomatis: konselor merevisi laporan tanpa tindak lanjut."
            )
            eksisting.decided_at = utcnow()
            eksisting.updated_at = utcnow()
        return eksisting

    ganti = payload.konselor_sama is False
    if eksisting and eksisting.status == "menunggu_keputusan":
        eksisting.alasan_tindak_lanjut = payload.alasan_tindak_lanjut.strip()
        eksisting.rekomendasi_tindak_lanjut = payload.rekomendasi_tindak_lanjut.strip()
        eksisting.klien_masuk_antrean_lagi = bool(payload.klien_masuk_antrean_lagi)
        eksisting.konselor_sama = payload.konselor_sama
        eksisting.rekomendasi_ganti_konselor = ganti
        eksisting.alasan_ganti_konselor = (payload.alasan_ganti_konselor or "").strip() or None
        eksisting.updated_at = utcnow()
        return eksisting
    if eksisting:  # sudah diputuskan admin - buat usulan baru atas revisi ini
        usulan = FollowupRecommendation(
            registration_id=laporan.registration_id,
            report_id=laporan.id,
            petugas_id=petugas.id,
            petugas_nama=petugas.nama,
            alasan_tindak_lanjut=payload.alasan_tindak_lanjut.strip(),
            rekomendasi_tindak_lanjut=payload.rekomendasi_tindak_lanjut.strip(),
            klien_masuk_antrean_lagi=bool(payload.klien_masuk_antrean_lagi),
            konselor_sama=payload.konselor_sama,
            rekomendasi_ganti_konselor=ganti,
            alasan_ganti_konselor=(payload.alasan_ganti_konselor or "").strip() or None,
        )
        db.add(usulan)
        return usulan

    usulan = FollowupRecommendation(
        registration_id=laporan.registration_id,
        report_id=laporan.id,
        petugas_id=petugas.id,
        petugas_nama=petugas.nama,
        alasan_tindak_lanjut=payload.alasan_tindak_lanjut.strip(),
        rekomendasi_tindak_lanjut=payload.rekomendasi_tindak_lanjut.strip(),
        klien_masuk_antrean_lagi=bool(payload.klien_masuk_antrean_lagi),
        konselor_sama=payload.konselor_sama,
        rekomendasi_ganti_konselor=ganti,
        alasan_ganti_konselor=(payload.alasan_ganti_konselor or "").strip() or None,
    )
    db.add(usulan)
    return usulan


@router.post("/reports", status_code=201)
def buat_laporan(
    payload: LaporanKonseling,
    user=Depends(get_current_konselor),
    db: Session = Depends(get_db),
):
    """Simpan laporan konseling: LANGSUNG terkirim sebagai arsip (tanpa
    persetujuan admin). Usulan tindak lanjut masuk ke menu admin
    Persetujuan Tindak Lanjut."""
    petugas = _petugas_akun(db, user)
    followup = (
        db.query(Followup)
        .filter(Followup.registration_id == payload.registration_id,
                Followup.petugas_id == petugas.id)
        .first()
    )
    if not followup:
        raise HTTPException(403, "Klien ini tidak ditugaskan kepada Anda.")
    reg = followup.registration

    _validasi_isi(payload)

    sched = None
    if payload.schedule_id:
        sched = db.get(Schedule, payload.schedule_id)
        if sched and sched.registration_id != payload.registration_id:
            raise HTTPException(422, "Sesi jadwal tidak cocok dengan klien yang dipilih.")

    laporan = CounselingReport(
        registration_id=reg.id,
        schedule_id=sched.id if sched else None,
        petugas_id=petugas.id,
        petugas_nama=petugas.nama,
        nama_klien=reg.nama,
        nim_nip=layanan_service.identitas_klien(reg),
        tanggal_pelaksanaan=payload.tanggal_pelaksanaan,
        waktu_pelaksanaan=sched.jam_mulai if sched else payload.waktu_pelaksanaan,
        jenis_pelaksanaan=payload.jenis_pelaksanaan,
        unit_penugasan=petugas.unit_penugasan,
        permasalahan_inti=payload.permasalahan_inti,
        permasalahan_inti_lain=(payload.permasalahan_inti_lain or "").strip() or None,
        gambaran_permasalahan=payload.gambaran_permasalahan.strip(),
        penanganan_dilakukan=payload.penanganan_dilakukan.strip(),
        saran_diberikan=payload.saran_diberikan.strip(),
        tindak_lanjut=payload.tindak_lanjut,
        alasan_tindak_lanjut=(payload.alasan_tindak_lanjut or "").strip() or None,
        rekomendasi_tindak_lanjut=(payload.rekomendasi_tindak_lanjut or "").strip() or None,
        klien_masuk_antrean_lagi=payload.klien_masuk_antrean_lagi if payload.tindak_lanjut == "ya" else None,
        konselor_sama=payload.konselor_sama if payload.tindak_lanjut == "ya" else None,
        rekomendasi_ganti_konselor=(payload.konselor_sama is False) if payload.tindak_lanjut == "ya" else None,
        alasan_ganti_konselor=(payload.alasan_ganti_konselor or "").strip() or None if payload.tindak_lanjut == "ya" else None,
        status="terkirim",
    )
    db.add(laporan)
    db.flush()  # dapatkan laporan.id utk relasi rekomendasi

    usulan = None
    if payload.tindak_lanjut == "ya":
        usulan = _buat_atau_sesuaikan_rekomendasi(db, laporan, payload, petugas)

    # Sesi terkait ditandai selesai; kasus tetap berjalan tanpa menunggu
    # peninjauan admin atas laporan.
    if sched is not None and sched.status == "terjadwal":
        sched.status = "selesai"
    if followup.status in ("dijadwalkan", "sedang_berlangsung", "menunggu_penjadwalan"):
        followup.status = "sedang_diproses"
    followup.assigned_admin_id = None
    followup.updated_at = utcnow()

    catat_audit(db, user, "KIRIM_LAPORAN_KONSELING", target=f"registration:{reg.id}",
                detail=f"laporan={laporan.id} tindak_lanjut={payload.tindak_lanjut}")
    db.commit()
    logger.info("LAPORAN konseling terkirim (reg=%s oleh=%s).", reg.id, user.username)
    return {
        "id": laporan.id,
        "status": laporan.status,
        "tindak_lanjut": payload.tindak_lanjut,
        "rekomendasi_id": usulan.id if usulan else None,
        "pesan": (
            "Laporan berhasil dikirim dan tersimpan sebagai arsip. "
            "Admin dapat langsung melihat laporan Anda."
            + (" Rekomendasi tindak lanjut telah masuk ke menu Persetujuan Tindak Lanjut admin."
               if payload.tindak_lanjut == "ya" else "")
        ),
    }


@router.get("/reports")
def laporan_saya(user=Depends(get_current_konselor), db: Session = Depends(get_db)):
    petugas = _petugas_akun(db, user)
    rows = (
        db.query(CounselingReport)
        .filter(CounselingReport.petugas_id == petugas.id)
        .order_by(CounselingReport.id.desc())
        .all()
    )
    rekom_by_report = {
        rec.report_id: rec
        for rec in (
            db.query(FollowupRecommendation)
            .filter(FollowupRecommendation.petugas_id == petugas.id)
            .order_by(FollowupRecommendation.id.desc())
            .all()
        )
    }
    return {
        "items": [
            {
                "id": r.id,
                "nama_klien": r.nama_klien,
                "tanggal_pelaksanaan": r.tanggal_pelaksanaan.isoformat(),
                "permasalahan_inti": r.permasalahan_inti,
                "tindak_lanjut": r.tindak_lanjut,
                "status": r.status,
                "jumlah_revisi": len(r.revisions),
                "status_rekomendasi": (
                    rekom_by_report[r.id].status if r.id in rekom_by_report else None
                ),
                "created_at": iso_utc(r.created_at),
            }
            for r in rows
        ]
    }


def _laporan_milik_konselor(db: Session, petugas_id: int, report_id: int) -> CounselingReport:
    """Ambil laporan yang WAJIB ditulis oleh konselor ini (privasi)."""
    laporan = db.get(CounselingReport, report_id)
    if not laporan:
        raise HTTPException(404, "Laporan tidak ditemukan.")
    if laporan.petugas_id != petugas_id:
        raise HTTPException(403, "Laporan ini bukan ditulis oleh Anda.")
    return laporan


@router.get("/reports/{report_id}")
def detail_laporan_konselor(
    report_id: int,
    user=Depends(get_current_konselor),
    db: Session = Depends(get_db),
):
    """Detail laporan milik konselor + riwayat revisi."""
    petugas = _petugas_akun(db, user)
    r = _laporan_milik_konselor(db, petugas.id, report_id)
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
        "alasan_ganti_konselor": r.alasan_ganti_konselor,
        "status": r.status,
        "created_at": iso_utc(r.created_at),
        "rekomendasi": (
            {
                "id": usulan.id,
                "status": usulan.status,
                "keputusan_catatan": usulan.keputusan_catatan,
                "konselor_berikutnya": (
                    usulan.konselor_berikutnya.nama if usulan.konselor_berikutnya else None
                ),
                "tanggal_tindak_lanjut": (
                    usulan.tanggal_tindak_lanjut.isoformat() if usulan.tanggal_tindak_lanjut else None
                ),
                "jam_tindak_lanjut": usulan.jam_tindak_lanjut,
            }
            if usulan
            else None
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
    }


@router.patch("/reports/{report_id}")
def revisi_laporan(
    report_id: int,
    payload: RevisiLaporan,
    user=Depends(get_current_konselor),
    db: Session = Depends(get_db),
):
    """Konselor merevisi laporannya sendiri; isi lama disimpan sebagai riwayat.

    Laporan tetap berstatus arsip ('terkirim'). Bila isi laporan masih
    menunggu keputusan admin, usulan tindak lanjut ikut disesuaikan.
    """
    petugas = _petugas_akun(db, user)
    r = _laporan_milik_konselor(db, petugas.id, report_id)
    _validasi_isi(payload)

    # 1. Simpan snapshot isi SEBELUM revisi (riwayat perubahan tetap ada).
    snapshot = json.dumps({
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
        "alasan_ganti_konselor": r.alasan_ganti_konselor,
    }, ensure_ascii=False)
    revisi_no = len(r.revisions) + 1
    r.revisions.append(CounselingReportRevision(
        revisi_no=revisi_no,
        snapshot=snapshot,
        keterangan=(payload.keterangan_revisi or "").strip() or None,
        editor_user_id=user.id,
        editor_nama=petugas.nama,
    ))

    # 2. Terapkan isi baru.
    r.tanggal_pelaksanaan = payload.tanggal_pelaksanaan
    r.waktu_pelaksanaan = payload.waktu_pelaksanaan
    r.jenis_pelaksanaan = payload.jenis_pelaksanaan
    r.permasalahan_inti = payload.permasalahan_inti
    r.permasalahan_inti_lain = (payload.permasalahan_inti_lain or "").strip() or None
    r.gambaran_permasalahan = payload.gambaran_permasalahan.strip()
    r.penanganan_dilakukan = payload.penanganan_dilakukan.strip()
    r.saran_diberikan = payload.saran_diberikan.strip()
    r.tindak_lanjut = payload.tindak_lanjut
    r.alasan_tindak_lanjut = (payload.alasan_tindak_lanjut or "").strip() or None
    r.rekomendasi_tindak_lanjut = (payload.rekomendasi_tindak_lanjut or "").strip() or None
    r.klien_masuk_antrean_lagi = payload.klien_masuk_antrean_lagi if payload.tindak_lanjut == "ya" else None
    r.konselor_sama = payload.konselor_sama if payload.tindak_lanjut == "ya" else None
    r.rekomendasi_ganti_konselor = (payload.konselor_sama is False) if payload.tindak_lanjut == "ya" else None
    r.alasan_ganti_konselor = (
        (payload.alasan_ganti_konselor or "").strip() or None
        if payload.tindak_lanjut == "ya" else None
    )
    r.status = "terkirim"
    r.updated_at = utcnow()

    # 3. Sinkronkan usulan tindak lanjut (bila masih menunggu keputusan admin).
    usulan = _buat_atau_sesuaikan_rekomendasi(db, r, payload, petugas)

    catat_audit(db, user, "REVISI_LAPORAN_KONSELING", target=f"registration:{r.registration_id}",
                detail=f"laporan={r.id} revisi_no={revisi_no}")
    db.commit()
    logger.info("LAPORAN direvisi (laporan=%s oleh=%s).", r.id, user.username)
    return {
        "id": r.id,
        "status": r.status,
        "jumlah_revisi": len(r.revisions),
        "pesan": "Revisi tersimpan. Versi lama tetap tersimpan pada riwayat revisi.",
    }


@router.get("/reports/{report_id}/pdf")
def unduh_laporan_pdf(
    report_id: int,
    user=Depends(get_current_konselor),
    db: Session = Depends(get_db),
):
    """Unduh PDF laporan (hanya konselor penulis laporan)."""
    petugas = _petugas_akun(db, user)
    r = _laporan_milik_konselor(db, petugas.id, report_id)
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
        dibuat_oleh=f"{petugas.nama} (konselor)",
    )
    catat_audit(db, user, "UNDUH_PDF_LAPORAN", target=f"registration:{r.registration_id}",
                detail=f"laporan={r.id}")
    db.commit()
    filename = f"Laporan_Konseling_LP-{r.id:05d}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
