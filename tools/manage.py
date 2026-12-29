"""Install SRCDS Turbo while the server is offline. No command starts or stops SRCDS."""
import argparse
import hashlib
import io
import json
import os
import re
import stat
import sys
import tempfile
import time
import urllib.request
import zipfile
from contextlib import contextmanager
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1]
REPO = "slpkbt/srcds-turbo"
PUBLIC_KEY = bytes.fromhex("6ed04fc8d396ff54a5997fb8bf5cb80a185edfbc449b420ec1e4fe31ac25bb4e")
PLATFORMS = ("win64", "linux64")
ENTRY = "addon/lua/autorun/server/srcds_turbo.lua"
ADDON = (ENTRY, "addon/lua/srcds_turbo/guard.lua", "addon/lua/srcds_turbo/profiler.lua",
         "addon/lua/srcds_turbo/queries.lua")
CONFIG = "garrysmod/data/srcds_turbo/config.json"
LIMIT = 32 * 1024 * 1024
VERSION = re.compile(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)(?:-rc\.([1-9]\d*))?", re.ASCII)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def rank(version):
    found = VERSION.fullmatch(version) if isinstance(version, str) else None
    require(found, "Expected a release version or x.y.z-rc.N")
    major, minor, patch, rc = found.groups()
    return int(major), int(minor), int(patch), rc is None, int(rc or 0)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def payload(platform):
    require(platform in PLATFORMS, "Unsupported target platform")
    binary = f"gmsv_srcds_turbo_{platform}.dll"
    paths = {name: "garrysmod/addons/srcds_turbo/" + name[len("addon/"):] for name in ADDON}
    paths["build/" + binary] = "garrysmod/lua/bin/" + binary
    return paths


def name_for(platform):
    return f"SRCDSTurbo-{platform}.zip"


def describe(version, platform, files):
    rank(version)
    require(files.keys() == payload(platform).keys(), "Incomplete runtime payload")
    return {"platform": platform, "version": version,
            "files": {name: digest(content) for name, content in files.items()}}


def validate(record):
    require(isinstance(record, dict), "Invalid installation record")
    rank(record.get("version"))
    expected = payload(record.get("platform"))
    hashes = record.get("files")
    require(isinstance(hashes, dict) and hashes.keys() == expected.keys(), "Invalid file inventory")
    return record


def read_runtime(record, read):
    validate(record)
    files = {k: read(k) for k in payload(record["platform"])}
    require(all(files.values()), "Empty runtime file")
    require(describe(record["version"], record["platform"], files) == record,
            "File checksum mismatch. Preserve local edits and restore the original files first.")
    return record, files


def verify(data, checksum, signature):
    """Use the public key in this trusted copy, never one supplied by the download."""
    try:
        from cryptography.exceptions import InvalidSignature
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    except ImportError as exc:
        raise ValueError("Install cryptography for signature verification") from exc
    require(len(data) <= LIMIT and len(signature) == 64, "Invalid archive or signature size")
    try:
        Ed25519PublicKey.from_public_bytes(PUBLIC_KEY).verify(signature, data)
    except InvalidSignature as exc:
        raise ValueError("Invalid Ed25519 signature") from exc
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        prefix = "SRCDSTurbo/"
        require(len(archive.namelist()) == len(set(archive.namelist())), "Duplicate archive member")
        require(sum(info.file_size for info in archive.infolist()) <= LIMIT, "Package is too large")
        require(all(info.filename.startswith(prefix) and "\\" not in info.filename and
                    ".." not in info.filename.split("/") for info in archive.infolist()), "Unexpected layout")
        record = validate(json.loads(archive.read(prefix + "manifest.json")))
        name = name_for(record["platform"])
        expected = (digest(data) + "  " + name).encode("ascii")
        require(checksum.strip() == expected, "SHA-256 mismatch")
        require(archive.read(prefix + "VERSION").decode().strip() == record["version"], "Version mismatch")
        return read_runtime(record, lambda key: archive.read(prefix + key))


def local_package(archive):
    require(archive.stat().st_size <= LIMIT, "Package is too large")
    return verify(archive.read_bytes(), Path(str(archive) + ".sha256").read_bytes(),
                  Path(str(archive) + ".sig").read_bytes())


