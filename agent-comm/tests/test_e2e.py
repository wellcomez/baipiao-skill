"""Real subprocess tests. Uses isolated loopback ports and temporary directories."""

import hashlib
import json
import os
import shutil
import socket
import sqlite3
import subprocess as sp
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BIN = os.getenv("NATS_BIN") or (
    str(ROOT / "nats-server")
    if (ROOT / "nats-server").exists()
    else shutil.which("nats-server")
)


def port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def start(args, p):
    proc = sp.Popen(args, stdout=sp.DEVNULL, stderr=sp.DEVNULL)
    for _ in range(150):
        if proc.poll() != None:
            raise RuntimeError(str(args))
        try:
            with socket.create_connection(("127.0.0.1", p), timeout=0.2):
                return proc
        except OSError:
            time.sleep(0.05)
    proc.terminate()
    proc.wait()
    raise RuntimeError("not ready")


def stop(p):
    p.terminate()
    p.wait(timeout=10)


class System(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.path = Path(cls.temp.name)
        cls.nport = port()
        cls.broker()
        cls.addClassCleanup(lambda: stop(cls.proc))
        h = port()
        http = start(
            [
                sys.executable,
                str(ROOT / "fileserver.py"),
                "--port",
                str(h),
                "--root",
                str(cls.path / "files"),
            ],
            h,
        )
        cls.addClassCleanup(stop, http)
        cls.env = dict(
            os.environ,
            AC_NATS=f"nats://127.0.0.1:{cls.nport}",
            AC_FILES=f"http://127.0.0.1:{h}",
            AC_HOME=str(cls.path / "state"),
        )
        cls.call("A", "init")
        cls.call("A", "init")

    @classmethod
    def broker(cls):
        cls.proc = start(
            [
                BIN,
                "-js",
                "-sd",
                str(cls.path / "store"),
                "-a",
                "127.0.0.1",
                "-p",
                str(cls.nport),
            ],
            cls.nport,
        )

    @classmethod
    def call(cls, who, *args, fail=False):
        result = sp.run(
            [sys.executable, str(ROOT / "comm.py"), *args],
            capture_output=True,
            check=False,
            text=True,
            env=dict(cls.env, AC_AGENT=who),
            timeout=15,
        )
        if fail:
            if result.returncode == 0:
                raise AssertionError((args, result.stdout))
            return result.stderr
        if result.returncode:
            raise AssertionError((args, result.stderr))
        return json.loads(result.stdout)

    def pull(self, who, name):
        return self.call(who, "receive", name, "--wait", "0.3")

    def test_01_read_reply(self):
        c = self.call
        for who in ["A", "B", "B"]:
            c(who, "subscribe", f"agent.{who}.inbox", who)
        c("B", "subscribe", "role.test", "B", fail=True)
        mid = c("A", "send", "agent.B.inbox", "测试")["msg_id"]
        d = self.pull("B", "B")
        self.assertEqual(d["message"]["msg_id"], mid)
        self.assertEqual(c("B", "status", "B")["unread"], 1)
        c("A", "ack", d["delivery_id"], fail=True)
        c("B", "ack", d["delivery_id"])
        c("B", "ack", d["delivery_id"], fail=True)
        self.assertEqual(c("B", "status", "B")["unread"], 0)
        c("B", "send", "agent.A.inbox", "收到", "--reply-to", mid)
        r = self.pull("A", "A")
        self.assertEqual(r["message"]["reply_to"], mid)
        c("A", "ack", r["delivery_id"])

    def test_02_offline_broadcast(self):
        c = self.call
        for w in ["X", "Y"]:
            c(w, "subscribe", "role.qa", "qa-" + w)
        mid = c("A", "send", "role.qa", "广播")["msg_id"]
        d = self.pull("X", "qa-X")
        c("X", "ack", d["delivery_id"])
        stop(self.proc)
        self.broker()
        self.assertIsNone(self.pull("X", "qa-X")["message"])
        d = self.pull("Y", "qa-Y")
        self.assertEqual(d["message"]["msg_id"], mid)
        c("Y", "ack", d["delivery_id"])

    def test_03_shared(self):
        c = self.call
        for w in ["X", "Y"]:
            c(w, "subscribe", "role.jobs", "jobs")
        c("A", "send", "role.jobs", "work")
        d = self.pull("X", "jobs")
        self.assertIsNone(self.pull("Y", "jobs")["message"])
        c("X", "ack", d["delivery_id"])
        self.assertTrue(c("Y", "subs")["consumers"])
        c("X", "unsubscribe", "jobs", "--yes")
        c("Y", "status", "jobs", fail=True)

    def test_04_expired(self):
        c = self.call
        for n in ["exp", "exp2"]:
            c("B", "subscribe", "topic.app.dev", n)
        m = c(
            "A", "send", "topic.app.dev", "old", "--expires-at", "2020-01-01T00:00:00Z"
        )
        c("A", "send", "topic.app.dev", "live")
        d = self.pull("B", "exp")
        self.assertEqual(d["message"]["content"], "live")
        c("B", "ack", d["delivery_id"])
        self.assertEqual(
            c("B", "receive", "exp", "--folder", "expired")["expired"][0]["message"][
                "msg_id"
            ],
            m["msg_id"],
        )
        self.assertFalse(c("B", "receive", "exp2", "--folder", "expired")["expired"])

    def test_05_cancel(self):
        c = self.call
        c("B", "subscribe", "topic.cancel", "cancel")
        m = c("A", "send", "topic.cancel", "work")["msg_id"]
        c("C", "retract", m, fail=True)
        r = c("A", "retract", m)
        c("A", "retract", m)
        d = self.pull("B", "cancel")
        self.assertEqual(d["message"]["retract"], m)
        self.assertEqual(d["skipped"][0][1], "cancelled")
        self.assertEqual(c("B", "check", m)["cancellation"]["msg_id"], r["msg_id"])
        c("B", "ack", d["delivery_id"])

    def test_06_share(self):
        c = self.call
        source = self.path / "中文 数据.txt"
        source.write_bytes(os.urandom(700000))
        dest = self.path / "out.bin"
        f = c("A", "send", "topic.share", "文件", "--file", str(source))["message"][
            "files"
        ][0]
        i = f["file_id"]
        self.assertEqual(f["sha256"], hashlib.sha256(source.read_bytes()).hexdigest())
        self.assertEqual(
            f, c("B", "send", "role.other", "转发", "--ref", i)["message"]["files"][0]
        )
        c("C", "download", i, str(dest), "--sha256", "wrong", fail=True)
        self.assertFalse(dest.exists())
        c(
            "C",
            "download",
            i,
            str(dest),
            "--sha256",
            f["sha256"],
            "--size",
            str(f["size"]),
        )
        self.assertEqual(source.read_bytes(), dest.read_bytes())
        c("C", "download", i, str(dest), fail=True)
        c("A", "delete-file", i, "--yes")
        c("C", "info", i, fail=True)
        c("C", "info", "../../etc", fail=True)

    def test_07_redelivery(self):
        c = self.call
        c(
            "B",
            "subscribe",
            "topic.time",
            "clock",
            "--ack-wait",
            "2",
            "--max-deliver",
            "2",
        )
        m = c("A", "send", "topic.time", "abc")
        d = self.pull("B", "clock")
        time.sleep(2.1)
        c("B", "ack", d["delivery_id"], fail=True)
        self.assertEqual(self.pull("B", "clock")["attempt"], 2)
        time.sleep(2.1)
        self.assertIsNone(self.pull("B", "clock")["message"])
        self.assertTrue(
            any(
                x["event"]["stream_seq"] == m["seq"]
                for x in c("A", "failures")["failures"]
            )
        )

    def test_08_outbox(self):
        c = self.call
        c("A", "send", "topic.bad", "x", "--expires-at", "2026-03-01", fail=True)
        c("A", "send", "role.*", "x", fail=True)
        m = c("A", "send", "topic.retries", "hello")
        self.assertTrue(c("A", "retry", m["msg_id"])["already_sent"])
        self.assertEqual(c("A", "outbox")["pending"], [])

    def test_09_lost_publish_confirmation(self):
        c = self.call
        result = c("N", "send", "topic.loss", "retry me")
        path = next((self.path / "state").glob("*/N/state.db"))
        with sqlite3.connect(path) as db:
            db.execute("UPDATE sent SET seq=NULL WHERE id=?", (result["msg_id"],))
        self.assertEqual(len(c("N", "outbox")["pending"]), 1)
        retry = c("N", "retry", result["msg_id"])
        self.assertTrue(retry["duplicate"])
        self.assertEqual(result["seq"], retry["seq"])
        self.assertFalse(c("N", "outbox")["pending"])

    def test_10_running_cancel_shared(self):
        c = self.call
        c("D", "subscribe", "role.long", "long")
        m = c("A", "send", "role.long", "start")["msg_id"]
        d = self.pull("D", "long")
        c("D", "ack", d["delivery_id"])
        c("A", "retract", m)
        e = self.pull("E", "long")
        self.assertEqual(e["message"]["retract"], m)
        c("E", "ack", e["delivery_id"])
        self.assertEqual(c("D", "check", m)["cancellation"]["retract"], m)

    def test_11_stdin(self):
        c = self.call
        body = '--test 特殊字符\n$HOME "line"'
        r = sp.run(
            [sys.executable, str(ROOT / "comm.py"), "send", "topic.stdin", "--stdin"],
            input=body,
            text=True,
            env=dict(self.env, AC_AGENT="A"),
            capture_output=True,
            check=True,
            timeout=10,
        )
        c("B", "subscribe", "topic.stdin", "backlog", "--start", "all")
        d = self.pull("B", "backlog")
        self.assertEqual(d["message"]["content"], body)
        self.assertEqual(d["message"]["msg_id"], json.loads(r.stdout)["msg_id"])
        c("B", "ack", d["delivery_id"])

    def test_12_file_corruption(self):
        c = self.call
        path = self.path / "zero"
        path.write_bytes(b"")
        f = c("A", "upload", str(path))
        c("B", "download", f["file_id"], str(self.path / "empty-out"))
        path.write_bytes(b"abc")
        g = c("A", "upload", str(path))
        (self.path / "files" / g["file_id"] / "data").write_bytes(b"def")
        dest = self.path / "bad-out"
        self.assertIn("SHA-256", c("B", "download", g["file_id"], str(dest), fail=True))
        self.assertFalse(dest.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
