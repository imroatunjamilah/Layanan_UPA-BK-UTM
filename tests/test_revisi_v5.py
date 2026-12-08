"""Pengujian revisi v5 (permintaan perbaikan menyeluruh).

Cakupan:
1. Pemulihan sesi (resume) tanpa mendaftar ulang - NIM/NIP + WhatsApp.
2. Opsi fakultas baku (FKIS/FISIB, bukan FISIP) + normalisasi statistik.
3. Rentang jam layanan 08.00-16.00 WIB pada penjadwalan & penjadwalan ulang.
4. Grafik beranda: data otomatis dari sistem + manual + impor massal.
5. Struktur kepengurusan bertingkat (level).
6. Integrasi WhatsApp: status + pesan uji.
7. Halaman publik: istilah instrumen dihapus, link konselor di footer dihapus.
"""
from .conftest import VALID_REGISTRATION, register_student
from .test_schedule import future_date, schedule_body


def _petugas_via_api(client, admin_headers, nama="Konselor Revisi"):
    res = client.get("/api/admin/petugas", headers=admin_headers)
    items = res.json()["items"]
    if items:
        return items[0]["id"]
    res2 = client.post("/api/admin/petugas", headers=admin_headers,
                       json={"nama": nama, "peran": "Konselor"})
    assert res2.status_code == 201, res2.text
    return res2.json()["id"]


def _buat_jadwal(client, admin_headers, jam):
    reg = register_student(client)
    pid = _petugas_via_api(client, admin_headers)
    return client.post("/api/admin/schedule", headers=admin_headers,
                       json=schedule_body(reg["registration_id"], pid,
                                          tanggal=future_date(3), jam=jam))


# ---------------------------------------------------------------- 1. resume sesi
def test_resume_sesi_dengan_nim_dan_whatsapp(client, db):
    reg = register_student(client)
    res = client.post("/api/registrations/resume", json={
        "identitas": VALID_REGISTRATION["nim"], "whatsapp": "081234567890"})
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["registration_id"] == reg["registration_id"]
    assert data["sudah_skrining"] is False
    assert data["langkah_selanjutnya"] == "/dass21.html"
    # token dari resume harus valid: chat/start menolak karena belum skrining (403),
    # bukan karena token salah (403 token = pesan berbeda).
    res2 = client.post("/api/chat/start", json={
        "registration_id": data["registration_id"],
        "chat_token": data["chat_token"]})
    assert res2.status_code == 403
    assert "skrining kesehatan mental" in res2.json()["detail"]


def test_resume_gagal_bila_whatsapp_tidak_cocok(client, db):
    register_student(client)
    res = client.post("/api/registrations/resume", json={
        "identitas": VALID_REGISTRATION["nim"], "whatsapp": "089876543210"})
    assert res.status_code == 404
    assert "tidak ditemukan" in res.json()["detail"].lower()


def test_resume_dosen_dengan_nip(client, db):
    dosen = {**VALID_REGISTRATION, "status_pengguna": "dosen",
             "nama": "Dosen Resume", "nim": "198001012020", "nip": "198001012020",
             "program_studi": None, "no_whatsapp": "081234560999",
             "no_telepon_darurat": "081234560998"}
    res = client.post("/api/registrations", json=dosen)
    assert res.status_code == 201, res.text
    res2 = client.post("/api/registrations/resume", json={
        "identitas": "198001012020", "whatsapp": "081234560999"})
    assert res2.status_code == 200
    assert res2.json()["nama"] == "Dosen Resume"


def test_resume_setelah_skrining_arahkan_ke_obrolan(client, db):
    from .conftest import submit_dass
    reg = register_student(client)
    submit_dass(client, reg)
    res = client.post("/api/registrations/resume", json={
        "identitas": VALID_REGISTRATION["nim"], "whatsapp": "081234567890"})
    assert res.status_code == 200
    assert res.json()["sudah_skrining"] is True
    assert res.json()["langkah_selanjutnya"] == "/chatbot.html"


# ---------------------------------------------------------------- 2. fakultas baku
def test_opsi_fakultas_baku_dan_jam_layanan(client):
    data = client.get("/api/registrations/options").json()
    kode = {f["kode"] for f in data["fakultas"]}
    assert "FISIB" in kode and "FKIS" in kode
    assert "FISIP" not in kode
    assert data["jam_layanan"] == {"awal": "08:00", "akhir": "16:00"}


