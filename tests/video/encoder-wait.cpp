// SPDX-License-Identifier: GPL-2.0-only
// Drive the real encoder loop on a virtual uptime clock. No firmware or device.
#include <cassert>
#include <cstdio>
#include "EncHostFixture.h"

static uint64_t ms, writableAt, nativeDue;
static unsigned generation, polls, waits;
static void (*afterUnlock)();
static void unlock(IOLock *lock) {
    IOLockUnlock(lock);
    if (afterUnlock) {
        auto fn = afterUnlock;
        afterUnlock = nullptr;
        fn();
    }
}
static void uptime(uint64_t *ticks) { *ticks = ms * 1000000; }
static void sleepMs(uint32_t delay) { ms += delay; }

#define clock_get_uptime uptime
#define IOSleep sleepMs
#define IOLockUnlock unlock
#include "vt/Sm8750VideoVTEncHost.cpp"
#undef IOLockUnlock
#undef IOSleep
#undef clock_get_uptime

static EncHostSession session;
static IOLock lock;
static uint64_t lastWait;
extern "C" uint32_t sm8750_video_native_event_seq() { return generation; }
extern "C" void sm8750_video_native_wake() { ++generation; }
extern "C" int sm8750_video_native_enc_poll(uint32_t, sm8750video::native::EncOutput *out) {
    assert(!out);
    ++polls;
    return ms * 1000 >= nativeDue ? -7 : 1;
}
extern "C" uint64_t sm8750_video_native_enc_deadline_us(uint32_t) { return nativeDue; }
extern "C" int sm8750_video_native_wait(uint32_t seen, uint64_t deadline) {
    if (seen != generation) return 0;
    assert(!waits && deadline > ms * 1000 && deadline < UINT64_MAX);
    ++waits;
    lastWait = deadline;
    ms = deadline / 1000;
    return 2;
}

static constexpr uint64_t start = 7000;
static void begin(uint32_t type) {
    ms = start;
    session = EncHostSession{};
    session.lock = &lock;
    session.nativePrepared = true;
    session.cb.send = [](void *, const uint8_t *, uint32_t) { return ms >= writableAt; };
    nativeDue = UINT64_MAX;
    polls = waits = lastWait = 0;
    assert(session.guest.begin(42, type, ms));
}
static void accept() {
    IOLockLock(&lock);
    assert(!session.guest.expired(ms));
    assert(session.guest.reply(42, cc("Eemt")));
    session.guestReplyErr = -19;
    IOLockUnlock(&lock);
    sm8750_video_native_wake();
    ms += 2; // The worker runs again after the deadline.
}

int main() {
    std::setbuf(stdout, nullptr);
    int error = 0;
    for (auto type : {cc("Efds"), cc("Eemt")}) {
        begin(type);
        const auto due = session.guest.deadline;
        writableAt = start + 1500;
        assert(sendWithBackpressure(&session, session.chunkBuf, 1));
        assert(!waitGuestReply(&session, 42, type, error));
        std::printf("encoder-reply: send=1500ms wait=%llums\n", (unsigned long long)(ms - writableAt));
        assert(lastWait == due * 1000 && waits == 1 && polls == 1);
        begin(type);
        ms = session.guest.deadline;
        assert(!waitGuestReply(&session, 42, type, error) && !waits && !polls);
    }
    begin(cc("Eemt"));
    nativeDue = (start + 300) * 1000;
    assert(!waitGuestReply(&session, 42, cc("Eemt"), error));
    assert(waits == 1 && lastWait == nativeDue && polls == 2 && session.firstError == -7);
    begin(cc("Efds"));
    session.invalidating = true;
    assert(!waitGuestReply(&session, 42, cc("Efds"), error) && !polls && !waits);
    for (bool race : {false, true}) {
        begin(cc("Eemt"));
        ms = session.guest.deadline - 1;
        if (race) afterUnlock = accept;
        else accept();
        error = 0;
        assert(waitGuestReply(&session, 42, cc("Eemt"), error) && error == -19);
        assert(!waits && !session.guest.type && !afterUnlock);
    }
    std::puts("encoder-reply: expiry, firmware error, invalidate and accepted replies passed");
}
