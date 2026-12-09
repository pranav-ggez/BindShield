from flask import Flask, request, jsonify
from sqlalchemy.orm import scoped_session, sessionmaker
from models import Base, Profile

app = Flask(__name__)
session = scoped_session(sessionmaker())

ALLOWED = {"bio", "website"}


def profile_to_dict(p):
    return {"id": p.id, "bio": p.bio, "website": p.website, "verified": p.verified}


@app.route("/profiles/<int:profile_id>", methods=["PUT"])
def update_profile(profile_id):
    p = session.get(Profile, profile_id)
    data = request.get_json(force=True)
    for key, value in data.items():
        if key in ALLOWED:
            setattr(p, key, value)
    session.commit()
    return jsonify(profile_to_dict(p)), 200
