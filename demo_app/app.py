"""
Demo REST API used as the scan target. Mirrors realistic, common mistakes
seen in production Flask/SQLAlchemy backends -- some endpoints are
vulnerable to mass assignment, some are properly whitelisted. The static
+ dynamic analyzer in ../analyzer/ is what tells them apart automatically.
"""
import os
from flask import Flask, request, jsonify
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, scoped_session
from models import Base, User, Order

app = Flask(__name__)

DB_PATH = os.path.join(os.path.dirname(__file__), "demo.db")
if os.path.exists(DB_PATH):
    os.remove(DB_PATH)

engine = create_engine(f"sqlite:///{DB_PATH}", connect_args={"check_same_thread": False})
Base.metadata.create_all(engine)
session = scoped_session(sessionmaker(bind=engine))


@app.teardown_appcontext
def remove_session(exception=None):
    # critical for a scoped_session: without this, the identity map can
    # return stale cached objects across requests instead of re-querying,
    # which produces nondeterministic results under rapid sequential
    # scanning -- exactly the kind of infra bug a real scanner must not
    # mistake for "not exploitable".
    session.remove()

# seed one baseline user/order so GET endpoints have something to return
_seed_user = User(username="seed", email="seed@example.com", password_hash="x")
session.add(_seed_user)
session.commit()


def user_to_dict(u):
    return {
        "id": u.id, "username": u.username, "email": u.email,
        "role": u.role, "is_admin": u.is_admin,
        "account_balance": u.account_balance, "verified": u.verified,
    }


def order_to_dict(o):
    return {
        "id": o.id, "item_name": o.item_name, "quantity": o.quantity,
        "owner_id": o.owner_id, "order_status": o.order_status,
        "discount_percent": o.discount_percent,
    }


# ---------------------------------------------------------------------
# VULNERABLE: entire request body spread directly onto the ORM model.
# Classic mass assignment -- role/is_admin/account_balance/verified are
# all model attributes, so a caller who adds them to the JSON body gets
# them written straight into the database.
# ---------------------------------------------------------------------
@app.route("/users", methods=["POST"])
def create_user():
    data = request.get_json(force=True)
    user = User(**{k: v for k, v in data.items() if hasattr(User, k)})
    session.add(user)
    session.commit()
    return jsonify(user_to_dict(user)), 201


# ---------------------------------------------------------------------
# VULNERABLE (different pattern): a generic "update whatever was sent"
# loop. Very common in hand-rolled PATCH/PUT handlers written before a
# whitelist was added elsewhere in the codebase.
# ---------------------------------------------------------------------
@app.route("/users/<int:user_id>", methods=["PUT"])
def update_user(user_id):
    user = session.get(User, user_id)
    if not user:
        return jsonify({"error": "not found"}), 404
    data = request.get_json(force=True)
    for key, value in data.items():
        if hasattr(user, key):
            setattr(user, key, value)
    session.commit()
    return jsonify(user_to_dict(user)), 200


@app.route("/users/<int:user_id>", methods=["GET"])
def get_user(user_id):
    user = session.get(User, user_id)
    if not user:
        return jsonify({"error": "not found"}), 404
    return jsonify(user_to_dict(user)), 200


# ---------------------------------------------------------------------
# SAFE: explicit whitelist via dict literal. Only name/quantity/owner_id
# are ever read from the request body -- order_status and
# discount_percent are set by server-side defaults only.
# ---------------------------------------------------------------------
@app.route("/orders", methods=["POST"])
def create_order():
    data = request.get_json(force=True)
    order = Order(
        item_name=data.get("item_name"),
        quantity=data.get("quantity", 1),
        owner_id=data.get("owner_id"),
    )
    session.add(order)
    session.commit()
    return jsonify(order_to_dict(order)), 201


# ---------------------------------------------------------------------
# VULNERABLE: whitelist exists but is incomplete -- discount_percent was
# added to the model later and a developer forgot to leave it out here.
# ---------------------------------------------------------------------
@app.route("/orders/<int:order_id>", methods=["PUT"])
def update_order(order_id):
    order = session.get(Order, order_id)
    if not order:
        return jsonify({"error": "not found"}), 404
    data = request.get_json(force=True)
    order.item_name = data.get("item_name", order.item_name)
    order.quantity = data.get("quantity", order.quantity)
    order.order_status = data.get("order_status", order.order_status)
    order.discount_percent = data.get("discount_percent", order.discount_percent)
    session.commit()
    return jsonify(order_to_dict(order)), 200


@app.route("/orders/<int:order_id>", methods=["GET"])
def get_order(order_id):
    order = session.get(Order, order_id)
    if not order:
        return jsonify({"error": "not found"}), 404
    return jsonify(order_to_dict(order)), 200


@app.route("/orders", methods=["GET"])
def seed_order():
    # convenience: create + return a fresh order id 1 for the demo/tests
    o = session.get(Order, 1)
    if not o:
        o = Order(item_name="widget", quantity=1, owner_id=_seed_user.id)
        session.add(o)
        session.commit()
    return jsonify(order_to_dict(o)), 200


if __name__ == "__main__":
    app.run(port=5001, debug=False)
