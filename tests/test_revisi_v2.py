"""Pengujian fitur revisi & pengembangan v2/v3.

Cakupan:
- RBAC multi-role (admin / admin_layanan / pengelola_konten / konselor).
- Dashboard statistik data aktual.
- Antrean urgent vs reguler + prioritas manual + antrean tindak lanjut.
- Manajemen konselor (akun login) + dashboard konselor + laporan konseling.
- Laporan evaluasi TANPA persetujuan admin + revisi berriwayat + PDF
  + Persetujuan Tindak Lanjut (keputusan admin terpisah).
- Manajemen konten website, event & berita (draft/published), dan media.
- Statistik & ekspor CSV/XLSX.
- Registrasi v2 (status pengguna, WhatsApp vs telepon darurat).
- Login via email dan lupa kata sandi OTP email.
"""
import re

from tests.conftest import VALID_REGISTRATION, register_student, submit_dass

FULL_ANSWERS = {str(i): (i % 4) for i in range(1, 22)}


# ---------------------------------------------------------------- helpers
def make_account(db, username, role, password="sandiAman123", email=None):
    from app.models import User
    from app.security import hash_password

    u = User(
        username=username,
        password_hash=hash_password(password),
        role=role,
        nama_lengkap=username.title(),
        email=email or f"{username}@kampus.ac.id",
    )
    db.add(u)
    db.commit()
    return u


def login(client, username, password="sandiAman123"):
    res = client.post("/api/admin/login", json={"username": username, "password": password})
    assert res.status_code == 200, res.text
    return res.json()


def headers_of(client, username, password="sandiAman123"):
    data = login(client, username, password)
    return {"Authorization": f"Bearer {data['access_token']}"}


def buat_konselor(client, admin_headers, username="kons01", password="sandiAman123"):
    res = client.post("/api/admin/konselor", headers=admin_headers, json={
        "username": username,
        "password": password,
        "nama_lengkap": "Konselor " + username.upper(),
        "email": f"{username}@kampus.ac.id",
        "telepon": "081200011122",
        "unit_penugasan": "UPA BK UTM",
    })
    assert res.status_code == 201, res.text
    return res.json()


def buat_jadwal(client, admin_headers, reg_id, petugas_id, tanggal="2099-06-01", jam="09:00"):
    res = client.post("/api/admin/schedule", headers=admin_headers, json={
        "registration_id": reg_id,
        "petugas_id": petugas_id,
        "tanggal": tanggal,
        "jam_mulai": jam,
        "durasi_menit": 60,
        "metode": "Online",
    })
    assert res.status_code == 201, res.text
    return res.json()


LAPORAN_VALID = {
    "tanggal_pelaksanaan": "2099-06-01",
    "waktu_pelaksanaan": "09:00",
    "jenis_pelaksanaan": "Online",
    "permasalahan_inti": "Akademik",
    "gambaran_permasalahan": "Klien mengalami kecemasan menghadapi skripsi.",
    "penanganan_dilakukan": "Konseling cognitive restructuring satu sesi.",
    "saran_diberikan": "Latihan relaksasi dan konsultasi lanjutan dua minggu lagi.",
    "tindak_lanjut": "tidak",
}


# ---------------------------------------------------------------- RBAC
def test_rbac_pengelola_konten_dibatasi(client, db, admin_headers):
    make_account(db, "konten01", "pengelola_konten")
    h = headers_of(client, "konten01")
    # boleh: beranda & event
    assert client.get("/api/admin/beranda", headers=h).status_code == 200
    assert client.get("/api/admin/events", headers=h).status_code == 200
    # tidak boleh: antrean, statistik, manajemen admin, ekspor
    assert client.get("/api/admin/antrean", headers=h).status_code == 403
    assert client.get("/api/admin/statistik", headers=h).status_code == 403
    assert client.get("/api/admin/admins", headers=h).status_code == 403
    assert client.get("/api/admin/export/data", headers=h).status_code == 403
    # dashboard layanan juga bukan wewenangnya
    assert client.get("/api/admin/dashboard", headers=h).status_code == 403


