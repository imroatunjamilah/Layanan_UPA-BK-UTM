"""Koneksi & sesi database (SQLAlchemy).

SQLite dipakai untuk pengembangan. Struktur model dibuat dengan tipe
data standar SQLAlchemy sehingga mudah dimigrasi ke PostgreSQL hanya
dengan mengubah DATABASE_URL.
"""
from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import settings


def _make_engine(url: str):
    kwargs: dict = {}
    if url.startswith("sqlite"):
        kwargs["connect_args"] = {"check_same_thread": False}
    return create_engine(url, **kwargs)


engine = _make_engine(settings.DATABASE_URL)

def _enable_sqlite_fk(dbapi_conn, _record):
    """Aktifkan penegakan foreign key di SQLite (nonaktif secara default)."""
    cursor = dbapi_conn.cursor()
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.close()


def enable_sqlite_fk(target_engine) -> None:
    """Pasang listener PRAGMA foreign_keys pada engine SQLite tertentu.

    Dipanggil untuk engine utama maupun engine uji agar perilaku FK konsisten.
    """
    if target_engine.dialect.name == "sqlite":
        event.listen(target_engine, "connect", _enable_sqlite_fk)


enable_sqlite_fk(engine)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Kelas dasar seluruh model ORM."""


def get_db():
    """Dependency FastAPI: menyediakan sesi database per-request."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def run_migrations() -> None:
    """Migrasi ringan (idempoten) untuk database lama.

    Base.metadata.create_all hanya membuat TABEL baru; kolom tambahan pada
    tabel lama perlu ALTER TABLE manual. Dipanggil otomatis oleh init_db().
    """
    insp = inspect(engine)
    tables = set(insp.get_table_names())

    def _ensure_columns(table: str, kolom: dict[str, str]) -> None:
        """Tambah kolom yang belum ada pada `table` (idempoten)."""
        if table not in tables:
            return
        cols = {c["name"] for c in insp.get_columns(table)}
        with engine.begin() as conn:
            for name, ddl in kolom.items():
                if name not in cols:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))

    _ensure_columns("followups", {
        "petugas_id": "INTEGER",
        "prioritas_override": "VARCHAR(20)",
    })

    # ---- migrasi v2 (revisi & pengembangan) ----
    _ensure_columns("users", {"email": "VARCHAR(120)"})
    _ensure_columns("petugas", {
        "email": "VARCHAR(120)",
        "telepon": "VARCHAR(30)",
        "unit_penugasan": "VARCHAR(120)",
        "user_id": "INTEGER",
    })
    _ensure_columns("registrations", {
        "status_pengguna": "VARCHAR(20) DEFAULT 'mahasiswa' NOT NULL",
        "nip": "VARCHAR(30)",
        "fakultas": "VARCHAR(120)",
        "program_studi": "VARCHAR(120)",
        "identitas_lain": "VARCHAR(120)",
        "jenis_kelamin": "VARCHAR(20)",
        "no_whatsapp": "VARCHAR(30)",
        "no_telepon_darurat": "VARCHAR(30)",
    })

    # ---- migrasi v3 (laporan tanpa approval + persetujuan tindak lanjut) ----
    _ensure_columns("counseling_reports", {
        "rekomendasi_ganti_konselor": "BOOLEAN",
        "alasan_ganti_konselor": "TEXT",
    })
    # CMS: nilai draf terpisah agar konten tayang TIDAK tertimpa saat editor
    # menyimpan pratinjau/draf sebelum diterbitkan.
    _ensure_columns("site_settings", {
        "draft_value": "TEXT",
    })

    # ---- migrasi v4 (struktur kepengurusan + grafik beranda + demo CMS) ----
    # Tabel baru (struktur_organisasi, grafik_data) dibuat otomatis oleh
    # create_all; tabel lama hanya perlu penanda data demo.
    _ensure_columns("events", {"is_demo": "BOOLEAN DEFAULT 0 NOT NULL"})
    _ensure_columns("berita", {"is_demo": "BOOLEAN DEFAULT 0 NOT NULL"})

    # ---- migrasi v5 (struktur bertingkat + jam layanan 08.00-16.00) ----
    _ensure_columns("struktur_organisasi", {
        "level": "INTEGER DEFAULT 1 NOT NULL",
    })


def init_db() -> None:
    """Membuat seluruh tabel bila belum ada + menjalankan migrasi (idempoten)."""
    from . import models  # noqa: F401  (pastikan model terdaftar)

    Base.metadata.create_all(bind=engine)
    run_migrations()
