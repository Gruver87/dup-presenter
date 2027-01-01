// DUP Presenter console UI (extracted from console_ui.html). Classic script: same globals and handler scope as before.
// Served by console_server.py at /static/console_app.js (whitelisted in console_assets.py).

const LANGS = ["ru", "en", "es", "pt", "de"];
const I18N = {
  ru: {
    brand_sub: "Студия видео по коду",
    nav_new: "01 · Новый ролик",
    nav_edit: "02 · Редактор и правки",
    nav_merge: "03 · Склейка видео",
    nav_logs: "04 · Лог и версии",
    nav_3d: "05 · 3D Studio",
    nav_images: "06 · Image Studio",
    nav_sequence: "07 · Монтажная студия",
    nav_help: "08 · Справка",
    help_h2: "Полная инструкция · DUP Presenter Console",
    help_intro: "Локальная студия (не HeyGen). Только localhost — http://127.0.0.1:8790 (host) или :8787 (Docker). ready=false всегда — это не PASS / soak.",
    scratch_h3: "Scratch map · куда пишутся файлы",
    scratch_note: "decks/ — JSON · out/ — MP4/SRT · work/ — кэш · public/uploads/ — Image Studio.",
    th_dark: "Тёмная",
    th_light: "Светлая",
    th_sys: "Система",
    den_reg: "Обычная",
    den_cmp: "Компакт",
    status_line: "localhost",
    opt_cap_box: "Субтитры: рамка",
    opt_cap_karaoke: "Караоке (подсветка слов)",
    opt_cap_bold: "Крупные (bold)",
    md_import_h: "Импорт деки из Markdown",
    md_import_btn: "Импортировать",
    md_import_hint: "Формат: examples/md-talk-demo.md. Колода создаётся без сборки; затем её можно пересобрать в редакторе.",
    btn_theme: "Тема",
    new_h2: "Собрать ролик из папки на ПК или ссылки GitHub",
    new_source_lbl: "Источник проекта (папка на ПК, https://github.com/owner/repo или owner/repo)",
    btn_pick: "Выбрать папку…",
    lbl_slug: "Имя ролика (латиница)",
    lbl_slides: "Слайдов (3–12)",
    lbl_aspect: "Формат видео",
    lbl_vlang: "Язык видео и озвучки",
    lbl_voice: "Голос диктора",
    lbl_vmode: "Режим озвучки",
    opt_single: "1 диктор",
    opt_podcast: "Подкаст — 2 голоса (муж. + жен.)",
    lbl_vtheme: "Тема оформления видео",
    lbl_provider: "Провайдер планировщика",
    lbl_model: "Модель LLM",
    chk_captions: "Вшивать субтитры прямо в видео (SRT и VTT сохраняются всегда + обложка PNG)",
    btn_gen: "Анализ → План → Озвучка → MP4 + SRT + Обложка",
    edit_h2: "Редактор колоды, видео и правки",
    chk_burn: "Вшитые субтитры",
    btn_save_only: "Только сохранить",
    btn_save_render: "Сохранить правки и собрать черновик",
    h3_video: "Готовое видео и файлы",
    lbl_fb: "Правка через ИИ (напиши, что поменять — сохранит новую версию)",
    fb_ph: "Например: добавь слайд со схемой архитектуры, упрости 3-й слайд, сделай короче",
    btn_fb: "Отправить правку в ИИ и пересобрать",
    h3_slides: "Редактор слайдов (правь текст руками без вызова ИИ)",
    merge_h2: "Склейка нескольких видео в одно MP4",
    merge_desc: "Добавь 2 или более готовых ролика в очередь, расставь порядок стрелками ↑ / ↓ и нажми «Склеить». Автоматически выравнивает формат, звук 48 кГц AAC 320K, обложку и объединяет субтитры SRT/VTT.",
    merge_avail: "Доступные видео в папке out/",
    merge_queue: "Очередь склейки (порядок воспроизведения)",
    merge_out_lbl: "Имя итогового файла (латиница)",
    btn_merge: "Склеить видео в одно MP4",
    merge_preview: "Предпросмотр склеенного видео",
  live_preview: "Живое превью (Remotion Player)",
  live_preview_btn: "Открыть превью",
    merge_empty: "Очередь пуста — нажми «+ Добавить» на нужных видео слева.",
    merge_add: "+ Добавить",
    logs_h2: "Живой лог сборки",
    hist_h2: "История версий выбранной колоды",
    dl_mp4: "Скачать MP4",
    dl_thumb: "Обложка PNG",
    voice_lbl: "Текст озвучки",
    prov_lbl: "Провайдер",
    stat_lbl: "Статус",
    btn_bootstrap: "Авто-настройка / Ollama",
    tt_title: "Отправка в TikTok (Official API)",
    tt_inbox: "Черновик в TikTok (Inbox)",
    tt_direct: "Прямая публикация (Direct)",
    btn_tt_upload: "Отправить видео в TikTok",
    btn_tt_refresh: "Обновить токен",
    tt_cap_ph: "Подпись / #хэштеги (для Direct)",
    tt_merged_btn: "Отправить склеенное в TikTok",
    chk_bg: "Фон-видео (стоки)",
    chk_music: "Фоновая музыка",
    bgq_ph: "Фон: 2–4 английских слова (например: server room)",
  },
  en: {
    brand_sub: "Code-to-Video Studio",
    nav_new: "01 · New Video",
    nav_edit: "02 · Editor & Edits",
    nav_merge: "03 · Merge Videos",
    nav_logs: "04 · Logs & Versions",
    nav_3d: "05 · 3D Studio",
    nav_images: "06 · Image Studio",
    nav_sequence: "07 · Video Editor",
    nav_help: "08 · Help",
    help_h2: "Full operator guide · DUP Presenter Console",
    help_intro: "Local studio (not HeyGen). localhost only — http://127.0.0.1:8790 (host) or :8787 (Docker). ready=false always — not PASS / soak.",
    scratch_h3: "Scratch map · where files land",
    scratch_note: "decks/ JSON · out/ MP4/SRT · work/ cache · public/uploads/ Image Studio.",
    th_dark: "Dark",
    th_light: "Light",
    th_sys: "System",
    den_reg: "Regular",
    den_cmp: "Compact",
    status_line: "localhost",
    opt_cap_box: "Subtitles: box",
    opt_cap_karaoke: "Karaoke (word highlight)",
    opt_cap_bold: "Large (bold)",
    md_import_h: "Import deck from Markdown",
    md_import_btn: "Import",
    md_import_hint: "Format: examples/md-talk-demo.md. The deck is created without rendering; rebuild it in the editor.",
    btn_theme: "Theme",
    new_h2: "Build a Video from a Local Folder or GitHub URL",
    new_source_lbl: "Project source (local folder, https://github.com/owner/repo or owner/repo)",
    btn_pick: "Browse folder…",
    lbl_slug: "Video slug (Latin)",
    lbl_slides: "Slides (3–12)",
    lbl_aspect: "Aspect ratio",
    lbl_vlang: "Video & voice language",
    lbl_voice: "Speaker voice",
    lbl_vmode: "Voice mode",
    opt_single: "Single narrator",
    opt_podcast: "Podcast — 2 voices (male + female)",
    lbl_vtheme: "Visual theme",
    lbl_provider: "Planner provider",
    lbl_model: "LLM model",
    chk_captions: "Burn captions into video (SRT & VTT always exported + PNG thumbnail)",
    btn_gen: "Analyze → Plan → Voice → MP4 + SRT + Thumbnail",
    edit_h2: "Deck Editor, Preview & Revisions",
    chk_burn: "Burned-in captions",
    btn_save_only: "Save Only",
    btn_save_render: "Save Edits & Build Draft",
    h3_video: "Rendered Video & Exports",
    lbl_fb: "AI Revision (describe what to change — saves a new version)",
    fb_ph: "e.g. add an architecture diagram slide, simplify slide 3, make it shorter",
    btn_fb: "Send Feedback to AI & Re-Render",
    h3_slides: "Slide Editor (edit text directly without calling the LLM)",
    merge_h2: "Merge Multiple Videos into One MP4",
    merge_desc: "Add 2 or more videos from out/ to the queue, reorder with ↑ / ↓, and click Merge. Automatically normalizes resolution, 48 kHz 320K AAC audio, thumbnail, and merges SRT/VTT subtitles.",
    merge_avail: "Available videos in out/",
    merge_queue: "Merge queue (playback order)",
    merge_out_lbl: "Output filename slug (Latin)",
    btn_merge: "Merge Videos into One MP4",
    merge_preview: "Merged Video Preview",
  live_preview: "Live preview (Remotion Player)",
  live_preview_btn: "Open preview",
    merge_empty: "Queue is empty — click '+ Add' on videos on the left.",
    merge_add: "+ Add",
    logs_h2: "Live Build Log",
    hist_h2: "Version History of Selected Deck",
    dl_mp4: "Download MP4",
    dl_thumb: "Thumbnail PNG",
    voice_lbl: "Voiceover text",
    prov_lbl: "Provider",
    stat_lbl: "Status",
    btn_bootstrap: "Auto-setup / Ollama",
    tt_title: "Upload to TikTok (Official API)",
    tt_inbox: "TikTok Draft (Inbox)",
    tt_direct: "Direct Publish (Direct)",
    btn_tt_upload: "Upload Video to TikTok",
    btn_tt_refresh: "Refresh Token",
    tt_cap_ph: "Caption / #hashtags (for Direct)",
    tt_merged_btn: "Upload Merged to TikTok",
    chk_bg: "Stock background video",
    chk_music: "Background music",
    bgq_ph: "Background: 2-4 English words (e.g. server room)",
  },
  es: {
    brand_sub: "Estudio código → vídeo",
    nav_new: "01 · Vídeo nuevo",
    nav_edit: "02 · Editor",
    nav_merge: "03 · Fusionar",
    nav_logs: "04 · Logs",
    nav_3d: "05 · 3D Studio",
    nav_images: "06 · Image Studio",
    nav_sequence: "07 · Editor de vídeo",
    nav_help: "08 · Ayuda",
    help_h2: "Ayuda · primeros 10 minutos",
    help_intro: "Estudio local. localhost.",
    scratch_h3: "Scratch map",
    scratch_note: "decks/ · out/ · work/ en la raíz del repo. ",
    th_dark: "Oscuro",
    th_light: "Claro",
    th_sys: "Sistema",
    den_reg: "Normal",
    den_cmp: "Compacto",
    status_line: "localhost",
    btn_pick: "Elegir carpeta…",
    btn_bootstrap: "Auto-setup / Ollama",
    btn_theme: "Tema",
  },
  pt: {
    brand_sub: "Estúdio código → vídeo",
    nav_new: "01 · Novo vídeo",
    nav_edit: "02 · Editor",
    nav_merge: "03 · Mesclar",
    nav_logs: "04 · Logs",
    nav_3d: "05 · 3D Studio",
    nav_images: "06 · Image Studio",
    nav_sequence: "07 · Editor de vídeo",
    nav_help: "08 · Ajuda",
    help_h2: "Ajuda · primeiros 10 minutos",
    help_intro: "Estúdio local. localhost.",
    scratch_h3: "Scratch map",
    scratch_note: "decks/ · out/ · work/ na raiz do repo. ",
    th_dark: "Escuro",
    th_light: "Claro",
    th_sys: "Sistema",
    den_reg: "Normal",
    den_cmp: "Compacto",
    status_line: "localhost",
    btn_pick: "Escolher pasta…",
    btn_bootstrap: "Auto-setup / Ollama",
    btn_theme: "Tema",
  },
  de: {
    brand_sub: "Code-zu-Video Studio",
    nav_new: "01 · Neues Video",
    nav_edit: "02 · Editor",
    nav_merge: "03 · Zusammenfügen",
    nav_logs: "04 · Logs",
    nav_3d: "05 · 3D Studio",
    nav_images: "06 · Image Studio",
    nav_sequence: "07 · Videoschnitt",
    nav_help: "08 · Hilfe",
    help_h2: "Hilfe · erste 10 Minuten",
    help_intro: "Lokales Studio. localhost.",
    scratch_h3: "Scratch map",
    scratch_note: "decks/ · out/ · work/ unter Repo-Root. ",
    th_dark: "Dunkel",
    th_light: "Hell",
    th_sys: "System",
    den_reg: "Normal",
    den_cmp: "Kompakt",
    status_line: "localhost",
    btn_pick: "Ordner wählen…",
    btn_bootstrap: "Auto-Setup / Ollama",
    btn_theme: "Thema",
  },
};

let UI_LANG = "ru";
let UI_THEME = "dark";
let UI_DENSITY = "regular";
try {
  const s = localStorage.getItem("dup_presenter_ui_lang");
  if (LANGS.indexOf(s) >= 0) UI_LANG = s;
  const th = localStorage.getItem("dup_presenter_ui_theme");
  if (th === "dark" || th === "light" || th === "system") UI_THEME = th;
  const den = localStorage.getItem("dup_presenter_ui_density");
  if (den === "regular" || den === "compact") UI_DENSITY = den;
} catch (e) { /* ignore */ }
let STATE = null;
let CURRENT_SLUG = "";
try { CURRENT_SLUG = localStorage.getItem("dup_presenter_current_slug") || ""; } catch (e) { CURRENT_SLUG = ""; }
let CURRENT_LANG = "ru";
let MERGE_QUEUE = [];

const $ = (id) => document.getElementById(id);
const T = (k) => (I18N[UI_LANG] && I18N[UI_LANG][k]) || I18N.en[k] || I18N.ru[k] || k;

function applyTheme() {
  document.documentElement.setAttribute("data-theme", UI_THEME);
  document.querySelectorAll("[data-theme-set]").forEach((b) => {
    b.classList.toggle("on", b.getAttribute("data-theme-set") === UI_THEME);
  });
}

function applyDensity() {
  document.documentElement.setAttribute("data-density", UI_DENSITY);
  document.querySelectorAll("[data-den]").forEach((b) => {
    b.classList.toggle("on", b.getAttribute("data-den") === UI_DENSITY);
  });
}

function tickClocks() {
  const el = $("clocks");
  if (!el) return;
  function fmt(tz) {
    try {
      return new Intl.DateTimeFormat("en-GB", {
        timeZone: tz, hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false,
      }).format(new Date());
    } catch (e) { return "--:--:--"; }
  }
  el.textContent =
    "LOC " + new Date().toLocaleTimeString() +
    " · UTC " + fmt("UTC") +
    " · NY " + fmt("America/New_York") +
    " · LON " + fmt("Europe/London");
}

function refreshScratch() {
  fetch("/api/scratch")
    .then((r) => r.json())
    .then((d) => {
      const line =
        "scratch: decks=" + (d.decks || "—") +
        " · out=" + (d.out || "—") +
        " · work=" + (d.work || "—") +
        "";
      const a = $("scratchLine");
      if (a) a.textContent = line;
      const b = $("scratchHelp");
      if (b) b.textContent = line;
    })
    .catch(() => {});
}

function applyUiLang() {
  document.documentElement.lang = UI_LANG;
  document.querySelectorAll("[data-i18n]").forEach((el) => {
    const k = el.dataset.i18n;
    if (T(k)) el.textContent = T(k);
  });
  document.querySelectorAll("[data-lang]").forEach((b) => {
    const on = b.getAttribute("data-lang") === UI_LANG;
    b.classList.toggle("active", on);
    b.classList.toggle("on", on);
  });
  const fb = $("feedbackInput");
  if (fb) fb.placeholder = T("fb_ph");
  const tt = $("ttCaptionInput");
  if (tt) tt.placeholder = T("tt_cap_ph");
  const st = $("statusHonesty");
  if (st) st.textContent = T("status_line");
  applyTheme();
  applyDensity();
  renderMergeLists();
}

function setUiLang(next) {
  UI_LANG = LANGS.indexOf(next) >= 0 ? next : "en";
  try { localStorage.setItem("dup_presenter_ui_lang", UI_LANG); } catch (e) { /* ignore */ }
  applyUiLang();
  if (CURRENT_SLUG) loadDeck(CURRENT_SLUG);
}

function setUiTheme(next) {
  UI_THEME = next === "light" || next === "system" ? next : "dark";
  try { localStorage.setItem("dup_presenter_ui_theme", UI_THEME); } catch (e) { /* ignore */ }
  applyTheme();
}

function setUiDensity(next) {
  UI_DENSITY = next === "compact" ? "compact" : "regular";
  try { localStorage.setItem("dup_presenter_ui_density", UI_DENSITY); } catch (e) { /* ignore */ }
  applyDensity();
}

document.querySelectorAll("[data-lang]").forEach((b) => {
  b.onclick = () => setUiLang(b.getAttribute("data-lang"));
});
document.querySelectorAll("[data-theme-set]").forEach((b) => {
  b.onclick = () => setUiTheme(b.getAttribute("data-theme-set"));
});
document.querySelectorAll("[data-den]").forEach((b) => {
  b.onclick = () => setUiDensity(b.getAttribute("data-den"));
});
tickClocks();
setInterval(tickClocks, 1000);
refreshScratch();

function syncVoices(selectEl, lang, preferred) {
  const catalog = (STATE && STATE.provider && STATE.provider.voices) || {};
  const list = catalog[lang] || [];
  selectEl.innerHTML = list.map((v) => `<option value="${v.id}">${v.label}</option>`).join("");
  if (preferred && list.some((v) => v.id === preferred)) selectEl.value = preferred;
}

function syncThemes(selectEl, preferred) {
  const list = (STATE && STATE.provider && STATE.provider.themes) || [
    { id: "neon_cyber", label: "Neon Cyber" },
  ];
  selectEl.innerHTML = list.map((t) => `<option value="${t.id}">${t.label}</option>`).join("");
  if (preferred && list.some((t) => t.id === preferred)) selectEl.value = preferred;
}

function rememberCurrentSlug(slug) {
  const next = String(slug || "").trim();
  if (!next) return;
  CURRENT_SLUG = next;
  try { localStorage.setItem("dup_presenter_current_slug", next); } catch (e) { /* storage may be disabled */ }
  const sel = $("deckSelect");
  if (sel && Array.from(sel.options || []).some((o) => o.value === next)) sel.value = next;
}

function syncModels() {
  const p = (STATE && STATE.provider) || {};
  const prov = $("providerSelect").value;
  const list = prov === "cloud" ? (p.cloud_models || ["deepseek-chat"]) : (p.ollama_models || []);
  const cur = $("modelSelect").value;
  if (!list.length) {
    $("modelSelect").innerHTML = `<option value="">${prov === "cloud" ? "Нет облачной модели" : "Ollama не запущена"}</option>`;
    return;
  }
  $("modelSelect").innerHTML = list.map((m) => `<option value="${m}">${m}</option>`).join("");
  const preferred = prov === "cloud" ? (p.cloud_model || "") : (p.ollama_model || "");
  if (cur && list.includes(cur)) $("modelSelect").value = cur;
  else if (preferred && list.includes(preferred)) $("modelSelect").value = preferred;
}

$("langSelect").onchange = () => syncVoices($("newSpeakerSelect"), $("langSelect").value, "");
$("providerSelect").onchange = () => syncModels();

document.querySelectorAll(".nav button").forEach((btn) => {
  btn.onclick = () => {
    document.querySelectorAll(".nav button").forEach((b) => b.classList.remove("active"));
    document.querySelectorAll(".tab").forEach((t) => t.classList.add("hidden"));
    btn.classList.add("active");
    $("tab-" + btn.dataset.tab).classList.remove("hidden");
  };
});

let WIZARD_DECK = null;
let WIZARD_SLUG = "";
let WIZARD_SOURCE_NOTE = "";
let WIZARD_BUILD_TIMER = null;
function setStudioMode(mode) {
  const simple = mode !== "pro";
  document.body.classList.toggle("simple-mode", simple);
  document.body.classList.toggle("pro-mode", !simple);
  $("simpleModeBtn").classList.toggle("on", simple);
  $("proModeBtn").classList.toggle("on", !simple);
  try { localStorage.setItem("dup_presenter_studio_mode", simple ? "simple" : "pro"); } catch (e) { /* storage may be disabled */ }
  if (simple) {
    wizardGoTo(1);
    wizardCheckEnv();
  } else if (WIZARD_SLUG) {
    rememberCurrentSlug(WIZARD_SLUG);
    loadDeck(WIZARD_SLUG);
  } else if (CURRENT_SLUG) {
    loadDeck(CURRENT_SLUG);
  }
}
$("simpleModeBtn").onclick = () => setStudioMode("simple");
$("proModeBtn").onclick = () => setStudioMode("pro");

function wizardGoTo(step) {
  let n = Math.max(1, Math.min(3, Number(step) || 1));
  if (n > 1 && !WIZARD_DECK) {
    n = 1;
    $("wizardCreateMsg").textContent = "Сначала создайте раскадровку на шаге 1.";
  }
  if (n === 3 && !WIZARD_SLUG) {
    n = WIZARD_DECK ? 2 : 1;
    $("wizardReviewMsg").textContent = "Сначала сохраните раскадровку.";
  }
  for (let i = 1; i <= 3; i++) $("wizardStep" + i).hidden = i !== n;
  document.querySelectorAll("[data-wizard-goto]").forEach((b) => {
    b.classList.toggle("primary", Number(b.dataset.wizardGoto) === n);
  });
  const empty2 = $("wizardStep2Empty");
  if (empty2) empty2.hidden = !!(WIZARD_DECK && (WIZARD_DECK.slides || []).length);
  const empty3 = $("wizardStep3Empty");
  if (empty3) empty3.hidden = !!WIZARD_SLUG;
  if ($("wizardReviewBtn")) $("wizardReviewBtn").disabled = !WIZARD_DECK;
  if ($("wizardBuildBtn") && !WIZARD_BUILD_TIMER) $("wizardBuildBtn").disabled = !WIZARD_SLUG;
}
document.querySelectorAll("[data-wizard-goto]").forEach((b) => { b.onclick = () => wizardGoTo(b.dataset.wizardGoto); });
$("wizardLang").onchange = () => syncVoices($("wizardSpeaker"), $("wizardLang").value, "");

function wizardRenderSlides() {
  const host = $("wizardSlides");
  const slides = (WIZARD_DECK && WIZARD_DECK.slides) || [];
  host.replaceChildren();
  slides.forEach((slide, index) => {
    const card = document.createElement("article");
    card.className = "wizard-card";
    const variant = String(slide.camera_variant || "center_push");
    const typeLabel = String(slide.template_id || slide.type || "3D").replaceAll("_", " ");
    const preview = esc(slide.subtitle || slide.voice_text || "Текст слайда появится здесь");
    card.innerHTML = `<div class="wizard-thumb"><div style="padding:12px;font-size:.82rem;line-height:1.4;color:var(--ink);">${preview}</div></div><div style="font-size:.73rem;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;">Слайд ${index + 1} · ${esc(typeLabel)} · ${esc(variant)}</div><h3 style="margin:6px 0;">${esc(slide.title || `Слайд ${index + 1}`)}</h3><div style="font-size:.75rem;color:var(--muted);margin-bottom:8px;">Кадр появится после сборки. Сейчас можно править текст.</div><label for="wizardVoice${index}">Текст диктора</label><textarea id="wizardVoice${index}" data-wizard-voice="${esc(slide.id)}" style="min-height:84px;">${esc(slide.voice_text || "")}</textarea><button type="button" class="btn sm" data-wizard-camera="${esc(slide.id)}" style="margin-top:8px;">Сменить композицию кадра</button>`;
    host.appendChild(card);
  });
  host.querySelectorAll("[data-wizard-camera]").forEach((button) => {
    button.onclick = () => {
      host.querySelectorAll("[data-wizard-voice]").forEach((input) => {
        const slide = WIZARD_DECK.slides.find((s) => s.id === input.dataset.wizardVoice);
        if (slide) slide.voice_text = input.value;
      });
      const idx = WIZARD_DECK.slides.findIndex((s) => s.id === button.dataset.wizardCamera);
      if (idx < 0) return;
      const options = ["center_push", "left_orbit", "right_orbit", "low_drift"];
      const prev = idx > 0 ? WIZARD_DECK.slides[idx - 1].camera_variant : "";
      const next = idx + 1 < WIZARD_DECK.slides.length ? WIZARD_DECK.slides[idx + 1].camera_variant : "";
      const candidates = options.filter((x) => x !== prev && x !== next && x !== WIZARD_DECK.slides[idx].camera_variant);
      const pool = candidates.length ? candidates : options.filter((x) => x !== prev && x !== next);
      WIZARD_DECK.slides[idx].camera_variant = pool[Math.floor(Math.random() * pool.length)];
      wizardRenderSlides();
    };
  });
}

async function wizardCreate(forceNew) {
  const topic = $("wizardTopic").value.trim();
  if (topic.length < 2) { $("wizardCreateMsg").textContent = "Введите тему длиной не менее двух символов."; return; }
  const button = $("wizardCreateBtn");
  const again = $("wizardCreateNewBtn");
  button.disabled = true;
  if (again) again.disabled = true;
  $("wizardCreateMsg").textContent = forceNew
    ? "Собираю новую раскадровку. Локальная модель на этом компьютере может думать несколько минут…"
    : "Собираю раскадровку. Если тема уже была, открою сохранённую. Иначе локальная модель может думать несколько минут…";
  try {
    const r = await fetch("/api/wizard/draft", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ topic, aspect: $("wizardAspect").value, lang: $("wizardLang").value, speaker: $("wizardSpeaker").value, archetype: $("wizardArchetype").value, force_new: !!forceNew }) });
    const d = await r.json();
    if (!r.ok || !d.ok) throw new Error(d.error || `HTTP ${r.status}`);
    WIZARD_DECK = d.deck;
    WIZARD_SLUG = d.slug;
    rememberCurrentSlug(WIZARD_SLUG);
    wizardRenderSlides();
    const note = d.planner_note || d.fallback_reason || "";
    WIZARD_SOURCE_NOTE = note;
    const sourceLabel = d.reused ? "открыта сохранённая раскадровка" : (d.fallback ? "офлайн-шаблон" : ("локальная модель " + (d.model || d.source || "")));
    $("wizardCreateMsg").textContent = `Готово: ${d.deck.slides.length} слайдов · ${sourceLabel}`;
    $("wizardSourceMsg").textContent = note;
    $("wizardReviewMsg").textContent = `Колода ${WIZARD_SLUG} сохранена. Проверьте текст и порядок кадров.`;
    wizardGoTo(2);
  } catch (err) {
    $("wizardCreateMsg").textContent = `Не удалось создать раскадровку: ${err.message || err}`;
  } finally {
    button.disabled = false;
    if (again) again.disabled = false;
  }
}
$("wizardCreateBtn").onclick = () => wizardCreate(false);
if ($("wizardCreateNewBtn")) $("wizardCreateNewBtn").onclick = () => wizardCreate(true);

$("wizardReviewBtn").onclick = async () => {
  if (!WIZARD_DECK || !WIZARD_SLUG) {
    $("wizardReviewMsg").textContent = "Сначала создайте раскадровку на шаге 1.";
    wizardGoTo(1);
    return;
  }
  const slides = Array.from(document.querySelectorAll("[data-wizard-voice]")).map((el) => ({ id: el.dataset.wizardVoice, voice_text: el.value, camera_variant: WIZARD_DECK.slides.find((s) => s.id === el.dataset.wizardVoice)?.camera_variant }));
  const r = await fetch("/api/save-deck", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ slug: WIZARD_SLUG, aspect: $("wizardAspect").value, speaker: $("wizardSpeaker").value, slides, render: false }) });
  const d = await r.json();
  if (!r.ok || !d.ok) { $("wizardReviewMsg").textContent = `Не удалось сохранить: ${d.error || r.status}`; return; }
  slides.forEach((edit) => { const target = WIZARD_DECK.slides.find((s) => s.id === edit.id); if (target) { target.voice_text = edit.voice_text; target.camera_variant = edit.camera_variant; } });
  WIZARD_DECK.voice.speaker = $("wizardSpeaker").value;
  $("wizardReviewMsg").textContent = "Раскадровка сохранена и готова к сборке.";
  wizardGoTo(3);
};

function wizardErrorDetail(log) {
  const lines = String(log || "").split(/\r?\n/).map((line) => line.trim()).filter(Boolean);
  const interesting = lines.filter((line) => /error|остановлено|однотон|слишком маленький|не удалось|failed/i.test(line));
  return (interesting.length ? interesting : lines).slice(-4).join("\n");
}

function wizardElapsedSec(job) {
  const start = Number(job && job.started_at);
  if (!start) return null;
  const end = job.status === "running" ? (Date.now() / 1000) : Number(job.finished_at || 0);
  if (!end) return null;
  return Math.max(0, Math.round(end - start));
}

function wizardUpdateBuild(job) {
  const rawLog = String(job.log || "");
  const log = rawLog.toLowerCase();
  const elapsed = wizardElapsedSec(job);
  const elapsedText = elapsed === null ? "" : ` · ${elapsed} с`;
  let pct = 8, label = "Озвучка · подготовка сцен";
  if (log.includes("[render]") || log.includes("remotion") || log.includes("3d-рендер")) { pct = 48; label = "3D-рендер · собираю кадры"; }
  if (log.includes("фиксация") || log.includes("storyboard")) { pct = 72; label = "Раскадровка · снимаю кадры черновика"; }
  if (log.includes("[qa]") || log.includes("media qa") || log.includes("финальная проверка")) { pct = 88; label = "Финальная проверка · Media QA"; }
  if (job.status === "ok") { pct = 100; label = "Готово · MP4 прошёл встроенную проверку"; }
  if (job.status === "error") { pct = 100; label = "Сборка остановлена"; }
  $("wizardProgressBar").style.width = `${pct}%`;
  $("wizardProgressText").textContent = label + elapsedText;
  $("wizardBuildMsg").textContent = job.status === "running" ? `Сборка выполняется на CPU…${elapsedText}` : job.status === "error" ? `Есть ошибка${elapsedText}` : (job.status === "ok" ? `Готово${elapsedText}` : "");
  $("wizardBuildDetail").textContent = job.status === "error" ? wizardErrorDetail(rawLog) : "";
  $("wizardBuildBtn").disabled = job.status === "running";
  if (job.status === "ok") {
    $("wizardPlayerWrap").innerHTML = `<video controls playsinline src="/video/${encodeURIComponent(WIZARD_SLUG)}.mp4?t=${Date.now()}"></video><div class="row" style="margin-top:8px;"><a class="btn primary" href="/video/${encodeURIComponent(WIZARD_SLUG)}.mp4" download="${esc(WIZARD_SLUG)}.mp4">Скачать MP4</a><a class="btn" href="/out/${encodeURIComponent(WIZARD_SLUG)}_qa.json" download>Отчёт проверки</a></div>`;
  } else if (job.status === "error") {
    $("wizardPlayerWrap").innerHTML = `<p style="font-size:.82rem;color:var(--muted);margin:0 0 8px;">Мастер не собран. Ниже черновик, если он успел записаться — по нему видно, есть ли картинка.</p><video controls playsinline src="/video/${encodeURIComponent(WIZARD_SLUG)}_draft.mp4?t=${Date.now()}"></video>`;
  }
}

$("wizardPresetBtn").onclick = async () => {
  $("wizardCreateMsg").textContent = "Открываю готовый пример ru-quickstart…";
  try {
    const r = await fetch("/api/deck?slug=ru-quickstart");
    const d = await r.json();
    if (!r.ok || d.ok === false) throw new Error(d.error || `HTTP ${r.status}`);
    const deck = d.deck || d;
    if (!deck || !Array.isArray(deck.slides) || !deck.slides.length) throw new Error("В примере нет слайдов.");
    WIZARD_DECK = deck;
    WIZARD_SLUG = deck.slug || "ru-quickstart";
    rememberCurrentSlug(WIZARD_SLUG);
    $("wizardLang").value = "ru";
    $("wizardAspect").value = deck.aspect || "16:9";
    const speaker = (deck.voice && deck.voice.speaker) || "eugene";
    const ruVoices = (((STATE && STATE.provider) || {}).voices || {}).ru || [];
    if (ruVoices.length) syncVoices($("wizardSpeaker"), "ru", speaker);
    else {
      $("wizardSpeaker").innerHTML = `<option value="${esc(speaker)}">${esc(speaker)}</option>`;
      $("wizardSpeaker").value = speaker;
    }
    wizardRenderSlides();
    $("wizardCreateMsg").textContent = `Готовый пример открыт: ${deck.slides.length} слайда. Проверьте текст и сохраните раскадровку.`;
    $("wizardSourceMsg").textContent = "Источник: decks/ru-quickstart.json · музыка выключена · локальный Eugene";
    wizardGoTo(2);
  } catch (err) {
    $("wizardCreateMsg").textContent = `Пример не открылся: ${err.message || err}`;
  }
};

$("wizardBuildBtn").onclick = async () => {
  if (!WIZARD_SLUG) {
    $("wizardBuildMsg").textContent = "Сначала создайте и сохраните раскадровку.";
    wizardGoTo(WIZARD_DECK ? 2 : 1);
    return;
  }
  $("wizardBuildBtn").disabled = true;
  $("wizardBuildDetail").textContent = "";
  $("wizardPlayerWrap").replaceChildren();
  const r = await fetch("/api/wizard/render", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ slug: WIZARD_SLUG }) });
  const d = await r.json();
  if (!r.ok || !d.ok) { $("wizardBuildMsg").textContent = d.error || `HTTP ${r.status}`; $("wizardBuildBtn").disabled = false; return; }
  wizardUpdateBuild({ status: "running", log: "" });
  if (WIZARD_BUILD_TIMER) clearInterval(WIZARD_BUILD_TIMER);
  WIZARD_BUILD_TIMER = setInterval(async () => {
    try {
      const state = await (await fetch("/api/state")).json();
      const job = state.job || {};
      if (job.slug === WIZARD_SLUG && job.step === "wizard-build") wizardUpdateBuild(job);
      if (job.slug === WIZARD_SLUG && job.step === "wizard-build" && ["ok", "error"].includes(job.status)) { clearInterval(WIZARD_BUILD_TIMER); WIZARD_BUILD_TIMER = null; }
    } catch (err) { $("wizardBuildMsg").textContent = `Статус недоступен: ${err.message || err}`; }
  }, 1800);
};

