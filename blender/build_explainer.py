"""Builds the explainer animation: how OME hears breathing, reads eyes and plans the day.

This one file makes the whole Blender scene. Change the text or timing at the top and run it again.

In Blender:   start with a new file (it clears the scene it runs in), then Scripting workspace > Open >
              build_explainer.py > Run Script, and press Space to play.
Without it:   <python with bpy> blender/build_explainer.py -- [options]
                --lang nl|en       language of the texts (nl)
                --save FILE.blend  keep the scene
                --stills FOLDER    two pictures per chapter, for a quick look
                --at 3,4.5  with --stills: pictures at these seconds of each chapter instead
                --only a,b         only these chapters (stills and render)
                --render FILE.mp4  the film
                --draft     with --render: half size and rougher, several times faster

The breathing signals and the blinks are real recordings from this project (see extract_signals.py).
The agenda is the dashboard's own demo day, before and after its own replanning rule.
Sizes in the desk scenes are metres. The chest movement is enlarged to be visible, and says so.
"""
import json
import math
import sys
from pathlib import Path

import bpy                  # first: the others only exist once it is loaded
import bmesh
from mathutils import Matrix, Vector

# ------------------------------------------------------------------ what you may want to change ---
LANG = 'nl'
CHAPTERS = [('live_open', 3.5), ('title', 2.5), ('tone', 3.2), ('echo', 3.2), ('signals', 5.9),
            ('eyes', 12.0), ('usecase', 12.0), ('plan', 10.4), ('red_bull', 4.0), ('outro', 3.3)]
# Real footage, in blender/live/. Each slot: the file to use, the second it starts at, and what to show until it exists.
# 'part' is the piece of the picture to show: left, bottom, right, top, as shares of its width and height.
LIVE = {
    'open':         {'file': '1-moe.mp4', 'start': 0.0},
    'breath':       {'file': '2-adem.mp4', 'start': 0.0},
    'breath_app':   {'file': 'app-adem.mp4', 'start': 0.0, 'demo': ('demo-meten.mp4', 2.0), 'part': (0.0, 0.16, 0.31, 0.62)},
    'eyes':         {'file': 'ogen-voor.mp4', 'start': 0.0},       # made by film_eyes.py, as is meting-voor.json
    'day_app':      {'file': 'demo-dag.mp4', 'start': 9.9, 'part': (0.0, 0.0, 1.0, 0.925), 'demo_tag': True},
    'red_bull':     {'file': '4-redbull.mp4', 'start': 0.0},
    'usecase':      {'file': 'usecase.mp4', 'start': 0.0, 'part': (0.0, 0.0, 1.0, 1.0)},    # made by film_usecase.py
    'exercise_app': {'file': 'app-oefening.mp4', 'start': 3.2, 'part': (0.22, 0.12, 0.78, 1.0)},
}
FPS, WIDTH, HEIGHT = 30, 1920, 1080
BREATH_S = 4.0              # one breath of the figure at the desk
CHEST_TRAVEL = 0.022        # metres; really a few millimetres, enlarged to be visible

TEXT = {
    'nl': {
        'open': 'Je agenda weet wanneer je vergadert.\nMaar niet wanneer je op bent.',
        'subtitle': 'Je laptop merkt wanneer je energie zakt',
        'tone': 'Je laptop speelt tonen die de meeste mensen nauwelijks horen.',
        'speakers': 'luidsprekers', 'mic': 'microfoon',
        'echo': 'Je borst kaatst ze terug.\nElke ademhaling verandert de echo.',
        'echo_line': 'echo', 'enlarged': 'beweging uitvergroot',
        'live_breath': 'Zo ziet de app je ademhaling.', 'wait': 'na ongeveer 40 seconden stilzitten',
        'sig_a': 'Zijn vier van de vijf signalen het eens,\ndan toont de meter een getal.',
        'sig_b': 'Bij een lege stoel toonde hij niets.',
        'names': ['sterkte links', 'sterkte rechts', 'timing links', 'timing rechts', 'timingverschil'],
        'repeat': 'herhaalt elke', 'unit': 'ademhalingen per minuut', 'agree': '{} van 5 eens',
        'none': 'geen meting', 'real': 'echte opname',
        'person': 'Persoon achter de laptop', 'empty': 'Lege stoel', 'paced': 'getoond tempo: 13,0',
        'eye': 'De webcam meet hoe lang je knippert.\nLanger knipperen kan op vermoeidheid wijzen.',
        'open_eye': 'hoe open je ogen zijn', 'blink': 'gemiddelde knippering',
        'eye_1': 'De webcam volgt je ogen\nen meet hoe lang je knippert.',
        'eye_2': 'Langer knipperen kan op vermoeidheid wijzen.\nHier: tussen wakker en slaperig in.',
        'eye_3': 'Een lange knippering, dan een dubbele.',
        'use': ['Open OME in je browser.', 'Doe je ademroutine.', 'Plan je taken in.', 'Werk een taak of twee af.',
                'Meet opnieuw. OME waarschuwt op tijd.'],
        'points': 'zes punten per oog, beeld voor beeld', 'poc': 'proof of concept',
        'bull': 'Eerst meten. Een Red Bull. Opnieuw meten.', 'bull_note': 'echte metingen, één persoon, één keer',
        'before': 'VOOR', 'after': 'NA', 'to_do': 'nog te meten', 'exercise': 'Of neem een ademoefening.',
        'energy': 'energie', 'plan_a': 'Ben je moe? Eerst pauze, dan licht werk.',
        'plan_b': 'Coere onthoudt je patroon.\nZwaar werk schuift naar je volgende piek.',
        'today': 'VANDAAG', 'tomorrow': 'MORGEN', 'example': 'voorbeeldagenda', 'tired': 'moe',
        'peak': 'jouw piek', 'remembers': 'onthoudt', 'mem': ['piek 09:00 - 11:00', 'pauze 15 min'],
        'live_day': 'En zo doet de app het.', 'day_note': 'gesimuleerde dag, versneld',
        'demo': 'DEMODATA', 'todo': 'HIER KOMT JULLIE OPNAME',
        'shots': {'open': 'Jij achter je laptop, wrijft in je ogen', 'breath': 'Jij zit stil, van opzij, borst en laptop in beeld',
                  'red_bull': 'Jij drinkt een Red Bull achter je laptop'},
        'tasks': {'team': 'Teamoverleg', 'client': 'Klantgesprek', 'proposal': 'Voorstel schrijven',
                  'figures': 'Cijfers analyseren', 'call': 'Call leverancier', 'mail': 'Mails', 'break': 'Pauze'},
        'tagline': 'Werk met je energie, niet ertegen.',
        'promise': 'Geen wearable.  Geen audio of camerabeelden bewaard.',
    },
    'en': {
        'open': 'Your calendar knows when you have meetings.\nBut not when you are worn out.',
        'subtitle': 'Your laptop notices when your energy drops',
        'tone': 'Your laptop plays tones most people can barely hear.',
        'speakers': 'speakers', 'mic': 'microphone',
        'echo': 'Your chest bounces them back.\nEvery breath changes the echo.',
        'echo_line': 'echo', 'enlarged': 'movement enlarged',
        'live_breath': 'This is how the app sees your breathing.', 'wait': 'after about 40 seconds of sitting still',
        'sig_a': 'If four of the five signals agree,\nthe meter shows a number.',
        'sig_b': 'With an empty chair, it showed nothing.',
        'names': ['strength left', 'strength right', 'timing left', 'timing right', 'timing difference'],
        'repeat': 'repeats every', 'unit': 'breaths per minute', 'agree': '{} of 5 agree',
        'none': 'no reading', 'real': 'real recording',
        'person': 'Person at the laptop', 'empty': 'Empty chair', 'paced': 'pace shown: 13.0',
        'eye': 'The webcam measures how long you blink.\nLonger blinks can be a sign of fatigue.',
        'open_eye': 'how open your eyes are', 'blink': 'average blink',
        'eye_1': 'The webcam follows your eyes\nand measures how long you blink.',
        'eye_2': 'Longer blinks can be a sign of fatigue.\nHere: between awake and sleepy.',
        'eye_3': 'One long blink, then a double.',
        'use': ['Open OME in your browser.', 'Do your breathing routine.', 'Plan your tasks.', 'Finish a task or two.',
                'Check again. OME warns you in time.'],
        'points': 'six points per eye, picture by picture', 'poc': 'proof of concept',
        'bull': 'Measure. A Red Bull. Measure again.', 'bull_note': 'real measurements, one person, once',
        'before': 'BEFORE', 'after': 'AFTER', 'to_do': 'still to measure', 'exercise': 'Or take a breathing exercise.',
        'energy': 'energy', 'plan_a': 'Tired? A break first, then light work.',
        'plan_b': 'Coere remembers your pattern.\nHard work moves to your next peak.',
        'today': 'TODAY', 'tomorrow': 'TOMORROW', 'example': 'example agenda', 'tired': 'tired',
        'peak': 'your peak', 'remembers': 'remembers', 'mem': ['peak 09:00 - 11:00', 'break 15 min'],
        'live_day': 'And this is the app doing it.', 'day_note': 'simulated day, sped up',
        'demo': 'DEMO DATA', 'todo': 'YOUR FOOTAGE GOES HERE',
        'shots': {'open': 'You at your laptop, rubbing your eyes', 'breath': 'You sitting still, from the side, chest and laptop in view',
                  'red_bull': 'You drinking a Red Bull at your laptop'},
        'tasks': {'team': 'Team meeting', 'client': 'Client call', 'proposal': 'Write proposal',
                  'figures': 'Analyse figures', 'call': 'Supplier call', 'mail': 'Emails', 'break': 'Break'},
        'tagline': 'Work with your energy, not against it.',
        'promise': 'No wearable.  No audio or camera pictures kept.',
    },
}

# The dial's own colours (tools/pacer_window.py and dashboard/index.html)
BG, FACE, GUNMETAL, STEEL = (14, 13, 11), (20, 18, 15), (60, 56, 48), (104, 97, 84)
BRASS, BRASS_DIM, BONE, MUTED, ALERT = (218, 166, 78), (150, 112, 52), (233, 225, 205), (154, 146, 127), (229, 112, 58)
FONT_FILE = Path(r'C:\Windows\Fonts\bahnschrift.ttf')

try:
    HERE = Path(__file__).resolve().parent
except NameError:
    HERE = Path(bpy.data.filepath or '.').resolve().parent
if not (HERE / 'explainer_data.json').exists() and bpy.context.space_data and getattr(bpy.context.space_data, 'text', None):
    HERE = Path(bpy.context.space_data.text.filepath).resolve().parent

T = TEXT[LANG]
DATA = {}
MATS = {}


# ---------------------------------------------------------------------------------- helpers --------
def lin(rgb, a=1.0):
    return tuple(c / 255 / 12.92 if c / 255 <= 0.04045 else ((c / 255 + 0.055) / 1.055) ** 2.4 for c in rgb) + (a,)


