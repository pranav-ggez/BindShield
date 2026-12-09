"""
Static analysis stage.

Two passes over real Python source, using the `ast` module (no regex):

  1. Model introspection  -- find every SQLAlchemy Column attribute
     declared on each model class in models.py.

  2. Whitelist extraction -- for each Flask route handler in app.py,
     determine which of those attributes the handler actually allows
     a client to set, by recognising three common real-world patterns:

       (a) constructor spread:     User(**{k: v for k, v in data.items() ...})
                                    or User(**data)              -> UNSAFE (no whitelist)
       (b) generic setattr loop:   for k, v in data.items(): setattr(obj, k, v)
                                    -> UNSAFE (no whitelist)
       (c) explicit assignment:    obj.field = data.get("field")
                                    or Model(field=data.get("field"), ...)
                                    -> SAFE, whitelist = the explicitly named fields

Candidates are fields on the model that are NOT covered by an explicit
whitelist for the handler that writes to that model, scored by the same
confidence heuristic used in the research proposal.
"""
import ast
import os


SENSITIVE_NAME_HINTS = ("role", "admin", "balance", "verified", "status",
                         "discount", "permission", "is_", "verified_at")


def _field_looks_sensitive(name: str) -> bool:
    lname = name.lower()
    return any(h in lname for h in SENSITIVE_NAME_HINTS)


# ---------------------------------------------------------------------
# Pass 1: model introspection
# ---------------------------------------------------------------------
def _read_source(path_or_source: str) -> str:
    """Accept either a file path or the source text itself."""
    if "\n" not in path_or_source and os.path.isfile(path_or_source):
        with open(path_or_source, encoding="utf8") as f:
            return f.read()
    return path_or_source


def extract_models(models_path: str) -> dict:
    """Return {ModelClassName: [field_names...]} from a SQLAlchemy models file."""
    tree = ast.parse(_read_source(models_path))

    models = {}
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        # only classes that inherit from Base (declarative SQLAlchemy models)
        base_names = [b.id for b in node.bases if isinstance(b, ast.Name)]
        if "Base" not in base_names:
            continue

        fields = []
        for stmt in node.body:
            # pattern: field_name = Column(...)
            if isinstance(stmt, ast.Assign) and len(stmt.targets) == 1:
                target = stmt.targets[0]
                if isinstance(target, ast.Name) and isinstance(stmt.value, ast.Call):
                    call = stmt.value
                    if isinstance(call.func, ast.Name) and call.func.id == "Column":
                        fields.append(target.id)
        if fields:
            models[node.name] = fields
    return models


# ---------------------------------------------------------------------
# Pass 2: whitelist extraction per route handler
# ---------------------------------------------------------------------
class _HandlerVisitor(ast.NodeVisitor):
    """Walks one function body and classifies how it writes to ORM objects."""

    def __init__(self):
        self.unsafe = False          # saw a spread or generic setattr loop
        self.explicit_fields = set() # fields written via explicit assignment
        self.model_constructed = None

    def visit_Call(self, node: ast.Call):
        # Model(**something) -- unpacking a dict directly into the constructor
        if isinstance(node.func, ast.Name):
            for kw in node.keywords:
                if kw.arg is None:  # this is the **kwargs form
                    self.unsafe = True
            for kw in node.keywords:
                if kw.arg is not None:
                    self.explicit_fields.add(kw.arg)
            if node.keywords and node.func.id[0].isupper():
                self.model_constructed = node.func.id
        self.generic_visit(node)

    def visit_For(self, node: ast.For):
        # for key, value in data.items(): setattr(obj, key, value)
        src_call = node.iter
        is_items_call = (
            isinstance(src_call, ast.Call)
            and isinstance(src_call.func, ast.Attribute)
            and src_call.func.attr == "items"
        )
        if is_items_call:
            for inner in ast.walk(node):
                if (isinstance(inner, ast.Call)
                        and isinstance(inner.func, ast.Name)
                        and inner.func.id == "setattr"):
                    self.unsafe = True
        self.generic_visit(node)

    def visit_Attribute(self, node: ast.Attribute):
        # obj.field = ...  (explicit assignment target)
        self.generic_visit(node)

    def visit_Assign(self, node: ast.Assign):
        for target in node.targets:
            if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
                self.explicit_fields.add(target.attr)
        self.generic_visit(node)


