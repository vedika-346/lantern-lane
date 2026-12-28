"use strict";
const $ = (id) => document.getElementById(id);
let game, current, docs, results, kept, view, talks, busy = false;

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

const DEMO = window.demoPost;  // set by the online demo, which has no server
async function post(path, body) {
  if (DEMO) return DEMO(path, { ...body, session: game?.session });
  let response;
  try {
    response = await fetch(path, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...body, session: game?.session }) });
  } catch {
    throw new Error("The game server isn't running. Start it again, then reload this page.");
  }
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

function picture(html, className = "face") {
  const box = el("span", { className });
  box.innerHTML = html;  // only artwork from art.js, never game text
  return box;
}

const person = () => game.suspects.find((s) => s.id === current);
const first = (id) => game.suspects.find((s) => s.id === id).name.replace(/^(Old|Mr\.) /, "").split(" ")[0];

function drawDocuments() {
  const list = view === "kept" ? [...kept] : results;
  $("view-results").setAttribute("aria-pressed", view === "results");
  $("view-kept").setAttribute("aria-pressed", view === "kept");
  $("view-kept").textContent = `Case file (${kept.size})`;
  $("documents").replaceChildren(...list.map((id) => {
    const d = docs.get(id), keep = kept.has(id);
    const kind = /receipt|invoice|slip/i.test(d.title) ? "receipt" : /photo/i.test(d.title) ? "photo" : /chat|email|message/i.test(d.title) ? "message" : "sheet";
    return el("article", { className: `doc ${kind}` }, el("h3", { textContent: d.title }), el("p", { textContent: d.text }),
      el("div", { className: "row" },
        el("button", { textContent: keep ? "Remove from case file" : "Keep in case file", onclick: () => { keep ? kept.delete(id) : kept.add(id); drawDocuments(); } }),
        el("button", { textContent: `Show to ${first(current)}`, disabled: busy, onclick: () => show(id) })));
  }));
  if (!list.length) {
    const text = view === "kept" ? "Keep documents that matter here. You'll need them to prove your accusation."
      : results.searched ? "No documents match. Try other words." : "Searches are free. Add a date to narrow things down.";
    $("documents").append(el("p", { className: "empty", textContent: text }));
  }
}

function drawEvents() {
  const seen = new Map();
  for (const d of docs.values()) for (const e of d.events) seen.set(e.t + e.label, e);
  const sorted = [...seen.values()].sort((a, b) => a.t.localeCompare(b.t));
  document.body.classList.toggle("dark", sorted.some((e) => e.label.startsWith("Power cut")));
  $("events").replaceChildren(...sorted.map((e) => el("li", {}, el("div", {}, el("time", { textContent: e.t }), el("span", { textContent: e.label })))));
}

function drawRoom() {
  $("suspects").replaceChildren(...game.suspects.map((s, i) => {
    const button = el("button", { onclick: () => { current = s.id; drawRoom(); drawDocuments(); } }, picture(portrait(s, i, talks[s.id].mood)), el("span", { textContent: first(s.id) }));
    button.setAttribute("aria-pressed", s.id === current);
    return button;
  }));
  const talk = talks[current], s = person(), i = game.suspects.indexOf(s);
  const MOOD = { calm: s.witness ? "Happy to help" : "Calm", rattled: "Rattled", cornered: "Cornered" };
  $("stage").className = talk.mood;
  $("stage").replaceChildren(picture(portrait(s, i, talk.mood), "big"), el("div", {}, el("h2", { textContent: s.name }), el("p", { textContent: s.role + (s.witness ? ", witness" : "") }), el("p", { className: "mood", textContent: MOOD[talk.mood] })));
  $("talk").replaceChildren(...talk.lines.map((l) => el("p", { className: "line " + l.kind, textContent: l.text })));
  if (!talk.lines.length) $("talk").append(el("p", { className: "line note", textContent: s.witness ? `${first(current)} was there that night and has no reason to lie.` : `${first(current)} is waiting. Get a story first, then look for a document that breaks it.` }));
  $("talk").scrollTop = $("talk").scrollHeight;
  $("ask-label").textContent = $("question").placeholder = `Ask ${first(current)} a question`;
  $("left").textContent = `${game.questions} questions left. Showing evidence is free.`;
  $("ask-button").disabled = busy || !game.questions;
  $("prompts").replaceChildren(...(s.witness ? ["What did you see last night?", "Were they carrying anything?"] : ["Where were you last night?", "Who had your entry card?", "Do you have money problems?"]).map((text) =>
    el("button", { textContent: text, type: "button", disabled: busy || !game.questions, onclick: () => ask(text) })));
  drawSteps();
}

const STEP = {
  retrieved: (s) => ["Remembered", s.found.join(" ")],
  recall: (s) => [`Searched memory for "${s.query}"`, s.found.join(" ") || "Nothing came back."],
  draft: (s) => ["Drafted an answer", s.text],
  rejected: (s) => ["Checker rejected it", s.text],
  approved: () => ["Checker approved it", ""],
  scripted: () => ["Used a scripted reply", ""],
  error: (s) => ["The model's answer couldn't be used", s.text],
};
function drawSteps() {
  const steps = talks[current].steps;
  if (!$("reveal").checked) return $("steps").replaceChildren(el("p", { className: "empty", textContent: "See what they remembered before answering, and which answers they drafted." }));
  if (!steps.length) return $("steps").replaceChildren(el("p", { className: "empty", textContent: `Ask ${first(current)} something first.` }));
  $("steps").replaceChildren(...steps.map((s) => {
    const [title, text] = STEP[s.kind](s);
    return el("div", { className: "step" + (s.kind === "rejected" || s.kind === "error" ? " bad" : "") }, el("h3", { textContent: title }), el("p", { textContent: text }));
  }));
}

