"""Write the API's OpenAPI schema to web/openapi.json (the frontend generates its types from it).

    python -m api.openapi          # or, from web/:  npm run gen:api
"""

import json
from pathlib import Path

from api.main import app

OUT = Path(__file__).parent.parent / "web" / "openapi.json"

if __name__ == "__main__":
    OUT.write_text(json.dumps(app.openapi(), indent=1) + "\n")
    print(f"Wrote {OUT.relative_to(Path.cwd()) if OUT.is_relative_to(Path.cwd()) else OUT}")
