"use strict";

/* ---------- helpers ---------- */
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const store = {
  get(k, d) { try { const v = localStorage.getItem("sb." + k); return v ? JSON.parse(v) : d; } catch { return d; } },
  set(k, v) { try { localStorage.setItem("sb." + k, JSON.stringify(v)); } catch { /* storage unavailable */ } },
};
const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

let toastTimer;
function toast(msg, isError = false) {
  const t = $("#toast");
  t.textContent = msg;
  t.className = "toast show" + (isError ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => (t.className = "toast"), isError ? 6000 : 2200);
}

function apiError(r, data) {
  const e = new Error(typeof data.detail === "string" ? data.detail : "Something went wrong. Check your input and try again.");
  e.status = r.status;
  return e;
}
async function postJSON(url, body) {
  let r;
  try { r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }); }
  catch { throw new Error("Can't reach Study Buddy. Make sure the black window is still open."); }
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw apiError(r, data);
  return data;
}
function handleErr(e) {
  toast(e.message, true);
  if (e.status === 503) show("setup");
}

/* Stream server-sent events from a POST; calls onText for each piece. */
async function streamPost(url, body, onText, signal) {
  let r;
  try { r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal }); }
  catch (e) { if (e.name === "AbortError") throw e; throw new Error("Can't reach Study Buddy. Make sure the black window is still open."); }
  if (!r.ok) throw apiError(r, await r.json().catch(() => ({})));
  const reader = r.body.getReader();
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    let i;
    while ((i = buf.indexOf("\n\n")) !== -1) {
      const line = buf.slice(0, i).trim();
      buf = buf.slice(i + 2);
      if (!line.startsWith("data:")) continue;
      const evt = JSON.parse(line.slice(5));
      if (evt.error) throw new Error(evt.error);
      if (evt.t) onText(evt.t);
    }
  }
}

/* Small, safe Markdown renderer: escapes everything first. */
function md(src) {
  const blocks = [];
  let t = src.replace(/```[\w-]*\n?([\s\S]*?)(```|$)/g, (_, code) => {
    blocks.push(`<pre><code>${esc(code.replace(/\n$/, ""))}</code></pre>`);
    return `\u0000${blocks.length - 1}\u0000`;
  });
  t = esc(t);
  const inline = (s) => s
    .replace(/`([^`]+)`/g, "<code>$1</code>")
    .replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*\n]+)\*/g, "$1<em>$2</em>");
  const out = [];
  let para = [], list = null;
  const flushPara = () => { if (para.length) { out.push(`<p>${inline(para.join(" "))}</p>`); para = []; } };
  const flushList = () => { if (list) { out.push(`<${list.tag}>${list.items.map((i) => `<li>${inline(i)}</li>`).join("")}</${list.tag}>`); list = null; } };
  for (const line of t.split("\n")) {
    let m;
    if (/^\u0000\d+\u0000$/.test(line.trim())) { flushPara(); flushList(); out.push(line.trim()); }
    else if ((m = line.match(/^(#{1,4})\s+(.*)/))) { flushPara(); flushList(); const n = Math.min(4, Math.max(2, m[1].length + 1)); out.push(`<h${n}>${inline(m[2])}</h${n}>`); }
    else if ((m = line.match(/^\s*[-*]\s+(.*)/))) { flushPara(); if (!list || list.tag !== "ul") { flushList(); list = { tag: "ul", items: [] }; } list.items.push(m[1]); }
    else if ((m = line.match(/^\s*\d+[.)]\s+(.*)/))) { flushPara(); if (!list || list.tag !== "ol") { flushList(); list = { tag: "ol", items: [] }; } list.items.push(m[1]); }
    else if (!line.trim()) { flushPara(); flushList(); }
    else { flushList(); para.push(line.trim()); }
  }
  flushPara(); flushList();
  return out.join("\n").replace(/\u0000(\d+)\u0000/g, (_, i) => blocks[i]);
}

function setBusy(btn, busy, idle, working) { btn.disabled = busy; btn.textContent = busy ? working : idle; }

/* ---------- views, theme ---------- */
const VIEWS = ["home", "ask", "notes", "quiz", "cards", "setup"];
function show(view) {
  if (!VIEWS.includes(view)) view = "home";
  VIEWS.forEach((v) => { $(`#view-${v}`).hidden = v !== view; });
  $$(".nav-btn[data-view]").forEach((b) => {
    if (b.dataset.view === view) b.setAttribute("aria-current", "page"); else b.removeAttribute("aria-current");
  });
  document.body.dataset.view = view;
  if (location.hash !== "#" + view) history.replaceState(null, "", "#" + view);
  if (view === "home") renderHome();
  window.scrollTo({ top: 0 });
}
$$("[data-view]").forEach((b) => b.addEventListener("click", () => show(b.dataset.view)));
window.addEventListener("hashchange", () => show(location.hash.slice(1)));

