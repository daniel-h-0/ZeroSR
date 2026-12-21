// Causal reconstruction on top of one spatial CNN. All displacements are current-to-previous
// in input pixels. The network sees only features made from the presented colour frames.
#include "history_weights.hlsl"
#ifdef ZSR_RESOLVE
#include "resolve_weights.hlsl"
#ifdef ZSR_MATCH
#include "matched_weights.hlsl"
#endif
#else
#include "phase_weights.hlsl"
#endif
#ifdef ART_AREA
#include "art_area_weights.hlsl"
#else
#include "area_weights.hlsl"
#endif

RWTexture2D<float4> historyField : register(u4);

// Current-to-previous endpoint hints in source pixels. The last row covers
// a partial tile. Normalize against the padded extent, not the image height.
float4 pairHint(float2 uv, float2 size) {
    return showA.SampleLevel(lin, uv*size/(32*ceil(size/32)), 0);
}

// Smooth both images equally. Sampling just the previous frame between texels biases small
// velocities toward integer pixels. Store the smoothed luma and its two derivatives together.
[numthreads(8,8,1)]
void HistoryGradient(uint3 id : SV_DispatchThreadID) {
    float2 n; cur.GetDimensions(n.x, n.y);
    float2 uv = (id.xy + 0.5) / n;
    float2 h = 0.75 / n;
    float a = cur.SampleLevel(lin, uv - h, 0);
    float b = cur.SampleLevel(lin, uv + float2(h.x, -h.y), 0);
    float c = cur.SampleLevel(lin, uv + float2(-h.x, h.y), 0);
    float d = cur.SampleLevel(lin, uv + h, 0);
    float3 g = float3((a+b+c+d)*0.25, (b+d-a-c)/3, (c+d-a-b)/3);
    // Accumulate evidence of a screen-locked edge. Compare its direction and
    // brightness at the *same* screen position, irrespective of the estimated flow.
    float stability = 0;
    if (level) {
        float4 prior = aux[id.xy];
#ifdef ZSR_LINES
        // After a cut the first frame's actual edges are still valid.
        // Its running stationary-edge score includes the previous shot.
        if (dep[int2(0,0)]==0) prior.w=0;
#endif
        float change = abs(g.x-prior.x)+length(g.yz-prior.yz);
        float stable = saturate((length(g.yz)-0.05)*16)*saturate(1.7-19*change);
        stability = lerp(prior.w,stable,0.4);
    }
    historyField[id.xy] = float4(g,stability);
}

// Test the initial displacement against smoothed brightness and gradients.
// Cap the contribution of a single outlier on a newly exposed surface.
float pairCost(float2 uv, float2 n, float2 v, float pitch) {
    float error=0;
    [unroll] for (int j=-1;j<=1;++j) [unroll] for (int i=-1;i<=1;++i) {
        float2 p=uv+float2(i,j)*pitch/n;
        float3 a=area_tex.SampleLevel(lin,p,0).xyz;
        float3 b=search_tex.SampleLevel(lin,p+v/n,0).xyz;
        error+=min(.185,abs(a.x-b.x)+.25*(abs(a.y-b.y)+abs(a.z-b.z)));
    }
    return error;
}
float2 chooseMotion(float2 uv, float2 n) {
    float2 center=round(uv*n/32-.5)+.5;
    float4 pair=pairHint(uv,n);
    float2 best=pair.xy;
    float score=pairCost(uv,n,best,3);
    // Compare the eight surrounding tiles, stationary and camera motion.
    // Interpolation across a boundary can invent a third object's velocity.
    [loop] for (int i=0;i<10;++i) {
        float2 q=center+float2(i%3-1,i/3-1);
        float2 v=i==9 ? pair.zw : i==4 ? 0 : pairHint(32*q/n,n).xy;
        float error=pairCost(uv,n,v,3)+.00065*min(6,length(v-pair.xy));
        if (error<score) {best=v;score=error;}
    }
    // Give the nearest tile the same unpenalized test as the smooth seed.
    float2 own=pairHint(32*center/n,n).xy;
    return pairCost(uv,n,own,3)<score ? own : best;
}

// Camera-only records put the camera in both halves of each hint.
// A separate moving layer may be outside the local fit's reach. Only
// when the best seed fails, probe up to one hint tile along each axis.
float2 checkedMotion(float2 uv, float2 n, bool recover) {
    float2 v=chooseMotion(uv,n);
    float4 hint=pairHint(uv,n);
    [branch] if (!recover || any(hint.xy!=hint.zw)) return v;
    float score=pairCost(uv,n,v,4);
    [branch] if (score>.16) {
        [loop] for (int i=0;i<32;++i) {
            float u=(1+i/4)*((i&2)?-4.:4.);
            float2 trial=(i&1)?float2(u,0):float2(0,u);
            float cost=pairCost(uv,n,trial,4);
            if (cost<score) { score=cost; v=trial; }
        }
    }
    return v;
}

#ifdef ZSR_LINES
// Bridge checked 32-pixel endpoint hints to the 4-pixel local fit.
// A 16-pixel grid amortizes the expensive hint selection and gives
// each small patch four alternatives without averaging across edges.
float2 seekBridge(float2 uv, float2 n, float2 seed, float step) {
    float score=pairCost(uv,n,seed,4);
    float2 best=seed;
    static const float2 offsets[4]={float2(-1,0),float2(1,0),float2(0,-1),float2(0,1)};
    [loop] for (int i=0;i<4;++i) {
        float2 v=seed+step*offsets[i];
        float cost=pairCost(uv,n,v,4);
        if (cost<score) { best=v; score=cost; }
    }
    return best;
}
[numthreads(8,8,1)]
void HistoryBridge(uint3 id : SV_DispatchThreadID) {
    uint2 grid; out_motion.GetDimensions(grid.x,grid.y);
    if (any(id.xy>=grid)) return;
    float2 n; area_tex.GetDimensions(n.x,n.y);
    float2 uv=(id.xy+.5)/grid;
    float2 v=checkedMotion(uv,n,true);
    v=seekBridge(uv,n,v,3.5);
    v=seekBridge(uv,n,v,1.75);
    [loop] for (int step=0;step<2;++step) {
        float3 g=0; float2 r=0;
        [loop] for (int j=-2;j<=2;++j) for (int i=-2;i<=2;++i) {
            float2 p=uv+float2(i,j)*3/n;
            float3 a=area_tex.SampleLevel(lin,p,0).xyz;
            float3 b=search_tex.SampleLevel(lin,p+v/n,0).xyz;
            float2 df=(a.yz+b.yz)*.5;
            float e=a.x-b.x;
            float w=rcp(1.+.12*(i*i+j*j)+144.*e*e);
            g+=w*float3(df.x*df.x,df.x*df.y,df.y*df.y);
            r+=w*e*df;
        }
        g.xz+=.00013+.005*(g.x+g.z);
        float2 dv=float2(g.z*r.x-g.y*r.y,g.x*r.y-g.y*r.x)/max(1.e-10,g.x*g.z-g.y*g.y);
        v+=clamp(.94*dv,-1.4,1.4);
    }
    out_motion[id.xy]=v;
}

float2 chooseBridge(float2 uv, float2 n) {
    float2 grid; coarse.GetDimensions(grid.x,grid.y);
    float2 origin=floor(uv*grid-.5)+.5;
    float2 best=0;
    float score=1e8;
    [loop] for (int i=0;i<5;++i) {
        float2 q=(origin+float2(i%2,i/2))/grid;
        float2 v=i==4 ? pairHint(uv,n).xy : coarse.SampleLevel(pnt,q,0);
        float cost=pairCost(uv,n,v,4);
        if (cost<score) { best=v; score=cost; }
    }
    return best;
}
#endif

// Robust, regularized Lucas-Kanade on overlapping windows. One fit per 4x4 source pixels.
// Neighbouring cells that disagree remain visible to the reconstruction as low confidence.
[numthreads(8,8,1)]
void HistoryRefine(uint3 id : SV_DispatchThreadID) {
    float2 n, grid; area_tex.GetDimensions(n.x, n.y); historyField.GetDimensions(grid.x, grid.y);
    float2 uv = (id.xy + 0.5) / grid;
#ifdef ZSR_LINES
    float2 v=chooseBridge(uv,n);
#else
    float2 v;
    // Only shared Lines asks for the same recovery used on the Bridge grid.
    [branch] if (flags==2) v=checkedMotion(uv,n,knob>0);
    else v = flags ? pairHint(uv,n).xy : 2*coarse.SampleLevel(pnt, uv, 0);
#endif
    float error = 0, textureEnergy = 0;
    [loop] for (int it=0; it<(level ? 1 : 3); ++it) {
        float3 g = 0; float2 r = 0; error = 0;
        [loop] for (int j=-3; j<=3; ++j) for (int i=-3; i<=3; ++i) {
            float2 q = uv + float2(i,j)*2/n;
            float3 a = area_tex.SampleLevel(lin, q, 0).xyz;
            float3 b = search_tex.SampleLevel(lin, q+v/n, 0).xyz;
            float2 xy = (a.yz+b.yz)*0.5;
            float e = a.x-b.x;
            float w = rcp(1 + 0.08*(i*i+j*j) + 768*e*e);
            g += w*float3(xy.x*xy.x,xy.x*xy.y,xy.y*xy.y);
            r += w*xy*e;
            error += abs(e);
        }
        // Evidence before regularization. A flat sky may have zero error
        // for every displacement, including a wrong stationary guess.
        textureEnergy=g.x+g.z;
        g.xz += 0.00012 + 0.005*(g.x+g.z);
        float2 dv = float2(g.z*r.x-g.y*r.y, g.x*r.y-g.y*r.x)/max(1e-10,g.x*g.z-g.y*g.y);
        if (!level) v += clamp(dv*0.9, -0.7, 0.7);
    }
    // Only a Pivot 2 local field can use W for this intermediate.
    // Consensus writes the squared length back for the history sampler.
    historyField[id.xy] = float4(v, error/49, spp ? textureEnergy : dot(v,v));
}

// Fit a smooth image-space motion model to a stratified sample of the measured
// flow. Quadratic terms cover camera turns. No field of view or pose is supplied.
groupshared float4 fit0[64], fit1[64], fit2[64];
groupshared float2 support[64];

// Both solvers use the same 32x32 sample positions. Only Pivot 2
// groups neighboring samples in a lane to test for coherent residuals.
float2 cameraSite(uint2 id, int index) {
    float2 tile=float2(index%4,index/4);
#ifdef ZSR_PIVOT2
    return 4*id+tile+.5;
#else
    return id+8*tile+.5;
#endif
}
#ifdef ZSR_PIVOT
groupshared float4 pivotMoment[64];
#ifdef ZSR_PIVOT2
groupshared float2 pivotEnergy[64];
#endif
// Packed symmetric 2x2 matrices in xx, xy, yy order.
float3 pivotInverse(float3 m) {
    return float3(m.z,-m.y,m.x)/max(1e-12,m.x*m.z-m.y*m.y);
}
float2 pivotMul(float3 m,float2 p) { return m.xy*p.x+m.yz*p.y; }
float3 pivotOuter(float2 v) { return v.xxy*v.xyy; }
float3 pivotLinear(float2 shift,float2 bend,float roll,float invWidth) {
    // Second-order terms from orthogonality of the camera rotation.
    return float3(shift.y*bend.y-roll*roll,-.5*dot(shift,bend.yx),shift.x*bend.x-roll*roll)*invWidth;
}

#ifdef ZSR_LINES3
groupshared float4 chosenCamera[4];
#endif
void recordFit(float4 a,float4 b,float4 c,float4 score) {
#ifdef ZSR_LINES3
    // The last stage still needs all four coefficients in this workgroup.
    chosenCamera[0]=a;
    chosenCamera[1]=b;
    chosenCamera[2]=c;
    chosenCamera[3]=score;
#else
    historyField[uint2(0,0)]=a;
    historyField[uint2(1,0)]=b;
    historyField[uint2(2,0)]=c;
    historyField[uint2(3,0)]=score;
#endif
}

#ifdef ZSR_LINES2
#include "turn.hlsl"
#endif