async function turn(said, path, body) {
  if (busy) return;
  const who = current, talk = talks[who];
  busy = true;
  const wait = { kind: "wait", text: `${first(who)} is thinking` };
  talk.lines.push({ kind: "you", text: said }, wait);
  drawRoom(); drawDocuments();
  let line;
  try {
    const data = await post(path, { who, check: $("checker").checked, ...body });
    line = { kind: "them", text: data.reply };
    talk.steps = data.steps;
    talk.mood = data.mood;
    game.questions = data.questions;
  } catch (error) {
    line = { kind: "note", text: error.message };
  }
  talk.lines[talk.lines.indexOf(wait)] = line;
  busy = false;
  drawRoom(); drawDocuments();
}
const ask = (question) => turn(question, "/api/ask", { question });
const show = (id) => turn(`You show: ${docs.get(id).title}`, "/api/show", { document: id });

async function start(kind) {
  if (busy) return;
  busy = true;
  for (const id of ["new-case", "first-case", "accuse-open", "begin"]) $(id).disabled = true;
  if (kind === "new") $("new-case").textContent = "Writing a case";
  try {
    const data = await post("/api/start", { kind });
    game = data; docs = new Map(); results = []; kept = new Set(); view = "results"; current = game.suspects[0].id;
    talks = Object.fromEntries(game.suspects.map((s) => [s.id, { lines: [], steps: [], mood: "calm" }]));
    const sign = document.getElementById("sign");
    sign.textContent = game.place;
    sign.setAttribute("font-size", Math.min(17, 440 / game.place.length));
    $("checker-option").hidden = !game.model;
    $("title").textContent = game.title;
    $("intro").textContent = game.intro;
    $("query-label").textContent = `Search ${game.documents} documents`;
    const d = new Date(game.date + "T12:00");
    $("query").placeholder = `door log ${d.getDate()} ${d.toLocaleString("en", { month: "long" }).toLowerCase()}`;
    $("query").value = "";
    $("models").textContent = DEMO ? "This is the online demo, so people use scripted replies. The full version runs them on a language model on your own computer." : game.model ? `People run on ${game.model}. Search uses ${game.embedding ? "keywords and " + game.embedding : "keywords only"}.`
      : "No language model is connected, so suspects use scripted replies. Start Ollama and restart the game to bring them to life.";
  } catch (error) {
    $("intro").textContent = error.message;
  }
  busy = false;
  for (const id of ["new-case", "first-case", "accuse-open", "begin"]) $(id).disabled = false;
  $("new-case").textContent = NEW;
  if (game) { drawRoom(); drawDocuments(); drawEvents(); }
}

$("search").onsubmit = async (event) => {
  event.preventDefault();
  const query = $("query").value.trim();
  if (!query || !game) return;
  try {
    const data = await post("/api/search", { query });
    results = data.documents.map((d) => (docs.set(d.id, d), d.id));
    results.searched = true;
    view = "results";
    drawDocuments(); drawEvents();
    $("documents").scrollTop = 0;
  } catch (error) {
    $("documents").replaceChildren(el("p", { className: "empty", textContent: error.message }));
  }
};
$("ask").onsubmit = (event) => {
  event.preventDefault();
  const question = $("question").value.trim();
  if (!question || busy || !game?.questions) return;
  $("question").value = "";
  ask(question);
};
$("view-results").onclick = () => { view = "results"; drawDocuments(); };
$("view-kept").onclick = () => { view = "kept"; drawDocuments(); };
$("reveal").onchange = drawSteps;
const NEW = DEMO ? "Play another case" : "Write me a new case";
$("begin").onclick = () => $("desk").scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
$("new-case").onclick = () => start("new");
$("first-case").onclick = () => start("first");

function pick(type, name, value, text) {
  return el("label", { className: "pick" }, el("input", { type, name, value }), el("span", { textContent: text }));
}
$("accuse-open").onclick = () => {
  if (!game) return;
  $("accuse-who").replaceChildren(...game.suspects.filter((s) => !s.witness).map((s) => pick("radio", "who", s.id, `${s.name}, ${s.role}`)));
  $("accuse-docs").replaceChildren(...[...kept].map((id) => pick("checkbox", "doc", id, docs.get(id).title)));
  if (!kept.size) $("accuse-docs").append(el("p", { className: "empty", textContent: "Your case file is empty. Keep the documents that prove your case, then come back." }));
  $("verdict").textContent = ""; $("verdict").className = ""; $("stamp").hidden = true;
  $("accuse-send").hidden = false; $("accuse-close").textContent = "Keep investigating";
  $("accusation").showModal();
};
$("accuse-form").onsubmit = async (event) => {
  if (event.submitter?.value !== "send") return;
  event.preventDefault();
  const form = new FormData($("accuse-form")), who = form.get("who"), evidence = form.getAll("doc");
  if (!who || !evidence.length) return void ($("verdict").textContent = "Choose a suspect and at least one document.");
  try {
    const data = await post("/api/accuse", { who, evidence });
    const score = data.solved ? ` You used ${data.used} question${data.used === 1 ? "" : "s"} and made ${data.wrong} wrong accusation${data.wrong === 1 ? "" : "s"}.` : "";
    $("verdict").textContent = data.text + score;
    if (data.solved) { $("verdict").className = "won"; $("stamp").hidden = false; $("accuse-send").hidden = true; $("accuse-close").textContent = "Close the case"; }
  } catch (error) {
    $("verdict").textContent = error.message;
  }
  $("verdict").scrollIntoView({ block: "nearest" });
};
$("scene").innerHTML = street();
start("first");
