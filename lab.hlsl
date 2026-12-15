// The test world (ray traced, so the true picture is known), the motion estimated from the pictures alone, and the plain upscalers.
// Beside this file at run time: AMD's FSR 1 headers (ffx_a.h, ffx_fsr1.h), SMAA.hlsl (Jimenez et al., MIT) and sgsr1.h (Qualcomm's
// Snapdragon GSR 1 as DroidDeck compiles it, ported to HLSL, BSD-3-Clause). None of them belongs in the repository.
cbuffer C : register(b0) {
    float3 cam; float time;
    float3 fwd; float tan_half;
    float3 rgt; float aspect;
    float3 up; float lod_height;         // the resolution whose texture detail is drawn (a game's mip choice)
    float3 cam0; uint spp;
    float3 fwd0; uint level;
    float3 rgt0; uint flags;             // 1 draw the HUD, 2 (Camera) a pixel may also stay where it was, 4 add the cart and the turning sign,
                                         // 8 (Camera) a pixel that has not changed while the camera moved stays where it was (still_here),
                                         // 16 (Render) this is the true picture: its alpha carries what the scores need
    float3 up0; float knob;              // Wrong: the error's size; Camera: the wide fit; GSR: its sharpness; RCAS: its strength
    float2 res; float2 shift;            // the sample's place in the pixel, from its middle
    float4 hom0, hom1, hom2;             // where the camera's movement puts each pixel in the frame before (8 numbers, 3 more with the game's depth)
    float dt; float3 pad_;               // lab frames since the frame before (live.cpp's real-time steps; 0, as lab.cpp leaves it, means 1)
};
float step_() { return dt > 0 ? dt : 1; }
SamplerState lin : register(s0);
SamplerState pnt : register(s1);

