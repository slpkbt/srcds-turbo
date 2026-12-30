"""Artificial scheduler observations. No target process and no kernel perf access."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from schedwatch import Switches, analyze

# Verified sleep, preemption, ambiguous wait, ordinary futex, unknown initial wait.
windows=[(0,100,False),(200,300,True),(400,500,False),(600,700,False),(800,900,None)]
records=[(10,11,"nanosleep"),(80,81,"nanosleep"),(210,211,"nanosleep"),(280,281,"nanosleep"),
         (410,411,"futex"),(440,441,"nanosleep"),(480,481,"nanosleep"),(610,611,"futex"),
         (810,811,"nanosleep"),(899,901,"nanosleep")]
stats=analyze(records,windows,1000,1)
assert stats["witnessed_nanosleep_interior_ms"]==0.000069
assert stats["nanosleep_point_estimate_ms"]==0.0001
assert stats["elapsed_minus_witnessed_nanosleep_ms"]==0.000931
assert stats["elapsed_minus_nanosleep_proxy_ms"]==0.0009
assert stats["nanosleep_cap_applied"]
assert stats["wchan"]["futex"]==2
assert stats["wchan"]["unknown_switch"]==1
try:analyze([],windows,1000,1)
except ValueError:pass
else:raise AssertionError("Empty poll set accepted")
disabled=object.__new__(Switches)
disabled.problem="disabled"
try:disabled.read(0,1000)
except ValueError:pass
else:raise AssertionError("Missing perf support silently accepted")
print("PASS mixed waits, preemption, unknown and boundary samples, empty observation, unavailable perf")
