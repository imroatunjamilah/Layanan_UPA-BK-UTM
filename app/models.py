"""Model database UPA BK UTM.

Tabel:
  users, petugas, registrations, dass21_responses, conversations, messages,
  followups, schedules, schedule_reminders,
  counseling_reports, counseling_report_revisions, followup_recommendations,
  site_settings, events, berita, audit_logs, media_assets,
  struktur_organisasi, grafik_data

Kolom waktu disimpan sebagai UTC naive; serialisasi API menambahkan penanda 'Z'
(lihat app.utils.iso_utc) sehingga klien bisa menampilkannya di zona waktu lokal
(mis. WIB).
"""
from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base
from .utils import utcnow


class User(Base):
    """Akun pengguna internal (admin/pengelola konten/konselor). Mahasiswa TIDAK memiliki akun.

    Role (RBAC):
    - admin           : Super Admin - seluruh akses sistem.
    - pengelola_konten: hanya Pengaturan Beranda & Event.
    - konselor        : dashboard konselor + klien yang ditugaskan kepadanya.

    Kelola akses login:
    - is_active        : akun dinonaktifkan langsung tidak bisa login (sesi pun hangus).
    - masa_aktif_akhir : batas tanggal (inklusif) akun boleh dipakai; NULL = selamanya.
    - Profil (nama_lengkap, nim, fakultas) wajib diisi saat akun dibuat dari dashboard.
    - Kolom otp_* memegang kode reset kata sandi (hash SHA-256, TIDAK pernah plain).
    """

    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    username = Column(String(64), nullable=False, unique=True, index=True)
    password_hash = Column(String(256), nullable=False)  # PBKDF2-SHA256, tidak pernah plain text
    role = Column(String(20), nullable=False, default="admin", index=True)
    nama_lengkap = Column(String(120), nullable=True)
    nim = Column(String(30), nullable=True)
    fakultas = Column(String(120), nullable=True)
    email = Column(String(120), nullable=True, index=True)  # untuk login alternatif & OTP email
    no_whatsapp = Column(String(30), nullable=True)  # format 62..., tujuan OTP reset sandi
    is_active = Column(Boolean, nullable=False, default=True)
    masa_aktif_akhir = Column(Date, nullable=True)  # tanggal terakhir akun berlaku (inklusif)
    # Kode reset kata sandi sementara (disimpan sebagai hash, kedaluwarsa otomatis).
    otp_hash = Column(String(128), nullable=True)
    otp_expires_at = Column(DateTime, nullable=True)
    otp_attempts = Column(Integer, nullable=False, default=0)
    otp_sent_at = Column(DateTime, nullable=True)  # untuk batas jeda kirim ulang kode
    created_at = Column(DateTime, nullable=False, default=utcnow)


class Petugas(Base):
    """Daftar petugas/konselor penangani yang dikelola admin.

    Dua pemakaian:
    1. Direktori nama staf tanpa akun (penanggung jawab kasus) - perilaku lama.
    2. Akun konselor: baris ini TERHUBUNG ke User ber-role 'konselor' lewat
       user_id, sehingga konselor dapat login dan melihat penugasannya sendiri.
    """

    __tablename__ = "petugas"

    id = Column(Integer, primary_key=True)
    nama = Column(String(120), nullable=False)
    peran = Column(String(50), nullable=False, default="Konselor")
    kontak = Column(String(120), nullable=True)
    email = Column(String(120), nullable=True)
    telepon = Column(String(30), nullable=True)
    unit_penugasan = Column(String(120), nullable=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=True, unique=True, index=True)
    aktif = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    akun = relationship("User")


