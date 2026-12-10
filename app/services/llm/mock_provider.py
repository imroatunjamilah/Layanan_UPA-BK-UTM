"""Penyedia LLM simulasi (mock) - offline, tanpa biaya, deterministik-per-intent.

Digunakan:
- saat LLM_PROVIDER=mock (default pengembangan),
- sebagai fallback otomatis bila penyedia eksternal tidak tersedia/dinonaktifkan.

Balasan bersifat simulasi pendukung awal yang empatik - BUKAN produksi klinis.
Mendukung dua mode: obrolan mahasiswa dan ANALISIS KASUS (JSON terstruktur).
"""
import json

from .base import LLMProvider

_GREETING_KW = ("halo", "hai", "selamat", "assalam", "permisi", "pagi", "siang", "sore")
_SAD_KW = ("sedih", "murung", "menangis", "nangis", "hampa", "tidak berharga", "putus asa")
_ANXIOUS_KW = ("cemas", "khawatir", "takut", "panik", "gelisah", "overthinking", "berdebar")
_ACADEMIC_KW = ("tugas", "skripsi", "ujian", "nilai", "kuliah", "dosen", "uts", "uas",
                "praktikum", "bimbingan", "deadline", "tenggat")
_LONELY_KW = ("kesepian", "sepi", "sendiri", "tidak punya teman", "gak punya teman",
              "nggak punya teman", "ditinggal")
_ANGRY_KW = ("marah", "kesal", "jengkel", "bete", "emosi", "geram", "tersinggung")
_FAMILY_KW = ("keluarga", "orangtua", "orang tua", "ibu", "ayah", "bapak", "mamah", "papah",
              "adik", "kakak", "enek", "bullying keluarga")
_FRIEND_KW = ("pertemanan", "teman dekat", "teman kampus", "sahabat", "geng", "dibully",
              "di-bully", "bullying", "dibully teman", "dikeluarkan")
_PARTNER_KW = ("pacar", "pasangan", "gebetan", "putus", "diputus", "jadian", "selingkuh")
_BODY_KW = ("tidur", "insomnia", "nafsu makan", "makan", "sakit", "lelah", "capek",
            "pening", "pusing", "badan lemas")
_ENERGY_KW = ("malas", "tidak semangat", "ga semangat", "gak semangat", "bosan", "burnout",
              "lelah sekali", "berat sekali", "menyerah", "bingung mau", "tidak tahu harus")
_MONEY_KW = ("uang", "biaya", "ekonomi", "kerja sambilan", "beasiswa", "orang tua sulit")
_THANKS_KW = ("terima kasih", "makasih", "thanks", "thank you")

_DEFAULT_REPLIES = [
    "Saya mendengarkan dengan saksama. Boleh ceritakan bagian yang paling terasa berat belakangan ini?",
    "Terima kasih sudah mau bercerita di sini. Bagaimana hal ini memengaruhi hari-hari Anda, misalnya tidur, kuliah, atau makan?",
    "Saya coba memahami situasi Anda. Kalau diibaratkan skala 1-10, seberapa berat beban yang Anda rasakan hari ini, dan apa yang paling menyumbangnya?",
    "Hmm, terdengar seperti ada banyak hal yang Anda pikirkan. Sejak kapan situasi ini mulai terasa seperti sekarang?",
    "Saya mendengarkan. Apa yang biasanya Anda lakukan saat perasaan seperti ini datang, dan apakah itu membantu?",
    "Terima kasih sudah terus bercerita. Dari semua yang Anda sampaikan, mana yang paling ingin Anda atasi terlebih dahulu?",
]

