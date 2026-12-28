"use strict";
// Online demo only: the rules from detective.py with scripted replies, so it can run on GitHub Pages without a server.
(() => {
const STOP = new Set("a an and are at be by did do does for from had has have he her him his how i in is it me my of on or she that the their they this to was were what when who why with you your".split(" "));
const tokens = (text) => (text.toLowerCase().match(/\d+:\d+|\w+/g) || []).filter((w) => !STOP.has(w)).map((w) => (w.length > 4 ? w.replace(/(ing|ed|s)$/, "") : w));

function rank(texts, query, k) {
  const bags = texts.map((t) => { const bag = new Map(); for (const w of tokens(t)) bag.set(w, (bag.get(w) || 0) + 1); return bag; });
  const size = (bag) => [...bag.values()].reduce((a, b) => a + b, 0), n = bags.length;
  const average = bags.reduce((sum, bag) => sum + size(bag), 0) / Math.max(n, 1) || 1;
  const scores = bags.map((bag) => {
    let score = 0;
    for (const word of new Set(tokens(query))) {
      const tf = bag.get(word) || 0;
      if (!tf) continue;
      const df = bags.filter((b) => b.has(word)).length;
      score += Math.log(1 + (n - df + 0.5) / (df + 0.5)) * tf * 2.5 / (tf + 1.5 * (0.25 + 0.75 * size(bag) / average));
    }
    return score;
  });
  return scores.map((_, i) => i).filter((i) => scores[i] > 0).sort((a, b) => scores[b] - scores[a] || a - b).slice(0, k);
}

let cases, state, turn = 0;
function begin(kind) {
  const c = kind === "new" ? cases[1 + turn++ % (cases.length - 1)] : cases[0];
  state = { c, found: new Set(), left: c.max_questions, wrong: 0, people: Object.fromEntries(c.suspects.map((s) => [s.id, { s, open: new Set(), said: [] }])) };
  return { session: "demo", title: c.title, intro: c.intro, questions: c.max_questions, documents: c.documents.length, date: c.context.date, place: c.context.place, model: null, embedding: null,
    suspects: c.suspects.map((s) => ({ id: s.id, name: s.name, role: s.role, witness: Boolean(s.witness) })) };
}

function reply(p, memories, showing, question) {
  let line;
  if (!memories.length) line = showing ? "That means nothing to me." : p.s.deflect;
  else if (showing) line = memories.map((m) => m.admits).join(" ");
  else {
    const m = memories[0], topic = new Set(tokens(m.topic));
    line = p.open.has(m.id) ? m.admits : m.says;
    if (p.said.some((s) => s.endsWith(line)) && !tokens(question).some((w) => topic.has(w))) line = p.s.deflect;
  }
  p.said.push(line);
  const steps = memories.length ? [{ kind: "retrieved", found: memories.map((m) => m.truth) }] : [];
  return { reply: line, steps: [...steps, { kind: "scripted" }], questions: state.left, mood: ["calm", "rattled", "cornered"][Math.min(p.open.size, 2)] };
}

function accuse(who, chosen) {
  const { culprit, proof, explanation } = state.c.solution, evidence = chosen.filter((id) => state.found.has(id));
  const done = (solved, text) => ({ solved, text, wrong: state.wrong, used: state.c.max_questions - state.left });
  if (evidence.length > 5) return done(false, "Choose at most 5 documents. A good case is a focused one.");
  if (who === culprit && Object.values(proof).every((ids) => ids.some((id) => evidence.includes(id)))) return done(true, "Case solved! " + explanation);
  state.wrong += 1;
  return done(false, `The case against ${state.people[who].s.name} doesn't hold. You need to prove three things: that they were at the scene, that they held the card that opened the door, and that they had a motive or the materials.`);
}

async function demoPost(path, body) {
  cases ||= await (await fetch("cases.json")).json();
  if (path === "/api/start") return begin(body.kind);
  if (path === "/api/search") {
    const docs = state.c.documents, hits = rank(docs.map((d) => `${d.title} ${d.text}`), body.query, 5).map((i) => docs[i]);
    hits.forEach((d) => state.found.add(d.id));
    return { documents: hits };
  }
  if (path === "/api/accuse") return accuse(body.who, body.evidence);
  const p = state.people[body.who], memories = p.s.memories;
  if (path === "/api/show") {
    const hit = memories.filter((m) => m.unlock.includes(body.document));
    hit.forEach((m) => p.open.add(m.id));
    return reply(p, hit, true, "");
  }
  state.left -= 1;
  return reply(p, rank(memories.map((m) => `${m.topic} ${m.truth} ${m.says}`), body.question, 2).map((i) => memories[i]), false, body.question);
}
if (typeof window !== "undefined") window.demoPost = demoPost;
if (typeof module !== "undefined") module.exports = { demoPost, load: (data) => { cases = data; } };
})();