class Registration(Base):
    """Pendaftaran layanan konseling oleh pengguna layanan (mahasiswa/dosen/umum).

    Kolom lama (nim, kontak) tetap dipakai agar data historis tidak hilang:
    - nim    : NIM (mahasiswa) atau NIP (dosen) atau identitas umum.
    - kontak : nomor WhatsApp utama (dinormalisasi 62...).
    Kolom baru memperkaya profil sesuai status pengguna.
    """

    __tablename__ = "registrations"

    id = Column(Integer, primary_key=True)
    nama = Column(String(120), nullable=False)
    nim = Column(String(30), nullable=False, index=True)
    kontak = Column(String(120), nullable=False)
    # ---- profil v2 ----
    status_pengguna = Column(String(20), nullable=False, default="mahasiswa", index=True)  # mahasiswa | dosen | umum
    nip = Column(String(30), nullable=True, index=True)
    fakultas = Column(String(120), nullable=True, index=True)
    program_studi = Column(String(120), nullable=True)
    identitas_lain = Column(String(120), nullable=True)  # identitas utk status "umum"
    jenis_kelamin = Column(String(20), nullable=True)    # Laki-laki | Perempuan | tidak diketahui
    no_whatsapp = Column(String(30), nullable=True)      # 62...
    no_telepon_darurat = Column(String(30), nullable=True)  # 62... wajib beda dgn WhatsApp
    # -------------------
    jenis_layanan = Column(String(50), nullable=False, index=True)
    # Preferensi tanggal/waktu: HANYA preferensi awal, bukan jadwal terkonfirmasi.
    preferensi_hari = Column(String(20), nullable=False)
    preferensi_waktu = Column(String(20), nullable=False)
    keluhan = Column(Text, nullable=True)  # opsional, digambar ulang mahasiswa sendiri
    consent_status = Column(String(20), nullable=False)  # "disetujui"
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)

    dass21 = relationship(
        "Dass21Response", back_populates="registration",
        cascade="all, delete-orphan", uselist=False,
    )
    conversations = relationship(
        "Conversation", back_populates="registration", cascade="all, delete-orphan",
    )
    followup = relationship(
        "Followup", back_populates="registration",
        cascade="all, delete-orphan", uselist=False,
    )
    schedules = relationship(
        "Schedule", back_populates="registration",
        cascade="all, delete-orphan", order_by="Schedule.tanggal",
    )
    reports = relationship(
        "CounselingReport", back_populates="registration",
        cascade="all, delete-orphan", order_by="CounselingReport.id",
    )


class Dass21Response(Base):
    """Jawaban & hasil skrining DASS-21 (21 item, skala 0-3).

    Skor TIDAK PERNAH dikirim ke mahasiswa; hanya ditampilkan kepada admin.
    """

    __tablename__ = "dass21_responses"
    __table_args__ = (UniqueConstraint("registration_id", name="uq_dass21_registration"),)

    id = Column(Integer, primary_key=True)
    registration_id = Column(
        Integer, ForeignKey("registrations.id"), nullable=False, index=True
    )
    jawaban_1 = Column(Integer, nullable=False)
    jawaban_2 = Column(Integer, nullable=False)
    jawaban_3 = Column(Integer, nullable=False)
    jawaban_4 = Column(Integer, nullable=False)
    jawaban_5 = Column(Integer, nullable=False)
    jawaban_6 = Column(Integer, nullable=False)
    jawaban_7 = Column(Integer, nullable=False)
    jawaban_8 = Column(Integer, nullable=False)
    jawaban_9 = Column(Integer, nullable=False)
    jawaban_10 = Column(Integer, nullable=False)
    jawaban_11 = Column(Integer, nullable=False)
    jawaban_12 = Column(Integer, nullable=False)
    jawaban_13 = Column(Integer, nullable=False)
    jawaban_14 = Column(Integer, nullable=False)
    jawaban_15 = Column(Integer, nullable=False)
    jawaban_16 = Column(Integer, nullable=False)
    jawaban_17 = Column(Integer, nullable=False)
    jawaban_18 = Column(Integer, nullable=False)
    jawaban_19 = Column(Integer, nullable=False)
    jawaban_20 = Column(Integer, nullable=False)
    jawaban_21 = Column(Integer, nullable=False)
    skor_depresi = Column(Integer, nullable=False)
    skor_kecemasan = Column(Integer, nullable=False)
    skor_stres = Column(Integer, nullable=False)
    scoring_version = Column(String(20), nullable=False)  # versi algoritma penilaian
    submitted_at = Column(DateTime, nullable=False, default=utcnow, index=True)

    registration = relationship("Registration", back_populates="dass21")


