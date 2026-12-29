# Building from source

Release builds use [Zig 0.17.1](https://ziglang.org/download/) as a C++20 cross compiler and Python 3.10 or newer. The compiler supplies the C++ runtime. There is no SDK checkout or separate Lua installation in the native build. Run these commands at the repository root.

```sh
zig version
python tools/build.py
python tools/build.py --tests
```

On Windows run `build\native_tests.exe`. On Linux run `./build/native_tests`. To build only one target pass `--target win64` or `--target linux64`. The two release files are `build/gmsv_srcds_turbo_win64.dll` (PE x64) and `build/gmsv_srcds_turbo_linux64.dll` (ELF x86-64, glibc 2.28 target). Keep the suffix on Linux.

## Alternative local build

CMake 3.20+ and a C++20 toolchain can build for the current host. A recent Windows SDK is needed on Windows. The resulting package depends on that toolchain's runtime libraries.

```sh
cmake -S . -B build-cmake -DCMAKE_BUILD_TYPE=Release
cmake --build build-cmake --config Release
ctest --test-dir build-cmake -C Release --output-on-failure
```

Multi-configuration generators usually place the files in a `Release` subdirectory. For distribution builds use the pinned Zig workflow above.

## Offline checks

```sh
python -m pip install psutil lupa cryptography
python -B tests/guard_profiler_luajit.py
python -B tests/test_manage.py
python -B dashboard/test_monitor.py
python -B bench/test_run.py
python -B bench/test_publish.py
python -B bench/test_density.py
python -B bench/test_pool_report.py
```

The native executable checks spatial answers against a brute-force reference, including repeated coordinates and ties. It also tests rejection, restart under load, FIFO delivery, checksums, telemetry failure and measurement windows. The LuaJIT tests exercise hook lifecycle, PhysicsGuard and cancellation with substituted engine objects. Live game tests are separate.

## Make an unsigned local package

```sh
python tools/package.py --platform all --build build --out dist
```

The packager uses a fixed allowlist, entry order, timestamps and file modes. To compare builds, use `python tools/build.py --out build-repeat`, then package again with `--build build-repeat --out dist-repeat`. Compare SHA-256 for the same target on the same host. The public updater rejects unsigned downloads. Use the manual installation procedure for your own builds and keep them separate from managed releases.

## Live checks

Use a disposable dedicated server with no public listing and a copied game directory. Follow [installation](INSTALL.md) and [the benchmark guide](../bench/README.md). For the dedicated module smoke test, copy [server_smoke.lua](../tests/server_smoke.lua) into the disposable server's `garrysmod/lua/autorun/server/` directory. Use Sandbox, no players, at least one worker, `sv_lan 1`, `sv_hibernate_think 1` and a loopback IP. Look for a fresh `[SRCDS Turbo] PASS` line and `garrysmod/data/srcds_turbo/smoke.txt`. Move the test file out before measuring performance. It creates a temporary prop and intentionally fills the queue once.

In a separate empty session, install [guard_live.lua](../tests/guard_live.lua) in the same location instead of the smoke test. Wait for `[guardtest] PASS` in the console and check `garrysmod/data/srcds_guardtest.txt`. This test spawns real props, observes VPhysics and checks callback replacement. It supplies controlled overload signals to a separate controller and verifies damping and undo on real bodies. Stop the process normally afterwards. Do not reuse this Lua state for gameplay.
