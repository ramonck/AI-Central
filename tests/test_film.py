"""Asking for a video ends with a real video file. The services of pictures and voice are stand-ins; ffmpeg is real."""
import json
import unittest
from unittest import mock

from common import png
from test_channels import sound
from test_creation import Creation as Flow, analysis
import core
import created
import creation
import film
import providers
import studio
import tasks
import video

SPEC = "# Objetivo\nContar a história.\n\nEVALS:\nE1 [review] Tem começo e fim"
SCRIPT = json.dumps({"style": "watercolor", "characters": [{"name": "Lia", "look": "girl, green hat"}],
                     "scenes": [{"say": f"Cena {i} da história.", "show": f"scene {i}", "who": ["Lia"]} for i in range(3)]})
PICTURE = png(72, 128, [b"\0" + bytes([40, 90, 160]) * 72 for _ in range(128)])


@unittest.skipUnless(video.ready(), "needs ffmpeg")
class Film(Flow):
    def setUp(self):
        super().setUp()
        self.made, self.verdicts = [], []
        self.studio(eye="Solo")

        def image(prompt, references=(), aspect="9:16"):
            self.made.append((prompt, len(references)))
            return PICTURE, 0.03
        for name, value in (("make_image", image), ("make_voice", lambda text: (sound(), 0.01)),
                            ("look", lambda *_: (self.verdicts.pop(0) if self.verdicts else "", 0.001))):
            p = mock.patch.object(studio, name, value)
            p.start()
            self.addCleanup(p.stop)

    def studio(self, **changes):
        core.sql("INSERT OR REPLACE INTO settings VALUES('studio',?)", json.dumps({**studio.SUGGESTED, **changes}))

    def written(self, *script):
        c = creation.start("Um vídeo sobre a Lia")
        self.play(analysis(type="video"), SPEC, "OK", *(script or (SCRIPT, "OK")))
        return c

    def later(self):
        core.sql("UPDATE creations SET updated=0")
        creation.make_films()

    def test_real_file(self):
        c = self.written()
        self.assertEqual((self.row(c)["type"], self.row(c)["stage"]), ("film", "film"))
        creation.advance()  # the engine leaves it to the other loop
        self.assertIsNone(self.row(c)["task"])
        creation.make_films()
        r = self.row(c)
        self.assertEqual((r["status"], [e["ok"] for e in created.scorecard(r)]), ("done", [True, True, True]))
        self.assertEqual([n for _, n in self.made], [0, 1, 1, 1])  # one portrait, then sent with each scene
        self.assertGreater(r["cost"], 0.15)
        facts = video.facts(film.folder(c), "post.mp4")
        self.assertEqual((facts["streams"]["video"]["height"], len(list(film.folder(c).iterdir()))), (1280, 1))
        self.assertTrue(created.detail(c)["film"])
        tasks.delete_project(r["project_id"])
        self.assertIsNone(film.file_of(c))

    def test_without_studio_it_is_a_page(self):
        core.sql("DELETE FROM settings WHERE key='studio'")
        c = creation.start("Um vídeo")
        self.play(analysis(type="video"))
        self.assertEqual(self.row(c)["type"], "video")
        self.assertNotIn("a real file", self.asked[0])

    def test_bad_script_goes_back(self):
        c = self.written(SCRIPT.replace('["Lia"]', '["Rui"]'), "OK", SCRIPT, "OK")
        self.assertIn("'who' must list only", self.asked[-2])
        self.assertEqual(self.row(c)["stage"], "film")
        for bad in ("x", "{}", json.dumps({"style": "s", "scenes": []}), SCRIPT.replace("Cena 1", "x" * 401)):
            with self.assertRaises(film.Bad):
                film.read(bad)

    def test_pictures_are_checked(self):
        self.verdicts = ["a hand has seven fingers"]
        c = self.written()
        creation.make_films()
        self.assertEqual(self.row(c)["status"], "done")
        self.assertIn("seven fingers", self.made[-1][0])
        self.assertEqual(len(self.made), 7)  # the portrait is not paid again
        self.verdicts = ["bad", "still bad"]
        c = self.written()
        creation.make_films()
        self.assertEqual((self.row(c)["status"], created.scorecard(self.row(c))[-1]["ok"]), ("doubt", False))
        self.studio(eye="")  # nobody looked: never called finished
        c = self.written()
        creation.make_films()
        self.assertEqual((self.row(c)["status"], created.scorecard(self.row(c))[-1]["ok"]), ("doubt", None))

    def test_cap_waits_and_nothing_is_paid_twice(self):
        c = self.written()
        with mock.patch.object(studio, "make_voice", side_effect=core.Refused("cap", "The monthly cap was reached.")):
            creation.make_films()
        self.assertEqual((self.row(c)["status"], json.loads(self.row(c)["wait"])["code"]), ("running", "cap"))
        before = len(self.made)
        creation.make_films()
        self.assertEqual(len(self.made), before)  # it does not insist at once
        self.later()
        self.assertEqual((self.row(c)["status"], self.row(c)["wait"], len(self.made)), ("done", None, 4))

    def test_service_down_and_cancelled(self):
        c = self.written()
        with mock.patch.object(studio, "make_image", side_effect=providers.ApiError("down", 503)):
            for _ in range(3):
                self.later()
        self.assertEqual(self.row(c)["status"], "failed")
        creation.reply(c)
        creation.cancel(c)
        self.later()
        self.assertEqual((self.row(c)["status"], self.made), ("cancelled", []))

    def test_a_change_makes_a_new_video(self):
        c = self.written()
        creation.make_films()
        creation.reply(c, "Mais alegre")
        self.play(SPEC, "OK", SCRIPT, "OK")
        self.assertIsNone(film.file_of(c))
        creation.make_films()
        self.assertEqual(self.row(c)["status"], "done")


for name in [n for n in dir(Flow) if n.startswith("test_")]:  # only the helpers of the other file, not its tests
    if name not in vars(Film):
        setattr(Film, name, None)
del Flow

if __name__ == "__main__":
    unittest.main()