// All lanes follow the same six reductions. Reuse the 32x32 stratified
// flow samples and the polynomial fit. Only the camera block changes.
void fitPivot(uint2 id, uint lane, float4 v[16], float4 a, float4 b, float4 c, float2 agree) {
    float2 grid; showB.GetDimensions(grid.x,grid.y);
    float aspect=grid.y/grid.x;
    float invWidth=.25/grid.x; // Local flow has one entry per 4x4 source pixels.
    float2 s=float2(1,aspect);
    float2 s2=s*s;
    float sigma=sqrt(4./45);
    float2 variance=sigma*sigma*float2(1,s2.y)+float2(s2.y,1)/9;
    // Project the old quadratic coefficients onto the radial basis.
    float2 bend=(float2(c.x,c.w)*sigma*s+b.wz*s.yx/3)/(variance*s);
    float2 shift=a.xy-bend*s2/3;
    float roll=1.732051*(a.w-aspect*b.x)/(1+aspect*aspect);

    // Fit translation on the optical axis, roll and the two curvature terms.
    // For q in screen radii, (-qy,qx) and q are orthogonal, so the normal
    // equations have no roll-curvature block. Eliminate both to solve 2x2.
    float2 confidence=0;
    float shear=0;
#ifdef ZSR_PIVOT2
    float coherence=0, excess=0, spread=0;
    float weakStart=1-smoothstep(.08,.13,agree.y);
    float scale=grid.x*(18./320.);
#endif
    // If the polynomial missed a fast turn, even correct displacements
    // can be tens of pixels from its prediction. Start close to ordinary
    // least squares, then tighten to the same subpixel loss as a warm fit.
    float wide=1-smoothstep(.20,.50,agree.y);
    static const float radii[6]={.88,.39,.23,.16,.12,.09};
    static const float broad[6]={96,3,1,.40,.13,.09};
    [loop] for(int k=0;k<6;++k) {
        float radius=lerp(radii[k],broad[k],wide);
        float4 w0=0,w1=0,w2=0,w3=0;
        float2 right=0;
        float energy=0;
        float3 coeff=pivotLinear(shift,bend,roll,invWidth);
        [unroll] for(int j=0;j<16;++j) {
            float2 uv=cameraSite(id,j)/32;
            float2 q=((floor(uv*grid)+.5)*2/grid-1)*s;
            float2 tangent=float2(-q.y,q.x);
            float curve=dot(bend,q);
            float2 predicted=shift+roll*tangent+curve*q+pivotMul(coeff,q);
            float2 delta=v[j].xy*(1-curve*(2*invWidth))-predicted;
            float e=dot(delta,delta);
            float weight=v[j].z*rcp(1+e/(radius*radius));
#ifdef ZSR_PIVOT2
            // A blank region can vote for zero motion on a fast turn.
            // Use the faster matches to initialize a weak fit. The final
            // steps and confidence tests are independent of this speed bias.
            if (k<4) {
                float speed2=dot(v[j].xy,v[j].xy);
                weight*=lerp(1,speed2/(speed2+scale*scale),weakStart);
            }
#endif
            float2 r=delta*weight;
            float3 moment=weight*pivotOuter(q);
            float2 grad=q*dot(q,r);
            w0+=float4(weight,v[j].z*saturate(1.4-3*e),weight*tangent);
            w1+=float4(moment,grad.x);
            w2+=float4(dot(q,q)*moment,grad.y);
            w3+=float4(r*q.x,r*q.y);
            right+=r;
            energy+=dot(r,r);
        }
        fit0[lane]=w0; fit1[lane]=w1; fit2[lane]=w2;
        pivotMoment[lane]=w3; support[lane]=right;
#ifdef ZSR_PIVOT2
        // Each lane owns a contiguous 4x4 patch. Independent alignment
        // errors tend to cancel. A coherent lateral shift survives the sum.
        pivotEnergy[lane]=float2(dot(right,right),energy);
#endif
        GroupMemoryBarrierWithGroupSync();
        [unroll] for(uint stride=32;stride>0;stride>>=1) {
            if(lane<stride) {
                fit0[lane]+=fit0[lane+stride];fit1[lane]+=fit1[lane+stride];
                fit2[lane]+=fit2[lane+stride];pivotMoment[lane]+=pivotMoment[lane+stride];
                support[lane]+=support[lane+stride];
#ifdef ZSR_PIVOT2
                pivotEnergy[lane]+=pivotEnergy[lane+stride];
#endif
            }
            GroupMemoryBarrierWithGroupSync();
        }
        confidence=fit0[0].xy/1024;
        float norm=rcp(max(1.,fit0[0].x));
#ifdef ZSR_PIVOT2
        float2 energySum=pivotEnergy[0];
        coherence=energySum.x/max(.000001,energySum.y);
        // Remove the energy expected from uncorrelated errors. The 64
        // equally sized patches turn this into a squared shift in input pixels.
        excess=64*max(0.,energySum.x-energySum.y)*norm*norm;
#endif
        float2 t=fit0[0].zw*norm;
        // C couples center and curvature. K and ir are inverse curvature
        // and roll blocks. Regularize all three blocks after normalization.
        float3 C=fit1[0].xyz*norm;
        float3 K=pivotInverse(fit2[0].xyz*norm+float3(.001,0,.001));
        float2 vg=float2(fit1[0].w,fit2[0].w)*norm;
        float4 mixed=pivotMoment[0]*norm;
        float vr=mixed.y-mixed.z;
        float ir=rcp(C.x+C.z+.001);
        float2 lx=pivotMul(C,pivotMul(K,C.xy));
        float3 sandwich=float3(lx,dot(C.yz,pivotMul(K,C.yz)));
        float3 solve=pivotInverse(float3(1.001,0,1.001)-ir*pivotOuter(t)-sandwich);
        float2 stepT=pivotMul(solve,support[0]*norm-(ir*vr)*t-pivotMul(C,pivotMul(K,vg)));
        float stepR=(vr-dot(t,stepT))*ir;
        // Near convergence, favor roll measured along the dominant motion.
        // Recenter the correction if the good samples are off to one side.
        if(k>=3) {
            float2 spin=(float2(-mixed.z,mixed.y)-t*(support[0]*norm))/max(.005,C.zx-t*t);
            float2 direction=abs(shift)/max(.00001,length(shift));
            float2 emphasis=smoothstep(.55,.90,direction);
            float fixRoll=0.76*dot(emphasis,spin-stepR);
            shift-=t*fixRoll;
            roll+=fixRoll;
        }
        // A bad initial fit can leave the curvature lagging even after
        // the center converged. After the broadest pass, overrelax only
        // the uncertain starts. Keep the well-supported path unchanged.
        float gain=1+(k>0 ? .6*wide : 0);
        shift+=gain*stepT;
        roll+=gain*stepR;
        bend+=gain*pivotMul(K,vg-pivotMul(C,stepT));
        shear=length(mixed);
#ifdef ZSR_PIVOT2
        float3 covariance=C-pivotOuter(float2(t.y,-t.x));
        spread=(covariance.x*covariance.z-covariance.y*covariance.y)/s2.y;
#endif
        GroupMemoryBarrierWithGroupSync();
    }

    if(lane==0) {
        // In a pure turn, curvature and the center displacement agree
        // after roll. Test the inferred focal length, residual shear and
        // support before nudging the estimate towards that constraint.
        float2 ideal=shift+float2(shift.y,-shift.x)*roll*(2*invWidth);
        float focalSquared=dot(ideal,bend)/max(.00001,dot(bend,bend));
        float offset=length(ideal-bend*focalSquared);
        float tilt=length(bend*s*sqrt(variance));
        float power=smoothstep(.40,1.05,tilt)*smoothstep(.16,.35,focalSquared)*(1-smoothstep(4.,8.,focalSquared));
        // A small sideways camera step can fit the center of the image
        // while leaving a coherent first-order error across the screen.
        float retained=1-smoothstep(.008,.011,shear/(.4+tilt));
#ifdef ZSR_PIVOT2
        // Repeating textures can bias a whole patch. Require strong
        // correlation or broad agreement on the turn. With few inliers
        // the squared sum is less sensitive. Allow moderate correlation
        // there only when the residual itself is substantial.
        float reliable=max(smoothstep(.80,.91,confidence.y),smoothstep(6.1,7.8,coherence));
        float limited=1-smoothstep(.34,.49,confidence.y);
        reliable=max(reliable,limited*smoothstep(.043*.043,.064*.064,excess));
        float risk=smoothstep(2.95,4.4,coherence)*reliable*smoothstep(.018*.018,.034*.034,excess);
        float fit=smoothstep(-.016,.008,confidence.y-agree.y)*smoothstep(1.83,2.50,tilt);
        float plausible=(1-smoothstep(.012,.023,shear/(.4+tilt)))*(1-smoothstep(.14*.14,.23*.23,excess));
        power*=lerp(retained,fit*plausible,risk);
#else
        power*=retained;
#endif
        power*=1-smoothstep(.018,.078,offset/(1.+length(shift)));
        // Foreshortening reduces the number of good block translations
        // at the rim of a fast turn. Require substantial curvature before
        // relaxing support and keep all geometry and local checks.
        float rapid=wide*smoothstep(1.1,3.,tilt);
        float supportFit=smoothstep(.36-.08*rapid,.54-.13*rapid,confidence.y)
                        *smoothstep(.064-.016*rapid,.16-.045*rapid,confidence.x);
#ifdef ZSR_PIVOT2
        // A minority can still constrain a turn when its inliers span
        // both axes. Reject a tight patch or a single moving stripe.
        float sparse=rapid*smoothstep(.003,.009,spread)
                    *smoothstep(.18,.25,confidence.y)*smoothstep(.037,.067,confidence.x)
                    *(1-smoothstep(.003,.007,shear/(.4+tilt)));
        power*=max(supportFit,sparse);
        float accept=smoothstep(.235,.72,power);
        power=lerp(power,accept,risk);
        // With a camera hint available, avoid a weak blend of two
        // incompatible projections. Require independent local evidence
        // for a steep turn and a better fit than the polynomial.
        if (level==2) {
            float gain=smoothstep(.05,.25,confidence.y-agree.y);
            float strong=smoothstep(.86,2.,tilt)*(1-risk)*smoothstep(.16,.75,power);
            power=lerp(power,1.,strong*gain);
        }
#else
        power*=supportFit;
#endif
        bend=lerp(bend,ideal/max(.16,focalSquared),0.56);
        float3 m=pivotLinear(shift,bend,roll,invWidth);
        float4 outA=float4(shift+bend*s2/3,float2(m.x,m.y+roll)/1.732051);
        float4 outB=float4(float2(m.y-roll,m.z)*(aspect/1.732051),bend.yx*(aspect/3));
        float4 outC=float4(bend.x,0,0,bend.y*s2.y)*sigma;
        // Reject an unusable solve before mixing. A zero multiplier alone
        // would still propagate a nonfinite coefficient.
        if (!(power>0) || !all(isfinite(outA)) || !all(isfinite(outB)) || !all(isfinite(outC))) {
            outA=a; outB=b; outC=c; confidence=agree; power=0;
        }
#ifdef ZSR_PIVOT2
        // Final channel is the local correction strength for this pair.
        float correction=power>0 ? risk : 0;
#else
        float correction=confidence.x;
#endif
        recordFit(lerp(a,outA,power),lerp(b,outB,power),lerp(c,outC,power),
                  float4(lerp(agree,confidence,power),power,correction));
#ifdef ZSR_LINES2
        firstCamera=float4(lerp(agree,confidence,power),power,correction);
#endif
    }
}
#endif

// Constant, linear and quadratic Legendre terms have unit mean square
// over the screen. This keeps the fit well scaled even at different sizes.
float3 basis2(float2 p) {
    return float3(3*p.x*p.y, 3.354102*(p*p-1.0/3));
}
[numthreads(8,8,1)]
void HistoryCamera(uint3 id : SV_DispatchThreadID, uint lane : SV_GroupIndex) {
    float4 a=0,b=0,c=0;
    float4 v[16];
    [unroll] for (int i=0;i<16;++i) {
        float2 q=cameraSite(id.xy,i)/32;
        float4 tap=showB.SampleLevel(pnt,q,0);
#ifdef ZSR_PIVOT2
        v[i]=float4(tap.xy,smoothstep(.000003,.000044,tap.w),tap.z);
#else
        v[i]=float4(tap.xy,1.,0.);
#endif
    }
    float2 agree=0;
    [loop] for (int iter=0;iter<10;++iter) {
        float4 da=0, db=0, dc=0;
        float2 sum=0;
        // Shrink the robust loss from large capture range to subpixel inliers.
        float radius=max(.30,8.0*exp2(-iter*.80));
        [unroll] for (int j=0;j<16;++j) {
            float2 p=cameraSite(id.xy,j)/16-1;
            float3 u=basis2(p);
            float2 d=v[j].xy-a.xy-1.732051*(p.x*a.zw+p.y*b.xy)-u.x*b.zw-u.y*c.xy-u.z*c.zw;
            float e=dot(d,d);
            // Keep the original polynomial step. Discount blank samples
            // in the inlier vote used to trust it and initialize rotation.
            float w=rcp(1+e/(radius*radius));
            float2 r=w*d;
            sum+=float2(w,v[j].z*saturate(1.4-3*e));
            da+=float4(r,r*(1.732051*p.x));
            db+=float4(r*(1.732051*p.y),r*u.x);
            dc+=float4(r*u.y,r*u.z);
        }
        fit0[lane]=da; fit1[lane]=db; fit2[lane]=dc; support[lane]=sum;
        GroupMemoryBarrierWithGroupSync();
        [unroll] for (uint k=32;k>0;k>>=1) {
            if (lane<k) {
                fit0[lane]+=fit0[lane+k];fit1[lane]+=fit1[lane+k];fit2[lane]+=fit2[lane+k];
                support[lane]+=support[lane+k];
            }
            GroupMemoryBarrierWithGroupSync();
        }
        agree=support[0]/1024;
        // Cap the step when the sample has little agreement. The next
        // iteration must not reuse shared memory until all lanes have read it.
        float stepSize=.96/max(512,support[0].x);
        a+=fit0[0]*stepSize;
        b+=fit1[0]*stepSize;
        c+=fit2[0]*stepSize;
        GroupMemoryBarrierWithGroupSync();
    }
#ifdef ZSR_PIVOT
    fitPivot(id.xy,lane,v,a,b,c,agree);
#ifdef ZSR_LINES2
    // The vote is a workgroup reduction, hence the same on every lane.
    GroupMemoryBarrierWithGroupSync();
    if (agree.y<.20) fitTurn(id.xy,lane,v);
#ifdef ZSR_LINES3
    measureParallax(id.xy,lane);
#endif
#endif
#else
    if(lane==0) {
        historyField[uint2(0,0)]=a;
        historyField[uint2(1,0)]=b;
        historyField[uint2(2,0)]=c;
        historyField[uint2(3,0)]=float4(agree,0,0);
    }
#endif
}
#ifdef ZSR_LINES
static const float turnThreshold = .66;
#define ZSR_STROKE_REPAIR_BIT 1u
#define ZSR_FILTERED_EDGE_BIT 2u
#define ZSR_RECOVERY_SHIFT 2u
#define ZSR_RECOVERY_MASK 3u
#define ZSR_EDGE_GUARD_BIT 16u
uint displayFlags() { return uint(dep[int2(4,0)]); }
#endif
#ifdef ZSR_PIVOT
// The motion pass reads the camera from t5. Lines evaluates the same
// projection at the output pixel using a separate binding at t15.
float2 projectedMotion(float2 uv, float4 a, float4 b, float4 c, float rotation) {
    float2 p=uv*2-1;
    float3 u=basis2(p);
    float2 raw=a.xy+1.732051*(p.x*a.zw+p.y*b.xy)+u.x*b.zw+u.y*c.xy+u.z*c.zw;
    float2 grid; showB.GetDimensions(grid.x,grid.y);
    float2 gh=float2(c.x*3.354102,b.z*3);
    return raw/max(.75,1-dot(gh,p)*rotation*(.5/grid.x));
}
#endif
float2 predictCamera(float2 uv) {
    float4 a=aux[int2(0,0)],b=aux[int2(1,0)],c=aux[int2(2,0)];
#ifdef ZSR_PIVOT
    return projectedMotion(uv,a,b,c,aux[int2(3,0)].z);
#else
    float2 p=uv*2-1;
    float3 u=basis2(p);
    return a.xy+1.732051*(p.x*a.zw+p.y*b.xy)+u.x*b.zw+u.y*c.xy+u.z*c.zw;
#endif
}

#ifdef ZSR_LINES4
// A disagreement along the direction of travel matters even when both
// vectors are fast. Limit the sensitivity for shifts under two pixels.
float alongSlide(float2 local, float2 other) {
    return abs(dot(local-other,local))/max(4.,dot(local,local));
}

float movingSlide(float2 v) {
    return smoothstep(.42,.88,max(abs(v.x),abs(v.y)));
}
#endif

