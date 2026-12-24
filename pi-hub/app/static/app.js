/* Roxxe chat app (plain JavaScript, no build step). */
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
// No emojis anywhere on screen (they look cheesy): every word Roxxe shows, including what the AI writes, goes through
// this. Keyboard symbols (⌘ ⇧ ⌥ ⌃), arrows and the check / close marks are kept: they aren't emojis.
const _EMOJI = /(?![\u2190-\u21FF\u2318\u2325\u2303\u21E7\u2713\u2715\u2022\u203A\u00A9\u00AE\u2122\u0023-\u0039])[\p{Extended_Pictographic}\p{Regional_Indicator}][\uFE0F\u200D\p{Emoji_Modifier}\p{Extended_Pictographic}]*/gu;
const noEmoji = t => String(t ?? "").replace(new RegExp(_EMOJI.source + "[ \\t]?", "gu"), "").replace(/\uFE0F/g, "");
const el = (tag, attrs = {}, ...children) => {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = noEmoji(v);
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else if (v !== false && v != null) node.setAttribute(k, v === true ? "" : v);
  }
  for (const c of children.flat()) if (c != null) node.append(c instanceof Node ? c : document.createTextNode(noEmoji(c)));
  return node;
};

// An empty spot (null) in a list of things to show is left out. Browsers write the word "null" instead.
for (const how of ["append", "prepend", "replaceChildren"]) {
  const real = Element.prototype[how];
  Element.prototype[how] = function (...kids) { return real.apply(this, kids.filter(k => k != null && k !== false)); };
}

// chat titles without emoji (older bot chats were named with one)
const plainTitle = t => String(t || "").replace(/^[\p{Extended_Pictographic}\uFE0F\u200D\s]+/u, "") || "Chat";

const _qs = new URLSearchParams(location.search);
if (_qs.get("conv")) setTimeout(() => window.roxxeOpen && window.roxxeOpen(_qs.get("conv")), 0);
if (_qs.has("tile")) {
  document.body.classList.add("tile");
  // the menu slides out over everything here: it lives at the top level, not inside the chat layer, so an open
  // page (or the new-helper form) can never show through it
  document.body.append($("#sidebar"));
  // (the old "water" background is gone: Roxxe for Business uses plain, solid surfaces)
}
hydrateIcons();
const ib = (name, title, onclick, cls = "icon-btn") => { const b = el("button", { class: cls, type: "button", title, "aria-label": title, onclick }); b.append(icon(name)); return b; };
const withIcon = (name, text) => [icon(name), text];

const state = {
  ws: null, status: null, settings: {}, conversationId: null, conversations: [],
  busy: false, current: null, uploads: [], incognito: false, reconnectDelay: 1000,
};

// ---------- API helpers ----------
async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: opts.body && !(opts.body instanceof FormData) ? { "Content-Type": "application/json" } : {},
    ...opts,
    body: opts.body && !(opts.body instanceof FormData) ? JSON.stringify(opts.body) : opts.body,
  });
  if (res.status === 401) { location.href = "/login"; throw new Error("Please log in"); }
  if (!res.ok) {
    let msg = res.statusText;
    try { msg = (await res.json()).detail || msg; } catch {}
    throw new Error(msg);
  }
  const ct = res.headers.get("content-type") || "";
  return ct.includes("json") ? res.json() : res.text();
}

function toast(text, ms = 3500, iconName = null) {
  const t = el("div", { class: "toast" }, iconName ? icon(iconName) : null, text);
  $("#toasts").append(t);
  setTimeout(() => t.remove(), ms);
}

// ---------- Markdown ----------
marked.setOptions({ gfm: true, breaks: true });
function renderMarkdown(target, text) {
  target.innerHTML = DOMPurify.sanitize(marked.parse(noEmoji(text || "")), { ADD_ATTR: ["target"] });
  target.querySelectorAll("a").forEach(a => { a.target = "_blank"; a.rel = "noopener noreferrer"; });
  target.querySelectorAll("pre code").forEach(code => {
    try { hljs.highlightElement(code); } catch {}
    const pre = code.parentElement;
    const btn = el("button", { class: "copy-btn", type: "button", text: "Copy" });
    btn.onclick = async () => {
      try { await navigator.clipboard.writeText(code.innerText); btn.textContent = "Copied"; }
      catch { btn.textContent = "Select & copy"; }
      setTimeout(() => (btn.textContent = "Copy"), 1500);
    };
    pre.append(btn);
  });
  sourceChips(target);
}

// Company answers end with "Sources: [1] Company website: /hours · Dec 22, 2026 · [2] Handbook ...".
// Show that as small chips: where it came from, with the date on hover; a tap opens the Company Brain.
const SRC_ICONS = [[/^company website|^the web/i, "globe"], [/^handbook/i, "book"], [/^document/i, "doc"], [/interview|^the owner/i, "chat"],
                   [/announcement/i, "bell"], [/team member|team example/i, "team"]];
function sourceChips(target) {
  const ps = target.querySelectorAll(":scope > p");
  const p = ps[ps.length - 1];
  const raw = p?.textContent.trim() || "";
  if (!/^Sources:\s*\[\d+\]/.test(raw)) return;
  const items = raw.replace(/^Sources:\s*/, "").split(/\s\u00b7\s(?=\[\d+\])/);
  const chips = items.map(it => {
    const m = /^\[(\d+)\]\s*(.*?)(?:\s\u00b7\s([A-Z][a-z]{2} \d{1,2}, \d{4}))?$/.exec(it.trim());
    if (!m) return null;
    const [, n, what, when] = m;
    const [kind, ...rest] = what.split(": ");
    const ic = (SRC_ICONS.find(([re]) => re.test(what)) || [, "memory"])[1];
    return el("button", { class: "src-chip", type: "button", title: `${what}${when ? " \u00b7 " + when : ""}`, onclick: () => openPanel("brain") },
      el("span", { class: "src-n", text: n }), icon(ic) || null, el("span", { class: "src-kind", text: kind }),
      rest.length ? el("span", { class: "src-where", text: rest.join(": ") }) : null);
  }).filter(Boolean);
  if (!chips.length) return;
  const walker = document.createTreeWalker(target, NodeFilter.SHOW_TEXT);  // [1] in the answer -> a small numbered dot
  const hits = [];
  for (let n = walker.nextNode(); n; n = walker.nextNode()) if (/\[\d+\]/.test(n.nodeValue) && !n.parentElement.closest("pre, code, p:last-of-type ~ *")) hits.push(n);
  for (const n of hits) {
    const frag = document.createDocumentFragment();
    n.nodeValue.split(/(\[\d+\])/).forEach(part => {
      const m = /^\[(\d+)\]$/.exec(part);
      frag.append(m && +m[1] <= chips.length ? el("sup", { class: "cite", text: m[1] }) : document.createTextNode(part));
    });
    n.replaceWith(frag);
  }
  p.replaceWith(el("div", { class: "src-row", "aria-label": "Where this answer came from" },
    el("span", { class: "src-label", text: "From" }), ...chips));
}

// ---------- Theme / look ----------
function applySettings(s) {
  state.settings = s;
  const root = document.documentElement;
  const legacy = ["#7c3aed", "#6d5dfc"];  // the old violet default becomes the business blue
  root.style.setProperty("--accent", !s.accent_color || legacy.includes(s.accent_color) || ["#2f6bff", "#5b6cff"].includes(s.accent_color) ? "#4c8dff" : s.accent_color);
  if (s.theme === "light" || s.theme === "dark") root.dataset.theme = s.theme; else delete root.dataset.theme;
  root.dataset.font = s.font_size || "medium";
  root.dataset.chatStyle = s.chat_style || "bubbles";
  root.dataset.fontFamily = s.font_family || "system";
  root.dataset.density = s.density || "comfortable";
  root.dataset.corners = s.corners || "round";
  root.dataset.msgWidth = s.message_width || "normal";
  root.classList.toggle("no-greeting", s.home_greeting === false);
  root.classList.toggle("no-suggestions", s.home_suggestions === false);
  root.classList.toggle("no-details", s.answer_details === false);
  root.classList.toggle("no-ratings", s.answer_ratings === false);
  root.classList.toggle("calm", !!s.reduce_motion || matchMedia("(prefers-reduced-motion: reduce)").matches);
  const hiddenPages = new Set(s.menu_hidden || []);
  document.querySelectorAll('.main-nav .nav-btn[data-panel]').forEach(b => b.classList.toggle("user-hidden", hiddenPages.has(b.dataset.panel)));
  const dark = s.theme === "dark" || (s.theme !== "light" && matchMedia("(prefers-color-scheme: dark)").matches);
  $("#hljs-dark").disabled = !dark;
  $("#hljs-light").disabled = dark;
  const name = s.assistant_name || "Roxxe";
  $("#brand-name").textContent = name;
  document.querySelectorAll(".assistant-name").forEach(n => (n.textContent = name));
  $("#input").placeholder = document.body.classList.contains("tile") ? `Message ${name}…` : state.businessPlaceholder || "Ask me anything...";
  document.title = name;
}

// ---------- Status ----------
function applyStatus(st) {
  state.status = st;
  if (st.settings) applySettings(st.settings);
  const pc = st.pc || {};
  const pill = $("#pill-pc");
  const local = pc.pc_name && st.settings && st.answering_source === "pc";
  const [cls, label] = pc.connected ? ["ok", local ? "Ready" : `${pc.pc_name} connected`]
    : pc.paired ? ["warn", "Computer offline"] : ["", "No computer paired"];
  pill.replaceChildren(el("span", { class: "dot " + cls }), el("span", { text: label }));
  $("#side-dot").className = "dot " + cls;
  $("#side-conn").textContent = pc.connected ? "Connected" : pc.paired ? "Offline" : "Not paired";
  $("#side-sub").textContent = pc.connected ? (st.answering_model || "Local AI") : "";
  $("#pill-watch").classList.toggle("hidden", !st.watch_mode);
  $("#pill-paused").classList.toggle("hidden", !st.paused);
  const pause = $("#pause-btn");
  pause.replaceChildren(icon(st.paused ? "play" : "pause"), el("span", { text: st.paused ? "Resume everything" : "Pause everything" }));
  pause.classList.toggle("on", !!st.paused);
  $("#sb-model").textContent = st.answering_source === "pc"
    ? `${st.answering_model} on your computer`
    : `Backup model on the Pi (${st.answering_model})`;
  $("#sb-memory").textContent = st.memory_paused ? "Memory paused" : (st.encrypted ? "Memory encrypted" : "Memory on");
}

// ---------- WebSocket ----------
function connect() {
  const proto = location.protocol === "https:" ? "wss" : "ws";
  const ws = new WebSocket(`${proto}://${location.host}/ws`);
  state.ws = ws;
  ws.onopen = () => {
    state.reconnectDelay = 1000;
    const id = state.pendingWatch || state.conversationId;  // keep following the chat on screen (after reconnects too)
    if (id) ws.send(JSON.stringify({ type: "watch", conversation_id: id }));
    state.pendingWatch = null;
  };
  ws.onmessage = ev => handleEvent(JSON.parse(ev.data));
  ws.onclose = ev => {
    if (ev.code === 4401) { location.href = "/login"; return; }
    $("#sb-model").textContent = "Reconnecting";
    if (state.busy) finishTurn();
    setTimeout(connect, state.reconnectDelay);
    state.reconnectDelay = Math.min(state.reconnectDelay * 2, 10000);
  };
}
function send(obj) {
  if (state.ws && state.ws.readyState === 1) { state.ws.send(JSON.stringify(obj)); return true; }
  toast("Not connected to Roxxe yet. Trying again…");
  return false;
}

// ---------- Messages ----------
function hideEmpty() { $("#empty-state")?.classList.add("hidden"); }
function scrollDown(force = false) {
  const m = $("#messages");
  if (force || m.scrollHeight - m.scrollTop - m.clientHeight < 160) m.scrollTop = m.scrollHeight;
}

function addUserMessage(text, uploads = []) {
  hideEmpty();
  const bubble = el("div", { class: "bubble" });
  if (uploads.length) {
    const wrap = el("div", { class: "user-uploads" });
    for (const u of uploads) {
      if ((u.mime || "").startsWith("image/")) wrap.append(el("img", { src: `/api/uploads/${u.id}/file`, alt: u.filename }));
      else wrap.append(el("span", { class: "file-pill" }, icon("file"), u.filename));
    }
    bubble.append(wrap);
  }
  bubble.append(text);
  const node = el("div", { class: "msg user" }, bubble);
  $("#messages").append(node);
  scrollDown(true);
}

function newAssistantMessage() {
  hideEmpty();
  const extras = el("div", { class: "extras" });
  const steps = el("div", { class: "steps" });
  extras.append(steps);
  const content = el("div", { class: "content typing" });
  const meta = el("div", { class: "meta-line" });
  const bubble = el("div", { class: "bubble" }, extras, content, meta);
  const node = el("div", { class: "msg assistant" }, bubble);
  $("#messages").append(node);
  const msg = { node, extras, steps, content, meta, text: "", tools: {}, rendered: 0 };
  state.current = msg;
  scrollDown(true);
  return msg;
}

let renderTimer = null;
function scheduleRender(msg) {
  // each bubble has its own timer (a lesson and a side question can be typing at the same time)
  if (msg._timer) return;
  msg._timer = setTimeout(() => { msg._timer = null; renderMarkdown(msg.content, msg.text); msg.content.classList.add("typing"); scrollDown(); }, 50);

}

const TOOL_LABELS = {
  web_search: ["Searching the web", "Searched the web"], fetch_web_page: ["Reading a web page", "Read a web page"],
  generate_image: ["Making an image", "Made an image"], get_screen: ["Looking at your screen", "Looked at your screen"],
  read_screen_text: ["Reading the text on screen", "Read the text on screen"], list_windows: ["Checking open windows", "Checked open windows"],
  get_active_window: ["Checking the active window", "Checked the active window"], get_ui_elements: ["Reading the buttons", "Read the buttons"],
  find_ui_element: ["Finding it on screen", "Found it on screen"], list_folder: ["Looking in a folder", "Looked in a folder"],
  read_file: ["Reading a file", "Read a file"], search_files: ["Searching your files", "Searched your files"],
  rename_file: ["Renaming a file", "Renamed a file"], move_file: ["Moving a file", "Moved a file"],
  ghost_move: ["Pointing with my cursor", "Pointed with my cursor"], ghost_highlight: ["Highlighting", "Highlighted"],
  ghost_inspect: ["Checking under my cursor", "Checked under my cursor"], ghost_hide: ["Hiding my cursor", "Hid my cursor"],
  teach_step: ["Showing you the next step", "Showed you a step"], click: ["Clicking", "Clicked"], type_text: ["Typing", "Typed"],
  press_keys: ["Pressing keys", "Pressed keys"], scroll: ["Scrolling", "Scrolled"], remember: ["Saving to memory", "Saved to memory"],
  forget: ["Forgetting", "Forgot"], view_image: ["Looking at your image", "Looked at your image"],
};
const stepText = (name, done, caption) => !done && caption ? caption : (TOOL_LABELS[name] || [name, name])[done ? 1 : 0];
const fmtMs = ms => ms == null ? "" : ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;

function imageCard(img) {
  const wrap = el("div", { class: "gen-image" });
  const image = el("img", { src: img.url, alt: img.prompt, loading: "lazy" });
  image.onclick = () => openImageViewer(img);
  const dl = el("a", { class: "icon-btn", href: img.url + "?download=true", download: `click-image-${img.id}.png`, title: "Download" });
  dl.append(icon("download"));
  wrap.append(image, el("div", { class: "actions" }, dl,
    ib("refresh", "Regenerate", () => { if (send({ type: "regenerate_image", image_id: img.id })) toast("Regenerating with a new seed"); }),
    el("span", { class: "seed", text: `seed ${img.params?.seed ?? "?"}` })));
  return wrap;
}

// a real picture that goes with an answer (a diagram, a map, an animal...): tap it to see it big
function pictureCard(pic) {
  const img = el("img", { src: pic.url, alt: pic.caption || "Picture", loading: "lazy" });
  img.onclick = () => {
    openPanel("gallery");
    $("#panel-title").textContent = pic.caption || "Picture";
    $("#panel-content").replaceChildren(el("div", { class: "viewer" }, el("img", { src: pic.url, alt: pic.caption || "" }),
      el("p", { text: `${pic.caption || ""} (from ${pic.source || "the web"})` }),
      pic.page ? el("div", { class: "row" }, el("a", { class: "btn", href: pic.page, target: "_blank", rel: "noopener noreferrer" }, "Read more")) : null));
  };
  const credit = pic.page ? el("a", { href: pic.page, target: "_blank", rel: "noopener noreferrer", text: `from ${pic.source || "the web"}` })
                          : el("span", { text: `from ${pic.source || "the web"}` });
  return el("figure", { class: "answer-picture" }, img, el("figcaption", {}, el("span", { text: pic.caption || "" }), credit));
}

const progressCards = {};
function handleEvent(ev) {
  // a question asked during a lesson gets its own bubble: its words never mix into the lesson's
  if (ev.side) {
    state.sides = state.sides || {};
    const keep = state.current;
    let m = state.sides[ev.side];
    if (!m) { m = state.sides[ev.side] = newAssistantMessage(); }
    state.current = m;
    try { return handleEvent({ ...ev, side: undefined }); } finally { state.current = keep; }
  }
  if (ev.type === "side_start") {
    state.sides = state.sides || {};
    const keep = state.current;
    addUserMessage(ev.question || "", []);
    state.sides[ev.side] = newAssistantMessage();
    state.current = keep;
    return;
  }
  if (ev.type === "side_done") {
    const m = (state.sides || {})[ev.side];
    if (m) { clearTimeout(m._timer); m._timer = null; renderMarkdown(m.content, m.text || "_(no answer)_"); m.content.classList.remove("typing"); delete state.sides[ev.side]; }
    return;
  }
  const msg = state.current;
  switch (ev.type) {
    case "status": applyStatus(ev); break;
    case "preview": showPreview(ev); break;
    case "conversation":
      state.conversationId = ev.id; loadConversations(); break;
    case "live_turn": {
      // an answer that started in the small chat and is still coming in: pick it up right where it is
      if (ev.conversation_id !== state.conversationId) break;
      const last = [...document.querySelectorAll("#messages .msg")].pop();
      const hasQ = last && last.classList.contains("user");
      if (!hasQ) addUserMessage(ev.question, []);
      const a = newAssistantMessage();
      a.text = ev.answer || "";
      for (const t of ev.tools || []) if (t.status === "running") a.steps.append(el("div", { class: "step" }, icon("spark"), t.caption || t.name));
      state.current = a; state.busy = true;
      $("#send-btn").classList.add("hidden"); $("#stop-btn").classList.remove("hidden");
      scheduleRender(a);
      break;
    }
    case "token":
      if (!msg) return;
      msg.text += ev.text; scheduleRender(msg); break;
    case "choices": {  // Roxxe asks something: tap an answer (or just type one)
      const box = el("div", { class: "choices" });
      for (const label of ev.options || []) {
        const b = el("button", { class: "choice", type: "button" }, label);
        b.addEventListener("click", () => {
          box.querySelectorAll("button").forEach(x => { x.disabled = true; });
          b.classList.add("picked");
          submit(label);
        });
        box.append(b);
      }
      if (msg) msg.content.after(box); else $("#messages").append(box);  // under the question
      scrollDown(); break;
    }
    case "toast": showToast(ev); break;
    case "asking": if (panelOpen !== "control") toast(`${ev.name} is nearby and ready to join a team. Open the Control Center.`, 9000, "team"); break;
    case "left_team": if (panelOpen !== "control") toast(`${ev.name} started Roxxe over and is off your team. Open the Control Center.`, 9000, "team"); break;
    case "connectors_changed": if (panelOpen === "plugins") openPanel("plugins"); break;
    case "notice":
      (msg ? msg.extras : $("#messages")).append(el("div", { class: "notice" + (ev.icon ? " n-" + ev.icon : "") }, icon(ev.icon || "info"), ev.text)); scrollDown(); break;
    case "tool": {
      if (!msg) return;
      let step = msg.tools[ev.name];
      if (!step || (ev.status === "running" && step.dataset.status !== "running")) {
        step = el("div", { class: "step" });
        step._t0 = performance.now();
        msg.tools[ev.name] = step;
        msg.steps.append(step);
      }
      step.dataset.status = ev.status;
      step.className = "step" + (ev.status === "failed" ? " failed" : "");
      if (ev.status === "running") {
        step.replaceChildren(el("span", { class: "spin" }), el("span", { text: stepText(ev.name, false, ev.caption) }));
      } else if (ev.status === "failed") {
        step.replaceChildren(icon("alert"), el("span", { text: `${stepText(ev.name, false)} failed: ${ev.error || ""}` }));
      } else {
        const took = fmtMs(Math.round(performance.now() - step._t0));
        const okI = icon("check"); okI.classList.add("ok-i");
        step.replaceChildren(okI, el("span", { text: `${stepText(ev.name, true)}  ·  ${took}` }));
      }
      scrollDown();
      break;
    }
    case "confirm_request": {
      const target = msg ? msg.extras : $("#messages");
      const labels = { once: "Allow once", task: "Allow for this chat", deny: "Deny" };
      const card = el("div", { class: "card confirm", id: `confirm-${ev.id}` },
        el("div", { class: "card-title" }, icon("lock"), ev.title),
        ev.detail ? el("div", { class: "card-detail", text: ev.detail }) : null,
        el("div", { class: "actions" }, ev.options.map(o => el("button", {
          class: "btn small" + (o === "once" ? " primary" : ""), type: "button", text: labels[o],
          onclick: () => send({ type: "confirm", id: ev.id, decision: o }),
        }))));
      target.append(card); scrollDown(true);
      break;
    }
    case "confirm_resolved": {
      const card = $(`#confirm-${ev.id}`);
      if (card) card.replaceWith(el("div", { class: "notice",
        text: ev.decision === "deny" ? "You said no." : (ev.decision === "task" ? "Allowed for this chat." : "Allowed once.") }));
      break;
    }
    case "image_progress": {
      let card = progressCards[ev.job_id];
      if (!card) {
        if (["done", "failed", "cancelled"].includes(ev.status)) break;
        const bar = el("div", { class: "progress indeterminate" }, el("div"));
        const label = el("div", { class: "item-sub grow", text: "Starting" });
        const cancel = el("button", { class: "btn small", type: "button", text: "Cancel",
          onclick: () => send({ type: "cancel_image", job_id: ev.job_id }) });
        card = el("div", { class: "card" }, el("div", { class: "card-title" }, icon("image"), "Making an image"),
          el("div", { class: "card-detail", text: ev.prompt || "" }), bar, el("div", { class: "row" }, label, cancel));
        card._bar = bar; card._label = label;
        progressCards[ev.job_id] = card;
        (msg ? msg.extras : $("#messages")).append(card);
      }
      if (ev.status === "done" || ev.status === "cancelled" || ev.status === "failed") {
        if (ev.status !== "done") card.replaceWith(el("div", { class: "notice",
          text: ev.status === "cancelled" ? "Image cancelled." : `Image failed: ${ev.error || ""}` }));
        else card.remove();
        delete progressCards[ev.job_id];
      } else if (ev.total) {
        card._bar.classList.remove("indeterminate");
        card._bar.firstChild.style.width = `${Math.round((ev.step / ev.total) * 100)}%`;
        card._label.textContent = `Step ${ev.step} of ${ev.total}`;
      } else if (ev.status) {
        card._label.textContent = ev.status === "loading_model" ? "Loading the image model (the first time takes a few minutes)" : "Working";
      }
      scrollDown();
      break;
    }
    case "image":
      (msg ? msg.extras : $("#messages")).append(imageCard(ev.image)); scrollDown(true); break;
    case "picture":
      (msg ? msg.extras : $("#messages")).append(pictureCard(ev.picture)); scrollDown(true); break;
    case "web_results": {
      if (!msg) return;
      const det = el("details", { class: "sources" }, el("summary", {}, icon("globe"), `Searched the web for “${ev.query}” · ${ev.results.length} sources`),
        ev.results.map(r => el("a", { href: r.url, target: "_blank", rel: "noopener noreferrer", text: r.title || r.url })));
      msg.extras.append(det);
      break;
    }
    case "memory_saved":
      for (const f of ev.facts || []) toast(`Remembered: ${f.text}`, 3500, "memory");
      break;
    case "memory_forgotten":
      toast(ev.facts?.length ? `Forgot ${ev.facts.length} thing(s)` : "Nothing matching was saved", 3500, "memory");
      break;
    case "activity":
      if (panelOpen === "activity") renderActivityRow(ev.entry, true);
      break;
    case "paired":
      toast(`Paired with ${ev.pc_name}`, 3500, "check"); if (panelOpen === "settings") openPanel("settings"); break;
    case "error":
      (msg ? msg.extras : $("#messages")).append(el("div", { class: "notice" }, icon("alert"), ev.message));
      break;
    case "done": finishTurn(ev); break;
  }
}

function finishTurn(ev = {}) {
  const msg = state.current;
  if (msg && /You passed|you passed the test|\u2705 \*\*(Right|Perfect|All three)/.test(msg.text || "")) confetti(/You passed/.test(msg.text) ? 160 : 60);
  if (msg && ev.final_text) msg.text = ev.final_text;  // the answer was tidied at the end (a cut-off sentence removed)
  if (msg) {
    clearTimeout(msg._timer); msg._timer = null;
    renderMarkdown(msg.content, msg.text || (Object.keys(msg.tools).length || msg.extras.children.length ? "" : "_(no answer)_"));
    msg.content.classList.remove("typing");
    if (ev.source) {
      const where = ev.source === "pi" ? "backup model on the Pi" : "";
      msg.meta.append(el("span", { class: ev.source === "pi" ? "warnish" : "", text: [ev.model, where, fmtMs(ev.ms)].filter(Boolean).join("  ·  ") }));
    }
    if (!ev.stopped && typeof addRating === "function") addRating(msg, state.conversationId);
  }
  state.current = null;
  state.busy = false;
  $("#send-btn").classList.remove("hidden");
  $("#stop-btn").classList.add("hidden");
  $("#input").focus();
}

// ---------- Sending ----------
async function submit(text) {
  text = text.trim();
  if (text && state.busy) {
    // while Roxxe works: "stop", "next", "back", or a question about the lesson step still get through
    if (send({ type: "command", text, conversation_id: state.incognito ? null : state.conversationId })) {
      $("#input").value = ""; autosize();
      toast(/^(ok(ay)?[, ]+)?(stop|cancel|never ?mind|enough)/i.test(text) ? "Stopping" : "Got it");
    }
    return;
  }
  if ((!text && !state.uploads.length) || state.busy) return;
  const uploads = state.uploads.slice();
  if (!send({ type: "send", text: text || "(see attachment)", conversation_id: state.incognito ? null : state.conversationId,
              uploads: uploads.map(u => u.id), incognito: state.incognito })) return;
  document.getElementById("typing-preview")?.classList.add("hidden");
  addUserMessage(text, uploads);
  state.uploads = []; renderAttachments();
  $("#input").value = ""; autosize();
  state.busy = true;
  $("#send-btn").classList.add("hidden");
  $("#stop-btn").classList.remove("hidden");
  newAssistantMessage();
}

async function uploadFiles(files) {
  for (const file of files) {
    const fd = new FormData();
    fd.append("file", file);
    try {
      const res = await api("/api/uploads", { method: "POST", body: fd });
      state.uploads.push({ ...res, preview: res.is_image ? URL.createObjectURL(file) : null });
      renderAttachments();
    } catch (e) { toast(`Couldn't upload ${file.name}: ${e.message}`); }
  }
}
function renderAttachments() {
  const box = $("#attachments");
  box.replaceChildren(...state.uploads.map((u, i) => el("span", { class: "attachment" },
    u.preview ? el("img", { src: u.preview, alt: "" }) : icon("file"), u.filename,
    ib("x", "Remove", () => { state.uploads.splice(i, 1); renderAttachments(); }))));
}