$("#theme").addEventListener("click", () => {
  const root = document.documentElement;
  const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "light" : "dark";
  store.set("theme", root.dataset.theme);
});

/* ---------- daily stats and streak ---------- */
const dayKey = (d = new Date()) => d.toLocaleDateString("en-CA");
let stats = store.get("stats", {});
function bump(key) {
  const k = dayKey();
  stats[k] = stats[k] || { focus: 0, right: 0, known: 0 };
  stats[k][key] += 1;
  store.set("stats", stats);
  renderStats();
}
function streak() {
  const active = (k) => { const e = stats[k]; return !!e && (e.focus || e.right || e.known) > 0; };
  const d = new Date();
  if (!active(dayKey(d))) d.setDate(d.getDate() - 1);
  let n = 0;
  while (active(dayKey(d))) { n += 1; d.setDate(d.getDate() - 1); }
  return n;
}
function renderStats() {
  const t = stats[dayKey()] || { focus: 0, right: 0, known: 0 };
  $("#st-focus").textContent = t.focus; $("#st-right").textContent = t.right;
  $("#st-known").textContent = t.known; $("#st-streak").textContent = streak();
}

/* ---------- focus timer ---------- */
let tTotal = 25 * 60, tLeft = tTotal, tLabel = "Focus", tHandle = null, tEnd = 0;
const fmt = (s) => `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
function drawTimer() {
  $("#timer-time").textContent = fmt(tLeft);
  $("#timer-label").textContent = tLabel;
  $("#panel-timer").classList.toggle("running", !!tHandle);
  $("#timer-toggle").textContent = tHandle ? "Pause" : "Start";
  $$(".preset").forEach((b) => b.setAttribute("aria-pressed", String(+b.dataset.min * 60 === tTotal)));
  document.title = tHandle ? `${fmt(tLeft)} ${tLabel}` : "Study Buddy | Mikasa Labs";
}
function stopTimer() { clearInterval(tHandle); tHandle = null; }
function setPreset(min, label) { stopTimer(); tTotal = min * 60; tLeft = tTotal; tLabel = label; drawTimer(); }
function startTimer(min, label) {
  if (min) setPreset(min, label);
  if (!tHandle) { tEnd = Date.now() + tLeft * 1000; tHandle = setInterval(tick, 500); }
  drawTimer();
}
function tick() {
  tLeft = Math.max(0, Math.round((tEnd - Date.now()) / 1000));
  if (tLeft === 0) {
    stopTimer();
    if (tLabel !== "Break") { bump("focus"); toast("Focus session done. Take a short break."); }
    else toast("Break over. Ready for another round?");
    tLeft = tTotal;
  }
  drawTimer();
}
$("#timer-toggle").addEventListener("click", () => { if (tHandle) { stopTimer(); drawTimer(); } else startTimer(); });
$("#timer-reset").addEventListener("click", () => { stopTimer(); tLeft = tTotal; drawTimer(); });
$$(".preset").forEach((b) => b.addEventListener("click", () => setPreset(+b.dataset.min, b.dataset.label)));

/* ---------- plan checklist ---------- */
let plan = store.get("plan", []);
function renderPlan() {
  $("#plan-list").innerHTML = plan.map((t) => `<li class="${t.done ? "done" : ""}"><label><input type="checkbox" data-id="${t.id}" ${t.done ? "checked" : ""}><span>${esc(t.text)}</span></label><button class="plan-del" data-del="${t.id}" aria-label="Delete task">&times;</button></li>`).join("");
  $("#plan-clear").hidden = !plan.some((t) => t.done);
  $$("#plan-list input").forEach((c) => c.addEventListener("change", () => { plan.find((t) => t.id === c.dataset.id).done = c.checked; store.set("plan", plan); renderPlan(); }));
  $$("#plan-list [data-del]").forEach((b) => b.addEventListener("click", () => { plan = plan.filter((t) => t.id !== b.dataset.del); store.set("plan", plan); renderPlan(); }));
}
$("#plan-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = $("#plan-input").value.trim();
  if (!text || plan.length >= 30) return;
  plan.push({ id: String(Date.now()) + Math.random().toString(36).slice(2, 6), text, done: false });
  store.set("plan", plan); $("#plan-input").value = ""; renderPlan();
});
$("#plan-clear").addEventListener("click", () => { plan = plan.filter((t) => !t.done); store.set("plan", plan); renderPlan(); });

/* ---------- ask (chat) ---------- */
const SUGGESTIONS = [
  "Explain photosynthesis like I'm 12",
  "Why does compound interest grow so fast?",
  "Help me understand recursion with an example",
  "What caused World War I?",
];
let chat = store.get("chat", []);
let chatAbort = null;
const chatEl = $("#chat"), chatInput = $("#chat-input"), chatSend = $("#chat-send");

function renderEmpty() {
  chatEl.innerHTML = `<div class="empty"><h2>What are you stuck on?</h2><p>Ask a question, paste a problem, or try one of these. I'll explain it step by step and check you've got it.</p><div class="chips">${SUGGESTIONS.map((s) => `<button type="button" class="chip">${esc(s)}</button>`).join("")}</div></div>`;
  $$(".chip", chatEl).forEach((c) => c.addEventListener("click", () => sendChat(c.textContent)));
}
function addMsg(role, content) {
  const d = document.createElement("div");
  d.className = `msg ${role}` + (role === "assistant" ? " prose" : "");
  if (role === "assistant") d.innerHTML = md(content); else d.textContent = content;
  chatEl.appendChild(d);
  return d;
}
function addActions(el, text) {
  $$(".msg-actions").forEach((x) => x.remove());
  const d = document.createElement("div");
  d.className = "msg-actions";
  d.innerHTML = '<button type="button" class="chip">Copy</button><button type="button" class="chip">Quiz me on this</button><button type="button" class="chip">Make flashcards</button>';
  d.children[0].onclick = async () => { try { await navigator.clipboard.writeText(text); toast("Copied."); } catch { toast("Couldn't copy. Select the text instead.", true); } };
  d.children[1].onclick = () => sendTo("quiz", text);
  d.children[2].onclick = () => sendTo("cards", text);
  el.after(d);
}
function renderChat() {
  chatEl.innerHTML = "";
  if (!chat.length) return renderEmpty();
  let last = null;
  chat.forEach((m) => { last = addMsg(m.role, m.content); });
  if (chat.at(-1).role === "assistant") addActions(last, chat.at(-1).content);
}
function scrollEnd() { window.scrollTo({ top: document.body.scrollHeight }); }

async function sendChat(text) {
  text = text.trim();
  if (!text || chatAbort) return;
  show("ask");
  const errBox = $("#chat-error");
  errBox.hidden = true;
  if (!chat.length) chatEl.innerHTML = "";
  $$(".msg-actions").forEach((x) => x.remove());
  chat.push({ role: "user", content: text });
  const userEl = addMsg("user", text);
  chatInput.value = ""; autoGrow();
  const body = addMsg("assistant", "");
  body.classList.add("typing");
  chatAbort = new AbortController();
  chatSend.textContent = "Stop";
  let acc = "", failure = null;
  scrollEnd();
  try {
    await streamPost("/api/chat", { messages: chat.slice(-30) }, (t) => { acc += t; body.innerHTML = md(acc); scrollEnd(); }, chatAbort.signal);
  } catch (e) {
    if (e.name !== "AbortError") failure = e;
  } finally {
    body.classList.remove("typing");
    if (acc) {
      chat.push({ role: "assistant", content: acc });
      if (!failure) addActions(body, acc);
    } else {
      // Nothing came back: undo the question so history stays valid, and return the text to edit.
      chat.pop(); userEl.remove(); body.remove();
      chatInput.value = text; autoGrow();
      if (!chat.length) renderEmpty();
    }
    if (failure) {
      errBox.textContent = failure.message; errBox.hidden = false;
      if (failure.status === 503) show("setup");
    }
    store.set("chat", chat.slice(-60));
    chatAbort = null; chatSend.textContent = "Send";
  }
}
function autoGrow() { chatInput.style.height = "auto"; chatInput.style.height = Math.min(chatInput.scrollHeight, 200) + "px"; }
chatInput.addEventListener("input", autoGrow);
chatInput.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#chat-form").requestSubmit(); } });
$("#chat-form").addEventListener("submit", (e) => { e.preventDefault(); if (chatAbort) chatAbort.abort(); else sendChat(chatInput.value); });
$("#chat-new").addEventListener("click", () => { if (chatAbort) chatAbort.abort(); chat = []; store.set("chat", chat); renderChat(); chatInput.focus(); });

/* ---------- quiz ---------- */
let quiz = store.get("quiz", null); // { items, i, score, picked }
if (!quiz || !Array.isArray(quiz.items) || !quiz.items.length || !quiz.items.every((x) => x && Array.isArray(x.options) && x.options.length === 4)) quiz = null;
const quizSetup = $("#quiz-setup"), quizPlay = $("#quiz-play");
const isPicked = () => quiz.picked !== null && quiz.picked !== undefined;

function renderQuiz() {
  if (!quiz) { quizSetup.hidden = false; quizPlay.hidden = true; return; }
  quizSetup.hidden = true; quizPlay.hidden = false;
  const n = quiz.items.length;
  if (quiz.i >= n) {
    const pct = Math.round((quiz.score / n) * 100);
    const line = pct >= 80 ? "Strong result. Try a harder set." : pct >= 50 ? "Solid base. Review the ones you missed." : "Good start. Run it again after a revision pass.";
    quizPlay.innerHTML = `<p class="meta">Finished</p><p class="score">${quiz.score}<small> out of ${n}</small></p><p>${line}</p><div class="actions"><button class="btn primary" id="q-again">Retry this quiz</button><button class="btn" id="q-new">New quiz</button></div>`;
    $("#q-again").onclick = () => { quiz = { ...quiz, i: 0, score: 0, picked: null }; store.set("quiz", quiz); renderQuiz(); };
    $("#q-new").onclick = () => { quiz = null; store.set("quiz", null); renderQuiz(); };
    return;
  }
  const it = quiz.items[quiz.i], answered = isPicked();
  const opts = it.options.map((o, k) => {
    const cls = answered ? (k === it.answer ? "right" : k === quiz.picked ? "wrong" : "") : "";
    return `<button class="opt ${cls}" data-k="${k}" ${answered ? "disabled" : ""}><span class="key">${"ABCD"[k]}</span><span>${esc(o)}</span></button>`;
  }).join("");
  const verdict = answered ? `<p class="explain"><strong>${quiz.picked === it.answer ? "Correct." : "Not quite."}</strong> ${esc(it.explanation)}</p>` : "";
  quizPlay.innerHTML = `<div class="progress" aria-hidden="true"><span style="width:${(quiz.i / n) * 100}%"></span></div><p class="meta">Question ${quiz.i + 1} of ${n}</p><h2 class="q">${esc(it.question)}</h2><div class="opts">${opts}</div>${verdict}<div class="actions">${answered ? `<button class="btn primary" id="q-next">${quiz.i + 1 === n ? "See score" : "Next question"}</button>` : ""}<button class="btn ghost" id="q-quit">End quiz</button></div><p class="kbd">Keys: 1 to 4 to answer, Enter for next.</p>`;
  $$(".opt", quizPlay).forEach((b) => (b.onclick = () => pickAnswer(+b.dataset.k)));
  const next = $("#q-next"); if (next) { next.onclick = nextQuestion; next.focus(); }
  $("#q-quit").onclick = () => { quiz = null; store.set("quiz", null); renderQuiz(); };
}
function pickAnswer(k) {
  if (!quiz || quiz.i >= quiz.items.length || isPicked()) return;
  quiz.picked = k;
  if (k === quiz.items[quiz.i].answer) { quiz.score += 1; bump("right"); }
  store.set("quiz", quiz); renderQuiz();
}
function nextQuestion() { quiz.i += 1; quiz.picked = null; store.set("quiz", quiz); renderQuiz(); }

$("#quiz-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = e.submitter || $("#quiz-form button[type=submit]");
  setBusy(btn, true, "Generate quiz", "Writing questions...");
  try {
    const { questions } = await postJSON("/api/quiz", { source: $("#quiz-source").value, count: +$("#quiz-count").value, difficulty: $("#quiz-diff").value });
    quiz = { items: questions, i: 0, score: 0, picked: null };
    store.set("quiz", quiz); renderQuiz();
  } catch (err) { handleErr(err); }
  finally { setBusy(btn, false, "Generate quiz", ""); }
});

/* ---------- flashcards ---------- */
let deck = store.get("deck", null); // { cards:[{q,a,known}], i, flipped }
if (!deck || !Array.isArray(deck.cards) || !deck.cards.length || !deck.cards[deck.i]) deck = null;
const cardsSetup = $("#cards-setup"), cardsPlay = $("#cards-play");
const saveDeck = () => store.set("deck", deck);

function renderDeck() {
  const has = !!deck;
  cardsSetup.hidden = has; cardsPlay.hidden = !has;
  $("#cards-new").hidden = !has; $("#cards-export").hidden = !has;
  if (!has) return;
  const n = deck.cards.length, c = deck.cards[deck.i], known = deck.cards.filter((x) => x.known).length;
  cardsPlay.innerHTML = `
    <p class="tally"><span>Card ${deck.i + 1} of ${n}</span><span>Known ${known}</span><span>Still learning ${n - known}</span></p>
    <div class="stage"><button class="card-flip ${deck.flipped ? "flipped" : ""}" id="card" aria-label="Flashcard. Press to flip." aria-pressed="${deck.flipped}">
      <span class="face front"><span class="side-tag">Question</span><span class="text">${esc(c.q)}</span></span>
      <span class="face back"><span class="side-tag">Answer</span><span class="text">${esc(c.a)}</span></span>
    </button></div>
    <div class="actions">
      <button class="btn" id="d-prev" ${deck.i === 0 ? "disabled" : ""}>Previous</button>
      <button class="btn" id="d-again">Still learning</button>
      <button class="btn primary" id="d-known">I know this</button>
      <button class="btn" id="d-next" ${deck.i === n - 1 ? "disabled" : ""}>Next</button>
    </div>
    <p class="kbd">Keys: Space to flip, arrow keys to move, K for known, L for still learning.</p>`;
  $("#card").onclick = flip;
  $("#d-prev").onclick = () => go(-1); $("#d-next").onclick = () => go(1);
  $("#d-known").onclick = () => mark(true); $("#d-again").onclick = () => mark(false);
}
function flip() { deck.flipped = !deck.flipped; saveDeck(); $("#card").classList.toggle("flipped", deck.flipped); $("#card").setAttribute("aria-pressed", deck.flipped); }
function go(d) { const j = deck.i + d; if (j < 0 || j >= deck.cards.length) return; deck.i = j; deck.flipped = false; saveDeck(); renderDeck(); }
function mark(known) {
  const c = deck.cards[deck.i];
  if (known && !c.known) bump("known");
  c.known = known; saveDeck();
  if (deck.i < deck.cards.length - 1) go(1); else { renderDeck(); toast("That's the last card."); }
}

$("#cards-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = e.submitter || $("#cards-form button[type=submit]");
  setBusy(btn, true, "Make flashcards", "Writing cards...");
  try {
    const { cards } = await postJSON("/api/flashcards", { source: $("#cards-source").value, count: +$("#cards-count").value });
    deck = { cards: cards.map((c) => ({ ...c, known: false })), i: 0, flipped: false };
    saveDeck(); renderDeck();
  } catch (err) { handleErr(err); }
  finally { setBusy(btn, false, "Make flashcards", ""); }
});
$("#cards-new").addEventListener("click", () => { deck = null; saveDeck(); renderDeck(); });
$("#cards-export").addEventListener("click", () => {
  const q = (s) => `"${s.replace(/"/g, '""')}"`;
  const csv = deck.cards.map((c) => `${q(c.q)},${q(c.a)}`).join("\r\n");
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["\ufeff" + csv], { type: "text/csv;charset=utf-8" }));
  a.download = "flashcards.csv"; a.click(); URL.revokeObjectURL(a.href);
  toast("Saved flashcards.csv. It imports straight into Anki.");
});

