import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Add backend to path
sys.path.append(str(Path(__file__).resolve().parent))

load_dotenv()

def test_openai_import():
    try:
        from openai import OpenAI
        client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        print("OpenAI client initialized successfully.")
        return True
    except Exception as e:
        print(f"Failed to initialize OpenAI client: {e}")
        return False

if __name__ == "__main__":
    if test_openai_import():
        print("Test passed!")
    else:
        sys.exit(1)