function autosize() {
  const t = $("#input");
  t.style.height = "auto";
  t.style.height = Math.min(t.scrollHeight, innerHeight * 0.4) + "px";
}

// ---------- Conversations ----------
async function loadConversations(q = $("#conv-search").value) {
  try {
    state.conversations = await api(`/api/conversations?limit=${q ? 12 : 6}` + (q ? `&q=${encodeURIComponent(q)}` : ""));
  } catch { return; }
  const list = $("#conv-list");  // (older layouts) recent chats now live on the Chats page, opened from the side menu
  if (list) list.replaceChildren(...state.conversations.slice(0, q ? 12 : 5).map(c => {
    const node = el("div", { class: "conv" + (c.id === state.conversationId ? " active" : ""), role: "button", tabindex: "0" },
      el("span", { class: "conv-title", text: plainTitle(c.title) }),
      el("span", { class: "conv-actions" },
        ib("pencil", "Rename", e => { e.stopPropagation(); renameConversation(c); }),
        ib("trash", "Delete", e => { e.stopPropagation(); deleteConversation(c); })));
    node.onclick = () => openConversation(c.id);
    node.onkeydown = e => { if (e.key === "Enter") openConversation(c.id); };
    return node;
  }), el("button", { class: "conv-all", type: "button", onclick: () => openPanel("chats") },
    q ? `See all results for “${q}”` : "All chats", icon("arrow-right")));
  $("#nav-chats")?.classList.remove("hidden");
  const cur = state.conversations.find(c => c.id === state.conversationId);
  $("#chat-title").textContent = state.incognito ? "Incognito chat (nothing is saved)" : (cur ? plainTitle(cur.title) : "New chat");
}

// the app (small chat -> "Full chat") opens a chat here, including one whose answer is still coming in
window.roxxeOpen = async (id) => {
  if (!id) return;
  state.busy = false;
  await openConversation(Number(id));
  if (state.ws && state.ws.readyState === 1) state.ws.send(JSON.stringify({ type: "watch", conversation_id: Number(id) }));
  else state.pendingWatch = Number(id);
};

async function openConversation(id) {
  if (state.busy) { toast("Wait for the answer to finish, or press Stop."); return; }
  if (state.incognito) { $("#incognito").checked = false; setIncognito(false); }
  state.conversationId = id;
  closeSidebar();
  const msgs = await api(`/api/conversations/${id}/messages`);
  const box = $("#messages");
  box.querySelectorAll(".msg, .notice, .card").forEach(n => n.remove());
  hideEmpty();
  for (const m of msgs) {
    if (m.role === "user") addUserMessage(m.content, m.uploads || []);
    else {
      const a = newAssistantMessage();
      a.text = m.content;
      for (const t of m.meta.tools || []) { const okI = icon("check"); okI.classList.add("ok-i"); a.steps.append(el("div", { class: "step" }, okI, stepText(t.name, true))); }
      for (const img of m.images || []) a.extras.append(imageCard(img));
      for (const pic of m.meta.pictures || []) a.extras.append(pictureCard(pic));
      finishTurn({ source: m.meta.source, model: m.meta.model, ms: m.meta.ms });
    }
  }
  scrollDown(true);
  loadConversations();
}

function newChat() {
  if (state.busy) { toast("Wait for the answer to finish, or press Stop."); return; }
  if (state.conversationId) send({ type: "new_chat", previous_id: state.conversationId });
  if (state.incognito) send({ type: "end_incognito" });
  state.conversationId = null;
  $("#messages").querySelectorAll(".msg, .notice, .card").forEach(n => n.remove());
  $("#empty-state").classList.remove("hidden");
  closeSidebar();
  loadConversations();
  refreshFirstSteps();
  $("#input").focus();
}

async function renameConversation(c) {
  const title = prompt("Rename chat", c.title);
  if (title && title.trim()) { await api(`/api/conversations/${c.id}`, { method: "PATCH", body: { title } }); loadConversations(); }
}
async function deleteConversation(c) {
  if (!confirm(`Delete “${c.title}”? This removes the chat from history.`)) return;
  await api(`/api/conversations/${c.id}`, { method: "DELETE" });
  if (c.id === state.conversationId) newChat(); else loadConversations();
}

function setIncognito(on) {
  state.incognito = on;
  if (on) newChat();
  $("#chat-title").textContent = on ? "Incognito chat (nothing is saved)" : "New chat";
}

// ---------- Panels ----------
let panelOpen = null;
const WIDE_PANELS = new Set(["memory", "permissions", "team", "academy", "brain", "control", "home", "try", "features", "bots", "gallery", "plugins", "activity", "settings", "rules", "value"]);
let panelGen = 0;
function openPanel(name) {
  // Each screen draws into its own fresh box. If you switch screens before a slow one finishes loading, the old one
  // can't draw over the new one any more (that was the "glitch"). Refreshing the screen you're on swaps in place,
  // without flashing "Loading".
  const panel = $("#panel"), same = panelOpen === name && !panel.classList.contains("hidden");
  const gen = ++panelGen;
  panelOpen = name;
  document.body.dataset.page = name;
  closeSidebar();
  panel.classList.remove("hidden");
  panel.classList.toggle("wide", WIDE_PANELS.has(name));
  document.querySelectorAll(".nav-btn").forEach(b => b.classList.toggle("active", b.dataset.panel === name));
  const inGroup = document.querySelector(`.nav-group.closed .nav-btn[data-panel="${CSS.escape(name)}"]`)?.closest(".nav-group");
  if (inGroup) {  // show where you are, and fold the other extra group so the menu stays short
    document.querySelectorAll(".nav-group:not(.closed)").forEach(g => { if (g !== inGroup && g.dataset.group !== "company" && !foldState["nav:" + g.dataset.group]) setNavGroup(g, false, false); });
    setNavGroup(inGroup, true, false);
  }
  document.querySelector(".main-nav .nav-btn.active")?.scrollIntoView({ block: "nearest" });
  const extra = (window.EXTRA_PANELS || {})[name];  // pages added in settings.js (Chats, Help, Privacy...)
  if (extra) panel.classList.toggle("wide", !!extra.wide);
  const titles = { team: "Team", academy: "Academy", control: "Control Center", home: "Home", try: "Things to try", gallery: "Gallery", memory: "Memory", permissions: "Permissions", plugins: "Connected apps", features: "All features", bots: "AI helpers", activity: "Activity log", settings: "Settings" };
  titles.brain = "Company Brain";
  titles.rules = "Rules & Training";
  titles.value = "Value report";
  titles.academy = state.business?.role === "owner" ? "My Company" : state.business?.role === "employee" ? "My Training" : "Welcome";
  $("#panel-title").textContent = titles[name] || extra?.title || name;
  const content = $("#panel-content");
  const host = el("div", { class: "panel-host" + (same ? "" : " entering") });
  if (!same) content.replaceChildren(el("div", { class: "skeleton" }, el("i"), el("i"), el("i", { class: "short" })));
  clearInterval(controlTimer); clearInterval(hubTimer); if (typeof rulesTimer !== "undefined") clearInterval(rulesTimer);
  const render = { brain: renderBrain, team: renderTeam, academy: renderAcademy, control: renderControl, home: renderHome, try: renderTry, gallery: renderGallery, memory: renderMemory, permissions: renderPermissions, plugins: renderPlugins, features: renderFeatures, bots: renderBots, activity: renderActivity, settings: renderSettings, rules: renderRules, value: renderValue }[name] || extra?.render;
  const keep = same ? content.scrollTop : 0;
  Promise.resolve().then(() => render(host)).then(() => {
    if (gen !== panelGen) return;  // you've already opened something else
    content.replaceChildren(host);
    if (same) content.scrollTop = keep;
    requestAnimationFrame(() => host.classList.remove("entering"));
    if (!same) countUp(host);
  }, e => { if (gen === panelGen) content.replaceChildren(el("div", { class: "notice" }, icon("alert"), e.message)); });
}
function closePanel() { $("#panel").classList.add("hidden"); panelOpen = null; delete document.body.dataset.page;
  document.querySelectorAll(".nav-btn.active").forEach(b => b.classList.remove("active"));
  if (typeof refreshFirstSteps === "function") refreshFirstSteps(); }
const section = (title, help, ...children) => el("div", { class: "section" }, el("h3", { text: title }), help ? el("p", { class: "help", text: help }) : null, ...children);
// One tidy drop-down style for every page: a rounded group of rows; click a row and it opens. What you open stays open.
const foldState = (() => { try { return JSON.parse(localStorage.getItem("roxxe_folds")) || {}; } catch { return {}; } })();
const fold = (key, { ic, title, sub, right, open = false, tone }, ...kids) => {
  const d = el("details", { class: "fold" + (tone ? " " + tone : ""), "data-fold": key },
    el("summary", {}, ic ? el("span", { class: "fold-ic" }, icon(ic)) : null,
      el("span", { class: "fold-text" }, el("b", { text: title }), sub ? el("small", { text: sub }) : null),
      right == null || right === "" ? null : right instanceof Node ? right : el("span", { class: "fold-right", text: String(right) }),
      el("i", { class: "fold-chev", "aria-hidden": "true" })),
    el("div", { class: "fold-body" }, ...kids.filter(Boolean)));
  d.open = foldState[key] ?? open;
  d.querySelector("summary").addEventListener("click", () => {  // only a real click is remembered, not a search opening things
    foldState[key] = !d.open;
    try { localStorage.setItem("roxxe_folds", JSON.stringify(foldState)); } catch {}
  });
  return d;
};
const folds = (title, ...rows) => {
  rows = rows.flat().filter(Boolean);
  return rows.length ? el("section", { class: "folds" }, title ? el("h3", { class: "folds-title", text: title }) : null, el("div", { class: "folds-box" }, ...rows)) : null;
};
const plural = (n, one, many = one + "s") => `${n} ${n === 1 ? one : many}`;
const switchRow = (label, checked, onchange) => {
  const input = el("input", { type: "checkbox" });
  input.checked = !!checked;
  input.onchange = () => onchange(input.checked, input);
  return el("label", { class: "switch-row" }, input, el("span", { class: "switch" }), el("span", { text: label }));
};


// ---------- All features (every one, big or small; tap one to try it) ----------
const FEATURES = [
  ["Chat & smarts", [
    ["Private AI chat", "Runs on this Mac: nothing goes to a cloud AI", "explain how a rainbow forms"],
    ["Fast first words", "Quick answers start in under a second", null],
    ["Understands typos & texting", "“wats the wether”, “u”, “pls” all work", null],
    ["Asks when something's missing", "Tap-to-answer choices instead of guessing", "remind me to call mom"],
    ["Follow-ups", "“again”, “this one too”, “one more time”, “more” repeat your last command", null],
    ["Exact math with steps", "Algebra, calculus, percentages (a real math engine)", "solve 2x + 5 = 17 step by step"],
    ["Calendar & time math", "“what time is it in Tokyo”, “what day is 3 days after Friday”", "what time is it in tokyo"],
    ["Up-to-date answers", "Looks things up on the web for news, prices, scores", "what's the latest iphone"],
    ["Fact checks", "Double-checks facts that change over time", null],
    ["Personality styles", "Casual, professional, teacher, funny...", "be more casual"],
    ["Kind replies", "“I'm stressed / bored / tired” gets support and options", "i'm stressed"],
    ["Corrections", "Say “that's wrong” and it remembers the right answer", null],
    ["Skills", "Expert modes for Excel, coding, writing, business, video, research, troubleshooting", "what skills do you have"],
    ["Make your own skill", "Describe it; you review it before it's saved", "make a skill that helps me write song lyrics"],
  ]],
  ["Big jobs", [
    ["Multi-step tasks", "Plans the steps, shows the plan, then does each one", "find 5 plumbers in st paul and draft emails asking for a quote"],
    ["Lists from the web", "Real businesses, products, places", "find 8 coffee shops in duluth"],
    ["YouTuber finder", "Channels with real subscriber counts", "find youtubers who make cooking videos under 50k subscribers"],
    ["Email drafts in bulk", "One personal draft per person, never sent", null],
    ["Spreadsheets", "Puts lists into a spreadsheet file", "compare 5 budget laptops and put them in a spreadsheet"],
    ["Plans & itineraries", "Writes it and saves it as a note", "plan a 3 day trip to chicago and save it as a note"],
    ["Research briefs", "With sources", "research electric cars for me"],
    ["Moving info between apps", "“take the emails from Mail and put them in a spreadsheet”", null],
  ]],
  ["Music", [
    ["Play anything", "Songs, artists, albums, genres, your playlists", "play some jazz"],
    ["Whole-artist shuffle", "All of an artist's top songs, shuffled", "play boywithuke"],
    ["Apple Music mixes", "Heavy Rotation, Get Up!, Chill, your station...", "play my heavy rotation"],
    ["Controls", "Skip, back, replay, pause, louder, quieter", "skip this one"],
    ["Spotify", "Plays in Spotify when the plugin is on", null],
  ]],
  ["Your Mac", [
    ["Open & close apps", "“open safari”, “close all my apps” (asks first)", "open safari"],
    ["Settings", "Volume, brightness, dark mode, Wi-Fi, Night Shift", "turn on dark mode"],
    ["Files", "Find files by meaning, recover deleted ones, find duplicates", "find my resume"],
    ["Make files", "Notes, text files, spreadsheets", "make a note called groceries"],
    ["Organize downloads", "Tidies folders (asks first, can be undone)", null],
    ["Screenshots", "Saves to your Desktop", "take a screenshot"],
    ["Keyboard shortcuts", "New tab, undo, copy, paste... in any app", null],
    ["Move windows", "To the other screen, side by side", null],
    ["Mac expert", "Your specs, storage, battery health", "tell me about my mac"],
    ["Why is it slow?", "What's using the processor and memory", "why is my mac so slow"],
    ["Mistake check", "“is it safe to delete...?” rates the risk", "is it safe to empty the trash"],
    ["Backups", "Is Time Machine working? What should I back up?", "what should I back up"],
    ["Offline status", "What works without internet", "am I offline"],
    ["Undo", "Takes back the last thing Roxxe did", "undo that"],
  ]],
  ["Your screen", [
    ["What's on my screen", "Names the app and window, then sums it up", "what's on my screen"],
    ["Explain my screen", "Plain-language explanation", "explain what I'm looking at"],
    ["What does this button do", "Explains the control under your mouse", null],
    ["Translate the screen", "Any window into another language", "translate my screen to spanish"],
    ["Summaries", "Articles, videos (with captions), documents", "summarize this page"],
    ["Pointing", "“where is the share button?” and the orb points at it", null],
    ["Screen tasks", "Does jobs on your screen step by step: reads the buttons as a numbered list, clicks, checks it worked (buy/pay buttons are always yours)", "click the Images tab"],
    ["Quick recipes", "Search any site, new tab, go back, folders, Calculator, “in Safari, …”, find on this page", "search youtube for lofi music"],
    ["Pop-up rescue", "Explains confusing pop-ups and which button to press", null],
  ]],
  ["Learning", [
    ["Guided lessons", "Points at each step on your real screen; you click", "show me how to make a new folder"],
    ["Terminal lessons", "Learn commands by typing them yourself", null],
    ["Courses", "5-lesson courses with practice tasks and progress", "teach me excel"],
    ["Homework help", "Real school worksheets (PDFs, web pages, docs): skips the directions, fills blanks, answers a/b/c parts, looks up “Research Online” questions, says what to screenshot or draw", "do my homework"],
    ["Flashcards & practice tests", "Made from whatever's on screen", "make flashcards from this page"],
    ["College-level math", "Step by step", null],
    ["Learning timeline", "Courses, projects and skills you've finished", "show my learning timeline"],
  ]],
  ["Productivity", [
    ["Reminders & timers", "“remind me at 5”, “set a 10 minute timer”", "set a timer for 10 minutes"],
    ["Alarms", "“set an alarm for 7”, “wake me up at 6:30”", null],
    ["Focus timer", "Hides distractions, nudges you back, notification when it starts and ends", "help me focus for 25 minutes"],
    ["Routines", "“every morning at 8 open mail and calendar”", null],
    ["Shortcuts", "“when I say work setup, open Slack and Mail”", null],
    ["Workflow library", "Ready-made workflows to add with one tap", "what workflows are there"],
    ["Share workflows", "Export a shortcut file; import with a review first", null],
    ["Projects", "Track goals and notes; “where did I leave off?”; next steps", "my projects"],
    ["Recommendations", "What to do next, based on what you're working on", "what do you recommend"],
    ["Automation ideas", "Spots things you repeat", "what could you automate for me"],
    ["Work faster", "Where your time goes plus shortcuts for your apps", "how can I work faster"],
    ["Daily briefing", "Weather, calendar, to-dos", "good morning"],
    ["Real weather", "For your city", "what's the weather"],
    ["To-do offers", "“I need to email my teacher tomorrow” gets a reminder offer", null],
    ["Time report", "How you spent your time", "how did I spend my time this week"],
  ]],
  ["Messages & email", [
    ["Email drafts", "Opens a ready-to-send email in Mail (you press Send)", null],
    ["Texts", "Messages, always asks before sending", null],
    ["Gmail", "Check, search, draft and send after you say yes (plugin)", "check my email"],
    ["Call summaries", "Key points and to-dos after a call (only if you say yes)", null],
  ]],
  ["Shopping & jobs", [
    ["Coupons", "Finds codes and tries up to 5 at checkout", "find a coupon"],
    ["Cheaper prices", "“is there a cheaper version?”", null],
    ["Job applications", "Searches career sites and LinkedIn, writes cover letters, asks before Submit", null],
    ["Website helper", "Builds sites and tools in Safari; guides or does it", null],
    ["Simple coding", "Small programs, one-page sites and games; explains and fixes code", null],
  ]],
  ["Memory", [
    ["Remembers you", "“my dog's name is Biscuit”", null],
    ["Answers from memory", "Instant, even with typos", "what's my dog's name"],
    ["Screen memory", "“what was I working on yesterday?” (if turned on)", null],
    ["Organize memory", "Merges repeats and shows what it knows", "organize your memory"],
    ["Save to brain", "Save a page or note for later", null],
    ["Clipboard history", "“what did I copy?”", null],
    ["Browser history", "Find that website you visited", null],
  ]],
  ["Connected apps", [
    ["Gmail, Google Calendar", "Google sign-in in your browser", null],
    ["Slack, Notion, Discord", "Connect with your own key", null],
    ["Spotify, Reminders & Notes", "On this Mac", "what are my reminders"],
    ["Little plugins", "Coin flip, dice, decision maker, motivation, study break, ELI5, word counter, random number", "flip a coin"],
    ["Your own plugins", "A small file in Documents/Roxxe/Plugins", "what plugins do I have"],
  ]],
  ["Bots", [
    ["Make your own bots", "Little helpers that each do one job: say “make a bot that…” or use the Bots page", "make a bot that finds the top tech news every morning at 8"],
    ["Bot templates", "Study Buddy, News Scout, Price Watcher, Workout Coach, Homework Checker, Day Planner", null],
    ["Talk to a bot", "“@Study Buddy quiz me on fractions”, or click its mini orb next to Roxxe's", null],
    ["Scheduled bots", "“every friday at 5pm”: the bot runs by itself and tells you what it found", null],
    ["Mini orbs", "Hover over Roxxe's orb and your helpers slide out as little glass bubbles", null],
  ]],
  ["Roxxe itself", [
    ["The orb", "Peeks from the corner; click to ask", null],
    ["Talk to Roxxe", "Control + Space, or the mic; it talks back", null],
    ["Suggestions", "Helpful ideas; say “give me more suggestions” for lots", null],
    ["Fortune cookie", "When you open your computer", "open my fortune cookie"],
    ["Images", "Draw pictures on this Mac", "draw a cat in space"],
    ["Image gallery", "Everything it has drawn", null],
    ["Safety", "Asks before sending or deleting; Stop stops everything; never types passwords", null],
    ["Activity log", "Every action Roxxe took", null],
    ["Permissions", "Turn any ability on or off", null],
    ["Incognito chat", "Nothing saved", null],
  ]],
];
// What tapping each feature does. Every feature is one of three kinds you can see at a glance:
//   try  – puts an example in the chat box (you press send)      open – opens the page where it lives
//   auto – works by itself, nothing to tap
const FEATURE_TRY = {
  "Email drafts in bulk": "draft an email to each of my 3 teammates about Friday's meeting",
  "Moving info between apps": "take the emails from Mail and put them in a spreadsheet",
  "Organize downloads": "organize my downloads folder", "Keyboard shortcuts": "open a new tab",
  "Move windows": "put this window on the left half of the screen",
  "What does this button do": "what does this button do?", "Pointing": "where is the share button?",
  "Pop-up rescue": "what does this pop-up mean?", "Terminal lessons": "teach me the terminal",
  "College-level math": "what is the derivative of x^3 + 2x?", "Alarms": "set an alarm for 7am",
  "Routines": "every morning at 8 open mail and calendar", "Shortcuts": "when I say work setup, open Slack and Mail",
  "To-do offers": "I need to email my teacher tomorrow",
  "Email drafts": "write an email to my teacher asking for one more day on the project",
  "Texts": "text mom I'll be home at 6", "Cheaper prices": "is there a cheaper version of AirPods Pro?",
  "Job applications": "find part-time jobs for teens near me",
  "Website helper": "help me build a simple website for my lawn mowing business",
  "Simple coding": "make a simple number guessing game", "Remembers you": "remember my favorite color is blue",
  "Screen memory": "what was I working on yesterday?", "Save to brain": "save this page to my brain",
  "Clipboard history": "what did I copy?", "Browser history": "what websites did I visit today?",
  "Suggestions": "give me more suggestions",
};
const FEATURE_OPEN = { "Spotify": "plugins", "Gmail, Google Calendar": "plugins", "Slack, Notion, Discord": "plugins",
  "Bot templates": "bots", "Talk to a bot": "bots", "Scheduled bots": "bots", "Image gallery": "gallery",
  "Activity log": "activity", "Permissions": "permissions" };
