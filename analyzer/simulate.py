"""Stage 4 for arbitrary code: confirmation against an in-memory copy of the API.

Nothing from the uploaded code is executed. The parsed handler rules (unsafe handlers
accept every model field, explicit handlers accept only the fields they name) and the
*_to_dict read serializers are used to build a small fake API, and the same
baseline / mutate / read-back sequence as the real HTTP stage is run against it.
"""
import ast

INJECT = {"role": "admin", "is_admin": True, "account_balance": 999999.0, "verified": True,
          "email": "attacker@evil.com", "username": "attacker", "password_hash": "PWNED_HASH",
          "order_status": "DELIVERED", "discount_percent": 100.0, "owner_id": 9999}
BASELINE = {"User": {"username": "baseline_user", "email": "baseline@example.com", "password_hash": "hash123"},
            "Order": {"item_name": "widget", "quantity": 1, "owner_id": 1}}


def extract_serializers(app_source):
    """{'user': [keys...]} from functions named <x>_to_dict."""
    out = {}
    for node in ast.parse(app_source).body:
        if isinstance(node, ast.FunctionDef) and node.name.endswith("_to_dict"):
            keys = []
            for sub in ast.walk(node):
                if isinstance(sub, ast.Dict):
                    keys += [k.value for k in sub.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)]
            out[node.name[: -len("_to_dict")].lower()] = keys
    return out


def _defaults(models, model):
    d = {"id": 1}
    for f in models[model]:
        if f in d:
            continue
        if f == "role": d[f] = "user"
        elif f == "order_status": d[f] = "PLACED"
        elif f.startswith("is_") or f.startswith("verified"): d[f] = False
        elif "balance" in f or "discount" in f: d[f] = 0.0
        elif f == "quantity": d[f] = 1
        else: d[f] = ""
    return d


class _Target:
    def __init__(self, models, routes, serializers):
        self.models, self.routes, self.ser = models, routes, serializers
        self.db, self.next_id = {}, {}

    def _h(self, route, method):
        return next(r for r in self.routes if r["route"] == route and method in r["methods"])

    def _rows(self, model):
        return self.db.setdefault(model, {1: _defaults(self.models, model)})

    def _view(self, model, row):
        visible = self.ser.get(model.lower(), self.models[model])
        return {k: row[k] for k in visible if k in row}

    def _accept(self, h, payload):
        wl = set(h["explicit_fields"]); fields = set(self.models[h["model"]])
        return {k: v for k, v in payload.items() if k in fields and (h["unsafe"] or k in wl)}

    def post(self, route, payload):
        h = self._h(route, "POST"); rows = self._rows(h["model"])
        nid = self.next_id[h["model"]] = self.next_id.get(h["model"], 1) + 1
        rows[nid] = {**_defaults(self.models, h["model"]), "id": nid, **self._accept(h, payload)}
        return self._view(h["model"], rows[nid])

    def put(self, route, rid, payload):
        h = self._h(route, "PUT"); rows = self._rows(h["model"])
        rows[rid].update(self._accept(h, payload))
        return self._view(h["model"], rows[rid])

    def get(self, model, rid):
        return self._view(model, self._rows(model)[rid])


def confirm_all(models, routes, serializers, candidates):
    results = []
    for c in candidates:
        t = _Target(models, routes, serializers)  # fresh state per candidate
        val = INJECT.get(c["field"], "INJECTED_TEST_VALUE")
        res = {**c, "confirmed": False, "evidence": None}
        if "POST" in c["methods"]:
            base = dict(BASELINE.get(c["model"], {})); mut = {**base, c["field"]: val}
            base_resp, mut_resp = t.post(c["route"], base), t.post(c["route"], mut)
            persisted = t.get(c["model"], mut_resp["id"])
            res["confirmed"] = c["field"] in persisted and persisted[c["field"]] == val
            res["evidence"] = {"request": mut, "response": mut_resp,
                               "response_after_followup_get": persisted, "baseline_response": base_resp}
        else:
            before = t.get(c["model"], 1); mut = {c["field"]: val}
            put_resp = t.put(c["route"], 1, mut); after = t.get(c["model"], 1)
            res["confirmed"] = c["field"] in after and after[c["field"]] == val
            res["evidence"] = {"request": mut, "response_after_put": put_resp,
                               "response_after_followup_get": after, "baseline_before": before}
        results.append(res)
    return results
