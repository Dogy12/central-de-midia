let currentJob = null;
let convAbortController = null;

function setConvStatus(msg, isError = false, isLoading = false) {
  const el = document.getElementById("convStatus");
  el.textContent = msg;
  el.style.color = isError ? "#ff6b6b" : "var(--accent)";
  el.classList.toggle("loading", isLoading);
}

function resetConverter() {
  if (convAbortController) {
    convAbortController.abort();
    convAbortController = null;
  }
  currentJob = null;
  document.getElementById("convOptions").classList.add("hidden");
  document.getElementById("convFileInfo").textContent = "Nenhum arquivo selecionado";
  document.getElementById("convPageCount").textContent = "";
  document.getElementById("convOutputName").value = "";
  document.getElementById("convPreviewGrid").innerHTML =
    `<p class="muted small">Envie um PDF ou PPTX para visualizar as páginas antes de converter.</p>`;
  document.getElementById("convStartBtn").disabled = false;
  setConvStatus("");
  loadConverterHistory();
}

async function handleFileUpload(file) {
  if (!file) return;

  const fileInfo = document.getElementById("convFileInfo");
  const previewGrid = document.getElementById("convPreviewGrid");
  const optionsBox = document.getElementById("convOptions");

  fileInfo.textContent = `Carregando "${file.name}"...`;
  previewGrid.innerHTML = `<p class="muted small">Gerando pré-visualização das páginas...</p>`;
  setConvStatus("Processando arquivo...", false, true);

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch("/api/converter/upload", {
      method: "POST",
      body: formData,
    });
    const data = await res.json();

    if (!res.ok) {
      setConvStatus(data.error || "Erro ao carregar arquivo.", true);
      fileInfo.textContent = "Falha ao carregar.";
      previewGrid.innerHTML = "";
      return;
    }

    currentJob = data;
    fileInfo.textContent = `${data.original_name} (${data.page_count} páginas)`;
    document.getElementById("convOutputName").value = data.suggested_name;
    document.getElementById("convTargetExt").textContent = data.target_ext;
    document.getElementById("convPageCount").textContent = `${data.page_count} página(s)`;

    const modeGroup = document.getElementById("convModeGroup");
    modeGroup.classList.toggle("hidden", data.source_ext !== ".pdf");

    optionsBox.classList.remove("hidden");

    previewGrid.innerHTML = "";
    data.previews.forEach((url, idx) => {
      const card = document.createElement("div");
      card.className = "preview-item";
      card.innerHTML = `<img src="${url}" alt="Página ${idx + 1}" /><span>Página ${idx + 1}</span>`;
      previewGrid.appendChild(card);
    });

    setConvStatus("Pré-visualização pronta! Escolha o nome e a pasta para salvar.");
  } catch {
    setConvStatus("Erro de comunicação com o servidor local.", true);
  }
}

async function loadConverterHistory() {
  const tbody = document.getElementById("convHistoryBody");
  const res = await fetch("/api/history?tool=converter");
  const items = await res.json();

  if (!items.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="muted">Nenhuma conversão registrada ainda.</td></tr>`;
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
      if (!r.ok) setConvStatus("Arquivo ou pasta não encontrado no disco.", true);
    };

    tr.querySelector(".del-hist-btn").onclick = async () => {
      const ok = await showConfirmModal(
        "Excluir do histórico",
        `Remover "${item.output_name}" da lista do histórico? (O arquivo salvo no PC não será apagado.)`,
        "Excluir"
      );
      if (!ok) return;
      await fetch(`/api/history/${item.id}`, { method: "DELETE" });
      loadConverterHistory();
    };

    tbody.appendChild(tr);
  });
}

function initConverter() {
  const dropzone = document.getElementById("convDropzone");
  const fileInput = document.getElementById("convFileInput");
  const selectFolderBtn = document.getElementById("convSelectFolderBtn");
  const folderInput = document.getElementById("convFolderPath");
  const startBtn = document.getElementById("convStartBtn");
  const cancelBtn = document.getElementById("convCancelBtn");

  fileInput.addEventListener("change", (e) => {
    if (e.target.files[0]) handleFileUpload(e.target.files[0]);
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
    if (e.dataTransfer.files[0]) handleFileUpload(e.dataTransfer.files[0]);
  });

  selectFolderBtn.addEventListener("click", () => {
    pickAndSaveFolder((err) => setConvStatus(err, true));
  });

  cancelBtn.addEventListener("click", async () => {
    const ok = await showConfirmModal(
      "Cancelar conversão",
      "Deseja cancelar e descartar o arquivo carregado nesta aba?",
      "Sim, cancelar"
    );
    if (ok) resetConverter();
  });

  startBtn.addEventListener("click", async () => {
    if (!currentJob) return;
    const output_name = document.getElementById("convOutputName").value.trim();
    const output_folder = folderInput.value.trim();
    const mode = document.getElementById("convMode").value;

    if (!output_folder) {
      setConvStatus("Selecione uma pasta de destino antes de converter.", true);
      return;
    }

    startBtn.disabled = true;
    convAbortController = new AbortController();
    setConvStatus("Convertendo arquivo...", false, true);

    try {
      const res = await fetch("/api/converter/convert", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        signal: convAbortController.signal,
        body: JSON.stringify({
          job_id: currentJob.job_id,
          source_ext: currentJob.source_ext,
          original_name: currentJob.original_name,
          output_name,
          output_folder,
          mode,
        }),
      });
      const data = await res.json();

      if (!res.ok) {
        setConvStatus(data.error || "Erro na conversão.", true);
      } else {
        setConvStatus(`Salvo com sucesso em: ${data.output_path}`);
        currentJob = null;
        document.getElementById("convOptions").classList.add("hidden");
        document.getElementById("convPreviewGrid").innerHTML =
          `<p class="muted small">Conversão concluída! Envie outro arquivo se desejar.</p>`;
        document.getElementById("convFileInfo").textContent = "Nenhum arquivo selecionado";
        loadConverterHistory();
      }
    } catch (err) {
      if (err.name === "AbortError") {
        setConvStatus("Conversão cancelada.");
      } else {
        setConvStatus("Erro de comunicação com o servidor local.", true);
      }
    } finally {
      convAbortController = null;
      startBtn.disabled = false;
    }
  });

  loadConverterHistory();
}