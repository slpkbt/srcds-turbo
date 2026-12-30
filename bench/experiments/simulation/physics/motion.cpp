#include "read.hpp"
#include "prediction.hpp"
#include <cstdio>
#include <vector>
#include <cmath>
using namespace physics_step;

struct Score {
    int exact=0,strict=0,close=0,rough=0;
    double sq=0;
    std::vector<double> errors;
    void add(V3 x,V3 y){
        double d2=0;
        for(int k=0;k<3;++k){auto a=double(x[k])-y[k];d2+=a*a;}
        if(!std::isfinite(d2))throw std::runtime_error("non-finite error");
        sq+=d2;
        const double d=std::sqrt(d2);
        exact+=d==0;strict+=d<=.001;close+=d<=.01;rough+=d<=.1;
        errors.push_back(d);
    }
    void report(const char* method,const char* region){
        if(errors.empty())return;
        std::sort(errors.begin(),errors.end());
        auto n=errors.size();
        printf("%-10s %-10s n %zu exact %d 1e-3 %d 1e-2 %d 1e-1 %d p50 %.7g p99 %.7g max %.7g rms %.7g\n",
                method,region,n,exact,strict,close,rough,errors[n/2],errors[n*99/100],errors.back(),std::sqrt(sq/n));
    }
};
int main(int argc,char** argv) {
    if(argc!=2)return 1;
    auto r=load(argv[1]);
    const char* methods[]={"original","driven","centre","damped","air","normalized","point"};
    const char* group[]={"all","clear","impulses","other"};
    for(int m=0;m<7;++m){
        Score errors[4];
        int noDamping=0,withDrag=0;
        for(int t=0;t<r->frames-1;++t){
            const auto& current=r->history[t];
            const auto& next=r->history[t+1];
            std::array<const StateData*,maxFixtures> matched{};
            for(int i=0;i<next.n;++i)if(next.data[i].state.fixture>=0)
                matched[next.data[i].state.fixture]=&next.data[i];
            for(int i=0;i<current.n;++i) {
                const auto& b=current.data[i];
                const int idx=b.state.fixture;
                if(idx<0)continue;
                const auto* dst=matched[idx];
                if(!dst||dst->state.serial!=b.state.serial)throw std::runtime_error("changed fixture");
                // Replay known, externally supplied fixture inputs. The interface
                // itself never sees the schedule, target tick, or expected answer.
                const bool requested=(current.step+1+idx+1)%41==0;
                VelocityTarget target{requested,{0,0,135}};
                V3 prediction=predict(b,current.dt,current.density,target,Variant(m));
                noDamping+=b.damping==0 && b.spinDamping==0;
                withDrag+=b.hasDrag;
                errors[0].add(prediction,dst->state.x);
                if(!b.points&&!dst->points)errors[1].add(prediction,dst->state.x);
                errors[requested?2:3].add(prediction,dst->state.x);
            }
        }
        if(m==0)printf("zero_damping %d drag_enabled %d\n",noDamping,withDrag);
        for(int j=0;j<4;++j)errors[j].report(methods[m],group[j]);
    }
}
