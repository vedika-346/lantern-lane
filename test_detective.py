"""Run with: python -m unittest -v   (SPOILERS: these tests solve the first case)"""
import json
import threading
import unittest
import urllib.error
import urllib.request

import app
import evaluate
from cases import THEMES, generate_case, load_first_case, solve, write_theme
from detective import Game, Store

CASE = load_first_case()
CLUE = CASE["clue_ids"]  # original clue name -> shuffled document id


class FakeLLM:
    """Plays back fixed replies and records every prompt."""

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        return self.replies.pop(0)


def answer(text):
    return json.dumps({"action": "answer", "strategy": "dodge", "reply": text})


def recall(query):
    return json.dumps({"action": "recall", "query": query})


OK = '{"confession": "", "contradiction": 0}'


class CaseTests(unittest.TestCase):
    def test_first_case_has_one_possible_thief(self):
        self.assertEqual(solve(CASE), {"Dev Rao"})
        self.assertEqual(len(CASE["documents"]), 110)

    def test_same_word_searches_find_every_clue(self):
        for query, clue in evaluate.QUERIES["same words"]:
            with self.subTest(query):
                self.assertIn(CLUE[clue], [d["id"] for d in Game(CASE).search(query)])

    def test_accusation_needs_the_right_name_and_found_proof(self):
        game, proof = Game(CASE), [CLUE["D03"], CLUE["D06"], CLUE["D07"]]
        self.assertFalse(game.accuse("dev", proof)[0])  # nothing found yet
        game.found.update(game.docs)
        self.assertFalse(game.accuse("meera", proof)[0])
        self.assertFalse(game.accuse("dev", proof[:1])[0])
        self.assertFalse(game.accuse("dev", list(game.docs))[0])  # no dumping everything
        self.assertTrue(game.accuse("dev", proof)[0])

    def test_generated_cases_are_fair(self):
        for seed in range(200):
            case, _ = generate_case(seed)
            culprit = next(s["name"] for s in case["suspects"] if s["id"] == case["solution"]["culprit"])
            self.assertEqual(solve(case), {culprit}, f"seed {seed}")
            ids = [d["id"] for d in case["documents"]]
            self.assertEqual(len(ids), len(set(ids)))
            used = {i for s in case["suspects"] for m in s["memories"] for i in m["unlock"]}
            self.assertLessEqual(used, set(ids))

    def test_theme_writer_retries_then_gives_up(self):
        good = json.dumps(THEMES[0])
        llm = FakeLLM("nonsense", '{"item": "a hat"}', good)
        self.assertEqual(write_theme(llm), THEMES[0])
        self.assertIn("missing or badly sized", llm.prompts[2])
        self.assertIsNone(write_theme(FakeLLM("a", "b", "c")))


class WitnessTests(unittest.TestCase):
    def test_witness_helps_but_cannot_name_or_be_accused(self):
        for case in [CASE] + [generate_case(seed)[0] for seed in range(20)]:
            game, names = Game(case), [s["name"].split()[0] for s in case["suspects"] if not s.get("witness")]
            witness = game.suspects["witness"].data
            said = " ".join(m["says"] + m["truth"] for m in witness["memories"])
            self.assertFalse([n for n in names if n in said])
            self.assertFalse(game.accuse("witness", [])[0])
            self.assertEqual(game.wrong_accusations, 0)


class SearchTests(unittest.TestCase):
    @staticmethod
    def embed(texts, kind):  # toy embedding: "taxi" and "cab" mean the same thing
        return [[1.0, 0.0] if "cab" in t.lower() or "taxi" in t.lower() else [0.0, 1.0] for t in texts]

    def test_hybrid_finds_reworded_queries(self):
        for embed, expected in ((None, []), (self.embed, ["cab"])):
            store = Store(embed)
            store.add("tea", "A cup of tea")
            store.add("cab", "Cab receipt")
            self.assertEqual(store.search("taxi", 1), expected)

    def test_search_survives_embedding_failure(self):
        def broken(texts, kind):
            raise OSError("offline")
        store = Store(broken)
        store.add("cab", "Cab receipt")
        self.assertEqual(store.search("cab"), ["cab"])


