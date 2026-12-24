/* Roxxe: Settings (laid out like Apple's System Settings), the account, feedback, Rules & Training and the value
   report. Uses the helpers in app.js (el, api, icon, toast, openPanel, sendNow, section, switchRow...). */
"use strict";

// ---------------------------------------------------------------------------------------------- small pieces
const sInitials = (n) => (n || "?").trim().split(/\s+/).map(w => w[0]).slice(0, 2).join("").toUpperCase() || "R";
const sDate = (t) => t ? new Date(t * 1000).toLocaleDateString(undefined, { month: "long", day: "numeric", year: "numeric" }) : "";
// one grouped box of rows, like Apple's inset lists
const group = (...rows) => el("div", { class: "as-group" }, ...rows.filter(Boolean));
const row = (label, control, sub) => el("div", { class: "as-row" },
  el("div", { class: "as-label" }, el("span", { text: label }), sub ? el("small", { text: sub }) : null), control || null);
const note = (text) => el("p", { class: "as-note", text });
const heading = (text) => el("h4", { class: "as-head", text });
const toggle = (checked, onchange, label) => {
  const input = el("input", { type: "checkbox", "aria-label": label || "" });
  input.checked = !!checked;
  input.onchange = () => onchange(input.checked, input);
  return el("label", { class: "as-switch" }, input, el("span"));
};
const popup = (value, options, onchange) => {
  const sel = el("select", { class: "as-select" }, ...Object.entries(options).map(([v, t]) => el("option", { value: v, text: t, selected: String(value) === v })));
  sel.onchange = () => onchange(sel.value);
  return sel;
};
const tile = (name, color) => el("span", { class: "as-tile", style: `--c:${color}` }, icon(name));

// --------------------------------------------------------------------------------------------------- Settings
let settingsPane = "account";
const SETTINGS_PANES = [
  // key, title, icon, tile colour, words people search for
  ["account", "Account", "badge", "#8e8e93", "profile name email sign out log out start over reset forget erase seat code company"],
  null,
  ["general", "General", "settings", "#8e8e93", "about version name roxxe"],
  ["update", "Software Update", "download", "#8e8e93", "update new version install"],
  ["appearance", "Appearance", "sun", "#0a84ff", "theme dark light colour color accent text size font corners density compact motion"],
  ["chat", "Chat", "chat", "#30b0c7", "messages send enter greeting suggestions width bubbles details thumbs ratings"],
  ["dictation", "Dictation", "mic", "#ff453a", "dictation dictate voice talk type speech whisper shortcut words spelling"],
  ["menu", "Side Menu", "list", "#636366", "sidebar menu hide pages navigation"],
  ["cursor", "Roxxe's Cursor", "cursor", "#af52de", "pointer ghost cursor shape colour label"],
  ["personality", "Personality", "sparkle", "#ff9f0a", "system prompt rules tone personality length short detailed emoji"],
  null,
  ["privacy", "Privacy & Permissions", "shield", "#0a84ff", "permissions screen recording accessibility microphone screenshots watch privacy"],
  ["business", "Roxxe for Business", "team", "#34c759", "business mode features leave company"],
  ["computer", "Your Computer", "laptop", "#5e5ce6", "pair computer companion"],
  null,
  ["feedback", "Feedback & Support", "heart", "#ff375f", "feedback report problem bug idea help contact privacy terms legal"],
];

async function renderSettings(content) {
  const [s, acct] = await Promise.all([api("/api/settings"), api("/api/account").catch(() => ({}))]);
  const pane = el("div", { class: "as-pane" });
  const list = el("nav", { class: "as-list" });
  const search = el("input", { class: "as-search", type: "search", placeholder: "Search", "aria-label": "Search settings" });
  const card = el("button", { class: "as-account" + (settingsPane === "account" ? " on" : ""), type: "button", onclick: () => pick("account") },
    el("span", { class: "as-avatar big", text: sInitials(acct.name) }),
    el("span", { class: "as-who" }, el("b", { text: acct.name || "Your account" }),
      el("small", { text: acct.seat ? `${acct.seat === "manager" ? "Manager" : "Employee"} seat${acct.company ? " \u00b7 " + acct.company : ""}` : "Sign in with your seat code" })));
  const items = {};
  const drawList = (q = "") => {
    q = q.trim().toLowerCase();
    const kids = [];
    let gap = false;
    for (const p of SETTINGS_PANES) {
      if (!p) { gap = true; continue; }
      const [key, title, ic, color, words] = p;
      if (key === "account") continue;
      if (q && !(title.toLowerCase().includes(q) || words.includes(q))) continue;
      if (gap && kids.length) kids.push(el("div", { class: "as-gap" }));
      gap = false;
      const b = items[key] = el("button", { class: "as-item" + (settingsPane === key ? " on" : ""), type: "button", onclick: () => pick(key) },
        tile(ic, color), el("span", { text: title }));
      kids.push(b);
    }
    list.replaceChildren(...(kids.length ? kids : [el("p", { class: "as-empty", text: "No results" })]));
  };
  search.oninput = () => drawList(search.value);
  search.onkeydown = (e) => { if (e.key === "Enter") { const first = list.querySelector(".as-item"); if (first) first.click(); } };
  const pick = (key) => {
    settingsPane = key;
    card.classList.toggle("on", key === "account");
    Object.entries(items).forEach(([k, b]) => b.classList.toggle("on", k === key));
    drawPane(pane, key, s, acct);
  };
  drawList();
  pick(settingsPane);
  content.replaceChildren(el("div", { class: "as" }, el("aside", { class: "as-side" }, search, card, list), pane));
}

async function drawPane(pane, key, s, acct) {
  const meta = SETTINGS_PANES.find(p => p && p[0] === key);
  const head = el("div", { class: "as-title" }, el("h2", { text: meta ? meta[1] : "Settings" }));
  const body = el("div", { class: "as-body" });
  body.append = (...kids) => Element.prototype.append.apply(body, kids.filter(k => k != null && k !== false));  // skip the "only if" parts
  pane.replaceChildren(head, body);
  pane.scrollTop = 0;
  const save = async (patch) => { try { applySettings(await api("/api/settings", { method: "PUT", body: patch })); Object.assign(s, patch); } catch (e) { toast(e.message); } };
  try { await (PANE_DRAW[key] || (() => {}))(body, s, acct, save); }
  catch (e) { body.replaceChildren(el("div", { class: "notice" }, icon("alert"), e.message)); }
}