const featureKind = (name, tryIt) => (tryIt || FEATURE_TRY[name]) ? "try" : FEATURE_OPEN[name] ? "open" : "auto";
const KIND_SVG = {
  try: '<svg viewBox="0 0 24 24"><path d="M8 5.5v13l10.5-6.5z" fill="currentColor"/></svg>',
  open: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M8 16 16 8M9 8h7v7"/></svg>',
  auto: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="m5.5 12.5 4 4 9-9"/></svg>',
  go: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round"><path d="m9 6 6 6-6 6"/></svg>' };
const kindMark = k => { const m = el("span", { class: "kind-mark" }); m.innerHTML = KIND_SVG[k]; return m; };
const KIND_TIP = { try: "Tap to try", open: "Tap to open", auto: "Works by itself, nothing to tap" };

// Roxxe for Business: features hidden in business mode (Settings > Extra features turns them back on)
const BUSINESS_HIDDEN = {
  "Play anything": "music", "Whole-artist shuffle": "music", "Apple Music mixes": "music", "Controls": "music",
  "Spotify": "music", "Spotify, Reminders & Notes": "", "Homework help": "homework", "College-level math": "homework",
  "Coupons": "shopping", "Cheaper prices": "shopping", "Job applications": "jobs", "Fortune cookie": "fortune",
  "Images": "images", "Image gallery": "images", "YouTuber finder": "youtubers", "Clipboard history": "history",
  "Browser history": "history",
};
async function renderFeatures(content) {
  const search = el("input", { class: "input", placeholder: "Search features…", autocomplete: "off" });
  const list = el("div", { class: "folds-box" });
  let hiddenKeys = new Set();
  try { const b = await api("/api/business"); if (b.business_mode) hiddenKeys = new Set(b.extras.filter(x => !x.on).map(x => x.key)); } catch (e) { /* show everything */ }
  const isHidden = name => hiddenKeys.has(BUSINESS_HIDDEN[name]);
  const total = FEATURES.reduce((n, [, items]) => n + items.filter(([n]) => !isHidden(n)).length, 0);
  const tryInBox = text => { closePanel(); const box = $("#input") || document.querySelector("textarea");
    if (box) { box.value = text; box.focus(); box.dispatchEvent(new Event("input")); } };
  const draw = () => {
    const q = search.value.trim().toLowerCase();
    list.replaceChildren(...FEATURES.map(([cat, items]) => {
      const shown = items.filter(([n, d]) => !isHidden(n) && (!q || (n + " " + d).toLowerCase().includes(q)));
      if (!shown.length) return null;
      const d = fold("feat:" + cat, { title: cat, right: shown.length }, el("div", { class: "feature-grid" }, ...shown.map(([name, desc, given]) => {
        const kind = featureKind(name, given), tryIt = given || FEATURE_TRY[name];
        const act = kind === "try" ? () => tryInBox(tryIt) : kind === "open" ? () => openPanel(FEATURE_OPEN[name]) : null;
        return el("div", {
          class: `perm feature kind-${kind}` + (act ? " can-try" : ""),
          title: desc + "\n" + (kind === "try" ? `Tap to try: “${tryIt}”` : KIND_TIP[kind]),
          onclick: act && document.body.classList.contains("tile") ? act : null },
          el("div", { class: "perm-text" }, el("strong", { text: name }), el("small", { text: desc })),
          act ? kindMark("go") : null,
          act ? el("button", { class: "btn", text: kind === "try" ? "Try it" : "Open", title: tryIt || "", onclick: act }) : null);
      })));
      if (q) d.open = true;
      return d;
    }).filter(Boolean));
    if (!list.children.length) list.append(el("p", { class: "folds-empty", text: "Nothing found. Try another word." }));
  };
  search.oninput = draw;
  search.placeholder = `Search ${total} features…`;
  const key = el("div", { class: "kind-key" }, el("span", {}, "Tap any feature with", kindMark("go"), "to try it"));
  content.replaceChildren(el("p", { class: "help", text: `Everything Roxxe can do: ${total} features. “Try it” puts an example in the chat box for you to send; “Open” takes you to where it lives; the rest work by themselves.` }), search, key, list);
  draw();
}

// ---------- Bots (your own little helpers; they also float as mini orbs around the orb) ----------
const DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const MISSION_LABELS = { chat: ["Assistant", "Talks it through with you: quizzes, coaching, advice"],
  research: ["Researcher", "Searches the web, reads the pages and writes a brief with sources"],
  leads: ["Client finder", "Works out who would buy from you and finds real businesses"],
  find: ["Finder", "Finds real places, products or events and lists them"],
  watch: ["Price watcher", "Checks prices and tells you where it's cheapest"] };
// a bot's avatar: a glossy sphere in its colour with a clean line icon for what it does
const botOrb = (b, size = 44) => el("div", { class: "agent", style: `--c:${b.color};--s:${size}px` },
  pathIcon(b.glyph_path, "agent-glyph"));
async function renderBots(content) {
  const d = await api("/api/bots");
  const refresh = () => renderBots(content);
  const ago = t => { if (!t) return "never"; const m = Math.round((Date.now() / 1000 - t) / 60);
    return m < 1 ? "just now" : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} d ago`; };
  const missionOf = b => MISSION_LABELS[b.mission] ? b.mission : "chat";
  const runBot = async (b, card) => {
    const out = card.querySelector(".bot-out");
    card.classList.add("running");
    out.replaceChildren(el("div", { class: "bot-thinking" }, el("i"), el("i"), el("i"), el("span", { text: `${b.name} is working` })));
    out.classList.remove("hidden", "collapsed");
    try {
      const r = await api(`/api/bots/${b.id}/run`, { method: "POST", body: {} });
      const md = el("div", { class: "md" }); renderMarkdown(md, r.text);
      out.replaceChildren(md, el("button", { class: "btn small", onclick: () => { closePanel(); openConversation(r.conversation_id); } }, icon("chat"), "Continue in its chat"));
      loadConversations && loadConversations();
    } catch (e) { out.replaceChildren(el("p", { class: "help", text: e.message })); }
    card.classList.remove("running");
  };
  const card = b => {
    const m = missionOf(b);
    const c = el("article", { class: "bot-card", style: `--c:${b.color}` },
      el("div", { class: "bot-head" }, el("span", { class: "hp-tile big" }, pathIcon(b.glyph_path || d.mission_glyphs[m]), el("i", { class: "hp-dot", style: `background:${b.color}` })),
        el("div", { class: "bot-title" }, el("b", { text: b.name }),
          el("span", { class: "bot-kind-label" }, pathIcon(d.mission_glyphs[m]), MISSION_LABELS[m][0])),
        el("span", { class: "bot-status" + (b.schedule ? " on" : "") }, el("i"), b.schedule ? "Scheduled" : "On demand")),
      el("p", { class: "bot-job", text: b.job }),
      el("div", { class: "bot-meta" },
        el("span", {}, icon("clock"), b.when),
        el("span", {}, icon("activity"), b.runs ? `${b.runs} run${b.runs === 1 ? "" : "s"} · last ${ago(b.last_run)}` : "Hasn't run yet"),
        b.web ? el("span", {}, icon("web"), "Uses the web") : null),
      el("div", { class: "bot-actions" },
        el("button", { class: "btn primary small", onclick: () => runBot(b, c) }, icon("play"), "Run now"),
        el("button", { class: "btn small", title: `${b.name}'s own chat`, onclick: () => {
          closePanel(); if (b.conversation_id) openConversation(b.conversation_id);
          else { const box = $("#input"); box.value = `@${b.name} `; box.focus(); } } }, icon("chat"), "Open chat"),
        el("span", { class: "grow" }),
        el("button", { class: "icon-btn", title: "Edit", "aria-label": `Edit ${b.name}`, onclick: () => openBuilder(b) }, icon("pencil")),
        el("button", { class: "icon-btn", title: "Delete", "aria-label": `Delete ${b.name}`, onclick: async () => {
          if (!confirm(`Delete ${b.name}?`)) return; await api(`/api/bots/${b.id}`, { method: "DELETE" }); toast(`${b.name} deleted`); refresh(); } }, icon("trash"))),
      el("div", { class: "bot-out hidden" }));
    if (b.last_result && b.last_result !== "(running)") {
      const out = c.querySelector(".bot-out"); const md = el("div", { class: "md" }); renderMarkdown(md, b.last_result);
      out.append(el("div", { class: "bot-out-label", text: `Latest result · ${ago(b.last_run)}` }), md);
      out.classList.add("collapsed"); out.classList.remove("hidden");
      out.onclick = () => out.classList.remove("collapsed");
    }
    return c;
  };
  // the builder: what kind of helper, its job, name and colour, personality, web, schedule (with a live preview)
  const builder = el("div", { class: "bot-builder hidden" });
  function openBuilder(b = null) {
    const v = { id: b?.id || null, name: b?.name || "", color: b?.color || d.colors[d.bots.length % d.colors.length],
      job: b?.job || "", style: b?.style || "friendly and short", web: !!b?.web, uses: b?.uses || "",
      days: b?.schedule?.days || [], time: b?.schedule?.time || "08:00", mission: b?.mission || "", glyph_path: b?.glyph_path };
    const preview = el("div", { class: "bot-preview" });
    const draw = () => preview.replaceChildren(botOrb({ ...v, glyph_path: v.glyph_path || d.mission_glyphs[v.mission || "chat"] }, 76),
      el("b", { text: v.name || "Your AI helper" }), el("small", { text: MISSION_LABELS[v.mission || "chat"][0] }));
    const field = (label, input) => el("label", { class: "bot-field" }, el("span", { text: label }), input);
    const name = el("input", { class: "input", value: v.name, maxlength: 30, placeholder: "e.g. Market Analyst", oninput: e => { v.name = e.target.value; draw(); } });
    const swatches = el("div", { class: "swatches" }, ...d.colors.map(col => el("button", { type: "button", class: "swatch" + (col === v.color ? " on" : ""), style: `background:${col}`,
      title: col, onclick: e => { v.color = col; swatches.querySelectorAll(".swatch").forEach(x => x.classList.remove("on")); e.currentTarget.classList.add("on"); draw(); } })));
    const job = el("textarea", { class: "input", rows: 3, placeholder: "Be specific: your business, your city, the topic. e.g. Find wedding venues and event planners in St Paul that could hire my photography business.", oninput: e => { v.job = e.target.value; } });
    job.value = v.job;
    const style = el("input", { class: "input", value: v.style, placeholder: "professional, friendly, strict, calm", oninput: e => { v.style = e.target.value; } });
    const dayBtns = el("div", { class: "day-btns" }, ...DAY_NAMES.map((n, i) => el("button", { type: "button", class: "day" + (v.days.includes(i) ? " on" : ""), text: n,
      onclick: e => { v.days = v.days.includes(i) ? v.days.filter(x => x !== i) : [...v.days, i]; e.currentTarget.classList.toggle("on"); } })));
    const time = el("input", { class: "input time-in", type: "time", value: v.time, oninput: e => { v.time = e.target.value; } });
    const kinds = el("div", { class: "bot-kinds" }, ...Object.entries(MISSION_LABELS).map(([k, [label, desc]]) =>
      el("button", { type: "button", class: "bot-kind" + (v.mission === k ? " on" : ""), title: desc,
        onclick: e => { v.mission = v.mission === k ? "" : k; v.glyph_path = null; kinds.querySelectorAll(".bot-kind").forEach(x => x.classList.remove("on"));
          if (v.mission) e.currentTarget.classList.add("on"); if (k !== "chat") { v.web = true; webRow.querySelector("input").checked = true; } draw(); } },
        el("span", { class: "bot-kind-ic" }, pathIcon(d.mission_glyphs[k])), el("b", { text: label }), el("small", { text: desc }))));
    const setWhen = (days, t) => { v.days = days; v.time = t; time.value = t;
      dayBtns.querySelectorAll(".day").forEach((x, i) => x.classList.toggle("on", days.includes(i)));
      presets.querySelectorAll(".chip").forEach(x => x.classList.toggle("on", x.dataset.k === `${days.join("")}|${t}`)); };
    const ALL = [0, 1, 2, 3, 4, 5, 6], WK = [0, 1, 2, 3, 4];
    const presets = el("div", { class: "when-presets" }, ...[["Only when I ask", [], v.time], ["Every morning · 8 AM", ALL, "08:00"],
      ["Weekdays · 7 AM", WK, "07:00"], ["After school · 3:30 PM", WK, "15:30"], ["Every evening · 7 PM", ALL, "19:00"],
      ["Mondays · 9 AM", [0], "09:00"], ["Fridays · 5 PM", [4], "17:00"]].map(([label, days, t]) =>
      el("button", { type: "button", class: "chip" + (`${v.days.join("")}|${v.time}` === `${days.join("")}|${t}` || (!days.length && !v.days.length) ? " on" : ""),
        "data-k": `${days.join("")}|${t}`, text: label, onclick: () => setWhen(days, t) })));
    const webRow = switchRow("Look things up on the web (news, prices, businesses, scores)", v.web, on => { v.web = on; });
    draw();
    builder.replaceChildren(
      el("div", { class: "builder-head" }, el("h3", { text: b?.id ? `Edit ${b.name}` : "New AI helper" }),
        el("button", { class: "icon-btn", "aria-label": "Close", onclick: () => builder.classList.add("hidden") }, icon("x"))),
      el("div", { class: "bot-builder-top" }, preview, el("div", { class: "bot-builder-fields" },
        field("Name", name), field("Colour", swatches))),
      field("What kind of helper? (optional: Roxxe works it out from the job)", kinds),
      field("Its job", job),
      el("div", { class: "row" }, field("Personality", style)),
      webRow,
      field("When should it run by itself?", el("div", {}, presets, el("div", { class: "row when-custom" }, el("small", { class: "help", text: "Or pick days and a time:" }), dayBtns, time))),
      el("div", { class: "bot-actions" },
        el("button", { class: "btn primary", onclick: async () => {
          try {
            await api("/api/bots", { method: "POST", body: { id: v.id, name: v.name.trim() || "My Helper", color: v.color, job: v.job,
              style: v.style, web: v.web, uses: v.uses, mission: v.mission || null, schedule: v.days.length ? { days: v.days, time: v.time } : null } });
            toast(b?.id ? "Saved" : `${v.name || "Your helper"} is ready. It's floating next to the orb.`, 3500, "check"); refresh();
          } catch (e) { toast(e.message); } } }, icon("check"), b?.id ? "Save changes" : "Create helper"),
        el("button", { class: "btn", text: "Cancel", onclick: () => builder.classList.add("hidden") })));
    builder.classList.remove("hidden");
    builder.scrollIntoView({ behavior: "smooth", block: "start" });
    name.focus();
  }
  const fromTemplate = t => openBuilder({ ...t, id: null });
  // work templates first; the personal ones only when the older personal features are switched on
  const PERSONAL = new Set(["Study Buddy", "Homework Checker", "Workout Coach"]);
  const workOnly = !!state.business?.mode && !!state.business.off?.has?.("homework");
  const ORDER = ["Client Finder", "Competitor Watch", "News Scout", "Price Watcher", "Day Planner"];
  const templates = [...d.templates].filter(t => !(workOnly && PERSONAL.has(t.name)))
    .sort((a, b) => (ORDER.indexOf(a.name) + 1 || 99) - (ORDER.indexOf(b.name) + 1 || 99));
  const tile = (b, big) => el("span", { class: "hp-tile" + (big ? " big" : "") }, pathIcon(b.glyph_path || d.mission_glyphs[missionOf(b)]),
    b.color ? el("i", { class: "hp-dot", style: `background:${b.color}` }) : null);
  const mine = d.bots.length ? el("div", { class: "bot-grid" }, ...d.bots.map(card))
    : el("div", { class: "hp-empty" }, el("span", { class: "hp-tile big" }, icon("bot")),
      el("b", { text: "No helpers yet" }),
      el("p", { text: "A helper does one job for you, on its own or when you ask: find clients, watch competitors, plan the day. Start from a template or make your own." }));
  content.replaceChildren(
    el("div", { class: "hp-top" },
      el("div", {}, el("p", { class: "hp-lead", text: "Helpers do one job for you and each has its own chat. Reach them from Roxxe's orb." })),
      el("button", { class: "btn primary", onclick: () => openBuilder() }, icon("plus"), "New helper")),
    builder, mine,
    el("div", { class: "hp-section" }, el("h3", { text: "Start from a template" }),
      el("div", { class: "hp-templates" }, ...templates.map(t => el("button", { class: "hp-template", type: "button", onclick: () => fromTemplate(t) },
        tile(t), el("span", { class: "hp-tt" }, el("b", { text: t.name }), el("small", { text: t.job })),
        el("span", { class: "hp-use", text: "Use" }))))));
}

// ---------- Things to try ----------
const TRY = [
  ["New", "sparkle", [
    ["Talk to Roxxe", "Press Control + Space (or the mic in the Ask box) and just talk. Roxxe talks back.", null],
    ["Summaries", "Watching a long video or reading an article? Ask for the gist.", "Summarize what I'm watching"],
    ["Guided lessons you can talk to", "Roxxe points at each step and reads it out. Say next, repeat, or ask a question.", "Show me how to send an email"],
    ["What Roxxe has learned", "Roxxe learns which apps and projects you use (privately) to help you better.", "What have you learned about me?"],
  ]],
  ["Every day", "clock", [
    ["Morning briefing", "Your reminders, calendar, unread mail and the weather.", "Good morning"],
    ["Focus time", "A timer that nudges you if you drift to YouTube or social media.", "Help me focus for 25 minutes"],
    ["Reminders", "Set them in plain English.", "Remind me to drink water in 30 minutes"],
    ["Music", "Play, pause, skip.", "Play some music"],
  ]],
  ["Do it for me", "pointer", [
    ["Open anything", "Apps, files, folders, websites, even with typos.", "Open my downloads"],
    ["Notes", "Make notes with titles, or add to one you have.", "Make a note titled ideas"],
    ["Write for you", "Roxxe writes it and puts it in Notes.", "Open Notes and write a short poem about the ocean"],
    ["Messages and email", "Texts always ask first; emails open as drafts for you to send.", "Text mom saying I'm on my way"],
    ["Settings", "Volume, dark mode, Wi-Fi, any Settings page.", "Turn on dark mode"],
    ["Fill in forms", "From your Contacts card. Never passwords or cards, never presses Submit.", "Fill out this form"],
  ]],
  ["Teach and learn", "memory", [
    ["Show me where", "Roxxe glides to any button, icon or menu.", "Where is the Wi-Fi?"],
    ["Big apps", "Lessons for Blender, Excel, Photoshop... built from real tutorials.", "How do I add a cube in Blender?"],
    ["Teach Roxxe once", "Do something while Roxxe watches; it saves it as a skill.", "Watch me do it, call it my routine"],
    ["Your skills", "Everything Roxxe knows how to do.", "What skills do you know?"],
  ]],
  ["Watching out for you", "shield", [
    ["Error pop-ups", "Roxxe offers to explain them and points at the right button.", null],
    ["Breaks and battery", "Gentle reminders after long sessions or when the battery is low.", null],
    ["Find what you saw", "Turn on Remember what I see in the menu bar, then ask.", "What was that website I looked at yesterday?"],
  ]],
];
// Roxxe Home (the command center): tasks, today, projects, saved things, clipboard. Each item is one tap away.
async function renderHome(content) {
  const d = await api("/api/command-center");
  const ask = (q) => { closePanel(); $("#input").value = q; $("#input").focus(); };
  const later = [];
  const card = (title, items, empty) => {
    if (!items.length && title !== "To do") { later.push([title, empty]); return null; }
    return el("div", { class: "home-card" }, el("h3", { text: title }),
      items.length ? el("div", { class: "home-items" }, ...items) : el("p", { class: "help", text: empty }));
  };
  const chip = (text, q, extra) => el("button", { class: "home-item", type: "button", onclick: () => ask(q) },
    el("span", { text }), extra ? el("small", { text: extra }) : null);
  const tasks = d.tasks.map(t => el("div", { class: "home-item task" },
    el("input", { type: "checkbox", onchange: async () => { await api(`/api/tasks/${t.id}/done`, { method: "POST" }); openPanel("home"); } }),
    el("span", { text: t.text }), t.due ? el("small", { text: t.due }) : null));
  const mins = d.today.reduce((a, b) => a + b.minutes, 0);
  content.replaceChildren(el("div", { class: "home-grid" },
    card("To do", tasks, "Nothing yet. Mention a task (\u201cI need to call the bank tomorrow\u201d) and I'll offer to keep track."),
    card(`Today${mins ? ` \u00b7 ${Math.floor(mins / 60)} h ${mins % 60} min` : ""}`, d.today.map(a =>
      el("div", { class: "home-item bar" }, el("span", { text: a.app }), el("i", { style: `width:${Math.max(6, Math.round(100 * a.minutes / Math.max(1, d.today[0].minutes)))}%` }), el("small", { text: `${a.minutes} min` }))),
      "I'll show where your time goes once I've watched a little."),
    card("Projects & files", d.projects.map(f => chip(f, `what do you know about ${f.replace(/\.[a-z0-9]+$/i, "")}`)),
      "Files you work on show up here (with \u201cRemember what I see\u201d on)."),
    state.business?.off?.has("history") ? null : card("Websites", d.sites.map(x => chip(x, `find that website on ${x} i visited`)), "Sites you visit show up here."),
    card("Saved & summaries", d.saved.map(x => chip(x.title, `what was in ${x.title.replace(/^Saved: /, "")}`, x.when)),
      "Say \u201csave this page\u201d on anything you want to keep."),
    state.business?.off?.has("history") ? null : card("Clipboard", d.clipboard.map(c => chip(c.text, `copy ${c.kind === "link" ? "the link" : "the text"} i copied ${c.when} again`, c.when)),
      "Things you copy show up here (never passwords)."),
    card("Shortcuts", (d.routines || []).map(r => chip(`\u201c${r.name}\u201d`, r.name, r.text)),
      "Try \u201cwhen I say work setup, open Slack, Mail and Calendar\u201d."),
  ));
  // the workflow library: ready-made shortcuts, each saying exactly what it does
  const lib = await api("/api/workflow-library");
  const rows = lib.map(w => el("div", { class: "line" }, el("div", { class: "line-main" }, `\u201c${w.name}\u201d`, el("small", { text: w.what })),
    el("button", { class: "btn small" + (w.added ? "" : " primary"), type: "button", text: w.added ? "Added \u2713" : "Add",
      onclick: async () => { if (w.added) return; await api("/api/shortcuts", { method: "POST", body: { name: w.name, text: w.text } });
        toast(`Say \u201c${w.name}\u201d any time`, 3000, "check"); openPanel("home"); } })));
  const more = folds("More",
    fold("home-lib", { ic: "bolt", title: "Ready-made shortcuts", sub: "Add one, then just say its name", right: lib.length }, el("div", { class: "lines" }, ...rows)),
    later.length ? fold("home-empty", { ic: "clock", title: "Not in use yet", sub: "These fill up as you use Roxxe", right: later.length },
      el("div", { class: "lines" }, ...later.map(([t, e]) => el("div", { class: "line" }, el("div", { class: "line-main" }, t, el("small", { text: e })))))) : null);
  if (more) content.append(more);
}

async function renderTry(content) {
  let off = [];  // switched-off personal features (Settings > Business): don't suggest them
  try { off = ((await api("/api/business")).hidden_patterns || []).map(p => { try { return new RegExp(p, "i"); } catch { return null; } }).filter(Boolean); } catch {}
  const shown = items => items.filter(([name, desc, ask]) => !off.some(re => re.test(ask || "") || re.test(name + " " + desc)));
  const cards = TRY.map(([title, ic, items]) => [title, ic, shown(items)]).filter(([, , items]) => items.length).map(([title, ic, items], n) => fold("try:" + title, { ic, title, right: items.length, open: n === 0 }, el("div", { class: "try-grid" }, ...items.map(([name, desc, ask]) =>
    el("div", { class: "try-card" },
      el("div", { class: "try-head" }, icon(ic), el("b", { text: name })),
      el("p", { class: "help", text: desc }),
      ask ? el("button", { class: "btn small", text: "Try it", onclick: () => { closePanel(); submit(ask); } }) : null)))));
  content.replaceChildren(folds(null, ...cards));
}

async function renderGallery(content) {
  const images = await api("/api/images");
  if (!images.length) { content.replaceChildren(el("p", { class: "help", text: "No images yet. Ask Roxxe to draw something!" })); return; }
  content.replaceChildren(el("div", { class: "gallery" }, images.map(img =>
    el("img", { src: img.url, alt: img.prompt, loading: "lazy", onclick: () => openImageViewer(img) }))));
}

function openImageViewer(img) {
  openPanel("gallery");
  const content = $("#panel-content");
  $("#panel-title").textContent = "Image";
  content.replaceChildren(el("div", { class: "viewer" },
    el("img", { src: img.url, alt: img.prompt }),
    section("Prompt", null, el("p", { text: img.prompt })),
    img.negative_prompt ? section("Avoid", null, el("p", { text: img.negative_prompt })) : null,
    el("p", { class: "help", text: `Seed ${img.params?.seed} · ${img.params?.width}×${img.params?.height} · ${img.params?.model || ""} · ${img.params?.quality || ""}` }),
    el("div", { class: "row" },
      el("a", { class: "btn", href: img.url + "?download=true", download: "" }, icon("download"), "Download"),
      el("button", { class: "btn", text: "Regenerate", onclick: () => { closePanel(); send({ type: "regenerate_image", image_id: img.id }); toast("Regenerating with a new seed"); } }),
      img.conversation_id ? el("button", { class: "btn", text: "Open chat", onclick: () => { closePanel(); openConversation(img.conversation_id); } }) : null,
      el("button", { class: "btn danger", text: "Delete", onclick: async () => {
        if (confirm("Delete this image?")) { await api(`/api/images/${img.id}`, { method: "DELETE" }); openPanel("gallery"); } } }))));
}

const CAT_WORDS = { identity: ["About you", "badge"], work: ["Work", "folder"], projects: ["Projects", "file"], people: ["People", "team"], preferences: ["What you like", "heart"],
  routines: ["Your routines", "clock"], tools: ["Apps and tools", "grid"], health: ["Health", "activity"], money: ["Money", "chart"], other: ["Everything else", "list"] };
const catWord = c => CAT_WORDS[c]?.[0] || c.replace(/_/g, " ").replace(/^./, x => x.toUpperCase());
async function renderMemory(content) {
  const [facts, episodes, msettings, perms] = await Promise.all([
    api("/api/memory/facts"), api("/api/memory/episodes"), api("/api/memory/settings"), api("/api/permissions")]);
  const list = el("div", { class: "folds-box" });
  const search = el("input", { class: "input", type: "search", placeholder: "Search what Roxxe knows about you" });
  const drawFacts = (items, q = "") => {
    const by = {};
    for (const f of items) (by[f.category] = by[f.category] || []).push(f);
    const order = [...msettings.categories.filter(c => by[c]), ...Object.keys(by).filter(c => !msettings.categories.includes(c))];
    list.replaceChildren(...(order.length ? order.map(c => {
      const d = fold("mem:" + c, { ic: CAT_WORDS[c]?.[1] || "memory", title: catWord(c), right: by[c].length, open: order.length === 1 }, el("div", { class: "lines" }, ...by[c].map(factItem)));
      if (q) d.open = true;
      return d;
    }) : [el("p", { class: "folds-empty", text: q ? `Nothing about \u201c${q}\u201d.` : "Nothing saved yet. Tell Roxxe something in the chat, or add it here." })]));
  };
  let turn = 0;
  search.oninput = async () => { const mine = ++turn, q = search.value.trim(), got = q ? await api("/api/memory/facts?q=" + encodeURIComponent(q)) : facts; if (mine === turn) drawFacts(got, q); };
  drawFacts(facts);

  const newText = el("input", { class: "input grow", placeholder: "Add something Roxxe should know" });
  const newCat = el("select", { class: "input", "aria-label": "Topic" }, msettings.categories.map(c => el("option", { value: c, text: catWord(c) })));
  if (msettings.categories.includes("other")) newCat.value = "other";
  const add = async () => {
    if (!newText.value.trim()) return;
    try { await api("/api/memory/facts", { method: "POST", body: { text: newText.value, category: newCat.value } }); openPanel("memory"); }
    catch (e) { toast(e.message); }
  };
  newText.onkeydown = e => { if (e.key === "Enter") add(); };
  const addRow = el("div", { class: "add-row" }, newText, newCat, el("button", { class: "btn primary", text: "Add", onclick: add }));

  const cats = el("div", { class: "switches" }, msettings.categories.map(c => switchRow(catWord(c), !msettings.blocked.includes(c), async (on) => {
    const blocked = new Set((await api("/api/memory/settings")).blocked);
    on ? blocked.delete(c) : blocked.add(c);
    await api("/api/memory/settings", { method: "PUT", body: { blocked: [...blocked] } });
  })));
  const notes = episodes.length ? el("div", { class: "lines" }, episodes.map(e => el("div", { class: "line" },
    el("div", { class: "line-main" }, e.summary, el("small", { text: new Date(e.created_at * 1000).toLocaleString() })),
    ib("trash", "Delete", async () => { await api(`/api/memory/episodes/${e.id}`, { method: "DELETE" }); openPanel("memory"); }))))
    : el("p", { class: "help", text: "No notes yet." });
  const wipeInput = el("input", { class: "input grow", placeholder: "Type WIPE to confirm" });
  const on = perms.permissions.memory_saving.enabled;
  content.replaceChildren(
    el("div", { class: "page-top" }, search, addRow),
    el("section", { class: "folds" }, el("h3", { class: "folds-title", text: `What Roxxe knows about you \u00b7 ${facts.length}` }), list),
    folds("Memory settings",
      fold("mem-save", { ic: "memory", title: "Saving", right: on ? "On" : "Off" },
        switchRow("Save new things about me", on, async v => { await api("/api/permissions", { method: "PUT", body: { memory_saving: v } }); openPanel("memory"); }),
        el("p", { class: "help", text: "Incognito chats never save. Roxxe never saves passwords, card, bank or ID numbers." })),
      fold("mem-topics", { ic: "eye-off", title: "Topics Roxxe may save", right: msettings.blocked.length ? `${msettings.blocked.length} off` : "All" },
        el("p", { class: "help", text: "Turn a topic off and Roxxe won't save facts about it (you can still tell it to remember)." }), cats),
      fold("mem-notes", { ic: "clock", title: "Notes from past chats", right: episodes.length }, notes),
      fold("mem-export", { ic: "download", title: "Export, tidy or wipe" },
        el("div", { class: "row" },
          el("a", { class: "btn", href: "/api/memory/export" }, icon("download"), "Export everything"),
          el("button", { class: "btn", text: "Tidy up now", onclick: async () => {
            toast("Tidying memory"); const r = await api("/api/memory/consolidate", { method: "POST" });
            toast(`Merged ${r.merged}, removed ${r.dropped}, summarized ${r.summarized}`); openPanel("memory"); } })),
        el("div", { class: "danger-zone" }, el("p", { class: "help", text: "Wipe all memories (facts and notes). Chats stay unless you delete them." }),
          el("div", { class: "row" }, wipeInput, el("button", { class: "btn danger", text: "Wipe all memory", onclick: async () => {
            try { await api("/api/memory/wipe", { method: "POST", body: { confirm: wipeInput.value } }); toast("All memories wiped"); openPanel("memory"); }
            catch (e) { toast(e.message); } } }))))));
}

function factItem(f) {
  const from = { manual: "you added it", chat: "from a chat", screen: "from your screen", file: "from a file" }[f.source_type] || `from ${f.source_type}`;
  const textNode = el("div", { class: "line-main" }, f.text, el("small", { text: `${from} \u00b7 ${fmtDate(f.updated_at)}` }));
  const item = el("div", { class: "line" }, textNode,
    ib("clock", "Earlier versions", async () => {
      const h = await api(`/api/memory/facts/${f.id}/history`);
      toast(h.length ? "Previously: " + h.map(x => x.text).join(" → ") : "No earlier versions", 6000); }),
    ib("pencil", "Edit", async () => {
      const t = prompt("Edit memory", f.text);
      if (t && t.trim()) { try { await api(`/api/memory/facts/${f.id}`, { method: "PATCH", body: { text: t } }); openPanel("memory"); } catch (e) { toast(e.message); } } }),
    ib("trash", "Delete", async () => { await api(`/api/memory/facts/${f.id}`, { method: "DELETE" }); item.remove(); }));
  return item;
}

async function renderPermissions(content) {
  const data = await api("/api/permissions");
  const rows = Object.entries(data.permissions).map(([name, p]) => el("div", { class: "line" },
    el("div", { class: "line-main" }, p.label, el("small", { text: p.description })),
    switchRow("", p.enabled, async (on, input) => {
      try { await api("/api/permissions", { method: "PUT", body: { [name]: on } }); }
      catch (e) { input.checked = !on; toast(e.message); }
    })));
  content.replaceChildren(...[
    data.paused ? el("div", { class: "notice", text: "Everything is paused. Press \u201cResume everything\u201d in the side menu to turn things back on." }) : null,
    el("p", { class: "help page-intro", text: "Roxxe asks before looking at your screen or files, unless you allow it for a chat. Real clicks and typing ask every time. Ctrl+Alt+Esc stops everything instantly." }),
    el("div", { class: "folds-box" }, el("div", { class: "lines padded" }, ...rows))].filter(Boolean));
}

