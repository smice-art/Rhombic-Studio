# SPDX-FileCopyrightText: 2026 smice.art
# SPDX-License-Identifier: GPL-3.0-or-later

"""Swirlhedra – S-plate sculptures in the spirit of George Hart.

One S-shaped plate is drawn on a rhombus and copied onto the 2-fold axes of a
polyhedral rotation group (6, 12 or 30 plates). The plates get a thickness with
clean mitre joints and can be merged into one closed solid for 3D printing.
All plates are separate bodies inside ONE mesh (nothing is welded).
"""

import datetime
import json
import math
import os
import re

import bpy
import bmesh
from mathutils import Matrix, Vector

PHI = (1 + 5 ** 0.5) / 2
A = 1 / PHI          # icosahedral base: half short diagonal (long half diagonal = 1)
D = 1 / PHI ** 2     # icosahedral base: plane distance of the great star

ADDON_NAME = "Swirlhedra"
OBJ_NAME = "Swirlhedra"            # name for new objects; the object is found by its tag
OBJ_TAG = "swirlhedra"             # custom property that marks the generated object
LEGACY_OBJ_NAMES = ("RTK_Stern",)    # objects made by earlier versions
BEVEL_NAME = "Swirl_Bevel"
LEGACY_BEVEL_NAMES = ("RTK_Bevel",)
PAL = [(0.85, 0.72, 0.42), (0.37, 0.64, 0.60), (0.79, 0.44, 0.37), (0.45, 0.53, 0.78), (0.60, 0.75, 0.45)]


# ---------------------------------------------------------------- Helpers
def _rot(ax, th):
    return Matrix.Rotation(th, 3, Vector(ax).normalized())


def _basis(ez, ey):
    ez = Vector(ez).normalized(); ey = Vector(ey); ey = (ey - ez * ey.dot(ez)).normalized()
    return Matrix((ey.cross(ez), ey, ez)).transposed()       # Spalten: x, y, z


class _Snap:
    """Merge points within a tolerance. Plain rounding fails for values such as
    1/√3 = 0.57735, which sit exactly on a rounding boundary."""
    def __init__(self, tol=1e-5):
        self.tol, self.q, self.cells, self.n = tol, 1e-3, {}, 0

    def id(self, v):
        c = tuple(math.floor(x / self.q) for x in v)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for pid, p in self.cells.get((c[0] + dx, c[1] + dy, c[2] + dz), ()):
                        if (p - v).length < self.tol:
                            return pid
        pid = self.n; self.n += 1
        self.cells.setdefault(c, []).append((pid, Vector(v)))
        return pid


# ---------------------------------------------------------------- Base forms
# The plates always sit on the 2-fold axes of a rotation group. Every plate is
# 180° symmetric, so the number of plates = number of rotations / 2.
ICO_GENS = lambda: [_rot((0, 1, PHI), 2 * math.pi / 5), _rot((0, 0, 1), math.pi)]
R2 = 1 / math.sqrt(2)

# D presets: kind -> (label EN, label DE, icon, tooltip EN, tooltip DE)
KINDS = {
    'STAR':  ("Star", "Stern", 'SOLO_ON',
              "Plates pierce each other and close into a star polyhedron",
              "Platten durchdringen sich und schließen sich zum Sternkörper"),
    'INTER': ("Pierced", "Durchdrungen", 'SELECT_INTERSECT',
              "Plates pass through each other, no joints",
              "Platten stecken ineinander, ohne Stöße"),
    'CLOSED': ("Closed", "Geschlossen", 'MESH_ICOSPHERE',
               "Plates meet edge to edge and form the closed polyhedron",
               "Platten treffen sich Kante an Kante zum geschlossenen Körper"),
    'COMP':  ("Compound", "Verbund", 'MOD_INSTANCE',
              "Five closed cubes, interlocked like a puzzle",
              "Fünf geschlossene Würfel, ineinander verschränkt"),
    'EXPL':  ("Exploded", "Explodiert", 'FULLSCREEN_ENTER',
              "Plates float apart, no joints",
              "Platten schweben auseinander, ohne Stöße"),
}

# ey = direction of the long rhombus diagonal for the plate on the axis ez
BASES = {
    'TET': dict(en="Cube · 6", de="Würfel · 6", A=1.0, ez=(0, 0, 1), ey=(1, 1, 0),
                gens=lambda: [_rot((1, 1, 1), 2 * math.pi / 3), _rot((0, 0, 1), math.pi)],
                presets=[('INTER', .5), ('CLOSED', R2), ('EXPL', 1.0)]),
    'OCT': dict(en="Rhombic dodecahedron · 12", de="Rhombendodekaeder · 12", A=R2, ez=(1, 1, 0), ey=(1, -1, 0),
                gens=lambda: [_rot((0, 0, 1), math.pi / 2), _rot((1, 1, 1), 2 * math.pi / 3)],
                presets=[('INTER', .5), ('CLOSED', 1.0), ('EXPL', 1.3)]),
    'ICO': dict(en="Triacontahedron · 30", de="Triakontaeder · 30", A=1 / PHI, ez=(0, 0, 1), ey=(0, 1, 0),
                gens=ICO_GENS,
                presets=[('STAR', D), ('INTER', 1.0), ('CLOSED', PHI), ('EXPL', 2.0)]),
    # Medial rhombic triacontahedron: slimmer rhombus (41.8°), turned by 90°; all tips meet five-fold
    'MED': dict(en="Medial triacontahedron · 30", de="Mediales Triakontaeder · 30", A=1 / PHI ** 2,
                ez=(0, 0, 1), ey=(1, 0, 0), gens=ICO_GENS,
                presets=[('INTER', .45), ('STAR', 1 / PHI), ('EXPL', .85)]),
    # Compound of five cubes: 30 squares, turned by 45°
    'CUBES5': dict(en="Five cubes · 30", de="Fünf Würfel · 30", A=1.0, ez=(0, 0, 1), ey=(1, 1, 0), gens=ICO_GENS,
                   presets=[('INTER', .5), ('COMP', R2), ('EXPL', .95)]),
}
BASE_ORDER = ('TET', 'OCT', 'ICO', 'MED', 'CUBES5')


