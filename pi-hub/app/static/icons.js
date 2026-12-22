/* Simple line icons (24x24, drawn for Roxxe). icon("name") returns an <svg> element. */
"use strict";
const ICON_PATHS = {
  "help": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM9.6 9.2a2.5 2.5 0 0 1 4.9.6c0 1.7-2.5 2.2-2.5 3.7M12 16.8h.01",
  "mail": "M4 6h16v12H4zM4 7l8 6 8-6",
  "palette": "M12 3a9 9 0 0 0 0 18c1.2 0 1.6-.8 1.6-1.6 0-1-.8-1.4-.8-2.3 0-.9.7-1.6 1.6-1.6H17a4 4 0 0 0 4-4C21 6.6 17 3 12 3zM7.5 12h.01M9.5 8h.01M14.5 8h.01",
  "eye-off": "M3 3l18 18M10.6 6.1A9.8 9.8 0 0 1 12 6c5 0 8.5 4.3 9.5 6a12.6 12.6 0 0 1-2.6 3.2M6.6 6.6C4.4 8 3 10.1 2.5 12c1 1.7 4.5 6 9.5 6a9.6 9.6 0 0 0 4.4-1M9.9 9.9a3 3 0 0 0 4.2 4.2",
  "doc": "M7 3h7l5 5v13H7zM14 3v5h5M10 13h6M10 17h6",
  "plus": "M12 5v14M5 12h14",
  "sun": "M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM12 2.5v2M12 19.5v2M4.6 4.6l1.4 1.4M18 18l1.4 1.4M2.5 12h2M19.5 12h2M4.6 19.4L6 18M18 6l1.4-1.4",
  "cursor": "M5 3l14 7-6 2-2.5 6.5z",
  "laptop": "M5 6.5A1.5 1.5 0 0 1 6.5 5h11A1.5 1.5 0 0 1 19 6.5V15H5zM3 18h18",
  "mic": "M12 3a3 3 0 0 0-3 3v6a3 3 0 0 0 6 0V6a3 3 0 0 0-3-3zM5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21",
  "heart": "M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z",
  "rules": "M7 4h10a1.5 1.5 0 0 1 1.5 1.5v13A1.5 1.5 0 0 1 17 20H7a1.5 1.5 0 0 1-1.5-1.5v-13A1.5 1.5 0 0 1 7 4zM9 9h6M9 12.5h6M9 16h3.5",
  "chart": "M4 20h16M6.5 16v-4M11 16V8M15.5 16v-6M20 16V5",
  "bell": "M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15zM10 20a2 2 0 0 0 4 0",
  "book": "M5 5.5A1.5 1.5 0 0 1 6.5 4H19v14H6.5A1.5 1.5 0 0 0 5 19.5zM5 19.5A1.5 1.5 0 0 0 6.5 21H19M9 8h6",
  "phone": "M8 3h8a1.5 1.5 0 0 1 1.5 1.5v15A1.5 1.5 0 0 1 16 21H8a1.5 1.5 0 0 1-1.5-1.5v-15A1.5 1.5 0 0 1 8 3zM11 18h2",
  "badge": "M4 6.5A1.5 1.5 0 0 1 5.5 5h13A1.5 1.5 0 0 1 20 6.5v11a1.5 1.5 0 0 1-1.5 1.5h-13A1.5 1.5 0 0 1 4 17.5zM9 12.5a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM6 16c.6-1.6 1.7-2.4 3-2.4s2.4.8 3 2.4M14 10h3.5M14 13h2.5",
  "team": "M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM3.5 19c.7-3 2.8-4.7 5.5-4.7s4.8 1.7 5.5 4.7M16 11a2.5 2.5 0 1 0 0-5M17.5 14.6c1.8.5 3 2 3.5 4.4",
  "bolt": "M13 3L5 14h6l-1 7 8-11h-6z",
  "folder": "M3.5 7a2 2 0 0 1 2-2h4l2 2.2h7a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2h-13a2 2 0 0 1-2-2z",
  "sliders": "M4 7h10M18 7h2M4 12h4M12 12h8M4 17h12M20 17h0M16 5v4M10 10v4M18 15v4",
  "arrow-right": "M5 12h14M13 6l6 6-6 6",
  "bot": "M7 9h10a2 2 0 0 1 2 2v6a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-6a2 2 0 0 1 2-2zM12 5v4M12 4.5h.01M9.5 14h.01M14.5 14h.01M3 13v2M21 13v2",
  "x": "M6 6l12 12M18 6L6 18",
  "menu": "M4 7h16M4 12h16M4 17h16",
  "search": "M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14zM20 20l-3.5-3.5",
  "image": "M4 5h16v14H4zM4 16l4.5-4.5 3.5 3.5 3-3 5 5M15.5 9.5h.01",
  "memory": "M12 4l2.2 4.6L19 9.3l-3.5 3.4.8 4.8L12 15.2l-4.3 2.3.8-4.8L5 9.3l4.8-.7z",
  "shield": "M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6z",
  "list": "M9 6h11M9 12h11M9 18h11M4.5 6h.01M4.5 12h.01M4.5 18h.01",
  "settings": "M12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM19.4 13.5l1.6 1.2-2 3.4-1.9-.7a7 7 0 0 1-2 1.2L14.8 21h-4l-.3-2.4a7 7 0 0 1-2-1.2l-1.9.7-2-3.4 1.6-1.2a7 7 0 0 1 0-2.6L4.6 9.7l2-3.4 1.9.7a7 7 0 0 1 2-1.2L10.8 3h4l.3 2.4a7 7 0 0 1 2 1.2l1.9-.7 2 3.4-1.6 1.2a7 7 0 0 1 0 2.6z",
  "pause": "M9 5v14M15 5v14",
  "play": "M7 5l12 7-12 7z",
  "paperclip": "M20 11.5l-8.1 8.1a5 5 0 0 1-7.1-7.1l8.5-8.5a3.5 3.5 0 0 1 5 5l-8.5 8.5a2 2 0 0 1-2.8-2.8l7.8-7.8",
  "arrow-up": "M12 19V5M6 11l6-6 6 6",
  "stop": "M8 8h8v8H8z",
  "monitor": "M3 5h18v11H3zM8 20h8M12 16v4",
  "pointer": "M5 3l14 7-6 2-2 6z",
  "download": "M12 4v11M7 10l5 5 5-5M5 20h14",
  "refresh": "M20 11a8 8 0 0 0-14.6-4.5L4 8M4 4v4h4M4 13a8 8 0 0 0 14.6 4.5L20 16M20 20v-4h-4",
  "pencil": "M15 5l4 4L8 20H4v-4zM13 7l4 4",
  "trash": "M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3",
  "clock": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 7v5l3 2",
  "check": "M5 12.5l4.5 4.5L19 7.5",
  "alert": "M12 8v5M12 16.5h.01M10.3 4l-8 14a2 2 0 0 0 1.7 3h16a2 2 0 0 0 1.7-3l-8-14a2 2 0 0 0-3.4 0z",
  "globe": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM3 12h18M12 3c2.5 2.5 3.8 5.5 3.8 9s-1.3 6.5-3.8 9c-2.5-2.5-3.8-5.5-3.8-9S9.5 5.5 12 3z",
  "file": "M14 3H6v18h12V7zM14 3v4h4",
  "lock": "M6 11h12v10H6zM8.5 11V7.5a3.5 3.5 0 0 1 7 0V11",
  "info": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 11v6M12 7.5h.01",
  "sparkle": "M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5L18 18M6 18l2.5-2.5M15.5 8.5L18 6",
  "cpu": "M7 7h10v10H7zM10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4",
  "mouse": "M12 3a6 6 0 0 1 6 6v6a6 6 0 0 1-12 0V9a6 6 0 0 1 6-6zM12 7v3",
  "external": "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
  "home": "M4 11l8-7 8 7M6 9.5V20h12V9.5M10 20v-5h4v5",
  "grid": "M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z",
  "plug": "M9 3v5M15 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4",
  "activity": "M3 12h4l2.5-6 4 12 2.5-6H21",
  "chat": "M5 5h14a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H10l-5 4v-4H5a1 1 0 0 1-1-1V6a1 1 0 0 1 1-1z",
  "web": "M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM3 12h18M12 3c2.5 2.5 3.8 5.5 3.8 9s-1.3 6.5-3.8 9c-2.5-2.5-3.8-5.5-3.8-9S9.5 5.5 12 3z",
};
const LOGO_SVG = '<svg viewBox="0 0 24 24"><path d="M7 3.5v15l3.6-3.4 2.5 5.4 2.6-1.2-2.5-5.3 5.3-.2z"/></svg>';

function icon(name, cls = "i") {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("class", cls);
  svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path");
  path.setAttribute("d", ICON_PATHS[name] || ICON_PATHS.info);
  svg.append(path);
  return svg;
}

// any 24x24 line drawing by its path (the bots' icons come from the hub, so the page and the mini orbs match)
function pathIcon(d, cls = "i") {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("viewBox", "0 0 24 24"); svg.setAttribute("class", cls); svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS(ns, "path"); path.setAttribute("d", d || ICON_PATHS.sparkle);
  svg.append(path);
  return svg;
}

function hydrateIcons(root = document) {
  root.querySelectorAll("[data-icon]").forEach(n => { if (!n.querySelector("svg")) n.prepend(icon(n.dataset.icon)); });
  root.querySelectorAll("[data-logo]").forEach(n => { if (!n.innerHTML) n.innerHTML = LOGO_SVG; });
}
