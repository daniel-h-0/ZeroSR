// A real frame contributes the 2x2 texels around the projected output
// pixel. All moments use the same normalized luma and axes as
// matched/train_recurrent.py. Keep geometry and feedback at float32 even
// when the generated controller is compiled with half precision.
#include "recurrent_weights.hlsl"

struct BurstSamples {
#ifdef ZSR_PACKED
    half4 mass;
#else
    float4 mass;
#endif
    float4 value, tilted, raw;
    float2 sum;
    float2 spatial, detail;
    float4 jacobian, brightness, attenuation;
    float2 j2, b2, a2;
};

float4 curvature(float4 w, float4 dx, float4 dy) {
    return float4(dot(w,1.), dot(w,dx), dot(w,dy), dot(w,dx*dy));
}
float2 quadratic(float4 w, float4 dx, float4 dy) {
    return float2(dot(w,dx*dx), dot(w,dy*dy));
}

void addFrame(float4 value, float2 pos, float scale, inout BurstSamples acc) {
    float4 dx = pos.x - float4(0.,1.,0.,1.);
    float4 dy = pos.y - float4(0.,0.,1.,1.);
    float4 r = dx*dx + dy*dy;
    float4 wa = saturate(1. - (1.86-.37*scale)*r);
    float4 wb = saturate(1. - (3.55-1.30*scale)*r);
    float4 w = wa*wa;
    float4 y = w*value;
    acc.mass += float4(dot(wa,1.), dot(wb,1.), dot(w,1.), dot(wb,wb));
    acc.value += float4(dot(wa,value), dot(wb,value), dot(y,1.), dot(wb*wb,value));
    acc.sum += float2(dot(value,1.), dot(value,value));
    acc.tilted += float4(dot(y,dx), dot(y,dy), dot(y,r), dot(y,value));
    acc.raw += float4(dot(w,dx), dot(w,dy), dot(w,r), dot(w,value));
    float4 alpha = rcp(.057+.112*scale+r);
    float4 weighted = alpha*value;
    float4 curved = alpha*(1.-value*value);
    acc.jacobian += curvature(alpha,dx,dy);
    acc.brightness += curvature(weighted,dx,dy);
    acc.attenuation += curvature(curved,dx,dy);
    acc.j2 += quadratic(alpha,dx,dy);
    acc.b2 += quadratic(weighted,dx,dy);
    acc.a2 += quadratic(curved,dx,dy);
    acc.spatial += float2(dot(w,dx*dx),dot(w,dx*dy));
    acc.detail += float2(dot(y,dx*dx),dot(y,dx*dy));
}

