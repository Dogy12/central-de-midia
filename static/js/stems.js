let stemsJob = null;
let stemsPollTimer = null;
let stemsInstallTimer = null;
let stemsActiveJobId = null;
let demucsInstalled = false;

let mixerFolder = "";
let mixerFiles = [];
let lastMixedOutputPath = "";

function setStemsStatus(msg, isError = false, isLoading = false) {
  const el = document.getElementById("stemsStatus");
  el.textContent = msg;
  el.style.color = isError ? "#ff6b6b" : "var(--accent)";
  el.classList.toggle("loading", isLoading);
}

function setStemsInstallStatus(msg, isError = false, isLoading = false) {
  const el = document.getElementById("stemsInstallStatus");
  el.textContent = msg;
  el.style.color = isError ? "#ff6b6b" : "var(--accent)";
  el.classList.toggle("loading", isLoading);
}

function setStemsMixStatus(msg, isError = false, isLoading = false) {
  const el = document.getElementById("stemsMixStatus");
  el.textContent = msg;
  el.style.color = isError ? "#ff6b6b" : "var(--accent)";
  el.classList.toggle("loading", isLoading);
}

function updateSuggestedFolderName() {
  if (!stemsJob) return;
  const model = document.getElementById("stemsModel").value;
  const suffix = model === "htdemucs_ft" ? "_4faixas" : "_6faixas";
  document.getElementById("stemsFolderName").value = `${stemsJob.suggested_name}${suffix}`;
}

function closeStemsMixer() {
  mixerFolder = "";
  mixerFiles = [];
  lastMixedOutputPath = "";
  const sendBtn = document.getElementById("stemsMixSendKarBtn");
  if (sendBtn) sendBtn.classList.add("hidden");
  document.getElementById("stemsMixerCard").classList.add("hidden");
  document.getElementById("stemsMixerList").innerHTML = "";
  setStemsMixStatus("");
}

function resetStems() {
  clearInterval(stemsPollTimer);
  stemsJob = null;
  stemsActiveJobId = null;
  document.getElementById("stemsFileInfo").textContent = "MP3, WAV, M4A, FLAC, MP4...";
  document.getElementById("stemsOptions").classList.add("hidden");
  document.getElementById("stemsProgressWrap").classList.add("hidden");
  document.getElementById("stemsAbortBtn").classList.add("hidden");
  document.getElementById("stemsProgressFill").style.width = "0%";
  document.getElementById("stemsStartBtn").disabled = false;
  setStemsStatus("");
  closeStemsMixer();
  loadStemsHistory();
}

function renderMixerList() {
  const listEl = document.getElementById("stemsMixerList");
  listEl.innerHTML = "";

  if (!mixerFiles.length) {
    listEl.innerHTML = `<p class="muted small">Nenhuma faixa de áudio encontrada nesta pasta.</p>`;
    return;
  }

  mixerFiles.forEach((item) => {
    const label = document.createElement("label");
    label.className = "playlist-item";
    label.innerHTML = `
      <div class="playlist-item-left">
        <input type="checkbox" ${item.selected ? "checked" : ""} />
        <span class="playlist-item-title">${escapeHtml(item.name)}</span>
      </div>
    `;
    const cb = label.querySelector("input");
    cb.addEventListener("change", () => {
      item.selected = cb.checked;
    });
    listEl.appendChild(label);
  });
}

async function openStemsMixer(folderPath) {
  try {
    const res = await fetch("/api/stems/list-folder", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ folder: folderPath }),
    });
    const data = await res.json();
    if (!res.ok) {
      setStemsStatus(data.error || "Não foi possível abrir a pasta para combinar.", true);
      return;
    }

    mixerFolder = data.folder;
    lastMixedOutputPath = "";
    const sendBtn = document.getElementById("stemsMixSendKarBtn");
    if (sendBtn) sendBtn.classList.add("hidden");

    // Já marca por padrão todas as faixas originais exceto vocais e mixes antigos
    mixerFiles = data.files.map((name) => {
      const lower = name.toLowerCase();
      const isOldMix = lower.startsWith("mix_");
      const isVocal = lower.includes("vocais") || lower.includes("vocal");
      return { name, selected: !isOldMix && !isVocal };
    });

    document.getElementById("stemsMixerFolderLabel").textContent =
      `Pasta: ${data.folder_name} — marque as faixas que deseja juntar em um único áudio.`;
    document.getElementById("stemsMixOutputName").value = "Mix_Karaoke";
    renderMixerList();
    setStemsMixStatus("");
    const card = document.getElementById("stemsMixerCard");
    card.classList.remove("hidden");
    card.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } catch {
    setStemsStatus("Erro ao ler as faixas da pasta.", true);
  }
}

