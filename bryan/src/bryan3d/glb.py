"""Minimal glTF 2.0 (.glb) exporter: static meshes and a rigged, skinned Bryan.

Two entry points:

    export_static(mesh, lib, path)      -> one primitive per material
    export_character(parts, skel, lib, path)  -> skinned mesh + joint hierarchy

The skinned export keeps Bryan fully usable outside this repo: joints carry the
rest skeleton, every vertex has up to four joint influences (the same weights the
software skinner uses) and materials become PBR metallic-roughness factors.
"""

import json
import struct

import numpy as np

from .render import Material, MaterialLib


# --------------------------------------------------------------------------- #
# helpers
# --------------------------------------------------------------------------- #
def _pad4(b, fill=b"\x00"):
    return b + fill * ((4 - len(b) % 4) % 4)


class GltfBuilder:
    def __init__(self):
        self.bin = bytearray()
        self.json = {
            "asset": {"version": "2.0", "generator": "bryan3d glb exporter"},
            "buffers": [{"byteLength": 0}],
            "bufferViews": [],
            "accessors": [],
            "materials": [],
            "meshes": [],
            "nodes": [],
            "scenes": [{"nodes": []}],
            "scene": 0,
        }
        self._mat_index = {}

    # ---- raw buffers ---------------------------------------------------- #
    def _view(self, arr, target=None):
        data = np.ascontiguousarray(arr).tobytes()
        off = len(self.bin)
        self.bin += _pad4(data)
        v = {"buffer": 0, "byteOffset": off, "byteLength": len(data)}
        if target:
            v["target"] = target
        self.json["bufferViews"].append(v)
        return len(self.json["bufferViews"]) - 1

    def accessor(self, arr, comp_type, type_, target=None, minmax=False):
        arr = np.asarray(arr)
        view = self._view(arr, target)
        acc = {
            "bufferView": view,
            "componentType": comp_type,
            "count": int(arr.shape[0]),
            "type": type_,
        }
        if minmax:
            acc["min"] = [float(x) for x in arr.min(axis=0)]
            acc["max"] = [float(x) for x in arr.max(axis=0)]
        self.json["accessors"].append(acc)
        return len(self.json["accessors"]) - 1

    # ---- materials ------------------------------------------------------ #
    def material(self, mat: Material):
        key = mat.name
        if key in self._mat_index:
            return self._mat_index[key]
        rgb = mat.rgb()  # linear
        col = [float(min(max(c, 0.0), 1.0)) for c in rgb] + [1.0]
        m = {
            "name": key,
            "pbrMetallicRoughness": {
                "baseColorFactor": col,
                "metallicFactor": float(mat.metallic),
                "roughnessFactor": float(mat.roughness),
            },
            "doubleSided": True,
        }
        if mat.emissive is not None:
            e = mat.emit()
            m["emissiveFactor"] = [float(min(max(c, 0.0), 1.0)) for c in e]
        self.json["materials"].append(m)
        self._mat_index[key] = len(self.json["materials"]) - 1
        return self._mat_index[key]

    # ---- writer --------------------------------------------------------- #
    def write(self, path):
        self.json["buffers"][0]["byteLength"] = len(self.bin)
        js = _pad4(json.dumps(self.json, separators=(",", ":")).encode("utf-8"), b" ")
        bin_ = _pad4(bytes(self.bin))
        total = 12 + 8 + len(js) + 8 + len(bin_)
        with open(path, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, total))
            f.write(struct.pack("<II", len(js), 0x4E4F534A))
            f.write(js)
            f.write(struct.pack("<II", len(bin_), 0x004E4942))
            f.write(bin_)
        return path


def _group_by_material(mesh):
    """Yield (material_name, triangle_index_array) groups."""
    groups = {}
    for i, m in enumerate(mesh.mats):
        groups.setdefault(m, []).append(i)
    for name, idx in groups.items():
        yield name, np.array(idx, np.int64)


# --------------------------------------------------------------------------- #
# static mesh
# --------------------------------------------------------------------------- #
def export_static(mesh, lib: MaterialLib, path, name="mesh"):
    g = GltfBuilder()
    prims = []
    for mat_name, tri_ids in _group_by_material(mesh):
        tris = mesh.tris[tri_ids]
        used = np.unique(tris)
        remap = -np.ones(int(mesh.verts.shape[0]), np.int64)
        remap[used] = np.arange(len(used))
        pos = mesh.verts[used].astype(np.float32)
        idx = remap[tris].astype(np.uint32).reshape(-1)
        mat = lib[mat_name] if mat_name in lib else Material(mat_name)
        prim = {
            "attributes": {
                "POSITION": g.accessor(pos, 5126, "VEC3", target=34962, minmax=True),
            },
            "indices": g.accessor(idx, 5125, "SCALAR", target=34963),
            "material": g.material(mat),
            "mode": 4,
        }
        # flat normals per vertex (faceted look preserved by splitting)
        tri_pos = pos[idx.reshape(-1, 3)]
        n = np.cross(tri_pos[:, 1] - tri_pos[:, 0], tri_pos[:, 2] - tri_pos[:, 0])
        ln = np.linalg.norm(n, axis=1, keepdims=True)
        n = n / np.maximum(ln, 1e-9)
        normals = np.repeat(n, 3, axis=0).astype(np.float32)
        prim["attributes"]["NORMAL"] = g.accessor(normals, 5126, "VEC3", target=34962)
        prims.append(prim)
    g.json["meshes"].append({"name": name, "primitives": prims})
    g.json["nodes"].append({"name": name, "mesh": 0})
    g.json["scenes"][0]["nodes"].append(0)
    return g.write(path)


