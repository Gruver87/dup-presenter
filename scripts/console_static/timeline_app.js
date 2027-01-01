/* 07 · Монтажная студия — media bin, live preview, multitrack timeline, inspector, export.
 * Backend: scripts/timeline_studio.py via /api/tl/*. The preview composites clips with DOM/CSS
 * using the same parameters the ffmpeg export uses, so what you see is what gets rendered. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  if (!$("tlApp")) return;

  const RES = {
    "16:9": { 720: [1280, 720], 1080: [1920, 1080] },
    "9:16": { 720: [720, 1280], 1080: [1080, 1920] },
    "1:1": { 720: [720, 720], 1080: [1080, 1080] },
    "4:5": { 720: [720, 900], 1080: [1080, 1350] },
  };
  const CLIP_DEF = {
    in: 0, speed: 1, reverse: false, volume: 1, fade_in: 0, fade_out: 0, opacity: 1, scale: 1, x: 0, y: 0,
    rotation: 0, flip_h: false, flip_v: false, crop_l: 0, crop_r: 0, crop_t: 0, crop_b: 0, kb_from: 1, kb_to: 1,
    brightness: 0, contrast: 1, saturation: 1, trans: "none", trans_dur: 0.5, fit: "contain", text: "",
    font_size: 64, color: "#ffffff", box: false, box_color: "#000000", text_x: 0.5, text_y: 0.85, bold: false,
    disabled: false, label: "", lut: "", lut_mix: 1,
  };
  const TRANS = [
    { id: "none", name: "Без перехода", d: "Резкая склейка" },
    { id: "dissolve", name: "Наплыв", d: "Плавное растворение" },
    { id: "fadeblack", name: "Через чёрное", d: "Затемнение и появление" },
    { id: "slide_left", name: "Сдвиг влево", d: "Новый кадр въезжает справа" },
    { id: "slide_right", name: "Сдвиг вправо", d: "Въезжает слева" },
    { id: "slide_up", name: "Сдвиг вверх", d: "Въезжает снизу" },
    { id: "slide_down", name: "Сдвиг вниз", d: "Въезжает сверху" },
  ];
  const TEXT_PRESETS = [
    { name: "Заголовок", d: "крупно, по центру", p: { text: "Заголовок", font_size: 96, bold: true, text_y: 0.45 } },
    { name: "Подзаголовок", d: "под заголовком", p: { text: "Подзаголовок", font_size: 54, text_y: 0.6 } },
    { name: "Субтитр", d: "внизу на плашке", p: { text: "Текст субтитра", font_size: 42, box: true, text_y: 0.88 } },
    { name: "Титр в углу", d: "сверху справа", p: { text: "DUP Labs", font_size: 34, box: true, text_x: 0.84, text_y: 0.1 } },
    { name: "Большой центр", d: "одно слово", p: { text: "ВАУ", font_size: 150, bold: true, text_y: 0.5 } },
    { name: "Нижняя плашка", d: "имя / подпись", p: { text: "Имя Фамилия", font_size: 40, box: true, box_color: "#0b3b5c", text_x: 0.3, text_y: 0.82 } },
  ];
  const COLOR_PRESETS = [
    { name: "Обычный", p: { brightness: 0, contrast: 1, saturation: 1 } },
    { name: "Ч/Б", p: { brightness: 0, contrast: 1.05, saturation: 0 } },
    { name: "Ярче", p: { brightness: 0.08, contrast: 1, saturation: 1.15 } },
    { name: "Кино", p: { brightness: -0.03, contrast: 1.18, saturation: 0.85 } },
    { name: "Выцветший", p: { brightness: 0.05, contrast: 0.85, saturation: 0.7 } },
    { name: "Сочный", p: { brightness: 0, contrast: 1.1, saturation: 1.5 } },
    { name: "Темнее", p: { brightness: -0.15, contrast: 1, saturation: 1 } },
    { name: "Контраст", p: { brightness: 0, contrast: 1.35, saturation: 1.05 } },
  ];
  const MOTION_PRESETS = [
    { name: "Наезд", d: "камера приближается", p: { kb_from: 1, kb_to: 1.2 } },
    { name: "Отъезд", d: "камера отдаляется", p: { kb_from: 1.2, kb_to: 1 } },
    { name: "Без движения", d: "убрать наезд", p: { kb_from: 1, kb_to: 1 } },
    { name: "Появление", d: "из прозрачного", p: { fade_in: 0.5 } },
    { name: "Исчезновение", d: "в прозрачное", p: { fade_out: 0.5 } },
    { name: "Картинка в картинке", d: "маленькое окно", p: { scale: 0.35, x: 0.3, y: -0.28 } },
    { name: "На весь кадр", d: "без чёрных полос", p: { fit: "cover" } },
    { name: "Сбросить положение", d: "как было", p: { fit: "contain", scale: 1, x: 0, y: 0, rotation: 0, flip_h: false, flip_v: false, crop_l: 0, crop_r: 0, crop_t: 0, crop_b: 0 } },
  ];
  const KEYS = [
    ["Пробел", "Пуск / пауза"], ["J / K / L", "Назад / стоп / вперёд (L ещё раз — быстрее)"],
    ["← / →", "Кадр назад / вперёд"], ["Shift + ← / →", "5 кадров"], ["↑ / ↓", "Предыдущий / следующий стык клипов"],
    ["Home / End", "В начало / в конец"], ["I / O", "Начало / конец отрезка (для повтора и экспорта)"],
    ["Ctrl+Shift+X", "Сбросить отрезок I–O"], ["M", "Маркер на курсоре"], ["V", "Инструмент «Выбор»"],
    ["B", "Инструмент «Лезвие»"], ["Ctrl+K / Ctrl+B", "Разрезать по курсору"], ["Ctrl+Shift+K", "Разрезать все дорожки"],
    ["Delete", "Удалить (оставить пустое место)"], ["Shift+Delete", "Удалить и сдвинуть остальное"],
    ["Q / W", "Обрезать начало / конец клипа до курсора со сдвигом"], ["Ctrl+C / Ctrl+V", "Копировать / вставить на курсор"],
    ["Ctrl+D", "Дублировать"], ["Alt + ← / →", "Сдвинуть клип на кадр"], ["Shift+E", "Выключить / включить клип"],
    ["Ctrl+A", "Выделить все клипы"], ["Esc", "Снять выделение"], ["S", "Привязка вкл/выкл"],
    ["+ / −", "Масштаб таймлайна"], ["Shift+Z", "Весь ролик в экран"], ["Ctrl+Z / Ctrl+Shift+Z", "Отменить / повторить"],
    ["Ctrl+I", "Импорт файлов"], ["Ctrl+M", "Экспорт MP4"], ["Ctrl+S", "Сохранить сейчас"], ["?", "Эта подсказка"],
  ];

  const S = {
    slug: "", proj: null, sel: new Set(), mediaSel: new Set(), t: 0, playing: false, rate: 1,
    playFrom: 0, playT0: 0, zoom: 80, snap: true, tool: "select", inP: null, outP: null,
    undo: [], redo: [], clipboard: null, filter: "all", saveTimer: null, saving: false, pendingSave: false,
    burstKey: "", burstAt: 0, els: new Map(), models: [], voices: [], dragMedia: null, dragTrans: null, tag: "",
  };
  const CMP = { open: false, clip: null, b: "", pos: 0.5, static: "" };

  // ---------------------------------------------------------------- utils
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const uid = () => "c_" + Math.random().toString(36).slice(2, 10);
  const fps = () => (S.proj ? S.proj.fps : 30);
  const frame = () => 1 / fps();
  const snapFrame = (t) => Math.round(t * fps()) / fps();
  const dims = () => {
    const r = RES[S.proj.aspect][S.proj.resolution];
    return { W: r[0], H: r[1] };
  };
  function fmtTime(t) {
    t = Math.max(0, t);
    const f = Math.floor((t - Math.floor(t)) * fps() + 1e-6);
    const s = Math.floor(t) % 60;
    const m = Math.floor(t / 60) % 60;
    const h = Math.floor(t / 3600);
    const p = (n) => String(n).padStart(2, "0");
    return `${h ? p(h) + ":" : ""}${p(m)}:${p(s)}:${p(f)}`;
  }
  const fmtDur = (t) => (t >= 60 ? `${Math.floor(t / 60)}:${String(Math.round(t % 60)).padStart(2, "0")}` : `${(+t).toFixed(1)} с`);
  const media = (id) => (S.proj.media || []).find((m) => m.id === id);
  const track = (id) => S.proj.tracks.find((t) => t.id === id);
  const clipById = (id) => S.proj.clips.find((c) => c.id === id);
  const clipEnd = (c) => c.start + c.dur;
  const mediaUrl = (m, key = "file") => `/work/timeline/${S.slug}/${m[key]}`;
  const projDur = () => S.proj.clips.reduce((a, c) => (c.disabled ? a : Math.max(a, clipEnd(c))), 0);
  const srcDur = (c) => {
    const m = c.media ? media(c.media) : null;
    return m && (m.kind === "video" || m.kind === "audio") ? m.duration : 0;
  };

  async function api(path, body) {
    const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
    let j;
    try {
      const r = await fetch(path, opt);
      j = await r.json().catch(() => ({ ok: false, error: `HTTP ${r.status}` }));
      if (!r.ok && j.ok !== false) j = { ok: false, error: j.error || `HTTP ${r.status}` };
    } catch (err) {
      j = { ok: false, error: `Нет связи с сервером консоли: ${err}` };
    }
    return j;
  }

  const CACHED_PATHS = new Set(["/api/tl/fx", "/api/tl/tts", "/api/tl/model-clip", "/api/tl/gpu", "/api/tl/gen2d"]);
  async function runJob(path, body, onProgress) {
    if (CACHED_PATHS.has(path) && $("tlCacheFresh") && $("tlCacheFresh").checked) body = Object.assign({}, body, { fresh: true });
    const j = await api(path, body);
    if (!j.ok) throw new Error(j.error || "ошибка запуска");
    pollQueueSoon();
    for (;;) {
      await sleep(700);
      const s = await api(`/api/tl/job?id=${encodeURIComponent(j.job)}`);
      if (!s.ok) throw new Error(s.error);
      if (onProgress) onProgress(s.job);
      if (s.job.status === "done") return s.job.result;
      if (s.job.status === "error") throw new Error(s.job.error || "ошибка");
      if (s.job.status === "cancelled") throw new Error("отменено в очереди задач");
    }
  }

  // ---------------------------------------------------------------- task queue panel
  const Q = { open: false, timer: 0, busy: 0 };
  const STATUS_RU = { queued: "в очереди", running: "идёт", paused: "пауза", done: "готово", error: "ошибка", cancelled: "отменено" };
  function pollQueueSoon() {
    clearTimeout(Q.timer);
    Q.timer = setTimeout(pollQueue, 150);
  }
  async function pollQueue() {
    clearTimeout(Q.timer);
    const r = await api("/api/tl/jobs");
    if (r.ok) {
      renderQueue(r.jobs, r.system);
      if (r.cache && $("tlCacheInfo")) $("tlCacheInfo").textContent = `Кэш: ${r.cache.entries} готовых результатов · ${(r.cache.bytes / 1048576).toFixed(1)} МБ`;
    }
    const visible = !$("tab-sequence") || !$("tab-sequence").classList.contains("hidden");
    const wait = Q.open ? 1200 : (Q.busy && visible ? 2500 : 0);
    if (wait) Q.timer = setTimeout(pollQueue, wait);
  }
  function renderQueue(jobs, sys) {
    const active = jobs.filter((j) => ["queued", "running", "paused"].includes(j.status));
    Q.busy = active.length;
    const cnt = $("tlQueueCount");
    if (cnt) { cnt.textContent = String(active.length); cnt.hidden = !active.length; }
    if (!Q.open) return;
    const sysEl = $("tlQueueSys");
    sysEl.textContent = sys && sys.available
      ? `Компьютер: CPU ${Math.round(sys.cpu_percent)}% (${sys.cpu_count} потоков) · память ${sys.ram_used_gb} из ${sys.ram_total_gb} ГБ (${Math.round(sys.ram_percent)}%)`
      : `Нагрузку не показать: ${(sys && sys.error) || "нет данных"}`;
    const list = $("tlQueueList");
    if (!jobs.length) { list.innerHTML = `<div class="tl-q-empty">Задач пока нет. Экспорт, 3D-клипы и озвучка появятся здесь.</div>`; return; }
    list.innerHTML = jobs.map((j) => {
      const live = ["queued", "running", "paused"].includes(j.status);
      const pct = Math.round((j.progress || 0) * 100);
      const load = j.status === "running" || j.status === "paused"
        ? `<span class="tl-q-load">CPU ${j.cpu_percent}% · ${j.rss_mb} МБ</span>` : "";
      const btns = live ? [
        j.status === "running" ? `<button class="tl-btn" data-q="pause" data-id="${esc(j.id)}" type="button" title="Заморозить процесс ffmpeg/Blender">⏸ Пауза</button>` : "",
        j.status === "paused" ? `<button class="tl-btn" data-q="resume" data-id="${esc(j.id)}" type="button">▶ Дальше</button>` : "",
        `<button class="tl-btn tl-q-cancel" data-q="cancel" data-id="${esc(j.id)}" type="button">✕ Отмена</button>`,
      ].join("") : "";
      return `<div class="tl-q-row st-${esc(j.status)}">
        <div class="tl-q-head"><b>${esc(j.label)}</b><span class="tl-q-st">${esc(STATUS_RU[j.status] || j.status)}</span>${load}</div>
        <div class="tl-q-bar"><i style="width:${j.status === "done" ? 100 : pct}%"></i></div>
        <div class="tl-q-msg">${esc(j.status === "error" || j.status === "cancelled" ? j.error : j.message)}${live && j.status !== "queued" ? ` · ${pct}%` : ""}</div>
        <div class="tl-q-btns">${btns}</div></div>`;
    }).join("");
  }
  // ---------------------------------------------------------------- GPU worker (Colab) panel
  const W = { open: false, timer: 0, last: null };
  const W_STATE_RU = {
    READY: "готов", BUSY: "занят", NOT_READY: "не готов", DISCONNECTED: "выкл", UNREACHABLE: "не отвечает",
    UNAUTHORIZED: "токен не подошёл", EGRESS_BLOCKED: "интернет выключен", LOCAL_MODE: "режим «Локально»", NO_TOKEN: "нет токена",
    HTTP_404: "адрес не отвечает",
  };
  function renderWorkers(st) {
    if (!st) return;
    W.last = st;
    const w = st.worker || {};
    const dot = $("tlWorkerDot");
    dot.textContent = W_STATE_RU[w.state] || w.state || "?";
    dot.className = "tl-w-dot " + (w.state === "READY" ? "ok" : w.state === "DISCONNECTED" ? "" : "bad");
    const m = w.models || null;
    const modelsLine = m ? `2D: ${m.gen_2d || "?"}${m.flux_token_present ? " (HF_TOKEN ✓)" : ""} · видео: ${m.gen_video || "?"} · 3D: ${m.image_to_3d || "нет"}${m.trellis_reason ? ` (TRELLIS: ${m.trellis_reason})` : ""}` : "";
    if ($("tlWorkerBtn")) $("tlWorkerBtn").title = modelsLine ? `GPU-воркер · ${modelsLine}` : "GPU-воркер";
    if (!W.open) return;
    const loc = st.local || {};
    const tasks = w.tasks ? Object.entries(w.tasks).map(([k, v]) => `${k}: ${v === "ok" ? "✓" : v}`).join(" · ") : "";
    $("tlWorkerState").innerHTML = `<b>Этот компьютер:</b> CPU ${Math.round(loc.cpu_percent || 0)}% · память ${Math.round(loc.ram_percent || 0)}% · QuickSync ${loc.quicksync ? "✓" : "нет"} · удаление фона ${loc.rembg ? "✓" : "нет rembg"}<br>
      <b>GPU-воркер:</b> ${esc(W_STATE_RU[w.state] || w.state)}${w.gpu ? ` · ${esc(w.gpu)}, свободно ${w.vram_free_mb} МБ` : ""}${w.latency_ms != null ? ` · ответ ${w.latency_ms} мс` : ""}${w.reason ? ` · ${esc(w.reason)}` : ""}${modelsLine ? `<br><span class="tl-hint" style="margin:0;">Модели: ${esc(modelsLine)}</span>` : ""}${tasks ? `<br><span class="tl-hint" style="margin:0;">${esc(tasks)}</span>` : ""}<br>
      <b>Платные сервисы:</b> ${st.paid && st.paid.state === "CONFIRM" ? "только с подтверждением цены" : "закрыты"}`;
    if (w.url && !$("tlWorkerUrl").value) $("tlWorkerUrl").value = w.url;
  }
  async function pollWorkers() {
    clearTimeout(W.timer);
    const r = await api("/api/tl/workers");
    if (r.ok) renderWorkers(r);
    W.timer = setTimeout(pollWorkers, W.open ? 5000 : 30000);
  }
  function initWorkers() {
    const btn = $("tlWorkerBtn");
    const panel = $("tlWorkerPanel");
    btn.addEventListener("click", () => {
      W.open = !W.open;
      panel.hidden = !W.open;
      if (W.open) {
        const r = btn.getBoundingClientRect();
        panel.style.left = `${clamp(r.right - 420, 8, window.innerWidth - 428)}px`;
        panel.style.top = `${r.bottom + 6}px`;
        pollWorkers();
      }
    });
    $("tlWorkerClose").addEventListener("click", () => { W.open = false; panel.hidden = true; });
    panel.addEventListener("keydown", (e) => e.stopPropagation());
    const act = async (body, busyMsg) => {
      $("tlWorkerMsg").textContent = busyMsg;
      const r = await api("/api/tl/worker-config", body);
      if (!r.ok) { $("tlWorkerMsg").textContent = r.error; return; }
      $("tlWorkerToken").value = "";
      renderWorkers(r.workers);
      const w = r.workers.worker || {};
      $("tlWorkerMsg").textContent = body.disconnect ? "Воркер отключён, токен удалён." : w.state === "READY" ? "Связь есть — тяжёлые задачи пойдут на GPU." : `Сохранено, но воркер ${W_STATE_RU[w.state] || w.state}: ${w.reason || ""}`;
    };
    $("tlWorkerSave").addEventListener("click", () => act({ url: $("tlWorkerUrl").value, token: $("tlWorkerToken").value }, "Проверяю связь (до 3 с)…"));
    $("tlWorkerOff").addEventListener("click", () => act({ disconnect: true }, "Отключаю…"));
    $("tlWorkerCheck").addEventListener("click", async () => { $("tlWorkerMsg").textContent = "Проверяю…"; await pollWorkers(); $("tlWorkerMsg").textContent = ""; });
    pollWorkers();
  }

  function initQueue() {
    const btn = $("tlQueueBtn");
    const panel = $("tlQueuePanel");
    if (!btn || !panel) return;
    btn.addEventListener("click", () => {
      Q.open = !Q.open;
      panel.hidden = !Q.open;
      if (Q.open) {
        const r = btn.getBoundingClientRect();
        panel.style.left = `${clamp(r.right - 380, 8, window.innerWidth - 388)}px`;
        panel.style.top = `${r.bottom + 6}px`;
        pollQueueSoon();
      }
    });
    $("tlQueueClose").addEventListener("click", () => { Q.open = false; panel.hidden = true; });
    $("tlCacheClear").addEventListener("click", async () => {
      if (!confirm("Удалить все готовые результаты из кэша? Файлы в проектах останутся.")) return;
      const r = await api("/api/tl/cache-clear", {});
      $("tlQueueMsg").textContent = r.ok ? `Кэш очищен: удалено ${r.removed}` : r.error;
      pollQueueSoon();
    });
    $("tlQueueList").addEventListener("click", async (e) => {
      const b = e.target.closest("[data-q]");
      if (!b) return;
      b.disabled = true;
      const r = await api(`/api/tl/job-${b.dataset.q}`, { id: b.dataset.id });
      $("tlQueueMsg").textContent = r.ok ? "" : r.error;
      pollQueueSoon();
    });
    pollQueueSoon();
  }

  function setMsg(id, text, cls) {
    const el = $(id);
    if (!el) return;
    el.textContent = text;
    el.className = "tl-msg" + (cls ? " " + cls : "");
  }

  // ---------------------------------------------------------------- undo / save
  const snapshot = () => JSON.stringify({
    clips: S.proj.clips, tracks: S.proj.tracks, markers: S.proj.markers, aspect: S.proj.aspect,
    resolution: S.proj.resolution, fps: S.proj.fps, bg: S.proj.bg, title: S.proj.title,
    duck_strength: S.proj.duck_strength, storyboard: S.proj.storyboard || [],
  });
  function commit() {
    S.undo.push(snapshot());
    if (S.undo.length > 150) S.undo.shift();
    S.redo.length = 0;
    S.burstKey = "";
  }
  function commitBurst(key) {
    const now = Date.now();
    if (S.burstKey !== key || now - S.burstAt > 900) {
      S.undo.push(snapshot());
      if (S.undo.length > 150) S.undo.shift();
      S.redo.length = 0;
    }
    S.burstKey = key;
    S.burstAt = now;
  }
  function restore(str) {
    Object.assign(S.proj, JSON.parse(str));
    for (const id of [...S.sel]) if (!clipById(id)) S.sel.delete(id);
    syncTopbar();
    changed();
    if (!document.querySelector('#tlLeftBody [data-tl-pane="mixer"]').hidden) renderMixer();
    if (!$("tlBoardModal").hidden) renderBoard();
  }
  function undo() {
    if (!S.undo.length) return;
    S.redo.push(snapshot());
    restore(S.undo.pop());
  }
  function redo() {
    if (!S.redo.length) return;
    S.undo.push(snapshot());
    restore(S.redo.pop());
  }

  function setSaveState(text, bad) {
    const el = $("tlSaveState");
    el.textContent = text;
    el.style.color = bad ? "var(--bad)" : "";
  }
  function scheduleSave() {
    clearTimeout(S.saveTimer);
    setSaveState("изменено…");
    S.saveTimer = setTimeout(saveNow, 700);
  }
  async function saveNow(keepalive) {
    clearTimeout(S.saveTimer);
    if (!S.proj) return;
    if (S.saving && !keepalive) {
      S.pendingSave = true;
      return;
    }
    S.saving = true;
    setSaveState("сохраняю…");
    const body = JSON.stringify({ slug: S.slug, project: S.proj });
    try {
      const r = await fetch("/api/tl/save", { method: "POST", headers: { "Content-Type": "application/json" }, body, keepalive: !!keepalive });
      const j = await r.json().catch(() => ({ ok: false, error: `HTTP ${r.status}` }));
      if (j.ok) setSaveState("сохранено ✓ " + new Date().toLocaleTimeString().slice(0, 5));
      else setSaveState("не сохранено: " + j.error, true);
    } catch (err) {
      setSaveState("не сохранено: " + err, true);
    } finally {
      S.saving = false;
      if (S.pendingSave) {
        S.pendingSave = false;
        saveNow();
      }
    }
  }

  function changed(opts = {}) {
    if (opts.timeline !== false) renderTimeline();
    if (opts.insp !== false) renderInspector();
    renderFrame();
    $("tlUndoBtn").disabled = !S.undo.length;
    $("tlRedoBtn").disabled = !S.redo.length;
    if (opts.save !== false) scheduleSave();
  }

  // ---------------------------------------------------------------- project load / settings
  function fillProjects(list) {
    const sel = $("tlProjectSel");
    const items = (list || []).slice();
    if (!items.some((p) => p.slug === S.slug)) items.push({ slug: S.slug, title: S.slug, clips: 0 });
    sel.innerHTML = items.map((p) => `<option value="${esc(p.slug)}" ${p.slug === S.slug ? "selected" : ""}>${esc(p.title || p.slug)} (${esc(p.slug)})</option>`).join("");
  }
  function syncTopbar() {
    $("tlTitle").value = S.proj.title || "";
    $("tlAspect").value = S.proj.aspect;
    $("tlRes").value = String(S.proj.resolution);
    $("tlFps").value = String(S.proj.fps);
    layoutStage();
  }
  async function loadProject(slug) {
    pause();
    const j = await api(`/api/tl/project?slug=${encodeURIComponent(slug)}`);
    if (!j.ok) {
      setSaveState(j.error, true);
      return;
    }
    S.slug = j.project.slug;
    S.proj = j.project;
    S.sel.clear();
    S.mediaSel.clear();
    S.undo = [];
    S.redo = [];
    S.inP = S.outP = null;
    S.t = 0;
    clearPool();
    try { localStorage.setItem("tl.slug", S.slug); } catch { /* private mode */ }
    fillProjects(j.projects);
    syncTopbar();
    renderMedia();
    fillModelSelect();
    setSaveState("открыт ✓");
    S.needFit = true;
    requestAnimationFrame(() => {
      fitIfPending();
      changed({ save: false });
    });
  }
  function fitIfPending() {
    if (!S.needFit || !tabVisible() || tlScroll.clientWidth < 100) return;
    S.needFit = false;
    if (projDur() > 0) zoomFit();
  }

  // ---------------------------------------------------------------- tracks & placement helpers
  const clipsOn = (tid) => S.proj.clips.filter((c) => c.track === tid).sort((a, b) => a.start - b.start);
  const tracksOf = (kind) => S.proj.tracks.filter((t) => t.kind === kind);
  function isFree(tid, start, end, exclude) {
    return !S.proj.clips.some((c) => c.track === tid && !(exclude && exclude.has(c.id)) && c.start < end - 1e-6 && clipEnd(c) > start + 1e-6);
  }
  function addTrack(kind) {
    const prefix = kind === "video" ? "V" : kind === "audio" ? "A" : "T";
    let n = 1;
    while (S.proj.tracks.some((t) => t.id === prefix + n)) n++;
    const names = { video: "Видео", audio: "Звук", text: "Текст" };
    const t = { id: prefix + n, kind, name: `${names[kind]} ${n}`, muted: false, hidden: false, locked: false };
    const idx = S.proj.tracks.findIndex((x) => x.kind === kind);
    if (kind === "video") S.proj.tracks.splice(Math.max(0, idx), 0, t);
    else if (kind === "text") {
      const lastText = S.proj.tracks.map((x) => x.kind).lastIndexOf("text");
      const firstAudio = S.proj.tracks.findIndex((x) => x.kind === "audio");
      const at = lastText >= 0 ? lastText + 1 : firstAudio >= 0 ? firstAudio : S.proj.tracks.length;
      S.proj.tracks.splice(at, 0, t);
    } else S.proj.tracks.push(t);
    return t;
  }
  function freeTrack(kind, start, end, preferId) {
    const list = tracksOf(kind).filter((t) => !t.locked);
    const pref = list.find((t) => t.id === preferId);
    const order = pref ? [pref, ...list.filter((t) => t !== pref)] : kind === "video" ? list.slice().reverse() : list;
    for (const t of order) if (isFree(t.id, start, end)) return t;
    return addTrack(kind);
  }
  function makeClip(trackId, mediaId, start, dur, extra) {
    return Object.assign({}, CLIP_DEF, { id: uid(), track: trackId, media: mediaId, start: snapFrame(start), dur: Math.max(frame(), dur) }, extra || {});
  }
  function defaultDur(m) {
    return m.kind === "image" ? 3 : Math.max(frame(), m.duration || 3);
  }
  function placeMedia(m, at, opts = {}) {
    if (m.kind === "model") {
      openLeft("model");
      $("tlModelSel").value = m.file;
      return null;
    }
    const dur = opts.dur || defaultDur(m);
    const kind = m.kind === "audio" ? "audio" : "video";
    const t = opts.trackId ? track(opts.trackId) : freeTrack(kind, at, at + dur, kind === "video" ? "V1" : "A1");
    const c = makeClip(t.id, m.id, at, dur, opts.extra);
    S.proj.clips.push(c);
    return c;
  }

  // ---------------------------------------------------------------- media bin
  const KIND_RU = { image: "Картинка", video: "Видео", audio: "Звук", model: "3D" };
  function renderMedia() {
    const grid = $("tlMediaGrid");
    const allTags = [...new Set((S.proj.media || []).flatMap((m) => m.tags || []))].sort();
    const tagSel = $("tlTagFilter");
    if (S.tag && !allTags.includes(S.tag)) S.tag = "";
    tagSel.innerHTML = `<option value="">все</option>` + allTags.map((t) => `<option value="${esc(t)}" ${t === S.tag ? "selected" : ""}>${esc(t)}</option>`).join("");
    const q = ($("tlMediaSearch").value || "").trim().toLowerCase();
    const list = (S.proj.media || []).filter((m) => (S.filter === "all" || m.kind === S.filter)
      && (!S.tag || (m.tags || []).includes(S.tag))
      && (!q || m.name.toLowerCase().includes(q) || (m.tags || []).some((t) => t.includes(q))));
    const picked = (S.proj.media || []).filter((m) => S.mediaSel.has(m.id));
    updateFxTarget();
    updateRecipeSel();
    $("tlTagEdit").hidden = !picked.length;
    if (picked.length && document.activeElement !== $("tlTagInput")) {
      const common = (picked[0].tags || []).filter((t) => picked.every((m) => (m.tags || []).includes(t)));
      $("tlTagInput").value = common.join(", ");
      $("tlTagInput").placeholder = `теги для ${picked.length > 1 ? `${picked.length} файлов` : "файла"} через запятую: город, ночь, дубль`;
    }
    if (!list.length) {
      grid.innerHTML = `<div class="tl-hint" style="grid-column:1/-1;">${S.proj.media.length ? "В этом фильтре пусто." : "Медиатека пустая. Нажми «+ Импорт файлов» или перетащи файлы сюда."}</div>`;
      return;
    }
    grid.innerHTML = list.map((m) => {
      let thumb;
      if (m.thumb) thumb = `<div class="tl-card-thumb" style="background-image:url('${mediaUrl(m, "thumb")}')"></div>`;
      else if (m.wave) thumb = `<div class="tl-card-thumb wave" style="background-image:url('${mediaUrl(m, "wave")}')"></div>`;
      else thumb = `<div class="tl-card-thumb">${m.kind === "model" ? "🧊" : m.kind === "audio" ? "🎵" : "🖼"}</div>`;
      const dur = m.duration ? `<span class="tl-card-dur">${fmtDur(m.duration)}</span>` : "";
      const tags = (m.tags || []).length ? `<div class="tl-card-tags">${m.tags.map((t) => `<span>${esc(t)}</span>`).join("")}</div>` : "";
      return `<div class="tl-card ${S.mediaSel.has(m.id) ? "sel" : ""}" draggable="true" data-mid="${esc(m.id)}" title="${esc(m.name)}${m.width ? ` · ${m.width}×${m.height}` : ""}">
        ${thumb}<span class="tl-card-badge">${KIND_RU[m.kind]}</span>${dur}
        <div class="tl-card-acts"><button type="button" data-act="add" title="Поставить на курсор">＋</button><button type="button" data-act="del" title="Убрать из медиатеки">✕</button></div>
        ${tags}<div class="tl-card-name">${esc(m.name)}</div></div>`;
    }).join("");
  }
  $("tlTagFilter").addEventListener("change", (e) => { S.tag = e.target.value; renderMedia(); });
  $("tlMediaSearch").addEventListener("input", renderMedia);
  function saveTags() {
    const tags = [...new Set($("tlTagInput").value.split(",").map((t) => t.replace(/[^\p{L}\p{N}_ -]+/gu, " ").replace(/\s+/g, " ").trim().toLowerCase().slice(0, 24)).filter(Boolean))].slice(0, 12);
    const picked = (S.proj.media || []).filter((m) => S.mediaSel.has(m.id));
    if (!picked.length) return;
    picked.forEach((m) => { if (tags.length) m.tags = tags; else delete m.tags; });
    $("tlTagInput").blur();
    renderMedia();
    changed({ timeline: false, insp: false });
  }
  $("tlTagSave").onclick = saveTags;
  $("tlTagInput").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); saveTags(); } e.stopPropagation(); });
  $("tlMediaGrid").addEventListener("click", async (e) => {
    const card = e.target.closest(".tl-card");
    if (!card) return;
    const m = media(card.dataset.mid);
    if (!m) return;
    const act = e.target.closest("button")?.dataset.act;
    if (act === "add") {
      commit();
      const c = placeMedia(m, S.t);
      if (c) { S.sel = new Set([c.id]); changed(); }
      return;
    }
    if (act === "del") {
      if (!confirm(`Убрать «${m.name}» из медиатеки? Файл удалится из проекта.`)) return;
      await saveNow();
      const j = await api("/api/tl/remove-media", { slug: S.slug, id: m.id });
      if (!j.ok) { alert(j.error); return; }
      S.proj.media = j.project.media;
      S.mediaSel.delete(m.id);
      renderMedia();
      fillModelSelect();
      return;
    }
    if (e.ctrlKey || e.metaKey || e.shiftKey) {
      if (S.mediaSel.has(m.id)) S.mediaSel.delete(m.id);
      else S.mediaSel.add(m.id);
    } else S.mediaSel = new Set([m.id]);
    renderMedia();
    if (S.sel.size === 1) renderInspector();
  });
  $("tlMediaGrid").addEventListener("dblclick", (e) => {
    const card = e.target.closest(".tl-card");
    const m = card && media(card.dataset.mid);
    if (!m || e.target.closest("button")) return;
    commit();
    const c = placeMedia(m, S.t);
    if (c) { S.sel = new Set([c.id]); changed(); }
  });
  $("tlMediaGrid").addEventListener("dragstart", (e) => {
    const card = e.target.closest(".tl-card");
    if (!card) return;
    S.dragMedia = card.dataset.mid;
    e.dataTransfer.setData("application/x-tl-media", card.dataset.mid);
    e.dataTransfer.effectAllowed = "copy";
  });
  $("tlMediaGrid").addEventListener("dragend", () => { S.dragMedia = null; });
  $("tlMediaFilter").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (!b) return;
    S.filter = b.dataset.f;
    [...$("tlMediaFilter").children].forEach((x) => x.classList.toggle("on", x === b));
    renderMedia();
  });

  function uploadOne(file, row) {
    return new Promise((resolve) => {
      const xhr = new XMLHttpRequest();
      const q = new URLSearchParams({ slug: S.slug, filename: file.name });
      xhr.open("POST", `/api/tl/upload?${q.toString()}`);
      xhr.setRequestHeader("Content-Type", "application/octet-stream");
      xhr.upload.onprogress = (ev) => {
        if (ev.lengthComputable) row.querySelector("i").style.width = `${(ev.loaded / ev.total) * 100}%`;
      };
      xhr.onload = () => {
        let j;
        try { j = JSON.parse(xhr.responseText); } catch { j = { ok: false, error: `HTTP ${xhr.status}` }; }
        resolve(j);
      };
      xhr.onerror = () => resolve({ ok: false, error: "обрыв связи с сервером" });
      xhr.send(file);
    });
  }
  async function uploadFiles(fileList) {
    const files = [...(fileList || [])];
    if (!files.length) return [];
    openLeft("media");
    const box = $("tlUploads");
    const out = [];
    for (const f of files) {
      const row = document.createElement("div");
      row.className = "tl-up";
      row.innerHTML = `<span style="max-width:120px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(f.name)}</span><span class="tl-up-bar"><i></i></span><span class="st">…</span>`;
      box.appendChild(row);
      const j = await uploadOne(f, row);
      if (j.ok) {
        S.proj.media = j.project.media;
        out.push(j.media);
        row.remove();
        renderMedia();
      } else {
        row.querySelector(".st").textContent = "✕";
        row.title = j.error;
        row.style.color = "var(--bad)";
        row.querySelector("span").textContent = `${f.name}: ${j.error}`;
        setTimeout(() => row.remove(), 12000);
      }
    }
    fillModelSelect();
    return out;
  }
  $("tlImportBtn").onclick = () => $("tlFileInput").click();
  $("tlFileInput").addEventListener("change", async (e) => {
    const files = [...e.target.files];
    e.target.value = "";
    await uploadFiles(files);
  });
  const leftBody = $("tlLeftBody");
  leftBody.addEventListener("dragover", (e) => {
    if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); leftBody.classList.add("dragover"); }
  });
  leftBody.addEventListener("dragleave", () => leftBody.classList.remove("dragover"));
  leftBody.addEventListener("drop", (e) => {
    if (!e.dataTransfer.files.length) return;
    e.preventDefault();
    leftBody.classList.remove("dragover");
    uploadFiles(e.dataTransfer.files);
  });

  // ---------------------------------------------------------------- left panes
  function openLeft(name) {
    document.querySelectorAll("#tlLeftTabs button").forEach((b) => b.classList.toggle("on", b.dataset.tlLeft === name));
    document.querySelectorAll("#tlLeftBody [data-tl-pane]").forEach((p) => { p.hidden = p.dataset.tlPane !== name; });
  }
  $("tlLeftTabs").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    if (b) openLeft(b.dataset.tlLeft);
    if (b && b.dataset.tlLeft === "mixer") renderMixer();
    if (b && b.dataset.tlLeft === "model") { renderCatalog(); buildThumbs(); }
    if (b && b.dataset.tlLeft === "retouch") updateFxTarget();
  });

  function renderMixer() {
    if (!S.proj) return;
    const rows = S.proj.tracks.filter((t) => t.kind !== "text").map((t) => {
      const v = Math.round((t.volume ?? 1) * 100);
      const audio = t.kind === "audio";
      return `<div class="tl-mix-row" data-tid="${esc(t.id)}">
        <div class="tl-mix-head"><b>${esc(t.name)}</b><small>${t.kind === "video" ? "звук из видео" : "звук"}</small>
          <button type="button" class="tl-btn ${t.muted ? "on" : ""}" data-mx="mute" title="Без звука">${t.muted ? "🔇" : "🔊"}</button></div>
        <div class="tl-mix-fader"><input type="range" min="0" max="200" step="1" value="${v}" data-mx="vol"/><span>${v}%</span></div>
        ${audio ? `<div class="tl-mix-flags">
          <label class="tl-check"><input type="checkbox" data-mx="voice" ${t.voice ? "checked" : ""}/> Голос</label>
          <label class="tl-check" title="${t.voice ? "Голосовая дорожка сама не приглушается" : ""}"><input type="checkbox" data-mx="duck" ${t.duck ? "checked" : ""} ${t.voice ? "disabled" : ""}/> Приглушать под голос</label>
        </div>` : ""}
      </div>`;
    }).join("");
    $("tlMixer").innerHTML = rows || `<div class="tl-hint">Нет звуковых дорожек.</div>`;
    $("tlDuckStrength").value = S.proj.duck_strength || "medium";
  }
  $("tlMixer").addEventListener("input", (e) => {
    const el = e.target;
    if (el.dataset.mx !== "vol") return;
    const t = track(el.closest("[data-tid]").dataset.tid);
    commitBurst(`mix:${t.id}`);
    t.volume = clamp(+el.value / 100, 0, 2);
    el.nextElementSibling.textContent = `${el.value}%`;
    changed({ timeline: false, insp: false });
  });
  $("tlMixer").addEventListener("change", (e) => {
    const el = e.target;
    const kind = el.dataset.mx;
    if (kind !== "voice" && kind !== "duck") return;
    const t = track(el.closest("[data-tid]").dataset.tid);
    commit();
    t[kind] = el.checked;
    if (t.voice) t.duck = false;
    renderMixer();
    changed({ timeline: false, insp: false });
  });
  $("tlMixer").addEventListener("click", (e) => {
    const b = e.target.closest("[data-mx='mute']");
    if (!b) return;
    const t = track(b.closest("[data-tid]").dataset.tid);
    commit();
    t.muted = !t.muted;
    renderMixer();
    changed({ insp: false });
  });
  $("tlDuckStrength").addEventListener("change", (e) => {
    commit();
    S.proj.duck_strength = e.target.value;
    changed({ timeline: false, insp: false });
  });

  const presetHtml = (arr, attr) => arr.map((p, i) => `<div class="tl-preset" data-${attr}="${i}" ${attr === "trans" ? 'draggable="true"' : ""}><b>${esc(p.name)}</b>${esc(p.d || "")}</div>`).join("");
  $("tlTextPresets").innerHTML = presetHtml(TEXT_PRESETS, "text");
  $("tlTransPresets").innerHTML = presetHtml(TRANS, "trans");
  $("tlColorPresets").innerHTML = presetHtml(COLOR_PRESETS, "color");
  $("tlMotionPresets").innerHTML = presetHtml(MOTION_PRESETS, "motion");

  function addText(p, at, dur) {
    const end = at + dur;
    const t = freeTrack("text", at, end, "T1");
    const c = makeClip(t.id, null, at, dur, Object.assign({ fade_in: 0.2, fade_out: 0.2 }, p));
    S.proj.clips.push(c);
    return c;
  }
  $("tlTextPresets").addEventListener("click", (e) => {
    const el = e.target.closest("[data-text]");
    if (!el) return;
    commit();
    const c = addText(TEXT_PRESETS[+el.dataset.text].p, S.t, 3);
    S.sel = new Set([c.id]);
    changed();
  });
  const selectedClips = (kinds) => [...S.sel].map(clipById).filter((c) => c && (!kinds || kinds.includes(track(c.track).kind)));
  function applyToSelected(patch, kinds, label) {
    const list = selectedClips(kinds);
    if (!list.length) {
      alert(`Сначала выдели клип на таймлайне (${label}).`);
      return;
    }
    commit();
    list.forEach((c) => Object.assign(c, patch));
    changed();
  }
  $("tlTransPresets").addEventListener("click", (e) => {
    const el = e.target.closest("[data-trans]");
    if (!el) return;
    const tr = TRANS[+el.dataset.trans];
    applyToSelected({ trans: tr.id, trans_dur: +$("tlTransDur").value || 0.5 }, ["video"], "переходы работают на видеодорожках");
  });
  $("tlTransPresets").addEventListener("dragstart", (e) => {
    const el = e.target.closest("[data-trans]");
    if (!el) return;
    S.dragTrans = TRANS[+el.dataset.trans].id;
    e.dataTransfer.setData("application/x-tl-trans", S.dragTrans);
  });
  $("tlTransPresets").addEventListener("dragend", () => { S.dragTrans = null; });
  $("tlTransAllBtn").onclick = () => {
    const first = selectedClips(["video"])[0];
    const tid = first ? first.track : (tracksOf("video").find((t) => t.id === "V1") || tracksOf("video")[0])?.id;
    if (!tid) return;
    const list = clipsOn(tid);
    const tr = TRANS.find((x) => x.id !== "none" && x.id === (first?.trans !== "none" ? first?.trans : "dissolve")) || TRANS[1];
    commit();
    let n = 0;
    for (let i = 1; i < list.length; i++) {
      if (Math.abs(list[i].start - clipEnd(list[i - 1])) <= frame() * 1.5) {
        list[i].trans = tr.id;
        list[i].trans_dur = +$("tlTransDur").value || 0.5;
        n++;
      }
    }
    changed();
    alert(n ? `«${tr.name}» поставлен на ${n} стык(ов) дорожки ${track(tid).name}.` : "На дорожке нет стыков: клипы должны стоять вплотную друг к другу.");
  };
  $("tlColorPresets").addEventListener("click", (e) => {
    const el = e.target.closest("[data-color]");
    if (el) applyToSelected(COLOR_PRESETS[+el.dataset.color].p, ["video"], "цвет меняется у видео и картинок");
  });
  $("tlMotionPresets").addEventListener("click", (e) => {
    const el = e.target.closest("[data-motion]");
    if (!el) return;
    const p = MOTION_PRESETS[+el.dataset.motion].p;
    const textOk = "fade_in" in p || "fade_out" in p;
    applyToSelected(p, textOk ? ["video", "text", "audio"] : ["video"], "эффект для видео и картинок");
  });

  // voice-over
  $("tlVoiceBtn").onclick = async () => {
    const text = $("tlVoiceText").value.trim();
    if (text.length < 2) { setMsg("tlVoiceMsg", "Напиши текст для озвучки.", "err"); return; }
    $("tlVoiceBtn").disabled = true;
    setMsg("tlVoiceMsg", "Синтезирую голос…");
    try {
      const res = await runJob("/api/tl/tts", { slug: S.slug, text, voice: $("tlVoiceSel").value }, (j) => setMsg("tlVoiceMsg", j.message));
      const m = res.media;
      if (!media(m.id)) S.proj.media.push(m);
      commit();
      const at = S.t;
      const c = placeMedia(m, at, { trackId: freeTrack("audio", at, at + m.duration, "A1").id });
      if ($("tlVoiceSubs").checked) addText({ text, font_size: 42, box: true, text_y: 0.88 }, at, m.duration);
      S.sel = new Set([c.id]);
      renderMedia();
      changed();
      setMsg("tlVoiceMsg", `Готово: ${m.duration.toFixed(1)} с голоса на дорожке «${track(c.track).name}».`, "ok");
    } catch (err) {
      setMsg("tlVoiceMsg", `Ошибка: ${err.message}`, "err");
    } finally {
      $("tlVoiceBtn").disabled = false;
    }
  };

  // AI image
  $("tlAiBtn").onclick = async () => {
    const prompt = $("tlAiPrompt").value.trim();
    if (prompt.length < 3) { setMsg("tlAiMsg", "Опиши картинку хотя бы парой слов.", "err"); return; }
    $("tlAiBtn").disabled = true;
    setMsg("tlAiMsg", "Создаю картинку… обычно 10–60 секунд.");
    try {
      const j = await api("/api/art/smart", {
        instruction: prompt, studio_job: "generate", slug: `tl-${S.slug}`, allow_paid: false,
        refine: true, offline_only: false, plan_only: false,
      });
      if (!j.ok || !j.file) throw new Error(j.error || "генератор не вернул файл");
      const imp = await api("/api/tl/import-path", { slug: S.slug, path: j.file });
      if (!imp.ok) throw new Error(imp.error);
      S.proj.media = imp.project.media;
      renderMedia();
      if ($("tlAiPlace").checked) {
        commit();
        const c = placeMedia(imp.media, S.t);
        S.sel = new Set([c.id]);
        changed();
      }
      setMsg("tlAiMsg", `Готово (${j.provider || "генератор"}): ${imp.media.name}`, "ok");
    } catch (err) {
      setMsg("tlAiMsg", `Не получилось: ${err.message}`, "err");
    } finally {
      $("tlAiBtn").disabled = false;
    }
  };

  // 3D model -> clip
  function fillModelSelect() {
    const sel = $("tlModelSel");
    if (!sel || !S.proj) return;
    const cur = sel.value;
    const own = (S.proj.media || []).filter((m) => m.kind === "model").map((m) => ({ v: m.file, n: `Проект: ${m.name}` }));
    const lib = S.models.map((m) => ({ v: m.path, n: `${m.folder}: ${m.name}` }));
    const all = [...own, ...lib];
    sel.innerHTML = all.length ? all.map((o) => `<option value="${esc(o.v)}">${esc(o.n)}</option>`).join("") : `<option value="">моделей нет: импортируй .glb в медиатеку</option>`;
    if (all.some((o) => o.v === cur)) sel.value = cur;
  }
  $("tlModelBtn").onclick = async () => {
    const model = $("tlModelSel").value;
    if (!model) { setMsg("tlModelMsg", "Выбери модель.", "err"); return; }
    const transparent = $("tlModelAlpha").checked;
    $("tlModelBtn").disabled = true;
    setMsg("tlModelMsg", "Blender рендерит… обычно 1–5 минут.");
    try {
      const res = await runJob("/api/tl/model-clip", {
        slug: S.slug, model, seconds: +$("tlModelSec").value || 4, mode: $("tlModelMode").value,
        yaw_deg: +$("tlModelYaw").value || 0, transparent, scene: SCN,
      }, (j) => setMsg("tlModelMsg", `${j.message} (${Math.round(j.progress * 100)}%)`));
      const m = res.media;
      if (!media(m.id)) S.proj.media.push(m);
      commit();
      const at = S.t;
      const c = placeMedia(m, at, { trackId: freeTrack("video", at, at + m.duration, transparent ? "V2" : "V1").id });
      S.sel = new Set([c.id]);
      renderMedia();
      changed();
      setMsg("tlModelMsg", `Готово: клип ${m.duration.toFixed(1)} с на «${track(c.track).name}».`, "ok");
    } catch (err) {
      setMsg("tlModelMsg", `Ошибка: ${err.message}`, "err");
    } finally {
      $("tlModelBtn").disabled = false;
    }
  };
  $("tlGoto3d").onclick = (e) => {
    e.preventDefault();
    document.querySelector('[data-tab="3d"]')?.click();
  };

  // ---------------------------------------------------------------- 3D scene: Three.js preview of the Blender turntable
  // The camera/model math mirrors _TURNTABLE_SCRIPT in timeline_studio.py, so framing and motion match the render.
  const SCENE_DEF = {
    light_az: 30, light_el: 40, light_power: 1, light_color: "#ffffff", bg: "#21293f", floor: true,
    floor_color: "#303855", cam_from: 0, cam_to: 0, cam_dist: 1, cam_height: 1, dolly: 1,
  };
  let SCN = Object.assign({}, SCENE_DEF);
  try { Object.assign(SCN, JSON.parse(localStorage.getItem("tl.scene3d") || "{}")); } catch { SCN = Object.assign({}, SCENE_DEF); }
  const S3 = { lib: null, ctx: null, key: "", playing: false, t0: 0, u: 0, thumbs: new Map(), thumbRun: 0, open: false };
  const modelUrl = (v) => (v.startsWith("media/") ? `/work/timeline/${S.slug}/${v}` : `/public/${v}`);
  const smooth = (x) => x * x * (3 - 2 * x);
  const rad = (d) => (d * Math.PI) / 180;

  async function three() {
    if (!S3.lib) {
      const THREE = await import("three");
      const { OrbitControls } = await import("three/addons/controls/OrbitControls.js");
      const { GLTFLoader } = await import("three/addons/loaders/GLTFLoader.js");
      S3.lib = { THREE, OrbitControls, GLTFLoader };
    }
    return S3.lib;
  }
  function loadGltf(url) {
    return new Promise((res, rej) => new S3.lib.GLTFLoader().load(url, (g) => res(g.scene), undefined, rej));
  }
  function normalizeModel(THREE, root) {
    root.updateMatrixWorld(true);
    const box = new THREE.Box3().setFromObject(root);
    const size = box.getSize(new THREE.Vector3());
    const fit = 1.7 / Math.max(size.x, size.y, size.z, 0.01);
    const c = box.getCenter(new THREE.Vector3());
    root.position.set(-c.x, -box.min.y, -c.z);
    const scaler = new THREE.Group();
    scaler.scale.setScalar(fit);
    scaler.add(root);
    return { node: scaler, height: size.y * fit };
  }
  function disposeTree(o) {
    o.traverse((x) => {
      x.geometry?.dispose?.();
      const mats = Array.isArray(x.material) ? x.material : x.material ? [x.material] : [];
      mats.forEach((m) => { Object.values(m).forEach((v) => v?.isTexture && v.dispose()); m.dispose?.(); });
    });
  }
  const sunPos = (THREE, thetaDeg, phiDeg) => {
    const th = rad(thetaDeg), ph = rad(phiDeg);
    return new THREE.Vector3(Math.sin(ph) * Math.sin(th), Math.cos(th), Math.cos(ph) * Math.sin(th)).multiplyScalar(10);
  };
  function camPose(height, u) {
    const base = 4.4 + 0.6 * Math.max(0, 1.7 - height);
    const dist0 = base * SCN.cam_dist;
    const z0 = Math.max(0.6, height * 0.62) * SCN.cam_height;
    const k = smooth(clamp(u, 0, 1));
    const a = rad(SCN.cam_from + (SCN.cam_to - SCN.cam_from) * k);
    const d = dist0 * (1 + (SCN.dolly - 1) * k);
    const z = z0 + (height * 0.5 - z0) * (1 - SCN.dolly) * 0.5 * k;
    return { x: d * Math.sin(a), y: z, z: d * Math.cos(a), base, z0 };
  }
  function modelYaw(u) {
    const yaw = +$("tlModelYaw").value || 0;
    const mode = $("tlModelMode").value;
    if (mode === "spin") return rad(yaw + 360 * u);
    if (mode === "sway") return rad(yaw + (u < 0.5 ? -20 + 40 * smooth(u * 2) : 20 - 40 * smooth(u * 2 - 1)));
    return rad(yaw);
  }
  function applyScene() {
    const c = S3.ctx;
    if (!c) return;
    const { THREE } = c;
    const transparent = $("tlModelAlpha").checked;
    c.scene.background = transparent ? null : new THREE.Color(SCN.bg);
    $("tl3dFrame").classList.toggle("alpha", transparent);
    c.floor.visible = SCN.floor && !transparent;
    c.floor.material.color.set(SCN.floor_color);
    const p = SCN.light_power;
    c.key.position.copy(sunPos(THREE, 90 - SCN.light_el, SCN.light_az));
    c.key.color.set(SCN.light_color);
    c.key.intensity = 3.0 * p;
    c.fill.position.copy(sunPos(THREE, 60, SCN.light_az - 70));
    c.fill.intensity = 1.2 * p;
    c.rim.position.copy(sunPos(THREE, -55, SCN.light_az - 30));
    c.rim.intensity = 2.0 * p;
    c.hemi.intensity = 0.25 * p;
  }
  function layout3d() {
    const c = S3.ctx;
    if (!c || !S3.open) return;
    const view = $("tl3dView");
    const availW = view.clientWidth - 16, availH = view.clientHeight - 56;
    const { W, H } = dims();
    const k = Math.min(availW / W, availH / H);
    const w = Math.max(64, Math.floor(W * k)), h = Math.max(36, Math.floor(H * k));
    const fr = $("tl3dFrame");
    fr.style.width = `${w}px`;
    fr.style.height = `${h}px`;
    c.renderer.setSize(w, h, false);
    c.camera.aspect = W / H;
    c.camera.fov = W >= H ? (2 * Math.atan(18 / 35 / (W / H)) * 180) / Math.PI : (2 * Math.atan(18 / 35) * 180) / Math.PI;
    c.camera.updateProjectionMatrix();
  }
  function pose3d(u) {
    const c = S3.ctx;
    if (!c) return;
    c.pivot.rotation.y = modelYaw(u);
    if (!c.free) {
      const p = camPose(c.height, u);
      c.camera.position.set(p.x, p.y, p.z);
      c.controls.target.set(0, c.height * 0.5, 0);
      c.camera.lookAt(c.controls.target);
    }
  }
  async function ensure3d() {
    const { THREE, OrbitControls } = await three();
    if (S3.ctx) return S3.ctx;
    const renderer = new THREE.WebGLRenderer({ canvas: $("tl3dCanvas"), antialias: true, alpha: true });
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    const scene = new THREE.Scene();
    const camera = new THREE.PerspectiveCamera(35, 16 / 9, 0.05, 300);
    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    const hemi = new THREE.HemisphereLight(0xffffff, 0x1a2233, 0.25);
    const key = new THREE.DirectionalLight(0xffffff, 3);
    const fill = new THREE.DirectionalLight(0xffffff, 1.2);
    const rim = new THREE.DirectionalLight(0xffffff, 2);
    scene.add(hemi, key, fill, rim);
    const floor = new THREE.Mesh(new THREE.PlaneGeometry(40, 40), new THREE.MeshStandardMaterial({ color: SCN.floor_color, roughness: 0.55 }));
    floor.rotation.x = -Math.PI / 2;
    scene.add(floor);
    const pivot = new THREE.Group();
    scene.add(pivot);
    S3.ctx = { THREE, renderer, scene, camera, controls, hemi, key, fill, rim, floor, pivot, height: 1.7, free: false, model: null };
    controls.addEventListener("start", () => { S3.ctx.free = true; S3.playing = false; $("tl3dPlay").textContent = "▶ Проиграть путь"; });
    const loop = () => {
      if (!S3.open) return;
      if (S3.playing) {
        const secs = clamp(+$("tlModelSec").value || 4, 1, 20);
        S3.u = (performance.now() - S3.t0) / 1000 / secs;
        if (S3.u >= 1) { S3.u = 1; S3.playing = false; $("tl3dPlay").textContent = "▶ Проиграть путь"; }
        $("tl3dStatus").textContent = `Путь камеры: ${(S3.u * secs).toFixed(1)} из ${secs} с`;
      }
      pose3d(S3.u);
      if (S3.ctx.free) S3.ctx.controls.update();
      renderer.render(scene, camera);
      requestAnimationFrame(loop);
    };
    S3.loop = loop;
    return S3.ctx;
  }
  async function load3dModel() {
    const c = S3.ctx;
    const v = $("tlModelSel").value;
    if (!c || !v || S3.key === v) return;
    S3.key = v;
    $("tl3dStatus").textContent = "Загружаю модель…";
    try {
      const root = await loadGltf(modelUrl(v));
      if (S3.key !== v) { disposeTree(root); return; }
      if (c.model) { c.pivot.remove(c.model); disposeTree(c.model); }
      const { node, height } = normalizeModel(c.THREE, root);
      c.model = node;
      c.height = height;
      c.pivot.add(node);
      c.free = false;
      $("tl3dStatus").textContent = `${v.split("/").pop()} · крути мышкой, колесо — зум · ракурс и движение как в рендере, свет примерный`;
    } catch (err) {
      $("tl3dStatus").textContent = `Модель не открылась в браузере: ${err?.message || err}`;
    }
  }
  async function open3d() {
    if (!$("tlModelSel").value) { setMsg("tlModelMsg", "Сначала выбери модель.", "err"); return; }
    closeCompare();
    pause();
    S3.open = true;
    $("tl3dView").hidden = false;
    $("tl3dStatus").textContent = "Загружаю Three.js…";
    try {
      await ensure3d();
    } catch (err) {
      $("tl3dStatus").textContent = `3D-окно не запустилось: ${err?.message || err}`;
      return;
    }
    layout3d();
    applyScene();
    S3.u = 0;
    requestAnimationFrame(S3.loop);
    await load3dModel();
  }
  function close3d() {
    S3.open = false;
    S3.playing = false;
    $("tl3dView").hidden = true;
  }
  function syncSceneInputs() {
    document.querySelectorAll("#tl3dScene [data-s3]").forEach((el) => {
      const v = SCN[el.dataset.s3];
      if (el.type === "checkbox") el.checked = !!v;
      else el.value = String(v);
    });
  }
  function saveScene() {
    try { localStorage.setItem("tl.scene3d", JSON.stringify(SCN)); } catch { /* private mode */ }
  }
  $("tl3dScene").addEventListener("input", (e) => {
    const el = e.target;
    const k = el.dataset.s3;
    if (!k) return;
    SCN[k] = el.type === "checkbox" ? el.checked : el.type === "color" ? el.value : +el.value;
    saveScene();
    applyScene();
    if (S3.ctx) {
      S3.ctx.free = false;
      S3.playing = false;
      S3.u = k === "cam_to" || k === "dolly" ? 1 : k === "cam_from" || k === "cam_dist" || k === "cam_height" ? 0 : S3.u;
    }
  });
  $("tl3dOpen").onclick = open3d;
  $("tl3dClose").onclick = close3d;
  $("tl3dPlay").onclick = () => {
    if (!S3.open) { open3d().then(() => $("tl3dPlay").click()); return; }
    if (S3.playing) { S3.playing = false; $("tl3dPlay").textContent = "▶ Проиграть путь"; return; }
    if (S3.ctx) S3.ctx.free = false;
    S3.playing = true;
    S3.t0 = performance.now();
    $("tl3dPlay").textContent = "❚❚ Стоп";
  };
  $("tl3dGrab").onclick = () => {
    const c = S3.ctx;
    if (!c || !S3.open) { setMsg("tlModelMsg", "Открой 3D-сцену и выставь ракурс мышкой.", "err"); return; }
    const p = c.camera.position;
    const ref = camPose(c.height, 0);
    const a = Math.round((Math.atan2(p.x, p.z) * 180) / Math.PI);
    const keepPath = SCN.cam_to === SCN.cam_from;
    SCN.cam_from = clamp(a, -180, 180);
    if (keepPath) SCN.cam_to = SCN.cam_from;
    SCN.cam_dist = +clamp((Math.hypot(p.x, p.z) / ref.base), 0.4, 3).toFixed(2);
    SCN.cam_height = +clamp(p.y / (ref.z0 / SCN.cam_height || 1), 0.2, 3).toFixed(2);
    saveScene();
    syncSceneInputs();
    c.free = false;
    S3.u = 0;
    setMsg("tlModelMsg", `Старт камеры: ${SCN.cam_from}°, дистанция ×${SCN.cam_dist}, высота ×${SCN.cam_height}.`, "ok");
  };
  $("tl3dReset").onclick = () => {
    SCN = Object.assign({}, SCENE_DEF);
    saveScene();
    syncSceneInputs();
    applyScene();
    if (S3.ctx) S3.ctx.free = false;
    S3.u = 0;
  };
  $("tlModelSel").addEventListener("change", () => { if (S3.open) load3dModel(); markCatalog(); });
  ["tlModelAlpha", "tlModelMode", "tlModelYaw"].forEach((id) => $(id).addEventListener("change", applyScene));
  new ResizeObserver(() => layout3d()).observe($("tlViewer"));
  syncSceneInputs();

  // model catalog with real previews rendered offscreen by Three.js (cached per session)
  function catalogItems() {
    const own = (S.proj?.media || []).filter((m) => m.kind === "model").map((m) => ({ v: m.file, n: m.name }));
    const lib = (S.models || []).map((m) => ({ v: m.path, n: m.name }));
    return [...own, ...lib];
  }
  function markCatalog() {
    const cur = $("tlModelSel").value;
    document.querySelectorAll("#tlModelCat .tl-mcard").forEach((el) => el.classList.toggle("on", el.dataset.mv === cur));
  }
  function renderCatalog() {
    const items = catalogItems();
    $("tlModelCat").innerHTML = items.length ? items.map((o) => {
      const th = S3.thumbs.get(o.v);
      const img = th && th !== "err" ? `<img src="${th}" alt=""/>` : `<i>${th === "err" ? "⚠" : "…"}</i>`;
      return `<div class="tl-mcard" data-mv="${esc(o.v)}" title="${esc(o.n)}">${img}<span>${esc(o.n)}</span></div>`;
    }).join("") : `<div class="tl-hint">Моделей нет: импортируй .glb/.vrm в медиатеку или сделай в 05 · 3D Studio.</div>`;
    markCatalog();
  }
  async function buildThumbs() {
    const run = ++S3.thumbRun;
    const todo = catalogItems().filter((o) => !S3.thumbs.has(o.v)).slice(0, 60);
    if (!todo.length) return;
    let lib;
    try { lib = await three(); } catch (err) { setMsg("tlModelMsg", `Превью недоступны: ${err?.message || err}`, "err"); return; }
    const { THREE } = lib;
    const canvas = document.createElement("canvas");
    const r = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
    r.outputColorSpace = THREE.SRGBColorSpace;
    r.setSize(192, 128, false);
    const scene = new THREE.Scene();
    scene.background = new THREE.Color(SCENE_DEF.bg);
    scene.add(new THREE.HemisphereLight(0xffffff, 0x1a2233, 0.6));
    const key = new THREE.DirectionalLight(0xffffff, 3);
    key.position.copy(sunPos(THREE, 50, 30));
    scene.add(key);
    const cam = new THREE.PerspectiveCamera((2 * Math.atan(18 / 35 / 1.5) * 180) / Math.PI, 1.5, 0.05, 300);
    try {
      for (const o of todo) {
        if (run !== S3.thumbRun) return;
        try {
          const root = await loadGltf(modelUrl(o.v));
          const { node, height } = normalizeModel(THREE, root);
          scene.add(node);
          const base = 4.4 + 0.6 * Math.max(0, 1.7 - height);
          cam.position.set(base * 0.35, Math.max(0.6, height * 0.62), base * 0.93);
          cam.lookAt(0, height * 0.5, 0);
          r.render(scene, cam);
          S3.thumbs.set(o.v, canvas.toDataURL("image/jpeg", 0.82));
          scene.remove(node);
          disposeTree(node);
        } catch (err) {
          S3.thumbs.set(o.v, "err");
          console.warn("[07] model preview failed", o.v, err);
        }
        renderCatalog();
      }
    } finally {
      r.dispose();
      r.forceContextLoss();
    }
  }
  $("tlModelCat").addEventListener("click", (e) => {
    const card = e.target.closest(".tl-mcard");
    if (!card) return;
    $("tlModelSel").value = card.dataset.mv;
    $("tlModelSel").dispatchEvent(new Event("change"));
  });
  $("tlModelCat").addEventListener("dblclick", (e) => { if (e.target.closest(".tl-mcard")) open3d(); });

  // ---------------------------------------------------------------- storyboard: cards -> timeline
  const BOARD = { drag: null };
  const board = () => (S.proj.storyboard = S.proj.storyboard || []);
  const cardId = () => "s_" + Math.random().toString(36).slice(2, 10);
  function newCard(p) {
    return Object.assign({ id: cardId(), media: null, title: "", text: "", voice: "", dur: 3, trans: "none" }, p || {});
  }
  function renderBoard() {
    const list = board();
    const total = list.reduce((a, c) => a + (+c.dur || 0), 0);
    $("tlBoardTotal").textContent = `${list.length} карт. · примерно ${fmtDur(total)}`;
    $("tlBoardGrid").innerHTML = list.length ? list.map((c, i) => {
      const m = c.media ? media(c.media) : null;
      const thumb = m && m.thumb ? `<div class="tl-bc-img" style="background-image:url('${mediaUrl(m, "thumb")}')"></div>`
        : `<div class="tl-bc-img empty">${m ? "🎬" : "перетащи сюда файл<br>или «кадр из выделенного»"}</div>`;
      return `<div class="tl-bcard" draggable="true" data-card="${esc(c.id)}">
        <div class="tl-bc-top"><b>${i + 1}</b>
          <button type="button" data-bc="left" title="Раньше">◀</button><button type="button" data-bc="right" title="Позже">▶</button>
          <button type="button" data-bc="pick" title="Поставить кадр из выделенного в медиатеке">🖼</button>
          <button type="button" data-bc="del" title="Удалить карточку">✕</button></div>
        ${thumb}
        <input type="text" data-bf="title" placeholder="Сцена (заголовок)" value="${esc(c.title)}"/>
        <textarea data-bf="text" rows="2" placeholder="Текст на экране (субтитр)">${esc(c.text)}</textarea>
        <textarea data-bf="voice" rows="2" placeholder="Реплика для озвучки">${esc(c.voice)}</textarea>
        <div class="tl-bc-row"><label>сек <input type="number" data-bf="dur" min="0.5" max="60" step="0.5" value="${num(c.dur, 2)}"/></label>
          <select data-bf="trans" title="Переход в начале сцены">${TRANS.map((x) => `<option value="${x.id}" ${x.id === c.trans ? "selected" : ""}>${esc(x.name)}</option>`).join("")}</select></div>
      </div>`;
    }).join("") : `<div class="tl-hint">Пусто. Нажми «+ Карточка» или выдели файлы в медиатеке и «+ Из выделенных файлов».</div>`;
  }
  function openBoard() {
    pause();
    $("tlBoardVoiceSel").innerHTML = $("tlVoiceSel").innerHTML;
    openLeft("media");
    const left = document.querySelector("#tab-sequence .tl-left").getBoundingClientRect();
    const box = document.querySelector("#tlBoardModal .tl-board-box");
    box.style.left = `${Math.round(left.right + 8)}px`;
    box.style.top = `${Math.round(Math.max(8, left.top))}px`;
    $("tlBoardModal").hidden = false;
    renderBoard();
  }
  function boardChanged(structural) {
    if (structural) renderBoard();
    else $("tlBoardTotal").textContent = `${board().length} карт. · примерно ${fmtDur(board().reduce((a, c) => a + (+c.dur || 0), 0))}`;
    changed({ timeline: false, insp: false });
  }
  $("tlBoardBtn").onclick = openBoard;
  $("tlBoardClose").onclick = () => { $("tlBoardModal").hidden = true; };
  $("tlBoardAdd").onclick = () => { commit(); board().push(newCard()); boardChanged(true); };
  $("tlBoardFromSel").onclick = () => {
    const list = (S.proj.media || []).filter((m) => S.mediaSel.has(m.id) && (m.kind === "image" || m.kind === "video"));
    if (!list.length) { setMsg("tlBoardMsg", "Выдели картинки или видео в медиатеке (Ctrl+клик — несколько).", "err"); return; }
    commit();
    list.forEach((m) => board().push(newCard({ media: m.id, title: m.name.replace(/\.[a-z0-9]+$/i, "").slice(0, 60), dur: m.kind === "video" ? Math.min(60, Math.max(0.5, +m.duration.toFixed(2))) : 3 })));
    boardChanged(true);
    setMsg("tlBoardMsg", `Добавлено карточек: ${list.length}.`, "ok");
  };
  $("tlBoardFromTl").onclick = () => {
    const v1 = track("V1") || tracksOf("video")[0];
    const clips = clipsOn(v1.id).filter((c) => !c.disabled);
    if (!clips.length) { setMsg("tlBoardMsg", `На «${v1.name}» нет клипов.`, "err"); return; }
    commit();
    clips.forEach((c) => {
      const sub = S.proj.clips.find((x) => track(x.track).kind === "text" && Math.abs(x.start - c.start) < 0.05 && x.text);
      board().push(newCard({ media: c.media, title: media(c.media)?.name.slice(0, 60) || "", text: sub ? sub.text.slice(0, 600) : "", dur: +c.dur.toFixed(2), trans: c.trans }));
    });
    boardChanged(true);
    setMsg("tlBoardMsg", `Собрано из таймлайна: ${clips.length} карт.`, "ok");
  };
  const BOARD_GRID = $("tlBoardGrid");
  BOARD_GRID.addEventListener("input", (e) => {
    const el = e.target;
    const f = el.dataset.bf;
    const card = board().find((c) => c.id === el.closest("[data-card]")?.dataset.card);
    if (!f || !card) return;
    commitBurst(`board:${card.id}:${f}`);
    card[f] = f === "dur" ? clamp(+el.value || 0.5, 0.5, 60) : el.value;
    boardChanged(false);
  });
  BOARD_GRID.addEventListener("keydown", (e) => e.stopPropagation());
  BOARD_GRID.addEventListener("click", (e) => {
    const b = e.target.closest("[data-bc]");
    if (!b) return;
    const list = board();
    const i = list.findIndex((c) => c.id === b.closest("[data-card]").dataset.card);
    if (i < 0) return;
    commit();
    const act = b.dataset.bc;
    if (act === "del") list.splice(i, 1);
    else if (act === "left" && i > 0) [list[i - 1], list[i]] = [list[i], list[i - 1]];
    else if (act === "right" && i < list.length - 1) [list[i + 1], list[i]] = [list[i], list[i + 1]];
    else if (act === "pick") {
      const m = [...S.mediaSel].map(media).find((x) => x && (x.kind === "image" || x.kind === "video"));
      if (!m) { S.undo.pop(); setMsg("tlBoardMsg", "Сначала выдели картинку или видео в медиатеке.", "err"); return; }
      list[i].media = m.id;
    }
    boardChanged(true);
  });
  BOARD_GRID.addEventListener("dragstart", (e) => {
    const card = e.target.closest("[data-card]");
    if (!card || e.target.closest("input,textarea,select")) return;
    BOARD.drag = card.dataset.card;
    e.dataTransfer.setData("application/x-tl-card", BOARD.drag);
    e.dataTransfer.effectAllowed = "move";
  });
  BOARD_GRID.addEventListener("dragover", (e) => {
    if (e.target.closest("[data-card]") && (BOARD.drag || S.dragMedia)) e.preventDefault();
  });
  BOARD_GRID.addEventListener("drop", (e) => {
    const target = e.target.closest("[data-card]");
    if (!target) return;
    e.preventDefault();
    const list = board();
    const ti = list.findIndex((c) => c.id === target.dataset.card);
    const mid = e.dataTransfer.getData("application/x-tl-media") || S.dragMedia;
    if (mid && media(mid) && ["image", "video"].includes(media(mid).kind) && !BOARD.drag) {
      commit();
      list[ti].media = mid;
    } else if (BOARD.drag && BOARD.drag !== target.dataset.card) {
      commit();
      const fi = list.findIndex((c) => c.id === BOARD.drag);
      const [moved] = list.splice(fi, 1);
      list.splice(list.findIndex((c) => c.id === target.dataset.card) + (fi < ti ? 1 : 0), 0, moved);
    } else return;
    BOARD.drag = null;
    boardChanged(true);
  });
  BOARD_GRID.addEventListener("dragend", () => { BOARD.drag = null; });

  async function buildBoard() {
    const list = board().slice();
    if (!list.length) { setMsg("tlBoardMsg", "Раскадровка пустая.", "err"); return; }
    const btn = $("tlBoardBuild");
    btn.disabled = true;
    try {
      const voices = new Map();
      if ($("tlBoardVoice").checked) {
        const todo = list.filter((c) => c.voice.trim().length >= 2);
        for (const [k, c] of todo.entries()) {
          setMsg("tlBoardMsg", `Озвучиваю реплику ${k + 1} из ${todo.length}…`);
          const res = await runJob("/api/tl/tts", { slug: S.slug, text: c.voice, voice: $("tlBoardVoiceSel").value });
          if (!media(res.media.id)) S.proj.media.push(res.media);
          voices.set(c.id, res.media);
        }
      }
      commit();
      const v1 = track("V1") || tracksOf("video")[0];
      const where = $("tlBoardWhere").value;
      if (where === "replace") S.proj.clips = S.proj.clips.filter((c) => c.track !== v1.id);
      let t = where === "end" ? projDur() : where === "cursor" ? S.t : 0;
      t = snapFrame(t);
      const startAt = t;
      const made = [];
      for (const card of list) {
        const m = card.media ? media(card.media) : null;
        const voice = voices.get(card.id);
        let dur = Math.max(0.5, +card.dur || 3);
        if (voice) dur = Math.max(dur, voice.duration + 0.3);
        if (m && m.kind === "video" && m.duration > 0) dur = Math.min(dur, m.duration);
        dur = snapFrame(dur);
        if (m) {
          const trk = where === "replace" || isFree(v1.id, t, t + dur) ? v1 : freeTrack("video", t, t + dur, v1.id);
          const c = makeClip(trk.id, m.id, t, dur, { trans: made.length ? card.trans : "none", fit: "cover" });
          S.proj.clips.push(c);
          made.push(c);
        } else if (card.title.trim()) {
          made.push(addText({ text: card.title.trim(), font_size: 96, bold: true, text_y: 0.45 }, t, dur));
        }
        if ($("tlBoardSubs").checked && card.text.trim()) addText({ text: card.text.trim(), font_size: 42, box: true, text_y: 0.88 }, t, dur);
        if (voice) {
          const at = freeTrack("audio", t, t + voice.duration, "A1");
          S.proj.clips.push(makeClip(at.id, voice.id, t, Math.min(voice.duration, dur), {}));
        }
        t = snapFrame(t + dur);
      }
      S.sel = new Set(made.map((c) => c.id));
      renderMedia();
      changed();
      setTime(startAt);
      setMsg("tlBoardMsg", `Готово: ${list.length} сцен на таймлайне, ${fmtDur(t - startAt)}${voices.size ? `, озвучено реплик: ${voices.size}` : ""}.`, "ok");
    } catch (err) {
      setMsg("tlBoardMsg", `Не получилось: ${err.message}`, "err");
    } finally {
      btn.disabled = false;
    }
  }
  $("tlBoardBuild").onclick = buildBoard;

  // ---------------------------------------------------------------- recipes: one-click chains (server-side)
  const RCP = { list: [], pick: "" };
  async function loadRecipes() {
    const r = await api("/api/tl/recipes");
    if (!r.ok) return;
    RCP.list = r.recipes;
    RCP.pick = RCP.pick || (RCP.list[0] && RCP.list[0].id) || "";
    renderRecipes();
  }
  function renderRecipes() {
    $("tlRecipes").innerHTML = RCP.list.map((x) => `<button type="button" class="tl-rcp ${x.id === RCP.pick ? "on" : ""}" data-rcp="${esc(x.id)}">
      <b>${esc(x.title)}${x.needs_worker ? " ☁" : ""}</b><span>${x.graph ? `граф из workflows/ · нод: ${x.nodes} · ` : ""}${esc(x.desc)}</span></button>`).join("");
    updateRecipeSel();
  }
  function recipeImages() {
    return [...S.mediaSel].map(media).filter((m) => m && m.kind === "image");
  }
  function updateRecipeSel() {
    const el = $("tlRcpSel");
    if (!el || !S.proj) return;
    const imgs = recipeImages();
    const spec = RCP.list.find((x) => x.id === RCP.pick);
    const need = spec ? `нужно: ${spec.images[0]}${spec.images[1] !== spec.images[0] ? `–${spec.images[1]}` : ""}` : "";
    el.textContent = imgs.length ? `Выделено картинок: ${imgs.length} (${imgs.map((m) => m.name).join(", ").slice(0, 120)}) · ${need}` : `Картинки не выделены · ${need}`;
    $("tlRcpRun").disabled = !spec || imgs.length < spec.images[0] || imgs.length > spec.images[1];
  }
  $("tlRecipes").addEventListener("click", (e) => {
    const b = e.target.closest("[data-rcp]");
    if (!b) return;
    RCP.pick = b.dataset.rcp;
    renderRecipes();
  });
  function applyRecipe(res) {
    for (const m of res.media || []) if (!media(m.id)) S.proj.media.push(m);
    if (res.storyboard) {
      commit();
      if (res.aspect && S.proj.aspect !== res.aspect) { S.proj.aspect = res.aspect; syncTopbar(); }
      res.storyboard.forEach((c) => board().push(newCard(c)));
      changed();
      renderMedia();
      openBoard();
      $("tlBoardVoice").checked = true;
      $("tlBoardWhere").value = "end";
      $("tlBoardVoiceSel").value = $("tlRcpVoice").value;
      return `Формат 9:16, в раскадровку добавлено сцен: ${res.storyboard.length}. Проверь карточки и нажми «→ На таймлайн».`;
    }
    commit();
    const at = snapFrame(S.t);
    let base = null;
    const made = [];
    for (const p of res.place || []) {
      const end = at + p.at + p.dur;
      if (p.kind === "text") { made.push(addText({ text: p.text, font_size: 42, box: true, text_y: 0.88 }, at + p.at, p.dur)); continue; }
      let trk;
      if (p.kind === "audio") trk = freeTrack("audio", at + p.at, end, "A1");
      else if (p.layer === 1 && base) {
        const vids = tracksOf("video");
        trk = vids.slice(0, vids.indexOf(base)).reverse().find((t) => !t.locked && isFree(t.id, at + p.at, end)) || addTrack("video");
      } else trk = freeTrack("video", at + p.at, end, "V1");
      const extra = {};
      for (const k of ["fit", "kb_from", "kb_to"]) if (p[k] != null) extra[k] = p[k];
      const c = makeClip(trk.id, p.media, at + p.at, p.dur, extra);
      S.proj.clips.push(c);
      made.push(c);
      if (p.kind === "video" && !base) base = trk;
    }
    S.sel = new Set(made.map((c) => c.id));
    changed();
    renderMedia();
    return `Готово: на таймлайне ${made.length} клип(ов) с ${fmtTime(at)}.`;
  }
  $("tlRcpRun").onclick = async () => {
    const imgs = recipeImages();
    const btn = $("tlRcpRun");
    btn.disabled = true;
    setMsg("tlRcpMsg", "Запускаю…");
    try {
      const res = await runJob("/api/tl/recipe", {
        slug: S.slug, recipe: RCP.pick, media: imgs.map((m) => m.id), text: $("tlRcpText").value,
        voice: $("tlRcpVoice").value, route: $("tlRcpRoute").value,
      }, (j) => setMsg("tlRcpMsg", `${j.message}${j.progress > 0.02 ? ` (${Math.round(j.progress * 100)}%)` : ""}`));
      setMsg("tlRcpMsg", applyRecipe(res), "ok");
    } catch (err) {
      setMsg("tlRcpMsg", `Рецепт не выполнен: ${err.message}`, "err");
    } finally {
      updateRecipeSel();
    }
  };

  // ---------------------------------------------------------------- retouch: remove object, extend edges, upscale, smooth motion
  function fxTarget() {
    const fromBin = [...S.mediaSel].map(media).find(Boolean);
    if (fromBin) return { m: fromBin, clip: selectedClips(["video"])[0] || null };
    const c = selectedClips(["video"])[0];
    return c && media(c.media) ? { m: media(c.media), clip: c } : { m: null, clip: null };
  }
  function updateFxTarget() {
    const el = $("tlFxTarget");
    if (!el || !S.proj) return;
    const { m, clip } = fxTarget();
    el.textContent = m ? `${m.kind === "video" ? "🎬" : "🖼"} ${m.name}${m.width ? ` · ${m.width}×${m.height}` : ""}${clip ? " · клип выбран" : ""}` : "Файл не выбран — кликни картинку или видео в медиатеке";
    const img = m && m.kind === "image", vid = m && m.kind === "video";
    $("tlFxRemove").disabled = !img;
    $("tlFxOutpaint").disabled = !img;
    $("tlFxUpscale").disabled = !img;
    $("tlFxBg").disabled = !img;
    $("tlFx3d").disabled = !img;
    $("tlFxAnimate").disabled = !img;
    $("tlFxParallax").disabled = !img;
    $("tlFxSmooth").disabled = !vid;
  }
  async function runFx(body, label, path = "/api/tl/fx") {
    const { m, clip } = fxTarget();
    if (!m) return;
    const btns = ["tlFxRemove", "tlFxOutpaint", "tlFxUpscale", "tlFxSmooth", "tlFxBg", "tlFx3d", "tlFxAnimate", "tlFxParallax", "tlMaskApply"].map($);
    btns.forEach((b) => { b.disabled = true; });
    setMsg("tlFxMsg", `${label}…`);
    try {
      const res = await runJob(path, Object.assign({ slug: S.slug, media: m.id }, body), (j) => setMsg("tlFxMsg", `${j.message}${j.progress > 0.02 ? ` (${Math.round(j.progress * 100)}%)` : ""}`));
      const nm = res.media;
      if (!media(nm.id)) S.proj.media.push(nm);
      let where = "в медиатеке";
      const target = clip && clip.media === m.id ? clip : null;
      if (target && $("tlFxAsTake").checked && takeOk(target, nm)) {
        commit();
        const list = takesOf(target);
        target.takes = [...list, nm.id].filter((x, i, a) => a.indexOf(x) === i).slice(0, 12);
        useTake(target, nm.id);
        where = `версией v${target.takes.indexOf(nm.id) + 1} в клипе (сравни «⇆ Сравнить A/B»)`;
      } else changed({ timeline: false });
      S.mediaSel = new Set([nm.id]);
      renderMedia();
      const extra = (nm.fx_note ? ` · ${nm.fx_note}` : nm.fx_method ? ` · ${nm.fx_method}` : "") + (nm.cache === "hit" ? " · взято из кэша, без пересчёта" : "")
        + (nm.route_note ? ` · ${nm.route_note}` : "") + (nm.kind === "model" ? " · 3D-модель в медиатеке: открой вкладку «3D», чтобы снять облёт" : "");
      setMsg("tlFxMsg", `Готово: «${nm.name}» ${where}${extra}`, "ok");
    } catch (err) {
      setMsg("tlFxMsg", `Не получилось: ${err.message}`, "err");
    } finally {
      updateFxTarget();
      $("tlMaskApply").disabled = false;
    }
  }
  $("tlFxOutpaint").onclick = () => runFx({ op: "outpaint", aspect: $("tlFxAspect").value }, "Дорисовываю края");
  const gpuFx = (task, label, params) => runFx({ task, route: $("tlFxRoute").value, params: params || {} }, label, "/api/tl/gpu");
  $("tlFxUpscale").onclick = () => gpuFx("upscale", "Увеличиваю", { scale: 2 });
  $("tlFxBg").onclick = () => gpuFx("remove-bg", "Убираю фон");
  $("tlFx3d").onclick = () => gpuFx("image-to-3d", "Строю 3D-модель");
  $("tlFxAnimate").onclick = () => gpuFx("gen-video", "Оживляю фото", { prompt: $("tlFxAnimatePrompt").value.trim() });
  $("tlFxSmooth").onclick = () => runFx({ op: "smooth", mode: $("tlFxSmoothMode").value }, "Считаю плавность");
  $("tlFxParallax").onclick = () => runFx({ op: "parallax", seconds: Number($("tlFxParallaxSec").value) || 5 }, "Строю параллакс по глубине");
  $("tlGenRun").onclick = async () => {
    const prompt = $("tlGenPrompt").value.trim();
    if (prompt.length < 3) { setMsg("tlGenMsg", "Опиши картинку хотя бы парой слов", "err"); return; }
    const btn = $("tlGenRun");
    btn.disabled = true;
    setMsg("tlGenMsg", "Рисую…");
    try {
      const res = await runJob("/api/tl/gen2d", {
        slug: S.slug, prompt, aspect: $("tlGenAspect").value, seed: Number($("tlGenSeed").value) || 0, route: $("tlGenRoute").value,
      }, (j) => setMsg("tlGenMsg", `${j.message}${j.progress > 0.02 ? ` (${Math.round(j.progress * 100)}%)` : ""}`));
      const nm = res.media;
      if (!media(nm.id)) S.proj.media.push(nm);
      changed({ timeline: false });
      S.mediaSel = new Set([nm.id]);
      renderMedia();
      updateFxTarget();
      const extra = (nm.fx_method ? ` · ${nm.fx_method}` : "") + (nm.cache === "hit" ? " · взято из кэша, без пересчёта" : "")
        + (nm.route_note ? ` · ${nm.route_note}` : "");
      setMsg("tlGenMsg", `Готово: «${nm.name}» в медиатеке${extra}`, "ok");
    } catch (err) {
      setMsg("tlGenMsg", `Не получилось: ${err.message}`, "err");
    } finally {
      btn.disabled = false;
    }
  };

  const MASK = { drawing: false, last: null };
  function openMask() {
    const { m } = fxTarget();
    if (!m || m.kind !== "image") return;
    closeCompare();
    close3d();
    pause();
    $("tlMaskView").hidden = false;
    const img = $("tlMaskImg");
    img.onload = () => {
      const view = $("tlMaskView");
      const k = Math.min((view.clientWidth - 16) / img.naturalWidth, (view.clientHeight - 56) / img.naturalHeight);
      const w = Math.floor(img.naturalWidth * k), h = Math.floor(img.naturalHeight * k);
      const fr = $("tlMaskFrame");
      fr.style.width = `${w}px`;
      fr.style.height = `${h}px`;
      const cv = $("tlMaskCanvas");
      cv.width = img.naturalWidth;
      cv.height = img.naturalHeight;
      cv.getContext("2d").clearRect(0, 0, cv.width, cv.height);
    };
    img.src = mediaUrl(m);
  }
  function maskPoint(e) {
    const cv = $("tlMaskCanvas");
    const r = cv.getBoundingClientRect();
    return { x: ((e.clientX - r.left) / r.width) * cv.width, y: ((e.clientY - r.top) / r.height) * cv.height, k: cv.width / r.width };
  }
  function maskStroke(p) {
    const ctx = $("tlMaskCanvas").getContext("2d");
    ctx.strokeStyle = ctx.fillStyle = "rgba(255,40,80,0.55)";
    ctx.lineCap = ctx.lineJoin = "round";
    ctx.lineWidth = +$("tlMaskSize").value * p.k;
    ctx.beginPath();
    const from = MASK.last || p;
    ctx.moveTo(from.x, from.y);
    ctx.lineTo(p.x, p.y);
    ctx.stroke();
    MASK.last = p;
  }
  $("tlMaskCanvas").addEventListener("pointerdown", (e) => {
    e.preventDefault();
    $("tlMaskCanvas").setPointerCapture(e.pointerId);
    MASK.drawing = true;
    MASK.last = null;
    maskStroke(maskPoint(e));
  });
  $("tlMaskCanvas").addEventListener("pointermove", (e) => { if (MASK.drawing) maskStroke(maskPoint(e)); });
  $("tlMaskCanvas").addEventListener("pointerup", () => { MASK.drawing = false; MASK.last = null; });
  $("tlMaskClear").onclick = () => { const cv = $("tlMaskCanvas"); cv.getContext("2d").clearRect(0, 0, cv.width, cv.height); };
  $("tlMaskClose").onclick = () => { $("tlMaskView").hidden = true; };
  $("tlMaskApply").onclick = async () => {
    const mask = $("tlMaskCanvas").toDataURL("image/png");
    $("tlMaskView").hidden = true;
    await runFx({ op: "remove", mask }, "Убираю объект");
  };
  $("tlFxRemove").onclick = openMask;

  // frame-by-frame
  const frameDur = () => (+$("tlFramesHold").value || 1) / clamp(+$("tlFramesFps").value || 12, 1, 60);
  function layFrames(list) {
    if (!list.length) return;
    const d = frameDur();
    const at = S.t;
    commit();
    const t = freeTrack("video", at, at + d * list.length, "V1");
    const ids = [];
    list.forEach((m, i) => {
      const c = makeClip(t.id, m.id, at + i * d, d, { fit: "cover" });
      c.start = at + i * d;
      S.proj.clips.push(c);
      ids.push(c.id);
    });
    S.sel = new Set(ids);
    if (!$("tlOnion").checked) $("tlOnion").checked = true;
    changed();
    setMsg("tlFramesMsg", `Кадров разложено: ${list.length}, по ${d.toFixed(3)} с на «${t.name}» (${(d * list.length).toFixed(2)} с). Пробел — посмотреть.`, "ok");
  }
  $("tlFramesUploadBtn").onclick = () => $("tlFramesInput").click();
  $("tlFramesInput").addEventListener("change", async (e) => {
    const files = [...e.target.files].sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true }));
    e.target.value = "";
    if (!files.length) return;
    setMsg("tlFramesMsg", `Загружаю кадры: ${files.length}…`);
    const got = await uploadFiles(files);
    openLeft("frames");
    layFrames(got.filter((m) => m.kind === "image"));
  });
  $("tlFramesFromBinBtn").onclick = () => {
    const list = (S.proj.media || []).filter((m) => S.mediaSel.has(m.id) && m.kind === "image");
    if (!list.length) { setMsg("tlFramesMsg", "В медиатеке выдели картинки (Ctrl+клик по карточкам), потом нажми снова.", "err"); return; }
    layFrames(list);
  };
  $("tlFramesRetimeBtn").onclick = () => {
    const list = selectedClips(["video"]).sort((a, b) => a.start - b.start);
    if (!list.length) { setMsg("tlFramesMsg", "Выдели клипы кадров на таймлайне.", "err"); return; }
    const d = frameDur();
    commit();
    const byTrack = new Map();
    list.forEach((c) => { if (!byTrack.has(c.track)) byTrack.set(c.track, []); byTrack.get(c.track).push(c); });
    for (const [tid, cl] of byTrack) {
      const oldEnd = clipEnd(cl[cl.length - 1]);
      let pos = cl[0].start;
      cl.forEach((c) => { c.start = pos; c.dur = Math.min(d, srcDur(c) ? (srcDur(c) - c.in) / c.speed : d); pos += c.dur; });
      const delta = pos - oldEnd;
      const selIds = new Set(cl.map((c) => c.id));
      clipsOn(tid).forEach((c) => { if (!selIds.has(c.id) && c.start >= oldEnd - 1e-6) c.start = Math.max(0, c.start + delta); });
    }
    changed();
    setMsg("tlFramesMsg", `Новый темп: ${d.toFixed(3)} с на кадр.`, "ok");
  };

  // ---------------------------------------------------------------- preview player
  const stage = $("tlStage");
  function layoutStage() {
    if (!S.proj) return;
    const v = $("tlViewer");
    const { W, H } = dims();
    const aw = Math.max(50, v.clientWidth - 16);
    const ah = Math.max(50, v.clientHeight - 16);
    const k = Math.min(aw / W, ah / H);
    stage.style.width = `${Math.floor(W * k)}px`;
    stage.style.height = `${Math.floor(H * k)}px`;
    stage.style.background = S.proj.bg;
    renderFrame();
  }
  function clearPool() {
    for (const e of S.els.values()) {
      if (e.media && !e.media.paused) e.media.pause();
      e.wrap?.remove();
    }
    S.els.clear();
    stage.innerHTML = "";
  }
  function poolVisual(key, m) {
    let e = S.els.get(key);
    const src = mediaUrl(m);
    if (e && e.src === src) return e;
    if (e) e.wrap.remove();
    const wrap = document.createElement("div");
    wrap.className = "tl-layer";
    const zoom = document.createElement("div");
    zoom.className = "tl-zoom";
    let el;
    if (m.kind === "video") {
      el = document.createElement("video");
      el.preload = "auto";
      el.playsInline = true;
      el.muted = true;
    } else {
      el = document.createElement("img");
      el.draggable = false;
    }
    el.src = src;
    zoom.appendChild(el);
    wrap.appendChild(zoom);
    stage.appendChild(wrap);
    e = { kind: "visual", wrap, zoom, el, media: m.kind === "video" ? el : null, src };
    S.els.set(key, e);
    return e;
  }
  function poolText(key) {
    let e = S.els.get(key);
    if (e) return e;
    const wrap = document.createElement("div");
    wrap.className = "tl-text";
    stage.appendChild(wrap);
    e = { kind: "text", wrap };
    S.els.set(key, e);
    return e;
  }
  function poolAudio(key, m) {
    let e = S.els.get(key);
    const src = mediaUrl(m);
    if (e && e.src === src) return e;
    if (e && e.media) e.media.pause();
    const a = new Audio();
    a.preload = "auto";
    a.src = src;
    e = { kind: "audio", media: a, src };
    S.els.set(key, e);
    return e;
  }
  function syncMedia(el, srcT, speed, play, volume, muted) {
    if (!el) return;
    if (play) {
      if (Math.abs(el.currentTime - srcT) > 0.3) {
        try { el.currentTime = srcT; } catch { /* not seekable yet */ }
      }
      if (Math.abs(el.playbackRate - speed) > 1e-3) el.playbackRate = speed;
      el.muted = muted;
      el.volume = clamp(volume, 0, 1);
      if (el.paused) el.play().catch(() => {});
    } else {
      if (!el.paused) el.pause();
      if (Math.abs(el.currentTime - srcT) > 0.5 / fps()) {
        try { el.currentTime = srcT; } catch { /* not seekable yet */ }
      }
    }
  }

  function activeVisuals(t) {
    const out = [];
    const vtracks = tracksOf("video").filter((x) => !x.hidden).reverse();
    for (const tr of vtracks) {
      const list = clipsOn(tr.id).filter((c) => !c.disabled);
      list.forEach((c, i) => {
        const nxt = list[i + 1];
        const prev = list[i - 1];
        let ext = 0;
        if (nxt && ["dissolve", "slide_left", "slide_right", "slide_up", "slide_down"].includes(nxt.trans) && Math.abs(nxt.start - clipEnd(c)) <= frame() * 1.5) {
          ext = Math.min(nxt.trans_dur, nxt.dur);
        }
        if (t >= c.start - 1e-6 && t < clipEnd(c) + ext) {
          out.push({ c, tr, ext, prevAdj: !!prev && Math.abs(c.start - clipEnd(prev)) <= frame() * 1.5, nxt, list, idx: i });
        }
      });
    }
    return out;
  }

  function layoutVisual(e, c, m, lt, ext, extra) {
    const { W, H } = dims();
    const k = stage.clientWidth / W;
    const mw = m.width || W;
    const mh = m.height || H;
    const keep = [1 - c.crop_l - c.crop_r, 1 - c.crop_t - c.crop_b];
    const cw = mw * keep[0];
    const ch = mh * keep[1];
    const fac = c.fit === "cover" ? Math.max(W / cw, H / ch) : Math.min(W / cw, H / ch);
    const rw = cw * fac;
    const rh = ch * fac;
    const wrapW = c.fit === "cover" ? W : rw;
    const wrapH = c.fit === "cover" ? H : rh;
    const iw = rw / keep[0];
    const ih = rh / keep[1];
    let left = (W - wrapW) / 2 + c.x * W;
    let top = (H - wrapH) / 2 + c.y * H;
    left += extra.dx || 0;
    top += extra.dy || 0;
    const st = e.wrap.style;
    st.display = "block";
    st.width = `${wrapW * k}px`;
    st.height = `${wrapH * k}px`;
    st.left = `${left * k}px`;
    st.top = `${top * k}px`;
    st.transform = `rotate(${c.rotation}deg) scale(${c.scale})`;
    st.opacity = String(clamp(extra.opacity, 0, 1));
    st.zIndex = String(extra.z);
    const span = c.dur + ext;
    const z = c.kb_from + (c.kb_to - c.kb_from) * clamp(lt / span, 0, 1);
    e.zoom.style.transform = `scale(${z * (c.flip_h ? -1 : 1)}, ${z * (c.flip_v ? -1 : 1)})`;
    const es = e.el.style;
    es.width = `${iw * k}px`;
    es.height = `${ih * k}px`;
    es.left = `${((wrapW - rw) / 2 - c.crop_l * iw) * k}px`;
    es.top = `${((wrapH - rh) / 2 - c.crop_t * ih) * k}px`;
    const bright = (1 + c.brightness) * (extra.dark ?? 1);
    e.wrap.style.filter = `brightness(${bright.toFixed(3)}) contrast(${c.contrast}) saturate(${c.saturation})${lutCss(c)}`;
  }
  // Rough CSS stand-ins for the .cube looks so the preview is in the right direction; export uses the real LUT.
  const LUT_CSS = {
    dup_neutral_filmic: [1.06, 1, 0, 0],
    dup_kodak_2383: [1.12, 1.04, 0.14, -4],
    dup_obsidian_cyan: [1.12, 1.1, 0, -8],
  };
  function lutCss(c) {
    if (!c.lut || !(c.lut_mix > 0)) return "";
    const [con, sat, sep, hue] = LUT_CSS[c.lut] || [1.05, 1, 0, 0];
    const k = c.lut_mix;
    return ` contrast(${(1 + (con - 1) * k).toFixed(3)}) saturate(${(1 + (sat - 1) * k).toFixed(3)}) sepia(${(sep * k).toFixed(3)}) hue-rotate(${(hue * k).toFixed(1)}deg)`;
  }
  function voiceActive(t) {
    return S.proj.tracks.some((tr) => tr.voice && !tr.muted && clipsOn(tr.id).some((c) => !c.disabled && c.volume > 0 && t >= c.start && t < clipEnd(c)));
  }
  const DUCK_PREVIEW = { light: 0.8, medium: 0.5, strong: 0.35 };
  function trackGain(tr, t) {
    let g = tr.volume ?? 1;
    if (tr.duck && !tr.voice && voiceActive(t)) g *= DUCK_PREVIEW[S.proj.duck_strength || "medium"];
    return g;
  }

  function renderFrame() {
    if (!S.proj || !stage.clientWidth) return;
    const t = S.t;
    const used = new Set();
    const playing = S.playing && S.rate > 0;
    let z = 1;
    const vis = activeVisuals(t);
    for (const v of vis) {
      const { c, tr, ext, prevAdj, nxt } = v;
      const m = media(c.media);
      if (!m) continue;
      const key = "v:" + c.id;
      used.add(key);
      const e = poolVisual(key, m);
      const lt = t - c.start;
      let op = c.opacity;
      if (c.fade_in > 0) op *= clamp(lt / c.fade_in, 0, 1);
      if (c.fade_out > 0 && lt <= c.dur) op *= clamp((c.dur - lt) / c.fade_out, 0, 1);
      const extra = { z: z++, dx: 0, dy: 0, dark: 1 };
      if (prevAdj && c.trans === "dissolve") op *= clamp(lt / c.trans_dur, 0, 1);
      if (prevAdj && c.trans.startsWith("slide_") && lt < c.trans_dur) {
        const { W, H } = dims();
        const p = 1 - clamp(lt / c.trans_dur, 0, 1);
        if (c.trans === "slide_left") extra.dx = W * p;
        else if (c.trans === "slide_right") extra.dx = -W * p;
        else if (c.trans === "slide_up") extra.dy = H * p;
        else extra.dy = -H * p;
      }
      if (c.trans === "fadeblack") {
        const d = Math.min(c.trans_dur, c.dur / 2);
        if (lt < d) extra.dark *= clamp(lt / d, 0, 1);
      }
      if (nxt && nxt.trans === "fadeblack" && Math.abs(nxt.start - clipEnd(c)) <= frame() * 1.5) {
        const d = Math.min(nxt.trans_dur, c.dur / 2);
        if (c.dur - lt < d) extra.dark *= clamp((c.dur - lt) / d, 0, 1);
      }
      extra.opacity = op;
      layoutVisual(e, c, m, lt, ext, extra);
      if (m.kind === "video") {
        const local = clamp(lt, 0, c.dur + ext);
        const srcT = c.reverse ? c.in + Math.max(0, c.dur - local) * c.speed : c.in + local * c.speed;
        const silent = tr.muted || c.volume <= 0 || c.reverse;
        syncMedia(e.el, srcT, c.speed, playing && !c.reverse, c.volume * trackGain(tr, t), silent);
      }
    }
    if ($("tlOnion").checked && !S.playing) {
      const base = vis[0];
      if (base && base.idx > 0) {
        const pc = base.list[base.idx - 1];
        const pm = media(pc.media);
        if (pm) {
          const key = "o:" + pc.id;
          used.add(key);
          const e = poolVisual(key, pm);
          layoutVisual(e, pc, pm, pc.dur - frame(), 0, { z: z++, opacity: 0.35, dx: 0, dy: 0, dark: 1 });
          if (pm.kind === "video") syncMedia(e.el, pc.in + (pc.dur - frame()) * pc.speed, 1, false, 0, true);
        }
      }
    }
    const { H } = dims();
    const k = stage.clientWidth / dims().W;
    for (const tr of tracksOf("text").filter((x) => !x.hidden)) {
      for (const c of clipsOn(tr.id)) {
        if (c.disabled || t < c.start || t >= clipEnd(c) || !c.text.trim()) continue;
        const key = "t:" + c.id;
        used.add(key);
        const e = poolText(key);
        const lt = t - c.start;
        let op = c.opacity;
        if (c.fade_in > 0) op *= clamp(lt / c.fade_in, 0, 1);
        if (c.fade_out > 0) op *= clamp((c.dur - lt) / c.fade_out, 0, 1);
        const fs = c.font_size * (H / 720) * k;
        const st = e.wrap.style;
        st.display = "block";
        e.wrap.textContent = c.text;
        st.left = `${c.text_x * 100}%`;
        st.top = `${c.text_y * 100}%`;
        st.fontSize = `${fs}px`;
        st.fontFamily = "Arial, 'Segoe UI', sans-serif";
        st.fontWeight = c.bold ? "700" : "400";
        st.color = c.color;
        st.opacity = String(op);
        st.zIndex = String(500 + z++);
        st.webkitTextStroke = `${Math.max(0.5, 2 * k)}px #000`;
        st.paintOrder = "stroke fill";
        if (c.box) {
          const r = parseInt(c.box_color.slice(1, 3), 16), g = parseInt(c.box_color.slice(3, 5), 16), b = parseInt(c.box_color.slice(5, 7), 16);
          st.background = `rgba(${r},${g},${b},0.65)`;
          st.padding = `${18 * k}px`;
        } else {
          st.background = "transparent";
          st.padding = "0";
        }
      }
    }
    for (const tr of S.proj.tracks.filter((x) => x.kind === "audio")) {
      for (const c of clipsOn(tr.id)) {
        if (c.disabled || t < c.start || t >= clipEnd(c)) continue;
        const m = media(c.media);
        if (!m) continue;
        const key = "a:" + c.id;
        used.add(key);
        const e = poolAudio(key, m);
        const lt = t - c.start;
        let vol = c.volume * trackGain(tr, t);
        if (c.fade_in > 0) vol *= clamp(lt / c.fade_in, 0, 1);
        if (c.fade_out > 0) vol *= clamp((c.dur - lt) / c.fade_out, 0, 1);
        const srcT = c.reverse ? c.in + (c.dur - lt) * c.speed : c.in + lt * c.speed;
        syncMedia(e.media, srcT, c.speed, playing && !tr.muted && !c.reverse, vol, tr.muted);
      }
    }
    for (const [key, e] of S.els) {
      if (used.has(key)) continue;
      if (e.media && !e.media.paused) e.media.pause();
      if (e.wrap) e.wrap.style.display = "none";
    }
    let empty = stage.querySelector(".tl-empty");
    if (!S.proj.clips.length) {
      if (!empty) {
        empty = document.createElement("div");
        empty.className = "tl-empty";
        stage.appendChild(empty);
      }
      empty.textContent = "Пусто. Импортируй файлы слева и перетащи их вниз на дорожки.";
    } else if (empty) empty.remove();
    $("tlTime").textContent = `${fmtTime(t)} / ${fmtTime(projDur())}`;
    $("tlPlayBtn").textContent = S.playing ? "❚❚" : "▶";
    if (CMP.open) renderCompare(false);
  }

  function setTime(t, fromPlay) {
    S.t = clamp(t, 0, 3600 * 4);
    placePlayhead();
    renderFrame();
    if (fromPlay) {
      const sc = $("tlScroll");
      const x = S.t * S.zoom;
      if (x > sc.scrollLeft + sc.clientWidth - 40 || x < sc.scrollLeft) sc.scrollLeft = Math.max(0, x - 80);
    }
  }
  function tick() {
    if (!S.playing) return;
    const now = performance.now();
    let t = S.playFrom + ((now - S.playT0) / 1000) * S.rate;
    const io = S.inP != null && S.outP != null && S.outP > S.inP;
    const end = $("tlLoop").checked && io ? S.outP : projDur();
    if (S.rate > 0 && t >= end) {
      if ($("tlLoop").checked) {
        S.playFrom = io ? S.inP : 0;
        S.playT0 = now;
        t = S.playFrom;
      } else {
        setTime(end);
        pause();
        return;
      }
    }
    if (S.rate < 0 && t <= 0) {
      setTime(0);
      pause();
      return;
    }
    setTime(t, true);
    requestAnimationFrame(tick);
  }
  function play(rate = 1) {
    if (!S.proj.clips.length) return;
    if (rate > 0 && S.t >= projDur() - frame()) S.t = S.inP ?? 0;
    S.rate = rate;
    S.playing = true;
    S.playFrom = S.t;
    S.playT0 = performance.now();
    requestAnimationFrame(tick);
    renderFrame();
  }
  function pause() {
    if (!S.playing) return;
    S.playing = false;
    S.rate = 1;
    for (const e of S.els.values()) if (e.media && !e.media.paused) e.media.pause();
    renderFrame();
  }
  const togglePlay = () => (S.playing ? pause() : play(1));

  // ---------------------------------------------------------------- timeline render
  const tlScroll = $("tlScroll");
  const tracksEl = $("tlTracks");
  function contentWidth() {
    return Math.max(tlScroll.clientWidth, (projDur() + 30) * S.zoom, (S.t + 10) * S.zoom);
  }
  function placePlayhead() {
    $("tlPlayhead").style.left = `${S.t * S.zoom}px`;
  }
  function renderRuler(width) {
    const steps = [frame(), 0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600];
    const major = steps.find((s) => s * S.zoom >= 70) || 600;
    const minor = major / (major >= 1 ? 5 : 2);
    const r = $("tlRuler");
    let html = "";
    const total = width / S.zoom;
    for (let i = 0, tt = 0; tt <= total; i++, tt = i * minor) {
      const isMajor = Math.abs(tt / major - Math.round(tt / major)) < 1e-6;
      html += `<div class="tk ${isMajor ? "big" : "small"}" style="left:${tt * S.zoom}px"></div>`;
      if (isMajor) {
        const lbl = major < 1 ? fmtTime(tt) : `${Math.floor(tt / 60)}:${String(Math.floor(tt % 60)).padStart(2, "0")}`;
        html += `<div class="lb" style="left:${tt * S.zoom}px">${lbl}</div>`;
      }
    }
    if (S.inP != null || S.outP != null) {
      const a = S.inP ?? 0;
      const b = S.outP ?? projDur();
      html += `<div class="io" style="left:${a * S.zoom}px;width:${Math.max(0, b - a) * S.zoom}px"></div>`;
    }
    (S.proj.markers || []).forEach((mk, i) => {
      html += `<div class="mk" data-mk="${i}" style="left:${mk.t * S.zoom}px" title="${esc(mk.label || "Маркер")} — двойной клик удалит"></div>`;
    });
    r.innerHTML = html;
    r.style.width = `${width}px`;
  }
  function renderTimeline() {
    if (!S.proj) return;
    const width = contentWidth();
    $("tlContent").style.width = `${width}px`;
    renderRuler(width);
    const heads = $("tlHeads");
    heads.innerHTML = `<div class="tl-ruler-corner"></div>` + S.proj.tracks.map((t) => {
      const kindRu = { video: "видео", audio: "звук", text: "текст" }[t.kind];
      const eye = t.kind !== "audio" ? `<button type="button" data-h="hidden" class="${t.hidden ? "off" : ""}" title="${t.hidden ? "Показать" : "Скрыть"} дорожку">👁</button>` : "";
      const mute = t.kind !== "text" ? `<button type="button" data-h="muted" class="${t.muted ? "act" : ""}" title="${t.muted ? "Включить" : "Выключить"} звук">${t.muted ? "🔇" : "🔊"}</button>` : "";
      return `<div class="tl-head" data-track="${esc(t.id)}">
        <div class="tl-head-name" title="Двойной клик — переименовать">${esc(t.name)}<small>${kindRu}</small></div>
        ${eye}${mute}<button type="button" data-h="locked" class="${t.locked ? "act" : ""}" title="${t.locked ? "Разблокировать" : "Заблокировать"}">${t.locked ? "🔒" : "🔓"}</button>
        <button type="button" data-h="del" title="Удалить пустую дорожку">✕</button></div>`;
    }).join("");
    tracksEl.innerHTML = S.proj.tracks.map((t) => {
      const clips = clipsOn(t.id).map((c) => clipHtml(c, t)).join("");
      return `<div class="tl-track kind-${t.kind}" data-track="${esc(t.id)}" style="width:${width}px">${clips}</div>`;
    }).join("");
    placePlayhead();
    $("tlTimeline").classList.toggle("tl-blade", S.tool === "blade");
  }
  function clipHtml(c, t) {
    const m = c.media ? media(c.media) : null;
    const cls = t.kind === "video" ? "v" : t.kind === "audio" ? "a" : "t";
    let bg = "";
    if (t.kind === "video" && m?.thumb) bg = `background-image:url('${mediaUrl(m, "thumb")}');`;
    if (t.kind === "audio" && m?.wave && m.duration) {
      bg = `background-image:url('${mediaUrl(m, "wave")}');background-size:${(m.duration / c.speed) * S.zoom}px 100%;background-position:${(-c.in / c.speed) * S.zoom}px 0;`;
    }
    const name = t.kind === "text" ? `T: ${c.text.split("\n")[0]}` : (c.label || m?.name || "?");
    const tr = c.trans !== "none" && t.kind === "video" ? `<div class="tl-clip-tr" style="width:${Math.min(c.trans_dur, c.dur) * S.zoom}px" title="Переход: ${esc(TRANS.find((x) => x.id === c.trans)?.name || c.trans)}"></div>` : "";
    const fi = c.fade_in > 0 ? `<div class="tl-clip-fi" style="width:${Math.min(c.fade_in, c.dur) * S.zoom}px"></div>` : "";
    const fo = c.fade_out > 0 ? `<div class="tl-clip-fo" style="width:${Math.min(c.fade_out, c.dur) * S.zoom}px"></div>` : "";
    const flags = `${c.speed !== 1 ? ` · ${Math.round(c.speed * 100)}%` : ""}${c.reverse ? " · назад" : ""}`;
    return `<div class="tl-clip ${cls} ${S.sel.has(c.id) ? "sel" : ""} ${c.disabled ? "disabled" : ""} ${t.locked ? "locked" : ""}" data-cid="${esc(c.id)}"
      style="left:${c.start * S.zoom}px;width:${Math.max(3, c.dur * S.zoom)}px;${bg}" title="${esc(name)} · ${fmtDur(c.dur)}${flags}">
      ${tr}${fi}${fo}<div class="tl-clip-label">${esc(name)} · ${fmtDur(c.dur)}${flags}</div>
      <div class="tl-clip-h l"></div><div class="tl-clip-h r"></div></div>`;
  }

  // track headers
  $("tlHeads").addEventListener("click", (e) => {
    const b = e.target.closest("button");
    const head = e.target.closest(".tl-head");
    if (!b || !head) return;
    const t = track(head.dataset.track);
    const h = b.dataset.h;
    if (h === "del") {
      if (clipsOn(t.id).length) { alert("На дорожке есть клипы — сначала удали или перенеси их."); return; }
      if (tracksOf(t.kind).length <= 1) { alert("Это последняя дорожка такого типа."); return; }
      commit();
      S.proj.tracks = S.proj.tracks.filter((x) => x !== t);
    } else {
      commit();
      t[h] = !t[h];
    }
    changed();
  });
  $("tlHeads").addEventListener("dblclick", (e) => {
    const head = e.target.closest(".tl-head");
    if (!head || e.target.closest("button")) return;
    const t = track(head.dataset.track);
    const name = prompt("Название дорожки", t.name);
    if (name && name.trim()) { commit(); t.name = name.trim().slice(0, 40); changed(); }
  });
  tlScroll.addEventListener("scroll", () => { $("tlHeads").scrollTop = tlScroll.scrollTop; });

  // ---------------------------------------------------------------- timeline interaction
  const timeAtX = (clientX) => {
    const r = tracksEl.getBoundingClientRect();
    return Math.max(0, (clientX - r.left) / S.zoom);
  };
  const trackAtY = (clientY) => {
    for (const row of tracksEl.children) {
      const r = row.getBoundingClientRect();
      if (clientY >= r.top && clientY < r.bottom) return track(row.dataset.track);
    }
    return null;
  };
  let snapLine = null;
  function showSnap(t) {
    if (t == null) { snapLine?.remove(); snapLine = null; return; }
    if (!snapLine) {
      snapLine = document.createElement("div");
      snapLine.className = "tl-snapline";
      $("tlContent").appendChild(snapLine);
    }
    snapLine.style.left = `${t * S.zoom}px`;
  }
  function snapPoints(exclude) {
    const pts = [0, S.t];
    S.proj.clips.forEach((c) => { if (!exclude.has(c.id)) pts.push(c.start, clipEnd(c)); });
    (S.proj.markers || []).forEach((m) => pts.push(m.t));
    if (S.inP != null) pts.push(S.inP);
    if (S.outP != null) pts.push(S.outP);
    return pts;
  }
  function bestSnap(values, pts) {
    if (!S.snap) return null;
    const thr = 8 / S.zoom;
    let best = null;
    for (const v of values) for (const p of pts) {
      const d = p - v;
      if (Math.abs(d) <= thr && (!best || Math.abs(d) < Math.abs(best.d))) best = { d, at: p };
    }
    return best;
  }
  const kindFits = (c, t) => {
    const ck = track(c.track).kind;
    if (ck === "text") return t.kind === "text";
    if (ck === "audio") return t.kind === "audio";
    return t.kind === "video";
  };

  function startScrub(e) {
    pause();
    setTime(snapFrame(timeAtX(e.clientX)));
    const move = (ev) => setTime(snapFrame(timeAtX(ev.clientX)));
    const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); renderRuler(contentWidth()); };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  }
  $("tlRuler").addEventListener("pointerdown", (e) => {
    const mk = e.target.closest(".mk");
    if (mk) { setTime(S.proj.markers[+mk.dataset.mk].t); return; }
    startScrub(e);
  });
  $("tlRuler").addEventListener("dblclick", (e) => {
    const mk = e.target.closest(".mk");
    if (!mk) return;
    commit();
    S.proj.markers.splice(+mk.dataset.mk, 1);
    changed();
  });
  document.querySelector("#tlPlayhead .tl-playhead-knob").addEventListener("pointerdown", (e) => { e.stopPropagation(); startScrub(e); });

  tracksEl.addEventListener("pointerdown", (e) => {
    if (e.button !== 0) return;
    hideMenu();
    $("tlApp").focus({ preventScroll: true });
    const clipEl = e.target.closest(".tl-clip");
    if (!clipEl) {
      if (!e.shiftKey && !e.ctrlKey) S.sel.clear();
      renderTimeline();
      renderInspector();
      startScrub(e);
      return;
    }
    const c = clipById(clipEl.dataset.cid);
    const t = track(c.track);
    if (S.tool === "blade") {
      if (t.locked) return;
      const at = snapFrame(timeAtX(e.clientX));
      commit();
      if (splitClip(c, at)) changed();
      else S.undo.pop();
      return;
    }
    const handle = e.target.closest(".tl-clip-h");
    if (e.ctrlKey || e.metaKey || e.shiftKey) {
      if (S.sel.has(c.id)) S.sel.delete(c.id);
      else S.sel.add(c.id);
      renderTimeline();
      renderInspector();
      return;
    }
    if (!S.sel.has(c.id)) S.sel = new Set([c.id]);
    renderTimeline();
    renderInspector();
    if (t.locked) return;
    const x0 = e.clientX;
    const moving = selectedClips().filter((x) => !track(x.track).locked);
    const orig = new Map(moving.map((x) => [x.id, { start: x.start, dur: x.dur, in: x.in, track: x.track }]));
    const pts = snapPoints(new Set(moving.map((x) => x.id)));
    const o = orig.get(c.id);
    let moved = false;
    const mode = handle ? (handle.classList.contains("l") ? "trimL" : "trimR") : "move";
    const onMove = (ev) => {
      const px = ev.clientX - x0;
      if (!moved && Math.abs(px) < 3 && mode === "move" && !trackChanged(ev)) return;
      if (!moved) { commit(); moved = true; }
      let dt = px / S.zoom;
      if (mode === "move") {
        const sn = bestSnap([o.start + dt, o.start + o.dur + dt], pts);
        if (sn) dt += sn.d;
        showSnap(sn ? sn.at : null);
        const minStart = Math.min(...moving.map((x) => orig.get(x.id).start));
        dt = Math.max(dt, -minStart);
        moving.forEach((x) => { x.start = snapFrame(orig.get(x.id).start + dt); });
        if (moving.length === 1) {
          const tt = trackAtY(ev.clientY);
          if (tt && !tt.locked && kindFits(c, tt)) c.track = tt.id;
        }
      } else if (mode === "trimL") {
        let ns = o.start + dt;
        const sn = bestSnap([ns], pts);
        if (sn) ns += sn.d;
        showSnap(sn ? sn.at : null);
        const sd = srcDur(c);
        const minS = sd ? o.start - o.in / c.speed : 0;
        ns = clamp(ns, Math.max(0, minS), o.start + o.dur - frame());
        ns = snapFrame(ns);
        c.start = ns;
        c.dur = o.dur - (ns - o.start);
        if (sd) c.in = Math.max(0, o.in + (ns - o.start) * c.speed);
      } else {
        let ne = o.start + o.dur + dt;
        const sn = bestSnap([ne], pts);
        if (sn) ne += sn.d;
        showSnap(sn ? sn.at : null);
        const sd = srcDur(c);
        const maxD = sd ? (sd - c.in) / c.speed : 3600;
        c.dur = snapFrame(clamp(ne - o.start, frame(), maxD));
      }
      renderTimeline();
      renderFrame();
    };
    const trackChanged = (ev) => moving.length === 1 && trackAtY(ev.clientY)?.id !== o.track;
    const onUp = () => {
      window.removeEventListener("pointermove", onMove);
      window.removeEventListener("pointerup", onUp);
      showSnap(null);
      if (moved) changed();
    };
    window.addEventListener("pointermove", onMove);
    window.addEventListener("pointerup", onUp);
  });
  tracksEl.addEventListener("dblclick", (e) => {
    const clipEl = e.target.closest(".tl-clip");
    if (!clipEl) return;
    const c = clipById(clipEl.dataset.cid);
    setTime(Math.max(S.t, c.start));
    document.querySelector("#tlInspector input, #tlInspector textarea")?.focus();
  });

  // drag & drop from media bin / transitions / OS files
  tracksEl.addEventListener("dragover", (e) => {
    const row = e.target.closest(".tl-track");
    const types = e.dataTransfer.types;
    if (!row || !(S.dragMedia || S.dragTrans || types.includes("Files"))) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
    tracksEl.querySelectorAll(".tl-track.drop").forEach((x) => x !== row && x.classList.remove("drop"));
    row.classList.add("drop");
  });
  tracksEl.addEventListener("dragleave", (e) => {
    const row = e.target.closest(".tl-track");
    if (row && !row.contains(e.relatedTarget)) row.classList.remove("drop");
  });
  tracksEl.addEventListener("drop", async (e) => {
    const row = e.target.closest(".tl-track");
    tracksEl.querySelectorAll(".tl-track.drop").forEach((x) => x.classList.remove("drop"));
    if (!row) return;
    e.preventDefault();
    const t = track(row.dataset.track);
    const at = snapFrame(timeAtX(e.clientX));
    const transId = e.dataTransfer.getData("application/x-tl-trans") || S.dragTrans;
    if (transId) {
      const clipEl = e.target.closest(".tl-clip");
      const c = clipEl && clipById(clipEl.dataset.cid);
      if (!c || track(c.track).kind !== "video") { alert("Брось переход прямо на видеоклип."); return; }
      commit();
      c.trans = transId;
      c.trans_dur = +$("tlTransDur").value || 0.5;
      S.sel = new Set([c.id]);
      changed();
      return;
    }
    let list = [];
    const mid = e.dataTransfer.getData("application/x-tl-media") || S.dragMedia;
    if (mid) list = [media(mid)].filter(Boolean);
    else if (e.dataTransfer.files.length) list = await uploadFiles(e.dataTransfer.files);
    if (!list.length) return;
    commit();
    let pos = at;
    const ids = [];
    for (const m of list) {
      if (m.kind === "model") { placeMedia(m, pos); continue; }
      const want = m.kind === "audio" ? "audio" : "video";
      let tid = t.id;
      if (t.locked || (t.kind !== want && !(t.kind === "audio" && m.kind === "video" && m.has_audio))) {
        tid = freeTrack(want, pos, pos + defaultDur(m)).id;
      }
      const c = placeMedia(m, pos, { trackId: tid });
      if (t.kind === "audio" && m.kind === "video") c.label = `Звук: ${m.name}`;
      ids.push(c.id);
      pos = clipEnd(c);
    }
    S.sel = new Set(ids);
    S.dragMedia = null;
    changed();
  });

  // ---------------------------------------------------------------- editing ops
  function splitClip(c, at) {
    if (at <= c.start + frame() / 2 || at >= clipEnd(c) - frame() / 2) return null;
    const leftDur = at - c.start;
    const right = Object.assign({}, c, { id: uid(), start: at, dur: clipEnd(c) - at, trans: "none", fade_in: 0 });
    if (srcDur(c)) {
      if (c.reverse) c.in = c.in + right.dur * c.speed;
      else right.in = c.in + leftDur * c.speed;
    }
    c.dur = leftDur;
    c.fade_out = 0;
    S.proj.clips.push(right);
    return right;
  }
  function splitAtPlayhead(all) {
    let list = all ? [] : selectedClips().filter((c) => c.start < S.t && clipEnd(c) > S.t);
    if (!list.length) list = S.proj.clips.filter((c) => c.start < S.t && clipEnd(c) > S.t);
    list = list.filter((c) => !track(c.track).locked);
    if (!list.length) return;
    commit();
    const made = list.map((c) => splitClip(c, snapFrame(S.t))).filter(Boolean);
    if (!made.length) { S.undo.pop(); return; }
    S.sel = new Set(made.map((c) => c.id));
    changed();
  }
  function deleteSelected(ripple) {
    const list = selectedClips().filter((c) => !track(c.track).locked);
    if (!list.length) return;
    commit();
    const ids = new Set(list.map((c) => c.id));
    if (ripple) {
      list.sort((a, b) => b.start - a.start).forEach((c) => {
        S.proj.clips.forEach((o) => { if (o.track === c.track && !ids.has(o.id) && o.start >= clipEnd(c) - 1e-6) o.start = Math.max(0, o.start - c.dur); });
      });
    }
    S.proj.clips = S.proj.clips.filter((c) => !ids.has(c.id));
    S.sel.clear();
    changed();
  }
  function rippleTrim(side) {
    let c = selectedClips().find((x) => x.start < S.t && clipEnd(x) > S.t);
    if (!c) c = S.proj.clips.find((x) => x.start < S.t && clipEnd(x) > S.t && !track(x.track).locked);
    if (!c) return;
    commit();
    if (side === "start") {
      const d = snapFrame(S.t) - c.start;
      if (srcDur(c) && !c.reverse) c.in += d * c.speed;
      c.dur -= d;
      S.proj.clips.forEach((o) => { if (o.track === c.track && o.id !== c.id && o.start >= clipEnd(c) + d - 1e-6) o.start -= d; });
    } else {
      const d = clipEnd(c) - snapFrame(S.t);
      const oldEnd = clipEnd(c);
      c.dur -= d;
      if (srcDur(c) && c.reverse) c.in += d * c.speed;
      S.proj.clips.forEach((o) => { if (o.track === c.track && o.id !== c.id && o.start >= oldEnd - 1e-6) o.start -= d; });
      setTime(clipEnd(c));
    }
    changed();
  }
  function copySel() {
    const list = selectedClips();
    if (!list.length) return false;
    const t0 = Math.min(...list.map((c) => c.start));
    S.clipboard = list.map((c) => Object.assign({}, c, { start: c.start - t0 }));
    return true;
  }
  function paste(at) {
    if (!S.clipboard?.length) return;
    commit();
    const ids = [];
    S.clipboard.forEach((c) => {
      const tid = track(c.track) ? c.track : freeTrack(c.text !== undefined && !c.media ? "text" : "video", at, at + c.dur).id;
      const n = Object.assign({}, c, { id: uid(), track: tid, start: snapFrame(at + c.start) });
      S.proj.clips.push(n);
      ids.push(n.id);
    });
    S.sel = new Set(ids);
    changed();
  }
  function duplicateSel() {
    const list = selectedClips();
    if (!list.length) return;
    const t1 = Math.max(...list.map(clipEnd));
    copySel();
    paste(t1);
  }
  function detachAudio() {
    const list = selectedClips(["video"]).filter((c) => media(c.media)?.has_audio);
    if (!list.length) { alert("Выдели видеоклип со звуком."); return; }
    commit();
    const ids = [];
    list.forEach((c) => {
      const t = freeTrack("audio", c.start, clipEnd(c), "A2");
      const a = makeClip(t.id, c.media, c.start, c.dur, { in: c.in, speed: c.speed, reverse: c.reverse, volume: c.volume || 1, label: `Звук: ${media(c.media).name}` });
      a.start = c.start;
      S.proj.clips.push(a);
      c.volume = 0;
      ids.push(a.id);
    });
    S.sel = new Set(ids);
    changed();
  }
  function toggleMarker() {
    commit();
    const i = S.proj.markers.findIndex((m) => Math.abs(m.t - S.t) < frame());
    if (i >= 0) S.proj.markers.splice(i, 1);
    else S.proj.markers.push({ t: snapFrame(S.t), label: `Маркер ${S.proj.markers.length + 1}` });
    changed();
  }
  function editPoints() {
    const pts = new Set([0]);
    S.proj.clips.forEach((c) => { pts.add(+c.start.toFixed(4)); pts.add(+clipEnd(c).toFixed(4)); });
    return [...pts].sort((a, b) => a - b);
  }
  function setZoom(z, keepT) {
    const anchor = keepT ?? S.t;
    const sc = tlScroll;
    const before = anchor * S.zoom - sc.scrollLeft;
    S.zoom = clamp(z, 8, 400);
    $("tlZoom").value = String(Math.round(S.zoom));
    renderTimeline();
    sc.scrollLeft = Math.max(0, anchor * S.zoom - before);
  }
  function zoomFit() {
    const d = projDur() || 10;
    setZoom((tlScroll.clientWidth - 40) / d);
    tlScroll.scrollLeft = 0;
  }
  function setTool(name) {
    S.tool = name;
    document.querySelectorAll(".tl-tool[data-tool]").forEach((b) => b.classList.toggle("on", b.dataset.tool === name));
    renderTimeline();
  }

  // context menu
  const menu = $("tlCtxMenu");
  function hideMenu() { menu.hidden = true; }
  function showMenu(x, y, items) {
    menu.innerHTML = items.map((it, i) => (it ? `<button type="button" data-i="${i}">${esc(it[0])}<kbd>${esc(it[1] || "")}</kbd></button>` : "<hr style='border:0;border-top:1px solid var(--line);margin:3px 0;'>")).join("");
    menu.hidden = false;
    const r = menu.getBoundingClientRect();
    menu.style.left = `${Math.min(x, innerWidth - r.width - 6)}px`;
    menu.style.top = `${Math.min(y, innerHeight - r.height - 6)}px`;
    menu.onclick = (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      hideMenu();
      items[+b.dataset.i][2]();
    };
  }
  tracksEl.addEventListener("contextmenu", (e) => {
    e.preventDefault();
    const clipEl = e.target.closest(".tl-clip");
    const at = snapFrame(timeAtX(e.clientX));
    if (clipEl) {
      const c = clipById(clipEl.dataset.cid);
      if (!S.sel.has(c.id)) { S.sel = new Set([c.id]); renderTimeline(); renderInspector(); }
      showMenu(e.clientX, e.clientY, [
        ["Разрезать здесь", "B", () => { commit(); if (splitClip(c, at)) changed(); else S.undo.pop(); }],
        ["Разрезать по курсору", "Ctrl+K", () => splitAtPlayhead(false)],
        ["Дублировать", "Ctrl+D", duplicateSel],
        ["Копировать", "Ctrl+C", copySel],
        ["Вставить на курсор", "Ctrl+V", () => paste(S.t)],
        null,
        ["Отделить звук", "", detachAudio],
        [c.disabled ? "Включить клип" : "Выключить клип", "Shift+E", () => { commit(); selectedClips().forEach((x) => { x.disabled = !c.disabled; }); changed(); }],
        null,
        ["Удалить", "Delete", () => deleteSelected(false)],
        ["Удалить со сдвигом", "Shift+Del", () => deleteSelected(true)],
      ]);
    } else {
      const t = trackAtY(e.clientY);
      showMenu(e.clientX, e.clientY, [
        ["Вставить сюда", "Ctrl+V", () => paste(at)],
        ["Маркер сюда", "M", () => { setTime(at); toggleMarker(); }],
        t ? [`Удалить дорожку «${t.name}»`, "", () => { if (clipsOn(t.id).length || tracksOf(t.kind).length <= 1) { alert("Удалить можно только пустую и не последнюю дорожку своего типа."); return; } commit(); S.proj.tracks = S.proj.tracks.filter((x) => x !== t); changed(); }] : null,
      ].filter((x) => x !== undefined));
    }
  });
  document.addEventListener("pointerdown", (e) => { if (!menu.hidden && !menu.contains(e.target)) hideMenu(); });

  // ---------------------------------------------------------------- inspector
  const insp = $("tlInspector");
  const num = (v, d = 3) => +(+v).toFixed(d);
  function propRow(label, key, o) {
    const scale = o.scale || 1;
    const v = o.get ? o.get() : o.target[key];
    if (o.type === "check") return `<label class="tl-prop wide"><span>${esc(label)}</span><span><input type="checkbox" data-k="${key}" ${v ? "checked" : ""}/></span></label>`;
    if (o.type === "select") return `<label class="tl-prop wide"><span>${esc(label)}</span><select data-k="${key}">${o.options.map(([val, n]) => `<option value="${esc(val)}" ${String(val) === String(v) ? "selected" : ""}>${esc(n)}</option>`).join("")}</select></label>`;
    if (o.type === "color") return `<label class="tl-prop wide"><span>${esc(label)}</span><input type="color" data-k="${key}" value="${esc(v)}"/></label>`;
    if (o.type === "textarea") return `<label class="tl-prop wide" style="align-items:start;"><span>${esc(label)}</span><textarea data-k="${key}" rows="3">${esc(v)}</textarea></label>`;
    if (o.type === "number") return `<label class="tl-prop wide"><span>${esc(label)}</span><input type="number" data-k="${key}" data-scale="${scale}" min="${o.min}" max="${o.max}" step="${o.step}" value="${num(v * scale)}"/></label>`;
    return `<label class="tl-prop"><span>${esc(label)}</span><input type="range" data-k="${key}" data-scale="${scale}" min="${o.min}" max="${o.max}" step="${o.step}" value="${num(v * scale)}"/><input type="number" data-k="${key}" data-scale="${scale}" min="${o.min}" max="${o.max}" step="${o.step}" value="${num(v * scale)}"/></label>`;
  }
  const sec = (title, body, open = true) => `<details class="tl-sec" ${open ? "open" : ""}><summary>${esc(title)}</summary>${body}</details>`;

  function renderInspector() {
    if (!S.proj) return;
    updateFxTarget();
    const list = selectedClips();
    if (!list.length) {
      $("tlInspTitle").textContent = "Свойства проекта";
      const p = S.proj;
      insp.innerHTML = sec("Проект", [
        propRow("Цвет фона", "bg", { type: "color", target: p }),
        `<div class="tl-hint">Длительность: <b>${fmtTime(projDur())}</b> · клипов: ${p.clips.length} · файлов: ${p.media.length}<br>
         Кадр: ${dims().W}×${dims().H}, ${p.fps} кадр/с. Формат и качество меняются сверху.</div>`,
      ].join("")) + sec("Как работать", `<div class="tl-hint">1. Слева «+ Импорт файлов» (картинки, видео, звук, 3D).<br>
        2. Перетащи карточку вниз на дорожку.<br>3. Клик по клипу открывает его настройки здесь.<br>
        4. Края клипа тянутся мышкой (обрезка), сам клип перетаскивается.<br>5. Пробел запускает просмотр, «⬇ Экспорт» собирает MP4.<br>
        Правый клик по клипу — меню. Все клавиши: кнопка «⌨ Клавиши».</div>`);
      bindInspector(p, true);
      return;
    }
    if (list.length > 1) {
      $("tlInspTitle").textContent = `Выбрано клипов: ${list.length}`;
      insp.innerHTML = sec("Сразу для всех", `
        <label class="tl-prop wide"><span>Длина каждого, с</span><input type="number" id="tlMultiDur" min="0.04" step="0.1" value="${num(list[0].dur, 2)}"/></label>
        <button class="tl-btn" type="button" id="tlMultiDurBtn">Задать длину и сдвинуть подряд</button>
        <label class="tl-prop wide"><span>Переход</span><select id="tlMultiTrans">${TRANS.map((x) => `<option value="${x.id}">${esc(x.name)}</option>`).join("")}</select></label>
        <button class="tl-btn" type="button" id="tlMultiTransBtn">Поставить переход</button>
        <div class="tl-row"><button class="tl-btn" type="button" id="tlMultiDel">Удалить выбранные</button></div>
        <div class="tl-hint">Цвет и движение для всех сразу — во вкладке «Эффекты» слева.</div>`);
      $("tlMultiDurBtn").onclick = () => {
        const d = Math.max(frame(), +$("tlMultiDur").value || 1);
        commit();
        const byTrack = new Map();
        list.sort((a, b) => a.start - b.start).forEach((c) => { if (!byTrack.has(c.track)) byTrack.set(c.track, []); byTrack.get(c.track).push(c); });
        for (const cl of byTrack.values()) {
          let pos = cl[0].start;
          cl.forEach((c) => { c.start = pos; c.dur = srcDur(c) ? Math.min(d, (srcDur(c) - c.in) / c.speed) : d; pos += c.dur; });
        }
        changed();
      };
      $("tlMultiTransBtn").onclick = () => { commit(); list.forEach((c) => { if (track(c.track).kind === "video") c.trans = $("tlMultiTrans").value; }); changed(); };
      $("tlMultiDel").onclick = () => deleteSelected(false);
      return;
    }
    const c = list[0];
    const t = track(c.track);
    const m = c.media ? media(c.media) : null;
    $("tlInspTitle").textContent = t.kind === "text" ? "Текст" : (m ? m.name : "Клип");
    const sd = srcDur(c);
    let html = sec("Клип", [
      propRow("Начало, с", "start", { type: "number", min: 0, max: 14400, step: 0.04, target: c }),
      propRow("Длина, с", "dur", { type: "number", min: 0.04, max: sd ? num((sd - c.in) / c.speed, 3) : 14400, step: 0.04, target: c }),
      sd ? propRow("С какой секунды исходника", "in", { type: "number", min: 0, max: num(sd, 3), step: 0.04, target: c }) : "",
      sd ? propRow("Скорость, %", "speed", { min: 25, max: 400, step: 5, scale: 100, target: c }) : "",
      sd ? propRow("Задом наперёд", "reverse", { type: "check", target: c }) : "",
      propRow("Выключен", "disabled", { type: "check", target: c }),
      sd ? `<div class="tl-hint">Исходник ${fmtDur(sd)}. Края клипа на таймлайне тоже тянутся мышкой.</div>` : "",
    ].join(""));
    if (m) html += sec("Версии сцены (дубли)", takesHtml(c), (c.takes || []).length > 1);
    if (t.kind === "text") {
      html += sec("Текст", [
        propRow("Надпись", "text", { type: "textarea", target: c }),
        propRow("Размер", "font_size", { min: 8, max: 300, step: 1, target: c }),
        propRow("Цвет", "color", { type: "color", target: c }),
        propRow("Жирный", "bold", { type: "check", target: c }),
        propRow("Плашка", "box", { type: "check", target: c }),
        propRow("Цвет плашки", "box_color", { type: "color", target: c }),
        propRow("По горизонтали, %", "text_x", { min: 0, max: 100, step: 1, scale: 100, target: c }),
        propRow("По вертикали, %", "text_y", { min: 0, max: 100, step: 1, scale: 100, target: c }),
        propRow("Прозрачность, %", "opacity", { min: 0, max: 100, step: 1, scale: 100, target: c }),
      ].join(""));
    }
    if (t.kind === "video") {
      html += sec("Положение и размер", [
        propRow("Вписать", "fit", { type: "select", options: [["contain", "целиком (с полосами)"], ["cover", "на весь кадр (обрезать)"]], target: c }),
        propRow("Масштаб, %", "scale", { min: 5, max: 400, step: 1, scale: 100, target: c }),
        propRow("Сдвиг X, %", "x", { min: -100, max: 100, step: 1, scale: 100, target: c }),
        propRow("Сдвиг Y, %", "y", { min: -100, max: 100, step: 1, scale: 100, target: c }),
        propRow("Поворот, °", "rotation", { min: -180, max: 180, step: 1, target: c }),
        propRow("Отразить ↔", "flip_h", { type: "check", target: c }),
        propRow("Отразить ↕", "flip_v", { type: "check", target: c }),
        propRow("Прозрачность, %", "opacity", { min: 0, max: 100, step: 1, scale: 100, target: c }),
      ].join(""));
      html += sec("Обрезка краёв", [
        propRow("Слева, %", "crop_l", { min: 0, max: 45, step: 1, scale: 100, target: c }),
        propRow("Справа, %", "crop_r", { min: 0, max: 45, step: 1, scale: 100, target: c }),
        propRow("Сверху, %", "crop_t", { min: 0, max: 45, step: 1, scale: 100, target: c }),
        propRow("Снизу, %", "crop_b", { min: 0, max: 45, step: 1, scale: 100, target: c }),
      ].join(""), false);
      html += sec("Движение камеры (наезд)", [
        propRow("Зум в начале, %", "kb_from", { min: 100, max: 300, step: 1, scale: 100, target: c }),
        propRow("Зум в конце, %", "kb_to", { min: 100, max: 300, step: 1, scale: 100, target: c }),
      ].join(""), false);
      html += sec("Цвет", [
        propRow("Яркость", "brightness", { min: -100, max: 100, step: 1, scale: 100, target: c }),
        propRow("Контраст, %", "contrast", { min: 0, max: 300, step: 1, scale: 100, target: c }),
        propRow("Насыщенность, %", "saturation", { min: 0, max: 300, step: 1, scale: 100, target: c }),
      ].join(""), false);
      html += sec("LUT (цветовой стиль)", [
        propRow("Стиль", "lut", { type: "select", options: [["", "без LUT"], ...(S.luts || []).map((l) => [l.id, l.label])], target: c }),
        c.lut ? propRow("Сила, %", "lut_mix", { min: 0, max: 100, step: 1, scale: 100, target: c }) : "",
        c.lut ? `<button class="tl-btn" type="button" id="tlLutPrev" title="ffmpeg применит настоящий .cube к кадру под курсором">Точный кадр: до / после</button><span class="tl-msg" id="tlLutMsg"></span>` : "",
        `<div class="tl-hint">LUT — файл .cube из assets/luts (свои тоже можно положить туда). В просмотре цвет примерный, в экспорте — точный. Кнопка «Точный кадр» показывает реальный результат шторкой.</div>`,
      ].join(""), !!c.lut);
      html += sec("Переход в начале клипа", [
        propRow("Тип", "trans", { type: "select", options: TRANS.map((x) => [x.id, x.name]), target: c }),
        propRow("Длительность, с", "trans_dur", { min: 0.05, max: 5, step: 0.05, target: c }),
        `<div class="tl-hint">Наплыв и сдвиг работают, когда клип стоит вплотную к предыдущему на этой же дорожке.</div>`,
      ].join(""), c.trans !== "none");
    }
    html += sec("Появление / исчезновение", [
      propRow("Появление, с", "fade_in", { min: 0, max: 10, step: 0.05, target: c }),
      propRow("Исчезновение, с", "fade_out", { min: 0, max: 10, step: 0.05, target: c }),
    ].join(""), c.fade_in > 0 || c.fade_out > 0);
    if (t.kind === "audio" || (t.kind === "video" && m?.has_audio)) {
      html += sec("Звук", [
        propRow("Громкость, %", "volume", { min: 0, max: 400, step: 1, scale: 100, target: c }),
        `<div class="tl-hint">Выше 100% усиливает при экспорте (в просмотре слышно максимум 100%).</div>`,
      ].join(""));
    }
    html += `<div class="tl-row"><button class="tl-btn" type="button" id="tlInspDel">Удалить клип</button><button class="tl-btn" type="button" id="tlInspDup">Дублировать</button></div>`;
    insp.innerHTML = html;
    bindInspector(c, false);
    bindTakes(c);
    const lp = $("tlLutPrev");
    if (lp) lp.onclick = async () => {
      lp.disabled = true;
      setMsg("tlLutMsg", "ffmpeg считает кадр…");
      const local = clamp(S.t - c.start, 0, c.dur);
      const r = await api("/api/tl/lut-preview", { slug: S.slug, media: c.media, at: c.in + local * c.speed, lut: c.lut, mix: c.lut_mix });
      lp.disabled = false;
      if (!r.ok) { setMsg("tlLutMsg", r.error, "err"); return; }
      setMsg("tlLutMsg", "");
      const name = (S.luts || []).find((l) => l.id === c.lut)?.label || c.lut;
      openStaticCompare(r.before, r.after, `A = без LUT · B = ${name} ${Math.round(c.lut_mix * 100)}% (точно как в экспорте)`);
    };
    $("tlInspDel").onclick = () => deleteSelected(false);
    $("tlInspDup").onclick = duplicateSel;
  }

  // ---------------------------------------------------------------- versions (takes) + A/B compare
  const takesOf = (c) => ((c.takes || []).length ? c.takes : [c.media]).filter((id) => media(id));
  const takeOk = (c, m) => (track(c.track).kind === "audio" ? ["audio", "video"] : ["image", "video"]).includes(m.kind);
  function takesHtml(c) {
    const list = takesOf(c);
    const rows = list.map((id, i) => {
      const m = media(id);
      const thumb = m.thumb ? `<i style="background-image:url('${mediaUrl(m, "thumb")}')"></i>` : `<i>${m.kind === "audio" ? "🎵" : "🖼"}</i>`;
      return `<div class="tl-take ${id === c.media ? "on" : ""}" data-take="${esc(id)}" title="${esc(m.name)}">
        ${thumb}<b>v${i + 1}</b><span>${esc(m.name)}</span>
        ${id === c.media ? `<em>в монтаже</em>` : `<button type="button" data-take-use="${esc(id)}" title="Поставить эту версию в монтаж">Взять</button><button type="button" data-take-del="${esc(id)}" title="Убрать из версий (файл останется в медиатеке)">✕</button>`}
      </div>`;
    }).join("");
    const canAdd = [...S.mediaSel].some((id) => id !== c.media && media(id) && takeOk(c, media(id)) && !list.includes(id));
    return `${rows}
      <div class="tl-row">
        <button class="tl-btn" type="button" id="tlTakeAdd" ${canAdd ? "" : "disabled"} title="Выдели файл(ы) в медиатеке слева, потом нажми">+ Версия из медиатеки</button>
        <button class="tl-btn" type="button" id="tlTakeCmp" ${list.length > 1 ? "" : "disabled"} title="Сравнить версии в окне просмотра">⇆ Сравнить A/B</button>
      </div>
      <div class="tl-hint">Положи в один клип несколько вариантов (v1, v2, v3…) и переключай одним кликом — место, длина и эффекты клипа сохраняются. ${canAdd ? "" : "Чтобы добавить версию, выдели файл в медиатеке."}</div>`;
  }
  function useTake(c, id) {
    const m = media(id);
    if (!m) return;
    commit();
    if (!(c.takes || []).length) c.takes = [c.media];
    c.media = id;
    if ((m.kind === "video" || m.kind === "audio") && m.duration > 0) {
      c.in = Math.min(c.in, Math.max(0, m.duration - frame()));
      c.dur = Math.max(frame(), Math.min(c.dur, (m.duration - c.in) / c.speed));
    } else c.in = 0;
    changed();
    if (CMP.open) openCompare(c);
  }
  function bindTakes(c) {
    const box = insp.querySelector(".tl-take")?.parentElement;
    if (!box) return;
    box.querySelectorAll("[data-take-use]").forEach((b) => { b.onclick = () => useTake(c, b.dataset.takeUse); });
    box.querySelectorAll("[data-take-del]").forEach((b) => {
      b.onclick = () => {
        commit();
        c.takes = takesOf(c).filter((id) => id !== b.dataset.takeDel);
        if (c.takes.length < 2) delete c.takes;
        changed();
      };
    });
    const add = $("tlTakeAdd");
    if (add) add.onclick = () => {
      const list = takesOf(c);
      const extra = [...S.mediaSel].filter((id) => !list.includes(id) && media(id) && takeOk(c, media(id)));
      if (!extra.length) return;
      commit();
      c.takes = [...list, ...extra].slice(0, 12);
      changed();
    };
    const cmp = $("tlTakeCmp");
    if (cmp) cmp.onclick = () => openCompare(c);
  }

  function cmpMediaEl(m, srcT) {
    if (m.kind === "image") return `<img src="${mediaUrl(m)}" alt=""/>`;
    if (m.kind === "video") return `<video src="${mediaUrl(m)}#t=${srcT.toFixed(3)}" muted playsinline preload="auto"></video>`;
    return `<div class="tl-cmp-audio">🎵 ${esc(m.name)}<br><small>звук сравнивается на слух: переключай «Взять»</small></div>`;
  }
  function openCompare(c) {
    const list = takesOf(c);
    if (list.length < 2) return;
    close3d();
    CMP.open = true;
    CMP.static = "";
    $("tlCmpPick").hidden = false;
    CMP.clip = c.id;
    if (!list.includes(CMP.b) || CMP.b === c.media) CMP.b = list.find((id) => id !== c.media);
    $("tlCmpPick").innerHTML = list.filter((id) => id !== c.media)
      .map((id) => `<option value="${esc(id)}" ${id === CMP.b ? "selected" : ""}>B = v${list.indexOf(id) + 1} · ${esc(media(id).name)}</option>`).join("");
    pause();
    $("tlCompare").hidden = false;
    renderCompare(true);
  }
  function openStaticCompare(urlA, urlB, label) {
    pause();
    close3d();
    CMP.open = true;
    CMP.static = label;
    $("tlCmpA").innerHTML = `<img src="${esc(urlA)}" alt=""/>`;
    $("tlCmpB").innerHTML = `<img src="${esc(urlB)}" alt=""/>`;
    $("tlCmpPick").hidden = true;
    $("tlCompare").hidden = false;
    renderCompare(false);
  }
  function closeCompare() {
    CMP.open = false;
    CMP.static = "";
    $("tlCmpPick").hidden = false;
    $("tlCompare").hidden = true;
    $("tlCmpA").innerHTML = "";
    $("tlCmpB").innerHTML = "";
  }
  function renderCompare(rebuild) {
    if (!CMP.open) return;
    if (CMP.static) {
      const mode = $("tlCmpMode").value;
      const pct = `${(CMP.pos * 100).toFixed(1)}%`;
      $("tlCompare").classList.toggle("split", mode === "split");
      $("tlCmpB").style.clipPath = mode === "wipe" ? `inset(0 0 0 ${pct})` : "";
      $("tlCmpHandle").style.left = pct;
      $("tlCmpHandle").hidden = mode !== "wipe";
      $("tlCmpLabel").textContent = CMP.static;
      return;
    }
    const c = clipById(CMP.clip);
    if (!c || !media(c.media) || !media(CMP.b)) { closeCompare(); return; }
    const list = takesOf(c);
    const local = clamp(S.t - c.start, 0, c.dur);
    const srcT = c.reverse ? c.in + (c.dur - local) * c.speed : c.in + local * c.speed;
    const ma = media(c.media);
    const mb = media(CMP.b);
    if (rebuild) {
      $("tlCmpA").innerHTML = cmpMediaEl(ma, srcT);
      $("tlCmpB").innerHTML = cmpMediaEl(mb, srcT);
      $("tlCmpA").style.backgroundColor = $("tlCmpB").style.backgroundColor = S.proj.bg;
    }
    [["tlCmpA", ma], ["tlCmpB", mb]].forEach(([id, m]) => {
      const v = $(id).querySelector("video");
      if (v && m.duration) {
        const want = Math.min(srcT, Math.max(0, m.duration - 0.05));
        if (Math.abs(v.currentTime - want) > 0.03) v.currentTime = want;
      }
      const el = $(id).querySelector("img,video");
      if (el) el.style.objectFit = c.fit === "cover" ? "cover" : "contain";
    });
    const mode = $("tlCmpMode").value;
    $("tlCompare").classList.toggle("split", mode === "split");
    const pct = `${(CMP.pos * 100).toFixed(1)}%`;
    $("tlCmpB").style.clipPath = mode === "wipe" ? `inset(0 0 0 ${pct})` : "";
    $("tlCmpHandle").style.left = pct;
    $("tlCmpHandle").hidden = mode !== "wipe";
    $("tlCmpLabel").textContent = `A = v${list.indexOf(c.media) + 1} (в монтаже) · ${fmtTime(S.t)}`;
  }
  $("tlCmpClose").onclick = closeCompare;
  $("tlCmpMode").addEventListener("change", () => renderCompare(false));
  $("tlCmpPick").addEventListener("change", (e) => { CMP.b = e.target.value; renderCompare(true); });
  $("tlCmpHandle").addEventListener("pointerdown", (e) => {
    e.preventDefault();
    const box = $("tlCompare").getBoundingClientRect();
    const move = (ev) => { CMP.pos = clamp((ev.clientX - box.left) / box.width, 0.02, 0.98); renderCompare(false); };
    const up = () => { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", up); };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
  });
  $("tlCompare").addEventListener("click", (e) => {
    if (e.target.closest(".tl-cmp-bar") || e.target === $("tlCmpHandle") || $("tlCmpMode").value !== "wipe") return;
    const box = $("tlCompare").getBoundingClientRect();
    CMP.pos = clamp((e.clientX - box.left) / box.width, 0.02, 0.98);
    renderCompare(false);
  });

  function bindInspector(target, isProject) {
    insp.querySelectorAll("[data-k]").forEach((el) => {
      const key = el.dataset.k;
      const ev = el.type === "checkbox" || el.tagName === "SELECT" || el.type === "color" ? "change" : "input";
      el.addEventListener(ev, () => {
        let v;
        if (el.type === "checkbox") v = el.checked;
        else if (el.tagName === "SELECT" || el.type === "color" || el.tagName === "TEXTAREA") v = el.value;
        else {
          const raw = parseFloat(el.value);
          if (Number.isNaN(raw)) return;
          const lo = parseFloat(el.min);
          const hi = parseFloat(el.max);
          v = clamp(raw, Number.isNaN(lo) ? -Infinity : lo, Number.isNaN(hi) ? Infinity : hi) / (parseFloat(el.dataset.scale) || 1);
        }
        commitBurst(`${target.id || "proj"}:${key}`);
        if (key === "start") v = snapFrame(Math.max(0, v));
        if (key === "dur") v = Math.max(frame(), v);
        if (key === "speed" && !isProject) {
          const sd = srcDur(target);
          const oldSrc = target.dur * target.speed;
          target.speed = v;
          target.dur = Math.max(frame(), Math.min(oldSrc / v, sd ? (sd - target.in) / v : 1e9));
        } else if (key === "in" && !isProject) {
          target.in = v;
          const sd = srcDur(target);
          if (sd) target.dur = Math.max(frame(), Math.min(target.dur, (sd - v) / target.speed));
        } else target[key] = v;
        insp.querySelectorAll(`[data-k="${key}"]`).forEach((o) => {
          if (o !== el && o.type !== "checkbox") o.value = String(num(v * (parseFloat(o.dataset.scale) || 1)));
        });
        if (isProject) layoutStage();
        const structural = ["start", "dur", "in", "speed", "trans", "trans_dur", "fade_in", "fade_out", "text", "disabled", "reverse"].includes(key);
        changed({ insp: key === "lut", timeline: structural });
      });
    });
  }

  // ---------------------------------------------------------------- top bar & toolbar wiring
  $("tlProjectSel").addEventListener("change", async (e) => { await saveNow(); loadProject(e.target.value); });
  $("tlNewProjectBtn").onclick = async () => {
    const slug = (prompt("Имя нового проекта латиницей (буквы, цифры, - и _), например: utki") || "").trim();
    if (!slug) return;
    await saveNow();
    const j = await api("/api/tl/new", { slug, title: slug });
    if (!j.ok) { alert(j.error); return; }
    loadProject(slug);
  };
  $("tlTitle").addEventListener("change", () => { commit(); S.proj.title = $("tlTitle").value.trim().slice(0, 120); changed({ timeline: false }); });
  $("tlAspect").addEventListener("change", () => { commit(); S.proj.aspect = $("tlAspect").value; layoutStage(); changed(); });
  $("tlRes").addEventListener("change", () => { commit(); S.proj.resolution = $("tlRes").value; changed(); });
  $("tlFps").addEventListener("change", () => { commit(); S.proj.fps = +$("tlFps").value; changed(); });
  $("tlUndoBtn").onclick = undo;
  $("tlRedoBtn").onclick = redo;
  $("tlPlayBtn").onclick = togglePlay;
  $("tlGoStart").onclick = () => { pause(); setTime(0); };
  $("tlGoEnd").onclick = () => { pause(); setTime(projDur()); };
  $("tlPrevFrame").onclick = () => { pause(); setTime(snapFrame(S.t - frame())); };
  $("tlNextFrame").onclick = () => { pause(); setTime(snapFrame(S.t + frame())); };
  $("tlOnion").addEventListener("change", renderFrame);
  $("tlFullBtn").onclick = () => { const v = $("tlViewer"); if (document.fullscreenElement) document.exitFullscreen(); else v.requestFullscreen?.(); };
  document.querySelectorAll(".tl-tool[data-tool]").forEach((b) => { b.onclick = () => setTool(b.dataset.tool); });
  $("tlSnapBtn").onclick = () => { S.snap = !S.snap; $("tlSnapBtn").classList.toggle("on", S.snap); };
  $("tlSplitBtn").onclick = () => splitAtPlayhead(false);
  $("tlDupBtn").onclick = duplicateSel;
  $("tlDelBtn").onclick = () => deleteSelected(false);
  $("tlRippleBtn").onclick = () => deleteSelected(true);
  $("tlDetachBtn").onclick = detachAudio;
  $("tlMarkerBtn").onclick = toggleMarker;
  $("tlInBtn").onclick = () => { S.inP = snapFrame(S.t); if (S.outP != null && S.outP <= S.inP) S.outP = null; renderRuler(contentWidth()); };
  $("tlOutBtn").onclick = () => { S.outP = snapFrame(S.t); if (S.inP != null && S.inP >= S.outP) S.inP = null; renderRuler(contentWidth()); };
  $("tlAddV").onclick = () => { commit(); addTrack("video"); changed(); };
  $("tlAddA").onclick = () => { commit(); addTrack("audio"); changed(); };
  $("tlAddT").onclick = () => { commit(); addTrack("text"); changed(); };
  $("tlZoom").addEventListener("input", (e) => setZoom(+e.target.value));
  $("tlZoomFit").onclick = zoomFit;
  tlScroll.addEventListener("wheel", (e) => {
    if (!e.ctrlKey) return;
    e.preventDefault();
    setZoom(S.zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15), timeAtX(e.clientX));
  }, { passive: false });

  // keys modal
  $("tlKeysList").innerHTML = `<table>${KEYS.map(([k, d]) => `<tr><td>${esc(k)}</td><td>${esc(d)}</td></tr>`).join("")}</table>`;
  $("tlHelpBtn").onclick = () => { $("tlKeysModal").hidden = false; };
  $("tlKeysClose").onclick = () => { $("tlKeysModal").hidden = true; };

  // export
  function openExport() {
    pause();
    $("tlExportModal").hidden = false;
    $("tlExpBar").style.width = "0";
    const io = S.inP != null && S.outP != null && S.outP > S.inP;
    $("tlExpRange").value = io ? "io" : "all";
    $("tlExpRange").querySelector('[value="io"]').disabled = !io;
    setMsg("tlExpMsg", `Ролик ${fmtTime(projDur())}, ${dims().W}×${dims().H}, ${S.proj.fps} кадр/с. Файл появится в папке out/.`);
    setMsg("tlExpSealMsg", "");
    setMsg("tlExpQaMsg", "");
    const qsv = W.last && W.last.local ? W.last.local.quicksync : null;
    $("tlExpQsv").disabled = qsv === false;
    if (qsv === false) $("tlExpQsv").checked = false;
    $("tlExpQsvState").textContent = qsv === true ? "(есть на этом компьютере)" : qsv === false ? "(нет на этом компьютере)" : "";
  }
  function showSeal(s) {
    if (!s) { setMsg("tlExpSealMsg", ""); return; }
    if (s.error) { setMsg("tlExpSealMsg", `Печать не поставлена: ${s.error}`, "err"); return; }
    const head = s.already ? "Эта версия файла уже запечатана" : "Печать поставлена";
    setMsg("tlExpSealMsg", `${head}: ${s.pack} · SHA-256 ${s.sha256.slice(0, 16)}… · сверка байтов: ${s.verify.bytes_match ? "совпадают" : "НЕ совпадают"}${s.prev ? ` · предыдущая версия: ${s.prev}` : ""}. ${s.honesty}`, s.ok ? "ok" : "err");
  }
  function showQa(q) {
    if (!q) { setMsg("tlExpQaMsg", ""); return; }
    const head = q.ok ? `Проверка качества пройдена (${q.checks} проверок)` : `Проверка качества НЕ пройдена: жёстких ошибок ${q.hard_fails}`;
    const fails = q.failed.length ? ` · ${q.failed.join(" · ")}` : "";
    setMsg("tlExpQaMsg", `${head} · громкость ${q.lufs} LUFS · пик ${q.true_peak} dBTP · отчёт ${q.report}${fails}`, q.ok ? "ok" : "err");
  }
  $("tlExpVerify").onclick = async () => {
    const r = await api("/api/tl/seal-verify", { slug: S.slug });
    if (!r.ok) { setMsg("tlExpSealMsg", `Проверка не выполнена: ${r.error}`, "err"); return; }
    const v = r.result;
    if (!v.sealed) { setMsg("tlExpSealMsg", `${v.honesty} SHA-256 ${v.sha256.slice(0, 16)}…`, "err"); return; }
    setMsg("tlExpSealMsg", `Проверка: ${v.verify.bytes_match ? "файл побайтно тот же, что при печати" : "файл ИЗМЕНЁН после печати"} · ${v.pack}. ${v.honesty}`, v.ok ? "ok" : "err");
  };
  $("tlExportBtn").onclick = openExport;
  $("tlExpClose").onclick = () => { $("tlExportModal").hidden = true; $("tlExpVideo").pause(); };
  $("tlExpStart").onclick = async () => {
    if (!S.proj.clips.length) { setMsg("tlExpMsg", "Таймлайн пустой.", "err"); return; }
    const btn = $("tlExpStart");
    btn.disabled = true;
    $("tlExpVideo").hidden = true;
    $("tlExpLink").hidden = true;
    setMsg("tlExpQaMsg", "");
    const io = $("tlExpRange").value === "io";
    try {
      const res = await runJob("/api/tl/render", {
        slug: S.slug, project: S.proj, quality: $("tlExpQuality").value,
        range_in: io ? S.inP : null, range_out: io ? S.outP : null, encoder: $("tlExpQsv").checked ? "qsv" : "x264",
        seal: $("tlExpSeal").checked,
      }, (j) => { $("tlExpBar").style.width = `${Math.round(j.progress * 100)}%`; setMsg("tlExpMsg", j.message); });
      $("tlExpBar").style.width = "100%";
      setSaveState("сохранено ✓");
      const v = $("tlExpVideo");
      v.src = res.url;
      v.hidden = false;
      const a = $("tlExpLink");
      a.href = res.url;
      a.hidden = false;
      setMsg("tlExpMsg", `Готово: ${res.file} · ${res.duration} с · ${res.width}×${res.height} · ${(res.bytes / 1048576).toFixed(1)} МБ${res.has_audio ? " · со звуком" : ""} · ${res.encoder}, ${res.seconds} с${res.encoder_note ? ` · ${res.encoder_note}` : ""}`, "ok");
      showSeal(res.seal);
      showQa(res.qa);
    } catch (err) {
      setMsg("tlExpMsg", `Экспорт не удался: ${err.message}`, "err");
    } finally {
      btn.disabled = false;
    }
  };

  // ---------------------------------------------------------------- keyboard
  const tabVisible = () => !$("tab-sequence").classList.contains("hidden");
  document.addEventListener("keydown", (e) => {
    if (!tabVisible() || !S.proj) return;
    const modalOpen = !$("tlExportModal").hidden || !$("tlKeysModal").hidden || !$("tlBoardModal").hidden;
    if (e.key === "Escape") {
      if (modalOpen) { $("tlExportModal").hidden = true; $("tlKeysModal").hidden = true; $("tlBoardModal").hidden = true; return; }
      hideMenu();
      S.sel.clear();
      changed({ save: false });
      return;
    }
    if (modalOpen) return;
    const tg = e.target;
    if (tg && (tg.tagName === "INPUT" || tg.tagName === "TEXTAREA" || tg.tagName === "SELECT" || tg.isContentEditable)) return;
    const ctrl = e.ctrlKey || e.metaKey;
    const k = e.key.length === 1 ? e.key.toLowerCase() : e.key;
    const code = e.code;
    let handled = true;
    if (ctrl && (code === "KeyZ") && !e.shiftKey) undo();
    else if (ctrl && ((code === "KeyZ" && e.shiftKey) || code === "KeyY")) redo();
    else if (ctrl && (code === "KeyK" || code === "KeyB")) splitAtPlayhead(e.shiftKey);
    else if (ctrl && code === "KeyC") copySel();
    else if (ctrl && code === "KeyV") paste(S.t);
    else if (ctrl && code === "KeyD") duplicateSel();
    else if (ctrl && code === "KeyA") { S.sel = new Set(S.proj.clips.map((c) => c.id)); changed({ save: false }); }
    else if (ctrl && code === "KeyI") $("tlFileInput").click();
    else if (ctrl && code === "KeyM") openExport();
    else if (ctrl && code === "KeyS") saveNow();
    else if (ctrl && e.shiftKey && code === "KeyX") { S.inP = S.outP = null; renderRuler(contentWidth()); }
    else if (ctrl) handled = false;
    else if (code === "Space") togglePlay();
    else if (code === "KeyK") pause();
    else if (code === "KeyL") { if (S.playing && S.rate > 0) { const r = Math.min(8, S.rate * 2); pause(); play(r); } else { pause(); play(1); } }
    else if (code === "KeyJ") { const r = S.playing && S.rate < 0 ? Math.max(-8, S.rate * 2) : -1; pause(); play(r); }
    else if (e.altKey && (k === "ArrowLeft" || k === "ArrowRight")) {
      const list = selectedClips().filter((c) => !track(c.track).locked);
      if (list.length) {
        commitBurst("nudge");
        const d = k === "ArrowLeft" ? -frame() : frame();
        if (list.every((c) => c.start + d >= 0)) list.forEach((c) => { c.start = snapFrame(c.start + d); });
        changed();
      }
    } else if (k === "ArrowLeft") { pause(); setTime(snapFrame(S.t - frame() * (e.shiftKey ? 5 : 1))); }
    else if (k === "ArrowRight") { pause(); setTime(snapFrame(S.t + frame() * (e.shiftKey ? 5 : 1))); }
    else if (k === "ArrowUp") { pause(); const p = editPoints().filter((x) => x < S.t - 1e-4).pop(); setTime(p ?? 0); }
    else if (k === "ArrowDown") { pause(); const p = editPoints().find((x) => x > S.t + 1e-4); if (p != null) setTime(p); }
    else if (k === "Home") { pause(); setTime(0); }
    else if (k === "End") { pause(); setTime(projDur()); }
    else if (k === "Delete" || k === "Backspace") deleteSelected(e.shiftKey);
    else if (code === "KeyI") $("tlInBtn").click();
    else if (code === "KeyO") $("tlOutBtn").click();
    else if (code === "KeyM") toggleMarker();
    else if (code === "KeyV") setTool("select");
    else if (code === "KeyB") setTool("blade");
    else if (code === "KeyS") $("tlSnapBtn").click();
    else if (code === "KeyQ") rippleTrim("start");
    else if (code === "KeyW") rippleTrim("end");
    else if (code === "KeyE" && e.shiftKey) { const l = selectedClips(); if (l.length) { commit(); const v = !l[0].disabled; l.forEach((c) => { c.disabled = v; }); changed(); } }
    else if (code === "KeyZ" && e.shiftKey) zoomFit();
    else if (k === "+" || k === "=") setZoom(S.zoom * 1.25);
    else if (k === "-" || k === "_") setZoom(S.zoom / 1.25);
    else if (k === "?") $("tlHelpBtn").click();
    else handled = false;
    if (handled) e.preventDefault();
  });

  // ---------------------------------------------------------------- boot
  window.addEventListener("beforeunload", () => {
    if (S.proj && $("tlSaveState").textContent.startsWith("изменено")) saveNow(true);
  });
  new ResizeObserver(() => { if (tabVisible()) { layoutStage(); fitIfPending(); renderTimeline(); } }).observe($("tlViewer"));
  document.querySelector('[data-tab="sequence"]')?.addEventListener("click", () => {
    requestAnimationFrame(() => { layoutStage(); fitIfPending(); renderTimeline(); });
  });

  async function boot() {
    const m = await api("/api/tl/models");
    if (m.ok) {
      S.models = m.models || [];
      S.voices = m.voices || [];
      S.luts = m.luts || [];
      $("tlVoiceSel").innerHTML = S.voices.map((v) => `<option value="${esc(v)}">${esc(v)}${v === "xenia" || v === "baya" || v === "kseniya" ? " (жен.)" : " (муж.)"}</option>`).join("");
      $("tlRcpVoice").innerHTML = $("tlVoiceSel").innerHTML;
    }
    loadRecipes();
    let slug = "my-film";
    try { slug = localStorage.getItem("tl.slug") || slug; } catch { /* private mode */ }
    await loadProject(slug);
    initQueue();
    initWorkers();
  }
  boot();
})();
