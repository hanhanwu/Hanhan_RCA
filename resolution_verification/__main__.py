import argparse
from failure_detection.llm import DeepInfra
from .run import run

parser = argparse.ArgumentParser()
parser.add_argument("--live", action="store_true", help="Request missing explanations from DeepInfra")
parser.add_argument("--limit", type=int, default=3, help="Maximum follow-up tests per case")
args = parser.parse_args()
run(DeepInfra() if args.live else None, limit=args.limit)