// Email and password (login.py): create, change, ask every time, sign out
function signInRows(s, acct) {
  const L = acct.login || {}, box = el("div", { class: "as-form" });
  const post = (body) => api("/api/signin", { method: "POST", body });
  const field = (ph, ac) => el("input", { class: "as-input wide", type: "password", placeholder: ph, maxlength: "200", autocomplete: ac, "aria-label": ph });
  const form = () => {
    if (box.childElementCount) return box.replaceChildren();
    const old = L.login ? field("Current password", "current-password") : null, p1 = field("New password (8 characters or more)", "new-password"), p2 = field("Type it again", "new-password");
    const save = el("button", { class: "as-btn primary", text: "Save", onclick: async () => {
      if (p1.value !== p2.value) return toast("The two passwords don't match.", 4000);
      try { await post(L.login ? { action: "change", old: old.value, password: p1.value } : { action: "create", email: acct.email, password: p1.value });
        toast(L.login ? "Password changed." : "Your sign-in is ready.", 2600, "check"); openPanel("settings"); } catch (e) { toast(e.message, 5000); } } });
    box.replaceChildren(...[old, p1, p2, save].filter(Boolean)); (old || p1).focus();
  };
  return [group(
      row("Password", el("button", { class: "as-btn", text: L.login ? "Change\u2026" : "Create\u2026", onclick: () => { if (!L.login && !acct.email) return toast("Add your email under Profile first, then Save.", 4500); form(); } }),
        L.login ? "You sign in with your email and this password" : "Keeps other people who use this Mac out"),
      L.login ? row("Ask every time Roxxe opens", toggle(!!L.ask_every_time, async on => { try { await post({ action: "ask", on }); } catch (e) { toast(e.message, 5000); } }), "Off: you stay signed in until you sign out") : null,
      L.login && (L.touch_name || L.touch) ? row(`Open with ${L.touch_name || "Touch ID"}`, toggle(!!L.touch, async on => { try { await post({ action: "touch", on }); toast(on ? "Touch ID is on." : "Touch ID is off.", 2600, "check"); } catch (e) { toast(e.message, 5000); openPanel("settings"); } }), "Your password still works any time") : null),
    box,
    group(row("Log out of Roxxe", el("button", { class: "as-btn danger", text: "Log Out\u2026", onclick: async () => {
      if (!confirm(`Log out of Roxxe on this computer?\n\nEverything stays here (your memory, chats and company). ${L.login ? "Use your email and password" : `Type your seat code (${acct.seat_code || "from your manager"}) `} to sign back in.`)) return;
      await api("/api/account/signout", { method: "POST" }); location.reload(); } }), L.login ? "Your email and password open it again" : "Roxxe asks for your seat code again"),
      !acct.can_start_over ? null : row("Start over", el("button", { class: "as-btn danger", text: "Start Over\u2026", onclick: () => startOver(acct) }), acct.role === "owner" ? "Roxxe forgets everything on this computer, so you can join another team" : "Roxxe forgets everything on this computer, and your manager is told"))];
}

// Start over: everything on this computer goes, and Roxxe opens like it was just installed
function startOver(acct) {
  const box = el("dialog", { class: "ask-box invite-box", "aria-label": "Start over" }), L = acct.login || {};
  const close = () => { box.close(); box.remove(); };
  const words = el("input", { class: "input", placeholder: "Type START OVER", maxlength: "20", autocomplete: "off", spellcheck: "false", "aria-label": "Type START OVER" });
  const pass = L.login ? el("input", { class: "input", type: "password", placeholder: "Your password", maxlength: "200", autocomplete: "current-password", "aria-label": "Your password" }) : null;
  const out = el("p", { class: "seat-err" }), go = el("button", { class: "btn danger", type: "button", text: "Erase and start over" });
  const no = el("button", { class: "btn", type: "button", text: "Cancel", onclick: close });
  go.onclick = async () => {
    if (go.disabled) return;
    go.disabled = no.disabled = true; go.textContent = "Erasing\u2026"; out.textContent = "";
    try {
      const r = await api("/api/account/startover", { method: "POST", body: { words: words.value, password: pass ? pass.value : "" } });
      box.replaceChildren(el("h3", { text: "Starting over" }), el("p", { text: `Roxxe is closing and opens again like new. ${acct.role === "owner" ? "" : r.told ? "Your manager has been told." : "Your manager's Roxxe is off right now, so it's told when it's back."}` }));
    } catch (e) { out.textContent = e.message; go.disabled = no.disabled = false; go.textContent = "Erase and start over"; }
  };
  box.append(el("h3", { text: "Start Roxxe over?" }),
    el("p", { text: `This erases your chats, memories, training results, settings and connected apps on this computer. It can't be undone.${acct.role === "owner" ? ` The ${acct.company} company on this computer goes too. Nobody else is on its team.` : acct.company ? ` You leave the ${acct.company} team, and your manager is told.` : ""}` }),
    el("p", { text: "Your own files, and anything Roxxe made in your folders, stay." }),
    ...[words, pass, out].filter(Boolean), el("div", { class: "ask-row" }, no, go));
  box.addEventListener("cancel", (e) => { e.preventDefault(); if (!no.disabled) close(); });
  document.body.append(box); box.showModal(); words.focus();
}

