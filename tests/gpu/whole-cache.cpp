// SPDX-License-Identifier: GPL-2.0-only
// Count whole requests and capacity, without allocating GPU memory or timing a fake driver.
#include <algorithm>
#include <atomic>
#include <bit>
#include <cassert>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <map>
#include <mutex>

using VkDeviceSize = uint64_t;
using VkDeviceMemory = unsigned;
#include "types.inc"

struct Device {
    Device *handle = this;
    struct Jobs {
        uint64_t submitted = 0, completed = 0;
        uint64_t newest() const { return submitted; }
        bool done(uint64_t job) const { return job <= completed; }
    } jobs;
#ifdef CANDIDATE
    WholeCache wholeCache;
#endif
    std::map<unsigned, uint64_t> live;
    unsigned calls = 0;
    uint64_t bytes = 0, peak = 0;
};

static Storage properties(Storage storage) { return storage; }
#ifdef CANDIDATE
static Device &state(Device *d) { return *d; }
static unsigned memoryType(Device *, Storage storage) { return unsigned(storage); }
#endif
static bool allocateWhole(Device *d, uint64_t bytes, Storage s, Allocation *out)
{
    assert(s == Storage::Private);
    *out = {};
    out->memory = ++d->calls;
    out->bytes = bytes;
    d->live[out->memory] = bytes;
    d->bytes += bytes;
    d->peak = std::max(d->peak, d->bytes);
    return true;
}
static void vkFreeMemory(Device *d, unsigned handle, void *)
{
    d->bytes -= d->live.at(handle);
    d->live.erase(handle);
}
static bool allocateRange(Device *, uint64_t, uint64_t, Storage, Allocation *) { std::abort(); }
struct Request { uint64_t bytes; unsigned source, flags; };
constexpr unsigned GpuBoNew = 1, GpuBoSparse = 2, KERN_SUCCESS = 0;
static unsigned create(Device *, Request, void *, Allocation *) { std::abort(); }
#include "backend.inc"

constexpr uint64_t example = 16842752; // #36, private 2048 x 2048 UBWC example
static Allocation take(Device &d, uint64_t bytes = example)
{
    Allocation a{};
#ifdef CANDIDATE
    assert(allocate(&d, bytes, 4096, Storage::Private, &a, true));
#else
    assert(allocate(&d, bytes, 4096, Storage::Private, &a));
#endif
    assert(a.bytes == bytes);
    return a;
}

int main()
{
    // Four nearby sizes cycle through a cache that fits only three exact blocks.
    struct Case { unsigned width; bool mixed; };
    for (auto [width, mixed] : {Case{1, false}, Case{3, false}, Case{1, true}}) {
        Device d;
        for (unsigned frame = 0; frame < 20; ++frame) {
            Allocation batch[3];
            for (unsigned i = 0; i < width; ++i) batch[i] = take(d, example + (mixed ? frame % 4 * 4096 : 0));
            for (unsigned i = 0; i < width; ++i) free(&d, batch[i]);
        }
#ifdef EXACT
        const char *label = "exact";
        assert(d.calls == (mixed ? 20 : width));
        assert(d.peak == (mixed ? 4 * example + 6 * 4096 : width * example));
        assert(d.bytes == (mixed ? 3 * example + 6 * 4096 : width * example));
#elif defined(CANDIDATE)
        const char *label = "candidate";
        assert(d.calls == (width == 1 ? 1u : 22u));
        assert(d.peak == width * (32ull << 20));
        assert(d.bytes == (width == 1 ? 32ull : 64ull) << 20);
#else
        const char *label = "stock";
        assert(d.calls == 20 * width && d.peak == width * example + (mixed ? 3 * 4096 : 0) && !d.bytes);
#endif
        std::printf("whole-cache: %s width=%u mixed=%d calls=%u peak=%llu retained=%llu\n", label, width, mixed,
                    d.calls, (unsigned long long)d.peak, (unsigned long long)d.bytes);
#ifdef CANDIDATE
        trim(&d, std::chrono::steady_clock::now() + WholeCache::idle);
#endif
        assert(d.live.empty() && !d.bytes);
    }
#ifdef CANDIDATE
    Device d;
    d.jobs.submitted = 1;
    auto first = take(d);
    free(&d, first);
    auto second = take(d);
    assert(second.memory != first.memory);
    free(&d, second);
    drain(&d);
    assert(d.live.size() == 2 && d.wholeCache.pendingBytes == d.bytes);
#ifdef EXACT
    assert(d.bytes == 2 * example);
#else
    assert(d.bytes == WholeCache::budget);
#endif
    d.jobs.completed = 1;
    drain(&d);
    assert(!d.bytes && d.live.empty());
    std::puts("whole-cache: pending blocks excluded from reuse and drain until completion");
#endif
}
