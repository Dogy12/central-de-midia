let karJobId = "";
let karPlaybackName = "";
let karPlaybackUrl = "";
let karVocalUrl = "";
let karActiveAudio = "playback"; // "playback" | "vocal"
let karLines = []; // [{ text, start, end, words?: [{ word, start, end }] }]
let karIsTapping = false;
let karIsTapPaused = false;
let karTapIndex = 0;
let karTapStartIdx = 0;
let karPollTimer = null;
let karRafId = null;

let karAiInstalled = false;
let karAiFasterInstalled = false;
let karAiInstallTimer = null;
let karAiAlignTimer = null;

function setKarStatus(msg, isError = false, isLoading = false) {
  const el = document.getElementById("karStatus");
  el.textContent = msg;
  el.style.color = isError ? "#ff6b6b" : "var(--accent)";
  el.classList.toggle("loading", isLoading);
}

function setKarAiInstallStatus(msg, isError = false, isLoading = false) {
  const el = document.getElementById("karAiInstallStatus");
  if (!el) return;
  el.textContent = msg;
  el.style.color = isError ? "#ff6b6b" : "var(--accent)";
  el.classList.toggle("loading", isLoading);
}

async function loadKarAiStatus() {
  const verEl = document.getElementById("karAiVersion");
  const btn = document.getElementById("karAiInstallBtn");
  if (!verEl || !btn) return;
  try {
    const res = await fetch("/api/karaoke/ai-status");
    const data = await res.json();
    karAiInstalled = Boolean(data.installed);
    karAiFasterInstalled = Boolean(data.faster_installed);

    if (karAiInstalled) {
      if (karAiFasterInstalled) {
        verEl.textContent = `IA Sync: stable-ts v${data.version} (CPU Turbo)`;
        btn.textContent = "Atualizar IA";
      } else {
        verEl.textContent = `IA Sync: stable-ts v${data.version} (Padrão)`;
        btn.textContent = "Ativar CPU Turbo";
      }
    } else {
      verEl.textContent = "IA Sync: não instalada";
      btn.textContent = "Instalar IA";
    }

    if (data.install_status === "running") {
      btn.disabled = true;
      pollKarAiInstall();
    }
  } catch {
    verEl.textContent = "IA Sync: indisponível";
  }
}

function pollKarAiInstall() {
  const btn = document.getElementById("karAiInstallBtn");
  clearInterval(karAiInstallTimer);
  karAiInstallTimer = setInterval(async () => {
    try {
      const res = await fetch("/api/karaoke/ai-install-status");
      const data = await res.json();
      if (data.status === "running") {
        setKarAiInstallStatus(data.message, false, true);
      } else if (data.status === "done") {
        clearInterval(karAiInstallTimer);
        btn.disabled = false;
        setKarAiInstallStatus(data.message, false, false);
        loadKarAiStatus();
      } else if (data.status === "error") {
        clearInterval(karAiInstallTimer);
        btn.disabled = false;
        setKarAiInstallStatus(data.message, true, false);
      }
    } catch {
      clearInterval(karAiInstallTimer);
      btn.disabled = false;
    }
  }, 1500);
}

function startKarAiAlignPolling(jobId) {
  const alignBtn = document.getElementById("karAiAlignBtn");
  const abortBtn = document.getElementById("karAiAlignAbortBtn");
  const progressWrap = document.getElementById("karProgressWrap");
  const progressFill = document.getElementById("karProgressFill");

  progressWrap.classList.remove("hidden");
  abortBtn.classList.remove("hidden");
  progressFill.style.width = "4%";

  clearInterval(karAiAlignTimer);
  karAiAlignTimer = setInterval(async () => {
    const res = await fetch(`/api/karaoke/ai-align-progress/${jobId}`);
    const data = await res.json();
    progressFill.style.width = `${data.percent || 0}%`;

    const finished =
      data.status === "done" || data.status === "error" || data.status === "cancelled";
    setKarStatus(
      data.message,
      data.status === "error" || data.status === "cancelled",
      !finished
    );

    if (finished) {
      clearInterval(karAiAlignTimer);
      abortBtn.classList.add("hidden");
      alignBtn.disabled = false;
      if (data.status === "done" && Array.isArray(data.lines) && data.lines.length) {
        karLines = data.lines;
        renderKarLinesTable();
        const audio = document.getElementById("karAudioPlayer");
        updateKarSubtitleAtTime(audio.currentTime || 0);
      }
    }
  }, 700);
}

function formatKarTime(sec) {
  const s = Math.max(0, Number(sec) || 0);
  const m = Math.floor(s / 60);
  const rem = (s % 60).toFixed(2).padStart(5, "0");
  return `${String(m).padStart(2, "0")}:${rem}`;
}

function parseKarTime(str) {
  const clean = String(str || "").trim().replace(",", ".");
  if (clean.includes(":")) {
    const parts = clean.split(":").map(Number);
    if (parts.length === 2 && !parts.some(Number.isNaN)) {
      return Math.max(0, parts[0] * 60 + parts[1]);
    }
  }
  const n = Number(clean);
  return Number.isNaN(n) ? 0 : Math.max(0, n);
}

