// live.cpp's passes beside the lab's world and upscalers (lab.hlsl, included): the plain filters the lab lacked, ArtCNN C4F16 as the
// Thor's mode 8 runs it (8 bits, the deployed artcnn_quant_540/720.txt numbers) and in floating point, the user's own pictures, and the
// window's picture. Registers above the lab's (t8 up, u6, b1, b2), so that no pass here shares a slot with one of lab.hlsl's.
#include "lab.hlsl"
#include "crossing.hlsl"

[numthreads(8, 8, 1)] void Bilin(uint3 id : SV_DispatchThreadID) {
    float2 b; out_color.GetDimensions(b.x, b.y);
    out_color[id.xy] = float4(src.SampleLevel(lin, (id.xy + 0.5) / b, 0).rgb, 1);
}
float mitchell1(float t) {                // Mitchell-Netravali, B = C = 1/3
    t = abs(t);
    return (t < 1 ? (7 * t - 12) * t * t + 16.0 / 3 : t < 2 ? ((-7.0 / 3 * t + 12) * t - 20) * t + 32.0 / 3 : 0) / 6;
}
[numthreads(8, 8, 1)] void Mitch(uint3 id : SV_DispatchThreadID) {   // an upscale: 4 x 4 taps, renormalised as the lab's Cubic
    float2 a, b; src.GetDimensions(a.x, a.y); out_color.GetDimensions(b.x, b.y);
    float2 p = (id.xy + 0.5) * a / b - 0.5, f = frac(p);
    int2 i = floor(p);
    float4 s = 0; float w = 0;
    for (int y = -1; y <= 2; ++y) for (int x = -1; x <= 2; ++x) {
        float k = mitchell1(f.x - x) * mitchell1(f.y - y);
        s += k * src[clamp(i + int2(x, y), 0, int2(a) - 1)]; w += k;
    }
    out_color[id.xy] = float4((s / w).rgb, 1);
}
// The user's own picture to another size: the mean of up to 8 x 8 bilinear samples over each output pixel's footprint.
[numthreads(8, 8, 1)] void Resample(uint3 id : SV_DispatchThreadID) {
    float2 a, b; src.GetDimensions(a.x, a.y); out_color.GetDimensions(b.x, b.y);
    int2 n = clamp(int2(ceil(a / b)), 1, 8);
    float3 s = 0;
    for (int y = 0; y < n.y; ++y) for (int x = 0; x < n.x; ++x) s += src.SampleLevel(lin, (id.xy + (float2(x, y) + 0.5) / n) / b, 0).rgb;
    out_color[id.xy] = float4(s / (n.x * n.y), 1);
}

// ---- ArtCNN C4F16 (Artoriuz, MIT): its seven 3 x 3 convolutions, 16 channels, as artcnn_int8.py's forward ----
// A tensor of 16 channels is a texture array of 4 slices (channel 4 s + j is slice s, component j); the brightness and the
// network's answer one slice. nq.w > 0: every tensor is snapped to its 8-bit grid (q + offset) * scale as the NPU holds it, with
// the deployed file's scale and offset; nq.w = 0: floating point, the ReLU applied (nq.z).
cbuffer NetLayer : register(b1) {
    float4 nw[576];                       // [tap 3 ky + kx][input channel][output channels / 4]
    float4 nb[4];                         // bias
    float4 nq;                            // x scale, y offset (value = (q + offset) * scale), z ReLU (floating point), w 8 bits
};
Texture2DArray<float4> nin : register(t8);
Texture2DArray<float4> nskip : register(t9);
RWTexture2DArray<float4> nout : register(u6);
float4 nn_snap(float4 y) { return nq.w > 0 ? (clamp(round(y / nq.x) - nq.y, 0, 255) + nq.y) * nq.x : y; }
float4 nn_relu(float4 y) { return nq.z > 0 ? max(y, 0) : y; }

