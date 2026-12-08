"""Aplikasi FastAPI UPA BK UTM.

- Semua API berada di bawah /api (diaktifkan routers).
- Frontend statis (Bahasa Indonesia) dilayani dari folder frontend/ di root.
- Saat startup: database & tabel dibuat otomatis; akun admin awal dibuat bila
  belum ada user sama sekali (kredensial dari env, wajib diganti).
"""
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .config import settings
from .database import SessionLocal, init_db
from .models import SiteSetting, User
from .routers import admin, beranda, chat, dashboard, dass21, konselor, registrations
from .security import hash_password

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("app.main")

FRONTEND_DIR = settings.BASE_DIR / "frontend"

PAGES = [
    "index", "registrasi", "dass21", "chatbot", "admin-login", "admin-dashboard",
    "konselor-login", "konselor",
]


def _ensure_bootstrap_admin() -> None:
    """Membuat akun admin awal bila belum ada user sama sekali.

    Idempoten (aman dijalankan berulang) dan berlaku di lingkungan mana pun,
    sehingga deployment baru (mis. Render) langsung punya akun admin tanpa
    perlu akses shell.

    - APP_ENV development/test : pakai default admin/admin123 bila env kosong.
    - APP_ENV production       : wajib isi ADMIN_USERNAME & ADMIN_PASSWORD lewat
      environment; bila kosong/masih default, akun TIDAK dibuat demi keamanan
      (jangan pernah pakai sandi default di internet) dan aplikasi mencatat
      peringatan di log.
    """
    db = SessionLocal()
    try:
        if db.query(User).count() > 0:
            return
        username = settings.ADMIN_USERNAME
        password = settings.ADMIN_PASSWORD
        produksi = settings.APP_ENV == "production"
        if produksi and (not password or password == "admin123"):
            logger.warning(
                "APP_ENV=production tetapi ADMIN_PASSWORD belum diisi lewat Environment. "
                "Akun admin TIDAK dibuat demi keamanan. Isi ADMIN_USERNAME & "
                "ADMIN_PASSWORD di dashboard Render (Web Service -> Environment) "
                "lalu klik Manual Deploy / Restart.",
            )
            return
        db.add(User(
            username=username,
            password_hash=hash_password(password),
            role="admin",
            nama_lengkap="Administrator Utama",
            is_active=True,
        ))
        db.commit()
        logger.warning(
            "Akun admin awal dibuat (username=%s). SEGERA ganti sandi lewat menu "
            "Ganti Sandi di dashboard admin!",
            username,
        )
    finally:
        db.close()


# Penanda (site_settings) bahwa proses auto-seed data demo sudah pernah
# diproses di database ini. Key diawali "#" (konvensi kunci internal) dan
# status "draft" agar tidak ikut tayang di API publik /api/beranda.
DEMO_AUTOSEED_KEY = "#demo_autoseed"


def _ensure_demo_data(_session_factory=None) -> None:
    """Mengisi data demo otomatis saat aplikasi berjalan (permintaan pengguna).

    Dulu "Isi Data Demo" hanya bisa dipicu manual dari menu Pengaturan Sistem;
    menu tersebut dihapus pada revisi v5 sehingga data demo tidak pernah ada
    di produksi. Kini diisi otomatis saat startup.

    Aman dijalankan berulang (idempoten):
    - Sudah ada jejak data demo -> tidak diisi ulang.
    - Sudah pernah diproses     -> penanda site_settings membuat startup
      berikutnya melompat, sehingga bila admin sengaja menghapus data demo
      lewat API, data demo TIDAK muncul lagi otomatis.
    - Kegagalan tidak menghentikan startup (dilaporkan ke log saja).

    `_session_factory` opsional: dipakai pengujian agar fungsi dijalankan
    terhadap database uji, bukan database aplikasi.
    """
    factory = _session_factory or SessionLocal
    db = factory()
    try:
        if db.get(SiteSetting, DEMO_AUTOSEED_KEY) is not None:
            return  # sudah pernah diproses sebelumnya
        from .services.demo_data import demo_sudah_ada, isi_data_demo

        if not demo_sudah_ada(db):
            hasil = isi_data_demo(db)
            logger.info(
                "Data demo diisi otomatis saat startup: %s",
                hasil.get("ringkasan", {}),
            )
        else:
            logger.info("Data demo sudah ada di database; auto-seed dilewati.")
        db.add(SiteSetting(key=DEMO_AUTOSEED_KEY, value="1", status="draft"))
        db.commit()
    except Exception:
        db.rollback()
        logger.exception(
            "Gagal mengisi data demo otomatis - startup tetap berjalan. "
            "Data demo bisa diisi manual lewat API admin (POST /api/admin/demo-data)."
        )
    finally:
        db.close()


def create_app(init_db_on_start: bool = True) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app: FastAPI):
        if init_db_on_start:
            init_db()
            _ensure_bootstrap_admin()
            _ensure_demo_data()
            logger.info("Database siap: %s", settings.DATABASE_URL)
        yield

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        docs_url="/api/docs",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],  # prototipe: frontend dilayani same-origin; perketat saat produksi
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(registrations.router)
    app.include_router(dass21.router)
    app.include_router(chat.router)
    app.include_router(admin.router)
    app.include_router(dashboard.router)
    app.include_router(konselor.router)
    app.include_router(beranda.router)
    app.include_router(beranda.admin_router)

    @app.get("/api/health")
    def health():
        return {"status": "ok", "app": settings.APP_NAME, "versi": settings.APP_VERSION}

    if FRONTEND_DIR.exists():
        app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="frontend")
        app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="site")
    else:  # pragma: no cover - hanya bila folder frontend dihapus
        logger.warning("Folder frontend tidak ditemukan; hanya API yang dilayani.")

    return app


app = create_app()