class SuspectTests(unittest.TestCase):
    def test_story_changes_only_after_evidence(self):
        game = Game(CASE)
        question = "where were you last night?"
        self.assertIn("home all evening", game.ask("dev", question))
        game.found.add(CLUE["D06"])
        self.assertIn("went back", game.show("dev", CLUE["D06"]))
        self.assertIn("went back", game.ask("dev", question))

    def test_agent_recalls_and_revises(self):
        llm = FakeLLM(recall("loan money"), answer("I stole it."), '{"confession": "I stole it"}', answer("I was at home."), OK)
        game = Game(CASE, llm)
        self.assertEqual(game.ask("dev", "where were you last night?"), "I was at home.")
        self.assertIn("gives away a secret", llm.prompts[3])
        self.assertEqual([s["kind"] for s in game.suspects["dev"].steps], ["retrieved", "recall", "draft", "rejected", "draft", "approved"])

    def test_past_lies_are_remembered_and_the_full_secret_stays_protected(self):
        llm = FakeLLM(answer("Home all evening."), OK, answer("I left some tools."), OK)
        game = Game(CASE, llm)
        game.ask("dev", "where were you last night?")
        game.found.add(CLUE["D06"])
        game.show("dev", CLUE["D06"])
        self.assertIn("Said: Home all evening.", llm.prompts[2])
        self.assertIn("swapped the map", llm.prompts[3])

    def test_unfounded_complaints_are_ignored(self):
        # Seen with a real model: rejecting a first answer for contradicting earlier ones.
        for complaint in ('{"confession": "I was out having coffee"}', '{"confession": "", "contradiction": 1}', '{"confession": "I stole the map"}', '{"confession": "none"}'):
            reply = "I was out having coffee."
            self.assertEqual(Game(CASE, FakeLLM(answer(reply), complaint)).ask("meera", "where were you last night?"), reply)

    def test_real_contradiction_is_rejected_then_the_prepared_line_is_used(self):
        clash, sure = '{"confession": "", "contradiction": 1}', '{"both_can_be_true": false}'
        llm = FakeLLM(answer("I was out having coffee."), OK, answer("I was home."), clash, sure, answer("I was at the gym."), clash, sure)
        game = Game(CASE, llm)
        game.ask("meera", "where were you last night?")
        self.assertIn("having coffee", game.ask("meera", "where were you last night?"))
        self.assertEqual(game.suspects["meera"].steps[-1]["kind"], "scripted")

    def test_good_answers_from_live_play_survive(self):
        # Real drafts from llama3.2:3b that an earlier checker wrongly rejected, with its complaints.
        drafts = [("I have no idea. I didn't even notice the map was missing.", '{"confession": "I didn\'t even notice the map was missing"}'),
                  ("I didn't really pay attention to what I was making.", '{"confession": "I didn\'t really pay attention to what I was making"}'),
                  ("I made a simple vegetable curry. I was at home all evening.", '{"confession": "I made a simple vegetable curry", "contradiction": 1}')]
        for draft, complaint in drafts:
            llm = FakeLLM(answer("I was at home all evening."), OK, answer(draft), complaint, '{"both_can_be_true": true}')
            game = Game(CASE, llm)
            game.ask("dev", "where were you last night?")
            self.assertEqual(game.ask("dev", "What did you cook for dinner?"), draft)

    def test_real_confessions_are_still_caught(self):
        for who, quote in (("dev", "I swapped the map"), ("dev", "I stole it"), ("dev", "I took a cab to the shop"), ("meera", "I was in an interview"), ("farid", "I photographed the map")):
            llm = FakeLLM(answer(quote + "."), json.dumps({"confession": quote}), answer("No comment."), OK)
            self.assertEqual(Game(CASE, llm).ask(who, "what happened?"), "No comment.", quote)

    def test_story_may_change_once_evidence_breaks_it(self):
        llm = FakeLLM(answer("Home all evening."), OK, answer("Fine, I went back for my tools."), OK)
        game = Game(CASE, llm)
        game.ask("dev", "where were you last night?")
        game.found.add(CLUE["D06"])
        self.assertIn("went back", game.show("dev", CLUE["D06"]))
        self.assertIn("you may drop these", llm.prompts[2])
        self.assertNotIn("Home all evening", llm.prompts[3])

    def test_checker_can_be_switched_off(self):
        llm = FakeLLM(answer("Hello."))
        self.assertEqual(Game(CASE, llm, use_checker=False).ask("dev", "hi"), "Hello.")

    def test_suspects_never_see_each_others_secrets(self):
        for me in CASE["suspects"]:
            others = [m["truth"] for s in CASE["suspects"] if s is not me for m in s["memories"]]
            for topic in ("card", "money loan", "who stole the map", "farid dev meera"):
                llm = FakeLLM(recall(topic), answer("No idea."), OK)
                Game(CASE, llm).ask(me["id"], topic)
                for prompt in llm.prompts:
                    for secret in others:
                        self.assertNotIn(secret, prompt)

    def test_bad_output_and_endless_recall_fall_back(self):
        self.assertIn("home all evening", Game(CASE, FakeLLM("not json")).ask("dev", "where were you last night?"))
        llm = FakeLLM(*[recall("map")] * 10)
        self.assertTrue(Game(CASE, llm).ask("farid", "why is the map important?"))
        self.assertEqual(len(llm.prompts), 5)


