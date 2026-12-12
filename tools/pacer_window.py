"""The look of the guided breathing session: an instrument dial, drawn flat.

Dieselpunk in spirit (gauge face, brass on oil-black, DIN lettering, deco rules),
modern in execution (flat colour, thin lines, empty space, no textures or rivets).

The static plate is rendered once with smooth edges. Only a few light shapes move,
so the animation cannot disturb the audio that runs at the same time.
"""
import math
import time
import numpy as np

BG, FACE = (14, 13, 11), (20, 18, 15)
GUNMETAL, STEEL = (60, 56, 48), (104, 97, 84)
BRASS, BRASS_DIM, EMBER = (218, 166, 78), (150, 112, 52), (30, 24, 15)
BONE, MUTED = '#e9e1cd', '#857e6d'
HEAD_FONT, LIGHT_FONT = 'Bahnschrift SemiBold Condensed', 'Bahnschrift Light Condensed'

DIAL_CY, R_BEZEL, R_TRACK = 0.525, 0.282, 0.346
R_MIN, R_MAX = 0.085, 0.252


def hex_colour(rgb):
    return '#%02x%02x%02x' % tuple(int(round(v)) for v in rgb)


def spaced(text):
    """Wide letter-spacing, the way engraved instrument plates are set."""
    return '   '.join(' '.join(word) for word in text.split(' '))


def render_plate(side, inhale_fraction):
    """Static artwork as two images: without and with the breathe-in arc on the track."""
    unit = max(1.0, side / 640)
    yy, xx = np.mgrid[0:side, 0:side].astype(np.float32) + 0.5
    cx, cy = side / 2, side * DIAL_CY
    radius = np.hypot(xx - cx, yy - cy)
    theta = np.arctan2(xx - cx, -(yy - cy)) % (2 * np.pi)   # 0 at the top, clockwise
    image = np.empty((side, side, 3), dtype=np.float32)
    image[:] = BG
    image *= (1 - 0.30 * np.clip(np.hypot(xx - side / 2, yy - side / 2) / (0.75 * side), 0, 1) ** 2)[..., None]

    def edge(distance):
        return np.clip(0.5 - distance, 0, 1)

    def paint(target, mask, colour, opacity=1.0):
        target += (np.array(colour, dtype=np.float32) - target) * (mask * opacity)[..., None]

    def ring(r, width):
        return edge(np.abs(radius - r) - width / 2)

    def ticks(count, inner, outer, width):
        step = 2 * np.pi / count
        off = np.abs((theta + step / 2) % step - step / 2)
        return edge(off * radius - width / 2) * edge(inner - radius) * edge(radius - outer)

    def box(x0, x1, y0, y1):
        return edge(x0 - xx) * edge(xx - x1) * edge(y0 - yy) * edge(yy - y1)

    s = side
    paint(image, edge(radius - R_BEZEL * s), FACE)
    for limit in (R_MIN, R_MAX):                               # travel limits of the diaphragm
        dashes = ((theta * limit * s / (5 * unit)) % 2 < 1).astype(np.float32)
        paint(image, ring(limit * s, unit) * dashes, GUNMETAL)
    paint(image, ring(R_BEZEL * s, 1.6 * unit), STEEL)
    paint(image, ticks(60, (R_BEZEL + 0.012) * s, (R_BEZEL + 0.026) * s, 1.2 * unit), GUNMETAL)
    paint(image, ticks(12, (R_BEZEL + 0.012) * s, (R_BEZEL + 0.038) * s, 1.8 * unit), STEEL)
    paint(image, ring(R_TRACK * s, unit), GUNMETAL)
    paint(image, ticks(1, (R_TRACK - 0.014) * s, (R_TRACK + 0.014) * s, 2.2 * unit), BRASS)   # cycle start
    paint(image, box(0.468 * s, 0.532 * s, 0.1215 * s - unit, 0.1215 * s + unit), BRASS)       # headline rule
    paint(image, box(0.10 * s, 0.90 * s, 0.893 * s - unit / 2, 0.893 * s + unit / 2), GUNMETAL)
    for x in (0.3667, 0.6333):
        paint(image, box(x * s - unit / 2, x * s + unit / 2, 0.913 * s, 0.962 * s), GUNMETAL)
    inset, arm = 0.028 * s, 0.034 * s
    for sx in (0, 1):
        for sy in (0, 1):
            x0 = inset if sx == 0 else s - inset - arm
            y0 = inset if sy == 0 else s - inset - arm
            xe = inset if sx == 0 else s - inset
            ye = inset if sy == 0 else s - inset
            paint(image, box(x0, x0 + arm, ye - unit / 2, ye + unit / 2), STEEL)
            paint(image, box(xe - unit / 2, xe + unit / 2, y0, y0 + arm), STEEL)

    with_arc = image.copy()
    sweep = inhale_fraction * 2 * np.pi
    inside = np.clip((sweep - theta) * radius + 0.5, 0, 1) * np.clip(theta * radius + 0.5, 0, 1)
    paint(with_arc, ring(R_TRACK * s, 2.6 * unit) * inside, BRASS, 0.9)
    paint(with_arc, ticks(1, (R_TRACK - 0.014) * s, (R_TRACK + 0.014) * s, 2.2 * unit), BRASS)

    def ppm(array):
        return b'P6\n%d %d\n255\n' % (side, side) + np.clip(array, 0, 255).astype(np.uint8).tobytes()

    return ppm(image), ppm(with_arc)