// Combine nearby estimates only if they describe a common translation. Preserve
// an independent foreground whose displacement is outside that neighbourhood.
[numthreads(8,8,1)]
void HistoryConsensus(uint3 id : SV_DispatchThreadID) {
    uint2 n; showB.GetDimensions(n.x,n.y);
    if (any(id.xy>=n)) return;
    float4 c = showB[id.xy];
    float3 acc = 0;
    float2 uv=(id.xy+.5)/n;
    float2 size; area_tex.GetDimensions(size.x,size.y);
    float2 camera=flags==2 ? pairHint(uv,size).zw : flags ? predictCamera(uv) : 0;
    float supportWeight=flags==2 ? 1 : flags ? smoothstep(.50,.62,aux[int2(3,0)].y) : 0;
#ifdef ZSR_PIVOT
    float rotation=flags==1 ? aux[int2(3,0)].z : 0;
#ifdef ZSR_PIVOT2
    if (flags==1) supportWeight=max(supportWeight,rotation*smoothstep(.18,.25,aux[int2(3,0)].y));
#else
    if (flags==1) supportWeight=max(supportWeight,rotation*smoothstep(.31,.455,aux[int2(3,0)].y));
#endif
#endif
    float confidence=supportWeight*smoothstep(.40,1.60,length(camera));
    float agreement = 0;
#ifdef ZSR_LINES4
    // Save the threshold before the camera's local correction.
    float slowLimit = .08*dot(camera,camera);
#endif
#ifdef ZSR_LINES
    float sameLayer = 0;
#endif
#ifdef ZSR_SUPPORT
    float support = 0;
#endif

#ifdef ZSR_PIVOT2
    float2 di=0,dj=0;
    float risk=rotation>0 ? aux[int2(3,0)].w : 0;
    float3 correction=0;
#ifdef ZSR_LINES3
    // Trust coherent parallax across regions over a single residual.
    float coherent=smoothstep(.052,.089,aux[int2(3,0)].x);
    float strength=rotation>=.66 ? lerp(.19,1.28,coherent) : 0;
    float4 local=0;
    float expanded=max(risk,strength);
#else
    float expanded=risk;
#endif
    [branch] if (expanded>0) {
        // Differentiate the fitted displacement, including the perspective
        // divide. Scale the change with the accepted rotation strength.
        float4 a=aux[int2(0,0)],b=aux[int2(1,0)],c2=aux[int2(2,0)];
        float2 pointXY=uv*2-1;
        float2 g=float2(c2.x*3.354102,b.z*3)*rotation*(.5/n.x);
        float s=rcp(max(.75,1-dot(pointXY,g)));
        float gain=2*s*rotation;
        di=(1.732051*a.zw+3*pointXY.y*b.zw+6.708204*pointXY.x*c2.xy+camera*g.x)*(gain/n.x);
        dj=(1.732051*b.xy+3*pointXY.x*b.zw+6.708204*pointXY.y*c2.zw+camera*g.y)*(gain/n.y);
    }
#endif
    [loop] for (int y=-3;y<=3;++y) for (int x=-3;x<=3;++x) {
        int2 p = clamp(int2(id.xy)+int2(x,y)*2,0,int2(n)-1);
        float4 alt = showB[p];
        float2 dv = alt.xy-c.xy;
        agreement += rcp(1 + dot(dv,dv)*2);
#ifdef ZSR_LINES
        // A second, tighter vote on the existing 49 samples. A row of
        // scrolling text may occupy only a few of these cells.
        sameLayer += 1-smoothstep(.003,.120,dot(dv,dv));
#endif
#ifdef ZSR_SUPPORT
        float2 dc = alt.xy-camera;
#ifdef ZSR_PIVOT2
        // Compare each neighbor to the motion expected at that location.
        // Coherent local disagreement can then correct the central vector.
        [branch] if (expanded>0) {
            float2 dCell=p-int2(id.xy);
            dc-=dCell.x*di+dCell.y*dj;
            float weight=rcp(1+2.51953*dot(dc,dc)+550*alt.z*alt.z+.065*(x*x+y*y));
            // Keep a correction on its own surface. A low registration
            // error makes the central vector a stronger guide at an edge.
            float2 diff=dc-(c.xy-camera);
            weight*=rcp(1+11*dot(diff,diff)/(1.+1350*c.z*c.z));
            correction+=float3(dc,1)*weight;
#ifdef ZSR_LINES3
            // Reuse all 49 taps. Downweight blank cells and outliers on
            // other surfaces. Keep the second moment to check dispersion.
            float wt=rcp(1+5*dot(dc,dc)+900*alt.z*alt.z+.063*(x*x+y*y));
            wt*=smoothstep(.000007,.00015,alt.w)*rcp(1.+3.*dot(diff,diff)/(1.+820*c.z*c.z));
            local+=float4(dc,dot(dc,dc),1)*wt;
#endif
        }
#endif
        support += rcp(1 + 1.75*dot(dc,dc));
#endif
        float w = rcp(1+3000*alt.z*alt.z+3*dot(dv,dv)+0.08*(x*x+y*y));
        acc += float3(alt.xy,1)*w;
    }
    float2 v = lerp(c.xy,acc.xy/max(acc.z,0.001),saturate(acc.z*0.15)*0.94);
    float ambiguity=1-smoothstep(.09,.52,agreement/49);
    float energy=0;
#ifdef ZSR_PIVOT2
    [branch] if (expanded>0) {
        float credibility=smoothstep(1.5,10.,correction.z);
        float2 deviation=correction.xy/max(.00001,correction.z);
        camera+=(risk*credibility)*deviation;
#ifdef ZSR_LINES3
        float3 mean=local.xyz/max(.0001,local.w);
        float scatter=max(0.,mean.z-dot(mean.xy,mean.xy));
        float valid=smoothstep(.43,4.1,local.w)*(1.-smoothstep(.19,.39,scatter));
        camera+=max(0.,strength-risk)*valid*clamp(mean.xy,-.66,.66);
#endif
        // A well-supported, distinct foreground should keep its own motion.
        float vote=smoothstep(.11,.48,agreement/49);
        float trustNear=1-.55*vote*smoothstep(.115,.47,length(v-camera));
        confidence*=1-risk*(1-credibility*trustNear);
    }
#endif
    if (confidence>0) {
        // Compare camera and local motion after smoothing, then compare
        // registered luma at full bandwidth. A large signed residual often
        // indicates a newly exposed surface or a brightness change.
        float2 errors=0;
        float high=0, bias=0;
#ifdef ZSR_LINES4
        float peak=0;
#endif
#ifdef ZSR_LINES3
        float3 normal=0;
        float2 residual=0;
#endif
        [loop] for(int k=0;k<25;++k) {
            float2 p=(floor(uv*size)+.5+float2(k%5-2,k/5-2))/size;
            float4 now=area_tex.SampleLevel(lin,p,0);
#ifdef ZSR_LINES3
            // Compare the warped footprint with the current one. Use the
            // gradients from the same two reads to fit the residual shift.
#ifdef ZSR_LINES4
            peak=max(peak,now.w);
#endif
            float2 site=(p-uv)*n;
            float2 offset=camera+site.x*di+site.y*dj;
            float3 prev=search_tex.SampleLevel(lin,p+offset/size,0).xyz;
            float2 e=now.x-float2(prev.x,search_tex.SampleLevel(lin,p+v/size,0).x);
            float2 grad=lerp(prev.yz,now.yz,.36);
            float wt=rcp(1.+e.x*e.x/(.047*.047));
            normal+=wt*pivotOuter(grad);
            residual+=wt*e.x*grad;
#else
            float2 e=now.x-float2(search_tex.SampleLevel(lin,p+camera/size,0).x,search_tex.SampleLevel(lin,p+v/size,0).x);
#endif
            errors+=min(abs(e),.22);
            float h=cur.SampleLevel(pnt,p,0)-prv.SampleLevel(lin,p+camera/size,0);
            high+=min(abs(h),.5);
            bias+=h;
        }
        errors/=25;
#ifdef ZSR_LINES3
        float damp=.00042+.10*(normal.x+normal.z);
        float2 refit=pivotMul(pivotInverse(normal+float3(damp,0,damp)),residual);
        camera+=(rotation>=.66 ? .66*coherent : 0)*clamp(refit,-.33,.33);
#endif
        high/=25;
        float aliasing=smoothstep(.009,.043,high-errors.x);
        float agreementWithCamera=1-smoothstep(.002,.019,errors.x-errors.y);
        float usable=(1-smoothstep(.027,.080,errors.x))*agreementWithCamera;
        float nearFit=1-smoothstep(.20,.58,length(camera-v));
        float match=lerp(usable,1,nearFit);
        float w=confidence*match;
        w*=1-smoothstep(.37,.98,length(camera-v))*smoothstep(.30,.67,agreement/49);
        // Keep a coherent independently moving foreground on its local fit.
        float adopt=smoothstep(.18,.78,w)*max(aliasing,ambiguity);
#ifdef ZSR_SUPPORT
        // Trust the camera on thin geometry when the neighbourhood supports
        // it and the current local vector has few votes of its own. The
        // coarse registration still has to agree across the 5x5 footprint.
        float weak = 1-smoothstep(.18,.55,agreement/49);
        float many = smoothstep(.10,.39,support/49);
        float fit = 1-smoothstep(.05,.125,errors.x);
        float rescue = saturate(confidence*many*weak*fit);
#ifdef ZSR_PIVOT
        // A thin feature may lack local votes. Preserve a different foreground
        // that either has broad support or registers better than the camera.
        float nearby=smoothstep(.028,.14,support/49);
        float other=smoothstep(.13,.53,agreement/49-support/49);
        float localProof=smoothstep(.005,.04,errors.x-errors.y)*smoothstep(.12,.6,agreement/49);
        float dominant=confidence*fit*nearby*(1-other)*(1-localProof)*rotation;
        rescue=max(rescue,dominant*lerp(.77,1,aliasing));
#endif
        adopt = max(adopt,rescue);
        w = max(w,rescue);
#endif

#ifdef ZSR_PIVOT2
        // In a reliable pure turn the local vector can be a little noisy.
        // Allow a larger correction only if the registered patch supports
        // it and does not look like a static overlay or a changing surface.
        float rigid=rotation*confidence*(1-risk);
        float conflict=smoothstep(.0025,.025,errors.x-errors.y);
        float biasRisk=smoothstep(.003,.035,abs(bias)/25.);
        float nearField=1.-smoothstep(.18,.83,length(v-camera));
        float localHold=smoothstep(.19,.60,agreement/49)*smoothstep(.225,.8,length(v-camera));
        float possible=1.-smoothstep(.036,.088,errors.x);
        float overlay=smoothstep(.000015,.00017,c.w)*smoothstep(.24,.69,agreement/49)
                    *(1.-smoothstep(.2,1.,length(v)));
        float relaxed=max(nearField,possible*(1.-conflict*localHold)*(1.-overlay)*(1.-biasRisk));
        // A missing gradient also weakens the case for a stationary HUD.
        float fill=(1.-smoothstep(.000008,.00013,c.w))*rotation*confidence*possible*(1.-biasRisk);
        float assist=max(rigid*relaxed,fill);
        adopt=max(adopt,assist);
        w=max(w,assist);
#ifdef ZSR_LINES
        // Preserve a slower coherent surface even when the camera fits
        // the rest of the screen. Accept fewer votes for a well registered
        // horizontal or vertical slide. A single alias cannot win alone.
        float slow=1-smoothstep(1.92,3.6,length(c.xy));
        float apart=smoothstep(.73,1.55,length(c.xy-camera));
        float accurate=1-smoothstep(.016,.044,c.z);
        float axis=1-smoothstep(.106,.31,min(abs(c.x),abs(c.y)));
        float slide=smoothstep(2.13,6.3,sameLayer)*axis*accurate;
        float coherent=smoothstep(5.,12.,sameLayer);
        float keep=rotation>=turnThreshold ? apart*slow*max(coherent,slide) : 0;
#ifdef ZSR_LINES4
        // A scrolling stroke can move almost as fast as the camera.
        // Keep its own fit if there is evidence along its direction of
        // travel. A long, straight rail has little to say along the rail.
        if (rotation>=turnThreshold) {
            float evidence=dot(c.xy,pivotMul(normal,c.xy)) /
                ((.001+normal.x+normal.z)*max(1.,dot(c.xy,c.xy)));
            float matchLocal=1.-smoothstep(.011,.024,c.z);
            float signalStrength=smoothstep(.001,.025,c.w);
            float distinct=smoothstep(.11,.27,alongSlide(c.xy,camera));
            float hold=slide*movingSlide(c.xy)*matchLocal*signalStrength*distinct;
            keep=max(keep,hold*smoothstep(.022,.103,evidence));
        }
#endif
        adopt*=1-keep;
        w*=1-keep;
        v=lerp(v,c.xy,keep);
#ifdef ZSR_LINES2
        // A point halfway between unrelated motions often lands on
        // neither surface. Keep the slow-layer veto above in force.
        float snap=rotation*(1.-risk)*(1.-keep)*smoothstep(.85,2.2,length(v-camera));
        adopt=lerp(adopt,1.,snap*smoothstep(.28,.67,adopt));
#endif
#endif
#endif
#ifdef ZSR_LINES4
        // A fraction of a large displacement can sample a third surface.
        // Prefer an endpoint in a well constrained turn. When the fit is
        // weak, guard both the local registration and screen-locked strokes.
        if (rotation>=turnThreshold) {
            float4 context=aux[int2(3,0)];
            float parallax=smoothstep(.052,.089,context.x);
            float locked=rotation*(1.-risk)*smoothstep(.28,.51,context.y);
            float df=length(v-camera);
            float separate=smoothstep(.9,5.,df);
            float distinct=smoothstep(.65,1.7,df);
            float registered=smoothstep(.007,.035,errors.x-errors.y);
            float protect=max(keep,smoothstep(.06,.27,peak));
            float thresh=lerp(.32,.06,locked*(1.-parallax));
            adopt=lerp(adopt,step(thresh,adopt),separate)*(1.-max(protect,registered)*distinct*(1.-locked));
            // The sampler clamps at the frame edge. A poor camera match
            // there is expected. Keep its offscreen coordinate so every
            // later walk stops at this link, unless the local surface fits.
            float2 reach=abs((uv-.5)*size+camera)-.5*size;
            bool mismatch=errors.y>.012 || (length(v)>.75 && errors.y>.004);
            [branch] if (max(reach.x,reach.y)>0 && locked>.90 && parallax<.30 && mismatch) {
                // A slower foreground can still have a visible past. Only at
                // a disputed, textured edge, count good local registrations
                // on the same grid. Keep this out of the common 49-tap loop.
                uint slowVotes=0;
                [branch] if (c.w>.035 || peak>.18) {
                    [loop] for (int y=-3;y<=3;++y) [loop] for (int x=-3;x<=3;++x) {
                        int2 p=clamp(int2(id.xy)+int2(x,y)*2,0,int2(n)-1);
                        float4 alt=showB[p];
                        slowVotes+=(dot(alt.xy,alt.xy)<slowLimit && alt.w>.045 && alt.z<.038);
                    }
                }
                if (slowVotes<5) adopt=1.;
            }
        }
#endif
        v=lerp(v,camera,adopt);
        ambiguity*=1-w;
        energy=w*aliasing*(1-smoothstep(.016,.060,abs(bias)/25));
#ifdef ZSR_PIVOT
        float detail=max(aliasing,smoothstep(.026,.084,high));
        energy=max(energy,.93*dominant*detail*(1-smoothstep(.04,.12,abs(bias)/25)));
#endif
    }
#ifdef ZSR_LINES4
    // Without a turn, neighbours can still pull a sharp sliding layer off
    // its local fit. Require a near-integer axis translation and a small
    // but material shift along that axis. Preserve subpixel displacement.
    if (rotation<=0.) {
        float axis=1.-smoothstep(.106,.31,min(abs(c.x),abs(c.y)));
        float slide=smoothstep(2.13,6.3,sameLayer)*axis;
        slide*=1.-smoothstep(.015,.075,length(c.xy-round(c.xy)));
        float along=alongSlide(c.xy,v);
        float pull=smoothstep(.016,.058,along)*(1.-smoothstep(.13,.32,along));
        float matchLocal=1.-smoothstep(.006,.014,c.z);
        float signalStrength=smoothstep(.025,.084,c.w);
        v=lerp(v,c.xy,slide*movingSlide(c.xy)*matchLocal*signalStrength*pull);
    }
#endif
    out_motion[id.xy]=float2(ambiguity,energy);

    historyField[id.xy] = float4(v,c.z,dot(v,v));
}

#ifdef ZSR_RESOLVE
// Compare second differences with the centred first differences at the same
// sites. A filtered input has less near-Nyquist energy, even at high contrast.
// Disperse the sites within cells to avoid sampling every fence in one phase.
groupshared float4 detailVotes[64];
#ifdef ZSR_MATCH
#ifdef ZSR_LINES
// Count changed screen-space samples in z and votes for a cut in w.
groupshared float4 scrollVotes[64];
groupshared float4 rampVotes[64];
groupshared float peakVotes[64];
groupshared float4 plateauVotes[64];
groupshared float4 correlationVotes[64];
groupshared float4 structureVotes[64];
groupshared float4 screenMoments[64];
groupshared float4 overlayVotes[64];
groupshared float2 movingVotes[64];
#else
groupshared float3 scrollVotes[64];
#endif
#endif
#ifdef ZSR_LINES
// Look for a strong edge whose shorter slope continues in the same
// direction, then levels off both across and along the edge. Silhouettes
// support this pattern. A sinusoid can supply the slope without a plateau.
float shoulderSupport(int2 p, int2 size, float c, float l, float r, float t, float b) {
    bool horizontal = max(abs(c-l),abs(c-r)) >= max(abs(c-t),abs(c-b));
    float a = horizontal ? l : t, z = horizontal ? r : b;
    bool forward = abs(c-a) > abs(c-z);
    float near = forward ? z : a;
    float jump = c - (forward ? a : z), tail = near-c;
    float slope = abs(jump);
    [branch] if (slope>.055 && tail*jump>0 && abs(tail)>max(.008,.04*slope) && abs(tail)<.35*slope) {
        int2 d = (horizontal ? int2(1,0) : int2(0,1)) * (forward ? 1 : -1);
        if (any(p+3*d<0) || any(p+3*d>=size)) return 0;
        int2 side = d.yx;
        // The next two slopes should be small compared with the
        // shoulder and close to flat within two source code values.
        float limit = min(.008,abs(tail)/3);
        float next = dot(src[p+2*d].rgb,K709);
        float last = dot(src[p+3*d].rgb,K709);
        float low = dot(src[p+d-side].rgb,K709);
        float high = dot(src[p+d+side].rgb,K709);
        float low2 = dot(src[p+2*d-side].rgb,K709);
        float high2 = dot(src[p+2*d+side].rgb,K709);
        return abs(near-next)<limit && abs(next-last)<limit &&
               max(abs(near-low),abs(near-high))<2*limit &&
               max(abs(next-low2),abs(next-high2))<2*limit;
    }
    return 0;
}
#endif

