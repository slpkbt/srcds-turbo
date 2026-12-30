#include "trajectory.hpp"
#include "prediction.hpp"
#include <cstdio>
#include <ctime>
using namespace recorded;
namespace {
double micros(){
    timespec t{};
    if(clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t))throw std::runtime_error("CPU clock");
    return double(t.tv_sec)*1e6+double(t.tv_nsec)*.001;
}
struct Result {
    int hit=0,lost=0,total=0,next=0,missing=0,ahead=0,frames=0;
    double sweepCost=0,buildCost=0,bruteCost=0;
    void consume(const Slice& s,const Slice* subsequent,bool history){
        Box boxes[capacity];
        Graph fast,reference,grid;
        Grid cells;
        const double t0=micros();
        for(int i=0;i<s.n;++i)boxes[i]=history?
            expanded(s.data[i],s.dt,3.f,3,true):expanded(s.data[i],s.dt,12.f,1,false);
        const double t1=micros();
        if(s.step%2)sweep(boxes,s.n,fast);else exhaustive(boxes,s.n,reference);
        const double t2=micros();
        if(s.step%2)exhaustive(boxes,s.n,reference);else sweep(boxes,s.n,fast);
        const double t3=micros();
        buildCost+=t1-t0;
        sweepCost+=s.step%2?t2-t1:t3-t2;
        bruteCost+=s.step%2?t3-t2:t2-t1;
        cells.run(boxes,s.n,grid);
        if(reference.missing(fast,s.n)||fast.missing(reference,s.n)||
           grid.missing(fast,s.n)||fast.missing(grid,s.n))throw std::runtime_error("broadphase mismatch");
        ++frames;
        total+=fast.count(s.n);
        int dest[maxFixtures];
        std::fill(dest,dest+maxFixtures,-1);
        if(subsequent)for(int i=0;i<subsequent->n;++i){
            const int f=subsequent->data[i].state.fixture;
            if(f>=0)dest[f]=i;
        }
        for(int i=0;i<s.n;++i)for(int j=i+1;j<s.n;++j){
            const bool may=fast.has(i,j);
            if(s.touch(i,j)){++hit;lost+=!may;}
            if(!subsequent)continue;
            const auto& a=s.data[i].state;
            const auto& b=s.data[j].state;
            if(a.fixture<0||b.fixture<0)continue;
            const int u=dest[a.fixture],v=dest[b.fixture];
            if(u<0||v<0||a.serial!=subsequent->data[u].state.serial||b.serial!=subsequent->data[v].state.serial)
                throw std::runtime_error("missing successor");
            ahead+=may;
            if(subsequent->touch(u,v)){++next;missing+=!may;}
        }
    }
    void print(const char* name)const{
        printf("%s frames=%d contacts=%d missed=%d candidates=%d future=%d missedNext=%d propCandidates=%d box_us=%.3f sweep_us=%.3f brute_us=%.3f\n",
          name,frames,hit,lost,total,next,missing,ahead,buildCost/frames,sweepCost/frames,bruteCost/frames);
    }
};
}
int main(int argc,char** argv) {
    if(argc<2)return 1;
    Result fwd,history;
    for(int i=1;i<argc;++i){
        auto tape=load(argv[i]);
        for(int t=0;t<samples;++t){
            auto& frame=tape->history[t];
            const Slice* next=t+1<samples?&tape->history[t+1]:nullptr;
            if(t%2)history.consume(frame,next,true);
            fwd.consume(frame,next,false);
            if(!(t%2))history.consume(frame,next,true);
        }
    }
    fwd.print("forward12");
    history.print("angular3");
    return (history.lost||history.missing)?2:0;
}
