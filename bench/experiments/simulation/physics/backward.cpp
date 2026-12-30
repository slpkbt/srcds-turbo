#include "partition.hpp"
#include <cstdio>
#include <cmath>
using namespace recorded;
Box expanded(const StateData& body,float dt,float pad,int direction,bool angular){
    auto& b=body.state;
    Box box=b.box;
    float rs=0,ws=0;
    for(int k=0;k<3;++k){
        const float com=b.x[k]+body.offset[k];
        const float r=std::max(std::abs(b.box.lo[k]-com),std::abs(b.box.hi[k]-com));
        rs+=r*r;ws+=body.omega[k]*body.omega[k];
    }
    if(angular)pad+=std::sqrt(rs)*std::min(2.f,std::sqrt(ws)*.01745329252f*dt);
    for(int k=0;k<3;++k){
        const float fw=direction&1?(b.v[k]+b.a[k]*dt)*dt:0.f;
        const float previous=direction&2?-body.implicit[k]*dt:0.f;
        box.lo[k]+=std::min({0.f,fw,previous})-pad;
        box.hi[k]+=std::max({0.f,fw,previous})+pad;
    }
    return box;
}
int main(int argc,char** argv){
    if(argc<2)return 1;
    std::vector<std::unique_ptr<Recording>> history;
    for(int i=1;i<argc;++i)history.push_back(load(argv[i]));
    for(int direction=1;direction<=3;++direction)for(int angular=0;angular<2;++angular)for(int margin:{0,1,2,3,4,5,6,8,10,12}){
        int n=0,lost=0,candidates=0,futures=0,miss=0,ahead=0;
        for(auto& r:history)for(int t=0;t<samples;++t) {
            auto& s=r->history[t];
            Box boxes[capacity];
            for(int i=0;i<s.n;++i)boxes[i]=expanded(s.data[i],s.dt,margin,direction,angular!=0);
            Graph grid;
            sweep(boxes,s.n,grid);
            candidates+=grid.count(s.n);
            int next[maxFixtures];
            std::fill(next,next+maxFixtures,-1);
            if(t+1<samples){
                auto& q=r->history[t+1];
                for(int j=0;j<q.n;++j)if(q.data[j].state.fixture>=0)next[q.data[j].state.fixture]=j;
            }
            for(int i=0;i<s.n;++i)for(int j=i+1;j<s.n;++j){
                if(s.touch(i,j)){++n;lost+=!grid.has(i,j);}
                if(t+1>=samples)continue;
                const auto& a=s.data[i].state;const auto& b=s.data[j].state;
                if(a.fixture<0||b.fixture<0)continue;
                auto& q=r->history[t+1];
                auto l=next[a.fixture],k=next[b.fixture];
                if(l<0||k<0||q.data[l].state.serial!=a.serial||q.data[k].state.serial!=b.serial)
                    throw std::runtime_error("fixture lifecycle");
                if(q.touch(l,k)){++futures;miss+=!grid.has(i,j);}
                ahead+=grid.has(i,j);
            }
        }
        printf("dir=%d spin=%d pad=%d detected=%d lost=%d candidates=%d future=%d missed=%d fixtureCandidates=%d\n",
            direction,angular,margin,n,lost,candidates,futures,miss,ahead);
    }
}
