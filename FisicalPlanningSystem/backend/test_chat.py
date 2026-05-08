import sys
from pathlib import Path
import pandas as pd
from unittest.mock import MagicMock, patch

# Add backend to path
sys.path.append(str(Path(__file__).resolve().parent))

from app.api.chat import _answer_stat_question, _get_df

def test_stat_questions():
    df = _get_df()
    
    # Test department count
    msg = "how many depts are there?"
    ans = _answer_stat_question(df, None, [], msg.lower())
    print(f"Query: {msg}")
    print(f"Answer: {ans}")
    assert "unique departments" in ans
    
    # Test forecast comparison
    # We need to find two real departments
    depts = df["department"].unique().tolist()
    if len(depts) >= 2:
        d1, d2 = depts[0], depts[1]
        msg = f"compare forecast for {d1} and {d2} in 2026"
        ans = _answer_stat_question(df, None, [2026], msg.lower())
        print(f"\nQuery: {msg}")
        print(f"Answer: {ans}")
        assert "Forecast Comparison" in ans
        assert d1 in ans
        assert d2 in ans

    # Test historical comparison
    if len(depts) >= 2:
        d1, d2 = depts[0], depts[1]
        msg = f"compare {d1} vs {d2} in 2023"
        ans = _answer_stat_question(df, None, [2023], msg.lower())
        print(f"\nQuery: {msg}")
        print(f"Answer: {ans}")
        assert "comparison" in ans
        assert d1 in ans
        assert d2 in ans

if __name__ == "__main__":
    try:
        test_stat_questions()
        print("\nAll tests passed!")
    except Exception as e:
        print(f"\nTest failed: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)
