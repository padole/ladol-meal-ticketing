"""Meal photos: the bytes are stored in the meal_photos table, the meal row only keeps the photo's name.

(Kept in the database rather than on disk because Vercel's serverless functions have no lasting disk.
Photos uploaded before this change are still read from UPLOAD_FOLDER/meals if present.)
"""
import os
import uuid

from flask import abort, current_app

from .extensions import db
from .models import MealPhoto

# ---- File type check ----
# checked against the file's first bytes, not its name, so a renamed .exe can't be uploaded as a "photo"
SIGNATURES = {b"\xff\xd8\xff": "jpg", b"\x89PNG\r\n\x1a\n": "png"}
CONTENT_TYPES = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}


# "jpg" / "png" / "webp" from the file's first bytes, or None
def image_type(head):
    for sig, ext in SIGNATURES.items():
        if head.startswith(sig):
            return ext
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


# ---- Save / load / delete ----
def save(file_storage):
    """Validate an uploaded image and add it to the session; returns the new photo name (caller commits)."""
    if not file_storage or not file_storage.filename:
        abort(400, "Choose an image file")
    data = file_storage.read()
    if not data:
        abort(400, "The file is empty")
    ext = image_type(data[:12])
    if not ext:
        abort(400, "Only JPG, PNG or WebP images can be uploaded")
    name = f"{uuid.uuid4().hex}.{ext}"
    db.session.add(MealPhoto(name=name, content_type=CONTENT_TYPES[ext], data=data))
    return name


def load(name):
    """(bytes, content type) of a photo, or None."""
    name = os.path.basename(name or "")
    photo = db.session.get(MealPhoto, name) if name else None
    if photo:
        return photo.data, photo.content_type
    # older photo still on the local disk
    path = os.path.join(current_app.config["UPLOAD_FOLDER"], "meals", name)
    ext = name.rsplit(".", 1)[-1].lower()
    if name and ext in CONTENT_TYPES and os.path.isfile(path):
        with open(path, "rb") as f:
            return f.read(), CONTENT_TYPES[ext]
    return None


def delete(name):
    """Remove a photo (caller commits)."""
    name = os.path.basename(name or "")
    if name:
        db.session.query(MealPhoto).filter_by(name=name).delete()