_TERKAIT_REPLIES = {
    "sad": (
        _SAD_KW,
        [
            "Terima kasih sudah mau terbuka tentang perasaan sedih ini. Menahan perasaan seperti itu tidak mudah. Kapan mulai terasa berat, dan apa yang biasanya muncul saat perasaan itu datang?",
            "Perasaan yang Anda ceritakan terasa menyakitkan, dan Anda berani menyampaikannya di sini - itu langkah yang berarti. Boleh ceritakan apa yang baru-baru ini terjadi dalam hidup Anda?",
            "Kesedihan seperti itu tidak perlu Anda hadapi sendirian. Selain perasaan sedih, apa lagi yang berubah dari rutinitas Anda belakangan ini?",
        ],
    ),
    "anxious": (
        _ANXIOUS_KW,
        [
            "Kecemasan seperti itu bisa benar-benar melelahkan. Saat muncul, bagaimana biasanya tubuh Anda merespons? Coba tarik napas perlahan (hitung 4), tahan (4), hembuskan (6), lalu ceritakan lagi apa yang ada di pikiran Anda.",
            "Terdengar seperti pikiran Anda terus berjalan dan sulit dihentikan. Boleh ceritakan, situasi seperti apa yang paling sering memicunya belakangan ini?",
            "Rasa cemas yang datang berulang memang melelahkan. Apakah ada situasi tertentu yang membuatnya memburuk, misalnya saat menghadapi tugas atau bertemu banyak orang?",
        ],
    ),
    "academic": (
        _ACADEMIC_KW,
        [
            "Beban akademik memang bisa terasa menumpuk dan menguras energi. Apa yang paling menekan saat ini: volumenya, ekspektasinya, atau rasa takut akan hasilnya? Kita bisa uraikan perlahan, satu per satu.",
            "Terdengar seperti tuntutan kuliah sedang mengambil banyak ruang di kepala Anda. Bagaimana pola tidur dan istirahat Anda akhir-akhir ini selama menghadapi semua itu?",
            "Tekanan akademik itu nyata. Kalau kita bedah sedikit, tugas atau ujian mana yang paling membuat Anda khawatir saat ini?",
        ],
    ),
    "lonely": (
        _LONELY_KW,
        [
            "Rasa kesepian itu nyata dan menyakitkan, dan mengakuinya butuh keberanian. Bagaimana hubungan Anda dengan orang-orang di sekitar Anda akhir-akhir ini?",
            "Terdengar seperti Anda merasa tidak punya tempat untuk bercerita. Di sini Anda bisa bercerita. Apa yang paling ingin Anda dapatkan dari orang-orang di sekitar Anda saat ini?",
            "Kesepian bisa terasa berat meskipun Anda dikelilingi banyak orang. Kapan terakhir kali Anda merasa benar-benar terhubung dengan seseorang?",
        ],
    ),
    "angry": (
        _ANGRY_KW,
        [
            "Kemarahan sering menjadi tanda bahwa ada hal penting yang terluka atau terlanggar. Apa yang memicunya, dan bagaimana biasanya Anda menghadapinya?",
            "Saya bisa mendengar kelelahan di balik emosi itu. Sebelum ini membesar, boleh ceritakan kejadian terakhir yang paling membuat Anda kesal?",
            "Emosi seperti itu sah untuk dirasakan. Setelah kemarahan muncul, biasanya apa yang Anda rasakan setelahnya?",
        ],
    ),
    "family": (
        _FAMILY_KW,
        [
            "Hubungan keluarga sering menyentuh sisi paling dalam dari diri kita. Boleh ceritakan bagaimana keadaan keluarga Anda belakangan ini?",
            "Terima kasih sudah cerita tentang keluarga. Apa yang paling ingin berubah dari situasi di rumah atau dengan keluarga Anda?",
            "Beban dari keluarga terasa berat karena jarang bisa dihindari. Bagaimana Anda biasanya menghadapi situasi seperti itu?",
        ],
    ),
    "friend": (
        _FRIEND_KW,
        [
            "Masalah dengan teman bisa sangat memengaruhi hari-hari kuliah. Boleh ceritakan apa yang terjadi antara Anda dan mereka?",
            "Terdengar seperti kepercayaan Anda sedang teruji di lingkaran pertemanan. Bagaimana Anda merasa setelah kejadian itu?",
            "Pertemanan yang berubah tiba-tiba memang menyakitkan. Apa yang paling Anda butuhkan saat ini: didengarkan, atau bantuan memikirkan langkah selanjutnya?",
        ],
    ),
    "partner": (
        _PARTNER_KW,
        [
            "Hubungan dengan pasangan bisa membawa banyak perasaan sekaligus. Boleh ceritakan apa yang sedang terjadi?",
            "Terima kasih sudah mau berbagi tentang hubungan Anda. Bagaimana hubungan ini memengaruhi suasana hati dan aktivitas Anda sehari-hari?",
            "Perasaan setelah kejadian dengan pasangan biasanya butuh waktu untuk dicerna. Apa yang paling sulit Anda terima dari situasinya?",
        ],
    ),
    "body": (
        _BODY_KW,
        [
            "Kondisi tubuh yang berubah seperti itu sering berhubungan dengan beban pikiran. Bagaimana pola tidur dan makan Anda sehari-hari belakangan ini?",
            "Terima kasih sudah cerita tentang kondisi fisik Anda. Kapan keluhan ini mulai terasa, dan apakah muncul bersamaan dengan situasi tertentu?",
            "Tubuh yang lelah dan pikiran yang penuh saling memengaruhi. Apa yang biasanya Anda lakukan untuk pulih, dan apakah itu cukup membantu?",
        ],
    ),
    "energy": (
        _ENERGY_KW,
        [
            "Rasa kehilangan semangat itu nyata, dan itu bukan karena Anda malas. Sejak kapan hal-hal mulai terasa berat seperti sekarang?",
            "Terdengar seperti energi Anda sedang benar-benar terkuras. Hal kecil apa yang masih bisa Anda lakukan untuk diri sendiri hari ini?",
            "Perasaan menyerah bisa menjadi tanda bahwa Anda sudah menahan terlalu lama. Boleh ceritakan apa yang paling menguras Anda belakangan ini?",
        ],
    ),
    "money": (
        _MONEY_KW,
        [
            "Beban biaya dan ekonomi bisa menjadi sumber stres yang nyata. Boleh ceritakan bagaimana situasi keuangan Anda memengaruhi kuliah dan keseharian?",
            "Terima kasih sudah cerita soal ini. Selain soal biaya, apa dampak terbesarnya bagi suasana hati Anda?",
            "Memikirkan kebutuhan hidup sambil kuliah memang melelahkan. Apakah ada yang sudah Anda coba untuk meringankan beban ini?",
        ],
    ),
}

