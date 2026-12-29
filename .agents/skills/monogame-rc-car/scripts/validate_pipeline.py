"""Validate RC-car pipeline inputs before any stage runs.

Shared by prepare_rc_car.py (which calls it first) and by the individual
stages, so a bad pipeline.json or a missing file fails early with a
clear message instead of a raw traceback deep inside Blender.

CLI:
    python3 validate_pipeline.py --config <pipeline.json> \
        [--input <source.blend>] [--body-texture <car-body.png>] \
        [--spec <rtr-manifest.json>] [--project <repo>]

Exit code 0 means every supplied input is usable; exit code 2 prints
one ``error: ...`` line per problem, naming the field, the expected
format/range and the value found.
"""
import argparse
import json
import math
import os
from pathlib import Path
import sys


class PipelineInputError(ValueError):
    """One or more pipeline inputs are missing or invalid."""

    def __init__(self, problems):
        self.problems = list(problems)
        super().__init__("; ".join(self.problems))


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(value)


def _check_number(problems, config, field, low, high, unit=""):
    value = config.get(field)
    if value is None:
        problems.append(f"pipeline.json: missing required field '{field}' "
                        f"(expected a number in ({low}, {high}]{unit})")
    elif not _is_number(value):
        problems.append(f"pipeline.json: field '{field}' must be a number, "
                        f"got {value!r}")
    elif not low < value <= high:
        problems.append(f"pipeline.json: field '{field}'={value} is out of "
                        f"range (expected ({low}, {high}]{unit})")
    return value


def _check_vector(problems, where, value, length=3):
    if not isinstance(value, (list, tuple)) or len(value) != length \
            or not all(_is_number(v) for v in value):
        problems.append(f"{where}: expected a list of {length} numbers, "
                        f"got {value!r}")
        return False
    return True


