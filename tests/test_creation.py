"""A creation from the request to the tested result, with scripted AIs."""
import json
import time
import unittest
from unittest import mock

from common import PROJECTS, Base
import api
import core
import created
import creation
import history
import parallel
import projects
import team
import workers

ANALYSIS = """TITLE: Contador de café
TYPE: {type}
LEVEL: medium
RESEARCH: {research}
PROTOTYPE: {prototype}
QUESTION: {question}
ANALYSIS:
Comparei duas abordagens e escolhi a segunda."""
PAGE = "<!DOCTYPE html><html><body><b id='n'>0</b></body></html>"
SPEC = "# Objetivo\nContar cafés.\n\nEVALS:\nE1 [test] O botão soma um\nE2 [review] O texto é claro"
DOC_SPEC = "# Objetivo\nExplicar.\n\nEVALS:\nE1 [review] Explica o preço\nE2 [review] Cita o prazo"
TESTS = "```js\ncheck('E1: soma', () => true)\n```"
GOOD = {"passed": ["E1: soma"], "failed": [], "errors": [], "findings": []}
BAD = {"passed": [], "failed": ["E1: soma: returned false"], "errors": [], "findings": []}


def analysis(**fields):
    return ANALYSIS.format(**{"type": "app", "research": "none", "prototype": "none", "question": "none", **fields})