class Conversation(Base):
    """Sesi percakapan mahasiswa dengan chatbot (satu registration dapat punya >1 sesi)."""

    __tablename__ = "conversations"

    id = Column(Integer, primary_key=True)
    registration_id = Column(
        Integer, ForeignKey("registrations.id"), nullable=False, index=True
    )
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    registration = relationship("Registration", back_populates="conversations")
    messages = relationship(
        "Message", back_populates="conversation",
        cascade="all, delete-orphan", order_by="Message.created_at",
    )


class Message(Base):
    """Satu pesan dalam percakapan.

    sender: "mahasiswa" | "bot" | "sistem"
      - mahasiswa : pesan dari mahasiswa
      - bot       : balasan asisten/chatbot
      - sistem    : catatan audit internal (mis. penanda eskalasi krisis),
                    TIDAK dikirim ke mahasiswa, hanya terlihat oleh admin.
    """

    __tablename__ = "messages"

    id = Column(Integer, primary_key=True)
    conversation_id = Column(
        Integer, ForeignKey("conversations.id"), nullable=False, index=True
    )
    sender = Column(String(20), nullable=False)
    message_text = Column(Text, nullable=False)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)

    conversation = relationship("Conversation", back_populates="messages")


class Followup(Base):
    """Status tindak lanjut layanan (satu baris aktif per pendaftaran)."""

    __tablename__ = "followups"
    __table_args__ = (UniqueConstraint("registration_id", name="uq_followup_registration"),)

    id = Column(Integer, primary_key=True)
    registration_id = Column(
        Integer, ForeignKey("registrations.id"), nullable=False, index=True
    )
    # menunggu_ditinjau | sedang_diproses | dijadwalkan | selesai | perlu_ditinjau_segera
    status = Column(String(30), nullable=False, default="menunggu_ditinjau")
    # Override prioritas manual oleh admin (hasil peninjauan): None | "darurat" | "tinggi" | "normal"
    prioritas_override = Column(String(20), nullable=True)
    catatan_petugas = Column(Text, nullable=True)
    assigned_admin_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    # Petugas penangani yang DITETAPKAN admin (beda dengan assigned_admin_id
    # yang otomatis mencatat akun admin terakhir yang memperbarui baris ini).
    petugas_id = Column(Integer, ForeignKey("petugas.id"), nullable=True, index=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    registration = relationship("Registration", back_populates="followup")
    assigned_admin = relationship("User")
    petugas = relationship("Petugas")


class Schedule(Base):
    """Jadwal sesi konseling FINAL yang ditetapkan admin/petugas.

    Berbeda dengan `preferensi_hari`/`preferensi_waktu` pada Registration (hanya
    keinginan awal mahasiswa), baris di sini adalah jadwal terkonfirmasi:
    tanggal + jam + konselor penanggung jawab. Satu kasus dapat memiliki lebih
    dari satu sesi (mis. sesi lanjutan).

    - tanggal   : tanggal sesi menurut WIB (Asia/Jakarta) - bukan turunan timestamp UTC.
    - jam_mulai : "HH:MM" menurut WIB; akhir sesi = jam_mulai + durasi_menit.
    - status    : terjadwal | selesai | dibatalkan | ditunda.
    - created_by: akun admin yang membuat/mengubah jadwal (jejak audit).
    """

    __tablename__ = "schedules"

    id = Column(Integer, primary_key=True)
    registration_id = Column(
        Integer, ForeignKey("registrations.id"), nullable=False, index=True
    )
    petugas_id = Column(Integer, ForeignKey("petugas.id"), nullable=True, index=True)
    tanggal = Column(Date, nullable=False, index=True)
    jam_mulai = Column(String(5), nullable=False)  # format "HH:MM" (WIB)
    durasi_menit = Column(Integer, nullable=False, default=60)
    metode = Column(String(30), nullable=False, default="Tatap Muka")  # Tatap Muka | Online | Lainnya
    lokasi = Column(String(200), nullable=True)  # ruangan atau tautan meeting
    catatan = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="terjadwal", index=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    registration = relationship("Registration", back_populates="schedules")
    petugas = relationship("Petugas")
    creator = relationship("User")


class ScheduleReminder(Base):
    """Catatan pengiriman pengingat sesi konseling (audit + anti-duplikat).

    Satu baris per pengiriman pengingat:
    - jenis   : "h1_hari" (H-1 hari / <= 24 jam sebelum sesi) | "h1_jam"
                (H-1 jam / <= 60 menit sebelum sesi) | "manual" (dikirim admin).
    - channel : "wa" (WhatsApp via gateway) - notifikasi aplikasi (browser)
                tidak dicatat karena hanya hidup di perangkat admin.
    - target  : label penerima ("mahasiswa" | "petugas") + nomor normalized.
    - status  : "terkirim" | "gagal" (keterangan alasan di kolom `keterangan`).

    Prinsip privasi: isi pesan pengingat HANYA jadwal (tanggal, jam, metode,
    lokasi, nama konselor) - TIDAK pernah memuat keluhan, skor, atau obrolan.
    """

    __tablename__ = "schedule_reminders"

    id = Column(Integer, primary_key=True)
    schedule_id = Column(
        Integer, ForeignKey("schedules.id"), nullable=False, index=True
    )
    jenis = Column(String(20), nullable=False, default="manual")  # h1_hari | h1_jam | manual
    channel = Column(String(20), nullable=False, default="wa")    # wa
    target = Column(String(20), nullable=False)                   # mahasiswa | petugas
    nomor_tujuan = Column(String(30), nullable=True)              # 62... (dinormalisasi)
    status = Column(String(20), nullable=False, default="terkirim")  # terkirim | gagal
    keterangan = Column(Text, nullable=True)
    sent_at = Column(DateTime, nullable=False, default=utcnow)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)

    schedule = relationship("Schedule")
    creator = relationship("User")


