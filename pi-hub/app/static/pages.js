/* Extra pages: all your chats, Help, Contact, Privacy and Terms. Loaded after app.js and settings.js; openPanel finds
   them in EXTRA_PANELS. */
"use strict";

window.EXTRA_PANELS = window.EXTRA_PANELS || {};
const SUPPORT_EMAIL = "";  // the Roxxe support address, shown on the Contact page once there is one

// --------------------------------------------------------------------------------------------- all chats
// The side menu shows only your newest few chats. Everything is here, a page at a time (fast with thousands).
EXTRA_PANELS.chats = { title: "Chats", wide: false, render: async (content) => {
  const PAGE = 60;
  let offset = 0, q = $("#conv-search")?.value || "", done = false, busy = false, lastGroup = "";
  const search = el("input", { class: "as-search chats-search", type: "search", placeholder: "Search all chats", value: q });
  const list = el("div", { class: "chats-list" });
  const more = el("div", { class: "chats-more" });
  const group = (ts) => {
    const d = new Date((ts || 0) * 1000), now = new Date();
    const day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
    const diff = Math.round((day(now) - day(d)) / 864e5);
    if (diff <= 0) return "Today";
    if (diff === 1) return "Yesterday";
    if (diff < 7) return "This week";
    if (diff < 31) return "This month";
    return d.toLocaleDateString(undefined, { month: "long", year: "numeric" });
  };
  const row = (c) => {
    const r = el("div", { class: "chat-row" + (c.id === state.conversationId ? " on" : ""), role: "button", tabindex: "0" },
      el("span", { class: "chat-row-title", text: plainTitle(c.title) }),
      el("span", { class: "chat-row-when", text: new Date((c.updated_at || 0) * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) }),
      el("span", { class: "chat-row-actions" },
        ib("pencil", "Rename", async e => { e.stopPropagation(); await renameConversation(c); reset(); }),
        ib("trash", "Delete", async e => { e.stopPropagation(); await deleteConversation(c); r.remove(); })));
    r.onclick = () => { closePanel(); openConversation(c.id); };
    r.onkeydown = e => { if (e.key === "Enter") r.onclick(); };
    return r;
  };
  const page = async () => {
    if (busy || done) return;
    busy = true;
    more.textContent = "Loading…";
    try {
      const got = await api(`/api/conversations?limit=${PAGE}&offset=${offset}` + (q ? `&q=${encodeURIComponent(q)}` : ""));
      offset += got.length;
      done = got.length < PAGE;
      const frag = document.createDocumentFragment();
      for (const c of got) {
        const g = group(c.updated_at);
        if (g !== lastGroup) { frag.append(el("div", { class: "chats-group", text: g })); lastGroup = g; }
        frag.append(row(c));
      }
      list.append(frag);
      more.textContent = done ? (offset ? "" : (q ? `No chats mention “${q}”.` : "No chats yet.")) : "";
    } catch (e) { more.textContent = e.message; }
    busy = false;
  };
  const reset = () => { offset = 0; done = false; lastGroup = ""; list.replaceChildren(); page(); };
  let t;
  search.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { q = search.value.trim(); reset(); }, 220); });
  // load the next page when you scroll near the bottom
  const io = new IntersectionObserver(es => { if (es.some(e => e.isIntersecting)) page(); });
  io.observe(more);
  content.append(el("div", { class: "chats-page" },
    el("div", { class: "chats-top" }, search,
      el("button", { class: "as-btn primary", type: "button", text: "New Chat", onclick: () => { closePanel(); $("#new-chat")?.click(); } })),
    list, more));
  await page();
} };

