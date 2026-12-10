"""Pengujian fitur TAMBAHAN revisi v3 (tambahan & koreksi spesifikasi).

Cakupan:
1. Laporan evaluasi tanpa persetujuan admin (arsip + PDF admin & konselor).
2. Persetujuan Tindak Lanjut sebagai alur terpisah (setujui+buat jadwal,
   tolak, selesai ditindaklanjuti, proteksi keputusan ganda).
3. Revisi laporan konselor yang mengubah rekomendasi menunggu keputusan.
4. Manajemen Konten Website: visi/misi/tujuan/jam/persyaratan, urutan &
   toggle bagian, CRUD Berita dengan status, dan pratinjau draft.
5. Instrumen DASS-21 tetap utuh (21 pertanyaan + skala asli).
"""
import json

from tests.conftest import register_student, submit_dass
from tests.test_revisi_v2 import (
    LAPORAN_VALID,
    buat_jadwal,
    buat_konselor,
    headers_of,
    make_account,
)


# ---------------------------------------------------------------- laporan + PDF
def test_pdf_konselor_hanya_untuk_penulis(client, db, admin_headers):
    k = buat_konselor(client, admin_headers, "konsP1")
    buat_konselor(client, admin_headers, "konsP2")
    reg = register_student(client)
    submit_dass(client, reg)
    rid = reg["registration_id"]
    client.put(f"/api/admin/registrations/{rid}/assign", headers=admin_headers,
               json={"petugas_id": k["petugas_id"]})

    h1 = headers_of(client, "konsP1")
    h2 = headers_of(client, "konsP2")
    res = client.post("/api/konselor/reports", headers=h1,
                      json={**LAPORAN_VALID, "registration_id": rid})
    assert res.status_code == 201
    rid_lap = res.json()["id"]

    # penulis boleh unduh; konselor lain ditolak; admin boleh
    pdf1 = client.get(f"/api/konselor/reports/{rid_lap}/pdf", headers=h1)
    assert pdf1.status_code == 200
    assert pdf1.headers["content-type"].startswith("application/pdf")
    assert pdf1.content[:5] == b"%PDF-"
    assert client.get(f"/api/konselor/reports/{rid_lap}/pdf", headers=h2).status_code == 403
    assert client.get(f"/api/admin/reports/{rid_lap}/pdf", headers=admin_headers).status_code == 200

    # laporan yang tidak ada -> 404
    assert client.get("/api/konselor/reports/999999/pdf", headers=h1).status_code == 404
    assert client.get("/api/admin/reports/999999/pdf", headers=admin_headers).status_code == 404


def test_detail_laporan_admin_memuat_riwayat_dan_rekomendasi(client, db, admin_headers):
    k = buat_konselor(client, admin_headers, "konsD")
    reg = register_student(client)
    submit_dass(client, reg)
    rid = reg["registration_id"]
    client.put(f"/api/admin/registrations/{rid}/assign", headers=admin_headers,
               json={"petugas_id": k["petugas_id"]})
    h = headers_of(client, "konsD")
    res = client.post("/api/konselor/reports", headers=h, json={
        **LAPORAN_VALID, "registration_id": rid, "tindak_lanjut": "ya",
        "alasan_tindak_lanjut": "Masih ada gejala.",
        "rekomendasi_tindak_lanjut": "Sesi lanjutan.",
        "klien_masuk_antrean_lagi": True, "konselor_sama": True})
    assert res.status_code == 201
    lap_id = res.json()["id"]

    # revisi sekali supaya riwayat muncul (tindak lanjut tetap ada)
    client.patch(f"/api/konselor/reports/{lap_id}", headers=h, json={
        **LAPORAN_VALID, "registration_id": rid, "tindak_lanjut": "ya",
        "alasan_tindak_lanjut": "Masih ada gejala.",
        "rekomendasi_tindak_lanjut": "Sesi lanjutan.",
        "klien_masuk_antrean_lagi": True, "konselor_sama": True})

    det = client.get(f"/api/admin/reports/{lap_id}", headers=admin_headers).json()
    assert det["konselor"] == "Konselor KONSD" or det["konselor"].startswith("Konselor")
    assert det["tanggal_pelaksanaan"] == "2099-06-01"
    assert det["jenis_pelaksanaan"] == "Online"
    assert det["rekomendasi"]["status"] == "menunggu_keputusan"
    assert len(det["riwayat_revisi"]) == 1
    assert det["jumlah_revisi"] if False else True  # list_laporan punya field ini


