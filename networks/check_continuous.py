"""Independent output grids, withheld scenes and optional Vulkan readback for continuous Grid."""
import argparse
from pathlib import Path

import numpy as np

if __package__:
    from . import continuous as c
else:
    import continuous as c


def standout(src, x, y):
    """How far the middle of the five samples is from the mean of each pair around it."""
    ix, _, wx = c.axes(x, src.shape[1])
    iy, _, wy = c.axes(y, src.shape[0])
    taps = src[iy[:, :, None], ix[:, None, :]]
    fx, fy = (w[:, 2] / (w[:, 1] + w[:, 2]) for w in (wx, wy))
    rows = taps[:, :, 1]*(1-fx)[:, None] + taps[:, :, 2]*fx[:, None]
    cols = taps[:, 1]*(1-fy)[:, None] + taps[:, 2]*fy[:, None]
    mid = rows[:, 1]*(1-fy) + rows[:, 2]*fy
    return abs(mid - .5*(cols[:, 0] + cols[:, 3])), abs(mid - .5*(rows[:, 0] + rows[:, 3]))


def keep(*channels, x, y):
    """DroidDeck's jitter_sr.frag holds the correction back where the middle of its five
    samples stands out from both pairs around it, as a twig before the sky does. In colour
    each pair counts by the channel that differs most."""
    lone = np.max([standout(src, x, y) for src in channels], axis=0).min(axis=0)
    t = ((lone - .025) / .06).clip(0, 1)
    return 1 - .95*t*t*(3 - 2*t)


def predict(src, xx, yy, qx, qy, models, extract=c.features, scale=1.):
    base, coords = c.samples(src, xx, yy)
    results = [base]
    for model, trunk in zip(models, c.TRUNKS, strict=True):
        delta = c.residual(c.decode(extract(src, trunk), coords, c.project(model, qx, qy)))
        results.append(base + delta*scale)
    return np.rint(np.array(results).clip(0, 1)*255)


def benchmark(models):
    """Compare both decoders on identical output coordinates and source features."""
    import time
    import tracemalloc

    rng = np.random.default_rng(812)
    src = rng.random((128, 128))
    _, coords = c.samples(src, *(rng.random((2, 16384))*128-.5))
    for model, trunk in zip(models, c.TRUNKS, strict=True):
        z = c.features(src, trunk)
        qx, qy = .75, .75

        def dense():
            return c.design(z, coords, qx, qy) @ model.ravel()

        def folded():
            return c.decode(z, coords, c.project(model, qx, qy))

        np.testing.assert_allclose(dense(), folded(), rtol=0, atol=1e-12)
        np.testing.assert_array_equal(c.residual(dense()), c.residual(folded()))
        for fn in (dense, folded):
            times = []
            for i in range(11):
                start = time.perf_counter()
                fn()
                times.append(time.perf_counter()-start)
            tracemalloc.start()
            fn()
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            print(f"{trunk} {fn.__name__} {np.median(times)*1000:.2f} ms, peak {peak/2**20:.2f} MiB")


def lettering(x, y):
    # Hand-drawn H, E, 7 and a narrow underline, in source-pixel coordinates.
    glyphs = np.array([[int(bit) for bit in row] for row in (
        '1000101111101111100', '1000101000000000100', '1111101111000001000',
        '1000101000000010000', '1000101111100100000', '0000000000000000000',
        '1111111111111111100', '0000000000000000000')])
    return .12 + .76*glyphs[np.floor(y/1.61).astype(int) % 8, np.floor(x/1.61).astype(int) % 19]


def rotate(angle):
    def scene(x, y):
        u = (x-32)*np.cos(angle) + (y-32)*np.sin(angle)
        v = (y-32)*np.cos(angle) - (x-32)*np.sin(angle)
        return .5 + .32*np.tanh(3*np.sin(.83*u+.013*v*v)) + .16*np.cos(2.31*v)
    return scene


