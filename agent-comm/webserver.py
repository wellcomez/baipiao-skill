"""Agent Comm 3.1 — direct JetStream history reader and console sender."""

import argparse
import asyncio
import hashlib
import http.client
import json
import logging
import os
import re
import sqlite3
import threading
import time
import uuid
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

import nats

import comm

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent
ME = comm.valid(os.getenv("AC_CONSOLE", "console"))
EXTRA = {
    comm.valid(s.strip()) for s in os.getenv("AC_MEMBERS", "").split(",") if s.strip()
}
INDEX = comm.HOME / (
    "history-" + hashlib.sha256(comm.URL.encode()).hexdigest()[:16] + ".sqlite3"
)
live = {"connected": False, "inboxes": [], "syncing": True}
wake = threading.Event()


def connect():
    db = sqlite3.connect(INDEX, timeout=10)
    db.row_factory = sqlite3.Row
    return db


def initialize():
    INDEX.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with closing(connect()) as db:
        db.executescript("""PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS cursor(stream TEXT, pos INTEGER);
        CREATE TABLE IF NOT EXISTS history(seq INTEGER PRIMARY KEY, mid TEXT, sender TEXT, target TEXT,
        subject TEXT, data TEXT, ts REAL, expires REAL, revoked TEXT, hasfile INTEGER);
        CREATE INDEX IF NOT EXISTS expiry ON history(expires);
        CREATE INDEX IF NOT EXISTS rev ON history(revoked);
        CREATE INDEX IF NOT EXISTS msgid ON history(mid);
        CREATE INDEX IF NOT EXISTS sender ON history(sender);
        CREATE INDEX IF NOT EXISTS target ON history(target);""")


def person(subject):
    m = re.fullmatch(r"agent\.(" + comm.ID + r")\.inbox", subject)
    return m[1] if m else None


async def getrow(js, seq):
    try:
        raw = await js.get_msg(comm.STREAM, seq=seq)
        m = comm.parse(raw.data)
        subject = comm.route(raw.subject)
        data = comm.dump(m)
        data.encode()
        return (
            seq,
            m["msg_id"],
            m["from"],
            person(subject),
            subject,
            data,
            comm.stamp(m["sent_at"]),
            comm.stamp(m["expires_at"]) if m.get("expires_at") else None,
            m.get("retract"),
            bool(m.get("files")),
        )
    except comm.errors.NotFoundError:
        return None
    except (TypeError, ValueError, AttributeError, KeyError, OverflowError):
        log.warning("Skipping malformed message %d", seq)
        return None


async def mirror():
    """Never bind, fetch or acknowledge an Agent consumer."""
    while True:
        nc = None
        try:
            nc = await nats.connect(
                comm.URL,
                allow_reconnect=False,
                max_reconnect_attempts=1,
                connect_timeout=3,
                name="console-history",
            )
            js = nc.jetstream()
            next_roster = 0
            with closing(connect()) as db:
                while True:
                    info = await js.stream_info(comm.STREAM)
                    last = info.state.last_seq
                    generation = info.created.isoformat()
                    row = db.execute("SELECT * FROM cursor").fetchone()
                    with db:
                        if not row or row["stream"] != generation or row["pos"] > last:
                            db.execute("DELETE FROM history")
                            db.execute("DELETE FROM cursor")
                            db.execute("INSERT INTO cursor VALUES(?,0)", (generation,))
                            pos = 0
                        else:
                            pos = row["pos"]
                        db.execute(
                            "DELETE FROM history WHERE seq<?", (info.state.first_seq,)
                        )
                    if time.monotonic() >= next_roster:
                        members = set()
                        offset = 0
                        while page := await js.consumers_info(
                            comm.STREAM, offset=offset
                        ):
                            members.update(
                                person(c.config.filter_subject or "") for c in page
                            )
                            offset += len(page)
                        live["inboxes"] = sorted(members - {None, ME})
                        next_roster = time.monotonic() + 5
                    pos = max(pos, info.state.first_seq - 1)
                    while pos < last:
                        end = min(pos + 24, last)
                        rows = await asyncio.gather(
                            *(getrow(js, i) for i in range(pos + 1, end + 1))
                        )
                        with db:
                            db.executemany(
                                "INSERT OR REPLACE INTO history VALUES(?,?,?,?,?,?,?,?,?,?)",
                                [x for x in rows if x],
                            )
                            db.execute("UPDATE cursor SET pos=?", (end,))
                        pos = end
                        live.update(connected=True, syncing=pos < last)
                    live.update(connected=True, syncing=False)
                    await asyncio.to_thread(wake.wait, 1)
                    wake.clear()
        except Exception as exc:  # noqa: BLE001 - isolate connection and delivery failures
            live.update(connected=False, syncing=True)
            log.warning("Console sync: %s", exc)
            await asyncio.sleep(2)
        finally:
            if nc:
                await nc.close()