def _build_geo(spec):
    gens = spec['gens']()
    key = lambda m: tuple(round(v, 3) for row in m for v in row)
    seen = {key(Matrix.Identity(3)): Matrix.Identity(3)}
    todo = [Matrix.Identity(3)]
    while todo:
        m = todo.pop()
        for g in gens:
            n = m @ g
            k = key(n)
            if k not in seen:
                seen[k] = n
                todo.append(n)
    B = _basis(spec['ez'], spec['ey'])
    frames, normals = [], set()
    for e in seen.values():
        m = e @ B
        k = tuple(round(m[i][2], 3) for i in range(3))
        if k not in normals:
            normals.add(k)
            frames.append(m)
    # Colour groups: mutually orthogonal plates (icosahedral: 5 × 6), otherwise by axis
    n = len(frames)
    p = list(range(n))

    def f(x):
        while p[x] != x:
            x = p[x]
        return x
    for i, a in enumerate(frames):
        for j, b in enumerate(frames):
            if i != j and abs(sum(a[k][2] * b[k][2] for k in range(3))) < 1e-6:
                p[f(i)] = f(j)
    ids = sorted({f(i) for i in range(n)})
    if len(ids) < 2:
        ax = []
        for m in frames:
            k = tuple(abs(round(m[i][2], 3)) for i in range(3))
            if k not in ax:
                ax.append(k)
        groups = [ax.index(tuple(abs(round(m[i][2], 3)) for i in range(3))) for m in frames]
    else:
        groups = [ids.index(f(i)) for i in range(n)]
    return dict(frames=frames, groups=groups, A=spec['A'], presets=spec['presets'])


GEO = {k: _build_geo(v) for k, v in BASES.items()}


def geo(P):
    return GEO[P.base]


# ---------------------------------------------------------------- Outline
def _bez(p0, p1, p2, p3, n):
    o = []
    for i in range(1, n + 1):
        u = i / n
        v = 1 - u
        a, b, c, d = v * v * v, 3 * v * v * u, 3 * v * u * u, u * u * u
        o.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return o


def outline(P):
    """Outline as in the HTML studio (rhombus with corners (0,±1), (±Ag,0)); the free
    control points scale with the rhombus width of the base form."""
    n = P.res
    Ag = geo(P)['A']
    sx = Ag / A
    T = (Ag * P.s, 1 - P.s)
    E = (Ag * P.e, 1 - P.e)
    C = (P.cx * sx, P.cy)
    W = (P.wx * sx, P.wy)
    F = (P.fx * sx, P.fy)
    T2 = (Ag * P.s, -(1 - P.s))
    c1 = (W[0] + (W[0] - C[0]) * .6, W[1] + (W[1] - C[1]) * .6)
    c2 = (F[0] + (F[0] - T2[0]) * .5, F[1] + (F[1] - T2[1]) * .5)
    H = [(0.0, 1.0), T] + _bez(T, E, C, W, n) + _bez(W, c1, c2, F, n) + [T2, (0.0, -1.0)]
    N = [(-x, -y) for x, y in H]          # 180°-Punktsymmetrie
    pts = H + N[1:-1]
    # counter-clockwise -> the face normal points outwards
    area = sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))
    return pts if area > 0 else pts[::-1]


def is_simple(p):
    n = len(p)
    cr = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    for i in range(n):
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            a, b, c, d = p[i], p[(i + 1) % n], p[j], p[(j + 1) % n]
            if cr(a, b, c) * cr(a, b, d) < 0 and cr(c, d, a) * cr(c, d, b) < 0:
                return False
    return True


def _levels(P):
    t = P.thickness
    if t <= 0:
        return None
    z0 = {'IN': -t, 'MID': -t / 2, 'OUT': 0.0}[P.direction]
    return z0, z0 + t


def _solve(rows, rhs):
    """Least-squares solution of 2–5 plane equations n·p = d."""
    M = Matrix(((0, 0, 0), (0, 0, 0), (0, 0, 0)))
    b = Vector((0, 0, 0))
    for n, d in zip(rows, rhs):
        for r in range(3):
            for c in range(3):
                M[r][c] += n[r] * n[c]
            b[r] += n[r] * d
    return M.inverted_safe() @ b


