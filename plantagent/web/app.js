"use strict";
// All text from the model is put on the page with textContent, never innerHTML.

const $ = (id) => document.getElementById(id);
const el = (tag, cls, text) => {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
};

const S = { name: "Your plant", lastId: 0, tab: "activity", busy: false, state: null, loaded: {} };

const LABELS = {
  birth: "Was born", remember: "Remembered something", diary: "Wrote in the diary", wish: "Made a wish",
  persona: "Changed something about themselves", blocked: "Tried something that isn't allowed",
  thought: "Had a quiet thought", sleep: "Slept", error: "Ran into a problem",
  document: "Was given a document", read: "Read a document", notes: "Made reading notes",
  recall: "Looked back through their memories", pictures: "Looked at pictures",
  wikipedia: "Looked something up on Wikipedia", learn: "Learnt something", senses: "Felt something",
  feelings: "How they feel", project: "Worked on a project", message: "Wrote to you", held: "Held back a message", art: "Drew or looked at a chart", settings: "Settings changed",
  sort: "Sorted their map", window: "Their daily window",
  book: "Books from Project Gutenberg", book_request: "Asked for a book", source: "Read something on Wikisource",
  art_look: "Looked at art", poem: "Read a poem", weather: "Asked about the weather", nature: "Looked at wildlife near home",
  blog: "At their writing desk", blog_review: "You, at the writing desk",
  wish_yes: "You said yes to a wish", wish_not_now: "You said not now to a wish", wish_open: "You reopened a wish", wish_ready: "You said a wish is ready",
};

async function api(path, body) {
  const opts = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  let res;
  try { res = await fetch(path, opts); } catch (e) { throw new Error("Can't reach the plant. Is it running?"); }
  let data = {};
  try { data = await res.json(); } catch (e) { /* keep empty */ }
  if (res.status === 401 && path !== "/api/login") { showLogin(); throw new Error("Please log in."); }
  if (!res.ok) throw new Error(data.message || "Something went wrong.");
  return data;
}

// ---------------------------------------------------------------- time
function parseStamp(t) {
  const m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(t || "");
  return m ? new Date(+m[1], m[2] - 1, +m[3], +m[4], +m[5]) : null;
}
function when(t) {
  const d = parseStamp(t);
  if (!d) return t || "";
  const hm = d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 86400000);
  if (days === 0) return "Today, " + hm;
  if (days === 1) return "Yesterday, " + hm;
  return d.toLocaleDateString([], { day: "numeric", month: "short" }) + ", " + hm;
}

// A day on its own ("2026-12-13"), as a real date: Today, Yesterday or 13 Dec.
function onDay(day) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(day || "");
  if (!m) return day || "";
  const d = new Date(+m[1], +m[2] - 1, +m[3]);
  const days = Math.round((new Date().setHours(0, 0, 0, 0) - d.getTime()) / 86400000);
  if (days === 0) return "today";
  if (days === 1) return "yesterday";
  return d.toLocaleDateString([], { day: "numeric", month: "short" });
}

let toastTimer;
function toast(msg) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.add("show");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => t.classList.remove("show"), 2600);
}

// ---------------------------------------------------------------- login
function showLogin() {
  $("app").hidden = true;
  $("login").hidden = false;
  $("password").focus();
}

$("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("login-error").textContent = "";
  try {
    await api("/api/login", { password: $("password").value });
    $("password").value = "";
    await start();
  } catch (err) { $("login-error").textContent = err.message; }
});

$("btn-logout").addEventListener("click", async () => {
  try { await api("/api/logout", {}); } catch (e) { /* already out */ }
  showLogin();
});

// ---------------------------------------------------------------- header
function renderState(s) {
  S.state = s;
  S.name = s.name;
  $("name").textContent = s.name;
  document.title = s.name;
  let sub = s.variety + ".";
  const f = s.feelings;
  if (s.night) sub += " Asleep.";
  else if (f) sub += " Feeling " + f.mood_word + ", energy " + f.energy_word + ".";
  else if (s.mood) sub += " Feeling " + s.mood + ".";
  if (s.soil && s.soil.fresh) sub += " Soil " + s.soil.word + ", " + s.soil.moisture + "%.";
  $("subtitle").textContent = sub;
  $("avatar").classList.toggle("asleep", !!s.night);
  showUnread(f ? f.unread : 0);
  $("desk-dot").hidden = !s.desk_waiting;
  $("text").placeholder = "Write to " + s.name;
  $("empty-chat").textContent = "Say hello to " + s.name + ". Everything you write here is kept in the chat log.";
  if (s.call_budget > 0) {
    $("usage").hidden = false;
    const pct = Math.min(100, Math.round((s.calls / s.call_budget) * 100));
    document.querySelector("#usage .meter span").style.width = pct + "%";
    document.querySelector("#usage .meter").setAttribute("aria-valuenow", String(pct));
    $("usage-text").textContent = s.calls + " of " + s.call_budget + " calls today";
  } else {
    $("usage").hidden = true;
  }
}
async function refreshState() { renderState(await api("/api/state")); }

// When they have written to you on their own: show it if the chat is on screen, otherwise mark the Chat button.
function chatOnScreen() {
  return !document.hidden && (window.matchMedia("(min-width: 920px)").matches || $("app").dataset.pane === "chat");
}
let showingUnread = false;
function showUnread(n) {
  $("unread").hidden = !n;
  $("unread").textContent = String(n || 0);
  document.title = (n ? "(" + n + ") " : "") + S.name;
  if (!n || S.busy || showingUnread || !chatOnScreen()) return;
  showingUnread = true;
  loadChat().then(() => api("/api/seen", {})).then(() => {
    $("unread").hidden = true;
    document.title = S.name;
  }).catch(() => {}).then(() => { showingUnread = false; });
}

// ---------------------------------------------------------------- chat
function addMessage(role, text, notes, wroteAt) {
  $("empty-chat").hidden = true;
  const m = el("div", "msg " + (role === "user" ? "you" : "plant"));
  if (wroteAt !== undefined) m.appendChild(el("span", "wrote", S.name + " wrote to you" + (wroteAt ? ", " + when(wroteAt) : "")));
  m.appendChild(document.createTextNode(text));
  if (notes && notes.length) {
    const box = el("div", "notes");
    notes.forEach((n) => box.appendChild(el("p", "", n)));
    m.appendChild(box);
  }
  const list = $("messages");
  list.appendChild(m);
  list.scrollTop = list.scrollHeight;
  return m;
}
function addNotice(text) {
  const n = el("p", "notice", text);
  $("messages").appendChild(n);
  $("messages").scrollTop = $("messages").scrollHeight;
  return n;
}

async function loadChat() {
  const { messages } = await api("/api/chat");
  const box = $("messages");
  box.querySelectorAll(".msg, .notice").forEach((n) => n.remove());
  messages.forEach((m) => addMessage(m.role, m.content, null, m.unprompted ? m.t : undefined));
  $("empty-chat").hidden = messages.length > 0;
}

function setBusy(on) {
  S.busy = on;
  $("send").disabled = on;
  $("btn-think").disabled = on;
  $("btn-sleep").disabled = on;
  $("avatar").classList.toggle("thinking", on);
}

let attached = null;  // {name, data}

function isPicture(name) { return /\.(jpe?g|png|gif|webp|heic|heif)$/i.test(name || ""); }

function setAttached(a) {
  attached = a;
  $("attached").hidden = !a;
  $("attached-name").textContent = a ? a.name : "";
  $("send").textContent = a ? (isPicture(a.name) ? "Send picture" : "Send document") : "Send";
}

$("attach").addEventListener("click", () => $("file").click());
$("attached-remove").addEventListener("click", () => { setAttached(null); $("file").value = ""; });
$("file").addEventListener("change", () => {
  const f = $("file").files[0];
  if (!f) return;
  if (f.size > 75000000) { toast("That file is over 75 MB. Try a shorter one."); $("file").value = ""; return; }
  const reader = new FileReader();
  reader.onload = () => {
    const bytes = new Uint8Array(reader.result);
    let bin = "";
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    setAttached({ name: f.name, data: btoa(bin) });
    $("text").focus();
  };
  reader.onerror = () => toast("Couldn't read that file.");
  reader.readAsArrayBuffer(f);
});

$("composer").addEventListener("submit", async (e) => {
  e.preventDefault();
  const box = $("text");
  const text = box.value.trim();
  const doc = attached;
  if ((!text && !doc) || S.busy) return;
  box.value = "";
  autosize();
  addMessage("user", doc ? (text ? text + "\n" : "") + "[shared a " + (isPicture(doc.name) ? "picture" : "document") + ": " + doc.name + "]" : text);
  setAttached(null);
  $("file").value = "";
  setBusy(true);
  const typing = el("p", "soft small", S.name + (doc ? " is reading..." : " is thinking..."));
  $("messages").appendChild(typing);
  $("messages").scrollTop = $("messages").scrollHeight;
  try {
    const out = doc
      ? await api("/api/upload", { name: doc.name, data: doc.data, text })
      : await api("/api/chat", { text });
    typing.remove();
    addMessage("plant", out.reply, out.notes);
    if (out.document && out.document.kind !== "picture") {
      const d = out.document;
      const looks = d.scanned_pages ? " It's scanned, so they'll read its " + d.scanned_pages + " pages first." :
        d.pictures ? " They'll look at its " + d.pictures + " pictures first." : "";
      const skipped = d.pictures_skipped ? " " + d.pictures_skipped + " pictures are in a format they can't open." : "";
      toast((d.parts > 1
        ? "Long book, so it comes in " + d.parts + " parts. " + S.name + " read part 1 and will read the rest on their own, making notes as they go."
        : S.name + " will make reading notes on it in the background.") + looks + skipped);
    }
    if (S.tab === "library") loadLibrary().catch(() => {});
  } catch (err) {
    typing.remove();
    addNotice(err.message + (doc ? " The " + (isPicture(doc.name) ? "picture" : "document") + " wasn't shared. Attach it and try again." : " Your message wasn't saved. Send it again to retry."));
    if (doc) setAttached(doc); else box.value = text;
    if (!doc) autosize();
  }
  setBusy(false);
  refreshState().catch(() => {});
  pollActivity().catch(() => {});
  if (S.tab !== "activity" && S.tab !== "library") refreshTab(S.tab);
});

function autosize() {
  const t = $("text");
  t.style.height = "auto";
  t.style.height = Math.min(t.scrollHeight, 144) + "px";
}
$("text").addEventListener("input", autosize);
$("text").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("composer").requestSubmit();
  }
});

// ---------------------------------------------------------------- inside
function emptyNote(text) { return el("p", "soft empty", text); }

