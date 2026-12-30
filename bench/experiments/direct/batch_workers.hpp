#pragma once
// Dedicated diagnostic. Split a contiguous batch across the caller and
// persistent workers. A task can see only the numeric snapshot and output arrays.
#include <algorithm>
#include <array>
#include <chrono>
#include <condition_variable>
#include <mutex>
#include <thread>
#include <time.h>
#include <sched.h>
#include <vector>

namespace direct {
struct BatchStats {
    double workerCpu=0, lastStart=0, wait=0, elapsed=0;
    int dispatched=0;
};

class BatchWorkers {
    using Clock = std::chrono::steady_clock;
    using Work = void (*)(const void*,int,int);
    struct alignas(64) Cost { double cpu=0, latency=0; };
    std::array<Cost,8> costs{};
    std::vector<std::thread> workers;
    std::condition_variable ready,done;
    std::mutex mutex;
    bool stopping=false;
    unsigned long long generation=0;
    int pending=0, tasks=0, lanes=1;
    const void* input=nullptr;
    Work work=nullptr;
    Clock::time_point posted;

    static double cpuTime() {
        timespec t{};
        if (clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t)) return -1;
        return double(t.tv_sec)*1e6+t.tv_nsec/1000.0;
    }
    static double micros(Clock::duration d) {
        return std::chrono::duration<double,std::micro>(d).count();
    }
    void run(int lane) {
        unsigned long long seen=0;
        std::unique_lock lock(mutex);
        for (;;) {
            ready.wait(lock,[&]{return stopping || generation!=seen;});
            if(stopping) return;
            seen=generation;
            const auto first=tasks*lane/lanes, last=tasks*(lane+1)/lanes;
            auto* job=input;
            const auto callback=work;
            costs[lane-1].latency=micros(Clock::now()-posted);
            lock.unlock();
            const double begin=cpuTime();
            callback(job,first,last);
            const double end=cpuTime();
            lock.lock();
            costs[lane-1].cpu=begin<0 || end<begin ? -1 : end-begin;
            if(--pending==0) done.notify_one();
        }
    }
public:
    BatchWorkers() = default;
    BatchWorkers(const BatchWorkers&)=delete;
    BatchWorkers& operator=(const BatchWorkers&)=delete;
    ~BatchWorkers() { stop(); }
    // The caller is the sole producer. Configuration is allowed only between calls.
    void stop() {
        {
            std::lock_guard lock(mutex);
            stopping=true;
        }
        ready.notify_all();
        for(auto& t:workers) t.join();
        workers.clear();
        generation=0;
        stopping=false;
        lanes=1;
    }
    int configure(int request) {
        stop();
        cpu_set_t set;
        CPU_ZERO(&set);
        const int cpus=sched_getaffinity(0,sizeof(set),&set) ? 1 : CPU_COUNT(&set);
        const int count=std::min({request<0?2:request,8,std::max(cpus-1,0)});
        lanes=count+1;
        try {
            for(int i=1;i<=count;++i) workers.emplace_back([this,i]{run(i);});
        } catch (...) {stop();return -1;}
        return count;
    }
    BatchStats execute(int n,const void* job,Work callback) {
        const auto begin=Clock::now();
        BatchStats stats;
        if(workers.empty() || n<lanes) {
            callback(job,0,n);
            stats.elapsed=micros(Clock::now()-begin);
            return stats;
        }
        {
            std::lock_guard lock(mutex);
            tasks=n;
            input=job;
            pending=lanes-1;
            stats.dispatched=pending;
            work=callback;
            posted=begin;
            ++generation;
        }
        ready.notify_all();
        callback(job,0,n/lanes);
        const auto beforeWait=Clock::now();
        std::unique_lock lock(mutex);
        done.wait(lock,[&]{return pending==0;});
        const auto end=Clock::now();
        input=nullptr;
        work=nullptr;
        stats.elapsed=micros(end-begin);
        stats.wait=micros(end-beforeWait);
        for(int i=0;i<lanes-1;++i) {
            if(costs[i].cpu<0) stats.workerCpu=-1;
            else if(stats.workerCpu>=0) stats.workerCpu+=costs[i].cpu;
            stats.lastStart=std::max(stats.lastStart,costs[i].latency);
        }
        return stats;
    }
};
} // namespace direct
