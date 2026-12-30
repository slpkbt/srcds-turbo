// Evaluate the numeric free-space model against public Move/FinishMove snapshots.
// JSON Lines on stdout, one object in argument order per input. No gameplay changes.
#include "movement.hpp"
#include <algorithm>
#include <array>
#include <charconv>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace {
using simmove::Input;
using simmove::Vec;
using simmove::Result;
using Count=std::uint64_t;
constexpr auto expectedHeader="tick id px py pz vx vy vz bx by bz forward side up pitch yaw roll maxSpeed clientMaxSpeed dt friction stopSpeed accelerate airAccelerate gravity surface gravityScale jumpPower grounded ducked jump oldJump unsupported mask oldMask groundId ox oy oz ex ey ez wx wy wz jx jy jz step groundAfter groundIdAfter outMask outOldMask outForward outSide outUp outMaxSpeed outClientMaxSpeed";
constexpr std::array names={"ox","oy","oz","ex","ey","ez","wx","wy","wz","jx","jy","jz","step","groundAfter","groundIdAfter","outMask","outOldMask","outForward","outSide","outUp","outMaxSpeed","outClientMaxSpeed"};
using Outputs=std::array<double,names.size()>;

void require(bool ok,const char* message) {
    if(!ok) throw std::runtime_error(message);
}
void requireFinite(float f) { require(std::isfinite(f),"non-finite value"); }
int readInt(std::istream& fields) {
    std::string s;
    require(bool(fields>>s),"missing integer");
    int n{};
    const auto res=std::from_chars(s.data(),s.data()+s.size(),n);
    require(res.ec==std::errc() && res.ptr==s.data()+s.size(),"invalid integer");
    return n;
}
float readFloat(std::istream& fields) {
    float f;
    require(bool(fields>>f),"missing or invalid float");
    requireFinite(f);
    return f;
}
bool readFlag(std::istream& fields) {
    const int f=readInt(fields);
    require(f==0 || f==1,"invalid boolean");
    return f==1;
}
Vec readVec(std::istream& fields) {
    return {readFloat(fields),readFloat(fields),readFloat(fields)};
}

struct Row {
    Input in{};
    int tick{},id{},mask{},previous{},groundId{};
    Outputs observed{};
};
Row readRow(const std::string& line) {
    std::istringstream f(line);
    Row r{};
    r.tick=readInt(f);
    r.id=readInt(f);
    require(r.tick>=1 && r.id>=1 && r.id<=128,"invalid tick or slot");
    auto& i=r.in;
    i.pos=readVec(f);
    i.vel=readVec(f);
    i.base=readVec(f);
    for(auto v:{&i.forward,&i.side,&i.up,&i.pitch,&i.yaw,&i.roll,&i.maxSpeed,
                &i.clientMaxSpeed,&i.dt,&i.friction,&i.stopSpeed,&i.accelerate,
                &i.airAccelerate,&i.gravity,&i.surface,&i.gravityScale,&i.jumpPower}) {
        *v=readFloat(f);
    }
    i.grounded=readFlag(f);
    i.ducked=readFlag(f);
    i.jump=readFlag(f);
    i.oldJump=readFlag(f);
    i.unsupported=readFlag(f);
    r.mask=readInt(f);
    r.previous=readInt(f);
    r.groundId=readInt(f);
    require(i.jump==bool(r.mask&2) && i.oldJump==bool(r.previous&2),"inconsistent jump flags");
    for(std::size_t k=0;k<names.size();++k) {
        if (k==13) r.observed[k]=readFlag(f);
        else if(k>=14 && k<=16) r.observed[k]=readInt(f);
        else r.observed[k]=readFloat(f);
    }
    std::string tail;
    require(!(f>>tail),"extra fields");
    return r;
}

// Recompute the command outputs independently, without consulting the answer.
Outputs freeOutputs(const Row& r,const Result& out) {
    const auto& i=r.in;
    const float cap=i.clientMaxSpeed>0 && i.clientMaxSpeed<i.maxSpeed ? i.clientMaxSpeed : i.maxSpeed;
    Vec axes{i.forward,i.side,i.up};
    const float q=axes.x*axes.x+axes.y*axes.y+axes.z*axes.z;
    if(q>cap*cap) {
        const float ratio=cap/std::sqrt(q);
        axes.x*=ratio; axes.y*=ratio; axes.z*=ratio;
    }
    if(i.ducked && i.grounded) {
        axes.x*=i.duckScale; axes.y*=i.duckScale; axes.z*=i.duckScale;
    }
    const bool onGround=i.grounded && !out.jumped;
    return {out.pos.x,out.pos.y,out.pos.z,out.vel.x,out.vel.y,out.vel.z,
            out.wish.x,out.wish.y,out.wish.z,0,0,out.jumpSpeed,out.stepHeight,
            onGround?1.0:0.0,double(onGround?r.groundId:-1),double(r.mask),double(r.mask),
            axes.x,axes.y,axes.z,cap,i.clientMaxSpeed};
}