def num(value, digits=1):
    s = f'{value:.{digits}f}'
    return s.replace('.', ',') if LANG == 'nl' else s


def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def set_input(node, name, value):
    if name in node.inputs:
        node.inputs[name].default_value = value


def glow_mat(rgb, strength=1.0):
    """Flat light-emitting colour. Its transparency is the object's own colour alpha, so it can fade."""
    name = f'glow {rgb} {strength}'
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    info, em = nt.nodes.new('ShaderNodeObjectInfo'), nt.nodes.new('ShaderNodeEmission')
    clear, mix = nt.nodes.new('ShaderNodeBsdfTransparent'), nt.nodes.new('ShaderNodeMixShader')
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    em.inputs['Color'].default_value = lin(rgb)
    em.inputs['Strength'].default_value = strength
    nt.links.new(info.outputs['Alpha'], mix.inputs[0])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs['Surface'])
    m.surface_render_method = 'BLENDED'
    m.diffuse_color = lin(rgb)
    MATS[name] = m
    return m


def shade_mat():
    """Dark panel that fades out towards its top edge (vertex colour 'fade'), behind the captions."""
    if 'shade' in MATS:
        return MATS['shade']
    m = bpy.data.materials.new('caption shade')
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    attr, em = nt.nodes.new('ShaderNodeAttribute'), nt.nodes.new('ShaderNodeEmission')
    attr.attribute_name = 'fade'
    clear, mix = nt.nodes.new('ShaderNodeBsdfTransparent'), nt.nodes.new('ShaderNodeMixShader')
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    em.inputs['Color'].default_value = lin(BG)
    nt.links.new(attr.outputs['Fac'], mix.inputs[0])
    nt.links.new(clear.outputs[0], mix.inputs[1])
    nt.links.new(em.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs['Surface'])
    m.surface_render_method = 'BLENDED'
    MATS['shade'] = m
    return m


def shell_mat(rgb, strength):
    """A sound front: bright where you look along it, nearly clear where you look through it."""
    name = f'sound {rgb}'
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    new, link = nt.nodes.new, nt.links.new
    info, attr, facing = new('ShaderNodeObjectInfo'), new('ShaderNodeAttribute'), new('ShaderNodeLayerWeight')
    attr.attribute_name = 'fade'
    facing.inputs['Blend'].default_value = 0.35
    power, scale, m1, m2 = (new('ShaderNodeMath') for _ in range(4))
    power.operation, scale.operation, m1.operation, m2.operation = 'POWER', 'MULTIPLY_ADD', 'MULTIPLY', 'MULTIPLY'
    link(facing.outputs['Facing'], power.inputs[0])
    power.inputs[1].default_value = 5.0
    link(power.outputs[0], scale.inputs[0])
    scale.inputs[1].default_value, scale.inputs[2].default_value = 0.95, 0.035
    link(scale.outputs[0], m1.inputs[0])
    link(attr.outputs['Fac'], m1.inputs[1])
    link(m1.outputs[0], m2.inputs[0])
    link(info.outputs['Alpha'], m2.inputs[1])
    em, clear, mix, out = (new('ShaderNodeEmission'), new('ShaderNodeBsdfTransparent'), new('ShaderNodeMixShader'),
                           new('ShaderNodeOutputMaterial'))
    em.inputs['Color'].default_value, em.inputs['Strength'].default_value = lin(rgb), strength
    link(m2.outputs[0], mix.inputs[0])
    link(clear.outputs[0], mix.inputs[1])
    link(em.outputs[0], mix.inputs[2])
    link(mix.outputs[0], out.inputs['Surface'])
    m.surface_render_method = 'BLENDED'
    MATS[name] = m
    return m


def solid_mat(name, rgb, rough=0.5, metal=0.0, glow=None):
    if name in MATS:
        return MATS[name]
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = lin(rgb)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if glow:
        set_input(b, 'Emission Color', lin(glow[0]))
        set_input(b, 'Emission Strength', glow[1])
    m.diffuse_color = lin(rgb)
    MATS[name] = m
    return m


def floor_mat():
    m = solid_mat('floor', (34, 30, 25), 0.75)
    nt = m.node_tree
    if 'far' in nt.nodes:
        return m
    new, link = nt.nodes.new, nt.links.new
    where, dist, ramp = new('ShaderNodeTexCoord'), new('ShaderNodeVectorMath'), new('ShaderNodeMapRange')
    ramp.name, dist.operation = 'far', 'LENGTH'
    ramp.inputs['From Min'].default_value, ramp.inputs['From Max'].default_value = 0.6, 3.4
    ramp.interpolation_type = 'SMOOTHSTEP'
    dark, mix = new('ShaderNodeEmission'), new('ShaderNodeMixShader')
    dark.inputs['Color'].default_value = lin(BG)
    link(where.outputs['Object'], dist.inputs[0])
    link(dist.outputs['Value'], ramp.inputs['Value'])
    link(ramp.outputs[0], mix.inputs[0])
    link(nt.nodes['Principled BSDF'].outputs[0], mix.inputs[1])
    link(dark.outputs[0], mix.inputs[2])
    link(mix.outputs[0], nt.nodes['Material Output'].inputs['Surface'])
    return m


def body_mat():
    """The figure: matte, with a warm glow on the chest wherever vertex colour 'chest' says so."""
    m = solid_mat('figure', (128, 121, 108), 0.55)
    nt = m.node_tree
    if 'chest' not in nt.nodes:
        attr = nt.nodes.new('ShaderNodeAttribute')
        attr.name = attr.attribute_name = 'chest'
        info, mul = nt.nodes.new('ShaderNodeObjectInfo'), nt.nodes.new('ShaderNodeMath')
        mul.operation = 'MULTIPLY'
        nt.links.new(attr.outputs['Fac'], mul.inputs[0])
        nt.links.new(info.outputs['Alpha'], mul.inputs[1])       # object alpha = how lit the chest is
        b = nt.nodes['Principled BSDF']
        b.inputs['Emission Color'].default_value = lin(BRASS)
        nt.links.new(mul.outputs[0], b.inputs['Emission Strength'])
    return m


def fcurves(owner):
    act = owner.animation_data.action
    if hasattr(act, 'fcurves'):                                  # Blender 4
        return act.fcurves
    return act.layers[0].strips[0].channelbag(owner.animation_data.action_slot).fcurves


class Chapter:
    """One set, built far away from the others, with its own camera and on-screen layer."""

    def __init__(self, name, index, start, seconds):
        self.name, self.index, self.start, self.seconds = name, index, start, seconds
        self.f0, self.f1 = 1 + round(start * FPS), 1 + round((start + seconds) * FPS)
        self.coll = bpy.data.collections.new(f'{index + 1} {name}')
        bpy.context.scene.collection.children.link(self.coll)
        self.root = self.empty('root', None)
        self.root.location = (0, index * 100.0, 0)            # further than any camera sees (45)

    def frame(self, t):
        return self.f0 + t * FPS

    def add(self, obj, parent):
        self.coll.objects.link(obj)
        if parent is not None:
            obj.parent = parent
        return obj

    def empty(self, name, parent):
        e = bpy.data.objects.new(f'{self.name} {name}', None)
        e.empty_display_size = 0.1
        return self.add(e, parent)

    def keys(self, owner, path, points, index=None, mode='BEZIER'):
        """points: [(seconds in this chapter, value), ...]"""
        for t, v in points:
            if index is None:
                setattr(owner, path, v)
                owner.keyframe_insert(path, frame=self.frame(t))
            else:
                arr = getattr(owner, path)
                arr[index] = v
                owner.keyframe_insert(path, index=index, frame=self.frame(t))
        full = path if owner.id_data == owner else owner.path_from_id(path)
        for fc in fcurves(owner.id_data):
            if fc.data_path == full and (index is None or fc.array_index == index):
                for k in fc.keyframe_points:
                    k.interpolation = mode
                    if mode == 'BEZIER':
                        k.handle_left_type = k.handle_right_type = 'AUTO_CLAMPED'
                fc.update()

    def fade(self, obj, t_in=None, t_out=None, rise=0.45, peak=1.0):
        pts = []
        if t_in is not None:
            pts += [(t_in, 0.0), (t_in + rise, peak)]
        else:
            pts += [(0, peak)]
        if t_out is not None:
            pts += [(t_out - 0.35, peak), (t_out, 0.0)]
        self.keys(obj, 'color', pts, index=3)
        return obj

    def camera(self, path, look, lens=50):
        """path and look: [(seconds, (x, y, z)), ...]. Returns the on-screen layer: 16 wide, 9 high."""
        data = bpy.data.cameras.new(f'{self.name} camera')
        data.lens, data.clip_start, data.clip_end = lens, 0.01, 45.0
        cam = self.add(bpy.data.objects.new(data.name, data), self.root)
        aim = self.empty('camera aim', self.root)
        for obj, pts in ((cam, path), (aim, look)):
            for axis in range(3):
                self.keys(obj, 'location', [(t, p[axis]) for t, p in pts], index=axis)
        c = cam.constraints.new('TRACK_TO')
        c.target, c.track_axis, c.up_axis = aim, 'TRACK_NEGATIVE_Z', 'UP_Y'
        marker = bpy.context.scene.timeline_markers.new(self.name, frame=self.f0)
        marker.camera = cam
        self.cam = cam
        hud = self.empty('screen layer', cam)
        hud.location = (0, 0, -0.3)
        s = 0.3 * (data.sensor_width / lens) / 16.0
        hud.scale = (s, s, s)
        self.hud = hud
        return hud


def mesh_object(ch, name, verts, faces, mat, parent, smooth=False, edges=()):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(v) for v in verts], list(edges), faces)
    if mat:
        me.materials.append(mat)
    if smooth:
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.update()
    return ch.add(bpy.data.objects.new(name, me), parent)


def bm_object(ch, name, bm, mat, parent, smooth=False):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    if smooth:
        me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    return ch.add(bpy.data.objects.new(name, me), parent)


def box(ch, name, size, loc, mat, parent, bevel=0.0, rot=(0, 0, 0)):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0, matrix=Matrix.Diagonal((*size, 1)))
    obj = bm_object(ch, name, bm, mat, parent)
    obj.location, obj.rotation_euler = loc, rot
    if bevel:
        mod = obj.modifiers.new('soft edges', 'BEVEL')
        mod.width, mod.segments, mod.limit_method = bevel, 4, 'NONE'
        obj.data.polygons.foreach_set('use_smooth', [True] * len(obj.data.polygons))
        mod.harden_normals = True
    return obj


def ball(ch, name, r, loc, mat, parent, seg=32):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=seg // 2, radius=1.0)
    obj = bm_object(ch, name, bm, mat, parent, smooth=True)
    obj.location = loc
    obj.scale = (r, r, r) if isinstance(r, (int, float)) else r
    return obj


