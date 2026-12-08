"""Pembantu bersama untuk dashboard, antrean, statistik, dan dashboard konselor.

Definisi TINGKAT RISIKO (dipakai lintas modul):
- "berat"   : eskalasi krisis otomatis ATAU kategori DASS-21 terberat = Berat/Sangat Berat
- "sedang"  : kategori DASS-21 terberat = Sedang
- "ringan"  : kategori DASS-21 terberat = Normal/Ringan, atau belum ada skrining
Kategori DASS-21 bukan diagnosis resmi (lihat dass21_scoring.SEVERITY_DISCLAIMER).
"""
from ..models import Dass21Response, Followup, Message, Registration
from ..services import options
from ..services.crisis import CRISIS_CONFIG
from ..services.dass21_scoring import classify_subscale
from ..utils import iso_utc, utcnow

RISIKO_LABEL = {
    "ringan": "Ringan",
    "sedang": "Sedang",
    "berat": "Berat",
    "belum_skrining": "Belum Skrining",
}

_URUT_RISIKO = {"belum_skrining": 0, "ringan": 1, "sedang": 2, "berat": 3}


def tingkat_risiko(reg: Registration, dass: Dass21Response | None, followup: Followup | None = None) -> str:
    """Tentukan tingkat risiko satu kasus (berat > sedang > ringan > belum skrining)."""
    if followup is not None and followup.status == "perlu_ditinjau_segera":
        return "berat"
    marker = CRISIS_CONFIG["MARKER_ESKALASI"]
    for conv in reg.conversations:
        for m in conv.messages:
            if m.sender == "sistem" and m.message_text.startswith(marker):
                return "berat"
    if dass is None:
        return "belum_skrining"
    kategori = [
        classify_subscale("depresi", dass.skor_depresi),
        classify_subscale("kecemasan", dass.skor_kecemasan),
        classify_subscale("stres", dass.skor_stres),
    ]
    gabung = " ".join(kategori).lower()
    if "sangat berat" in gabung or "berat" in gabung:
        return "berat"
    if "sedang" in gabung:
        return "sedang"
    return "ringan"


def identitas_klien(reg: Registration) -> str:
    """NIM (mahasiswa) / NIP (dosen) / identitas umum."""
    if reg.status_pengguna == "dosen" and reg.nip:
        return reg.nip
    if reg.status_pengguna == "umum" and reg.identitas_lain:
        return reg.identitas_lain
    return reg.nim


def fakultas_label(reg: Registration) -> str:
    """Fakultas/unit kerja dalam penulisan baku (FISIB, FKIS, FT, ...).

    Tulisan bebas dari data lama disamakan lewat normalisasi fakultas agar
    pengelompokan statistik tidak pecah karena penulisan berbeda.
    Pengguna umum tanpa fakultas -> 'Umum'.
    """
    fak = options.normalisasi_fakultas(reg.fakultas)
    return fak or ("Umum" if reg.status_pengguna == "umum" else "-")


def _jadwal_aktif_terdekat(reg: Registration):
    aktif = [s for s in reg.schedules if s.status in ("terjadwal", "ditunda")]
    return aktif[0] if aktif else None


def serialize_antrean(reg: Registration, followup: Followup | None, dass: Dass21Response | None) -> dict:
    """Item antrean lengkap sesuai spesifikasi (dipakai antrean urgent & reguler)."""
    risiko = tingkat_risiko(reg, dass, followup)
    jadwal = _jadwal_aktif_terdekat(reg)
    konselor = None
    if followup is not None and followup.petugas is not None:
        konselor = {
            "id": followup.petugas.id,
            "nama": followup.petugas.nama,
            "peran": followup.petugas.peran,
        }
    return {
        "registration_id": reg.id,
        "nama": reg.nama,
        "identitas": identitas_klien(reg),
        "nim": reg.nim,
        "status_pengguna": reg.status_pengguna or "mahasiswa",
        "fakultas": fakultas_label(reg),
        "program_studi": reg.program_studi,
        "tingkat_risiko": risiko,
        "tingkat_risiko_label": RISIKO_LABEL.get(risiko, risiko),
        "urgensi_override": followup.prioritas_override if followup else None,
        "tanggal_daftar": iso_utc(reg.created_at),
        "jenis_layanan": reg.jenis_layanan,
        "status": followup.status if followup else "menunggu_ditinjau",
        "prioritas": (followup.status if followup else "menunggu_ditinjau"),
        "konselor": konselor,
        "jadwal": (
            {
                "id": jadwal.id,
                "tanggal": jadwal.tanggal.isoformat(),
                "jam_mulai": jadwal.jam_mulai,
                "metode": jadwal.metode,
                "lokasi": jadwal.lokasi,
                "status": jadwal.status,
            }
            if jadwal else None
        ),
        "punya_keluhan": bool(reg.keluhan),
        "sudah_skrining": dass is not None,
    }


def urutan_antrean(item: dict) -> tuple:
    """Kunci urutan: risiko berat dulu, lalu override prioritas, lalu terlama daftar."""
    override = item.get("urgensi_override")
    urut_override = {"darurat": 0, "tinggi": 1, "normal": 2}.get(override, 3)
    return (
        -_URUT_RISIKO.get(item["tingkat_risiko"], 0),
        urut_override,
        item["tanggal_daftar"],
    )
