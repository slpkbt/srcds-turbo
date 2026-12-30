"""Contract checks for compare_motion. Pass the built executable as the first argument."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile
import unittest


HEADER = ("tick id px py pz vx vy vz bx by bz forward side up pitch yaw roll maxSpeed "
          "clientMaxSpeed dt friction stopSpeed accelerate airAccelerate gravity surface "
          "gravityScale jumpPower grounded ducked jump oldJump unsupported mask oldMask groundId "
          "ox oy oz ex ey ez wx wy wz jx jy jz step groundAfter groundIdAfter outMask "
          "outOldMask outForward outSide outUp outMaxSpeed outClientMaxSpeed")
KEYS = HEADER.split()
BINARY = None


def sample(**updates):
    fields = dict.fromkeys(KEYS, 0)
    fields.update(tick=1, id=1, maxSpeed=160, clientMaxSpeed=160, dt=.015,
                  surface=1, grounded=1, groundAfter=1, outMaxSpeed=160,
                  outClientMaxSpeed=160)
    fields.update(updates)
    return " ".join(str(fields[k]) for k in KEYS)


def capture(*rows):
    return "\n".join((HEADER, *rows)) + "\n"


@unittest.skipIf(BINARY is None and __name__!="__main__", "Pass the built binary to this script")
class CompareMotion(unittest.TestCase):
    def run_binary(self, *samples):
        with tempfile.TemporaryDirectory() as tmp:
            files = []
            for n, data in enumerate(samples):
                p = Path(tmp)/f"{n}.txt"
                p.write_text(data, encoding="utf8")
                files.append(p)
            return subprocess.run([BINARY, *files], check=False, capture_output=True, text=True)

    def result(self, *rows):
        run = self.run_binary(capture(*rows))
        self.assertEqual(run.returncode, 0, run.stderr)
        return json.loads(run.stdout)

    def test_all_outputs_covered(self):
        for name in KEYS[-22:]:
            with self.subTest(name=name):
                replacement = 0 if name=="groundAfter" else 1
                test = self.result(sample(**{name:replacement}))
                self.assertEqual(test["all_exact_frames"], 0)
                for group in ("public_surface","inferred_surface"):
                    self.assertEqual(test[group]["exact"], 0)
                equal = test["inferred_surface"]["exact_fields"]
                self.assertEqual([k for k,v in equal.items() if not v], [name])

    def test_clamping_and_old_buttons(self):
        row = sample(forward=320, outForward=160, oldMask=2, oldJump=1)
        test = self.result(row)
        self.assertEqual(test["all_exact_frames"], 1)
        self.assertEqual(test["inferred_surface"]["command_state_changed"], 1)
        self.assertEqual(test["groups"]["ground_other"]["exact"], 1)

    def test_unavailable_and_epsilon(self):
        test = self.result(sample(id=1), sample(id=2, unsupported=1),
                           sample(id=3, ox=.0001))
        self.assertEqual(test["all_exact_frames"],0)
        data = test["inferred_surface"]
        self.assertEqual((data["rows"], data["supported"], data["exact"],
                          data["within_0_001"]), (3,2,1,2))
        self.assertEqual(test["groups"]["unsupported"]["rows"],1)

    def test_changed_order(self):
        test = self.result(sample(id=1),sample(id=2),sample(tick=2,id=2),sample(tick=2,id=1))
        self.assertEqual(test["all_exact_frames"],2)
        self.assertEqual(test["slots"],2)
        self.assertEqual(test["groups"]["flat_candidate"]["exact"],4)

    def test_rejection(self):
        valid = capture(sample())
        broken = ["", HEADER, valid.replace("tick","frame"),capture(sample(tick=2)),
                  capture(sample(),sample()),capture(sample(),sample(tick=2,id=2)),
                  capture(sample(),sample(id=2),sample(tick=2)),capture(sample(jump=1)),
                  capture(sample(oldJump=1)),capture(sample(grounded=-1)),capture(sample(ox="NaN")),
                  capture(sample(vy="inf")),capture(sample(mask="0.5")),capture(sample()+" 0"),
                  capture(sample().rsplit(" ",1)[0]),capture(sample(groundAfter=2))]
        for index,data in enumerate(broken):
            with self.subTest(index=index):
                run = self.run_binary(valid,data)
                self.assertNotEqual(run.returncode,0)
                self.assertEqual(run.stdout,"")
                self.assertIn("Capture 2",run.stderr)


if __name__=="__main__":
    BINARY = str(Path(sys.argv.pop(1)).resolve())
    unittest.main()
