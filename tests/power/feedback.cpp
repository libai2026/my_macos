// SPDX-License-Identifier: GPL-2.0-only
#include <cassert>
#include <cstdio>
#include <functional>

struct IOSimpleLock {};
using IOInterruptState = bool;
static IOSimpleLock *held, *expected;
static unsigned reads, deferred, acquisitions;
static std::function<void()> submit;

static void afterRead()
{
    ++reads;
    if (held == expected) ++deferred;
    else submit();
}

static bool IOSimpleLockLockDisableInterrupt(IOSimpleLock *lock)
{
    assert(!held && lock == expected);
    ++acquisitions;
    held = lock;
    return true;
}

static void IOSimpleLockUnlockEnableInterrupt(IOSimpleLock *lock, bool state)
{
    assert(held == lock && state);
    held = nullptr;
    if (deferred) submit();
}

#include "guard.inc"
#include "Governor.h"
using namespace sm8750thermal;

enum Path { Fast, Mailbox, ReadOnly, NoFastSet };
enum Action { Hold, Raise, Limited, Clamp, FailSet };

static void sample(unsigned d, unsigned initial, int feedback, unsigned writes,
                   Path path = Fast, Action action = Hold)
{
    scmi::Domain dom{};
    dom.canSet = path != ReadOnly;
    dom.count = 2;
    dom.levels[0].key = 12;
    dom.levels[1].key = 23;
    dom.levels[0].khz = 100;
    dom.levels[1].khz = 200;
    const bool critical = action == Clamp;
    const unsigned ceiling = critical ? 0 : 1, thermalCeilingLevel = ceiling, cap = 0;
    const unsigned reqKhz = action == Raise || action == Limited ? 200 : dom.levels[initial].khz;
    const int effectiveMode = 2;
    const uint64_t now = 10;
    auto mach_absolute_time = [&] { return now; };
    int applied[2]{};
    applied[d] = action == FailSet ? -1 : int(ceiling);
    unsigned frequency = 0;
    auto setFrequency = [&](unsigned domain, unsigned khz) { assert(domain == d); frequency = khz; };
    IOSimpleLock locks[2];
    struct {
        scmi::FastChannel fcSet[2]{};
        IOSimpleLock *fcLock[2];
        uint64_t levelChanges[2]{};
    } schedState{};
    schedState.fcLock[d] = expected = &locks[d];
    uint32_t input = feedback < 0 ? 999 : dom.levels[feedback].key;
    uint32_t output = dom.levels[initial].key;
    const bool mapped = path == Fast || path == Mailbox;
    if (mapped) schedState.fcSet[d].chan = &output;
    scmi::FastChannel fcGet[2]{};
    if (path != Mailbox) fcGet[d].chan = &input;
    governor::SchedutilDomain ds{};
    ds.maxLevel = ceiling;
    ds.nextLevel = initial;
    if (action == Limited) {
        ds.lastUpdate = now - 1;
        ds.rateLimitAbs = 2;
    }
    unsigned commits = 0;
    acquisitions = reads = deferred = 0;
    submit = [&] {
        assert(!held);
        for (unsigned n = 0; n < writes; ++n) {
            unsigned next = 1 - ds.nextLevel;
            assert(ds.commitFast(schedState.fcSet[d], dom, next, [&] { return now + commits + 1; }) == int(next));
            ++commits;
        }
    };

    // A mailbox can wait and admit a new target while the message is in flight.
    uint32_t regs[16]{};
    regs[scmi::kChanStatus / 4] = scmi::kStatusFree;
    scmi::Channel channel{};
    channel.io = {regs,
        [](void *p, uint32_t off) { assert(!held); return static_cast<uint32_t *>(p)[off / 4]; },
        [](void *p, uint32_t off, uint32_t val) { assert(!held); static_cast<uint32_t *>(p)[off / 4] = val; },
        nullptr, nullptr, nullptr};
    regs[15] = input;
    regs[14] = action == FailSet ? uint32_t(-3) : 0;
    channel.io.ring = [](void *p) {
        auto r = static_cast<uint32_t *>(p);
        const bool setting = (r[scmi::kHeader / 4] & 255) == scmi::kLevelSet;
        if (!setting) submit();
        r[scmi::kChanStatus / 4] = scmi::kStatusFree;
        r[scmi::kLength / 4] = 12;
        r[scmi::kPayload / 4] = setting ? r[14] : 0;
        r[scmi::kPayload / 4 + 1] = r[15];
    };
    channel.io.nowUs = [](void *) -> uint64_t { assert(!held); return 0; };
    channel.io.pause = [](void *, uint32_t) { assert(false); };
    int residencyLevel[2]{};
    uint64_t residencyStamp[2]{}, residency[2][2]{}, boostSamples[2]{};
    const int expectedStatus = action == FailSet ? -3 : (feedback < 0 ? -2 : 0);
    [&] {
#include "sample.inc"
        assert(!critical && !held);
        const unsigned wanted = path == Fast ? (action == Raise ? 1 : initial)
            : path == Mailbox ? ds.nextLevel : ceiling;
        assert(status == expectedStatus && current == feedback);
        assert(residencyLevel[d] == (status ? -1 : feedback));
        if (publishedTarget != wanted)
            std::fprintf(stderr, "feedback: domain %u got target %u, expected %u at GET\n", d, publishedTarget, wanted);
        assert(publishedTarget == wanted);
        assert(boostSamples[d] == unsigned(!status && feedback == 1 && wanted == 1));
    }();
    submit = {};
    assert(!held && commits == writes && reads == unsigned(!critical && path != Mailbox));
    assert(channel.messages == unsigned(path == Mailbox || action == FailSet));
    assert(residencyStamp[d] == (critical ? 0 : now) && residency[d][0] == residencyStamp[d]);
    assert(frequency == (critical ? 100u : action == Raise ? 200u : 0u));
    assert(acquisitions == unsigned(mapped));
    assert(deferred == unsigned(path == Fast && !critical));
}

int main()
{
    for (unsigned d = 0; d < 2; ++d) {
        sample(d, 0, 0, 1);
        sample(d, 0, 0, 2);
        sample(d, 1, 0, 0);
        sample(d, 0, 1, 1);
        sample(d, 1, 1, 1);
        sample(d, 0, -1, 1);
        sample(d, 0, 1, 1, Mailbox);
        sample(d, 0, -1, 0, Mailbox);
        sample(d, 0, 0, 0, ReadOnly);
        sample(d, 0, 1, 0, NoFastSet);
        sample(d, 0, -1, 0, NoFastSet, FailSet);
        sample(d, 0, 0, 1, Fast, Raise);
        sample(d, 0, 0, 0, Fast, Limited);
        sample(d, 1, 1, 0, Fast, Clamp);
    }
    std::puts("feedback: 2 domains x 14 cases, paired GET, single guard, clamp and mailbox passed");
}