const PANE_DRAW = {
  async account(body, s, acct) {
    const name = el("input", { class: "as-input", value: acct.name || "", maxlength: "60", placeholder: "Your name" });
    const email = el("input", { class: "as-input", type: "email", value: acct.email || "", maxlength: "120", placeholder: "Optional" });
    const job = el("input", { class: "as-input", value: acct.job_role || "", maxlength: "60", placeholder: "Your job" });
    const saveBtn = el("button", { class: "as-btn primary", text: "Save", onclick: async () => {
      try { await api("/api/account", { method: "PUT", body: { name: name.value, email: email.value, job_role: acct.role === "employee" ? job.value : undefined } });
        toast("Saved.", 2200, "check"); businessStart(); drawAccountChip(); openPanel("settings"); } catch (e) { toast(e.message, 5000); } } });
    body.append(
      el("div", { class: "as-hero" }, el("span", { class: "as-avatar huge", text: sInitials(acct.name) }),
        el("h3", { text: acct.name || "Not signed in" }),
        el("p", { text: acct.seat ? `${acct.seat === "manager" ? "Manager" : "Employee"} seat${acct.company ? " at " + acct.company : ""}` : "Set up Roxxe to see your account." })),
      heading("Profile"),
      group(row("Name", name), row("Email", email, "Only kept on this Mac"), acct.role === "employee" ? row("Job", job) : null),
      el("div", { class: "as-actions" }, saveBtn),
      heading("Seat"),
      group(row("Seat", el("span", { class: "as-value", text: acct.seat ? (acct.seat === "manager" ? "Manager" : "Employee") : "None" })),
        row("Seat code", el("span", { class: "as-value mono", text: acct.seat_code || "\u2014" })),
        acct.company ? row("Company", el("span", { class: "as-value", text: acct.company })) : null,
        acct.since ? row("Member since", el("span", { class: "as-value", text: sDate(acct.since) })) : null),
      note(acct.seat === "manager" ? "Your seat code decides what you can do: managers run the team and invite people. Keep the code safe: it also resets your password." :
        "Your seat code decides what you can do. Your manager sees your training and counts of your work, never your chats or files."),
      heading("Sign-in and log out"),
      ...signInRows(s, acct));
  },

  async general(body, s, acct, save) {
    let info = {};
    try { info = await api("/api/app"); } catch {}
    const name = el("input", { class: "as-input", value: s.assistant_name || "Roxxe", maxlength: "40" });
    name.onchange = () => save({ assistant_name: name.value.trim() || "Roxxe" });
    const up = info.update || {};
    const build = info.build && info.build !== "local" && info.build !== "0" ? info.build : "";
    const builtOn = info.built || up.current?.built;
    const upText = up.state === "available" ? "Update ready" : up.state === "current" ? "Up to date" : up.state === "error" ? "Couldn't check" :
      up.last_check ? "Up to date" : "Not checked yet";
    const upBtn = el("button", { class: "as-btn", type: "button", text: up.state === "available" ? "Update Now\u2026" : "Check\u2026",
      onclick: () => { settingsPane = "update"; openPanel("settings"); } });
    body.append(
      el("div", { class: "as-about" }, el("div", { class: "as-orb" }),
        el("h3", { text: "Roxxe" }), el("p", { text: info.version ? `Version ${info.version}` : "Version \u2014" })),
      heading("About"),
      group(row("Version", el("span", { class: "as-value", text: info.version || "\u2014" })),
        row("Build", el("span", { class: "as-value", text: build ? `${build}${builtOn ? " \u00b7 " + sDate(builtOn) : ""}` : builtOn ? `Made on this Mac \u00b7 ${sDate(builtOn)}` : "\u2014" })),
        row("macOS", el("span", { class: "as-value", text: info.macos ? `macOS ${info.macos}` : "\u2014" })),
        row("Software Update", el("div", { class: "as-actions" }, el("span", { class: "as-value" + (up.state === "available" ? " as-ok" : ""), text: upText }), upBtn))),
      heading("Name"),
      group(row("Name", name, "What Roxxe calls itself")),
      note("Roxxe runs on this Mac. Your chats, memory and company knowledge never leave it."));
  },

  async update(body) {
    const box = el("div");
    body.append(box);
    let timer = null;
    const draw = async (r) => {
      clearInterval(timer);
      if (!box.isConnected) return;
      const info = r || await api("/api/app").then(i => i.update ? { ...i.update, _v: i.version } : null).catch(() => null);
      if (!info) { box.replaceChildren(note("Software Update needs Roxxe's Mac app. Open Roxxe from Applications.")); return; }
      const cur = info.current || {};
      const st = info.state;
      const last = info.last_check ? `Last checked ${ago(info.last_check)}` : "Not checked yet";
      let hero;
      if (st === "available" || st === "downloading" || st === "installing" || st === "restarting") {
        const busy = st !== "available";
        const pct = st === "downloading" ? (info.pct || 0) : st === "available" ? 0 : 100;
        hero = el("div", { class: "as-update new" }, el("div", { class: "as-orb" }),
          el("div", { class: "grow" }, el("b", { text: "A new version of Roxxe is available" }),
            el("small", { text: `${info.name || info.tag || "New build"}${info.size ? " \u00b7 " + Math.round(info.size / 1e6) + " MB" : ""}` }),
            busy ? el("div", { class: "as-bar" }, el("i", { style: `width:${pct}%` })) : null,
            busy ? el("small", { text: st === "downloading" ? `Downloading\u2026 ${pct}%` : st === "installing" ? "Installing\u2026" : "Restarting Roxxe\u2026" }) : null,
            info.error ? el("small", { class: "as-error", text: info.error }) : null),
          busy ? null : el("button", { class: "as-btn primary", text: "Update Now", disabled: !info.can_install, onclick: async () => {
            try { draw(await api("/api/app/update", { method: "POST", body: { op: "install" } })); } catch (e) { toast(e.message, 5000); } } }));
        if (busy) timer = setInterval(() => draw(), 1200);
      } else {
        hero = el("div", { class: "as-update" }, el("div", { class: "as-orb" }),
          el("div", { class: "grow" }, el("b", { text: st === "checking" ? "Checking for updates\u2026" : st === "error" ? "Couldn't check for updates" : "Roxxe is up to date" }),
            el("small", { text: st === "error" ? info.error : `Roxxe ${cur.version || ""} \u00b7 ${last}` })),
          el("button", { class: "as-btn", text: "Check Now", onclick: async (e) => { e.target.disabled = true; e.target.textContent = "Checking\u2026";
            try { draw(await api("/api/app/update", { method: "POST", body: { op: "check" } })); } catch (er) { toast(er.message, 5000); draw(); } } }));
      }
      box.replaceChildren(...[hero,
        info.notes && st === "available" ? group(el("div", { class: "as-notes", text: info.notes })) : null,
        group(row("Check for updates automatically", toggle(info.auto, async (on) => { await api("/api/app/update", { method: "POST", body: { op: "auto", on } }); }), "Once a day. Roxxe never installs without asking.")),
        info.can_install ? null : note((info.os || "mac") === "mac" ? "Roxxe can update itself when it's in your Applications folder." : "This copy wasn't installed with Roxxe's setup file, so it can't update itself."),
        info.os === "windows" ? note("Updates come from the Roxxe releases page and are checked before they're installed. Roxxe closes, updates and opens again by itself.")
          : info.os === "linux" ? note("Updates come from the Roxxe releases page and are checked before they're installed. Linux asks for your password, then Roxxe opens again by itself.")
          : note("Updates come from the Roxxe releases page. After an update Roxxe signs itself with this Mac's own key, so your Mac permissions stay on.")].filter(Boolean));
    };
    await draw();
  },

  async appearance(body, s, acct, save) {
    const swatches = (key) => {
      const r = el("div", { class: "as-swatches" });
      const custom = el("input", { type: "color", class: "as-color", value: state.settings[key] || "#4c8dff", "aria-label": "Any colour" });
      custom.onchange = async () => { await save({ [key]: custom.value }); draw(); };
      const draw = () => r.replaceChildren(...ACCENTS.map(c => el("button", { class: "as-swatch" + (state.settings[key] === c ? " on" : ""), style: `--c:${c}`, "aria-label": c, type: "button",
        onclick: async () => { await save({ [key]: c }); draw(); } })), custom);
      draw();
      return r;
    };
    const cards = el("div", { class: "as-themes" });
    const drawCards = () => cards.replaceChildren(...[["light", "Light"], ["dark", "Dark"], ["system", "Auto"]].map(([v, label]) =>
      el("button", { class: "as-theme t-" + v + ((state.settings.theme || "system") === v ? " on" : ""), type: "button",
        onclick: async () => { await save({ theme: v }); drawCards(); } }, el("span", { class: "as-theme-pic" }), el("span", { text: label }))));
    drawCards();
    const seg = (key, options) => {
      const r = el("div", { class: "as-seg" });
      const draw = () => r.replaceChildren(...Object.entries(options).map(([v, t]) => el("button", { type: "button", class: (state.settings[key] || Object.keys(options)[0]) === v ? "on" : "",
        text: t, onclick: async () => { await save({ [key]: v }); draw(); } })));
      draw();
      return r;
    };
    body.append(
      group(cards),
      note("Auto switches with your Mac's light and dark mode."),
      heading("Colour"),
      group(row("Accent colour", swatches("accent_color"), "Buttons, links and highlights")),
      heading("Text"),
      group(row("Text size", seg("font_size", { small: "Small", medium: "Medium", large: "Large" })),
        row("Font", popup(s.font_family || "system", { system: "San Francisco", rounded: "Rounded", serif: "New York (serif)", mono: "Monospaced" }, v => save({ font_family: v })))),
      heading("Layout"),
      group(row("Spacing", seg("density", { comfortable: "Roomy", compact: "Compact" })),
        row("Corners", seg("corners", { round: "Round", soft: "Soft", square: "Square" })),
        row("Reduce motion", toggle(s.reduce_motion, on => save({ reduce_motion: on })), "No sliding or fading. On by itself when your Mac's Reduce Motion is on.")));
  },

  async chat(body, s, acct, save) {
    body.append(
      heading("Messages"),
      group(row("Style", popup(s.chat_style || "bubbles", { bubbles: "Bubbles", minimal: "Minimal" }, v => save({ chat_style: v }))),
        row("Width", popup(s.message_width || "normal", { normal: "Normal", wide: "Wide" }, v => save({ message_width: v })), "Wide uses more of a big screen"),
        row("Send with", popup(s.send_key || "enter", { enter: "Return", cmd_enter: "\u2318 Return" }, v => save({ send_key: v })),
          s.send_key === "cmd_enter" ? "Return makes a new line" : "Shift-Return makes a new line")),
      heading("Answers"),
      group(row("Slower, more detailed answers", toggle(!!s.smart_answers, on => save({ smart_answers: on })), "Explanations and stories use Roxxe's biggest model. They can take 10 seconds or more to start.")),
      heading("Under each answer"),
      group(row("Details", toggle(s.answer_details !== false, on => save({ answer_details: on })), "Which brain answered and how long it took"),
        row("Thumbs up and down", toggle(s.answer_ratings !== false, on => save({ answer_ratings: on })), "Tell Roxxe what helped")),
      heading("New chat"),
      group(row("Greeting", toggle(s.home_greeting !== false, on => save({ home_greeting: on })), "\u201cGood morning\u201d and the orb"),
        row("Suggestions", toggle(s.home_suggestions !== false, on => save({ home_suggestions: on })), "Three quick ideas under the message box")));
  },

  async dictation(body, s, acct, save) {
    const KEYS = { ctrl_opt_space: "\u2303 \u2325 Space", ctrl_opt_d: "\u2303 \u2325 D", right_option: "Right \u2325 Option",
      fn: "fn / \ud83c\udf10 Globe", off: "Off" };
    const custom = s.dictation_custom || {};
    if (custom.label) KEYS.custom = custom.label;
    const sc = s.dictation_shortcut || "ctrl_opt_space";
    const name = KEYS[sc] || "your key";
    const how = sc === "off" ? "Use the button at the bottom of the screen" :
      sc === "fn" ? "In System Settings > Keyboard, set \u201cPress \ud83c\udf10 key to\u201d to \u201cDo Nothing\u201d" :
      `Hold ${name} and talk, let go to type it. Press it twice for hands-free. Esc cancels.`;
    const chooseBtn = el("button", { class: "btn small", text: "Choose a key\u2026", onclick: () => recordKey(chooseBtn) });
    const redraw = () => { body.replaceChildren(); PANE_DRAW.dictation(body, s, acct, save); };
    body.append(
      note("Talk instead of typing, in any app. Roxxe writes it up neatly and types it where your cursor is."),
      heading("Dictation key"),
      group(row("Key", el("div", { class: "row", style: "gap:8px;flex-wrap:nowrap" },
          popup(sc, KEYS, async v => { await save({ dictation_shortcut: v }); redraw(); }), chooseBtn), how),
        row("Button on screen", toggle(s.dictation_button !== false, on => save({ dictation_button: on })),
          "A small bar above the Dock: click it, talk, click again")),
      group(el("div", { class: "as-howto" },
        el("div", {}, el("b", { text: "Hold to talk" }), el("span", { text: "Hold the key while you talk. Let go and it\u2019s typed." })),
        el("div", {}, el("b", { text: "Hands-free" }), el("span", { text: "Press the key twice quickly. Roxxe keeps listening until you press it again." })))),
      heading("Writing"),
      group(row("Style", popup(s.dictation_style || "clean", { clean: "Tidy it up", exact: "Exactly what I said" }, v => save({ dictation_style: v })),
          s.dictation_style === "exact" ? "Your words as spoken" : "Spelling, punctuation and filler words fixed; lists when it fits"),
        row("Words to spell right", wordsBox(), "Names, products and terms. Your company and team names are added for you.")),
      note("Say \u201ccomma\u201d, \u201cnew paragraph\u201d or \u201cscratch that\u201d while you talk. Dictation runs on this Mac: nothing you say is saved or sent anywhere."));
    // "Choose a key...": the next key you press (with Control, Option or Command, a function key, or one Option,
    // Command, Control or fn key on its own) becomes the dictation key. Esc stops choosing.
    function recordKey(btn) {
      const MAC = { KeyA: 0, KeyS: 1, KeyD: 2, KeyF: 3, KeyH: 4, KeyG: 5, KeyZ: 6, KeyX: 7, KeyC: 8, KeyV: 9, KeyB: 11, KeyQ: 12,
        KeyW: 13, KeyE: 14, KeyR: 15, KeyY: 16, KeyT: 17, Digit1: 18, Digit2: 19, Digit3: 20, Digit4: 21, Digit6: 22, Digit5: 23,
        Equal: 24, Digit9: 25, Digit7: 26, Minus: 27, Digit8: 28, Digit0: 29, BracketRight: 30, KeyO: 31, KeyU: 32, BracketLeft: 33,
        KeyI: 34, KeyP: 35, KeyL: 37, KeyJ: 38, Quote: 39, KeyK: 40, Semicolon: 41, Backslash: 42, Comma: 43, Slash: 44, KeyN: 45,
        KeyM: 46, Period: 47, Space: 49, Backquote: 50, F1: 122, F2: 120, F3: 99, F4: 118, F5: 96, F6: 97, F7: 98, F8: 100,
        F9: 101, F10: 109, F11: 103, F12: 111, F13: 105, F14: 107, F15: 113, F16: 106, F17: 64, F18: 79, F19: 80, F20: 90 };
      const SOLO = { AltRight: ["right_option", "Right \u2325 Option"], AltLeft: ["left_option", "Left \u2325 Option"],
        MetaRight: ["right_command", "Right \u2318 Command"], ControlRight: ["right_control", "Right \u2303 Control"],
        ControlLeft: ["left_control", "Left \u2303 Control"] };
      const old = btn.textContent;
      btn.textContent = "Press a key\u2026"; btn.classList.add("primary");
      let solo = null, other = false;
      const done = () => { removeEventListener("keydown", down, true); removeEventListener("keyup", up, true);
        btn.textContent = old; btn.classList.remove("primary"); };
      const use = async (custom) => {
        done();
        await save({ dictation_custom: custom, dictation_shortcut: "custom" });
        if (s.dictation_shortcut === "custom") toast(`Dictation key: ${custom.label}`, 2200, "check");
        redraw();
      };
      const down = e => {
        e.preventDefault(); e.stopPropagation();
        if (e.code === "Escape") return done();
        if (SOLO[e.code]) { solo = e.code; other = false; return; }
        if (["ShiftLeft", "ShiftRight", "MetaLeft", "AltLeft", "AltRight", "ControlLeft", "ControlRight", "MetaRight", "CapsLock"].includes(e.code)) return;
        other = true;
        const code = MAC[e.code];
        const mods = [e.ctrlKey && "ctrl", e.altKey && "opt", e.metaKey && "cmd", e.shiftKey && "shift"].filter(Boolean);
        const isF = /^F\d+$/.test(e.code);
        if (code === undefined || (!mods.some(m => m !== "shift") && !isF) || (mods.join() === "cmd" || mods.join() === "cmd,shift"))
          return toast("Use Control, Option or Command with a key, a function key, or the Right Option key on its own.", 4200);
        const sym = { ctrl: "\u2303", opt: "\u2325", cmd: "\u2318", shift: "\u21e7" };
        const keyName = e.code === "Space" ? "Space" : e.code.replace(/^Key|^Digit/, "");
        use({ mods, code, label: (mods.map(m => sym[m]).join(" ") + " " + keyName).trim() });
      };
      const up = e => {  // one modifier pressed and let go on its own
        if (solo && e.code === solo && !other) { const [mod, label] = SOLO[solo]; use({ mod, label }); }
        solo = null;
      };
      addEventListener("keydown", down, true); addEventListener("keyup", up, true);
    }
    function wordsBox() {
      const box = el("input", { class: "as-input", placeholder: "Roxxe, Tidewell, Sourdough Sunday", style: "min-width:220px" });
      api("/api/dictate/words").then(d => { box.value = (d.own || []).join(", "); }).catch(() => {});
      box.onchange = async () => { try { await api("/api/dictate/words", { method: "PUT", body: { words: box.value.split(",") } }); toast("Saved", 1600, "check"); } catch (e) { toast(e.message); } };
      return box;
    }
  },

  async menu(body, s, acct, save) {
    const pages = [...document.querySelectorAll(".main-nav .nav-btn[data-panel]")]
      .filter(b => !b.classList.contains("hidden") || (s.menu_hidden || []).includes(b.dataset.panel))
      .map(b => [b.dataset.panel, [...b.childNodes].filter(n => n.nodeType === 3).map(n => n.textContent).join("").trim()]);  // (not the unread badge)
    const hidden = new Set(s.menu_hidden || []);
    body.append(note("Choose what shows in the side menu. Click a heading in the menu (Company, Tools, More) to fold it away."),
      group(...pages.map(([key, name]) => row(name, toggle(!hidden.has(key), async on => {
        on ? hidden.delete(key) : hidden.add(key);
        await save({ menu_hidden: [...hidden] });
      }, name)))),
      heading("Chats"),
      group(row("All your chats", el("button", { class: "as-btn", type: "button", text: "Open\u2026", onclick: () => openPanel("chats") }),
        "Every chat is on the Chats page, at the top of the side menu")));
  },

  async cursor(body, s, acct, save) {
    const preview = el("div", { class: "as-cursor-preview" });
    const draw = () => {
      const c = state.settings.cursor_color || "#7c3aed", st = state.settings.cursor_style || "arrow";
      const shape = st === "dot" ? `<circle cx="12" cy="12" r="7" fill="${c}" stroke="#fff" stroke-width="2"/>`
        : st === "ring" ? `<circle cx="12" cy="12" r="8" fill="none" stroke="${c}" stroke-width="4"/>`
        : `<path d="M4 2 L4 20 L9 15 L12.5 22 L15.5 20.5 L12 13.8 L19 13.5 Z" fill="${c}" stroke="#fff" stroke-width="1.5" stroke-linejoin="round"/>`;
      preview.innerHTML = `<svg width="34" height="34" viewBox="0 0 24 24">${shape}</svg>`;
      preview.append(el("span", { class: "tag", style: `background:${c}`, text: state.settings.cursor_label || state.settings.assistant_name || "Roxxe" }));
    };
    draw();
    const label = el("input", { class: "as-input", value: s.cursor_label || "", maxlength: "24", placeholder: "Roxxe" });
    label.onchange = async () => { await save({ cursor_label: label.value.trim() }); draw(); };
    const sw = el("div", { class: "as-swatches" });
    const drawSw = () => sw.replaceChildren(...ACCENTS.map(c => el("button", { class: "as-swatch" + (state.settings.cursor_color === c ? " on" : ""), style: `--c:${c}`, type: "button",
      onclick: async () => { await save({ cursor_color: c }); drawSw(); draw(); } })));
    drawSw();
    body.append(group(el("div", { class: "as-preview-box" }, preview)),
      note("The pointer Roxxe uses to show you things. It never replaces your own mouse."),
      group(row("Colour", sw), row("Shape", popup(s.cursor_style || "arrow", { arrow: "Arrow", dot: "Dot", ring: "Ring" }, async v => { await save({ cursor_style: v }); draw(); })),
        row("Label", label)));
  },

  async personality(body, s, acct, save) {
    const sp = await api("/api/system-prompt");
    const prompt = el("textarea", { class: "as-textarea", rows: "12" }, sp.text);
    body.append(
      heading("How Roxxe answers"),
      group(row("Answer length", popup(s.answer_length || "normal", { short: "Short", normal: "Normal", detailed: "Detailed" }, v => save({ answer_length: v }))),
        row("Tone", popup(s.tone || "friendly", { friendly: "Friendly", professional: "Professional", casual: "Casual" }, v => save({ tone: v }))),
        row("Emoji", toggle(s.emoji, on => save({ emoji: on })), "Now and then, where it fits")),
      heading("Instructions"),
      note("How Roxxe talks and behaves, in your own words. Use {name} for its name. Company rules are set in Rules & Training."),
      group(prompt),
      el("div", { class: "as-actions" }, el("button", { class: "as-btn primary", text: "Save", onclick: async () => {
        try { await api("/api/system-prompt", { method: "PUT", body: { text: prompt.value } }); toast("Saved.", 2200, "check"); } catch (e) { toast(e.message); } } })));
  },

  async privacy(body, s, acct, save) {
    const permBox = el("div");
    const check = async (extra) => {
      permBox.replaceChildren(group(row(extra?.restart ? "Restarting Roxxe\u2026" : "Checking\u2026", null)));
      let r;
      try { r = await api("/api/mac-permissions", { method: "POST", body: extra || {} }); }
      catch (e) { permBox.replaceChildren(note(e.message)); return; }
      if (r.restarting) { permBox.replaceChildren(note("Roxxe is restarting. Open Settings again in a few seconds.")); return; }
      permBox.replaceChildren(group(...r.items.map(i => row(i.name,
        i.on ? el("span", { class: "as-ok", text: "On" }) : el("button", { class: "as-btn", text: "Turn On\u2026", onclick: () => check({ open: i.key }) }),
        i.on ? null : `So Roxxe can ${i.why}`))),
        r.all_on ? note("Roxxe has everything it needs.") : el("div", { class: "as-actions" },
          el("span", { class: "as-note grow", text: "Switch Roxxe on in each page that opens, then restart Roxxe: macOS only applies them after a restart." }),
          el("button", { class: "as-btn primary", text: "Restart Roxxe", onclick: () => check({ restart: true }) })));
    };
    body.append(heading("Mac permissions"), permBox, heading("Screen"),
      group(row("Keep screenshot history", toggle(s.screenshot_history, on => save({ screenshot_history: on })), "Off: screenshots are deleted after Roxxe reads them"),
        row("Watch mode looks every", popup(String(s.watch_interval_s || 30), { 15: "15 seconds", 30: "30 seconds", 60: "1 minute", 120: "2 minutes", 300: "5 minutes" }, v => save({ watch_interval_s: Number(v) })))),
      note("Roxxe never records what you type and never looks at password managers or banking apps."));
    check();
  },

  async business(body) {
    const box = el("div", { class: "as-body flat" });
    body.append(box);
    const draw = (b) => {
      const putBiz = async (patch) => { try { draw(await api("/api/business", { method: "PUT", body: patch })); businessStart(); } catch (e) { toast(e.message); } };
      const anyOn = b.extras.some(x => x.on);
      box.replaceChildren(...[
        b.can_switch === false ? null : group(row("Business mode", toggle(b.business_mode, on => putBiz({ business_mode: on })), "Roxxe is set up for work: Company Brain, Team, Rules & Training")),
        b.business_mode ? heading("Older personal features") : null,
        b.business_mode ? group(row("Work features only", toggle(!anyOn, on => putBiz({ extras: Object.fromEntries(b.extras.map(x => [x.key, !on])) })),
          "Hides music, homework, coupons, job applications, pictures and the other personal features from before Roxxe for Business"),
          ...b.extras.map(x => row(x.name, toggle(x.on, on => putBiz({ extras: { [x.key]: on } })), x.desc))) : null,
        b.business_mode ? note("Nothing is deleted. Switch a feature back on any time.") : null,
        group(row("Leave company", el("button", { class: "as-btn danger", text: "Leave\u2026", onclick: async () => {
          if (confirm("Leave your company on this Roxxe? Your AI License stays; you'll set up the company again next.")) {
            await api("/api/company/leave", { method: "POST" }); await businessStart(); openPanel("academy"); } } }), "Set Roxxe up for a different company"))].filter(Boolean));
    };
    draw(await api("/api/business"));
  },

  async computer(body) {
    const st = await api("/api/status");
    const pc = st.pc || {};
    body.append(group(
      row("Status", el("span", { class: pc.connected ? "as-ok" : "as-value", text: pc.connected ? "Connected" : pc.paired ? "Offline" : "Not paired" })),
      pc.pc_name ? row("Computer", el("span", { class: "as-value", text: pc.pc_name })) : null,
      pc.connected ? row("Chat model", el("span", { class: "as-value", text: pc.capabilities?.models?.chat || "?" })) : null,
      pc.connected ? row("Memory", el("span", { class: "as-value", text: `${pc.capabilities?.ram_gb || "?"} GB` })) : null),
      note("Roxxe's brain runs on this computer. Nothing is sent to a cloud AI."));
  },

  async feedback(body) {
    const fb = await api("/api/feedback");
    const c = fb.counts || {};
    const role = state.business?.role;
    const kind = popup("idea", { idea: "An idea", problem: "Something's wrong" }, () => {});
    const text = el("textarea", { class: "as-textarea", rows: "5", placeholder: "Tell us what you'd like, or what went wrong\u2026" });
    const toMgr = role === "employee" ? toggle(true, () => {}, "Send to my manager too") : null;
    const send = el("button", { class: "as-btn primary", text: "Send Feedback", onclick: async () => {
      try { const r = await api("/api/feedback", { method: "POST", body: { kind: kind.value, text: text.value, to_manager: toMgr ? toMgr.querySelector("input").checked : false } });
        text.value = ""; toast(r.sent_to_manager ? "Thanks! Saved, and sent to your manager." : "Thanks! Saved.", 3500, "check"); }
      catch (e) { toast(e.message, 5000); } } });
    const what = el("textarea", { class: "as-textarea", rows: "3", placeholder: "What happened? (optional)" });
    body.append(
      el("div", { class: "as-stats" },
        el("div", {}, el("b", { text: c.helpful == null ? "\u2014" : `${c.helpful}%` }), el("span", { text: "answers rated helpful" })),
        el("div", {}, el("b", { text: String(c.up || 0) }), el("span", { text: "\uD83D\uDC4D in 30 days" })),
        el("div", {}, el("b", { text: String(c.down || 0) }), el("span", { text: "\uD83D\uDC4E in 30 days" }))),
      note("Rate any answer with the thumbs under it. It helps Roxxe get better at your work."),
      heading("Send feedback"),
      group(row("About", kind), el("div", { class: "as-row col" }, text), toMgr ? row("Also send to my manager", toMgr) : null),
      el("div", { class: "as-actions" }, send),
      heading("Report a problem"),
      group(el("div", { class: "as-row col" }, what),
        row("Make a report", el("button", { class: "as-btn", text: "Make Report\u2026", onclick: async (e) => {
          e.target.disabled = true;
          try { const r = await api("/api/report", { method: "POST", body: { what: what.value } }); toast(`Saved \u201c${r.name}\u201d on your Desktop. Send it to whoever helps you with Roxxe.`, 7000, "check"); }
          catch (er) { toast(er.message, 5000); } finally { e.target.disabled = false; } } }), "A file on your Desktop")),
      note("The report has Roxxe's version, your Mac and Roxxe's own warnings and errors. Never your chats, typing or files. Open it to see exactly what's in it before you send it."),
      heading("Help"),
      group(row("Help", el("button", { class: "as-btn", type: "button", text: "Open\u2026", onclick: () => openPanel("help") }), "Answers to common questions"),
        row("Contact Roxxe", el("button", { class: "as-btn", type: "button", text: "Write\u2026", onclick: () => openPanel("contact") })),
        row("Privacy", el("button", { class: "as-btn", type: "button", text: "Read\u2026", onclick: () => openPanel("privacy") }), "What stays on your Mac"),
        row("Terms of use", el("button", { class: "as-btn", type: "button", text: "Read\u2026", onclick: () => openPanel("terms") }))),
      fb.notes?.length ? heading("What you sent") : null,
      fb.notes?.length ? group(...fb.notes.slice(0, 8).map(n => row(n.text.slice(0, 80) + (n.text.length > 80 ? "\u2026" : ""), el("span", { class: "as-value", text: ago(n.at) }), n.kind === "problem" ? "Problem" : "Idea"))) : null);
  },
};

