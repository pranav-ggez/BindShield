from flask import Flask, request, jsonify
from sqlalchemy.orm import scoped_session, sessionmaker
from models import Base, Product

app = Flask(__name__)
session = scoped_session(sessionmaker())

def product_to_dict(p):
    return {"id": p.id, "name": p.name, "price": p.price,
            "stock": p.stock, "is_featured": p.is_featured}


@app.route("/products", methods=["POST"])
def create_product():
    data = request.get_json(force=True)
    p = Product(**{k: v for k, v in data.items() if hasattr(Product, k)})
    session.add(p)
    session.commit()
    return jsonify(product_to_dict(p)), 201


@app.route("/products/<int:product_id>", methods=["PUT"])
def update_product(product_id):
    p = session.get(Product, product_id)
    data = request.get_json(force=True)
    for key, value in data.items():
        if hasattr(p, key):
            setattr(p, key, value)
    session.commit()
    return jsonify(product_to_dict(p)), 200