async function wizardCheckEnv() {
  const status = $("wizardEnvStatus");
  const host = $("wizardEnvNodes");
  const button = $("wizardEnvBtn");
  if (!status || !host || !button) return;
  button.disabled = true;
  status.textContent = "Среда: проверяю Ollama, Remotion, FFmpeg, TTS и Chromium…";
  host.replaceChildren();
  try {
    const response = await fetch("/api/env/doctor?smoke=1");
    const report = await response.json();
    if (!response.ok) throw new Error(report.error || `HTTP ${response.status}`);
    const nodes = report.nodes || [];
    nodes.forEach((node) => {
      const row = document.createElement("div");
      row.style.fontSize = ".8rem";
      row.style.color = node.ok ? "var(--ok)" : (node.optional ? "var(--warn)" : "var(--bad)");
      row.textContent = `[${node.status}] ${node.title}: ${node.detail}${node.fix ? " · " + node.fix : ""}`;
      host.appendChild(row);
    });
    const missing = nodes.filter((node) => !node.ok && !node.optional).map((node) => node.title);
    status.textContent = missing.length ? `Среда: не хватает ${missing.join(", ")}` : "Среда: обязательные узлы на месте. ready=false";
    const planner = nodes.find((node) => node.id === "ollama_model");
    if ($("studioPlanLine") && planner) $("studioPlanLine").textContent = "План ролика: " + planner.detail;
  } catch (err) {
    status.textContent = `Среда: проверка не удалась: ${err.message || err}`;
  } finally {
    button.disabled = false;
  }
}
if ($("wizardEnvBtn")) $("wizardEnvBtn").onclick = () => wizardCheckEnv();

try {
  setStudioMode("simple");
} catch (e) { setStudioMode("simple"); }

/* theme/density controlled by sidebar segs (setUiTheme / setUiDensity) */

$("folderInput").oninput = () => {
  const v = $("folderInput").value.trim().replace(/[\\/]+$/, "");
  if (!v) return;
  const tail = v.split(/[\\/]/).pop().replace(/\.git$/i, "");
  if (tail && !$("slugInput").dataset.manual) {
    $("slugInput").value = tail.replace(/[^A-Za-z0-9_-]/g, "-").slice(0, 64);
  }
};
$("slugInput").oninput = () => { $("slugInput").dataset.manual = $("slugInput").value.trim() ? "1" : ""; };

/* In-dashboard project folder browser — keeps focus inside the console (no WinForms steal). */
const folderModal = {
  path: "",
  roots: [],
  open() {
    const el = $("folderModal");
    if (!el) return;
    el.hidden = false;
    $("folderModalMsg").textContent = "";
    this.load($("folderInput").value.trim() || "");
  },
  close() {
    const el = $("folderModal");
    if (el) el.hidden = true;
  },
  applyPath(path) {
    if (!path) return;
    $("folderInput").value = path;
    const base = path.replace(/[\\/]+$/, "").split(/[\\/]/).pop() || "project";
    if (!$("slugInput").dataset.manual) {
      $("slugInput").value = base.replace(/[^A-Za-z0-9_-]+/g, "-").slice(0, 64);
    }
    this.close();
  },
  async load(path) {
    $("folderModalMsg").textContent = "Загрузка…";
    $("folderModalList").innerHTML = "";
    try {
      const r = await fetch("/api/browse-projects", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: path || "" }),
      });
      const d = await r.json();
      if (!r.ok || !d.ok) {
        $("folderModalMsg").textContent = d.error || ("HTTP " + r.status);
        return;
      }
      this.path = d.path || "";
      this.roots = d.roots || [];
      $("folderModalPath").textContent = this.path;
      const rootsEl = $("folderModalRoots");
      rootsEl.innerHTML = "";
      this.roots.forEach((root) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = "btn sm";
        b.textContent = root;
        b.onclick = () => this.load(root);
        rootsEl.appendChild(b);
      });
      const list = $("folderModalList");
      (d.entries || []).forEach((ent) => {
        const b = document.createElement("button");
        b.type = "button";
        b.className = ent.kind === "dir" ? "is-dir" : "is-file";
        b.textContent = (ent.kind === "dir" ? "📁 " : "📄 ") + ent.name;
        if (ent.kind === "dir") {
          b.onclick = () => this.load(ent.path);
          b.ondblclick = () => this.applyPath(ent.path);
        }
        list.appendChild(b);
      });
      $("folderModalUp").disabled = !d.parent;
      $("folderModalUp").onclick = () => { if (d.parent) this.load(d.parent); };
      $("folderModalMsg").textContent = (d.count || 0) + " элементов · двойной клик по папке = выбрать";
    } catch (err) {
      $("folderModalMsg").textContent = String(err && err.message ? err.message : err);
    }
  },
};

$("pickBtn").onclick = () => folderModal.open();
if ($("folderModalClose")) $("folderModalClose").onclick = () => folderModal.close();
if ($("folderModalSelect")) {
  $("folderModalSelect").onclick = () => folderModal.applyPath(folderModal.path);
}
if ($("folderModalNative")) {
  $("folderModalNative").onclick = async () => {
    $("folderModalMsg").textContent = "Системный диалог… (может увести фокус с окна консоли)";
    try {
      const r = await fetch("/api/pick-folder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: "native" }),
      });
      const d = await r.json();
      if (d.ok && d.path) folderModal.applyPath(d.path);
      else $("folderModalMsg").textContent = "Отменено или пустой путь";
    } catch (err) {
      $("folderModalMsg").textContent = String(err && err.message ? err.message : err);
    }
  };
}
document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape" && $("folderModal") && !$("folderModal").hidden) {
    folderModal.close();
  }
});
if ($("folderModal")) {
  $("folderModal").addEventListener("click", (ev) => {
    if (ev.target === $("folderModal")) folderModal.close();
  });
}

$("genBtn").onclick = async () => {
  $("genMsg").textContent = "Генерация…";
  $("genBtn").disabled = true;
  try {
    const r = await fetch("/api/generate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        folder: $("folderInput").value.trim(),
        slug: $("slugInput").value.trim(),
        slides: Number($("slidesInput").value || 6),
        provider: $("providerSelect").value,
        model: $("modelSelect").value,
        lang: $("langSelect").value,
        speaker: $("newSpeakerSelect").value,
        theme: $("newThemeSelect").value,
        aspect: $("newAspectSelect").value,
        voice_mode: $("newVoiceModeSelect").value,
        burn_captions: $("newCaptionsCheck").checked,
        real_media: !!( $("newRealMediaCheck") && $("newRealMediaCheck").checked ),
        real_media_consensus: !!(
          $("newRealMediaConsensusCheck") &&
          $("newRealMediaConsensusCheck").checked &&
          $("newRealMediaCheck") &&
          $("newRealMediaCheck").checked
        ),
      }),
    });
    let d = {};
    try { d = await r.json(); } catch (_) { d = { ok: false, error: "HTTP " + r.status }; }
    $("genMsg").textContent = d.ok
      ? `Сборка запущена: ${d.slug}. Ход работы виден в верхней полосе и во вкладке 04.`
      : `Не удалось начать сборку: ${d.error || r.status}`;
    if (d.ok && d.slug) rememberCurrentSlug(d.slug);
    if (d.ok) rememberCurrentSlug(d.slug);
    poll();
  } catch (err) {
    $("genMsg").textContent = "Error: " + (err && err.message ? err.message : String(err));
  } finally {
    $("genBtn").disabled = false;
  }
};

$("feedbackBtn").onclick = async () => {
  if (!requireSlug($("fbMsg"))) return;
  $("fbMsg").textContent = "...";
  const r = await fetch("/api/feedback", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      slug: CURRENT_SLUG,
      feedback: $("feedbackInput").value.trim(),
      provider: $("providerSelect").value,
      model: $("modelSelect").value,
      lang: CURRENT_LANG,
      speaker: $("speakerSelect").value,
      theme: $("editThemeSelect").value,
      aspect: $("editAspectSelect").value,
      voice_mode: $("editVoiceModeSelect").value,
      burn_captions: $("editCaptionsCheck").checked,
    }),
  });
  const d = await r.json();
  $("fbMsg").textContent = d.ok ? "OK" : `Error: ${d.error}`;
  if (d.ok) document.querySelector('[data-tab="logs"]').click();
  poll();
};

function collectSlideEdits() {
  const cards = document.querySelectorAll(".slide-card[data-sid]");
  const edits = [];
  cards.forEach((c) => {
    const sid = c.dataset.sid;
    const bullets = [];
    c.querySelectorAll(".bullet-edit").forEach((be) => {
      bullets.push({ title: be.querySelector(".b-title").value, desc: be.querySelector(".b-desc").value });
    });
    const kpis = [];
    c.querySelectorAll(".kpi-edit").forEach((ke) => {
      kpis.push({ value: ke.querySelector(".k-value").value, label: ke.querySelector(".k-label").value });
    });
    edits.push({
      id: sid,
      title: c.querySelector(".s-title").value,
      subtitle: c.querySelector(".s-sub").value,
      background_query: c.querySelector(".s-bgq") ? c.querySelector(".s-bgq").value : undefined,
      voice_text: c.querySelector(".s-voice").value,
      bullets: bullets.length ? bullets : undefined,
      kpis: kpis.length ? kpis : undefined,
    });
  });
  return edits;
}

// Aspect of the deck as last loaded from disk. A save that changes it must be confirmed (it rewrites the master).
let LOADED_ASPECT = "16:9";

async function saveDeck(shouldRender) {
  if (!requireSlug($("saveMsg"))) return;
  const aspectNow = $("editAspectSelect").value;
  let confirmAspect = false;
  if (aspectNow !== LOADED_ASPECT) {
    confirmAspect = window.confirm(`Сменить формат ${LOADED_ASPECT} → ${aspectNow}? Мастер и раскадровка будут пересобраны.`);
    if (!confirmAspect) {
      $("saveMsg").textContent = "Смена формата отменена";
      $("editAspectSelect").value = LOADED_ASPECT;
      return;
    }
  }
  $("saveMsg").textContent = "...";
  const r = await fetch("/api/save-deck", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      slug: CURRENT_SLUG,
      theme: $("editThemeSelect").value,
      aspect: aspectNow,
      confirm_aspect_change: confirmAspect,
      speaker: $("speakerSelect").value,
      voice_mode: $("editVoiceModeSelect").value,
      burn_captions: $("editCaptionsCheck").checked,
      caption_style: $("editCaptionStyleSelect").value,
      background_enabled: $("editBgCheck").checked,
      background_provider: $("editBgProvider").value,
      music_enabled: $("editMusicCheck").checked,
      slides: collectSlideEdits(),
      render: shouldRender,
    }),
  });
  const d = await r.json();
  $("saveMsg").textContent = d.ok ? (shouldRender ? "OK · черновик запущен" : "Сохранено") : `Error: ${d.error}`;
  if (d.ok) {
    LOADED_ASPECT = aspectNow;
    if (shouldRender) document.querySelector('[data-tab="logs"]').click();
    else loadStoryboard(CURRENT_SLUG);
  }
  poll();
}

$("saveOnlyBtn").onclick = () => saveDeck(false);
$("saveRenderBtn").onclick = () => saveDeck(true);

/* ---------- STORYBOARD APPROVAL GATE (Stage 4) ---------- */
const jobBusy = () => !!(STATE && STATE.job && STATE.job.status === "running");

function sbCreditHtml(v) {
  if (!v) return `<span style="color:var(--muted);">без внешнего визуала (текст/графика)</span>`;
  if (!v.source) return `<span style="color:var(--muted);">локальный файл: ${esc(v.file || "")}</span>`;
  const lic = v.license ? esc(String(v.license).toUpperCase()) : "?";
  const needsCredit = (v.license === "by" || v.license === "by-sa") ? " · <b>нужна атрибуция</b>" : "";
  const link = v.page_url ? ` <a href="${esc(v.page_url)}" target="_blank" rel="noopener">источник</a>` : "";
  return `${esc(v.source)} · ${esc(v.creator || "?")} · ${lic}${needsCredit}${link}`;
}

function sbRenderGrid(index, framesBase) {
  const box = $("sbGrid");
  if (!index) { box.innerHTML = ""; return; }
  box.innerHTML = index.slides.map((s) => `
    <div class="sb-card">
      <img src="${esc(framesBase)}${encodeURIComponent(s.frame)}?t=${encodeURIComponent(index.built_at)}" alt="${esc(s.id)}"/>
      <div style="margin-top:6px;"><b>${esc(s.id)}</b> · ${esc(s.type)} · ${Number(s.start_sec).toFixed(1)}–${(Number(s.start_sec) + Number(s.duration_sec)).toFixed(1)} с</div>
      <div style="margin-top:3px;">${esc(s.title)}</div>
      <div style="margin-top:4px;">${sbCreditHtml(s.visual)}</div>
    </div>`).join("");
}

async function loadStoryboard(slug) {
  if (!slug) return;
  let d;
  try {
    const r = await fetch("/api/storyboard?slug=" + encodeURIComponent(slug));
    d = await r.json();
  } catch { return; }
  if (!d.ok) {
    $("sbStatus").className = "pill err";
    $("sbStatus").textContent = `ошибка: ${d.error || ""}`;
    return;
  }
  const st = d.status;
  let label = "нет актуального черновика";
  let cls = "err";
  if (st.approved) { label = "одобрено · мастер разрешён"; cls = "ok"; }
  else if (st.storyboard_ready) { label = "раскадровка ждёт одобрения"; cls = "run"; }
  else if (st.draft_fresh) { label = "черновик актуален · раскадровка не собрана"; cls = "run"; }
  $("sbStatus").className = `pill ${cls}`;
  $("sbStatus").textContent = label;
  const busy = jobBusy();
  $("sbBuildBtn").disabled = busy || !st.draft_fresh;
  $("sbApproveBtn").disabled = busy || !st.storyboard_ready || st.approved;
  $("sbRevokeBtn").disabled = busy || !st.approved;
  $("sbMasterBtn").disabled = busy || !st.can_master;
  if ($("sbOtioBtn")) $("sbOtioBtn").disabled = !CURRENT_SLUG;
  $("sbMsg").textContent = st.reason ? st.reason : (st.approved_at ? `одобрено: ${st.approved_at}` : "");
  sbRenderGrid(d.index, d.frames_base);
}

async function sbPost(path, okMsg) {
  if (!CURRENT_SLUG) return null;
  $("sbMsg").textContent = "...";
  const r = await fetch(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(
      path === "/api/render"
        ? {
            slug: CURRENT_SLUG,
            draft: false,
            quality: $("sbQualitySel") ? $("sbQualitySel").value : "standard",
            hw_accel: $("sbHwAccelSel") ? $("sbHwAccelSel").value : "auto",
            real_media: !!( $("newRealMediaCheck") && $("newRealMediaCheck").checked ),
            consensus: !!(
              $("newRealMediaConsensusCheck") &&
              $("newRealMediaConsensusCheck").checked &&
              $("newRealMediaCheck") &&
              $("newRealMediaCheck").checked
            ),
          }
        : { slug: CURRENT_SLUG }
    ),
  });
  const d = await r.json();
  $("sbMsg").textContent = d.ok ? okMsg : `Ошибка: ${d.error}`;
  return d;
}

$("sbBuildBtn").onclick = async () => {
  const d = await sbPost("/api/storyboard/build", "Сборка раскадровки запущена");
  if (d && d.ok) document.querySelector('[data-tab="logs"]').click();
  poll();
};
$("sbApproveBtn").onclick = async () => {
  await sbPost("/api/storyboard/approve", "Раскадровка одобрена");
  loadStoryboard(CURRENT_SLUG);
};
$("sbRevokeBtn").onclick = async () => {
  await sbPost("/api/storyboard/revoke", "Одобрение отозвано");
  loadStoryboard(CURRENT_SLUG);
};
$("sbMasterBtn").onclick = async () => {
  const d = await sbPost("/api/render", "Мастер-сборка запущена");
  if (d && d.ok) document.querySelector('[data-tab="logs"]').click();
  poll();
};
if ($("sbOtioBtn")) {
  $("sbOtioBtn").onclick = async () => {
    if (!CURRENT_SLUG) return;
    const btn = $("sbOtioBtn");
    btn.disabled = true;
    $("sbMsg").textContent = "Экспорт .otio...";
    try {
      const r = await apiFetch("/api/export/otio", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slug: CURRENT_SLUG }),
      });
      const d = await r.json();
      if (!r.ok || !d.ok) {
        $("sbMsg").textContent = "Ошибка .otio: " + (d.error || r.status);
      } else {
        const src = d.timing_source || "estimated";
        $("sbMsg").textContent = `OTIO готов: ${d.rel_path || d.path} (${d.slide_count || "?"} сл., ${src})`;
      }
    } catch (e) {
      $("sbMsg").textContent = "Ошибка .otio: " + e;
    } finally {
      btn.disabled = !CURRENT_SLUG;
    }
  };
}

/* ---------- IDEA ENGINE ---------- */
let LAST_IDEAS = [];
/* Веб-поиск работает только с LLM-источником (ollama/cloud). В режиме шаблонов чекбокс отключён, чтобы не получить ошибку сервера. */
function syncWebSearchToggle() {
  const cb = $("ideaWebSearchCheck");
  const label = cb.closest("label");
  const isTemplate = $("ideaModeSelect").value === "template";
  cb.disabled = isTemplate;
  if (isTemplate) cb.checked = false;
  label.style.opacity = isTemplate ? "0.6" : "";
  label.title = isTemplate ? "Веб-поиск доступен только с LLM-источником: Local Ollama или Cloud LLM" : "";
  // Visible explanation (a tooltip alone is not discoverable): show why the box is off and what to pick.
  const hint = $("webSearchHint");
  if (hint) {
    hint.textContent = isTemplate
      ? "Недоступно: в «Источник идей» выберите Local Ollama или Cloud LLM"
      : (window.WS_HINT_BASE || "");
  }
}
$("ideaModeSelect").addEventListener("change", syncWebSearchToggle);
syncWebSearchToggle();
$("ideaGenBtn").onclick = async () => {
  const topic = ($("ideaTopicInput").value || "").trim();
  if (topic.length < 2) { $("ideaMsg").textContent = "Введите тему (минимум 2 символа)."; return; }
  $("ideaMsg").textContent = "Генерирую идеи...";
  $("ideaWebSources").innerHTML = "";
  $("ideaCards").innerHTML = "";
  const r = await fetch("/api/ideas", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      topic,
      lang: $("ideaLangSelect").value,
      genre: $("ideaGenreSelect").value,
      mode: $("ideaModeSelect").value,
      web_search: $("ideaWebSearchCheck").checked,
      multi_agent: !!( $("ideaMultiAgentCheck") && $("ideaMultiAgentCheck").checked ),
      count: 5,
    }),
  });
  const d = await r.json();
  if (!d.ok) { $("ideaMsg").textContent = `Ошибка: ${d.error}`; return; }
  LAST_IDEAS = d.ideas || [];
  const assess = d.assessment ? ` | ${d.assessment.reasoning}` : "";
  const wsInfo = d.web_search ? ` · веб-поиск: ${d.web_search.provider} (${(d.web_search.results || []).length} ист.)` : "";
  const maInfo = d.multi_agent
    ? ` · multi-agent: judge=${d.multi_agent.judge_model} chose ${d.multi_agent.best_model}`
    : "";
  $("ideaMsg").textContent = `Готово: ${LAST_IDEAS.length} идей (источник: ${d.source}${wsInfo}${maInfo})${assess}`;
  if (d.web_search && (d.web_search.results || []).length) {
    $("ideaWebSources").innerHTML =
      "<b>Источники веб-поиска:</b> " +
      d.web_search.results.map((x) => `<a href="${esc(x.url)}" target="_blank" rel="noopener">${esc(x.title)}</a>`).join(" · ");
  }
  $("ideaCards").innerHTML = LAST_IDEAS.map((idea, idx) => `
    <div class="slide-card">
      <div class="head">
        <span>${esc(idea.genre)} · ${esc(idea.aspect)} · ${esc(idea.theme)}</span>
        <span>${esc(idea.complexity || "medium")} · ~${esc(String(idea.duration_hint_sec))}s</span>
      </div>
      <div style="font-weight:700;font-size:0.98rem;margin-bottom:4px;">${esc(idea.title)}</div>
      <div style="font-size:0.84rem;color:var(--muted);margin-bottom:6px;">${esc(idea.hook)}</div>
      <div style="font-size:0.74rem;color:var(--muted);margin-bottom:4px;">Пресет: <b>${esc(idea.recommended_preset || "cinema_cosmos")}</b> · Инструменты: ${(idea.recommended_tools || []).map((t) => esc(t)).join(", ")}</div>
      <div style="font-size:0.76rem;color:var(--muted);margin-bottom:10px;">Слайды: ${(idea.slides || []).map((s) => esc(s.type)).join(" → ")}</div>
      <button class="btn sm primary" onclick="createDeckFromIdea(${idx})">Создать черновик де́ка</button>
    </div>
  `).join("");
};

function showStudioOut(text) {
  const el = $("studioToolOut");
  const det = el.closest("details");
  if (det) det.open = true;
  el.style.display = "block";
  el.textContent = text;
}

// Guard for every action that needs a loaded deck. Without a deck the click must say why, not do nothing.
function requireSlug(msgEl) {
  if (CURRENT_SLUG) return true;
  const text = "Сначала выберите деку в списке «Колода» (или создайте её на вкладке «Новое»).";
  if (msgEl) msgEl.textContent = text;
  else showStudioOut(text);
  return false;
}
$("applyPresetBtn").onclick = async () => {
  if (!requireSlug()) return;
  showStudioOut("Применяю пресет...");
  const r = await fetch("/api/apply-preset", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug: CURRENT_SLUG, preset: $("presetSelect").value }),
  });
  const d = await r.json();
  showStudioOut(d.ok ? `OK: пресет '${d.preset}' применён к ${d.slug}.json` : `Ошибка: ${d.error}`);
  if (d.ok) loadDeck(CURRENT_SLUG);
};
async function loadBrandKitsSelect() {
  const sel = $("brandKitSelect");
  if (!sel) return;
  try {
    const r = await fetch("/api/brands");
    const d = await r.json();
    if (!d.ok) return;
    const prev = sel.value;
    const kits = d.kits || [];
    sel.innerHTML = kits.length
      ? kits.map((k) => `<option value="${esc(k.id)}">${esc(k.name || k.id)} (${esc(k.theme || "")})</option>`).join("")
      : `<option value="">нет kits</option>`;
    if (prev && kits.some((k) => k.id === prev)) sel.value = prev;
  } catch (_) { /* optional */ }
}

if ($("doctorDeckBtn")) $("doctorDeckBtn").onclick = async () => {
  if (!requireSlug()) return;
  showStudioOut("Deck Doctor…");
  const r = await fetch("/api/doctor", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug: CURRENT_SLUG }),
  });
  const d = await r.json();
  if (!d.ok && !d.errors) { showStudioOut(`Ошибка: ${d.error || r.status}`); return; }
  const est = d.estimates || {};
  const lines = [
    `Deck Doctor: ${d.ok ? "OK" : "FAIL"} · ${CURRENT_SLUG}`,
    est.slides != null ? `slides=${est.slides} · ~${est.estimated_length_sec}s · frames=${est.frames} · render~${est.estimated_render_sec}s (${est.render_quality || "?"})` : "",
  ].filter(Boolean);
  if ((d.errors || []).length) lines.push("\nERRORS:\n- " + d.errors.join("\n- "));
  if ((d.warnings || []).length) lines.push("\nWARNINGS:\n- " + d.warnings.join("\n- "));
  if (!(d.errors || []).length && !(d.warnings || []).length) lines.push("\nНет ошибок/предупреждений — можно в render.");
  showStudioOut(lines.join("\n"));
};

if ($("claimAuditBtn")) $("claimAuditBtn").onclick = async () => {
  if (!requireSlug()) return;
  const repo = ($("claimAuditRepo")?.value || "").trim();
  if (!repo) { showStudioOut("Укажи путь к repo (pin/experimental) для Claim Audit."); return; }
  showStudioOut("Claim Audit…");
  const r = await fetch("/api/claim-audit", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug: CURRENT_SLUG, repo }),
  });
  const d = await r.json();
  if (d.error && d.ok === false && !d.evidence_errors) { showStudioOut(`Ошибка: ${d.error}`); return; }
  const lines = [
    `Claim Audit: ${d.ok ? "OK" : "FAIL"} · hard_ok=${d.hard_ok} · ${CURRENT_SLUG}`,
    `repo: ${d.repo || repo}`,
  ];
  if ((d.evidence_errors || []).length) lines.push("\nEVIDENCE:\n- " + d.evidence_errors.map((e) => (typeof e === "string" ? e : JSON.stringify(e))).join("\n- "));
  if ((d.safety_warnings || []).length) lines.push("\nSAFETY:\n- " + d.safety_warnings.map((e) => (typeof e === "string" ? e : JSON.stringify(e))).join("\n- "));
  if ((d.unverified_symbols || []).length) lines.push("\nUNVERIFIED SYMBOLS:\n- " + d.unverified_symbols.map((e) => (typeof e === "string" ? e : JSON.stringify(e))).join("\n- "));
  if ((d.unverified_numbers || []).length) lines.push("\nUNVERIFIED NUMBERS:\n- " + d.unverified_numbers.map((e) => (typeof e === "string" ? e : JSON.stringify(e))).join("\n- "));
  if ((d.verified_hits || []).length) lines.push(`\nverified_hits: ${(d.verified_hits || []).length}`);
  showStudioOut(lines.join("\n"));
};

if ($("translateDeckBtn")) $("translateDeckBtn").onclick = async () => {
  if (!requireSlug()) return;
  const target_lang = ($("translateLangSelect")?.value || "en");
  const write = !!($("translateWrite") && $("translateWrite").checked);
  const overwrite = !!($("translateOverwrite") && $("translateOverwrite").checked);
  const offline_only = !!($("translateOfflineOnly") && $("translateOfflineOnly").checked);
  showStudioOut(`Translate → ${target_lang}${write ? " (write)" : " (dry-run)"}…`);
  const r = await fetch("/api/translate-deck", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug: CURRENT_SLUG, target_lang, write, overwrite, offline_only }),
  });
  const d = await r.json();
  if (!d.ok) { showStudioOut(`Ошибка: ${d.error || r.status}`); return; }
  showStudioOut(
    `Translate OK · ${d.source_slug} → ${d.slug} (${d.target_lang}) · slides=${d.slides}` +
    (d.written ? `\nwritten: ${d.path}` : "\ndry-run (галочка write — чтобы сохранить)"),
  );
  if (d.written && d.slug) {
    rememberCurrentSlug(d.slug);
    loadDeck(CURRENT_SLUG);
  }
};

if ($("applyBrandBtn")) $("applyBrandBtn").onclick = async () => {
  if (!requireSlug()) return;
  const brand_kit = ($("brandKitSelect")?.value || "").trim();
  if (!brand_kit) { showStudioOut("Выбери brand kit."); return; }
  const write = !!($("brandWrite") && $("brandWrite").checked);
  const override_existing = !!($("brandOverride") && $("brandOverride").checked);
  showStudioOut(`Brand kit '${brand_kit}'${write ? " (write)" : " (dry-run)"}…`);
  const r = await fetch("/api/brands/apply", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug: CURRENT_SLUG, brand_kit, write, override_existing }),
  });
  const d = await r.json();
  if (!d.ok) { showStudioOut(`Ошибка: ${d.error || r.status}`); return; }
  const changes = d.changes || [];
  showStudioOut(
    `Brand ${d.written ? "applied" : "dry-run"} · ${d.slug} · kit=${d.brand_kit}\n` +
    (changes.length ? "- " + changes.join("\n- ") : "(no field changes)"),
  );
  if (d.written) loadDeck(CURRENT_SLUG);
};

$("critiqueDeckBtn").onclick = async () => {
  if (!requireSlug()) return;
  showStudioOut("Анализирую дек...");
  const r = await fetch("/api/critique", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug: CURRENT_SLUG }),
  });
  const d = await r.json();
  if (!d.ok) { showStudioOut(`Ошибка: ${d.error}`); return; }
  const lines = [`Оценка режиссёра: ${d.score}/100 (слайдов: ${d.slide_count})`];
  if (d.add.length) lines.push("\n+ ДОБАВИТЬ:\n- " + d.add.join("\n- "));
  if (d.remove.length) lines.push("\n- УБРАТЬ / СОКРАТИТЬ:\n- " + d.remove.join("\n- "));
  if (d.upgrade.length) lines.push("\n* УЛУЧШИТЬ:\n- " + d.upgrade.join("\n- "));
  if (!d.add.length && !d.remove.length && !d.upgrade.length) lines.push("\nОтличный баланс — критических замечаний нет!");
  showStudioOut(lines.join("\n"));
};
$("autoFixDeckBtn").onclick = async () => {
  if (!requireSlug()) return;
  showStudioOut("Применяю безопасные авто-исправления...");
  const r = await fetch("/api/critique/autofix", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug: CURRENT_SLUG }),
  });
  const d = await r.json();
  if (!d.ok) { showStudioOut(`Ошибка: ${d.error}`); return; }
  const msg = d.changes.length ? `Исправлено:\n- ${d.changes.join("\n- ")}\nНовая оценка: ${d.critique.score}/100` : `Дек уже в порядке (оценка: ${d.critique.score}/100)`;
  showStudioOut(msg);
  loadDeck(CURRENT_SLUG);
};
$("makeThumbBtn").onclick = async () => {
  if (!requireSlug()) return;
  showStudioOut("Рендерю обложку 1280×720 (Thumbnail Studio)...");
  const r = await fetch("/api/thumbnail", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug: CURRENT_SLUG }),
  });
  const d = await r.json();
  showStudioOut(d.ok ? `OK: обложка сохранена -> ${d.out} (${Math.round((d.bytes || 0) / 1024)} KB)` : `Ошибка: ${d.error}`);
  if (d.ok) loadDeck(CURRENT_SLUG);
};
$("makeShortBtn").onclick = async () => {
  if (!requireSlug()) return;
  showStudioOut("Создаю вертикальную деку 9:16 (Short Cutdown)...");
  const r = await fetch("/api/cutdown", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug: CURRENT_SLUG, max_slides: 4 }),
  });
  const d = await r.json();
  showStudioOut(d.ok ? `OK: создана дека ${d.slug}.json (${d.slides} слайдов, ${d.aspect})` : `Ошибка: ${d.error}`);
  if (d.ok) {
    rememberCurrentSlug(d.slug);
    await poll();
    $("deckSelect").value = d.slug;
    loadDeck(d.slug);
  }
};
function setMediaQaResultPill(d) {
  const el = $("stMediaQaResult");
  if (!el) return;
  const hard = Number(d.hard_fails || 0);
  if (d.ok && hard === 0) {
    el.className = "pill checked";
    el.textContent = "QA checked · not grade";
    el.title = (d.honesty || "hard_fails=0 is Media QA integrity only — , not authentic.");
  } else {
    el.className = "pill err";
    el.textContent = `QA fail · hard=${hard}`;
    el.title = "Media QA hard fail — do not publish";
  }
}

$("runQaBtn").onclick = async () => {
  if (!requireSlug()) return;
  showStudioOut("Запускаю Media QA Gate (LUFS, True Peak, тишина)...");
  const r = await fetch("/api/qa", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug: CURRENT_SLUG, expect_loudnorm: true }),
  });
  const d = await r.json();
  if (d.error) { showStudioOut(`Ошибка: ${d.error}`); return; }
  setMediaQaResultPill(d);
  const hard = Number(d.hard_fails || 0);
  const status = (d.ok && hard === 0)
    ? "checked (integrity check)"
    : `FAIL (hard_fails=${hard})`;
  const failedChecks = (d.checks || []).filter((c) => c && c.ok === false && c.severity === "hard");
  const fails = failedChecks.length
    ? `\nHard fails:\n- ${failedChecks.map((c) => c.name || c.id || JSON.stringify(c)).join("\n- ")}`
    : "";
  const au = d.audio || {};
  showStudioOut(`Media QA: ${status} | LUFS=${au.integrated_lufs ?? "?"} | TP=${au.true_peak_dbtp ?? "?"} dBTP | max_silence=${au.max_interior_silence_sec ?? "?"}s${fails}`);
  loadDeck(CURRENT_SLUG);
};
$("planPackBtn").onclick = async () => {
  if (!requireSlug()) return;
  showStudioOut("Строю план мультиформатного Video Pack...");
  const r = await fetch("/api/video-pack/plan", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug: CURRENT_SLUG, include_short: true, include_thumbnail: true }),
  });
  const d = await r.json();
  showStudioOut(d.ok ? JSON.stringify(d, null, 2) : `Ошибка: ${d.error}`);
};
$("buildPackBtn").onclick = async () => {
  if (!requireSlug()) return;
  showStudioOut("Запускаю фоновую сборку Video Pack (16:9 + 9:16 Short + обложка)...");
  const r = await fetch("/api/video-pack/build", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug: CURRENT_SLUG, include_short: true, include_thumbnail: true }),
  });
  const d = await r.json();
  showStudioOut(d.ok ? `Сборка Video Pack запущена для ${d.slug} — следите в «Логах».` : `Ошибка: ${d.error}`);
  if (d.ok) document.querySelector('[data-tab="logs"]').click();
};

window.createDeckFromIdea = async (idx) => {
  const idea = LAST_IDEAS[idx];
  if (!idea) return;
  $("ideaMsg").textContent = "Создаю черновик де́ка...";
  const r = await fetch("/api/ideas/to-deck", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ idea, overwrite: false }),
  });
  const d = await r.json();
  if (!d.ok) { $("ideaMsg").textContent = `Ошибка: ${d.error}`; return; }
  $("ideaMsg").textContent = `Дек создан: ${d.slug}.json — открываю в редакторе.`;
  rememberCurrentSlug(d.slug);
  await poll();
  $("deckSelect").value = d.slug;
  loadDeck(d.slug);
  document.querySelector('[data-tab="edit"]').click();
};

