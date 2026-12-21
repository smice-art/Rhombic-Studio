bl_info = {
    "name": "Rhomb Studio",
    "author": "Claudio - smice.art",
    "version": (1, 3, 0),
    "blender": (4, 2, 0),
    "location": "3D-Viewport > Sidebar (N) > RTK",
    "description": "Großes Rhombentriakontaeder aus 30 S-Platten, live mit Dicke und Gehrung an den Stößen",
    "category": "Add Mesh",
}

# Idee: Die 30 Platten liegen als 30 getrennte Körper in EINEM Mesh (nichts verschweißt).
# Die Dicke baut das Add-on selbst (kein Solidify): an gemeinsamen Kanten und Spitzen
# wird auf Gehrung geschnitten, damit die Stöße bei jeder Dicke sauber schließen.
# Für den 3D-Druck vereint "Druckversion erzeugen" alles zu einem geschlossenen Körper.

import bpy, bmesh, math
from mathutils import Matrix, Vector

PHI = (1 + 5 ** 0.5) / 2
A = 1 / PHI          # halbe kurze Diagonale (lange = 1)
D = 1 / PHI ** 2     # Abstand der Plattenebene vom Zentrum

OBJ_NAME = "RTK_Stern"
COL_NAME = "Rhombentriakontaeder"
PAL = [(0.85, 0.72, 0.42), (0.37, 0.64, 0.60), (0.79, 0.44, 0.37), (0.45, 0.53, 0.78), (0.60, 0.75, 0.45)]


# ---------------------------------------------------------------- Geometrie
def _rot(ax, th):
    return Matrix.Rotation(th, 3, Vector(ax).normalized())


def _frames():
    """60 Drehungen der Ikosaedergruppe -> 30 Matrizen mit verschiedenen Normalen (3. Spalte)."""
    gens = [_rot((0, 1, PHI), 2 * math.pi / 5), _rot((0, 0, 1), math.pi)]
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
    out, normals = [], set()
    for m in seen.values():
        k = tuple(round(m[i][2], 3) for i in range(3))
        if k not in normals:
            normals.add(k)
            out.append(m)
    return out


FRAMES = _frames()


def _groups():
    """5 Gruppen à 6 Platten (paarweise orthogonale Normalen), wie im HTML-Studio."""
    p = list(range(30))

    def f(x):
        while p[x] != x:
            x = p[x]
        return x
    for i, a in enumerate(FRAMES):
        for j, b in enumerate(FRAMES):
            if i != j and abs(sum(a[k][2] * b[k][2] for k in range(3))) < 1e-6:
                p[f(i)] = f(j)
    ids = sorted({f(i) for i in range(30)})
    return [ids.index(f(i)) for i in range(30)]


GROUPS = _groups()


def _bez(p0, p1, p2, p3, n):
    o = []
    for i in range(1, n + 1):
        u = i / n
        v = 1 - u
        a, b, c, d = v * v * v, 3 * v * v * u, 3 * v * u * u, u * u * u
        o.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return o


def outline(P):
    """Exakt dieselbe Kontur wie im HTML-Studio (Raute mit Ecken (0,±1), (±A,0))."""
    n = P.res
    T = (A * P.s, 1 - P.s)
    E = (A * P.e, 1 - P.e)
    C = (P.cx, P.cy)
    W = (P.wx, P.wy)
    F = (P.fx, P.fy)
    T2 = (A * P.s, -(1 - P.s))
    c1 = (W[0] + (W[0] - C[0]) * .6, W[1] + (W[1] - C[1]) * .6)
    c2 = (F[0] + (F[0] - T2[0]) * .5, F[1] + (F[1] - T2[1]) * .5)
    H = [(0.0, 1.0), T] + _bez(T, E, C, W, n) + _bez(W, c1, c2, F, n) + [T2, (0.0, -1.0)]
    N = [(-x, -y) for x, y in H]          # 180°-Punktsymmetrie
    pts = H + N[1:-1]
    # gegen den Uhrzeigersinn -> Normale zeigt nach außen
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
    """Kleinste-Quadrate-Lösung für 2-4 Ebenengleichungen n·p = d."""
    M = Matrix(((0, 0, 0), (0, 0, 0), (0, 0, 0)))
    b = Vector((0, 0, 0))
    for n, d in zip(rows, rhs):
        for r in range(3):
            for c in range(3):
                M[r][c] += n[r] * n[c]
            b[r] += n[r] * d
    return M.inverted_safe() @ b


