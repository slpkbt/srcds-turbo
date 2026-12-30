"""Exploratory paired main-thread timings for numbered research.py / runner3 trials.

Within each directory, compare consecutive selected launches (AB or BA). Never
rematch a failed pair or combine different configurations. The percentile CI
resamples whole pairs, not ticks. This tool does not certify a release.
"""
import argparse
import json
import math
from pathlib import Path
import random
import re
from statistics import fmean, quantiles


CONFIG = ("scene mode map game_version game_branch lua_version slots cpus target_hz bots "
          "seconds_plan warmup requested_props props probe_sha256 binary_sha256 profile_hash").split()
WORK = ("seed warmup_steps first_step last_step steps sample_count commands_per_bot "
        "commands_min commands_max commands_total jump_requests use_requests respawns "
        "respawn_requests physics_impulses lua_queries").split()
BUILD = "variant turbo_version holy_version package_sha256 worker_count".split()
HASH = "probe_sha256 binary_sha256 profile_hash".split()
QUEUE = "queue_samples queue_end queue_peak dropped".split()
DRAWS = 10000


def validate(r, arm, scene):
    issues = []
    if r.get("status") != "ok" or r.get("error"):
        issues.append(f"status={r.get('status')} {r.get('error', '')}".strip())
    if any(r.get(k) != r.get("bots") for k in ("active_bots","live_bots","moving_bots")):
        issues.append("invalid_activity " + " ".join(f"{k}={r.get(k)}" for k in
                                                   ("bots","active_bots","live_bots","moving_bots")))
    if r.get("arm") != arm or r.get("scene") != scene:
        issues.append("wrong_label_or_scene")
    if r.get("equal_steps") is not True:
        issues.append("missing_equal_steps")
    if r.get("lua_errors") != 0:
        issues.append(f"lua_errors={r.get('lua_errors')}")
    if any(r.get(k) is not True for k in ("clean_exit", "shutdown_hook", "quit_delivered")) or r.get("exit_code") != 0:
        issues.append("unclean_exit")
    turbo = str(r.get("variant", "")).startswith(("turbo", "both"))
    if turbo != bool(r.get("turbo_version")):
        issues.append("wrong_turbo_state")
    for k in HASH + (["package_sha256"] if turbo else []):
        if not re.fullmatch("[0-9a-f]{16}" if k == "profile_hash" else "[0-9a-f]{64}", str(r.get(k))):
            issues.append("bad_" + k)
    if turbo or any(k in r for k in ("queue_end", "dropped", "worker_count")):
        if (any(type(r.get(k)) is not int or r[k] < 0 for k in
                ("worker_count", "queue_peak", "queue_samples", "queue_end", "dropped"))
                or not r["queue_samples"] or r["queue_end"] or r["dropped"]):
            issues.append("queue_not_proven_drained " + " ".join(f"{k}={r.get(k)}" for k in QUEUE))
    missing = [k for k in CONFIG + WORK + ["variant", "turbo_version", "holy_version"] if k not in r]
    if missing:
        return issues + ["missing=" + ",".join(missing)]
    if r["mode"] != ("darkrp" if scene == "darkrp" else "sandbox"):
        issues.append("wrong_mode")
    if not all(isinstance(r[k],str) and r[k] for k in ("variant","map","game_version","game_branch","lua_version")):
        issues.append("invalid_identity")
    for k in ("thread_avg_ms", "seconds", "target_hz"):
        if type(r.get(k)) not in (int,float) or not math.isfinite(r[k]) or r[k] <= 0:
            issues.append("invalid_" + k)
    if issues:
        return issues
    integers = ["slots", "bots", "seconds_plan", "warmup", "props", "requested_props",
                "awake_sum", "awake_peak", "lua_work_sum"] + [k for k in WORK if k != "commands_per_bot"]
    if any(type(r.get(k)) is not int or r[k] < 0 for k in integers):
        return ["invalid_integer_counter"]
    cpus, bots, cmd = r["cpus"], r["bots"], r["commands_per_bot"]
    if (not isinstance(cpus,list) or not cpus or not all(type(c) is int and c >= 0 for c in cpus)
            or len(set(cpus)) != len(cpus)):
        issues.append("invalid_affinity")
    if not 0 < bots <= r["slots"] <= 128:
        issues.append("invalid_activity")
    if (not isinstance(cmd,list) or not cmd or len(cmd) != bots or any(type(c) is not int or c <= 0 for c in cmd)
            or (min(cmd),max(cmd),sum(cmd)) != (r["commands_min"],r["commands_max"],r["commands_total"])
            or r["jump_requests"] + r["use_requests"] > sum(cmd)):
        issues.append("invalid_commands")
    warm, n = (math.ceil(r[k]*r["target_hz"]*(1 - 2**-24)) for k in ("warmup","seconds_plan"))
    if (not n or r.get("requested_seconds") != r["seconds_plan"] or r.get("warmup_s") != r["warmup"]
            or (r["warmup_steps"],r["first_step"],r["last_step"],r["steps"],r["sample_count"])
            != (warm,warm+1,warm+n,n,n)):
        issues.append("wrong_steps")
    # Agreement alone would also accept a shared harness failure. Demand
    # the full input stream and both button counts independently in each arm.
    jumps = uses = 0
    for player in range(1, bots + 1):
        start = warm + player * 17 + r["seed"]
        end = start + n
        uses += end // 103 - start // 103
        # USE takes priority when both periods coincide.
        jumps += end // 89 - start // 89 - (end // (89 * 103) - start // (89 * 103))
    if (r["commands_min"] != n or r["commands_max"] != n
            or r["jump_requests"] != jumps or r["use_requests"] != uses):
        issues.append("incomplete_input_stream")
    mixed = scene == "mixed"
    props = r["requested_props"] if mixed else 0
    if not 1 <= r["requested_props"] <= 96 or props != r["props"]:
        issues.append("wrong_props")
    else:
        pushes = sum((warm+n+i)//41 - (warm+i)//41 for i in range(1,props+1))
        if r["physics_impulses"] != pushes or r["lua_queries"] != (64*n if mixed else 0):
            issues.append("wrong_impulses_or_queries")
        if (not r["awake_peak"] <= r["awake_sum"] <= n*props or r["awake_peak"] > props
                or bool(r["awake_peak"]) != mixed or bool(r["lua_work_sum"]) != mixed):
            issues.append("invalid_scene_activity")
    return issues


def estimates(samples, seed):
    a, b = map(fmean,zip(*samples))
    ci = None
    if len(samples) > 1:
        rng = random.Random(seed)
        def draw():
            x,y = zip(*rng.choices(samples,k=len(samples)))
            return sum(x)/sum(y)
        cuts = quantiles((draw() for _ in range(DRAWS)),n=40,method="inclusive")
        ci = [cuts[0],cuts[-1]]
    return dict(a_mean_ms=a, b_mean_ms=b, speedup=a/b, ci95=ci)


def analyse(roots, a, b, scene, seed=2718):
    valid, invalid, reference = [], [], None
    for root in roots:
        launches = []
        for folder in root.iterdir():
            match = re.fullmatch(r"(\d+)-(.+)-" + re.escape(scene), folder.name)
            if match and match[2] in (a,b):
                launches.append((int(match[1]),match[2],folder))
        if not launches:
            invalid.append(dict(root=str(root),reasons=["no_matching_launches"]))
        pending = sorted(launches,reverse=True)
        while pending:
            group = [pending.pop()]
            if pending and pending[-1][1] != group[0][1]:
                group.append(pending.pop())
            detail = dict(paths=[str(p) for _,_,p in group], order=[label for _,label,_ in group])
            rows, issues = {}, []
            for _, label, folder in group:
                try:
                    row = json.loads((folder/"row.json").read_text(encoding="utf8"))
                    if not isinstance(row,dict):
                        raise ValueError("expected object")
                    rows[label] = row
                    issues.extend(label+":"+reason for reason in validate(row,label,scene))
                except (OSError,ValueError,OverflowError) as exc:
                    issues.append(f"{label}:unreadable: {exc}")
            if len(group) != 2:
                issues.append("missing_partner")
            elif group[0][0] == group[1][0]:
                issues.append("duplicate_launch_number")
            if len(rows) == 2:
                x,y = rows[a],rows[b]
                issues.extend("different:"+k for k in CONFIG+WORK+["alternate_spawns"] if x.get(k) != y.get(k))
                if not issues:
                    signature = {k:x[k] for k in CONFIG}
                    signature.update({arm+"."+k:rows[arm].get(k) for arm in (a,b) for k in BUILD})
                    if reference is None:
                        reference = signature
                    issues.extend("series_changed:"+k for k in signature if signature[k] != reference[k])
            if issues:
                invalid.append(dict(detail,reasons=issues))
            else:
                detail["work"] = {k:x[k] for k in WORK if k not in ("commands_per_bot","seed")}
                detail["queues"] = {label:{k:r[k] for k in QUEUE} for label,r in rows.items() if "queue_end" in r}
                outcomes = {k:[x[k],y[k]] for k in ("awake_sum","awake_peak","lua_work_sum") if x[k]!=y[k]}
                valid.append(dict(detail,seed=x["seed"],a_ms=x["thread_avg_ms"],b_ms=y["thread_avg_ms"],
                                  outcome_differences=outcomes))
    report = dict(scope="exploratory",metric="thread_avg_ms",a=a,b=b,scene=scene,
                  bootstrap_seed=seed,resamples=DRAWS,configuration=reference,
                  valid_pairs=len(valid),invalid_pairs=len(invalid),pairs=valid,invalid=invalid)
    if valid:
        report.update(estimates([(p["a_ms"],p["b_ms"]) for p in valid],seed))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots",nargs="+",type=Path)
    parser.add_argument("--a",required=True)
    parser.add_argument("--b",required=True)
    parser.add_argument("--scene",required=True,choices=("sandbox","darkrp","mixed"))
    parser.add_argument("--bootstrap-seed",type=int,default=2718)
    opt = parser.parse_args()
    if (opt.a == opt.b or any(not p.is_dir() for p in opt.roots)
            or len({p.resolve() for p in opt.roots}) != len(opt.roots)):
        parser.error("select two different arms and distinct experiment directories")
    result = analyse(opt.roots,opt.a,opt.b,opt.scene,opt.bootstrap_seed)
    print(json.dumps(result,indent=2,allow_nan=False))
    return int(bool(result["invalid"]))


if __name__ == "__main__":
    raise SystemExit(main())
