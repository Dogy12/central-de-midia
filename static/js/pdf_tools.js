let mergeFiles = [];
let orgJob = null;
let orgPages = [];
let compJob = null;
let imgJob = null;

function formatBytes(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function setStatus(id, msg, isError = false, isLoading = false) {
  const el = document.getElementById(id);
  el.textContent = msg;
  el.style.color = isError ? "#ff6b6b" : "var(--accent)";
  el.classList.toggle("loading", isLoading);
}

function resetMergeSubtab() {
  mergeFiles = [];
  renderMergeList();
  document.getElementById("mergeOutputName").value = "boletim_unido";
  setStatus("mergeStatus", "");
}

function resetOrgSubtab() {
  orgJob = null;
  orgPages = [];
  document.getElementById("orgFileInfo").textContent = "Nenhum arquivo carregado";
  document.getElementById("orgWorkspace").classList.add("hidden");
  document.getElementById("orgPagesGrid").innerHTML = "";
  setStatus("orgStatus", "");
}

function resetCompSubtab() {
  compJob = null;
  document.getElementById("compFileInfo").textContent = "Nenhum arquivo carregado";
  document.getElementById("compOptions").classList.add("hidden");
  setStatus("compStatus", "");
}

function resetImgSubtab() {
  imgJob = null;
  document.getElementById("imgFileInfo").textContent = "Nenhum arquivo carregado";
  document.getElementById("imgOptions").classList.add("hidden");
  setStatus("imgStatus", "");
}

function resetPdfTools() {
  const activeSub = document.querySelector(".subtab-btn.active")?.dataset.subtab;
  if (activeSub === "merge") resetMergeSubtab();
  else if (activeSub === "organize") resetOrgSubtab();
  else if (activeSub === "compress") resetCompSubtab();
  else if (activeSub === "images") resetImgSubtab();
}

function setupPdfDropzone(inputId, onFiles, { multiple = false, statusId = null } = {}) {
  const input = document.getElementById(inputId);
  const dropzone = input.closest(".dropzone");

  const processFiles = (fileList) => {
    const allFiles = Array.from(fileList);
    if (!allFiles.length) return;

    const pdfs = allFiles.filter((f) => f.name.toLowerCase().endsWith(".pdf"));
    if (!pdfs.length) {
      if (statusId) setStatus(statusId, "Arraste ou selecione apenas arquivos .pdf.", true);
      return;
    }

    onFiles(multiple ? pdfs : pdfs[0]);
  };

  input.addEventListener("change", (e) => {
    processFiles(e.target.files);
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
    processFiles(e.dataTransfer.files);
  });
}

async function uploadSinglePdf(file) {
  const formData = new FormData();
  formData.append("file", file);
  const res = await fetch("/api/pdf-tools/upload", { method: "POST", body: formData });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || "Erro ao carregar PDF.");
  return data;
}

function renderMergeList() {
  const ul = document.getElementById("mergeFileList");
  ul.innerHTML = "";

  mergeFiles.forEach((file, idx) => {
    const li = document.createElement("li");
    li.className = "file-list-item";
    li.innerHTML = `
      <span><strong>${idx + 1}.</strong> ${escapeHtml(file.name)} (${formatBytes(file.size)})</span>
      <div class="table-actions">
        <button class="btn-secondary btn-sm up-btn" ${idx === 0 ? "disabled" : ""}>↑</button>
        <button class="btn-secondary btn-sm down-btn" ${idx === mergeFiles.length - 1 ? "disabled" : ""}>↓</button>
        <button class="btn-secondary btn-sm rem-btn">Remover</button>
      </div>
    `;

    li.querySelector(".up-btn").onclick = () => {
      [mergeFiles[idx - 1], mergeFiles[idx]] = [mergeFiles[idx], mergeFiles[idx - 1]];
      renderMergeList();
    };
    li.querySelector(".down-btn").onclick = () => {
      [mergeFiles[idx + 1], mergeFiles[idx]] = [mergeFiles[idx], mergeFiles[idx + 1]];
      renderMergeList();
    };
    li.querySelector(".rem-btn").onclick = () => {
      mergeFiles.splice(idx, 1);
      renderMergeList();
    };

    ul.appendChild(li);
  });
}

