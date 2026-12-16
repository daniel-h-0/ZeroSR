// ZeroSR Grid, one invocation per source pixel or 2x2 source cell.
// Each layer reads the entire previous image, repeating its boundary
// features. Hidden layers produce two RGBA16F planes. The final layer
// writes every output phase, including the cubic RGB base, directly.
Texture2D<float4> src : register(t0);
Texture2DArray<float4> features : register(t13);
#ifdef ZSR_ARENA
#define FORMAT(x)
#else
#define FORMAT(x) [[vk::image_format(x)]]
#endif
FORMAT("rgba16f") RWTexture2DArray<float4> hidden : register(u6);
FORMAT("rgba8") RWTexture2D<float4> result : register(u0);

#if GRID_FIRST
#define INPUTS 1
#else
#define INPUTS 8
#endif
#if GRID_PHASES == 3
#define STRIDE 2
#define SPAN 4
#else
#define STRIDE 1
#define SPAN 3
#endif
#if GRID_PHASES
#define SLICES ((GRID_PHASES*GRID_PHASES + 3) / 4)
#define OFFSET 0
#else
#define SLICES 2
#define OFFSET 2  // two vectors of PReLU slopes precede the filter
#endif

#ifdef ZSR_ARENA
// Shader Model 5 uses float arithmetic, with the same RGBA16F layer storage.
cbuffer GridWeights : register(b2) {
    float4 kernel[OFFSET + SPAN*SPAN*INPUTS*SLICES];
};
float4 coeff(int i) { return kernel[i]; }
#else
// Each 32-bit word packs a pair of binary16 weights, low half first.
// Only the last layer at 3:2 needs padding inside each output vector.
cbuffer GridWeights : register(b2) {
    uint4 kernel[(OFFSET + SPAN*SPAN*INPUTS*SLICES + 1) / 2];
};
[[vk::ext_instruction(124)]] half4 castWeights(uint2 bits);
half4 coeff(int i) {
    uint4 row = kernel[i/2];
    return castWeights((i & 1) ? row.zw : row.xy);
}
#endif

#if GRID_PHASES
// Catmull-Rom evaluated at pixel centers. Neighboring phases share taps.
// A group of two or three outputs needs just five or six source pixels
// on each axis. The outer tap advances by one pixel for each phase.
float3 cubic(float3 a, float3 b, float3 c, float3 d, int phase) {
#if GRID_PHASES == 2
    if (phase == 0) return (-3*a + 29*b + 111*c - 9*d) / 128.;
    return (-9*a + 111*b + 29*c - 3*d) / 128.;
#else
    if (phase == 0) return (-5*a + 57*b + 405*c - 25*d) / 432.;
    if (phase == 1) return (-a + 9*b + 9*c - d) / 16.;
    return (-25*a + 405*b + 57*c - 5*d) / 432.;
#endif
}
#endif

[numthreads(8,8,1)]
void Grid(uint3 id : SV_DispatchThreadID) {
    int2 size;
#if GRID_FIRST
    src.GetDimensions(size.x, size.y);
#else
    uint count;
    features.GetDimensions(size.x, size.y, count);
#endif
    int2 p = int2(id.xy) * STRIDE;
    if (any(p >= size)) return;
    half4 sum[SLICES];
    [unroll] for (int j=0; j<SLICES; ++j) sum[j] = 0;
#if GRID_FIRST
    // The first kernel has zero DC response. Subtract before rounding to
    // half so uniform patches still give exactly zero after quantization.
    float3 center = src[p].rgb;
#endif
    [unroll] for (int y=0; y<SPAN; ++y) {
        [unroll] for (int x=0; x<SPAN; ++x) {
            int2 pos = clamp(p + int2(x,y) - 1, 0, size - 1);
            int base = OFFSET + (y*SPAN+x)*INPUTS*SLICES;
#if GRID_FIRST
            if (x == 1 && y == 1) continue;
            half luma = (half)dot(src[pos].rgb - center, float3(.2126,.7152,.0722));
            [unroll] for (int j=0; j<SLICES; ++j) sum[j] += luma * coeff(base+j);
#else
            [unroll] for (int i=0; i<INPUTS/4; ++i) {
                half4 v = (half4)features.Load(int4(pos,i,0));
                [unroll] for (int j=0; j<SLICES; ++j) {
                    int k = base + 4*i*SLICES + j;
                    sum[j] += v.x * coeff(k) + v.y * coeff(k+SLICES) +
                              v.z * coeff(k+2*SLICES) + v.w * coeff(k+3*SLICES);
                }
            }
#endif
        }
    }

#if GRID_PHASES
    static const int taps = GRID_PHASES + 3;
    float3 rows[taps][GRID_PHASES];
    [unroll] for (int y=0; y<taps; ++y) {
        float3 samples[taps];
        [unroll] for (int x=0; x<taps; ++x)
            samples[x] = src[clamp(p + int2(x,y) - 2, 0, size - 1)].rgb;
        [unroll] for (int i=0; i<GRID_PHASES; ++i)
            rows[y][i] = cubic(samples[i], samples[i+1], samples[i+2], samples[i+3], i);
    }
    [unroll] for (int i=0; i<GRID_PHASES; ++i) {
        [unroll] for (int j=0; j<GRID_PHASES; ++j) {
            int phase = j*GRID_PHASES+i;
            float3 rgb = cubic(rows[j][i], rows[j+1][i], rows[j+2][i], rows[j+3][i], j);
            result[id.xy*GRID_PHASES + uint2(i,j)] = float4(saturate(rgb + sum[phase/4][phase%4]), 1);
        }
    }
#else
    [unroll] for (int j=0; j<SLICES; ++j)
        hidden[uint3(id.xy,j)] = max((half)0, sum[j]) + min((half)0, sum[j]) * coeff(j);
#endif
}
