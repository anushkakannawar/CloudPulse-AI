"""The disposable checkout worker used by the local classroom drill."""

import argparse
import json
import os
import sqlite3
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from uuid import UUID

ORDER_CENTS = 1000


def checkout(ledger: Path, order_id: UUID) -> dict:
    with closing(sqlite3.connect(ledger)) as db, db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS receipts (id TEXT PRIMARY KEY, cents INTEGER NOT NULL)"
        )
        db.execute(
            "INSERT INTO receipts VALUES (?, ?) ON CONFLICT(id) DO NOTHING",
            (str(order_id), ORDER_CENTS),
        )
        count, cents = db.execute(
            "SELECT count(*), sum(cents) FROM receipts WHERE id=?", (str(order_id),)
        ).fetchone()
    return {"order_id": str(order_id), "receipts": count, "fulfilled_cents": cents}


class Store(BaseHTTPRequestHandler):
    def reply(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/":
            return self.send_error(404)
        self.reply(200, {"worker_pid": os.getpid()})

    def do_POST(self):
        if not self.path.startswith("/orders/"):
            return self.send_error(404)
        try:
            order_id = UUID(self.path.removeprefix("/orders/"))
        except ValueError:
            return self.send_error(400)
        self.reply(200, checkout(self.server.ledger, order_id))

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--startup-fault", action="store_true")
    args = parser.parse_args()
    if args.startup_fault:
        raise SystemExit("Classroom drill: injected checkout startup failure")
    with ThreadingHTTPServer(("127.0.0.1", 8081), Store) as server:
        server.ledger = args.ledger
        server.serve_forever()
