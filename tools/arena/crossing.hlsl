// Separate control for temporal reconstruction. The background pans, a
// foreground tram passes in the opposite direction and the UI stays fixed.
float crossingPeriod(float x, float spacing) {
    return abs(frac(x/spacing+.5)-.5)*spacing;
}
float3 crossingWorld(float2 screen, float frameIndex, out bool vehicle) {
    float2 drift=float2(frameIndex*8.42, 14.63*sin(.12*frameIndex));
    float2 q=screen+drift;
    float2 p=screen+drift*.54;
    float3 sky=lerp(float3(.24,.51,.66),float3(.93,.81,.57),saturate(p.y/610));
    float b=floor(p.x/132);
    float roof=292+50*sin(4.2*b)+133*abs(cos(1.32*b));
    float2 wall=frac(p/float2(132,39));
    float3 c=sky;
    if(p.y>roof){
        float3 plaster=lerp(float3(.69,.45,.35),float3(.47,.52,.55),.5+.5*sin(b*12));
        c=plaster*(.93+.07*cos(6.28*wall.x));
        if (wall.x>.95 || wall.y>.93) c*=.64;
        if (p.y>roof+19 && wall.x>.08 && wall.x<.89 && wall.y>.14 && wall.y<.76){
            c=lerp(float3(.082,.16,.18),sky*.66,wall.y);
            if (crossingPeriod(p.x,22)<.9)c=plaster*1.24;
        }
    }
    if (p.y>734) c=float3(.51,.49,.46)*(.93+.07*cos(p.y*.4));
    // Multiple cable gauges and angles, with grazing intersections.
    float2 pole=float2(crossingPeriod(q.x-135,487), q.y);
    float distance=pole.x/243.5;
    if (pole.x<6 && pole.y>68 && pole.y<866) c=float3(.10,.085,.09);
    if (pole.x<54 && crossingPeriod(q.y-84,19)<2 && q.y>74 && q.y<138)c=float3(.19,.22,.24);
    float cable=q.y-84-83*distance*(2-distance);
    if (abs(cable)<.42 || abs(cable-19)<.63 || abs(cable-38)<.95 || abs(cable-62)<1.18)
        c=float3(.11,.088,.095);
    float2 fence=q-float2(0,574);
    if (fence.y>0 && fence.y<338){
        float w=abs(sin(q.x*.0043))*.43+.27;
        if(min(crossingPeriod(fence.x+fence.y*.61,21.3),crossingPeriod(fence.x-fence.y*.61,21.3))<w)
            c=float3(.075,.128,.121);
        if (crossingPeriod(q.x-50,223)<3 || fence.y<5 || fence.y>330)c=float3(.10,.16,.18);
    }
    if (q.y>=911) {
        float gap=max(3,21-17*frac(q.x/721));
        c=lerp(float3(.18,.18,.21),float3(.4,.42,.46),.5+.5*sin(q.x*.017));
        if (crossingPeriod(q.y+q.x*.3,gap)<1.1)c=float3(.81,.77,.65);
    }
    float2 local=screen-float2(385+34.57*frameIndex,563+27*sin(.172*frameIndex));
    float2 shape=abs(local)-float2(218,115);
    vehicle=length(max(shape,0))<34;
    if(vehicle){
        c=local.y<0 ? float3(.965,.85,.672) : float3(.71,.11,.06);
        if (local.y>16 && local.y<44) c=float3(.965,.85,.672);
        if (local.y < -9 && local.y > -105 && abs(local.x)<229 && crossingPeriod(local.x,78)>4){
            c=lerp(float3(.01,.15,.205),float3(.18,.48,.62),-local.y/120);
            if (crossingPeriod(local.y+local.x*.62,114)<2.2) c*=1.45;
        }
        if (abs(local.x)<82 && local.y>61 && local.y<106 && crossingPeriod(local.x+local.y*.55,12.8)<1.8)
            c=float3(.96,.846,.62);
        if(abs(local.y-34)<.97)c=float3(.01,.11,.15);
    }
    return saturate(c);
}

float4 crossingPanel(float2 p,float frameIndex) {
    float2 u=p-float2(1244,60);
    if(any(u<0)||any(u>float2(564,109)))return 0;
    float4 c=float4(.055,.087,.104,.57);
    // Discontinuous changes, narrow stationary hatch marks and thin rules.
    if (min(min(u.x,564-u.x),min(u.y,109-u.y))<1.3) c=float4(.828,.87,.865,.92);
    if(u.x<155 && u.x>14 && u.y>15 && u.y<95) {
        uint value=91-((uint)floor(frameIndex/3)%91);
        if (segment(value/10,u-float2(20,15)) || segment(value,u-float2(84,15))) c=float4(.97,.99,.88,.96);
    }
    if(u.x>162 && u.x<527){
        float v=u.x-162;
        if(u.y>19 && u.y<41 && v<310-9*floor(frameIndex/2))c=float4(.105,.84,.79,.96);
        if (u.y>57 && u.y<83 && crossingPeriod(v,9.7)<.72)c=float4(.89,.91,.86,.91);
        if (abs(u.y-88)<.74)c=float4(.95,.65,.26,.94);
    }
    return c;
}

[numthreads(8,8,1)]
void Crossing(uint3 id : SV_DispatchThreadID) {
    if(any(id.xy>=res))return;
    float2 mid=id.xy+.5;
    float3 rgb=0;
    bool moving=false;
    uint side=(uint)(sqrt((float)spp)+.5);
    [loop] for(uint i=0;i<spp;i++){
        float2 pos=(id.xy+(float2(i%side,i/side)+.5)/side)*(1080/res.y);
        bool vehicle;
        float3 s=crossingWorld(pos,time,vehicle);
        moving=moving||vehicle;
        rgb+=s*s;
    }
    rgb=sqrt(rgb/spp);
    float4 overlay=0;
    if(mid.x>1235*res.y/1080 && mid.y<185*res.y/1080) {
        [loop] for(int j=0;j<16;j++) {
            float4 h=crossingPanel((id.xy+(float2(j%4,j/4)+.5)/4)*(1080/res.y),time);
            overlay+=float4(h.rgb*h.a,h.a)/16;
        }
        rgb=rgb*(1-overlay.a)+overlay.rgb;
    }
    float alpha=(flags&16)?(float(moving)+2*round(127*overlay.a))/255:1;
    out_color[id.xy]=float4(rgb,alpha);
    out_motion[id.xy]=0;
    out_depth[id.xy]=0;
}
