#include "lab.hlsl"

float3 landKey(float2 p) {
    float3 r=frac(float3(p.xyx)*float3(.1031,.1030,.0973));
    r+=dot(r,r.yxz+33.33);
    return frac((r.xxy+r.yxx)*r.zyx);
}
float micro(float2 p) {
    float2 g=floor(p),t=frac(p); t=t*t*(3-2*t);
    return lerp(lerp(landKey(g).x,landKey(g+float2(1,0)).x,t.x),lerp(landKey(g+float2(0,1)).x,landKey(g+1).x,t.x),t.y);
}

// Exercises for thin lines under a rotating camera, independent foreground
// motion and a screen overlay. Pixel centers are in continuous 1080p space.
float2 sweepRotate(float2 p, float angle) {
    float s, c; sincos(angle,s,c);
    return float2(c*p.x-s*p.y, s*p.x+c*p.y);
}
float2 sweepRay(float2 p, float t, uint shot) {
    // Very different velocities, including a stationary screen with a moving layer.
    float yaw=.0091*t, pitch=.0015*t, roll=.002*cos(t*.22);
    float f=926;
    if (shot==1) { yaw=-.022*t; pitch=.0036*t; roll=.0024*t; f=771; }
    if (shot==2) { yaw=.0072*t-.00066*t*t; pitch=-.005*t; roll=.0031*t; f=850; }
    if (shot==3) { yaw=.081*sin(.057*t); pitch=.005*t; roll=-.0009*t; f=1152; }
    if (shot==4) { yaw=-.00032*t; pitch=.00017*t; roll=0; f=965; }
    if (shot==5) { yaw=.019*t; pitch=.003*t; roll=-.0021*t; f=705; }
    if (shot==6) { yaw=0; pitch=0; roll=0; f=804; }
    if (shot==7) { yaw=.012*t+.00026*t*t; pitch=-.004*t; roll=.004*t; f=749; }
    float3 r=float3(sweepRotate(p,roll),f);
    r.yz=sweepRotate(r.yz,pitch);
    r.xz=sweepRotate(r.xz,-yaw);
    return r.xy*(f/max(8.,r.z));
}

float sweepDigit(float2 d, uint value, float w) {
    // Seven bars in a 10 by 18 box.
    uint bits = value==0 ? 63 : value==1 ? 6 : value==2 ? 91 : value==3 ? 79 :
                value==4 ? 102 : value==5 ? 109 : value==6 ? 125 :
                value==7 ? 7 : value==8 ? 127 : 111;
    float2 q=abs(d);
    uint side = d.x<0 ? (d.y<0 ? 32 : 16) : (d.y<0 ? 2 : 4);
    uint crossbar = q.y<4 ? 64 : d.y<0 ? 1 : 8;
    float dx=abs(q.x-4);
    float dy=min(q.y,abs(q.y-8));
    return ((bits & side)!=0 && dx<w && q.y<8 && dy>0.6*w)
        || ((bits & crossbar)!=0 && dy<w && q.x<4);
}
float3 sweepPanel(float3 rgb, float2 p, float t, uint shot) {
    bool strip=abs(p.y-406)<49 && abs(p.x+194)<632;
    bool counters=abs(p.x-645)<211 && abs(p.y+378)<64;
    if (counters || strip) {
        float2 offset=counters ? p-float2(646,-378) : p-float2(-194,406);
        int r=int(floor((t+20)/3));
        if (strip && (shot%3)==1) offset.x+=t*(shot==4 ? 1.3 : .73);
        float spacing=counters ? 1.86 : 1.05;
        float2 tick=offset/spacing;
        float cycle=floor((tick.x+7)/14);
        uint seq=(uint)(cycle+90);
        tick.x-=cycle*14;
        bool lit=counters || r%5!=1;
        int digit=int(seq*3+shot)+(counters || seq%7<2 ? r : 0);
        float thick=.65+frac(seq*.413)*.7;
        float mark=lit ? sweepDigit(tick,uint(digit%10),thick) : 0;
        float shadow=lit ? sweepDigit(tick-.9,uint(digit%10),thick+.8) : 0;
        float3 ink=counters ? float3(1,.83,.33) : float3(.84,.93,.97);
        float alpha=counters ? .39 : .72;
        float3 bg=lerp(rgb,float3(.07,.06,.13),alpha+.12*sin(float(shot)));
        if (counters && abs(tick.y-19)<2.1 && offset.x+185<r*26)bg=float3(.29,.87,.39);
        rgb=lerp(lerp(bg,.03,shadow*.83),ink,mark);
    }
    return rgb;
}

