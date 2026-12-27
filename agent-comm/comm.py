"""Agent Comm v3.1. Each CLI invocation returns a single JSON result."""

import argparse
import asyncio
import hashlib
import http.client
import json
import os
import re
import sqlite3
import sys
import tempfile
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote, urlsplit

import nats
from nats.js import api, errors

STREAM = "AGENT_MSG"
EVENTS = "FAIL_EVENTS"
BUCKET = "AGENT_STATE"
URL = os.getenv("AC_NATS", "nats://127.0.0.1:4222")
HTTP = os.getenv("AC_FILES", "http://127.0.0.1:8787")
HOME = Path(os.getenv("AC_HOME", str(Path.home() / ".agent-comm"))).expanduser()
ID = r"[A-Za-z0-9_-]{1,100}"
FILE = r"f-[a-f0-9]{32}"


def require(test, why):
    if not test:
        raise ValueError(why)


def valid(x, pattern=ID):
    require(
        isinstance(x, str) and re.fullmatch(pattern, x), "invalid identifier or path"
    )
    return x


def route(s):
    if s.startswith("topic."):
        for token in s.split(".")[1:]:
            valid(token)
    elif s.startswith("role."):
        valid(s[5:])
    else:
        valid(s, rf"agent\.{ID}\.inbox")
    return s


def dump(obj):
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"))


def now():
    return datetime.now(UTC).isoformat()


def stamp(s):
    dt = datetime.fromisoformat(s)
    require(dt.tzinfo is not None, "time must have a timezone")
    return dt.timestamp()


def request(method, path, body=None, headers=None, output=None, expected=None):
    url = urlsplit(HTTP)
    require(
        url.scheme == "http" and url.hostname and url.path in ("", "/"),
        "AC_FILES must be http://host:port",
    )
    c = http.client.HTTPConnection(url.hostname, url.port or 80, timeout=60)
    try:
        c.request(method, path, body, headers or {})
        r = c.getresponse()
        if r.status not in (200, 201):
            raise ValueError(
                f"HTTP {r.status}: {r.read(1024).decode(errors='replace')}"
            )
        if output is None:
            return json.loads(r.read())
        size = int(r.getheader("Content-Length", "-1"))
        require(size == expected["size"], "size mismatch")
        h = hashlib.sha256()
        count = 0
        while block := r.read(262144):
            output.write(block)
            h.update(block)
            count += len(block)
        require(
            count == size and h.hexdigest() == expected["sha256"],
            "SHA-256 or length mismatch",
        )
    finally:
        c.close()


def upload(path):
    path = Path(path)
    require(path.is_file(), "expected regular file")
    with path.open("rb") as f:
        return request(
            "POST",
            "/upload",
            f,
            {
                "Content-Length": str(os.fstat(f.fileno()).st_size),
                "X-Filename": quote(path.name, safe=""),
            },
        )


def info(fid):
    return request("GET", "/file/" + valid(fid, FILE))


def download(fid, dest, sha=None, size=None):
    meta = info(fid)
    if sha is not None:
        require(sha == meta["sha256"], "notification SHA-256 mismatch")
    if size is not None:
        require(size == meta["size"], "notification size mismatch")
    dest = Path(dest)
    require(not dest.exists() and not dest.is_symlink(), "destination exists")
    dest.parent.mkdir(parents=True, exist_ok=True)
    f = tempfile.NamedTemporaryFile(dir=dest.parent, delete=False)  # noqa: SIM115
    try:
        with f:
            request("GET", "/download/" + fid, output=f, expected=meta)
            f.flush()
            os.fsync(f.fileno())
        os.link(f.name, dest)
    finally:
        Path(f.name).unlink(missing_ok=True)
    return dict(meta, dest=str(dest), verified=True)


