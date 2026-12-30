"""Offline checks using Lua 5.1 calls in a disposable VM from the installed Lua library."""
import ast
import ctypes as c
from hashlib import sha256
from pathlib import Path
import re,sys

here=Path(__file__).resolve().parent
repo=Path(sys.argv[1])
game=Path(sys.argv[2])
lib=game.parent/'bin/linux64/lua_shared.so'
lua=c.CDLL(str(lib),mode=c.RTLD_GLOBAL)
module=c.CDLL(str(here/'post.so'))
P=c.c_void_p
S=c.c_char_p
I=c.c_int
def bind(lib,name,r,*args):
    f=getattr(lib,name)
    f.restype=r
    f.argtypes=args
    return f
create=bind(lua,'luaL_newstate',P)
openlibs=bind(lua,'luaL_openlibs',None,P)
compile_=bind(lua,'luaL_loadbuffer',I,P,S,c.c_size_t,S)
pcall=bind(lua,'lua_pcall',I,P,I,I,I)
to_s=bind(lua,'lua_tolstring',S,P,I,P)
close=bind(lua,'lua_close',None,P)
module_open=bind(module,'gmod13_open',I,P)
module_close=bind(module,'gmod13_close',I,P)
def run(source,name='fixture'):
    data=source.encode()
    if "--verbose" in sys.argv:print(name,source[:40],flush=True)
    if compile_(L,data,len(data),('@'+name).encode()) or pcall(L,0,0,0):
        raise ValueError(name, to_s(L,-1,None))
def quote(text):
    return '[====['+text+']====]'
def glua(text):
    return text.replace('!=','~=').replace('!','not ').replace('&&',' and ').replace('||',' or ')
def orig(path):
    return (game/path).read_bytes().decode('utf8')
src=repo/'bench/experiments/direct/dispatch/test_animation.py'
tree=ast.parse(src.read_text(encoding='utf8'))
samples={s.targets[0].id:ast.literal_eval(s.value) for s in tree.body
         if isinstance(s,ast.Assign) and isinstance(s.targets[0],ast.Name)
         and s.targets[0].id in ['ANIM','PLAYER','MATH','ENGINE','MOCK']}
a,p,m=[samples[f] for f in ('ANIM','PLAYER','MATH')]
for mode in ('both','update','gesture'):
    L=create()
    assert L
    try:
        openlibs(L)
        module_open(L)
        run('assert(SSTPost and SSTPost.bind and SSTPost.rate); package.loaded.sstcpp=true;require=function(s)assert(s=="sstcpp")end')
        run(samples['ENGINE'])
        run('paths={} hashes={} file.Read=function(path) return paths[path] end util.SHA256=function(s)return hashes[s] end')
        for path in (a,p,m):
            data=orig(path)
            run('paths["'+path+'"]='+quote(data)+' hashes[paths["'+path+'"]]="'+sha256(data.encode()).hexdigest()+'"')
        run(glua('\n'.join(orig(p).splitlines()[:35])),p)
        for name in ('Approach','NormalizeAngle'):
            code=re.search(r'^function math\.'+name+r'\(.*?^end\b',orig(m),re.M|re.S)
            run(glua('\n'*orig(m)[:code.start()].count('\n')+code[0]),m)
        run(glua('\n'*196+'\n'.join(orig(a).splitlines()[196:280])),a)
        run((here/'prep.lua').read_text(encoding='utf8'),'prep.lua')
        run('standardMin,standardMax,standardApproach=math.min,math.max,math.Approach')
        run(samples['MOCK'])
        run('mode="'+mode+'"')
        run("print=function()end")
        run((here/'verify.lua').read_text(encoding='utf8'),'verify.lua')
        print(mode, "passed", flush=True)
    finally:
        module_close(L)
        close(L)