def test_statistik_fakultas_dinormalisasi_fisip_ke_fisib(client, db, admin_headers):
    # tulisan lama/salah: FISIP dan nama panjang -> keduanya masuk FISIB
    client.post("/api/registrations", json={
        **VALID_REGISTRATION, "nama": "Mhs FISIP", "nim": "2101100011",
        "fakultas": "FISIP", "no_whatsapp": "081234560011",
        "no_telepon_darurat": "081234560012"})
    client.post("/api/registrations", json={
        **VALID_REGISTRATION, "nama": "Mhs FISIB", "nim": "2101100012",
        "fakultas": "Fakultas Ilmu Sosial dan Ilmu Budaya",
        "no_whatsapp": "081234560013", "no_telepon_darurat": "081234560014"})
    client.post("/api/registrations", json={
        **VALID_REGISTRATION, "nama": "Mhs FKIS", "nim": "2101100013",
        "fakultas": "Fakultas Keislaman",
        "no_whatsapp": "081234560015", "no_telepon_darurat": "081234560016"})
    res = client.get("/api/admin/statistik?jenis=fakultas", headers=admin_headers)
    seri = {x["label"]: x["jumlah"] for x in res.json()["seri"]}
    assert seri.get("FISIB") == 2
    assert seri.get("FKIS") == 1
    assert "FISIP" not in seri
    # filter dengan kode baku tetap menangkap penulisan lama
    res2 = client.get("/api/admin/statistik?jenis=fakultas&fakultas=FISIB",
                      headers=admin_headers)
    assert res2.json()["total"] == 2


# ---------------------------------------------------------------- 3. jam layanan
def test_jadwal_ditolak_di_luar_jam_layanan(client, db, admin_headers):
    assert _buat_jadwal(client, admin_headers, "07:00").status_code == 422
    assert _buat_jadwal(client, admin_headers, "17:00").status_code == 422
    assert _buat_jadwal(client, admin_headers, "07:30").status_code == 422


def test_jadwal_diterima_dalam_jam_layanan(client, db, admin_headers):
    for jam in ("08:00", "12:30", "16:00"):
        res = _buat_jadwal(client, admin_headers, jam)
        assert res.status_code == 201, res.text


def test_jadwalkan_ulang_dari_detail(client, db, admin_headers):
    reg = register_student(client)
    pid = _petugas_via_api(client, admin_headers, nama="Konselor Ulang")
    res = client.post("/api/admin/schedule", headers=admin_headers,
                      json=schedule_body(reg["registration_id"], pid,
                                         tanggal=future_date(3), jam="09:00"))
    assert res.status_code == 201, res.text
    sid = res.json()["id"]
    detail = client.get(f"/api/admin/registrations/{reg['registration_id']}",
                        headers=admin_headers).json()
    assert detail["jadwal"] and detail["jadwal"][0]["id"] == sid
    # penjadwalan ulang via PATCH: satu sesi, tanggal/jam/metode baru
    res2 = client.patch(f"/api/admin/schedule/{sid}", headers=admin_headers,
                        json={"tanggal": future_date(5), "jam_mulai": "10:30",
                              "metode": "Online", "lokasi": "meet.google.com/xyz"})
    assert res2.status_code == 200, res2.text
    body = res2.json()
    assert body["jam_mulai"] == "10:30" and body["metode"] == "Online"
    # di luar jam layanan tetap ditolak saat mengubah
    res3 = client.patch(f"/api/admin/schedule/{sid}", headers=admin_headers,
                        json={"jam_mulai": "18:00"})
    assert res3.status_code == 422


# ---------------------------------------------------------------- 4. grafik otomatis + impor
def test_grafik_beranda_menggabungkan_otomatis_dan_manual(client, db, admin_headers):
    assert client.get("/api/beranda").json()["grafik"]["items"] == []  # belum ada data
    register_student(client)
    register_student(client, nama="Kedua", nim="2101109998",
                     no_whatsapp="081234560021", no_telepon_darurat="081234560022")

    pub = client.get("/api/beranda").json()["grafik"]
    tahun_ini = str(future_date(0))[:4]
    auto = [i for i in pub["items"] if i["label"] == tahun_ini]
    assert auto and auto[0]["nilai"] >= 2
    assert auto[0]["keterangan"] == "otomatis dari data sistem"

    # admin melihat data otomatis yang sama di daftar grafik
    adm = client.get("/api/admin/grafik", headers=admin_headers).json()
    assert adm["otomatis"].get(tahun_ini) == auto[0]["nilai"]

    # data manual tahun sama menimpa data otomatis (data historis admin)
    client.post("/api/admin/grafik", headers=admin_headers,
                json={"label": tahun_ini, "nilai": 99, "keterangan": "data historis"})
    pub2 = client.get("/api/beranda").json()["grafik"]
    item = [i for i in pub2["items"] if i["label"] == tahun_ini]
    assert len(item) == 1 and item[0]["nilai"] == 99


