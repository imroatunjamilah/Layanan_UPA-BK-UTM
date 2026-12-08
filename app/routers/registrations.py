"""Endpoint pendaftaran layanan konseling (pengguna layanan, tanpa akun).

Revisi v2 (spesifikasi pengembangan):
- Status pengguna: mahasiswa | dosen | umum, dengan kolom identitas yang
  menyesuaikan status.
- Nomor WhatsApp wajib; nomor telepon darurat WAJIB berbeda dari WhatsApp.
- Data historis (payload lama tanpa kolom baru) tetap diterima agar data lama
  tidak "putus".
"""
import logging
import time

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Followup, Registration
from ..security import make_chat_token
from ..services import options
from ..services import wa as wa_service
from ..utils import iso_utc

router = APIRouter(prefix="/api/registrations", tags=["Pendaftaran"])
logger = logging.getLogger("app.registrations")


class RegistrationCreate(BaseModel):
    """Formulir pendaftaran (v2). Kolom lama tetap didukung."""

    nama: str = Field(min_length=2, max_length=120)
    nim: str = Field(min_length=1, max_length=30)  # NIM/NIP/identitas sesuai status
    kontak: str | None = Field(default=None, max_length=120)  # lama: WA utama; v2 opsional
    status_pengguna: str = Field(default="mahasiswa", max_length=20)
    nip: str | None = Field(default=None, max_length=30)
    fakultas: str | None = Field(default=None, max_length=120)
    program_studi: str | None = Field(default=None, max_length=120)
    identitas_lain: str | None = Field(default=None, max_length=120)
    jenis_kelamin: str | None = Field(default=None, max_length=20)
    no_whatsapp: str | None = Field(default=None, max_length=30)
    no_telepon_darurat: str | None = Field(default=None, max_length=30)
    jenis_layanan: str = Field(min_length=2, max_length=50)
    preferensi_hari: str = Field(min_length=3, max_length=20)
    preferensi_waktu: str = Field(min_length=3, max_length=30)
    keluhan: str | None = Field(default=None, max_length=4000)
    setuju_penggunaan_data: bool


@router.get("/options")
def get_options():
    """Opsi pilihan untuk form pendaftaran (sumber tunggal API & frontend)."""
    return {
        "jenis_layanan": options.JENIS_LAYANAN,
        "hari": options.HARI,
        "waktu": options.WAKTU,
        "status_pengguna": options.STATUS_PENGGUNA,
        "jenis_kelamin": options.JENIS_KELAMIN,
        "fakultas": options.FAKULTAS_OPSI,
        "jam_layanan": {
            "awal": options.JAM_LAYANAN_AWAL,
            "akhir": options.JAM_LAYANAN_AKHIR,
        },
    }