def evaluate(models, extract=c.features):
    y, x = np.mgrid[:64, :64]
    # Use the true pixel phase on each panel. Only a crop needs feature storage.
    shapes = [(1536,864,2048,1152), (1440,810,1920,1080), (859,1525,1283,2277),
              (1171,653,1301,725), (77,91,77,152), (59,61,164,211), (57,55,296,312)]
    for iw, ih, ow, oh in shapes:
        rng = np.random.default_rng(68112)
        qx, qy = iw/ow, ih/oh
        xx = (rng.integers(int(7/qx), int(56/qx), 4096)+.5)*qx-.5
        yy = (rng.integers(int(7/qy), int(56/qy), 4096)+.5)*qy-.5
        groups = []
        for kind in ('texture', 'letters', 'roll'):
            errors = []
            for i in range(32 if kind == 'texture' else 8):
                scene = c.field(rng) if kind == 'texture' else lettering if kind == 'letters' else rotate(.11+i*.009)
                dx, dy = (i*.29, -i*.21) if kind == 'letters' else (0, 0)
                src = np.rint(c.integrate(scene, x+dx, y+dy, 1., 1., 1.)*255)/255
                reference = c.integrate(scene, xx+dx, yy+dy, qx, qy, 1.)*255
                errors.append(predict(src, xx, yy, qx, qy, models, extract) - reference)
            def gain(e):
                mse = np.mean(e*e, axis=(0, 2))
                return 10*np.log10(mse[0]/mse[1:])
            spatial = gain(np.array(errors))
            if kind != 'texture':
                temporal = gain(np.diff(errors, axis=0))
                groups.append(f'{kind} {spatial.round(2)} dt {temporal.round(2)}')
            else:
                groups.append(f'{kind} {spatial.round(2)}')
        print(f'{iw}x{ih}->{ow}x{oh}', *groups)


def archive(folder, models):
    """Optional AA sensitivity check on original 1280x720 dumps, kept outside git."""
    from PIL import Image
    paths = sorted(folder.glob("arm*/in_00.rgba"))[::4]
    if not paths:
        raise ValueError("expected raw arm*/in_00.rgba")
    rng = np.random.default_rng(889)
    for ratio in (.75, .9, .6, .38):
        w, h = round(1280*ratio), round(720*ratio)
        for filt in ("LANCZOS", "BILINEAR", "NEAREST"):
            errors = []
            for path in paths:
                rgba = np.fromfile(path, np.uint8).reshape(720, 1280, 4)
                target = np.rint(rgba[..., :3] @ [.2126, .7152, .0722]).astype(np.uint8)
                x = rng.integers(0, 1280, 24000)
                y = rng.integers(0, 720, 24000)
                src = np.array(Image.fromarray(target).resize((w, h), Image.Resampling[filt]))/255
                result = predict(src, (x+.5)*w/1280-.5, (y+.5)*h/720-.5, w/1280, h/720, models)
                errors.append(result-target[y, x])
            mse = np.mean(np.array(errors)**2, axis=(0, 2))
            print(ratio, filt, len(paths), np.round(10*np.log10(mse[0]/mse[1:]), 3), flush=True)


def readback(directory, models):
    cases = list(directory.glob("grid-*-off.rgba"))
    assert len(cases) == 6, cases
    for case in sorted(cases):
        w, h, ow, oh = map(int, case.stem.split('-')[1:5])
        y, x = np.ogrid[:h, :w]
        src = (24 + ((17*x+31*y+(x*y)%103) % 208))/255.
        rng = np.random.default_rng(38191)
        # Include all borders and sample interior incl. incomplete workgroups.
        ox = np.r_[np.tile(np.arange(ow), 2), np.zeros(oh), np.full(oh, ow-1), rng.integers(ow, size=16384)].astype(int)
        oy = np.r_[np.zeros(ow), np.full(ow, oh-1), np.tile(np.arange(oh), 2), rng.integers(oh, size=16384)].astype(int)
        ref = predict(src, (ox+.5)*w/ow-.5, (oy+.5)*h/oh-.5, w/ow, h/oh, models,
                      scale=keep(src, x=(ox+.5)*w/ow-.5, y=(oy+.5)*h/oh-.5))
        got = []
        for mode in ('off','lite','full'):
            image = np.fromfile(case.with_name(case.name.replace('off',mode)), dtype=np.uint8).reshape(oh,ow,4)
            assert np.all(image[...,3] == 255)
            got.append(image[oy,ox,0])
        err = abs(np.stack(got) - ref)
        print(case.stem, 'mae', err.mean(axis=1).round(3), 'peak', err.max(axis=1), flush=True)
        diff = abs((got - ref)[1:] - (got - ref)[0])
        assert err.mean(axis=1).max() < 1 and err.max() <= 5
        assert diff.mean(axis=1).max() < .6 and diff.max() <= 3


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    inputs = ap.add_mutually_exclusive_group()
    inputs.add_argument('--readback', type=Path)
    inputs.add_argument('--archive', type=Path)
    inputs.add_argument('--benchmark', action='store_true')
    args = ap.parse_args()
    models = c.load(c.HEADER)
    if args.benchmark:
        benchmark(models)
    elif args.archive:
        archive(args.archive, models)
    elif args.readback:
        readback(args.readback, models)
    else:
        evaluate(models)
