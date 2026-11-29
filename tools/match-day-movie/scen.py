"""
Bygger Matchdag i Blender och renderar den. Körs av bygg.py:

    blender -b --factory-startup -P tools/match-day-movie/scen.py -- [flaggor]

    --kvalitet utkast|film|final   upplösning och sampel (utkast är standard)
    --rutor 1-2580            bara de här rutorna
    --stillbild 60,400        bara enstaka rutor
    --ut <katalog>            vart rutorna skrivs
    --tv <katalog>            tv-sändningens rutor (från tv.py); utan den är tv:n svart
    --spara <fil.blend>       spara scenen också

Lampan sätts ihop av produktfilmens kod, ur STL-filerna. Dess ljus är inte en
effekt: varje diod är en egen liten ljuskälla inne i lampan, med färg och
styrka ur ljusspåret ruta för ruta. Ljuset kommer ut där det kommer ut på
riktigt — genom det gula fönstret fram och den genomskinliga konturen bak, som
ritar lövet på väggen bakom.
"""

import math
import sys
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector

HAR = Path(__file__).resolve().parent
sys.path.insert(0, str(HAR))
import bas  # noqa: E402
from bas import M, P  # noqa: E402
import huset  # noqa: E402
import rummet  # noqa: E402

KVALITET = {
    # Animatic: hela filmen på någon timme, för klippen och ljusets timing.
    "skiss": dict(res=(640, 360), sampel=12, brus=0.1),
    "utkast": dict(res=(960, 540), sampel=48, brus=0.06),
    "film": dict(res=(1920, 1080), sampel=32, brus=0.04),
    "final": dict(res=(1920, 1080), sampel=64, brus=0.01),
}

# Hur starkt en diod på full styrka lyser ut i rummet, watt i Blender. Ihop
# med fönstrets egen emission (produktfilmens LED_STYRKA) ger det ljuset som
# faller på tv-bänken och väggen. Lampan själv ska lysa klart; väggen bakom
# får bara ett mjukt sken, som en riktig lampa på 30 dioder i ett mörkt rum.
DIOD_W = 0.6
# Tv:ns ljusstyrka (emission). Isen ska vara ljus men behålla linjer och
# sarg, och lampan ska vara det klaraste i rummet, inte tv:n.
TV_STYRKA = 1.4
# Ljuset är i firmwaren 0–255 per kanal med BRIGHTNESS ovanpå.
LJUS_SKALA = bas.ljusspar.BRIGHTNESS / 255 / 255


def args():
    a = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    o = dict(kvalitet="utkast", rutor=None, stillbild=None, ut=str(HAR / "ut" / "rutor"), spara=None, tv=None)
    for i in range(0, len(a), 2):
        o[a[i].lstrip("-")] = a[i + 1]
    return o


# ── Lampan ───────────────────────────────────────────────────────────────────
def ljusspar_bilder():
    rutor = bas.ljusspar.rakna_ut(M)
    n = len(rutor)
    arr = np.array(rutor, np.float32) * LJUS_SKALA          # (n, N, 3) linjärt
    px = np.concatenate([arr, np.ones(arr.shape[:2] + (1,), np.float32)], -1)
    img = bpy.data.images.new("ljusspar", bas.ljusspar.N, n, alpha=True, float_buffer=True)
    img.colorspace_settings.name = "Non-Color"
    img.pixels.foreach_set(px.ravel())
    img.pack()
    medel = arr.mean(1)
    mpx = np.concatenate([medel, np.ones((n, 1), np.float32)], -1)
    mimg = bpy.data.images.new("ljusmedel", 1, n, alpha=True, float_buffer=True)
    mimg.colorspace_settings.name = "Non-Color"
    mimg.pixels.foreach_set(mpx.ravel())
    mimg.pack()
    return img, mimg, arr


