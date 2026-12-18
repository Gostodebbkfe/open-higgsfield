"""Poses, expressions and the Stage-2 animation test for Bryan.

All poses are plain dicts consumed by ``Skeleton.set_pose``::

    {"joint_name": (rx, ry, rz)}                    # rotation only
    {"joint_name": {"rot": (...), "loc": (x, y, z)}}  # rotation + translation

Rotations are degrees in the joint's local frame; ``loc`` is in the parent's
space, which for the face joints is head space (so ``loc=(0, -0.03, 0)`` slides a
lid straight down over the eye).

The animation test (``pose_at``) is 4.4 s long and follows the approved beat:
waking up in bed, yawning and stretching, getting up, walking through the room.
"""

import math

# --------------------------------------------------------------------------- #
# small helpers
# --------------------------------------------------------------------------- #
def _blend(a, b, t):
    return a + (b - a) * t


def ease(t):
    t = min(max(t, 0.0), 1.0)
    return t * t * (3.0 - 2.0 * t)


def ease_in(t):
    t = min(max(t, 0.0), 1.0)
    return t * t


def ease_out(t):
    t = min(max(t, 0.0), 1.0)
    return 1.0 - (1.0 - t) ** 2


def lerp_pose(a, b, t):
    """Blend two poses joint by joint (missing joints are treated as rest)."""
    out = {}
    for name in set(a) | set(b):
        pa = a.get(name, (0.0, 0.0, 0.0))
        pb = b.get(name, (0.0, 0.0, 0.0))
        ra, la = _split(pa)
        rb, lb = _split(pb)
        out[name] = {
            "rot": tuple(_blend(ra[i], rb[i], t) for i in range(3)),
            "loc": tuple(_blend(la[i], lb[i], t) for i in range(3)),
        }
    return out


def _split(v):
    if isinstance(v, dict):
        return tuple(v.get("rot", (0, 0, 0))), tuple(v.get("loc", (0, 0, 0)))
    return tuple(v), (0.0, 0.0, 0.0)


def merge_poses(*poses):
    out = {}
    for p in poses:
        for k, v in p.items():
            r, l = _split(v)
            if k in out:
                pr, pl = _split(out[k])
                r = tuple(pr[i] + r[i] for i in range(3))
                l = tuple(pl[i] + l[i] for i in range(3))
            out[k] = {"rot": r, "loc": l}
    return out


def mirror(pose):
    """Mirror a pose left <-> right (rotations about Y and Z flip)."""
    out = {}
    for name, v in pose.items():
        r, l = _split(v)
        if name.endswith(".R"):
            nm = name[:-2] + ".L"
        elif name.endswith(".L"):
            nm = name[:-2] + ".R"
        else:
            nm = name
        out[nm] = {"rot": (r[0], -r[1], -r[2]), "loc": (-l[0], l[1], l[2])}
    return out


# --------------------------------------------------------------------------- #
# face building blocks
# --------------------------------------------------------------------------- #
def eyes(open_=1.0):
    """0 = shut, 1 = relaxed open, >1 = wide.  Closed lids slide down over the eye."""
    drop = (1.0 - open_) * 0.030
    lift = (open_ - 1.0) * 0.004
    return {
        "lid_up.L": {"loc": (0.0, -drop + lift, 0.0)},
        "lid_up.R": {"loc": (0.0, -drop + lift, 0.0)},
        "lid_low.L": {"loc": (0.0, drop * 0.35 - lift * 0.5, 0.0)},
        "lid_low.R": {"loc": (0.0, drop * 0.35 - lift * 0.5, 0.0)},
    }


def brows(raise_=0.0, angle_=0.0, inner_up=0.0):
    """raise_: up/down (m). angle_: outer end up (+) / down (-), degrees.
    inner_up: lifts only the inner ends by tilting both brows (surprise / worry)."""
    return {
        "brow.L": {"loc": (0.0, raise_ + inner_up * 0.004, 0.0),
                   "rot": (0.0, 0.0, -angle_ - inner_up * 9.0)},
        "brow.R": {"loc": (0.0, raise_ + inner_up * 0.004, 0.0),
                   "rot": (0.0, 0.0, angle_ + inner_up * 9.0)},
    }