class Creation(Base):
    def setUp(self):
        super().setUp()
        core.sql("INSERT INTO providers(name,url,key) VALUES('demo','http://127.0.0.1:1/','k')")
        for name in ("Claude", "ChatGPT"):
            team.enable_ai(name, False)
        team.save_ai("Solo", "x", ["text", "code"], "hard", 1, "demo", False)
        self.asked = []

    def play(self, *answers):
        """Let the engine run while the AI has answers. An answer is text, or (text, cut)."""
        answers = list(answers)

        def answer(name, prompt, level="medium", system=""):
            self.asked.append(prompt)
            text = answers.pop(0)
            text, cut = text if isinstance(text, tuple) else (text, False)
            return text, 0.01, 100, cut
        with mock.patch.object(api, "ask_api", answer):
            for _ in range(60):
                creation.advance()
                if not answers or not api.work_api():
                    break
            creation.advance()
        self.assertEqual(answers, [], "answers nobody asked for")

    def row(self, c):
        return created.find(c)

    def test_app_from_start_to_finish_without_asking(self):
        c = creation.start("Um contador de café")
        self.play(analysis(prototype="twin", research="preço do café"), "Pesquisa: R$ 30.", PAGE)
        self.assertEqual(self.row(c)["stage"], "trial")
        page = creation.next_page()
        creation.ran(c, page["run"], {"findings": ["pico: 40 por minuto"]})
        self.play(SPEC, "OK", TESTS, PAGE, "OK")
        r = self.row(c)
        self.assertEqual((r["stage"], r["status"]), ("check", "running"))
        spec_prompt = next(p for p in self.asked if "Do not create it yet. Write" in p)
        for needed in ("pico: 40 por minuto", "R$ 30", "Comparei duas"):
            self.assertIn(needed, spec_prompt)
        page = creation.next_page()
        self.assertIn("E1: soma", page["html"])
        creation.ran(c, page["run"], GOOD)
        r = self.row(c)
        self.assertEqual((r["status"], [e["ok"] for e in created.scorecard(r)]), ("done", [True, True, True]))
        self.assertGreater(r["cost"], 0.05)
        home = projects.by_id(r["project_id"])
        self.assertEqual((home["name"], home["version"]), ("Contador de café", 1))
        self.assertIn("Contar cafés", home["spec"])
        kinds = [h["kind"] for h in history.timeline(home["id"])]
        self.assertEqual(kinds, ["answer", "spec", "decision", "request"])  # the stages do not flood the history

    def test_tests_are_written_before_the_page(self):
        c = creation.start("Um contador")
        self.play(analysis(), SPEC, "OK", TESTS)
        self.assertEqual((self.row(c)["stage"], self.row(c)["result"]), ("build", None))

    def built(self):
        c = creation.start("Um contador")
        self.play(analysis(), SPEC, "OK", TESTS, PAGE, "OK")
        return c

    def test_failure_goes_back_then_tests_are_audited_then_it_stops(self):
        c = self.built()
        creation.ran(c, self.row(c)["runs"], BAD)
        self.play(PAGE, "OK")
        self.assertIn("E1: soma: returned false", self.asked[-2])
        creation.ran(c, self.row(c)["runs"], BAD)
        self.play(TESTS)
        self.assertIn("Never weaken a test", self.asked[-1])
        creation.ran(c, self.row(c)["runs"], BAD)
        self.play(PAGE, "OK")
        creation.ran(c, self.row(c)["runs"], BAD)
        r = self.row(c)
        self.assertEqual((r["status"], created.scorecard(r)[0]["ok"]), ("doubt", False))  # never called finished

    def test_old_or_invented_reports_do_not_count(self):
        c = self.built()
        run = self.row(c)["runs"]
        creation.ran(c, run - 1, GOOD)
        creation.ran(c, run, {"stalled": True})
        creation.ran(c, run, "x")
        self.assertEqual(self.row(c)["status"], "running")

    def test_errors_and_missing_tests_are_not_success(self):
        c = self.built()
        creation.ran(c, self.row(c)["runs"], {"errors": ["x is not defined"]})
        self.assertEqual(self.row(c)["stage"], "audit")  # no test ran at all: the tests are the suspects

    def test_document(self):
        c = creation.start("Explique o preço")
        self.play(analysis(type="document"), DOC_SPEC, "OK", "Custa 30, em 5 dias.", "OK")
        r = self.row(c)
        self.assertEqual((r["status"], r["result"]), ("done", "Custa 30, em 5 dias."))
        self.assertIn("Custa 30", history.timeline(r["project_id"])[0]["text"])

    def test_document_with_a_failed_eval_says_which(self):
        c = creation.start("Explique o preço")
        self.play(analysis(type="document"), DOC_SPEC, "OK", "Custa 30.", "FIX\nE2: falta o prazo", "Custa 30!", "FIX\nE2: falta o prazo")
        r = self.row(c)
        self.assertEqual((r["status"], [e["ok"] for e in created.scorecard(r)]), ("doubt", [None, False]))

    def test_asks_only_in_the_analysis(self):
        c = creation.start("Faça aquilo")
        self.play(analysis(question="Aquilo o quê?"))
        self.assertEqual((self.row(c)["status"], self.row(c)["question"]), ("question", "Aquilo o quê?"))
        creation.reply(c, "Um contador")
        self.play(analysis(type="document"), DOC_SPEC, "OK", "NEED_ANSWER: qual cor?")
        self.assertIn("Um contador", self.asked[1])
        self.assertEqual((self.row(c)["status"], self.row(c)["stage"]), ("running", "build"))
        self.play("Pronto.", "OK")
        self.assertIn("Nobody can answer", self.asked[-2])
        self.assertEqual(self.row(c)["status"], "done")

    def test_bad_answers_are_tried_again_then_it_stops(self):
        c = creation.start("Um contador")
        self.play("Claro!", analysis(), "sem avaliações", "OK", SPEC, "OK", "não sei", TESTS, (PAGE, True), "<html>", "OK", "nada", "OK")
        r = self.row(c)
        self.assertEqual((r["status"], r["stage"]), ("failed", "build"))
        creation.reply(c)
        self.play(PAGE, "OK")
        self.assertEqual(self.row(c)["stage"], "check")

    def test_eval_without_a_test_is_judged_instead(self):
        c = creation.start("Um contador")
        self.play(analysis(), SPEC.replace("E2 [review]", "E2 [test]"), "OK", TESTS)
        self.assertEqual([e["how"] for e in json.loads(self.row(c)["evals"])], ["test", "review"])

    def test_change_after_the_end_keeps_the_work(self):
        c = self.built()
        creation.ran(c, self.row(c)["runs"], GOOD)
        creation.reply(c, "Deixe azul")
        self.play(SPEC, "OK", TESTS, PAGE, "OK")
        self.assertIn("Deixe azul", self.asked[-2])
        self.assertIn("Current version, to improve", self.asked[-2])
        self.assertEqual(projects.by_id(self.row(c)["project_id"])["version"], 2)

    def test_prototype_does_not_wait_forever(self):
        c = creation.start("Um contador")
        self.play(analysis(prototype="sketch"), PAGE)
        creation.advance()
        self.assertEqual(self.row(c)["stage"], "trial")
        core.sql("UPDATE creations SET updated=?", time.time() - 500)
        creation.advance()
        self.assertEqual(self.row(c)["stage"], "spec")

    def test_waits_and_says_why_when_nobody_can_work(self):
        team.enable_ai("Solo", False)
        c = creation.start("Um contador")
        creation.advance()
        self.assertEqual(created.overview()[0]["wait"]["code"], "no_ai_ready")
        team.enable_ai("Solo", True)
        self.play(analysis())
        self.assertEqual((self.row(c)["stage"], self.row(c)["wait"]), ("spec", None))

    def test_cancel(self):
        c = creation.start("Um contador")
        creation.advance()
        creation.cancel(c)
        creation.advance()
        self.assertEqual((self.row(c)["status"], core.one("SELECT status FROM tasks")["status"]), ("cancelled", "cancelled"))

    def test_folder_only_with_permission(self):
        team.enable_ai("Claude", True)
        workers.next_task("pc", PROJECTS, ["claude"])
        for name, kind in (("notes", "app"), ("site", "folder")):
            c = creation.start("Crie um botão", name)
            creation.advance()
            t = workers.next_task("pc", PROJECTS, ["claude"])
            self.assertEqual((t["project"], t["edit"], "or folder" in t["prompt"]), (name, False, kind == "folder"))
            workers.report("pc", t["id"], "done", analysis(type="folder"), 10)
            creation.advance()
            self.assertEqual(self.row(c)["type"], kind)
            creation.cancel(c)

    def test_folder_edits_go_through_the_project_tests(self):
        team.enable_ai("Claude", True)
        team.enable_ai("Solo", False)
        c = creation.start("Crie um botão", "site") if workers.next_task("pc", PROJECTS, ["claude"]) is None else None
        for text in (analysis(type="folder"), DOC_SPEC, "OK"):
            creation.advance()
            t = workers.next_task("pc", PROJECTS, ["claude"])
            workers.report("pc", t["id"], "done", text, 10)
        creation.advance()
        t = workers.next_task("pc", PROJECTS, ["claude"])
        self.assertEqual((t["edit"], t["project"]), (True, "site"))
        workers.report("pc", t["id"], "done", "Feito", 10, diff="+botao", tested=True)
        t = workers.next_task("pc", PROJECTS, ["claude"])
        self.assertIn("E1 Explica o preço", t["prompt"])
        workers.report("pc", t["id"], "done", "OK", 10)
        creation.advance()
        self.assertEqual(self.row(c)["status"], "done")

    def test_several_ais_build_the_parts_at_the_same_time(self):
        team.enable_ai("Claude", True)
        team.enable_ai("Solo", False)
        take = lambda: workers.next_task("pc", PROJECTS, ["claude"], 3)
        take()
        parts = "PARTS:\n1. Carrinho | files: cart.py | after: -\n2. Frete | files: frete.py | after: -\n\n"
        for ending in ("done", "failed"):
            c = creation.start("Crie um carrinho", "site")
            for text in (analysis(type="folder"), DOC_SPEC.replace("EVALS", parts + "EVALS", 1), "OK"):
                creation.advance()
                t = take()
                workers.report("pc", t["id"], "done", text, 10)
            self.assertIn("add a line PARTS:", self.task(t["id"])["prompt"])
            creation.advance()
            self.assertNotIn("PARTS", self.row(c)["spec"])
            a, b = take(), take()  # both at once, and the last look waits for them
            self.assertIn("only this part: Carrinho", a["prompt"])
            self.assertIn("only this part: Frete", b["prompt"])
            self.assertIsNone(take())
            workers.report("pc", a["id"], "done", "Feito", 10, diff="+a", tested=True)
            workers.report("pc", b["id"], ending, "Feito", 10, diff="+b", tested=True)
            parallel.advance()
            creation.advance()
            whole = take()
            if ending == "done":
                self.assertIn("- Frete: frete.py", whole["prompt"])
                workers.report("pc", whole["id"], "done", "Tudo certo", 10, diff="", tested=True)
                self.assertIn("E1 Explica o preço", take()["prompt"])  # the evals are checked on the whole
                workers.report("pc", whole["id"], "done", "OK", 10)
                creation.advance()
                self.assertEqual((self.row(c)["status"], self.row(c)["tokens"]), ("done", 70))
            else:  # one AI goes on from what is there
                self.assertIn("part 2 did not finish", whole["prompt"])
                self.assertNotIn("only this part", whole["prompt"])
                creation.cancel(c)

    def test_texts_are_encrypted_and_leave_with_the_project(self):
        c = creation.start("Um segredo de café")
        raw = core.db.execute("SELECT request FROM creations").fetchone()[0]
        self.assertIsInstance(raw, bytes)
        import tasks
        tasks.delete_project(self.row(c)["project_id"])
        self.assertIsNone(core.one("SELECT 1 FROM creations"))

    def test_limits(self):
        self.refused("no_prompt", creation.start, " ")
        self.refused("too_long", creation.start, "x" * 20_001)
        for i in range(creation.MAX_ACTIVE):
            creation.start("igual")
        self.refused("queue_full", creation.start, "igual")
        self.refused("no_prompt", creation.reply, created.overview()[0]["id"], "x")


if __name__ == "__main__":
    unittest.main()