[numthreads(8, 8, 1)] void NnLuma(uint3 id : SV_DispatchThreadID) {   // mode 8's npu_luma: BT.709 on the encoded values, 8 bits
    float y = dot(src[id.xy].rgb, float3(0.2126, 0.7152, 0.0722));
    nout[uint3(id.xy, 0)] = float4(nq.w > 0 ? round(y * 255) / 255 : y, 0, 0, 0);
}
[numthreads(8, 8, 1)] void NnConv1(uint3 id : SV_DispatchThreadID) {  // brightness -> 16 channels
    uint w, h, n; nin.GetDimensions(w, h, n);
    if (id.x >= w || id.y >= h) return;
    float4 a0 = nb[0], a1 = nb[1], a2 = nb[2], a3 = nb[3];
    [unroll] for (int t = 0; t < 9; ++t) {
        int2 p = int2(id.xy) + int2(t % 3 - 1, t / 3 - 1);
        float v = p.x >= 0 && p.y >= 0 && p.x < int(w) && p.y < int(h) ? nin.Load(int4(p, 0, 0)).x : 0;
        int k = t * 64;
        a0 += v * nw[k]; a1 += v * nw[k + 1]; a2 += v * nw[k + 2]; a3 += v * nw[k + 3];
    }
    nout[uint3(id.xy, 0)] = nn_snap(nn_relu(a0)); nout[uint3(id.xy, 1)] = nn_snap(nn_relu(a1));
    nout[uint3(id.xy, 2)] = nn_snap(nn_relu(a2)); nout[uint3(id.xy, 3)] = nn_snap(nn_relu(a3));
}
[numthreads(8, 8, 1)] void NnConv16(uint3 id : SV_DispatchThreadID) { // 16 channels -> 16
    uint w, h, n; nin.GetDimensions(w, h, n);
    if (id.x >= w || id.y >= h) return;
    float4 a0 = nb[0], a1 = nb[1], a2 = nb[2], a3 = nb[3];
    [unroll] for (int t = 0; t < 9; ++t) {
        int2 p = int2(id.xy) + int2(t % 3 - 1, t / 3 - 1);
        bool in_ = p.x >= 0 && p.y >= 0 && p.x < int(w) && p.y < int(h);
        [unroll] for (int s = 0; s < 4; ++s) {
            float4 v = in_ ? nin.Load(int4(p, s, 0)) : 0;
            [unroll] for (int j = 0; j < 4; ++j) {
                int k = (t * 16 + s * 4 + j) * 4;
                a0 += v[j] * nw[k]; a1 += v[j] * nw[k + 1]; a2 += v[j] * nw[k + 2]; a3 += v[j] * nw[k + 3];
            }
        }
    }
    nout[uint3(id.xy, 0)] = nn_snap(nn_relu(a0)); nout[uint3(id.xy, 1)] = nn_snap(nn_relu(a1));
    nout[uint3(id.xy, 2)] = nn_snap(nn_relu(a2)); nout[uint3(id.xy, 3)] = nn_snap(nn_relu(a3));
}
[numthreads(8, 8, 1)] void NnAdd(uint3 id : SV_DispatchThreadID) {    // the skip: conv2d_5 + conv2d, as Conv2D-6 reads them
    uint w, h, n; nin.GetDimensions(w, h, n);
    if (id.x >= w || id.y >= h) return;
    [unroll] for (int s = 0; s < 4; ++s) nout[uint3(id.xy, s)] = nn_snap(nin.Load(int4(id.xy, s, 0)) + nskip.Load(int4(id.xy, s, 0)));
}
[numthreads(8, 8, 1)] void NnConvOut(uint3 id : SV_DispatchThreadID) {   // 16 channels -> the answer: 2 x 2 brightness pixels a texel
    uint w, h, n; nin.GetDimensions(w, h, n);
    if (id.x >= w || id.y >= h) return;
    float4 a = nb[0];
    [unroll] for (int t = 0; t < 9; ++t) {
        int2 p = int2(id.xy) + int2(t % 3 - 1, t / 3 - 1);
        bool in_ = p.x >= 0 && p.y >= 0 && p.x < int(w) && p.y < int(h);
        [unroll] for (int s = 0; s < 4; ++s) {
            float4 v = in_ ? nin.Load(int4(p, s, 0)) : 0;
            [unroll] for (int j = 0; j < 4; ++j) a += v[j] * nw[(t * 16 + s * 4 + j) * 4];
        }
    }
    a = saturate(a);                      // the picture's brightness: 0..1 (artcnn_int8.py clips it in both kinds)
    nout[uint3(id.xy, 0)] = nq.w > 0 ? round(a * 255) / 255 : a;
}
// The GPU's last pass, mode 8's npu_up2 / npu_upm (DroidDeck's npu_upscale.frag, PASS 1 and 2): the answer's 2x brightness put in
// place at exactly twice the game's size, or brought to any other size up to that with Mitchell in gamma light (the kernel widened by
// the scale, taps outside the picture dropped and the rest renormalised); colour from Catmull-Rom of the game's picture, its own
// brightness replaced (rgb + y - Y).
static const float3 K709 = float3(0.2126, 0.7152, 0.0722);
float3 catrom(float2 at) {
    float2 size; src.GetDimensions(size.x, size.y);
    float2 p = at * size, t1 = floor(p - 0.5) + 0.5, f = p - t1;
    float2 w0 = f * (-0.5 + f * (1.0 - 0.5 * f)), w1 = 1.0 + f * f * (-2.5 + 1.5 * f), w2 = f * (0.5 + f * (2.0 - 1.5 * f)), w3 = f * f * (-0.5 + 0.5 * f);
    float2 w12 = w1 + w2, p0 = (t1 - 1.0) / size, p3 = (t1 + 2.0) / size, p12 = (t1 + w2 / w12) / size;
#define S_(x, y) src.SampleLevel(lin, float2(x, y), 0).rgb
    return (S_(p0.x, p0.y) * w0.x + S_(p12.x, p0.y) * w12.x + S_(p3.x, p0.y) * w3.x) * w0.y
         + (S_(p0.x, p12.y) * w0.x + S_(p12.x, p12.y) * w12.x + S_(p3.x, p12.y) * w3.x) * w12.y
         + (S_(p0.x, p3.y) * w0.x + S_(p12.x, p3.y) * w12.x + S_(p3.x, p3.y) * w3.x) * w3.y;
#undef S_
}
float4 mitchell4(float4 t) {
    t = abs(t);
    return (t < 1 ? (7.0 * t - 12.0) * t * t + 16.0 / 3.0 : t < 2 ? (((-7.0 / 3.0) * t + 12.0) * t - 20.0) * t + 32.0 / 3.0 : 0) / 6.0;
}
float4 inside(float4 p, float n) { return float4(p >= 0) * float4(p < n); }
float nn_y(int2 o, float2 outsize) {      // the network's brightness at output pixel o (bit 0 of nq.z: the brightness alone, a check)
    uint tw, th, tn; nin.GetDimensions(tw, th, tn);
    int2 texels = int2(tw, th);
    if (int(outsize.x) == 2 * texels.x && int(outsize.y) == 2 * texels.y) {
        float4 q = nin.Load(int4(o >> 1, 0, 0));
        return q[(o.y & 1) * 2 + (o.x & 1)];
    }
    const float4 i0 = float4(0, 1, 2, 3), i1 = float4(4, 5, 6, 7);
    float2 sc = float2(texels * 2) / outsize, s = (float2(o) + 0.5) * sc - 0.5;
    int2 first = int2(floor(ceil(s - 2.0 * sc) * 0.5));
    float2 p0 = float2(first * 2);
    float4 xa = mitchell4((p0.x + i0 - s.x) / sc.x) * inside(p0.x + i0, float(texels.x * 2)), xb = mitchell4((p0.x + i1 - s.x) / sc.x) * inside(p0.x + i1, float(texels.x * 2));
    float4 ya = mitchell4((p0.y + i0 - s.y) / sc.y) * inside(p0.y + i0, float(texels.y * 2)), yb = mitchell4((p0.y + i1 - s.y) / sc.y) * inside(p0.y + i1, float(texels.y * 2));
    int2 hi = texels - 1;
    float acc = 0;
    [unroll] for (int j = 0; j < 4; ++j) {
        float4 q0 = nin.Load(int4(clamp(first + int2(0, j), 0, hi), 0, 0)), q1 = nin.Load(int4(clamp(first + int2(1, j), 0, hi), 0, 0));
        float4 q2 = nin.Load(int4(clamp(first + int2(2, j), 0, hi), 0, 0)), q3 = nin.Load(int4(clamp(first + int2(3, j), 0, hi), 0, 0));
        float wt = j < 2 ? (j == 0 ? ya.x : ya.z) : (j == 2 ? yb.x : yb.z), wb = j < 2 ? (j == 0 ? ya.y : ya.w) : (j == 2 ? yb.y : yb.w);
        acc += (dot(float4(q0.r, q0.g, q1.r, q1.g), xa) + dot(float4(q2.r, q2.g, q3.r, q3.g), xb)) * wt
             + (dot(float4(q0.b, q0.a, q1.b, q1.a), xa) + dot(float4(q2.b, q2.a, q3.b, q3.a), xb)) * wb;
    }
    return acc / (dot(xa + xb, 1) * dot(ya + yb, 1));
}
[numthreads(8, 8, 1)] void NnLast(uint3 id : SV_DispatchThreadID) {
    float2 b; out_color.GetDimensions(b.x, b.y);
    if (id.x >= uint(b.x) || id.y >= uint(b.y)) return;
    float y = nn_y(int2(id.xy), b);
    float3 rgb = catrom((id.xy + 0.5) / b);
    out_color[id.xy] = nq.z > 0 ? float4(y, y, y, 1) : float4(saturate(rgb + (y - dot(rgb, K709))), 1);
}