# ---------------------------------------------------------------- Mesh
def build_mesh(me, P):
    """All plates. With thickness: closed solids with mitres at every joint.
    If an outline point lies on several plates (shared edge, tip), its offset point is
    the intersection of the offset planes of all plates involved."""
    pts = outline(P)
    k = len(pts)
    G = geo(P)
    FR = G['frames']; NP = len(FR)
    W = [[m @ Vector((x, y, P.dist)) for x, y in pts] for m in FR]
    N = [m.col[2].copy() for m in FR]
    lv = _levels(P)
    verts, faces, mats = [], [], []

    def mat(i, lay=0):                       # lay: 0 outer, 1 edge, 2 inner
        if P.color_mode == 'GROUPS':
            return G['groups'][i] % 5
        if P.color_mode == 'LAYERS':
            return 5 + lay
        return 0
    if lv is None:
        for i in range(NP):
            base = len(verts)
            verts += W[i]
            faces.append(list(range(base, base + k)))
            mats.append(mat(i))
    else:
        snap = _Snap()
        key = snap.id
        share, canon = {}, {}
        for i in range(NP):
            for j, v in enumerate(W[i]):
                kk = key(v)
                share.setdefault(kk, set()).add(i)
                W[i][j] = canon.setdefault(kk, v)   # shared points bit-identical

        def off(i, v, h):
            pl = sorted(share[key(v)])
            if len(pl) == 1:
                return v + N[i] * h
            rows = [N[j] for j in pl]
            rhs = [N[j].dot(v) + h for j in pl]
            if len(pl) == 2:                      # Kante: senkrecht zur Kantenrichtung bleiben
                e = N[pl[0]].cross(N[pl[1]]).normalized()
                rows.append(e)
                rhs.append(e.dot(v))
            return _solve(rows, rhs)

        z0, z1 = lv

        def level(i, h):
            """Outline points at height h, with the mitre blending out smoothly at T."""
            V = W[i]
            out = [off(i, v, h) for v in V]
            if h == 0 or P.blend <= 0:
                return out
            cnt = [len(share[key(v)]) for v in V]
            for j in range(k):
                if cnt[j] != 2:
                    continue
                d = out[j] - (V[j] + N[i] * h)          # mitre offset within the plate plane
                L = P.blend * d.length
                if L < 1e-9:
                    continue
                for step in (-1, 1):                    # find the direction of the free curve
                    if cnt[(j + step) % k] != 1:
                        continue
                    acc, a = 0.0, j
                    while True:
                        b = (a + step) % k
                        if cnt[b] != 1:
                            break
                        acc += (V[b] - V[a]).length
                        if acc >= L:
                            break
                        out[b] = out[b] + d * (0.5 + 0.5 * math.cos(math.pi * acc / L))
                        a = b
            return out

        for i in range(NP):
            b = len(verts)
            verts += level(i, z0)
            verts += level(i, z1)
            faces.append([b + k + j for j in range(k)])               # top (normal outwards)
            faces.append([b + j for j in reversed(range(k))])         # bottom
            for j in range(k):
                j2 = (j + 1) % k
                faces.append([b + j, b + j2, b + k + j2, b + k + j])  # rim
            mats += [mat(i, 0), mat(i, 2)] + [mat(i, 1)] * k
    me.clear_geometry()
    me.from_pydata(verts, [], faces)
    for poly, m in zip(me.polygons, mats):
        poly.material_index = m
    _smooth(me, P)
    me.update()
    return pts


def _smooth(me, P):
    """Auto Smooth ohne Modifier: glatt schattieren + scharfe Kanten nach Winkel markieren."""
    if P.auto_smooth:
        me.shade_smooth()
        me.set_sharp_from_angle(angle=P.smooth_angle)
    else:
        me.shade_flat()


# ---------------------------------------------------------------- Bevel & Subdivision guard
SUBSURF_BLOCKED = {"n": 0}


def _sync_bevel(ob, P):
    """Bevel modifier instead of Subdivision: rounds the plate edges and works with n-gons."""
    for name in LEGACY_BEVEL_NAMES:            # bevel from earlier versions
        old = ob.modifiers.get(name)
        if old:
            ob.modifiers.remove(old)
    mod = ob.modifiers.get(BEVEL_NAME)
    if not P.bevel:
        if mod:
            ob.modifiers.remove(mod)
        return
    if not mod:
        mod = ob.modifiers.new(BEVEL_NAME, 'BEVEL')
    mod.width = P.bevel_width
    mod.segments = P.bevel_segments
    mod.limit_method = 'ANGLE'
    mod.angle_limit = math.radians(30)
    mod.use_clamp_overlap = True
    mod.profile = 0.5
    mod.miter_outer = 'MITER_ARC'


def _block_subsurf(ob):
    """Subdivision of n-gons with hundreds of corners crashes OpenSubdiv, so every
    active Subdivision modifier on the generated object is switched off."""
    n = 0
    for m in ob.modifiers:
        if m.type == 'SUBSURF' and (m.show_viewport or m.show_render):
            m.show_viewport = m.show_render = False
            n += 1
    if n:
        SUBSURF_BLOCKED["n"] += n
    return n


@bpy.app.handlers.persistent
def _guard_handler(scene, depsgraph=None):
    """Also catches a Subdivision modifier added by hand, before it is evaluated."""
    ob = get_obj(scene, scan=False)
    if ob and any(m.type == 'SUBSURF' and m.show_viewport for m in ob.modifiers):
        _block_subsurf(ob)


# ---------------------------------------------------------------- Object / update
LAYER_MATS = ("Swirl_Outer", "Swirl_Edge", "Swirl_Inner")


def _set_layer_colors(P):
    for name, c in zip(LAYER_MATS, (P.col_out, P.col_rim, P.col_in)):
        mat = bpy.data.materials.get(name)
        if not mat:
            continue
        mat.diffuse_color = (*c, 1)
        bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (*c, 1)


def _materials(me):
    if len(me.materials) == 8:
        return
    me.materials.clear()
    for g, c in enumerate(PAL + [(0.85, 0.72, 0.42), (0.20, 0.16, 0.12), (0.37, 0.64, 0.60)]):
        name = f"Swirl_Group_{g + 1}" if g < 5 else LAYER_MATS[g - 5]
        mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        mat.diffuse_color = (*c, 1)
        if hasattr(mat, "use_nodes") and not mat.use_nodes:   # always on in Blender 5
            mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (*c, 1)
            bsdf.inputs["Roughness"].default_value = 0.55
        me.materials.append(mat)


def get_obj(scene=None, scan=True):
    """The generated object of this scene: found by its stored name (fast), else by its tag."""
    scene = scene or bpy.context.scene
    if scene is None:
        return None
    for name in (scene.rtk.obj_name,) + LEGACY_OBJ_NAMES:
        ob = bpy.data.objects.get(name) if name else None
        if ob and ob.type == 'MESH' and (ob.get(OBJ_TAG) or name in LEGACY_OBJ_NAMES) and scene in ob.users_scene:
            return ob
    if scan and scene.rtk.obj_name:         # renamed by the user
        for ob in scene.objects:
            if ob.type == 'MESH' and ob.get(OBJ_TAG):
                return ob
    return None


def ensure_obj(context):
    ob = get_obj(context.scene)
    if ob:
        return ob
    me = bpy.data.meshes.new(OBJ_NAME)
    ob = bpy.data.objects.new(OBJ_NAME, me)
    ob[OBJ_TAG] = True
    (context.collection or context.scene.collection).objects.link(ob)
    context.scene.rtk.obj_name = ob.name
    _materials(me)
    return ob


