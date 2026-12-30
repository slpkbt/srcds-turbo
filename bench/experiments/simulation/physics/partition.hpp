#pragma once
#include "read.hpp"
#include <vector>
#include <tuple>

namespace recorded {
struct Cell {
    int x,y,z,i;
    bool operator<(const Cell& other)const{
        return std::tie(x,y,z,i)<std::tie(other.x,other.y,other.z,other.i);
    }
    bool same(const Cell& other)const{return x==other.x&&y==other.y&&z==other.z;}
};
struct Grid {
    std::vector<Cell> cells;
    void run(const Box* boxes,int n,Graph& result){
        constexpr float pitch=128;
        result.clear(n);
        cells.clear();
        int lo[3],hi[3];
        for(int i=0;i<n;++i){
            const auto& b=boxes[i];
            if(!valid(b))throw std::runtime_error("box");
            int volume=1;
            for(int k=0;k<3;++k){
                lo[k]=int(std::floor(b.lo[k]/pitch));hi[k]=int(std::floor(b.hi[k]/pitch));
                if(hi[k]-lo[k]>16)throw std::runtime_error("grid extent");
                volume*=hi[k]-lo[k]+1;
            }
            if(volume>128)throw std::runtime_error("grid volume");
            for(int x=lo[0];x<=hi[0];++x)for(int y=lo[1];y<=hi[1];++y)for(int z=lo[2];z<=hi[2];++z)
                cells.push_back({x,y,z,i});
        }
        std::sort(cells.begin(),cells.end());
        for(std::size_t a=0;a<cells.size();++a) {
            const int i=cells[a].i;
            for(auto b=a+1;b<cells.size()&&cells[a].same(cells[b]);++b){
                const int j=cells[b].i;
                if(overlap(boxes[i],boxes[j]))result.add(i,j);
            }
        }
    }
};
inline Box candidate(const StateData& b,float dt,float pad,bool angular){
    auto box=envelope(b.state,dt,pad);
    if(angular) {
        float r2=0,w2=0;
        for(int k=0;k<3;++k){
            const float centre=b.state.x[k]+b.offset[k];
            const float reach=std::max(std::abs(b.state.box.lo[k]-centre),std::abs(b.state.box.hi[k]-centre));
            r2+=reach*reach; w2+=b.omega[k]*b.omega[k];
        }
        const float extension=std::sqrt(r2)*std::min(2.f,std::sqrt(w2)*.01745329252f*dt);
        for(int k=0;k<3;++k){box.lo[k]-=extension;box.hi[k]+=extension;}
    }
    return box;
}
}