float4 detailVotesForLane(float2 size, uint lane) {
#ifdef ZSR_MATCH
#ifdef ZSR_LINES
    float4 scroll = 0;
    float4 ramp = 0;
    float peak = 0;
    float4 plateau = 0;
    float4 moments = 0, structure = 0, screen = 0;
    float4 overlay = 0;
    float2 moving = 0;
#else
    float3 scroll = 0;
#endif
#endif
    float4 sum = 0;
    [loop] for (uint row=0; row<40; ++row) {
        uint2 offset = uint2((lane*13+row*11+81*lane*row)%127,
                             (row*91+71*lane+997*lane*row)%113);
        float2 cell = float2(lane,row)+.1+.8*offset/float2(127,113);
        int2 p = clamp(int2(cell*size/float2(64,40)),1,int2(size)-2);
        float center = 2*dot(src[p].rgb,K709);
        float l = dot(src[p-int2(1,0)].rgb,K709), r = dot(src[p+int2(1,0)].rgb,K709);
        float t = dot(src[p-int2(0,1)].rgb,K709), b = dot(src[p+int2(0,1)].rgb,K709);
        float2 bend = abs(center-float2(l,t)-float2(r,b));
        float2 span = abs(float2(l-r,t-b));
        // Half the sum is the larger one-sided slope on each axis.
        float2 vote = smoothstep(.025,.11,.5*(bend+span));
        sum += float4(bend.x+bend.y,span.x+span.y,dot(bend,vote),dot(span,vote));
#ifdef ZSR_MATCH
        float3 current = src[p].rgb;
        float3 across = src[p+int2(1,0)].rgb;
        float3 down = src[p+int2(0,1)].rgb;
        // A whole-texel scroll cannot provide a new sampling phase.
        // Count changing, textured cells. Check three RGB taps, including
        // both axes, so flat sky and single-channel matches do not vote.
        float3 grad = max(abs(current-across),abs(current-down));
        float3 previous = aux[p].rgb;
        float3 change = abs(current-previous);
        float4 field = showB.SampleLevel(lin,(p+.5)/size,0);
        int2 off = int2(round(field.xy));
        int2 old = clamp(p+off,0,int2(size)-2);
        bool useful = any(grad>.025) && any(change>.014);
        float3 other = aux[old].rgb;
        float3 residual = abs(current-other);
        float3 east = aux[old+int2(1,0)].rgb;
        float3 e = max(residual,abs(across-east));
        float3 south = aux[old+int2(0,1)].rgb;
        e = max(e,abs(down-south));
        scroll.xy += float2(useful && any(off!=0) && all(e<.009),useful);
#ifdef ZSR_LINES
        scroll.z += any(change>.001);
        // Consensus stores |v|² beside v. The difference after the same
        // bilinear lookup is the local variance of the four displacements.
        // A cut can match colors in isolated patches while the neighboring
        // matches point everywhere. Ignore unchanged UI and give coherent
        // matches extra weight to protect pans through busy textures.
        float spread = field.w-dot(field.xy,field.xy);
        bool support = spread<1. && all(residual<.05);
        float changed = any(change>.014);
        scroll.w += changed*float(spread>.5);
        // Repeated textures can agree by accident after a search. Compare
        // contrast on the changing part alone. Exact HUD holds cannot vote.
        float2 z = float2(.5*center,dot(other,K709))-.5;
        moments += changed*float4(z,z*z);
        float2 g = float2(r,b)-.5*center;
        float2 h = float2(dot(east,K709),dot(south,K709))-dot(other,K709);
        float agreement = 2*dot(g,h)/(.00015+dot(g,g)+dot(h,h));
        structure += float4(changed,changed*z.x*z.y,changed*float(support),useful ? agreement-.25 : 0.);

        // A translucent overlay can keep the same high-contrast strokes over
        // unrelated scenes. Count strokes whose color changes at a fixed
        // screen position while both the strength and direction survive.
        float last = dot(previous,K709);
        float2 drift = g-h;
        bool stable = all(off==0) && dot(g,h)>.04 &&
                      6*dot(drift,drift) < dot(g,g)+dot(h,h);
        // A pan can scatter the local estimates at the limits of the
        // search. Among moving textured patches with a three-tap color
        // match, look for a majority that also retained their gradients.
        bool tracked = useful && any(off!=0) && all(e<.05);
        moving.x += tracked ? (agreement>.42 ? 1. : -1.) : 0.;
        moving.y += changed*float(support && all(off==0));
        // Weight the unwarped luma correlation by the change behind the
        // overlay. Cap the contribution of large outliers. A flash or fade
        // can change every color while preserving this relationship.
        float amount = saturate((max(change.x,max(change.y,change.z))-.025)/.175);
        amount *= amount;
        float2 pair = float2(z.x,last-.5);
        screen += amount*float4(pair,pair*pair);
        overlay += float4(amount,amount*pair.x*pair.y,changed*float(stable),
                          amount*abs(pair.x-pair.y));

        // At an intermediate tone on a sloping edge, opposite neighbors
        // differ more than the second difference. Reuse the same taps.
        float2 weight = smoothstep(.055,.215,.5*(bend+span));
        float2 inner = max(0.,span-bend)/(.02+span+bend);

        // A strong step softened by a filter leaves a smaller slope
        // with the same sign on its flank. Distinguish that from a
        // low-contrast but abrupt step using the existing taps.
        float2 steep=step(.16,.5*(bend+span));
        float2 shoulder=step(.04,inner)*step(inner,.35);
        // A sharp texture can give the weaker steps shoulders too.
        // Test for 60% support among the strongest slopes separately.
        // The signed margin is 5 * (shoulders - .6 * slopes).
        peak += dot(step(.20,.5*(bend+span)),5*shoulder-3);
        [branch] if (flags) {
            float2 axis = float2(r-l,b-t);
            float supportEdge = shoulderSupport(p,int2(size),.5*center,l,r,t,b);
            plateau += float4(axis*axis,axis.x*axis.y,supportEdge);
        }
        ramp += float4(dot(inner,weight),weight.x+weight.y,
                       dot(shoulder,steep),steep.x+steep.y);
#endif
#endif
    }
#ifdef ZSR_MATCH
    scrollVotes[lane] = scroll;
#ifdef ZSR_LINES
    rampVotes[lane] = ramp;
    peakVotes[lane] = peak;
    plateauVotes[lane] = plateau;
    correlationVotes[lane] = moments;
    structureVotes[lane] = structure;
    screenMoments[lane] = screen;
    overlayVotes[lane] = overlay;
    movingVotes[lane] = moving;
#endif
#endif
    return sum;
}
#endif

// t15 is a 4x1 estimated camera record for Lines. Only the offline
// sample collector uses that slot for a reference image.
Texture2D<float4> indexRef : register(t15);

// Coarse screen-wide check. Compare RGB after registration, including on isoluminant cuts.
// One 8x8 group, no readback and no CPU synchronization.
groupshared float4 historyVotes[64];
groupshared float2 cameraVotes[64];
[numthreads(8,8,1)]
void HistoryCut(uint3 id : SV_DispatchThreadID, uint lane : SV_GroupIndex) {
    float2 n; src.GetDimensions(n.x, n.y);
    float4 score = 0;
    float2 camera = 0;
    for (int i=0; i<4; ++i) {
        float2 uv = (id.xy + (float2(i&1,i>>1)+0.5)*0.5)/8;
        float2 v = showB.SampleLevel(lin,uv,0).xy;
        camera.x += smoothstep(0.45,1.6,length(v));
        // An isolated fence is useful detail. When almost the entire screen
        // alternates at the sampling limit, a plausible motion fit is ambiguous.
        int2 p = int2(uv*n);
        float ctr = 2*dot(src[p].rgb,K709);
        float2 d = ctr - float2(dot(src[p+int2(1,0)].rgb+src[p-int2(1,0)].rgb,K709),
                                dot(src[p+int2(0,1)].rgb+src[p-int2(0,1)].rgb,K709));
        camera.y += saturate(2.2*(abs(d.x)+abs(d.y)));
        float2 prev = uv + v/n;
        float3 now = src.SampleLevel(lin,uv,0).rgb;
        float3 diff = abs(now - aux.SampleLevel(lin,prev,0).rgb);
        score += float4(now - aux.SampleLevel(lin,uv,0).rgb, saturate((max(diff.r,max(diff.g,diff.b))-0.035)*8));
    }
#ifdef ZSR_RESOLVE
    detailVotes[lane] = detailVotesForLane(n,lane);
#endif
    historyVotes[lane] = score;
    cameraVotes[lane] = camera;
    GroupMemoryBarrierWithGroupSync();
    for (uint k=32; k>0; k>>=1) {
        if (lane<k) {
            historyVotes[lane] += historyVotes[lane+k];
            cameraVotes[lane] += cameraVotes[lane+k];
#ifdef ZSR_RESOLVE
            detailVotes[lane] += detailVotes[lane+k];
#ifdef ZSR_MATCH
            scrollVotes[lane] += scrollVotes[lane+k];
#ifdef ZSR_LINES
            rampVotes[lane] += rampVotes[lane+k];
            peakVotes[lane] += peakVotes[lane+k];
            plateauVotes[lane] += plateauVotes[lane+k];
            correlationVotes[lane] += correlationVotes[lane+k];
            structureVotes[lane] += structureVotes[lane+k];
            screenMoments[lane] += screenMoments[lane+k];
            overlayVotes[lane] += overlayVotes[lane+k];
            movingVotes[lane] += movingVotes[lane+k];
#endif
#endif
#endif
        }
        GroupMemoryBarrierWithGroupSync();
    }
    if (lane==0) {
        float4 v = abs(historyVotes[0]/256);
        // Matching can find plausible local patches even across a cut. A step in the
        // screen's mean colour also warrants a reset, including exposure flashes.
        float trust = saturate((0.50-v.w)*6) * saturate((0.12-max(v.r,max(v.g,v.b)))*20);
#ifdef ZSR_LINES
        const float count = 64.*40.;
        float4 m = correlationVotes[0], changes = structureVotes[0];
        float countInv = rcp(max(1.,changes.x));
        float2 variance = max(0.,m.zw - m.xy*m.xy*countInv);
        float crossPower = changes.y - m.x*m.y*countInv;
        // Require substantial variation in both frames. Preserve a flash
        // when the matched gradients are still pointing the same way.
        bool unrelated = changes.x > .80*count && all(variance > .0004*changes.x) &&
                         crossPower < .80*sqrt(variance.x*variance.y) && changes.w < 0;
        // Require a larger majority for motion alone. In that case, give
        // coherent matches three votes to avoid interrupting fast pans.
        float scattered = scrollVotes[0].w, supported = changes.z;
        float4 screen = screenMoments[0];
        float4 overlay = overlayVotes[0];
        float norm = rcp(max(.001,overlay.x));
        float2 energy = max(0.,screen.zw - screen.xy*screen.xy*norm);
        float covariance = overlay.y - screen.x*screen.y*norm;
        // In a continuous turn the UI can obscure part of the field.
        // Require enough raw change relative to the contrast of the image.
        float unstable = scattered-supported;
        float mass = overlay.x/count;
        bool replaced = mass*mass*overlay.x > min(energy.x,energy.y);
        bool pan = movingVotes[0].x > .01*count;
        bool behindOverlay = !pan && changes.x > .75*count && overlay.z > .001*count &&
                              replaced &&
                              all(energy > .0004*overlay.x) &&
                              covariance < .4*sqrt(energy.x*energy.y);
        // When most of the brightness change has the same sign, require
        // more scattered motion to avoid dropping a pan during a flash.
        // A dense overlay hides some of that motion, so allow more bias.
        float biasLimit = .5 + min(.25,6*overlay.z/count);
        bool oneWay = abs(screen.x-screen.y) > biasLimit*overlay.w;
        float margin = oneWay ? .5 : .25;
        // Wide search can find similar colors in a different part of
        // the same map. Its final median covers more source pixels. A
        // stationary match on the menu says little about the room below.
        float hidden = unstable + (level ? movingVotes[0].y : 0);
        // Outside a menu, require a net vote *against* the gradients
        // among color matches, corroborated by the whole textured set.
        bool falseMatches = level && unstable > .40*count &&
                            movingVotes[0].x < -.01*count && changes.w < 0;
        if (scattered-3*supported > .75*count || (unrelated && unstable > .5*count) ||
            (behindOverlay && hidden > margin*count) || falseMatches)
            trust=0;
#endif
        out_gray[uint2(0,0)] = trust;
        out_gray[uint2(1,0)] = 1-smoothstep(0.15,0.55,cameraVotes[0].x/256);
        out_gray[uint2(2,0)] = 1-smoothstep(0.31,0.48,cameraVotes[0].y/256);
#ifdef ZSR_RESOLVE
        // The floor keeps nearly constant images from magnifying code noise.
        float4 votes = detailVotes[0];
        float ratio = min(2.,votes.x/max(14.,votes.y));
        float strong = min(2.,votes.z/max(14.,votes.w));
        // A sharp silhouette against a smooth sky can be drowned out by
        // weak gradients. Never veto a dark scene with few strong edges.
        float lift = smoothstep(.05,.13,strong-ratio)*max(0,strong-ratio);
        float finalRatio = ratio + min(max(0,.932-ratio),.72*min(.16,lift));
#ifdef ZSR_MATCH
        // Store the scroll bit in the sign. Keep the filter estimate for
        // the next real frame, even when the current update is bypassed.
        if (scrollVotes[0].x > .56*max(256.,scrollVotes[0].y))
            finalRatio = -max(.0001,finalRatio);
#endif
        out_gray[uint2(3,0)] = finalRatio;
#ifdef ZSR_LINES
        float ramp = rampVotes[0].x/max(48.,rampVotes[0].y);
        // Never bring the source estimate from an earlier scene across a cut.
        [branch] if (spp>=2 && trust>.99 && dep[int2(0,0)]>.99)
            ramp = lerp(ramp,dep[int2(5,0)],.55);
        out_gray[uint2(5,0)] = ramp;

        // A handful of steps cannot describe a whole image. In that
        // case rely on the smoothed ramp estimate above.
        float2 edges = rampVotes[0].zw;
        // Dense texture may dilute the majority. Accept over one third
        // only if shoulders cover over 2.5% of all sampled directions
        // and beat the stronger test by at least one vote.
        bool dense = edges.x>.05*count && 3*edges.x>edges.y && peakVotes[0]>=5;
        bool soft = edges.y<8 ? ramp>.16 : edges.x>.5*edges.y || dense;
        uint display = indexRef[int2(3,0)].z>=turnThreshold ? ZSR_STROKE_REPAIR_BIT : 0u;
        if (soft) display |= ZSR_FILTERED_EDGE_BIT;
        // Even a sharp grating can have flat shoulders. Require a
        // two-dimensional gradient field. det / trace^2 reaches 1/4
        // for isotropic texture and zero for a single direction.
        float4 f = plateauVotes[0];
        float trace = f.x+f.y;
        bool varied = 8*(f.x*f.y-f.z*f.z)>trace*trace;
        [branch] if (flags && varied && soft && trust>.99 && finalRatio>=.932) {
            // Keep a two-bit count of supporting samples.
            // Require two before applying any correction. Decay by
            // one if none are found and discard the count on a cut.
            uint last = spp>=2 ? displayFlags() : 0u;
            uint previous = (last>>ZSR_RECOVERY_SHIFT)&ZSR_RECOVERY_MASK;
            uint hits = uint(f.w);
            uint credit = hits ? min(3u,previous+hits) : (previous ? previous-1 : 0u);
            display |= credit<<ZSR_RECOVERY_SHIFT;

            // Fine texture can surround a much smoother silhouette.
            // With few steep slopes, require a shoulder on every one
            // and at least one plateau outside those steep samples.
            bool supported = edges.y>=8 || (edges.x==edges.y && hits>edges.y &&
                                             (hits>=2 || previous>=2));
            // Protect edges if they have less curvature than the finer
            // texture. A negative shoulder margin vetoes a new guard.
            // After losing support, wait for a fresh recovery interval.
            bool tentative = peakVotes[0]<5 && hits<=3 && ratio>strong+rsqrt(count);
            if (credit>=2 && tentative && supported &&
                (previous<2 ? peakVotes[0]>=0 : (last & ZSR_EDGE_GUARD_BIT)!=0))
                display |= ZSR_EDGE_GUARD_BIT;
        }
        // The camera fit disappears on an exact repeat. Keep the
        // presentation flags that belong to the held RGB.
        if (scrollVotes[0].z==0)
            display = spp>=2 ? displayFlags() : 0u;
        out_gray[uint2(4,0)] = display;
#endif
#endif
    }
}