async function loadStemsStatus() {
  const versionEl = document.getElementById("demucsVersion");
  const installBtn = document.getElementById("demucsInstallBtn");
  try {
    const res = await fetch("/api/stems/status");
    const data = await res.json();
    demucsInstalled = Boolean(data.installed);

    if (demucsInstalled) {
      versionEl.textContent = `Demucs: v${data.version}`;
      installBtn.textContent = "Atualizar IA";
    } else {
      versionEl.textContent = "Demucs: não instalado";
      installBtn.textContent = "Instalar IA";
    }

    if (data.install_status === "running") {
      installBtn.disabled = true;
      pollInstallStatus();
    }
  } catch {
    versionEl.textContent = "Demucs: indisponível";
  }
}

function pollInstallStatus() {
  const installBtn = document.getElementById("demucsInstallBtn");
  clearInterval(stemsInstallTimer);
  stemsInstallTimer = setInterval(async () => {
    try {
      const res = await fetch("/api/stems/install-status");
      const data = await res.json();

      if (data.status === "running") {
        setStemsInstallStatus(data.message, false, true);
      } else if (data.status === "done") {
        clearInterval(stemsInstallTimer);
        installBtn.disabled = false;
        setStemsInstallStatus(data.message, false, false);
        loadStemsStatus();
      } else if (data.status === "error") {
        clearInterval(stemsInstallTimer);
        installBtn.disabled = false;
        setStemsInstallStatus(data.message, true, false);
      }
    } catch {
      clearInterval(stemsInstallTimer);
      installBtn.disabled = false;
    }
  }, 1500);
}

async function loadStemsHistory() {
  const tbody = document.getElementById("stemsHistoryBody");
  const res = await fetch("/api/history?tool=stems");
  const items = await res.json();

  if (!items.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="muted">Nenhuma separação registrada ainda.</td></tr>`;
    return;
  }

  tbody.innerHTML = "";
  items.forEach((item) => {
    const isMixItem = String(item.action || "").startsWith("Mix ");
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${escapeHtml(item.created_at)}</td>
      <td>${escapeHtml(item.action)}</td>
      <td>${escapeHtml(item.source_name)}</td>
      <td title="${escapeHtml(item.output_path)}">${escapeHtml(item.output_name)}</td>
      <td>
        <div class="table-actions">
          ${
            isMixItem
              ? '<button class="btn-secondary btn-sm send-kar-btn">Karaokê</button>'
              : '<button class="btn-secondary btn-sm mix-folder-btn">Combinar</button>'
          }
          <button class="btn-secondary btn-sm open-folder-btn">Abrir pasta</button>
          <button class="btn-secondary btn-sm del-hist-btn">Excluir</button>
        </div>
      </td>
    `;

    const mixBtn = tr.querySelector(".mix-folder-btn");
    if (mixBtn) {
      mixBtn.onclick = () => openStemsMixer(item.output_path);
    }

    const sendKarBtn = tr.querySelector(".send-kar-btn");
    if (sendKarBtn) {
      sendKarBtn.onclick = () => {
        if (typeof loadKaraokeFromStems === "function") {
          loadKaraokeFromStems(item.output_path);
        }
      };
    }

    tr.querySelector(".open-folder-btn").onclick = async () => {
      const r = await fetch("/api/history/open-folder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: item.output_path }),
      });
      if (!r.ok) setStemsStatus("Pasta ou arquivo não encontrado no disco.", true);
    };

    tr.querySelector(".del-hist-btn").onclick = async () => {
      const ok = await showConfirmModal(
        "Excluir do histórico",
        `Remover "${item.output_name}" da lista do histórico? (Os arquivos salvos no PC não serão apagados.)`,
        "Excluir"
      );
      if (!ok) return;
      await fetch(`/api/history/${item.id}`, { method: "DELETE" });
      loadStemsHistory();
    };

    tbody.appendChild(tr);
  });
}

async function handleStemsUpload(file) {
  if (!file) return;

  const info = document.getElementById("stemsFileInfo");
  info.textContent = `Carregando "${file.name}"...`;
  setStemsStatus("Enviando música para o servidor local...", false, true);

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch("/api/stems/upload", { method: "POST", body: formData });
    const data = await res.json();
    if (!res.ok) {
      info.textContent = "Falha ao carregar.";
      return setStemsStatus(data.error || "Erro ao carregar arquivo.", true);
    }

    stemsJob = data;
    info.textContent = data.original_name;
    updateSuggestedFolderName();
    document.getElementById("stemsOptions").classList.remove("hidden");
    setStemsStatus("Música carregada! Escolha o modo, a qualidade e a pasta de destino.");
  } catch {
    setStemsStatus("Erro de comunicação com o servidor local.", true);
  }
}