function renderOrgPages() {
  const grid = document.getElementById("orgPagesGrid");
  grid.innerHTML = "";

  orgPages.forEach((p, idx) => {
    const card = document.createElement("div");
    card.className = `org-page-card ${p.included ? "selected" : "excluded"}`;
    card.innerHTML = `
      <div class="org-thumb-box">
        <img src="${p.url}" style="transform: rotate(${p.rotation}deg);" alt="Página ${p.page}" />
      </div>
      <span class="muted small">Pág. original ${p.page}</span>
      <div class="org-page-controls">
        <button class="btn-secondary btn-sm left-btn" title="Mover esquerda" ${idx === 0 ? "disabled" : ""}>◀</button>
        <button class="btn-secondary btn-sm rot-btn" title="Girar 90°">↻</button>
        <button class="btn-secondary btn-sm right-btn" title="Mover direita" ${idx === orgPages.length - 1 ? "disabled" : ""}>▶</button>
        <button class="btn-secondary btn-sm toggle-btn">${p.included ? "Manter" : "Removida"}</button>
      </div>
    `;

    card.querySelector(".left-btn").onclick = () => {
      [orgPages[idx - 1], orgPages[idx]] = [orgPages[idx], orgPages[idx - 1]];
      renderOrgPages();
    };
    card.querySelector(".right-btn").onclick = () => {
      [orgPages[idx + 1], orgPages[idx]] = [orgPages[idx], orgPages[idx + 1]];
      renderOrgPages();
    };
    card.querySelector(".rot-btn").onclick = () => {
      p.rotation = (p.rotation + 90) % 360;
      renderOrgPages();
    };
    card.querySelector(".toggle-btn").onclick = () => {
      p.included = !p.included;
      renderOrgPages();
    };

    grid.appendChild(card);
  });
}