/* ---------- MARKDOWN IMPORT ---------- */
$("mdImportBtn").onclick = async () => {
  const text = $("mdImportInput").value;
  if (!text.trim()) { $("mdImportMsg").textContent = "Error: empty"; return; }
  $("mdImportMsg").textContent = "...";
  const r = await fetch("/api/import-md", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ markdown: text }),
  });
  const d = await r.json();
  $("mdImportMsg").textContent = d.ok ? `OK (${d.slug})` : `Error: ${d.error}`;
  if (d.ok) {
    rememberCurrentSlug(d.slug);
    await poll();
    $("deckSelect").value = d.slug;
    loadDeck(d.slug);
  }
};

/* ---------- OFFICE (PPTX/PDF) IMPORT ---------- */
if ($("officeImportBtn")) $("officeImportBtn").onclick = async () => {
  const fileEl = $("officeImportFile");
  const msg = $("officeImportMsg");
  const f = fileEl && fileEl.files && fileEl.files[0];
  if (!f) { if (msg) msg.textContent = "Выбери .pptx или .pdf"; return; }
  if (msg) msg.textContent = "Импорт…";
  const q = new URLSearchParams({
    filename: f.name,
    overwrite: ($("officeOverwrite") && $("officeOverwrite").checked) ? "1" : "0",
    lang: "en",
  });
  const r = await fetch(`/api/import-office?${q.toString()}`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: f,
  });
  const d = await r.json();
  if (msg) msg.textContent = d.ok ? `OK · ${d.slug} · slides=${d.slides}` : `Отказ: ${d.error || r.status}`;
  if (d.ok) {
    rememberCurrentSlug(d.slug);
    await poll();
    if ($("deckSelect")) $("deckSelect").value = d.slug;
    loadDeck(d.slug);
  }
};

/* ---------- VIDEO MERGER ---------- */
function renderMergeLists() {
  const videos = (STATE && STATE.videos) || [];
  const av = $("availVideos");
  av.innerHTML = videos.map((v) =>
    `<div class="clip-row">
       <div><b>${esc(v.slug)}</b> <span style="font-size:0.78rem;color:var(--muted);">(${v.mb} MB)</span></div>
       <button class="btn sm" onclick="addClip('${esc(v.slug)}')">${esc(T("merge_add"))}</button>
     </div>`
  ).join("") || `<div style="color:var(--muted);font-size:0.84rem;">—</div>`;

  const q = $("mergeQueue");
  if (!MERGE_QUEUE.length) {
    q.innerHTML = `<div style="color:var(--muted);font-size:0.84rem;padding:10px 0;">${esc(T("merge_empty"))}</div>`;
  } else {
    q.innerHTML = MERGE_QUEUE.map((slug, idx) =>
      `<div class="clip-row">
         <div><b>#${idx + 1}</b> · ${esc(slug)}.mp4</div>
         <div class="row" style="gap:4px;">
           <button class="btn sm" onclick="moveClip(${idx}, -1)" ${idx === 0 ? "disabled" : ""}>↑</button>
           <button class="btn sm" onclick="moveClip(${idx}, 1)" ${idx === MERGE_QUEUE.length - 1 ? "disabled" : ""}>↓</button>
           <button class="btn sm" onclick="removeClip(${idx})">✕</button>
         </div>
       </div>`
    ).join("");
  }
}

window.addClip = (slug) => { MERGE_QUEUE.push(slug); renderMergeLists(); };
window.removeClip = (idx) => { MERGE_QUEUE.splice(idx, 1); renderMergeLists(); };
window.moveClip = (idx, dir) => {
  const j = idx + dir;
  if (j < 0 || j >= MERGE_QUEUE.length) return;
  [MERGE_QUEUE[idx], MERGE_QUEUE[j]] = [MERGE_QUEUE[j], MERGE_QUEUE[idx]];
  renderMergeLists();
};

$("mergeBtn").onclick = async () => {
  const outSlug = $("mergeOutSlug").value.trim();
  $("mergeMsg").textContent = "...";
  const r = await fetch("/api/merge", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ out_slug: outSlug, clips: MERGE_QUEUE }),
  });
  const d = await r.json();
  $("mergeMsg").textContent = d.ok ? `OK (${d.slug}.mp4)` : `Error: ${d.error}`;
  if (d.ok) document.querySelector('[data-tab="logs"]').click();
  poll();
};

function showMergedPreview(slug) {
  const v = ((STATE && STATE.videos) || []).find((x) => x.slug === slug);
  if (!v) return;
  const player = $("mergedVideoPlayer");
  player.src = `/video/${encodeURIComponent(slug)}.mp4?t=${v.mtime}`;
  const links = [`<a class="btn" href="/video/${encodeURIComponent(slug)}.mp4" download="${slug}.mp4">${esc(T("dl_mp4"))}</a>`];
  if (v.has_srt) links.push(`<a class="btn" href="/out/${encodeURIComponent(slug)}.srt" download="${slug}.srt">SRT</a>`);
  if (v.has_vtt) links.push(`<a class="btn" href="/out/${encodeURIComponent(slug)}.vtt" download="${slug}.vtt">VTT</a>`);
  if (v.has_thumb) links.push(`<a class="btn" href="/out/${encodeURIComponent(slug)}_thumb.png" download="${slug}_thumb.png">${esc(T("dl_thumb"))}</a>`);
  links.push(`<button class="btn primary" onclick="uploadToTikTok('${esc(slug)}','inbox','')">${esc(T("tt_merged_btn"))}</button>`);
  $("mergedLinks").innerHTML = links.join("");
}

// Live preview: the same DupPresenter component as the final render, mounted in @remotion/player.
// The bundle (scripts/console_static/player.js) is generated by `npm run build:player` and loaded on demand.
let livePlayerReady = null;
function loadLivePlayer() {
  if (livePlayerReady) return livePlayerReady;
  livePlayerReady = new Promise((resolve, reject) => {
    const css = document.createElement("link");
    css.rel = "stylesheet";
    css.href = "/player/player.css";
    document.head.appendChild(css);
    const script = document.createElement("script");
    script.src = "/player/player.js";
    script.onload = () => (window.DupPlayer ? resolve() : reject(new Error("player bundle loaded without DupPlayer")));
    script.onerror = () => {
      livePlayerReady = null;
      reject(new Error("player bundle missing: run npm run build:player"));
    };
    document.body.appendChild(script);
  });
  return livePlayerReady;
}

window.openLivePreview = async () => {
  const msg = $("livePreviewMsg");
  msg.textContent = "...";
  try {
    const slug = (CURRENT_SLUG || ($("deckSelect") && $("deckSelect").value) || "").trim();
    const r = await fetch("/api/preview/resolved" + (slug ? ("?slug=" + encodeURIComponent(slug)) : ""));
    const d = await r.json();
    if (!d.ok) {
      msg.textContent = d.error;
      return;
    }
    await loadLivePlayer();
    window.DupPlayer.mount($("livePreviewHost"), d.deck);
    msg.textContent = "";
  } catch (e) {
    msg.textContent = `Error: ${(e && e.message) || e}`;
  }
};

window.uploadToTikTok = async (slug, mode, caption) => {
  if (!slug) return;
  $("ttMsg").textContent = "...";
  $("mergeMsg").textContent = "...";
  const r = await fetch("/api/tiktok/upload", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug, mode: mode || "inbox", caption: caption || "" }),
  });
  const d = await r.json();
  const text = d.ok ? `OK → TikTok (${d.mode})` : `Error: ${d.error}`;
  $("ttMsg").textContent = text;
  $("mergeMsg").textContent = text;
  if (d.ok) document.querySelector('[data-tab="logs"]').click();
  poll();
};

$("ttUploadBtn").onclick = () => {
  uploadToTikTok(CURRENT_SLUG, $("ttModeSelect").value, $("ttCaptionInput").value.trim());
};

$("ttRecheckBtn").onclick = async () => {
  $("ttMsg").textContent = "...";
  const r = await fetch("/api/tiktok/recheck", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
  const d = await r.json();
  $("ttMsg").textContent = d.ok ? "Проверка ожидающих запущена (см. лог)" : `Error: ${d.error || "recheck failed"}`;
  if (d.ok) document.querySelector('[data-tab="logs"]').click();
  poll();
};

$("ttRefreshBtn").onclick = async () => {
  $("ttMsg").textContent = "...";
  const r = await fetch("/api/tiktok/refresh", { method: "POST", body: "{}" });
  const d = await r.json();
  $("ttMsg").textContent = d.ok
    ? `Token OK (expires_in=${d.expires_in || "?"}s)`
    : `Error: ${d.error || "refresh failed"}`;
  poll();
};

$("deckSelect").onchange = () => loadDeck($("deckSelect").value);

function esc(s) {
  return String(s || "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

async function loadDeck(slug) {
  if (!slug) return;
  rememberCurrentSlug(slug);
  loadStoryboard(slug);
  const r = await fetch("/api/deck?slug=" + encodeURIComponent(slug));
  const d = await r.json();
  if (!d.ok) return;
  const deck = d.deck;
  if (typeof syncSlideSelectors === "function") syncSlideSelectors(deck);
  const spk = String((deck.voice && deck.voice.speaker) || "");
  const enSpeaker = /^(en_|af_|am_|bf_|bm_)/.test(spk);
  CURRENT_LANG = deck.lang || (deck.voice && deck.voice.lang) || (enSpeaker ? "en" : "ru");
  syncVoices($("speakerSelect"), CURRENT_LANG, deck.voice && deck.voice.speaker);
  syncThemes($("editThemeSelect"), deck.theme || "neon_cyber");
  $("editAspectSelect").value = deck.aspect || "16:9";
  LOADED_ASPECT = deck.aspect || "16:9";
  $("editVoiceModeSelect").value = (deck.voice && deck.voice.mode) || "single";
  $("editCaptionsCheck").checked = deck.burn_captions !== false;
  $("editCaptionStyleSelect").value = ["box", "karaoke", "bold", "minimal", "highlight"].includes(deck.caption_style) ? deck.caption_style : "box";
  $("editBgCheck").checked = !!(deck.background && deck.background.enabled);
  $("editBgProvider").value = (deck.background && deck.background.provider) || "pixabay";
  $("editMusicCheck").checked = !!(deck.music && deck.music.enabled);
  $("ttCaptionInput").value = [deck.brand, (deck.slides && deck.slides[0] && deck.slides[0].title) || ""].filter(Boolean).join(" — ").slice(0, 150);

  const video = $("videoPlayer");
  video.innerHTML = "";
  if (d.has_mp4) {
    video.src = `/video/${encodeURIComponent(slug)}.mp4?t=${d.mp4_mtime}`;
    if (d.has_vtt) {
      const tr = document.createElement("track");
      tr.kind = "subtitles"; tr.label = CURRENT_LANG.toUpperCase(); tr.srclang = CURRENT_LANG;
      tr.src = `/out/${encodeURIComponent(slug)}.vtt?t=${d.mp4_mtime}`; tr.default = true;
      video.appendChild(tr);
    }
  } else if (d.has_draft) {
    video.src = `/video/${encodeURIComponent(slug)}_draft.mp4?t=${Date.now()}`;
  } else {
    video.removeAttribute("src"); video.load();
  }

  const links = [];
  if (d.has_mp4) links.push(`<a class="btn sm" href="/video/${encodeURIComponent(slug)}.mp4" download="${slug}.mp4">${esc(T("dl_mp4"))}</a>`);
  if (d.has_draft) links.push(`<a class="btn sm" href="/video/${encodeURIComponent(slug)}_draft.mp4" download="${slug}_draft.mp4">Черновик MP4</a>`);
  if (d.has_srt) links.push(`<a class="btn sm" href="/out/${encodeURIComponent(slug)}.srt" download="${slug}.srt">SRT</a>`);
  if (d.has_vtt) links.push(`<a class="btn sm" href="/out/${encodeURIComponent(slug)}.vtt" download="${slug}.vtt">VTT</a>`);
  if (d.has_thumb) links.push(`<a class="btn sm" href="/out/${encodeURIComponent(slug)}_thumb.png" download="${slug}_thumb.png">${esc(T("dl_thumb"))}</a>`);
  if (d.has_cover) links.push(`<a class="btn sm" href="/out/${encodeURIComponent(slug)}_cover.png" download="${slug}_cover.png">Cover 1280×720</a>`);
  if (d.has_post_copy) {
    links.push(`<a class="btn sm" href="/out/${encodeURIComponent(slug)}_post_copy.md" download="${slug}_post_copy.md">Пост + атрибуция</a>`);
    links.push(`<button class="btn sm" onclick="copyPostCopy('${esc(slug)}')">Копировать пост</button>`);
  }
  if (d.has_chapters) links.push(`<a class="btn sm" href="/out/${encodeURIComponent(slug)}_chapters.txt" download="${slug}_chapters.txt">Главы</a>`);
  if (d.has_credits) links.push(`<a class="btn sm" href="/out/${encodeURIComponent(slug)}_visual_credits.txt" download="${slug}_visual_credits.txt">Атрибуция</a>`);
  if (d.has_qa) {
    const q = d.qa_summary || {};
    const qLbl = q.ok ? `QA PASS (${q.lufs ?? "?"} LUFS)` : "QA FAIL";
    links.push(`<a class="btn sm" href="/out/${encodeURIComponent(slug)}_qa.json" download="${slug}_qa.json">${esc(qLbl)}</a>`);
  }
  $("assetLinks").innerHTML = links.join("");

  const thumb = $("thumbImg");
  if (d.has_thumb) { thumb.src = `/out/${encodeURIComponent(slug)}_thumb.png?t=${d.thumb_mtime}`; thumb.classList.remove("hidden"); }
  else { thumb.classList.add("hidden"); }

  renderTimeline(d.timeline || []);

  const box = $("slidesList");
  box.innerHTML = "";
  (deck.slides || []).forEach((s, i) => {
    const div = document.createElement("div");
    div.className = "slide-card";
    div.dataset.sid = s.id;
    const voicePlain = s.voice_text || String(s.voice_ssml || "").replace(/<[^>]+>/g, " ").replace(/\+/g, "").replace(/\s+/g, " ").trim();
    const bulletsHtml = (s.bullets || []).map((b) =>
      `<div class="bullet-edit">
         <input type="text" class="b-title" value="${esc(b.title)}"/>
         <input type="text" class="b-desc" value="${esc(b.desc)}"/>
       </div>`
    ).join("");
    const kpisHtml = (s.kpis || []).map((k) =>
      `<div class="kpi-edit" style="display:grid;grid-template-columns:1fr 2fr;gap:6px;margin-top:6px;">
         <input type="text" class="k-value" value="${esc(k.value)}" placeholder="1339"/>
         <input type="text" class="k-label" value="${esc(k.label)}" placeholder="Label"/>
       </div>`
    ).join("");
    const extraInfo = s.code ? `<code>${esc(s.code.filename)}</code>` : (s.arch ? `Arch: ${(s.arch.nodes || []).length} nodes` : "");
    const mediaRel = slideMediaFile(s);
    const acceptsMedia = ["cinema_clip", "broll_cinematic", "screenshot"].includes(s.type);
    const mediaThumbHtml = mediaRel
      ? (/\.(mp4|webm)$/i.test(mediaRel)
          ? `<video class="drop-thumb" src="/public/${encodeURI(mediaRel)}?t=${Date.now()}" muted playsinline></video>`
          : `<img class="drop-thumb" src="/public/${encodeURI(mediaRel)}?t=${Date.now()}" alt="${esc(s.id)}"/>`)
      : "";
    const dropHint = s.type === "cinema_clip"
      ? "Перетащи сюда видео (MP4/WebM) или фото из Windows / архива"
      : "Перетащи сюда картинку (JPG/PNG/WebP) из Windows / архива";
    const dropZoneHtml = acceptsMedia
      ? `<div class="drop-zone" data-drop-sid="${esc(s.id)}" data-media-file="${esc(mediaRel || "")}">
           ${mediaThumbHtml}
           <div style="flex:1;min-width:0;">
             <div style="color:var(--ink);font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${mediaRel ? esc(mediaRel) : esc(dropHint)}</div>
             <div class="drop-status" style="font-size:0.72rem;margin-top:2px;">${mediaRel ? "Клик — открыть в Инспекторе · Drop — заменить медиа" : "HTML5 Drag & Drop (до 100 МБ, без системного окна)"}</div>
           </div>
         </div>`
      : "";
    const cin = (s.type === "cinema_clip" && s.cinema && !s.cinema.shots && s.cinema.src) ? s.cinema : null;
    const clipEditHtml = cin
      ? `<div class="row cinema-clip-edit" style="gap:8px;flex-wrap:wrap;align-items:end;margin-top:8px;padding:8px;border:1px solid var(--border);border-radius:8px;">
           <div><label style="font-size:0.72rem;">trim start</label><input type="number" class="cc-start" min="0" step="0.1" value="${Number(cin.start_sec || 0)}" style="width:5rem;"/></div>
           <div><label style="font-size:0.72rem;">trim end</label><input type="number" class="cc-end" min="0" step="0.1" value="${cin.end_sec != null ? Number(cin.end_sec) : ""}" placeholder="clip end" style="width:5rem;"/></div>
           <button type="button" class="btn sm cc-trim-btn">Trim</button>
           <div><label style="font-size:0.72rem;">split at</label><input type="number" class="cc-at" min="0.1" step="0.1" value="" style="width:5rem;"/></div>
           <button type="button" class="btn sm cc-split-btn">Split</button>
           <span class="cc-edit-msg" style="font-size:0.72rem;color:var(--muted);"></span>
         </div>`
      : "";
    div.innerHTML = `
      <div class="head"><span>#${i + 1} · ${esc(s.type)} · ${esc(s.tag)}</span><span>${extraInfo}</span></div>
      <input type="text" class="s-title" value="${esc(s.title)}"/>
      <input type="text" class="s-sub" value="${esc(s.subtitle || s.tagline || "")}" style="margin-top:6px;"/>
      <input type="text" class="s-bgq" value="${esc(s.background_query || "")}" placeholder="${esc(T("bgq_ph"))}" style="margin-top:6px;"/>
      ${dropZoneHtml}
      ${clipEditHtml}
      ${bulletsHtml}
      ${kpisHtml}
      <label>${esc(T("voice_lbl"))}</label>
      <textarea class="s-voice">${esc(voicePlain)}</textarea>
    `;
    const dz = div.querySelector(".drop-zone");
    if (dz) wireDropZone(dz, s.id, mediaRel);
    if (cin) wireCinemaClipEdit(div, s.id);
    box.appendChild(div);
  });

  const hbox = $("historyList");
  if (!d.history || !d.history.length) {
    hbox.textContent = "—";
  } else {
    hbox.innerHTML = d.history.slice().reverse().map((h) =>
      `<div style="padding:6px 0;border-bottom:1px solid var(--line);"><b>v${h.version}</b> · <code>${esc(h.model || "")}</code> · <code>${esc(h.lang || "ru")}</code> — ${esc(h.feedback || "initial")}</div>`
    ).join("");
  }
}

let INSPECTED_FILE = "";
let LAST_ARCHIVE_RESULTS = [];

async function cinemaClipEdit(slideId, payload, msgEl) {
  if (!CURRENT_SLUG) {
    if (msgEl) msgEl.textContent = "Нет slug";
    return;
  }
  if (msgEl) msgEl.textContent = "Сохраняю…";
  const r = await fetch("/api/cinema/clip_edit", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ slug: CURRENT_SLUG, slide_id: slideId, ...payload }),
  });
  const d = await r.json();
  if (!d.ok) {
    if (msgEl) msgEl.textContent = "Отказ: " + (d.error || r.status);
    return;
  }
  if (msgEl) msgEl.textContent = `OK · ${d.action} · slides=${d.slide_count}`;
  await loadDeck(CURRENT_SLUG);
}

function wireCinemaClipEdit(card, slideId) {
  const msg = card.querySelector(".cc-edit-msg");
  const trimBtn = card.querySelector(".cc-trim-btn");
  const splitBtn = card.querySelector(".cc-split-btn");
  if (trimBtn) {
    trimBtn.onclick = () => {
      const start = Number(card.querySelector(".cc-start")?.value);
      const endRaw = card.querySelector(".cc-end")?.value;
      const end = endRaw === "" || endRaw == null ? null : Number(endRaw);
      if (!Number.isFinite(start) || start < 0) {
        if (msg) msg.textContent = "start_sec ≥ 0";
        return;
      }
      if (end != null && (!Number.isFinite(end) || end <= start)) {
        if (msg) msg.textContent = "end_sec > start_sec";
        return;
      }
      cinemaClipEdit(slideId, { action: "trim", start_sec: start, end_sec: end }, msg);
    };
  }
  if (splitBtn) {
    splitBtn.onclick = () => {
      const at = Number(card.querySelector(".cc-at")?.value);
      if (!Number.isFinite(at) || at <= 0) {
        if (msg) msg.textContent = "at_sec > 0";
        return;
      }
      cinemaClipEdit(slideId, { action: "split", at_sec: at }, msg);
    };
  }
}

function slideMediaFile(s) {
  if (!s) return "";
  if (s.type === "cinema_clip" && s.cinema) {
    if (s.cinema.src) return String(s.cinema.src);
    if (Array.isArray(s.cinema.shots) && s.cinema.shots.length && s.cinema.shots[0].src) {
      return String(s.cinema.shots[0].src);
    }
  }
  if (s.type === "broll_cinematic" && s.broll && s.broll.image) return String(s.broll.image);
  if (s.type === "screenshot" && s.screenshot && s.screenshot.image) return String(s.screenshot.image);
  return "";
}

function wireDropZone(dz, slideId, currentFile) {
  dz.addEventListener("click", () => {
    const f = dz.dataset.mediaFile || currentFile;
    if (f) inspectSlideAsset(f);
  });
  dz.addEventListener("dragover", (e) => {
    e.preventDefault();
    dz.classList.add("dragover");
  });
  dz.addEventListener("dragleave", () => dz.classList.remove("dragover"));
  dz.addEventListener("drop", async (e) => {
    e.preventDefault();
    dz.classList.remove("dragover");
    const statusEl = dz.querySelector(".drop-status");
    if (!requireSlug(statusEl)) return;
    const setSt = (msg) => { if (statusEl) statusEl.textContent = msg; };

    // 1) Dragged from built-in Archive Search
    const arcRaw = e.dataTransfer.getData("application/x-dup-archive");
    if (arcRaw) {
      let cand;
      try { cand = JSON.parse(arcRaw); } catch { setSt("Ошибка данных архива"); return; }
      setSt(`Скачиваю из ${cand.source || "архива"}...`);
      const r = await fetch("/api/assets/upload", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          slug: CURRENT_SLUG,
          slide_id: slideId,
          url: cand.asset_url,
          meta: {
            title: cand.title || "",
            creator: cand.creator || "",
            source: cand.source || "",
            license: cand.license || "",
            license_url: cand.license_url || "",
            page_url: cand.page_url || "",
          },
        }),
      });
      const d = await r.json();
      if (!d.ok) { setSt(`Ошибка: ${d.error}`); return; }
      setSt(`Привязано: ${d.asset.file}`);
      await loadDeck(CURRENT_SLUG);
      inspectSlideAsset(d.asset.file);
      return;
    }

    // 2) Local file dragged from Windows Explorer
    const file = e.dataTransfer.files && e.dataTransfer.files[0];
    if (file) {
      if (file.size > 100 * 1024 * 1024) {
        setSt("Ошибка: файл больше 100 МБ");
        return;
      }
      setSt(`Загружаю ${file.name} (${(file.size / 1048576).toFixed(1)} МБ)...`);
      const q = new URLSearchParams({ slug: CURRENT_SLUG, slide_id: slideId, filename: file.name });
      const r = await fetch(`/api/assets/upload?${q.toString()}`, {
        method: "POST",
        headers: { "Content-Type": file.type || "application/octet-stream" },
        body: file,
      });
      const d = await r.json();
      if (!d.ok) { setSt(`Ошибка: ${d.error}`); return; }
      setSt(`Привязано: ${d.asset.file}`);
      await loadDeck(CURRENT_SLUG);
      inspectSlideAsset(d.asset.file);
      return;
    }

    // 3) https:// URL dragged from another browser tab
    const uri = (e.dataTransfer.getData("text/uri-list") || e.dataTransfer.getData("text/plain") || "").trim().split(/\r?\n/)[0];
    if (uri && /^https:\/\//i.test(uri)) {
      setSt("Скачиваю по https:// ссылке...");
      const r = await fetch("/api/assets/upload", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slug: CURRENT_SLUG, slide_id: slideId, url: uri }),
      });
      const d = await r.json();
      if (!d.ok) { setSt(`Ошибка: ${d.error}`); return; }
      setSt(`Привязано: ${d.asset.file}`);
      await loadDeck(CURRENT_SLUG);
      inspectSlideAsset(d.asset.file);
      return;
    }
    setSt("Не удалось распознать файл или https:// ссылку");
  });
}

async function inspectSlideAsset(relFile) {
  if (!CURRENT_SLUG || !relFile) return;
  INSPECTED_FILE = relFile;
  $("inspMsg").textContent = "Загружаю...";
  const q = new URLSearchParams({ slug: CURRENT_SLUG, file: relFile });
  const r = await fetch(`/api/assets/inspect?${q.toString()}`);
  const d = await r.json();
  if (!d.ok) { $("inspMsg").textContent = `Ошибка: ${d.error}`; return; }
  const a = d.asset;
  const lic = (a.license || "unknown").toUpperCase();
  const pill = $("inspLicPill");
  pill.className = `pill ${a.needs_credit ? "run" : (["CC0", "PDM", "OWN", "NASA-MEDIA"].includes(lic) ? "ok" : "err")}`;
  pill.textContent = a.needs_credit ? `${lic} · нужна атрибуция` : lic;

  const sizeMb = a.bytes >= 1048576 ? `${(a.bytes / 1048576).toFixed(2)} MB` : `${Math.round((a.bytes || 0) / 1024)} KB`;
  const dur = a.duration_sec ? ` · ${a.duration_sec}s` : "";
  $("inspSpecs").textContent = `${a.file} | ${a.format || a.kind} · ${a.width || "?"}×${a.height || "?"}${dur} · ${sizeMb}`;
  $("inspPreview").innerHTML = a.kind === "video"
    ? `<video src="/public/${encodeURI(a.file)}?t=${Date.now()}" controls muted style="max-height:170px;width:100%;border-radius:8px;"></video>`
    : `<img src="/public/${encodeURI(a.file)}?t=${Date.now()}" style="max-height:170px;width:100%;object-fit:contain;border-radius:8px;background:#000;border:1px solid var(--line);"/>`;

  $("inspTitle").value = a.title || "";
  $("inspCreator").value = a.creator || "";
  $("inspLicense").value = ["own", "cc0", "pdm", "nasa-media", "by", "by-sa", "unknown"].includes(a.license) ? a.license : "unknown";
  $("inspSource").value = a.source || "";
  $("inspPageUrl").value = a.page_url || "";
  $("inspLicUrl").value = a.license_url || "";
  $("inspForm").classList.remove("hidden");
  $("inspMsg").textContent = a.probe_error ? `Не удалось прочитать параметры файла: ${a.probe_error}` : "";
}

$("inspSaveBtn").onclick = async () => {
  if (!CURRENT_SLUG || !INSPECTED_FILE) return;
  $("inspMsg").textContent = "Сохраняю...";
  const r = await fetch("/api/assets/meta", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      slug: CURRENT_SLUG,
      file: INSPECTED_FILE,
      meta: {
        title: $("inspTitle").value.trim(),
        creator: $("inspCreator").value.trim(),
        license: $("inspLicense").value,
        source: $("inspSource").value.trim(),
        page_url: $("inspPageUrl").value.trim(),
        license_url: $("inspLicUrl").value.trim(),
      },
    }),
  });
  const d = await r.json();
  $("inspMsg").textContent = d.ok ? "Сохранено (учтётся в _post_copy.md)" : `Ошибка: ${d.error}`;
  if (d.ok) inspectSlideAsset(INSPECTED_FILE);
};

async function runArchiveSearch() {
  const q = ($("arcQuery").value || "").trim();
  if (q.length < 2) { $("arcMsg").textContent = "Введите минимум 2 символа."; return; }
  $("arcMsg").textContent = "Ищу в Wikimedia / NASA / Openverse...";
  $("arcResults").innerHTML = "";
  const qs = new URLSearchParams({ q, kind: $("arcKind").value, limit: "8" });
  const r = await fetch(`/api/assets/search?${qs.toString()}`);
  const d = await r.json();
  if (!d.ok) { $("arcMsg").textContent = `Ошибка: ${d.error}`; return; }
  LAST_ARCHIVE_RESULTS = d.results || [];
  $("arcMsg").textContent = LAST_ARCHIVE_RESULTS.length
    ? `Найдено: ${LAST_ARCHIVE_RESULTS.length}. Перетащи карточку на любой слайд справа.`
    : "Ничего не найдено по этому запросу.";
  $("arcResults").innerHTML = LAST_ARCHIVE_RESULTS.map((c, idx) => {
    const lic = String(c.license || "?").toUpperCase();
    const licCls = c.needs_credit ? "run" : "ok";
    const dims = c.width && c.height ? `${c.width}×${c.height}` : c.kind;
    return `
      <div class="arc-card" draggable="true" data-arc-idx="${idx}" title="Перетащи на слайд справа">
        <img src="${esc(c.thumb_url)}" alt="${esc(c.title)}" loading="lazy"/>
        <div style="margin-top:4px;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${esc(c.title)}</div>
        <div class="row" style="justify-content:space-between;margin-top:4px;gap:4px;">
          <span class="pill ${licCls}" style="font-size:0.64rem;padding:1px 6px;">${esc(lic)}</span>
          <span style="color:var(--muted);font-size:0.66rem;">${esc(c.source)} · ${esc(dims)}</span>
        </div>
      </div>`;
  }).join("");
  $("arcResults").querySelectorAll(".arc-card").forEach((el) => {
    el.addEventListener("dragstart", (e) => {
      const idx = Number(el.dataset.arcIdx);
      const item = LAST_ARCHIVE_RESULTS[idx];
      if (!item) return;
      e.dataTransfer.setData("application/x-dup-archive", JSON.stringify(item));
      e.dataTransfer.effectAllowed = "copy";
    });
  });
}

$("arcSearchBtn").onclick = runArchiveSearch;
$("arcQuery").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); runArchiveSearch(); } });

window.copyPostCopy = async (slug) => {
  if (!slug) return;
  try {
    const r = await fetch(`/out/${encodeURIComponent(slug)}_post_copy.md`);
    if (!r.ok) { $("ttMsg").textContent = "Файл поста не найден"; return; }
    const text = await r.text();
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(text);
      $("ttMsg").textContent = "Текст поста (с атрибуцией) скопирован в буфер";
    } else {
      showStudioOut(text);
      $("ttMsg").textContent = "Текст поста открыт выше в блоке «Студийные инструменты»";
    }
  } catch (err) {
    $("ttMsg").textContent = `Ошибка копирования: ${err}`;
  }
};