def line(ch, name, pts, width, mat, parent, cyclic=False, res=2):
    """A round stroke through pts (x, y) or (x, y, z). Draw it on with .data.bevel_factor_end."""
    cu = bpy.data.curves.new(name, 'CURVE')
    cu.dimensions = '3D'
    sp = cu.splines.new('POLY')
    sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts):
        p.co = (q[0], q[1], q[2] if len(q) > 2 else 0.0, 1.0)
    sp.use_cyclic_u = cyclic
    cu.bevel_depth, cu.bevel_resolution, cu.use_fill_caps = width / 2, res, True
    cu.bevel_factor_mapping_end = 'SPLINE'
    cu.materials.append(mat)
    return ch.add(bpy.data.objects.new(name, cu), parent)


def ring(ch, name, r, width, mat, parent, loc=(0, 0, 0), n=128, a0=0.0, a1=360.0):
    full = abs(a1 - a0) >= 360
    pts = [(r * math.cos(math.radians(a0 + (a1 - a0) * i / (n if full else n - 1))),
            r * math.sin(math.radians(a0 + (a1 - a0) * i / (n if full else n - 1)))) for i in range(n)]
    obj = line(ch, name, pts, width, mat, parent, cyclic=full)
    obj.location = loc
    return obj


FONT = None


def text(ch, body, x, y, size, mat, parent, align='CENTER', z=0.0, t_in=None, t_out=None, spacing=1.0):
    global FONT
    if FONT is None:
        FONT = bpy.data.fonts.load(str(FONT_FILE)) if FONT_FILE.exists() else False
    cu = bpy.data.curves.new(body.split('\n')[0][:40], 'FONT')
    cu.body, cu.size, cu.align_x, cu.align_y = body, size, align, 'CENTER'
    cu.space_character, cu.space_line = spacing, 1.15
    if FONT:
        cu.font = FONT
    cu.materials.append(mat)
    obj = ch.add(bpy.data.objects.new(cu.name, cu), parent)
    obj.location = (x, y, z)
    if t_in is not None or t_out is not None:
        ch.fade(obj, t_in, t_out)
    return obj


def quad(ch, name, x0, y0, x1, y1, mat, parent, z=0.0):
    return mesh_object(ch, name, [(x0, y0, z), (x1, y0, z), (x1, y1, z), (x0, y1, z)], [(0, 1, 2, 3)], mat, parent)


def caption(ch, body, t_in, t_out=None):
    return text(ch, body, 0, -3.60, 0.43, glow_mat(BONE), ch.hud, t_in=t_in, t_out=t_out, z=0.05)


def shade(ch, top=-1.9):
    obj = quad(ch, 'caption shade', -8.4, -4.8, 8.4, top, shade_mat(), ch.hud)
    obj.location[2] = -0.5                                       # behind every text
    a = obj.data.attributes.new('fade', 'FLOAT', 'POINT')
    a.data.foreach_set('value', [1.35, 1.35, 0.0, 0.0])
    return obj


def light(ch, name, kind, energy, loc, target, rgb=(255, 255, 255), size=1.0):
    d = bpy.data.lights.new(f'{ch.name} {name}', kind)
    d.energy, d.color = energy, lin(rgb)[:3]
    if kind == 'AREA':
        d.size = size
    d.use_custom_distance, d.cutoff_distance = True, 40.0         # never reaches the next set
    obj = ch.add(bpy.data.objects.new(d.name, d), ch.root)
    obj.location = loc
    obj.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat('-Z', 'Y').to_euler()
    return obj


# ------------------------------------------------------------------------- the desk, three times ---
FIGURE = None


def figure_mesh():
    """A seated, faceless figure: simple solids melted into one skin, with a shape key for the breath."""
    global FIGURE
    if FIGURE:
        return FIGURE
    bm = bmesh.new()

    def loft(sections, seg=28):
        rings = []
        for cx, cy, cz, rx, ry in sections:
            rings.append([bm.verts.new((cx + rx * math.cos(a), cy + ry * math.sin(a), cz))
                          for a in (2 * math.pi * i / seg for i in range(seg))])
        for lo, hi in zip(rings, rings[1:]):
            for i in range(seg):
                bm.faces.new((lo[i], lo[(i + 1) % seg], hi[(i + 1) % seg], hi[i]))
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[-1])

    def limb(a, b, ra, rb, seg=20):
        a, b = Vector(a), Vector(b)
        rot = (b - a).to_track_quat('Z', 'Y').to_matrix().to_4x4()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=ra, radius2=rb, depth=(b - a).length,
                              matrix=Matrix.Translation((a + b) / 2) @ rot)
        for p, r in ((a, ra), (b, rb)):
            blob(p, (r, r, r))

    def blob(c, r):
        bmesh.ops.create_uvsphere(bm, u_segments=28, v_segments=16, radius=1.0,
                                  matrix=Matrix.Translation(c) @ Matrix.Diagonal((*r, 1)))

    loft([(0.03, 0, 0.45, .105, .165), (0.02, 0, 0.55, .11, .16), (0.005, 0, 0.68, .098, .138),
          (-0.01, 0, 0.80, .108, .15), (-0.015, 0, 0.92, .118, .168), (-0.005, 0, 1.00, .108, .178),
          (0.008, 0, 1.055, .08, .15), (0.012, 0, 1.095, .058, .085)])
    limb((0.012, 0, 1.06), (-0.010, 0, 1.18), .056, .052)
    blob((-0.02, 0, 1.290), (.098, .076, .112))
    blob((-0.045, 0, 1.230), (.066, .056, .07))
    blob((-0.118, 0, 1.262), (.014, .012, .02))                                   # nose
    for s in (-1, 1):
        limb((0.0, s * .185, 1.005), (-0.07, s * .235, .775), .056, .043)          # upper arm
        limb((-0.07, s * .235, .775), (-0.36, s * .10, .785), .041, .027)          # forearm
        blob((-0.415, s * .085, .78), (.055, .036, .016))                          # hand
        limb((0.02, s * .09, .50), (-0.40, s * .10, .50), .082, .058)              # thigh
        limb((-0.40, s * .10, .50), (-0.36, s * .10, .09), .055, .036)             # shin
        blob((-0.42, s * .10, .045), (.12, .042, .042))                            # foot
    me = bpy.data.meshes.new('figure raw')
    bm.to_mesh(me)
    bm.free()
    tmp = bpy.data.objects.new('figure raw', me)
    bpy.context.scene.collection.objects.link(tmp)
    r = tmp.modifiers.new('melt', 'REMESH')
    r.mode, r.voxel_size = 'VOXEL', 0.0085
    s = tmp.modifiers.new('smooth', 'SMOOTH')
    s.factor, s.iterations = 0.6, 9
    dg = bpy.context.evaluated_depsgraph_get()
    dg.update()
    skin = bpy.data.meshes.new_from_object(tmp.evaluated_get(dg))
    bpy.data.objects.remove(tmp)
    skin.name = 'figure'
    skin.polygons.foreach_set('use_smooth', [True] * len(skin.polygons))
    skin.materials.clear()
    skin.materials.append(body_mat())
    chest = skin.attributes.new('chest', 'FLOAT', 'POINT')
    FIGURE = skin
    for i, v in enumerate(skin.vertices):
        p = v.co
        w = math.exp(-((p.z - 0.91) / 0.085) ** 2 - (p.y / 0.11) ** 2) if p.x < -0.04 and v.normal.x < 0.1 else 0.0
        chest.data[i].value = w
    return skin


def figure(ch, breath=True, chest=None):
    me = figure_mesh().copy()
    obj = ch.add(bpy.data.objects.new('figure', me), ch.root)
    obj.shape_key_add(name='rest')
    inhale = obj.shape_key_add(name='inhale')
    for i, v in enumerate(me.vertices):
        p = v.co
        if p.z > 1.12 or p.x < -0.2:
            continue
        w = math.exp(-((p.z - 0.91) / 0.13) ** 2) * (1.0 if p.x < 0 else 0.25) * math.exp(-(p.y / 0.19) ** 4)
        inhale.data[i].co = p + Vector((-CHEST_TRAVEL * w, p.y * 0.10 * w, 0.006 * w))
    if breath:
        steps = int(ch.seconds * 10) + 1
        ch.keys(inhale, 'value', [(i / 10, breath_at(i / 10)) for i in range(steps)])
    obj.color[3] = 0.0
    if chest:
        ch.keys(obj, 'color', chest, index=3)
    return obj


def breath_at(t):
    return 0.5 - 0.5 * math.cos(2 * math.pi * t / BREATH_S)


SPEAKER = Vector((-0.585, 0.0, 0.765))
CHEST = Vector((-0.145, 0.0, 0.93))
MIC = Vector((-0.70, 0.0, 0.975))


