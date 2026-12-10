"""Revisi v8: papan kolom antrean dashboard admin.

Permintaan pengguna: antrean dipisah menjadi beberapa kolom sesuai tahapan -
Belum Diatur, Terjadwal, Tindak Lanjut, Selesai, Dibatalkan.

- /api/admin/antrean kembali memuat hitungan per status (per_status) dan
  per kelompok kolom (kelompok) plus daftar kelompok_opsi.
- Filter ?kelompok=... dan ?status=... untuk mengisi tiap kolom papan.
- Setiap item antrean membawa key "kelompok" hasil pemetaan status.
- Endpoint penindakan lama (tindak-lanjut) tetap memindahkan kasus ke
  kolom Tindak Lanjut.
"""
from app.models import Followup

from .conftest import register_student, submit_dass


def _set_status(db, registration_id: int, status: str) -> None:
    """Ubah status antrean langsung di DB (simulasi keputusan admin)."""
    fu = db.query(Followup).filter(Followup.registration_id == registration_id).first()
    assert fu is not None, "Followup wajib ada setelah pendaftaran"
    fu.status = status
    db.commit()


def _daftar4(client):
    a = register_student(client, nama="Andi Baru")
    b = register_student(client, nama="Budi Jadwal")
    c = register_student(client, nama="Citra TL")
    d = register_student(client, nama="Dewi Selesai")
    for reg in (a, b, c, d):
        submit_dass(client, reg, answers={str(i): 0 for i in range(1, 22)})
    return a, b, c, d


# ---------------------------------------------------------------- hitungan papan
def test_papan_kolom_hitungan_dan_kelompok_item(client, db, admin_headers):
    a, b, c, d = _daftar4(client)
    _set_status(db, b["registration_id"], "dijadwalkan")
    _set_status(db, c["registration_id"], "perlu_tindak_lanjut")
    _set_status(db, d["registration_id"], "selesai")

    res = client.get("/api/admin/antrean?kategori=semua", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()

    # Hitungan per kelompok kolom
    assert data["kelompok"]["belum_diatur"] == 1
    assert data["kelompok"]["terjadwal"] == 1
    assert data["kelompok"]["tindak_lanjut"] == 1
    assert data["kelompok"]["selesai"] == 1
    assert data["kelompok"]["dibatalkan"] == 0

    # Hitungan per status
    assert data["per_status"].get("menunggu_ditinjau") == 1
    assert data["per_status"].get("dijadwalkan") == 1
    assert data["per_status"].get("perlu_tindak_lanjut") == 1
    assert data["per_status"].get("selesai") == 1

    # Opsi kelompok lengkap untuk papan kolom (urut tahapan)
    kunci = [o["value"] for o in data["kelompok_opsi"]]
    assert kunci == ["belum_diatur", "terjadwal", "tindak_lanjut", "selesai", "dibatalkan"]

    # Setiap item membawa kelompoknya masing-masing
    per_item = {i["registration_id"]: i["kelompok"] for i in data["items"]}
    assert per_item[a["registration_id"]] == "belum_diatur"
    assert per_item[b["registration_id"]] == "terjadwal"
    assert per_item[c["registration_id"]] == "tindak_lanjut"
    assert per_item[d["registration_id"]] == "selesai"

    # Kompatibilitas: hitungan urgent/reguler lama tetap ada
    assert "total_urgent" in data and "total_reguler" in data


# ---------------------------------------------------------------- filter kelompok
def test_filter_kelompok_antrean(client, db, admin_headers):
    a = register_student(client, nama="Andi Baru")
    b = register_student(client, nama="Budi Jadwal")
    submit_dass(client, a, answers={str(i): 0 for i in range(1, 22)})
    submit_dass(client, b, answers={str(i): 3 for i in range(1, 22)})
    _set_status(db, b["registration_id"], "dijadwalkan")

    res = client.get(
        "/api/admin/antrean?kategori=semua&kelompok=terjadwal", headers=admin_headers)
    assert res.status_code == 200
    ids = [i["registration_id"] for i in res.json()["items"]]
    assert ids == [b["registration_id"]]

    res2 = client.get(
        "/api/admin/antrean?kategori=semua&kelompok=belum_diatur", headers=admin_headers)
    assert res2.status_code == 200
    ids2 = [i["registration_id"] for i in res2.json()["items"]]
    assert ids2 == [a["registration_id"]]

    # Kelompok tidak dikenal -> 422
    res3 = client.get(
        "/api/admin/antrean?kategori=semua&kelompok=aneh", headers=admin_headers)
    assert res3.status_code == 422


# ---------------------------------------------------------------- filter status
def test_filter_status_persis(client, db, admin_headers):
    a = register_student(client, nama="Andi Selesai")
    b = register_student(client, nama="Budi Menunggu")
    submit_dass(client, a, answers={str(i): 0 for i in range(1, 22)})
    submit_dass(client, b, answers={str(i): 0 for i in range(1, 22)})
    _set_status(db, a["registration_id"], "selesai")

    res = client.get(
        "/api/admin/antrean?kategori=semua&status=selesai", headers=admin_headers)
    assert res.status_code == 200
    ids = [i["registration_id"] for i in res.json()["items"]]
    assert ids == [a["registration_id"]]

    # Status tidak dikenal -> 422
    res2 = client.get(
        "/api/admin/antrean?kategori=semua&status=tidak_ada", headers=admin_headers)
    assert res2.status_code == 422


# ---------------------------------------------------------------- alur nyata TL
def test_tindak_lanjut_endpoint_masuk_kolom_tl(client, db, admin_headers):
    a = register_student(client, nama="Andi TL")
    submit_dass(client, a, answers={str(i): 0 for i in range(1, 22)})

    res = client.post(
        f"/api/admin/registrations/{a['registration_id']}/tindak-lanjut",
        headers=admin_headers, json={"catatan": "pantau mingguan"},
    )
    assert res.status_code == 200

    res2 = client.get(
        "/api/admin/antrean?kategori=semua&kelompok=tindak_lanjut", headers=admin_headers)
    assert res2.status_code == 200
    ids = [i["registration_id"] for i in res2.json()["items"]]
    assert a["registration_id"] in ids
    item = next(i for i in res2.json()["items"] if i["registration_id"] == a["registration_id"])
    assert item["status"] == "perlu_tindak_lanjut"
    assert item["status_label"] == "Membutuhkan Tindak Lanjut"


# ---------------------------------------------------------------- kategori lama utuh
def test_kategori_urgent_reguler_tetap_berfungsi(client, db, admin_headers):
    a, b, c, d = _daftar4(client)
    _set_status(db, b["registration_id"], "dijadwalkan")

    res = client.get("/api/admin/antrean?kategori=semua", headers=admin_headers)
    data = res.json()
    assert len(data["items"]) == 4
    assert data["kategori"] == "semua"