def joint_info(P, pts):
    """How many outline points are shared by 2, 3 … plates (do the plates touch?)"""
    snap = _Snap()
    cnt = {}
    for m in geo(P)['frames']:
        for x, y in pts:
            kk = snap.id(m @ Vector((x, y, P.dist)))
            cnt[kk] = cnt.get(kk, 0) + 1
    vals = [c for c in cnt.values() if c > 1]
    P.j_n2 = sum(1 for c in vals if c == 2)
    P.j_n3 = sum(1 for c in vals if c >= 3)
    P.j_nmax = max(vals, default=1)


def refresh(context):
    P = context.scene.rtk
    ob = get_obj(context.scene)
    if not ob:
        return
    if P.obj_name != ob.name:
        P.obj_name = ob.name
    ob[OBJ_TAG] = True
    _block_subsurf(ob)                       # before the mesh is rebuilt
    _materials(ob.data)
    _set_layer_colors(P)
    pts = build_mesh(ob.data, P)
    P.valid = is_simple(pts)
    joint_info(P, pts)
    _sync_bevel(ob, P)
    ob.scale = (P.size,) * 3


_MUTE = {"on": False}       # loading a preset: set all values first, then rebuild ONCE


def _upd(self, context):
    if not _MUTE["on"]:
        refresh(context)


def _upd_base(self, context):
    pre = dict(GEO[self.base]['presets'])
    for k in ('STAR', 'COMP', 'CLOSED'):               # prefer the closed form
        if k in pre:
            self.dist = pre[k]                          # triggers refresh
            return


def _upd_col(self, context):
    if get_obj(context.scene):
        _set_layer_colors(context.scene.rtk)


DEF = dict(s=.22141, e=.47815, wx=.0417, wy=-.0291, cx=.35063, cy=.37955, fx=-.0529, fy=-.5666)


class RTKProps(bpy.types.PropertyGroup):
    s:  bpy.props.FloatProperty(name="Straight tip", default=DEF['s'], min=.02, max=.6, step=.1, precision=4, update=_upd)
    e:  bpy.props.FloatProperty(name="Edge handle E", default=DEF['e'], min=.05, max=.95, step=.1, precision=4, update=_upd)
    wx: bpy.props.FloatProperty(name="W · x", default=DEF['wx'], min=-.4, max=.4, step=.1, precision=4, update=_upd)
    wy: bpy.props.FloatProperty(name="W · y", default=DEF['wy'], min=-.4, max=.4, step=.1, precision=4, update=_upd)
    cx: bpy.props.FloatProperty(name="C · x", default=DEF['cx'], min=-.2, max=.9, step=.1, precision=4, update=_upd)
    cy: bpy.props.FloatProperty(name="C · y", default=DEF['cy'], min=-.2, max=1, step=.1, precision=4, update=_upd)
    fx: bpy.props.FloatProperty(name="F · x", default=DEF['fx'], min=-.6, max=.6, step=.1, precision=4, update=_upd)
    fy: bpy.props.FloatProperty(name="F · y", default=DEF['fy'], min=-.95, max=0, step=.1, precision=4, update=_upd)
    res: bpy.props.IntProperty(name="Curve resolution", default=24, min=4, max=200, update=_upd)
    base: bpy.props.EnumProperty(name="Base", update=_upd_base, default='ICO', items=[
        ('TET', "Cube · 6", "6 plates on the cube faces (tetrahedral group)"),
        ('OCT', "Rhombic dodecahedron · 12", "12 plates (octahedral group)"),
        ('ICO', "Triacontahedron · 30", "30 plates (icosahedral group) – the original"),
        ('MED', "Medial triacontahedron · 30", "30 slim rhombi, all tips meet five-fold"),
        ('CUBES5', "Five cubes · 30", "30 square plates: compound of five interlocked cubes")])
    dist: bpy.props.FloatProperty(name="Plane distance D", default=D, min=.05, max=2.5, step=.5, precision=4, update=_upd,
                                  description="Distance of the plate planes from the centre")
    thickness: bpy.props.FloatProperty(name="Thickness", default=.03, min=0, max=.2, step=.1, precision=4, update=_upd)
    blend: bpy.props.FloatProperty(name="Mitre run-out", default=8, min=0, max=15, update=_upd,
                                   description="Length of the smooth transition at T, as a multiple of the mitre offset (0 = hard step)")
    direction: bpy.props.EnumProperty(name="Thickness direction", update=_upd, items=[
        ('IN', "inward", ""), ('MID', "both sides", ""), ('OUT', "outward", "")])
    size: bpy.props.FloatProperty(name="Scale", default=1, min=.01, max=100, update=_upd,
                                  description="Rhombus length = 2 × scale (Blender units)")
    bevel: bpy.props.BoolProperty(name="Bevel edges", default=False, update=_upd,
                                  description="Round the plate edges with a Bevel modifier (works with the n-gon faces, unlike Subdivision)")
    bevel_width: bpy.props.FloatProperty(name="Width", default=.003, min=0, max=.05, step=.01, precision=4, update=_upd)
    bevel_segments: bpy.props.IntProperty(name="Segments", default=3, min=1, max=8, update=_upd)
    color_mode: bpy.props.EnumProperty(name="Colour", update=_upd, items=[
        ('GROUPS', "Groups", ""), ('MONO', "Single colour", ""), ('LAYERS', "Outer / Edge / Inner", "")])
    col_out: bpy.props.FloatVectorProperty(name="Outer", subtype='COLOR', size=3, min=0, max=1,
                                           default=(0.85, 0.72, 0.42), update=_upd_col)
    col_rim: bpy.props.FloatVectorProperty(name="Edge", subtype='COLOR', size=3, min=0, max=1,
                                           default=(0.20, 0.16, 0.12), update=_upd_col)
    col_in: bpy.props.FloatVectorProperty(name="Inner", subtype='COLOR', size=3, min=0, max=1,
                                          default=(0.37, 0.64, 0.60), update=_upd_col)
    auto_smooth: bpy.props.BoolProperty(name="Auto Smooth", default=True, update=_upd,
                                        description="Smooth shading, edges above the angle stay sharp")
    smooth_angle: bpy.props.FloatProperty(name="Angle", subtype='ANGLE', default=math.radians(30),
                                          min=0, max=math.pi, update=_upd)
    lang: bpy.props.EnumProperty(name="Language", items=[('EN', "EN", "English"), ('DE', "DE", "Deutsch")], default='EN')
    valid: bpy.props.BoolProperty(default=True, options={'HIDDEN'})
    obj_name: bpy.props.StringProperty(options={'HIDDEN'})
    j_n2: bpy.props.IntProperty(options={'HIDDEN'})
    j_n3: bpy.props.IntProperty(options={'HIDDEN'})
    j_nmax: bpy.props.IntProperty(default=1, options={'HIDDEN'})
    preset_name: bpy.props.StringProperty(name="Preset name", default="My star",
                                          description="Name under which the current settings are saved")