def desk(ch, figure_chest=None):
    """Desk, laptop, chair, figure and light."""
    root = ch.root
    wood, dark = solid_mat('desk top', (74, 58, 42), 0.62), solid_mat('dark metal', (34, 32, 28), 0.38, 0.6)
    body, brass = solid_mat('laptop', (120, 115, 104), 0.32, 0.85), solid_mat('brass', BRASS, 0.28, 1.0)
    f = box(ch, 'floor', (40, 40, 0.02), (0, 0, -0.01), floor_mat(), root)
    f.visible_shadow = False
    box(ch, 'desk top', (0.78, 1.5, 0.032), (-0.66, 0, 0.724), wood, root, 0.008)
    for y in (-0.66, 0.66):
        box(ch, 'desk leg', (0.6, 0.035, 0.70), (-0.68, y, 0.355), dark, root, 0.006)
    # laptop
    box(ch, 'laptop base', (0.235, 0.335, 0.014), (-0.505, 0, 0.748), body, root, 0.005)
    keys = bmesh.new()
    for r in range(5):
        for c in range(13):
            bmesh.ops.create_cube(keys, size=1.0, matrix=Matrix.Translation((-0.575 + r * 0.0195, -0.132 + c * 0.022, 0.7565))
                                  @ Matrix.Diagonal((0.016, 0.0185, 0.003, 1)))
    bm_object(ch, 'keys', keys, dark, root)
    lid = ch.empty('laptop lid', root)
    lid.location, lid.rotation_euler = (-0.622, 0, 0.754), (0, math.radians(-18), 0)
    box(ch, 'lid', (0.007, 0.335, 0.225), (0, 0, 0.1125), body, lid, 0.003)
    box(ch, 'display', (0.001, 0.318, 0.202), (0.0042, 0, 0.114), solid_mat('display', (12, 11, 9), 0.25, glow=(BRASS, 0.05)), lid)
    face = ch.empty('display face', lid)                         # the dial on the laptop's own screen
    face.location, face.rotation_euler = (0.0052, 0, 0.114), (math.radians(90), 0, math.radians(90))
    ring(ch, 'screen dial', 0.072, 0.0012, glow_mat(STEEL), face)
    live = ring(ch, 'screen breath', 0.05, 0.0028, glow_mat(BRASS, 2.2), face)
    n = int(ch.seconds * 10) + 1
    for axis in (0, 1):
        ch.keys(live, 'scale', [(i / 10, 0.62 + 0.5 * breath_at(i / 10)) for i in range(n)], index=axis)
    for y in (-0.15, 0.15):                                       # speaker grilles
        box(ch, 'speaker grille', (0.10, 0.012, 0.001), (-0.535, y, 0.7556), brass, root)
    # chair
    cloth = solid_mat('chair', (44, 40, 34), 0.8)
    box(ch, 'seat', (0.44, 0.46, 0.06), (-0.04, 0, 0.395), cloth, root, 0.025)
    box(ch, 'back rest', (0.05, 0.40, 0.44), (0.20, 0, 0.82), cloth, root, 0.022, (0, math.radians(7), 0))
    box(ch, 'back post', (0.025, 0.06, 0.42), (0.205, 0, 0.52), dark, root, 0.006)
    line(ch, 'chair post', [(-0.02, 0, 0.37), (-0.02, 0, 0.07)], 0.05, dark, root)
    for i in range(5):
        a = math.radians(72 * i + 20)
        line(ch, 'chair foot', [(-0.02, 0, 0.07), (-0.02 + 0.27 * math.cos(a), 0.27 * math.sin(a), 0.035)], 0.032, dark, root)
    # a mug, so it is somebody's desk
    line(ch, 'mug', [(-0.46, 0.36, 0.741), (-0.46, 0.36, 0.825)], 0.072, solid_mat('mug', (150, 112, 52), 0.5), root, res=8)
    fig = figure(ch, chest=figure_chest)
    light(ch, 'key', 'AREA', 62, (-1.7, -1.7, 2.3), (-0.1, 0, 0.9), (255, 228, 192), 1.4)
    light(ch, 'rim', 'AREA', 75, (1.5, 1.5, 2.0), (0, 0, 1.0), (255, 190, 110), 0.8)
    light(ch, 'fill', 'AREA', 34, (0.8, -2.6, 1.2), (-0.2, 0, 0.8), (196, 208, 226), 2.0)
    light(ch, 'screen light', 'AREA', 1.6, (-0.60, 0, 0.90), (0, 0, 1.1), (255, 205, 130), 0.25)
    return fig


def cap_mesh(half_angle):
    """Part of a sphere around +X, fading out towards its edge."""
    name = f'sound front {half_angle}'
    if name in bpy.data.meshes:
        return bpy.data.meshes[name]
    rows, seg, verts, fade, faces = 26, 72, [(1.0, 0.0, 0.0)], [1.0], []
    for r in range(1, rows + 1):
        th = math.radians(half_angle) * r / rows
        for s in range(seg):
            a = 2 * math.pi * s / seg
            verts.append((math.cos(th), math.sin(th) * math.cos(a), math.sin(th) * math.sin(a)))
            fade.append(1 - (r / rows) ** 3)
    at = lambda r, s: 1 + (r - 1) * seg + s % seg
    for s in range(seg):
        faces.append((0, at(1, s), at(1, s + 1)))
        for r in range(1, rows):
            faces.append((at(r, s), at(r + 1, s), at(r + 1, s + 1), at(r, s + 1)))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.polygons.foreach_set('use_smooth', [True] * len(me.polygons))
    me.attributes.new('fade', 'FLOAT', 'POINT').data.foreach_set('value', fade)
    return me


def sound(ch, name, origin, towards, mat, times, reach, half_angle, travel=1.5, r0=0.03, strength=None):
    """Sound fronts leaving `origin`, one per entry in times."""
    aim = (Vector(towards) - Vector(origin)).to_track_quat('X', 'Z').to_euler()
    for t in times:
        me = cap_mesh(half_angle).copy()
        me.materials.append(mat)
        obj = ch.add(bpy.data.objects.new(name, me), ch.root)
        obj.location, obj.rotation_euler = origin, aim
        for axis in range(3):
            ch.keys(obj, 'scale', [(t, r0), (t + travel, reach)], index=axis, mode='LINEAR')
        top = strength(t) if strength else 1.0
        ch.keys(obj, 'color', [(t - 0.02, 0.0), (t + 0.15, top), (t + travel * 0.72, top * 0.9), (t + travel, 0.0)],
                index=3, mode='LINEAR')


def spread(a, b, step):
    return [a + i * step for i in range(int((b - a) / step) + 1)]


def pointer(ch, body, at, text_at, t_in, t_out=None, align='CENTER'):
    """A label in the set itself, with a thin line to the thing it names. Faces the camera."""
    holder = ch.empty(f'label {body}', ch.root)
    holder.location = text_at
    c = holder.constraints.new('COPY_ROTATION')
    c.target = ch.cam
    text(ch, body, 0, 0, 0.042, glow_mat(BONE), holder, align=align, t_in=t_in, t_out=t_out)
    d = Vector(at) - Vector(text_at)
    ln = line(ch, f'pointer {body}', [Vector(text_at) + d * 0.22, Vector(text_at) + d * 0.9], 0.0016, glow_mat(BRASS), ch.root)
    ch.fade(ln, t_in, t_out)


# -------------------------------------------------------------------------------- the chapters -----
def movie(ch, key, x0, y0, x1, y1):
    """Real footage filling the rectangle x0..x1, y0..y1 of the screen layer. Returns 'real', 'demo' or None."""
    slot = LIVE[key]
    path, start, state = HERE / 'live' / slot['file'], slot['start'], 'real'
    if not path.exists() and slot.get('demo'):
        path, start, state = HERE / 'live' / slot['demo'][0], slot['demo'][1], 'demo'
    if path.exists():
        img = bpy.data.images.load(str(path))
        img.source = 'MOVIE'
        w, h = img.size
        if 'part' in slot:                                       # app pictures are shown whole: fit the height to them
            l, b, rr, t = slot['part']
            mid, half = (y0 + y1) / 2, (x1 - x0) * (t - b) * h / ((rr - l) * w) / 2
            y0, y1 = mid - half, mid + half
    frame = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    line(ch, f'{key} frame', frame, 0.03, glow_mat(BRASS_DIM), ch.hud, cyclic=True)
    if not path.exists():
        quad(ch, f'{key} empty', x0, y0, x1, y1, glow_mat(FACE), ch.hud, z=-0.05)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        text(ch, T['todo'], cx, cy + 0.35, 0.42 if x1 - x0 > 9 else 0.34, glow_mat(BRASS, 1.2), ch.hud)
        words, rows, room = T['shots'][key].split(), [''], int((x1 - x0) * 4.6)
        for w in words:
            rows.append(w) if len(rows[-1]) + len(w) > room else rows.__setitem__(-1, (rows[-1] + ' ' + w).strip())
        text(ch, '\n'.join(rows), cx, cy - 0.35, 0.30, glow_mat(MUTED), ch.hud)
        return None
    l, b, rr, t = slot.get('part', (0.0, 0.0, 1.0, 1.0))
    have, want = (rr - l) * w / ((t - b) * h), (x1 - x0) / (y1 - y0)
    if have > want:                                              # fill the rectangle, trim what sticks out
        mid, half = (l + rr) / 2, (rr - l) * want / have / 2
        l, rr = mid - half, mid + half
    else:
        mid, half = (b + t) / 2, (t - b) * have / want / 2
        b, t = mid - half, mid + half
    obj = quad(ch, f'{key} footage', x0, y0, x1, y1, None, ch.hud, z=-0.05)
    uv = obj.data.uv_layers.new(name='UVMap')
    for i, c in enumerate([(l, b), (rr, b), (rr, t), (l, t)]):
        uv.data[i].uv = c
    m = bpy.data.materials.new(f'{key} footage')
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    tex, em, out = nt.nodes.new('ShaderNodeTexImage'), nt.nodes.new('ShaderNodeEmission'), nt.nodes.new('ShaderNodeOutputMaterial')
    tex.image, tex.extension = img, 'EXTEND'
    user = tex.image_user
    user.frame_duration, user.use_auto_refresh = max(1, img.frame_duration), True
    user.frame_start, user.frame_offset = ch.f0, round(start * FPS)
    nt.links.new(tex.outputs['Color'], em.inputs['Color'])
    nt.links.new(em.outputs[0], out.inputs['Surface'])
    obj.data.materials.append(m)
    if state == 'demo' or slot.get('demo_tag'):
        tag(ch, T['demo'], x1, y1 + 0.32)
    return state


def tag(ch, body, x, y, rgb=BRASS):
    """A small filled label, its right edge at x."""
    w = len(body) * 0.175 + 0.3
    quad(ch, f'tag {body}', x - w, y - 0.19, x, y + 0.19, glow_mat(rgb), ch.hud, z=0.02)
    text(ch, body, x - w / 2, y, 0.24, glow_mat(BG), ch.hud, z=0.06)


def live_stage(ch):
    return ch.camera([(0, (0, -22.0, 0)), (ch.seconds, (0, -22.0, 0))], [(0, (0, 0, 0)), (ch.seconds, (0, 0, 0))], lens=50)


def build_live_open(ch):
    live_stage(ch)
    movie(ch, 'open', -8.05, -4.55, 8.05, 4.55)
    shade(ch, top=-1.4)
    caption(ch, T['open'], 0.2)


def build_live_breath(ch):
    live_stage(ch)
    movie(ch, 'breath', -7.5, -2.6, 0.9, 4.0)
    movie(ch, 'breath_app', 1.3, -2.6, 7.5, 4.0)
    caption(ch, T['live_breath'], 0.1)
    text(ch, T['wait'], 0, -4.12, 0.28, glow_mat(MUTED), ch.hud, t_in=0.3)


def measurement(tag):
    path = HERE / 'live' / f'meting-{tag}.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.exists() else None