def read(q):
    with closing(connect()) as db:
        db.execute("BEGIN")
        state = dict(live)
        cur = db.execute("SELECT stream,pos FROM cursor").fetchone()
        expiry = db.execute(
            "SELECT min(expires) FROM history WHERE expires>?", (time.time(),)
        ).fetchone()[0]
        signature = [
            list(cur or []),
            expiry,
            state,
            ME,
            sorted(EXTRA),
            sorted((k, v) for k, v in q.items() if k != "version"),
        ]
        version = hashlib.sha256(comm.dump(signature).encode()).hexdigest()
        if version == q.get("version"):
            return dict(**state, unchanged=True)
        members = sorted(
            (
                EXTRA
                | set(state["inboxes"])
                | {
                    r[0]
                    for r in db.execute(
                        "SELECT sender FROM history UNION SELECT target FROM history WHERE target IS NOT NULL"
                    )
                }
            )
            - {ME}
        )
        where = ["1"]
        args = []
        if q.get("who"):
            where.append("(sender=? OR target=?)")
            args.extend([q["who"]] * 2)
        if q.get("mode") == "mine":
            where.append("target=?")
            args.append(ME)
        if q.get("mode") == "files":
            where.append("hasfile=1")
        if q.get("q"):
            where.append("instr(lower(sender||' '||subject||' '||data),lower(?))>0")
            args.append(q["q"][:256])
        for key, expr in [("before", "seq<?"), ("since", "ts>=?"), ("until", "ts<?")]:
            if q.get(key):
                where.append(expr)
                args.append(int(q[key]))
        cancelled = "EXISTS(SELECT 1 FROM history r WHERE r.revoked=h.mid)"
        typ = q.get("type")
        if typ == "expired":
            where.append("expires<=?")
            args.append(time.time())
        if typ == "cancelled":
            where.append("(" + cancelled + " OR revoked IS NOT NULL)")
        if typ == "direct":
            where.append("target IS NOT NULL")
        if typ == "group":
            where.append("target IS NULL")
        sql = (
            "SELECT *, "
            + cancelled
            + " AS cancelled FROM history h WHERE "
            + " AND ".join(where)
            + " ORDER BY seq DESC LIMIT 61"
        )
        rows = db.execute(sql, args).fetchall()
        items = []
        size = 0
        for row in rows[:60]:
            if size > 3000000:
                break
            size += len(row["data"])
            items.append(
                {
                    "seq": row["seq"],
                    "subject": row["subject"],
                    "target": row["target"],
                    "cancelled": bool(row["cancelled"]),
                    "message": json.loads(row["data"]),
                }
            )
        return dict(
            **state,
            version=version,
            me=ME,
            members=members,
            items=items[::-1],
            more=len(rows) > len(items),
        )


async def deliver(payload):
    targets = payload["targets"]
    comm.require(
        isinstance(targets, list) and 1 <= len(targets) <= 256,
        "请先选择收件人，最多 256 个",
    )
    targets = list(dict.fromkeys(comm.valid(x) for x in targets))
    text = payload.get("content", "")
    refs = payload.get("files", [])
    comm.require(isinstance(refs, list) and len(refs) <= 12, "附件最多 12 个")
    comm.require(
        isinstance(text, str)
        and (text.strip() or refs)
        and len(text.encode()) <= 512 * 1024,
        "请输入内容或选择文件，正文上限 512 KiB",
    )
    key = comm.valid(payload["key"], r"[a-f0-9]{32}")
    files = [await asyncio.to_thread(comm.info, comm.valid(i, comm.FILE)) for i in refs]
    nc = await nats.connect(
        comm.URL,
        allow_reconnect=False,
        max_reconnect_attempts=1,
        connect_timeout=3,
        name="console-publish",
    )
    ok = []
    failed = []
    try:
        js = nc.jetstream()
        kv = await js.key_value(comm.BUCKET)
        with closing(comm.state(ME)) as db:
            for target in targets:
                mid = uuid.uuid5(
                    uuid.NAMESPACE_URL, f"agent-comm/{ME}/{key}/{target}"
                ).hex
                m = {"from": ME, "msg_id": mid, "sent_at": comm.now(), "content": text}
                if files:
                    m["files"] = files
                if payload.get("reply_to"):
                    m["reply_to"] = comm.valid(payload["reply_to"])
                try:
                    with db:
                        db.execute(
                            "INSERT OR IGNORE INTO sent VALUES (?,?,?,NULL)",
                            (mid, f"agent.{target}.inbox", comm.dump(m)),
                        )
                    saved = json.loads(comm.sent(db, mid)["body"])
                    comm.require(
                        dict(m, sent_at=saved["sent_at"]) == saved,
                        "发送编号冲突，请重新编辑",
                    )
                    await comm.publish(js, db, kv, mid)
                    ok.append(target)
                except Exception as exc:  # noqa: BLE001 - isolate connection and delivery failures
                    failed.append({"target": target, "reason": str(exc), "msg_id": mid})
    finally:
        await nc.close()
        wake.set()
    return {"sent": ok, "failed": failed}


