"""Optional PyTorch checks. Run here, or pass --kit to check the external model too."""

import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import torch

from measure import sums, summarize
from predict import catrom2, kit_model, load_net, rgba8
from zsr_warp import backward, luma, trust, warp


def close(a, b, atol=1.e-5):
    torch.testing.assert_close(a, b, rtol=0, atol=atol)


def motion(device):
    field = torch.zeros((1, 2, 3, 4), device=device)
    source = torch.zeros((1, 1, 24, 32), device=device)
    source[0, 0, 10, 16] = 1
    # The current impulse moved right by 2 input pixels and up by 1.5.
    field[:, 0], field[:, 1] = -2, 1.5
    grid, valid = backward(field, (24, 32), 2)
    close(warp(source, grid), source.roll((-3, 4), (-2, -1)))
    assert valid.sum().item() == 28 * 21
    field[:, 0], field[:, 1] = .25, 0
    grid, valid = backward(field, (24, 32), 2)
    close(warp(source, grid), (source.roll(-1, -1) + source) / 2)
    assert valid.sum().item() == 31 * 24
    field[:, 0] = torch.arange(4, device=device)
    grid, _ = backward(field, (24, 32), 2)
    # Input-cell centers project to output positions 3.5, 11.5, 19.5, 27.5.
    x = torch.arange(32, dtype=grid.dtype, device=device)
    close((grid[0, 1, :, 0] + 1) * 15.5 - x, ((x - 3.5) / 8).clamp(0, 3) * 2)
    field.zero_()
    current = torch.rand((1, 3, 64, 96), device=device)
    assert trust(current, current, field).item() == 1
    assert trust(torch.ones_like(current), torch.zeros_like(current), field).item() == 0


def metrics(device):
    err = torch.full((1, 3, 8, 12), 7., device=device)
    # A large error on the excluded border must not leak into either measure.
    err[:, :, 0] = 200
    first, last = sums(err, None, None, 1)
    assert first["screen_n"] == first["valid"] == 0
    field = torch.zeros((1, 2, 1, 2), device=device)
    field[:, 0] = -1.5
    sample = backward(field, (8, 12), 2, 1)
    next_, _ = sums(err - 3, last, sample, 1)
    r = summarize([next_])
    assert r["valid"] == 42 and r["eligible"] == 60 and r["coverage"] == .7
    assert abs(r["warp_delta_mae"] - 3) < 1.e-5
    assert abs(r["screen_delta_mae"] - 3) < 1.e-5
    assert r["rgb_mae"] == 4 and abs(r["y_mse"] - 16) < 1.e-4
    field[:, 0] = 100
    invalid, _ = sums(err + 10, last, backward(field, (8, 12), 2, 1), 1)
    r = summarize([invalid])
    assert r["warp_delta_mae"] is None and r["coverage"] == 0
    assert summarize([invalid, next_])["warp_delta_mae"] == summarize([next_])["warp_delta_mae"]
    assert summarize([first])["coverage"] is None and summarize([first])["screen_delta_mae"] is None


def chroma(device):
    x = torch.zeros((1, 3, 3, 7), device=device)
    x[:, 0, :, 3] = 1
    expected = torch.tensor([-3., -9., 29., 111., 111., 29., -9., -3.], device=device)
    # Weights at |x| = .25, .75, 1.25 and 1.75.
    close(catrom2(x)[0, 0, 1, 3:11] * 128, expected)
    c = torch.tensor([.2, .4, .8], device=device)[None, :, None, None].expand(1, 3, 4, 4)
    base = catrom2(c)
    close(base, c[:, :, :1, :1].expand(1, 3, 8, 8))
    pixels = rgba8(base, luma(base))
    assert np.all(pixels == [51, 102, 204, 255])


