import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Add backend to path
sys.path.append(str(Path(__file__).resolve().parent))

load_dotenv()

def test_gemini():
    try:
        from google import genai
        from google.genai import types
    except ImportError:
        print("google-genai not installed.")
        return

    api_key = os.getenv("GEMINI_API_KEY")
    if not api_key:
        print("GEMINI_API_KEY not found in .env")
        return

    print(f"Testing Gemini API with key: {api_key[:5]}...{api_key[-5:]}")
    client = genai.Client(api_key=api_key)
    
    try:
        print("Testing standard generation...")
        response = client.models.generate_content(
            model="gemini-flash-latest",
            contents="Hello, are you working?"
        )
        print("\nSUCCESS! Gemini response:")
        print("-" * 40)
        print(response.text)
        print("-" * 40)
        
        print("\nTesting Google Search grounding...")
        response_search = client.models.generate_content(
            model="gemini-flash-latest",
            contents="Who is the current prime minister of India?",
            config=types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())]
            )
        )
        print("\nGrounding Response:")
        print(response_search.text)
        
    except Exception as e:
        print(f"\nFAILED. Gemini Error: {e}")

if __name__ == "__main__":
    test_gemini()
