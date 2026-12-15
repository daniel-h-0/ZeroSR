// Lines 3 and 4. Both the rotation estimate and the direct registration
// use input images or flow already resident in the replay.
float3 basis2(float2 p);

// Register a turn with the luma gradients at its predicted locations.
// For a pure roll in Lines 4, solve for just the angle. The horizontal
// basis makes its derivative the perpendicular to the rotated ray.
// Reject mostly blank patches and far outliers in the normal equations.
// The denominator for the final support is at least 5% of the 1024 sites.
float verifyCamera(uint2 id,uint lane,inout float2 S,inout float b,inout float twist,
                   float2 scales,float R,inout float2 confidence,bool pure,bool refine) {
    float2 S0=S;float tw0=twist, b0=b;
    float photoScore=0;
    [loop] for (int it=0;it<(refine ? 2 : 4);++it) {
        float2 cs=float2(cos(twist),sin(twist));
        float v=max(.00001,length(S));
        float2 d=S/v;
        if (pure) d=float2(1.,0.);
        float2 e=orient(d,cs*float2(1,-1));
        float2 n=rotate90(d),l=rotate90(e);
        float g=sqrt(1.+v*b/(R*R));
        float axis=v*b/(R*(1.+g));
        float4 base=0,J=0,h=0,r=0,votes=0;
        [loop] for (int j=0;j<16;++j) {
            // Stagger samples between iterations. This moves only the
            // measurement locations inside the two already-rendered images.
            float2 tile=cameraSite(id,j)/32;
#ifdef ZSR_LINES4
            // The original stagger repeats across lanes. For fast turns
            // give each of the 32 x 32 cells its own sequence index.
            float slot=id.x*31+id.y*7+j;
            if (refine) {
                float2 cell=floor(32.*tile);
                slot=(cell.x+32.*cell.y)*3.+17.;
            }
            float2 jitter=frac(slot*float2(.382,.1173)+float(it)*float2(.619,.831))-.5;
#else
            float2 jitter=frac((id.x*31+id.y*7+j)*float2(.382,.1173)+float(it)*float2(.619,.831))-.5;
#endif
            float2 uv=tile+.55*jitter/32.;
            float2 q=(uv*2-1)*scales;
            float u=dot(q,e),t=dot(q,l);
            float z=max(.38,1.-b*u/R);
            float2 p=(S/R+orient(q,cs)+n*(axis/R)*t)/z;
            float2 puv=p/scales*.5+.5;
            if(any(puv<.004)||any(puv>.996))continue;
            float3 cur=area_tex.SampleLevel(lin,uv,0).xyz;
            float3 prev=search_tex.SampleLevel(lin,puv,0).xyz;
            float2 grad=prev.yz;
            float err=cur.x-prev.x;
            float gg=dot(grad,grad);
            float gc=dot(cur.yz,cur.yz);
#ifdef ZSR_LINES4
            // Start with a wider brightness tolerance. Once registered,
            // downweight inconsistent samples more strongly.
            float band=refine ? (it==0 ? .025 : .008) : .019;
            float cut=refine ? .16 : .078;
            float wt=rcp(1.+err*err/(band*band)+gg/(cut*cut));
#else
            float wt=rcp(1.+err*err/(.019*.019)+gg/(.078*.078));
#endif
            float2 jd=d+n*(t*b/(2.*g*R));
            float2 jn=n+(p*(b*t)-axis*(d*t+n*u))/v;
            float2 jb=p*u+n*(t*v/(2.*g*R));
            float2 jr=-d*t+n*(g*u)-p*(b*t/R);
            float4 x=float4(dot(grad,jd),dot(grad,jn),dot(grad,jb),dot(grad,jr))/z;
            if (pure) x.xyz=0.;
            base.xyz+=wt*pivotOuter(x.xy);
            h.xyz+=wt*pivotOuter(x.zw);
            J+=wt*x.xyxy*x.zzww;
            r+=x*(wt*err);
            float tex=smoothstep(.000015,.000225,gc+gg);
            float fit=1.-smoothstep(.013,.06,abs(err));
            float corr=saturate(2.*dot(orient(cur.yz,cs),prev.yz)/max(.000001,gg+gc));
            votes+=float4(1.,tex,tex*fit,tex*fit*corr);
        }
        fit0[lane]=base; fit1[lane]=J; fit2[lane]=h;
        pivotMoment[lane]=r; turnRhs[lane]=votes;
        GroupMemoryBarrierWithGroupSync();
        [unroll]for(uint stride=32;stride>0;stride>>=1) {
            if(lane<stride){
                fit0[lane]+=fit0[lane+stride];fit1[lane]+=fit1[lane+stride];
                fit2[lane]+=fit2[lane+stride];pivotMoment[lane]+=pivotMoment[lane+stride];
                turnRhs[lane]+=turnRhs[lane+stride];
            }
            GroupMemoryBarrierWithGroupSync();
        }
        float3 A=fit0[0].xyz;J=fit1[0];float3 C=fit2[0].xyz;
        r=pivotMoment[0];votes=turnRhs[0];
        float lambda=.00015+.0006*(A.x+A.z+C.x+C.z);
        float3 D=pivotInverse(A+float3(lambda,0,lambda));
        float2 tx=pivotMul(D,J.xy),ty=pivotMul(D,J.zw);
        float3 H=C-float3(dot(tx,J.xy),dot(tx,J.zw),dot(ty,J.zw));
        float2 rhs=r.zw-float2(dot(tx,r.xy),dot(ty,r.xy));
        float2 move=pivotMul(pivotInverse(H+float3(lambda,0,lambda)),rhs);
        float2 dt=pivotMul(D,r.xy-move.x*J.xy-move.y*J.zw);
        dt=clamp(dt,-1.5,1.5)*.95;
        move=clamp(move,-1.5,1.5)*.95;
        S+=d*dt.x+n*dt.y;
        b=max(0.,b+move.x);
        twist+=move.y/R;
        photoScore=max(photoScore,votes.w/max(votes.y,51.2));
        GroupMemoryBarrierWithGroupSync();
    }
    float valid=smoothstep(.29,.67,photoScore);
    float amount=refine ? valid : valid*(1.-smoothstep(.3,.5,confidence.y));
    S=lerp(S0,S,amount);
    b=lerp(b0,b,amount);
    twist=lerp(tw0,twist,amount);
    if (!refine) confidence.y=max(confidence.y,.56*valid);
    return valid;
}