// ------------------------------------------------------------------------------------- account chip (sidebar)
async function drawAccountChip() {
  const foot = document.getElementById("foot-top");
  if (!foot) return;
  let a = {};
  try { a = await api("/api/account"); } catch { return; }
  let chip = document.getElementById("account-chip");
  if (!chip) { chip = el("button", { id: "account-chip", class: "account-chip", type: "button", onclick: () => { settingsPane = "account"; openPanel("settings"); } }); foot.prepend(chip); }
  chip.replaceChildren(el("span", { class: "as-avatar", text: sInitials(a.name) }),
    el("span", { class: "as-who" }, el("b", { text: a.name || "Sign in" }),
      el("small", { text: a.seat ? `${a.seat === "manager" ? "Manager" : "Employee"}${a.company ? " \u00b7 " + a.company : ""}` : "Seat code needed" })));
}
drawAccountChip();

// A new version is ready: a small card above your account in the side menu (Roxxe checks once a day by itself).
async function checkUpdateCard() {
  const foot = document.querySelector(".side-foot");
  if (!foot) return;
  let st = {};
  try { st = (await api("/api/app")).update || {}; } catch { return; }
  let card = document.getElementById("update-card");
  if (st.state !== "available") { card?.remove(); return; }
  if (!card) { card = el("button", { id: "update-card", class: "update-card", type: "button", onclick: () => { settingsPane = "update"; openPanel("settings"); } }); foot.prepend(card); }
  card.replaceChildren(el("span", { class: "as-tile", style: "--c:#0a84ff" }, icon("download")),
    el("span", { class: "as-who" }, el("b", { text: "Update ready" }), el("small", { text: `${st.name || st.tag || "A new Roxxe"} \u00b7 click to install` })));
}
setTimeout(checkUpdateCard, 4000);
setInterval(checkUpdateCard, 30 * 60 * 1000);