float3 recurrentModel(HistorySample s, PhasePatch q, float measured, float accept,
                      float rotation, float diversity, float2 auxGate) {
    float4 lo4 = min(min(q.ra,q.rb),min(q.ri,q.rk));
    float4 hi4 = max(max(q.ra,q.rb),max(q.ri,q.rk));
    float lo = min(min(lo4.x,lo4.y),min(lo4.z,lo4.w));
    float hi = max(max(hi4.x,hi4.y),max(hi4.z,hi4.w));
    float span = max(.01,hi-lo);
    float factor = 2./span, scale = saturate(3.*q.h.w);

#ifdef ZSR_PACKED
    // Finish all four observations before the first learned projection.
    // Keep the weights for the geometric fit and signed sums in float.
    // Only the four window masses and normalized samples narrow here.
    BurstSamples m = (BurstSamples)0;
    half4 a = (q.ra-lo)*factor-1.;
    half4 b = (q.rb-lo)*factor-1.;
    half4 c = (q.ri-lo)*factor-1.;
    half4 d = (q.rk-lo)*factor-1.;
    [loop] for (int t=0; t<4; ++t) {
        float4 value = t==0 ? a : t==1 ? b : t==2 ? c : d;
        float2 pos = t==0 ? q.e.xy*.5 : t==1 ? q.e.zw : t==2 ? q.j.xy : q.l.xy;
        addFrame(value,pos,scale,m);
    }
#ifdef ZSR_LINES4
    // Save three live accumulators in the packed loop. For each sample
    // alpha * (dx^2 + dy^2 + radius) = 1. The sums of the three signals
    // before weighting are 16, sum(value) and 16 - sum(value^2).
    float radius=.057+.112*scale;
    m.j2.y=16.-radius*m.jacobian.x-m.j2.x;
    m.b2.y=m.sum.x-radius*m.brightness.x-m.b2.x;
    m.a2.y=16.-m.sum.y-radius*m.attenuation.x-m.a2.x;
    m.raw.w=m.value.z; // Both accumulate sum(w * value).
#endif
    Projection p = initProjection();
    project0(p,a);
    project1(p,b);
    project2(p,c);
    project3(p,d);
#else
    Projection p = initProjection();
    BurstSamples m = (BurstSamples)0;
    float4 a = (q.ra-lo)*factor-1.;
    project0(p,a);
    addFrame(a,q.e.xy*.5,scale,m);
    float4 b = (q.rb-lo)*factor-1.;
    project1(p,b);
    addFrame(b,q.e.zw,scale,m);
    float4 c = (q.ri-lo)*factor-1.;
    project2(p,c);
    addFrame(c,q.j.xy,scale,m);
    float4 d = (q.rk-lo)*factor-1.;
    project3(p,d);
    addFrame(d,q.l.xy,scale,m);
#endif
    project4(p,float4(q.e.xy,q.e.zw*2.)-1.);
    project5(p,float4(q.j.xy,q.l.xy)*2.-1.);
    project6(p,float4(scale,span,m.sum/16.));
    float4 norm = rcp(max(.001,m.mass));
    float4 v = m.value*norm;
    project7(p,float4(v.x,.36*m.mass.x,v.y,.36*m.mass.y));
    project8(p,float4(v.z,.36*m.mass.z,v.w,.36*m.mass.w));
    project9(p,(m.tilted-v.z*m.raw)*norm.z*float4(3.,3.,6.,1.));
    float w = rcp(m.jacobian.x);
    project10(p,m.jacobian*w);
    project11(p,float4(m.j2,m.brightness.xy)*w);
    project12(p,float4(m.brightness.zw,m.b2)*w);
    project13(p,m.attenuation*w);
    project14(p,float4(m.a2*w,6.*(m.detail.xy-v.z*m.spatial.xy)*norm.z));
    project15(p,clamp(2.*q.scale*q.c/(span+.035),-2.,2.));
    project16(p,float4(s.a.w,s.a.z,s.b.z,s.b.x));
    project17(p,float4(s.motion,2.*(measured-1.),saturate(6.*dep[int2(5,0)]),accept));
    project18(p,float4(q.j.z,q.l.z,s.b.w,auxGate.y));
    project19(p,float4(rotation,diversity,q.h.x,clamp(-2.*lo/span-1.,-2.,2.)));
    float3 diff = s.prior.rgb-s.base;
    float dy = dot(diff,K709);
    float3 dc = diff-dy;
    float shade = max(abs(dc.x),max(abs(dc.y),abs(dc.z)));
    project20(p,float4(clamp(dy/(span+.035),-1.6,1.6),clamp(2.*(dy-lo)/span-1.,-2.,2.),
                       saturate(8.*shade),saturate(6.*abs(dy))));
    float4 params = finishProjection(p);
    float value = lo+.5*span*(1.+clamp(v.z+params.x,-1.1,1.1));
    float ink = value*clamp(params.y+.87,0.,1.15);
    float retention = clamp(params.z+.32,0.,.95);
    float chroma = clamp(params.w+.42,0.,.87);
    float present = 1.-smoothstep(.14,.43,shade);
    float limit = .014+.18*span;
    float carry = clamp(dy,lo-limit,lo+span+limit);
    float correction = lerp(ink,carry,retention*present)*smoothstep(.005,.032,span);
    return correction+dc*(chroma*present);
}

// Estimate missing color from the same 16 RGB observations. On clear,
// nearly neutral material a prediction of zero chroma is useful. Where
// surfaces disagree, require evidence of luma/chroma coupling.
float3 recoverChroma(float3 rgb,PhasePatch q,HistorySample s,float gate,float measured) {
    float4 regression,support;
    lineColor(q,s,regression,support);
    float3 change=rgb-s.base;
    float y=dot(change,K709);
    float2 old=change.rb-y;
    float2 estimate=regression.xy+regression.zw*y;
    float weight=.9*gate*lerp(support.y,1.,support.z)*support.w*(1.-smoothstep(1.01,1.18,measured));
    float2 delta=clamp(estimate-old,-support.x,support.x)*weight;
    return rgb+float3(delta.x,-dot(delta,float2(.2126,.0722))/.7152,delta.y);
}

#ifdef ZSR_LINES4
// Variance *within* each 2x2 can reveal a wire missed by the current
// grid. A change in mean brightness between flat frames cannot. Require
// a sample near the current surface and a reliable turn as well.
float frameSupport(float4 patch) {
    float4 centered=patch-dot(patch,.25);
    float4 d=abs(patch);
    float nearest=min(min(d.x,d.y),min(d.z,d.w));
    return dot(centered,centered)*(1.-smoothstep(.015,.06,nearest));
}