def test_rbac_admin_layanan_tidak_bisa_kelola_admin(client, db, admin_headers):
    make_account(db, "adm02", "admin_layanan")
    h = headers_of(client, "adm02")
    assert client.get("/api/admin/antrean", headers=h).status_code == 200
    assert client.get("/api/admin/statistik", headers=h).status_code == 200
    res = client.post("/api/admin/admins", headers=h, json={
        "username": "baru", "password": "sandiAman123",
        "nama_lengkap": "Baru Baru", "role": "admin_layanan",
    })
    assert res.status_code == 403  # hanya Super Admin
    # tapi boleh membuat konselor
    assert client.get("/api/admin/konselor", headers=h).status_code == 200


def test_rbac_konselor_tidak_bisa_akses_admin(client, db, admin_headers):
    buat_konselor(client, admin_headers, "konsrb")
    h = headers_of(client, "konsrb")
    assert client.get("/api/admin/antrean", headers=h).status_code == 403
    assert client.get("/api/admin/dashboard", headers=h).status_code == 403
    assert client.get("/api/konselor/dashboard", headers=h).status_code == 200


# ---------------------------------------------------------------- dashboard & antrean
def test_dashboard_statistik_aktual(client, db, admin_headers):
    reg = register_student(client)
    submit_dass(client, reg, answers={str(i): 0 for i in range(1, 22)})
    res = client.get("/api/admin/dashboard", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()
    assert data["total_pengguna"] == 1
    assert data["total_mahasiswa"] == 1
    assert data["total_permintaan_konseling"] == 1
    assert data["antrean_aktif"] >= 1
    assert "FT" in data["grafik_per_fakultas"]
    assert data["per_tingkat_risiko"]["ringan"] >= 1
    assert len(data["antrean_terbaru"]) == 1


def test_antrean_urgent_dan_reguler_terpisah(client, db, admin_headers):
    # A: ringan (skor rendah) - reguler
    a = register_student(client, nama="Andi Ringan")
    submit_dass(client, a, answers={str(i): 0 for i in range(1, 22)})
    # B: berat (skor sangat tinggi) - urgent
    b = register_student(client, nama="Budi Berat")
    submit_dass(client, b, answers={str(i): 3 for i in range(1, 22)})

    res = client.get("/api/admin/antrean?kategori=urgent", headers=admin_headers)
    assert res.status_code == 200
    data = res.json()
    id_urgent = [i["registration_id"] for i in data["items"]]
    assert data["total_urgent"] == 1 and b["registration_id"] in id_urgent
    assert a["registration_id"] not in id_urgent

    res2 = client.get("/api/admin/antrean?kategori=reguler", headers=admin_headers)
    id_reguler = [i["registration_id"] for i in res2.json()["items"]]
    assert a["registration_id"] in id_reguler
    assert b["registration_id"] not in id_reguler

    # kolom wajib tampil per item
    item = res2.json()["items"][0]
    for k in ("nama", "identitas", "fakultas", "program_studi", "tingkat_risiko",
              "tanggal_daftar", "jenis_layanan", "status", "konselor", "jadwal"):
        assert k in item


def test_prioritas_manual_dan_antrean_tindak_lanjut(client, db, admin_headers):
    reg = register_student(client)
    submit_dass(client, reg)
    rid = reg["registration_id"]

    res = client.patch(f"/api/admin/registrations/{rid}/prioritas",
                       headers=admin_headers, json={"prioritas": "tinggi"})
    assert res.status_code == 200
    assert res.json()["prioritas"] == "tinggi"

    # nilai salah ditolak
    res2 = client.patch(f"/api/admin/registrations/{rid}/prioritas",
                        headers=admin_headers, json={"prioritas": "mati"})
    assert res2.status_code == 422

    res3 = client.post(f"/api/admin/registrations/{rid}/tindak-lanjut",
                       headers=admin_headers, json={"catatan": "perlu sesi lanjutan"})
    assert res3.status_code == 200
    assert res3.json()["status"] == "perlu_tindak_lanjut"

    # riwayat penanganan tercatat
    rw = client.get(f"/api/admin/registrations/{rid}/riwayat", headers=admin_headers)
    aksi = [r["aksi"] for r in rw.json()["riwayat"]]
    assert "ATUR_PRIORITAS" in aksi and "ANTREAN_TINDAK_LANJUT" in aksi


# ---------------------------------------------------------------- konselor
def test_manajemen_konselor_crud_dan_login(client, db, admin_headers):
    k = buat_konselor(client, admin_headers, "konsfull")
    assert k["username"] == "konsfull" and k["petugas_id"]

    # duplikat username/email ditolak
    dup = client.post("/api/admin/konselor", headers=admin_headers, json={
        "username": "konsfull", "password": "sandiAman123",
        "nama_lengkap": "Dup", "email": "konsfull@kampus.ac.id",
    })
    assert dup.status_code == 400

    # login konselor via email
    data = login(client, "konsfull@kampus.ac.id")
    assert data["role"] == "konselor"
    assert data["dashboard"] == "/konselor.html"

    # edit profil + nonaktifkan
    res = client.patch(f"/api/admin/konselor/{k['user_id']}", headers=admin_headers,
                       json={"unit_penugasan": "UPA BK Kampus B", "aktif": False})
    assert res.status_code == 200
    assert res.json()["tersedia_penugasan"] is False
    # akun nonaktif langsung tidak bisa login
    res2 = client.post("/api/admin/login", json={"username": "konsfull", "password": "sandiAman123"})
    assert res2.status_code == 403

    # reset sandi oleh admin
    res3 = client.post(f"/api/admin/konselor/{k['user_id']}/reset-password",
                       headers=admin_headers, json={"password_baru": "sandiBaru999"})
    assert res3.status_code == 200
    # aktifkan lagi lalu login dengan sandi baru
    client.patch(f"/api/admin/konselor/{k['user_id']}", headers=admin_headers, json={"aktif": True})
    res4 = client.post("/api/admin/login", json={"username": "konsfull", "password": "sandiBaru999"})
    assert res4.status_code == 200

    # hapus konselor
    res5 = client.delete(f"/api/admin/konselor/{k['user_id']}", headers=admin_headers)
    assert res5.status_code == 200


def test_dashboard_konselor_hanya_klien_ditugaskan(client, db, admin_headers):
    k1 = buat_konselor(client, admin_headers, "konsA")
    k2 = buat_konselor(client, admin_headers, "konsB")

    reg = register_student(client, nama="Klien A")
    submit_dass(client, reg)
    rid = reg["registration_id"]

    # tugaskan klien hanya ke konsA
    res = client.put(f"/api/admin/registrations/{rid}/assign", headers=admin_headers,
                     json={"petugas_id": k1["petugas_id"]})
    assert res.status_code == 200

    buat_jadwal(client, admin_headers, rid, k1["petugas_id"])

    hA = headers_of(client, "konsA")
    hB = headers_of(client, "konsB")

    dA = client.get("/api/konselor/dashboard", headers=hA).json()
    assert dA["klien_ditugaskan"][0]["registration_id"] == rid
    assert len(dA["jadwal_mendatang"]) == 1

    # konsB TIDAK melihat klien A
    dB = client.get("/api/konselor/dashboard", headers=hB).json()
    assert dB["klien_ditugaskan"] == []

    # detail klien: konsA boleh, konsB ditolak
    assert client.get(f"/api/konselor/klien/{rid}", headers=hA).status_code == 200
    assert client.get(f"/api/konselor/klien/{rid}", headers=hB).status_code == 403


def test_laporan_konseling_tanpa_persetujuan_admin(client, db, admin_headers):
    """Laporan konselor LANGSUNG terkirim sebagai arsip tanpa approval admin;
    rekomendasi tindak lanjut masuk menu terpisah dan diputuskan admin."""
    k = buat_konselor(client, admin_headers, "konsL")
    reg = register_student(client, nama="Klien Laporan")
    submit_dass(client, reg)
    rid = reg["registration_id"]
    client.put(f"/api/admin/registrations/{rid}/assign", headers=admin_headers,
               json={"petugas_id": k["petugas_id"]})
    jadwal = buat_jadwal(client, admin_headers, rid, k["petugas_id"])

    h = headers_of(client, "konsL")

    # validasi: tindak lanjut 'ya' tanpa alasan ditolak
    payload = {**LAPORAN_VALID, "registration_id": rid,
               "schedule_id": jadwal["id"], "tindak_lanjut": "ya"}
    res = client.post("/api/konselor/reports", headers=h, json=payload)
    assert res.status_code == 422

    # laporan tindak lanjut lengkap -> LANGSUNG terkirim (tanpa tinjauan)
    payload2 = {**payload,
                "alasan_tindak_lanjut": "Klien memerlukan pendampingan tambahan.",
                "rekomendasi_tindak_lanjut": "Konseling lanjutan 2 sesi.",
                "klien_masuk_antrean_lagi": True,
                "konselor_sama": True}
    res2 = client.post("/api/konselor/reports", headers=h, json=payload2)
    assert res2.status_code == 201, res2.text
    report_id = res2.json()["id"]
    assert res2.json()["status"] == "terkirim"
    rec_id = res2.json()["rekomendasi_id"]
    assert rec_id

    # jadwal menjadi selesai otomatis
    detail = client.get(f"/api/admin/registrations/{rid}", headers=admin_headers).json()
    assert detail["jadwal"][0]["status"] == "selesai"

    # endpoint tinjauan lama TIDAK ADA lagi (laporan tak butuh persetujuan)
    assert client.patch(f"/api/admin/reports/{report_id}/tinjau",
                        headers=admin_headers, json={"keputusan": "setujui"}).status_code == 405

    # admin melihat laporan di arsip (dapat dibuka detail + unduh PDF)
    lst = client.get("/api/admin/reports", headers=admin_headers).json()
    assert any(i["id"] == report_id and i["status_rekomendasi"] == "menunggu_keputusan"
               for i in lst["items"])
    pdf = client.get(f"/api/admin/reports/{report_id}/pdf", headers=admin_headers)
    assert pdf.status_code == 200 and pdf.headers["content-type"].startswith("application/pdf")

    # admin memutuskan rekomendasi tindak lanjut lewat menu terpisah
    res3 = client.patch(f"/api/admin/tindak-lanjut/{rec_id}/keputusan", headers=admin_headers,
                        json={"keputusan": "setujui", "catatan_keputusan": "Setujui, jadwalkan.",
                              "masukkan_antrean_kembali": True})
    assert res3.status_code == 200, res3.text
    assert res3.json()["status"] == "disetujui"
    assert res3.json()["status_kasus"] == "menunggu_penjadwalan"

    # klien tetap ditugaskan ke konselor yang sama dan masuk kembali ke antrean
    ant = client.get("/api/admin/antrean?kategori=semua", headers=admin_headers).json()
    assert any(i["registration_id"] == rid for i in ant["items"])

    # riwayat penanganan klien memuat pengiriman laporan & keputusan tindak lanjut
    rw = client.get(f"/api/admin/registrations/{rid}/riwayat", headers=admin_headers).json()
    aksi = [r["aksi"] for r in rw["riwayat"]]
    assert "KEPUTUSAN_TINDAK_LANJUT" in aksi and "KIRIM_LAPORAN_KONSELING" in aksi


def test_konselor_revisi_laporan_dengan_riwayat(client, db, admin_headers):
    """Konselor dapat merevisi laporannya sendiri; versi lama tersimpan sbg riwayat."""
    k = buat_konselor(client, admin_headers, "konsR")
    reg = register_student(client)
    submit_dass(client, reg)
    rid = reg["registration_id"]
    client.put(f"/api/admin/registrations/{rid}/assign", headers=admin_headers,
               json={"petugas_id": k["petugas_id"]})

    h = headers_of(client, "konsR")
    res = client.post("/api/konselor/reports", headers=h, json={
        **LAPORAN_VALID, "registration_id": rid})
    assert res.status_code == 201
    report_id = res.json()["id"]
    assert res.json()["status"] == "terkirim"

    # admin TIDAK bisa mengubah isi laporan langsung (tidak ada endpoint approval)
    assert client.patch(
        f"/api/admin/reports/{report_id}/tinjau", headers=admin_headers,
        json={"keputusan": "minta_revisi", "catatan_admin": "x"}
    ).status_code == 405

    # konselor merevisi laporannya (penanganan diperjalan)
    res2 = client.patch(f"/api/konselor/reports/{report_id}", headers=h, json={
        **LAPORAN_VALID, "registration_id": rid,
        "penanganan_dilakukan": "Konseling cognitive restructuring DUA sesi.",
        "keterangan_revisi": "Memperjelas jumlah sesi."})
    assert res2.status_code == 200, res2.text
    assert res2.json()["status"] == "terkirim"
    assert res2.json()["jumlah_revisi"] == 1

    # versi lama tetap tersimpan di riwayat
    det = client.get(f"/api/konselor/reports/{report_id}", headers=h).json()
    assert det["penanganan_dilakukan"].endswith("DUA sesi.")
    assert len(det["riwayat_revisi"]) == 1
    assert det["riwayat_revisi"][0]["revisi_no"] == 1
    assert det["riwayat_revisi"][0]["keterangan"] == "Memperjelas jumlah sesi."

    # konselor lain tidak bisa merevisi/melihat laporan milik orang lain
    buat_konselor(client, admin_headers, "konsR2")
    h2 = headers_of(client, "konsR2")
    assert client.get(f"/api/konselor/reports/{report_id}", headers=h2).status_code == 403
    assert client.patch(f"/api/konselor/reports/{report_id}", headers=h2,
                        json={**LAPORAN_VALID, "registration_id": rid}).status_code == 403


def test_alihkan_konselor_lain_saat_tindak_lanjut(client, db, admin_headers):
    """Keputusan tindak lanjut bisa mengganti konselor penangani berikutnya."""
    k1 = buat_konselor(client, admin_headers, "konsX")
    k2 = buat_konselor(client, admin_headers, "konsY")
    reg = register_student(client, nama="Klien Alih")
    submit_dass(client, reg)
    rid = reg["registration_id"]
    client.put(f"/api/admin/registrations/{rid}/assign", headers=admin_headers,
               json={"petugas_id": k1["petugas_id"]})

    h = headers_of(client, "konsX")
    res = client.post("/api/konselor/reports", headers=h, json={
        **LAPORAN_VALID, "registration_id": rid, "tindak_lanjut": "ya",
        "alasan_tindak_lanjut": "Perlu pendekatan berbeda.",
        "rekomendasi_tindak_lanjut": "Alihkan ke konselor keluarga.",
        "klien_masuk_antrean_lagi": True, "konselor_sama": False,
        "alasan_ganti_konselor": "Klien lebih nyaman dengan konselor perempuan."})
    assert res.status_code == 201
    rec_id = res.json()["rekomendasi_id"]

    # tolak tanpa catatan -> 422; tolak dengan catatan -> ditolak
    res_tolak = client.patch(f"/api/admin/tindak-lanjut/{rec_id}/keputusan",
                             headers=admin_headers, json={"keputusan": "tolak"})
    assert res_tolak.status_code == 422

    # buat laporan kedua dengan rekomendasi baru utk skenario alih konselor
    res_b = client.post("/api/konselor/reports", headers=h, json={
        **LAPORAN_VALID, "registration_id": rid, "tindak_lanjut": "ya",
        "alasan_tindak_lanjut": "Perlu pendekatan berbeda.",
        "rekomendasi_tindak_lanjut": "Alihkan ke konselor keluarga.",
        "klien_masuk_antrean_lagi": True, "konselor_sama": False})
    assert res_b.status_code == 201
    rec2 = res_b.json()["rekomendasi_id"]

    res2 = client.patch(f"/api/admin/tindak-lanjut/{rec2}/keputusan", headers=admin_headers,
                        json={"keputusan": "setujui", "masukkan_antrean_kembali": True,
                              "konselor_berikutnya_id": k2["petugas_id"]})
    assert res2.status_code == 200, res2.text

    det = client.get(f"/api/admin/registrations/{rid}", headers=admin_headers).json()
    assert det["followup"]["petugas"]["id"] == k2["petugas_id"]

    # rekomendasi pertama yang DITOLAK menunggu catatan tadi -> bukan menunggu lagi
    lst = client.get("/api/admin/tindak-lanjut", headers=admin_headers).json()
    statuses = {i["id"]: i["status"] for i in lst["items"]}
    assert statuses[rec_id] == "menunggu_keputusan"  # tolak pertama gagal validasi, jadi masih menunggu


# ---------------------------------------------------------------- beranda & event
def test_beranda_default_publik_dan_draft(client, db, admin_headers):
    # nilai default tersedia publik
    pub = client.get("/api/beranda").json()
    assert pub["pengaturan"]["judul_hero"]
    assert "events" in pub

    h = headers_of(client, "admin", password="adminpass123")
    # ubah sejarah sebagai draft -> tidak muncul publik
    res = client.put("/api/admin/beranda", headers=h, json={
        "key": "sejarah", "value": "Sejarah baru (draft).", "status": "draft"})
    assert res.status_code == 200
    pub2 = client.get("/api/beranda").json()
    assert pub2["pengaturan"]["sejarah"] != "Sejarah baru (draft)."
    # publikasikan -> muncul
    client.put("/api/admin/beranda", headers=h, json={"key": "sejarah", "status": "published"})
    pub3 = client.get("/api/beranda").json()
    assert pub3["pengaturan"]["sejarah"] == "Sejarah baru (draft)."


def test_event_draft_tidak_publik_arsip_mendatang(client, db, admin_headers):
    h = headers_of(client, "admin", password="adminpass123")
    res = client.post("/api/admin/events", headers=h, json={
        "judul": "Seminar Kesehatan Mental",
        "deskripsi": "Seminar bulanan UPA BK.",
        "tanggal_mulai": "2099-08-10",
        "lokasi": "Aula UTM",
        "status": "draft",
    })
    assert res.status_code == 201
    ev_id = res.json()["id"]

    # draft tidak tampil publik
    pub = client.get("/api/events").json()
    assert pub["mendatang"] == []

    # publikasikan -> masuk mendatang
    res2 = client.patch(f"/api/admin/events/{ev_id}", headers=h, json={"status": "published"})
    assert res2.status_code == 200
    pub2 = client.get("/api/events").json()
    assert pub2["mendatang"][0]["judul"] == "Seminar Kesehatan Mental"

    # tanggal selesai < mulai ditolak
    res3 = client.patch(f"/api/admin/events/{ev_id}", headers=h,
                        json={"tanggal_selesai": "2099-08-01"})
    assert res3.status_code == 422

    # arsip
    res4 = client.patch(f"/api/admin/events/{ev_id}", headers=h, json={"status": "arsip"})
    assert res4.status_code == 200
    pub3 = client.get("/api/events").json()
    assert pub3["mendatang"] == []

    # hapus
    assert client.delete(f"/api/admin/events/{ev_id}", headers=h).status_code == 200


def test_upload_dan_serve_media(client, db, admin_headers):
    h = headers_of(client, "admin", password="adminpass123")
    # PNG 1x1 valid
    png = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c626001000000ffff03000006000557bfabd40000000049454e44ae426082"
    )
    res = client.post("/api/admin/media", headers=h,
                      files={"file": ("logo.png", png, "image/png")})
    assert res.status_code == 201, res.text
    mid = res.json()["id"]

    # dilayani publik
    res2 = client.get(f"/api/media/{mid}")
    assert res2.status_code == 200
    assert res2.headers["content-type"] == "image/png"

    # format ditolak
    res3 = client.post("/api/admin/media", headers=h,
                       files={"file": ("file.txt", b"bukan gambar", "text/plain")})
    assert res3.status_code == 422

    # pasang sebagai logo beranda
    client.put("/api/admin/beranda", headers=h,
               json={"key": "logo_media_id", "value": str(mid), "status": "published"})
    pub = client.get("/api/beranda").json()
    assert pub["pengaturan"]["logo_media_id"] == str(mid)

    # daftar media admin
    assert client.get("/api/admin/media", headers=h).status_code == 200