_THANKS_REPLIES = [
    "Sama-sama, saya senang bisa mendengarkan. Ingat, obrolan ini bukan pengganti konseling profesional - petugas UPA BK siap mendampingi lebih lanjut jika Anda menginginkannya. Semoga hari Anda membaik.",
]

_OFFER_MANUSIA = (
    "Terima kasih sudah bercerita selama ini. Apa yang Anda rasakan terdengar berat, dan "
    "saya rasa didampingi langsung oleh konselor UPA BK akan sangat membantu. Mau saya "
    "arahkan cerita Anda ke petugas UPA BK untuk dijadwalkan sesi konseling?"
)


def _contains(text: str, keywords) -> bool:
    return any(kw in text for kw in keywords)


# ---------------------------------------------------------------- analisis kasus
_TEMA_KW = [
    ("tekanan akademik", ("tugas", "skripsi", "ujian", "nilai", "kuliah", "dosen", "deadline", "tenggat", "uts", "uas")),
    ("kecemasan", ("cemas", "khawatir", "takut", "panik", "gelisah", "overthinking")),
    ("kesedihan/mood rendah", ("sedih", "murung", "menangis", "hampa", "putus asa")),
    ("kesepian/hubungan sosial", ("kesepian", "sepi", "sendiri", "ditinggal", "teman")),
    ("kemarahan/regulasi emosi", ("marah", "kesal", "jengkel", "emosi", "geram")),
]


def _mock_case_analysis(system_prompt: str, history: list[dict]) -> str:
    """Analisis deterministik dari payload JSON (tanpa jaringan, tanpa biaya)."""
    payload = {}
    for msg in reversed(history):
        if msg.get("sender") == "mahasiswa":
            try:
                payload = json.loads(msg.get("text") or "{}")
            except (json.JSONDecodeError, ValueError):
                payload = {}
            break

    gabungan = " ".join([
        str(payload.get("keluhan") or ""),
        " ".join(c.get("teks", "") for c in payload.get("percakapan", []) if c.get("peran") == "mahasiswa"),
    ]).lower()

    tema = [label for label, kws in _TEMA_KW if _contains(gabungan, kws)][:5]
    dass = payload.get("dass21") or {}
    kategori = (dass.get("kategori") or {})

    ada_berat = any(k in ("Berat", "Sangat Berat") for k in kategori.values())
    ada_sedang = any(k == "Sedang" for k in kategori.values())
    minta_manusia = _contains(gabungan, ("ketemu", "pendampingan manusia", "konselor", "bertemu petugas"))

    if ada_berat or minta_manusia:
        tingkat = "tinggi"
    elif ada_sedang or tema:
        tingkat = "sedang"
    else:
        tingkat = "rendah"

    if kategori:
        kaitan = (
            f"Hasil skrining menunjukkan kategori umum: depresi {kategori.get('depresi')}, "
            f"kecemasan {kategori.get('kecemasan')}, stres {kategori.get('stres')} "
            "(cut-off publikasi, bukan diagnosis)."
        )
    else:
        kaitan = "Hasil skrining belum tersedia sehingga analisis bertumpu pada keluhan dan obrolan."

    if payload.get("keluhan") and payload.get("percakapan"):
        sumber_cerita = "keluhan tertulis maupun obrolan chatbox"
    elif payload.get("keluhan"):
        sumber_cerita = "keluhan tertulis saat pendaftaran"
    elif payload.get("percakapan"):
        sumber_cerita = "obrolan chatbox"
    else:
        sumber_cerita = ""

    if sumber_cerita:
        ringkasan = (
            f"Mahasiswa mendaftar untuk {payload.get('jenis_layanan', 'layanan konseling')} dengan "
            f"keluhan yang tampak pada {sumber_cerita}."
            + (" Tema yang menonjol: " + ", ".join(tema) + "." if tema else "")
            + (" Skrining menunjukkan indikasi tingkat berat sehingga perlu prioritas tinjauan." if ada_berat else "")
        )
    else:
        ringkasan = "Belum ada keluhan tertulis maupun percakapan yang dapat dianalisis."

    saran = []
    if tingkat == "tinggi":
        saran.append("Tinjau kasus segera; verifikasi indikasi krisis dan jadwalkan kontak awal.")
    elif not payload.get("percakapan"):
        saran.append("Undang mahasiswa mengisi obrolan pendahuluan untuk memperkaya data.")
    if not dass:
        saran.append("Ingatkan mahasiswa menyelesaikan skrining kesehatan mental bila belum.")
    saran.append("Konfirmasi preferensi jadwal dan tetapkan petugas penangani.")
    saran.append("Dokumentasikan hasil tinjauan pada catatan tindak lanjut.")

    return json.dumps({
        "ringkasan": ringkasan,
        "tema": tema or ["belum ada tema yang teridentifikasi"],
        "tingkat_perhatian": tingkat,
        "kaitan_dass21": kaitan,
        "saran_tindak_lanjut": saran[:4],
    }, ensure_ascii=False)