async function loadActivity(first) {
  const out = await api("/api/activity?since=" + (first ? 0 : S.lastId));
  if (out.events.length === 0) return;
  S.lastId = out.last_id;
  const panel = $("panel-activity");
  let ul = panel.querySelector("ul");
  if (!ul) {
    panel.textContent = "";
    ul = el("ul", "vine");
    panel.appendChild(ul);
  }
  out.events.forEach((ev) => {
    const li = el("li", "k-" + ev.kind);
    const what = el("div", "what", ev.kind === "feedback" ? S.name + "'s feedback" : LABELS[ev.kind] || ev.kind);
    what.appendChild(el("span", "time", when(ev.t)));
    li.appendChild(what);
    if (ev.text) li.appendChild(el("p", "says", ev.text));
    ul.insertBefore(li, ul.firstChild);  // newest first
  });
}
function pollActivity() { return loadActivity(false); }

async function loadDiary() {
  const { entries } = await api("/api/diary");
  const p = $("panel-diary");
  p.textContent = "";
  if (!entries.length) { p.appendChild(emptyNote(S.name + " hasn't written in the diary yet. Entries appear after a chat, a quiet moment or sleep.")); return; }
  entries.slice().reverse().forEach((e) => {
    const page = el("div", "page");
    page.appendChild(el("div", "time", when(e.t)));
    page.appendChild(el("div", "text", e.text));
    p.appendChild(page);
  });
}

async function loadMemory() {
  const { items } = await api("/api/memory");
  const p = $("panel-memory");
  p.textContent = "";
  if (!items.length) { p.appendChild(emptyNote(S.name + " hasn't remembered anything yet. Tell them something about you.")); return; }
  try {
    const { text } = await api("/api/timeline");
    if (text) {
      p.appendChild(el("p", "group-title", "The last seven days"));
      text.split("\n").forEach((line) => p.appendChild(el("p", "time", line)));
      p.appendChild(el("p", "group-title", "Everything they remember"));
    }
  } catch (e) { /* the memory list below still shows */ }
  const ul = el("ul", "facts");
  items.slice().reverse().forEach((i) => {
    const li = el("li");
    li.appendChild(el("span", "time", when(i.t)));
    li.appendChild(document.createTextNode(i.text));
    ul.appendChild(li);
  });
  p.appendChild(ul);
}

async function loadNotebook() {
  const { items } = await api("/api/notebook");
  const p = $("panel-notebook");
  p.textContent = "";
  if (!items.length) { p.appendChild(emptyNote(S.name + " hasn't written anything in their learning notebook yet. When they learn something interesting, it goes here.")); return; }
  const ul = el("ul", "facts");
  items.slice().reverse().forEach((i) => {
    const li = el("li");
    li.appendChild(el("span", "time", when(i.t)));
    li.appendChild(document.createTextNode(i.text));
    ul.appendChild(li);
  });
  p.appendChild(ul);
}

async function setWish(id, status, verb) {
  try {
    const out = await api("/api/wishes", { id, status });
    renderWishes(out.items);
    toast(verb);
  } catch (err) { toast(err.message); }
}

function renderWishes(items) {
  const p = $("panel-wishes");
  p.textContent = "";
  const open = items.filter((w) => w.status === "open");
  $("wish-count").hidden = open.length === 0;
  $("wish-count").textContent = String(open.length);
  if (!items.length) { p.appendChild(emptyNote(S.name + " hasn't wished for anything yet. Wishes are things they'd like to be able to do.")); return; }
  const group = (title, list, decided) => {
    if (!list.length) return;
    if (title) p.appendChild(el("p", "group-title", title));
    list.slice().reverse().forEach((w) => {
      const d = el("div", "wish");
      d.appendChild(el("p", "text", w.text));
      const row = el("div", "row");
      if (!decided) {
        const yes = el("button", "yes", "Say yes");
        yes.type = "button";
        yes.addEventListener("click", () => setWish(w.id, "yes", "Said yes"));
        const no = el("button", "", "Not now");
        no.type = "button";
        no.addEventListener("click", () => setWish(w.id, "not_now", "Said not now"));
        row.append(yes, no);
      } else {
        row.appendChild(el("span", "status" + (w.status === "not_now" ? " no" : ""),
          w.status === "ready" ? "Ready for them to use" : w.status === "yes" ? "You said yes" : "You said not now"));
        if (w.status === "yes") {
          const ready = el("button", "", "Mark as ready");
          ready.type = "button";
          ready.addEventListener("click", () => setWish(w.id, "ready", "Marked as ready"));
          row.appendChild(ready);
        }
        const re = el("button", "", "Reopen");
        re.type = "button";
        re.addEventListener("click", () => setWish(w.id, "open", "Reopened"));
        row.appendChild(re);
      }
      d.appendChild(row);
      p.appendChild(d);
    });
  };
  group("", open, false);
  group("Decided", items.filter((w) => w.status !== "open"), true);
}
function notesBox(label, text) {
  const d = el("details", "own-notes");
  d.appendChild(el("summary", "", label));
  d.appendChild(el("p", "text", text));
  return d;
}

async function removeDocument(d) {
  if (!window.confirm("Remove \"" + d.title + "\" from " + S.name + "'s library? Their notes on it go too. This can't be undone.")) return;
  try {
    await api("/api/library/remove", { id: d.id });
    toast("Removed");
    await loadLibrary();
  } catch (err) { toast(err.message); }
}

function windowBox(w) {
  const box = el("div", "about window-box");
  box.appendChild(el("p", "group-title", "Today's window"));
  if (!w.on) { box.appendChild(el("p", "soft small", "The daily window is off. You can turn it on in Settings, under Wikipedia.")); return box; }
  if (w.resting_until) { box.appendChild(el("p", "soft small", S.name + " is resting their window until " + onDay(w.resting_until) + ".")); return box; }
  const t = w.today;
  if (!t) { box.appendChild(el("p", "soft small", "Nothing yet today. The window opens at their first quiet time of the day.")); return box; }
  box.appendChild(el("p", "soft small", "Offered to them once, in their quiet time. Picking none is fine."));
  const offer = (heading, title, line) => {
    const row = el("div", "offer");
    row.appendChild(el("p", "label", heading));
    const tl = el("p", "text", title + (line ? ": " + line : ""));
    row.appendChild(tl);
    if ((t.opened || []).includes(title)) row.appendChild(el("p", "soft small", "They opened this one."));
    box.appendChild(row);
  };
  const offers = t.offers || ["featured", "on_this_day", "random"].filter((k) => t[k]).map((k) => Object.assign({ kind: k }, t[k]));
  const HEADINGS = { featured: "Featured article", random: "A random article", artwork: "An artwork", poem: "A poem",
    nature: "Wildlife seen near home" };
  offers.forEach((o) => {
    if (o.kind === "on_this_day") offer("On this day in " + o.year, o.title, o.text);
    else if (o.kind === "book") offer(o.doc_id ? "A book on their shelf" : "A public-domain book", o.title, o.line);
    else offer(HEADINGS[o.kind] || "An offer", o.title, o.line);
  });
  return box;
}

function shelfRow(a) {
  const row = el("div", "lib");
  const title = el("p", "title");
  const link = el("a", "", a.title);
  link.href = a.url;
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  title.appendChild(link);
  row.appendChild(title);
  const n = a.reads.length;
  row.appendChild(el("p", "time", (n === 1 ? "Read once, " : "Read " + n + " times, last ") + when(a.reads[n - 1])));
  if (a.notes.length) {
    const ul = el("ul", "facts");
    a.notes.slice().reverse().forEach((note) => {
      const li = el("li");
      li.appendChild(el("span", "time", when(note.t)));
      li.appendChild(document.createTextNode(note.text));
      ul.appendChild(li);
    });
    row.appendChild(ul);
  }
  return row;
}

async function loadWikipedia() {
  const { articles, window: w, wikisource } = await api("/api/wikipedia");
  const p = $("panel-wikipedia");
  p.textContent = "";
  if (w) p.appendChild(windowBox(w));
  if (wikisource && wikisource.length) {
    p.appendChild(el("p", "group-title", "From Wikisource"));
    wikisource.forEach((a) => p.appendChild(shelfRow(a)));
    p.appendChild(el("p", "group-title", "From Wikipedia"));
  }
  if (!articles.length) { p.appendChild(emptyNote(S.name + " hasn't read anything on Wikipedia yet. Every article they read is listed here, with their notes.")); return; }
  articles.forEach((a) => p.appendChild(shelfRow(a)));
}

const SVG = "http://www.w3.org/2000/svg";
function svg(tag, attrs, text) {
  const n = document.createElementNS(SVG, tag);
  Object.keys(attrs || {}).forEach((k) => n.setAttribute(k, attrs[k]));
  if (text !== undefined) n.textContent = text;
  return n;
}

// One small line chart: time along the bottom, the lowest and highest values marked at the side.
function lineChart(title, unit, rows, key) {
  const points = rows.filter((r) => typeof r[key] === "number");
  const box = el("div", "chart");
  if (!points.length) return box;
  const last = points[points.length - 1][key];
  box.appendChild(el("p", "label", title + ": " + last.toLocaleString() + unit));
  const W = 600, H = 130, L = 46, R = 8, T = 10, B = 22;
  let lo = Math.min.apply(null, points.map((r) => r[key])), hi = Math.max.apply(null, points.map((r) => r[key]));
  if (hi === lo) { hi += 1; lo -= 1; }
  const t0 = points[0].ts, t1 = points[points.length - 1].ts || t0 + 1;
  const x = (r) => L + (W - L - R) * (t1 === t0 ? 1 : (r.ts - t0) / (t1 - t0));
  const y = (r) => T + (H - T - B) * (1 - (r[key] - lo) / (hi - lo));
  const s = svg("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": title + " over the last two weeks, from " + lo.toLocaleString() + " to " + hi.toLocaleString() + unit });
  s.appendChild(svg("line", { x1: L, y1: T, x2: W - R, y2: T, class: "grid" }));
  s.appendChild(svg("line", { x1: L, y1: H - B, x2: W - R, y2: H - B, class: "grid" }));
  s.appendChild(svg("text", { x: L - 6, y: T + 4, "text-anchor": "end" }, hi.toLocaleString()));
  s.appendChild(svg("text", { x: L - 6, y: H - B + 4, "text-anchor": "end" }, lo.toLocaleString()));
  const day = (ts) => new Date(ts * 1000).toLocaleDateString([], { day: "numeric", month: "short" });
  s.appendChild(svg("text", { x: L, y: H - 5 }, day(t0)));
  s.appendChild(svg("text", { x: W - R, y: H - 5, "text-anchor": "end" }, day(t1)));
  if (points.length > 1) s.appendChild(svg("polyline", { points: points.map((r) => x(r).toFixed(1) + "," + y(r).toFixed(1)).join(" "), class: "line" }));
  s.appendChild(svg("circle", { cx: x(points[points.length - 1]), cy: y(points[points.length - 1]), r: 4, class: "dot" }));
  box.appendChild(s);
  return box;
}