def state(agent):
    root = HOME / hashlib.sha256(URL.encode()).hexdigest()[:16] / valid(agent)
    root.mkdir(parents=True, mode=0o700, exist_ok=True)
    db = sqlite3.connect(root / "state.db", timeout=10)
    db.row_factory = sqlite3.Row
    db.executescript("""
    CREATE TABLE IF NOT EXISTS sent(id TEXT PRIMARY KEY,subject TEXT,body TEXT,seq INTEGER);
    CREATE TABLE IF NOT EXISTS receipts(id TEXT PRIMARY KEY,consumer TEXT,seq INTEGER,reply TEXT,deadline REAL,UNIQUE(consumer,seq));
    CREATE TABLE IF NOT EXISTS uploads(id TEXT PRIMARY KEY,meta TEXT);
    """)
    return db


async def setup(js):
    for name, subjects in [
        (STREAM, ["agent.*.inbox", "role.*", "topic.>"]),
        (
            EVENTS,
            [
                "$JS.EVENT.ADVISORY.CONSUMER." + k + "." + STREAM + ".*"
                for k in ("MAX_DELIVERIES", "MSG_TERMINATED")
            ],
        ),
    ]:
        try:
            cfg = (await js.stream_info(name)).config
            require(
                set(cfg.subjects) == set(subjects)
                and cfg.retention == api.RetentionPolicy.LIMITS
                and cfg.storage == api.StorageType.FILE
                and cfg.max_age == 0,
                "existing stream incompatible: " + name,
            )
        except errors.NotFoundError:
            await js.add_stream(
                name=name,
                subjects=subjects,
                storage=api.StorageType.FILE,
                retention=api.RetentionPolicy.LIMITS,
                discard=api.DiscardPolicy.NEW,
                duplicate_window=120,
            )
    try:
        await js.key_value(BUCKET)
    except errors.BucketNotFoundError:
        await js.create_key_value(
            bucket=BUCKET, history=1, storage=api.StorageType.FILE
        )
    return {"streams": [STREAM, EVENTS], "bucket": BUCKET}


async def lookup(kv, key):
    try:
        return json.loads((await kv.get(key)).value)
    except errors.KeyNotFoundError:
        return None


async def record(kv, key, value):
    try:
        await kv.create(key, dump(value).encode())
    except errors.KeyWrongLastSequenceError:
        pass
    return await lookup(kv, key)


def describe(ci):
    return {
        "consumer": ci.name,
        "subject": ci.config.filter_subject,
        "created": ci.created.isoformat(),
        "pending": ci.num_pending,
        "unread": ci.num_ack_pending,
        "redelivered": ci.num_redelivered,
        "ack_wait": ci.config.ack_wait,
        "max_deliver": ci.config.max_deliver,
    }


async def subscribe(js, a):
    subject = route(a.subject)
    consumer = valid(a.consumer)
    require(1 <= a.ack_wait <= 86400 and a.max_deliver >= 1, "invalid timing")
    try:
        ci = await js.consumer_info(STREAM, consumer)
    except errors.NotFoundError:
        cfg = api.ConsumerConfig(
            durable_name=consumer,
            filter_subject=subject,
            ack_policy=api.AckPolicy.EXPLICIT,
            ack_wait=a.ack_wait,
            max_deliver=a.max_deliver,
            deliver_policy=api.DeliverPolicy(a.start),
        )
        ci = await js.add_consumer(STREAM, cfg)
    c = ci.config
    require(
        c.filter_subject == subject
        and not c.deliver_subject
        and c.ack_policy == api.AckPolicy.EXPLICIT
        and c.ack_wait == a.ack_wait
        and c.max_deliver == a.max_deliver
        and c.deliver_policy == a.start,
        "consumer configuration conflict; check status",
    )
    return describe(ci)


def sent(db, mid):
    row = db.execute("SELECT * FROM sent WHERE id=?", (valid(mid),)).fetchone()
    require(row, "unknown message in this local outbox")
    return row


