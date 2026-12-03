/* Lumi - maskot UPA BK UTM (karakter SVG konsisten, digunakan lintas halaman).
   Karakter: tubuh oval ungu, tangan & kaki, ekspresi ramah, antena sedikit
   menunduk dengan cahaya hijau di ujungnya. Animasi CSS ringan.
   Pemakaian:
     const lumi = Lumi.create(document.getElementById("tempat-lumi"));
     Lumi.mood(lumi, "wave");  // wave|idle|attentive|happy|walk|remind|cheer
   Aksesibilitas: hormati prefers-reduced-motion + toggle .reduced-motion pada <body>. */
(function () {
  let _urutan = 0;

  function create(container) {
    if (!container) return null;
    _urutan += 1;
    const u = String(_urutan); // ID gradient unik per instance (SVG id ganda merusak referensi)
    container.classList.add("lumi-wrap");
    container.innerHTML = `
      <svg class="lumi lumi-idle" viewBox="0 0 200 225" role="img"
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
          <path d="M100 58 C 104 44 110 36 121 33" fill="none"
                stroke="#4A2E77" stroke-width="5" stroke-linecap="round"/>
          <circle class="l-cahaya" cx="123" cy="32" r="7" fill="#3ED16B" filter="url(#lumi-glow-${u})"/>
          <circle cx="123" cy="32" r="3" fill="#EAFFF2"/>
        </g>

        <!-- kaki -->
        <ellipse class="l-kaki-kiri" cx="76" cy="208" rx="15" ry="9" fill="#4A2E77"/>
        <ellipse class="l-kaki-kanan" cx="124" cy="208" rx="15" ry="9" fill="#4A2E77"/>

        <!-- tangan -->
        <g class="l-tangan-kiri">
          <path d="M44 128 C 30 136 24 148 26 160" fill="none"
                stroke="#5B3590" stroke-width="13" stroke-linecap="round"/>
        </g>
        <g class="l-tangan-kanan">
          <path d="M156 128 C 170 136 176 148 174 160" fill="none"
                stroke="#5B3590" stroke-width="13" stroke-linecap="round"/>
        </g>

        <!-- tubuh oval -->
        <ellipse class="l-tubuh" cx="100" cy="128" rx="64" ry="72" fill="url(#lumi-body-${u})"/>
        <ellipse class="l-perut" cx="100" cy="146" rx="42" ry="42" fill="url(#lumi-belly-${u})" opacity="0.9"/>

        <!-- wajah -->
        <g class="l-wajah">
          <g class="l-mata-kiri">
            <circle cx="76" cy="104" r="11" fill="#FFFFFF"/>
            <circle class="l-pupil" cx="78" cy="106" r="5.5" fill="#2B2340"/>
            <circle cx="80" cy="102" r="2" fill="#FFFFFF"/>
          </g>
          <g class="l-mata-kanan">
            <circle cx="124" cy="104" r="11" fill="#FFFFFF"/>
            <circle class="l-pupil" cx="122" cy="106" r="5.5" fill="#2B2340"/>
            <circle cx="124" cy="102" r="2" fill="#FFFFFF"/>
          </g>
          <path class="l-mata-senang" d="M66 104 Q 76 94 86 104" fill="none" stroke="#2B2340"
                stroke-width="4" stroke-linecap="round" style="display:none;"/>
          <path class="l-mata-senang-kanan" d="M114 104 Q 124 94 134 104" fill="none" stroke="#2B2340"
                stroke-width="4" stroke-linecap="round" style="display:none;"/>
          <ellipse class="l-bibir" cx="88" cy="122" rx="5" ry="2.6" fill="#B0327E" opacity="0.35"/>
          <ellipse class="l-bibir" cx="112" cy="122" rx="5" ry="2.6" fill="#B0327E" opacity="0.35"/>
          <path class="l-mulut-senyum" d="M86 128 Q 100 140 114 128" fill="none"
                stroke="#2B2340" stroke-width="4" stroke-linecap="round"/>
          <path class="l-mulut-oh" d="M94 130 Q 100 138 106 130 Z" fill="#2B2340" style="display:none;"/>
        </g>
      </svg>`;
    return container.querySelector(".lumi");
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

  window.Lumi = { create, mood };
})();