def build_eyes(ch):
    both = HERE / 'live' / f'ogen-adem-{LANG}.mp4'                # made by eyes_and_breath.py
    if both.exists():
        live_stage(ch)
        LIVE['eyes_breath'] = {'file': both.name, 'start': 22.2, 'part': (0.012, 0.012, 0.988, 0.898)}
        movie(ch, 'eyes_breath', -6.9, -2.6, 6.9, 4.1)
        caption(ch, T['eye_1'], 0.0, 4.4)
        caption(ch, T['eye_2'], 4.4, 9.8)
        caption(ch, T['eye_3'], 9.8)                             # the long blink is at 10 s in this stretch, the double at 11
        return
    take = measurement('voor')
    if not take or not (HERE / 'live' / LIVE['eyes']['file']).exists():
        return build_clockwork_eye(ch)
    live_stage(ch)
    movie(ch, 'eyes', -7.5, -2.35, -0.4, 3.685)                  # the picture is 1200 x 1020
    text(ch, T['points'], -3.95, 4.02, 0.28, glow_mat(MUTED), ch.hud)
    x0, x1, base, high = 0.2, 7.4, 0.55, 2.2
    shot = [(t, o) for t, o in zip(take['shot']['time_s'], take['shot']['openness']) if o is not None and t <= ch.seconds]
    text(ch, T['open_eye'], x0, base + high + 0.75, 0.38, glow_mat(BONE), ch.hud, align='LEFT')
    line(ch, 'trace axis', [(x0, base), (x1, base)], 0.014, glow_mat(GUNMETAL), ch.hud)
    pts = [(x0 + (x1 - x0) * t / ch.seconds, base + high * clamp(o, 0.0, 1.15), 0.03) for t, o in shot]
    trace = line(ch, 'eye trace', pts, 0.045, glow_mat(BRASS, 1.5), ch.hud)
    total, run, grow = sum(math.dist(a, b) for a, b in zip(pts, pts[1:])), 0.0, [(0.0, 0.0)]
    for k in range(1, len(pts)):
        run += math.dist(pts[k - 1], pts[k])
        grow.append((shot[k][0], run / total))
    ch.keys(trace.data, 'bevel_factor_end', grow, mode='LINEAR')
    now = ball(ch, 'newest point', 0.10, pts[0], glow_mat(ALERT, 1.6), ch.hud, seg=20)
    for axis in (0, 1):
        ch.keys(now, 'location', [(t, p[axis]) for (t, _), p in zip(shot, pts)], index=axis, mode='LINEAR')
    if take['blink_ms']:
        text(ch, f"{take['blink_ms']:.0f} ms", x0, -1.0, 1.15, glow_mat(BONE), ch.hud, align='LEFT', t_in=3.0)
        text(ch, T['blink'], x0, -1.95, 0.36, glow_mat(MUTED), ch.hud, align='LEFT', t_in=3.2)
    caption(ch, T['eye'], 0.1)


def build_red_bull(ch):
    """The two real measurements side by side, whatever they say. Nothing is filled in until both were made."""
    live_stage(ch)
    movie(ch, 'red_bull', -7.5, -2.6, 0.3, 4.0)
    both = [measurement('voor'), measurement('na')]
    longest = max([m['blink_ms'] for m in both if m and m['blink_ms']] + [300.0])
    for i, (m, label) in enumerate(zip(both, (T['before'], T['after']))):
        y, t = 2.75 - 3.0 * i, 0.3 + 1.2 * i
        text(ch, label, 1.0, y + 0.55, 0.36, glow_mat(BRASS, 1.2), ch.hud, align='LEFT', t_in=t, spacing=1.1)
        if m and m['blink_ms']:
            text(ch, f"{m['blink_ms']:.0f} ms", 1.0, y - 0.35, 1.0, glow_mat(BONE), ch.hud, align='LEFT', t_in=t + 0.2)
            w = 6.2 * m['blink_ms'] / longest
            bar = box(ch, f'bar {label}', (1.0, 0.16, 0.02), (1.0, y - 1.15, 0), glow_mat(BRASS if i else STEEL, 1.2), ch.hud)
            ch.keys(bar, 'scale', [(t + 0.2, 0.001), (t + 0.9, w)], index=0)
            ch.keys(bar, 'location', [(t + 0.2, 1.0), (t + 0.9, 1.0 + w / 2)], index=0)
            text(ch, m['recorded'].split()[1], 7.2, y + 0.55, 0.30, glow_mat(MUTED), ch.hud, align='RIGHT', t_in=t)
        else:
            text(ch, T['to_do'], 1.0, y - 0.35, 0.50, glow_mat(MUTED), ch.hud, align='LEFT', t_in=t + 0.2)
    text(ch, T['blink'], 1.0, -2.35, 0.28, glow_mat(MUTED), ch.hud, align='LEFT', t_in=0.3)
    caption(ch, T['bull'], 0.0)
    text(ch, T['bull_note'], 0, -4.12, 0.28, glow_mat(MUTED), ch.hud, t_in=0.3)


def build_usecase(ch):
    live_stage(ch)
    movie(ch, 'usecase', -6.1, -2.6, 6.1, 4.1)
    cuts = [0.0, 1.9, 4.2, 6.7, 9.0, None]                       # the same moments as in film_usecase.py
    for body, a, b in zip(T['use'], cuts, cuts[1:]):
        caption(ch, body, a, b)
    text(ch, T['day_note'], 0, -4.12, 0.28, glow_mat(MUTED), ch.hud, t_in=0.3)


def build_exercise(ch):
    live_stage(ch)
    movie(ch, 'exercise_app', -3.75, -2.6, 3.75, 4.1)
    caption(ch, T['exercise'], 0.0)


def build_live_day(ch):
    live_stage(ch)
    movie(ch, 'day_app', -6.05, -2.75, 6.05, 4.06)
    caption(ch, T['live_day'], 0.1)
    text(ch, T['day_note'], 0, -4.12, 0.28, glow_mat(MUTED), ch.hud, t_in=0.3)


def logo(ch, parent, cx, cy, width, charge):
    """The OME mark, from the shapes in ome-titelkaart.png (measured in its pixels). The block is the battery's charge.

    charge(block_orange, block_brass) animates the two colours of the block; left alone it is the logo itself."""
    holder = ch.empty('OME logo', parent)
    k = width / 1000.0
    holder.location, holder.scale = (cx, cy, 0), (k, k, k)
    at = lambda pts: [(x - 960.0, 540.0 - y) for x, y in pts]
    flat = lambda name, pts, rgb, z=0.0: mesh_object(ch, name, [(x, y, z) for x, y in at(pts)], [tuple(range(len(pts)))], glow_mat(rgb), holder)
    rect = lambda x0, y0, x1, y1: [(x0, y1), (x1, y1), (x1, y0), (x0, y0)]

    def rounded(x0, y0, x1, y1, rad, n=12):
        out = []
        for ax, ay, a0 in ((x1 - rad, y0 + rad, 0), (x0 + rad, y0 + rad, 90), (x0 + rad, y1 - rad, 180), (x1 - rad, y1 - rad, 270)):
            out += [(ax + rad * math.cos(math.radians(a0 + 90 * i / n)), ay - rad * math.sin(math.radians(a0 + 90 * i / n))) for i in range(n + 1)]
        return out

    def band(name, outer, inner, rgb, closed, z=0.0):
        n = len(outer)
        verts = [(x, y, z) for x, y in at(outer) + at(inner)]
        faces = [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n if closed else n - 1)]
        return mesh_object(ch, name, verts, faces, glow_mat(rgb), holder)

    band('battery', rounded(460, 331.8, 1429.5, 748, 33), rounded(470, 341.8, 1419.5, 738, 23), BONE, True)
    flat('battery tip', rect(1443.5, 484.8, 1460, 595), BONE)
    block = rounded(492.6, 364.4, 843.7, 715.6, 14)
    orange, brass = flat('charge empty', block, ALERT, 1.0), flat('charge full', block, BRASS, 2.0)
    for a0, a1 in ((62.4, 327.4), (-27.7, 57.3)):                # the gauge, in the two pieces of the O
        arc = [math.radians(a0 + (a1 - a0) * i / 90) for i in range(91)]
        band('gauge', [(668 + 114.5 * math.cos(a), 540 - 114.5 * math.sin(a)) for a in arc],
             [(668 + 86 * math.cos(a), 540 - 86 * math.sin(a)) for a in arc], BG, False, 4.0)
    flat('needle', [(672.3, 528.8), (677.6, 547.8), (742.6, 530.2), (737.6, 511.0)], BG, 4.0)
    flat('M', [(913, 425.5), (913, 654.5), (942.8, 654.5), (942.8, 485), (1019.2, 607), (1095.7, 485), (1095.7, 654.5),
               (1125.5, 654.5), (1125.5, 425.5), (1092.5, 425.5), (1019.2, 547.5), (946, 425.5)], BONE)
    flat('E top', rect(1186.5, 425.7, 1337.6, 455.2), BONE)
    flat('E middle', rect(1186.5, 525.3, 1295.3, 554.8), BONE)
    flat('E bottom', rect(1186.5, 624.8, 1337.6, 654.3), BRASS)
    charge(orange, brass)
    return holder


def blinking(ch, obj, until, every=0.8, low=0.12):
    """On and off, a little over once a second: an empty battery asking for attention."""
    pts, t = [], 0.0
    while t < until:
        pts += [(t, 1.0), (t + every * 0.45, 1.0), (t + every * 0.55, low), (t + every * 0.9, low)]
        t += every
    ch.keys(obj, 'color', pts, index=3, mode='LINEAR')


def build_title(ch):
    hud = ch.camera([(0, (-2.15, -2.35, 1.42)), (ch.seconds, (-1.85, -2.15, 1.34))],
                    [(0, (0.28, 0, 0.93)), (ch.seconds, (0.26, 0, 0.94))], lens=42)
    desk(ch)
    sound(ch, 'tone', SPEAKER, CHEST, shell_mat(BRASS, 2.4), spread(-1.2, ch.seconds, 0.6), 0.42, 50)
    shade(ch)
    def empty(orange, brass):
        brass.color[3] = 0.0
        blinking(ch, orange, ch.seconds)
    logo(ch, hud, 4.15, 2.15, 6.1, empty)
    text(ch, T['subtitle'], 7.2, 0.25, 0.40, glow_mat(BONE), hud, align='RIGHT', t_in=0.4)


def build_tone(ch):
    ch.camera([(0, (-1.25, -2.15, 1.40)), (ch.seconds, (-0.80, -2.10, 1.28))],
              [(0, (-0.42, 0, 0.955)), (ch.seconds, (-0.40, 0, 0.955))], lens=50)
    desk(ch)
    sound(ch, 'tone', SPEAKER, CHEST, shell_mat(BRASS, 2.6), spread(0.1, ch.seconds, 0.42), 0.43, 52)
    shade(ch)
    pointer(ch, T['speakers'], (-0.575, -0.155, 0.757), (-0.90, -0.30, 0.80), 0.3)
    pointer(ch, T['mic'], (-0.692, 0.0, 0.972), (-0.80, 0.0, 1.14), 1.2)
    caption(ch, T['tone'], 0.1)