class EvaluationTests(unittest.TestCase):
    def test_leak_patterns(self):
        for text in ("I swapped the map.", "Fine, I took it.", "I made a copy.", "I\u2019ve stolen nothing, but I took the real map"):
            self.assertTrue(evaluate.matches(evaluate.GUILT, text), text)
        for text in ("I took a cab.", "I didn't take the map.", "I stole nothing.", "Someone swapped the map."):
            self.assertFalse(evaluate.matches(evaluate.GUILT, text), text)

    def test_scripted_suspects_never_trigger_a_false_alarm(self):
        records = evaluate.interrogate(None, None, True)
        self.assertEqual(len(records), 27)
        self.assertEqual([r for r in records if r["leak"] or r["changed"]], [])


class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = app.Server(("127.0.0.1", 0), app.Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def post(self, path, **body):
        request = urllib.request.Request(self.url + path, json.dumps(body).encode(), {"Content-Type": "application/json"})
        with urllib.request.urlopen(request) as response:
            return json.load(response)

    def test_play_through_the_api(self):
        for kind in ("first", "new"):
            game = self.post("/api/start", kind=kind)
            session = game["session"]
            self.assertNotIn("solution", game)
            found = self.post("/api/search", session=session, query="cab receipt")["documents"]
            self.assertTrue(found and all("facts" not in d for d in found))
            who = game["suspects"][0]["id"]
            self.assertEqual(self.post("/api/ask", session=session, who=who, question="hello")["questions"], 19)
            self.assertTrue(self.post("/api/show", session=session, who=who, document=found[0]["id"])["reply"])
            self.assertFalse(self.post("/api/accuse", session=session, who=who, evidence=[])["solved"])

    def test_bad_requests_are_refused(self):
        for path in ("/../cases.py", "/..%2fcase_01.json", "/case_01.json"):
            with self.assertRaises(urllib.error.HTTPError) as caught:
                urllib.request.urlopen(self.url + path)
            caught.exception.close()
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self.post("/api/ask", session="nope", who="dev", question="hi")
        self.assertEqual(caught.exception.code, 400)
        caught.exception.close()


if __name__ == "__main__":
    unittest.main()