Texture2D<float4> screenEdges : register(t16);
struct HistorySample {
    float4 a, b, c, d;
    float3 base, past, detail;
#ifdef ZSR_LINES
    float2 uv;
    float3 field;
#endif
    float4 prior;
    float hold, motion;
};

#if defined(ZSR_TRACKS) || defined(ZSR_LINES3)
#define ZSR_COLOR 1
#endif

#ifdef ZSR_LINES
// Project a two-tone step in the 3x3 patch onto the output pixel. The
// bright fraction locates the step along the dominant axis. Return the
// coverage, support for a single step, and its departure from an axis.
float3 edgeCoverage(float2 moment, float fraction, float span, float2 offset) {
    float major=max(abs(moment.x),abs(moment.y));
    float minor=min(abs(moment.x),abs(moment.y));
    float inv=rcp(max(.0001,major));
    float distance=3.*(fraction-.5)+dot(moment,offset)*inv;
    return float3(saturate(.5+1.45*distance),smoothstep(1.2,2.25,major/span),
                  smoothstep(.08,.30,minor*inv));
}

float3 colorAxis(bool green) {
    return green ? float3(-.5,1,-.5) : float3(1,0,-1);
}
#endif

// The screen-space test needs only two low-resolution frames. A full
// repeat can keep the reconstructed pixel without flow lookups or inference.
float4 fixedPatch(int2 p, float2 n, out float4 panel, out float2 edge,
                  out float tintChange) {
    edge=0;
#ifdef ZSR_LINES
    float2 moment=0;
#endif
    float oldLow=1, oldHigh=-1;
    float neutral = 0;
#ifdef ZSR_COLOR
    // Contrast and correlation at the same screen location in both frames.
    float3 diffMoment=0;
    float dim=0;
#endif
    float2 size; area_tex.GetDimensions(size.x,size.y);
    int2 cell = int2(((p+0.5)/n)*size);
    float3 netChange = 0;
    float fixedErr = 0, fixedMax = 0;
    float lo=1, hi=-1, first=0, sum=0, sum2=0;
    [unroll] for (int j=-1; j<=1; ++j) [unroll] for (int i=-1; i<=1; ++i) {
        int2 q = clamp(cell+int2(i,j),0,int2(size)-1);
        float3 rgb = area_tex[q].rgb;
        float3 difference = rgb-aux[q].rgb;
        netChange += difference;
        float3 e = abs(difference);
        // A rope against sky tends to have two dominant brightnesses.
        // Reuse the current input taps and subtract a local origin so
        // the second moment stays accurate on a bright, low-contrast patch.
        float k = dot(rgb,K709);
#ifdef ZSR_LINES
        // How much brightness remains if we discount saturated colors?
        // A single white mark protects a label surrounded by colored pixels.
        float chroma = max(rgb.r,max(rgb.g,rgb.b))-min(rgb.r,min(rgb.g,rgb.b));
        neutral = max(neutral,k-chroma);
#endif
        if (j==-1 && i==-1) first=k;
#if defined(ZSR_COLOR) || defined(ZSR_LINES)
        float diffY=dot(difference,K709);
        float other=k-diffY;
        oldLow=min(oldLow,other);oldHigh=max(oldHigh,other);
#endif
#ifdef ZSR_LINES
        moment+=float2(i,j)*k;
#endif
#ifdef ZSR_COLOR
        dim=max(dim,min(k,other));
#endif
        k -= first;
#ifdef ZSR_COLOR
        diffMoment+=float3(diffY,diffY*diffY,k*diffY);
#endif
        lo = min(lo,k);
        hi = max(hi,k);
        sum += k;
        sum2 += k*k;
        float m = max(e.r,max(e.g,e.b));
        fixedErr += m;
        fixedMax = max(fixedMax,m);
    }
    // (hi-k)*(k-lo) vanishes at either extreme and peaks halfway between.
    float span = hi-lo;
    float spread = (hi+lo)*sum-sum2-9*hi*lo;
    float separation = saturate(1-4*spread/max(.001,9*span*span));
#ifdef ZSR_COLOR
    // Recover Var(previous) from current and difference to keep the two
    // luma signals centered. A shared bright edge can be screen-locked.
    float otherSpan=oldHigh-oldLow;
    float xx=max(0.,sum2-sum*sum/9.);
    float dd=max(0.,diffMoment.y-diffMoment.x*diffMoment.x/9.);
    float xd=diffMoment.z-sum*diffMoment.x/9.;
    float yy=max(0.,xx+dd-2.*xd);
    float xy=max(0.,xx-xd);
    float corr=xy*xy/max(.000001,xx*yy);
    float diffRatio=dd/max(.00001,xx+yy);
    float hiMatch=max(0.,min(span,otherSpan));
    float attached=smoothstep(0.075,0.2,hiMatch)*smoothstep(0.68,0.89,corr);
    float scaled=1.-smoothstep(0.1,0.42,diffRatio);
    float bright=smoothstep(0.25,0.55,dim);
    panel = float4(span,(hi+first)-neutral,attached*scaled,bright);
#else
    panel = float4(span,(hi+first)-neutral,0,0);
#endif
#ifdef ZSR_LINES
    [branch] if (knob>0 && fixedMax>.06) {
        float2 offset=(p+.5)*size/n-cell-.5;
        [branch] if (span>.15 && separation>.5) {
            float3 fit=edgeCoverage(moment,(sum/9.-lo)/span,span,offset);
            // A clean edge can move onto a flat patch. For mixed edges
            // require supporting contrast in the previous frame.
            float oldSpan=oldHigh-oldLow;
            float evidence=max(smoothstep(.90,.98,separation),
                smoothstep(.04,.09,oldSpan)*(1.-smoothstep(.18,.30,oldSpan)));
            float strength=smoothstep(.15,.27,span)*smoothstep(.5,.7,separation);
            strength*=fit.y*fit.z*min(1.,.375/span);
            edge=float2(first+lo+span*fit.x,strength*evidence);
        }
    }
#endif
    // A brightness shift moves all three channels together. The range
    // of their signed mean changes isolates a shift in color instead.
    float high=max(netChange.r,max(netChange.g,netChange.b));
    float low=min(netChange.r,min(netChange.g,netChange.b));
    tintChange=(high-low)/9.;
    return float4(fixedErr,fixedMax,separation*smoothstep(.025,.14,span),
                  max(high,-low)/9.);
}

float3 fixedError(int2 p, float2 n) {
    float4 unused; float2 edge; float tintChange;
    return fixedPatch(p,n,unused,edge,tintChange).xyz;
}

float repeatWeight(float maxChange, float trust) {
    return maxChange<.001 ? trust : 0;
}

float reprojectionError(float2 uv, float2 old) {
    float3 rgb = abs(area_tex.SampleLevel(lin,uv,0).rgb-aux.SampleLevel(lin,old,0).rgb);
    return max(rgb.r,max(rgb.g,rgb.b));
}

HistorySample historySample(int2 p, float2 n, float2 fixedStats, float4 field) {
    HistorySample s;
    float2 size; area_tex.GetDimensions(size.x, size.y);
    float2 uv = (p+0.5)/n;
    float2 v = field.xy;
#ifdef ZSR_LINES
    s.uv = uv;
    s.field = field.xyz;
#endif
    float spread = sqrt(max(0, field.w-dot(v,v)));
    float2 old = uv+v/size;
    float3 h = saturate(catrom(old)); // src is this side's last reconstructed image
    int2 hi = int2(n)-1;
    s.base = showA[p].rgb;
    float3 l = showA[max(p-int2(1,0),0)].rgb, r = showA[min(p+int2(1,0),hi)].rgb;
    float3 t = showA[max(p-int2(0,1),0)].rgb, b = showA[min(p+int2(0,1),hi)].rgb;
    float3 lap = s.base-(l+r+t+b)*0.25;
    float2 grad = abs(float2(dot(r-l,K709),dot(b-t,K709)));
    float3 diff = h-s.base;
    float y = dot(diff,K709);
    float3 dc = abs(diff-y);
    float match = reprojectionError(uv,old);
    float fixedErr = fixedStats.x, fixedMax = fixedStats.y, stable = 0;
    [unroll] for (int j=-1; j<=1; ++j) [unroll] for (int i=-1; i<=1; ++i) {
        stable = max(stable,screenEdges.SampleLevel(lin,uv+float2(i,j)*1.65/size,0).w);
    }
    float2 phase = abs(v-round(v));
    float spatial = dot(lap,K709);
    float trust = dep[int2(0,0)];
    float inside = all(old>=0.5/n) && all(old<=1-0.5/n);
    // Bound contamination before the learned step. Large colour changes and newly exposed
    // pixels lose access to history. The spatial answer is exact on the first frame or a cut.
    float guard = trust*inside*saturate(1.6-3*match)*saturate(1.6-3.5*max(abs(diff.r),max(abs(diff.g),abs(diff.b))));
    s.hold = repeatWeight(fixedMax,trust);
    s.motion = 1-smoothstep(0.18,0.46,stable);
    s.prior = float4(h,inside);
    s.past = diff*guard;
    s.detail = clamp(lap,-0.15,0.15)*guard;
    s.a = saturate(float4(abs(y)*8, max(dc.r,max(dc.g,dc.b))*10, match*8, field.z*14));
    s.b = saturate(float4(fixedErr*1.5, fixedMax*6, spread*2, length(v)*0.5));
    s.c = float4(phase*2, saturate(abs(spatial)*14), clamp(y*spatial*140,-1,1));
    s.d = saturate(float4(grad*4, abs(frac(uv*size)-0.5)*2));
    return s;
}

// Compare the actual input samples on each side of the output location. Orient the
// patch so that the nearest current sample is always in the same quadrant.
float4 phaseTaps(Texture2D<float4> im, float2 uv, float2 size, float2 flip, out float2 offset,
         float3 origin, inout float4 m0, inout float4 m1) {
    float2 p = uv*size-0.5;
    int2 a = int2(floor(p)) + int2(flip<0);
    int2 b = a + int2(flip);
    offset = (p-a)*flip;
    a = clamp(a,0,int2(size)-1);
    b = clamp(b,0,int2(size)-1);
#ifndef ZSR_COLOR
    return float4(dot(im[a].rgb,K709),dot(im[int2(b.x,a.y)].rgb,K709),
                  dot(im[int2(a.x,b.y)].rgb,K709),dot(im[b].rgb,K709));
#else
    float3 p0=im[a].rgb, p1=im[int2(b.x,a.y)].rgb;
    float3 p2=im[int2(a.x,b.y)].rgb,p3=im[b].rgb;
    float4 lum=float4(dot(p0,K709),dot(p1,K709),dot(p2,K709),dot(p3,K709));
    // Moments of luma and R-Y, B-Y relative to the spatial prediction.
    // The truncated radial window gives zero weight beyond one texel.
    float4 red=float4(p0.r,p1.r,p2.r,p3.r)-origin.r;
    float4 blue=float4(p0.b,p1.b,p2.b,p3.b)-origin.b;
    float4 r=lum-dot(origin,K709);
    float4 cr=red-r,cb=blue-r;
    float4 dx=offset.x-float4(0.,1.,0.,1.);
    float4 dy=offset.y-float4(0.,0.,1.,1.);
    float4 w=saturate(1.-(dx*dx+dy*dy));
    w=lerp(w,w*w,.5);
    float4 wx=w*r;
    m0+=float4(dot(w,1.),dot(w,r),dot(w,cr),dot(w,cb));
    m1+=float4(dot(wx,r),dot(w,cr*cr+cb*cb),dot(wx,cr),dot(wx,cb));
    return lum;
#endif
}

Texture2D<float4> phaseOlder : register(t1);
Texture2D<float4> phaseOldest : register(t2);
Texture2D<float4> phaseFlow : register(t7);
Texture2D<float4> phaseFlowOlder : register(t8);
Texture2D<float> phaseTrust : register(t12);
Texture2D<float> phaseTrustOlder : register(t13);
Texture2D<float2> ambiguous : register(t14);

#ifdef ZSR_LINES4
// Evaluate the screen-space score at each historical tap footprint.
// Checking only the destination misses moving copies of a fixed HUD.
float stationarySite(float2 uv) {
    float4 w=screenEdges.GatherAlpha(lin,uv);
    return max(max(w.x,w.y),max(w.z,w.w));
}
#endif

struct PhasePatch {
#ifdef ZSR_LINES4
    float stationary;
#endif
    float4 a,b,c,d,e,f,g,h,i,j,k,l;
    // Unclipped deltas are needed by the joint contrast normalization.
    float4 ra,rb,ri,rk;
#ifdef ZSR_PACKED
    // Round between visits. phaseTaps still evaluates each 2x2 in float.
    half4 photo0,photo1;
#else
    float4 photo0,photo1;
#endif
    float scale;
};

PhasePatch phasePatch(int2 p, float2 n, HistorySample s) {
    PhasePatch q;
    float2 size; area_tex.GetDimensions(size.x,size.y);
    float2 uv = (p+0.5)/n;
    float2 v = showB.SampleLevel(lin,uv,0).xy;
    float2 old = uv+v/size, currPos, prevPos;
    float2 flip = 1-2*step(0.5,frac(uv*size-0.5));
    float y = dot(s.base,K709);
#ifdef ZSR_LINES4
    q.stationary=stationarySite(old);
#endif
    q.photo0=0; q.photo1=0;
    float4 a = phaseTaps(area_tex,uv,size,flip,currPos,s.base,q.photo0,q.photo1)-y;
    float4 b = phaseTaps(aux,old,size,flip,prevPos,s.base,q.photo0,q.photo1)-y;
    float4 c,d;
    [unroll] for (int k=0; k<4; ++k) {
        int2 off = int2(k<2 ? 1 : 0, k<2 ? 0 : 1) * int2(flip) * (1-2*(k&1));
        c[k] = dot(showA[clamp(p+off,0,int2(n)-1)].rgb,K709)-y;
        d[k] = dot(src.SampleLevel(lin,old+off/n,0).rgb,K709)-y;
    }
    float scale = sqrt(0.0009 + 0.125*(dot(a,a)+dot(c,c)));
    q.ra = a;
    q.rb = b;
    q.ri = q.rk = 0;
    q.a = a/scale;
    q.b = clamp(b/scale,-3,3);
    q.c = c/scale;
    q.d = clamp(d/scale,-3,3);
    q.e = float4(currPos*2,prevPos);
    q.f = float4(clamp(dot(s.past,K709)/scale,-3,3),s.a.w,s.b.z,s.b.w);
    q.g = float4(s.a.yz,s.b.xy);
    q.h = float4(y,saturate(4*scale),s.motion,2*size.x/n.x-1);
    q.i = q.j = q.k = q.l = 0;
    float2 rel;
    if (spp>=2 && phaseTrust[int2(0,0)]>0.99 && all(old>=0) && all(old<=1)) {
        float4 field = phaseFlow.SampleLevel(lin,old,0);
        float2 pos = old+field.xy/size;
        if (all(pos>=0.5/size) && all(pos<=1-0.5/size)) {
#ifdef ZSR_LINES4
            q.stationary=max(q.stationary,stationarySite(pos));
#endif
            q.ri = phaseTaps(phaseOlder,pos,size,flip,rel,s.base,q.photo0,q.photo1)-y;
            q.i = clamp(q.ri/scale,-3,3);
            q.j = float4(rel,saturate(14*field.z),1);
            if (spp>=3 && phaseTrustOlder[int2(0,0)]>0.99) {
                field = phaseFlowOlder.SampleLevel(lin,pos,0);
                pos += field.xy/size;
                if (all(pos>=0.5/size) && all(pos<=1-0.5/size)) {
#ifdef ZSR_LINES4
                    q.stationary=max(q.stationary,stationarySite(pos));
#endif
                    q.rk = phaseTaps(phaseOldest,pos,size,flip,rel,s.base,q.photo0,q.photo1)-y;
                    q.k = clamp(q.rk/scale,-3,3);
                    q.l = float4(rel,saturate(14*field.z),1);
                }
            }
        }
    }
    q.scale = scale;
    return q;
}

