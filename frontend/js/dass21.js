/* Skrining DASS-21 bertahap dengan maskot Lumi - UPA BK UTM
   Kebijakan: hasil/skor TIDAK ditampilkan ke mahasiswa; instrumen, redaksi,
   skala, dan metode penilaian TIDAK diubah (dilayani API backend yang sama).
   Alur: Sambutan Lumi -> Instruksi -> 1 pertanyaan per layar -> Penyelesaian.
   Jawaban tersimpan saat berpindah halaman (state + sessionStorage). */
(function () {
  const needRegister = document.getElementById("need-register");
  const quizWrapper = document.getElementById("quiz-wrapper");
  const stageIntro = document.getElementById("stage-intro");
  const stageQuiz = document.getElementById("stage-quiz");
  const stageDone = document.getElementById("stage-done");
  const errorBanner = document.getElementById("error-banner");

  function bacaSesi() {
    for (const store of [sessionStorage, localStorage]) {
      try {
        const r = JSON.parse(store.getItem("upa_reg") || "null");
        if (r && r.registration_id && r.chat_token) return r;
      } catch (e) { /* lanjut */ }
    }
    return null;
  }

  function simpanSesi(sesi) {
    try { sessionStorage.setItem("upa_reg", JSON.stringify(sesi)); } catch (e) { /* abaikan */ }
    try { localStorage.setItem("upa_reg", JSON.stringify(sesi)); } catch (e) { /* abaikan */ }
  }

  const reg = bacaSesi();
  if (!reg) {
    needRegister.classList.remove("hidden");
    // Pemulihan sesi: lanjut tanpa mendaftar ulang (NIM/NIP/identitas + WhatsApp).
    const resumeForm = document.getElementById("resume-form");
    const resumeMsg = document.getElementById("resume-msg");
    resumeForm.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      const ident = document.getElementById("resume-ident").value.trim();
      const wa = document.getElementById("resume-wa").value.trim();
      if (!ident || !wa) {
        resumeMsg.textContent = "Isi identitas dan nomor WhatsApp yang dipakai saat mendaftar.";
        resumeMsg.className = "form-msg show error";
        return;
      }
      resumeMsg.textContent = "Mencari sesi Anda...";
      resumeMsg.className = "form-msg show info";
      try {
        const res = await fetch("/api/registrations/resume", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ identitas: ident, whatsapp: wa }),
        });
        const data = await res.json();
        if (!res.ok) {
          resumeMsg.textContent = typeof data.detail === "string"
            ? data.detail : "Sesi tidak ditemukan.";
          resumeMsg.className = "form-msg show error";
          return;
        }
        simpanSesi({
          registration_id: data.registration_id,
          chat_token: data.chat_token,
          nama: data.nama,
        });
        location.href = data.langkah_selanjutnya || "/dass21.html";
      } catch (err) {
        resumeMsg.textContent = "Tidak dapat terhubung ke server. Coba lagi.";
        resumeMsg.className = "form-msg show error";
      }
    });
    return;
  }
  quizWrapper.classList.remove("hidden");

  // ---------- Lumi ----------
  const lumiIntro = Lumi.create(document.getElementById("lumi-intro"));
  const lumiQuiz = Lumi.create(document.getElementById("lumi-quiz"));
  const lumiDone = Lumi.create(document.getElementById("lumi-done"));
  Lumi.mood(lumiIntro, "wave");
  Lumi.mood(lumiQuiz, "attentive");
  Lumi.mood(lumiDone, "cheer");

  // ---------- aksesibilitas: kurangi animasi ----------
  const motionToggle = document.getElementById("reduced-motion-toggle");
  const prefersReduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  motionToggle.checked = prefersReduce;
  document.body.classList.toggle("reduced-motion", prefersReduce);
  motionToggle.addEventListener("change", () => {
    document.body.classList.toggle("reduced-motion", motionToggle.checked);
  });
  function animasiMati() {
    return motionToggle.checked || document.body.classList.contains("reduced-motion");
  }

  // ---------- state ----------
  const DRAFT_KEY = "upa_dass_draft_" + reg.registration_id;
  let pertanyaan = [];   // [{no, teks}]
  let opsi = [];         // [{nilai, label}]
  let idx = 0;
  let jawaban = {};      // { "1": 0..3 }
  let idleTimer = null;
  let sudahDiingatkan = new Set();

  try {
    jawaban = JSON.parse(sessionStorage.getItem(DRAFT_KEY) || "{}") || {};
  } catch (e) { jawaban = {}; }

  function simpanDraft() {
    try { sessionStorage.setItem(DRAFT_KEY, JSON.stringify(jawaban)); } catch (e) { /* abaikan */ }
  }

  function showStage(name) {
    [stageIntro, stageQuiz, stageDone].forEach((s) => s.classList.add("hidden"));
    ({ intro: stageIntro, quiz: stageQuiz, done: stageDone })[name].classList.remove("hidden");
    window.scrollTo({ top: 0, behavior: animasiMati() ? "auto" : "smooth" });
  }

  function showError(msg) {
    errorBanner.textContent = msg;
    errorBanner.classList.remove("hidden");
  }

  // ---------- dialog Lumi ----------
  const DIALOG_SAMBUTAN =
    "Hai! Aku Lumi 💜 Aku akan menemanimu mengisi beberapa pertanyaan. " +
    "Tidak perlu terburu-buru, ya. Jawablah sesuai dengan apa yang benar-benar " +
    "kamu rasakan selama satu minggu terakhir.";
  const DIALOG_INSTRUKSI =
    "Ada 21 pernyataan tentang perasaanmu selama satu minggu terakhir. " +
    "Untuk setiap pernyataan, pilih salah satu dari 4 jawaban: mulai dari " +
    "\"Tidak sama sekali\" sampai \"Sangat cocok, atau hampir selalu\". " +
    "Pilih yang paling mendekati ya! Aku temani di setiap pertanyaan. 💜";
  const DIALOG_SELESAI =
    "Terima kasih sudah menyelesaikan semua pertanyaan! Kamu sudah meluangkan " +
    "waktu untuk mengenali kondisi dirimu. 💜";

  // ---------- Tahap 1: sambutan ----------
  let introTahap = 1; // 1 = sambutan, 2 = instruksi
  document.getElementById("intro-teks").textContent = DIALOG_SAMBUTAN;
  document.getElementById("intro-next").addEventListener("click", () => {
    if (introTahap === 1) {
      // Tahap 2: instruksi
      introTahap = 2;
      Lumi.mood(lumiIntro, "attentive");
      document.getElementById("intro-teks").textContent = DIALOG_INSTRUKSI;
      document.getElementById("intro-next").textContent = "Aku Siap, Mulai Pertanyaan";
    } else {
      mulaiKuis();
    }
  });

  // ---------- Tahap 3: kuis ----------
  async function loadQuestions() {
    try {
      const res = await fetch("/api/dass21/questions");
      const data = await res.json();
      pertanyaan = data.pertanyaan;
      opsi = data.opsi;
      mulaiKuis();
    } catch (e) {
      showStage("intro");
      showError("Gagal memuat pertanyaan. Pastikan server berjalan lalu muat ulang halaman.");
    }
  }

  function mulaiKuis() {
    if (!pertanyaan.length) { loadQuestions(); return; }
    showStage("quiz");
    renderPertanyaan(idx, false);
  }

  function dialogQuiz(text) {
    document.getElementById("quiz-dialog").textContent = text;
  }

  function resetIdleReminder() {
    if (idleTimer) clearTimeout(idleTimer);
    idleTimer = null;
    if (animasiMati()) return;
    idleTimer = setTimeout(() => {
      if (sudahDiingatkan.has(idx)) return;
      sudahDiingatkan.add(idx);
      Lumi.mood(lumiQuiz, "remind");
      dialogQuiz("Tidak apa-apa kalau butuh waktu. Isi pelan-pelan saja, ya - aku tunggu di sini. 💜");
    }, 45000);
  }

  function updateProgress() {
    const terjawab = Object.keys(jawaban).length;
    document.getElementById("progress-text").textContent =
      `Pertanyaan ${idx + 1} dari ${pertanyaan.length}` +
      (terjawab ? ` - ${terjawab} terjawab` : "");
    const bar = document.getElementById("progress-bar");
    bar.setAttribute("aria-valuenow", terjawab);
    document.getElementById("progress-fill").style.width =
      Math.round((terjawab / pertanyaan.length) * 100) + "%";
  }

  function renderPertanyaan(i, animasi) {
    const q = pertanyaan[i];
    const card = document.getElementById("q-card");
    const pasang = () => {
      card.classList.remove("leaving", "entering");
      if (animasi && !animasiMati()) card.classList.add("entering");
      document.getElementById("q-no").textContent = `Pertanyaan ${q.no}`;
      document.getElementById("q-text").textContent = q.teks;
      const wrap = document.getElementById("q-options");
      wrap.innerHTML = "";
      opsi.forEach((o) => {
        const label = document.createElement("label");
        const input = document.createElement("input");
        input.type = "radio";
        input.name = "q-aktif";
        input.value = o.nilai;
        if (jawaban[String(q.no)] === o.nilai) {
          input.checked = true;
          label.classList.add("selected");
        }
        input.addEventListener("change", () => {
          jawaban[String(q.no)] = o.nilai;
          simpanDraft();
          wrap.querySelectorAll("label").forEach((l) => l.classList.remove("selected"));
          label.classList.add("selected");
          document.getElementById("q-next").disabled = false;
          updateProgress();
          Lumi.mood(lumiQuiz, "happy");
          dialogQuiz("Pilihan tersimpan. Lanjut kalau sudah siap!");
          setTimeout(() => {
            if (animasiMati()) return;
            const cur = pertanyaan[idx];
            if (jawaban[String(cur.no)] !== undefined) Lumi.mood(lumiQuiz, "attentive");
          }, 1600);
        });
        label.appendChild(input);
        label.appendChild(document.createTextNode(o.label));
        wrap.appendChild(label);
      });
      document.getElementById("q-next").disabled = jawaban[String(q.no)] === undefined;
      document.getElementById("q-back").style.visibility = i === 0 ? "hidden" : "";
      document.getElementById("q-next").classList.toggle("hidden", i === pertanyaan.length - 1);
      document.getElementById("q-submit").classList.toggle("hidden", i !== pertanyaan.length - 1);
      updateProgress();
      resetIdleReminder();
    };

    if (animasi && !animasiMati()) {
      Lumi.mood(lumiQuiz, "walk");
      card.classList.add("leaving");
      setTimeout(() => { pasang(); card.scrollIntoView({ behavior: "smooth", block: "start" }); }, 220);
    } else {
      pasang();
    }
    if (sudahDiingatkan.has(i)) {
      dialogQuiz("Pilih jawaban yang paling sesuai untuk pertanyaan ini.");
    } else {
      dialogQuiz("Silakan pilih jawaban yang paling sesuai.");
    }
  }

  function pindah(delta) {
    const baru = idx + delta;
    if (baru < 0 || baru >= pertanyaan.length) return;
    if (delta > 0 && jawaban[String(pertanyaan[idx].no)] === undefined) return; // wajib jawab dulu
    idx = baru;
    renderPertanyaan(idx, true);
  }

  document.getElementById("q-back").addEventListener("click", () => pindah(-1));
  document.getElementById("q-next").addEventListener("click", () => pindah(1));

  document.getElementById("q-submit").addEventListener("click", async () => {
    errorBanner.classList.add("hidden");
    // Pengaman terakhir: tidak boleh selesai bila masih ada yang belum dijawab.
    const kurang = pertanyaan.filter((q) => jawaban[String(q.no)] === undefined).map((q) => q.no);
    if (kurang.length) {
      showError("Masih ada pertanyaan yang belum dijawab: nomor " + kurang.join(", ") + ".");
      return;
    }
    const btn = document.getElementById("q-submit");
    btn.disabled = true;
    Lumi.mood(lumiQuiz, "think");
    dialogQuiz("Sedang menyimpan jawabanmu...");
    try {
      const res = await fetch("/api/dass21/submit", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          registration_id: reg.registration_id,
          chat_token: reg.chat_token,
          jawaban: jawaban,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(typeof data.detail === "string" ? data.detail : "Gagal menyimpan jawaban.");
      }
      try { sessionStorage.removeItem(DRAFT_KEY); } catch (e) { /* abaikan */ }
      // Tahap 4: penyelesaian
      document.getElementById("done-teks").textContent = DIALOG_SELESAI;
      Lumi.mood(lumiDone, "cheer");
      showStage("done");
    } catch (err) {
      Lumi.mood(lumiQuiz, "remind");
      dialogQuiz("Waduh, jawaban belum tersimpan. Coba kirim lagi, ya.");
      showError(err.message);
      btn.disabled = false;
    }
  });

  // ---------- boot ----------
  document.getElementById("intro-teks").textContent = DIALOG_SAMBUTAN;
})();