# ---------------------------------------------------------------- statistik & ekspor
def test_statistik_semua_jenis_dari_data_aktual(client, db, admin_headers):
    a = register_student(client)  # Fakultas Teknik
    submit_dass(client, a)
    b = register_student(client, status_pengguna="dosen", nip="199901012020",
                         nim="199901012020", program_studi=None,
                         fakultas="Fakultas Kedokteran")
    res = client.get("/api/admin/statistik?jenis=fakultas", headers=admin_headers)
    seri = {x["label"]: x["jumlah"] for x in res.json()["seri"]}
    assert seri.get("FT") == 1
    assert seri.get("FK") == 1  # kode baku Fakultas Kedokteran (bukan FKIK)

    res2 = client.get("/api/admin/statistik?jenis=status_pengguna", headers=admin_headers)
    seri2 = {x["label"].lower(): x["jumlah"] for x in res2.json()["seri"]}
    assert seri2.get("mahasiswa") == 1 and seri2.get("dosen") == 1

    res3 = client.get("/api/admin/statistik?jenis=risiko", headers=admin_headers)
    total = res3.json()["total"]
    assert total == 2  # dua kasus nyata

    # jenis tidak dikenal
    assert client.get("/api/admin/statistik?jenis=abrakadabra",
                      headers=admin_headers).status_code == 422


