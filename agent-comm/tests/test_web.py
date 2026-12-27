"""Run python tests/test_web.py from the project directory."""

import http.client
import json
import os
import socket
import subprocess
import sys
import time
import unittest
import uuid
from urllib.parse import quote

import test_e2e as base


class Web(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base.System.setUpClass()
        cls.addClassCleanup(base.System.doClassCleanups)
        cls.p = base.port()
        env = dict(
            base.System.env,
            AC_CONSOLE="console",
            AC_MEMBERS="C",
            AC_WEB_BIND="127.0.0.1",
        )
        proc = subprocess.Popen(
            [sys.executable, str(base.ROOT / "webserver.py"), "--port", str(cls.p)],
            env=env,
            stdout=subprocess.DEVNULL,
        )
        cls.addClassCleanup(base.stop, proc)
        for _ in range(80):
            try:
                with socket.create_connection(("127.0.0.1", cls.p), timeout=0.1):
                    break
            except OSError:
                time.sleep(0.05)

    def request(self, path, data=None, status=200, guard=True):
        conn = http.client.HTTPConnection("127.0.0.1", self.p, timeout=12)
        headers = {"X-Agent-Comm": "1"} if guard else {}
        if isinstance(data, dict):
            data = json.dumps(data).encode()
        conn.request("GET" if data is None else "POST", path, data, headers)
        response = conn.getresponse()
        raw = response.read()
        conn.close()
        self.assertEqual(response.status, status, raw[:260])
        return json.loads(raw) if "json" in response.getheader("Content-Type") else raw

    def history(self, q="", n=1):
        for _ in range(60):
            d = self.request("/api/history?" + q)
            if d["connected"] and len(d["items"]) >= n:
                return d
            time.sleep(0.12)
        self.fail(str(d)[:500])

    def test_01_non_consuming(self):
        c = base.System.call
        c("B", "subscribe", "agent.B.inbox", "inboxB")
        s = c("A", "send", "agent.B.inbox", "inspect-only")
        before = c("B", "status", "inboxB")
        d = self.history("q=inspect-only")
        self.assertEqual(d["items"][0]["message"]["msg_id"], s["msg_id"])
        self.assertIn("C", d["members"])
        self.assertTrue(
            self.request("/api/history?q=inspect-only&version=" + d["version"])[
                "unchanged"
            ]
        )
        self.assertEqual(before, c("B", "status", "inboxB"))
        delivery = c("B", "receive", "inboxB")
        self.history("who=B")
        self.assertEqual(c("B", "status", "inboxB")["unread"], 1)
        c("B", "ack", delivery["delivery_id"])
        self.assertEqual(self.history("who=B")["items"][0]["seq"], s["seq"])
        self.assertEqual(len(c("B", "subs")["consumers"]), 1)

    def test_02_file_and_fanout(self):
        raw = os.urandom(490000)
        meta = self.request("/api/upload?name=" + quote("共享资料.bin"), raw, 201)
        payload = {
            "key": uuid.uuid4().hex,
            "targets": ["B", "C", "B"],
            "content": "multicast",
            "files": [meta["file_id"]],
        }
        for _ in range(2):
            self.assertEqual(self.request("/api/send", payload)["sent"], ["B", "C"])
        d = self.history("mode=files", 2)
        self.assertEqual([x["target"] for x in d["items"]], ["B", "C"])
        for i in d["items"]:
            self.assertEqual(i["message"]["files"], [meta])
        self.assertEqual(self.request("/download/" + meta["file_id"]), raw)
        self.assertEqual(
            len(
                self.history("q=multicast&before=" + str(d["items"][1]["seq"]))["items"]
            ),
            1,
        )

    def test_03_states(self):
        c = base.System.call
        c(
            "A",
            "send",
            "agent.console.inbox",
            "expired",
            "--expires-at",
            "2020-01-01T00:00:00Z",
        )
        s = c("A", "send", "topic.channel", "cancel")
        c("A", "retract", s["msg_id"])
        self.assertEqual(
            self.history("type=expired&mode=mine")["items"][0]["message"]["content"],
            "expired",
        )
        self.assertTrue(self.history("type=cancelled", 2)["items"][0]["cancelled"])
        self.assertEqual(
            self.history("type=group")["items"][0]["subject"], "topic.channel"
        )

    def test_04_guards(self):
        self.request("/api/send", {}, 403, False)
        for ids in [[], ["*"], ["a.b"]]:
            self.request("/api/send", {"targets": ids}, 400)
        self.request("/api/upload?name=..%2Fx", b"hello", 400)
        self.request("/download/..", status=400)
        self.assertIn(b"Agent Comm", self.request("/"))
        self.request("/comm.py", status=404)


if __name__ == "__main__":
    unittest.main(verbosity=2)
