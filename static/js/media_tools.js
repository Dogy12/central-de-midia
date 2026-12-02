let mediaJob = null;
let activePlayer = null;
let mediaAbortController = null;
let mediaIsProcessing = false;

function setMediaStatus(msg, isError = false, isLoading = false) {
  const el = document.getElementById("mediaStatus");
  el.textContent = msg;
  el.style.color = isError ? "#ff6b6b" : "var(--accent)";
  el.classList.toggle("loading", isLoading);
}

async function cancelRunningFfmpeg() {
  if (mediaJob && mediaIsProcessing) {
    try {
      await fetch(`/api/media-tools/cancel/${mediaJob.job_id}`, { method: "POST" });
    } catch {
      // ignora erro de rede ao cancelar
    }
  }
  if (mediaAbortController) {
    mediaAbortController.abort();
    mediaAbortController = null;
  }
}

function resetMediaTools() {
  cancelRunningFfmpeg();
  if (activePlayer) {
    activePlayer.pause();
    activePlayer = null;
  }
  mediaJob = null;
  mediaIsProcessing = false;
  document.getElementById("mediaFileInfo").textContent = "MP4, MOV, MKV, AVI, MP3, WAV, M4A...";
  document.getElementById("mediaOptions").classList.add("hidden");
  document.getElementById("mediaCutHelpers").classList.add("hidden");
  document.getElementById("mediaStart").value = "";
  document.getElementById("mediaEnd").value = "";
  document.getElementById("mediaOutputName").value = "";
  document.getElementById("mediaPlayerBox").innerHTML =
    `<p class="muted small">Envie um arquivo de vídeo ou áudio para carregar o player.</p>`;
  document.getElementById("mediaRunBtn").disabled = false;
  setMediaStatus("");
}

function formatSeconds(totalSeconds) {
  const secs = Math.max(0, Math.floor(totalSeconds || 0));
  const h = String(Math.floor(secs / 3600)).padStart(2, "0");
  const m = String(Math.floor((secs % 3600) / 60)).padStart(2, "0");
  const s = String(secs % 60).padStart(2, "0");
  return `${h}:${m}:${s}`;
}

function updateMediaExtBadge() {
  if (!mediaJob) return;
  const action = document.getElementById("mediaAction").value;
  const map = {
    mp4_hd: ".mp4",
    mp3: ".mp3",
    wav: ".wav",
    trim_fast: mediaJob.source_ext,
  };
  document.getElementById("mediaTargetExt").textContent = map[action] || ".mp4";
}

async function handleMediaUpload(file) {
  if (!file) return;

  const info = document.getElementById("mediaFileInfo");
  info.textContent = `Carregando "${file.name}"...`;
  setMediaStatus("Enviando arquivo para o servidor local...", false, true);

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch("/api/media-tools/upload", { method: "POST", body: formData });
    const data = await res.json();
    if (!res.ok) {
      info.textContent = "Falha ao carregar.";
      return setMediaStatus(data.error || "Erro ao carregar mídia.", true);
    }

    mediaJob = data;
    info.textContent = `${data.original_name}`;
    document.getElementById("mediaOutputName").value = `${data.suggested_name}_pronto`;
    document.getElementById("mediaStart").value = "";
    document.getElementById("mediaEnd").value = "";
    document.getElementById("mediaOptions").classList.remove("hidden");

    const playerBox = document.getElementById("mediaPlayerBox");
    playerBox.innerHTML = "";

    const el = document.createElement(data.is_audio ? "audio" : "video");
    el.src = data.media_url;
    el.controls = true;
    playerBox.appendChild(el);
    activePlayer = el;

    document.getElementById("mediaCutHelpers").classList.remove("hidden");
    updateMediaExtBadge();
    setMediaStatus("Mídia carregada! Ajuste o corte se precisar e escolha onde salvar.");
  } catch {
    setMediaStatus("Erro de comunicação com o servidor local.", true);
  }
}

async function initMediaTools() {
  try {
    const res = await fetch("/api/media-tools/status");
    const status = await res.json();
    document.getElementById("ffmpegWarning").classList.toggle("hidden", status.available);
  } catch {
    // ignora
  }

  const dropzone = document.getElementById("mediaDropzone");
  const fileInput = document.getElementById("mediaFileInput");

  fileInput.addEventListener("change", (e) => {
    if (e.target.files[0]) handleMediaUpload(e.target.files[0]);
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
    if (e.dataTransfer.files[0]) handleMediaUpload(e.dataTransfer.files[0]);
  });

  document.getElementById("mediaAction").addEventListener("change", updateMediaExtBadge);

  document.getElementById("mediaMarkStartBtn").onclick = () => {
    if (activePlayer) {
      document.getElementById("mediaStart").value = formatSeconds(activePlayer.currentTime);
    }
  };

  document.getElementById("mediaMarkEndBtn").onclick = () => {
    if (activePlayer) {
      document.getElementById("mediaEnd").value = formatSeconds(activePlayer.currentTime);
    }
  };

  document.getElementById("mediaSelectFolderBtn").onclick = () => {
    pickAndSaveFolder((err) => setMediaStatus(err, true));
  };

  document.getElementById("mediaCancelBtn").onclick = async () => {
    const msg = mediaIsProcessing
      ? "O FFmpeg está processando agora. Deseja interromper e apagar o arquivo incompleto?"
      : "Deseja fechar o vídeo/áudio atual e limpar as marcações de corte?";
    const ok = await showConfirmModal("Cancelar edição de mídia", msg, "Sim, cancelar");
    if (!ok) return;

    if (mediaIsProcessing) {
      await cancelRunningFfmpeg();
      setMediaStatus("Processamento cancelado.", true);
    } else {
      resetMediaTools();
    }
  };

  const runBtn = document.getElementById("mediaRunBtn");
  runBtn.onclick = async () => {
    if (!mediaJob) return;
    const output_folder = document.getElementById("mediaFolderPath").value.trim();
    const output_name = document.getElementById("mediaOutputName").value.trim();
    const action = document.getElementById("mediaAction").value;
    const start_time = document.getElementById("mediaStart").value.trim();
    const end_time = document.getElementById("mediaEnd").value.trim();

    if (!output_folder) {
      return setMediaStatus("Selecione uma pasta de destino.", true);
    }

    runBtn.disabled = true;
    mediaIsProcessing = true;
    mediaAbortController = new AbortController();
    setMediaStatus("Processando com FFmpeg... aguarde.", false, true);

    try {
      const res = await fetch("/api/media-tools/process", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: mediaAbortController.signal,
        body: JSON.stringify({
          job_id: mediaJob.job_id,
          source_ext: mediaJob.source_ext,
          original_name: mediaJob.original_name,
          action,
          start_time,
          end_time,
          output_name,
          output_folder,
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        setMediaStatus(data.error || "Erro ao processar.", true);
      } else {
        setMediaStatus(`Salvo com sucesso em: ${data.output_path}`);
      }
    } catch (err) {
      if (err.name === "AbortError") {
        setMediaStatus("Processamento cancelado.", true);
      } else {
        setMediaStatus("Erro de comunicação com o servidor local.", true);
      }
    } finally {
      mediaIsProcessing = false;
      mediaAbortController = null;
      runBtn.disabled = false;
    }
  };
}