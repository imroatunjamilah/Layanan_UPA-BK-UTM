"""Data demo UPA BK UTM - diisi lewat menu Pengaturan Sistem (dashboard admin).

Menghasilkan:
- 5 akun admin    : 1 Super Admin, 2 Admin Layanan, 2 Pengelola Konten.
- 10 akun konselor: akun login (User role 'konselor') + baris Petugas terhubung,
  sehingga langsung muncul di Manajemen Konselor dan bisa login ke portal konselor.
- 20 data konseling (pendaftaran fiktif) lengkap dengan:
    * skrining DASS-21 (jawaban sintetis, skor dihitung modul scoring ASLI),
    * baris antrean (Followup) dengan status bervariasi,
    * jadwal sesi (terjadwal/terlewat/dibatalkan),
    * laporan pelaksanaan konseling (status 'terkirim', tanpa approval) termasuk
      satu contoh riwayat revisi,
    * rekomendasi tindak lanjut pada menu Persetujuan Tindak Lanjut
      (menunggu_keputusan / disetujui / selesai_ditindaklanjuti),
    * dua contoh percakapan (termasuk satu eskalasi krisis yang konsisten
      dengan status antrean 'perlu_ditinjau_segera').
- 6 berita dan 5 event demo (status published) untuk mengisi beranda.

Penanda pembersihan (marker):
- Registrasi demo: kolom `nim` berawalan "DEMO-".
- Akun demo     : kolom `email` berdomain "@demo.upabk.id".
- Berita/event  : kolom `is_demo` = True (migrasi aditif).

Semua nama/NIM/kontak SEPENUHNYA FIKTIF dan dibuat deterministik (tanpa random)
agar jumlah hasil selalu persis 5/10/20 dan dapat diuji otomatis.
"""
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from ..models import (
    BeritaItem,
    Conversation,
    CounselingReport,
    CounselingReportRevision,
    Dass21Response,
    EventItem,
    Followup,
    FollowupRecommendation,
    Message,
    Petugas,
    Registration,
    Schedule,
    ScheduleReminder,
    User,
)
from ..security import hash_password
from ..services.crisis import CRISIS_CONFIG
from ..services.dass21_scoring import SUBSCALE_ITEMS, score_answers
from ..utils import utcnow

DEMO_EMAIL_DOMAIN = "@demo.upabk.id"
DEMO_NIM_PREFIX = "DEMO-"

# ------------------------------------------------------------------ data fiktif
# (username, nama, role) - 1 Super Admin + 2 Admin Layanan + 2 Pengelola Konten
ADMINS = [
    ("admin.demo1", "Drs. Bambang Prasetyo, M.Si", "admin"),
    ("admin.demo2", "Rina Kartika Sari, S.AP", "admin_layanan"),
    ("admin.demo3", "Yusuf Abdillah, S.Kom", "admin_layanan"),
    ("admin.demo4", "Maya Anggraeni, S.Psi", "pengelola_konten"),
    ("admin.demo5", "Dewi Lestari Nasution, A.Md", "pengelola_konten"),
]

# (nama, peran, unit_penugasan) - 10 konselor dengan akun login
KONSELOR = [
    ("Dr. Ahmad Fauzi, M.Psi", "Psikolog Klinis", "UPA BK UTM"),
    ("Dra. Ratna Wulandari, M.Psi", "Psikolog Klinis", "UPA BK UTM"),
    ("Andi Prasetyo, M.Psi", "Konselor Senior", "UPA BK UTM"),
    ("Siti Rahmawati, S.Psi", "Konselor", "UPA BK UTM"),
    ("Budi Santoso, M.Pd", "Konselor Bidang Akademik", "UPA BK UTM"),
    ("Nurul Hidayati, S.Psi", "Konselor Bidang Personal", "UPA BK UTM"),
    ("Rizky Pratama, M.Psi", "Konselor Senior", "UPA BK UTM"),
    ("Fitri Handayani, S.Psi", "Parapiawai Konseling", "UPA BK UTM"),
    ("Hendra Gunawan, M.Pd", "Konselor Bidang Karier", "UPA BK UTM"),
    ("Laila Fitriani, S.Psi", "Konselor", "UPA BK UTM"),
]

