// SPDX-License-Identifier: GPL-2.0-only
#include <cassert>
#include <cstdio>
#include <functional>

struct IOSimpleLock {};
using IOInterruptState = bool;
static IOSimpleLock *held, *expected;
static unsigned reads, deferred;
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

static void sample(unsigned d, unsigned initial, int feedback, unsigned writes,
                   Path path = Fast, int status = 0)
{
    scmi::Domain dom{};
    dom.canSet = path != ReadOnly;
    dom.count = 2;
    dom.levels[0].key = 12;
    dom.levels[1].key = 23;
    const unsigned ceiling = 1;
    IOSimpleLock locks[2];
    struct {
        scmi::FastChannel fcSet[2]{};
        IOSimpleLock *fcLock[2];
    } schedState{};
    schedState.fcLock[d] = expected = &locks[d];
    uint32_t input = feedback < 0 ? 999 : dom.levels[feedback].key;
    uint32_t output = dom.levels[initial].key;
    if (path != NoFastSet) schedState.fcSet[d].chan = &output;
    scmi::FastChannel fcGet[2]{};
    if (path != Mailbox) fcGet[d].chan = &input;
    governor::SchedutilDomain ds{};
    ds.maxLevel = ceiling;
    ds.nextLevel = initial;
    unsigned commits = 0;
    reads = deferred = 0;
    submit = [&] {
        assert(!held);
        for (unsigned n = 0; n < writes; ++n) {
            unsigned next = 1 - ds.nextLevel;
            assert(ds.commitFast(schedState.fcSet[d], dom, next, [&] { return commits + 1; }) == int(next));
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
    channel.io.ring = [](void *p) {
        submit();
        auto r = static_cast<uint32_t *>(p);
        r[scmi::kChanStatus / 4] = scmi::kStatusFree;
        r[scmi::kLength / 4] = 12;
        r[scmi::kPayload / 4] = 0;
        r[scmi::kPayload / 4 + 1] = r[15];
    };
    channel.io.nowUs = [](void *) -> uint64_t { assert(!held); return 0; };
    channel.io.pause = [](void *, uint32_t) { assert(false); };
    int residencyLevel[2]{};
    unsigned boostSamples[2]{};
    const int expectedStatus = status ? status : (feedback < 0 ? -2 : 0);
#include "sample.inc"
    submit = {};
    const unsigned wanted = path == Fast ? initial : path == Mailbox ? ds.nextLevel : ceiling;
    assert(!held && commits == writes && reads == unsigned(path != Mailbox));
    assert(channel.messages == unsigned(path == Mailbox));
    assert(status == expectedStatus && current == feedback);
    assert(residencyLevel[d] == (status ? -1 : feedback));
    if (publishedTarget != wanted)
        std::fprintf(stderr, "feedback: domain %u got target %u, expected %u at GET\n", d, publishedTarget, wanted);
    assert(publishedTarget == wanted);
    assert(boostSamples[d] == unsigned(!status && feedback == 1 && wanted == 1));
    if (path == Fast && writes) assert(deferred == 1);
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
        sample(d, 0, -1, 0, NoFastSet, -3);
    }
    std::puts("feedback: both domains, A-B-A, lag, boost, invalid keys and mailbox passed");
}