class CounselingReport(Base):
    """Laporan pelaksanaan konseling yang diisi konselor setelah sesi.

    Alur (revisi v3): konselor menyimpan laporan -> status 'terkirim'.
    Laporan LANGSUNG tersimpan sebagai arsip dan dapat dilihat/unduh admin -
    TIDAK memerlukan persetujuan admin. Admin tidak dapat mengubah isi
    laporan; bila ada kesalahan, konselor merevisi laporannya sendiri dan
    setiap revisi dicatat pada CounselingReportRevision (riwayat tetap ada).

    Status lama (data historis): menunggu_tinjauan | disetujui | perlu_revisi |
    ditolak - tetap dikenali dan ditampilkan sebagai arsip.

    - permasalahan_inti : Personal | Keluarga | Pertemanan | Pasangan/Pacar |
      Akademik | Ekonomi | Lainnya (isi manual pada permasalahan_inti_lain).
    - tindak_lanjut     : "ya" | "tidak". Bila "ya", kolom alasan_*/rekomendasi_*
      serta keputusan requeue wajib terisi (divalidasi di router); usulan
      tindak lanjut otomatis masuk ke FollowupRecommendation untuk diputuskan
      admin lewat menu Persetujuan Tindak Lanjut.
    """

    __tablename__ = "counseling_reports"

    id = Column(Integer, primary_key=True)
    registration_id = Column(
        Integer, ForeignKey("registrations.id"), nullable=False, index=True
    )
    schedule_id = Column(
        Integer, ForeignKey("schedules.id"), nullable=True, index=True
    )
    petugas_id = Column(Integer, ForeignKey("petugas.id"), nullable=True, index=True)  # konselor penulis
    petugas_nama = Column(String(120), nullable=True)  # snapshot nama konselor saat laporan dibuat
    # Snapshot identitas saat laporan dibuat (klien bisa berubah status, dsb.)
    nama_klien = Column(String(120), nullable=False)
    nim_nip = Column(String(30), nullable=True)

    tanggal_pelaksanaan = Column(Date, nullable=False)
    waktu_pelaksanaan = Column(String(5), nullable=False)  # "HH:MM" WIB
    jenis_pelaksanaan = Column(String(20), nullable=False)  # Online | Offline
    unit_penugasan = Column(String(120), nullable=True)

    permasalahan_inti = Column(String(40), nullable=False)
    permasalahan_inti_lain = Column(String(120), nullable=True)  # wajib bila "Lainnya"
    gambaran_permasalahan = Column(Text, nullable=False)
    penanganan_dilakukan = Column(Text, nullable=False)
    saran_diberikan = Column(Text, nullable=False)

    tindak_lanjut = Column(String(10), nullable=False, default="tidak")  # ya | tidak
    alasan_tindak_lanjut = Column(Text, nullable=True)
    rekomendasi_tindak_lanjut = Column(Text, nullable=True)
    klien_masuk_antrean_lagi = Column(Boolean, nullable=True)   # keputusan konselor (bila tindak lanjut)
    konselor_sama = Column(Boolean, nullable=True)              # True=sama, False=usulkan konselor lain
    rekomendasi_ganti_konselor = Column(Boolean, nullable=True)  # turunan: konselor_sama == False
    alasan_ganti_konselor = Column(Text, nullable=True)         # alasan pergantian konselor (jika ada)

    # terkirim (arsip, default revisi v3) + status lama utk data historis
    status = Column(String(30), nullable=False, default="terkirim", index=True)
    catatan_admin = Column(Text, nullable=True)
    tinjau_tindak_lanjut = Column(String(30), nullable=True)  # (legacy) keputusan admin versi lama
    reviewed_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    reviewed_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    registration = relationship("Registration", back_populates="reports")
    schedule = relationship("Schedule")
    petugas = relationship("Petugas")
    reviewer = relationship("User")
    revisions = relationship(
        "CounselingReportRevision", back_populates="report",
        cascade="all, delete-orphan", order_by="CounselingReportRevision.revisi_no",
    )


