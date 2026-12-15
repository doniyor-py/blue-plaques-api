"""Export the official plaque data, with no user-generated content, for loading into a new database.

Reads MONGO_URI / MONGO_DB from the environment (or .env), default the local plaquesDB, and only reads.
Writes export/plaques_public.json (MongoDB Extended JSON, for mongoimport --jsonArray).
    python scripts/export_public_plaques.py
"""
import os
import sys

from bson import json_util
from pymongo import MongoClient

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT)
import config                                       # loads .env

OUT_FILE = os.path.join(PROJECT, "export", "plaques_public.json")

# official plaque data, kept as it is (people holds names, dates, roles and life events)
OFFICIAL = ["_id", "plaque_ref", "title", "inscription", "colour", "erected_year", "organisation",
            "address", "borough", "category", "location", "people"]

# user-generated: reset to what a freshly imported plaque has
EMPTY = {"views": 0, "photos": [], "visits": []}


def public_plaque(plaque):
    found = {field: plaque[field] for field in OFFICIAL if field in plaque}
    return {**found, **EMPTY}


def main():
    uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    with MongoClient(uri, serverSelectionTimeoutMS=5000) as mongo:
        db = mongo[os.getenv("MONGO_DB", "plaquesDB")]
        print("Reading", db.name)
        unknown = set()
        exported = []
        for plaque in db.plaques.find().sort("plaque_ref", 1):
            unknown |= set(plaque) - set(OFFICIAL) - set(EMPTY)
            exported.append(public_plaque(plaque))

    os.makedirs(os.path.dirname(OUT_FILE), exist_ok=True)
    with open(OUT_FILE, "w", encoding="utf-8") as f:
        f.write(json_util.dumps(exported, indent=2, ensure_ascii=False))
    print(f"Wrote {len(exported)} plaques to {os.path.relpath(OUT_FILE, PROJECT)}")
    if unknown:
        print("Left out unknown fields (add them to OFFICIAL if they are plaque data):", ", ".join(sorted(unknown)))


if __name__ == "__main__":
    main()
