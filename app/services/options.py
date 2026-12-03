"""Opsi pilihan yang dipakai form pendaftaran (sumber tunggal untuk API & frontend).

JENIS_LAYANAN          : 3 layanan resmi sesuai spesifikasi revisi (dropdown form baru).
JENIS_LAYANAN_TERSEDIA : gabungan dengan nilai lama agar data historis tetap valid
                         dan pendaftaran lama tidak "putus" saat difilter.
"""

JENIS_LAYANAN = [
    "Konseling Individu",
    "Konseling Kelompok",
    "Edukasi Kesehatan Mental",
]

JENIS_LAYANAN_TERSEDIA = JENIS_LAYANAN + [
    "Konsultasi Karier",  # nilai lama (data historis)
]

HARI = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat"]

WAKTU = [
    "Pagi (08.00-11.00)",
    "Siang (11.00-14.00)",
    "Sore (14.00-17.00)",
]

STATUS_PENGGUNA = ["mahasiswa", "dosen", "umum"]
JENIS_KELAMIN = ["Laki-laki", "Perempuan"]

PERMASALAHAN_INTI = [
    "Personal",
    "Keluarga",
    "Pertemanan",
    "Pasangan/Pacar",
    "Akademik",
    "Ekonomi",
    "Lainnya",
]

JENIS_PELAKSANAAN = ["Online", "Offline"]
