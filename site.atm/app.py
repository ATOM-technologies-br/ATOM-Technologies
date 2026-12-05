import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import smtplib
import stat
from email.message import EmailMessage
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import bcrypt
from cryptography.fernet import Fernet, InvalidToken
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
IS_PRODUCTION = os.getenv("FLASK_ENV") == "production"
if not SESSION_SECRET:
    if IS_PRODUCTION:
        raise RuntimeError("Configure SESSION_SECRET before starting the production app.")
    SESSION_SECRET = secrets.token_urlsafe(48)
if IS_PRODUCTION:
    if len(SESSION_SECRET) < 32:
        raise RuntimeError("SESSION_SECRET must contain at least 32 characters in production.")
    if not os.getenv("APP_URL", "").startswith("https://"):
        raise RuntimeError("Configure APP_URL with the public HTTPS address in production.")

def load_data_encryption_key():
    encryption_key = os.getenv("DATA_ENCRYPTION_KEY")
    if not encryption_key and IS_PRODUCTION:
        raise RuntimeError("Configure DATA_ENCRYPTION_KEY before starting the production app.")
    if not encryption_key:
        key_path = Path(os.getenv("ATOM_DATA_KEY_PATH", str(DATA_DIR / ".encryption.key")))
        key_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            encryption_key = key_path.read_text(encoding="ascii").strip()
        except FileNotFoundError:
            generated_key = Fernet.generate_key().decode("ascii")
            try:
                with key_path.open("x", encoding="ascii") as key_file:
                    key_file.write(generated_key + "\n")
                if os.name == "posix":
                    key_path.chmod(stat.S_IRUSR | stat.S_IWUSR)
                encryption_key = generated_key
            except FileExistsError:
                encryption_key = key_path.read_text(encoding="ascii").strip()
    try:
        Fernet(encryption_key.encode("ascii"))
    except (ValueError, UnicodeEncodeError) as error:
        raise RuntimeError("DATA_ENCRYPTION_KEY is invalid; expected a Fernet key.") from error
    return encryption_key


DATA_ENCRYPTION_KEY = load_data_encryption_key()
DATA_CIPHER = Fernet(DATA_ENCRYPTION_KEY.encode("ascii"))
EMAIL_INDEX_KEY = hmac.new(
    DATA_ENCRYPTION_KEY.encode("ascii"),
    b"ATOM email lookup index v1",
    hashlib.sha256,
).digest()
ENCRYPTED_PREFIX = "fernet:v1:"
SENSITIVE_COLUMNS = {
    "users": ("name", "email", "pending_email"),
    "requests": ("project_name", "site_type", "objective", "description", "features",
                 "visual_references", "deadline", "additional_info"),
    "projects": ("name", "description", "observations"),
    "contact_messages": ("name", "email", "subject", "message"),
    "security_events": ("email",),
}
SESSION_COOKIE_NAME = "__Host-atom_session" if IS_PRODUCTION else "atom_session"
DEFAULT_SETTINGS = {
    "language": "pt-BR",
    "country": "BR",
    "region": "",
    "date_format": "DD/MM/YYYY",
    "time_format": "24h",
    "notifications": {
        "project_updates": True,
        "product_news": False,
        "security_alerts": True,
    },
    "accessibility": {
        "text_scale": "normal",
        "high_contrast": False,
        "reduce_motion": False,
    },
}
app = Flask(__name__)
app.config.update(
    SECRET_KEY=SESSION_SECRET,
    SESSION_COOKIE_NAME=SESSION_COOKIE_NAME,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=IS_PRODUCTION,
    SESSION_COOKIE_SAMESITE="Lax",
    MAX_CONTENT_LENGTH=32 * 1024,
)
if IS_PRODUCTION:
    configured_hosts = {
        host.strip().lower()
        for host in os.getenv("TRUSTED_HOSTS", "").split(",")
        if host.strip()
    }
    app_host = urlsplit(os.getenv("APP_URL", "")).hostname
    if app_host:
        configured_hosts.add(app_host.lower())
    if not configured_hosts:
        raise RuntimeError("Configure TRUSTED_HOSTS with the production host names.")
    app.config["TRUSTED_HOSTS"] = sorted(configured_hosts)
def db():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA secure_delete = ON")
    con.execute("PRAGMA busy_timeout = 10000")
    return con
