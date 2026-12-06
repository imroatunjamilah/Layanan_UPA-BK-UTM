/* Lumi - maskot UPA BK UTM (karakter SVG konsisten, digunakan lintas halaman).
   Karakter v2: tubuh ramping (kurus), senyum simpel, pipi kemerahan,
   tangan & kaki langsing, antena sedikit menunduk dengan cahaya hijau di ujungnya.
   Interaktif: kedip berkala, mata mengikuti kursor, dan saat disentuh/diklik
   Lumi memantul + mengeluarkan partikel hati.
   Pemakaian:
     const lumi = Lumi.create(document.getElementById("tempat-lumi"));
     Lumi.mood(lumi, "wave");  // wave|idle|attentive|happy|walk|remind|cheer|think
   Aksesibilitas: hormati prefers-reduced-motion + toggle .reduced-motion pada <body>. */
(function () {
  const SVGNS = "http://www.w3.org/2000/svg";
  let _urutan = 0;

  function create(container) {
    if (!container) return null;
    _urutan += 1;
    const u = String(_urutan); // ID gradient unik per instance (SVG id ganda merusak referensi)
    container.classList.add("lumi-wrap");
    container.innerHTML = `
      <svg class="lumi lumi-idle" viewBox="0 0 200 225" role="img" tabindex="0"
           aria-label="Lumi, maskot UPA BK UTM" xmlns="http://www.w3.org/2000/svg">
        <defs>
          <radialGradient id="lumi-body-${u}" cx="35%" cy="30%" r="80%">
            <stop offset="0%" stop-color="#9B6FD6"/>
            <stop offset="55%" stop-color="#7A4FB8"/>
            <stop offset="100%" stop-color="#5B3590"/>
          </radialGradient>
          <radialGradient id="lumi-belly-${u}" cx="50%" cy="40%" r="75%">
            <stop offset="0%" stop-color="#CBB6EE"/>
            <stop offset="100%" stop-color="#A884DB"/>
          </radialGradient>
          <filter id="lumi-glow-${u}" x="-80%" y="-80%" width="260%" height="260%">
            <feGaussianBlur stdDeviation="2.6" result="b"/>
            <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge>
          </filter>
        </defs>

        <!-- antena (sedikit menunduk) + cahaya hijau -->
        <g class="l-antena">
          <path d="M100 58 C 104 44 111 36 121 32" fill="none"
                stroke="#4A2E77" stroke-width="4.5" stroke-linecap="round"/>
          <circle class="l-cahaya" cx="123" cy="31" r="7" fill="#3ED16B" filter="url(#lumi-glow-${u})"/>
          <circle cx="123" cy="31" r="3" fill="#EAFFF2"/>
        </g>

        <!-- kaki (langsing) -->
        <ellipse class="l-kaki-kiri" cx="84" cy="209" rx="12" ry="8" fill="#4A2E77"/>
        <ellipse class="l-kaki-kanan" cx="116" cy="209" rx="12" ry="8" fill="#4A2E77"/>

        <!-- tangan (langsing) -->
        <g class="l-tangan-kiri">
          <path d="M60 118 C 47 126 40 139 43 153" fill="none"
                stroke="#5B3590" stroke-width="11" stroke-linecap="round"/>
        </g>
        <g class="l-tangan-kanan">
          <path d="M140 118 C 153 126 160 139 157 153" fill="none"
                stroke="#5B3590" stroke-width="11" stroke-linecap="round"/>
        </g>

        <!-- tubuh ramping -->
        <ellipse class="l-tubuh" cx="100" cy="131" rx="46" ry="74" fill="url(#lumi-body-${u})"/>
        <ellipse class="l-perut" cx="100" cy="152" rx="29" ry="36" fill="url(#lumi-belly-${u})" opacity="0.9"/>

        <!-- wajah -->
        <g class="l-wajah">
          <g class="l-mata-kiri">
            <circle cx="79" cy="102" r="10.5" fill="#FFFFFF"/>
            <circle class="l-pupil" cx="81" cy="104.5" r="5.2" fill="#2B2340"/>
            <circle cx="83" cy="100" r="1.9" fill="#FFFFFF"/>
          </g>
          <g class="l-mata-kanan">
            <circle cx="121" cy="102" r="10.5" fill="#FFFFFF"/>
            <circle class="l-pupil" cx="119" cy="104.5" r="5.2" fill="#2B2340"/>
            <circle cx="121" cy="100" r="1.9" fill="#FFFFFF"/>
          </g>
          <path class="l-mata-senang" d="M69 103 Q 79 93 89 103" fill="none" stroke="#2B2340"
                stroke-width="3.8" stroke-linecap="round" style="display:none;"/>
          <path class="l-mata-senang-kanan" d="M111 103 Q 121 93 131 103" fill="none" stroke="#2B2340"
                stroke-width="3.8" stroke-linecap="round" style="display:none;"/>
          <!-- pipi kemerahan -->
          <ellipse class="l-pipi" cx="63" cy="117" rx="7.5" ry="4.8" fill="#F584A5" opacity="0.55"/>
          <ellipse class="l-pipi" cx="137" cy="117" rx="7.5" ry="4.8" fill="#F584A5" opacity="0.55"/>
          <!-- senyum simpel -->
          <path class="l-mulut-senyum" d="M87 122 Q 100 133 113 122" fill="none"
                stroke="#2B2340" stroke-width="3.6" stroke-linecap="round"/>
          <path class="l-mulut-oh" d="M95 126 Q 100 135 105 126 Z" fill="#2B2340" style="display:none;"/>
        </g>

        <!-- partikel hati (muncul saat Lumi disentuh) -->
        <g class="l-partikel"></g>
      </svg>`;
    const svg = container.querySelector(".lumi");
    pasangInteraksi(svg);
    return svg;
  }

  const MOODS = ["idle", "wave", "attentive", "happy", "walk", "remind", "cheer", "think"];

  function mood(el, name) {
    if (!el) return;
    MOODS.forEach((m) => el.classList.remove("lumi-" + m));
    if (!MOODS.includes(name)) name = "idle";
    el.classList.add("lumi-" + name);
    const senang = name === "happy" || name === "cheer";
    el.querySelector(".l-mata-kiri").style.display = senang ? "none" : "";
    el.querySelector(".l-mata-kanan").style.display = senang ? "none" : "";
    el.querySelector(".l-mata-senang").style.display = senang ? "" : "none";
    el.querySelector(".l-mata-senang-kanan").style.display = senang ? "" : "none";
    const oh = name === "remind" || name === "think";
    el.querySelector(".l-mulut-oh").style.display = oh ? "" : "none";
    el.querySelector(".l-mulut-senyum").style.display = oh ? "none" : "";
  }

  function animasiMati() {
    return document.body.classList.contains("reduced-motion") ||
      (window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  function hujanPartikel(svg) {
    const g = svg.querySelector(".l-partikel");
    if (!g) return;
    g.innerHTML = "";
    const hati = "M0 2.2 C -0.9 0.6 -3.1 0.9 -3.1 3 C -3.1 5 -0.6 6.5 0 7.9 C 0.6 6.5 3.1 5 3.1 3 C 3.1 0.9 0.9 0.6 0 2.2 Z";
    const warna = ["#F584A5", "#B0327E", "#9B6FD6", "#3ED16B", "#F5B4C4", "#CBB6EE"];
    for (let i = 0; i < 6; i++) {
      const x = 56 + Math.random() * 88;   // sekitar kepala & tubuh
      const y = 52 + Math.random() * 30;
      const s = 0.8 + Math.random() * 0.8;
      const grup = document.createElementNS(SVGNS, "g");
      grup.setAttribute("transform", `translate(${x.toFixed(1)} ${y.toFixed(1)}) scale(${s.toFixed(2)})`);
      const path = document.createElementNS(SVGNS, "path");
      path.setAttribute("d", hati);
      path.setAttribute("fill", warna[i % warna.length]);
      path.setAttribute("class", "l-p-partikel");
      path.style.animationDelay = (i * 55 + Math.random() * 110).toFixed(0) + "ms";
      grup.appendChild(path);
      g.appendChild(grup);
    }
    setTimeout(() => { g.innerHTML = ""; }, 1300);
  }

  function poke(svg) {
    if (!svg || animasiMati()) return;
    hujanPartikel(svg);
    svg.classList.remove("lumi-poke");
    void svg.getBoundingClientRect(); // paksa restart animasi
    svg.classList.add("lumi-poke");
    clearTimeout(svg._pokeTimer);
    svg._pokeTimer = setTimeout(() => svg.classList.remove("lumi-poke"), 760);
  }

  function pasangInteraksi(svg) {
    if (!svg || svg.dataset.interaksi) return;
    svg.dataset.interaksi = "1";
    svg.style.cursor = "pointer";
    svg.setAttribute("aria-label", "Lumi, maskot UPA BK UTM (sentuh untuk say hai)");

    // Sentuh / klik / tekan Enter atau Spasi: Lumi memantul + partikel hati
    svg.addEventListener("pointerdown", (e) => {
      if (e.pointerType === "mouse" && e.button !== 0) return;
      poke(svg);
    });
    svg.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); poke(svg); }
    });

    // Mata mengikuti kursor (hanya mouse/pen; lembut & dibatasi beberapa piksel)
    let raf = null, dx = 0, dy = 0;
    svg.ownerDocument.addEventListener("pointermove", (e) => {
      if (e.pointerType !== "mouse" && e.pointerType !== "pen") return;
      const r = svg.getBoundingClientRect();
      if (!r.width) return;
      const px = r.left + r.width / 2;
      const py = r.top + r.height * 0.45;
      dx = Math.max(-1, Math.min(1, (e.clientX - px) / Math.max(1, r.width))) * 2.6;
      dy = Math.max(-1, Math.min(1, (e.clientY - py) / Math.max(1, r.height))) * 2.2;
      if (raf) return;
      raf = requestAnimationFrame(() => {
        raf = null;
        svg.querySelectorAll(".l-pupil").forEach((p) => {
          p.style.transform = animasiMati() ? "" : `translate(${dx}px, ${dy}px)`;
        });
      });
    });
  }

  window.Lumi = { create, mood };
})();