class CounselingReportRevision(Base):
    """Riwayat revisi laporan konseling.

    Setiap kali konselor merevisi laporannya, isi laporan SEBELUM diubah
    disimpan sebagai snapshot pada baris ini sehingga riwayat perubahan
    tetap terjaga dan tidak ada data lama yang hilang.
    """

    __tablename__ = "counseling_report_revisions"

    id = Column(Integer, primary_key=True)
    report_id = Column(
        Integer, ForeignKey("counseling_reports.id"), nullable=False, index=True
    )
    revisi_no = Column(Integer, nullable=False, default=1)
    # Snapshot isi sebelum revisi diterapkan.
    snapshot = Column(Text, nullable=False)  # JSON berisi kolom laporan versi lama
    keterangan = Column(Text, nullable=True)  # catatan singkat konselor tentang revisi
    editor_user_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    editor_nama = Column(String(120), nullable=True)  # snapshot nama konselor penyunting
    created_at = Column(DateTime, nullable=False, default=utcnow)

    report = relationship("CounselingReport", back_populates="revisions")
    editor = relationship("User")


class FollowupRecommendation(Base):
    """Usulan tindak lanjut dari konselor - KEPUTUSANNYA DI TANGAN ADMIN.

    Terpisah dari laporan evaluasi (laporan tidak perlu persetujuan admin).
    Dibuat otomatis saat konselor mengirim laporan dengan tindak_lanjut=ya.

    Status:
    - menunggu_keputusan        : baru dikirim konselor.
    - disetujui                 : admin menyetujui tindak lanjut.
    - ditolak                   : admin menolak (dengan catatan).
    - selesai_ditindaklanjuti   : tindak lanjut yang disetujui sudah dieksekusi.
    """

    __tablename__ = "followup_recommendations"

    id = Column(Integer, primary_key=True)
    registration_id = Column(
        Integer, ForeignKey("registrations.id"), nullable=False, index=True
    )
    report_id = Column(
        Integer, ForeignKey("counseling_reports.id"), nullable=True, index=True
    )
    petugas_id = Column(Integer, ForeignKey("petugas.id"), nullable=True, index=True)  # konselor pengusul
    petugas_nama = Column(String(120), nullable=True)

    # Usulan konselor.
    alasan_tindak_lanjut = Column(Text, nullable=False)
    rekomendasi_tindak_lanjut = Column(Text, nullable=False)
    klien_masuk_antrean_lagi = Column(Boolean, nullable=False, default=True)
    konselor_sama = Column(Boolean, nullable=True)
    rekomendasi_ganti_konselor = Column(Boolean, nullable=True)
    alasan_ganti_konselor = Column(Text, nullable=True)

    status = Column(String(30), nullable=False, default="menunggu_keputusan", index=True)

    # Keputusan admin.
    keputusan_catatan = Column(Text, nullable=True)
    konselor_berikutnya_id = Column(Integer, ForeignKey("petugas.id"), nullable=True)
    tanggal_tindak_lanjut = Column(Date, nullable=True)
    jam_tindak_lanjut = Column(String(5), nullable=True)
    masuk_antrean_kembali = Column(Boolean, nullable=True)
    decided_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    decided_at = Column(DateTime, nullable=True)

    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    registration = relationship("Registration")
    report = relationship("CounselingReport")
    petugas = relationship("Petugas", foreign_keys=[petugas_id])
    konselor_berikutnya = relationship("Petugas", foreign_keys=[konselor_berikutnya_id])
    decider = relationship("User")


