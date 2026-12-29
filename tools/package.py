"""Build deterministic SRCDS Turbo ZIPs from explicit runtime and documentation lists."""
import argparse
import io
import json
import re
import zipfile
from pathlib import Path

import manage

BASE = Path(__file__).resolve().parents[1]
EXTRA = (
    "VERSION", "LICENSE", "THIRD_PARTY.md", "tools/manage.py",
    "docs/INSTALL.md", "docs/CONFIGURATION.md", "docs/UPDATES.md", "docs/DASHBOARD.md", "docs/PHYSICS.md", "docs/PROFILER.md",
    "dashboard/serve.py", "dashboard/index.html", "dashboard/style.css", "dashboard/locale.js",
    "dashboard/app.js", "dashboard/mark.svg",
)


def package(root, build, platform):
    version = (root / "VERSION").read_text(encoding="utf-8").strip()
    lua = {path.relative_to(root).as_posix() for path in (root / "addon").rglob("*.lua")}
    manage.require(lua == set(manage.ADDON), "Lua tree differs from the runtime inventory")
    files = {}
    for name in manage.payload(platform):
        if name.startswith("build/"):
            files[name] = (build / Path(name).name).read_bytes()
        else:
            files[name] = (root / name).read_bytes().replace(b"\r\n", b"\n")
    module = files[f"build/gmsv_srcds_turbo_{platform}.dll"]
    magic = b"MZ" if platform == "win64" else b"\x7fELF"
    manage.require(module.startswith(magic) and version.encode() in module, "Check binary platform and version")
    # Some linker versions retain path-bearing debug sections from the C++ runtime.
    profile = rb"(?i)(?:[a-z]:[\\/]users[\\/]|/(?:home|users|root)/)"
    manage.require(not re.search(profile, module.replace(b"\0", b"")),
                   "Local user paths in module. Strip debug symbols before packaging.")
    manage.require(f'local version = "{version}"'.encode() in files[manage.ENTRY], "Check autorun version")
    manifest = manage.describe(version, platform, files)
    files["manifest.json"] = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
    for name in EXTRA:
        files[name] = (root / name).read_bytes().replace(b"\r\n", b"\n")
    manage.require(all(files.values()), "Empty package member")
    # STORE avoids differences between zlib implementations. Native archives are small.
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as output:
        for name, content in sorted(files.items()):
            entry = zipfile.ZipInfo("SRCDSTurbo/" + name, (2000, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            output.writestr(entry, content)
    manage.require(len(buf.getvalue()) <= manage.LIMIT, "Package exceeds the updater limit")
    return buf.getvalue()


def signing_key(path):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    manage.require(isinstance(key, Ed25519PrivateKey), "Expected an Ed25519 key")
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    manage.require(public == manage.PUBLIC_KEY, "This key does not match the pinned public key")
    return key


def save(data, platform, out, key=None):
    name = manage.name_for(platform)
    checksum = (manage.digest(data) + "  " + name + "\n").encode("ascii")
    files = {name: data, name + ".sha256": checksum}
    if key is not None:
        signature = key.sign(data)
        manage.verify(data, checksum, signature)
        files[name + ".sig"] = signature
    else:
        manage.require(not (out / (name + ".sig")).exists(),
                       "Use another output directory for unsigned packages")
    for path, content in files.items():
        manage.write_file(out / path, content)
    print(checksum.decode().strip())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", choices=(*manage.PLATFORMS, "all"), default="all")
    parser.add_argument("--build", type=Path, default=BASE / "build")
    parser.add_argument("--out", type=Path, default=BASE / "dist")
    parser.add_argument("--key", type=Path, help="Release signing key outside the repository")
    args = parser.parse_args()
    try:
        key = signing_key(args.key) if args.key else None
        platforms = manage.PLATFORMS if args.platform == "all" else [args.platform]
        for platform in platforms:
            save(package(BASE, args.build, platform), platform, args.out, key)
    except (OSError, ValueError, ImportError) as exc:
        parser.exit(1, f"Packaging failed: {exc}\n")


if __name__ == "__main__":
    main()
