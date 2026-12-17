"""One image: a tiny, earnest kitchen robot proudly holding a
hilariously lopsided sourdough loaf.

Pure standard library: a small supersampling rasteriser (span fills,
ellipses, polygons, capsules) plus a hand-rolled PNG encoder, so the
entry runs anywhere python3 does.  The scene is drawn at twice the
final size and box-downsampled, which gives soft anti-aliased edges
without any imaging library.

Composition notes (one clear comic idea, readable at a glance):
  * the loaf is the biggest, brightest shape and it is *wrong* --
    one side has ballooned up, the other droops like a tired sock;
  * the robot is tiny next to it, dusted in flour, beaming with
    pride, chef hat knocked sideways by the effort;
  * a warm arched glow behind them keeps the silhouette clean.
"""

import math
import struct
import sys
import zlib
from pathlib import Path

SIZE = 1024          # final image is SIZE x SIZE
SS = 2               # supersampling factor while drawing
W = SIZE * SS
H = SIZE * SS

# ---------------------------------------------------------------- palette
OUTLINE = (74, 44, 36)        # warm cocoa, used for every silhouette edge
WALL_TOP = (255, 233, 199)
WALL_BOT = (255, 205, 154)
ARCH = (255, 247, 228)
ARCH_EDGE = (243, 197, 141)
COUNTER_TOP = (222, 152, 92)
COUNTER_FRONT = (178, 105, 58)
COUNTER_LINE = (146, 79, 42)
METAL = (244, 248, 248)
METAL_SHADE = (196, 214, 219)
METAL_DARK = (122, 148, 156)
TEAL = (38, 157, 143)
TEAL_DARK = (27, 120, 110)
CORAL = (228, 87, 46)
CREAM = (255, 251, 240)
CHEEK = (255, 171, 150)
EYE_DARK = (43, 32, 40)
CRUST = (217, 138, 61)
CRUST_DARK = (176, 92, 32)
CRUST_LIGHT = (244, 178, 92)
SCORE = (255, 227, 179)
TRAY = (168, 182, 188)
TRAY_DARK = (110, 128, 136)
STEAM = (255, 255, 255)
SPARK = (255, 196, 64)
FLOUR = (255, 255, 255)


