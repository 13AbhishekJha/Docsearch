"""
Entry point.

Run locally:
    python main.py

Run via gunicorn (production inside Docker):
    gunicorn -w 4 -b 0.0.0.0:8000 "main:app"
"""
import os
from app.factory import create_app

app = create_app()

if __name__ == "__main__":
    port  = int(os.getenv("PORT", 8000))
    debug = os.getenv("DEBUG", "false").lower() == "true"
    print(f"\n  DocSearch  →  http://localhost:{port}")
    print(f"  Master key →  {os.getenv('MASTER_API_KEY', 'master-key-change-in-prod')}\n")
    app.run(host="0.0.0.0", port=port, debug=debug)
