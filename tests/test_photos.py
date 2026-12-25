"""Photos stored in GridFS: upload, serving, deleting, and the uploads/ migration script.

Runs against a throwaway database, never the real one:
    venv/bin/python -m unittest discover -s tests -t .
"""
import os
os.environ["MONGO_DB"] = "plaquesDB_test"          # must be set before the app (and globals) are imported

import contextlib
import importlib.util
import io
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlparse

import bcrypt
from bson import ObjectId
from PIL import Image

from app import app
from extensions import limiter
from globals import client, db, plaques, users, photo_files

PLAQUE = ObjectId()
OTHER_PLAQUE = ObjectId()
PHOTO_FIELDS = {"_id", "filename", "thumb_filename", "caption", "username", "uploaded", "url", "thumb_url"}


def make_image(width=2000, height=1000):
    output = io.BytesIO()
    Image.new("RGB", (width, height), (30, 80, 160)).save(output, "PNG")
    return output.getvalue()


def path_of(url):
    return urlparse(url).path


class PhotosTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        assert db.name == "plaquesDB_test", "refusing to run against " + db.name
        for name in ["plaques", "users", "photos.files", "photos.chunks"]:
            db[name].delete_many({})
        plaques.insert_many([{"_id": PLAQUE, "plaque_ref": 1, "title": "Test plaque", "photos": [], "visits": []},
                             {"_id": OTHER_PLAQUE, "plaque_ref": 2, "title": "Other plaque", "photos": [], "visits": []}])
        password = bcrypt.hashpw(b"UserPass123", bcrypt.gensalt())
        users.insert_many([{"username": "user1", "email": "user1@example.com", "admin": False, "password": password},
                           {"username": "admin1", "email": "admin1@example.com", "admin": True, "password": password}])
        limiter.enabled = False                     # many uploads and logins in a row
        cls.web = app.test_client()
        cls.user = {"x-access-token": cls.web.get("/api/v1.0/login", auth=("user1", "UserPass123")).get_json()["token"]}
        cls.admin = {"x-access-token": cls.web.get("/api/v1.0/login", auth=("admin1", "UserPass123")).get_json()["token"]}

    @classmethod
    def tearDownClass(cls):
        limiter.enabled = True
        client.drop_database("plaquesDB_test")

    def upload(self, plaque_id=PLAQUE):
        response = self.web.post(f"/api/v1.0/plaques/{plaque_id}/photos", headers=self.user,
                                 data={"photo": (io.BytesIO(make_image()), "test.png"), "caption": "Front door"},
                                 content_type="multipart/form-data")
        self.assertEqual(response.status_code, 201, response.get_json())
        return response.get_json()

    def test_upload_saves_to_gridfs(self):
        photo = self.upload()
        self.assertEqual(set(photo), PHOTO_FIELDS)              # same JSON shape as before
        self.assertTrue(photo["url"].endswith("/api/v1.0/photos/" + photo["filename"]))

        record = next(p for p in plaques.find_one({"_id": PLAQUE})["photos"] if str(p["_id"]) == photo["_id"])
        for name_key, id_key in [("filename", "file_id"), ("thumb_filename", "thumb_file_id")]:
            stored = db["photos.files"].find_one({"_id": record[id_key]})
            self.assertEqual(stored["filename"], record[name_key])
            self.assertEqual(stored["metadata"], {"plaque_id": PLAQUE, "username": "user1",
                                                  "contentType": "image/webp"})

    def test_fetch_photo(self):
        photo = self.upload()
        response = self.web.get(path_of(photo["url"]))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content_type, "image/webp")
        for part in ["public", "max-age=31536000", "immutable"]:
            self.assertIn(part, response.headers["Cache-Control"])
        etag = response.headers["ETag"]
        self.assertEqual(Image.open(io.BytesIO(response.data)).size, (1600, 800))    # resized to 1600 px

        again = self.web.get(path_of(photo["url"]), headers={"If-None-Match": etag})
        self.assertEqual(again.status_code, 304)

        thumb = self.web.get(path_of(photo["thumb_url"]))
        self.assertEqual(thumb.status_code, 200)
        self.assertLessEqual(max(Image.open(io.BytesIO(thumb.data)).size), 480)

    def test_list_keeps_shape(self):
        self.upload()
        response = self.web.get(f"/api/v1.0/plaques/{PLAQUE}/photos")
        self.assertEqual(response.status_code, 200)
        for photo in response.get_json():
            self.assertEqual(set(photo), PHOTO_FIELDS)

    def test_delete_photo_removes_files(self):
        photo = self.upload()
        response = self.web.delete(f"/api/v1.0/plaques/{PLAQUE}/photos/{photo['_id']}", headers=self.user)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(self.web.get(path_of(photo["url"])).status_code, 404)
        self.assertEqual(self.web.get(path_of(photo["thumb_url"])).status_code, 404)
        self.assertIsNone(db["photos.files"].find_one({"filename": {"$in": [photo["filename"], photo["thumb_filename"]]}}))

    def test_delete_plaque_removes_its_files(self):
        kept = self.upload(PLAQUE)
        self.upload(OTHER_PLAQUE)
        photo_files.upload_from_stream("left-over.webp", b"x", metadata={"plaque_id": OTHER_PLAQUE})
        response = self.web.delete(f"/api/v1.0/plaques/{OTHER_PLAQUE}", headers=self.admin)
        self.assertEqual(response.status_code, 204)
        self.assertEqual(db["photos.files"].count_documents({"metadata.plaque_id": OTHER_PLAQUE}), 0)
        self.assertEqual(self.web.get(path_of(kept["url"])).status_code, 200)     # other plaques keep theirs

    def test_missing_photo(self):
        response = self.web.get("/api/v1.0/photos/" + str(ObjectId()) + ".webp")
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.get_json(), {"error": "Photo not found"})