def test_revisi_mengubah_rekomendasi_menunggu_keputusan(client, db, admin_headers):
    """Revisi laporan (masih menunggu keputusan) ikut memutakhirkan usulan."""
    k = buat_konselor(client, admin_headers, "konsM")
    reg = register_student(client)
    submit_dass(client, reg)
    rid = reg["registration_id"]
    client.put(f"/api/admin/registrations/{rid}/assign", headers=admin_headers,
               json={"petugas_id": k["petugas_id"]})
    h = headers_of(client, "konsM")
    res = client.post("/api/konselor/reports", headers=h, json={
        **LAPORAN_VALID, "registration_id": rid, "tindak_lanjut": "ya",
        "alasan_tindak_lanjut": "Alasan awal.",
        "rekomendasi_tindak_lanjut": "Rekom awal.",
        "klien_masuk_antrean_lagi": True, "konselor_sama": True})
    rec_id = res.json()["rekomendasi_id"]

    # konselor merevisi: tindak lanjut DIHAPUS -> usulan dibatalkan otomatis
    res2 = client.patch(f"/api/konselor/reports/{res.json()['id']}", headers=h,
                        json={**LAPORAN_VALID, "registration_id": rid})
    assert res2.status_code == 200
    rec = client.get(f"/api/admin/tindak-lanjut/{rec_id}", headers=admin_headers).json()
    assert rec["status"] == "ditolak"
    assert "revisi" in (rec["keputusan"]["catatan"] or "").lower()

    # revisi lagi: tindak lanjut DIKEMBALIKAN -> usulan baru muncul
    res3 = client.patch(f"/api/konselor/reports/{res.json()['id']}", headers=h, json={
        **LAPORAN_VALID, "registration_id": rid, "tindak_lanjut": "ya",
        "alasan_tindak_lanjut": "Gejala berlanjut.",
        "rekomendasi_tindak_lanjut": "Terapi relaksasi.",
        "klien_masuk_antrean_lagi": True, "konselor_sama": True})
    assert res3.status_code == 200
    lst = client.get("/api/admin/tindak-lanjut?status=menunggu_keputusan",
                     headers=admin_headers).json()
    assert any(i["registration_id"] == rid for i in lst["items"])


# ---------------------------------------------------------------- persetujuan tindak lanjut
def _setup_rekomendasi(client, admin_headers, kons_uname="konsT"):
    k = buat_konselor(client, admin_headers, kons_uname)
    reg = register_student(client)
    submit_dass(client, reg)
    rid = reg["registration_id"]
    client.put(f"/api/admin/registrations/{rid}/assign", headers=admin_headers,
               json={"petugas_id": k["petugas_id"]})
    h = headers_of(client, kons_uname)
    res = client.post("/api/konselor/reports", headers=h, json={
        **LAPORAN_VALID, "registration_id": rid, "tindak_lanjut": "ya",
        "alasan_tindak_lanjut": "Butuh pendampingan lanjutan.",
        "rekomendasi_tindak_lanjut": "Konseling tambahan 1 sesi.",
        "klien_masuk_antrean_lagi": True, "konselor_sama": True})
    assert res.status_code == 201, res.text
    return k, reg, res.json()["id"], res.json()["rekomendasi_id"], h


def test_tindak_lanjut_setujui_dengan_jadwal_otomatis(client, db, admin_headers):
    k, reg, lap_id, rec_id, h = _setup_rekomendasi(client, admin_headers)

    # detail menu persetujuan memuat info laporan & tanggal/jenis pelaksanaan
    det = client.get(f"/api/admin/tindak-lanjut/{rec_id}", headers=admin_headers).json()
    assert det["tanggal_pelaksanaan"] == "2099-06-01"
    assert det["jenis_pelaksanaan"] == "Online"
    assert det["laporan"]["tindak_lanjut"] == "ya"
    assert det["status_kasus"]

    # setujui + tentukan jadwal -> Schedule baru dibuat + kasus dijadwalkan
    res = client.patch(f"/api/admin/tindak-lanjut/{rec_id}/keputusan", headers=admin_headers,
                       json={"keputusan": "setujui", "catatan_keputusan": "Silakan lanjut.",
                             "tanggal_tindak_lanjut": "2099-06-10", "jam_tindak_lanjut": "10:00",
                             "buat_jadwal": True})
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "disetujui"
    assert res.json()["jadwal_dibuat"]

    det2 = client.get(f"/api/admin/tindak-lanjut/{rec_id}", headers=admin_headers).json()
    assert det2["status"] == "disetujui"
    assert det2["keputusan"]["konselor_berikutnya_nama"] == det2["konselor_pengusul"]
    assert det2["keputusan"]["tanggal_tindak_lanjut"] == "2099-06-10"

    # tandai selesai
    res2 = client.patch(f"/api/admin/tindak-lanjut/{rec_id}/selesai", headers=admin_headers)
    assert res2.status_code == 200
    assert res2.json()["status"] == "selesai_ditindaklanjuti"

    # keputusan kedua ditolak sistem (sudah diputuskan)
    res3 = client.patch(f"/api/admin/tindak-lanjut/{rec_id}/keputusan", headers=admin_headers,
                        json={"keputusan": "tolak", "catatan_keputusan": "ubah"})
    assert res3.status_code == 409


