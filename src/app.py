#!/usr/bin/env python3
import http.server
import json
import sqlite3
import hashlib
import uuid
import os
import urllib.parse
from datetime import datetime

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
DB_PATH = os.path.join(BASE_DIR, "ticketing.db")

sessions = {}


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = db()
    c = conn.cursor()
    c.execute("""CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT UNIQUE NOT NULL,
        password TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'user',
        email TEXT
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS tickets (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        description TEXT,
        priority TEXT NOT NULL DEFAULT 'medium',
        category TEXT,
        status TEXT NOT NULL DEFAULT 'open',
        created_by INTEGER NOT NULL,
        assigned_to INTEGER,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(created_by) REFERENCES users(id),
        FOREIGN KEY(assigned_to) REFERENCES users(id)
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS comments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        ticket_id INTEGER NOT NULL,
        user_id INTEGER NOT NULL,
        text TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY(ticket_id) REFERENCES tickets(id),
        FOREIGN KEY(user_id) REFERENCES users(id)
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        ticket_id INTEGER,
        message TEXT NOT NULL,
        is_read INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id),
        FOREIGN KEY(ticket_id) REFERENCES tickets(id)
    )""")
    # demo users
    demo = [
        ("admin", "admin", "admin", "admin@firma.local"),
        ("technician", "technician", "technician", "tech@firma.local"),
        ("user", "user", "user", "user@firma.local"),
    ]
    for username, password, role, email in demo:
        try:
            c.execute("INSERT INTO users (username, password, role, email) VALUES (?,?,?,?)",
                      (username, hash_password(password), role, email))
        except sqlite3.IntegrityError:
            pass
    conn.commit()
    conn.close()


def hash_password(p):
    return hashlib.sha256(p.encode()).hexdigest()


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def send_email_simulation(to_email, subject, body):
    print(f"[EMAIL] To: {to_email} | Subject: {subject} | Body: {body}")


def create_notification(conn, user_id, ticket_id, message, email_subject=None):
    c = conn.cursor()
    c.execute("INSERT INTO notifications (user_id, ticket_id, message, created_at) VALUES (?,?,?,?)",
              (user_id, ticket_id, message, now()))
    conn.commit()
    if email_subject:
        row = c.execute("SELECT email FROM users WHERE id=?", (user_id,)).fetchone()
        if row and row["email"]:
            send_email_simulation(row["email"], email_subject, message)


def current_user(handler):
    cookie = handler.headers.get("Cookie", "")
    sid = None
    for part in cookie.split(";"):
        part = part.strip()
        if part.startswith("session="):
            sid = part.split("=", 1)[1]
    if sid and sid in sessions:
        conn = db()
        row = conn.execute("SELECT id, username, role, email FROM users WHERE id=?", (sessions[sid],)).fetchone()
        conn.close()
        if row:
            return dict(row)
    return None


def json_response(handler, data, status=200, headers=None):
    body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    if headers:
        for k, v in headers.items():
            handler.send_header(k, v)
    handler.end_headers()
    handler.wfile.write(body)


