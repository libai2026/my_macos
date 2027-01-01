// SPDX-License-Identifier: GPL-2.0-only
// Replay the decoder's real blocking decision on a virtual uptime clock.
#include "VideoStreamState.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>

namespace stream = sm8750video::stream;
struct Session {
    bool lock = false, stopping = false;
    int firstError = 0;
    unsigned native = 1, frame = 0;
    unsigned workerWakeups = 0, irqMissed = 0;
    stream::Ledger frames;
    stream::Guest guest;
    struct { uint64_t reply, deadline; } inputs[stream::Credits]{};
};
static unsigned polls, reports, waits;
static uint64_t due, selected, irqs;
static int outcome, pollResult;
static bool interrupt;
static void IOLockLock(bool &held) { assert(!held); held = true; }
static void IOLockUnlock(bool &held) { assert(held); held = false; }
static uint64_t sm8750_video_native_deadline_us(unsigned) { return due; }
static uint64_t sm8750_video_native_irq_count() { return irqs; }
static int sm8750_video_native_wait(unsigned, uint64_t deadline) {
    selected = deadline;
    ++waits;
    if (interrupt) ++irqs;
    return outcome;
}
static void IOLog(const char *, ...) { ++reports; }
static int sm8750_video_native_poll(unsigned, unsigned *) { ++polls; return pollResult; }
static void failure(Session *s, unsigned stage, int rc) {
    assert(stage == 70 && rc < 0);
    s->firstError = rc;
}

static void run(Session &state, uint64_t native, int result, bool irq = false, int error = 1) {
    Session *s = &state;
    const unsigned seen = 1;
    outcome = result;
    due = native;
    interrupt = irq;
    pollResult = error;
    waits = reports = polls = 0;
    selected = 0;
    do {
#include "wait.inc"
    } while (false);
    assert(!s->lock && reports == s->irqMissed);
}

static Session held() {
    Session s;
    for (unsigned i = 0; i < stream::PublishedWindow; ++i) assert(s.frames.accept(i + 1));
    const unsigned next = stream::PublishedWindow;
    assert(!s.frames.replyReady() && s.frames.accept(next + 1, 1, false));
    s.inputs[next] = {42, 900};
    return s;
}

int main() {
    for (int result : {2, 3}) {
        auto admission = held();
        run(admission, 5000000, result);
        std::fprintf(stderr, "decoder: wait=%d selected=%llu native=%llu polls=%u reports=%u\n",
                     result, (unsigned long long)selected, (unsigned long long)due, polls, reports);
        assert(selected == 900000 && polls == 1 && !reports && waits == 1);
        assert(admission.workerWakeups == unsigned(result == 2));
        Session sync;
        auto *frame = sync.frames.accept(1, 0, false);
        assert(frame);
        frame->completion.begin(0, 42, 0);
        run(sync, 9000000, result, false, -7);
        assert(selected == frame->completion.deadline * 1000 && !reports && polls == 1 && sync.firstError == -7);
        for (uint64_t native : {500000, 900000}) {
            auto first = held();
            run(first, native, result);
            assert(selected == native && reports == 1 && !polls);
        }
        Session guest;
        assert(guest.guest.begin(1, 1, 0));
        run(guest, 5000000, result);
        assert(selected == guest.guest.deadline * 1000 && !polls && !reports);
        Session idle;
        run(idle, UINT64_MAX, result);
        assert(selected == UINT64_MAX && !polls && !reports);
        Session arrived;
        run(arrived, 1000, result, true);
        assert(!reports && !polls);
    }
    for (int result : {0, 1}) {
        auto s = held();
        run(s, 5000000, result);
        assert(!reports && !polls && s.workerWakeups == unsigned(result));
    }
    Session stopped;
    stopped.stopping = true;
    run(stopped, 5000000, 2);
    assert(!waits && !polls && !reports);
    std::puts("decoder: admission, sync, native, tie, guest, idle, IRQ and stop passed");
}
