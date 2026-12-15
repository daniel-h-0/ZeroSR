// Lines 2 fallback for fast rotations. Reuse the same 32x32 samples as Pivot.
// This workgroup runs once per pair, with no sampling of the reference image.
// All lanes reach every barrier, even if part of the screen is blank.
//
// In screen half-widths q is the current location and p = q + v/R its
// correspondent in the previous frame. U is the roll rotation. For a
// pinhole camera turning about a fixed point,
//   (1 - b dot(q,e)/R) p = S/R + U q + n (g-1) dot(q,l)
// S is the center displacement in pixels, e the turn direction before roll,
// d = U e, l and n their perpendiculars. With unknown focal length f in
// pixels, b = |S| R^2/f^2 and g = sqrt(1 + |S| b/R^2). A positive b keeps
// the fitted lens physical. No game camera, lens or jitter input is needed.
groupshared float4 firstCamera;
groupshared float4 turnRhs[64];
#ifdef ZSR_TURN_BATCHES
// Eight sites per lane. The whole camera workgroup uses less than 16 KiB.
groupshared float4 turnHalf[8*64];
#endif

float2 rotate90(float2 p) { return float2(-p.y,p.x); }
float2 orient(float2 p,float2 cs) { return p*cs.x+rotate90(p)*cs.y; }

#ifdef ZSR_LINES3
#include "recurrent_camera.hlsl"
#endif