function weatherBox(w) {
  const box = el("div", "about window-box");
  box.appendChild(el("p", "group-title", "Weather"));
  if (!w.on) {
    box.appendChild(el("p", "soft small", w.needs_location
      ? "The weather is on, but it needs your rough location. Add a latitude and longitude in Settings, under Sources."
      : "The weather is off. You can turn it on in Settings, under Sources, with your rough location."));
    return box;
  }
  if (w.reading) {
    box.appendChild(el("p", "text", w.reading.described.charAt(0).toUpperCase() + w.reading.described.slice(1) + "."));
    box.appendChild(el("p", "soft small", "Taken at " + (w.reading.time || "the last hour") + (w.reading.sunrise ? ". Sunrise " + w.reading.sunrise + ", sunset " + w.reading.sunset : "") + ". " + S.name + " is told only when something changes."));
  } else box.appendChild(el("p", "soft small", "No reading yet. The weather is checked once an hour."));
  const credit = el("p", "soft small");
  const link = el("a", "", w.credit.replace(" (CC BY 4.0)", ""));
  link.href = "https://open-meteo.com/";
  link.target = "_blank";
  link.rel = "noopener noreferrer";
  credit.append(link, document.createTextNode(" (CC BY 4.0)"));
  box.appendChild(credit);
  return box;
}

async function loadSoil() {
  const { readings, now, weather } = await api("/api/soil");
  const p = $("panel-soil");
  p.textContent = "";
  if (weather) p.appendChild(weatherBox(weather));
  if (!readings.length) { p.appendChild(emptyNote(now ? "No readings in the last two weeks. Each new reading from the soil sensor is kept here." : S.name + " has no soil sensor connected yet. When they do, every reading is kept here.")); return; }
  const last = readings[readings.length - 1];
  p.appendChild(el("p", "soft small", "Latest reading " + when(last.t) + (now && now.fresh ? ", soil " + now.word : now ? ". The sensor has gone quiet since" : "") + ". " + readings.length + " readings in the last two weeks, kept by the program."));
  p.appendChild(lineChart("Moisture", "%", readings, "moisture"));
  p.appendChild(lineChart("Light", " lux", readings, "light_lux"));
  p.appendChild(lineChart("Soil salts", " µS/cm", readings, "conductivity"));
  p.appendChild(lineChart("Temperature at their roots", " °C", readings, "temperature_c"));
}

function readAsBase64(f) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => {
      const bytes = new Uint8Array(reader.result);
      let bin = "";
      for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
      resolve(btoa(bin));
    };
    reader.onerror = () => reject(new Error("Couldn't read " + f.name + "."));
    reader.readAsArrayBuffer(f);
  });
}

async function addToShelf(files) {
  let done = 0;
  const failed = [];
  for (const f of files) {
    if (f.size > 75000000) { failed.push(f.name + " (over 75 MB)"); continue; }
    toast("Adding " + f.name + " (" + (done + failed.length + 1) + " of " + files.length + ")...");
    try {
      await api("/api/shelf", { name: f.name, data: await readAsBase64(f) });
      done += 1;
    } catch (e) { failed.push(f.name + " (" + e.message + ")"); }
  }
  toast("Added " + done + (done === 1 ? " book" : " books") + " to their shelf" + (failed.length ? ". Not added: " + failed.join("; ") : "."));
  loadLibrary();
}

async function answerBook(r, answer, done) {
  toast(answer === "yes" ? "Fetching " + r.title + "..." : "Saying not now...");
  try { await api("/api/books", { id: r.id, answer }); toast(done); } catch (e) { toast(e.message); }
  loadLibrary();
}

function bookRequests(requests, p) {
  const waiting = requests.filter((r) => r.status === "waiting");
  const answered = requests.filter((r) => r.status !== "waiting").slice(-5).reverse();
  if (!waiting.length && !answered.length) return;
  const box = el("div", "about window-box");
  box.appendChild(el("p", "group-title", "Books they have asked for"));
  if (waiting.length) box.appendChild(el("p", "soft small", "From Project Gutenberg (public domain, free). Say yes and the book goes on their shelf; not now costs nothing."));
  waiting.forEach((r) => {
    const d = el("div", "wish");
    d.appendChild(el("p", "text", r.title + (r.author ? ", by " + r.author : "")));
    d.appendChild(el("p", "time", "Asked " + when(r.asked)));
    const row = el("div", "row");
    const yes = el("button", "yes", "Say yes");
    yes.type = "button";
    yes.addEventListener("click", () => answerBook(r, "yes", "Said yes"));
    const no = el("button", "", "Not now");
    no.type = "button";
    no.addEventListener("click", () => answerBook(r, "not_now", "Said not now"));
    row.append(yes, no);
    d.appendChild(row);
    box.appendChild(d);
  });
  answered.forEach((r) => box.appendChild(el("p", "soft small", r.title + ": " + (r.status === "added" ? "you said yes " + when(r.answered) + ", on their shelf" : "you said not now " + when(r.answered)))));
  p.appendChild(box);
}

async function loadLibrary() {
  const { items, requests } = await api("/api/library");
  const p = $("panel-library");
  p.textContent = "";
  bookRequests(requests || [], p);
  const bar = el("div", "art-bar");
  const pick = document.createElement("input");
  pick.type = "file";
  pick.multiple = true;
  pick.className = "sr";
  pick.accept = ".txt,.md,.markdown,.csv,.json,.html,.htm,.docx,.epub,.pdf";
  pick.addEventListener("change", () => { if (pick.files.length) addToShelf(Array.from(pick.files)); });
  const add = el("button", "", "Add books to their shelf");
  add.type = "button";
  add.addEventListener("click", () => pick.click());
  bar.append(pick, add);
  bar.appendChild(el("p", "soft small", "Books on their shelf aren't read straight away. " + S.name + " sees the list and opens one when they choose."));
  p.appendChild(bar);
  if (!items.length) { p.appendChild(emptyNote("Nothing here yet. Use Attach in the chat to share a document with " + S.name + ", or add books to their shelf.")); return; }
  items.forEach((d) => {
    const row = el("div", "lib");
    row.appendChild(el("p", "title", d.title));
    if (d.source && d.source.name) row.appendChild(el("p", "soft small", "From " + d.source.name + (d.source.author ? ", by " + d.source.author : "")));
    row.appendChild(el("p", "time", when(d.added) + (d.kind === "picture" ? ", a picture you sent" : d.words ? ", about " + d.words.toLocaleString() + " words" : "") + (d.parts > 1 ? ", " + d.parts + " parts" : "")
      + (d.pictures && d.kind !== "picture" ? ", " + d.pictures + " pictures" : "") + (d.scanned_pages ? ", " + d.scanned_pages + " scanned pages" : "")));
    if (d.pictures_todo) row.appendChild(el("p", "summary soft", d.kind === "picture" ? "Looking at it..." : (d.scanned_pages ? (d.pictures ? "Reading scanned pages and pictures" : "Reading scanned pages") : "Looking at pictures") + " (" + d.pictures_todo + " to go)..."));
    else if (d.summary) row.appendChild(el("p", "summary", d.summary));
    else if (d.notes_todo.length) row.appendChild(el("p", "summary soft", "Making reading notes..."));
    if (d.shelved) {
      row.appendChild(el("p", "time", "On their shelf, not opened yet."));
      const ask = el("button", "quiet", "Ask them to read it");
      ask.type = "button";
      ask.addEventListener("click", async () => {
        try { await api("/api/shelf/read", { id: d.id }); toast("Asked them to read it"); loadLibrary(); } catch (e) { toast(e.message); }
      });
      row.appendChild(ask);
    } else if (d.progress) row.appendChild(el("p", "time", "They have " + d.progress + "."));
    if (d.notes) row.appendChild(notesBox("Their notes", d.notes));
    const remove = el("button", "quiet", "Remove");
    remove.type = "button";
    remove.addEventListener("click", () => removeDocument(d));
    row.appendChild(remove);
    p.appendChild(row);
  });
}

let artShowWorkshop = false;

async function loadArt() {
  const data = await api("/api/art");
  const p = $("panel-art");
  p.textContent = "";
  if (!data.available) { p.appendChild(emptyNote("The drawing medium isn't set up yet, so " + S.name + " can't draw. To set it up, open Settings and press Set up drawing under Drawing.")); return; }
  const bar = el("div", "art-bar");
  if (data.easel) bar.appendChild(el("p", "soft small", "On their easel: " + data.easel.subject + " (round " + data.easel.round + " of " + data.easel.rounds + ")" + (data.waiting ? ", " + data.waiting + " waiting" : "")));
  else if (data.waiting) bar.appendChild(el("p", "soft small", data.waiting + " waiting to be drawn"));
  Object.keys(data.sets).forEach((key) => {
    const ws = el("button", "", "Start workshop: " + data.sets[key].toLowerCase());
    ws.type = "button";
    ws.addEventListener("click", async () => {
      try { const r = await api("/api/art/workshop", { set: key }); toast(r.added ? "Started the workshop" : "That workshop is already waiting"); loadArt(); } catch (e) { toast(e.message); }
    });
    bar.appendChild(ws);
  });
  const filter = el("button", "", artShowWorkshop ? "Show drawings" : "Show workshop");
  filter.type = "button";
  filter.addEventListener("click", () => { artShowWorkshop = !artShowWorkshop; loadArt(); });
  bar.appendChild(filter);
  p.appendChild(bar);
  const items = data.items.filter((it) => (it.kind === "workshop") === artShowWorkshop);
  if (!items.length) { p.appendChild(emptyNote(artShowWorkshop ? "No workshop pieces yet." : S.name + " hasn't finished a drawing yet. Their drawings appear here.")); return; }
  const grid = el("div", "art-grid");
  items.forEach((it) => {
    const b = el("button", "art-thumb");
    b.type = "button";
    const img = document.createElement("img");
    img.src = "/api/art/" + encodeURIComponent(it.id) + "/thumb.png";
    img.alt = it.title;
    img.loading = "lazy";
    b.appendChild(img);
    b.appendChild(el("span", "small", it.title));
    b.addEventListener("click", () => openArt(it));
    grid.appendChild(b);
  });
  p.appendChild(grid);
  if (data.style_notes) {
    p.appendChild(el("p", "group-title", "Their style notes"));
    data.style_notes.split("\n").forEach((line) => { if (line.trim()) p.appendChild(el("p", "text", line)); });
    if (data.style_versions.length > 1) {
      const d = document.createElement("details");
      d.appendChild(el("summary", "small", "Earlier versions (" + (data.style_versions.length - 1) + ")"));
      data.style_versions.slice(0, -1).reverse().forEach((v) => {
        d.appendChild(el("p", "time", v.t));
        d.appendChild(el("p", "soft small", v.text));
      });
      p.appendChild(d);
    }
  }
  if (data.lessons) {
    p.appendChild(el("p", "group-title", "Their lessons so far"));
    data.lessons.split("\n").forEach((line) => { if (line.trim()) p.appendChild(el("p", "soft small", line)); });
  }
  if (data.looked && data.looked.length) {
    const d = document.createElement("details");
    d.appendChild(el("summary", "small", "Artworks they have looked at (" + data.looked.length + ")"));
    const ul = el("ul", "facts");
    data.looked.forEach((a) => {
      const li = el("li");
      li.appendChild(el("span", "time", when(a.looks[a.looks.length - 1])));
      li.appendChild(document.createTextNode("\u201c" + a.title + "\u201d, " + a.artist + (a.date ? ", " + a.date : "") + " (" + a.collection + ", " + a.id + ")"));
      ul.appendChild(li);
    });
    d.appendChild(ul);
    p.appendChild(d);
  }
  if (data.techniques.length) {
    p.appendChild(el("p", "group-title", "Their techniques"));
    const ul = el("ul", "facts");
    data.techniques.forEach((t) => {
      const li = el("li");
      li.appendChild(el("span", "time", "used " + t.uses + (t.uses === 1 ? " time" : " times")));
      li.appendChild(document.createTextNode(t.name + (t.description ? ": " + t.description : "")));
      ul.appendChild(li);
    });
    p.appendChild(ul);
  }
}

