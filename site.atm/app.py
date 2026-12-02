import hashlib
import hmac
import os
import secrets
import sqlite3
import smtplib
from email.message import EmailMessage
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bcrypt
from flask import Flask, jsonify, request, send_from_directory, make_response, redirect
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")
STATIC_ROOT = ROOT / "ATOM" / "Inicio"
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = Path(os.getenv("ATOM_DB_PATH", str(DATA_DIR / "atom.db"))).resolve()
DB_PATH.parent.mkdir(parents=True, exist_ok=True)
SESSION_SECRET = os.getenv("SESSION_SECRET")
if not SESSION_SECRET:
    if os.getenv("FLASK_ENV") == "production":
        raise RuntimeError("Configure SESSION_SECRET before starting the production app.")
    SESSION_SECRET = secrets.token_urlsafe(48)
if os.getenv("FLASK_ENV") == "production":
    if len(SESSION_SECRET) < 32:
        raise RuntimeError("SESSION_SECRET must contain at least 32 characters in production.")
    if not os.getenv("APP_URL", "").startswith("https://"):
        raise RuntimeError("Configure APP_URL with the public HTTPS address in production.")

app = Flask(__name__)
app.config.update(
    SECRET_KEY=SESSION_SECRET,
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
    CREATE TABLE IF NOT EXISTS auth_attempts (
        attempt_key TEXT PRIMARY KEY,
        attempts INTEGER NOT NULL,
        window_started TEXT NOT NULL,
        blocked_until TEXT
    );
    CREATE TABLE IF NOT EXISTS admin_login_challenges (
        challenge_id TEXT PRIMARY KEY,
        user_id INTEGER NOT NULL,
        code_hash TEXT NOT NULL,
        remember INTEGER NOT NULL DEFAULT 0,
        attempts INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    CREATE TABLE IF NOT EXISTS security_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        event_type TEXT NOT NULL,
        email TEXT,
        ip_hash TEXT,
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


def request_data():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else request.form


def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()


def rate_limit_key(scope):
    value = f"{request.remote_addr or 'unknown'}:{scope}".encode()
    return hmac.new(SESSION_SECRET.encode(), value, hashlib.sha256).hexdigest()


def rate_limit_blocked(key, max_attempts=5, window_seconds=900):
    now = datetime.now(timezone.utc)
    con = db()
    row = con.execute("SELECT * FROM auth_attempts WHERE attempt_key=?", (key,)).fetchone()
    if not row:
        con.close()
        return False
    blocked_until = datetime.fromisoformat(row["blocked_until"]) if row["blocked_until"] else None
    if blocked_until and now < blocked_until:
        con.close()
        return True
    window_started = datetime.fromisoformat(row["window_started"])
    if now - window_started >= timedelta(seconds=window_seconds):
        con.execute("DELETE FROM auth_attempts WHERE attempt_key=?", (key,))
        con.commit()
        con.close()
        return False
    con.close()
    return row["attempts"] >= max_attempts


def record_rate_limit_attempt(key, max_attempts=5, window_seconds=900):
    now = datetime.now(timezone.utc)
    con = db()
    con.execute("DELETE FROM auth_attempts WHERE window_started<?",
                ((now - timedelta(days=1)).isoformat(),))
    row = con.execute("SELECT * FROM auth_attempts WHERE attempt_key=?", (key,)).fetchone()
    if not row or now - datetime.fromisoformat(row["window_started"]) >= timedelta(seconds=window_seconds):
        attempts = 1
        window_started = now
    else:
        attempts = row["attempts"] + 1
        window_started = datetime.fromisoformat(row["window_started"])
    blocked_until = (now + timedelta(seconds=window_seconds)).isoformat() if attempts >= max_attempts else None
    con.execute("""
        INSERT OR REPLACE INTO auth_attempts(attempt_key,attempts,window_started,blocked_until)
        VALUES(?,?,?,?)
    """, (key, attempts, window_started.isoformat(), blocked_until))
    con.commit()
    con.close()


def clear_rate_limit(key):
    con = db()
    con.execute("DELETE FROM auth_attempts WHERE attempt_key=?", (key,))
    con.commit()
    con.close()


def log_security_event(event_type, email=""):
    remote_addr = request.remote_addr or ""
    ip_hash = hmac.new(SESSION_SECRET.encode(), remote_addr.encode(), hashlib.sha256).hexdigest() if remote_addr else ""
    con = db()
    con.execute(
        "INSERT INTO security_events(event_type,email,ip_hash,created_at) VALUES(?,?,?,?)",
        (event_type, clean(email, 254).lower(), ip_hash, utc_now()),
    )
    con.execute("DELETE FROM security_events WHERE created_at<?",
                ((datetime.now(timezone.utc) - timedelta(days=90)).isoformat(),))
    con.commit()
    con.close()


def session_from_request():
    token = request.cookies.get("atom_session")
    if not token:
        return None
    con = db()
    row = con.execute("""
        SELECT s.*, u.name, u.email, u.role, u.email_verified
        FROM sessions s JOIN users u ON u.id = s.user_id
        WHERE s.id IN (?, ?) AND s.expires_at > ?
    """, (hash_token(token), token, utc_now())).fetchone()
    con.close()
    return row


def require_user():
    return session_from_request()


def is_admin_session(session):
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    return bool(session and admin_email and session["role"] == "admin"
                and session["email_verified"] and session["email"].lower() == admin_email)


def require_admin():
    session = require_user()
    return session if is_admin_session(session) else None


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
    response.headers["X-Permitted-Cross-Domain-Policies"] = "none"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    if os.getenv("FLASK_ENV") == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
    if request.path.startswith("/api/") or request.path in ("/admin.html", "/dashboard.html"):
        response.headers["Cache-Control"] = "no-store"
    return response


def send_mail(to_email, subject, text):
    host = os.getenv("SMTP_HOST")
    if not host:
        return False
    use_tls = os.getenv("SMTP_SECURE", "false").lower() == "true"
    if os.getenv("FLASK_ENV") == "production" and not use_tls:
        app.logger.error("SMTP must use TLS in production.")
        return False
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = os.getenv("SMTP_FROM", "ATOM <no-reply@example.com>")
    message["To"] = to_email
    message.set_content(text)
    try:
        with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=15) as smtp:
            smtp.ehlo()
            if use_tls:
                smtp.starttls()
                smtp.ehlo()
            user = os.getenv("SMTP_USER")
            if user:
                smtp.login(user, os.getenv("SMTP_PASS", ""))
            smtp.send_message(message)
        return True
    except (smtplib.SMTPException, OSError, ValueError):
        app.logger.exception("Email delivery failed")
        return False


@app.route("/")
def index():
    return send_from_directory(STATIC_ROOT, "front-end.html")


@app.route("/dashboard.html")
def dashboard_page():
    session = require_user()
    if not session:
        return redirect("/auth.html?tab=login")
    if is_admin_session(session):
        return redirect("/admin.html")
    return send_from_directory(STATIC_ROOT, "dashboard.html")


@app.route("/admin.html")
def admin_page():
    session = require_user()
    if not session:
        return redirect("/auth.html?tab=login")
    if not is_admin_session(session):
        return redirect("/dashboard.html")
    return send_from_directory(STATIC_ROOT, "admin.html")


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
    data = request_data()
    name = clean(data.get("name"), 120)
    email = clean(data.get("email"), 254).lower()
    password = data.get("password", "")
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    role = "admin" if admin_email and email == admin_email else "client"
    signup_key = rate_limit_key("signup")
    if rate_limit_blocked(signup_key):
        return jsonify(error="Muitas tentativas. Tente novamente em 15 minutos."), 429
    record_rate_limit_attempt(signup_key)
    if not isinstance(password, str):
        return jsonify(error="Senha inválida"), 400
    if len(name) < 2 or "@" not in email or len(password) < 12:
        return jsonify(error="Informe nome, e-mail válido e senha com 12 caracteres"), 400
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
        token_hash = hash_token(token)
        con.execute("INSERT INTO email_tokens(token,user_id,purpose,expires_at) VALUES(?,?,?,?)",
                    (token_hash, user_id, "verify", (datetime.now(timezone.utc) + timedelta(hours=24)).isoformat()))
        con.commit()
    except sqlite3.IntegrityError:
        con.close()
        return jsonify(error="Este e-mail já está cadastrado"), 409
    con.close()
    log_security_event("account_created", email)
    sent = send_mail(
        email,
        "Confirme seu e-mail na ATOM",
        f"Use este link para confirmar seu cadastro:\n{os.getenv('APP_URL', 'http://localhost:5000')}/api/auth/verify/{token}",
    )
    if not sent:
        con = db()
        con.execute("DELETE FROM email_tokens WHERE token=?", (hash_token(token),))
        con.commit()
        con.close()
        return jsonify(error="Não foi possível enviar o e-mail de confirmação. Tente novamente."), 503
    return jsonify(success=True, email_sent=True, verification_required=True)


def create_login_session(user, remember):
    token = secrets.token_urlsafe(48)
    csrf = secrets.token_urlsafe(32)
    expires = datetime.now(timezone.utc) + (timedelta(days=30) if remember else timedelta(hours=8))
    user_id = user["id"] if "id" in user.keys() else user["user_id"]
    con = db()
    con.execute("INSERT INTO sessions(id,user_id,csrf_token,expires_at) VALUES(?,?,?,?)",
                (hash_token(token), user_id, csrf, expires.isoformat()))
    con.execute("INSERT INTO activities(user_id,action,details,created_at) VALUES(?,?,?,?)",
                (user_id, "login", "Sessão iniciada", utc_now()))
    con.commit()
    con.close()
    response = make_response(jsonify(success=True, role=user["role"], csrf=csrf))
    response.set_cookie("atom_session", token, httponly=True,
                        secure=os.getenv("FLASK_ENV") == "production",
                        samesite="Lax", max_age=int((expires - datetime.now(timezone.utc)).total_seconds()))
    return response


@app.route("/api/auth/login", methods=["POST"])
def login():
    data = request_data()
    email = clean(data.get("email"), 254).lower()
    password = data.get("password", "")
    remember_value = data.get("remember")
    remember = remember_value is True or remember_value in ("on", "true", "1")
    attempt_key = rate_limit_key(f"login:{email}")
    source_attempt_key = rate_limit_key("login-source")
    if rate_limit_blocked(attempt_key) or rate_limit_blocked(source_attempt_key, max_attempts=25):
        return jsonify(error="Muitas tentativas. Tente novamente em 15 minutos."), 429
    if not isinstance(password, str) or len(password.encode("utf-8")) > 72:
        record_rate_limit_attempt(attempt_key)
        record_rate_limit_attempt(source_attempt_key, max_attempts=25)
        log_security_event("login_failed", email)
        return jsonify(error="E-mail ou senha inválidos"), 401
    con = db()
    user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if not user or not bcrypt.checkpw(password.encode(), user["password_hash"].encode()):
        con.close()
        record_rate_limit_attempt(attempt_key)
        record_rate_limit_attempt(source_attempt_key, max_attempts=25)
        log_security_event("login_failed", email)
        return jsonify(error="E-mail ou senha inválidos"), 401
    clear_rate_limit(attempt_key)
    if not user["email_verified"]:
        con.close()
        return jsonify(error="Confirme seu e-mail pelo link enviado antes de entrar."), 403
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    if admin_email:
        desired_role = "admin" if email == admin_email else "client"
        if user["role"] != desired_role:
            con.execute("UPDATE users SET role=?,updated_at=? WHERE id=?",
                        (desired_role, utc_now(), user["id"]))
            con.commit()
            user = con.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone()
            role_event = "admin_role_assigned" if desired_role == "admin" else "admin_role_revoked"
            log_security_event(role_event, email)
    con.close()
    if user["role"] == "admin":
        mfa_key = rate_limit_key(f"admin-mfa-send:{user['id']}")
        if rate_limit_blocked(mfa_key, max_attempts=3, window_seconds=900):
            return jsonify(error="Aguarde antes de solicitar outro código."), 429
        record_rate_limit_attempt(mfa_key, max_attempts=3, window_seconds=900)
        challenge_id = secrets.token_urlsafe(32)
        code = f"{secrets.randbelow(1000000):06d}"
        code_hash = hmac.new(SESSION_SECRET.encode(), code.encode(), hashlib.sha256).hexdigest()
        con = db()
        con.execute("DELETE FROM admin_login_challenges WHERE user_id=?", (user["id"],))
        con.execute("""
            INSERT INTO admin_login_challenges(challenge_id,user_id,code_hash,remember,created_at,expires_at)
            VALUES(?,?,?,?,?,?)
        """, (challenge_id, user["id"], code_hash, int(remember),
              utc_now(), (datetime.now(timezone.utc) + timedelta(minutes=10)).isoformat()))
        con.commit()
        con.close()
        sent = send_mail(user["email"], "Código de acesso ao painel ATOM",
                         f"Seu código de acesso é {code}. Ele expira em 10 minutos.")
        if not sent:
            con = db()
            con.execute("DELETE FROM admin_login_challenges WHERE challenge_id=?", (challenge_id,))
            con.commit()
            con.close()
            log_security_event("admin_mfa_email_failed", email)
            return jsonify(error="Não foi possível enviar o código de acesso. Tente novamente mais tarde."), 503
        log_security_event("admin_mfa_sent", email)
        return jsonify(success=True, mfa_required=True, challenge_id=challenge_id)
    log_security_event("login_success", email)
    return create_login_session(user, remember)


@app.route("/api/auth/admin-verify", methods=["POST"])
def verify_admin_login():
    data = request_data()
    challenge_id = clean(data.get("challenge_id"), 100)
    raw_code = data.get("code")
    code = clean(raw_code, 10)
    if not challenge_id or not isinstance(raw_code, str) or len(raw_code.strip()) != 6 or not code.isdigit():
        return jsonify(error="Informe o código de seis dígitos enviado por e-mail."), 400

    con = db()
    con.execute("BEGIN IMMEDIATE")
    challenge = con.execute("""
        SELECT c.*, u.email, u.role, u.email_verified
        FROM admin_login_challenges c JOIN users u ON u.id=c.user_id
        WHERE c.challenge_id=? AND c.expires_at>?
    """, (challenge_id, utc_now())).fetchone()
    if not challenge:
        con.execute("DELETE FROM admin_login_challenges WHERE challenge_id=?", (challenge_id,))
        con.commit()
        con.close()
        return jsonify(error="Código expirado. Entre novamente para receber outro."), 400
    if challenge["attempts"] >= 5:
        con.execute("DELETE FROM admin_login_challenges WHERE challenge_id=?", (challenge_id,))
        con.commit()
        con.close()
        return jsonify(error="Limite de tentativas atingido. Entre novamente."), 429

    actual_hash = hmac.new(SESSION_SECRET.encode(), code.encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(actual_hash, challenge["code_hash"]):
        attempts = challenge["attempts"] + 1
        if attempts >= 5:
            con.execute("DELETE FROM admin_login_challenges WHERE challenge_id=?", (challenge_id,))
        else:
            con.execute("UPDATE admin_login_challenges SET attempts=? WHERE challenge_id=?",
                        (attempts, challenge_id))
        con.commit()
        email = challenge["email"]
        con.close()
        log_security_event("admin_mfa_failed", email)
        if attempts >= 5:
            return jsonify(error="Limite de tentativas atingido. Entre novamente."), 429
        return jsonify(error="Código incorreto. Confira o e-mail e tente novamente."), 401

    consumed = con.execute("DELETE FROM admin_login_challenges WHERE challenge_id=?", (challenge_id,))
    con.commit()
    con.close()
    if consumed.rowcount != 1:
        return jsonify(error="Código expirado. Entre novamente para receber outro."), 400
    if (challenge["role"] != "admin" or not challenge["email_verified"]
            or challenge["email"].lower() != os.getenv("ADMIN_EMAIL", "").strip().lower()):
        log_security_event("admin_mfa_rejected", challenge["email"])
        return jsonify(error="Acesso não autorizado."), 403
    log_security_event("admin_login_success", challenge["email"])
    return create_login_session(challenge, bool(challenge["remember"]))


@app.route("/api/auth/logout", methods=["POST"])
def logout():
    if not csrf_check():
        return jsonify(error="Falha de validação CSRF"), 403
    token = request.cookies.get("atom_session")
    con = db()
    con.execute("DELETE FROM sessions WHERE id IN (?,?)", (hash_token(token), token))
    con.commit()
    con.close()
    response = make_response(jsonify(success=True))
    response.delete_cookie("atom_session")
    return response


@app.route("/api/auth/verify/<token>")
def verify_email(token):
    con = db()
    row = con.execute("SELECT * FROM email_tokens WHERE token IN (?,?) AND purpose='verify' AND expires_at > ?",
                      (hash_token(token), token, utc_now())).fetchone()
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
    con.execute("DELETE FROM email_tokens WHERE token=?", (row["token"],))
    con.commit()
    con.close()
    log_security_event("email_verified", user["email"])
    return "E-mail confirmado com sucesso.", 200


@app.route("/api/auth/resend-verification", methods=["POST"])
def resend_verification():
    data = request_data()
    email = clean(data.get("email"), 254).lower()
    con = db()
    user = con.execute("SELECT id,email_verified FROM users WHERE email=?", (email,)).fetchone()
    if not user:
        con.close()
        return jsonify(error="Não encontramos uma conta com este e-mail."), 404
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
    token_hash = hash_token(token)
    con.execute(
        "INSERT INTO email_tokens(token,user_id,purpose,expires_at) VALUES(?,?,?,?)",
        (token_hash, user["id"], "verify", (now + timedelta(hours=24)).isoformat()),
    )
    con.commit()
    con.close()

    sent = send_mail(
        email,
        "Confirme seu e-mail na ATOM",
        f"Use este link para confirmar seu cadastro:\n{os.getenv('APP_URL', 'http://localhost:5000')}/api/auth/verify/{token}",
    )
    if not sent:
        con = db()
        con.execute("DELETE FROM email_tokens WHERE token=?", (token_hash,))
        con.commit()
        con.close()
        return jsonify(error="Não foi possível enviar o e-mail. Confira a configuração SMTP do servidor."), 503
    return jsonify(success=True)


@app.route("/api/auth/recover", methods=["POST"])
def recover():
    data = request_data()
    email = clean(data.get("email"), 254).lower()
    recovery_key = rate_limit_key("recover")
    if rate_limit_blocked(recovery_key):
        return jsonify(error="Muitas tentativas. Aguarde antes de tentar novamente."), 429
    record_rate_limit_attempt(recovery_key)
    con = db()
    user = con.execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if user:
        token = secrets.token_urlsafe(32)
        token_hash = hash_token(token)
        con.execute("INSERT INTO email_tokens(token,user_id,purpose,expires_at) VALUES(?,?,?,?)",
                    (token_hash, user["id"], "reset", (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()))
        con.commit()
        send_mail(email, "Recuperação de senha ATOM",
                  f"Use este link para redefinir sua senha:\n{os.getenv('APP_URL', 'http://localhost:5000')}/auth.html?reset={token}")
    con.close()
    return jsonify(success=True)


@app.route("/api/auth/reset", methods=["POST"])
def reset_password():
    data = request_data()
    token = clean(data.get("token"), 200)
    password = data.get("password", "")
    if not isinstance(password, str):
        return jsonify(error="Senha inválida"), 400
    if len(password) < 12:
        return jsonify(error="A nova senha deve ter pelo menos 12 caracteres"), 400
    if len(password.encode("utf-8")) > 72:
        return jsonify(error="A senha deve ter no máximo 72 bytes"), 400
    con = db()
    row = con.execute("SELECT * FROM email_tokens WHERE token IN (?,?) AND purpose='reset' AND expires_at > ?",
                      (hash_token(token), token, utc_now())).fetchone()
    if not row:
        con.close()
        return jsonify(error="Link inválido ou expirado"), 400
    password_hash = bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()
    con.execute("UPDATE users SET password_hash=?, updated_at=? WHERE id=?", (password_hash, utc_now(), row["user_id"]))
    con.execute("DELETE FROM email_tokens WHERE user_id=? AND purpose='reset'", (row["user_id"],))
    con.execute("DELETE FROM sessions WHERE user_id=?", (row["user_id"],))
    con.execute("DELETE FROM admin_login_challenges WHERE user_id=?", (row["user_id"],))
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
    data = request_data()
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
    data = request_data()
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
    data = request_data()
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
    security_events = [dict(e) for e in con.execute(
        "SELECT event_type,email,ip_hash,created_at FROM security_events ORDER BY created_at DESC LIMIT 20"
    )]
    con.close()
    return jsonify(total_clients=total_clients, total_requests=total_requests,
                   active_projects=active_projects, completed_projects=completed_projects,
                   users=users, requests=requests, projects=projects, activities=activities,
                   security_events=security_events)


@app.route("/api/admin/requests/<request_id>", methods=["PATCH"])
def update_request(request_id):
    if not csrf_check():
        return jsonify(error="Falha de validação CSRF"), 403
    session = require_admin()
    if not session:
        return jsonify(error="Acesso administrativo necessário"), 403
    data = request_data()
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
    data = request_data()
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
