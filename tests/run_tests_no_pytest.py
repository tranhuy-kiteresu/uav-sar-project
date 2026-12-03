"""Chạy test khi chưa cài pytest: python tests/run_tests_no_pytest.py"""
import math 
import sys, importlib, inspect
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
fails = n = 0
for mod in ("test_grid_map", "test_uav_model"):
    m = importlib.import_module(mod)
    for name, fn in inspect.getmembers(m, inspect.isfunction):
        if name.startswith("test_"):
            n += 1
            try:
                fn(); print("PASS", mod, name)
            except Exception as e:
                fails += 1; print("FAIL", mod, name, repr(e))
print(f"{n - fails}/{n} passed"); sys.exit(1 if fails else 0)
