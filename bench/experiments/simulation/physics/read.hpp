#pragma once
#include "snapshots.hpp"
#include <memory>
#include <fstream>
#include <stdexcept>
#include <cmath>
namespace recorded {
inline std::unique_ptr<Recording> load(const char* name) {
    std::ifstream in(name,std::ios::binary);
    auto r=std::make_unique<Recording>();
    if(!in.read(reinterpret_cast<char*>(r.get()),sizeof *r) || in.peek()!=std::char_traits<char>::eof() ||
        r->magic!=0x53495432 || r->frames!=samples)throw std::runtime_error("invalid snapshot data");
    for(int tick=0;tick<samples;++tick){
        const auto& s=r->history[tick];
        if(s.n<1 || s.n>capacity || !(s.dt>0&&s.dt<.1f))throw std::runtime_error("invalid frame");
        if(tick>0 && (s.step!=r->history[tick-1].step+1 ||
                      std::abs(s.time-r->history[tick-1].time-s.dt)>.0002))
            throw std::runtime_error("non-contiguous frames");
        Bits seen; int fixtureCount=0;
        for(int i=0;i<s.n;++i) {
            const auto& d=s.data[i];
            if(!valid(d.state.box))throw std::runtime_error("invalid bounds");
            const auto id=d.state.fixture;
            if(id==-1)continue;
            if(id<0 || id>=maxFixtures || seen[id])throw std::runtime_error("invalid fixture identity");
            seen.set(id);++fixtureCount;
        }
        if(fixtureCount!=s.fixtureCount)throw std::runtime_error("missing fixture");
    }
    return r;
}
inline const StateData* lookup(const Slice& s,int fixture){
    for(int i=0;i<s.n;++i)if(s.data[i].state.fixture==fixture)return &s.data[i];
    return nullptr;
}
}