def test_impor_grafik_tambah_dan_ganti(client, db, admin_headers):
    client.post("/api/admin/grafik", headers=admin_headers,
                json={"label": "2024", "nilai": 50})
    res = client.post("/api/admin/grafik/impor", headers=admin_headers, json={
        "mode": "tambah",
        "items": [{"label": "2025", "nilai": 120, "keterangan": "historis"},
                  {"label": "2026", "nilai": 150}],
    })
    assert res.status_code == 201, res.text
    assert res.json()["ditambahkan"] == 2
    labels = [g["label"] for g in res.json()["items"]]
    assert labels == ["2024", "2025", "2026"]

    res2 = client.post("/api/admin/grafik/impor", headers=admin_headers, json={
        "mode": "ganti", "items": [{"label": "2025", "nilai": 77}]})
    assert res2.status_code == 201
    assert res2.json()["dihapus"] == 3
    assert [g["nilai"] for g in res2.json()["items"]] == [77]

    # validasi: nilai negatif ditolak
    res3 = client.post("/api/admin/grafik/impor", headers=admin_headers, json={
        "mode": "tambah", "items": [{"label": "2027", "nilai": -1}]})
    assert res3.status_code == 422


# ---------------------------------------------------------------- 5. struktur bertingkat
def test_struktur_level_dan_tampilan_terurut(client, db, admin_headers):
    h = admin_headers
    client.post("/api/admin/struktur", headers=h, json={
        "nama": "Kepala UPA", "jabatan": "Kepala UPA BK", "level": 1})
    client.post("/api/admin/struktur", headers=h, json={
        "nama": "Koordinator A", "jabatan": "Koordinator Bidang A", "level": 2})
    client.post("/api/admin/struktur", headers=h, json={
        "nama": "Koordinator B", "jabatan": "Koordinator Bidang B", "level": 2})
    d = client.post("/api/admin/struktur", headers=h, json={
        "nama": "Anggota Umum", "jabatan": "Staf", "level": 3}).json()

    pub = client.get("/api/beranda").json()["struktur"]
    levels = [s["level"] for s in pub]
    assert levels == sorted(levels)  # 1,2,2,3 - tingkat atas dulu
    assert pub[0]["nama"] == "Kepala UPA"

    # ubah level via PATCH
    assert client.patch(f"/api/admin/struktur/{d['id']}", headers=h,
                        json={"level": 2}).status_code == 200
    pub2 = client.get("/api/beranda").json()["struktur"]
    assert [s["level"] for s in pub2] == [1, 2, 2, 2]

    # geser tetap berfungsi di dalam daftar
    assert client.post(f"/api/admin/struktur/{d['id']}/geser?arah=atas",
                       headers=h).status_code == 200
    pub3 = client.get("/api/beranda").json()["struktur"]
    assert pub3[-1]["nama"] == "Koordinator B"


# ---------------------------------------------------------------- 6. WhatsApp
def test_wa_status_dan_uji_kirim(client, db, admin_headers):
    # tanpa header Bearer tetap bisa 200 bila cookie sesi dari login fixture
    # ikut terkirim (mekanisme fallback cookie yang memang disengaja).
    st = client.get("/api/admin/wa-status", headers=admin_headers).json()
    assert st["provider"] == "mock"
    assert st["terdaftar"] is False
    assert "fonnte" in st["keterangan"].lower()

    res = client.post("/api/admin/wa-test", headers=admin_headers,
                      json={"nomor": "081234567890"})
    assert res.status_code == 200
    assert res.json()["terkirim"] is True  # mock: tercatat di log server
    assert res.json()["nomor"].startswith("62")

    assert client.post("/api/admin/wa-test", headers=admin_headers,
                       json={"nomor": "abc"}).status_code == 422


def test_detail_kasus_membawa_laporan_terakhir_dan_prioritas(client, db, admin_headers):
    reg = register_student(client)
    d = client.get(f"/api/admin/registrations/{reg['registration_id']}",
                   headers=admin_headers).json()
    assert d["laporan_terakhir"] is None  # belum ada laporan
    assert d["followup"]["prioritas_override"] is None
    # prioritas bisa diatur lewat endpoint yang dipakai modal detail
    res = client.patch(
        f"/api/admin/registrations/{reg['registration_id']}/prioritas",
        headers=admin_headers, json={"prioritas": "tinggi"})
    assert res.status_code == 200
    d2 = client.get(f"/api/admin/registrations/{reg['registration_id']}",
                    headers=admin_headers).json()
    assert d2["followup"]["prioritas_override"] == "tinggi"


# ---------------------------------------------------------------- 7. halaman publik
def test_halaman_publik_tanpa_istilah_instrumen_dan_tanpa_link_konselor(client):
    beranda = client.get("/").text
    assert "DASS" not in beranda
    assert "konselor-login" not in beranda
    assert "08.00-16.00" in beranda  # jam layanan/presensi tampil di footer
    dass = client.get("/dass21.html").text
    assert "DASS" not in dass
    assert "resume-form" in dass  # pemulihan sesi tersedia
    chat = client.get("/chatbot.html").text
    assert "DASS" not in chat
    assert "resume-form" in chat
    reg_page = client.get("/registrasi.html").text
    assert "DASS" not in reg_page
