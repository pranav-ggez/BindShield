from flask import Flask, request, jsonify
from sqlalchemy.orm import scoped_session, sessionmaker
from models import Base, Booking

app = Flask(__name__)
session = scoped_session(sessionmaker())

def booking_to_dict(b):
    return {"id": b.id, "guest": b.guest, "room": b.room,
            "status": b.status, "refund_amount": b.refund_amount}


@app.route("/bookings", methods=["POST"])
def create_booking():
    data = request.get_json(force=True)
    b = Booking(guest=data.get("guest"), room=data.get("room"))
    session.add(b)
    session.commit()
    return jsonify(booking_to_dict(b)), 201


@app.route("/bookings/<int:booking_id>", methods=["PUT"])
def update_booking(booking_id):
    b = session.get(Booking, booking_id)
    data = request.get_json(force=True)
    b.guest = data.get("guest", b.guest)
    b.room = data.get("room", b.room)
    b.status = data.get("status", b.status)
    session.commit()
    return jsonify(booking_to_dict(b)), 200
