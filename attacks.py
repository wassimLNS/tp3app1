import argparse
import json
from pathlib import Path
from research import security_experiments


def main():
    parser=argparse.ArgumentParser(description='Run controlled security experiments on synthetic data.')
    parser.add_argument('--records',type=int,default=10000)
    parser.add_argument('--seed',type=int,default=42)
    parser.add_argument('--output',default='results/attacks.json')
    args=parser.parse_args()
    if not 100<=args.records<=1000000: parser.error('records must be between 100 and 1,000,000')
    if not 0<=args.seed<2**32: parser.error('seed must fit an unsigned 32-bit integer')
    result=security_experiments(args.seed,args.records)
    path=Path(args.output)
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(f'Completed synthetic experiments. Results: {path.resolve()}')


if __name__=='__main__': main()
