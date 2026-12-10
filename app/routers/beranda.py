"""Manajemen Konten Website (CMS): profil, visi-misi, layanan, berita,
event, struktur kepengurusan, grafik statistik, identitas visual, media,
dan pengaturan publikasi.

- Publik : GET /api/beranda (hanya konten published), GET /api/berita,
           GET /api/events, GET /api/media/{id} (byte gambar dari database).
- Admin  : PUT /api/admin/beranda (per kunci + status draft/published),
           CRUD /api/admin/berita, CRUD /api/admin/events, upload /api/admin/media,
           CRUD /api/admin/struktur (kepengurusan + tata letak),
           CRUD /api/admin/grafik (data grafik beranda),
           GET /api/admin/beranda/pratinjau (lihat konten termasuk draft).
  RBAC: role 'admin' dan 'pengelola_konten'.

Draft vs publikasi: konten ber-event/berita dengan status 'draft' TIDAK tampil
di halaman publik; 'arsip' disembunyikan juga. Pengaturan beranda memakai
status per kunci. Pratinjau tersedia sebelum konten diterbitkan.
"""
import logging
from datetime import timedelta

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import (
    BeritaItem,
    EventItem,
    GrafikData,
    MediaAsset,
    Registration,
    SiteSetting,
    StrukturOrganisasi,
)
from ..utils import iso_utc, utcnow
from .deps import ROLES_KONTEN, catat_audit, require_roles

router = APIRouter(tags=["Beranda"])
admin_router = APIRouter(prefix="/api/admin", tags=["Beranda"])
logger = logging.getLogger("app.beranda")

# Kunci pengaturan beranda + nilai awal (seed saat pertama dibaca).
DEFAULT_BERANDA: dict[str, str] = {
    "nama_aplikasi": "Obrolanku - UPA BK UTM",
    "judul_hero": "Layanan Konseling Daring UPA BK UTM",
    "subjudul_hero": (
        "Pendampingan berbasis LLM dan reservasi konseling untuk mahasiswa, "
        "dosen, dan civitas akademika Universitas Trunojoyo Madura."
    ),
    "logo_media_id": "",
    "banner_media_id": "",
    "warna_utama": "#6B46A8",
    "warna_pendukung": "#B0327E",
    "tema_tampilan": "terang",
    # ---- Profil UPA BK ----
    "profil": (
        "UPA BK UTM menyediakan layanan konseling individu dan kelompok, edukasi "
        "kesehatan mental, serta penanganan kasus secara profesional dan rahasia."
    ),
    "sejarah": (
        "UPA BK (Unit Pelayanan Psikologi dan Bimbingan Konseling) Universitas "
        "Trunojoyo Madura melayani pengembangan diri dan kesehatan mental civitas "
        "akademika sejak berdirinya universitas."
    ),
    # ---- Visi, Misi, Tujuan ----
    "visi": (
        "Menjadi unit layanan psikologi yang profesional, mudah diakses, dan "
        "berdampak bagi kesehatan mental civitas akademika."
    ),
    # Satu misi per baris (urutan = urutan tampil).
    "misi_poin": (
        "Menyediakan layanan konseling yang mudah diakses, rahasia, dan berkelanjutan.\n"
        "Mengedukasi mahasiswa tentang kesehatan mental melalui kegiatan preventif.\n"
        "Membangun sistem pendampingan digital yang ramah pengguna."
    ),
    "tujuan": (
        "Meningkatkan kesejahteraan psikologis mahasiswa agar mampu menyelesaikan "
        "studinya dengan baik."
    ),
    # ---- Informasi Layanan ----
    "info_layanan": (
        "Konseling Individu, Konseling Kelompok, dan Edukasi Kesehatan Mental "
        "dengan pendampingan chatbot berbasis LLM sebagai teman bicara awal."
    ),
    "persyaratan_layanan": (
        "Mahasiswa/dosen civitas akademika UTM; menyetujui penggunaan data; "
        "mengisi formulir pendaftaran dan skrining awal."
    ),
    "info_kontak": "Email: upabk@trunojoyo.ac.id | Loket UPA BK, Kampus UTM, Bangkalan",
    "jam_operasional": "Setiap hari, pukul 08.00-16.00 WIB",
    # ---- Urutan & tampilan bagian beranda ----
    # Urutan bagian pada halaman publik (dipisah koma).
    "urutan_bagian": "tentang,layanan,struktur,grafik,berita,event",
    # Aktif/nonaktif bagian ("1" tampil, "0" sembunyi).
    "tampil_tentang": "1",
    "tampil_layanan": "1",
    "tampil_berita": "1",
    "tampil_event": "1",
    # ---- Struktur kepengurusan ----
    "tampil_struktur": "1",
    "judul_struktur": "Struktur Kepengurusan",
    "deskripsi_struktur": (
        "Susunan kepengurusan Unit Pelaksana Aktivitas Bimbingan Konseling "
        "Universitas Trunojoyo Madura."
    ),
    # ---- Grafik statistik beranda ----
    "tampil_grafik": "1",
    "judul_grafik": "Statistik Layanan",
    "deskripsi_grafik": (
        "Data layanan per tahun. Data lama dikelola petugas UPA BK; data pendaftaran "
        "terbaru masuk otomatis dari sistem."
    ),
    "grafik_jenis": "bar",  # bar | garis | lingkaran
}

# Kunci teks yang dipakai publik (kunci komentar "# ..." hanya penanda kelompok).
KUNCI_KONTEN = [k for k in DEFAULT_BERANDA if not k.startswith("#")]