async function renderPlugins(content) {
  const list = await api("/api/connectors");
  const refresh = () => renderPlugins(content);
  const steps = how => how && how.length ? el("ol", { class: "help plugin-steps" }, how.map(h => el("li", { text: h }))) : null;
  const card = c => {
    const head = el("div", {}, el("p", { class: "help", text: c.what }),
      c.connected ? el("p", { class: "help" }, "Try: ", el("button", { class: "link-btn", type: "button", text: `\u201c${c.try[0]}\u201d`, onclick: () => fillChat(c.try[0]) })) : null);
    const body = [];
    if (c.connected) {
      body.push(el("button", { class: "btn", text: "Disconnect", onclick: async () => {
        if (c.kind === "google" && c.id !== "greviews" && !confirm("Disconnect Google? This signs out Gmail and Google Calendar.")) return;
        await api(`/api/connectors/${c.id}`, { method: "DELETE" }); refresh(); } }));
    } else if (c.kind === "local") {
      body.push(el("button", { class: "btn primary", text: "Turn on", onclick: async () => {
        await api(`/api/connectors/${c.id}`, { method: "POST", body: { on: true } }); refresh(); } }));
    } else if (c.easy && !(c.kind === "google" && c.google_client)) {
      // one button: Roxxe opens the right page and connects by itself when you copy the key
      const wait = el("div", { class: "easy-wait hidden" }, el("ol", { class: "help plugin-steps" }, c.easy.map(h => el("li", { text: h }))),
        el("small", { class: "help easy-dots", text: "Waiting for you to copy it…" }));
      const manual = el("div", { class: "hidden" });
      if (c.kind === "token") {
        const input = el("input", { class: "input", type: "password", placeholder: c.field, autocomplete: "off" });
        manual.append(el("div", { class: "row" }, input, el("button", { class: "btn", text: "Save", onclick: async () => {
          try { await api(`/api/connectors/${c.id}`, { method: "POST", body: { value: input.value } }); toast(`${c.name} connected`); refresh(); }
          catch (e) { toast(e.message); } } })));
      }
      body.push(el("div", { class: "row" },
        el("button", { class: "btn primary", text: `Connect ${c.name}`, onclick: async () => {
          try { await api(`/api/connectors/${c.id}/easy`, { method: "POST" }); wait.classList.remove("hidden"); }
          catch (e) { toast(e.message); } } }),
        c.kind === "token" ? el("button", { class: "btn ghost small", text: "Paste a key instead", onclick: () => manual.classList.toggle("hidden") }) : null),
        wait, manual);
    } else if (c.kind === "token") {
      const input = el("input", { class: "input", type: "password", placeholder: c.field, autocomplete: "off" });
      body.push(steps(c.how), el("div", { class: "row" }, input, el("button", { class: "btn primary", text: "Connect", onclick: async () => {
        try { await api(`/api/connectors/${c.id}`, { method: "POST", body: { value: input.value } }); input.value = ""; toast(`${c.name} connected`); refresh(); }
        catch (e) { toast(e.message); } } })));
    } else if (c.kind === "oauth" && c.id === "outlook_cal") {
      body.push(el("small", { class: "help", text: "Uses the same Microsoft sign-in as Outlook: connect Outlook above and this turns on too." }));
    } else if (c.kind === "oauth") {
      const pv = c.provider;
      if (!c.oauth_client) {
        const idIn = el("input", { class: "input", placeholder: "Client ID", autocomplete: "off" });
        const secIn = c.needs_secret ? el("input", { class: "input", type: "password", placeholder: "Client secret", autocomplete: "off" }) : null;
        body.push(steps(c.how), el("small", { class: "help", text: "Redirect address to add: http://localhost/oauth" + (pv === "quickbooks" ? ` (with this port: http://localhost:${location.port}/oauth)` : "") }),
          idIn, secIn, el("button", { class: "btn", text: "Save", onclick: async () => {
          try { await api(`/api/connectors/oauth/${pv}/client`, { method: "POST", body: { client_id: idIn.value, client_secret: secIn?.value || "" } }); refresh(); }
          catch (e) { toast(e.message); } } }));
      } else {
        body.push(el("button", { class: "btn primary", text: `Sign in with ${c.provider_name}`, onclick: async () => {
          try { await api(`/api/connectors/oauth/${pv}/start`, { method: "POST" });
                toast(`Finish signing in on ${c.provider_name}'s page in your browser, then come back here.`, 8000);
                setTimeout(refresh, 15000); }
          catch (e) { toast(e.message); } } }));
      }
    } else if (c.id === "greviews") {
      body.push(el("button", { class: "btn primary", text: "Connect Google reviews", onclick: async () => {
        try {
          const r = await api("/api/connectors/greviews", { method: "POST", body: { on: true } });
          if (r.signin) { await api("/api/connectors/google/start", { method: "POST" });
            toast("Sign in on Google's page and allow access to your Business Profile.", 8000); setTimeout(refresh, 15000); }
          else refresh();
        } catch (e) { toast(e.message); } } }),
        el("small", { class: "help", text: "Uses your Google sign-in from Gmail. Google has to approve the Business Profile API for your Google project first." }));
    } else if (c.kind === "google" && c.id === "gcal") {
      body.push(el("small", { class: "help", text: "Uses the same Google sign-in as Gmail: connect Gmail above and this turns on too." }));
    } else if (c.kind === "google") {
      if (!c.google_client) {
        const idIn = el("input", { class: "input", placeholder: "Client ID (….apps.googleusercontent.com)", autocomplete: "off" });
        const secIn = el("input", { class: "input", type: "password", placeholder: "Client secret", autocomplete: "off" });
        body.push(steps(c.how), idIn, secIn, el("button", { class: "btn", text: "Save", onclick: async () => {
          try { await api("/api/connectors/google", { method: "POST", body: { client_id: idIn.value, client_secret: secIn.value } }); refresh(); }
          catch (e) { toast(e.message); } } }));
      } else {
        body.push(el("button", { class: "btn primary", text: "Sign in with Google", onclick: async () => {
          try { await api("/api/connectors/google/start", { method: "POST" });
                toast("Finish signing in on Google's page in your browser, then come back here.", 8000);
                setTimeout(refresh, 15000); }
          catch (e) { toast(e.message); } } }));
      }
    }
    return fold("app:" + c.id, { ic: APP_ICONS[c.id] || "plug", title: c.name, sub: c.connected && c.account ? c.account : null,
      right: c.connected ? el("span", { class: "fold-right on", text: c.kind === "local" ? "On" : "Connected" }) : c.kind === "local" ? "Off" : "Connect" },
      head, el("div", { class: "plugin-body" }, ...body.filter(Boolean)));
  };
  const news = await api("/api/news").catch(() => null);
  const newsBox = [];
  if (news) {
    const ns = news.settings;
    const topics = el("input", { class: "input", value: ns.topics.join(", "), placeholder: "Topics, separated by commas (e.g. Donald Trump, Tesla)" });
    const saveNews = async patch => { try { await api("/api/news", { method: "PUT", body: patch }); toast("News alerts saved"); } catch (e) { toast(e.message); } };
    newsBox.push(fold("app:news", { ic: "bell", title: "News alerts", right: ns.on ? el("span", { class: "fold-right on", text: "On" }) : "Off" }, el("p", { class: "help", text: `Roxxe checks the news quietly every ${ns.every_min} minutes and only tells you when something important happens about your topics.` }),
      switchRow("News alerts on", ns.on, on => saveNews({ on })),
      switchRow("Also major breaking news (not just my topics)", ns.general, on => saveNews({ general: on })),
      el("div", { class: "row" }, topics, el("button", { class: "btn primary", text: "Save topics", onclick: () =>
        saveNews({ topics: topics.value.split(",").map(t => t.trim()).filter(Boolean), on: true }) })),
      ...(news.recent.length ? [el("p", { class: "help", text: "Latest alerts:" }),
        ...news.recent.slice(0, 5).map(r => el("a", { class: "news-item", href: r.link, target: "_blank", rel: "noopener", text: `${r.title} — ${r.source || ""}` }))] : [])));
  }
  const by = {};
  for (const c of list) (by[c.group] = by[c.group] || []).push(c);
  const on = list.filter(c => c.connected).length;
  content.replaceChildren(
    el("p", { class: "help page-intro", text: `${on} connected. Click an app to connect it. Your keys stay in this computer's own password store, and anything that sends always asks you first.` }),
    ...APP_GROUPS.filter(g => by[g]).map(g => folds(g, ...by[g].map(card))),
    folds("Extras", ...newsBox, fold("app:little", { ic: "sparkle", title: "Little extras", sub: "Coin flip, dice, decision maker and more" },
      el("p", { class: "help", text: "These are built in. Say \u201cwhat plugins do I have\u201d in the chat, or \u201copen my plugins folder\u201d to make your own." }))));
}

const APP_GROUPS = ["Email & calendar", "Chat & notes", "Money & sales", "On this computer", "Other"];
const APP_ICONS = { gmail: "mail", outlook: "mail", gcal: "clock", outlook_cal: "clock", slack: "chat", discord: "chat", notion: "doc", quickbooks: "chart", square: "grid", shopify: "folder", greviews: "heart", spotify: "play", reminders_notes: "bell" };

const ACTIVITY_ICONS = { screen: "monitor", file: "file", memory: "memory", input: "mouse", web: "globe", image: "image", pc: "cpu", permission: "lock" };
function renderActivityRow(e, prepend = false) {
  const list = $("#activity-list");
  if (!list) return;
  const row = el("div", { class: "item" }, icon(ACTIVITY_ICONS[e.category] || "info"),
    el("div", { class: "item-main" }, el("strong", { text: e.action }), e.detail ? " — " + e.detail : "",
      el("div", { class: "item-sub", text: new Date(e.at * 1000).toLocaleString() + " · " + e.category })));
  prepend ? list.prepend(row) : list.append(row);
}
async function renderActivity(content, category = "") {
  const entries = await api("/api/activity" + (category ? `?category=${category}` : ""));
  const filter = el("select", { class: "input", style: "width:auto" },
    ["", "screen", "file", "memory", "input", "web", "image", "pc", "permission"].map(c => el("option", { value: c, text: c || "Everything", selected: c === category })));
  filter.onchange = () => renderActivity(content, filter.value);
  content.replaceChildren(
    el("p", { class: "help", text: "Every screenshot, file read, memory change, mouse/keyboard action, web search and request to your computer." }),
    el("div", { class: "row" }, filter, el("a", { class: "btn", href: "/api/activity/export" }, icon("download"), "Export")),
    el("div", { class: "list", id: "activity-list" }));
  entries.forEach(e => renderActivityRow(e));
}

const ACCENTS = ["#4c8dff", "#7c3aed", "#0891b2", "#059669", "#ca8a04", "#ea580c", "#e11d48", "#db2777", "#475569"];
// ---------- Roxxe for Business: Academy (company setup + the AI License) and the owner's Control Center ----------
let controlTimer = null;
const sendNow = (text) => { closePanel(); $("#input").value = text; submit(text); };
const fmtDate = (t) => new Date(t * 1000).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });
const ago = (t) => { if (!t) return "never"; const m = Math.round((Date.now() / 1000 - t) / 60);
  return m < 2 ? "just now" : m < 60 ? `${m} min ago` : m < 1440 ? `${Math.round(m / 60)} h ago` : `${Math.round(m / 1440)} days ago`; };

// Work help for each job, shown once someone is set up (and as the chat's quick buttons)
const ROLE_PROMPTS = {
  "Owner or manager": [["Write a job post", "write a job post for a part-time team member at my business"],
    ["Plan next week", "help me plan next week for my business: ask me what's coming up"],
    ["Summarize this", "summarize what's on my screen in 5 bullet points"],
    ["Draft a team update", "write a short, friendly update to my team about this week's priorities"]],
  "Sales": [["Follow-up email", "write a follow-up email to the client on my screen after our call"],
    ["Handle an objection", "a customer says our price is too high: give me 3 honest ways to respond"],
    ["Summarize call notes", "summarize my call notes on screen into next steps"], ["Reply to this", "write a reply to the email on my screen"]],
  "Admin and office": [["Email to to-dos", "turn the email on my screen into a to-do list"],
    ["Payment reminder", "write a polite payment reminder for an overdue invoice"],
    ["Make a checklist", "make a checklist from what's on my screen"], ["Fix the tone", "rewrite what's on my screen to sound clear and professional"]],
  "Customer service": [["Reply kindly", "write a kind, helpful reply to the customer message on my screen"],
    ["Calm an upset customer", "help me reply to an upset customer: they waited too long for their order"],
    ["Make it friendlier", "rewrite what's on my screen to sound friendlier"], ["Summarize the issue", "summarize the customer's problem on my screen in two sentences"]],
  "Marketing": [["Post ideas", "give me 5 social post ideas for my business this week"],
    ["Write a caption", "write an upbeat caption for a photo of our new product, under 40 words"],
    ["Newsletter", "turn what's on my screen into a short newsletter"], ["Headline options", "give me 5 headline options for what's on my screen"]],
  "Operations": [["Notes to steps", "turn my notes on screen into a step-by-step procedure"],
    ["Shift plan", "help me plan staff shifts for next week: ask me who's available"],
    ["Summarize a report", "summarize the report on my screen: the 3 things that matter"], ["Make a checklist", "make a checklist from what's on my screen"]],
  "Other": [["Reply to this", "write a reply to the email on my screen"], ["Summarize this", "summarize what's on my screen"],
    ["Make a checklist", "make a checklist from what's on my screen"], ["Explain this", "what does this button do"]],
};
const rolePrompts = (role) => ROLE_PROMPTS[role] || ROLE_PROMPTS.Other;
const fillChat = (q) => { closePanel(); $("#input").value = q; $("#input").focus(); autosize?.call?.($("#input")); };

const hrs = (m) => { m = Math.round(m || 0); return m < 60 ? `${m} min` : `${(m / 60).toFixed(m < 600 ? 1 : 0)} h`; };
const money = (n) => "$" + Math.round(n || 0).toLocaleString();

// The employee's toolkit: their job's tools, tools Roxxe built for them, the team's, and what Roxxe learned.
function kitCards(kit) {
  const redraw = () => openPanel("academy");
  const kitApi = (body) => api("/api/kit", { method: "POST", body });
  const tile = (t) => el("div", { class: "kit-tool src-" + t.source, role: "button", tabindex: "0", title: t.ask || "",
      onclick: () => sendNow(`use ${t.name}`), onkeydown: (e) => { if (e.key === "Enter") sendNow(`use ${t.name}`); } },
    el("b", { text: t.name }), el("span", { text: t.what || "" }),
    t.source === "mine" ? el("div", { class: "kit-acts" },
      t.uses ? el("em", { text: `used ${t.uses}×` }) : null,
      el("button", { class: "link-btn", type: "button", text: "Share", title: "Give it to the whole team", onclick: (e) => { e.stopPropagation(); sendNow(`share ${t.name} with the team`); } }),
      el("button", { class: "link-btn", type: "button", text: "Delete", onclick: async (e) => { e.stopPropagation();
        if (!confirm(`Delete the tool “${t.name}”?`)) return; await kitApi({ action: "delete", name: t.name }); redraw(); } })) : null);
  const group = (key, ic, title, list, open) => list.length ? fold("kit:" + key, { ic, title, right: list.length, open }, el("div", { class: "kit-grid" }, ...list.map(tile))) : null;
  const by = (src) => kit.tools.filter(t => t.source === src);
  const what = el("input", { class: "input", placeholder: "Make me a tool that…  (e.g. turns my job notes into a quote)" });
  const build = async () => { const v = what.value.trim().replace(/^(?:make|build|create)(?: me)? an? (?:new )?tool (?:that|to|which)\s*/i, "");
    if (v.length < 6) return what.focus();
    try { const r = await kitApi({ action: "make", what: v }); toast(`Built “${r.name}”. It's in your toolkit.`, 4500, "sparkle"); redraw(); }
    catch (e) { toast(e.message, 5000); } };
  what.onkeydown = (e) => { if (e.key === "Enter") build(); };
  const toolkit = folds("Your tools",
    fold("kit:new", { ic: "sparkle", title: "Make a new tool", sub: "Describe a job you do often and Roxxe builds it" }, el("div", { class: "add-row" }, what, el("button", { class: "btn primary", text: "Build", onclick: build }))),
    group("mine", "pencil", "Built for you", by("mine"), true), group("team", "team", "From your team", by("team")),
    group("role", "badge", kit.role === "Other" ? "For your work" : `For ${kit.role}`, by("role")), group("all", "grid", "For everything", by("everyone")));
  const ruleIn = el("input", { class: "input", placeholder: "Always…  (e.g. sign my emails “Jax, Sweet Crumbs”)" });
  const addRule = async () => { const v = ruleIn.value.trim(); if (v.length < 4) return ruleIn.focus();
    await kitApi({ action: "learn", text: v }); toast("Saved. Roxxe does this from now on.", 3500, "check"); redraw(); };
  ruleIn.onkeydown = (e) => { if (e.key === "Enter") addRule(); };
  const learnedCard = fold("my:learned", { ic: "memory", title: "How you like things done", right: kit.learned.length || "" },
    el("p", { class: "help", text: "Roxxe follows these every time. It adds its own when you keep asking for the same change (like “shorter”)." }),
    kit.learned.length ? el("ul", { class: "learned-list" }, ...kit.learned.map(r => el("li", {},
      el("span", { class: "grow", text: r.text }), r.auto ? el("em", { text: "noticed" }) : null,
      el("button", { class: "link-btn", type: "button", text: "Remove", onclick: async () => { await kitApi({ action: "forget", text: r.text }); redraw(); } }))))
      : el("p", { class: "help", text: "Nothing yet." }),
    el("div", { class: "row" }, ruleIn, el("button", { class: "btn", text: "Add", onclick: addRule })));
  const st = kit.stats || {}, wk = Object.entries(st.week || {}).sort((a, b) => b[1] - a[1]);
  const tasks = wk.reduce((a, [, n]) => a + n, 0);
  const weekCard = fold("my:week", { ic: "chart", title: "Your week with Roxxe", right: `${hrs(st.week_minutes)} saved` },
    el("div", { class: "week-nums" },
      el("div", { class: "stat" }, el("b", { text: String(tasks) }), el("span", { text: "tasks done" })),
      el("div", {}, el("b", { class: "grad-num", text: hrs(st.week_minutes) }), el("span", { text: "time saved" }))),
    wk.length ? el("div", { class: "use-chips" }, ...wk.slice(0, 6).map(([k, n]) => el("span", { class: "use-chip", text: `${kit.cat_names[k] || k} · ${n}` })))
      : el("p", { class: "help", text: "Use a tool or ask Roxxe for help and your time saved adds up here." }));
  return { toolkit, learnedCard, weekCard };
}

function coachCard(co) {
  if (!co) return null;
  const last = co.practice.slice(-1)[0];
  return fold("my:coach", { ic: "chat", title: "Practice and my record", right: last ? `Last: ${last.score}/10` : "" },
    el("p", { class: "help", text: "Roxxe plays a customer, a buyer or a team member so you can practice, then scores you. Your record shows what you got done with Roxxe: yours to keep." }),
    el("div", { class: "home-items" }, ...co.scenarios.map(x => el("button", { class: "home-item", type: "button", title: x.goal, onclick: () => sendNow(x.say) }, el("span", { text: x.title })))),
    last ? el("p", { class: "help", text: `Last practice: ${last.title}, ${last.score}/10 (${ago(last.at)}). ${co.practice.length} session${co.practice.length === 1 ? "" : "s"} so far.` }) : null,
    el("div", { class: "row" }, el("button", { class: "btn", text: "My record", onclick: () => sendNow("my record") })));
}

async function renderAcademy(content) {
  const first = await api("/api/company");
  if (first.locked) return renderSetup(content, first);
  const [c, kit, co] = await Promise.all([first, api("/api/kit").catch(() => null), api("/api/coach").catch(() => null)]);
  if (!c.role || c.needs_seat || c.locked || c.wants_login) return renderSetup(content, c);
  const p = c.progress, lic = p.license;
  const pct = lic && !["quiz", "practical"].includes(p.stage) ? 100 : Math.round(100 * (p.lessons_done || 0) / (p.lessons_total || 6));
  const action = c.status === "not_started" ? ["Start my AI license", "start my AI license"]
    : ["expired", "expiring"].includes(c.status) ? ["Renew my license", "renew my AI license"]
    : c.status === "licensed" ? null : ["Continue", "continue my AI license"];
  const licenseCard = el("div", { class: "home-card academy-card" },
    el("div", { class: "academy-top" }, icon("badge"), el("div", {},
      el("h3", { text: c.role === "owner" ? "Your AI License" : "Your AI License \u00b7 Learner's Permit" }),
      el("span", { class: `status-pill s-${c.status}`, text: c.status_words }))),
    el("div", { class: "progress" }, el("i", { style: `width:${pct}%` })),
    el("p", { class: "help", text: lic ? `License ${lic.number} \u00b7 valid until ${fmtDate(lic.expires)} \u00b7 test ${lic.quiz}/10, practical ${lic.practical}/12`
      : `${p.lessons_done || 0} of ${p.lessons_total || 6} lessons done. 6 short lessons on using Roxxe safely, a 10-question test and one practical task (about 15 minutes).` }),
    lic ? null : el("ol", { class: "lesson-steps" }, ...(p.lesson_titles || []).map((t, i) => {
      const done = (p.done || []).includes(i), now = !done && p.lesson === i + 1;
      return el("li", { class: done ? "done" : now ? "now" : "" }, el("span", { class: "tick", text: done ? "\u2713" : String(i + 1) }), el("span", { text: t }));
    }), el("li", { class: ["quiz", "practical"].includes(p.stage) ? "now" : "" }, el("span", { class: "tick", text: "\u2605" }), el("span", { text: "Test + practical task" }))),
    el("div", { class: "row" },
      action ? el("button", { class: "btn primary", text: action[0], onclick: () => sendNow(action[1]) }) : null,
      lic ? el("button", { class: "btn", text: "Show my license", onclick: () => sendNow("my AI license") }) : null,
      c.has_license_file && c.role === "employee" ? el("a", { class: "btn", href: "/api/company/license-file", text: "Download license file" }) : null));
  const toolkit = el("div", { class: "home-card" }, el("h3", { text: `Your AI toolkit \u00b7 ${c.job_role || "work"}` }),
    el("p", { class: "help", text: lic ? "Ready-made requests for your job. Tap one, check it, send it." : "Unlocks the full value once you're licensed, but you can try these now." }),
    el("div", { class: "home-items" }, ...rolePrompts(c.job_role).map(([t, q]) =>
      el("button", { class: "home-item", type: "button", title: q, onclick: () => fillChat(q) }, el("span", { text: t })))));

  if (c.role === "owner") {
    const j = c.journey;
    const steps = el("ol", { class: "journey" }, ...j.steps.map(st => el("li", { class: st.done ? "done" : "" },
      el("span", { class: "tick", text: st.done ? "\u2713" : "" }), el("div", {}, el("b", { text: st.title }),
        st.note ? el("div", { class: "help", text: st.note }) : null,
        st.key === "owner" && !st.done && action ? el("button", { class: "btn", text: action[0], onclick: () => sendNow(action[1]) }) : null,
        st.key === "invite" && c.can_invite ? el("button", { class: "btn", text: "Invite people", onclick: () => invitePerson(() => openPanel("academy")) }) : null,
        st.key === "invite" && !c.seat ? el("div", { class: "code-box small", text: c.join_code }) : null))));
    const road = el("div", { class: "home-card journey-card" + (j.certified ? " certified" : "") },
      el("h3", { text: j.certified ? `${c.company_name} is an AI-Certified Business` : `${c.company_name}: your road to AI-Certified Business` }),
      el("p", { class: "help", text: j.certified ? `Certificate No. ${j.certified_number}. It stays current while everyone's license is current.`
        : `Every step below, and your whole team holds a current AI License. ${j.licensed} of ${j.people} licensed so far.` }),
      steps,
      el("div", { class: "row" },
        el("button", { class: "btn", text: "Open the Control Center", onclick: () => openPanel("control") }),
        j.certified ? el("button", { class: "btn primary", text: "Get your certificate", onclick: async () => {
          try { toast((await api("/api/company/certificate", { method: "POST" })).message, 4000, "check"); } catch (e) { toast(e.message, 6000); } } }) : null));
    // managers don't take the AI License course (it's for the team): no license card on their screen
    if (kit) { const k = kitCards(kit); content.replaceChildren(road, k.toolkit, folds("You and Roxxe", k.weekCard, k.learnedCard, coachCard(co))); }
    else content.replaceChildren(road, el("div", { class: "home-grid" }, toolkit));
    return;
  }
  const team = el("div", { class: "home-card" }, el("h3", { text: c.company_name || "Your company" }),
    el("p", { class: "help", text: c.joined ? `You're on the team as ${c.your_name} (${c.job_role}). Your training results go to your manager${c.last_report ? `, last sent ${ago(c.last_report)}` : ""}. Your chats and files stay on this computer.`
      : "Not connected to your company yet." }),
    c.last_error ? el("p", { class: "help warn", text: c.last_error }) : null,
    c.joined ? el("div", { class: "row" },
      el("button", { class: "btn", text: "Message my manager", onclick: () => { hubSel = "dm:owner"; openPanel("team"); } }),
      el("button", { class: "btn", text: "Ask the team (#help)", onclick: () => { hubSel = "ch:help"; openPanel("team"); } }),
      c.can_invite ? el("button", { class: "btn primary", text: "Invite people", onclick: () => invitePerson(() => openPanel("academy")) }) : null) : joinRetry());
  if (kit) { const k = kitCards(kit); content.replaceChildren(el("div", { class: "home-grid" }, licenseCard, team), k.toolkit, folds("You and Roxxe", k.weekCard, k.learnedCard, coachCard(co))); }
  else content.replaceChildren(el("div", { class: "home-grid" }, licenseCard, toolkit, team));
}

function joinRetry() {
  const addr = el("input", { class: "input", placeholder: "Optional: address from your manager (like 192.168.1.20:47400)" });
  const out = el("p", { class: "help" });
  return el("div", {}, el("div", { class: "row" }, addr, el("button", { class: "btn primary", text: "Connect", onclick: async () => {
    out.textContent = "Looking for your company's Roxxe\u2026";
    const r = await api("/api/company/join", { method: "POST", body: { address: addr.value.trim() } });
    out.textContent = r.message; if (r.ok) openPanel("academy"); } })), out);
}

const copyBtn = (text, label = "Copy", said = "Copied") => el("button", { class: "btn", type: "button", text: label, onclick: async (ev) => {
  const b = ev.currentTarget; try { await navigator.clipboard.writeText(text); b.textContent = said; setTimeout(() => { b.textContent = label; }, 1800); } catch { toast("Select it and copy it.", 3000); } } });

