"""Mutate in-memory copies only to check rejection of broken timing records."""
import json,sys
from pathlib import Path
from analyze import analyze

class MemoryPath:
    def __init__(self, path, records):
        self.parent=path.parent
        self.records=records
    def read_text(self, **kwargs):
        return "\n".join("[SSTCpp] "+json.dumps(row) for row in self.records)

for raw in sys.argv[1:]:
    path=Path(raw)
    analyze(path)
    records=[json.loads(line.partition(']')[2]) for line in path.read_text(errors='replace').splitlines()
             if line.startswith('[SSTCpp]')]
    cases=0
    for panel,key in [('post','commands'),('post','selected'),('post','ticks'),('post','last_tick'),
                      ('post','foreign'),('post','interleaved'),('post','missing'),('post','changed'),
                      ('post','backwards'),('post','limit'),('post','reentered'),('calls','P'),
                      ('orders',None),('edges',None)]:
        edited=json.loads(json.dumps(records))
        item=next(row for row in edited if row['panel']==panel)
        bucket=item.get('values',item)
        bucket[key or next(iter(bucket))]+=1
        try:analyze(MemoryPath(path,edited))
        except (ValueError,AssertionError):cases+=1
        else:raise ValueError('unexpected acceptance',panel,key)
    print('PASS',path.parent.name,cases,'invalid inputs rejected')
