const THEME_FIELDS = [
  { key: "--bg-main", label: "Fundo Principal" },
  { key: "--bg-surface", label: "Fundo dos Cartões e Barra" },
  { key: "--bg-elevated", label: "Fundo de Botões e Campos" },
  { key: "--accent", label: "Cor de Destaque (Aba Ativa)" },
  { key: "--accent-hover", label: "Destaque ao Passar Mouse" },
  { key: "--text-primary", label: "Texto Principal" },
  { key: "--text-secondary", label: "Texto Secundário" },
  { key: "--border-color", label: "Cor das Bordas" },
];

let currentTheme = {};

function applyTheme(theme) {
  currentTheme = { ...theme };
  Object.entries(theme).forEach(([key, value]) => {
    document.documentElement.style.setProperty(key, value);
  });
  renderColorControls();
}

function renderColorControls() {
  const container = document.getElementById("colorControls");
  container.innerHTML = "";

  THEME_FIELDS.forEach(({ key, label }) => {
    const item = document.createElement("div");
    item.className = "color-item";

    const lbl = document.createElement("label");
    lbl.textContent = label;
    lbl.htmlFor = `color-${key}`;

    const input = document.createElement("input");
    input.type = "color";
    input.id = `color-${key}`;
    input.value = currentTheme[key] || "#000000";

    input.addEventListener("input", (e) => {
      currentTheme[key] = e.target.value;
      document.documentElement.style.setProperty(key, e.target.value);
    });

    item.append(lbl, input);
    container.appendChild(item);
  });
}

function showThemeStatus(text) {
  const status = document.getElementById("themeStatus");
  status.textContent = text;
  setTimeout(() => {
    status.textContent = "";
  }, 2500);
}

async function initTheme() {
  const res = await fetch("/api/settings/theme");
  const theme = await res.json();
  applyTheme(theme);

  const drawer = document.getElementById("themeDrawer");
  document.getElementById("openThemeBtn").onclick = () => drawer.classList.add("open");
  document.getElementById("closeThemeBtn").onclick = () => drawer.classList.remove("open");

  document.getElementById("saveThemeBtn").onclick = async () => {
    await fetch("/api/settings/theme", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(currentTheme),
    });
    showThemeStatus("Cores salvas no banco local!");
  };

  document.getElementById("resetThemeBtn").onclick = async () => {
    const resReset = await fetch("/api/settings/theme/reset", { method: "POST" });
    const data = await resReset.json();
    applyTheme(data.theme);
    showThemeStatus("Tema padrão restaurado.");
  };

  document.getElementById("exportThemeBtn").onclick = () => {
    const blob = new Blob([JSON.stringify(currentTheme, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "tema-central-midia.json";
    a.click();
    URL.revokeObjectURL(url);
  };

  document.getElementById("importThemeInput").onchange = async (e) => {
    const file = e.target.files[0];
    if (!file) return;
    try {
      const imported = JSON.parse(await file.text());
      applyTheme({ ...currentTheme, ...imported });
      showThemeStatus("Tema importado! Clique em 'Salvar no App' para fixar.");
    } catch {
      showThemeStatus("Arquivo JSON inválido.");
    }
    e.target.value = "";
  };
}