// --------------------------------------------------------------------------------------------- help
const HELP = [
  ["Getting started", [
    ["How do I talk to Roxxe?", "Click the orb in the top-right corner of your screen, or press Cmd+Shift+Space. Type or say what you need. Say \u201cHey Roxxe\u201d if you turned on the wake word."],
    ["What can Roxxe do on my Mac?", "Open apps, write and fix documents, read what's on your screen, answer questions about your company, teach you step by step by pointing, take notes and more. Ask \u201cwhat can you do?\u201d any time."],
    ["What's a seat code?", "The code you got when your company bought Roxxe. It decides whether this Mac is a manager seat or an employee seat. Find it in Settings > Account."],
  ]],
  ["For managers", [
    ["How do I teach Roxxe about my company?", "Open Company Brain, type your website and press Research. Roxxe reads only your website. Then press Start the talk to answer a few questions, or add documents."],
    ["How do I add the company rules?", "Open Rules & Training and type one rule per line. Every Roxxe on your team follows them and reminds people when something would break one."],
    ["How do I make a training program?", "In Rules & Training > Training, paste your handbook or add a document and press Build. New employees say \u201cstart my training\u201d in the chat."],
    ["How do I share a task with the team?", "Show Roxxe once (\u201cwatch me send a quote\u201d), then say \u201cshare send a quote with the team\u201d. Every employee's Roxxe can then do it."],
  ]],
  ["For employees", [
    ["How do I take my training?", "Say \u201cstart my training\u201d in the chat. Each part takes a few minutes and ends with two quick questions."],
    ["Can my manager see my chats?", "No. Your manager only sees counts (like how many lessons you finished), never what you typed or asked."],
  ]],
  ["Something's not working", [
    ["Roxxe can't see my screen or click", "Open System Settings > Privacy & Security and turn Roxxe on under Screen Recording and Accessibility. Settings > Privacy & Permissions in Roxxe shows what's missing."],
    ["The first answer is slow", "After a rest Roxxe needs a few seconds to wake its brain. It starts waking the moment you open the chat or start typing."],
    ["Something else", "Settings > Feedback & Support > Make Report saves a report on your Desktop. Send it to us from the Contact page."],
  ]],
];
EXTRA_PANELS.help = { title: "Help", wide: false, render: async (content) => {
  const box = el("div", { class: "doc-page" });
  const search = el("input", { class: "as-search", type: "search", placeholder: "Search help" });
  const body = el("div");
  const draw = () => {
    const q = search.value.trim().toLowerCase();
    body.replaceChildren(...HELP.map(([title, items]) => {
      const hits = items.filter(([h, a]) => !q || (h + " " + a).toLowerCase().includes(q));
      return hits.length ? el("section", {}, el("h3", { text: title }),
        ...hits.map(([h, a]) => el("details", { class: "faq", open: !!q }, el("summary", { text: h }), el("p", { text: a })))) : null;
    }).filter(Boolean));
    if (!body.children.length) body.append(el("p", { class: "muted", text: "Nothing found. Try the Contact page." }));
  };
  search.addEventListener("input", draw);
  draw();
  box.append(el("div", { class: "doc-hero" }, el("span", { class: "doc-ic" }, icon("help")), el("h2", { text: "How can we help?" })),
    search, body,
    el("div", { class: "doc-links" },
      el("button", { class: "as-btn", type: "button", text: "Contact us", onclick: () => openPanel("contact") }),
      el("button", { class: "as-btn", type: "button", text: "Privacy", onclick: () => openPanel("privacy") }),
      el("button", { class: "as-btn", type: "button", text: "Terms", onclick: () => openPanel("terms") })));
  content.append(box);
} };

// --------------------------------------------------------------------------------------------- contact
EXTRA_PANELS.contact = { title: "Contact", wide: false, render: async (content) => {
  const about = el("select", { class: "as-select" }, ...["A question", "A problem", "An idea", "Billing or seats"].map(t => el("option", { text: t })));
  const text = el("textarea", { class: "as-textarea", rows: 6, placeholder: "Write your message…" });
  const report = el("input", { type: "checkbox", checked: true });
  const status = el("p", { class: "as-note" });
  const send = el("button", { class: "as-btn primary", type: "button", text: "Save Message", onclick: async () => {
    if (!text.value.trim()) { text.focus(); return; }
    send.disabled = true;
    try {
      const r = await api("/api/contact", { method: "POST", body: { about: about.value, text: text.value.trim(), report: report.checked } });
      status.textContent = r.note || "Saved.";
      text.value = "";
      if (r.path) status.append(" ", el("button", { class: "link-btn", type: "button", text: "Show in Finder", onclick: () => api("/api/contact", { method: "POST", body: { reveal: r.path } }) }));
    } catch (e) { status.textContent = e.message; }
    send.disabled = false;
  } });
  content.append(el("div", { class: "doc-page" },
    el("div", { class: "doc-hero" }, el("span", { class: "doc-ic" }, icon("mail")), el("h2", { text: "Contact Roxxe" }),
      el("p", { class: "muted", text: "Roxxe never sends anything from your Mac on its own. Your message is saved as a file you can email to us, so you see exactly what goes out." })),
    el("div", { class: "as-group" },
      el("div", { class: "as-row" }, el("div", { class: "as-label" }, el("span", { text: "About" })), about),
      text,
      el("div", { class: "as-row" }, el("div", { class: "as-label" }, el("span", { text: "Add a problem report" }),
        el("small", { text: "Version, Mac and Roxxe's own errors. Never your chats." })), el("label", { class: "as-switch" }, report, el("span")))),
    el("div", { class: "as-actions" }, send), status,
    SUPPORT_EMAIL ? el("p", { class: "as-note", text: "Email: " + SUPPORT_EMAIL }) : null));
} };

