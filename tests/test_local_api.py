import json
import tempfile
import threading
import time
import unittest
from contextlib import closing
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

from backend.local_api import Handler, Jobs


class LocalApiTests(unittest.TestCase):
    def test_fixture_worker_playback_and_upload_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
                server.jobs = Jobs(Path(directory))
                thread = threading.Thread(target=server.serve_forever, daemon=True)
                thread.start()
                try:
                    with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=5)) as client:
                        def request(method, url, body=None, headers=None):
                            client.request(method, url, body, headers or {})
                            response = client.getresponse()
                            return response.status, response.read()

                        def wait(url):
                            for _ in range(100):
                                row = json.loads(request("GET", url)[1])
                                if row["status"] in {"ready", "failed"}:
                                    return row
                                time.sleep(.03)
                            self.fail("job failed to reach a terminal state")

                        status, payload = request("POST", "/api/fixtures", headers={"Origin": "https://example.com"})
                        self.assertEqual(status, 403)
                        status, payload = request("POST", "/api/fixtures")
                        self.assertEqual(status, 202)
                        url = json.loads(payload)["status_url"]
                        self.assertEqual(wait(url)["status"], "ready")
                        status, payload = request("GET", url + "/recipe")
                        self.assertEqual(status, 200)
                        recipe = json.loads(payload)
                        self.assertEqual(recipe["mode"], "fixture")
                        self.assertIn({"speech_ms": 100, "action_ms": 600}, recipe["recipe"]["links"])
                        status, payload = request("GET", recipe["media_url"], headers={"Range": "bytes=0-7"})
                        self.assertEqual((status, len(payload)), (206, 8))
                        status, payload = request("POST", "/api/jobs", b"invalid mp4", {"Content-Type": "video/mp4"})
                        self.assertEqual(status, 202)
                        url = json.loads(payload)["status_url"]
                        self.assertEqual(wait(url)["error"], "invalid_media")
                        self.assertEqual(request("GET", url + "/recipe")[0], 409)
                finally:
                    server.shutdown()
                    thread.join()
                    server.jobs.pool.shutdown()