#ifdef ZSR_COLOR
float screenPin(float4 panel) {
    float4 cam=indexRef[int2(0,0)];
    float speed=length(cam.xy)+length(cam.zw);
    return panel.z*panel.w*smoothstep(1.,4.,speed);
}

// Local regression predicts chroma from a new luma residual. Return the
// coefficients separately from the confidence, so collection and inference
// can share the calculation without committing to the same gating policy.
void lineColor(PhasePatch q, HistorySample s, out float4 regression, out float4 support) {
    float4 av=q.photo0/max(.00001,q.photo0.x);
    float4 covar=q.photo1/max(.00001,q.photo0.x);
    float varY=max(0.,covar.x-av.y*av.y),varC=max(0.,covar.y-dot(av.zw,av.zw));
    float2 together=covar.zw-av.zw*av.y;
    float2 axis=clamp(together/(varY+.000121),-2.,2.);
    float corr=saturate(dot(together,together)/((varY+.000014)*(varC+.000021)));
    float occlusion=max(max(s.a.z,s.b.z),max(q.j.z,q.l.z));
    float clear=1.-smoothstep(.025,.51,occlusion);
    float conf=smoothstep(.16,.49,indexRef[int2(3,0)].y);
    float focus=1.-smoothstep(.05,.16,dep[int2(5,0)]);
    float mask=q.photo0.x>.03 && s.motion>.15 ? max(conf,focus)*smoothstep(.10,.73,s.motion) : 0.;
    regression=float4(av.zw-axis*av.y,axis);
    support=float4(1.2*sqrt(varC+.00013),corr,clear,mask);
}
#endif

#ifdef ZSR_RESOLVE
float3 toYCoCg(float3 rgb) {
    return float3(dot(rgb,float3(.25,.5,.25)), (rgb.r-rgb.b)*.5, dot(rgb,float3(-.25,.5,-.25)));
}

// A bright wire can vanish between two real frames. Give registered luma
// room to move, while keeping foreign colour near the current neighbourhood.
float3 boundHistory(int2 p, int2 size, float3 history, float energy) {
    float3 sum=0, sum2=0;
    [unroll] for (int y=-1;y<=1;++y) [unroll] for (int x=-1;x<=1;++x) {
        float3 c = toYCoCg(showA[clamp(p+int2(x,y),0,size-1)].rgb);
        sum += c;
        sum2 += c*c;
    }
    float3 mean = sum/9;
    float3 sigma = sqrt(max(0,sum2/9-mean*mean));
    float3 limit = .015 + sigma*float3(lerp(1.6,3.7,energy),1.75,1.75);
    float3 q = mean + clamp(toYCoCg(history)-mean,-limit,limit);
    return saturate(float3(q.x+q.y-q.z,q.x+q.z,q.x-q.y-q.z));
}

// Look only along a valid chain. A partial history, reset or cut cannot
// bring back a statistic from a different shot.
float detailRatio() {
    float measured = abs(dep[int2(3,0)]);
    if (spp>=2 && phaseTrust[int2(0,0)]>.99) {
        float past = abs(phaseTrust[int2(3,0)]);
        if (spp>=3 && phaseTrustOlder[int2(0,0)]>.99)
            past = lerp(past,abs(phaseTrustOlder[int2(3,0)]),.38);
        measured = lerp(measured,past,.50);
    }
    return measured;
}

#ifdef ZSR_MATCH
// Lift four nearby observations toward the output site in approximate
// linear light. The cubic distance weights favor the closest real tap.
// Rationalize the square-root difference to avoid cancellation.
float centerTap(float4 v, float2 f, float y, float u) {
    float2 t = f*f*f;
    f = t/(t+(1-f)*(1-f)*(1-f));
    v = v*(u*v+2*y);
    float r = lerp(lerp(v.x,v.y,f.x),lerp(v.z,v.w,f.x),f.y);
    return r/(sqrt(max(.0001,y*y+u*r))+y);
}

#ifdef ZSR_LINES
#include "lines.hlsl"

// Use the camera only where both the original fit and the final vector
// support it. The residual is measured on the source grid. On smoother
// input a weak registration or a very flat 2x patch gets less influence.
float lineSupport(HistorySample s, float rotation, float scale, float measured) {
    float2 projected = projectedMotion(s.uv,indexRef[int2(0,0)],indexRef[int2(1,0)],indexRef[int2(2,0)],rotation);
    float2 local = coarse.SampleLevel(lin,s.uv,0);
    float conflict = length(local-projected);
    float foreground = smoothstep(.84,1.44,conflict);
    float shift = smoothstep(.06,.24,length(s.field.xy-projected));
    float smoothSource = smoothstep(.060,.118,dep[int2(5,0)]);
    float weak = smoothstep(.014,.026,s.field.z);
    float uncertain = smoothstep(.16,.69,conflict);
    float flat = scale<.1 ? smoothSource*smoothstep(.88,1.13,measured) : 0;
    float clean = 1-smoothstep(.006,.017,s.field.z);
    return saturate((1-max(shift,foreground))*(1-weak*max(.63+.37*smoothSource,uncertain))*(1-flat*clean));
}
#endif

#ifdef ZSR_LINES3
#include "recurrent.hlsl"
#else
float4 motionWeights(PhasePatch q, HistorySample s, float measured, float diversity,
                     float2 auxGate, float4 fixedStats, out float4 guide, out float accept) {
    accept = 0;
    guide = 0;
    // On stationary HUD strokes a powerful temporal correction can keep
    // pushing a tiny registration error in the same direction. Preserve
    // Resolve's calibrated response under local screen-space agreement.
    [branch] if ((s.b.w<.15 && s.b.x<.28) || (s.motion<.15 && s.b.x<.27)) {
        float2 w = phaseWeights(q.a,q.b,q.c,q.d,q.e,q.f,q.g,q.h,q.i,q.j,q.k,q.l);
        w.y *= smoothstep(.3025,12.25,65025*(q.scale*q.scale-.0009));
        return float4(w,1,0);
    }
    // Use contrast across all four observations. A cable may be nearly
    // invisible on the current grid but distinct on an earlier one.
    float u = sqrt(q.scale*q.scale+.042*(dot(q.rb,q.rb)+dot(q.ri,q.ri)+dot(q.rk,q.rk)));
    float4 t0 = q.ra/u, t1 = q.rb/u, t2 = q.ri/u, t3 = q.rk/u;
    float4 pos = float4(q.e.xy*.5,q.e.zw);
    float4 z = float4(centerTap(t0,pos.xy,q.h.x,u),centerTap(t1,pos.zw,q.h.x,u),
                      centerTap(t2,q.j.xy,q.h.x,u),centerTap(t3,q.l.xy,q.h.x,u));
    float4 info = float4(q.f.x*q.scale/u,q.h.x,saturate(4*u),3*q.h.w);
    float4 errors = float4(q.f.y,q.j.z,q.l.z,q.f.z);
    float4 control = float4(measured*2-2,diversity,auxGate);
#ifdef ZSR_LINES
    float4 camera = indexRef[int2(3,0)];
    float4 turn = 0;
    [branch] if (camera.z>=turnThreshold) {
        accept = lineSupport(s,camera.z,q.h.w,measured);
        [branch] if (accept>.001) {
            turn = turnWeights(q,s,fixedStats,camera,u,t0,t1,t2,t3,pos,z,info,errors,control,guide);
            [branch] if (accept>.999) return turn;
        } else accept = 0;
    }
#endif
    float3 w = matchWeights(t0,t1,t2,t3,q.c*(q.scale/u),q.d*(q.scale/u),
        pos,float4(q.j.xy,q.l.xy),z,info,errors,control,q.g,float4(q.f.w,q.h.z,q.j.w,q.l.w));
    w.y *= (u/q.scale)*smoothstep(.3025,12.25,65025*(u*u-.0009));
    w.z += .7;
#ifdef ZSR_LINES
    return lerp(float4(w,0),turn,accept);
#else
    return float4(w,0);
#endif
}

// Keep the original Pivot training target independent of the line model.
float3 resolveMotion(PhasePatch q, HistorySample s, float measured, float diversity, float2 auxGate) {
    float4 unused;
    float skip;
    return motionWeights(q,s,measured,diversity,auxGate,0,unused,skip).xyz;
}
#endif
#endif

// An integer translation never changes the sampling lattice. Measure the
// largest fractional displacement along each axis from the available taps.
float phaseDiversity(PhasePatch q) {
    float2 center = q.e.xy*.5;
    float2 a = abs(frac(q.e.zw-center+.5)-.5);
    float2 b = abs(frac(q.j.xy-center+.5)-.5)*q.j.w;
    float2 c = abs(frac(q.l.xy-center+.5)-.5)*q.l.w;
    return saturate(1.18*dot(max(a,max(b,c)),float2(1,1)));
}

// Contour packs two independent display controls into the existing UNORM8
// history alpha. Keep the pair with the reconstructed RGB on an exact hold.
// A spatial reset starts opaque (255), meaning full alpha and no filtering.
float4 resolvePixel(float4 fresh, float4 prior, float hold, float activity, float measured) {
    float4 result = lerp(fresh,prior,hold);
#ifndef ZSR_LINES3
    if (flags)
#endif
    {
        float previousAlpha = (uint(round(255*prior.a)) & 15)/15.;
        uint alpha = uint(round(saturate(lerp(fresh.a,previousAlpha,hold))*15));
        // 0..4 recover ordinary Detail as the input gets crisper.
        // 5..14 also smooth along a stroke. Reserve 15 for bypass.
        float strength = smoothstep(.69,.83,measured);
        uint gate = activity<0 ? 15 : uint(round(4*strength+10*saturate(activity)));
#ifdef ZSR_MATCH
        if (gate==15) alpha=max(1u,alpha); // 240 is reserved for an exact spatial pass.
#endif
        result.a = (16*gate+alpha)/255.;
    }
    return result;
}
#endif

#ifdef ZSR_LINES
float3 diagonalLuma(float3 rgb, float2 fit) {
    return rgb+fit.y*(fit.x-dot(rgb,K709));
}

// Registered surfaces keep their temporal color. Only a rejected fit
// needs a color estimate made entirely from the current input.
// Re-read the current patch only on that path. Keeping both color fits
// live in fixedPatch costs registers and arithmetic even on full holds.
float3 revealedEdge(float3 rgb, float2 edge, int2 p, float2 n) {
    rgb=diagonalLuma(rgb,edge);
    float2 size; area_tex.GetDimensions(size.x,size.y);
    int2 cell = int2(((p+0.5)/n)*size);
    float2 low=1, high=-1;
    float4 chromaMoment=0;
    float3 colors=0, redBlue=0, greenMagenta=0;
    [unroll] for (int j=-1; j<=1; ++j) [unroll] for (int i=-1; i<=1; ++i) {
        int2 q = clamp(cell+int2(i,j),0,int2(size)-1);
        float3 tap = area_tex[q].rgb;
        float2 hue=float2(tap.r-tap.b,tap.g-.5*(tap.r+tap.b));
        low=min(low,hue);
        high=max(high,hue);
        chromaMoment+=float4(i,j,i,j)*hue.xxyy;
        colors+=tap;
        redBlue+=tap*hue.x;
        greenMagenta+=tap*hue.y;
    }
    float2 offset=(p+.5)*size/n-cell-.5;
    // Use the stronger color step. Projecting its RGB cross-products
    // onto that axis gives the second moment without another sample.
    float2 range=high-low;
    float width=max(range.x,range.y);
    [branch] if (width>.16) {
        bool green=range.y>range.x;
        float3 axis=colorAxis(green);
        float3 product=green ? greenMagenta : redBlue;
        float a=green ? low.y : low.x, b=green ? high.y : high.x;
        float total=dot(colors,axis), squares=dot(product,axis);
        float residual=(a+b)*total-squares-9.*a*b;
        float clean=saturate(1.-4.*residual/(9.*width*width));
        float2 normal=green ? chromaMoment.zw : chromaMoment.xy;
        float3 fit=edgeCoverage(normal,(total/9.-a)/width,width,offset);
        // Prefiltering reduces both contrast and separation. Keep
        // the directional test even for a soft transition.
        float weight=smoothstep(.16,.27,width)*smoothstep(.50,.75,clean)*fit.y;
        // Fit each channel to the same coverage. Bound the slope
        // where the colors differ little along the selected axis.
        float variance=max(.003,squares-total*total/9.);
        float3 gain=clamp((product-colors*total/9.)/variance,-1.5,1.5);
        rgb+=.65*gain*weight*(a+width*fit.x-dot(rgb,axis));
    }
    return rgb;
}

// At a fractional footprint, bilinear interpolation can pull the old
// silhouette back into view even after rejecting temporal history.
// First favor changed taps when part of the footprint remained stable.
float3 revealedColor(float2 uv, float3 base, out float flat) {
    float2 size; area_tex.GetDimensions(size.x,size.y);
    float2 pos=uv*size-.5;
    float2 f=frac(pos);
    float3 sum=0;
    float3 tap[4];
    float oldLow=1, oldHigh=0;
    float support=0, changedArea=0, low=1, high=0;
    [unroll] for (int y=0;y<2;++y) [unroll] for (int x=0;x<2;++x) {
        int2 p=clamp(int2(floor(pos))+int2(x,y),0,int2(size)-1);
        float3 color=area_tex[p].rgb;
        float3 prev=aux[p].rgb;
        tap[x+2*y]=color;
        float lum=dot(prev,K709);
        oldLow=min(oldLow,lum);
        oldHigh=max(oldHigh,lum);
        float3 diff=abs(color-prev);
        float change=max(max(diff.x,diff.y),diff.z);
        float area=(x?f.x:1.-f.x)*(y?f.y:1.-f.y);
        changedArea+=area*(1.-repeatWeight(change,1.));
        float w=area*smoothstep(.03,.18,change);
        sum+=w*color;
        support+=w;
        low=min(low,change);
        high=max(high,change);
    }
    float contrast=smoothstep(.08,.36,high-low)*(1.-smoothstep(.02,.07,low));
    // On an otherwise stationary surface, a changed corner alone
    // should not pull the whole footprint toward the moving neighbor.
    contrast*=saturate(3.*changedArea);
    // On a textured prior the changed taps can just be a shifted pattern.
    float oldSpan=oldHigh-oldLow;
    contrast*=1.-smoothstep(.10,.20,oldSpan)*(1.-smoothstep(.25,.40,oldSpan));

    // On a flat prior a few changed taps can belong to the neighboring
    // surface. Favor changed taps only on their side of the edge.
    flat=1.-smoothstep(.003,.018,oldSpan);
    float visible=smoothstep(.25,.75,support);
    contrast*=lerp(1.,1.25*visible,flat);
    // Cancel the division by support. The blend weight is at most
    // 1.44 * 1.25 * support * (1 - support), hence at most 45%.
    float3 fresh=base+1.44*contrast*(1.-support)*(sum-support*base);

    // Both sides may have changed. A nearly flat old patch can reveal a
    // textured surface beside a flat one. Require a step on both rows
    // (columns), then bias toward the column (row) with variation along
    // the edge. Use the same four current samples and stay in their hull.
    float2 h=abs(float2(dot(tap[0]-tap[1],K709),dot(tap[2]-tap[3],K709)));
    float2 v=abs(float2(dot(tap[0]-tap[2],K709),dot(tap[1]-tap[3],K709)));
    float2 strength=float2(min(h.x,h.y),min(v.x,v.y));
    float2 variation=float2(v.y-v.x,h.y-h.x);
    float2 bias=sign(variation)*smoothstep(.003,.04,abs(variation));
    bias*=1.-smoothstep(.002,.03,strength.yx);
    bias*=smoothstep(.08,.32,strength);
    float2 g=saturate(f+.7*bias);
    float3 edge=lerp(lerp(tap[0],tap[1],g.x),lerp(tap[2],tap[3],g.x),g.y);
    float weight=max(abs(bias.x),abs(bias.y))*flat*visible;
    return lerp(fresh,edge,.32*weight);
}
#endif

