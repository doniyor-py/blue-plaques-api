"""Creates the test accounts. Deletes every existing user first, so it only runs on a local database."""
import os

import bcrypt
from pymongo import MongoClient

from config import is_local_mongo                   # also loads .env

MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
if not is_local_mongo(MONGO_URI):
    raise SystemExit("create_users.py only runs against a local MongoDB: MONGO_URI must point at localhost")

users = MongoClient(MONGO_URI)[os.getenv("MONGO_DB", "plaquesDB")].users
users.delete_many({})
users.create_index("username", unique=True)      


def make_user(username, password, admin=False):
    return {
        "username": username,
        "email": username + "@example.com",
        "password": bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()),
        "admin": admin,
    }


accounts = [make_user("admin1", "AdminPass123", admin=True)]
accounts += [make_user("user" + str(i), "UserPass123") for i in range(10)]
users.insert_many(accounts)
print("Created", len(accounts), "users: admin1 (admin) and user0-user9")
