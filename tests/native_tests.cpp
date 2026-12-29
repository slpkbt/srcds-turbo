#include "core.hpp"

#include <cstdio>
#include <limits>
#include <random>
#include <stdexcept>

namespace {
using namespace turbo;

void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

// Independent linear scan over original point order. Equal-distance ties
// deliberately rely on the first matching input, regardless of tree layout.
Match scan(const std::vector<Point>& points, const Sphere& q) {
    Match r{};
    double best = std::numeric_limits<double>::infinity();
    for (const auto& p : points) {
        double dist = 0;
        for (int i = 0; i < 3; ++i) {
            double delta = p.pos[i] - q.pos[i];
            dist += delta * delta;
        }
        if (dist <= q.radius * q.radius) {
            ++r.count;
            if (dist < best) {
                best = dist;
                r.nearest = p.index;
            }
        }
    }
    return r;
}

int checkSpace() {
    std::mt19937 gen(2718);
    int queries = 0;
    for (int width : {0, 1, 24, 25, 127, 128, 129, 512, 1024, 4096}) {
        std::vector<Point> points;
        auto coordinate = [&] { return double(int(gen() % 15) - 7); };
        for (int i = 1; i <= width; ++i) {
            points.push_back({{coordinate(), coordinate(), coordinate()}, unsigned(i)});
        }
        // 128 points / 48 queries crosses the indexing boundary. Repartitioning
        // the right subtree must preserve its parent's splitting plane.
        for (int size : {47, 48, 128}) {
            Space space(points, size);
            for (int i = 0; i < size; ++i) {
                auto centre = [&] { return double(int(gen() % 29) - 14); };
                Sphere query{{centre(), centre(), centre()}, double(gen() % 14)};
                auto actual = space.query(query);
                auto expected = scan(points, query);
                if (actual.count != expected.count || actual.nearest != expected.nearest) {
                    std::fprintf(stderr, "points=%d queries=%d i=%d, got (%u, %u), expected (%u, %u)\n",
                                 width, size, i, actual.count, actual.nearest,
                                 expected.count, expected.nearest);
                    throw std::runtime_error("spatial query differs from reference");
                }
                ++queries;
            }
        }
    }

    Job job;
    job.points = {{{1, 0, 0}, 1}, {{-1, 0, 0}, 2}, {{-1, 0, 0}, 3}};
    job.spheres = {{{0, 0, 0}, 1}, {{-1, 0, 0}, 0}, {{100, 0, 0}, 1}};
    job.run();
    require(job.matches.size() == 3, "query order");
    require(job.matches[0].nearest == 1 && job.matches[0].count == 3, "sphere boundary");
    require(job.matches[1].nearest == 2 && job.matches[1].count == 2, "duplicate points");
    require(job.matches[2].nearest == 0 && job.matches[2].count == 0, "no overlap");
    return queries;
}

std::unique_ptr<Job> checksumJob() {
    auto job = std::make_unique<Job>();
    job->kind = Job::crc;
    job->bytes = "123456789";
    return job;
}

std::unique_ptr<Job> waitResult(Pool& pool) {
    auto deadline = Clock::now() + std::chrono::seconds(5);
    do {
        if (auto item = pool.poll()) return item;
        std::this_thread::yield();
    } while (Clock::now() < deadline);
    throw std::runtime_error("worker result timeout");
}

void checkPool() {
    require(checksum("123456789") == 0xcbf43926u, "CRC-32 standard test vector");
    require(checksum("") == 0, "CRC-32 empty payload");
    require(checksum(std::string("ab\0cd", 5)) == 0xf7500b4du, "embedded NUL");
    Pool pool;
    require(pool.start(0) && !pool.submit(checksumJob()), "zero workers");
    uint64_t lastId = 0;
    for (unsigned n : {1, 2, 4, 6, 8}) {
        require(pool.start(n) && pool.stats().workers == n, "start workers");
        std::array<uint64_t, 16> callbacks{};
        for (auto& id : callbacks) {
            id = pool.submit(checksumJob());
            require(id > lastId, "job identity reused");
            lastId = id;
        }
        require(!pool.submit(checksumJob()), "over-capacity submission");
        require(pool.stats().pending == callbacks.size(), "unfinished or unread permits lost");

        // Cancellation removes Lua callbacks, not the already submitted work.
        // Consume all unread completions just as the main-thread drain would.
        callbacks.fill(0);
        bool seen[16]{};
        for (unsigned i = 0; i < callbacks.size(); ++i) {
            auto item = waitResult(pool);
            require(item->id <= lastId && lastId - item->id < 16, "unexpected result id");
            auto offset = lastId - item->id;
            require(!seen[offset], "duplicate completion");
            seen[offset] = true;
            require(!item->failed && item->digest == 0xcbf43926u, "worker checksum");
        }
        require(pool.stats().completed == 16 && pool.stats().dropped == 1 && pool.stats().pending == 0,
                "permit accounting");
        lastId = pool.submit(checksumJob());
        require(lastId && waitResult(pool)->id == lastId, "admission after draining canceled work");
        for (int i = 0; i < 16; ++i) {
            auto item = checksumJob();
            item->bytes.assign(65536, 'Z');
            lastId = pool.submit(std::move(item));
            require(lastId != 0, "admission before shutdown");
        }
        pool.stop();
        auto stats = pool.stats();
        require(!pool.poll() && !stats.workers && !stats.pending && !stats.completed &&
                !stats.dropped && !stats.workMs, "shutdown with outstanding work");
        pool.stop();
    }
}

void checkExport() {
    Pool pool;
    require(!pool.publish([]{return true;}),"disabled export");
    require(pool.start(2),"export workers");
    std::atomic<bool> release{};
    auto first=pool.publish([&]{while(!release.load()) std::this_thread::yield();return true;});
    auto busy=pool.publish([]{return false;});
    release.store(true);
    require(first && busy && pool.stats().skipped==1,"bounded export");
    const auto deadline=Clock::now()+std::chrono::seconds(4);
    while (pool.stats().written!=1 && Clock::now()<deadline) std::this_thread::yield();
    require(pool.stats().written==1,"export done");
    require(pool.publish([]()->bool{throw std::runtime_error("write error");}),"failing export");
    while (!pool.stats().writeErrors && Clock::now()<deadline) std::this_thread::yield();
    require(pool.stats().writeErrors==1 && !pool.publish([]{return true;}),"sync fallback");
    pool.stop();
}

void checkWindow() {
    Window w;
    w.add(-1);
    w.add(std::numeric_limits<double>::quiet_NaN());
    w.add(std::numeric_limits<double>::infinity());
    require(!w.count && !w.mean() && !w.percentile(.99), "empty window");
    for (int i = 100; i > 0; --i) w.add(i);
    w.sort();
    require(w.count == 100 && w.mean() == 50.5 && w.peak == 100, "window statistics");
    require(w.percentile(.50) == 50 && w.percentile(.99) == 99 && w.percentile(.999) == 100,
            "nearest-rank percentiles");
    w.clear();
    for (unsigned i = 0; i < 4096; ++i) w.add(1);
    require(w.count == w.samples.size() && w.mean() == 1, "window cap and reset");
}
} // namespace

int main() {
    try {
        auto queries = checkSpace();
        checkPool();
        checkExport();
        checkWindow();
        std::printf("Passed %d spatial comparisons, pool lifecycle, checksums and statistics.\n", queries);
        return 0;
    } catch (const std::exception& e) {
        std::fprintf(stderr, "Failed: %s\n", e.what());
        return 1;
    }
}