# (nama, status_pengguna, fakultas, prodi, jenis_kelamin, jenis_layanan,
#  preferensi_hari, preferensi_waktu, keluhan)
KLIEN = [
    ("Alif Nugroho", "mahasiswa", "Fakultas Teknik", "Teknik Informatika", "Laki-laki",
     "Konseling Individu", "Senin", "Pagi (08.00-11.00)",
     "Sulit fokus kuliah karena sering overthinking soal tugas dan nilai."),
    ("Belinda Sari", "mahasiswa", "Fakultas Ekonomi dan Bisnis", "Manajemen", "Perempuan",
     "Konseling Kelompok", "Rabu", "Siang (11.00-14.00)", None),
    ("Cahyo Wibowo", "mahasiswa", "Fakultas Hukum", "Ilmu Hukum", "Laki-laki",
     "Konseling Individu", "Kamis", "Sore (14.00-17.00)",
     "Sering merasa sedih tanpa sebab yang jelas, semangat menurun bulan ini."),
    ("Dian Puspitasari", "mahasiswa", "FKIP", "PGSD", "Perempuan",
     "Konseling Individu", "Senin", "Siang (11.00-14.00)",
     "Tidak bisa tidur nyenyak, sering terbangun karena pikiran berat."),
    ("Eko Saputra", "mahasiswa", "Fakultas Pertanian", "Agroteknologi", "Laki-laki",
     "Edukasi Kesehatan Mental", "Selasa", "Sore (14.00-17.00)", None),
    ("Fitria Nur Aini", "mahasiswa", "FIKES", "Keperawatan", "Perempuan",
     "Konseling Individu", "Rabu", "Pagi (08.00-11.00)",
     "Gugup berlebihan setiap harus presentasi di depan kelas."),
    ("Gilang Ramadhan", "mahasiswa", "Fakultas Teknik", "Teknik Sipil", "Laki-laki",
     "Konseling Kelompok", "Kamis", "Siang (11.00-14.00)",
     "Merasa kesepian setelah pindah domisili, sulit bergaul dengan teman baru."),
    ("Hesti Amelia", "mahasiswa", "Fakultas Ekonomi dan Bisnis", "Akuntansi", "Perempuan",
     "Konsultasi Karier", "Jumat", "Siang (11.00-14.00)", None),
    ("Irfan Maulidi", "mahasiswa", "FISIP", "Ilmu Komunikasi", "Laki-laki",
     "Konseling Individu", "Selasa", "Pagi (08.00-11.00)",
     "Beban organisasi dan kuliah terasa menumpuk, mudah tersinggung belakangan ini."),
    ("Julita Rahma", "mahasiswa", "FKIP", "Bahasa Inggris", "Perempuan",
     "Konseling Individu", "Senin", "Sore (14.00-17.00)",
     "Khawatir berlebihan dengan masa depan, sering panik menghadapi ujian."),
    ("Krisna Adi Wibawa", "mahasiswa", "Fakultas Teknik", "Teknik Mesin", "Laki-laki",
     "Konseling Individu", "Rabu", "Siang (11.00-14.00)",
     "Ingin mengakhiri hidup karena merasa gagal - butuh penanganan segera."),
    ("Lutfi Hakim", "mahasiswa", "Fakultas Hukum", "Ilmu Hukum", "Laki-laki",
     "Konseling Individu", "Kamis", "Pagi (08.00-11.00)",
     "Konflik dengan teman kos, merasa tidak dihargai."),
    ("Mutiara Zahra", "mahasiswa", "FIKES", "Kesehatan Masyarakat", "Perempuan",
     "Konseling Kelompok", "Jumat", "Pagi (08.00-11.00)", None),
    ("Nanda Prasetya", "mahasiswa", "Fakultas Pertanian", "Peternakan", "Laki-laki",
     "Konseling Individu", "Selasa", "Siang (11.00-14.00)",
     "Rendah dir karena akademik menurun dibanding masa SMA."),
    ("Okta Viani", "mahasiswa", "FISIP", "Administrasi Publik", "Perempuan",
     "Konseling Individu", "Senin", "Pagi (08.00-11.00)",
     "Sulit mengelola waktu, sering menunda tugas sampai mendekati deadline."),
    ("Dr. Prasetyo Adi, M.T", "dosen", "Fakultas Teknik", None, "Laki-laki",
     "Konsultasi Karier", "Rabu", "Sore (14.00-17.00)",
     "Beban administrasi dan penelitian menumpuk, sulit menyeimbangkan pekerjaan."),
    ("Qurrota Aini", "mahasiswa", "FIKES", "Gizi", "Perempuan",
     "Konseling Individu", "Kamis", "Siang (11.00-14.00)",
     "Cemas berlebihan soal keadaan keluarga di kampung halaman."),
    ("Rangga Mahendra", "mahasiswa", "Fakultas Ekonomi dan Bisnis", "Manajemen", "Laki-laki",
     "Konseling Individu", "Jumat", "Sore (14.00-17.00)",
     "Jalinan asmuda berakhir, sulit menerima dan memfokuskan diri ke kuliah."),
    ("Salsabila Putri", "mahasiswa", "FKIP", "Matematika", "Perempuan",
     "Konseling Kelompok", "Selasa", "Pagi (08.00-11.00)", None),
    ("Taufik Hidayat (Umum)", "umum", None, None, "Laki-laki",
     "Konseling Individu", "Rabu", "Pagi (08.00-11.00)",
     "Stres pekerjaan berkepanjangan, ingin konsultasi manajemen stres."),
]

