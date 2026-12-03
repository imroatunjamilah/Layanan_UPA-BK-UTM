/* Dashboard konselor v3 - UPA BK UTM
   Laporan evaluasi dikirim langsung (tanpa approval admin) + revisi berriwayat. */
(function () {
  const token = localStorage.getItem("upa_admin_token");
  if (!token) { location.href = "/konselor-login.html"; return; }

  const esc = upa.escapeHtml;
  let profil = null;
  let dashboard = null;
  let klienAktif = null;   // klien yang sedang dibuka di modal detail
  let revisiAktif = null;  // id laporan yang sedang direvisi (mode revisi)

  const RISIKO_BADGE = {
    berat: '<span class="badge urg-badge-darurat">Risiko Berat</span>',
    sedang: '<span class="badge urg-badge-tinggi">Risiko Sedang</span>',
    ringan: '<span class="badge urg-badge-normal">Risiko Ringan</span>',
    belum_skrining: '<span class="badge st-menunggu">Belum Skrining</span>',
  };

  function setMsg(el, text, type) {
    if (!el) return;
    el.textContent = text;
    el.className = "form-msg show " + (type === "err" ? "error" : type || "info");
  }

  // isi pilihan jam 07:00-20:00
  (function fillJam() {
    const sel = document.getElementById("lp-waktu");
    for (let m = 7 * 60; m <= 20 * 60; m += 30) {
      const o = document.createElement("option");
      o.value = o.textContent =
        String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
      sel.appendChild(o);
    }
    sel.value = "09:00";
  })();

  document.getElementById("logout-btn").addEventListener("click", async () => {
    try { await fetch("/api/admin/logout", { method: "POST" }); } catch (e) { /* abaikan */ }
    localStorage.removeItem("upa_admin_token");
    localStorage.removeItem("upa_admin_name");
    localStorage.removeItem("upa_admin_role");
    location.href = "/konselor-login.html";
  });

  async function loadAll() {
    profil = await upa.api("/api/konselor/me", {}, "/konselor-login.html");
    document.getElementById("k-name").textContent =
      (profil.nama_lengkap || profil.username) + " - " + (profil.unit_penugasan || "Konselor");
    dashboard = await upa.api("/api/konselor/dashboard", {}, "/konselor-login.html");
    render();
  }

  function render() {
    const d = dashboard;
    document.getElementById("k-stats").innerHTML = `
      <div class="stat-card"><div class="num">${d.jadwal_mendatang.length}</div><div class="lbl">Jadwal mendatang</div></div>
      <div class="stat-card"><div class="num">${d.klien_ditugaskan.length}</div><div class="lbl">Klien ditugaskan</div></div>
      <div class="stat-card urgent"><div class="num">${d.klien_perlu_tindak_lanjut.length}</div><div class="lbl">Perlu tindak lanjut</div></div>
      <div class="stat-card"><div class="num">${d.laporan_saya.length}</div><div class="lbl">Laporan dibuat</div></div>`;

    // jadwal
    document.getElementById("k-jadwal").innerHTML = d.jadwal_mendatang.map((j) => `
      <div class="mini-item">
        <strong>${esc(j.nama)}</strong> - ${esc(upa.fmtDateOnly(j.tanggal))}, ${esc(j.jam_mulai)}-${esc(String(j.jam_mulai))} WIB
        (${esc(j.durasi_menit)} menit) - ${esc(j.metode)}${j.lokasi ? " - " + esc(j.lokasi) : ""}
        ${j.sudah_dilaporkan ? '<span class="badge st-selesai">Sudah dilaporkan</span>' : ""}
        <button class="btn ghost small" data-lapor-reg="${j.registration_id}" data-lapor-ses="${j.schedule_id}" style="margin-top:6px;">Isi laporan</button>
      </div>`).join("");
    document.getElementById("k-jadwal-empty").classList.toggle("hidden", d.jadwal_mendatang.length > 0);

    // klien
    const tbody = document.getElementById("k-klien-tbody");
    tbody.innerHTML = d.klien_ditugaskan.map((k) => `
      <tr class="rowlink" data-reg="${k.registration_id}">
        <td><strong>${esc(k.nama)}</strong></td>
        <td>${esc(k.identitas)}</td>
        <td>${esc(k.fakultas)}${k.program_studi ? " - " + esc(k.program_studi) : ""}</td>
        <td>${esc(k.jenis_layanan)}</td>
        <td>${RISIKO_BADGE[k.tingkat_risiko] || ""}</td>
        <td>${upa.badgeStatus(k.status, k.status)}</td>
        <td><button class="btn ghost small" data-detail="${k.registration_id}">Detail</button></td>
      </tr>`).join("");
    document.getElementById("k-klien-empty").classList.toggle("hidden", d.klien_ditugaskan.length > 0);
    tbody.querySelectorAll("tr").forEach((tr) => {
      tr.addEventListener("click", () => openDetailKlien(Number(tr.dataset.reg)));
    });

    // tindak lanjut
    document.getElementById("k-tindak").innerHTML = d.klien_perlu_tindak_lanjut.map((k) => `
      <div class="mini-item"><strong>${esc(k.nama)}</strong> (${esc(k.identitas)}) -
        ${esc(k.jenis_layanan)} - ${upa.badgeStatus(k.status, k.status)}
        <button class="btn ghost small" data-detail="${k.registration_id}" style="margin-top:6px;">Buka detail</button></div>`).join("");
    document.getElementById("k-tindak-empty").classList.toggle("hidden", d.klien_perlu_tindak_lanjut.length > 0);

    // riwayat
    document.getElementById("k-riwayat").innerHTML = d.riwayat_konseling.map((r) => `
      <div class="mini-item"><strong>${esc(r.nama)}</strong> - ${esc(r.tanggal)} ${esc(r.jam_mulai)} WIB -
        ${esc(r.status)}</div>`).join("");
    document.getElementById("k-riwayat-empty").classList.toggle("hidden", d.riwayat_konseling.length > 0);

    // laporan saya
    const STATUS_L = {
      terkirim: '<span class="badge st-selesai">Terkirim (Arsip)</span>',
      menunggu_tinjauan: '<span class="badge st-menunggu">Menunggu Tinjauan (lama)</span>',
      disetujui: '<span class="badge st-selesai">Disetujui (lama)</span>',
      perlu_revisi: '<span class="badge st-proses">Perlu Revisi (lama)</span>',
      ditolak: '<span class="badge st-urgent">Ditolak (lama)</span>',
    };
    const REKOM_L = {
      menunggu_keputusan: '<span class="badge st-menunggu">Rekom: Menunggu Keputusan Admin</span>',
      disetujui: '<span class="badge st-selesai">Rekom: Disetujui</span>',
      ditolak: '<span class="badge st-urgent">Rekom: Ditolak</span>',
      selesai_ditindaklanjuti: '<span class="badge st-proses">Rekom: Selesai</span>',
    };
    document.getElementById("k-laporan-tbody").innerHTML = d.laporan_saya.map((r) => `
      <tr>
        <td><strong>${esc(r.nama_klien)}</strong></td>
        <td>${esc(r.tanggal_pelaksanaan)}</td>
        <td>${STATUS_L[r.status] || esc(r.status)}${r.status_rekomendasi ? "<br>" + (REKOM_L[r.status_rekomendasi] || "") : ""}</td>
        <td>${r.jumlah_revisi ? r.jumlah_revisi + "x" : "-"}</td>
        <td style="white-space:nowrap;">
          <button class="btn ghost small" data-lapview="${r.id}">Riwayat</button>
          <button class="btn ghost small" data-laprevisi="${r.id}">Revisi</button>
          <button class="btn ghost small" data-lappdf="${r.id}">PDF</button>
        </td>
      </tr>`).join("");
    document.getElementById("k-laporan-empty").classList.toggle("hidden", d.laporan_saya.length > 0);

    // tombol-tombol
    document.querySelectorAll("#k-jadwal button[data-lapor-reg]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        openFormLaporan(Number(btn.dataset.laporReg), Number(btn.dataset.laporSes) || null);
      });
    });
    tbody.querySelectorAll("button[data-detail]").forEach((btn) => {
      btn.addEventListener("click", (ev) => {
        ev.stopPropagation();
        openDetailKlien(Number(btn.dataset.detail));
      });
    });
    document.querySelectorAll("#k-tindak button[data-detail]").forEach((btn) => {
      btn.addEventListener("click", () => openDetailKlien(Number(btn.dataset.detail)));
    });
    document.querySelectorAll("#k-laporan-tbody button[data-lapview]").forEach((btn) => {
      btn.addEventListener("click", () => openDetailLaporan(Number(btn.dataset.lapview)));
    });
    document.querySelectorAll("#k-laporan-tbody button[data-laprevisi]").forEach((btn) => {
      btn.addEventListener("click", () => openRevisiLaporan(Number(btn.dataset.laprevisi)));
    });
    document.querySelectorAll("#k-laporan-tbody button[data-lappdf]").forEach((btn) => {
      btn.addEventListener("click", () => unduhPdf(Number(btn.dataset.lappdf)));
    });
  }

  function unduhPdf(reportId) {
    const t = localStorage.getItem("upa_admin_token");
    fetch(`/api/konselor/reports/${reportId}/pdf`, { headers: { Authorization: "Bearer " + t } })
      .then(async (res) => {
        if (!res.ok) throw new Error("Gagal mengunduh PDF.");
        const blob = await res.blob();
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `Laporan_Konseling_LP-${String(reportId).padStart(5, "0")}.pdf`;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(a.href);
      })
      .catch((err) => alert(err.message));
  }

  // ---------- detail klien ----------
  const klienBackdrop = document.getElementById("klien-backdrop");
  async function openDetailKlien(regId) {
    let d;
    try { d = await upa.api("/api/konselor/klien/" + regId, {}, null); }
    catch (e) { alert("Gagal memuat detail: " + e.message); return; }
    klienAktif = d;
    document.getElementById("klien-title").textContent = `Klien: ${d.nama} (${d.identitas})`;
    const dass = d.dass21 ? `
      <div class="score-cards">
        <div class="sc"><div class="v">${d.dass21.skor.depresi}</div><div class="l">Depresi - ${d.dass21.kategori_umum.depresi}</div></div>
        <div class="sc"><div class="v">${d.dass21.skor.kecemasan}</div><div class="l">Kecemasan - ${d.dass21.kategori_umum.kecemasan}</div></div>
        <div class="sc"><div class="v">${d.dass21.skor.stres}</div><div class="l">Stres - ${d.dass21.kategori_umum.stres}</div></div>
      </div>
      <p class="note-disclaimer">${esc(d.dass21.catatan_kategori)}</p>` : '<p class="sub">Belum mengisi skrining.</p>';
    document.getElementById("klien-body").innerHTML = `
      <div class="kv-grid">
        <div><span class="k">Status pengguna:</span> ${esc(d.status_pengguna)}</div>
        <div><span class="k">Fakultas/Prodi:</span> ${esc(d.fakultas)}${d.program_studi ? " - " + esc(d.program_studi) : ""}</div>
        <div><span class="k">Jenis kelamin:</span> ${esc(d.jenis_kelamin || "-")}</div>
        <div><span class="k">Layanan:</span> ${esc(d.jenis_layanan)}</div>
        <div><span class="k">Status kasus:</span> ${upa.badgeStatus(d.status, d.status)}</div>
      </div>
      <div class="detail-section"><h4>Keluhan</h4>
        ${d.keluhan ? `<p style="white-space:pre-wrap;">${esc(d.keluhan)}</p>` : '<p class="sub">Tidak diisi.</p>'}</div>
      <div class="detail-section"><h4>Skrining DASS-21</h4>${dass}</div>
      <div class="detail-section"><h4>Jadwal sesi</h4>
        ${d.jadwal.length ? d.jadwal.map((j) => `
          <div class="mini-item">${esc(j.tanggal)} ${esc(j.jam_mulai)} WIB - ${esc(j.metode)}${j.lokasi ? " - " + esc(j.lokasi) : ""} - ${esc(j.status)}</div>`).join("")
          : '<p class="sub">Belum ada sesi.</p>'}</div>
      <p class="note-disclaimer">${esc(d.meta_akses)}</p>`;
    klienBackdrop.classList.remove("hidden");
  }
  document.getElementById("klien-close").addEventListener("click", () =>
    klienBackdrop.classList.add("hidden"));
  klienBackdrop.addEventListener("click", (e) => {
    if (e.target === klienBackdrop) klienBackdrop.classList.add("hidden");
  });
  document.getElementById("klien-buat-laporan").addEventListener("click", () => {
    if (!klienAktif) return;
    klienBackdrop.classList.add("hidden");
    openFormLaporan(klienAktif.registration_id, null);
  });

  // ---------- formulir laporan ----------
  const laporBackdrop = document.getElementById("lapor-backdrop");

  function resetFormLaporan() {
    document.getElementById("lp-nama").value = "";
    document.getElementById("lp-tanggal").value = new Date().toISOString().slice(0, 10);
    document.getElementById("lp-jenis").value = "Online";
    document.getElementById("lp-inti").value = "Personal";
    document.getElementById("lp-inti-lain").value = "";
    document.getElementById("lp-inti-lain-wrap").classList.add("hidden");
    document.getElementById("lp-gambaran").value = "";
    document.getElementById("lp-penanganan").value = "";
    document.getElementById("lp-saran").value = "";
    document.getElementById("lp-tindak").value = "tidak";
    document.getElementById("lp-tl-ekstra").classList.add("hidden");
    document.getElementById("lp-alasan").value = "";
    document.getElementById("lp-rekomendasi").value = "";
    document.getElementById("lp-antrean").value = "ya";
    document.getElementById("lp-kons").value = "sama";
    document.getElementById("lp-ganti").value = "";
    document.getElementById("lp-ganti-wrap").classList.add("hidden");
    document.getElementById("lp-keterangan").value = "";
    document.getElementById("lp-keterangan-wrap").classList.add("hidden");
  }

  function openFormLaporan(regId, scheduleId) {
    revisiAktif = null;
    const k = dashboard.klien_ditugaskan.find((x) => x.registration_id === regId);
    if (!k) { alert("Klien tidak ditemukan dalam penugasan Anda."); return; }
    document.getElementById("lp-klien").textContent =
      `Klien: ${k.nama} (${k.identitas}) - ${k.jenis_layanan}`;
    document.getElementById("lp-nama").value = k.nama;
    document.getElementById("lp-unit").value = profil.unit_penugasan || "-";
    resetFormLaporan();
    document.getElementById("lp-save").textContent = "Kirim Laporan";
    document.querySelector("#lapor-backdrop h3").textContent =
      "Formulir Laporan Pelaksanaan Konseling";
    setMsg(document.getElementById("lp-msg"), "");

    // pilihan sesi mendatang milik klien ini
    const sesi = dashboard.jadwal_mendatang.filter((j) => j.registration_id === regId);
    const sel = document.getElementById("lp-sesi");
    sel.innerHTML = '<option value="">- tanpa sesi terkait -</option>' +
      sesi.map((j) => `<option value="${j.schedule_id}" ${j.schedule_id === scheduleId ? "selected" : ""}>
        Sesi ${esc(j.tanggal)} ${esc(j.jam_mulai)} WIB</option>`).join("");

    laporBackdrop.classList.remove("hidden");
  }

  async function openRevisiLaporan(reportId) {
    let d;
    try { d = await upa.api(`/api/konselor/reports/${reportId}`, {}, null); }
    catch (e) { alert("Gagal memuat laporan: " + e.message); return; }
    revisiAktif = reportId;
    document.getElementById("lp-klien").textContent =
      `Revisi laporan #${d.id} - Klien: ${d.nama_klien} (${d.nim_nip || "-"})`;
    document.getElementById("lp-nama").value = d.nama_klien;
    document.getElementById("lp-unit").value = profil.unit_penugasan || "-";
    document.getElementById("lp-tanggal").value = d.tanggal_pelaksanaan;
    document.getElementById("lp-jenis").value = d.jenis_pelaksanaan;
    document.getElementById("lp-inti").value = d.permasalahan_inti;
    document.getElementById("lp-inti-lain").value = d.permasalahan_inti_lain || "";
    document.getElementById("lp-inti-lain-wrap").classList.toggle("hidden", d.permasalahan_inti !== "Lainnya");
    document.getElementById("lp-gambaran").value = d.gambaran_permasalahan;
    document.getElementById("lp-penanganan").value = d.penanganan_dilakukan;
    document.getElementById("lp-saran").value = d.saran_diberikan;
    document.getElementById("lp-tindak").value = d.tindak_lanjut;
    document.getElementById("lp-tl-ekstra").classList.toggle("hidden", d.tindak_lanjut !== "ya");
    document.getElementById("lp-alasan").value = d.alasan_tindak_lanjut || "";
    document.getElementById("lp-rekomendasi").value = d.rekomendasi_tindak_lanjut || "";
    document.getElementById("lp-antrean").value = d.klien_masuk_antrean_lagi ? "ya" : "tidak";
    document.getElementById("lp-kons").value = d.konselor_sama ? "sama" : "lain";
    document.getElementById("lp-ganti").value = d.alasan_ganti_konselor || "";
    document.getElementById("lp-ganti-wrap").classList.toggle("hidden", d.konselor_sama !== false);
    document.getElementById("lp-keterangan").value = "";
    document.getElementById("lp-keterangan-wrap").classList.remove("hidden");
    const sel = document.getElementById("lp-sesi");
    sel.innerHTML = `<option value="" selected>- sesi terkait tidak diubah saat revisi -</option>`;
    document.getElementById("lp-save").textContent = "Simpan Revisi";
    document.querySelector("#lapor-backdrop h3").textContent = "Revisi Laporan Konseling";
    setMsg(document.getElementById("lp-msg"), "");
    laporBackdrop.classList.remove("hidden");
  }

  document.getElementById("lp-inti").addEventListener("change", (e) => {
    document.getElementById("lp-inti-lain-wrap").classList.toggle("hidden", e.target.value !== "Lainnya");
  });
  document.getElementById("lp-tindak").addEventListener("change", (e) => {
    document.getElementById("lp-tl-ekstra").classList.toggle("hidden", e.target.value !== "ya");
  });
  document.getElementById("lp-kons").addEventListener("change", (e) => {
    document.getElementById("lp-ganti-wrap").classList.toggle("hidden", e.target.value !== "lain");
  });
  document.getElementById("lapor-close").addEventListener("click", () =>
    laporBackdrop.classList.add("hidden"));
  laporBackdrop.addEventListener("click", (e) => {
    if (e.target === laporBackdrop) laporBackdrop.classList.add("hidden");
  });

  document.getElementById("lapor-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const banner = document.getElementById("error-banner");
    banner.classList.add("hidden");
    const msg = document.getElementById("lp-msg");
    const tindak = document.getElementById("lp-tindak").value;
    const payload = {
      tanggal_pelaksanaan: document.getElementById("lp-tanggal").value,
      waktu_pelaksanaan: document.getElementById("lp-waktu").value,
      jenis_pelaksanaan: document.getElementById("lp-jenis").value,
      permasalahan_inti: document.getElementById("lp-inti").value,
      permasalahan_inti_lain: document.getElementById("lp-inti-lain").value.trim() || null,
      gambaran_permasalahan: document.getElementById("lp-gambaran").value.trim(),
      penanganan_dilakukan: document.getElementById("lp-penanganan").value.trim(),
      saran_diberikan: document.getElementById("lp-saran").value.trim(),
      tindak_lanjut: tindak,
      alasan_tindak_lanjut: document.getElementById("lp-alasan").value.trim() || null,
      rekomendasi_tindak_lanjut: document.getElementById("lp-rekomendasi").value.trim() || null,
      klien_masuk_antrean_lagi: tindak === "ya"
        ? document.getElementById("lp-antrean").value === "ya" : null,
      konselor_sama: tindak === "ya"
        ? document.getElementById("lp-kons").value === "sama" : null,
      alasan_ganti_konselor: (tindak === "ya" && document.getElementById("lp-kons").value === "lain")
        ? (document.getElementById("lp-ganti").value.trim() || null) : null,
    };

    // validasi frontend (mirror backend)
    const salah = [];
    if (!payload.tanggal_pelaksanaan) salah.push("Isi tanggal pelaksanaan.");
    if (payload.gambaran_permasalahan.length < 5) salah.push("Gambaran permasalahan minimal 5 karakter.");
    if (payload.penanganan_dilakukan.length < 5) salah.push("Penanganan yang dilakukan minimal 5 karakter.");
    if (payload.saran_diberikan.length < 5) salah.push("Saran yang diberikan minimal 5 karakter.");
    if (payload.permasalahan_inti === "Lainnya" && !payload.permasalahan_inti_lain) {
      salah.push("Isi uraian permasalahan 'Lainnya'.");
    }
    if (tindak === "ya") {
      if (!payload.alasan_tindak_lanjut) salah.push("Alasan tindak lanjut wajib diisi.");
      if (!payload.rekomendasi_tindak_lanjut) salah.push("Rekomendasi tindak lanjut wajib diisi.");
    }
    if (salah.length) {
      banner.innerHTML = salah.map((s) => esc(s)).join("<br>");
      banner.classList.remove("hidden");
      return;
    }

    const btn = document.getElementById("lp-save");
    btn.disabled = true;
    try {
      let r;
      if (revisiAktif) {
        payload.keterangan_revisi = document.getElementById("lp-keterangan").value.trim() || null;
        r = await upa.api(`/api/konselor/reports/${revisiAktif}`, {
          method: "PATCH", body: JSON.stringify(payload),
        }, null);
      } else {
        payload.registration_id = klienAktif ? klienAktif.registration_id : null;
        payload.schedule_id = document.getElementById("lp-sesi").value
          ? Number(document.getElementById("lp-sesi").value) : null;
        if (!payload.registration_id) salah.push("Pilih klien terlebih dahulu.");
        if (salah.length) {
          banner.innerHTML = salah.map((s) => esc(s)).join("<br>");
          banner.classList.remove("hidden");
          btn.disabled = false;
          return;
        }
        r = await upa.api("/api/konselor/reports", {
          method: "POST", body: JSON.stringify(payload),
        }, null);
      }
      setMsg(msg, r.pesan || "Laporan tersimpan.", "ok");
      setTimeout(() => {
        laporBackdrop.classList.add("hidden");
        revisiAktif = null;
        loadAll();
      }, 900);
    } catch (err) {
      setMsg(msg, "Gagal: " + err.message, "err");
    } finally {
      btn.disabled = false;
    }
  });

  // ---------- detail laporan (riwayat revisi) ----------
  const lapviewBackdrop = document.getElementById("lapview-backdrop");
  async function openDetailLaporan(reportId) {
    let d;
    try { d = await upa.api(`/api/konselor/reports/${reportId}`, {}, null); }
    catch (e) { alert("Gagal memuat laporan: " + e.message); return; }
    const blok = (t, v) => `<div class="laporan-isi"><strong>${t}</strong><br>${esc(v || "-")}</div>`;
    const riwayat = (d.riwayat_revisi || []).length ? `
      <div class="laporan-isi"><strong>Riwayat revisi (${d.riwayat_revisi.length})</strong>
        ${d.riwayat_revisi.map((rev) => `
          <div class="sub" style="margin:4px 0;">Revisi #${rev.revisi_no} - ${fmtDateTime(rev.created_at)}
            oleh ${esc(rev.editor || "-")}${rev.keterangan ? " - " + esc(rev.keterangan) : ""}</div>`).join("")}
      </div>` : '<p class="sub">Belum ada revisi.</p>';
    const rekom = d.rekomendasi ? `
      <div class="laporan-isi"><strong>Keputusan admin atas rekomendasi tindak lanjut</strong><br>
        Status: ${esc(d.rekomendasi.status)}${d.rekomendasi.keputusan_catatan ? " - " + esc(d.rekomendasi.keputusan_catatan) : ""}
        ${d.rekomendasi.konselor_berikutnya ? " - Konselor berikutnya: " + esc(d.rekomendasi.konselor_berikutnya) : ""}
        ${d.rekomendasi.tanggal_tindak_lanjut ? " - Jadwal: " + esc(d.rekomendasi.tanggal_tindak_lanjut) + " " + esc(d.rekomendasi.jam_tindak_lanjut || "") + " WIB" : ""}
      </div>` : "";
    document.getElementById("lapview-body").innerHTML = `
      <div class="kv-grid">
        <div><span class="k">Klien:</span> <strong>${esc(d.nama_klien)}</strong> (${esc(d.nim_nip || "-")})</div>
        <div><span class="k">Pelaksanaan:</span> ${esc(d.tanggal_pelaksanaan)} ${esc(d.waktu_pelaksanaan)} - ${esc(d.jenis_pelaksanaan)}</div>
        <div><span class="k">Permasalahan inti:</span> ${esc(d.permasalahan_inti)}${d.permasalahan_inti_lain ? " - " + esc(d.permasalahan_inti_lain) : ""}</div>
        <div><span class="k">Status:</span> ${d.status === "terkirim" ? "Terkirim (arsip)" : esc(d.status)}</div>
      </div>
      ${blok("Gambaran permasalahan", d.gambaran_permasalahan)}
      ${blok("Penanganan yang dilakukan", d.penanganan_dilakukan)}
      ${blok("Saran yang diberikan", d.saran_diberikan)}
      ${rekom}${riwayat}`;
    lapviewBackdrop.dataset.reportId = String(reportId);
    lapviewBackdrop.classList.remove("hidden");
  }
  function fmtDateTime(iso) {
    if (!iso) return "-";
    try {
      return new Date(iso).toLocaleString("id-ID", { timeZone: "Asia/Jakarta" });
    } catch (e) { return iso; }
  }
  document.getElementById("lapview-close").addEventListener("click", () =>
    lapviewBackdrop.classList.add("hidden"));
  lapviewBackdrop.addEventListener("click", (e) => {
    if (e.target === lapviewBackdrop) lapviewBackdrop.classList.add("hidden");
  });
  document.getElementById("lapview-pdf").addEventListener("click", () => {
    const id = Number(lapviewBackdrop.dataset.reportId || 0);
    if (id) unduhPdf(id);
  });

  // ---------- boot ----------
  loadAll().catch((e) => {
    if (e.message !== "Sesi berakhir") console.warn(e);
  });
})();