let artOpener = null;
function closeArt() {
  const v = $("art-viewer");
  if (!v) return;
  v.remove();
  if (artOpener && document.body.contains(artOpener)) artOpener.focus();  // back to the picture you opened
  artOpener = null;
}

function openArt(it) {
  if (!$("art-viewer")) artOpener = document.activeElement;
  const v0 = $("art-viewer");
  if (v0) v0.remove();
  const v = el("div", "art-viewer");
  v.id = "art-viewer";
  v.setAttribute("role", "dialog");
  v.setAttribute("aria-modal", "true");
  v.addEventListener("keydown", (e) => {  // keep the keyboard inside the viewer while it's open
    if (e.key !== "Tab") return;
    const items = Array.from(v.querySelectorAll("button, input")).filter((x) => !x.disabled);
    if (!items.length) return;
    const first = items[0], last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  });
  v.setAttribute("aria-label", it.title);
  const box = el("div", "art-viewer-box");
  const close = el("button", "", "Close");
  close.type = "button";
  close.addEventListener("click", closeArt);
  box.appendChild(close);
  const img = document.createElement("img");
  img.src = "/api/art/" + encodeURIComponent(it.id) + ".png";
  img.alt = it.statement || it.title;
  box.appendChild(img);
  box.appendChild(el("p", "title", it.title));
  const f = it.feelings || {};
  box.appendChild(el("p", "time", "Drawn " + when(it.created) + ", " + it.subject + (it.kind === "workshop" ? ", workshop attempt " + it.attempt : "") + ". Mood " + f.mood + ", energy " + f.energy + ", curiosity " + f.curiosity + "."));
  if (it.statement) box.appendChild(el("p", "text", it.statement));
  if (it.after) {
    const fig = el("div", "after");
    if (it.after.thumb) {
      const ref = document.createElement("img");
      ref.src = "/api/art/" + encodeURIComponent(it.id) + "/after.png";
      ref.alt = "The artwork they drew this after: " + it.after.title;
      fig.appendChild(ref);
    }
    fig.appendChild(el("p", "soft small", "Drawn after an artwork they looked at: \u201c" + it.after.title + "\u201d, " + it.after.artist + (it.after.date ? ", " + it.after.date : "") + " (" + it.after.collection + ")."));
    box.appendChild(fig);
  }
  if (it.reflection) box.appendChild(el("p", "soft small", "Afterwards they wrote: " + it.reflection));
  if (it.rating) box.appendChild(el("p", "soft small", "Their own rating: " + it.rating + " out of 5"));
  if (it.feedback && it.feedback.length) box.appendChild(el("p", "soft small", "Measured: " + it.feedback.join(" ")));
  if (it.judgement) box.appendChild(el("p", "soft small", "Their comparison: " + it.judgement));
  if (it.tags && it.tags.length) box.appendChild(el("p", "soft small", "Tags: " + it.tags.join(", ")));
  if (it.series_comparison) box.appendChild(el("p", "soft small", (it.series && it.series.kind === "study" ? "Comparing the versions" : "Comparing the tries") + ": " + it.series_comparison));
  const rate = el("div", "row");
  rate.appendChild(el("span", "small", "Your rating: "));
  const note = document.createElement("input");
  note.type = "text";
  note.maxLength = 500;
  note.placeholder = "A note, if you like";
  note.value = it.human_note || "";
  [1, 2, 3, 4, 5].forEach((n) => {
    const b = el("button", it.human_rating === n ? "yes" : "", String(n));
    b.type = "button";
    b.setAttribute("aria-label", "Rate " + n + " out of 5");
    b.addEventListener("click", async () => {
      try { await api("/api/art/rate", { id: it.id, rating: n, note: note.value }); it.human_rating = n; it.human_note = note.value; toast("Rated " + n); openArt(it); } catch (e) { toast(e.message); }
    });
    rate.appendChild(b);
  });
  box.appendChild(rate);
  box.appendChild(note);
  const rm = el("button", "", "Remove");
  rm.type = "button";
  rm.addEventListener("click", async () => {
    try { await api("/api/art/remove", { id: it.id }); toast("Removed"); closeArt(); loadArt(); } catch (e) { toast(e.message); }
  });
  box.appendChild(rm);
  v.appendChild(box);
  v.addEventListener("click", (e) => { if (e.target === v) closeArt(); });
  document.body.appendChild(v);
  close.focus();
}

document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeArt(); });

async function loadProjects() {
  const { projects, goals } = await api("/api/projects");
  const p = $("panel-projects");
  p.textContent = "";
  if (!projects.length) p.appendChild(emptyNote(S.name + " hasn't started a project or hobby yet. When they choose something to keep up, it appears here."));
  projects.slice().reverse().forEach((pr) => {
    const box = el("div", "project");
    box.appendChild(el("p", "title", pr.name));
    const season = pr.season ? pr.season[0].toUpperCase() + pr.season.slice(1) : "";
    box.appendChild(el("p", "season", season + (pr.status === "paused" ? " until " + when(pr.paused_until) : "")));
    box.appendChild(el("p", "time", "Started " + when(pr.started) + ", " + pr.notes.length + (pr.notes.length === 1 ? " note" : " notes")));
    const button = (label, act, done) => {
      const btn = el("button", "", label);
      btn.type = "button";
      btn.addEventListener("click", async () => {
        try { await api("/api/projects", { key: pr.key, action: act }); toast(done); loadProjects(); }
        catch (e) { toast(e.message); }
      });
      return btn;
    };
    if (pr.status === "going" || pr.status === "paused") {
      const row = el("div", "buttons");
      row.appendChild(pr.status === "going" ? button("Rest for two weeks", "pause", "Rested for two weeks") : button("Pick up again", "resume", "Picked up again"));
      row.appendChild(button("Keep as a love", "love", "Kept as a love"));
      box.appendChild(row);
    }
    const ul = el("ul", "facts");
    pr.notes.slice().reverse().forEach((n) => {
      const li = el("li");
      li.appendChild(el("span", "time", when(n.t)));
      li.appendChild(document.createTextNode(n.text));
      ul.appendChild(li);
    });
    box.appendChild(ul);
    p.appendChild(box);
  });
  if (goals.length) {
    p.appendChild(el("p", "group-title changed", "How their goals have changed"));
    const ul = el("ul", "facts");
    goals.slice().reverse().forEach((g) => {
      const li = el("li");
      li.appendChild(el("span", "time", when(g.t)));
      li.appendChild(document.createTextNode(g.text));
      ul.appendChild(li);
    });
    p.appendChild(ul);
  }
}

function feelingRow(label, word, n) {
  const row = el("div", "feeling");
  row.appendChild(el("p", "label", label + ": " + word));
  const meter = el("div", "meter");
  meter.setAttribute("role", "progressbar");
  meter.setAttribute("aria-label", label);
  meter.setAttribute("aria-valuemin", "0");
  meter.setAttribute("aria-valuemax", "100");
  meter.setAttribute("aria-valuenow", String(n));
  const bar = el("span");
  bar.style.width = n + "%";
  meter.appendChild(bar);
  row.appendChild(meter);
  return row;
}

async function loadAbout() {
  const a = await api("/api/about");
  const p = $("panel-about");
  p.textContent = "";
  const f = S.state && S.state.feelings;
  if (f) {
    const box = el("div", "about feelings");
    box.appendChild(el("p", "group-title", "How they feel right now"));
    box.appendChild(feelingRow("Mood", f.mood_word, f.mood));
    box.appendChild(feelingRow("Energy", f.energy_word, f.energy));
    box.appendChild(feelingRow("Curiosity", f.curiosity_word, f.curiosity));
    if (f.because.length) box.appendChild(el("p", "soft small", "Lately: " + f.because.join("; ") + "."));
    p.appendChild(box);
  }
  const words = (v) => (Array.isArray(v) ? v.join(", ") : v || "");
  const section = (title, value, first) => {
    if (!words(value)) return;
    const box = el("div", "about");
    box.appendChild(el("p", "group-title", title));
    box.appendChild(el("p", "text", words(value)));
    if (first !== undefined && words(first) && words(first) !== words(value)) box.appendChild(el("p", "soft small", "At first: " + words(first)));
    p.appendChild(box);
  };
  section(a.variety + (a.born ? ", born " + a.born : ""), a.personality, a.at_birth.personality);
  section("How they speak", a.voice, a.at_birth.voice);
  section("Why they chose this plant", a.why_this_plant);
  section("Likes", a.likes, a.at_birth.likes);
  section("Fears", a.fears, a.at_birth.fears);
  section("Their first words", a.first_words);
  if (a.loves && a.loves.length) section("Long-standing loves", a.loves);
  p.appendChild(el("p", "group-title changed", "What they have made their own since"));
  const labels = { mood: "Their own words for their mood", interests: "Interests", goals: "Goals", voice_notes: "Notes on their voice" };
  Object.keys(labels).forEach((k) => {
    const row = el("div", "about");
    row.appendChild(el("p", "label", labels[k]));
    row.appendChild(el("p", "text", a.now[k] || "Nothing yet"));
    if (a.at_birth[k] && a.at_birth[k] !== a.now[k]) row.appendChild(el("p", "soft small", "At first: " + a.at_birth[k]));
    p.appendChild(row);
  });
}