async function promptDeleteSilentStems(outputDir, silentFiles) {
  if (!silentFiles || !silentFiles.length) return;

  const namesList = silentFiles.map((f) => f.name).join(", ");
  const plural = silentFiles.length > 1;
  const msg =
    `O app detectou ${plural ? "faixas praticamente mudas" : "uma faixa praticamente muda"} ` +
    `(${namesList}). Isso normalmente acontece quando a música não tem ${plural ? "esses instrumentos" : "esse instrumento"} ` +
    `e sobra apenas um leve vazamento de som quase inaudível. ` +
    `Deseja apagar ${plural ? "esses arquivos" : "esse arquivo"} para deixar a pasta mais limpa?`;

  const ok = await showConfirmModal(
    plural ? "Faixas quase mudas detectadas" : "Faixa quase muda detectada",
    msg,
    plural ? "Apagar faixas vazias" : "Apagar faixa vazia"
  );

  if (!ok) return;

  try {
    const res = await fetch("/api/stems/delete-files", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        output_dir: outputDir,
        files: silentFiles.map((f) => f.path),
      }),
    });
    const data = await res.json();
    if (res.ok && data.deleted && data.deleted.length) {
      setStemsStatus(
        `Concluído! ${data.deleted.length} faixa(s) quase muda(s) removida(s). Restante salvo em: ${outputDir}`
      );
      if (mixerFolder === outputDir) {
        openStemsMixer(outputDir);
      }
    }
  } catch {
    setStemsStatus("Não foi possível remover os arquivos vazios automaticamente.", true);
  }
}

function startStemsPolling(jobId) {
  stemsActiveJobId = jobId;
  const startBtn = document.getElementById("stemsStartBtn");
  const abortBtn = document.getElementById("stemsAbortBtn");
  const progressWrap = document.getElementById("stemsProgressWrap");
  const progressFill = document.getElementById("stemsProgressFill");

  progressWrap.classList.remove("hidden");
  abortBtn.classList.remove("hidden");
  progressFill.style.width = "3%";

  clearInterval(stemsPollTimer);
  stemsPollTimer = setInterval(async () => {
    const res = await fetch(`/api/stems/progress/${jobId}`);
    const data = await res.json();

    progressFill.style.width = `${data.percent || 0}%`;
    const isFinished =
      data.status === "done" || data.status === "error" || data.status === "cancelled";

    setStemsStatus(
      data.message,
      data.status === "error" || data.status === "cancelled",
      !isFinished
    );

    if (isFinished) {
      clearInterval(stemsPollTimer);
      stemsActiveJobId = null;
      abortBtn.classList.add("hidden");
      startBtn.disabled = false;
      if (data.status === "done") {
        stemsJob = null;
        document.getElementById("stemsOptions").classList.add("hidden");
        document.getElementById("stemsFileInfo").textContent = "MP3, WAV, M4A, FLAC, MP4...";
        loadStemsHistory();
        openStemsMixer(data.output_path);

        if (data.silent_files && data.silent_files.length) {
          promptDeleteSilentStems(data.output_path, data.silent_files);
        }
      }
    }
  }, 700);
}

