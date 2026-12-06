"""Chunked Parquet generator for report-scale runs (up to 10 million records)."""
import argparse
import json
import time
from pathlib import Path
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
from research import generate


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--records',type=int,default=10000)
    parser.add_argument('--seed',type=int,default=42)
    parser.add_argument('--distribution',choices=['zipf','uniform'],default='zipf')
    parser.add_argument('--values',choices=['lognormal','normal','uniform'],default='lognormal')
    parser.add_argument('--output',default='results/synthetic.parquet')
    args=parser.parse_args()
    if not 1<=args.records<=10000000: parser.error('records must be between 1 and 10,000,000')
    if not 0<=args.seed<2**32: parser.error('seed must fit an unsigned 32-bit integer')
    output=Path(args.output)
    output.parent.mkdir(parents=True,exist_ok=True)
    start=time.perf_counter()
    writer=None
    try:
        for index,offset in enumerate(range(0,args.records,1000000)):
            count=min(1000000,args.records-offset)
            table=generate(count,(args.seed+index)%(2**32),args.distribution,args.values)
            table=table.set_column(0,'identifier',pa.array(np.arange(offset+1,offset+count+1,dtype=np.int64)))
            if writer is None: writer=pq.ParquetWriter(output,table.schema,compression='snappy')
            writer.write_table(table,row_group_size=100000)
    finally:
        if writer: writer.close()
    summary={**vars(args),'seconds':round(time.perf_counter()-start,3),'parquet_bytes':output.stat().st_size,'chunk_records':1000000,'synthetic':True}
    output.with_suffix('.json').write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary,indent=2))


if __name__=='__main__': main()
