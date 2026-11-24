"""Run the API:  python -m api            (http://127.0.0.1:8600, docs at /api/docs)

It listens on this computer only (127.0.0.1): the app has no login yet and serves confidential sales data, so it must not be
reachable from the network. One worker process, because the data tables are large and are shared between requests.
"""
import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run("api.main:app", host="127.0.0.1", port=int(os.environ.get("API_PORT", "8600")), workers=1,
                reload=os.environ.get("API_RELOAD") == "1", log_level="info")