/* ---------- send material between tools ---------- */
function sendTo(kind, text) {
  const src = text.slice(0, 30000);
  if (kind === "quiz") {
    if (quiz && quiz.i < quiz.items.length && !confirm("Replace the quiz you're in the middle of?")) return;
    quiz = null; store.set("quiz", null); renderQuiz();
    $("#quiz-source").value = src; show("quiz"); $("#quiz-source").focus();
  } else {
    if (deck && !confirm("Replace your current flashcards?")) return;
    deck = null; saveDeck(); renderDeck();
    $("#cards-source").value = src; show("cards"); $("#cards-source").focus();
  }
}

/* ---------- notes ---------- */
let sheetText = "";
$("#notes-file").addEventListener("change", async (e) => {
  const f = e.target.files[0]; if (!f) return;
  if (f.size > 1_000_000) return toast("That file is too large. Use one under 1 MB.", true);
  $("#notes-input").value = (await f.text()).slice(0, 30000);
  e.target.value = "";
});
$("#notes-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = $("#notes-go"), out = $("#notes-out");
  setBusy(btn, true, "Summarize notes", "Summarizing...");
  out.hidden = false; out.classList.add("typing"); out.innerHTML = ""; sheetText = "";
  $("#notes-actions").hidden = true;
  try {
    await streamPost("/api/summarize", { notes: $("#notes-input").value }, (t) => { sheetText += t; out.innerHTML = md(sheetText); });
    $("#notes-actions").hidden = false;
  } catch (err) { if (!sheetText) out.hidden = true; handleErr(err); }
  finally { out.classList.remove("typing"); setBusy(btn, false, "Summarize notes", ""); }
});
$("#notes-quiz").addEventListener("click", () => sendTo("quiz", sheetText));
$("#notes-cards").addEventListener("click", () => sendTo("cards", sheetText));
$("#notes-copy").addEventListener("click", async () => {
  try { await navigator.clipboard.writeText(sheetText); toast("Copied the revision sheet."); } catch { toast("Couldn't copy. Select the text and copy it instead.", true); }
});