@router.post("", status_code=201)
def create_registration(payload: RegistrationCreate, db: Session = Depends(get_db)):
    """Mendaftarkan layanan konseling.

    - Setiap pendaftaran otomatis membuat baris tindak lanjut (menunggu_ditinjau).
    - Preferensi hari/waktu HANYA preferensi awal, bukan jadwal terkonfirmasi.
    - Mengembalikan chat_token yang menjadi "kunci akses" pengguna atas datanya sendiri.
    """
    if not payload.setuju_penggunaan_data:
        raise HTTPException(422, "Persetujuan penggunaan data wajib diberikan (consent).")
    if payload.jenis_layanan not in options.JENIS_LAYANAN_TERSEDIA:
        raise HTTPException(422, "Jenis layanan tidak dikenal.")
    if payload.preferensi_hari not in options.HARI:
        raise HTTPException(422, "Preferensi hari tidak dikenal.")
    if payload.preferensi_waktu not in options.WAKTU:
        raise HTTPException(422, "Preferensi waktu tidak dikenal.")

    status = (payload.status_pengguna or "mahasiswa").lower()
    if status not in options.STATUS_PENGGUNA:
        raise HTTPException(422, "Status pengguna harus mahasiswa, dosen, atau umum.")

    fset = payload.model_fields_set
    # Mode v2 (form baru) bila salah satu kolom baru dikirim secara eksplisit.
    mode_v2 = bool(
        fset & {"status_pengguna", "no_whatsapp", "no_telepon_darurat"}
    )

    # Kontak wajib hanya pada mode legacy (form lama tanpa kolom WhatsApp).
    if not mode_v2 and not (payload.kontak or "").strip():
        raise HTTPException(422, "Kontak wajib diisi.")

    # ---- validasi kolom identitas sesuai status (hanya mode v2) ----
    nim = payload.nim.strip()
    nip = (payload.nip or "").strip() or None
    fakultas = (payload.fakultas or "").strip() or None
    prodi = (payload.program_studi or "").strip() or None
    identitas_lain = (payload.identitas_lain or "").strip() or None

    if mode_v2:
        if status == "mahasiswa":
            if not nim:
                raise HTTPException(422, "NIM wajib diisi untuk mahasiswa.")
            if not fakultas:
                raise HTTPException(422, "Fakultas wajib diisi untuk mahasiswa.")
            if not prodi:
                raise HTTPException(422, "Program studi wajib diisi untuk mahasiswa.")
        elif status == "dosen":
            if not nim and not nip:
                raise HTTPException(422, "NIP wajib diisi untuk dosen.")
            if not nip:
                nip = nim
            if not fakultas:
                raise HTTPException(422, "Fakultas atau unit kerja wajib diisi untuk dosen.")
        else:  # umum
            if not identitas_lain:
                raise HTTPException(422, "Identitas (KTP/pekerjaan/institusi) wajib diisi untuk pengguna umum.")

    # ---- validasi jenis kelamin ----
    if payload.jenis_kelamin not in (None, "") and payload.jenis_kelamin not in options.JENIS_KELAMIN:
        raise HTTPException(422, "Jenis kelamin tidak dikenal.")

    # ---- nomor WhatsApp & telepon darurat ----
    wa_utama = None
    wa_darurat = None
    if mode_v2:
        wa_utama = wa_service.normalize_wa(payload.no_whatsapp or payload.kontak)
        if not wa_utama:
            raise HTTPException(
                422, "Nomor WhatsApp tidak valid. Contoh: 08123456789 / 628123456789."
            )
        wa_darurat = wa_service.normalize_wa(payload.no_telepon_darurat or "")
        if not wa_darurat:
            raise HTTPException(422, "Nomor telepon darurat wajib diisi.")
        if wa_darurat == wa_utama:
            raise HTTPException(
                422, "Nomor telepon darurat harus BERBEDA dari nomor WhatsApp utama."
            )
        kontak_tersimpan = wa_utama
    else:
        # Kompatibilitas data lama: kontak bebas (nomor/email) tanpa validasi ketat.
        kontak_tersimpan = payload.kontak.strip()
        wa_utama = wa_service.normalize_wa(payload.no_whatsapp or "")
        wa_darurat = wa_service.normalize_wa(payload.no_telepon_darurat or "")
        if wa_darurat and wa_darurat == (wa_utama or kontak_tersimpan):
            raise HTTPException(422, "Nomor telepon darurat harus BERBEDA dari nomor WhatsApp utama.")

    reg = Registration(
        nama=payload.nama.strip(),
        nim=nim,
        kontak=kontak_tersimpan,
        status_pengguna=status,
        nip=nip,
        fakultas=fakultas,
        program_studi=prodi,
        identitas_lain=identitas_lain,
        jenis_kelamin=(payload.jenis_kelamin or "").strip() or None,
        no_whatsapp=wa_utama,
        no_telepon_darurat=wa_darurat,
        jenis_layanan=payload.jenis_layanan,
        preferensi_hari=payload.preferensi_hari,
        preferensi_waktu=payload.preferensi_waktu,
        keluhan=(payload.keluhan.strip() or None) if payload.keluhan else None,
        consent_status="disetujui",
    )
    db.add(reg)
    db.flush()  # dapatkan reg.id untuk followup & token

    db.add(Followup(registration_id=reg.id, status="menunggu_ditinjau"))
    db.commit()

    logger.info("Pendaftaran baru dibuat (id=%s, layanan=%s, status=%s).", reg.id, reg.jenis_layanan, status)
    return {
        "registration_id": reg.id,
        "chat_token": make_chat_token(reg.id),
        "nama": reg.nama,
        "pesan": (
            "Pendaftaran berhasil. Preferensi jadwal Anda akan dikonfirmasi terpisah "
            "oleh petugas UPA BK - ini bukan jadwal terkonfirmasi."
        ),
        "langkah_selanjutnya": "/dass21.html",
        "created_at": iso_utc(reg.created_at),
    }


