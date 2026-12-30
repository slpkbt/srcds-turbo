#pragma once
#include <algorithm>
#include <array>
#include <bitset>
#include <cmath>
#include <numeric>

namespace island {
constexpr int limit=512;
constexpr int maxFixtures=128;
using V3=std::array<float,3>;
using Bits=std::bitset<limit>;

struct Box { V3 lo{},hi{}; };
inline bool valid(const Box& x) {
    for(int k=0;k<3;++k)
        if(!(x.lo[k]<=x.hi[k] && x.lo[k]>=-1e6f && x.hi[k]<=1e6f))return false;
    return true;
}
inline bool overlap(const Box& a,const Box& b) {
    return !(a.hi[0]<b.lo[0]||a.lo[0]>b.hi[0]||
             a.hi[1]<b.lo[1]||a.lo[1]>b.hi[1]||
             a.hi[2]<b.lo[2]||a.lo[2]>b.hi[2]);
}
struct Body {
    Box box;
    V3 x{},v{},a{};
    int fixture=-1,serial=-1;
};
inline Box envelope(const Body& b,float dt,float pad) {
    // A candidate generator only. Translation does not cover arbitrary angular
    // motion, constraints, teleports or changes of velocity inside the step.
    auto out=b.box;
    for(int k=0;k<3;++k) {
        const auto d=(b.v[k]+b.a[k]*dt)*dt;
        out.lo[k]+=std::min(d,0.f)-pad;
        out.hi[k]+=std::max(d,0.f)+pad;
    }
    return out;
}
struct Graph {
    std::array<Bits,limit> row;
    void clear(int n) { for(int i=0;i<n;++i)row[i].reset(); }
    void add(int i,int j) { if(i!=j)row[std::min(i,j)].set(std::max(i,j)); }
    bool has(int i,int j)const{return row[std::min(i,j)].test(std::max(i,j));}
    int count(int n)const{
        int count=0;
        for(int i=0;i<n;++i) count+=int(row[i].count());
        return count;
    }
    int missing(const Graph& candidate,int n)const{
        int count=0;
        for(int i=0;i<n;++i) count+=int((row[i]&~candidate.row[i]).count());
        return count;
    }
};
inline void exhaustive(const Box* boxes,int n,Graph& g) {
    g.clear(n);
    for(int i=0;i<n;++i)
        for(int j=i+1;j<n;++j)
            if(overlap(boxes[i],boxes[j]))g.add(i,j);
}
inline int sweep(const Box* boxes,int n,Graph& g){
    g.clear(n);
    int ids[limit];
    std::iota(ids,ids+n,0);
    std::sort(ids,ids+n,[&](int a,int b){
        if(boxes[a].lo[0]!=boxes[b].lo[0])return boxes[a].lo[0]<boxes[b].lo[0];
        return a<b;
    });
    int candidateChecks=0;
    for(int a=0;a<n;++a) {
        int i=ids[a];
        for(int b=a+1;b<n;++b){
            int j=ids[b];
            if(boxes[j].lo[0]>boxes[i].hi[0])break;
            ++candidateChecks;
            if(boxes[i].hi[1]>=boxes[j].lo[1] && boxes[i].lo[1]<=boxes[j].hi[1] &&
               boxes[i].hi[2]>=boxes[j].lo[2] && boxes[i].lo[2]<=boxes[j].hi[2])g.add(i,j);
        }
    }
    return candidateChecks;
}
struct Forest {
    int parent[limit],size[limit],parts=0,largest=0,singles=0;
    int find(int i) {
        while(i!=parent[i]){parent[i]=parent[parent[i]];i=parent[i];}
        return i;
    }
    void derive(const Graph& g,int n){
        parts=n;singles=n;largest=n>0?1:0;
        std::iota(parent,parent+n,0);
        std::fill(size,size+n,1);
        for(int i=0;i<n;++i){
            if(g.row[i].none())continue;
            for(int j=i+1;j<n;++j)if(g.has(i,j)){
                int x=find(i),y=find(j);
                if(x==y)continue;
                if(size[x]<size[y])std::swap(x,y);
                --parts;singles-=int(size[x]==1)+int(size[y]==1);
                parent[y]=x;size[x]+=size[y];largest=std::max(largest,size[x]);
            }
        }
    }
};
struct Error {
    double maxDistance=0,sumSquared=0;
    int compared=0,exact=0,within=0;
    void compare(const Body& before,const Body& after,float dt,float alpha) {
        bool equal=true;
        double d2=0;
        for(int k=0;k<3;++k) {
            const float pred=before.x[k]+(before.v[k]+alpha*before.a[k]*dt)*dt;
            const double delta=double(after.x[k])-pred;
            equal=equal && pred==after.x[k];
            d2+=delta*delta;
        }
        ++compared;
        exact+=int(equal);
        within+=int(d2<=1e-6);
        maxDistance=std::max(maxDistance,std::sqrt(d2));
        sumSquared+=d2;
    }
};
struct Comparison {
    // Per-process window. Stores only numbers and flags from recognized fixtures.
    std::array<Body,maxFixtures> bodies{};
    std::bitset<maxFixtures> present{},inContact{};
    float dt=0;
    void begin(float step){dt=step;present.reset();inContact.reset();}
    bool push(const Body& b,bool contact) {
        const int id=b.fixture;
        if(id<0||id>=maxFixtures||present.test(id))return false;
        bodies[id]=b;present.set(id);inContact.set(id,contact);
        return true;
    }
    void compare(const Comparison& after,Error out[2][3])const{
        for(int i=0;i<maxFixtures;++i) {
            if(!present[i] || !after.present[i] || bodies[i].serial!=after.bodies[i].serial)continue;
            for(int mode=0;mode<3;++mode){
                const auto alpha=mode*.5f;
                out[0][mode].compare(bodies[i],after.bodies[i],dt,alpha);
                if(!inContact[i] && !after.inContact[i])
                    out[1][mode].compare(bodies[i],after.bodies[i],dt,alpha);
            }
        }
    }
};
}