async function loadInterests() {
  const data = await api("/api/interests");
  const p = $("panel-interests");
  p.textContent = "";
  p.appendChild(el("p", "soft small intro", "What " + S.name + " reads, makes and draws, sorted into broad areas once a night. They see the areas in words only, never counts. Move anything that's in the wrong place."));
  const kindName = (k) => { const n = data.kinds[k] || k; return n[0].toUpperCase() + n.slice(1); };
  const item = (it) => {
    const li = el("li", "interest");
    const words = el("div", "words");
    words.appendChild(el("span", "name", it.label));
    const last = it.visits.length ? it.visits[it.visits.length - 1] : it.first_seen;
    words.appendChild(el("span", "time", kindName(it.kind) + ", last " + onDay(last) + (it.sorted_by === "human" ? ", sorted by you" : it.sorted_by === "plant" ? ", sorted by them" : "")));
    li.appendChild(words);
    const id = "move-" + it.key.replace(/[^a-z0-9]+/g, "-");
    const label = el("label", "sr", "Move " + it.label + " to");
    label.htmlFor = id;
    const pick = el("select");
    pick.id = id;
    if (!it.area) { const o = el("option", "", "Move to..."); o.value = ""; pick.appendChild(o); }
    data.names.forEach((n) => { const o = el("option", "", n); o.value = n; if (n === it.area) o.selected = true; pick.appendChild(o); });
    pick.addEventListener("change", async () => {
      if (!pick.value) return;
      try { await api("/api/interests/sort", { key: it.key, area: pick.value }); toast("Moved to " + pick.value); loadInterests(); }
      catch (e) { toast(e.message); }
    });
    li.appendChild(label);
    li.appendChild(pick);
    return li;
  };
  const group = (title, sub, items) => {
    const box = el("section", "area");
    const head = el("div", "area-head");
    head.appendChild(el("h3", "", title));
    head.appendChild(el("p", "soft small", sub));
    box.appendChild(head);
    if (items.length) {
      const ul = el("ul", "interests");
      items.forEach((it) => ul.appendChild(item(it)));
      box.appendChild(ul);
    }
    p.appendChild(box);
  };
  if (data.unsorted.length) group("Not sorted yet", "These are sorted tonight while they sleep.", data.unsorted);
  const nothing = !data.areas.some((a) => a.items.length) && !data.unsorted.length;
  if (nothing) { p.appendChild(emptyNote("Nothing on their map yet. As they read, make and draw, it fills in here.")); return; }
  data.areas.forEach((a) => {
    const band = a.band[0].toUpperCase() + a.band.slice(1);
    group(a.name[0].toUpperCase() + a.name.slice(1), band + (a.days ? ", " + a.days + (a.days === 1 ? " day" : " days") + " in the last month" : ""), a.items);
  });
}

async function loadWishes() { renderWishes((await api("/api/wishes")).items); }

// ---------------------------------------------------------------- settings
function field(f) {
  const id = "set-" + f.key;
  const box = el("div", "field");
  const label = el("label", "", f.label);
  label.htmlFor = id;
  box.appendChild(label);
  let input;
  if (f.kind === "choice") {
    input = document.createElement("select");
    f.options.forEach((o) => {
      const opt = el("option", "", o.label);
      opt.value = o.value;
      if (o.value === f.value) opt.selected = true;
      input.appendChild(opt);
    });
  } else {
    input = document.createElement("input");
    if (f.kind === "int" || f.kind === "optint") {
      input.type = "number";
      input.inputMode = "numeric";
      input.min = String(f.min);
      input.max = String(f.max);
      input.step = "1";
      input.value = f.value;
      if (f.kind === "optint") input.placeholder = "Default";
    } else if (f.kind === "number" || f.kind === "text") {
      input.type = "text";
      input.autocomplete = "off";
      input.spellcheck = false;
      input.value = f.value;
      input.placeholder = f.kind === "number" ? "Not set" : "";
    } else if (f.kind === "model" || f.kind === "url" || f.kind === "address") {
      input.type = f.kind === "url" ? "url" : "text";
      input.autocomplete = "off";
      input.spellcheck = false;
      input.value = f.value;
      if (f.kind === "model") {  // suggestions to pick from, but any model name can be typed
        const list = document.createElement("datalist");
        list.id = id + "-list";
        f.suggestions.forEach((m) => { const o = document.createElement("option"); o.value = m; list.appendChild(o); });
        input.setAttribute("list", list.id);
        box.appendChild(list);
      }
    } else {  // a key: never shown, only whether one is saved
      input.type = "password";
      input.autocomplete = "off";
      input.placeholder = f.saved ? "Saved. Paste a new one to replace it" : "Not set yet";
    }
  }
  input.id = id;
  input.dataset.key = f.key;
  input.dataset.was = f.kind === "secret" ? "" : f.value;
  box.appendChild(input);
  if (f.help) {
    const help = el("p", "soft small", f.help);
    help.id = id + "-help";
    input.setAttribute("aria-describedby", help.id);
    box.appendChild(help);
  }
  return box;
}

let drawingPoll;
async function loadSettings() {
  const data = await api("/api/settings");
  const p = $("settings-body");
  p.textContent = "";
  p.appendChild(el("p", "soft", "Change how " + S.name + " works. Changes are saved in their settings file and take effect after a restart, which takes a few seconds."));
  const form = el("form", "settings");
  data.groups.forEach((g) => {
    const set = el("fieldset", "setting-group");
    set.appendChild(el("legend", "", g.label));
    data.fields.filter((f) => f.group === g.id).forEach((f) => set.appendChild(field(f)));
    if (g.open) { form.appendChild(set); return; }
    const fold = document.createElement("details");  // rarely changed: folded away, one tap to open
    fold.className = "setting-fold";
    fold.appendChild(el("summary", "", g.label));
    fold.appendChild(set);
    form.appendChild(fold);
  });
  const row = el("div", "row");
  const save = el("button", "primary", "Save settings");
  save.type = "submit";
  const restart = el("button", "quiet", "Restart now");
  restart.type = "button";
  restart.hidden = true;
  restart.addEventListener("click", restartNow);
  row.append(save, restart);
  form.appendChild(row);
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const values = {};
    form.querySelectorAll("[data-key]").forEach((i) => { if (i.value !== i.dataset.was) values[i.dataset.key] = i.value; });
    if (!Object.keys(values).length) { toast("Nothing has changed"); return; }
    try {
      const r = await api("/api/settings", { values });
      form.querySelectorAll("[data-key]").forEach((i) => { if (i.type === "password") { if (i.value) i.placeholder = "Saved. Paste a new one to replace it"; i.value = ""; } else i.dataset.was = i.value; });
      toast(r.changed.length ? "Saved. Restart to use the new settings" : "Nothing has changed");
      if (r.changed.length) { restart.hidden = false; restart.focus(); }
    } catch (err) { toast(err.message); }
  });
  p.appendChild(form);

  // the drawing tools
  const draw = el("section", "setting-group");
  draw.appendChild(el("h2", "group-title", "Drawing tools"));
  const status = el("p", "", data.drawing.available ? "Set up and working." : (data.drawing.message || "Not set up yet. Setting them up downloads two free add-ons and takes a few minutes."));
  status.setAttribute("role", "status");
  draw.appendChild(status);
  if (!data.drawing.available) {
    const go = el("button", "quiet", "Set up drawing");
    go.type = "button";
    go.disabled = data.drawing.state === "running";
    go.addEventListener("click", async () => {
      try { const r = await api("/api/settings/drawing", {}); status.textContent = r.message; go.disabled = r.state === "running"; watchDrawing(status, go); } catch (err) { toast(err.message); }
    });
    draw.appendChild(go);
    if (data.drawing.state === "running") watchDrawing(status, go);
  }
  p.appendChild(draw);

  // the password
  const pw = el("form", "setting-group");
  pw.appendChild(el("h2", "group-title", "Web page password"));
  [["pw-current", "Current password", "current-password"], ["pw-new", "New password (at least 8 characters)", "new-password"], ["pw-again", "New password again", "new-password"]].forEach(([id, text, ac]) => {
    const box = el("div", "field");
    const label = el("label", "", text);
    label.htmlFor = id;
    const input = document.createElement("input");
    input.type = "password"; input.id = id; input.autocomplete = ac; input.required = true;
    box.append(label, input);
    pw.appendChild(box);
  });
  const change = el("button", "quiet", "Change password");
  change.type = "submit";
  pw.appendChild(change);
  pw.addEventListener("submit", async (e) => {
    e.preventDefault();
    if ($("pw-new").value !== $("pw-again").value) { toast("The two new passwords don't match. Type them again."); return; }
    try {
      await api("/api/settings/password", { current: $("pw-current").value, new: $("pw-new").value });
      pw.reset();
      toast("Changed the password. Other browsers will need to log in again");
    } catch (err) { toast(err.message); }
  });
  p.appendChild(pw);
}

function watchDrawing(status, button) {
  clearInterval(drawingPoll);
  drawingPoll = setInterval(async () => {
    try {
      const d = (await api("/api/settings")).drawing;
      status.textContent = d.available ? "Set up and working." : d.message;
      if (d.state !== "running") { clearInterval(drawingPoll); button.disabled = false; if (d.available) button.hidden = true; }
    } catch (e) { clearInterval(drawingPoll); }
  }, 5000);
}

async function restartNow() {
  try { await api("/api/restart", {}); } catch (err) { toast(err.message); return; }
  $("restarting").hidden = false;
  await new Promise((r) => setTimeout(r, 3000));
  for (let i = 0; i < 60; i++) {
    try {
      const res = await fetch("/api/state");
      if (res.ok || res.status === 401) { location.reload(); return; }
    } catch (e) { /* still restarting */ }
    await new Promise((r) => setTimeout(r, 2000));
  }
  $("restarting-text").textContent = "PlantBot is taking a while to come back. Reload this page in a minute. If it still doesn't answer, look at the PlantBot window for a message, or start PlantBot again.";
}

// ---------------------------------------------------------------- writing desk
// Their posts, grouped by where each one is, their ideas, and a full-window review for each post: their post on the
// left (as it will look on the blog), your review on the right. Every word they wrote goes in with textContent.
const DESK_GROUPS = [["waiting", "Waiting for you"], ["desk", "On their desk"], ["changes", "Changes asked"],
  ["ready", "Ready to publish"], ["published", "Published"], ["aside", "Set aside"]];
const DESK_STATUS = Object.fromEntries(DESK_GROUPS);
function deskWho(who) {
  return { plant: S.name, plant_notes: S.name + ", after your notes", human: "You" }[who] || who;
}
const desk = { data: null, post: null, editing: false, noteFor: null, opener: null, show: "post" };

function deskThumb(artId) {
  const t = el("span", "thumb");
  if (artId) {
    const img = el("img");
    img.src = "/api/art/" + encodeURIComponent(artId) + "/thumb.png";
    img.alt = "";
    t.appendChild(img);
  }
  return t;
}

function deskWhen(p) {
  if (p.status === "desk") return "Started " + when(p.created);
  if (p.status === "published") return "Published " + when(p.published) + (p.edited_live ? ", with edits not on your blog yet" : "");
  return "Written " + when(p.updated) + (p.live ? ", and an earlier version is on your blog" : "");
}

