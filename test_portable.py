"""The parts that matter on somebody else's PC: settings, keys, devices and the download."""
import functools
import hashlib
import http.server
import json
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

import listener
import settings
import speech
from explain import explain
from keys import KEYS


class Folder(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)


class SettingsFile(Folder):
    def test_no_file_gives_the_normal_settings(self):
        s = settings.load(self.folder / "config.json")
        self.assertEqual(s.keys, settings.CHANNELS)

    def test_saved_and_loaded_again(self):
        path = self.folder / "new" / "config.json"
        s = settings.check({"keys": {"mouse 4": "SQUAD", "caps lock": "LOCAL"}, "prepare_key": "num 1", "microphone": "Mikrofon (é 麦), MME"})
        settings.save(s, path)
        self.assertEqual(settings.load(path), s)
        self.assertEqual([p.name for p in path.parent.iterdir()], ["config.json"])

    def test_bad_settings_are_explained(self):
        for raw, word in (({"keys": {"ESC": "SQUAD"}}, "ESC"), ({"keys": {}}, "keys"), ({"keys": ["V"]}, "keys"), ({"prepare_key": "V"}, "two things"), ({"size": 9}, "size"),
                          ({"size": "big"}, "size"), ({"cpu_threads": 2.5}, "cpu_threads"), ({"relaxed_local": "yes"}, "relaxed_local"), ({"hello": 1}, "hello"), ({"game_window_title": ""}, "title")):
            with self.subTest(raw), self.assertRaises(SystemExit) as e:
                settings.check(raw)
            self.assertIn(word, str(e.exception))
        for text in ("{oops", "[]"):
            (self.folder / "config.json").write_text(text)
            with self.assertRaises(SystemExit):
                settings.load(self.folder / "config.json")

    def test_every_key_has_its_own_code(self):
        self.assertEqual(len(set(KEYS.values())), len(KEYS))
        self.assertFalse([k for k in KEYS if k != k.upper() or "/" in k])


class WhereKeysWork(unittest.TestCase):
    def test_squad_and_the_own_window_only(self):
        s = settings.check({})
        for title, works in (("Squad  ", True), ("SquadGame", True), (listener.OWN_WINDOW, True), ("Notepad", False), ("", False)):
            with self.subTest(title):
                self.assertEqual(listener.Listener(s, None, title=lambda: title).in_game(), works)

    def test_nothing_is_recorded_while_a_key_is_chosen(self):
        ear = listener.Listener(settings.check({}), None, key_down=lambda k: k == "V", title=lambda: "Squad")
        self.assertEqual(ear.held_key(), "V")
        ear.paused = True
        self.assertIsNone(ear.held_key())


class Meaning(unittest.TestCase):
    def test_an_before_a_vowel(self):
        self.assertIn("I see an armoured", explain("I see a BMP on the road")[0])
        self.assertIn("a unit", explain("there is a unit on the road")[0])


class Server(http.server.BaseHTTPRequestHandler):
    """Can cut the connection, ignore where to go on, or send damaged files."""
    def __init__(self, test, *args):
        self.test = test
        super().__init__(*args)

    def log_message(self, *_):
        pass

    def do_GET(self):
        data = self.test.files[self.path.strip("/")]
        start = int(self.headers["Range"][6:-1]) if self.test.ranges else 0
        self.test.asked.append((self.path.strip("/"), start))
        body = data[start:]
        self.send_response(206 if self.test.ranges else 200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.test.cut:
            self.test.cut -= 1
            body = body[:len(body) // 2]
        self.wfile.write(body)


class Download(Folder):
    def setUp(self):
        super().setUp()
        self.files = {"small.txt": b"hello" * 10, "large.onnx": bytes(range(256)) * 4000}
        self.asked, self.cut, self.ranges = [], 0, True
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Server, self))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        listed = {n: (len(d), hashlib.sha256(d).hexdigest()) for n, d in self.files.items()}
        for change in (mock.patch.object(speech, "FILES", listed), mock.patch.object(speech, "TOTAL", sum(map(len, self.files.values()))),
                       mock.patch.object(speech, "DATA", self.folder), mock.patch.object(speech.time, "sleep")):
            change.start()
            self.addCleanup(change.stop)
        self.get = functools.partial(speech.download, source=f"http://127.0.0.1:{server.server_port}/")

    def test_everything_arrives(self):
        seen = []
        self.assertFalse(speech.have_model())
        self.get(lambda done, total: seen.append((done, total)))
        self.assertTrue(speech.have_model())
        self.assertEqual(seen, sorted(seen))
        self.assertEqual(seen[-1], (speech.TOTAL, speech.TOTAL))
        self.get()
        self.assertEqual(len(self.asked), 2)                    # nothing is loaded twice

    def test_goes_on_after_a_cut(self):
        for self.ranges in (True, False):
            with self.subTest(self.ranges):
                self.asked, self.cut = [], 2
                self.get()
                self.assertTrue(speech.have_model())
                self.assertEqual(any(start for _, start in self.asked), self.ranges)
                for f in speech.model_folder().iterdir():
                    f.unlink()

    def test_pause_and_go_on(self):
        with self.assertRaises(speech.Stopped):
            self.get(stopped=lambda: len(self.asked) > 1)
        self.assertFalse(speech.have_model())
        self.get()
        self.assertTrue(speech.have_model())

    def test_a_damaged_file_is_never_kept(self):
        self.files["large.onnx"] = b"x" + self.files["large.onnx"][1:]
        with self.assertRaisesRegex(OSError, "damaged"):
            self.get()
        self.assertFalse(speech.have_model())
        self.assertEqual([p.name for p in speech.model_folder().iterdir()], ["small.txt"])

    def test_no_internet_is_explained(self):
        with self.assertRaisesRegex(OSError, "No connection"):
            speech.download(source="http://127.0.0.1:9/")


class Parts(unittest.TestCase):
    def test_only_in_squad_unless_the_player_changes_it(self):
        self.assertTrue(settings.check({}).only_when_game_is_active)

    def test_settings_file_of_this_app(self):
        self.assertTrue(settings.load())
        json.dumps(settings.load().keys)


if __name__ == "__main__":
    unittest.main()
