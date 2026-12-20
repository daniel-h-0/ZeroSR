// Standalone host check for the lab adapter. No renderer or device needed.
#include "neuron_pair.h"
#include "bench/resident/adaptive/check_meter.h"
#include <cassert>
#include <cmath>
#include <cstring>
#include <memory>
#include <vector>

namespace {
using namespace neuron_pair;

uint8_t value(int x,int y,unsigned seed) {
    uint32_t v=uint32_t((x+24)/6)*0xe221e71bu+uint32_t(y/6)*0x369dea0fu+seed;
    v^=v>>16;
    v*=0x7feb352du;
    v^=v>>15;
    return uint8_t(v>>24);
}

// A 290-pixel turn on a narrow lens. Render both endpoint views
// of a textured plane halfway through the turn.
uint8_t shade(int x,int y,double direction) {
    double focal=640*std::sqrt(290./45.);
    double angle=.5*std::atan(290./focal)*direction;
    double u=x+.5-W*.5, v=y+.5-H*.5;
    double inv=1/(std::cos(angle)-u*std::sin(angle)/focal);
    double a=(u*std::cos(angle)+focal*std::sin(angle))*inv, b=v*inv;
    // Vary frequencies in both directions to avoid repeated matches.
    return uint8_t(120+24*std::sin(.027*a+.031*b)+15*std::cos(.023*a-.042*b)
                      +22*std::sin(.081*a-.036*b)+17*std::cos(.057*a+.096*b)
                      +18*std::sin(.13*a+.073*b)+14*std::cos(.11*a-.149*b));
}

constexpr float meter_angle=.067f, meter_focal=.21f*W;

// The screen-fixed meter can affect the camera fit. Verify the exported
// B-to-A mapping of the underlying plane, including its curvature, without
// requiring that the estimator use any particular internal fit.
void check_diagonal(const mp::Record& record) {
    assert(record.flags & mp::camera);
    double c=std::cos(-2.*meter_angle),s=std::sin(-2.*meter_angle),f=meter_focal;
    int count=0;
    for (int y=1; y<ny-1; ++y) for (int x=1; x<nx-1; ++x) {
        double u=x*32+16-W*.5,v=y*32+16-H*.5;
        double m=.8*u+.6*v,n=.8*v-.6*u;
        double inv=1./(c-m/f*s),p=(m*c+f*s)*inv,q=n*inv;
        double ax=.8*p-.6*q,ay=.6*p+.8*q;
        if (std::abs(ax)>=W*.5 || std::abs(ay)>=H*.5) continue;
        const auto& t=record.grid[y][x];
        assert(std::hypot(t.camera_x/16.-(ax-u),t.camera_y/16.-(ay-v))<.5);
        ++count;
    }
    assert(count==694);
}

void same_as_full_render(int mode) {
    std::vector<uint8_t> a(bytes),b(bytes),out(3*bytes);
    auto plans=std::make_unique<Plans>();
    auto fast=std::make_unique<State>(),full=std::make_unique<State>();
    auto levels=std::make_unique<Eighth[]>(4);
    for (int scenario=0; scenario<(mode>=59 ? 5 : 4); ++scenario) {
        for (int y=0; y<H; ++y) for (int x=0; x<W; ++x) {
            // More than two velocities exercise the general refinement path.
            int dx=scenario==1 ? (y/80)%4*5-9 : 0;
            int index=4*(y*W+x);
            if (scenario==3) {
                auto va=shade(x,y,-1.),vb=shade(x,y,1.);
                for (int c=0; c<3; ++c) {a[index+c]=va;b[index+c]=vb;}
                a[index+3]=b[index+3]=255;
                continue;
            }
            for (int c=0; c<3; ++c) {
                a[index+c]=value(x,y,0);
                b[index+c]=value(x+dx,y,scenario==2 ? 0x48129ffu : 0u);
            }
            a[index+3]=b[index+3]=255;
        }
        if (scenario==4) {
            // Modes 60 through 68 can use the plan for a fixed graphic. Test
            // the very same case on the plan-free endpoint path.
            fixture::diagonal(a,meter_angle,meter_focal);
            fixture::diagonal(b,-meter_angle,meter_focal);
            fixture::meter(a);
            fixture::meter(b);
        }
        // No output storage or rendering plans in the estimate-only path.
        Job first{fast.get(),a.data(),b.data(),nullptr,0,mode,2,false};
        Job second{full.get(),a.data(),b.data(),out.data(),0,mode,2,false};
        Work left{first,levels.get(),3},right{second,levels.get()+2,3,false,plans.get()};
        estimate(left);
        right.run();
        auto v=describe(left,1,12,34),w=describe(right,1,12,34);
        assert(std::memcmp(&v,&w,sizeof v)==0);
        assert(!left.plans && !first.dest);
        if (!scenario) assert(!v.flags);
        if (scenario==1) assert((v.flags&mp::local) && left.needs_plans());
        if (scenario==2) assert(v.flags==mp::reset);
        if (scenario==3 && mode>=58) assert(v.flags & mp::camera);
        if (scenario==4 && mode>=60) {
            check_diagonal(v);
            assert(left.camera.paired==right.camera.paired);
            if (mode<=64) assert(left.camera.paired);
            assert(!left.overlay && right.overlay);
        }
    }
}
#if __has_include("bench/resident/adaptive/acceleration.h")
// The timed producer can bend intermediate trajectories. A consumer at
// the new real frame must still be able to use the untimed endpoint record.
void timed_sequence() {
    constexpr float focal=760;
    std::vector<uint8_t> a(bytes),b(bytes),out(3*bytes),linear(3*bytes);
    auto plans=std::make_unique<Plans>();
    auto fast=std::make_unique<State>(),full=std::make_unique<State>();
    auto levels=std::make_unique<Eighth[]>(4);
    CameraSequence seq;
    float angle=-160.f/focal;
    fixture::diagonal(a,angle,focal);
    int slot=0,curves=0;
    for (int step : {40,47,56,66,77,89}) {
        angle+=step/focal;
        fixture::diagonal(b,angle,focal);
        // The adapter always rebuilds both inputs. The full render reuses
        // the previous real frame and advances its own source ring.
        Job first{fast.get(),a.data(),b.data(),nullptr,0,69,2,false};
        Job second{full.get(),a.data(),b.data(),out.data(),slot,69,2,false};
        Work left{first,levels.get(),3},right{second,levels.get()+2,3,false,plans.get()};
        estimate(left);
        right.run(&seq,16000000+slot*200000);
        auto prev=mp::checksum(a.data()),now=mp::checksum(b.data());
        auto v=describe(left,slot+1,prev,now),w=describe(right,slot+1,prev,now);
        assert(v.flags & mp::camera);
        assert(std::memcmp(&v,&w,sizeof v)==0);
        if (right.acceleration.active) {
            right.acceleration.active=false;
            second.dest=linear.data();
            for (int j=0; j<draw_tasks; ++j) right.render(j);
            if (linear!=out) ++curves;
        }
        a.swap(b);
        ++slot;
    }
    assert(curves>0);
}
#endif

// An isolated roll has no translation at the center. Verify the *exported*
// inverse at the edges in both directions, independent of producer internals.
void roll_sequence(int mode) {
    auto state=std::make_unique<State>();
    auto levels=std::make_unique<Eighth[]>(2);
    std::vector<uint8_t> a(bytes),b(bytes);
    constexpr double angle=.12;
    for (int frame=0;frame<2;++frame) {
        double c=std::cos(frame*angle),s=std::sin(frame*angle);
        for (int y=0;y<H;++y) for (int x=0;x<W;++x) {
            double u=x+.5-W*.5,v=y+.5-H*.5;
            double p=c*u+s*v,q=c*v-s*u;
            auto d=&(frame ? b : a)[4*(y*W+x)];
            double intensity=124+29*std::sin(.021*p+.013*q)+23*std::cos(.033*p-.047*q)
                                +23*std::sin(.086*p-.061*q)+17*std::cos(.109*q+.076*p)
                                +19*(std::sin(.043*p+.05*q)>0 ? 1 : -1);
            d[0]=d[1]=d[2]=uint8_t(intensity+.5);
            d[3]=255;
        }
    }
    for (int direction : {1,-1}) {
        Job job{state.get(),a.data(),b.data(),nullptr,0,mode,2,false};
        Work work{job,levels.get(),3};
        estimate(work);
        auto v=describe(work,1,mp::checksum(a.data()),mp::checksum(b.data()));
        assert(v.flags & mp::camera);
        double c=std::cos(angle),s=direction*std::sin(angle);
        for (int y=1;y<ny-1;++y) for (int x=1;x<nx-1;++x) {
            double u=x*32+16-W*.5,q=y*32+16-H*.5;
            double dx=(c-1)*u+s*q,dy=(c-1)*q-s*u;
            if (std::abs(u+dx)>=W*.5 || std::abs(q+dy)>=H*.5) continue;
            const auto& m=v.grid[y][x];
            assert(std::hypot(m.camera_x/16.-dx,m.camera_y/16.-dy)<.75);
        }
        a.swap(b);
    }
}

// Reuse one endpoint state as the scroll speed and direction change.
// Every vector maps the newest frame back to the previous one, in
// sixteenths of an input pixel. No output phase is provided.
void scroll_sequence(int mode) {
    auto state=std::make_unique<State>();
    auto levels=std::make_unique<Eighth[]>(2);
    std::vector<uint8_t> a(bytes),b(bytes);
    auto fill=[](std::vector<uint8_t>& dst,int offset) {
        for (int y=0; y<H; ++y) for (int x=0; x<W; ++x) {
            auto p=&dst[4*(W*y+x)];
            for (int k=0; k<3; ++k) p[k]=value(x+96-offset,y,137*(k+1));
            p[3]=255;
        }
    };
    int offset=0;
    unsigned frame=0;
    fill(a,offset);
    auto previous=mp::checksum(a.data());
    for (int delta : {23,8,0,-8,-23}) {
        offset+=delta;
        fill(b,offset);
        Job job{state.get(),a.data(),b.data(),nullptr,0,mode,2,false};
        Work work{job,levels.get(),3};
        estimate(work);
        auto current=mp::checksum(b.data());
        auto v=describe(work,++frame,previous,current);
        assert(v.matches(frame,previous,current));
        assert(v.flags==(delta ? mp::local : 0u));
        for (const auto& row:v.grid) for (const auto& sample:row) {
            assert(sample.dx==-16*delta && !sample.dy);
            assert(!sample.camera_x && !sample.camera_y);
        }
        a.swap(b);
        previous=current;
    }
}
} // namespace