def backend():
    u = urlsplit(comm.HTTP)
    comm.require(
        u.scheme == "http" and u.hostname and u.path in ("", "/"), "AC_FILES 配置有误"
    )
    return http.client.HTTPConnection(u.hostname, u.port or 80, timeout=90)


class Handler(BaseHTTPRequestHandler):
    timeout = 90

    def log_message(self, *args):
        pass

    def headers_for(self, status, mime, length):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
        )

    def reply(self, value, status=200, mime="application/json; charset=utf-8"):
        body = value if isinstance(value, bytes) else comm.dump(value).encode()
        self.headers_for(status, mime, len(body))
        self.end_headers()
        self.wfile.write(body)

    def handle_api(self):
        host = self.headers.get("Host", "")
        port = self.server.server_port
        accepted = {self.connection.getsockname()[0]}
        if "127.0.0.1" in accepted:
            accepted.add("localhost")
        if (
            host not in {f"{h}:{port}" for h in accepted}
            or self.headers.get("Sec-Fetch-Site") == "cross-site"
        ):
            return self.reply({"error": "请使用本机地址或绑定的 IP 访问"}, 403)
        u = urlsplit(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if self.command == "GET":
            if u.path in ("/", "/app.js", "/app.css"):
                name, mime = {
                    "/": ("index.html", "text/html"),
                    "/app.css": ("app.css", "text/css"),
                    "/app.js": ("app.js", "text/javascript"),
                }[u.path]
                return self.reply(
                    (ROOT / "web" / name).read_bytes(), 200, mime + "; charset=utf-8"
                )
            if u.path == "/api/history":
                return self.reply(read(q))
            if u.path.startswith("/download/"):
                fid = comm.valid(u.path[10:], comm.FILE)
                meta = comm.info(fid)
                with closing(backend()) as c:
                    c.request("GET", "/download/" + fid)
                    r = c.getresponse()
                    comm.require(
                        r.status == 200
                        and int(r.getheader("Content-Length")) == meta["size"],
                        "文件不可用",
                    )
                    self.headers_for(200, "application/octet-stream", meta["size"])
                    self.send_header(
                        "Content-Disposition",
                        "attachment; filename*=UTF-8''"
                        + quote(meta["filename"], safe=""),
                    )
                    self.end_headers()
                    while block := r.read(262144):
                        self.wfile.write(block)
                return
        else:
            if (
                self.headers.get("X-Agent-Comm") != "1"
                or self.headers.get("Origin", "http://" + host) != "http://" + host
            ):
                return self.reply({"error": "请求来源无效"}, 403)
            comm.require(
                not self.headers.get("Transfer-Encoding")
                and len(self.headers.get_all("Content-Length", [])) == 1,
                "缺少长度",
            )
            size = int(self.headers["Content-Length"])
            if u.path == "/api/upload":
                comm.require(0 <= size <= 4 * 1024**3, "附件上限 4 GiB")
                name = q.get("name", "")
                comm.require(
                    0 < len(name.encode()) <= 255
                    and not re.search(r"[/\\\x00-\x1f\x7f]", name),
                    "文件名无效",
                )
                with closing(backend()) as c:
                    c.putrequest("POST", "/upload")
                    c.putheader("Content-Length", str(size))
                    c.putheader("X-Filename", quote(name, safe=""))
                    c.endheaders()
                    while size:
                        block = self.rfile.read(min(size, 262144))
                        comm.require(block, "上传中断")
                        c.send(block)
                        size -= len(block)
                    r = c.getresponse()
                    return self.reply(json.loads(r.read()), r.status)
            if u.path == "/api/send":
                comm.require(0 < size <= 1048576, "请求大小无效")
                return self.reply(
                    asyncio.run(deliver(json.loads(self.rfile.read(size))))
                )
        self.reply({"error": "未找到"}, 404)

    def do_GET(self):
        try:
            self.handle_api()
        except (ConnectionResetError, BrokenPipeError):
            self.close_connection = True
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            self.reply({"error": str(exc)}, 400)
        except Exception as exc:
            log.exception("Web request failed")
            self.reply(
                {"error": "服务暂不可用，请检查连接。" + type(exc).__name__}, 503
            )

    do_POST = do_GET


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--bind", default=os.getenv("AC_WEB_BIND", "127.0.0.1"))
    parser.add_argument(
        "--port", type=int, default=int(os.getenv("AC_WEB_PORT", "8080"))
    )
    a = parser.parse_args()
    os.umask(0o077)
    initialize()
    with ThreadingHTTPServer((a.bind, a.port), Handler) as server:
        threading.Thread(target=lambda: asyncio.run(mirror()), daemon=True).start()
        print(f"Web: http://{a.bind}:{a.port}", flush=True)
        server.serve_forever()