function updateKarPreviewStyles() {
  const opacity = Number(document.getElementById("karOverlay").value) / 100;
  const fontSize = Number(document.getElementById("karFontSize").value);
  const color = document.getElementById("karTextColor").value;
  const posY = Number(document.getElementById("karPosY").value);

  document.getElementById("karOverlayVal").textContent = `${Math.round(opacity * 100)}%`;
  document.getElementById("karFontSizeVal").textContent = `${fontSize}px`;
  document.getElementById("karPosYVal").textContent = `${posY}%`;

  const stage = document.getElementById("karPreviewStage");
  const overlayEl = document.getElementById("karStageOverlay");
  const lyricsBox = document.querySelector(".kar-stage-lyrics");
  const mainEl = document.getElementById("karStageMain");
  const nextEl = document.getElementById("karStageNext");

  overlayEl.style.background = `rgba(0, 0, 0, ${opacity})`;
  if (lyricsBox) lyricsBox.style.top = `${posY}%`;
  const scale = stage.clientHeight ? stage.clientHeight / 720 : 0.45;
  mainEl.style.fontSize = `${Math.max(14, Math.round(fontSize * scale))}px`;
  mainEl.style.color = color;
  nextEl.style.fontSize = `${Math.max(11, Math.round(fontSize * 0.68 * scale))}px`;
}

function updateKarSubtitleAtTime(now) {
  const mainEl = document.getElementById("karStageMain");
  const nextEl = document.getElementById("karStageNext");
  const timeEl = document.getElementById("karCurrentTime");
  timeEl.textContent = formatKarTime(now);

  if (!karLines.length) {
    mainEl.textContent = "A letra sincronizada aparecerá aqui";
    nextEl.textContent = "Próxima frase...";
    return;
  }

  let activeIdx = -1;
  for (let i = 0; i < karLines.length; i++) {
    if (now >= karLines[i].start && now <= karLines[i].end) {
      activeIdx = i;
      break;
    }
  }

  if (activeIdx !== -1) {
    const activeLine = karLines[activeIdx];
    const useEffect = document.getElementById("karWordEffect")?.checked ?? true;
    const baseColor = document.getElementById("karTextColor").value;
    const hlColor = document.getElementById("karHighlightColor")?.value || "#ffd54f";

    if (useEffect) {
      if (Array.isArray(activeLine.words) && activeLine.words.length) {
        mainEl.innerHTML = activeLine.words
          .map((w) => {
            const sung = now >= w.start;
            return `<span style="color:${sung ? hlColor : baseColor}">${escapeHtml(w.word)}</span>`;
          })
          .join(" ");
      } else {
        const tokens = activeLine.text.split(/\s+/).filter(Boolean);
        const dur = Math.max(0.1, activeLine.end - activeLine.start);
        const pct = Math.max(0, Math.min(1, (now - activeLine.start) / dur));
        const litCount = Math.ceil(pct * tokens.length);
        mainEl.innerHTML = tokens
          .map((tok, idx) => `<span style="color:${idx < litCount ? hlColor : baseColor}">${escapeHtml(tok)}</span>`)
          .join(" ");
      }
    } else {
      mainEl.textContent = activeLine.text;
    }

    nextEl.textContent = karLines[activeIdx + 1] ? karLines[activeIdx + 1].text : "";
  } else if (karLines[0].start > 0 && now >= Math.max(0, karLines[0].start - 2) && now < karLines[0].start) {
    mainEl.textContent = "";
    nextEl.textContent = karLines[0].text;
  } else {
    mainEl.textContent = "";
    nextEl.textContent = "";
  }

  document.querySelectorAll("#karLinesBody tr").forEach((tr, i) => {
    tr.classList.toggle("kar-row-active", i === activeIdx);
  });
}

function karPreviewLoop() {
  const audio = document.getElementById("karAudioPlayer");
  updateKarSubtitleAtTime(audio.currentTime || 0);
  if (!audio.paused) {
    karRafId = requestAnimationFrame(karPreviewLoop);
  }
}

function shiftKarLine(line, delta) {
  const newStart = Math.max(0, +(line.start + delta).toFixed(2));
  const actualDelta = +(newStart - line.start).toFixed(2);
  line.start = newStart;
  line.end = Math.max(line.start + 0.4, +(line.end + actualDelta).toFixed(2));
  if (Array.isArray(line.words)) {
    line.words.forEach((w) => {
      w.start = Math.max(line.start, +(w.start + actualDelta).toFixed(2));
      w.end = Math.max(w.start + 0.05, +(w.end + actualDelta).toFixed(2));
    });
  }
}

