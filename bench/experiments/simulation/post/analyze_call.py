"""Offline analyzer for the CPU windows from timestamps.lua."""
from collections import Counter
import json
from pathlib import Path
import sys

def analyze(path):
    data={}
    for line in path.read_text(encoding='utf-8',errors='replace').splitlines():
        if not line.startswith('[SSTCpp]'):continue
        row=json.loads(line.partition(']')[2])
        name=row.get('panel')
        if name in ('clock','post'):
            if name in data:raise ValueError('duplicate '+name)
            data[name]=row
        elif name in ('orders','calls','inclusive','edges','elapsed'):
            panel=data.setdefault(name,{})
            if set(panel)&row['values'].keys():raise ValueError('repeated keys')
            panel.update(row['values'])
    total,clock=data['post'],data['clock']
    assert total['boundary']=='hook.Call'
    assert total['ticks']==240 and total['last_tick']-total['first_tick']==239
    assert total['commands']==total['bots']*240
    assert total['selected']==total['rows']==total['commands']//total['stride']
    for key in ('changed','foreign','interleaved','missing','limit','backwards','reentered'):
        assert total[key]==0,(key,total[key])
    orders=data['orders']
    assert sum(orders.values())==total['selected']
    edges=Counter()
    calls=Counter()
    for seq,count in orders.items():
        stack=[]
        for key in seq:
            if key.isupper():
                calls[key]+=count
                stack.append(key)
            else:
                assert stack and stack.pop()==key.upper()
        assert not stack
        for k in range(len(seq)-1):edges[seq[k:k+2]]+=count
    assert edges==data['edges'] and calls==data['calls']
    assert all(calls[k]==total['selected'] for k in 'FPCU')
    assert set(edges)==set(data['elapsed']) and set(calls)==set(data['inclusive'])
    scale=1e3*total['stride']/total['ticks']
    overhead={k:round(clock[k]*1e6/clock['samples'],4) for k in ['read','empty','adjacent']}
    elapsed=data['elapsed']
    value=lambda t:round(scale*t,5)
    cpu=round(1e3*total['frame_cpu']/total['ticks'],5)
    row=dict(run=str(path.parent.name),cpu_ms=cpu,orders=orders,clock_us=overhead,
        callbacks_ms={k:value(v) for k,v in data['inclusive'].items()},
        adjacent_ms={k:value(v) for k,v in elapsed.items()},
        span_ms=value(sum(elapsed.values())-elapsed['Ff']))
    row['span_share']=round(row['span_ms']/cpu,5)
    return row
if __name__=='__main__':
    for p in sys.argv[1:]:print(json.dumps(analyze(Path(p)),sort_keys=True))
