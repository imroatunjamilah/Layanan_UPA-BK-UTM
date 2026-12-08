/* Pendaftaran layanan v2 - UPA BK UTM */
(async function () {
  const form = document.getElementById("reg-form");
  const successPanel = document.getElementById("success-panel");
  const errorBanner = document.getElementById("error-banner");
  const submitBtn = document.getElementById("submit-btn");

  function showError(msg) {
    errorBanner.textContent = msg;
    errorBanner.classList.remove("hidden");
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function fillSelect(selectEl, items, placeholder, addEmpty) {
    selectEl.innerHTML = "";
    if (placeholder) {
      const ph = document.createElement("option");
      ph.value = "";
      ph.textContent = placeholder;
      selectEl.appendChild(ph);
    }
    items.forEach((it) => {
      const opt = document.createElement("option");
      opt.value = it.value ?? it;
      opt.textContent = it.label ?? it;
      selectEl.appendChild(opt);
    });
  }

  async function loadOptions() {
    try {
      const res = await fetch("/api/registrations/options");
      const data = await res.json();
      fillSelect(document.getElementById("jenis_layanan"), data.jenis_layanan, "Pilih jenis layanan...");
      fillSelect(document.getElementById("preferensi_hari"), data.hari, "Pilih hari...");
      fillSelect(document.getElementById("preferensi_waktu"), data.waktu, "Pilih rentang waktu...");
      fillSelect(document.getElementById("jenis_kelamin"), data.jenis_kelamin || [], null, true);
      // Fakultas baku (kode resmi UTM) agar statistik tidak pecah penulisannya.
      fillSelect(
        document.getElementById("fakultas"),
        (data.fakultas || []).map((f) => ({ value: f.nama, label: `${f.nama} (${f.kode})` })),
        "- Pilih fakultas -"
      );
    } catch (e) {
      showError("Gagal memuat opsi form. Pastikan server berjalan, lalu muat ulang halaman.");
    }
  }

  // Tampilkan blok identitas sesuai status pengguna (mahasiswa/dosen/umum).
  function tampilkanIdent(status) {
    document.querySelectorAll(".ident-block").forEach((el) => {
      el.classList.toggle("hidden", el.dataset.ident !== status);
    });
  }
  document.getElementById("status_pengguna").addEventListener("change", (e) => {
    tampilkanIdent(e.target.value);
  });
  tampilkanIdent(document.getElementById("status_pengguna").value);

  // Validasi frontend: nomor darurat berbeda dengan WhatsApp (mirror validasi backend).
  // Catatan: payload hanya punya SATU kolom `fakultas` - diisi dari select
  // `fakultas` (mahasiswa) atau input `fakultas_dosen` (dosen). Jangan
  // memeriksa nama kolom yang tidak pernah dikirim ke server.
  function validasiLocal(payload) {
    const norm = (v) => (v || "").replace(/\D/g, "").replace(/^0/, "62");
    const wa = norm(payload.no_whatsapp);
    const darurat = norm(payload.no_telepon_darurat);
    if (!wa) return "Nomor WhatsApp wajib diisi.";
    if (!darurat) return "Nomor telepon darurat wajib diisi.";
    if (wa === darurat) return "Nomor telepon darurat harus BERBEDA dari nomor WhatsApp utama.";
    const status = payload.status_pengguna;
    if (status === "mahasiswa") {
      if (!payload.nim) return "NIM wajib diisi untuk mahasiswa.";
      if (!payload.fakultas) return "Fakultas wajib dipilih untuk mahasiswa.";
      if (!payload.program_studi) return "Program studi wajib diisi untuk mahasiswa (kolom di bawah fakultas).";
    }
    if (status === "dosen") {
      if (!payload.nip) return "NIP wajib diisi untuk dosen.";
      if (!payload.fakultas) return "Fakultas atau unit kerja wajib diisi untuk dosen.";
    }
    if (status === "umum" && !payload.identitas_lain) {
      return "Identitas wajib diisi untuk pengguna umum.";
    }
    return null;
  }

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    errorBanner.classList.add("hidden");

    const status = document.getElementById("status_pengguna").value;
    const payload = {
      nama: document.getElementById("nama").value.trim(),
      status_pengguna: status,
      jenis_kelamin: document.getElementById("jenis_kelamin").value || null,
      no_whatsapp: document.getElementById("no_whatsapp").value.trim(),
      no_telepon_darurat: document.getElementById("no_telepon_darurat").value.trim(),
      jenis_layanan: document.getElementById("jenis_layanan").value,
      preferensi_hari: document.getElementById("preferensi_hari").value,
      preferensi_waktu: document.getElementById("preferensi_waktu").value,
      keluhan: document.getElementById("keluhan").value.trim() || null,
      setuju_penggunaan_data: document.getElementById("setuju").checked,
      nim: "",
      nip: null,
      fakultas: null,
      program_studi: null,
      identitas_lain: null,
    };

    // Gabungkan identitas sesuai status ke kolom server.
    if (status === "mahasiswa") {
      payload.nim = document.getElementById("nim").value.trim();
      payload.fakultas = document.getElementById("fakultas").value.trim();
      payload.program_studi = document.getElementById("program_studi").value.trim();
    } else if (status === "dosen") {
      payload.nip = document.getElementById("nip").value.trim();
      payload.nim = payload.nip; // server memakai nim sebagai identitas umum
      payload.fakultas = document.getElementById("fakultas_dosen").value.trim();
    } else {
      payload.nim = document.getElementById("identitas_lain").value.trim();
      payload.identitas_lain = payload.nim;
    }

    const salah = validasiLocal(payload);
    if (salah) { showError(salah); return; }

    submitBtn.disabled = true;
    try {
      const res = await fetch("/api/registrations", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) {
        showError(typeof data.detail === "string" ? data.detail : "Periksa kembali isian formulir Anda.");
        return;
      }
      try { localStorage.setItem("upa_last_chat_token", data.chat_token); } catch (err) {}
      // Sesi pengguna (kunci akses) untuk halaman skrining & obrolan - disimpan
      // di sessionStorage (tab aktif) DAN localStorage (kalau buka tab baru).
      const sesi = {
        registration_id: data.registration_id,
        chat_token: data.chat_token,
        nama: data.nama,
      };
      try { sessionStorage.setItem("upa_reg", JSON.stringify(sesi)); } catch (err) {}
      try { localStorage.setItem("upa_reg", JSON.stringify(sesi)); } catch (err) {}
      form.classList.add("hidden");
      successPanel.classList.remove("hidden");
      window.scrollTo({ top: 0, behavior: "smooth" });
      // Arah otomatis ke halaman skrining (tanpa mendaftar ulang).
      setTimeout(() => { location.href = "/dass21.html"; }, 3000);
    } catch (err) {
      showError("Tidak dapat terhubung ke server. Coba lagi.");
    } finally {
      submitBtn.disabled = false;
    }
  });

  await loadOptions();
})();