// A local motion error in a thin repeating texture can mimic parallax.
// Project at the actual 4x4 cell centers and compare the 16 directions
// within each region before combining 64 regions across the frame.
// The averaging is deliberate. Unrelated errors tend to cancel, while
// neighboring vectors from a second moving layer reinforce each other.
void measureParallax(uint2 id,uint lane) {
    GroupMemoryBarrierWithGroupSync();
    float4 a=chosenCamera[0],b=chosenCamera[1],c=chosenCamera[2],winner=chosenCamera[3];
    float2 grid;
    showB.GetDimensions(grid.x,grid.y);
    float2 slope=float2(c.x*3.354102,b.z*3)*winner.z*(.5/grid.x);
    float3 total=0;
    [branch] if (winner.z>=.66) {
        [loop] for (int j=0;j<16;j++) {
            float2 ix=floor(grid*cameraSite(id,j)/32.);
            float4 tap=showB[int2(ix)];
            float2 p=(ix+.5)*2./grid-1.;
            float3 u=basis2(p);
            float2 model=a.xy+1.732051*(p.x*a.zw+p.y*b.xy)+u.x*b.zw+u.y*c.xy+u.z*c.zw;
            float2 delta=tap.xy-model/max(.75,1.-dot(slope,p));
            float r2=dot(delta,delta);
            float weight=smoothstep(.000015,.00014,tap.w);
            float2 vote=delta*(weight*rsqrt(.04+r2)/(1.+.5*r2));
            total+=float3(vote,weight);
        }
    }
    float2 avg=total.xy/16.;
    support[lane]=float2(dot(avg,avg),total.z/16.);
    GroupMemoryBarrierWithGroupSync();
    [unroll] for (uint j=32;j>0;j>>=1) {
        if (lane<j) support[lane]+=support[lane+j];
        GroupMemoryBarrierWithGroupSync();
    }
    if (!lane) {
        // x is no longer needed for the internal comparison of camera
        // hypotheses. In this mode only, export the parallax score here.
        winner.x=support[0].x/max(4.,support[0].y);
        historyField[uint2(0,0)]=a;
        historyField[uint2(1,0)]=b;
        historyField[uint2(2,0)]=c;
        historyField[uint2(3,0)]=winner;
    }
}