MIME_DIIZINKAN = ("image/png", "image/jpeg", "image/webp", "image/gif")
UKURAN_MAKS = 2 * 1024 * 1024  # 2 MB


def _pastikan_default(db: Session) -> None:
    """Seed nilai default sekali (idempoten; kunci penanda '# ...' dilewati)."""
    kunci_ada = {s.key for s in db.query(SiteSetting.key).all()}
    for k, v in DEFAULT_BERANDA.items():
        if k.startswith("#") or k in kunci_ada:
            continue
        db.add(SiteSetting(key=k, value=v, status="published"))
    db.commit()


# ---------------------------------------------------------------- publik
def _misi_list(nilai: str | None) -> list[str]:
    """Pecah kolom misi_poin (satu misi per baris) menjadi list terurut."""
    return [b.strip() for b in (nilai or "").splitlines() if b.strip()]


def _berita_publik_serializer(b: BeritaItem) -> dict:
    return {
        "id": b.id,
        "judul": b.judul,
        "isi": b.isi,
        "media_id": b.media_id,
        "tanggal_publikasi": b.tanggal_publikasi.isoformat() if b.tanggal_publikasi else None,
    }


@router.get("/api/beranda")
def beranda_publik(db: Session = Depends(get_db)):
    """Konten beranda untuk halaman publik (hanya status published)."""
    _pastikan_default(db)
    data = {k: v for k, v in DEFAULT_BERANDA.items() if not k.startswith("#")}  # fallback
    for r in db.query(SiteSetting).filter(SiteSetting.status == "published").all():
        data[r.key] = r.value or ""
    sekarang = utcnow().date()
    events = (
        db.query(EventItem)
        .filter(EventItem.status == "published")
        .order_by(EventItem.tanggal_mulai.desc())
        .all()
    )
    berita = (
        db.query(BeritaItem)
        .filter(BeritaItem.status == "published")
        .order_by(BeritaItem.tanggal_publikasi.desc().nullslast(), BeritaItem.id.desc())
        .limit(6)
        .all()
    )
    struktur = (
        db.query(StrukturOrganisasi)
        .filter(StrukturOrganisasi.aktif.is_(True))
        .order_by(
            StrukturOrganisasi.level.asc(),
            StrukturOrganisasi.urutan.asc(),
            StrukturOrganisasi.id.asc(),
        )
        .all()
    )
    grafik = (
        db.query(GrafikData)
        .order_by(GrafikData.urutan.asc(), GrafikData.id.asc())
        .all()
    )
    urutan = [b.strip() for b in (data.get("urutan_bagian") or "").split(",") if b.strip()]
    return {
        "pengaturan": data,
        "misi": _misi_list(data.get("misi_poin")),
        "urutan_bagian": urutan,
        "tampil": {
            "tentang": data.get("tampil_tentang", "1") == "1",
            "layanan": data.get("tampil_layanan", "1") == "1",
            "berita": data.get("tampil_berita", "1") == "1",
            "event": data.get("tampil_event", "1") == "1",
            "struktur": data.get("tampil_struktur", "1") == "1",
            "grafik": data.get("tampil_grafik", "1") == "1",
        },
        "berita": [_berita_publik_serializer(b) for b in berita],
        "events": [
            {
                "id": e.id,
                "judul": e.judul,
                "deskripsi": e.deskripsi,
                "tanggal_mulai": e.tanggal_mulai.isoformat(),
                "tanggal_selesai": e.tanggal_selesai.isoformat() if e.tanggal_selesai else None,
                "lokasi": e.lokasi,
                "media_id": e.media_id,
                "akan_datang": e.tanggal_mulai >= sekarang,
            }
            for e in events
        ],
        "struktur": [_serialize_struktur_publik(s) for s in struktur],
        "grafik": {
            "jenis": data.get("grafik_jenis", "bar"),
            "items": _grafik_items(db, grafik),
        },
    }


def _hitung_pendaftaran_per_tahun(db: Session) -> dict[str, int]:
    """Jumlah pendaftaran per tahun (WIB) langsung dari data sistem."""
    hitung: dict[str, int] = {}
    for (created_at,) in db.query(Registration.created_at).all():
        if created_at is None:
            continue
        tahun_wib = (created_at + timedelta(hours=7)).year
        kunci = str(tahun_wib)
        hitung[kunci] = hitung.get(kunci, 0) + 1
    return hitung


def _grafik_items(db: Session, manual_rows: list[GrafikData]) -> list[dict]:
    """Gabungkan data grafik manual (dikelola admin) dengan data otomatis sistem.

    - Urutan data manual (aturan tombol Naik/Turun admin) TETAP dipertahankan;
    - Tahun yang belum diisi admin otomatis muncul dari jumlah pendaftaran
      sistem (disisipkan pada posisi tahun yang pas bila tetangganya angka
      tahun, selain itu ditambahkan di akhir) dan ikut bertambah saat ada
      pendaftaran baru;
    - Label tahun yang sudah diisi admin TIDAK ditimpa (data historis tetap).
    """
    items: list[dict] = [
        {"label": g.label, "nilai": g.nilai, "keterangan": g.keterangan}
        for g in manual_rows
    ]
    label_manual = {str(g.label).strip().lower() for g in manual_rows}
    otomatis = _hitung_pendaftaran_per_tahun(db)

    def posisi_sisip(tahun: int) -> int:
        for idx, item in enumerate(items):
            label = str(item["label"]).strip()
            if label.isdigit() and int(label) > tahun:
                return idx
        return len(items)

    for tahun in sorted(otomatis):
        if tahun.lower() in label_manual:
            continue
        item = {
            "label": tahun,
            "nilai": otomatis[tahun],
            "keterangan": "otomatis dari data sistem",
        }
        pos = posisi_sisip(int(tahun)) if tahun.isdigit() else len(items)
        items.insert(pos, item)
    return items