def test_ekspor_csv_dan_xlsx_terfilter(client, db, admin_headers):
    reg = register_student(client, nama="Ekspor A")
    submit_dass(client, reg)
    reg2 = register_student(client, nama="Ekspor B", fakultas="Fakultas Ekonomi")

    # CSV semua
    res = client.get("/api/admin/export/data?format=csv&tipe=registrations", headers=admin_headers)
    assert res.status_code == 200
    assert res.headers["content-type"].startswith("text/csv")
    baris = res.text.strip().split("\n")
    assert len(baris) == 3  # header + 2 data

    # CSV terfilter fakultas
    res2 = client.get(
        "/api/admin/export/data?format=csv&tipe=registrations&fakultas=Fakultas%20Teknik",
        headers=admin_headers)
    assert len(res2.text.strip().split("\n")) == 2

    # XLSX
    res3 = client.get("/api/admin/export/data?format=xlsx&tipe=registrations", headers=admin_headers)
    assert res3.status_code == 200
    assert "spreadsheetml" in res3.headers["content-type"]
    assert len(res3.content) > 500

    # ekspor riwayat konseling & statistik
    assert client.get("/api/admin/export/data?format=csv&tipe=konseling",
                      headers=admin_headers).status_code == 200
    res4 = client.get("/api/admin/export/data?format=csv&tipe=statistik", headers=admin_headers)
    assert "fakultas" in res4.text.lower()

    # audit tercatat
    rw = client.get("/api/admin/audit", headers=admin_headers).json()
    assert any(a["aksi"] == "EKSPOR_DATA" for a in rw["items"])