// Invite one person: their name, employee or manager, then a link that opens Roxxe and connects them.
function invitePerson(done = () => {}) {
  const box = el("dialog", { class: "ask-box invite-box", "aria-label": "Invite someone" });
  const close = () => { box.close(); box.remove(); done(); };
  const name = el("input", { class: "input", placeholder: "Their name", maxlength: "60", autocomplete: "off", "aria-label": "Their name" });
  const early = el("input", { class: "input", placeholder: "Early access code", maxlength: "60", autocomplete: "off", spellcheck: "false", "aria-label": "Early access code" });
  const out = el("p", { class: "seat-err" }), go = el("button", { class: "btn primary", type: "button", text: "Make the invite" });
  const askEarly = el("div", { class: "hidden" }, el("p", { class: "help", text: "Type your early access code once to start inviting people." }), early);
  let seat = "employee";
  const kinds = [["employee", "Employee", "Their own Roxxe and your training."], ["manager", "Manager", "Their own Roxxe, and they can invite people too."]].map(([k, t, sub]) =>
    el("button", { class: "ask-choice", type: "button", role: "radio", "data-k": k, onclick: () => { seat = k; mark(); } }, el("b", { text: t }), el("span", { text: sub })));
  const mark = () => kinds.forEach(b => { b.classList.toggle("on", b.dataset.k === seat); b.setAttribute("aria-checked", String(b.dataset.k === seat)); });
  const here = state.business?.role === "owner";  // new people connect to the owner's Roxxe, so that's the one that sees them
  // First: who's nearby. A link is only for someone who isn't here.
  const near = () => box.replaceChildren(el("h3", { text: "Add someone to your team" }), nearbyPeople((x) => { close(); answerAsk(x, done); }),
    el("div", { class: "ask-row" }, el("button", { class: "link-btn far-link", type: "button", text: "They're not in the office", onclick: form }), el("button", { class: "btn", type: "button", text: "Close", onclick: close })));
  const form = () => {
    mark(); name.value = ""; out.textContent = ""; go.disabled = false; go.textContent = "Make the invite";
    box.replaceChildren(el("h3", { text: here ? "Invite someone who isn't here" : "Invite someone" }), el("p", { text: "You'll get a link to send them. It connects them to your team." }), name,
      el("div", { class: "invite-kinds", role: "radiogroup", "aria-label": "What they are" }, ...kinds), askEarly, out,
      el("div", { class: "ask-row" }, el("button", { class: "btn", type: "button", text: here ? "Back" : "Cancel", onclick: here ? near : close }), go));
    setTimeout(() => name.focus(), 40);
  };
  const make = async () => {
    if (go.disabled) return;
    if (!name.value.trim()) { out.textContent = "Type their name first."; name.focus(); return; }
    go.disabled = true; go.textContent = "Making it\u2026"; out.textContent = "";
    try {
      const r = await api("/api/invites", { method: "POST", body: { action: "invite", seat, name: name.value.trim(), early_code: early.value.trim() } });
      if (r.need_early) { askEarly.classList.remove("hidden"); out.textContent = r.message || ""; early.focus(); go.disabled = false; go.textContent = "Make the invite"; return; }
      ready(r.invite, r.owner);
    } catch (e) { out.textContent = e.message; go.disabled = false; go.textContent = "Make the invite"; }
  };
  const ready = async (x, owner) => {
    const rem = owner ? await api("/api/team/remote").catch(() => null) : null, first = x.name.split(/\s+/)[0];
    const away = rem && !rem.on ? el("div", { class: "invite-away" }, el("p", { class: "help", text: `Does ${first} work outside your office? Turn on Remote employees so their Roxxe can reach yours.` }),
      el("button", { class: "btn", type: "button", text: "Turn on", onclick: async () => { try { await api("/api/team/remote", { method: "POST", body: { on: true } }); away.replaceChildren(el("p", { class: "help", text: "Remote employees is on." })); } catch (e) { toast(e.message, 5000); } } })) : null;
    box.replaceChildren(el("h3", { text: `${first}'s invite is ready` }), el("p", { text: `Send ${first} this link. It shows them how to get Roxxe, then opens it and connects them to your team.` }),
      el("div", { class: "invite-link", text: x.link }),
      el("div", { class: "row" }, copyBtn(x.link, "Copy the link"), el("button", { class: "btn", type: "button", text: "Write the email", onclick: async (ev) => {
        const b = ev.currentTarget; b.disabled = true;
        try { toast((await api("/api/invites", { method: "POST", body: { action: "email", code: x.code } })).message, 5000, "check"); } catch (e) { toast(e.message, 6000); } b.disabled = false; } })),
      el("p", { class: "help", text: "It works for one person on one computer. Keep your Roxxe open while they join." }), away,
      el("div", { class: "ask-row" }, el("button", { class: "btn", type: "button", text: "Invite another", onclick: here ? near : form }), el("button", { class: "btn primary", type: "button", text: "Done", onclick: close })));
  };
  go.onclick = make;
  [name, early].forEach(i => { i.onkeydown = (e) => { if (e.key === "Enter") make(); }; });
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  if (here) near(); else form();
  document.body.append(box); box.showModal();
}

// A computer nearby that's ready to join: type the number on its screen, and it's added. Nothing to do on the other side.
function answerAsk(x, done) {
  const box = el("dialog", { class: "ask-box invite-box", "aria-label": "Add someone nearby" });
  const close = () => { box.close(); box.remove(); done(); };
  const out = el("p", { class: "seat-err" }), go = el("button", { class: "btn primary", type: "button", text: "Add to my team" });
  const num = el("input", { class: "input num-in", placeholder: "0000", maxlength: "4", inputmode: "numeric", autocomplete: "off", "aria-label": "The number on their screen" });
  const name = el("input", { class: "input", placeholder: "Their name", maxlength: "60", autocomplete: "off", "aria-label": "Their name" });
  const early = el("input", { class: "input", placeholder: "Early access code", maxlength: "60", autocomplete: "off", spellcheck: "false", "aria-label": "Early access code" });
  const askEarly = el("div", { class: "hidden" }, el("p", { class: "help", text: "The number matches. Type your early access code once to start inviting people." }), early);
  num.oninput = () => { num.value = num.value.replace(/\D/g, ""); if (num.value.length === 4 && !name.value) name.focus(); };
  if (!x.here) name.value = x.name;
  let seat = "employee";
  const kinds = [["employee", "Employee", "Their own Roxxe and your training."], ["manager", "Manager", "Their own Roxxe, and they can invite people too."]].map(([k, t, sub]) =>
    el("button", { class: "ask-choice", type: "button", role: "radio", "data-k": k, onclick: () => { seat = k; mark(); } }, el("b", { text: t }), el("span", { text: sub })));
  const mark = () => kinds.forEach(b => { b.classList.toggle("on", b.dataset.k === seat); b.setAttribute("aria-checked", String(b.dataset.k === seat)); });
  go.onclick = async () => {
    if (go.disabled) return;
    const label = go.textContent; go.disabled = true; go.textContent = "Checking the number\u2026"; out.textContent = "";
    try {
      const r = await api("/api/invites", { method: "POST", body: { action: "accept", ask: x.id, seat, number: num.value, name: name.value.trim(), early_code: early.value.trim() } });
      if (r.need_early) { askEarly.classList.remove("hidden"); out.textContent = r.message || ""; early.focus(); go.disabled = false; go.textContent = label; return; }
      close(); toast(r.message, 5000, "check");
      for (const ms of [4000, 9000, 15000]) setTimeout(done, ms);  // they show up on the team a few seconds later
    } catch (e) { out.textContent = e.message; go.disabled = false; go.textContent = label; if (/number/i.test(e.message)) { num.value = ""; num.focus(); } }
  };
  [num, name, early].forEach(i => { i.onkeydown = (e) => { if (e.key === "Enter") go.click(); }; });
  mark();
  box.append(...[el("h3", { text: `Add ${x.name}?` }), el("p", { text: x.here ? "Type the 4-digit number that's on their screen. Then Roxxe adds them by itself." : `Check that ${x.name}'s screen shows this number.` }),
    x.here ? num : el("div", { class: "code-box", text: x.number }), x.here ? name : null, el("div", { class: "invite-kinds", role: "radiogroup", "aria-label": "What they are" }, ...kinds), askEarly, out,
    el("div", { class: "ask-row" }, el("button", { class: "btn", type: "button", text: "Cancel", onclick: close }), go)].filter(Boolean));
  box.addEventListener("cancel", (e) => { e.preventDefault(); close(); });
  document.body.append(box); box.showModal(); if (x.here) num.focus();
}
const askingList = (list, done) => el("div", { class: "invite-list" }, ...list.map(x => el("div", { class: "new-seat" },
  el("div", { class: "grow" }, el("b", { text: x.name }), el("div", { class: "help", text: x.here ? "On the setup screen now" : `number ${x.number} \u00b7 asked ${ago(x.at)}` })),
  el("button", { class: "btn primary", type: "button", text: "Add", onclick: () => answerAsk(x, done) }),
  x.here ? null : el("button", { class: "link-btn", type: "button", text: "Not now", onclick: async () => {
    try { await api("/api/invites", { method: "POST", body: { action: "decline", ask: x.id } }); } catch {} done(); } }))));
// The people nearby, kept fresh while it's on the screen
function nearbyPeople(pick) {
  const list = el("div", {}), box = el("div", { class: "near-people" }, list);
  let up = false, was = null;
  const look = async () => {
    if (!box.isConnected) { if (up) clearInterval(timer); return; }
    up = true;
    const all = (await api("/api/invites").catch(() => null))?.asking;
    if (!all || JSON.stringify(all) === was) return;
    was = JSON.stringify(all);
    list.replaceChildren(all.length ? askingList(all, look) : el("div", { class: "near-none" }, el("b", { text: "Looking for new computers\u2026" }), el("ol", {},
      el("li", { text: "Open Roxxe on their computer. It needs the newest version and the same Wi-Fi as yours." }),
      el("li", { text: "Stop at the setup page that shows a 4-digit number." }),
      el("li", { text: "Their computer shows up here by itself. Press Add and type the number." })),
      el("p", { class: "help", text: "A computer that already belongs to a company doesn't show up. If it was set up by mistake, use Settings > Account > Start Over on it." })));
    if (pick) list.querySelectorAll(".btn.primary").forEach((b, i) => { b.onclick = null; b.replaceWith(el("button", { class: "btn primary", type: "button", text: "Add", onclick: () => pick(all[i]) })); });
  };
  const timer = setInterval(look, 2000); setTimeout(look, 30);
  return box;
}

// Someone started Roxxe over on their computer: they're off the team, and the manager decides about the seat.
const leftList = (list, done) => el("div", { class: "invite-list" }, ...list.map(x => {
  const say = async (action) => { try { const r = await api("/api/invites", { method: "POST", body: { action, id: x.id } }); toast(r.message, 5000, "check"); } catch (e) { toast(e.message, 5000); } done(); };
  return el("div", { class: "new-seat" },
    el("div", { class: "grow" }, el("b", { text: `${x.name} started Roxxe over` }), el("div", { class: "help", text: `${ago(x.at)} \u00b7 Everything on their computer was erased. Keep the seat if they're coming back.` })),
    el("button", { class: "btn", type: "button", text: "Keep seat", onclick: () => say("left_keep") }),
    el("button", { class: "btn danger", type: "button", text: "Close seat", onclick: () => { if (confirm(`Close ${x.name}'s seat? They'd need a new invite to come back.`)) say("left_close"); } })); }));

// The invites nobody has used yet, each with Copy and Cancel
function inviteList(list, done) {
  return el("div", { class: "invite-list" }, ...list.map(x => el("div", { class: "new-seat" },
    el("div", { class: "grow" }, el("b", { text: x.name }), el("div", { class: "help", text: `${x.seat === "manager" ? "Manager" : "Employee"} \u00b7 invited ${ago(x.at)}` })),
    copyBtn(x.link, "Copy the link"),
    el("button", { class: "link-btn", type: "button", text: "Cancel", onclick: async () => {
      if (!confirm(`Cancel ${x.name}'s invite? The link stops working.`)) return;
      try { toast((await api("/api/invites", { method: "POST", body: { action: "cancel", code: x.code } })).message, 4000, "check"); done(); } catch (e) { toast(e.message, 6000); } } }))));
}

// Someone left: remove them, and delete their seat or keep it for the next person.
function removePerson(p, done) {
  const first = p.name.split(/\s+/)[0];
  const box = el("dialog", { class: "ask-box", "aria-label": `Remove ${p.name}` });
  const close = () => { box.close(); box.remove(); };
  const go = async (keep) => {
    box.querySelectorAll("button").forEach(b => b.disabled = true);
    try {
      const r = await api(`/api/team/${p.id}${keep ? "?keep=true" : ""}`, { method: "DELETE" });
      done();
      box.replaceChildren(el("h3", { text: r.new_code ? "New code" : "Done" }), el("p", { text: r.message }),
        r.new_code ? el("div", { class: "new-seat" }, el("b", { text: r.new_code }), el("button", { class: "btn", text: "Copy", onclick: async (ev) => { await navigator.clipboard.writeText(r.new_code); ev.currentTarget.textContent = "Copied"; } })) : null,
        el("div", { class: "ask-row" }, el("button", { class: "btn primary", text: "OK", onclick: close })));
    } catch (e) { close(); toast(e.message, 5000); }
  };
  box.append(el("h3", { text: `Remove ${p.name}?` }),
    el("p", { text: `${first}'s Roxxe locks and the company's knowledge comes off that Mac the next time it checks in, usually within a minute or two. Their own files aren't touched.` }),
    el("button", { class: "ask-choice danger", onclick: () => go(false) }, el("b", { text: "Remove and delete the seat" }), el("span", { text: "Their code stops working for good. If you pay monthly, the bill gets one seat smaller from the next charge." })),
    el("button", { class: "ask-choice", onclick: () => go(true) }, el("b", { text: "Remove, keep the seat" }), el("span", { text: "You get a new code for the next person. The bill stays the same." })),
    el("div", { class: "ask-row" }, el("button", { class: "btn", text: "Cancel", onclick: close })));
  box.addEventListener("cancel", () => setTimeout(() => box.remove()));
  document.body.append(box);
  box.showModal();
}

function renderSetup(content, c) {
  // A new manager starts with an early access code; everyone else opens their manager's invite, which fills the code in.
  const fmt = (v) => { const n = v.toUpperCase().replace(/[^A-Z0-9]/g, "").slice(0, 15); return [n.slice(0, 3), ...(n.slice(3).match(/.{1,4}/g) || [])].filter(Boolean).join("-"); };
  const dots = (i) => i < 0 ? null : el("div", { class: "seat-dots" }, ...[0, 1, 2].map(k => el("i", { class: k === i ? "on" : k < i ? "done" : "" })));
  const shell = (i, ...kids) => { const card = el("div", { class: "seat-card" }, dots(i), ...kids); content.replaceChildren(el("div", { class: "seat-wrap" }, card)); return card; };

  const pasted = (text) => (/RX[ME](?:-?[A-Z0-9]{4}){3}/i.exec(text || "") || [""])[0];  // a code, or a whole invite link
  const watchLink = (node, use) => {  // an invite that was opened (or a code that was just copied) while this screen shows
    let seen = "", up = false;
    const look = async () => {
      if (!node.isConnected) { if (up) clearInterval(timer); return; }  // (it's drawn a moment before it's on the page)
      up = true;
      const o = await api("/api/company/offered").catch(() => null);
      if (!o || !o.code || o.code === seen || !node.isConnected) return;
      seen = o.code; use(o);
    };
    const timer = setInterval(look, 1500); setTimeout(look, 200);
  };

  const stepStart = () => {
    const pick = (title, sub, go) => el("button", { class: "ask-choice", type: "button", onclick: go }, el("b", { text: title }), el("span", { text: sub }));
    const card = shell(0, el("div", { class: "seat-mark brand" }, el("span", { class: "seat-orb" })),
      el("h2", { text: "Welcome to Roxxe" }), el("p", { class: "help", text: "How are you starting?" }),
      pick("I run the team", "Set up your company with your early access code.", stepEarly),
      pick("I'm joining a team", "Your manager adds you, or sent you an invite.", stepNearby),
      nearbyBox(null, true),
      c.seat_closed ? el("p", { class: "seat-err", text: "Your manager closed your seat. Ask them for a new invite to keep using Roxxe." }) : null,
      el("p", { class: "seat-fine", text: "Your chats and files never leave this computer." }));
    watchLink(card, (o) => { if (o.how === "link") stepCode(o.code); });
  };

  // While a setup screen shows, managers on this Wi-Fi see this computer. The number goes on their screen, and they do the rest.
  const nearbyBox = (name = null, small = false) => {
    const num = el("div", { class: "code-box" + (small ? " small" : ""), text: "\u2022\u2022\u2022\u2022" }), help = el("p", { class: "help" });
    const box = el("div", { class: "near-box" + (small ? " slim" : "") }, small ? null : el("b", { text: "Your number" }), num, help);
    let up = false, busy = false;
    const beat = async () => {
      if (!box.isConnected) { if (up) clearInterval(timer); return; }
      up = true; if (busy) return; busy = true;
      const n = await api("/api/nearby", { method: "POST", body: { name: name ? name.value.trim() : "" } }).catch(() => null);
      busy = false;
      if (!n || !box.isConnected) return;
      if (n.state === "joined") { clearInterval(timer); const now = { ...(await api("/api/company")), message: n.message }; stepLogin(() => stepDone(now, false), false); return; }
      if (n.number) num.textContent = n.number;
      const team = (n.near || []).map(x => x.name).filter((x, i, l) => l.indexOf(x) === i).join(" and ");
      help.textContent = n.state === "joining" ? `You're in. Connecting to ${n.company}\u2026` : n.message || (team
        ? `${team} can see this computer. ${small ? "Joining them? Tell your manager this number." : "Tell your manager this number and they'll add you."}`
        : small ? "Joining a team? Your manager types this number in their Roxxe." : "Looking for your manager's Roxxe. It has to be open on the same Wi-Fi.");
    };
    const timer = setInterval(beat, 1500); setTimeout(beat, 150);
    return box;
  };
  const stepNearby = () => {
    const name = el("input", { class: "input", placeholder: "Your name", maxlength: "60", autocomplete: "name", "aria-label": "Your name" });
    const card = shell(0, el("div", { class: "seat-mark brand" }, el("span", { class: "seat-orb" })),
      el("h2", { text: "Join your team" }), el("p", { class: "help", text: "Your manager adds you from their Roxxe. There's nothing to press here." }),
      name, nearbyBox(name), el("button", { class: "link-btn", text: "I have an invite link or code", onclick: () => stepCode() }), el("button", { class: "link-btn", text: "Back", onclick: stepStart }));
    watchLink(card, (o) => { if (o.how === "link") stepCode(o.code); });
  };

  const stepEarly = () => {
    const out = el("p", { class: "seat-err" });
    const early = el("input", { class: "input", placeholder: "Early access code", maxlength: "60", autocomplete: "off", spellcheck: "false", "aria-label": "Early access code" });
    const company = el("input", { class: "input", placeholder: "Your company's name", maxlength: "60", autocomplete: "organization", "aria-label": "Your company's name" });
    const name = el("input", { class: "input", placeholder: "Your name", maxlength: "60", autocomplete: "name", "aria-label": "Your name" });
    const go = el("button", { class: "btn primary seat-go", text: "Set up my company" });
    const card = shell(0, el("div", { class: "seat-pill mgr" }, icon("team"), el("span", { text: "Manager" })),
      el("h2", { text: "Set up your company" }),
      el("p", { class: "help", text: "Type the early access code you got from Roxxe. You'll invite your team next." }),
      early, company, name, go, out, el("button", { class: "link-btn", text: "Back", onclick: stepStart }));
    watchLink(card, (o) => { if (o.how === "link") stepCode(o.code); });
    run(go, out, [early, company, name], "Setting up\u2026", async () => {
      if (!early.value.trim()) { early.focus(); throw new Error("Type your early access code first."); }
      if (!company.value.trim()) { company.focus(); throw new Error("Type your company's name first."); }
      if (!name.value.trim()) { name.focus(); throw new Error("Type your name first."); }
      const r = await api("/api/company/early", { method: "POST", body: { early_code: early.value.trim(), company_name: company.value.trim(), your_name: name.value.trim() } });
      stepLogin(() => stepDone(r, true), false); });
  };

  const stepCode = (from = "") => {
    const out = el("p", { class: "seat-err", text: c.seat_closed ? "Your manager closed this seat. Ask them for a new code to keep using Roxxe." : "" });
    const code = el("input", { class: "seat-code", placeholder: "RXM-XXXX-XXXX-XXXX", maxlength: "18", spellcheck: "false", autocomplete: "off", "aria-label": "Invite code" });
    const word = c.role ? "Sign In" : "Continue";
    const go = el("button", { class: "btn primary seat-go", text: word, disabled: true }), tip = el("div", { class: "seat-tip" });
    code.oninput = () => { const at = code.selectionStart === code.value.length; code.value = fmt(code.value); if (at) code.selectionStart = code.selectionEnd = code.value.length;
      go.disabled = code.value.replace(/-/g, "").length < 15; out.textContent = ""; };
    code.onpaste = (e) => { const t = pasted(e.clipboardData?.getData("text")); if (t) { e.preventDefault(); code.value = fmt(t); code.oninput(); } };
    const check = async () => {
      if (go.disabled) return;
      go.disabled = true; go.textContent = "Checking\u2026"; out.textContent = "";
      try { const seat = await api("/api/company/check", { method: "POST", body: { code: code.value } }); stepName(seat); }
      catch (e) { out.textContent = e.message; go.disabled = false; go.textContent = word; code.classList.remove("shake"); void code.offsetWidth; code.classList.add("shake"); }
    };
    code.onkeydown = (e) => { if (e.key === "Enter") check(); };
    go.onclick = check;
    shell(0, el("div", { class: "seat-mark brand" }, el("span", { class: "seat-orb" })),
      el("h2", { text: c.role ? "Sign in to Roxxe" : "Join your team" }),
      el("p", { class: "help", text: c.role ? `Type your seat code. Everything you've set up for ${c.company_name || "your company"} is still here.`
        : "Open the invite link from your manager and this fills itself in. Or paste the link or code here." }),
      code, tip, go, out, c.role ? null : el("button", { class: "link-btn", text: "Back", onclick: stepStart }),
      el("p", { class: "seat-fine", text: "Your code is checked with roxxe.online. Your chats and files never leave this computer." }));
    setTimeout(() => code.focus(), 60);
    const fill = (v) => { code.value = fmt(v); code.oninput(); go.focus(); };
    // An opened invite is checked by itself on a new Roxxe (you still press Join). One that's already set up waits for Sign In.
    const link = (v) => { fill(v); if (c.role) tip.replaceChildren("Your code is filled in. If it came from your manager, press Sign In."); else check(); };
    if (from) link(from);
    watchLink(code, (o) => {
      if (o.how === "link") { if (o.code !== from) link(o.code); }
      else if (!code.value) tip.replaceChildren(el("button", { class: "btn", type: "button", text: "Use the code you copied", onclick: () => { fill(o.code); tip.replaceChildren(); } }));
    });
  };

  const stepName = async (seat) => {
    if (seat.known_name) {  // set up before: keep everything, nothing to ask
      try { const r = await api("/api/company/activate", { method: "POST", body: { code: seat.code } }), next = () => stepDone(r, r.role === "owner", true);
        if (r.wants_login) stepLogin(next, true); else next(); }
      catch (e) { toast(e.message, 6000); stepCode(); }
      return;
    }
    const mgr = seat.seat === "manager" && !seat.member, lead = seat.seat === "manager", out = el("p", { class: "seat-err" });
    const company = mgr ? el("input", { class: "input", placeholder: "Your company's name", maxlength: "60", autocomplete: "organization" }) : null;
    const name = el("input", { class: "input", placeholder: "Your name", maxlength: "60", autocomplete: "name", value: seat.name || "" });
    const role = lead ? null : el("select", { class: "input" }, el("option", { value: "", text: "What do you do?", disabled: true, selected: true }),
      ...seat.roles.filter(r => r !== "Owner or manager").map(r => el("option", { value: r, text: r })));
    const go = el("button", { class: "btn primary seat-go", text: mgr ? "Set up Roxxe" : "Join my team" });
    const done = async () => {
      if (company && !company.value.trim()) { out.textContent = "Type your company's name first."; company.focus(); return; }
      if (!name.value.trim()) { out.textContent = "Type your name first."; name.focus(); return; }
      go.disabled = true; go.textContent = mgr ? "Setting up\u2026" : "Finding your team\u2026";
      try {
        const r = await api("/api/company/activate", { method: "POST", body: { code: seat.code, your_name: name.value.trim(), job_role: role ? role.value : "", company_name: company ? company.value.trim() : "" } });
        stepLogin(() => stepDone(r, mgr), false);
      } catch (e) { out.textContent = e.message; go.disabled = false; go.textContent = mgr ? "Set up Roxxe" : "Join my team"; }
    };
    name.onkeydown = (e) => { if (e.key === "Enter") done(); };
    go.onclick = done;
    shell(1, el("div", { class: "seat-pill " + (lead ? "mgr" : "emp") }, icon(lead ? "team" : "badge"), el("span", { text: lead ? "Manager" : "Employee" })),
      el("h2", { text: mgr || !seat.company ? "Create your account" : `Join ${seat.company}` }),
      el("p", { class: "help", text: mgr ? "You'll run Roxxe for your company: your team, the Company Brain and the Control Center."
        : lead ? "You'll be on the team as a manager, and you can invite people too. Nobody sees your chats or files."
        : "Your manager sees your training progress, never your chats or files." }),
      company, name, role, go, out,
      el("button", { class: "link-btn", text: "Use a different code", onclick: () => stepCode() }));
    setTimeout(() => (company || name).focus(), 60);
  };

  // The person's own sign-in: an email and a password, kept on this Mac (login.py)
  const pass = (label, ac) => el("input", { class: "input", type: "password", placeholder: label, maxlength: "200", autocomplete: ac, "aria-label": label });
  const mail = () => el("input", { class: "input", type: "email", placeholder: "Email", maxlength: "120", autocomplete: "username", "aria-label": "Email", spellcheck: "false" });
  const run = (go, out, inputs, busy, work) => {
    const label = go.textContent;
    go.onclick = async () => { if (go.disabled) return; go.disabled = true; go.textContent = busy; out.textContent = "";
      try { await work(); } catch (e) { out.textContent = e.message; go.disabled = false; go.textContent = label; } };
    inputs.forEach((x, i) => { x.onkeydown = (e) => { if (e.key === "Enter") (inputs[i + 1] && !inputs[i + 1].value ? inputs[i + 1].focus() : go.click()); }; });
    setTimeout(() => (inputs.find(x => !x.value) || inputs[0]).focus(), 60);
  };

  const stepLogin = async (next, canSkip) => {
    const out = el("p", { class: "seat-err" }), email = mail(), p1 = pass("Password (8 characters or more)", "new-password"), p2 = pass("Type it again", "new-password");
    let mine = "";
    try { const a = await api("/api/account"); email.value = a.email || ""; mine = a.seat_code || ""; } catch {}
    const go = el("button", { class: "btn primary seat-go", text: "Create sign-in" });
    shell(1, el("div", { class: "seat-mark brand" }, el("span", { class: "seat-orb" })),
      el("h2", { text: "Create your sign-in" }),
      el("p", { class: "help", text: "Keeps other people who use this Mac out of your Roxxe." }),
      email, p1, p2, go, out,
      canSkip ? el("button", { class: "link-btn", text: "Not now", onclick: async () => { await api("/api/signin", { method: "POST", body: { action: "later" } }).catch(() => {}); next(); } }) : null,
      el("p", { class: "seat-fine", text: "Your email and password stay on this computer." }),
      mine ? el("div", { class: "keep-code" }, el("p", { class: "seat-fine", text: "Keep this code somewhere safe. If you forget your password, it sets a new one." }),
        el("div", { class: "new-seat" }, el("b", { text: mine }), copyBtn(mine))) : null);
    run(go, out, [email, p1, p2], "Saving\u2026", async () => {
      if (p1.value !== p2.value) throw new Error("The two passwords don't match.");
      await api("/api/signin", { method: "POST", body: { action: "create", email: email.value.trim(), password: p1.value } }).then(r => r.touch_name && !r.touch ? stepTouch(r.touch_name, next) : next()); });
  };

  const stepTouch = (what, next) => {
    const out = el("p", { class: "seat-err" }), go = el("button", { class: "btn primary seat-go", text: `Turn on ${what}` });
    shell(1, el("div", { class: "seat-mark brand" }, el("span", { class: "seat-orb" })),
      el("h2", { text: `Open Roxxe with ${what}?` }),
      el("p", { class: "help", text: "Touch the sensor instead of typing your password. Your password still works any time." }),
      go, out, el("button", { class: "link-btn", text: "Not now", onclick: next }));
    run(go, out, [go], "Touch the sensor\u2026", async () => { await api("/api/signin", { method: "POST", body: { action: "touch", on: true } }); next(); });
  };

  const stepSignIn = () => {
    const out = el("p", { class: "seat-err" }), email = mail(), p = pass("Password", "current-password");
    const go = el("button", { class: "btn primary seat-go", text: "Sign In" });
    shell(-1, el("div", { class: "seat-mark brand" }, el("span", { class: "seat-orb" })),
      el("h2", { text: "Welcome back" }), el("p", { class: "help", text: "Sign in to open Roxxe." }),
      email, p, go, out, el("button", { class: "link-btn", text: "Forgot your password?", onclick: stepForgot }));
    run(go, out, [email, p], "Signing in\u2026", async () => { await api("/api/signin", { method: "POST", body: { action: "signin", email: email.value.trim(), password: p.value } }); location.reload(); });
  };

  const stepForgot = () => {
    const out = el("p", { class: "seat-err" }), p = pass("New password (8 characters or more)", "new-password");
    const code = el("input", { class: "seat-code", placeholder: "RXM-XXXX-XXXX-XXXX", maxlength: "18", spellcheck: "false", autocomplete: "off", "aria-label": "Seat code" });
    code.oninput = () => { code.value = fmt(code.value); };
    const go = el("button", { class: "btn primary seat-go", text: "Set new password" });
    shell(-1, el("h2", { text: "Set a new password" }),
      el("p", { class: "help", text: "Type this Roxxe's code. It's in your invite, or the one you kept when you set up your company." }),
      code, p, go, out, el("button", { class: "link-btn", text: "Back", onclick: stepSignIn }));
    run(go, out, [code, p], "Saving\u2026", async () => { await api("/api/signin/reset", { method: "POST", body: { code: code.value, password: p.value } }); location.reload(); });
  };

  const stepDone = async (r, mgr, before = false) => {
    const first = (r.your_name || "").split(/\s+/)[0];
    shell(2, el("div", { class: "seat-mark ok" }, icon("check")),
      el("h2", { text: before ? `Welcome back, ${first}.` : `You're in, ${first}.` }),
      el("p", { class: "help", text: before ? `Your ${mgr ? "manager" : "employee"} seat is on. Everything you had for ${r.company_name || "your company"} is still here.` : mgr ? `Roxxe is ready for ${r.company_name}. Next: get to know your company, then invite your team.`
        : r.joined ? `You're on the ${r.company_name} team. Start with your AI License: about 15 minutes.` : (r.message || "Roxxe will connect to your team when you're on the office Wi-Fi.") }),
      el("button", { class: "btn primary seat-go", text: before ? "Continue" : mgr ? "Show me my company" : r.seat === "manager" ? "Open Roxxe" : "Start my AI License", onclick: async () => {
        await businessStart(); if (before) closePanel(); else if (mgr) openPanel("academy"); else { closePanel(); if (r.seat !== "manager") sendNow("start my AI license"); } } }));
  };
  if (c.locked) stepSignIn();
  else if (c.role && !c.needs_seat && c.wants_login) stepLogin(async () => { await businessStart(); closePanel(); }, true);
  else if (c.role) stepCode();
  else stepStart();
}