// Fold a 2x2 block to one four-channel cell. The signed luma residuals
// occupy three (3x3) or four (4x4) RGBA slices, in reading order.
[numthreads(8,8,1)] void FoldY(uint3 id : SV_DispatchThreadID) {
    uint w,h,s; nout.GetDimensions(w,h,s);
    if (id.x>=w || id.y>=h) return;
    uint2 p=id.xy*2;
    float4 luma=float4(dot(src[p].rgb,K709),dot(src[p+uint2(1,0)].rgb,K709),
                       dot(src[p+uint2(0,1)].rgb,K709),dot(src[p+1].rgb,K709));
    nout[uint3(id.xy,0)]=round(luma*255)/255;
}
// Three bilinear samples on each axis. These coordinates are binary
// fractions, so rounding the sampler's interpolation weights doesn't
// move energy between output phases. The effective kernels at 1/6, 1/2
// and 1/4 are (-25,405,57,-5)/432, (-1,9,9,-1)/16 and (-9,111,29,-3)/128.
// Reverse them for 5/6 and 3/4. Clamp addressing applies to every tap.
void cellAxis(uint id, uint side, out float3 weights, out float3 pos) {
    if (side==4) {
        weights=float3(-3.,38.,-3.)/32.;
        pos=(float(id)+.5)*.5+float3(-1.,0.,1.);
        return;
    }
    uint phase=id%3;
    float3 w=float3(-5.,60.,-1.)/54.;
    weights=phase==1?float3(-1.,12.,-1.)/10.:phase==0?w.zyx:w;
    pos=float((id/3)*2+phase)+float3(-1.125,(1.-float(phase))*.375,1.125);
}
float3 directRGB(uint2 id,uint side) {
    float3 x,y,s,t;
    cellAxis(id.x,side,x,s);
    cellAxis(id.y,side,y,t);
    uint w,h; src.GetDimensions(w,h);
    s/=float(w);
    t/=float(h);
    float3 c=0;
    [unroll] for(int i=0;i<3;++i) {
        float3 row=0;
        [unroll] for(int j=0;j<3;++j)
            row+=x[j]*src.SampleLevel(lin,float2(s[j],t[i]),0).rgb;
        c+=row*y[i];
    }
    return c;
}
void directOutput(uint3 id, uint side) {
    float2 b;out_color.GetDimensions(b.x,b.y);
    if(any(id.xy>=b))return;
    uint c=id.y%side*side+id.x%side;
    float4 q=nin.Load(int4(id.xy/side,c>>2,0));
    float3 rgb = directRGB(id.xy,side);
    out_color[id.xy]=float4(saturate(rgb+q[c&3]),1);
}
[numthreads(8,8,1)] void DirectY(uint3 id : SV_DispatchThreadID) { directOutput(id,3); }
[numthreads(8,8,1)] void DirectY20(uint3 id : SV_DispatchThreadID) { directOutput(id,4); }