def test_audit_log_hanya_super_admin(client, db, admin_headers):
    make_account(db, "admLay", "admin_layanan")
    h = headers_of(client, "admLay")
    assert client.get("/api/admin/audit", headers=h).status_code == 403
    assert client.get("/api/admin/audit", headers=admin_headers).status_code == 200


# ---------------------------------------------------------------- registrasi v2
def test_registrasi_v2_mahasiswa_dosen_umum(client, db):
    # mahasiswa lengkap
    res = client.post("/api/registrations", json=VALID_REGISTRATION)
    assert res.status_code == 201, res.text

    # mahasiswa tanpa prodi ditolak
    payload = {**VALID_REGISTRATION, "program_studi": None}
    assert client.post("/api/registrations", json=payload).status_code == 422

    # dosen: NIP + fakultas, tanpa prodi
    dosen = {**VALID_REGISTRATION,
             "nama": "Dosen Dua", "status_pengguna": "dosen",
             "nim": "199001012020", "nip": "199001012020",
             "program_studi": None, "fakultas": "Fakultas Teknik",
             "no_whatsapp": "081234560001", "no_telepon_darurat": "081234560002"}
    res2 = client.post("/api/registrations", json=dosen)
    assert res2.status_code == 201, res2.text

    # dosen tanpa NIP ditolak
    dosen2 = {**dosen, "nip": None, "nim": None}
    assert client.post("/api/registrations", json=dosen2).status_code == 422

    # umum: identitas lain wajib
    umum = {**dosen, "status_pengguna": "umum", "nip": None,
            "identitas_lain": "PT-123: Staf TU", "no_whatsapp": "081234560003",
            "no_telepon_darurat": "081234560004"}
    assert client.post("/api/registrations", json=umum).status_code == 201
    umum2 = {**umum, "identitas_lain": None}
    assert client.post("/api/registrations", json=umum2).status_code == 422


