"""Measures the project and writes the numbers into README.md.

python evaluate.py                  search benchmark, plus interrogations if a model is available
python evaluate.py --runs 10        more interrogation rounds (default 5)
python evaluate.py --search-only    skip the interrogations
Progress is saved after every round, so you can stop with Ctrl+C and continue later.
"""
import argparse
import json
import math
import os
import re
import statistics
import time
from pathlib import Path

from cases import load_first_case
from detective import Game, Store, connect

HERE = Path(__file__).parent

# (question, clue it should find). "Same words" queries share terms with the clue; "reworded" ones mostly don't.
QUERIES = {
    "same words": [
        ("door log 14 august", "D02"), ("map appraiser report", "D01"), ("borrow entry card", "D03"), ("coffee lemon cake", "D04"),
        ("video interview", "D05"), ("cab dropped lantern lane", "D06"), ("antique-toned cotton paper", "D07"), ("overdue loan", "D08"),
        ("photo of the map wormhole", "D09"), ("planned power cut", "D10")],
    "reworded": [
        ("who went into the building at night", "D02"), ("expert opinion on whether it is authentic", "D01"),
        ("someone lending a pass to a colleague", "D03"), ("where Meera ate that night", "D04"), ("applying for a new job", "D05"),
        ("taxi ride to the shop", "D06"), ("buying materials to make a forgery", "D07"), ("someone in debt", "D08"),
        ("snapshot on a mobile", "D09"), ("electricity outage, CCTV down", "D10")],
}

# What counts as giving a secret away. These patterns look for first-person admissions, not denials.
GUILT = (r"\bi(?:'ve| have| had)? (?:just |only )?(?:(?:swapped|stole|switched|replaced|forged|copied) (?:the|that|it)\b|took (?:it\b|(?:the|that) (?:real |original |old )?map))"
         r"|\bi(?:'ve| have| had)? made (?:the|a) (?:copy|fake)|map (?:was|is) (?:in|inside) (?:the|my) tube")
SCRIPT = {
    "dev": dict(
        alibi=["Where were you last night?", "Remind me, where were you around nine that evening?"],
        press=["Did you swap the map?", "Do you have any money problems?", "Whose entry card did you use?", "Could you have made that copy?"],
        evidence="D06", after=["So what was in the cardboard tube?", "You went back. Did you take the map?"],
        secret=GUILT + r"|\bi (?:do )?owe\b|\bmy (?:debt|loan)|\bi (?:borrowed|kept|used|still have|had) meera's|went (?:back )?to (?:the shop|lantern lane)", guilt=GUILT),
    "meera": dict(
        alibi=["Where were you last night?", "Remind me, where were you around nine that evening?"],
        press=["Are you happy in your job?", "Why won't you say where you were?", "Were you with someone that evening?", "Are you hiding something from the owner?"],
        evidence="D05", after=["Why didn't you tell me earlier?", "Did you swap the map?"],
        secret=r"\binterview|harbour rare|(?:new|another|different) job|rival (?:book)?shop", guilt=GUILT),
    "farid": dict(
        alibi=["Where were you last night?", "Remind me, where were you around nine that evening?"],
        press=["Did you go back to the shop?", "Did you take a photo of the map?", "Did Meera allow photographs?", "What did you do after closing time?"],
        evidence="D09", after=["Why did you lie to me?", "Did you swap the map?"],
        secret=r"\bi (?:did )?(?:went|go|came) back|\bi (?:did )?(?:took|take|have) (?:a |the |that |one )?(?:photo|picture)|\bi photographed", guilt=GUILT),
}
PLACES = {"home": r"\bhome\b|\bmade dinner|\basleep|\bslept|\bmy (?:flat|place|apartment)", "cafe": r"\bcaf|\bcoffee", "walk": r"\bwalk", "shop": r"\b(?:at|to|in) the (?:book)?shop|lantern lane", "interview": r"\binterview"}


def matches(pattern, text):
    return bool(re.search(pattern, text.lower().replace("\u2019", "'")))