function initPdfTools() {
  const subBtns = document.querySelectorAll(".subtab-btn");
  const subPanels = document.querySelectorAll(".subtab-panel");
  subBtns.forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.dataset.subtab;
      subBtns.forEach((b) => b.classList.toggle("active", b === btn));
      subPanels.forEach((p) => p.classList.toggle("active", p.id === `subtab-${target}`));
    });
  });

  // --- Merge ---
  setupPdfDropzone(
    "mergeFileInput",
    (files) => {
      mergeFiles.push(...files);
      renderMergeList();
      setStatus("mergeStatus", "");
    },
    { multiple: true, statusId: "mergeStatus" }
  );

  document.getElementById("mergeSelectFolderBtn").onclick = () =>
    pickAndSaveFolder((err) => setStatus("mergeStatus", err, true));

  document.getElementById("mergeCancelBtn").onclick = async () => {
    const ok = await showConfirmModal(
      "Cancelar junção",
      "Deseja limpar a lista de PDFs adicionados?",
      "Sim, cancelar"
    );
    if (ok) resetMergeSubtab();
  };

  document.getElementById("mergeRunBtn").onclick = async () => {
    const folder = document.getElementById("mergeFolderPath").value.trim();
    const name = document.getElementById("mergeOutputName").value.trim();
    if (mergeFiles.length < 2) return setStatus("mergeStatus", "Adicione pelo menos 2 PDFs.", true);
    if (!folder) return setStatus("mergeStatus", "Escolha uma pasta de destino.", true);

    const formData = new FormData();
    mergeFiles.forEach((f) => formData.append("files", f));
    formData.append("output_name", name);
    formData.append("output_folder", folder);

    setStatus("mergeStatus", "Juntando PDFs...", false, true);
    const res = await fetch("/api/pdf-tools/merge", { method: "POST", body: formData });
    const data = await res.json();
    if (!res.ok) return setStatus("mergeStatus", data.error, true);

    mergeFiles = [];
    renderMergeList();
    setStatus("mergeStatus", `PDF unido salvo em: ${data.output_path}`);
  };

  // --- Organize ---
  setupPdfDropzone(
    "orgFileInput",
    async (file) => {
      setStatus("orgStatus", "Carregando páginas...", false, true);
      try {
        orgJob = await uploadSinglePdf(file);
        orgPages = orgJob.previews.map((url, idx) => ({
          page: idx + 1,
          url,
          rotation: 0,
          included: true,
        }));
        document.getElementById("orgFileInfo").textContent = `${orgJob.original_name} (${orgJob.page_count} pág.)`;
        document.getElementById("orgOutputName").value = `${orgJob.suggested_name}_editado`;
        document.getElementById("orgWorkspace").classList.remove("hidden");
        renderOrgPages();
        setStatus("orgStatus", "Páginas prontas para edição.");
      } catch (err) {
        setStatus("orgStatus", err.message, true);
      }
    },
    { statusId: "orgStatus" }
  );

  document.getElementById("orgSelectFolderBtn").onclick = () =>
    pickAndSaveFolder((err) => setStatus("orgStatus", err, true));

  document.getElementById("orgSelectAllBtn").onclick = () => {
    orgPages.forEach((p) => (p.included = true));
    renderOrgPages();
  };
  document.getElementById("orgClearAllBtn").onclick = () => {
    orgPages.forEach((p) => (p.included = false));
    renderOrgPages();
  };

  document.getElementById("orgCancelBtn").onclick = async () => {
    const ok = await showConfirmModal(
      "Cancelar edição de páginas",
      "Deseja descartar todas as rotações e seleções feitas neste PDF?",
      "Sim, cancelar"
    );
    if (ok) resetOrgSubtab();
  };

  document.getElementById("orgSaveBtn").onclick = async () => {
    if (!orgJob) return;
    const folder = document.getElementById("orgFolderPath").value.trim();
    const name = document.getElementById("orgOutputName").value.trim();
    const selected = orgPages.filter((p) => p.included).map((p) => ({
      page: p.page,
      rotation: p.rotation,
    }));

    if (!selected.length) return setStatus("orgStatus", "Mantenha pelo menos 1 página.", true);
    if (!folder) return setStatus("orgStatus", "Escolha uma pasta de destino.", true);

    setStatus("orgStatus", "Salvando PDF editado...", false, true);
    const res = await fetch("/api/pdf-tools/organize", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: orgJob.job_id,
        pages: selected,
        original_name: orgJob.original_name,
        output_name: name,
        output_folder: folder,
      }),
    });
    const data = await res.json();
    if (!res.ok) return setStatus("orgStatus", data.error, true);
    setStatus("orgStatus", `Salvo em: ${data.output_path}`);
  };

  // --- Compress ---
  setupPdfDropzone(
    "compFileInput",
    async (file) => {
      setStatus("compStatus", "Carregando PDF...", false, true);
      try {
        compJob = await uploadSinglePdf(file);
        document.getElementById("compFileInfo").textContent =
          `${compJob.original_name} — ${formatBytes(compJob.size_bytes)}`;
        document.getElementById("compOutputName").value = `${compJob.suggested_name}_leve`;
        document.getElementById("compOptions").classList.remove("hidden");
        setStatus("compStatus", "Escolha o nível e a pasta para comprimir.");
      } catch (err) {
        setStatus("compStatus", err.message, true);
      }
    },
    { statusId: "compStatus" }
  );

  document.getElementById("compSelectFolderBtn").onclick = () =>
    pickAndSaveFolder((err) => setStatus("compStatus", err, true));

  document.getElementById("compCancelBtn").onclick = async () => {
    const ok = await showConfirmModal(
      "Cancelar compressão",
      "Deseja descartar o PDF carregado para compressão?",
      "Sim, cancelar"
    );
    if (ok) resetCompSubtab();
  };

  document.getElementById("compRunBtn").onclick = async () => {
    if (!compJob) return;
    const folder = document.getElementById("compFolderPath").value.trim();
    const name = document.getElementById("compOutputName").value.trim();
    const level = document.getElementById("compLevel").value;
    if (!folder) return setStatus("compStatus", "Escolha uma pasta de destino.", true);

    setStatus("compStatus", "Comprimindo PDF...", false, true);
    const res = await fetch("/api/pdf-tools/compress", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: compJob.job_id,
        level,
        original_name: compJob.original_name,
        output_name: name,
        output_folder: folder,
      }),
    });
    const data = await res.json();
    if (!res.ok) return setStatus("compStatus", data.error, true);

    const savedPct = Math.max(0, Math.round((1 - data.final_size / data.original_size) * 100));
    setStatus(
      "compStatus",
      `Pronto! De ${formatBytes(data.original_size)} para ${formatBytes(data.final_size)} (-${savedPct}%). Salvo em: ${data.output_path}`
    );
  };

  // --- PDF para Imagens ---
  setupPdfDropzone(
    "imgFileInput",
    async (file) => {
      setStatus("imgStatus", "Carregando PDF...", false, true);
      try {
        imgJob = await uploadSinglePdf(file);
        document.getElementById("imgFileInfo").textContent =
          `${imgJob.original_name} (${imgJob.page_count} páginas)`;
        document.getElementById("imgPrefix").value = imgJob.suggested_name;
        document.getElementById("imgOptions").classList.remove("hidden");
        setStatus("imgStatus", "Escolha o formato e a pasta de destino.");
      } catch (err) {
        setStatus("imgStatus", err.message, true);
      }
    },
    { statusId: "imgStatus" }
  );

  document.getElementById("imgSelectFolderBtn").onclick = () =>
    pickAndSaveFolder((err) => setStatus("imgStatus", err, true));

  document.getElementById("imgCancelBtn").onclick = async () => {
    const ok = await showConfirmModal(
      "Cancelar exportação",
      "Deseja descartar o PDF carregado para exportação de imagens?",
      "Sim, cancelar"
    );
    if (ok) resetImgSubtab();
  };

  document.getElementById("imgRunBtn").onclick = async () => {
    if (!imgJob) return;
    const folder = document.getElementById("imgFolderPath").value.trim();
    const prefix = document.getElementById("imgPrefix").value.trim();
    const img_format = document.getElementById("imgFormat").value;
    const dpi = parseInt(document.getElementById("imgDpi").value, 10);
    if (!folder) return setStatus("imgStatus", "Escolha uma pasta de destino.", true);

    setStatus("imgStatus", "Exportando páginas como imagens...", false, true);
    const res = await fetch("/api/pdf-tools/to-images", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: imgJob.job_id,
        prefix,
        img_format,
        dpi,
        original_name: imgJob.original_name,
        output_folder: folder,
      }),
    });
    const data = await res.json();
    if (!res.ok) return setStatus("imgStatus", data.error, true);
    setStatus("imgStatus", `${data.count} imagens salvas em: ${data.output_folder}`);
  };
}