"""The real test of a page: what the watcher reports, and what a page can never do."""
import os
import unittest

import common  # noqa: F401
import browser
import pages

GOOD = """<!DOCTYPE html><html><head><title>x</title></head><body><button id="more">+</button><b id="n">0</b>
<script>let n = 0, wait = 3; const check = 1; more.onclick = () => (document.getElementById('n').textContent = ++n); window.FINDINGS = ['peak: 40 per minute', { queue: 3 }];
let frames = 0; (function draw() { frames++; requestAnimationFrame(draw); })();</script></body></html>"""
TESTS = """check('E1: counts', () => { more.click(); return document.getElementById('n').textContent === '1'; });
check('E2: animates', async () => { const a = frames; await wait(300); if (frames <= a) throw new Error('still'); });
check('E3: wrong </script> on purpose', () => false);"""
PROGRAM = os.environ.get("SKYNET_TEST_BROWSER") or browser.find_browser()


class Extract(unittest.TestCase):
    def test_page_in_an_answer(self):
        self.assertEqual(pages.page_in("Here it is:\n```html\n<html><p>a</p></html>\n```\nDone."), "<html><p>a</p></html>")
        self.assertIsNone(pages.page_in("<!DOCTYPE html><html><p>cut in the mid"))
        self.assertIsNone(pages.page_in("no page"))

    def test_tests_in_an_answer(self):
        self.assertEqual(pages.tests_in("```js\ncheck('E1', f)\n```"), "check('E1', f)")
        self.assertIsNone(pages.tests_in("I cannot write tests."))

    def test_watcher_comes_before_the_page(self):
        page = pages.runnable(GOOD, TESTS, 7)
        self.assertLess(page.index("skynetTests'"), page.index("let n = 0,"))
        self.assertLess(page.index("let n = 0,"), page.index("E1: counts"))
        self.assertNotIn("wrong </script>", page)

    def test_report_is_never_trusted(self):
        self.assertIsNone(pages.clean_report("x"))
        self.assertIsNone(pages.clean_report({"stalled": True}))
        r = pages.clean_report({"passed": ["a" * 9000] * 900, "failed": 3, "errors": [{}]})
        self.assertEqual((len(r["passed"]), len(r["passed"][0]), r["failed"], r["errors"]), (80, 400, [], ["{}"]))


@unittest.skipUnless(PROGRAM, "no browser on this machine")
class Real(unittest.TestCase):
    def run_page(self, page, tests=""):
        report = pages.clean_report(browser.run_page(PROGRAM, pages.runnable(page, tests, 1)))
        self.assertIsNotNone(report, "the browser gave no report")
        return report

    def test_runs_the_tests(self):
        r = self.run_page(GOOD, TESTS)
        self.assertEqual((r["passed"], r["errors"]), (["E1: counts", "E2: animates"], []))
        self.assertIn("returned false", r["failed"][0])
        self.assertEqual(r["findings"], ["peak: 40 per minute", '{"queue":3}'])

    def test_broken_page_and_no_network(self):
        r = self.run_page("<html><body><script>nothing.here()</script><img src='https://example.com/a.png'></body></html>")
        self.assertTrue(any("nothing is not defined" in e for e in r["errors"]), r)
        self.assertTrue(any("blocked from outside" in e for e in r["errors"]), r)


if __name__ == "__main__":
    unittest.main()