// ---------- The Company Brain: what Roxxe knows about how this company runs ----------
let brainTimer = null, brainFilter = null, brainFind = "";
async function renderBrain(content) {
  const draw = async () => {
    let b;
    try { b = await api("/api/brain"); } catch (e) { content.replaceChildren(el("div", { class: "notice", text: e.message })); return; }
    if (content.querySelector("input:focus, textarea:focus")) return;  // don't redraw under someone typing
    const act = async (body) => { try { await api("/api/brain", { method: "POST", body }); document.activeElement?.blur(); draw(); return true; } catch (e) { toast(e.message, 5000); return false; } };
    const cov = b.coverage, secLabel = Object.fromEntries(b.sections.map(x => [x.key, x.label]));
    const ring = el("div", { class: "brain-ring", style: `--p:${cov.score}` }, el("b", { text: `${cov.score}%` }), el("span", { text: "known" }));
    const ask = el("input", { class: "input", placeholder: b.owner ? "Ask anything about your company\u2026" : `Ask anything about ${b.company}\u2026` });
    ask.onkeydown = (e) => { if (e.key === "Enter" && ask.value.trim()) sendNow(ask.value.trim()); };
    const hero = el("div", { class: "brain-hero" }, ring,
      el("div", { class: "grow" },
        el("h3", { text: cov.facts ? `Roxxe knows ${cov.facts} things about ${b.company}` : `Roxxe doesn't know ${b.company} yet` }),
        el("p", { class: "help", text: b.owner
          ? (cov.facts ? `Weakest: ${cov.weakest.map(x => x.label.toLowerCase()).join(", ")}. Every answer helps your whole team.` : "Talk with Roxxe for 10 minutes and it learns how your business runs. Then anyone on your team can ask it anything.")
          : "Everything here comes from your company. Ask anything, or teach Roxxe something new." }),
        el("div", { class: "row" }, ask, el("button", { class: "btn", text: "Ask", onclick: () => ask.value.trim() && sendNow(ask.value.trim()) })),
        el("div", { class: "row" }, b.owner
          ? [el("button", { class: "btn primary", onclick: () => sendNow("interview me about my company") }, icon("chat"), cov.facts ? " Keep talking" : " Start the talk"),
             el("span", { class: "help", text: "Or press the mic and say \u201clet's talk about my company\u201d: Roxxe keeps listening, like a phone call." })]
          : [el("button", { class: "btn primary", text: "Show me around", onclick: () => sendNow("show me around") })])));
    const parts = [hero], teach = [];
    if (b.owner) {
      const r = b.research || {};
      const url = el("input", { class: "input", placeholder: "yourwebsite.com", value: r.url || "" });
      const busy = r.state === "running";
      const share = el("input", { type: "checkbox" }), shareRow = el("label", { class: "help share-row" }, share, " My team can use what's in them");
      const picker = el("input", { type: "file", multiple: true, class: "hidden", accept: ".pdf,.docx,.xlsx,.xlsm,.csv,.txt,.md" });
      picker.onchange = async () => {
        const fd = new FormData(); for (const f of picker.files) fd.append("files", f);
        toast("Reading your documents\u2026", 3000);
        try {
          const res = await fetch("/api/brain/files?share=" + share.checked, { method: "POST", body: fd });
          const j = await res.json(); if (!res.ok) throw new Error(j.detail || "That didn't work.");
          const bad = j.files.filter(f => !f.ok), ok = j.files.length - bad.length;
          toast((ok ? `Added ${ok} document${ok === 1 ? "" : "s"}. ` : "") + bad.map(f => `${f.name}: ${f.why}`).join(" "), bad.length ? 9000 : 5000);
        } catch (e) { toast(e.message, 6000); }
        document.activeElement?.blur(); draw();
      };
      teach.push(
        fold("brain-site", { ic: "globe", title: "Your website", right: busy ? "Reading\u2026" : r.state === "done" ? `${r.pages} pages read` : r.state === "failed" ? "Needs a look" : "Not added", open: busy || r.state === "failed" || !cov.facts },
          el("p", { class: "help", text: "Roxxe reads only your website (every page, even ones built with JavaScript) and files every fact with the page it came from." }),
          el("div", { class: "row" }, url, el("button", { class: "btn" + (busy ? "" : " primary"), text: busy ? "Reading\u2026" : "Research", disabled: busy,
            onclick: () => act({ action: "research", url: url.value.trim() }) })),
          r.state ? el("p", { class: "help" + (r.state === "failed" ? " warn" : ""), text: r.state === "running" ? `${r.step || "Working"}\u2026 ${r.pages || 0} pages, ${r.facts || 0} facts so far`
            : r.state === "done" ? `Done ${ago(r.done_at)}: ${r.pages} pages, ${r.facts} new facts.${r.changed?.length ? " Changed: " + r.changed.slice(0, 4).join(", ") + "." : ""} Roxxe checks again every week.` : (r.error || "That didn't work.") }) : null,
          b.study?.queue ? el("p", { class: "help", text: `Still reading closely: ${b.study.queue} piece${b.study.queue === 1 ? "" : "s"} to go. Roxxe does this a little at a time, only when it won't slow your Mac.` }) : null),
        fold("brain-docs", { ic: "folder", title: "Company documents", right: b.study?.docs?.length ? plural(b.study.docs.length, "file") : "None yet" },
          el("p", { class: "help", text: "Menus, price lists, policies, manuals, spreadsheets. Roxxe reads PDF, Word, Excel, CSV and text files. They never leave this computer." }),
          shareRow, el("button", { class: "btn primary", text: "Add documents", onclick: () => picker.click() }), picker,
          b.study?.docs?.length ? el("p", { class: "help", text: "Added: " + b.study.docs.slice(-6).map(d => d.name + (d.share ? "" : " (only you)")).join(", ") }) : null),
        fold("brain-ideas", { ic: "bolt", title: "Ideas for your business", right: b.ideas.length || "" },
          el("p", { class: "help", text: "Specific ideas from everything Roxxe knows about you: customers, time, money." }),
          b.ideas.length ? el("ul", { class: "idea-list" }, ...b.ideas.slice(0, 6).map(i => el("li", { class: "k-" + i.kind, text: i.text }))) : null,
          el("button", { class: "btn" + (b.ideas.length ? "" : " primary"), text: b.ideas.length ? "More ideas" : "Get ideas", onclick: async (e) => {
            e.target.disabled = true; e.target.textContent = "Thinking\u2026"; await act({ action: "ideas" }); } })));
      const needs = [];
      for (const cf of b.conflicts) needs.push(el("div", { class: "need conflict" }, el("b", { text: "These disagree. Which is right?" }),
        ...[cf.old, cf.new].map(f => el("div", { class: "need-opt" }, el("span", { class: "grow", text: f.text }), el("em", { text: f.source }),
          el("button", { class: "btn", text: "Keep this", onclick: () => act({ action: "keep", id: f.id }) })))));
      for (const g of b.gaps.slice(0, 8)) {
        const inp = el("input", { class: "input", placeholder: "The answer (everyone will know it)" });
        needs.push(el("div", { class: "need gap" }, el("b", { text: `\u201c${g.q}\u201d` }),
          el("em", { text: `Asked ${g.n > 1 ? g.n + " times" : "once"}${g.who?.length ? " by " + g.who.join(", ") : ""} \u00b7 ${ago(g.at)}` }),
          el("div", { class: "row" }, inp, el("button", { class: "btn primary", text: "Save", onclick: () => inp.value.trim() && act({ action: "answer_gap", id: g.id, text: inp.value.trim() }) }),
            el("button", { class: "link-btn", text: "Dismiss", onclick: () => act({ action: "dismiss_gap", id: g.id }) }))));
      }
      for (const f of b.review.slice(0, 8)) needs.push(el("div", { class: "need review" }, el("span", { class: "grow", text: f.text }), el("em", { text: f.source }),
        el("div", { class: "row" }, el("button", { class: "btn", text: "Confirm", onclick: () => act({ action: "confirm", id: f.id }) }),
          el("button", { class: "link-btn", text: "Remove", onclick: () => act({ action: "remove", id: f.id }) }))));
      for (const f of b.stale.slice(0, 4)) needs.push(el("div", { class: "need stale" }, el("span", { class: "grow", text: `Still true? ${f.text}` }), el("em", { text: f.source }),
        el("div", { class: "row" }, el("button", { class: "btn", text: "Yes", onclick: () => act({ action: "confirm", id: f.id }) }),
          el("button", { class: "link-btn", text: "Not any more", onclick: () => act({ action: "remove", id: f.id }) }))));
      for (const f of (b.leads || []).slice(-6)) needs.push(el("div", { class: "need review" }, el("b", { text: "Found online. Is this about you?" }), el("span", { class: "grow", text: f.text }), el("em", { text: f.source }),
        el("div", { class: "row" }, el("button", { class: "btn", text: "Yes, keep it", onclick: () => act({ action: "confirm", id: f.id }) }),
          el("button", { class: "link-btn", text: "Not us", onclick: () => act({ action: "remove", id: f.id }) }))));
      if (needs.length) parts.push(folds(null, fold("brain-needs", { ic: "alert", title: "Needs you", sub: "Quick questions only you can answer", right: needs.length, tone: "warn" },
        el("p", { class: "help", text: "Questions your team asked that Roxxe couldn't answer, facts that disagree, and what your team taught Roxxe." }), ...needs)));
    }
    const secSel = el("select", { class: "input", "aria-label": "Topic" }, ...b.sections.filter(x => x.key !== "examples").map(x => el("option", { value: x.key, text: x.label })));
    if (brainFilter && brainFilter !== "examples") secSel.value = brainFilter;
    secSel.onchange = () => { brainFilter = secSel.value; };
    const newFact = el("input", { class: "input grow", placeholder: b.owner ? "Add a fact (e.g. We close at 3pm on Christmas Eve)" : "Teach Roxxe something about the company" });
    const add = () => newFact.value.trim() && act({ action: "add", sec: secSel.value, text: newFact.value.trim() });
    newFact.onkeydown = (e) => { if (e.key === "Enter") add(); };
    const factRow = f => el("div", { class: "line fact" + (f.status === "conflict" ? " conflict" : "") },
      el("div", { class: "line-main" }, f.text, el("small", { title: `How sure: ${["", "a guess", "probably", "sure"][f.conf] || ""}`, text: f.source })),
      b.owner ? ib("trash", "Remove", () => act({ action: "remove", id: f.id })) : null);
    const topics = el("div", { class: "folds-box" });
    const find = el("input", { class: "input", type: "search", placeholder: "Search what Roxxe knows", value: brainFind });
    const pctOf = Object.fromEntries(cov.sections.map(x => [x.key, x.pct]));
    const drawTopics = () => {
      const q = brainFind.trim().toLowerCase(), groups = {};
      for (const f of b.facts) if (f.status !== "removed" && (!q || (f.text + " " + (secLabel[f.sec] || "")).toLowerCase().includes(q))) (groups[f.sec] = groups[f.sec] || []).push(f);
      const rows = b.sections.filter(x => groups[x.key]).map(x => {
        const items = groups[x.key], box = el("div", { class: "lines" });
        const fill = n => box.replaceChildren(...items.slice(0, n).map(factRow), ...(items.length > n ? [el("button", { class: "link-btn lines-more", type: "button", text: `Show ${items.length - n} more`, onclick: () => fill(9999) })] : []));
        fill(q ? 9999 : 12);
        const d = fold("brain:" + x.key, { title: x.label, right: el("span", { class: "fold-right" }, el("i", { class: "mini-bar", style: `--w:${pctOf[x.key] ?? 0}%`, title: `${pctOf[x.key] ?? 0}% known` }), el("span", { class: "fold-n", text: String(items.length) })) }, box);
        if (q) d.open = true;
        return d;
      });
      topics.replaceChildren(...(rows.length ? rows : [el("p", { class: "folds-empty", text: q ? `Nothing about \u201c${brainFind.trim()}\u201d yet.` : b.owner ? "Nothing yet. Start the talk above and watch this fill up." : "Nothing yet. Your manager is teaching Roxxe about the company." })]));
    };
    find.oninput = () => { brainFind = find.value; drawTopics(); };
    drawTopics();
    parts.push(el("section", { class: "folds" },
      el("div", { class: "folds-top" }, el("h3", { class: "folds-title", text: `What Roxxe knows \u00b7 ${b.facts.filter(f => f.status !== "removed").length}` }), find),
      topics));
    parts.push(folds(b.owner ? "Teach Roxxe more" : "Teach Roxxe",
      fold("brain-add", { ic: "pencil", title: b.owner ? "Add a fact yourself" : "Teach it something", open: !b.owner }, el("div", { class: "add-row" }, newFact, secSel, el("button", { class: "btn primary", text: b.owner ? "Add" : "Teach", onclick: add }))),
      ...teach));
    const last = [];
    if (b.profile) last.push(fold("brain-profile", { ic: "doc", title: `How ${b.company} works`, sub: "One page for the whole team" },
      el("div", { class: "profile-card" }, ...b.profile.parts.flatMap(p => [el("h4", { text: p.title }), el("ul", {}, ...p.facts.map(t => el("li", { text: t })))]))));
    if (b.owner) last.push(fold("brain-reset", { ic: "trash", title: "Start over" },
      el("p", { class: "help", text: `Erase everything Roxxe knows about ${b.company} and teach it again from scratch. Your team and their AI Licenses stay.` }),
      el("button", { class: "btn danger", text: "Erase company memory", onclick: () => {
        if (!confirm(`Erase everything Roxxe knows about ${b.company}?\n\nFacts, interview answers, the website study, documents and ideas will be deleted. Your team and their AI Licenses stay.\n\nThis can't be undone.`)) return;
        brainFilter = null; act({ action: "reset" }).then((ok) => ok && toast("Roxxe's company memory is empty. Start the talk or research your website to begin again.", 6000)); } })));
    parts.push(folds("More", ...last));
    content.replaceChildren(...parts.filter(Boolean));
    if (b.owner && b.research?.state === "running") { clearTimeout(brainTimer); brainTimer = setTimeout(() => { if (panelOpen === "brain" && content.isConnected) draw(); }, 4000); }
  };
  await draw();
}

async function renderControl(content) {
  const initials = (n) => (n || "?").split(/\s+/).map(w => w[0]).slice(0, 2).join("").toUpperCase();
  let rulesText = null, askingNow = "";
  const draw = async () => {
    let t, v = null;
    let asking = [], left = [];
    try { [t, v, { asking, left }] = await Promise.all([api("/api/team"), hubCall({ action: "view" }).catch(() => null), api("/api/invites").then(r => ({ asking: r.asking || [], left: r.left || [] })).catch(() => ({ asking: [], left: [] }))]); askingNow = [...asking, ...left].map(x => x.id).join(); }
    catch (e) { content.replaceChildren(el("div", { class: "notice", text: e.message })); return; }
    if (rulesText === null) rulesText = v?.rules || "";
    const editing = content.querySelector(".rules-box textarea:focus, .savings-box input:focus");
    if (editing) return;  // don't redraw under someone typing
    const n = (k) => t.counts[k] || 0;
    const asks = t.people.reduce((a, p) => a + (p.progress.week_asks || 0), 0);
    const fileIn = el("input", { type: "file", accept: ".roxxelicense,application/json", class: "hidden" });
    fileIn.onchange = async () => {
      try { const r = await api("/api/team/license-file", { method: "POST", body: JSON.parse(await fileIn.files[0].text()) }); toast(r.message, 4000, "check"); draw(); }
      catch (e) { toast(e.message, 6000); } };
    const unreadFrom = (id) => v ? (v.unread[dmCh("owner", id)] || 0) : 0;
    const T = t.totals || {}, names = T.cat_names || {};
    const card = (p) => {
      const pr = p.progress || {}, lic = pr.license, total = pr.lessons_total || 6, st = p.stats || {};
      const pct = lic && !["quiz", "practical"].includes(pr.stage) ? 100 : Math.round(100 * (pr.lessons_done || 0) / total);
      const un = unreadFrom(p.id), flags = (st.flags || []).length;
      const wk = Object.entries(st.week || {}).sort((a, b) => b[1] - a[1]), tasks = wk.reduce((a, [, k]) => a + k, 0);
      const doing = st.last_cat ? `${st.active ? "Working on" : "Last:"} ${(names[st.last_cat] || st.last_cat).toLowerCase()} · ${ago(st.last_at)}` : "No Roxxe use yet";
      return el("div", { class: "home-card person-card s-" + p.status + (p.online ? " is-online" : "") },
        el("div", { class: "person-top" },
          el("span", { class: "avatar", text: initials(p.name) }, el("i", { class: "presence" + (p.online ? " on" : "") })),
          el("div", { class: "grow" }, el("b", { text: p.name + (p.you ? " (you)" : "") }),
            el("div", { class: "help", text: `${p.job_role || ""}${p.job_role ? " · " : ""}${p.you || p.online ? "Online now" : "Offline · seen " + ago(p.last_seen)}` })),
          flags ? el("span", { class: "flag-pill", title: "Safety alerts in the last 30 days" }, icon("shield"), String(flags)) : null,
          el("span", { class: `status-pill s-${p.status}`, text: p.status_words })),
        el("div", { class: "progress" }, el("i", { style: `width:${pct}%` })),
        el("div", { class: "person-doing" }, el("span", { class: "dot" + (st.active ? " on" : "") }), el("span", { text: doing })),
        el("div", { class: "person-facts" },
          el("span", { text: `${tasks} task${tasks === 1 ? "" : "s"} this week` }),
          el("span", { text: `${hrs(st.week_minutes)} saved` }),
          el("span", { text: lic ? `Test ${lic.quiz}/10 · Practical ${lic.practical}/12${p.verified ? "" : " (unverified)"}` : `${pr.lessons_done || 0} of ${total} lessons` }),
          el("span", { text: lic ? `License until ${fmtDate(lic.expires)}` : " " })),
        wk.length ? el("div", { class: "use-chips" }, ...wk.slice(0, 3).map(([k, v]) => el("span", { class: "use-chip", text: `${names[k] || k} · ${v}` }))) : null,
        p.you ? null : el("div", { class: "row" },
          el("button", { class: "btn", onclick: () => { hubSel = "dm:" + p.id; openPanel("team"); } }, "Message", un ? el("span", { class: "hub-count", text: String(un) }) : null),
          p.status === "licensed" ? null : el("button", { class: "btn", text: "Remind", onclick: async () => {
            try { await hubCall({ action: "task", to: p.id, kind: "training", text: "Finish your AI License", ask: "continue my AI license" });
              await hubCall({ action: "post", to: p.id, text: `Hi ${p.name.split(/\s+/)[0]}! Friendly reminder to finish your AI License: say "continue my AI license" to Roxxe. Thanks!` });
              toast(`Reminded ${p.name}. They get a pop-up.`, 3500, "check"); } catch (e) { toast(e.message, 5000); } } }),
          el("button", { class: "link-btn", text: "Remove", onclick: async () => {
            removePerson(p, draw); } })));
    };
    let ins = null;
    try { ins = await api("/api/insights"); } catch {}
    const insightsCard = ins && ins.insights.length ? el("div", { class: "home-card insights-card" },
      el("div", { class: "kit-head" }, el("h3", {}, icon("sparkle"), " What Roxxe noticed"),
        el("button", { class: "btn", text: "Weekly report", onclick: () => sendNow("weekly report") })),
      el("ul", { class: "insight-list" }, ...ins.insights.map(i => el("li", { class: "k-" + i.kind }, el("span", { class: "grow", text: i.text }),
        i.label ? el("button", { class: "btn", text: i.label, onclick: async () => {
          if (i.panel) openPanel(i.panel); else if (i.ask) sendNow(i.ask);
          else if (i.action === "nudge") { const r = await hubCall({ action: "nudge" }); toast(r.nudged ? `Reminded ${r.nudged}.` : "Everyone is licensed!", 4000, "check"); } } }) : null)))) : null;
    const trend = T.last_week_minutes ? Math.round(100 * (T.week_minutes - T.last_week_minutes) / T.last_week_minutes) : null;
    const banner = el("div", { class: "value-banner" },
      el("div", { class: "vb-main" }, el("span", { class: "vb-kicker", text: "Roxxe saved your business" }),
        el("b", { class: "vb-num", text: money(T.money_month) }),
        el("span", { class: "vb-sub", text: `in the last 30 days · about ${money(T.money_year)} a year` })),
      el("div", { class: "vb-split" },
        el("div", {}, el("b", { text: `${T.month_hours || 0} h` }), el("span", { text: `of work done for you (${money(T.money_time)} at ${money(T.savings?.wage)}/h)` })),
        el("div", {}, el("b", { text: money(T.money_cloud) }), el("span", { text: `a month you don't pay for a cloud AI plan (${t.people.length} × ${money(T.savings?.cloud)})` })),
        el("div", {}, el("b", { text: trend == null ? "—" : `${trend >= 0 ? "+" : ""}${trend}%` }), el("span", { text: "time saved vs. last week" }))));
    const maxUse = Math.max(1, ...(T.top || []).map(([, v]) => v));
    const usage = fold("ctl-usage", { ic: "chart", title: "What your team uses Roxxe for", right: `${asks} this week` },
      el("p", { class: "help", text: "This week, by kind of work. Counts only: never what anyone typed." }),
      (T.top || []).length ? el("div", { class: "use-bars" }, ...T.top.map(([k, v]) => el("div", { class: "use-bar" },
        el("span", { text: names[k] || k }), el("i", { style: `--w:${Math.round(100 * v / maxUse)}%` }), el("b", { text: String(v) }))))
        : el("p", { class: "help", text: "Nothing yet this week." }));
    const safety = fold("ctl-safety", { ic: "shield", title: "Safety alerts", right: (T.flags || []).length || "None", tone: (T.flags || []).length ? "warn" : "" },
      el("p", { class: "help", text: "When someone types a card number, password or key into Roxxe, or asks for something harmful. You see who and when, never what was typed. Harmful requests are refused." }),
      (T.flags || []).length ? el("ul", { class: "flag-list" }, ...T.flags.slice(0, 8).map(f => el("li", {},
        el("b", { text: f.name }), el("span", { text: f.words }), el("em", { text: ago(f.at) }))))
        : el("p", { class: "ok-line", text: "✓ No safety alerts in the last 30 days." }));
    const wageIn = el("input", { class: "input", type: "number", min: "0", step: "1", value: String(T.savings?.wage ?? 22) });
    const cloudIn = el("input", { class: "input", type: "number", min: "0", step: "1", value: String(T.savings?.cloud ?? 30) });
    const rem = await api("/api/team/remote").catch(() => ({ on: false }));
    const remoteRow = switchRow(rem.on ? "On: remote employees can connect" : "Let people join and work from outside the office", rem.on, async (on, input) => {
      try { await api("/api/team/remote", { method: "POST", body: { on } }); input.parentElement.querySelector("span:last-child").textContent = on ? "On: remote employees can connect" : "Let people join and work from outside the office";
            toast(on ? "Remote employees on. Keep your Roxxe open so it can answer them." : "Remote employees off", 4500, "check"); }
      catch (e) { input.checked = !on; toast(e.message); } });
    const savingsBox = fold("ctl-savings", { ic: "sliders", title: "How savings are counted", right: `${money(T.savings?.wage)}/hour`, tone: "savings-box" },
      el("p", { class: "help", text: "Each task Roxxe does is counted as the minutes it saves (an email about 6, a document about 12). Change the numbers to match your business." }),
      el("label", { class: "field" }, el("span", { text: "Average pay per hour ($)" }), wageIn),
      el("label", { class: "field" }, el("span", { text: "A cloud AI plan per person, per month ($)" }), cloudIn),
      el("div", { class: "row" }, el("button", { class: "btn", text: "Save", onclick: async () => {
        await api("/api/team/savings", { method: "POST", body: { wage: wageIn.value, cloud: cloudIn.value } }); toast("Saved.", 2500, "check"); wageIn.blur(); cloudIn.blur(); draw(); } })));
    const rulesIn = el("textarea", { class: "input", rows: "5", placeholder: "For example:\n- Sign every customer email \u201cThe Sweet Crumbs team\u201d.\n- Never promise refunds or discounts. Say a manager will follow up.\n- Our tone is warm and simple. No slang." });
    rulesIn.value = rulesText;
    rulesIn.oninput = () => { rulesText = rulesIn.value; };
    content.replaceChildren(...[
      asking.length ? el("div", { class: "home-card asking-card" }, el("h3", { text: asking.length === 1 ? "Someone nearby is ready to join" : `${asking.length} people nearby are ready to join` }), askingList(asking, draw)) : null,
      left.length ? el("div", { class: "home-card asking-card" }, el("h3", { text: "Someone left your team" }), leftList(left, draw)) : null,
      banner,
      insightsCard,
      el("div", { class: "home-grid stats" }, ...[["Online now", `${T.online || 0}`, `of ${t.people.length}`], ["Tasks this month", String(T.month_tasks || 0), ""],
        ["Licensed", String(n("licensed")), `of ${t.people.length}`], ["In training", String(n("in_progress") + n("test") + n("not_started")), ""],
        ["Safety alerts", String(T.flags_30d || 0), "30 days"], ["Uses this week", String(asks), ""]].map(([k, val, sub]) =>
        el("div", { class: "home-card stat" + (k === "Safety alerts" && T.flags_30d ? " warn" : "") }, el("b", { text: val }), el("span", { text: k + (sub ? ` · ${sub}` : "") })))),
      section("Your team", `${t.people.length} ${t.people.length === 1 ? "person" : "people"} at ${t.company_name}. Live: who's online, what kind of work Roxxe is doing for them, time saved and training. Never anyone's chats or files.`,
        el("div", { class: "home-actions" },
          el("button", { class: "btn primary", text: "Invite people", onclick: () => invitePerson(draw) }),
          el("button", { class: "btn", text: "Announce to everyone", onclick: () => { hubSel = "announcements"; openPanel("team"); } }),
          el("button", { class: "btn", text: "Give a task", onclick: () => { hubSel = "tasks"; openPanel("team"); } }),
          n("licensed") < t.people.length ? el("button", { class: "btn", text: "Remind everyone who isn't licensed", onclick: async () => {
            const r = await hubCall({ action: "nudge" }); toast(r.nudged ? `Reminded ${r.nudged}. They got a message and a training task.` : "Everyone is licensed!", 5000, "check"); } }) : null),
        el("div", { class: "people-grid" }, ...t.people.map(card))),
      (t.invites || []).length ? folds("Invites", fold("ctl-invites", { ic: "mail", title: "Waiting to join", right: String(t.invites.length) }, inviteList(t.invites, draw))) : null,
      folds("This week", usage, safety),
      folds("Set up", fold("ctl-rules", { ic: "rules", title: "Company AI rules", sub: "How every Roxxe on your team writes and answers", tone: "rules-box" },
        el("p", { class: "help", text: "Every Roxxe on your team follows these when it writes or answers: how to sign emails, what never to promise, your tone." }),
        rulesIn, el("div", { class: "row" }, el("button", { class: "btn primary", text: "Save rules", onclick: async () => {
          try { await hubCall({ action: "rules", text: rulesIn.value }); rulesText = rulesIn.value; toast("Saved. Everyone's Roxxe follows them now.", 4000, "check"); } catch (e) { toast(e.message, 5000); } } }))),
      savingsBox,
      fold("ctl-add", { ic: "team", title: "Connect by hand", right: t.join_code }, el("p", { class: "help", text: "Invites connect people by themselves. If one can't find your Roxxe, use these. On the office Wi-Fi their Roxxe finds yours by itself; if it can't, they type the address." }),
        el("div", { class: "code-box", text: t.join_code }), el("p", { class: "help", text: `Address: ${t.address}` })),
      fold("ctl-remote", { ic: "globe", title: "Remote employees", right: rem.on ? "On" : "Off" }, el("p", { class: "help", text: "People working from home or another place connect to your team through a private, locked mailbox on roxxe.online. Everything is scrambled with your team code before it leaves a Mac, so the website can't read names, messages or results." }),
        remoteRow,
        el("p", { class: "help", text: "Without it, someone not on the office Wi-Fi can still download their license file in My Training and email it to you." }),
        el("button", { class: "btn", text: "Add a license file", onclick: () => fileIn.click() }), fileIn))].filter(Boolean));
  };
  await draw();
  const tid = controlTimer = setInterval(() => { if (panelOpen === "control" && content.isConnected) draw(); else clearInterval(tid); }, 15000);
  const near = setInterval(async () => {  // someone started or stopped asking: show it within a few seconds
    if (panelOpen !== "control" || !content.isConnected) { clearInterval(near); return; }
    const r = await api("/api/invites").catch(() => null);
    if (r && [...(r.asking || []), ...(r.left || [])].map(x => x.id).join() !== askingNow) draw();
  }, 3000);
}
let hubTimer = null, hubSel = "announcements", hubData = null, hubBadgeTimer = null;
const hubCall = (body) => api("/api/hub", { method: "POST", body });
const hubTime = (ts) => { const d = new Date(ts * 1000), now = new Date();
  return d.toDateString() === now.toDateString() ? d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : d.toLocaleDateString([], { month: "short", day: "numeric" }); };