// ---- any single-picture network in cnn_export.py's format (ArtCNN's sizes, FSRCNNX): convolutions and adds, floating point ----
// Weights as float4 over four output channels, input and output channels padded to fours: [tap][input channel][output slice];
// then the bias and (PReLU) the slopes, one float4 a slice. One thread: one pixel's four output channels (dispatch z = slice).
cbuffer CnnOp : register(b3) {
    uint ck, ccin4, ccout4, cact;         // kernel side; input and output slices; 0 none, 1 ReLU, 2 PReLU, 3 clip via cclip
    uint cpad, cwoff, cboff, caoff;       // 1: the edge pixel repeated outside the picture (0: zeros); where its numbers start
    uint cclip, cgn, cg0, cpad3;          // 1: final output or hidden Hardtanh(0,1); CnnConvG: slices this pass, its first slice
};
StructuredBuffer<float4> cw : register(t12);
Texture2DArray<float4> ca : register(t13);
Texture2DArray<float4> cb2 : register(t14);
RWTexture2DArray<float4> cout_ : register(u7);
[numthreads(8, 8, 1)] void CnnConv(uint3 id : SV_DispatchThreadID) {
    uint w, h, n; ca.GetDimensions(w, h, n);
    if (id.x >= w || id.y >= h) return;
    const uint so = id.z;
    const int r = int(ck / 2);
    float4 acc = cw[cboff + so];
    [loop] for (uint ky = 0; ky < ck; ++ky) [loop] for (uint kx = 0; kx < ck; ++kx) {
        int2 p = int2(id.xy) + int2(int(kx) - r, int(ky) - r);
        if (cpad == 1) p = clamp(p, 0, int2(w, h) - 1);
        else if (p.x < 0 || p.y < 0 || p.x >= int(w) || p.y >= int(h)) continue;
        const uint tap = ky * ck + kx;
        [loop] for (uint s = 0; s < ccin4; ++s) {
            float4 v = ca.Load(int4(p, s, 0));
            uint k = cwoff + (tap * ccin4 + s) * 4 * ccout4 + so;
            acc += v.x * cw[k] + v.y * cw[k + ccout4] + v.z * cw[k + 2 * ccout4] + v.w * cw[k + 3 * ccout4];
        }
    }
    if (cact == 1) acc = max(acc, 0);
    if (cact == 2) acc = acc >= 0 ? acc : cw[caoff + so] * acc;
    cout_[uint3(id.xy, so)] = cclip ? saturate(acc) : acc;
}
// The same convolution, faster: one thread computes two pixels side by side and up to four output slices (16 channels), so each input
// value is read once for all of them, and the weights of those slices come from a constant buffer of their own (one pass a group):
// [tap][input slice][input component][slice] as float4 over four output channels, then the bias and the PReLU slopes (CG each).
// The sums run in the same order as CnnConv's. Outside the picture a load returns zeros, which is the zero padding.
cbuffer CnnWeights : register(b5) { float4 cwt[4096]; };
#define CG 4
[numthreads(8, 8, 1)] void CnnConvG(uint3 id : SV_DispatchThreadID) {
    uint w, h, n; ca.GetDimensions(w, h, n);
    const int2 p0 = int2(id.x * 2, id.y);
    if (p0.x >= int(w) || p0.y >= int(h)) return;
    const int r = int(ck / 2);
    const uint nw = ck * ck * ccin4 * 4 * CG;
    float4 a0[CG], a1[CG];
    [unroll] for (uint g = 0; g < CG; ++g) { a0[g] = cwt[nw + g]; a1[g] = a0[g]; }
    [loop] for (uint ky = 0; ky < ck; ++ky) [loop] for (uint kx = 0; kx < ck; ++kx) {
        int2 q0 = p0 + int2(int(kx) - r, int(ky) - r), q1 = q0 + int2(1, 0);
        if (cpad == 1) { q0 = clamp(q0, 0, int2(w, h) - 1); q1 = clamp(q1, 0, int2(w, h) - 1); }
        const uint base = (ky * ck + kx) * ccin4 * 4 * CG;
        [loop] for (uint s = 0; s < ccin4; ++s) {
            const float4 v0 = ca.Load(int4(q0, s, 0)), v1 = ca.Load(int4(q1, s, 0));
            const uint k = base + s * 4 * CG;
            [unroll] for (uint g = 0; g < CG; ++g) {
                const float4 wx = cwt[k + g], wy = cwt[k + CG + g], wz = cwt[k + 2 * CG + g], ww = cwt[k + 3 * CG + g];
                a0[g] += v0.x * wx + v0.y * wy + v0.z * wz + v0.w * ww;
                a1[g] += v1.x * wx + v1.y * wy + v1.z * wz + v1.w * ww;
            }
        }
    }
    [unroll] for (uint g = 0; g < CG; ++g) if (g < cgn) {
        float4 x0 = a0[g], x1 = a1[g];
        if (cact == 1) { x0 = max(x0, 0); x1 = max(x1, 0); }
        if (cact == 2) { const float4 al = cwt[nw + CG + g]; x0 = x0 >= 0 ? x0 : al * x0; x1 = x1 >= 0 ? x1 : al * x1; }
        if (cclip) { x0 = saturate(x0); x1 = saturate(x1); }
        cout_[uint3(p0, cg0 + g)] = x0;
        if (p0.x + 1 < int(w)) cout_[uint3(p0 + int2(1, 0), cg0 + g)] = x1;
    }
}
// 3x3 convolutions (nearly every layer) in CnnConvG's layout: four pixels in a row a thread, each input row read once for its three
// taps, so a weight serves four pixels. Sums in the order row, input slice, column (CnnConv: row, column, slice): the same numbers to
// float rounding.
#define PX 4
[numthreads(8, 8, 1)] void CnnConv3(uint3 id : SV_DispatchThreadID) {
    uint w, h, n; ca.GetDimensions(w, h, n);
    const int2 p0 = int2(id.x * PX, id.y);
    if (p0.x >= int(w) || p0.y >= int(h)) return;
    const uint nw = 9 * ccin4 * 4 * CG;
    float4 a[PX][CG];
    [unroll] for (uint g = 0; g < CG; ++g) { const float4 b = cwt[nw + g]; [unroll] for (uint i = 0; i < PX; ++i) a[i][g] = b; }
    [loop] for (uint ky = 0; ky < 3; ++ky) {
        int y = p0.y + int(ky) - 1; if (cpad == 1) y = clamp(y, 0, int(h) - 1);
        [loop] for (uint s = 0; s < ccin4; ++s) {
            float4 v[PX + 2];
            [unroll] for (uint i = 0; i < PX + 2; ++i) { int x = p0.x + int(i) - 1; if (cpad == 1) x = clamp(x, 0, int(w) - 1); v[i] = ca.Load(int4(x, y, s, 0)); }
            [unroll] for (uint kx = 0; kx < 3; ++kx) {
                const uint k = ((ky * 3 + kx) * ccin4 + s) * 4 * CG;
                [unroll] for (uint g = 0; g < CG; ++g) {
                    const float4 wx = cwt[k + g], wy = cwt[k + CG + g], wz = cwt[k + 2 * CG + g], ww = cwt[k + 3 * CG + g];
                    [unroll] for (uint i = 0; i < PX; ++i) a[i][g] += v[i + kx].x * wx + v[i + kx].y * wy + v[i + kx].z * wz + v[i + kx].w * ww;
                }
            }
        }
    }
    [unroll] for (uint g = 0; g < CG; ++g) if (g < cgn) {
        const float4 al = cwt[nw + CG + g];
        [unroll] for (uint i = 0; i < PX; ++i) {
            float4 x = a[i][g];
            if (cact == 1) x = max(x, 0);
            if (cact == 2) x = x >= 0 ? x : al * x;
            if (cclip) x = saturate(x);
            if (p0.x + int(i) < int(w)) cout_[uint3(p0.x + i, p0.y, cg0 + g)] = x;
        }
    }
}
[numthreads(8, 8, 1)] void CnnAdd(uint3 id : SV_DispatchThreadID) {
    uint w, h, n; ca.GetDimensions(w, h, n);
    if (id.x >= w || id.y >= h) return;
    float4 s = ca.Load(int4(id.xy, id.z, 0)) + cb2.Load(int4(id.xy, id.z, 0));
    cout_[uint3(id.xy, id.z)] = cclip ? saturate(s) : s;
}