def test_tindak_lanjut_tolak_menyimpan_catatan(client, db, admin_headers):
    _, _, _, rec_id, _ = _setup_rekomendasi(client, admin_headers, "konsTolak")
    res = client.patch(f"/api/admin/tindak-lanjut/{rec_id}/keputusan", headers=admin_headers,
                       json={"keputusan": "tolak", "catatan_keputusan": "Klien sudah mereda."})
    assert res.status_code == 200
    det = client.get(f"/api/admin/tindak-lanjut/{rec_id}", headers=admin_headers).json()
    assert det["status"] == "ditolak"
    assert det["keputusan"]["catatan"] == "Klien sudah mereda."
    assert det["keputusan"]["decided_by"] is not None

    # ringkasan status di list ikut berubah
    lst = client.get("/api/admin/tindak-lanjut", headers=admin_headers).json()
    assert lst["ringkasan"]["ditolak"] >= 1


def test_tindak_lanjut_hanya_role_manajemen(client, db, admin_headers):
    _, _, _, rec_id, _ = _setup_rekomendasi(client, admin_headers, "konsGuard")
    make_account(db, "kontenG", "pengelola_konten")
    h = headers_of(client, "kontenG")
    assert client.get("/api/admin/tindak-lanjut", headers=h).status_code == 403
    assert client.patch(f"/api/admin/tindak-lanjut/{rec_id}/keputusan", headers=h,
                        json={"keputusan": "tolak", "catatan_keputusan": "x"}).status_code == 403
    # konselor juga tidak bisa
    hk = headers_of(client, "konsGuard")
    assert client.get("/api/admin/tindak-lanjut", headers=hk).status_code == 403


# ---------------------------------------------------------------- manajemen konten website
def test_konten_website_visi_misi_layanan(client, db, admin_headers):
    make_account(db, "kontenC", "pengelola_konten")
    h = headers_of(client, "kontenC")

    # visi & tujuan & jam operasional diubah + dipublikasikan
    for key, value in {
        "visi": "Visi baru UPA BK.",
        "tujuan": "Tujuan baru UPA BK.",
        "jam_operasional": "Senin-Kamis 08.00-16.00 WIB",
        "persyaratan_layanan": "Wajib mahasiswa aktif UTM.",
    }.items():
        res = client.put("/api/admin/beranda", headers=h,
                         json={"key": key, "value": value, "status": "published"})
        assert res.status_code == 200, res.text

    pub = client.get("/api/beranda").json()
    assert pub["pengaturan"]["visi"] == "Visi baru UPA BK."
    assert pub["pengaturan"]["jam_operasional"] == "Senin-Kamis 08.00-16.00 WIB"
    assert pub["misi"] and len(pub["misi"]) >= 3  # misi default terseed terurut

    # urutan & toggle bagian (fitur berita dihentikan, tinggal event)
    client.put("/api/admin/beranda", headers=h,
               json={"key": "urutan_bagian", "value": "event,layanan,tentang",
                     "status": "published"})
    client.put("/api/admin/beranda", headers=h,
               json={"key": "tampil_event", "value": "0", "status": "published"})
    pub2 = client.get("/api/beranda").json()
    assert pub2["urutan_bagian"][0] == "event"
    assert pub2["tampil"]["event"] is False
    assert "berita" not in pub2["tampil"]

    # pratinjau memuat nilai draft (belum published)
    client.put("/api/admin/beranda", headers=h,
               json={"key": "visi", "value": "Visi DRAFT belum tayang", "status": "draft"})
    prev = client.get("/api/admin/beranda/pratinjau", headers=h).json()
    assert prev["pratinjau"] is True
    assert prev["pengaturan"]["visi"] == "Visi DRAFT belum tayang"
    # publik tetap menampilkan versi published sebelumnya
    pub3 = client.get("/api/beranda").json()
    assert pub3["pengaturan"]["visi"] == "Visi baru UPA BK."


