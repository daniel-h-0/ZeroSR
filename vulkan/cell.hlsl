// One invocation handles two neighboring cells and every output slice.
// The 3x3 kernel runs in HWIO order. The bias vectors come first.
#if ZSR_COMPACT
cbuffer Weights : register(b2) { uint4 kernel[(OUTS * (1 + INS * 36) + 1) / 2]; };
// SPIR-V OpBitcast takes the two 32-bit words directly to one half4.
// Keep the uniform buffer interface 32-bit and do no conversion here.
[[vk::ext_instruction(124)]] half4 castWeights(uint2 bits);
half4 coeff(int i) {
    uint4 row=kernel[i/2];
    return castWeights((i&1) ? row.zw : row.xy);
}
#else
cbuffer Weights : register(b2) { float4 kernel[OUTS * (1 + INS * 36)]; };
#define coeff(i) kernel[i]
#endif
Texture2DArray<float4> ca : register(t13);
Texture2DArray<float4> skip : register(t14);

[numthreads(8,8,1)]
void LumaY(uint3 id:SV_DispatchThreadID) {
    uint w,h,s;
    nout.GetDimensions(w,h,s);
    if (id.x>=w || id.y>=h) return;
    float v=dot(src[id.xy].rgb,K709);
    nout[id]=float4(v,0,0,0);
}


#if ZSR_HALF
#define BLOCK half4
#else
#define BLOCK float4
#endif

// Both supported grid widths are even. Handle ArtCNN's zero padding
// explicitly. ZeroSR15 repeats whole input cells at each boundary.
BLOCK tap(int2 p, int slice, int2 size) {
    int2 q=clamp(p, 0, size-1);
    float4 v=ca.Load(int4(q, slice, 0));
    return (BLOCK)((flags==0 && any(q!=p)) ? 0 : v);
}

void putCell(int2 p, int j, float4 v) {
    if (level==1) v=max(v,0);
    if (level==2) v+=skip.Load(int4(p,j,0));
    if (level==3) v=saturate(v);
    nout[uint3(p,j)]=v;
}

void accumulatePair(int base, BLOCK u, BLOCK v, inout BLOCK a[OUTS], inout BLOCK b[OUTS]) {
    [unroll] for (int j=0; j<OUTS; ++j) {
        BLOCK wx=(BLOCK)coeff(base+j), wy=(BLOCK)coeff(base+j+OUTS);
        BLOCK wz=(BLOCK)coeff(base+j+2*OUTS), ww=(BLOCK)coeff(base+j+3*OUTS);
        a[j]+=u.x*wx+u.y*wy+u.z*wz+u.w*ww;
        b[j]+=v.x*wx+v.y*wy+v.z*wz+v.w*ww;
    }
}

[numthreads(8,8,1)]
void Cell(uint3 id:SV_DispatchThreadID) {
    uint w,h,s; ca.GetDimensions(w,h,s);
    if (id.x*2+1>=w || id.y>=h) return;
    int2 size=int2(w,h);
    int2 p=int2(id.x*2,id.y), right=int2(1,0);
    BLOCK a[OUTS],b[OUTS];
    [unroll] for (int j=0; j<OUTS; ++j) a[j]=b[j]=(BLOCK)coeff(j);
#if ZSR_COMPACT
    // The two windows overlap. Read four input vectors per source row
    // and slice instead of six. Preserve the tap and slice accumulation order.
    [loop] for (int row=0; row<3; ++row) {
        int2 q=p+int2(-1,row-1);
        BLOCK edge[INS];
        [unroll] for (int i=0; i<INS; ++i) edge[i]=tap(q,i,size);
        [unroll] for (int x=0; x<3; ++x) {
            [unroll] for (int i=0; i<INS; ++i) {
                BLOCK u=edge[i];
                BLOCK v=tap(q+int2(x+1,0),i,size);
                edge[i]=v;
                int base=OUTS*(1+((row*3+x)*INS+i)*4);
                accumulatePair(base,u,v,a,b);
            }
        }
    }
#else
    [loop] for (int t=0; t<9; ++t) {
        int2 q=p+int2(t%3-1,t/3-1);
        [loop] for (int i=0; i<INS; ++i) {
            BLOCK u=tap(q,i,size), v=tap(q+right,i,size);
            int base=OUTS*(1+(t*INS+i)*4);
            accumulatePair(base,u,v,a,b);
        }
    }
#endif
    [unroll] for (int j=0; j<OUTS; ++j) {
        putCell(p,j,(float4)a[j]);
        putCell(p+right,j,(float4)b[j]);
    }
}