function parseLrcContent(content) {
  const parsed = [];
  const lineRegex = /\[(\d{1,2}):(\d{2}(?:\.\d{1,3})?)\]/g;
  const wordRegex = /<(\d{1,2}):(\d{2}(?:\.\d{1,3})?)>([^<]*)/g;

  for (const raw of content.split(/\r?\n/)) {
    const matches = [...raw.matchAll(lineRegex)];
    if (!matches.length) continue;
    const body = raw.replace(lineRegex, "").trim();
    if (!body) continue;

    for (const m of matches) {
      const start = +(parseInt(m[1], 10) * 60 + parseFloat(m[2])).toFixed(2);
      const wordMatches = [...body.matchAll(wordRegex)];
      let words = [];
      let cleanText = body;

      if (wordMatches.length) {
        words = wordMatches
          .map((wm) => ({
            start: +(parseInt(wm[1], 10) * 60 + parseFloat(wm[2])).toFixed(2),
            end: 0,
            word: wm[3].trim(),
          }))
          .filter((w) => w.word);
        words.forEach((w, i) => {
          w.end = words[i + 1] ? Math.max(w.start + 0.08, words[i + 1].start) : +(w.start + 0.45).toFixed(2);
        });
        cleanText = words.map((w) => w.word).join(" ");
      }
      parsed.push({ text: cleanText, start, end: +(start + 4.0).toFixed(2), words });
    }
  }

  parsed.sort((a, b) => a.start - b.start);
  for (let i = 0; i < parsed.length; i++) {
    if (i + 1 < parsed.length) {
      parsed[i].end = Math.max(parsed[i].start + 0.4, parsed[i + 1].start);
    } else if (parsed[i].words.length) {
      parsed[i].end = Math.max(parsed[i].start + 0.8, parsed[i].words[parsed[i].words.length - 1].end + 0.3);
    }
  }
  return parsed;
}