# ---------------------------------------------------------------- lanjutkan sesi
class ResumeCreate(BaseModel):
    """Pemulihan sesi pengguna: identitas (NIM/NIP/identitas umum) + WhatsApp."""

    identitas: str = Field(min_length=1, max_length=30)
    whatsapp: str = Field(min_length=8, max_length=30)


# Pembatas sederhana (in-memory, per proses): cegah pencobaan nomor/identitas
# secara massal lewat endpoint pemulihan sesi.
_resume_attempts: dict[str, list[float]] = {}
_RESUME_MAX = 8
_RESUME_WINDOW = 900.0  # detik


def _resume_throttle(kunci: str) -> None:
    now = time.time()
    percobaan = [t for t in _resume_attempts.get(kunci, []) if now - t < _RESUME_WINDOW]
    if len(percobaan) >= _RESUME_MAX:
        raise HTTPException(
            429, "Terlalu banyak percobaan. Coba lagi dalam 15 menit atau isi formulir pendaftaran baru."
        )
    percobaan.append(now)
    _resume_attempts[kunci] = percobaan


@router.post("/resume")
def resume_registration(payload: ResumeCreate, db: Session = Depends(get_db)):
    """Lanjutkan sesi tanpa mendaftar ulang.

    Untuk pengguna yang sudah pernah mendaftar tetapi kehilangan halaman
    skrining/obrolan (mis. tab tertutup). Mencocokkan NIM/NIP/identitas +
    nomor WhatsApp yang terdaftar; bila cocok, kembalikan kunci akses
    (chat_token) milik pengguna tersebut. Pesan gagal sengaja umum agar
    tidak bisa dipakai mengintip data orang lain.
    """
    ident = payload.identitas.strip()
    _resume_throttle(f"{ident.lower()}|{payload.whatsapp.strip()}")

    wa = wa_service.normalize_wa(payload.whatsapp)
    if not wa:
        raise HTTPException(422, "Nomor WhatsApp tidak valid. Contoh: 08123456789.")

    reg = (
        db.query(Registration)
        .filter(
            or_(
                func.lower(Registration.nim) == ident.lower(),
                func.lower(Registration.nip) == ident.lower(),
                func.lower(Registration.identitas_lain) == ident.lower(),
            )
        )
        .order_by(Registration.id.desc())
        .all()
    )
    cocok = None
    for r in reg:  # pendaftaran terbaru dulu
        if wa_service.normalize_wa(r.no_whatsapp) == wa or wa_service.normalize_wa(r.kontak) == wa:
            cocok = r
            break
    if cocok is None:
        raise HTTPException(
            404,
            "Data pendaftaran tidak ditemukan. Periksa kembali NIM/NIP/identitas dan "
            "nomor WhatsApp yang dipakai saat mendaftar, atau isi formulir pendaftaran baru.",
        )

    sudah = cocok.dass21 is not None
    return {
        "registration_id": cocok.id,
        "chat_token": make_chat_token(cocok.id),
        "nama": cocok.nama,
        "sudah_skrining": sudah,
        "pesan": (
            "Sesi ditemukan. Skrining Anda sudah pernah diisi - lanjutkan ke ruang obrolan."
            if sudah
            else "Sesi ditemukan. Silakan lanjutkan skrining kesehatan mental Anda."
        ),
        "langkah_selanjutnya": "/chatbot.html" if sudah else "/dass21.html",
    }
