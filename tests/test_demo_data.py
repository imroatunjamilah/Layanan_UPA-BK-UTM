"""Uji fitur data demo (5 admin, 10 konselor, 20 konseling).

Menu Pengaturan Sistem -> tombol Isi/Hapus Data Demo:
- POST   /api/admin/demo-data : isi data fiktif deterministik (DEMO-* / @demo.upabk.id)
- DELETE /api/admin/demo-data : hapus utuh data demo tanpa menyentuh data asli
- GET    /api/admin/demo-data/status
"""
import pytest

DEMO_EMAIL = "%@demo.upabk.id"
DEMO_NIM = "DEMO-%"


def _demo_regs(db):
    from app.models import Registration

    return db.query(Registration).filter(Registration.nim.like(DEMO_NIM)).all()


@pytest.fixture()
def seeded(client, db, admin_headers):
    resp = client.post("/api/admin/demo-data", headers=admin_headers)
    assert resp.status_code == 200
    return resp.json()


def test_isi_demo_persis_5_admin_10_konselor_20_konseling(client, db, admin_headers, seeded):
    from app.models import (
        BeritaItem,
        CounselingReportRevision,
        CounselingReport,
        Dass21Response,
        EventItem,
        Followup,
        FollowupRecommendation,
        Petugas,
        Schedule,
        User,
    )

    akun_admin = db.query(User).filter(User.email.like(DEMO_EMAIL)).filter(
        User.role.in_(("admin", "admin_layanan", "pengelola_konten"))
    ).count()
    akun_konselor = db.query(User).filter(User.email.like(DEMO_EMAIL)).filter(
        User.role == "konselor"
    ).count()
    assert akun_admin == 5
    assert akun_konselor == 10
    # Semua konselor punya baris Petugas terhubung.
    assert db.query(Petugas).filter(Petugas.email.like(DEMO_EMAIL)).count() == 10

    regs = _demo_regs(db)
    assert len(regs) == 20

    reg_ids = [r.id for r in regs]
    assert db.query(Dass21Response).filter(
        Dass21Response.registration_id.in_(reg_ids)
    ).count() == 19  # 1 klien sengaja tanpa skrining
    assert db.query(Followup).filter(Followup.registration_id.in_(reg_ids)).count() == 20
    assert db.query(Schedule).filter(Schedule.registration_id.in_(reg_ids)).count() == 16
    laporan = db.query(CounselingReport).filter(
        CounselingReport.registration_id.in_(reg_ids)
    ).all()
    assert len(laporan) == 7
    assert all(r.status == "terkirim" for r in laporan)  # tanpa approval
    assert db.query(CounselingReportRevision).filter(
        CounselingReportRevision.report_id.in_([r.id for r in laporan])
    ).count() == 1  # contoh riwayat revisi
    rekomendasi = db.query(FollowupRecommendation).filter(
        FollowupRecommendation.registration_id.in_(reg_ids)
    ).all()
    assert len(rekomendasi) == 3
    assert {r.status for r in rekomendasi} == {
        "menunggu_keputusan", "disetujui", "selesai_ditindaklanjuti",
    }

    # Variasi status antrean lengkap utk demo semua menu.
    statuses = {f.status for f in db.query(Followup).filter(
        Followup.registration_id.in_(reg_ids)
    ).all()}
    assert "perlu_ditinjau_segera" in statuses
    assert "dijadwalkan" in statuses
    assert "menunggu_ditinjau" in statuses

    # Ringkasan & daftar akun dikembalikan.
    assert seeded["ringkasan"]["registrations"] == 20
    assert seeded["ringkasan"]["admin"] == 5
    assert seeded["ringkasan"]["konselor"] == 10
    assert seeded["ringkasan"]["berita"] == 6
    assert seeded["ringkasan"]["event"] == 5
    assert len(seeded["akun"]) == 15
    usernames = {a["username"] for a in seeded["akun"]}
    assert "admin.demo1" in usernames and "konselor.demo10" in usernames

    # Berita & event demo: published + bertanda is_demo.
    assert db.query(BeritaItem).filter(BeritaItem.is_demo.is_(True)).count() == 6
    assert db.query(BeritaItem).filter(BeritaItem.is_demo.is_(True)).filter(
        BeritaItem.status == "published").count() == 6
    assert db.query(EventItem).filter(EventItem.is_demo.is_(True)).count() == 5
    # Berita demo ikut tampil di API publik.
    judul_publik = {b["judul"] for b in client.get("/api/berita").json()["items"]}
    assert "UPA BK UTM Resmi Meluncurkan Layanan Konseling Daring" in judul_publik
    # Isi berita demo ditandai jelas sebagai berita demo.
    isi_demo = [b["isi"] for b in client.get("/api/berita").json()["items"]
                if b["judul"].startswith("UPA BK UTM Resmi")]
    assert isi_demo and "(Berita demo)" in isi_demo[0]


def test_akun_demo_bisa_login_dan_konselor_lihat_klien(client, db, seeded):
    # Admin demo bisa login.
    r = client.post("/api/admin/login", json={
        "username": "admin.demo2", "password": "Demo#Admin2",
    })
    assert r.status_code == 200
    assert r.json()["role"] == "admin_layanan"

    # Konselor demo bisa login dan dashboardnya berisi klien terjadwal.
    r2 = client.post("/api/admin/login", json={
        "username": "konselor.demo1", "password": "Demo#Konselor1",
    })
    assert r2.status_code == 200
    assert r2.json()["role"] == "konselor"
    assert r2.json()["dashboard"] == "/konselor.html"

    token = r2.json()["access_token"]
    r3 = client.get("/api/konselor/dashboard", headers={
        "Authorization": f"Bearer {token}",
    })
    assert r3.status_code == 200
    data = r3.json()
    semua = (data.get("jadwal_mendatang", []) + data.get("klien_ditugaskan", [])
             + data.get("riwayat_konseling", []))
    assert len(semua) > 0


