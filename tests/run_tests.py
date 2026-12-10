"""Dependency-free test runner: `python tests/run_tests.py` (use `pytest -q` if you have pytest)."""
import importlib
import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
failed = passed = 0
for mod in ("test_pipeline", "test_live_pipeline", "test_data_integrity", "test_chatbot"):
    m = importlib.import_module(mod)
    for name in sorted(n for n in dir(m) if n.startswith("test_")):
        try:
            getattr(m, name)()
            passed += 1
            print("PASS", mod, name)
        except Exception:
            failed += 1
            print("FAIL", mod, name)
            traceback.print_exc()
print(f"\n{passed} passed, {failed} failed")
sys.exit(1 if failed else 0)
