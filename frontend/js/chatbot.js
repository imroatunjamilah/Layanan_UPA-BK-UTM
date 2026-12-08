/* Ruang obrolan chatbot - UPA BK UTM */
(function () {
  const needRegister = document.getElementById("need-register");
  const chatWrapper = document.getElementById("chat-wrapper");
  const messagesEl = document.getElementById("chat-messages");
  const textEl = document.getElementById("chat-text");
  const sendBtn = document.getElementById("send-btn");
  const handoffBtn = document.getElementById("handoff-btn");
  const crisisBanner = document.getElementById("crisis-banner");

  function bacaSesi() {
    for (const store of [sessionStorage, localStorage]) {
      try {
        const r = JSON.parse(store.getItem("upa_reg") || "null");
        if (r && r.registration_id && r.chat_token) return r;
      } catch (e) { /* lanjut */ }
    }
    return null;
  }

  function pasangResume() {
    const resumeForm = document.getElementById("resume-form");
    const resumeMsg = document.getElementById("resume-msg");
    if (!resumeForm) return;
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
        const sesi = { registration_id: data.registration_id, chat_token: data.chat_token, nama: data.nama };
        try { sessionStorage.setItem("upa_reg", JSON.stringify(sesi)); } catch (e) {}
        try { localStorage.setItem("upa_reg", JSON.stringify(sesi)); } catch (e) {}
        location.href = data.langkah_selanjutnya || "/dass21.html";
      } catch (err) {
        resumeMsg.textContent = "Tidak dapat terhubung ke server. Coba lagi.";
        resumeMsg.className = "form-msg show error";
      }
    });
  }

  const reg = bacaSesi();
  if (!reg) {
    needRegister.classList.remove("hidden");
    pasangResume();
    return;
  }
  chatWrapper.classList.remove("hidden");

  let conversationId = null;
  let busy = false;

  function appendBubble(sender, text) {
    const div = document.createElement("div");
    div.className = "bubble " + (sender === "mahasiswa" ? "mahasiswa" : "bot");
    div.textContent = text;
    messagesEl.appendChild(div);
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function showCrisis() {
    crisisBanner.classList.remove("hidden");
  }

  async function start() {
    try {
      const res = await fetch("/api/chat/start", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ registration_id: reg.registration_id, chat_token: reg.chat_token }),
      });
      const data = await res.json();
      if (!res.ok) { throw new Error(typeof data.detail === "string" ? data.detail : "Gagal membuka obrolan."); }
      conversationId = data.conversation_id;
      if (data.disclaimer) {
        document.getElementById("disclaimer-text").innerHTML =
          data.disclaimer.replace("BUKAN pengganti konseling profesional", "<strong>bukan pengganti konseling profesional</strong>");
      }
      if (data.pesan_pembuka) { appendBubble("bot", data.pesan_pembuka); }
      (data.riwayat || []).forEach((m) => appendBubble(m.sender, m.text));
    } catch (err) {
      appendBubble("bot", "Terjadi kendala membuka obrolan: " + err.message);
    }
  }

  async function send(text) {
    if (busy) return;
    busy = true;
    sendBtn.disabled = true;
    appendBubble("mahasiswa", text);
    textEl.value = "";
    try {
      const res = await fetch("/api/chat/message", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          registration_id: reg.registration_id,
          chat_token: reg.chat_token,
          conversation_id: conversationId,
          text: text,
        }),
      });
      const data = await res.json();
      if (!res.ok) { throw new Error(typeof data.detail === "string" ? data.detail : "Gagal mengirim pesan."); }
      appendBubble("bot", data.reply);
      if (data.eskalasi) { showCrisis(); }
    } catch (err) {
      appendBubble("bot", "Maaf, pesan gagal terkirim: " + err.message);
    } finally {
      busy = false;
      sendBtn.disabled = false;
      textEl.focus();
    }
  }

  sendBtn.addEventListener("click", () => {
    const text = textEl.value.trim();
    if (text) { send(text); }
  });
  textEl.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      const text = textEl.value.trim();
      if (text) { send(text); }
    }
  });
  handoffBtn.addEventListener("click", () => {
    send("Saya ingin berbicara dengan konselor/petugas UPA BK.");
  });

  start();
})();
