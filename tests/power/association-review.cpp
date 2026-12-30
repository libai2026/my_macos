// SPDX-License-Identifier: GPL-2.0-only
// A logical clock, no callback execution time or kernel scheduling delays.
#include "WifiApple80211.h"
#include <cassert>
#include <cstdio>

int main()
{
#ifdef CANDIDATE
    using namespace sm8750wifi::a80211;
    State state{};
    ScanEnds scans{};
    AssociationPoll poll;
    state.power = state.association.associated = state.association.authorized = true;
    scanListChanged(scans, 1);
    auto next = [&] { return poll.next(state, scans, true, true); };
    unsigned interval = AssociationPoll::activeMs;
#else
#include "interval.inc"
    auto next = [] { return kAssociationTickMs; };
    unsigned interval = kAssociationTickMs;
#endif
    unsigned count = 0;
    for (unsigned now = interval; now <= 60000; now += interval) {
        ++count;
        interval = next();
        assert(interval > 0);
    }
    // A passive link change 1 ms after a poll has no early callback.
    std::printf("quiet checks in 60 s: %u, passive wait at +1 ms: %u ms\n", count, interval - 1);
#ifdef CANDIDATE
    assert(count == 34 && interval == 2000);
    // Activity may shorten a pending call, never postpone an imminent one.
    for (unsigned elapsed = 0; elapsed < interval; ++elapsed) {
        auto pending = poll;
        pending.deadline = interval;
        const unsigned earlier = elapsed + AssociationPoll::activeMs;
        assert(pending.activity(earlier) == (earlier < interval));
        assert(!pending.activity(earlier));
        assert(pending.next(state, scans, true, true) == 250);
    }
    // Cached requests owe no completion. Two live scans can straddle
    // serial rollover while the first one's completion is still due.
    scanEndOwed(scans, kScanEndHeld, 17);
    assert(next() == 2000);
    poll.deadline = interval;
    scanEndOwed(scans, kScanEndRadio, UINT32_MAX);
    assert(poll.activity(250));
    scanEndOwed(scans, kScanEndRadio, 0);
    assert(!poll.activity(251));
    assert(scanEndsFromRadio(scans, 1) == 0);
    assert(scanEndsFromRadio(scans, UINT32_MAX) == 1);
    assert(scanEndsFromRadio(scans, UINT32_MAX) == 0);
    for (unsigned i = 0; i < 10; ++i) assert(next() == 250);
    assert(scanEndsFromRadio(scans, 0) == 1);
    assert(scanEndsFromRadio(scans, 0) == 0);
    assert(!poll.activity(250));
    for (unsigned i = 0; i < 4; ++i) assert(next() == 250);
    assert(next() == 2000);
    // Repeated link changes at each tick keep the active interval.
    for (unsigned i = 0; i < 240; ++i) {
        poll.activity(250);
        assert(next() == 250);
    }
    state.association.authorized = false;
    for (unsigned i = 0; i < 10; ++i) assert(next() == 250);
#else
    assert(count == 240 && interval == 250);
#endif
}