async function loadDesk() {
  const data = await api("/api/blog");
  desk.data = data;
  const p = $("panel-desk");
  p.textContent = "";
  if (!data.enabled) p.appendChild(el("p", "desk-setup", "The writing desk is off. Turn it on in Settings, under Blog."));
  if (!data.items.length) p.appendChild(emptyNote(S.name + " hasn't written a post yet. When they do, it waits here for you to read. No post goes anywhere until you publish it."));
  DESK_GROUPS.forEach(([key, label]) => {
    const mine = data.items.filter((x) => x.status === key);
    if (!mine.length) return;
    const g = el("section", "desk-group");
    const h = el("h2", "", label);
    if (key === "waiting") h.appendChild(el("span", "dot inline", ""));
    g.appendChild(h);
    mine.forEach((post) => {
      const b = el("button", "post-row");
      b.type = "button";
      b.appendChild(deskThumb(post.thumb));
      const w = el("span");
      w.appendChild(el("span", "t", post.title || post.subject));
      w.appendChild(el("span", "when", deskWhen(post)));
      b.appendChild(w);
      b.addEventListener("click", () => openPost(post.id));
      g.appendChild(b);
    });
    p.appendChild(g);
  });
  if (data.gallery_on || data.gallery.length) deskGallery(p, data);
  p.appendChild(el("hr", "rule"));
  p.appendChild(el("h2", "desk-h", "Their ideas"));
  p.appendChild(el("p", "soft small", "Things they'd like to write about one day. Yours to read; they keep the list."));
  if (!data.ideas.length) p.appendChild(el("p", "soft small", "None yet."));
  else {
    const ul = el("ul", "ideas");
    data.ideas.forEach((i) => { const li = el("li", "", i.text); li.appendChild(el("span", "when", when(i.t))); ul.appendChild(li); });
    p.appendChild(ul);
  }
  if (!data.can_publish) p.appendChild(el("p", "desk-setup", "Add your blog's GitHub details in Settings to publish."));
}

// Their gallery: drawings they share themselves. They go on the blog without a review, so here you can see each one
// and take it down, or put up one that was held because it uses a private word.
function galleryWhen(g, data) {
  if (g.status === "held") return "Held for you: their title or thoughts use one of your private words";
  if (g.online) return "On your blog. Shared " + when(g.shared);
  if (!data.can_publish) return "Shared " + when(g.shared) + ". Goes up once your blog's GitHub details are in Settings";
  return "Shared " + when(g.shared) + ". Going on your blog in a minute or two";
}

function deskGallery(p, data) {
  p.appendChild(el("hr", "rule"));
  p.appendChild(el("h2", "desk-h", "Their gallery"));
  p.appendChild(el("p", "soft small", data.gallery_on
    ? "Drawings they've chosen to share, with their thoughts. They go on your blog by themselves. You can take any of them down."
    : "Their gallery is off in Settings, so these aren't on your blog."));
  if (!data.gallery.length) { p.appendChild(el("p", "soft small", "Nothing shared yet.")); return; }
  data.gallery.forEach((g) => {
    const row = el("div", "gallery-row");
    row.appendChild(deskThumb(g.id));
    const w = el("div");
    w.appendChild(el("span", "t", g.title));
    w.appendChild(el("span", "when", galleryWhen(g, data)));
    if (g.rating) w.appendChild(el("span", "when", "Their own rating: " + g.rating + " out of 5"));
    if (g.thoughts) w.appendChild(el("p", "thoughts", g.thoughts));
    const acts = el("div", "acts");
    const btn = (cls, label, body, ask) => {
      const b = el("button", cls, label);
      b.type = "button";
      b.addEventListener("click", async () => {
        if (ask && !(await confirmIt(...ask))) return;
        try {
          const out = await api("/api/blog/gallery", Object.assign({ id: g.id }, body));
          toast(out.toast);
          loadDesk().catch(() => {});
        } catch (e) { toast(e.message); }
      });
      acts.appendChild(b);
    };
    if (g.status === "held") btn("primary", "Put it up", { action: "show" });
    btn("quiet", "Take down", { action: "remove" }, ["Take this drawing out of their gallery?",
      "\u201C" + g.title + "\u201D comes off your blog. It stays in their sketchbook, and they're told.", "Take down"]);
    w.appendChild(acts);
    row.appendChild(w);
    p.appendChild(row);
  });
}

// ------------------------------------------------ the review window
async function openPost(id) {
  try {
    const data = await api("/api/blog/" + encodeURIComponent(id));
    if (!$("review")) desk.opener = document.activeElement;
    if (!desk.post || desk.post.post.id !== data.post.id) desk.problem = "";
    desk.post = data;
    desk.editing = false;
    desk.noteFor = null;
    desk.show = "post";
    renderReview();
    $("rv-back").focus();
  } catch (e) { toast(e.message); }
}

function closeReview() {
  desk.busy = "";
  desk.problem = "";
  const r = $("review");
  if (r) r.remove();
  desk.post = null;
  if (desk.opener && document.body.contains(desk.opener)) desk.opener.focus();
  desk.opener = null;
  loadDesk().catch(() => {});
}

async function deskAction(body, confirmFirst) {
  if (confirmFirst && !(await confirmIt(...confirmFirst))) return;
  // Publishing talks to GitHub and can take a little while: say so, and keep any problem on screen until the next try.
  const slow = body.action === "publish" || body.action === "unpublish";
  if (slow) {
    if (desk.busy) return;
    desk.busy = body.action;
    desk.problem = "";
    renderReview();
  }
  try {
    const out = await api("/api/blog", Object.assign({ id: desk.post.post.id }, body));
    toast(out.toast);
    desk.data = out.desk;
    if (body.action === "remove") { closeReview(); return; }
    desk.post = out.post;
    desk.editing = false;
    if (slow) desk.busy = "";
    if ($("review")) renderReview();
    refreshState().catch(() => {});
  } catch (e) {
    if (slow) {
      desk.busy = "";
      desk.problem = e.message;
      if ($("review")) renderReview();
    }
    toast(e.message);
  }
}

function confirmIt(title, text, yes) {
  return new Promise((resolve) => {
    const d = document.createElement("dialog");
    d.className = "confirm";
    d.setAttribute("aria-labelledby", "cf-title");
    const h = el("h2", "", title);
    h.id = "cf-title";
    d.appendChild(h);
    d.appendChild(el("p", "soft", text));
    const row = el("div", "row");
    const no = el("button", "quiet", "Not now");
    const ok = el("button", "primary", yes);
    no.type = ok.type = "button";
    row.append(no, ok);
    d.appendChild(row);
    const done = (v) => { d.close(); d.remove(); resolve(v); };
    no.addEventListener("click", () => done(false));
    ok.addEventListener("click", () => done(true));
    d.addEventListener("cancel", (e) => { e.preventDefault(); done(false); });
    ($("review") || document.body).appendChild(d);
    d.showModal();
    no.focus();
  });
}

function reviewShow(which) {
  desk.show = which;
  const split = $("rv-split");
  if (split) split.dataset.show = which;
  document.querySelectorAll("#review .switch button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.show === which)));
}

function renderReview() {
  const d = desk.post, post = d.post;
  let r = $("review");
  if (!r) {
    r = el("div", "review");
    r.id = "review";
    r.setAttribute("role", "dialog");
    r.setAttribute("aria-modal", "true");
    r.setAttribute("aria-labelledby", "rv-title");
    r.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && !r.querySelector("dialog[open]")) { e.preventDefault(); closeReview(); return; }
      if (e.key !== "Tab" || r.querySelector("dialog[open]")) return;
      const items = Array.from(r.querySelectorAll("button, textarea, input, a[href], summary")).filter((x) => !x.disabled && x.offsetParent !== null);
      if (!items.length) return;
      const first = items[0], last = items[items.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    });
    document.body.appendChild(r);
  }
  const keepScroll = [".post-side", ".review-side"].map((s) => (r.querySelector(s) || {}).scrollTop || 0);
  r.textContent = "";
  const top = el("div", "review-top");
  const back = el("button", "quiet", "Back to the writing desk");
  back.type = "button";
  back.id = "rv-back";
  back.addEventListener("click", closeReview);
  const title = el("p", "title", post.title || post.subject);
  title.id = "rv-title";
  top.append(back, title, reviewSteps(post));
  r.appendChild(top);
  const sw = el("div", "switch");
  sw.setAttribute("role", "group");
  sw.setAttribute("aria-label", "Show");
  const flagged = (post.checks || []).length + d.notes.filter((n) => !n.sent).length;
  [["post", S.name + "'s post"], ["review", "Your review" + (flagged ? " (" + flagged + ")" : "")]].forEach(([k, label]) => {
    const b = el("button", "", label);
    b.type = "button";
    b.dataset.show = k;
    b.addEventListener("click", () => reviewShow(k));
    sw.appendChild(b);
  });
  r.appendChild(sw);
  const split = el("div", "split");
  split.id = "rv-split";
  const left = el("div", "post-side");
  left.appendChild(el("p", "side-label", S.name + "'s post, as it will look on your blog"));
  left.appendChild(desk.editing ? editBox(d) : postSheet(d));
  const right = el("aside", "review-side");
  right.setAttribute("aria-label", "Your review");
  reviewSide(d, right);
  split.append(left, right);
  r.appendChild(split);
  reviewShow(desk.show);
  [".post-side", ".review-side"].forEach((s, i) => { r.querySelector(s).scrollTop = keepScroll[i]; });
}

function reviewSteps(post) {
  const s = el("div", "steps");
  s.setAttribute("aria-label", "Where this post is");
  const order = post.status === "aside" ? ["aside"] : ["waiting", "ready", "published"];
  const at = post.status === "desk" || post.status === "changes" ? "waiting" : post.status;
  order.forEach((k, i) => {
    if (i) s.appendChild(el("i"));
    const span = el("span", k === at ? "on" : "", DESK_STATUS[k]);
    if (k === at) span.setAttribute("aria-current", "step");
    s.appendChild(span);
  });
  return s;
}

function runsInto(node, runs) {
  runs.forEach((r) => {
    if (r.t === "link" && /^https?:\/\//.test(r.href || "")) {
      const a = el("a", "", r.text);
      a.href = r.href;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      node.appendChild(a);
    } else if (r.t === "strong" || r.t === "em") node.appendChild(el(r.t, "", r.text));
    else node.appendChild(document.createTextNode(r.text));
  });
}

