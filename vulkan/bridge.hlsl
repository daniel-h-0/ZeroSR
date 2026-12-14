// External direct model. The accelerator consumes 4 luma bytes per 2x2
// source cell and supplies one signed correction per output sample.
RWStructuredBuffer<uint> packedLuma : register(u7);
StructuredBuffer<uint> corrections : register(t18);

[numthreads(8,8,1)]
void Pack8(uint3 id:SV_DispatchThreadID) {
    uint w,h; src.GetDimensions(w,h);
    if(id.x>=w/2 || id.y>=h/2) return;
    uint2 p=id.xy*2;
    float4 y=float4(dot(src[p].rgb,K709),dot(src[p+uint2(1,0)].rgb,K709),
                    dot(src[p+uint2(0,1)].rgb,K709),dot(src[p+1].rgb,K709));
    uint4 b=(uint4)round(y*255);
    packedLuma[id.y*(w/2)+id.x]=b.x|(b.y<<8)|(b.z<<16)|(b.w<<24);
}

[numthreads(8,8,1)]
void Direct8(uint3 id:SV_DispatchThreadID) {
    uint w,h; out_color.GetDimensions(w,h);
    if(id.x>=w || id.y>=h) return;
    uint side=flags==4 ? 4 : 3;
    uint cell=(id.y/side)*(w/side)+(id.x/side);
    uint at=level+cell*side*side+(id.y%side)*side+id.x%side;
    uint code=(corrections[at>>2]>>((at&3)*8))&255;
    float3 rgb=catrom((id.xy+.5)/float2(w,h));
    out_color[id.xy]=float4(saturate(rgb+(float(code)-128)*knob),1);
}
