import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent / "src"))

from vva.runner import audit_file, render, run_eval

if __name__ == "__main__":
    print("=== 1. Auditing demo calls ===")
    for v in audit_file("demo_calls.jsonl"):
        print(json.dumps(v, ensure_ascii=False))

    print("\n=== 2. Benchmark: 100,000 labelled calls ===")
    print(render(run_eval(100_000, seed=7, workers=4)))