def validate_pipeline_config(config):
    """Return a list of problems with a parsed pipeline.json dict."""
    problems = []
    if not isinstance(config, dict):
        return [f"pipeline.json: expected a JSON object, got {type(config).__name__}"]
    for field in ("model", "asset_name"):
        value = config.get(field)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            problems.append(f"pipeline.json: field '{field}' must be a non-empty "
                            f"string, got {value!r}")
    if not config.get("model"):
        problems.append("pipeline.json: missing required field 'model' "
                        "(expected a non-empty string, e.g. \"Tamiya TT-02\")")
    # 1:10 RC dimensions in metres; ranges reject unit mistakes (mm/cm)
    # while leaving room for other scales/classes.
    _check_number(problems, config, "target_wheelbase_m", 0.05, 1.0, " m")
    _check_number(problems, config, "wheel_radius_m", 0.005, 0.25, " m")
    _check_number(problems, config, "wheel_width_m", 0.002, 0.25, " m")
    _check_number(problems, config, "rim_radius_m", 0.002, 0.25, " m")
    _check_number(problems, config, "source_component_radius", 0.001, 10.0,
                  " source units")
    _check_number(problems, config, "source_inner_x", 0.0, 10.0,
                  " source units")
    radius, rim = config.get("wheel_radius_m"), config.get("rim_radius_m")
    if _is_number(radius) and _is_number(rim) and rim >= radius:
        problems.append(f"pipeline.json: 'rim_radius_m' ({rim}) must be smaller "
                        f"than 'wheel_radius_m' ({radius})")
    spokes = config.get("spokes")
    if spokes is None:
        problems.append("pipeline.json: missing required field 'spokes' "
                        "(expected an integer >= 3)")
    elif not isinstance(spokes, int) or isinstance(spokes, bool) or spokes < 3:
        problems.append(f"pipeline.json: field 'spokes' must be an integer >= 3, "
                        f"got {spokes!r}")
    forward = config.get("source_forward_axis")
    if forward not in ("+Y", "-Y"):
        problems.append("pipeline.json: field 'source_forward_axis' must be "
                        f"'+Y' or '-Y', got {forward!r}")
    for field, allowed in (("source_left_axis", ("+X", "-X")),
                           ("source_right_axis", ("+X", "-X"))):
        if field in config and config[field] not in allowed:
            problems.append(f"pipeline.json: field '{field}' must be one of "
                            f"{allowed}, got {config[field]!r}")
    yaw = config.get("root_yaw_offset_degrees")
    if yaw is not None and not _is_number(yaw):
        problems.append(f"pipeline.json: field 'root_yaw_offset_degrees' must "
                        f"be a number, got {yaw!r}")
    if "source_origin" not in config:
        problems.append("pipeline.json: missing required field 'source_origin' "
                        "(expected [x, y, z] in source units)")
    else:
        _check_vector(problems, "pipeline.json: field 'source_origin'",
                      config["source_origin"])
    residue = config.get("wheel_residue_radius_m")
    if residue is not None:
        if not _is_number(residue) or residue <= 0:
            problems.append("pipeline.json: optional field "
                            f"'wheel_residue_radius_m' must be a positive number "
                            f"of metres, got {residue!r}")
        elif _is_number(radius) and residue < radius:
            problems.append("pipeline.json: 'wheel_residue_radius_m' "
                            f"({residue}) is below 'wheel_radius_m' ({radius}); "
                            "it is a ceiling cap and must cover the tire")
    wheels = config.get("wheels")
    if not isinstance(wheels, list) or len(wheels) != 4:
        problems.append("pipeline.json: field 'wheels' must be a list of exactly "
                        f"4 wheel objects, got {wheels!r}"[:300])
    else:
        names = set()
        for i, wheel in enumerate(wheels):
            where = f"pipeline.json: wheels[{i}]"
            if not isinstance(wheel, dict):
                problems.append(f"{where}: expected an object with name/center/"
                                f"steer, got {wheel!r}")
                continue
            name = wheel.get("name")
            if not isinstance(name, str) or not name.startswith("Wheel_"):
                problems.append(f"{where}.name: expected a string starting with "
                                f"'Wheel_', got {name!r}")
            elif name in names:
                problems.append(f"{where}.name: duplicate wheel name {name!r}")
            names.add(name)
            if _check_vector(problems, f"{where}.center", wheel.get("center")):
                if wheel["center"][0] == 0:
                    problems.append(f"{where}.center: x must be non-zero "
                                    "(left/right of the axle line)")
            if not isinstance(wheel.get("steer"), bool):
                problems.append(f"{where}.steer: expected true/false, "
                                f"got {wheel.get('steer')!r}")
        centers = [w["center"] for w in wheels
                   if isinstance(w, dict) and isinstance(w.get("center"), list)
                   and len(w["center"]) == 3
                   and all(_is_number(v) for v in w["center"])]
        if len(centers) == 4:
            ys = [c[1] for c in centers]
            if max(ys) - min(ys) <= 0:
                problems.append("pipeline.json: wheel centers have no wheelbase "
                                "(front and rear center y are identical)")
            if not any(c[0] < 0 for c in centers) or not any(c[0] > 0 for c in centers):
                problems.append("pipeline.json: wheel centers must span both "
                                "sides (negative and positive x)")
    parts = config.get("internal_parts")
    if parts is not None:
        if not isinstance(parts, list):
            problems.append("pipeline.json: optional field 'internal_parts' must "
                            "be a list")
        else:
            for i, part in enumerate(parts):
                where = f"pipeline.json: internal_parts[{i}]"
                if not isinstance(part, dict) or not part.get("name"):
                    problems.append(f"{where}: expected an object with a 'name'")
                    continue
                region = part.get("region")
                if not isinstance(region, list) or len(region) != 3 or not all(
                        isinstance(r, list) and len(r) == 2
                        and all(_is_number(v) for v in r) and r[0] < r[1]
                        for r in region):
                    problems.append(f"{where}.region: expected [[xmin,xmax],"
                                    "[ymin,ymax],[zmin,zmax]] with min < max")
                _check_vector(problems, f"{where}.pivot", part.get("pivot"))
    collision = config.get("collision")
    if collision is not None:
        problems += validate_collision_block(collision, "pipeline.json: collision")
    return problems


