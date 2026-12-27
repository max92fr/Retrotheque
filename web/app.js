/* Retrothèque — interface (JavaScript natif, sans dépendance) */
"use strict";

// ============================================================== utilitaires
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];

function h(tag, attrs, ...kids) {
  const el = document.createElement(tag);
  if (attrs) for (const [k, v] of Object.entries(attrs)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") el.className = v;
    else if (k === "html") el.innerHTML = v;
    else if (k === "style" && typeof v === "object") Object.assign(el.style, v);
    else if (k.startsWith("on") && typeof v === "function") el.addEventListener(k.slice(2), v);
    else if (k === "dataset") Object.assign(el.dataset, v);
    else if (v === true) el.setAttribute(k, "");
    else el.setAttribute(k, v);
  }
  for (const c of kids.flat(Infinity)) {
    if (c === null || c === undefined || c === false) continue;
    el.append(c instanceof Node ? c : document.createTextNode(String(c)));
  }
  return el;
}
const icon = (name, cls = "") => {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("class", "i " + cls);
  const u = document.createElementNS("http://www.w3.org/2000/svg", "use");
  u.setAttribute("href", "#i-" + name);
  s.append(u);
  return s;
};
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const fmt = (n) => (n ?? 0).toLocaleString("fr-FR");
const pct = (a, b) => (b ? Math.round((a / b) * 100) : 0);
const plural = (n, s, p) => `${fmt(n)} ${n > 1 ? (p || s + "s") : s}`;
const debounce = (fn, ms = 200) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
const fmtSize = (b) => !b ? "—" : b > 1 << 30 ? (b / (1 << 30)).toFixed(2) + " Go" : b > 1 << 20 ? (b / (1 << 20)).toFixed(1) + " Mo" : Math.max(1, Math.round(b / 1024)) + " Ko";
const year = (d) => (d && /^\d{4}/.test(d) ? d.slice(0, 4) : "");
const relEnc = (rel) => rel.replace(/^\.\//, "").split("/").map(encodeURIComponent).join("/");
const bust = {};
const mediaUrl = (sid, rel) => rel ? `/media/${encodeURIComponent(sid)}/${relEnc(rel)}${bust[rel] ? "?v=" + bust[rel] : ""}` : null;
const remoteUrl = (tok) => `/remote/${tok}`;
const isVideo = (p) => /\.(mp4|mkv|webm|avi|mov)$/i.test(p || "");
const isDoc = (p) => /\.(pdf|cbz)$/i.test(p || "");
const toInputDate = (d) => (d && /^\d{8}/.test(d) ? `${d.slice(0, 4)}-${d.slice(4, 6)}-${d.slice(6, 8)}` : "");
const fromInputDate = (v) => (v ? v.replace(/-/g, "") + "T000000" : "");
const fmtDate = (d) => (d && /^\d{8}/.test(d) ? (d.slice(4, 8) === "0101" ? d.slice(0, 4) : `${d.slice(6, 8)}/${d.slice(4, 6)}/${d.slice(0, 4)}`) : d || "");

const REGION_LABELS = { fr: "FR", eu: "EU", wor: "Monde", us: "US", jp: "JP", de: "DE", sp: "ES", it: "IT", uk: "UK", kr: "KR", br: "BR", au: "AU", asi: "Asie", nl: "NL", se: "SE", ca: "CA", cn: "CN", tw: "TW", ru: "RU", pt: "PT", hk: "HK", ss: "SS" };
const FIELD_LABELS = { name: "Nom", desc: "Description", releasedate: "Date de sortie", developer: "Développeur", publisher: "Éditeur", genre: "Genre", players: "Joueurs", rating: "Note", family: "Série", region: "Région", lang: "Langue" };
const SHORT = { nes: "NES", snes: "SNES", n64: "N64", gb: "GB", gbc: "GBC", gba: "GBA", nds: "DS", "3ds": "3DS", megadrive: "MD", mastersystem: "SMS", gamegear: "GG", sega32x: "32X", segacd: "MCD", megacd: "MCD", saturn: "SAT", dreamcast: "DC", psx: "PS1", ps2: "PS2", ps3: "PS3", psp: "PSP", psvita: "VITA", pcengine: "PCE", pcenginecd: "PCD", neogeo: "NEO", mame: "MAME", fbneo: "FBN", amiga500: "A500", amiga1200: "1200", atarist: "ST", amstradcpc: "CPC", c64: "C64", gamecube: "GC", wii: "Wii", wiiu: "WiiU", switch: "NSW", xbox: "XB", xbox360: "360", zxspectrum: "ZX", msx1: "MSX", msx2: "MSX2", atari2600: "2600", atari7800: "7800", atari5200: "5200", lynx: "LYNX", jaguar: "JAG", naomi: "NAO", atomiswave: "AW", gameandwatch: "G&W", windows: "WIN", dos: "DOS", scummvm: "SCVM", ports: "PORT", "3do": "3DO", colecovision: "COL", intellivision: "INTV", vectrex: "VEC", wswan: "WS", wswanc: "WSC", ngp: "NGP", ngpc: "NGPC", virtualboy: "VB", fds: "FDS", model2: "M2", model3: "M3", cdi: "CD-i", pcfx: "PCFX", x68000: "X68K", steam: "STM" };

function hue(str) { let x = 0; for (const c of str || "") x = (x * 31 + c.charCodeAt(0)) >>> 0; return x % 360; }
function sysLogo(sys, titled = false) {  // titled : le nom est déjà écrit à côté
  const dark = document.documentElement.dataset.theme === "dark";
  const box = h("div", { class: "sys-logo" });
  const im = h("img", { alt: sys.name, src: `/syslogo/${encodeURIComponent(sys.id)}?r=2${dark ? "&v=w" : ""}` });
  im.onerror = () => { if (titled) box.remove(); else box.replaceWith(h("h3", {}, sys.name)); };
  box.append(im);
  return box;
}
function sysBadge(sys, size) {
  const label = SHORT[sys.id] || sys.id.replace(/[^a-z0-9]/gi, "").slice(0, 4).toUpperCase();
  const hh = hue(sys.manufacturer || sys.id);
  return h("div", { class: "sys-badge", style: { background: `linear-gradient(135deg, hsl(${hh} 70% 52%), hsl(${(hh + 40) % 360} 75% 42%))`, fontSize: label.length > 3 ? (size ? "11px" : "9.5px") : null } }, label);
}

// ============================================================== API
async function api(url, body) {
  const opt = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  let r;
  try { r = await fetch(url, opt); } catch (e) { throw new Error("Retrothèque ne répond pas (serveur arrêté ?)"); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || `Erreur ${r.status}`);
  return data;
}

function toast(msg, kind = "", ms = 4200) {
  const t = h("div", { class: "toast " + kind }, h("div", {}, msg));
  $("#toasts").append(t);
  setTimeout(() => { t.style.transition = "opacity .3s, transform .3s"; t.style.opacity = 0; t.style.transform = "translateY(8px)"; setTimeout(() => t.remove(), 320); }, ms);
}
const fail = (e) => toast(e.message || String(e), "bad", 6500);

function confirmBox(title, text, okLabel = "Confirmer", danger = false) {
  return new Promise((res) => {
    const m = $("#modal");
    const close = (v) => { m.hidden = true; m.innerHTML = ""; res(v); };
    m.innerHTML = "";
    m.append(h("div", { class: "modal-box" },
      h("h3", {}, title), h("p", { html: text }),
      h("div", { class: "acts" },
        h("button", { class: "btn ghost", onclick: () => close(false) }, "Annuler"),
        h("button", { class: "btn " + (danger ? "danger solid" : "primary"), onclick: () => close(true) }, okLabel))));
    m.hidden = false;
    m.onclick = (e) => { if (e.target === m) close(false); };
  });
}

async function withLoading(btn, fn) {
  btn?.classList.add("loading");
  try { return await fn(); } catch (e) { fail(e); } finally { btn?.classList.remove("loading"); }
}

// ============================================================== état
const S = {
  state: null, systems: [], sysFilter: "games", query: "",
  sid: null, sys: null, tab: "collection",
  view: localStorage.getItem("rt.view") || "grid", filter: "all", search: "", sort: "name", sortDir: 1,
  groupVariants: localStorage.getItem("rt.group") !== "", romset: null,
  sel: new Set(), missing: null, missFilter: { q: "", regions: new Set() },
  game: null, gameTab: "infos", edits: {}, scrape: null,
  jobs: [], jobsOpen: false, config: null,
};

// ============================================================== thème
function applyTheme(t) {
  document.documentElement.dataset.theme = t;
  localStorage.setItem("rt.theme", t);
  $("#btnTheme").replaceChildren(icon(t === "dark" ? "moon" : "sun"));
}
applyTheme(localStorage.getItem("rt.theme") || (matchMedia("(prefers-color-scheme: light)").matches ? "light" : "dark"));
$("#btnTheme").onclick = () => applyTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark");

// ============================================================== systèmes (barre latérale)
let systemsSig = "";
async function loadSystems(refresh = false, quiet = refresh) {  // quiet : ne redessine que si les données ont changé
  try {
    const d = await api("/api/systems" + (refresh ? "?refresh=1" : ""));
    const sig = JSON.stringify(d.systems), redraw = !quiet || sig !== systemsSig;
    systemsSig = sig;
    S.systems = d.systems;
    if (redraw) renderSidebar();
    const foot = $("#sideFoot");
    if (d.refreshing) {
      foot.innerHTML = "";
      foot.append(h("div", {}, `Analyse des dossiers… ${d.total ? `${d.done}/${d.total}` : ""}`),
        h("div", { class: "progress" + (d.total ? "" : " indet") }, h("i", { style: { width: pct(d.done, d.total) + "%" } })));
      clearTimeout(loadSystems.timer);
      loadSystems.timer = setTimeout(() => loadSystems(false, true), 1500);
    } else {
      const withGames = S.systems.filter((s) => s.files > 0).length;
      foot.replaceChildren(h("span", {}, `${plural(S.systems.length, "dossier")} · ${withGames} avec jeux`),
        h("button", { class: "btn ghost sm", style: { float: "right", height: "22px", marginTop: "-2px" }, title: "Réanalyser tous les dossiers", onclick: () => loadSystems(true) }, icon("refresh")));
    }
    if (redraw && !S.sid && route().name === "home") {
      const main = $("#main"), top = main.scrollTop;
      renderHome();
      if (top) { $(".page", main)?.classList.remove("fade-in"); main.scrollTop = top; }
    }
  } catch (e) { fail(e); }
}

function sysTodo(s) { return s.files > 0 && (!s.gamelist.exists || s.gamelist.games < s.files || s.gamelist.desc < s.gamelist.games); }

function renderSidebar() {
  const list = $("#systemList");
  const q = S.query.toLowerCase();
  let items = S.systems.filter((s) => !q || s.name.toLowerCase().includes(q) || s.id.includes(q) || `${s.manufacturer || ""} ${s.group || ""}`.toLowerCase().includes(q));
  const hidden = new Set(S.config?.hidden_systems || []);
  if (S.sysFilter === "hidden" && S.config && !hidden.size) {  // dernier système réaffiché : retour à la liste normale
    S.sysFilter = "games";
    $$(".side-filter .chip").forEach((x) => x.classList.toggle("on", x.dataset.f === "games"));
  }
  if (S.sysFilter === "hidden") items = items.filter((s) => hidden.has(s.id));
  else items = items.filter((s) => !hidden.has(s.id));
  if (S.sysFilter === "games") items = items.filter((s) => s.files > 0);
  if (S.sysFilter === "todo") items = items.filter(sysTodo);
  const hc = $("#hiddenChip");
  if (hc) { hc.hidden = !hidden.size; hc.lastChild.textContent = String(hidden.size); }
  const groups = {};
  for (const s of items) (groups[s.group || s.manufacturer || "Autres"] ||= []).push(s);
  const frag = document.createDocumentFragment();
  const names = Object.keys(groups).sort((a, b) => groups[b].reduce((x, s) => x + s.files, 0) - groups[a].reduce((x, s) => x + s.files, 0) || a.localeCompare(b));
  for (const g of names) {
    frag.append(h("div", { class: "side-group" }, g));
    for (const s of groups[g].sort((a, b) => (a.year || 9999) - (b.year || 9999))) {
      const p = s.gamelist.games ? pct(s.gamelist.desc, Math.max(s.files, s.gamelist.games)) : 0;
      frag.append(h("a", { class: "sys-item" + (S.sid === s.id ? " active" : ""), href: `#/s/${encodeURIComponent(s.id)}`, title: `${s.name} — dossier « ${s.id} »` },
        sysBadge(s),
        h("div", { style: { minWidth: 0 } }, h("div", { class: "sys-name" }, s.name), h("div", { class: "sys-sub" }, [s.year, s.id].filter(Boolean).join(" · "))),
        h("div", {}, h("div", { class: "sys-count" }, s.files ? fmt(s.files) : "—"), s.files ? h("div", { class: "sys-bar" }, h("i", { style: { width: p + "%" } })) : null)));
    }
  }
  if (!items.length) frag.append(h("div", { class: "muted", style: { padding: "20px 10px", fontSize: "13px" } }, "Aucun système."));
  list.replaceChildren(frag);
}

$$(".side-filter .chip").forEach((b) => b.onclick = () => {
  S.sysFilter = b.dataset.f;
  $$(".side-filter .chip").forEach((x) => x.classList.toggle("on", x === b));
  renderSidebar();
});
$("#globalSearch").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.target.value.trim()) { const v = e.target.value; e.target.value = ""; S.query = ""; renderSidebar(); openPalette(v); }
});
$("#globalSearch").addEventListener("input", debounce((e) => {
  S.query = e.target.value.trim();
  renderSidebar();
  if (route().name === "home") renderHome();
}, 120));