# ---------------------------------------------------------------- berita & event demo
# (judul, isi, offset_hari_publikasi) - berita demo berstatus published.
DEMO_BERITA = [
    ("UPA BK UTM Resmi Meluncurkan Layanan Konseling Daring",
     "Layanan konseling daring UPA BK UTM kini dapat diakses mahasiswa, dosen, dan "
     "civitas akademika melalui situs resmi. Pendaftaran dilakukan mandiri, diikuti "
     "skrining awal, dan pendampingan awal berbasis asisten obrolan sebelum sesi "
     "dengan konselor profesional. Seluruh proses dijaga kerahasiaannya. (Berita demo)",
     -45),
    ("Seminar Kesehatan Mental: Kenali Tanda Early Burnout",
     "UPA BK UTM menghadirkan seminar kesehatan mental bertema mengenali tanda-tanda "
     "awal kelelahan akademik (burnout). Acara terbuka bagi seluruh mahasiswa dan "
     "menampilkan praktisi psikologi klinis sebagai narasumber. (Berita demo)",
     -30),
    ("Layanan Konseling Kelompok Dibuka untuk Semester Ini",
     "Konseling kelompok semester ini menyediakan kelompok pengembangan diri, "
     "manajemen stres menjelang ujian, dan adaptasi mahasiswa baru. Kuota tiap "
     "kelompok terbatas; pendaftaran melalui menu Pendaftaran di situs UPA BK. "
     "(Berita demo)",
     -21),
    ("Tips Menjaga Kesehatan Mental di Tengah Kesibukan Kuliah",
     "Tim UPA BK merangkum beberapa kebiasaan sederhana yang membantu menjaga "
     "kesejahteraan psikologis: pola tidur teratur, jeda istirahat di antara sesi "
     "belajar, aktivitas fisik ringan, serta tidak ragu meminta bantuan ketika "
     "merasa kewalahan. (Berita demo)",
     -14),
    ("Kerja Sama UPA BK dengan Fakultas: Penjangkauan Proaktif",
     "UPA BK UTM menjalin kerja sama dengan fakultas untuk penjangkauan proaktif "
     "mahasiswa yang menunjukkan penurunan kesejahteraan akademik. Pendekatan "
     "dilakukan secara ramah, rahasia, dan mengutamakan kesukarelaan mahasiswa. "
     "(Berita demo)",
     -7),
    ("Peringatan Bulan Kesehatan Jiwa: Cek Kondisi Anda Sekarang",
     "Dalam rangka bulan kesehatan jiwa, UPA BK mengajak civitas akademika melakukan "
     "pemeriksaan kondisi psikologis melalui skrining kesehatan mental yang tersedia di situs "
     "ini. Hasil skrining bersifat rahasia dan hanya ditinjau petugas berwenang. "
     "(Berita demo)",
     -2),
]

# (judul, deskripsi, offset_hari_mulai, durasi_hari, lokasi) - event demo published.
DEMO_EVENTS = [
    ("Class Meeting: Esports & Futsal Ramah Mental",
     "Turnamen santai antar-program studi untuk mempererat kebersamaan; stand UPA BK "
     "tersedia untuk konsultasi singkat gratis.",
     -40, 1, "Lapangan UTM"),
    ("Workshop Manajemen Stres Menjelang Ujian",
     "Workshop teknik relaksasi, manajemen waktu, dan pola pikir positif untuk "
     "menghadapi pekan ujian.",
     -12, 1, "Ruang Serbaguna FISIP"),
    ("Bulan Kesehatan Jiwa: Pekan Penjangkauan UPA BK",
     "Deretan kegiatan edukasi, skrining gratis, dan konsultasi kilat sepanjang pekan.",
     -1, 3, "Seluruh Fakultas UTM"),
    ("Peer Counseling Training: Kaum Mahasiswa Pendamping",
     "Pelatihan dasar pendampingan sebaya bagi mahasiswa yang tergabung di unit "
     "pendamping fakultas.",
     14, 2, "Aula Kampus UTM"),
    ("Public Speaking & Self-Confidence Bootcamp",
     "Kelas intensif membangun rasa percaya diri dan keterampilan berbicara di depan "
     "umum bersama fasilitator UPA BK.",
     30, 1, "Ruang BK 1 UPA BK"),
]

# Intensitas sintetis per subskala (0.0 normal .. 1.0 sangat berat) untuk 20 klien.
DASS_INTENSITAS = [
    {"depresi": 0.10, "kecemasan": 0.10, "stres": 0.20},
    {"depresi": 0.20, "kecemasan": 0.15, "stres": 0.15},
    {"depresi": 0.40, "kecemasan": 0.20, "stres": 0.25},
    {"depresi": 0.75, "kecemasan": 0.80, "stres": 0.70},
    {"depresi": 0.10, "kecemasan": 0.10, "stres": 0.10},
    {"depresi": 0.20, "kecemasan": 0.55, "stres": 0.40},
    {"depresi": 0.55, "kecemasan": 0.40, "stres": 0.45},
    {"depresi": 0.10, "kecemasan": 0.15, "stres": 0.10},
    {"depresi": 0.25, "kecemasan": 0.40, "stres": 0.30},
    {"depresi": 0.35, "kecemasan": 0.60, "stres": 0.50},
    {"depresi": 0.95, "kecemasan": 0.90, "stres": 0.95},
    {"depresi": 0.30, "kecemasan": 0.25, "stres": 0.30},
    {"depresi": 0.15, "kecemasan": 0.10, "stres": 0.15},
    {"depresi": 0.45, "kecemasan": 0.35, "stres": 0.40},
    {"depresi": 0.20, "kecemasan": 0.30, "stres": 0.35},
    {"depresi": 0.25, "kecemasan": 0.30, "stres": 0.30},
    {"depresi": 0.60, "kecemasan": 0.55, "stres": 0.50},
    {"depresi": 0.50, "kecemasan": 0.30, "stres": 0.35},
    {"depresi": 0.10, "kecemasan": 0.10, "stres": 0.10},
    {"depresi": 0.30, "kecemasan": 0.45, "stres": 0.55},
]

