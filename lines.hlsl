// Extra inputs and limits for the rotating camera path. Tap positions are in
// low-resolution pixel units. No reference image is bound at inference.
#include "line_weights.hlsl"

// Two concentric windows. The first two frames are always present here.
// The other two contribute only while every link in their history is valid.
void addEvidence(float4 y,float2 p,float ready,float scale,float previous,
                 inout float4 outerBand,inout float4 innerBand,inout float moment) {
    float2 remain=1-2*p;
    float4 r2=dot(p,p)+float4(0,remain,remain.x+remain.y);
    float4 a=saturate(1.-(1.85-.38*scale)*r2);
    float4 b=saturate(1.-(4.-.91*scale)*r2);
    a=a*a*ready;
    b=b*b*ready;
    float count=dot(a,1.);
    outerBand+=float4(count,dot(a,y),dot(a,y*y),dot(a,r2));
    innerBand+=float4(dot(b,1.),dot(b,y),dot(b,abs(y)),previous*count);
    moment+=dot(a,y*r2);
}

void evidenceBands(float4 a,float4 b,float4 c,float4 d,float4 ab,float4 cd,
                  float2 available,float scale,out float4 zone,out float4 more) {
    float4 wide=0,nearby=0;
    float r=0;
    addEvidence(a,ab.xy,1,scale,0,wide,nearby,r);
    addEvidence(b,ab.zw,1,scale,1,wide,nearby,r);
    addEvidence(c,cd.xy,available.x,scale,1,wide,nearby,r);
    addEvidence(d,cd.zw,available.y,scale,1,wide,nearby,r);
    float inv=rcp(max(.002,wide.x));
    float inNear=rcp(max(.17,nearby.x));
    float mean=wide.y*inv;
    zone=float4(mean,max(0.,wide.z*inv-mean*mean),nearby.y*inNear,saturate(.95*nearby.x));
    more=float4(nearby.w*inv,saturate(wide.x*.42),4*inv*(r-mean*wide.w),nearby.z*inNear);
}

// Fit a narrow stroke to the minority of the original sample colors.
// Locations relative to the requested site are already phase-aligned.
struct LineMoments {
    float4 pos;
    float4 offset;
    float4 contrast;
};
void collectLine(float4 delta,float2 f,float sign_,float mid,float inverse,inout LineMoments m) {
    float4 score=saturate(.5+(delta-mid)*(sign_*inverse));
    float4 ink=smoothstep(.29,.71,score);
    float4 a=float4(-f.x,1-f.x,-f.x,1-f.x);
    float4 b=float4(-f.y,-f.y,1-f.y,1-f.y);
    float4 z=a*a+b*b;
    float4 w=saturate(1.-1.36*z);
    w*=w;
    float4 paper=1-ink;
    float support=dot(ink,1.);
    m.pos+=float4(support,dot(ink,a),dot(ink,b),min(1.,support));
    m.offset+=float4(dot(ink,a*a),dot(ink,a*b),dot(ink,b*b),dot(ink,delta));
    m.contrast+=float4(dot(paper,delta),dot(abs(score-ink),1.),dot(w,ink),dot(w,paper));
}

void lineExtrema(float4 delta,float2 f,float sign_,float mid,float inverse,float2 n,float d,
               inout float inner,inout float outer,inout float backward,inout float forward) {
    float4 val=saturate(.5+(delta-mid)*(sign_*inverse));
    float4 ink=smoothstep(.29,.71,val);
    float4 a=float4(-f.x,1-f.x,-f.x,1-f.x);
    float4 b=float4(-f.y,-f.y,1-f.y,1-f.y);
    float4 u=abs(n.x*a+n.y*b-d);
    float4 along=-n.y*a+n.x*b;
    float4 pen=max(0.,u-1.35*(1.-ink));
    float4 page=u+1.35*ink;
    float4 u1=along*ink;
    inner=max(inner,max(max(pen.x,pen.y),max(pen.z,pen.w)));
    outer=min(outer,min(min(page.x,page.y),min(page.z,page.w)));
    backward=min(backward,min(min(u1.x,u1.y),min(u1.z,u1.w)));
    forward=max(forward,max(max(u1.x,u1.y),max(u1.z,u1.w)));
}

