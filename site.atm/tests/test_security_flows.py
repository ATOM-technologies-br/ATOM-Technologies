import os
import re
import tempfile
import unittest
from pathlib import Path

BOOTSTRAP_DB = tempfile.TemporaryDirectory()
os.environ["ATOM_DB_PATH"] = str(Path(BOOTSTRAP_DB.name) / "bootstrap.db")
os.environ["FLASK_ENV"] = "development"
os.environ["APP_URL"] = "https://example.test"
os.environ["ADMIN_EMAIL"] = "admin@example.test"
os.environ["SESSION_SECRET"] = "test-only-session-secret-that-is-long-enough"

import app as atom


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

    def test_non_object_json_returns_client_errors(self):
        signup = self.client.post("/api/auth/signup", json=["not", "an", "object"])
        self.assertEqual(signup.status_code, 400)
        login = self.client.post("/api/auth/login", json=["not", "an", "object"])
        self.assertEqual(login.status_code, 401)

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
        con.execute("UPDATE users SET role='client' WHERE email='admin@example.test'")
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
