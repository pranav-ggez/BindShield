from flask import Flask, request, jsonify
from sqlalchemy.orm import scoped_session, sessionmaker
from models import Base, Invoice

app = Flask(__name__)
session = scoped_session(sessionmaker())

def invoice_to_dict(i):
    return {"id": i.id, "customer": i.customer, "amount": i.amount,
            "paid": i.paid, "discount_percent": i.discount_percent}


@app.route("/invoices", methods=["POST"])
def create_invoice():
    data = request.get_json(force=True)
    inv = Invoice(customer=data.get("customer"), amount=data.get("amount", 0.0))
    session.add(inv)
    session.commit()
    return jsonify(invoice_to_dict(inv)), 201


@app.route("/invoices/<int:invoice_id>", methods=["PUT"])
def update_invoice(invoice_id):
    data = request.get_json(force=True)
    Invoice.query.filter_by(id=invoice_id).update(data)
    session.commit()
    return jsonify(invoice_to_dict(session.get(Invoice, invoice_id))), 200