def mouth(corner=0.0, open_=0.0, pucker=0.0):
    """corner: +smile / -sad (m of corner lift), open_: jaw opening in degrees."""
    return {
        "mouth_corner.L": {"loc": (0.0, corner, -abs(corner) * 0.35),
                           "rot": (0.0, 0.0, -corner * 420.0)},
        "mouth_corner.R": {"loc": (0.0, corner, -abs(corner) * 0.35),
                           "rot": (0.0, 0.0, corner * 420.0)},
        "mouth_up": {"loc": (0.0, -pucker * 0.004, 0.0)},
        "mouth_lo": {"loc": (0.0, 0.0, 0.0)},
        "jaw": {"rot": (open_, 0.0, 0.0)},
    }


# --------------------------------------------------------------------------- #
# named expressions (used by the expression board)
# --------------------------------------------------------------------------- #
def expression(name):
    name = name.lower()
    if name == "neutral":
        return merge_poses(eyes(1.0), brows(0.0, 0.0), mouth(0.0, 0.0))
    if name == "joy":
        return merge_poses(eyes(0.80), brows(0.0035, 4.0), mouth(0.011, 3.0))
    if name in ("sadness", "sad"):
        return merge_poses(eyes(0.86), brows(-0.0015, -6.0, inner_up=0.8),
                           mouth(-0.0085, 1.0), {"head": (4.0, 0.0, 0.0),
                                                 "neck": (5.0, 0.0, 0.0)})
    if name == "surprise":
        return merge_poses(eyes(1.10), brows(0.0075, 6.0), mouth(0.0, 8.0),
                           {"head": (-1.0, 0.0, 0.0), "neck": (-1.5, 0.0, 0.0)})
    if name in ("sleepy", "sleepiness"):
        return merge_poses(eyes(0.46), brows(-0.0025, -3.0), mouth(-0.002, 2.0),
                           {"head": (7.0, 0.0, 2.0), "neck": (6.0, 0.0, 0.0),
                            "spine": (5.0, 0.0, 0.0)})
    if name in ("worry", "worried"):
        return merge_poses(eyes(1.05), brows(0.0015, -8.0, inner_up=1.0),
                           mouth(-0.006, 2.0), {"head": (2.0, 0.0, 0.0)})
    if name == "yawn":
        return merge_poses(eyes(0.58), brows(0.0045, 5.0), mouth(0.0, 13.0),
                           {"head": (-4.0, 0.0, 0.0), "neck": (-3.0, 0.0, 0.0),
                            "spine": (-4.0, 0.0, 0.0)})
    if name == "blink":
        return eyes(0.0)
    raise KeyError(name)


EXPRESSION_ORDER = ["neutral", "joy", "sadness", "surprise", "sleepy", "worry", "yawn"]


# --------------------------------------------------------------------------- #
# body building blocks
# --------------------------------------------------------------------------- #
def sitting(hip_drop=0.115, thigh=-74.0, shin=76.0, foot=-6.0):
    return {
        "root": {"loc": (0.0, -hip_drop, 0.0)},
        "thigh.R": (thigh, 0.0, -3.0),
        "thigh.L": (thigh, 0.0, 3.0),
        "shin.R": (shin, 0.0, 0.0),
        "shin.L": (shin, 0.0, 0.0),
        "foot.R": (foot, 0.0, 0.0),
        "foot.L": (foot, 0.0, 0.0),
    }


def standing():
    return {"root": {"loc": (0.0, 0.0, 0.0)}}


def arms(up=0.0, forward=0.0, out=0.0, elbow=0.0):
    """up: raise both arms sideways-up (deg), forward: swing toward +z, elbow bend."""
    return {
        "upperarm.R": {"rot": (-forward, 0.0, up - out)},
        "upperarm.L": {"rot": (-forward, 0.0, -up + out)},
        "forearm.R": {"rot": (-elbow, 0.0, 0.0)},
        "forearm.L": {"rot": (-elbow, 0.0, 0.0)},
    }


