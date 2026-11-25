"""Run the app:  python -m api            (http://127.0.0.1:8600, API docs at /api/docs)

By default it listens on this computer only (127.0.0.1). A hosted copy sets HOST=0.0.0.0 and PORT (Render does this through
its start command) and should set APP_PASSWORD, so every visitor signs in first (api/auth.py). One worker process, because
the data tables are large and are shared between requests.
"""
import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run("api.main:app", host=os.environ.get("HOST", "127.0.0.1"), port=int(os.environ.get("PORT") or os.environ.get("API_PORT") or "8600"),
                workers=1, reload=os.environ.get("API_RELOAD") == "1", log_level="info", proxy_headers=True)