// ----------------------------------------------------------------------------------------- rate an answer
function addRating(msg, convId) {
  if (!msg || !msg.meta || msg.meta.querySelector(".rate") || !(msg.text || "").trim() || state.incognito) return;
  const box = el("span", { class: "rate" });
  const done = (up) => { box.replaceChildren(el("span", { class: "rate-done", text: up ? "Thanks!" : "Thanks. Roxxe will learn from this." })); };
  const why = () => {
    const pop = el("div", { class: "rate-why" }, el("b", { text: "What went wrong?" }),
      ...Object.entries({ wrong: "Wrong or made up", slow: "Too slow", didnt: "Didn't do it", long: "Too long", unclear: "Hard to understand", other: "Something else" })
        .map(([k, t]) => el("button", { class: "chip", type: "button", text: t, onclick: async () => {
          pop.remove(); done(false);
          try { await api("/api/feedback", { method: "POST", body: { kind: "rate", up: false, reason: k, conversation_id: convId } }); } catch {} } })));
    (msg.node.querySelector(".bubble") || msg.node).append(pop);  // inside the answer, under it (the message row is a flex row)
    scrollDown?.(true);
  };
  box.append(
    el("button", { class: "rate-btn", type: "button", title: "Good answer", "aria-label": "Good answer", text: "\uD83D\uDC4D", onclick: async () => {
      done(true); try { await api("/api/feedback", { method: "POST", body: { kind: "rate", up: true, conversation_id: convId } }); } catch {} } }),
    el("button", { class: "rate-btn", type: "button", title: "Not helpful", "aria-label": "Not helpful", text: "\uD83D\uDC4E", onclick: () => { box.replaceChildren(); why(); } }));
  msg.meta.append(box);
}