// ---- the window: the two results side by side at a split, a loupe, the picture scaled to the window ----
cbuffer Show : register(b2) {
    float4 rect;                          // the picture's place in the window: x, y, width, height (window pixels)
    float4 img;                           // the results' size; z: the split (picture pixels); w: window pixels a picture pixel
    float4 loupe;                         // its centre (window pixels), half its side, window pixels a picture pixel inside it
    float4 opt;                           // x split on, y the other side everywhere, z filter (0 auto, 1 bilinear), w loupe on
};
Texture2D<float4> showA : register(t10);
Texture2D<float4> showB : register(t11);
#include "history.hlsl"
#ifdef ZSR_TRACKS
#include "matched_tracks.hlsl"
#endif
#ifdef ZSR_FIT
#include "matched_lab.hlsl"
#endif
float4 ShowVS(uint i : SV_VertexID) : SV_Position { return float4(float2(i == 1 ? 3 : -1, i == 2 ? -3 : 1), 0, 1); }
float4 pick(float2 u, bool nearest, bool right) {
    if (nearest) { int2 k = clamp(int2(floor(u)), 0, int2(img.xy) - 1); return right ? showB.Load(int3(k, 0)) : showA.Load(int3(k, 0)); }
    float2 t = u;
    if (opt.z < 0.5) {                     // sharp bilinear: whole picture pixels, blended over about one window pixel at their edges
        float s = img.w, r = 0.5 - 0.5 / max(s, 1);
        float2 c = frac(t) - 0.5;
        t = floor(t) + (c - clamp(c, -r, r)) * max(s, 1) + 0.5;
    }
    float2 uv = t / img.xy;
    return right ? showB.SampleLevel(lin, uv, 0) : showA.SampleLevel(lin, uv, 0);
}
float4 ShowPS(float4 pos : SV_Position) : SV_Target {
    float2 px = pos.xy, d = abs(px - loupe.xy);
    bool in_loupe = opt.w > 0 && d.x < loupe.z && d.y < loupe.z;
    float2 u;
    if (in_loupe) {
        if (d.x > loupe.z - 2 || d.y > loupe.z - 2) return float4(0.95, 0.85, 0.3, 1);
        u = (loupe.xy - rect.xy) / img.w + (px - loupe.xy) / loupe.w;
    } else {
        if (any(px < rect.xy) || any(px >= rect.xy + rect.zw)) return float4(0.07, 0.07, 0.08, 1);
        u = (px - rect.xy) / img.w;
        if (opt.x > 0 && abs(px.x - (rect.x + img.z * img.w)) < 1) return float4(1, 1, 1, 1);
    }
    bool right = opt.x > 0 && u.x >= img.z;
    if (opt.y > 0) right = !right;
    bool whole = abs(img.w - round(img.w)) < 0.001;
    return float4(pick(u, in_loupe || (whole && opt.z < 0.5), right).rgb, 1);
}