let LAST_JOB_STATUS = "";
async function poll() {
  try {
    const r = await fetch("/api/state");
    STATE = await r.json();
  } catch { return; }
  const p = STATE.provider || {};
  const sys = p.system || {};
  const chosenProv = $("providerSelect") ? $("providerSelect").value : (p.default_provider || "ollama");
  const chosenModel = $("modelSelect") ? $("modelSelect").value : "";
  $("providerBadge").textContent = chosenProv === "cloud"
    ? `${T("prov_lbl")} в форме: cloud (${chosenModel || p.cloud_model || "API"})`
    : `${T("prov_lbl")} в форме: local (${chosenModel || p.ollama_model || "ollama"})`;
  if ($("studioWhereLine")) {
    const inet = INTERNET_STATE || {};
    const mode = window.dupPower && window.dupPower.state ? (window.dupPower.state() || {}).mode : "";
    $("studioWhereLine").textContent = (!inet.enabled || mode === "local")
      ? "Где считать: этот компьютер, без интернета"
      : inet.online
        ? "Где считать: интернет включён"
        : "Где считать: интернет включён, но сети сейчас нет";
  }
  const badge = (label, ok, warn, tip) => `<span class="pill ${ok ? "ok" : warn ? "run" : "err"}" style="font-size:0.68rem;" title="${esc(tip || label)}">${esc(label)}</span>`;
  const tt = sys.tiktok || {};
  const ttLabel = tt.can_auto_refresh ? "TikTok:AUTO" : (tt.access_token_set ? "TikTok:OK" : "TikTok:OFF");
  const ollamaModels = (sys.ollama_models || []).join(", ");
  $("sysStatus").innerHTML = [
    badge(
      sys.ollama_online ? `Ollama:${(sys.ollama_models || []).length}` : "Ollama:OFF",
      !!sys.ollama_online, false,
      sys.ollama_online ? `Локальная Ollama онлайн. Модели: ${ollamaModels || "нет"}` : "Локальная Ollama не запущена (нажми «Авто-настройка / Ollama»)"
    ),
    badge(
      sys.cloud_configured ? "Cloud:OK" : "Cloud:off",
      !!sys.cloud_configured, true,
      sys.cloud_configured ? `Облачный LLM настроен (${sys.cloud_model || "API"})` : "Облачный ключ LLM не задан в окружении"
    ),
    badge(
      ttLabel, !!tt.ready, !!tt.access_token_set && !tt.can_auto_refresh,
      tt.can_auto_refresh ? "TikTok API: токен и авто-обновление настроены" : (tt.access_token_set ? "TikTok API: токен есть, авто-обновление не настроено" : "TikTok API: не настроен")
    ),
    badge(
      sys.silero_ru_ready ? "RU:OK" : "RU:auto",
      !!sys.silero_ru_ready, true,
      sys.silero_ru_ready ? "Офлайн-голос Silero RU готов на диске" : "Офлайн-голос Silero RU скачается автоматически при сборке"
    ),
    badge(
      sys.silero_en_ready ? "EN:OK" : "EN:auto",
      !!sys.silero_en_ready, true,
      sys.silero_en_ready ? "Офлайн-голос EN готов на диске" : "Офлайн-голос EN скачается автоматически при сборке"
    ),
    badge(
      sys.ffmpeg_ready && sys.remotion_ready ? "FFmpeg:OK" : "FFmpeg:ERR",
      !!(sys.ffmpeg_ready && sys.remotion_ready), false,
      sys.ffmpeg_ready && sys.remotion_ready ? "FFmpeg и Remotion готовы к рендеру" : "FFmpeg или Remotion не найдены"
    ),
  ].join("");
  if ($("webSearchHint")) {
    window.WS_HINT_BASE = sys.web_search_provider
      ? `Ключ поиска настроен: ${sys.web_search_provider}`
      : "Ключ SERPER_API_KEY / BRAVE_API_KEY не задан (при включении будет fail-closed)";
    syncWebSearchToggle();
  }
  if ($("cinemaApiStatusPill")) {
    const ca = sys.cinema_api || {};
    $("cinemaApiStatusPill").innerHTML = ca.configured
      ? `<span class="pill ok">Runway Dev API подключён</span>`
      : `<span class="pill warn">Нет RUNWAYML_API_SECRET в переменных Windows (промпты работают офлайн)</span>`;
    const b = ca.budget || {};
    const sg = ca.secret_guard || {};
    if ($("cinemaBudget")) {
      const limText = b.ok
        ? (b.unlimited ? `Без локального лимита (сегодня: ${b.spent_credits} кр.)` : `Лимит: осталось ${b.remaining_credits} из ${b.cap_credits} кр.`)
        : `Учёт: ${b.error || "недоступен"}`;
      const guardText = sg.installed ? " · Защита секретов: ВКЛ" : "";
      $("cinemaBudget").textContent = limText + guardText;
    }
  }
  if ($("cinemaBatchBtn") && !$("cinemaBatchBtn").dataset.bound) {
    $("cinemaBatchBtn").dataset.bound = "1";
    $("cinemaBatchBtn").onclick = async () => {
      const topic = ($("cinemaTopicInput").value || "").trim();
      const scenes = ($("cinemaScenesInput").value || "").split(/\r?\n/).map((s) => s.trim()).filter(Boolean);
      if (!topic || !scenes.length) { $("cinemaMsg").textContent = "Укажите тему и сцены."; return; }
      const withVideo = $("cinemaBatchVideoCheck").checked;
      if (!confirm(`Запустить генерацию ${scenes.length} сцен${withVideo ? " с видео" : ""}?`)) return;
      $("cinemaMsg").textContent = "Генерирую серию... это может занять несколько минут.";
      const r = await fetch("/api/cinema/batch", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ topic, scenes, make_video: withVideo, slug: "cinema-batch" }),
      });
      const d = await r.json();
      const done = (d.results || []).filter((x) => x.image).length;
      $("cinemaMsg").textContent = d.ok
        ? `Готово: ${done} из ${scenes.length} сцен. Файлы в public/cinema/generated/cinema-batch/`
        : `Остановлено на сцене ${d.stopped_at || "?"}: ${d.error || (d.results && d.results.slice(-1)[0]?.error) || r.status}`;
      if (d.budget && $("cinemaBudget")) {
        $("cinemaBudget").textContent = d.budget.unlimited
          ? `Без локального лимита (сегодня: ${d.budget.spent_credits} кр.) · Защита секретов: ВКЛ`
          : `Лимит: осталось ${d.budget.remaining_credits} из ${d.budget.cap_credits} кр. · Защита секретов: ВКЛ`;
      }
    };
  }

  if ($("cinemaOneshotBtn") && !$("cinemaOneshotBtn").dataset.bound) {
    $("cinemaOneshotBtn").dataset.bound = "1";
    $("cinemaOneshotBtn").onclick = async () => {
      const topic = ($("cinemaTopicInput").value || "").trim();
      const slug = ($("cinemaOneshotSlug").value || "cinema-oneshot").trim();
      const duration = Number(($("cinemaOneshotDuration").value || 20));
      const tier = ($("cinemaOneshotTier").value || "previs");
      const mode = ($("cinemaOneshotMode") && $("cinemaOneshotMode").value) || "stitched";
      const approve_all = !!($("cinemaOneshotApprove") && $("cinemaOneshotApprove").checked);
      const keep_native_audio = !!($("cinemaOneshotNativeAudio") && $("cinemaOneshotNativeAudio").checked);
      const hq = !!($("cinemaOneshotHq") && $("cinemaOneshotHq").checked);
      const offline_only = !!($("cinemaOneshotOffline") && $("cinemaOneshotOffline").checked);
      const plan_source = ($("cinemaOneshotPlanSource") && $("cinemaOneshotPlanSource").value) || "llm";
      const plan_script = ($("cinemaOneshotPlanScript") && $("cinemaOneshotPlanScript").value || "").trim();
      const ref_pack = ($("cinemaOneshotRefPack") && $("cinemaOneshotRefPack").value || "").trim();
      const claim_identity_lock = !!($("cinemaOneshotClaimLock") && $("cinemaOneshotClaimLock").checked);
      const budget = Number(($("cinemaOneshotBudget") && $("cinemaOneshotBudget").value) || 0);
      if (topic.length < 8) { $("cinemaOneshotMsg").textContent = "Тема слишком короткая (мин. 8 символов)."; return; }
      if (!Number.isFinite(budget) || budget < 1) { $("cinemaOneshotMsg").textContent = "Укажите --budget (лимит кредитов ≥ 1)."; return; }
      if (tier === "hero" && !approve_all) { $("cinemaOneshotMsg").textContent = "Для hero включите approve-all."; return; }
      if (plan_source === "script" && !plan_script) { $("cinemaOneshotMsg").textContent = "plan_source=script требует путь plan_script."; return; }
      if (claim_identity_lock && !ref_pack) { $("cinemaOneshotMsg").textContent = "claim_identity_lock требует ref_pack."; return; }
      if (offline_only) {
        $("cinemaOneshotMsg").textContent = "Privacy Lock: cloud Oneshot будет отклонён (offline_only).";
      }
      if (!confirm(`Запустить Cinema Oneshot ~${duration}s (${mode}, plan=${plan_source}) для «${topic}» (budget=${budget}${offline_only ? ", offline" : ""})?${offline_only ? "" : " Это платный cloud-вызов."}`)) return;
      $("cinemaOneshotMsg").textContent = "Oneshot (async): keyframes → I2V → master… смотри Live Log / job badge.";
      const r = await fetch("/api/cinema/oneshot", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic,
          slug,
          duration,
          tier,
          mode,
          keep_native_audio,
          approve_all,
          provider: "auto",
          render: hq,
          hq,
          budget,
          plan_source,
          plan_script: plan_source === "script" ? plan_script : "",
          offline_only,
          ref_pack: ref_pack || undefined,
          claim_identity_lock,
        }),
      });
      const d = await r.json();
      if (!d.ok) {
        $("cinemaOneshotMsg").textContent = "Отказ: " + (d.error || r.status);
        return;
      }
      // 202 Accepted — JobRunner owns the long run; poll() refreshes STATE.job.
      $("cinemaOneshotMsg").textContent =
        `Запущено async · slug=${d.slug || slug} · step=${d.step || "cinema_oneshot"} · смотри Live Log`;
      rememberCurrentSlug(d.slug || slug);
      try { document.querySelector('[data-tab="logs"]').click(); } catch (_) { /* optional tab */ }
      poll();
    };
  }

  function showBudgetAudit(text) {
    const el = $("cinemaBudgetAuditOut");
    if (!el) return;
    el.style.display = "block";
    el.textContent = text;
  }

  if ($("cinemaBudgetRefreshBtn") && !$("cinemaBudgetRefreshBtn").dataset.bound) {
    $("cinemaBudgetRefreshBtn").dataset.bound = "1";
    $("cinemaBudgetRefreshBtn").onclick = async () => {
      const msg = $("cinemaBudgetAuditMsg");
      if (msg) msg.textContent = "budget audit…";
      const r = await fetch("/api/cinema/budget?limit=40");
      const d = await r.json();
      if (!d.ok) {
        if (msg) msg.textContent = "Отказ: " + (d.error || r.status);
        return;
      }
      if (msg) {
        msg.textContent = `spent=${d.spent_credits} · unknown=${d.unknown_outcomes_today || 0} · kept=${d.unknown_kept_credits || 0}`;
      }
      showBudgetAudit(JSON.stringify(d, null, 2));
      if (d.remaining_credits != null && $("cinemaBudget")) {
        $("cinemaBudget").textContent = d.unlimited
          ? `Без локального лимита (сегодня: ${d.spent_credits} кр.) · Защита секретов: ВКЛ`
          : `Лимит: осталось ${d.remaining_credits} из ${d.cap_credits} кр. · unknown_kept=${d.unknown_kept_credits || 0}`;
      }
    };
  }

  if ($("cinemaBudgetReleaseBtn") && !$("cinemaBudgetReleaseBtn").dataset.bound) {
    $("cinemaBudgetReleaseBtn").dataset.bound = "1";
    $("cinemaBudgetReleaseBtn").onclick = async () => {
      const msg = $("cinemaBudgetAuditMsg");
      const cost = Number(($("cinemaBudgetReleaseCost") && $("cinemaBudgetReleaseCost").value) || 0);
      const reason = ($("cinemaBudgetReleaseReason") && $("cinemaBudgetReleaseReason").value || "").trim();
      const task_id = ($("cinemaBudgetReleaseTask") && $("cinemaBudgetReleaseTask").value || "").trim();
      const confirmRelease = !!($("cinemaBudgetReleaseConfirm") && $("cinemaBudgetReleaseConfirm").checked);
      if (!Number.isFinite(cost) || cost < 1) { if (msg) msg.textContent = "cost ≥ 1"; return; }
      if (reason.length < 8) { if (msg) msg.textContent = "reason ≥ 8 символов"; return; }
      if (!confirmRelease) { if (msg) msg.textContent = "включи confirm release"; return; }
      if (!confirm(`Освободить ${cost} кредитов из kept reservation?`)) return;
      if (msg) msg.textContent = "release…";
      const r = await fetch("/api/cinema/budget/release", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ cost, reason, task_id: task_id || undefined, confirm: true }),
      });
      const d = await r.json();
      if (!d.ok) { if (msg) msg.textContent = "Отказ: " + (d.error || r.status); return; }
      if (msg) msg.textContent = `released=${d.released}`;
      showBudgetAudit(JSON.stringify(d, null, 2));
      if ($("cinemaBudgetReleaseConfirm")) $("cinemaBudgetReleaseConfirm").checked = false;
    };
  }

  function showCompOut(text) {
    const el = $("compApiOut");
    if (!el) return;
    el.style.display = "block";
    el.textContent = text;
  }

  if ($("compTranscriptCutBtn") && !$("compTranscriptCutBtn").dataset.bound) {
    $("compTranscriptCutBtn").dataset.bound = "1";
    $("compTranscriptCutBtn").onclick = async () => {
      const mode = ($("compApiCutMode") && $("compApiCutMode").value) || "subsequence";
      const edited = ($("compApiEdited") && $("compApiEdited").value || "").trim();
      const src = ($("compApiSrc") && $("compApiSrc").value || "").trim();
      if (!edited) { showCompOut("edited transcript required"); return; }
      let captions = null;
      if (mode === "subsequence") {
        const raw = ($("compApiCaptions") && $("compApiCaptions").value || "").trim();
        if (!raw) { showCompOut("subsequence needs captions JSON"); return; }
        try { captions = JSON.parse(raw); } catch (e) { showCompOut("captions JSON invalid: " + e); return; }
      } else if (!src) {
        showCompOut("asr_realign needs src media path");
        return;
      }
      showCompOut("transcript cut dry-run…");
      const body = { mode, edited_text: edited, dry_run: true, src: src || undefined, captions };
      const r = await fetch("/api/transcript/cut", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const d = await r.json();
      showCompOut(JSON.stringify(d, null, 2));
    };
  }

  if ($("compVoiceTrimBtn") && !$("compVoiceTrimBtn").dataset.bound) {
    $("compVoiceTrimBtn").dataset.bound = "1";
    $("compVoiceTrimBtn").onclick = async () => {
      const script = ($("compApiScript") && $("compApiScript").value || "").trim();
      if (!script) { showCompOut("VO trim needs intended script"); return; }
      const raw = ($("compApiCaptions") && $("compApiCaptions").value || "").trim();
      if (!raw) { showCompOut("VO trim needs captions JSON (word timings or cue text)"); return; }
      let captions;
      try { captions = JSON.parse(raw); } catch (e) { showCompOut("captions JSON invalid: " + e); return; }
      showCompOut("VO trim plan…");
      const r = await fetch("/api/voice/trim", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ script, captions }),
      });
      const d = await r.json();
      if (d && d.ok && d.edited_text && $("compApiEdited")) {
        $("compApiEdited").value = d.edited_text;
      }
      showCompOut(JSON.stringify(d, null, 2));
    };
  }

  if ($("compScreenReframeBtn") && !$("compScreenReframeBtn").dataset.bound) {
    $("compScreenReframeBtn").dataset.bound = "1";
    $("compScreenReframeBtn").onclick = async () => {
      const src = ($("compApiSrc") && $("compApiSrc").value || "").trim();
      if (!src) { showCompOut("src required"); return; }
      showCompOut("screen reframe plan…");
      const r = await fetch("/api/reframe/screen", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ src, render: false }),
      });
      showCompOut(JSON.stringify(await r.json(), null, 2));
    };
  }

  if ($("compSemanticBtn") && !$("compSemanticBtn").dataset.bound) {
    $("compSemanticBtn").dataset.bound = "1";
    $("compSemanticBtn").onclick = async () => {
      const src = ($("compApiSrc") && $("compApiSrc").value || "").trim();
      if (!src) { showCompOut("src required"); return; }
      let captions = null;
      const raw = ($("compApiCaptions") && $("compApiCaptions").value || "").trim();
      if (raw) {
        try { captions = JSON.parse(raw); } catch (e) { showCompOut("captions JSON invalid: " + e); return; }
      }
      showCompOut("semantic shorts…");
      const r = await fetch("/api/shorts/semantic", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ src, captions, length: 45, clips: 3 }),
      });
      showCompOut(JSON.stringify(await r.json(), null, 2));
    };
  }

  if ($("compProvenanceBtn") && !$("compProvenanceBtn").dataset.bound) {
    $("compProvenanceBtn").dataset.bound = "1";
    $("compProvenanceBtn").onclick = async () => {
      let media = ($("compApiSrc") && $("compApiSrc").value || "").trim();
      if (!media && CURRENT_SLUG) media = `out/${CURRENT_SLUG}.mp4`;
      if (!media) { showCompOut("media/src or loaded deck slug required"); return; }
      showCompOut("write provenance…");
      const r = await fetch("/api/provenance/write", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ media, action: "console", claims: ["dup-presenter console"] }),
      });
      showCompOut(JSON.stringify(await r.json(), null, 2));
    };
  }

  if ($("compAvatarLabBtn") && !$("compAvatarLabBtn").dataset.bound) {
    $("compAvatarLabBtn").dataset.bound = "1";
    $("compAvatarLabBtn").onclick = async () => {
      showCompOut("avatar lab…");
      const r = await fetch("/api/avatar/lab");
      showCompOut(JSON.stringify(await r.json(), null, 2));
    };
  }

  if ($("compVendorSchemaBtn") && !$("compVendorSchemaBtn").dataset.bound) {
    $("compVendorSchemaBtn").dataset.bound = "1";
    $("compVendorSchemaBtn").onclick = async () => {
      showCompOut("vendor schema…");
      const r = await fetch("/api/vendor/schema");
      showCompOut(JSON.stringify(await r.json(), null, 2));
    };
  }

  if ($("cinemaPromptsBtn") && !$("cinemaPromptsBtn").dataset.bound) {
    $("cinemaPromptsBtn").dataset.bound = "1";
    $("cinemaPromptsBtn").onclick = async () => {
      $("cinemaMsg").textContent = "Готовлю промпты...";
      const r = await fetch("/api/cinema/prompts", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic: $("cinemaTopicInput").value,
          scenes: $("cinemaScenesInput").value,
        }),
      });
      const d = await r.json();
      if (!d.ok) { $("cinemaMsg").textContent = "Ошибка: " + (d.error || r.status); return; }
      const prompts = Array.isArray(d.prompts) ? d.prompts : [];
      $("cinemaMsg").textContent = `Готово: ${prompts.length} сцен (можно вставлять в Runway / Krea / Dreamina).`;
      $("cinemaPromptsOut").innerHTML = prompts.map((p) => (
        `<div style="padding:8px;border:1px solid var(--border);border-radius:8px;font-size:0.8rem;">
          <b>${escapeHtml(p.index)} · ${escapeHtml(p.scene)}</b>
          <div style="margin-top:4px;color:var(--muted);">Кадр: <code>${escapeHtml(p.image_prompt)}</code></div>
          <div style="margin-top:4px;color:var(--muted);">Видео: <code>${escapeHtml(p.video_prompt)}</code></div>
        </div>`
      )).join("");
    };
    $("cinemaGenImgBtn").onclick = async () => {
      const firstScene = ($("cinemaScenesInput").value || "").split(/\r?\n/).map((s) => s.trim()).filter(Boolean)[0] || "";
      const topic = ($("cinemaTopicInput").value || "").trim();
      if (!topic || !firstScene) { $("cinemaMsg").textContent = "Укажите тему и хотя бы одну сцену."; return; }
      $("cinemaMsg").textContent = "Отправляю запрос в Runway Dev API...";
      const r = await fetch("/api/cinema/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          kind: "image",
          slug: "cinema-gen",
          name: "scene_00",
          prompt: `${topic} — ${firstScene}. Style: cinematic, dark observatory hall, volumetric cyan light, floating dust, 35mm film look, shallow depth of field, 16:9, no text, no logos`,
        }),
      });
      const d = await r.json();
      if (!d.ok) { $("cinemaMsg").textContent = "Отказ (fail-closed): " + (d.error || r.status); return; }
      $("cinemaMsg").textContent = `Сохранено: ${d.path} (${d.bytes} байт)`;
    };
  }
  if ($("ttStatusPill")) {
    $("ttStatusPill").innerHTML = tt.can_auto_refresh
      ? `<span class="pill ok">token + auto-refresh OK</span>`
      : tt.access_token_set
        ? `<span class="pill run">token OK · add CLIENT_KEY/SECRET for auto-refresh</span>`
        : `<span class="pill err">no token</span>`;
  }
  if (!$("providerSelect").dataset.init) {
    $("providerSelect").value = p.default_provider || "ollama";
    $("providerSelect").dataset.init = "1";
    syncModels();
    syncVoices($("newSpeakerSelect"), $("langSelect").value, "");
    syncThemes($("newThemeSelect"), "neon_cyber");
  }
  if ($("wizardSpeaker") && !$("wizardSpeaker").dataset.init) {
    syncVoices($("wizardSpeaker"), $("wizardLang").value, $("wizardLang").value === "en" ? "am_michael" : "eugene");
    $("wizardSpeaker").dataset.init = "1";
  }

  const job = STATE.job || {};
  const cls = job.status === "running" ? "run" : job.status === "ok" ? "ok" : job.status === "error" ? "err" : job.status === "pending" ? "run" : "";
  $("jobBadge").innerHTML = `${T("stat_lbl")}: <span class="pill ${cls}">${job.status || "idle"}${job.slug ? " · " + job.slug : ""}</span>`;
  if ($("studioJobLine")) {
    $("studioJobLine").textContent = job.status === "running"
      ? `Сейчас собирается: ${job.slug || "задача"} · ${job.step || "работа"}`
      : job.status === "error"
        ? `Последняя сборка остановилась: ${job.slug || "задача"}`
        : job.status === "ok"
          ? `Последняя сборка готова: ${job.slug || "задача"}`
          : "Сейчас ничего не собирается.";
  }
  if (job.log) {
    $("liveLog").textContent = job.log;
    $("liveLog").scrollTop = $("liveLog").scrollHeight;
  }
  const busy = job.status === "running";
  $("genBtn").disabled = busy;
  $("feedbackBtn").disabled = busy;
  $("saveOnlyBtn").disabled = busy;
  $("saveRenderBtn").disabled = busy;
  $("mergeBtn").disabled = busy;
  $("ttUploadBtn").disabled = busy;
  if ($("cinemaOneshotBtn")) $("cinemaOneshotBtn").disabled = busy;

  if (LAST_JOB_STATUS === "running" && job.status === "ok" && job.slug) {
    if (job.step === "cinema_oneshot" && $("cinemaOneshotMsg")) {
      $("cinemaOneshotMsg").textContent =
        `OK async · slug=${job.slug} · смотри decks/${job.slug}.json + public/cinema/${job.slug}/oneshot_master.mp4`;
    }
    if (job.step === "merge") showMergedPreview(job.slug);
    else {
      loadDeck(job.slug);
      loadQaVideos().then(() => {
        const qaSel = $("qaVideoSel");
        if (qaSel && Array.from(qaSel.options).some((o) => o.value === job.slug)) {
          qaSel.value = job.slug;
          loadQaFrames();
        }
      });
    }
  }
  if (LAST_JOB_STATUS === "running" && job.status === "error" && job.step === "cinema_oneshot" && $("cinemaOneshotMsg")) {
    $("cinemaOneshotMsg").textContent = `Oneshot FAIL · slug=${job.slug || "?"} · смотри Live Log`;
  }
  if (busy) {
    ["sbBuildBtn", "sbApproveBtn", "sbRevokeBtn", "sbMasterBtn"].forEach((id) => { $(id).disabled = true; });
  }
  if (LAST_JOB_STATUS === "running" && job.status === "error" && CURRENT_SLUG) loadStoryboard(CURRENT_SLUG);
  LAST_JOB_STATUS = job.status || "";
  renderMergeLists();

  const sel = $("deckSelect");
  const prev = sel.value;
  const slugs = (STATE.decks || []).map((x) => x.slug);
  if (sel.options.length !== slugs.length) {
    sel.innerHTML = slugs.map((s) => `<option value="${s}">${s}</option>`).join("");
    const pick = slugs.includes(CURRENT_SLUG) ? CURRENT_SLUG : (slugs.includes(prev) ? prev : slugs[0]);
    if (pick) { sel.value = pick; loadDeck(pick); }
  }
}

$("bootstrapBtn").onclick = async () => {
  const btn = $("bootstrapBtn");
  btn.disabled = true;
  btn.textContent = "Проверяю Ollama…";
  try {
    const r = await fetch("/api/bootstrap", { method: "POST", body: "{}" });
    const d = await r.json();
    await poll();
    syncModels();
    const sys = (d && d.system) || {};
    const models = (sys.ollama_models || []).join(", ") || "моделей нет";
    btn.textContent = d && d.ok
      ? (sys.ollama_online ? `Ollama онлайн: ${models}` : "Ollama не ответила")
      : `Настройка не удалась: ${(d && d.error) || r.status}`;
  } catch (err) {
    btn.textContent = "Настройка не удалась: " + (err && err.message ? err.message : err);
  } finally {
    btn.disabled = false;
    setTimeout(() => { btn.textContent = T("btn_bootstrap"); }, 6000);
  }
};

/* ---------- TIMELINE (Stage: Iteration 2, Priority 4) ---------- */
let CURRENT_TIMELINE = [];
let TL_AUDIO = null;
let TL_PLAYING_ID = "";

function stopTimelineAudio() {
  if (TL_AUDIO) { TL_AUDIO.pause(); TL_AUDIO = null; }
  TL_PLAYING_ID = "";
  document.querySelectorAll(".tl-play-btn").forEach((b) => { b.textContent = "▶"; });
}

window.toggleSlideAudio = (sid, url, btn) => {
  if (!url) return;
  if (TL_PLAYING_ID === sid && TL_AUDIO) {
    stopTimelineAudio();
    return;
  }
  stopTimelineAudio();
  TL_AUDIO = new Audio(url);
  TL_PLAYING_ID = sid;
  if (btn) btn.textContent = "■";
  TL_AUDIO.onended = () => stopTimelineAudio();
  TL_AUDIO.onerror = () => { $("tlMsg").textContent = "Не удалось воспроизвести WAV озвучки"; stopTimelineAudio(); };
  TL_AUDIO.play().catch(() => stopTimelineAudio());
};

function timelineStarts() {
  const starts = [];
  let t = 0;
  for (const item of CURRENT_TIMELINE) {
    starts.push({ id: item.id, start: t, duration: Number(item.duration_sec || 0) });
    t += Number(item.duration_sec || 0);
  }
  return { starts, total: t };
}

function seekMasterTo(sec) {
  const video = $("videoPlayer") || $("mergedVideoPlayer") || document.querySelector("video");
  if (!video || !video.src) return false;
  try {
    const target = Math.max(0, Number(sec) || 0);
    if (Number.isFinite(video.duration) && video.duration > 0) {
      video.currentTime = Math.min(target, Math.max(0, video.duration - 0.05));
    } else {
      video.currentTime = target;
    }
    return true;
  } catch (_) {
    return false;
  }
}

function syncTlScrub(sec, total) {
  const scrub = $("tlScrub");
  const label = $("tlScrubTime");
  if (label) label.textContent = `${Number(sec || 0).toFixed(1)}s`;
  if (!scrub || !(total > 0)) return;
  scrub.value = String(Math.round((Number(sec || 0) / total) * 1000));
}

function renderTimeline(items) {
  CURRENT_TIMELINE = items || [];
  const strip = $("timelineStrip");
  if (!strip) return;
  if (!CURRENT_TIMELINE.length) {
    strip.innerHTML = `<div style="color:var(--muted);font-size:0.8rem;">Нет слайдов</div>`;
    $("tlMeta").textContent = "0 с";
    return;
  }
  const { starts, total: totalSec } = timelineStarts();
  const voicedCount = CURRENT_TIMELINE.filter((x) => x.has_audio).length;
  $("tlMeta").textContent = `${CURRENT_TIMELINE.length} сл. · ~${totalSec.toFixed(1)} с · WAV: ${voicedCount}/${CURRENT_TIMELINE.length}`;
  syncTlScrub(0, totalSec);

  strip.innerHTML = CURRENT_TIMELINE.map((item, idx) => {
    const w = Math.max(150, Math.min(270, Math.round(120 + Number(item.duration_sec || 4) * 10)));
    const waveHtml = item.has_audio && (item.peaks || []).length
      ? `<div class="tl-wave" title="Реальная аудиодорожка озвучки (${item.duration_sec} с)">` +
        item.peaks.map((p) => `<span class="tl-bar" style="height:${Math.max(12, Math.round(p * 100))}%;"></span>`).join("") +
        `</div>`
      : `<div class="tl-wave est" title="Озвучка ещё не собрана — показана оценка длительности">~${Number(item.duration_sec).toFixed(1)}с (нет WAV)</div>`;
    const playBtn = item.has_audio
      ? `<button class="btn sm tl-play-btn" style="padding:2px 6px;font-size:0.7rem;" onclick="event.stopPropagation();toggleSlideAudio('${esc(item.id)}','${esc(item.audio_url)}',this)">▶</button>`
      : "";
    const startAt = starts[idx] ? starts[idx].start : 0;
    return `
      <div class="tl-block" draggable="true" data-tl-sid="${esc(item.id)}" data-tl-start="${startAt}" style="width:${w}px;">
        <div class="row" style="justify-content:space-between;gap:4px;">
          <span style="font-size:0.7rem;color:var(--muted);font-family:'IBM Plex Mono',monospace;">#${idx + 1} · ${esc(item.type)}</span>
          <span style="font-size:0.7rem;color:var(--accent);font-family:'IBM Plex Mono',monospace;">${Number(item.duration_sec).toFixed(1)}s</span>
        </div>
        <div style="font-size:0.78rem;font-weight:600;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;" title="${esc(item.title)}">${esc(item.title)}</div>
        <div class="row" style="gap:6px;align-items:center;">
          <div style="flex:1;">${waveHtml}</div>
          ${playBtn}
        </div>
      </div>`;
  }).join("");

  let dragSid = "";
  strip.querySelectorAll(".tl-block").forEach((el) => {
    el.addEventListener("click", () => {
      const startAt = Number(el.dataset.tlStart || 0);
      const sought = seekMasterTo(startAt);
      syncTlScrub(startAt, totalSec);
      if ($("tlMsg")) {
        $("tlMsg").textContent = sought
          ? `Preview seek → ${startAt.toFixed(1)}s (slide ${el.dataset.tlSid})`
          : `Slide ${el.dataset.tlSid} @ ${startAt.toFixed(1)}s — master MP4 ещё нет для scrub`;
      }
      const card = document.querySelector(`.slide-card[data-sid="${CSS.escape(el.dataset.tlSid)}"]`);
      if (card) {
        card.scrollIntoView({ behavior: "smooth", block: "center" });
        card.style.borderColor = "var(--accent)";
        setTimeout(() => { card.style.borderColor = ""; }, 1200);
      }
    });
    el.addEventListener("dragstart", (e) => {
      dragSid = el.dataset.tlSid;
      e.dataTransfer.setData("text/plain", dragSid);
      e.dataTransfer.effectAllowed = "move";
    });
    el.addEventListener("dragover", (e) => { e.preventDefault(); el.classList.add("dragover"); });
    el.addEventListener("dragleave", () => el.classList.remove("dragover"));
    el.addEventListener("drop", async (e) => {
      e.preventDefault();
      el.classList.remove("dragover");
      const targetSid = el.dataset.tlSid;
      if (!dragSid || !targetSid || dragSid === targetSid || !CURRENT_SLUG) return;
      const order = CURRENT_TIMELINE.map((x) => x.id);
      const fromIdx = order.indexOf(dragSid);
      const toIdx = order.indexOf(targetSid);
      if (fromIdx < 0 || toIdx < 0) return;
      order.splice(fromIdx, 1);
      order.splice(toIdx, 0, dragSid);
      $("tlMsg").textContent = "Сохраняю новый порядок слайдов...";
      const r = await fetch("/api/slides/reorder", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slug: CURRENT_SLUG, order }),
      });
      const d = await r.json();
      if (!d.ok) { $("tlMsg").textContent = `Ошибка: ${d.error}`; return; }
      $("tlMsg").textContent = "Порядок слайдов обновлён (одобрение раскадровки сброшено — пересобери черновик).";
      loadDeck(CURRENT_SLUG);
    });
  });
}

if ($("tlScrub")) {
  $("tlScrub").oninput = () => {
    const { total } = timelineStarts();
    if (!(total > 0)) return;
    const sec = (Number($("tlScrub").value) / 1000) * total;
    seekMasterTo(sec);
    syncTlScrub(sec, total);
  };
}

/* ---------- 3D STUDIO (Stage: Iteration 2, Priority 2) ---------- */
let S3D_PENDING_IMG = null;
let S3D_MODELS = [];
let S3D_CTX = null;
let S3D_AUTO_ROTATE = true;
let S3D_SHOW_GRID = true;

async function load3dModels() {
  try {
    const r = await fetch("/api/3d/models");
    const d = await r.json();
    if (!d.ok) return;
    const pill = $("s3dProviderPill");
    if (d.provider) {
      pill.className = "pill ok";
      pill.textContent = `3D API: ${d.provider}`;
    } else {
      pill.className = "pill run";
      pill.textContent = "3D API: нет ключа (fail-closed)";
    }
    const list = $("s3dModelsList");
    const items = d.models || [];
    S3D_MODELS = items;
    if (!items.length) {
      list.textContent = "Пока нет .glb моделей. Сгенерируй из фото или перетащи .glb выше.";
      return;
    }
    list.innerHTML = items.map((m) => `
      <div class="clip-row" style="margin-bottom:6px;padding:7px 10px;flex-wrap:wrap;gap:6px;">
        <div style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;flex:1;min-width:160px;"><b>${esc(m.name)}</b> <span style="color:var(--muted);font-size:0.74rem;">(${(m.bytes / 1048576).toFixed(2)} MB)</span></div>
        <div class="row" style="gap:4px;flex-wrap:wrap;">
          <button class="btn sm" onclick="promote3dModel('${esc(m.file)}','actor')" title="Добавить в актёры как есть (без скелета — стоит статуэткой)">→ Актёр</button>
          <button class="btn sm" onclick="rig3dModel('${esc(m.file)}')" title="Авто-скелет через Tripo (платно) → сразу в актёры, двигается">Риг</button>
          <a class="btn sm" href="/api/3d/export-fbx?file=${encodeURIComponent(m.file)}" title="Скачать .fbx для ручного риггинга на mixamo.com (бесплатно)">.fbx для Mixamo</a>
          <button class="btn sm" onclick="promote3dModel('${esc(m.file)}','stage')" title="Использовать как всю 3D-сцену (фон/комнату)">→ Сцена</button>
          <button class="btn sm primary" onclick="loadGlbInViewport('/public/${encodeURI(m.file)}','${esc(m.name)}')">Открыть</button>
        </div>
      </div>`).join("");
  } catch { /* ignore */ }
  await loadActorCatalog();
}

async function loadActorCatalog() {
  const aList = $("s3dActorsList");
  const sList = $("s3dStagesList");
  if (!aList || !sList) return;
  try {
    const r = await fetch("/api/actors/catalog");
    const d = await r.json();
    if (!d.ok) return;
    const actors = d.actors || [];
    const stages = d.stages || [];
    aList.innerHTML = actors.length
      ? actors.map((a) => {
          const badge = a.tier || "static_actor";
          const vrmTag = a.vrm_version ? ` · VRM ${a.vrm_version}` : ((a.capabilities || []).includes("humanoid_rig") ? " · Humanoid" : "");
          const caps = (a.capabilities || []).join(", ");
          return `<div class="clip-row" style="margin-bottom:6px;padding:7px 10px;">
            <div style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
              <b>${esc(a.label || a.id)}</b> <code>${esc(a.id)}</code>
              <span class="pill" style="font-size:0.68rem;margin-left:4px;" title="${esc(caps)}">${esc(badge + vrmTag)}</span>
            </div>
            <button class="btn sm primary" onclick="loadGlbInViewport('/public/${encodeURI(a.file)}','${esc(a.label || a.id)}')">Открыть</button>
          </div>`;
        }).join("")
      : "Нет актёров.";
    sList.innerHTML = stages.length
      ? stages.map((s) => `
          <div class="clip-row" style="margin-bottom:6px;padding:7px 10px;">
            <div style="overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">
              <b>${esc(s.label || s.id)}</b> <code>${esc(s.id)}</code>
            </div>
            <button class="btn sm primary" onclick="loadGlbInViewport('/public/${encodeURI(s.file)}','${esc(s.label || s.id)}')">Открыть</button>
          </div>`).join("")
      : "Нет сцен.";
    // Sync Cinema Stage Director catalog state & Blender badge
    CS_CATALOG = { actors, stages, blender: d.blender || { available: false } };
    updateCsBlenderBadge();
    populateCsStageSelect();
  } catch { /* ignore */ }
}