# ---------------------------------------------------------------- Presets (JSON, same format as the HTML studio)
PRESET_FORMAT = "rhomb-studio-preset"
OUTLINE_KEYS = ("s", "e", "wx", "wy", "cx", "cy", "fx", "fy")


def preset_dir():
    """Writable preset folder, shared by all .blend files.
    As an extension: the extension's own user directory (the add-on folder may be read-only)."""
    try:
        return bpy.utils.extension_path_user(__package__, path="presets", create=True)
    except (ValueError, TypeError):         # installed as a legacy add-on
        return bpy.utils.user_resource('SCRIPTS', path=os.path.join("presets", "swirlhedra"), create=True)


def _safe_name(name):
    name = re.sub(r"[^\w \-.]", "", name, flags=re.UNICODE).strip().strip(".")
    return name[:60] or "Preset"


def _lin2srgb(c):
    c = max(0.0, min(1.0, c))
    return c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055


def _srgb2lin(c):
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _hex(col):
    return "#" + "".join(f"{round(_lin2srgb(v) * 255):02x}" for v in col[:3])


def _unhex(h):
    h = h.lstrip("#")
    return tuple(_srgb2lin(int(h[i:i + 2], 16) / 255) for i in (0, 2, 4))


def preset_data(P, name):
    return {
        "format": PRESET_FORMAT, "version": 1, "name": name, "source": "blender",
        "created": datetime.datetime.now().isoformat(timespec="seconds"),
        "outline": {k: round(getattr(P, k), 5) for k in OUTLINE_KEYS},
        "res": P.res,
        "base": P.base, "dist": round(P.dist, 6),
        "thickness": round(P.thickness, 5), "blend": round(P.blend, 3), "direction": P.direction.lower(),
        "scale": round(P.size, 5),
        "bevel": {"on": P.bevel, "width": round(P.bevel_width, 5), "segments": P.bevel_segments},
        "smooth": {"on": P.auto_smooth, "angle_deg": round(math.degrees(P.smooth_angle), 2)},
        "color": {"mode": P.color_mode.lower(), "outer": _hex(P.col_out), "edge": _hex(P.col_rim), "inner": _hex(P.col_in)},
    }


def apply_preset(context, d):
    """Apply all values of a preset (missing keys stay as they are) and rebuild once."""
    if d.get("format") != PRESET_FORMAT:
        raise ValueError("not a Swirlhedra preset")
    P = context.scene.rtk
    skipped = []
    _MUTE["on"] = True
    try:
        for k, v in d.get("outline", {}).items():
            if k in OUTLINE_KEYS:
                setattr(P, k, float(v))
        if "res" in d:
            P.res = int(d["res"])
        if d.get("base") in BASES:
            P.base = d["base"]
        elif "base" in d:
            skipped.append("base")
        if "dist" in d:
            P.dist = float(d["dist"])
        if "thickness" in d:
            P.thickness = float(d["thickness"])
        if "blend" in d:
            P.blend = float(d["blend"])
        if str(d.get("direction", "")).upper() in ('IN', 'MID', 'OUT'):
            P.direction = d["direction"].upper()
        if "scale" in d:
            P.size = float(d["scale"])
        b = d.get("bevel", {})
        if "on" in b: P.bevel = bool(b["on"])
        if "width" in b: P.bevel_width = float(b["width"])
        if "segments" in b: P.bevel_segments = int(b["segments"])
        sm = d.get("smooth", {})
        if "on" in sm: P.auto_smooth = bool(sm["on"])
        if "angle_deg" in sm: P.smooth_angle = math.radians(float(sm["angle_deg"]))
        c = d.get("color", {})
        if str(c.get("mode", "")).upper() in ('GROUPS', 'MONO', 'LAYERS'):
            P.color_mode = c["mode"].upper()
        for key, prop in (("outer", "col_out"), ("edge", "col_rim"), ("inner", "col_in")):
            if isinstance(c.get(key), str) and len(c[key].lstrip("#")) == 6:
                setattr(P, prop, _unhex(c[key]))
        P.preset_name = str(d.get("name", P.preset_name))
    finally:
        _MUTE["on"] = False
    if get_obj(context.scene):
        refresh(context)
    return skipped


def list_presets():
    out = []
    folder = preset_dir()
    for fn in os.listdir(folder):
        if fn.lower().endswith(".json"):
            path = os.path.join(folder, fn)
            name = fn[:-5]
            try:
                with open(path, encoding="utf-8") as f:
                    d = json.load(f)
                name = d.get("name") or name
                base = d.get("base", "")
            except Exception:
                base = "?"
            out.append((name, path, base))
    return sorted(out, key=lambda t: t[0].lower())


# ---------------------------------------------------------------- Operators
class RTK_OT_create(bpy.types.Operator):
    bl_idname = "rtk.create"
    bl_label = "Create star"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        ensure_obj(context)
        refresh(context)
        return {'FINISHED'}


