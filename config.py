"""Settings checks that don't need the database. Used by globals.py and create_users.py."""
import os
from dotenv import load_dotenv

load_dotenv()

# Cloudflare's documented Turnstile test secrets (always pass, always fail, already spent)
TURNSTILE_TEST_SECRETS = {
    "1x0000000000000000000000000000000AA",
    "2x0000000000000000000000000000000AA",
    "3x0000000000000000000000000000000AA",
}

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}


def is_local_mongo(uri):
    """True if every host in a MongoDB connection string is this computer."""
    rest = uri.split("://", 1)[-1]
    hosts = rest.split("/", 1)[0].rsplit("@", 1)[-1]           # drop the path and any user:password
    for host in hosts.split(","):
        host = host.strip().lower()
        host = host[1:].split("]")[0] if host.startswith("[") else host.split(":")[0]   # drop the port
        if host not in LOCAL_HOSTS and not host.startswith("127."):
            return False
    return True


def production_problems(env=os.environ):
    """Names of the settings that are unsafe for production. Never includes their values."""
    if env.get("APP_ENV", "development") != "production":
        return []
    problems = []
    if env.get("TURNSTILE_SECRET") in TURNSTILE_TEST_SECRETS:
        problems.append("TURNSTILE_SECRET is a Cloudflare test key")
    email_mode = env.get("EMAIL_MODE", "console")
    if email_mode not in ("smtp", "resend"):
        problems.append('EMAIL_MODE must be "smtp" or "resend"')
    if email_mode == "resend":
        for name in ["RESEND_API_KEY", "EMAIL_FROM"]:
            if not env.get(name):
                problems.append(name + " is not set")
    if not env.get("FRONTEND_ORIGINS"):
        problems.append("FRONTEND_ORIGINS is not set")
    if not env.get("MONGO_URI") or is_local_mongo(env["MONGO_URI"]):
        problems.append("MONGO_URI must be set to a database that is not on localhost")
    if env.get("FLASK_DEBUG") == "1":
        problems.append("FLASK_DEBUG must not be 1")
    return problems
