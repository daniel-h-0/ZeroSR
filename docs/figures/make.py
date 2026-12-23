#!/usr/bin/env python3
"""Draw the diagrams of docs/offline-pipeline.md and docs/offline-reconstruction.md: python3 docs/figures/make.py
(overview.svg is a copy; it is drawn in the Neuron+ repository by integration/droiddeck-dev/zerosr/figures/make.py)"""
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
BACK, INK, SOFT, LINE, PANEL = '#0d1929', '#f2f7ff', '#bdd0e5', '#405673', '#16263c'
BLUE, ORANGE, GREEN = '#3987e5', '#d95926', '#199e70'


class Svg:
    def __init__(self, h, title, desc):
        self.out = []
        self.head = (f'<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="{h}" viewBox="0 0 1080 {h}" role="img" aria-labelledby="title desc">\n'
                     f'  <title id="title">{escape(title)}</title>\n  <desc id="desc">{escape(desc)}</desc>\n'
                     f'  <defs><marker id="tip" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L8 4L0 8Z" fill="{SOFT}"/></marker></defs>\n'
                     f'  <rect width="1080" height="{h}" rx="16" fill="{BACK}"/>\n  <g font-family="Arial, Helvetica, sans-serif" fill="{INK}">\n')

    def add(self, s):
        self.out.append('    ' + s)

    def text(self, x, y, s, size=20, fill=INK, anchor='start', bold=False):
        self.add(f'<text x="{x:g}" y="{y:g}" font-size="{size}" fill="{fill}"' + (f' text-anchor="{anchor}"' if anchor != 'start' else '') +
                 (' font-weight="bold"' if bold else '') + f'>{escape(s)}</text>')

    def top(self, title, sub):
        self.text(42, 57, title, 32, bold=True)
        self.text(42, 94, sub, 20, SOFT)

    def rect(self, x, y, w, h, fill=PANEL, rx=4, stroke=None, sw=1.5):
        self.add(f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{rx}" fill="{fill}"' + (f' stroke="{stroke}" stroke-width="{sw}"' if stroke else '') + '/>')

    def path(self, d, stroke=SOFT, sw=2, extra=''):
        self.add(f'<path d="{d}" stroke="{stroke}" stroke-width="{sw}" fill="none"{extra}/>')

    def arrow(self, d, dash=False):
        self.path(d, extra=' marker-end="url(#tip)"' + (' stroke-dasharray="6 6"' if dash else ''))

    def dot(self, x, y, r, fill, ring=BACK):
        self.add(f'<circle cx="{x:g}" cy="{y:g}" r="{r:g}" fill="{fill}" stroke="{ring}" stroke-width="2"/>')

    def box(self, x, y, w, h, head, *lines, accent=LINE):
        self.rect(x, y, w, h, PANEL, 8, accent, 2)
        self.text(x + 16, y + 30, head, 20, bold=True)
        for i, s in enumerate(lines):
            self.text(x + 16, y + 56 + 23 * i, s, 17, SOFT)

    def save(self, name):
        (HERE / name).write_text(self.head + '\n'.join(self.out) + '\n  </g>\n</svg>\n', encoding='utf-8')
        print(name)


def pipeline():
    s = Svg(560, 'One frame through ZeroSR', 'The game frame goes to the spatial network and to the motion search. The reconstruction joins the spatial estimate, the last four game frames along the motion, '
            'and the previous 1080p estimate. Its result is saved for the next frame before the display pass sharpens it.')
    s.top('One frame through ZeroSR', 'Orange: what comes in or is kept. Blue: what is computed. Only the green picture is displayed.')
    s.box(42, 200, 220, 102, 'Game frame', '960 × 540 or', '1280 × 720', accent=ORANGE)
    s.box(330, 130, 300, 102, 'Spatial network', 'Catmull–Rom plus a learned', 'brightness correction, 1080p', accent=BLUE)
    s.box(330, 268, 300, 102, 'Motion', 'local search and a camera fit,', 'with a measure of trust', accent=BLUE)
    s.box(330, 406, 300, 102, 'Last three game frames', 'and the motion between them,', 'on their own sample grids', accent=ORANGE)
    s.box(720, 200, 318, 126, 'Reconstruct at 1080p', 'joins the estimate, samples of', 'up to four frames, and the', 'previous 1080p picture', accent=BLUE)
    s.box(720, 130 + 276, 150, 102, 'Kept', 'for the next', 'frame', accent=ORANGE)
    s.box(888, 130 + 276, 150, 102, 'Displayed', 'after strokes', 'and Detail', accent=GREEN)
    s.arrow('M262 236C295 236 295 181 326 181')
    s.arrow('M262 266C295 266 295 319 326 319')
    s.arrow('M152 302V436C152 450 158 456 170 456H326', True)
    s.arrow('M630 181C680 181 670 236 716 236')
    s.arrow('M630 319C680 319 670 264 716 264')
    s.arrow('M630 456C690 456 660 292 716 292')
    s.arrow('M770 326V402')
    s.arrow('M963 326V402')
    s.arrow('M820 406V330', True)
    s.save('pipeline.svg')


def network():
    s = Svg(470, 'The spatial network', 'Each 2 by 2 block of brightness values becomes four channels. Six convolutions follow. Their 16 or 9 answers are laid out as a block of output pixels and added to the Catmull-Rom picture.')
    s.top('The spatial network', 'It works on the grid of 2 × 2 blocks, so it needs few steps for a wide view: 26 × 26 input pixels.')
    y = 190
    for i, c in enumerate((ORANGE, BLUE, GREEN, LINE)):
        s.rect(48 + 46 * (i % 2), y + 46 * (i // 2), 44, 44, c, 3)
        s.text(70 + 46 * (i % 2), y + 29 + 46 * (i // 2), str(i), 19, INK, 'middle', True)
    s.text(94, 324, '2 × 2 input pixels,', 17, SOFT, 'middle')
    s.text(94, 347, 'brightness only', 17, SOFT, 'middle')
    s.arrow('M150 236H190')
    for i, c in enumerate((ORANGE, BLUE, GREEN, LINE)):
        s.rect(198 + 9 * i, y + 28 - 9 * i, 40, 40, c, 3, BACK)
    s.text(232, 324, '4 channels', 17, SOFT, 'middle')
    s.arrow('M278 236H308')
    names = ('4 → 16', '16 → 16', '16 → 16', '16 → 16', '16 → 16', '16 → 9')
    for i, n in enumerate(names):
        x = 316 + 74 * i
        s.rect(x, 176, 58, 120, PANEL, 6, BLUE, 2)
        s.text(x + 29, 243, '3 × 3', 17, INK, 'middle')
        s.text(x + 29, 324, n, 15, SOFT, 'middle')
        if i < 5:
            s.path(f'M{x + 58} 236h16', LINE)
    s.text(530, 356, 'six convolutions, ReLU between them, no bias', 17, SOFT, 'middle')
    s.arrow('M746 236H786')
    for i in range(9):
        s.rect(796 + 31 * (i % 3), 190 + 31 * (i // 3), 29, 29, PANEL, 2, BLUE, 1.5)
        s.text(810 + 31 * (i % 3), 210 + 31 * (i // 3), str(i), 15, INK, 'middle')
    s.text(842, 324, '3 × 3 output pixels', 17, SOFT, 'middle')
    s.text(842, 347, '(540p: 16 for 4 × 4)', 17, SOFT, 'middle')
    s.text(916, 245, '+', 30, INK, 'middle', True)
    s.rect(940, 190, 92, 92, PANEL, 3, ORANGE, 2)
    s.text(986, 232, 'Catmull–', 17, INK, 'middle')
    s.text(986, 254, 'Rom RGB', 17, INK, 'middle')
    s.text(42, 420, 'The numbers are the signed corrections of one block. Each is added alike to red, green and blue of its output pixel.', 17, SOFT)
    s.save('network.svg')


def samples():
    s = Svg(500, 'Why earlier frames help', 'A thin rope lies between two samples of the current frame. The frame before saw the scene shifted by half a pixel, so its samples, moved along, land between the current ones and one of them hits the rope.')
    s.top('Why earlier frames help', 'One row of the picture. The rope is thinner than the distance between two samples.')
    x0, u = 250, 110
    rope = x0 + 2.5 * u
    s.rect(rope - 14, 130, 28, 330, '#5a3a2c', 3)
    s.text(rope, 124, 'rope', 18, INK, 'middle', True)

    def row(y, name, sub, xs, c):
        s.text(42, y + 1, name, 19, bold=True)
        s.text(42, y + 25, sub, 16, SOFT)
        s.path(f'M{x0 - 20} {y}H{x0 + 6.6 * u}', LINE, 1.5)
        for x in xs:
            s.dot(x, y, 11, c, INK if abs(x - rope) <= 14 else BACK)
    now = [x0 + i * u for i in range(7)]
    old = [x0 + (i + .5) * u for i in range(6)]
    row(180, 'This frame', 'misses the rope', now, BLUE)
    row(270, 'Last frame', 'moved along', old, ORANGE)
    s.text(42, 361, 'Together', 19, bold=True)
    s.text(42, 385, 'twice as dense', 16, SOFT)
    s.path(f'M{x0 - 20} 360H{x0 + 6.6 * u}', LINE, 1.5)
    for x in now:
        s.dot(x, 360, 11, BLUE)
    for x in old:
        s.dot(x, 360, 11, ORANGE, INK if abs(x - rope) <= 14 else BACK)
    s.text(rope + 26, 432, 'one sample is on the rope', 17)
    s.text(rope + 26, 455, 'if nothing had moved, both rows would coincide', 17, SOFT)
    s.save('samples.svg')


def history():
    s = Svg(600, 'What the Lines 3 and 4 filter sees', 'For one output pixel the filter walks back along the motion to up to three earlier frames and reads four brightness samples from each. '
            '84 numbers go through three small layers. Four answers decide the brightness and how much of the previous picture is kept.')
    s.top('The recurrent filter of Lines 3 and 4', 'For one output pixel. Each step back uses the motion at the place just reached, not the first one again.')
    spots = ((840, 1.55, 1.5), (600, 1.4, 1.4), (360, 1.4, .55), (120, .55, .4))       # frame, column and row of the cross
    at = [(x + 10 + 46 * a, 172 + 46 * b) for x, a, b in spots]
    for i, (x, a, b) in enumerate(spots):
        c = BLUE if i == 0 else ORANGE
        s.rect(x - 20, 150, 200, 140, PANEL, 6, c, 2)
        for k in range(12):
            near = int(a) <= k % 4 <= int(a) + 1 and int(b) <= k // 4 <= int(b) + 1
            s.dot(x + 10 + 46 * (k % 4), 172 + 46 * (k // 4), 8 if near else 4, c if near else LINE, PANEL)
        s.text(x + 80, 316, ('this frame', 'one back', 'two back', 'three back')[i], 18, INK if i == 0 else SOFT, 'middle')
    for (x, y), (u, v) in zip(at, at[1:]):
        s.path(f'M{x - 11:.0f} {y - 3:.0f}C{x - 70:.0f} {y - 40:.0f} {u + 75:.0f} {v - 40:.0f} {u + 11:.0f} {v - 5:.0f}', extra=' marker-end="url(#tip)"')
    for x, y in at:
        s.path(f'M{x - 7:.0f} {y:.0f}h14M{x:.0f} {y - 7:.0f}v14', INK, 3)
    s.text(42, 352, 'Cross: the output pixel and where it was. Large dots: the four samples read there.', 17, SOFT)
    s.box(42, 392, 420, 170, '84 numbers', '16 brightness samples and their positions', 'local averages, slopes and curves of them', 'how well the motion fits, how far it turned', 'the previous 1080p picture at this place', accent=ORANGE)
    s.arrow('M462 477H500')
    for i, n in enumerate((32, 24, 12)):
        h = 34 + 2.6 * n
        s.rect(510 + 60 * i, 477 - h / 2, 42, h, PANEL, 6, BLUE, 2)
        s.text(531 + 60 * i, 483, str(n), 18, INK, 'middle')
    s.arrow('M674 477H712')
    s.box(720, 392, 318, 170, 'Four answers', 'a shift of the fitted brightness', 'how much of it to use', 'how much old brightness to keep', 'how much old colour to keep', accent=GREEN)
    s.save('history.svg')


if __name__ == '__main__':
    for f in (pipeline, network, samples, history):
        f()
