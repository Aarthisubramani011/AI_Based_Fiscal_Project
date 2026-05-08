import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Add backend to path
sys.path.append(str(Path(__file__).resolve().parent))

load_dotenv()

def test_web_fallback():
    from app.api.chat import _try_openai_web_search_answer
    
    print("Testing Web Search Fallback...")
    print(f"OPENAI_ENABLE_WEB_FALLBACK: {os.getenv('OPENAI_ENABLE_WEB_FALLBACK')}")
    
    query = "Who is the current prime minister of India?"
    print(f"Query: {query}")
    
    answer = _try_openai_web_search_answer(query)
    
    if answer:
        print("\nSUCCESS! Received answer from web:")
        print("-" * 40)
        print(answer)
        print("-" * 40)
    else:
        print("\nFAILED. No answer received. Check if OPENAI_ENABLE_WEB_FALLBACK=1 and your API key is valid.")
        print("Note: The /responses endpoint might require specific account permissions.")

if __name__ == "__main__":
    test_web_fallback()