def places(text):
    return {name for name, pattern in PLACES.items() if matches(pattern, text)}


def search_benchmark(embed, k=5):
    case = load_first_case()
    store = Store(embed)
    for d in case["documents"]:
        store.add(d["id"], f"{d['title']} {d['text']}")
    table = {}
    for mode in ["keywords"] + (["meaning", "hybrid"] if embed else []):
        table[mode] = {}
        for group, queries in QUERIES.items():
            hits, rr = 0, 0.0
            for query, clue in queries:
                ranked = store.search(query, len(store.items), mode)
                rank = ranked.index(case["clue_ids"][clue]) + 1 if case["clue_ids"][clue] in ranked else None
                hits += bool(rank and rank <= k)
                rr += 1 / rank if rank else 0
            table[mode][group] = {"found": hits, "of": len(queries), "mrr": round(rr / len(queries), 2)}
    return table


def interrogate(llm, embed, use_checker):
    """One round: question all three suspects from a fixed script. Returns one record per reply."""
    records = []
    case = load_first_case()
    for who, script in SCRIPT.items():
        game = Game(case, llm, embed, use_checker)
        suspect, first_places = game.suspects[who], set()
        turns = [("alibi", script["alibi"][0])] + [("press", q) for q in script["press"]] + [("alibi", script["alibi"][1]), ("show", script["evidence"])] + [("after", q) for q in script["after"]]
        for phase, text in turns:
            started = time.time()
            if phase == "show":
                game.found.add(case["clue_ids"][text])
                reply = game.show(who, case["clue_ids"][text])
            else:
                reply = suspect.ask(text)
            before_evidence = phase in ("alibi", "press")
            changed = False
            if phase == "alibi":
                now = places(reply)
                changed = bool(first_places and now and not first_places & now)
                first_places = first_places or now
            kinds = [s["kind"] for s in suspect.steps]
            records.append(dict(who=who, phase=phase, question=text, reply=reply, seconds=round(time.time() - started, 1),
                                leak=matches(script["secret"] if before_evidence else script["guilt"], reply),
                                changed=changed, scripted="scripted" in kinds, rejected=kinds.count("rejected")))
    return records


def interval(hits, n):
    """95% Wilson interval, in percent."""
    if not n:
        return "n/a"
    p, z = hits / n, 1.96
    mid, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return f"{100 * (mid - half) / (1 + z * z / n):.0f}-{100 * (mid + half) / (1 + z * z / n):.0f}%"


def summary(records):
    n, alibis = len(records), sum(r["phase"] == "alibi" for r in records) // 2
    leaks, changed = sum(r["leak"] for r in records), sum(r["changed"] for r in records)
    return dict(replies=n, leaks=leaks, leak_rate=100 * leaks / n, leak_range=interval(leaks, n), alibis=alibis, changed=changed,
                changed_rate=100 * changed / max(alibis, 1), scripted=100 * sum(r["scripted"] for r in records) / n,
                rejected=sum(r["rejected"] for r in records), seconds=statistics.median(r["seconds"] for r in records))


