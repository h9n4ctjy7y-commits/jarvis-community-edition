import base64
from contextlib import contextmanager
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
import sys
import threading
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from community import __main__, apps, providers, voice
from community.server import create_server


@contextmanager
def serving(server):
    with server:
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": .03})
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join(3)


class FakeProvider(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_data(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/tags":
            return self.send_data(200, {"models": [{"name": "local:latest"}]})
        if self.path == "/v1/models":
            return self.send_data(200, {"data": [{"id": "test"}]})
        return self.send_data(307, {})

    def do_POST(self):
        self.server.calls.append((self.path, self.headers.get("Authorization"),
                                  json.loads(self.rfile.read(int(self.headers["Content-Length"])))))
        if self.path == "/api/show":
            return self.send_data(200, self.server.model_info)
        if self.path == "/api/chat":
            return self.send_data(200, {"message": {"content": "Local reply"}})
        if self.path == "/v1/chat/completions":
            return self.send_data(200, {"choices": [{"message": {"content": "Compatible reply"}}]})
        return self.send_data(404, {})


MESSAGE = [{"role": "user", "content": "Ping"}]


class ProviderTests(unittest.TestCase):
    def test_demo_has_no_transport(self):
        with patch.object(providers, "exchange") as transport:
            self.assertIn("Ping", providers.perform({"provider": "demo"}, MESSAGE))
            self.assertIn("ready", providers.perform({"provider": "demo"}))
            transport.assert_not_called()

    def test_invalid_config(self):
        for config in (None, {}, {"provider": "bad"}, {"provider": "ollama", "model": "   "}):
            with self.subTest(config=config), self.assertRaises(providers.InputError):
                providers.perform(config)

    def test_invalid_url(self):
        for url in ("file:///demo", "https://u@localhost", "https://provider.example?test",
                    "https://provider.example:65536", "http://127.0.0.1:0", "http://127.0.0.1/#"):
            with self.subTest(url=url), self.assertRaisesRegex(providers.InputError, "address"):
                providers.endpoint({"provider": "compatible", "url": url, "model": "test"})

    def test_external_requires_secure_consent(self):
        config = {"provider": "compatible", "url": "https://provider.example", "model": "test"}
        with self.assertRaisesRegex(providers.InputError, "consent"):
            providers.endpoint(config)
        config["consent"] = "true"
        with self.assertRaisesRegex(providers.InputError, "consent"):
            providers.endpoint(config)
        config["consent"] = True
        self.assertEqual(providers.endpoint(config)[2].hostname, "provider.example")
        with self.assertRaisesRegex(providers.InputError, "HTTPS"):
            providers.endpoint(dict(config, url="http://provider.example"))

    def test_key_format(self):
        with self.assertRaisesRegex(providers.InputError, "key format"):
            providers.endpoint({"provider": "compatible", "url": "http://localhost", "model": "m", "key": "bad\nheader"})

    def test_empty_and_malformed_input(self):
        config = {"provider": "demo"}
        for turns in ([], [{"role": "user", "content": "   "}], [{"role": "tool", "content": "Ping"}], [{}]):
            with self.subTest(turns=turns), self.assertRaises(providers.InputError):
                providers.perform(config, turns)

    def test_network_and_timeout(self):
        config = {"provider": "ollama", "url": "http://127.0.0.1", "model": "test"}
        for exception, expected in ((ConnectionRefusedError, "Cannot read"), (TimeoutError, "timed out")):
            with patch.object(http.client.HTTPConnection, "request", side_effect=exception):
                with self.assertRaisesRegex(providers.InputError, expected):
                    providers.perform(config)

    def test_ollama_availability_and_chat(self):
        with serving(ThreadingHTTPServer(("127.0.0.1", 0), FakeProvider)) as remote:
            remote.calls, remote.model_info = [], {}
            config = {"provider": "ollama", "url": f"http://127.0.0.1:{remote.server_port}", "model": "local"}
            self.assertIn("found", providers.perform(config))
            self.assertEqual(providers.perform(config, MESSAGE), "Local reply")
            self.assertEqual([call[0] for call in remote.calls], ["/api/show", "/api/chat"])
            with self.assertRaisesRegex(providers.InputError, "missing"):
                providers.perform(dict(config, model="missing"))

    def test_ollama_remote_model_blocked(self):
        with serving(ThreadingHTTPServer(("127.0.0.1", 0), FakeProvider)) as remote:
            remote.calls, remote.model_info = [], {"remote_host": "https://provider.example"}
            config = {"provider": "ollama", "url": f"http://127.0.0.1:{remote.server_port}", "model": "local"}
            with self.assertRaisesRegex(providers.InputError, "remote service"):
                providers.perform(config, MESSAGE)
            self.assertEqual(len(remote.calls), 1)
            with self.assertRaisesRegex(providers.InputError, "local Ollama"):
                providers.perform(dict(config, model="example:cloud"), MESSAGE)

    def test_compatible_mock_server_and_auth(self):
        with serving(ThreadingHTTPServer(("127.0.0.1", 0), FakeProvider)) as remote:
            remote.calls = []
            config = {"provider": "compatible", "url": f"http://127.0.0.1:{remote.server_port}/v1",
                      "model": "test", "key": "unit-test"}
            self.assertIn("found", providers.perform(config))
            self.assertEqual(providers.perform(config, MESSAGE), "Compatible reply")
            path, header, payload = remote.calls[0]
            self.assertEqual((path, header), ("/v1/chat/completions", "Bearer unit-test"))
            self.assertEqual(payload, {"model": "test", "stream": False, "messages": MESSAGE})
            with self.assertRaisesRegex(providers.InputError, "HTTP 307"):
                providers.perform(dict(config, url=config["url"] + "/redirect"))

    def test_response_schema(self):
        with patch.object(providers, "exchange", return_value={"choices": []}):
            with self.assertRaisesRegex(providers.InputError, "usable text"):
                providers.perform({"provider": "compatible", "url": "http://localhost", "model": "m"}, MESSAGE)


class VoiceAndAppsTests(unittest.TestCase):
    def test_missing_model_stays_offline(self):
        with patch.dict("os.environ", {"JARVIS_WHISPER_DIR": ""}):
            with self.assertRaisesRegex(providers.InputError, "complete local"):
                voice.Recognizer().decode("AAA=", "de")

    def test_missing_dependency(self):
        with patch.dict("os.environ", {"JARVIS_WHISPER_DIR": str(Path.cwd())}), patch.object(Path, "is_file", return_value=True):
            with patch.dict(sys.modules, {"faster_whisper": None}):
                with self.assertRaisesRegex(providers.InputError, "optional voice dependencies"):
                    voice.Recognizer().decode("AAA=", "en")

    def test_transcription_interface(self):
        class Array:
            def astype(self, dtype):
                return self

            def __truediv__(self, value):
                return self

        with patch.dict(sys.modules, {"numpy": SimpleNamespace(
            frombuffer=lambda data, dtype: Array(), float32=object()
        )}):
            recognizer = voice.Recognizer()
            with patch.object(recognizer, "load") as load:
                load.return_value.transcribe.return_value = ([SimpleNamespace(text=" Hallo ")], None)
                self.assertEqual(recognizer.decode(base64.b64encode(b"\0\0").decode(), "de"), "Hallo")
                self.assertEqual(recognizer.decode("AAA=", "en"), "Hallo")
                load.assert_called_once()
                self.assertEqual(load.return_value.transcribe.call_args.kwargs["language"], "en")

    def test_invalid_recording(self):
        for audio, language in (("???", "en"), ("AA==", "en"), ("AAA=", "fr")):
            with self.subTest(audio=audio), self.assertRaises(providers.InputError):
                voice.Recognizer().decode(audio, language)

    def test_allowlist_uses_fixed_args(self):
        fixed = Path("calculator").resolve()
        with patch.object(apps, "applications", return_value={"Calculator": fixed}), patch.object(subprocess, "Popen") as run:
            apps.launch("Calculator")
            self.assertEqual(run.call_args.args, ([str(fixed)],))
            self.assertFalse(run.call_args.kwargs["shell"])
            for name in ("Calculator --help", "shell", None):
                with self.assertRaises(providers.InputError):
                    apps.launch(name)
            run.assert_called_once()


class ServerTests(unittest.TestCase):
    def request(self, server, method, path, data=None, headers=None):
        with_connection = http.client.HTTPConnection(server.address, timeout=4)
        try:
            body = json.dumps(data).encode() if data is not None else None
            with_connection.request(method, path, body, headers or {})
            response = with_connection.getresponse()
            return response.status, response.read(), dict(response.getheaders())
        finally:
            with_connection.close()

    def auth(self, server):
        return {"Content-Type": "application/json", "Origin": "http://" + server.address, "X-Session": server.token}

    def test_start_chat_and_quit(self):
        with serving(create_server()) as server:
            self.assertEqual(server.server_address[0], "127.0.0.1")
            status, body, headers = self.request(server, "GET", "/")
            self.assertEqual(status, 200)
            self.assertIn(b"Conversation", body)
            self.assertEqual(headers["Cache-Control"], "no-store")
            self.assertNotIn(server.token.encode(), body)
            for path in ("/app.js", "/mic.js", "/worklet.js", "/style.css"):
                self.assertEqual(self.request(server, "GET", path)[0], 200)
            data = {"config": {"provider": "demo"}, "messages": MESSAGE}
            status, body, _ = self.request(server, "POST", "/api/chat", data, self.auth(server))
            self.assertEqual(status, 200)
            self.assertIn(b"Ping", body)
            self.assertEqual(self.request(server, "POST", "/api/quit", {}, self.auth(server))[0], 200)

    def test_auth_and_route_policy(self):
        with serving(create_server()) as server:
            good = self.auth(server)
            for bad in ({}, dict(good, Origin="http://elsewhere.example"),
                        dict(good, Host="elsewhere.example"), good | {"X-Session": "wrong"}):
                self.assertEqual(self.request(server, "POST", "/api/apps", {}, bad)[0], 403)
            for path in ("/api/tools", "/api/plugins", "/api/backup", "/api/memory", "/api/terminal"):
                self.assertEqual(self.request(server, "POST", path, {}, good)[0], 400)
            self.assertEqual(self.request(server, "GET", "/.env")[0], 404)

    def test_cli(self):
        output = subprocess.check_output([sys.executable, "-m", "community", "--demo-check"], timeout=8)
        self.assertIn(b"Offline demo", output)

    def test_browser_launch_failure_is_reported_to_the_launcher(self):
        for error in (None, OSError("browser failed to start")):
            with self.subTest(error=error), patch.object(sys, "argv", ["community"]), patch.object(
                __main__.webbrowser, "open", return_value=False, side_effect=error
            ):
                with self.assertRaisesRegex(SystemExit, "Set a default desktop browser"):
                    __main__.main()


if __name__ == "__main__":
    unittest.main()
