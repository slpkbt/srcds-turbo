#include "prediction.hpp"
#include "partition.hpp"
#include <vector>
#include <cstdio>
using namespace physics_step;
struct Metrics {
    int all=0,exact=0,milli=0,diverged=0;
    double peak=0,sq=0;
    std::vector<double> errors;
    void add(V3 guess,const StateData& expected){
        double d=0;
        for(int k=0;k<3;++k){
            double dx=guess[k]-double(expected.state.x[k]);d+=dx*dx;
        }
        sq+=d;d=std::sqrt(d);
        ++all;exact+=d==0;milli+=d<=.001;diverged+=d>1;
        peak=std::max(peak,d);errors.push_back(d);
    }
    void print(const char* group){
        if(!all)return;
        std::sort(errors.begin(),errors.end());
        printf("%s n=%d exact=%d milli=%d gt1=%d p50=%.8g p99=%.7g max=%.7g sq=%.1f\n",group,
         all,exact,milli,diverged,errors[all/2],errors[all*99/100],peak,sq);
    }
};
int main(int argc,char** argv){
    if(argc<2)return 1;
    Metrics score[6];
    for(int file=1;file<argc;++file){
        const auto tape=load(argv[file]);
        for(int t=1;t<samples;++t){
            const auto& previous=tape->history[t-1];const auto& now=tape->history[t];
            for(int i=0;i<previous.n;++i){
                auto& b=previous.data[i];
                if(b.state.fixture<0)continue;
                auto* other=lookup(now,b.state.fixture);
                if(!other||other->state.serial!=b.state.serial)throw std::runtime_error("identity");
                const bool requested=(now.step+b.state.fixture+1)%41==0;
                const VelocityTarget input{requested,{0,0,135}};
                const auto guess=predict(b,previous.dt,previous.density,input,Variant::normalized);
                score[0].add(guess,*other);
                if(b.mass!=other->mass)score[1].add(guess,*other);
                else if(b.mass==1)score[2].add(guess,*other);
                else if(b.mass==30){
                    if(b.points||other->points)score[3].add(guess,*other);
                    else score[4].add(guess,*other);
                }else score[5].add(guess,*other);
            }
        }
    }
    int j=0;
    for(auto key:{"all","mass_change","one_kg","thirty_kg_touching","thirty_kg_clear","other"})score[j++].print(key);
}