[numthreads(8,8,1)]
void HistoryResolve(uint3 id : SV_DispatchThreadID) {
#ifdef ZSR_LINES3
    // Lines 3 and 4 always run level 6 with contours on both hosts.
    // Discard the bootstrap and the old two-frame network here.
#define ZSR_RESOLVE_PHASE true
#define ZSR_RESOLVE_CONTOUR true
#else
#define ZSR_RESOLVE_PHASE (level==6)
#define ZSR_RESOLVE_CONTOUR flags
#endif
    float2 n; out_color.GetDimensions(n.x,n.y);
    if (any(id.xy>=n)) return;
#ifdef ZSR_MATCH
    [branch] if (ZSR_RESOLVE_PHASE && ZSR_RESOLVE_CONTOUR && dep[int2(3,0)]<0) {
        out_color[id.xy]=float4(showA[id.xy].rgb,240./255.);
        return;
    }
#endif
    float4 panel;
    float2 edge;
    float tintChange;
    float4 fixedStats = fixedPatch(id.xy,n,panel,edge,tintChange);
    float trust = dep[int2(0,0)];
#ifdef ZSR_RESOLVE
    const float floorRatio = .819;
#ifdef ZSR_LINES
    // Small saturated marks pinned to the screen can be darker than
    // either input after repeated feedback. Reconstruct directly from this
    // frame. Large changes, neutral text and scene cuts keep their own path.
    [branch] if (ZSR_RESOLVE_PHASE && ZSR_RESOLVE_CONTOUR && indexRef[int2(3,0)].z>=turnThreshold && trust>.99) {
        float stable = 1-smoothstep(.024,.066,fixedStats.y);
        float quiet = 1-smoothstep(.125,.32,fixedStats.x);
        float tint = smoothstep(.135,.32,panel.y);
        float amount = smoothstep(.048,.176,panel.x)*(stable*quiet*tint);
        [branch] if (amount>.005) {
            float2 size; area_tex.GetDimensions(size.x,size.y);
            float3 box = area_tex.SampleLevel(lin,(id.xy+.5)/n,0).rgb;
            float strength = size.x*2==n.x ? .82 : .52;
            float3 rgb = lerp(showA[id.xy].rgb,box,strength*amount);
            out_color[id.xy]=float4(rgb,(255-round(15*amount))/255.);
            return;
        }
    }
#endif
    float hold = repeatWeight(fixedStats.y,trust);
    [branch] if (ZSR_RESOLVE_PHASE && hold==1) {
        out_color[id.xy]=src[id.xy];
        return;
    }
    // Neither learned term nor the optional linear mix can contribute.
    // On a partial reset keep exactly the original fractional hold.
    float measured = detailRatio();
#ifdef ZSR_LINES2
    // A well constrained turn supplies subpixel diversity even on
    // smoothed inputs. Keep the existing reset and repeat decisions.
    if (ZSR_RESOLVE_PHASE && ZSR_RESOLVE_CONTOUR && indexRef[int2(3,0)].z>.94 && trust>.99) {
        float lift=smoothstep(.2,.48,indexRef[int2(3,0)].y)*smoothstep(.55,.74,measured);
        measured=lerp(measured,max(measured,.90),lift);
    }
#endif
    float strokes = smoothstep(.766,.882,measured)*smoothstep(.50,.84,fixedStats.z);
    [branch] if (ZSR_RESOLVE_PHASE && (trust==0 || dep[int2(2,0)]==0 || measured<=floorRatio)) {
        float4 base = float4(showA[id.xy].rgb,1);
        float activity = trust>0 && measured<=floorRatio ? strokes : -1;
        out_color[id.xy]=resolvePixel(base,src[id.xy],hold,activity,measured);
        return;
    }
#endif
    float2 uv=(id.xy+.5)/n;
    float4 field=showB.SampleLevel(lin,uv,0);
#ifdef ZSR_LINES
    // Shared hints can straddle a silhouette. Check them before fetching
    // the full history neighborhood, which neither early result needs.
    [branch] if (knob>0) {
        float4 a=indexRef[int2(0,0)], b=indexRef[int2(1,0)], fit=indexRef[int2(3,0)];
        float2 camera=projectedMotion(uv,a,b,indexRef[int2(2,0)],fit.z);
        float2 delta=field.xy-camera;
        bool apart=dot(delta,delta)>.25;
        // During a fitted turn or pan a coarse hint can add false detail
        // to a ramp. Permit more contrast only within half a source pixel
        // of camera motion. Keep partial holds, strokes and fast rolls.
        bool pan=!apart && fit.y>.40 && dot(camera,camera)>.25;
        bool ramp=panel.x<(apart ? .225 : .30) && fixedStats.z<.8;
        [branch] if ((fit.z>=turnThreshold || pan) && hold==0 && ramp &&
                     max(abs(a.w),abs(b.x))<16.) {
            // Keep the spatial RGB. Code 240 bypasses all contrast
            // recovery. Code 255 lets the display pass decide.
            bool detail=measured>=.932 && (displayFlags() & ZSR_FILTERED_EDGE_BIT)!=0;
            out_color[id.xy]=float4(showA[id.xy].rgb,detail ? 1 : 240./255.);
            return;
        }
        [branch] if (fixedStats.y>.06 && fixedStats.z<.96) {
            // A moving edge can cover the background while the coarse
            // vector still agrees with the pan. Verify the actual sample
            // when a two-tone patch also changes color.
            bool lost=apart;
            bool changed=field.z>.026 && fixedStats.y>panel.x+.03;
            bool colorStep=pan && fixedStats.z>.70 && tintChange>.08;
            [branch] if (!apart && (changed || colorStep)) {
                float2 size; area_tex.GetDimensions(size.x,size.y);
                lost=reprojectionError(uv,uv+field.xy/size)>.055;
            }
            [branch] if (lost) {
                // Fine texture can change without revealing a new surface.
                // Where HistoryCut finds that ambiguity, keep the full pull
                // only for saturated patches or a large net color change.
                float evidence=max(dep[int2(2,0)],max(5.*panel.y,fixedStats.w));
                float reliability=smoothstep(.10,.60,evidence);
                float pull=lerp(.20,1.,reliability);
                float3 base=showA[id.xy].rgb;
                float flat;
                float3 freshColor=revealedColor(uv,base,flat);
                // A flat foreground can linger beside a moving boundary.
                // With weak evidence, limit the edge fit and require a
                // clearer contour before smoothing the departing surface.
                float uncertain=(1.-reliability)*flat;
                edge.y*=1.-uncertain;
                float3 rgb=revealedEdge(lerp(base,freshColor,pull),edge,id.xy,n);

                // Allow contour smoothing without a prior or a hold.
                // A fitted turn would also enable stroke repair, so keep
                // the original bypass there.
                float activity=smoothstep(.766,.882,measured)*smoothstep(.40+.25*uncertain,.75,fixedStats.z);
                float4 fresh=float4(rgb,1);
                out_color[id.xy]=fit.z<turnThreshold ?
                    resolvePixel(fresh,0,0,activity,measured) : fresh;
                return;
            }
        }
    }
#endif
    HistorySample s = historySample(id.xy,n,fixedStats.xy,field);
    if (ZSR_RESOLVE_PHASE) {
        float2 auxGate = ambiguous.SampleLevel(lin,(id.xy+.5)/n,0);
#if defined(ZSR_RESOLVE) && !defined(ZSR_LINES4)
        float3 bounded = boundHistory(id.xy,n,s.prior.rgb,auxGate.y);
        s.past = (bounded-s.base)*s.prior.a*trust*saturate(1.45-.68*s.a.z);
#endif
        PhasePatch q = phasePatch(id.xy,n,s);
#ifndef ZSR_MATCH
        float2 w = phaseWeights(q.a,q.b,q.c,q.d,q.e,q.f,q.g,q.h,q.i,q.j,q.k,q.l);
#endif
        // With a slow pan even real features can look screen-locked. Relax
        // the veto only for small, locally consistent displacements.
        float slow = (1-smoothstep(0.28,0.90,s.b.w))*(1-smoothstep(0.10,0.45,s.b.z));
        float gate = lerp(s.motion,1,slow*dep[int2(1,0)]);
#ifdef ZSR_RESOLVE
        float content = smoothstep(.87,1.29,measured);
        float fine = smoothstep(1.,1.36,measured);
        float usable = smoothstep(floorRatio,.932,measured)*dep[int2(2,0)];
        // Retain the screen-space veto around fixed, changing UI. A patch
        // that really moves and offers new phases can recover more history.
        float stationary = saturate(1-2*s.b.x)*smoothstep(.015,.23,s.a.z);
        float strength = lerp(s.motion,1,.35*(1-stationary));
        float diversity = phaseDiversity(q);
        gate = usable*lerp(gate*(1-auxGate.x),1,content*strength);
        gate = max(gate,usable*s.motion*diversity);
        gate *= 1-(1-content)*.4*(1-diversity);
#ifdef ZSR_LINES3
        float pin=screenPin(panel);
        float4 fresh=recurrentPixel(s,q,measured,trust,diversity,auxGate,gate,fine,pin,id.xy,n);
        float activity=s.motion*strokes*(1.-pin);
        fresh.rgb=diagonalLuma(fresh.rgb,edge);
        out_color[id.xy]=resolvePixel(fresh,src[id.xy],s.hold,activity,measured);
#else
        float alpha = 1-trust*gate*max(fine,auxGate.y);
#ifdef ZSR_MATCH
        float4 guide;
        float accept;
        float4 w = motionWeights(q,s,measured,diversity,auxGate,fixedStats,guide,accept);
#else
        // Remove the 0.03 normalization floor before judging signal support.
        // At 0.55 to 3.5 levels RMS, fade in the learned luma correction.
        // Otherwise it can print the 2x2 or 3x3 phase grid on a flat surface.
        // Keep the reprojected colour term independent of this test.
        w.y *= smoothstep(.3025,12.25,65025*(q.scale*q.scale-.0009));
#endif
#endif
#else
        gate *= dep[int2(2,0)]*(1-auxGate.x);
        float alpha = 1-gate*trust;
#endif
#ifndef ZSR_LINES3
        float3 rgb = s.base + gate*(w.x*s.past + w.y*q.scale*trust);
        // In a registered patch with unstable fine detail the old guard can
        // reject every dark wire sample against a bright background. Integrate
        // in approximate linear light only where the coarse image still agrees.
        float mix=s.prior.a*gate*saturate(1.6*trust-.6)*auxGate.y*(1-smoothstep(.15,.65,s.b.z));
        float3 current=lerp(s.base,saturate(rgb),.65);
        float3 filtered=sqrt(lerp(current*current,s.prior.rgb*s.prior.rgb,.72));
        float3 diff=s.prior.rgb-s.base;
        float3 change=abs(diff);
        mix*=1-smoothstep(.18,.55,max(change.x,max(change.y,change.z))-abs(dot(diff,K709)));
#ifdef ZSR_MATCH
        mix *= w.z;
#endif
        rgb=lerp(rgb,filtered,mix);
#ifdef ZSR_RESOLVE
        float activity = s.motion*strokes;
#ifdef ZSR_LINES
        rgb += dot(s.prior.rgb-rgb,K709)*.93*w.w*s.prior.a*gate*trust;
        if (q.l.w>0 && accept>0) {
            float certainty = limitLine(q,s,guide,gate*accept,trust,rgb,alpha);
            activity = max(activity,.30*certainty);
        }
        rgb=diagonalLuma(rgb,edge);
#endif
        out_color[id.xy] = resolvePixel(float4(rgb,alpha),src[id.xy],s.hold,activity,measured);
#else
        out_color[id.xy] = lerp(float4(rgb,alpha),src[id.xy],s.hold);
#endif
#endif
        return;
    }
#ifndef ZSR_LINES3
    float2 blend = historyWeights(s.a,s.b,s.c,s.d);
    if (level==3) blend = float2(0.5*saturate(1.25-s.a.x),0); // training bootstrap
    if (level==4) blend = float2(0.5,0); // matched control with identical guards and refit
    if (level==0 || level==5) {
        // Coherent subpixel translations have plentiful phase information.
        float coherent = saturate(1.6-s.b.w*2) * saturate(1.3-s.b.z*2) * saturate(1.5-s.a.w*1.5) * saturate(s.b.w*8);
        blend = lerp(blend,float2(0.56,0),coherent);
    }
    if (level==0 || level==4 || level==5) blend *= s.motion;
    if (level==5) blend.x = 0; // detail only
    if (level==1) {
        // Filtered content has fewer aliases. Spend history only on well registered edges.
        float strength = saturate(1-2*s.a.w) * saturate(1-2*s.b.z) * saturate(1-2*s.a.z);
        blend *= strength * saturate(2*max(s.d.x,s.d.y)) * float2(0.52,0.25);
    }
    float3 reconstructed = s.base + blend.x*s.past + blend.y*s.detail;
    float alpha = level==1 ? (1-s.hold) : 1;
    out_color[id.xy] = float4(lerp(reconstructed, src[id.xy].rgb, s.hold), alpha);
#endif
#undef ZSR_RESOLVE_PHASE
#undef ZSR_RESOLVE_CONTOUR
}

#ifdef ZSR_RESOLVE
// Local tangent of lines in the completed image. Work only at presentation
// so that a correction cannot accumulate over successive real frames.
float contourLuma(int2 p, int2 size) {
    return dot(showA[clamp(p,0,size-1)].rgb,K709);
}

// Four 2x2 cells per row. With corner differences a and b the central
// gradient is ((a+b)/2,(a-b)/2). Sum their outer products in a rotated
// basis. Opposite sides of a narrow stroke should vote for the same axis.
float3 contourRow(float4 top, float topEnd, float4 bottom, float bottomEnd, float4 weight) {
    float4 a = float4(bottom.yzw,bottomEnd)-top;
    float4 b = float4(top.yzw,topEnd)-bottom;
    return float3(dot(weight*a,a),dot(weight*b,b),dot(weight*a,b));
}

float contourCubic(float a, float b, float c, float d, float t) {
    return lerp(b,c,t)-.55*t*(1-t)*lerp(a+c-2*b,b+d-2*c,t);
}

#ifdef ZSR_LINES4
#include "stroke_weights.hlsl"
#endif