async def publish(js, db, kv, mid):
    row = sent(db, mid)
    msg = json.loads(row["body"])
    if row["seq"] is not None:
        return {"msg_id": mid, "seq": row["seq"], "already_sent": True}
    if "retract" in msg:
        old = await record(kv, "cancel." + msg["retract"], msg)
        require(old["msg_id"] == mid, "already cancelled by another request")
    elif await lookup(kv, "cancel." + mid):
        raise ValueError("message already cancelled")
    ack = await js.publish(
        row["subject"],
        row["body"].encode(),
        headers={"Nats-Msg-Id": mid},
        stream=STREAM,
    )
    with db:
        db.execute("UPDATE sent SET seq=? WHERE id=?", (ack.seq, mid))
    return {
        "stream": ack.stream,
        "seq": ack.seq,
        "subject": row["subject"],
        "message": msg,
        "duplicate": bool(ack.duplicate),
        "msg_id": mid,
    }


async def send(js, db, kv, a):
    msg = {"msg_id": uuid.uuid4().hex, "sent_at": now(), "content": a.content}
    msg["from"] = a.agent
    if a.cmd == "retract":
        original = sent(db, a.msg_id)
        subject = original["subject"]
        require(
            "retract" not in json.loads(original["body"]),
            "cannot cancel a cancellation",
        )
        existing = await lookup(kv, "cancel." + a.msg_id)
        if existing:
            return await publish(js, db, kv, existing["msg_id"])
        msg["retract"] = a.msg_id
    else:
        subject = route(a.subject)
        if a.reply_to:
            msg["reply_to"] = valid(a.reply_to)
        if a.expires_at:
            stamp(a.expires_at)
            msg["expires_at"] = a.expires_at
        files = [await asyncio.to_thread(info, fid) for fid in a.ref]
        for path in a.file:
            meta = await asyncio.to_thread(upload, path)
            with db:
                db.execute(
                    "INSERT INTO uploads VALUES (?,?)", (meta["file_id"], dump(meta))
                )
            files.append(meta)
        if files:
            msg["files"] = files
        require(msg["content"].strip() or files, "empty message")
    mid = msg["msg_id"]
    body = dump(msg)
    require(
        len(body.encode()) + 128 <= js._nc.max_payload,
        "PAYLOAD_TOO_LARGE; send as file",
    )
    with db:
        db.execute("INSERT INTO sent VALUES (?,?,?,NULL)", (mid, subject, body))
        for f in msg.get("files", []):
            db.execute("DELETE FROM uploads WHERE id=?", (f["file_id"],))
    try:
        return await publish(js, db, kv, mid)
    except Exception as exc:
        raise RuntimeError(f"outbox {mid}: {exc!s}; inspect before retry") from exc


async def expired(js, kv, consumer, limit, before):
    prefix = "expired." + consumer + "."
    keys = []
    watcher = await kv.watch(prefix + "*", ignore_deletes=True, meta_only=True)
    try:
        async for entry in watcher:
            if entry is None:
                break
            keys.append(entry.key)
    finally:
        await watcher.stop()
    items = []
    for seq in sorted(
        (int(k[len(prefix) :]) for k in keys if k.startswith(prefix)), reverse=True
    ):
        if before and seq >= before:
            continue
        try:
            message = json.loads((await js.get_msg(STREAM, seq=seq)).data)
        except errors.NotFoundError:
            message = {"missing": True}
        items.append(
            {
                "seq": seq,
                "message": message,
                "cancelled": bool(await lookup(kv, "cancel." + message["msg_id"]))
                if "msg_id" in message
                else None,
            }
        )
        if len(items) >= limit:
            break
    return {"expired": items}


def parse(data):
    m = json.loads(data)
    require(
        isinstance(m, dict) and isinstance(m.get("content"), str), "malformed message"
    )
    valid(m["from"])
    valid(m["msg_id"])
    stamp(m["sent_at"])
    if "expires_at" in m:
        stamp(m["expires_at"])
    for k in ["reply_to", "retract"]:
        if k in m:
            valid(m[k])
    require(isinstance(m.get("files", []), list), "invalid files")
    for f in m.get("files", []):
        valid(f["file_id"], FILE)
        valid(f["sha256"], r"[a-f0-9]{64}")
        require(
            isinstance(f["size"], int)
            and f["size"] >= 0
            and isinstance(f["filename"], str),
            "invalid file metadata",
        )
    return m


