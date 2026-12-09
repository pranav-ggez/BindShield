from flask import Flask, request, jsonify
from sqlalchemy.orm import scoped_session, sessionmaker
from models import Base, Account

app = Flask(__name__)
session = scoped_session(sessionmaker())

def account_to_dict(a):
    return {"id": a.id, "email": a.email, "display_name": a.display_name,
            "plan": a.plan, "credit_limit": a.credit_limit}


@app.route("/accounts", methods=["POST"])
def create_account():
    data = request.get_json(force=True)
    a = Account(email=data.get("email"), display_name=data.get("display_name"))
    session.add(a)
    session.commit()
    return jsonify(account_to_dict(a)), 201


@app.route("/accounts/<int:account_id>", methods=["PUT"])
def update_account(account_id):
    a = session.get(Account, account_id)
    data = request.get_json(force=True)
    a.display_name = data.get("display_name", a.display_name)
    a.plan = data.get("plan", a.plan)
    session.commit()
    return jsonify(account_to_dict(a)), 200
