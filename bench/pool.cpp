// Standalone Linux throughput test. Compile with -std=c++20 -pthread -Inative.
// No game process, Lua VM, live entities or telemetry files are involved.
#ifndef _GNU_SOURCE
#define _GNU_SOURCE
#endif
#include <sched.h>
#include <time.h>

#include "core.hpp"

#include <iomanip>
#include <iostream>
#include <random>
#include <stdexcept>

namespace {
using namespace turbo;
constexpr unsigned fixtures = 16, points = 4096, spheres = 1024;
constexpr unsigned warmup = 64, measured = 1536, permits = 16;
constexpr std::array<unsigned, 6> workers{0, 1, 2, 4, 6, 8};
static_assert(measured % fixtures == 0 && warmup % fixtures == 0);

void check(bool ok, const char* message) {
    if (!ok) throw std::runtime_error(message);
}

double cpuMs(clockid_t clock) {
    timespec ts{};
    check(clock_gettime(clock, &ts) == 0, "CPU clock unavailable");
    return double(ts.tv_sec) * 1000.0 + double(ts.tv_nsec) * 1e-6;
}

int available() {
    cpu_set_t cpus{};
    check(sched_getaffinity(0, sizeof(cpus), &cpus) == 0, "cannot read affinity mask");
    return CPU_COUNT(&cpus);
}

struct Fixture {
    std::vector<Point> input;
    std::vector<Sphere> queries;
    std::vector<Match> expected;
};
using Cases = std::array<Fixture, fixtures>;

// The oracle scans the input in original index order, using no tree pruning.
// Integral coordinates keep squared distances exactly representable.
Match oracle(const std::vector<Point>& input, const Sphere& query) {
    Match result{};
    for (const auto& p : input) {
        double squared = 0;
        for (unsigned axis = 0; axis < 3; ++axis) {
            const double delta = p.pos[axis] - query.pos[axis];
            squared += delta * delta;
        }
        if (squared <= query.radius * query.radius) {
            if (!result.count || squared < result.distance2) {
                result.distance2 = squared;
                result.nearest = p.index;
            }
            ++result.count;
        }
    }
    return result;
}

Cases makeCases() {
    std::mt19937 generator(2718);
    auto position = [&]() -> std::array<double, 3> {
        auto coordinate = [&]() { return double(generator() % 8192) - 4096.0; };
        return {coordinate(), coordinate(), coordinate()};
    };
    Cases cases;
    for (auto& c : cases) {
        c.input = {{{8193, 0, 0}, 1}, {{8191, 0, 0}, 2}};
        for (unsigned i = 3; i <= points; ++i) c.input.push_back({position(), i});
        c.queries = {{{8192, 0, 0}, 1}, {{65536, 0, 0}, 0}};
        for (unsigned i = 2; i < spheres; ++i) {
            c.queries.push_back({position(), 256.0 + double(generator() % 768)});
        }
        for (const Sphere& q : c.queries) c.expected.push_back(oracle(c.input, q));
        check(c.expected[0].count == 2 && c.expected[0].nearest == 1 &&
              c.expected[1].count == 0 && c.expected[1].nearest == 0, "invalid oracle");
    }
    return cases;
}

struct Timing {
    double elapsed{}, driver{}, process{}, p50{}, p99{};
    unsigned peak{};
    uint64_t verified{}, hits{}, nearest{};
};

// The direct and pooled paths allocate, copy and verify the same work. The
// pool owns each job until poll(). Check each ID exactly once even if results
// arrive out of order. A fresh pool uses consecutive IDs starting at one.
Timing run(const Cases& cases, Pool* pool, unsigned count, uint64_t previous) {
    std::vector<Clock::time_point> starts(count);
    std::vector<bool> seen(count, false);
    std::vector<double> latency;
    latency.reserve(count);
    Timing t;
    unsigned sent = 0, received = 0;
    const auto process = cpuMs(CLOCK_PROCESS_CPUTIME_ID);
    const auto driver = cpuMs(CLOCK_THREAD_CPUTIME_ID);
    const auto begin = Clock::now();
    const auto deadline = begin + std::chrono::seconds(120);
    while (received < count) {
        check(Clock::now() < deadline, "job delivery timeout");
        std::unique_ptr<Job> job;
        while (sent < count && sent - received < permits) {
            starts[sent] = Clock::now();
            const auto& source = cases[sent % fixtures];
            job = std::make_unique<Job>();
            job->points = source.input;
            job->spheres = source.queries;
            ++sent;
            t.peak = std::max(t.peak, sent - received);
            if (!pool) {
                job->id = previous + sent;
                job->run();
                break;
            }
            check(pool->submit(std::move(job)) == previous + sent, "submission rejected or unexpected ID");
        }
        if (pool) {
            job = pool->poll();
            if (!job) {
                // Pool has no blocking consumer API. Avoid reserving a core
                // for polling. Any OS sleep overshoot stays in the timings.
                std::this_thread::sleep_for(std::chrono::microseconds(50));
                continue;
            }
        }
        check(job && !job->failed && job->id > previous && job->id <= previous + sent,
              "invalid completion");
        const auto index = static_cast<unsigned>(job->id - previous - 1);
        check(!seen[index] && job->matches.size() == spheres, "duplicate or incomplete result");
        seen[index] = true;
        const auto& expected = cases[index % fixtures].expected;
        for (unsigned i = 0; i < spheres; ++i) {
            const auto& got = job->matches[i];
            const auto& ref = expected[i];
            check(got.count == ref.count && got.nearest == ref.nearest &&
                  got.distance2 == ref.distance2, "answer differs from linear scan");
            ++t.verified;
            t.hits += got.count;
            t.nearest += got.nearest;
        }
        latency.push_back(millis(Clock::now() - starts[index]));
        ++received;
    }
    t.elapsed = millis(Clock::now() - begin);
    t.driver = cpuMs(CLOCK_THREAD_CPUTIME_ID) - driver;
    t.process = cpuMs(CLOCK_PROCESS_CPUTIME_ID) - process;
    check(sent == count && t.verified == uint64_t(count) * spheres, "incomplete trial");
    if (pool) {
        const auto stats = pool->stats();
        check(stats.completed == previous + count && !stats.pending && !stats.dropped, "unexpected pool counters");
    }
    std::sort(latency.begin(), latency.end());
    t.p50 = latency[(count * 50 + 99) / 100 - 1];
    t.p99 = latency[(count * 99 + 99) / 100 - 1];
    return t;
}

void measure() {
    const auto cases = makeCases();
    const int cpus = available();
    std::cout << "round,position,workers,available_cpus,jobs,points,spheres,elapsed_ms,jobs_per_sec,"
                 "driver_cpu_ms,process_cpu_ms,p50_ms,p99_ms,peak_outstanding,pending,dropped,"
                 "verified_queries,hits,nearest_sum\n" << std::fixed << std::setprecision(6);
    for (unsigned round = 0; round < 5; ++round) {
        for (unsigned p = 0; p < workers.size(); ++p) {
            const unsigned n = workers[(round + p) % workers.size()];
            Pool pool;
            check(!n || pool.start(n), "worker startup failed");
            check(pool.stats().workers == n && available() == cpus, "incorrect worker count or affinity change");
            run(cases, n ? &pool : nullptr, warmup, 0);
            const auto t = run(cases, n ? &pool : nullptr, measured, warmup);
            const auto stats = pool.stats();
            pool.stop();
            check(available() == cpus, "affinity changed");
            std::cout << round + 1 << ',' << p + 1 << ',' << n << ',' << cpus << ',' << measured << ','
                      << points << ',' << spheres << ',' << t.elapsed << ',' << 1000.0 * measured / t.elapsed
                      << ',' << t.driver << ',' << t.process << ',' << t.p50 << ',' << t.p99
                      << ',' << t.peak << ',' << stats.pending << ',' << stats.dropped
                      << ',' << t.verified << ',' << t.hits << ',' << t.nearest << '\n' << std::flush;
            check(bool(std::cout), "cannot write measurement");
        }
    }
}
} // namespace

int main() {
    try {
        measure();
    } catch (const std::exception& e) {
        std::cerr << "Pool benchmark failed: " << e.what() << '\n';
        return 1;
    }
    return 0;
}