struct Stats {
    Count total{},supported{},exact{},within{},pv{},motion{},ground{},commands{},wish{},changed{};
    std::array<Count,names.size()> equal{};
    Count firstTick{},firstId{};
    void add(const Row& r,const Result& out,const Outputs& predicted) {
        ++total;
        if (!out.supported) return;
        ++supported;
        bool same=true,close=true;
        for(std::size_t j=0;j<names.size();++j) {
            const bool isEqual=predicted[j]==r.observed[j];
            equal[j]+=isEqual;
            same&=isEqual;
            close&=std::abs(predicted[j]-r.observed[j])<=0.001;
        }
        auto equals=[&](int a,int b){return std::equal(predicted.begin()+a,predicted.begin()+b,r.observed.begin()+a);};
        pv+=equals(0,6);
        motion+=equals(0,13);
        wish+=equals(6,9);
        ground+=equals(13,15);
        commands+=equals(15,22);
        changed+=r.observed[15]!=r.mask || r.observed[16]!=r.previous ||
            r.observed[17]!=r.in.forward || r.observed[18]!=r.in.side || r.observed[19]!=r.in.up ||
            r.observed[20]!=r.in.maxSpeed || r.observed[21]!=r.in.clientMaxSpeed;
        exact+=same;
        within+=close;
        if(!same && !firstTick) { firstTick=r.tick; firstId=r.id; }
    }
    void print(std::ostream& o,bool detailed) const {
        o<<"{\"rows\":"<<total<<",\"supported\":"<<supported<<",\"exact\":"<<exact
         <<",\"within_0_001\":"<<within<<",\"position_velocity\":"<<pv
         <<",\"kinematics\":"<<motion<<",\"wish\":"<<wish<<",\"ground\":"<<ground
         <<",\"command\":"<<commands<<",\"command_state_changed\":"<<changed;
        if(firstTick) o<<",\"first_delta\":["<<firstTick<<','<<firstId<<']';
        if(detailed) {
            o<<",\"exact_fields\":{";
            for(std::size_t j=0;j<equal.size();++j) {
                if(j) o<<',';
                o<<'\"'<<names[j]<<"\":"<<equal[j];
            }
            o<<'}';
        }
        o<<'}';
    }
};

const char* group(const Row& r,const Result& out) {
    if(!out.supported) return "unsupported";
    if(out.jumped) return "jump";
    if(!r.in.grounded) return "air";
    if(r.groundId!=0 || r.in.base.x!=0 || r.in.base.y!=0 || r.in.base.z!=0) return "platform";
    if(r.in.ducked || r.in.vel.z!=0 || r.mask!=0 || r.previous!=0) return "ground_other";
    return "flat_candidate";
}

struct Summary {
    int frames=0;
    std::set<int> roster;
    Stats all{}, measuredOnly{};
    std::map<std::string,Stats> groups;
    Count exactFrames=0;
    explicit Summary(std::istream& f) {
        std::string line;
        require(bool(std::getline(f,line)),"missing header");
        if(!line.empty() && line.back()=='\r') line.pop_back();
        require(line==expectedHeader,"unexpected capture header");
        std::set<int> ids;
        bool entire=true;
        auto complete=[&]() {
            if(frames==1) roster=ids;
            require(ids==roster,"roster changed between frames");
            if(entire) ++exactFrames;
            entire=true;
            ids.clear();
        };
        while(std::getline(f,line)) {
            Row r=readRow(line);
            if(r.tick!=frames) {
                require(r.tick==frames+1,"non-contiguous ticks");
                if(frames>0) complete();
                ++frames;
            }
            require(ids.insert(r.id).second,"duplicate slot in one frame");
            const Result raw=simmove::predict(r.in);
            measuredOnly.add(r,raw,freeOutputs(r,raw));
            r.in.inferAirSurface=true;
            const Result out=simmove::predict(r.in);
            const auto predicted=freeOutputs(r,out);
            all.add(r,out,predicted);
            groups[group(r,out)].add(r,out,predicted);
            entire=entire && out.supported && predicted==r.observed;
        }
        require(f.eof() && frames>0,"incomplete capture");
        complete();
        require(all.total==roster.size()*frames,"incomplete frame coverage");
    }
    void print(std::ostream& o,int index) const {
        o<<"{\"capture\":"<<index<<",\"frames\":"<<frames<<",\"slots\":"<<roster.size()
         <<",\"all_exact_frames\":"<<exactFrames<<",\"public_surface\":";
        measuredOnly.print(o,false);
        o<<",\"inferred_surface\":";
        all.print(o,true);
        o<<",\"groups\":{";
        bool first=true;
        for(const auto& [key,s]:groups) {
            if(!first)o<<',';
            first=false;
            o<<'\"'<<key<<"\":";
            s.print(o,false);
        }
        o<<"}}\n";
    }
};
} // namespace

int main(int argc,char** argv) {
    if(argc<2) {std::cerr<<"Usage: compare_motion <capture.txt> [...]\n";return 2;}
    std::vector<Summary> summaries;
    for(int k=1;k<argc;++k) {
        try {
            std::ifstream f(argv[k]);
            require(bool(f),"cannot read input");
            summaries.emplace_back(f);
        } catch(const std::exception& e) {
            std::cerr<<"Capture "<<k<<": "<<e.what()<<'\n';
            return 1;
        }
    }
    for(std::size_t k=0;k<summaries.size();++k) summaries[k].print(std::cout,int(k+1));
}