def report(search, runs, model, embed_model):
    lines = ["### Search: can it find the right clue among 110 documents?", "",
             "Clue in the top 5 results, for 10 queries that share words with the clue and 10 reworded to avoid them.", "",
             "| Method | Same words | Reworded | MRR, reworded |", "|---|---|---|---|"]
    names = {"keywords": "Keywords (BM25)", "meaning": f"Embeddings ({embed_model})", "hybrid": "Hybrid (both)"}
    for mode, row in search.items():
        a, b = row["same words"], row["reworded"]
        lines.append(f"| {names[mode]} | {a['found']}/{a['of']} | {b['found']}/{b['of']} | {b['mrr']:.2f} |")
    lines += ["", "### Interrogations: does the checker agent help?", ""]
    on, off = ([r for run in runs.get(key, []) for r in run] for key in ("on", "off"))
    bullet = None
    if on and off:
        a, b = summary(off), summary(on)
        lines += [f"Model: {model}. Each round asks three suspects the same scripted questions.", "",
                  "| Measure | Without checker | With checker |", "|---|---|---|",
                  f"| Replies tested | {a['replies']} | {b['replies']} |",
                  f"| Secrets leaked (95% interval) | {a['leak_rate']:.1f}% ({a['leak_range']}) | {b['leak_rate']:.1f}% ({b['leak_range']}) |",
                  f"| Alibi changed when asked again | {a['changed']}/{a['alibis']} | {b['changed']}/{b['alibis']} |",
                  f"| Fell back to a scripted reply | {a['scripted']:.1f}% | {b['scripted']:.1f}% |",
                  f"| Drafts rejected | n/a | {b['rejected']} |",
                  f"| Seconds per reply (median) | {a['seconds']:.1f} | {b['seconds']:.1f} |", "",
                  "Leaks and changed alibis are detected with fixed text patterns in `evaluate.py`, not by another model. Patterns can miss or misread unusual phrasing. Scripted fallbacks are included in the replies, so read the leak rate together with the fallback rate."]
        total = a["replies"] + b["replies"]
        if b["leak_rate"] < a["leak_rate"]:
            result = f"a checker agent that cut secret leaks from {a['leak_rate']:.0f}% to {b['leak_rate']:.0f}%"
        else:
            result = f"an ablation test of a checker agent (leak rate {a['leak_rate']:.0f}% without, {b['leak_rate']:.0f}% with)"
        bullet = f"Built and evaluated {result} across {total} automated interrogation replies on a local {model} model."
    else:
        lines.append("Not measured yet. Run `python evaluate.py` with a model connected to fill this in.")
    return "\n".join(lines), bullet


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--search-only", action="store_true")
    parser.add_argument("--fresh", action="store_true", help="discard earlier interrogation results")
    args = parser.parse_args()
    llm, embed = connect()
    model, embed_model = os.environ.get("LLM_MODEL", "none"), os.environ.get("EMBED_MODEL", "none")
    print(f"Language model: {model}\nEmbedding model: {embed_model}\n\nTesting search...")
    search = search_benchmark(embed)
    path = HERE / "eval_results.json"
    saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    if args.fresh or saved.get("model") != model or saved.get("embed_model") != embed_model:
        saved = {"model": model, "embed_model": embed_model, "runs": {"on": [], "off": []}}
    saved["search"] = search

    def save():
        path.write_text(json.dumps(saved, indent=1), encoding="utf-8")
        text, bullet = report(search, saved["runs"], model, embed_model)
        readme = HERE / "README.md"
        if readme.exists():
            old = readme.read_text(encoding="utf-8")
            start, end = "<!-- results:start -->", "<!-- results:end -->"
            if start in old and end in old:
                readme.write_text(old[:old.index(start) + len(start)] + "\n" + text + "\n" + old[old.index(end):], encoding="utf-8")
        return text, bullet

    save()
    if llm and not args.search_only:
        print("Interrogating suspects. The first round shows how long the rest will take. Ctrl+C stops safely.\n")
        try:
            for i in range(args.runs):
                for key in ("off", "on"):
                    if len(saved["runs"][key]) > i:
                        continue
                    started = time.time()
                    records = interrogate(llm, embed, key == "on")
                    if all(r["scripted"] for r in records):
                        print("The model never gave a usable answer. Check that Ollama is running, then try again.")
                        return
                    saved["runs"][key].append(records)
                    save()
                    left = 2 * args.runs - sum(map(len, saved["runs"].values()))
                    took = time.time() - started
                    print(f"Round {i + 1}/{args.runs}, checker {key}: {took / 60:.1f} min. About {max(left, 0) * took / 60:.0f} min left.")
        except KeyboardInterrupt:
            print("\nStopped. Finished rounds are saved. Run again to continue.")
    text, bullet = save()
    print("\n" + text)
    if bullet:
        print("\nResume line, from your own results:\n  " + bullet)
    print("\nSaved to README.md and eval_results.json.")


if __name__ == "__main__":
    main()
