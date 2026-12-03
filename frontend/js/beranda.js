/* Beranda publik - muat konten dari Manajemen Konten Website (CMS) */
(async function () {
  try {
    const data = await fetch("/api/beranda").then((r) => r.json());
    const p = data.pengaturan || {};
    const esc = (s) => upa.escapeHtml(s ?? "");
    const tampil = data.tampil || {};

    if (p.judul_hero) document.getElementById("hero-judul").textContent = p.judul_hero;
    if (p.subjudul_hero) document.getElementById("hero-subjudul").textContent = p.subjudul_hero;
    if (p.nama_aplikasi) {
      document.getElementById("brand-nama").textContent = p.nama_aplikasi;
      document.getElementById("footer-nama").textContent = p.nama_aplikasi + " - Layanan Konseling";
      document.title = p.nama_aplikasi + " - Layanan Konseling";
    }

    // Logo kustom dari media
    if (p.logo_media_id && String(p.logo_media_id).trim()) {
      document.getElementById("brand-logo").src = "/api/media/" + encodeURIComponent(p.logo_media_id.trim());
      document.getElementById("brand-logo").onerror = null;
    }

    // Warna kustom (identitas visual)
    if (p.warna_utama && /^#[0-9a-fA-F]{6}$/.test(p.warna_utama)) {
      document.documentElement.style.setProperty("--primary", p.warna_utama);
    }
    if (p.warna_pendukung && /^#[0-9a-fA-F]{6}$/.test(p.warna_pendukung)) {
      document.documentElement.style.setProperty("--accent", p.warna_pendukung);
    }

    // Konten Tentang (profil, sejarah, visi, misi terurut, tujuan, layanan)
    const punyaTentang = p.sejarah || p.profil || p.visi || (data.misi || []).length || p.tujuan || p.info_layanan;
    if (punyaTentang && tampil.tentang !== false) {
      document.getElementById("sec-tentang").classList.remove("hidden");
      document.getElementById("isi-sejarah").textContent = p.sejarah || "-";
      document.getElementById("isi-profil").textContent = p.profil || "-";
      document.getElementById("isi-visi").textContent = p.visi || "-";
      const misiEl = document.getElementById("isi-misi");
      misiEl.innerHTML = (data.misi || []).map((m) => `<li>${esc(m)}</li>`).join("")
        || "<li>-</li>";
      document.getElementById("isi-tujuan").textContent = p.tujuan || "-";
      document.getElementById("isi-layanan").textContent = p.info_layanan || "-";
      document.getElementById("isi-persyaratan").textContent =
        p.persyaratan_layanan ? "Persyaratan: " + p.persyaratan_layanan : "";
    }

    // Kontak + jam operasional
    if (p.info_kontak) {
      document.getElementById("isi-kontak").textContent = p.info_kontak;
    }
    if (p.jam_operasional) {
      document.getElementById("isi-jam").textContent = "Jam operasional: " + p.jam_operasional;
    }

    // Berita (published saja dari server)
    if (tampil.berita !== false && data.berita && data.berita.length) {
      document.getElementById("sec-berita").classList.remove("hidden");
      const grid = document.getElementById("berita-grid");
      grid.innerHTML = data.berita.map((b) => {
        const img = b.media_id
          ? `<img class="event-img" src="/api/media/${encodeURIComponent(b.media_id)}" alt="Gambar berita">`
          : "";
        return `<div class="card step-card berita-card">${img}
          <h3>${esc(b.judul)}</h3>
          ${b.tanggal_publikasi ? `<p class="event-tanggal">${esc(upa.fmtDateOnly(b.tanggal_publikasi))}</p>` : ""}
          <p>${esc(b.isi)}</p></div>`;
      }).join("");
    }

    // Event
    if (tampil.event !== false && data.events && data.events.length) {
      document.getElementById("sec-event").classList.remove("hidden");
      const grid = document.getElementById("event-grid");
      grid.innerHTML = data.events.map((e) => {
        const tgl = upa.escapeHtml(upa.fmtDateOnly(e.tanggal_mulai)) +
          (e.tanggal_selesai ? " s.d. " + upa.escapeHtml(upa.fmtDateOnly(e.tanggal_selesai)) : "");
        const img = e.media_id
          ? `<img class="event-img" src="/api/media/${encodeURIComponent(e.media_id)}" alt="Gambar kegiatan">`
          : "";
        const badge = e.akan_datang
          ? '<span class="badge st-jadwal">Akan datang</span>'
          : '<span class="badge st-selesai">Sudah berlangsung</span>';
        return `<div class="card step-card event-card">${img}
          <h3>${esc(e.judul)}</h3>
          <p class="event-tanggal">${tgl} ${badge}</p>
          <p>${esc(e.deskripsi || "")}</p>
          ${e.lokasi ? `<p class="sub">Lokasi: ${esc(e.lokasi)}</p>` : ""}</div>`;
      }).join("");
    }

    // Urutan bagian beranda (tentang / berita / event)
    const main = document.querySelector("main");
    const urutan = data.urutan_bagian || [];
    const nodeById = {
      tentang: document.getElementById("sec-tentang"),
      berita: document.getElementById("sec-berita"),
      event: document.getElementById("sec-event"),
    };
    const terpasang = urutan.filter((k) => nodeById[k] && nodeById[k].parentElement === main);
    if (terpasang.length) {
      // sisipkan sesuai urutan pilihan admin, sebelum bagian "alur layanan"
      const jangkar = main.querySelector("h2.section") && nodeById.tentang
        ? null : null;
      const secAlur = [...main.children].find((el) =>
        el.querySelector && el.querySelector("h2") &&
        /Bagaimana alur layanannya/.test(el.querySelector("h2").textContent || ""));
      let ref = secAlur;
      for (let i = terpasang.length - 1; i >= 0; i--) {
        const node = nodeById[terpasang[i]];
        if (!node) continue;
        node.remove();
        main.insertBefore(node, ref || secAlur || null);
        ref = node;
      }
    }
  } catch (e) {
    console.warn("Beranda: gagal memuat konten dinamis, memakai konten bawaan.", e);
  }
})();