// -------------------------------------------------------------------------------------- Rules & Training
let rulesTimer = null, rulesTab = "rules";
async function renderRules(content) {
  clearInterval(rulesTimer);
  const v = await api("/api/rulebook");
  const owner = v.owner;
  const tabs = el("div", { class: "seg" }, ...[["rules", "Rules"], ["training", "Training"], ["workflows", "Workflows"]].map(([k, t]) =>
    el("button", { class: "seg-btn" + (rulesTab === k ? " on" : ""), type: "button", text: t, onclick: () => { rulesTab = k; openPanel("rules"); } })));
  const body = el("div", { class: "rules-body" });
  body.append = (...kids) => Element.prototype.append.apply(body, kids.filter(k => k != null && k !== false));
  content.replaceChildren(el("div", { class: "rules-top" }, tabs), body);
  if (rulesTab === "rules") drawRules(body, v);
  else if (rulesTab === "training") drawTraining(body, v);
  else drawWorkflows(body, v);
  if (v.training?.state === "building") rulesTimer = setInterval(() => { if (panelOpen === "rules") openPanel("rules"); else clearInterval(rulesTimer); }, 2500);
}

function drawRules(body, v) {
  const owner = v.owner;
  const act = async (b) => { try { await api("/api/rulebook", { method: "POST", body: b }); openPanel("rules"); } catch (e) { toast(e.message, 5000); } };
  const add = el("textarea", { class: "input", rows: "3", placeholder: "One rule per line. For example:\nNever offer more than 10% off without a manager.\nSign customer emails \u201cThe TideWell team\u201d." });
  const items = v.rules.map((r, i) => {
    const text = el("span", { class: "grow rule-text", text: r.text });
    const li = el("li", { class: "rule" }, el("span", { class: "rule-n", text: String(i + 1) }), text,
      owner ? el("button", { class: "link-btn", type: "button", text: "Edit", onclick: () => {
        const inp = el("input", { class: "input grow", value: r.text });
        const ok = el("button", { class: "btn", text: "Save", onclick: () => act({ action: "edit", id: r.id, text: inp.value }) });
        inp.onkeydown = (e) => { if (e.key === "Enter") ok.click(); if (e.key === "Escape") openPanel("rules"); };
        li.replaceChildren(el("span", { class: "rule-n", text: String(i + 1) }), inp, ok); inp.focus(); } }) : null,
      owner ? el("button", { class: "link-btn", type: "button", text: "Remove", onclick: () => act({ action: "remove", id: r.id }) }) : null);
    return li;
  });
  body.append(
    el("div", { class: "home-card rules-hero" }, el("div", { class: "rules-hero-ic" }, icon("shield")),
      el("div", { class: "grow" }, el("h3", { text: owner ? "Your company's rules" : "Company rules" }),
        el("p", { class: "help", text: owner ? "Every Roxxe on your team follows these when it writes or answers. If someone asks Roxxe for something that would break one, Roxxe reminds them." :
          "Roxxe follows these for you, and reminds you if something would break one." })),
      el("div", { class: "rules-count" }, el("b", { text: String(v.rules.length) }), el("span", { text: v.rules.length === 1 ? "rule" : "rules" }),
        el("b", { text: String(v.reminders || 0) }), el("span", { text: v.reminders === 1 ? "reminder" : "reminders" }))),
    v.rules.length ? el("ol", { class: "rule-list" }, ...items) : el("p", { class: "help", text: owner ? "No rules yet. Add your first ones below." : "Your manager hasn't added rules yet." }),
    owner ? el("div", { class: "home-card" }, el("h3", { text: "Add rules" }), add,
      el("div", { class: "row" }, el("button", { class: "btn primary", text: "Add", onclick: () => { if (add.value.trim().length > 3) act({ action: "add", text: add.value }); } }),
        el("span", { class: "help", text: "Tip: say \u201cadd a rule: \u2026\u201d in the chat." }))) : null,
    el("div", { class: "home-card" }, el("h3", { text: "Check something" }),
      el("p", { class: "help", text: "Writing an email or a quote? Ask Roxxe to check it against the rules before you send it." }),
      el("div", { class: "row" }, el("button", { class: "btn", text: "Check my screen", onclick: () => sendNow("check my screen against our rules") }),
        el("button", { class: "btn", text: "What are our rules?", onclick: () => sendNow("what are our rules") }))));
}