def serve_file(handler, path):
    if path == "/" or path == "/static/index.html":
        rel = "index.html"
    elif path.startswith("/static/"):
        rel = path[len("/static/"):]
    else:
        rel = path.lstrip("/")
    full = os.path.join(STATIC_DIR, rel)
    if not os.path.isfile(full):
        handler.send_error(404)
        return
    ext = os.path.splitext(full)[1].lower()
    mime = {".html": "text/html", ".css": "text/css", ".js": "application/javascript",
            ".png": "image/png", ".jpg": "image/jpeg"}.get(ext, "application/octet-stream")
    with open(full, "rb") as f:
        data = f.read()
    handler.send_response(200)
    handler.send_header("Content-Type", mime)
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        if path == "/":
            serve_file(self, "/static/index.html")
            return
        if path.startswith("/static/"):
            serve_file(self, path)
            return
        user = current_user(self)
        if path == "/api/me":
            if not user:
                json_response(self, {"error": "unauthorized"}, 401)
            else:
                json_response(self, user)
            return
        if path == "/api/tickets":
            if not user:
                json_response(self, {"error": "unauthorized"}, 401)
                return
            params = urllib.parse.parse_qs(parsed.query)
            status = params.get("status", [None])[0]
            priority = params.get("priority", [None])[0]
            conn = db()
            q = """SELECT t.*, u.username AS creator_name, a.username AS assignee_name
                   FROM tickets t
                   JOIN users u ON u.id=t.created_by
                   LEFT JOIN users a ON a.id=t.assigned_to
                   WHERE 1=1"""
            args = []
            if user["role"] == "user":
                q += " AND t.created_by=?"
                args.append(user["id"])
            if status:
                q += " AND t.status=?"
                args.append(status)
            if priority:
                q += " AND t.priority=?"
                args.append(priority)
            q += " ORDER BY t.id DESC"
            rows = [dict(r) for r in conn.execute(q, args).fetchall()]
            conn.close()
            json_response(self, rows)
            return
        m = path.strip("/").split("/")
        if len(m) == 3 and m[0] == "api" and m[1] == "tickets":
            tid = int(m[2])
            if not user:
                json_response(self, {"error": "unauthorized"}, 401)
                return
            conn = db()
            ticket = conn.execute("""SELECT t.*, u.username AS creator_name, a.username AS assignee_name
                                    FROM tickets t JOIN users u ON u.id=t.created_by
                                    LEFT JOIN users a ON a.id=t.assigned_to
                                    WHERE t.id=?""", (tid,)).fetchone()
            if not ticket:
                conn.close()
                json_response(self, {"error": "not found"}, 404)
                return
            ticket = dict(ticket)
            if user["role"] == "user" and ticket["created_by"] != user["id"]:
                conn.close()
                json_response(self, {"error": "forbidden"}, 403)
                return
            comments = [dict(r) for r in conn.execute(
                """SELECT c.*, u.username FROM comments c JOIN users u ON u.id=c.user_id
                   WHERE c.ticket_id=? ORDER BY c.id""", (tid,)).fetchall()]
            conn.close()
            ticket["comments"] = comments
            json_response(self, ticket)
            return
        if path == "/api/notifications":
            if not user:
                json_response(self, {"error": "unauthorized"}, 401)
                return
            conn = db()
            rows = [dict(r) for r in conn.execute(
                "SELECT * FROM notifications WHERE user_id=? ORDER BY id DESC LIMIT 50", (user["id"],)).fetchall()]
            conn.close()
            json_response(self, rows)
            return
        if path == "/api/users":
            if not user or user["role"] not in ("admin", "technician"):
                json_response(self, {"error": "forbidden"}, 403)
                return
            conn = db()
            rows = [dict(r) for r in conn.execute("SELECT id, username, role, email FROM users").fetchall()]
            conn.close()
            json_response(self, rows)
            return
        if path == "/api/reports":
            if not user or user["role"] != "admin":
                json_response(self, {"error": "forbidden"}, 403)
                return
            conn = db()
            total = conn.execute("SELECT COUNT(*) c FROM tickets").fetchone()["c"]
            by_status = [dict(r) for r in conn.execute("SELECT status, COUNT(*) c FROM tickets GROUP BY status").fetchall()]
            by_priority = [dict(r) for r in conn.execute("SELECT priority, COUNT(*) c FROM tickets GROUP BY priority").fetchall()]
            conn.close()
            json_response(self, {"total": total, "by_status": by_status, "by_priority": by_priority})
            return
        self.send_error(404)

    def do_POST(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b""
        try:
            data = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            data = {}
        user = current_user(self)

        if path == "/api/register":
            username = (data.get("username") or "").strip()
            password = data.get("password") or ""
            email = (data.get("email") or "").strip()
            if not username or not password:
                json_response(self, {"error": "username and password required"}, 400)
                return
            conn = db()
            try:
                conn.execute("INSERT INTO users (username, password, role, email) VALUES (?,?,?,?)",
                            (username, hash_password(password), "user", email))
                conn.commit()
            except sqlite3.IntegrityError:
                conn.close()
                json_response(self, {"error": "username taken"}, 400)
                return
            conn.close()
            json_response(self, {"ok": True})
            return

        if path == "/api/login":
            username = data.get("username")
            password = data.get("password")
            conn = db()
            row = conn.execute("SELECT id, username, password, role, email FROM users WHERE username=?",
                              (username,)).fetchone()
            conn.close()
            if not row or row["password"] != hash_password(password):
                json_response(self, {"error": "invalid credentials"}, 401)
                return
            sid = uuid.uuid4().hex
            sessions[sid] = row["id"]
            json_response(self, {"id": row["id"], "username": row["username"], "role": row["role"], "email": row["email"]},
                         headers={"Set-Cookie": f"session={sid}; Path=/; HttpOnly"})
            return

        if path == "/api/logout":
            cookie = self.headers.get("Cookie", "")
            sid = None
            for part in cookie.split(";"):
                part = part.strip()
                if part.startswith("session="):
                    sid = part.split("=", 1)[1]
            if sid in sessions:
                del sessions[sid]
            json_response(self, {"ok": True}, headers={"Set-Cookie": "session=; Path=/; Max-Age=0"})
            return

        if path == "/api/tickets":
            if not user:
                json_response(self, {"error": "unauthorized"}, 401)
                return
            title = (data.get("title") or "").strip()
            if not title:
                json_response(self, {"error": "title required"}, 400)
                return
            description = data.get("description") or ""
            priority = data.get("priority") or "medium"
            category = data.get("category") or ""
            conn = db()
            c = conn.cursor()
            c.execute("""INSERT INTO tickets (title, description, priority, category, status, created_by, created_at, updated_at)
                         VALUES (?,?,?,?,?,?,?,?)""",
                      (title, description, priority, category, "open", user["id"], now(), now()))
            tid = c.lastrowid
            conn.commit()
            # notify technicians/admins
            techs = conn.execute("SELECT id FROM users WHERE role IN ('technician','admin')").fetchall()
            for t in techs:
                create_notification(conn, t["id"], tid,
                                    f"Новый тикет #{tid}: {title}",
                                    email_subject=f"Новый тикет #{tid}")
            conn.close()
            json_response(self, {"id": tid})
            return

        parts = path.strip("/").split("/")
        if len(parts) == 4 and parts[0] == "api" and parts[1] == "tickets":
            tid = int(parts[2])
            action = parts[3]
            if not user:
                json_response(self, {"error": "unauthorized"}, 401)
                return
            conn = db()
            ticket = conn.execute("SELECT * FROM tickets WHERE id=?", (tid,)).fetchone()
            if not ticket:
                conn.close()
                json_response(self, {"error": "not found"}, 404)
                return
            ticket = dict(ticket)
            if action == "status":
                new_status = data.get("status")
                if new_status not in ("open", "in_progress", "resolved", "closed"):
                    conn.close()
                    json_response(self, {"error": "invalid status"}, 400)
                    return
                if user["role"] == "user" and ticket["created_by"] != user["id"]:
                    conn.close()
                    json_response(self, {"error": "forbidden"}, 403)
                    return
                if user["role"] == "user" and new_status != "closed":
                    conn.close()
                    json_response(self, {"error": "forbidden"}, 403)
                    return
                conn.execute("UPDATE tickets SET status=?, updated_at=? WHERE id=?", (new_status, now(), tid))
                conn.commit()
                # notify creator
                create_notification(conn, ticket["created_by"], tid,
                                    f"Статус тикета #{tid} изменён на {new_status}",
                                    email_subject=f"Обновление тикета #{tid}")
                if ticket["assigned_to"]:
                    create_notification(conn, ticket["assigned_to"], tid,
                                        f"Статус тикета #{tid} изменён на {new_status}")
                conn.close()
                json_response(self, {"ok": True})
                return
            if action == "assign":
                if user["role"] not in ("admin", "technician"):
                    conn.close()
                    json_response(self, {"error": "forbidden"}, 403)
                    return
                assignee = data.get("assigned_to")
                conn.execute("UPDATE tickets SET assigned_to=?, status='in_progress', updated_at=? WHERE id=?",
                            (assignee, now(), tid))
                conn.commit()
                if assignee:
                    create_notification(conn, assignee, tid,
                                        f"Вам назначен тикет #{tid}",
                                        email_subject=f"Назначение тикета #{tid}")
                conn.close()
                json_response(self, {"ok": True})
                return
            if action == "comments":
                text = (data.get("text") or "").strip()
                if not text:
                    conn.close()
                    json_response(self, {"error": "text required"}, 400)
                    return
                conn.execute("INSERT INTO comments (ticket_id, user_id, text, created_at) VALUES (?,?,?,?)",
                            (tid, user["id"], text, now()))
                conn.commit()
                # notify creator and assignee
                if user["id"] != ticket["created_by"]:
                    create_notification(conn, ticket["created_by"], tid,
                                        f"Новый комментарий к тикету #{tid}")
                if ticket["assigned_to"] and user["id"] != ticket["assigned_to"]:
                    create_notification(conn, ticket["assigned_to"], tid,
                                        f"Новый комментарий к тикету #{tid}")
                conn.close()
                json_response(self, {"ok": True})
                return
            conn.close()
            self.send_error(404)
            return

        if path.startswith("/api/notifications/") and path.endswith("/read"):
            if not user:
                json_response(self, {"error": "unauthorized"}, 401)
                return
            nid = int(path.split("/")[3])
            conn = db()
            conn.execute("UPDATE notifications SET is_read=1 WHERE id=? AND user_id=?", (nid, user["id"]))
            conn.commit()
            conn.close()
            json_response(self, {"ok": True})
            return

        self.send_error(404)


if __name__ == "__main__":
    init_db()
    port = 8000
    print(f"IT Ticketing app running at http://127.0.0.1:{port}")
    print("Demo users: admin/admin, technician/technician, user/user")
    http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler).serve_forever()