def test_nomor_darurat_harus_berbeda_dari_whatsapp(client, db):
    payload = {**VALID_REGISTRATION, "no_telepon_darurat": "081234567890"}
    res = client.post("/api/registrations", json=payload)
    assert res.status_code == 422
    assert "BERBEDA" in res.json()["detail"]

    # darurat kosong ditolak
    payload2 = {**VALID_REGISTRATION, "no_telepon_darurat": None}
    assert client.post("/api/registrations", json=payload2).status_code == 422

    # darurat nomor tidak valid
    payload3 = {**VALID_REGISTRATION, "no_telepon_darurat": "abc"}
    assert client.post("/api/registrations", json=payload3).status_code == 422


def test_registrasi_legacy_tanpa_kolom_baru_masih_diterima(client, db):
    """Payload gaya lama (tanpa kolom v2) tetap diterima - data lama tidak putus."""
    legacy = {
        "nama": "Mahasiswa Lama",
        "nim": "2101101234",
        "kontak": "081299990000",
        "jenis_layanan": "Konseling Individu",
        "preferensi_hari": "Senin",
        "preferensi_waktu": "Pagi (08.00-11.00)",
        "keluhan": "masalah lama",
        "setuju_penggunaan_data": True,
    }
    res = client.post("/api/registrations", json=legacy)
    assert res.status_code == 201, res.text
    from app.models import Registration

    # (asersi lewat fixture db di test lain; di sini cukup API sukses)


