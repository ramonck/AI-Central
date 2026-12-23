"""Files attached to requests: reading them, keeping them apart and encrypted, and what reaches the AIs."""
import http.client
import json
import shutil
import socket
import time
import tracemalloc
import unittest
import zipfile
import zlib
from io import BytesIO
from unittest import mock
from urllib.parse import quote

from common import Base, png
import api
import attachments
import core
import creation
import orchestrator
import parallel
import providers
import schedules
import spec
import tasks
import team
import vision
import workers
from test_http import Server

PHOTO = png(2, 1, [b"\0" + bytes(6)])


def zipped(**files):
    out = BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for name, text in files.items():
            z.writestr(name.replace("__", "/").replace("_xml", ".xml"), text)
    return out.getvalue()


def word(*paragraphs, before=""):
    return zipped(word__document_xml=before + '<w:document xmlns:w="w"><w:body>' + "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs) + "</w:body></w:document>")


def excel(rows):
    cell = lambda c, r, v: f'<c r="{c}{r}" t="inlineStr"><is><t>{v}</t></is></c>' if isinstance(v, str) else f'<c r="{c}{r}" s="{int(c == "A")}"><v>{v}</v></c>'
    lines = "".join(f'<row r="{r}">' + "".join(cell("ABC"[i], r, v) for i, v in enumerate(row)) + "</row>" for r, row in enumerate(rows, 1))
    return zipped(xl__workbook_xml='<workbook xmlns="m" xmlns:r="r"><sheets><sheet name="Vendas" sheetId="1" r:id="rId1"/></sheets></workbook>',
                  **{"xl/_rels/workbook.xml.rels": '<Relationships><Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>'},
                  xl__styles_xml='<styleSheet><cellXfs><xf numFmtId="0"/><xf numFmtId="14"/></cellXfs></styleSheet>',
                  xl__worksheets__sheet1_xml=f"<worksheet><sheetData>{lines}</sheetData></worksheet>")


def pdf(content, extra=b"", trailer=b""):
    packed = zlib.compress(content)
    return (b"%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n"
            b"3 0 obj<</Type/Page/Parent 2 0 R/Resources<</Font<</F1 5 0 R>>/XObject<</I 6 0 R>>>>/Contents 4 0 R>>endobj\n"
            b"4 0 obj<</Filter/FlateDecode/Length " + str(len(packed)).encode() + b">>stream\n" + packed + b"\nendstream endobj\n"
            b"5 0 obj<</Type/Font/Subtype/Type1/Encoding/WinAnsiEncoding>>endobj\n" + extra + b"trailer<</Root 1 0 R" + trailer + b">>\n%%EOF")


class Files(Base):
    def setUp(self):
        super().setUp()
        shutil.rmtree(core.home() / "attached", ignore_errors=True)

    def add(self, data, name="file"):
        return attachments.receive(BytesIO(data), len(data), quote(name))

    def text(self, data):
        with attachments.opened(*attachments.box(attachments.find(self.add(data)["id"]), 1)) as f:
            return f.read().decode()

    def seeing(self, sees=1):
        self.openrouter()
        core.sql("INSERT OR REPLACE INTO vision VALUES('Strong','x/max',?)", sees)


class Reading(Files):
    def test_each_format(self):
        self.assertEqual(self.text(word("Contrato", "Valor: 10 &amp; juros")), "Contrato\nValor: 10 & juros")
        self.assertEqual(self.text("Olá, ação".encode("cp1252")), "Olá, ação")
        self.assertEqual(self.text("a;b\n1;2".encode("utf-16")), "a;b\n1;2")
        self.assertEqual(self.text(pdf(b"BT /F1 12 Tf 72 700 Td (Ol\xe1 \\(mundo\\)) Tj 0 -20 Td [(To) -20 (tal) -400 (9)] TJ ET")), "[page 1]\nOlá (mundo)\nTotal 9")

    def test_spreadsheet_dates_and_totals_over_all_rows(self):
        text = self.text(excel([["Dia", "Loja", "Valor"]] + [[46023 + i, "Centro", 1.5] for i in range(40_000)]))
        self.assertIn("## Vendas (40001 rows)", text)
        self.assertIn("Valor: 40000 numbers, sum 60000, min 1.5, max 1.5", text)
        self.assertIn("2026-01-01\tCentro\t1.5", text)

    def test_a_scanned_page_becomes_a_picture(self):
        jpeg = b"\xff\xd8\xff" + b"x" * 5000
        scan = b"6 0 obj<</Subtype/Image/Width 1200/Height 1700/Filter/DCTDecode/Length %d>>stream\n" % len(jpeg) + jpeg + b"\nendstream endobj\n"
        f = self.add(pdf(b"q 595 0 0 842 0 0 cm /I Do Q", scan))
        self.assertEqual((f["kind"], f["pictures"]), ("pdf", 1))
        t = core.insert("INSERT INTO tasks(prompt,status) VALUES('x','queued')")
        attachments.link([f["id"]], "task", t)
        self.assertEqual([k for k, _ in attachments.pictures_for(t)], ["image/jpeg"])

    def test_refuses_plainly(self):
        bomb = '<!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;">]>'
        for code, data in (("file_empty", b""), ("file_kind", b"MZ\0\0" + bytes(50)), ("file_old", b"\xd0\xcf\x11\xe0" + bytes(50)), ("file_photo", b"\0\0\0\x18ftypheic" + bytes(20)),
                           ("file_bad", b"PK\3\4" + b"x" * 50), ("file_bad", word("&b;", before=bomb)), ("file_kind", zipped(a_xml="x")),
                           ("file_no_text", pdf(b"")), ("file_locked", pdf(b"", trailer=b"/Encrypt 9 0 R"))):
            self.refused(code, self.add, data)
        self.refused("file_big", attachments.receive, BytesIO(), attachments.MAX_FILE + 1, "x")
        self.assertEqual(list((core.home() / "attached").iterdir()), [])  # nothing refused stays on the disk

    def test_damaged_and_hostile_files_never_crash_nor_hang(self):
        import random
        chance = random.Random(3)
        for whole in (word("a" * 300, "b"), excel([["a", 1]] * 9), pdf(b"BT /F1 12 Tf (abc) Tj ET " * 9)):
            for _ in range(60):
                data = bytearray(whole)
                for _ in range(chance.randint(1, 9)):
                    data[chance.randrange(len(data))] = chance.randrange(256)
                try:
                    self.add(bytes(data))
                except core.Refused:
                    pass
        began = time.monotonic()
        for content in (b"[" * 200_000, b"(" * 200_000, b"% " * 200_000, b"<<" * 100_000):
            try:
                self.add(pdf(content))
            except core.Refused:
                pass
        self.assertLess(time.monotonic() - began, 10)

    def test_a_zip_bomb_and_a_big_file_use_little_memory(self):
        big = b"".join(b"%d;linha;%d\n" % (i, i) for i in range(1_000_000))[:20_000_000]
        bomb = word("x" * 60_000_000)
        for data in (big, bomb):
            tracemalloc.start()
            self.add(data)
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            self.assertLess(peak, 12_000_000)

    def test_on_the_disk_everything_is_sealed_and_cannot_be_changed(self):
        f = self.add(b"SECRET words " * 40_000, "SECRET.txt")
        folder = core.home() / "attached"
        for path in folder.rglob("*"):
            if path.is_file():
                self.assertNotIn(b"SECRET", path.read_bytes())
        self.assertIs(type(core.connection().execute("SELECT name FROM files").fetchone()[0]), bytes)
        path = attachments.box(attachments.find(f["id"]), 0)[0]
        whole = path.read_bytes()
        piece = 256 * 1024 + 16
        for changed in (whole[:piece], whole[piece:] + whole[:piece], whole[:-1], whole[:50] + bytes([whole[50] ^ 1]) + whole[51:]):
            path.write_bytes(changed)
            with self.assertRaises(OSError):
                with attachments.opened(*attachments.box(attachments.find(f["id"]), 0)) as b:
                    b.read()


class Requests(Files):
    def test_only_the_parts_that_matter_are_sent(self):
        self.openrouter()
        lines = [f"Item {i} comum da lista de compras" for i in range(9000)]
        lines[7000] = "A multa por atraso do aluguel é de 12 por cento"
        f = self.add("\n".join(lines).encode(), "contrato.txt")
        t, _ = tasks.create_task("Qual é a multa do aluguel?", attached=[f["id"]])
        prompt = tasks.full_prompt(self.task(t))
        self.assertIn("12 por cento", prompt)
        self.assertIn("only parts of this file", prompt)
        self.assertLess(len(prompt), 25_000)
        self.assertTrue(prompt.endswith("Qual é a multa do aluguel?"))
        small = self.add(b"tudo cabe")
        t, _ = tasks.create_task("Resuma", attached=[small["id"]])
        self.assertIn("(whole text)\ntudo cabe", tasks.full_prompt(self.task(t)))

    def test_pictures_only_go_to_an_ai_that_sees(self):
        self.openrouter()
        photo = self.add(PHOTO, "foto.png")["id"]
        self.refused("vision_wait", tasks.create_task, "O que é isto?", attached=[photo])  # nobody was asked yet
        said = {"Cheap": "I cannot see it", "Strong": "Green."}
        with mock.patch.object(api, "ask_api", lambda name, *_: (said[name], 0, 1, False)):
            vision.learn()
            vision.learn()
        t, plan = tasks.create_task("Resumir", kind="text", level="simple", attached=[photo])
        self.assertEqual(plan["ai"], "Strong")
        self.refused("ai_blind", tasks.create_task, "x", ai="Cheap", attached=[photo])
        sent = []
        reply = {"choices": [{"message": {"content": "um ponto"}, "finish_reason": "stop"}], "usage": {}}
        with mock.patch.object(providers, "request", lambda url, key, body: sent.append(body) or reply):
            self.assertTrue(api.work_api())
        self.assertEqual(self.task(t)["result"], "um ponto")
        parts = sent[0]["messages"][1]["content"]
        self.assertEqual([p["type"] for p in parts], ["image_url", "text"])
        self.assertTrue(parts[0]["image_url"]["url"].startswith("data:image/png;base64,"))
        team.save_ai("Strong", "x/other", ["text"], "hard", 1)  # another model proves it again
        self.assertIsNone(next(a for a in team.ais() if a["name"] == "Strong")["sees"])

    def test_no_ai_that_sees_is_said_plainly(self):
        self.seeing(0)
        core.sql("INSERT OR REPLACE INTO vision VALUES('Cheap','x/mini',0)")
        photo = self.add(PHOTO)["id"]
        self.refused("no_vision", tasks.create_task, "x", attached=[photo])
        self.refused("no_vision", creation.start, "x", attached=[photo])
        self.assertEqual(core.sql("SELECT * FROM tasks") + core.sql("SELECT * FROM creations"), [])

    def test_a_computer_gets_only_the_pictures_of_its_task(self):
        photo = self.add(PHOTO)["id"]
        self.connect()  # an older worker, which cannot take pictures
        self.refused("no_vision", tasks.create_task, "x", attached=[photo])
        self.connect(("claude", "codex", "pictures"))
        t, _ = tasks.create_task("x", attached=[photo])
        self.assertIsNone(self.connect())
        self.assertIsNone(workers.picture("pc", t, 0))  # not running yet
        self.connect(("claude", "pictures"))
        self.assertEqual(workers.picture("pc", t, 0)["type"], "image/png")
        self.assertIsNone(workers.picture("pc", t, 1))
        self.assertIsNone(workers.picture("other", t, 0))

    def test_files_follow_the_conversation_and_are_erased_with_it(self):
        self.openrouter()
        f = self.add(b"dados")["id"]
        t, _ = tasks.create_task("Leia", chat=True, attached=[f])
        core.sql("UPDATE tasks SET status='done', finished=? WHERE id=?", time.time(), t)
        carried, _ = tasks.create_task("E agora?", parent=t)
        self.assertEqual([x["id"] for x in attachments.of("task", carried)], [f])
        without, _ = tasks.create_task("Outra coisa", chat=True, attached=[])
        self.assertEqual(attachments.of("task", without), [])
        attachments.forget(f)  # in use: stays
        self.assertEqual(attachments.find(f)["id"], f)
        tasks.new_chat()
        self.refused("no_file", attachments.find, f)
        self.assertEqual(list((core.home() / "attached").iterdir()), [])

    def test_what_was_never_sent_is_erased(self):
        f = self.add(b"rascunho")["id"]
        tasks.housekeeping()
        attachments.find(f)
        core.sql("UPDATE files SET created=1")
        tasks.housekeeping()
        self.refused("no_file", attachments.find, f)

    def test_schedules_specs_and_creations_carry_them(self):
        self.connect(("claude", "pictures"))
        f = self.add(b"dados do mes", "dados.txt")["id"]
        schedules.create_schedule("Resuma", "daily", "08:00", attached=[f])
        core.sql("UPDATE schedules SET next=1")
        schedules.run_schedules(spec.request)
        self.assertEqual([x["id"] for x in attachments.of("task", core.one("SELECT MAX(id) n FROM tasks")["n"])], [f])
        spec.request("Mude o site", project="site", edit=True, attached=[f])
        t = core.one("SELECT * FROM tasks WHERE purpose='spec'")
        core.sql("UPDATE tasks SET status='done', finished=1e10, result='# Spec' WHERE id=?", t["id"])
        spec.advance()
        built = core.one("SELECT id FROM tasks WHERE purpose='build'")["id"]
        self.assertIn("dados do mes", tasks.full_prompt(self.task(built)))
        self.assertIn("[dados.txt]", core.one("SELECT text FROM history WHERE kind='request' AND task_id=?", t["id"])["text"])
        made = creation.start("Um relatorio", attached=[f])
        creation.advance()
        c = core.one("SELECT * FROM creations WHERE id=?", made)
        self.assertIn("dados do mes", tasks.full_prompt(self.task(c["task"])))
        schedules.change_schedule(1 if core.one("SELECT 1 FROM schedules WHERE id=1") else core.one("SELECT id FROM schedules")["id"], "delete")
        attachments.find(f)

    def test_a_divided_request_hands_them_to_its_last_task(self):
        self.connect(("claude", "pictures"))
        f = self.add(b"dados do mes", "dados.txt")["id"]
        parts = [{"title": n, "files": [n], "needs": []} for n in ("a.py", "b.py")]
        last = parallel.build("Faca", "site", parts, attached=[f])
        given = [bool(attachments.of("task", r["id"])) for r in core.sql("SELECT id FROM tasks ORDER BY id")]
        self.assertEqual(given, [False, False, True])
        self.assertIn("dados do mes", tasks.full_prompt(self.task(last)))

    def test_muse_code_never_gets_a_picture(self):
        self.connect(("muse", "pictures"))
        with self.assertRaises(core.Refused):
            tasks.create_task("O que e isto?", attached=[self.add(PHOTO)["id"]])
        self.assertEqual(tasks.create_task("Resuma", attached=[self.add(b"abc", "a.txt")["id"]])[1]["ai"], "Muse Code")

    def test_the_checker_reads_a_short_part(self):
        self.seeing()
        f = self.add(b"linha de dados\n" * 5000)["id"]
        t, _ = tasks.create_task("Analise", level="hard", attached=[f, self.add(PHOTO)["id"]])
        core.sql("UPDATE tasks SET stage='review', reviewer='Cheap', result='r' WHERE id=?", t)
        prompt = tasks.full_prompt(self.task(t))
        self.assertIn("linha de dados", prompt)
        self.assertIn("picture not shown here", prompt)
        self.assertLess(len(prompt), 11_000)


class Web(Server):
    def test_upload_and_download(self):
        cookie = self.call(self.web, "POST", "/api/login", {"name": "Ana", "password": "a long password"}, **self.page())[2].split(";")[0]

        def raw(method, path, body=None, **headers):
            k = http.client.HTTPConnection("127.0.0.1", self.web, timeout=10)
            self.addCleanup(k.close)
            k.request(method, path, body, {**{a.replace("_", "-"): b for a, b in headers.items()}, "Cookie": cookie})
            r = k.getresponse()
            return r.status, r.read(), r.headers
        page = b"<script>alert(1)</script>" * 20_000
        self.assertEqual(raw("POST", "/api/file", page)[0], 403)  # another site
        status, body, _ = raw("POST", "/api/file", page, X_Name=quote("../../é\n.html"), **self.page())
        self.assertEqual(status, 200)
        f = json.loads(body)
        self.assertEqual(f["name"], "é .html")
        status, body, headers = raw("GET", f"/api/file/{f['id']}")
        self.assertEqual((status, body), (200, page))
        self.assertEqual(headers["Content-Type"], "application/octet-stream")
        self.assertTrue(headers["Content-Disposition"].startswith("attachment"))
        self.assertIn("sandbox", headers["Content-Security-Policy"])
        self.assertEqual(json.loads(raw("POST", "/api/file", b"MZ\0\0", **self.page())[1])["code"], "file_kind")
        self.assertEqual(raw("GET", "/api/file/99")[0], 404)

    def test_a_refusal_arrives_even_with_the_file_still_on_its_way(self):
        size = 3_000_000
        with socket.create_connection(("127.0.0.1", self.web), timeout=10) as s:
            s.sendall(f"POST /api/file HTTP/1.1\r\nHost: x\r\nContent-Length: {size}\r\n\r\n".encode())
            for _ in range(size // 100_000):  # the answer is ready long before the end
                s.sendall(b"x" * 100_000)
                time.sleep(0.01)
            answer = b""
            while piece := s.recv(65536):
                answer += piece
        self.assertIn(b" 403 ", answer)
        self.assertIn(b'"origin"', answer)


if __name__ == "__main__":
    unittest.main()
