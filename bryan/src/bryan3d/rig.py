"""Skeleton, skin weights and pose evaluation for Bryan.

The rig is a plain FK hierarchy of joints placed in world space at rest. Posing
is `p' = M_bone @ (p - rest_head)` blended by weights — the exact convention the
GLB skin uses, so the preview and the exported asset deform identically.

Facial controls are ordinary joints too (jaw, eyelids, brows, mouth corners), so
the same file drives body animation, expressions and the GLB animation clips.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .mesh import Mesh, axis_angle, normalize


@dataclass
class Joint:
    name: str
    head: tuple
    parent: str | None = None
    # local rotation order-friendly euler degrees (x pitch, y yaw, z roll)
    rot: tuple = (0.0, 0.0, 0.0)
    loc: tuple = (0.0, 0.0, 0.0)
    category: str = "body"

    def rest_head(self):
        return np.asarray(self.head, float)

    def matrix(self):
        m = axis_angle((0, 0, 1), self.rot[2]) @ axis_angle((0, 1, 0), self.rot[1]) @ axis_angle((1, 0, 0), self.rot[0])
        if any(abs(v) > 1e-9 for v in self.loc):
            m = m @ np.array([[1, 0, 0, self.loc[0]], [0, 1, 0, self.loc[1]], [0, 0, 1, self.loc[2]], [0, 0, 0, 1]], float)
        return m


class Skeleton:
    def __init__(self, joints: list[Joint]):
        self.joints = joints
        self.by_name = {j.name: j for j in joints}
        self.order = self._topological()
        self.children = {j.name: [] for j in joints}
        for j in joints:
            if j.parent is not None:
                self.children[j.parent].append(j.name)
        self.slots = []

    def _topological(self):
        order, seen = [], set()

        def visit(j):
            if j.name in seen:
                return
            if j.parent is not None:
                visit(self.by_name[j.parent])
            seen.add(j.name)
            order.append(j.name)

        for j in self.joints:
            visit(j)
        return order

    def rest_head(self, name):
        return self.by_name[name].rest_head()

    def world_matrices(self):
        out = {}
        for name in self.order:
            j = self.by_name[name]
            local = np.eye(4)
            if j.parent is not None:
                ph = self.by_name[j.parent].rest_head()
                local[0, 3], local[1, 3], local[2, 3] = (j.rest_head() - ph)
            else:
                local[0, 3], local[1, 3], local[2, 3] = j.rest_head()
            out[name] = out[j.parent] @ local @ j.matrix() if j.parent else local @ j.matrix()
        return out

    def set_pose(self, pose: dict):
        for j in self.joints:
            j.rot = (0.0, 0.0, 0.0)
            j.loc = (0.0, 0.0, 0.0)
        for name, vals in pose.items():
            if name not in self.by_name:
                continue
            j = self.by_name[name]
            if isinstance(vals, dict):
                j.rot = tuple(vals.get("rot", (0, 0, 0)))
                j.loc = tuple(vals.get("loc", (0, 0, 0)))
            else:
                j.rot = tuple(vals)
        return self

    def clear(self):
        return self.set_pose({})

    # ------------------------------------------------------------------ #
    def transform_points(self, p, weights, slots):
        """weights: (N, K) float against `slots` (K,) joint names."""
        M = self.world_matrices()
        out = np.zeros_like(p)
        for k, name in enumerate(slots):
            w = weights[:, k : k + 1]
            if not np.any(w):
                continue
            m = M[name]
            q = p - self.rest_head(name)[None, :]
            q = q @ m[:3, :3].T + m[:3, 3]
            out += w * q
        return out


# --------------------------------------------------------------------------- #
# weights
# --------------------------------------------------------------------------- #
def segment_distance(p, a, b):
    ab = b - a
    t = np.clip(((p - a) @ ab) / max(float(ab @ ab), 1e-9), 0.0, 1.0)
    return np.linalg.norm(p - (a + t[:, None] * ab), axis=1)


def chain_weights(verts, skel: Skeleton, bones, power=4.0, eps=0.012, blend=1.0):
    """Inverse-distance weights over a restricted bone set (per body part)."""
    W = np.zeros((len(verts), len(bones)))
    for i, b in enumerate(bones):
        j = skel.by_name[b]
        head = j.rest_head()
        kids = skel.children.get(b, [])
        if kids:
            tail = skel.rest_head(kids[0])
        elif j.parent is not None:
            tail = head + (head - skel.rest_head(j.parent)) * 0.6 + np.array([0.0, 0.02, 0.0])
        else:
            tail = head + np.array([0.0, 0.1, 0.0])
        d = segment_distance(verts, head, tail)
        W[:, i] = 1.0 / (d + eps) ** power
    W = np.where(W < W.max(axis=1, keepdims=True) * 0.001, 0, W)
    W /= np.maximum(W.sum(axis=1, keepdims=True), 1e-9)
    return W


def rigid_weights(verts, bones):
    W = np.zeros((len(verts), len(bones)))
    W[:, 0] = 1.0
    return W


class Skin:
    """A mesh + the joints that deform it (max 4 influences per vertex)."""

    def __init__(self, mesh: Mesh, skel: Skeleton, slots, weights):
        self.mesh = mesh
        self.skel = skel
        self.slots = list(slots)
        w = np.asarray(weights, float)
        # limit to 4 influences
        if w.shape[1] > 4:
            order = np.argsort(-w, axis=1)[:, 4:]
            np.put_along_axis(w, order, 0.0, axis=1)
        s = w.sum(axis=1, keepdims=True)
        w = np.where(s > 1e-8, w / np.maximum(s, 1e-8), 0)
        # fall back to the first joint where a vertex got no weight
        empty = (s.ravel() <= 1e-8)
        if empty.any():
            w[empty, 0] = 1.0
        self.weights = w
        self.influences = [np.nonzero(w[i] > 1e-6)[0] for i in range(len(w))]

    def deformed(self):
        p = self.skel.transform_points(self.mesh.verts, self.weights, self.slots)
        return Mesh(p, self.mesh.tris, self.mesh.mats, self.mesh.smooth, self.mesh.name)


def skin_mesh(mesh: Mesh, skel: Skeleton, bones, custom=None, power=4.0):
    if custom is not None:
        slots, W = custom(skel)
    elif len(bones) == 1:
        slots, W = list(bones), rigid_weights(mesh.verts, bones)
    else:
        slots, W = list(bones), chain_weights(mesh.verts, skel, bones, power=power)
    return Skin(mesh, skel, slots, W)