def validate_collision_block(collision, where="collision"):
    """Validate the optional collision block written by add_collisions.py."""
    problems = []
    if not isinstance(collision, dict):
        return [f"{where}: expected an object, got {collision!r}"]
    if collision.get("type") != "capsule":
        problems.append(f"{where}.type: expected 'capsule', "
                        f"got {collision.get('type')!r}")
    for field in ("radiusM", "segmentHalfLengthM", "heightM"):
        value = collision.get(field)
        if not _is_number(value) or value <= 0:
            problems.append(f"{where}.{field}: expected a positive number of "
                            f"metres, got {value!r}")
    _check_vector(problems, f"{where}.centerOffsetM",
                  collision.get("centerOffsetM"))
    _check_vector(problems, f"{where}.halfExtentsM",
                  collision.get("halfExtentsM"))
    half = collision.get("halfExtentsM")
    if isinstance(half, list) and len(half) == 3 \
            and all(_is_number(v) for v in half) and any(v <= 0 for v in half):
        problems.append(f"{where}.halfExtentsM: every half extent must be > 0")
    return problems


def validate_profiles(spec, where="rtr-manifest.json"):
    """Validate optional gyro/drift-tire blocks in drive profiles.

    Schema v2, retrocompatible: profiles without ``gyro``/``tires`` are
    valid (reader defaults: gyro off, grip 1.0). When present, the drift
    gyro must carry the properties the game consumes, in range.
    """
    problems = []
    profiles = spec.get("profiles") if isinstance(spec, dict) else None
    if profiles is None:
        return problems
    if not isinstance(profiles, dict):
        return [f"{where}: 'profiles' must be an object"]
    for name, profile in profiles.items():
        if not isinstance(profile, dict):
            continue
        gyro = profile.get("gyro")
        if gyro is not None:
            gw = f"{where}: profiles.{name}.gyro"
            if not isinstance(gyro, dict):
                problems.append(f"{gw}: expected an object")
            else:
                if not isinstance(gyro.get("enabled"), bool):
                    problems.append(f"{gw}.enabled: expected true/false, "
                                    f"got {gyro.get('enabled')!r}")
                for field, low, high in (
                        ("gain", 0, 2), ("maxCorrectionDegrees", 0, 45),
                        ("correctionRateDegreesPerSecond", 0, 720),
                        ("headingHold", 0, 1), ("yawRateDamping", 0, 2)):
                    value = gyro.get(field)
                    if value is None:
                        if gyro.get("enabled"):
                            problems.append(f"{gw}: missing '{field}' "
                                            f"(expected a number in [{low}, {high}])")
                    elif not _is_number(value) or not low <= value <= high:
                        problems.append(f"{gw}.{field}={value!r} is out of "
                                        f"range (expected [{low}, {high}])")
        # Optional speed-sensitive steering dynamics (schema v2):
        # effective lock decays with speed, course rate is jerk-limited.
        # Real 1:10 RC steering throw: centre lock 20-30 deg onroad,
        # 20-35 deg drift (Ackermann inner wheel stays in range too).
        lock_range = {"onroad": (20, 30), "drift": (20, 35)}.get(
            name.lower(), (1, 60))
        for field, low, high in (
                ("steeringSpeedReferenceMps", 0.2, 10),
                ("steeringSpeedSensitivity", 0, 3),
                ("courseRateResponseDegreesPerSecond2", 10, 720),
                ("steeringReversalRateDegreesPerSecond", 1, 720),
                ("steeringInputExponent", 0.5, 3),
                ("courseRateReversalResponseDegreesPerSecond2", 10, 1440),
                ("rearSlipReversalRateMultiplier", 1, 5),
                ("steeringRateDegreesPerSecond", 1, 360),
                ("steeringReturnDegreesPerSecond", 1, 360),
                ("maxSteeringDegrees", lock_range[0], lock_range[1]),
                ("lateralGripMps2", 0.5, 40)):
            value = profile.get(field)
            if value is not None and (not _is_number(value)
                                      or not low <= value <= high):
                problems.append(
                    f"{where}: profiles.{name}.{field}={value!r} is out "
                    f"of range (expected [{low}, {high}])")
        tires = profile.get("tires")
        if tires is not None:
            tw = f"{where}: profiles.{name}.tires"
            if not isinstance(tires, dict):
                problems.append(f"{tw}: expected an object")
            else:
                for field in ("frontGripCoefficient", "rearGripCoefficient"):
                    value = tires.get(field)
                    if value is None:
                        problems.append(f"{tw}: missing '{field}' "
                                        "(expected a number in (0, 1.5])")
                    elif not _is_number(value) or not 0 < value <= 1.5:
                        problems.append(f"{tw}.{field}={value!r} is out of "
                                        "range (expected (0, 1.5])")
    return problems