def request(url, limit):
    req = urllib.request.Request(url, headers={"User-Agent": "SRCDS-Turbo-Manager"})
    with urllib.request.urlopen(req, timeout=30) as response:
        require(response.url.startswith("https://"), "Expected an HTTPS download")
        data = response.read(limit + 1)
        require(len(data) <= limit, "Download exceeded its size limit")
        return data


def latest(channel, platform):
    releases = json.loads(request(f"https://api.github.com/repos/{REPO}/releases?per_page=100", 4 << 20))
    require(isinstance(releases, list), "Invalid GitHub release listing")
    candidates = []
    for release in releases:
        tag = release.get("tag_name", "")
        if release.get("draft") or not tag.startswith("v") or not VERSION.fullmatch(tag[1:]):
            continue
        if channel == "stable" and (release.get("prerelease") or "-rc." in tag):
            continue
        candidates.append((rank(tag[1:]), release))
    if not candidates:
        return None
    result = max(candidates, key=lambda item: item[0])[1]
    names = {asset["name"] for asset in result.get("assets", []) if asset.get("state") == "uploaded"}
    require(all(name_for(platform) + end in names for end in ("", ".sha256", ".sig")),
            "Latest release lacks a complete signed package for this platform")
    return result["tag_name"][1:]


def download(version, platform):
    rank(version)
    base = f"https://github.com/{REPO}/releases/download/v{version}/" + name_for(platform)
    record, files = verify(request(base, LIMIT), request(base + ".sha256", 256), request(base + ".sig", 64))
    require(record["version"] == version, "Signed version differs from release tag")
    return record, files