class RTK_OT_dist(bpy.types.Operator):
    """Set the plane distance to a known polyhedron"""
    bl_idname = "rtk.dist_preset"
    bl_label = "D preset"
    bl_options = {'REGISTER', 'UNDO'}
    value: bpy.props.FloatProperty()
    kind: bpy.props.StringProperty()

    @classmethod
    def description(cls, context, props):
        k = KINDS.get(props.kind)
        if not k:
            return cls.__doc__
        de = context.scene.rtk.lang == 'DE'
        return f"{k[4] if de else k[3]}  (D = {props.value:.4f})"

    def execute(self, context):
        context.scene.rtk.dist = self.value
        return {'FINISHED'}


class RTK_OT_base(bpy.types.Operator):
    """Choose the base polyhedron"""
    bl_idname = "rtk.set_base"
    bl_label = "Base"
    bl_options = {'REGISTER', 'UNDO'}
    base: bpy.props.StringProperty()

    def execute(self, context):
        context.scene.rtk.base = self.base
        return {'FINISHED'}


class RTK_MT_base(bpy.types.Menu):
    """Choose the base form"""
    bl_idname = "RTK_MT_base"
    bl_label = "Base"

    def draw(self, context):
        P = context.scene.rtk
        for k in BASE_ORDER:
            lab = BASES[k]['de'] if P.lang == 'DE' else BASES[k]['en']
            op = self.layout.operator("rtk.set_base", text=lab, icon='CHECKBOX_HLT' if P.base == k else 'CHECKBOX_DEHLT')
            op.base = k


class RTK_OT_reset(bpy.types.Operator):
    bl_idname = "rtk.reset"
    bl_label = "Reset outline"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        for k, v in DEF.items():
            setattr(context.scene.rtk, k, v)
        return {'FINISHED'}


class RTK_OT_print(bpy.types.Operator):
    """Copy with thickness (and bevel) applied, all plates merged by exact boolean into one closed solid"""
    bl_idname = "rtk.print_version"
    bl_label = "Create print version"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        src = get_obj(context.scene)
        if not src or context.scene.rtk.thickness <= 0:
            self.report({'ERROR'}, "Create the star first and set thickness > 0")
            return {'CANCELLED'}
        P = context.scene.rtk
        me = src.data.copy()                 # without modifiers: bevel comes after the union
        ob = bpy.data.objects.new(src.name + "_print", me)
        ob.matrix_world = src.matrix_world
        (src.users_collection[0] if src.users_collection else context.scene.collection).objects.link(ob)
        # 1) Merge the joints: the mitre faces of two neighbouring plates lie exactly
        #    on top of each other -> delete both faces, then weld the points.
        bm = bmesh.new()
        bm.from_mesh(me)
        snap = _Snap()
        rk = lambda f: frozenset(snap.id(v.co) for v in f.verts)
        seen = {}
        for f in bm.faces:
            seen.setdefault(rk(f), []).append(f)
        dup = [f for fs in seen.values() if len(fs) > 1 for f in fs]
        bmesh.ops.delete(bm, geom=dup, context='FACES_ONLY')
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context='EDGES')
        # 2) Union the interpenetrating plates with an exact boolean
        bmesh.ops.triangulate(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        mod = ob.modifiers.new("Union", 'BOOLEAN')
        mod.operation = 'UNION'
        mod.solver = 'EXACT'
        mod.use_self = True
        mod.operand_type = 'COLLECTION'
        tmp = bpy.data.collections.new("_swirl_empty")
        mod.collection = tmp
        me2 = bpy.data.meshes.new_from_object(ob.evaluated_get(context.evaluated_depsgraph_get()))
        ob.modifiers.clear()
        bpy.data.collections.remove(tmp)
        ob.data = me2
        bpy.data.meshes.remove(me)
        bm = bmesh.new()
        bm.from_mesh(me2)
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6)
        bm.to_mesh(me2)
        bm.free()
        # 3) bevel the merged solid, so the joints stay closed
        if P.bevel and P.bevel_width > 0:
            _sync_bevel(ob, P)
            me3 = bpy.data.meshes.new_from_object(ob.evaluated_get(context.evaluated_depsgraph_get()))
            ob.modifiers.clear()
            ob.data = me3
            bpy.data.meshes.remove(me2)
            me2 = me3
        src.hide_set(True)
        for o in context.selected_objects:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        self.report({'INFO'}, f"Print version: {len(me2.polygons)} faces")
        return {'FINISHED'}