def load_json(path, label):
    path = Path(path)
    if not path.is_file():
        raise PipelineInputError(
            [f"{label}: file not found: {path} "
             "(check the path; it must exist before this stage runs)"])
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise PipelineInputError(
            [f"{label}: invalid JSON in {path}: {exc}"]) from None


def require_file(path, label, suffixes=None):
    path = Path(path)
    if not path.is_file():
        raise PipelineInputError([f"{label}: file not found: {path}"])
    if suffixes and path.suffix.lower() not in suffixes:
        raise PipelineInputError(
            [f"{label}: expected one of {sorted(suffixes)}, got {path}"])
    return path


def require_dir(path, label):
    path = Path(path)
    if not path.is_dir():
        raise PipelineInputError([f"{label}: directory not found: {path}"])
    return path


def env_path(name, label=None):
    value = os.environ.get(name)
    if not value:
        raise PipelineInputError(
            [f"environment variable {name} is not set "
             f"(expected {label or 'a path'}; run through prepare_rc_car.py "
             "or set it explicitly)"])
    return Path(value)


def load_config_from_env(name="RC_CONFIG"):
    path = env_path(name, "the pipeline.json path")
    config = load_json(path, name)
    problems = validate_pipeline_config(config)
    if problems:
        raise PipelineInputError(problems)
    return config


def fail(problems):
    """Print clear input errors and exit 2 (no traceback)."""
    if isinstance(problems, PipelineInputError):
        problems = problems.problems
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    raise SystemExit(2)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", required=True, type=Path,
                        help="pipeline.json to validate")
    parser.add_argument("--input", type=Path,
                        help="source model file (must exist)")
    parser.add_argument("--body-texture", type=Path,
                        help="body texture image (must exist)")
    parser.add_argument("--spec", type=Path,
                        help="rtr-manifest.json (must exist and be valid JSON)")
    parser.add_argument("--project", type=Path,
                        help="MonoGame repository or pipeline file (must exist)")
    args = parser.parse_args(argv)
    problems = []
    try:
        config = load_json(args.config, "--config")
        problems += validate_pipeline_config(config)
    except PipelineInputError as exc:
        problems += exc.problems
    for path, label, suffixes in (
            (args.input, "--input", {".blend", ".glb", ".gltf", ".fbx", ".obj"}),
            (args.body_texture, "--body-texture", {".png", ".jpg", ".jpeg"})):
        if path is not None:
            try:
                require_file(path, label, suffixes)
            except PipelineInputError as exc:
                problems += exc.problems
    if args.spec is not None:
        try:
            spec = load_json(args.spec, "--spec")
            if not isinstance(spec, dict):
                problems.append("--spec: expected a JSON object")
            else:
                problems += validate_profiles(spec)
        except PipelineInputError as exc:
            problems += exc.problems
    if args.project is not None and not args.project.exists():
        problems.append(f"--project: path not found: {args.project}")
    if problems:
        fail(problems)
    print(f"OK pipeline inputs valid: {args.config}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