float phaseSupport(PhasePatch q,float4 camera,float energy,float measured,float trust,float gate) {
    float current=smoothstep(.64/65025.,9./65025.,energy);
    if (q.l.w<=0 || trust<=.99 || gate<=.001) return current;
    float turn=smoothstep(.64,.92,camera.z);
    float strict=turn*smoothstep(.16,.40,camera.y)*smoothstep(.90,1.15,measured);
    float older=frameSupport(q.rb)+frameSupport(q.ri)+frameSupport(q.rk);
    float target=smoothstep(.64/65025.,9./65025.,energy+.042*older);
    float veto=smoothstep(.004,.060,q.stationary);
    float weak=1.-smoothstep(.008,.055,sqrt(energy));
    float protect=turn*smoothstep(.06,.18,q.stationary)*weak;
    return lerp(current*(1.-protect),1.,(1.-veto)*strict*target);
}

// With fewer than four views, a single bad match can dominate the result.
// The far column or row of the previous 2x2 patch changes at a texel
// boundary. Interpolate the signed luma residual at the projected site
// so the departing taps have zero weight there.
float shortWindow(HistorySample s, PhasePatch q, float reliable) {
    float sharp=1.-smoothstep(.145,.25,dep[int2(5,0)]);
    float moving=1.-smoothstep(.04,.16,q.stationary);
    float2 pair=lerp(q.rb.xz,q.rb.yw,q.e.z);
    float prior=lerp(pair.x,pair.y,q.e.w);
    // The luma of the spatial prediction is already in q.h.x. Remove
    // the shift before measuring tint to avoid keeping the projection's
    // three color residuals live across the whole learned path.
    float lumaShift=dot(s.prior.rgb,K709)-q.h.x;
    float3 color=abs((s.prior.rgb-lumaShift)-s.base);
    float tint=10.*max(color.r,max(color.g,color.b));
    float chroma=smoothstep(.25,.70,tint);
    float change;
    // spp counts resident frames, including those from before a shader-
    // detected cut. Follow both links so the new shot starts cold.
    bool ready=spp>=3 && phaseTrust[int2(0,0)]>.99 && phaseTrustOlder[int2(0,0)]>.99;
    [flatten] if (!ready) {
        // At startup and after a cut there is little independent support.
        float mismatch=smoothstep(.30,.84,8.*abs(lumaShift))*s.a.z;
        change=max(smoothstep(.047,.19,abs(prior-dot(q.ra,.25))),
                   mismatch*smoothstep(.15,.45,tint));
    } else {
        // A thin edge may straddle light and dark samples. Allow either
        // within the current patch unless the local field is also poor.
        float2 lo=min(q.ra.xy,q.ra.zw), hi=max(q.ra.xy,q.ra.zw);
        float clipped=clamp(prior,min(lo.x,lo.y),max(hi.x,hi.y));
        float conflict=max(smoothstep(.09,.28,abs(prior)),chroma);
        change=max(smoothstep(.047,.19,abs(prior-clipped)),
                   smoothstep(.48,.94,s.a.w)*conflict);
    }
    float luma=1.-smoothstep(.07,.27,s.a.w)*change;
    return reliable*sharp*moving*luma;
}
#endif