window.promote3dModel = async (file, kind) => {
  const msg = $("s3dActorMsg");
  if (msg) msg.textContent = `Сохраняю ${file} как ${kind}...`;
  try {
    const customId = ($("s3dCatalogId")?.value || "").trim();
    const r = await fetch("/api/actors/promote", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ file, kind, id: customId }),
    });
    const d = await r.json();
    if (!d.ok) {
      if (msg) msg.textContent = `Ошибка: ${d.error}`;
      return;
    }
    if (msg) msg.textContent = `Сохранено в библиотеку (${kind}): ${d.entry.id} [${d.entry.tier || "stage"}]`;
    await loadActorCatalog();
  } catch (err) {
    if (msg) msg.textContent = `Ошибка сети: ${err}`;
  }
};

window.rig3dModel = async (file, specOverride, idleOverride, msgId) => {
  const msg = $(msgId || "s3dRigMsg") || $("s3dRigMsg");
  const spec = specOverride || $("s3dRigSpec")?.value || "mixamo";
  const idle = idleOverride !== undefined ? !!idleOverride : !!$("s3dRigIdle")?.checked;
  if (!confirm(`Авто-риг через Tripo спишет кредиты (риг ~25${idle ? " + анимация ~10" : ""}). Продолжить для ${file}?`)) return;
  if (msg) msg.textContent = `Риггинг ${file} (Tripo, кости ${spec})... обычно 1–5 минут, не закрывай вкладку.`;
  try {
    const r = await fetch("/api/3d/rig", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ file, spec, idle }),
    });
    const d = await r.json();
    if (!d.ok) {
      if (msg) msg.textContent = `Ошибка: ${d.error}`;
      return;
    }
    if (msg) msg.textContent = `Готово: актёр ${d.entry.id} [${d.entry.tier}]${d.model.animated_idle ? " с анимацией" : ""}. Выбери его в Cinema Stage.`;
    await load3dModels();
    window.loadGlbInViewport(`/public/${encodeURI(d.entry.file)}`, d.entry.label || d.entry.id);
  } catch (err) {
    if (msg) msg.textContent = `Ошибка сети: ${err}`;
  }
};

function wire3dDropZones() {
  const imgDz = $("s3dImgDrop");
  imgDz.addEventListener("dragover", (e) => { e.preventDefault(); imgDz.classList.add("dragover"); });
  imgDz.addEventListener("dragleave", () => imgDz.classList.remove("dragover"));
  imgDz.addEventListener("drop", (e) => {
    e.preventDefault();
    imgDz.classList.remove("dragover");
    const file = e.dataTransfer.files && e.dataTransfer.files[0];
    if (!file) return;
    S3D_PENDING_IMG = file;
    $("s3dImgName").textContent = `${file.name} (${(file.size / 1048576).toFixed(2)} МБ)`;
    if (!$("s3dNameInput").value.trim()) {
      $("s3dNameInput").value = file.name.replace(/\.[^.]+$/, "").replace(/[^A-Za-z0-9_-]/g, "-").slice(0, 40);
    }
    $("s3dGenBtn").disabled = false;
    $("s3dMsg").textContent = "Картинка готова. Нажми «Сгенерировать 3D (.glb)».";
  });

  $("s3dGenBtn").onclick = async () => {
    if (!S3D_PENDING_IMG) return;
    $("s3dGenBtn").disabled = true;
    $("s3dMsg").textContent = "Отправляю в 3D API (Tripo3D / Fal.ai)...";
    try {
      const q = new URLSearchParams({ name: $("s3dNameInput").value.trim() || "model" });
      const r = await fetch(`/api/3d/generate?${q.toString()}`, {
        method: "POST",
        headers: { "Content-Type": S3D_PENDING_IMG.type || "application/octet-stream" },
        body: S3D_PENDING_IMG,
      });
      const d = await r.json();
      if (!d.ok) {
        $("s3dMsg").textContent = `Ошибка (fail-closed): ${d.error}`;
      } else {
        $("s3dMsg").textContent = `Готово: ${d.model.name}`;
        await load3dModels();
        window.loadGlbInViewport(`/public/${encodeURI(d.model.file)}`, d.model.name);
      }
    } catch (err) {
      $("s3dMsg").textContent = `Ошибка сети: ${err}`;
    } finally {
      $("s3dGenBtn").disabled = !S3D_PENDING_IMG;
    }
  };

  const glbDz = $("s3dGlbDrop");
  glbDz.addEventListener("dragover", (e) => { e.preventDefault(); glbDz.classList.add("dragover"); });
  glbDz.addEventListener("dragleave", () => glbDz.classList.remove("dragover"));
  glbDz.addEventListener("drop", async (e) => {
    e.preventDefault();
    glbDz.classList.remove("dragover");
    const file = e.dataTransfer.files && e.dataTransfer.files[0];
    if (!file) return;
    $("s3dGlbMsg").textContent = `Загружаю ${file.name}...`;
    const q = new URLSearchParams({ filename: file.name });
    const r = await fetch(`/api/3d/upload-glb?${q.toString()}`, {
      method: "POST",
      headers: { "Content-Type": "model/gltf-binary" },
      body: file,
    });
    const d = await r.json();
    if (!d.ok) { $("s3dGlbMsg").textContent = `Ошибка: ${d.error}`; return; }
    $("s3dGlbMsg").textContent = `Загружено: ${d.model.name}`;
    await load3dModels();
    window.loadGlbInViewport(`/public/${encodeURI(d.model.file)}`, d.model.name);
  });

  $("s3dResetCamBtn").onclick = () => {
    if (!S3D_CTX) { $("vpStatus").textContent = "Сначала загрузи или сгенерируй .glb модель слева."; return; }
    S3D_CTX.camera.position.set(2.4, 1.8, 3.2);
    S3D_CTX.controls.target.set(0, 0, 0);
    S3D_CTX.controls.update();
    $("vpStatus").textContent = "Камера сброшена.";
  };
  $("s3dAutoRotBtn").onclick = () => {
    S3D_AUTO_ROTATE = !S3D_AUTO_ROTATE;
    if (S3D_CTX) S3D_CTX.controls.autoRotate = S3D_AUTO_ROTATE;
    $("s3dAutoRotBtn").textContent = `Авто-вращение: ${S3D_AUTO_ROTATE ? "ВКЛ" : "ВЫКЛ"}`;
  };
  $("s3dGridBtn").onclick = () => {
    S3D_SHOW_GRID = !S3D_SHOW_GRID;
    if (S3D_CTX) S3D_CTX.grid.visible = S3D_SHOW_GRID;
    $("s3dGridBtn").textContent = `Сетка: ${S3D_SHOW_GRID ? "ВКЛ" : "ВЫКЛ"}`;
  };

  const actorDz = $("s3dActorDrop");
  if (actorDz) {
    actorDz.addEventListener("dragover", (e) => { e.preventDefault(); actorDz.classList.add("dragover"); });
    actorDz.addEventListener("dragleave", () => actorDz.classList.remove("dragover"));
    actorDz.addEventListener("drop", async (e) => {
      e.preventDefault();
      actorDz.classList.remove("dragover");
      const file = e.dataTransfer.files && e.dataTransfer.files[0];
      if (!file) return;
      const kind = $("s3dCatalogKind")?.value || "actor";
      const customId = ($("s3dCatalogId")?.value || "").trim();
      if (/\.fbx$/i.test(file.name)) {
        $("s3dActorMsg").textContent = `Конвертирую ${file.name} через Blender (FBX → GLB)...`;
        const fq = new URLSearchParams({ filename: customId ? `${customId}.fbx` : file.name });
        const fr = await fetch(`/api/3d/import-fbx?${fq.toString()}`, {
          method: "POST",
          headers: { "Content-Type": "application/octet-stream" },
          body: file,
        });
        const fd = await fr.json();
        if (!fd.ok) { $("s3dActorMsg").textContent = `Ошибка: ${fd.error}`; return; }
        $("s3dActorMsg").textContent = `Готово: актёр ${fd.entry.id} [${fd.entry.tier}]. Выбери его в Cinema Stage.`;
        await load3dModels();
        window.loadGlbInViewport(`/public/${encodeURI(fd.entry.file)}`, fd.entry.label || fd.entry.id);
        return;
      }
      $("s3dActorMsg").textContent = `Импортирую ${file.name} как ${kind}...`;
      const q = new URLSearchParams({ kind, filename: file.name });
      if (customId) q.set("id", customId);
      const r = await fetch(`/api/actors/import-glb?${q.toString()}`, {
        method: "POST",
        headers: { "Content-Type": "model/gltf-binary" },
        body: file,
      });
      const d = await r.json();
      if (!d.ok) { $("s3dActorMsg").textContent = `Ошибка: ${d.error}`; return; }
      $("s3dActorMsg").textContent = `Импортировано: ${d.entry.id} (${d.entry.tier || kind})`;
      await loadActorCatalog();
      window.loadGlbInViewport(`/public/${encodeURI(d.entry.file)}`, d.entry.label || d.entry.id);
    });
  }
  const initBtn = $("s3dInitStartersBtn");
  if (initBtn) {
    initBtn.onclick = async () => {
      $("s3dActorMsg").textContent = "Генерирую 2 стартовых актёра и студийную сцену...";
      const r = await fetch("/api/actors/init-starters", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ overwrite: false }),
      });
      const d = await r.json();
      $("s3dActorMsg").textContent = d.ok
        ? `Готово: ${(d.actors || []).length} актёров, ${(d.stages || []).length} сцен.`
        : `Ошибка: ${d.error}`;
      if (d.ok) await loadActorCatalog();
    };
  }
}

async function ensureThreeViewport() {
  if (S3D_CTX) return S3D_CTX;
  const box = $("viewport3d");
  $("vpStatus").textContent = "Загружаю Three.js + OrbitControls...";
  let THREE, OrbitControls, GLTFLoader;
  try {
    THREE = await import("three");
    ({ OrbitControls } = await import("three/addons/controls/OrbitControls.js"));
    ({ GLTFLoader } = await import("three/addons/loaders/GLTFLoader.js"));
  } catch (err) {
    $("vpStatus").textContent = `Fail-closed: локальный Three.js недоступен (проверьте npm ci): ${err}`;
    return null;
  }
  const w = box.clientWidth || 640;
  const h = box.clientHeight || 460;
  let renderer;
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
  } catch (err) {
    $("vpStatus").textContent = `Fail-closed: WebGL недоступен в браузере: ${err}`;
    return null;
  }
  renderer.setSize(w, h);
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  box.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(45, w / h, 0.05, 200);
  camera.position.set(2.4, 1.8, 3.2);

  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.autoRotate = S3D_AUTO_ROTATE;
  controls.autoRotateSpeed = 1.6;

  scene.add(new THREE.AmbientLight(0xffffff, 0.85));
  const key = new THREE.DirectionalLight(0xffffff, 1.3);
  key.position.set(4, 6, 5);
  scene.add(key);
  const rim = new THREE.DirectionalLight(0x38bdf8, 0.7);
  rim.position.set(-4, 3, -5);
  scene.add(rim);

  const grid = new THREE.GridHelper(6, 12, 0x00d4b8, 0x243247);
  grid.visible = S3D_SHOW_GRID;
  scene.add(grid);

  S3D_CTX = { THREE, GLTFLoader, scene, camera, renderer, controls, grid, currentModel: null };

  const tick = () => {
    requestAnimationFrame(tick);
    controls.update();
    renderer.render(scene, camera);
  };
  tick();

  window.addEventListener("resize", () => {
    if (!S3D_CTX) return;
    const nw = box.clientWidth || 640;
    const nh = box.clientHeight || 460;
    camera.aspect = nw / nh;
    camera.updateProjectionMatrix();
    renderer.setSize(nw, nh);
  });
  return S3D_CTX;
}

window.loadGlbInViewport = async (url, label) => {
  const ctx = await ensureThreeViewport();
  if (!ctx) return;
  $("vpOverlay").style.display = "none";
  $("vpStatus").textContent = `Загружаю ${label || url}...`;
  const loader = new ctx.GLTFLoader();
  loader.load(
    url,
    (gltf) => {
      if (ctx.currentModel) ctx.scene.remove(ctx.currentModel);
      const root = gltf.scene;
      const box = new ctx.THREE.Box3().setFromObject(root);
      const size = box.getSize(new ctx.THREE.Vector3());
      const center = box.getCenter(new ctx.THREE.Vector3());
      const maxDim = Math.max(size.x, size.y, size.z) || 1;
      root.scale.setScalar(2.0 / maxDim);
      root.position.sub(center.multiplyScalar(2.0 / maxDim));
      ctx.scene.add(root);
      ctx.currentModel = root;
      ctx.camera.position.set(2.4, 1.8, 3.2);
      ctx.controls.target.set(0, 0, 0);
      ctx.controls.update();
      $("vpStatus").textContent = `Модель загружена: ${label || url} (ЛКМ — вращать, колесо — зум, ПКМ — панорама)`;
    },
    undefined,
    (err) => {
      $("vpStatus").textContent = `Ошибка загрузки .glb: ${err}`;
    }
  );
};

wire3dDropZones();

// ==================== IMAGE STUDIO ====================
let IMG_SRC_FILE = "";
/** Locked original for Before preview (never overwritten by edit result). */
let IMG_ORIG_FILE = "";
let IMG_OUT_FILE = "";
/** @type {string[]} Extra refs for multi-compose (character = IMG_SRC_FILE / imgInputPath). */
let IMG_COMPOSE_REFS = [];
/** auto | generate | edit | ui_redesign | compose | upscale */
let ART_STUDIO_JOB = "auto";
/** full | skin — only for ui_redesign */
let ART_UI_INTENSITY = "full";
/** kpi_enterprise | cyber_command | … */
let ART_UI_PRESET = "kpi_enterprise";

function _imgUrl(rel) {
  const p = String(rel || "").trim();
  if (!p) return "";
  return p.startsWith("/") ? p : ("/" + p);
}

function _setBeforeAfter(beforeRel, afterRel) {
  if (beforeRel) setImgPreview("imgBeforeBox", _imgUrl(beforeRel), "нет файла");
  if (afterRel) setImgPreview("imgAfterBox", _imgUrl(afterRel), "ждёт");
}

function imgNetOffline() {
  const s = INTERNET_STATE || {};
  if (s.enabled === false) return true;
  const mode = String(s.effective_mode || "");
  return mode.startsWith("offline") || mode === "offline_no_net";
}

function syncImgStudioNetPill() {
  const pill = $("imgStudioNetPill");
  if (!pill) return;
  const off = imgNetOffline();
  pill.textContent = off ? "Internet: OFF / offline" : "Internet: ON · stock OK";
  pill.style.borderColor = off ? "rgba(248,113,113,0.55)" : "rgba(0,212,184,0.65)";
  pill.style.color = off ? "#f87171" : "#00d4b8";
  const cb = $("artOfflineOnly");
  if (cb) {
    // Internet OFF → force Privacy Lock. Internet ON → unlock cloud/stock by default.
    cb.checked = !!off;
  }
}

function setImgPreview(boxId, url, emptyLabel) {
  const box = $(boxId);
  if (!box) return;
  if (!url) {
    box.innerHTML = `<span style="font-size:0.78rem;color:var(--muted);">${emptyLabel || "нет файла"}</span>`;
    return;
  }
  const src = url.startsWith("/") || url.startsWith("http") ? url : "/" + url.replace(/^\/+/, "");
  box.innerHTML = `<img src="${src}" alt="" style="width:100%;height:100%;object-fit:contain;"/>`;
}

async function uploadArtFile(file) {
  const msg = $("artRestyleMsg");
  if (!file) return null;
  if (msg) msg.textContent = `Загрузка ${file.name}…`;
  const slug = (($("artSlugInput") && $("artSlugInput").value) || "shot").trim() || "shot";
  const q = new URLSearchParams({ filename: file.name || "shot.png", slug });
  const r = await fetch(`/api/art/upload?${q}`, { method: "POST", body: file });
  const j = await r.json().catch(() => ({}));
  if (!r.ok || !j.ok) {
    if (msg) msg.textContent = `Upload отказ: ${j.error || r.status}`;
    return null;
  }
  IMG_SRC_FILE = j.file || "";
  IMG_ORIG_FILE = IMG_SRC_FILE;
  IMG_OUT_FILE = "";
  if ($("imgInputPath")) $("imgInputPath").value = IMG_SRC_FILE;
  if ($("imgDropLabel")) $("imgDropLabel").textContent = file.name;
  _setBeforeAfter(IMG_ORIG_FILE, "");
  setImgPreview("imgAfterBox", "", "ждёт");
  if (msg) msg.textContent = `Загружено → ${IMG_SRC_FILE}`;
  return j;
}

async function loadImgGallery() {
  const grid = $("imgGalleryGrid");
  const msg = $("imgGalleryMsg");
  if (!grid) return;
  try {
    const r = await fetch("/api/art/gallery?limit=36");
    const j = await r.json().catch(() => ({}));
    if (!r.ok || !j.ok) {
      if (msg) msg.textContent = `Галерея: ${j.error || r.status}`;
      return;
    }
    const items = j.items || [];
    if (msg) msg.textContent = `${items.length} файлов в public/uploads/ · ready=false`;
    grid.innerHTML = items.map((it) => {
      const u = it.url || ("/" + it.file);
      const f = it.file || "";
      return `<div style="display:flex;flex-direction:column;gap:2px;">
        <button type="button" class="btn sm" data-img-gal="${f}" style="padding:4px;height:auto;display:block;">
          <img src="${u}" alt="" style="width:100%;aspect-ratio:1;object-fit:cover;border-radius:4px;display:block;"/>
          <div style="font-size:0.65rem;margin-top:2px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${it.name}</div>
        </button>
        <button type="button" class="btn sm" data-img-compose="${f}" style="font-size:0.65rem;padding:2px 4px;">+ в сборку</button>
      </div>`;
    }).join("") || `<span style="font-size:0.78rem;color:var(--muted);">пусто</span>`;
    grid.querySelectorAll("[data-img-gal]").forEach((btn) => {
      btn.onclick = (ev) => {
        const f = btn.getAttribute("data-img-gal") || "";
        if (ev.shiftKey) {
          addComposeRef(f);
          return;
        }
        IMG_SRC_FILE = f;
        IMG_ORIG_FILE = f;
        IMG_OUT_FILE = "";
        if ($("imgInputPath")) $("imgInputPath").value = f;
        _setBeforeAfter(f, "");
        setImgPreview("imgAfterBox", "", "ждёт");
        if ($("imgSaveBtn")) $("imgSaveBtn").disabled = !f;
        if ($("imgDeleteBtn")) $("imgDeleteBtn").disabled = !f;
        if ($("imgUseInDeckBtn")) $("imgUseInDeckBtn").disabled = !f;
        renderComposeChips();
      };
    });
    grid.querySelectorAll("[data-img-compose]").forEach((btn) => {
      btn.onclick = (ev) => {
        ev.preventDefault();
        ev.stopPropagation();
        addComposeRef(btn.getAttribute("data-img-compose") || "");
      };
    });
  } catch (err) {
    if (msg) msg.textContent = `Галерея ошибка: ${err}`;
  }
}

function addComposeRef(file) {
  const f = (file || "").trim();
  const msg = $("artComposeMsg");
  if (!f) return;
  const base = (($("imgInputPath") && $("imgInputPath").value) || IMG_SRC_FILE || "").trim();
  if (f === base) {
    if (msg) msg.textContent = "Это уже база (персонаж). Shift+клик по другой картинке — меч/шляпа/кольцо.";
    return;
  }
  if (IMG_COMPOSE_REFS.includes(f)) {
    if (msg) msg.textContent = `Уже в сборке: ${f.split("/").pop()}`;
    return;
  }
  if (IMG_COMPOSE_REFS.length >= 3) {
    if (msg) msg.textContent = "Макс. 3 референса (+ база = 4). Убери лишнее.";
    return;
  }
  IMG_COMPOSE_REFS.push(f);
  renderComposeChips();
  if (msg) msg.textContent = `Реф +${f.split("/").pop()} · всего рефов ${IMG_COMPOSE_REFS.length}`;
}

function renderComposeChips() {
  const box = $("artComposeChips");
  if (!box) return;
  const base = (($("imgInputPath") && $("imgInputPath").value) || IMG_SRC_FILE || "").trim();
  const parts = [];
  if (base) {
    parts.push(
      `<span class="pill" style="font-size:0.72rem;">база: ${base.split("/").pop()}</span>`
    );
  } else {
    parts.push(`<span style="font-size:0.74rem;color:var(--muted);">база: выбери персонажа в галерее</span>`);
  }
  IMG_COMPOSE_REFS.forEach((f, i) => {
    parts.push(
      `<button type="button" class="btn sm" data-compose-rm="${i}" style="font-size:0.72rem;padding:2px 8px;">реф: ${f.split("/").pop()} ×</button>`
    );
  });
  if (!IMG_COMPOSE_REFS.length) {
    parts.push(`<span style="font-size:0.74rem;color:var(--muted);">Shift+клик в галерее → реф</span>`);
  }
  box.innerHTML = parts.join("");
  box.querySelectorAll("[data-compose-rm]").forEach((btn) => {
    btn.onclick = () => {
      const idx = parseInt(btn.getAttribute("data-compose-rm") || "-1", 10);
      if (idx >= 0 && idx < IMG_COMPOSE_REFS.length) {
        IMG_COMPOSE_REFS.splice(idx, 1);
        renderComposeChips();
      }
    };
  });
}

async function loadArtStyles() {
  const sel = $("artStyleSel");
  if (!sel) return;
  try {
    const r = await fetch("/api/art/styles");
    const j = await r.json().catch(() => ({}));
    if (!r.ok || !j.ok || !Array.isArray(j.styles)) return;
    const cur = sel.value;
    sel.innerHTML = j.styles.map((s) => `<option value="${s}">${s}</option>`).join("");
    if (j.styles.includes(cur)) sel.value = cur;
  } catch (_) { /* keep static options */ }
}

function _artSetStudioJob(job) {
  const allowed = { auto: 1, generate: 1, edit: 1, ui_redesign: 1, compose: 1, upscale: 1 };
  ART_STUDIO_JOB = allowed[job] ? job : "auto";
  document.querySelectorAll("[data-studio-job]").forEach((btn) => {
    btn.classList.toggle("primary", btn.getAttribute("data-studio-job") === ART_STUDIO_JOB);
  });
  const needSrc = ART_STUDIO_JOB !== "generate" && ART_STUDIO_JOB !== "auto";
  const block = $("artFromImageBlock");
  if (block) block.style.opacity = (ART_STUDIO_JOB === "generate") ? "0.55" : "1";
  const inten = $("artUiIntensityRow");
  if (inten) inten.style.display = ART_STUDIO_JOB === "ui_redesign" ? "flex" : "none";
  const presetRow = $("artUiPresetRow");
  if (presetRow) {
    presetRow.style.display = (ART_STUDIO_JOB === "ui_redesign") ? "flex" : "none";
  }
  const hint = $("artModeHint");
  if (hint) {
    const hints = {
      auto: "Авто: без исходника → Создать; с исходником → Править; UI-слова → редизайн; «нарисуй…» → Создать.",
      generate: "Создать = любая новая картинка по тексту. Исходник игнорируется.",
      edit: "Править = любое изменение загруженного PNG (img2img / Kontext).",
      ui_redesign: "UI редизайн = консоль/дашборд → новый дизайн (full) или скин.",
      compose: "Сборка = персонаж + рефы через Fal Multi (блок 2b).",
      upscale: "Чётче = upscale загруженного кадра.",
    };
    hint.textContent = hints[ART_STUDIO_JOB] || hints.auto;
  }
  if ($("artPromptExtra")) {
    const ph = {
      auto: "любая задача: открытка / добавь меч / редизайн консоли / собери сцену…",
      generate: "пример: космический корабль над неоновым городом",
      edit: "пример: добавь меч в руки, оставь лицо",
      ui_redesign: "пример: полный новый дизайн консоли",
      compose: "пример: девушка в шляпе, меч в руке — одна сцена",
      upscale: "пример: сделай чётче",
    };
    $("artPromptExtra").placeholder = ph[ART_STUDIO_JOB] || ph.auto;
  }
}

async function loadStudioCatalog() {
  const box = $("artStudioBridges");
  try {
    const r = await fetch("/api/art/studio");
    const j = await r.json().catch(() => ({}));
    if (!r.ok || !j.ok) {
      if (box) box.textContent = "Мосты: каталог недоступен";
      return;
    }
    const bridges = (j.bridges || []).map((b) => {
      const mark = b.available ? "ON" : "off";
      return `${b.title}:${mark}`;
    }).join(" · ");
    if (box) box.textContent = `Мосты: ${bridges || "—"} · docs/IMAGE_STUDIO.md`;
  } catch (_) {
    if (box) box.textContent = "Мосты: offline";
  }
}

function _artSetIntensity(level) {
  ART_UI_INTENSITY = level === "skin" ? "skin" : "full";
  const fullBtn = $("artIntFull");
  const skinBtn = $("artIntSkin");
  if (fullBtn) fullBtn.classList.toggle("primary", ART_UI_INTENSITY === "full");
  if (skinBtn) skinBtn.classList.toggle("primary", ART_UI_INTENSITY === "skin");
}

function _artSetPreset(id) {
  const next = String(id || "").trim();
  if (!next) return;
  ART_UI_PRESET = next;
  const row = $("artUiPresetRow");
  if (!row) return;
  row.querySelectorAll("[data-ui-preset]").forEach((btn) => {
    const on = btn.getAttribute("data-ui-preset") === ART_UI_PRESET;
    btn.classList.toggle("primary", on);
  });
}

function _artSmartPayload(extra) {
  const input = (($("imgInputPath") && $("imgInputPath").value) || IMG_SRC_FILE || "").trim();
  const styleRef = (($("artStyleRefPath") && $("artStyleRefPath").value) || "").trim();
  const job = ART_STUDIO_JOB || "auto";
  const provider = (($("artEditProvider") && $("artEditProvider").value) || "auto").trim() || "auto";
  const allowPaidBox = $("artAllowPaid") ? !!$("artAllowPaid").checked : false;
  const forceFree = provider === "free" || provider === "comfyui";
  const payload = Object.assign({
    instruction: (($("artPromptExtra") && $("artPromptExtra").value) || "").trim(),
    slug: (($("artSlugInput") && $("artSlugInput").value) || "smart").trim() || "smart",
    allow_paid: forceFree ? false : allowPaidBox,
    studio_job: job,
    refine: true,
    offline_only: false,
  }, extra || {});
  if (provider === "comfyui" || provider === "free") {
    payload.preferred_provider = provider;
  }
  if (job === "ui_redesign") {
    payload.ui_preset = ART_UI_PRESET;
    payload.ui_intensity = ART_UI_INTENSITY;
  }
  // Generate ignores leftover uploads completely (otherwise Pollinations/edit drifts to old face).
  if (job === "generate") {
    // keep path visible for user, but never send it
  } else if (input) {
    payload.input = input;
  }
  if ((job === "ui_redesign" || job === "edit" || job === "auto") && styleRef) {
    payload.style_ref = styleRef;
  }
  return payload;
}

async function loadUiDesignPresets() {
  const row = $("artUiPresetRow");
  if (!row) return;
  const fallback = [
    { id: "kpi_enterprise", title_ru: "Enterprise KPI", hint: "Светлый SaaS" },
    { id: "cyber_command", title_ru: "Cyber Command", hint: "Тёмный HUD" },
    { id: "soft_peach", title_ru: "Soft Peach", hint: "Кремовый" },
    { id: "glass_violet", title_ru: "Glass Violet", hint: "Glass" },
    { id: "neo_brutal", title_ru: "Neo Brutal", hint: "Brutal" },
    { id: "nord_minimal", title_ru: "Nord Minimal", hint: "Nord" },
  ];
  let presets = fallback;
  try {
    const r = await fetch("/api/art/ui-presets");
    const j = await r.json().catch(() => ({}));
    if (r.ok && j.ok && Array.isArray(j.presets) && j.presets.length) presets = j.presets;
  } catch (_) { /* static fallback */ }
  row.innerHTML = presets.map((p) => {
    const id = p.id || "";
    const title = p.title_ru || p.title_en || id;
    const hint = p.hint || "";
    return `<button type="button" class="btn sm" data-ui-preset="${id}" title="${hint}">${title}</button>`;
  }).join("");
  row.querySelectorAll("[data-ui-preset]").forEach((btn) => {
    btn.onclick = () => _artSetPreset(btn.getAttribute("data-ui-preset") || "");
  });
  if (!presets.some((p) => p.id === ART_UI_PRESET) && presets[0]) {
    ART_UI_PRESET = presets[0].id;
  }
  _artSetPreset(ART_UI_PRESET);
}

(function wireArtStudioModes() {
  document.querySelectorAll("[data-studio-job]").forEach((btn) => {
    btn.addEventListener("click", () => _artSetStudioJob(btn.getAttribute("data-studio-job") || "generate"));
  });
  document.querySelectorAll("[data-art-intensity]").forEach((btn) => {
    btn.addEventListener("click", () => _artSetIntensity(btn.getAttribute("data-art-intensity") || "full"));
  });
  _artSetStudioJob(ART_STUDIO_JOB);
  _artSetIntensity(ART_UI_INTENSITY);
  try { loadUiDesignPresets(); } catch (_) { /* optional */ }
  try { loadStudioCatalog(); } catch (_) { /* optional */ }
})();

async function loadArtStudioStatus() {
  const msg = $("imgStockMsg");
  const sel = $("imgStockProvider");
  try {
    const r = await fetch("/api/art/status");
    const j = await r.json().catch(() => ({}));
    if (!r.ok || !j.ok) return;
    const keys = j.keys || {};
    if (sel && j.default_stock_provider) {
      sel.value = j.default_stock_provider;
    }
    const bits = [];
    bits.push(keys.PIXABAY_API_KEY ? "Pixabay:OK" : "Pixabay:нет");
    bits.push(keys.PEXELS_API_KEY ? "Pexels:OK" : "Pexels:нет");
    bits.push(keys.FAL_KEY ? "Fal:OK" : "Fal:нет");
    bits.push(keys.OPENAI_API_KEY ? "OpenAI:OK" : "OpenAI:нет");
    bits.push(keys.POLLINATIONS_API_KEY ? "PolyKey:OK" : "PolyKey:нет");
    bits.push(keys.HF_TOKEN ? "HF:OK" : "HF:нет");
    const feat = j.features || {};
    if (feat.compose_multi) bits.push("compose:multi");
    if (msg && !msg.dataset.locked) {
      msg.textContent = `Ключи: ${bits.join(" · ")} · default=${j.default_stock_provider || "?"}`;
    }
  } catch (_) { /* optional */ }
}