// --------------------------------------------------------------------------------------------- privacy & terms
const docPage = (ic, title, updated, sections) => async (content) => {
  content.append(el("div", { class: "doc-page legal" },
    el("div", { class: "doc-hero" }, el("span", { class: "doc-ic" }, icon(ic)), el("h2", { text: title }), el("p", { class: "muted", text: "Last updated " + updated })),
    ...sections.map(([h, ...ps]) => el("section", {}, el("h3", { text: h }), ...ps.map(p => el("p", { text: p }))))));
};
EXTRA_PANELS.privacy = { title: "Privacy", wide: false, render: docPage("lock", "Privacy at Roxxe", "December 22, 2026", [
  ["The short version", "Roxxe runs on your Mac. Your chats, files, screen, memory and company knowledge stay on your Mac. Roxxe's AI is on your Mac too: nothing you ask is sent to an online AI."],
  ["What stays on your Mac", "Chats and memories (in an encrypted database), what Roxxe reads on your screen, documents you add, the Company Brain, training progress, recordings of tasks you show Roxxe, and settings.",
   "Plugin sign-ins and keys are kept only in your Mac's Keychain."],
  ["When Roxxe uses the internet", "Only when you ask for something that needs it: looking something up, reading your company's website, connecting a plugin you turned on, or checking for a Roxxe update (it asks the Roxxe releases page which version is newest and sends nothing about you).",
   "Your seat code is checked on your Mac."],
  ["Your team", "Roxxes in the same company talk to each other over your office network, not through us. Managers see counts only (lessons finished, tasks done, answers rated helpful), never what an employee typed, asked or saw."],
  ["Things Roxxe never does", "It never records your typing, never reads password managers or banking apps, never keeps passwords in the clipboard history, never saves call audio and never sends a message or email without your OK."],
  ["Deleting your data", "Delete any chat from the Chats page, any memory from Memory, and everything Roxxe learned about the company with Company Brain > Erase company memory. Removing Roxxe and its folder in ~/Library/Application Support/Roxxe removes everything."],
  ["Questions", "Use the Contact page in Roxxe (Help > Contact us)."],
]) };
EXTRA_PANELS.terms = { title: "Terms", wide: false, render: docPage("doc", "Terms of use", "December 22, 2026", [
  ["Using Roxxe", "Roxxe is sold to companies per seat. A manager seat runs the company's setup, rules and training; an employee seat is for one person. Each seat code is for one Mac at a time."],
  ["Your content", "What you and your team put into Roxxe is yours. It stays on your Macs and we don't get a copy."],
  ["AI can be wrong", "Roxxe's answers come from an AI model running on your Mac and from what your company taught it. Check important answers, numbers and anything you send to customers. Roxxe shows where company answers came from to help with that."],
  ["Fair use", "Don't use Roxxe to break the law, to watch people without their knowledge, or to get around the safety limits built into it (like asking before sending messages)."],
  ["Seats and billing", "Seats renew monthly until cancelled. A manager can add or remove seats."],
  ["Changes", "We may update Roxxe and these terms. Big changes are shown in the app before they apply."],
  ["Early version", "Roxxe is new. It's provided as is while we keep improving it, and our responsibility is limited to what the law allows."],
]) };

// ---------- AI tools: paid AI apps, built into Roxxe for free, plus tools you make yourself ----------
// Prices are rough monthly prices of the paid apps each one stands in for (they change; shown as "about").
const AI_TOOLS = [
  { key: "dictation", icon: "mic", name: "Dictation", what: "Talk and Roxxe types clean, well-spelled text in any app.",
    instead: "paid dictation apps", price: 15, status: "ready", go: () => { settingsPane = "dictation"; openPanel("settings"); }, label: "Set up" },
  { key: "docs", icon: "file", name: "Ask your documents", what: "Ask questions about your PDFs, menus, price lists and handbooks.",
    instead: "PDF chat apps", price: 10, status: "ready", go: () => openPanel("brain"), label: "Open" },
  { key: "email", icon: "mail", name: "Email replies", what: "Paste an email and get a reply in your company's voice, as a draft.",
    instead: "AI email apps", price: 30, status: "ready", go: () => prefill("Write a reply to this email: "), label: "Try it" },
  { key: "posts", icon: "bolt", name: "Posts and ads", what: "Social posts, ads and promo ideas that sound like your business.",
    instead: "AI marketing writers", price: 40, status: "ready", go: () => prefill("Write 3 Instagram posts about "), label: "Try it" },
  { key: "translate", icon: "globe", name: "Translate", what: "Translate messages, signs and menus for customers and staff.",
    instead: "translation apps", price: 9, status: "ready", go: () => prefill("Translate this into Spanish: "), label: "Try it" },
  { key: "calls", icon: "phone", name: "Call and meeting notes", what: "A short summary and to-do list after a call (Roxxe asks first, every time).",
    instead: "meeting note-takers", price: 17, status: "beta", go: () => prefill("Listen and take notes"), label: "Try it" },
  { key: "writing", icon: "pencil", name: "Fix my writing anywhere", what: "Select text in any app, press a key, and Roxxe makes it clearer or more polite.",
    instead: "writing checkers", price: 12, status: "soon" },
  { key: "guides", icon: "book", name: "How-to guides from clicks", what: "Do a task once and Roxxe writes a step-by-step guide with pictures for your team.",
    instead: "guide makers", price: 25, status: "soon" },
  { key: "grab", icon: "doc", name: "Copy text from the screen", what: "Copy words out of any picture, video or app that won't let you select them.",
    instead: "screen text grabbers", price: 8, status: "soon" },
  { key: "cutout", icon: "image", name: "Remove photo backgrounds", what: "Clean product photos with the background cut out, in one click.",
    instead: "background removers", price: 10, status: "soon" },
];
function prefill(text) {
  closePanel();
  const box = document.querySelector("#input");
  if (box) { box.value = text; box.focus(); box.setSelectionRange(text.length, text.length); box.dispatchEvent(new Event("input")); }
}

