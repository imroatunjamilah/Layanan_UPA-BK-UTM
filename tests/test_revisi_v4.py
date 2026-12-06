"""Uji revisi v4: struktur kepengurusan beranda + grafik statistik beranda.

Fitur:
- CRUD /api/admin/struktur (RBAC admin & pengelola_konten) + geser tata letak.
- CRUD /api/admin/grafik (RBAC admin & pengelola_konten) + geser urutan.
- Publik /api/beranda menyertakan struktur (aktif saja) & grafik.
- Pengaturan judul/deskripsi/tampil via PUT /api/admin/beranda.
"""
import pytest


@pytest.fixture()
def pengelola_headers(client, db):
    """Header token role pengelola_konten."""
    from app.models import User
    from app.security import hash_password

    db.add(User(
        username="pengelola2", password_hash=hash_password("sandi-Pengelola2"),
        role="pengelola_konten", nama_lengkap="Pengelola Dua", is_active=True,
    ))
    db.commit()
    login = client.post("/api/admin/login", json={
        "username": "pengelola2", "password": "sandi-Pengelola2",
    })
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


# ---------------------------------------------------------------- struktur
def test_struktur_crud_dan_urutan(client, db, admin_headers):
    r1 = client.post("/api/admin/struktur", headers=admin_headers, json={
        "nama": "Dr. Ahmad Fauzi, M.Psi", "jabatan": "Kepala UPA BK",
    })
    assert r1.status_code == 201
    r2 = client.post("/api/admin/struktur", headers=admin_headers, json={
        "nama": "Siti Rahmawati, S.Psi", "jabatan": "Konselor",
        "unit": "Bidang Personal", "aktif": True,
    })
    assert r2.status_code == 201
    id1, id2 = r1.json()["id"], r2.json()["id"]

    # Daftar terurut: item pertama lebih dulu dibuat -> urutan 1.
    daftar = client.get("/api/admin/struktur", headers=admin_headers).json()["items"]
    assert [d["nama"] for d in daftar] == ["Dr. Ahmad Fauzi, M.Psi", "Siti Rahmawati, S.Psi"]

    # Geser naik: Siti pindah ke urutan 1.
    geser = client.post(f"/api/admin/struktur/{id2}/geser?arah=atas", headers=admin_headers)
    assert geser.status_code == 200
    daftar = client.get("/api/admin/struktur", headers=admin_headers).json()["items"]
    assert [d["nama"] for d in daftar] == ["Siti Rahmawati, S.Psi", "Dr. Ahmad Fauzi, M.Psi"]

    # Geser di posisi paling atas ditolak.
    assert client.post(f"/api/admin/struktur/{id2}/geser?arah=atas",
                       headers=admin_headers).status_code == 422
    assert client.post(f"/api/admin/struktur/{id2}/geser?arah=melayang",
                       headers=admin_headers).status_code == 422

    # Edit: nonaktifkan sehingga tidak tampil di publik.
    ubah = client.patch(f"/api/admin/struktur/{id2}", headers=admin_headers, json={
        "aktif": False, "unit": "Bidang Karier",
    })
    assert ubah.status_code == 200
    assert ubah.json()["aktif"] is False
    assert ubah.json()["unit"] == "Bidang Karier"

    # Publik hanya menampilkan anggota aktif.
    publik = client.get("/api/beranda").json()
    assert [s["nama"] for s in publik["struktur"]] == ["Dr. Ahmad Fauzi, M.Psi"]

    # Hapus.
    assert client.delete(f"/api/admin/struktur/{id1}", headers=admin_headers).status_code == 200
    daftar = client.get("/api/admin/struktur", headers=admin_headers).json()["items"]
    assert len(daftar) == 1 and daftar[0]["id"] == id2