def field_crops(device):
    from crop_motion import crop_cells, expand_cells, tiles_for
    from torch.nn import functional as F

    for h in (540, 720):
        w = h * 16 // 9
        stride = 1 if h == 540 else 2
        points = [[0, 0], [w - 80, h - 80]]
        points.extend([160 + i, 96 + j] for i in range(0, 4, stride) for j in range(0, 4, stride))
        _, offsets, _ = tiles_for(np.array(points), 80)
        # The two transitions must stay distinct under the gather.
        field = torch.randn(2, 2, h // 4, w // 4, device=device)
        raw = field.permute(0, 2, 3, 1).cpu().numpy()
        tiles = np.stack([crop_cells(f, points) for f in raw], axis=1)
        for high in (True, False):
            step = (4 * 1080 // h) if high else 4
            whole = F.interpolate(field, scale_factor=step, mode="bilinear", align_corners=False)
            direct = expand_cells(torch.from_numpy(tiles).to(device),
                                  torch.from_numpy(offsets), h, output=high)
            for i, (x, y) in enumerate(points):
                expected = whole[:, :, y * step // 4:(y + 80) * step // 4, x * step // 4:(x + 80) * step // 4]
                close(direct[i], expected, atol=1.5e-4 if step == 6 else 2.e-6)


def stable_feedback(device):
    from zsr_guard import advance, anchor

    current = torch.rand((1, 3, 8, 12), device=device)
    old = torch.rand((1, 1, 16, 24), device=device)
    y = luma(current)
    field = torch.zeros((1, 2, 2, 3), device=device)
    valid = torch.rand_like(y)
    # Stand-in with independently observable history and confidence.
    def net(_, history, confidence):
        return history * .5 + torch.nn.functional.interpolate(confidence, scale_factor=2)

    def step(prior):
        controls = anchor(current, prior, field, y)
        return advance(net, y, old + .5, valid, old, controls)

    close(step(current), old)
    start = torch.nn.functional.interpolate(y, scale_factor=2, mode="bicubic", align_corners=False)
    close(step(current + .01), start * .5)
    # An isolated changed input reopens its 3×3 neighborhood only.
    prior = current.clone()
    prior[0, 1, 3, 4] += 1 / 255
    expect = old.clone()
    expect[:, :, 4:10, 6:12] = start[:, :, 4:10, 6:12] * .5
    close(step(prior), expect)
    field[:, 1] = -.31
    close(step(current + .01), net(y, old + .5, valid))
    field[:, 1] = (.029 + .31) / 2
    close(step(current + .01), net(y, (old + .5 + start) / 2, valid / 2))
    close(step(current), old)


def training(device):
    from center_loss import block_average, center, loss, validation_sums
    from synthetic import clips, datasets

    seq = clips(batch=2, device=device)
    data = dict(datasets(*(x.cpu().numpy() for x in seq)))
    for key in ("hi", "lo"):
        central = data["48"][key]
        assert np.array_equal(central, data["s"][key].reshape(central.shape))
    assert np.array_equal(data["48"]["flow"], data["80"]["flow"][..., 16:64, 16:64])
    assert not data["80"]["flow"][:, 0].any()

    widths = torch.arange(48, device=device).float().view(1, 1, 1, 1, 48)
    blocked = block_average(widths.expand(1, 2, 2, 48, 48), 20)
    assert (blocked[..., :20] == 9.5).all()
    assert (blocked[..., 20:40] == 29.5).all()
    assert (blocked[..., 40:] == 43.5).all()

    flow = torch.zeros((1, 4, 2, 80, 80), device=device)
    flow[:, 1:, 0] = -12
    ref = torch.zeros((1, 4, 1, 160, 160), device=device)
    pred = ref.clone()
    pred[:, 0] = .5
    pred[:, 2:] = .25
    assert center(pred, 96).shape[-2:] == (96, 96)
    for size, expected in ((80, 88), (48, 68)):
        out = center(pred, size * 2)
        gt = center(ref, size * 2)
        vec = center(flow, size)
        vals = validation_sums(out, gt, vec)
        assert vals["pixels"] == vals["eligible"] == 2 * 88 ** 2
        assert vals["valid"] == 2 * expected * 88
        assert vals["squared"] == vals["pixels"] * .25 ** 2
        assert abs(vals["change"] / vals["valid"] - .125) < 1.e-6
        vec = vec + 1000
        close(loss(out, gt, vec), center(out, 96).abs().mean())


def external(kit, device):
    cls, pin = kit_model(kit)
    print("External source SHA-256", pin)
    with TemporaryDirectory() as tmp:
        for d in (8, 16):
            net = cls(d=d, m=4)
            temporal = cls(d=d, m=4, temporal=True)
            with torch.no_grad():
                net.upsample.weight.normal_(std=.01)
            temporal.load_spatial(net.state_dict())
            y = torch.rand((1, 1, 12, 24), device=device)
            expected = net.to(device)(y)
            for name, original in (("spatial", net), ("recurrent", temporal)):
                path = Path(tmp) / f"{d}-{name}.npz"
                state = {k.replace(".", "_"): v.detach().cpu().numpy()
                         for k, v in original.state_dict().items()}
                np.savez(path, **state)
                loaded, config = load_net(cls, path, device)
                assert config["width"] == d and config["mapping"] == 4
                assert config["recurrent"] == (name == "recurrent")
                close(loaded(y), expected)
                if config["recurrent"]:
                    close(loaded(y, torch.randn_like(expected), torch.ones_like(y)), expected)
                state["upsample_bias"][0] = np.nan
                np.savez(path, **state)
                try:
                    load_net(cls, path, device)
                except ValueError:
                    pass
                else:
                    raise AssertionError("accepted a non-finite coefficient")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--kit", type=Path)
    ap.add_argument("--device", default="cpu")
    args = ap.parse_args()
    torch.manual_seed(17)
    torch.set_num_threads(1)
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cuda.matmul.allow_tf32 = False
    with torch.inference_mode():
        motion(args.device)
        field_crops(args.device)
        metrics(args.device)
        chroma(args.device)
        stable_feedback(args.device)
        training(args.device)
        if args.kit:
            external(args.kit, args.device)
    print("Comparison checks passed on", args.device)