// Use the same projection for each accepted burst. On weak evidence
// preserve the caller's hold or use a bounded history blend.
float4 recurrentPixel(HistorySample s,PhasePatch q,float measured,float trust,float diversity,
                      float2 auxiliary,float gate,float fine,float pin,int2 id,int2 resolution) {
    // Reject a periodic subpixel pattern on nearly flat input.
    float energy=max(0.,q.scale*q.scale-.0009);
#ifdef ZSR_LINES4
    gate*=phaseSupport(q,indexRef[int2(3,0)],energy,measured,trust,gate)*(1.-pin);
#else
    gate*=smoothstep(.64/65025.,9./65025.,energy)*(1.-pin);
#endif
    float3 spatial=s.base;
    [branch] if (pin>.001 && q.h.w<.1)
        spatial=lerp(spatial,area_tex.SampleLevel(lin,s.uv,0).rgb,.4*pin);
    float alpha=1-trust*gate*max(fine,auxiliary.y);
    float4 camera=indexRef[int2(3,0)];
    float3 rgb;
#ifdef ZSR_LINES4
    // Evaluate the stabilizer before the learned projection. q.c already
    // holds the four axial luma differences in the current spatial image.
    // Their mean gives the Laplacian without carrying a second RGB patch.
    float ease=(1.-smoothstep(1.035,1.19,measured))*(1.-smoothstep(.22,.60,camera.z))
              *(1.-smoothstep(.28,.55,camera.y));
    float safe=smoothstep(.25,.85,s.motion)*(1.-pin)*(1.-smoothstep(.18,.65,s.b.z));
    float strength=lerp(.28,.20,saturate(3.*q.h.w));
    float align=1.-smoothstep(.052,.26,s.a.w);
    float detail=clamp(-q.scale*dot(q.c,.25),-.04,.04);
    float stabilize=trust>.99 && s.prior.a>0 && q.l.w>0 ? strength*lerp(safe,gate,.5)*align*ease : 0.;
    // The camera can explain the background but leave some parallax.
    // Blend a short reconstruction into the existing guarded fallback.
    rgb=spatial;
    float reliable=smoothstep(.70,.95,camera.z)*(1.-smoothstep(.055,.125,camera.x));
    float window=0.;
    [branch] if (q.l.w==0 && reliable>0.) window=shortWindow(s,q,reliable);
    float carry=q.l.w>0 ? .43 : lerp(.43,.80,reliable);
    bool project=(q.l.w>0 || window>.001) && s.prior.a>0 && trust>.99 && gate*trust>.001 &&
                 (s.b.w>=.15 || s.b.x>=.28) && (s.motion>=.15 || s.b.x>=.27);
    [branch] if (!project || q.l.w==0) {
        float weight=carry*(1.-smoothstep(.06,.45,s.a.z));
        // Only this fallback reads the clipped residual. Short windows
        // can blend both paths, so they must still clip here. The learned
        // projection uses the original prior and ignores q.f.x.
        s.past=0;
        [branch] if (weight>0. && gate>0. && s.prior.a>0.) {
            float3 bounded = boundHistory(id,resolution,s.prior.rgb,auxiliary.y);
            s.past = (bounded-s.base)*s.prior.a*trust*saturate(1.45-.68*s.a.z);
        }
#else
    [branch] if (q.l.w>0 && s.prior.a>0 && trust>.99 && gate*trust>.001 &&
                 (s.b.w>=.15 || s.b.x>=.28) && (s.motion>=.15 || s.b.x>=.27)) {
        float accept=camera.z>=turnThreshold ? lineSupport(s,camera.z,q.h.w,measured):0;
        rgb=spatial+gate*trust*recurrentModel(s,q,measured,accept,camera.z,diversity,auxiliary);
    } else {
        float weight=.43*(1.-smoothstep(.06,.45,s.a.z));
#endif
        rgb=spatial+gate*weight*s.past;
        float mix=s.prior.a*gate*saturate(1.6*trust-.6)*auxiliary.y*(1.-smoothstep(.15,.65,s.b.z));
        float3 current=lerp(s.base,saturate(rgb),.65);
        float3 filtered=sqrt(lerp(current*current,s.prior.rgb*s.prior.rgb,.72));
        float3 diff=s.prior.rgb-s.base;
        float3 change=abs(diff);
        mix*=1.-smoothstep(.18,.55,max(change.x,max(change.y,change.z))-abs(dot(diff,K709)));
        rgb=lerp(rgb,filtered,mix);
        if (camera.z<turnThreshold) {
            float weak=1.-smoothstep(.10,.40,camera.y);
            float soft=smoothstep(.07,.122,dep[int2(5,0)]);
            float error=max(s.a.w,max(q.j.z,q.l.z));
            float amount=lerp(.18,1.,smoothstep(.063,.32,error));
            rgb=lerp(rgb,s.base,lerp(.68,.72,saturate(3.*q.h.w))*weak*soft*amount);
        }
    }
#ifdef ZSR_LINES4
    [branch] if (project) {
        float accept=camera.z>=turnThreshold ? lineSupport(s,camera.z,q.h.w,measured):0;
        // Reuse samples at their own phases in the fixed-size projection.
        // A,B become A,B,A,B. A,B,C become A,B,C,C. Leave the validity
        // bits intact. Neither color recovery nor the next frame sees a
        // manufactured observation.
        if (q.l.w==0) {
            q.rk=q.j.w>0 ? q.ri : q.rb;
            q.l.xyz=q.j.w>0 ? q.j.xyz : float3(q.e.zw,s.a.w);
            q.ri=q.j.w>0 ? q.ri : q.ra;
            q.j.xyz=q.j.w>0 ? q.j.xyz : float3(q.e.xy*.5,0.);
        }
        float3 delta=gate*trust*recurrentModel(s,q,measured,accept,camera.z,diversity,auxiliary);
        if (q.l.w==0) delta=lerp(rgb-spatial,delta,window);
        rgb=spatial+delta;
    }
#endif
    if (q.l.w>0 && trust>.99 && q.photo0.x>.03 && s.motion>.15)
        rgb=recoverChroma(rgb,q,s,gate,measured);
#ifdef ZSR_LINES4
    float3 error=s.prior.rgb-rgb;
    float limit=max(abs(error.r),max(abs(error.g),abs(error.b)));
    float fade=1.-smoothstep(.056,.14,limit);
    rgb+=(error+.5*detail)*(stabilize*fade);
#endif
    return float4(rgb,alpha);
}