def mix(a, b, t):
    """Blend colour a toward colour b by t in [0, 1]."""
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    """A tiny RGB rasteriser.  All coordinates are in final-image
    pixels; the SS factor is applied internally."""

    def __init__(self):
        self.px = bytearray(W * H * 3)

    # -- low level ----------------------------------------------------
    def _span(self, y, x0, x1, colour):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        if x1 < x0:
            return
        start = (y * W + x0) * 3
        self.px[start:start + (x1 - x0 + 1) * 3] = bytes(colour) * (x1 - x0 + 1)

    def _blend_span(self, y, x0, x1, colour, alpha):
        if y < 0 or y >= H:
            return
        x0 = max(0, x0)
        x1 = min(W - 1, x1)
        inv = 1.0 - alpha
        for x in range(x0, x1 + 1):
            i = (y * W + x) * 3
            self.px[i] = int(self.px[i] * inv + colour[0] * alpha)
            self.px[i + 1] = int(self.px[i + 1] * inv + colour[1] * alpha)
            self.px[i + 2] = int(self.px[i + 2] * inv + colour[2] * alpha)

    # -- shapes -------------------------------------------------------
    def rect(self, x, y, w, h, colour):
        x0, x1 = round(x * SS), round((x + w) * SS) - 1
        for yy in range(round(y * SS), round((y + h) * SS)):
            self._span(yy, x0, x1, colour)

    def ellipse(self, cx, cy, rx, ry, colour):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._span(yy, round(cx - dx), round(cx + dx), colour)

    def ellipse_alpha(self, cx, cy, rx, ry, colour, alpha):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        for yy in range(int(cy - ry), int(cy + ry) + 1):
            t = (yy - cy) / ry
            if abs(t) > 1:
                continue
            dx = rx * math.sqrt(1 - t * t)
            self._blend_span(yy, round(cx - dx), round(cx + dx), colour, alpha)

    def circle(self, cx, cy, r, colour):
        self.ellipse(cx, cy, r, r, colour)

    def rrect(self, x, y, w, h, r, colour):
        """Rounded rectangle, corner radius r."""
        self.rect(x + r, y, w - 2 * r, h, colour)
        self.rect(x, y + r, w, h - 2 * r, colour)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, colour)

    def polygon(self, points, colour):
        pts = [(x * SS, y * SS) for x, y in points]
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys)), int(max(ys)) + 1):
            nodes = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= yy < y2) or (y2 <= yy < y1):
                    nodes.append(x1 + (yy - y1) * (x2 - x1) / (y2 - y1))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                self._span(yy, round(nodes[i]), round(nodes[i + 1]), colour)

    def capsule(self, p1, p2, width, colour):
        """A thick line with round caps, stamped with circles."""
        dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        steps = max(2, int(dist / max(2.0, width * 0.35)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(p1[0] + (p2[0] - p1[0]) * t,
                        p1[1] + (p2[1] - p1[1]) * t, width / 2, colour)

    def polyline(self, points, width, colour):
        for a, b in zip(points, points[1:]):
            self.capsule(a, b, width, colour)

    def outlined_ellipse(self, cx, cy, rx, ry, colour, edge=7):
        self.ellipse(cx, cy, rx + edge, ry + edge, OUTLINE)
        self.ellipse(cx, cy, rx, ry, colour)

    def outlined_rrect(self, x, y, w, h, r, colour, edge=7):
        self.rrect(x - edge, y - edge, w + 2 * edge, h + 2 * edge,
                   r + edge, OUTLINE)
        self.rrect(x, y, w, h, r, colour)

    # -- output -------------------------------------------------------
    def downsample(self):
        """Box-average the supersampled buffer down to SIZE x SIZE."""
        out = bytearray(SIZE * SIZE * 3)
        src = self.px
        for y in range(SIZE):
            row0 = (2 * y) * W * 3
            row1 = (2 * y + 1) * W * 3
            dst = y * SIZE * 3
            for x in range(SIZE):
                i0 = row0 + 6 * x
                i1 = row1 + 6 * x
                j = dst + 3 * x
                out[j] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
                out[j + 1] = (src[i0 + 1] + src[i0 + 4] +
                              src[i1 + 1] + src[i1 + 4]) >> 2
                out[j + 2] = (src[i0 + 2] + src[i0 + 5] +
                              src[i1 + 2] + src[i1 + 5]) >> 2
        return bytes(out)


def write_png(path, rgb):
    """Encode SIZE x SIZE RGB bytes as a PNG with zlib + struct only."""
    raw = bytearray()
    stride = SIZE * 3
    for y in range(SIZE):
        raw.append(0)                       # filter: none
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body +
                struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
           + chunk(b"IEND", b""))
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_bytes(png)
    return len(png)


# ------------------------------------------------------------------- scene
def background(c, variant):
    # Warm wall, lighter at the top where the kitchen light falls.
    for y in range(0, 856, 4):
        c.rect(0, y, SIZE, 4, mix(WALL_TOP, WALL_BOT, y / 856))
    # Big arched glow behind the hero: a clean halo for the silhouette.
    c.rrect(212, 92, 600, 770, 300, ARCH_EDGE)
    c.rrect(228, 108, 568, 754, 284, ARCH)
    # Faint wall tiles either side of the arch.
    tile = mix(WALL_BOT, ARCH, 0.45)
    for x in (64, 128, 896, 960):
        c.rect(x, 120, 5, 700, tile)
    for y in (240, 380, 520, 660):
        c.rect(28, y, 150, 5, tile)
        c.rect(846, y, 150, 5, tile)
    # Counter the tiny robot stands on (that is what makes it tiny).
    c.rect(0, 848, SIZE, 26, COUNTER_TOP)
    c.rect(0, 874, SIZE, SIZE - 874, COUNTER_FRONT)
    c.rect(0, 848, SIZE, 7, mix(COUNTER_TOP, CREAM, 0.35))
    for x in (150, 390, 640, 880):
        c.rect(x, 884, 6, 128, COUNTER_LINE)
    # Soft contact shadow under the robot.
    c.ellipse_alpha(512, 862, 250, 30, (120, 62, 30), 0.35)


def loaf_blobs(cx, cy, scale=1.0, tilt=-0.13):
    """The lopsided loaf as a union of ellipses along a tilted axis:
    a huge ballooned left end, a sagging middle, a droopy right tip.
    The left dome is deliberately far too tall -- that is the joke,
    and it is what bumps the robot's chin."""
    blobs = [(-172, -58, 126, 128),    # ballooned end (the joke)
             (-62, -36, 146, 110),
             (56, -4, 136, 94),
             (168, 36, 92, 66),        # droopy tip, sliding downhill
             (-198, 26, 82, 80),
             (-96, 34, 150, 82)]       # flattens the base onto the tray
    out = []
    for dx, dy, rx, ry in blobs:
        x = cx + (dx * math.cos(tilt) - dy * math.sin(tilt)) * scale
        y = cy + (dx * math.sin(tilt) + dy * math.cos(tilt)) * scale
        out.append((x, y, rx * scale, ry * scale))
    return out


def draw_loaf(c, cx, cy, scale=1.0):
    blobs = loaf_blobs(cx, cy, scale)
    for x, y, rx, ry in blobs:                       # silhouette edge
        c.ellipse(x, y, rx + 8, ry + 8, OUTLINE)
    for x, y, rx, ry in blobs:                       # crust
        c.ellipse(x, y, rx, ry, CRUST)
    # Soft baked shading, alpha-blended and stretched wide so the
    # blob edges never show as overlapping discs (draft two's loaf
    # looked like a pile of pancakes).
    for x, y, rx, ry in blobs:
        c.ellipse_alpha(x + 8, y + ry * 0.58, rx * 0.98, ry * 0.4,
                        CRUST_DARK, 0.3)
    for x, y, rx, ry in blobs:                       # golden top light
        c.ellipse_alpha(x - 10, y - ry * 0.46, rx * 0.92, ry * 0.44,
                        CRUST_LIGHT, 0.48)
    # A crisp darker rim along the very bottom, where it met the tray.
    c.ellipse_alpha(cx - 30 * scale, cy + 94 * scale,
                    215 * scale, 24 * scale, CRUST_DARK, 0.5)
    # Flour dusting: faint irregular clusters, barely-there.
    for bx, by in ((-196, -118), (-88, -104), (28, -66), (132, -22)):
        for dx, dy, r in ((0, 0, 26), (32, 8, 17), (-28, 10, 14)):
            c.ellipse_alpha(cx + (bx + dx) * scale, cy + (by + dy) * scale,
                            r * scale, r * 0.4 * scale, FLOUR, 0.24)
    # The sourdough scores: incised slashes marching downhill, each
    # a little more crooked than the last.  A dark under-line, a
    # pale opened crumb and a thin cream lip sell the cut; thick
    # straight capsules just looked like sticks of butter.
    scores = [((-216, -84), (-188, -108), (-156, -124)),
              ((-92, -78), (-62, -98), (-28, -108)),
              ((44, -46), (74, -58), (108, -62)),
              ((154, -8), (184, -2), (212, 10))]
    for pts in scores:
        line = [(cx + x * scale, cy + y * scale) for x, y in pts]
        c.polyline([(x, y + 5 * scale) for x, y in line],
                   19 * scale, CRUST_DARK)
        c.polyline(line, 15 * scale, SCORE)
        c.polyline([(x, y - 4 * scale) for x, y in line],
                   6 * scale, CREAM)
    # Toasted freckles and a few sesame-like seeds near the dome.
    for dx, dy in ((-150, 34), (-40, 56), (70, 48), (150, 64),
                   (-222, -26), (96, 8)):
        c.ellipse_alpha(cx + dx * scale, cy + dy * scale,
                        15 * scale, 8 * scale, CRUST_DARK, 0.45)
    for dx, dy in ((-188, -142), (-128, -156), (-66, -132), (-160, -96)):
        c.ellipse(cx + dx * scale, cy + dy * scale,
                  9 * scale, 5 * scale, SCORE)


def draw_tray(c, cx, cy, w=560):
    c.ellipse(cx, cy + 12, w / 2, 40, OUTLINE)
    c.ellipse(cx, cy, w / 2, 40, TRAY)
    c.ellipse(cx, cy - 4, w / 2 - 34, 30, mix(TRAY, CREAM, 0.45))
    c.ellipse_alpha(cx, cy + 2, w / 2 - 70, 22, TRAY_DARK, 0.35)


def draw_robot(c, pose, hy=384):
    """The earnest little baker.  `pose` picks where the loaf sits:
    'present' (held up to its chin, thumb up -- the final scene),
    'overhead' (trophy lift) or 'side' (one arm cradling).
    The head sits high so the hat, face and loaf all get room:
    in the first drafts the loaf swallowed the body whole, so the
    present pose lifts the robot and shrinks the loaf a touch."""
    hx = 512                     # head centre x; hy is the centre y
    # Legs and shoes first, behind the body.
    for dx in (-62, 62):
        c.capsule((512 + dx, hy + 302), (512 + dx, 822), 44, OUTLINE)
        c.capsule((512 + dx, hy + 302), (512 + dx, 822), 30, METAL_SHADE)
        c.outlined_ellipse(512 + dx, 840, 52, 24, CORAL, edge=6)
        c.ellipse(512 + dx - 12, 832, 26, 10, mix(CORAL, CREAM, 0.4))
    # Body: a teal barrel with a cream apron.
    c.outlined_rrect(402, hy + 118, 220, 200, 62, TEAL)
    c.rrect(402, hy + 118, 220, 58, 29, TEAL_DARK)
    c.polygon([(448, hy + 154), (576, hy + 154),
               (598, hy + 306), (426, hy + 306)], CREAM)
    c.rrect(478, hy + 238, 68, 48, 12, mix(CREAM, METAL_SHADE, 0.35))
    c.circle(512, hy + 262, 13, CORAL)               # pocket heart-dot
    # Apron straps over the shoulders.
    c.polyline([(456, hy + 122), (462, hy + 160)], 17, CREAM)
    c.polyline([(568, hy + 122), (562, hy + 160)], 17, CREAM)
    # Neck ring and coral scarf knot.
    c.outlined_rrect(468, hy + 100, 88, 34, 16, METAL_SHADE, edge=6)
    c.polygon([(478, hy + 126), (546, hy + 126), (512, hy + 178)], CORAL)
    # Ear knobs with bolt dots.
    for dx in (-158, 158):
        c.ellipse(hx + dx, hy + 16, 34, 34, OUTLINE)
        c.circle(hx + dx, hy + 16, 27, TEAL)
        c.circle(hx + dx, hy + 16, 11, METAL)
        c.circle(hx + dx - 8, hy + 7, 5, CREAM)
    # Head.
    c.outlined_ellipse(hx, hy, 152, 138, METAL)
    c.ellipse_alpha(hx + 82, hy + 80, 58, 42, METAL_SHADE, 0.5)
    # Face screen: a soft dark-teal visor the eyes live on.  It sits
    # low enough that the chef-hat band never covers the brows.
    c.ellipse(hx, hy + 20, 118, 94, (38, 64, 70))
    c.ellipse_alpha(hx - 36, hy - 22, 66, 34, (86, 128, 134), 0.55)
    # Eyes: big, bright, glancing proudly toward the viewer.
    look = -10 if pose == "overhead" else -3
    for dx in (-52, 52):
        c.ellipse(hx + dx, hy + 12, 34, 42, CREAM)
        c.ellipse(hx + dx, hy + 16 + look, 19, 25, EYE_DARK)
        c.circle(hx + dx - 7, hy + 4 + look, 8, FLOUR)
        c.circle(hx + dx + 8, hy + 26 + look, 4, FLOUR)
    # Raised happy brows, clear of the hat band: smooth five-point
    # arcs in a soft cream, not the white zigzag of the early draft.
    brow = mix(CREAM, (86, 128, 134), 0.25)
    for sign in (-1, 1):
        pts = [(hx + sign * (20 + 16 * i),
                hy - 44 - 13 * math.sin(i / 4 * math.pi))
               for i in range(5)]
        c.polyline(pts, 10, brow)
    # Open delighted smile with a tongue.
    c.ellipse(hx, hy + 76, 40, 30, EYE_DARK)
    c.ellipse(hx, hy + 64, 42, 22, (38, 64, 70))
    c.ellipse(hx, hy + 88, 24, 14, (255, 138, 138))
    # Rosy cheeks, dusted with flour.
    for dx in (-98, 98):
        c.ellipse_alpha(hx + dx, hy + 64, 29, 18, CHEEK, 0.85)
    # A flour handprint smudged on one cheek: it wiped its face.
    for dx, dy, r in ((104, 34, 13), (122, 48, 10), (92, 52, 9)):
        c.ellipse_alpha(hx + dx, hy + dy, r, r * 0.7, FLOUR, 0.8)
    return hx, hy


def draw_hat(c, hx, hy, tilt=14):
    """Chef hat knocked sideways; drawn as a union of puffs over a
    short band.  (The first draft's band was a long white plank
    across the forehead -- narrower and higher reads as a hat.)"""
    puffs = [(-84, -124, 57), (-30, -154, 69), (34, -152, 67),
             (90, -118, 55), (2, -118, 76)]
    for dx, dy, r in puffs:
        c.circle(hx + dx + tilt, hy + dy, r + 7, OUTLINE)
    for dx, dy, r in puffs:
        c.circle(hx + dx + tilt, hy + dy, r, CREAM)
    for dx, dy, r in puffs:
        c.ellipse_alpha(hx + dx + tilt + 16, hy + dy + r * 0.48,
                        r * 0.66, r * 0.3, METAL_SHADE, 0.38)
    for dx, dy, r in puffs[:3]:                      # top light
        c.ellipse_alpha(hx + dx + tilt - 14, hy + dy - r * 0.42,
                        r * 0.5, r * 0.28, FLOUR, 0.8)
    # Hat band: short, slightly tilted, with pleat lines.
    band = [(hx - 104 + tilt, hy - 108), (hx + 108 + tilt, hy - 122),
            (hx + 102 + tilt, hy - 76), (hx - 98 + tilt, hy - 64)]
    c.polygon([(x + (7 if i in (1, 2) else -7),
                y + (-7 if i in (0, 1) else 7))
               for i, (x, y) in enumerate(band)], OUTLINE)
    c.polygon(band, mix(CREAM, METAL_SHADE, 0.18))
    for dx in (-62, -22, 20, 62):
        c.polyline([(hx + dx + tilt, hy - 112 + dx * -0.06),
                    (hx + dx + tilt - 3, hy - 72 + dx * -0.06)],
                   6, mix(METAL_SHADE, CREAM, 0.4))
    # Flour dusted over the hat, too.
    for dx, dy, r in ((-58, -168, 18), (48, -178, 14), (96, -132, 11)):
        c.ellipse_alpha(hx + dx + tilt, hy + dy, r, r * 0.55, FLOUR, 0.75)


def arm(c, shoulder, elbow, hand):
    c.polyline([shoulder, elbow, hand], 52, OUTLINE)
    c.polyline([shoulder, elbow, hand], 36, TEAL)
    c.ellipse(hand[0], hand[1], 34, 34, OUTLINE)
    c.circle(hand[0], hand[1], 27, METAL)
    c.circle(hand[0] - 8, hand[1] - 9, 10, CREAM)


def thumb_up(c, hand):
    """A mitten hand with one proud thumb sticking up."""
    c.capsule((hand[0] + 6, hand[1] - 6), (hand[0] + 16, hand[1] - 58),
              40, OUTLINE)
    c.capsule((hand[0] + 6, hand[1] - 6), (hand[0] + 16, hand[1] - 58),
              27, METAL)
    c.ellipse(hand[0], hand[1], 36, 34, OUTLINE)
    c.circle(hand[0], hand[1], 29, METAL)
    c.polyline([(hand[0] - 18, hand[1] + 4), (hand[0] + 16, hand[1] + 4)],
               7, METAL_SHADE)


def flour_dust(c, spots):
    """Little white puffs and specks: this robot has been *in* the flour.
    Piles on the counter are low, wide and irregular -- the first
    draft's round white ovals read as eggs."""
    for x, y, r in spots:
        for dx, dy, rr in ((0, 0, r), (r * 0.85, r * 0.14, r * 0.55),
                           (-r * 0.8, r * 0.18, r * 0.45)):
            c.ellipse_alpha(x + dx, y + dy, rr, rr * 0.3, FLOUR, 0.8)
    for x, y in ((300, 330), (724, 300), (252, 540), (778, 520),
                 (356, 176), (676, 162), (226, 716), (806, 700),
                 (420, 250), (612, 238)):
        c.circle(x, y, 6, FLOUR)
        c.circle(x + 26, y + 18, 4, FLOUR)
        c.circle(x - 20, y + 30, 3, FLOUR)


def steam(c, cx, cy):
    """Two lazy steam curls rising off the fresh loaf, kept out at
    the loaf's ends so they never cross the robot's face, with a
    warm shadow pass so white steam reads on a cream wall."""
    for dx, phase in ((-196, 0.0), (176, 1.7)):
        pts = []
        for i in range(25):
            t = i / 24
            pts.append((cx + dx + 30 * math.sin(phase + t * 5.2),
                        cy - t * 138))
        c.polyline([(x + 7, y + 5) for x, y in pts], 19,
                   mix(ARCH_EDGE, STEAM, 0.45))
        c.polyline(pts, 16, STEAM)


def counter_props(c):
    """Kitchen scale cues on the counter: a flour sack the robot is
    barely taller than, and a rolling pin it clearly wrestled with.
    Kept muted so the hero silhouette stays the loudest thing."""
    # Flour sack, left.
    sack = mix(CREAM, ARCH_EDGE, 0.35)
    c.polygon([(150, 852), (162, 748), (196, 722), (238, 748),
               (252, 852)], OUTLINE)
    c.polygon([(158, 848), (169, 754), (197, 732), (231, 754),
               (244, 848)], sack)
    c.rrect(176, 716, 52, 30, 12, OUTLINE)
    c.rrect(182, 721, 40, 20, 9, mix(sack, CREAM, 0.5))
    c.ellipse_alpha(202, 742, 34, 13, FLOUR, 0.9)    # flour spilling out
    # A wheat sprig printed on the sack.
    c.polyline([(202, 836), (202, 778)], 7, CRUST_DARK)
    for dy in (0, 16, 32):
        c.polyline([(202, 792 + dy), (182, 776 + dy)], 8, CRUST)
        c.polyline([(202, 792 + dy), (222, 776 + dy)], 8, CRUST)
    c.ellipse_alpha(176, 852, 62, 13, FLOUR, 0.75)   # spill at its base
    # Rolling pin, right, dusted and resting at a tired angle.
    c.capsule((792, 838), (928, 822), 46, OUTLINE)
    c.capsule((792, 838), (928, 822), 34, mix(COUNTER_TOP, CREAM, 0.35))
    c.capsule((756, 844), (796, 838), 24, OUTLINE)
    c.capsule((756, 844), (796, 838), 15, COUNTER_FRONT)
    c.capsule((924, 822), (964, 816), 24, OUTLINE)
    c.capsule((924, 822), (964, 816), 15, COUNTER_FRONT)
    for x, y in ((826, 826), (872, 818), (906, 826)):
        c.ellipse_alpha(x, y, 20, 8, FLOUR, 0.7)


def sparkles(c, spots):
    for x, y, r in spots:
        c.polygon([(x, y - r), (x + r * 0.28, y - r * 0.28), (x + r, y),
                   (x + r * 0.28, y + r * 0.28), (x, y + r),
                   (x - r * 0.28, y + r * 0.28), (x - r, y),
                   (x - r * 0.28, y - r * 0.28)], SPARK)


def render(variant="present"):
    """Compose the scene.  Three poses were drafted and compared as
    screenshots; 'present' won because the hat, the whole face and
    the loaf's droop all read at once, with the ballooned dome
    bumping the robot's chin and one thumb up in triumph.  The
    overhead trophy lift hid the hat under the tray, and the side
    cradle buried the apron and half the face behind the loaf."""
    c = Canvas()
    background(c, variant)
    counter_props(c)
    if variant == "overhead":
        hx, hy = draw_robot(c, variant)
        draw_hat(c, hx, hy, tilt=30)
        arm(c, (420, 540), (330, 420), (356, 300))
        arm(c, (604, 540), (694, 420), (668, 300))
        draw_tray(c, 512, 292, w=600)
        draw_loaf(c, 512, 196, scale=0.98)
        steam(c, 512, 92)
        sparkles(c, ((196, 240, 30), (836, 210, 36), (856, 420, 24),
                     (168, 470, 22)))
    elif variant == "side":
        hx, hy = draw_robot(c, variant)
        draw_hat(c, hx, hy, tilt=16)
        arm(c, (420, 550), (306, 500), (318, 392))
        thumb_up(c, (318, 392))
        draw_tray(c, 636, 716, w=540)
        draw_loaf(c, 636, 606, scale=0.94)
        arm(c, (604, 560), (560, 700), (516, 690))
        steam(c, 636, 470)
        sparkles(c, ((200, 220, 30), (856, 240, 32), (836, 560, 22)))
    else:  # present -- the chosen scene
        hx, hy = draw_robot(c, variant, hy=356)
        draw_hat(c, hx, hy, tilt=14)
        # The loaf is sized so the dome bumps the chin while the
        # body sides, apron hem and legs still show -- the robot
        # must read as a whole tiny baker, not a floating head
        # behind a loaf.  Steam goes down before the arms so it
        # never stripes across the thumbs-up.
        steam(c, 512, 492)
        # Left arm reaches under the tray (drawn first, so the loaf
        # covers it; a diagonal arm *over* the crust read as a sash).
        arm(c, (424, 524), (318, 640), (392, 752))
        draw_tray(c, 512, 744, w=566)
        draw_loaf(c, 512, 630, scale=0.9)
        # Its hand reappears gripping the tray's underside: it is
        # *holding* this loaf up, not posing behind it.
        c.ellipse(392, 766, 32, 32, OUTLINE)
        c.circle(392, 766, 25, METAL)
        c.circle(384, 757, 9, CREAM)
        # Right arm up in a proud thumbs-up, drawn over the loaf.
        arm(c, (600, 520), (716, 500), (748, 392))
        thumb_up(c, (748, 392))
        sparkles(c, ((186, 252, 32), (850, 286, 36), (158, 486, 22),
                     (872, 540, 20), (300, 140, 20)))
    # Flour on the counter by its shoes (spots on the loaf itself
    # read as little clouds, so the crust keeps only its dusting).
    flour_dust(c, [(338, 850, 40), (692, 852, 46), (512, 856, 34)])
    return c


def main(argv):
    out = argv[1] if len(argv) > 1 else "/output/entry.png"
    variant = argv[2] if len(argv) > 2 else "present"
    canvas = render(variant)
    size = write_png(out, canvas.downsample())
    print(f"wrote {out}: {SIZE}x{SIZE}, {size} bytes, variant={variant}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