# Pola "noise" deterministik agar jawaban stabil antar-eksekusi/pengujian.
_NOISE = (0.5, -0.5, 0.3, -0.3, 0.6, -0.6, 0.2, -0.2)


def _generate_answers(intensitas: dict[str, float]) -> dict[int, int]:
    """Menumbuhkan jawaban 0-3 deterministik dari intensitas per subskala."""
    answers: dict[int, int] = {}
    nomor = 0
    for subscale in ("depresi", "kecemasan", "stres"):
        intens = intensitas[subscale]
        for item in SUBSCALE_ITEMS[subscale]:
            value = round(intens * 3 + _NOISE[nomor % len(_NOISE)])
            answers[item] = max(0, min(3, int(value)))
            nomor += 1
    return answers


def _password_admin(urut: int) -> str:
    return f"Demo#Admin{urut}"


def _password_konselor(urut: int) -> str:
    return f"Demo#Konselor{urut}"


def _email_admin(username: str) -> str:
    return f"{username}{DEMO_EMAIL_DOMAIN}"


def _demo_sudah_ada(db: Session) -> bool:
    """True bila ada jejak data demo (registrasi DEMO-, akun @demo.upabk.id,
    atau berita/event demo)."""
    ada_reg = db.query(Registration.id).filter(
        Registration.nim.like(f"{DEMO_NIM_PREFIX}%")
    ).first() is not None
    ada_akun = db.query(User.id).filter(
        User.email.like(f"%{DEMO_EMAIL_DOMAIN}")
    ).first() is not None
    ada_cms = (
        db.query(BeritaItem.id).filter(BeritaItem.is_demo.is_(True)).first() is not None
        or db.query(EventItem.id).filter(EventItem.is_demo.is_(True)).first() is not None
    )
    return ada_reg or ada_akun or ada_cms


def demo_sudah_ada(db: Session) -> bool:
    """Versi publik dari _demo_sudah_ada (dipakai auto-seed saat startup)."""
    return _demo_sudah_ada(db)


