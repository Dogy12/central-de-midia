let dlCurrentInfo = null;
let dlPlaylistEntries = [];
let dlPollTimer = null;
let dlActiveJobId = null;

function setDlStatus(msg, isError = false, isLoading = false) {
  const el = document.getElementById("dlStatus");
  el.textContent = msg;
  el.style.color = isError ? "#ff6b6b" : "var(--accent)";
  el.classList.toggle("loading", isLoading);
}

function resetDownloader() {
  clearInterval(dlPollTimer);
  dlCurrentInfo = null;
  dlPlaylistEntries = [];
  dlActiveJobId = null;
  document.getElementById("dlUrlInput").value = "";
  document.getElementById("dlWorkspace").classList.add("hidden");
  document.getElementById("dlPlaylistWorkspace").classList.add("hidden");
  document.getElementById("dlProgressWrap").classList.add("hidden");
  document.getElementById("dlAbortActiveBtn").classList.add("hidden");
  document.getElementById("dlProgressFill").style.width = "0%";
  document.getElementById("dlUpdateStatus").textContent = "";
  document.getElementById("dlStartBtn").disabled = false;
  document.getElementById("dlPlStartBtn").disabled = false;
  setDlStatus("");
  loadDownloaderHistory();
}

async function loadDownloaderStatus() {
  try {
    const res = await fetch("/api/downloader/status");
    const data = await res.json();
    document.getElementById("ytdlpVersion").textContent = `yt-dlp: v${data.version}`;
  } catch {
    document.getElementById("ytdlpVersion").textContent = "yt-dlp: indisponível";
  }
}