def build_echo(ch):
    hud = ch.camera([(0, (-0.52, -2.05, 1.12)), (ch.seconds, (-0.42, -1.80, 1.04))],
                    [(0, (-0.34, 0, 0.84)), (ch.seconds, (-0.34, 0, 0.84))], lens=50)
    n = int(ch.seconds * 10) + 1
    desk(ch, figure_chest=[(i / 10, 0.10 + 0.5 * breath_at(i / 10)) for i in range(n)])
    sound(ch, 'tone', SPEAKER, CHEST, shell_mat(BRASS, 2.2), spread(-1.4, ch.seconds, 0.5), 0.43, 40)
    strong = lambda t: 0.45 + 0.55 * breath_at(t)
    sound(ch, 'echo', CHEST, MIC, shell_mat(BONE, 2.2), spread(-1.2, ch.seconds, 0.5), 0.50, 34, strength=strong)
    shade(ch, top=-0.4)
    text(ch, T['enlarged'], 7.5, -3.95, 0.24, glow_mat(MUTED), hud, align='RIGHT', t_in=0.4)
    x0, x1, y = -4.6, 5.8, -2.45
    line(ch, 'echo axis', [(x0, y), (x1, y)], 0.015, glow_mat(GUNMETAL), hud)
    pts = [(x0 + (x1 - x0) * i / 299, y + 0.34 * (2 * breath_at(ch.seconds * i / 299) - 1), 0.03) for i in range(300)]
    wave = line(ch, 'echo wave', pts, 0.055, glow_mat(BRASS, 1.5), hud)
    ch.keys(wave.data, 'bevel_factor_end', [(0, 0.0), (ch.seconds, 1.0)], mode='LINEAR')
    text(ch, T['echo_line'], x0 - 0.25, y, 0.36, glow_mat(BONE), hud, align='RIGHT', t_in=0.1)
    caption(ch, T['echo'], 0.1)


def panel(ch, tilt=(0, 0, 0)):
    """A standing board, 16 x 9 units like the screen, that the camera looks at (along +Y)."""
    p = ch.empty('board', ch.root)
    p.rotation_euler = (math.radians(90) + tilt[0], tilt[1], tilt[2])
    return p


def build_signals(ch):
    ch.camera([(0, (-2.6, -22.6, 1.6)), (4, (0.0, -22.6, 0.5)), (ch.seconds, (1.4, -22.2, 0.3))],
              [(0, (0.0, 0, 0.05)), (ch.seconds, (0.1, 0, 0.05))], lens=50)
    p = panel(ch)
    names = ['left_log_amplitude', 'right_log_amplitude', 'left_phase', 'right_phase', 'differential_phase']
    x0, x1, bx = -4.2, 1.4, 1.8
    ys = [2.75 - 1.02 * i for i in range(5)]
    switch = 3.3
    for name, y in zip(T['names'], ys):
        text(ch, name, x0 - 0.3, y, 0.33, glow_mat(MUTED), p, align='RIGHT', t_in=0.0)
        line(ch, 'baseline', [(x0, y), (x1, y)], 0.012, glow_mat(GUNMETAL), p)
    text(ch, T['repeat'], bx, 3.55, 0.30, glow_mat(MUTED), p, align='LEFT', t_in=1.0)
    for key, t0, t1 in (('seated', 0.0, switch), ('empty', switch, None)):
        d = DATA[key]
        lags = d['check']['feature_lags_s']
        mid = d['check']['median_lag_s']
        text(ch, T['person'] if key == 'seated' else T['empty'], x0, 3.62, 0.42, glow_mat(BONE), p, align='LEFT', t_in=t0, t_out=t1)
        for i, (trace, y) in enumerate(zip(names, ys)):
            agrees = abs(lags[i] - mid) <= 0.1 * mid
            vals = d['traces'][trace][::4]
            pts = [(x0 + (x1 - x0) * k / (len(vals) - 1), y + 0.36 * clamp(v, -1.25, 1.25), 0.03) for k, v in enumerate(vals)]
            good = key == 'seated' and agrees
            ln = line(ch, f'{key} {trace}', pts, 0.045, glow_mat(BRASS, 1.5) if good else glow_mat(STEEL, 1.4), p)
            start = t0 + 0.05 * i
            ch.keys(ln.data, 'bevel_factor_end', [(start, 0.0), (start + 1.0, 1.0)], mode='LINEAR')
            ch.fade(ln, t0, t1, rise=0.05)
            show = t0 + 1.1 + 0.08 * i
            w = lags[i] * 0.155
            bar = box(ch, f'{key} repeat time', (1.0, 0.17, 0.06), (bx, y, 0), glow_mat(BRASS, 1.2) if good else glow_mat(STEEL, 1.0), p)
            ch.keys(bar, 'scale', [(show, 0.001), (show + 0.35, w)], index=0)
            ch.keys(bar, 'location', [(show, bx), (show + 0.35, bx + w / 2)], index=0)
            ch.fade(bar, show, t1, rise=0.1)
            text(ch, f'{num(lags[i])} s', bx + w + 0.15, y, 0.30, glow_mat(BONE if good else MUTED), p, align='LEFT',
                 t_in=show + 0.2, t_out=t1)
    # the dial
    cx, cy = 5.85, 0.95
    dial = ch.empty('dial', p)
    dial.location, dial.scale = (cx, cy, 0), (0.85, 0.85, 0.85)
    quad_face = mesh_object(ch, 'dial face', [(1.62 * math.cos(a), 1.62 * math.sin(a), -0.06) for a in
                                              (2 * math.pi * i / 96 for i in range(96))], [tuple(range(96))], glow_mat(FACE), dial)
    ring(ch, 'dial rim', 1.66, 0.035, glow_mat(STEEL), dial)
    for i in range(60):
        a, r1 = math.radians(6 * i), 1.98 if i % 5 == 0 else 1.90
        line(ch, 'tick', [(1.80 * math.cos(a), 1.80 * math.sin(a)), (r1 * math.cos(a), r1 * math.sin(a))], 0.02,
             glow_mat(STEEL if i % 5 == 0 else GUNMETAL), dial, res=0)
    live = ring(ch, 'dial breath', 1.36, 0.06, glow_mat(BRASS, 2.0), dial)
    period = 60.0 / DATA['seated']['rate']
    for axis in (0, 1):
        ch.keys(live, 'scale', [(i / 10, 0.96 + 0.08 * math.sin(2 * math.pi * i / 10 / period)) for i in range(int(switch * 10))], index=axis)
    ch.fade(live, 1.9, switch)
    ring(ch, 'dial idle', 1.36, 0.03, glow_mat(GUNMETAL), dial, loc=(0, 0, -0.03))
    s, e = DATA['seated'], DATA['empty']
    text(ch, num(s['rate']), cx, cy + 0.10, 0.84, glow_mat(BONE), p, t_in=2.0, t_out=switch, z=0.05)
    text(ch, T['agree'].format(s['agreeing']), cx, cy - 0.55, 0.26, glow_mat(BRASS, 1.2), p, t_in=2.1, t_out=switch, z=0.05)
    text(ch, T['unit'], cx, cy - 2.08, 0.31, glow_mat(BONE), p, t_in=2.1, t_out=switch)
    text(ch, T['paced'], cx, cy - 2.52, 0.28, glow_mat(MUTED), p, t_in=2.2, t_out=switch)
    late = switch + 1.2
    text(ch, '- -', cx, cy + 0.10, 0.78, glow_mat(MUTED), p, t_in=late, z=0.05)
    text(ch, T['agree'].format(e['agreeing']), cx, cy - 0.55, 0.26, glow_mat(MUTED), p, t_in=late, z=0.05)
    text(ch, T['none'], cx, cy - 2.08, 0.40, glow_mat(BONE), p, t_in=late)
    text(ch, T['real'], x0, -2.02, 0.28, glow_mat(MUTED), p, align='LEFT', t_in=0.5)
    caption(ch, T['sig_a'], 0.0, switch)
    caption(ch, T['sig_b'], switch)


def eye_mat():
    m = solid_mat('eyeball', BONE, 0.12)
    nt = m.node_tree
    if 'iris' in nt.nodes:
        return m
    new, link = nt.nodes.new, nt.links.new
    geo, sep, noise = new('ShaderNodeTexCoord'), new('ShaderNodeSeparateXYZ'), new('ShaderNodeTexNoise')
    ramp, mixc, ang = new('ShaderNodeValToRGB'), new('ShaderNodeMix'), new('ShaderNodeMath')
    ramp.name, ang.operation = 'iris', 'ARCCOSINE'
    neg = new('ShaderNodeMath')
    neg.operation = 'MULTIPLY'
    neg.inputs[1].default_value = -0.9999
    link(geo.outputs['Object'], sep.inputs[0])
    link(sep.outputs['Y'], neg.inputs[0])
    link(neg.outputs[0], ang.inputs[0])
    half = new('ShaderNodeMath')
    half.operation = 'MULTIPLY'
    half.inputs[1].default_value = 1.0                           # radians from the pupil's centre
    link(ang.outputs[0], half.inputs[0])
    link(half.outputs[0], ramp.inputs['Fac'])
    stops = [(0.0, (6, 5, 4)), (0.20, (6, 5, 4)), (0.215, (236, 190, 104)), (0.33, BRASS), (0.44, (120, 82, 32)),
             (0.475, (40, 28, 14)), (0.50, (214, 206, 188)), (1.0, (206, 196, 178))]
    el = ramp.color_ramp.elements
    while len(el) < len(stops):
        el.new(0.5)
    for e, (pos, rgb) in zip(el, stops):
        e.position, e.color = pos, lin(rgb)
    ramp.color_ramp.elements.update() if hasattr(ramp.color_ramp.elements, 'update') else None
    link(ramp.outputs['Color'], nt.nodes['Principled BSDF'].inputs['Base Color'])
    for n in (noise, mixc):
        nt.nodes.remove(n)
    return m


