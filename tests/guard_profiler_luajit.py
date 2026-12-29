"""Run the standalone GLua doubles on LuaJIT 2.1 with the optional lupa wheel."""

from pathlib import Path

from lupa.luajit21 import LuaRuntime


if __name__ == "__main__":
    for script in (Path("tests/guard.lua"), Path("tests/profiler.lua"), Path("tests/queries.lua"),
                   Path("bench/test_cancel.lua"), Path("bench/test_soak.lua")):
        LuaRuntime().execute(script.read_bytes(), name="@" + script.as_posix())