def build_mesh(me, P):
    """30 Platten. Mit Dicke: geschlossene Körper mit Gehrung an allen Stößen.
    Liegt ein Konturpunkt auf mehreren Platten (gemeinsame Kante, Spitze), wird der
    versetzte Punkt als Schnitt der versetzten Ebenen aller beteiligten Platten berechnet.
    So treffen sich die Stirnflächen exakt auf der Winkelhalbierenden, statt überzustehen."""
    pts = outline(P)
    k = len(pts)
    W = [[m @ Vector((x, y, D)) for x, y in pts] for m in FRAMES]
    N = [m.col[2].copy() for m in FRAMES]
    lv = _levels(P)
    verts, faces, mats = [], [], []
    # Materialindex: lay = 0 außen, 1 Kante, 2 innen
    def mat(i, lay=0):
        if P.color_mode == 'GROUPS':
            return GROUPS[i]
        if P.color_mode == 'LAYERS':
            return 5 + lay
        return 0
    if lv is None:
        for i in range(30):
            base = len(verts)
            verts += W[i]
            faces.append(list(range(base, base + k)))
            mats.append(mat(i))
    else:
        # welche Platten teilen sich welchen Punkt?
        key = lambda v: (round(v.x, 4), round(v.y, 4), round(v.z, 4))
        share, canon = {}, {}
        for i in range(30):
            for j, v in enumerate(W[i]):
                kk = key(v)
                share.setdefault(kk, set()).add(i)
                W[i][j] = canon.setdefault(kk, v)   # gemeinsame Punkte bitgenau gleich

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
            """Konturpunkte einer Platte auf Höhe h, mit weich auslaufender Gehrung:
            Der Gehrungsversatz am Kantenende T wird entlang der freien Kurve über die
            Länge 'Auslauf × Versatz' auf null geblendet, statt an T hart abzubrechen."""
            V = W[i]
            out = [off(i, v, h) for v in V]
            if h == 0 or P.blend <= 0:
                return out
            cnt = [len(share[key(v)]) for v in V]
            for j in range(k):
                if cnt[j] != 2:
                    continue
                d = out[j] - (V[j] + N[i] * h)          # Gehrungsversatz in der Plattenebene
                L = P.blend * d.length
                if L < 1e-9:
                    continue
                for step in (-1, 1):                    # Richtung der freien Kurve suchen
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

        for i in range(30):
            b = len(verts)
            verts += level(i, z0)
            verts += level(i, z1)
            faces.append([b + k + j for j in range(k)])               # oben (Normale außen)
            faces.append([b + j for j in reversed(range(k))])         # unten
            for j in range(k):
                j2 = (j + 1) % k
                faces.append([b + j, b + j2, b + k + j2, b + k + j])  # Rand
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
        if hasattr(me, "set_sharp_from_angle"):          # Blender 4.1+
            me.shade_smooth()
            me.set_sharp_from_angle(angle=P.smooth_angle)
        else:                                            # ältere Versionen
            for p in me.polygons:
                p.use_smooth = True
            me.use_auto_smooth = True
            me.auto_smooth_angle = P.smooth_angle
    else:
        if hasattr(me, "shade_flat"):
            me.shade_flat()
        else:
            for p in me.polygons:
                p.use_smooth = False


# ---------------------------------------------------------------- Objekt / Update
LAYER_MATS = ("RTK_Aussen", "RTK_Kante", "RTK_Innen")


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
        name = f"RTK_Gruppe_{g + 1}" if g < 5 else LAYER_MATS[g - 5]
        mat = bpy.data.materials.get(name) or bpy.data.materials.new(name)
        mat.diffuse_color = (*c, 1)
        if hasattr(mat, "use_nodes"):
            mat.use_nodes = True
        bsdf = mat.node_tree.nodes.get("Principled BSDF") if mat.node_tree else None
        if bsdf:
            bsdf.inputs["Base Color"].default_value = (*c, 1)
            bsdf.inputs["Roughness"].default_value = 0.55
        me.materials.append(mat)


def get_obj():
    return bpy.data.objects.get(OBJ_NAME)


def ensure_obj(context):
    ob = get_obj()
    if ob:
        return ob
    col = bpy.data.collections.get(COL_NAME)
    if not col:
        col = bpy.data.collections.new(COL_NAME)
        context.scene.collection.children.link(col)
    me = bpy.data.meshes.new(OBJ_NAME)
    ob = bpy.data.objects.new(OBJ_NAME, me)
    col.objects.link(ob)
    _materials(me)
    return ob


