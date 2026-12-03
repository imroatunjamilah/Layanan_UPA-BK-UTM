/* Helper bersama frontend v2 - UPA BK UTM */
(function () {
  window.upa = {
    escapeHtml(s) {
      return String(s ?? "").replace(/[&<>"']/g, (c) => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
      }[c]));
    },

    fmtDate(iso) {
      if (!iso) return "-";
      try {
        return new Date(iso).toLocaleString("id-ID", {
          timeZone: "Asia/Jakarta", dateStyle: "medium", timeStyle: "short",
        });
      } catch (e) { return iso; }
    },

    fmtDateOnly(iso) {
      if (!iso) return "-";
      try {
        return new Date(iso + (iso.length === 10 ? "T00:00:00" : "")).toLocaleDateString("id-ID", {
          timeZone: "Asia/Jakarta", dateStyle: "long",
        });
      } catch (e) { return iso; }
    },

    setMsg(el, text, type) {
      if (!el) return;
      el.textContent = text;
      el.className = "form-msg show " + (type || "info");
    },

    clearMsg(el) { if (el) { el.textContent = ""; el.className = "form-msg"; } },

    // Ambil token sesi staff yang sedang login (localStorage).
    token() { return localStorage.getItem("upa_admin_token"); },

    // Fetch dengan sesi; otomatis ke halaman login bila sesi hangus.
    async api(path, opts = {}, redirectOn401 = "/admin-login.html") {
      const headers = Object.assign({
        "Content-Type": "application/json",
      }, opts.headers || {});
      const t = localStorage.getItem("upa_admin_token");
      if (t) headers["Authorization"] = "Bearer " + t;
      const res = await fetch(path, { ...opts, headers });
      if (res.status === 401 && redirectOn401) {
        localStorage.removeItem("upa_admin_token");
        localStorage.removeItem("upa_admin_name");
        location.href = redirectOn401;
        throw new Error("Sesi berakhir");
      }
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || "Terjadi kesalahan pada server.");
      }
      return data;
    },

    // Chart SVG sederhana (tanpa dependensi): bar & pie.
    barChart(series, opts = {}) {
      const warna = opts.warna || "#6B46A8";
      const max = Math.max(1, ...series.map((x) => x.jumlah));
      const n = series.length;
      const labelW = Math.min(150, Math.max(90, opts.labelW || 110));
      const W = Math.max(320, labelW + n * 60 + 20), H = 240;
      const bh = H - 60;
      let bars = "", labels = "", vals = "";
      series.forEach((x, i) => {
        const h = Math.round((x.jumlah / max) * bh);
        const x0 = labelW + i * 60;
        const y = H - 30 - h;
        bars += `<rect x="${x0}" y="${y}" width="40" height="${h}" rx="6" fill="${warna}" opacity="0.9"></rect>`;
        const lab = x.label.length > 14 ? x.label.slice(0, 13) + "…" : x.label;
        labels += `<text x="${x0 + 20}" y="${H - 12}" text-anchor="middle" font-size="10" fill="#77708A">${lab}</text>`;
        vals += `<text x="${x0 + 20}" y="${y - 5}" text-anchor="middle" font-size="11" font-weight="bold" fill="#2B2340">${x.jumlah}</text>`;
      });
      return `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Grafik batang" style="width:100%;height:auto;max-height:260px;">
        <line x1="${labelW - 10}" y1="${H - 30}" x2="${W - 10}" y2="${H - 30}" stroke="#E9E2F3" stroke-width="2"/>${bars}${vals}${labels}</svg>`;
    },

    pieChart(series, opts = {}) {
      const total = series.reduce((a, b) => a + b.jumlah, 0);
      if (!total) return '<p class="sub">Belum ada data untuk ditampilkan.</p>';
      const warna = opts.warna || ["#6B46A8", "#B0327E", "#1F6F9C", "#2E7D32", "#B26A00", "#C0392B", "#52307F", "#77708A"];
      const R = 70, cx = 90, cy = 90;
      let angle = -Math.PI / 2, paths = "";
      series.forEach((x, i) => {
        const frac = x.jumlah / total;
        const a2 = angle + frac * Math.PI * 2;
        const large = frac > 0.5 ? 1 : 0;
        const x1 = cx + R * Math.cos(angle), y1 = cy + R * Math.sin(angle);
        const x2 = cx + R * Math.cos(a2), y2 = cy + R * Math.sin(a2);
        if (frac >= 0.999) {
          paths += `<circle cx="${cx}" cy="${cy}" r="${R}" fill="${warna[i % warna.length]}"></circle>`;
        } else if (frac > 0) {
          paths += `<path d="M ${cx} ${cy} L ${x1} ${y1} A ${R} ${R} 0 ${large} 1 ${x2} ${y2} Z" fill="${warna[i % warna.length]}" opacity="0.92"></path>`;
        }
        angle = a2;
      });
      const legenda = series.map((x, i) =>
        `<span class="pie-leg"><i style="background:${warna[i % warna.length]}"></i>${upa.escapeHtml(x.label)} — ${x.jumlah} (${x.persen ?? Math.round((x.jumlah / total) * 100)}%)</span>`
      ).join("");
      return `<div class="pie-wrap"><svg viewBox="0 0 180 180" role="img" aria-label="Grafik pie" style="width:180px;height:180px;">${paths}</svg><div class="pie-legend">${legenda}</div></div>`;
    },

    badgeStatus(status, label) {
      const cls = {
        menunggu_ditinjau: "st-menunggu", menunggu_penjadwalan: "st-menunggu",
        sedang_diproses: "st-proses", dijadwalkan: "st-jadwal",
        sedang_berlangsung: "st-proses", selesai: "st-selesai",
        perlu_tindak_lanjut: "st-urgent", perlu_ditinjau_segera: "st-urgent",
        dibatalkan: "st-menunggu",
      }[status] || "st-menunggu";
      return `<span class="badge ${cls}">${upa.escapeHtml(label || status)}</span>`;
    },
  };
})();
