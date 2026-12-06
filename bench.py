import argparse
import json
from pathlib import Path
from research import benchmark


def main():
    parser=argparse.ArgumentParser(description='Measure local encryption, hashing and key-management performance.')
    parser.add_argument('--mib',type=int,default=64)
    parser.add_argument('--output',default='results/benchmark.json')
    args=parser.parse_args()
    if not 1<=args.mib<=256: parser.error('mib must be between 1 and 256')
    result=benchmark(args.mib)
    path=Path(args.output)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(f'Measured {len(result["rows"])} ciphers. Results: {path.resolve()}')


if __name__=='__main__': main()
