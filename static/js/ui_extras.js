(function () {
  let lastToastMsg = "";
  let lastToastAt = 0;

  window.showToast = function (message, type = "info", duration = 4200) {
    const container = document.getElementById("toastContainer");
    const text = String(message || "").trim();
    if (!container || !text) return;

    const now = Date.now();
    if (text === lastToastMsg && now - lastToastAt < 1800) return;
    lastToastMsg = text;
    lastToastAt = now;

    const toast = document.createElement("div");
    toast.className = `toast toast-${type}`;
    toast.innerHTML = `
      <span class="toast-dot"></span>
      <span class="toast-text"></span>
      <button class="toast-close" type="button" aria-label="Fechar">✕</button>
    `;
    toast.querySelector(".toast-text").textContent = text;

    const removeToast = () => {
      toast.classList.add("toast-out");
      setTimeout(() => toast.remove(), 220);
    };

    toast.querySelector(".toast-close").onclick = removeToast;
    container.appendChild(toast);

    while (container.children.length > 3) {
      container.firstElementChild.remove();
    }

    setTimeout(removeToast, duration);
  };

  function setupStatusToastObserver() {
    const targets = document.querySelectorAll(".status-msg");
    const observer = new MutationObserver((mutations) => {
      for (const m of mutations) {
        const el = m.target.nodeType === 3 ? m.target.parentElement : m.target;
        if (!el || !el.classList.contains("status-msg")) continue;
        if (el.classList.contains("loading")) continue;

        const msg = (el.textContent || "").trim();
        if (!msg) continue;

        const color = (el.style.color || "").toLowerCase();
        const isError =
          color.includes("255, 107, 107") ||
          color.includes("#ff6b6b") ||
          /^erro|falha|cancelad|não encontrado|selecione|carregue|cole/i.test(msg);

        const isSuccess =
          /^pronto|concluíd|salvo|salva|importad|atualizad|instalad|todas as linhas/i.test(msg);

        if (isError) {
          window.showToast(msg, "error", 5000);
        } else if (isSuccess) {
          window.showToast(msg, "success", 4200);
        }
      }
    });

    targets.forEach((el) => {
      observer.observe(el, { childList: true, characterData: true, subtree: true });
    });
  }

  function setDiag(dotId, textId, state, label) {
    const dot = document.getElementById(dotId);
    const txt = document.getElementById(textId);
    if (dot) {
      dot.classList.remove("ok", "warn", "off");
      dot.classList.add(state);
    }
    if (txt) txt.textContent = label;
  }

  function refreshAboutDiagnostics() {
    // 1. FFmpeg (baseado no banner da aba Vídeo & Áudio)
    const ffWarn = document.getElementById("ffmpegWarning");
    if (ffWarn && !ffWarn.classList.contains("hidden")) {
      setDiag("diagFfmpegDot", "diagFfmpegText", "off", "Não encontrado na pasta bin/");
    } else {
      setDiag("diagFfmpegDot", "diagFfmpegText", "ok", "Pronto na pasta bin/");
    }

    // 2. yt-dlp
    const ytText = (document.getElementById("ytdlpVersion")?.textContent || "").trim();
    if (!ytText || /indisponível|erro|não/i.test(ytText)) {
      setDiag("diagYtdlpDot", "diagYtdlpText", "off", ytText || "Indisponível");
    } else if (/carregando|verificando/i.test(ytText)) {
      setDiag("diagYtdlpDot", "diagYtdlpText", "warn", ytText);
    } else {
      setDiag("diagYtdlpDot", "diagYtdlpText", "ok", ytText.replace(/^yt-dlp:\s*/i, ""));
    }

    // 3. Demucs
    const demText = (document.getElementById("demucsVersion")?.textContent || "").trim();
    if (!demText || /não instalad|indisponível/i.test(demText)) {
      setDiag("diagDemucsDot", "diagDemucsText", "warn", "Não instalada (opcional)");
    } else if (/verificando/i.test(demText)) {
      setDiag("diagDemucsDot", "diagDemucsText", "warn", "Verificando...");
    } else {
      setDiag("diagDemucsDot", "diagDemucsText", "ok", demText.replace(/^Demucs:\s*/i, ""));
    }

    // 4. IA Sync Karaokê
    const karText = (document.getElementById("karAiVersion")?.textContent || "").trim();
    if (!karText || /não instalad|indisponível/i.test(karText)) {
      setDiag("diagKarAiDot", "diagKarAiText", "warn", "Não instalada (opcional)");
    } else if (/verificando/i.test(karText)) {
      setDiag("diagKarAiDot", "diagKarAiText", "warn", "Verificando...");
    } else {
      setDiag("diagKarAiDot", "diagKarAiText", "ok", karText.replace(/^IA Sync:\s*/i, ""));
    }
  }

  function initAboutModal() {
    const modal = document.getElementById("aboutModal");
    const openBtn = document.getElementById("openAboutBtn");
    const closeBtn = document.getElementById("closeAboutBtn");
    const footerBtn = document.getElementById("aboutCloseFooterBtn");
    if (!modal || !openBtn) return;

    const closeModal = () => modal.classList.add("hidden");

    openBtn.onclick = () => {
      refreshAboutDiagnostics();
      modal.classList.remove("hidden");
    };
    if (closeBtn) closeBtn.onclick = closeModal;
    if (footerBtn) footerBtn.onclick = closeModal;

    modal.addEventListener("click", (e) => {
      if (e.target === modal) closeModal();
    });

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !modal.classList.contains("hidden")) {
        closeModal();
      }
    });
  }

  document.addEventListener("DOMContentLoaded", () => {
    setupStatusToastObserver();
    initAboutModal();
  });
})();