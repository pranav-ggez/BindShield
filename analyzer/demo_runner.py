import os, sys, time, threading, requests

DEMO_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "demo_app")
URL = "http://localhost:5001"


def ensure_demo_running():
    """Start demo_app on :5001 in a background thread if it is not already up."""
    try:
        requests.get(URL + "/orders", timeout=1); return
    except requests.exceptions.RequestException:
        pass
    sys.path.insert(0, DEMO_DIR)
    import app as demo                      # demo_app/app.py (recreates demo.db)
    threading.Thread(target=lambda: demo.app.run(port=5001, debug=False, use_reloader=False), daemon=True).start()
    for _ in range(30):
        try:
            requests.get(URL + "/orders", timeout=1); return
        except requests.exceptions.RequestException:
            time.sleep(0.2)
    raise RuntimeError("demo API did not start on port 5001 (is the port busy?)")
