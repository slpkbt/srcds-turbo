"""Read explicitly named JSON tracepilot logs, without running a server."""
import argparse,json,math
from pathlib import Path
def read(path):
    data={}
    for line in path.read_text(encoding='utf-8',errors='replace').splitlines():
        if not line.startswith('[SSTCpp]'):continue
        obj=json.loads(line.partition(']')[2])
        key=obj.get('panel')
        if key not in ['summary','raw','list']:continue
        if key in data:raise ValueError('duplicate panel in '+str(path))
        data[key]=obj
    s,r,l=(data[k] for k in ('summary','raw','list'))
    if s['status'] not in ('equal','mismatch') or s['samples']<1 or s['skips']!=0:raise ValueError('invalid activity')
    assert s['rays']==s['bots']*s['samples']*s['sweeps']==s['actors']*s['sweeps']
    assert s['raw']==sum(r[k] for k in ('both_hit','both_miss','list_miss','direct_miss'))
    assert s['raw']==sum(l['raw'+str(i)] for i in range(1,7))
    assert r['list_miss']==sum(l['miss'+str(i)] for i in range(1,7))
    assert s['hits']-s['list_hits']==r['list_miss']-r['direct_miss']
    assert s['retries']>=s['list_hits']
    assert s['mismatches']>=s['repeat_disagrees']
    assert r['starts']>=r['exit'] and r['ends']>=r['entry']
    for key in ('direct','list'):
        assert abs(s[key+'_first_us']+s[key+'_second_us']-s[key+'_us'])<=.16
    return {'run':path.name,'status':s['status'],'mode':s['mode'],'sweeps':s['sweeps'],'rays':s['rays'],
            'actors':s['bots'],'samples':s['samples'],'retries':s['retries'],'before':s['raw'],'after':s['mismatches'],
            'direct_us_batch':round(s['direct_us']/s['samples'],2),'candidate_us_batch':round(s['list_us']/s['samples'],2),
            'ratio':round(s['direct_us']/s['list_us'],4),'miss_direct':r['direct_miss'],'miss_list':r['list_miss'],
            'start_shift':r['starts'],'left_explained':r['exit'],'end_shift':r['ends'],'entry_explained':r['entry'],
            'list_miss_with_others':l['misses_with_other'],'list_miss_many_leaves':l['misses_many_leaves']}
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('paths',nargs='+',type=Path)
    args=cli.parse_args()
    for p in args.paths: print(json.dumps(read(p),ensure_ascii=False))
