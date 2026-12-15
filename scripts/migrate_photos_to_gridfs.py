"""Copy photo files from the old uploads/ folder into GridFS (bucket "photos") and
store their GridFS ids in the plaques' photo records.

Uses MONGO_URI and MONGO_DB from the environment (or .env), like the app.
    python scripts/migrate_photos_to_gridfs.py            dry run: only reports what it would do
    python scripts/migrate_photos_to_gridfs.py --apply    copies the files and updates the records

Safe to run twice: files already in GridFS (same name) are reused, never copied again.
"""
import os
import sys

from gridfs import GridFSBucket
from pymongo import MongoClient

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT)
from config import is_local_mongo                   # also loads .env

UPLOAD_FOLDER = os.path.join(PROJECT, "uploads")
CONTENT_TYPES = {".webp": "image/webp", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}


def main(apply):
    uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
    with MongoClient(uri, serverSelectionTimeoutMS=5000) as mongo:
        migrate(mongo[os.getenv("MONGO_DB", "plaquesDB")], uri, apply)


def migrate(db, uri, apply):
    bucket = GridFSBucket(db, bucket_name="photos")
    print(f"Database: {db.name} ({'local' if is_local_mongo(uri) else 'remote'})")
    print("Mode:", "APPLY (writing)" if apply else "dry run (nothing is written)")

    on_disk = set(os.listdir(UPLOAD_FOLDER)) if os.path.isdir(UPLOAD_FOLDER) else set()
    print(f"Files in uploads/: {len(on_disk)}")
    counts = {"done already": 0, "copied": 0, "reused": 0, "missing": 0, "records": 0}
    referenced = set()

    for plaque in db.plaques.find({"photos.0": {"$exists": True}}, {"photos": 1, "plaque_ref": 1}):
        for photo in plaque["photos"]:
            changes = {}
            for name_key, id_key in [("filename", "file_id"), ("thumb_filename", "thumb_file_id")]:
                name = photo.get(name_key)
                if not name:
                    continue                                    # older photos have no thumbnail
                referenced.add(name)
                if photo.get(id_key) and db["photos.files"].find_one({"_id": photo[id_key]}, {"_id": 1}):
                    counts["done already"] += 1
                    continue
                existing = db["photos.files"].find_one({"filename": name}, {"_id": 1})
                if existing:                                    # copied by an earlier run
                    counts["reused"] += 1
                    changes[id_key] = existing["_id"]
                    continue
                if name not in on_disk:
                    counts["missing"] += 1
                    print(f"  MISSING  plaque {plaque['plaque_ref']}: {name} is not in uploads/")
                    continue
                counts["copied"] += 1
                print(f"  {'COPY' if apply else 'would copy'}  plaque {plaque['plaque_ref']}: {name}")
                changes[id_key] = None                          # filled in below when applying
                if apply:
                    metadata = {"plaque_id": plaque["_id"], "username": photo.get("username"),
                                "contentType": CONTENT_TYPES.get(os.path.splitext(name)[1].lower(),
                                                                 "application/octet-stream")}
                    with open(os.path.join(UPLOAD_FOLDER, name), "rb") as f:
                        changes[id_key] = bucket.upload_from_stream(name, f, metadata=metadata)
            if changes:
                counts["records"] += 1
                if apply:
                    db.plaques.update_one({"_id": plaque["_id"], "photos._id": photo["_id"]},
                                          {"$set": {"photos.$." + key: value for key, value in changes.items()}})

    unused = sorted(on_disk - referenced)
    print(f"Not used by any photo record (left alone): {len(unused)}")
    for name in unused:
        print("  ", name)
    print("Summary:", ", ".join(f"{key}: {value}" for key, value in counts.items()))
    if not apply and (counts["copied"] or counts["records"]):
        print("Run again with --apply to write these changes.")


if __name__ == "__main__":
    main("--apply" in sys.argv[1:])