function drawTraining(body, v) {
  const owner = v.owner, t = v.training || {}, mods = t.modules || [];
  const act = async (b) => { try { await api("/api/rulebook", { method: "POST", body: b }); openPanel("rules"); } catch (e) { toast(e.message, 5000); } };
  const done = new Set(v.my_done || []);
  const mine = v.mine || {};
  const list = mods.length ? el("div", { class: "mod-list" }, ...mods.map((m, i) => el("details", { class: "mod" + (done.has(String(m.id)) ? " done" : "") },
    el("summary", {}, el("span", { class: "mod-n", text: done.has(String(m.id)) ? "\u2713" : String(i + 1) }), el("b", { class: "grow", text: m.title }),
      el("span", { class: "help", text: `${m.points.length} points \u00b7 ${m.quiz.length} questions` })),
    el("ul", {}, ...m.points.map(p => el("li", { text: p }))),
    m.quiz.length ? el("div", { class: "mod-quiz" }, ...m.quiz.map(q => el("p", {}, el("b", { text: q.q }), el("br"),
      ...q.choices.map((c, k) => el("span", { class: "quiz-choice" + (owner && k === q.answer ? " right" : ""), text: `${"ABCD"[k]}. ${c}` }))))) : null,
    owner ? el("div", { class: "row" }, el("button", { class: "link-btn", text: "Remove module", onclick: () => { if (confirm(`Remove \u201c${m.title}\u201d?`)) act({ action: "remove_module", id: m.id }); } })) : null))) : null;
  if (!owner) {
    const pct = mine.total ? Math.round(100 * mine.done / mine.total) : 0;
    body.append(mods.length ? el("div", { class: "home-card train-hero" },
      el("h3", { text: t.title || "Company training" }),
      el("p", { class: "help", text: mine.done >= mine.total ? `You've finished all ${mine.total} modules${mine.score != null ? " \u00b7 " + mine.score + "% right" : ""}.` : `${mine.done} of ${mine.total} modules done. Each takes about 3 minutes in the chat.` }),
      el("div", { class: "progress" }, el("i", { style: `width:${pct}%` })),
      el("div", { class: "row" }, el("button", { class: "btn primary", text: mine.done ? (mine.done >= mine.total ? "Review" : "Continue training") : "Start training", onclick: () => sendNow(mine.done >= mine.total ? "what are our rules" : "start my training") })))
      : el("p", { class: "help", text: "Your manager hasn't set up company training yet." }), list);
    return;
  }
  const material = el("textarea", { class: "input", rows: "8", placeholder: "Paste your training material: how you do things, what new people must know, your policies\u2026\n\nOr leave it empty and Roxxe uses your rules and what's in the Company Brain." });
  material.value = t.source || "";
  const title = el("input", { class: "input", value: t.title || "", placeholder: "Program name (e.g. Welcome to TideWell)" });
  const useBrain = switchRow("Also use what the Company Brain knows", t.use_brain !== false, () => {});
  const file = el("input", { type: "file", class: "hidden", accept: ".pdf,.doc,.docx,.txt,.md,.csv,.xlsx,.xls,.rtf" });
  file.onchange = async () => {
    const fd = new FormData(); fd.append("file", file.files[0]);
    try { const r = await api("/api/rulebook/file", { method: "POST", body: fd }); material.value = (material.value ? material.value + "\n\n" : "") + r.text; toast(`Added the text of \u201c${r.name}\u201d.`, 3000, "check"); }
    catch (e) { toast(e.message, 5000); } };
  const building = t.state === "building";
  const people = (v.people || []).filter(p => p.total);
  body.append(
    el("div", { class: "home-card" }, el("h3", { text: "Training program" }),
      el("p", { class: "help", text: "Roxxe turns your material into short modules, each with a few points and a 2-question quiz, using only what you give it. New employees take it in the chat (\u201cstart my training\u201d) and you see who finished." }),
      title, material,
      el("div", { class: "row" }, el("button", { class: "btn", text: "Add a document\u2026", onclick: () => file.click() }), file, useBrain),
      el("div", { class: "row" }, el("button", { class: "btn primary", text: building ? "Building\u2026" : mods.length ? "Rebuild the program" : "Build the program", disabled: building,
        onclick: () => act({ action: "build", text: material.value, title: title.value, use_brain: useBrain.querySelector("input").checked }) }),
        building ? el("span", { class: "help", text: t.step || "Working\u2026" }) : t.state === "failed" ? el("span", { class: "help warnish", text: t.error || "Couldn't build it." }) :
          t.built_at ? el("span", { class: "help", text: `Built ${ago(t.built_at)} \u00b7 ${mods.length} modules` }) : null,
        mods.length ? el("button", { class: "btn", text: "Try it myself", onclick: () => sendNow("start my training") }) : null)),
    people.length ? el("div", { class: "home-card" }, el("h3", { text: "Who's done it" }),
      el("ul", { class: "train-people" }, ...people.map(p => el("li", {}, el("b", { class: "grow", text: p.name }),
        el("span", { class: "help", text: `${p.done} of ${p.total} modules${p.score != null ? " \u00b7 " + p.score + "% right" : ""}` }),
        el("div", { class: "progress mini" }, el("i", { style: `width:${Math.round(100 * p.done / Math.max(1, p.total))}%` })))))) : null,
    list ? el("h3", { class: "list-title", text: `${t.title || "The program"} \u00b7 ${mods.length} modules` }) : null, list);
}

