"""Uji revisi v6 (masukan pengguna 2026-12):

1. Redaksi skrining = form resmi UPA BK (soal 18 mudah dipahami).
2. Fakultas baku 8 (FK, bukan FKIK; tanpa FIP) + normalisasi statistik.
3. Chatbot mock tidak lagi berulang (provider tunggal + variasi balasan).
4. Anti jadwal ganda saat penjadwalan ulang (ganti_jadwal_id / sesi_tambahan).
5. Susun tingkat kepengurusan otomatis dari jabatan.
"""
from datetime import timedelta

from app.models import Schedule
from app.services.dass21_questions import QUESTIONS
from app.services.llm.mock_provider import MockLLMProvider
from app.services.options import FAKULTAS, FAKULTAS_NAMA, normalisasi_fakultas
from app.services.scheduling import wib_today
from tests.test_schedule import future_date, make_petugas, schedule_body


# ---------------------------------------------------------------- 1. skrining
def test_skrining_redaksi_form_resmi_upa_bk(client):
    res = client.get("/api/dass21/questions").json()
    soal = {q["no"]: q for q in res["pertanyaan"]}
    assert len(soal) == 21
    assert [no for no in soal] == list(range(1, 22))
    # Soal 18 versi form resmi + penjelas sederhana (keluhan pengguna).
    assert "mudah tersinggung" in soal[18]["teks"].lower()
    # Soal 1 & 14 sesuai form tercetak.
    assert "marah karena hal-hal sepele" in soal[1]["teks"].lower()
    assert "sulit bersabar" in soal[14]["teks"].lower()
    # Komposisi subskala internal tetap 7 depresi + 7 kecemasan + 7 stres
    # (subskala tidak diekspos ke mahasiswa; dicek langsung di layanan).
    subs = {no: sub for no, sub, _teks in QUESTIONS}
    assert set(subs.values()) == {"depresi", "kecemasan", "stres"}
    for subskala in ("depresi", "kecemasan", "stres"):
        assert sum(1 for v in subs.values() if v == subskala) == 7


# ---------------------------------------------------------------- 2. fakultas
def test_fakultas_baku_delapan_fk_tanpa_fip():
    kode = [k for k, _n in FAKULTAS_NAMA]
    assert len(kode) == 8
    assert "FK" in kode and "FIP" not in kode and "FKIK" not in kode
    assert normalisasi_fakultas("Fakultas Kedokteran") == "FK"
    assert normalisasi_fakultas("FKIK") == "FK"  # data lama tetap masuk FK
    assert normalisasi_fakultas("Fakultas Kedokteran dan Ilmu Kesehatan") == "FK"
    assert normalisasi_fakultas("FISIP") == "FISIB"
    assert "FIP" not in FAKULTAS


def test_opsi_pendaftaran_tanpa_fip(client):
    res = client.get("/api/registrations/options").json()
    kode = {f["kode"] for f in res["fakultas"]}
    assert kode == set(FAKULTAS)
    assert "FIP" not in kode and "FKIK" not in kode and "FK" in kode


# ---------------------------------------------------------------- 3. chatbot
def test_chatbot_mock_tidak_mengulang_balasan_sama():
    provider = MockLLMProvider()  # dipakai lintas permintaan (singleton di app)
    balasan = []
    for _ in range(4):
        balasan.append(provider.generate_reply("", [{"sender": "mahasiswa", "text": "aku bingung rasanya"}]))
    assert len(set(balasan)) == len(balasan), "balasan default tidak boleh identik berulang"


def test_chatbot_mock_mengenali_tema_cerita():
    provider = MockLLMProvider()
    keluarga = provider.generate_reply("", [{"sender": "mahasiswa", "text": "aku sering bertengkar dengan orang tua di rumah"}])
    akademik = provider.generate_reply("", [{"sender": "mahasiswa", "text": "beban skripsi dan deadline tugas menumpuk"}])
    assert "keluarga" in keluarga.lower()
    assert "akademik" in akademik.lower() or "kuliah" in akademik.lower() or "tugas" in akademik.lower()


