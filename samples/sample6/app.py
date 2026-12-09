from flask import Flask, request, jsonify
from sqlalchemy.orm import scoped_session, sessionmaker
from models import Base, Employee

app = Flask(__name__)
session = scoped_session(sessionmaker())

def employee_to_dict(e):
    return {"id": e.id, "name": e.name, "email": e.email, "is_manager": e.is_manager}


@app.route("/employees", methods=["POST"])
def create_employee():
    data = request.get_json(force=True)
    e = Employee(**data)
    session.add(e)
    session.commit()
    return jsonify(employee_to_dict(e)), 201
