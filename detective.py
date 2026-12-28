"""Detective game: agentic suspects with private RAG memories.

python app.py                  the browser version
python detective.py            the terminal version (add --offline for scripted replies)
"""
import json
import math
import os
import re
import sys
import urllib.request
from collections import Counter

from cases import generate_case, load_first_case

STOPWORDS = set(
    "a an and are at be by did do does for from had has have he her him his how i in is it "
    "me my of on or she that the their they this to was were what when who why with you your".split()
)


# ---------- Retrieval (the R in RAG) ----------

def tokenize(text):
    words = re.findall(r"\d+:\d+|\w+", text.lower())
    return [re.sub(r"(ing|ed|s)$", "", w) if len(w) > 4 else w for w in words if w not in STOPWORDS]


class Store:
    """BM25 keyword search, optionally fused with embeddings (hybrid search)."""

    def __init__(self, embed=None):
        self.items, self.texts, self.vectors, self.embed = [], [], [], embed

    def add(self, item, text):
        self.items.append((item, Counter(tokenize(text))))
        self.texts.append(text)

    def rank_keywords(self, query):
        n = len(self.items)
        avg = sum(sum(c.values()) for _, c in self.items) / max(n, 1) or 1
        scores = {}
        for i, (_, counts) in enumerate(self.items):
            length = sum(counts.values())
            for term in set(tokenize(query)):
                tf = counts[term]
                if tf:
                    df = sum(1 for _, c in self.items if c[term])
                    idf = math.log(1 + (n - df + 0.5) / (df + 0.5))
                    scores[i] = scores.get(i, 0) + idf * tf * 2.5 / (tf + 1.5 * (0.25 + 0.75 * length / avg))
        return sorted(scores, key=lambda i: -scores[i])

    def rank_meaning(self, query):
        if len(self.vectors) < len(self.items):  # embed only what is new
            self.vectors += self.embed(self.texts[len(self.vectors):], "search_document")
        q = self.embed([query], "search_query")[0]
        return sorted(range(len(self.items)), key=lambda i: -sum(x * y for x, y in zip(q, self.vectors[i])))

    def search(self, query, k=3, mode="hybrid"):
        if not self.items:
            return []
        keywords = self.rank_keywords(query)
        if not self.embed or mode == "keywords":
            return [self.items[i][0] for i in keywords[:k]]
        try:
            meaning = self.rank_meaning(query)
        except Exception:
            if mode == "meaning":
                raise
            return [self.items[i][0] for i in keywords[:k]]  # embeddings unavailable
        if mode == "meaning":
            return [self.items[i][0] for i in meaning[:k]]
        # Reciprocal rank fusion: reward documents that either method ranks highly.
        scores = Counter()
        for ranking in (keywords, meaning):
            for rank, i in enumerate(ranking):
                scores[i] += 1 / (60 + rank)
        return [self.items[i][0] for i, _ in scores.most_common(k)]


# ---------- LLM (any OpenAI-compatible endpoint) ----------

def base_url():
    return os.environ.get("LLM_BASE_URL", "http://127.0.0.1:11434/v1").rstrip("/")


