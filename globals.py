"""Values shared by every file: settings from .env, and the MongoDB connection."""
import os
from gridfs import GridFSBucket
from pymongo import MongoClient

from config import production_problems             # also loads .env

APP_ENV = os.getenv("APP_ENV", "development")       # "development" or "production"
if APP_ENV not in ("development", "production"):
    raise SystemExit('APP_ENV must be "development" or "production"')

SECRET_KEY = os.getenv("SECRET_KEY")
if not SECRET_KEY or len(SECRET_KEY) < 32 or SECRET_KEY.startswith("change-"):
    raise SystemExit('SECRET_KEY must be 32+ random characters, make one with: '
                     'python -c "import secrets; print(secrets.token_hex(32))"')

TURNSTILE_SECRET = os.getenv("TURNSTILE_SECRET")          # Cloudflare human check
EMAIL_MODE = os.getenv("EMAIL_MODE", "console")           # "console", "smtp" or "resend"
RESEND_API_KEY = os.getenv("RESEND_API_KEY")              # only needed for "resend"
EMAIL_FROM = os.getenv("EMAIL_FROM")                      # sender for "resend", e.g. Name <no-reply@example.com>
SMTP_USER = os.getenv("SMTP_USER")                        # only needed for "smtp"
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")    # SSL connection, e.g. port 465
SMTP_PORT = os.getenv("SMTP_PORT", "465")
GOOGLE_CLIENT_ID = os.getenv("GOOGLE_CLIENT_ID")          # optional: only needed for "Continue with Google"


if not TURNSTILE_SECRET:
    raise SystemExit("TURNSTILE_SECRET missing: add it to .env (test key: 1x0000000000000000000000000000000AA)")
if EMAIL_MODE not in ("console", "smtp", "resend"):
    raise SystemExit('EMAIL_MODE must be "console", "smtp" or "resend"')
if EMAIL_MODE == "smtp" and not (SMTP_USER and SMTP_PASSWORD):
    raise SystemExit("EMAIL_MODE=smtp needs SMTP_USER and SMTP_PASSWORD in .env")
missing = [name for name, value in [("RESEND_API_KEY", RESEND_API_KEY), ("EMAIL_FROM", EMAIL_FROM)] if not value]
if EMAIL_MODE == "resend" and missing:
    raise SystemExit("EMAIL_MODE=resend needs " + " and ".join(missing) + " in .env")
if not SMTP_PORT.isdigit():
    raise SystemExit("SMTP_PORT must be a whole number")
SMTP_PORT = int(SMTP_PORT)

# production refuses unsafe settings (names only, never values)
problems = production_problems()
if problems:
    raise SystemExit("APP_ENV=production but: " + "; ".join(problems))


# MongoDB connection, collections and indexes
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
client = MongoClient(MONGO_URI)
db = client[os.getenv("MONGO_DB", "plaquesDB")]          # the tests use plaquesDB_test
plaques = db.plaques
users = db.users
blacklist = db.blacklist

reports = db.reports

otps = db.otps

# photo files (full size and thumbnail) live in GridFS, in the "photos" bucket
photo_files = GridFSBucket(db, bucket_name="photos")
db["photos.files"].create_index("metadata.plaque_id")     # deleting a plaque's files

# MongoDB deletes expired codes automatically (TTL index)
otps.create_index("expires_at", expireAfterSeconds=0)

users.create_index("username", unique=True)
users.create_index("email", unique=True)
users.create_index("google_sub", unique=True, sparse=True)
blacklist.create_index("token")
blacklist.create_index("expires_at", expireAfterSeconds=0)

reports.create_index([("status", 1), ("created", -1)])     # admin list: one status, newest first
reports.create_index([("plaque_id", 1), ("username", 1)])  # "already reported?" check, and deleting a plaque's reports

plaques.create_index([("location", "2dsphere")])
plaques.create_index([("views", -1), ("plaque_ref", 1)])
plaques.create_index("plaque_ref", unique=True)
plaques.create_index("visits.username")
plaques.create_index("borough")
plaques.create_index("category")
plaques.create_index("colour")
plaques.create_index("erected_year")
