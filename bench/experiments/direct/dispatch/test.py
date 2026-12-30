"""Test dispatch using the installed hook module and chat logic, with a mock engine."""
from pathlib import Path
import hashlib
import sys

from lupa.luajit21 import LuaRuntime

here=Path(__file__).parent
game=Path(sys.argv[1])
hook_path="lua/includes/modules/hook.lua"
chat_path="gamemodes/darkrp/gamemode/modules/chat/sv_chat.lua"
files={p:(game/p).read_bytes().decode("utf8") for p in (hook_path,chat_path)}
def convert(src):
    return src.replace("!=","~=").replace("!","not ").replace("&&"," and ").replace("||"," or ")
vm=LuaRuntime(unpack_returned_tuples=True)
vm.globals().readSource=lambda name:files[name]
vm.globals().sha=lambda src:hashlib.sha256(src.encode()).hexdigest()
vm.globals().convert=convert
vm.execute("""
SERVER,CLIENT=true,false
mode="sandbox"
engine={ActiveGamemode=function()return mode end}
file={Read=function(name,scope)assert(scope=="GAME") return readSource(name) end}
util={SHA256=function(txt)return sha(txt) end}
function CompileString(src,title)
    local f,err=loadstring(convert(src),title)
    if not f then print(err) end
    return f or err
end
function isstring(v)return type(v)=="string" end
function isfunction(v)return type(v)=="function" end
function isnumber(v)return type(v)=="number" end
function isbool(v)return type(v)=="boolean" end
function IsValid(v)return type(v)=="table" and not rawget(v,"invalid") end
function ErrorNoHaltWithStack(msg)error(msg)end
GM={Config={deadtalk=true,alltalk=false,talkDistance=150,chatCommandPrefix="/"}}
GAMEMODE=GM
gmod={GetGamemode=function()return GM end}
""")
vm.execute(convert(files[hook_path]),name="@"+hook_path)
def run(p):vm.execute((here/p).read_text(encoding="utf8"),name="@"+p)
run("hooksites.lua")
run("test_hooks.lua")
vm.execute('mode="darkrp" DarkRP={}')
# Keep original line numbers, names and closures. No game starts or external actions.
vm.execute('\n'.join(files[chat_path].splitlines()[:156]),name="@"+chat_path)
run("test_darkrp.lua")