def test_struktur_pengaturan_teks_dan_tampil(client, admin_headers):
    for key, value in [
        ("judul_struktur", "Kepengurusan UPA BK"),
        ("deskripsi_struktur", "Susunan organisasi periode ini."),
        ("tampil_struktur", "0"),
    ]:
        r = client.put("/api/admin/beranda", headers=admin_headers,
                       json={"key": key, "value": value, "status": "published"})
        assert r.status_code == 200
    data = client.get("/api/beranda").json()
    assert data["pengaturan"]["judul_struktur"] == "Kepengurusan UPA BK"
    assert data["tampil"]["struktur"] is False


def test_struktur_tanpa_login_ditolak(client):
    assert client.get("/api/admin/struktur").status_code == 401
    assert client.post("/api/admin/struktur", json={"nama": "x", "jabatan": "y"}).status_code == 401


def test_struktur_dikelola_pengelola_konten(client, pengelola_headers):
    r = client.post("/api/admin/struktur", headers=pengelola_headers, json={
        "nama": "Nurul Hidayati, S.Psi", "jabatan": "Konselor Bidang Personal",
    })
    assert r.status_code == 201
    assert client.get("/api/admin/struktur", headers=pengelola_headers).status_code == 200


# ---------------------------------------------------------------- grafik
def test_grafik_crud_dan_data_baru_langsung_tampil(client, admin_headers):
    r1 = client.post("/api/admin/grafik", headers=admin_headers, json={"label": "2025", "nilai": 120})
    assert r1.status_code == 201
    r2 = client.post("/api/admin/grafik", headers=admin_headers, json={
        "label": "2026", "nilai": 85, "keterangan": "data sementara",
    })
    assert r2.status_code == 201
    id1, id2 = r1.json()["id"], r2.json()["id"]

    # Publik: data terurut (2025 dulu), termasuk keterangan.
    publik = client.get("/api/beranda").json()
    assert [g["label"] for g in publik["grafik"]["items"]] == ["2025", "2026"]
    assert publik["grafik"]["items"][0]["nilai"] == 120
    assert publik["grafik"]["items"][1]["keterangan"] == "data sementara"
    assert publik["grafik"]["jenis"] == "bar"

    # Geser urutan: 2026 naik ke posisi pertama.
    assert client.post(f"/api/admin/grafik/{id2}/geser?arah=atas",
                       headers=admin_headers).status_code == 200
    publik = client.get("/api/beranda").json()
    assert [g["label"] for g in publik["grafik"]["items"]] == ["2026", "2025"]

    # Edit nilai data lama: grafik langsung menyesuaikan.
    ubah = client.patch(f"/api/admin/grafik/{id1}", headers=admin_headers, json={"nilai": 150})
    assert ubah.status_code == 200
    publik = client.get("/api/beranda").json()
    assert dict((g["label"], g["nilai"]) for g in publik["grafik"]["items"])["2025"] == 150

    # Jenis grafik bisa diganti ke garis.
    client.put("/api/admin/beranda", headers=admin_headers,
               json={"key": "grafik_jenis", "value": "garis", "status": "published"})
    assert client.get("/api/beranda").json()["grafik"]["jenis"] == "garis"

    # Validasi: nilai negatif ditolak.
    assert client.post("/api/admin/grafik", headers=admin_headers,
                       json={"label": "x", "nilai": -5}).status_code == 422

    # Hapus bersih.
    assert client.delete(f"/api/admin/grafik/{id1}", headers=admin_headers).status_code == 200
    assert client.delete(f"/api/admin/grafik/{id2}", headers=admin_headers).status_code == 200
    assert client.get("/api/admin/grafik", headers=admin_headers).json()["items"] == []


def test_grafik_tanpa_login_ditolak(client):
    assert client.get("/api/admin/grafik").status_code == 401
    assert client.post("/api/admin/grafik", json={"label": "2025", "nilai": 1}).status_code == 401


def test_grafik_dikelola_pengelola_konten(client, pengelola_headers):
    r = client.post("/api/admin/grafik", headers=pengelola_headers,
                    json={"label": "2025", "nilai": 10})
    assert r.status_code == 201
    assert client.get("/api/admin/grafik", headers=pengelola_headers).status_code == 200