function initStems() {
  loadStemsStatus();
  loadStemsHistory();

  const installBtn = document.getElementById("demucsInstallBtn");
  const dropzone = document.getElementById("stemsDropzone");
  const fileInput = document.getElementById("stemsFileInput");
  const modelSelect = document.getElementById("stemsModel");
  const startBtn = document.getElementById("stemsStartBtn");
  const cancelBtn = document.getElementById("stemsCancelBtn");
  const abortBtn = document.getElementById("stemsAbortBtn");

  modelSelect.addEventListener("change", updateSuggestedFolderName);

  // --- Controles do Combinador de Faixas ---
  document.getElementById("stemsMixKaraokeBtn").onclick = () => {
    mixerFiles.forEach((f) => {
      const lower = f.name.toLowerCase();
      const isVocal = lower.includes("vocais") || lower.includes("vocal");
      const isOldMix = lower.startsWith("mix_");
      f.selected = !isVocal && !isOldMix;
    });
    document.getElementById("stemsMixOutputName").value = "Mix_Karaoke";
    renderMixerList();
  };

  document.getElementById("stemsMixAllBtn").onclick = () => {
    mixerFiles.forEach((f) => {
      f.selected = !f.name.toLowerCase().startsWith("mix_");
    });
    renderMixerList();
  };

  document.getElementById("stemsMixNoneBtn").onclick = () => {
    mixerFiles.forEach((f) => (f.selected = false));
    renderMixerList();
  };

  document.getElementById("stemsMixCloseBtn").onclick = closeStemsMixer;

  document.getElementById("stemsMixOpenFolderBtn").onclick = async () => {
    if (!mixerFolder) return;
    await fetch("/api/history/open-folder", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ path: mixerFolder }),
    });
  };

  document.getElementById("stemsMixSendKarBtn").onclick = () => {
    if (lastMixedOutputPath && typeof loadKaraokeFromStems === "function") {
      loadKaraokeFromStems(lastMixedOutputPath);
    }
  };

  const mixRunBtn = document.getElementById("stemsMixRunBtn");
  mixRunBtn.onclick = async () => {
    const selected = mixerFiles.filter((f) => f.selected).map((f) => f.name);
    if (selected.length < 2) {
      return setStemsMixStatus("Marque pelo menos 2 faixas para combinar.", true);
    }

    const output_name = document.getElementById("stemsMixOutputName").value.trim() || "Mix_Personalizado";
    const output_format = document.getElementById("stemsMixFormat").value;

    mixRunBtn.disabled = true;
    setStemsMixStatus(`Combinando ${selected.length} faixas...`, false, true);

    try {
      const res = await fetch("/api/stems/mix", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          folder: mixerFolder,
          files: selected,
          output_name,
          output_format,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setStemsMixStatus(data.error || "Erro ao combinar faixas.", true);
      } else {
        lastMixedOutputPath = data.output_path;
        document.getElementById("stemsMixSendKarBtn").classList.remove("hidden");
        setStemsMixStatus(`Pronto! Salvo em: ${data.output_path}`);
        loadStemsHistory();
      }
    } catch {
      setStemsMixStatus("Erro de comunicação com o servidor local.", true);
    } finally {
      mixRunBtn.disabled = false;
    }
  };

  // --- Controles da Separação ---
  installBtn.onclick = async () => {
    const actionLabel = demucsInstalled ? "atualizar" : "instalar";
    const ok = await showConfirmModal(
      demucsInstalled ? "Atualizar Motor de IA" : "Instalar Motor de IA (Demucs)",
      `Deseja ${actionLabel} o Demucs agora? Na primeira instalação ele baixa ~1,5 GB a 2,5 GB (PyTorch + IA) e pode levar alguns minutos.`,
      demucsInstalled ? "Atualizar" : "Instalar agora"
    );
    if (!ok) return;

    installBtn.disabled = true;
    setStemsInstallStatus("Iniciando instalação do Demucs...", false, true);

    try {
      const res = await fetch("/api/stems/install", { method: "POST" });
      const data = await res.json();
      setStemsInstallStatus(data.message, false, true);
      pollInstallStatus();
    } catch {
      installBtn.disabled = false;
      setStemsInstallStatus("Erro de comunicação ao iniciar instalação.", true);
    }
  };

  fileInput.addEventListener("change", (e) => {
    if (e.target.files[0]) handleStemsUpload(e.target.files[0]);
    e.target.value = "";
  });

  dropzone.addEventListener("dragover", (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });

  dropzone.addEventListener("dragleave", () => {
    dropzone.classList.remove("dragover");
  });

  dropzone.addEventListener("drop", (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
    if (e.dataTransfer.files[0]) handleStemsUpload(e.dataTransfer.files[0]);
  });

  document.getElementById("stemsSelectFolderBtn").onclick = () => {
    pickAndSaveFolder((err) => setStemsStatus(err, true));
  };

  cancelBtn.onclick = async () => {
    const ok = await showConfirmModal(
      "Cancelar separação",
      "Deseja descartar a música carregada nesta aba?",
      "Sim, cancelar"
    );
    if (ok) resetStems();
  };

  abortBtn.onclick = async () => {
    if (!stemsActiveJobId) return;
    const ok = await showConfirmModal(
      "Interromper IA",
      "Tem certeza que deseja interromper a separação de faixas em andamento?",
      "Interromper"
    );
    if (!ok) return;
    await fetch(`/api/stems/cancel/${stemsActiveJobId}`, { method: "POST" });
    setStemsStatus("Cancelando processamento da IA...", true);
  };

  startBtn.onclick = async () => {
    if (!stemsJob) return;
    if (!demucsInstalled) {
      return setStemsStatus(
        "Instale o motor de IA clicando em 'Instalar IA' no topo desta aba primeiro.",
        true
      );
    }

    const output_folder = document.getElementById("stemsFolderPath").value.trim();
    const subfolder_name = document.getElementById("stemsFolderName").value.trim();
    const output_format = document.getElementById("stemsFormat").value;
    const model = document.getElementById("stemsModel").value;
    const quality = document.getElementById("stemsQuality").value;

    if (!output_folder) {
      return setStemsStatus("Selecione uma pasta de destino.", true);
    }

    startBtn.disabled = true;
    setStemsStatus("Iniciando separação de faixas...", false, true);

    const res = await fetch("/api/stems/separate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: stemsJob.job_id,
        source_ext: stemsJob.source_ext,
        original_name: stemsJob.original_name,
        subfolder_name,
        output_folder,
        output_format,
        model,
        quality,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      startBtn.disabled = false;
      return setStemsStatus(data.error || "Erro ao iniciar separação.", true);
    }

    startStemsPolling(data.job_id);
  };
}