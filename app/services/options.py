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

# Rentang waktu layanan/presensi UPA BK (WIB) - dipakai pilihan preferensi,
# validasi jam sesi penjadwalan, dan tampilan jam operasional beranda.
JAM_LAYANAN_AWAL = "08:00"
JAM_LAYANAN_AKHIR = "16:00"

WAKTU = [
    "Pagi (08.00-11.00)",
    "Siang (11.00-14.00)",
    "Sore (14.00-16.00)",
]

# ---- Fakultas Universitas Trunojoyo Madura (kode baku + nama lengkap) ----
# Sesuai keterangan UPA BK (2026): UTM punya 8 fakultas. Fakultas Kedokteran
# ditulis FK (bukan FKIK), dan tidak ada Fakultas Ilmu Pemerintahan. Penulisan
# dipakai seragam di statistik & grafik: FKIS (bukan FKis) dan FISIB (bukan FISIP).
FAKULTAS_NAMA = [
    ("FH", "Fakultas Hukum"),
    ("FEB", "Fakultas Ekonomi dan Bisnis"),
    ("FP", "Fakultas Pertanian"),
    ("FT", "Fakultas Teknik"),
    ("FISIB", "Fakultas Ilmu Sosial dan Ilmu Budaya"),
    ("FKIP", "Fakultas Keguruan dan Ilmu Pendidikan"),
    ("FKIS", "Fakultas Keislaman"),
    ("FK", "Fakultas Kedokteran"),
]

FAKULTAS = [kode for kode, _nama in FAKULTAS_NAMA]

# Variasi tulisan lama/tidak baku -> kode baku (untuk pengelompokan statistik).
FAKULTAS_ALIASES = {
    "FISIP": "FISIB",
    "FISIP-UTM": "FISIB",
    "FAKULTAS ILMU SOSIAL DAN ILMU BUDAYA": "FISIB",
    "FAKULTAS ILMU SOSIAL DAN ILMU BUDAYA (FISIB)": "FISIB",
    "FAKULTAS ILMU SOSIAL": "FISIB",
    "ILMU SOSIAL DAN ILMU BUDAYA": "FISIB",
    "FKIS": "FKIS",
    "FKIS UTM": "FKIS",
    "FKIS-UTM": "FKIS",
    "FAKULTAS KEISLAMAN": "FKIS",
    "FAKULTAS ILMU KEISLAMAN": "FKIS",
    # Data lama memakai FKIK; kode baku kini FK (Fakultas Kedokteran).
    "FK": "FK",
    "FK UTM": "FK",
    "FKIK": "FK",
    "FKIK-UTM": "FK",
    "FAKULTAS KEDOKTERAN DAN ILMU KESEHATAN": "FK",
    "FAKULTAS KEDOKTERAN DAN ILMU KESEHATAN (FKIK)": "FK",
    "FAKULTAS KEDOKTERAN DAN ILMU KESEHATAN (FK)": "FK",
    "FAKULTAS KEDOKTERAN": "FK",
    "FAKULTAS KESEHATAN": "FK",
    "FAKULTAS HUKUM": "FH",
    "FAKULTAS EKONOMI DAN BISNIS": "FEB",
    "FAKULTAS EKONOMI": "FEB",
    "FAKULTAS PERTANIAN": "FP",
    "FAKULTAS TEKNIK": "FT",
    "FAKULTAS KEGURUAN DAN ILMU PENDIDIKAN": "FKIP",
}


def normalisasi_fakultas(nama: str | None) -> str | None:
    """Samakan tulisan fakultas menjadi kode baku (FISIB, FKIS, FT, ...).

    Tulisan yang tidak dikenali dikembalikan apa adanya (sudah dirapikan)
    agar data unit kerja khusus (mis. biro) tidak hilang.
    """
    if not nama or not str(nama).strip():
        return None
    teks = str(nama).strip()
    kunci = " ".join(teks.upper().replace(".", " ").replace("-", "-").split())
    if kunci in FAKULTAS:
        return kunci
    if kunci in FAKULTAS_ALIASES:
        return FAKULTAS_ALIASES[kunci]
    # pencarian longgar: kata kunci di dalam teks (mis. "Mahasiswa FISIP 2024")
    for alias, kode in FAKULTAS_ALIASES.items():
        if alias in kunci:
            return kode
    for kode, nama_lengkap in FAKULTAS_NAMA:
        if nama_lengkap.upper() in kunci:
            return kode
    return teks

STATUS_PENGGUNA = ["mahasiswa", "dosen", "umum"]

# Opsi fakultas untuk form pendaftaran: [{kode, nama}] terurut kode baku.
FAKULTAS_OPSI = [{"kode": kode, "nama": nama} for kode, nama in FAKULTAS_NAMA]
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