float3 sweepWorld(float2 o, float t, uint shot) {
    float2 p=o-float2(960,540);
    float2 x=sweepRay(p,t,shot);
    float2 cell=floor(x/float2(162,241));
    float3 key=landKey(cell+11*shot);
    float3 color=landKey(2*cell+float2(3,14)+9*shot);
    float grain=micro(.046*x)+.32*micro(.338*x);
    float2 q=(frac(x/float2(162,241))-.5)*float2(162,241);
    float3 rgb=.095+.68*color+.17*(grain-.4);
    if (abs(q.x)>76 || abs(q.y)>117) rgb=.125+.12*key;
    if (key.x<.34 && abs(q.x)<66 && abs(q.y)<98) {
        rgb=lerp(rgb,.025,.5);
        if (abs(q.x)<1.91 || abs(q.y)<3.4) rgb=.79-.11*color;
        if (key.z<.69 && abs(frac((q.y+.23*q.x)/27)-.5)<.056) rgb+=.19;
    }
    // Cables and thin structure cross textured and smooth material at
    // varying angles. Three fixtures also translate the layer independently.
    float2 z=sweepRotate(x+float2(137,-43),.43+.283*shot);
    if (shot==4) z+=float2(2.43*t,2.01*t);
    if (shot==5) z+=float2(-3.36*t,.771*t);
    if (shot==6) z+=float2(6.07*t,-1.059*t);
    float2 panel=floor(z/float2(443,381));
    float3 a=landKey(panel+float2(shot*3+71,51));
    float2 v=(frac(z/float2(443,381))-.5)*float2(443,381);
    float2 h=sweepRotate(v,(a.x-.5)*1.61);
    float width=.185+1.14*a.z*a.z;
    float period=7.45+24*a.y;
    float wire=0;
    if (shot==3 || shot==0 || shot==4) {
        float sag=abs(frac((h.x+.00053*h.y*h.y)/period)-.5)*period;
        float tie=abs(frac((h.y-h.x*.315)/(period*1.43))-.5)*period*1.43;
        wire=(sag<width || (tie<width*.76 && (a.z<.73 || shot==4)));
    } else if (shot==2 || shot==7) {
        float r=length(h);
        float rings=abs(frac(r/period)-.5)*period;
        float spokes=abs(sin(atan2(h.y,h.x)*(8+floor(29*a.x))))*r;
        wire=(spokes<17*width || (rings<width && a.z>.35));
        if(shot==7 && frac(h.y/47)>.61)wire=0;
    } else {
        float2 bars=abs(frac(h/float2(period,2.3*period))-.5)*float2(period,2.3*period);
        float arc=abs(abs(h.x+.31*h.y)-3.7);
        wire=min(min(bars.x,bars.y),arc)<width;
    }
    float3 dark=.02+.185*a;
    float3 light=.695+.295*a;
    float alpha=.37+.63*frac(1.73*a.x);
    float3 ink=(a.x>.48) ? light:dark;
    if (shot==6 && (abs(v.y)>108 || abs(v.x)>123)) wire=0;
    if (abs(v.x)>213 || abs(v.y)>182) wire=0;
    if (shot==1 || shot==7 || shot==3) {
        if(abs(v.x)>218 || abs(v.y)>188)wire=.84;
    }
    rgb=lerp(rgb,ink,wire*alpha);
    if (shot!=0 && shot!=4) {
        float2 object=sweepRotate(p-float2(35*t,82+195*sin(.083*t)),.25-.031*t);
        if(dot(object,object)<112*112){
            float edge=abs(frac((object.x+.5*object.y)/23)-.5);
            rgb=lerp(float3(.12,.68,.24),float3(.91,.27,.15),step(.25,edge));
            if(abs(object.y)<2 || abs(object.x)<.48)rgb=.89;
        }
    }
    if(shot==1 || shot==3 || shot==5 || shot==6 || shot==7)
        rgb=sweepPanel(rgb,p,t,shot);
    return saturate(rgb);
}

[numthreads(8,8,1)]
void FitSweep(uint3 id : SV_DispatchThreadID) {
    if(any(id.xy>=res))return;
    uint shot=uint(max(0.,floor((time-20)/64)));
    float t=time-48-64*shot;
    float3 rgb=0;
    uint side=(uint)(sqrt((float)spp)+.5);
    [loop] for(uint i=0;i<spp;i++){
        float2 o=(id.xy+(float2(i%side,i/side)+.5)/side)*(1080/res.y);
        float3 s=sweepWorld(o,t,shot);
        rgb+=(shot%2)==0?s*s:s;
    }
    float3 mean=rgb/spp;
    out_color[id.xy]=float4((shot%2)==0?sqrt(mean):mean,1);
    out_motion[id.xy]=0;
    out_depth[id.xy]=0;
}
