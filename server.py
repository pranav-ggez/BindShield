"""MassGuard web app.   Run:  python server.py   then open http://127.0.0.1:5000

/api/scan       static analysis (ast) of the code you send + simulated confirmation
/api/scan-demo  static analysis of demo_app/ + REAL HTTP confirmation against the live demo API
"""
import os, sys
from flask import Flask, jsonify, request, render_template

BASE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(BASE, "analyzer"))
from static_analyzer import extract_models, extract_route_whitelists, generate_candidates
from simulate import extract_serializers, confirm_all

app = Flask(__name__, template_folder=os.path.join(BASE, "templates"))
app.config["MAX_CONTENT_LENGTH"] = 512 * 1024


def _report(models, routes, results, mode):
    return {"mode": mode, "models": models, "routes": routes,
            "results": results,
            "summary": {"candidates": len(results),
                        "confirmed": sum(r["confirmed"] for r in results),
                        "unconfirmed": sum(not r["confirmed"] for r in results)}}


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/samples")
def samples():
    d = os.path.join(BASE, "samples"); out = []
    for name in sorted(os.listdir(d), key=lambda n: int(n.replace("sample", "") or 0)):
        p = os.path.join(d, name)
        if os.path.isdir(p):
            out.append({"name": name.replace("sample", "Sample "),
                        "models": open(os.path.join(p, "models.py"), encoding="utf8").read(),
                        "app": open(os.path.join(p, "app.py"), encoding="utf8").read()})
    return jsonify(out)


@app.route("/api/demo-source")
def demo_source():
    d = os.path.join(BASE, "demo_app")
    return jsonify({"models": open(os.path.join(d, "models.py"), encoding="utf8").read(),
                    "app": open(os.path.join(d, "app.py"), encoding="utf8").read()})


@app.route("/api/scan", methods=["POST"])
def scan():
    data = request.get_json(silent=True) or {}
    models_src, app_src = data.get("models", ""), data.get("app", "")
    try:
        models = extract_models(models_src)
        routes = extract_route_whitelists(app_src)
        if not models:
            return jsonify({"error": "No SQLAlchemy models found. A model is a class that inherits from Base and declares fields with Column(...)."}), 400
        cands = generate_candidates(models, routes)
        results = confirm_all(models, routes, extract_serializers(app_src), cands)
    except SyntaxError as e:
        return jsonify({"error": f"Python syntax error on line {e.lineno}: {e.msg}. Check that the full file was pasted."}), 400
    return jsonify(_report(models, routes, results, "simulated"))


@app.route("/api/scan-demo", methods=["POST"])
def scan_demo():
    from demo_runner import ensure_demo_running        # starts demo API on :5001 if needed
    from dynamic_confirm import run_confirmation   # real HTTP requests
    d = os.path.join(BASE, "demo_app")
    models = extract_models(os.path.join(d, "models.py"))
    routes = extract_route_whitelists(os.path.join(d, "app.py"))
    cands = generate_candidates(models, routes)
    ensure_demo_running()
    results = run_confirmation(cands)
    return jsonify(_report(models, routes, results, "real_http"))


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)