int main() {
#if __has_include("bench/resident/adaptive/acceleration.h")
    timed_sequence();
#endif
    for (int mode : {56,57,58,59,60,61,62,63,64,65,66,67,68,69,70,71}) if (mode<=latest_mode) same_as_full_render(mode);
    for (int mode : {61,62,63,64,65,66,67,68,69,70,71}) if (mode<=latest_mode) scroll_sequence(mode);
    for (int mode : {62,63,64,65,66,67,68,69,70,71}) if (mode<=latest_mode) roll_sequence(mode);
    using namespace neuron_pair;
    auto state=std::make_unique<State>();
    auto levels=std::make_unique<Eighth[]>(2);
    Job j{state.get(),nullptr,nullptr,nullptr,0,52,2,false};
    Work w{j,levels.get(),3};
    j.s->fine[ny-1][nx-1]={17,-9,0};
    w.camera.valid=w.camera.guide=true;
    w.camera.model.p[0]=3.25f;
    w.camera.model.p[1]=-2.5f;
    auto p=describe(w,1,12,34);
    assert(p.flags==(mp::local|mp::camera) && p.matches(1,12,34));
    assert(!p.matches(0,12,34) && !p.matches(2,12,34) && !p.matches(1,34,12));
    auto s=p.grid[ny-1][nx-1];
    assert(s.dx==-272 && s.dy==144 && s.camera_x==-52 && s.camera_y==40);
    p.flags|=mp::reset;
    assert(!p.matches(1,12,34));
    p.flags=8;
    assert(!p.matches(1,12,34));
    p.flags=0;
    p.h=540;
    assert(!p.matches(1,12,34));
    w.camera.guide=false;
    assert(describe(w,1,12,34).flags==mp::local);
    w.camera.guide=true;
    w.projected=true;
    // A large curved turn must be inverted at the endpoint, not just negated.
    w.camera.model.p[0]=60;
    w.camera.model.p[1]=0;
    w.camera.model.p[4]=90;
    p=describe(w,1,12,34);
    assert(p.flags==mp::camera && p.grid[ny-1][nx-1].dx==0);
    assert(p.grid[0][0].camera_x < p.grid[0][nx-1].camera_x);
    // In mode 58 the steep-axis solver can supply a pitch model.
    // Verify inverse vertical motion without calling the projection helper.
    // Include the last partial row whose center is below the visible raster.
    j.mode=58;
    for (int sign : {-1,1}) {
        auto& m=w.camera.model;
        m={};
        m.shape=View::Model::Pitch;
        m.p[1]=sign*28.f;
        m.p[5]=sign*155.f;
        auto q=describe(w,3,56,78);
        assert(q.flags==mp::camera && q.matches(3,56,78));
        for(int row=0;row<ny;++row) {
            double y=(row*32+16-H*.5)/(W*.5);
            double dy=-(m.p[1]+y*y*m.p[5])/(1+y*m.p[5]/(W*.5));
            for(int col=0;col<nx;++col) {
                const auto& cell=q.grid[row][col];
                assert(std::abs(cell.camera_y-16*dy)<.501);
                assert(cell.camera_x==-q.grid[row][nx-1-col].camera_x);
                assert(!cell.dx && !cell.dy);
            }
        }
    }
    w.projected=false;
    w.camera={};
    // In mode 55 a translation can guide refinement while the local
    // vectors still carry a different motion on the foreground layer.
    w.camera.valid=w.camera.guide=w.camera.translation=true;
    w.camera.model.p[0]=-11;
    w.camera.model.p[1]=3;
    p=describe(w,2,34,56);
    assert(p.flags==(mp::local|mp::camera) && p.matches(2,34,56));
    for (const auto &row:p.grid) for (const auto &cell:row)
        assert(cell.camera_x==176 && cell.camera_y==-48);
    assert(p.grid[ny-1][nx-1].dx==-272 && p.grid[ny-1][nx-1].dy==144);
    w.camera.guide=false;
    p=describe(w,2,34,56);
    assert(p.flags==mp::local && p.grid[0][0].camera_x==0 && p.grid[0][0].camera_y==0);
    w.camera={};
    w.scroll.active=true;
    p=describe(w,1,12,34);
    assert(p.flags==mp::local && p.grid[ny-1][nx-1].dx==-272);
    j.cut=true;
    p=describe(w,1,12,34);
    assert(p.flags==mp::reset && p.matches(1,12,34) && !p.grid[0][0].camera_x);
    std::vector<unsigned char> pixels(bytes);
    auto id=mp::checksum(pixels.data());
    pixels.back()=1;
    assert(id!=mp::checksum(pixels.data()));
}