# ---------------------------------------------------------------- 4. jadwal
def test_penjadwalan_ulang_tidak_meninggalkan_dua_sesi_aktif(client, db, admin_headers):
    reg = client.post("/api/registrations", json={
        **{
            "nama": "Klien Jadwal Ulang", "nim": "2110000001",
            "kontak": "081234560001", "status_pengguna": "mahasiswa",
            "fakultas": "Fakultas Teknik", "program_studi": "Informatika",
            "no_whatsapp": "081234560001", "no_telepon_darurat": "081234560002",
            "jenis_layanan": "Konseling Individu", "preferensi_hari": "Senin",
            "preferensi_waktu": "Pagi (08.00-11.00)", "setuju_penggunaan_data": True,
        },
    }).json()
    p = make_petugas(db, nama="Konselor Jadwal")

    jadwal_a = client.post("/api/admin/schedule", headers=admin_headers,
                           json=schedule_body(reg["registration_id"], p.id, jam="09:00")).json()
    assert jadwal_a["status"] == "terjadwal"

    # Membuat sesi baru tanpa mengganti -> ditolak dengan penjelasan jelas.
    r_dup = client.post("/api/admin/schedule", headers=admin_headers,
                        json=schedule_body(reg["registration_id"], p.id, jam="10:00"))
    assert r_dup.status_code == 409
    assert "Jadwalkan ulang" in r_dup.json()["detail"]

    # Sesi tambahan (lanjutan) hanya lewat izin eksplisit.
    r_extra = client.post("/api/admin/schedule", headers=admin_headers, json={
        **schedule_body(reg["registration_id"], p.id, jam="10:00"),
        "sesi_tambahan": True,
    })
    assert r_extra.status_code == 201
    extra_id = r_extra.json()["id"]

    # Penjadwalan ulang benar: sesi aktif lama otomatis dibatalkan berlabel diganti.
    r = client.post("/api/admin/schedule", headers=admin_headers, json={
        **schedule_body(reg["registration_id"], p.id, jam="11:00"),
        "ganti_jadwal_id": jadwal_a["id"],
    })
    assert r.status_code == 201
    sesi_c = r.json()["id"]
    lama = db.get(Schedule, jadwal_a["id"])
    assert lama.status == "dibatalkan"
    assert "diganti" in (lama.catatan or "").lower()

    # "Aktifkan kembali" sesi lama saat ada sesi aktif lain -> 409 tanpa penggantian.
    r_reactivate = client.patch(f"/api/admin/schedule/{jadwal_a['id']}", headers=admin_headers,
                                json={"status": "terjadwal"})
    assert r_reactivate.status_code == 409
    # Sesi tambahan diselesaikan statusnya (dibatalkan), lalu sesi lama diaktifkan
    # kembali dengan MENGGANTI sesi terbaru -> sesi terbaru otomatis dibatalkan.
    client.patch(f"/api/admin/schedule/{extra_id}", headers=admin_headers,
                 json={"status": "dibatalkan"})
    r_reactivate_ok = client.patch(
        f"/api/admin/schedule/{jadwal_a['id']}", headers=admin_headers,
        json={"status": "terjadwal", "ganti_jadwal_id": sesi_c})
    assert r_reactivate_ok.status_code == 200
    assert db.get(Schedule, sesi_c).status == "dibatalkan"


# ---------------------------------------------------------------- 5. struktur
def test_susun_level_otomatis_dari_jabatan(client, db, admin_headers):
    anggota = [
        ("Dra. Ratna", "Kepala UPA BK"),
        ("Andi", "Wakil Ketua"),
        ("Siti", "Sekretaris"),
        ("Budi", "Koordinator Bidang Konseling"),
        ("Rizky", "Anggota"),
    ]
    for nama, jabatan in anggota:
        client.post("/api/admin/struktur", headers=admin_headers,
                    json={"nama": nama, "jabatan": jabatan, "level": 1})
    res = client.post("/api/admin/struktur/auto-level", headers=admin_headers)
    assert res.status_code == 200
    level = {i["jabatan"]: i["level"] for i in res.json()["items"]}
    assert level["Kepala UPA BK"] == 1
    assert level["Wakil Ketua"] == 2
    assert level["Sekretaris"] == 2
    assert level["Koordinator Bidang Konseling"] == 3
    assert level["Anggota"] == 4


# ---------------------------------------------------------------- statistik
def test_statistik_fakultas_fk_bukan_fkik(client, db, admin_headers):
    client.post("/api/registrations", json={
        "nama": "Mhs Kedokteran", "nim": "2120000001", "kontak": "081234560003",
        "status_pengguna": "mahasiswa", "fakultas": "FKIK",
        "program_studi": "Kedokteran", "no_whatsapp": "081234560003",
        "no_telepon_darurat": "081234560004", "jenis_layanan": "Konseling Individu",
        "preferensi_hari": "Selasa", "preferensi_waktu": "Pagi (08.00-11.00)",
        "setuju_penggunaan_data": True,
    })
    res = client.get("/api/admin/statistik?jenis=fakultas", headers=admin_headers)
    seri = {x["label"]: x["jumlah"] for x in res.json()["seri"]}
    assert seri.get("FK") == 1 and "FKIK" not in seri
