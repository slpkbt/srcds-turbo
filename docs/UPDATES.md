# Release checks, signatures and rollback

The server never contacts GitHub for updates. The operator chooses whether to check, download or apply a release. The manager cannot restart the game. Stop SRCDS before any install, update, uninstall or rollback. Use the same account that runs the server. Replace `SERVER` with the directory containing `garrysmod`.

## Verify a download

Use a copy of `tools/manage.py` that you already trust, such as the one from a previously verified release. On first install, establish trust in the manager and pinned key separately. An installer and key obtained solely from the ZIP being checked cannot establish its origin.

The release key is Ed25519. Its 32-byte public value in hexadecimal is

```text
6ed04fc8d396ff54a5997fb8bf5cb80a185edfbc449b420ec1e4fe31ac25bb4e
```

Place the ZIP, `.zip.sha256` and `.zip.sig` files together. Use the matching Linux filename and `python3` on Linux. Install [cryptography](https://cryptography.io/en/latest/hazmat/primitives/asymmetric/ed25519/) in the Python environment used for verification.

```sh
python -m pip install cryptography
python tools/manage.py verify --archive "SRCDSTurbo-win64.zip"
```

The detached signature is the 64-byte Ed25519 signature over the complete ZIP bytes. Verification checks the pinned key, the SHA-256 checksum and filename, the version and the runtime inventory. SHA-256 alone detects a changed download but does not authenticate the publisher. The manager never runs an installer from a downloaded update. It reads only the known runtime files from the authenticated archive.

## Release channels

```sh
python tools/manage.py check --root "SERVER"
python tools/manage.py check --root "SERVER" --channel preview
```

Both checks require an existing managed installation. The default channel includes stable releases only. Preview includes release candidates and stable versions, ordered numerically. An RC precedes the stable release with the same version number. Checks read up to 100 recent public [GitHub Releases](https://docs.github.com/en/rest/releases/releases#list-releases) without credentials. Drafts and unrecognized tags are ignored. A missing platform asset, API error or rate limit can prevent the check.

## Apply an update

After stopping the server, choose **one** route. The first command downloads the newest stable package. The second uses a specific local package and works offline. A local ZIP explicitly selects a version, including a signed RC.

```sh
python tools/manage.py update --root "SERVER"
python tools/manage.py update --root "SERVER" --archive "SRCDSTurbo-win64.zip"
```

Add `--channel preview` to the online command to include RC builds. Both routes require `cryptography`, a valid signature, newer version, host platform match and an unchanged managed installation. Missing or locally modified runtime files block replacement. Save local changes separately, restore the corresponding original runtime files from your verified package and retry.

The updater changes only the native module and the server addon. Use the new release's verified dashboard and tools separately. A future release that changes the file inventory or rotates the public key may require a fresh trusted manager. There is no automatic key rotation or downgrade.

## Rollback

```sh
python tools/manage.py rollback --root "SERVER"
```

Each managed replacement or removal creates a timestamped directory under `SERVER/.srcds-turbo/backups/` with the previous runtime files, their manifest and a copy of the configuration when present. Rollback selects the newest complete backup that differs from the installed manifest and verifies its local hashes. It restores the runtime, including after an uninstall. If a runtime is currently installed, it is backed up first. A second rollback can therefore switch back.

No command overwrites the active configuration. To recover earlier settings, save the current configuration separately, inspect the appropriate backup's `config.json`, then copy it to `garrysmod/data/srcds_turbo/config.json` while stopped. Restart manually and verify the version and module states with `srcds_turbo_status`.

## Operational limits

- Local manifests and backups are trusted operator files. Restrict write access to the server account. Snapshots are retained until the operator archives or removes them.
- With `psutil`, the manager checks for visible SRCDS executables in the selected tree. Without it, a fresh telemetry file blocks changes for ten seconds. Launchers, permissions, hibernation and disabled telemetry can hide a running instance. Always confirm the process stopped.
- The manager refuses linked installation subdirectories and unexpected files at managed destinations. Each file is staged and replaced separately. A handled write error triggers restoration of files already replaced. A power loss or a second disk error can still leave a partial install.
- After an interruption, keep SRCDS stopped. Check that no other manager is running before clearing a stale `.srcds-turbo/manager.lock`. Compare the runtime against the last complete snapshot and restore its files and manifest before starting the server.
