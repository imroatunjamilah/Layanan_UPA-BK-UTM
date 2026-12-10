"""Daftar 21 pernyataan DASS-21 versi Bahasa Indonesia (form resmi UPA BK).

Redaksi mengikuti form skrining resmi yang dipakai UPA BK UTM (permintaan
pemilik layanan, 2026): urutan nomor 1-21 sama dengan form tercetak sehingga
admin dapat membandingkan langsung. Pernyataan 18 diberi penjelas singkat
dalam tanda kurung agar mudah dipahami responden tanpa mengubah makna.
Skala jawaban dan metode penilaian TIDAK berubah.
"""

INTRO_DASS21 = (
    "Pernyataan berikut berkaitan dengan cara Anda merasa dan berperilaku "
    "selama 7 hari terakhir. Tidak ada jawaban benar atau salah. Pilihlah "
    "jawaban yang paling menggambarkan kondisi Anda. Jawaban Anda bersifat "
    "rahasia: hasilnya hanya dapat diakses oleh petugas UPA BK dan tidak "
    "ditampilkan kepada mahasiswa."
)

# (nomor, subskala, teks)
QUESTIONS: list[tuple[int, str, str]] = [
    (1, "stres", "Saya merasa bahwa diri saya menjadi marah karena hal-hal sepele."),
    (2, "kecemasan", "Saya merasa mulut saya sering kering."),
    (3, "depresi", "Saya sama sekali tidak dapat merasakan perasaan positif."),
    (4, "kecemasan", "Saya mengalami kesulitan bernapas (misalnya sering terengah-engah atau sesak padahal tidak melakukan aktivitas fisik sebelumnya)."),
    (5, "depresi", "Saya sepertinya tidak kuat lagi untuk melakukan suatu kegiatan."),
    (6, "stres", "Saya cenderung bereaksi berlebihan terhadap suatu situasi."),
    (7, "kecemasan", "Saya merasa gemetar (misalnya pada tangan)."),
    (8, "stres", "Saya merasa telah menghabiskan banyak energi di saat merasa cemas."),
    (9, "kecemasan", "Saya merasa khawatir dengan situasi di mana saya mungkin menjadi panik dan mempermalukan diri sendiri."),
    (10, "depresi", "Saya merasa tidak ada hal yang dapat diharapkan di masa depan."),
    (11, "stres", "Saya merasa gelisah."),
    (12, "stres", "Saya merasa sulit untuk bersantai."),
    (13, "depresi", "Saya merasa sedih dan tertekan."),
    (14, "stres", "Saya sulit bersabar saat menghadapi gangguan terhadap hal yang sedang saya lakukan."),
    (15, "kecemasan", "Saya merasa hampir panik."),
    (16, "depresi", "Saya tidak merasa antusias dalam hal apa pun."),
    (17, "depresi", "Saya merasa tidak berharga sebagai seorang manusia."),
    (18, "stres", "Saya merasa mudah tersinggung (gampang merasa kesal atau tersakiti karena ucapan atau sikap orang lain)."),
    (19, "kecemasan", "Saya menyadari perubahan detak jantung walaupun tidak melakukan aktivitas fisik (misalnya detak jantung terasa cepat atau berdebar)."),
    (20, "kecemasan", "Saya merasa takut tanpa alasan yang jelas."),
    (21, "depresi", "Saya merasa hidup ini tidak bermanfaat."),
]

# Opsi jawaban standar DASS-21 (frekuensi dalam 7 hari terakhir)
ANSWER_OPTIONS = [
    {"nilai": 0, "label": "Tidak sama sekali"},
    {"nilai": 1, "label": "Sedikit, atau sesekali"},
    {"nilai": 2, "label": "Sedang, atau sering"},
    {"nilai": 3, "label": "Sangat cocok, atau hampir selalu"},
]
