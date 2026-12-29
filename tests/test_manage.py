"""Exercise packaging and the offline installer with ephemeral signing keys."""
import argparse
import io
import json
import sys
import tempfile
import unittest
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import manage
import package

try:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
except ImportError:
    Ed25519PrivateKey = None

HOST = "win64" if sys.platform == "win32" else "linux64"


class InstallerTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        # Windows runners can expose TEMP using a short name or directory alias.
        # The CLI resolves both SOURCE and the server before checking children.
        self.base = Path(temp.name).resolve()
        self.source, self.server = self.base / "source", self.base / "server"
        self.gmod = self.server / "garrysmod"
        self.gmod.mkdir(parents=True)
        self.cfg = self.server / manage.CONFIG
        self.cfg.parent.mkdir(parents=True)
        self.cfg.write_bytes(b'{"profile":"custom"}')
        self.state = self.server / ".srcds-turbo"
        self.target = self.server / manage.payload(HOST)[manage.ENTRY]
        self.offline = mock.patch.object(manage, "offline")
        self.offline.start()
        self.addCleanup(self.offline.stop)
        self.native_fixture("1.0.0-rc.1")

    def native_fixture(self, version, platform=HOST):
        for name in [*manage.payload(platform), *package.EXTRA]:
            path = self.source / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_bytes(name.encode())
        (self.source / "VERSION").write_text(version)
        (self.source / manage.ENTRY).write_text(f'local version = "{version}"')
        binary = self.source / f"build/gmsv_srcds_turbo_{platform}.dll"
        binary.write_bytes((b"MZ" if platform == "win64" else b"\x7fELF") + version.encode())
        data = package.package(self.source, self.source / "build", platform)
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            for info in archive.infolist():
                self.assertTrue(info.filename.startswith("SRCDSTurbo/"))
                self.assertNotIn("\\", info.filename)
            (self.source / "manifest.json").write_bytes(archive.read("SRCDSTurbo/manifest.json"))
        return data

    def action(self, action, archive=None):
        args = argparse.Namespace(action=action, root=self.server, archive=archive, channel="preview")
        with mock.patch.object(manage, "SOURCE", self.source), redirect_stdout(io.StringIO()):
            manage.manage(args)

    def test_both_platforms_reproduce(self):
        for platform in manage.PLATFORMS:
            first = self.native_fixture("1.0.0", platform)
            (self.source / "addon/unrelated.txt").write_text("unrelated")
            second = package.package(self.source, self.source / "build", platform)
            self.assertEqual(first, second)
            self.assertNotIn(b"unrelated.txt", second)

    def test_install_remove_restore(self):
        self.action("install")
        self.assertEqual(self.target.read_bytes(), (self.source / manage.ENTRY).read_bytes())
        foreign = self.target.with_name("other.lua")
        foreign.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "update"):
            self.action("install")
        self.action("uninstall")
        self.assertFalse(self.target.exists())
        self.assertEqual(foreign.read_bytes(), b"other")
        backup = next((self.state / "backups").iterdir())
        self.assertEqual((backup / "config.json").read_bytes(), self.cfg.read_bytes())
        self.cfg.write_bytes(b"changed later")
        self.action("rollback")
        self.assertTrue(self.target.exists())
        self.assertEqual(self.cfg.read_bytes(), b"changed later")

    def test_packaging_refuses_local_debug_paths(self):
        binary = self.source / f"build/gmsv_srcds_turbo_{HOST}.dll"
        with binary.open("ab") as handle:
            handle.write(b"/home/example/build.cpp")
        with self.assertRaisesRegex(ValueError, "Local user paths"):
            package.package(self.source, self.source / "build", HOST)

    def test_deterministic_text_line_endings(self):
        doc = self.source / "docs/INSTALL.md"
        doc.write_bytes(b"Example\r\n")
        win = package.package(self.source, self.source / "build", HOST)
        doc.write_bytes(b"Example\n")
        self.assertEqual(package.package(self.source, self.source / "build", HOST), win)

    def test_local_edit_blocks_removal(self):
        self.action("install")
        self.target.write_bytes(b"local edits")
        with self.assertRaisesRegex(ValueError, "checksum"):
            self.action("uninstall")
        self.assertEqual(self.target.read_bytes(), b"local edits")

    def test_concurrent_change_blocked(self):
        self.state.mkdir()
        lock = self.state / "manager.lock"
        lock.write_text("occupied")
        with self.assertRaises(FileExistsError):
            self.action("install")
        self.assertFalse(self.target.exists())
        self.assertEqual(lock.read_text(), "occupied")

    def test_unmanaged_collision(self):
        self.target.parent.mkdir(parents=True)
        self.target.write_bytes(b"foreign")
        with self.assertRaisesRegex(ValueError, "Unmanaged"):
            self.action("install")
        self.assertEqual(self.target.read_bytes(), b"foreign")

    def test_failed_write_restores_files(self):
        self.action("install")
        version = "1.0.0-rc.2"
        self.native_fixture(version)
        after, files = manage.read_runtime(manage.read_record(self.source), lambda k: (self.source / k).read_bytes())
        before = manage.read_record(self.state)
        write = manage.write_file
        second = self.server / list(manage.payload(HOST).values())[1]

        def interrupted(path, data):
            if path == second:
                raise OSError("write stopped")
            write(path, data)

        with mock.patch.object(manage, "write_file", interrupted), redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(OSError, "write stopped"):
                manage.apply_changes(self.server, self.state, before, after, files)
        self.assertEqual(manage.read_record(self.state), before)
        self.assertEqual(manage.digest(self.target.read_bytes()), before["files"][manage.ENTRY])
        snapshots = list((self.state / "backups").iterdir())
        with self.assertRaisesRegex(ValueError, "differs"):
            self.action("rollback")
        self.assertEqual(list((self.state / "backups").iterdir()), snapshots)

    def test_rollback_skips_snapshot_of_interrupted_update(self):
        self.action("install")
        first = manage.read_record(self.state)

        def replace(version):
            self.native_fixture(version)
            record, files = manage.read_runtime(manage.read_record(self.source),
                                                lambda key: (self.source / key).read_bytes())
            with redirect_stdout(io.StringIO()):
                manage.apply_changes(self.server, self.state, manage.read_record(self.state), record, files)
            return record

        second = replace("1.1.0")
        write_record = manage.write_record

        def fail_commit(path, record):
            if path == self.state / "manifest.json":
                raise OSError("interrupted update")
            write_record(path, record)

        with mock.patch.object(manage, "write_record", fail_commit):
            with self.assertRaisesRegex(OSError, "interrupted update"):
                replace("1.2.0")

        self.assertEqual(manage.read_record(self.state), second)
        self.action("rollback")
        self.assertEqual(manage.read_record(self.state), first)
        self.assertEqual(manage.digest(self.target.read_bytes()), first["files"][manage.ENTRY])
        self.action("rollback")
        self.assertEqual(manage.read_record(self.state), second)

    def test_linked_path_rejected(self):
        try:
            (self.gmod / "addons").symlink_to(self.source, target_is_directory=True)
        except OSError:
            if sys.platform != "win32":
                self.skipTest("Directory links not available")
            import _winapi
            _winapi.CreateJunction(str(self.source), str(self.gmod / "addons"))
        with self.assertRaisesRegex(ValueError, "Linked"):
            self.action("install")

    def test_version_order_and_channel(self):
        self.assertLess(manage.rank("1.0.0-rc.9"), manage.rank("1.0.0-rc.10"))
        self.assertLess(manage.rank("1.0.0-rc.10"), manage.rank("1.0.0"))
        assets = [{"name": manage.name_for(HOST) + end, "state": "uploaded"}
                  for end in ("", ".sha256", ".sig")]
        listing = [{"tag_name": "v1.1.0-rc.1", "assets": assets, "prerelease": True},
                   {"tag_name": "v3.0.0", "draft": True}, {"tag_name": "v1.0.0", "assets": assets}]
        with mock.patch.object(manage, "request", return_value=json.dumps(listing).encode()):
            self.assertEqual(manage.latest("stable", HOST), "1.0.0")
            self.assertEqual(manage.latest("preview", HOST), "1.1.0-rc.1")
        with mock.patch.object(manage, "request", return_value=json.dumps(listing[:1]).encode()):
            self.assertIsNone(manage.latest("stable", HOST))
        assets.pop()
        with mock.patch.object(manage, "request", return_value=json.dumps(listing).encode()):
            with self.assertRaisesRegex(ValueError, "complete signed package"):
                manage.latest("preview", HOST)

    @unittest.skipUnless(Ed25519PrivateKey, "Install cryptography for signature checks")
    def test_online_upgrade_contract(self):
        self.action("install")
        signing = Ed25519PrivateKey.generate()
        public = signing.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        data = self.native_fixture("1.0.0")
        archive = manage.name_for(HOST)
        assets = {archive: data, archive + ".sig": signing.sign(data),
                  archive + ".sha256": (manage.digest(data) + "  " + archive).encode()}
        release = [{"tag_name": "v1.0.0", "assets": [{"name": name, "state": "uploaded"} for name in assets]}]

        def get(url, limit):
            if url.startswith("https://api.github.com/"):
                return json.dumps(release).encode()
            self.assertTrue(url.startswith(f"https://github.com/{manage.REPO}/releases/download/v1.0.0/"))
            body = assets[url.rsplit("/", 1)[-1]]
            self.assertLessEqual(len(body), limit)
            return body

        with mock.patch.object(manage, "PUBLIC_KEY", public), mock.patch.object(manage, "request", get):
            self.action("check")
            self.assertEqual(manage.read_record(self.state)["version"], "1.0.0-rc.1")
            self.action("update")
            self.assertEqual(manage.read_record(self.state)["version"], "1.0.0")

    @unittest.skipUnless(Ed25519PrivateKey, "Install cryptography for signature checks")
    def test_signed_upgrade_rollback_and_rejection(self):
        self.action("install")
        first = self.target.read_bytes()
        signing = Ed25519PrivateKey.generate()
        public = signing.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        data = self.native_fixture("1.0.0")
        archive = self.base / manage.name_for(HOST)
        with mock.patch.object(manage, "PUBLIC_KEY", public), redirect_stdout(io.StringIO()):
            package.save(data, HOST, self.base, signing)
            self.action("verify", archive)
            self.action("update", archive)
            self.assertNotEqual(self.target.read_bytes(), first)
            with self.assertRaisesRegex(ValueError, "newer"):
                self.action("update", archive)
            self.action("rollback")
            self.assertEqual(self.target.read_bytes(), first)
            archive.write_bytes(data + b"x")
            with self.assertRaisesRegex(ValueError, "signature"):
                self.action("update", archive)
            self.assertEqual(self.target.read_bytes(), first)
            archive.write_bytes(data)
            Path(str(archive) + ".sha256").write_text("bad")
            with self.assertRaisesRegex(ValueError, "SHA-256"):
                self.action("verify", archive)


if __name__ == "__main__":
    unittest.main()