def lampan(ljus_img, arr):
    kontur = P.karnans_kontur()
    upp_img, ruta = P.uppslag(kontur)
    n = arr.shape[0]
    gron, _ = P.principled("lampa_gron", P.GRON, 0.48, **{"Specular IOR Level": 0.45, "Subsurface Weight": 0.08})
    vit, _ = P.principled("lampa_vit", P.VIT, 0.42, **{"Subsurface Weight": 0.15, "Subsurface Scale": 0.001})
    # Bokstäverna på lövet är gula, som lampan säljs; texten på sockeln vit.
    gul, _ = P.principled("lampa_gul", (0.95, 0.66, 0.06), 0.45, **{"Subsurface Weight": 0.12, "Subsurface Scale": 0.001})
    fonster = P.fonster_material(upp_img, ruta, ljus_img, n)
    bas.skugga_genom(fonster, (1.0, 0.86, 0.35))
    kontur_m, b = P.principled("kontur", P.GUL, 0.35, **{"Transmission Weight": 0.5})
    bas.skugga_genom(kontur_m, (1.0, 0.88, 0.40))
    p1, p3 = P.HW / "plate-1", P.HW / "plate-3"
    delar = [
        (p1 / "bjorkloven_sign.stl", P.LOV, gron, "skal"),
        (p1 / "bjorkloven_core.stl", P.LOV, gron, "karna"),
        (p1 / "bjorkloven_window.stl", P.LOV, fonster, "fonster"),
        (p1 / "bjorkloven_letters.stl", P.LOV, gul, "bokstaver"),
        (P.HW / "plate-2" / "bjorkloven_back.stl", P.BAK, gron, "bak"),
        (P.HW / "plate-2" / "bjorkloven_back_glow.stl", P.BAK, kontur_m, "kontur"),
        (p3 / "bjorkloven_base.stl", P.SOCKEL, gron, "sockel"),
        (p3 / "bjorkloven_base_letters.stl", P.SOCKEL, vit, "sockeltext"),
        (p3 / "bjorkloven_plate.stl", P.PLATTA, gron, "platta"),
    ]
    rot = bpy.data.objects.new("lampan", None)
    bpy.context.scene.collection.objects.link(rot)
    rot.location = M.LAMPA_POS
    # Ytorna som fyllkortet får lysa på: lövets framsida, bokstäverna och
    # sockeln. Ljuslänkningen håller kortets ljus borta från väggen bakom.
    ytor = bpy.data.collections.new("lampans_ytor")
    for fil, matris, mt, namn in delar:
        o = P.importera(fil, matris, mt, namn)
        o.parent = rot
        if namn in ("skal", "bokstaver", "sockel", "sockeltext", "platta", "bak"):
            ytor.objects.link(o)
    fyllkort(ytor)

    # Dioderna: en punktljuskälla per diod, längs kärnans yttervägg där listen
    # sitter, 2 mm ut från väggen, mitt i bandets djup.
    pts = kontur
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    L = s[-1]
    mitt = pts[:-1].mean(0)
    N = bas.ljusspar.N
    rutor = list(range(1, n + 1))
    for i in range(N):
        u = (i + 0.5) / N * L
        k = min(np.searchsorted(s, u) - 1, len(seg) - 1)
        t = (u - s[k]) / seg[k]
        p = pts[k] + t * (pts[k + 1] - pts[k])
        tng = (pts[k + 1] - pts[k]) / seg[k]
        nrm = np.array([tng[1], -tng[0]])
        if np.dot(nrm, p - mitt) < 0:
            nrm = -nrm
        p = p + nrm * 2.0
        lj = bpy.data.lights.new(f"diod{i:02d}", "POINT")
        lj.shadow_soft_size = 0.002
        lj.use_soft_falloff = False
        o = bpy.data.objects.new(f"diod{i:02d}", lj)
        bpy.context.scene.collection.objects.link(o)
        o.parent = rot
        o.location = P.LOV @ Vector((p[0], p[1], 9.0))
        c = arr[:, i, :]
        styrka = c.max(1)
        farg = c / np.maximum(styrka[:, None], 1e-6)
        rummet.nyckla(lj, "energy", 0, rutor, list(styrka * DIOD_W))
        for k_ in range(3):
            rummet.nyckla(lj, "color", k_, rutor, list(np.where(styrka > 1e-6, farg[:, k_], 1.0)))
    return rot


def fyllkort(ytor):
    """Ett mjukt ljus snett framför lampan som bara lyser på lampan själv, som
    en reflexskiva vid en produktfotografering: i närbilderna syns lövets
    gula bokstäver på det gröna, fast rummet är mörkt. Tänds per tagning
    (`fyll` i manuset, watt) och syns aldrig i bild."""
    sc = bpy.context.scene
    lj = bpy.data.lights.new("fyllkort", "AREA")
    lj.shape = "RECTANGLE"
    lj.size, lj.size_y = 0.55, 0.40
    lj.color = (1.0, 0.93, 0.84)
    lj.energy = 0.0
    o = bpy.data.objects.new("fyllkort", lj)
    sc.collection.objects.link(o)
    o.location = M.lampa(220, -620, 380)
    o.visible_camera = False
    o.visible_glossy = False
    o.light_linking.receiver_collection = ytor
    mal = bpy.data.objects.new("fyllkort_mal", None)
    sc.collection.objects.link(mal)
    mal.location = M.lampa(0, 0, 150)
    c = o.constraints.new("TRACK_TO")
    c.target = mal
    c.track_axis = "TRACK_NEGATIVE_Z"
    c.up_axis = "UP_Y"
    for t in M.TAGNINGAR:
        lj.energy = t.get("fyll", 0.0)
        lj.keyframe_insert("energy", frame=round(t["start"] * bas.FPS) + 1)
    for fc in bas.fcurves(lj):
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT"