function postSheet(d) {
  const post = d.post;
  const sheet = el("article", "sheet");
  if (desk.post.post.status === "desk" || desk.post.post.status === "changes") {
    sheet.appendChild(el("p", "soft", post.status === "desk" && !post.versions.length
      ? S.name + " is writing this one now. It comes to Waiting for you when they've done."
      : S.name + " is revising this one now. It comes back to Waiting for you when they've done."));
    if (!post.versions.length) return sheet;
  }
  const h = el("h1", "", post.title || post.subject);
  const last = post.versions[post.versions.length - 1];
  if (last && last.who === "human") h.appendChild(el("span", "edited-tag", "edited by you"));
  sheet.appendChild(h);
  sheet.appendChild(el("p", "byline", "By " + S.name + ", " + (post.published ? when(post.published) : "not published yet")));
  const canNote = ["waiting", "ready"].includes(post.status);
  d.blocks.forEach((b) => {
    if (b.type === "drawing") {
      const f = el("figure");
      if (b.exists) {
        const img = el("img");
        img.src = "/api/art/" + encodeURIComponent(b.id) + ".png";
        img.alt = b.caption || b.title;
        f.appendChild(img);
      } else f.appendChild(el("p", "soft small", "A drawing that's no longer in their sketchbook (" + b.id + "). It won't be shown."));
      if (b.caption) f.appendChild(el("figcaption", "", b.caption));
      sheet.appendChild(f);
      return;
    }
    let node;
    if (b.type === "heading") { node = el(b.level === 2 ? "h2" : "h3", "para"); runsInto(node, b.runs); }
    else if (b.type === "list") {
      node = el("div", "para");
      const list = el(b.ordered ? "ol" : "ul");
      b.items.forEach((it) => { const li = el("li"); runsInto(li, it); list.appendChild(li); });
      node.appendChild(list);
    } else if (b.type === "quote") { node = el("blockquote", "para"); runsInto(node, b.runs); }
    else { node = el("p", "para"); runsInto(node, b.runs); }
    node.id = "para-" + b.para;
    if ((post.checks || []).some((c) => c.para === b.para)) node.classList.add("flagged");
    if (canNote) {
      const count = d.notes.filter((n) => n.para === b.para && !n.sent).length;
      const btn = el("button", "note-btn" + (count ? " has" : "") + (count === 1 ? " one" : ""), count ? String(count) : "+");
      btn.type = "button";
      btn.setAttribute("aria-label", count ? count + (count === 1 ? " note" : " notes") + " on paragraph " + (b.para + 1) + ". Add another" : "Add a note on paragraph " + (b.para + 1));
      btn.addEventListener("click", () => { desk.noteFor = b.para; reviewShow("review"); renderReview(); const t = $("compose"); if (t) t.focus(); });
      node.appendChild(btn);
    }
    sheet.appendChild(node);
  });
  if ((post.sources || []).length) {
    const src = el("div", "sources");
    src.appendChild(el("h2", "", "Where this came from"));
    const ul = el("ul");
    post.sources.forEach((s) => ul.appendChild(el("li", "", s)));
    src.appendChild(ul);
    sheet.appendChild(src);
  }
  sheet.appendChild(el("p", "footer", d.footer));
  return sheet;
}

function editBox(d) {
  const wrap = el("div");
  const label = el("label", "small soft", "Edit the post. The first line is the title. Leave a blank line between paragraphs.");
  label.htmlFor = "rv-edit";
  const ta = el("textarea", "edit-box");
  ta.id = "rv-edit";
  ta.value = d.text;
  const row = el("div", "row end");
  const cancel = el("button", "quiet", "Cancel");
  const save = el("button", "primary", "Save my changes");
  cancel.type = save.type = "button";
  cancel.addEventListener("click", () => { desk.editing = false; renderReview(); });
  save.addEventListener("click", () => deskAction({ action: "edit", text: ta.value }));
  row.append(cancel, save);
  wrap.append(label, ta, row);
  setTimeout(() => ta.focus(), 0);
  return wrap;
}