function wireImageStudio() {
  const drop = $("imgDropZone");
  const fileInp = $("imgFileInput");
  if ($("imgPickFileBtn") && fileInp) {
    $("imgPickFileBtn").onclick = () => fileInp.click();
  }
  if (drop && fileInp) {
    drop.onclick = () => fileInp.click();
    drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("dragover"); };
    drop.ondragleave = () => drop.classList.remove("dragover");
    drop.ondrop = async (e) => {
      e.preventDefault();
      drop.classList.remove("dragover");
      const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) await uploadArtFile(f);
    };
    fileInp.onchange = async () => {
      const f = fileInp.files && fileInp.files[0];
      if (f) await uploadArtFile(f);
      fileInp.value = "";
    };
  }
  if ($("imgInputPath")) {
    $("imgInputPath").onchange = () => {
      IMG_SRC_FILE = ($("imgInputPath").value || "").trim();
      if (IMG_SRC_FILE) setImgPreview("imgBeforeBox", IMG_SRC_FILE.startsWith("/") ? IMG_SRC_FILE : "/" + IMG_SRC_FILE, "нет файла");
    };
  }
  if ($("imgRefreshGalleryBtn")) $("imgRefreshGalleryBtn").onclick = () => loadImgGallery();
  function syncImgCrudButtons() {
    const path = IMG_OUT_FILE || IMG_SRC_FILE;
    if ($("imgSaveBtn")) $("imgSaveBtn").disabled = !path;
    if ($("imgDeleteBtn")) $("imgDeleteBtn").disabled = !path;
    if ($("imgUseInDeckBtn")) $("imgUseInDeckBtn").disabled = !path;
  }
  if ($("imgSaveBtn")) {
    $("imgSaveBtn").onclick = async () => {
      const path = IMG_OUT_FILE || IMG_SRC_FILE;
      const msg = $("imgGalleryMsg");
      if (!path) return;
      const name = (($("imgSaveName") && $("imgSaveName").value) || "").trim();
      try {
        const r = await fetch("/api/art/save", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ file: path, name }),
        });
        const j = await r.json().catch(() => ({}));
        if (!r.ok || !j.ok) {
          if (msg) msg.textContent = `Save отказ: ${j.error || r.status}`;
          return;
        }
        IMG_SRC_FILE = j.file || path;
        IMG_OUT_FILE = IMG_SRC_FILE;
        if ($("imgInputPath")) $("imgInputPath").value = IMG_SRC_FILE;
        if (msg) msg.textContent = `Сохранено → ${j.file}`;
        await loadImgGallery();
        syncImgCrudButtons();
      } catch (err) {
        if (msg) msg.textContent = `Save ошибка: ${err}`;
      }
    };
  }
  if ($("imgDeleteBtn")) {
    $("imgDeleteBtn").onclick = async () => {
      const path = IMG_OUT_FILE || IMG_SRC_FILE;
      const msg = $("imgGalleryMsg");
      if (!path) return;
      if (!confirm(`Удалить файл?\n${path}`)) return;
      try {
        const r = await fetch("/api/art/delete", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ file: path }),
        });
        const j = await r.json().catch(() => ({}));
        if (!r.ok || !j.ok) {
          if (msg) msg.textContent = `Delete отказ: ${j.error || r.status}`;
          return;
        }
        if (msg) msg.textContent = `Удалено → ${j.deleted}`;
        IMG_SRC_FILE = "";
        IMG_OUT_FILE = "";
        if ($("imgInputPath")) $("imgInputPath").value = "";
        setImgPreview("imgBeforeBox", "", "нет файла");
        setImgPreview("imgAfterBox", "", "ждёт");
        syncImgCrudButtons();
        await loadImgGallery();
      } catch (err) {
        if (msg) msg.textContent = `Delete ошибка: ${err}`;
      }
    };
  }
  if ($("imgUseInDeckBtn")) {
    $("imgUseInDeckBtn").onclick = async () => {
      const path = IMG_OUT_FILE || IMG_SRC_FILE;
      if (!path) return;
      try {
        await navigator.clipboard.writeText(path);
        if ($("imgGalleryMsg")) $("imgGalleryMsg").textContent = `Скопировано: ${path}`;
      } catch (_) {
        if ($("imgInputPath")) $("imgInputPath").value = path;
        if ($("imgGalleryMsg")) {
          $("imgGalleryMsg").textContent = `Буфер недоступен — путь в поле исходника (выдели и Ctrl+C): ${path}`;
        }
      }
    };
  }
  if ($("imgStockSearchBtn")) {
    $("imgStockSearchBtn").onclick = async () => {
      const msg = $("imgStockMsg");
      const q = (($("imgStockQuery") && $("imgStockQuery").value) || "").trim();
      const provider = (($("imgStockProvider") && $("imgStockProvider").value) || "pexels");
      if (q.length < 2) {
        if (msg) msg.textContent = "query слишком короткий";
        return;
      }
      const offline_only = imgNetOffline() || ($("artOfflineOnly") ? !!$("artOfflineOnly").checked : true);
      if (msg) msg.textContent = offline_only ? "Ищу… (offline может отказать)" : "Ищу stock…";
      $("imgStockSearchBtn").disabled = true;
      try {
        const r = await fetch("/api/art/stock-search", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ query: q, provider, offline_only, limit: 8 }),
        });
        const j = await r.json().catch(() => ({}));
        if (!r.ok || !j.ok) {
          if (msg) msg.textContent = `Отказ: ${j.error || r.status}`;
          if ($("imgStockGrid")) $("imgStockGrid").innerHTML = "";
          return;
        }
        const items = j.items || [];
        const tr = j.translated_query ? ` · EN: ${j.translated_query}` : "";
        if (msg) msg.textContent = `${items.length} · ${j.provider || provider}${tr} · не PASS`;
        const grid = $("imgStockGrid");
        if (!grid) return;
        grid.innerHTML = items.map((it, idx) => {
          const thumb = it.thumb_url || it.asset_url || "";
          const asset = it.asset_url || "";
          return `<button type="button" class="btn sm" data-stock-idx="${idx}" style="padding:4px;height:auto;display:block;">
            <img src="${thumb}" alt="" style="width:100%;aspect-ratio:1;object-fit:cover;border-radius:4px;display:block;"/>
            <div style="font-size:0.62rem;margin-top:2px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;">${(it.title || it.source_id || "").slice(0, 40)}</div>
          </button>`;
        }).join("") || `<span style="font-size:0.78rem;color:var(--muted);">пусто</span>`;
        grid.querySelectorAll("[data-stock-idx]").forEach((btn) => {
          btn.onclick = async () => {
            const i = Number(btn.getAttribute("data-stock-idx") || -1);
            const hit = items[i];
            if (!hit || !hit.asset_url) return;
            if (msg) msg.textContent = "Импорт URL…";
            const off = imgNetOffline() || ($("artOfflineOnly") ? !!$("artOfflineOnly").checked : true);
            try {
              const ir = await fetch("/api/art/import-url", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({
                  url: hit.asset_url,
                  slug: (($("artSlugInput") && $("artSlugInput").value) || "stock").trim() || "stock",
                  offline_only: off,
                }),
              });
              const ij = await ir.json().catch(() => ({}));
              if (!ir.ok || !ij.ok) {
                if (msg) msg.textContent = `Import отказ: ${ij.error || ir.status}`;
                return;
              }
              IMG_SRC_FILE = ij.file || "";
              IMG_ORIG_FILE = IMG_SRC_FILE;
              IMG_OUT_FILE = "";
              if ($("imgInputPath")) $("imgInputPath").value = IMG_SRC_FILE;
              _setBeforeAfter(IMG_ORIG_FILE, "");
              setImgPreview("imgAfterBox", "", "ждёт");
              if (msg) msg.textContent = `Импорт OK → ${IMG_SRC_FILE}`;
              await loadImgGallery();
            } catch (err) {
              if (msg) msg.textContent = `Import ошибка: ${err}`;
            }
          };
        });
      } catch (err) {
        if (msg) msg.textContent = `Ошибка: ${err}`;
      } finally {
        $("imgStockSearchBtn").disabled = false;
      }
    };
  }
}

function syncArtSpaceVisibility() {
  const wrap = $("artSpaceWrap");
  const prov = ($("artProviderSel") && $("artProviderSel").value) || "pollinations";
  if (wrap) wrap.style.display = prov === "hf_space" ? "block" : "none";
}

async function warnIfComfyOffline() {
  const msg = $("artRestyleMsg");
  const prov = ($("artProviderSel") && $("artProviderSel").value) || "";
  if (prov !== "comfyui") return true;
  try {
    const r = await fetch("/api/studio/status");
    const j = await r.json().catch(() => ({}));
    const ok = !!(j && j.comfyui && j.comfyui.available);
    if (!ok) {
      if (msg) {
        msg.textContent =
          "ComfyUI: OFF (нет процесса на :8188). На этом ПК без CUDA бери pollinations — или запусти ComfyUI и обнови страницу.";
      }
      return false;
    }
  } catch (_) {
    if (msg) msg.textContent = "Не удалось проверить ComfyUI — если Пересобрать упадёт, смени на pollinations.";
    return false;
  }
  return true;
}

if ($("artProviderSel")) {
  $("artProviderSel").onchange = async () => {
    syncArtSpaceVisibility();
    await warnIfComfyOffline();
  };
  syncArtSpaceVisibility();
}

function looksLikeHfSpace(text) {
  return /^[A-Za-z0-9][A-Za-z0-9_.-]*\/[A-Za-z0-9][A-Za-z0-9_.-]*$/.test((text || "").trim());
}

if ($("artComposeClearBtn")) {
  $("artComposeClearBtn").onclick = () => {
    IMG_COMPOSE_REFS = [];
    renderComposeChips();
    if ($("artComposeMsg")) $("artComposeMsg").textContent = "Рефы очищены.";
  };
}
const artComposeBtn = $("artComposeBtn");
if (artComposeBtn) {
  artComposeBtn.onclick = async () => {
    const msg = $("artComposeMsg");
    const base = (($("imgInputPath") && $("imgInputPath").value) || IMG_SRC_FILE || "").trim();
    const instruction = (($("artComposePrompt") && $("artComposePrompt").value) || "").trim();
    const labelsRaw = (($("artComposeLabels") && $("artComposeLabels").value) || "").trim();
    const slug = (($("artSlugInput") && $("artSlugInput").value) || "compose").trim() || "compose";
    if (!base) {
      if (msg) msg.textContent = "Сначала выбери базу (персонажа) в галерее.";
      return;
    }
    if (!IMG_COMPOSE_REFS.length) {
      if (msg) msg.textContent = "Добавь референсы: Shift+клик по мечу / шляпе / кольцу в галерее.";
      return;
    }
    if (instruction.length < 3) {
      if (msg) msg.textContent = "Опиши сборку: «девушка в шляпе, меч в руке, кольцо на пальце».";
      return;
    }
    let offline_only = $("artOfflineOnly") ? !!$("artOfflineOnly").checked : false;
    if (imgNetOffline()) offline_only = true;
    if (offline_only) {
      if (msg) msg.textContent = "Для сборки нужен Интернет ON + FAL_KEY.";
      return;
    }
    const labels = labelsRaw
      ? labelsRaw.split(",").map((s) => s.trim()).filter(Boolean)
      : [];
    const files = [base, ...IMG_COMPOSE_REFS];
    if (msg) msg.textContent = `Собираю ${files.length} картинки в одну сцену (Fal Multi)… 30–90 сек`;
    artComposeBtn.disabled = true;
    try {
      const r = await fetch("/api/art/compose", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          files,
          instruction,
          labels,
          slug,
          offline_only: false,
        }),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.ok) {
        if (msg) msg.textContent = `Сборка отказ: ${j.error || r.status}`;
        return;
      }
      const beforeKeep = IMG_ORIG_FILE || IMG_SRC_FILE;
      IMG_OUT_FILE = j.file || "";
      if (IMG_OUT_FILE) {
        IMG_SRC_FILE = IMG_OUT_FILE;
        if ($("imgInputPath")) $("imgInputPath").value = IMG_OUT_FILE;
      }
      _setBeforeAfter(beforeKeep, IMG_OUT_FILE);
      if ($("imgSaveBtn")) $("imgSaveBtn").disabled = !IMG_OUT_FILE;
      if ($("imgDeleteBtn")) $("imgDeleteBtn").disabled = !(IMG_OUT_FILE || IMG_SRC_FILE);
      if ($("imgUseInDeckBtn")) $("imgUseInDeckBtn").disabled = !IMG_OUT_FILE;
      if (msg) msg.textContent = `Собрано → ${j.file} · можно править дальше / Сохранить`;
      await loadImgGallery();
      renderComposeChips();
    } catch (err) {
      if (msg) msg.textContent = `Сборка ошибка: ${err}`;
    } finally {
      artComposeBtn.disabled = false;
    }
  };
}
renderComposeChips();

function _artSmartStatus(j, provider) {
  const smart = j.smart || {};
  const chosen = (smart.chosen && smart.chosen.id) || j.provider || provider;
  const kind = smart.task_kind || j.edit_mode || "";
  const paid = j.is_paid ? " · ⚠ платный" : " · free";
  const path = j.path ? ` · path=${j.path}` : "";
  const pb = smart.paid_better && smart.paid_better.message
    ? ` · paid_better: ${String(smart.paid_better.message).slice(0, 120)}`
    : "";
  return `chosen=${chosen}${kind ? " · " + kind : ""}${paid}${path}${pb} → ${j.file || "(plan)"}`;
}

const artEditBtn = $("artEditBtn");
if (artEditBtn) {
  artEditBtn.onclick = async () => {
    const msg = $("artRestyleMsg");
    const input = (($("imgInputPath") && $("imgInputPath").value) || IMG_SRC_FILE || "").trim();
    const instruction = (($("artPromptExtra") && $("artPromptExtra").value) || "").trim();
    const provider = (($("artEditProvider") && $("artEditProvider").value) || "auto").trim() || "auto";
    const allow_paid = $("artAllowPaid") ? !!$("artAllowPaid").checked : false;
    const job = ART_STUDIO_JOB || "auto";
    if (instruction.length < 3) {
      if (msg) msg.textContent = "Напиши любую задачу обычным языком…";
      return;
    }
    if (job === "compose") {
      if (msg) msg.textContent = "Режим Сборка → кнопка «Собрать в одну картинку» в блоке 2b.";
      return;
    }
    if (job === "upscale") {
      // Reuse existing upscale button path.
      if ($("artUpscaleBtn")) {
        $("artUpscaleBtn").click();
        return;
      }
    }
    let offline_only = $("artOfflineOnly") ? !!$("artOfflineOnly").checked : false;
    if (imgNetOffline()) offline_only = true;
    const localOk = provider === "comfyui" || provider === "free";
    const useSmart = provider === "auto" || provider === "smart" || localOk;
    if (job !== "generate" && job !== "auto" && !input) {
      if (msg) msg.textContent = "Нужен исходник, либо режим «Создать» / «Авто» без файла.";
      return;
    }
    if (!useSmart && !input) {
      if (msg) msg.textContent = "Сначала выбери исходник или режим «Создать».";
      return;
    }
    if (!useSmart && offline_only && !localOk) {
      if (msg) msg.textContent = "Для облачной правки нужен Интернет ON (или выбери ComfyUI).";
      return;
    }
    if (msg) {
      msg.textContent = useSmart
        ? `Smart · ${provider} · job=${job}${job === "ui_redesign" ? " · " + ART_UI_INTENSITY + "/" + ART_UI_PRESET : ""}…`
        : `Правка (${provider})… до 2 мин`;
    }
    artEditBtn.disabled = true;
    try {
      const endpoint = useSmart ? "/api/art/smart" : "/api/art/edit";
      const payload = useSmart
        ? _artSmartPayload({ plan_only: false })
        : {
            input,
            instruction,
            slug: (($("artSlugInput") && $("artSlugInput").value) || "smart").trim() || "smart",
            provider,
            allow_paid: localOk ? false : allow_paid,
            refine: true,
            offline_only: false,
          };
      if (payload.allow_paid && window.dupPower) {
        const token = await window.dupPower.request("fal_image_edit", 1);
        if (!token) {
          if (msg) msg.textContent = "Платный запуск отменён — галочку «платно» можно снять и сделать бесплатно.";
          return;
        }
        payload.paid_token = token;
      }
      const r = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.ok) {
        if (msg) msg.textContent = `Отказ: ${j.error || r.status}`;
        return;
      }
      const beforeKeep = job === "generate" ? "" : (IMG_ORIG_FILE || input || IMG_SRC_FILE);
      if (job !== "generate" && !IMG_ORIG_FILE && input) IMG_ORIG_FILE = input;
      IMG_OUT_FILE = j.file || "";
      // Keep editing the latest result, but Before always shows the locked original.
      if (IMG_OUT_FILE) {
        IMG_SRC_FILE = IMG_OUT_FILE;
        if ($("imgInputPath")) $("imgInputPath").value = IMG_OUT_FILE;
      }
      if (job === "generate") {
        // Do not chain generate→edit on the new still unless user switches job.
        IMG_ORIG_FILE = "";
        setImgPreview("imgBeforeBox", "", "создать");
        setImgPreview("imgAfterBox", _imgUrl(IMG_OUT_FILE), "ждёт");
        if ($("imgInputPath") && IMG_OUT_FILE) $("imgInputPath").value = IMG_OUT_FILE;
      } else {
        _setBeforeAfter(beforeKeep, IMG_OUT_FILE);
      }
      if ($("imgUseInDeckBtn")) $("imgUseInDeckBtn").disabled = !IMG_OUT_FILE;
      if ($("imgSaveBtn")) $("imgSaveBtn").disabled = !IMG_OUT_FILE;
      if ($("imgDeleteBtn")) $("imgDeleteBtn").disabled = !(IMG_OUT_FILE || IMG_SRC_FILE);
      if (msg) {
        msg.textContent = `Готово · job=${job} · ${_artSmartStatus(j, provider)}`;
      }
      await loadImgGallery();
    } catch (err) {
      if (msg) msg.textContent = `Ошибка: ${err}`;
    } finally {
      artEditBtn.disabled = false;
    }
  };
}

const artSmartPlanBtn = $("artSmartPlanBtn");
if (artSmartPlanBtn) {
  artSmartPlanBtn.onclick = async () => {
    const msg = $("artRestyleMsg");
    const instruction = (($("artPromptExtra") && $("artPromptExtra").value) || "").trim();
    if (instruction.length < 3) {
      if (msg) msg.textContent = "Напиши задачу для плана…";
      return;
    }
    if (msg) msg.textContent = "Считаю smart-план (без генерации)…";
    artSmartPlanBtn.disabled = true;
    try {
      const r = await fetch("/api/art/smart", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(_artSmartPayload({ plan_only: true, use_llm: true })),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.ok) {
        if (msg) msg.textContent = `План отказ: ${j.error || r.status}`;
        return;
      }
      const ch = (j.chosen && j.chosen.id) || "?";
      const why = (j.chosen && j.chosen.why) || "";
      const pb = j.paid_better && j.paid_better.message
        ? ` · ${j.paid_better.message}`
        : "";
      const preset = j.ui_preset || ART_UI_PRESET;
      const inten = j.ui_intensity || ART_UI_INTENSITY;
      if (msg) {
        msg.textContent = `План: kind=${j.task_kind} · ${inten}/${preset} · chosen=${ch} (${why})${pb}`;
      }
    } catch (err) {
      if (msg) msg.textContent = `План ошибка: ${err}`;
    } finally {
      artSmartPlanBtn.disabled = false;
    }
  };
}

if ($("artImportUrlBtn")) {
  $("artImportUrlBtn").onclick = async () => {
    const msg = $("artRestyleMsg");
    const url = (($("artImportUrl") && $("artImportUrl").value) || "").trim();
    if (!url.startsWith("https://")) {
      if (msg) msg.textContent = "Нужен https:// URL (Pixabay/Pexels/… allowlist).";
      return;
    }
    let offline_only = $("artOfflineOnly") ? !!$("artOfflineOnly").checked : false;
    if (imgNetOffline()) offline_only = true;
    if (offline_only) {
      if (msg) msg.textContent = "Импорт URL нужен Интернет ON.";
      return;
    }
    const slug = (($("artSlugInput") && $("artSlugInput").value) || "web").trim() || "web";
    if (msg) msg.textContent = "Импорт URL…";
    try {
      const r = await fetch("/api/art/import-url", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url, slug, offline_only: false }),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.ok) {
        if (msg) msg.textContent = `Импорт отказ: ${j.error || r.status}`;
        return;
      }
      IMG_SRC_FILE = j.file || "";
      IMG_OUT_FILE = "";
      if ($("imgInputPath")) $("imgInputPath").value = IMG_SRC_FILE;
      setImgPreview("imgBeforeBox", j.url || ("/" + IMG_SRC_FILE), "нет файла");
      if ($("imgSaveBtn")) $("imgSaveBtn").disabled = !IMG_SRC_FILE;
      if ($("imgDeleteBtn")) $("imgDeleteBtn").disabled = !IMG_SRC_FILE;
      if (msg) msg.textContent = `Импорт OK → ${j.file}`;
      await loadImgGallery();
      renderComposeChips();
    } catch (err) {
      if (msg) msg.textContent = `Импорт ошибка: ${err}`;
    }
  };
}

const artRestyleBtn = $("artRestyleBtn");
if (artRestyleBtn) {
  artRestyleBtn.onclick = async () => {
    const msg = $("artRestyleMsg");
    const style = ($("artStyleSel") && $("artStyleSel").value) || "neon_nexus";
    let provider = ($("artProviderSel") && $("artProviderSel").value) || "pollinations";
    const slug = (($("artSlugInput") && $("artSlugInput").value) || "shot").trim() || "shot";
    const input = (($("imgInputPath") && $("imgInputPath").value) || IMG_SRC_FILE || "").trim();
    let space = (($("artSpaceInput") && $("artSpaceInput").value) || "").trim();
    let promptExtra = (($("artPromptExtra") && $("artPromptExtra").value) || "").trim();
    // Rescue: user typed Russian intent into HF Space field by mistake.
    if (space && !looksLikeHfSpace(space)) {
      if (!promptExtra) promptExtra = space;
      if ($("artSpaceInput")) $("artSpaceInput").value = "";
      space = "";
    }
    if (provider === "hf_space" && !looksLikeHfSpace(space)) {
      provider = "pollinations";
      if ($("artProviderSel")) $("artProviderSel").value = "pollinations";
      syncArtSpaceVisibility();
      if (msg) msg.textContent = "hf_space без OWNER/SPACE → переключил на pollinations…";
    }
    // ComfyUI OFF on this PC → same path as pollinations (previous successful restyle).
    if (provider === "comfyui") {
      const comfyOk = await warnIfComfyOffline();
      if (!comfyOk) {
        provider = "pollinations";
        if ($("artProviderSel")) $("artProviderSel").value = "pollinations";
        syncArtSpaceVisibility();
        if (msg) msg.textContent = "ComfyUI недоступен → Пересобираю через pollinations (как прошлый кадр)…";
      }
    }
    let offline_only = $("artOfflineOnly") ? !!$("artOfflineOnly").checked : false;
    if (imgNetOffline()) offline_only = true;
    if (!input) {
      if (msg) msg.textContent = "Сначала укажи исходник (drag-drop или путь).";
      return;
    }
    // «четче» alone → prefer Upscale, not restyle
    const lowPrompt = (promptExtra || "").toLowerCase();
    if (/четч|чётч|резк|ясн|sharper|clearer|upscale/.test(lowPrompt) && !/neon|cinematic|glass|cyber|lotus|saas/.test(lowPrompt)) {
      if (msg) msg.textContent = "Для «четче» лучше кнопка «Сделать чётче (Upscale)». Restyle всё равно запущу…";
    }
    if (msg && !String(msg.textContent || "").includes("pollinations")) msg.textContent = "Пересобираю…";
    artRestyleBtn.disabled = true;
    try {
      const body = {
        mode: "image",
        provider,
        style,
        slug,
        offline_only,
        input,
      };
      if (space) body.space = space;
      if (promptExtra) body.prompt = promptExtra;
      const r = await fetch("/api/art/restyle", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.ok) {
        const err = String(j.error || r.statusText || r.status);
        if (/comfyui unreachable|ComfyUI unreachable/i.test(err) && provider === "comfyui") {
          if (msg) msg.textContent = "ComfyUI offline → повтор через pollinations…";
          const body2 = { ...body, provider: "pollinations" };
          delete body2.space;
          const r2 = await fetch("/api/art/restyle", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body2),
          });
          const j2 = await r2.json().catch(() => ({}));
          if (!r2.ok || !j2.ok) {
            if (msg) msg.textContent = `Отказ: ${j2.error || r2.status}`;
            return;
          }
          IMG_OUT_FILE = j2.file || "";
          setImgPreview("imgAfterBox", "/" + IMG_OUT_FILE, "ждёт restyle");
          if ($("imgUseInDeckBtn")) $("imgUseInDeckBtn").disabled = !IMG_OUT_FILE;
          if (msg) msg.textContent = `Готово через pollinations → ${j2.file}`;
          await loadImgGallery();
          return;
        }
        if (msg) msg.textContent = `Отказ: ${err}`;
        return;
      }
      IMG_OUT_FILE = j.file || "";
      setImgPreview("imgAfterBox", "/" + IMG_OUT_FILE, "ждёт restyle");
      if ($("imgUseInDeckBtn")) $("imgUseInDeckBtn").disabled = !IMG_OUT_FILE;
      if (msg) {
        msg.textContent = `Готово → ${j.file} · справа After`;
      }
      await loadImgGallery();
    } catch (err) {
      if (msg) msg.textContent = `Ошибка: ${err}`;
    } finally {
      artRestyleBtn.disabled = false;
    }
  };
}

const artUpscaleBtn = $("artUpscaleBtn");
if (artUpscaleBtn) {
  artUpscaleBtn.onclick = async () => {
    const msg = $("artRestyleMsg");
    const input = (($("imgInputPath") && $("imgInputPath").value) || IMG_SRC_FILE || "").trim();
    const slug = (($("artSlugInput") && $("artSlugInput").value) || "upscale").trim() || "upscale";
    if (!input) {
      if (msg) msg.textContent = "Сначала укажи исходник — потом «Сделать чётче».";
      return;
    }
    if (msg) msg.textContent = "Upscale (Real-ESRGAN / Lanczos)…";
    artUpscaleBtn.disabled = true;
    try {
      const r = await fetch("/api/art/upscale", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ input, slug, width: 1920, height: 1080 }),
      });
      const j = await r.json().catch(() => ({}));
      if (!r.ok || !j.ok) {
        if (msg) msg.textContent = `Отказ upscale: ${j.error || r.status}`;
        return;
      }
      IMG_OUT_FILE = j.file || "";
      setImgPreview("imgAfterBox", (j.url || ("/" + IMG_OUT_FILE)), "ждёт restyle");
      if ($("imgUseInDeckBtn")) $("imgUseInDeckBtn").disabled = !IMG_OUT_FILE;
      if (msg) {
        const fb = j.fallback_reason ? ` · ${j.fallback_reason}` : "";
        msg.textContent = `Чётче OK → ${j.file} · ${j.method || "?"}${fb}`;
      }
      await loadImgGallery();
    } catch (err) {
      if (msg) msg.textContent = `Ошибка upscale: ${err}`;
    } finally {
      artUpscaleBtn.disabled = false;
    }
  };
}

wireImageStudio();

if ($("gotoImageStudioBtn")) {
  $("gotoImageStudioBtn").onclick = () => {
    const btn = document.querySelector('[data-tab="images"]');
    if (btn) btn.click();
  };
}

document.querySelector('[data-tab="3d"]').addEventListener("click", () => {
  load3dModels();
  loadCinemaStageDecks();
});

document.querySelector('[data-tab="images"]')?.addEventListener("click", () => {
  syncImgStudioNetPill();
  loadArtStyles();
  loadArtStudioStatus();
  loadImgGallery();
});


// ==================== CINEMA STAGE DIRECTOR & BLENDER MASTER (WAVE 6A) ====================
let CS_CATALOG = { actors: [], stages: [], blender: { available: false } };
let CS_CURRENT_DECK = null;
let CS_CURRENT_SLIDE = null;

function updateCsBlenderBadge() {
  const b = $("csBlenderBadge");
  if (!b) return;
  const info = CS_CATALOG.blender || {};
  if (info.available) {
    b.textContent = `${info.version || "Blender"} · READY`;
    b.style.borderColor = "rgba(0,212,184,0.65)";
    b.style.color = "#00d4b8";
  } else {
    b.textContent = "Blender не найден (экспорт scene.py)";
    b.style.borderColor = "rgba(251,191,36,0.55)";
    b.style.color = "#fbbf24";
  }
}

function populateCsStageSelect() {
  const sel = $("csStageSel");
  if (!sel) return;
  const cur = sel.value || (CS_CURRENT_SLIDE && CS_CURRENT_SLIDE.cinema_stage && CS_CURRENT_SLIDE.cinema_stage.stage) || "";
  const opts = ['<option value="">(без 3D-сцены / пустой фон)</option>'];
  for (const s of CS_CATALOG.stages || []) {
    opts.push(`<option value="${esc(s.id)}">${esc(s.label || s.id)} (${esc(s.id)})</option>`);
  }
  sel.innerHTML = opts.join("");
  if (cur) sel.value = cur;
}

function renderCsEditor() {
  const sl = CS_CURRENT_SLIDE;
  const actorsBox = $("csActorsBox");
  const turnsList = $("csTurnsList");
  if (!sl || !sl.cinema_stage || !actorsBox || !turnsList) {
    if (actorsBox) actorsBox.textContent = "Нет cinema_stage слайда в выбранной колоде.";
    if (turnsList) turnsList.innerHTML = "";
    return;
  }
  const cs = sl.cinema_stage;
  populateCsStageSelect();
  if ($("csStageSel")) $("csStageSel").value = cs.stage || "";
  if ($("csLightingSel")) $("csLightingSel").value = cs.lighting || "studio_3point";

  const catalogActors = CS_CATALOG.actors || [];
  const actors = cs.actors || [];
  actorsBox.innerHTML = actors.map((a, idx) => {
    const curId = a.id || "";
    const inCatalog = catalogActors.some((ca) => ca.id === curId);
    const opts = [
      ...(!inCatalog && curId ? [`<option value="${esc(curId)}" selected>${esc(a.label || curId)}</option>`] : []),
      ...catalogActors.map((ca) => {
        const tierTag = ca.tier === "full_rig_morph" ? "риг+рот" : ca.tier === "rigged" ? "риг" : "статика";
        return `<option value="${esc(ca.id)}"${ca.id === curId ? " selected" : ""}>${esc(ca.label || ca.id)} [${tierTag}]</option>`;
      }),
    ].join("");
    const slots = ["left", "center", "right"].map((s) => `<option value="${s}"${(a.slot || "center") === s ? " selected" : ""}>${s}</option>`).join("");
    const yawVal = typeof a.yaw_deg === "number" ? a.yaw_deg : 0;
    return `<div class="cs-actor-row" data-idx="${idx}" style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;background:rgba(15,23,42,0.55);border:1px solid var(--line);border-radius:8px;padding:5px 7px;">
      <select class="cs-a-id" style="flex:1;min-width:150px;" onchange="changeCsActor(${idx}, this.value)">${opts}</select>
      <select class="cs-a-slot" style="width:82px;" title="Позиция на сцене">${slots}</select>
      <input type="number" class="cs-a-yaw" value="${yawVal}" step="15" min="-360" max="360" style="width:68px;" title="Поворот актёра (градусы, напр. -90)"/>
      ${actors.length > 1 ? `<button class="btn sm" onclick="removeCsActor(${idx})" title="Убрать актёра">×</button>` : ""}
    </div>`;
  }).join("") || "—";

  const propsBox = $("csPropsBox");
  if (propsBox) {
    const props = cs.props || [];
    propsBox.innerHTML = props.map((p, idx) => {
      const known = S3D_MODELS.some((m) => m.file === p.model);
      const mOpts = [
        ...(!known && p.model ? [`<option value="${esc(p.model)}" selected>${esc(p.model)}</option>`] : []),
        ...S3D_MODELS.map((m) => `<option value="${esc(m.file)}"${m.file === p.model ? " selected" : ""}>${esc(m.name)}</option>`),
      ].join("");
      const num = (cls, val, step, title, w) =>
        `<input type="number" class="${cls}" value="${val}" step="${step}" style="width:${w}px;" title="${title}"/>`;
      return `<div class="cs-prop-row" data-idx="${idx}" style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;background:rgba(15,23,42,0.55);border:1px solid var(--line);border-radius:8px;padding:5px 7px;">
        <select class="cs-p-model" style="flex:1;min-width:150px;">${mOpts}</select>
        ${num("cs-p-x", p.x ?? 0, 0.1, "X: влево(-) / вправо(+), метры", 62)}
        ${num("cs-p-z", p.z ?? 0, 0.1, "Z: назад(-) / к камере(+), метры", 62)}
        ${num("cs-p-h", p.height ?? 1, 0.1, "Высота объекта, метры (актёр ≈1.72)", 62)}
        ${num("cs-p-yaw", p.yaw_deg ?? 0, 15, "Поворот, градусы", 62)}
        <button class="btn sm" onclick="removeCsProp(${idx})" title="Убрать объект">×</button>
      </div>`;
    }).join("") || '<span style="font-size:0.78rem;color:var(--muted);">Нет объектов. «+ Объект» — поставить любую 3D-модель (стол, машину, дерево...).</span>';
  }

  const actorIds = actors.map((a) => a.id);
  const turns = cs.turns || [];
  turnsList.innerHTML = turns.map((t, idx) => {
    const aOpts = actorIds.map((aid) => `<option value="${esc(aid)}"${aid === t.actor ? " selected" : ""}>${esc(aid)}</option>`).join("");
    const cams = ["auto", "wide", "closeup", "over_shoulder"].map((c) => `<option value="${c}"${(t.camera || "auto") === c ? " selected" : ""}>${c}</option>`).join("");
    const emos = ["neutral", "happy", "serious", "surprised"].map((e) => `<option value="${e}"${(t.emotion || "neutral") === e ? " selected" : ""}>${e}</option>`).join("");
    const gazes = ["auto", "camera", "speaker", "audience"].map((g) => `<option value="${g}"${(t.gaze || "auto") === g ? " selected" : ""}>gaze:${g}</option>`).join("");
    return `<div class="cs-turn-row" data-idx="${idx}" style="background:rgba(15,23,42,0.55);border:1px solid var(--line);border-radius:8px;padding:6px 8px;">
      <div class="row" style="gap:6px;margin-bottom:5px;flex-wrap:wrap;">
        <select class="cs-t-actor" style="width:115px;">${aOpts}</select>
        <select class="cs-t-cam" style="width:115px;">${cams}</select>
        <select class="cs-t-emo" style="width:105px;">${emos}</select>
        <select class="cs-t-gaze" style="width:118px;">${gazes}</select>
        <button class="btn sm" style="margin-left:auto;" onclick="removeCsTurn(${idx})">×</button>
      </div>
      <textarea class="cs-t-text" rows="2" style="width:100%;font-size:0.8rem;resize:vertical;">${esc(t.text || "")}</textarea>
    </div>`;
  }).join("");
}

function collectCsActorsFromDom() {
  const rows = document.querySelectorAll("#csActorsBox .cs-actor-row");
  const prevActors = (CS_CURRENT_SLIDE && CS_CURRENT_SLIDE.cinema_stage && CS_CURRENT_SLIDE.cinema_stage.actors) || [];
  const catalogActors = CS_CATALOG.actors || [];
  const out = [];
  rows.forEach((row, idx) => {
    const aid = row.querySelector(".cs-a-id")?.value || "";
    const slot = row.querySelector(".cs-a-slot")?.value || "center";
    const yawRaw = parseFloat(row.querySelector(".cs-a-yaw")?.value || "0");
    const yaw_deg = Number.isFinite(yawRaw) ? yawRaw : 0;
    const prev = prevActors[idx] || {};
    const cat = catalogActors.find((c) => c.id === aid) || {};
    const entry = {
      id: aid,
      label: cat.label || prev.label || aid,
      slot,
      scale: typeof prev.scale === "number" ? prev.scale : (cat.default_scale || 1.0),
    };
    if (prev.voice) entry.voice = prev.voice;
    if (yaw_deg !== 0) entry.yaw_deg = yaw_deg;
    out.push(entry);
  });
  return out;
}

