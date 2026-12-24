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
    ["How do I add someone to my team?", "Managers: press Invite people. Open Roxxe on their computer, on the same Wi-Fi, and it shows up by itself. Press Add and type the number on their screen. For someone who isn't in the office, make a link instead."],
    ["What's my Roxxe code?", "Every Roxxe has its own code. It says whether you're a manager or an employee, and it resets your password. Find it in Settings > Account."],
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
   "Your seat code is checked with roxxe.online when you set up Roxxe: only the code and a random number for this computer are sent. A manager starting a company also sends its name and their early access code. Inviting someone sends their name and whether they're a manager or an employee, so the invite can greet them. If your manager's Roxxe can't be reached for a week, an employee's Roxxe asks once a day whether its seat is still open. When a manager removes someone, their Roxxe tells roxxe.online to close that seat."],
  ["Your team", "Roxxes in the same company talk to each other over your office network, not through us. Managers see counts only (lessons finished, tasks done, answers rated helpful), never what an employee typed, asked or saw."],
  ["Things Roxxe never does", "It never records your typing, never reads password managers or banking apps, never keeps passwords in the clipboard history, never saves call audio and never sends a message or email without your OK."],
  ["Deleting your data", "Delete any chat from the Chats page, any memory from Memory, and everything Roxxe learned about the company with Company Brain > Erase company memory. Removing Roxxe and its folder in ~/Library/Application Support/Roxxe removes everything."],
  ["Questions", "Use the Contact page in Roxxe (Help > Contact us)."],
]) };
EXTRA_PANELS.terms = { title: "Terms", wide: false, render: docPage("doc", "Terms of use", "December 22, 2026", [
  ["Using Roxxe", "Managers run the company's setup, rules and training, and invite people. Each invite is for one person on one computer."],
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
  { key: "reply", icon: "chat", name: "Customer replies", what: "Paste a customer's message and get a reply that uses your real prices, hours and rules.",
    instead: "AI customer service apps", price: 50, status: "ready", open: "reply", label: "Open" },
  { key: "review", icon: "heart", name: "Review replies", what: "Paste a Google or Yelp review and get a kind reply in your company's voice.",
    instead: "review reply services", price: 40, status: "ready", open: "review", label: "Open" },
  { key: "quote", icon: "doc", name: "Quotes and estimates", what: "Add the jobs and prices, and get a clean quote to print or send as a PDF.",
    instead: "quoting apps", price: 30, status: "ready", open: "quote", label: "Open" },
  { key: "receipt", icon: "paperclip", name: "Receipt reader", what: "Drop in a receipt photo. Roxxe reads the store, date and total into your spreadsheet.",
    instead: "receipt scanning apps", price: 20, status: "ready", open: "receipt", label: "Open" },
  { key: "find", icon: "search", name: "File finder", what: "Describe a file in your own words and Roxxe finds it on this Mac.",
    instead: "AI search apps", price: 8, status: "ready", open: "find", label: "Open" },
  { key: "tasks", icon: "list", name: "Voice notes to tasks", what: "Talk or type a messy note and get a clean to-do list, added to Reminders.",
    instead: "AI note apps", price: 10, status: "ready", open: "tasks", label: "Open" },
  { key: "meeting", icon: "clock", name: "Meeting times", what: "Finds open times on your calendar and writes the \u201cdoes Tuesday work?\u201d message.",
    instead: "scheduling apps", price: 12, status: "ready", open: "meeting", label: "Open" },
  { key: "inbox", icon: "mail", name: "Inbox helper", what: "Sorts your newest emails into needs you, good to know and junk, with reply drafts.",
    instead: "AI inbox apps", price: 30, status: "ready", open: "inbox", label: "Open" },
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
const TOOL_GROUPS = [["Customers", ["reply", "review", "email", "posts", "translate"]], ["Money", ["quote", "receipt"]],
  ["Your day", ["inbox", "meeting", "tasks", "calls", "dictation"]], ["Find things", ["find", "docs"]]];
function prefill(text) {
  closePanel();
  const box = document.querySelector("#input");
  if (box) { box.value = text; box.focus(); box.setSelectionRange(text.length, text.length); box.dispatchEvent(new Event("input")); }
}

// ---------- the built-in tools (aitools.py): each opens in the AI tools page, with a way back
let toolsHome = null;
const tlField = (label, input, hint) => el("label", { class: "tt-field" }, el("span", { text: label }), input, hint ? el("small", { text: hint }) : null);
const tlArea = (ph, rows = 6) => el("textarea", { class: "input tt-area", rows, placeholder: ph });
const tlInput = (ph, type = "text") => el("input", { class: "input", type, placeholder: ph });
function tlBusy(btn, text) { btn.disabled = true; btn.dataset.label = btn.textContent; btn.textContent = text; }
function tlDone(btn) { btn.disabled = false; btn.textContent = btn.dataset.label || btn.textContent; }
async function tlCopy(text, what = "Copied") {
  try { await navigator.clipboard.writeText(text); toast(what, 2200, "check"); }
  catch { const t = el("textarea", {}); t.value = text; document.body.append(t); t.select(); document.execCommand("copy"); t.remove(); toast(what, 2200, "check"); }
}
function tlResult(text, extra = []) {
  const box = el("textarea", { class: "input tt-area tt-out", rows: Math.min(16, Math.max(5, text.split("\n").length + 1)) });
  box.value = text;
  return el("div", { class: "tt-result" }, box,
    el("div", { class: "tt-actions" }, el("button", { class: "btn small primary", text: "Copy", onclick: () => tlCopy(box.value) }), ...extra));
}
const tlNote = (text) => el("p", { class: "tt-note", text });

const TOOL_VIEWS = {
  reply(body) {
    const msg = tlArea("Paste the customer's message here\u2026");
    const tone = el("select", { class: "input" }, ...[["friendly", "Friendly"], ["professional", "Professional"], ["short", "Short"], ["sorry", "Apologetic"]]
      .map(([v, t]) => el("option", { value: v, text: t })));
    const out = el("div");
    const go = el("button", { class: "btn primary", text: "Write reply", onclick: async () => {
      tlBusy(go, "Writing\u2026");
      try {
        const r = await api("/api/tools/reply", { method: "POST", body: { message: msg.value, tone: tone.value } });
        out.replaceChildren(tlResult(r.text),
          r.missing ? tlNote("Roxxe didn't find this in your Company Brain, so the reply says you'll check. Add the answer to the Company Brain and it will know next time.")
            : el("div", { class: "tt-src" }, el("small", { text: "Used from your Company Brain:" }), ...r.sources.map(f => el("div", { text: "\u2022 " + f.text }))));
      } catch (e) { toast(e.message, 5000); } finally { tlDone(go); }
    } });
    body.append(tlField("Their message", msg), tlField("Tone", tone), el("div", { class: "tt-go" }, go), out);
  },
  review(body) {
    const rev = tlArea("Paste the review here\u2026", 5);
    const stars = el("select", { class: "input" }, el("option", { value: "0", text: "Not sure" }),
      ...[5, 4, 3, 2, 1].map(n => el("option", { value: n, text: "\u2605".repeat(n) + "  " + n + (n === 1 ? " star" : " stars") })));
    const out = el("div");
    let picked = null;  // a Google review picked from the list: its reply can be posted
    const go = el("button", { class: "btn primary", text: "Write reply", onclick: async () => {
      tlBusy(go, "Writing\u2026");
      try {
        const r = await api("/api/tools/review", { method: "POST", body: { review: rev.value, stars: +stars.value } });
        const g = picked;
        const post = g ? el("button", { class: "btn small", text: "Post on Google", onclick: async (ev) => {
          const text = out.querySelector("textarea")?.value || r.text;
          if (!confirm(`Post this reply publicly on ${g.who}'s Google review?`)) return;
          ev.target.disabled = true;
          try { await api("/api/tools/review-post", { method: "POST", body: { id: g.id, text } }); toast("Posted on Google", 3000, "check"); }
          catch (e) { toast(e.message, 5000); ev.target.disabled = false; }
        } }) : null;
        out.replaceChildren(tlResult(r.text, post ? [post] : []));
      } catch (e) { toast(e.message, 5000); } finally { tlDone(go); }
    } });
    const gbox = el("div", { class: "tt-greviews" });
    body.append(gbox, tlField("The review", rev), tlField("Stars", stars), el("div", { class: "tt-go" }, go), out);
    api("/api/connectors").then(list => {
      if (!list.find(c => c.id === "greviews")?.connected) return;
      gbox.replaceChildren(el("div", { class: "tt-wait" }, "Loading your Google reviews\u2026"));
      api("/api/tools/google-reviews", { method: "POST", body: { n: 10 } }).then(r => {
        if (!r.reviews.length) return gbox.replaceChildren(tlNote("No Google reviews yet."));
        gbox.replaceChildren(el("small", { class: "help", text: "Your newest Google reviews: pick one" }),
          ...r.reviews.map(g => el("button", { class: "tt-rev" + (g.replied ? " replied" : ""), type: "button", onclick: () => {
            picked = g; rev.value = g.text || "(no words, only stars)"; stars.value = String(g.stars || 0); out.replaceChildren();
            gbox.querySelectorAll(".tt-rev").forEach(b => b.classList.toggle("on", b.dataset.id === g.id));
          }, "data-id": g.id },
            el("b", { text: "\u2605".repeat(g.stars) + "  " + g.who }), el("span", { text: (g.text || "").slice(0, 110) }),
            g.replied ? el("small", { text: "Already replied" }) : null)));
      }).catch(e => gbox.replaceChildren(tlNote(e.message)));
    }).catch(() => {});
  },
  quote(body) {
    const who = tlInput("Customer name");
    const rows = el("div", { class: "tt-rows" });
    const addRow = () => rows.append(el("div", { class: "tt-row" },
      el("input", { class: "input", placeholder: "What (e.g. Bathroom repair, labor)" }),
      el("input", { class: "input n", type: "number", min: "0", step: "any", placeholder: "Qty", value: "1" }),
      el("input", { class: "input n", type: "number", min: "0", step: "0.01", placeholder: "Price $" }),
      el("button", { class: "icon-btn", title: "Remove", onclick: e => e.currentTarget.parentElement.remove() }, icon("x"))));
    addRow(); addRow();
    const tax = el("input", { class: "input n", type: "number", min: "0", max: "30", step: "0.01", value: "0" });
    const notes = tlArea("Notes (optional): what's included, when you can start\u2026", 3);
    const out = el("div");
    const go = el("button", { class: "btn primary", text: "Make quote", onclick: async () => {
      const items = [...rows.children].map(r => { const [w, q, p] = r.querySelectorAll("input"); return { what: w.value, qty: q.value, price: p.value }; });
      tlBusy(go, "Making\u2026");
      try {
        const r = await api("/api/tools/quote", { method: "POST", body: { customer: who.value, items, tax: +tax.value || 0, notes: notes.value } });
        out.replaceChildren(el("div", { class: "tt-total" }, el("span", { text: r.number }), el("b", { text: "$" + r.total.toLocaleString(undefined, { minimumFractionDigits: 2 }) })),
          tlResult(r.text, r.path ? [el("button", { class: "btn small", text: "Open to print or save as PDF", onclick: () => api("/api/tools/open", { method: "POST", body: { path: r.path } }) })] : []),
          r.path ? tlNote("Saved in Documents \u203a Roxxe \u203a Quotes.") : null);
      } catch (e) { toast(e.message, 5000); } finally { tlDone(go); }
    } });
    body.append(tlField("For", who),
      el("div", { class: "tt-row tt-row-head" }, el("span", { text: "What" }), el("span", { class: "n", text: "Qty" }), el("span", { class: "n", text: "Price each" }), el("span")), rows,
      el("button", { class: "link-btn tt-add", text: "+ Add a line", onclick: addRow }),
      el("div", { class: "tt-narrow" }, tlField("Tax %", tax)), tlField("Notes", notes), el("div", { class: "tt-go" }, go), out);
  },
  async receipt(body) {
    const sum = await api("/api/tools/receipts", { method: "POST", body: {} }).catch(() => null);
    const pick = el("input", { type: "file", accept: "image/*,.heic,.pdf", style: "display:none" });
    const drop = el("div", { class: "tt-drop" }, icon("paperclip"), el("b", { text: "Drop a receipt photo here" }), el("small", { text: "or click to choose one (photo or screenshot)" }));
    const out = el("div");
    const read = async (file) => {
      if (!file) return;
      drop.classList.add("busy"); drop.querySelector("b").textContent = "Reading\u2026";
      try {
        const data = await new Promise((ok, no) => { const fr = new FileReader(); fr.onload = () => ok(fr.result); fr.onerror = no; fr.readAsDataURL(file); });
        const r = await api("/api/tools/receipt", { method: "POST", body: { image: data, ext: (file.name.split(".").pop() || "jpg") } });
        const f = { store: tlInput("Store"), date: tlInput("", "date"), total: tlInput("0.00", "number"), tax: tlInput("0.00", "number"),
          category: el("select", { class: "input" }, ...["Supplies", "Fuel", "Meals", "Office", "Software", "Travel", "Other"].map(c => el("option", { value: c, text: c }))) };
        f.store.value = r.store; f.date.value = r.date; f.total.value = r.total.toFixed(2); f.tax.value = r.tax.toFixed(2); f.category.value = r.category;
        const save = el("button", { class: "btn primary", text: "Save to spreadsheet", onclick: async () => {
          const s2 = await api("/api/tools/receipt-save", { method: "POST", body: Object.fromEntries(Object.entries(f).map(([k, v]) => [k, v.value])) });
          toast(`Saved. ${s2.count} receipt${s2.count === 1 ? "" : "s"}, $${s2.month.toFixed(2)} this month.`, 3500, "check"); out.replaceChildren();
        } });
        out.replaceChildren(el("div", { class: "tt-grid2" }, tlField("Store", f.store), tlField("Date", f.date), tlField("Total $", f.total),
          tlField("Tax $", f.tax), tlField("Category", f.category)), tlNote("Check the numbers, then save."), el("div", { class: "tt-go" }, save));
      } catch (e) { toast(e.message, 5000); }
      finally { drop.classList.remove("busy"); drop.querySelector("b").textContent = "Drop a receipt photo here"; pick.value = ""; }
    };
    drop.onclick = () => pick.click();
    pick.onchange = () => read(pick.files[0]);
    drop.ondragover = e => { e.preventDefault(); drop.classList.add("over"); };
    drop.ondragleave = () => drop.classList.remove("over");
    drop.ondrop = e => { e.preventDefault(); drop.classList.remove("over"); read(e.dataTransfer.files[0]); };
    body.append(drop, pick, out, sum && sum.count ? el("div", { class: "tt-actions" },
      el("small", { class: "tt-muted", text: `${sum.count} saved, $${sum.month.toFixed(2)} this month` }),
      el("button", { class: "btn small", text: "Open spreadsheet", onclick: () => api("/api/tools/open", { method: "POST", body: { path: sum.path } }) })) : null);
  },
  find(body) {
    const q = tlInput("e.g. the invoice from Mike last month, or the logo with the blue background");
    const out = el("div", { class: "tt-files" });
    const go = el("button", { class: "btn primary", text: "Find", onclick: async () => {
      tlBusy(go, "Looking\u2026");
      try {
        const r = await api("/api/tools/find", { method: "POST", body: { query: q.value } });
        out.replaceChildren(...(r.files.length ? r.files.map(f => el("div", { class: "tt-file" },
          el("div", { class: "tl-text" }, el("b", { text: f.name || f.path.split("/").pop() }), el("small", { text: f.path.replace(/^\/Users\/[^/]+/, "~") })),
          el("button", { class: "btn small", text: "Open", onclick: () => api("/api/tools/open", { method: "POST", body: { path: f.path } }).catch(e => toast(e.message)) }),
          el("button", { class: "link-btn", text: "Show in Finder", onclick: () => api("/api/tools/reveal", { method: "POST", body: { path: f.path } }).catch(e => toast(e.message)) })))
          : [tlNote("Nothing found. Try other words, like part of the file name or a word inside it.")]));
      } catch (e) { toast(e.message, 5000); } finally { tlDone(go); }
    } });
    q.onkeydown = e => { if (e.key === "Enter") go.click(); };
    body.append(tlField("What are you looking for?", q), el("div", { class: "tt-go" }, go), out);
  },
  tasks(body) {
    const note = tlArea("Type or dictate (hold your dictation key) everything on your mind\u2026 e.g. \u201cI need to call Sam tomorrow, order more flyers, and also send the Tidewell invoice by Friday\u201d", 6);
    const out = el("div");
    const go = el("button", { class: "btn primary", text: "Make my list", onclick: async () => {
      tlBusy(go, "Sorting\u2026");
      try {
        const r = await api("/api/tools/tasks", { method: "POST", body: { text: note.value } });
        if (!r.tasks.length) { out.replaceChildren(tlNote("Roxxe didn't find any to-dos. Try words like \u201cI need to\u2026\u201d or \u201cremember to\u2026\u201d.")); return; }
        const rows = r.tasks.map(t => { const cb = el("input", { type: "checkbox", checked: true }); const ti = el("input", { class: "input", value: t.title });
          const wh = el("input", { class: "input", value: t.when, placeholder: "when (optional)" }); return { cb, ti, wh, row: el("div", { class: "tt-task" }, cb, ti, wh) }; });
        const add = el("button", { class: "btn primary", text: "Add to Reminders", onclick: async () => {
          tlBusy(add, "Adding\u2026");
          try { const x = await api("/api/tools/remind", { method: "POST", body: { tasks: rows.filter(x => x.cb.checked).map(x => ({ title: x.ti.value, when: x.wh.value })) } });
            toast(`Added ${x.added} to Reminders`, 3000, "check"); }
          catch (e) { toast(e.message, 6000); } finally { tlDone(add); }
        } });
        out.replaceChildren(el("div", { class: "tt-tasks" }, ...rows.map(x => x.row)),
          el("div", { class: "tt-actions" }, add, el("button", { class: "btn small", text: "Copy list", onclick: () => tlCopy(rows.filter(x => x.cb.checked).map(x => "- " + x.ti.value + (x.wh.value ? ` (${x.wh.value})` : "")).join("\n")) })));
      } catch (e) { toast(e.message, 5000); } finally { tlDone(go); }
    } });
    body.append(tlField("Your note", note), el("div", { class: "tt-go" }, go), out);
  },
  meeting(body) {
    const who = tlInput("Who's it with? (e.g. Maria)"), topic = tlInput("What's it about? (optional)");
    const len = el("select", { class: "input" }, ...[15, 30, 45, 60, 90].map(m => el("option", { value: m, text: m + " minutes", selected: m === 30 })));
    const days = el("select", { class: "input" }, ...[[3, "Next 3 days"], [5, "Next 5 days"], [10, "Next 2 weeks"]].map(([v, t]) => el("option", { value: v, text: t, selected: v === 5 })));
    const out = el("div");
    const go = el("button", { class: "btn primary", text: "Find times", onclick: async () => {
      tlBusy(go, "Checking your calendar\u2026");
      try {
        const r = await api("/api/tools/meeting", { method: "POST", body: { who: who.value, topic: topic.value, minutes: +len.value, days: +days.value } });
        out.replaceChildren(r.slots.length ? tlResult(r.text) : tlNote("No open times found on weekdays between 9 and 5. Try a longer stretch of days."),
          tlNote(`Checked ${r.source}` + (r.busy ? ` (${r.busy} event${r.busy === 1 ? "" : "s"}). ` : ". ") + "Roxxe only writes the message; nothing is sent or booked."));
      } catch (e) { toast(e.message, 6000); } finally { tlDone(go); }
    } });
    body.append(el("div", { class: "tt-grid2" }, tlField("With", who), tlField("About", topic), tlField("How long", len), tlField("When", days)),
      el("div", { class: "tt-go" }, go), out);
  },
  inbox(body) {
    const out = el("div");
    const kinds = { needs: ["Needs you", "alert"], fyi: ["Good to know", "info"], junk: ["Probably junk", "trash"] };
    const load = async () => {
      out.replaceChildren(tlNote("Reading your newest emails\u2026"));
      try {
        const r = await api("/api/tools/inbox", { method: "POST", body: { n: 15 } });
        if (!r.mails.length) { out.replaceChildren(tlNote("Your inbox is empty.")); return; }
        const row = m => {
          const slot = el("div");
          return el("div", { class: "tt-mail " + m.kind },
            el("div", { class: "tt-mail-top" }, el("b", { text: m.name || m.from }), el("small", { text: (m.date || "").slice(0, 16).replace("T", " ") })),
            el("div", { class: "tt-mail-subj", text: m.subject || "(no subject)" }),
            el("small", { class: "tt-muted", text: (m.snippet || "").slice(0, 160) }),
            m.kind === "needs" ? el("div", { class: "tt-actions" }, el("button", { class: "btn small", text: "Draft a reply", onclick: async e => {
              const b = e.currentTarget; tlBusy(b, "Writing\u2026");
              try {
                const d = await api("/api/tools/email-reply", { method: "POST", body: { mail: m } });
                const extra = r.source === "gmail" ? [el("button", { class: "btn small", text: "Save as Gmail draft", onclick: async () => {
                  await api("/api/tools/gmail-draft", { method: "POST", body: { mail: m, text: slot.querySelector("textarea").value } }); toast("Saved in Gmail drafts", 3000, "check"); } })] : [];
                slot.replaceChildren(tlResult(d.text, extra));
              } catch (err) { toast(err.message, 5000); } finally { tlDone(b); }
            } })) : null, slot);
        };
        out.replaceChildren(...Object.keys(kinds).filter(k => r.counts[k]).map(k => el("div", { class: "hp-section" },
          el("h3", { text: `${kinds[k][0]} (${r.counts[k]})` }), ...r.mails.filter(m => m.kind === k).map(row))),
          tlNote((r.source === "gmail" ? "From Gmail. " : "From the Mail app. ") + "Replies are drafts: nothing is sent unless you send it."));
      } catch (e) { out.replaceChildren(tlNote(e.message)); }
    };
    body.append(el("div", { class: "tt-actions" }, el("button", { class: "btn small", text: "Refresh", onclick: load })), out);
    load();
  },
};

async function openTool(key) {
  const t = AI_TOOLS.find(x => x.open === key);
  const content = toolsHome;
  if (!t || !content) return;
  const body = el("div", { class: "tt-body" });
  content.replaceChildren(
    el("button", { class: "link-btn tt-back", onclick: () => openPanel("tools") }, "\u2039 AI tools"),
    el("div", { class: "tt-head" }, el("span", { class: "hp-tile big" }, icon(t.icon)),
      el("div", {}, el("h3", { text: t.name }), el("p", { text: t.what }))),
    body);
  content.scrollTop = 0;
  await TOOL_VIEWS[key](body);
}

EXTRA_PANELS.tools = { title: "AI tools", wide: true, render: async (content) => {
  const kit = await api("/api/kit").catch(() => ({ tools: [] }));
  const ready = AI_TOOLS.filter(t => t.status === "ready");
  const saved = Math.floor(ready.reduce((n, t) => n + t.price, 0) / 10) * 10;
  const chip = { beta: ["Beta", "beta"], soon: ["Coming soon", "soon"] };
  const toolRow = t => el("button", { class: "tool-row", type: "button", title: `Instead of ${t.instead}, about $${t.price} a month`, onclick: t.open ? () => openTool(t.open) : t.go },
    el("span", { class: "fold-ic" }, icon(t.icon)), el("span", { class: "fold-text" }, el("b", { text: t.name }), el("small", { text: t.what })),
    t.status === "beta" ? el("span", { class: "tl-chip beta", text: "Beta" }) : null, el("i", { class: "fold-chev", "aria-hidden": "true" }));
  toolsHome = content;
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
    ...TOOL_GROUPS.map(([title, keys]) => folds(title, ...keys.map(k => AI_TOOLS.find(t => t.key === k && t.status !== "soon")).filter(Boolean).map(toolRow))),
    folds("Make your own",
      fold("tools:new", { ic: "sparkle", title: "Build a tool", sub: "Describe a job you do often and Roxxe makes a tool for it", open: !mine.length },
        el("div", { class: "add-row" }, what, el("button", { class: "btn primary", text: "Build it", onclick: build }))),
      mine.length ? fold("tools:mine", { ic: "pencil", title: "Tools you made", right: mine.length, open: true }, el("div", { class: "tl-mine-list" }, ...mine.map(myCard))) : null),
    folds(null, fold("tools:soon", { ic: "clock", title: "Coming soon", right: AI_TOOLS.filter(t => t.status === "soon").length },
      el("div", { class: "lines" }, ...AI_TOOLS.filter(t => t.status === "soon").map(t => el("div", { class: "line" }, el("div", { class: "line-main" }, t.name, el("small", { text: t.what }))))))));
} };

// ---------------------------------------------------------------------------------------------- company setup
// For the manager, right after the seat code: what kind of business, the company's details, accounts, the website,
// then three real examples of what Roxxe can already do. Roxxe never asks for a password: accounts are connected by
// signing in on Google's or Microsoft's own page.
const SETUP_STEPS = [["industry", "Business"], ["details", "Details"], ["accounts", "Accounts"], ["website", "Website"], ["wow", "Try it"]];
EXTRA_PANELS.setup = { title: "Set up your company", wide: true, render: async (content, startAt) => {
  let d;
  try { d = await api("/api/setup"); } catch (e) { content.replaceChildren(el("p", { class: "help", text: e.message })); return; }
  let at = typeof startAt === "number" ? startAt : Math.max(0, SETUP_STEPS.findIndex(([k]) => !d.steps[k]));
  if (at < 0) at = SETUP_STEPS.length - 1;
  // switch at once; then refresh the ticks (and the page, if it shows live status) when the new state arrives
  const go = async (i) => {
    at = i; paint();
    try { d = await api("/api/setup"); } catch { return; }
    if (at !== i) return;
    if (SETUP_STEPS[i][0] === "website") paint(); else content.querySelector(".su-steps")?.replaceWith(steps());
  };
  const nav = (back, nextBtn) => el("div", { class: "su-nav" },
    back ? el("button", { class: "btn ghost", type: "button", text: "Back", onclick: () => go(at - 1) }) : el("span"), nextBtn);
  const steps = () => el("ol", { class: "su-steps" }, ...SETUP_STEPS.map(([k, label], i) =>
    el("li", { class: (i === at ? "on " : "") + (d.steps[k] ? "done" : "") },
      el("span", { class: "su-dot", text: d.steps[k] && i !== at ? "\u2713" : String(i + 1) }), el("span", { text: label }))));
  const head = (t, sub) => el("div", { class: "su-head" }, el("h2", { text: t }), sub ? el("p", { text: sub }) : null);

  const pages = {
    industry: () => {
      let pick = d.industry;
      const grid = el("div", { class: "su-grid" }, ...d.industries.map(x => {
        const b = el("button", { class: "su-card" + (x.key === pick ? " on" : ""), type: "button",
          onclick: () => { pick = x.key; grid.querySelectorAll(".su-card").forEach(c => c.classList.toggle("on", c === b)); next.disabled = false; } },
          icon(x.icon) || null, el("span", { text: x.name }));
        return b;
      }));
      const next = el("button", { class: "btn primary", type: "button", text: "Continue", disabled: pick ? null : "", onclick: async () => {
        next.disabled = true; next.textContent = "Setting up\u2026";
        try {
          const r = await api("/api/setup/industry", { method: "POST", body: { key: pick } });
          const a = r.added, bits = [];
          if (a.rules) bits.push(`${a.rules} starter rules`); if (a.modules) bits.push(`${a.modules} training lessons`);
          if (bits.length) toast(`Added ${bits.join(" and ")}. You can change them any time.`, 5000, "check");
          go(1);
        } catch (e) { toast(e.message); next.disabled = false; next.textContent = "Continue"; }
      } });
      return [head("What kind of business is it?", "Roxxe starts with rules, training and examples that fit. You can change all of it later."), grid, nav(false, next)];
    },
    details: () => {
      const p = d.profile || {};
      const f = (key, label, ph, type = "text") => {
        const i = el("input", { class: "input", type, value: p[key] || "", placeholder: ph, autocomplete: "off", "data-k": key });
        return el("label", { class: "su-field" }, el("span", { text: label }), i);
      };
      const form = el("div", { class: "su-form" },
        f("company_name", "Company name", "Sweet Crumbs Bakery"), f("your_name", "Your name", "Alex Rivera"),
        f("website", "Website", "yourcompany.com"), f("email", "Company email", "hello@yourcompany.com", "email"),
        f("phone", "Phone", "(555) 123-4567", "tel"), f("hours", "Opening hours", "Mon\u2013Fri 9am\u20135pm"),
        el("div", { class: "su-wide" }, f("address", "Address", "123 Main St, Springfield")));
      const next = el("button", { class: "btn primary", type: "button", text: "Continue", onclick: async () => {
        const body = {}; form.querySelectorAll("input").forEach(i => body[i.dataset.k] = i.value);
        next.disabled = true;
        try { await api("/api/setup/details", { method: "POST", body }); go(2); }
        catch (e) { toast(e.message); next.disabled = false; }
      } });
      return [head("Your company's details", "Customers ask for these all the time, so Roxxe uses them in replies and quotes."), form,
        el("p", { class: "su-note" }, icon("lock") || null, el("span", { text: "Roxxe never asks for passwords. Email and calendars are connected on the next step by signing in on Google's or Microsoft's own page." })),
        nav(true, next)];
    },
    accounts: () => {
      const has = id => d.connected.includes(id);
      const row = (ic, name, what, ids, action) => el("div", { class: "su-acct" + (ids.some(has) ? " on" : "") },
        el("span", { class: "su-acct-ic" }, icon(ic) || null),
        el("div", {}, el("b", { text: name }), el("small", { text: what })),
        ids.some(has) ? el("span", { class: "su-ok", text: "\u2713 Connected" })
          : el("button", { class: "btn", type: "button", text: "Connect", onclick: action }));
      const plugins = () => openPanel("plugins");
      const list = el("div", { class: "su-accts" },
        row("mail", "Gmail and Google Calendar", "Inbox helper, email drafts and meeting times", ["gmail", "gcal"], plugins),
        row("mail", "Outlook / Microsoft 365", "The same, for Microsoft email and calendars", ["outlook", "outlook_cal"], plugins),
        row("chart", "QuickBooks", "Money in and out, unpaid invoices, receipts", ["quickbooks"], plugins),
        row("grid", "Square or Shopify", "Sales today and this week, orders to ship", ["square", "shopify"], plugins),
        row("heart", "Google reviews", "New reviews arrive in Review replies", ["greviews"], plugins));
      const next = el("button", { class: "btn primary", type: "button", text: d.connected.length ? "Continue" : "Skip for now", onclick: () => go(3) });
      return [head("Connect your accounts", "Optional. Each one opens that company's own sign-in page; Roxxe keeps the key in your Mac's Keychain."),
        list, el("p", { class: "su-note" }, icon("info") || null, el("span", { text: "The Mail and Calendar apps on this Mac already work without connecting anything." })),
        nav(true, next)];
    },
    website: () => {
      const r = d.research || {}, site = (d.profile || {}).website || r.url || "";
      const status = el("div", { class: "su-study" });
      const draw = () => {
        const run = r.state === "running";
        status.replaceChildren(
          el("div", { class: "su-study-ic" + (run ? " busy" : "") }, icon(d.website_facts ? "check" : "globe") || null),
          el("div", {},
            el("b", { text: !site ? "No website yet" : run ? `Reading ${site.replace(/^https?:\/\//, "")}\u2026` : d.website_facts ? `Learned ${d.website_facts} facts from your website` : r.state === "failed" ? "Couldn't read the website" : "Ready to read your website" }),
            el("small", { text: run ? (r.step || "Reading your pages") + (r.pages ? ` \u00b7 ${r.pages} pages` : "") : "Roxxe reads only your own site, never other websites." })));
      };
      draw();
      if (r.state === "running") setTimeout(() => { if (status.isConnected) go(3); }, 2500);
      const input = el("input", { class: "input", placeholder: "yourcompany.com", value: site });
      const read = el("button", { class: "btn", type: "button", text: d.website_facts ? "Read it again" : "Read my website", onclick: async () => {
        if (!input.value.trim()) return toast("Type your website first.");
        read.disabled = true;
        try { await api("/api/setup/details", { method: "POST", body: { website: input.value, study: true } }); setTimeout(() => go(3), 600); }
        catch (e) { toast(e.message); read.disabled = false; }
      } });
      const next = el("button", { class: "btn primary", type: "button", text: "Continue", onclick: () => go(4) });
      return [head("Teach Roxxe your website", "It picks up your services, prices and policies, so answers are about your business."),
        status, el("div", { class: "row su-row" }, input, read),
        r.state === "running" ? el("p", { class: "help", text: "This takes a minute or two. You can continue: it keeps reading in the background." }) : null,
        nav(true, next)];
    },
    wow: () => {
      const box = el("div", { class: "su-wow" }, el("div", { class: "su-wait" }, el("span", { class: "spinner" }), el("span", { text: "Making three examples for your business\u2026" })));
      api("/api/setup/wow", { method: "POST", body: {} }).then(w => {
        const quiz = w.quiz ? (() => {
          const out = el("small", { class: "su-quiz-out" });
          return el("div", { class: "su-quiz" }, el("p", { text: w.quiz.q }),
            ...w.quiz.choices.map((c, i) => el("button", { class: "btn small", type: "button", text: c, onclick: (ev) => {
              const right = i === w.quiz.answer;
              ev.target.classList.add(right ? "right" : "wrong");
              out.textContent = right ? "That's right. New employees get questions like this in their training." : "Not quite. Try another one.";
            } })), out);
        })() : el("p", { class: "help", text: "Add rules or training material and Roxxe makes quiz questions from them." });
        box.replaceChildren(
          el("div", { class: "su-ex" }, el("span", { class: "su-ex-k" }, icon("chat") || null, "A customer asks"),
            el("p", { class: "su-q", text: "\u201c" + w.question + "\u201d" }),
            el("div", { class: "su-a", text: w.reply || "Roxxe's AI is still starting up, so this example will appear in AI tools \u203a Customer replies in a minute." }),
            w.missing && w.reply ? el("small", { class: "help", text: "Roxxe didn't know this yet, so it offered to check. Read your website or add facts in Company Brain and it will answer for real." }) : null),
          el("div", { class: "su-ex" }, el("span", { class: "su-ex-k" }, icon("doc") || null, "A quote, in seconds"),
            el("pre", { class: "su-pre", text: w.quote }),
            el("small", { class: "help", text: "Sample prices. Make real ones in AI tools \u203a Quotes." })),
          el("div", { class: "su-ex" }, el("span", { class: "su-ex-k" }, icon("badge") || null, "Training for new people"), quiz));
      }).catch(e => box.replaceChildren(el("p", { class: "help", text: e.message })));
      const next = el("button", { class: "btn primary", type: "button", text: "Finish", onclick: async () => {
        await api("/api/setup/done", { method: "POST", body: {} }).catch(() => {});
        toast("Your company is set up. Next: give your team their codes.", 5000, "check");
        closePanel?.(); if (typeof refreshFirstSteps === "function") setTimeout(refreshFirstSteps, 300);
      } });
      return [head("Here's Roxxe working for you", "Made just now from what Roxxe knows about your business."), box, nav(true, next)];
    },
  };
  const paint = () => {
    const [k] = SETUP_STEPS[at];
    content.replaceChildren(el("div", { class: "su" }, steps(), el("div", { class: "su-page", key: k }, ...pages[k]().filter(Boolean))));
  };
  paint();
} };
