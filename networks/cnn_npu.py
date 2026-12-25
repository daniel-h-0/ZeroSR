"""Networks in 8 bits as the Hexagon NPU runs them: ranges, weights and biases, the plan and quant.txt files that describe them,
and a NumPy version of each step. quantize.py and continuous_int8.py build on this.

A network is a list of nodes: conv (name, src, k, cout, relu, w [k, k, cin, cout], b), add (name, a, b) or prelu (name, src, alpha).
"""
import numpy as np

IN = "in8"


def plan_lines(nodes):
    return [f"conv {n['name']} {n['src']} {n['k']} 1 {n['cout']}" if n["kind"] == "conv" else
            f"prelu {n['name']} {n['src']}" if n["kind"] == "prelu" else f"add {n['name']} {n['a']} {n['b']}" for n in nodes]


def inputs_of(n):
    return [n["a"], n["b"]] if n["kind"] == "add" else [n["src"]]


def conv(x, w, b):
    """Zero-padded k x k convolution, float32: x [H, W, cin], w [k, k, cin, cout], b [cout]."""
    k = w.shape[0]
    s = (k - 1) // 2
    h, wd, cin = x.shape
    pad = np.zeros((h + 2 * s, wd + 2 * s, cin), np.float32)
    pad[s:s + h, s:s + wd] = x
    y = np.empty((h * wd, w.shape[3]), np.float32)
    y[:] = b
    for ky in range(k):
        for kx in range(k):
            y += pad[ky:ky + h, kx:kx + wd].reshape(-1, cin) @ w[ky, kx]
    return y.reshape(h, wd, -1)


