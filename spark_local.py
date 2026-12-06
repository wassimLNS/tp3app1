"""Optional real Spark local-mode aggregation; no cluster is simulated by invented timings."""
import argparse
import json
import statistics
import time
from pathlib import Path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',default='results/synthetic.parquet')
    parser.add_argument('--partitions',nargs='+',type=int,default=[1,2,4,8,16])
    parser.add_argument('--workers',type=int,default=2)
    args=parser.parse_args()
    if not 1<=args.workers<=16 or any(not 1<=p<=64 for p in args.partitions): parser.error('workers: 1–16; partitions: 1–64')
    if not Path(args.input).is_file(): parser.error('Generate the input first with simulate.py')
    try:
        from pyspark.sql import SparkSession, functions as f
    except ImportError:
        parser.exit(2,'Optional dependency missing: install pyspark and Java 21, then rerun. No Spark measurements were produced.\n')
    spark=SparkSession.builder.master(f'local[{args.workers}]').appName('CryptHealth-local-research').config('spark.ui.enabled','false').config('spark.sql.adaptive.enabled','false').getOrCreate()
    results=[]
    try:
        original=spark.read.parquet(str(Path(args.input).resolve()))
        for partitions in args.partitions:
            # Preparation includes a real shuffle and is excluded from the cached job timings.
            start=time.perf_counter()
            frame=original.repartition(partitions).cache()
            count=frame.count()
            preparation=time.perf_counter()-start
            actual=frame.rdd.getNumPartitions()
            def aggregate(): return frame.groupBy('category').agg(f.count('*').alias('count'),f.avg('value').alias('mean')).collect()
            aggregate()
            times=[]
            for _ in range(3):
                start=time.perf_counter()
                aggregate()
                times.append(time.perf_counter()-start)
            results.append({'partitions':actual,'records':count,'preparation_seconds':preparation,'median_seconds':statistics.median(times),'runs_seconds':times})
            frame.unpersist()
    finally: spark.stop()
    path=Path('results/spark.json')
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps({'workers':args.workers,'mode':'Real Spark local mode; cached repartitioned input; shuffle preparation separately measured; no network cluster.','measurements':results},indent=2),encoding='utf-8')
    print(f'Spark measurements: {path.resolve()}')


if __name__=='__main__': main()