float contourDelta(int2 p, int2 n, float y, float contrast, float delta, float control, float certainty) {
    // Preserve high-contrast lettering even when the rest of the scene
    // looks prefiltered. Fade the extra Detail boost on soft edges.
    float gain = lerp(.15,.82,saturate(control*.25));
    float strength = saturate((control-4)/10);
    float active = strength;
    if (knob>1) delta *= lerp(gain,1,max(active,.97*smoothstep(.1,.22,contrast)));
#ifdef ZSR_LINES
    float repair = (displayFlags() & ZSR_STROKE_REPAIR_BIT)*smoothstep(.04,.32,active);
    [branch] if ((contrast<.055 || active<=.001) && (repair<=0 || contrast<.015)) return delta;
#else
    [branch] if (contrast<.055 || active<=.001) return delta;
#endif

    float v[25];
    [unroll] for (int k=0; k<25; ++k)
        v[k] = contourLuma(p+int2(k%5-2,k/5-2),n);
    float3 tensor = 0;
    [unroll] for (int row=0; row<4; ++row) {
        int a = row*5;
        float4 top = float4(v[a],v[a+1],v[a+2],v[a+3]);
        float4 low = float4(v[a+5],v[a+6],v[a+7],v[a+8]);
        float4 weight = row==0 || row==3 ? float4(.74,.74,.74,.74) : float4(.74,1,1,.74);
        tensor += contourRow(top,v[a+4],low,v[a+9],weight);
    }
    float2 axis = float2(tensor.z,.5*(tensor.x-tensor.y));
    float power = length(axis);
    float coherence = power/max(.0001,.5*(tensor.x+tensor.y));
    // Half-angle formula for tangent slope. Interpolate on the less
    // variable axis so the fractional displacement never exceeds one.
    float t = abs(axis.y)/max(.0001,abs(axis.x)+power);
    active *= smoothstep(.055,.25,contrast)*smoothstep(.61,.905,coherence)*smoothstep(.025,.155,t);
    bool vert = axis.x>=0;
    bool neg = axis.y>0;
    // Average the opposite taps before interpolation. All reads stay
    // inside the same 5x5 footprint, including for the outermost pair.
    float d0 = v[6]+v[18], d1 = v[8]+v[16];
    float x0 = v[5]+v[19], x1 = v[9]+v[15];
    float y0 = v[1]+v[23], y1 = v[3]+v[21];
    float b = vert ? v[7]+v[17] : v[11]+v[13];
    float d = vert ? (neg ? x1 : x0) : (neg ? y1 : y0);
    float e = vert ? (neg ? y0 : y1) : (neg ? x0 : x1);
    float f = vert ? v[2]+v[22] : v[10]+v[14];
    float g = vert ? (neg ? y1 : y0) : (neg ? x1 : x0);
    float h = neg ? v[4]+v[20] : v[0]+v[24];
    float nearPair = contourCubic(neg?d0:d1,b,neg?d1:d0,d,t);
    float farPair = t<.5 ? contourCubic(e,f,g,h,2*t) : contourCubic(f,g,h,h,2*t-1);
    float along = .5*lerp(nearPair,farPair,.45)-y;
    // Recover a little of the perpendicular contrast lost at fractional taps.
    float normal = y-.5*(vert ? v[11]+v[13] : v[7]+v[17]);
    float correction = 1.008*along + normal*4*t*(1-t)*.053;
    float regular = lerp(delta,clamp(delta+correction,-.32*contrast,.32*contrast),active);
#ifdef ZSR_LINES
#ifdef ZSR_LINES4
    // Fade in from the early return so a one-level change at the
    // contrast threshold cannot switch on the entire gap correction.
    regular += .43*(lineGap(v,y)*repair)*smoothstep(.015,.043,contrast);
#else
    regular += .43*(lineGap(v,y)*repair);
#endif
    // Reduce the silhouette test to one scalar before stroke repair.
    // Apply its correction last to preserve the addition order.
    float edgeLift = 0;
    // A smooth plateau opposite texture suggests a filtered silhouette.
    // Use three outer taps per side from the existing contour window.
    // Bound the extra correction by the distance to the nearer inner tap.
    [branch] if (knob==1 && (displayFlags() & ZSR_EDGE_GUARD_BIT)!=0) {
        float2 first = vert ? float2(v[5],v[9]) : float2(v[1],v[21]);
        float2 outer = vert ? float2(v[10],v[14]) : float2(v[2],v[22]);
        float2 last = vert ? float2(v[15],v[19]) : float2(v[3],v[23]);
        float2 inner = vert ? float2(v[11],v[13]) : float2(v[7],v[17]);
        float2 spread = max(abs(first-outer),abs(last-outer));
        float2 flat = max(spread,.5*abs(inner-outer));
        float flatSide = min(flat.x,flat.y), roughSide = max(spread.x,spread.y);
        float confidence = (1-smoothstep(.004,.012,flatSide))*smoothstep(.012,.028,roughSide)
                         * smoothstep(.04,.08,abs(inner.x-inner.y))*smoothstep(.61,.905,coherence);
        confidence *= strength;
        float cap = max(0.,min(.035,min(y-min(inner.x,inner.y),max(inner.x,inner.y)-y)));
        edgeLift = confidence*clamp(.4*normal,-cap,cap);
#ifndef ZSR_LINES4
        regular += edgeLift;
#endif
    }
#ifdef ZSR_LINES4
    // Steer with the full tensor. The signed correction does not pick a
    // foreground or flip the patch at an axis tie. No history writes.
    [branch] if (repair>.001) {
#ifdef ZSR_STROKE_TENSOR
        float offset=restoreStroke(v,tensor,control,certainty);
#else
        // Replays with the original 509-parameter checkpoint.
        float offset=restoreStroke(v,vert,neg,control,certainty);
#endif
        float opacity=repair*smoothstep(.017,.05,contrast);
        regular=lerp(regular,(knob>1?delta:0.)+offset,opacity);
    }
    regular += edgeLift;
#endif
#endif
    return regular;
}
#endif

#ifdef ZSR_LINES4
// A color edge can have almost no luma contrast. Take a centered RGB
// gradient in both directions. At a corner a one-level change can swap
// the two strongest neighbors, so do not use either alone as the axis.
float3 colorCoverage(int2 p, int2 n, float3 base, float3 gx, float3 gy, float edge2) {
    [branch] if (edge2<=.0025) return base;
    float xx=dot(gx,gx), yy=dot(gy,gy), xy=dot(gx,gy);
    float trace=xx+yy;
    float2 pair=float2(xx-yy,2.*xy);
    float gap=length(pair);
    // Project the principal eigenvector of the 2x2 structure tensor into
    // RGB. Pick the larger pivot for stability. Either sign works because
    // the signed coverage estimate changes sign with the axis.
    float3 axis=(gap+abs(pair.x))*(xx>yy ? gx : gy)+pair.y*(xx>yy ? gy : gx);
    float3 hue=axis-dot(axis,K709);
    float power=dot(hue,hue), norm=dot(axis,axis);
    // For RGBA8 neighbors a nonzero trace is at least (1/255)^2.
    // If both differences vanish, gap is zero and the test fails.
    [branch] if (gap>.34*trace && power>.65*.65*norm) {
        // Opposite neighbors can agree across a thin stripe. A corner can
        // have two good directions. Fade the correction in both cases.
        float trust=smoothstep(.34,.86,gap/trace)*smoothstep(0.,.36,trace/edge2);
        float3 chromatic=hue*rsqrt(power);
        float3 dir=chromatic-dot(chromatic,1.)*K709;
        float low=0,high=0,volume=0;
        float2 first=0;
        [loop] for (int j=0;j<25;++j) {
            int2 offset=int2(j%5-2,j/5-2);
            float3 neighbor=showA[clamp(p+offset,0,n-1)].rgb;
            float value=dot(neighbor-base,dir);
            volume+=value;
            first+=value*offset;
            low=min(low,value);
            high=max(high,value);
        }
        float span=max(.001,high-low);
        float mid=.5*(low+high);
        float delta=clamp(mid+.91*(.2*volume-5.*mid),low,high);
        float support=length(first)/(15.*span);
        float mask=smoothstep(.56,.80,support)*smoothstep(.65,1.01,sqrt(power/norm))
                   *smoothstep(.05,.16,sqrt(edge2))*smoothstep(.09,.215,span);
        base+=.93*(trust*mask)*delta*chromatic;
    }
    return base;
}
#endif

// Apply contrast recovery only for presentation. Recycling this pass in the
// history texture would amplify ringing on each successive frame.
void presentHistory(uint3 id, bool contour) {
    int2 n; showA.GetDimensions(n.x,n.y);
    int2 p = id.xy;
    if (any(p>=n)) return;
    float4 base = showA[p];
#ifdef ZSR_RESOLVE
    uint control = uint(round(255*base.a));
#ifdef ZSR_MATCH
    if (contour && control==240) {
        out_color[p]=float4(base.rgb,1);
        return;
    }
#endif
    if (contour) base.a = (control & 15)/15.;
#endif
    float y = dot(base.rgb,K709);
#ifdef ZSR_LINES4
    float3 gx=0,gy=0;
    float edge2=0;
#endif
    float accum = 0, farSum = 0, lo = y, hi = y;
    [unroll] for (int k=0;k<4;++k) {
        int2 d = int2(k<2, k>=2)*(1-2*(k&1));
        float3 value = showA[clamp(p+d,0,n-1)].rgb;
        float tap = dot(value,K709);
#ifdef ZSR_LINES4
        float3 diff=value-base.rgb;
        float energy=dot(diff,diff);
        edge2=max(edge2,energy);
        if (k==0) gx=value;
        if (k==1) gx-=value;
        if (k==2) gy=value;
        if (k==3) gy-=value;
#endif
        if (knob>1) farSum += dot(showA[clamp(p+2*d,0,n-1)].rgb,K709);
        accum += tap;
        lo = min(lo,tap);
        hi = max(hi,tap);
    }
    float amount = min(0.035,0.16*(hi-lo));
    float delta = knob*clamp(0.22*(y-0.25*accum),-amount,amount);
    if (knob>1) {
        float boost = 0.38*(y-0.25*accum)+0.20*(y-0.25*farSum);
        if (knob>2) boost *= 0.58;
#ifdef ZSR_RESOLVE
        float edge = smoothstep(.081,.325,hi-lo);
        boost *= (1.13-.75*edge)*lerp(.42,1,base.a);
#endif
        float limit = min(0.063,0.25*(hi-lo));
        delta = clamp(boost,-limit,limit);
#ifdef ZSR_RESOLVE
        // Reserve most of the contrast recovery for the inside of edges.
        delta = clamp(delta,lo-y-limit*.37,hi-y+limit*.37);
#endif
    }
#ifdef ZSR_LINES
    // Fade in the existing four-neighbor correction with two or three
    // samples. The saved RGB and explicit Detail boost stay unchanged.
    uint display = displayFlags();
    float recovery = saturate(.5*(float((display>>ZSR_RECOVERY_SHIFT)&ZSR_RECOVERY_MASK)-1.));
    if (knob==1 && (display & ZSR_EDGE_GUARD_BIT)!=0) {
        // Skip the extra contrast on flat regions. At strong edges,
        // fade corrections away from the trimmed mean of five taps.
        float gain = .64*smoothstep(.025,.081,hi-lo);
        float bounded = clamp(gain*(y-.25*accum),-amount,amount);
        float toward = (accum-hi-lo-2*y)*sign(bounded);
        float weight = 1-smoothstep(.04,.20,hi-lo)*(1-smoothstep(0,.008,toward));
        delta = delta*(1-base.a)+base.a*recovery*bounded*weight;
    } else delta *= knob>1 ? 1 : 1-base.a*(1-recovery);
#else
    delta *= knob>1 ? 1 : 1-base.a;
#endif
#ifdef ZSR_RESOLVE
#ifdef ZSR_LINES
    // Detail can overdraw a line already present in the latest frame.
    if (contour && control<240 && knob>1 && (displayFlags() & ZSR_STROKE_REPAIR_BIT)!=0)
        delta *= lerp(.08,1.,base.a);
#endif
#ifdef ZSR_LINES
    if (contour && control>=240) delta *= base.a;
#endif
    if (contour && control<240) delta = contourDelta(p,n,y,hi-lo,delta,float(control>>4),base.a);
#endif
#ifdef ZSR_LINES4
    if (contour && control<240)
        base.rgb=colorCoverage(p,n,base.rgb,gx,gy,edge2);
#endif
    out_color[p] = float4(base.rgb+delta,1);
}

[numthreads(8,8,1)]
void HistoryFinish(uint3 id : SV_DispatchThreadID) {
    presentHistory(id,false);
}

#ifdef ZSR_RESOLVE
[numthreads(8,8,1)]
void HistoryContour(uint3 id : SV_DispatchThreadID) {
    presentHistory(id,true);
}
#endif

// A second, spatial controller for inputs made by integrating over pixel areas.
// Orient both neighbourhoods relative to the nearest low-resolution sample.
[numthreads(8,8,1)]
void InverseArea(uint3 id : SV_DispatchThreadID) {
    uint2 p=id.xy, n, size;
    showA.GetDimensions(n.x,n.y);
    src.GetDimensions(size.x,size.y);
    if (any(p>=n)) return;
    float2 pos=(p+.5)*size/n-.5;
    int2 center=int2(floor(pos+.5));
    int2 s=1-2*int2(pos<center);
    float3 base=showA[p].rgb;
    float y=dot(base,K709);
    float a[41];
    [unroll] for(int j=0;j<16;++j) {
        int2 index=center+s*(int2(j%4,j/4)-1);
        a[j]=dot(src[clamp(index,0,int2(size)-1)].rgb,K709)-y;
    }
    [unroll] for(int i=0;i<25;++i) {
        int2 index=int2(p)+s*(int2(i%5,i/5)-2);
        a[16+i]=dot(showA[clamp(index,0,int2(n)-1)].rgb,K709)-y;
    }
    float4 u=float4(a[5],a[6],a[9],a[10]);
    float4 v=float4(a[23],a[27],a[29],a[33]);
    float scale=sqrt(.0004+.125*(dot(u,u)+dot(v,v)));
    [unroll] for(int k=0;k<41;++k) a[k]=clamp(a[k]/scale,-4,4);
    float2 f=abs(pos-center)*2;
    float2 w=spatialWeights(float4(a[0],a[1],a[2],a[3]),float4(a[4],a[5],a[6],a[7]),
        float4(a[8],a[9],a[10],a[11]),float4(a[12],a[13],a[14],a[15]),
        float4(a[16],a[17],a[18],a[19]),float4(a[20],a[21],a[22],a[23]),
        float4(a[24],a[25],a[26],a[27]),float4(a[28],a[29],a[30],a[31]),
        float4(a[32],a[33],a[34],a[35]),float4(a[36],a[37],a[38],a[39]),
        float4(a[40],f,y),float4(saturate(scale*4),y/(y+scale),2.0*size.x/n.x-1,knob));
    float lap=-(a[23]+a[27]+a[29]+a[33])*.25;
    out_color[p]=float4(base+scale*(w.x*lap+w.y),1);
}

// One back-projection iteration for already filtered sources. The two-tap footprint
// is exact for area reduction at 1.5x and 2x. At other ratios this is an approximation.
[numthreads(8,8,1)]
void HistoryProject(uint3 id : SV_DispatchThreadID) {
    float2 low, high; area_tex.GetDimensions(low.x,low.y); src.GetDimensions(high.x,high.y);
    float2 q = (id.xy+0.5)*high/low;
    float2 center = floor(q)+0.5;
    float2 samplePos = center+clamp((q-center)*2*low/high,-0.5,0.5);
    float3 estimate = src.SampleLevel(lin,samplePos/high,0).rgb;
    historyField[id.xy] = float4(area_tex[id.xy].rgb-estimate,0);
}

[numthreads(8,8,1)]
void HistoryCorrect(uint3 id : SV_DispatchThreadID) {
    float2 n; out_color.GetDimensions(n.x,n.y);
    float4 h = showA[id.xy];
    out_color[id.xy] = float4(h.rgb + 1.15*h.a*catrom((id.xy+0.5)/n),1);
}

// Optional sparse training export runs after inference. Only this entry binds the reference.
// Samples for one image are planar float4 slices with a phase that changes each frame.
[numthreads(8,8,1)]
void HistorySamples(uint3 id : SV_DispatchThreadID) {
    uint w,h,layers; cout_.GetDimensions(w,h,layers);
    if (id.x>=w || id.y>=h) return;
    float2 n; showA.GetDimensions(n.x,n.y);
    uint2 p = id.xy*16 + ((id.xy*uint2(11,7) + level*uint2(7,11)) & 15);
    float4 field=showB.SampleLevel(lin,(p+.5)/n,0);
    HistorySample s = historySample(p,n,fixedError(p,n).xy,field);
    if (flags) {
        PhasePatch q = phasePatch(p,n,s);
        cout_[uint3(id.xy,0)] = q.a;
        cout_[uint3(id.xy,1)] = q.b;
        cout_[uint3(id.xy,2)] = q.c;
        cout_[uint3(id.xy,3)] = q.d;
        cout_[uint3(id.xy,4)] = q.e;
        cout_[uint3(id.xy,5)] = q.f;
        cout_[uint3(id.xy,6)] = q.g;
        cout_[uint3(id.xy,7)] = q.h;
        cout_[uint3(id.xy,8)] = q.i;
        cout_[uint3(id.xy,9)] = q.j;
        cout_[uint3(id.xy,10)] = q.k;
        cout_[uint3(id.xy,11)] = q.l;
        cout_[uint3(id.xy,12)] = float4(s.past/q.scale,s.hold);
        cout_[uint3(id.xy,13)] = float4((indexRef[p].rgb-s.base)/q.scale,q.scale);
        cout_[uint3(id.xy,14)] = float4(s.base,dep[int2(0,0)]);
        return;
    }
    cout_[uint3(id.xy,0)] = s.a;
    cout_[uint3(id.xy,1)] = s.b;
    cout_[uint3(id.xy,2)] = s.c;
    cout_[uint3(id.xy,3)] = s.d;
    cout_[uint3(id.xy,4)] = float4(s.past,s.hold);
    cout_[uint3(id.xy,5)] = float4(s.detail,0);
    cout_[uint3(id.xy,6)] = float4(indexRef[p].rgb-s.base,0);
}