def init_db():
    con = db()
    con.executescript("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        email TEXT NOT NULL,
        email_lookup TEXT,
        pending_email TEXT,
        pending_email_lookup TEXT,
        email_change_requested_at TEXT,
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
        created_at TEXT NOT NULL DEFAULT '',
        user_agent TEXT NOT NULL DEFAULT '',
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
    CREATE TABLE IF NOT EXISTS app_metadata (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS user_settings (
        user_id INTEGER PRIMARY KEY,
        preferences_json TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
    );
    """)
    user_columns = {row["name"] for row in con.execute("PRAGMA table_info(users)")}
    if "email_lookup" not in user_columns:
        con.execute("ALTER TABLE users ADD COLUMN email_lookup TEXT")
    for column in ("pending_email", "pending_email_lookup", "email_change_requested_at"):
        if column not in user_columns:
            con.execute(f"ALTER TABLE users ADD COLUMN {column} TEXT")
    session_columns = {row["name"] for row in con.execute("PRAGMA table_info(sessions)")}
    if "created_at" not in session_columns:
        con.execute("ALTER TABLE sessions ADD COLUMN created_at TEXT NOT NULL DEFAULT ''")
    if "user_agent" not in session_columns:
        con.execute("ALTER TABLE sessions ADD COLUMN user_agent TEXT NOT NULL DEFAULT ''")
    con.executescript("""
    CREATE UNIQUE INDEX IF NOT EXISTS idx_users_pending_email_lookup
        ON users(pending_email_lookup) WHERE pending_email_lookup IS NOT NULL;
    CREATE INDEX IF NOT EXISTS idx_sessions_user_id ON sessions(user_id);
    CREATE INDEX IF NOT EXISTS idx_activities_user_created
        ON activities(user_id, created_at DESC);
    """)
    con.executescript("""
    CREATE TRIGGER IF NOT EXISTS security_events_no_update
    BEFORE UPDATE ON security_events
    BEGIN
        SELECT RAISE(ABORT, 'security events are append-only');
    END;
    CREATE TRIGGER IF NOT EXISTS security_events_no_recent_delete
    BEFORE DELETE ON security_events
    WHEN julianday(OLD.created_at) >= julianday('now', '-90 days')
    BEGIN
        SELECT RAISE(ABORT, 'recent security events cannot be deleted');
    END;
    """)
    try:
        migrate_sensitive_data(con)
        con.commit()
    except Exception:
        con.close()
        raise
    con.close()
def encrypt_sensitive_value(value):
    if value is None:
        return None
    value = str(value)
    if value.startswith(ENCRYPTED_PREFIX):
        decrypt_sensitive_value(value)
        return value
    encrypted = DATA_CIPHER.encrypt(value.encode("utf-8")).decode("ascii")
    return ENCRYPTED_PREFIX + encrypted
def decrypt_sensitive_value(value):
    if value is None or not str(value).startswith(ENCRYPTED_PREFIX):
        return value
    try:
        encrypted = str(value)[len(ENCRYPTED_PREFIX):].encode("ascii")
        return DATA_CIPHER.decrypt(encrypted).decode("utf-8")
    except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError) as error:
        raise RuntimeError("Sensitive data could not be decrypted; verify DATA_ENCRYPTION_KEY.") from error
def migrate_sensitive_data(con):
    con.execute("BEGIN IMMEDIATE")
    key_check = con.execute(
        "SELECT value FROM app_metadata WHERE key='data_encryption_key_check'"
    ).fetchone()
    if key_check:
        if decrypt_sensitive_value(key_check["value"]) != "ATOM data encryption key check v1":
            raise RuntimeError("DATA_ENCRYPTION_KEY does not match the key used by this database.")
        user_rows = con.execute(
            "SELECT rowid AS record_rowid, email, email_lookup FROM users"
        ).fetchall()
        for row in user_rows:
            email = decrypt_sensitive_value(row["email"]).strip().lower()
            lookup = email_lookup(email)
            if row["email_lookup"] and not hmac.compare_digest(row["email_lookup"], lookup):
                raise RuntimeError("Email index does not match the configured encryption key.")
            con.execute(
                "UPDATE users SET email_lookup=?,email=? WHERE rowid=?",
                (lookup, encrypt_sensitive_value(email), row["record_rowid"]),
            )
        con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_lookup ON users(email_lookup)")
        for table, columns in SENSITIVE_COLUMNS.items():
            for column in columns:
                rows = con.execute(f"SELECT rowid AS record_rowid, {column} FROM {table}").fetchall()
                for row in rows:
                    value = row[column]
                    if value is not None and not str(value).startswith(ENCRYPTED_PREFIX):
                        con.execute(
                            f"UPDATE {table} SET {column}=? WHERE rowid=?",
                            (encrypt_sensitive_value(value), row["record_rowid"]),
                        )
        return

    user_rows = con.execute("SELECT rowid AS record_rowid, email, email_lookup FROM users").fetchall()
    for row in user_rows:
        email = decrypt_sensitive_value(row["email"]).strip().lower()
        lookup = email_lookup(email)
        if row["email_lookup"] and not hmac.compare_digest(row["email_lookup"], lookup):
            raise RuntimeError("Email index does not match the configured encryption key.")
        con.execute(
            "UPDATE users SET email_lookup=?,email=? WHERE rowid=?",
            (lookup, encrypt_sensitive_value(email), row["record_rowid"]),
        )

    for table, columns in SENSITIVE_COLUMNS.items():
        for column in columns:
            rows = con.execute(f"SELECT rowid AS record_rowid, {column} FROM {table}").fetchall()
            for row in rows:
                value = row[column]
                if value is not None and not str(value).startswith(ENCRYPTED_PREFIX):
                    con.execute(
                        f"UPDATE {table} SET {column}=? WHERE rowid=?",
                        (encrypt_sensitive_value(value), row["record_rowid"]),
                    )
    con.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_lookup ON users(email_lookup)")
    check = encrypt_sensitive_value("ATOM data encryption key check v1")
    con.execute(
        "INSERT INTO app_metadata(key,value) VALUES('data_encryption_key_check',?)",
        (check,),
    )

def utc_now():
    return datetime.now(timezone.utc).isoformat()
def clean(value, limit=2000):
    if value is None:
        return ""
    return str(value).strip()[:limit]
def validated_settings(payload):
    if not isinstance(payload, dict):
        return None
    settings = json.loads(json.dumps(DEFAULT_SETTINGS))
    if "language" in payload:
        if payload["language"] != "pt-BR":
            return None
        settings["language"] = payload["language"]
    if "country" in payload:
        if payload["country"] not in ("BR", "PT", "US", "OTHER"):
            return None
        settings["country"] = payload["country"]
    if "region" in payload:
        if not isinstance(payload["region"], str) or len(payload["region"]) > 80:
            return None
        settings["region"] = clean(payload["region"], 80)
    if "date_format" in payload:
        if payload["date_format"] not in ("DD/MM/YYYY", "MM/DD/YYYY", "YYYY-MM-DD"):
            return None
        settings["date_format"] = payload["date_format"]
    if "time_format" in payload:
        if payload["time_format"] not in ("24h", "12h"):
            return None
        settings["time_format"] = payload["time_format"]
    for section, allowed in (
        ("notifications", ("project_updates", "product_news", "security_alerts")),
        ("accessibility", ("text_scale", "high_contrast", "reduce_motion")),
    ):
        value = payload.get(section, {})
        if not isinstance(value, dict):
            return None
        for key in value:
            if key not in allowed:
                return None
        for key in allowed:
            if key in value:
                candidate = value[key]
                if key == "text_scale":
                    if candidate not in ("normal", "large", "larger"):
                        return None
                elif type(candidate) is not bool:
                    return None
                settings[section][key] = candidate
    settings["notifications"]["security_alerts"] = True
    return settings

def decrypt_row_values(rows, columns):
    result = []
    for row in rows:
        item = dict(row)
        for column in columns:
            if column in item:
                item[column] = decrypt_sensitive_value(item[column])
        result.append(item)
    return result
def hash_token(token):
    return hashlib.sha256(token.encode()).hexdigest()
def email_lookup(email):
    normalized_email = str(email).strip().lower().encode("utf-8")
    return hmac.new(EMAIL_INDEX_KEY, normalized_email, hashlib.sha256).hexdigest()

init_db()

def request_data():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else request.form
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
    ip_hash = (
        hmac.new(SESSION_SECRET.encode(), remote_addr.encode(), hashlib.sha256).hexdigest()
        if remote_addr else ""
    )
    con = db()
    con.execute(
        "INSERT INTO security_events(event_type,email,ip_hash,created_at) VALUES(?,?,?,?)",
        (event_type, encrypt_sensitive_value(clean(email, 254).lower()), ip_hash, utc_now()),
    )
    con.execute("DELETE FROM security_events WHERE created_at<?",
                ((datetime.now(timezone.utc) - timedelta(days=90)).isoformat(),))
    con.commit()
    con.close()
def session_from_request():
    token = request.cookies.get(SESSION_COOKIE_NAME)
    if not token:
        return None
    con = db()
    row = con.execute("""
        SELECT s.*, u.name, u.email, u.role, u.email_verified
        FROM sessions s JOIN users u ON u.id = s.user_id
        WHERE s.id IN (?, ?) AND s.expires_at > ?
    """, (hash_token(token), token, utc_now())).fetchone()
    con.close()
    if not row:
        return None
    session = dict(row)
    session["name"] = decrypt_sensitive_value(session["name"])
    session["email"] = decrypt_sensitive_value(session["email"])
    return session
def require_user():
    return session_from_request()
def is_admin_session(session):
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    return bool(session and admin_email and session["role"] == "admin"
                and session["email_verified"] and session["email"].lower() == admin_email)
def require_admin():
    session = require_user()
    return session if is_admin_session(session) else None
def csrf_check(session=None):
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return True
    if session is None:
        session = session_from_request()
    if not session:
        return False
    return hmac.compare_digest(
        clean(request.headers.get("X-CSRF-Token")),
        session["csrf_token"],
    )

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
    if request.path.startswith("/api/") or request.path in (
        "/admin.html", "/dashboard.html", "/settings.html"
    ):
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

@app.route("/settings.html")
def settings_page():
    return send_from_directory(STATIC_ROOT, "settings.html")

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
    if clean(data.get("website"), 200):
        log_security_event("bot_trap_triggered")
        return jsonify(error="Não foi possível concluir o cadastro."), 400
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
        con.execute("BEGIN IMMEDIATE")
        conflicting_email = con.execute(
            "SELECT 1 FROM users WHERE email_lookup=? OR pending_email_lookup=?",
            (email_lookup(email), email_lookup(email)),
        ).fetchone()
        if conflicting_email:
            con.rollback()
            con.close()
            return jsonify(error="Este e-mail já está cadastrado"), 409
        cur = con.execute(
            "INSERT INTO users(name,email,email_lookup,password_hash,role,email_verified,created_at,updated_at) "
            "VALUES(?,?,?,?,?,0,?,?)",
            (encrypt_sensitive_value(name), encrypt_sensitive_value(email), email_lookup(email),
             password_hash, role, utc_now(), utc_now()),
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
    con.execute(
        "INSERT INTO sessions(id,user_id,csrf_token,expires_at,created_at,user_agent) "
        "VALUES(?,?,?,?,?,?)",
        (hash_token(token), user_id, csrf, expires.isoformat(), utc_now(),
         clean(request.headers.get("User-Agent"), 500)),
    )
    con.execute("INSERT INTO activities(user_id,action,details,created_at) VALUES(?,?,?,?)",
                (user_id, "login", "Sessão iniciada", utc_now()))
    con.commit()
    con.close()
    response = make_response(jsonify(success=True, role=user["role"], csrf=csrf))
    response.set_cookie(
        SESSION_COOKIE_NAME,
        token,
        httponly=True,
        secure=IS_PRODUCTION,
        samesite="Lax",
        path="/",
        max_age=int((expires - datetime.now(timezone.utc)).total_seconds()),
    )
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
    user = con.execute("SELECT * FROM users WHERE email_lookup=?", (email_lookup(email),)).fetchone()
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
    user = dict(user)
    user["email"] = decrypt_sensitive_value(user["email"])
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    if admin_email:
        desired_role = "admin" if email == admin_email else "client"
        if user["role"] != desired_role:
            con.execute("UPDATE users SET role=?,updated_at=? WHERE id=?",
                        (desired_role, utc_now(), user["id"]))
            con.commit()
            user = dict(con.execute("SELECT * FROM users WHERE id=?", (user["id"],)).fetchone())
            user["email"] = decrypt_sensitive_value(user["email"])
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
    challenge = dict(challenge)
    challenge["email"] = decrypt_sensitive_value(challenge["email"])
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
    session = require_user()
    if not session:
        return jsonify(error="Não autenticado"), 401
    if not csrf_check(session):
        return jsonify(error="Falha de validação CSRF"), 403
    token = request.cookies.get(SESSION_COOKIE_NAME)
    con = db()
    con.execute("DELETE FROM sessions WHERE id IN (?,?)", (hash_token(token), token))
    con.commit()
    con.close()
    response = make_response(jsonify(success=True))
    response.delete_cookie(
        SESSION_COOKIE_NAME,
        path="/",
        secure=IS_PRODUCTION,
        httponly=True,
        samesite="Lax",
    )
    return response

@app.route("/api/auth/verify/<token>")
def verify_email(token):
    con = db()
    row = con.execute("SELECT * FROM email_tokens WHERE token IN (?,?) AND purpose='verify' AND expires_at > ?",
                      (hash_token(token), token, utc_now())).fetchone()
    if not row:
        con.close()
        return "Link inválido ou expirado.", 400
    user_row = con.execute("SELECT email FROM users WHERE id=?", (row["user_id"],)).fetchone()
    user_email = decrypt_sensitive_value(user_row["email"])
    admin_email = os.getenv("ADMIN_EMAIL", "").strip().lower()
    if admin_email and user_email.lower() == admin_email:
        con.execute("UPDATE users SET email_verified=1,role='admin',updated_at=? WHERE id=?",
                    (utc_now(), row["user_id"]))
    else:
        con.execute("UPDATE users SET email_verified=1,updated_at=? WHERE id=?",
                    (utc_now(), row["user_id"]))
    con.execute("DELETE FROM email_tokens WHERE token=?", (row["token"],))
    con.commit()
    con.close()
    log_security_event("email_verified", user_email)
    return "E-mail confirmado com sucesso.", 200

@app.route("/api/auth/resend-verification", methods=["POST"])
def resend_verification():
    data = request_data()
    email = clean(data.get("email"), 254).lower()
    resend_key = rate_limit_key("resend-verification")
    if rate_limit_blocked(resend_key, max_attempts=10):
        return jsonify(error="Muitas tentativas. Aguarde antes de tentar novamente."), 429
    record_rate_limit_attempt(resend_key, max_attempts=10)
    con = db()
    user = con.execute(
        "SELECT id,email,email_verified FROM users WHERE email_lookup=?", (email_lookup(email),)
    ).fetchone()
    if not user:
        con.close()
        return jsonify(success=True)
    if user["email_verified"]:
        con.close()
        return jsonify(success=True)
    account_email = decrypt_sensitive_value(user["email"])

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
        account_email,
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
    user = con.execute("SELECT * FROM users WHERE email_lookup=?", (email_lookup(email),)).fetchone()
    if user:
        account_email = decrypt_sensitive_value(user["email"])
        token = secrets.token_urlsafe(32)
        token_hash = hash_token(token)
        con.execute("INSERT INTO email_tokens(token,user_id,purpose,expires_at) VALUES(?,?,?,?)",
                    (token_hash, user["id"], "reset", (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()))
        con.commit()
        send_mail(account_email, "Recuperação de senha ATOM",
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
    requests = decrypt_row_values(
        con.execute("SELECT * FROM requests WHERE user_id=? ORDER BY created_at DESC", (session["user_id"],)),
        SENSITIVE_COLUMNS["requests"],
    )
    projects = decrypt_row_values(
        con.execute("SELECT * FROM projects WHERE user_id=? ORDER BY created_at DESC", (session["user_id"],)),
        SENSITIVE_COLUMNS["projects"],
    )
    activities = [dict(a) for a in con.execute(
        "SELECT * FROM activities WHERE user_id=? ORDER BY created_at DESC LIMIT 20", (session["user_id"],))]
    con.close()
    return jsonify(user={"id": session["user_id"], "name": session["name"], "email": session["email"],
                         "role": session["role"], "email_verified": session["email_verified"]},
                  requests=requests, projects=projects, activities=activities)

@app.route("/api/profile", methods=["PUT"])
def profile():
    session = require_user()
    if not session:
        return jsonify(error="Não autenticado"), 401
    if not csrf_check(session):
        return jsonify(error="Falha de validação CSRF"), 403
    data = request_data()
    name = clean(data.get("name"), 120)
    if len(name) < 2:
        return jsonify(error="Nome inválido"), 400
    con = db()
    con.execute("UPDATE users SET name=?,updated_at=? WHERE id=?",
                (encrypt_sensitive_value(name), utc_now(), session["user_id"]))
    con.commit()
    con.close()
    return jsonify(success=True)

def verify_account_password(session, password):
    if not isinstance(password, str) or not password or len(password.encode("utf-8")) > 72:
        return False, False
    attempt_key = rate_limit_key(f"account-reauth:{session['user_id']}")
    if rate_limit_blocked(attempt_key):
        return False, True
    con = db()
    user = con.execute(
        "SELECT password_hash FROM users WHERE id=?", (session["user_id"],)
    ).fetchone()
    con.close()
    if not user or not bcrypt.checkpw(password.encode(), user["password_hash"].encode()):
        record_rate_limit_attempt(attempt_key)
        log_security_event("account_reauthentication_failed", session["email"])
        return False, False
    clear_rate_limit(attempt_key)
    return True, False

@app.route("/api/settings", methods=["GET", "PUT"])
def account_settings():
    session = require_user()
    if not session:
        return jsonify(error="Não autenticado"), 401
    if request.method == "GET":
        con = db()
        row = con.execute(
            "SELECT preferences_json FROM user_settings WHERE user_id=?",
            (session["user_id"],),
        ).fetchone()
        con.close()
        if row:
            try:
                preferences = validated_settings(json.loads(row["preferences_json"]))
            except (TypeError, ValueError):
                app.logger.exception("Stored settings are invalid for user %s", session["user_id"])
                return jsonify(error="Não foi possível carregar suas configurações."), 500
            if preferences is None:
                app.logger.error("Stored settings failed validation for user %s", session["user_id"])
                return jsonify(error="Não foi possível carregar suas configurações."), 500
        else:
            preferences = json.loads(json.dumps(DEFAULT_SETTINGS))
        return jsonify(
            user={
                "id": session["user_id"],
                "name": session["name"],
                "email": session["email"],
                "role": session["role"],
                "email_verified": bool(session["email_verified"]),
            },
            preferences=preferences,
        )

    if not csrf_check(session):
        return jsonify(error="Falha de validação CSRF"), 403
    preferences = validated_settings(request_data())
    if preferences is None:
        return jsonify(error="Uma ou mais preferências são inválidas."), 400
    con = db()
    con.execute(
        "INSERT OR REPLACE INTO user_settings(user_id,preferences_json,updated_at) VALUES(?,?,?)",
        (session["user_id"], json.dumps(preferences, ensure_ascii=False), utc_now()),
    )
    con.commit()
    con.close()
    return jsonify(success=True, preferences=preferences)

@app.route("/api/account/sessions", methods=["GET", "DELETE"])
def account_sessions():
    session = require_user()
    if not session:
        return jsonify(error="Não autenticado"), 401
    token = request.cookies.get(SESSION_COOKIE_NAME, "")
    current_session_id = hash_token(token)
    if request.method == "GET":
        con = db()
        rows = con.execute(
            "SELECT id,created_at,expires_at,user_agent FROM sessions "
            "WHERE user_id=? AND expires_at>? ORDER BY created_at DESC",
            (session["user_id"], utc_now()),
        ).fetchall()
        con.close()
        return jsonify(sessions=[
            {
                "current": hmac.compare_digest(row["id"], current_session_id),
                "created_at": row["created_at"] or None,
                "expires_at": row["expires_at"],
                "device": row["user_agent"] or "Dispositivo não identificado",
            }
            for row in rows
        ])
    if not csrf_check(session):
        return jsonify(error="Falha de validação CSRF"), 403
    con = db()
    result = con.execute(
        "DELETE FROM sessions WHERE user_id=? AND id<>?",
        (session["user_id"], current_session_id),
    )
    revoked = result.rowcount
    con.execute(
        "INSERT INTO activities(user_id,action,details,created_at) VALUES(?,?,?,?)",
        (session["user_id"], "other_sessions_revoked",
         f"Sessões encerradas: {revoked}", utc_now()),
    )
    con.commit()
    con.close()
    log_security_event("other_sessions_revoked", session["email"])
    return jsonify(success=True, revoked=revoked)

@app.route("/api/account/activity")
def account_activity():
    session = require_user()
    if not session:
        return jsonify(error="Não autenticado"), 401
    con = db()
    rows = con.execute(
        "SELECT action,details,created_at FROM activities "
        "WHERE user_id=? ORDER BY created_at DESC LIMIT 50",
        (session["user_id"],),
    ).fetchall()
    con.close()
    return jsonify(activities=[dict(row) for row in rows])

@app.route("/api/account/export")
def export_account_data():
    session = require_user()
    if not session:
        return jsonify(error="Não autenticado"), 401
    con = db()
    user = con.execute(
        "SELECT id,name,email,pending_email,email_change_requested_at,role,email_verified,"
        "created_at,updated_at "
        "FROM users WHERE id=?", (session["user_id"],),
    ).fetchone()
    requests_data = decrypt_row_values(
        con.execute(
            "SELECT * FROM requests WHERE user_id=? ORDER BY created_at DESC",
            (session["user_id"],),
        ),
        SENSITIVE_COLUMNS["requests"],
    )
    projects_data = decrypt_row_values(
        con.execute(
            "SELECT * FROM projects WHERE user_id=? ORDER BY created_at DESC",
            (session["user_id"],),
        ),
        SENSITIVE_COLUMNS["projects"],
    )
    activities = [dict(row) for row in con.execute(
        "SELECT action,details,created_at FROM activities "
        "WHERE user_id=? ORDER BY created_at DESC",
        (session["user_id"],),
    )]
    sessions = [dict(row) for row in con.execute(
        "SELECT created_at,expires_at,user_agent FROM sessions "
        "WHERE user_id=? AND expires_at>? ORDER BY created_at DESC",
        (session["user_id"], utc_now()),
    )]
    settings_row = con.execute(
        "SELECT preferences_json FROM user_settings WHERE user_id=?",
        (session["user_id"],),
    ).fetchone()
    con.close()
    if not user:
        return jsonify(error="Conta não encontrada"), 404
    try:
        preferences = (
            validated_settings(json.loads(settings_row["preferences_json"]))
            if settings_row else json.loads(json.dumps(DEFAULT_SETTINGS))
        )
    except (TypeError, ValueError):
        app.logger.exception("Stored settings are invalid during export for user %s",
                             session["user_id"])
        return jsonify(error="Não foi possível exportar suas configurações."), 500
    if preferences is None:
        app.logger.error("Stored settings failed validation during export for user %s",
                         session["user_id"])
        return jsonify(error="Não foi possível exportar suas configurações."), 500
    user_data = dict(user)
    for column in SENSITIVE_COLUMNS["users"]:
        if column in user_data:
            user_data[column] = decrypt_sensitive_value(user_data[column])
    response = jsonify(
        exported_at=utc_now(),
        user=user_data,
        preferences=preferences,
        requests=requests_data,
        projects=projects_data,
        sessions=sessions,
        activity=activities,
    )
    response.headers["Content-Disposition"] = 'attachment; filename="atom-dados.json"'
    return response

@app.route("/api/account/password", methods=["PUT"])
def change_account_password():
    session = require_user()
    if not session:
        return jsonify(error="Não autenticado"), 401
    if not csrf_check(session):
        return jsonify(error="Falha de validação CSRF"), 403
    data = request_data()
    current_password = data.get("current_password")
    new_password = data.get("new_password")
    if not isinstance(new_password, str) or len(new_password) < 12:
        return jsonify(error="A nova senha deve ter pelo menos 12 caracteres."), 400
    if len(new_password.encode("utf-8")) > 72:
        return jsonify(error="A nova senha deve ter no máximo 72 bytes."), 400
    valid, blocked = verify_account_password(session, current_password)
    if blocked:
        return jsonify(error="Muitas tentativas. Aguarde 15 minutos."), 429
    if not valid:
        return jsonify(error="A senha atual não confere."), 401
    password_hash = bcrypt.hashpw(new_password.encode(), bcrypt.gensalt()).decode()
    token = request.cookies.get(SESSION_COOKIE_NAME, "")
    con = db()
    con.execute("BEGIN IMMEDIATE")
    con.execute(
        "UPDATE users SET password_hash=?,updated_at=? WHERE id=?",
        (password_hash, utc_now(), session["user_id"]),
    )
    con.execute(
        "DELETE FROM sessions WHERE user_id=? AND id<>?",
        (session["user_id"], hash_token(token)),
    )
    con.execute("DELETE FROM admin_login_challenges WHERE user_id=?", (session["user_id"],))
    con.execute(
        "INSERT INTO activities(user_id,action,details,created_at) VALUES(?,?,?,?)",
        (session["user_id"], "password_changed", "Senha alterada", utc_now()),
    )
    con.commit()
    con.close()
    log_security_event("password_changed", session["email"])
    return jsonify(success=True)

@app.route("/api/account/email-change", methods=["POST"])
def request_email_change():
    session = require_user()
    if not session:
        return jsonify(error="Não autenticado"), 401
    if not csrf_check(session):
        return jsonify(error="Falha de validação CSRF"), 403
    if session["role"] == "admin":
        return jsonify(error="O e-mail administrativo deve ser alterado na configuração do servidor."), 403
    data = request_data()
    new_email = clean(data.get("email"), 254).lower()
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", new_email):
        return jsonify(error="Informe um e-mail válido."), 400
    valid, blocked = verify_account_password(session, data.get("current_password"))
    if blocked:
        return jsonify(error="Muitas tentativas. Aguarde 15 minutos."), 429
    if not valid:
        return jsonify(error="A senha atual não confere."), 401
    new_lookup = email_lookup(new_email)
    token = secrets.token_urlsafe(32)
    token_hash = hash_token(token)
    con = db()
    con.execute("BEGIN IMMEDIATE")
    conflict = con.execute(
        "SELECT 1 FROM users WHERE id<>? AND (email_lookup=? OR pending_email_lookup=?)",
        (session["user_id"], new_lookup, new_lookup),
    ).fetchone()
    if conflict:
        con.rollback()
        con.close()
        return jsonify(error="Este e-mail já está associado a uma conta."), 409
    con.execute(
        "DELETE FROM email_tokens WHERE user_id=? AND purpose='change_email'",
        (session["user_id"],),
    )
    con.execute(
        "UPDATE users SET pending_email=?,pending_email_lookup=?,email_change_requested_at=? "
        "WHERE id=?",
        (encrypt_sensitive_value(new_email), new_lookup, utc_now(), session["user_id"]),
    )
    con.execute(
        "INSERT INTO email_tokens(token,user_id,purpose,expires_at) VALUES(?,?,?,?)",
        (token_hash, session["user_id"], "change_email",
         (datetime.now(timezone.utc) + timedelta(hours=1)).isoformat()),
    )
    con.commit()
    con.close()
    confirmation_url = (
        f"{os.getenv('APP_URL', 'http://localhost:5000').rstrip('/')}"
        f"/settings.html?email-change={token}"
    )
    sent = send_mail(
        new_email,
        "Confirme a alteração do seu e-mail ATOM",
        f"Para confirmar a alteração do e-mail da sua conta, abra:\n{confirmation_url}\n"
        "O link expira em uma hora. Se você não solicitou a alteração, ignore esta mensagem.",
    )
    if not sent:
        con = db()
        con.execute(
            "DELETE FROM email_tokens WHERE token=? AND purpose='change_email'",
            (token_hash,),
        )
        con.execute(
            "UPDATE users SET pending_email=NULL,pending_email_lookup=NULL,"
            "email_change_requested_at=NULL WHERE id=? AND pending_email_lookup=?",
            (session["user_id"], new_lookup),
        )
        con.commit()
        con.close()
        log_security_event("email_change_delivery_failed", session["email"])
        return jsonify(error="Não foi possível enviar a confirmação. Tente novamente."), 503
    log_security_event("email_change_requested", session["email"])
    return jsonify(success=True, confirmation_sent=True)

@app.route("/api/account/email-change/confirm", methods=["POST"])
def confirm_email_change():
    session = require_user()
    if not session:
        return jsonify(error="Não autenticado"), 401
    if not csrf_check(session):
        return jsonify(error="Falha de validação CSRF"), 403
    data = request_data()
    token = clean(data.get("token"), 128)
    if not token:
        return jsonify(error="Link inválido ou expirado."), 400
    con = db()
    con.execute("BEGIN IMMEDIATE")
    token_row = con.execute(
        "SELECT token,user_id FROM email_tokens WHERE token=? AND user_id=? "
        "AND purpose='change_email' AND expires_at>?",
        (hash_token(token), session["user_id"], utc_now()),
    ).fetchone()
    user = con.execute(
        "SELECT pending_email,pending_email_lookup FROM users WHERE id=?",
        (session["user_id"],),
    ).fetchone()
    if not token_row or not user or not user["pending_email"]:
        con.rollback()
        con.close()
        return jsonify(error="Link inválido ou expirado."), 400
    pending_email = decrypt_sensitive_value(user["pending_email"])
    pending_lookup = email_lookup(pending_email)
    if not hmac.compare_digest(user["pending_email_lookup"] or "", pending_lookup):
        con.rollback()
        con.close()
        app.logger.error("Pending email index mismatch for user %s", session["user_id"])
        return jsonify(error="Não foi possível confirmar este e-mail."), 500
    conflict = con.execute(
        "SELECT 1 FROM users WHERE id<>? AND email_lookup=?",
        (session["user_id"], pending_lookup),
    ).fetchone()
    if conflict:
        con.rollback()
        con.close()
        return jsonify(error="Este e-mail já está associado a outra conta."), 409
    con.execute(
        "UPDATE users SET email=?,email_lookup=?,pending_email=NULL,pending_email_lookup=NULL,"
        "email_change_requested_at=NULL,email_verified=1,updated_at=? WHERE id=?",
        (encrypt_sensitive_value(pending_email), pending_lookup, utc_now(), session["user_id"]),
    )
    con.execute(
        "DELETE FROM email_tokens WHERE user_id=? AND purpose='change_email'",
        (session["user_id"],),
    )
    con.execute(
        "DELETE FROM sessions WHERE user_id=? AND id<>?",
        (session["user_id"], hash_token(request.cookies.get(SESSION_COOKIE_NAME, ""))),
    )
    con.execute(
        "INSERT INTO activities(user_id,action,details,created_at) VALUES(?,?,?,?)",
        (session["user_id"], "email_changed", "E-mail confirmado e atualizado", utc_now()),
    )
    con.commit()
    con.close()
    log_security_event("email_changed", pending_email)
    return jsonify(success=True, email=pending_email)

@app.route("/api/account", methods=["DELETE"])
def delete_account():
    session = require_user()
    if not session:
        return jsonify(error="Não autenticado"), 401
    if not csrf_check(session):
        return jsonify(error="Falha de validação CSRF"), 403
    data = request_data()
    if data.get("confirmation") != "EXCLUIR":
        return jsonify(error='Digite "EXCLUIR" para confirmar.'), 400
    valid, blocked = verify_account_password(session, data.get("current_password"))
    if blocked:
        return jsonify(error="Muitas tentativas. Aguarde 15 minutos."), 429
    if not valid:
        return jsonify(error="A senha atual não confere."), 401
    remote_addr = request.remote_addr or ""
    ip_hash = (
        hmac.new(SESSION_SECRET.encode(), remote_addr.encode(), hashlib.sha256).hexdigest()
        if remote_addr else ""
    )
    con = db()
    con.execute("BEGIN IMMEDIATE")
    con.execute(
        "INSERT INTO security_events(event_type,email,ip_hash,created_at) VALUES(?,?,?,?)",
        ("account_deleted", encrypt_sensitive_value(session["email"]), ip_hash, utc_now()),
    )
    deleted = con.execute("DELETE FROM users WHERE id=?", (session["user_id"],))
    if deleted.rowcount != 1:
        con.rollback()
        con.close()
        return jsonify(error="A conta não foi encontrada."), 404
    con.commit()
    con.close()
    response = make_response(jsonify(success=True))
    response.delete_cookie(
        SESSION_COOKIE_NAME,
        path="/",
        secure=IS_PRODUCTION,
        httponly=True,
        samesite="Lax",
    )
    return response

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
    """, (request_id, session["user_id"], encrypt_sensitive_value(clean(data["project_name"], 160)),
          encrypt_sensitive_value(clean(data["site_type"], 80)),
          encrypt_sensitive_value(clean(data["objective"], 500)),
          encrypt_sensitive_value(clean(data["description"], 4000)),
          encrypt_sensitive_value(clean(data.get("features"), 2000)),
          encrypt_sensitive_value(clean(data.get("visual_references") or data.get("references"), 2000)),
          encrypt_sensitive_value(clean(data.get("deadline"), 100)),
          encrypt_sensitive_value(clean(data.get("additional_info"), 4000)),
          "Recebida", utc_now(), utc_now()))
    con.execute("INSERT INTO activities(user_id,action,details,created_at) VALUES(?,?,?,?)",
                (session["user_id"], "request_created", f"Solicitação {request_id}", utc_now()))
    con.commit()
    con.close()
    return jsonify(success=True, id=request_id)

@app.route("/api/contact", methods=["POST"])
def contact():
    data = request_data()
    if clean(data.get("website"), 200):
        log_security_event("bot_trap_triggered")
        return jsonify(error="Não foi possível enviar a mensagem."), 400
    contact_key = rate_limit_key("contact")
    if rate_limit_blocked(contact_key, max_attempts=5, window_seconds=3600):
        return jsonify(error="Muitas tentativas. Tente novamente mais tarde."), 429
    record_rate_limit_attempt(contact_key, max_attempts=5, window_seconds=3600)
    name, email = clean(data.get("name"), 120), clean(data.get("email"), 254)
    subject, message = clean(data.get("subject"), 180), clean(data.get("message"), 5000)
    if len(name) < 2 or "@" not in email or len(subject) < 2 or len(message) < 10:
        return jsonify(error="Preencha todos os campos corretamente"), 400
    con = db()
    con.execute("INSERT INTO contact_messages(name,email,subject,message,created_at) VALUES(?,?,?,?,?)",
                tuple(encrypt_sensitive_value(value) for value in (name, email, subject, message)) + (utc_now(),))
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
    users = decrypt_row_values(
        con.execute("SELECT id,name,email,role,email_verified,created_at FROM users ORDER BY created_at DESC"),
        SENSITIVE_COLUMNS["users"],
    )
    requests = decrypt_row_values(
        con.execute("SELECT * FROM requests ORDER BY created_at DESC"),
        SENSITIVE_COLUMNS["requests"],
    )
    projects = decrypt_row_values(
        con.execute("SELECT * FROM projects ORDER BY created_at DESC"),
        SENSITIVE_COLUMNS["projects"],
    )
    activities = [dict(r) for r in con.execute("SELECT * FROM activities ORDER BY created_at DESC LIMIT 30")]
    security_events = decrypt_row_values(
        con.execute(
            "SELECT event_type,email,ip_hash,created_at FROM security_events ORDER BY created_at DESC LIMIT 20"
        ),
        SENSITIVE_COLUMNS["security_events"],
    )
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
    if type(user_id) is not int or user_id < 1 or len(name) < 2:
        return jsonify(error="Usuário e nome são obrigatórios"), 400
    status = clean(data.get("status"), 40) or "Planejamento"
    if status not in ("Planejamento", "Em desenvolvimento", "Em revisão", "Concluído"):
        return jsonify(error="Status de projeto inválido"), 400
    request_id = clean(data.get("request_id"), 100)
    con = db()
    if not con.execute("SELECT 1 FROM users WHERE id=? AND role='client'", (user_id,)).fetchone():
        con.close()
        return jsonify(error="Cliente não encontrado"), 404
    if request_id and not con.execute(
        "SELECT 1 FROM requests WHERE id=? AND user_id=?", (request_id, user_id)
    ).fetchone():
        con.close()
        return jsonify(error="Solicitação não encontrada para este cliente"), 404
    con.execute("""INSERT INTO projects(user_id,request_id,name,description,status,observations,created_at,updated_at)
                    VALUES(?,?,?,?,?,?,?,?)""",
                (user_id, request_id or None, encrypt_sensitive_value(name),
                 encrypt_sensitive_value(clean(data.get("description"), 4000)),
                 status,
                 encrypt_sensitive_value(clean(data.get("observations"), 4000)),
                 utc_now(), utc_now()))
    con.commit()
    con.close()
    return jsonify(success=True)

if __name__ == "__main__":
    if IS_PRODUCTION:
        raise RuntimeError("Run production deployments through the configured WSGI server.")
    app.run(host="127.0.0.1", port=int(os.getenv("PORT", "5000")), debug=False)