def isi_data_demo(db: Session) -> dict:
    """Isi 5 admin + 10 konselor + 20 konseling demo. Idempoten: menolak bila sudah ada."""
    if _demo_sudah_ada(db):
        return {"sudah_ada": True}

    wib = timezone(timedelta(hours=7))
    hari_ini = datetime.now(wib).date()
    now = utcnow()

    akun: list[dict] = []

    # ---- 5 akun admin --------------------------------------------------
    for i, (username, nama, role) in enumerate(ADMINS, start=1):
        sandi = _password_admin(i)
        user = User(
            username=username,
            password_hash=hash_password(sandi),
            role=role,
            nama_lengkap=nama,
            email=_email_admin(username),
            no_whatsapp=f"628123456000{i:02d}",
            is_active=True,
        )
        db.add(user)
        akun.append({"username": username, "password": sandi, "role": role, "nama": nama})

    # ---- 10 akun konselor + baris petugas terhubung --------------------
    petugas_rows: list[Petugas] = []
    for i, (nama, peran, unit) in enumerate(KONSELOR, start=1):
        username = f"konselor.demo{i}"
        sandi = _password_konselor(i)
        user = User(
            username=username,
            password_hash=hash_password(sandi),
            role="konselor",
            nama_lengkap=nama,
            email=f"{username}{DEMO_EMAIL_DOMAIN}",
            no_whatsapp=f"628123456100{i:02d}",
            fakultas="UPA BK UTM",
            is_active=True,
        )
        db.add(user)
        db.flush()
        petugas = Petugas(
            nama=nama, peran=peran, unit_penugasan=unit,
            email=f"{username}{DEMO_EMAIL_DOMAIN}",
            telepon=f"628123456100{i:02d}",
            user_id=user.id, aktif=True,
        )
        db.add(petugas)
        petugas_rows.append(petugas)
        akun.append({"username": username, "password": sandi, "role": "konselor", "nama": nama})

    db.flush()
    admin_utama = db.query(User).filter(User.username == ADMINS[0][0]).first()

    # dipakai sbg created_by jadwal & penanda keputusan

    # ---- 20 konseling ---------------------------------------------------
    # Status ANTREAN (Followup.status) per indeks - konsisten dgn STATUS_LABELS:
    #  0-2  menunggu_ditinjau      (indeks 2 tanpa skrining -> "belum skrining")
    #  3-4  sedang_diproses        (penangani ditugaskan)
    #  5-9  dijadwalkan            (sesi terjadwal di masa depan)
    #  10   perlu_ditinjau_segera  (eskalasi krisis + prioritas darurat)
    #  11-14, 16, 17 selesai       (laporan arsip; 14 rekomendasi menunggu keputusan)
    #  15   dijadwalkan            (rekomendasi disetujui + sesi tindak lanjut baru)
    #  18   dibatalkan             (jadwal dibatalkan)
    #  19   sedang_berlangsung     (sesi hari ini, laporan menyusul)
    status_antrean = (
        ["menunggu_ditinjau"] * 3
        + ["sedang_diproses"] * 2
        + ["dijadwalkan"] * 5
        + ["perlu_ditinjau_segera"]
        + ["selesai"] * 4          # 11, 12, 13, 14
        + ["dijadwalkan"]          # 15 (masuk antrean lagi hasil persetujuan)
        + ["selesai"] * 2          # 16, 17
        + ["dibatalkan", "sedang_berlangsung"]  # 18, 19
    )

    jadwal_plan = {
        # indeks: (offset_hari, jam, durasi, metode, lokasi, status_jadwal, catatan)
        5: (2, "09:00", 60, "Tatap Muka", "Ruang BK 1", "terjadwal", "Sesi pertama konseling individu."),
        6: (4, "10:00", 60, "Online", "meet.google.com/upa-bk-demo", "terjadwal", "Pendampingan awal via daring."),
        7: (6, "13:00", 90, "Tatap Muka", "Ruang BK 2", "terjadwal", "Konseling kelompok sesi 1."),
        8: (8, "14:00", 60, "Tatap Muka", "Ruang BK 1", "terjadwal", "Latihan manajemen kecemasan."),
        9: (10, "09:00", 60, "Online", "meet.google.com/upa-bk-demo", "terjadwal", "Sesi pemantauan berkala."),
        10: (1, "09:00", 60, "Tatap Muka", "Ruang BK 1", "terjadwal", "SEGERA - eskalasi krisis otomatis, prioritas tertinggi."),
        11: (-21, "09:00", 60, "Tatap Muka", "Ruang BK 1", "selesai", "Sesi konseling individu."),
        12: (-19, "10:00", 60, "Online", "meet.google.com/upa-bk-demo", "selesai", "Sesi konseling daring."),
        13: (-17, "13:00", 60, "Tatap Muka", "Ruang BK 2", "selesai", "Sesi konseling individu."),
        14: (-14, "14:00", 60, "Tatap Muka", "Ruang BK 1", "selesai", "Sesi konseling individu."),
        15: (-12, "09:00", 60, "Tatap Muka", "Ruang BK 1", "selesai", "Sesi konseling individu."),
        16: (-10, "10:00", 60, "Online", "meet.google.com/upa-bk-demo", "selesai", "Sesi konseling daring."),
        17: (-7, "13:00", 60, "Tatap Muka", "Ruang BK 2", "selesai", "Sesi konseling individu."),
        18: (-3, "09:00", 60, "Tatap Muka", "Ruang BK 1", "dibatalkan", "Dibatalkan atas permintaan klien."),
        19: (0, "13:00", 60, "Tatap Muka", "Ruang BK 1", "terjadwal", "Sesi konseling hari ini."),
    }

    # Laporan pelaksanaan (indeks klien): tindak lanjut ya/tidak.
    laporan_tindak_lanjut = {
        11: "tidak", 12: "tidak", 13: "tidak",
        14: "ya", 15: "ya", 16: "ya", 17: "tidak",
    }

    konselor_count = 0
    jumlah_reg = 0
    jumlah_dass = 0
    jumlah_jadwal = 0
    jumlah_laporan = 0
    jumlah_rekomendasi = 0
    jumlah_berita = 0
    jumlah_event = 0

    for idx, (nama, status_pengguna, fakultas, prodi, jk, layanan, hari, waktu, keluhan) in enumerate(KLIEN):
        nim = f"{DEMO_NIM_PREFIX}{idx + 1:04d}"
        reg = Registration(
            nama=nama,
            nim=nim,
            kontak=f"081234560{idx:04d}",
            status_pengguna=status_pengguna,
            nip=(f"19780{idx:02d} 20050{idx:02d} 1 001" if status_pengguna == "dosen" else None),
            fakultas=fakultas,
            program_studi=prodi,
            identitas_lain=(f"Warga umum DEMO-{idx + 1:04d}" if status_pengguna == "umum" else None),
            jenis_kelamin=jk,
            no_whatsapp=f"6281234560{idx:04d}",
            no_telepon_darurat=f"6281234569{idx:04d}",
            jenis_layanan=layanan,
            preferensi_hari=hari,
            preferensi_waktu=waktu,
            keluhan=keluhan,
            consent_status="disetujui",
            created_at=now - timedelta(days=(24 - idx), hours=(idx % 7), minutes=(idx * 3) % 60),
        )
        db.add(reg)
        db.flush()

        # Skrining DASS-21 (indeks 2 sengaja tanpa skrining utk variasi demo).
        if idx != 2:
            answers = _generate_answers(DASS_INTENSITAS[idx])
            scored = score_answers(answers)
            db.add(Dass21Response(
                registration_id=reg.id,
                **{f"jawaban_{n}": answers[n] for n in range(1, 22)},
                skor_depresi=scored["skor_depresi"],
                skor_kecemasan=scored["skor_kecemasan"],
                skor_stres=scored["skor_stres"],
                scoring_version=scored["scoring_version"],
                submitted_at=reg.created_at + timedelta(minutes=10 + idx),
            ))
            jumlah_dass += 1

        # Penugasan konselor bergilir; kasus menunggu_ditinjau belum ditugaskan.
        status = status_antrean[idx]
        petugas = None
        if status != "menunggu_ditinjau":
            petugas = petugas_rows[konselor_count % len(petugas_rows)]
            konselor_count += 1

        catatan_antrean = {
            "sedang_diproses": "Sudah dihubungi via telepon, klien bersedia melanjutkan konseling.",
            "dijadwalkan": "Jadwal dikonfirmasi kepada klien via WhatsApp.",
            "perlu_ditinjau_segera": "Sistem menandai potensi krisis - verifikasi dan tindak lanjut segera.",
            "dibatalkan": "Klien membatalkan antrean atas kata sendiri.",
            "sedang_berlangsung": "Sesi sedang berlangsung di Ruang BK 1.",
        }.get(status)

        db.add(Followup(
            registration_id=reg.id,
            status=status,
            prioritas_override=("darurat" if idx == 10 else None),
            catatan_petugas=catatan_antrean,
            assigned_admin_id=admin_utama.id if status != "menunggu_ditinjau" else None,
            petugas_id=petugas.id if petugas else None,
            created_at=reg.created_at + timedelta(minutes=5),
        ))

        # Percakapan contoh: indeks 10 (eskalasi krisis) dan indeks 7 (permintaan konselor).
        if idx == 10:
            conv = Conversation(registration_id=reg.id, created_at=reg.created_at + timedelta(hours=1))
            db.add(conv)
            db.flush()
            base = conv.created_at
            pesan = [
                ("mahasiswa", "Bu, seminggu ini saya tidak bisa tidur dan merasa sangat gagal."),
                ("bot", "Terdengar sangat berat. Boleh ceritakan apa yang membuat Anda merasa gagal belakangan ini?"),
                ("mahasiswa", "Saya merasa ingin mengakhiri hidup saja, capek sama semuanya."),
                ("bot", "Kami mendengar Anda sedang berada dalam situasi yang sangat berat..."),
                ("sistem", f"{CRISIS_CONFIG['MARKER_ESKALASI']} Potensi krisis terdeteksi pada pesan mahasiswa - mohon verifikasi dan tindak lanjut segera oleh petugas."),
            ]
            for j, (sender, teks) in enumerate(pesan):
                db.add(Message(conversation_id=conv.id, sender=sender, message_text=teks,
                               created_at=base + timedelta(minutes=2 * j)))
            conv.updated_at = base + timedelta(minutes=2 * len(pesan))
        elif idx == 7:
            conv = Conversation(registration_id=reg.id, created_at=reg.created_at + timedelta(hours=2))
            db.add(conv)
            db.flush()
            base = conv.created_at
            pesan = [
                ("mahasiswa", "Saya bingung menentukan arah karier setelah lulus."),
                ("bot", "Pertanyaan yang bagus untuk direnungkan. Apa bidang yang paling menarik minat Anda saat ini?"),
                ("mahasiswa", "Sebenarnya saya ingin bicara langsung dengan konselor karier."),
                ("bot", "Permintaan Anda sudah dicatat - petugas akan membantu menghubungkan Anda dengan konselor."),
            ]
            for j, (sender, teks) in enumerate(pesan):
                db.add(Message(conversation_id=conv.id, sender=sender, message_text=teks,
                               created_at=base + timedelta(minutes=2 * j)))
            conv.updated_at = base + timedelta(minutes=2 * len(pesan))

        # Jadwal sesi sesuai rencana.
        if idx in jadwal_plan:
            offset, jam, durasi, metode, lokasi, status_jadwal, catatan = jadwal_plan[idx]
            db.add(Schedule(
                registration_id=reg.id,
                petugas_id=petugas.id if petugas else None,
                tanggal=hari_ini + timedelta(days=offset),
                jam_mulai=jam,
                durasi_menit=durasi,
                metode=metode,
                lokasi=lokasi,
                catatan=catatan,
                status=status_jadwal,
                created_by=admin_utama.id,
            ))
            jumlah_jadwal += 1

        # Laporan pelaksanaan konseling (tanpa approval, langsung 'terkirim').
        if idx in laporan_tindak_lanjut:
            offset, jam, durasi, metode, lokasi, status_jadwal, _ = jadwal_plan[idx]
            tindak = laporan_tindak_lanjut[idx]
            permasalahan = (
                "Akademik" if "kuliah" in (keluhan or "").lower() or idx in (0, 8, 13, 14)
                else "Personal" if idx not in (17,) else "Pasangan/Pacar"
            )
            laporan = CounselingReport(
                registration_id=reg.id,
                petugas_id=petugas.id if petugas else None,
                petugas_nama=petugas.nama if petugas else None,
                nama_klien=nama,
                nim_nip=nim,
                tanggal_pelaksanaan=hari_ini + timedelta(days=offset),
                waktu_pelaksanaan=jam,
                jenis_pelaksanaan="Offline" if metode == "Tatap Muka" else "Online",
                unit_penugasan=petugas.unit_penugasan if petugas else "UPA BK UTM",
                permasalahan_inti=permasalahan,
                gambaran_permasalahan=(
                    f"Klien menyampaikan keluhan berupa: {keluhan or 'terkait layanan ' + layanan}. "
                    "Dari penjangkauan awal, faktor pemicu utama berasal dari tekanan akademik "
                    "dan pola pikir negatif yang muncul berulang dalam dua minggu terakhir (data demo)."
                ),
                penanganan_dilakukan=(
                    "Konselor melakukan pendengaran aktif, klarifikasi permasalahan, dan pemetaan "
                    "faktor risiko. Sesi berlangsung kondusif; klien mampu menyampaikan pengalaman "
                    "secara utuh dan menunjukkan keterbukaan (data demo)."
                ),
                saran_diberikan=(
                    "Klien dianjurkan menerapkan jurnal harian, teknik relaksasi napas dalam, dan "
                    "memiliki pola tidur teratur. Sesi lanjutan dibicarakan bersama klien (data demo)."
                ),
                tindak_lanjut=tindak,
                alasan_tindak_lanjut=(
                    "Indikasi permasalahan belum selesai dan diperlukan pendampingan lebih lanjut."
                    if tindak == "ya" else None
                ),
                rekomendasi_tindak_lanjut=(
                    "Melanjutkan konseling dengan fokus restrukturisasi kognitif."
                    if tindak == "ya" else None
                ),
                klien_masuk_antrean_lagi=(True if tindak == "ya" else None),
                konselor_sama=(idx != 15 if tindak == "ya" else None),
                rekomendasi_ganti_konselor=(True if tindak == "ya" and idx == 15 else None),
                alasan_ganti_konselor=(
                    "Klien merasa kurang nyaman dengan konselor saat ini dan meminta konselor lain."
                    if tindak == "ya" and idx == 15 else None
                ),
                status="terkirim",
                created_at=now - timedelta(days=(7 - (idx - 10))),
            )
            db.add(laporan)
            db.flush()
            jumlah_laporan += 1

            if tindak == "ya":
                status_rek = {
                    14: "menunggu_keputusan",
                    15: "disetujui",
                    16: "selesai_ditindaklanjuti",
                }[idx]
                rek = FollowupRecommendation(
                    registration_id=reg.id,
                    report_id=laporan.id,
                    petugas_id=petugas.id if petugas else None,
                    petugas_nama=petugas.nama if petugas else None,
                    alasan_tindak_lanjut=laporan.alasan_tindak_lanjut,
                    rekomendasi_tindak_lanjut=laporan.rekomendasi_tindak_lanjut,
                    klien_masuk_antrean_lagi=True,
                    konselor_sama=laporan.konselor_sama,
                    rekomendasi_ganti_konselor=laporan.rekomendasi_ganti_konselor,
                    alasan_ganti_konselor=laporan.alasan_ganti_konselor,
                    status=status_rek,
                )
                if status_rek in ("disetujui", "selesai_ditindaklanjuti"):
                    konselor_berikut = (
                        petugas_rows[(konselor_count + 3) % len(petugas_rows)]
                        if idx == 15 else petugas
                    )
                    rek.keputusan_catatan = "Disetujui - silakan koordinasi jadwal dengan klien."
                    rek.konselor_berikutnya_id = konselor_berikut.id
                    rek.masuk_antrean_kembali = True
                    rek.tanggal_tindak_lanjut = hari_ini + timedelta(days=3 if idx == 15 else -2)
                    rek.jam_tindak_lanjut = "10:00" if idx == 15 else "14:00"
                    rek.decided_by = admin_utama.id
                    rek.decided_at = utcnow()
                db.add(rek)
                jumlah_rekomendasi += 1

                if idx == 15:
                    # Disetujui + klien masuk antrean lagi: buat sesi tindak lanjut baru.
                    db.add(Schedule(
                        registration_id=reg.id,
                        petugas_id=konselor_berikut.id,
                        tanggal=hari_ini + timedelta(days=3),
                        jam_mulai="10:00",
                        durasi_menit=60,
                        metode="Tatap Muka",
                        lokasi="Ruang BK 2",
                        catatan="Sesi tindak lanjut hasil persetujuan admin.",
                        status="terjadwal",
                        created_by=admin_utama.id,
                    ))
                    jumlah_jadwal += 1
                    fu = db.query(Followup).filter(Followup.registration_id == reg.id).first()
                    if fu:
                        fu.status = "dijadwalkan"
                        fu.petugas_id = konselor_berikut.id

            # Satu contoh riwayat revisi laporan (indeks 11).
            if idx == 11:
                snapshot = {
                    "gambaran_permasalahan": "Versi awal gambaran permasalahan (sebelum revisi demo).",
                    "penanganan_dilakukan": "Versi awal penanganan yang dilakukan konselor.",
                    "saran_diberikan": "Versi awal saran yang diberikan kepada klien.",
                }
                db.add(CounselingReportRevision(
                    report_id=laporan.id,
                    revisi_no=1,
                    snapshot=json.dumps(snapshot, ensure_ascii=False),
                    keterangan="Demo: memperjelas gambaran permasalahan sesuai catatan konselor.",
                    editor_user_id=petugas.user_id if petugas else None,
                    editor_nama=petugas.nama if petugas else None,
                ))

        jumlah_reg += 1

    # ---- Berita demo (published, is_demo=True) --------------------------
    for judul, isi, offset in DEMO_BERITA:
        db.add(BeritaItem(
            judul=judul,
            isi=isi,
            tanggal_publikasi=hari_ini + timedelta(days=offset),
            status="published",
            is_demo=True,
            created_by=admin_utama.id if admin_utama else None,
        ))
        jumlah_berita += 1

    # ---- Event demo (published, is_demo=True) ---------------------------
    for judul, deskripsi, offset, durasi, lokasi in DEMO_EVENTS:
        mulai = hari_ini + timedelta(days=offset)
        db.add(EventItem(
            judul=judul,
            deskripsi=deskripsi,
            tanggal_mulai=mulai,
            tanggal_selesai=mulai + timedelta(days=durasi - 1) if durasi > 1 else None,
            lokasi=lokasi,
            status="published",
            is_demo=True,
            created_by=admin_utama.id if admin_utama else None,
        ))
        jumlah_event += 1

    db.commit()
    return {
        "ok": True,
        "ringkasan": {
            "admin": len(ADMINS),
            "konselor": len(KONSELOR),
            "registrations": jumlah_reg,
            "dass21": jumlah_dass,
            "jadwal": jumlah_jadwal,
            "laporan": jumlah_laporan,
            "rekomendasi_tindak_lanjut": jumlah_rekomendasi,
            "berita": jumlah_berita,
            "event": jumlah_event,
        },
        "akun": akun,
    }