const hubUnread = (v) => v.msgs.filter(m => m.kind === "announce" && !m.read_by_me).length + (v.owner ? 0 : v.tasks.filter(t => !t.done_by_me).length)
  + Object.entries(v.unread || {}).reduce((a, [ch, k]) => a + (ch.startsWith("dm:") || (v.owner && ch === "help") ? k : 0), 0);

function hubBadgeLoop() {
  if (hubBadgeTimer) return;
  const tick = async () => { try { const v = await hubCall({ action: "view" }); const n = hubUnread(v);
    const b = $("#team-badge"); if (b) { b.textContent = n; b.classList.toggle("hidden", !n); } } catch {} };
  tick(); hubBadgeTimer = setInterval(tick, 20000);
}

async function renderTeam(content) {
  const side = el("div", { class: "hub-side" }), pane = el("div", { class: "hub-pane" });
  content.replaceChildren(el("div", { class: "hub" }, side, pane));
  let drawnSel = null;
  const draw = async () => {
    let v;
    try { v = await hubCall({ action: "view" }); } catch (e) { pane.replaceChildren(el("div", { class: "notice", text: e.message })); return; }
    hubData = v;
    const me = v.me, people = Object.fromEntries(v.people.map(p => [p.id, p]));
    const unreadAnn = v.msgs.filter(m => m.kind === "announce" && !m.read_by_me).length;
    const openTasks = v.tasks.filter(t => v.owner || !t.done_by_me).length;
    const item = (key, label, iconName, count, extra) => el("button", { class: "hub-item" + (hubSel === key ? " on" : ""), type: "button",
      onclick: () => { hubSel = key; draw(); } }, iconName === "person" ? null : iconName ? icon(iconName) : el("span", { class: "hash", text: "#" }), el("span", { text: label }),
      extra || null, count ? el("span", { class: "hub-count", text: count }) : null);
    const dmLast = (id) => v.msgs.filter(m => m.ch === dmCh(me, id)).slice(-1)[0];
    side.replaceChildren(...[
      el("div", { class: "hub-co", text: v.company_name || "Your team" }), v.offline ? el("div", { class: "help warn", text: "Offline: showing your last copy" }) : null,
      item("announcements", "Announcements", "bell", unreadAnn),
      item("tasks", v.owner ? "Tasks & training" : "My tasks", "check", v.owner ? 0 : openTasks),
      el("div", { class: "hub-label", text: "Channels" }),
      ...v.channels.map(ch => item("ch:" + ch, ch, null, hubSel === "ch:" + ch ? 0 : (v.unread || {})[ch] || 0,
        v.owner && !["general", "help", "wins"].includes(ch) ? el("span", { class: "ch-x", title: `Remove #${ch}`, onclick: async (e) => { e.stopPropagation();
          if (!confirm(`Remove #${ch} and its messages?`)) return; await hubCall({ action: "channel_delete", ch }); if (hubSel === "ch:" + ch) hubSel = "announcements"; draw(); } }, "\u00d7") : null)),
      v.owner ? el("button", { class: "hub-item add", type: "button", onclick: async () => { const n = prompt("New channel name (like sales or front-desk)"); if (!n) return;
        try { await hubCall({ action: "channel", name: n }); draw(); } catch (e) { toast(e.message, 5000); } } }, el("span", { text: "+ Add a channel" })) : null,
      el("div", { class: "hub-label", text: "People" }),
      ...v.people.filter(p => p.id !== me).map(p => item("dm:" + p.id, p.name + (p.owner ? " (manager)" : ""), "person", hubSel === "dm:" + p.id ? 0 : (v.unread || {})[dmCh(me, p.id)] || 0, el("span", { class: "dot " + (p.online ? "on" : ""), title: p.online ? "Online" : "Away" }))),
      el("div", { class: "hub-label", text: "Shared" }),
      item("prompts", "Team prompts", "sparkle", 0), item("handbook", "Company handbook", "book", 0),
      v.owner ? item("phone", "Your phone", "phone", 0) : null].filter(Boolean));
    side.querySelectorAll(".hub-item > span.dot").forEach(d => d.parentElement.prepend(d));
    const fresh = drawnSel !== hubSel; drawnSel = hubSel;
    if (hubSel === "announcements") return drawAnnouncements(pane, v, fresh, draw);
    if (hubSel === "tasks") return drawTasks(pane, v, fresh, draw);
    if (hubSel === "prompts") return drawPrompts(pane, v, fresh, draw);
    if (hubSel === "handbook") return drawHandbook(pane, v, fresh, draw);
    if (hubSel === "phone") return fresh && drawPhone(pane);
    if (hubSel.startsWith("ch:")) return drawChat(pane, v, { ch: hubSel.slice(3), title: "#" + hubSel.slice(3) }, fresh, draw);
    if (hubSel.startsWith("dm:")) { const id = hubSel.slice(3); return drawChat(pane, v, { to: id, ch: dmCh(me, id), title: people[id]?.name || "Message" }, fresh, draw); }
  };
  await draw();
  const tid = hubTimer = setInterval(() => {
    if (!pane.isConnected || panelOpen !== "team") return clearInterval(tid);  // an old copy of the screen: stop it
    if (!document.querySelector(".hub-pane textarea:focus, .hub-pane input:focus")) draw();
  }, 4000);
}
const dmCh = (a, b) => "dm:" + [a, b].sort().join(":");

function hubHead(pane, title, help, ...actions) {
  return el("div", { class: "hub-head" }, el("div", {}, el("h3", { text: title }), help ? el("p", { class: "help", text: help }) : null), el("div", { class: "row" }, ...actions));
}
function hubComposer(placeholder, onSend, extras) {
  const ta = el("textarea", { class: "input", rows: "2", placeholder });
  const send = async () => { const t = ta.value.trim(); if (!t) return; try { await onSend(t); ta.value = ""; } catch (e) { toast(e.message, 5000); } };
  ta.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
  return el("div", { class: "hub-compose" }, ta, el("div", { class: "row" }, extras || null, el("button", { class: "btn primary", text: "Send", onclick: send })));
}
function hubMsg(m, v) {
  const mine = m.by === v.me;
  if (m.kind === "shoutout") return el("div", { class: "hub-msg shout" }, el("div", { class: "who" }, el("b", { text: m.name }), el("span", { class: "when", text: hubTime(m.ts) })),
    el("div", { class: "t" }, el("b", { text: "Shout-out to " + m.to_name + ": " }), m.text));
  if (m.kind === "poll") {
    const total = (m.counts || []).reduce((a, b) => a + b, 0);
    return el("div", { class: "hub-msg poll" }, el("div", { class: "who" }, el("b", { text: m.name }), el("span", { class: "when", text: "poll · " + hubTime(m.ts) })),
      el("div", { class: "t", text: m.text }), ...m.options.map((o, i) => el("button", { class: "poll-opt" + (m.my_vote === i ? " on" : ""), type: "button",
        onclick: async () => { await hubCall({ action: "vote", id: m.id, choice: i }); openPanel("team"); } },
        el("i", { style: `width:${total ? Math.round(100 * m.counts[i] / total) : 0}%` }), el("span", { text: o }), el("small", { text: String(m.counts[i] || 0) }))));
  }
  return el("div", { class: "hub-msg" + (mine ? " mine" : "") + (m.nudge ? " nudge" : "") },
    el("div", { class: "who" }, el("b", { text: mine ? "You" : m.name }), el("span", { class: "when", text: hubTime(m.ts) })), el("div", { class: "t", text: m.text }));
}

function drawChat(pane, v, where, fresh, redraw) {
  const msgs = v.msgs.filter(m => m.ch === where.ch);
  if ((v.unread || {})[where.ch]) hubCall({ action: "seen", ch: where.ch }).then(() => { const b = $("#team-badge"); if (b) b.textContent = Math.max(0, (+b.textContent || 0) - (v.unread[where.ch] || 0)) || ""; b?.classList.toggle("hidden", !+b.textContent); }).catch(() => {});
  const feed = el("div", { class: "hub-feed" }, ...(msgs.length ? msgs.map(m => hubMsg(m, v)) : [el("p", { class: "help", text: where.to ? "Say hi! Only the two of you can see this." : "No messages yet. Start the conversation." })]));
  const old = pane.querySelector(".hub-feed");
  if (!fresh && old) { const atEnd = old.scrollHeight - old.scrollTop - old.clientHeight < 60; old.replaceWith(feed); if (atEnd) feed.scrollTop = feed.scrollHeight; return; }
  const others = v.people.filter(p => p.id !== v.me);
  const extras = where.to ? null : el("div", { class: "row" },
    el("button", { class: "btn", type: "button", text: "Poll", onclick: async () => {
      const q = prompt("Poll question (like: Pizza or tacos for Friday?)"); if (!q) return;
      const opts = (prompt("Choices, separated by commas", "Yes, No") || "").split(",").map(x => x.trim()).filter(Boolean);
      try { await hubCall({ action: "poll", ch: where.ch, text: q, options: opts }); redraw(); } catch (e) { toast(e.message, 5000); } } }),
    others.length ? el("button", { class: "btn", type: "button", text: "Shout-out", onclick: async () => {
      const who = prompt("Who's the shout-out for?\n" + others.map((p, i) => `${i + 1}. ${p.name}`).join("\n"), "1"); const p = others[parseInt(who, 10) - 1]; if (!p) return;
      const what = prompt(`What did ${p.name} do great?`); if (!what) return;
      try { await hubCall({ action: "shoutout", to: p.id, text: what }); hubSel = "ch:wins"; openPanel("team"); } catch (e) { toast(e.message, 5000); } } }) : null);
  pane.replaceChildren(hubHead(pane, where.title, where.to ? "Private: only the two of you." : where.ch === "help" ? "Ask the team anything. Your manager gets a pop-up." : null),
    feed, hubComposer(where.to ? `Message ${where.title}` : `Message #${where.ch}`, async (t) => { await hubCall({ action: "post", ch: where.ch, to: where.to, text: t }); await redraw(); }, extras));
  feed.scrollTop = feed.scrollHeight;
}

function drawAnnouncements(pane, v, fresh, redraw) {
  const anns = v.msgs.filter(m => m.kind === "announce").reverse();
  const unread = anns.filter(m => !m.read_by_me).map(m => m.id);
  if (unread.length) hubCall({ action: "read", ids: unread }).catch(() => {});
  const list = el("div", { class: "hub-feed" }, ...(anns.length ? anns.map(m => el("div", { class: "hub-ann" + (m.important ? " important" : "") },
    el("div", { class: "who" }, el("b", { text: m.name }), el("span", { class: "when", text: hubTime(m.ts) }), m.important ? el("span", { class: "status-pill s-expiring", text: "Important" }) : null),
    el("div", { class: "t", text: m.text }),
    v.owner ? el("div", { class: "help", text: m.not_read.length ? `Read by ${m.read_by.length} · not yet: ${m.not_read.join(", ")}` : `Read by everyone \u2713` }) : null,
    v.owner ? el("button", { class: "link-btn", text: "Remove", onclick: async () => { await hubCall({ action: "delete_msg", id: m.id }); redraw(); } }) : null))
    : [el("p", { class: "help", text: v.owner ? "Nothing yet. Post your first announcement above: everyone gets it as a pop-up on their screen." : "No announcements yet." })]));
  if (!fresh && pane.querySelector(".hub-feed")) { pane.querySelector(".hub-feed").replaceWith(list); return; }
  const imp = el("input", { type: "checkbox" });
  const compose = v.owner ? el("div", { class: "home-card" },
    hubComposer("Tell everyone something (like: We close at 3pm on Friday)", async (t) => { await hubCall({ action: "announce", text: t, important: imp.checked }); imp.checked = false; toast("Sent to everyone.", 3000, "check"); await redraw(); },
      el("label", { class: "chk" }, imp, " Important")),
    el("p", { class: "help", text: "Tip: in the chat, say \u201ctell everyone ...\u201d and Roxxe will write it up for you." })) : null;
  pane.replaceChildren(...[hubHead(pane, "Announcements", v.owner ? "Goes to everyone as a pop-up. You'll see who has read it." : "From your manager."), compose, list].filter(Boolean));
}

function drawTasks(pane, v, fresh, redraw) {
  const tasks = [...v.tasks].reverse();
  const list = el("div", { class: "hub-feed" }, ...(tasks.length ? tasks.map(t => el("div", { class: "hub-task" + (t.done_by_me ? " done" : "") },
    v.owner ? null : el("input", { type: "checkbox", checked: t.done_by_me || null, onchange: async (e) => { await hubCall({ action: "task_done", id: t.id, undo: !e.target.checked }); redraw(); } }),
    el("div", { class: "grow" }, el("b", { text: t.text }), el("div", { class: "help", text: [t.kind === "training" ? "Training" : "Task", v.owner ? "for " + t.to_name : null, t.due ? "due " + t.due : null].filter(Boolean).join(" · ") }),
      v.owner && t.progress ? el("div", { class: "help", text: t.progress.length ? `${t.progress.filter(x => x.done).length} of ${t.progress.length} done` + (t.progress.some(x => !x.done) ? ` · waiting on ${t.progress.filter(x => !x.done).map(x => x.name).join(", ")}` : " \u2713") : "Nobody on the team yet" }) : null),
    !v.owner && t.ask && !t.done_by_me ? el("button", { class: "btn", text: "Start", onclick: () => sendNow(t.ask) }) : null,
    v.owner ? el("button", { class: "link-btn", text: "Remove", onclick: async () => { await hubCall({ action: "task_delete", id: t.id }); redraw(); } }) : null))
    : [el("p", { class: "help", text: v.owner ? "No tasks yet." : "Nothing on your list. \u2713" })]));
  if (!fresh && pane.querySelector(".hub-feed")) { pane.querySelector(".hub-feed").replaceWith(list); return; }
  let form = null;
  if (v.owner) {
    const who = el("select", { class: "input" }, el("option", { value: "all", text: "Everyone" }), ...v.people.filter(p => p.id !== "owner").map(p => el("option", { value: p.id, text: p.name })));
    const what = el("input", { class: "input", placeholder: "What needs doing? (like: Read the new returns policy)" });
    const due = el("input", { class: "input", placeholder: "Due (optional, like Friday)", style: "max-width:200px" });
    form = el("div", { class: "home-card" }, el("h3", { text: "Give a task" }), el("div", { class: "row wrap" }, what, who, due,
      el("button", { class: "btn primary", text: "Assign", onclick: async () => { try { await hubCall({ action: "task", text: what.value, to: who.value, due: due.value }); toast("Assigned. They get a pop-up.", 3000, "check"); openPanel("team"); } catch (e) { toast(e.message, 5000); } } })),
      el("div", { class: "row" }, el("button", { class: "btn", text: "Nudge everyone who isn't licensed", onclick: async () => {
        const r = await hubCall({ action: "nudge", due: due.value }); toast(r.nudged ? `Nudged ${r.nudged}. They got a message and a training task.` : "Everyone is licensed!", 5000, "check"); openPanel("team"); } })));
  }
  pane.replaceChildren(...[hubHead(pane, v.owner ? "Tasks & training" : "My tasks", v.owner ? "Assign work or training. Each person gets a pop-up and a to-do." : "From your manager. Tick them off when done."), form, list].filter(Boolean));
}

function drawPrompts(pane, v, fresh, redraw) {
  if (!fresh) return;
  const title = el("input", { class: "input", placeholder: "Name it (like: Polite payment reminder)" });
  const text = el("textarea", { class: "input", rows: "3", placeholder: "The request that worked well for you" });
  pane.replaceChildren(hubHead(pane, "Team prompts", "Requests that work well, shared by the team. Tap one to use it."),
    el("details", { class: "home-card" }, el("summary", { text: "Share a prompt with the team" }), title, text,
      el("button", { class: "btn primary", text: "Share", onclick: async () => { try { await hubCall({ action: "prompt", title: title.value, text: text.value }); toast("Shared with the team.", 3000, "check"); openPanel("team"); } catch (e) { toast(e.message, 5000); } } })),
    el("div", { class: "home-grid" }, ...(v.prompts.length ? v.prompts.map(p => el("div", { class: "home-card prompt-card" },
      el("div", { class: "row" }, el("b", { class: "grow", text: (p.pinned ? "\u2605 " : "") + p.title }),
        el("button", { class: "link-btn", text: (p.starred ? "Starred " : "Star ") + (p.stars || ""), onclick: async () => { await hubCall({ action: "star", id: p.id }); openPanel("team"); } })),
      el("p", { class: "help", text: p.text }), el("div", { class: "help", text: `Shared by ${p.name}${p.role ? " (" + p.role + ")" : ""}` }),
      el("div", { class: "row" }, el("button", { class: "btn", text: "Use it", onclick: () => fillChat(p.text) }),
        v.owner ? el("button", { class: "link-btn", text: p.pinned ? "Unpin" : "Pin to top", onclick: async () => { await hubCall({ action: "pin_prompt", id: p.id }); openPanel("team"); } }) : null,
        v.owner || p.by === v.me ? el("button", { class: "link-btn", text: "Remove", onclick: async () => { await hubCall({ action: "delete_prompt", id: p.id }); openPanel("team"); } }) : null)))
      : [el("p", { class: "help", text: "No shared prompts yet. When a request works well for you, share it here." })])));
}

function drawHandbook(pane, v, fresh, redraw) {
  if (!fresh) return;
  const editor = (page) => {
    const t = el("input", { class: "input", placeholder: "Title (like: Refunds and returns)", value: page?.title || "" });
    const b = el("textarea", { class: "input", rows: "10", placeholder: "Write it the way you'd explain it to a new hire. Roxxe answers the team's questions from this." });
    b.value = page?.text || "";
    return el("div", { class: "home-card" }, t, b, el("div", { class: "row" },
      el("button", { class: "btn primary", text: "Save", onclick: async () => { try { await hubCall({ action: "handbook", id: page?.id, title: t.value, text: b.value }); toast("Saved. Everyone's Roxxe can answer from it now.", 4000, "check"); openPanel("team"); } catch (e) { toast(e.message, 5000); } } }),
      page ? el("button", { class: "link-btn", text: "Delete page", onclick: async () => { if (!confirm("Delete this page?")) return; await hubCall({ action: "handbook_delete", id: page.id }); openPanel("team"); } }) : null));
  };
  pane.replaceChildren(...[hubHead(pane, "Company handbook", v.owner ? "Your policies, prices, hours and how-tos. Anyone can ask Roxxe about them, like \u201cwhat's our refund policy?\u201d" : "Ask Roxxe about any of this, like \u201cwhat's our refund policy?\u201d"),
    v.owner ? el("details", { class: "home-card" }, el("summary", { text: "Add a page" }), editor(null)) : null,
    ...(v.handbook.length ? v.handbook.map(p => el("details", { class: "home-card" }, el("summary", { text: p.title }),
      v.owner ? editor(p) : el("p", { class: "help pre", text: p.text })))
      : [el("p", { class: "help", text: v.owner ? "No pages yet. Start with the questions new hires always ask." : "Your manager hasn't added anything yet." })])].filter(Boolean));
}

async function drawPhone(pane) {
  const box = el("div", { class: "home-card" }, el("p", { class: "help", text: "Check your team, send announcements and chat from your phone while you're on the office Wi-Fi." }),
    el("button", { class: "btn primary", text: "Connect my phone", onclick: async () => {
      try { const r = await hubCall_phone(); box.replaceChildren(
        el("p", {}, "1. On your phone (same Wi-Fi), open: ", el("b", { text: r.url })),
        el("p", { text: "2. Type this code:" }), el("div", { class: "code-box", text: r.pin }),
        el("p", { class: "help", text: `The code works for ${r.minutes} minutes. Tip: on iPhone, tap Share → Add to Home Screen so it opens like an app.` })); } catch (e) { toast(e.message, 5000); } } }),
    el("button", { class: "link-btn", text: "Disconnect all phones", onclick: async () => { await api("/api/hub/phone", { method: "POST", body: { forget: true } }); toast("Phones disconnected.", 3000, "check"); } }));
  pane.replaceChildren(hubHead(pane, "Your phone", "A remote for your team, on your phone."), box);
}
const hubCall_phone = () => api("/api/hub/phone", { method: "POST", body: {} });

// ---------- Living colour: numbers count up, confetti for wins ----------
function countUp(root) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  root.querySelectorAll(".stat b").forEach(b => {
    const end = parseInt(b.textContent, 10); if (!(end > 0)) return;
    const t0 = performance.now(), dur = 700 + Math.min(end, 50) * 12;
    const step = (t) => { const k = Math.min(1, (t - t0) / dur); b.textContent = String(Math.round(end * (1 - Math.pow(1 - k, 3)))); if (k < 1) requestAnimationFrame(step); };
    b.textContent = "0"; requestAnimationFrame(step);
  });
}
function confetti(n = 80) {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  const cv = el("canvas", { class: "confetti" }); document.body.append(cv);
  const ctx = cv.getContext("2d"), W = cv.width = innerWidth * devicePixelRatio, H = cv.height = innerHeight * devicePixelRatio;
  const cols = ["#ffb547", "#ff5f8f", "#a56bff", "#4c8dff", "#2fd6b5", "#8fe07a"];
  const ps = Array.from({ length: n }, () => ({ x: W / 2 + (Math.random() - .5) * W * .3, y: H * .55, vx: (Math.random() - .5) * 22 * devicePixelRatio,
    vy: -(12 + Math.random() * 16) * devicePixelRatio, r: (4 + Math.random() * 5) * devicePixelRatio, a: Math.random() * 6, va: (Math.random() - .5) * .4, c: cols[Math.floor(Math.random() * cols.length)] }));
  const t0 = performance.now();
  const frame = (t) => {
    ctx.clearRect(0, 0, W, H);
    for (const p of ps) { p.vy += .55 * devicePixelRatio; p.vx *= .99; p.x += p.vx; p.y += p.vy; p.a += p.va;
      ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.a); ctx.fillStyle = p.c; ctx.globalAlpha = Math.max(0, 1 - (t - t0) / 2200); ctx.fillRect(-p.r, -p.r / 2, p.r * 2, p.r); ctx.restore(); }
    if (t - t0 < 2200) requestAnimationFrame(frame); else cv.remove();
  };
  requestAnimationFrame(frame);
}

