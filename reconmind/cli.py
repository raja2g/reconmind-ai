from __future__ import annotations
import argparse
import json
from pathlib import Path
from . import db
from .domain import parse_table, normalize_frame
from .reconcile import execute
from .evaluation import evaluate_run
from .rag import HybridRetriever

def main():
    parser = argparse.ArgumentParser(description='ReconMind AI CLI')
    sub = parser.add_subparsers(dest='command',required=True)
    sub.add_parser('init-db')
    imp = sub.add_parser('import'); imp.add_argument('file')
    recon = sub.add_parser('reconcile'); recon.add_argument('--scenario',default=None)
    sub.add_parser('index-knowledge')
    ev = sub.add_parser('evaluate'); ev.add_argument('--truth',default='data/demo_ground_truth.json')
    args = parser.parse_args()
    if args.command == 'init-db': db.init_db(); print('Database ready')
    elif args.command == 'import': print(json.dumps(db.ingest(normalize_frame(parse_table(args.file)),Path(args.file).name),indent=2))
    elif args.command == 'reconcile': print(json.dumps(execute(args.scenario),indent=2))
    elif args.command == 'index-knowledge': print(HybridRetriever().index())
    elif args.command == 'evaluate': print(json.dumps(evaluate_run(Path(args.truth)),indent=2))

if __name__ == '__main__': main()
