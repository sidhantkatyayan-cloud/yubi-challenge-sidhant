import argparse
import json
import os

from .runner import audit_file, render, run_eval


def main():
    ap = argparse.ArgumentParser(prog="vva")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("bench", help="generate labelled synthetic calls, audit, report metrics")
    b.add_argument("--calls", type=int, default=20000)
    b.add_argument("--seed", type=int, default=7)
    b.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    b.add_argument("--out", default="out")
    a = sub.add_parser("audit", help="audit a JSONL file of real transcripts")
    a.add_argument("--input", required=True)
    args = ap.parse_args()
    if args.cmd == "bench":
        rep = run_eval(args.calls, args.seed, args.workers)
        os.makedirs(args.out, exist_ok=True)
        with open(os.path.join(args.out, "report.json"), "w") as f:
            json.dump(rep, f, indent=2)
        print(render(rep))
    else:
        for v in audit_file(args.input):
            print(json.dumps(v, ensure_ascii=False))


main()
