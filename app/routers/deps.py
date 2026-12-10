"""Dependency & skema bersama untuk router.

RBAC (role-based access control) revisi v2:
- admin            (Super Admin)     : seluruh akses sistem.
- admin_layanan    (Admin)           : antrean, pengguna, jadwal, laporan, statistik, ekspor.
- pengelola_konten (Pengelola Konten): beranda, event, media.
- konselor         (Konselor)        : dashboard konselor + klien yang ditugaskan.

Prinsip keamanan:
- Sesi bertanda tangan tetap ditolak bila akun sudah dinonaktifkan/kedaluwarsa.
- Konselor hanya dapat mengakses klien yang ditugaskan kepadanya (diperiksa per-endpoint).
- Setiap akses penting dicatat ke audit log (tanpa isi data sensitif).
"""
import logging
from datetime import date

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    AuditLog,
    BeritaItem,
    CounselingReport,
    EventItem,
    Followup,
    GrafikData,
    MediaAsset,
    ScheduleReminder,
    SiteSetting,
    StrukturOrganisasi,
    User,
)
from ..security import TokenError, decode_access_token

logger = logging.getLogger("app.api")

SESSION_COOKIE = "upa_admin_session"

# ------------------------------------------------------- status antrean (bersama)
STATUS_LIST = [
    "menunggu_ditinjau",
    "menunggu_penjadwalan",
    "sedang_diproses",
    "dijadwalkan",
    "sedang_berlangsung",
    "selesai",
    "perlu_tindak_lanjut",
    "perlu_ditinjau_segera",  # penanda krisis (kompatibel data lama)
    "dibatalkan",
]
STATUS_LABELS = {
    "menunggu_ditinjau": "Menunggu Peninjauan",
    "menunggu_penjadwalan": "Menunggu Penjadwalan",
    "sedang_diproses": "Sedang Diproses",
    "dijadwalkan": "Terjadwal",
    "sedang_berlangsung": "Sedang Berlangsung",
    "selesai": "Selesai",
    "perlu_tindak_lanjut": "Membutuhkan Tindak Lanjut",
    "perlu_ditinjau_segera": "Urgent (Krisis)",
    "dibatalkan": "Dibatalkan",
}
# Status antrean yang masih memerlukan keputusan admin (belum selesai/dibatalkan).
STATUS_ANTREAN_AKTIF = [
    "menunggu_ditinjau", "menunggu_penjadwalan", "sedang_diproses",
    "dijadwalkan", "sedang_berlangsung", "perlu_tindak_lanjut",
    "perlu_ditinjau_segera",
]

# Kelompok tampilan antrean dashboard admin: papan kolom per tahap penanganan.
# - belum_diatur : permintaan masuk yang belum ada jadwalnya.
# - terjadwal    : sudah ada jadwal (menunggu/bertemu konselor).
# - tindak_lanjut: kasus yang ditandai membutuhkan perhatian khusus.
# - selesai / dibatalkan : riwayat penanganan.
KELOMPOK_ANTREAN = {
    "belum_diatur": ["menunggu_ditinjau", "menunggu_penjadwalan", "sedang_diproses"],
    "terjadwal": ["dijadwalkan", "sedang_berlangsung"],
    "tindak_lanjut": ["perlu_tindak_lanjut", "perlu_ditinjau_segera"],
    "selesai": ["selesai"],
    "dibatalkan": ["dibatalkan"],
}
KELOMPOK_LABELS = {
    "belum_diatur": "Belum Diatur",
    "terjadwal": "Terjadwal",
    "tindak_lanjut": "Tindak Lanjut",
    "selesai": "Selesai",
    "dibatalkan": "Dibatalkan",
}
KELOMPOK_ANTREAN_KUNCI = tuple(KELOMPOK_ANTREAN.keys())


def kelompok_dari_status(status: str) -> str:
    """Petakan status kasus ke kelompok kolom antrean (fallback: belum_diatur)."""
    for kel, daftar in KELOMPOK_ANTREAN.items():
        if status in daftar:
            return kel
    return "belum_diatur"

# Role yang dikenal sistem + label tampilan.
ROLES = ("admin", "admin_layanan", "pengelola_konten", "konselor")
ROLE_LABELS = {
    "admin": "Super Admin",
    "admin_layanan": "Admin",
    "pengelola_konten": "Pengelola Konten",
    "konselor": "Konselor",
}

# Kumpulan role per kawasan menu (dipakai require_roles).
ROLES_MANAJEMEN_LAYANAN = ("admin", "admin_layanan")   # antrean, pengguna, jadwal, laporan, statistik, ekspor
ROLES_KELOLA_AKUN_STAFF = ("admin",)                   # manajemen akun admin
ROLES_KELOLA_KONSELOR = ("admin", "admin_layanan")     # manajemen konselor
ROLES_KONTEN = ("admin", "pengelola_konten")           # beranda & event


def _extract_token(request: Request) -> str | None:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return request.cookies.get(SESSION_COOKIE)