def walk_pose(phase, amount=1.0):
    """One frame of an in-place walk cycle; phase in radians."""
    s = math.sin(phase)
    c = math.cos(phase)
    swing = 24.0 * amount
    knee = 30.0 * amount
    arm_sw = 22.0 * amount
    thigh_r = -swing * s
    thigh_l = swing * s
    shin_r = max(0.0, knee * math.sin(phase + 1.9)) * amount + 4.0
    shin_l = max(0.0, knee * math.sin(phase + 1.9 + math.pi)) * amount + 4.0
    return {
        "thigh.R": (thigh_r, 0.0, -1.5),
        "thigh.L": (thigh_l, 0.0, 1.5),
        "shin.R": (shin_r, 0.0, 0.0),
        "shin.L": (shin_l, 0.0, 0.0),
        "foot.R": (-thigh_r * 0.35 - shin_r * 0.55 + 4.0, 0.0, 0.0),
        "foot.L": (-thigh_l * 0.35 - shin_l * 0.55 + 4.0, 0.0, 0.0),
        "upperarm.R": (-arm_sw * -s, 0.0, -4.0),
        "upperarm.L": (arm_sw * -s, 0.0, 4.0),
        "forearm.R": (10.0 + 6.0 * s, 0.0, 0.0),
        "forearm.L": (10.0 - 6.0 * s, 0.0, 0.0),
        "hips": (0.0, 4.0 * s, 0.0),
        "chest": (2.0, -5.0 * s, 0.0),
        "neck": (1.0, 2.0 * s, 0.0),
        "spine": (3.0, 0.0, 0.0),
        "root": {"loc": (0.0, -0.012 + 0.012 * abs(c), 0.0)},
    }


# --------------------------------------------------------------------------- #
# the Stage-2 animation test
# --------------------------------------------------------------------------- #
DURATION = 4.4
SIT_AT = (-1.02, -0.34)        # world x/z where he sits on the bed
STAND_AT = (-0.62, 0.42)
WALK_END = (-0.34, 0.92)