def extract_route_whitelists(app_path: str) -> list:
    """
    Return a list of dicts, one per route handler:
      {handler, route, methods, unsafe, explicit_fields, model_hint}
    """
    source = _read_source(app_path)
    tree = ast.parse(source)

    results = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.FunctionDef):
            continue

        route, methods = None, []
        for dec in node.decorator_list:
            if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute) \
                    and dec.func.attr == "route":
                if dec.args and isinstance(dec.args[0], ast.Constant):
                    route = dec.args[0].value
                for kw in dec.keywords:
                    if kw.arg == "methods" and isinstance(kw.value, ast.List):
                        methods = [e.value for e in kw.value.elts if isinstance(e, ast.Constant)]
        if route is None:
            continue

        visitor = _HandlerVisitor()
        visitor.visit(node)

        # infer which model this handler writes to, from a User(...)/Order(...)
        # constructor call OR from the variable's assigned class in a
        # `session.get(Model, id)` call.
        model_hint = visitor.model_constructed
        if model_hint is None:
            for inner in ast.walk(node):
                if (isinstance(inner, ast.Call) and isinstance(inner.func, ast.Attribute)
                        and inner.func.attr == "get"):
                    if len(inner.args) >= 1 and isinstance(inner.args[0], ast.Name):
                        model_hint = inner.args[0].id

        results.append({
            "handler": node.name,
            "route": route,
            "methods": methods or ["GET"],
            "unsafe": visitor.unsafe,
            "explicit_fields": sorted(visitor.explicit_fields),
            "model": model_hint,
        })
    return results


# ---------------------------------------------------------------------
# Candidate generation with confidence scoring
# ---------------------------------------------------------------------
def generate_candidates(models: dict, routes: list) -> list:
    """
    For each write-capable route (POST/PUT/PATCH), compute the set of
    model fields NOT covered by that handler's explicit whitelist, and
    score each as a mass-assignment candidate.
    """
    candidates = []
    write_methods = {"POST", "PUT", "PATCH"}

    for route in routes:
        if not (set(route["methods"]) & write_methods):
            continue
        model_name = route["model"]
        if model_name not in models:
            continue

        model_fields = set(models[model_name])
        whitelist = set(route["explicit_fields"])
        # id/created_at are structural, never expected to be client-set;
        # exclude them from candidate generation to avoid trivial noise.
        structural = {"id", "created_at"}
        exposed = model_fields - structural

        if route["unsafe"]:
            # constructor spread or setattr loop -- nothing is actually
            # enforced, so EVERY exposed model field is reachable from
            # client input, whether or not it also happens to appear in
            # an explicit assignment somewhere else in the handler.
            gap_fields = exposed
        else:
            # explicit-assignment handler: a field the code never assigns
            # from `data` is, by construction, safe -- it is simply not
            # reachable from client input. The only real risk here is a
            # field the developer DID choose to read from `data` (i.e. it
            # IS in the whitelist) that also looks sensitive by name --
            # that is a deliberate-but-likely-wrong exposure, not a gap.
            gap_fields = whitelist & {f for f in exposed if _field_looks_sensitive(f)}

        for field in sorted(gap_fields):
            confidence = 0.5
            reasons = ["on model, not enforced by an explicit whitelist" if not route["unsafe"]
                       else "handler uses unrestricted constructor spread / setattr loop"]
            if route["unsafe"]:
                confidence += 0.3
                reasons.append("no whitelist mechanism present in handler at all")
            else:
                confidence += 0.2
                reasons.append("field is explicitly read from client input despite sensitive name")
            if _field_looks_sensitive(field):
                confidence += 0.3
                reasons.append("field name matches sensitive-attribute heuristic")
            confidence = max(0.0, min(1.0, confidence))

            candidates.append({
                "model": model_name,
                "field": field,
                "route": route["route"],
                "methods": route["methods"],
                "handler": route["handler"],
                "confidence": round(confidence, 2),
                "reasons": reasons,
            })

    candidates.sort(key=lambda c: -c["confidence"])
    return candidates


if __name__ == "__main__":
    base = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    models = extract_models(os.path.join(base, "demo_app", "models.py"))
    routes = extract_route_whitelists(os.path.join(base, "demo_app", "app.py"))
    candidates = generate_candidates(models, routes)

    print(f"Models found: {list(models.keys())}")
    for name, fields in models.items():
        print(f"  {name}: {fields}")
    print()
    print(f"Write-capable routes analyzed: {len([r for r in routes if set(r['methods']) & {'POST','PUT','PATCH'}])}")
    print()
    print(f"{'FIELD':<20}{'MODEL':<10}{'ROUTE':<25}{'CONF':<8}REASON")
    for c in candidates:
        print(f"{c['field']:<20}{c['model']:<10}{c['route']:<25}{c['confidence']:<8}{c['reasons'][0]}")