function collectCsPropsFromDom() {
  const rows = document.querySelectorAll("#csPropsBox .cs-prop-row");
  const out = [];
  const numOr = (row, cls, dflt) => {
    const v = parseFloat(row.querySelector(cls)?.value ?? "");
    return Number.isFinite(v) ? v : dflt;
  };
  rows.forEach((row, idx) => {
    const model = row.querySelector(".cs-p-model")?.value || "";
    if (!model) return;
    out.push({
      id: `prop_${idx}`,
      model,
      x: numOr(row, ".cs-p-x", 0),
      z: numOr(row, ".cs-p-z", 0),
      y: 0,
      height: numOr(row, ".cs-p-h", 1),
      yaw_deg: numOr(row, ".cs-p-yaw", 0),
    });
  });
  return out;
}

window.removeCsProp = (idx) => {
  if (!CS_CURRENT_SLIDE || !CS_CURRENT_SLIDE.cinema_stage) return;
  const cs = CS_CURRENT_SLIDE.cinema_stage;
  const props = collectCsPropsFromDom();
  props.splice(idx, 1);
  cs.props = props;
  cs.actors = collectCsActorsFromDom();
  cs.turns = collectCsTurnsFromDom();
  renderCsEditor();
};

window.changeCsActor = (idx, newId) => {
  if (!CS_CURRENT_SLIDE || !CS_CURRENT_SLIDE.cinema_stage) return;
  const cs = CS_CURRENT_SLIDE.cinema_stage;
  const oldId = (cs.actors && cs.actors[idx] && cs.actors[idx].id) || "";
  const actors = collectCsActorsFromDom();
  const turns = collectCsTurnsFromDom();
  if (oldId && newId && oldId !== newId) {
    turns.forEach((t) => { if (t.actor === oldId) t.actor = newId; });
  }
  cs.actors = actors;
  cs.props = collectCsPropsFromDom();
  cs.turns = turns;
  renderCsEditor();
};

window.removeCsActor = (idx) => {
  if (!CS_CURRENT_SLIDE || !CS_CURRENT_SLIDE.cinema_stage) return;
  const cs = CS_CURRENT_SLIDE.cinema_stage;
  const actors = collectCsActorsFromDom();
  if (actors.length <= 1) return;
  const removedId = actors[idx]?.id;
  actors.splice(idx, 1);
  const turns = collectCsTurnsFromDom();
  const fallbackId = actors[0].id;
  turns.forEach((t) => { if (t.actor === removedId) t.actor = fallbackId; });
  cs.actors = actors;
  cs.props = collectCsPropsFromDom();
  cs.turns = turns;
  renderCsEditor();
};

function collectCsTurnsFromDom() {
  const rows = document.querySelectorAll("#csTurnsList .cs-turn-row");
  const out = [];
  rows.forEach((row) => {
    out.push({
      actor: row.querySelector(".cs-t-actor").value,
      camera: row.querySelector(".cs-t-cam").value,
      emotion: row.querySelector(".cs-t-emo").value,
      gaze: row.querySelector(".cs-t-gaze")?.value || "auto",
      text: row.querySelector(".cs-t-text").value.trim(),
    });
  });
  return out;
}

window.removeCsTurn = (idx) => {
  if (!CS_CURRENT_SLIDE || !CS_CURRENT_SLIDE.cinema_stage) return;
  const turns = collectCsTurnsFromDom();
  if (turns.length <= 1) return;
  turns.splice(idx, 1);
  CS_CURRENT_SLIDE.cinema_stage.turns = turns;
  CS_CURRENT_SLIDE.cinema_stage.actors = collectCsActorsFromDom();
  CS_CURRENT_SLIDE.cinema_stage.props = collectCsPropsFromDom();
  renderCsEditor();
};

async function loadCinemaStageDeckDetail(slug) {
  const slideSel = $("csSlideSel");
  if (!slug || !slideSel) return;
  try {
    const r = await fetch(`/api/deck?slug=${encodeURIComponent(slug)}`);
    const d = await r.json();
    if (!d.ok || !d.deck) return;
    CS_CURRENT_DECK = d.deck;
    const csSlides = (d.deck.slides || []).filter((s) => s && s.type === "cinema_stage");
    slideSel.innerHTML = csSlides.length
      ? csSlides.map((s) => `<option value="${esc(s.id)}">${esc(s.id)} · ${esc(s.title || "cinema_stage")}</option>`).join("")
      : '<option value="">(нет cinema_stage)</option>';
    CS_CURRENT_SLIDE = csSlides[0] || null;
    renderCsEditor();
  } catch { /* ignore */ }
}

async function loadCinemaStageDecks() {
  const deckSel = $("csDeckSel");
  if (!deckSel) return;
  try {
    const r = await fetch("/api/state");
    const d = await r.json();
    const decks = (d && d.decks) || [];
    const prev = deckSel.value;
    deckSel.innerHTML = decks.map((dk) => {
      const cnt = dk.slide_count ?? dk.slides ?? "?";
      return `<option value="${esc(dk.slug)}">${esc(dk.slug)} (${cnt} сл.)</option>`;
    }).join("");
    const preferred = decks.find((dk) => dk.slug === prev)?.slug
      || decks.find((dk) => dk.slug === "cinema-stage-demo")?.slug
      || (decks[0] && decks[0].slug) || "";
    if (preferred) {
      deckSel.value = preferred;
      await loadCinemaStageDeckDetail(preferred);
    }
  } catch { /* ignore */ }
}

function parseCsFrameRange(raw) {
  const s = String(raw || "").trim();
  if (!s) return null;
  const parts = s.replace("-", ":").split(":");
  if (parts.length !== 2) return null;
  const a = parseInt(parts[0], 10);
  const b = parseInt(parts[1], 10);
  if (Number.isNaN(a) || Number.isNaN(b) || a < 0 || b < a) return null;
  return [a, b];
}

async function runCsBlenderAction(mode) {
  const slug = $("csDeckSel")?.value || "";
  const slideId = $("csSlideSel")?.value || "";
  const statusEl = $("csBlStatus");
  const outEl = $("csBlOutput");
  if (!slug || !slideId) {
    if (statusEl) statusEl.textContent = "Сначала выбери колоду и cinema_stage слайд.";
    return;
  }
  const engine = $("csBlEngine")?.value || "eevee";
  const device = $("csBlDevice")?.value || "auto";
  const samples = Math.max(1, parseInt($("csBlSamples")?.value || "16", 10) || 16);
  const stillFrame = Math.max(0, parseInt($("csBlStillFrame")?.value || "45", 10) || 0);
  const frameRange = parseCsFrameRange($("csBlFrameRange")?.value || "");
  const burnCaptions = Boolean($("csBlBurnCaptions")?.checked);

  const payload = { slug, slide_id: slideId, engine, device, samples, write: true };
  if (mode === "preview") {
    payload.render = true;
    payload.still_frame = stillFrame;
    if (statusEl) statusEl.textContent = `Рендер кадра #${stillFrame} в Blender (${engine.toUpperCase()}, ${samples} spp)...`;
  } else if (mode === "master") {
    payload.render = true;
    payload.master = true;
    payload.burn_captions = burnCaptions;
    if (frameRange) payload.frame_range = frameRange;
    if (statusEl) statusEl.textContent = `Рендер мастер-клипа в Blender (${engine.toUpperCase()}) + ASS + −16 LUFS + Media QA...`;
  } else {
    payload.render = false;
    if (statusEl) statusEl.textContent = "Экспортирую scene.py + scene_manifest.json...";
  }

  const btns = [$("csBlExportBtn"), $("csBlPreviewBtn"), $("csBlMasterBtn")];
  btns.forEach((b) => { if (b) b.disabled = true; });
  try {
    const r = await fetch("/api/actors/export-blender", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const d = await r.json();
    if (!d.ok && !d.master) {
      if (statusEl) statusEl.textContent = `Ошибка: ${d.error || "неизвестная ошибка"}`;
      return;
    }
    if (mode === "preview" && d.preview_url) {
      if (statusEl) statusEl.textContent = `Готово: кадр #${stillFrame} (${(d.rendered_bytes / 1024).toFixed(0)} КБ)${d.cycles_device_log ? ` · ${d.cycles_device_log}` : ""}`;
      if (outEl) outEl.innerHTML = `<img src="${esc(d.preview_url)}?t=${Date.now()}" alt="Blender preview" style="width:100%;max-height:340px;object-fit:contain;border-radius:8px;"/>`;
    } else if (mode === "master" && d.master) {
      const m = d.master;
      const lufs = m.loudness ? `${m.loudness.output_lufs} LUFS / ${m.loudness.output_tp_db} dBTP` : "—";
      const qaBadge = m.qa_ok
        ? `MEDIA QA checked (hard_fails=0 ·)`
        : `MEDIA QA FAIL (hard_fails=${m.hard_fails})`;
      if (statusEl) statusEl.textContent = `Мастер готов: ${(m.master_bytes / 1048576).toFixed(2)} МБ · ${lufs} · ${qaBadge}`;
      if (outEl) {
        outEl.innerHTML = `${d.master_url ? `<video src="${esc(d.master_url)}?t=${Date.now()}" controls style="width:100%;max-height:340px;border-radius:8px;"></video>` : ""}
          <div style="font-size:0.78rem;color:${m.qa_ok ? "#67e8f9" : "#f87171"};font-weight:600;">${esc(qaBadge)} · ${esc(lufs)}</div>
          <code style="font-size:0.72rem;color:var(--muted);word-break:break-all;">${esc(m.master_mp4)}</code>`;
      }
    } else {
      if (statusEl) statusEl.textContent = `Экспортировано (${d.timing_source}, актёров: ${d.actors_count}, реплик: ${d.turns_count})`;
      if (outEl) outEl.innerHTML = `<code style="font-size:0.74rem;word-break:break-all;">${esc(d.script_path)}</code><code style="font-size:0.72rem;color:var(--muted);word-break:break-all;">${esc((d.command || []).join(" "))}</code>`;
    }
  } catch (err) {
    if (statusEl) statusEl.textContent = `Ошибка сети: ${err}`;
  } finally {
    btns.forEach((b) => { if (b) b.disabled = false; });
  }
}

if ($("csDeckSel")) {
  $("csDeckSel").onchange = () => loadCinemaStageDeckDetail($("csDeckSel").value);
}
if ($("csSlideSel")) {
  $("csSlideSel").onchange = () => {
    const sid = $("csSlideSel").value;
    CS_CURRENT_SLIDE = (CS_CURRENT_DECK?.slides || []).find((s) => s && s.id === sid) || null;
    renderCsEditor();
  };
}
if ($("csReloadBtn")) {
  $("csReloadBtn").onclick = () => { loadActorCatalog(); loadCinemaStageDecks(); };
}
if ($("csAddActorBtn")) {
  $("csAddActorBtn").onclick = () => {
    if (!CS_CURRENT_SLIDE || !CS_CURRENT_SLIDE.cinema_stage) return;
    const cs = CS_CURRENT_SLIDE.cinema_stage;
    const actors = collectCsActorsFromDom();
    if (actors.length >= 3) return;
    const usedIds = new Set(actors.map((a) => a.id));
    const usedSlots = new Set(actors.map((a) => a.slot));
    const catalogActors = CS_CATALOG.actors || [];
    const nextCat = catalogActors.find((c) => !usedIds.has(c.id)) || catalogActors[0];
    if (!nextCat) return;
    const nextSlot = ["left", "right", "center"].find((s) => !usedSlots.has(s)) || "center";
    actors.push({ id: nextCat.id, label: nextCat.label || nextCat.id, slot: nextSlot, scale: nextCat.default_scale || 1.0 });
    cs.actors = actors;
    cs.props = collectCsPropsFromDom();
    cs.turns = collectCsTurnsFromDom();
    renderCsEditor();
  };
}
if ($("csAddPropBtn")) {
  $("csAddPropBtn").onclick = async () => {
    if (!CS_CURRENT_SLIDE || !CS_CURRENT_SLIDE.cinema_stage) return;
    if (!S3D_MODELS.length) await load3dModels();
    if (!S3D_MODELS.length) {
      if ($("csSaveMsg")) $("csSaveMsg").textContent = "Нет моделей в public/models3d/ — сначала сгенерируй или перетащи .glb в 3D Studio.";
      return;
    }
    const cs = CS_CURRENT_SLIDE.cinema_stage;
    const props = collectCsPropsFromDom();
    if (props.length >= 8) return;
    props.push({ id: `prop_${props.length}`, model: S3D_MODELS[0].file, x: 1.6, z: 0.4, y: 0, height: 1.0, yaw_deg: 0 });
    cs.props = props;
    cs.actors = collectCsActorsFromDom();
    cs.turns = collectCsTurnsFromDom();
    renderCsEditor();
  };
}
if ($("csAddTurnBtn")) {
  $("csAddTurnBtn").onclick = () => {
    if (!CS_CURRENT_SLIDE || !CS_CURRENT_SLIDE.cinema_stage) return;
    const cs = CS_CURRENT_SLIDE.cinema_stage;
    const turns = collectCsTurnsFromDom();
    const firstActor = (cs.actors && cs.actors[0] && cs.actors[0].id) || "nova-host";
    turns.push({ actor: firstActor, camera: "auto", emotion: "neutral", text: "New dialogue line." });
    cs.turns = turns;
    cs.actors = collectCsActorsFromDom();
    cs.props = collectCsPropsFromDom();
    renderCsEditor();
  };
}
if ($("csSaveSlideBtn")) {
  $("csSaveSlideBtn").onclick = async () => {
    const slug = $("csDeckSel")?.value || "";
    const slideId = $("csSlideSel")?.value || "";
    const msg = $("csSaveMsg");
    if (!slug || !slideId || !CS_CURRENT_SLIDE) return;
    const updatedCs = {
      ...CS_CURRENT_SLIDE.cinema_stage,
      stage: $("csStageSel")?.value || undefined,
      lighting: $("csLightingSel")?.value || "studio_3point",
      actors: collectCsActorsFromDom(),
      props: collectCsPropsFromDom(),
      turns: collectCsTurnsFromDom(),
    };
    if (!updatedCs.stage) delete updatedCs.stage;
    if (msg) msg.textContent = "Проверяю и сохраняю...";
    try {
      const r = await fetch("/api/cinema-stage/save-slide", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slug, slide_id: slideId, cinema_stage: updatedCs }),
      });
      const d = await r.json();
      if (!d.ok) {
        if (msg) msg.textContent = `Ошибка: ${d.error}`;
      } else {
        CS_CURRENT_SLIDE.cinema_stage = d.cinema_stage;
        if (msg) msg.textContent = "Сохранено (валидация пройдена).";
      }
    } catch (err) {
      if (msg) msg.textContent = `Ошибка сети: ${err}`;
    }
  };
}
if ($("csBlExportBtn")) $("csBlExportBtn").onclick = () => runCsBlenderAction("export");
if ($("csBlPreviewBtn")) $("csBlPreviewBtn").onclick = () => runCsBlenderAction("preview");
if ($("csBlMasterBtn")) $("csBlMasterBtn").onclick = () => runCsBlenderAction("master");


// ==================== INTERNET ON/OFF TOGGLE ====================
let INTERNET_STATE = { enabled: true, online: false, effective_mode: "offline_no_net", cloud_model: null };

function renderInternetButton() {
  const btn = $("internetToggleBtn");
  if (!btn) return;
  const s = INTERNET_STATE;
  if (!s.enabled) {
    btn.textContent = "Интернет: OFF (локально)";
    btn.style.borderColor = "rgba(248,113,113,0.55)";
    btn.style.color = "#f87171";
    btn.style.background = "rgba(248,113,113,0.08)";
  } else if (s.effective_mode === "online") {
    btn.textContent = `Интернет: ON · ${s.cloud_model || "онлайн"}`;
    btn.style.borderColor = "rgba(0,212,184,0.65)";
    btn.style.color = "#00d4b8";
    btn.style.background = "rgba(0,212,184,0.12)";
  } else if (s.online) {
    btn.textContent = "Интернет: ON (онлайн)";
    btn.style.borderColor = "rgba(0,212,184,0.55)";
    btn.style.color = "#00d4b8";
    btn.style.background = "rgba(0,212,184,0.08)";
  } else {
    btn.textContent = "Интернет: ON (нет сети → офлайн)";
    btn.style.borderColor = "rgba(251,191,36,0.6)";
    btn.style.color = "#fbbf24";
    btn.style.background = "rgba(251,191,36,0.1)";
  }
  if ($("studioWhereLine")) {
    $("studioWhereLine").textContent = !s.enabled
      ? "Где считать: этот компьютер, без интернета"
      : s.online
        ? "Где считать: интернет включён"
        : "Где считать: интернет включён, но сети сейчас нет";
  }
  const badge = $("aiStudioModelBadge");
  if (badge) {
    if (s.enabled && s.effective_mode === "online") {
      badge.textContent = `Онлайн · ${s.cloud_model || "cloud"}`;
    } else {
      const loc = ($("aiStudioModelSel") && $("aiStudioModelSel").value) || "qwen2.5:7b";
      badge.textContent = s.enabled && !s.online ? `Офлайн (нет сети) · ${loc}` : `Офлайн · ${loc}`;
    }
  }
  try { syncImgStudioNetPill(); } catch (_) { /* Image Studio optional */ }
}

function applyInternetState(state) {
  if (!state || state.ok === false) return;
  INTERNET_STATE = state;
  renderInternetButton();
}
window.applyInternetState = applyInternetState;

async function refreshInternetState(force) {
  try {
    const r = await fetch(force ? "/api/internet?force=1" : "/api/internet");
    const d = await r.json();
    applyInternetState(d);
  } catch (_) {}
}
window.refreshInternetState = refreshInternetState;

$("internetToggleBtn").onclick = async () => {
  const next = !INTERNET_STATE.enabled;
  $("internetToggleBtn").disabled = true;
  try {
    const r = await fetch("/api/internet", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: next }),
    });
    const d = await r.json();
    if (d && d.ok) {
      applyInternetState(d);
      if (window.dupPower && window.dupPower.refresh) await window.dupPower.refresh(true);
    }
  } finally {
    $("internetToggleBtn").disabled = false;
  }
};

async function runBatchFactoryUi(dryRun) {
  const slug = ($("bfSlugInp")?.value || $("csDeckSel")?.value || "").trim();
  const statusEl = $("bfStatus");
  const outEl = $("bfOut");
  if (!slug) {
    if (statusEl) statusEl.textContent = "Укажи slug деки (напр. radar-pro или cinema-stage-demo).";
    return;
  }
  const langs = [];
  if ($("bfLangRu")?.checked) langs.push("ru");
  if ($("bfLangEn")?.checked) langs.push("en");
  if (statusEl) statusEl.textContent = dryRun ? `Планирую пакет для ${slug}...` : `Собираю Batch-пакет для ${slug}...`;
  try {
    const r = await fetch("/api/batch-factory", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        slug,
        langs: langs.length ? langs : undefined,
        include_short: !!$("bfShort")?.checked,
        include_otio: !!$("bfOtio")?.checked,
        include_thumbnails: !!$("bfCovers")?.checked,
        dry_run: !!dryRun,
      }),
    });
    const d = await r.json();
    if (!d.ok) {
      if (statusEl) statusEl.textContent = `Ошибка: ${d.error || r.status}`;
      return;
    }
    if (statusEl) {
      statusEl.textContent = d.dry_run
        ? `План готов (${(d.variants || []).length} яз.) → ${d.manifest_path}`
        : `Готово: записано ${d.artifacts_count} артефакт(ов) с SHA-256 → ${d.manifest_path}`;
    }
    if (outEl) {
      outEl.style.display = "block";
      outEl.textContent = JSON.stringify(d, null, 2);
    }
  } catch (err) {
    if (statusEl) statusEl.textContent = `Ошибка сети: ${err}`;
  }
}
if ($("bfPlanBtn")) $("bfPlanBtn").onclick = () => runBatchFactoryUi(true);
if ($("bfRunBtn")) $("bfRunBtn").onclick = () => runBatchFactoryUi(false);

async function loadStudioStatus() {
  try {
    const r = await fetch("/api/studio/status");
    const d = await r.json();
    if (!d.ok) return;
    if ($("stVerPill") && d.version) $("stVerPill").textContent = `v${d.version}`;
    if ($("stQaPill") && d.qa_ceilings) {
      $("stQaPill").className = "pill checked";
      $("stQaPill").textContent = `QA ceilings ${d.qa_ceilings.standard_mbps}M / ${d.qa_ceilings.high_mbps}M HQ`;
      $("stQaPill").title = "Bitrate ceilings for Media QA —";
    }
    const reEl = $("stEsrganPill");
    if (reEl && d.realesrgan) {
      reEl.textContent = d.realesrgan.available ? "Real-ESRGAN: ON" : "Upscale: Lanczos";
      reEl.className = d.realesrgan.available ? "pill checked" : "pill run";
      reEl.title = d.realesrgan.binary || d.realesrgan.reason || "";
    }
    const blEl = $("stBlenderPill");
    if (blEl && d.blender) {
      blEl.textContent = d.blender.available ? `Blender: ${d.blender.version || "ON"}` : "Blender: OFF";
      blEl.className = d.blender.available ? "pill checked" : "pill";
    }
    const cfEl = $("stComfyPill");
    if (cfEl && d.comfyui) {
      cfEl.textContent = d.comfyui.available ? "ComfyUI: ON" : "ComfyUI: OFF";
      cfEl.className = d.comfyui.available ? "pill checked" : "pill";
      cfEl.title = d.comfyui.url || d.comfyui.reason || "";
    }
    const whEl = $("stWhisperPill");
    if (whEl && d.faster_whisper) {
      whEl.textContent = d.faster_whisper.available ? "Whisper: ON" : "Whisper: OFF";
      whEl.className = d.faster_whisper.available ? "pill checked" : "pill";
      whEl.title = d.faster_whisper.reason || "";
    }
  } catch (_) {}
}

function applyQaSafeZoneClass() {
  const mode = $("qaSafeZoneSel")?.value || "off";
  const cls = mode === "yt" ? "safe-zone-overlay sz-yt" : (mode === "tiktok" ? "safe-zone-overlay sz-tiktok" : "safe-zone-overlay");
  document.querySelectorAll("#qaFramesGrid .safe-zone-overlay").forEach((el) => { el.className = cls; });
}

async function loadQaVideos() {
  const sel = $("qaVideoSel");
  if (!sel) return;
  try {
    const r = await fetch("/api/qa/videos");
    const d = await r.json();
    const list = d.videos || [];
    if (!list.length) {
      sel.innerHTML = `<option value="">Нет готовых MP4 в out/</option>`;
      return;
    }
    const prev = sel.value;
    sel.innerHTML = list.map((v) => `<option value="${esc(v)}">${esc(v)}.mp4</option>`).join("");
    if (CURRENT_SLUG && list.includes(CURRENT_SLUG)) sel.value = CURRENT_SLUG;
    else if (prev && list.includes(prev)) sel.value = prev;
    const cmp = $("qaCompareSel");
    if (cmp) {
      const prevCmp = cmp.value;
      cmp.innerHTML = list.map((v) => `<option value="${esc(v)}">${esc(v)}.mp4</option>`).join("");
      if (prevCmp && list.includes(prevCmp)) cmp.value = prevCmp;
      else if (list.length > 1) cmp.value = list.find((v) => v !== sel.value) || list[0];
    }
  } catch (_) {}
}

function syncSlideSelectors(deck) {
  const slides = (deck && Array.isArray(deck.slides)) ? deck.slides : [];
  const html = slides.map((s, idx) => `<option value="${esc(s.id)}">#${idx + 1} · ${esc(s.id)} (${esc(s.type)})</option>`).join("")
    || `<option value="">Нет слайдов</option>`;
  ["mhSlideSel", "phSlideSel", "brSlideSel"].forEach((id) => {
    const el = $(id);
    if (!el) return;
    const prev = el.value;
    el.innerHTML = html;
    if (prev && slides.some((s) => s.id === prev)) el.value = prev;
  });
}

async function compareQaBeforeAfter() {
  const before = ($("qaVideoSel")?.value || "").trim();
  const after = ($("qaCompareSel")?.value || "").trim();
  const sec = Number($("qaCompareSec")?.value || 3.0);
  const box = $("qaCompareBox");
  if (!box) return;
  if (!before || !after) {
    box.innerHTML = `<div style="font-size:0.77rem;color:var(--muted);">Нужны два MP4 для сравнения.</div>`;
    return;
  }
  box.innerHTML = `<div style="font-size:0.77rem;color:var(--muted);">Извлекаю полноразмерные кадры и считаю резкость...</div>`;
  try {
    const r = await fetch(`/api/qa/compare?before=${encodeURIComponent(before)}&after=${encodeURIComponent(after)}&sec=${encodeURIComponent(sec)}`);
    const d = await r.json();
    if (!d.ok) {
      box.innerHTML = `<div style="font-size:0.77rem;color:var(--err);">Ошибка: ${esc(d.error || r.status)}</div>`;
      return;
    }
    const sign = d.sharpness_delta_pct >= 0 ? "+" : "";
    box.innerHTML = `
      <div class="row" style="gap:8px;margin-bottom:6px;flex-wrap:wrap;font-size:0.76rem;">
        <span class="pill">До: ${esc(before)} (${d.before.size_mb} МБ · резкость ${d.before.sharpness})</span>
        <span class="pill ok">После: ${esc(after)} (${d.after.size_mb} МБ · резкость ${d.after.sharpness})</span>
        <span class="pill ${d.sharpness_delta_pct >= 0 ? "ok" : "warn"}">Δ резкости: ${sign}${d.sharpness_delta_pct}%</span>
      </div>
      <div style="position:relative;max-width:720px;overflow:hidden;border:1px solid var(--line);border-radius:8px;user-select:none;">
        <img src="${esc(d.before.url)}?t=${Date.now()}" alt="Before" style="display:block;width:100%;height:auto;"/>
        <img id="qaCmpAfterImg" src="${esc(d.after.url)}?t=${Date.now()}" alt="After" style="position:absolute;inset:0;width:100%;height:100%;object-fit:cover;clip-path:inset(0 0 0 50%);"/>
        <input id="qaCmpSlider" type="range" min="0" max="100" value="50" style="position:relative;display:block;width:100%;margin:4px 0 2px;"/>
      </div>`;
    const slider = $("qaCmpSlider");
    const afterImg = $("qaCmpAfterImg");
    if (slider && afterImg) {
      slider.oninput = () => { afterImg.style.clipPath = `inset(0 0 0 ${slider.value}%)`; };
    }
  } catch (err) {
    box.innerHTML = `<div style="font-size:0.77rem;color:var(--err);">Ошибка сети: ${esc(err.message || err)}</div>`;
  }
}

async function renderQaPins(slug) {
  const box = $("qaPinsBox");
  if (!box) return;
  if (!slug) {
    box.textContent = "Выбери видео и сними кадры QA.";
    return;
  }
  try {
    const r = await fetch(`/api/qa/contact-sheet?slug=${encodeURIComponent(slug)}`);
    const d = await r.json();
    if (!d.ok) {
      box.innerHTML = `<span style="color:var(--err);">${esc(d.error || r.status)}</span>`;
      return;
    }
    const pins = d.pins || [];
    if (!pins.length) {
      box.textContent = `Нет pins для ${slug}. Открой кадр → Pin frame.`;
      return;
    }
    box.innerHTML = `<div class="qa-flags-list">${pins.map((p) => (
      `<div class="qa-flag-row"><span class="pill">${esc(p.severity || "info")}</span>`
      + `<span>@${Number(p.sec).toFixed(2)}s</span>`
      + `<span>${esc(p.note || "")}</span>`
      + (p.frame_file ? `<span style="color:var(--muted);">${esc(p.frame_file)}</span>` : "")
      + `</div>`
    )).join("")}</div>`;
  } catch (err) {
    box.innerHTML = `<span style="color:var(--err);">Ошибка сети: ${esc(err.message || err)}</span>`;
  }
}

async function ensureContactSheet(slug) {
  if (!slug) return null;
  try {
    const r = await fetch("/api/qa/contact-sheet/init", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slug, limit: 8 }),
    });
    return await r.json();
  } catch (err) {
    return { ok: false, error: String(err) };
  }
}

async function loadQaFrames() {
  const slug = ($("qaVideoSel")?.value || $("deckSelect")?.value || "").trim();
  const meta = $("qaFramesMeta");
  const grid = $("qaFramesGrid");
  const flagsBox = $("qaFlagsBox");
  if (!slug) {
    if (meta) meta.textContent = "Сначала выбери видео в списке.";
    return;
  }
  if (meta) meta.textContent = `Извлекаю кадры и проверяю дефекты out/${slug}.mp4 (это может занять до минуты)...`;
  try {
    const [rf, rFlags] = await Promise.all([
      fetch(`/api/qa/frames?slug=${encodeURIComponent(slug)}&limit=8`),
      fetch(`/api/qa/flags?slug=${encodeURIComponent(slug)}`),
    ]);
    const d = await rf.json();
    const fl = await rFlags.json();
    if (!d.ok) {
      if (meta) meta.textContent = `Не удалось снять кадры: ${d.error || rf.status}`;
      if (grid) grid.innerHTML = "";
      if (flagsBox) flagsBox.innerHTML = "";
      return;
    }
    if (meta) meta.textContent = `${d.slug}.mp4 · ${d.width}x${d.height} · ${d.duration}s · ${(d.frames || []).length} кадров`;

    const flags = (fl.ok && fl.flags) ? fl.flags : [];
    if (flagsBox) {
      if (!fl.ok) {
        flagsBox.innerHTML = `<div class="qa-flag-row">Автопроверка недоступна: ${esc(fl.error || rFlags.status)}</div>`;
      } else {
        const head = fl.verdict === "PASS"
          ? `<div class="qa-flag-row ok"><b>PASS</b> · автопроверка: чёрных провалов и зависаний не найдено · ${fl.duration}s${fl.cached ? " · из кэша" : ""}</div>`
          : `<div class="qa-flag-row"><b>FAIL</b> · найдено дефектов: ${flags.length}${fl.cached ? " · из кэша" : ""}</div>`;
        const rows = flags.map((f) => `<div class="qa-flag-row"><span class="pill err">${esc(f.kind)}</span><span>${Number(f.start).toFixed(2)}s – ${Number(f.end).toFixed(2)}s</span><span style="color:var(--muted);">${esc(f.message)}</span></div>`).join("");
        flagsBox.innerHTML = `<div class="qa-flags-list">${head}${rows}</div>`;
      }
    }

    if (grid) {
      grid.dataset.slug = d.slug;
      grid.innerHTML = (d.frames || []).map((f) => {
        const hit = flags.filter((x) => Number(x.start) <= f.sec && f.sec <= Number(x.end));
        const cls = hit.length ? "qa-frame-box flagged" : "qa-frame-box";
        const badge = hit.length ? `<span class="qa-flag-badge">${esc(hit[0].kind)}</span>` : "";
        const msg = hit.map((x) => x.message).join("; ");
        const file = f.file || "";
        return `<div class="${cls}" data-sec="${Number(f.sec)}" data-file="${esc(file)}" data-msg="${esc(msg)}" title="Открыть в полном разрешении + pin"><span class="qa-frame-ts">${Number(f.sec).toFixed(1)}s</span>${badge}<div class="safe-zone-overlay"></div><img src="${esc(f.url)}" alt="QA frame ${f.index}" draggable="false"/></div>`;
      }).join("");
      applyQaSafeZoneClass();
    }
    await ensureContactSheet(d.slug);
    await renderQaPins(d.slug);
  } catch (err) {
    if (meta) meta.textContent = `Ошибка сети: ${err}`;
  }
}

async function openQaLightbox(slug, sec, msg, frameFile) {
  const box = $("qaLightbox");
  const img = $("qaLbImg");
  const title = $("qaLbTitle");
  const flagsEl = $("qaLbFlags");
  if (!box || !img) return;
  box.hidden = false;
  box.dataset.slug = slug || "";
  box.dataset.sec = String(sec);
  box.dataset.frameFile = frameFile || "";
  if ($("qaLbPinNote")) $("qaLbPinNote").value = "";
  if ($("qaLbPinMsg")) $("qaLbPinMsg").textContent = "";
  if (title) title.textContent = `${slug} · ${Number(sec).toFixed(2)}s`;
  if (flagsEl) flagsEl.textContent = msg ? `Дефект: ${msg}` : "Дефектов в этом кадре нет.";
  img.removeAttribute("src");
  img.alt = "Загрузка кадра в полном разрешении...";
  try {
    const r = await fetch(`/api/qa/frame-full?slug=${encodeURIComponent(slug)}&sec=${encodeURIComponent(sec)}`);
    const d = await r.json();
    if (!d.ok) {
      if (flagsEl) flagsEl.textContent = `Не удалось открыть кадр: ${d.error || r.status}`;
      return;
    }
    img.src = `${d.url}?t=${Date.now()}`;
    img.alt = `Кадр ${d.sec}s, ${d.width}x${d.height}`;
    if (title) title.textContent = `${slug} · ${d.sec.toFixed(2)}s · ${d.width}x${d.height}`;
    box.dataset.sec = String(d.sec);
  } catch (err) {
    if (flagsEl) flagsEl.textContent = `Ошибка сети: ${err}`;
  }
}

function closeQaLightbox() {
  const box = $("qaLightbox");
  if (box) box.hidden = true;
}

if ($("qaFramesGrid")) {
  $("qaFramesGrid").addEventListener("click", (ev) => {
    const box = ev.target.closest(".qa-frame-box");
    if (!box) return;
    const slug = $("qaFramesGrid").dataset.slug || "";
    openQaLightbox(slug, Number(box.dataset.sec), box.dataset.msg || "", box.dataset.file || "");
  });
  $("qaFramesGrid").addEventListener("dragstart", (ev) => ev.preventDefault());
}
if ($("qaLbClose")) $("qaLbClose").onclick = () => closeQaLightbox();
if ($("qaLightbox")) $("qaLightbox").addEventListener("click", (ev) => {
  if (ev.target.id === "qaLightbox") closeQaLightbox();
});
document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape") closeQaLightbox();
});

