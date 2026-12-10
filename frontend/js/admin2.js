/* Dashboard admin v3 - UPA BK UTM
   Bagian 2: manajemen konselor, manajemen admin, laporan evaluasi konseling
   (arsip + PDF, tanpa persetujuan), persetujuan tindak lanjut, statistik &
   analisis, manajemen konten website (profil/visi-misi/event+tampilan),
   ekspor data, pengaturan sistem. Fitur berita dihentikan (2026). */
(function () {
  if (!window.UPA_A) return; // admin.js belum dimuat
  const A = window.UPA_A;
  const state = A.state;
  const esc = upa.escapeHtml;
  const fmtDate = upa.fmtDate;
  function setMsg(el, text, type) {
    if (!el) return;
    el.textContent = text;
    el.className = "form-msg show " + (type === "err" ? "error" : type || "info");
  }
  const ADMIN_BADGE = {
    aktif: '<span class="badge st-selesai">Aktif</span>',
    nonaktif: '<span class="badge st-menunggu">Nonaktif</span>',
    kedaluwarsa: '<span class="badge st-urgent">Kedaluwarsa</span>',
  };

  // ============================================================
  // 4. MANAJEMEN KONSELOR
  // ============================================================
  async function loadKonselor() {
    try {
      const data = await upa.api("/api/admin/konselor");
      state.konselorList = data.items || [];
      const tbody = document.getElementById("konselor-tbody");
      tbody.innerHTML = state.konselorList.map((k) => `
        <tr>
          <td><strong>${esc(k.username)}</strong></td>
          <td>${esc(k.nama_lengkap || "-")}</td>
          <td>${esc(k.email || "-")}</td>
          <td>${esc(k.telepon || "-")}</td>
          <td>${esc(k.unit_penugasan || "-")}</td>
          <td>${k.jumlah_kasus}</td>
          <td>${ADMIN_BADGE[k.status_akun] || esc(k.status_akun)}${k.tersedia_penugasan ? "" : ' <span class="badge st-menunggu">Tak tersedia</span>'}</td>
          <td>
            <button class="btn ghost small" data-act="toggle" data-id="${k.user_id}">${k.is_active ? "Nonaktifkan" : "Aktifkan"}</button>
            <button class="btn ghost small" data-act="unit" data-id="${k.user_id}">Unit penugasan</button>
            <button class="btn ghost small" data-act="resetpw" data-id="${k.user_id}">Reset sandi</button>
            <button class="btn danger small" data-act="delete" data-id="${k.user_id}">Hapus</button>
          </td>
        </tr>`).join("");
      document.getElementById("konselor-empty").classList.toggle("hidden", state.konselorList.length > 0);

      tbody.querySelectorAll("button[data-act]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = Number(btn.dataset.id);
          const k = state.konselorList.find((x) => x.user_id === id);
          const msg = document.getElementById("k-msg");
          try {
            if (btn.dataset.act === "toggle") {
              await upa.api(`/api/admin/konselor/${id}`, {
                method: "PATCH", body: JSON.stringify({ aktif: !k.is_active }),
              }, null);
              setMsg(msg, `Akun '${k.username}' ${k.is_active ? "dinonaktifkan" : "diaktifkan"}.`, "ok");
            } else if (btn.dataset.act === "unit") {
              const unit = prompt("Unit penugasan baru:", k.unit_penugasan || "");
              if (unit === null) return;
              await upa.api(`/api/admin/konselor/${id}`, {
                method: "PATCH", body: JSON.stringify({ unit_penugasan: unit }),
              }, null);
            } else if (btn.dataset.act === "resetpw") {
              const pw = prompt(`Kata sandi baru untuk '${k.username}' (min. 8 karakter):`);
              if (pw === null) return;
              if (pw.length < 8) { setMsg(msg, "Kata sandi minimal 8 karakter.", "err"); return; }
              await upa.api(`/api/admin/konselor/${id}/reset-password`, {
                method: "POST", body: JSON.stringify({ password_baru: pw }),
              }, null);
              setMsg(msg, `Kata sandi '${k.username}' direset.`, "ok");
            } else if (btn.dataset.act === "delete") {
              if (!confirm(`Hapus akun konselor '${k.username}'? Penugasan kasus akan dilepas (kasus tidak ikut terhapus).`)) return;
              await upa.api(`/api/admin/konselor/${id}`, { method: "DELETE" }, null);
              setMsg(msg, `Akun '${k.username}' dihapus.`, "ok");
            }
            await loadKonselor();
            A.refreshAll();
          } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
        });
      });
    } catch (e) { /* api() */ }
  }

  document.getElementById("k-add").addEventListener("click", async () => {
    const msg = document.getElementById("k-msg");
    const val = (id) => document.getElementById(id).value.trim();
    const payload = {
      username: val("k-username"),
      password: document.getElementById("k-pass").value,
      nama_lengkap: val("k-nama"),
      email: val("k-email"),
      telepon: val("k-telepon") || null,
      unit_penugasan: val("k-unit") || null,
    };
    if (payload.username.length < 3) { setMsg(msg, "Username minimal 3 karakter.", "err"); return; }
    if (payload.password.length < 8) { setMsg(msg, "Kata sandi minimal 8 karakter.", "err"); return; }
    if (!payload.email.includes("@")) { setMsg(msg, "Email tidak valid.", "err"); return; }
    setMsg(msg, "Menyimpan...", "info");
    try {
      await upa.api("/api/admin/konselor", { method: "POST", body: JSON.stringify(payload) });
      ["k-username", "k-pass", "k-nama", "k-email", "k-telepon", "k-unit"]
        .forEach((id) => { document.getElementById(id).value = ""; });
      setMsg(msg, "Konselor dibuat dan langsung bisa login.", "ok");
      loadKonselor();
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });
  A.registerLoader("konselor", loadKonselor);
  A.refreshers.push(loadKonselor);

  // ============================================================
  // 5. MANAJEMEN ADMIN (Super Admin saja)
  // ============================================================
  let adminList = [];
  async function loadAdmins() {
    if (state.role !== "admin") return;
    try {
      const data = await upa.api("/api/admin/admins");
      adminList = data.items || [];
      const tbody = document.getElementById("admins-tbody");
      tbody.innerHTML = adminList.map((u) => `
        <tr>
          <td><strong>${esc(u.username)}</strong></td>
          <td>${esc(u.nama_lengkap || "-")}</td>
          <td>${esc(u.role_label || u.role)}</td>
          <td>${esc(u.email || "-")}</td>
          <td>${ADMIN_BADGE[u.status] || esc(u.status)}</td>
          <td>
            <button class="btn ghost small" data-act="toggle" data-id="${u.id}">${u.is_active ? "Nonaktifkan" : "Aktifkan"}</button>
            <button class="btn ghost small" data-act="edit" data-id="${u.id}">Edit</button>
            <button class="btn ghost small" data-act="resetpw" data-id="${u.id}">Reset sandi</button>
            <button class="btn danger small" data-act="delete" data-id="${u.id}">Hapus</button>
          </td>
        </tr>`).join("");
      document.getElementById("admins-empty").classList.toggle("hidden", adminList.length > 0);

      tbody.querySelectorAll("button[data-act]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = Number(btn.dataset.id);
          const u = adminList.find((x) => x.id === id);
          const msg = document.getElementById("a-msg");
          try {
            if (btn.dataset.act === "toggle") {
              await upa.api(`/api/admin/admins/${id}`, {
                method: "PUT", body: JSON.stringify({ is_active: !u.is_active }),
              }, null);
              setMsg(msg, `Akun '${u.username}' ${u.is_active ? "dinonaktifkan" : "diaktifkan"}.`, "ok");
              loadAdmins();
            } else if (btn.dataset.act === "edit") {
              openAdminEdit(u);
            } else if (btn.dataset.act === "resetpw") {
              const pw = prompt(`Kata sandi baru untuk '${u.username}' (min. 8):`);
              if (pw === null) return;
              if (pw.length < 8) { setMsg(msg, "Kata sandi minimal 8 karakter.", "err"); return; }
              const r = await upa.api(`/api/admin/admins/${id}/reset-password`, {
                method: "POST", body: JSON.stringify({ password_baru: pw }),
              }, null);
              setMsg(msg, r.pesan || "Kata sandi direset.", "ok");
            } else if (btn.dataset.act === "delete") {
              if (!confirm(`Hapus permanen akun '${u.username}'?`)) return;
              await upa.api(`/api/admin/admins/${id}`, { method: "DELETE" }, null);
              setMsg(msg, `Akun '${u.username}' telah dihapus.`, "ok");
              loadAdmins();
            }
          } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
        });
      });
    } catch (e) { /* api() */ }
  }

  document.getElementById("a-add").addEventListener("click", async () => {
    const msg = document.getElementById("a-msg");
    const val = (id) => document.getElementById(id).value.trim();
    const payload = {
      username: val("a-username"),
      password: document.getElementById("a-pass").value,
      role: document.getElementById("a-role").value,
      nama_lengkap: val("a-nama"),
      email: val("a-email") || null,
      no_whatsapp: val("a-wa") || null,
    };
    if (payload.username.length < 3) { setMsg(msg, "Username minimal 3 karakter.", "err"); return; }
    if (payload.password.length < 8) { setMsg(msg, "Kata sandi minimal 8 karakter.", "err"); return; }
    if (payload.nama_lengkap.length < 2) { setMsg(msg, "Isi nama lengkap.", "err"); return; }
    setMsg(msg, "Menyimpan akun baru...", "info");
    try {
      await upa.api("/api/admin/admins", { method: "POST", body: JSON.stringify(payload) });
      ["a-username", "a-pass", "a-nama", "a-email", "a-wa"].forEach((id) => {
        document.getElementById(id).value = "";
      });
      setMsg(msg, `Akun '${payload.username}' dibuat dan langsung aktif.`, "ok");
      loadAdmins();
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });

  // modal edit admin
  const editBackdrop = document.getElementById("admin-edit-backdrop");
  function openAdminEdit(u) {
    state.editAdminId = u.id;
    document.getElementById("ae-username").textContent =
      "Akun: " + u.username + " - role saat ini: " + (u.role_label || u.role);
    document.getElementById("ae-nama").value = u.nama_lengkap || "";
    document.getElementById("ae-email").value = u.email || "";
    document.getElementById("ae-role").value = u.role === "admin" ? "admin" : u.role;
    const msg = document.getElementById("ae-msg");
    msg.textContent = ""; msg.className = "form-msg";
    editBackdrop.classList.remove("hidden");
  }
  document.getElementById("admin-edit-close").addEventListener("click", () =>
    editBackdrop.classList.add("hidden"));
  editBackdrop.addEventListener("click", (e) => {
    if (e.target === editBackdrop) editBackdrop.classList.add("hidden");
  });
  document.getElementById("ae-save").addEventListener("click", async () => {
    if (state.editAdminId === null) return;
    const msg = document.getElementById("ae-msg");
    const body = {
      nama_lengkap: document.getElementById("ae-nama").value.trim(),
      email: document.getElementById("ae-email").value.trim() || null,
      role: document.getElementById("ae-role").value,
    };
    if (body.nama_lengkap.length < 2) { setMsg(msg, "Nama lengkap minimal 2 huruf.", "err"); return; }
    setMsg(msg, "Menyimpan...", "info");
    try {
      await upa.api(`/api/admin/admins/${state.editAdminId}`, {
        method: "PUT", body: JSON.stringify(body),
      }, null);
      setMsg(msg, "Perubahan tersimpan.", "ok");
      setTimeout(() => editBackdrop.classList.add("hidden"), 700);
      loadAdmins();
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });
  A.registerLoader("admin", loadAdmins);
  A.refreshers.push(loadAdmins);

  // ============================================================
  // 6. LAPORAN EVALUASI KONSELING (arsip, tanpa persetujuan)
  // ============================================================
  const LAP_STATUS_BADGE = {
    terkirim: '<span class="badge st-selesai">Terkirim (Arsip)</span>',
    menunggu_tinjauan: '<span class="badge st-menunggu">Menunggu Tinjauan (lama)</span>',
    disetujui: '<span class="badge st-selesai">Disetujui (lama)</span>',
    perlu_revisi: '<span class="badge st-proses">Perlu Revisi (lama)</span>',
    ditolak: '<span class="badge st-urgent">Ditolak (lama)</span>',
  };
  const REKOM_STATUS_BADGE = {
    menunggu_keputusan: '<span class="badge st-menunggu">Menunggu Keputusan</span>',
    disetujui: '<span class="badge st-selesai">Disetujui</span>',
    ditolak: '<span class="badge st-urgent">Ditolak</span>',
    selesai_ditindaklanjuti: '<span class="badge st-proses">Selesai Ditindaklanjuti</span>',
  };

  async function loadLaporan() {
    try {
      const st = document.getElementById("lap-status").value;
      const q = document.getElementById("lap-q").value.trim();
      const params = new URLSearchParams();
      if (st) params.set("status", st);
      if (q) params.set("q", q);
      const data = await upa.api("/api/admin/reports" + (params.toString() ? `?${params}` : ""));
      const tbody = document.getElementById("laporan-tbody");
      tbody.innerHTML = data.items.map((r) => `
        <tr class="rowlink">
          <td><strong>${esc(r.nama_klien)}</strong></td>
          <td>${esc(r.nim_nip || "-")}</td>
          <td>${esc(r.konselor)}</td>
          <td>${esc(r.tanggal_pelaksanaan)} ${esc(r.waktu_pelaksanaan)}<br>
              <span class="sub">${esc(r.jenis_pelaksanaan)}</span></td>
          <td>${esc(r.permasalahan_inti)}</td>
          <td>${r.tindak_lanjut === "ya" ? '<span class="badge st-urgent">Ya</span>' : "Tidak"}</td>
          <td>${r.status_rekomendasi
            ? (REKOM_STATUS_BADGE[r.status_rekomendasi] || esc(r.status_rekomendasi))
            : '-'}</td>
          <td>${r.jumlah_revisi ? `${r.jumlah_revisi}x` : "-"}</td>
          <td style="white-space:nowrap;">
            <button class="btn ghost small" data-lapdet="${r.id}">Detail</button>
            <button class="btn ghost small" data-lappdf="${r.id}">PDF</button>
          </td>
        </tr>`).join("");
      document.getElementById("laporan-empty").classList.toggle("hidden", data.items.length > 0);
      tbody.querySelectorAll("button[data-lapdet]").forEach((btn) => {
        btn.addEventListener("click", (ev) => {
          ev.stopPropagation();
          openLapDetail(Number(btn.dataset.lapdet));
        });
      });
      tbody.querySelectorAll("button[data-lappdf]").forEach((btn) => {
        btn.addEventListener("click", (ev) => {
          ev.stopPropagation();
          unduhPdfLaporan(Number(btn.dataset.lappdf));
        });
      });
    } catch (e) { /* api() */ }
  }

  function unduhPdfLaporan(reportId) {
    const t = localStorage.getItem("upa_admin_token");
    fetch(`/api/admin/reports/${reportId}/pdf`, { headers: { Authorization: "Bearer " + t } })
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
  // Dipakai juga oleh modal detail kasus (admin.js) untuk unduh PDF dari detail.
  A.unduhPdfLaporan = unduhPdfLaporan;

  // modal detail laporan (read-only, tanpa persetujuan)
  const lapdetailBackdrop = document.getElementById("lapdetail-backdrop");
  async function openLapDetail(reportId) {
    const body = document.getElementById("lapdetail-body");
    try {
      const r = await upa.api(`/api/admin/reports/${reportId}`);
      const blok = (t, v) => `<div class="laporan-isi"><strong>${t}</strong><br>${esc(v || "-")}</div>`;
      const riwayat = (r.riwayat_revisi || []).length ? `
        <div class="laporan-isi"><strong>Riwayat revisi (${r.riwayat_revisi.length})</strong>
          ${r.riwayat_revisi.map((rev) => `
            <div class="sub" style="margin:4px 0;">Revisi #${rev.revisi_no} - ${fmtDate(rev.created_at)}
              oleh ${esc(rev.editor || "-")}${rev.keterangan ? " - " + esc(rev.keterangan) : ""}</div>`).join("")}
        </div>` : "";
      body.innerHTML = `
        <div class="kv-grid">
          <div><span class="k">Klien:</span> <strong>${esc(r.nama_klien)}</strong> (${esc(r.nim_nip || "-")})</div>
          <div><span class="k">Konselor:</span> ${esc(r.konselor)} - ${esc(r.unit_penugasan || "-")}</div>
          <div><span class="k">Tanggal &amp; jenis pelaksanaan:</span> ${esc(r.tanggal_pelaksanaan)} ${esc(r.waktu_pelaksanaan)} - ${esc(r.jenis_pelaksanaan)}</div>
          <div><span class="k">Permasalahan inti:</span> ${esc(r.permasalahan_inti)}${r.permasalahan_inti_lain ? " - " + esc(r.permasalahan_inti_lain) : ""}</div>
          <div><span class="k">Status:</span> ${LAP_STATUS_BADGE[r.status] || esc(r.status)}</div>
          ${r.rekomendasi ? `<div><span class="k">Rekomendasi tindak lanjut:</span> ${REKOM_STATUS_BADGE[r.rekomendasi.status] || esc(r.rekomendasi.status)}</div>` : ""}
        </div>
        ${blok("Gambaran permasalahan", r.gambaran_permasalahan)}
        ${blok("Penanganan yang dilakukan", r.penanganan_dilakukan)}
        ${blok("Saran yang diberikan", r.saran_diberikan)}
        ${r.tindak_lanjut === "ya" ? `
          ${blok("Alasan membutuhkan tindak lanjut", r.alasan_tindak_lanjut)}
          ${blok("Rekomendasi tindakan selanjutnya", r.rekomendasi_tindak_lanjut)}
          <p class="sub">Konselor menyarankan: ${r.klien_masuk_antrean_lagi ? "klien masuk kembali ke antrean" : "tidak perlu antrean"} - ${r.konselor_sama ? "konselor yang sama" : "pergantian konselor"}${r.alasan_ganti_konselor ? " (" + esc(r.alasan_ganti_konselor) + ")" : ""}.</p>`
          : '<p class="sub">Konselor tidak meminta tindak lanjut.</p>'}
        ${riwayat}`;
      lapdetailBackdrop.dataset.reportId = String(reportId);
      lapdetailBackdrop.classList.remove("hidden");
    } catch (e) { alert("Gagal memuat laporan: " + e.message); }
  }
  document.getElementById("lapdetail-close").addEventListener("click", () =>
    lapdetailBackdrop.classList.add("hidden"));
  lapdetailBackdrop.addEventListener("click", (e) => {
    if (e.target === lapdetailBackdrop) lapdetailBackdrop.classList.add("hidden");
  });
  document.getElementById("lapdetail-pdf").addEventListener("click", () => {
    const id = Number(lapdetailBackdrop.dataset.reportId || 0);
    if (id) unduhPdfLaporan(id);
  });

  document.getElementById("lap-refresh").addEventListener("click", loadLaporan);
  document.getElementById("lap-status").addEventListener("change", loadLaporan);
  document.getElementById("lap-q").addEventListener("change", loadLaporan);
  A.registerLoader("laporan", loadLaporan);
  A.refreshers.push(loadLaporan);

  // ============================================================
  // 6b. PERSETUJUAN TINDAK LANJUT (keputusan admin terpisah)
  // ============================================================
  let tlActiveId = null;
  async function loadTindakLanjut() {
    try {
      const st = document.getElementById("tl-status").value;
      const data = await upa.api("/api/admin/tindak-lanjut" + (st ? `?status=${st}` : ""));
      const ring = data.ringkasan || {};
      document.getElementById("tl-ringkas").innerHTML = [
        ["Menunggu Keputusan", ring.menunggu_keputusan || 0, true],
        ["Disetujui", ring.disetujui || 0, false],
        ["Ditolak", ring.ditolak || 0, false],
        ["Selesai Ditindaklanjuti", ring.selesai_ditindaklanjuti || 0, false],
      ].map(([lbl, num, warna]) => `
        <div class="stat-card${warna && num > 0 ? " urgent" : ""}">
          <div class="num">${num}</div><div class="lbl">${lbl}</div></div>`).join("");

      const tbody = document.getElementById("tl-tbody");
      tbody.innerHTML = data.items.map((r) => {
        const keputusan = r.keputusan || {};
        const ket = keputusan.catatan
          ? `<span class="sub">${esc(keputusan.catatan)}</span>` : "-";
        let aksi = "";
        if (r.status === "menunggu_keputusan") {
          aksi = `<button class="btn small" data-tlkeputusan="${r.id}">Putuskan</button>`;
        } else if (r.status === "disetujui") {
          aksi = `<button class="btn ghost small" data-tlselesai="${r.id}">Tandai Selesai</button>`;
        }
        return `
        <tr>
          <td><strong>${esc(r.nama_klien)}</strong></td>
          <td>${esc(r.konselor_pengusul)}</td>
          <td style="max-width:260px;"><span class="sub">${esc(r.alasan_tindak_lanjut)}</span><br>
              <strong>${esc(r.rekomendasi_tindak_lanjut)}</strong></td>
          <td>${esc(r.tanggal_pelaksanaan || "-")}${r.jenis_pelaksanaan ? `<br><span class="sub">${esc(r.jenis_pelaksanaan)}</span>` : ""}</td>
          <td>${REKOM_STATUS_BADGE[r.status] || esc(r.status)}</td>
          <td>${ket}${keputusan.konselor_berikutnya_nama ? `<br><span class="sub">Konselor: ${esc(keputusan.konselor_berikutnya_nama)}</span>` : ""}${keputusan.tanggal_tindak_lanjut ? `<br><span class="sub">Jadwal: ${esc(keputusan.tanggal_tindak_lanjut)} ${esc(keputusan.jam_tindak_lanjut || "")}</span>` : ""}</td>
          <td>${aksi || "-"}</td>
        </tr>`;
      }).join("");
      document.getElementById("tl-empty").classList.toggle("hidden", data.items.length > 0);
      tbody.querySelectorAll("button[data-tlkeputusan]").forEach((btn) => {
        btn.addEventListener("click", () => openKeputusan(Number(btn.dataset.tlkeputusan)));
      });
      tbody.querySelectorAll("button[data-tlselesai]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          if (!confirm("Tandai tindak lanjut ini sebagai selesai?")) return;
          try {
            await upa.api(`/api/admin/tindak-lanjut/${Number(btn.dataset.tlselesai)}/selesai`, {
              method: "PATCH", body: "{}",
            }, null);
            loadTindakLanjut();
            A.refreshAll();
          } catch (err) { alert("Gagal: " + err.message); }
        });
      });
    } catch (e) { /* api() */ }
  }

  const tlBackdrop = document.getElementById("tl-backdrop");
  async function openKeputusan(recId) {
    tlActiveId = recId;
    const body = document.getElementById("tl-body");
    const msg = document.getElementById("tl-msg");
    msg.textContent = ""; msg.className = "form-msg";
    try {
      const r = await upa.api(`/api/admin/tindak-lanjut/${recId}`);
      const blok = (t, v) => `<div class="laporan-isi"><strong>${t}</strong><br>${esc(v || "-")}</div>`;
      body.innerHTML = `
        <div class="kv-grid">
          <div><span class="k">Klien:</span> <strong>${esc(r.nama_klien)}</strong> (${esc(r.nim_nip || "-")})</div>
          <div><span class="k">Konselor pengusul:</span> ${esc(r.konselor_pengusul)}</div>
          <div><span class="k">Sesi asal:</span> ${esc(r.tanggal_pelaksanaan || "-")} - ${esc(r.jenis_pelaksanaan || "-")}</div>
          <div><span class="k">Status kasus saat ini:</span> ${esc((A.STATUS_LABELS[r.status_kasus] || r.status_kasus || "-"))}</div>
        </div>
        ${blok("Alasan membutuhkan tindak lanjut", r.alasan_tindak_lanjut)}
        ${blok("Rekomendasi tindakan selanjutnya", r.rekomendasi_tindak_lanjut)}
        <p class="sub">Konselor menyarankan: ${r.klien_masuk_antrean_lagi ? "klien masuk kembali ke antrean" : "tidak perlu antrean"} - ${r.konselor_sama ? "konselor yang sama" : "pergantian konselor"}${r.alasan_ganti_konselor ? " (" + esc(r.alasan_ganti_konselor) + ")" : ""}.</p>
        ${r.laporan ? blok("Ringkasan laporan konselor", `${r.laporan.permasalahan_inti}: ${r.laporan.penanganan_dilakukan}`) : ""}`;

      // default keputusan
      document.getElementById("tl-catatan").value = "";
      document.getElementById("tl-tanggal").value = "";
      document.getElementById("tl-buat-jadwal").checked = false;
      document.getElementById("tl-antrean").checked = r.klien_masuk_antrean_lagi === true;
      document.querySelector('input[name="tl-keputusan"][value="setujui"]').checked = true;

      // opsi konselor berikutnya
      const sel = document.getElementById("tl-konselor");
      const hint = document.getElementById("tl-konselor-hint");
      const opsi = state.petugasList.filter((p) => p.aktif);
      sel.innerHTML = '<option value="">- pilih konselor -</option>' +
        opsi.map((p) => `<option value="${p.id}">${esc(p.nama)}</option>`).join("");
      if (r.konselor_sama === false) {
        hint.textContent = "Konselor mengusulkan pergantian konselor - wajib memilih konselor berikutnya.";
        sel.value = "";
      } else {
        hint.textContent = "Bila dibiarkan kosong, konselor pengusul tetap menangani.";
        if (r.petugas_kasus) {
          const cur = opsi.find((p) => p.nama === r.petugas_kasus);
          if (cur) sel.value = cur.id;
        }
      }
      // jam options (rentang layanan 08.00-16.00)
      const jamSel = document.getElementById("tl-jam");
      if (!jamSel.options.length) {
        for (let h = 8; h <= 16; h++) {
          jamSel.add(new Option(`${String(h).padStart(2, "0")}:00`, `${String(h).padStart(2, "0")}:00`));
        }
      }
      tlBackdrop.classList.remove("hidden");
    } catch (e) { alert("Gagal memuat rekomendasi: " + e.message); }
  }
  document.getElementById("tl-close").addEventListener("click", () =>
    tlBackdrop.classList.add("hidden"));
  tlBackdrop.addEventListener("click", (e) => {
    if (e.target === tlBackdrop) tlBackdrop.classList.add("hidden");
  });
  document.getElementById("tl-save").addEventListener("click", async () => {
    if (!tlActiveId) return;
    const msg = document.getElementById("tl-msg");
    const keputusan = document.querySelector('input[name="tl-keputusan"]:checked').value;
    const catatan = document.getElementById("tl-catatan").value.trim() || null;
    if (keputusan === "tolak" && !catatan) {
      setMsg(msg, "Penolakan wajib disertai catatan keputusan.", "err");
      return;
    }
    const konselorId = document.getElementById("tl-konselor").value;
    const tanggal = document.getElementById("tl-tanggal").value || null;
    const jam = document.getElementById("tl-jam").value || null;
    const buatJadwal = document.getElementById("tl-buat-jadwal").checked;
    if (buatJadwal && (!tanggal || !jam)) {
      setMsg(msg, "Jadwal tindak lanjut butuh tanggal dan jam.", "err");
      return;
    }
    const payload = {
      keputusan, catatan_keputusan: catatan,
      konselor_berikutnya_id: konselorId ? Number(konselorId) : null,
      tanggal_tindak_lanjut: tanggal,
      jam_tindak_lanjut: jam,
      buat_jadwal: buatJadwal,
      masukkan_antrean_kembali: document.getElementById("tl-antrean").checked,
    };
    setMsg(msg, "Menyimpan keputusan...", "info");
    try {
      const r = await upa.api(`/api/admin/tindak-lanjut/${tlActiveId}/keputusan`, {
        method: "PATCH", body: JSON.stringify(payload),
      }, null);
      setMsg(msg, r.pesan || "Keputusan tersimpan.", "ok");
      setTimeout(() => tlBackdrop.classList.add("hidden"), 900);
      loadTindakLanjut();
      A.refreshAll();
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });
  document.getElementById("tl-refresh").addEventListener("click", loadTindakLanjut);
  document.getElementById("tl-status").addEventListener("change", loadTindakLanjut);
  A.registerLoader("tindaklanjut", loadTindakLanjut);
  A.refreshers.push(loadTindakLanjut);

  // ============================================================
  // 7. STATISTIK & ANALISIS
  // ============================================================
  async function loadStatistik() {
    await renderStatistik();
    try {
      const d = await upa.api("/api/admin/dashboard");
      const cards = [
        { num: d.total_pengguna, lbl: "Total pengguna" },
        { num: d.antrean_aktif, lbl: "Antrean aktif" },
        { num: d.konseling_selesai, lbl: "Selesai" },
        { num: d.perlu_tindak_lanjut, lbl: "Perlu tindak lanjut" },
      ];
      document.getElementById("st-ringkas").innerHTML = cards.map((c) =>
        `<div class="stat-card"><div class="num">${c.num}</div><div class="lbl">${c.lbl}</div></div>`).join("");
      // opsi fakultas
      const sel = document.getElementById("st-fakultas");
      const current = sel.value;
      const fak = Object.keys(d.grafik_per_fakultas || {});
      sel.innerHTML = '<option value="">Seluruh fakultas</option>' +
        fak.map((f) => `<option value="${esc(f)}">${esc(f)}</option>`).join("");
      sel.value = current;
    } catch (e) { /* api() */ }
  }

  async function renderStatistik() {
    const params = new URLSearchParams({ jenis: document.getElementById("st-jenis").value });
    const periode = document.getElementById("st-periode").value;
    params.set("periode", periode);
    if (periode === "tahunan") {
      const t = document.getElementById("st-tahun").value;
      if (t) params.set("tahun", t);
    }
    const fak = document.getElementById("st-fakultas").value;
    if (fak) params.set("fakultas", fak);
    const jenis = document.getElementById("st-jenis").value;
    const ganti = document.getElementById("st-grafik").value;
    try {
      const data = await upa.api("/api/admin/statistik?" + params.toString(), {}, null);
      const target = document.getElementById("st-hasil");
      let html = "";
      const tampil = (mode) => mode === "pie"
        ? upa.pieChart(data.seri) : upa.barChart(data.seri);
      if (ganti === "keduanya") {
        html += `<h3 style="margin:0 0 8px;">Diagram Batang</h3>${tampil("bar")}`;
        html += `<h3 style="margin:16px 0 8px;">Diagram Lingkaran</h3>${tampil("pie")}`;
      } else {
        html += tampil(ganti);
      }
      html += `<p class="sub">Total: ${data.total} - jenis data: ${esc(data.jenis)} - periode: ${esc(data.periode)}</p>`;
      target.innerHTML = html;
    } catch (e) {
      document.getElementById("st-hasil").innerHTML = `<p class="sub">Gagal memuat: ${esc(e.message)}</p>`;
    }
  }
  document.getElementById("st-apply").addEventListener("click", renderStatistik);
  document.getElementById("st-periode").addEventListener("change", (e) => {
    document.getElementById("st-tahun-wrap").style.display =
      e.target.value === "tahunan" ? "" : "none";
  });
  A.registerLoader("statistik", loadStatistik);
  A.refreshers.push(loadStatistik);

  // ============================================================
  // 8. MANAJEMEN KONTEN WEBSITE
  // ============================================================
  const KONTEN_GRUP = {
    profil: [
      ["nama_aplikasi", "Nama aplikasi", 2],
      ["judul_hero", "Judul utama (hero)", 2],
      ["subjudul_hero", "Subjudul hero", 3],
      ["profil", "Deskripsi / profil UPA BK", 3],
      ["sejarah", "Sejarah UPA BK", 4],
    ],
    visi: [
      ["visi", "Visi UPA BK", 3],
      ["misi_poin", "Poin misi (satu per baris, urutan = urutan tampil)", 5],
      ["tujuan", "Tujuan UPA BK", 3],
    ],
    layanan: [
      ["info_layanan", "Informasi layanan", 3],
      ["persyaratan_layanan", "Persyaratan layanan", 3],
      ["info_kontak", "Informasi kontak", 2],
      ["jam_operasional", "Jam operasional", 2],
    ],
  };

  function renderKontenFields(grup, p, st, draftMap) {
    return KONTEN_GRUP[grup].map(([key, label, rows]) => {
      const nilaiDraft = draftMap[key];
      const statusTxt = st[key] === "draft" ? "draft"
        : (nilaiDraft ? "tayang + ada draft" : (st[key] || "published"));
      return `
        <div class="field">
          <label for="bk-${key}">${esc(label)}
            <span class="hint">(${esc(statusTxt)})</span></label>
          <textarea id="bk-${key}" data-key="${key}" rows="${rows}">${esc(p[key] || "")}</textarea>
        </div>`;
    }).join("");
  }

  async function loadBeranda() {
    try {
      state.berandaData = await upa.api("/api/admin/beranda");
      const p = state.berandaData.pengaturan;
      const st = state.berandaData.status || {};
      const draftMap = state.berandaData.draft || {};
      document.getElementById("beranda-form-profil").innerHTML =
        renderKontenFields("profil", p, st, draftMap);
      document.getElementById("beranda-form-visi").innerHTML =
        renderKontenFields("visi", p, st, draftMap);
      document.getElementById("beranda-form-layanan").innerHTML =
        renderKontenFields("layanan", p, st, draftMap);

      // warna & urutan & tampilan bagian
      if (/^#[0-9a-fA-F]{6}$/.test(p.warna_utama || "")) document.getElementById("w-utama").value = p.warna_utama;
      if (/^#[0-9a-fA-F]{6}$/.test(p.warna_pendukung || "")) document.getElementById("w-pendukung").value = p.warna_pendukung;
      if (p.logo_media_id) {
        document.getElementById("beranda-logo-preview").src = "/api/media/" + encodeURIComponent(p.logo_media_id);
      }
      document.getElementById("kw-urutan").value = p.urutan_bagian || "tentang,layanan,struktur,grafik,event";
      document.getElementById("kw-tampil-tentang").checked = p.tampil_tentang !== "0";
      document.getElementById("kw-tampil-layanan").checked = p.tampil_layanan !== "0";
      document.getElementById("kw-tampil-struktur").checked = p.tampil_struktur !== "0";
      document.getElementById("kw-tampil-grafik").checked = p.tampil_grafik !== "0";
      document.getElementById("kw-tampil-event").checked = p.tampil_event !== "0";

      // teks bagian kepengurusan & grafik
      document.getElementById("sk-judul").value = p.judul_struktur || "";
      document.getElementById("sk-desk").value = p.deskripsi_struktur || "";
      document.getElementById("gk-judul").value = p.judul_grafik || "";
      document.getElementById("gk-desk").value = p.deskripsi_grafik || "";
      document.getElementById("gk-jenis").value =
        ["garis", "lingkaran"].includes(p.grafik_jenis) ? p.grafik_jenis : "bar";

      // media, kepengurusan, grafik & events
      await loadMedia();
      await loadStruktur();
      await loadGrafik();
      await loadEventsAdmin();
    } catch (e) { /* api() */ }
  }

  // ---- sub-tab konten website ----
  const KW_TABS = ["profil", "layanan", "struktur", "grafik", "event", "tampilan"];
  KW_TABS.forEach((t) => {
    document.getElementById(`kw-tab-${t}`).addEventListener("click", () => {
      KW_TABS.forEach((x) => {
        document.getElementById(`kw-tab-${x}`).classList.toggle("active", x === t);
        document.getElementById(`kw-${x}`).classList.toggle("hidden", x !== t);
      });
    });
  });

  async function loadMedia() {
    try {
      const data = await upa.api("/api/admin/media");
      state.mediaList = data.items || [];
      const opts = state.mediaList.map((m) =>
        `<option value="${m.id}">${esc(m.nama)} (${Math.round(m.ukuran / 1024)} KB)</option>`).join("");
      document.getElementById("logo-media").innerHTML =
        '<option value="">Gunakan logo bawaan</option>' + opts;
      const cur = state.berandaData?.pengaturan?.logo_media_id || "";
      document.getElementById("logo-media").value = cur;
    } catch (e) { /* api() */ }
  }

  document.getElementById("beranda-upload").addEventListener("change", async (e) => {
    const file = e.target.files[0];
    const msg = document.getElementById("media-msg");
    if (!file) return;
    const fd = new FormData();
    fd.append("file", file);
    setMsg(msg, "Mengunggah...", "info");
    try {
      const t = localStorage.getItem("upa_admin_token");
      const res = await fetch("/api/admin/media", {
        method: "POST", headers: { Authorization: "Bearer " + t }, body: fd,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Gagal mengunggah.");
      setMsg(msg, "Gambar terunggah (id " + data.id + "). Pilih di bawah untuk dipakai sebagai logo.", "ok");
      await loadMedia();
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });

  document.getElementById("logo-media").addEventListener("change", async (e) => {
    const val = e.target.value;
    try {
      await upa.api("/api/admin/beranda", {
        method: "PUT", body: JSON.stringify({ key: "logo_media_id", value: val, status: "published" }),
      });
      setMsg(document.getElementById("media-msg"), "Logo beranda diperbarui.", "ok");
    } catch (err) { setMsg(document.getElementById("media-msg"), "Gagal: " + err.message, "err"); }
  });

  document.getElementById("w-save").addEventListener("click", async () => {
    const msg = document.getElementById("media-msg");
    try {
      await upa.api("/api/admin/beranda", {
        method: "PUT", body: JSON.stringify({ key: "warna_utama", value: document.getElementById("w-utama").value, status: "published" }),
      });
      await upa.api("/api/admin/beranda", {
        method: "PUT", body: JSON.stringify({ key: "warna_pendukung", value: document.getElementById("w-pendukung").value, status: "published" }),
      });
      setMsg(msg, "Warna tersimpan dan langsung tampil di halaman publik.", "ok");
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });

  document.getElementById("kw-tampil-save").addEventListener("click", async () => {
    const msg = document.getElementById("kw-tampil-msg");
    setMsg(msg, "Menyimpan...", "info");
    try {
      const urutan = document.getElementById("kw-urutan").value.trim()
        || "tentang,layanan,struktur,grafik,event";
      const pairs = [
        ["urutan_bagian", urutan],
        ["tampil_tentang", document.getElementById("kw-tampil-tentang").checked ? "1" : "0"],
        ["tampil_layanan", document.getElementById("kw-tampil-layanan").checked ? "1" : "0"],
        ["tampil_struktur", document.getElementById("kw-tampil-struktur").checked ? "1" : "0"],
        ["tampil_grafik", document.getElementById("kw-tampil-grafik").checked ? "1" : "0"],
        ["tampil_event", document.getElementById("kw-tampil-event").checked ? "1" : "0"],
      ];
      for (const [key, value] of pairs) {
        await upa.api("/api/admin/beranda", {
          method: "PUT", body: JSON.stringify({ key, value, status: "published" }),
        });
      }
      setMsg(msg, "Urutan & tampilan bagian tersimpan.", "ok");
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });

  async function simpanBerandaSemua(status) {
    const msg = document.getElementById("beranda-msg");
    setMsg(msg, "Menyimpan...", "info");
    try {
      const semua = [...KONTEN_GRUP.profil, ...KONTEN_GRUP.visi, ...KONTEN_GRUP.layanan];
      for (const [key] of semua) {
        const el = document.getElementById("bk-" + key);
        if (!el) continue;
        await upa.api("/api/admin/beranda", {
          method: "PUT", body: JSON.stringify({ key, value: el.value, status }),
        });
      }
      setMsg(msg, status === "published"
        ? "Semua konten dipublikasikan ke halaman website."
        : "Semua konten disimpan sebagai draft (konten tayang tidak berubah).", "ok");
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  }
  document.getElementById("beranda-save-all").addEventListener("click", () => simpanBerandaSemua("draft"));
  document.getElementById("beranda-publish-all").addEventListener("click", () => simpanBerandaSemua("published"));

  // ---- pratinjau website ----
  document.getElementById("beranda-preview").addEventListener("click", async () => {
    const body = document.getElementById("preview-body");
    try {
      const d = await upa.api("/api/admin/beranda/pratinjau");
      const p = d.pengaturan || {};
      const misi = (d.misi || []).map((m) => `<li>${esc(m)}</li>`).join("");
      const events = (d.events || []).map((e) => `
        <div class="mini-item"><strong>${esc(e.judul)}</strong>
          <span class="sub">- ${esc(e.tanggal_mulai)}${e.lokasi ? " - " + esc(e.lokasi) : ""} ${e.akan_datang ? "(mendatang)" : "(selesai)"}</span></div>`).join("");
      const struktur = (d.struktur || []).map((s) => `
        <div class="mini-item"><strong>${esc(s.nama)}</strong> - ${esc(s.jabatan)}${s.unit ? " - " + esc(s.unit) : ""}</div>`).join("");
      const grafikItems = (d.grafik && d.grafik.items) || [];
      const grafik = grafikItems.map((g) => `${esc(g.label)}: ${g.nilai}`).join(" | ");
      body.innerHTML = `
        <div class="laporan-isi" style="background:var(--primary-soft);border-radius:12px;padding:14px;">
          <strong style="font-size:1.1rem;">${esc(p.judul_hero || "")}</strong>
          <p class="sub">${esc(p.subjudul_hero || "")}</p>
        </div>
        <div class="laporan-isi"><strong>Profil UPA BK</strong><br>${esc(p.profil || "-")}</div>
        <div class="laporan-isi"><strong>Sejarah</strong><br>${esc(p.sejarah || "-")}</div>
        <div class="laporan-isi"><strong>Visi</strong><br>${esc(p.visi || "-")}</div>
        <div class="laporan-isi"><strong>Misi</strong>${misi ? `<ol style="margin:6px 0 0 18px;">${misi}</ol>` : "<br>-"} </div>
        <div class="laporan-isi"><strong>Tujuan</strong><br>${esc(p.tujuan || "-")}</div>
        <div class="laporan-isi"><strong>Informasi Layanan</strong><br>${esc(p.info_layanan || "-")}</div>
        <div class="laporan-isi"><strong>Persyaratan</strong><br>${esc(p.persyaratan_layanan || "-")}</div>
        <div class="laporan-isi"><strong>Kontak</strong><br>${esc(p.info_kontak || "-")} - ${esc(p.jam_operasional || "-")}</div>
        <div class="laporan-isi"><strong>${esc(p.judul_struktur || "Struktur Kepengurusan")}</strong>${struktur || "<br><span class='sub'>Belum ada anggota kepengurusan.</span>"}</div>
        <div class="laporan-isi"><strong>${esc(p.judul_grafik || "Statistik Layanan")}</strong> (${d.grafik?.jenis === "garis" ? "garis" : "batang"})${grafik ? "<br>" + grafik : "<br><span class='sub'>Belum ada data grafik.</span>"}</div>
        <div class="laporan-isi"><strong>Event &amp; Kegiatan</strong>${events || "<br><span class='sub'>Belum ada event.</span>"}</div>`;
      document.getElementById("preview-backdrop").classList.remove("hidden");
    } catch (err) { alert("Gagal memuat pratinjau: " + err.message); }
  });
  document.getElementById("preview-close").addEventListener("click", () =>
    document.getElementById("preview-backdrop").classList.add("hidden"));
  document.getElementById("preview-backdrop").addEventListener("click", (e) => {
    if (e.target === e.currentTarget) e.currentTarget.classList.add("hidden");
  });

  // ---- CRUD event (dengan gambar: pilih file langsung di form) ----
  async function kompresGambar(file) {
    // Foto kamera ponsel sering > 2 MB; perkecil di browser agar unggahan selalu lolos.
    const tipeOk = ["image/png", "image/jpeg", "image/webp", "image/gif"].includes(file.type);
    if (!tipeOk) throw new Error("Format gambar harus PNG/JPG/WebP/GIF.");
    if (file.type === "image/gif") return file; // GIF (mungkin animasi) tidak dikompres
    const img = await new Promise((resolve, reject) => {
      const url = URL.createObjectURL(file);
      const im = new Image();
      im.onload = () => { URL.revokeObjectURL(url); resolve(im); };
      im.onerror = () => { URL.revokeObjectURL(url); reject(new Error("Gambar tidak dapat dibaca.")); };
      im.src = url;
    });
    const MAKS_SISI = 1400;
    const skala = Math.min(1, MAKS_SISI / Math.max(img.naturalWidth, img.naturalHeight, 1));
    const kanvas = document.createElement("canvas");
    kanvas.width = Math.max(1, Math.round(img.naturalWidth * skala));
    kanvas.height = Math.max(1, Math.round(img.naturalHeight * skala));
    kanvas.getContext("2d").drawImage(img, 0, 0, kanvas.width, kanvas.height);
    const blob = await new Promise((resolve) => kanvas.toBlob(resolve, "image/jpeg", 0.85));
    if (!blob || blob.size >= file.size) return file;
    return new File([blob], (file.name || "gambar").replace(/\.[^.]+$/, "") + ".jpg",
      { type: "image/jpeg" });
  }

  async function unggahGambarEvent(file) {
    const aman = await kompresGambar(file);
    const fd = new FormData();
    fd.append("file", aman, aman.name || "gambar-kegiatan.jpg");
    const res = await fetch("/api/admin/media", {
      method: "POST", headers: { Authorization: "Bearer " + upa.token() }, body: fd,
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.detail || "Gagal mengunggah gambar.");
    return data.id;
  }

  let eventEditId = null;
  let eventHapusGambar = false; // true = lepas gambar lama saat menyimpan edit

  function sembunyikanPratinjau() {
    const pv = document.getElementById("e-preview");
    pv.classList.add("hidden");
    pv.removeAttribute("src");
    document.getElementById("e-hapus-gambar").classList.add("hidden");
  }

  function resetFormEvent() {
    eventEditId = null;
    eventHapusGambar = false;
    ["e-judul", "e-mulai", "e-selesai", "e-lokasi", "e-deskripsi"].forEach((id) => {
      document.getElementById(id).value = "";
    });
    document.getElementById("e-status").value = "draft";
    document.getElementById("e-file").value = "";
    sembunyikanPratinjau();
    document.getElementById("e-add").textContent = "+ Tambah Event";
    document.getElementById("e-batal-edit").parentElement.classList.add("hidden");
  }

  document.getElementById("e-file").addEventListener("change", (e) => {
    const file = e.target.files[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const pv = document.getElementById("e-preview");
      pv.src = reader.result;
      pv.classList.remove("hidden");
    };
    reader.readAsDataURL(file);
  });

  document.getElementById("e-hapus-gambar").addEventListener("click", () => {
    eventHapusGambar = true;
    document.getElementById("e-file").value = "";
    sembunyikanPratinjau();
    setMsg(document.getElementById("e-msg"),
      "Gambar lama akan dilepas saat perubahan disimpan.", "info");
  });

  async function loadEventsAdmin() {
    try {
      const data = await upa.api("/api/admin/events");
      state.eventsAdmin = data.items || [];
      const list = document.getElementById("event-admin-list");
      const STATUS_E = {
        draft: '<span class="badge st-menunggu">Draft</span>',
        published: '<span class="badge st-selesai">Published</span>',
        arsip: '<span class="badge st-proses">Arsip</span>',
      };
      list.innerHTML = (state.eventsAdmin).map((e) => `
        <div class="mini-item">
          ${e.media_id ? `<img src="/api/media/${encodeURIComponent(e.media_id)}" alt="Gambar ${esc(e.judul)}" style="height:72px;max-width:140px;object-fit:cover;border-radius:8px;display:block;margin-bottom:6px;">` : ""}
          <strong>${esc(e.judul)}</strong> ${STATUS_E[e.status] || ""}
          <span class="sub">- ${esc(e.tanggal_mulai)}${e.tanggal_selesai ? " s.d. " + esc(e.tanggal_selesai) : ""}${e.lokasi ? " - " + esc(e.lokasi) : ""}</span>
          <div style="margin-top:6px;">
            ${e.status !== "published" ? `<button class="btn ghost small" data-ev="pub" data-id="${e.id}">Publikasikan</button>` : ""}
            ${e.status !== "arsip" ? `<button class="btn ghost small" data-ev="arsip" data-id="${e.id}">Arsipkan</button>` : ""}
            <button class="btn ghost small" data-ev="edit" data-id="${e.id}">Edit</button>
            <button class="btn danger small" data-ev="del" data-id="${e.id}">Hapus</button>
          </div>
        </div>`).join("");
      list.querySelectorAll("button[data-ev]").forEach((btn) => {
        btn.addEventListener("click", async () => {
          const id = Number(btn.dataset.id);
          const act = btn.dataset.ev;
          try {
            if (act === "del") {
              if (!confirm("Hapus event ini? (gunakan 'Arsipkan' bila hanya ingin menyembunyikan)")) return;
              await upa.api(`/api/admin/events/${id}`, { method: "DELETE" }, null);
            } else if (act === "edit") {
              mulaiEditEvent(id);
              return;
            } else {
              await upa.api(`/api/admin/events/${id}`, {
                method: "PATCH", body: JSON.stringify({ status: act === "pub" ? "published" : "arsip" }),
              }, null);
            }
            loadEventsAdmin();
          } catch (err) { alert("Gagal: " + err.message); }
        });
      });
    } catch (e) { /* api() */ }
  }

  function mulaiEditEvent(id) {
    const ev = (state.eventsAdmin || []).find((x) => x.id === id);
    if (!ev) return;
    eventEditId = ev.id;
    eventHapusGambar = false;
    document.getElementById("e-judul").value = ev.judul || "";
    document.getElementById("e-mulai").value = ev.tanggal_mulai || "";
    document.getElementById("e-selesai").value = ev.tanggal_selesai || "";
    document.getElementById("e-lokasi").value = ev.lokasi || "";
    document.getElementById("e-deskripsi").value = ev.deskripsi || "";
    document.getElementById("e-status").value = ev.status || "draft";
    document.getElementById("e-file").value = "";
    if (ev.media_id) {
      const pv = document.getElementById("e-preview");
      pv.src = "/api/media/" + encodeURIComponent(ev.media_id);
      pv.classList.remove("hidden");
      document.getElementById("e-hapus-gambar").classList.remove("hidden");
    } else {
      sembunyikanPratinjau();
    }
    document.getElementById("e-add").textContent = "Simpan Perubahan";
    document.getElementById("e-batal-edit").parentElement.classList.remove("hidden");
    document.getElementById("kw-event-card").scrollIntoView({ behavior: "smooth", block: "start" });
    setMsg(document.getElementById("e-msg"),
      `Mengedit "${ev.judul}". Pilih file baru untuk mengganti gambar, atau simpan langsung bila tetap.`, "info");
  }

  document.getElementById("e-batal-edit").addEventListener("click", () => {
    resetFormEvent();
    setMsg(document.getElementById("e-msg"), "Edit dibatalkan.", "info");
  });

  document.getElementById("e-add").addEventListener("click", async () => {
    const msg = document.getElementById("e-msg");
    const judul = document.getElementById("e-judul").value.trim();
    const mulai = document.getElementById("e-mulai").value;
    if (judul.length < 2) { setMsg(msg, "Isi judul event.", "err"); return; }
    if (!mulai) { setMsg(msg, "Isi tanggal mulai event.", "err"); return; }
    setMsg(msg, eventEditId ? "Menyimpan perubahan..." : "Menyimpan event...", "info");
    try {
      let mediaId = undefined; // undefined = jangan ubah gambar lama (mode edit)
      const fileEl = document.getElementById("e-file");
      if (fileEl.files[0]) {
        setMsg(msg, "Mengunggah gambar...", "info");
        mediaId = await unggahGambarEvent(fileEl.files[0]);
      } else if (eventEditId && eventHapusGambar) {
        mediaId = null;
      }
      const body = {
        judul,
        deskripsi: document.getElementById("e-deskripsi").value.trim() || null,
        tanggal_mulai: mulai,
        tanggal_selesai: document.getElementById("e-selesai").value || null,
        lokasi: document.getElementById("e-lokasi").value.trim() || null,
        status: document.getElementById("e-status").value,
      };
      if (eventEditId) {
        if (mediaId !== undefined) body.media_id = mediaId;
        await upa.api(`/api/admin/events/${eventEditId}`, {
          method: "PATCH", body: JSON.stringify(body),
        }, null);
      } else {
        body.media_id = mediaId === undefined ? null : mediaId;
        await upa.api("/api/admin/events", { method: "POST", body: JSON.stringify(body) });
      }
      let pesan = "Event tersimpan.";
      if (eventEditId) {
        if (mediaId === undefined) pesan = "Perubahan tersimpan. Gambar lama tetap dipakai.";
        else if (mediaId === null) pesan = "Perubahan tersimpan. Gambar lama dilepas.";
        else pesan = "Perubahan tersimpan. Gambar kegiatan diperbarui.";
      }
      setMsg(msg, pesan, "ok");
      resetFormEvent();
      loadEventsAdmin();
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });
  A.registerLoader("beranda", loadBeranda);
  A.refreshers.push(loadBeranda);

  // ============================================================
  // 8b. STRUKTUR KEPENGURUSAN + GRAFIK STATISTIK (beranda)
  // ============================================================
  function isiOpsiFoto(sel) {
    if (!sel) return;
    const cur = sel.value;
    sel.innerHTML = '<option value="">Tanpa foto</option>' +
      (state.mediaList || []).map((m) =>
        `<option value="${m.id}">${esc(m.nama)} (${Math.round(m.ukuran / 1024)} KB)</option>`).join("");
    sel.value = cur;
  }

  let strukturEditId = null;

  async function loadStruktur() {
    try {
      const data = await upa.api("/api/admin/struktur");
      const items = data.items || [];
      isiOpsiFoto(document.getElementById("sk-foto"));
      const tbody = document.getElementById("struktur-tbody");
      tbody.innerHTML = items.map((s, i) => `
        <tr>
          <td>${i + 1}</td>
          <td>${esc(s.nama)}</td>
          <td>${esc(s.jabatan)}</td>
          <td>Tingkat ${s.level || 1}</td>
          <td>${esc(s.unit || "-")}</td>
          <td>${s.foto_media_id ? `<img src="/api/media/${encodeURIComponent(s.foto_media_id)}" alt="" style="height:34px;border-radius:6px;">` : "-"}</td>
          <td>${s.aktif ? '<span class="badge st-selesai">Ya</span>' : '<span class="badge st-menunggu">Sembunyi</span>'}</td>
          <td>
            <button class="btn ghost small" data-sk="atas" data-id="${s.id}" title="Naikkan urutan">&uarr;</button>
            <button class="btn ghost small" data-sk="bawah" data-id="${s.id}" title="Turunkan urutan">&darr;</button>
          </td>
          <td>
            <button class="btn ghost small" data-sk="edit" data-id="${s.id}">Edit</button>
            <button class="btn ghost small" data-sk="hapus" data-id="${s.id}">Hapus</button>
          </td>
        </tr>`).join("");
      document.getElementById("struktur-empty").classList.toggle("hidden", items.length > 0);
      tbody.querySelectorAll("button[data-sk]").forEach((b) => {
        b.addEventListener("click", () => aksiStruktur(b.dataset.sk, Number(b.dataset.id)));
      });
    } catch (e) { /* api() */ }
  }

  async function aksiStruktur(aksi, id) {
    const msg = document.getElementById("sk-msg");
    try {
      if (aksi === "atas" || aksi === "bawah") {
        await upa.api(`/api/admin/struktur/${id}/geser?arah=${aksi}`, { method: "POST" });
        await loadStruktur();
      } else if (aksi === "edit") {
        const data = await upa.api("/api/admin/struktur");
        const s = (data.items || []).find((x) => x.id === id);
        if (!s) throw new Error("Anggota tidak ditemukan.");
        strukturEditId = id;
        document.getElementById("sk-nama").value = s.nama;
        document.getElementById("sk-jabatan").value = s.jabatan;
        document.getElementById("sk-unit").value = s.unit || "";
        document.getElementById("sk-level").value = String(s.level || 1);
        isiOpsiFoto(document.getElementById("sk-foto"));
        document.getElementById("sk-foto").value = s.foto_media_id || "";
        document.getElementById("sk-aktif").checked = !!s.aktif;
        document.getElementById("sk-add").textContent = "Simpan Perubahan";
        setMsg(msg, "Mode edit: ubah data lalu klik Simpan Perubahan.", "info");
      } else if (aksi === "hapus") {
        if (!confirm("Hapus anggota kepengurusan ini?")) return;
        await upa.api(`/api/admin/struktur/${id}`, { method: "DELETE" });
        setMsg(msg, "Anggota kepengurusan dihapus.", "ok");
        await loadStruktur();
      }
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  }

  document.getElementById("sk-auto").addEventListener("click", async () => {
    const msg = document.getElementById("sk-msg");
    if (!confirm("Susun tingkat SEMUA anggota otomatis dari jabatan?\nKetua/Kepala = 1, Wakil/Sekretaris/Bendahara = 2, Koordinator/Bidang = 3, lainnya = 4.")) return;
    setMsg(msg, "Menyusun tingkat...", "info");
    try {
      const r = await upa.api("/api/admin/struktur/auto-level", { method: "POST" }, null);
      setMsg(msg, `Tingkat disusun otomatis (${r.diubah} anggota diperbarui). Beranda kini menampilkan susunan bertingkat - sesuaikan bila ada yang kurang pas.`, "ok");
      await loadStruktur();
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });

  document.getElementById("sk-add").addEventListener("click", async () => {
    const msg = document.getElementById("sk-msg");
    const nama = document.getElementById("sk-nama").value.trim();
    const jabatan = document.getElementById("sk-jabatan").value.trim();
    if (!nama || !jabatan) { setMsg(msg, "Nama dan jabatan wajib diisi.", "err"); return; }
    const body = JSON.stringify({
      nama,
      jabatan,
      unit: document.getElementById("sk-unit").value.trim() || null,
      level: Number(document.getElementById("sk-level").value || "1"),
      foto_media_id: document.getElementById("sk-foto").value
        ? Number(document.getElementById("sk-foto").value) : null,
      aktif: document.getElementById("sk-aktif").checked,
    });
    setMsg(msg, "Menyimpan...", "info");
    try {
      if (strukturEditId) {
        await upa.api(`/api/admin/struktur/${strukturEditId}`, { method: "PATCH", body });
        strukturEditId = null;
        document.getElementById("sk-add").textContent = "+ Tambah Anggota";
        setMsg(msg, "Perubahan tersimpan.", "ok");
      } else {
        await upa.api("/api/admin/struktur", { method: "POST", body });
        setMsg(msg, "Anggota kepengurusan ditambahkan.", "ok");
      }
      document.getElementById("sk-nama").value = "";
      document.getElementById("sk-jabatan").value = "";
      document.getElementById("sk-unit").value = "";
      document.getElementById("sk-level").value = "1";
      document.getElementById("sk-foto").value = "";
      document.getElementById("sk-aktif").checked = true;
      await loadStruktur();
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });

  document.getElementById("sk-save-teks").addEventListener("click", async () => {
    const msg = document.getElementById("sk-teks-msg");
    setMsg(msg, "Menyimpan...", "info");
    try {
      for (const [key, id] of [["judul_struktur", "sk-judul"], ["deskripsi_struktur", "sk-desk"]]) {
        await upa.api("/api/admin/beranda", {
          method: "PUT",
          body: JSON.stringify({ key, value: document.getElementById(id).value, status: "published" }),
        });
      }
      setMsg(msg, "Judul & deskripsi bagian kepengurusan tersimpan.", "ok");
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });

  let grafikEditId = null;

  async function loadGrafik() {
    try {
      const data = await upa.api("/api/admin/grafik");
      const items = data.items || [];
      const otomatis = data.otomatis || {};
      const kosong = document.getElementById("grafik-empty");
      kosong.classList.remove("hidden");
      const otomatisTxt = Object.keys(otomatis).length
        ? ` Data otomatis dari sistem (tahun belum diisi manual): ${Object.keys(otomatis).sort().map((k) => `${k}=${otomatis[k]}`).join(", ")}.`
        : " Data otomatis dari sistem belum ada (belum ada pendaftaran).";
      kosong.innerHTML = items.length
        ? `<span>Data manual: ${items.length} baris.</span>${esc(otomatisTxt)}`
        : `<span>Belum ada data grafik manual.</span>${esc(otomatisTxt)}`;
      const tbody = document.getElementById("grafik-tbody");
      tbody.innerHTML = items.map((g, i) => `
        <tr>
          <td>${i + 1}</td>
          <td>${esc(g.label)}</td>
          <td>${g.nilai}</td>
          <td>${esc(g.keterangan || "-")}</td>
          <td>
            <button class="btn ghost small" data-gk="atas" data-id="${g.id}" title="Naikkan urutan">&uarr;</button>
            <button class="btn ghost small" data-gk="bawah" data-id="${g.id}" title="Turunkan urutan">&darr;</button>
          </td>
          <td>
            <button class="btn ghost small" data-gk="edit" data-id="${g.id}">Edit</button>
            <button class="btn ghost small" data-gk="hapus" data-id="${g.id}">Hapus</button>
          </td>
        </tr>`).join("");
      tbody.querySelectorAll("button[data-gk]").forEach((b) => {
        b.addEventListener("click", () => aksiGrafik(b.dataset.gk, Number(b.dataset.id)));
      });
    } catch (e) { /* api() */ }
  }

  async function aksiGrafik(aksi, id) {
    const msg = document.getElementById("gk-msg");
    try {
      if (aksi === "atas" || aksi === "bawah") {
        await upa.api(`/api/admin/grafik/${id}/geser?arah=${aksi}`, { method: "POST" });
        await loadGrafik();
      } else if (aksi === "edit") {
        const data = await upa.api("/api/admin/grafik");
        const g = (data.items || []).find((x) => x.id === id);
        if (!g) throw new Error("Data tidak ditemukan.");
        grafikEditId = id;
        document.getElementById("gk-label").value = g.label;
        document.getElementById("gk-nilai").value = g.nilai;
        document.getElementById("gk-ket").value = g.keterangan || "";
        document.getElementById("gk-add").textContent = "Simpan Perubahan";
        setMsg(msg, "Mode edit: ubah data lalu klik Simpan Perubahan.", "info");
      } else if (aksi === "hapus") {
        if (!confirm("Hapus titik data ini dari grafik?")) return;
        await upa.api(`/api/admin/grafik/${id}`, { method: "DELETE" });
        setMsg(msg, "Titik data dihapus.", "ok");
        await loadGrafik();
      }
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  }

  document.getElementById("gk-add").addEventListener("click", async () => {
    const msg = document.getElementById("gk-msg");
    const label = document.getElementById("gk-label").value.trim();
    const nilai = Number(document.getElementById("gk-nilai").value || "0");
    if (!label) { setMsg(msg, "Label wajib diisi (mis. 2025).", "err"); return; }
    if (!Number.isFinite(nilai) || nilai < 0) { setMsg(msg, "Nilai harus angka >= 0.", "err"); return; }
    const body = JSON.stringify({
      label,
      nilai,
      keterangan: document.getElementById("gk-ket").value.trim() || null,
    });
    setMsg(msg, "Menyimpan...", "info");
    try {
      if (grafikEditId) {
        await upa.api(`/api/admin/grafik/${grafikEditId}`, { method: "PATCH", body });
        grafikEditId = null;
        document.getElementById("gk-add").textContent = "+ Tambah Data";
        setMsg(msg, "Perubahan tersimpan. Grafik di beranda otomatis menyesuaikan.", "ok");
      } else {
        await upa.api("/api/admin/grafik", { method: "POST", body });
        setMsg(msg, "Titik data ditambahkan dan langsung tampil di beranda.", "ok");
      }
      document.getElementById("gk-label").value = "";
      document.getElementById("gk-nilai").value = "0";
      document.getElementById("gk-ket").value = "";
      await loadGrafik();
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });

  document.getElementById("gk-save-teks").addEventListener("click", async () => {
    const msg = document.getElementById("gk-teks-msg");
    setMsg(msg, "Menyimpan...", "info");
    try {
      const pairs = [
        ["judul_grafik", document.getElementById("gk-judul").value],
        ["deskripsi_grafik", document.getElementById("gk-desk").value],
        ["grafik_jenis", document.getElementById("gk-jenis").value],
      ];
      for (const [key, value] of pairs) {
        await upa.api("/api/admin/beranda", {
          method: "PUT", body: JSON.stringify({ key, value, status: "published" }),
        });
      }
      setMsg(msg, "Pengaturan tampilan grafik tersimpan.", "ok");
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });

  // ---- impor massal data grafik (tempel teks / unggah CSV) ----
  function parseBarisGrafik(teks) {
    const items = [];
    const baris = String(teks || "").split(/\r?\n/).map((b) => b.trim()).filter(Boolean);
    for (const b of baris) {
      const bagian = b.split(/[;\t]|,(?=\s*\d+\s*(;|$|\t))\s*/).map((x) => x.trim());
      const label = (bagian[0] || "").replace(/^["']|["']$/g, "");
      const nilai = Number((bagian[1] || "").replace(/[^0-9-]/g, ""));
      const ket = (bagian[2] || "").trim();
      if (!label || !Number.isFinite(nilai) || nilai < 0) continue;
      items.push({ label, nilai, keterangan: ket || null });
    }
    return items;
  }

  async function imporGrafik(modeOverride) {
    const msg = document.getElementById("gk-impor-msg");
    const teks = document.getElementById("gk-impor-teks").value;
    const fileEl = document.getElementById("gk-impor-file");
    let items = parseBarisGrafik(teks);
    if (!items.length && fileEl.files && fileEl.files[0]) {
      const isi = await fileEl.files[0].text();
      items = parseBarisGrafik(isi);
    }
    if (!items.length) {
      setMsg(msg, "Tidak ada baris data valid. Format: label;nilai;keterangan (satu baris per data).", "err");
      return;
    }
    const mode = modeOverride || document.getElementById("gk-mode").value;
    setMsg(msg, `Mengimpor ${items.length} baris (${mode})...`, "info");
    try {
      const r = await upa.api("/api/admin/grafik/impor", {
        method: "POST",
        body: JSON.stringify({ items, mode }),
      });
      setMsg(msg,
        `Impor selesai: ${r.ditambahkan} baris ditambahkan${r.dihapus ? `, ${r.dihapus} baris lama diganti` : ""}. Grafik beranda otomatis memuat data ini.`,
        "ok");
      document.getElementById("gk-impor-teks").value = "";
      fileEl.value = "";
      await loadGrafik();
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  }
  document.getElementById("gk-impor").addEventListener("click", () => imporGrafik());
  document.getElementById("gk-impor-file").addEventListener("change", async (e) => {
    if (e.target.files && e.target.files[0] && !document.getElementById("gk-impor-teks").value.trim()) {
      await imporGrafik();
    }
  });

  // ============================================================
  // 9. LAPORAN & EKSPOR DATA
  // ============================================================
  function unduhEkspor(format) {
    const msg = document.getElementById("x-msg");
    const tipe = document.getElementById("x-tipe").value;
    const params = new URLSearchParams({ format, tipe });
    const pairs = [
      ["date_from", "x-from"], ["date_to", "x-to"],
      ["fakultas", "x-fakultas"], ["status_pengguna", "x-statuspengguna"],
      ["jenis_layanan", "x-layanan"], ["status", "x-status"],
      ["risiko", "x-risiko"], ["petugas_id", "x-konselor"],
    ];
    pairs.forEach(([q, id]) => {
      const v = document.getElementById(id).value;
      if (v) params.set(q, v);
    });
    setMsg(msg, "Menyiapkan unduhan...", "info");
    const t = localStorage.getItem("upa_admin_token");
    fetch("/api/admin/export/data?" + params.toString(), {
      headers: { Authorization: "Bearer " + t },
    }).then(async (res) => {
      if (!res.ok) {
        const d = await res.json().catch(() => ({}));
        throw new Error(d.detail || "Ekspor gagal.");
      }
      const blob = await res.blob();
      const a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = (tipe === "registrations" ? "data_pengguna"
        : tipe === "konseling" ? "riwayat_konseling" : "statistik") + "." + format;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(a.href);
      setMsg(msg, "Unduhan dimulai. Ekspor tercatat di log audit.", "ok");
    }).catch((err) => setMsg(msg, "Gagal: " + err.message, "err"));
  }
  document.getElementById("x-unduh-xlsx").addEventListener("click", () => unduhEkspor("xlsx"));
  document.getElementById("x-unduh-csv").addEventListener("click", () => unduhEkspor("csv"));

  async function loadEkspor() {
    // isi pilihan konselor (petugas + konselor akun)
    try {
      const data = await upa.api("/api/admin/petugas");
      const sel = document.getElementById("x-konselor");
      const cur = sel.value;
      sel.innerHTML = '<option value="">Semua konselor</option>' +
        (data.items || []).filter((p) => p.aktif).map((p) =>
          `<option value="${p.id}">${esc(p.nama)}</option>`).join("");
      sel.value = cur;
    } catch (e) { /* api() */ }
  }
  A.registerLoader("ekspor", loadEkspor);

  // ============================================================
  // 10. PENGATURAN AKUN & LOG AUDIT
  // ============================================================
  // Ganti sandi: modal dari tombol topbar "Ganti Sandi".
  const spBackdrop = document.getElementById("sp-backdrop");
  document.getElementById("sp-open").addEventListener("click", () => {
    document.getElementById("sp-lama").value = "";
    document.getElementById("sp-baru").value = "";
    const msg = document.getElementById("sp-msg");
    msg.textContent = ""; msg.className = "form-msg";
    spBackdrop.classList.remove("hidden");
  });
  document.getElementById("sp-close").addEventListener("click", () =>
    spBackdrop.classList.add("hidden"));
  spBackdrop.addEventListener("click", (e) => {
    if (e.target === spBackdrop) spBackdrop.classList.add("hidden");
  });

  document.getElementById("sp-save").addEventListener("click", async () => {
    const msg = document.getElementById("sp-msg");
    const lama = document.getElementById("sp-lama").value;
    const baru = document.getElementById("sp-baru").value;
    if (baru.length < 8) { setMsg(msg, "Kata sandi baru minimal 8 karakter.", "err"); return; }
    setMsg(msg, "Menyimpan...", "info");
    try {
      await upa.api("/api/admin/password", {
        method: "PATCH", body: JSON.stringify({ password_lama: lama, password_baru: baru }),
      });
      document.getElementById("sp-lama").value = "";
      document.getElementById("sp-baru").value = "";
      setMsg(msg, "Kata sandi berhasil diperbarui.", "ok");
      setTimeout(() => spBackdrop.classList.add("hidden"), 900);
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });

  async function loadAudit() {
    if (state.role !== "admin") return;
    try {
      const data = await upa.api("/api/admin/audit?limit=150");
      const tbody = document.getElementById("audit-tbody");
      tbody.innerHTML = data.items.map((a) => `
        <tr>
          <td>${fmtDate(a.waktu)}</td>
          <td>${esc(a.aktor)}</td>
          <td>${esc(a.role)}</td>
          <td>${esc(a.aksi)}</td>
          <td>${esc(a.target || "-")}</td>
          <td>${esc(a.detail || "-")}</td>
        </tr>`).join("");
      document.getElementById("audit-empty").classList.toggle("hidden", data.items.length > 0);
    } catch (e) { /* api() */ }
  }
  A.registerLoader("audit", loadAudit);
  A.refreshers.push(loadAudit);

  // ============================================================
  // 10b. INTEGRASI WHATSAPP (status + uji kirim)
  // ============================================================
  async function loadWaStatus() {
    const prov = document.getElementById("wa-provider");
    if (!prov) return;
    try {
      const st = await upa.api("/api/admin/wa-status", {}, null);
      prov.textContent = st.provider === "fonnte" ? "Fonnte (gateway WhatsApp)"
        : st.provider === "mock" ? "Mock/demo (log server)" : st.provider;
      const badge = document.getElementById("wa-status-badge");
      const aktif = st.provider === "fonnte" && st.terdaftar;
      badge.innerHTML = aktif
        ? '<span class="badge st-selesai">Siap kirim</span>'
        : '<span class="badge st-menunggu">Belum terdaftar</span>';
      document.getElementById("wa-ket").textContent = st.keterangan || "";
    } catch (e) { /* api() */ }
  }
  A.refreshers.push(loadWaStatus);

  document.getElementById("wa-test-btn").addEventListener("click", async () => {
    const msg = document.getElementById("wa-msg");
    const nomor = document.getElementById("wa-test-nomor").value.trim();
    if (!nomor) { setMsg(msg, "Isi nomor WhatsApp tujuan uji.", "err"); return; }
    const btn = document.getElementById("wa-test-btn");
    btn.disabled = true;
    setMsg(msg, "Mengirim pesan uji...", "info");
    try {
      const r = await upa.api("/api/admin/wa-test", {
        method: "POST", body: JSON.stringify({ nomor }),
      }, null);
      setMsg(msg, (r.terkirim ? "Terkirim: " : "Gagal: ") + (r.keterangan || ""),
        r.terkirim ? "ok" : "err");
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
    finally { btn.disabled = false; }
  });

  // ---------- mulai router setelah semua loader terdaftar ----------
  A.startRouter();
  loadWaStatus(); // isi status integrasi WhatsApp sejak halaman dibuka
})();
