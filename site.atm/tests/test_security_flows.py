import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

BOOTSTRAP_DB = tempfile.TemporaryDirectory()
os.environ["ATOM_DB_PATH"] = str(Path(BOOTSTRAP_DB.name) / "bootstrap.db")
os.environ["ATOM_DATA_KEY_PATH"] = str(Path(BOOTSTRAP_DB.name) / ".encryption.key")
os.environ["FLASK_ENV"] = "development"
os.environ["APP_URL"] = "https://example.test"
os.environ["ADMIN_EMAIL"] = "admin@example.test"
os.environ["SESSION_SECRET"] = "test-only-session-secret-that-is-long-enough"

import app as atom
from backup_db import create_backup
from restore_db import restore_backup


class SecurityFlowTests(unittest.TestCase):
    def setUp(self):
        self.db_dir = tempfile.TemporaryDirectory()
        atom.DB_PATH = Path(self.db_dir.name) / "test.db"
        atom.init_db()
        atom.app.config["TESTING"] = True
        self.client = atom.app.test_client()
        self.sent_mail = []
        self.original_send_mail = atom.send_mail
        atom.send_mail = self.fake_send_mail

    def tearDown(self):
        atom.send_mail = self.original_send_mail
        self.db_dir.cleanup()

    def fake_send_mail(self, to_email, subject, body):
        self.sent_mail.append({"to": to_email, "subject": subject, "body": body})
        return True

    def create_account(self, email, password="secure-passphrase-123", name="Test User"):
        response = self.client.post("/api/auth/signup", json={
            "name": name,
            "email": email,
            "password": password,
        })
        self.assertEqual(response.status_code, 200, response.get_json())
        self.assertEqual(self.sent_mail[-1]["to"], email)
        token = re.search(r"/api/auth/verify/(\S+)", self.sent_mail[-1]["body"]).group(1)
        con = atom.db()
        stored_token = con.execute("SELECT token FROM email_tokens").fetchone()["token"]
        con.close()
        self.assertNotEqual(stored_token, token)
        self.assertEqual(stored_token, atom.hash_token(token))
        return token

    def test_account_email_verification_and_client_admin_gate(self):
        token = self.create_account("client@example.test")
        duplicate = self.client.post("/api/auth/signup", json={
            "name": "Duplicate User",
            "email": "CLIENT@example.test",
            "password": "secure-passphrase-456",
        })
        self.assertEqual(duplicate.status_code, 409)
        login_before_verification = self.client.post("/api/auth/login", json={
            "email": "client@example.test",
            "password": "secure-passphrase-123",
        })
        self.assertEqual(login_before_verification.status_code, 403)

        verified = self.client.get(f"/api/auth/verify/{token}")
        self.assertEqual(verified.status_code, 200)
        login = self.client.post("/api/auth/login", json={
            "email": "client@example.test",
            "password": "secure-passphrase-123",
        })
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.get_json()["role"], "client")
        self.assertIn("HttpOnly", login.headers["Set-Cookie"])
        session_token = re.search(r"atom_session=([^;]+)", login.headers["Set-Cookie"]).group(1)
        con = atom.db()
        stored_session = con.execute("SELECT id FROM sessions").fetchone()["id"]
        con.close()
        self.assertNotEqual(stored_session, session_token)
        self.assertEqual(stored_session, atom.hash_token(session_token))

        self.assertEqual(self.client.get("/admin.html").status_code, 302)
        self.assertEqual(self.client.get("/api/admin/overview").status_code, 403)
        csrf = self.client.get("/api/csrf").get_json()["csrf"]
        rejected_logout = self.client.post("/api/auth/logout")
        self.assertEqual(rejected_logout.status_code, 403)
        logout = self.client.post("/api/auth/logout", headers={"X-CSRF-Token": csrf})
        self.assertEqual(logout.status_code, 200)
        self.assertEqual(self.client.get("/api/me").status_code, 401)

    def test_settings_are_authenticated_persistent_and_validated(self):
        settings_page = self.client.get("/settings.html")
        self.assertEqual(settings_page.status_code, 200)
        self.assertIn(b"Configura\xc3\xa7\xc3\xb5es", settings_page.data)
        for html_file in atom.STATIC_ROOT.glob("*.html"):
            document = html_file.read_text(encoding="utf-8")
            if "<header" in document:
                self.assertIn('src="scripts/settings.js"', document, html_file.name)
        self.assertEqual(self.client.get("/api/settings").status_code, 401)
        self.assertEqual(self.client.put("/api/settings", json={}).status_code, 401)
        token = self.create_account("settings@example.test")
        self.client.get(f"/api/auth/verify/{token}")
        login = self.client.post("/api/auth/login", json={
            "email": "settings@example.test",
            "password": "secure-passphrase-123",
        })
        self.assertEqual(login.status_code, 200)
        csrf = login.get_json()["csrf"]

        rejected = self.client.put("/api/settings", json={
            "language": "not-supported",
        }, headers={"X-CSRF-Token": csrf})
        self.assertEqual(rejected.status_code, 400)
        missing_csrf = self.client.put("/api/settings", json={
            "country": "PT",
        })
        self.assertEqual(missing_csrf.status_code, 403)

        updated = self.client.put("/api/settings", json={
            "language": "pt-BR",
            "country": "PT",
            "region": "Lisboa",
            "date_format": "YYYY-MM-DD",
            "time_format": "12h",
            "notifications": {
                "project_updates": False,
                "product_news": True,
                "security_alerts": False,
            },
            "accessibility": {
                "text_scale": "larger",
                "high_contrast": True,
                "reduce_motion": True,
            },
        }, headers={"X-CSRF-Token": csrf})
        self.assertEqual(updated.status_code, 200)
        self.assertTrue(updated.get_json()["preferences"]["notifications"]["security_alerts"])
        loaded = self.client.get("/api/settings").get_json()["preferences"]
        self.assertEqual(loaded["country"], "PT")
        self.assertEqual(loaded["date_format"], "YYYY-MM-DD")
        self.assertEqual(loaded["time_format"], "12h")
        self.assertEqual(loaded["accessibility"]["text_scale"], "larger")
        self.assertTrue(loaded["notifications"]["security_alerts"])

        con = atom.db()
        stored_preferences = con.execute(
            "SELECT preferences_json FROM user_settings"
        ).fetchone()["preferences_json"]
        con.close()
        self.assertIn('"country": "PT"', stored_preferences)

    def test_account_management_email_sessions_export_password_and_deletion(self):
        token = self.create_account("account@example.test")
        self.client.get(f"/api/auth/verify/{token}")
        login = self.client.post("/api/auth/login", json={
            "email": "account@example.test",
            "password": "secure-passphrase-123",
        })
        self.assertEqual(login.status_code, 200)
        csrf = login.get_json()["csrf"]

        second_device = atom.app.test_client()
        second_login = second_device.post("/api/auth/login", json={
            "email": "account@example.test",
            "password": "secure-passphrase-123",
        })
        self.assertEqual(second_login.status_code, 200)
        self.assertEqual(len(self.client.get("/api/account/sessions").get_json()["sessions"]), 2)

        requested = self.client.post("/api/account/email-change", json={
            "email": "updated@example.test",
            "current_password": "secure-passphrase-123",
        }, headers={"X-CSRF-Token": csrf})
        self.assertEqual(requested.status_code, 200, requested.get_json())
        self.assertEqual(self.sent_mail[-1]["to"], "updated@example.test")
        conflicting_signup = atom.app.test_client().post("/api/auth/signup", json={
            "name": "Conflicting Account",
            "email": "updated@example.test",
            "password": "secure-passphrase-456",
        })
        self.assertEqual(conflicting_signup.status_code, 409)
        email_token = re.search(
            r"email-change=(\S+)", self.sent_mail[-1]["body"]
        ).group(1)
        confirmed = self.client.post("/api/account/email-change/confirm", json={
            "token": email_token,
        }, headers={"X-CSRF-Token": csrf})
        self.assertEqual(confirmed.status_code, 200, confirmed.get_json())
        self.assertEqual(self.client.get("/api/me").get_json()["user"]["email"],
                         "updated@example.test")
        self.assertEqual(second_device.get("/api/me").status_code, 401)

        export = self.client.get("/api/account/export")
        self.assertEqual(export.status_code, 200)
        self.assertEqual(export.headers["Content-Disposition"],
                         'attachment; filename="atom-dados.json"')
        self.assertNotIn("password_hash", export.get_json()["user"])

        changed_password = self.client.put("/api/account/password", json={
            "current_password": "secure-passphrase-123",
            "new_password": "new-secure-passphrase-789",
        }, headers={"X-CSRF-Token": csrf})
        self.assertEqual(changed_password.status_code, 200, changed_password.get_json())
        self.assertEqual(len(self.client.get("/api/account/sessions").get_json()["sessions"]), 1)
        old_login = atom.app.test_client().post("/api/auth/login", json={
            "email": "updated@example.test",
            "password": "secure-passphrase-123",
        })
        self.assertEqual(old_login.status_code, 401)

        rejected_delete = self.client.delete("/api/account", json={
            "confirmation": "delete",
            "current_password": "new-secure-passphrase-789",
        }, headers={"X-CSRF-Token": csrf})
        self.assertEqual(rejected_delete.status_code, 400)
        deleted = self.client.delete("/api/account", json={
            "confirmation": "EXCLUIR",
            "current_password": "new-secure-passphrase-789",
        }, headers={"X-CSRF-Token": csrf})
        self.assertEqual(deleted.status_code, 200, deleted.get_json())
        self.assertEqual(self.client.get("/api/me").status_code, 401)
        con = atom.db()
        self.assertEqual(con.execute("SELECT COUNT(*) FROM users").fetchone()[0], 0)
        self.assertEqual(
            con.execute(
                "SELECT COUNT(*) FROM security_events WHERE event_type='account_deleted'"
            ).fetchone()[0],
            1,
        )
        con.close()

    def test_non_object_json_returns_client_errors(self):
        signup = self.client.post("/api/auth/signup", json=["not", "an", "object"])
        self.assertEqual(signup.status_code, 400)
        login = self.client.post("/api/auth/login", json=["not", "an", "object"])
        self.assertEqual(login.status_code, 401)

    def test_sensitive_data_is_encrypted_and_scoped_to_its_owner(self):
        verification_token = self.create_account("owner@example.test", name="Private Name")
        self.client.get(f"/api/auth/verify/{verification_token}")
        owner_login = self.client.post("/api/auth/login", json={
            "email": "owner@example.test",
            "password": "secure-passphrase-123",
        })
        self.assertEqual(owner_login.status_code, 200)
        csrf = owner_login.get_json()["csrf"]
        create_request = self.client.post("/api/requests", headers={"X-CSRF-Token": csrf}, json={
            "project_name": "Private project",
            "site_type": "E-commerce",
            "objective": "Sell products",
            "description": "Sensitive customer project details",
        })
        self.assertEqual(create_request.status_code, 200)

        con = atom.db()
        stored_name = con.execute(
            "SELECT name FROM users WHERE email_lookup=?", (atom.email_lookup("owner@example.test"),)
        ).fetchone()["name"]
        stored_email = con.execute(
            "SELECT email FROM users WHERE email_lookup=?", (atom.email_lookup("owner@example.test"),)
        ).fetchone()["email"]
        stored_description = con.execute(
            "SELECT description FROM requests WHERE id=?", (create_request.get_json()["id"],)
        ).fetchone()["description"]
        con.close()
        self.assertTrue(stored_name.startswith(atom.ENCRYPTED_PREFIX))
        self.assertTrue(stored_email.startswith(atom.ENCRYPTED_PREFIX))
        self.assertNotIn("Private Name", stored_name)
        self.assertNotIn("owner@example.test", stored_email)
        self.assertTrue(stored_description.startswith(atom.ENCRYPTED_PREFIX))
        self.assertNotIn("Sensitive customer project details", stored_description)
        self.assertEqual(self.client.get("/api/me").get_json()["user"]["name"], "Private Name")

        other_client = atom.app.test_client()
        other_signup = other_client.post("/api/auth/signup", json={
            "name": "Other User",
            "email": "other@example.test",
            "password": "secure-passphrase-456",
        })
        self.assertEqual(other_signup.status_code, 200)
        other_token = re.search(
            r"/api/auth/verify/(\S+)", self.sent_mail[-1]["body"]
        ).group(1)
        other_client.get(f"/api/auth/verify/{other_token}")
        other_login = other_client.post("/api/auth/login", json={
            "email": "other@example.test",
            "password": "secure-passphrase-456",
        })
        self.assertEqual(other_login.status_code, 200)
        self.assertEqual(other_client.get("/api/me").get_json()["requests"], [])

    def test_bot_trap_and_contact_rate_limit(self):
        trapped_signup = self.client.post("/api/auth/signup", json={
            "name": "Automated User",
            "email": "bot@example.test",
            "password": "secure-passphrase-123",
            "website": "filled by bot",
        })
        self.assertEqual(trapped_signup.status_code, 400)
        con = atom.db()
        self.assertEqual(con.execute("SELECT COUNT(*) FROM users").fetchone()[0], 0)
        con.close()

        trapped = self.client.post("/api/contact", json={
            "name": "Bot",
            "email": "bot@example.test",
            "subject": "Spam",
            "message": "Automated spam content",
            "website": "filled by bot",
        })
        self.assertEqual(trapped.status_code, 400)
        con = atom.db()
        self.assertEqual(con.execute("SELECT COUNT(*) FROM contact_messages").fetchone()[0], 0)
        con.close()

        for attempt in range(5):
            response = self.client.post("/api/contact", json={
                "name": "Contact User",
                "email": f"contact-{attempt}@example.test",
                "subject": "Project inquiry",
                "message": "Please contact me about my project.",
            })
            self.assertEqual(response.status_code, 200)
        limited = self.client.post("/api/contact", json={
            "name": "Contact User",
            "email": "contact-limited@example.test",
            "subject": "Project inquiry",
            "message": "Please contact me about my project.",
        })
        self.assertEqual(limited.status_code, 429)
        con = atom.db()
        stored_contact = con.execute("SELECT email FROM contact_messages LIMIT 1").fetchone()["email"]
        con.close()
        self.assertTrue(stored_contact.startswith(atom.ENCRYPTED_PREFIX))

    def test_signup_cannot_assign_admin_role_and_request_size_is_bounded(self):
        signup = self.client.post("/api/auth/signup", json={
            "name": "Role Test",
            "email": "role-test@example.test",
            "password": "secure-passphrase-123",
            "role": "admin",
        })
        self.assertEqual(signup.status_code, 200)
        token = re.search(r"/api/auth/verify/(\S+)", self.sent_mail[-1]["body"]).group(1)
        self.client.get(f"/api/auth/verify/{token}")
        login = self.client.post("/api/auth/login", json={
            "email": "role-test@example.test",
            "password": "secure-passphrase-123",
        })
        self.assertEqual(login.status_code, 200)
        self.assertEqual(login.get_json()["role"], "client")

        oversized = self.client.post("/api/contact", json={
            "name": "Large Request",
            "email": "large@example.test",
            "subject": "Large payload",
            "message": "x" * (40 * 1024),
        })
        self.assertEqual(oversized.status_code, 413)

    def test_security_events_are_append_only_for_recent_records(self):
        with atom.app.test_request_context("/", environ_base={"REMOTE_ADDR": "127.0.0.1"}):
            atom.log_security_event("test_event", "audit@example.test")
        con = atom.db()
        event_id = con.execute("SELECT MAX(id) FROM security_events").fetchone()[0]
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("UPDATE security_events SET event_type='changed' WHERE id=?", (event_id,))
        con.rollback()
        with self.assertRaises(sqlite3.IntegrityError):
            con.execute("DELETE FROM security_events WHERE id=?", (event_id,))
        con.rollback()
        stored_email = con.execute(
            "SELECT email FROM security_events WHERE id=?", (event_id,)
        ).fetchone()["email"]
        con.close()
        self.assertTrue(stored_email.startswith(atom.ENCRYPTED_PREFIX))
        atom.init_db()
        con = atom.db()
        self.assertEqual(
            con.execute(
                "SELECT COUNT(*) FROM security_events WHERE id=?", (event_id,)
            ).fetchone()[0],
            1,
        )
        con.close()

    def test_existing_plaintext_profile_data_is_encrypted_during_migration(self):
        atom.DB_PATH = Path(self.db_dir.name) / "legacy.db"
        con = sqlite3.connect(atom.DB_PATH)
        con.execute("""
            CREATE TABLE users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'client',
                email_verified INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)
        con.execute(
            "INSERT INTO users(name,email,password_hash,created_at,updated_at) VALUES(?,?,?,?,?)",
            ("Legacy Name", "legacy@example.test", "existing-hash", "2026-01-01", "2026-01-01"),
        )
        con.commit()
        con.close()

        atom.init_db()
        con = atom.db()
        stored_name = con.execute(
            "SELECT name FROM users WHERE email_lookup=?", (atom.email_lookup("legacy@example.test"),)
        ).fetchone()["name"]
        stored_email = con.execute(
            "SELECT email FROM users WHERE email_lookup=?", (atom.email_lookup("legacy@example.test"),)
        ).fetchone()["email"]
        con.close()
        self.assertTrue(stored_name.startswith(atom.ENCRYPTED_PREFIX))
        self.assertTrue(stored_email.startswith(atom.ENCRYPTED_PREFIX))
        self.assertEqual(atom.decrypt_sensitive_value(stored_email), "legacy@example.test")
        self.assertEqual(atom.decrypt_sensitive_value(stored_name), "Legacy Name")

    def test_backup_is_encrypted_and_can_be_restored(self):
        con = atom.db()
        con.execute("CREATE TABLE backup_probe (value TEXT NOT NULL)")
        con.execute("INSERT INTO backup_probe(value) VALUES('before backup')")
        con.commit()
        con.close()

        old_database_path = os.environ.get("ATOM_DB_PATH")
        old_backup_dir = os.environ.get("ATOM_BACKUP_DIR")
        os.environ["ATOM_DB_PATH"] = str(atom.DB_PATH)
        os.environ["ATOM_BACKUP_DIR"] = str(Path(self.db_dir.name) / "private-backups")
        try:
            backup = create_backup()
            self.assertTrue(backup.read_bytes().startswith(b"ATOMBACKUPv1"))
            con = atom.db()
            con.execute("UPDATE backup_probe SET value='after backup'")
            con.commit()
            con.close()

            restored_path = restore_backup(backup)
            self.assertEqual(restored_path, atom.DB_PATH)
            con = atom.db()
            restored_value = con.execute("SELECT value FROM backup_probe").fetchone()["value"]
            con.close()
            self.assertEqual(restored_value, "before backup")

            corrupted_backup = Path(self.db_dir.name) / "corrupted.sqlite3.enc"
            corrupted = bytearray(backup.read_bytes())
            corrupted[-1] ^= 1
            corrupted_backup.write_bytes(corrupted)
            with self.assertRaises(ValueError):
                restore_backup(corrupted_backup)
        finally:
            if old_database_path is None:
                os.environ.pop("ATOM_DB_PATH", None)
            else:
                os.environ["ATOM_DB_PATH"] = old_database_path
            if old_backup_dir is None:
                os.environ.pop("ATOM_BACKUP_DIR", None)
            else:
                os.environ["ATOM_BACKUP_DIR"] = old_backup_dir

    def test_production_requires_a_data_key_and_secure_cookie_config(self):
        environment = os.environ.copy()
        environment.update({
            "FLASK_ENV": "production",
            "APP_URL": "https://atom.example.test",
            "SESSION_SECRET": "production-test-session-secret-0123456789",
            "ATOM_DB_PATH": str(Path(self.db_dir.name) / "production.db"),
            "TRUSTED_HOSTS": "admin.example.test",
        })
        environment.pop("DATA_ENCRYPTION_KEY", None)
        missing_key = subprocess.run(
            [sys.executable, "-c", "import app"],
            cwd=Path(atom.__file__).parent,
            env=environment,
            capture_output=True,
            text=True,
        )
        self.assertNotEqual(missing_key.returncode, 0)
        self.assertIn("DATA_ENCRYPTION_KEY", missing_key.stderr)

        key_path = Path(os.environ["ATOM_DATA_KEY_PATH"])
        environment["DATA_ENCRYPTION_KEY"] = key_path.read_text(encoding="ascii").strip()
        configured_app = subprocess.run(
            [
                sys.executable,
                "-c",
                "import app; print(app.app.config['SESSION_COOKIE_NAME']); "
                "print(app.app.config['SESSION_COOKIE_SECURE']); "
                "print(','.join(app.app.config['TRUSTED_HOSTS']))",
            ],
            cwd=Path(atom.__file__).parent,
            env=environment,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertIn("__Host-atom_session", configured_app.stdout)
        self.assertIn("True", configured_app.stdout)
        self.assertIn("atom.example.test", configured_app.stdout)

    def test_login_is_rate_limited_after_five_failures(self):
        token = self.create_account("client@example.test")
        self.client.get(f"/api/auth/verify/{token}")
        for _ in range(5):
            response = self.client.post("/api/auth/login", json={
                "email": "client@example.test",
                "password": "incorrect-password",
            })
            self.assertEqual(response.status_code, 401)
        blocked = self.client.post("/api/auth/login", json={
            "email": "client@example.test",
            "password": "secure-passphrase-123",
        })
        self.assertEqual(blocked.status_code, 429)

    def test_login_source_rate_limit_covers_multiple_account_names(self):
        for attempt in range(25):
            response = self.client.post("/api/auth/login", json={
                "email": f"unknown-{attempt}@example.test",
                "password": "incorrect-password",
            })
            self.assertEqual(response.status_code, 401)
        blocked = self.client.post("/api/auth/login", json={
            "email": "another-unknown@example.test",
            "password": "incorrect-password",
        })
        self.assertEqual(blocked.status_code, 429)

    def test_admin_requires_email_confirmation_and_mfa(self):
        token = self.create_account("admin@example.test")
        unverified_login = self.client.post("/api/auth/login", json={
            "email": "admin@example.test",
            "password": "secure-passphrase-123",
        })
        self.assertEqual(unverified_login.status_code, 403)

        self.client.get(f"/api/auth/verify/{token}")
        con = atom.db()
        con.execute(
            "UPDATE users SET role='client' WHERE email_lookup=?",
            (atom.email_lookup("admin@example.test"),),
        )
        con.commit()
        con.close()
        login = self.client.post("/api/auth/login", json={
            "email": "admin@example.test",
            "password": "secure-passphrase-123",
        })
        self.assertEqual(login.status_code, 200)
        challenge_id = login.get_json()["challenge_id"]
        self.assertTrue(login.get_json()["mfa_required"])

        mfa_email = self.sent_mail[-1]
        self.assertEqual(mfa_email["to"], "admin@example.test")
        code = re.search(r"código de acesso é (\d{6})", mfa_email["body"]).group(1)
        wrong_code = "000000" if code != "000000" else "000001"
        rejected = self.client.post("/api/auth/admin-verify", json={
            "challenge_id": challenge_id,
            "code": wrong_code,
        })
        self.assertEqual(rejected.status_code, 401)

        verified_login = self.client.post("/api/auth/admin-verify", json={
            "challenge_id": challenge_id,
            "code": code,
        })
        self.assertEqual(verified_login.status_code, 200)
        self.assertEqual(verified_login.get_json()["role"], "admin")
        admin_page = self.client.get("/admin.html")
        self.assertEqual(admin_page.status_code, 200)
        admin_page.close()
        overview = self.client.get("/api/admin/overview")
        self.assertEqual(overview.status_code, 200)
        event_types = [event["event_type"] for event in overview.get_json()["security_events"]]
        self.assertIn("admin_role_assigned", event_types)
        self.assertIn("admin_mfa_failed", event_types)
        self.assertIn("admin_login_success", event_types)

    def test_admin_mfa_locks_challenge_after_five_wrong_codes(self):
        token = self.create_account("admin@example.test")
        self.client.get(f"/api/auth/verify/{token}")
        login = self.client.post("/api/auth/login", json={
            "email": "admin@example.test",
            "password": "secure-passphrase-123",
        })
        challenge_id = login.get_json()["challenge_id"]
        real_code = re.search(r"código de acesso é (\d{6})", self.sent_mail[-1]["body"]).group(1)
        wrong_code = "000000" if real_code != "000000" else "000001"
        for attempt in range(5):
            response = self.client.post("/api/auth/admin-verify", json={
                "challenge_id": challenge_id,
                "code": wrong_code,
            })
        self.assertEqual(response.status_code, 429)
        locked_challenge = self.client.post("/api/auth/admin-verify", json={
            "challenge_id": challenge_id,
            "code": "123456",
        })
        self.assertEqual(locked_challenge.status_code, 400)


if __name__ == "__main__":
    unittest.main()