/* ---------- home ---------- */
const MOODS = {
  ready: { msg: "Great. Pick a topic and I'll quiz you.", label: "Make a quiz", go: () => show("quiz") },
  low: { msg: "That's okay. Starting is the hardest part. Try a 5 minute sprint, then decide.", label: "Start 5 minutes", go: () => startTimer(5, "Sprint") },
  pause: { msg: "Take a breath first. Start a short break, then come back when you're ready.", label: "Start a 5 minute break", go: () => startTimer(5, "Break") },
  stuck: { msg: "Tell me what's confusing and I'll explain it step by step.", label: "Ask a question", go: () => show("ask") },
};
let moodGo = null;
$$(".mood").forEach((b) => b.addEventListener("click", () => {
  const m = MOODS[b.dataset.mood];
  $$(".mood").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
  $("#mood-text").textContent = m.msg;
  $("#mood-go").textContent = m.label;
  moodGo = m.go;
  $("#mood-reply").hidden = false;
}));
$("#mood-go").addEventListener("click", () => { if (moodGo) moodGo(); });

function renderHome() {
  const h = new Date().getHours();
  const hello = h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
  const name = store.get("name", "");
  $("#hello").textContent = name ? `${hello}, ${name}` : hello;
  $("#name-form").hidden = !!name; $("#name-edit").hidden = !name;
  const n = chat.filter((m) => m.role === "user").length;
  $("#tile-ask").textContent = n ? `${n} question${n === 1 ? "" : "s"} so far` : "Start a conversation";
  $("#tile-notes").textContent = sheetText ? "Revision sheet ready" : "Paste your notes";
  $("#tile-quiz").textContent = quiz ? (quiz.i < quiz.items.length ? `Question ${quiz.i + 1} of ${quiz.items.length}` : `Last score ${quiz.score} of ${quiz.items.length}`) : "Make a quiz";
  const known = deck ? deck.cards.filter((c) => c.known).length : 0;
  $("#tile-cards").textContent = deck ? `${known} of ${deck.cards.length} known` : "Make a deck";
}
$("#home-ask").addEventListener("submit", (e) => { e.preventDefault(); const v = $("#home-input").value; $("#home-input").value = ""; sendChat(v); });
$("#name-form").addEventListener("submit", (e) => {
  e.preventDefault();
  const v = $("#name-input").value.trim().slice(0, 30);
  if (v) { store.set("name", v); renderHome(); }
});
$("#name-edit").addEventListener("click", () => { store.set("name", ""); renderHome(); $("#name-input").focus(); });