void lineBasis(float4 t0,float4 t1,float4 t2,float4 t3,float4 ab,float4 cd,float present,
               float scale,out float4 m0,out float4 m1,out float4 m2,out float4 m3) {
    float4 low=min(min(t0,t1),min(t2,t3));
    float4 top=max(max(t0,t1),max(t2,t3));
    float lo=min(min(low.x,low.y),min(low.z,low.w));
    float hi=max(max(top.x,top.y),max(top.z,top.w));
    float mid=.5*(hi+lo);
    float sign_=dot(t0+t1+t2+t3,1.)>16*mid ? -1. : 1.;
    float inv=rcp(max(.002,hi-lo));
    // As the two half-patches become equally likely, suppress any
    // channel that depends on which cluster we chose as the stroke.
    present*=smoothstep(.002,.42,abs(dot(t0+t1+t2+t3,1.)-16*mid)*inv);
    LineMoments m=(LineMoments)0;
    collectLine(t0,ab.xy,sign_,mid,inv,m);
    collectLine(t1,ab.zw,sign_,mid,inv,m);
    collectLine(t2,cd.xy,sign_,mid,inv,m);
    collectLine(t3,cd.zw,sign_,mid,inv,m);
    float count=max(.01,m.pos.x);
    float2 center=m.pos.yz/count;
    // The smaller eigenvalue measures thickness perpendicular to the stroke.
    float3 moments=m.offset.xyz/count-center.xxy*center.xyy;
    float2 qd=float2(moments.x-moments.z,2*moments.y);
    float g=length(qd);
    float bottom=max(0.,.5*(moments.x+moments.z-g));
    float2 n=moments.x>moments.z ? float2(-moments.y,moments.x-bottom) : float2(moments.z-bottom,-moments.y);
    n*=rsqrt(max(.000001,dot(n,n)));
    float d=dot(n,center);
    float inner=0,outer=1.5,backward=0,forward=0;
    lineExtrema(t0,ab.xy,sign_,mid,inv,n,d,inner,outer,backward,forward);
    lineExtrema(t1,ab.zw,sign_,mid,inv,n,d,inner,outer,backward,forward);
    lineExtrema(t2,cd.xy,sign_,mid,inv,n,d,inner,outer,backward,forward);
    lineExtrema(t3,cd.zw,sign_,mid,inv,n,d,inner,outer,backward,forward);
    float both=smoothstep(.01,.36,min(-backward,forward));
    float repeat=smoothstep(1.3,3.4,m.pos.w);
    float separation=1.-smoothstep(.52,2.15,m.contrast.y);
    float coherence=smoothstep(.12,.36,g)*(1.-smoothstep(.016,.081,bottom));
    float active=separation*coherence*repeat*both*smoothstep(-.33,.12,outer-inner);
    float paper=m.contrast.x/max(.01,16-count);
    float ink=m.offset.w/count;
    // Bound the width by the innermost background samples and the
    // outermost stroke samples, with a soft lower estimate from occupancy.
    float width1=.5*(inner+outer);
    float width2=max(abs(n.x),abs(n.y))*count/16.;
    float width=lerp(width1,max(width1,width2),.68);
    float coverage=saturate(.5+(width-abs(d))/(.5+scale/6.));
    float target=lerp(paper,ink,coverage);
    float votes=max(.01,m.contrast.z+m.contrast.w);
    float nearest=m.contrast.z/votes;
    float hint=lerp(paper,ink,smoothstep(.26,.74,nearest));
    m0=float4(target*active,active,coverage,saturate(count/9.))*present;
    m1=float4(ink,paper,nearest,saturate(m.contrast.y*.45))*present;
    m2=float4(inner,outer,abs(d),hint)*present;
    m3=float4(saturate(2.*bottom),saturate(g),both,saturate(votes*.5))*present;
}

// Project the 88 features to color history, detail, linear mixing and an
// independent luma update. Keep the fitted line for a bounded correction.
float4 turnWeights(PhasePatch q, HistorySample s, float4 fixedStats, float4 camera,
                   float u, float4 t0, float4 t1, float4 t2, float4 t3,
                   float4 pos, float4 z, float4 info, float4 errors,
                   float4 control, out float4 guide) {
    float3 delta=s.prior.rgb-s.base;
    float mean=dot(delta,K709);
    float3 cast=abs(delta-mean);
    float4 oldInfo=float4(clamp(mean/u,-3.,3.),saturate(6*max(cast.r,max(cast.g,cast.b))),q.scale/u,saturate(2*fixedStats.y));
    float4 fInfo=float4(fixedStats.z,saturate(4*fixedStats.w),camera.zy);
    float4 zone,more;
    evidenceBands(t0,t1,t2,t3,pos,float4(q.j.xy,q.l.xy),float2(q.j.w,q.l.w),info.w,zone,more);
    float4 m0,m1,m2,m3;
    lineBasis(t0,t1,t2,t3,pos,float4(q.j.xy,q.l.xy),q.l.w,info.w,m0,m1,m2,m3);
    float thin=1.-smoothstep(4.1,6.5,9*m0.w);
    float narrow=1.-smoothstep(.16,.39,.5*(m2.x+m2.y));
    guide=float4(m0.x*u,m0.y,sign(m1.x-m1.y),min(thin,narrow)*smoothstep(.03,.225,.53-m2.z));

    float4 w = lineWeights(t0,t1,t2,t3,q.c*(q.scale/u),q.d*(q.scale/u),
        pos,float4(q.j.xy,q.l.xy),z,info,errors,control,q.g,float4(q.f.w,q.h.z,q.j.w,q.l.w),oldInfo,fInfo,zone,more,m0,m1,m2,m3);
    w.y *= (u/q.scale)*smoothstep(.3025,12.25,65025*(u*u-.0009));
    w.z += .7;
    w.w += .05;
    return w;
}