// ---- the world ----
float h1(float2 p) { p = frac(p * float2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return frac((p.x + p.y) * p.x * 7.31 + p.y); }
float2 h2(float2 p) { return float2(h1(p), h1(p + 71.7)); }
float noise(float2 p) {
    float2 i = floor(p), f = frac(p);
    f = f * f * (3 - 2 * f);
    return lerp(lerp(h1(i), h1(i + float2(1, 0)), f.x), lerp(h1(i + float2(0, 1)), h1(i + 1), f.x), f.y);
}
float fbm(float2 p, float foot) {        // detail finer than the footprint is left out, as mip maps do
    float a = 0.5, s = 0;
    for (int i = 0; i < 8; ++i) {
        s += a * lerp(0.5, noise(p), saturate(2 - 4 * foot));
        p = p * 2.03 + 17.1; foot *= 2.03; a *= 0.62;
    }
    return s;
}
float stripe(float d, float w, float foot) { return saturate((d - w) / max(foot, 1e-5) + 0.5); }

struct Hit { float t; float3 n; int id; float2 uv; float3 v; };   // v: metres moved since the frame before

void box(float3 o, float3 d, float3 c, float3 h, int id, float3 v, inout Hit r) {
    float3 m = 1 / d, n = m * (o - c), k = abs(m) * h, a = -n - k, b = -n + k;
    float t0 = max(max(a.x, a.y), a.z), t1 = min(min(b.x, b.y), b.z);
    if (t0 > t1 || t0 < 0.01 || t0 > r.t) return;
    r.t = t0; r.id = id; r.v = v;
    r.n = -sign(d) * step(a.yzx, a.xyz) * step(a.zxy, a.xyz);
    float3 p = o + d * t0 - c;
    r.uv = abs(r.n.x) > 0.5 ? p.zy : abs(r.n.y) > 0.5 ? p.xz : p.xy;
}
float3 turn_y(float3 p, float a) { float s, c; sincos(a, s, c); return float3(p.x * c + p.z * s, p.y, -p.x * s + p.z * c); }
static const float3 SIGN_AT = float3(2.6, 2.3, 11.0);
static const float SIGN_TURN = 0.06;     // radians a frame
void turning_sign(float3 o, float3 d, inout Hit r) {
    const float a = SIGN_TURN * time, before = r.t;
    float3 lo = turn_y(o - SIGN_AT, -a), ld = turn_y(d, -a);
    box(lo, ld, 0, float3(0.95, 0.55, 0.05), 9, 0, r);
    if (r.t < before) { float3 q = lo + ld * r.t; r.n = turn_y(r.n, a); r.v = turn_y(q, a) - turn_y(q, a - SIGN_TURN * step_()); }
}
float leaf(float2 uv) {                    // the leaf's shade, or -1 between the leaves
    float2 c = floor(uv * 16), f = frac(uv * 16);
    float shade = -1;
    [unroll(9)] for (int i = 0; i < 9; ++i) {
        float2 k = float2(i % 3, i / 3) - 1, r = h2(c + k);
        float2 q = f - k - r;
        float a = r.x * 6.283, s, co; sincos(a, s, co);
        q = float2(q.x * co - q.y * s, q.x * s + q.y * co) / float2(0.95, 0.36);
        bool in_ = h1(c + k + 5.5) < 0.62 && dot(q, q) < 0.42;
        shade = in_ ? r.y * 0.7 + 0.3 * saturate(1 - abs(q.y) * 6) : shade;
    }
    return shade;
}
Hit trace(float3 o, float3 d, float tmax) {
    Hit r; r.t = tmax; r.n = float3(0, 1, 0); r.id = -1; r.uv = 0; r.v = 0;
    if (d.y < 0) { float t = -o.y / d.y; if (t < r.t) { r.t = t; r.id = 0; r.uv = (o + d * t).xz; } }
    box(o, d, float3(-7, 4, 14), float3(3, 4, 5), 1, 0, r);
    box(o, d, float3(6.5, 3, 17), float3(3.5, 3, 4), 1, 0, r);
    box(o, d, float3(0.5, 6, 34), float3(9, 6, 3), 1, 0, r);
    int i;
    for (i = 0; i < 5; ++i) box(o, d, float3(-3.4 + (i & 1) * 6.6, 2.5, 5 + 4.5 * i), float3(0.05, 2.5, 0.05), 2, 0, r);
    for (i = 0; i < 4; ++i) box(o, d, float3(-0.1, 4.2 + 0.22 * i, 12 + 3 * i), float3(9, 0.012, 0.012), 3, 0, r);
    float3 walk = float3(-2.2 + 0.025 * time, 0.9, 7.5);
    box(o, d, walk, float3(0.28, 0.5, 0.18), 6, float3(0.025 * step_(), 0, 0), r);
    box(o, d, walk + float3(0, 0.72, 0), float3(0.16, 0.2, 0.16), 7, float3(0.025 * step_(), 0, 0), r);
    if (flags & 4) {                     // a cart that crosses fast (9 px a frame at 1080p) and a sign that turns about its upright
        box(o, d, float3(-3.0 + 0.09 * time, 0.45, 9.5), float3(0.6, 0.42, 0.32), 8, float3(0.09 * step_(), 0, 0), r);
        turning_sign(o, d, r);
    }
    float t = (6.2 - o.z) / d.z;          // a wire fence
    if (t > 0.01 && t < r.t) {
        float2 p = (o + d * t).xy, q = frac(float2(p.x + p.y, p.x - p.y) / 0.085) * 0.085;
        if (p.x > 1.1 && p.x < 4.6 && p.y < 1.5 && p.y > 0 && (min(q.x, q.y) < 0.006 || p.y > 1.46)) { r.t = t; r.id = 3; r.n = float3(0, 0, -1); r.uv = p; r.v = 0; }
    }
    for (i = 0; i < 4; ++i) {             // bushes
        t = (6.8 + 0.35 * i - o.z) / d.z;
        if (t > 0.01 && t < r.t) {
            float2 p = (o + d * t).xy;
            float edge = 1.15 + 0.5 * noise(p.xx * 2.3 + i * 9) + 0.15 * i;
            float s = leaf(p + i * 3.7);
            if (p.x < -1.7 - 0.2 * i && p.x > -6 && p.y < edge && s >= 0) { r.t = t; r.id = 5; r.n = normalize(float3(s - 0.5, 0.6, -0.8)); r.uv = p + i * 3.7; r.v = 0; }
        }
    }
    return r;
}
float glyph(float2 p) {                   // text-like marks on a sign
    float2 c = floor(p / float2(6, 9)), f = floor(p - c * float2(6, 9));
    return f.x < 5 && f.y < 7 && f.x >= 0 && f.y >= 0 ? step(0.48, h1(c * 31 + f)) : 0;
}
float3 color(float3 o, float3 d, Hit r) {
    if (r.id < 0) { float s = saturate(d.y / length(d)); return lerp(float3(0.72, 0.80, 0.88), float3(0.28, 0.46, 0.75), s) + 0.16 * smoothstep(0.5, 0.8, fbm(d.xz / (d.y + 0.15) * 1.5, 0.01)); }
    float foot = r.t * 2 * tan_half / lod_height, a;
    float3 c;
    float2 u = r.uv;
    if (r.id == 0) {
        foot /= max(0.12, abs(normalize(d).y) * 1.6);
        float2 k = float2(u.x, u.y + 0.25 * fmod(abs(floor(u.x / 0.5)), 2)) / 0.5, f = abs(frac(k) - 0.5) * 0.5;
        a = stripe(0.25 - max(f.x, f.y), 0.012, foot);
        c = lerp(0.16, lerp(0.34, 0.62, fbm(u * 9, foot * 9)) * (0.85 + 0.3 * h1(floor(k))), a) * float3(1.02, 0.98, 0.92);
    } else if (r.id == 1) {
        float row = floor(u.y / 0.075);
        float2 f = frac(float2(u.x / 0.22 + 0.5 * fmod(abs(row), 2), u.y / 0.075));
        float m = min(stripe(min(f.x, 1 - f.x) * 0.22, 0.005, foot), stripe(min(f.y, 1 - f.y) * 0.075, 0.005, foot));
        c = lerp(float3(0.62, 0.60, 0.56), float3(0.55, 0.28, 0.20) * (0.75 + 0.5 * h1(float2(floor(u.x / 0.22 + 0.5 * fmod(abs(row), 2)), row))), lerp(m, 0.8, saturate(foot * 18 - 0.4))) * (0.8 + 0.4 * fbm(u * 14, foot * 14));
        float2 w = abs(frac(u / float2(1.6, 2)) - 0.5) * float2(1.6, 2);
        if (w.x < 0.45 && w.y < 0.6) { c = float3(0.10, 0.13, 0.18) + 0.25 * noise(u * 2); if (w.x > 0.40 || w.y > 0.55 || w.x < 0.02 || abs(w.y - 0.2) < 0.015) c = 0.86; }
        if (r.n.z < -0.5 && abs(u.x) < 2.2 && u.y > -1.45 && u.y < -0.75) c = lerp(float3(0.93, 0.90, 0.78), float3(0.10, 0.10, 0.28), glyph(float2(u.x, -u.y) * 42));
    } else if (r.id == 2) c = 0.30 + 0.12 * fbm(u * 30, foot * 30);
    else if (r.id == 3) c = 0.22;
    else if (r.id == 5) { float s = leaf(u); c = lerp(float3(0.10, 0.22, 0.06), float3(0.42, 0.56, 0.16), s); }
    else if (r.id == 6) c = lerp(float3(0.15, 0.2, 0.5), float3(0.8, 0.75, 0.6), step(0.5, frac(u.y * 9))) * (0.8 + 0.4 * fbm(u * 40, foot * 40));
    else if (r.id == 8) {                 // the cart: red with white diagonal stripes and a line of lettering
        c = lerp(0.92, float3(0.70, 0.12, 0.10), stripe(abs(frac((u.x + u.y) * 2.5) - 0.5) * 0.4, 0.035, foot));
        if (abs(r.n.z) > 0.5 && abs(u.y + 0.18) < 0.07 && abs(u.x) < 0.5) c = lerp(float3(0.95, 0.92, 0.80), float3(0.05, 0.05, 0.08), glyph(float2(u.x, -u.y) * 70 + 9));
    } else if (r.id == 9) {               // the turning sign: small dark lettering on a pale board with a yellow rim
        float2 w = abs(u);
        c = w.x > 0.88 || w.y > 0.48 ? float3(0.85, 0.65, 0.10) : lerp(float3(0.95, 0.95, 0.90), float3(0.08, 0.10, 0.30), glyph(float2(u.x, -u.y) * 60 + 40));
    }
    else c = float3(0.85, 0.62, 0.48) * (0.85 + 0.3 * fbm(u * 25, foot * 25));
    const float3 sun = normalize(float3(-0.5, 0.8, -0.45));
    float3 p = o + d * r.t + r.n * 0.004;
    float lit = saturate(dot(r.n, sun));
    if (lit > 0) lit *= trace(p, sun, 60).id < 0;
    return c * (0.42 + 0.25 * r.n.y * 0.5 + 0.85 * lit);
}
float3 ray(float2 px) { float2 n = (px / res * 2 - 1) * float2(aspect, -1) * tan_half; return fwd + rgt * n.x + up * n.y; }

// ---- the HUD: drawn over the finished picture at the picture's own size, as a game draws it, in units of a 1080p screen ----
bool ink(float2 q) {                      // three lines of small text: 5x7 dots of 2 units, 12 units a character, 22 a line
    float2 cell = floor(q / float2(12, 22)), f = q - cell * float2(12, 22), dot_ = floor(f / 2);
    return all(cell >= 0) && cell.x < 32 && cell.y < 3 && h1(cell * 7 + 3) > 0.15 && dot_.x < 5 && dot_.y < 7 && h1(cell * 31 + dot_ + 0.5) > 0.48;
}
static const uint SEG[10] = {0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F};
bool segment(uint n, float2 p) {          // a seven-segment digit 48 x 80 units, strokes 8 units wide
    uint m = SEG[n % 10];
    bool row = p.x > 6 && p.x < 42, top = p.y > 6 && p.y < 38, low = p.y > 42 && p.y < 74;
    return ((m & 1) && abs(p.y - 4) < 4 && row) || ((m & 2) && abs(p.x - 44) < 4 && top) || ((m & 4) && abs(p.x - 44) < 4 && low) ||
           ((m & 8) && abs(p.y - 76) < 4 && row) || ((m & 16) && abs(p.x - 4) < 4 && low) || ((m & 32) && abs(p.x - 4) < 4 && top) ||
           ((m & 64) && abs(p.y - 40) < 4 && row);
}
float4 hud_at(float2 q) {                 // colour and coverage at one point; later elements cover earlier ones
    float4 o = 0;
    if (q.x > 660 && q.x < 1260 && q.y > 28 && q.y < 64) {          // a compass: dark glass whose ticks scroll with the camera's heading
        o = float4(0, 0, 0, 0.45);
        float x = q.x - 960 + atan2(fwd.x, fwd.z) * 900, k30 = abs(frac(x / 30 + 0.5) - 0.5) * 30, k90 = abs(frac(x / 90 + 0.5) - 0.5) * 90;
        if ((k30 < 1.0 && q.y > 46) || (k90 < 1.5 && q.y > 36)) o = float4(0.95, 0.95, 0.85, 0.95);
        if (abs(q.x - 960) < 1.0 && q.y < 40) o = float4(1, 0.8, 0.2, 1);
    }
    if (q.x > 58 && q.x < 422 && q.y > 48 && q.y < 76) {            // a health bar: light frame, hatched red fill to 70 %
        if (q.x < 60 || q.x > 420 || q.y < 50 || q.y > 74) o = float4(0.9, 0.9, 0.9, 1);
        else if (q.x < 312) o = float4(lerp(float3(0.78, 0.10, 0.08), float3(0.98, 0.45, 0.25), (q.x - 60) / 252) + (abs(frac((q.x + q.y) / 7) - 0.5) * 7 < 1.0 ? 0.12 : 0), 0.9);
        else o = float4(0.12, 0.12, 0.12, 0.6);
    }
    float2 cr = abs(q - float2(960, 540));                          // a crosshair, 2 units wide, with a dark rim
    float lo = min(cr.x, cr.y), hi = max(cr.x, cr.y);
    if (lo < 2 && hi > 5 && hi < 21) o = float4(0.05, 0.05, 0.05, 0.8);
    if (lo < 1 && hi > 6 && hi < 20) o = 1;
    float2 tq = q - float2(60, 920);                                 // small white text with a dark outline
    if (tq.x > -4 && tq.x < 390 && tq.y > -4 && tq.y < 70) {
        bool near_ = false;
        for (int i = 0; i < 8; ++i) { float a = i * 0.785398; near_ = near_ || ink(tq + 1.5 * float2(cos(a), sin(a))); }
        if (near_) o = float4(0.04, 0.04, 0.04, 0.85);
        if (ink(tq)) o = float4(0.96, 0.96, 0.92, 1);
    }
    uint left = 30 - uint(time / 6);                                // a counter that ticks down every 6 frames
    float2 dq = q - float2(1700, 950);
    if (dq.y >= 0 && dq.y < 80 && ((dq.x >= 0 && dq.x < 48 && segment(left / 10, dq)) || (dq.x >= 60 && dq.x < 108 && segment(left, dq - float2(60, 0))))) o = float4(1, 1, 1, 0.9);
    return o;
}
float4 hud(float2 mid) {                  // 16 points a pixel, as a game's filtered fonts and shapes would give
    float4 acc = 0;
    for (int j = 0; j < 4; ++j) for (int i = 0; i < 4; ++i) { float4 h = hud_at((mid + (float2(i, j) + 0.5) / 4 - 0.5) * (1080 / res.y)); acc += float4(h.rgb * h.a, h.a); }
    acc /= 16;
    return acc.a > 0 ? float4(acc.rgb / acc.a, acc.a) : 0;
}

RWTexture2D<unorm float4> out_color : register(u0);
RWTexture2D<float2> out_motion : register(u1);
RWTexture2D<float> out_depth : register(u2);

[numthreads(8, 8, 1)] void Render(uint3 id : SV_DispatchThreadID) {
    float3 sum = 0;
    bool moving = false;
    float2 mid = float2(id.xy) + 0.5;
    uint side = (uint)(sqrt((float)spp) + 0.5);
    [loop] for (uint i = 0; i < spp; ++i) {
        float2 s = spp == 1 ? shift : (float2(i % side, i / side) + 0.5) / side - 0.5;
        float3 d = ray(mid + s);
        Hit h = trace(cam, d, 200);
        sum += saturate(color(cam, d, h));
        moving = moving || h.id >= 6;
    }
    float3 g = pow(sum / spp, 1 / 2.2);
    float4 hd = 0;
    if (flags & 1) { hd = hud(mid); g = lerp(g, hd.rgb, hd.a); }
    // the true picture carries in its alpha what the scores need: bit 0 something that moves by itself is here, bits 1 to 7 the HUD's coverage
    const bool truth_ = flags & 16;
    out_color[id.xy] = float4(g, truth_ ? (float(moving) + 2 * round(hd.a * 127)) / 255 : 1);
    if (!truth_) {                        // motion and depth as a game hands them over: of the sample that was drawn (the HUD stands still)
        float3 d = ray(mid + shift);
        Hit r = trace(cam, d, 200);
        float3 q = cam + d * r.t - r.v - cam0;
        float z = dot(q, fwd0);
        float2 n = float2(dot(q, rgt0) / aspect, -dot(q, up0)) / (z * tan_half);
        out_motion[id.xy] = hd.a > 0.5 ? 0 : (n * 0.5 + 0.5) * res - (mid + shift);
        out_depth[id.xy] = saturate(0.05 / r.t);
    }
}

// ---- motion from the pictures alone: a pyramid, the best of the neighbours' guesses, then Lucas-Kanade ----
Texture2D<float4> src : register(t0);
Texture2D<float> cur : register(t1);
Texture2D<float> prv : register(t2);
Texture2D<float2> coarse : register(t3);
Texture2D<float> dep : register(t4);
RWTexture2D<float> out_gray : register(u3);

[numthreads(8, 8, 1)] void Gray(uint3 id : SV_DispatchThreadID) { out_gray[id.xy] = dot(src[id.xy].rgb, float3(0.299, 0.587, 0.114)); }
[numthreads(8, 8, 1)] void Shrink(uint3 id : SV_DispatchThreadID) {
    float2 n; out_gray.GetDimensions(n.x, n.y);
    float2 uv = (id.xy + 0.5) / n, e = 0.5 / n;
    out_gray[id.xy] = 0.25 * (cur.SampleLevel(lin, uv + e * float2(0.6, 0.6), 0) + cur.SampleLevel(lin, uv + e * float2(-0.6, 0.6), 0) + cur.SampleLevel(lin, uv + e * float2(0.6, -0.6), 0) + cur.SampleLevel(lin, uv + e * float2(-0.6, -0.6), 0));
}
float cost(int2 p, float2 f, float2 n) {
    float s = 0;
    for (int y = -2; y <= 2; ++y) for (int x = -2; x <= 2; ++x) s += abs(cur[clamp(p + int2(x, y), 0, int2(n) - 1)] - prv.SampleLevel(lin, (p + int2(x, y) + 0.5 + f) / n, 0));
    return s;
}
// Wide rotations can move a feature out of the coarsest search window.
// Match just one 5x5 patch per ~8x8 region of the 1/16 image. Lanes in
// each group divide a 49x49 search, then agree on a single proposal.
groupshared float3 wideMatch[64];
[numthreads(8, 8, 1)]
void WideSeeds(uint3 group : SV_GroupID, uint lane : SV_GroupIndex) {
    uint2 size; cur.GetDimensions(size.x, size.y);
    int2 grid = int2(size / 8);
    int2 p = int2((float2(group.xy) + 0.5) * float2(size) / grid);
    int2 last = int2(size) - 1;
    float3 best = float3(0, 0, 1e6);
    [loop] for (int i = int(lane); i < 49 * 49; i += 64) {
        int2 delta = int2(i % 49, i / 49) - 24;
        int2 dest = p + delta;
        if (any(dest < 0) || any(dest > last)) continue;
        float err = 0;
        [unroll] for (int y = -2; y <= 2; ++y) [unroll] for (int x = -2; x <= 2; ++x) {
            int2 tap = int2(x, y);
            err += abs(cur[clamp(p + tap, 0, last)] - prv[clamp(dest + tap, 0, last)]);
        }
        err += .0005 * length(float2(delta));
        if (err < best.z) best = float3(delta, err);
    }
    wideMatch[lane] = best;
    [unroll] for (int gap = 32; gap > 0; gap /= 2) {
        GroupMemoryBarrierWithGroupSync();
        [branch] if (lane < gap) {
            float3 other = wideMatch[lane + gap];
            if (other.z < wideMatch[lane].z) wideMatch[lane] = other;
        }
    }
    GroupMemoryBarrierWithGroupSync();
    if (!lane) out_motion[group.xy] = wideMatch[0].xy;
}

// Only WideFlow consumes these proposals. Re-score on the local patch
// with a margin against displacing an already good short match.
Texture2D<float2> wideSeeds : register(t6);
void flowAt(uint2 dst, int2 p, bool wide) {
    float2 n; cur.GetDimensions(n.x, n.y);
    float2 best = 0, uv = (p + 0.5) / n, e = 2 / n;
    float c = cost(p, 0, n);
    if (level > 0) for (int i = 0; i < 9; ++i) {
        float2 f = 2 * coarse.SampleLevel(lin, uv + e * 1.5 * float2(i % 3 - 1, i / 3 - 1), 0);
        float k = cost(p, f, n) + 0.002 * length(f - best);
        if (k < c) { c = k; best = f; }
    }
    [branch] if (wide && c > .12) {
        int2 grid = int2(n) / 8;
        float2 at = uv * grid - .5;
        int2 nearest = int2(floor(at + .5));
        float score = c;
        [loop] for (int i = 0; i < 8; ++i) {
            int2 cell = i < 4 ? int2(floor(at)) + int2(i % 2, i / 2)
                              : nearest + int2((i & 1) ? 2 : -2, (i & 2) ? 2 : -2);
            float2 v = wideSeeds[clamp(cell, 0, grid - 1)];
            float candidate = cost(p, v, n) + .0005 * length(v) + .07;
            if (candidate < score) { best = v; score = candidate; }
        }
        if (score < c) c = cost(p, best, n);
    }
    [loop] for (int it = 0; it < 4; ++it) {
        float3 a = 0; float2 b = 0;
        for (int y = -3; y <= 3; ++y) for (int x = -3; x <= 3; ++x) {
            float2 q = (p + int2(x, y) + 0.5 + best) / n;
            float g = exp(-0.12 * (x * x + y * y)), v = prv.SampleLevel(lin, q, 0);
            float2 d = 0.5 * float2(prv.SampleLevel(lin, q + float2(1, 0) / n, 0) - prv.SampleLevel(lin, q - float2(1, 0) / n, 0), prv.SampleLevel(lin, q + float2(0, 1) / n, 0) - prv.SampleLevel(lin, q - float2(0, 1) / n, 0));
            float r = cur[clamp(p + int2(x, y), 0, int2(n) - 1)] - v;
            a += g * float3(d.x * d.x, d.x * d.y, d.y * d.y); b += g * d * r;
        }
        a.xz += 1e-4;
        float2 s = float2(a.z * b.x - a.y * b.y, a.x * b.y - a.y * b.x) / max(a.x * a.z - a.y * a.y, 1e-9);
        s = clamp(s, -1, 1);
        float k = cost(p, best + s, n);
        if (k >= c) break;
        c = k; best += s;
    }
    out_motion[dst] = best;
}
[numthreads(8, 8, 1)] void Flow(uint3 id : SV_DispatchThreadID) {
    // Level 2 keeps half-image units, with one sample per 2x2 cell.
    // The history fit consumes exactly one vector per 4x4 source cell.
    flowAt(id.xy, int2(id.xy) * (level == 2 ? 2 : 1), false);
}
[numthreads(8, 8, 1)] void WideFlow(uint3 id : SV_DispatchThreadID) {
    flowAt(id.xy, int2(id.xy), true);
}
[numthreads(8, 8, 1)] void Median(uint3 id : SV_DispatchThreadID) {
    float2 n; coarse.GetDimensions(n.x, n.y);
    float2 v[9]; float bs = 1e9; int bi = 4, i;
    for (i = 0; i < 9; ++i) v[i] = coarse[clamp(int2(id.xy) + int2(i % 3 - 1, i / 3 - 1), 0, int2(n) - 1)];
    for (i = 0; i < 9; ++i) { float s = 0; for (int j = 0; j < 9; ++j) s += length(v[i] - v[j]); if (s < bs) { bs = s; bi = i; } }
    out_motion[id.xy] = v[bi];
}
float2 turned(float2 p, float2 n) {                // the camera model's motion at this pixel
    float2 c = n / 2, q = (p + 0.5 - c) / c.x;
    float z = dep[p] * 20, d = hom1.z * q.x + hom1.w * q.y + 1 + hom2.z * z;
    return (float2(hom0.x * q.x + hom0.y * q.y + hom0.z, hom0.w * q.x + hom1.x * q.y + hom1.y) + hom2.xy * z) / d * c.x - (p + 0.5 - c);
}
// 1 where a pixel stands still while the camera's motion m would have changed it: one pixel, as a HUD's letters are thinner than a window
float still_here(int2 p, float2 m, float2 n) {
    float c = cur[p], s0 = abs(c - prv[p]), sm = abs(c - prv.SampleLevel(lin, (p + 0.5 + m) / n, 0));
    return s0 < 0.01 && sm > 4 * s0 + 0.04 ? 1.0 : 0.0;
}
float wide(int2 p, float2 f, float2 n) {
    float s = 0;
    for (int y = -4; y <= 4; ++y) for (int x = -4; x <= 4; ++x) s += abs(cur[clamp(p + int2(x, y), 0, int2(n) - 1)] - prv.SampleLevel(lin, (p + int2(x, y) + 0.5 + f) / n, 0));
    return s;
}
// the camera model, unless the picture clearly says otherwise here (the flow's guess, or with flag 2 also standing still, as a HUD
// does); then, with a knob above 0, a fit in a wide window that does not stray without reason
[numthreads(8, 8, 1)] void Camera(uint3 id : SV_DispatchThreadID) {
    float2 n; cur.GetDimensions(n.x, n.y);
    int2 p = id.xy;
    float2 best = turned(p, n), f = coarse[p];
    float bc = wide(p, best, n), k = wide(p, f, n);
    if (k < 0.5 * bc - 0.5) { best = f; bc = k; }
    if (flags & 2) { k = wide(p, 0, n); if (k < 0.5 * bc - 0.5) best = 0; }
    if ((flags & 8) && still_here(p, best, n) > 0) best = 0;
    const float2 start = best;
    [loop] for (int it = 0; it < 3 && knob > 0; ++it) {
        float3 a = 0; float2 b = 0;
        for (int y = -7; y <= 7; ++y) for (int x = -7; x <= 7; ++x) {
            float2 q = (p + int2(x, y) + 0.5 + best) / n;
            float v = prv.SampleLevel(lin, q, 0);
            float2 d = 0.5 * float2(prv.SampleLevel(lin, q + float2(1, 0) / n, 0) - prv.SampleLevel(lin, q - float2(1, 0) / n, 0), prv.SampleLevel(lin, q + float2(0, 1) / n, 0) - prv.SampleLevel(lin, q - float2(0, 1) / n, 0));
            float r = cur[clamp(p + int2(x, y), 0, int2(n) - 1)] - v, g = exp(-0.025 * (x * x + y * y)) / (1 + r * r * 150);
            a += g * float3(d.x * d.x, d.x * d.y, d.y * d.y); b += g * d * r;
        }
        a.xz += knob; b -= knob * (best - start);
        best += clamp(float2(a.z * b.x - a.y * b.y, a.x * b.y - a.y * b.x) / max(a.x * a.z - a.y * a.y, 1e-9), -0.5, 0.5);
    }
    out_motion[id.xy] = best;
}
// a HUD found from the pictures: how often of late a pixel did not change while the camera's motion would have changed it
// (a running share, so that chance hits in moving texture stay low; the blend counts it from 0.25 up)
Texture2D<float4> aux : register(t5);         // Still: the mask of the frame before; SMAA: the edges, then the blend weights
[numthreads(8, 8, 1)] void Still(uint3 id : SV_DispatchThreadID) {
    float2 n; cur.GetDimensions(n.x, n.y);
    int2 p = id.xy;
    out_gray[p] = 0.85 * aux[p].r + 0.15 * still_here(p, turned(p, n), n);
}
[numthreads(8, 8, 1)] void Wrong(uint3 id : SV_DispatchThreadID) {    // the true motion with a smooth error of a known size
    float2 u = (id.xy + 0.5) / 90;
    out_motion[id.xy] = coarse[id.xy] + knob * 4.1 * (float2(noise(u + time * 3.7), noise(u + 50 + time * 5.3)) - 0.5);
}
[numthreads(8, 8, 1)] void Coarse(uint3 id : SV_DispatchThreadID) {   // what a flow at a quarter of the size, rounded to a quarter pixel, would say
    float2 n; out_motion.GetDimensions(n.x, n.y);
    float2 s = 0;
    int2 b = id.xy / 4 * 4;
    for (int i = 0; i < 16; ++i) s += coarse[min(b + int2(i % 4, i / 4), int2(n) - 1)];
    out_motion[id.xy] = round(s / 16 * 4) / 4;
}

// ---- plain upscalers and antialiasing, the ones a handheld runs today ----
#ifdef ZSR_FSR1
#define A_GPU 1
#define A_HLSL 1
#include "ffx_a.h"
#define FSR_EASU_F 1
#define FSR_RCAS_F 1
AF4 FsrEasuRF(AF2 p) { return src.GatherRed(lin, p, int2(0, 0)); }
AF4 FsrEasuGF(AF2 p) { return src.GatherGreen(lin, p, int2(0, 0)); }
AF4 FsrEasuBF(AF2 p) { return src.GatherBlue(lin, p, int2(0, 0)); }
AF4 FsrRcasLoadF(ASU2 p) { return src.Load(int3(p, 0)); }
void FsrRcasInputF(inout AF1 r, inout AF1 g, inout AF1 b) {}
#include "ffx_fsr1.h"
[numthreads(8, 8, 1)] void Easu(uint3 id : SV_DispatchThreadID) {
    float2 a, b; src.GetDimensions(a.x, a.y); out_color.GetDimensions(b.x, b.y);
    AU4 c0, c1, c2, c3;
    FsrEasuCon(c0, c1, c2, c3, a.x, a.y, a.x, a.y, b.x, b.y);
    AF3 c; FsrEasuF(c, id.xy, c0, c1, c2, c3);
    out_color[id.xy] = float4(c, 1);
}
[numthreads(8, 8, 1)] void Rcas(uint3 id : SV_DispatchThreadID) {      // knob: the strength as DroidDeck passes it (its sharpness setting / 100)
    AF3 c; FsrRcasF(c.r, c.g, c.b, id.xy, AU4(asuint(knob), 0, 0, 0));
    out_color[id.xy] = float4(c, 1);
}
#endif
[numthreads(8, 8, 1)] void Cubic(uint3 id : SV_DispatchThreadID) {
    float2 a, b; src.GetDimensions(a.x, a.y); out_color.GetDimensions(b.x, b.y);
    float2 p = (id.xy + 0.5) * a / b - 0.5, f = frac(p);
    int2 i = floor(p);
    float4 s = 0; float w = 0;
    for (int y = -1; y <= 2; ++y) for (int x = -1; x <= 2; ++x) {
        float2 t = abs(f - float2(x, y)), k = t < 1 ? (1.5 * t - 2.5) * t * t + 1 : ((-0.5 * t + 2.5) * t - 4) * t + 2;
        s += k.x * k.y * src[clamp(i + int2(x, y), 0, int2(a) - 1)]; w += k.x * k.y;
    }
    out_color[id.xy] = s / w;
}
#ifdef ZSR_GSR
#include "sgsr1.h"
[numthreads(8, 8, 1)] void Gsr(uint3 id : SV_DispatchThreadID) {
    float2 a, b; src.GetDimensions(a.x, a.y); out_color.GetDimensions(b.x, b.y);
    out_color[id.xy] = float4(sgsr1(src, lin, (id.xy + 0.5) / b, float4(1 / a, a), knob, false), 1);
}
[numthreads(8, 8, 1)] void GsrQ(uint3 id : SV_DispatchThreadID) {
    float2 a, b; src.GetDimensions(a.x, a.y); out_color.GetDimensions(b.x, b.y);
    out_color[id.xy] = float4(sgsr1(src, lin, (id.xy + 0.5) / b, float4(1 / a, a), knob, true), 1);
}
#endif
#ifdef ZSR_SMAA
#define SMAA_CUSTOM_SL 1
#define SMAATexture2D(tex) Texture2D tex
#define SMAATexturePass2D(tex) tex
#define SMAASampleLevelZero(tex, coord) tex.SampleLevel(lin, coord, 0)
#define SMAASampleLevelZeroPoint(tex, coord) tex.SampleLevel(pnt, coord, 0)
#define SMAASampleLevelZeroOffset(tex, coord, offset) tex.SampleLevel(lin, coord, 0, offset)
#define SMAASample(tex, coord) tex.SampleLevel(lin, coord, 0)
#define SMAASamplePoint(tex, coord) tex.SampleLevel(pnt, coord, 0)
#define SMAASampleOffset(tex, coord, offset) tex.SampleLevel(lin, coord, 0, offset)
#define SMAA_FLATTEN [flatten]
#define SMAA_BRANCH [branch]
#define SMAAGather(tex, coord) tex.Gather(lin, coord, 0)
#define SMAA_PRESET_HIGH 1
#define SMAA_RT_METRICS float4(1.0 / res, res)
#define discard return 0                 // (a compute shader has no discard: no edge is written as zero)
#include "SMAA.hlsl"
#undef discard
#endif
Texture2D<float4> area_tex : register(t6);
Texture2D<float4> search_tex : register(t7);
RWTexture2D<unorm float4> out_aux : register(u5);
#ifdef ZSR_SMAA
[numthreads(8, 8, 1)] void SmaaEdges(uint3 id : SV_DispatchThreadID) {
    float2 uv = (id.xy + 0.5) / res; float4 off[3]; SMAAEdgeDetectionVS(uv, off);
    out_aux[id.xy] = float4(SMAALumaEdgeDetectionPS(uv, off, src), 0, 0);
}
[numthreads(8, 8, 1)] void SmaaWeights(uint3 id : SV_DispatchThreadID) {
    float2 uv = (id.xy + 0.5) / res, pix; float4 off[3]; SMAABlendingWeightCalculationVS(uv, pix, off);
    out_aux[id.xy] = SMAABlendingWeightCalculationPS(uv, pix, off, aux, area_tex, search_tex, 0);
}
[numthreads(8, 8, 1)] void SmaaBlend(uint3 id : SV_DispatchThreadID) {
    float2 uv = (id.xy + 0.5) / res; float4 off; SMAANeighborhoodBlendingVS(uv, off);
    out_color[id.xy] = float4(SMAANeighborhoodBlendingPS(uv, off, src, aux).rgb, 1);
}
#endif