def _serialize_struktur_publik(s: StrukturOrganisasi) -> dict:
    return {
        "id": s.id,
        "nama": s.nama,
        "jabatan": s.jabatan,
        "unit": s.unit,
        "level": s.level or 1,
        "foto_media_id": s.foto_media_id,
    }


@router.get("/api/berita")
def berita_publik(db: Session = Depends(get_db)):
    """Daftar berita published untuk halaman publik."""
    rows = (
        db.query(BeritaItem)
        .filter(BeritaItem.status == "published")
        .order_by(BeritaItem.tanggal_publikasi.desc().nullslast(), BeritaItem.id.desc())
        .limit(30)
        .all()
    )
    return {"items": [_berita_publik_serializer(b) for b in rows]}


@router.get("/api/events")
def events_publik(db: Session = Depends(get_db)):
    sekarang = utcnow().date()
    rows = (
        db.query(EventItem)
        .filter(EventItem.status == "published")
        .order_by(EventItem.tanggal_mulai.desc())
        .all()
    )
    mendatang = [e for e in rows if e.tanggal_mulai >= sekarang]
    lalu = [e for e in rows if e.tanggal_mulai < sekarang]
    return {
        "mendatang": [_serialize_event_publik(e) for e in mendatang],
        "sudah_berlangsung": [_serialize_event_publik(e) for e in lalu],
    }


def _serialize_event_publik(e: EventItem) -> dict:
    return {
        "id": e.id,
        "judul": e.judul,
        "deskripsi": e.deskripsi,
        "tanggal_mulai": e.tanggal_mulai.isoformat(),
        "tanggal_selesai": e.tanggal_selesai.isoformat() if e.tanggal_selesai else None,
        "lokasi": e.lokasi,
        "media_id": e.media_id,
    }


@router.get("/api/media/{media_id}")
def serve_media(media_id: int, db: Session = Depends(get_db)):
    m = db.get(MediaAsset, media_id)
    if not m:
        raise HTTPException(404, "Gambar tidak ditemukan.")
    return Response(content=m.data, media_type=m.mime,
                    headers={"Cache-Control": "public, max-age=3600"})


# ---------------------------------------------------------------- admin
@admin_router.get("/beranda")
def beranda_admin(admin=Depends(require_roles(ROLES_KONTEN)), db: Session = Depends(get_db)):
    """Seluruh pengaturan beranda: nilai tayang, draf, dan status tiap kunci."""
    _pastikan_default(db)
    rows = db.query(SiteSetting).order_by(SiteSetting.key.asc()).all()
    return {
        "pengaturan": {r.key: (r.value or "") for r in rows},
        "draft": {r.key: r.draft_value for r in rows if r.draft_value is not None},
        "status": {r.key: r.status for r in rows},
        "kunci": KUNCI_KONTEN,
    }


@admin_router.get("/beranda/pratinjau")
def pratinjau_beranda(
    admin=Depends(require_roles(ROLES_KONTEN)), db: Session = Depends(get_db)
):
    """Pratinjau konten website SEBELUM diterbitkan.

    Nilai yang ditampilkan = draf terbaru bila ada, kalau tidak nilai tayang.
    Event/berita berstatus draft juga ikut ditampilkan.
    """
    _pastikan_default(db)
    data = {k: v for k, v in DEFAULT_BERANDA.items() if not k.startswith("#")}
    for r in db.query(SiteSetting).all():
        nilai = r.draft_value if r.draft_value is not None else r.value
        if nilai is not None:
            data[r.key] = nilai
    sekarang = utcnow().date()
    events = (
        db.query(EventItem)
        .filter(EventItem.status.in_(("published", "draft")))
        .order_by(EventItem.tanggal_mulai.desc())
        .all()
    )
    berita = (
        db.query(BeritaItem)
        .filter(BeritaItem.status.in_(("published", "draft")))
        .order_by(BeritaItem.tanggal_publikasi.desc().nullslast(), BeritaItem.id.desc())
        .limit(6)
        .all()
    )
    struktur = (
        db.query(StrukturOrganisasi)
        .order_by(
            StrukturOrganisasi.level.asc(),
            StrukturOrganisasi.urutan.asc(),
            StrukturOrganisasi.id.asc(),
        )
        .all()
    )
    grafik = (
        db.query(GrafikData)
        .order_by(GrafikData.urutan.asc(), GrafikData.id.asc())
        .all()
    )
    return {
        "pratinjau": True,
        "pengaturan": data,
        "misi": _misi_list(data.get("misi_poin")),
        "berita": [_berita_publik_serializer(b) for b in berita],
        "struktur": [_serialize_struktur_publik(s) for s in struktur],
        "grafik": {
            "jenis": data.get("grafik_jenis", "bar"),
            "items": _grafik_items(db, grafik),
        },
        "events": [
            {
                "id": e.id,
                "judul": e.judul,
                "deskripsi": e.deskripsi,
                "tanggal_mulai": e.tanggal_mulai.isoformat(),
                "tanggal_selesai": e.tanggal_selesai.isoformat() if e.tanggal_selesai else None,
                "lokasi": e.lokasi,
                "media_id": e.media_id,
                "akan_datang": e.tanggal_mulai >= sekarang,
            }
            for e in events
        ],
    }


