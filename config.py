import os
from dotenv import load_dotenv

load_dotenv()

BASE_URL = os.getenv("VECTOR_SEARCH_BASE_URL", "http://localhost:4000")
EMAIL    = os.getenv("DEMO_EMAIL", "demo@example.com")
PASSWORD = os.getenv("DEMO_PASSWORD", "Demo@12345")