# ── Himlen och solen ─────────────────────────────────────────────────────────
def himlen():
    """Fysisk himmel med solen där den står i Umeå vid berättelsens klockslag,
    och en mörk, snömolnig stadsnatt när solen gått ner."""
    sc = bpy.context.scene
    w = sc.world = bpy.data.worlds.new("umea")
    w.use_nodes = True
    nt = w.node_tree
    bg = nt.nodes["Background"]
    sky = nt.nodes.new("ShaderNodeTexSky")
    sky.sky_type = "MULTIPLE_SCATTERING"
    sky.sun_disc = False
    sky.altitude = 15
    sky.air_density = 1.2
    sky.aerosol_density = 1.5
    natt = nt.nodes.new("ShaderNodeRGB")
    natt.outputs[0].default_value = (0.020, 0.024, 0.038, 1)
    dag = nt.nodes.new("ShaderNodeValue")
    dag.name = "dag"
    mul = nt.nodes.new("ShaderNodeMix")
    mul.data_type = "RGBA"
    mul.blend_type = "MULTIPLY"
    mul.clamp_result = False
    mul.inputs["Factor"].default_value = 1.0
    nt.links.new(sky.outputs["Color"], mul.inputs["A"])
    kom = nt.nodes.new("ShaderNodeCombineColor")
    for k in ("Red", "Green", "Blue"):
        nt.links.new(dag.outputs[0], kom.inputs[k])
    nt.links.new(kom.outputs[0], mul.inputs["B"])
    add = nt.nodes.new("ShaderNodeMix")
    add.data_type = "RGBA"
    add.blend_type = "ADD"
    add.clamp_result = False
    add.inputs["Factor"].default_value = 1.0
    nt.links.new(mul.outputs["Result"], add.inputs["A"])
    nt.links.new(natt.outputs[0], add.inputs["B"])
    nt.links.new(add.outputs["Result"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = 1.0

    sol = bpy.data.lights.new("solen", "SUN")
    sol.angle = math.radians(0.53)
    so = bpy.data.objects.new("solen", sol)
    sc.collection.objects.link(so)

    rutor = list(range(1, bas.N_RUTOR + 1))
    elev, rot_sky, dagv, styrka, farg, rx, rz = [], [], [], [], [], [], []
    for f in rutor:
        h = bas.klockslag((f - 1) / bas.FPS)
        e, a = M.solen(h % 24)
        elev.append(math.radians(max(e, -6.0)))
        # Himlens sol: azimut medsols från norr; Blenders rotation räknas från
        # +y moturs sett ovanifrån — samma sak med omvänt tecken.
        rot_sky.append(math.radians(-a))
        d = bas.ljusspar.smooth((e + 9) / 12)
        dagv.append(0.60 * d)
        sol_d = bas.ljusspar.smooth((e + 0.5) / 4)
        styrka.append(4.5 * sol_d)
        varm = bas.ljusspar.clamp(e / 10)
        farg.append((1.0, 0.55 + 0.3 * varm, 0.30 + 0.35 * varm))
        riktning = Vector((math.sin(math.radians(a)) * math.cos(math.radians(e)),
                           math.cos(math.radians(a)) * math.cos(math.radians(e)),
                           math.sin(math.radians(e))))
        eul = riktning.to_track_quat("Z", "Y").to_euler()
        rx.append(eul.x)
        rz.append(eul.z)
    _nyckla_nod(w.node_tree, sky, "sun_elevation", rutor, elev)
    _nyckla_nod(w.node_tree, sky, "sun_rotation", rutor, rot_sky)
    _nyckla_sock(w.node_tree, dag.outputs[0], rutor, dagv)
    rummet.nyckla(sol, "energy", 0, rutor, styrka)
    for k in range(3):
        rummet.nyckla(sol, "color", k, rutor, [c[k] for c in farg])
    rummet.nyckla(so, "rotation_euler", 0, rutor, rx)
    rummet.nyckla(so, "rotation_euler", 2, rutor, rz)
    return sol


def _nyckla_nod(nt, nod, prop, rutor, varden):
    setattr(nod, prop, varden[0])
    nod.keyframe_insert(prop, frame=rutor[0])
    fc = next(f for f in bas.fcurves(nt) if f.data_path.endswith(prop) and nod.name in f.data_path)
    _fyll(fc, rutor, varden)


def _nyckla_sock(nt, sock, rutor, varden):
    sock.default_value = varden[0]
    sock.keyframe_insert("default_value", frame=rutor[0])
    path = sock.path_from_id("default_value")
    fc = next(f for f in bas.fcurves(nt) if f.data_path == path)
    _fyll(fc, rutor, varden)


def _fyll(fc, rutor, varden):
    fc.keyframe_points.clear()
    fc.keyframe_points.add(len(rutor))
    fc.keyframe_points.foreach_set("co", [c for p in zip(rutor, varden) for c in p])
    lin = bpy.types.Keyframe.bl_rna.properties["interpolation"].enum_items["LINEAR"].value
    fc.keyframe_points.foreach_set("interpolation", [lin] * len(rutor))
    fc.update()


def portaler():
    """Ljusportaler i fönstren: hjälper Cycles hitta himlen in i rummet."""
    for namn, (x0, x1, z0, z1) in (("portal", rummet.FONSTER), ("portal_kok", rummet.KOKSFONSTER)):
        lj = bpy.data.lights.new(namn, "AREA")
        lj.shape = "RECTANGLE"
        lj.size, lj.size_y = x1 - x0, z1 - z0
        lj.cycles.is_portal = True
        o = bpy.data.objects.new(namn, lj)
        bpy.context.scene.collection.objects.link(o)
        o.location = ((x0 + x1) / 2, rummet.GLAS_Y + 0.05, (z0 + z1) / 2)
        o.rotation_euler = (math.pi / 2, 0, 0)


# ── Rummets lampor och tv:n över tiden ───────────────────────────────────────
def belysning(ljus, tv_finns):
    rutor = list(range(1, bas.N_RUTOR + 1))
    tid = [(f - 1) / bas.FPS for f in rutor]
    tak, tak_skarm = ljus["tak"]
    fl, fl_skarm = ljus["fonsterlampa"]
    for lj, skarm, namn, full, emis in ((tak, tak_skarm, "tak", 90.0, 3.0), (fl, fl_skarm, "fonsterlampa", 9.0, 4.0)):
        v = [bas.kurva(M.BELYSNING[namn], t) for t in tid]
        rummet.nyckla(lj, "energy", 0, rutor, [x * full for x in v])
        sock = bas.bsdf(skarm).inputs["Emission Strength"]
        _nyckla_sock(skarm.node_tree, sock, rutor, [x * emis for x in v])
        if namn == "fonsterlampa":
            # Adventsstjärnan sitter på samma strömbrytare.
            rummet.nyckla(bpy.data.lights["stjarnljus"], "energy", 0, rutor, [x * 5.0 for x in v])
    # Köket lyser på morgonen och kvällen, inte i solen.
    kok = ljus["kok"]
    bank = ljus["bank"]
    h = [bas.klockslag(t) for t in tid]
    pa = [1.0 if (hh < 10.0 or hh > 13.9) else 0.0 for hh in h]
    rummet.nyckla(kok, "energy", 0, rutor, [p * 60 for p in pa])
    rummet.nyckla(bank, "energy", 0, rutor, [p * 25 for p in pa])
    # Tv:n: avstängd är panelen svart.
    skarm = ljus["tv_skarm"]
    m = skarm.data.materials[0]
    st = m.node_tree.nodes.get("tv_styrka")
    if st is not None:
        v = [0.0 if bas.steg(M.TV, t) == "av" else TV_STYRKA for t in tid]
        _nyckla_sock(m.node_tree, st.outputs[0], rutor, v)


# ── Kamerorna ────────────────────────────────────────────────────────────────
def kameror():
    sc = bpy.context.scene
    for t in M.TAGNINGAR:
        f0 = round(t["start"] * bas.FPS) + 1
        f1 = round(t["slut"] * bas.FPS) + 1
        mal = bpy.data.objects.new("mal_" + t["namn"], None)
        sc.collection.objects.link(mal)
        cd = bpy.data.cameras.new(t["namn"])
        cd.lens = t["lins"]
        cd.sensor_width = 36
        cd.clip_start = 0.02
        cd.clip_end = 300
        cd.dof.use_dof = True
        cd.dof.aperture_fstop = t["bland"]
        cd.dof.aperture_blades = 7
        cd.shift_x = t.get("skift", 0.0)
        cam = bpy.data.objects.new(t["namn"], cd)
        sc.collection.objects.link(cam)
        c = cam.constraints.new("TRACK_TO")
        c.target = mal
        c.track_axis = "TRACK_NEGATIVE_Z"
        c.up_axis = "UP_Y"
        rorelse = [(f0, t["fran"])] if t.get("stilla") else [(f0, t["fran"]), (f1, t["till"])]
        for f, (pos, sikte) in rorelse:
            cam.location = pos
            mal.location = sikte
            cam.keyframe_insert("location", frame=f)
            mal.keyframe_insert("location", frame=f)
        for o in (cam, mal):
            for fc in bas.fcurves(o):
                forsta = fc.keyframe_points[0]
                forsta.interpolation = "SINE"
                forsta.easing = "EASE_IN_OUT" if t.get("mjuk") else "EASE_OUT"
        if "fokus" in t:
            a, b = t["fokus"]
            ta, tb = t.get("fokus_tid", (0.0, t["slut"] - t["start"]))
            for f, d in ((f0 + ta * bas.FPS, a), (f0 + tb * bas.FPS, b)):
                cd.dof.focus_distance = d
                cd.dof.keyframe_insert("focus_distance", frame=f)
            for fc in bas.fcurves(cd):
                for kp in fc.keyframe_points:
                    kp.interpolation = "SINE"
                    kp.easing = "EASE_IN_OUT"
        else:
            cd.dof.focus_object = mal
        sc.timeline_markers.new(t["namn"], frame=f0).camera = cam
        if t is M.TAGNINGAR[0]:
            sc.camera = cam


def exponering():
    """Bländaren i efterhand: varje tagning har sin exponering (EV) i
    manuset, `exponering`, eftersom ljuset går från vintersol till en lampa
    i ett mörkt rum."""
    sc = bpy.context.scene
    vs = sc.view_settings
    for t in M.TAGNINGAR:
        vs.exposure = t.get("exponering", 0.0)
        vs.keyframe_insert("exposure", frame=round(t["start"] * bas.FPS) + 1)
    for fc in bas.fcurves(sc):
        if "exposure" in fc.data_path:
            for kp in fc.keyframe_points:
                kp.interpolation = "CONSTANT"


def kompositor(res):
    sc = bpy.context.scene
    ng = bpy.data.node_groups.new("komp", "CompositorNodeTree")
    ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
    sc.compositing_node_group = ng
    rl = ng.nodes.new("CompositorNodeRLayers")
    glare = ng.nodes.new("CompositorNodeGlare")
    glare.inputs["Type"].default_value = "Bloom"
    glare.inputs["Quality"].default_value = "High"
    glare.inputs["Threshold"].default_value = 1.0
    glare.inputs["Strength"].default_value = 0.30
    glare.inputs["Size"].default_value = 0.7
    ng.links.new(rl.outputs["Image"], glare.inputs["Image"])
    # Vinjett: hörnen en dryg tredjedels steg mörkare, mjukt, som ett objektiv.
    w, h = res
    ell = ng.nodes.new("CompositorNodeEllipseMask")
    ell.inputs["Size"].default_value = (1.18, 1.30)
    blur = ng.nodes.new("CompositorNodeBlur")
    blur.inputs["Size"].default_value = (0.22 * w, 0.22 * w)
    ng.links.new(ell.outputs["Mask"], blur.inputs["Image"])
    mork = ng.nodes.new("ShaderNodeMix")
    mork.data_type = "RGBA"
    mork.blend_type = "MULTIPLY"
    mork.inputs["Factor"].default_value = 1.0
    mork.inputs[7].default_value = (0.74, 0.74, 0.74, 1.0)
    ng.links.new(glare.outputs["Image"], mork.inputs[6])
    vinjett = ng.nodes.new("ShaderNodeMix")
    vinjett.data_type = "RGBA"
    ng.links.new(blur.outputs["Image"], vinjett.inputs["Factor"])
    ng.links.new(mork.outputs[2], vinjett.inputs[6])
    ng.links.new(glare.outputs["Image"], vinjett.inputs[7])
    ut = ng.nodes.new("NodeGroupOutput")
    ng.links.new(vinjett.outputs[2], ut.inputs[0])


def rendering(q, ut):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    pref = bpy.context.preferences.addons["cycles"].preferences
    # Metal på Macen, OptiX (annars CUDA) på en Linuxmaskin med Nvidia-kort.
    import sys
    typer = ("METAL",) if sys.platform == "darwin" else ("OPTIX", "CUDA")
    for typ in typer:
        try:
            pref.compute_device_type = typ
        except TypeError:
            continue
        pref.get_devices()
        if any(d.type == typ for d in pref.devices):
            break
    for d in pref.devices:
        d.use = d.type == pref.compute_device_type
    print("[scen] renderar på", pref.compute_device_type, [d.name for d in pref.devices if d.use])
    sc.cycles.device = "GPU"
    sc.cycles.samples = q["sampel"]
    sc.cycles.adaptive_threshold = q["brus"]
    sc.cycles.use_denoising = True
    sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.denoising_use_gpu = True
    sc.cycles.max_bounces = 8
    sc.cycles.diffuse_bounces = 3
    sc.cycles.glossy_bounces = 2
    sc.cycles.transmission_bounces = 4
    sc.cycles.transparent_max_bounces = 8
    sc.cycles.sample_clamp_indirect = 2.0
    # Mörka partier stannar annars för tidigt och blir fläckiga i brusfiltret.
    sc.cycles.adaptive_min_samples = max(16, q["sampel"] // 2)
    sc.cycles.denoising_prefilter = "ACCURATE"
    sc.cycles.blur_glossy = 1.0
    sc.render.use_persistent_data = True
    sc.render.use_motion_blur = True
    sc.render.motion_blur_shutter = 0.5
    sc.render.resolution_x, sc.render.resolution_y = q["res"]
    sc.render.resolution_percentage = 100
    sc.render.fps = bas.FPS
    # Rutorna numreras från berättelsens början; filmen börjar vid START_S.
    sc.frame_start, sc.frame_end = M.forsta_ruta(), bas.N_RUTOR
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_depth = "16"
    sc.render.image_settings.compression = 15
    sc.render.compositor_device = "GPU"
    sc.render.filepath = str(Path(ut) / "####")
    sc.render.use_overwrite = False
    sc.render.use_placeholder = True


def tv_bild(katalog):
    if not katalog:
        return None
    forsta = Path(katalog) / "0001.png"
    if not forsta.exists():
        print("[scen] hittar ingen tv-sändning i", katalog)
        return None
    img = bpy.data.images.load(str(forsta))
    img.source = "SEQUENCE"
    return img


def ljusurval():
    """Bara det som lyser upp rummet får vara ljuskälla för Cycles: tv:n och
    fönsterlampan. Grannarnas fönster, deras fönsterlampor, gatlyktornas
    glas och huset mitt emot syns i bild men lyser inte på något — annars
    går samplen åt till dem och rummet blir fläckigt i brusfiltret."""
    import re
    for m in bpy.data.materials:
        if re.fullmatch(r"(rum|fl|lyktglod)[._]?\d+.*|mittemot.*", m.name):
            m.cycles.emission_sampling = "NONE"


def bygg():
    o = args()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = bas.FPS

    ljus_img, medel_img, arr = ljusspar_bilder()
    lampan(ljus_img, arr)
    ljus = rummet.bygg(tv_bild(o["tv"]))
    huset.bygg(medel_img, arr.shape[0])
    himlen()
    portaler()
    belysning(ljus, o["tv"])
    ljusurval()
    kameror()
    exponering()
    kompositor(KVALITET[o["kvalitet"]]["res"])
    rendering(KVALITET[o["kvalitet"]], o["ut"])

    if o["spara"]:
        bpy.ops.wm.save_as_mainfile(filepath=str(Path(o["spara"]).resolve()))

    if o["stillbild"]:
        for f in (int(x) for x in o["stillbild"].split(",")):
            sc.frame_set(f)
            sc.render.filepath = str(Path(o["ut"]) / f"{f:04d}")
            bpy.ops.render.render(write_still=True)
    else:
        if o["rutor"]:
            a, b = (int(x) for x in o["rutor"].split("-"))
            sc.frame_start, sc.frame_end = a, b
        bpy.ops.render.render(animation=True)


if __name__ == "__main__":
    bygg()