async function loadDownloaderHistory() {
  const tbody = document.getElementById("dlHistoryBody");
  const res = await fetch("/api/history?tool=downloader");
  const items = await res.json();

  if (!items.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="muted">Nenhum download registrado ainda.</td></tr>`;
    return;
  }

  tbody.innerHTML = "";
  items.forEach((item) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `
      <td>${escapeHtml(item.created_at)}</td>
      <td>${escapeHtml(item.action)}</td>
      <td>${escapeHtml(item.source_name)}</td>
      <td title="${escapeHtml(item.output_path)}">${escapeHtml(item.output_name)}</td>
      <td>
        <div class="table-actions">
          <button class="btn-secondary btn-sm open-folder-btn">Abrir pasta</button>
          <button class="btn-secondary btn-sm del-hist-btn">Excluir</button>
        </div>
      </td>
    `;

    tr.querySelector(".open-folder-btn").onclick = async () => {
      const r = await fetch("/api/history/open-folder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: item.output_path }),
      });
      if (!r.ok) setDlStatus("Arquivo ou pasta não encontrado no disco.", true);
    };

    tr.querySelector(".del-hist-btn").onclick = async () => {
      const ok = await showConfirmModal(
        "Excluir do histórico",
        `Remover "${item.output_name}" da lista do histórico? (O arquivo salvo no PC não será apagado.)`,
        "Excluir"
      );
      if (!ok) return;
      await fetch(`/api/history/${item.id}`, { method: "DELETE" });
      loadDownloaderHistory();
    };

    tbody.appendChild(tr);
  });
}

function updatePlaylistCounter() {
  const selected = dlPlaylistEntries.filter((e) => e.selected).length;
  const total = dlPlaylistEntries.length;
  document.getElementById("dlPlaylistCount").textContent =
    `${selected} de ${total} vídeo(s) selecionado(s)`;
}

function renderPlaylistItems() {
  const container = document.getElementById("dlPlaylistItems");
  container.innerHTML = "";

  dlPlaylistEntries.forEach((entry) => {
    const label = document.createElement("label");
    label.className = "playlist-item";
    label.innerHTML = `
      <div class="playlist-item-left">
        <input type="checkbox" ${entry.selected ? "checked" : ""} />
        <span class="playlist-item-title"><strong>${entry.index}.</strong> ${escapeHtml(entry.title)}</span>
      </div>
      <span class="muted small">${escapeHtml(entry.duration)}</span>
    `;

    const cb = label.querySelector("input");
    cb.addEventListener("change", () => {
      entry.selected = cb.checked;
      updatePlaylistCounter();
    });

    container.appendChild(label);
  });

  updatePlaylistCounter();
}

function startProgressPolling(jobId, buttonToUnlock) {
  dlActiveJobId = jobId;
  const progressWrap = document.getElementById("dlProgressWrap");
  const progressFill = document.getElementById("dlProgressFill");
  const abortBtn = document.getElementById("dlAbortActiveBtn");

  progressWrap.classList.remove("hidden");
  abortBtn.classList.remove("hidden");
  progressFill.style.width = "5%";

  clearInterval(dlPollTimer);
  dlPollTimer = setInterval(async () => {
    const pRes = await fetch(`/api/downloader/progress/${jobId}`);
    const pData = await pRes.json();

    progressFill.style.width = `${pData.percent || 0}%`;
    const isFinished =
      pData.status === "done" || pData.status === "error" || pData.status === "cancelled";
    setDlStatus(pData.message, pData.status === "error" || pData.status === "cancelled", !isFinished);

    if (isFinished) {
      clearInterval(dlPollTimer);
      dlActiveJobId = null;
      abortBtn.classList.add("hidden");
      buttonToUnlock.disabled = false;
      if (pData.status === "done") {
        loadDownloaderHistory();
      }
    }
  }, 500);
}

function initDownloader() {
  loadDownloaderStatus();
  loadDownloaderHistory();

  const updateBtn = document.getElementById("ytdlpUpdateBtn");
  const updateStatus = document.getElementById("dlUpdateStatus");
  const fetchBtn = document.getElementById("dlFetchBtn");
  const urlInput = document.getElementById("dlUrlInput");

  const singleWs = document.getElementById("dlWorkspace");
  const mediaTypeSelect = document.getElementById("dlMediaType");
  const qualityGroup = document.getElementById("dlQualityGroup");
  const extBadge = document.getElementById("dlTargetExt");
  const startBtn = document.getElementById("dlStartBtn");

  const playlistWs = document.getElementById("dlPlaylistWorkspace");
  const plMediaTypeSelect = document.getElementById("dlPlMediaType");
  const plQualityGroup = document.getElementById("dlPlQualityGroup");
  const plCreateSubCb = document.getElementById("dlPlCreateSubfolder");
  const plSubInput = document.getElementById("dlPlSubfolderName");
  const plStartBtn = document.getElementById("dlPlStartBtn");

  updateBtn.onclick = async () => {
    updateBtn.disabled = true;
    updateStatus.style.color = "var(--accent)";
    updateStatus.textContent = "Verificando atualizações do yt-dlp...";
    updateStatus.classList.add("loading");

    try {
      const res = await fetch("/api/downloader/update", { method: "POST" });
      const data = await res.json();
      if (!res.ok) {
        updateStatus.style.color = "#ff6b6b";
        updateStatus.textContent = data.error || "Erro ao atualizar.";
      } else {
        updateStatus.textContent = data.message;
      }
    } finally {
      updateStatus.classList.remove("loading");
      updateBtn.disabled = false;
    }
  };

  mediaTypeSelect.addEventListener("change", () => {
    const isAudio = mediaTypeSelect.value === "audio";
    qualityGroup.classList.toggle("hidden", isAudio);
    extBadge.textContent = isAudio ? ".mp3" : ".mp4";
  });

  plMediaTypeSelect.addEventListener("change", () => {
    plQualityGroup.classList.toggle("hidden", plMediaTypeSelect.value === "audio");
  });

  plCreateSubCb.addEventListener("change", () => {
    plSubInput.disabled = !plCreateSubCb.checked;
  });

  fetchBtn.onclick = async () => {
    const url = urlInput.value.trim();
    if (!url) return setDlStatus("Cole um link antes de carregar.", true);

    fetchBtn.disabled = true;
    setDlStatus("Buscando informações...", false, true);
    singleWs.classList.add("hidden");
    playlistWs.classList.add("hidden");

    try {
      const res = await fetch("/api/downloader/info", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url }),
      });
      const data = await res.json();

      if (!res.ok) {
        setDlStatus(data.error || "Não foi possível carregar o link.", true);
        return;
      }

      dlCurrentInfo = { ...data, url };

      if (data.is_playlist) {
        dlPlaylistEntries = data.entries.map((e) => ({ ...e, selected: true }));
        document.getElementById("dlPlaylistTitle").textContent = data.title;
        plSubInput.value = data.suggested_name;
        renderPlaylistItems();
        playlistWs.classList.remove("hidden");
        setDlStatus(`Playlist carregada com ${data.count} vídeo(s). Escolha os que deseja baixar.`);
      } else {
        document.getElementById("dlThumb").src = data.thumbnail || "";
        document.getElementById("dlTitle").textContent = data.title;
        document.getElementById("dlChannel").textContent = `Canal: ${data.uploader}`;
        document.getElementById("dlDuration").textContent = `Duração: ${data.duration}`;
        document.getElementById("dlOutputName").value = data.suggested_name;
        singleWs.classList.remove("hidden");
        setDlStatus("Vídeo carregado! Escolha o formato e a pasta para baixar.");
      }
    } finally {
      fetchBtn.disabled = false;
    }
  };

  document.getElementById("dlSelectAllBtn").onclick = () => {
    dlPlaylistEntries.forEach((e) => (e.selected = true));
    renderPlaylistItems();
  };
  document.getElementById("dlClearAllBtn").onclick = () => {
    dlPlaylistEntries.forEach((e) => (e.selected = false));
    renderPlaylistItems();
  };

  document.getElementById("dlSelectFolderBtn").onclick = () => {
    pickAndSaveFolder((err) => setDlStatus(err, true));
  };

  document.getElementById("dlPlSelectFolderBtn").onclick = () => {
    pickAndSaveFolder((err) => setDlStatus(err, true));
  };

  document.getElementById("dlCancelBtn").onclick = async () => {
    const ok = await showConfirmModal(
      "Cancelar download",
      "Deseja descartar o vídeo carregado e limpar o link?",
      "Sim, cancelar"
    );
    if (ok) resetDownloader();
  };

  document.getElementById("dlPlCancelBtn").onclick = async () => {
    const ok = await showConfirmModal(
      "Cancelar playlist",
      "Deseja descartar a playlist carregada e limpar o link?",
      "Sim, cancelar"
    );
    if (ok) resetDownloader();
  };

  document.getElementById("dlAbortActiveBtn").onclick = async () => {
    if (!dlActiveJobId) return;
    const ok = await showConfirmModal(
      "Interromper download",
      "Tem certeza que deseja interromper o download que está em andamento?",
      "Interromper"
    );
    if (!ok) return;
    await fetch(`/api/downloader/cancel/${dlActiveJobId}`, { method: "POST" });
    setDlStatus("Cancelando download...", true);
  };

  startBtn.onclick = async () => {
    if (!dlCurrentInfo || dlCurrentInfo.is_playlist) return;
    const output_folder = document.getElementById("dlFolderPath").value.trim();
    const output_name = document.getElementById("dlOutputName").value.trim();
    const media_type = mediaTypeSelect.value;
    const quality = document.getElementById("dlQuality").value;

    if (!output_folder) return setDlStatus("Selecione uma pasta de destino.", true);

    startBtn.disabled = true;
    setDlStatus("Iniciando download...", false, true);

    const res = await fetch("/api/downloader/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        is_playlist: false,
        url: dlCurrentInfo.url,
        title: dlCurrentInfo.title,
        output_name,
        output_folder,
        media_type,
        quality,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      startBtn.disabled = false;
      return setDlStatus(data.error || "Erro ao iniciar download.", true);
    }

    startProgressPolling(data.job_id, startBtn);
  };

  plStartBtn.onclick = async () => {
    if (!dlCurrentInfo || !dlCurrentInfo.is_playlist) return;
    const selectedItems = dlPlaylistEntries.filter((e) => e.selected);
    const output_folder = document.getElementById("dlPlFolderPath").value.trim();

    if (!selectedItems.length) return setDlStatus("Marque pelo menos 1 vídeo da playlist.", true);
    if (!output_folder) return setDlStatus("Selecione uma pasta de destino.", true);

    plStartBtn.disabled = true;
    setDlStatus(`Iniciando download de ${selectedItems.length} vídeo(s)...`, false, true);

    const res = await fetch("/api/downloader/download", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        is_playlist: true,
        playlist_title: dlCurrentInfo.title,
        create_subfolder: plCreateSubCb.checked,
        subfolder_name: plSubInput.value.trim(),
        items: selectedItems.map((e) => ({ title: e.title, url: e.url })),
        output_folder,
        media_type: plMediaTypeSelect.value,
        quality: document.getElementById("dlPlQuality").value,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      plStartBtn.disabled = false;
      return setDlStatus(data.error || "Erro ao iniciar download da playlist.", true);
    }

    startProgressPolling(data.job_id, plStartBtn);
  };
}