def account_status(user: User) -> str:
    """Status efektif akun: 'aktif' | 'nonaktif' | 'kedaluwarsa'."""
    if not user.is_active:
        return "nonaktif"
    if user.masa_aktif_akhir is not None and date.today() > user.masa_aktif_akhir:
        return "kedaluwarsa"
    return "aktif"


def ensure_account_usable(user: User) -> None:
    """Blokir akun nonaktif / masa aktif berakhir (dipakai login & tiap request)."""
    kondisi = account_status(user)
    if kondisi == "nonaktif":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Akun Anda dinonaktifkan. Hubungi administrator utama UPA BK.",
        )
    if kondisi == "kedaluwarsa":
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            f"Masa aktif akun Anda telah berakhir (s.d. {user.masa_aktif_akhir.isoformat()}). "
            "Hubungi administrator utama UPA BK.",
        )


def _load_session_user(request: Request, db: Session) -> User:
    token = _extract_token(request)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Belum login.")
    try:
        data = decode_access_token(token)
    except TokenError:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesi tidak valid atau kedaluwarsa.")
    user = db.query(User).filter(User.username == data.get("sub")).first()
    if not user or user.role not in ROLES:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sesi tidak valid.")
    ensure_account_usable(user)
    return user


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    """RBAC dasar: akun staff aktif apa pun (admin/pengelola konten/konselor)."""
    return _load_session_user(request, db)


def require_roles(roles: tuple[str, ...]):
    """Dependency factory: batasi akses ke daftar role tertentu."""

    def _dep(
        request: Request,
        db: Session = Depends(get_db),
    ) -> User:
        user = _load_session_user(request, db)
        if user.role not in roles:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN,
                "Anda tidak memiliki kewenangan untuk mengakses fitur ini.",
            )
        return user

    return _dep


def get_current_admin(request: Request, db: Session = Depends(get_db)) -> User:
    """RBAC lama (dipakai endpoint manajemen layanan): role admin ATAU admin_layanan.

    Hanya role 'admin' yang boleh mengelola akun admin lain (diperiksa terpisah).
    """
    user = _load_session_user(request, db)
    if user.role not in ("admin", "admin_layanan"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Akses hanya untuk petugas/admin.")
    return user


def require_super_admin(request: Request, db: Session = Depends(get_db)) -> User:
    """RBAC ketat: hanya Super Admin (role 'admin')."""
    user = _load_session_user(request, db)
    if user.role != "admin":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Fitur ini hanya untuk Super Admin.")
    return user


def get_current_konselor(request: Request, db: Session = Depends(get_db)) -> User:
    """RBAC: hanya konselor; mengembalikan (user, petugas) lewat fungsi terpisah."""
    user = _load_session_user(request, db)
    if user.role != "konselor":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Akses hanya untuk konselor.")
    return user


def catat_audit(
    db: Session,
    actor: User,
    action: str,
    target: str | None = None,
    detail: str | None = None,
) -> None:
    """Catat aktivitas ke audit log (TANPA isi data sensitif/kredensial)."""
    db.add(AuditLog(
        actor_id=actor.id if actor else None,
        actor_username=actor.username if actor else "-",
        actor_role=actor.role if actor else "-",
        action=action,
        target=target,
        detail=(detail[:300] if detail else None),
    ))

def lepas_referensi_user(db: Session, user_id: int) -> None:
    """Lepas semua referensi FK ke akun yang dihapus (jejak nama tetap di snapshot).

    Dipanggil sebelum menghapus akun admin/konselor agar riwayat/audit tidak rusak.
    """
    db.query(Followup).filter(Followup.assigned_admin_id == user_id).update(
        {"assigned_admin_id": None}, synchronize_session=False
    )
    db.query(CounselingReport).filter(CounselingReport.reviewed_by == user_id).update(
        {"reviewed_by": None}, synchronize_session=False
    )
    db.query(AuditLog).filter(AuditLog.actor_id == user_id).update(
        {"actor_id": None}, synchronize_session=False
    )
    db.query(ScheduleReminder).filter(ScheduleReminder.created_by == user_id).update(
        {"created_by": None}, synchronize_session=False
    )
    db.query(SiteSetting).filter(SiteSetting.updated_by == user_id).update(
        {"updated_by": None}, synchronize_session=False
    )
    db.query(MediaAsset).filter(MediaAsset.uploaded_by == user_id).update(
        {"uploaded_by": None}, synchronize_session=False
    )
    db.query(EventItem).filter(EventItem.created_by == user_id).update(
        {"created_by": None}, synchronize_session=False
    )
    db.query(BeritaItem).filter(BeritaItem.created_by == user_id).update(
        {"created_by": None}, synchronize_session=False
    )
    db.query(StrukturOrganisasi).filter(StrukturOrganisasi.created_by == user_id).update(
        {"created_by": None}, synchronize_session=False
    )
    db.query(GrafikData).filter(GrafikData.created_by == user_id).update(
        {"created_by": None}, synchronize_session=False
    )
