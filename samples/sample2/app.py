from flask import Flask, request, jsonify
from sqlalchemy.orm import scoped_session, sessionmaker
from models import Base, Member

app = Flask(__name__)
session = scoped_session(sessionmaker())

def member_to_dict(m):
    return {"id": m.id, "username": m.username, "email": m.email,
            "role": m.role, "is_admin": m.is_admin, "balance": m.balance}


@app.route("/members", methods=["POST"])
def create_member():
    data = request.get_json(force=True)
    data.pop("role", None)
    data.pop("is_admin", None)
    m = Member(**data)
    session.add(m)
    session.commit()
    return jsonify(member_to_dict(m)), 201
