#pragma once
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdint>
#include <functional>
#include <memory>
#include <mutex>
#include <span>
#include <string>
#include <thread>
#include <vector>

namespace turbo {
using Clock = std::chrono::steady_clock;
inline double millis(Clock::duration time) {
    return std::chrono::duration<double, std::milli>(time).count();
}
struct Point {
    std::array<double,3> pos{};
    unsigned index{};
};
struct Sphere { std::array<double,3> pos{}; double radius{}; };
struct Match { unsigned count{}, nearest{}; double distance2{}; };

// Balanced k-d tree. The only pointers in a query are to owned snapshots.
// Positions are compared in double precision, ties prefer the lower input index.
class Space {
    std::vector<Point> points;
    // Sorting the right subtree can move its first point. Keep each cut
    // immutable and independent of the eventual order inside its leaves.
    std::vector<double> cuts;
    void split(size_t lo, size_t hi, int axis) {
        if (hi-lo <= 24) return;
        const auto m = lo + (hi-lo)/2;
        std::nth_element(points.begin()+lo, points.begin()+m, points.begin()+hi,
            [axis](const auto& a, const auto& b) { return a.pos[axis] < b.pos[axis]; });
        cuts[m]=points[m].pos[axis];
        split(lo,m,(axis+1)%3);
        split(m,hi,(axis+1)%3);
    }
    void visit(const Sphere& q, Match& result, size_t lo, size_t hi, int axis) const {
        if (hi-lo > 24 && indexed) {
            const auto m = lo + (hi-lo)/2;
            double delta = cuts[m] - q.pos[axis];
            if (delta >= -q.radius) visit(q,result,lo,m,(axis+1)%3);
            if (delta <= q.radius) visit(q,result,m,hi,(axis+1)%3);
            return;
        }
        for (size_t i=lo; i<hi; ++i) {
            const auto& p=points[i];
            auto x=p.pos[0]-q.pos[0], y=p.pos[1]-q.pos[1], z=p.pos[2]-q.pos[2];
            double d=x*x+y*y+z*z;
            if (d > q.radius*q.radius) continue;
            if (!result.count || d < result.distance2 || (d==result.distance2 && p.index < result.nearest)) {
                result.nearest=p.index;
                result.distance2=d;
            }
            ++result.count;
        }
    }
    bool indexed;
public:
    Space(std::vector<Point> input, size_t queries):points(std::move(input)),indexed(queries>=48 && points.size()>=128) {
        if (indexed) {cuts.resize(points.size());split(0,points.size(),0);}
    }
    Match query(const Sphere& q) const {
        Match r{};
        visit(q,r,0,points.size(),0);
        return r;
    }
};

inline constexpr auto crc_table=[] {
    std::array<uint32_t,256> t{};
    for (uint32_t i=0;i<256;++i) {
        uint32_t n=i;
        for (int j=0;j<8;++j) n=(n>>1)^((n&1)?0xedb88320u:0u);
        t[i]=n;
    }
    return t;
}();
inline uint32_t checksum(const std::string& bytes) {
    uint32_t v=0xffffffffu;
    for (unsigned char b:bytes) v=crc_table[(v^b)&255]^(v>>8);
    return ~v;
}

struct Job {
    enum Kind { spatial, crc } kind{spatial};
    uint64_t id{};
    Clock::time_point submitted{};
    double elapsed{}, compute{};
    std::vector<Point> points;
    std::vector<Sphere> spheres;
    std::string bytes;
    std::vector<Match> matches;
    uint32_t digest{};
    bool failed{};
    void run() {
        if (kind==crc) digest=checksum(bytes);
        else {
            Space space(std::move(points),spheres.size());
            matches.reserve(spheres.size());
            for (const auto& s:spheres) matches.push_back(space.query(s));
        }
    }
};

// The producer runs only on the Lua thread. Workers never block on delivery.
// The same 16 permits include pending, running AND unread results.
class Pool {
    using Item = std::unique_ptr<Job>;
    static constexpr size_t limit=16;
    mutable std::mutex mutex;
    std::condition_variable wake;
    std::vector<std::thread> threads;
    std::array<Item,limit> done{};
    std::array<Item,limit> waiting{};
    size_t read{},queued{},outstanding{},doneHead{},doneCount{};
    bool stopping{};
    uint64_t serial{};
    uint64_t completed{},dropped{};
    double workMs{},writeMs{};
    std::function<bool()> snapshot;
    uint64_t written{},writeErrors{},skipped{};
    bool writing{};
    void worker() noexcept {
        for (;;) {
            Item job;
            std::function<bool()> exportNow;
            {
                std::unique_lock lock(mutex);
                wake.wait(lock,[&]{return stopping || queued || snapshot;});
                if (stopping) return;
                if (snapshot) {
                    exportNow.swap(snapshot);
                    writing=true;
                } else {
                    job=std::move(waiting[read]);
                    read=(read+1)%limit;
                    --queued;
                }
            }
            const auto start=Clock::now();
            if (exportNow) {
                bool ok=false;
                try {ok=exportNow();} catch (...) {}
                std::lock_guard lock(mutex);
                writing=false;
                if (ok) ++written; else ++writeErrors;
                writeMs+=millis(Clock::now()-start);
                continue;
            }
            try { job->run(); } catch (...) { job->failed=true; }
            const auto now=Clock::now();
            job->compute=millis(now-start);
            job->elapsed=millis(now-job->submitted);
            std::lock_guard lock(mutex);
            if (stopping) return;
            workMs+=job->compute;
            ++completed;
            done[(doneHead+doneCount)%limit]=std::move(job);
            ++doneCount;
        }
    }
public:
    Pool()=default;
    Pool(const Pool&)=delete;
    Pool& operator=(const Pool&)=delete;
    ~Pool(){stop();}
    bool start(unsigned n) {
        stop();
        stopping=false;
        try {
            for (unsigned i=0;i<std::min(8u,n);++i) threads.emplace_back([this]{worker();});
        } catch (...) {stop();return false;}
        return true;
    }
    void stop() {
        {std::lock_guard lock(mutex);stopping=true;}
        wake.notify_all();
        for (auto& t:threads) if (t.joinable()) t.join();
        threads.clear();
        for (auto& slot:waiting) slot.reset();
        for (auto& slot:done) slot.reset();
        doneHead=doneCount=queued=outstanding=read=0;
        completed=dropped=0;
        workMs=writeMs=0;
        snapshot=nullptr;
        written=writeErrors=skipped=0;
        writing=false;
    }
    // A single reserved slot, independent of the public queue. No concurrent
    // publishers, no disk I/O while holding the pool mutex.
    bool publish(std::function<bool()> task) {
        std::unique_lock lock(mutex);
        if (stopping || threads.empty() || writeErrors || !task) return false;
        if (writing || snapshot) {++skipped;return true;}
        snapshot.swap(task);
        lock.unlock();
        wake.notify_one();
        return true;
    }
    uint64_t submit(Item job) {
        std::unique_lock lock(mutex);
        if (stopping || threads.empty() || outstanding>=limit || !job) {++dropped;return 0;}
        job->id=++serial;
        job->submitted=Clock::now();
        waiting[(read+queued)%limit]=std::move(job);
        ++queued;
        ++outstanding;
        lock.unlock();
        wake.notify_one();
        return serial;
    }
    Item poll() {
        std::lock_guard lock(mutex);
        if (!doneCount) return {};
        auto result=std::move(done[doneHead]);
        doneHead=(doneHead+1)%limit;
        --doneCount;
        --outstanding;
        return result;
    }
    struct Stats { size_t workers, pending; uint64_t completed,dropped; double workMs,writeMs; uint64_t written,writeErrors,skipped; };
    Stats stats() const {
        std::lock_guard lock(mutex);
        return {threads.size(),outstanding,completed,dropped,workMs,writeMs,written,writeErrors,skipped};
    }
};

struct Window {
    std::array<double,2048> samples{};
    size_t count{};
    double total{},peak{};
    void add(double v) {
        if (v<0 || !std::isfinite(v) || count>=samples.size()) return;
        samples[count++]=v;
        total+=v;
        peak=std::max(peak,v);
    }
    void sort() {std::sort(samples.begin(),samples.begin()+count);}
    double mean() const {return count?total/count:0;}
    double percentile(double p) const {
        return count?samples[std::max<size_t>(1,static_cast<size_t>(std::ceil(p*count)))-1]:0;
    }
    void clear(){count=0;total=peak=0;}
};
} // namespace turbo