def refresh(context):
    P = context.scene.rtk
    ob = get_obj()
    if not ob:
        return
    _materials(ob.data)
    _set_layer_colors(P)
    pts = build_mesh(ob.data, P)
    P.valid = is_simple(pts)
    mod = ob.modifiers.get("Dicke")          # alter Solidify aus Version 1.0
    if mod:
        ob.modifiers.remove(mod)
    ob.scale = (P.size,) * 3


def _upd(self, context):
    refresh(context)


def _upd_col(self, context):
    ob = get_obj()
    if ob:
        _set_layer_colors(context.scene.rtk)


DEF = dict(s=.22141, e=.47815, wx=.0417, wy=-.0291, cx=.35063, cy=.37955, fx=-.0529, fy=-.5666)


class RTKProps(bpy.types.PropertyGroup):
    s:  bpy.props.FloatProperty(name="Spitze gerade", default=DEF['s'], min=.02, max=.6, step=.1, precision=4, update=_upd)
    e:  bpy.props.FloatProperty(name="E auf Kante", default=DEF['e'], min=.05, max=.95, step=.1, precision=4, update=_upd)
    wx: bpy.props.FloatProperty(name="W · x", default=DEF['wx'], min=-.4, max=.4, step=.1, precision=4, update=_upd)
    wy: bpy.props.FloatProperty(name="W · y", default=DEF['wy'], min=-.4, max=.4, step=.1, precision=4, update=_upd)
    cx: bpy.props.FloatProperty(name="C · x", default=DEF['cx'], min=-.2, max=.9, step=.1, precision=4, update=_upd)
    cy: bpy.props.FloatProperty(name="C · y", default=DEF['cy'], min=-.2, max=1, step=.1, precision=4, update=_upd)
    fx: bpy.props.FloatProperty(name="F · x", default=DEF['fx'], min=-.6, max=.6, step=.1, precision=4, update=_upd)
    fy: bpy.props.FloatProperty(name="F · y", default=DEF['fy'], min=-.95, max=0, step=.1, precision=4, update=_upd)
    res: bpy.props.IntProperty(name="Kurvenauflösung", default=24, min=4, max=200, update=_upd)
    thickness: bpy.props.FloatProperty(name="Dicke", default=.03, min=0, max=.2, step=.1, precision=4, update=_upd)
    blend: bpy.props.FloatProperty(name="Gehrung auslaufen", default=4, min=0, max=15, update=_upd,
                                   description="Länge des weichen Übergangs an T, als Vielfaches des Gehrungsversatzes (0 = harte Stufe)")
    direction: bpy.props.EnumProperty(name="Dicke nach", update=_upd, items=[
        ('IN', "innen", ""), ('MID', "beiden Seiten", ""), ('OUT', "außen", "")])
    size: bpy.props.FloatProperty(name="Maßstab", default=1, min=.01, max=100, update=_upd,
                                  description="Rautenlänge = 2 × Maßstab (Blender-Einheiten)")
    color_mode: bpy.props.EnumProperty(name="Farbe", update=_upd, items=[
        ('GROUPS', "5 Gruppen", ""), ('MONO', "Einfarbig", ""), ('LAYERS', "Außen / Kante / Innen", "")])
    col_out: bpy.props.FloatVectorProperty(name="Außen", subtype='COLOR', size=3, min=0, max=1,
                                           default=(0.85, 0.72, 0.42), update=_upd_col)
    col_rim: bpy.props.FloatVectorProperty(name="Kante", subtype='COLOR', size=3, min=0, max=1,
                                           default=(0.20, 0.16, 0.12), update=_upd_col)
    col_in: bpy.props.FloatVectorProperty(name="Innen", subtype='COLOR', size=3, min=0, max=1,
                                          default=(0.37, 0.64, 0.60), update=_upd_col)
    auto_smooth: bpy.props.BoolProperty(name="Auto Smooth", default=True, update=_upd,
                                        description="Glatt schattieren, Kanten über dem Winkel bleiben scharf")
    smooth_angle: bpy.props.FloatProperty(name="Winkel", subtype='ANGLE', default=math.radians(30),
                                          min=0, max=math.pi, update=_upd)
    valid: bpy.props.BoolProperty(default=True)


# ---------------------------------------------------------------- Operatoren
class RTK_OT_create(bpy.types.Operator):
    bl_idname = "rtk.create"
    bl_label = "Stern erzeugen"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        ensure_obj(context)
        refresh(context)
        return {'FINISHED'}


class RTK_OT_reset(bpy.types.Operator):
    bl_idname = "rtk.reset"
    bl_label = "Kontur zurücksetzen"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        for k, v in DEF.items():
            setattr(context.scene.rtk, k, v)
        return {'FINISHED'}