class MockLLMProvider(LLMProvider):
    """Penyedia simulasi berbasis aturan sederhana (tanpa jaringan).

    Instansiasi SATU kali untuk seluruh aplikasi (lihat manager.get_provider)
    agar rotasi balasan dan penanda anti-pengulangan bertahan antar permintaan;
    sebelumnya provider dibuat baru per permintaan sehingga obrolan selalu
    terasa berulang (temuan pengguna).
    """

    name = "mock"

    def __init__(self) -> None:
        self._default_pool = list(_DEFAULT_REPLIES)
        self._last_reply = ""

    def _pilih(self, kandidat: list[str]) -> str:
        """Pilih balasan dari daftar, hindari mengulang balasan terakhir."""
        pilihan = [k for k in kandidat if k != self._last_reply] or kandidat
        return pilihan[0]

    def _default_berikutnya(self) -> str:
        """Balasan default dengan rotasi: seluruh variasi dipakai bergantian
        dan tidak pernah sama dengan balasan terakhir."""
        reply = self._pilih(self._default_pool)
        self._default_pool = [k for k in self._default_pool if k != reply] + [reply]
        return reply

    def generate_reply(self, system_prompt: str, history: list[dict]) -> str:
        # Mode analisis kasus (dipanggil admin, bukan obrolan mahasiswa)
        if "ANALISIS_KASUS_V1" in system_prompt:
            return _mock_case_analysis(system_prompt, history)

        last_user = ""
        jumlah_pesan_user = 0
        for msg in history:
            if msg.get("sender") == "mahasiswa":
                jumlah_pesan_user += 1
        for msg in reversed(history):
            if msg.get("sender") == "mahasiswa":
                last_user = (msg.get("text") or "").lower()
                break

        if _contains(last_user, _THANKS_KW):
            reply = _THANKS_REPLIES[0]
        else:
            reply = None
            for _label, (kws, replies) in _TERKAIT_REPLIES.items():
                if _contains(last_user, kws):
                    # Geser pilihan menurut jumlah pesan agar percakapan panjang
                    # tidak terasa seperti piringan hitam yang tersendat.
                    urut = replies[jumlah_pesan_user % len(replies):] + replies[:jumlah_pesan_user % len(replies)]
                    reply = self._pilih(urut)
                    break
            if reply is None:
                if last_user and _contains(last_user, _GREETING_KW) and len(last_user.split()) <= 8:
                    reply = (
                        "Halo! Senang bisa menemani Anda di sini. Ada yang sedang Anda rasakan "
                        "atau pikirkan akhir-akhir ini yang ingin Anda ceritakan?"
                    )
                elif jumlah_pesan_user >= 5:
                    # Percakapan panjang tanpa tema jelas: tawarkan pendampingan manusia.
                    reply = _OFFER_MANUSIA
                else:
                    reply = self._default_berikutnya()
        self._last_reply = reply
        return reply
