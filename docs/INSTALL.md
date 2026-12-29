# Installing SRCDS Turbo

Use **one package per server**. Choose the package for the dedicated server process on the host. A 64-bit desktop alone does not tell you which process is running.

| Server | Archive | Native file |
|---|---|---|
| Windows x64 | `SRCDSTurbo-win64.zip` | `gmsv_srcds_turbo_win64.dll` |
| Linux x86-64 | `SRCDSTurbo-linux64.zip` | `gmsv_srcds_turbo_linux64.dll` |

The Linux binary is an ELF library. Keep the `.dll` suffix used by the game loader. Check the [release notes](https://github.com/slpkbt/srcds-turbo/releases) for the tested builds. This package is server-side. Players install nothing.

## First installation

1. Stop SRCDS. Keep the server and management tools under the same operating system account.
2. Download the ZIP, its `.sha256` file and its `.sig` file from the same release. Keep their names unchanged. [Verify the download](UPDATES.md#verify-a-download) using a trusted copy of the manager.
3. Extract the ZIP **outside** the game directory and open a terminal in the extracted `SRCDSTurbo` folder. Replace `SERVER` below with the directory that contains `garrysmod`. On Linux use `python3` for Python 3.10 or newer.

```sh
python tools/manage.py install --root "SERVER"
```

The extracted installer checks the runtime files against the local manifest. This step needs only the Python standard library. Keep the extracted folder for maintenance.

Alternatively, the trusted manager can verify and install directly from a signed ZIP with the two files alongside it. This route needs `cryptography`.

```sh
python tools/manage.py install --root "SERVER" --archive "SRCDSTurbo-win64.zip"
```

### Manual installation without Python

After verifying the release, copy these two items while the server is stopped.

| From the extracted package | Destination inside the server |
|---|---|
| The entire `addon` directory, renamed to `srcds_turbo` | `garrysmod/addons/srcds_turbo/` |
| The platform DLL in `build/` | `garrysmod/lua/bin/` |

Create the `bin` folder if needed. The entry point should now be `garrysmod/addons/srcds_turbo/lua/autorun/server/srcds_turbo.lua`. Stop if a destination is already occupied. Manual installs have no manager state, so keep a backup and maintain them manually.

## Startup and settings

Start the dedicated server using its usual launcher. Load a map and wait for a few active ticks. Run `srcds_turbo_status` at the **server console**. Check that the reported version matches `VERSION` and that the expected modules are active. A missing or mismatched binary prevents activation. Confirm the server architecture, package version and both paths before restarting.

Review the [profiles, defaults and recovery steps](CONFIGURATION.md). On first use the server writes `garrysmod/data/srcds_turbo/config.json`. Keep a copy before editing. Set `"language": "ru"` for Russian server messages or `"language": "en"` for English. Use `srcds_turbo_reload` to apply configuration changes. If parsing fails, fix the JSON and reload. To regenerate defaults, stop SRCDS and move the configuration to a backup location before starting again.

| Server console command | Purpose |
|---|---|
| `srcds_turbo_status` | Check version, timing, queries and module status |
| `srcds_turbo_reload` | Reload settings and reset module state |
| `srcds_turbo_top` | Inspect tracked callbacks when the [profiler](PROFILER.md) is enabled |
| `srcds_turbo_undo` | Release active [PhysicsGuard](PHYSICS.md) changes |

The [local dashboard](DASHBOARD.md) is optional. The dedicated server can run without Python or a web browser.

## Removing the runtime

Stop SRCDS. For a managed install, run the following from the extracted package.

```sh
python tools/manage.py uninstall --root "SERVER"
```

The manager checks each owned file for local edits and saves a backup before removal. It leaves the configuration, logs, empty directories, backup snapshots and unrelated files in place. Use [rollback](UPDATES.md#rollback) to restore the most recent managed state.

For a manual install, move only the matching module and the files you copied from `addon/` out of the server tree. Keep any unrelated local files. After a fresh start the module should no longer print a startup line or register `srcds_turbo_status`.