def hapus_data_demo(db: Session) -> dict:
    """Hapus seluruh data demo (registrasi DEMO-*, akun @demo.upabk.id, petugas demo,
    berita/event demo)."""
    regs = db.query(Registration).filter(Registration.nim.like(f"{DEMO_NIM_PREFIX}%")).all()
    reg_ids = [r.id for r in regs]
    jumlah_reg = len(reg_ids)

    if reg_ids:
        sched_ids = [
            s.id for s in db.query(Schedule.id).filter(Schedule.registration_id.in_(reg_ids))
        ]
        if sched_ids:
            db.query(ScheduleReminder).filter(
                ScheduleReminder.schedule_id.in_(sched_ids)
            ).delete(synchronize_session=False)
        # Rekomendasi tindak lanjut tidak ikut cascade dari registration.
        db.query(FollowupRecommendation).filter(
            FollowupRecommendation.registration_id.in_(reg_ids)
        ).delete(synchronize_session=False)
        # Sisanya (dass21, followup, schedules, laporan+revisi, percakapan)
        # ter-cascade dari Registration.
        for reg in regs:
            db.delete(reg)

    users_demo = db.query(User).filter(User.email.like(f"%{DEMO_EMAIL_DOMAIN}")).all()
    jumlah_akun = len(users_demo)
    petugas_demo = db.query(Petugas).filter(
        Petugas.email.like(f"%{DEMO_EMAIL_DOMAIN}")
    ).all()
    for p in petugas_demo:
        db.delete(p)

    berita_demo = db.query(BeritaItem).filter(BeritaItem.is_demo.is_(True)).all()
    jumlah_berita = len(berita_demo)
    for b in berita_demo:
        db.delete(b)
    event_demo = db.query(EventItem).filter(EventItem.is_demo.is_(True)).all()
    jumlah_event = len(event_demo)
    for e in event_demo:
        db.delete(e)

    from ..routers.deps import lepas_referensi_user

    for u in users_demo:
        lepas_referensi_user(db, u.id)
        db.delete(u)

    db.commit()
    return {
        "ok": True,
        "ringkasan": {
            "registrations_dihapus": jumlah_reg,
            "akun_dihapus": jumlah_akun,
            "petugas_dihapus": len(petugas_demo),
            "berita_dihapus": jumlah_berita,
            "event_dihapus": jumlah_event,
        },
    }