# --------------------------------------------------------------------------- #
# skinned character
# --------------------------------------------------------------------------- #
def export_character(parts, skel, lib: MaterialLib, path, skin_fn=None):
    """Export Bryan as a single skinned mesh + joint hierarchy."""
    from .character import skin_slots

    g = GltfBuilder()

    joint_names = [j.name for j in skel.joints]
    jidx = {n: i for i, n in enumerate(joint_names)}

    # ---- gather geometry ------------------------------------------------ #
    verts, tris, mat_names, j4, w4 = [], [], [], [], []
    base = 0
    for p in parts:
        slots, W = skin_slots(p, skel)
        v = p.mesh.verts
        n = len(v)
        k = W.shape[1]
        cols = [jidx[s] for s in slots]
        jj = np.zeros((n, 4), np.uint16)
        ww = np.zeros((n, 4), np.float32)
        for i in range(4):
            if i < k:
                jj[:, i] = cols[i] if i < len(cols) else 0
                ww[:, i] = W[:, i]
        # renormalise
        s = ww.sum(axis=1, keepdims=True)
        ww = np.where(s > 1e-6, ww / np.maximum(s, 1e-6), np.array([1, 0, 0, 0], np.float32))
        verts.append(v)
        tris.append(p.mesh.tris + base)
        j4.append(jj)
        w4.append(ww)
        mat_names += list(p.mesh.mats)
        base += n
    V = np.vstack(verts).astype(np.float32)
    T = np.vstack(tris).astype(np.uint32)

    # ---- per-material primitives (triangle soup, one set of verts each) -- #
    groups = {}
    for i, m in enumerate(mat_names):
        groups.setdefault(m, []).append(i)
    Js = np.vstack(j4)
    Ws = np.vstack(w4)
    prims = []
    for mat_name, tri_ids in groups.items():
        sel = T[np.array(tri_ids)]                       # (m,3)
        flat = sel.reshape(-1)                            # (3m,)
        pos = V[flat]
        Jn = Js[flat]
        Wn = Ws[flat]
        tp = pos.reshape(-1, 3, 3)
        nrm = np.cross(tp[:, 1] - tp[:, 0], tp[:, 2] - tp[:, 0])
        ln = np.linalg.norm(nrm, axis=1, keepdims=True)
        nrm = (nrm / np.maximum(ln, 1e-9)).repeat(3, axis=0).astype(np.float32)
        idx = np.arange(len(flat), dtype=np.uint32)
        mat = lib[mat_name] if mat_name in lib else Material(mat_name)
        prim = {
            "attributes": {
                "POSITION": g.accessor(pos.astype(np.float32), 5126, "VEC3", target=34962, minmax=True),
                "NORMAL": g.accessor(nrm, 5126, "VEC3", target=34962),
                "JOINTS_0": g.accessor(Jn.astype(np.uint16), 5123, "VEC4", target=34962),
                "WEIGHTS_0": g.accessor(Wn.astype(np.float32), 5126, "VEC4", target=34962),
            },
            "indices": g.accessor(idx, 5125, "SCALAR", target=34963),
            "material": g.material(mat),
            "mode": 4,
        }
        prims.append(prim)

    # ---- joints --------------------------------------------------------- #
    nodes = g.json["nodes"]
    nodes.append({"name": "Bryan", "children": []})     # 0 = mesh node
    first_joint = len(nodes)
    for j in skel.joints:
        local = list(np.asarray(j.rest_head(), float) -
                     (np.asarray(skel.by_name[j.parent].rest_head(), float)
                      if j.parent else np.zeros(3)))
        nodes.append({
            "name": j.name,
            "translation": [float(x) for x in local],
            "children": [],
        })
    for i, j in enumerate(skel.joints):
        node_i = first_joint + i
        if j.parent:
            nodes[first_joint + jidx[j.parent]]["children"].append(node_i)
        else:
            nodes[0]["children"].append(node_i)

    ibms = []
    for j in skel.joints:
        h = np.asarray(j.rest_head(), float)
        m = np.eye(4)
        m[:3, 3] = -h
        ibms.append(m.T.reshape(-1))                     # column-major
    ibm_acc = g.accessor(np.array(ibms, np.float32), 5126, "MAT4")

    g.json["skins"] = [{
        "name": "BryanRig",
        "joints": list(range(first_joint, first_joint + len(skel.joints))),
        "inverseBindMatrices": ibm_acc,
        "skeleton": first_joint,
    }]
    g.json["meshes"].append({"name": "Bryan", "primitives": prims})
    nodes[0]["mesh"] = 0
    nodes[0]["skin"] = 0
    g.json["scenes"][0]["nodes"].append(0)
    return g.write(path)