/* ---------- keyboard shortcuts ---------- */
document.addEventListener("keydown", (e) => {
  if (e.target.matches("input, textarea, select") || e.metaKey || e.ctrlKey || e.altKey) return;
  if (!$("#view-quiz").hidden && quiz && quiz.i < quiz.items.length) {
    if (/^[1-4]$/.test(e.key)) pickAnswer(+e.key - 1);
    else if (e.key === "Enter" && isPicked() && !e.target.matches("button")) nextQuestion();
  }
  if (!$("#view-cards").hidden && deck) {
    if (e.key === " " && !e.target.matches("button")) { e.preventDefault(); flip(); }
    else if (e.key === "ArrowRight") go(1);
    else if (e.key === "ArrowLeft") go(-1);
    else if (e.key.toLowerCase() === "k") mark(true);
    else if (e.key.toLowerCase() === "l") mark(false);
  }
});

/* ---------- setup (connect an AI) ---------- */
let cfg = null, picked = null;
const current = () => cfg.providers.find((p) => p.id === picked) || cfg.providers[0];

function renderChrome() {
  const ok = !!cfg && cfg.configured;
  $("#banner").hidden = !cfg || ok;
  $("#ai-dot").classList.toggle("ok", ok);
  $("#ai-status-text").textContent = ok ? `AI: ${cfg.label}` : cfg ? "Connect an AI" : "Server not reachable";
}
function renderSetup() {
  if (!cfg) return;
  $("#provider-list").innerHTML = cfg.providers.map((p) => `
    <label class="prov ${p.id === picked ? "on" : ""}">
      <input type="radio" name="prov" value="${esc(p.id)}" ${p.id === picked ? "checked" : ""}>
      <span class="prov-name">${esc(p.label)}</span><span class="tag ${p.free ? "free" : ""}">${esc(p.tag)}</span>
      <span class="prov-note">${esc(p.note)}</span>
    </label>`).join("");
  $$('input[name="prov"]').forEach((r) => r.addEventListener("change", () => { picked = r.value; $("#key-input").value = ""; $("#setup-result").hidden = true; renderSetup(); }));
  const p = current();
  $("#how-title").textContent = `Connect ${p.label}`;
  $("#how-steps").innerHTML = p.steps.map((x) => `<li>${esc(x)}</li>`).join("");
  const link = $("#key-link");
  link.href = p.get_key_url;
  link.textContent = p.needs_key ? "Open the key page" : "Open the download page";
  $("#key-row").hidden = !p.needs_key;
  $("#key-input").placeholder = p.has_key ? "A key is saved. Leave blank to keep it." : "Paste your key here";
  const m = $("#model-input");
  m.placeholder = p.default_model;
  m.value = cfg.provider === p.id && cfg.model !== p.default_model ? cfg.model : "";
}
async function loadCfg() {
  try { cfg = await (await fetch("/api/settings")).json(); }
  catch { cfg = null; renderChrome(); return; }
  if (!picked) picked = cfg.provider || "gemini";
  renderSetup(); renderChrome();
}
$("#setup-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const btn = $("#setup-save"), out = $("#setup-result");
  setBusy(btn, true, "Save and test", "Testing...");
  out.hidden = false; out.className = "result"; out.textContent = "Connecting...";
  try {
    await postJSON("/api/settings", { provider: picked, api_key: $("#key-input").value, model: $("#model-input").value });
    $("#key-input").value = "";
    await postJSON("/api/settings/test", {});
    out.className = "result ok";
    out.textContent = "Connected. You can start studying now.";
    toast("Connected.");
  } catch (err) {
    out.className = "result bad"; out.textContent = err.message;
  } finally {
    setBusy(btn, false, "Save and test", "");
    await loadCfg();
  }
});

/* ---------- boot ---------- */
renderChat(); renderQuiz(); renderDeck(); renderPlan(); renderStats(); drawTimer();
const startView = location.hash.slice(1);
show(startView);
loadCfg().then(() => { if (cfg && !cfg.configured && !startView) show("setup"); });