async function drawWorkflows(body, v) {
  const owner = v.owner;
  const act = async (b) => { try { await api("/api/rulebook", { method: "POST", body: b }); openPanel("rules"); } catch (e) { toast(e.message, 5000); } };
  const wf = (w) => el("details", { class: "mod" },
    el("summary", {}, el("span", { class: "mod-n" }, icon("play")), el("b", { class: "grow", text: w.name }),
      el("span", { class: "help", text: `${w.steps.length} steps${w.by ? " \u00b7 by " + w.by : ""}` })),
    el("ol", {}, ...w.steps.map(s => el("li", { text: s.say || [s.app, s.target].filter(Boolean).join(": ") }))),
    el("div", { class: "row" },
      el("button", { class: "btn primary", text: "Show me how", onclick: () => sendNow(`show me how to ${w.name}`) }),
      el("button", { class: "btn", text: "Do it for me", onclick: () => sendNow(`do ${w.name}`) }),
      owner ? el("button", { class: "link-btn", text: "Stop sharing", onclick: () => act({ action: "unshare", id: w.id }) }) : null));
  body.append(el("div", { class: "home-card" }, el("h3", { text: owner ? "Show it once, the whole team can do it" : "Your team's workflows" }),
    el("p", { class: "help", text: owner ? "Do a task once while Roxxe watches (it notes each app and button you click, never what you type). Share it, and everyone's Roxxe can point them through it step by step, or do it for them." :
      "Your manager showed Roxxe how these are done. Roxxe can point you through each step, or do it for you." }),
    owner ? el("div", { class: "row" }, (() => { const n = el("input", { class: "input grow", placeholder: "Name the task (e.g. send a quote)" });
      const go = el("button", { class: "btn primary", text: "Start recording", onclick: () => { if (n.value.trim()) sendNow(`watch me ${n.value.trim()}`); } });
      n.onkeydown = (e) => { if (e.key === "Enter") go.click(); };
      return el("div", { class: "row grow" }, n, go); })()) : null,
    owner ? el("p", { class: "help", text: "When you're done, say \u201cstop\u201d. Then share it here." }) : null));
  if (v.workflows.length) body.append(el("h3", { class: "list-title", text: "Shared with the team" }), el("div", { class: "mod-list" }, ...v.workflows.map(wf)));
  else body.append(el("p", { class: "help", text: owner ? "Nothing shared yet." : "Nothing shared yet." }));
  if (owner) {
    let mine = [];
    try { mine = (await api("/api/rulebook", { method: "POST", body: { action: "my_skills" } })).skills || []; } catch {}
    const shared = new Set(v.workflows.map(w => w.name.toLowerCase()));
    const left = mine.filter(s => !shared.has(s.name.toLowerCase()) && s.kind !== "team");
    if (left.length) body.append(el("h3", { class: "list-title", text: "Your recordings" }),
      el("div", { class: "mod-list" }, ...left.map(s => el("div", { class: "mod flat" }, el("span", { class: "mod-n" }, icon("play")), el("b", { class: "grow", text: s.name }),
        el("span", { class: "help", text: `${s.steps} steps` }), el("button", { class: "btn", text: "Share with team", onclick: () => act({ action: "share", name: s.name }) })))));
  }
}

// ----------------------------------------------------------------------------------------------- Value report
let valueRange = "month";
async function renderValue(content) {
  const v = await api("/api/value");
  const T = v.totals || {}, names = T.cat_names || {};
  const maxW = Math.max(1, ...v.weeks);
  const weekLabel = (i) => i === 7 ? "This week" : `${7 - i}w ago`;
  const people = v.people.filter(p => !p.you || v.people.length === 1);
  const hours = (m) => `${(m / 60).toFixed(m < 600 ? 1 : 0)} h`;
  content.replaceChildren(...[
    el("div", { class: "value-hero" },
      el("div", { class: "vh-main" }, el("span", { class: "vb-kicker", text: `What Roxxe did for ${v.company || "your team"}` }),
        el("b", { class: "vh-num", text: money(T.money_month) }), el("span", { class: "vb-sub", text: `saved in the last 30 days \u00b7 about ${money(T.money_year)} a year` })),
      el("button", { class: "btn", text: "Print or save as PDF", onclick: () => window.print() })),
    el("div", { class: "home-grid stats" }, ...[
      [`${T.month_hours || 0} h`, "of work done for the team", "30 days"], [String(T.month_tasks || 0), "tasks done", "30 days"],
      [v.helpful == null ? "\u2014" : `${v.helpful}%`, "answers rated helpful", `${v.ratings} ratings`],
      [String(v.reminders), "rule reminders", `${v.rules} rules`],
      [`${v.trained_done}/${v.trained_of || 0}`, "finished training", `${v.modules} modules`],
      [String(v.brain), "company facts learned", `${v.workflows} team workflows`]].map(([b, s, sub]) =>
        el("div", { class: "home-card stat" }, el("b", { text: b }), el("span", { text: s }), el("small", { text: sub })))),
    el("div", { class: "home-card" }, el("h3", { text: "Time saved, week by week" }),
      el("div", { class: "week-bars" }, ...v.weeks.map((m, i) => el("div", { class: "wb" + (i === 7 ? " now" : "") },
        el("span", { class: "wb-v", text: m ? hours(m) : "" }), el("i", { style: `--h:${Math.round(100 * m / maxW)}%` }), el("span", { class: "wb-l", text: weekLabel(i) })))),
      el("p", { class: "help", text: `Counted from the work Roxxe did (an email about 6 minutes, a document about 12) at ${money(T.savings?.wage)}/hour. Change these in the Control Center.` })),
    el("div", { class: "home-card" }, el("h3", { text: "By person" }),
      el("p", { class: "help", text: "Counts only: never what anyone typed." }),
      el("div", { class: "value-table" },
        el("div", { class: "vt-row vt-head" }, ...["Person", "Tasks (30 d)", "Time saved", "AI License", "Training", "Helpful", "Reminders"].map(h => el("span", { text: h }))),
        ...people.map(p => el("div", { class: "vt-row" },
          el("span", {}, el("b", { text: p.name + (p.you ? " (you)" : "") }), p.job ? el("small", { text: p.job }) : null),
          el("span", { text: String(p.month_tasks) }), el("span", { text: hours(p.minutes) }),
          el("span", { class: p.licensed ? "ok-line" : "", text: p.licensed ? "\u2713 Licensed" : "In progress" }),
          el("span", { text: p.training?.total ? `${p.training.done}/${p.training.total}` : "\u2014" }),
          el("span", { text: p.up + p.down ? `${Math.round(100 * p.up / (p.up + p.down))}%` : "\u2014" }),
          el("span", { text: String(p.reminders || 0) }))))),
    (T.top || []).length ? el("div", { class: "home-card" }, el("h3", { text: "What the team used Roxxe for this week" }),
      el("div", { class: "use-chips" }, ...T.top.map(([k, n]) => el("span", { class: "use-chip", text: `${names[k] || k} \u00b7 ${n}` })))) : null].filter(Boolean));
}
