# Changelog

## 1.0.0

First public release for x64 Garry’s Mod dedicated servers.

### Server runtime

- Added a C++20 binary module for Windows and Linux with a server-only GLua entry point and a version check.
- Added bounded, affinity-aware workers for spatial queries, checksums and snapshot file writes. Addons can cancel jobs and set expiry times. The game thread owns all callbacks.
- Added short-lived reuse of eligible class and player queries, a bounded compression cache and a fallback for detected HolyLib installations.
- Added a scoped Windows timer request. The engine tickrate, replication settings and slot limit remain under server control.
- Added Safe, Balanced, Performance, Diagnostics and Custom profiles, console commands and generated JSON configuration.

### Diagnostics and physics

- Added separate wall cadence and calling-thread CPU measurements with a local read-only dashboard in English and Russian.
- Added an opt-in GLua hook profiler, physics timing, event logs and a benchmark results view.
- Added PhysicsGuard with observation by default, warning thresholds, explicit exceptions, optional temporary damping and manual undo.

### Reliability

- Made lookup results caller-owned and bounded the lifetime of saved entity lists.
- Preserved spatial query boundaries and deterministic distance ties across tree partitions.
- Fixed cancellation accounting and stale callback delivery during cleanup, shutdown and nested Lua refresh.
- Protected held and constrained props during guard response. Verify body identity and damping ownership before restoration.
- Added failure handling for unavailable workers, unavailable snapshot mounts and invalid settings.
- Added checks to keep managed updates from replacing locally modified runtime files. Partial replacements are restored on handled write errors.

### Distribution and verification

- Added reproducible build commands, CI for both platforms, signed platform archives, SHA-256 sidecars and operator-controlled GitHub release checks.
- Added offline installation, backups, rollback and uninstall, plus manual installation instructions.
- Added a dedicated-server test runner with a neutral timing probe, raw trace validation, comparative reports and reproducible charts.

See [compatibility](docs/COMPATIBILITY.md) for the tested scope and [benchmarks](BENCHMARKS.md) for results, regressions and measurement limits.
