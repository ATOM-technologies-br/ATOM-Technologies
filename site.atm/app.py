import os
import secrets
import sqlite3
import smtplib
from email.message import EmailMessage
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bcrypt
from flask import Flask, jsonify, request, send_from_directory, make_response
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
STATIC_ROOT = ROOT / "ATOM" / "Inicio"
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "atom.db"

app = Flask(__name__)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=os.getenv("FLASK_ENV") == "production",
    SESSION_COOKIE_SAMESITE="Lax",
)


def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'client',
        email_verified INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS sessions (
        id TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        csrf_token TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS email_tokens (
        token TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        purpose TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS requests (
        id TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        project_name TEXT NOT NULL,
        site_type TEXT NOT NULL,
        objective TEXT NOT NULL,
        description TEXT NOT NULL,
        features TEXT,
        visual_references TEXT,
        deadline TEXT,
        additional_info TEXT,
        status TEXT NOT NULL DEFAULT 'Recebida',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        request_id TEXT,
        name TEXT NOT NULL,
        description TEXT,
        status TEXT NOT NULL DEFAULT 'Planejamento',
        observations TEXT,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE,
        FOREIGN KEY(request_id) REFERENCES requests(id) ON DELETE SET NULL
    );
    CREATE TABLE IF NOT EXISTS activities (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER,
        action TEXT NOT NULL,
        details TEXT,
        created_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE SET NULL
    );
    CREATE TABLE IF NOT EXISTS contact_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL,
        subject TEXT NOT NULL,
        message TEXT NOT NULL,
        created_at TEXT NOT NULL
    );
    """)
    con.commit()
    con.close()


init_db()


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def clean(value, limit=2000):
    if value is None:
        return ""
    return str(value).strip()[:limit]


def session_from_request():
    token = request.cookies.get("atom_session")
    if not token:
        return None
    con = db()
    row = con.execute("""
        SELECT s.*, u.name, u.email, u.role, u.email_verified
        FROM sessions s JOIN users u ON u.id = s.user_id
        WHERE s.id = ? AND s.expires_at > ?
    """, (token, utc_now())).fetchone()
    con.close()
    return row


def require_user():
    return session_from_request()


def require_admin():
    session = require_user()
    return session if session and session["role"] == "admin" and session["email_verified"] else None


def csrf_check():
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return True
    session = session_from_request()
    if not session:
        return False
    return clean(request.headers.get("X-CSRF-Token")) == session["csrf_token"]


@app.after_request
def security_headers(response):
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    response.headers["Content-Security-Policy"] = "default-src 'self'; img-src 'self' data: https:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src 'self' https://fonts.gstatic.com; script-src 'self'; connect-src 'self'"
    return response


def send_mail(to_email, subject, text):
    host = os.getenv("SMTP_HOST")
    if not host:
        return False
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = os.getenv("SMTP_FROM", "ATOM <no-reply@example.com>")
    message["To"] = to_email
    message.set_content(text)
    try:
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587"))) as smtp:
            smtp.ehlo()
            if os.getenv("SMTP_SECURE", "false").lower() == "true":
                smtp.starttls()
            user = os.getenv("SMTP_USER")
            if user:
                smtp.login(user, os.getenv("SMTP_PASS", ""))
            smtp.send_message(message)
        return True
    except Exception:
        app.logger.exception("Email delivery failed")
        return False


@app.route("/")
def index():
    return send_from_directory(STATIC_ROOT, "front-end.html")


@app.route("/<path:path>")
def static_files(path):
    candidate = STATIC_ROOT / path
    if candidate.is_file():
        return send_from_directory(STATIC_ROOT, path)
    return jsonify(error="Recurso não encontrado"), 404


@app.route("/api/csrf")
def csrf():
    session = session_from_request()
    if not session:
        return jsonify(error="Não autenticado"), 401
    return jsonify(csrf=session["csrf_token"])


@app.route("/api/auth/signup", methods=["POST"])
def signup():
    data = request.get_json(silent=True) or request.form
    name = clean(data.get("name"), 120)
    email = clean(data.get("email"), 254).lower()
    password = data.get("password", "")
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    role = "admin" if admin_email and email == admin_email else "client"
    if not isinstance(password, str):
        return jsonify(error="Senha inválida"), 400
    if len(name) < 2 or "@" not in email or len(password) < 10:
        return jsonify(error="Informe nome, e-mail válido e senha com 10 caracteres"), 400
    if len(password.encode("utf-8")) > 72:
        return jsonify(error="A senha deve ter no máximo 72 bytes"), 400
    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    con = db()
    try:
        cur = con.execute(
            "INSERT INTO users(name,email,password_hash,role,email_verified,created_at,updated_at) VALUES(?,?,?,?,0,?,?)",
            (name, email, password_hash, role, utc_now(), utc_now()),
        )
        user_id = cur.lastrowid
        token = secrets.token_urlsafe(32)
        con.execute("INSERT INTO email_tokens(token,user_id,purpose,expires_at) VALUES(?,?,?,?)",
                    (token, user_id, "verify", (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()))
        con.commit()
    except sqlite3.IntegrityError:
        con.close()
        return jsonify(error="Este e-mail já está cadastrado"), 409
    con.close()
    sent = send_mail(email, "Confirme seu e-mail na ATOM",
                     f"Use este link para confirmar seu cadastro:\n{os.getenv('APP_URL', 'http://localhost:5000')}/api/auth/verify/{token}")
    return jsonify(success=True, email_sent=sent, verification_required=role == "admin")


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request.get_json(silent=True) or request.form
    email = clean(data.get("email"), 254).lower()
    password = data.get("password", "")
    remember = bool(data.get("remember"))
    if not isinstance(password, str) or len(password.encode("utf-8")) > 72:
        return jsonify(error="E-mail ou senha inválidos"), 401
    con = db()
    user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not user or not bcrypt.checkpw(password.encode(), user["password_hash"].encode()):
        con.close()
        return jsonify(error="E-mail ou senha inválidos"), 401
    if user["role"] == "admin" and not user["email_verified"]:
        con.close()
        return jsonify(error="Confirme o e-mail do administrador pelo link enviado antes de entrar."), 403
    token = secrets.token_urlsafe(48)
    csrf = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + (timedelta(days=30) if remember else timedelta(hours=8))
    con.execute("INSERT INTO sessions(id,user_id,csrf_token,expires_at) VALUES(?,?,?,?)",
                (token, user["id"], csrf, expires.isoformat()))
    con.execute("INSERT INTO activities(user_id,action,details,created_at) VALUES(?,?,?,?)",
                (user["id"], "login", "Sessão iniciada", utc_now()))
    con.commit()
    con.close()
    response = make_response(jsonify(success=True, role=user["role"], csrf=csrf))
    response.set_cookie("atom_session", token, httponly=True,
                        secure=os.getenv("FLASK_ENV") == "production",
                        samesite="Lax", max_age=int((expires - datetime.now(timezone.utc)).total_seconds()))
    return response


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    if not csrf_check():
        return jsonify(error="Falha de validação CSRF"), 403
    token = request.cookies.get("atom_session")
    con = db()
    con.execute("DELETE FROM sessions WHERE id=?", (token,))
    con.commit()
    con.close()
    response = make_response(jsonify(success=True))
    response.delete_cookie("atom_session")
    return response


@app.route("/api/auth/verify/<token>")
def verify_email(token):
    con = db()
    row = con.execute("SELECT * FROM email_tokens WHERE token=? AND purpose='verify' AND expires_at > ?",
                      (token, utc_now())).fetchone()
    if not row:
        con.close()
        return "Link inválido ou expirado.", 400
    user = con.execute("SELECT email FROM users WHERE id=?", (row["user_id"],)).fetchone()
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    if admin_email and user["email"].lower() == admin_email:
        con.execute("UPDATE users SET email_verified=1,role='admin',updated_at=? WHERE id=?",
                    (utc_now(), row["user_id"]))
    else:
        con.execute("UPDATE users SET email_verified=1,updated_at=? WHERE id=?",
                    (utc_now(), row["user_id"]))
    con.execute("DELETE FROM email_tokens WHERE token=?", (token,))
    con.commit()
    con.close()
    return "E-mail confirmado com sucesso.", 200


@app.route("/api/auth/resend-verification", methods=["POST"])
def resend_verification():
    data = request.get_json(silent=True) or request.form
    email = clean(data.get("email"), 254).lower()
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    if not admin_email or email != admin_email:
        return jsonify(error="Endereço de administrador inválido"), 400

    con = db()
    user = con.execute("SELECT id,email_verified FROM users WHERE email=?", (email,)).fetchone()
    if not user:
        con.close()
        return jsonify(error="Crie primeiro a conta administrativa com este endereço"), 404
    if user["email_verified"]:
        con.close()
        return jsonify(error="Este endereço já foi confirmado"), 409

    now = datetime.now(timezone.utc)
    existing = con.execute(
        "SELECT token,expires_at FROM email_tokens WHERE user_id=? AND purpose='verify'",
        (user["id"],),
    ).fetchone()
    if existing:
        sent_at = datetime.fromisoformat(existing["expires_at"]) - timedelta(hours=24)
        if now - sent_at < timedelta(minutes=5):
            con.close()
            return jsonify(error="Aguarde alguns minutos antes de pedir outro link"), 429
        con.execute("DELETE FROM email_tokens WHERE token=?", (existing["token"],))

    token = secrets.token_urlsafe(32)
    con.execute(
        "INSERT INTO email_tokens(token,user_id,purpose,expires_at) VALUES(?,?,?,?)",
        (token, user["id"], "verify", (now + timedelta(hours=24)).isoformat()),
    )
    con.commit()
    con.close()

    sent = send_mail(
        email,
        "Confirme seu e-mail na ATOM",
        f"Use este link para confirmar seu cadastro:\n{os.getenv('APP_URL', 'http://localhost:5000')}/api/auth/verify/{token}",
    )
    if not sent:
        return jsonify(error="Não foi possível enviar o e-mail. Confira a configuração SMTP do servidor."), 503
    return jsonify(success=True)


@app.route("/api/auth/recover", methods=["POST"])
def recover():
    data = request.get_json(silent=True) or request.form
    email = clean(data.get("email"), 254).lower()
    con = db()
    user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if user:
        token = secrets.token_urlsafe(32)
        con.execute("INSERT INTO email_tokens(token,user_id,purpose,expires_at) VALUES(?,?,?,?)",
                    (token, user["id"], "reset", (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()))
        con.commit()
        send_mail(email, "Recuperação de senha ATOM",
                  f"Use este link para redefinir sua senha:\n{os.getenv('APP_URL', 'http://localhost:5000')}/auth.html?reset={token}")
    con.close()
    return jsonify(success=True)


@app.route("/api/auth/reset", methods=["POST"])
def reset_password():
    data = request.get_json(silent=True) or request.form
    token = clean(data.get("token"), 200)
    password = data.get("password", "")
    if not isinstance(password, str):
        return jsonify(error="Senha inválida"), 400
    if len(password) < 10:
        return jsonify(error="A nova senha deve ter pelo menos 10 caracteres"), 400
    if len(password.encode("utf-8")) > 72:
        return jsonify(error="A senha deve ter no máximo 72 bytes"), 400
    con = db()
    row = con.execute("SELECT * FROM email_tokens WHERE token=? AND purpose='reset' AND expires_at > ?",
                      (token, utc_now())).fetchone()
    if not row:
        con.close()
        return jsonify(error="Link inválido ou expirado"), 400
    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    con.execute("UPDATE users SET password_hash=?, updated_at=? WHERE id=?", (password_hash, utc_now(), row["user_id"]))
    con.execute("DELETE FROM email_tokens WHERE user_id=? AND purpose='reset'", (row["user_id"],))
    con.execute("DELETE FROM sessions WHERE user_id=?", (row["user_id"],))
    con.commit()
    con.close()
    return jsonify(success=True)


@app.route("/api/me")
def me():
    session = require_user()
    if not session:
        return jsonify(error="Não autenticado"), 401
    con = db()
    requests = [dict(r) for r in con.execute(
        "SELECT * FROM requests WHERE user_id=? ORDER BY created_at DESC", (session["user_id"],))]
    projects = [dict(p) for p in con.execute(
        "SELECT * FROM projects WHERE user_id=? ORDER BY created_at DESC", (session["user_id"],))]
    activities = [dict(a) for a in con.execute(
        "SELECT * FROM activities WHERE user_id=? ORDER BY created_at DESC LIMIT 20", (session["user_id"],))]
    con.close()
    return jsonify(user={"id": session["user_id"], "name": session["name"], "email": session["email"],
                         "role": session["role"], "email_verified": session["email_verified"]},
                  requests=requests, projects=projects, activities=activities)


@app.route("/api/profile", methods=["PUT"])
def profile():
    if not csrf_check():
        return jsonify(error="Falha de validação CSRF"), 403
    session = require_user()
    if not session:
        return jsonify(error="Não autenticado"), 401
    data = request.get_json(silent=True) or {}
    name = clean(data.get("name"), 120)
    if len(name) < 2:
        return jsonify(error="Nome inválido"), 400
    con = db()
    con.execute("UPDATE users SET name=?,updated_at=? WHERE id=?", (name, utc_now(), session["user_id"]))
    con.commit()
    con.close()
    return jsonify(success=True)


@app.route("/api/requests", methods=["POST"])
def create_request():
    if not csrf_check():
        return jsonify(error="Falha de validação CSRF"), 403
    session = require_user()
    if not session:
        return jsonify(error="Não autenticado"), 401
    data = request.get_json(silent=True) or {}
    required = ("project_name", "site_type", "objective", "description")
    if any(len(clean(data.get(k))) < 2 for k in required):
        return jsonify(error="Preencha os campos obrigatórios"), 400
    con = db()
    request_id = "ATOM-" + secrets.token_hex(5).upper()
    con.execute("""
        INSERT INTO requests(id,user_id,project_name,site_type,objective,description,features,visual_references,deadline,additional_info,status,created_at,updated_at)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
    """, (request_id, session["user_id"], clean(data["project_name"], 160), clean(data["site_type"], 80),
          clean(data["objective"], 500), clean(data["description"], 4000),
          clean(data.get("features"), 2000),
          clean(data.get("visual_references") or data.get("references"), 2000),
          clean(data.get("deadline"), 100), clean(data.get("additional_info"), 4000),
          "Recebida", utc_now(), utc_now()))
    con.execute("INSERT INTO activities(user_id,action,details,created_at) VALUES(?,?,?,?)",
                (session["user_id"], "request_created", f"Solicitação {request_id}", utc_now()))
    con.commit()
    con.close()
    return jsonify(success=True, id=request_id)


@app.route("/api/contact", methods=["POST"])
def contact():
    data = request.get_json(silent=True) or request.form
    name, email = clean(data.get("name"), 120), clean(data.get("email"), 254)
    subject, message = clean(data.get("subject"), 180), clean(data.get("message"), 5000)
    if len(name) < 2 or "@" not in email or len(subject) < 2 or len(message) < 10:
        return jsonify(error="Preencha todos os campos corretamente"), 400
    con = db()
    con.execute("INSERT INTO contact_messages(name,email,subject,message,created_at) VALUES(?,?,?,?,?)",
                (name, email, subject, message, utc_now()))
    con.commit()
    con.close()
    return jsonify(success=True)


@app.route("/api/admin/overview")
def admin_overview():
    session = require_admin()
    if not session:
        return jsonify(error="Acesso administrativo necessário"), 403
    con = db()
    total_clients = con.execute("SELECT COUNT(*) FROM users WHERE role='client'").fetchone()[0]
    total_requests = con.execute("SELECT COUNT(*) FROM requests").fetchone()[0]
    active_projects = con.execute("SELECT COUNT(*) FROM projects WHERE status!='Concluído'").fetchone()[0]
    completed_projects = con.execute("SELECT COUNT(*) FROM projects WHERE status='Concluído'").fetchone()[0]
    users = [dict(r) for r in con.execute("SELECT id,name,email,role,email_verified,created_at FROM users ORDER BY created_at DESC")]
    requests = [dict(r) for r in con.execute("SELECT * FROM requests ORDER BY created_at DESC")]
    projects = [dict(r) for r in con.execute("SELECT * FROM projects ORDER BY created_at DESC")]
    activities = [dict(r) for r in con.execute("SELECT * FROM activities ORDER BY created_at DESC LIMIT 30")]
    con.close()
    return jsonify(total_clients=total_clients, total_requests=total_requests,
                   active_projects=active_projects, completed_projects=completed_projects,
                   users=users, requests=requests, projects=projects, activities=activities)


@app.route("/api/admin/requests/<request_id>", methods=["PATCH"])
def update_request(request_id):
    if not csrf_check():
        return jsonify(error="Falha de validação CSRF"), 403
    session = require_admin()
    if not session:
        return jsonify(error="Acesso administrativo necessário"), 403
    data = request.get_json(silent=True) or {}
    status = clean(data.get("status"), 40)
    if status not in ("Recebida", "Em análise", "Planejamento", "Em desenvolvimento", "Em revisão", "Concluída"):
        return jsonify(error="Status inválido"), 400
    con = db()
    result = con.execute("UPDATE requests SET status=?,updated_at=? WHERE id=?", (status, utc_now(), request_id))
    if result.rowcount == 0:
        con.close()
        return jsonify(error="Solicitação não encontrada"), 404
    con.execute("INSERT INTO activities(user_id,action,details,created_at) VALUES(?,?,?,?)",
                (session["user_id"], "request_updated", f"{request_id}: {status}", utc_now()))
    con.commit()
    con.close()
    return jsonify(success=True)


@app.route("/api/admin/projects", methods=["POST"])
def create_project():
    if not csrf_check():
        return jsonify(error="Falha de validação CSRF"), 403
    session = require_admin()
    if not session:
        return jsonify(error="Acesso administrativo necessário"), 403
    data = request.get_json(silent=True) or {}
    user_id = data.get("user_id")
    name = clean(data.get("name"), 160)
    if not isinstance(user_id, int) or len(name) < 2:
        return jsonify(error="Usuário e nome são obrigatórios"), 400
    con = db()
    if not con.execute("SELECT 1 FROM users WHERE id=? AND role='client'", (user_id,)).fetchone():
        con.close()
        return jsonify(error="Cliente não encontrado"), 404
    con.execute("""INSERT INTO projects(user_id,request_id,name,description,status,observations,created_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?)""",
                (user_id, clean(data.get("request_id"), 100), name, clean(data.get("description"), 4000),
                 clean(data.get("status"), 40) or "Planejamento", clean(data.get("observations"), 4000),
                 utc_now(), utc_now()))
    con.commit()
    con.close()
    return jsonify(success=True)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.getenv("PORT", "5000")), debug=os.getenv("FLASK_DEBUG") == "1")
