"""Small helpers used by several blueprints."""
import math
from flask import request, make_response, jsonify
from globals import photo_files

ALLOWED_COLOURS = [
    "belgian blue stone", "black", "blue", "brass", "bronze", "brown",
    "brushed metal", "claret", "clear", "film cell", "gold", "green",
    "green and red", "grey", "marble", "maroon", "multicoloured", "orange",
    "pink", "purple", "red", "red and black", "slate", "stone",
    "terracotta", "unknown", "white", "wood", "yellow"
]

ALLOWED_CATEGORIES = [
    "literature", "art-design", "film-tv-theatre", "music", "politics-military",
    "science-medicine", "royalty", "sport", "other"
]

LONDON_LAT = (51.2, 51.8)
LONDON_LNG = (-0.6, 0.4)


def check_location(lat, lng):
    if not (LONDON_LAT[0] <= lat <= LONDON_LAT[1]) or not (LONDON_LNG[0] <= lng <= LONDON_LNG[1]):
        return "The location must be in Greater London: lat 51.2 to 51.8, lng -0.6 to 0.4"
    return None


MAX_PASSWORD_BYTES = 72          


def password_too_long(password):
    return len(password.encode("utf-8")) > MAX_PASSWORD_BYTES


TEXT_LIMITS = {"title": 200, "inscription": 5000, "colour": 30, "organisation": 200,
               "address": 200, "borough": 50, "category": 50, "note": 500}


def get_text(form, fields):
    values = {}
    for field in fields:
        value = form.get(field, "").strip()
        if len(value) > TEXT_LIMITS[field]:
            return None, f"{field} must be {TEXT_LIMITS[field]} characters or fewer"
        values[field] = value
    return values, None


def get_pagination():
    try:
        page = int(request.args.get("pn", 1))
        size = int(request.args.get("ps", 10))
    except ValueError:
        return None, None, make_response(jsonify({"error": "pn and ps must be whole numbers"}), 400)
    if page < 1 or page > 100000:
        return None, None, make_response(jsonify({"error": "pn must be between 1 and 100000"}), 400)
    if size < 1 or size > 100:
        return None, None, make_response(jsonify({"error": "ps must be between 1 and 100"}), 400)
    return page, size, None

def page_info(total, page, size):
    return {"total": total, "page": page, "page_size": size, "pages": math.ceil(total / size)}


def photo_url(filename):
    return request.host_url + "api/v1.0/photos/" + filename


def add_photo_urls(photo):
    """Full-size url, and a small thumb_url (older photos have no thumbnail, so they use the full one)."""
    photo["_id"] = str(photo["_id"])
    photo.pop("file_id", None)                  # GridFS ids stay inside the server
    photo.pop("thumb_file_id", None)
    photo["url"] = photo_url(photo["filename"])
    photo["thumb_url"] = photo_url(photo.get("thumb_filename", photo["filename"]))
    return photo


def clean_plaque(plaque):
    plaque["_id"] = str(plaque["_id"])
    for visit in plaque.get("visits", []):
        visit["_id"] = str(visit["_id"])
    for photo in plaque.get("photos", []):
        add_photo_urls(photo)
    return plaque


# For plaque cards in list responses: the first photo, the average rating and how many reviews,
# worked out inside the aggregation so the visits and photos arrays never leave the database.
RATED_VISITS = {"$filter": {"input": {"$ifNull": ["$visits", []]}, "cond": {"$gt": ["$$this.ratings", None]}}}
CARD_SUMMARY = {
    "photo_file": {"$let": {
        "vars": {"first": {"$arrayElemAt": [{"$ifNull": ["$photos", []]}, 0]}},
        "in": {"$ifNull": ["$$first.thumb_filename", "$$first.filename"]}
    }},
    "rating": {"$round": [{"$avg": {"$map": {"input": RATED_VISITS, "in": {"$avg": [
        "$$this.ratings.history", "$$this.ratings.condition", "$$this.ratings.accessibility"]}}}}, 1]},
    "review_count": {"$size": RATED_VISITS}
}


def finish_card(plaque):
    """Turn the photo filename from CARD_SUMMARY into photo_thumb (a full URL, or None)."""
    plaque["_id"] = str(plaque["_id"])
    filename = plaque.pop("photo_file", None)
    plaque["photo_thumb"] = photo_url(filename) if filename else None
    return plaque


def delete_photo_file(photo):
    """Delete the photo and its thumbnail (older photos have none) from GridFS,
    found by their ids, or by name for records not yet migrated."""
    ids = [photo[key] for key in ("file_id", "thumb_file_id") if photo.get(key)]
    names = [name for name in (photo.get("filename"), photo.get("thumb_filename")) if name]
    for found in photo_files.find({"$or": [{"_id": {"$in": ids}}, {"filename": {"$in": names}}]}):
        photo_files.delete(found._id)


def delete_plaque_photo_files(plaque_id):
    """Delete every GridFS file uploaded for a plaque."""
    for found in photo_files.find({"metadata.plaque_id": plaque_id}):
        photo_files.delete(found._id)
