/* Dashboard admin v2 - UPA BK UTM
   Bagian 1: router, dashboard, antrean & penjadwalan, kalender, pengingat,
   data pengguna + detail kasus, petugas tanpa akun. */
(function () {
  const token = localStorage.getItem("upa_admin_token");
  if (!token) { location.href = "/admin-login.html"; return; }

  const STATUS_LABELS = {
    menunggu_ditinjau: "Menunggu Peninjauan",
    menunggu_penjadwalan: "Menunggu Penjadwalan",
    sedang_diproses: "Sedang Diproses",
    dijadwalkan: "Terjadwal",
    sedang_berlangsung: "Sedang Berlangsung",
    selesai: "Selesai",
    perlu_tindak_lanjut: "Membutuhkan Tindak Lanjut",
    perlu_ditinjau_segera: "Urgent (Krisis)",
    dibatalkan: "Dibatalkan",
  };
  const STATUS_ORDER = [
    "perlu_ditinjau_segera", "menunggu_ditinjau", "menunggu_penjadwalan",
    "sedang_diproses", "dijadwalkan", "sedang_berlangsung", "selesai",
    "perlu_tindak_lanjut", "dibatalkan",
  ];
  const JADWAL_STATUS_LABEL = {
    terjadwal: "Terjadwal", selesai: "Selesai", dibatalkan: "Dibatalkan", ditunda: "Ditunda",
  };
  const JADWAL_BADGE_CLASS = {
    terjadwal: "st-jadwal", selesai: "st-selesai", dibatalkan: "st-menunggu", ditunda: "st-proses",
  };
  const URGENSI_BADGE = {
    darurat: '<span class="badge urg-badge-darurat">URGENT</span>',
    tinggi: '<span class="badge urg-badge-tinggi">TINGGI</span>',
    normal: '<span class="badge urg-badge-normal">NORMAL</span>',
  };
  const RISIKO_BADGE = {
    berat: '<span class="badge urg-badge-darurat">Risiko Berat</span>',
    sedang: '<span class="badge urg-badge-tinggi">Risiko Sedang</span>',
    ringan: '<span class="badge urg-badge-normal">Risiko Ringan</span>',
    belum_skrining: '<span class="badge st-menunggu">Belum Skrining</span>',
  };

  // ---- state bersama lintas modul ----
  const state = {
    role: localStorage.getItem("upa_admin_role") || "admin",
    page: 1,
    petugasList: [],
    konselorList: [],
    mediaList: [],
    berandaData: null,
    weekAnchor: null,
    monthAnchor: null,
    schedView: "minggu",
    schedRegId: null,
    schedEditId: null,
    remindData: null,
    antreanRisiko: "semua",
    notifiedSesi: new Set(),
    loaders: {},     // menu -> fn
    editAdminId: null,
  };

  const refreshers = [];
  function refreshAll() { refreshers.forEach((f) => { try { f(); } catch (e) { /* lanjut */ } }); }

  window.UPA_A = {
    state, STATUS_LABELS, STATUS_ORDER, JADWAL_STATUS_LABEL, JADWAL_BADGE_CLASS,
    URGENSI_BADGE, RISIKO_BADGE, refreshers, refreshAll,
    registerLoader(menu, fn) { state.loaders[menu] = fn; },
    startRouter: router,
    setStatusOptions(selectEl, includeAll) {
      selectEl.innerHTML = (includeAll ? '<option value="">Semua status</option>' : "") +
        STATUS_ORDER.map((s) => `<option value="${s}">${STATUS_LABELS[s]}</option>`).join("");
    },
    openDetail: (id) => openDetail(id),
    openSchedModal: (id) => openSchedModal(id),
    escapeHtml: upa.escapeHtml,
  };

  const esc = upa.escapeHtml;
  const fmtDate = upa.fmtDate;
  function setMsg(el, text, type) {
    if (!el) return;
    el.textContent = text;
    el.className = "form-msg show " + (type === "err" ? "error" : type || "info");
  }

  // ---------- RBAC tampilan menu (hub 6 tombol) ----------
  function applyRoleMenus() {
    const sembunyikanHub = (keys) => keys.forEach((k) => {
      const b = document.querySelector(`.hub-card[data-hub="${k}"]`);
      if (b) b.classList.add("hidden");
    });
    if (state.role === "pengelola_konten") {
      sembunyikanHub(["dashboard", "antrean", "pengguna", "laporan", "statistik"]);
    }
    if (state.role === "admin_layanan") {
      // boleh semua kecuali manajemen admin; log audit khusus super admin
      const tab = document.querySelector('#tabs-pengguna [data-gtab="admin"]');
      if (tab) tab.classList.add("hidden");
    }
    // Elemen generik berpenanda data-role hanya untuk role tertentu
    document.querySelectorAll("[data-role]").forEach((el) => {
      if (el.dataset.role !== state.role) el.classList.add("hidden");
    });
    if (document.getElementById("hub-salam")) {
      document.getElementById("hub-salam").textContent =
        `Selamat datang${state.nama ? ", " + state.nama : ""}. Pilih pengaturan yang ingin dibuka.`;
    }
  }

  // ---------- router hash (hub + grup menu) ----------
  const GROUPS = {
    dashboard: ["dashboard"],
    antrean: ["antrean"],
    pengguna: ["pengguna", "konselor", "admin", "audit"],
    laporan: ["laporan", "tindaklanjut"],
    statistik: ["statistik", "ekspor"],
    beranda: ["beranda"],
  };
  const MENU_GROUP = {
    dashboard: "dashboard", antrean: "antrean",
    pengguna: "pengguna", konselor: "pengguna", admin: "pengguna", audit: "pengguna",
    laporan: "laporan", tindaklanjut: "laporan",
    statistik: "statistik", ekspor: "statistik",
    beranda: "beranda",
  };
  const TERLARANG_PENGELOLA = new Set(["dashboard", "antrean", "pengguna", "konselor", "admin", "audit", "laporan", "tindaklanjut", "statistik", "ekspor"]);

  function menuAwal() {
    return state.role === "pengelola_konten" ? "beranda" : "hub";
  }

  function openMenu(menu) {
    const hub = document.getElementById("menu-hub");
    const backBar = document.getElementById("back-bar");
    document.querySelectorAll(".menu-panel").forEach((p) => p.classList.add("hidden"));
    document.querySelectorAll(".group-tabs").forEach((t) => t.classList.add("hidden"));
    const grup = MENU_GROUP[menu];
    if (grup) {
      hub.classList.add("hidden");
      if (backBar) backBar.classList.remove("hidden");
      const tabsEl = document.getElementById("tabs-" + grup);
      if (tabsEl && GROUPS[grup].length > 1) tabsEl.classList.remove("hidden");
      document.querySelectorAll(`#tabs-${grup} [data-gtab]`).forEach((b) =>
        b.classList.toggle("active", b.dataset.gtab === menu));
      const panel = document.getElementById("menu-" + menu);
      if (panel) panel.classList.remove("hidden");
    } else {
      hub.classList.remove("hidden");
      if (backBar) backBar.classList.add("hidden");
    }
    const loader = state.loaders[menu];
    if (loader) loader();
  }

  function router() {
    let hash = (location.hash || "#" + menuAwal()).slice(1);
    if (hash === "hub" || !MENU_GROUP[hash]) hash = menuAwal();
    if (state.role === "pengelola_konten" && TERLARANG_PENGELOLA.has(hash)) hash = "beranda";
    if (state.role === "admin_layanan" && hash === "admin") hash = "pengguna";
    openMenu(hash);
  }
  window.addEventListener("hashchange", router);

  function kembaliKeHub() {
    if (location.hash) history.replaceState(null, "", location.pathname + location.search);
    openMenu("hub");
  }
  window.UPA_A.kembaliKeHub = kembaliKeHub;

  // ---------- penghubangan tombol navigasi (hub, tab grup, kembali) ----------
  document.querySelectorAll(".hub-card[data-hub]").forEach((b) => {
    b.addEventListener("click", () => { location.hash = "#" + b.dataset.hub; });
  });
  document.querySelectorAll(".group-tabs [data-gtab]").forEach((b) => {
    b.addEventListener("click", () => { location.hash = "#" + b.dataset.gtab; });
  });
  const btnKembali = document.getElementById("btn-kembali");
  if (btnKembali) btnKembali.addEventListener("click", kembaliKeHub);

  // ---------- sesi & header ----------
  async function boot() {
    try {
      const me = await upa.api("/api/admin/me");
      document.getElementById("admin-name").textContent =
        (me.nama_lengkap || me.username) + " - " + (me.role_label || me.role);
      state.role = me.role;
      state.nama = me.nama_lengkap || me.username;
      localStorage.setItem("upa_admin_role", me.role);
    } catch (e) { return; }
    applyRoleMenus();
    router();
    document.getElementById("logout-btn").addEventListener("click", async () => {
      try { await fetch("/api/admin/logout", { method: "POST" }); } catch (e) { /* abaikan */ }
      localStorage.removeItem("upa_admin_token");
      localStorage.removeItem("upa_admin_name");
      localStorage.removeItem("upa_admin_role");
      location.href = "/admin-login.html";
    });
    document.getElementById("detail-close").addEventListener("click", () =>
      document.getElementById("detail-backdrop").classList.add("hidden"));
    document.getElementById("detail-backdrop").addEventListener("click", (e) => {
      if (e.target === e.currentTarget) e.currentTarget.classList.add("hidden");
    });
  }

  // ============================================================
  // 1. DASHBOARD
  // ============================================================
  async function loadDashboard() {
    try {
      const d = await upa.api("/api/admin/dashboard");
      const risiko = d.per_tingkat_risiko;
      const cards = [
        { num: d.total_pengguna, lbl: "Total pengguna terdaftar" },
        { num: `${d.total_mahasiswa} / ${d.total_dosen}`, lbl: "Mahasiswa / Dosen" },
        { num: d.total_permintaan_konseling, lbl: "Permintaan konseling" },
        { num: d.antrean_aktif, lbl: "Antrean aktif" },
        { num: d.konseling_selesai, lbl: "Konseling selesai" },
        { num: d.perlu_tindak_lanjut, lbl: "Perlu tindak lanjut", urgent: d.perlu_tindak_lanjut > 0 },
        { num: d.jadwal_hari_ini, lbl: "Jadwal hari ini" },
        { num: d.jadwal_mendatang, lbl: "Jadwal mendatang" },
      ];
      document.getElementById("dash-stats").innerHTML = cards.map((c) =>
        `<div class="stat-card${c.urgent ? " urgent" : ""}">
           <div class="num">${c.num}</div><div class="lbl">${c.lbl}</div></div>`).join("")
        + `<div class="stat-card" style="grid-column:1/-1;">
             <div class="lbl">Tingkat risiko: Ringan <strong>${risiko.ringan}</strong> - Sedang <strong>${risiko.sedang}</strong> - Berat <strong>${risiko.berat}</strong> - Belum skrining <strong>${risiko.belum_skrining}</strong></div>
           </div>`;

      document.getElementById("dash-jadwal").innerHTML = d.jadwal_terdekat.length
        ? d.jadwal_terdekat.map((j) => `<div class="mini-item">
            <strong>${esc(j.nama)}</strong> - ${esc(upa.fmtDateOnly(j.tanggal))}, ${esc(j.jam_mulai)} WIB<br>
            <span class="sub">${esc(j.metode)}${j.lokasi ? " - " + esc(j.lokasi) : ""} - Konselor: ${esc(j.konselor || "-")}</span></div>`).join("")
        : '<p class="sub">Belum ada jadwal mendatang.</p>';

      document.getElementById("dash-antrean").innerHTML = d.antrean_prioritas.length
        ? d.antrean_prioritas.map((it) => `<div class="mini-item">
            ${RISIKO_BADGE[it.tingkat_risiko] || ""} <strong>${esc(it.nama)}</strong> (${esc(it.identitas)})
            - ${esc(it.jenis_layanan)}<br>
            <span class="sub">${esc(it.fakultas)} - ${upa.badgeStatus(it.status, it.status_label || STATUS_LABELS[it.status])}</span>
            <button class="btn ghost small" data-open="${it.registration_id}" style="margin-top:6px;">Tinjau</button></div>`).join("")
        : '<p class="sub">Antrean kosong. Bagus!</p>';

      document.getElementById("dash-terbaru").innerHTML = d.antrean_terbaru.length
        ? d.antrean_terbaru.map((r) => `<div class="mini-item">
            <strong>${esc(r.nama)}</strong> - ${esc(r.fakultas)} - ${esc(r.jenis_layanan)}
            <span class="sub" style="float:right;">${fmtDate(r.created_at)}</span></div>`).join("")
        : '<p class="sub">Belum ada pendaftaran.</p>';

      document.querySelectorAll("#menu-dashboard button[data-open]").forEach((btn) => {
        btn.addEventListener("click", () => openDetail(Number(btn.dataset.open)));
      });
    } catch (e) { /* ditangani api() */ }
  }
  window.UPA_A.registerLoader("dashboard", loadDashboard);
  refreshers.push(loadDashboard);

  // ============================================================
  // 2. ANTREAN & PENJADWALAN (papan kolom per kelompok status)
  // ============================================================
  // Kelompok kolom = sama dengan backend (app/routers/deps.py KELOMPOK_ANTREAN).
  const ANTRIAN_KELOMPOK = [
    { key: "belum_diatur", label: "Belum Diatur", ket: "Belum ditinjau / dijadwalkan" },
    { key: "terjadwal", label: "Terjadwal", ket: "Sudah ada jadwal sesi" },
    { key: "tindak_lanjut", label: "Tindak Lanjut", ket: "Butuh perhatian khusus" },
    { key: "selesai", label: "Selesai", ket: "Penanganan selesai" },
    { key: "dibatalkan", label: "Dibatalkan", ket: "Kasus batal" },
  ];

  async function loadAntrean() {
    try {
      const d = await upa.api("/api/admin/antrean?kategori=semua");
      const labels = Object.fromEntries(
        (d.kelompok_opsi || []).map((k) => [k.value, k.label]));
      const hitungKel = d.kelompok || {};

      // Filter tingkat risiko (urgent / reguler / semua).
      const risiko = state.antreanRisiko;
      const items = (d.items || []).filter((it) => risiko === "urgent"
        ? it.tingkat_risiko === "berat"
        : risiko === "reguler" ? it.tingkat_risiko !== "berat" : true);

      const kartu = (it) => `
        <div class="queue-item urg-${it.tingkat_risiko === "berat" ? "darurat" : it.tingkat_risiko === "sedang" ? "tinggi" : "normal"}">
          <div class="q-main">
            <div class="q-title">${RISIKO_BADGE[it.tingkat_risiko] || ""}
              ${URGENSI_BADGE[it.urgensi_override] ? URGENSI_BADGE[it.urgensi_override] : ""}
              <strong>${esc(it.nama)}</strong> <span class="q-nim">(${esc(it.identitas)})</span></div>
            <div class="q-meta">
              ${esc(it.fakultas)}${it.program_studi ? " - " + esc(it.program_studi) : ""}<br>
              Layanan: ${esc(it.jenis_layanan)} - Status: ${upa.badgeStatus(it.status, it.status_label)}<br>
              ${it.konselor ? `Konselor: ${esc(it.konselor.nama)}` : "Belum ada konselor"}
              ${it.jadwal ? `- Jadwal: ${esc(it.jadwal.tanggal)} ${esc(it.jadwal.jam_mulai)} WIB` : ""}
            </div>
          </div>
          <div class="q-act">
            <button class="btn small" data-open="${it.registration_id}">Tinjau &amp; Atur</button>
          </div>
        </div>`;

      const papan = document.getElementById("antrean-papan");
      papan.innerHTML = ANTRIAN_KELOMPOK.map((kel) => {
        const isi = items.filter((it) => it.kelompok === kel.key);
        const total = hitungKel[kel.key] || 0;
        return `
        <div class="queue-col" data-kelompok="${kel.key}">
          <div class="queue-col-head">
            <div class="queue-col-judul">${esc(labels[kel.key] || kel.label)}
              <span class="q-badge">${total}</span></div>
            <span class="queue-col-ket">${esc(kel.ket)}</span>
          </div>
          <div class="queue-col-body">${
            isi.length ? isi.map(kartu).join("")
              : '<p class="sub queue-kosong">Tidak ada kasus.</p>'
          }</div>
        </div>`;
      }).join("");
      document.getElementById("antrean-empty").classList.toggle("hidden", (d.items || []).length > 0);

      papan.querySelectorAll("button[data-open]").forEach((b) =>
        b.addEventListener("click", () => openDetail(Number(b.dataset.open))));
    } catch (e) { /* api() */ }
  }

  async function ubahPrioritas(rid, nilai) {
    const p = (nilai || "").trim().toLowerCase();
    if (p && !["darurat", "tinggi", "normal"].includes(p)) {
      alert("Nilai prioritas: darurat / tinggi / normal / kosongkan = otomatis.");
      return;
    }
    try {
      await upa.api(`/api/admin/registrations/${rid}/prioritas`, {
        method: "PATCH", body: JSON.stringify({ prioritas: p || null }),
      });
      loadAntrean();
    } catch (e) { alert("Gagal: " + e.message); }
  }

  async function pindahTindakLanjut(rid, catatan) {
    try {
      await upa.api(`/api/admin/registrations/${rid}/tindak-lanjut`, {
        method: "POST", body: JSON.stringify({ catatan: catatan || null }),
      });
      loadAntrean();
    } catch (e) { alert("Gagal: " + e.message); }
  }

  document.getElementById("antrean-risiko").addEventListener("change", (ev) => {
    state.antreanRisiko = ev.target.value || "semua";
    loadAntrean();
  });
  window.UPA_A.registerLoader("antrean", loadAntrean);
  refreshers.push(loadAntrean);

  // ============================================================
  // KALENDER (minggu/bulan) - port dari versi lama
  // ============================================================
  function isoOfUTC(d) {
    return d.getUTCFullYear() + "-" + String(d.getUTCMonth() + 1).padStart(2, "0") + "-" + String(d.getUTCDate()).padStart(2, "0");
  }
  function wibTodayISO() { return isoOfUTC(new Date(Date.now() + 7 * 3600 * 1000)); }
  function addDaysISO(iso, n) {
    const d = new Date(iso + "T00:00:00Z");
    d.setUTCDate(d.getUTCDate() + n);
    return isoOfUTC(d);
  }
  function fmtTanggalID(iso) {
    try {
      return new Date(iso + "T00:00:00Z").toLocaleDateString("id-ID", {
        timeZone: "Asia/Jakarta", day: "numeric", month: "short", year: "numeric",
      });
    } catch (e) { return iso; }
  }

  async function loadWeek() {
    const grid = document.getElementById("week-grid");
    const params = new URLSearchParams();
    if (state.weekAnchor) params.set("start", state.weekAnchor);
    const wkP = document.getElementById("wk-petugas").value;
    if (wkP) params.set("petugas_id", wkP);
    try {
      const data = await upa.api("/api/admin/schedule/week?" + params.toString(), {}, null);
      state.weekAnchor = data.start;
      document.getElementById("wk-label").textContent =
        `${fmtTanggalID(data.start)} s.d. ${fmtTanggalID(data.end)}` +
        (data.total_darurat > 0 ? ` - ${data.total_darurat} sesi kasus DARURAT` : "");
      document.getElementById("wk-empty").classList.toggle("hidden", data.total > 0);
      grid.innerHTML = data.days.map((d) => {
        const items = d.items.map((it) => `
          <div class="wk-item urg-${esc(it.urgensi || "normal")} st-${esc(it.status)}"
               data-reg="${it.registration_id}" title="Klik untuk membuka detail kasus">
            <div class="wk-time">${esc(it.jam_mulai)}-${esc(it.jam_selesai)} WIB</div>
            <div class="wk-nama">${esc(it.nama || "-")}</div>
            <div class="wk-petugas">${it.petugas ? esc(it.petugas.nama) : "tanpa konselor"}</div>
            <div class="wk-meta">${esc(it.metode)}${it.lokasi ? " - " + esc(it.lokasi) : ""}</div>
            <div class="wk-status">${JADWAL_STATUS_LABEL[it.status] || it.status}</div>
          </div>`).join("");
        return `<div class="wk-day${d.is_today ? " wk-today" : ""}">
          <div class="wk-head"><span>${d.hari}</span><span class="wk-tanggal">${fmtTanggalID(d.tanggal)}</span></div>
          <div class="wk-body">${items || '<div class="wk-none">Tidak ada sesi</div>'}</div></div>`;
      }).join("");
      grid.querySelectorAll(".wk-item").forEach((el) => {
        el.addEventListener("click", () => openDetail(Number(el.dataset.reg)));
      });
    } catch (e) {
      grid.innerHTML = `<p class="sub">Gagal memuat jadwal: ${esc(e.message)}</p>`;
    }
  }

  function monthOfISO(iso) { return iso.slice(0, 7); }
  function shiftMonth(ym, n) {
    const [y, m] = ym.split("-").map(Number);
    const d = new Date(Date.UTC(y, m - 1 + n, 1));
    return d.getUTCFullYear() + "-" + String(d.getUTCMonth() + 1).padStart(2, "0");
  }

  async function loadMonth() {
    const grid = document.getElementById("month-grid");
    const params = new URLSearchParams();
    params.set("month", state.monthAnchor || monthOfISO(wibTodayISO()));
    const wkP = document.getElementById("wk-petugas").value;
    if (wkP) params.set("petugas_id", wkP);
    try {
      const data = await upa.api("/api/admin/schedule/month?" + params.toString(), {}, null);
      state.monthAnchor = data.month;
      document.getElementById("mo-label").textContent =
        `${data.label} - ${data.total} sesi` +
        (data.total_darurat > 0 ? ` - ${data.total_darurat} kasus DARURAT` : "");
      const dow = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]
        .map((h) => `<div class="cal-dow">${h}</div>`).join("");
      const weeksHtml = data.weeks.map((wk) => wk.days.map((d) => {
        const chips = d.items.map((it) => `
          <div class="cal-chip urg-${esc(it.urgensi || "normal")} st-${esc(it.status)}"
               data-reg="${it.registration_id}" title="${esc(
                 `${it.jam_mulai}-${it.jam_selesai} WIB - ${it.nama || "-"} (${it.petugas ? it.petugas.nama : "tanpa konselor"})`
               )}">
            <span class="cc-time">${esc(it.jam_mulai)}</span>
            <span class="cc-nama">${esc(it.nama || "-")}</span></div>`).join("");
        return `
          <div class="cal-cell${d.is_today ? " cal-today" : ""}${d.in_month ? "" : " cal-out"}" data-tanggal="${d.tanggal}">
            <div class="cal-date">${d.tanggal.slice(8)}</div>
            <div class="cal-items">${chips || '<span class="cal-none">&nbsp;</span>'}</div></div>`;
      }).join("")).join("");
      grid.innerHTML = dow + weeksHtml;
      grid.querySelectorAll(".cal-chip").forEach((el) => {
        el.addEventListener("click", () => openDetail(Number(el.dataset.reg)));
      });
    } catch (e) {
      grid.innerHTML = `<p class="sub">Gagal memuat kalender: ${esc(e.message)}</p>`;
    }
  }

  function setView(v) {
    state.schedView = v;
    document.getElementById("view-week").classList.toggle("active", v === "minggu");
    document.getElementById("view-month").classList.toggle("active", v === "bulan");
    document.getElementById("nav-week").classList.toggle("hidden", v !== "minggu");
    document.getElementById("nav-month").classList.toggle("hidden", v !== "bulan");
    document.getElementById("week-grid").classList.toggle("hidden", v !== "minggu");
    document.getElementById("month-grid").classList.toggle("hidden", v !== "bulan");
    document.getElementById("cal-legend").classList.toggle("hidden", v !== "bulan");
    if (v === "minggu") loadWeek();
    else { document.getElementById("wk-empty").classList.add("hidden"); loadMonth(); }
  }
  document.getElementById("view-week").addEventListener("click", () => setView("minggu"));
  document.getElementById("view-month").addEventListener("click", () => setView("bulan"));
  document.getElementById("wk-prev").addEventListener("click", () => {
    state.weekAnchor = addDaysISO(state.weekAnchor || wibTodayISO(), -7); loadWeek();
  });
  document.getElementById("wk-next").addEventListener("click", () => {
    state.weekAnchor = addDaysISO(state.weekAnchor || wibTodayISO(), 7); loadWeek();
  });
  document.getElementById("wk-today").addEventListener("click", () => {
    state.weekAnchor = wibTodayISO(); loadWeek();
  });
  document.getElementById("mo-prev").addEventListener("click", () => {
    state.monthAnchor = shiftMonth(state.monthAnchor || monthOfISO(wibTodayISO()), -1); loadMonth();
  });
  document.getElementById("mo-next").addEventListener("click", () => {
    state.monthAnchor = shiftMonth(state.monthAnchor || monthOfISO(wibTodayISO()), 1); loadMonth();
  });
  document.getElementById("mo-today").addEventListener("click", () => {
    state.monthAnchor = monthOfISO(wibTodayISO()); loadMonth();
  });
  document.getElementById("wk-petugas").addEventListener("change", () => {
    if (state.schedView === "minggu") loadWeek(); else loadMonth();
  });

  // ============================================================
  // PENGINGAT SESI (lonceng)
  // ============================================================
  const PENGINGAT_LABEL = { h1_hari: "H-1 hari", h1_jam: "H-1 jam", manual: "WA manual" };

  async function loadReminders() {
    try {
      state.remindData = await upa.api("/api/admin/schedule/reminders?days=7", {}, null);
      renderReminders();
    } catch (e) { /* coba lagi nanti */ }
  }

  function renderReminders() {
    const rd = state.remindData;
    if (!rd) return;
    const badge = document.getElementById("remind-badge");
    const list = document.getElementById("remind-list");
    const empty = document.getElementById("remind-empty");
    badge.textContent = rd.total_due;
    badge.classList.toggle("hidden", rd.total_due === 0);
    empty.classList.toggle("hidden", rd.total > 0);
    list.innerHTML = rd.items.map((it) => {
      const dueBadges = (it.pengingat_due || []).map((j) =>
        `<span class="badge ${j === "h1_jam" ? "st-urgent" : "st-menunggu"}">Perlu pengingat ${PENGINGAT_LABEL[j] || j}</span>`).join(" ");
      const sentBadges = (it.pengingat_terkirim || []).map((j) =>
        `<span class="badge st-selesai">WA terkirim (${PENGINGAT_LABEL[j] || j})</span>`).join(" ");
      const waMhsOk = Boolean(it.nomor_wa && it.nomor_wa.mahasiswa);
      const warna = waMhsOk ? "" :
        `<span class="remind-warn">WA mahasiswa belum bisa: kontak terdaftar email/kosong - lengkapi nomor di data pendaftaran.</span>`;
      return `
      <div class="remind-item urg-${esc(it.urgensi || "normal")}" data-sid="${it.id}">
        <div class="ri-head">
          <span class="ri-when">${esc(it.hari_tag)} - ${fmtTanggalID(it.tanggal)}, ${esc(it.jam_mulai)} WIB</span>
          ${URGENSI_BADGE[it.urgensi] || ""}
        </div>
        <div class="ri-body"><strong>${esc(it.nama || "-")}</strong> (${esc(it.nim || "-")})
          - Konselor: ${it.petugas ? esc(it.petugas.nama) : "-"}
          - ${esc(it.metode)}${it.lokasi ? " - " + esc(it.lokasi) : ""}</div>
        <div class="ri-badges">${dueBadges} ${sentBadges}</div>
        <div class="ri-act">
          <button class="btn small" data-remind="${it.id}">Kirim WA pengingat</button>
          <button class="btn ghost small" data-open="${it.registration_id}">Detail kasus</button>
        </div>
        ${warna}
      </div>`;
    }).join("");

    list.querySelectorAll("button[data-remind]").forEach((btn) => {
      btn.addEventListener("click", () => sendReminder(Number(btn.dataset.remind), btn));
    });
    list.querySelectorAll("button[data-open]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.getElementById("remind-panel").classList.add("hidden");
        openDetail(Number(btn.dataset.open));
      });
    });
    maybeNotify();
  }

  async function sendReminder(sid, btn) {
    btn.disabled = true; btn.textContent = "Mengirim...";
    try {
      const data = await upa.api(`/api/admin/schedule/${sid}/remind`, {
        method: "POST", body: JSON.stringify({ target: "keduanya", jenis: "manual" }),
      }, null);
      const gagal = (data.hasil || []).filter((h) => h.status === "gagal");
      if (gagal.length) {
        alert("Sebagian pengingat gagal dikirim:\n" +
          gagal.map((h) => `- ${h.target}: ${h.keterangan || "-"}`).join("\n") +
          "\n\nCatatan: mode demo (WA_PROVIDER=mock) hanya mencatat pesan di log server.");
      } else {
        alert("Pengingat WhatsApp terkirim ke mahasiswa dan konselor.");
      }
      loadReminders();
    } catch (e) {
      alert("Gagal: " + e.message);
    } finally {
      btn.disabled = false; btn.textContent = "Kirim WA pengingat";
    }
  }

  function maybeNotify() {
    if (!("Notification" in window) || !state.remindData) return;
    state.remindData.items.forEach((it) => {
      if ((it.pengingat_due || []).includes("h1_jam") && !state.notifiedSesi.has(it.id)) {
        state.notifiedSesi.add(it.id);
        if (Notification.permission === "granted") {
          new Notification("Pengingat sesi konseling (<= 1 jam)", {
            body: `${it.nama || "-"} - ${it.hari_tag} pukul ${it.jam_mulai} WIB (${it.metode}).`,
          });
        }
      }
    });
  }

  document.getElementById("remind-btn").addEventListener("click", () => {
    const panel = document.getElementById("remind-panel");
    panel.classList.toggle("hidden");
    if (!panel.classList.contains("hidden") && "Notification" in window
        && Notification.permission === "default") {
      Notification.requestPermission();
    }
  });
  document.addEventListener("click", (e) => {
    const wrap = document.getElementById("remind-wrap");
    if (wrap && !wrap.contains(e.target)) {
      document.getElementById("remind-panel").classList.add("hidden");
    }
  });
  setInterval(loadReminders, 60000);

  // ============================================================
  // MODAL PENJADWALAN (dipakai antrean & detail kasus)
  // ============================================================
  (function fillJamOptions() {
    const sel = document.getElementById("sc-jam");
    // Rentang jam layanan/presensi: 08.00-16.00 WIB.
    for (let m = 8 * 60; m <= 16 * 60; m += 30) {
      const o = document.createElement("option");
      o.value = o.textContent =
        String(Math.floor(m / 60)).padStart(2, "0") + ":" + String(m % 60).padStart(2, "0");
      sel.appendChild(o);
    }
  })();

  async function openSchedModal(regId, jadwal, opts) {
    // jadwal (opsional) = objek sesi terkonfirmasi dari detail kasus untuk
    // penjadwalan ulang; tanpa jadwal berarti membuat sesi baru.
    // opts.sesiTambahan = true saat menambah sesi lanjutan terpisah di samping
    // sesi aktif yang sudah ada (izin khusus di sisi server).
    state.schedRegId = regId;
    state.schedEditId = jadwal ? jadwal.id : null;
    state.schedTambahan = !!(opts && opts.sesiTambahan);
    const msg = document.getElementById("sc-msg");
    msg.textContent = ""; msg.className = "form-msg";
    let kasus = {};
    try { kasus = await upa.api("/api/admin/registrations/" + regId); } catch (e) { /* konteks minim */ }

    document.getElementById("sc-title").textContent = jadwal
      ? "Jadwalkan Ulang Sesi Konseling"
      : "Jadwalkan Sesi Konseling";
    document.getElementById("sc-kasus").textContent =
      `Kasus: ${kasus.nama || ""} (${kasus.nim || "-"}) - ${kasus.jenis_layanan || ""}`;
    const pr = kasus.prioritas_penjadwalan;
    document.getElementById("sc-urgensi").innerHTML =
      pr && pr.urgensi && pr.urgensi !== "normal"
        ? `<p class="sc-urgensi urg-${esc(pr.urgensi)}"><strong>Prioritas ${esc(String(pr.urgensi).toUpperCase())}:</strong> ${esc(pr.alasan || "")}</p>`
        : "";

    const sel = document.getElementById("sc-petugas");
    const assigned = jadwal && jadwal.petugas
      ? jadwal.petugas.id
      : (kasus.followup && kasus.followup.petugas ? kasus.followup.petugas.id : "");
    sel.innerHTML = '<option value="">- Pilih konselor -</option>' +
      state.petugasList.filter((p) => p.aktif || (jadwal && jadwal.petugas && p.id === jadwal.petugas.id)).map((p) =>
        `<option value="${p.id}">${esc(p.nama)} (${esc(p.peran)})</option>`).join("");
    sel.value = String(assigned);
    if (sel.value !== String(assigned)) sel.value = "";

    document.getElementById("sc-tanggal").value = jadwal ? jadwal.tanggal : wibTodayISO();
    document.getElementById("sc-jam").value = jadwal ? jadwal.jam_mulai : "09:00";
    if (document.getElementById("sc-jam").value !== (jadwal ? jadwal.jam_mulai : "09:00")) {
      document.getElementById("sc-jam").value = "09:00";
    }
    document.getElementById("sc-durasi").value = String(jadwal ? (jadwal.durasi_menit || 60) : 60);
    document.getElementById("sc-metode").value = jadwal ? (jadwal.metode || "Tatap Muka") : "Tatap Muka";
    document.getElementById("sc-lokasi").value = jadwal ? (jadwal.lokasi || "") : "";
    document.getElementById("sc-catatan").value = jadwal ? (jadwal.catatan || "") : "";
    document.getElementById("sc-save").textContent = jadwal ? "Simpan perubahan jadwal" : "Simpan jadwal";
    document.getElementById("sched-backdrop").classList.remove("hidden");
  }
  window.UPA_A.openSchedModal = openSchedModal;

  document.getElementById("sched-close").addEventListener("click", () =>
    document.getElementById("sched-backdrop").classList.add("hidden"));
  document.getElementById("sched-backdrop").addEventListener("click", (e) => {
    if (e.target === e.currentTarget) e.currentTarget.classList.add("hidden");
  });

  document.getElementById("sc-save").addEventListener("click", async () => {
    if (state.schedRegId === null) return;
    const msg = document.getElementById("sc-msg");
    const petugasId = document.getElementById("sc-petugas").value;
    const tanggal = document.getElementById("sc-tanggal").value;
    if (!petugasId) { setMsg(msg, "Pilih dulu konselor penanggung jawab.", "err"); return; }
    if (!tanggal) { setMsg(msg, "Pilih tanggal sesi.", "err"); return; }
    const body = {
      petugas_id: Number(petugasId),
      tanggal,
      jam_mulai: document.getElementById("sc-jam").value,
      durasi_menit: Number(document.getElementById("sc-durasi").value),
      metode: document.getElementById("sc-metode").value,
      lokasi: document.getElementById("sc-lokasi").value.trim() || null,
      catatan: document.getElementById("sc-catatan").value.trim() || null,
      sesi_tambahan: !!state.schedTambahan,
    };
    setMsg(msg, "Menyimpan jadwal...", "info");
    try {
      if (state.schedEditId) {
        // Penjadwalan ulang: ubah sesi yang ada (bentrok tetap diperiksa server).
        await upa.api(`/api/admin/schedule/${state.schedEditId}`, {
          method: "PATCH", body: JSON.stringify(body),
        }, null);
        setMsg(msg, "Jadwal berhasil diubah (jadwalkan ulang).", "ok");
      } else {
        await upa.api("/api/admin/schedule", {
          method: "POST", body: JSON.stringify({ ...body, registration_id: state.schedRegId }),
        });
        setMsg(msg, "Jadwal tersimpan dan tampil pada kalender.", "ok");
      }
      refreshAll();
      setTimeout(() => document.getElementById("sched-backdrop").classList.add("hidden"), 800);
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });

  // ============================================================
  // 3. DATA PENGGUNA (tabel + filter + petugas tanpa akun)
  // ============================================================
  async function loadList() {
    const params = new URLSearchParams({
      page: String(state.page), per_page: "10",
      sort: document.getElementById("f-sort").value,
    });
    const search = document.getElementById("f-search").value.trim();
    if (search) params.set("search", search);
    const st = document.getElementById("f-status").value;
    if (st) params.set("status", st);
    const ln = document.getElementById("f-layanan").value;
    if (ln) params.set("jenis_layanan", ln);
    const sp = document.getElementById("f-statuspengguna").value;
    if (sp) params.set("status_pengguna", sp);
    const from = document.getElementById("f-from").value;
    if (from) params.set("date_from", from);
    const to = document.getElementById("f-to").value;
    if (to) params.set("date_to", to);
    const pg = document.getElementById("f-petugas").value;
    if (pg === "tanpa") params.set("assigned", "tidak");
    else if (pg) { params.set("assigned", "ya"); params.set("petugas_id", pg); }

    try {
      const data = await upa.api("/api/admin/registrations?" + params.toString());
      const tbody = document.getElementById("reg-tbody");
      tbody.innerHTML = data.items.map((item) => `
        <tr class="rowlink">
          <td><strong>${esc(item.nama)}</strong>${item.punya_keluhan ? ' <span title="Ada keluhan tertulis">&bull;</span>' : ""}</td>
          <td>${esc(item.identitas || item.nim)}</td>
          <td>${esc(item.status_pengguna)}</td>
          <td>${esc(item.fakultas || "-")}</td>
          <td>${esc(item.jenis_layanan)}</td>
          <td>${upa.badgeStatus(item.status, item.status_label)}</td>
          <td>${item.petugas ? esc(item.petugas.nama) : '<span style="color:var(--muted);">-</span>'}</td>
          <td>${fmtDate(item.created_at)}</td>
        </tr>`).join("");
      document.getElementById("reg-empty").classList.toggle("hidden", data.items.length > 0);
      tbody.querySelectorAll("tr").forEach((tr, i) => {
        tr.addEventListener("click", () => openDetail(data.items[i].id));
      });
      const totalPages = Math.max(1, Math.ceil(data.total / data.per_page));
      document.getElementById("page-info").textContent =
        `Halaman ${data.page} dari ${totalPages} (${data.total} data)`;
    } catch (e) { /* api() */ }
  }

  document.getElementById("apply-btn").addEventListener("click", () => { state.page = 1; loadList(); });
  document.getElementById("prev-btn").addEventListener("click", () => { if (state.page > 1) { state.page--; loadList(); } });
  document.getElementById("next-btn").addEventListener("click", () => { state.page++; loadList(); });
  window.UPA_A.registerLoader("pengguna", loadList);
  refreshers.push(loadList);

  // ---------- petugas tanpa akun ----------
  async function loadPetugas() {
    try {
      const data = await upa.api("/api/admin/petugas");
      state.petugasList = data.items || [];

      const fSel = document.getElementById("f-petugas");
      const current = fSel.value;
      fSel.innerHTML = `
        <option value="">Semua konselor</option>
        <option value="tanpa">Belum ditugaskan</option>
        ${state.petugasList.filter((p) => p.aktif).map((p) =>
          `<option value="${p.id}">${esc(p.nama)}</option>`).join("")}`;
      fSel.value = current;
      if (fSel.value !== current) fSel.value = "";

      const wkSel = document.getElementById("wk-petugas");
      const wkCurrent = wkSel.value;
      wkSel.innerHTML = '<option value="">Semua konselor</option>' +
        state.petugasList.filter((p) => p.aktif).map((p) =>
          `<option value="${p.id}">${esc(p.nama)}</option>`).join("");
      wkSel.value = wkCurrent;
      if (wkSel.value !== wkCurrent) wkSel.value = "";

      const tbody = document.getElementById("petugas-tbody");
      tbody.innerHTML = state.petugasList.map((p) => `
        <tr>
          <td><strong>${esc(p.nama)}</strong></td>
          <td>${esc(p.peran)}</td>
          <td>${esc(p.kontak || "-")}</td>
          <td>${p.jumlah_kasus}</td>
          <td>${p.aktif ? '<span class="badge st-selesai">Aktif</span>' : '<span class="badge st-menunggu">Nonaktif</span>'}</td>
          <td>
            <button class="btn ghost small" data-act="toggle" data-id="${p.id}">${p.aktif ? "Nonaktifkan" : "Aktifkan"}</button>
            <button class="btn ghost small" data-act="rename" data-id="${p.id}">Ganti nama</button>
            <button class="btn danger small" data-act="delete" data-id="${p.id}">Hapus</button>
          </td>
        </tr>`).join("");
      document.getElementById("petugas-empty").classList.toggle("hidden", state.petugasList.length > 0);

      tbody.querySelectorAll("button[data-act]").forEach((btn) => {
        btn.addEventListener("click", async (ev) => {
          ev.stopPropagation();
          const id = Number(btn.dataset.id);
          const p = state.petugasList.find((x) => x.id === id);
          if (!p) return;
          try {
            if (btn.dataset.act === "toggle") {
              await upa.api(`/api/admin/petugas/${id}`, {
                method: "PATCH", body: JSON.stringify({ aktif: !p.aktif }),
              }, null);
            } else if (btn.dataset.act === "rename") {
              const nama = prompt("Nama baru:", p.nama);
              if (!nama || nama.trim().length < 2) return;
              await upa.api(`/api/admin/petugas/${id}`, {
                method: "PATCH", body: JSON.stringify({ nama: nama.trim() }),
              }, null);
            } else if (btn.dataset.act === "delete") {
              if (!confirm(`Hapus petugas "${p.nama}"? Penugasan pada kasus akan dilepas (kasus tidak ikut terhapus).`)) return;
              await upa.api(`/api/admin/petugas/${id}`, { method: "DELETE" }, null);
            }
            await loadPetugas();
            refreshAll();
          } catch (err) { alert("Gagal: " + err.message); }
        });
      });
    } catch (e) { /* api() */ }
  }
  refreshers.push(loadPetugas);

  document.getElementById("p-add").addEventListener("click", async () => {
    const msg = document.getElementById("p-msg");
    const nama = document.getElementById("p-nama").value.trim();
    const peran = document.getElementById("p-peran").value.trim() || "Konselor";
    const kontak = document.getElementById("p-kontak").value.trim();
    if (nama.length < 2) { setMsg(msg, "Isi dulu nama petugas (minimal 2 huruf).", "err"); return; }
    setMsg(msg, "Menyimpan...", "info");
    try {
      await upa.api("/api/admin/petugas", {
        method: "POST", body: JSON.stringify({ nama, peran, kontak: kontak || null }),
      }, null);
      ["p-nama", "p-peran", "p-kontak"].forEach((id) => { document.getElementById(id).value = ""; });
      setMsg(msg, "Petugas ditambahkan.", "ok");
      await loadPetugas();
    } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
  });

  // ============================================================
  // DETAIL KASUS (modal) - port + tindak lanjut status baru
  // ============================================================
  const TINGKAT_CLASS = { rendah: "st-selesai", sedang: "st-jadwal", tinggi: "st-urgent" };
  const TINGKAT_LABEL = { rendah: "Rendah", sedang: "Sedang", tinggi: "Tinggi" };

  async function openDetail(id) {
    let d;
    try { d = await upa.api("/api/admin/registrations/" + id); }
    catch (e) { alert("Gagal memuat detail."); return; }
    document.getElementById("detail-title").textContent = `Detail: ${d.nama} (${d.nim})`;
    document.getElementById("detail-body").innerHTML = renderDetail(d);
    bindFollowupForm(d);
    bindAssignForm(d);
    bindAnalysisForm(d);
    bindScheduleSection(d);
    bindPrioTl(d);
    document.getElementById("detail-backdrop").classList.remove("hidden");
  }
  window.UPA_A.openDetail = openDetail;

  function renderDetail(d) {
    const dass = d.dass21 ? renderDass(d.dass21) : `<p class="sub">Belum mengisi skrining.</p>`;
    const conv = d.conversations.length
      ? d.conversations.map(renderConversation).join("")
      : `<p class="sub">Belum ada percakapan.</p>`;
    const f = d.followup;
    const jadwalAktif = (d.jadwal || []).find((j) => j.status === "terjadwal" || j.status === "ditunda");
    const pdfBtn = d.laporan_terakhir
      ? `<button class="btn ghost small" id="dj-pdf" data-report="${d.laporan_terakhir.id}">
           Unduh PDF laporan (${esc(d.laporan_terakhir.nomor)})</button>`
      : "";
    return `
      <div class="kv-grid">
        <div><span class="k">Kontak (WhatsApp):</span> ${esc(d.kontak)}</div>
        <div><span class="k">Status pengguna:</span> ${esc(d.status_pengguna || "mahasiswa")}</div>
        <div><span class="k">Fakultas/Prodi:</span> ${esc(d.fakultas || "-")}${d.program_studi ? " - " + esc(d.program_studi) : ""}</div>
        <div><span class="k">Layanan:</span> ${esc(d.jenis_layanan)}</div>
        <div><span class="k">Preferensi:</span> ${esc(d.preferensi_hari)}, ${esc(d.preferensi_waktu)} <em>(preferensi, bukan jadwal final)</em></div>
        <div><span class="k">Tanggal daftar:</span> ${fmtDate(d.created_at)}</div>
        <div><span class="k">Persetujuan data:</span> ${esc(d.consent_status)}</div>
      </div>

      <!-- Ringkasan status (satu tempat, tanpa tombol bertabrakan) -->
      <div class="detail-section">
        <h4>Ringkasan status</h4>
        <div class="kv-grid">
          <div><span class="k">Status pendaftaran:</span> ${upa.badgeStatus(f.status, f.status_label)}</div>
          <div><span class="k">Konselor penangani:</span> ${f.petugas ? `<strong>${esc(f.petugas.nama)}</strong> <em>(${esc(f.petugas.peran)})</em>` : "-"}</div>
          <div><span class="k">Jadwal konseling:</span> ${jadwalAktif
            ? `${esc(jadwalAktif.tanggal)} ${esc(jadwalAktif.jam_mulai)} WIB (${esc(jadwalAktif.status_label || jadwalAktif.status)})`
            : "Belum ada"}</div>
          <div><span class="k">Laporan konselor:</span> ${d.laporan_terakhir
            ? `${esc(d.laporan_terakhir.nomor)} <em>(${esc(d.laporan_terakhir.status)})</em>`
            : "Belum ada"}</div>
        </div>
        ${pdfBtn ? `<div style="margin-top:8px;">${pdfBtn}</div>` : ""}
      </div>

      <div class="detail-section">
        <h4>Keluhan pengguna</h4>
        ${d.keluhan ? `<p style="white-space:pre-wrap;">${esc(d.keluhan)}</p>` : `<p class="sub">Tidak diisi.</p>`}
      </div>

      <div class="detail-section"><h4>Hasil skrining</h4>${dass}</div>

      <div class="detail-section"><h4>Obrolan</h4>${conv}</div>

      <div class="detail-section">
        <h4>Jadwal konseling terkonfirmasi</h4>
        ${renderJadwalList(d)}
        <div class="actions-row" style="margin-top:8px;gap:8px;">
          <button class="btn small" id="dj-add">${jadwalAktif ? "Jadwalkan ulang sesi aktif" : "+ Jadwalkan sesi baru"}</button>
          ${jadwalAktif ? '<button class="btn ghost small" id="dj-add-extra">+ Tambah sesi lanjutan</button>' : ""}
        </div>
        ${jadwalAktif ? '<p class="sub">Sesi aktif hanya boleh satu per kasus - tombol utama mengubah sesi aktif tanpa membuat jadwal ganda.</p>' : ""}
      </div>

      <div class="detail-section">
        <h4>Analisis AI Terpadu (keluhan + skrining + obrolan)</h4>
        <p class="sub" style="margin-bottom:10px;">Bukan diagnosis - keputusan tetap milik petugas.</p>
        <div id="ai-analysis-body"><p class="sub">Klik tombol di bawah untuk membuat analisis.</p></div>
        <button class="btn small" id="ai-analyze">Buat analisis AI</button>
        <p id="ai-msg" class="form-msg" role="status" aria-live="polite"></p>
      </div>

      <div class="detail-section">
        <h4>Penugasan &amp; tindak lanjut</h4>
        <div class="kv-grid" style="margin-bottom:12px;">
          <div><span class="k">Status:</span> ${upa.badgeStatus(f.status, f.status_label)}</div>
          <div><span class="k">Konselor penangani:</span> ${f.petugas ? `<strong>${esc(f.petugas.nama)}</strong> <em>(${esc(f.petugas.peran)})</em>` : "-"}</div>
          <div><span class="k">Terakhir diperbarui:</span> ${f.assigned_admin ? esc(f.assigned_admin) : "-"} / ${fmtDate(f.updated_at)}</div>
        </div>
        <div class="field">
          <label for="fu-petugas">Tetapkan konselor penangani</label>
          <select id="fu-petugas">
            <option value="">- Belum ada penangani -</option>
            ${state.petugasList.filter((p) => p.aktif || (f.petugas && p.id === f.petugas.id)).map((p) =>
              `<option value="${p.id}" ${f.petugas && p.id === f.petugas.id ? "selected" : ""}>${esc(p.nama)} (${esc(p.peran)})</option>`).join("")}
          </select>
        </div>
        <button class="btn ghost small" id="fu-assign">Simpan penugasan</button>
        <p id="fu-assign-msg" class="form-msg" role="status" aria-live="polite"></p>
        <div class="field" style="margin-top:14px;">
          <label for="fu-status">Ubah status antrean</label>
          <select id="fu-status">
            ${STATUS_ORDER.map((s) => `<option value="${s}" ${s === f.status ? "selected" : ""}>${STATUS_LABELS[s]}</option>`).join("")}
          </select>
        </div>
        <div class="field">
          <label for="fu-catatan">Catatan petugas</label>
          <textarea id="fu-catatan" placeholder="Catatan tindak lanjut...">${f.catatan_petugas ? esc(f.catatan_petugas) : ""}</textarea>
        </div>
        <button class="btn small" id="fu-save">Simpan tindak lanjut</button>
        <p id="fu-msg" class="form-msg" role="status" aria-live="polite"></p>

        <div class="field" style="margin-top:16px;padding-top:12px;border-top:1px dashed var(--primary-soft);">
          <label for="fu-prio">Prioritas penjadwalan (manual)</label>
          <select id="fu-prio">
            <option value="">Otomatis (mengikuti risiko)</option>
            <option value="darurat" ${f.prioritas_override === "darurat" ? "selected" : ""}>Darurat</option>
            <option value="tinggi" ${f.prioritas_override === "tinggi" ? "selected" : ""}>Tinggi</option>
            <option value="normal" ${f.prioritas_override === "normal" ? "selected" : ""}>Normal</option>
          </select>
        </div>
        <div class="actions-row">
          <button class="btn ghost small" id="fu-prio-save">Simpan prioritas</button>
          <button class="btn ghost small" id="fu-ke-tl">Pindahkan ke antrean tindak lanjut</button>
        </div>
      </div>

      <p class="note-disclaimer" style="margin-top:14px;">${esc(d.meta_akses)}</p>`;
  }

  function bindPrioTl(d) {
    const prioBtn = document.getElementById("fu-prio-save");
    if (prioBtn) prioBtn.addEventListener("click", async () => {
      prioBtn.disabled = true;
      try {
        await ubahPrioritas(d.id, document.getElementById("fu-prio").value);
        await openDetail(d.id);
      } finally { prioBtn.disabled = false; }
    });
    const tlBtn = document.getElementById("fu-ke-tl");
    if (tlBtn) tlBtn.addEventListener("click", async () => {
      if (!confirm("Pindahkan kasus ini ke antrean tindak lanjut (status 'Membutuhkan Tindak Lanjut')?")) return;
      tlBtn.disabled = true;
      try {
        await pindahTindakLanjut(d.id, document.getElementById("fu-catatan").value.trim() || null);
        await openDetail(d.id);
        refreshAll();
      } finally { tlBtn.disabled = false; }
    });
    const pdfBtn = document.getElementById("dj-pdf");
    if (pdfBtn) pdfBtn.addEventListener("click", () => {
      const rid = Number(pdfBtn.dataset.report || 0);
      if (rid && window.UPA_A.unduhPdfLaporan) window.UPA_A.unduhPdfLaporan(rid);
      else alert("PDF laporan tersedia di menu Laporan & Tindak Lanjut.");
    });
  }

  function renderJadwalList(d) {
    const items = d.jadwal || [];
    if (!items.length) return `<p class="sub">Belum ada sesi dikonfirmasi. Gunakan tombol di bawah untuk menjadwalkan.</p>`;
    const aktif = items.filter((j) => j.status === "terjadwal" || j.status === "ditunda");
    const riwayat = items.filter((j) => j.status !== "terjadwal" && j.status !== "ditunda");
    const baris = (j) => `
      <div class="jadwal-row st-${esc(j.status)}">
        <div>
          <strong>${esc(j.hari)}, ${fmtTanggalID(j.tanggal)}</strong> -
          ${esc(j.jam_mulai)}-${esc(j.jam_selesai)} WIB
          <span class="badge ${JADWAL_BADGE_CLASS[j.status] || ""}">${JADWAL_STATUS_LABEL[j.status] || j.status}</span>
          ${j.followup_status === "perlu_ditinjau_segera" && j.status === "terjadwal" ? '<span class="badge st-urgent">Kasus darurat</span>' : ""}<br>
          <span class="sub">Konselor: ${j.petugas ? esc(j.petugas.nama) : "-"} - ${esc(j.metode)}${j.lokasi ? " - " + esc(j.lokasi) : ""}${j.catatan ? " - " + esc(j.catatan) : ""}</span>
        </div>
        <div class="jadwal-act">
          ${j.status === "terjadwal" || j.status === "ditunda" ? `
            <button class="btn small" data-js="ubah" data-id="${j.id}">Jadwalkan ulang</button>
            <button class="btn ghost small" data-js="remind" data-id="${j.id}">Kirim WA pengingat</button>
            <button class="btn ghost small" data-js="selesai" data-id="${j.id}">Tandai selesai</button>
            <button class="btn ghost small" data-js="batal" data-id="${j.id}">Batalkan</button>
            <button class="btn danger small" data-js="hapus" data-id="${j.id}">Hapus</button>`
          : `${j.status === "dibatalkan" ? `<button class="btn ghost small" data-js="aktif" data-id="${j.id}">Aktifkan kembali</button>` : ""}
            <button class="btn danger small" data-js="hapus" data-id="${j.id}">Hapus</button>`}
        </div>
      </div>`;
    let html = `<h4>Jadwal aktif</h4>`;
    html += aktif.length
      ? `<div class="jadwal-list">${aktif.map(baris).join("")}</div>`
      : `<p class="sub">Belum ada sesi aktif.</p>`;
    if (riwayat.length) {
      html += `<h4 class="riwayat-judul">Riwayat sesi sebelumnya (${riwayat.length})</h4>`
        + `<p class="sub">Arsip sesi yang selesai/dibatalkan/diganti - tidak ikut kalender dan tidak dihitung sebagai jadwal berjalan.</p>`
        + `<div class="jadwal-list jadwal-riwayat">${riwayat.map(baris).join("")}</div>`;
    }
    return html;
  }

  function bindScheduleSection(d) {
    const addBtn = document.getElementById("dj-add");
    if (addBtn) addBtn.addEventListener("click", () => {
      // Ada sesi aktif? Tombol utama berarti JADWALKAN ULANG sesi itu (ubah),
      // bukan membuat jadwal kedua yang tampak seperti penjadwalan ganda.
      const aktif = (d.jadwal || []).find((j) => j.status === "terjadwal" || j.status === "ditunda");
      openSchedModal(d.id, aktif || null);
    });
    const extraBtn = document.getElementById("dj-add-extra");
    if (extraBtn) extraBtn.addEventListener("click", () => openSchedModal(d.id, null, { sesiTambahan: true }));
    document.querySelectorAll("#detail-body button[data-js]").forEach((btn) => {
      btn.addEventListener("click", async (ev) => {
        ev.stopPropagation();
        const id = Number(btn.dataset.id);
        const act = btn.dataset.js;
        if (act === "ubah") {
          const j = (d.jadwal || []).find((x) => x.id === id);
          if (j) { openSchedModal(d.id, j); return; }
        }
        try {
          if (act === "remind") {
            const data = await upa.api(`/api/admin/schedule/${id}/remind`, {
              method: "POST", body: JSON.stringify({ target: "keduanya", jenis: "manual" }),
            }, null);
            const gagal = (data.hasil || []).filter((h) => h.status === "gagal");
            if (gagal.length) {
              alert("Sebagian pengingat gagal dikirim:\n" +
                gagal.map((h) => `- ${h.target}: ${h.keterangan || "-"}`).join("\n"));
            } else {
              alert("Pengingat WhatsApp terkirim ke mahasiswa dan konselor.");
            }
          } else if (act === "hapus") {
            if (!confirm("Hapus permanen jadwal ini? Gunakan 'Batalkan' bila ingin tercatat.")) return;
            await upa.api(`/api/admin/schedule/${id}`, { method: "DELETE" }, null);
          } else {
            const status = act === "selesai" ? "selesai" : act === "batal" ? "dibatalkan" : "terjadwal";
            const body = { status };
            if (act === "aktif") {
              const lain = (d.jadwal || []).find((x) => x.id !== id
                && (x.status === "terjadwal" || x.status === "ditunda"));
              if (lain && !confirm(`Sesi aktif lain (${lain.tanggal}) akan DIBATALKAN dan diganti sesi ini. Lanjutkan?`)) return;
              if (lain) body.ganti_jadwal_id = lain.id;
            }
            await upa.api(`/api/admin/schedule/${id}`, {
              method: "PATCH", body: JSON.stringify(body),
            }, null);
          }
          await openDetail(d.id);
          refreshAll();
        } catch (err) { alert("Gagal: " + err.message); }
      });
    });
  }

  function renderDass(dass) {
    const s = dass.skor, k = dass.kategori_umum;
    const rows = Object.entries(dass.jawaban)
      .map(([no, v]) => `<tr><td>${no}</td><td>${v}</td></tr>`).join("");
    return `
      <div class="score-cards">
        <div class="sc"><div class="v">${s.depresi}</div><div class="l">Depresi - ${k.depresi}</div></div>
        <div class="sc"><div class="v">${s.kecemasan}</div><div class="l">Kecemasan - ${k.kecemasan}</div></div>
        <div class="sc"><div class="v">${s.stres}</div><div class="l">Stres - ${k.stres}</div></div>
      </div>
      <p class="note-disclaimer">
        ${esc(dass.catatan_kategori)}<br>
        Versi penilaian: ${esc(dass.scoring_version)} - Dikirim: ${fmtDate(dass.submitted_at)}
      </p>
      <details>
        <summary style="cursor:pointer;font-weight:600;color:var(--primary-dark);">Lihat 21 jawaban</summary>
        <table class="data" style="margin-top:8px;max-width:240px;">
          <thead><tr><th>No</th><th>Nilai (0-3)</th></tr></thead>
          <tbody>${rows}</tbody>
        </table>
      </details>`;
  }

  function renderConversation(c) {
    const msgs = c.messages.map((m) => {
      const who = m.sender === "mahasiswa" ? "Pengguna" : m.sender === "bot" ? "Asisten" : "Sistem (audit)";
      return `<div class="msg-admin ${m.sender}">
                <strong>${who}</strong> <span style="color:var(--muted);font-size:0.78rem;">${fmtDate(m.created_at)}</span><br>
                ${esc(m.text)}
              </div>`;
    }).join("");
    return `<details style="margin-bottom:10px;">
              <summary style="cursor:pointer;font-weight:600;color:var(--primary-dark);">Sesi #${c.id} - mulai ${fmtDate(c.created_at)}</summary>
              <div style="margin-top:10px;">${msgs}</div>
            </details>`;
  }

  function bindAnalysisForm(d) {
    const msg = document.getElementById("ai-msg");
    document.getElementById("ai-analyze").addEventListener("click", async () => {
      setMsg(msg, "Menganalisis kasus...", "info");
      const btn = document.getElementById("ai-analyze");
      btn.disabled = true;
      try {
        const data = await upa.api(`/api/admin/registrations/${d.id}/analysis`, { method: "POST" });
        document.getElementById("ai-analysis-body").innerHTML = renderAnalysis(data);
        const src = data.analisis.sumber === "fallback" ? " (mode cadangan - LLM tidak merespons)" : "";
        setMsg(msg, `Analisis selesai (penyedia: ${data.penyedia}${src}).`, "ok");
      } catch (err) {
        setMsg(msg, "Gagal: " + err.message, "err");
      } finally { btn.disabled = false; }
    });
  }

  function renderAnalysis(data) {
    const a = data.analisis;
    const tingkat = TINGKAT_LABEL[a.tingkat_perhatian] || a.tingkat_perhatian;
    const tema = (a.tema || []).map((t) =>
      `<span class="badge st-jadwal" style="margin:2px 4px 2px 0;">${esc(String(t))}</span>`).join("");
    const saran = (a.saran_tindak_lanjut || []).map((s) => `<li>${esc(String(s))}</li>`).join("");
    return `
      <div class="kv-grid" style="margin-bottom:10px;">
        <div><span class="k">Tingkat perhatian:</span>
          <span class="badge ${TINGKAT_CLASS[a.tingkat_perhatian] || ""}">${esc(tingkat)}</span></div>
        <div><span class="k">Penyedia:</span> ${esc(String(data.penyedia))} &middot; ${fmtDate(data.dibuat_pada)}</div>
      </div>
      <p style="margin:0 0 8px;white-space:pre-wrap;">${esc(String(a.ringkasan || "-"))}</p>
      ${tema ? `<div style="margin-bottom:8px;">${tema}</div>` : ""}
      <div class="detail-section" style="margin:8px 0 10px;">
        <strong style="font-size:0.92rem;">Kaitan dengan hasil skrining:</strong>
        <p style="margin:4px 0 0;white-space:pre-wrap;">${esc(String(a.kaitan_dass21 || "-"))}</p>
      </div>
      ${saran ? `<strong style="font-size:0.92rem;">Saran tindak lanjut:</strong><ol style="margin:4px 0 10px;padding-left:20px;">${saran}</ol>` : ""}
      <p class="note-disclaimer" style="margin:0;">${esc(data.disclaimer)}</p>`;
  }

  function bindFollowupForm(d) {
    const msg = document.getElementById("fu-msg");
    document.getElementById("fu-save").addEventListener("click", async () => {
      setMsg(msg, "Menyimpan...", "info");
      try {
        await upa.api(`/api/admin/registrations/${d.id}/followup`, {
          method: "PATCH",
          body: JSON.stringify({
            status: document.getElementById("fu-status").value,
            catatan_petugas: document.getElementById("fu-catatan").value || null,
          }),
        });
        setMsg(msg, "Tindak lanjut berhasil disimpan.", "ok");
        refreshAll();
      } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
    });
  }

  function bindAssignForm(d) {
    const msg = document.getElementById("fu-assign-msg");
    document.getElementById("fu-assign").addEventListener("click", async () => {
      setMsg(msg, "Menyimpan...", "info");
      const raw = document.getElementById("fu-petugas").value;
      try {
        await upa.api(`/api/admin/registrations/${d.id}/assign`, {
          method: "PUT", body: JSON.stringify({ petugas_id: raw ? Number(raw) : null }),
        });
        setMsg(msg, raw ? "Penugasan tersimpan." : "Penugasan dilepas.", "ok");
        refreshAll();
      } catch (err) { setMsg(msg, "Gagal: " + err.message, "err"); }
    });
  }

  // ---------- isi opsi status & layanan ----------
  window.UPA_A.setStatusOptions(document.getElementById("f-status"), true);
  window.UPA_A.setStatusOptions(document.getElementById("x-status"), true);
  window.UPA_A.setStatusOptions(document.getElementById("x-status"), true);
  fetch("/api/registrations/options").then((r) => r.json()).then((d) => {
    const sel = document.getElementById("f-layanan");
    d.jenis_layanan.forEach((j) => {
      const o = document.createElement("option");
      o.value = j; o.textContent = j;
      sel.appendChild(o);
    });
    const sel2 = document.getElementById("x-layanan");
    d.jenis_layanan.forEach((j) => {
      const o = document.createElement("option");
      o.value = j; o.textContent = j;
      sel2.appendChild(o);
    });
  }).catch(() => { /* opsi kosong */ });

  // ---------- boot ----------
  boot();
  loadPetugas();
  state.weekAnchor = wibTodayISO();
  loadWeek();
  loadReminders();
})();
