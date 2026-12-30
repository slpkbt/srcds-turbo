#include "islands.hpp"
#include <cassert>
#include <cstdio>
#include <random>
#include <limits>

namespace {
using namespace island;
void check(const Box* boxes,int n) {
    Graph reference,candidate;
    exhaustive(boxes,n,reference);
    int checks=sweep(boxes,n,candidate);
    assert(checks>=candidate.count(n) && checks<=n*(n-1)/2);
    assert(reference.missing(candidate,n)==0 && candidate.missing(reference,n)==0);
    Forest f;f.derive(candidate,n);

    int count=0,largest=0,singles=0,labels[limit]={};
    for(int i=0;i<n;++i)if(!labels[i]){
        int queue[limit],read=0,used=1;
        queue[0]=i;
        labels[i]=++count;
        while(read<used){
            int at=queue[read++];
            for(int j=0;j<n;++j)if(!labels[j]&&reference.has(at,j)){
                labels[j]=count;queue[used++]=j;
            }
        }
        singles+=used==1;
        largest=std::max(largest,used);
    }
    assert(f.parts==count && f.largest==largest && f.singles==singles);
    for(int i=0;i<n;++i)for(int j=0;j<n;++j)
        assert((f.find(i)==f.find(j))==(labels[i]==labels[j]));
}
void integration(){
    Body start,finish;
    start.fixture=1;start.serial=36;
    start.x={100,10,12};start.v={4,-4,8};start.a={0,0,-16};
    start.box={{99,9,11},{101,11,13}};
    auto env=envelope(start,.25f,2);
    assert((env.lo==V3{97,6,9} && env.hi==V3{104,13,16}));
    Comparison first,second;
    first.begin(.25f);second.begin(.25f);
    assert(first.push(start,false) && !first.push(start,false));
    finish=start;finish.x={101,9,13};
    assert(second.push(finish,false));
    Error e[2][3]{};
    first.compare(second,e);
    for(int g=0;g<2;++g) {
        assert(e[g][2].compared==1 && e[g][2].exact==1 && e[g][2].within==1);
        assert(e[g][0].maxDistance==1 && e[g][1].maxDistance==.5);
    }
    second.inContact.set(1);
    first.compare(second,e);
    assert(e[0][2].exact==2 && e[1][2].exact==1);
    ++second.bodies[1].serial;
    first.compare(second,e);
    assert(e[0][2].compared==2);
    second.begin(.25f);
    first.compare(second,e);
    assert(e[0][2].compared==2);
    start.fixture=-1;
    assert(!first.push(start,false));
}
}
int main(){
    std::mt19937 engine(7109);
    int tests=0;
    Box boxes[limit];
    boxes[0]={{0,0,0},{1,1,1}};
    boxes[1]={{1,1,1},{2,2,2}};
    assert(overlap(boxes[0],boxes[1]));
    boxes[1].lo[0]=std::nextafter(1.f,2.f);
    assert(!overlap(boxes[0],boxes[1]));
    boxes[1].hi[1]=std::numeric_limits<float>::quiet_NaN();
    assert(!valid(boxes[1]));
    for(int n:{0,1,2,48,64,96,112,128,256,512}){
        for(int rep=0;rep<48;++rep) {
            for(int i=0;i<n;++i)for(int j=0;j<3;++j){
                float x=int(engine()%1000)-500;
                switch(rep%6){
                    case 0:x=float(i);break;
                    case 1:x=0;break;
                    case 2:x=float(i)*10;break;
                    case 3:x=j?x:50;break;
                }
                const float span=rep%6==0?1:rep%6==2?0:float(engine()%130);
                boxes[i].lo[j]=x;boxes[i].hi[j]=x+span;
            }
            check(boxes,n);++tests;
        }
    }
    integration();
    printf("PASS %d AABB and connectivity comparisons plus motion and identity controls\n",tests);
}
