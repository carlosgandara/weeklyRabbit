import os
from pathlib import Path
from dotenv import load_dotenv


def load_local():
    if not os.getenv("DATABASE_URL") and not os.getenv("REQUIRE_EXISTING_DATABASE"):
        load_dotenv(Path(__file__).with_name(".env"), interpolate=False)
