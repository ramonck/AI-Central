"""Large data must go through the server in pieces: these limits fail when someone loads everything at once."""
import io
import tarfile
import tempfile
import tracemalloc
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from unittest import mock

import common
import core
import github
import history
import moving
import networks
import project


def peak(work):
    """(result, highest memory used by Python during the work, in bytes)"""
    tracemalloc.start()
    try:
        return work(), tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


class Memory(common.Base):
    def test_search_in_a_long_history(self):
        site = core.insert("INSERT INTO projects(name,repo,created) VALUES('long','site',1)")
        for i in range(60):
            history.remember(site, "answer", "Claude", "azul " * 20_000 if i else "verde escuro " + "azul " * 20_000)
        found, used = peak(lambda: history.recall(site, "verde", 1000))
        self.assertIn("verde escuro", found)
        self.assertLess(used, 2_000_000)  # the texts add up to 6 MB
        size, used = peak(lambda: sum(map(len, moving.take(site))))
        self.assertGreater(size, 5_900_000)
        self.assertLess(used, 2_000_000)

    def test_excerpts_of_a_large_project(self):
        with tempfile.TemporaryDirectory() as folder:
            for i in range(60):
                Path(folder, f"f{i}.txt").write_text(("button " if i == 7 else "") + "x " * 50_000)
            text, used = peak(lambda: project.excerpts(Path(folder), 20_000, "fix the button"))
        self.assertIn("=== f7.txt ===", text)
        self.assertLess(used, 2_000_000)

    def test_upload_and_download_in_pieces(self):
        got = []

        class Receiver(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_PUT(self):
                left = int(self.headers["Content-Length"])
                while left:
                    left -= len(self.rfile.read(min(65536, left)))
                got.append((self.headers["Content-Length"], self.headers["Transfer-Encoding"]))
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

        server = ThreadingHTTPServer(("127.0.0.1", 0), Receiver)
        Thread(target=server.serve_forever, daemon=True).start()
        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder, "post.mp4")
            video.write_bytes(bytes(12_000_000))
            target = {"data": {"upload_url": f"http://127.0.0.1:{server.server_port}/"}}
            with mock.patch.object(networks, "trusted", lambda _: True), mock.patch.object(networks, "before", lambda *a: target):
                _, used = peak(lambda: networks.tiktok({}, "t", {}, "", video, False))
            server.shutdown()
            server.server_close()
            self.assertEqual(got, [("12000000", None)])
            self.assertLess(used, 2_000_000)

            packed = io.BytesIO()
            with tarfile.open(fileobj=packed, mode="w:gz") as tar:
                for i in range(3000):
                    info = tarfile.TarInfo(f"top/d{i % 9}/{i}.txt")
                    info.size = 2
                    tar.addfile(info, io.BytesIO(b"ok"))
            packed.seek(0)
            with mock.patch.object(github, "call", lambda *a: ""), mock.patch.object(github, "open_files", lambda _: packed):
                _, used = peak(lambda: github.download("", "a/b", "sha", Path(folder, "files"), lambda: None))
            self.assertEqual(sum(f.is_file() for f in Path(folder, "files").rglob("*")), 3000)
            self.assertLess(used, 2_500_000)