// Clamp the predicted luma against observed input taps. A coherent line
// can support a small extra change when it fell between current samples.
// The guidance vanishes on tied clusters or incomplete history.
float limitLine(PhasePatch q, HistorySample s, float4 guide, float gate, float trust,
                inout float3 rgb, inout float alpha) {
    float4 low=min(min(q.ra,q.rb),min(q.ri,q.rk));
    float4 high=max(max(q.ra,q.rb),max(q.ri,q.rk));
    float lower=min(min(low.x,low.y),min(low.z,low.w));
    float upper=max(max(high.x,high.y),max(high.z,high.w));
    float dy=dot(rgb-s.base,K709);
    float certainty=gate*trust*smoothstep(.10,.66,s.motion)*smoothstep(.06,.25,upper-lower);
    float delta=guide.x-dy*guide.y;
    float gap=delta*guide.z;
    float inv=rcp(max(.001,upper-lower));
    float missed=smoothstep(.05,.49,gap*inv);
    float thin=guide.w;
    float target=dy+delta*thin*(gap>0 ? (saturate(.25+1.5*missed)) : (.28));
    float4 first=q.ra;
    float extent=max(max(first.x,first.y),max(first.z,first.w))-min(min(first.x,first.y),min(first.z,first.w));
    float already=smoothstep(.42,.90,extent*inv);
    // q.h.w is zero at 2x and one third at 1.5x. The latter path can
    // retain too much contrast when the current frame already sees the line.
    float fresh=certainty*saturate(3.*q.h.w);
    float extra=1.-smoothstep(.21,.69,extent*inv);
    target+=extra*dy*(.37*guide.y-.06);
    rgb+=certainty*(clamp(target,lower-.008,upper+.008)-dy);
    alpha*=1.-fresh*already;
    return certainty;
}

// Presentation only. This correction never becomes part of the next history.
float lineGap(float v[25],float y) {
    // Horizontal, vertical and both diagonals. Use only the taps
    // already in Contour. Test a candidate on both sides of the hole.
    float4 al=float4(v[11],v[7],v[6],v[8]);
    float4 bl=float4(v[13],v[17],v[18],v[16]);
    float4 ao=float4(v[10],v[2],v[0],v[4]);
    float4 bo=float4(v[14],v[22],v[24],v[20]);
    float4 aw=.5*float4(v[6]+v[16],v[6]+v[8],v[2]+v[10],v[2]+v[14]);
    float4 bw=.5*float4(v[8]+v[18],v[16]+v[18],v[14]+v[22],v[10]+v[22]);
    float4 left=lerp(al,ao,.32);
    float4 right=lerp(bl,bo,.32);
    float4 paper=.5*(al+bl).yxwz;
    float4 center=.5*(left+right);
    float4 dir=sign(center-.5*(paper+.5*(aw+bw)));
    float4 alongside=min((left-aw)*dir,(right-bw)*dir);
    float4 across=min((center-al.yxwz)*dir,(center-bl.yxwz)*dir);
    float4 farSupport=min((ao-paper)*dir,(bo-paper)*dir);
    float4 relevance=min(min(across,alongside),.065+.75*farSupport);
    float4 confidence=smoothstep(.017,.094,relevance);
    float4 gap=(center-y)*dir;
    float4 width=max(0.,relevance);
    float4 stepInk=confidence*clamp(gap,-.35*width,.7*width);
    float4 corr=dir*stepInk;
    float possible=max(max(corr.x,corr.y),max(corr.z,corr.w));
    float penalty=min(min(corr.x,corr.y),min(corr.z,corr.w));
    return possible+penalty;
}