if ($("qaLbPinBtn") && !$("qaLbPinBtn").dataset.bound) {
  $("qaLbPinBtn").dataset.bound = "1";
  $("qaLbPinBtn").onclick = async () => {
    const lb = $("qaLightbox");
    const msg = $("qaLbPinMsg");
    const slug = (lb && lb.dataset.slug) || ($("qaFramesGrid") && $("qaFramesGrid").dataset.slug) || "";
    const sec = Number((lb && lb.dataset.sec) || 0);
    const note = ($("qaLbPinNote") && $("qaLbPinNote").value || "").trim();
    const severity = ($("qaLbPinSev") && $("qaLbPinSev").value) || "info";
    const frame_file = (lb && lb.dataset.frameFile) || undefined;
    if (!slug) { if (msg) msg.textContent = "нет slug"; return; }
    if (!note) { if (msg) msg.textContent = "нужна заметка"; return; }
    if (msg) msg.textContent = "pin…";
    try {
      await ensureContactSheet(slug);
      const r = await fetch("/api/qa/contact-sheet/pin", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ slug, sec, note, severity, frame_file }),
      });
      const d = await r.json();
      if (!d.ok) {
        if (msg) msg.textContent = d.error || String(r.status);
        return;
      }
      if (msg) msg.textContent = `pinned (${d.pin_count || "?"} total)`;
      if ($("qaLbPinNote")) $("qaLbPinNote").value = "";
      await renderQaPins(slug);
    } catch (err) {
      if (msg) msg.textContent = String(err.message || err);
    }
  };
}

if ($("qaPinsReloadBtn")) {
  $("qaPinsReloadBtn").onclick = () => {
    const slug = ($("qaFramesGrid") && $("qaFramesGrid").dataset.slug)
      || ($("qaVideoSel") && $("qaVideoSel").value)
      || "";
    renderQaPins(slug);
  };
}

if ($("qaExtractBtn")) $("qaExtractBtn").onclick = () => loadQaFrames();
if ($("qaSafeZoneSel")) $("qaSafeZoneSel").onchange = () => applyQaSafeZoneClass();
if ($("qaCompareBtn")) $("qaCompareBtn").onclick = () => compareQaBeforeAfter();

async function searchMediaHub() {
  const q = ($("mhQuery")?.value || "").trim();
  const src = $("mhSource")?.value || "wikimedia";
  const kind = $("mhKind")?.value || "image";
  const status = $("mhStatus");
  const grid = $("mhResults");
  if (!q) {
    if (status) status.textContent = "Введи поисковый запрос (на английском точнее).";
    return;
  }
  if (status) status.textContent = `Ищу в ${src} (${kind})...`;
  try {
    const r = await fetch(`/api/media/hub?q=${encodeURIComponent(q)}&source=${encodeURIComponent(src)}&kind=${encodeURIComponent(kind)}&limit=8`);
    const d = await r.json();
    if (!d.ok) {
      if (status) status.textContent = `Ошибка поиска: ${d.error || r.status}`;
      if (grid) grid.innerHTML = "";
      return;
    }
    const items = d.items || [];
    if (status) status.textContent = `Найдено: ${items.length} (${src})`;
    if (grid) {
      grid.innerHTML = items.map((it, idx) => {
        const thumb = it.thumb_url || it.asset_url || "";
        const url = it.source_url || it.page_url || it.asset_url || "";
        const assetUrl = it.asset_url || "";
        const lic = it.license || "open";
        const dim = (it.width && it.height) ? `${it.width}x${it.height}` : "";
        return `<div class="media-card">${thumb ? `<img src="${esc(thumb)}" alt=""/>` : ""}<b>${esc((it.title || "").slice(0, 60))}</b><div class="row" style="gap:5px;"><span class="pill ok">${esc(lic)}</span>${dim ? `<span class="pill">${esc(dim)}</span>` : ""}</div><div class="row" style="gap:5px;flex-wrap:wrap;">${assetUrl ? `<button class="btn sm primary" data-mh-idx="${idx}">Вставить в слайд</button>` : ""}${url ? `<a class="btn sm" href="${esc(url)}" target="_blank" rel="noopener">Источник</a>` : ""}</div></div>`;
      }).join("");
      grid.querySelectorAll("button[data-mh-idx]").forEach((btn) => {
        btn.onclick = async () => {
          const item = items[Number(btn.getAttribute("data-mh-idx"))];
          const slug = (CURRENT_SLUG || $("deckSelect")?.value || "").trim();
          const slideId = ($("mhSlideSel")?.value || "").trim();
          if (!slug || !slideId) {
            if (status) status.textContent = "Сначала выбери деку и целевой слайд.";
            return;
          }
          btn.disabled = true;
          btn.textContent = "Вставляю...";
          try {
            const ir = await fetch("/api/media/insert-slide", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                slug,
                slide_id: slideId,
                asset_url: item.asset_url || "",
                kind: item.kind || kind,
                title: item.title || "",
                creator: item.creator || "",
                license: item.license || "",
                source: item.source || src,
                page_url: item.source_url || item.page_url || "",
              }),
            });
            const idata = await ir.json();
            btn.textContent = idata.ok ? "Вставлено" : "Ошибка";
            if (status) {
              status.textContent = idata.ok
                ? `Слайд ${idata.slide_id} → ${idata.attached_field} = ${idata.public_path}${idata.credit_line ? ` · титры: ${idata.credit_line}` : ""}`
                : `Ошибка вставки: ${idata.error || ir.status}`;
            }
            if (idata.ok) loadDeck(slug);
          } catch (e) {
            btn.textContent = "Ошибка";
            if (status) status.textContent = `Ошибка сети: ${e.message || e}`;
          } finally {
            btn.disabled = false;
          }
        };
      });
    }
  } catch (err) {
    if (status) status.textContent = `Ошибка сети: ${err}`;
  }
}
if ($("mhSearchBtn")) $("mhSearchBtn").onclick = () => searchMediaHub();

async function refreshMediaCatalogStatus(targetId) {
  const box = $(targetId || "mcStatus");
  const offline = !!(INTERNET_STATE && (INTERNET_STATE.effective_mode || "").startsWith("offline"));
  const brOff = !!($("brOfflineOnly") && $("brOfflineOnly").checked);
  const useOffline = brOff || offline;
  if (box) box.textContent = "Загружаю /api/media/catalog…";
  try {
    const r = await fetch(`/api/media/catalog?offline_only=${useOffline ? "1" : "0"}`);
    const d = await r.json();
    if (!d.ok) {
      if (box) box.textContent = `Catalog error: ${d.error || r.status}`;
      return;
    }
    const rows = (d.providers || []).map((p) => {
      const avail = p.available ? "OK" : "off";
      const keyed = p.keyed ? "key" : (p.offline ? "offline" : "no-key");
      const extra = p.downloaded != null ? ` · pack ${p.downloaded}/${p.entries || 0}` : "";
      return `${p.provider}: ${avail} (${keyed})${extra}`;
    });
    const text = `offline_only=${!!d.offline_only} · ${rows.join(" · ")} · ${d.honesty || ""}`;
    if (box) box.textContent = text;
    if ($("helpCatalogBox") && targetId !== "helpCatalogBox") {
      $("helpCatalogBox").textContent = text;
    }
    if (targetId === "helpCatalogBox" && $("mcStatus")) $("mcStatus").textContent = text;
  } catch (err) {
    if (box) box.textContent = `Catalog network error: ${err.message || err}`;
  }
}

async function searchBrollHub() {
  const q = ($("brQuery")?.value || "").trim();
  const provider = ($("brProvider")?.value || "pexels").trim();
  const offline_only = !!($("brOfflineOnly") && $("brOfflineOnly").checked);
  const status = $("mcStatus");
  const grid = $("brResults");
  if (q.length < 2) {
    if (status) status.textContent = "B-roll: query ≥ 2 символов.";
    return;
  }
  if (status) status.textContent = `B-roll search ${provider}…`;
  try {
    const r = await fetch("/api/broll/search", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ query: q, provider, offline_only, limit: 6, aspect: "16:9" }),
    });
    const d = await r.json();
    if (!d.ok) {
      if (status) status.textContent = `B-roll отказ: ${d.error || r.status}`;
      if (grid) grid.innerHTML = "";
      return;
    }
    const items = d.items || [];
    if (status) status.textContent = `B-roll: ${items.length} · ${provider}${offline_only ? " · Privacy Lock" : ""}`;
    if (grid) {
      grid.innerHTML = items.map((it, idx) => {
        const thumb = it.thumb_url || it.preview_url || it.url || "";
        const title = (it.title || it.id || provider).toString().slice(0, 72);
        const url = it.page_url || it.source_url || it.url || it.download_url || "";
        const localPath = it.file || it.local_path || "";
        const assetUrl = it.asset_url || it.download_url || it.url || "";
        const canInsert = !!(localPath || assetUrl);
        const link = url
          ? `<a class="btn sm" href="${esc(url)}" target="_blank" rel="noopener">Источник</a>`
          : (localPath ? `<span class="pill ok">${esc(localPath)}</span>` : "<span class=\"pill\">n/a</span>");
        return `<div class="media-card">${thumb ? `<img src="${esc(thumb)}" alt=""/>` : ""}<b>${esc(title)}</b><div class="row" style="gap:5px;"><span class="pill">${esc(it.provider || provider)}</span>${it.license ? `<span class="pill ok">${esc(it.license)}</span>` : ""}</div><div class="row" style="gap:5px;flex-wrap:wrap;">${canInsert ? `<button class="btn sm primary" data-br-idx="${idx}">Вставить в слайд</button>` : ""}${link}</div></div>`;
      }).join("") || "<div style=\"font-size:0.76rem;color:var(--muted);\">Пусто</div>";
      grid.querySelectorAll("button[data-br-idx]").forEach((btn) => {
        btn.onclick = async () => {
          const item = items[Number(btn.getAttribute("data-br-idx"))];
          const slug = (CURRENT_SLUG || $("deckSelect")?.value || "").trim();
          const slideId = ($("brSlideSel")?.value || $("mhSlideSel")?.value || "").trim();
          if (!slug || !slideId) {
            if (status) status.textContent = "Сначала выбери деку и целевой слайд (B-roll / Media Hub).";
            return;
          }
          btn.disabled = true;
          btn.textContent = "Вставляю...";
          try {
            const ir = await fetch("/api/media/insert-slide", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                slug,
                slide_id: slideId,
                asset_url: item.asset_url || item.download_url || item.url || "",
                local_path: item.file || item.local_path || "",
                kind: item.kind || "video",
                title: item.title || "",
                creator: item.creator || item.author || "",
                license: item.license || "",
                source: item.provider || item.source || provider,
                page_url: item.page_url || item.source_url || "",
              }),
            });
            const idata = await ir.json();
            btn.textContent = idata.ok ? "Вставлено" : "Ошибка";
            if (status) {
              status.textContent = idata.ok
                ? `B-roll → слайд ${idata.slide_id} · ${idata.attached_field}=${idata.public_path}${idata.credit_line ? ` · ${idata.credit_line}` : ""}`
                : `Ошибка вставки: ${idata.error || ir.status}`;
            }
            if (idata.ok) loadDeck(slug);
          } catch (e) {
            btn.textContent = "Ошибка";
            if (status) status.textContent = `Ошибка сети: ${e.message || e}`;
          } finally {
            btn.disabled = false;
          }
        };
      });
    }
  } catch (err) {
    if (status) status.textContent = `B-roll network: ${err.message || err}`;
  }
}

if ($("mcRefreshBtn")) $("mcRefreshBtn").onclick = () => refreshMediaCatalogStatus("mcStatus");
if ($("brSearchBtn")) $("brSearchBtn").onclick = () => searchBrollHub();
if (typeof loadBrandKitsSelect === "function") loadBrandKitsSelect();
if ($("helpRefreshCatalogBtn")) $("helpRefreshCatalogBtn").onclick = () => refreshMediaCatalogStatus("helpCatalogBox");
function helpMsg(text) {
  if ($("helpActionMsg")) $("helpActionMsg").textContent = text || "";
}

if ($("helpOpenWizardBtn")) {
  $("helpOpenWizardBtn").onclick = () => {
    setStudioMode("simple");
    helpMsg("Открыт простой мастер: тема → раскадровка → MP4.");
  };
}
if ($("helpOpenDemoBtn")) {
  $("helpOpenDemoBtn").onclick = async () => {
    const demo = "studio-universal-demo-v2";
    try {
      const sel = $("deckSelect");
      if (sel) {
        const has = Array.from(sel.options || []).some((o) => o.value === demo || (o.value || "").includes(demo));
        if (has) {
          sel.value = Array.from(sel.options).find((o) => o.value === demo || (o.value || "").includes(demo)).value;
        } else {
          sel.value = demo;
        }
      }
      rememberCurrentSlug((sel && sel.value) || demo);
      if (typeof loadDeck === "function") loadDeck(CURRENT_SLUG);
      document.querySelector('[data-tab="edit"]').click();
      helpMsg(`Demo открыт: ${CURRENT_SLUG}. Дальше — Deck Doctor, затем сборка.`);
    } catch (err) {
      helpMsg(`Не удалось открыть demo: ${err.message || err}`);
    }
  };
}
if ($("helpDoctorBtn")) {
  $("helpDoctorBtn").onclick = async () => {
    if (!CURRENT_SLUG) {
      helpMsg("Сначала «Открыть demo».");
      return;
    }
    document.querySelector('[data-tab="edit"]').click();
    if ($("doctorDeckBtn")) $("doctorDeckBtn").click();
    else helpMsg("Deck Doctor кнопка недоступна — открой вкладку Редактор.");
  };
}
if ($("helpRenderBtn")) {
  $("helpRenderBtn").onclick = async () => {
    if (!CURRENT_SLUG) {
      helpMsg("Сначала «Открыть demo».");
      return;
    }
    document.querySelector('[data-tab="edit"]').click();
    if ($("sbMasterBtn") && !$("sbMasterBtn").disabled) {
      $("sbMasterBtn").click();
      helpMsg(`Сборка MP4 запущена для ${CURRENT_SLUG}. Ход работы виден в верхней полосе и во вкладке 04.`);
    } else if ($("sbMasterBtn")) {
      helpMsg("Мастер MP4 пока нельзя собрать: сначала нужен черновик и одобренная раскадровка этой колоды.");
    } else {
      helpMsg("Кнопка мастер-сборки недоступна — открой редактор / storyboard.");
    }
  };
}
document.querySelector('[data-tab="help"]')?.addEventListener("click", () => {
  refreshMediaCatalogStatus("helpCatalogBox");
});

document.querySelectorAll("[data-help-goto]").forEach((btn) => {
  btn.addEventListener("click", () => {
    const tab = btn.getAttribute("data-help-goto");
    if (!tab) return;
    const nav = document.querySelector(`[data-tab="${tab}"]`);
    if (nav) nav.click();
  });
});

let LAST_REAL_MEDIA_SCENES = [];
async function runRealMediaHub() {
  const status = $("rmStatus");
  const grid = $("rmResults");
  const slug = (CURRENT_SLUG || $("deckSelect")?.value || "").trim();
  if (!slug) {
    if (status) status.textContent = "Сначала выбери / загрузи деку.";
    return;
  }
  if (status) status.textContent = "Real-Media: поиск + LLM rank + download...";
  try {
    const r = await fetch("/api/real-media/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        slug,
        source: "all",
        count: 24,
        consensus: !!( $("rmConsensusCheck") && $("rmConsensusCheck").checked ),
      }),
    });
    const d = await r.json();
    if (!d.ok) {
      if (status) status.textContent = `Ошибка: ${d.error || r.status}`;
      if (grid) grid.innerHTML = "";
      return;
    }
    LAST_REAL_MEDIA_SCENES = d.scenes || [];
    if (status) status.textContent = `OK wired=${(d.wired || []).join(",")}`;
    if (grid) {
      grid.innerHTML = LAST_REAL_MEDIA_SCENES.map((sc) => {
        const alts = [ { file: sc.file, title: sc.title, source: sc.source }, ...(sc.alternates || []) ];
        const buttons = alts.map((a, i) =>
          `<button class="btn sm ${i === 0 ? "primary" : ""}" data-rm-sid="${esc(sc.id)}" data-rm-alt="${i}">${i === 0 ? "Основной" : "Альт " + i}: ${esc((a.title || a.file || "").slice(0, 40))}</button>`
        ).join("");
        return `<div class="media-card"><b>${esc(sc.id)}</b><div style="font-size:0.75rem;color:var(--muted);">${esc(sc.reason || "")}</div><div class="row" style="gap:5px;flex-wrap:wrap;margin-top:6px;">${buttons}</div></div>`;
      }).join("");
      grid.querySelectorAll("button[data-rm-sid]").forEach((btn) => {
        btn.onclick = async () => {
          const slideId = btn.getAttribute("data-rm-sid");
          const altIndex = Number(btn.getAttribute("data-rm-alt") || 0);
          btn.disabled = true;
          try {
            const or = await fetch("/api/real-media/override", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ slug, slide_id: slideId, alt_index: altIndex, scenes: LAST_REAL_MEDIA_SCENES }),
            });
            const od = await or.json();
            if (status) status.textContent = od.ok ? `Override ${slideId} → ${od.file}` : `Override error: ${od.error}`;
            if (od.ok) loadDeck(slug);
          } catch (e) {
            if (status) status.textContent = `Override network error: ${e.message || e}`;
          } finally {
            btn.disabled = false;
          }
        };
      });
    }
    loadDeck(slug);
  } catch (err) {
    if (status) status.textContent = `Ошибка сети: ${err}`;
  }
}
if ($("rmRunBtn")) $("rmRunBtn").onclick = () => runRealMediaHub();

async function searchPolyHaven() {
  const q = ($("phQuery")?.value || "").trim();
  const kind = $("phKind")?.value || "hdris";
  const status = $("phStatus");
  const grid = $("phResults");
  if (status) status.textContent = `Ищу в Poly Haven (${kind})...`;
  try {
    const r = await fetch(`/api/polyhaven/search?q=${encodeURIComponent(q)}&kind=${encodeURIComponent(kind)}&limit=8`);
    const d = await r.json();
    if (!d.ok) {
      if (status) status.textContent = `Ошибка Poly Haven: ${d.error || r.status}`;
      return;
    }
    const items = d.items || [];
    if (status) status.textContent = `Найдено CC0 ассетов: ${items.length} · локально скачано: ${(d.local || []).length}`;
    if (grid) {
      grid.innerHTML = items.map((it) => (
        `<div class="media-card"><img src="${esc(it.thumb_url || "")}" alt=""/><b>${esc(it.name || it.id)}</b><div class="row" style="gap:5px;flex-wrap:wrap;"><span class="pill ok">CC0</span><button class="btn sm" data-ph-id="${esc(it.id)}" data-ph-kind="${esc(it.kind)}">Скачать 1k</button><button class="btn sm primary" data-ph-insert-id="${esc(it.id)}" data-ph-insert-kind="${esc(it.kind)}" data-ph-name="${esc(it.name || it.id)}">Вставить в слайд</button></div></div>`
      )).join("");
      grid.querySelectorAll("button[data-ph-id]").forEach((btn) => {
        btn.onclick = async () => {
          const aid = btn.getAttribute("data-ph-id");
          const akind = btn.getAttribute("data-ph-kind") || "hdris";
          btn.disabled = true;
          btn.textContent = "Качаю...";
          try {
            const fr = await fetch("/api/polyhaven/fetch", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ id: aid, kind: akind, resolution: "1k" }),
            });
            const fd = await fr.json();
            btn.textContent = fd.ok ? "Готово" : "Ошибка";
            if (status) status.textContent = fd.ok ? `Скачано → ${fd.file} (${fd.license})` : `Ошибка: ${fd.error}`;
          } catch (e) {
            btn.textContent = "Ошибка";
            if (status) status.textContent = `Ошибка сети: ${e}`;
          } finally {
            btn.disabled = false;
          }
        };
      });
      grid.querySelectorAll("button[data-ph-insert-id]").forEach((btn) => {
        btn.onclick = async () => {
          const aid = btn.getAttribute("data-ph-insert-id");
          const akind = btn.getAttribute("data-ph-insert-kind") || "hdris";
          const aname = btn.getAttribute("data-ph-name") || aid;
          const slug = (CURRENT_SLUG || $("deckSelect")?.value || "").trim();
          const slideId = ($("phSlideSel")?.value || "").trim();
          if (!slug || !slideId) {
            if (status) status.textContent = "Сначала выбери деку и целевой слайд.";
            return;
          }
          btn.disabled = true;
          btn.textContent = "Качаю и вставляю...";
          try {
            const fr = await fetch("/api/polyhaven/fetch", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ id: aid, kind: akind, resolution: "1k" }),
            });
            const fd = await fr.json();
            if (!fd.ok) {
              btn.textContent = "Ошибка";
              if (status) status.textContent = `Ошибка скачивания: ${fd.error || fr.status}`;
              return;
            }
            const ir = await fetch("/api/media/insert-slide", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                slug,
                slide_id: slideId,
                local_path: fd.file,
                title: aname,
                creator: "Poly Haven",
                license: fd.license || "CC0-1.0",
                source: "Poly Haven",
                page_url: fd.source_url || "",
              }),
            });
            const idata = await ir.json();
            btn.textContent = idata.ok ? "Вставлено" : "Ошибка";
            if (status) {
              status.textContent = idata.ok
                ? `Слайд ${idata.slide_id} → ${idata.attached_field} = ${idata.public_path} (CC0)`
                : `Ошибка вставки: ${idata.error || ir.status}`;
            }
            if (idata.ok) loadDeck(slug);
          } catch (e) {
            btn.textContent = "Ошибка";
            if (status) status.textContent = `Ошибка сети: ${e.message || e}`;
          } finally {
            btn.disabled = false;
          }
        };
      });
    }
  } catch (err) {
    if (status) status.textContent = `Ошибка сети: ${err}`;
  }
}
if ($("phSearchBtn")) $("phSearchBtn").onclick = () => searchPolyHaven();

async function findReframeWindows() {
  const slug = ($("qaVideoSel")?.value || "").trim();
  const status = $("rfStatus");
  const box = $("rfWindows");
  if (!slug) {
    if (status) status.textContent = "Сначала выбери видео в блоке Visual QA.";
    return;
  }
  const length = Number($("rfLength")?.value || 45);
  const clips = Number($("rfClips")?.value || 3);
  if (status) status.textContent = "Считаю энергию звука...";
  try {
    const r = await fetch(`/api/reframe/windows?slug=${encodeURIComponent(slug)}&length=${length}&clips=${clips}`);
    const d = await r.json();
    if (!d.ok) {
      if (status) status.textContent = `Ошибка: ${d.error}`;
      if (box) box.innerHTML = "";
      return;
    }
    if (status) status.textContent = `${d.width}x${d.height}, ${d.duration.toFixed(1)} с · метод: ${d.method}. Нажми окно, чтобы отрендерить 1080x1920.`;
    if (box) {
      box.innerHTML = d.windows.map((w) => `
        <div class="music-card">
          <div><b>${w.start.toFixed(1)}–${w.end.toFixed(1)} с</b></div>
          <div style="font-size:0.75rem;color:var(--muted);">энергия ${Number(w.energy).toFixed(4)}</div>
          <button class="btn sm primary" data-rf-start="${w.start}" data-rf-dur="${(w.end - w.start).toFixed(2)}">Рендер 9:16</button>
        </div>`).join("") || `<div style="color:var(--muted);">Окон не найдено.</div>`;
    }
  } catch (e) {
    if (status) status.textContent = `Ошибка сети: ${e.message}`;
  }
}

async function renderReframeWindow(btn) {
  const slug = ($("qaVideoSel")?.value || "").trim();
  const status = $("rfStatus");
  const track = Boolean($("rfTrack")?.checked);
  btn.disabled = true;
  btn.textContent = track ? "Трекинг..." : "Рендер...";
  try {
    const r = await fetch("/api/reframe/render", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        slug,
        start: Number(btn.getAttribute("data-rf-start")),
        duration: Number(btn.getAttribute("data-rf-dur")),
        track,
      }),
    });
    const d = await r.json();
    if (d.ok) {
      btn.textContent = "Готово";
      const t = d.tracking || {};
      const mode = t.mode === "face_tracking"
        ? `трекинг лица (лиц в выборке: ${t.faces_detected})`
        : t.mode === "static_no_face"
          ? (t.reason === "face_too_sparse"
              ? `лицо нестабильно детектируется (${t.faces_detected} из нужных ${t.min_face_samples}) → статичный кроп`
              : "лиц не найдено → статичный кроп")
          : "статичный кроп";
      if (status) status.textContent = `Файл: ${d.out} · ${d.width}x${d.height} · ${mode}`;
    } else {
      btn.textContent = "Ошибка";
      if (status) status.textContent = `Ошибка: ${d.error}`;
    }
  } catch (e) {
    btn.textContent = "Ошибка";
    if (status) status.textContent = `Ошибка сети: ${e.message}`;
  } finally {
    btn.disabled = false;
  }
}

if ($("rfFindBtn")) $("rfFindBtn").onclick = () => findReframeWindows();
if ($("rfWindows")) $("rfWindows").addEventListener("click", (ev) => {
  const btn = ev.target.closest("[data-rf-start]");
  if (btn) renderReframeWindow(btn);
});

async function uploadVoiceToDeck() {
  const fileEl = $("v2dFile");
  const status = $("v2dStatus");
  const btn = $("v2dRunBtn");
  const file = fileEl && fileEl.files && fileEl.files[0];
  const slug = ($("v2dSlug")?.value || "").trim().toLowerCase();
  const title = ($("v2dTitle")?.value || "Live Voice Deck").trim();
  const lang = ($("v2dLang")?.value || "").trim();
  const trim = $("v2dTrim")?.checked ? "1" : "0";
  if (!file) { if (status) status.textContent = "Выбери аудиофайл (WAV/MP3/M4A/FLAC/OGG)."; return; }
  if (!slug) { if (status) status.textContent = "Укажи slug будущей деки (латиница, цифры, дефис)."; return; }
  if (btn) { btn.disabled = true; btn.textContent = "Обработка..."; }
  if (status) status.textContent = "Загружаю запись, режу паузы и запускаю локальный faster-whisper...";
  try {
    const qs = `slug=${encodeURIComponent(slug)}&title=${encodeURIComponent(title)}&lang=${encodeURIComponent(lang)}&trim=${trim}&filename=${encodeURIComponent(file.name)}`;
    const r = await fetch(`/api/voice-to-deck/upload?${qs}`, {
      method: "POST",
      headers: { "Content-Type": "application/octet-stream" },
      body: file,
    });
    const d = await r.json();
    if (d.ok) {
      if (status) status.textContent = `Готово: дека ${d.slug} (${d.slides} слайдов, живая аудиодорожка подключена).`;
      await poll();
      loadDeck(d.slug);
    } else {
      if (status) status.textContent = `Ошибка: ${d.error || r.status}`;
    }
  } catch (e) {
    if (status) status.textContent = `Ошибка сети: ${e.message || e}`;
  } finally {
    if (btn) { btn.disabled = false; btn.textContent = "Создать деку из записи"; }
  }
}
if ($("v2dRunBtn")) $("v2dRunBtn").onclick = () => uploadVoiceToDeck();

async function searchMusicHub() {
  const q = ($("musHubQuery")?.value || "").trim();
  const src = ($("musHubSource")?.value || "freepd").trim();
  const status = $("musHubStatus");
  const grid = $("musHubResults");
  if (status) status.textContent = `Ищу CC0 треки в ${src}...`;
  try {
    const r = await fetch(`/api/music/hub?q=${encodeURIComponent(q)}&source=${encodeURIComponent(src)}&limit=8`);
    const d = await r.json();
    if (!d.ok) {
      if (status) status.textContent = `Ошибка: ${d.error || r.status}`;
      if (grid) grid.innerHTML = "";
      return;
    }
    const items = d.items || [];
    if (status) status.textContent = `Найдено CC0 треков: ${items.length} (${src})`;
    if (grid) {
      grid.innerHTML = items.map((it, idx) => (
        `<div class="music-card"><b>${esc((it.title || it.filename || "").slice(0, 56))}</b><div class="row" style="gap:5px;"><span class="pill ok">${esc(it.license || "CC0")}</span><button class="btn sm primary" data-mh-mus-idx="${idx}">Скачать + DSP</button></div></div>`
      )).join("") || `<div style="color:var(--muted);">Ничего не найдено.</div>`;
      grid.querySelectorAll("button[data-mh-mus-idx]").forEach((btn) => {
        btn.onclick = async () => {
          const item = items[Number(btn.getAttribute("data-mh-mus-idx"))];
          btn.disabled = true;
          btn.textContent = "Качаю...";
          try {
            const fr = await fetch("/api/music/fetch", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({
                asset_url: item.asset_url,
                filename: item.filename || "",
                source: item.source || src,
                license: item.license || "CC0-1.0",
                creator: item.creator || "",
                title: item.title || "",
              }),
            });
            const fd = await fr.json();
            if (fd.ok) {
              btn.textContent = "В каталоге";
              const p = fd.passport || {};
              if (status) status.textContent = `Скачано: ${fd.file} · BPM ~${p.bpm_est} · drop ${p.drop_sec}s · mood ${p.mood}`;
              if (typeof loadMusicCatalog === "function") loadMusicCatalog();
            } else {
              btn.textContent = "Ошибка";
              if (status) status.textContent = `Ошибка: ${fd.error || fr.status}`;
            }
          } catch (e) {
            btn.textContent = "Ошибка";
            if (status) status.textContent = `Ошибка сети: ${e.message || e}`;
          } finally {
            btn.disabled = false;
          }
        };
      });
    }
  } catch (e) {
    if (status) status.textContent = `Ошибка сети: ${e.message || e}`;
  }
}
if ($("musHubSearchBtn")) $("musHubSearchBtn").onclick = () => searchMusicHub();

async function loadMusicCatalog() {
  const grid = $("musicCatalogGrid");
  const sfxRow = $("sfxLibraryRow");
  if (!grid || !sfxRow) return;
  try {
    const r = await fetch("/api/music/catalog");
    const d = await r.json();
    if (!d.ok) {
      grid.innerHTML = `<div style="color:var(--bad);font-size:0.78rem;">${esc(d.error || "Ошибка каталога")}</div>`;
      return;
    }
    sfxRow.innerHTML = (d.sfx_library || []).map((n) => `<span class="pill">SFX: ${esc(n)}</span>`).join("");
    const tracks = d.tracks || [];
    if (!tracks.length) {
      grid.innerHTML = `<div style="color:var(--muted);font-size:0.78rem;">В <code>assets/music/</code> пока нет треков.</div>`;
      return;
    }
    grid.innerHTML = tracks.map((t) => {
      const bpm = t.bpm_est ? `${Math.round(t.bpm_est)} BPM` : "—";
      const drop = typeof t.drop_sec === "number" ? `drop ${t.drop_sec.toFixed(1)}s` : "";
      const mood = t.mood || "—";
      const lic = t.license || "local";
      return `<div class="music-card"><b>${esc(t.file || t.id || "")}</b><div style="color:var(--muted);">${esc(mood)} · ${esc(bpm)} · ${esc(drop)}</div><div class="row" style="gap:5px;"><span class="pill">${esc(lic)}</span><span class="pill">${t.duration_sec ? `${Number(t.duration_sec).toFixed(0)}s` : ""}</span></div></div>`;
    }).join("");
  } catch (err) {
    grid.innerHTML = `<div style="color:var(--bad);font-size:0.78rem;">${esc(String(err))}</div>`;
  }
}
if ($("musicRefreshBtn")) $("musicRefreshBtn").onclick = () => loadMusicCatalog();

refreshInternetState(true);
setInterval(() => refreshInternetState(false), 15000);
loadStudioStatus();
loadMusicCatalog();
loadQaVideos();

async function loadProductStatus() {
  const body = $("productStatusBody");
  if (!body) return;
  try {
    const r = await fetch("/api/product/status");
    const d = await r.json();
    if (!r.ok || !d.ok) {
      body.textContent = d.error || "Статус продукта недоступен";
      return;
    }
    const aspects = (d.aspects || []).map((a) => `${a.id} ${a.width}×${a.height}`).join(" · ");
    const live = (d.vendors_live || []).join(", ") || "нет";
    const unverified = (d.vendors_unverified || []).join(", ") || "нет";
    const plates = d.plates || {};
    const open = (d.open || []).map((line) => `<li>${esc(line)}</li>`).join("");
    body.innerHTML = [
      `<div><b>Версия</b> ${esc(d.version || "")} · ready=false</div>`,
      `<div><b>Форматы</b> ${esc(aspects)}</div>`,
      `<div><b>Темы</b> ${esc(String(d.themes))} · <b>пресеты</b> ${esc(String(d.director_presets))} · <b>бренд-киты</b> ${esc(String(d.brand_kits))}</div>`,
      `<div><b>Субтитры 9:16</b> низ ${esc(String((d.caption_clearance || {}).portrait_caption_bottom))} px, контент ${esc(String((d.caption_clearance || {}).portrait_content_bottom))} px</div>`,
      `<div><b>Пластины</b> фото на темах: ${esc(String(plates.themes_with_photo || 0))}, Cycles: ${esc(String(plates.themes_with_cycles || 0))}. ${esc(plates.note || "")}</div>`,
      `<div><b>Vendor live</b> ${esc(live)}</div>`,
      `<div><b>Vendor без live-пакета</b> ${esc(unverified)}</div>`,
      `<div><b>Открыто</b><ul style="margin:6px 0 0 1.1rem;">${open}</ul></div>`,
      `<div>${esc(d.honesty || "")}</div>`,
    ].join("");
  } catch (err) {
    body.textContent = String(err);
  }
}

function refreshSafeZoneHint() {
  const hint = $("safeZoneHint");
  const aspect = $("editAspectSelect") ? $("editAspectSelect").value : "";
  if (!hint) return;
  if (aspect === "9:16") {
    hint.textContent = "9:16: субтитры на 220 px от низа и 148 px от правого края. Карточки держат 400 px снизу.";
  } else if (aspect === "1:1") {
    hint.textContent = "1:1: квадрат 1080×1080, узкая раскладка, субтитры на 72 px от низа.";
  } else {
    hint.textContent = "16:9: обычная горизонтальная раскладка.";
  }
}
if ($("editAspectSelect")) $("editAspectSelect").addEventListener("change", refreshSafeZoneHint);
refreshSafeZoneHint();
loadProductStatus();

applyUiLang();
poll();
setInterval(poll, 2500);
