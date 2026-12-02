window.escapeHtml = function (value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
};

window.showConfirmModal = function (title, message, confirmLabel = "Confirmar") {
  return new Promise((resolve) => {
    const modal = document.getElementById("confirmModal");
    const titleEl = document.getElementById("confirmModalTitle");
    const msgEl = document.getElementById("confirmModalMsg");
    const okBtn = document.getElementById("confirmModalOk");
    const cancelBtn = document.getElementById("confirmModalCancel");

    titleEl.textContent = title;
    msgEl.textContent = message;
    okBtn.textContent = confirmLabel;
    modal.classList.remove("hidden");

    const close = (result) => {
      modal.classList.add("hidden");
      okBtn.onclick = null;
      cancelBtn.onclick = null;
      modal.onclick = null;
      resolve(result);
    };

    okBtn.onclick = () => close(true);
    cancelBtn.onclick = () => close(false);
    modal.onclick = (e) => {
      if (e.target === modal) close(false);
    };
  });
};

const FOLDER_INPUT_IDS = [
  "convFolderPath",
  "mergeFolderPath",
  "orgFolderPath",
  "compFolderPath",
  "imgFolderPath",
  "mediaFolderPath",
  "dlFolderPath",
  "dlPlFolderPath",
  "stemsFolderPath",
  "karFolderPath",
];

window.applyFolderToAllTabs = function (folder) {
  if (!folder) return;
  FOLDER_INPUT_IDS.forEach((id) => {
    const el = document.getElementById(id);
    if (el) el.value = folder;
  });
};

window.pickAndSaveFolder = async function (onError) {
  const res = await fetch("/api/settings/select-folder", { method: "POST" });
  const data = await res.json();
  if (data.folder) {
    applyFolderToAllTabs(data.folder);
    fetch("/api/settings/last-folder", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ folder: data.folder }),
    }).catch(() => {});
    return data.folder;
  }
  if (data.error && onError) onError(data.error);
  return null;
};

async function loadLastUsedFolder() {
  try {
    const res = await fetch("/api/settings/last-folder");
    const data = await res.json();
    if (data.folder) applyFolderToAllTabs(data.folder);
  } catch {
    // ignora
  }
}

let lastAccentChecked = "";
function getContrastTextColor(hex) {
  const clean = (hex || "").trim().replace("#", "");
  if (clean.length !== 6) return "#ffffff";
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  const yiq = (r * 299 + g * 587 + b * 114) / 1000;
  return yiq >= 155 ? "#111218" : "#ffffff";
}

function syncAccentContrast() {
  const accent = getComputedStyle(document.documentElement)
    .getPropertyValue("--accent")
    .trim();
  if (!accent || accent === lastAccentChecked) return;
  lastAccentChecked = accent;
  document.documentElement.style.setProperty("--accent-text", getContrastTextColor(accent));
}

document.addEventListener("DOMContentLoaded", () => {
  initTheme();
  initConverter();
  initPdfTools();
  initMediaTools();
  initDownloader();
  initStems();
  initKaraoke();
  loadLastUsedFolder();

  syncAccentContrast();
  const observer = new MutationObserver(syncAccentContrast);
  observer.observe(document.documentElement, {
    attributes: true,
    attributeFilter: ["style"],
  });

  const tabButtons = document.querySelectorAll(".tab-btn");
  const tabPanels = document.querySelectorAll(".tab-panel");

  tabButtons.forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.tab;
      tabButtons.forEach((b) => b.classList.toggle("active", b === btn));
      tabPanels.forEach((p) => p.classList.toggle("active", p.id === `tab-${target}`));
    });
  });

  document.getElementById("refreshTabBtn").addEventListener("click", () => {
    const activeBtn = document.querySelector(".tab-btn.active");
    const tab = activeBtn ? activeBtn.dataset.tab : "converter";

    if (tab === "converter" && typeof resetConverter === "function") {
      resetConverter();
    } else if (tab === "pdf-tools" && typeof resetPdfTools === "function") {
      resetPdfTools();
    } else if (tab === "media-tools" && typeof resetMediaTools === "function") {
      resetMediaTools();
    } else if (tab === "downloader" && typeof resetDownloader === "function") {
      resetDownloader();
    } else if (tab === "stems" && typeof resetStems === "function") {
      resetStems();
    } else if (tab === "karaoke" && typeof resetKaraoke === "function") {
      resetKaraoke();
    }
  });
});