KEYS = [
    # (time, pose)
    (0.00, merge_poses(sitting(), arms(up=-6.0, forward=-14.0, elbow=-24.0),
                       {"spine": (11.0, 0.0, 0.0), "chest": (7.0, 0.0, 0.0),
                        "neck": (15.0, 0.0, 0.0), "head": (9.0, 0.0, 0.0),
                        "hips": (3.0, 0.0, 0.0)},
                       eyes(0.0), brows(-0.002, -3.0), mouth(0.0, 0.0))),
    (0.90, merge_poses(sitting(), arms(up=-6.0, forward=-14.0, elbow=-24.0),
                       {"spine": (9.0, 0.0, 0.0), "chest": (6.0, 0.0, 0.0),
                        "neck": (16.0, 0.0, 0.0), "head": (10.0, 0.0, 3.0),
                        "hips": (2.0, 0.0, 0.0)},
                       eyes(0.0), brows(-0.002, -3.0), mouth(0.0, 0.0))),
    (1.35, merge_poses(sitting(), arms(up=-4.0, forward=-10.0, elbow=-18.0),
                       {"spine": (6.0, 0.0, 0.0), "chest": (4.0, 0.0, 0.0),
                        "neck": (4.0, 0.0, 0.0), "head": (1.0, 0.0, 0.0)},
                       eyes(0.9), brows(0.002, 1.0), mouth(0.002, 0.0))),
    (1.55, merge_poses(sitting(), arms(up=-4.0, forward=-10.0, elbow=-18.0),
                       {"spine": (6.0, 0.0, 0.0), "chest": (4.0, 0.0, 0.0),
                        "neck": (4.0, 0.0, 0.0), "head": (1.0, 0.0, 0.0)},
                       eyes(0.0), brows(0.002, 1.0), mouth(0.002, 0.0))),   # blink
    (1.75, merge_poses(sitting(), arms(up=-2.0, forward=-6.0, elbow=-10.0),
                       {"spine": (3.0, 0.0, 0.0), "neck": (2.0, 0.0, 0.0)},
                       eyes(1.0), brows(0.003, 3.0), mouth(0.003, 0.0))),
    # stretch + yawn
    (2.35, merge_poses(sitting(thigh=-76.0, shin=78.0),
                       arms(up=150.0, forward=-6.0, elbow=-16.0),
                       {"spine": (-7.0, 0.0, 0.0), "chest": (-5.0, 0.0, 0.0),
                        "neck": (-8.0, 0.0, 0.0), "head": (-11.0, 0.0, 0.0)},
                       expression("yawn"))),
    (2.90, merge_poses(sitting(thigh=-72.0, shin=74.0),
                       arms(up=120.0, forward=-4.0, elbow=-14.0),
                       {"spine": (-4.0, 0.0, 0.0), "chest": (-3.0, 0.0, 0.0),
                        "neck": (-4.0, 0.0, 0.0), "head": (-6.0, 0.0, 0.0)},
                       eyes(0.55), brows(0.0035, 4.0), mouth(0.0, 10.0))),
    # lean forward, hands on the mattress
    (3.30, merge_poses(sitting(hip_drop=0.125, thigh=-58.0, shin=70.0),
                       arms(up=26.0, forward=-34.0, elbow=-14.0),
                       {"spine": (26.0, 0.0, 0.0), "chest": (10.0, 0.0, 0.0),
                        "neck": (2.0, 0.0, 0.0), "head": (-2.0, 0.0, 0.0)},
                       eyes(0.85), brows(0.001, 0.0), mouth(-0.002, 2.0))),
    # push up / stand
    (3.65, merge_poses({"root": {"loc": (0.0, -0.045, 0.0)},
                        "thigh.R": (-34.0, 0.0, -3.0), "thigh.L": (-30.0, 0.0, 3.0),
                        "shin.R": (44.0, 0.0, 0.0), "shin.L": (40.0, 0.0, 0.0),
                        "foot.R": (-14.0, 0.0, 0.0), "foot.L": (-12.0, 0.0, 0.0)},
                       arms(up=14.0, forward=-20.0, elbow=-30.0),
                       {"spine": (20.0, 0.0, 0.0), "chest": (6.0, 0.0, 0.0),
                        "neck": (0.0, 0.0, 0.0), "head": (-3.0, 0.0, 0.0)},
                       eyes(0.8), brows(0.001, 1.0), mouth(0.001, 1.0))),
    (3.95, merge_poses(standing(),
                       {"root": {"loc": (0.0, 0.0, 0.0)},
                        "thigh.R": (-8.0, 0.0, -2.0), "thigh.L": (-6.0, 0.0, 2.0),
                        "shin.R": (10.0, 0.0, 0.0), "shin.L": (8.0, 0.0, 0.0),
                        "foot.R": (-2.0, 0.0, 0.0), "foot.L": (-2.0, 0.0, 0.0)},
                       arms(up=8.0, forward=-4.0, elbow=-14.0),
                       {"spine": (6.0, 0.0, 0.0), "chest": (2.0, 0.0, 0.0),
                        "head": (1.0, 0.0, 0.0)},
                       eyes(0.95), brows(0.002, 2.0), mouth(0.002, 0.0))),
]
# then the walk runs from 3.95 to DURATION


def pose_at(t, root_xy=(SIT_AT[0], SIT_AT[1])):
    """Return (pose, (x, z)) at time t (seconds)."""
    t = max(0.0, min(t, DURATION))
    if t >= 3.95:
        # walk forward out of the room
        span = DURATION - 3.95
        u = (t - 3.95) / span
        phase = (t - 3.95) * 2 * math.pi * 1.55
        base = walk_pose(phase, amount=min(1.0, 0.35 + 2.2 * (t - 3.95)))
        pose = merge_poses(base, eyes(1.0), brows(0.002, 2.0), mouth(0.002, 0.0))
        x = _blend(-0.62, WALK_END[0], ease(u))
        z = _blend(0.42, WALK_END[1], ease(u))
        return pose, (x, z)

    # keyframed section
    for i in range(len(KEYS) - 1):
        t0, p0 = KEYS[i]
        t1, p1 = KEYS[i + 1]
        if t0 <= t <= t1:
            u = ease((t - t0) / max(t1 - t0, 1e-6))
            pose = lerp_pose(p0, p1, u)
            # root travel: sit -> stand
            k = max(0.0, min(1.0, (t - 3.30) / 0.65))
            x = _blend(SIT_AT[0], -0.62, ease(k))
            z = _blend(SIT_AT[1], 0.42, ease(k))
            return pose, (x, z)
    pose = KEYS[-1][1]
    return pose, (SIT_AT[0], SIT_AT[1])