def test_isi_demo_dua_kali_ditolak(client, db, admin_headers, seeded):
    resp = client.post("/api/admin/demo-data", headers=admin_headers)
    assert resp.status_code == 409
    from app.models import Registration

    assert db.query(Registration).filter(Registration.nim.like(DEMO_NIM)).count() == 20


def test_status_demo(client, db, admin_headers, seeded):
    resp = client.get("/api/admin/demo-data/status", headers=admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["aktif"] is True
    assert data["registrations_demo"] == 20
    assert data["akun_demo"] == 15
    assert data["berita_demo"] == 6
    assert data["event_demo"] == 5


def test_hapus_demo_bersih_tanpa_sentuh_data_asli(client, db, admin_headers, seeded, sample_registration):
    resp = client.delete("/api/admin/demo-data", headers=admin_headers)
    assert resp.status_code == 200
    data = resp.json()
    assert data["ringkasan"]["registrations_dihapus"] == 20
    assert data["ringkasan"]["akun_dihapus"] == 15
    assert data["ringkasan"]["berita_dihapus"] == 6
    assert data["ringkasan"]["event_dihapus"] == 5

    from app.models import (
        BeritaItem,
        CounselingReport,
        Dass21Response,
        EventItem,
        Followup,
        FollowupRecommendation,
        Petugas,
        Registration,
        Schedule,
        ScheduleReminder,
        User,
    )

    assert db.query(Registration).filter(Registration.nim.like(DEMO_NIM)).count() == 0
    assert db.query(User).filter(User.email.like(DEMO_EMAIL)).count() == 0
    assert db.query(Petugas).filter(Petugas.email.like(DEMO_EMAIL)).count() == 0
    assert db.query(FollowupRecommendation).count() == 0
    assert db.query(BeritaItem).filter(BeritaItem.is_demo.is_(True)).count() == 0
    assert db.query(EventItem).filter(EventItem.is_demo.is_(True)).count() == 0
    # Tidak ada jadwal/skrining/laporan demo yang tersisa; data asli tetap utuh.
    reg_asli_id = sample_registration["registration_id"]
    assert db.query(Followup).filter(Followup.registration_id == reg_asli_id).count() == 1
    # Data asli masih utuh.
    assert db.query(Registration).filter(Registration.id == reg_asli_id).count() == 1
    assert db.query(ScheduleReminder).count() == 0

    # Bisa diisi ulang setelah dihapus.
    resp2 = client.post("/api/admin/demo-data", headers=admin_headers)
    assert resp2.status_code == 200


def test_pengelola_konten_tidak_bisa_isi_demo(client, db, seeded):
    from app.models import User
    from app.security import hash_password

    db.add(User(
        username="pengelola", password_hash=hash_password("sandi-Pengelola1"),
        role="pengelola_konten", nama_lengkap="Pengelola Konten", is_active=True,
    ))
    db.commit()
    login = client.post("/api/admin/login", json={
        "username": "pengelola", "password": "sandi-Pengelola1",
    })
    assert login.status_code == 200
    token = login.json()["access_token"]
    resp = client.post("/api/admin/demo-data", headers={
        "Authorization": f"Bearer {token}",
    })
    assert resp.status_code == 403


def test_demo_tanpa_login_ditolak(client):
    assert client.post("/api/admin/demo-data").status_code == 401
    assert client.delete("/api/admin/demo-data").status_code == 401
    assert client.get("/api/admin/demo-data/status").status_code == 401


# ------------------------------------------------------------------ auto-seed
def test_auto_seed_startup_sekali_jalan_dan_tidak_ulang(client, db, admin_headers):
    """Auto-seed saat startup: isi data demo bila belum ada + tulis penanda;
    startup berikutnya melompat (data demo yang dihapus admin tidak muncul lagi)."""
    from app.main import DEMO_AUTOSEED_KEY, _ensure_demo_data
    from app.models import Registration, SiteSetting
    from app.services.demo_data import demo_sudah_ada
    from tests.conftest import _State

    assert db.query(SiteSetting).filter(SiteSetting.key == DEMO_AUTOSEED_KEY).count() == 0
    assert demo_sudah_ada(db) is False

    _ensure_demo_data(_State.Session)  # startup pertama

    assert db.query(Registration).filter(Registration.nim.like(DEMO_NIM)).count() == 20
    assert db.query(SiteSetting).filter(SiteSetting.key == DEMO_AUTOSEED_KEY).count() == 1

    # Simulasi admin menghapus seluruh data demo lewat API.
    resp = client.delete("/api/admin/demo-data", headers=admin_headers)
    assert resp.status_code == 200

    _ensure_demo_data(_State.Session)  # startup berikutnya
    assert db.query(Registration).filter(Registration.nim.like(DEMO_NIM)).count() == 0


def test_penanda_auto_seed_tidak_tayang_di_api_publik(client, db):
    """Penanda internal (#demo_autoseed) status draft - tidak bocor ke /api/beranda."""
    import json as _json

    from app.main import DEMO_AUTOSEED_KEY, _ensure_demo_data
    from tests.conftest import _State

    _ensure_demo_data(_State.Session)
    payload = client.get("/api/beranda").json()
    assert DEMO_AUTOSEED_KEY not in _json.dumps(payload)