// ============================================================== routeur
function route() {
  const p = location.hash.replace(/^#\/?/, "").split("/").map(decodeURIComponent);
  if (p[0] === "s" && p[1]) return { name: "system", sid: p[1], tab: p[2] || "collection" };
  if (p[0] === "reglages") return { name: "settings" };
  if (p[0] === "collections") return { name: "collections" };
  if (p[0] === "batocera") return { name: "batocera", tab: p[1] };
  return { name: "home" };
}

async function onRoute() {
  const r = route();
  closeDrawer(true);
  if (r.name === "system") {
    if (S.sid !== r.sid) { S.sid = r.sid; S.sys = null; S.missing = null; S.sel.clear(); S.filter = "all"; S.search = ""; }
    S.tab = r.tab;
    renderSidebar();
    await renderSystem();
  } else {
    S.sid = null; S.sys = null;
    renderSidebar();
    if (r.name === "settings") renderSettings(); else if (r.name === "collections") renderCollections(); else if (r.name === "batocera") renderBatocera(r.tab); else renderHome();
  }
}
window.addEventListener("hashchange", onRoute);

// ============================================================== accueil
function renderHome() {
  const main = $("#main");
  const q = S.query.toLowerCase();
  const hiddenSys = new Set(S.config?.hidden_systems || []);
  const all = S.systems.filter((s) => !hiddenSys.has(s.id) && (!q || s.name.toLowerCase().includes(q) || s.id.includes(q)));
  const withGames = all.filter((s) => s.files > 0).sort((a, b) => b.files - a.files);
  const empty = all.filter((s) => s.files === 0);
  const tot = withGames.reduce((a, s) => ({ files: a.files + s.files, gl: a.gl + Math.min(s.gamelist.games, s.files), desc: a.desc + Math.min(s.gamelist.desc, s.files), img: a.img + Math.min(s.gamelist.images, s.files) }), { files: 0, gl: 0, desc: 0, img: 0 });
  const page = h("div", { class: "page fade-in" });
  if (S.state && !S.state.roms_ok) {
    page.append(welcome());
    return main.replaceChildren(page);
  }
  page.append(h("div", { class: "hero" },
    h("div", {}, h("div", { class: "kicker" }, "Votre ludothèque Batocera"), h("h1", {}, "Tableau de bord"),
      S.state ? h("div", { class: "path" }, S.state.roms_path) : null)));
  page.append(h("div", { class: "stats" },
    stat("Systèmes avec jeux", fmt(withGames.length), `sur ${all.length}`),
    stat("Jeux", fmt(tot.files)),
    stat("Dans les gamelists", pct(tot.gl, tot.files) + "%", "", pct(tot.gl, tot.files)),
    stat("Avec description", pct(tot.desc, tot.files) + "%", "", pct(tot.desc, tot.files)),
    stat("Avec image", pct(tot.img, tot.files) + "%", "", pct(tot.img, tot.files))));
  if (!S.systems.length) {
    page.append(h("div", { class: "dash-grid" }, Array.from({ length: 8 }, () => h("div", { class: "skeleton", style: { height: "150px" } }))));
    return main.replaceChildren(page);
  }
  page.append(h("div", { class: "section-title" }, "Systèmes"));
  const grid = h("div", { class: "dash-grid" });
  for (const s of withGames) {
    const g = s.gamelist;
    const desc = Math.min(g.desc, s.files);
    const inGl = Math.min(g.games, s.files);
    const hh = hue(s.manufacturer || s.id);
    grid.append(h("a", { class: "sys-card", href: `#/s/${encodeURIComponent(s.id)}` },
      h("div", { class: "glow", style: { background: `hsl(${hh} 80% 55%)` } }),
      h("div", { class: "top" }, h("div", { style: { minWidth: 0, flex: 1 } }, sysLogo(s), h("div", { class: "meta" }, [s.name, s.manufacturer, s.year].filter(Boolean).join(" · ")))),
      h("div", { class: "nums" },
        h("div", {}, h("b", {}, fmt(s.files)), "jeux"),
        h("div", {}, h("b", {}, pct(desc, s.files) + "%"), "décrits"),
        s.completion ? h("div", { style: { textAlign: "right" } }, h("b", {}, pct(s.completion.owned, s.completion.total) + "%"), "du catalogue") :
          h("div", { style: { textAlign: "right" } }, h("b", {}, g.exists ? "✓" : "—"), "gamelist")),
      h("div", { class: "meter", title: `${fmt(desc)} décrits · ${fmt(inGl - desc)} sans description · ${fmt(s.files - inGl)} hors gamelist` },
        h("i", { class: "m1", style: { width: pct(desc, s.files) + "%" } }), h("i", { class: "m2", style: { width: pct(inGl - desc, s.files) + "%" } }))));
  }
  page.append(grid);
  page.append(h("div", { class: "legend" }, h("span", { style: { "--c": "var(--ok)" } }, "décrits"), h("span", { style: { "--c": "var(--warn)" } }, "dans la gamelist, sans description"), h("span", { style: { "--c": "var(--line-2)" } }, "hors gamelist")));
  if (empty.length) {
    page.append(h("div", { class: "section-title" }, `Dossiers vides (${empty.length})`));
    page.append(h("div", { class: "filters" }, empty.map((s) => h("a", { class: "chip", href: `#/s/${encodeURIComponent(s.id)}`, title: s.id }, s.name))));
  }
  main.replaceChildren(page);
}

function stat(lbl, val, small = "", bar = null, onclick = null) {
  return h("div", { class: "stat" + (onclick ? " clickable" : ""), onclick },
    h("div", { class: "lbl" }, lbl), h("div", { class: "val" }, val, small ? h("small", {}, small) : null),
    bar !== null ? h("div", { class: "bar" }, h("i", { style: { width: bar + "%" } })) : null);
}

// ============================================================== premier lancement
function welcome() {
  const inp = (v, ph) => h("input", { class: "input", type: "text", value: v || "", placeholder: ph, autocomplete: "off" });
  const roms = inp(S.state.roms_path, "\\\\BATOCERA\\share\\roms"), host = inp(S.state.batocera_host, "batocera.local ou 192.168.1.x");
  const lang = h("select", { class: "input" }, [["fr", "Français"], ["en", "Anglais"], ["es", "Espagnol"], ["de", "Allemand"], ["it", "Italien"], ["pt", "Portugais"]].map(([v, l]) => h("option", { value: v }, l)));
  const hint = h("div", { class: "muted", style: { fontSize: "12.5px", margin: "10px 0" } }, "Recherche de votre dossier…");
  api("/api/setup").then((r) => {
    if (!host.value) host.value = r.host;
    if (!r.found.length) { hint.textContent = "Aucun dossier trouvé automatiquement : allumez la console ou le NAS, ou collez le chemin ci-dessus."; return; }
    if (!roms.value) roms.value = r.found[0];
    hint.replaceChildren("Trouvé : ", ...r.found.map((p) => h("button", { class: "btn sm", style: { margin: "0 6px 6px 0" }, onclick: () => { roms.value = p; } }, p)));
  }).catch(() => { hint.textContent = ""; });
  const go = h("button", { class: "btn primary", onclick: (e) => withLoading(e.currentTarget, async () => {
    if (!roms.value.trim()) throw new Error("Indiquez le dossier de vos jeux");
    await api("/api/config", { config: { roms_path: roms.value, batocera_host: host.value.trim(), language: lang.value } });
    location.reload();
  }) }, icon("check"), "Commencer");
  return h("div", { class: "card", style: { maxWidth: "720px", margin: "40px auto" } },
    h("h3", {}, "Bienvenue dans Retrothèque"),
    h("p", { class: "help" }, "Indiquez où se trouvent vos jeux : le dossier « roms » de votre Batocera (partage réseau), d'un NAS ou d'un disque. Rien n'est modifié à cette étape."),
    h("div", { class: "form" },
      h("div", { class: "field w6" }, h("label", {}, "Dossier des ROMs"), roms, hint),
      h("div", { class: "field w3" }, h("label", {}, "Console Batocera ", h("small", {}, "facultatif")), host),
      h("div", { class: "field w3" }, h("label", {}, "Langue des textes"), lang)),
    h("p", { class: "help", style: { marginTop: "16px" } }, "Les comptes (ScreenScraper, EmuMovies, DeepL, RetroAchievements…) sont facultatifs et se renseignent ensuite dans les Réglages. Ils restent sur votre ordinateur, dans config.json."),
    go);
}

// ============================================================== système
async function loadSystem(refresh = false) {
  S.sys = await api(`/api/system/${encodeURIComponent(S.sid)}` + (refresh ? "?refresh=1" : ""));
}

async function renderSystem() {
  const main = $("#main");
  const sid = S.sid;
  if (!S.sys) {
    main.replaceChildren(h("div", { class: "page" }, h("div", { class: "skeleton", style: { height: "70px", width: "40%", marginBottom: "22px" } }),
      h("div", { class: "stats" }, Array.from({ length: 5 }, () => h("div", { class: "skeleton", style: { height: "84px" } }))),
      h("div", { class: "games-grid" }, Array.from({ length: 18 }, () => h("div", { class: "skeleton", style: { aspectRatio: "3/4" } })))));
    try { await loadSystem(); } catch (e) { fail(e); main.replaceChildren(h("div", { class: "page" }, h("div", { class: "empty-state" }, h("h3", {}, "Impossible d'ouvrir ce système"), h("p", {}, e.message)))); return; }
    if (S.sid !== sid) return;
  }
  const d = S.sys, st = d.stats, sys = d.system;
  const page = h("div", { class: "page fade-in" });
  page.append(h("div", { class: "hero" },
    h("div", {}, h("div", { class: "kicker" }, sysBadge(sys), h("span", { class: "kname" }, sys.name), [sys.manufacturer, sys.year, sys.hardware && { console: "Console", portable: "Portable", computer: "Ordinateur", arcade: "Arcade", port: "Port", pinball: "Flipper" }[sys.hardware]].filter(Boolean).join(" · ")),
      sysLogo(sys, true), h("h1", {}, sys.name), h("div", { class: "path" }, sys.dir)),
    h("div", { class: "hero-actions" },
      h("button", { class: "btn ghost", title: "Ne plus afficher ce système dans Retrothèque (réversible : filtre « Masqués » de la barre latérale)",
        onclick: () => toggleHiddenSystem(sys.id) }, icon("eye-off"), (S.config?.hidden_systems || []).includes(sys.id) ? "Réafficher" : "Masquer"),
      boxModeSwitch(),
      h("button", { class: "btn", title: "Relire le dossier", onclick: (e) => withLoading(e.currentTarget, async () => { await loadSystem(true); renderSystem(); }) }, icon("refresh"), "Actualiser"),
      st.hashable > st.hashed ? h("button", { class: "btn", title: "Calculer les empreintes CRC pour une identification exacte", onclick: () => startJob("hash") }, icon("finger"), "Identifier") : null,
      st.desc_foreign ? h("button", { class: "btn", title: "Traduire en français les descriptions rédigées dans une autre langue", onclick: () => translateSystem() }, icon("text"), `Traduire (${fmt(st.desc_foreign)})`) : null,
      h("button", { class: "btn", title: "Remplacer un visuel ou un champ (description, logo…) pour tous les jeux, depuis les sources de votre choix", onclick: () => bulkMediaDialog() }, icon("image"), "Remplacer en masse"),
      h("button", { class: "btn primary", onclick: () => scrapeVisible() }, icon("wand"), "Compléter automatiquement"))));

  // bandeaux
  if (d.gamelist.error) page.append(h("div", { class: "notice warn" }, h("div", { class: "grow" }, d.gamelist.error)));
  if (d.dat.available && !d.dat.downloaded) {
    page.append(h("div", { class: "notice" }, icon("download"), h("div", { class: "grow" }, h("b", {}, "Liste complète des jeux disponible. "), "Téléchargez-la pour identifier vos jeux et découvrir ceux qui vous manquent (base No-Intro / Redump de libretro)."),
      h("button", { class: "btn primary sm", onclick: () => startJob("dat") }, "Télécharger")));
  }
  const total = st.files;
  page.append(h("div", { class: "stats" },
    stat("Jeux", fmt(total), st.ghosts ? `+ ${st.ghosts} fantôme${st.ghosts > 1 ? "s" : ""}` : ""),
    stat("Dans la gamelist", pct(st.in_gamelist, total) + "%", `${fmt(st.in_gamelist)}`, pct(st.in_gamelist, total), () => setFilter("notin")),
    stat("Descriptions", pct(st.with_desc, total) + "%", `${fmt(st.with_desc)}`, pct(st.with_desc, total), () => setFilter("nodesc")),
    stat("Images", pct(st.with_image, total) + "%", `${fmt(st.with_image)}`, pct(st.with_image, total), () => setFilter("noimage")),
    stat("Vidéos", pct(st.with_video, total) + "%", `${fmt(st.with_video)}`, pct(st.with_video, total), () => setFilter("novideo")),
    d.dat.total_titles ? stat("Catalogue", pct(d.dat.owned_titles, d.dat.total_titles) + "%", `${fmt(d.dat.owned_titles)} / ${fmt(d.dat.total_titles)}`, pct(d.dat.owned_titles, d.dat.total_titles), () => go("manquants")) : null));

  const tabs = [["collection", "Collection", total], ["manquants", "Manquants", d.missing_count], ["nettoyage", "Nettoyage et rangement", null],
    ["identifier", "À identifier", null], ["incontournables", "Incontournables", null],
    ...(sys.arcade ? [["romset", "Romset", null]] : []), ...(sys.bezel_repo ? [["decors", "Décors", null]] : []), ["sauvegardes", "Sauvegardes", null]];
  page.append(h("div", { class: "tabs" }, tabs.map(([id, lbl, n]) =>
    h("button", { class: "tab" + (S.tab === id ? " on" : ""), onclick: () => go(id) }, lbl, n !== null && n !== undefined ? h("span", { class: "n" }, fmt(n)) : null))));
  const body = h("div", { id: "tabBody" });
  page.append(body);
  main.replaceChildren(page);
  if (S.tab === "manquants") renderMissing(body);
  else if (S.tab === "nettoyage") renderClean(body);
  else if (S.tab === "sauvegardes") renderBackups(body);
  else if (S.tab === "romset") renderRomset(body);
  else if (S.tab === "decors") renderBezels(body);
  else if (S.tab === "incontournables") renderTop(body);
  else if (S.tab === "identifier") renderIdentify(body);
  else renderCollection(body);
}
function go(tab) { location.hash = `#/s/${encodeURIComponent(S.sid)}${tab === "collection" ? "" : "/" + tab}`; }
function setFilter(f) { S.filter = f; if (S.tab !== "collection") go("collection"); else renderCollection($("#tabBody")); }

// Jaquettes 2D ou boîtes 3D : écrit dans la gamelist, donc Batocera affiche la même chose
function boxModeSwitch() {
  const games = S.sys.games.filter((g) => g.exists && g.in_gamelist);
  const on3d = games.filter((g) => g.media.boxart).length, avail = games.filter((g) => g.media.boxart || g.linkable?.boxart).length;
  if (!avail) return null;
  const mode = on3d * 2 >= games.length ? "3d" : "2d";
  const set = async (m, btn) => {
    if (m === mode && (m === "2d" ? !on3d : on3d === avail)) return;
    await withLoading(btn, async () => {
      const r = await api(`/api/system/${encodeURIComponent(S.sid)}/boxmode`, { mode: m });
      toast(m === "2d" ? "Jaquettes 2D affichées (boîtes 3D conservées dans le dossier)"
        : `Boîtes 3D affichées${r.missing ? ` — ${fmt(r.missing)} jeu(x) sans boîte 3D : « Remplacer en masse » → Boîte 3D` : ""}`, "ok", 6000);
      await loadSystem(true); renderSystem();
    });
  };
  return h("div", { class: "seg", title: "Couverture affichée ici et dans Batocera (modifie la gamelist ; aucun fichier supprimé)" },
    h("button", { class: mode === "2d" ? "on" : "", onclick: (e) => set("2d", e.currentTarget) }, "2D"),
    h("button", { class: mode === "3d" ? "on" : "", onclick: (e) => set("3d", e.currentTarget) }, "3D"));
}

async function toggleHiddenSystem(sid) {
  const cur = new Set(S.config?.hidden_systems || []);
  cur.has(sid) ? cur.delete(sid) : cur.add(sid);
  try {
    const r = await api("/api/config", { config: { hidden_systems: [...cur] } });
    S.config = r.config;
    toast(cur.has(sid) ? "Système masqué (filtre « Masqués » pour le retrouver)" : "Système réaffiché", "ok");
    renderSidebar();
    if (cur.has(sid)) location.hash = "#/"; else renderSystem();
  } catch (e) { fail(e); }
}

async function toggleFavorite(g, btn) {
  const nv = !g.favorite;
  try {
    const r = await api("/api/game/save", { system: S.sid, path: g.rel, fields: { favorite: nv } });
    g.favorite = r.favorite;
    btn?.classList.toggle("on", g.favorite);
    updateGameInList(r);
    toast(g.favorite ? "Ajouté aux favoris" : "Retiré des favoris", "ok", 1800);
  } catch (e) { fail(e); }
}

// ------------------------------------------------------------- collection
const FILTERS = [
  ["all", "Tous", () => true],
  ["todo", "À compléter", (g) => g.exists && (!g.in_gamelist || !g.desc.trim() || !(g.media.image || g.media.thumbnail))],
  ["nodesc", "Sans description", (g) => g.exists && !g.desc.trim()],
  ["noimage", "Sans image", (g) => g.exists && !(g.media.image || g.media.thumbnail)],
  ["novideo", "Sans vidéo", (g) => g.exists && !g.media.video],
  ["notin", "Hors gamelist", (g) => g.exists && !g.in_gamelist],
  ["unknown", "Non identifiés", (g) => g.exists && !g.dat],
  ["broken", "Médias cassés", (g) => g.broken.length > 0],
  ["ghost", "Jeux introuvables", (g) => !g.exists],
  ["foreign", "À traduire", (g) => g.exists && g.desc_lang && g.desc_lang !== (S.config?.language || "fr")],
  ["secondary", "Variantes secondaires", (g) => g.exists && g.primary === false],
  ["junk", "Hacks, bêtas…", (g) => g.exists && (g.flags || []).some((f) => JUNK.has(f))],
  ["hidden", "Masqués", (g) => g.hidden],
  ["ra", "Avec succès", (g) => !!g.ra],
  ["fav", "Favoris", (g) => g.favorite],
];
const JUNK = new Set(["hack", "beta", "proto", "demo", "pirate", "bad", "trainer"]);
const FLAG_LABELS = { hack: "Hack", beta: "Bêta", proto: "Proto", demo: "Démo", pirate: "Pirate", bad: "Mauvais dump", trainer: "Trainer", unl: "Sans licence", bios: "BIOS", program: "Programme", aftermarket: "Homebrew", translation: "Traduction", copie: "Copie" };
const LANG_LABELS = { fr: "français", en: "anglais", es: "espagnol", de: "allemand", it: "italien" };
// Détection de langue (même méthode que le serveur)
const STOP = {
  fr: "le la les des du un une et est dans pour vous votre sur avec qui que au aux ce cette son sa ses il elle se en par jeu être",
  en: "the and of to in is you your with for on this that game as are it from by an be his their can player players while",
  es: "el los las del y es una con por para juego que su", de: "der die das und ist mit ein eine sie spiel auf den zu",
  it: "il di che gioco per una con sono della nel gli",
};
const STOPSETS = Object.fromEntries(Object.entries(STOP).map(([k, v]) => [k, new Set(v.split(" "))]));
function guessLang(t) {
  const w = (t || "").toLowerCase().match(/[a-zàâäéèêëïîôöùûüçñß']+/g) || [];
  if (w.length < 6) return "";
  let best = "", bs = 0;
  for (const [l, set] of Object.entries(STOPSETS)) { const n = w.filter((x) => set.has(x)).length; if (n > bs) { bs = n; best = l; } }
  return bs >= 2 ? best : "";
}

function filtered() {
  const f = FILTERS.find((x) => x[0] === S.filter) || FILTERS[0];
  const q = S.search.toLowerCase();
  // Regroupement : une seule carte par jeu (la version principale), sauf si on cherche les variantes
  const grouped = S.groupVariants && !["secondary", "junk", "hidden", "ghost"].includes(S.filter) && !q;
  let list = S.sys.games.filter((g) => f[2](g) && (!grouped || g.primary !== false) && (!q || g.name.toLowerCase().includes(q) || g.file.toLowerCase().includes(q) || (g.developer || "").toLowerCase().includes(q) || (g.genre || "").toLowerCase().includes(q)));
  const k = S.sort, dir = S.sortDir;
  const key = { name: (g) => dispName(g).toLowerCase(), file: (g) => g.file.toLowerCase(), year: (g) => g.releasedate || "9", size: (g) => g.size, genre: (g) => (g.genre || "~").toLowerCase() }[k];
  list.sort((a, b) => { const x = key(a), y = key(b); return (x < y ? -1 : x > y ? 1 : 0) * dir; });
  return list;
}

function renderCollection(body) {
  const d = S.sys;
  const counts = Object.fromEntries(FILTERS.map(([id, , fn]) => [id, d.games.filter(fn).length]));
  if (!d.dat.downloaded) delete counts.unknown;
  if (S.filter !== "all" && !counts[S.filter]) S.filter = "all";  // filtre vidé (ex. dernier jeu masqué réaffiché)
  const tb = h("div", { class: "toolbar" },
    h("div", { class: "search-box" }, icon("search"), h("input", { class: "input", type: "search", placeholder: "Nom, fichier, genre…", value: S.search, oninput: debounce((e) => { S.search = e.target.value; drawGames(); }, 120) })),
    h("div", { class: "filters" }, FILTERS.filter(([id]) => id === "all" || counts[id]).map(([id, lbl]) =>
      h("button", { class: "chip" + (S.filter === id ? " on" : ""), onclick: () => { S.filter = id; renderCollection(body); } }, lbl, h("span", { class: "n" }, fmt(counts[id]))))),
    h("div", { class: "grow" }),
    h("button", { class: "chip" + (S.groupVariants ? " on" : ""), title: "Une seule carte par jeu : la meilleure version selon vos régions préférées, les autres sont regroupées derrière",
      onclick: () => { S.groupVariants = !S.groupVariants; localStorage.setItem("rt.group", S.groupVariants ? "1" : ""); renderCollection(body); } },
      icon("copy"), "Regrouper les variantes", d.stats.secondary ? h("span", { class: "n" }, `−${fmt(d.stats.secondary)}`) : null),
    h("select", { class: "input", style: { width: "150px" }, onchange: (e) => { S.sort = e.target.value; drawGames(); } },
      [["name", "Tri : nom"], ["file", "Tri : fichier"], ["year", "Tri : année"], ["genre", "Tri : genre"], ["size", "Tri : taille"]].map(([v, l]) => h("option", { value: v, selected: S.sort === v }, l))),
    h("div", { class: "seg" },
      h("button", { class: S.view === "grid" ? "on" : "", title: "Grille", onclick: () => { S.view = "grid"; localStorage.setItem("rt.view", "grid"); renderCollection(body); } }, icon("grid")),
      h("button", { class: S.view === "list" ? "on" : "", title: "Liste", onclick: () => { S.view = "list"; localStorage.setItem("rt.view", "list"); renderCollection(body); } }, icon("list"))));
  const selBar = h("div", { id: "selBar" });
  const wrap = h("div", { id: "gamesWrap" });
  body.replaceChildren(tb, selBar, wrap);
  drawGames();
}

function drawSelBar() {
  const bar = $("#selBar");
  if (!bar) return;
  if (!S.sel.size) { bar.replaceChildren(); return; }
  bar.replaceChildren(h("div", { class: "notice" },
    h("div", { class: "grow" }, h("b", {}, plural(S.sel.size, "jeu sélectionné", "jeux sélectionnés"))),
    h("button", { class: "btn sm", onclick: () => { filtered().forEach((g) => S.sel.add(g.rel)); drawGames(); } }, "Tout sélectionner"),
    h("button", { class: "btn sm ghost", onclick: () => { S.sel.clear(); drawGames(); } }, "Désélectionner"),
    h("button", { class: "btn sm danger", onclick: () => deleteGames([...S.sel]) }, icon("trash"), "Supprimer"),
    h("button", { class: "btn sm primary", onclick: () => startJob("autoscrape", { paths: [...S.sel] }) }, icon("wand"), "Compléter la sélection")));
}

let gamesObserver = null;
function drawGames() {
  const wrap = $("#gamesWrap");
  if (!wrap) return;
  drawSelBar();
  const list = filtered();
  S.visible = list;
  if (gamesObserver) gamesObserver.disconnect();
  if (!list.length) {
    wrap.replaceChildren(h("div", { class: "empty-state" }, h("div", { class: "big" }, icon("check")), h("h3", {}, S.filter === "all" && !S.search ? "Aucun jeu dans ce dossier" : "Rien à afficher"),
      h("p", {}, S.filter === "all" && !S.search ? "Déposez des jeux dans le dossier puis actualisez." : "Aucun jeu ne correspond à ce filtre.")));
    return;
  }
  const CHUNK = 160;
  let shown = 0;
  let container;
  if (S.view === "list") {
    container = h("tbody");
    const th = (k, l) => h("th", { onclick: () => { S.sortDir = S.sort === k ? -S.sortDir : 1; S.sort = k; drawGames(); } }, l, S.sort === k ? (S.sortDir > 0 ? " ↑" : " ↓") : "");
    wrap.replaceChildren(h("table", { class: "games-table" + (S.sel.size ? " selecting" : "") },
      h("thead", {}, h("tr", {}, h("th", { style: { width: "34px" } }), h("th", { style: { width: "34px" } }), h("th", { style: { width: "50px" } }), th("name", "Nom"), th("file", "Fichier"), th("year", "Année"), th("genre", "Genre"), h("th", {}, "Contenu"))), container));
  } else {
    container = h("div", { class: "games-grid" + (S.sel.size ? " selecting" : "") });
    wrap.replaceChildren(container);
  }
  const sentinel = h("div", { class: "more-sentinel" });
  wrap.append(sentinel);
  const more = () => {
    const frag = document.createDocumentFragment();
    for (const g of list.slice(shown, shown + CHUNK)) frag.append(S.view === "list" ? gameRow(g) : gameCard(g));
    shown += CHUNK;
    container.append(frag);
    if (shown >= list.length) { gamesObserver?.disconnect(); sentinel.remove(); }
  };
  more();
  gamesObserver = new IntersectionObserver((ents) => { if (ents.some((e) => e.isIntersecting)) more(); }, { root: $("#main"), rootMargin: "800px" });
  gamesObserver.observe(sentinel);
}

// Nom affiché : celui de la gamelist, sinon le nom de référence (DAT) sans ses balises, sinon le fichier
const dispName = (g) => g.name || (g.dat ? g.dat.name.replace(/\s*[\(\[].*$/, "") : g.stem);

// Même ordre que Batocera : la boîte 3D, si elle existe, passe avant la jaquette 2D
function coverOf(g) { return g.media.boxart || g.media.thumbnail || g.media.image || g.media.titleshot || g.media.marquee || null; }

function imgEl(src, cls = "") {
  if (!src) return null;
  const im = h("img", { loading: "lazy", decoding: "async", src, class: cls, alt: "" });
  im.onload = () => im.classList.add("ok");
  im.onerror = () => im.remove();
  return im;
}

function toggleSel(g, el) {
  if (S.sel.has(g.rel)) S.sel.delete(g.rel); else S.sel.add(g.rel);
  el.classList.toggle("selected", S.sel.has(g.rel));
  $(".checkbox", el)?.classList.toggle("on", S.sel.has(g.rel));
  $(".games-grid, .games-table")?.classList.toggle("selecting", S.sel.size > 0);
  drawSelBar();
}

function gameCard(g) {
  const cov = coverOf(g);
  const junk = (g.flags || []).filter((f) => JUNK.has(f) || f === "copie");
  const status = !g.exists ? h("span", { class: "badge bad", title: "La gamelist décrit ce jeu, mais son fichier n'est plus dans le dossier" }, "Jeu introuvable") : !g.in_gamelist ? h("span", { class: "badge warn" }, "Hors liste")
    : g.broken.length ? h("span", { class: "badge bad" }, "Média cassé") : junk.length ? h("span", { class: "badge warn" }, FLAG_LABELS[junk[0]])
    : g.hidden ? h("span", { class: "badge" }, "Masqué") : S.groupVariants && g.variants > 1 && g.primary ? h("span", { class: "badge acc", title: "Autres versions regroupées" }, `+${g.variants - 1}`) : null;
  const cb = h("div", { class: "checkbox sel" + (S.sel.has(g.rel) ? " on" : ""), onclick: (e) => { e.stopPropagation(); toggleSel(g, card); } }, icon("check"));
  const card = h("div", { class: "game-card" + (S.sel.has(g.rel) ? " selected" : ""), onclick: (e) => (e.ctrlKey || e.shiftKey ? toggleSel(g, card) : openGame(g.rel)) },
    h("div", { class: "cover" },
      cov ? null : h("div", { class: "ph" }, dispName(g)),
      imgEl(mediaUrl(S.sid, cov), cov && cov === g.media.image ? "" : ""),
      h("div", { class: "flags" }, cb, status),
      (() => { const b = h("button", { class: "fav" + (g.favorite ? " on" : ""), title: "Favori (affiché dans les favoris de Batocera)" }, icon("heart")); b.onclick = (e) => { e.stopPropagation(); toggleFavorite(g, b); }; return g.exists ? b : null; })(),
      g.ra ? h("span", { class: "badge", style: { position: "absolute", bottom: "8px", left: "40px", background: "rgba(10,12,17,.72)", color: "#fcd34d" }, title: `${g.ra.achievements} succès RetroAchievements${g.ra.awarded !== undefined ? ` — ${g.ra.awarded} obtenu(s)` : ""}` }, "🏆 " + (g.ra.awarded !== undefined ? `${g.ra.awarded}/${g.ra.achievements}` : g.ra.achievements)) : null,
      h("div", { class: "dots", title: "Description · Image · Vidéo" }, h("i", { class: g.desc.trim() ? "on" : "" }), h("i", { class: g.media.image || g.media.thumbnail ? "on" : "" }), h("i", { class: g.media.video ? "on" : "" }))),
    h("div", { class: "title" }, dispName(g)),
    h("div", { class: "sub" }, [year(g.releasedate), g.board || g.genre].filter(Boolean).join(" · ") || g.file));
  return card;
}

function gameRow(g) {
  const cov = g.media.boxart || g.media.thumbnail || g.media.image;
  const ok = (b) => (b ? "on" : "");
  const tr = h("tr", { class: "row" + (S.sel.has(g.rel) ? " selected" : ""), onclick: (e) => (e.ctrlKey || e.shiftKey ? toggleSel(g, tr) : openGame(g.rel)) },
    h("td", {}, h("div", { class: "checkbox" + (S.sel.has(g.rel) ? " on" : ""), onclick: (e) => { e.stopPropagation(); toggleSel(g, tr); } }, icon("check"))),
    h("td", {}, (() => { const b = h("button", { class: "btn ghost sm icon", style: { color: g.favorite ? "#ff5d7a" : "var(--muted)" }, title: "Favori" }, icon("heart")); if (g.favorite) b.firstChild.style.fill = "currentColor"; b.onclick = (e) => { e.stopPropagation(); toggleFavorite(g, null).then(() => drawGames()); }; return b; })()),
    h("td", {}, h("div", { class: "thumb" }, imgEl(mediaUrl(S.sid, cov)))),
    h("td", {}, h("div", { class: "nm" }, g.name || h("span", { class: "muted" }, dispName(g))),
      !g.exists ? h("span", { class: "badge bad" }, "Fichier absent") : !g.in_gamelist ? h("span", { class: "badge warn" }, "Hors gamelist") : null),
    h("td", {}, h("div", { class: "fl", title: g.rel }, g.file)),
    h("td", {}, year(g.releasedate)),
    h("td", { class: "muted" }, g.genre || ""),
    h("td", {}, h("div", { class: "ind" },
      h("span", { class: ok(g.desc.trim()), title: "Description" }, icon("text")),
      h("span", { class: ok(g.media.image || g.media.thumbnail), title: "Image" }, icon("image")),
      h("span", { class: ok(g.media.video), title: "Vidéo" }, icon("video")),
      g.dat ? h("span", { class: "on", title: `Identifié (${g.dat.how}) : ${g.dat.name}` }, icon("finger")) : h("span", { title: "Non identifié" }, icon("finger")),
      g.broken.length ? h("span", { class: "bad", title: "Médias cassés : " + g.broken.join(", ") }, icon("link")) : null)));
  return tr;
}

async function scrapeVisible() {
  const list = S.tab === "collection" && S.visible ? S.visible.filter((g) => g.exists) : S.sys.games.filter((g) => g.exists);
  const todo = list.filter((g) => !g.in_gamelist || !g.desc.trim() || !(g.media.image || g.media.thumbnail));
  const ready = (S.state?.scrapers || []).filter((s) => s.enabled && s.ready).map((s) => s.label);
  if (!ready.length) { toast("Aucune source configurée : activez-en une dans les réglages.", "warn"); return; }
  const target = todo.length ? todo : list;
  const ok = await confirmBox("Compléter automatiquement",
    `${plural(target.length, "jeu")} ${todo.length ? "incomplets" : ""} seront enrichis avec <b>${esc(ready.join(", "))}</b>, en suivant vos priorités.<br><br>` +
    `Seuls les champs et médias <b>vides</b> sont remplis${S.config?.overwrite_text ? " (remplacement du texte activé)" : ""}. La gamelist est sauvegardée avant chaque écriture.`, "Lancer");
  if (ok) startJob("autoscrape", { paths: target.map((g) => g.rel) });
}

// ------------------------------------------------------------- visuels en lot
function bulkMediaDialog() {
  const m = $("#modal");
  const arcade = !!S.sys.system.arcade;
  const opt = { tag: "thumbnail", overwrite: true, clear3d: true, translate: false, order: ["launchbox", "arcadedb", "libretro"] };
  const ready = new Set((S.state?.scrapers || []).filter((s) => s.ready).map((s) => s.id));
  const ALL = [["launchbox", "LaunchBox"], ["screenscraper", "ScreenScraper"], ["libretro", "Libretro"], ...(arcade ? [["arcadedb", "ArcadeDB"]] : []),
    ["wikipedia", "Wikipédia"], ["thegamesdb", "TheGamesDB"], ["igdb", "IGDB"]].filter(([id]) => ready.has(id));
  const NO_TEXT = new Set(["libretro"]), NO_MEDIA = new Set(["wikipedia"]);
  const tags = S.state.media_types.filter((t) => !["manual", "magazine", "video"].includes(t.tag));
  const isText = () => S.state.text_fields.includes(opt.tag);
  const close = () => { m.hidden = true; m.replaceChildren(); };
  const n = S.sys.games.filter((g) => g.exists && g.in_gamelist).length;
  const cb = (on, label, fn) => { const c = h("div", { class: "checkbox" + (on ? " on" : "") }, icon("check")); return h("label", { class: "check", onclick: () => { fn(); c.classList.toggle("on"); } }, c, label); };
  const sel = h("select", { class: "input" },
    h("optgroup", { label: "Visuels" }, tags.map((t) => h("option", { value: t.tag, selected: t.tag === opt.tag }, t.label + (t.tag === "thumbnail" ? (arcade ? " 2D (flyer)" : " 2D (boîte de face)") : "")))),
    h("optgroup", { label: "Textes" }, S.state.text_fields.filter((f) => !["family", "region", "lang"].includes(f)).map((f) => h("option", { value: f }, FIELD_LABELS[f] || f))));
  const srcBox = h("div", { class: "check-grid" }), extra = h("div", {});
  const draw = () => {
    const usable = ALL.filter(([id]) => (isText() ? !NO_TEXT.has(id) : !NO_MEDIA.has(id)));
    opt.order = opt.order.filter((id) => usable.some(([u]) => u === id));
    srcBox.replaceChildren(...usable.map(([id, l]) => {
      const pos = opt.order.indexOf(id);
      return cb(pos >= 0, h("span", {}, l, pos >= 0 ? h("span", { class: "muted" }, `  n° ${pos + 1}`) : ""), () => {
        const i = opt.order.indexOf(id);
        if (i >= 0) opt.order.splice(i, 1); else opt.order.push(id);
        draw();
      });
    }));
    extra.replaceChildren(
      cb(opt.overwrite, isText() ? "Remplacer le texte déjà présent" : "Remplacer les visuels déjà présents", () => { opt.overwrite = !opt.overwrite; }),
      !isText() && opt.tag !== "boxart" ? cb(opt.clear3d, "Ne plus utiliser les boîtes 3D (retire la balise « Boîte 3D », fichiers conservés)", () => { opt.clear3d = !opt.clear3d; }) : "",
      opt.tag === "desc" ? cb(opt.translate, "Traduire en français les descriptions dans une autre langue (DeepL)", () => { opt.translate = !opt.translate; }) : "");
  };
  sel.onchange = () => {
    const wasText = isText(); opt.tag = sel.value;
    if (isText() !== wasText) opt.order = isText() ? (opt.tag === "desc" ? ["screenscraper", "wikipedia", "launchbox"] : ["screenscraper", "launchbox"]) : ["launchbox", "arcadedb", "libretro"];
    draw();
  };
  draw();
  m.replaceChildren(h("div", { class: "modal-box", style: { width: "min(620px, 94vw)" } },
    h("h3", {}, "Remplacer un visuel ou un champ pour tout le système"),
    h("p", {}, `Pour les ${fmt(n)} jeux de ${esc(S.sys.system.name)}, prend le visuel ou le texte choisi dans les sources cochées, dans l'ordre de leur numéro (cliquez pour changer l'ordre). ` +
      (arcade ? "En arcade, la jaquette 2D est la flyer d'origine du jeu. " : "") + "La gamelist est sauvegardée avant chaque écriture."),
    h("div", { class: "field", style: { marginBottom: "12px" } }, h("label", {}, "Visuel ou champ"), sel),
    h("div", { class: "field", style: { marginBottom: "12px" } }, h("label", {}, "Sources (par ordre de priorité)"), srcBox),
    extra,
    h("div", { class: "acts", style: { marginTop: "16px" } },
      h("button", { class: "btn ghost", onclick: close }, "Annuler"),
      h("button", { class: "btn primary", onclick: () => {
        if (!opt.order.length) return toast("Cochez au moins une source", "warn");
        close();
        startJob("media_refresh", { tag: opt.tag, sources: [...opt.order], overwrite: opt.overwrite,
          clear_tags: !isText() && opt.tag !== "boxart" && opt.clear3d ? ["boxart"] : [], translate: opt.tag === "desc" && opt.translate });
      } }, icon("download"), "Lancer"))));
  m.hidden = false;
  m.onclick = (e) => { if (e.target === m) close(); };
}

// ------------------------------------------------------------- suppression de jeux
async function deleteGames(rels) {
  const games = rels.map((r) => S.sys.games.find((g) => g.rel === r)).filter(Boolean);
  if (!games.length) return;
  const where = S.state?.trash_mode === "nas" ? "dans la corbeille du NAS (restauration possible depuis File Station)" : "dans la corbeille de Retrothèque (restauration possible depuis Réglages)";
  const list = games.slice(0, 8).map((g) => `• ${esc(dispName(g))} <span class="mono">${esc(g.file)}</span>`).join("<br>") + (games.length > 8 ? `<br>… et ${games.length - 8} autres` : "");
  const ok = await confirmBox(games.length > 1 ? `Supprimer ${games.length} jeux ?` : "Supprimer ce jeu ?",
    `${list}<br><br>Le fichier du jeu, ses médias, son décor et son entrée de gamelist partent ${where}.`, "Supprimer", true);
  if (!ok) return;
  try {
    const r = await api("/api/game/delete", { system: S.sid, paths: games.map((g) => g.rel) });
    const rep = r.report;
    toast(`${plural(rep.jeux || 0, "jeu supprimé", "jeux supprimés")} (${rep.fichiers || 0} fichier(s), ${rep.médias || 0} média(s))`, "ok");
    S.sel.clear();
    closeDrawer(true);
    await loadSystem(true);
    loadSystems();
    renderSystem();
  } catch (e) { fail(e); }
}

// ------------------------------------------------------------- décors (The Bezel Project)
async function renderBezels(body) {
  body.replaceChildren(h("div", { class: "skeleton", style: { height: "200px" } }));
  let d;
  try { d = await api(`/api/bezels/${encodeURIComponent(S.sid)}`); } catch (e) { return fail(e); }
  const games = S.sys.games.filter((g) => g.exists);
  body.replaceChildren(
    h("div", { class: "notice" }, icon("image"), h("div", { class: "grow" },
      "Les décors (bezels) habillent les côtés de l'écran pendant le jeu. Retrothèque télécharge ceux de ", h("b", {}, "The Bezel Project"),
      " pour vos jeux et les nomme exactement comme vos fichiers, même quand leur nom diffère de la base No-Intro. ",
      h("b", {}, "Dans Batocera : "), "Paramètres des jeux → Décoration → « thebezelproject ».")),
    h("div", { class: "stats" },
      stat("Jeux avec décor", pct(d.installed, d.games) + "%", `${fmt(d.installed)} / ${fmt(d.games)}`, pct(d.installed, d.games)),
      d.available !== undefined ? stat("Disponibles à installer", fmt(d.available)) : null,
      stat("Décors sans jeu", fmt(d.orphans)),
      stat("Décor du système", d.system_bezel ? "Oui" : "Non")),
    d.error ? h("div", { class: "notice warn" }, d.error) : null,
    h("div", { class: "toolbar" },
      h("span", { class: "muted mono" }, d.dir || ""), h("div", { class: "grow" }),
      d.orphans ? h("button", { class: "btn", onclick: async (e) => {
        if (!(await confirmBox("Retirer les décors sans jeu ?", `${fmt(d.orphans)} décors ne correspondent à aucun de vos fichiers (ex. ${esc(d.orphan_samples.slice(0, 3).join(", "))}).`, "Retirer", true))) return;
        await withLoading(e.currentTarget, async () => { const r = await api(`/api/bezels/${encodeURIComponent(S.sid)}/clean`, {}); toast(`${r.removed} décors retirés`, "ok"); renderBezels(body); });
      } }, icon("trash"), "Retirer les décors sans jeu") : null,
      d.repo ? h("button", { class: "btn", title: "Retélécharger tous les décors", onclick: () => startJob("bezels", { overwrite: true }) }, icon("refresh"), "Tout mettre à jour") : null,
      d.repo ? h("button", { class: "btn primary", disabled: !d.available, onclick: () => startJob("bezels") }, icon("download"), d.available ? `Installer ${fmt(d.available)} décors` : "Tout est installé") : null),
    h("div", { class: "games-grid", style: { "--card-w": "240px", marginTop: "10px" } },
      games.slice(0, 24).map((g) => h("div", { class: "game-card", onclick: () => openGame(g.rel) },
        h("div", { class: "cover", style: { aspectRatio: "16/9" } }, h("div", { class: "ph" }, dispName(g)), imgEl(`/deco/${encodeURIComponent(S.sid)}/${encodeURIComponent(g.stem)}.png`)),
        h("div", { class: "title" }, dispName(g))))));
}

// ------------------------------------------------------------- manquants
async function renderMissing(body) {
  body.replaceChildren(h("div", { class: "skeleton", style: { height: "300px" } }));
  if (!S.sys.dat.available) {
    body.replaceChildren(h("div", { class: "empty-state" }, h("div", { class: "big" }, icon("file")), h("h3", {}, "Pas de liste de référence pour ce système"),
      h("p", {}, "Ni Libretro, ni MAME, ni Batocera ne publient de liste pour ce système (jeux Windows, flippers, portages…).")));
    return;
  }
  if (!S.sys.dat.downloaded) {
    body.replaceChildren(h("div", { class: "empty-state" }, h("div", { class: "big" }, icon("download")), h("h3", {}, "Liste complète non téléchargée"),
      h("p", {}, "Quelques secondes suffisent : la liste est ensuite conservée en cache."), h("button", { class: "btn primary", onclick: () => startJob("dat") }, "Télécharger la liste")));
    return;
  }
  try { if (!S.missing) S.missing = await api(`/api/system/${encodeURIComponent(S.sid)}/missing`); } catch (e) { fail(e); return; }
  const items = S.missing.items;
  const order = S.config?.regions || ["fr", "eu", "wor", "us", "jp"];
  const regs = [...new Set(items.flatMap((i) => i.regions))].sort((a, b) => (order.indexOf(a) + 1 || 99) - (order.indexOf(b) + 1 || 99));
  const F = S.missFilter;
  const draw = () => {
    const q = F.q.toLowerCase();
    const list = items.filter((i) => (!q || i.title.toLowerCase().includes(q) || (i.publisher || "").toLowerCase().includes(q)) && (!F.regions.size || i.regions.some((r) => F.regions.has(r))));
    $("#missCount").textContent = `${fmt(list.length)} titre${list.length > 1 ? "s" : ""}`;
    const grid = $("#missGrid");
    grid.replaceChildren(...list.slice(0, 600).map((i) => h("div", { class: "miss", title: [i.name, ...i.others].join("\n") },
      h("div", { style: { minWidth: 0 } }, h("div", { class: "t" }, i.title), h("div", { class: "s" }, [i.year, i.publisher, i.variants > 1 ? `${i.variants} variantes` : null].filter(Boolean).join(" · ") || i.name)),
      h("div", { class: "r" }, i.regions.slice(0, 4).map((r) => h("span", { class: "badge" }, REGION_LABELS[r] || r))))));
    if (list.length > 600) grid.append(h("div", { class: "muted", style: { padding: "10px" } }, `… et ${fmt(list.length - 600)} autres (affinez la recherche ou exportez la liste).`));
    S.missList = list;
  };
  const d = S.sys.dat;
  body.replaceChildren(
    h("div", { class: "notice" }, h("div", { class: "grow" }, `Vous possédez ${fmt(d.owned_titles)} des ${fmt(d.total_titles)} titres du catalogue (${pct(d.owned_titles, d.total_titles)} %). `,
      h("span", { class: "muted" }, "Variantes régionales regroupées ; bêtas, prototypes, démos, hacks et BIOS masqués (modifiable dans les réglages).")),
      h("button", { class: "btn sm", title: "Retélécharger la liste", onclick: () => startJob("dat", { force: true }) }, icon("refresh"), "Mettre à jour")),
    h("div", { class: "toolbar" },
      h("div", { class: "search-box" }, icon("search"), h("input", { class: "input", type: "search", placeholder: "Titre, éditeur…", value: F.q, oninput: debounce((e) => { F.q = e.target.value; draw(); }, 120) })),
      h("div", { class: "filters" }, regs.map((r) => h("button", { class: "chip" + (F.regions.has(r) ? " on" : ""), onclick: (e) => { F.regions.has(r) ? F.regions.delete(r) : F.regions.add(r); e.currentTarget.classList.toggle("on"); draw(); } }, REGION_LABELS[r] || r))),
      h("div", { class: "grow" }), h("span", { id: "missCount", class: "muted" }),
      h("button", { class: "btn sm", onclick: () => exportMissing() }, icon("download"), "Exporter (CSV)")),
    h("div", { id: "missGrid", class: "miss-list" }));
  draw();
}

function exportMissing() {
  const rows = [["Titre", "Nom de référence", "Régions", "Année", "Éditeur", "Variantes"], ...(S.missList || []).map((i) => [i.title, i.name, i.regions.join(" "), i.year || "", i.publisher || "", i.variants])];
  const csv = "﻿" + rows.map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(";")).join("\r\n");
  const a = h("a", { href: URL.createObjectURL(new Blob([csv], { type: "text/csv" })), download: `manquants-${S.sid}.csv` });
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
}

// ------------------------------------------------------------- nettoyage
async function renderClean(body) {
  body.replaceChildren(h("div", { class: "muted", style: { padding: "20px 0" } }, "Analyse du dossier…"), h("div", { class: "skeleton", style: { height: "260px" } }));
  let an;
  try { an = await api(`/api/clean/${encodeURIComponent(S.sid)}`); } catch (e) { fail(e); return; }
  const chosen = new Set(an.categories.filter((c) => c.default).map((c) => c.id));
  const btn = h("button", { class: "btn primary" }, icon("broom"), "Appliquer la sélection");
  const refreshBtn = () => { btn.disabled = !chosen.size; };
  const GROUPS = { gamelist: "Gamelist", rangement: "Rangement des médias", variantes: "Variantes, doublons et jeux indésirables", fichiers: "Fichiers inutiles" };
  let lastGroup = null;
  const list = h("div", { class: "clean-list" }, an.categories.flatMap((c) => {
    const title = c.group !== lastGroup && GROUPS[c.group] ? h("div", { class: "section-title", style: { margin: "14px 0 2px" } }, GROUPS[c.group]) : null;
    lastGroup = c.group;
    return [title, cleanItem(c)];
  }));
  function cleanItem(c) {
    const cb = h("div", { class: "checkbox" + (chosen.has(c.id) ? " on" : ""), style: { marginTop: "3px" } }, icon("check"));
    const item = h("div", { class: "clean-item" + (c.count ? "" : " zero") },
      cb,
      h("div", {}, h("h4", {}, c.label, c.danger ? h("span", { class: "badge warn" }, "déplace des fichiers") : null), h("p", {}, c.description),
        h("div", { class: "muted", style: { fontSize: "12px", marginTop: "6px" } }, "Action : " + c.action)),
      h("div", { class: "count" }, fmt(c.count)),
      c.samples.length ? h("details", {}, h("summary", {}, c.count > c.samples.length ? `Aperçu (${c.samples.length} sur ${fmt(c.count)})` : "Voir le détail"), h("ul", {}, c.samples.map((s) => h("li", {}, s)))) : null);
    if (c.count || c.id === "sort") {
      cb.onclick = () => { chosen.has(c.id) ? chosen.delete(c.id) : chosen.add(c.id); cb.classList.toggle("on"); refreshBtn(); };
    } else cb.style.visibility = "hidden";
    return item;
  }
  btn.onclick = async () => {
    const labels = an.categories.filter((c) => chosen.has(c.id)).map((c) => `• ${c.label}${c.count && c.id !== "sort" ? ` (${fmt(c.count)})` : ""}`);
    const ok = await confirmBox("Nettoyer le dossier", labels.join("<br>") + `<br><br>La gamelist est sauvegardée avant l'écriture. Les fichiers déplacés vont dans la corbeille de Retrothèque :<br><span class="mono">${esc(S.state?.trash || "")}</span>`, "Nettoyer", an.categories.some((c) => chosen.has(c.id) && c.danger));
    if (!ok) return;
    await withLoading(btn, async () => {
      const r = await api(`/api/clean/${encodeURIComponent(S.sid)}/apply`, { ids: [...chosen] });
      const parts = Object.entries(r.report).map(([k, v]) => `${k} : ${fmt(v)}`);
      toast(parts.length ? parts.join(" · ") : "Rien à faire", "ok", 7000);
      S.missing = null;
      await loadSystem(true);
      loadSystems();
      renderSystem();
    });
  };
  refreshBtn();
  body.replaceChildren(h("div", { class: "toolbar" }, h("div", { class: "muted grow" }, "Cochez les opérations à effectuer. Tout est présenté avant d'être appliqué."), btn), list);
}

// ------------------------------------------------------------- romset arcade
const RS_STATUS = {
  "ok": ["Correct", "ok"], "incomplet": ["Incomplet", "bad"], "mauvaise version": ["Mauvaise version", "bad"],
  "copie": ["Copie « (1) »", "warn"], "inconnu": ["Inconnu de cette version", "warn"], "dépendance manquante": ["Parent/BIOS absent", "warn"],
  "sous-dossier": ["Dans un sous-dossier", "warn"], "illisible": ["ZIP endommagé", "bad"],
};
async function renderRomset(body) {
  let d;
  try { d = await api(`/api/romset/${encodeURIComponent(S.sid)}`); } catch (e) { return fail(e); }
  S.romset = d;
  const r = d.result;
  const datBox = h("div", { class: "card", style: { marginBottom: "16px" } });
  const pathIn = h("input", { class: "input", style: { flex: 1 }, placeholder: "Chemin d'un DAT (Logiqx XML, clrmamepro ou sortie de mame -listxml)", value: d.dat.auto ? "" : d.dat.path || "" });
  datBox.append(h("h3", {}, "Référentiel du romset"),
    d.dat.path ? h("p", { class: "help" }, h("b", {}, d.dat.title), d.dat.version ? ` — version ${d.dat.version}` : "", ` — ${fmt(d.dat.sets)} sets`, h("br"),
      h("span", { class: "mono" }, d.dat.path), d.dat.auto ? h("span", { class: "badge ok", style: { marginLeft: "8px" } }, "fourni par Batocera") : null)
      : h("p", { class: "help" }, S.sid === "mame"
        ? "Indiquez le DAT de la version de MAME de votre Batocera (v43 : MAME 0.285). Il se génère avec « mame.exe -listxml > mame0285.xml » (MAME 0.285 pour Windows, mamedev.org) ou se télécharge sur progettosnaps.net (DAT « MAME 0.285 », à décompresser)."
        : "Aucun DAT trouvé pour ce système. Indiquez le DAT correspondant à l'émulateur utilisé par Batocera."),
    h("div", { style: { display: "flex", gap: "8px" } }, pathIn,
      h("button", { class: "btn", onclick: (e) => withLoading(e.currentTarget, async () => { await api(`/api/romset/${encodeURIComponent(S.sid)}/dat`, { path: pathIn.value }); toast("Référentiel enregistré", "ok"); renderRomset(body); }) }, "Utiliser ce DAT"),
      !d.dat.auto && d.dat.path ? h("button", { class: "btn ghost", onclick: (e) => withLoading(e.currentTarget, async () => { await api(`/api/romset/${encodeURIComponent(S.sid)}/dat`, { path: "" }); renderRomset(body); }) }, "Revenir au DAT par défaut") : null));
  const fmtSel = h("select", { class: "input", style: { width: "auto" } }, Object.entries(d.formats).map(([k, l]) => h("option", { value: k, selected: d.format === k }, l)));
  fmtSel.onchange = async () => { await api("/api/config", { config: { romset_format: fmtSel.value } }); S.config.romset_format = fmtSel.value; toast("Format enregistré : relancez la vérification", "ok"); };
  const verifyBtn = h("button", { class: "btn primary", disabled: !d.dat.path, onclick: () => startJob("romset_verify") }, icon("finger"), r ? "Vérifier à nouveau" : "Vérifier le romset");
  const fixable = r ? (r.summary["incomplet"] || 0) + (r.summary["mauvaise version"] || 0) + (r.summary["copie"] || 0) : 0;
  const rebuildBtn = h("button", { class: "btn", disabled: !r || !fixable, onclick: async () => {
    const ok = await confirmBox("Reconstruire le romset",
      `Retrothèque va rassembler les ROM de <b>tous vos dossiers arcade</b> (fbneo, mame, neogeo…${(d.sources || []).length ? " et vos dossiers sources" : ""}) pour recréer les sets incomplets, en mauvaise version ou mal nommés, au format « ${esc(d.formats[d.format])} ».<br><br>` +
      `Les anciens ZIP remplacés et les copies « (1) » devenues inutiles partent dans la corbeille. Une ROM que vous ne possédez nulle part ne peut évidemment pas être recréée : ces sets sont listés à la fin.`, "Reconstruire");
    if (ok) startJob("romset_rebuild");
  } }, icon("wand"), "Reconstruire");
  body.replaceChildren(datBox, h("div", { class: "toolbar" }, h("span", { class: "muted" }, "Format :"), fmtSel, h("div", { class: "grow" }), verifyBtn, rebuildBtn));
  if (!r) {
    body.append(h("div", { class: "empty-state", style: { padding: "40px" } }, h("div", { class: "big" }, icon("finger")), h("h3", {}, "Vérifier la compatibilité"),
      h("p", {}, "Chaque ZIP est comparé, fichier par fichier, aux sets attendus par la version de l'émulateur. La première vérification lit le contenu de tous les ZIP (quelques minutes sur le réseau), les suivantes sont quasi instantanées.")));
    return;
  }
  const F = S.romsetFilter || (S.romsetFilter = { status: null, q: "" });
  const chips = h("div", { class: "filters" }, Object.entries(r.summary).sort((a, b) => b[1] - a[1]).map(([st, n]) =>
    h("button", { class: "chip" + (F.status === st ? " on" : ""), onclick: () => { F.status = F.status === st ? null : st; renderRomset(body); } },
      h("span", { class: "badge " + (RS_STATUS[st]?.[1] || "") }, RS_STATUS[st]?.[0] || st), h("span", { class: "n" }, fmt(n)))));
  body.append(h("div", { class: "notice" + (fixable ? " warn" : "") }, h("div", { class: "grow" },
    `${fmt(r.summary.ok || 0)} sets sur ${fmt(r.items.length)} sont conformes à ${r.dat.title}${r.dat.version ? " (" + r.dat.version + ")" : ""}. `,
    fixable ? `${fmt(fixable)} peuvent être réparés ou nettoyés : lancez « Reconstruire ».` : "")), chips);
  if (d.redundant && d.redundant.length) body.append(h("div", { class: "notice" }, h("div", { class: "grow" }, h("b", {}, `${d.redundant.length} jeux de ce dossier existent aussi, complets, dans FBNeo : `), d.redundant.slice(0, 30).join(", "), d.redundant.length > 30 ? "…" : "")));
  const items = r.items.filter((i) => !F.status || i.status === F.status).slice(0, 800);
  body.append(h("table", { class: "games-table", style: { marginTop: "12px" } },
    h("thead", {}, h("tr", {}, h("th", {}, "Set"), h("th", {}, "Jeu"), h("th", {}, "Carte"), h("th", {}, "État"), h("th", {}, "Détail"))),
    h("tbody", {}, items.map((i) => h("tr", { class: "row" },
      h("td", { class: "mono" }, i.rel.replace(/^\.\//, "")), h("td", {}, i.desc || ""), h("td", { class: "muted" }, i.board || ""),
      h("td", {}, h("span", { class: "badge " + (RS_STATUS[i.status]?.[1] || "") }, RS_STATUS[i.status]?.[0] || i.status)),
      h("td", { class: "muted", title: (i.missing || []).join(", ") }, i.detail || ""))))));
}

async function translateSystem() {
  const ready = !!S.config?.translate?.deepl_key;
  if (!ready) { toast("Ajoutez d'abord une clé DeepL (gratuite) dans Réglages → Traduction.", "warn", 7000); return; }
  const n = S.sys.stats.desc_foreign;
  if (await confirmBox("Traduire les descriptions", `${plural(n, "description")} rédigée(s) dans une autre langue seront traduites en français avec DeepL (environ ${fmt(n * 600)} caractères sur votre quota mensuel).`, "Traduire"))
    startJob("translate");
}

// ------------------------------------------------------------- incontournables
async function renderTop(body) {
  body.replaceChildren(h("div", { class: "muted", style: { padding: "14px 0" } }, "Classement des jeux selon leur notoriété…"), h("div", { class: "skeleton", style: { height: "260px" } }));
  let d;
  try { d = await api(`/api/top/${encodeURIComponent(S.sid)}`); } catch (e) {
    body.replaceChildren(h("div", { class: "empty-state" }, h("div", { class: "big" }, icon("heart")), h("h3", {}, "Classement indisponible"), h("p", {}, e.message),
      h("a", { class: "btn primary", href: "#/reglages" }, "Ouvrir les réglages")));
    return;
  }
  S.topN ||= 100;
  const keepFav = { v: true };
  const sizes = [25, 50, 100, 250, 500].filter((n) => n < d.total);
  const modeBar = () => h("div", { class: "filters", style: { marginBottom: "14px" } },
    h("button", { class: "chip" + (S.topMode !== "ref" ? " on" : ""), onclick: () => { S.topMode = "mine"; draw(); } }, "Mes jeux, du plus au moins emblématique"),
    h("button", { class: "chip" + (S.topMode === "ref" ? " on" : ""), onclick: () => { S.topMode = "ref"; draw(); } }, "Les incontournables de la plateforme : qu'est-ce qui me manque ?"));
  const drawRef = () => {
    const ref = d.reference || [];
    if (!ref.length) { body.replaceChildren(modeBar(), h("div", { class: "notice warn" }, "Pas de classement de référence pour ce système.")); return; }
    const n = Math.min(S.refN || 100, ref.length);
    const top = ref.slice(0, n);
    const owned = top.filter((x) => x.owned).length;
    const unsup = top.filter((x) => !x.owned && x.supported === false).length;
    const missing = top.filter((x) => !x.owned && x.supported !== false);
    const onlyMissing = S.refOnlyMissing;
    const ST = (x) => x.owned ? h("span", { class: "badge ok" }, "✓ dans votre collection")
      : x.supported === false ? h("span", { class: "badge", title: "Ce jeu n'existe pas dans le romset de l'émulateur de ce dossier (il relève par exemple de MAME)" }, "non disponible dans cet émulateur")
      : h("span", { class: "badge bad" }, "Manquant");
    const exportCsv = () => {
      const rows = [["Rang", "Titre", "Année", "Votes", "Note /5"], ...missing.map((x) => [x.rank, x.name, x.year, x.votes, x.rating])];
      const csv = "﻿" + rows.map((r) => r.map((c) => `"${String(c).replace(/"/g, '""')}"`).join(";")).join("\r\n");
      const a = h("a", { href: URL.createObjectURL(new Blob([csv], { type: "text/csv" })), download: `incontournables-manquants-${S.sid}.csv` });
      a.click();
    };
    body.replaceChildren(modeBar(),
      h("div", { class: "notice" + (missing.length ? " warn" : "") }, icon("heart"), h("div", { class: "grow" },
        `Sur les ${fmt(n)} jeux les plus emblématiques de la plateforme (votes de la communauté LaunchBox), vous en possédez ${fmt(owned)}. `,
        missing.length ? h("b", {}, `${fmt(missing.length)} manquent à votre collection.`) : "Il ne vous en manque aucun.",
        unsup ? ` ${fmt(unsup)} ne sont pas disponibles dans l'émulateur de ce dossier.` : "")),
      h("div", { class: "toolbar" },
        h("span", { class: "muted" }, "Les"),
        h("div", { class: "filters" }, [25, 50, 100, 250, 500].filter((s) => s <= ref.length).map((s) => h("button", { class: "chip" + (n === s ? " on" : ""), onclick: () => { S.refN = s; draw(); } }, String(s)))),
        h("span", { class: "muted" }, "premiers"),
        h("button", { class: "chip" + (onlyMissing ? " on" : ""), onclick: () => { S.refOnlyMissing = !onlyMissing; draw(); } }, "Seulement les manquants"),
        h("div", { class: "grow" }),
        missing.length ? h("button", { class: "btn sm", onclick: exportCsv }, icon("download"), "Exporter les manquants (CSV)") : null),
      h("div", { class: "stats" },
        stat("Possédés", `${fmt(owned)} / ${fmt(n)}`, "", Math.round(owned / n * 100)),
        stat("Manquants", fmt(missing.length)),
        unsup ? stat("Hors émulateur", fmt(unsup)) : null),
      h("div", { class: "miss-list" }, top.filter((x) => !onlyMissing || (!x.owned && x.supported !== false)).map((x) =>
        h("div", { class: "miss", style: { opacity: x.owned ? 0.75 : 1, borderColor: !x.owned && x.supported !== false ? "color-mix(in srgb, var(--bad) 45%, transparent)" : null } },
          h("div", { class: "t", style: { width: "34px", textAlign: "right", color: "var(--muted)", flex: "none" } }, x.rank),
          h("div", { style: { minWidth: 0, flex: 1 } }, h("div", { class: "t" }, x.name), h("div", { class: "s" }, [x.year, `${fmt(x.votes)} votes`, `${x.rating.toFixed(1)}/5`].filter(Boolean).join(" · "))),
          ST(x)))));
  };
  const draw = () => {
    if (S.topMode === "ref") return drawRef();
    const n = Math.min(S.topN, d.total);
    const kept = d.games.slice(0, n);
    const favExtra = keepFav.v ? d.games.slice(n).filter((g) => g.favorite).length : 0;
    const rest = d.total - n - favExtra;
    const list = h("div", { class: "miss-list" }, d.games.slice(0, Math.min(d.total, n + 30)).map((g) => h("div", { class: "miss", style: { opacity: g.rank > n && !(keepFav.v && g.favorite) ? 0.45 : 1, cursor: "pointer" }, onclick: () => openGame(g.rel) },
      h("div", { class: "t", style: { width: "34px", textAlign: "right", color: "var(--muted)", flex: "none" } }, g.rank),
      h("div", { class: "thumb", style: { width: "34px", height: "34px", borderRadius: "7px", overflow: "hidden", background: "var(--placeholder)", flex: "none" } }, g.thumb ? imgEl(mediaUrl(S.sid, g.thumb), "ok") : null),
      h("div", { style: { minWidth: 0 } }, h("div", { class: "t" }, g.name, g.favorite ? " ♥" : ""), h("div", { class: "s" }, g.votes ? `${fmt(g.votes)} votes · ${g.rating.toFixed(1)}/5` : g.known ? "peu connu" : "non référencé")))));
    body.replaceChildren(modeBar(),
      h("div", { class: "notice" }, icon("heart"), h("div", { class: "grow" },
        "Classement selon la notoriété : nombre de votes de la communauté LaunchBox, pondéré par la note. Une ligne par jeu ; ses variantes (régions, clones) suivent son sort. ",
        h("b", {}, "Les autres jeux peuvent être masqués dans Batocera (réversible) ou supprimés."))),
      h("div", { class: "toolbar" },
        h("span", { class: "muted" }, "Garder les"),
        h("div", { class: "filters" }, sizes.map((s) => h("button", { class: "chip" + (n === s ? " on" : ""), onclick: () => { S.topN = s; draw(); } }, String(s)))),
        (() => { const i = h("input", { class: "input", type: "number", min: 1, max: d.total, value: n, style: { width: "90px" } }); i.onchange = () => { S.topN = Math.max(1, Math.min(d.total, +i.value || 100)); draw(); }; return i; })(),
        h("span", { class: "muted" }, `premiers sur ${fmt(d.total)} jeux`),
        (() => { const cb = h("div", { class: "checkbox" + (keepFav.v ? " on" : "") }, icon("check")); return h("label", { class: "check", onclick: () => { keepFav.v = !keepFav.v; draw(); } }, cb, "Garder aussi mes favoris"); })(),
        h("div", { class: "grow" })),
      h("div", { class: "stats" },
        stat("Jeux conservés", fmt(n + favExtra), favExtra ? `dont ${favExtra} favori(s)` : ""),
        stat("Autres jeux", fmt(Math.max(0, rest)), d.variants ? `+ ${fmt(d.variants)} variantes` : "")),
      h("div", { class: "toolbar" }, h("div", { class: "grow" }),
        h("button", { class: "btn ghost", onclick: async (e) => {
          if (!(await confirmBox("Tout réafficher ?", "Retire la mention « masqué » de tous les jeux de ce système.", "Réafficher"))) return;
          await withLoading(e.currentTarget, async () => { const r = await api(`/api/top/${encodeURIComponent(S.sid)}/apply`, { action: "unhide" }); toast(`${fmt(r.shown)} jeux réaffichés`, "ok"); await loadSystem(true); renderSystem(); });
        } }, icon("refresh"), "Tout réafficher"),
        h("button", { class: "btn", onclick: async (e) => {
          if (!(await confirmBox(`Masquer ${fmt(rest)} jeux dans Batocera ?`, `Les ${fmt(n)} jeux les plus emblématiques${keepFav.v ? " et vos favoris" : ""} restent visibles ; les autres reçoivent la mention « masqué » (réversible, aucun fichier supprimé).`, "Masquer"))) return;
          await withLoading(e.currentTarget, async () => { const r = await api(`/api/top/${encodeURIComponent(S.sid)}/apply`, { n, action: "hide", keep_favorites: keepFav.v }); toast(`${fmt(r.hidden)} jeux masqués, ${fmt(r.kept)} conservés`, "ok"); await loadSystem(true); renderSystem(); });
        } }, icon("eye-off"), "Masquer les autres"),
        h("button", { class: "btn danger", onclick: async (e) => {
          if (!(await confirmBox(`Supprimer ${fmt(rest)} jeux ?`, `Seuls les ${fmt(n)} jeux les plus emblématiques${keepFav.v ? " et vos favoris" : ""} sont conservés. Les autres (fichiers, médias, fiches) partent dans la corbeille ${S.state?.trash_mode === "nas" ? "du NAS" : "de Retrothèque"}. Les sets parents et BIOS nécessaires sont protégés.`, "Supprimer", true))) return;
          await withLoading(e.currentTarget, async () => { const r = await api(`/api/top/${encodeURIComponent(S.sid)}/apply`, { n, action: "trash", keep_favorites: keepFav.v }); toast(`${fmt(r.removed)} jeux supprimés, ${fmt(r.kept)} conservés`, "ok"); await loadSystem(true); loadSystems(); renderSystem(); });
        } }, icon("trash"), "Supprimer les autres")),
      list);
  };
  draw();
}

// ============================================================== page Batocera : nouveautés et BIOS
async function renderBatocera(tab) {
  const main = $("#main");
  tab ||= "nouveautes";
  const page = h("div", { class: "page fade-in" });
  page.append(h("div", { class: "hero" }, h("div", {}, h("div", { class: "kicker" }, "Votre console"), h("h1", {}, "Batocera"))),
    h("div", { class: "tabs" }, [["nouveautes", "Nouveautés"], ["bios", "BIOS"]].map(([id, l]) => h("a", { class: "tab" + (tab === id ? " on" : ""), href: `#/batocera/${id}` }, l))));
  const body = h("div", {}, h("div", { class: "skeleton", style: { height: "300px" } }));
  page.append(body);
  main.replaceChildren(page);
  if (tab === "bios") return drawBios(body, false);
  let d;
  try { d = await api("/api/batocera/news"); } catch (e) { body.replaceChildren(h("div", { class: "notice warn" }, e.message)); return; }
  const upd = d.latest && d.installed && parseFloat(d.latest) > parseFloat(d.installed);
  const vi = d.version_info || {};
  const vsel = h("select", { class: "input", style: { width: "auto" } },
    h("option", { value: "" }, "Détection automatique"),
    d.versions.map((v) => h("option", { value: v.version, selected: (S.config?.batocera_version || "") === v.version }, `Batocera ${v.version}${v.dev ? " (développement)" : ""}`)));
  vsel.onchange = async () => {
    try { const r = await api("/api/config", { config: { batocera_version: vsel.value } }); S.config = r.config; toast("Version enregistrée", "ok"); renderBatocera("nouveautes"); } catch (e) { fail(e); }
  };
  body.replaceChildren(
    h("div", { class: "notice" + (vi.stale && !S.config?.batocera_version ? " warn" : "") }, icon("console"), h("div", { class: "grow" },
      vi.source === "réglage" ? "Version indiquée dans Retrothèque. "
        : vi.stale ? `Version lue dans un fichier du partage qui n'est plus mis à jour (${vi.age_days || "?"} jours) : votre console garde sans doute ses réglages en interne. Indiquez votre version : `
        : "Version détectée automatiquement. ", vsel)),
    h("div", { class: "notice" + (upd ? " warn" : "") }, icon(upd ? "download" : "check"), h("div", { class: "grow" },
      `Version installée : ${d.installed || "inconnue"} · dernière version stable : ${d.latest || "?"}. `,
      upd ? "Une mise à jour est disponible (Menu → Paramètres système → Mises à jour)." : "Votre Batocera est à jour.")),
    ...d.versions.map((v) => {
      const added = v.sections.find((s) => /^added/i.test(s.title));
      const notes = v.sections.find((s) => /special/i.test(s.title));
      return h("div", { class: "card", style: { marginBottom: "14px", borderColor: v.installed ? "var(--accent)" : null } },
        h("div", { style: { display: "flex", gap: "10px", alignItems: "center", flexWrap: "wrap" } },
          h("h3", { style: { margin: 0 } }, `Batocera ${v.version}${v.name ? " — " + v.name : ""}`),
          v.installed ? h("span", { class: "badge acc" }, "installée") : null, v.dev ? h("span", { class: "badge warn" }, "en développement") : h("span", { class: "badge" }, v.date)),
        v.new_systems.length ? h("div", { style: { margin: "12px 0" } }, h("div", { class: "section-title", style: { margin: "0 0 8px" } }, `${v.new_systems.length} nouveau(x) système(s)`),
          h("div", { class: "filters" }, v.new_systems.map((s) => h("span", { class: "chip" + (s.present ? " on" : ""), title: s.present ? "Dossier présent sur votre partage" : "" }, s.name, h("span", { class: "n" }, s.id))))) : null,
        notes ? h("details", { style: { marginTop: "8px" } }, h("summary", { class: "muted" }, `Notes importantes (${notes.items.length})`), h("ul", {}, notes.items.map((i) => h("li", {}, i)))) : null,
        added ? h("details", { style: { marginTop: "8px" } }, h("summary", { class: "muted" }, `Ajouts (${added.items.length})`), h("ul", {}, added.items.map((i) => h("li", {}, i)))) : null,
        h("details", { style: { marginTop: "8px" } }, h("summary", { class: "muted" }, "Toutes les notes"),
          v.sections.map((s) => [h("b", {}, s.title), h("ul", {}, s.items.map((i) => h("li", {}, i)))])));
    }));
}

async function drawBios(body, all) {
  let d;
  try { d = await api("/api/bios" + (all ? "?all=1" : "")); } catch (e) { body.replaceChildren(h("div", { class: "notice warn" }, e.message)); return; }
  const missing = d.systems.reduce((a, s) => a + s.total - s.ok, 0);
  const folder = h("input", { class: "input", style: { flex: 1 }, placeholder: "Dossier contenant vos BIOS, ex. D:\\Sauvegardes\\BIOS" });
  const ST = { ok: ["Correct", "ok"], absent: ["Absent", "bad"], "version inconnue": ["Version inconnue", "warn"], illisible: ["Illisible", "bad"] };
  body.replaceChildren(
    h("div", { class: "notice" + (missing ? " warn" : "") }, icon(missing ? "file" : "check"), h("div", { class: "grow" },
      `Liste officielle des BIOS de Batocera ${d.version || ""} (${d.ref}), mise à jour automatiquement avec votre version. `,
      missing ? `${fmt(missing)} BIOS manquant(s) ou non reconnu(s).` : "Tous les BIOS attendus sont présents et reconnus.",
      " Les BIOS ne sont pas téléchargeables : importez ceux que vous possédez depuis un dossier, ils seront reconnus par leur empreinte et rangés au bon endroit.")),
    h("div", { class: "toolbar" }, folder, h("button", { class: "btn primary", onclick: (e) => withLoading(e.currentTarget, async () => {
      const r = await api("/api/bios/import", { folder: folder.value });
      toast(r.copied.length ? `${r.copied.length} BIOS importé(s) : ${r.copied.slice(0, 4).join(", ")}` : `Aucun BIOS manquant trouvé parmi ${fmt(r.scanned)} fichiers`, r.copied.length ? "ok" : "warn", 8000);
      drawBios(body, all);
    }) }, icon("download"), "Importer"),
      h("button", { class: "chip" + (all ? " on" : ""), onclick: () => drawBios(body, !all) }, all ? "Tous les systèmes" : "Systèmes avec jeux")),
    h("table", { class: "games-table" }, h("thead", {}, h("tr", {}, h("th", {}, "Système"), h("th", {}, "Fichier"), h("th", {}, "État"))),
      h("tbody", {}, d.systems.flatMap((s) => s.files.map((f, i) => h("tr", { class: "row" },
        h("td", {}, i === 0 ? h("b", {}, s.name) : "", i === 0 ? h("div", { class: "muted", style: { fontSize: "11.5px" } }, `${s.ok}/${s.total}`) : null),
        h("td", { class: "mono", title: f.md5.join(", ") }, f.name),
        h("td", {}, h("span", { class: "badge " + (ST[f.status]?.[1] || "") }, ST[f.status]?.[0] || f.status))))))));
}

// ------------------------------------------------------------- à identifier
async function renderIdentify(body) {
  body.replaceChildren(h("div", { class: "muted", style: { padding: "14px 0" } }, "Recherche des correspondances…"), h("div", { class: "skeleton", style: { height: "240px" } }));
  let d;
  try { d = await api(`/api/identify/${encodeURIComponent(S.sid)}`); } catch (e) { return fail(e); }
  if (!d.items.length) {
    body.replaceChildren(h("div", { class: "empty-state" }, h("div", { class: "big" }, icon("check")), h("h3", {}, "Rien à identifier"), h("p", {}, "Tous les jeux de ce système ont une fiche complète et sont reconnus.")));
    return;
  }
  const chosen = new Set(d.items.filter((i) => i.suggestion && i.suggestion.confidence >= 0.85).map((i) => i.rel));
  const btn = h("button", { class: "btn primary" }, icon("check"), "");
  const upd = () => { btn.lastChild.textContent = `Valider ${chosen.size} proposition(s)`; btn.disabled = !chosen.size; };
  btn.onclick = () => {
    const items = d.items.filter((i) => chosen.has(i.rel) && i.suggestion).map((i) => ({ rel: i.rel, id: i.suggestion.id }));
    startJob("identify", { items });
  };
  const conf = (c) => h("span", { class: "badge " + (c >= 0.85 ? "ok" : c >= 0.65 ? "warn" : "bad") }, `${Math.round(c * 100)} %`);
  body.replaceChildren(
    h("div", { class: "notice" }, icon("wand"), h("div", { class: "grow" },
      `${fmt(d.total)} jeu(x) sans fiche, sans description ou non reconnus. Pour chacun, la meilleure correspondance de la base LaunchBox avec un indice de confiance. `,
      "Les propositions sûres (≥ 85 %) sont pré-cochées ; « Valider » remplit les champs vides et télécharge les médias choisis dans vos réglages. Cliquez sur un jeu pour chercher vous-même.")),
    h("div", { class: "toolbar" },
      h("button", { class: "btn sm ghost", onclick: () => { d.items.forEach((i) => i.suggestion && chosen.add(i.rel)); renderList(); upd(); } }, "Tout cocher"),
      h("button", { class: "btn sm ghost", onclick: () => { chosen.clear(); renderList(); upd(); } }, "Tout décocher"),
      h("div", { class: "grow" }), btn));
  const list = h("div", { class: "clean-list", style: { gap: "6px" } });
  body.append(list);
  function renderList() {
    list.replaceChildren(...d.items.map((i) => {
      const cb = h("div", { class: "checkbox" + (chosen.has(i.rel) ? " on" : ""), style: { visibility: i.suggestion ? "visible" : "hidden" } }, icon("check"));
      cb.onclick = (e) => { e.stopPropagation(); chosen.has(i.rel) ? chosen.delete(i.rel) : chosen.add(i.rel); cb.classList.toggle("on"); upd(); };
      return h("div", { class: "miss", style: { cursor: "pointer" }, onclick: () => { S.gameTab = "scraper"; openGame(i.rel); } }, cb,
        h("div", { style: { minWidth: 0, flex: 1 } }, h("div", { class: "t" }, i.file), h("div", { class: "s" }, i.reason)),
        i.suggestion ? h("div", { style: { textAlign: "right", minWidth: 0 } }, h("div", { class: "t" }, "→ ", i.suggestion.title), h("div", { class: "s" }, [i.suggestion.year, i.suggestion.platform].filter(Boolean).join(" · "), " ", conf(i.suggestion.confidence)))
          : h("span", { class: "muted", style: { fontSize: "12px" } }, "aucune proposition"));
    }));
  }
  renderList();
  upd();
}

// ============================================================== recherche globale (Ctrl+K)
function openPalette(initial = "") {
  const m = $("#modal");
  let sel = 0, results = { games: [], systems: [] }, seq = 0;
  const input = h("input", { class: "input", style: { width: "100%", height: "46px", fontSize: "16px" }, placeholder: "Rechercher un jeu dans tous les systèmes, ou un système…", value: initial });
  const list = h("div", { style: { maxHeight: "60vh", overflow: "auto", marginTop: "10px" } });
  const close = () => { m.hidden = true; m.replaceChildren(); };
  const flat = () => [...results.systems.map((s) => ({ type: "sys", ...s })), ...results.games.map((g) => ({ type: "game", ...g }))];
  const go = (it) => {
    close();
    if (it.type === "sys") { location.hash = `#/s/${encodeURIComponent(it.id)}`; return; }
    const open = () => openGame(it.rel);
    if (S.sid === it.system && S.sys) open();
    else { location.hash = `#/s/${encodeURIComponent(it.system)}`; setTimeout(function wait() { S.sys && S.sid === it.system ? open() : setTimeout(wait, 150); }, 150); }
  };
  const draw = () => {
    const items = flat();
    sel = Math.min(sel, Math.max(0, items.length - 1));
    list.replaceChildren(...[...items.map((it, i) => h("div", { class: "miss", style: { cursor: "pointer", marginBottom: "4px", borderColor: i === sel ? "var(--accent)" : null }, onclick: () => go(it), onmouseenter: () => { sel = i; paint(); } },
      it.type === "sys" ? h("span", { class: "badge acc" }, "système") : h("div", { class: "thumb", style: { width: "34px", height: "34px", borderRadius: "7px", overflow: "hidden", background: "var(--placeholder)", flex: "none" } }, it.thumb ? imgEl(mediaUrl(it.system, it.thumb), "ok") : null),
      h("div", { style: { minWidth: 0, flex: 1 } }, h("div", { class: "t" }, it.name), h("div", { class: "s" }, it.type === "sys" ? it.id : [it.year, it.file].filter(Boolean).join(" · "))),
      it.type === "game" ? h("span", { class: "badge" }, it.system) : null)),
    results.total > results.games.length ? h("div", { class: "muted", style: { padding: "6px" } }, `… ${fmt(results.total - results.games.length)} autres résultats, précisez la recherche`) : null].filter(Boolean));
  };
  // Survol / flèches : on change seulement la bordure (reconstruire la liste ferait perdre le clic en cours)
  const paint = () => [...list.children].forEach((el, i) => { if (el.classList.contains("miss")) el.style.borderColor = i === sel ? "var(--accent)" : ""; });
  const run = debounce(async () => {
    const my = ++seq;
    if (!input.value.trim()) { results = { games: [], systems: [] }; draw(); return; }
    try { const r = await api("/api/search?q=" + encodeURIComponent(input.value)); if (my === seq) { results = r; sel = 0; draw(); } } catch (e) { fail(e); }
  }, 180);
  input.oninput = run;
  input.onkeydown = (e) => {
    const items = flat();
    if (e.key === "ArrowDown") { sel = Math.min(sel + 1, items.length - 1); paint(); list.children[sel]?.scrollIntoView({ block: "nearest" }); e.preventDefault(); }
    else if (e.key === "ArrowUp") { sel = Math.max(sel - 1, 0); paint(); list.children[sel]?.scrollIntoView({ block: "nearest" }); e.preventDefault(); }
    else if (e.key === "Enter" && items[sel]) go(items[sel]);
    else if (e.key === "Escape") close();
  };
  m.replaceChildren(h("div", { class: "modal-box", style: { width: "min(720px, 94vw)", alignSelf: "start", marginTop: "10vh" } }, input, list,
    h("div", { class: "muted", style: { fontSize: "12px", marginTop: "8px" } }, "↑ ↓ pour choisir · Entrée pour ouvrir · Échap pour fermer")));
  m.hidden = false;
  m.onclick = (e) => { if (e.target === m) close(); };
  input.focus();
  if (initial) run();
}

// ------------------------------------------------------------- sauvegardes
async function renderBackups(body) {
  let b;
  try { b = await api(`/api/system/${encodeURIComponent(S.sid)}/backups`); } catch (e) { fail(e); return; }
  if (!b.backups.length) {
    body.replaceChildren(h("div", { class: "empty-state" }, h("div", { class: "big" }, icon("history")), h("h3", {}, "Aucune sauvegarde pour l'instant"), h("p", {}, "Une copie de la gamelist est créée automatiquement avant chaque modification.")));
    return;
  }
  body.replaceChildren(h("p", { class: "muted" }, "Copies horodatées de la gamelist, créées avant chaque modification. La restauration sauvegarde d'abord la version actuelle."),
    h("table", { class: "games-table" }, h("thead", {}, h("tr", {}, h("th", {}, "Date"), h("th", {}, "Fichier"), h("th", {}, "Taille"), h("th", {}))),
      h("tbody", {}, b.backups.map((x) => h("tr", { class: "row" },
        h("td", {}, new Date(x.mtime * 1000).toLocaleString("fr-FR")), h("td", { class: "mono" }, x.file), h("td", {}, fmtSize(x.size)),
        h("td", { style: { textAlign: "right" } }, h("button", { class: "btn sm", onclick: async (e) => {
          if (!(await confirmBox("Restaurer cette sauvegarde ?", `La gamelist actuelle sera remplacée par celle du ${new Date(x.mtime * 1000).toLocaleString("fr-FR")} (elle est elle-même sauvegardée avant).`, "Restaurer"))) return;
          await withLoading(e.currentTarget, async () => { await api(`/api/system/${encodeURIComponent(S.sid)}/restore`, { file: x.file }); toast("Sauvegarde restaurée", "ok"); await loadSystem(true); renderSystem(); });
        } }, icon("history"), "Restaurer")))))));
}

// ============================================================== fiche jeu (tiroir)
async function openGame(rel) {
  const dr = $("#drawer");
  try {
    S.game = await api(`/api/game?system=${encodeURIComponent(S.sid)}&path=${encodeURIComponent(rel)}`);
  } catch (e) { return fail(e); }
  S.edits = {};
  S.scrape = null;
  S.scrapeAutoRan = false; // l'onglet Scraper lance la recherche automatiquement à l'ouverture
  if (!S.gameTab) S.gameTab = "infos";
  renderDrawer();
  dr.classList.add("on");
  dr.setAttribute("aria-hidden", "false");
  $("#drawerShade").classList.add("on");
}

async function closeDrawer(force = false) {
  if (!force && Object.keys(S.edits).length && !(await confirmBox("Modifications non enregistrées", "Fermer sans enregistrer ?", "Fermer", true))) return;
  $("#drawer").classList.remove("on");
  $("#drawer").setAttribute("aria-hidden", "true");
  $("#drawerShade").classList.remove("on");
  S.game = null; S.edits = {};
}
$("#drawerShade").onclick = () => closeDrawer();

function updateGameInList(g) {
  if (!S.sys) return;
  const i = S.sys.games.findIndex((x) => x.rel === g.rel);
  const row = { ...g };
  delete row.xml; delete row.extra; delete row.system; delete row.apply_errors;
  if (i >= 0) S.sys.games[i] = row; else S.sys.games.push(row);
  // statistiques recalculées localement
  const p = S.sys.games.filter((x) => x.exists);
  Object.assign(S.sys.stats, {
    in_gamelist: p.filter((x) => x.in_gamelist).length, not_in_gamelist: p.filter((x) => !x.in_gamelist).length,
    with_desc: p.filter((x) => x.desc.trim()).length, with_image: p.filter((x) => x.media.image || x.media.thumbnail).length,
    with_video: p.filter((x) => x.media.video).length,
  });
}

function refreshAfterSave(g, msg) {
  for (const p of Object.values(g.media || {})) bust[p] = Date.now();
  S.game = g;
  S.edits = {};
  updateGameInList(g);
  renderDrawer();
  if (S.tab === "collection") {
    const main = $("#main"), top = main.scrollTop;
    renderSystem().then(() => { main.scrollTop = top; });
  }
  if (msg) toast(msg, "ok");
}

function navGame(delta) {
  if (!S.game || !S.visible) return;
  const i = S.visible.findIndex((g) => g.rel === S.game.rel);
  const n = S.visible[i + delta];
  if (n) openGame(n.rel);
}

function renderDrawer() {
  const g = S.game, dr = $("#drawer");
  if (!g) return;
  const fan = g.media.fanart || g.media.image || g.media.thumbnail;
  const cov = coverOf(g);
  const tabs = [["infos", "Informations"], ["medias", "Médias"], ["scraper", "Scraper"], ["fichier", "Fichier & XML"]];
  const badges = [];
  if (!g.exists) badges.push(h("span", { class: "badge bad" }, "Fichier absent"));
  if (!g.in_gamelist) badges.push(h("span", { class: "badge warn" }, "Hors gamelist"));
  if (g.dat) badges.push(h("span", { class: "badge ok", title: g.dat.name }, g.dat.how === "crc" ? "Identifié par CRC" : g.dat.how === "nom" ? "Nom No-Intro exact" : "Identifié par titre"));
  if (g.scrap?.name) badges.push(h("span", { class: "badge acc" }, `Scrapé · ${g.scrap.name}`));
  if (g.releasedate) badges.push(h("span", { class: "badge" }, fmtDate(g.releasedate)));
  if (g.genre) badges.push(h("span", { class: "badge" }, g.genre));
  // même jeu et même onglet : on garde la position de défilement après la reconstruction du panneau
  const viewKey = [S.sid, g.rel, S.gameTab].join("|");
  const keepTop = dr.dataset.view === viewKey ? $(".d-body", dr)?.scrollTop || 0 : 0;
  dr.dataset.view = viewKey;
  const body = h("div", { class: "d-body" });
  const foot = h("div", { class: "d-foot" });
  dr.replaceChildren(
    h("div", { class: "d-hero" },
      fan ? h("div", { class: "bgimg", style: { backgroundImage: `url("${mediaUrl(S.sid, fan)}")` } }) : null, h("div", { class: "bgfade" }),
      h("div", { class: "d-close", style: { display: "flex", gap: "4px" } },
        h("button", { class: "btn ghost icon sm", title: "Jeu précédent (Alt+←)", onclick: () => navGame(-1) }, icon("chevron", "flip")),
        h("button", { class: "btn ghost icon sm", title: "Jeu suivant (Alt+→)", onclick: () => navGame(1) }, icon("chevron")),
        h("button", { class: "btn ghost icon sm danger", title: "Supprimer ce jeu", onclick: () => deleteGames([g.rel]) }, icon("trash")),
        h("button", { class: "btn ghost icon sm", title: "Fermer (Échap)", onclick: () => closeDrawer() }, icon("x"))),
      h("div", { class: "inner" },
        h("div", { class: "d-cover" }, cov ? (isVideo(cov) ? null : h("img", { src: mediaUrl(S.sid, cov), alt: "" })) : null),
        h("div", { class: "d-title" }, h("h2", {}, dispName(g)), h("div", { class: "d-file" }, g.rel), h("div", { class: "d-badges" }, badges)))),
    h("div", { class: "d-tabs" }, tabs.map(([id, l]) => h("button", { class: "tab" + (S.gameTab === id ? " on" : ""), onclick: () => { S.gameTab = id; renderDrawer(); } }, l))),
    body, foot);
  $$(".flip", dr).forEach((s) => s.style.transform = "rotate(180deg)");
  if (S.gameTab === "medias") drawMedias(body, foot);
  else if (S.gameTab === "scraper") drawScraper(body, foot);
  else if (S.gameTab === "fichier") drawFile(body, foot);
  else drawInfos(body, foot);
  if (keepTop) body.scrollTop = keepTop;
}

// ------------------------------------------------------------- informations
function drawInfos(body, foot) {
  const g = S.game;
  const val = (k) => (k in S.edits ? S.edits[k] : g[k] ?? "");
  const saveBtn = h("button", { class: "btn primary", onclick: (e) => saveInfos(e.currentTarget) }, icon("check"), "Enregistrer");
  const info = h("div", { class: "grow" });
  const upd = () => {
    const n = Object.keys(S.edits).length;
    saveBtn.disabled = !n;
    info.textContent = n ? `${n} modification${n > 1 ? "s" : ""} non enregistrée${n > 1 ? "s" : ""} · Ctrl+S` : (g.in_gamelist ? "À jour" : "Ce jeu n'est pas encore dans la gamelist : l'enregistrer l'y ajoutera.");
  };
  const set = (k, v, el) => {
    const orig = k === "favorite" || k === "hidden" ? !!g[k] : (g[k] ?? "");
    if (v === orig) delete S.edits[k]; else S.edits[k] = v;
    el?.classList.toggle("changed", k in S.edits);
    upd();
  };
  const input = (k, attrs = {}) => {
    const el = h("input", { class: "input" + (k in S.edits ? " changed" : ""), value: val(k), ...attrs });
    el.oninput = () => set(k, el.value, el);
    return el;
  };
  const field = (k, cls, el, extra) => h("div", { class: "field " + (cls || "") }, h("label", {}, FIELD_LABELS[k] || k, extra || null), el);
  const date = h("input", { class: "input" + ("releasedate" in S.edits ? " changed" : ""), type: "date", value: toInputDate(val("releasedate")) });
  date.oninput = () => set("releasedate", fromInputDate(date.value), date);
  const ratingVal = parseFloat(val("rating")) || 0;
  const ratingLbl = h("small", {}, ratingVal ? `${Math.round(ratingVal * 100)} %` : "—");
  const rating = h("input", { type: "range", min: 0, max: 1, step: 0.05, value: ratingVal, style: { accentColor: "var(--accent)", height: "36px" } });
  rating.oninput = () => { ratingLbl.textContent = +rating.value ? `${Math.round(rating.value * 100)} %` : "—"; set("rating", +rating.value ? String(+rating.value) : "", null); };
  const desc = h("textarea", { class: "input" + ("desc" in S.edits ? " changed" : ""), rows: 9 }, val("desc"));
  desc.oninput = () => set("desc", desc.value, desc);
  const tog = (k, lbl, ic) => {
    const on = k in S.edits ? S.edits[k] : !!g[k];
    const b = h("button", { class: "chip" + (on ? " on" : "") }, icon(ic), lbl);
    b.onclick = () => { const nv = !b.classList.contains("on"); b.classList.toggle("on", nv); set(k, nv, null); };
    return b;
  };
  body.append(h("div", { class: "form" },
    field("name", "w3", input("name", { placeholder: g.dat ? g.dat.name : g.stem })),
    field("releasedate", "", date),
    h("div", { class: "field w1" }, h("label", {}, "Joueurs"), input("players", { placeholder: "1-2" })),
    field("developer", "", input("developer")), field("publisher", "", input("publisher")), field("genre", "", input("genre")),
    field("family", "", input("family")), h("div", { class: "field w1" }, h("label", {}, "Région"), input("region", { placeholder: "eu" })),
    h("div", { class: "field w1" }, h("label", {}, "Langue"), input("lang", { placeholder: "fr" })),
    h("div", { class: "field" }, h("label", {}, "Note", ratingLbl), rating),
    field("desc", "w6", desc, h("small", {}, (() => {
      const lang = guessLang(val("desc"));
      const target = S.config?.language || "fr";
      const tr = lang && lang !== target ? h("button", { class: "btn sm ghost", style: { height: "20px", padding: "0 8px", marginRight: "8px" }, title: "Traduire avec DeepL",
        onclick: (e) => withLoading(e.currentTarget, async () => { const r = await api("/api/translate", { text: desc.value }); desc.value = r.text; set("desc", r.text, desc); }) }, `Traduire (${LANG_LABELS[lang] || lang})`) : null;
      return [tr, `${(val("desc") || "").length} caractères`];
    })())),
    h("div", { class: "toggles" }, tog("favorite", "Favori", "heart"), tog("hidden", "Masqué dans Batocera", "eye-off"))));
  const others = S.sys && g.group ? S.sys.games.filter((x) => x.group === g.group && x.rel !== g.rel && x.exists) : [];
  if (others.length) {
    body.append(h("div", { class: "section-title" }, `Autres versions de ce jeu (${others.length})`),
      h("div", { class: "clean-list", style: { gap: "6px" } }, [g, ...others].sort((a, b) => (b.primary ? 1 : 0) - (a.primary ? 1 : 0)).map((x) =>
        h("div", { class: "miss", style: { cursor: x.rel === g.rel ? "default" : "pointer", borderColor: x.rel === g.rel ? "var(--accent)" : null }, onclick: () => x.rel !== g.rel && openGame(x.rel) },
          h("div", { style: { minWidth: 0 } }, h("div", { class: "t" }, x.file), h("div", { class: "s" }, [x.primary ? "★ version principale" : null, x.hidden ? "masquée dans Batocera" : null, x.in_gamelist ? null : "hors gamelist"].filter(Boolean).join(" · ") || " ")),
          h("div", { class: "r" }, (x.regions || []).slice(0, 3).map((r) => h("span", { class: "badge" }, REGION_LABELS[r] || r)), (x.flags || []).map((f) => h("span", { class: "badge " + (JUNK.has(f) || f === "copie" ? "warn" : "") }, FLAG_LABELS[f] || f)))))));
  }
  if (!g.desc && !g.name) body.append(h("div", { class: "notice", style: { marginTop: "18px" } }, icon("wand"), h("div", { class: "grow" }, "Fiche vide : laissez les scrapers la remplir."), h("button", { class: "btn sm primary", onclick: () => { S.gameTab = "scraper"; renderDrawer(); } }, "Scraper ce jeu")));
  foot.append(info, h("button", { class: "btn", onclick: () => { S.gameTab = "scraper"; renderDrawer(); } }, icon("wand"), "Scraper"), saveBtn);
  upd();
}

async function saveInfos(btn) {
  if (!Object.keys(S.edits).length) return;
  await withLoading(btn, async () => {
    const g = await api("/api/game/save", { system: S.sid, path: S.game.rel, fields: S.edits });
    refreshAfterSave(g, "Fiche enregistrée");
  });
}

// ------------------------------------------------------------- médias
function drawMedias(body, foot) {
  const g = S.game;
  if (Object.keys(g.linkable || {}).length) {
    body.append(h("div", { class: "notice" }, icon("link"), h("div", { class: "grow" }, `${Object.keys(g.linkable).length} média(s) présent(s) dans le dossier mais non déclaré(s) : ${Object.keys(g.linkable).join(", ")}.`),
      h("button", { class: "btn sm primary", onclick: (e) => withLoading(e.currentTarget, async () => refreshAfterSave(await api("/api/game/media/link", { system: S.sid, path: g.rel }), "Médias liés")) }, "Lier")));
  }
  const grid = h("div", { class: "media-grid" });
  for (const mt of S.state.media_types) {
    const p = g.media[mt.tag];
    const broken = g.broken.includes(mt.tag);
    const url = mediaUrl(S.sid, p);
    let pv;
    if (p && isVideo(p)) pv = h("video", { src: url, muted: true, loop: true, controls: true, preload: "metadata" });
    else if (p && isDoc(p)) pv = h("a", { href: url, target: "_blank", class: "empty" }, icon("file"), "Ouvrir le document");
    else if (p) pv = h("img", { src: url, loading: "lazy", alt: "" });
    else pv = h("div", { class: "empty" }, icon(mt.tag === "video" ? "video" : mt.tag === "manual" ? "file" : "image"), broken ? "Lien cassé" : "Aucun", h("span", { style: { fontSize: "11px" } }, "Glissez un fichier ici"));
    const fileIn = h("input", { type: "file", hidden: true, accept: mt.tag === "video" ? "video/*" : mt.tag === "manual" || mt.tag === "magazine" ? ".pdf,.cbz" : "image/*" });
    fileIn.onchange = () => fileIn.files[0] && uploadMedia(mt.tag, fileIn.files[0]);
    const slot = h("div", { class: "media-slot" + (broken ? " broken" : "") },
      h("div", { class: "pv" }, pv),
      h("div", { class: "ft" }, h("b", {}, mt.label),
        h("div", { class: "acts" },
          h("button", { class: "btn ghost sm icon", title: "Remplacer par un fichier", onclick: () => fileIn.click() }, icon("upload")),
          p || broken ? h("button", { class: "btn ghost sm icon danger", title: "Retirer", onclick: () => removeMedia(mt.tag, !!p) }, icon("trash")) : null), fileIn));
    slot.ondragover = (e) => { e.preventDefault(); slot.classList.add("drag"); };
    slot.ondragleave = () => slot.classList.remove("drag");
    slot.ondrop = (e) => { e.preventDefault(); slot.classList.remove("drag"); const f = e.dataTransfer.files[0]; if (f) uploadMedia(mt.tag, f); };
    grid.append(slot);
  }
  if (S.sys?.system?.bezel_repo || g.bezel) {
    const url = `/deco/${encodeURIComponent(S.sid)}/${encodeURIComponent(g.stem)}.png?v=${Date.now()}`;
    grid.append(h("div", { class: "media-slot", style: { gridColumn: "span 2" } },
      h("div", { class: "pv", style: { aspectRatio: "16/9" } }, g.bezel ? h("img", { src: url, alt: "" }) : h("div", { class: "empty" }, icon("image"), "Aucun décor", h("span", { style: { fontSize: "11px" } }, "Bouton « Chercher » ou onglet « Décors »"))),
      h("div", { class: "ft" }, h("b", {}, "Décor Batocera (bezel)"), h("div", { class: "acts" },
        g.bezel ? h("button", { class: "btn ghost sm icon danger", title: "Retirer le décor", onclick: async () => {
          await api(`/api/bezels/${encodeURIComponent(S.sid)}/remove`, { stem: g.stem }); S.game.bezel = false; renderDrawer(); toast("Décor retiré", "ok");
        } }, icon("trash")) : h("button", { class: "btn ghost sm", onclick: () => startJob("bezels", { paths: [g.rel], overwrite: true }) }, icon("download"), "Chercher")))));
  }
  body.append(grid);
  foot.append(h("div", { class: "grow" }, "Les fichiers sont nommés selon la convention Batocera : images/<jeu>-<type>.png"),
    h("button", { class: "btn", onclick: () => { S.gameTab = "scraper"; renderDrawer(); } }, icon("wand"), "Chercher des médias"));
}

async function uploadMedia(tag, file) {
  if (file.size > 300 * 1024 * 1024) return toast("Fichier trop volumineux", "bad");
  const data = await new Promise((res, rej) => { const r = new FileReader(); r.onload = () => res(r.result); r.onerror = rej; r.readAsDataURL(file); });
  try {
    const g = await api("/api/game/media/upload", { system: S.sid, path: S.game.rel, tag, data });
    refreshAfterSave(g, "Média enregistré");
  } catch (e) { fail(e); }
}

async function removeMedia(tag, hasFile) {
  const ok = await confirmBox("Retirer ce média ?", hasFile ? "Le lien est retiré de la gamelist et le fichier est déplacé dans la corbeille de Retrothèque." : "Le lien cassé est retiré de la gamelist.", "Retirer", true);
  if (!ok) return;
  try { refreshAfterSave(await api("/api/game/media/remove", { system: S.sid, path: S.game.rel, tag, trash: hasFile }), "Média retiré"); } catch (e) { fail(e); }
}

// ------------------------------------------------------------- fichier & XML
function drawFile(body, foot) {
  const g = S.game;
  const rows = [["Fichier", g.file], ["Chemin", g.rel], ["Taille", g.is_dir ? "Dossier" : fmtSize(g.size)], ["CRC32", g.crc || "non calculé"],
    ["Référence", g.dat ? `${g.dat.name} (${g.dat.how})` : "non identifié"],
    ["RetroAchievements", g.ra ? `${g.ra.title} — ${g.ra.achievements} succès, ${g.ra.points} points${g.ra.awarded !== undefined ? ` · obtenus : ${g.ra.awarded} (hardcore ${g.ra.hardcore})` : ""} · retroachievements.org/game/${g.ra.id}` : "aucun succès connu"], ["ID ScreenScraper", g.ssid || "—"], ["Dernier scraping", g.scrap ? `${g.scrap.name} · ${fmtDate(g.scrap.date)}` : "—"],
    ...Object.entries(g.extra || {}).map(([k, v]) => [k, v])];
  body.append(h("dl", { class: "kv" }, rows.flatMap(([k, v]) => [h("dt", {}, k), h("dd", {}, v)])),
    h("div", { class: "section-title" }, "Entrée de la gamelist"),
    g.xml ? h("pre", { class: "xml" }, g.xml) : h("p", { class: "muted" }, "Ce jeu n'a pas encore d'entrée dans la gamelist."));
  foot.append(h("div", { class: "grow" }), g.xml ? h("button", { class: "btn", onclick: () => { navigator.clipboard.writeText(g.xml); toast("XML copié", "ok"); } }, icon("copy"), "Copier le XML") : null);
}

// ------------------------------------------------------------- scraping
function drawScraper(body, foot) {
  const g = S.game;
  const scr = (S.state.scrapers || []).filter((s) => s.id !== "arcadedb" || g.system.arcade);
  if (!S.scrape) S.scrape = { query: "", sources: new Set(scr.filter((s) => s.enabled && s.ready).map((s) => s.id)), results: null, chosen: {}, pick: { fields: {}, media: {} } };
  const sc = S.scrape;
  const q = h("input", { class: "input", type: "search", value: sc.query, placeholder: g.dat ? `Identification automatique (${g.dat.name})` : `Identification automatique (${g.stem})` });
  q.onkeydown = (e) => { if (e.key === "Enter") run.click(); };
  const run = h("button", { class: "btn primary", onclick: (e) => doSearch(e.currentTarget, q.value) }, icon("search"), "Rechercher");
  body.append(h("div", { class: "scrape-bar" }, q, run),
    h("div", { class: "filters", style: { marginBottom: "16px" } }, scr.map((s) => {
      const b = h("button", { class: "chip" + (sc.sources.has(s.id) ? " on" : ""), title: s.ready ? s.description : s.reason, disabled: !s.ready }, s.label, !s.ready ? h("span", { class: "n" }, "non configuré") : null);
      if (s.ready) b.onclick = () => { sc.sources.has(s.id) ? sc.sources.delete(s.id) : sc.sources.add(s.id); b.classList.toggle("on"); };
      else b.onclick = () => { location.hash = "#/reglages"; };
      return b;
    })));
  const res = h("div", { id: "scrapeRes" });
  body.append(res);
  if (!sc.results) {
    res.append(h("div", { class: "empty-state", style: { padding: "40px 10px" } }, h("div", { class: "big" }, icon("wand")), h("h3", {}, "Interroger les sources"),
      h("p", {}, "Laissez le champ vide pour une identification automatique (empreinte puis nom de fichier), ou tapez un titre pour une recherche libre.")));
    foot.append(h("div", { class: "grow" }));
    if (!S.scrapeAutoRan) { S.scrapeAutoRan = true; setTimeout(() => run.click(), 50); }
    return;
  }
  drawResults(res, foot);
}

async function doSearch(btn, query) {
  const sc = S.scrape;
  sc.query = query;
  await withLoading(btn, async () => {
    const r = await api("/api/scrape/search", { system: S.sid, path: S.game.rel, query, sources: [...sc.sources] });
    sc.results = r.results;
    sc.chosen = {};
    for (const [src, v] of Object.entries(r.results)) if (v.candidates.length) sc.chosen[src] = 0;
    if (r.ctx.crc && !S.game.crc) S.game.crc = r.ctx.crc;
    defaultPicks();
    renderDrawer();
  });
}

function prio(kind) { return (S.config?.[kind === "media" ? "priority_media" : "priority_text"]) || ["screenscraper", "libretro", "arcadedb", "igdb", "thegamesdb"]; }
function selectedCands() {
  const sc = S.scrape, out = [];
  for (const src of prio("text")) {
    const r = sc.results?.[src];
    if (r && sc.chosen[src] !== undefined && sc.chosen[src] !== null) out.push({ src, label: r.label, c: r.candidates[sc.chosen[src]] });
  }
  for (const [src, r] of Object.entries(sc.results || {})) if (!out.some((o) => o.src === src) && sc.chosen[src] != null) out.push({ src, label: r.label, c: r.candidates[sc.chosen[src]] });
  return out;
}

function defaultPicks() {
  const sc = S.scrape, g = S.game, cands = selectedCands();
  sc.pick = { fields: {}, media: {} };
  for (const f of S.state.text_fields) {
    if ((g[f] || "").trim()) continue;
    for (const src of prio("text")) { const o = cands.find((x) => x.src === src); const v = o?.c.fields[f]; if (v) { sc.pick.fields[f] = { v, src }; break; } }
  }
  const auto = S.config?.auto_media || {};
  for (const mt of S.state.media_types) {
    if (g.media[mt.tag] || !auto[mt.tag]) continue;
    for (const src of prio("media")) { const o = cands.find((x) => x.src === src); const m = o?.c.media[mt.tag]?.[0]; if (m) { sc.pick.media[mt.tag] = { tok: m.token, src }; break; } }
  }
}

function drawResults(res, foot) {
  const sc = S.scrape, g = S.game;
  // sources et candidats
  const srcBox = h("div", { class: "src-tabs" });
  for (const [src, r] of Object.entries(sc.results)) {
    const card = h("div", { class: "src-card" }, h("h4", {}, r.label, r.candidates.length ? h("span", { class: "muted", style: { fontWeight: 500, fontSize: "11.5px" } }, plural(r.candidates.length, "résultat")) : null));
    if (r.error) card.append(h("div", { class: "err" }, r.error));
    else if (!r.candidates.length) card.append(h("div", { class: "muted", style: { fontSize: "12px" } }, "Aucun résultat"));
    r.candidates.forEach((c, i) => card.append(h("div", { class: "cand" + (sc.chosen[src] === i ? " on" : ""), title: c.note || "", onclick: () => { sc.chosen[src] = sc.chosen[src] === i ? null : i; defaultPicks(); renderDrawer(); } },
      h("div", { style: { minWidth: 0 } }, h("div", {}, c.title), c.platform ? h("div", { class: "pf" }, c.platform) : null),
      h("span", { class: "score" + (c.score >= 0.9 ? " hi" : "") }, Math.round(c.score * 100) + "%"))));
    srcBox.append(card);
  }
  res.append(srcBox);
  const cands = selectedCands();
  if (!cands.length) {
    res.append(h("p", { class: "muted" }, "Sélectionnez un résultat ci-dessus, ou affinez la recherche."));
    foot.append(h("div", { class: "grow" }));
    return;
  }
  // raccourcis
  res.append(h("div", { class: "toolbar" },
    h("span", { class: "muted" }, "Choisissez champ par champ, ou :"),
    cands.map((o) => h("button", { class: "btn sm", onclick: () => { takeAll(o.src); renderDrawer(); } }, `Tout depuis ${o.label}`)),
    h("button", { class: "btn sm ghost", onclick: () => { defaultPicks(); renderDrawer(); } }, "Remplir les vides"),
    h("button", { class: "btn sm ghost", onclick: () => { sc.pick = { fields: {}, media: {} }; renderDrawer(); } }, "Ne rien changer")));
  // comparaison des champs
  const tbl = h("table", { class: "cmp" });
  for (const f of S.state.text_fields) {
    const opts = [];
    for (const o of cands) {
      const v = o.c.fields[f];
      if (!v) continue;
      const ex = opts.find((x) => x.v.trim().toLowerCase() === v.trim().toLowerCase());
      if (ex) ex.srcs.push(o); else opts.push({ v, srcs: [o] });
    }
    if (!opts.length) continue;
    const cur = (g[f] || "").trim();
    const picked = sc.pick.fields[f];
    const long = f === "desc";
    const show = (v) => (f === "releasedate" ? fmtDate(v) : f === "rating" ? Math.round(parseFloat(v) * 100) + " %" : v);
    const cells = [h("div", { class: "opt cur" + (!picked ? " on" : "") + (long ? " long" : "") + (cur ? "" : " none"), onclick: () => { delete sc.pick.fields[f]; renderDrawer(); } },
      h("span", { class: "src" }, "Actuel"), h("span", { class: "txt" }, cur ? show(cur) : "vide"))];
    if (f === "desc") {
      sc.translated ||= {};
      for (const o of [...opts]) if (sc.translated[o.v]) opts.push({ v: sc.translated[o.v], srcs: [{ ...o.srcs[0], label: o.srcs[0].label + " → traduit" }] });
    }
    const target = S.config?.language || "fr";
    for (const o of opts) {
      if (cur && o.v.trim() === cur) continue;
      const on = picked && picked.v === o.v;
      const lang = f === "desc" ? guessLang(o.v) : "";
      const trBtn = lang && lang !== target && !sc.translated[o.v] ? h("button", { class: "btn sm", style: { marginTop: "6px", height: "24px" },
        onclick: (e) => { e.stopPropagation(); withLoading(e.currentTarget, async () => {
          const r = await api("/api/translate", { text: o.v });
          sc.translated[o.v] = r.text;
          sc.pick.fields[f] = { v: r.text, src: o.srcs[0].src };
          renderDrawer();
        }); } }, `Traduire (${LANG_LABELS[lang] || lang})`) : null;
      cells.push(h("div", { class: "opt" + (on ? " on" : "") + (long ? " long" : ""), title: long ? o.v : "", onclick: () => { sc.pick.fields[f] = { v: o.v, src: o.srcs[0].src }; renderDrawer(); } },
        h("span", { class: "src" }, o.srcs.map((s) => s.label).join(" · ")), h("span", { class: "txt" }, show(o.v)), trBtn));
    }
    if (cells.length > 1) tbl.append(h("tr", {}, h("td", { class: "fname" }, FIELD_LABELS[f]), h("td", {}, h("div", { class: "opts" }, cells))));
  }
  // médias
  for (const mt of S.state.media_types) {
    const options = [];
    for (const o of cands) for (const m of o.c.media[mt.tag] || []) options.push({ ...m, src: o.src, label: o.label });
    if (!options.length) continue;
    const cur = g.media[mt.tag];
    const picked = sc.pick.media[mt.tag];
    const vid = mt.tag === "video", doc = mt.tag === "manual" || mt.tag === "magazine";
    const cells = [h("div", { class: "opt img cur" + (!picked ? " on" : ""), onclick: () => { delete sc.pick.media[mt.tag]; renderDrawer(); } },
      h("div", { class: "ph" }, cur ? (isVideo(cur) ? icon("video") : isDoc(cur) ? icon("file") : h("img", { src: mediaUrl(S.sid, cur), loading: "lazy" })) : h("span", { class: "muted", style: { fontSize: "11px" } }, "aucun")),
      h("div", { class: "cap" }, h("b", {}, "Actuel")))];
    for (const m of options) {
      const on = picked && picked.tok === m.token;
      cells.push(h("div", { class: "opt img" + (on ? " on" : ""), onclick: () => { sc.pick.media[mt.tag] = { tok: m.token, src: m.src }; renderDrawer(); } },
        h("div", { class: "ph" }, vid ? h("video", { src: remoteUrl(m.token), muted: true, preload: "none", onmouseenter: (e) => e.target.play().catch(() => {}), onmouseleave: (e) => e.target.pause() }) : doc ? h("a", { href: remoteUrl(m.token), target: "_blank", onclick: (e) => e.stopPropagation() }, icon("file")) : imgEl(remoteUrl(m.token), "ok")),
        h("div", { class: "cap" }, h("span", {}, m.label || m.src), h("span", {}, [m.region && (REGION_LABELS[m.region] || m.region), m.src !== cands[0].src || cands.length > 1 ? m.label === m.src ? "" : shortSrc(m.src) : ""].filter(Boolean).join(" · ")))));
    }
    tbl.append(h("tr", {}, h("td", { class: "fname" }, mt.label), h("td", {}, h("div", { class: "opts" }, cells))));
  }
  res.append(tbl);
  const nF = Object.keys(sc.pick.fields).length, nM = Object.keys(sc.pick.media).length;
  foot.append(h("div", { class: "grow" }, nF + nM ? `${plural(nF, "champ")} et ${plural(nM, "média")} à enregistrer` : "Aucune modification sélectionnée"),
    h("button", { class: "btn primary", disabled: !(nF + nM), onclick: (e) => applyScrape(e.currentTarget) }, icon("check"), "Appliquer"));
}
const shortSrc = (s) => ({ screenscraper: "SS", wikipedia: "WP", emumovies: "EM", launchbox: "LB", libretro: "LR", arcadedb: "ADB", thegamesdb: "TGDB", igdb: "IGDB" }[s] || s);

function takeAll(src) {
  const sc = S.scrape, o = selectedCands().find((x) => x.src === src);
  if (!o) return;
  for (const f of S.state.text_fields) if (o.c.fields[f]) sc.pick.fields[f] = { v: o.c.fields[f], src };
  for (const mt of S.state.media_types) { const m = o.c.media[mt.tag]?.[0]; if (m && (!S.game.media[mt.tag] || S.config?.auto_media?.[mt.tag])) sc.pick.media[mt.tag] = { tok: m.token, src }; }
}

async function applyScrape(btn) {
  const sc = S.scrape;
  const fields = Object.fromEntries(Object.entries(sc.pick.fields).map(([k, v]) => [k, v.v]));
  const media = Object.fromEntries(Object.entries(sc.pick.media).map(([k, v]) => [k, v.tok]));
  const used = new Set([...Object.values(sc.pick.fields), ...Object.values(sc.pick.media)].map((x) => x.src));
  const sources = {};
  for (const o of selectedCands()) if (used.has(o.src)) sources[o.src] = o.c.id;
  await withLoading(btn, async () => {
    const g = await api("/api/scrape/apply", { system: S.sid, path: S.game.rel, fields, media, sources });
    const errs = Object.entries(g.apply_errors || {});
    S.scrape = null; S.scrapeAutoRan = true;
    S.gameTab = "infos";
    refreshAfterSave(g, errs.length ? null : "Fiche mise à jour");
    if (errs.length) toast("Certains médias n'ont pas pu être téléchargés : " + errs.map(([k, v]) => `${k} (${v})`).join(", "), "warn", 8000);
  });
}

// ============================================================== tâches
async function startJob(kind, extra = {}) {
  try {
    await api("/api/jobs/start", { kind, system: S.sid, ...extra });
    S.jobsOpen = true;
    pollJobs();
  } catch (e) { fail(e); }
}

let jobTimer = null;
const seenDone = new Set();
async function pollJobs() {
  clearTimeout(jobTimer);
  try {
    const d = await api("/api/jobs");
    S.jobs = d.jobs;
  } catch { /* serveur indisponible */ }
  const running = S.jobs.filter((j) => !j.ended);
  $("#btnJobs .dot").hidden = !running.length;
  for (const j of S.jobs) {
    if (j.ended && !seenDone.has(j.id)) {
      seenDone.add(j.id);
      if (Date.now() / 1000 - j.ended < 30) {
        const s = Object.entries(j.stats).map(([k, v]) => `${v} ${k}`).join(", ");
        toast(`${j.title} : ${j.state}${s ? " — " + s : ""}`, j.state === "erreur" ? "bad" : "ok", 6000);
        if (j.system && j.system === S.sid) { S.missing = null; loadSystem(true).then(renderSystem).catch(fail); }
        loadSystems();
      }
    }
  }
  renderJobs();
  jobTimer = setTimeout(pollJobs, running.length ? 1200 : 8000);
}

function renderJobs() {
  const p = $("#jobsPanel");
  p.hidden = !S.jobsOpen;
  if (!S.jobsOpen) return;
  const scrollers = {};
  $$(".log", p).forEach((l) => scrollers[l.dataset.id] = l.scrollHeight - l.scrollTop - l.clientHeight < 30);
  if (!S.jobs.length) { p.replaceChildren(h("div", { class: "muted", style: { padding: "10px" } }, "Aucune tâche récente.")); return; }
  p.replaceChildren(...S.jobs.slice(0, 8).map((j) => {
    const prog = j.total ? pct(j.done, j.total) : 0;
    const log = j.log.length ? h("div", { class: "log", dataset: { id: j.id } }, j.log.map((l) => h("div", { class: l.level }, l.text))) : null;
    return h("div", { class: "job" },
      h("div", { class: "hd" }, h("span", {}, j.title),
        !j.ended ? h("button", { class: "btn ghost sm", onclick: () => api(`/api/jobs/${j.id}/cancel`, {}).then(pollJobs) }, "Arrêter") : h("span", { class: "badge " + (j.state === "terminé" ? "ok" : j.state === "erreur" ? "bad" : "warn") }, j.state)),
      h("div", { class: "msg" }, j.total ? `${fmt(j.done)} / ${fmt(j.total)} — ${j.message}` : j.message),
      !j.ended ? h("div", { class: "progress" + (j.total ? "" : " indet") }, h("i", { style: { width: prog + "%" } })) : null,
      Object.keys(j.stats).length ? h("div", { class: "st" }, Object.entries(j.stats).map(([k, v]) => h("span", { class: "badge" }, `${v} ${k}`))) : null,
      log);
  }));
  $$(".log", p).forEach((l) => { if (scrollers[l.dataset.id] !== false) l.scrollTop = l.scrollHeight; });
}
$("#btnJobs").onclick = () => { S.jobsOpen = !S.jobsOpen; renderJobs(); };
document.addEventListener("click", (e) => { if (S.jobsOpen && !e.target.closest("#jobsPanel, #btnJobs, .btn, .modal")) { S.jobsOpen = false; renderJobs(); } });

$("#btnReload").onclick = (e) => withLoading(e.currentTarget, async () => {
  await api("/api/batocera/reload", {});
  toast("EmulationStation recharge les listes de jeux", "ok");
});

// ============================================================== réglages
async function renderSettings() {
  const main = $("#main");
  let d;
  try { d = await api("/api/config"); } catch (e) { return fail(e); }
  const cfg = structuredClone(d.config);
  const page = h("div", { class: "page fade-in" });
  const saveBtn = h("button", { class: "btn primary", onclick: (e) => withLoading(e.currentTarget, save) }, icon("check"), "Enregistrer");
  async function save(silent) {
    const r = await api("/api/config", { config: cfg });
    S.config = r.config;
    S.state.scrapers = r.scrapers;
    if (!silent) toast("Réglages enregistrés", "ok");
    refreshState();
    return r;
  }
  page.append(h("div", { class: "hero" }, h("div", {}, h("div", { class: "kicker" }, "Configuration"), h("h1", {}, "Réglages")), h("div", { class: "hero-actions" }, saveBtn)));
  const st = h("div", { class: "settings" });
  const txt = (obj, key, ph, type = "text") => { const i = h("input", { class: "input", type, value: obj[key] ?? "", placeholder: ph || "", autocomplete: "off" }); i.oninput = () => (obj[key] = type === "number" ? +i.value : i.value); return i; };
  const sw = (obj, key, cb) => { const s = h("div", { class: "switch" + (obj[key] ? " on" : ""), role: "switch" }); s.onclick = () => { obj[key] = !obj[key]; s.classList.toggle("on", obj[key]); cb?.(); }; return s; };
  const line = (title, help, ctrl) => h("div", { class: "row-line" }, h("div", { class: "l" }, h("b", {}, title), help ? h("span", {}, help) : null), ctrl);

  // Général
  st.append(h("div", { class: "card" }, h("h3", {}, "Général"), h("p", { class: "help" }, "Retrothèque travaille directement sur le partage réseau de Batocera (\\\\BATOCERA\\share\\roms) ou sur une copie locale."),
    h("div", { class: "form" },
      h("div", { class: "field w6" }, h("label", {}, "Dossier des ROMs"), txt(cfg, "roms_path", "\\\\BATOCERA\\share\\roms")),
      h("div", { class: "field w3" }, h("label", {}, "Machine Batocera ", h("small", {}, "pour « Recharger Batocera »")), txt(cfg, "batocera_host", "batocera.local ou 192.168.1.x")),
      h("div", { class: "field w3" }, h("label", {}, "Langue des textes"), (() => { const s = h("select", { class: "input" }, [["fr", "Français"], ["en", "Anglais"], ["es", "Espagnol"], ["de", "Allemand"], ["it", "Italien"], ["pt", "Portugais"]].map(([v, l]) => h("option", { value: v, selected: cfg.language === v }, l))); s.onchange = () => cfg.language = s.value; return s; })()),
      h("div", { class: "field w6" }, h("label", {}, "Régions préférées ", h("small", {}, "ordre de préférence pour les noms, dates et visuels")), dndList(cfg.regions, (x) => REGION_LABELS[x] || x)))));

  // Sources
  const srcCard = h("div", { class: "card" }, h("h3", {}, "Sources de données"), h("p", { class: "help" }, "Libretro et ArcadeDB fonctionnent sans compte. ScreenScraper est la source la plus riche (textes en français) mais demande des identifiants."));
  const fieldsFor = {
    screenscraper: [["devid", "Identifiant développeur"], ["devpassword", "Mot de passe développeur", "password"], ["user", "Votre identifiant ScreenScraper"], ["password", "Votre mot de passe", "password"]],
    thegamesdb: [["apikey", "Clé API", "password"]],
    emumovies: [["user", "Pseudo du forum EmuMovies (pas l'e-mail)"], ["password", "Mot de passe", "password"]],
    igdb: [["client_id", "Client ID Twitch"], ["client_secret", "Client secret", "password"]],
  };
  const helpFor = {
    screenscraper: "Créez un compte gratuit sur screenscraper.fr, puis demandez des identifiants développeur sur le forum (rubrique « API ») pour Retrothèque. Votre compte utilisateur augmente le quota quotidien.",
    thegamesdb: "Clé gratuite à demander sur forums.thegamesdb.net.",
    igdb: "Créez une application sur dev.twitch.tv/console (gratuit) pour obtenir un Client ID et un secret.",
    wikipedia: "Aucun compte. Reprend l'introduction de l'article Wikipédia en français du jeu : excellente pour les titres connus, absente pour les jeux confidentiels (LaunchBox + traduction prend alors le relais).",
    emumovies: "Votre compte emumovies.com (vidéos réservées aux membres « supporters »). Connexion au FTP membres, comme EmuMoviesSync : « Tester » affiche les dossiers trouvés.",
    launchbox: "Aucun compte : Retrothèque télécharge une fois la base publique de LaunchBox et l'indexe sur votre PC. Mettez-la à jour de temps en temps.",
  };
  for (const s of d.scrapers) {
    const sc = cfg.scrapers[s.id];
    const msg = h("div", { class: "msg muted" });
    const test = h("button", { class: "btn sm", onclick: (e) => withLoading(e.currentTarget, async () => {
      await save(true);
      const r = await api("/api/config/test", { source: s.id });
      msg.className = "msg " + (r.ok ? "" : "");
      msg.style.color = r.ok ? "var(--ok)" : "var(--bad)";
      msg.textContent = r.message;
    }) }, "Tester");
    const lbBtn = s.id === "launchbox" ? h("button", { class: "btn sm primary", style: { gridColumn: "1/-1", justifySelf: "start" }, onclick: async () => {
      await startJob("launchbox", { force: true });
      msg.textContent = "Préparation lancée : suivez-la dans le panneau des tâches (2 à 5 minutes).";
    } }, icon("download"), s.ready ? "Mettre à jour la base LaunchBox" : "Préparer la base LaunchBox (~110 Mo)") : null;
    const bd = h("div", { class: "bd" }, (fieldsFor[s.id] || []).map(([k, l, t]) => h("div", { class: "field", style: { gridColumn: "span 1" } }, h("label", {}, l), txt(sc, k, "", t || "text"))),
      helpFor[s.id] ? h("div", { class: "msg muted" }, helpFor[s.id]) : null, lbBtn, msg);
    if (!s.ready && s.reason && !fieldsFor[s.id]) msg.textContent = s.reason;
    srcCard.append(h("div", { class: "src-set" }, h("div", { class: "hd" }, sw(sc, "enabled"), h("div", { style: { flex: 1 } }, h("b", {}, s.label), h("div", { class: "ds" }, s.description)), test), bd));
  }
  st.append(srcCard);

  // Priorités
  // Traduction
  const tr = cfg.translate || (cfg.translate = { deepl_key: "", auto: true });
  const trMsg = h("div", { class: "msg muted", style: { marginTop: "8px", fontSize: "12.5px" } });
  st.append(h("div", { class: "card" }, h("h3", {}, "Descriptions en français"),
    h("p", { class: "help" }, "ScreenScraper fournit souvent la description en français. Sinon (LaunchBox, IGDB, ArcadeDB… sont en anglais), Retrothèque peut la traduire avec DeepL, le traducteur le plus fidèle. L'offre « DeepL API Free » est gratuite : 500 000 caractères par mois, soit environ 800 descriptions. Créez un compte sur deepl.com/pro-api et copiez la clé d'authentification ici."),
    h("div", { class: "form" }, h("div", { class: "field w3" }, h("label", {}, "Clé DeepL"), txt(tr, "deepl_key", "xxxxxxxx-xxxx-…:fx", "password")),
      h("div", { class: "field w3", style: { justifyContent: "flex-end" } }, h("button", { class: "btn", style: { alignSelf: "flex-start" }, onclick: (e) => withLoading(e.currentTarget, async () => {
        await save(true); const r = await api("/api/config/test", { source: "deepl" }); trMsg.style.color = r.ok ? "var(--ok)" : "var(--bad)"; trMsg.textContent = r.message; }) }, "Tester"))),
    trMsg,
    line("Traduire automatiquement", "Pendant « Compléter automatiquement », une description non française est traduite avant d'être enregistrée", sw(tr, "auto"))));

  // RetroAchievements
  const ra = cfg.retroachievements || (cfg.retroachievements = { user: "", apikey: "" });
  const raMsg = h("div", { class: "msg muted", style: { marginTop: "8px", fontSize: "12.5px" } });
  st.append(h("div", { class: "card" }, h("h3", {}, "RetroAchievements"),
    h("p", { class: "help" }, "Affiche les jeux qui ont des succès et votre progression (badge 🏆, filtre « Avec succès »). Votre clé se trouve sur retroachievements.org → Paramètres → « Web API Key »."),
    h("div", { class: "form" }, h("div", { class: "field w3" }, h("label", {}, "Identifiant"), txt(ra, "user")),
      h("div", { class: "field w3" }, h("label", {}, "Clé d'API web"), txt(ra, "apikey", "", "password"))),
    h("div", { class: "toolbar", style: { marginTop: "10px" } }, h("button", { class: "btn", onclick: (e) => withLoading(e.currentTarget, async () => {
      await save(true); const r = await api("/api/config/test", { source: "retroachievements" }); raMsg.style.color = r.ok ? "var(--ok)" : "var(--bad)"; raMsg.textContent = r.message; }) }, "Tester")), raMsg));

  // Romsets
  const srcList = (cfg.romset_sources ||= []);
  const srcInput = h("textarea", { class: "input", rows: 2, placeholder: "Un dossier par ligne, ex. D:\\Arcade\\MAME 0.285" }, srcList.join("\n"));
  srcInput.oninput = () => { cfg.romset_sources = srcInput.value.split("\n").map((x) => x.trim()).filter(Boolean); };
  st.append(h("div", { class: "card" }, h("h3", {}, "Romsets arcade"),
    h("p", { class: "help" }, "Le référentiel de chaque système se règle dans son onglet « Romset ». Batocera v43 attend FBNeo 1.0.0.03 (DAT fourni par Batocera, détecté automatiquement) et MAME 0.285 (DAT à fournir)."),
    line("Format des sets reconstruits", "Non fusionné : chaque ZIP contient tout son jeu (le plus simple et le plus robuste). Séparé : les clones ne contiennent que leurs différences (plus compact).",
      (() => { const s = h("select", { class: "input", style: { width: "auto" } }, [["non-merged", "Non fusionné"], ["split", "Séparé"]].map(([v, l]) => h("option", { value: v, selected: cfg.romset_format === v }, l))); s.onchange = () => cfg.romset_format = s.value; return s; })()),
    line("Mettre à la corbeille les copies « (1) » inutiles", "Après reconstruction, les copies dont l'original est devenu correct", sw(cfg, "romset_trash_copies")),
    h("div", { class: "field", style: { marginTop: "10px" } }, h("label", {}, "Dossiers sources supplémentaires ", h("small", {}, "où chercher des ROM pour reconstruire (en plus de vos dossiers arcade)")), srcInput)));

  const lbl = (id) => ({ screenscraper: "ScreenScraper", wikipedia: "Wikipédia", emumovies: "EmuMovies", launchbox: "LaunchBox", libretro: "Libretro", arcadedb: "ArcadeDB", thegamesdb: "TheGamesDB", igdb: "IGDB" }[id] || id);
  st.append(h("div", { class: "card" }, h("h3", {}, "Priorités"), h("p", { class: "help" }, "Glissez-déposez pour choisir la source utilisée en premier lors du remplissage automatique."),
    h("div", { class: "two-cols" }, h("div", {}, h("div", { class: "section-title", style: { marginTop: 0 } }, "Textes"), dndList(cfg.priority_text, lbl)),
      h("div", {}, h("div", { class: "section-title", style: { marginTop: 0 } }, "Images et vidéos"), dndList(cfg.priority_media, lbl)))));

  // Scraping automatique
  const kinds = (key, opts) => { const s = h("select", { class: "input" }, opts.map(([v, l]) => h("option", { value: v, selected: cfg[key] === v }, l))); s.onchange = () => cfg[key] = s.value; return s; };
  st.append(h("div", { class: "card" }, h("h3", {}, "Remplissage automatique"), h("p", { class: "help" }, "Médias récupérés par « Compléter automatiquement » et proposés par défaut dans le comparateur."),
    h("div", { class: "check-grid" }, S.state.media_types.map((mt) => {
      const cb = h("div", { class: "checkbox" + (cfg.auto_media[mt.tag] ? " on" : "") }, icon("check"));
      return h("label", { class: "check", onclick: () => { cfg.auto_media[mt.tag] = !cfg.auto_media[mt.tag]; cb.classList.toggle("on"); } }, cb, mt.label);
    })),
    h("div", { class: "form", style: { marginTop: "16px" } },
      h("div", { class: "field" }, h("label", {}, "Image principale (ScreenScraper)"), kinds("ss_image_kind", [["ss", "Capture d'écran"], ["sstitle", "Écran-titre"], ["mixrbv2", "Mix (v2)"], ["mixrbv1", "Mix (v1)"]])),
      h("div", { class: "field" }, h("label", {}, "Jaquette"), kinds("ss_thumbnail_kind", [["box-2D", "Boîte 2D"], ["box-3D", "Boîte 3D"]])),
      h("div", { class: "field" }, h("label", {}, "Logo"), kinds("ss_marquee_kind", [["wheel", "Wheel"], ["wheel-hd", "Wheel HD"], ["screenmarquee", "Marquee"]]))),
    line("Remplacer les textes existants", "Sinon, seuls les champs vides sont complétés", sw(cfg, "overwrite_text")),
    line("Remplacer les médias existants", "Sinon, seuls les médias manquants sont téléchargés", sw(cfg, "overwrite_media")),
    line("Seuil de confiance", "En dessous, un résultat trouvé par nom n'est pas appliqué automatiquement", (() => {
      const v = h("span", { class: "mono", style: { width: "40px", textAlign: "right" } }, Math.round(cfg.auto_min_score * 100) + "%");
      const r = h("input", { type: "range", min: 0.5, max: 1, step: 0.01, value: cfg.auto_min_score, style: { accentColor: "var(--accent)" } });
      r.oninput = () => { cfg.auto_min_score = +r.value; v.textContent = Math.round(r.value * 100) + "%"; };
      return h("div", { style: { display: "flex", gap: "10px", alignItems: "center" } }, r, v);
    })())));

  // Manquants & sauvegardes
  const hideLbl = { beta: "Bêtas", proto: "Prototypes", demo: "Démos", unl: "Sans licence", pirate: "Pirates", hack: "Hacks", bios: "BIOS", program: "Programmes", aftermarket: "Homebrews récents" };
  st.append(h("div", { class: "card" }, h("h3", {}, "Jeux manquants"), h("p", { class: "help" }, "Catégories masquées dans la liste des jeux manquants."),
    h("div", { class: "check-grid" }, Object.keys(hideLbl).map((k) => {
      const cb = h("div", { class: "checkbox" + (cfg.hide[k] ? " on" : "") }, icon("check"));
      return h("label", { class: "check", onclick: () => { cfg.hide[k] = !cfg.hide[k]; cb.classList.toggle("on"); S.missing = null; } }, cb, hideLbl[k]);
    }))));
  st.append(h("div", { class: "card" }, h("h3", {}, "Sauvegardes"),
    line("Sauvegardes conservées par système", "Copie de la gamelist avant chaque écriture", txt(cfg, "backup_keep", "", "number"))));
  const trashCard = h("div", { class: "card" });
  st.append(trashCard);
  drawTrash(trashCard, cfg);
  page.append(st);
  main.replaceChildren(page);
}

// ============================================================== collections
const COL_PRESETS = [
  { name: "Capcom CPS", rules: { systems: ["fbneo", "mame"], boards: ["CPS-1", "CPS-2", "CPS-3"], primary_only: true } },
  { name: "Neo Geo", rules: { systems: ["fbneo", "neogeo", "mame"], boards: ["Neo Geo"], primary_only: true } },
  { name: "CAVE", rules: { systems: ["fbneo", "mame", "cave3rd"], boards: ["Cave"], primary_only: true } },
  { name: "Mario", rules: { text: "mario", fields: ["name", "family"], primary_only: true } },
  { name: "Sonic", rules: { text: "sonic", fields: ["name", "family"], primary_only: true } },
  { name: "Street Fighter", rules: { text: "street fighter", fields: ["name", "family"], primary_only: true } },
  { name: "Shoot'em up", rules: { genres: ["shoot"], primary_only: true } },
];

async function renderCollections() {
  const main = $("#main");
  main.replaceChildren(h("div", { class: "page" }, h("div", { class: "skeleton", style: { height: "300px" } })));
  let d;
  try { d = await api("/api/collections"); } catch (e) { return fail(e); }
  const page = h("div", { class: "page fade-in" });
  page.append(h("div", { class: "hero" }, h("div", {}, h("div", { class: "kicker" }, "Regroupements transversaux"), h("h1", {}, "Collections"),
    h("div", { class: "path" }, d.dir)),
    h("div", { class: "hero-actions" },
      (d.collections || []).length ? h("button", { class: "btn", title: "Recalcule toutes les collections (après ajout de jeux)", onclick: () => startJob("collections") }, icon("refresh"), "Tout mettre à jour") : null,
      h("button", { class: "btn primary", onclick: () => editCollection({ name: "", rules: { primary_only: true, fields: ["name", "family"] } }, d) }, icon("layers"), "Nouvelle collection"))));
  page.append(h("div", { class: "notice" }, icon("layers"), h("div", { class: "grow" },
    "Une collection rassemble des jeux de plusieurs systèmes dans un même menu de Batocera (ex. CPS-1, CPS-2 et CPS-3, ou tous les Mario). Elle est enregistrée comme collection personnalisée d'EmulationStation. ",
    h("b", {}, "Première fois : "), "après « Recharger Batocera », activez-la dans Menu → Paramètres des collections de jeux → Collections personnalisées.")));
  const managed = d.collections || [];
  if (managed.length) {
    page.append(h("div", { class: "section-title" }, "Vos collections"));
    page.append(h("div", { class: "dash-grid" }, managed.map((c) => {
      const f = d.files.find((x) => x.name.toLowerCase() === c.name.toLowerCase());
      const r = c.rules || {};
      const summary = [r.boards?.length ? r.boards.join(", ") : null, r.text ? `« ${r.text} »` : null, r.genres?.length ? `genre : ${r.genres.join(", ")}` : null,
        r.systems?.length ? r.systems.join(", ") : "tous les systèmes"].filter(Boolean).join(" · ");
      return h("div", { class: "sys-card", onclick: () => editCollection(c, d) },
        h("div", { class: "top" }, h("div", { class: "sys-badge", style: { background: `linear-gradient(135deg, hsl(${hue(c.name)} 70% 52%), hsl(${(hue(c.name) + 40) % 360} 75% 42%))` } }, icon("layers")),
          h("div", { style: { minWidth: 0 } }, h("h3", {}, c.name), h("div", { class: "meta" }, summary))),
        h("div", { class: "nums" }, h("div", {}, h("b", {}, f ? fmt(f.games) : "—"), "jeux")));
    })));
  }
  page.append(h("div", { class: "section-title" }, "Modèles"));
  page.append(h("div", { class: "filters" }, COL_PRESETS.map((p) => h("button", { class: "chip", onclick: () => editCollection(structuredClone(p), d, true) }, icon("layers"), p.name))));
  const foreign = d.files.filter((f) => !f.managed);
  if (foreign.length) {
    page.append(h("div", { class: "section-title" }, "Collections créées dans Batocera"));
    page.append(h("div", { class: "filters" }, foreign.map((f) => h("span", { class: "chip" }, f.name, h("span", { class: "n" }, fmt(f.games))))));
  }
  page.append(h("div", { id: "colEditor" }));
  main.replaceChildren(page);
}

function editCollection(col, d, isNew = false) {
  const box = $("#colEditor");
  const oldName = isNew || !col.name ? null : col.name;
  const r = col.rules || (col.rules = {});
  r.systems ||= []; r.boards ||= []; r.fields ||= ["name", "family"]; r.genres ||= [];
  if (r.primary_only === undefined) r.primary_only = true;
  const name = h("input", { class: "input", value: col.name || "", placeholder: "Nom affiché dans Batocera" });
  const text = h("input", { class: "input", value: r.text || "", placeholder: "ex. mario   (–kart pour exclure Mario Kart)" });
  const genres = h("input", { class: "input", value: (r.genres || []).join(", "), placeholder: "ex. shoot, plateforme" });
  const count = h("span", { class: "muted" });
  const preview = h("div", { class: "miss-list", style: { marginTop: "12px" } });
  const chipSet = (items, arr, label) => h("div", { class: "filters" }, items.map((it) => {
    const id = typeof it === "string" ? it : it.id;
    const b = h("button", { class: "chip" + (arr.includes(id) ? " on" : "") }, label(it));
    b.onclick = () => { const i = arr.indexOf(id); i >= 0 ? arr.splice(i, 1) : arr.push(id); b.classList.toggle("on"); refresh(); };
    return b;
  }));
  const tog = (key, lbl, help) => { const s = h("div", { class: "switch" + (r[key] ? " on" : "") }); s.onclick = () => { r[key] = !r[key]; s.classList.toggle("on"); refresh(); }; return h("div", { class: "row-line" }, h("div", { class: "l" }, h("b", {}, lbl), h("span", {}, help)), s); };
  let timer = null, seq = 0;
  const refresh = () => {
    r.text = text.value.trim();
    r.genres = genres.value.split(",").map((x) => x.trim()).filter(Boolean);
    clearTimeout(timer);
    timer = setTimeout(async () => {
      const my = ++seq;
      count.textContent = "Calcul…";
      try {
        const p = await api("/api/collections/preview", { rules: r });
        if (my !== seq) return;
        count.textContent = `${plural(p.count, "jeu")}`;
        preview.replaceChildren(...p.games.slice(0, 120).map((g) => h("div", { class: "miss" },
          h("div", { class: "thumb", style: { width: "34px", height: "34px", borderRadius: "7px", overflow: "hidden", background: "var(--placeholder)", flex: "none" } }, g.thumb ? imgEl(mediaUrl(g.system, g.thumb), "ok") : null),
          h("div", { style: { minWidth: 0 } }, h("div", { class: "t" }, g.name), h("div", { class: "s" }, [g.year, g.board].filter(Boolean).join(" · "))),
          h("div", { class: "r" }, h("span", { class: "badge" }, g.system)))));
        if (p.count > 120) preview.append(h("div", { class: "muted", style: { padding: "8px" } }, `… et ${fmt(p.count - 120)} autres`));
      } catch (e) { count.textContent = ""; fail(e); }
    }, 350);
  };
  text.oninput = refresh; genres.oninput = refresh;
  const card = h("div", { class: "card", style: { marginTop: "22px" } },
    h("h3", {}, oldName ? `Modifier « ${oldName} »` : "Nouvelle collection"),
    h("div", { class: "form", style: { marginTop: "12px" } },
      h("div", { class: "field w3" }, h("label", {}, "Nom"), name),
      h("div", { class: "field w3" }, h("label", {}, "Mots du titre"), text),
      h("div", { class: "field w6" }, h("label", {}, "Chercher les mots dans"), chipSet([{ id: "name", l: "Titre" }, { id: "family", l: "Série" }, { id: "genre", l: "Genre" }, { id: "developer", l: "Développeur" }], r.fields, (x) => x.l)),
      h("div", { class: "field w6" }, h("label", {}, "Systèmes ", h("small", {}, "aucun = tous")), chipSet(d.systems, r.systems, (s) => s.name)),
      d.boards.length ? h("div", { class: "field w6" }, h("label", {}, "Cartes arcade ", h("small", {}, "pour regrouper CPS-1/2/3, Neo Geo…")), chipSet(d.boards.map((b) => b.board), r.boards, (b) => `${b} (${d.boards.find((x) => x.board === b).count})`)) : null,
      h("div", { class: "field w6" }, h("label", {}, "Genre contient ", h("small", {}, "séparés par des virgules")), genres)),
    tog("primary_only", "Une seule version par jeu", "N'inclut que la version principale (pas les clones, copies et variantes régionales)"),
    tog("include_hidden", "Inclure les jeux masqués", "Par défaut, les jeux masqués dans Batocera sont exclus"),
    tog("favorites", "Favoris uniquement", "Seulement les jeux marqués comme favoris"),
    h("div", { class: "toolbar", style: { marginTop: "16px" } }, h("b", {}, "Aperçu : "), count, h("div", { class: "grow" }),
      oldName ? h("button", { class: "btn danger", onclick: async () => {
        if (!(await confirmBox("Supprimer la collection ?", `La collection « ${esc(oldName)} » sera retirée de Batocera (les jeux ne sont pas touchés).`, "Supprimer", true))) return;
        try { await api("/api/collections/delete", { name: oldName }); toast("Collection supprimée", "ok"); renderCollections(); } catch (e) { fail(e); }
      } }, icon("trash"), "Supprimer") : null,
      h("button", { class: "btn ghost", onclick: () => box.replaceChildren() }, "Annuler"),
      h("button", { class: "btn primary", onclick: (e) => withLoading(e.currentTarget, async () => {
        r.text = text.value.trim();
        const res = await api("/api/collections/save", { name: name.value.trim(), rules: r, old_name: oldName });
        toast(`Collection enregistrée (${plural(res.count, "jeu")}) — pensez à « Recharger Batocera »`, "ok", 7000);
        renderCollections();
      }) }, icon("check"), "Enregistrer dans Batocera")),
    preview);
  box.replaceChildren(card);
  card.scrollIntoView({ behavior: "smooth", block: "start" });
  refresh();
}

async function drawTrash(card, cfg) {
  let t;
  try { t = await api("/api/trash"); } catch (e) { return fail(e); }
  const line = (title, help, ctrl) => h("div", { class: "row-line" }, h("div", { class: "l" }, h("b", {}, title), help ? h("span", {}, help) : null), ctrl);
  const days = h("input", { class: "input", type: "number", min: 0, value: cfg.trash_days ?? 30, style: { width: "90px" } });
  days.oninput = () => (cfg.trash_days = +days.value);
  const modeSel = h("select", { class: "input", style: { width: "auto" } },
    [["auto", "Automatique (celle du NAS si elle existe)"], ["nas", "Corbeille du NAS"], ["interne", "Corbeille de Retrothèque"]].map(([v, l]) => h("option", { value: v, selected: cfg.trash_mode === v }, l)));
  modeSel.onchange = () => cfg.trash_mode = modeSel.value;
  const used = t.mode === "nas"
    ? h("div", { class: "notice", style: { margin: "6px 0 12px" } }, icon("check"), h("div", { class: "grow" },
      h("b", {}, "Corbeille du NAS active : "), h("span", { class: "mono" }, t.nas), h("br"),
      "Les fichiers supprimés y partent directement et se restaurent depuis le gestionnaire de fichiers du NAS. Sa purge automatique se règle aussi sur le NAS (Synology : Planificateur de tâches → « Corbeille »)."))
    : h("div", { class: "notice warn", style: { margin: "6px 0 12px" } }, h("div", { class: "grow" }, "Corbeille interne : les fichiers sont gardés ", h("b", {}, `${cfg.trash_days || 0} jours`), " puis supprimés automatiquement (0 = jamais)."));
  card.replaceChildren(h("h3", {}, "Corbeille"), h("p", { class: "help" }, "Rien n'est jamais effacé directement : chaque fichier retiré passe d'abord par une corbeille."),
    line("Corbeille utilisée", "", modeSel), used,
    line("Purge automatique de la corbeille interne", "Nombre de jours avant suppression définitive", days));
  if (!t.batches.length) return;
  const total = t.batches.reduce((a, b) => a + b.size, 0);
  card.append(h("div", { class: "section-title" }, `Corbeille interne — ${fmtSize(total)}`),
    h("table", { class: "games-table" }, h("tbody", {}, t.batches.map((b) => h("tr", { class: "row" },
      h("td", {}, new Date(b.date * 1000).toLocaleString("fr-FR")), h("td", { class: "muted" }, b.systems.join(", ")),
      h("td", {}, `${fmt(b.files)} fichiers`), h("td", {}, fmtSize(b.size)),
      h("td", { style: { textAlign: "right", whiteSpace: "nowrap" } },
        h("button", { class: "btn sm", onclick: (e) => withLoading(e.currentTarget, async () => { const r = await api("/api/trash/restore", { id: b.id }); toast(`${fmt(r.restored)} fichiers restaurés${r.skipped ? `, ${r.skipped} déjà présents` : ""}`, "ok"); drawTrash(card, cfg); }) }, icon("history"), "Restaurer"),
        h("button", { class: "btn sm danger", title: "Vider ce lot", onclick: async (e) => {
          if (!(await confirmBox("Vider ce lot ?", t.nas ? "Les fichiers partent dans la corbeille du NAS, où ils restent récupérables." : "Suppression définitive.", "Vider", true))) return;
          await withLoading(e.currentTarget, async () => { await api("/api/trash/purge", { id: b.id }); drawTrash(card, cfg); });
        } }, icon("trash"))))))),
    h("div", { class: "toolbar", style: { marginTop: "10px" } }, h("div", { class: "grow" }), h("button", { class: "btn danger", onclick: async (e) => {
      if (!(await confirmBox("Vider toute la corbeille interne ?", `${fmtSize(total)} — ` + (t.nas ? "les fichiers partent dans la corbeille du NAS, où ils restent récupérables." : "suppression définitive."), "Vider", true))) return;
      await withLoading(e.currentTarget, async () => { await api("/api/trash/purge", { all: true }); toast("Corbeille interne vidée", "ok"); drawTrash(card, cfg); });
    } }, icon("trash"), "Tout vider")));
}

function dndList(arr, label) {
  const box = h("div", { class: "dnd" });
  let dragI = null;
  const draw = () => box.replaceChildren(...arr.map((x, i) => {
    const it = h("div", { class: "dnd-item", draggable: "true" }, h("span", { class: "num" }, i + 1), label(x), h("span", { style: { marginLeft: "auto", color: "var(--muted)" } }, icon("drag")));
    it.ondragstart = () => { dragI = i; it.classList.add("dragging"); };
    it.ondragend = () => it.classList.remove("dragging");
    it.ondragover = (e) => e.preventDefault();
    it.ondrop = (e) => { e.preventDefault(); if (dragI === null || dragI === i) return; const [m] = arr.splice(dragI, 1); arr.splice(i, 0, m); dragI = null; draw(); };
    return it;
  }));
  draw();
  return box;
}

// ============================================================== clavier
document.addEventListener("keydown", (e) => {
  const inField = /INPUT|TEXTAREA|SELECT/.test(document.activeElement?.tagName);
  if (e.key === "/" && !inField) { e.preventDefault(); $("#globalSearch").focus(); }
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); }
  if (e.key === "Escape") {
    if (!$("#modal").hidden) return;
    if (S.jobsOpen) { S.jobsOpen = false; renderJobs(); return; }
    if (S.game) closeDrawer();
  }
  if (S.game && (e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); const b = $(".d-foot .btn.primary"); if (b && !b.disabled) b.click(); }
  if (S.game && e.altKey && (e.key === "ArrowRight" || e.key === "ArrowLeft")) { e.preventDefault(); navGame(e.key === "ArrowRight" ? 1 : -1); }
});

// ============================================================== démarrage
async function refreshState() {
  S.state = await api("/api/state");
  if (!S.config) S.config = (await api("/api/config")).config;
}
(async function init() {
  try { await refreshState(); } catch (e) { fail(e); }
  pollJobs();
  await loadSystems();
  onRoute();
})();

// ------------------------------------------------------------- aperçu en grand au survol (images du scraper)
(() => {
  const PEEK = ".opt.img .ph img, .media-grid img";  // propositions des sources, médias de la fiche
  let box = null, cur = null;
  const hide = () => { cur = null; if (box) box.hidden = true; };
  // l'image survolée peut être retirée de la page (clic, validation) sans événement « mouseout »
  new MutationObserver(() => { if (cur && (!cur.isConnected || !cur.getClientRects().length)) hide(); })
    .observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["class", "hidden"] });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") hide(); }, true);
  window.addEventListener("blur", hide);
  document.addEventListener("mouseover", (e) => {
    const img = e.target.closest?.(PEEK);
    if (!img) return hide();
    cur = img;
    if (!box) {
      box = h("div", { class: "img-peek" }, h("img", {}), h("div", { class: "dim" }));
      document.body.append(box);
    }
    const big = box.querySelector("img"), dim = box.querySelector(".dim");
    big.src = img.src;
    const info = () => {
      const w = big.naturalWidth, hh = big.naturalHeight;
      if (!w) return;
      const g = (a, b) => (b ? g(b, a % b) : a), d = g(w, hh);
      const r = w / hh;
      const simple = w / d <= 32 ? `${w / d}:${hh / d}` : r.toFixed(2) + ":1";
      dim.textContent = `${w} × ${hh} px · ratio ${simple}` + (r > 1.05 ? " (paysage)" : r < 0.95 ? " (portrait)" : " (carré)");
    };
    dim.textContent = "…";
    big.onload = info;
    if (big.complete) info();
    const rc = img.getBoundingClientRect();
    const right = rc.left > innerWidth / 2;
    Object.assign(box.style, right ? { left: "auto", right: innerWidth - rc.left + 12 + "px" } : { right: "auto", left: rc.right + 12 + "px" });
    box.style.top = Math.max(12, Math.min(rc.top - 40, innerHeight * 0.3)) + "px";
    box.hidden = false;
  });
  document.addEventListener("mouseout", (e) => { if (e.target.closest?.(PEEK)) hide(); });
  document.addEventListener("scroll", hide, true);
})();