def scoped(root, relative):
    """Only fixed inventory paths may reach this function. Reject linked subdirectories."""
    target = root
    for part in Path(relative).parts:
        target = target / part
        if target.is_symlink() or (target.exists() and
                getattr(target.lstat(), "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0)):
            raise ValueError(f"Linked installation path: {relative}")
    require(root in target.resolve().parents, "Path outside server root")
    return target


def write_file(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    staged = Path(temp.name)
    try:
        with temp:
            temp.write(data)
            temp.flush()
            os.fsync(temp.fileno())
        if os.name != "nt":
            staged.chmod(0o644)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)


def write_record(path, record):
    write_file(path, (json.dumps(record, indent=2, sort_keys=True) + "\n").encode())


def read_record(folder):
    return validate(json.loads(scoped(folder, "manifest.json").read_bytes()))


def offline(root):
    # Advisory check. Other launchers can use a different executable or mount.
    try:
        import psutil
    except ImportError:
        stats = scoped(root, "garrysmod/data/srcds_turbo/stats.json")
        require(not stats.exists() or time.time() - stats.stat().st_mtime > 10,
                "Recent telemetry. Stop the server and wait ten seconds.")
        return
    for proc in psutil.process_iter(["name", "exe"]):
        if (proc.info["name"] or "").lower().startswith("srcds") and proc.info["exe"]:
            require(root not in Path(proc.info["exe"]).resolve().parents,
                    "Stop the SRCDS process in this installation first")


@contextmanager
def lock(folder):
    folder.mkdir(mode=0o700, exist_ok=True)
    path = scoped(folder, "manager.lock")
    with path.open("xb"):
        pass
    try:
        yield
    finally:
        path.unlink()


def backup(root, folder, record, files):
    backups = scoped(folder, "backups")
    backups.mkdir(mode=0o700, exist_ok=True)
    path = Path(tempfile.mkdtemp(prefix=str(time.time_ns()) + "-", dir=backups))
    for key, data in files.items():
        write_file(path / key, data)
    config = scoped(root, CONFIG)
    if config.is_file():
        write_file(path / "config.json", config.read_bytes())
    # Publish the inventory only after the snapshot is complete.
    write_record(path / "manifest.json", record)
    read_runtime(read_record(path), lambda key: (path / key).read_bytes())
    print("Backup", path)


def rollback_source(folder, current=None):
    backups = scoped(folder, "backups")
    require(backups.is_dir(), "No backup available")
    skipped_current = False
    for item in sorted(backups.iterdir(), reverse=True):
        if not re.fullmatch(r"\d+-[A-Za-z0-9_-]+", item.name):
            continue
        p = scoped(backups, item.name)
        if p.is_dir() and scoped(p, "manifest.json").is_file():
            record = read_record(p)
            # A failed update may already have restored its own snapshot.
            # Reapplying it would create another identical backup on every rollback.
            if record == current:
                skipped_current = True
                continue
            return read_runtime(record, lambda key: scoped(p, key).read_bytes())
    if skipped_current:
        raise ValueError("No backup differs from the current installation")
    raise ValueError("No complete backup available")


def apply_changes(root, folder, before, after, files):
    """Apply the fixed inventory, restoring completed replacements on a handled error."""
    platform = (before or after)["platform"]
    paths = {k: scoped(root, v) for k, v in payload(platform).items()}
    state = scoped(folder, "manifest.json")
    if before:
        _, old = read_runtime(before, lambda k: paths[k].read_bytes())
        backup(root, folder, before, old)
    else:
        old = {}
        require(not any(p.exists() for p in paths.values()), "Unmanaged SRCDS Turbo files already exist")
    changed = []
    try:
        for key, dest in paths.items():
            if after:
                write_file(dest, files[key])
            else:
                dest.unlink()
            changed.append(key)
        if after:
            read_runtime(after, lambda k: paths[k].read_bytes())
            write_record(state, after)
        else:
            state.unlink()
    except (Exception, KeyboardInterrupt):
        for key in reversed(changed):
            if before:
                write_file(paths[key], old[key])
            else:
                paths[key].unlink(missing_ok=True)
        raise


def manage(args):
    if args.action == "verify":
        require(args.archive, "Supply --archive")
        verified, _ = local_package(args.archive)
        print("Verified Ed25519 and SHA-256", verified["platform"], verified["version"])
        return
    require(args.root, "Supply --root pointing to the SRCDS installation")
    root = args.root.resolve()
    require(scoped(root, "garrysmod").is_dir(), "Expected a server root containing garrysmod")
    folder = scoped(root, ".srcds-turbo")
    state = scoped(root, ".srcds-turbo/manifest.json")
    current = read_record(folder) if state.is_file() else None
    if args.action != "rollback" and args.action != "install":
        require(current, "No managed installation was found")
    after, files = None, {}
    if args.action == "install":
        require(not current, "Use update for a managed installation")
        if args.archive:
            after, files = local_package(args.archive)
        else:
            after, files = read_runtime(read_record(SOURCE), lambda k: (SOURCE / k).read_bytes())
    if args.action in ("update", "check"):
        if args.archive:
            after, files = local_package(args.archive)
            version = after["version"]
        else:
            version = latest(args.channel, current["platform"])
            if not version:
                print("No releases on this channel")
                return
        print("Installed", current["version"], "Available", version)
        if args.action == "check":
            return
        require(rank(version) > rank(current["version"]), "No newer release. Use rollback to restore a backup.")
        if after is None:
            after, files = download(version, current["platform"])
    if args.action == "rollback":
        after, files = rollback_source(folder, current)
    if after:
        host = {"win32": "win64", "linux": "linux64"}.get(sys.platform)
        require(after["platform"] == host, "Package platform does not match this host")
        require(not current or after["platform"] == current["platform"], "Installed platform mismatch")
    offline(root)
    with lock(folder):
        require((read_record(folder) if state.is_file() else None) == current, "Installation changed. Retry.")
        apply_changes(root, folder, current, after, files)
    print("SRCDS Turbo", after["version"] if after else "removed", "- configuration preserved")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("install", "verify", "check", "update", "rollback", "uninstall"))
    parser.add_argument("--root", type=Path, help="Directory containing garrysmod")
    parser.add_argument("--archive", type=Path, help="Signed local ZIP with .sha256 and .sig sidecars")
    parser.add_argument("--channel", choices=("stable", "preview"), default="stable")
    args = parser.parse_args()
    if args.archive and args.action not in ("install", "verify", "update"):
        parser.error("--archive is used with install, verify or update")
    try:
        manage(args)
    except (OSError, ValueError, KeyError, zipfile.BadZipFile) as exc:
        parser.exit(1, f"SRCDS Turbo: {exc}\n")


if __name__ == "__main__":
    main()