// ---- a video frame (NV12, limited-range BT.709, colour 4:2:0 sited left) averaged over each output pixel's exact area in linear
// light: a picture with very good antialiasing at the game's size, and the reference at the result's size ----
cbuffer VideoCB : register(b4) {
    float4 vsize;                         // the picture's width and height; 1 / the decoder texture's width and height
};
Texture2D<float> vid_y : register(t16);
Texture2D<float2> vid_uv : register(t17);
float3 srgb_lin(float3 c) { return c <= 0.04045 ? c / 12.92 : pow((c + 0.055) / 1.055, 2.4); }
float3 lin_srgb(float3 c) { return c <= 0.0031308 ? c * 12.92 : 1.055 * pow(c, 1 / 2.4) - 0.055; }
float3 vid_rgb(int2 p) {                  // one pixel of the picture; its colour from the half-size plane, bilinear at the pixel's place
    const float y = (vid_y.Load(int3(p, 0)) * 255 - 16) / 219;
    const float2 c = (vid_uv.SampleLevel(lin, float2(p.x + 1, p.y + 0.5) * vsize.zw, 0) * 255 - 128) / 224;   // (Cb, Cr)
    return saturate(float3(y + 1.5748 * c.y, y - 0.1873 * c.x - 0.4681 * c.y, y + 1.8556 * c.x));
}
[numthreads(8, 8, 1)] void VideoArea(uint3 id : SV_DispatchThreadID) {
    float2 o; out_color.GetDimensions(o.x, o.y);
    if (id.x >= uint(o.x) || id.y >= uint(o.y)) return;
    const float2 s = vsize.xy / o, a = id.xy * s, b = a + s;          // the output pixel's area, in picture pixels
    const int2 lo = int2(floor(a)), hi = min(int2(ceil(b - 1e-4)), int2(vsize.xy));
    float3 sum = 0; float ws = 0;
    for (int y = lo.y; y < hi.y; ++y) {
        const float wy = min(b.y, y + 1) - max(a.y, y);
        for (int x = lo.x; x < hi.x; ++x) {
            const float wgt = (min(b.x, x + 1) - max(a.x, x)) * wy;
            sum += wgt * srgb_lin(vid_rgb(int2(x, y))); ws += wgt;
        }
    }
    out_color[id.xy] = float4(lin_srgb(sum / max(ws, 1e-6)), 1);
}