class PacerWindow:
    """Build first (takes a second), then call run() once the audio has started."""

    def __init__(self, state_at, inhale_fraction, blocks, total):
        import ctypes
        import tkinter as tk
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)      # sharp on high-density screens
        except Exception:
            pass
        self.state_at, self.blocks, self.total = state_at, blocks, total
        self.completed = True
        self.answer = None
        root = self.root = tk.Tk()
        side = int(min(root.winfo_screenheight() * 0.80, root.winfo_screenwidth() * 0.80))
        side -= side % 2
        self.side = s = side
        root.title('Breathing sequence')
        root.configure(bg=hex_colour(BG))
        root.geometry(f'{s}x{s}+{(root.winfo_screenwidth() - s) // 2}+{max(0, (root.winfo_screenheight() - s) // 2 - 30)}')
        root.resizable(False, False)
        canvas = self.canvas = tk.Canvas(root, width=s, height=s, bg=hex_colour(BG), highlightthickness=0)
        canvas.pack()
        plain, with_arc = render_plate(s, inhale_fraction)
        self.plates = [tk.PhotoImage(data=plain, format='ppm'), tk.PhotoImage(data=with_arc, format='ppm')]
        self.plate = canvas.create_image(0, 0, anchor='nw', image=self.plates[0])
        self.plate_shown = 0
        self.cx, self.cy = s / 2, s * DIAL_CY
        self.unit = max(1.0, s / 640)
        self.halo = canvas.create_oval(0, 0, 0, 0, outline=hex_colour(BRASS_DIM), width=max(1, round(self.unit)))
        self.disc = canvas.create_oval(0, 0, 0, 0, fill=hex_colour(EMBER), outline=hex_colour(BRASS),
                                       width=max(3, round(3.2 * self.unit)))
        self.core = canvas.create_oval(0, 0, 0, 0, outline=hex_colour(BRASS_DIM), width=max(1, round(self.unit)))
        hub = 0.0065 * s
        canvas.create_oval(self.cx - hub, self.cy - hub, self.cx + hub, self.cy + hub, fill=hex_colour(BRASS), outline='')
        self.marker = canvas.create_oval(0, 0, 0, 0, fill=hex_colour(BRASS), outline=hex_colour(BG),
                                         width=max(2, round(2 * self.unit)), state='hidden')

        def text(x, y, size, font=LIGHT_FONT, fill=MUTED, anchor='center', content=''):
            return canvas.create_text(x * s, y * s, text=content, fill=fill, anchor=anchor,
                                      font=(font, -max(8, round(size * s))))

        text(0.045, 0.047, 0.0165, anchor='w', content=spaced('BREATHING SEQUENCE'))
        text(0.955, 0.047, 0.0165, anchor='e', content=spaced('ESC  STOP'))
        self.headline = text(0.5, 0.079, 0.046, font=HEAD_FONT, fill=BONE)
        self.small = text(0.5, 0.150, 0.0185)
        self.values = {}
        for x, label in ((0.2333, 'PACE'), (0.5, 'STAGE'), (0.7667, 'REMAINING')):
            text(x, 0.920, 0.0155, content=spaced(label))
            self.values[label] = text(x, 0.951, 0.030, font=HEAD_FONT, fill=BONE)
        self.shown = {}
        root.bind('<Escape>', self.stop)
        root.protocol('WM_DELETE_WINDOW', self.stop)
        root.update()
        try:                                                    # dark title bar to match the plate
            handle = ctypes.windll.user32.GetParent(root.winfo_id())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(handle, 20, ctypes.byref(ctypes.c_int(1)), 4)
        except Exception:
            pass
        root.lift()
        root.focus_force()

    def stop(self, _event=None):
        self.completed = False
        if self.answer is not None:
            self.answer.set(-1)
        self.root.destroy()

    def ask_rating(self, scale):
        """Show a numbered scale and wait for a key 1-9. Returns the number, or None if stopped."""
        import tkinter as tk
        s, canvas = self.side, self.canvas

        def text(y, size, content, font=LIGHT_FONT, fill=MUTED, x=0.5, anchor='center'):
            return canvas.create_text(x * s, y * s, text=content, fill=fill, anchor=anchor,
                                      font=(font, -max(8, round(size * s))))

        items = [canvas.create_rectangle(0.06 * s, 0.168 * s, 0.94 * s, 0.875 * s, fill=hex_colour(BG), outline='')]
        self.put(self.headline, spaced('HOW DO YOU FEEL NOW'))
        self.put(self.small, spaced('PRESS A NUMBER KEY'))
        for row, (number, words) in enumerate(scale.items()):
            y = 0.255 + row * 0.066
            items.append(text(y, 0.040, str(number), font=HEAD_FONT, fill=hex_colour(BRASS), x=0.27))
            items.append(text(y, 0.026, words.upper(), fill=BONE, x=0.33, anchor='w'))
        self.answer = tk.IntVar(self.root, value=0)

        def pick(event):
            if event.char and event.char in '123456789':
                self.answer.set(int(event.char))

        binding = self.root.bind('<Key>', pick)
        try:
            self.root.wait_variable(self.answer)
            chosen = self.answer.get()
            self.root.unbind('<Key>', binding)
            canvas.delete(*items)
        except tk.TclError:                                     # window closed while waiting
            chosen = -1
        self.answer = None
        return chosen if chosen > 0 else None

    def put(self, item, content):
        if self.shown.get(item) != content:
            self.shown[item] = content
            self.canvas.itemconfigure(item, text=content)

    def circle(self, item, r):
        self.canvas.coords(item, self.cx - r, self.cy - r, self.cx + r, self.cy + r)

    def draw(self, t):
        s, canvas = self.side, self.canvas
        state = self.state_at(t, self.blocks)
        r = (R_MIN + (R_MAX - R_MIN) * state['size']) * s
        self.circle(self.disc, r)
        self.circle(self.core, r * 0.62)
        self.circle(self.halo, r + 0.016 * s)
        paced = state['phase'] is not None
        colour = BRASS if (state['inhale'] or not paced) else BRASS_DIM
        if self.shown.get('ring') != colour:
            self.shown['ring'] = colour
            canvas.itemconfigure(self.disc, outline=hex_colour(colour))
        if self.plate_shown != int(paced):
            self.plate_shown = int(paced)
            canvas.itemconfigure(self.plate, image=self.plates[self.plate_shown])
            canvas.itemconfigure(self.marker, state='normal' if paced else 'hidden')
        if paced:
            angle, dot = 2 * math.pi * state['phase'], 0.0105 * s
            x, y = self.cx + R_TRACK * s * math.sin(angle), self.cy - R_TRACK * s * math.cos(angle)
            canvas.coords(self.marker, x - dot, y - dot, x + dot, y + dot)
        self.put(self.headline, spaced(state['headline']))
        self.put(self.small, spaced(state['small']))
        pace = state['pace']
        self.put(self.values['PACE'], spaced('FREE') if state['stage'] is not None and pace is None
                 else '—' if pace is None else f'{pace:g}  /  MIN')
        self.put(self.values['STAGE'], '—' if state['stage'] is None
                 else f"{state['stage'] + 1}  /  {len(self.blocks)}")
        remaining = max(0, math.ceil(self.total - t))
        self.put(self.values['REMAINING'], f'{remaining // 60} : {remaining % 60:02d}')

    def run(self, t0, speed=1.0, freeze=None):
        """Animate until the session ends. Returns False if the person stopped it."""
        def frame():
            elapsed = time.perf_counter() - t0
            t = freeze if freeze is not None else elapsed * speed
            if (freeze is not None and elapsed >= 6) or (freeze is None and t >= self.total):
                self.root.destroy()
                return
            self.draw(t)
            self.root.after(16, frame)

        self.root.after(0, frame)
        self.root.mainloop()
        return self.completed
