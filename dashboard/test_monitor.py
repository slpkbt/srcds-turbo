"""Local reader tests. Run from the repository with python dashboard/test_monitor.py."""
import http.client
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import serve


class ReaderTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.monitor = serve.Monitor(Path(self.folder.name))
        self.path = self.monitor.path
        self.path.parent.mkdir(parents=True)
        self.clock = time.time() - 2
        patch = mock.patch.object(serve, "psutil", None)
        patch.start()
        self.addCleanup(patch.stop)

    def read(self):
        self.monitor.sample()
        return json.loads(self.monitor.value)

    def write(self, **fields):
        stats = {"tickrate": 66.6, "sequence": 4, "map": "gm_construct", "pid": 10, **fields}
        self.path.write_text(json.dumps(stats))
        self.clock += .01
        os.utime(self.path, (self.clock, self.clock))
        return self.read()

    def test_missing_invalid_and_stale(self):
        self.assertEqual(self.read()["state"], "missing")
        self.assertEqual(self.write()["state"], "live")
        self.path.write_bytes(b'{"unfinished"')
        self.assertEqual(self.read()["state"], "invalid")
        self.assertEqual(self.read()["stats"]["map"], "gm_construct")
        self.assertEqual(self.write(tickrate=float("nan"))["state"], "invalid")
        self.clock = time.time() - 20
        self.assertEqual(self.write()["state"], "stale")

    def test_history_deduplication_and_resets(self):
        self.assertFalse(self.write()["psutil"])
        self.assertEqual(len(self.read()["history"]), 1)
        self.assertEqual(len(self.write(sequence=5)["history"]), 2)
        self.assertEqual(len(self.write(sequence=1)["history"]), 1)
        self.assertEqual(len(self.write(map="gm_flatgrass")["history"]), 1)
        self.assertEqual(len(self.write(map="gm_flatgrass", pid=11)["history"]), 1)

    def test_results_preserve_failures_and_filter_fields(self):
        self.assertEqual(serve.benchmarks(None)["state"], "none")
        self.assertEqual(serve.benchmarks(self.path)["state"], "invalid")
        self.path.write_text(json.dumps([{"variant": "build", "status": "error", "other": "text"}]))
        self.assertEqual(serve.benchmarks(self.path)["rows"], [{"variant": "build", "status": "error"}])

    def test_loopback_routes(self):
        with serve.ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler) as listener:
            listener.monitor, listener.bench = self.monitor, None
            self.write()
            thread = threading.Thread(target=listener.serve_forever, daemon=True)
            thread.start()
            try:
                def response(path, **headers):
                    client = http.client.HTTPConnection("127.0.0.1", listener.server_port, timeout=3)
                    client.request("GET", path, headers=headers)
                    result = client.getresponse()
                    result.read()
                    client.close()
                    return result.status

                for path in (*serve.FILES, "/snapshot", "/results"):
                    self.assertEqual(response(path), 200)
                self.assertEqual(response("/unknown"), 404)
                self.assertEqual(response("/", Host="example.invalid"), 403)
            finally:
                listener.shutdown()
                thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