async def receive(js, db, kv, a):
    name = valid(a.consumer)
    if a.folder == "expired":
        return await expired(js, kv, name, a.limit, a.before)
    cfg = (await js.consumer_info(STREAM, name)).config
    sub = await js.pull_subscribe_bind(stream=STREAM, consumer=name)
    skipped = []
    try:
        for _ in range(100):
            try:
                batch = await sub.fetch(1, timeout=a.wait)
            except nats.errors.TimeoutError:
                break
            raw = batch[0]
            seq = raw.metadata.sequence.stream
            deadline = time.time() + cfg.ack_wait
            try:
                m = parse(raw.data)
            except (
                KeyError,
                TypeError,
                ValueError,
                AttributeError,
                OverflowError,
            ) as e:
                await raw.term()
                skipped.append([seq, "malformed", str(e)])
                continue
            if await lookup(kv, "cancel." + m["msg_id"]):
                kind = "cancelled"
            elif "expires_at" in m and stamp(m["expires_at"]) <= time.time():
                await record(
                    kv, f"expired.{name}.{seq}", {"msg_id": m["msg_id"], "at": now()}
                )
                kind = "expired"
            else:
                token = uuid.uuid4().hex
                with db:
                    db.execute("DELETE FROM receipts WHERE deadline<=?", (time.time(),))
                    db.execute(
                        "INSERT OR REPLACE INTO receipts VALUES (?,?,?,?,?)",
                        (token, name, seq, raw.reply, deadline),
                    )
                return {
                    "delivery_id": token,
                    "ack_before": deadline,
                    "seq": seq,
                    "subject": raw.subject,
                    "attempt": raw.metadata.num_delivered,
                    "message": m,
                    "skipped": skipped,
                }
            await raw.ack_sync(timeout=3)
            skipped.append([seq, kind])
        return {"message": None, "skipped": skipped}
    finally:
        await sub.unsubscribe()


async def acknowledge(nc, db, token):
    row = db.execute("SELECT * FROM receipts WHERE id=?", (valid(token),)).fetchone()
    require(
        row and row["deadline"] > time.time(),
        "unknown or expired delivery; receive again",
    )
    require(row["reply"].startswith("$JS.ACK." + STREAM + "."), "invalid ACK address")
    await nc.request(row["reply"], b"", timeout=3)
    with db:
        db.execute("DELETE FROM receipts WHERE id=?", (token,))
    return {"acked": True, "consumer": row["consumer"], "seq": row["seq"]}