function renderKarLinesTable() {
  const tbody = document.getElementById("karLinesBody");
  if (!karLines.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="muted">Cole a letra acima e clique em "Carregar Letra na Lista".</td></tr>`;
    return;
  }

  tbody.innerHTML = "";
  karLines.forEach((line, idx) => {
    const tr = document.createElement("tr");
    if (karIsTapping && idx === karTapIndex) tr.classList.add("kar-row-tapping");

    tr.innerHTML = `
      <td>${idx + 1}</td>
      <td><input type="text" class="kar-text-input" value="${escapeHtml(line.text)}" /></td>
      <td><input type="text" class="kar-time-input kar-start-input" value="${formatKarTime(line.start)}" /></td>
      <td><input type="text" class="kar-time-input kar-end-input" value="${formatKarTime(line.end)}" /></td>
      <td>
        <div class="table-actions">
          <button class="btn-secondary btn-sm kar-play-btn" type="button" title="Ouvir a partir desta linha">▶</button>
          <button class="btn-secondary btn-sm kar-set-start-btn" type="button" title="Cravar Início com o tempo atual do player">Início</button>
          <button class="btn-secondary btn-sm kar-set-end-btn" type="button" title="Cravar Fim com o tempo atual do player">Fim</button>
          <button class="btn-secondary btn-sm kar-tap-from-btn" type="button" title="Iniciar marcação no ritmo (Espaço) a partir desta frase">Daqui</button>
          <button class="btn-secondary btn-sm kar-minus-btn" type="button" title="Adiantar 0.2s">-0.2s</button>
          <button class="btn-secondary btn-sm kar-plus-btn" type="button" title="Atrasar 0.2s">+0.2s</button>
        </div>
      </td>
    `;

    tr.querySelector(".kar-text-input").addEventListener("input", (e) => {
      karLines[idx].text = e.target.value;
      karLines[idx].words = [];
    });

    tr.querySelector(".kar-start-input").addEventListener("change", (e) => {
      karLines[idx].start = parseKarTime(e.target.value);
      e.target.value = formatKarTime(karLines[idx].start);
    });

    tr.querySelector(".kar-end-input").addEventListener("change", (e) => {
      karLines[idx].end = parseKarTime(e.target.value);
      e.target.value = formatKarTime(karLines[idx].end);
    });

    tr.querySelector(".kar-play-btn").onclick = () => {
      const audio = document.getElementById("karAudioPlayer");
      audio.currentTime = Math.max(0, karLines[idx].start - 0.3);
      audio.play().catch(() => {});
    };

    tr.querySelector(".kar-set-start-btn").onclick = () => {
      const audio = document.getElementById("karAudioPlayer");
      const now = +(audio.currentTime || 0).toFixed(2);
      karLines[idx].start = now;
      if (karLines[idx].end <= now) {
        karLines[idx].end = +(now + 2.5).toFixed(2);
      }
      karLines[idx].words = [];
      renderKarLinesTable();
      updateKarSubtitleAtTime(now);
      setKarStatus(`Linha ${idx + 1}: início cravado em ${formatKarTime(now)}.`);
    };

    tr.querySelector(".kar-set-end-btn").onclick = () => {
      const audio = document.getElementById("karAudioPlayer");
      const now = +(audio.currentTime || 0).toFixed(2);
      karLines[idx].end = Math.max(+(karLines[idx].start + 0.2).toFixed(2), now);
      karLines[idx].words = [];
      renderKarLinesTable();
      updateKarSubtitleAtTime(now);
      setKarStatus(`Linha ${idx + 1}: fim cravado em ${formatKarTime(karLines[idx].end)}.`);
    };

    tr.querySelector(".kar-tap-from-btn").onclick = () => {
      startKarTappingFrom(idx);
    };

    tr.querySelector(".kar-minus-btn").onclick = () => {
      shiftKarLine(karLines[idx], -0.2);
      renderKarLinesTable();
    };

    tr.querySelector(".kar-plus-btn").onclick = () => {
      shiftKarLine(karLines[idx], 0.2);
      renderKarLinesTable();
    };

    tbody.appendChild(tr);
  });
}

function startKarTappingFrom(startIdx = 0) {
  if (!karPlaybackUrl && !karVocalUrl) {
    return setKarStatus("Carregue o áudio de playback primeiro.", true);
  }
  if (!karLines.length) {
    return setKarStatus("Carregue a letra na lista primeiro.", true);
  }

  const audio = document.getElementById("karAudioPlayer");
  const safeIdx = Math.max(0, Math.min(startIdx, karLines.length - 1));

  karIsTapping = true;
  karIsTapPaused = false;
  karTapIndex = safeIdx;
  karTapStartIdx = safeIdx;

  document.getElementById("karTapStartBtn").textContent = "Parar Marcação";
  const pauseBtn = document.getElementById("karTapPauseBtn");
  if (pauseBtn) {
    pauseBtn.textContent = "Pausar (P)";
    pauseBtn.classList.remove("hidden");
  }
  document.getElementById("karTapNowBtn").classList.remove("hidden");
  document.getElementById("karTapHint").textContent =
    `Aperte ESPAÇO quando começar (linha ${safeIdx + 1}/${karLines.length}): "${karLines[safeIdx].text}" — P para pausar`;

  renderKarLinesTable();
  const activeRow = document.querySelector("#karLinesBody tr.kar-row-tapping");
  if (activeRow) activeRow.scrollIntoView({ behavior: "smooth", block: "nearest" });

  let seekTo = 0;
  if (safeIdx > 0) {
    const refTime = karLines[safeIdx].start > 0
      ? karLines[safeIdx].start
      : (karLines[safeIdx - 1]?.end || 0);
    seekTo = Math.max(0, +(refTime - 2.0).toFixed(2));
  }
  audio.currentTime = seekTo;
  audio.play().catch(() => {});
}

function toggleKarTapPause() {
  if (!karIsTapping) return;
  const audio = document.getElementById("karAudioPlayer");
  const pauseBtn = document.getElementById("karTapPauseBtn");

  if (!karIsTapPaused) {
    karIsTapPaused = true;
    audio.pause();
    if (pauseBtn) pauseBtn.textContent = "Retomar (P)";
    const targetNum = Math.min(karTapIndex + 1, karLines.length);
    document.getElementById("karTapHint").textContent =
      `Marcação pausada na linha ${targetNum}/${karLines.length}. Aperte P ou clique em "Retomar (P)" para voltar 1.5s e continuar.`;
  } else {
    karIsTapPaused = false;
    if (pauseBtn) pauseBtn.textContent = "Pausar (P)";
    const nextText = karLines[karTapIndex]
      ? karLines[karTapIndex].text
      : "Última linha! Aperte Espaço ao terminar.";
    document.getElementById("karTapHint").textContent =
      `Retomado (${karTapIndex}/${karLines.length}) — Próxima: "${nextText}" (P para pausar)`;
    audio.currentTime = Math.max(0, +((audio.currentTime || 0) - 1.5).toFixed(2));
    audio.play().catch(() => {});
  }
}

function stopKarTapping() {
  karIsTapping = false;
  karIsTapPaused = false;
  document.getElementById("karTapStartBtn").textContent = "Iniciar Marcação no Ritmo (Espaço)";
  const pauseBtn = document.getElementById("karTapPauseBtn");
  if (pauseBtn) {
    pauseBtn.textContent = "Pausar (P)";
    pauseBtn.classList.add("hidden");
  }
  document.getElementById("karTapNowBtn").classList.add("hidden");
  document.getElementById("karTapHint").textContent = "";
  renderKarLinesTable();
}

function markNextKarLine() {
  if (!karIsTapping || karIsTapPaused || !karLines.length) return;
  const audio = document.getElementById("karAudioPlayer");
  const now = +(audio.currentTime || 0).toFixed(2);

  if (karTapIndex > karTapStartIdx && karTapIndex <= karLines.length) {
    karLines[karTapIndex - 1].end = Math.max(karLines[karTapIndex - 1].start + 0.4, now);
  }

  if (karTapIndex < karLines.length) {
    karLines[karTapIndex].start = now;
    karLines[karTapIndex].end = +(now + 4.0).toFixed(2);
    karLines[karTapIndex].words = [];
    karTapIndex++;

    const nextText = karLines[karTapIndex]
      ? karLines[karTapIndex].text
      : "Última linha! Aperte Espaço ao terminar.";
    document.getElementById("karTapHint").textContent =
      `Marcadas: ${karTapIndex}/${karLines.length} — Próxima: "${nextText}" (P para pausar)`;
    renderKarLinesTable();

    const activeRow = document.querySelector("#karLinesBody tr.kar-row-tapping");
    if (activeRow) activeRow.scrollIntoView({ behavior: "smooth", block: "nearest" });
  } else {
    stopKarTapping();
    audio.pause();
    setKarStatus("Todas as linhas foram marcadas! Dê play na prévia para conferir ou ajuste na tabela.");
  }
}

function switchKarAudioSource(source) {
  const audio = document.getElementById("karAudioPlayer");
  const targetUrl = source === "vocal" && karVocalUrl ? karVocalUrl : karPlaybackUrl;
  if (!targetUrl) return;

  const wasPlaying = !audio.paused;
  const savedTime = audio.currentTime || 0;
  karActiveAudio = source === "vocal" && karVocalUrl ? "vocal" : "playback";

  audio.src = targetUrl;
  audio.addEventListener(
    "loadedmetadata",
    () => {
      audio.currentTime = Math.min(savedTime, audio.duration || savedTime);
      if (wasPlaying) audio.play().catch(() => {});
    },
    { once: true }
  );

  document.getElementById("karUsePlaybackBtn").classList.toggle("active", karActiveAudio === "playback");
  document.getElementById("karUseVocalBtn").classList.toggle("active", karActiveAudio === "vocal");
}

async function uploadKarFile(file, kind) {
  if (!file) return;
  setKarStatus(`Carregando "${file.name}"...`, false, true);

  const formData = new FormData();
  formData.append("file", file);
  formData.append("kind", kind);
  if (karJobId) formData.append("job_id", karJobId);

  try {
    const res = await fetch("/api/karaoke/upload", { method: "POST", body: formData });
    const data = await res.json();
    if (!res.ok) return setKarStatus(data.error || "Erro ao carregar arquivo.", true);

    karJobId = data.job_id;

    if (kind === "playback") {
      karPlaybackName = data.original_name;
      karPlaybackUrl = data.media_url;
      document.getElementById("karPlaybackInfo").textContent = data.original_name;
      document.getElementById("karOutputName").value = `${data.suggested_name}_Karaoke`;
      switchKarAudioSource("playback");
      setKarStatus("Playback carregado! Agora cole a letra ou envie o vocal guia / imagem de fundo.");
    } else if (kind === "vocal") {
      karVocalUrl = data.media_url;
      document.getElementById("karVocalInfo").textContent = data.original_name;
      document.getElementById("karUseVocalBtn").disabled = false;
      setKarStatus("Vocal guia carregado! Você pode alternar entre Playback e Vocal na prévia.");
    } else if (kind === "bg") {
      document.getElementById("karBgInfo").textContent = data.original_name;
      const bgImg = document.getElementById("karStageImg");
      const bgVid = document.getElementById("karStageVid");
      if (data.is_video) {
        bgImg.classList.add("hidden");
        bgVid.src = data.media_url;
        bgVid.classList.remove("hidden");
        bgVid.play().catch(() => {});
      } else {
        bgVid.pause();
        bgVid.classList.add("hidden");
        bgImg.src = data.media_url;
        bgImg.classList.remove("hidden");
      }
      setKarStatus("Fundo carregado na prévia!");
    }
  } catch {
    setKarStatus("Erro de comunicação com o servidor local.", true);
  }
}

async function loadKarHistory() {
  const tbody = document.getElementById("karHistoryBody");
  const res = await fetch("/api/history?tool=karaoke");
  const items = await res.json();

  if (!items.length) {
    tbody.innerHTML = `<tr><td colspan="5" class="muted">Nenhum vídeo karaokê gerado ainda.</td></tr>`;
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
      if (!r.ok) setKarStatus("Arquivo não encontrado no disco.", true);
    };

    tr.querySelector(".del-hist-btn").onclick = async () => {
      const ok = await showConfirmModal(
        "Excluir do histórico",
        `Remover "${item.output_name}" do histórico? (O vídeo salvo no PC não será apagado.)`,
        "Excluir"
      );
      if (!ok) return;
      await fetch(`/api/history/${item.id}`, { method: "DELETE" });
      loadKarHistory();
    };

    tbody.appendChild(tr);
  });
}

function resetKaraoke() {
  clearInterval(karPollTimer);
  clearInterval(karAiAlignTimer);
  stopKarTapping();
  const audio = document.getElementById("karAudioPlayer");
  audio.pause();
  audio.removeAttribute("src");
  audio.load();

  karJobId = "";
  karPlaybackName = "";
  karPlaybackUrl = "";
  karVocalUrl = "";
  karLines = [];

  document.getElementById("karPlaybackInfo").textContent = "MP3, WAV, M4A... (obrigatório)";
  document.getElementById("karVocalInfo").textContent = "Opcional — ajuda a cravar o tempo";
  document.getElementById("karBgInfo").textContent = "Opcional — JPG, PNG ou MP4 em loop";
  document.getElementById("karUseVocalBtn").disabled = true;
  document.getElementById("karStageImg").classList.add("hidden");
  document.getElementById("karStageVid").classList.add("hidden");
  document.getElementById("karLyricsInput").value = "";
  document.getElementById("karOutputName").value = "";
  document.getElementById("karPosY").value = "50";
  const wordEffectEl = document.getElementById("karWordEffect");
  if (wordEffectEl) wordEffectEl.checked = true;
  const hlColorEl = document.getElementById("karHighlightColor");
  if (hlColorEl) hlColorEl.value = "#ffd54f";
  document.getElementById("karProgressWrap").classList.add("hidden");
  document.getElementById("karAbortBtn").classList.add("hidden");
  document.getElementById("karAiAlignAbortBtn").classList.add("hidden");
  document.getElementById("karAiAlignBtn").disabled = false;
  document.getElementById("karProgressFill").style.width = "0%";
  document.getElementById("karExportBtn").disabled = false;

  updateKarPreviewStyles();
  renderKarLinesTable();
  updateKarSubtitleAtTime(0);
  setKarStatus("");
  loadKarHistory();
}

function startKarPolling(jobId) {
  const exportBtn = document.getElementById("karExportBtn");
  const abortBtn = document.getElementById("karAbortBtn");
  const progressWrap = document.getElementById("karProgressWrap");
  const progressFill = document.getElementById("karProgressFill");

  progressWrap.classList.remove("hidden");
  abortBtn.classList.remove("hidden");
  progressFill.style.width = "3%";

  clearInterval(karPollTimer);
  karPollTimer = setInterval(async () => {
    const res = await fetch(`/api/karaoke/progress/${jobId}`);
    const data = await res.json();
    progressFill.style.width = `${data.percent || 0}%`;

    const finished =
      data.status === "done" || data.status === "error" || data.status === "cancelled";
    setKarStatus(
      data.message,
      data.status === "error" || data.status === "cancelled",
      !finished
    );

    if (finished) {
      clearInterval(karPollTimer);
      abortBtn.classList.add("hidden");
      exportBtn.disabled = false;
      if (data.status === "done") loadKarHistory();
    }
  }, 600);
}

window.loadKaraokeFromStems = async function (playbackPath) {
  if (!playbackPath) return false;

  try {
    const res = await fetch("/api/karaoke/import-local", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        playback_path: playbackPath,
        job_id: karJobId,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setKarStatus(data.error || "Não foi possível importar os arquivos da do Separador IA.", true);
      return false;
    }

    karJobId = data.job_id;
    karPlaybackName = data.playback.original_name;
    karPlaybackUrl = data.playback.media_url;

    document.getElementById("karPlaybackInfo").textContent = data.playback.original_name;
    document.getElementById("karOutputName").value = `${data.playback.suggested_name}_Karaoke`;

    if (data.vocal) {
      karVocalUrl = data.vocal.media_url;
      document.getElementById("karVocalInfo").textContent = data.vocal.original_name;
      document.getElementById("karUseVocalBtn").disabled = false;
    } else {
      karVocalUrl = "";
      document.getElementById("karVocalInfo").textContent = "Opcional — ajuda a cravar o tempo";
      document.getElementById("karUseVocalBtn").disabled = true;
    }

    switchKarAudioSource("playback");

    const karTabBtn = document.querySelector('.tab-btn[data-tab="karaoke"]');
    if (karTabBtn) karTabBtn.click();
    window.scrollTo({ top: 0, behavior: "smooth" });

    setKarStatus(
      data.vocal
        ? "Playback e Vocal Guia importados da do Separador IA! Agora cole a letra e escolha o fundo."
        : "Playback importado da do Separador IA! Agora cole a letra e escolha o fundo."
    );
    return true;
  } catch {
    setKarStatus("Erro de comunicação ao importar da do Separador IA.", true);
    return false;
  }
};

function initKaraoke() {
  loadKarHistory();
  loadKarAiStatus();
  updateKarPreviewStyles();

  const audio = document.getElementById("karAudioPlayer");
  audio.addEventListener("play", () => {
    cancelAnimationFrame(karRafId);
    karPreviewLoop();
  });
  audio.addEventListener("pause", () => cancelAnimationFrame(karRafId));
  audio.addEventListener("seeked", () => updateKarSubtitleAtTime(audio.currentTime || 0));

  const karAiInstallBtn = document.getElementById("karAiInstallBtn");
  if (karAiInstallBtn) {
    karAiInstallBtn.onclick = async () => {
      const needsTurboOnly = karAiInstalled && !karAiFasterInstalled;
      const modalTitle = needsTurboOnly
        ? "Ativar CPU Turbo (faster-whisper)"
        : karAiInstalled
        ? "Atualizar IA de Sincronização"
        : "Instalar IA de Sincronização (stable-ts + CPU Turbo)";
      const modalMsg = needsTurboOnly
        ? "Deseja instalar o faster-whisper agora? Ele acelera o alinhamento em 3x a 4x na CPU usando menos RAM."
        : `Deseja ${karAiInstalled ? "atualizar" : "instalar"} o stable-ts + faster-whisper agora? Na primeira execução ele também baixa o modelo Whisper (~145 MB no modo Base).`;
      const confirmLabel = needsTurboOnly
        ? "Ativar Turbo"
        : karAiInstalled
        ? "Atualizar"
        : "Instalar agora";

      const ok = await showConfirmModal(modalTitle, modalMsg, confirmLabel);
      if (!ok) return;

      karAiInstallBtn.disabled = true;
      setKarAiInstallStatus("Instalando stable-ts + faster-whisper (CPU Turbo)...", false, true);
      try {
        const res = await fetch("/api/karaoke/ai-install", { method: "POST" });
        const data = await res.json();
        setKarAiInstallStatus(data.message, false, true);
        pollKarAiInstall();
      } catch {
        karAiInstallBtn.disabled = false;
        setKarAiInstallStatus("Erro de comunicação ao iniciar instalação.", true);
      }
    };
  }

  const karAiAlignBtn = document.getElementById("karAiAlignBtn");
  if (karAiAlignBtn) {
    karAiAlignBtn.onclick = async () => {
      if (!karAiInstalled) {
        return setKarStatus("Instale a IA clicando em 'Instalar IA' no topo da do Estúdio Karaokê primeiro.", true);
      }
      if (!karJobId || (!karPlaybackUrl && !karVocalUrl)) {
        return setKarStatus("Carregue o áudio Playback (e de preferência o Vocal Guia) primeiro.", true);
      }
      if (!karLines.length) {
        const raw = document.getElementById("karLyricsInput").value;
        const rows = raw.split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
        if (!rows.length) {
          return setKarStatus("Cole a letra da música antes de sincronizar com IA.", true);
        }
        karLines = rows.map((text, i) => ({ text, start: i * 4, end: i * 4 + 3.8, words: [] }));
        renderKarLinesTable();
      }

      stopKarTapping();
      audio.pause();
      karAiAlignBtn.disabled = true;
      setKarStatus("Iniciando sincronização automática com IA...", false, true);

      try {
        const res = await fetch("/api/karaoke/ai-align", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            job_id: karJobId,
            lines: karLines.map((l) => l.text),
            language: document.getElementById("karAiLang").value,
            model_size: document.getElementById("karAiModel").value,
          }),
        });
        const data = await res.json();
        if (!res.ok) {
          karAiAlignBtn.disabled = false;
          return setKarStatus(data.error || "Erro ao iniciar sincronização com IA.", true);
        }
        startKarAiAlignPolling(data.job_id);
      } catch {
        karAiAlignBtn.disabled = false;
        setKarStatus("Erro de comunicação com o servidor local.", true);
      }
    };
  }

  const karAiAlignAbortBtn = document.getElementById("karAiAlignAbortBtn");
  if (karAiAlignAbortBtn) {
    karAiAlignAbortBtn.onclick = async () => {
      if (!karJobId) return;
      const ok = await showConfirmModal(
        "Cancelar sincronização",
        "Deseja interromper a sincronização automática com IA?",
        "Interromper"
      );
      if (!ok) return;
      await fetch(`/api/karaoke/ai-align-cancel/${karJobId}`, { method: "POST" });
      setKarStatus("Cancelando sincronização com IA...", true);
    };
  }

  document.getElementById("karPlaybackInput").addEventListener("change", (e) => {
    if (e.target.files[0]) uploadKarFile(e.target.files[0], "playback");
    e.target.value = "";
  });
  document.getElementById("karVocalInput").addEventListener("change", (e) => {
    if (e.target.files[0]) uploadKarFile(e.target.files[0], "vocal");
    e.target.value = "";
  });
  document.getElementById("karBgInput").addEventListener("change", (e) => {
    if (e.target.files[0]) uploadKarFile(e.target.files[0], "bg");
    e.target.value = "";
  });

  document.getElementById("karUsePlaybackBtn").onclick = () => switchKarAudioSource("playback");
  document.getElementById("karUseVocalBtn").onclick = () => switchKarAudioSource("vocal");

  ["karOverlay", "karFontSize", "karTextColor", "karPosY", "karHighlightColor", "karWordEffect"].forEach((id) => {
    const el = document.getElementById(id);
    if (el) {
      el.addEventListener("input", () => {
        updateKarPreviewStyles();
        updateKarSubtitleAtTime(audio.currentTime || 0);
      });
    }
  });
  window.addEventListener("resize", updateKarPreviewStyles);

  document.getElementById("karLoadLyricsBtn").onclick = () => {
    const raw = document.getElementById("karLyricsInput").value;
    const rows = raw
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter(Boolean);
    if (!rows.length) return setKarStatus("Cole pelo menos uma linha da letra.", true);

    karLines = rows.map((text, i) => ({
      text,
      start: i * 4,
      end: i * 4 + 3.8,
      words: [],
    }));
    stopKarTapping();
    renderKarLinesTable();
    setKarStatus(`${karLines.length} linhas carregadas! Sincronize com IA ou clique em "Iniciar Marcação no Ritmo".`);
  };

  document.getElementById("karTapStartBtn").onclick = () => {
    if (karIsTapping) {
      stopKarTapping();
      audio.pause();
      return;
    }
    startKarTappingFrom(0);
  };

  const pauseBtn = document.getElementById("karTapPauseBtn");
  if (pauseBtn) {
    pauseBtn.onclick = toggleKarTapPause;
  }

  document.getElementById("karTapNowBtn").onclick = markNextKarLine;

  document.addEventListener("keydown", (e) => {
    if (!karIsTapping) return;
    const tag = (document.activeElement?.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select") return;

    if (e.code === "KeyP") {
      e.preventDefault();
      toggleKarTapPause();
      return;
    }
    if (e.code === "Space" && !karIsTapPaused) {
      e.preventDefault();
      markNextKarLine();
    }
  });

  document.getElementById("karShiftMinusBtn").onclick = () => {
    karLines.forEach((l) => shiftKarLine(l, -0.2));
    renderKarLinesTable();
  };
  document.getElementById("karShiftPlusBtn").onclick = () => {
    karLines.forEach((l) => shiftKarLine(l, 0.2));
    renderKarLinesTable();
  };

  const importLrcInput = document.getElementById("karImportLrcInput");
  if (importLrcInput) {
    importLrcInput.addEventListener("change", (e) => {
      const file = e.target.files[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        const imported = parseLrcContent(String(reader.result || ""));
        if (!imported.length) {
          return setKarStatus("Nenhuma linha com tempo [mm:ss.xx] encontrada neste arquivo .LRC.", true);
        }
        karLines = imported;
        document.getElementById("karLyricsInput").value = imported.map((l) => l.text).join("\n");
        stopKarTapping();
        renderKarLinesTable();
        updateKarSubtitleAtTime(audio.currentTime || 0);
        setKarStatus(`${imported.length} linhas importadas de "${file.name}"!`);
      };
      reader.readAsText(file, "utf-8");
      e.target.value = "";
    });
  }

  const exportLrcBtn = document.getElementById("karExportLrcBtn");
  if (exportLrcBtn) {
    exportLrcBtn.onclick = async () => {
      if (!karLines.length) return setKarStatus("Carregue e sincronize a letra antes de salvar o .LRC.", true);
      const output_folder = document.getElementById("karFolderPath").value.trim();
      if (!output_folder) return setKarStatus("Selecione a pasta de destino para salvar o .LRC.", true);

      try {
        const res = await fetch("/api/karaoke/export-lrc", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            output_folder,
            output_name: document.getElementById("karOutputName").value.trim() || "Letra_Karaoke",
            lines: karLines,
          }),
        });
        const data = await res.json();
        if (!res.ok) return setKarStatus(data.error || "Erro ao salvar .LRC.", true);
        setKarStatus(`Letra sincronizada salva em: ${data.output_path}`);
      } catch {
        setKarStatus("Erro de comunicação ao salvar .LRC.", true);
      }
    };
  }

  document.getElementById("karSelectFolderBtn").onclick = () => {
    pickAndSaveFolder((err) => setKarStatus(err, true));
  };

  document.getElementById("karAbortBtn").onclick = async () => {
    if (!karJobId) return;
    const ok = await showConfirmModal(
      "Cancelar renderização",
      "Deseja interromper a geração do vídeo karaokê?",
      "Interromper"
    );
    if (!ok) return;
    await fetch(`/api/karaoke/cancel/${karJobId}`, { method: "POST" });
    setKarStatus("Cancelando renderização...", true);
  };

  const exportBtn = document.getElementById("karExportBtn");
  exportBtn.onclick = async () => {
    if (!karJobId || !karPlaybackUrl) {
      return setKarStatus("Carregue o áudio de playback primeiro.", true);
    }
    if (!karLines.length) {
      return setKarStatus("Carregue e sincronize a letra antes de exportar.", true);
    }
    const output_folder = document.getElementById("karFolderPath").value.trim();
    if (!output_folder) {
      return setKarStatus("Selecione a pasta de destino.", true);
    }

    stopKarTapping();
    audio.pause();
    exportBtn.disabled = true;
    setKarStatus("Enviando projeto para renderização...", false, true);

    const res = await fetch("/api/karaoke/export", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        job_id: karJobId,
        output_folder,
        output_name: document.getElementById("karOutputName").value.trim() || "Video_Karaoke",
        source_name: karPlaybackName || "Karaokê",
        resolution: document.getElementById("karResolution").value,
        overlay_opacity: Number(document.getElementById("karOverlay").value) / 100,
        font_size: Number(document.getElementById("karFontSize").value),
        text_color: document.getElementById("karTextColor").value,
        pos_y: Number(document.getElementById("karPosY").value),
        karaoke_effect: document.getElementById("karWordEffect")?.checked ?? true,
        highlight_color: document.getElementById("karHighlightColor")?.value || "#ffd54f",
        lines: karLines,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      exportBtn.disabled = false;
      return setKarStatus(data.error || "Erro ao iniciar renderização.", true);
    }
    startKarPolling(data.job_id);
  };
}