def post(path, body, timeout=180):
    request = urllib.request.Request(
        base_url() + path,
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "Authorization": "Bearer " + os.environ.get("LLM_API_KEY", "none"),
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.load(response)


def call_llm(prompt):
    body = {"model": os.environ["LLM_MODEL"], "messages": [{"role": "user", "content": prompt}]}
    return post("/chat/completions", body)["choices"][0]["message"]["content"]


def call_embed(texts, kind):
    model = os.environ["EMBED_MODEL"]
    if "nomic" in model:  # this model expects a task prefix
        texts = [f"{kind}: {t}" for t in texts]
    rows = sorted(post("/embeddings", {"model": model, "input": texts})["data"], key=lambda r: r["index"])
    unit = []
    for row in rows:
        v = row["embedding"]
        size = math.sqrt(sum(x * x for x in v)) or 1
        unit.append([x / size for x in v])
    return unit


def connect():
    """Find a model. Returns (llm, embed); either is None when it isn't available."""
    if not os.environ.get("LLM_MODEL") or not os.environ.get("EMBED_MODEL"):
        try:
            with urllib.request.urlopen(base_url() + "/models", timeout=4) as response:
                names = [m["id"] for m in json.load(response)["data"]]
        except Exception:
            names = []
        embedders = [n for n in names if "embed" in n]
        chat = [n for n in names if n not in embedders]
        if chat:
            best = next((n for n in chat if n == "llama3.2:3b"), chat[0])
            os.environ.setdefault("LLM_MODEL", best)
        if embedders:
            os.environ.setdefault("EMBED_MODEL", embedders[0])
    return (call_llm if os.environ.get("LLM_MODEL") else None,
            call_embed if os.environ.get("EMBED_MODEL") else None)


def parse_json(text):
    data = json.loads(text[text.index("{"): text.rindex("}") + 1])
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


# ---------- Suspect agent ----------

class Suspect:
    MAX_STEPS = 5
    MAX_REJECTIONS = 2  # after this, use the prepared line instead of drifting further

    def __init__(self, data, llm=None, embed=None, use_checker=True):
        self.data, self.llm, self.use_checker = data, llm, use_checker
        self.name = data["name"]
        self.unlocked = set()
        self.caught_at = 0         # statements before this one have been disproved
        self.steps = []            # what the agent did on the last turn
        self.memory = Store(embed)  # private: never shared with other suspects
        self.statements = Store()   # everything this suspect has said so far
        for m in data["memories"]:
            self.memory.add(m, f"{m['topic']} {m['truth']} {m['says']}")

    @property
    def mood(self):
        """How shaken they look: grows with each story broken by evidence."""
        return ["calm", "rattled", "cornered"][min(len(self.unlocked), 2)]

    def ask(self, question):
        return self._respond(question, self.memory.search(question, 2))

    def show(self, doc):
        hit = [m for m in self.data["memories"] if doc["id"] in m["unlock"]]
        self.unlocked.update(m["id"] for m in hit)
        if hit:
            self.caught_at = len(self.statements.items)
        prompt = f"The detective shows you this evidence: {doc['title']}. {doc['text']}"
        return self._respond(prompt, hit, showing=True)

    def _respond(self, question, memories, showing=False):
        # Automatic retrieval happens before the agent's first decision.
        self.steps = []
        if memories:
            self.steps.append({"kind": "retrieved", "found": [m["truth"] for m in memories]})
        reply = None
        if self.llm:
            try:
                reply = self._agent_reply(question, memories)
            except Exception as error:  # network trouble or malformed output
                self.steps.append({"kind": "error", "text": f"{type(error).__name__}: {error}"})
        if reply is None:
            self.steps.append({"kind": "scripted"})
            reply = self._scripted(memories, showing, question)
        self.statements.add(f"Asked: {question[:150]} | Said: {reply}", f"{question} {reply}")
        return reply

    def _scripted(self, memories, showing, question):
        if not memories:
            return "That means nothing to me." if showing else self.data["deflect"]
        if showing:
            return " ".join(m["admits"] for m in memories)
        m = memories[0]
        line = m["admits"] if m["id"] in self.unlocked else m["says"]
        repeated = any(s.endswith(line) for s, _ in self.statements.items)
        on_topic = set(tokenize(question)) & set(tokenize(m["topic"]))
        return self.data["deflect"] if repeated and not on_topic else line

    def _describe(self, m):
        if m["id"] in self.unlocked:
            return f"- {m['truth']} The detective has evidence, so you now admit: \"{m['admits']}\""
        if m["unlock"] or m.get("secret"):
            return f"- PRIVATE TRUTH: {m['truth']} COVER STORY: \"{m['says']}\""
        return f"- {m['truth']} You are happy to say: \"{m['says']}\""

    def _agent_reply(self, question, memories):
        """Loop: recall as often as needed, draft an answer, have it checked, revise."""
        known = {m["id"]: m for m in memories}
        # Relevant earlier statements, plus the latest ones even if no keywords match.
        history = [s for s, _ in self.statements.items]
        picked = set(self.statements.search(question, 3) + history[-3:])
        said = [s for s in history[self.caught_at:] if s in picked]
        disproved = [s for s in history[:self.caught_at] if s in picked and s not in said]
        notes, rejections = [], 0
        top = memories[0] if memories else None
        cover = []
        if top and top["id"] not in self.unlocked and (top["unlock"] or top.get("secret")):
            cover = [f"If this question is about it, stick to this story and do not swap in another: \"{top['says']}\""]
        for _ in range(self.MAX_STEPS):
            prompt = "\n".join([
                f"You are playing {self.name}, a suspect in a detective game.",
                f"Personality: {self.data['persona']}",
                f"Your goal: {self.data['goal']}",
                "What you remember so far:",
                *([self._describe(m) for m in known.values()] or ["- nothing yet"]),
                "What you already told the detective (stay consistent):",
                *([f"- {s}" for s in said] or ["- nothing yet"]),
                *(["What you said before the evidence caught you out (you may drop these):", *[f"- {s}" for s in disproved]] if disproved else []),
                *notes,
                "Rules:",
                "- If asked about a PRIVATE TRUTH, tell its COVER STORY in your own words.",
                "- If the detective has evidence, give the matching admission and concede nothing more.",
                "- Never confirm any other detail in the evidence. Never invent evidence, times or places.",
                "Reply with ONE JSON object and nothing else, either:",
                '{"action": "recall", "query": "what to search your memory for"}',
                '{"action": "answer", "strategy": "honest|dodge|lie|blame", "reply": "1-3 spoken sentences"}',
                *cover,
                f"Detective: {question}",
            ])
            move = parse_json(self.llm(prompt))
            if move.get("action") == "recall":
                query = str(move.get("query", ""))
                found = self.memory.search(query, 2)
                known.update({m["id"]: m for m in found})
                self.steps.append({"kind": "recall", "query": query, "found": [m["truth"] for m in found]})
                notes.append(f"You already searched your memory for '{query}'.")
                continue
            reply = str(move.get("reply", "")).strip()
            if not reply:
                raise ValueError("empty reply")
            self.steps.append({"kind": "draft", "strategy": str(move.get("strategy") or "unstated"), "text": reply})
            problem = self._check(reply, said) if self.use_checker else None
            if not problem:
                if self.use_checker:
                    self.steps.append({"kind": "approved"})
                return reply
            self.steps.append({"kind": "rejected", "text": problem})
            rejections += 1
            if rejections >= self.MAX_REJECTIONS:
                return None
            notes.append(f"Your last draft was rejected: {problem} Write a different answer.")
        return None  # out of steps, so use the scripted reply

    def _check(self, reply, said):
        """Second agent: catches confessions and changed stories.

        Small models raise false alarms, so every complaint must point at its proof,
        and code confirms that the proof exists before the draft is rejected.
        """
        # A partial admission does not make the full truth safe to reveal.
        secrets = [m for m in self.data["memories"] if m["unlock"] or m.get("secret")]
        admitted = [m["admits"] for m in self.data["memories"] if m["id"] in self.unlocked]
        earlier = [
            "EARLIER STATEMENTS:", *[f"{i}. {s}" for i, s in enumerate(said, 1)],
        ] if said else []
        verdict = parse_json(self.llm("\n".join([
            "You check one line spoken by a suspect in a detective game.",
            "The suspect is SUPPOSED to lie. False statements, dodging and denials are all fine.",
            "SECRETS:", *([f"- {m['truth']}" for m in secrets] or ["- none"]),
            "ALREADY ADMITTED, so fine to repeat:", *([f"- {a}" for a in admitted] or ["- nothing"]),
            *earlier,
            f"LINE TO CHECK: {reply}",
            "Answer with JSON only, using these keys:",
            '"confession": the exact words in the line that admit a secret, or "" if there are none',
            *(['"contradiction": the number of the earlier statement that cannot be true if the line is true, or 0 if there is none'] if said else []),
        ])))
        quote = str(verdict.get("confession") or "").strip(" .\"'").lower()
        if quote in reply.lower() and self._really_confesses(quote, secrets, admitted):
            return f"It gives away a secret: \"{quote}\"."
        number = str(verdict.get("contradiction") or 0)
        if number.isdigit() and 1 <= int(number) <= len(said):
            earlier_reply = said[int(number) - 1].split("| Said: ", 1)[-1]
            if self._really_contradicts(reply, earlier_reply):
                return f"It contradicts what you said earlier: \"{earlier_reply}\""
        return None

    def _really_confesses(self, quote, secrets, admitted):
        """Dismiss denials, admitted facts, and quotes that share too little with any secret."""
        if len(quote.split()) < 2 or any(quote in a.lower() for a in admitted):
            return False
        if re.search(r"n[o']t\b|\bnever\b|\bno\b|\bnothing\b|\bwithout\b", quote.replace("\u2019", "'")):
            return False
        harmless = {w for m in self.data["memories"] for w in tokenize(m["says"])}
        harmless |= {w for a in admitted for w in tokenize(a)}
        telling = {w for m in secrets for w in tokenize(m["truth"])} - harmless
        words = set(tokenize(quote))
        if words & (telling | {"stole", "steal", "guilty", "confess"}):
            return True
        # Everyday words can still add up: "I photographed the map" shares two with one secret.
        return any(len(words & set(tokenize(m["truth"]))) >= 2 for m in secrets)

    def _really_contradicts(self, reply, earlier):
        """Ask again about just the two lines. This is a much easier question for a small model."""
        verdict = parse_json(self.llm("\n".join([
            "Two lines were spoken by the same person about the same evening.",
            f"Line A: {earlier}",
            f"Line B: {reply}",
            "Adding detail, refusing to answer or changing the subject is not a conflict.",
            'Could both lines be true? Answer with JSON only: {"both_can_be_true": true or false}',
        ])))
        return verdict.get("both_can_be_true") is False


# ---------- Game master ----------

class Game:
    MAX_EVIDENCE = 5

    def __init__(self, case, llm=None, embed=None, use_checker=True):
        self.case = case
        self.docs = {d["id"]: d for d in case["documents"]}
        self.archive = Store(embed)
        for d in case["documents"]:
            self.archive.add(d, f"{d['title']} {d['text']}")
        self.suspects = {s["id"]: Suspect(s, llm, embed, use_checker) for s in case["suspects"]}
        self.found = set()
        self.questions_left = case["max_questions"]
        self.wrong_accusations = 0

    def search(self, query, k=5):
        results = self.archive.search(query, k)
        self.found.update(d["id"] for d in results)
        return results

    def ask(self, who, question):
        if self.questions_left <= 0:
            return "You are out of questions. Time to accuse someone."
        self.questions_left -= 1
        return self.suspects[who].ask(question)

    def show(self, who, doc_id):
        if doc_id not in self.found:
            return "You haven't found that document yet."
        return self.suspects[who].show(self.docs[doc_id])

    def accuse(self, who, evidence):
        if self.suspects[who].data.get("witness"):
            return False, f"{self.suspects[who].name} is a witness, not a suspect."
        solution = self.case["solution"]
        evidence = set(evidence) & self.found
        if len(evidence) > self.MAX_EVIDENCE:
            return False, f"Choose at most {self.MAX_EVIDENCE} documents. A good case is a focused one."
        missing = [claim for claim, ids in solution["proof"].items() if not evidence & set(ids)]
        if who == solution["culprit"] and not missing:
            return True, "Case solved! " + solution["explanation"]
        self.wrong_accusations += 1
        name = self.suspects[who].name
        # The same answer either way, so guessing names gives nothing away.
        return False, (f"The case against {name} doesn't hold. You need to prove three things: that they were at the "
                       "scene, that they held the card that opened the door, and that they had a motive or the materials.")


HELP = """Commands:
  search <words>              look through 110 documents, e.g. search door log 14 august
  evidence                    list the documents you have found
  ask <name> <question>       e.g. ask meera where were you last night?
  show <name> <doc id>        confront a suspect with a document you have found
  accuse <name> <doc ids>     name the thief, with up to 5 documents as proof
  trace <name>                see what that agent did on its last turn
  help, quit"""


def main():
    llm, embed = (None, None) if "--offline" in sys.argv else connect()
    case = generate_case(llm=llm)[0] if "--new" in sys.argv else load_first_case()
    game = Game(case, llm, embed)
    print(f"\n=== {case['title']} ===\n\n{case['intro']}\n\n{HELP}")
    print(f"\nMode: {'LLM agents, ' + os.environ['LLM_MODEL'] if llm else 'offline, scripted replies'}")
    while True:
        try:
            line = input(f"\n[{game.questions_left} questions left] > ").strip()
        except (EOFError, KeyboardInterrupt):
            return print()
        command, _, rest = line.partition(" ")
        command, words = command.lower(), rest.split()
        if command == "quit":
            return
        if command == "search" and rest:
            for d in game.search(rest) or [None]:
                print(f"\n[{d['id']}] {d['title']}\n{d['text']}" if d else "Nothing found.")
        elif command == "evidence":
            for i in sorted(game.found):
                print(f"[{i}] {game.docs[i]['title']}")
            if not game.found:
                print("Nothing yet. Try: search door log 14 august")
        elif command in ("ask", "show", "accuse", "trace") and words:
            who, args = words[0].lower(), words[1:]
            if who not in game.suspects:
                print("Suspects: " + ", ".join(game.suspects))
            elif command == "trace":
                for step in game.suspects[who].steps or ["No turns yet."]:
                    print(step if isinstance(step, str) else "  ".join(f"{k}: {v}" for k, v in step.items()))
            elif command == "ask" and args:
                print(f"{game.suspects[who].name}: {game.ask(who, ' '.join(args))}")
            elif command == "show" and args:
                print(f"{game.suspects[who].name}: {game.show(who, args[0].upper())}")
            elif command == "accuse":
                solved, verdict = game.accuse(who, [a.upper().strip(",") for a in args])
                print(verdict)
                if solved:
                    return
            else:
                print(HELP)
        else:
            print(HELP)


if __name__ == "__main__":
    main()
