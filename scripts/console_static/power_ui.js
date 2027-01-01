/* DUP Presenter — power modes (local / free cloud / paid on confirm) + paid-confirm dialog.
   Any API answer `402 {paid_required, action, qty}` opens the price dialog; after «Оплатить» the same
   request is repeated once with `paid_token`. Nothing paid runs without that click. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const nativeFetch = window.fetch.bind(window);
  let STATE = null;

  const MODE_HINT = {
    local: "Всё на этом компьютере: монтаж, озвучка Silero, Blender, ComfyUI. Интернет выключен, тяжёлые задачи идут на половине ядер, чтобы ноутбук не грелся.",
    free_cloud: "Можно бесплатные сервисы в сети (Pollinations, Hugging Face, стоки, облачный текстовый ИИ). Все платные API заблокированы.",
    paid_confirm: "Как «Бесплатная сеть», но платный сервис можно запустить: каждый раз появится окно с ценой, без твоего «Оплатить» ничего не спишется.",
  };

  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const money = (v) => (v == null ? null : `$${Number(v).toFixed(Number(v) < 1 ? 3 : 2).replace(/0$/, "")}`);

  async function getJSON(url, body) {
    const r = await nativeFetch(url, body === undefined ? undefined : {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
    });
    try { return await r.json(); } catch { return { ok: false, error: `HTTP ${r.status}` }; }
  }

  function applyInternet(state) {
    if (!state) return;
    if (typeof window.applyInternetState === "function") window.applyInternetState(state);
    else if (typeof window.refreshInternetState === "function") window.refreshInternetState(true);
  }

  function render() {
    if (!STATE) return;
    document.querySelectorAll(".power-seg").forEach((seg) => {
      seg.querySelectorAll("[data-pm]").forEach((b) => b.classList.toggle("on", b.dataset.pm === STATE.mode));
    });
    const line = $("powerLine");
    if (line) {
      line.textContent = STATE.mode === "paid_confirm" ? "Платное — только после окна с ценой" : STATE.mode === "local" ? "Офлайн · лёгкий режим" : "Платное заблокировано";
      line.className = "power-line " + STATE.mode;
      line.title = MODE_HINT[STATE.mode] || "";
    }
    const inet = STATE.internet_state || {};
    const where = $("studioWhereLine");
    if (where) {
      where.textContent = STATE.mode === "local" || inet.enabled === false
        ? "Где считать: этот компьютер, без интернета"
        : inet.online === false
          ? "Где считать: интернет включён, но сети сейчас нет"
          : "Где считать: интернет включён";
    }
    const studioLine = $("studioPowerLine");
    if (studioLine) {
      studioLine.textContent = STATE.mode === "local"
        ? "Сейчас: этот компьютер, интернет выключен"
        : STATE.mode === "paid_confirm"
          ? "Сейчас: интернет включён, платное только после окна с ценой"
          : inet.online === false
            ? "Сейчас: интернет разрешён, но сети нет. Платное закрыто"
            : "Сейчас: интернет включён, платное закрыто";
    }
    document.querySelectorAll("[data-power-badge]").forEach((el) => {
      el.textContent = STATE.label;
      el.className = "power-badge " + STATE.mode;
      el.title = MODE_HINT[STATE.mode] || "";
    });
  }

  async function refresh(force) {
    const d = await getJSON(force ? "/api/power?force=1" : "/api/power");
    if (d && d.ok) {
      STATE = d;
      render();
      applyInternet(d.internet_state);
      window.dispatchEvent(new CustomEvent("dup-power", { detail: d }));
    }
    return STATE;
  }

  async function setMode(mode) {
    const d = await getJSON("/api/power/mode", { mode });
    if (!d.ok) { await dialog({ title: "Режим не переключён", body: esc(d.error || "ошибка"), ok: "Понятно" }); return STATE; }
    STATE = d;
    render();
    applyInternet(d.internet_state);
    window.dispatchEvent(new CustomEvent("dup-power", { detail: d }));
    return STATE;
  }

  // ------------------------------------------------------------------ modal
  function dialog({ title, body, ok, cancel, danger }) {
    return new Promise((resolve) => {
      let wrap = $("powerModal");
      if (!wrap) {
        wrap = document.createElement("div");
        wrap.id = "powerModal";
        wrap.className = "power-modal";
        document.body.appendChild(wrap);
      }
      wrap.innerHTML = `<div class="power-card" role="dialog" aria-modal="true">
        <h3>${esc(title)}</h3><div class="power-body">${body}</div>
        <div class="power-acts">
          ${cancel ? `<button type="button" class="btn" data-r="0">${esc(cancel)}</button>` : ""}
          <button type="button" class="btn ${danger ? "power-pay" : "primary"}" data-r="1">${esc(ok || "OK")}</button>
        </div></div>`;
      wrap.hidden = false;
      const done = (v) => { wrap.hidden = true; wrap.innerHTML = ""; document.removeEventListener("keydown", onKey, true); resolve(v); };
      const onKey = (e) => { if (e.key === "Escape") { e.stopPropagation(); done(false); } };
      document.addEventListener("keydown", onKey, true);
      wrap.querySelectorAll("[data-r]").forEach((b) => { b.onclick = () => done(b.dataset.r === "1"); });
      wrap.onclick = (e) => { if (e.target === wrap) done(false); };
      wrap.querySelector('[data-r="1"]').focus();
    });
  }

  /** Ask the user to pay for one operation. Resolves to a paid_token, or null if declined/blocked. */
  async function request(action, qty) {
    if (!STATE) await refresh();
    if (!STATE || STATE.mode !== "paid_confirm") {
      const cur = STATE ? STATE.label : "?";
      const go = await dialog({
        title: "Это платная операция",
        body: `<p>Сейчас режим «<b>${esc(cur)}</b>» — платные сервисы заблокированы.</p>
               <p>Если бесплатное не справилось, включи режим «<b>Платно с подтверждением</b>». Деньги всё равно не спишутся, пока ты не увидишь цену и не нажмёшь «Оплатить».</p>`,
        ok: "Включить «Платно с подтверждением»", cancel: "Отмена",
      });
      if (!go) return null;
      await setMode("paid_confirm");
      if (!STATE || STATE.mode !== "paid_confirm") return null;
    }
    const qr = await getJSON("/api/power/quote", { action, qty: qty || 1 });
    if (!qr.ok) { await dialog({ title: "Платный путь недоступен", body: `<p>${esc(qr.error)}</p>`, ok: "Понятно" }); return null; }
    const q = qr.quote;
    const total = money(q.total_usd);
    const priceRow = q.unit_usd == null
      ? `<p class="power-warn">Точной цены нет: ${esc(q.note || "провайдер её не публикует")}</p>`
      : `<p class="power-price">${total}</p><p class="power-sub">${money(q.unit_usd)} ${esc(q.unit)}${q.qty > 1 ? ` × ${q.qty}` : ""}</p>`;
    const yes = await dialog({
      title: "Подтверди оплату",
      body: `<p><b>${esc(q.label)}</b></p>${priceRow}
             ${q.unit_usd != null && q.note ? `<p class="power-sub">${esc(q.note)}</p>` : ""}
             <p class="power-sub">Цена с сайта провайдера, проверена ${esc(q.checked)}: <a href="${esc(q.source)}" target="_blank" rel="noopener">${esc(q.source)}</a></p>
             <p class="power-sub">Деньги списывает сам провайдер с твоего аккаунта по его тарифу. Разрешение действует на одну операцию.</p>`,
      ok: total ? `Оплатить ${total}` : "Запустить платно", cancel: "Отмена", danger: true,
    });
    if (!yes) return null;
    const cr = await getJSON("/api/power/confirm", { quote_id: q.quote_id });
    if (!cr.ok) { await dialog({ title: "Не подтвердилось", body: `<p>${esc(cr.error)}</p>`, ok: "Понятно" }); return null; }
    return cr.paid_token;
  }

  function withToken(input, init, token) {
    let url = typeof input === "string" ? input : input.url;
    const opts = Object.assign({}, init || {});
    const ctype = String((opts.headers && (opts.headers["Content-Type"] || opts.headers["content-type"])) || "");
    if (typeof opts.body === "string" && ctype.includes("json")) {
      const b = JSON.parse(opts.body || "{}");
      b.paid_token = token;
      opts.body = JSON.stringify(b);
    } else {
      url += (url.includes("?") ? "&" : "?") + "paid_token=" + encodeURIComponent(token);
    }
    return [url, opts];
  }

  window.fetch = async (input, init) => {
    const res = await nativeFetch(input, init);
    if (res.status !== 402) return res;
    let data;
    try { data = await res.clone().json(); } catch { return res; }
    if (!data || !data.paid_required) return res;
    const token = await request(data.action, data.qty);
    if (!token) return res;
    const [url, opts] = withToken(input, init, token);
    return nativeFetch(url, opts);
  };

  function wire() {
    document.querySelectorAll(".power-seg").forEach((seg) => {
      seg.addEventListener("click", (e) => {
        const b = e.target.closest("[data-pm]");
        if (b && (!STATE || b.dataset.pm !== STATE.mode)) setMode(b.dataset.pm);
      });
      seg.querySelectorAll("[data-pm]").forEach((b) => { b.title = MODE_HINT[b.dataset.pm] || ""; });
    });
    refresh();
  }

  window.dupPower = { refresh, setMode, request, state: () => STATE, hint: (m) => MODE_HINT[m] || "" };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", wire);
  else wire();
})();
