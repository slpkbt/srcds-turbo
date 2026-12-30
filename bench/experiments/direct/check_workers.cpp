#include "batch_workers.hpp"
#include <cassert>
#include <cstdio>
#include <atomic>

namespace {
struct Record {std::array<std::atomic<int>,64> marks{};};
void mark(const void* opaque,int first,int last) {
    auto& r=**static_cast<Record* const*>(opaque);
    for(int i=first;i<last;++i) r.marks[i].fetch_add(1);
}
}
int main() {
    direct::BatchWorkers workers;
    int runs=0;
    for(auto requested : {0,1,2,4,6,8,-1,8,1,0}) {
        int count=workers.configure(requested);
        assert(count>=0 && count<=8);
        for(int round=0;round<100;++round) {
            Record r;
            auto ptr=&r;
            const int size=1+round%64;
            const auto s=workers.execute(size,&ptr,mark);
            assert(s.dispatched==(size>count?count:0));
            assert(s.workerCpu>=0 && s.wait>=0 && s.wait<=s.elapsed && s.lastStart<=s.elapsed);
            for(int k=0;k<64;++k) assert(r.marks[k]==int(k<size));
            ++runs;
        }
    }
    workers.stop();
    workers.stop();
    std::printf("PASS %d exact-once batches including reconfiguration and shutdown\n",runs);
}
