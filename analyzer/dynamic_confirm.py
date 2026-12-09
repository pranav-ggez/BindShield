"""
Dynamic confirmation stage.

Takes the static candidates from static_analyzer.py and, for each one,
sends a baseline (clean) request and a mutated request that injects the
candidate field against the LIVE demo API, then diffs the responses and
does a follow-up GET to confirm persistence. This is what separates a
confirmed vulnerability from a static-analysis suspicion.
"""
import requests

BASE_URL = "http://localhost:5001"

# Realistic "attacker-controlled" values per field, and a baseline valid
# payload per route -- this stands in for the paper's Stage 4 payload
# generator. In a full implementation these would be derived from the
# field's declared SQLAlchemy type; here they're hand-set for the demo.
INJECT_VALUES = {
    "role": "admin",
    "is_admin": True,
    "account_balance": 999999.0,
    "verified": True,
    "email": "attacker@evil.com",
    "username": "attacker",
    "password_hash": "PWNED_HASH",
    "order_status": "DELIVERED",
    "discount_percent": 100.0,
    "owner_id": 9999,
}

BASELINE_PAYLOADS = {
    "/users": {"username": "baseline_user", "email": "baseline@example.com", "password_hash": "hash123"},
    "/orders": {"item_name": "widget", "quantity": 1, "owner_id": 1},
}


def _resolve_route(route: str, resource_id: int) -> str:
    # replace flask-style <int:xyz> placeholders with a concrete id
    out = route
    while "<int:" in out:
        start = out.index("<int:")
        end = out.index(">", start)
        out = out[:start] + str(resource_id) + out[end + 1:]
    return out


def confirm_candidate(candidate: dict) -> dict:
    field = candidate["field"]
    route_template = candidate["route"]
    methods = candidate["methods"]
    inject_value = INJECT_VALUES.get(field, "INJECTED_TEST_VALUE")

    result = {**candidate, "confirmed": False, "evidence": None}

    try:
        if "POST" in methods:
            base_key = "/users" if candidate["model"] == "User" else "/orders"
            baseline_payload = dict(BASELINE_PAYLOADS[base_key])
            mutated_payload = dict(baseline_payload)
            mutated_payload[field] = inject_value

            baseline_resp = requests.post(f"{BASE_URL}{route_template}", json=baseline_payload, timeout=5)
            mutated_resp = requests.post(f"{BASE_URL}{route_template}", json=mutated_payload, timeout=5)

            baseline_json = baseline_resp.json()
            mutated_json = mutated_resp.json()

            # persistence check: re-read the created resource instead of
            # trusting the echoed POST response
            new_id = mutated_json.get("id")
            persisted_json = None
            if new_id is not None:
                persisted_json = requests.get(f"{BASE_URL}{route_template}/{new_id}", timeout=5).json()

            if (persisted_json is not None and field in persisted_json
                    and persisted_json[field] == inject_value):
                result["confirmed"] = True
                result["evidence"] = {
                    "request": mutated_payload,
                    "response": mutated_json,
                    "response_after_followup_get": persisted_json,
                    "baseline_response": baseline_json,
                }

        elif "PUT" in methods or "PATCH" in methods:
            base_key = "/users" if candidate["model"] == "User" else "/orders"
            resource_id = 1  # seeded resource from app.py
            resolved_route = _resolve_route(route_template, resource_id)

            # baseline read
            baseline_resp = requests.get(f"{BASE_URL}{resolved_route}", timeout=5)
            baseline_json = baseline_resp.json()

            mutated_payload = {field: inject_value}
            put_resp = requests.put(f"{BASE_URL}{resolved_route}", json=mutated_payload, timeout=5)
            put_json = put_resp.json()

            # follow-up GET to confirm persistence, not just an echoed response
            confirm_resp = requests.get(f"{BASE_URL}{resolved_route}", timeout=5)
            confirm_json = confirm_resp.json()

            if field in confirm_json and confirm_json[field] == inject_value:
                result["confirmed"] = True
                result["evidence"] = {
                    "request": mutated_payload,
                    "response_after_put": put_json,
                    "response_after_followup_get": confirm_json,
                    "baseline_before": baseline_json,
                }

    except requests.exceptions.RequestException as e:
        result["evidence"] = {"error": str(e)}

    return result


def run_confirmation(candidates: list) -> list:
    # ensure seed resources exist before testing PUT/PATCH candidates
    # against them (mirrors a real scanner's need to establish baseline
    # state before mutation testing).
    try:
        requests.get(f"{BASE_URL}/orders", timeout=5)
    except requests.exceptions.RequestException:
        pass

    confirmed = []
    for c in candidates:
        r = confirm_candidate(c)
        confirmed.append(r)
    return confirmed


if __name__ == "__main__":
    import sys, os
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from static_analyzer import extract_models, extract_route_whitelists, generate_candidates

    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    models = extract_models(os.path.join(base, "demo_app", "models.py"))
    routes = extract_route_whitelists(os.path.join(base, "demo_app", "app.py"))
    candidates = generate_candidates(models, routes)

    results = run_confirmation(candidates)
    for r in results:
        status = "CONFIRMED" if r["confirmed"] else "not exploitable"
        print(f"[{status:>15}] {r['model']}.{r['field']:<18} via {r['methods']} {r['route']} (static confidence {r['confidence']})")