void fitTurn(uint2 id,uint lane,float4 samples[16]) {
#ifdef ZSR_TURN_BATCHES
    [unroll] for (int i=0;i<8;++i) turnHalf[64*i+lane]=samples[i];
    GroupMemoryBarrierWithGroupSync();
#endif
    float2 grid;
    showB.GetDimensions(grid.x,grid.y);
    float R=2.*grid.x;
    float2 scales=float2(1.,grid.y/grid.x);
    float2 S=0, confidence=0;
    float b=0, twist=0, area=0;
    bool pure=false;
    static const float radii[12]={24,24,24,24,24,24,5,1.5,.60,.40,.13,.09};
    [loop] for (int step=0;step<12;++step) {
        float radius=radii[step];
        if (pure) radius=clamp(2.*radius,.33,6.);
        float2 cs=float2(cos(twist),sin(twist));
        float speed=max(.00001,length(S));
        float2 d=S/speed, e=orient(d,cs*float2(1,-1));
        float2 n=rotate90(d), l=rotate90(e);
        float g=sqrt(1.+speed*b/(R*R));
        float axis=speed*b/(R*(1.+g)); // R (g-1), stable for small bends
        float4 a0=0,a1=0,a2=0,a3=0,a4=0;
        float3 roll=0;
        // Two passes over statically indexed halves. Unrolling all 16
        // sites or dynamically indexing samples[j] both caused private
        // memory traffic on Turnip. Keep the original summation order.
#ifdef ZSR_TURN_BATCHES
        [loop]
#else
        [unroll]
#endif
        for (int start=0;start<16;start+=8) {
            [unroll] for (int i=0;i<8;++i) {
#ifdef ZSR_TURN_BATCHES
                float4 v=start ? samples[i+8] : turnHalf[64*i+lane];
#else
                float4 v=samples[start+i];
#endif
                float2 tile=cameraSite(id,start+i)/32;
                // Use the actual motion texel center, including at 540p.
                float2 q=((floor(tile*grid)+.5)*2/grid-1)*scales;
                float2 p=q+v.xy/R;
                float u=dot(q,e), t=dot(q,l);
                float2 delta=v.xy-S-b*u*p-R*orient(q,cs-float2(1,0))-n*axis*t;
                float e2=dot(delta,delta);
                float weight=v.z;
                if (max(abs(p.x),abs(p.y)/scales.y)>1.02) weight*=step?.01:0.;
                if (step) weight*=rcp(1.+e2/(radius*radius));

                float s2=dot(v.xy,v.xy);
                if (!step && s2>(R*.035)*(R*.035) && dot(q,q)>.0144 && v.w<.09) {
                    // A pure roll preserves radius, even with very large flow.
                    float radial=R*(length(q)-length(p));
                    float k=v.w/.047;
                    float wt=rcp((1.+4.*radial*radial)*(1.+k*k*k*k));
                    float2 u2=float2(dot(q,p),dot(rotate90(q),p))/dot(q,q);
                    roll+=float3(u2,1.)*wt;
                }
                if (step<8) weight*=smoothstep(.006,.032,sqrt(s2)/R);
                if (step<9) {
                    // Reject poorly registered patches while finding the basin.
                    float a=v.w/.018;
                    weight*=rcp(1.+a*a*a*a*a*a);
                }
                // Linearize with respect to bend and R*twist. Hold the shift
                // direction fixed within a step and recompute it at the next.
                float2 jb=p*u+n*(t*speed/(2.*g*R));
                float2 jr=step ? -d*t+n*(g*u)-p*(b*t/R) : 0;
                if (pure) {
                    jr=rotate90(orient(q,cs));
                    float off=R*(length(q)-length(p));
                    weight*=rcp(1.+off*off);
                }
                float2 r=weight*delta;
                float scale=1.+7.*smoothstep(.1,.41,abs(twist));
                a0+=float4(weight,v.z*saturate(1.4-3*e2/scale),weight*q);
                a1.xyz+=weight*pivotOuter(q);
                a2+=weight*float4(jb,jr);
                a3.xyz+=weight*float3(dot(jb,jb),dot(jb,jr),dot(jr,jr));
                a4+=float4(r,dot(r,jb),dot(r,jr));
                // Only the predicted overlap can contribute correct matches.
                float2 est=p-delta/(R*max(.38,1.-b*u/R));
                a3.w+=float(max(abs(est.x),abs(est.y)/scales.y)<1.);
            }
        }
        a1.w=roll.z;
        support[lane]=roll.xy;
        fit0[lane]=a0; fit1[lane]=a1; fit2[lane]=a2;
        pivotMoment[lane]=a3; turnRhs[lane]=a4;
        GroupMemoryBarrierWithGroupSync();
        [unroll] for (uint stride=32;stride>0;stride>>=1) {
            if (lane<stride) {
                fit0[lane]+=fit0[lane+stride];
                fit1[lane]+=fit1[lane+stride];
                fit2[lane]+=fit2[lane+stride];
                pivotMoment[lane]+=pivotMoment[lane+stride];
                turnRhs[lane]+=turnRhs[lane+stride];
                support[lane]+=support[lane+stride];
            }
            GroupMemoryBarrierWithGroupSync();
        }

        confidence=fit0[0].xy/max(.33*1024,pivotMoment[0].w);
        float norm=rcp(max(1.,fit0[0].x));
        float3 cov=fit1[0].xyz*norm-pivotOuter(fit0[0].zw*norm);
        area=(cov.x*cov.z-cov.y*cov.y)/(scales.y*scales.y);
        // Eliminate the constant shift by centering both Jacobian columns.
        float4 J=fit2[0]*norm;
        float3 H=pivotMoment[0].xyz*norm-pivotOuter(J.xz)-pivotOuter(J.yw);
        float4 r=turnRhs[0]*norm;
        float2 rhs=r.zw-r.x*J.xz-r.y*J.yw;
        float2 move=pivotMul(pivotInverse(H+float3(.0001,0,.0001)),rhs);
        float newB=step ? clamp(b+move.x,0,min(.9*R,8.*speed)) : 0;
        float newT=clamp(twist+move.y/R,-.75,.75);
        S+=r.xy-(newB-b)*J.xy-(R*(newT-twist))*J.zw;
        b=step ? newB : min(.9*R,.5*length(S));
        if (!step && fit1[0].w>14 && abs(support[0].y)>.03*fit1[0].w &&
            length(support[0])>.98*fit1[0].w) {
            pure=true;
            twist=atan2(support[0].y,support[0].x);
            S=0; b=0;
        } else if (pure) {
            twist+=r.w/(R*max(1.e-8,pivotMoment[0].z*norm));
            S=0; b=0;
        } else twist=newT;
        GroupMemoryBarrierWithGroupSync();
    }

    float minFit=.011;
#ifdef ZSR_LINES3
    // The workgroup reductions give all lanes the same branch.
    bool weak=!pure && firstCamera.z<.66 && confidence.y>.033 && confidence.x>.003 && area>.0017;
#ifdef ZSR_LINES4
    // |S| b/R is about twice the second-order displacement at the
    // screen edge. Refine supported fast turns and pure rolls. A small
    // rotation in a scene with parallax can fit the foreground better
    // before this global correction.
    bool refine=pure || (confidence.y>.23 && (length(S)*b>R || abs(twist)>.07));
    float photo=0.;
    if (weak || refine) {
        photo=verifyCamera(id,lane,S,b,twist,scales,R,confidence,pure,refine);
        if (weak) minFit=.005;
    }
#else
    if (weak) {
        verifyCamera(id,lane,S,b,twist,scales,R,confidence,false,false);
        minFit=.005;
    }
#endif
#endif
    if (!lane) {
        float speed=max(.00001,length(S));
        float focalSquared=speed/max(.00001,b);
        bool good=confidence.x>(pure?.004:minFit) && confidence.y>(pure?.067:.115)
               && area>(pure?.0012:.004)
               && ((focalSquared>.11 && focalSquared<18 && b>3) ||
                   (abs(twist)>.02 && speed<1.8 && b<1.8));
        bool better=firstCamera.z<.92 || confidence.y-firstCamera.y>.04 || confidence.x>firstCamera.x;
        // Reuse the existing Legendre expansion and perspective divide.
        float2 cs=float2(cos(twist),sin(twist));
        float2 d=S/speed, e=orient(d,cs*float2(1,-1));
        float2 n=rotate90(d), l=rotate90(e);
        float axis=speed*b/(R*(1.+sqrt(1.+speed*b/(R*R))));
        float2 bend=e*b;
        float2 x=R*float2(cs.x-1,cs.y)+axis*l.x*n;
        float2 y=R*float2(-cs.y,cs.x-1)+axis*l.y*n;
        float4 A=float4(S+bend*scales*scales/3.,x/1.732051);
        float4 B=float4(y/1.732051,bend.yx/3.)*scales.y;
        float4 C=float4(bend.x,0,0,bend.y*scales.y*scales.y)*sqrt(4./45);
        if (good && better && all(isfinite(A)) && all(isfinite(B)) && all(isfinite(C))) {
            if (pure) confidence.y*=3.;
#ifdef ZSR_LINES4
            // Image agreement can strengthen a chosen turn. It cannot
            // substitute for the initial geometric checks above.
            if (refine) confidence.y=max(confidence.y,.68*photo);
#endif
            recordFit(A,B,C,float4(saturate(confidence),1,0));
        }
    }
}