// The side menu's groups (Company, Tools, More) fold away; what you fold stays folded
function setNavGroup(g, open, keep = true) {
  g.classList.toggle("closed", !open);
  g.querySelector(".nav-head").setAttribute("aria-expanded", String(open));
  if (keep) { foldState["nav:" + g.dataset.group] = open; try { localStorage.setItem("roxxe_folds", JSON.stringify(foldState)); } catch {} }
}
document.querySelectorAll(".nav-group").forEach(g => {
  const was = foldState["nav:" + g.dataset.group];
  if (was !== undefined) setNavGroup(g, was, false);
  g.querySelector(".nav-head").addEventListener("click", () => setNavGroup(g, g.classList.contains("closed")));
});

// Menu motion: one highlight pill that glides to the page you open, and a soft one that follows the mouse.
(function menuGlide() {
  const nav = document.querySelector(".side-nav");
  if (!nav) return;
  const pill = document.createElement("i"); pill.className = "nav-glide"; pill.setAttribute("aria-hidden", "true");
  const hover = document.createElement("i"); hover.className = "nav-hover"; hover.setAttribute("aria-hidden", "true");
  nav.prepend(hover); nav.prepend(pill);
  const place = (el, b) => {
    if (!b || b.classList.contains("hidden") || !b.offsetHeight) { el.style.opacity = "0"; return; }
    el.style.opacity = "1"; el.style.transform = `translateY(${b.offsetTop}px)`; el.style.height = b.offsetHeight + "px";
  };
  const sync = () => place(pill, nav.querySelector(".nav-btn.active"));
  new MutationObserver(sync).observe(nav, { subtree: true, attributes: true, attributeFilter: ["class"] });
  nav.addEventListener("pointerover", e => { const b = e.target.closest(".nav-btn"); if (b && !b.classList.contains("active")) place(hover, b); else hover.style.opacity = "0"; });
  nav.addEventListener("pointerleave", () => { hover.style.opacity = "0"; });
  addEventListener("resize", sync); setTimeout(sync, 300);
  // the brand orb in the menu and the big home orb glow while you type
  const box = document.querySelector(".composer-row textarea, #input");
  if (box) { box.addEventListener("focus", () => document.body.classList.add("typing")); box.addEventListener("blur", () => document.body.classList.remove("typing")); }
})();

// Business mode: the right menu buttons, and the setup screen the first time
async function businessStart() {
  try {
    const [b, c] = await Promise.all([api("/api/business"), api("/api/company")]);
    const off = new Set(b.business_mode ? b.extras.filter(x => !x.on).map(x => x.key) : []);
    $("#nav-gallery")?.classList.toggle("hidden", off.has("images"));
    $("#nav-control")?.classList.toggle("hidden", c.role !== "owner");
    $("#nav-brain")?.classList.toggle("hidden", !(c.role === "owner" || c.joined));
    $("#nav-team")?.classList.toggle("hidden", !(c.role === "owner" || c.joined));
    $("#nav-rules")?.classList.toggle("hidden", !c.role);
    $("#nav-value")?.classList.toggle("hidden", c.role !== "owner");
    if (typeof drawAccountChip === "function") drawAccountChip();
    if (c.role === "owner" || c.joined) hubBadgeLoop();
    const acad = document.querySelector('.nav-btn[data-panel="academy"]');
    if (acad && acad.lastChild) acad.lastChild.textContent = c.role === "owner" ? "My Company" : c.role === "employee" ? "My Training" : "Get started";
    if (b.business_mode) businessWelcome(c);
    state.business = { mode: b.business_mode, off, role: c.role, needsSeat: !!(c.needs_seat || c.locked || c.wants_login) };
    document.body.classList.toggle("needs-seat", state.business.needsSeat);  // nothing else until the seat code is in
    return state.business;
  } catch (e) { return null; }
}
// The chat's welcome screen, for the person using it: the owner, an employee in training, or a licensed employee
function businessWelcome(c) {
  const tag = document.querySelector("#empty-state .tagline");
  const licensed = ["licensed", "expiring"].includes(c.status);
  if (tag) tag.textContent = c.company_name ? `${c.company_name}'s private AI. Nothing leaves this computer.` : "Your company's private AI. Nothing leaves this computer.";
  const g = $("#greeting"), first = (c.your_name || "").trim().split(/\s+/)[0];
  if (g && first && !g.dataset.named) { g.textContent = g.textContent.replace(/[!.]$/, "") + ", " + first; g.dataset.named = "1"; }
  const btn = (label, iconName, onclick) => { const b = el("button", { class: "suggestion", type: "button", onclick }, el("span", { "data-icon": iconName }), label); b.querySelector("span").append(icon(iconName)); return b; };
  const quick = $("#quick"); if (!quick) return;
  const prompts = rolePrompts(c.job_role).slice(0, licensed ? 3 : 2).map(([t, q]) => btn(t, "sparkle", () => fillChat(q)));
  quick.replaceChildren(
    !c.role ? btn("Get started", "badge", () => openPanel("academy"))
      : c.role === "owner" ? btn("My company", "team", () => openPanel("academy"))
      : licensed ? btn("My license", "badge", () => sendNow("my AI license"))
      : btn(c.status === "not_started" ? "Start my AI License" : "Continue my AI License", "badge", () => sendNow(c.status === "not_started" ? "start my AI license" : "continue my AI license")),
    ...(c.role ? prompts : []));
  firstSteps(); weeklyCard(c.role);
  state.businessPlaceholder = licensed || c.role === "owner" ? "Ask for help with your work…" : "Ask me anything, or start your AI License…";
  if (!document.body.classList.contains("tile")) $("#input").placeholder = state.businessPlaceholder;
}
// Getting started (managers) / Your first day (employees): a small checklist under the greeting that ticks itself off
async function firstSteps() {
  const host = $("#empty-state"); if (!host) return;
  let d; try { d = await api("/api/first-steps"); } catch { return; }
  const old = document.querySelector(".first-steps");
  const sig = JSON.stringify(d);
  if (old && old.dataset.sig === sig) return;  // nothing changed: leave it alone (no flicker)
  old?.remove();
  if (d.hidden || !d.steps?.length) return;
  const su = d.steps.find(s => s.key === "setup");
  if (su && !su.done && !localStorage.getItem("roxxe_setup_shown")) {  // a new manager: open setup once by itself
    localStorage.setItem("roxxe_setup_shown", "1");
    setTimeout(() => { if (startScreenShowing()) openPanel("setup"); }, 600);
  }
  const mark = key => api("/api/first-steps", { method: "POST", body: { key } }).catch(() => {});
  const run = (st) => {
    const [kind, arg] = [st.do[1].split(":")[0], st.do[1].slice(st.do[1].indexOf(":") + 1)];
    if (["hello", "ask", "rules"].includes(st.key) && d.role !== "owner") mark(st.key);  // things only the click can tell
    if (kind === "panel" && arg === "invite") invitePerson(firstSteps);
    else if (kind === "panel") {
      openPanel(arg);
      if (st.key === "website") setTimeout(() => { const w = document.querySelector('.panel input[placeholder="yourwebsite.com"]'), d = w?.closest("details");
        if (d) { d.open = true; d.scrollIntoView({ block: "center" }); } w?.focus(); }, 700);
    } else if (kind === "say") sendNow(arg); else fillChat(arg);
  };
  const next = d.steps.find(s => !s.done);
  const card = el("section", { class: "first-steps", "aria-label": "Getting started" },
    el("div", { class: "fs-head" },
      el("div", {}, el("b", { text: d.role === "owner" ? "Get Roxxe ready for your team" : "Your first day with Roxxe" }),
        el("span", { class: "fs-count", text: `${d.done} of ${d.total}` })),
      el("button", { class: "fs-hide", type: "button", title: "Hide", "aria-label": "Hide this checklist",
        onclick: () => { mark("hidden"); card.classList.add("leaving"); setTimeout(() => card.remove(), 180); } }, "\u00d7")),
    el("div", { class: "fs-bar" }, el("i", { style: `width:${Math.round(100 * d.done / d.total)}%` })),
    el("ol", {}, ...d.steps.map(st => el("li", { class: (st.done ? "done" : "") + (st === next ? " next" : "") },
      el("span", { class: "fs-tick", text: st.done ? "\u2713" : "" }),
      el("div", { class: "fs-text" }, el("b", { text: st.title }), el("small", { text: st.note || "" })),
      st.done ? null : el("button", { class: "btn" + (st === next ? " primary" : ""), type: "button", text: st.do[0], onclick: () => run(st) })))));
  card.dataset.sig = sig;
  if (old) card.classList.add("no-anim");  // an update, not a first appearance
  const quick = $("#quick");
  quick ? quick.after(card) : host.append(card);
}
// The owner's Monday report: a small card on the start screen once a week
async function weeklyCard(role = state.business?.role) {
  const host = $("#empty-state"); if (!host || role !== "owner" || document.querySelector(".weekly-card")) return;
  let w; try { w = await api("/api/weekly"); } catch { return; }
  if (!w.due || document.querySelector(".weekly-card")) return;
  const seen = () => api("/api/weekly/seen", { method: "POST" }).catch(() => {});
  const more = el("ul", { class: "wk-lines hidden" }, ...w.lines.map(t => el("li", { text: t })));
  const card = el("section", { class: "weekly-card", "aria-label": "Weekly report" },
    el("div", { class: "wk-top" }, el("span", { class: "wk-ic" }, icon("chart")),
      el("div", { class: "wk-text" }, el("small", { text: "Your week with Roxxe" }), el("b", { text: w.headline })),
      el("button", { class: "fs-hide", type: "button", title: "Hide", "aria-label": "Hide the weekly report",
        onclick: () => { seen(); card.classList.add("leaving"); setTimeout(() => card.remove(), 180); } }, "\u00d7")),
    more,
    el("div", { class: "wk-actions" },
      el("button", { class: "btn small", type: "button", text: "See details", onclick: (ev) => { more.classList.toggle("hidden"); ev.target.textContent = more.classList.contains("hidden") ? "See details" : "Hide details"; } }),
      el("button", { class: "btn small", type: "button", text: "Save as a page", onclick: async () => { try { await api("/api/weekly/save", { method: "POST" }); toast("Saved in Documents \u203a Roxxe \u203a Reports", 4000, "check"); } catch (e) { toast(e.message); } } }),
      el("button", { class: "btn small ghost", type: "button", text: "Copy", onclick: async () => { try { await navigator.clipboard.writeText(w.text); toast("Copied", 2000, "check"); } catch {} } })));
  const fs = document.querySelector(".first-steps"), quick = $("#quick");
  fs ? fs.before(card) : quick ? quick.after(card) : host.append(card);
}
// Keep the card up to date: steps finish on other pages (Company Brain, Rules & Training) or in the background
// (reading the website), so check again whenever the start screen comes back, and now and then while it's showing.
const startScreenShowing = () => !$("#empty-state")?.classList.contains("hidden") && $("#panel")?.classList.contains("hidden") && !document.hidden;
const refreshFirstSteps = () => { if (startScreenShowing() && state.business?.role) firstSteps(); };
document.addEventListener("visibilitychange", refreshFirstSteps);
window.addEventListener("focus", refreshFirstSteps);
setInterval(refreshFirstSteps, 15000);

businessStart().then(b => { if (b && (b.needsSeat || (b.mode && !b.role))) openPanel("academy"); });

// ---------- Sidebar (mobile) ----------
function closeSidebar() { $("#sidebar").classList.remove("open"); document.body.classList.remove("menu-open"); }

// ---------- Wire up ----------
$("#composer").addEventListener("submit", e => {
  e.preventDefault();
  if (document.querySelector(".first-steps")) api("/api/first-steps", { method: "POST", body: { key: "hello" } }).catch(() => {});
  submit($("#input").value);
});
$("#try-btn")?.addEventListener("click", () => openPanel("try"));
$("#see-all")?.addEventListener("click", () => openPanel("try"));
$("#input").addEventListener("keydown", e => {
  if (e.key !== "Enter" || e.shiftKey || e.isComposing) return;
  const cmd = state.settings.send_key === "cmd_enter";  // Settings > Chat: Enter sends, or Cmd+Enter sends
  if (cmd && !(e.metaKey || e.ctrlKey)) return;          // (then plain Enter makes a new line)
  e.preventDefault(); submit($("#input").value);
});
$("#input").addEventListener("input", autosize);
// Read ahead while typing: Roxxe starts reading the conversation, so answers start sooner.
let typingTimer;
$("#input").addEventListener("input", () => {
  clearTimeout(typingTimer);
  typingTimer = setTimeout(() => {
    const text = $("#input").value;
    if (!state.busy && text.trim().length > 2 && state.ws?.readyState === 1)
      state.ws.send(JSON.stringify({ type: "typing", text, conversation_id: state.incognito ? null : state.conversationId }));
  }, 250);
  const pv = document.getElementById("typing-preview");
  if (pv && normText(pv.dataset.for) !== normText($("#input").value)) pv.classList.add("hidden");
});
function normText(t) { return (t || "").toLowerCase().split(/\s+/).join(" ").replace(/[\s?.!]+$/, "").trim(); }
function showPreview(ev) {
  // (think-ahead works quietly now: the answer is ready when you press Enter, nothing shows while typing)
  return;
  if (state.busy || normText(ev.for) !== normText($("#input").value) || !(ev.text || "").trim()) return;
  let pv = document.getElementById("typing-preview");
  if (!pv) {
    pv = el("div", { id: "typing-preview", class: "typing-preview" });
    $("#composer").before(pv);
  }
  pv.dataset.for = ev.for;
  pv.replaceChildren(el("span", { class: "tp-label", text: ev.done ? "Answer ready - press Enter" : "Thinking ahead…" }),
                     el("div", { class: "tp-text", text: ev.text }));
  pv.classList.remove("hidden");
}
$("#input").addEventListener("paste", e => {
  const files = [...(e.clipboardData?.files || [])];
  if (files.length) { e.preventDefault(); uploadFiles(files); }
});
$("#file-input").addEventListener("change", e => { uploadFiles([...e.target.files]); e.target.value = ""; });
document.addEventListener("dragover", e => e.preventDefault());
document.addEventListener("drop", e => { e.preventDefault(); if (e.dataTransfer?.files?.length) uploadFiles([...e.dataTransfer.files]); });
$("#stop-btn").addEventListener("click", () => send({ type: "stop" }));
$("#new-chat").addEventListener("click", newChat);
$("#incognito").addEventListener("change", e => setIncognito(e.target.checked));
let searchTimer;
$("#conv-search").addEventListener("input", () => {  // search opens the Chats page with the words filled in
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => { if ($("#conv-search").value.trim()) openPanel("chats"); else loadConversations(); }, 300);
});
$("#conv-search").addEventListener("keydown", e => { if (e.key === "Enter") { clearTimeout(searchTimer); openPanel("chats"); } });
document.querySelectorAll(".nav-btn").forEach(b => b.addEventListener("click", () => openPanel(b.dataset.panel)));
document.querySelectorAll("[data-close]").forEach(b => b.addEventListener("click", closePanel));
document.addEventListener("keydown", e => { if (e.key === "Escape" && panelOpen && !document.body.classList.contains("needs-seat")) closePanel(); });
$("#pause-btn").addEventListener("click", async () => {
  const paused = !(state.status && state.status.paused);
  try { await api("/api/pause", { method: "POST", body: { paused } }); toast(paused ? "Everything is paused" : "Resumed"); }
  catch (e) { toast(e.message); }
});
$("#open-sidebar").addEventListener("click", e => { e.stopPropagation();
  document.body.classList.toggle("menu-open", $("#sidebar").classList.toggle("open")); });
// whatever closes the menu (a click outside, Esc, picking a page) also lifts the dimming behind it
new MutationObserver(() => document.body.classList.toggle("menu-open", $("#sidebar").classList.contains("open")))
  .observe($("#sidebar"), { attributes: true, attributeFilter: ["class"] });
// the side menu closes when you click outside it or press Esc (the menu button opens and closes it)
document.addEventListener("pointerdown", e => {
  const sb = $("#sidebar");
  if (sb.classList.contains("open") && !sb.contains(e.target) && !e.target.closest("#open-sidebar")) closeSidebar();
});
document.addEventListener("keydown", e => { if (e.key === "Escape" && $("#sidebar").classList.contains("open")) closeSidebar(); });
$("#close-sidebar").addEventListener("click", closeSidebar);
document.querySelectorAll(".suggestion").forEach(b => b.addEventListener("click", () => {
  if (b.dataset.open) return openPanel(b.dataset.open);
  if (b.hasAttribute("data-focus")) return $("#input").focus();
  submit(b.dataset.text || b.textContent);
}));
$("#tile-new").addEventListener("click", newChat);
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => applySettings(state.settings));

api("/api/settings").then(applySettings).catch(() => {});
loadConversations();
connect();

// the home screen greets you for the time of day
(() => { const g = $("#greeting"); if (!g) return; const h = new Date().getHours();
  g.textContent = h < 5 ? "Working late?" : h < 12 ? "Good morning!" : h < 18 ? "Welcome back!" : "Good evening!"; })();

// The app window shows few words: each explanation becomes a hover tip on the thing it explains.
if (document.body.classList.contains("tile")) {
  const tipify = root => root.querySelectorAll(".help:not([data-tipped])").forEach(h => {
    h.dataset.tipped = "1";
    const t = h.textContent.trim();
    const host = h.closest(".section, .home-card, .try-card, .perm") || h.previousElementSibling || h.parentElement;
    if (t && host && !host.title) host.title = t;
  });
  new MutationObserver(ms => ms.forEach(m => m.addedNodes.forEach(n => n.nodeType === 1 && tipify(n.parentElement || n))))
    .observe(document.body, { childList: true, subtree: true });
}

// ---------- the flowing water behind the glass (app window) ----------
// Drawn by the graphics chip at a quarter of the size and scaled up: it's soft light, so it looks the same and
// costs very little. Stops when the window is hidden, holds still for Reduce Motion. Falls back to still colour.
function startCalm() {
  // near-black with two silky ribbons of light in Roxxe's colours, drawn once (still: nothing redraws, so the
  // window stays fast and the cursor steady)
  const d = document.createElement("div");
  d.id = "water"; d.className = "silk"; d.setAttribute("aria-hidden", "true");
  const ribbon = (id, top, under, glow) => `
    <path d="${top} L1700,1100 L-100,1100 Z" fill="url(#fold${id})"/>
    <path d="${top}" fill="none" stroke="url(#soft${id})" stroke-width="150" opacity=".16" filter="url(#b40)"/>
    <path d="${under}" fill="none" stroke="url(#line${id})" stroke-width="1.2" opacity=".45" filter="url(#b1)"/>
    <path d="${top}" fill="none" stroke="url(#line${id})" stroke-width="7" opacity="${glow}" filter="url(#b6)"/>
    <path d="${top}" fill="none" stroke="url(#line${id})" stroke-width="1.6" opacity=".95"/>`;
  const grads = id => `
    <linearGradient id="fold${id}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#2a2466" stop-opacity=".55"/><stop offset=".22" stop-color="#121433" stop-opacity=".35"/>
      <stop offset=".6" stop-color="#05060b" stop-opacity="0"/></linearGradient>
    <linearGradient id="soft${id}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#6d5dfc" stop-opacity="0"/><stop offset=".45" stop-color="#6d5dfc"/>
      <stop offset=".75" stop-color="#4f8cff"/><stop offset="1" stop-color="#4f8cff" stop-opacity="0"/></linearGradient>
    <linearGradient id="line${id}" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#b9b2fd" stop-opacity="0"/><stop offset=".3" stop-color="#c4bdff" stop-opacity=".55"/>
      <stop offset=".55" stop-color="#e6e3ff"/><stop offset=".8" stop-color="#9cc0ff" stop-opacity=".6"/>
      <stop offset="1" stop-color="#9cc0ff" stop-opacity="0"/></linearGradient>`;
  const defs = id => `<defs>${grads(id)}
      <filter id="b1" x="-10%" y="-50%" width="120%" height="200%"><feGaussianBlur stdDeviation="1"/></filter>
      <filter id="b6" x="-10%" y="-50%" width="120%" height="200%"><feGaussianBlur stdDeviation="6"/></filter>
      <filter id="b40" x="-20%" y="-80%" width="140%" height="260%"><feGaussianBlur stdDeviation="40"/></filter></defs>`;
  // each ribbon is its own layer that slowly drifts, sways and stretches (moved by the graphics chip: nothing is
  // redrawn, so it flows smoothly without slowing the window)
  const layer = (cls, id, top, under, glow) => `<div class="silk-layer ${cls}"><svg viewBox="0 0 1600 1000"
    preserveAspectRatio="xMidYMid slice" xmlns="http://www.w3.org/2000/svg">${defs(id)}${ribbon(id, top, under, glow)}</svg></div>`;
  d.innerHTML = `<div class="silk-haze"></div>` +
    layer("r1", 1, "M-100,250 C200,200 380,330 600,430 S1100,520 1350,380 S1600,180 1700,140",
                   "M-100,330 C220,300 420,420 650,500 S1120,570 1360,450 S1610,260 1700,230", ".5") +
    layer("r2", 2, "M-100,900 C260,860 560,820 820,760 S1250,560 1460,420 S1650,330 1700,300",
                   "M-100,960 C300,930 600,890 860,830 S1270,640 1480,500 S1660,410 1700,390", ".6") +
    layer("r3", 3, "M-100,620 C300,560 520,640 780,600 S1240,470 1700,520",
                   "M-100,680 C320,630 540,700 800,660 S1260,540 1700,590", ".25");
  document.body.prepend(d);
  // while you scroll, the silk holds still (flowing + frosted glass + scrolling all at once is too much for this Mac's
  // graphics); it flows on half a second after you stop
  let rest = 0;
  addEventListener("scroll", () => {
    document.body.classList.add("scrolling");
    clearTimeout(rest);
    rest = setTimeout(() => document.body.classList.remove("scrolling"), 500);
  }, { capture: true, passive: true });
}

function startWater() {
  const c = document.createElement("canvas");
  c.id = "water"; c.setAttribute("aria-hidden", "true");
  document.body.prepend(c);
  const gl = c.getContext("webgl", { antialias: false, depth: false, alpha: false, powerPreference: "low-power" });
  if (!gl) { c.classList.add("still"); return; }
  const vs = "attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}";
  const fs = `precision mediump float;
uniform vec2 r;uniform float t;uniform vec3 a;
float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float n(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
 return mix(mix(h(i),h(i+vec2(1,0)),f.x),mix(h(i+vec2(0,1)),h(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){float v=0.,w=.5;for(int k=0;k<4;k++){v+=w*n(p);p=p*2.02+vec2(1.7,9.2);w*=.5;}return v;}
void main(){
 vec2 uv=gl_FragCoord.xy/r.xy; vec2 p=uv*vec2(r.x/r.y,1.)*1.6;
 float s=t*.028;
 vec2 q=vec2(fbm(p+vec2(0.,s)),fbm(p+vec2(5.2,1.3)-s));
 vec2 w=vec2(fbm(p+2.2*q+vec2(1.7,9.2)+s*1.3),fbm(p+2.2*q+vec2(8.3,2.8)-s*1.1));
 float f=fbm(p+2.6*w);
 vec3 deep=vec3(.09,.14,.27);
 vec3 col=mix(deep,mix(a,vec3(.25,.55,1.),.45)*.7,smoothstep(.3,1.,f));
 col=mix(col,vec3(.16,.62,.78),smoothstep(.45,1.,w.x)*.42);
 col=mix(col,vec3(.55,.75,1.),smoothstep(.6,1.,q.y)*.16);
 float shine=pow(smoothstep(.65,.92,f*w.y*1.6),2.)*.07;
 col+=vec3(.6,.8,1.)*shine;
 col*=.82+.18*smoothstep(1.15,.2,length(uv-vec2(.5,.45)));
 gl_FragColor=vec4(col,1.);}`;
  const sh = (type, src) => { const o = gl.createShader(type); gl.shaderSource(o, src); gl.compileShader(o); return o; };
  const pr = gl.createProgram();
  gl.attachShader(pr, sh(gl.VERTEX_SHADER, vs)); gl.attachShader(pr, sh(gl.FRAGMENT_SHADER, fs)); gl.linkProgram(pr);
  if (!gl.getProgramParameter(pr, gl.LINK_STATUS)) { c.classList.add("still"); return; }
  gl.useProgram(pr);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const loc = gl.getAttribLocation(pr, "p"); gl.enableVertexAttribArray(loc); gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
  const uR = gl.getUniformLocation(pr, "r"), uT = gl.getUniformLocation(pr, "t"), uA = gl.getUniformLocation(pr, "a");
  const accent = () => { const m = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim().match(/^#?([\da-f]{2})([\da-f]{2})([\da-f]{2})$/i);
    return m ? [1, 2, 3].map(i => parseInt(m[i], 16) / 255) : [0.43, 0.36, 0.99]; };
  const SCALE = 0.2;
  const size = () => { c.width = Math.max(64, Math.round(innerWidth * SCALE)); c.height = Math.max(64, Math.round(innerHeight * SCALE));
    gl.viewport(0, 0, c.width, c.height); };
  size(); addEventListener("resize", size);
  const still = matchMedia("(prefers-reduced-motion: reduce)");
  const t0 = performance.now() - 40000;
  let last = 0;
  const draw = now => {
    if (now - last > 40) {  // about 25 pictures a second: water this slow looks the same and costs half
      last = now;
      gl.uniform2f(uR, c.width, c.height); gl.uniform1f(uT, still.matches ? 40 : (now - t0) / 1000); gl.uniform3fv(uA, accent());
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    }
    if (!still.matches) requestAnimationFrame(draw);
  };
  requestAnimationFrame(draw);
  still.addEventListener?.("change", () => requestAnimationFrame(draw));
}

// ---------- a small banner at the top that fades by itself (breaking news): never touches the chat ----------
function showToast(ev) {
  const t = el("div", { class: "toast", role: "status" }, el("b", { text: ev.label || "Roxxe" }), el("span", { text: ev.text || "" }));
  if (/^https:\/\//.test(ev.link || "")) { t.classList.add("link"); t.onclick = () => window.open(ev.link, "_blank"); t.title = "Open the story"; }
  document.body.append(t);
  setTimeout(() => t.classList.add("bye"), 7000);
  setTimeout(() => t.remove(), 7600);
}

// Rest: when the Roxxe window isn't the one you're using (or is hidden), every animation pauses, so an idle chat
// window costs the Mac almost nothing (measured Dec 21: about 22% of a core before). They resume the moment you're back.
(() => {
  // Only the endless ones pause: a menu or card that is still fading in must finish, or it stays invisible.
  const endless = () => document.getAnimations().filter(a => a.effect?.getTiming().iterations === Infinity);
  const rest = (on) => { document.body.classList.toggle("resting", on); for (const a of endless()) { if (on) a.pause(); else if (a.playState === "paused") a.play(); } };
  const set = () => rest(document.hidden || !document.hasFocus());
  ["blur", "focus", "visibilitychange", "pointerenter"].forEach(e => (e === "visibilitychange" ? document : window).addEventListener(e, () => setTimeout(set, 0)));
  document.addEventListener("pointerdown", () => { if (document.body.classList.contains("resting")) rest(false); });
  set();
})();


// side menu: fade the bottom of the page list only while more pages are hidden below
(() => {
  const nav = document.querySelector(".sidebar .side-nav.main-nav");
  if (!nav) return;
  const check = () => nav.classList.toggle("more", nav.scrollHeight - nav.clientHeight - nav.scrollTop > 4);
  nav.addEventListener("scroll", check, { passive: true });
  new ResizeObserver(check).observe(nav);
  check();
})();