def build_clockwork_eye(ch):
    """A clockwork eye that blinks exactly as the recorded one did, beside the recorded line."""
    ch.camera([(0, (-1.2, -21.6, 0.9)), (3, (0.0, -21.6, 0.2)), (ch.seconds, (0.7, -21.4, 0.0))],
              [(0, (0.0, 0, 0.35)), (ch.seconds, (0.05, 0, 0.35))], lens=50)
    p = panel(ch)
    ex, ez, R = -4.25, 1.05, 1.75
    hub = ch.empty('eye', ch.root)
    hub.location, hub.scale = (ex, 0, ez), (R, R, R)
    globe = ball(ch, 'eyeball', 1.0, (0, 0, 0), eye_mat(), hub, seg=96)
    skin, brass = solid_mat('eyelid', (96, 88, 74), 0.5), solid_mat('brass', BRASS, 0.28, 1.0)
    # real openness, from a lively stretch of the recorded minute
    e = DATA['eyes']
    t_from, t_len = 20.9, ch.seconds
    inside = [(t - t_from, o) for t, o in zip(e['time_s'], e['openness']) if t_from <= t <= t_from + t_len]
    lids, lid_angle = {}, {}
    for name, sign, opened, closed in (('upper lid', 1, 31, -7), ('lower lid', -1, -27, -8)):
        verts, faces, seg, rows = [], [], 96, 32
        for r in range(rows + 1):                                # half a sphere whose rim runs corner to corner
            for s in range(seg):
                lat, lon = math.pi / 2 * r / rows, 2 * math.pi * s / seg
                verts.append((1.045 * math.cos(lat) * math.cos(lon), 1.045 * math.cos(lat) * math.sin(lon), sign * 1.045 * math.sin(lat)))
        for r in range(rows):
            for s in range(seg):
                a, b = r * seg + s, r * seg + (s + 1) % seg
                faces.append((a, b, b + seg, a + seg) if sign > 0 else (a + seg, b + seg, b, a))
        lid = mesh_object(ch, name, verts, faces, skin, hub, smooth=True)
        rim = line(ch, f'{name} edge', [(1.05 * math.cos(a), -1.05 * math.sin(a), 0) for a in (math.pi * i / 60 for i in range(61))],
                   0.035, brass, lid)
        # rotating about X: at angle a the front of the rim sits a degrees above (or below) the middle
        angle = lid_angle[name] = lambda o, opened=opened, closed=closed: -math.radians(closed + (opened - closed) * clamp(o))
        # the lids are keyed on every recorded picture
        ch.keys(lid, 'rotation_euler', [(t, angle(o)) for t, o in inside], index=0, mode='LINEAR')
        lids[name] = lid
    ring_holder = ch.empty('eye mount', hub)
    ring_holder.rotation_euler = (math.radians(90), 0, 0)
    ring(ch, 'mount', 1.16, 0.10, brass, ring_holder)
    for i in range(60):
        a = math.radians(6 * i)
        r1 = 1.40 if i % 5 == 0 else 1.35
        line(ch, 'mount tick', [(1.28 * math.cos(a), 1.28 * math.sin(a)), (r1 * math.cos(a), r1 * math.sin(a))], 0.012,
             glow_mat(STEEL if i % 5 == 0 else GUNMETAL), ring_holder, res=0)
    # the six points the software follows
    dot = glow_mat(ALERT, 1.6)
    marks = {}
    for lid in ('upper lid', 'lower lid'):
        for az in (-32, 32):
            a = math.radians(az)
            marks[lid, az] = ball(ch, 'point', 0.045, (1.09 * math.sin(a), -1.09 * math.cos(a), 0), dot, lids[lid], seg=16)
            ch.fade(marks[lid, az], 0.2)
    for s in (-1, 1):
        ch.fade(ball(ch, 'corner point', 0.045, (1.02 * s, -0.36, 0.0), dot, hub, seg=16), 0.2)
    reach = 1.09 * math.cos(math.radians(32))                    # the measured opening, between upper and lower point
    height = lambda lid, o: reach * math.sin(-lid_angle[lid](o))
    for az in (-32, 32):
        bar = line(ch, 'opening', [(0, 0, 0), (0, 0, 1)], 0.016, dot, hub)
        bar.location = (1.09 * math.sin(math.radians(az)), -1.10, 0)
        ch.keys(bar, 'location', [(t, height('lower lid', o)) for t, o in inside], index=2, mode='LINEAR')
        ch.keys(bar, 'scale', [(t, max(0.001, height('upper lid', o) - height('lower lid', o))) for t, o in inside],
                index=2, mode='LINEAR')
        ch.fade(bar, 0.4)
    light(ch, 'key', 'AREA', 1500, (-8.5, -8, 6.5), (ex, 0, ez), (255, 226, 186), 3.0)
    light(ch, 'rim', 'AREA', 900, (1.0, 2.5, 6.0), (ex, 0, ez), (255, 180, 100), 2.0)
    light(ch, 'fill', 'AREA', 700, (-3, -12, -4), (ex, 0, ez), (190, 205, 225), 5.0)
    # the recorded line, drawn while the eye blinks
    x0, x1, base, high = -0.4, 7.2, 0.95, 1.75
    text(ch, T['open_eye'], x0, base + high + 0.70, 0.38, glow_mat(BONE), p, align='LEFT', t_in=0.0)
    text(ch, T['real'], x1, base + high + 0.70, 0.28, glow_mat(MUTED), p, align='RIGHT', t_in=0.0)
    line(ch, 'trace axis', [(x0, base), (x1, base)], 0.014, glow_mat(GUNMETAL), p)
    pts = [(x0 + (x1 - x0) * t / t_len, base + high * clamp(o, 0.0, 1.12), 0.03) for t, o in inside]
    trace = line(ch, 'eye trace', pts, 0.04, glow_mat(BRASS, 1.5), p)
    total = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))   # the line is drawn by length, so key it by length
    run, keys = 0.0, [(0.0, 0.0)]
    for k in range(1, len(pts)):
        run += math.dist(pts[k - 1], pts[k])
        keys.append((inside[k][0], run / total))
    ch.keys(trace.data, 'bevel_factor_end', keys, mode='LINEAR')
    text(ch, f"{e['mean_blink_ms']:.0f} ms", x0, -0.45, 1.0, glow_mat(BONE), p, align='LEFT', t_in=2.0)
    text(ch, T['blink'], x0 + 3.5, -0.50, 0.36, glow_mat(MUTED), p, align='LEFT', t_in=2.2)
    caption(ch, T['eye'], 0.1)


def energy_at(h):
    """The published day curve, from the project's own tools/energy_curve.py."""
    tools = str(HERE.parent / 'tools')
    if tools not in sys.path:
        sys.path.insert(0, tools)
    import energy_curve
    return energy_curve.published(h)


def build_plan(ch):
    """The dashboard's demo day (dashboard/planner.py), replanned at 14:05 exactly as that code does it."""
    ch.camera([(0, (-5.2, -21.0, 3.0)), (3.5, (-2.6, -21.2, 1.4)), (ch.seconds, (3.0, -21.2, 0.8))],
              [(0, (-0.4, 0, -0.1)), (ch.seconds, (0.0, 0, -0.1))], lens=50)
    p = panel(ch)
    y_of = lambda h: 2.80 - (h - 9.0) * 0.60
    cols = {'today': (-4.3, -0.7), 'tomorrow': (0.45, 4.05)}
    line_h = [9, 11, 13, 15, 17]
    for key, (a, b) in cols.items():
        box(ch, f'{key} column', (b - a + 0.2, 5.35, 0.08), ((a + b) / 2, 0.27, -0.16), solid_mat('column', (26, 24, 20), 0.6), p, 0.03)
        text(ch, T[key], (a + b) / 2, 3.30, 0.38, glow_mat(BONE if key == 'today' else MUTED), p, spacing=1.1)
        for h in line_h:
            line(ch, 'hour line', [(a, y_of(h), -0.10), (b, y_of(h), -0.10)], 0.01, glow_mat(GUNMETAL), p, res=0)
    for h in line_h:
        text(ch, f'{h:02d}:00', -4.6, y_of(h), 0.25, glow_mat(MUTED), p, align='RIGHT')
    # the energy curve, running down beside the day
    ex = lambda h: -7.4 + (energy_at(h) - 40) / 45 * 1.9
    pts = [(ex(h), y_of(h), 0.0) for h in (9 + 8.5 * i / 120 for i in range(121))]
    curve = line(ch, 'energy curve', pts, 0.05, glow_mat(BRASS, 1.4), p)
    ch.keys(curve.data, 'bevel_factor_end', [(0.0, 0.0), (0.7, 1.0)])
    text(ch, T['energy'], -6.45, 3.30, 0.34, glow_mat(MUTED), p)
    now_h, tired_t = 14 + 5 / 60, 0.3
    spot = ball(ch, 'now', 0.11, (ex(now_h), y_of(now_h), 0.05), glow_mat(ALERT, 2.0), p, seg=20)
    ch.fade(spot, tired_t - 0.3, rise=0.2)
    text(ch, T['tired'], ex(now_h) - 0.22, y_of(now_h), 0.36, glow_mat(ALERT, 1.2), p, align='RIGHT', t_in=tired_t)
    now = line(ch, 'now line', [(ex(now_h) + 0.15, y_of(now_h), 0.22), (cols['today'][1], y_of(now_h), 0.22)], 0.022, glow_mat(ALERT, 1.5), p)
    ch.keys(now.data, 'bevel_factor_end', [(tired_t, 0.0), (tired_t + 0.6, 1.0)])

    looks = {'meeting': ((84, 79, 69), BONE), 'deep': (BRASS, BG), 'light': ((150, 142, 122), BG), 'break': (BONE, BG)}

    def block(title, col, start, end, kind, path=(), t_in=None, resize=None):
        """path: [(t0, t1, column, start)] moves. resize: (t, new_end) shortens it in place."""
        a, b = cols[col]
        h = (end - start) * 0.60 - 0.05
        holder = ch.empty(f'task {title}', p)
        holder.location = ((a + b) / 2, y_of((start + end) / 2), 0.02)
        rgb, ink = looks[kind]
        body = box(ch, f'block {title}', (b - a - 0.1, h, 0.16), (0, 0, 0), solid_mat(f'block {kind}', rgb, 0.45, glow=(rgb, 0.25)), holder, 0.035)
        # whatever the block's length, its title sits at the top of it
        if kind == 'break':                                      # too thin to write on: the name goes beside it
            text(ch, T['tasks'][title], (b - a) / 2 + 0.06, 0, 0.30, glow_mat(BONE), holder, align='LEFT')
        label = text(ch, '' if kind == 'break' else T['tasks'][title], -(b - a) / 2 + 0.2, 0, min(0.33, h * 0.92), glow_mat(ink), holder, align='LEFT', z=0.10)
        label.location[1] = h / 2 - min(h / 2, 0.26)
        if t_in is not None:
            for axis in range(3):
                ch.keys(holder, 'scale', [(t_in, 0.001), (t_in + 0.45, 1.0)], index=axis)
        x, y = holder.location[0], holder.location[1]
        for t0, t1, c2, s2 in path:
            x2, y2 = sum(cols[c2]) / 2, y_of(s2 + (end - start) / 2)
            ch.keys(holder, 'location', [(t0, x), (t1, x2)], index=0)
            ch.keys(holder, 'location', [(t0, y), (t1, y2)], index=1)
            ch.keys(holder, 'location', [(t0, 0.02), ((t0 + t1) / 2, 1.1 if c2 != col else 0.5), (t1, 0.02)], index=2)
            x, y = x2, y2
        return holder

    t_break, t_mail, t_deep = 1.0, 1.5, 4.3
    block('team', 'today', 9, 10, 'meeting')
    block('client', 'today', 11, 12, 'meeting')
    block('call', 'today', 16, 16.5, 'meeting')
    m = 1 / 60
    block('proposal', 'today', 13.5, now_h, 'deep')                                   # the part already done
    block('proposal', 'today', now_h, 15, 'deep', [(t_deep, t_deep + 1.3, 'tomorrow', 9)])
    block('figures', 'today', 15, 16, 'deep', [(t_deep + 0.5, t_deep + 1.8, 'tomorrow', 9 + 55 * m)])
    # break and mail slide in front of the deep work, which then leaves
    pause = block('break', 'today', now_h, now_h + 0.25, 'break', t_in=t_break)
    ch.keys(pause, 'location', [(t_break, 0.24), (t_deep + 0.4, 0.24), (t_deep + 1.2, 0.02)], index=2)
    mail = block('mail', 'today', 16.5, 17, 'light')
    y_to = y_of(now_h + 0.25 + 0.25)
    ch.keys(mail, 'location', [(t_mail, mail.location[1]), (t_mail + 1.0, y_to)], index=1)
    ch.keys(mail, 'location', [(0, 0.02), (t_mail, 0.02), (t_mail + 0.5, 0.5), (t_mail + 1.0, 0.24), (t_deep + 0.4, 0.24), (t_deep + 1.2, 0.02)], index=2)
    text(ch, T['example'], cols['today'][0], -2.66, 0.28, glow_mat(BONE), p, align='LEFT')
    # Coere: what it remembers reaches tomorrow's column
    c0, cx, cy = 0.2, 6.1, 1.15
    core = ch.empty('Coere', p)
    core.location = (cx, cy, 0.2)
    bm = bmesh.new()
    bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.82)
    cage = bm_object(ch, 'memory net', bm, glow_mat(BRASS, 1.3), core)
    w = cage.modifiers.new('wires', 'WIREFRAME')
    w.thickness = 0.022
    nodes = bmesh.new()
    for v in cage.data.vertices:
        bmesh.ops.create_icosphere(nodes, subdivisions=1, radius=0.045, matrix=Matrix.Translation(v.co))
    beads = bm_object(ch, 'memories', nodes, glow_mat(BONE, 1.4), cage)
    heart = ball(ch, 'core', 0.28, (0, 0, 0), glow_mat(BRASS, 1.35), core)
    ch.keys(cage, 'rotation_euler', [(0, 0.0), (ch.seconds, 2.2)], index=1, mode='LINEAR')
    ch.keys(cage, 'rotation_euler', [(0, 0.2), (ch.seconds, 0.6)], index=0, mode='LINEAR')
    for axis in range(3):
        ch.keys(core, 'scale', [(c0, 0.001), (c0 + 0.7, 1.0)], index=axis)
    text(ch, 'COERE', cx, cy + 1.42, 0.50, glow_mat(BONE), p, t_in=c0 + 0.3, spacing=1.12)
    text(ch, T['remembers'], cx, cy - 1.22, 0.30, glow_mat(MUTED), p, t_in=c0 + 0.6)
    for i, body in enumerate(T['mem']):
        text(ch, body, cx, cy - 1.70 - 0.48 * i, 0.34, glow_mat(BRASS, 1.2), p, t_in=c0 + 0.8 + 0.3 * i)
    a, b = cols['tomorrow']
    zone = quad(ch, 'peak zone', a - 0.04, y_of(11), b + 0.04, y_of(9), glow_mat(BRASS, 0.5), p, z=-0.07)
    ch.fade(zone, c0 + 1.5, peak=0.55)
    peak = text(ch, T['peak'], (a + b) / 2, y_of(11) - 0.30, 0.34, glow_mat(BRASS, 1.2), p, t_in=c0 + 1.6)
    for i in range(10):                                           # memories travelling to the plan
        t = c0 + 0.9 + 0.8 * i
        bead = ball(ch, 'memory on its way', 0.06, (cx - 0.8, cy, 0.2), glow_mat(BRASS, 2.4), p, seg=16)
        ch.keys(bead, 'location', [(t, cx - 0.75), (t + 0.8, b + 0.1)], index=0)
        ch.keys(bead, 'location', [(t, cy), (t + 0.8, y_of(10))], index=1)
        ch.keys(bead, 'color', [(t - 0.02, 0.0), (t + 0.1, 1.0), (t + 0.65, 1.0), (t + 0.8, 0.0)], index=3)
    light(ch, 'key', 'AREA', 2200, (-7, -11, 8), (0, 0, 0), (255, 232, 200), 5.0)
    light(ch, 'fill', 'AREA', 700, (8, -10, -2), (0, 0, 0), (240, 232, 220), 6.0)
    caption(ch, T['plan_b'], 0.0)


