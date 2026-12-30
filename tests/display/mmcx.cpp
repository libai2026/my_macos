// SPDX-License-Identifier: GPL-2.0-only
#include "Sm8750MmVotes.h"
#include <algorithm>
#include <cassert>
#include <cstdio>

static uint32_t sm8750_mm_votes[SM8750_MM_WORDS], sm8750_mm_votes_owner;
static Sm8750MmVotes gColdVotes;
static unsigned sleeps, delays, releaseAt, sends;
static bool failSend;
static void waitTick(unsigned ticks)
{
    assert(sm8750_mm_votes_owner == Sm8750MmTagVideo);
    if (ticks == releaseAt) sm8750_mm_votes_owner = 0;
}
[[maybe_unused]] static void IOSleep(uint32_t ms) { assert(ms == 1); waitTick(++sleeps); }
static void IODelay(uint32_t us) { assert(us == 1000); waitTick(++delays); }
#include "defs.inc"

static const Sm8750MmVotesOps gColdMmOps = {
    nullptr,
    [](void *, unsigned r) -> uint32_t { assert(r == SM8750_MM_MMCX); return 0x100; },
    [](void *, unsigned r, uint32_t vote, uint32_t *level) {
        assert(r == SM8750_MM_MMCX && vote == kMmcxNeed);
        *level = 2;
        return 0;
    },
    [](void *, const Sm8750MmCmd *cmd, unsigned count) {
        assert(sm8750_mm_votes_owner == kMmTagDisplay && count == 1);
        assert(cmd->addr == 0x100 && cmd->data == 2);
        ++sends;
        return failSend ? -1 : 0;
    },
    coldMmSleep, nullptr
};
static void note(const char *, ...) {}

static void start(unsigned ticks, bool cached = false, bool fail = false)
{
    std::fill_n(sm8750_mm_votes, SM8750_MM_WORDS, 0);
    gColdVotes = {};
    sm8750_mm_votes_owner = ticks ? uint32_t(Sm8750MmTagVideo) : 0;
    releaseAt = ticks;
    delays = sleeps = sends = 0;
    failSend = fail;
    auto &valid = sm8750_mm_votes[SM8750_MM_SENT_VALID];
    auto &sent = sm8750_mm_votes[sm8750_mm_sent_index(SM8750_MM_MMCX)];
    if (cached || fail) {
        valid = 1u << SM8750_MM_MMCX;
        sent = cached ? 2 : 1;
    }
    const char *why = nullptr;
    {
#include "start.inc"
    }
    const bool timeout = ticks > Sm8750MmDefaultBoundMs;
    assert(bool(why) == (timeout || fail));
    assert(delays == 0 && sleeps == std::min(ticks, unsigned(Sm8750MmDefaultBoundMs)));
    assert(sends == unsigned(!timeout && !cached));
    assert(sm8750_mm_votes_owner == (timeout ? uint32_t(Sm8750MmTagVideo) : 0));
    assert(sm8750_mm_need(&gColdVotes, SM8750_MM_MMCX, SM8750_MM_DISPLAY) == (why ? 0 : kMmcxNeed));
    assert(valid == (timeout ? 0u : 1u << SM8750_MM_MMCX));
    assert(sent == (timeout ? 0u : fail ? 1u : 2u));
    // Simulate the next platform lock request. No blocking sleep in this context.
    sm8750_mm_votes_owner = Sm8750MmTagVideo;
    const auto previous = sleeps;
    releaseAt = 101;
    assert(sm8750_mm_lock(&gColdVotes) == Sm8750MmBusy);
    assert(delays == 100 && sleeps == previous && sm8750_mm_votes_owner == Sm8750MmTagVideo);
}

int main()
{
    for (unsigned ticks : {0u, 101u, 100u, 5000u, 5001u}) start(ticks);
    start(101, true);
    start(101, false, true);
    std::puts("mmcx: 5 startup boundaries, cached vote, failed send and 100 platform delays passed");
}