class RTK_OT_print(bpy.types.Operator):
    """Kopie mit angewandter Dicke, alle 30 Platten per Exact-Boolean zu einem geschlossenen Körper vereint"""
    bl_idname = "rtk.print_version"
    bl_label = "Druckversion erzeugen"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        src = get_obj()
        if not src or context.scene.rtk.thickness <= 0:
            self.report({'ERROR'}, "Erst Stern erzeugen und Dicke > 0 setzen")
            return {'CANCELLED'}
        dg = context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(src.evaluated_get(dg))
        old = bpy.data.objects.get(OBJ_NAME + "_Druck")
        if old:
            bpy.data.objects.remove(old)
        ob = bpy.data.objects.new(OBJ_NAME + "_Druck", me)
        ob.matrix_world = src.matrix_world
        src.users_collection[0].objects.link(ob)
        # 1) Stöße verschmelzen: identische Gehrungsflächen zweier Nachbarplatten
        #    liegen exakt aufeinander -> Punkte verschweißen, beide Flächen löschen.
        bm = bmesh.new()
        bm.from_mesh(me)
        rk = lambda f: frozenset((round(v.co.x, 4), round(v.co.y, 4), round(v.co.z, 4)) for v in f.verts)
        seen = {}
        for f in bm.faces:
            seen.setdefault(rk(f), []).append(f)
        dup = [f for fs in seen.values() if len(fs) > 1 for f in fs]
        bmesh.ops.delete(bm, geom=dup, context='FACES_ONLY')
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-5)
        bmesh.ops.delete(bm, geom=[e for e in bm.edges if not e.link_faces], context='EDGES')
        # 2) Durchdringungen der Platten per Exact-Boolean vereinen
        bmesh.ops.triangulate(bm, faces=bm.faces)
        bm.to_mesh(me)
        bm.free()
        mod = ob.modifiers.new("Vereinen", 'BOOLEAN')
        mod.operation = 'UNION'
        mod.solver = 'EXACT'
        mod.use_self = True
        mod.operand_type = 'COLLECTION'
        tmp = bpy.data.collections.new("_rtk_leer")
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
        src.hide_set(True)
        for o in context.selected_objects:
            o.select_set(False)
        ob.select_set(True)
        context.view_layer.objects.active = ob
        self.report({'INFO'}, f"Druckversion: {len(me2.polygons)} Flächen")
        return {'FINISHED'}


# ---------------------------------------------------------------- UI
class RTK_PT_panel(bpy.types.Panel):
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "RTK"
    bl_label = "Rhomb Studio"

    def draw(self, context):
        P = context.scene.rtk
        L = self.layout
        if not get_obj():
            L.operator("rtk.create", icon='MESH_ICOSPHERE')
            return
        b = L.box()
        b.label(text="Kontur")
        c = b.column(align=True)
        for k in ("s", "e"):
            c.prop(P, k, slider=True)
        for a, bb in (("wx", "wy"), ("cx", "cy"), ("fx", "fy")):
            r = c.row(align=True)
            r.prop(P, a, slider=True)
            r.prop(P, bb, slider=True)
        b.prop(P, "res")
        if not P.valid:
            b.label(text="Kontur überschneidet sich selbst", icon='ERROR')
        b.operator("rtk.reset", icon='LOOP_BACK')
        b = L.box()
        b.label(text="Dicke")
        b.prop(P, "thickness", slider=True)
        b.prop(P, "blend", slider=True)
        b.prop(P, "direction", expand=True)
        b.prop(P, "size")
        r = b.row(align=True)
        r.prop(P, "auto_smooth")
        sub = r.row(align=True)
        sub.active = P.auto_smooth
        sub.prop(P, "smooth_angle")
        b.prop(P, "color_mode", expand=True)
        if P.color_mode == 'LAYERS':
            r = b.row(align=True)
            r.prop(P, "col_out")
            r.prop(P, "col_rim")
            r.prop(P, "col_in")
        L.operator("rtk.print_version", icon='MOD_BOOLEAN')
        L.label(text="Export: Datei > Export > STL", icon='EXPORT')


classes = (RTKProps, RTK_OT_create, RTK_OT_reset, RTK_OT_print, RTK_PT_panel)


def register():
    for c in classes:
        bpy.utils.register_class(c)
    bpy.types.Scene.rtk = bpy.props.PointerProperty(type=RTKProps)


def unregister():
    del bpy.types.Scene.rtk
    for c in reversed(classes):
        bpy.utils.unregister_class(c)


if __name__ == "__main__":
    register()