class MigrationTest(unittest.TestCase):
    """The uploads/ to GridFS script: copies once, links the record, and is safe to run twice."""

    def setUp(self):
        assert db.name == "plaquesDB_test", "refusing to run against " + db.name
        spec = importlib.util.spec_from_file_location(
            "migrate", os.path.join(os.path.dirname(os.path.dirname(__file__)), "scripts", "migrate_photos_to_gridfs.py"))
        self.migrate = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.migrate)
        self.folder = tempfile.TemporaryDirectory()
        self.plaque = ObjectId()
        self.photo = ObjectId()
        with open(os.path.join(self.folder.name, "old.jpg"), "wb") as f:
            f.write(b"old photo bytes")
        plaques.insert_one({"_id": self.plaque, "plaque_ref": 99,
                            "photos": [{"_id": self.photo, "filename": "old.jpg", "username": "user1"}]})

    def tearDown(self):
        plaques.delete_one({"_id": self.plaque})
        for found in photo_files.find({"filename": "old.jpg"}):
            photo_files.delete(found._id)
        self.folder.cleanup()

    def run_script(self, apply):
        with patch.object(self.migrate, "UPLOAD_FOLDER", self.folder.name), \
                contextlib.redirect_stdout(io.StringIO()) as output:
            self.migrate.main(apply)
        return output.getvalue()

    def test_dry_run_writes_nothing(self):
        output = self.run_script(apply=False)
        self.assertIn("would copy", output)
        self.assertIsNone(db["photos.files"].find_one({"filename": "old.jpg"}))
        self.assertNotIn("file_id", plaques.find_one({"_id": self.plaque})["photos"][0])

    def test_apply_twice(self):
        self.run_script(apply=True)
        second = self.run_script(apply=True)
        self.assertIn("done already: 1", second)
        files = list(db["photos.files"].find({"filename": "old.jpg"}))
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0]["metadata"]["contentType"], "image/jpeg")
        self.assertEqual(plaques.find_one({"_id": self.plaque})["photos"][0]["file_id"], files[0]["_id"])
        served = app.test_client().get("/api/v1.0/photos/old.jpg")
        self.assertEqual((served.status_code, served.data), (200, b"old photo bytes"))


if __name__ == "__main__":
    unittest.main()
