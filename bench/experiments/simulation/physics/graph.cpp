#include "partition.hpp"
#include <cstdio>
#include <ctime>
#include <cassert>
using namespace recorded;
double micros(){
    timespec t{};
    if(clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t))throw std::runtime_error("CPU clock");
    return double(t.tv_sec)*1e6+double(t.tv_nsec)*.001;
}
int main(int argc,char** argv) {
    if(argc!=2)return 1;
    auto tape=load(argv[1]);
    for(int angular=0;angular<=1;++angular)for(int pad:{0,2,4,6,8,12,16,24,32,48}){
        int n=0,hit=0,miss=0,overlaps=0,cells=0,parts=0,largest=0,withConstraint=0,checks=0;
        double gridTime=0,sapTime=0;
        Grid g;
        for(auto& s:tape->history){
            Box box[capacity];
            Graph target,oracle,grid,sap;
            for(int i=0;i<s.n;++i){
                box[i]=candidate(s.data[i],s.dt,float(pad),angular);
                for(int j=i+1;j<s.n;++j)if(s.touch(i,j))target.add(i,j);
                withConstraint+=s.data[i].constraints;
            }
            exhaustive(box,s.n,oracle);
            double t=micros();
            if(s.step%2)g.run(box,s.n,grid);else checks+=sweep(box,s.n,sap);
            double t2=micros();
            if(s.step%2)checks+=sweep(box,s.n,sap);else g.run(box,s.n,grid);
            double t3=micros();
            gridTime+=s.step%2?t2-t:t3-t2;sapTime+=s.step%2?t3-t2:t2-t;
            if(grid.missing(oracle,s.n)||oracle.missing(grid,s.n)||sap.missing(grid,s.n)||grid.missing(sap,s.n))
                throw std::runtime_error("differential");
            Forest f;f.derive(grid,s.n);
            hit+=target.count(s.n);
            miss+=target.missing(grid,s.n);
            overlaps+=grid.count(s.n);
            cells+=g.cells.size();
            parts+=f.parts;largest+=f.largest;
            n+=s.n;
        }
        printf("%d %2d bodies=%d constraints=%d contacts=%d lost=%d candidates=%d parts=%d maxSum=%d cells=%d checks=%d grid_us=%.3f sap_us=%.3f\n",
          angular,pad,n,withConstraint,hit,miss,overlaps,parts,largest,cells,checks,gridTime/samples,sapTime/samples);
    }
}
