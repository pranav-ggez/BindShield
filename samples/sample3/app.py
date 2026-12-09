from flask import Flask, request, jsonify
from sqlalchemy.orm import scoped_session, sessionmaker
from models import Base, Ticket

app = Flask(__name__)
session = scoped_session(sessionmaker())

def ticket_to_dict(t):
    return {"id": t.id, "title": t.title, "description": t.description,
            "status": t.status, "assignee_id": t.assignee_id}


@app.route("/tickets", methods=["POST"])
def create_ticket():
    data = request.get_json(force=True)
    t = Ticket(title=data.get("title"), description=data.get("description"))
    session.add(t)
    session.commit()
    return jsonify(ticket_to_dict(t)), 201


@app.route("/tickets/<int:ticket_id>", methods=["PUT"])
def update_ticket(ticket_id):
    t = session.get(Ticket, ticket_id)
    data = request.get_json(force=True)
    t.title = data.get("title", t.title)
    t.description = data.get("description", t.description)
    session.commit()
    return jsonify(ticket_to_dict(t)), 200