async def run(a):
    cmd = a.cmd
    if cmd == "send" and a.stdin:
        require(not a.content, "choose positional content or --stdin")
        a.content = sys.stdin.buffer.read().decode("utf8")
    if cmd == "upload":
        return upload(a.path)
    if cmd == "info":
        return info(a.file_id)
    if cmd == "download":
        return download(a.file_id, a.dest, a.sha256, a.size)
    if cmd == "delete-file":
        return request("DELETE", "/file/" + valid(a.file_id, FILE))
    if cmd != "init":
        require(a.agent, "set AC_AGENT or --agent")
    db = state(a.agent) if a.agent else None
    if cmd == "outbox":
        return {
            "pending": [
                dict(r)
                for r in db.execute(
                    "SELECT id,subject,body FROM sent WHERE seq IS NULL"
                )
            ],
            "unlinked": [
                json.loads(r[0]) for r in db.execute("SELECT meta FROM uploads")
            ],
        }
    nc = await nats.connect(
        URL,
        allow_reconnect=False,
        connect_timeout=3,
        max_reconnect_attempts=1,
        name="agent-comm",
    )
    try:
        js = nc.jetstream()
        if cmd == "init":
            return await setup(js)
        if cmd == "subscribe":
            return await subscribe(js, a)
        if cmd == "unsubscribe":
            consumer = valid(a.consumer)
            result = await js.delete_consumer(STREAM, consumer)
            with db:
                db.execute("DELETE FROM receipts WHERE consumer=?", (consumer,))
            return {"removed": result}
        if cmd == "status":
            return describe(await js.consumer_info(STREAM, valid(a.consumer)))
        if cmd == "subs":
            rows = []
            while page := await js.consumers_info(STREAM, offset=len(rows)):
                rows.extend(map(describe, page))
            return {"consumers": rows}
        if cmd == "failures":
            last = (await js.stream_info(EVENTS)).state.last_seq
            results = []
            for seq in range(last, max(last - a.limit, 0), -1):
                try:
                    event = json.loads((await js.get_msg(EVENTS, seq=seq)).data)
                except errors.NotFoundError:
                    continue
                try:
                    body = json.loads(
                        (await js.get_msg(STREAM, seq=event["stream_seq"])).data
                    )
                except (errors.NotFoundError, ValueError, KeyError):
                    body = None
                results.append({"event": event, "message": body})
            return {"failures": results}
        if cmd == "ack":
            return await acknowledge(nc, db, a.delivery_id)
        kv = await js.key_value(BUCKET)
        if cmd == "receive":
            require(0.05 <= a.wait <= 300, "wait must be 0.05..300")
            return await receive(js, db, kv, a)
        if cmd == "check":
            return {"cancellation": await lookup(kv, "cancel." + valid(a.msg_id))}
        if cmd == "retry":
            return await publish(js, db, kv, a.msg_id)
        return await send(js, db, kv, a)
    finally:
        await nc.flush(timeout=2)
        await nc.close()
        if db:
            db.close()


def cli():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--agent", default=os.getenv("AC_AGENT"))
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ["init", "subs", "outbox"]:
        sub.add_parser(name)
    for name, key in [
        ("info", "file_id"),
        ("upload", "path"),
        ("retry", "msg_id"),
        ("check", "msg_id"),
        ("ack", "delivery_id"),
        ("status", "consumer"),
    ]:
        sub.add_parser(name).add_argument(key)
    s = sub.add_parser("subscribe")
    s.add_argument("subject")
    s.add_argument("consumer")
    s.add_argument("--start", choices=["new", "all"], default="new")
    s.add_argument("--ack-wait", type=int, default=60)
    s.add_argument("--max-deliver", type=int, default=3)
    for name, key in [("unsubscribe", "consumer"), ("delete-file", "file_id")]:
        s = sub.add_parser(name)
        s.add_argument(key)
        s.add_argument("--yes", action="store_true", required=True)
    s = sub.add_parser("send")
    s.add_argument("subject")
    s.add_argument("content", nargs="?", default="")
    s.add_argument("--stdin", action="store_true")
    s.add_argument("--file", action="append", default=[])
    s.add_argument("--ref", action="append", default=[])
    s.add_argument("--reply-to")
    s.add_argument("--expires-at")
    s = sub.add_parser("retract")
    s.add_argument("msg_id")
    s.add_argument("content", nargs="?", default="请停止处理原消息。")
    s = sub.add_parser("download")
    s.add_argument("file_id")
    s.add_argument("dest")
    s.add_argument("--sha256")
    s.add_argument("--size", type=int)
    s = sub.add_parser("receive")
    s.add_argument("consumer")
    s.add_argument("--folder", choices=["inbox", "expired"], default="inbox")
    s.add_argument("--before", type=int)
    s.add_argument("--wait", type=float, default=1.0)
    for t in [s, sub.add_parser("failures")]:
        t.add_argument(
            "--limit", type=int, default=50, choices=range(1, 501), metavar="1..500"
        )
    return p.parse_args()


if __name__ == "__main__":
    try:
        print(dump(asyncio.run(run(cli()))))
    except Exception as exc:  # noqa: BLE001 - single CLI error envelope
        print(dump({"error": type(exc).__name__, "detail": str(exc)}), file=sys.stderr)
        sys.exit(1)