class Q8:
    """The 8-bit network as the plan mode builds it: enc[name] = (scale, offset), real = (q + offset) * scale; per convolution the
    integer weights v, their scales ws (one an output channel) and the integer bias."""

    def __init__(self):
        self.enc, self.v, self.ws, self.bias, self.k, self.cin, self.alpha = {IN: (1 / 255, 0)}, {}, {}, {}, {}, {}, {}
        self.alpha8 = {}      # PReLU: (scale, offset, bytes): its slopes in 8 bits as the plan mode gets them; alpha holds their values
        self.grid = {}        # from_float with node grids: {conv: [channels kept on the grid, channels listed]}

    @staticmethod
    def on_grid(w, scales, name):
        """A convolution's weights [k, k, cin, cout] in 8 bits on their training grid (scales: one an output channel, NaN for none):
        (ws, v, kept) for the channels whose weights are integers of their scale within -128..127; ws and v NaN / 0 elsewhere."""
        cout = w.shape[3]
        ws, v, kept = np.full(cout, np.nan), np.zeros(w.shape, np.int32), np.zeros(cout, bool)
        for c, s in enumerate(scales):
            if not np.isfinite(s):
                continue
            r = w[..., c].astype(np.float64) / s
            ri = np.round(r)
            if np.abs(r - ri).max() > 1e-3:
                raise SystemExit(f"{name}: channel {c}'s weights are not integers of its grid's scale {s!r}")
            if ri.min() >= -128 and ri.max() <= 127:
                ws[c], v[..., c], kept[c] = s, ri.astype(np.int32), True
        return ws, v, kept

    @staticmethod
    def keep_sums_v(w, ws, v, channels):
        """v [k, k, cin, cout] with each kernel (output channel o in channels, input channel i) re-rounded so that its taps' sum is
        within half a step of the float taps' sum: the taps with the largest rounding residue in the needed direction move one step
        (within -127..127; a tap whose float weight is 0, a mask's or the guard's, never moves). Rounding each tap alone lets a
        kernel's sum, its gain, drift by a step or more; a near-identity kernel repeated through a network compounds that (ETDS's
        picture channels: up to 2.4 % a layer). On the lab's 13 frames at 540p it gained ETDS M5C16 0.34 dB and M4C32 0.69 dB in 8
        bits, and XLSR (on its grid) 0.09. Measured 2026-12-07."""
        v = v.copy()
        for o in np.flatnonzero(channels):
            r = w[..., o].astype(np.float64) / float(ws[o])
            for i in range(w.shape[2]):
                n = v[:, :, i, o].astype(np.int64).ravel()
                need = int(np.round(r[:, :, i].sum())) - int(n.sum())
                if need == 0:
                    continue
                ri = r[:, :, i].ravel()
                live = np.flatnonzero(ri != 0)
                res = ri[live] - n[live]                      # > 0: rounded down
                for j in live[np.argsort(-res) if need > 0 else np.argsort(res)][:abs(need)]:
                    n[j] = min(127, n[j] + 1) if need > 0 else max(-127, n[j] - 1)
                v[:, :, i, o] = n.reshape(v.shape[:2])
        return v

    @staticmethod
    def slopes8(alpha):
        """One PReLU layer's slopes in 8 bits: an encoding holding 0 and every slope, value = (byte + offset) * scale."""
        lo, hi = min(0.0, float(alpha.min())), max(0.0, float(alpha.max()))
        s = max((hi - lo) / 255, 1e-12)
        o = -int(np.round(-lo / s))
        b = np.clip(np.round(alpha.astype(np.float64) / s) - o, 0, 255).astype(np.int32)
        return s, o, b

    @classmethod
    def from_float(cls, nodes, final, quant, keep_sums=False):
        """keep_sums: each kernel's tap sum (an output channel's taps from one input channel) re-rounded to within
        half a step of its float sum, never in a channel kept on a training grid (keep_sums_v)."""
        q = cls()
        for n in nodes:
            if n["name"] == final:
                q.enc[final] = (1 / 255, 0)               # the answer is the brightness itself, 0..1 in 255 steps
            else:
                lo, hi = quant.lo[n["name"]], quant.hi[n["name"]]
                s = max((hi - lo) / 255, 1e-12)
                q.enc[n["name"]] = (s, -int(np.round(-lo / s)))
                if n.get("relu"):                         # the ReLU is the encoding's floor: it holds only if that range starts at 0
                    assert q.enc[n["name"]][1] == 0, (n["name"], lo)
        for n in nodes:
            if n["kind"] == "prelu":
                s, o, b = cls.slopes8(n["alpha"])
                q.alpha8[n["name"]] = (s, o, b)
                q.alpha[n["name"]] = ((b + o) * s).astype(np.float32)
            if n["kind"] != "conv":
                continue
            w = n["w"]
            ws = np.abs(w).reshape(-1, w.shape[-1]).max(axis=0) / 127
            ws = np.where(ws > 0, ws, 1.0).astype(np.float32)
            v = np.clip(np.round(w / ws), -127, 127).astype(np.int32)
            kept = np.zeros(w.shape[-1], bool)
            if "grid" in n:                               # the training grid's integers and scale where they fit
                gws, gv, kept = cls.on_grid(w, n["grid"], n["name"])
                ws = np.where(kept, gws, ws).astype(np.float32)
                v = np.where(kept, gv, v).astype(np.int32)
                q.grid[n["name"]] = [int(kept.sum()), int(np.isfinite(n["grid"]).sum())]
            if keep_sums:
                v = cls.keep_sums_v(w, ws, v, ~kept)
            q.v[n["name"]] = v
            q.ws[n["name"]] = ws
            b = np.round(n["b"].astype(np.float64) / (q.enc[n["src"]][0] * ws.astype(np.float64))).astype(np.int64)
            assert np.abs(b).max() < 2 ** 31, n["name"]
            q.bias[n["name"]] = b
            q.k[n["name"]], q.cin[n["name"]] = n["k"], w.shape[2]
        return q

    @classmethod
    def read(cls, quant_txt, plan_txt):
        """From a quant.txt and the plan it belongs to (any plan mode network: artcnn_npu.py's too)."""
        q, val, chans = cls(), {}, {IN: 4}
        for line in quant_txt.read_text(encoding="ascii").splitlines():
            p = line.split()
            if not p or p[0].startswith("#"):
                continue
            if p[0] == "act":
                q.enc[p[1]] = (float(p[2]), int(p[3]))
            elif p[0] == "w":
                q.ws[p[1]] = np.array(p[2:], np.float32)
            elif p[0] == "v":
                val[p[1]] = np.array(p[2:], np.int32)
            elif p[0] == "b":
                q.bias[p[1]] = np.array(p[2:], np.int64)
            elif p[0] == "a":                             # an older sim-only folder: float slopes
                q.alpha[p[1]] = np.array(p[2:], np.float32)
            elif p[0] == "alpha":
                s, o, b = float(p[2]), int(p[3]), np.array(p[4:], np.int32)
                q.alpha8[p[1]] = (s, o, b)
                q.alpha[p[1]] = ((b + o) * s).astype(np.float32)
        nodes = parse_plan(plan_txt)
        for n in nodes:
            if n["kind"] == "conv":
                q.k[n["name"]], q.cin[n["name"]] = n["k"], chans[n["src"]]
                q.v[n["name"]] = val[n["name"]].reshape(n["k"], n["k"], chans[n["src"]], n["cout"])
                chans[n["name"]] = n["cout"]
            else:
                chans[n["name"]] = chans[inputs_of(n)[0]]
        return q, nodes

    def text(self, stem, nodes, final):
        lines = [f"# {stem} in 8 bits for selftest_model.cpp's plan mode (THOR_NPU_ST_QUANT), from cnn_npu.py write"]
        lines += [f"act {n} {s!r} {o}" for n, (s, o) in self.enc.items()]
        for n in nodes:
            if n["kind"] == "conv":
                m = n["name"]
                lines += [f"w {m} " + " ".join(repr(float(x)) for x in self.ws[m]), f"v {m} " + " ".join(map(str, self.v[m].ravel())),
                          f"b {m} " + " ".join(map(str, self.bias[m]))]
            elif n["kind"] == "prelu":                    # alpha <prelu> <scale> <offset> <one byte a channel>
                s, o, b = self.alpha8[n["name"]]
                lines.append(f"alpha {n['name']} {s!r} {o} " + " ".join(map(str, b)))
        return "\n".join(lines) + "\n"

    def real(self, name, q):
        s, o = self.enc[name]
        return (q.astype(np.float32) + o) * np.float32(s)

    def weights(self, m):
        """A convolution's 8-bit weights as real numbers [k, k, cin, cout]."""
        return (self.v[m] * self.ws[m]).astype(np.float32)

    def acc(self, n, t):
        """One node in numpy on 8-bit inputs t, as a real number before its output encoding."""
        if n["kind"] == "add":
            return self.real(n["a"], t[n["a"]]) + self.real(n["b"], t[n["b"]])
        if n["kind"] == "prelu":
            x = self.real(n["src"], t[n["src"]])
            return np.where(x >= 0, x, self.alpha[n["name"]] * x)
        m, si = n["name"], self.enc[n["src"]][0]
        b = (self.bias[m] * si * self.ws[m].astype(np.float64)).astype(np.float32)
        return conv(self.real(n["src"], t[n["src"]]), self.weights(m), b)

    def requant(self, name, y):
        s, o = self.enc[name]
        return np.clip(np.round(y / np.float32(s)) - o, 0, 255).astype(np.uint8)

    def step(self, n, t):
        """One node in numpy on 8-bit inputs t, to 8 bits (the HTP rounds differently: within one level)."""
        return self.requant(n["name"], self.acc(n, t))


def parse_plan(path):
    nodes = []
    for line in path.read_text(encoding="ascii").splitlines():
        p = line.split()
        if not p or p[0].startswith("#") or p[0] == "out":
            continue
        if p[0] == "conv":
            if p[4] != "1":
                raise SystemExit(f"{path}: stride {p[4]}: not read here")
            nodes.append(dict(kind="conv", name=p[1], src=p[2], k=int(p[3]), cout=int(p[5])))
        elif p[0] == "add":
            nodes.append(dict(kind="add", name=p[1], a=p[2], b=p[3]))
        elif p[0] == "prelu":
            nodes.append(dict(kind="prelu", name=p[1], src=p[2]))
        else:
            raise SystemExit(f"{path}: op {p[0]}: not read here")
    return nodes