function jumpTo(para) {
  reviewShow("post");
  const t = para === null ? $("rv-title") : $("para-" + para);
  if (!t) return;
  t.scrollIntoView({ behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
  t.classList.remove("flash");
  void t.offsetWidth;
  t.classList.add("flash");
}

function block(title, extra) {
  const b = el("section", "block");
  const h = el("h3", "", title);
  if (extra) h.appendChild(extra);
  b.appendChild(h);
  return b;
}

function reviewSide(d, s) {
  const post = d.post, st = post.status;
  if (post.note_back) {
    const b = block(S.name + "'s note back");
    b.appendChild(el("p", "note-back", post.note_back));
    s.appendChild(b);
  }
  if (["waiting", "changes", "ready"].includes(st) || (st === "published" && post.edited_live)) {
    const b = block("Things to check");
    if (!(post.checks || []).length) b.appendChild(el("p", "soft small", "Nothing to flag: no private words, long or copied quotes, or senses they don't have."));
    (post.checks || []).forEach((c) => {
      const r = el("button", "check");
      r.type = "button";
      r.appendChild(el("span", "k", c.kind));
      r.appendChild(el("span", "w", c.text + (c.para === null ? " In the title." : " Paragraph " + (c.para + 1) + ".")));
      r.addEventListener("click", () => jumpTo(c.para));
      b.appendChild(r);
    });
    b.appendChild(el("p", "soft small", "Checked for: the private words in Settings, quotes over 25 words, words copied from their library, and senses they don't have. These never stop anything."));
    s.appendChild(b);
  }
  if (["waiting", "ready"].includes(st)) s.appendChild(notesBlock(d));
  s.appendChild(decideBlock(d));
  if (post.versions.length && !["desk", "changes"].includes(st)) {
    s.appendChild(drawingsFold(d));
    const edit = document.createElement("details");
    edit.appendChild(el("summary", "", "Edit it yourself"));
    const ev = el("div");
    ev.appendChild(el("p", "soft small", "For small fixes, like a typo. " + S.name + " is told what you changed, with a short before and after."));
    const eb = el("button", "quiet", "Edit the post");
    eb.type = "button";
    eb.addEventListener("click", () => { desk.editing = true; reviewShow("post"); renderReview(); });
    ev.appendChild(eb);
    edit.appendChild(ev);
    s.appendChild(edit);
  }
  if (post.versions.length) s.appendChild(versionsFold(d));
  s.appendChild(moreFold(d));
}

function notesBlock(d) {
  const unsent = d.notes.filter((n) => !n.sent);
  const b = block("Your notes", el("span", "count small", unsent.length ? unsent.length + (unsent.length === 1 ? " note" : " notes") : ""));
  const ul = el("ul", "notes-list");
  unsent.forEach((nt) => {
    const li = el("li");
    li.appendChild(el("span", "where", nt.para === null ? "The whole post" : "Paragraph " + (nt.para + 1)));
    const text = el("span", "", nt.text);
    li.appendChild(text);
    const acts = el("div", "acts");
    if (nt.para !== null) { const go = el("button", "link", "Show"); go.type = "button"; go.addEventListener("click", () => jumpTo(nt.para)); acts.appendChild(go); }
    const ed = el("button", "link", "Edit");
    ed.type = "button";
    ed.addEventListener("click", () => {
      const ta = el("textarea");
      ta.value = nt.text;
      ta.setAttribute("aria-label", "Edit your note");
      const save = el("button", "quiet", "Save note");
      save.type = "button";
      save.addEventListener("click", () => deskAction({ action: "note_edit", note: nt.id, text: ta.value }));
      text.replaceWith(ta);
      acts.replaceChildren(save);
      ta.focus();
    });
    const del = el("button", "link danger", "Delete");
    del.type = "button";
    del.addEventListener("click", () => deskAction({ action: "note_delete", note: nt.id }));
    acts.append(ed, del);
    li.appendChild(acts);
    ul.appendChild(li);
  });
  b.appendChild(ul);
  const c = el("div", "note-composer");
  const lab = el("label", "small soft", desk.noteFor === null ? "A note on the whole post" : "A note on paragraph " + (desk.noteFor + 1));
  lab.htmlFor = "compose";
  const ta = el("textarea");
  ta.id = "compose";
  ta.maxLength = 1000;
  ta.placeholder = desk.noteFor === null ? "Anything about the post as a whole" : "What would you like them to think about here?";
  const row = el("div", "row end");
  if (desk.noteFor !== null) {
    const whole = el("button", "link", "Make it about the whole post");
    whole.type = "button";
    whole.addEventListener("click", () => { desk.noteFor = null; renderReview(); });
    row.appendChild(whole);
  }
  const add = el("button", "quiet", "Add note");
  add.type = "button";
  add.addEventListener("click", () => {
    if (!ta.value.trim()) { ta.focus(); return; }
    const para = desk.noteFor;
    desk.noteFor = null;
    deskAction({ action: "note_add", para: para, text: ta.value });
  });
  row.appendChild(add);
  c.append(lab, ta, row);
  b.appendChild(c);
  b.appendChild(el("p", "soft small", "Tip: each paragraph in their post has a button for a note on just that paragraph."));
  return b;
}

function decideBlock(d) {
  const post = d.post, st = post.status;
  const b = block("What next");
  const box = el("div", "decide");
  const btn = (cls, label, fn) => { const x = el("button", cls, label); x.type = "button"; x.addEventListener("click", fn); box.appendChild(x); return x; };
  const unsent = d.notes.filter((n) => !n.sent).length;
  const publishText = post.live ? "Update published post" : "Publish";
  const publishAsk = post.live
    ? ["Update the post on your blog?", "Your changes replace what's on the site now.", "Update"]
    : ["Publish this post to your blog?", "\u201C" + post.title + "\u201D goes on your blog for anyone with the address to read.", "Publish"];
  if (desk.busy) {  // publishing or unpublishing: nothing else to press until GitHub has answered
    const words = desk.busy === "unpublish" ? "Taking it off your blog\u2026" : post.live ? "Updating your blog\u2026" : "Publishing\u2026";
    const wait = btn("primary", words, () => {});
    wait.disabled = true;
    box.appendChild(el("p", "soft", "This can take up to a minute. Keep this page open."));
    box.setAttribute("aria-busy", "true");
    b.appendChild(box);
    return b;
  }
  if (desk.problem) {
    const p = el("p", "desk-problem", desk.problem);
    p.setAttribute("role", "alert");
    box.appendChild(p);
  }
  if (st === "waiting") {
    btn("primary", "Approve", () => deskAction({ action: "approve" }));
    const ask = btn("secondary", unsent ? "Ask for changes (" + unsent + (unsent === 1 ? " note)" : " notes)") : "Ask for changes", () => deskAction({ action: "ask" }));
    ask.disabled = !unsent;
    box.appendChild(el("p", "", unsent ? "Your notes go to them together when you ask for changes. They can reply if they'd rather keep something." : "Add notes to ask for changes, or approve it as it is."));
  } else if (st === "desk" || st === "changes") {
    box.appendChild(el("p", "", st === "changes" ? "They're revising this one with your notes. It comes back to Waiting for you when they've done." : "They're writing this one now. It comes to Waiting for you when they've done."));
  } else if (st === "ready") {
    if (d.can_publish) btn("primary", publishText, () => deskAction({ action: "publish" }, publishAsk));
    else box.appendChild(el("p", "desk-setup", "Add your blog's GitHub details in Settings to publish."));
    if (unsent) btn("secondary", "Ask for changes (" + unsent + (unsent === 1 ? " note)" : " notes)"), () => deskAction({ action: "ask" }));
    btn("quiet", "Take back approval", () => deskAction({ action: "unapprove" }));
  } else if (st === "published") {
    if (post.edited_live) {
      if (d.can_publish) btn("primary", "Update published post", () => deskAction({ action: "publish" }, publishAsk));
      else box.appendChild(el("p", "desk-setup", "Add your blog's GitHub details in Settings to update it."));
    } else box.appendChild(el("p", "", "This post is on your blog, as it is here."));
    if (d.site && post.slug) {
      const a = el("a", "", "Open it on your blog");
      a.href = d.site + "/posts/" + encodeURIComponent(post.slug);
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      box.appendChild(a);
    }
  } else if (st === "aside") {
    box.appendChild(el("p", "", "Set aside: kept, and not going out for now."));
    btn("quiet", "Bring it back", () => deskAction({ action: "back" }));
  }
  if (post.live && d.can_publish) btn("quiet", "Unpublish", () => deskAction({ action: "unpublish" }, ["Take this post off your blog?", "It stays on the writing desk, and you can publish it again later.", "Unpublish"]));
  b.appendChild(box);
  return b;
}

function drawingsFold(d) {
  const fold = document.createElement("details");
  fold.appendChild(el("summary", "", "Drawings in this post"));
  const inner = el("div");
  const list = el("ul", "draw-list");
  const figs = d.blocks.filter((b) => b.type === "drawing");
  figs.forEach((b, k) => {
    const li = el("li");
    li.appendChild(deskThumb(b.exists ? b.id : ""));
    li.appendChild(el("span", "small", b.title + (b.caption ? "" : " (no caption yet)")));
    const ctl = el("span", "ctl");
    if (k > 0) {
      const up = el("button", "quiet", "Move up");
      up.type = "button";
      up.setAttribute("aria-label", "Move " + b.title + " up");
      up.addEventListener("click", () => deskAction({ action: "drawing", op: "up", n: k }));
      ctl.appendChild(up);
    }
    const rm = el("button", "quiet", "Take out");
    rm.type = "button";
    rm.setAttribute("aria-label", "Take " + b.title + " out of the post");
    rm.addEventListener("click", () => deskAction({ action: "drawing", op: "remove", n: k }));
    ctl.appendChild(rm);
    li.appendChild(ctl);
    list.appendChild(li);
  });
  if (!figs.length) inner.appendChild(el("p", "soft small", "No drawings in this post."));
  inner.appendChild(list);
  if (figs.length < 6 && d.sketchbook.length) {
    inner.appendChild(el("p", "soft small", "Add one from their sketchbook (up to 6). It goes at the end, and they can write its caption next time they revise."));
    const grid = el("div", "grid-pick");
    d.sketchbook.forEach((sk) => {
      const b = el("button");
      b.type = "button";
      b.setAttribute("aria-label", "Add " + sk.title);
      b.title = sk.title;
      const img = el("img");
      img.src = "/api/art/" + encodeURIComponent(sk.id) + "/thumb.png";
      img.alt = "";
      b.appendChild(img);
      b.addEventListener("click", () => deskAction({ action: "drawing", op: "add", art: sk.id }));
      grid.appendChild(b);
    });
    inner.appendChild(grid);
  } else if (!d.sketchbook.length) inner.appendChild(el("p", "soft small", "Their sketchbook is empty, so there's nothing to add yet."));
  fold.appendChild(inner);
  return fold;
}

function versionsFold(d) {
  const vs = d.versions;
  const fold = document.createElement("details");
  fold.appendChild(el("summary", "", "Versions (" + vs.length + ")"));
  const inner = el("div");
  const list = el("ul", "versions");
  const cmp = el("div");
  vs.slice().reverse().forEach((v) => {
    const li = el("li");
    li.appendChild(el("span", "", deskWho(v.who)));
    li.appendChild(el("span", "soft", when(v.t)));
    if (v.n > 1) {
      const b = el("button", "link", "Compare");
      b.type = "button";
      b.setAttribute("aria-label", "Compare version " + v.n + " with the one before");
      b.addEventListener("click", () => compareVersions(cmp, vs[v.n - 2], v));
      li.appendChild(b);
    }
    list.appendChild(li);
  });
  inner.appendChild(list);
  inner.appendChild(cmp);
  if (vs.length > 1) compareVersions(cmp, vs[vs.length - 2], vs[vs.length - 1]);
  fold.appendChild(inner);
  return fold;
}

function compareVersions(box, a, b) {
  box.textContent = "";
  const split = (t) => (t || "").split(/\n\s*\n/).map((x) => x.trim()).filter(Boolean);
  const x = split(a.body), y = split(b.body);
  const changes = [];
  if (a.title !== b.title) changes.push(["Title: " + a.title, "Title: " + b.title]);
  for (let i = 0; i < Math.max(x.length, y.length) && changes.length < 6; i++) if (x[i] !== y[i]) changes.push([x[i] || "", y[i] || ""]);
  box.appendChild(el("p", "soft small", "Side by side: version " + a.n + " (" + deskWho(a.who) + ") and version " + b.n + " (" + deskWho(b.who) + ")" + (changes.length ? ", where they differ." : ". No differences in the words.")));
  changes.forEach(([before, after]) => {
    const row = el("div", "compare");
    const l = el("div");
    l.appendChild(el("p", "small soft", "Before"));
    l.appendChild(el("del", "", before || "(nothing)"));
    const r = el("div");
    r.appendChild(el("p", "small soft", "After"));
    r.appendChild(el("ins", "", after || "(nothing)"));
    row.append(l, r);
    box.appendChild(row);
  });
}

function moreFold(d) {
  const post = d.post;
  const fold = document.createElement("details");
  fold.appendChild(el("summary", "", post.live ? "Remove" : "Set aside or remove"));
  const inner = el("div", "row");
  if (post.status !== "aside" && !post.live) {
    const sa = el("button", "quiet", "Set aside");
    sa.type = "button";
    sa.addEventListener("click", () => deskAction({ action: "aside" }));
    inner.appendChild(sa);
  }
  const rm = el("button", "quiet danger", "Remove");
  rm.type = "button";
  if (post.live) {
    rm.disabled = true;
    inner.appendChild(el("p", "soft small", "Unpublish it first to take it off your blog, then you can remove it."));
  }
  rm.addEventListener("click", () => deskAction({ action: "remove" }, ["Remove this post?", "It goes from the writing desk for good.", "Remove"]));
  inner.appendChild(rm);
  fold.appendChild(inner);
  return fold;
}

function refreshTab(tab) {
  const fn = { activity: () => loadActivity(false), diary: loadDiary, memory: loadMemory, wishes: loadWishes, projects: loadProjects, art: loadArt, library: loadLibrary, wikipedia: loadWikipedia, soil: loadSoil, notebook: loadNotebook, interests: loadInterests, about: loadAbout, settings: loadSettings, desk: loadDesk }[tab];
  return fn().catch((e) => toast(e.message));
}

// Sections group the pages, so there are fewer things to scan: every page is still one click or tap away.
const GROUPS = {
  activity: ["activity"], mind: ["diary", "memory", "notebook", "interests", "about"], reading: ["library", "wikipedia"],
  making: ["art", "projects", "desk"], wishes: ["wishes"], soil: ["soil"], settings: ["settings"],
};
const lastInGroup = {};
const groupOf = (tab) => Object.keys(GROUPS).find((g) => GROUPS[g].includes(tab));

function selectTab(tab, focus) {
  const group = groupOf(tab) || "activity";
  S.tab = tab;
  lastInGroup[group] = tab;
  document.querySelectorAll(".groups [role=tab]").forEach((b) => {
    const on = b.dataset.group === group;
    b.setAttribute("aria-selected", String(on));
    b.tabIndex = on ? 0 : -1;
  });
  const sub = GROUPS[group];
  $("subtabs").hidden = sub.length < 2;
  document.querySelectorAll("#subtabs [role=tab]").forEach((b) => {
    const mine = sub.includes(b.dataset.tab), on = b.dataset.tab === tab;
    b.hidden = !mine;
    b.setAttribute("aria-selected", String(on));
    b.tabIndex = on ? 0 : -1;
  });
  Object.keys(GROUPS).forEach((g) => GROUPS[g].forEach((t) => {
    const panel = $("panel-" + t);
    panel.hidden = t !== tab;
    // a section with one page is labelled by the section's own tab, since that page's tab is hidden
    panel.setAttribute("aria-labelledby", GROUPS[g].length < 2 ? "grp-" + g : "tab-" + t);
  }));
  if (focus) focus.focus();
  refreshTab(tab);
}

function selectGroup(group, focusIt) {
  const tab = lastInGroup[group] || GROUPS[group][0];
  selectTab(tab, focusIt ? document.querySelector('.groups [data-group="' + group + '"]') : null);
}

// Arrow keys move between tabs in a row, as people expect from tabs; Home and End go to the ends.
function arrowKeys(row, pick) {
  row.addEventListener("keydown", (e) => {
    const tabs = Array.from(row.querySelectorAll("[role=tab]")).filter((b) => !b.hidden);
    const i = tabs.indexOf(document.activeElement);
    if (i < 0) return;
    let j = null;
    if (e.key === "ArrowRight") j = (i + 1) % tabs.length;
    else if (e.key === "ArrowLeft") j = (i - 1 + tabs.length) % tabs.length;
    else if (e.key === "Home") j = 0;
    else if (e.key === "End") j = tabs.length - 1;
    if (j === null) return;
    e.preventDefault();
    pick(tabs[j]);
  });
}
document.querySelectorAll(".groups [role=tab]").forEach((b) => b.addEventListener("click", () => selectGroup(b.dataset.group)));
document.querySelectorAll("#subtabs [role=tab]").forEach((b) => b.addEventListener("click", () => selectTab(b.dataset.tab)));
arrowKeys(document.querySelector(".groups"), (b) => selectGroup(b.dataset.group, true));
arrowKeys($("subtabs"), (b) => selectTab(b.dataset.tab, b));

document.querySelectorAll(".nav button").forEach((b) => b.addEventListener("click", () => {
  $("app").dataset.pane = b.dataset.pane;
  if (S.state && S.state.feelings) showUnread(S.state.feelings.unread);
  document.querySelectorAll(".nav button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
}));

async function action(path, doing, done) {
  if (S.busy) return;
  setBusy(true);
  toast(doing);
  try {
    await api(path, {});
    toast(done);
  } catch (err) { toast(err.message); }
  setBusy(false);
  refreshState().catch(() => {});
  pollActivity().catch(() => {});
  if (S.tab !== "activity") refreshTab(S.tab);
}
$("btn-think").addEventListener("click", () => action("/api/think", S.name + " is having a quiet moment...", "Quiet moment done"));
$("btn-sleep").addEventListener("click", () => action("/api/sleep", S.name + " is going to sleep...", "Slept"));

// ---------------------------------------------------------------- start
let pollTimer;
async function start() {
  try {
    await refreshState();
  } catch (e) { return; }  // not logged in: api() already showed the login
  $("login").hidden = true;
  $("app").hidden = false;
  S.lastId = 0;
  $("panel-activity").textContent = "";
  await Promise.all([loadChat(), loadActivity(true), loadWishes()]).catch((e) => toast(e.message));
  if (!$("panel-activity").querySelector("ul")) $("panel-activity").appendChild(emptyNote("Nothing has happened yet."));
  clearInterval(pollTimer);
  pollTimer = setInterval(() => {
    if (document.hidden || $("app").hidden) return;
    pollActivity().catch(() => {});
    if (!S.busy) refreshState().catch(() => {});
  }, 5000);
}

start();