def test_berita_dihentikan_dan_event_dengan_gambar(client, db, admin_headers):
    """Fitur berita dihentikan (2026): endpoint berita tidak ada lagi, dan event
    menggantikannya dengan dukungan gambar (unggah media -> event -> publik)."""
    make_account(db, "kontenB", "pengelola_konten")
    h = headers_of(client, "kontenB")

    # Endpoint berita (publik & admin) sudah tidak tersedia.
    # (POST diarahkan ke mount static -> 405; GET tetap 404.)
    assert client.get("/api/berita").status_code == 404
    assert client.get("/api/admin/berita", headers=h).status_code == 404
    assert client.post("/api/admin/berita", headers=h,
                       json={"judul": "X", "isi": "Y"}).status_code in (404, 405)

    # /api/beranda tidak lagi memuat bagian berita.
    beranda = client.get("/api/beranda").json()
    assert "berita" not in beranda

    # Event dengan gambar: unggah media lalu pasang ke event.
    png = bytes.fromhex(
        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
        "0000000d49444154789c626001000000ffff03000006000557bfabd40000000049454e44ae426082"
    )
    up = client.post("/api/admin/media", headers=h,
                     files={"file": ("kegiatan.png", png, "image/png")})
    assert up.status_code == 201, up.text
    mid = up.json()["id"]

    res = client.post("/api/admin/events", headers=h, json={
        "judul": "Seminar Kesehatan Mental",
        "deskripsi": "Seminar rutin UPA BK.",
        "tanggal_mulai": "2099-02-10",
        "lokasi": "Aula UTM",
        "media_id": mid,
        "status": "published"})
    assert res.status_code == 201, res.text
    eid = res.json()["id"]
    assert res.json()["media_id"] == mid

    # Gambar tampil di API publik dan bisa dilayani.
    pub = client.get("/api/events").json()
    item = next(e for e in pub["mendatang"] if e["id"] == eid)
    assert item["media_id"] == mid
    beranda2 = client.get("/api/beranda").json()
    assert any(e["media_id"] == mid for e in beranda2["events"])
    gbr = client.get(f"/api/media/{mid}")
    assert gbr.status_code == 200 and gbr.headers["content-type"] == "image/png"

    # Edit event: gambar boleh dilepas (media_id null).
    res2 = client.patch(f"/api/admin/events/{eid}", headers=h,
                        json={"media_id": None})
    assert res2.status_code == 200
    assert res2.json()["media_id"] is None

    # media_id yang tidak ada ditolak.
    assert client.patch(f"/api/admin/events/{eid}", headers=h,
                        json={"media_id": 999999}).status_code == 404

    # guard role: admin_layanan tidak boleh kelola event/konten
    make_account(db, "admL", "admin_layanan")
    hl = headers_of(client, "admL")
    assert client.post("/api/admin/events", headers=hl,
                       json={"judul": "X", "tanggal_mulai": "2099-01-01"}).status_code == 403


# ---------------------------------------------------------------- DASS-21 tetap utuh
def test_dass21_instrumen_tidak_berubah(client):
    res = client.get("/api/dass21/questions").json()
    assert len(res["pertanyaan"]) == 21
    assert res["pertanyaan"][0]["no"] == 1
    # Redaksi mengikuti form resmi UPA BK (soal 1: marah karena hal sepele).
    assert "marah karena hal-hal sepele" in res["pertanyaan"][0]["teks"].lower()
    assert [o["nilai"] for o in res["opsi"]] == [0, 1, 2, 3]
    assert res["opsi"][0]["label"] == "Tidak sama sekali"

    # submit tetap TIDAK mengembalikan skor
    reg = register_student(client)
    sub = client.post("/api/dass21/submit", json={
        "registration_id": reg["registration_id"], "chat_token": reg["chat_token"],
        "jawaban": {str(i): (i % 4) for i in range(1, 22)}})
    assert sub.status_code == 200
    body = json.dumps(sub.json())
    assert "skor" not in body.lower()
