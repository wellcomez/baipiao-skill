"""Immutable HTTP files for a trusted LAN. No authentication."""

import argparse
import hashlib
import json
import os
import re
import shutil
import tempfile
import uuid
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote


class Handler(BaseHTTPRequestHandler):
    timeout = 60

    def reply(self, status, value):
        body = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/upload":
            return self.reply(404, {"error": "unknown route"})
        lengths = self.headers.get_all("Content-Length", [])
        if (
            self.headers.get("Transfer-Encoding")
            or len(lengths) != 1
            or not re.fullmatch("[0-9]{1,19}", lengths[0])
        ):
            return self.reply(400, {"error": "single Content-Length required"})
        size = int(lengths[0])
        if size > self.server.limit:
            return self.reply(413, {"error": "file too large"})
        name = unquote(self.headers.get("X-Filename", "file"))
        if (
            name in ("", ".", "..")
            or len(name.encode()) > 255
            or re.search(r"[/\\\x00-\x1f\x7f]", name)
        ):
            return self.reply(400, {"error": "invalid filename"})
        root = self.server.root
        fid = "f-" + uuid.uuid4().hex
        temp = Path(tempfile.mkdtemp(dir=root, prefix=".upload-"))
        try:
            h = hashlib.sha256()
            with (temp / "data").open("xb") as f:
                remaining = size
                while remaining:
                    block = self.rfile.read(min(remaining, 256 * 1024))
                    if not block:
                        return self.reply(400, {"error": "truncated upload"})
                    f.write(block)
                    h.update(block)
                    remaining -= len(block)
                f.flush()
                os.fsync(f.fileno())
            meta = {
                "file_id": fid,
                "filename": name,
                "size": size,
                "sha256": h.hexdigest(),
                "created_at": datetime.now(UTC).isoformat(),
            }
            with (temp / "meta.json").open("x", encoding="utf8") as f:
                json.dump(meta, f)
                f.flush()
                os.fsync(f.fileno())
            temp.rename(root / fid)
        except OSError as e:
            return self.reply(500, {"error": str(e)})
        finally:
            if temp.exists():
                shutil.rmtree(temp, ignore_errors=True)
        self.reply(201, meta)

    def do_GET(self):
        root = self.server.root
        if self.path == "/health":
            return self.reply(200, {"ok": True})
        m = re.fullmatch(r"/(download|file)/(f-[a-f0-9]{32})", self.path)
        if not m:
            return self.reply(404, {"error": "not found"})
        folder = root / m[2]
        try:
            if m[1] == "file":
                return self.reply(200, json.loads((folder / "meta.json").read_bytes()))
            f = (folder / "data").open("rb")
        except FileNotFoundError:
            return self.reply(404, {"error": "missing file"})
        with f:
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(os.fstat(f.fileno()).st_size))
            self.send_header("Content-Disposition", "attachment")
            self.end_headers()
            shutil.copyfileobj(f, self.wfile, 256 * 1024)

    def do_DELETE(self):
        m = re.fullmatch(r"/file/(f-[a-f0-9]{32})", self.path)
        if not m:
            return self.reply(404, {"error": "not found"})
        root = self.server.root
        tomb = root / (".delete-" + uuid.uuid4().hex)
        try:
            (root / m[1]).rename(tomb)
        except FileNotFoundError:
            return self.reply(404, {"error": "missing file"})
        shutil.rmtree(tomb)
        self.reply(200, {"deleted": m[1]})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--bind", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8787)
    p.add_argument("--root", type=Path, default=Path("files"))
    p.add_argument("--max-bytes", type=int, default=4 * 1024**3)
    p.add_argument("--inventory", action="store_true", help="local read-only inventory")
    a = p.parse_args()
    a.root.mkdir(mode=0o700, parents=True, exist_ok=True)
    if a.inventory:
        for d in sorted(a.root.iterdir()):
            if d.is_dir():
                print(
                    (d / "meta.json").read_text()
                    if (d / "meta.json").is_file()
                    else json.dumps({"incomplete": d.name})
                )
    else:
        with ThreadingHTTPServer((a.bind, a.port), Handler) as s:
            s.root = a.root.resolve()
            s.limit = a.max_bytes
            print("HTTP", s.server_address, s.root, flush=True)
            s.serve_forever()