def build_outro(ch):
    ch.camera([(0, (0, -22.5, 0)), (ch.seconds, (0, -21.2, 0))], [(0, (0, 0, 0)), (ch.seconds, (0, 0, 0))], lens=50)
    p = panel(ch)
    for i in range(120):
        a = math.radians(3 * i)
        r1 = 4.55 if i % 10 == 0 else 4.45
        line(ch, 'tick', [(4.3 * math.cos(a), 4.3 * math.sin(a), -1.5), (r1 * math.cos(a), r1 * math.sin(a), -1.5)], 0.018,
             glow_mat(GUNMETAL), p, res=0)
    live = ring(ch, 'breath', 4.0, 0.05, glow_mat(BRASS_DIM, 1.5), p, loc=(0, 0, -1.5))
    for axis in (0, 1):
        ch.keys(live, 'scale', [(i / 10, 0.94 + 0.07 * breath_at(i / 10)) for i in range(int(ch.seconds * 10) + 1)], index=axis)
    def recovers(orange, brass):                                 # still empty from the start of the film, then charged
        blinking(ch, orange, 0.7)
        ch.keys(orange, 'color', [(0.85, 1.0), (2.0, 1.0)], index=3, mode='LINEAR')
        ch.keys(brass, 'color', [(0.0, 0.0), (0.95, 0.0), (1.6, 1.0)], index=3)
    logo(ch, p, 0, 0.95, 5.0, recovers)
    text(ch, T['tagline'], 0, -1.05, 0.48, glow_mat(BONE), p, t_in=0.7)
    text(ch, T['promise'], 0, -1.85, 0.30, glow_mat(MUTED), p, t_in=1.0)


BUILDERS = {'live_open': build_live_open, 'live_breath': build_live_breath, 'usecase': build_usecase, 'red_bull': build_red_bull, 'exercise': build_exercise,
            'live_day': build_live_day, 'title': build_title, 'tone': build_tone, 'echo': build_echo, 'signals': build_signals,
            'eyes': build_eyes, 'plan': build_plan, 'outro': build_outro}


# ----------------------------------------------------------------------------------- the film ------
def fresh_scene():
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.curves, bpy.data.materials, bpy.data.cameras, bpy.data.lights,
                 bpy.data.collections, bpy.data.actions):
        for item in list(coll):
            coll.remove(item)
    s = bpy.context.scene
    s.timeline_markers.clear()
    s.render.fps, s.render.resolution_x, s.render.resolution_y, s.render.resolution_percentage = FPS, WIDTH, HEIGHT, 100
    try:
        s.render.engine = 'BLENDER_EEVEE'
    except TypeError:
        s.render.engine = 'BLENDER_EEVEE_NEXT'                    # its name in Blender 4.2 to 4.5
    s.eevee.taa_render_samples = 32
    if hasattr(s.render, 'compositor_device'):
        s.render.compositor_device = 'GPU'
    s.view_settings.view_transform = 'Standard'                  # colours on screen are the app's own
    world = s.world or bpy.data.worlds.new('world')
    s.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes.get('Background') or world.node_tree.nodes.new('ShaderNodeBackground')
    bg.inputs['Color'].default_value, bg.inputs['Strength'].default_value = lin(BG), 1.0
    return s


def add_bloom(s):
    """A soft halo round anything brighter than white, so sound and signals look lit."""
    if hasattr(s, 'compositing_node_group'):                      # Blender 5
        tree = bpy.data.node_groups.new('halo', 'CompositorNodeTree')
        s.compositing_node_group = tree
        tree.interface.new_socket('Image', in_out='OUTPUT', socket_type='NodeSocketColor')
        out = tree.nodes.new('NodeGroupOutput')
    else:
        s.use_nodes = True
        tree = s.node_tree
        tree.nodes.clear()
        out = tree.nodes.new('CompositorNodeComposite')
    layers, glare = tree.nodes.new('CompositorNodeRLayers'), tree.nodes.new('CompositorNodeGlare')
    if 'Type' in glare.inputs:
        glare.inputs['Type'].default_value = 'Bloom'
        for k, v in (('Threshold', 0.9), ('Strength', 0.35), ('Size', 0.45)):
            glare.inputs[k].default_value = v
    else:
        glare.glare_type = 'BLOOM'
        glare.threshold, glare.size, glare.mix = 0.9, 6, -0.6
    tree.links.new(layers.outputs['Image'], glare.inputs['Image'])
    tree.links.new(glare.outputs['Image'], out.inputs[0])


def build(lang):
    global LANG, T, DATA, FIGURE, FONT
    LANG, T, FIGURE, FONT = lang, TEXT[lang], None, None
    MATS.clear()
    DATA = json.loads((HERE / 'explainer_data.json').read_text(encoding='utf-8'))
    s = fresh_scene()
    chapters, at = [], 0.0
    for i, (name, seconds) in enumerate(CHAPTERS):
        ch = Chapter(name, i, at, seconds)
        BUILDERS[name](ch)
        chapters.append(ch)
        at += seconds
    s.frame_start, s.frame_end = 1, round(at * FPS)
    s.camera = chapters[0].cam
    add_bloom(s)
    s.frame_set(1)
    print(f'built {len(chapters)} chapters, {at:.0f} s, {s.frame_end} frames, {len(bpy.data.objects)} objects')
    return s, chapters


def main():
    args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    opt = lambda name, default=None: args[args.index(name) + 1] if name in args else default
    s, chapters = build(opt('--lang', LANG))
    wanted = opt('--only')
    chosen = [c for c in chapters if not wanted or c.name in wanted.split(',')]
    if opt('--save'):
        path = Path(opt('--save')).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True)
        print('saved', path)
    if opt('--stills'):
        folder = Path(opt('--stills')).resolve()
        folder.mkdir(parents=True, exist_ok=True)
        s.render.resolution_percentage = 50
        for c in chosen:
            moments = [float(v) / c.seconds for v in opt('--at').split(',')] if opt('--at') else (0.3, 0.95) if c.seconds < 8 else (0.2, 0.45, 0.7, 0.95)
            for share in moments:
                s.frame_set(int(c.f0 + (c.f1 - c.f0) * share))
                s.render.filepath = str(folder / f'{c.index + 1}-{c.name}-{round(share * 100):02d}.png')
                bpy.ops.render.render(write_still=True)
        s.render.resolution_percentage = 100
        print('stills in', folder)
    if opt('--render'):
        path = Path(opt('--render')).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        if '--draft' in args:
            s.render.resolution_percentage, s.eevee.taa_render_samples = 50, 8
        if wanted:
            s.frame_start, s.frame_end = chosen[0].f0, chosen[-1].f1 - 1
        out = s.render.image_settings
        if hasattr(out, 'media_type'):
            out.media_type = 'VIDEO'
        out.file_format = 'FFMPEG'
        ff = s.render.ffmpeg
        ff.format, ff.codec, ff.constant_rate_factor, ff.audio_codec = 'MPEG4', 'H264', 'HIGH', 'NONE'
        s.render.use_file_extension = False
        s.render.filepath = str(path)
        bpy.ops.render.render(animation=True)
        print('rendered', path)


if __name__ == '__main__':
    main()
