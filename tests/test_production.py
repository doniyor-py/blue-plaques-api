"""Production start-up checks and what happens when an email can't be sent.

Runs against a throwaway database, never the real one:
    venv/bin/python -m unittest discover -s tests -t .
"""
import os
os.environ["MONGO_DB"] = "plaquesDB_test"          # must be set before the app (and globals) are imported

import secrets
import smtplib
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch

import bcrypt
import requests

from config import production_problems, is_local_mongo
from app import app
from extensions import limiter
from globals import client, db, users
import otp

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# settings that are fine for production (made-up values)
GOOD = {
    "APP_ENV": "production",
    "TURNSTILE_SECRET": "0x4AAAAAAAexample-real-secret",
    "EMAIL_MODE": "smtp",
    "FRONTEND_ORIGINS": "https://plaques.example.com",
    "MONGO_URI": "mongodb+srv://app:pw@cluster0.example.mongodb.net/",
    "FLASK_DEBUG": "0",
}


class ProductionChecksTest(unittest.TestCase):

    def test_good_settings_pass(self):
        self.assertEqual(production_problems(GOOD), [])

    def test_development_is_not_checked(self):
        self.assertEqual(production_problems({"TURNSTILE_SECRET": "1x0000000000000000000000000000000AA",
                                              "EMAIL_MODE": "console", "FLASK_DEBUG": "1"}), [])

    def check_refused(self, change, name):
        problems = production_problems({**GOOD, **change})
        self.assertEqual(len(problems), 1)
        self.assertIn(name, problems[0])
        return problems[0]

    def test_turnstile_test_keys(self):
        for key in ["1x0000000000000000000000000000000AA", "2x0000000000000000000000000000000AA",
                    "3x0000000000000000000000000000000AA"]:
            self.check_refused({"TURNSTILE_SECRET": key}, "TURNSTILE_SECRET")

    def test_email_mode(self):
        self.check_refused({"EMAIL_MODE": "console"}, "EMAIL_MODE")

    def test_resend_settings(self):
        resend = {"EMAIL_MODE": "resend", "RESEND_API_KEY": "re_fake_key_not_shown",
                  "EMAIL_FROM": "Blue Plaques Explorer <no-reply@example.com>"}
        self.assertEqual(production_problems({**GOOD, **resend}), [])
        self.check_refused({**resend, "RESEND_API_KEY": ""}, "RESEND_API_KEY")
        self.check_refused({**resend, "EMAIL_FROM": ""}, "EMAIL_FROM")
        both = production_problems({**GOOD, "EMAIL_MODE": "resend"})
        self.assertEqual(both, ["RESEND_API_KEY is not set", "EMAIL_FROM is not set"])

    def test_resend_start_up_names_only_missing(self):
        # a real start-up: names the missing variable, never the values that are set
        env = {**os.environ, "SECRET_KEY": secrets.token_hex(32), "MONGO_DB": "plaquesDB_test",
               "EMAIL_MODE": "resend", "RESEND_API_KEY": "re_fake_key_not_shown", "EMAIL_FROM": ""}
        result = subprocess.run([sys.executable, "-c", "import globals"], cwd=PROJECT, env=env,
                                capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("EMAIL_FROM", result.stderr)
        self.assertNotIn("RESEND_API_KEY", result.stderr)
        self.assertNotIn("re_fake_key_not_shown", result.stderr + result.stdout)

    def test_frontend_origins(self):
        self.check_refused({"FRONTEND_ORIGINS": ""}, "FRONTEND_ORIGINS")

    def test_mongo_uri(self):
        self.check_refused({"MONGO_URI": ""}, "MONGO_URI")
        message = self.check_refused({"MONGO_URI": "mongodb://admin:hunter2@localhost:27017/x"}, "MONGO_URI")
        self.assertNotIn("hunter2", message)

    def test_flask_debug(self):
        self.check_refused({"FLASK_DEBUG": "1"}, "FLASK_DEBUG")

    def test_local_mongo(self):
        for uri in ["mongodb://localhost:27017", "mongodb://127.0.0.1", "mongodb://u:p@localhost/db",
                    "mongodb://[::1]:27017", "mongodb://localhost:27017,127.0.0.1:27018/?replicaSet=rs"]:
            self.assertTrue(is_local_mongo(uri), uri)
        for uri in ["mongodb+srv://u:p@cluster0.example.mongodb.net/", "mongodb://db.example.com:27017",
                    "mongodb://localhost:27017,db.example.com:27017"]:
            self.assertFalse(is_local_mongo(uri), uri)

    def test_start_up_refuses_and_hides_values(self):
        # a real start-up in a separate process; it stops before connecting to any database
        env = {**os.environ, **GOOD,
               "SECRET_KEY": secrets.token_hex(32), "SMTP_USER": "sender@example.com",
               "SMTP_PASSWORD": "smtp-pw-not-shown", "MONGO_DB": "plaquesDB_test",
               "TURNSTILE_SECRET": "1x0000000000000000000000000000000AA",
               "MONGO_URI": "mongodb://admin:hunter2@localhost:27017"}
        result = subprocess.run([sys.executable, "-c", "import globals"], cwd=PROJECT, env=env,
                                capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("TURNSTILE_SECRET", result.stderr)
        self.assertIn("MONGO_URI", result.stderr)
        for value in ["1x0000000000000000000000000000000AA", "hunter2", "smtp-pw-not-shown", env["SECRET_KEY"]]:
            self.assertNotIn(value, result.stderr + result.stdout)


class EmailFailureTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        assert db.name == "plaquesDB_test", "refusing to run against " + db.name
        users.delete_many({})
        users.insert_one({"username": "user1", "email": "user1@example.com", "admin": False,
                          "password": bcrypt.hashpw(b"UserPass123", bcrypt.gensalt())})
        cls.web = app.test_client()
        limiter.enabled = False                     # these tests send the same forms several times

    @classmethod
    def tearDownClass(cls):
        limiter.enabled = True
        client.drop_database("plaquesDB_test")

    def failing_email(self):
        return patch("blueprints.auth.auth.send_email",
                     side_effect=smtplib.SMTPAuthenticationError(535, b"smtp-pw-not-shown rejected"))

    def test_sign_up_answers_503(self):
        form = {"username": "newuser", "email": "new@example.com", "password": "NewPass123",
                "accept_terms": "true", "captcha_token": "test"}
        with self.failing_email(), patch("blueprints.auth.auth.is_human", return_value=True), \
                self.assertLogs(app.logger, "ERROR") as logs:
            response = self.web.post("/api/v1.0/register", data=form)
        self.assertEqual(response.status_code, 503)
        self.assertIn("send the email", response.get_json()["error"])
        self.assertIn("SMTPAuthenticationError", logs.output[0])
        self.assertNotIn("smtp-pw-not-shown", "".join(logs.output))

    def test_forgot_password_looks_the_same(self):
        unknown = self.web.post("/api/v1.0/password/forgot", data={"email": "nobody@example.com"})
        with self.failing_email() as send, self.assertLogs(app.logger, "ERROR") as logs:
            registered = self.web.post("/api/v1.0/password/forgot", data={"email": "user1@example.com"})
        send.assert_called_once()
        self.assertEqual(registered.status_code, 200)
        self.assertEqual(registered.status_code, unknown.status_code)
        self.assertEqual(registered.get_json(), unknown.get_json())
        self.assertIn("SMTPAuthenticationError", logs.output[0])
        self.assertNotIn("smtp-pw-not-shown", "".join(logs.output))


FAKE_KEY = "re_fake_key_not_shown"
SENDER = "Blue Plaques Explorer <no-reply@example.com>"
SIGN_UP = {"username": "resenduser", "email": "resend@example.com", "password": "NewPass123",
           "accept_terms": "true", "captcha_token": "test"}


class ResendTest(unittest.TestCase):
    """EMAIL_MODE=resend, with the HTTPS call mocked: no real request is ever sent."""

    @classmethod
    def setUpClass(cls):
        assert db.name == "plaquesDB_test", "refusing to run against " + db.name
        users.delete_many({})
        users.insert_one({"username": "user1", "email": "user1@example.com", "admin": False,
                          "password": bcrypt.hashpw(b"UserPass123", bcrypt.gensalt())})
        cls.web = app.test_client()
        limiter.enabled = False                     # these tests send the same forms several times

    @classmethod
    def tearDownClass(cls):
        limiter.enabled = True
        client.drop_database("plaquesDB_test")

    def setUp(self):
        settings = patch.multiple(otp, EMAIL_MODE="resend", RESEND_API_KEY=FAKE_KEY, EMAIL_FROM=SENDER)
        settings.start()
        self.addCleanup(settings.stop)

    def resend_reply(self, **kwargs):
        return patch("otp.requests.post", **kwargs)

    def sign_up(self):
        with patch("blueprints.auth.auth.is_human", return_value=True):
            return self.web.post("/api/v1.0/register", data=SIGN_UP)

    def check_failure(self, post_mock, expected_log):
        """Sign-up answers 503, forgot-password looks the same as for an unknown email,
        and the log holds no key or reply body."""
        unknown = self.web.post("/api/v1.0/password/forgot", data={"email": "nobody@example.com"})
        with self.resend_reply(**post_mock), self.assertLogs(app.logger, "ERROR") as logs:
            signed_up = self.sign_up()
            registered = self.web.post("/api/v1.0/password/forgot", data={"email": "user1@example.com"})
        self.assertEqual(signed_up.status_code, 503)
        self.assertIn("send the email", signed_up.get_json()["error"])
        self.assertEqual((registered.status_code, registered.get_json()), (unknown.status_code, unknown.get_json()))
        logged = "".join(logs.output)
        self.assertEqual(len(logs.output), 2)
        self.assertIn(expected_log, logged)
        for secret in [FAKE_KEY, "reply-body-not-shown"]:
            self.assertNotIn(secret, logged)

    def test_send(self):
        with self.resend_reply(return_value=Mock(status_code=200)) as post:
            otp.send_email("someone@example.com", "Your code", "Your code is 123456.")
        post.assert_called_once_with(
            "https://api.resend.com/emails",
            headers={"Authorization": "Bearer " + FAKE_KEY},
            json={"from": SENDER, "to": ["someone@example.com"], "subject": "Your code",
                  "text": "Your code is 123456."},
            timeout=10)

    def test_sign_up_sends_through_resend(self):
        with self.resend_reply(return_value=Mock(status_code=200)) as post:
            response = self.sign_up()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(post.call_args.kwargs["json"]["subject"], "Your Blue Plaques sign-up code")

    def test_network_error(self):
        self.check_failure({"side_effect": requests.ConnectionError("cannot reach host " + FAKE_KEY)},
                           "ConnectionError")

    def test_timeout(self):
        self.check_failure({"side_effect": requests.Timeout()}, "Timeout")

    def test_error_reply(self):
        refused = Mock(status_code=403, text="reply-body-not-shown " + FAKE_KEY)
        self.check_failure({"return_value": refused}, "status 403")


if __name__ == "__main__":
    unittest.main()