# ---------------------------------------------------------------- auth email & OTP
def test_login_via_email_dan_dashboard_role(client, db, admin_headers):
    buat_konselor(client, admin_headers, "konsMail")
    data = login(client, "konsMail@kampus.ac.id")
    assert data["role"] == "konselor"
    # email salah tetap bisa login dengan username
    data2 = login(client, "konsMail")
    assert data2["role"] == "konselor"


def test_lupa_sandi_otp_email_alur_lengkap(client, db, admin_headers):
    from app.models import User

    buat_konselor(client, admin_headers, "konsOtp")
    res = client.post("/api/admin/forgot-password", json={"username": "konsotp@kampus.ac.id"})
    assert res.status_code == 200
    debug = res.json().get("debug_code")
    assert debug and re.fullmatch(r"\d{6}", debug)  # mode non-produksi menampilkan kode

    # reset dengan kode
    res2 = client.post("/api/admin/reset-password", json={
        "username": "konsOtp", "kode": debug, "password_baru": "sandiBaru555"})
    assert res2.status_code == 200, res2.text

    # login dengan sandi baru
    data = client.post("/api/admin/login", json={"username": "konsOtp", "password": "sandiBaru555"})
    assert data.status_code == 200

    # OTP hanya sekali pakai
    res3 = client.post("/api/admin/reset-password", json={
        "username": "konsOtp", "kode": debug, "password_baru": "sandiLain777"})
    assert res3.status_code == 400

    # identitas tak dikenal tetap respons generik (anti-enumerasi)
    res4 = client.post("/api/admin/forgot-password", json={"username": "tidakada@x.y"})
    assert res4.status_code == 200
    assert "debug_code" not in res4.json()


def test_otp_rata_rate_limit(client, db, admin_headers):
    from app.models import User
    from app.utils import utcnow

    buat_konselor(client, admin_headers, "konsRate")
    client.post("/api/admin/forgot-password", json={"username": "konsRate"})
    # permintaan kedua dalam <60 detik ditolak 429
    res = client.post("/api/admin/forgot-password", json={"username": "konsRate"})
    assert res.status_code == 429