class BerandaUpdate(BaseModel):
    key: str = Field(min_length=1, max_length=60)
    value: str | None = Field(default=None, max_length=20000)
    status: str | None = Field(default=None, pattern="^(draft|published|arsip)$")


@admin_router.put("/beranda")
def simpan_beranda(
    payload: BerandaUpdate,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    """Simpan satu kunci konten website dengan status publikasinya.

    Aturan nilai ganda (agar konten tayang tidak hilang):
    - status=published : nilai tayang diperbarui (draft di-promote bila ada).
    - status=draft     : nilai disimpan di kolom draf, nilai tayang tetap.
    - status=arsip     : konten disembunyikan dari halaman publik.
    """
    row = db.get(SiteSetting, payload.key)
    if not row:
        row = SiteSetting(key=payload.key)
        db.add(row)
    status_tujuan = payload.status or row.status
    if payload.value is not None:
        if status_tujuan == "draft":
            # Draf disimpan terpisah; konten tayang (bila ada) TIDAK tersentuh.
            row.draft_value = payload.value
            if not row.value:
                row.status = "draft"  # kunci belum pernah tayang
        else:
            row.value = payload.value
            row.draft_value = None
            if status_tujuan != "arsip":
                row.status = "published"
    if payload.status == "published":
        # Publikasi: promosikan draf bila publikasi dilakukan tanpa mengirim nilai baru.
        if payload.value is None and row.draft_value is not None:
            row.value = row.draft_value
        row.draft_value = None
        row.status = "published"
    elif payload.status == "arsip":
        row.status = "arsip"
    elif payload.status == "draft" and payload.value is None:
        row.status = "draft"
    row.updated_by = admin.id
    row.updated_at = utcnow()
    catat_audit(db, admin, "UBAH_KONTEN_WEBSITE", target=f"beranda:{payload.key}",
                detail=f"status={row.status}")
    db.commit()
    return {"status": "ok", "key": payload.key, "status_konten": row.status}


@admin_router.get("/media")
def daftar_media(admin=Depends(require_roles(ROLES_KONTEN)), db: Session = Depends(get_db)):
    rows = db.query(MediaAsset).order_by(MediaAsset.id.desc()).limit(100).all()
    return {
        "items": [
            {"id": m.id, "nama": m.nama, "mime": m.mime,
             "ukuran": m.ukuran, "url": f"/api/media/{m.id}"}
            for m in rows
        ]
    }


@admin_router.post("/media", status_code=201)
def upload_media(
    file: UploadFile = File(...),
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    """Unggah gambar (logo/banner/foto event) - disimpan di database."""
    if (file.content_type or "") not in MIME_DIIZINKAN:
        raise HTTPException(422, "Format harus PNG/JPG/WebP/GIF.")
    data = file.file.read()
    if not data:
        raise HTTPException(422, "Berkas kosong.")
    if len(data) > UKURAN_MAKS:
        raise HTTPException(422, "Ukuran maksimal 2 MB.")
    m = MediaAsset(
        nama=(file.filename or "gambar")[:160],
        mime=file.content_type,
        ukuran=len(data),
        data=data,
        uploaded_by=admin.id,
    )
    db.add(m)
    catat_audit(db, admin, "UPLOAD_MEDIA", target=f"media:{file.filename}")
    db.commit()
    return {"id": m.id, "url": f"/api/media/{m.id}", "nama": m.nama}


@admin_router.delete("/media/{media_id}")
def hapus_media(
    media_id: int,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    m = db.get(MediaAsset, media_id)
    if not m:
        raise HTTPException(404, "Gambar tidak ditemukan.")
    # Lepas referensi agar tidak menunjuk media yang hilang.
    for s in db.query(SiteSetting).filter(SiteSetting.value == str(media_id)).all():
        if s.key.endswith("media_id"):
            s.value = ""
    for e in db.query(EventItem).filter(EventItem.media_id == media_id).all():
        e.media_id = None
    for b in db.query(BeritaItem).filter(BeritaItem.media_id == media_id).all():
        b.media_id = None
    db.delete(m)
    catat_audit(db, admin, "HAPUS_MEDIA", target=f"media:{media_id}")
    db.commit()
    return {"status": "ok"}


# ---------------------------------------------------------------- events CRUD
def _serialize_event_admin(e: EventItem) -> dict:
    return {
        "id": e.id,
        "judul": e.judul,
        "deskripsi": e.deskripsi,
        "tanggal_mulai": e.tanggal_mulai.isoformat(),
        "tanggal_selesai": e.tanggal_selesai.isoformat() if e.tanggal_selesai else None,
        "lokasi": e.lokasi,
        "media_id": e.media_id,
        "status": e.status,
        "created_at": iso_utc(e.created_at),
        "updated_at": iso_utc(e.updated_at),
    }


@admin_router.get("/events")
def daftar_events(admin=Depends(require_roles(ROLES_KONTEN)), db: Session = Depends(get_db)):
    rows = (
        db.query(EventItem)
        .order_by(EventItem.tanggal_mulai.desc(), EventItem.id.desc())
        .all()
    )
    return {"items": [_serialize_event_admin(e) for e in rows]}


class EventCreate(BaseModel):
    judul: str = Field(min_length=2, max_length=160)
    deskripsi: str | None = Field(default=None, max_length=8000)
    tanggal_mulai: str  # YYYY-MM-DD
    tanggal_selesai: str | None = None
    lokasi: str | None = Field(default=None, max_length=160)
    media_id: int | None = None
    status: str = Field(default="draft", pattern="^(draft|published|arsip)$")


def _parse_tanggal(value: str | None):
    from datetime import date as _date

    if not value:
        return None
    try:
        return _date.fromisoformat(value)
    except ValueError:
        raise HTTPException(422, "Format tanggal harus YYYY-MM-DD.")


@admin_router.post("/events", status_code=201)
def buat_event(
    payload: EventCreate,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    t_mulai = _parse_tanggal(payload.tanggal_mulai)
    t_selesai = _parse_tanggal(payload.tanggal_selesai)
    if t_selesai and t_selesai < t_mulai:
        raise HTTPException(422, "Tanggal selesai tidak boleh sebelum tanggal mulai.")
    if payload.media_id is not None and not db.get(MediaAsset, payload.media_id):
        raise HTTPException(404, "Gambar kegiatan tidak ditemukan.")
    e = EventItem(
        judul=payload.judul.strip(),
        deskripsi=(payload.deskripsi or "").strip() or None,
        tanggal_mulai=t_mulai,
        tanggal_selesai=t_selesai,
        lokasi=(payload.lokasi or "").strip() or None,
        media_id=payload.media_id,
        status=payload.status,
        created_by=admin.id,
    )
    db.add(e)
    catat_audit(db, admin, "BUAT_EVENT", target=f"event:{e.judul[:60]}",
                detail=f"status={payload.status}")
    db.commit()
    return _serialize_event_admin(e)


class EventUpdate(BaseModel):
    judul: str | None = Field(default=None, min_length=2, max_length=160)
    deskripsi: str | None = Field(default=None, max_length=8000)
    tanggal_mulai: str | None = None
    tanggal_selesai: str | None = None
    lokasi: str | None = Field(default=None, max_length=160)
    media_id: int | None = None
    status: str | None = Field(default=None, pattern="^(draft|published|arsip)$")


@admin_router.patch("/events/{event_id}")
def ubah_event(
    event_id: int,
    payload: EventUpdate,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    e = db.get(EventItem, event_id)
    if not e:
        raise HTTPException(404, "Event tidak ditemukan.")
    fset = payload.model_fields_set
    if payload.judul is not None:
        e.judul = payload.judul.strip()
    if "deskripsi" in fset:
        e.deskripsi = (payload.deskripsi or "").strip() or None
    if payload.tanggal_mulai is not None:
        e.tanggal_mulai = _parse_tanggal(payload.tanggal_mulai)
    if "tanggal_selesai" in fset:
        e.tanggal_selesai = _parse_tanggal(payload.tanggal_selesai)
    if "lokasi" in fset:
        e.lokasi = (payload.lokasi or "").strip() or None
    if "media_id" in fset and payload.media_id is not None:
        if not db.get(MediaAsset, payload.media_id):
            raise HTTPException(404, "Gambar kegiatan tidak ditemukan.")
        e.media_id = payload.media_id
    if payload.status is not None:
        e.status = payload.status
    if e.tanggal_selesai and e.tanggal_selesai < e.tanggal_mulai:
        raise HTTPException(422, "Tanggal selesai tidak boleh sebelum tanggal mulai.")
    e.updated_at = utcnow()
    catat_audit(db, admin, "UBAH_EVENT", target=f"event:{e.id}",
                detail=f"status={e.status}")
    db.commit()
    return _serialize_event_admin(e)


@admin_router.delete("/events/{event_id}")
def hapus_event(
    event_id: int,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    e = db.get(EventItem, event_id)
    if not e:
        raise HTTPException(404, "Event tidak ditemukan.")
    catat_audit(db, admin, "HAPUS_EVENT", target=f"event:{e.id}")
    db.delete(e)
    db.commit()
    return {"status": "ok", "pesan": "Event dihapus (gunakan status 'arsip' untuk menyembunyikan tanpa menghapus)."}


# ---------------------------------------------------------------- berita CRUD
def _serialize_berita_admin(b: BeritaItem) -> dict:
    return {
        "id": b.id,
        "judul": b.judul,
        "isi": b.isi,
        "media_id": b.media_id,
        "tanggal_publikasi": b.tanggal_publikasi.isoformat() if b.tanggal_publikasi else None,
        "status": b.status,
        "created_at": iso_utc(b.created_at),
        "updated_at": iso_utc(b.updated_at),
    }


@admin_router.get("/berita")
def daftar_berita(admin=Depends(require_roles(ROLES_KONTEN)), db: Session = Depends(get_db)):
    """Seluruh berita termasuk draft & arsip (untuk editor admin)."""
    rows = (
        db.query(BeritaItem)
        .order_by(BeritaItem.tanggal_publikasi.desc().nullslast(), BeritaItem.id.desc())
        .all()
    )
    return {"items": [_serialize_berita_admin(b) for b in rows]}


class BeritaCreate(BaseModel):
    judul: str = Field(min_length=2, max_length=180)
    isi: str = Field(min_length=2, max_length=20000)
    media_id: int | None = None
    tanggal_publikasi: str | None = None  # YYYY-MM-DD
    status: str = Field(default="draft", pattern="^(draft|published|arsip)$")


@admin_router.post("/berita", status_code=201)
def buat_berita(
    payload: BeritaCreate,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    if payload.media_id is not None and not db.get(MediaAsset, payload.media_id):
        raise HTTPException(404, "Gambar berita tidak ditemukan.")
    b = BeritaItem(
        judul=payload.judul.strip(),
        isi=payload.isi.strip(),
        media_id=payload.media_id,
        tanggal_publikasi=_parse_tanggal(payload.tanggal_publikasi) or utcnow().date(),
        status=payload.status,
        created_by=admin.id,
    )
    db.add(b)
    catat_audit(db, admin, "BUAT_BERITA", target=f"berita:{b.judul[:60]}",
                detail=f"status={payload.status}")
    db.commit()
    return _serialize_berita_admin(b)


class BeritaUpdate(BaseModel):
    judul: str | None = Field(default=None, min_length=2, max_length=180)
    isi: str | None = Field(default=None, min_length=2, max_length=20000)
    media_id: int | None = None
    tanggal_publikasi: str | None = None
    status: str | None = Field(default=None, pattern="^(draft|published|arsip)$")


@admin_router.patch("/berita/{berita_id}")
def ubah_berita(
    berita_id: int,
    payload: BeritaUpdate,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    b = db.get(BeritaItem, berita_id)
    if not b:
        raise HTTPException(404, "Berita tidak ditemukan.")
    fset = payload.model_fields_set
    if payload.judul is not None:
        b.judul = payload.judul.strip()
    if payload.isi is not None:
        b.isi = payload.isi.strip()
    if "media_id" in fset and payload.media_id is not None:
        if not db.get(MediaAsset, payload.media_id):
            raise HTTPException(404, "Gambar berita tidak ditemukan.")
        b.media_id = payload.media_id
    if "tanggal_publikasi" in fset:
        b.tanggal_publikasi = _parse_tanggal(payload.tanggal_publikasi)
    if payload.status is not None:
        b.status = payload.status
    b.updated_at = utcnow()
    catat_audit(db, admin, "UBAH_BERITA", target=f"berita:{b.id}",
                detail=f"status={b.status}")
    db.commit()
    return _serialize_berita_admin(b)


@admin_router.delete("/berita/{berita_id}")
def hapus_berita(
    berita_id: int,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    b = db.get(BeritaItem, berita_id)
    if not b:
        raise HTTPException(404, "Berita tidak ditemukan.")
    catat_audit(db, admin, "HAPUS_BERITA", target=f"berita:{b.id}")
    db.delete(b)
    db.commit()
    return {"status": "ok", "pesan": "Berita dihapus (gunakan status 'arsip' untuk menyembunyikan tanpa menghapus)."}


# ------------------------------------------------------- struktur kepengurusan
def _serialize_struktur_admin(s: StrukturOrganisasi) -> dict:
    return {
        "id": s.id,
        "nama": s.nama,
        "jabatan": s.jabatan,
        "unit": s.unit,
        "level": s.level or 1,
        "foto_media_id": s.foto_media_id,
        "urutan": s.urutan,
        "aktif": s.aktif,
        "updated_at": iso_utc(s.updated_at),
    }


@admin_router.get("/struktur")
def daftar_struktur(
    admin=Depends(require_roles(ROLES_KONTEN)), db: Session = Depends(get_db)
):
    """Seluruh anggota kepengurusan (termasuk nonaktif) terurut tingkat + urutan tampil."""
    rows = (
        db.query(StrukturOrganisasi)
        .order_by(
            StrukturOrganisasi.level.asc(),
            StrukturOrganisasi.urutan.asc(),
            StrukturOrganisasi.id.asc(),
        )
        .all()
    )
    return {"items": [_serialize_struktur_admin(s) for s in rows]}


class StrukturCreate(BaseModel):
    nama: str = Field(min_length=1, max_length=120)
    jabatan: str = Field(min_length=1, max_length=120)
    unit: str | None = Field(default=None, max_length=120)
    level: int = Field(default=1, ge=1, le=5)
    foto_media_id: int | None = None
    aktif: bool = True


@admin_router.post("/struktur", status_code=201)
def buat_struktur(
    payload: StrukturCreate,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    if payload.foto_media_id is not None and not db.get(MediaAsset, payload.foto_media_id):
        raise HTTPException(404, "Foto anggota tidak ditemukan.")
    urutan_terakhir = db.query(StrukturOrganisasi.urutan).order_by(
        StrukturOrganisasi.urutan.desc()
    ).first()
    s = StrukturOrganisasi(
        nama=payload.nama.strip(),
        jabatan=payload.jabatan.strip(),
        unit=(payload.unit or "").strip() or None,
        level=max(1, int(payload.level or 1)),
        foto_media_id=payload.foto_media_id,
        urutan=((urutan_terakhir[0] + 1) if urutan_terakhir else 1),
        aktif=payload.aktif,
        created_by=admin.id,
    )
    db.add(s)
    catat_audit(db, admin, "TAMBAH_STRUKTUR", target=f"struktur:{s.nama[:60]}")
    db.commit()
    return _serialize_struktur_admin(s)


class StrukturUpdate(BaseModel):
    nama: str | None = Field(default=None, min_length=1, max_length=120)
    jabatan: str | None = Field(default=None, min_length=1, max_length=120)
    unit: str | None = Field(default=None, max_length=120)
    level: int | None = Field(default=None, ge=1, le=5)
    foto_media_id: int | None = None
    aktif: bool | None = None


@admin_router.patch("/struktur/{struktur_id}")
def ubah_struktur(
    struktur_id: int,
    payload: StrukturUpdate,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    s = db.get(StrukturOrganisasi, struktur_id)
    if not s:
        raise HTTPException(404, "Anggota kepengurusan tidak ditemukan.")
    fset = payload.model_fields_set
    if payload.nama is not None:
        s.nama = payload.nama.strip()
    if payload.jabatan is not None:
        s.jabatan = payload.jabatan.strip()
    if "unit" in fset:
        s.unit = (payload.unit or "").strip() or None
    if payload.level is not None:
        s.level = max(1, int(payload.level))
    if "foto_media_id" in fset:
        if payload.foto_media_id is not None and not db.get(
            MediaAsset, payload.foto_media_id
        ):
            raise HTTPException(404, "Foto anggota tidak ditemukan.")
        s.foto_media_id = payload.foto_media_id
    if payload.aktif is not None:
        s.aktif = payload.aktif
    s.updated_at = utcnow()
    catat_audit(db, admin, "UBAH_STRUKTUR", target=f"struktur:{s.id}")
    db.commit()
    return _serialize_struktur_admin(s)


@admin_router.post("/struktur/{struktur_id}/geser")
def geser_struktur(
    struktur_id: int,
    arah: str = Query(pattern="^(atas|bawah)$"),
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    """Atur tata letak: naikkan/turunkan posisi anggota pada daftar beranda."""
    s = db.get(StrukturOrganisasi, struktur_id)
    if not s:
        raise HTTPException(404, "Anggota kepengurusan tidak ditemukan.")
    rows = (
        db.query(StrukturOrganisasi)
        .order_by(
            StrukturOrganisasi.level.asc(),
            StrukturOrganisasi.urutan.asc(),
            StrukturOrganisasi.id.asc(),
        )
        .all()
    )
    idx = rows.index(s)
    tujuan = idx - 1 if arah == "atas" else idx + 1
    if tujuan < 0 or tujuan >= len(rows):
        raise HTTPException(422, "Anggota sudah berada di posisi paling ujung.")
    rows[idx], rows[tujuan] = rows[tujuan], rows[idx]
    for i, row in enumerate(rows, start=1):
        row.urutan = i
    s.updated_at = utcnow()
    catat_audit(db, admin, "GESER_STRUKTUR", target=f"struktur:{s.id}",
                detail=f"arah={arah}")
    db.commit()
    return {"status": "ok", "urutan_baru": s.urutan}


@admin_router.delete("/struktur/{struktur_id}")
def hapus_struktur(
    struktur_id: int,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    s = db.get(StrukturOrganisasi, struktur_id)
    if not s:
        raise HTTPException(404, "Anggota kepengurusan tidak ditemukan.")
    catat_audit(db, admin, "HAPUS_STRUKTUR", target=f"struktur:{s.id}")
    db.delete(s)
    db.commit()
    return {"status": "ok"}


def _tebak_level_jabatan(jabatan: str) -> int:
    """Tebak tingkat (level) dari kata kunci jabatan; 1 = pimpinan tertinggi.

    Ketua/Kepala -> 1, Wakil & Sekretaris/Bendahara -> 2, Koordinator/Bidang/
    Divisi -> 3, lainnya (anggota/staf/komisi) -> 4.
    """
    j = (jabatan or "").lower().strip()
    if not j:
        return 4
    if "wakil" in j or "wasek" in j:
        return 2
    if "ketua" in j or "kepala upa" in j:
        return 1
    if "sekretaris" in j or "bendahara" in j:
        return 2
    if (
        "koordinator" in j or "koor" in j or "bidang" in j or "divisi" in j
        or "kepala sub" in j or "penanggung jawab" in j
    ):
        return 3
    return 4


@admin_router.post("/struktur/auto-level")
def susun_level_struktur(
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    """Susun tingkat (level) SEMUA anggota kepengurusan otomatis dari jabatan.

    Diperlukan ketika data lama masuk semuanya dengan Tingkat 1 sehingga
    beranda tampak datar tanpa susunan menurun. Hasil tetap dapat diubah
    manual per anggota lewat kolom Tingkat.
    """
    rows = (
        db.query(StrukturOrganisasi)
        .order_by(StrukturOrganisasi.level.asc(), StrukturOrganisasi.urutan.asc())
        .all()
    )
    diubah = 0
    for s in rows:
        lv = _tebak_level_jabatan(s.jabatan)
        if lv != (s.level or 1):
            s.level = lv
            diubah += 1
    catat_audit(db, admin, "AUTO_LEVEL_STRUKTUR", target="struktur",
                detail=f"diubah={diubah}")
    db.commit()
    return {
        "ok": True,
        "diubah": diubah,
        "items": [_serialize_struktur_admin(s) for s in rows],
    }


# ------------------------------------------------------- grafik statistik beranda
def _serialize_grafik_admin(g: GrafikData) -> dict:
    return {
        "id": g.id,
        "label": g.label,
        "nilai": g.nilai,
        "keterangan": g.keterangan,
        "urutan": g.urutan,
        "updated_at": iso_utc(g.updated_at),
    }


@admin_router.get("/grafik")
def daftar_grafik(
    admin=Depends(require_roles(ROLES_KONTEN)), db: Session = Depends(get_db)
):
    rows = (
        db.query(GrafikData)
        .order_by(GrafikData.urutan.asc(), GrafikData.id.asc())
        .all()
    )
    return {
        "items": [_serialize_grafik_admin(g) for g in rows],
        # Data otomatis dari sistem (per tahun pendaftaran) yang ikut tampil
        # di beranda bila admin tidak mengisi label yang sama secara manual.
        "otomatis": _hitung_pendaftaran_per_tahun(db),
    }


class GrafikCreate(BaseModel):
    label: str = Field(min_length=1, max_length=60)
    nilai: int = Field(ge=0)
    keterangan: str | None = Field(default=None, max_length=200)


@admin_router.post("/grafik", status_code=201)
def buat_grafik(
    payload: GrafikCreate,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    """Tambah titik data grafik. Data baru otomatis tampil di beranda."""
    urutan_terakhir = db.query(GrafikData.urutan).order_by(
        GrafikData.urutan.desc()
    ).first()
    g = GrafikData(
        label=payload.label.strip(),
        nilai=payload.nilai,
        keterangan=(payload.keterangan or "").strip() or None,
        urutan=((urutan_terakhir[0] + 1) if urutan_terakhir else 1),
        created_by=admin.id,
    )
    db.add(g)
    catat_audit(db, admin, "TAMBAH_GRAFIK", target=f"grafik:{g.label}")
    db.commit()
    return _serialize_grafik_admin(g)


class GrafikUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=60)
    nilai: int | None = Field(default=None, ge=0)
    keterangan: str | None = Field(default=None, max_length=200)


@admin_router.patch("/grafik/{grafik_id}")
def ubah_grafik(
    grafik_id: int,
    payload: GrafikUpdate,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    g = db.get(GrafikData, grafik_id)
    if not g:
        raise HTTPException(404, "Data grafik tidak ditemukan.")
    if payload.label is not None:
        g.label = payload.label.strip()
    if payload.nilai is not None:
        g.nilai = payload.nilai
    if "keterangan" in payload.model_fields_set:
        g.keterangan = (payload.keterangan or "").strip() or None
    g.updated_at = utcnow()
    catat_audit(db, admin, "UBAH_GRAFIK", target=f"grafik:{g.id}")
    db.commit()
    return _serialize_grafik_admin(g)


@admin_router.post("/grafik/{grafik_id}/geser")
def geser_grafik(
    grafik_id: int,
    arah: str = Query(pattern="^(atas|bawah)$"),
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    g = db.get(GrafikData, grafik_id)
    if not g:
        raise HTTPException(404, "Data grafik tidak ditemukan.")
    rows = (
        db.query(GrafikData)
        .order_by(GrafikData.urutan.asc(), GrafikData.id.asc())
        .all()
    )
    idx = rows.index(g)
    tujuan = idx - 1 if arah == "atas" else idx + 1
    if tujuan < 0 or tujuan >= len(rows):
        raise HTTPException(422, "Data sudah berada di posisi paling ujung.")
    rows[idx], rows[tujuan] = rows[tujuan], rows[idx]
    for i, row in enumerate(rows, start=1):
        row.urutan = i
    g.updated_at = utcnow()
    catat_audit(db, admin, "GESER_GRAFIK", target=f"grafik:{g.id}", detail=f"arah={arah}")
    db.commit()
    return {"status": "ok", "urutan_baru": g.urutan}


@admin_router.delete("/grafik/{grafik_id}")
def hapus_grafik(
    grafik_id: int,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    g = db.get(GrafikData, grafik_id)
    if not g:
        raise HTTPException(404, "Data grafik tidak ditemukan.")
    catat_audit(db, admin, "HAPUS_GRAFIK", target=f"grafik:{g.id}")
    db.delete(g)
    db.commit()
    return {"status": "ok"}


class GrafikImporItem(BaseModel):
    label: str = Field(min_length=1, max_length=60)
    nilai: int = Field(ge=0)
    keterangan: str | None = Field(default=None, max_length=200)


class GrafikImpor(BaseModel):
    """Impor massal data grafik (untuk visualisasi batang/lingkaran)."""

    items: list[GrafikImporItem] = Field(min_length=1, max_length=200)
    mode: str = Field(default="tambah", pattern="^(tambah|ganti)$")


@admin_router.post("/grafik/impor", status_code=201)
def impor_grafik(
    payload: GrafikImpor,
    admin=Depends(require_roles(ROLES_KONTEN)),
    db: Session = Depends(get_db),
):
    """Impor banyak titik data grafik sekaligus (tempel/unggah CSV dari admin).

    - mode "tambah": baris baru disambung di akhir urutan;
    - mode "ganti" : seluruh data manual diganti dengan baris impor
      (data otomatis dari sistem tetap digabungkan saat tampil).
    """
    if payload.mode == "ganti":
        jumlah_hapus = db.query(GrafikData).count()
        db.query(GrafikData).delete()
        urutan_awal = 0
    else:
        jumlah_hapus = 0
        terakhir = db.query(GrafikData.urutan).order_by(
            GrafikData.urutan.desc()
        ).first()
        urutan_awal = terakhir[0] if terakhir else 0

    dibuat = []
    for i, item in enumerate(payload.items, start=1):
        g = GrafikData(
            label=item.label.strip(),
            nilai=item.nilai,
            keterangan=(item.keterangan or "").strip() or None,
            urutan=urutan_awal + i,
            created_by=admin.id,
        )
        db.add(g)
        dibuat.append(f"{g.label}={g.nilai}")
    catat_audit(
        db, admin, "IMPOR_GRAFIK",
        target=f"grafik ({len(payload.items)} baris)",
        detail=f"mode={payload.mode}; " + ", ".join(dibuat[:10]) + ("..." if len(dibuat) > 10 else ""),
    )
    db.commit()
    rows = (
        db.query(GrafikData)
        .order_by(GrafikData.urutan.asc(), GrafikData.id.asc())
        .all()
    )
    return {
        "status": "ok",
        "mode": payload.mode,
        "dihapus": jumlah_hapus,
        "ditambahkan": len(payload.items),
        "items": [_serialize_grafik_admin(g) for g in rows],
    }
