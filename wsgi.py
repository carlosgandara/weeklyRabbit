import os
if os.getenv("REQUIRE_EXISTING_DATABASE") != "1":
    raise RuntimeError("Require initialized storage for hosted deployment")
from app import app