# ---------------------------------------------------------------- UI
class RTK_PT_panel(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Swirlhedra"
    bl_label = ADDON_NAME

    def draw_header_preset(self, context):
        self.layout.prop(context.scene.rtk, "lang", expand=True)

    def draw(self, context):
        P = context.scene.rtk
        t = (lambda en, de: de) if P.lang == 'DE' else (lambda en, de: en)
        L = self.layout
        ob = get_obj(context.scene)
        if not ob:
            L.operator("rtk.create", text=t("Create star", "Stern erzeugen"), icon='MESH_ICOSPHERE')
            return
        b = L.box()
        b.label(text="Presets", icon='PRESET')
        b.menu("RTK_MT_presets", text=t("Load preset…", "Preset laden …"), icon='DOWNARROW_HLT')
        r = b.row(align=True)
        r.prop(P, "preset_name", text="")
        r.operator("rtk.preset_save", text="", icon='FILE_TICK')
        r.operator("rtk.preset_delete", text="", icon='TRASH')
        r = b.row(align=True)
        r.operator("rtk.preset_import", text=t("Import", "Importieren"), icon='IMPORT')
        r.operator("rtk.preset_export", text=t("Export", "Exportieren"), icon='EXPORT')
        b = L.box()
        b.label(text=t("Outline", "Kontur"))
        c = b.column(align=True)
        c.prop(P, "s", text=t("Straight tip", "Spitze gerade"), slider=True)
        c.prop(P, "e", text=t("Edge handle E", "E auf Kante"), slider=True)
        for a, bb in (("wx", "wy"), ("cx", "cy"), ("fx", "fy")):
            r = c.row(align=True)
            r.prop(P, a, slider=True)
            r.prop(P, bb, slider=True)
        b.prop(P, "res", text=t("Curve resolution", "Kurvenauflösung"))
        if not P.valid:
            b.label(text=t("Outline intersects itself", "Kontur überschneidet sich selbst"), icon='ERROR')
        b.operator("rtk.reset", text=t("Reset outline", "Kontur zurücksetzen"), icon='LOOP_BACK')

        b = L.box()
        b.label(text=t("Base", "Grundgerüst"))
        b.menu("RTK_MT_base", text=BASES[P.base]['de'] if P.lang == 'DE' else BASES[P.base]['en'])
        b.prop(P, "dist", text=t("Plane distance D", "Ebenenabstand D"), slider=True)
        r = b.row(align=True)
        cur = None
        for kind, val in geo(P)['presets']:
            k = KINDS[kind]
            hit = abs(P.dist - val) < 1e-4
            cur = kind if hit else cur
            op = r.operator("rtk.dist_preset", text=t(k[0], k[1]), icon=k[2], depress=hit)
            op.value = val; op.kind = kind
        if cur:
            k = KINDS[cur]
            state = t(k[3], k[4])
        else:
            state = t("Free distance", "Freier Abstand")
        b.label(text=state, icon='INFO')
        if P.j_nmax > 1:
            txt = t(f"Joints: {P.j_n2} × 2 plates", f"Stöße: {P.j_n2} × 2 Platten")
            if P.j_n3:
                txt += t(f", {P.j_n3} × {P.j_nmax} plates", f", {P.j_n3} × {P.j_nmax} Platten")
            b.label(text=txt, icon='LINKED')
        else:
            b.label(text=t("No joints – plates do not touch", "Keine Stöße – Platten berühren sich nicht"), icon='UNLINKED')

        b = L.box()
        b.label(text=t("Thickness", "Dicke"))
        b.prop(P, "thickness", text=t("Thickness", "Dicke"), slider=True)
        b.prop(P, "blend", text=t("Mitre run-out", "Gehrung auslaufen"), slider=True)
        b.prop(P, "direction", expand=True)
        b.prop(P, "size", text=t("Scale", "Maßstab"))
        r = b.row(align=True)
        r.prop(P, "auto_smooth")
        sub = r.row(align=True)
        sub.active = P.auto_smooth
        sub.prop(P, "smooth_angle", text=t("Angle", "Winkel"))
        b.prop(P, "color_mode", expand=True)
        if P.color_mode == 'LAYERS':
            r = b.row(align=True)
            r.prop(P, "col_out", text=t("Outer", "Außen"))
            r.prop(P, "col_rim", text=t("Edge", "Kante"))
            r.prop(P, "col_in", text=t("Inner", "Innen"))

        b = L.box()
        b.prop(P, "bevel", text=t("Bevel edges (instead of Subdivision)", "Kanten abrunden (statt Subdivision)"))
        if P.bevel:
            r = b.row(align=True)
            r.prop(P, "bevel_width", text=t("Width", "Breite"))
            r.prop(P, "bevel_segments", text=t("Segments", "Segmente"))
        if SUBSURF_BLOCKED["n"]:
            box = b.box(); box.alert = True
            col = box.column(align=True)
            col.label(text=t("Subdivision was switched off:", "Subdivision wurde abgeschaltet:"), icon='ERROR')
            col.label(text=t("the plate faces are large n-gons and", "die Plattenflächen sind große N-Gons und"))
            col.label(text=t("would crash Blender. Use Bevel instead.", "würden Blender abstürzen lassen. Bitte Bevel nutzen."))

        L.operator("rtk.print_version", text=t("Create print version", "Druckversion erzeugen"), icon='MOD_BOOLEAN')
        L.label(text=t("Export: File > Export > STL", "Export: Datei > Export > STL"), icon='EXPORT')


def _tr(context, en, de):
    return de if context.scene.rtk.lang == 'DE' else en


class RTK_OT_preset_save(bpy.types.Operator):
    """Save all current settings as a preset (JSON, also readable by the HTML studio)"""
    bl_idname = "rtk.preset_save"
    bl_label = "Save preset"

    def _path(self, context):
        return os.path.join(preset_dir(), _safe_name(context.scene.rtk.preset_name) + ".json")

    def invoke(self, context, event):
        if os.path.exists(self._path(context)):
            msg = _tr(context, "A preset with this name exists. Overwrite?", "Ein Preset mit diesem Namen gibt es schon. Überschreiben?")
            try:
                return context.window_manager.invoke_confirm(self, event, title=_tr(context, "Save preset", "Preset speichern"),
                                                             message=msg, confirm_text=_tr(context, "Overwrite", "Überschreiben"))
            except TypeError:
                return context.window_manager.invoke_confirm(self, event)
        return self.execute(context)

    def execute(self, context):
        P = context.scene.rtk
        name = _safe_name(P.preset_name)
        P.preset_name = name
        with open(self._path(context), "w", encoding="utf-8") as f:
            json.dump(preset_data(P, name), f, indent=2, ensure_ascii=False)
        self.report({'INFO'}, _tr(context, f"Preset saved: {name}", f"Preset gespeichert: {name}"))
        return {'FINISHED'}


class RTK_OT_preset_load(bpy.types.Operator):
    """Load this preset"""
    bl_idname = "rtk.preset_load"
    bl_label = "Load preset"
    bl_options = {'REGISTER', 'UNDO'}
    path: bpy.props.StringProperty(options={'HIDDEN', 'SKIP_SAVE'})

    def execute(self, context):
        try:
            with open(self.path, encoding="utf-8") as f:
                d = json.load(f)
            skipped = apply_preset(context, d)
        except Exception as e:
            self.report({'ERROR'}, _tr(context, f"Could not load preset: {e}", f"Preset nicht lesbar: {e}"))
            return {'CANCELLED'}
        if not get_obj(context.scene):
            bpy.ops.rtk.create()
        if skipped:
            self.report({'WARNING'}, _tr(context, "Unknown base form – kept the current one", "Unbekannte Grundform – aktuelle bleibt"))
        return {'FINISHED'}


class RTK_OT_preset_delete(bpy.types.Operator):
    """Delete the preset with the name in the field"""
    bl_idname = "rtk.preset_delete"
    bl_label = "Delete preset"

    @classmethod
    def poll(cls, context):
        P = context.scene.rtk
        return os.path.exists(os.path.join(preset_dir(), _safe_name(P.preset_name) + ".json"))

    def invoke(self, context, event):
        name = _safe_name(context.scene.rtk.preset_name)
        try:
            return context.window_manager.invoke_confirm(self, event, title=_tr(context, "Delete preset", "Preset löschen"),
                                                         message=_tr(context, f"Delete “{name}” for good?", f"„{name}“ endgültig löschen?"),
                                                         confirm_text=_tr(context, "Delete", "Löschen"), icon='WARNING')
        except TypeError:
            return context.window_manager.invoke_confirm(self, event)

    def execute(self, context):
        name = _safe_name(context.scene.rtk.preset_name)
        os.remove(os.path.join(preset_dir(), name + ".json"))
        self.report({'INFO'}, _tr(context, f"Preset deleted: {name}", f"Preset gelöscht: {name}"))
        return {'FINISHED'}


class RTK_OT_preset_export(bpy.types.Operator):
    """Save the current settings as a JSON file anywhere (e.g. to open it in the HTML studio)"""
    bl_idname = "rtk.preset_export"
    bl_label = "Export preset"
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filter_glob: bpy.props.StringProperty(default="*.json", options={'HIDDEN'})

    def invoke(self, context, event):
        self.filepath = _safe_name(context.scene.rtk.preset_name) + ".json"
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        path = bpy.path.ensure_ext(self.filepath, ".json")
        P = context.scene.rtk
        with open(path, "w", encoding="utf-8") as f:
            json.dump(preset_data(P, _safe_name(P.preset_name)), f, indent=2, ensure_ascii=False)
        self.report({'INFO'}, path)
        return {'FINISHED'}


class RTK_OT_preset_import(bpy.types.Operator):
    """Import a preset file (from Blender or the HTML studio), add it to the list and load it"""
    bl_idname = "rtk.preset_import"
    bl_label = "Import preset"
    bl_options = {'REGISTER', 'UNDO'}
    filepath: bpy.props.StringProperty(subtype='FILE_PATH')
    filter_glob: bpy.props.StringProperty(default="*.json", options={'HIDDEN'})

    def invoke(self, context, event):
        context.window_manager.fileselect_add(self)
        return {'RUNNING_MODAL'}

    def execute(self, context):
        try:
            with open(self.filepath, encoding="utf-8") as f:
                d = json.load(f)
            if d.get("format") != PRESET_FORMAT:
                raise ValueError(_tr(context, "not a Swirlhedra preset", "kein Swirlhedra-Preset"))
            name = _safe_name(d.get("name") or os.path.splitext(os.path.basename(self.filepath))[0])
            d["name"] = name
            with open(os.path.join(preset_dir(), name + ".json"), "w", encoding="utf-8") as f:
                json.dump(d, f, indent=2, ensure_ascii=False)
            if not get_obj(context.scene):
                bpy.ops.rtk.create()
            apply_preset(context, d)
        except Exception as e:
            self.report({'ERROR'}, str(e))
            return {'CANCELLED'}
        return {'FINISHED'}


class RTK_OT_preset_folder(bpy.types.Operator):
    """Open the preset folder in the file browser of your system"""
    bl_idname = "rtk.preset_folder"
    bl_label = "Open preset folder"

    def execute(self, context):
        bpy.ops.wm.path_open(filepath=preset_dir())
        return {'FINISHED'}


class RTK_MT_presets(bpy.types.Menu):
    bl_idname = "RTK_MT_presets"
    bl_label = "Presets"

    def draw(self, context):
        P = context.scene.rtk
        L = self.layout
        items = list_presets()
        if not items:
            L.label(text=_tr(context, "No presets saved yet", "Noch keine Presets gespeichert"), icon='INFO')
        for name, path, base in items:
            lab = BASES[base]['de' if P.lang == 'DE' else 'en'].split(" · ")[0] if base in BASES else base
            op = L.operator("rtk.preset_load", text=f"{name}   ·   {lab}",
                            icon='RADIOBUT_ON' if name == P.preset_name else 'RADIOBUT_OFF')
            op.path = path
        L.separator()
        L.operator("rtk.preset_import", text=_tr(context, "Import file…", "Datei importieren …"), icon='IMPORT')
        L.operator("rtk.preset_folder", text=_tr(context, "Open preset folder", "Preset-Ordner öffnen"), icon='FILE_FOLDER')


classes = (RTKProps, RTK_OT_create, RTK_OT_dist, RTK_OT_base, RTK_MT_base, RTK_OT_reset, RTK_OT_print,
           RTK_OT_preset_save, RTK_OT_preset_load, RTK_OT_preset_delete, RTK_OT_preset_export, RTK_OT_preset_import,
           RTK_OT_preset_folder, RTK_MT_presets, RTK_PT_panel)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.rtk = bpy.props.PointerProperty(type=RTKProps)
    for h in list(bpy.app.handlers.depsgraph_update_pre):
        if getattr(h, "__name__", "") == "_guard_handler":
            bpy.app.handlers.depsgraph_update_pre.remove(h)
    bpy.app.handlers.depsgraph_update_pre.append(_guard_handler)


def unregister():
    for h in list(bpy.app.handlers.depsgraph_update_pre):
        if getattr(h, "__name__", "") == "_guard_handler":
            bpy.app.handlers.depsgraph_update_pre.remove(h)
    del bpy.types.Scene.rtk
    for c in reversed(classes):
        bpy.utils.unregister_class(c)