EXTRA_PANELS.tools = { title: "AI tools", wide: true, render: async (content) => {
  const kit = await api("/api/kit").catch(() => ({ tools: [] }));
  const ready = AI_TOOLS.filter(t => t.status === "ready");
  const saved = Math.floor(ready.reduce((n, t) => n + t.price, 0) / 10) * 10;
  const chip = { ready: ["Included", "ok"], beta: ["Beta", "beta"], soon: ["Coming soon", "soon"] };
  const card = t => el("div", { class: "tl-card" + (t.status === "soon" ? " soon" : "") },
    el("span", { class: "hp-tile big" }, icon(t.icon)),
    el("div", { class: "tl-text" },
      el("div", { class: "tl-name" }, el("b", { text: t.name }), el("span", { class: "tl-chip " + chip[t.status][1], text: chip[t.status][0] })),
      el("p", { text: t.what }),
      el("small", { text: `Instead of ${t.instead}, about $${t.price} a month` })),
    t.go ? el("button", { class: "btn small", text: t.label, onclick: t.go }) : null);
  // make your own: Roxxe's toolkit ("make me a tool that...")
  const mine = (kit.tools || []).filter(t => t.source === "mine");
  const what = el("input", { class: "input", placeholder: "Make me a tool that\u2026  (e.g. turns my job notes into a quote)" });
  const build = async () => {
    const v = what.value.trim().replace(/^(?:make|build|create)(?: me)? an? (?:new )?tool (?:that|to|which)\s*/i, "");
    if (v.length < 6) return what.focus();
    try { const r = await api("/api/kit", { method: "POST", body: { action: "make", what: v } });
      toast(`Built \u201c${r.name}\u201d. It's in your tools.`, 4000, "sparkle"); openPanel("tools"); }
    catch (e) { toast(e.message, 5000); }
  };
  what.onkeydown = e => { if (e.key === "Enter") build(); };
  const myCard = t => el("div", { class: "tl-mine" },
    el("div", { class: "tl-text" }, el("b", { text: t.name }), el("small", { text: t.what || "" })),
    t.uses ? el("em", { text: `used ${t.uses}\u00d7` }) : null,
    el("button", { class: "btn small primary", text: "Use", onclick: () => { closePanel(); sendNow(`use ${t.name}`); } }),
    el("button", { class: "link-btn", text: "Delete", onclick: async () => {
      if (!confirm(`Delete the tool \u201c${t.name}\u201d?`)) return;
      await api("/api/kit", { method: "POST", body: { action: "delete", name: t.name } }); openPanel("tools"); } }));
  content.replaceChildren(
    el("div", { class: "tl-hero" },
      el("div", {}, el("h3", { text: `About $${saved} a month of AI apps, included` }),
        el("p", { text: "Tools people usually pay for one by one, built into Roxxe. They run on this computer, so your work stays private." }))),
    el("div", { class: "tl-grid" }, ...AI_TOOLS.filter(t => t.status !== "soon").map(card)),
    el("div", { class: "hp-section" }, el("h3", { text: "Coming soon" }),
      el("div", { class: "tl-grid" }, ...AI_TOOLS.filter(t => t.status === "soon").map(card))),
    el("div", { class: "hp-section" }, el("h3", { text: "Make your own" }),
      el("p", { class: "tl-lead", text: "Describe a job you do often. Roxxe turns it into a tool you can use any time, and you can share it with your team." }),
      el("div", { class: "tl-build" }, icon("sparkle"), what, el("button", { class: "btn primary", text: "Build it", onclick: build })),
      mine.length ? el("div", { class: "tl-mine-list" }, ...mine.map(myCard)) : null));
} };
