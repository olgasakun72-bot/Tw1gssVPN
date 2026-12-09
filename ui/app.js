/* Tw1gss interface — vanilla JS, no build step, no dependencies. */
(function () {
  "use strict";

  var DIAL_LENGTH = 2 * Math.PI * 140;   // the progress ring around the button

  var API = {
    state: "/api/state",
    toggle: "/api/toggle",
    connect: "/api/connect",
    disconnect: "/api/disconnect",
    settings: "/api/settings",
    server: "/api/server",
    servers: "/api/servers",
    serversDelete: "/api/servers/delete",
    catalog: "/api/catalog/refresh",
    check: "/api/check",
    updatesCheck: "/api/updates/check",
    updatesDownload: "/api/updates/download",
    ping: "/api/ping"
  };

  var $ = function (id) { return document.getElementById(id); };
  var state = null;
  var currentPage = "home";
  var saveTimer = null;
  var dirty = false;
  var windowVisible = false;
  var lastPingRequest = 0;

  /* ------------------------------------------------------------------ net */
  function request(method, url, body) {
    var options = {
      method: method,
      headers: { "X-Tw1gss": "1", "Accept": "application/json" },
      cache: "no-store"
    };
    if (body !== undefined) {
      options.headers["Content-Type"] = "application/json";
      options.body = JSON.stringify(body);
    }
    return fetch(url, options).then(function (response) {
      return response.json().catch(function () { return {}; }).then(function (data) {
        if (!response.ok || data.ok === false) {
          throw new Error(data.error || ("Ошибка " + response.status));
        }
        return data;
      });
    });
  }

  var toastTimer = null;
  function toast(text, kind) {
    var el = $("toast");
    el.textContent = text;
    el.className = "toast" + (kind ? " is-" + kind : "");
    el.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { el.hidden = true; }, 3200);
  }

  function fail(err) {
    toast(err && err.message ? err.message : "Что-то пошло не так", "warn");
  }

  /* ---------------------------------------------------------------- format */
  function money(bytesPerSec) {
    if (!bytesPerSec) { return "—"; }
    if (bytesPerSec < 1024) { return bytesPerSec.toFixed(0) + " КБ/с"; }
    return (bytesPerSec / 1024).toFixed(1) + " МБ/с";
  }

  function flag(server) {
    var text = (server.country || server.city || server.host || "?").trim();
    return text.slice(0, 2).toUpperCase();
  }

  var ICONS = {
    home: '<svg viewBox="0 0 24 24"><path d="M3 11 12 3l9 8"/><path d="M5.5 10v10h13V10"/></svg>',
    servers: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><ellipse cx="12" cy="12" rx="4" ry="9"/></svg>',
    settings: '<svg viewBox="0 0 24 24"><path d="M4 7h9M17.5 7H20M4 17h4M12.5 17H20"/><circle cx="15" cy="7" r="2.2"/><circle cx="10" cy="17" r="2.2"/></svg>',
    help: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M9.6 9.2a2.5 2.5 0 1 1 3.6 2.3c-.8.5-1.2 1-1.2 2"/><circle cx="12" cy="16.8" r=".9" fill="currentColor" stroke="none"/></svg>',
    globe: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><ellipse cx="12" cy="12" rx="4" ry="9"/></svg>',
    check: '<svg viewBox="0 0 24 24"><path d="M4 12.5 9 18l11-12"/></svg>',
    copy: '<svg viewBox="0 0 24 24"><rect x="9" y="9" width="11" height="11" rx="2.5"/><path d="M15 5.5A2.5 2.5 0 0 0 12.5 3H6.5A2.5 2.5 0 0 0 4 5.5v6A2.5 2.5 0 0 0 6.5 14"/></svg>',
    gauge: '<svg viewBox="0 0 24 24"><path d="M4 15a8 8 0 1 1 16 0"/><path d="m12 15 4-5"/></svg>',
    shield: '<svg viewBox="0 0 24 24"><path d="M12 2.6 20.4 6v6.1c0 4.4-3.5 8-8.4 9.3-4.9-1.3-8.4-4.9-8.4-9.3V6L12 2.6Z"/></svg>',
    power: '<svg viewBox="0 0 24 24"><path d="M12 3.4a8.6 8.6 0 1 1-6.1 2.5"/><path d="M12 3.4v7.8"/></svg>',
    plus: '<svg viewBox="0 0 24 24"><path d="M12 5v14M5 12h14"/></svg>',
    close: '<svg viewBox="0 0 24 24"><path d="m6 6 12 12M18 6 6 18"/></svg>',
    refresh: '<svg viewBox="0 0 24 24"><path d="M20 12a8 8 0 1 1-2.3-5.6"/><path d="M20 4v5h-5"/></svg>',
    trash: '<svg viewBox="0 0 24 24"><path d="M4 7h16M9 7V5h6v2M7 7l1 13h8l1-13"/></svg>',
    search: '<svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="6.5"/><path d="m16 16 4 4"/></svg>',
    chevron: '<svg viewBox="0 0 24 24"><path d="m7 10 5 5 5-5"/></svg>',
    sliders: '<svg viewBox="0 0 24 24"><path d="M4 8h16M4 16h16"/><circle cx="9" cy="8" r="2.2"/><circle cx="15" cy="16" r="2.2"/></svg>',
    burst: '<svg viewBox="0 0 24 24"><path d="M12 4v4M12 16v4M4 12h4M16 12h4"/><circle cx="12" cy="12" r="3.2"/></svg>'
  };

  function icon(name) { return ICONS[name] || ''; }

  function latency(ms) {
    if (ms === null || ms === undefined) { return { text: "—", tone: "bad" }; }
    if (ms < 0) { return { text: "…", tone: "wait" }; }
    var tone = ms < 90 ? "good" : (ms < 200 ? "ok" : "bad");
    return { text: ms + " мс", tone: tone };
  }

  function byLatency(a, b) {
    var left = a.ping, right = b.ping;
    if (left === null || left === undefined) { left = 99999; }
    if (right === null || right === undefined) { right = 99999; }
    return left - right;
  }

  function plural(count, one, few, many) {
    var tail = count % 100;
    if (tail >= 11 && tail <= 14) { return many; }
    tail = count % 10;
    if (tail === 1) { return one; }
    if (tail >= 2 && tail <= 4) { return few; }
    return many;
  }

  function serverTitle(server) {
    var place = [server.country, server.city].filter(Boolean).join(", ");
    if (place) { return place; }
    return server.label || server.host;
  }

  /* ----------------------------------------------------------------- pages */
  function showPage(page, options) {
    var previous = currentPage;
    currentPage = page;
    document.querySelectorAll(".page").forEach(function (section) {
      section.hidden = section.dataset.page !== page;
    });
    if (previous !== page) {
      var target = document.querySelector('.page[data-page="' + page + '"]');
      if (target) {
        target.classList.remove("page--enter");
        void target.offsetWidth;
        target.classList.add("page--enter");
      }
    }
    document.body.classList.toggle("page-home", page === "home");
    document.querySelectorAll(".nav-item, .dock__item").forEach(function (button) {
      if (button.dataset.page === page) {
        button.setAttribute("aria-current", "page");
      } else {
        button.removeAttribute("aria-current");
      }
    });
    document.body.classList.remove("nav-open");
    if (page !== "home") { closeSheet(); }
    if (page === "servers" && state) {
      renderServerPage();
      ensureLatency();
    }
    var active = $("page-" + page);
    if (active) { active.scrollTop = 0; }
  }

  /* ------------------------------------------------------------- server list */
  function renderServers() {
    if (!state) { return; }
    var term = ($("sheet-search").value || "").trim().toLowerCase();
    var selected = state.server ? state.server.key : "";
    var rows = state.servers.filter(function (server) {
      if (!term) { return true; }
      return (server.label + " " + server.country + " " + server.city + " " + server.host)
        .toLowerCase().indexOf(term) >= 0;
    });
    if (!term) { rows = rows.slice().sort(byLatency); }
    var list = $("sheet-list");
    list.innerHTML = "";
    if (!rows.length) {
      var empty = document.createElement("p");
      empty.className = "caption";
      empty.textContent = state.catalog_busy ? "Каталог загружается…"
        : "Ничего не нашлось. Нажмите «Обновить каталог» на странице «Серверы».";
      list.appendChild(empty);
      return;
    }
    rows.forEach(function (server) {
      var button = document.createElement("button");
      button.type = "button";
      button.className = "server-row" + (server.key === selected ? " is-active" : "");
      button.setAttribute("role", "option");
      button.setAttribute("aria-selected", server.key === selected ? "true" : "false");
      var ping = latency(server.ping);
      button.innerHTML =
        '<span class="server-row__flag">' + escapeHtml(flag(server)) + "</span>" +
        '<span class="server-row__body">' +
        '<span class="server-row__title">' + escapeHtml(serverTitle(server)) + "</span>" +
        '<span class="server-row__host">' + escapeHtml(server.host + ":" + server.port) +
        (server.own ? " · свой" : "") + "</span></span>" +
        '<span class="ping ping--' + ping.tone + '">' + ping.text + "</span>" +
        (server.key === selected ? '<span class="server-row__state">выбран</span>' : "");
      button.addEventListener("click", function () { pickServer(server.key); });
      list.appendChild(button);
    });
  }

  function escapeHtml(text) {
    return String(text).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function pickServer(key) {
    closeSheet();
    request("POST", API.server, { key: key })
      .then(function (data) {
        toast(data.label ? "Сервер: " + data.label : "Сервер выбран", "ok");
        return poll();
      })
      .catch(fail);
  }

  function renderServerPage() {
    if (!state) { return; }
    var term = ($("servers-search").value || "").trim().toLowerCase();
    var list = $("server-list");
    list.innerHTML = "";
    var rows = state.servers.filter(function (server) {
      if (!term) { return true; }
      return (server.label + " " + server.country + " " + server.host)
        .toLowerCase().indexOf(term) >= 0;
    });
    if (!rows.length) {
      var empty = document.createElement("li");
      empty.className = "caption";
      empty.textContent = "Список пуст — обновите каталог.";
      list.appendChild(empty);
      return;
    }
    rows.forEach(function (server) {
      var item = document.createElement("li");
      item.className = "server-row" + (state.server && state.server.key === server.key ? " is-active" : "");
      var ping = latency(server.ping);
      item.innerHTML =
        '<span class="server-row__flag">' + escapeHtml(flag(server)) + "</span>" +
        '<span class="server-row__body">' +
        '<span class="server-row__title">' + escapeHtml(serverTitle(server)) + "</span>" +
        '<span class="server-row__host">' + escapeHtml(server.host + ":" + server.port) +
        (server.own ? " · свой" : "") + "</span></span>" +
        '<span class="ping ping--' + ping.tone + '">' + ping.text + "</span>";
      var pick = document.createElement("button");
      pick.type = "button";
      pick.className = "btn btn--ghost";
      pick.textContent = state.server && state.server.key === server.key ? "Выбран" : "Выбрать";
      pick.addEventListener("click", function () { pickServer(server.key); });
      item.appendChild(pick);
      if (server.own) {
        var del = document.createElement("button");
        del.type = "button";
        del.className = "server-row__delete";
        del.title = "Удалить свой сервер";
        del.innerHTML = icon("trash");
        del.addEventListener("click", function () {
          if (!window.confirm("Удалить сервер " + server.host + "?")) { return; }
          request("POST", API.serversDelete, { key: server.key })
            .then(function () { toast("Удалено", "ok"); return poll(); })
            .catch(fail);
        });
        item.appendChild(del);
      }
      list.appendChild(item);
    });
  }

  /* ------------------------------------------------------------------ sheet */
  function openSheet() {
    if (!state) { return; }
    $("island-sheet").hidden = false;
    $("island-region").setAttribute("aria-expanded", "true");
    windowVisible = true;
    renderServers();
    ensureLatency();
    $("sheet-search").value = "";
    $("sheet-search").focus();
  }

  function closeSheet() {
    $("island-sheet").hidden = true;
    $("island-region").setAttribute("aria-expanded", "false");
    windowVisible = false;
  }


  function ensureLatency() {
    // Latency is only worth measuring while somebody looks at the list.
    if (!state || !windowVisible) { return; }
    var now = Date.now();
    if (now - lastPingRequest < 20000) { return; }
    if (state.pinging) { return; }
    lastPingRequest = now;
    request("POST", API.ping).catch(function () {});
  }

  function toggleSheet() {
    if ($("island-sheet").hidden) { openSheet(); } else { closeSheet(); }
  }

  /* ------------------------------------------------------------------- view */
  function render() {
    if (!state) { return; }
    var on = state.status === "on";
    var busy = state.status === "connecting";

    $("version").textContent = state.version || "—";
    document.body.classList.toggle("no-motion", state.motion === false);

    var power = $("power");
    power.classList.toggle("is-on", on);
    power.classList.toggle("is-busy", busy);
    power.disabled = false;   // a second press while connecting cancels it
    $("power-label").textContent = on ? "Подключено" : (busy ? "Отменить" : "Подключиться");
    $("power-sub").textContent = "SOCKS5 · " + state.port;

    var island = $("island");
    island.classList.toggle("is-on", on);
    island.classList.toggle("is-busy", busy);
    $("island-region-name").textContent = state.server
      ? (state.server.country || state.server.city || "сервер") : "не выбран";
    $("island-region-name").title = state.server ? state.server.label : "";
    var chosen = state.server ? state.servers.filter(function (server) {
      return server.key === state.server.key;
    })[0] : null;
    var chosenPing = chosen ? latency(chosen.ping) : null;
    $("island-ping").hidden = !chosenPing;
    if (chosenPing) {
      $("island-ping").textContent = chosenPing.text;
      $("island-ping").className = "ping ping--" + chosenPing.tone;
    }
    $("island-uptime").textContent = on ? state.uptime : "00:00:00";
    $("island-speed").textContent = on ? money(state.speed) : "0 КБ/с";

    $("hero-hint").textContent = on
      ? "Маршрут работает. Укажите в браузере SOCKS5 " + state.address + "."
      : (state.error ? state.error
        : (busy ? "Проверяем связь с сервером…"
          : (state.server ? "Сервер выбран — нажмите «Подключиться»."
            : "Выберите регион в капсуле сверху и нажмите кнопку.")));

    $("stat-mode").textContent = state.settings && state.settings.preset === "Без обхода"
      ? "Прокси" : "Авто";
    $("stat-address").textContent = state.address || "—";
    $("stat-peak").textContent = money(state.speed_peak);

    var dial = $("dial");
    var seconds = 0;
    if (on && state.uptime) {
      seconds = parseInt(String(state.uptime).split(":")[2], 10) || 0;
    }
    dial.style.strokeDashoffset = String(DIAL_LENGTH * (1 - seconds / 60));

    $("help-port").textContent = state.port;
    $("brave-input").value = state.brave || (on ? "Команда доступна в Windows" : "");
    $("btn-brave").disabled = !state.brave;

    if (!$("island-sheet").hidden) { renderServers(); }
    if (currentPage === "servers") { renderServerPage(); }
    renderSettings();

    $("catalog-status").textContent = state.catalog_status || "";
    var total = state.servers.length;
    var alive = state.servers.filter(function (server) {
      return typeof server.ping === "number";
    }).length;
    var busyPing = state.pinging || state.servers.some(function (server) {
      return server.ping === undefined;
    });
    $("sheet-meta").textContent = total + " " + plural(total, "сервер", "сервера", "серверов")
      + (alive ? " · отвечают " + alive : "")
      + (busyPing ? " · измеряем пинг…" : "")
      + " · нажмите на регион";

    $("check-result").textContent = state.error || state.result || "";
  }

  /* --------------------------------------------------------------- settings */
  var settingsRendered = false;

  function renderSettings() {
    var s = state.settings || {};
    if (!settingsRendered) {
      var select = $("preset-select");
      select.innerHTML = "";
      state.profiles.forEach(function (name) {
        var option = document.createElement("option");
        option.value = name;
        option.textContent = name + " — " + (state.presets[name] || "");
        select.appendChild(option);
      });
      var language = $("language-select");
      language.innerHTML = "";
      Object.keys(state.languages).forEach(function (title) {
        var option = document.createElement("option");
        option.value = state.languages[title];
        option.textContent = title;
        language.appendChild(option);
      });
      settingsRendered = true;
    }
    fillChainSelect();

    if (!dirty) {
      $("port-input").value = s.port || "";
      $("url-input").value = s.url || "";
      $("timeout-input").value = s.connect_timeout || "8";
      $("whitelist-toggle").checked = !!s.whitelist_enabled;
      $("fastest-toggle").checked = s.auto_fastest === true;
      $("autostart-toggle").checked = s.auto_connect === true;
      $("keepalive-toggle").checked = s.keepalive !== false;
      $("dnscache-toggle").checked = s.dns_cache !== false;
      $("whitelist-hosts").value = s.whitelist_hosts || "";
      $("blocked-hosts").value = s.blocked_hosts || "";
      $("catalog-input").value = s.catalog_default ? "" : (s.catalog_url || "");
      $("catalog-input").placeholder = s.catalog_default
        ? "Каталог Supabase по умолчанию" : "https://…/rest/v1/tw1gss_servers?select=*";
      $("preset-select").value = s.preset;
      $("language-select").value = s.language;
      $("motion-toggle").checked = state.motion !== false;
      $("eco-toggle").checked = state.eco === true;
      $("quiet-toggle").checked = state.quiet === true;
      $("chain-select").value = s.chain || "";
    }
    document.querySelectorAll("#mode-switch button").forEach(function (button) {
      var simple = button.dataset.mode === "Авто"
        ? (s.preset !== "Без обхода") : (s.preset === "Без обхода");
      button.setAttribute("aria-selected", simple ? "true" : "false");
    });
    $("mode-hint").textContent = s.preset === "Без обхода"
      ? "Прокси без обхода DPI — для обычных сетей."
      : "Обход блокировок: TCP и TLS делятся на части.";

    $("update-status").textContent = state.update_status || "Проверяем…";
    $("btn-update-download").hidden = !state.update_available;
    $("btn-update-download").textContent = "Скачать " + (state.update_available || "");
    var progress = state.download || {};
    $("download-progress").hidden = !progress.busy && !progress.progress;
    $("download-bar").style.width = Math.round((progress.progress || 0) * 100) + "%";
    $("download-message").textContent = progress.message || "";
  }

  var chainSignature = null;

  function fillChainSelect() {
    var signature = state.servers.map(function (server) { return server.key; }).join("|");
    if (signature === chainSignature) { return; }
    chainSignature = signature;
    var select = $("chain-select");
    var current = select.value;
    var wanted = (state.settings && state.settings.chain) || "";
    select.innerHTML = "";
    var none = document.createElement("option");
    none.value = "";
    none.textContent = "Не использовать";
    select.appendChild(none);
    state.servers.forEach(function (server) {
      var option = document.createElement("option");
      option.value = server.key;
      option.textContent = serverTitle(server);
      select.appendChild(option);
    });
    select.value = current || wanted;
  }

  function collectSettings() {
    return {
      port: $("port-input").value,
      preset: $("preset-select").value,
      language: $("language-select").value,
      whitelist_enabled: $("whitelist-toggle").checked,
      whitelist_hosts: $("whitelist-hosts").value,
      blocked_hosts: $("blocked-hosts").value,
      catalog_url: $("catalog-input").value,
      chain: $("chain-select").value,
      url: $("url-input").value,
      connect_timeout: $("timeout-input").value,
      auto_fastest: $("fastest-toggle").checked,
      auto_connect: $("autostart-toggle").checked,
      keepalive: $("keepalive-toggle").checked,
      dns_cache: $("dnscache-toggle").checked,
      motion: $("motion-toggle").checked,
      eco: $("eco-toggle").checked,
      quiet: $("quiet-toggle").checked
    };
  }

  function saveSettings() {
    dirty = false;
    $("save-note").textContent = "Сохраняем…";
    request("POST", API.settings, { settings: collectSettings() })
      .then(function (data) {
        state.settings = data.settings;
        $("save-note").textContent = "Сохранено.";
        toast("Настройки сохранены", "ok");
        return poll();
      })
      .catch(function (err) {
        $("save-note").textContent = "Не сохранено.";
        fail(err);
      });
  }

  function markDirty() {
    dirty = true;
    $("save-note").textContent = "Есть несохранённые изменения.";
    clearTimeout(saveTimer);
    saveTimer = setTimeout(saveSettings, 700);
  }

  /* ------------------------------------------------------------------- poll */
  function poll() {
    return request("GET", API.state)
      .then(function (data) {
        state = data;
        render();
        return data;
      })
      .catch(function (err) {
        $("hero-hint").textContent = "Нет связи с Tw1gss…";
        throw err;
      });
  }

  /* ------------------------------------------------------------------ wiring */
  function bind() {
    document.querySelectorAll(".nav-item, .dock__item").forEach(function (button) {
      button.addEventListener("click", function () { showPage(button.dataset.page); });
    });

    $("island-region").addEventListener("click", function (event) {
      event.stopPropagation();
      toggleSheet();
    });
    $("sheet-close").addEventListener("click", closeSheet);
    $("sheet-search").addEventListener("input", renderServers);
    $("servers-search").addEventListener("input", renderServerPage);
    $("sheet-own").addEventListener("click", function () {
      closeSheet();
      $("add-modal").showModal();
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape") { closeSheet(); }
    });
    document.addEventListener("click", function (event) {
      if (event.target.closest("#island-sheet") || event.target.closest("#island-region")) { return; }
      closeSheet();
    });

    $("power").addEventListener("click", function () {
      var button = $("power");
      button.disabled = true;
      request("POST", API.toggle)
        .then(function () { return poll(); })
        .catch(fail)
        .then(function () { button.disabled = false; });
    });

    $("btn-copy").addEventListener("click", function () {
      var text = state && state.address;
      if (!text) { toast("Сначала подключитесь", "warn"); return; }
      navigator.clipboard.writeText(text)
        .then(function () { toast("Адрес скопирован: " + text, "ok"); })
        .catch(function () { toast("Не удалось скопировать", "warn"); });
    });

    $("btn-check").addEventListener("click", function () {
      if (!state || state.status !== "on") { toast("Сначала подключитесь", "warn"); return; }
      request("POST", API.check, { url: state.settings.url })
        .then(function () { $("check-result").textContent = "Проверяем…"; return poll(); })
        .catch(fail);
    });

    $("btn-brave").addEventListener("click", function () {
      if (!state || !state.brave) { return; }
      navigator.clipboard.writeText(state.brave)
        .then(function () { toast("Команда скопирована", "ok"); })
        .catch(fail);
    });

    $("btn-catalog").addEventListener("click", function () {
      request("POST", API.catalog)
        .then(function () { toast("Обновляем каталог…"); return poll(); })
        .catch(fail);
    });

    $("btn-add").addEventListener("click", function () { $("add-modal").showModal(); });

    $("add-form").addEventListener("submit", function (event) {
      var form = $("add-form");
      if (form.returnValue === "cancel") { return; }
      var data = new FormData(form);
      var server = {};
      data.forEach(function (value, key) { server[key] = String(value).trim(); });
      if (!server.host) { return; }
      event.preventDefault();
      request("POST", API.servers, { server: server })
        .then(function () {
          form.close();
          form.reset();
          toast("Сервер добавлен", "ok");
          return poll();
        })
        .catch(fail);
    });

    document.querySelectorAll("#mode-switch button").forEach(function (button) {
      button.addEventListener("click", function () {
        $("preset-select").value = button.dataset.mode === "Прокси" ? "Без обхода" : "TCP: разделение";
        markDirty();
        renderSettings();
      });
    });

    ["port-input", "url-input", "timeout-input", "whitelist-hosts", "blocked-hosts",
      "catalog-input", "preset-select", "language-select", "chain-select"].forEach(function (id) {
      $(id).addEventListener("input", markDirty);
      $(id).addEventListener("change", markDirty);
    });
    ["whitelist-toggle", "fastest-toggle", "autostart-toggle", "keepalive-toggle",
      "dnscache-toggle", "motion-toggle", "eco-toggle", "quiet-toggle"].forEach(function (id) {
      $(id).addEventListener("change", function () {
        markDirty();
        if (id === "motion-toggle") {
          document.body.classList.toggle("no-motion", !$(id).checked);
        }
      });
    });
    $("btn-save").addEventListener("click", saveSettings);
    $("btn-update-check").addEventListener("click", function () {
      $("update-status").textContent = "Проверяем…";
      request("POST", API.updatesCheck).then(poll).catch(fail);
    });
    $("btn-update-download").addEventListener("click", function () {
      request("POST", API.updatesDownload)
        .then(function () { toast("Скачиваем обновление…"); })
        .catch(fail);
    });
  }

  var FAST_TICK = 1000;
  var IDLE_TICK = 3000;
  var HIDDEN_TICK = 15000;
  var ECO_TICK = 15000;
  var tickTimer = null;

  function scheduleTick() {
    var delay = FAST_TICK;
    var busy = state && (state.status === "connecting" || state.pinging ||
      (state.download && state.download.busy) || state.catalog_busy);
    var quiet = state && state.status === "on" && !busy;
    if (document.hidden) {
      delay = HIDDEN_TICK;              // a minimised window must not poll
    } else if (state && state.eco) {
      delay = ECO_TICK;                 // economical mode: four polls a minute
    } else if (quiet) {
      delay = IDLE_TICK;                // connected and calm: 3 s is plenty
    } else if (!state) {
      delay = 1500;
    }
    clearTimeout(tickTimer);
    tickTimer = setTimeout(function () {
      poll().catch(function () {}).then(scheduleTick);
    }, delay);
  }

  function loop() {
    poll().catch(function () {}).then(scheduleTick);
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) { poll().catch(function () {}).then(scheduleTick); }
      else { scheduleTick(); }
    });
  }

  bind();
  showPage("home");
  loop();
})();