class SiteSetting(Base):
    """Pengaturan tampilan & konten beranda (key-value, diedit dari dashboard).

    - status: draft (belum tayang) | published (tayang di halaman publik) |
      arsip (disembunyikan dari halaman publik).
    - value       : nilai yang SAAT INI tayang (publik membaca kolom ini).
    - draft_value : nilai draf yang belum diterbitkan (untuk pratinjau).
      Publikasi mempromosikan draft_value -> value sehingga konten tayang
      tidak tertimpa ketika editor menyimpan draf.
    - Nilai disimpan sebagai teks; gambar (logo/banner) menyimpan id MediaAsset.
    """

    __tablename__ = "site_settings"

    key = Column(String(60), primary_key=True)
    value = Column(Text, nullable=True)
    draft_value = Column(Text, nullable=True)
    status = Column(String(20), nullable=False, default="published")  # draft | published | arsip
    updated_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class StrukturOrganisasi(Base):
    """Anggota struktur kepengurusan UPA BK yang tampil di beranda.

    Dikelola dari dashboard admin (Konten Website -> Kepengurusan):
    - level menentukan tingkat bertingkat (1 = pimpinan tertinggi, dst.)
      sehingga beranda menampilkan struktur bertingkat atas ke bawah;
    - urutan menentukan tata letak (urutan kartu) di dalam satu tingkat;
    - aktif=False menyembunyikan anggota tanpa menghapus data;
    - foto opsional mengacu MediaAsset (byte gambar di database).
    """

    __tablename__ = "struktur_organisasi"

    id = Column(Integer, primary_key=True)
    nama = Column(String(120), nullable=False)
    jabatan = Column(String(120), nullable=False)
    unit = Column(String(120), nullable=True)  # bidang/unit (opsional)
    level = Column(Integer, nullable=False, default=1, index=True)  # 1 = paling atas
    foto_media_id = Column(Integer, ForeignKey("media_assets.id"), nullable=True)
    urutan = Column(Integer, nullable=False, default=0, index=True)
    aktif = Column(Boolean, nullable=False, default=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    foto = relationship("MediaAsset")


class GrafikData(Base):
    """Titik data grafik statistik layanan yang tampil di beranda.

    Contoh: label "2025" nilai 120. Baris baru yang ditambahkan admin
    otomatis ikut tampil pada grafik (urutan bisa diatur manual).
    """

    __tablename__ = "grafik_data"

    id = Column(Integer, primary_key=True)
    label = Column(String(60), nullable=False)  # mis. "2025"
    nilai = Column(Integer, nullable=False, default=0)
    keterangan = Column(String(200), nullable=True)
    urutan = Column(Integer, nullable=False, default=0, index=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)


class EventItem(Base):
    """Event/kegiatan UPA BK yang tampil di beranda (draft -> published -> arsip)."""

    __tablename__ = "events"

    id = Column(Integer, primary_key=True)
    judul = Column(String(160), nullable=False)
    deskripsi = Column(Text, nullable=True)
    tanggal_mulai = Column(Date, nullable=False, index=True)
    tanggal_selesai = Column(Date, nullable=True)  # NULL = kegiatan satu hari
    lokasi = Column(String(160), nullable=True)
    media_id = Column(Integer, ForeignKey("media_assets.id"), nullable=True)  # gambar kegiatan
    is_demo = Column(Boolean, nullable=False, default=False, index=True)  # penanda data demo
    # draft | published | arsip
    status = Column(String(20), nullable=False, default="draft", index=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    gambar = relationship("MediaAsset")


class BeritaItem(Base):
    """Berita/artikel UPA BK yang tampil di beranda publik (CMS).

    Status: draft (belum tayang) | published (tayang) | arsip (disembunyikan).
    Gambar berita menyimpan id MediaAsset (byte gambar di database).
    """

    __tablename__ = "berita"

    id = Column(Integer, primary_key=True)
    judul = Column(String(180), nullable=False)
    isi = Column(Text, nullable=False)
    media_id = Column(Integer, ForeignKey("media_assets.id"), nullable=True)
    tanggal_publikasi = Column(Date, nullable=True, index=True)  # tampil di kartu berita
    is_demo = Column(Boolean, nullable=False, default=False, index=True)  # penanda data demo
    # draft | published | arsip
    status = Column(String(20), nullable=False, default="draft", index=True)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
    updated_at = Column(DateTime, nullable=False, default=utcnow, onupdate=utcnow)

    gambar = relationship("MediaAsset")


class AuditLog(Base):
    """Jejak audit aktivitas admin/konselor (tanpa isi data sensitif).

    - action: kode tindakan, mis. LOGIN, BUAT_JADWAL, EKSPOR_DATA, TINJAU_LAPORAN.
    - target: objek tindakan, mis. "registration:12", "petugas:3".
    - detail: keterangan singkat non-sensitif; TIDAK pernah memuat keluhan/pesan/sandi.
    """

    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True)
    actor_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    actor_username = Column(String(64), nullable=False)
    actor_role = Column(String(20), nullable=False)
    action = Column(String(40), nullable=False, index=True)
    target = Column(String(80), nullable=True)
    detail = Column(String(300), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow, index=True)

    actor = relationship("User")


class MediaAsset(Base):
    """Gambar yang diunggah admin (logo, banner, foto event).

    Byte gambar disimpan di database (bukan berkas di disk) agar aman pada
    hosting tanpa penyimpanan persisten; dilayani via /api/media/{id}.
    """

    __tablename__ = "media_assets"

    id = Column(Integer, primary_key=True)
    nama = Column(String(160), nullable=False)
    mime = Column(String(60), nullable=False)  # image/png | image/jpeg | ...
    ukuran = Column(Integer, nullable=False, default=0)
    data = Column(LargeBinary, nullable=False)
    uploaded_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime, nullable=False, default=utcnow)
