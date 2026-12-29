// SPDX-License-Identifier: GPL-2.0-only
// Run the service callbacks on the upstream Iris model with a virtual timer.
#define main upstream_bringup_tests
#include "tests/bringup_host.cpp"
#undef main

static Run model(6);
static auto &gBringup = *model.b;
static struct { unsigned level = 6, mmcxFloor = 0; } gArgs;
static struct { uint32_t watchdog; } gIrisIrq;
static bool locked, masked, latch;
static uint64_t ticks, due;
using thread_call_t = bool;
using thread_call_param_t = void *;
constexpr int kMillisecondScale = 1;
static uint64_t mach_absolute_time() { return ticks; }
static void clock_interval_to_deadline(unsigned ms, int scale, uint64_t *d) {
    CHECK(locked && scale == kMillisecondScale);
    *d = ticks + ms;
}
static void thread_call_enter_delayed(bool call, uint64_t d) { CHECK(call && locked); due = d; }
static void thread_call_cancel(bool call) { CHECK(call && locked); due = 0; }
static bool *gCoreLock = &locked;
static void IOLockLock(bool *l) { CHECK(!*l); *l = true; }
static void IOLockUnlock(bool *l) { CHECK(*l); *l = false; }
struct CoreHold {
    CoreHold() { IOLockLock(gCoreLock); }
    ~CoreHold() { IOLockUnlock(gCoreLock); }
};
static void irisIrqDisable(Bringup<Model> &) {
    CHECK(locked);
    masked = true;
    if (latch) gIrisIrq.watchdog = 8;
}
static void irisIrqEnable() { CHECK(locked && gBringup.domainPowerReady()); masked = false; }
void cancelIdle();
static bool restartCore(int rc) {
    CHECK(locked && masked && rc == kErrWatchdog);
    cancelIdle();
    return !gBringup.teardown();
}
static void nativeStartTrace(Bringup<Model> &, uint32_t, bool, int) {}
static void note(const char *, ...) {}
static void freeZeroCopyPin(void *) { CHECK(false); }
using IOReturn = int;
struct IOService {};
struct Sm8750Video { IOReturn setPowerState(unsigned long, IOService *); };
namespace sm8750power { constexpr int kOff = 0, kAckNow = 0; }
#include "service.inc"

static void fire(uint64_t when) {
    if (due == when) due = 0;
    ticks = when;
    idleVideo(nullptr, nullptr);
    CHECK(!locked);
}

static void checkVideoRequests(bool active) {
    const auto &votes = gBringup.votes.mm;
    CHECK(votes.words == model.m->mmWords());
    for (unsigned resource : {SM8750_MM_MXC, SM8750_MM_MMCX, SM8750_MM_MM1})
        CHECK((sm8750_mm_need(&votes, resource, SM8750_MM_VIDEO) != 0) == active);
}

static void checkVideoOff() {
    const auto &m = *model.m;
    // The display still needs MMCX. Check the video client's requests separately.
    CHECK(m.mxc == 0 && m.mmcx == kMmcxNomL1 && m.mm1 == kBcmMm1Off);
    checkVideoRequests(false);
}

int main() {
    auto &b = gBringup;
    auto &m = *model.m;
    Sm8750Video service;
    Lease first, other, rejected;
    CHECK(first.layout.initCodec(caps::CodecId::Avc, 3840, 2160, 8));
    CHECK(other.layout.initCodec(caps::CodecId::Avc, 640, 368, 8));
    // Both decoders start with provisional demand, before their first measured window.
    first.demand.mbpf = vload::mbpf(3840, 2160);
    other.demand.mbpf = vload::mbpf(640, 368);
    first.demand.decoder = other.demand.decoder = true;
    first.demand.fps = other.demand.fps = vload::kMaximumFps;
    gIdleCall = true;
    CHECK(model.go() == kOk);
    {
        CoreHold hold;
        CHECK(!bringUp(first, 1) && !bringUp(other, 2));
        CHECK(b.pst.oppIndex == kVideoOppCount - 1 && m.mxc > kMxcSvs && m.mm1 == kBcmMm1On);
        CHECK(!releaseLease(first) && !due && b.leaseCount() == 1);
        CHECK(other.admitted && b.budget.cycles() == other.demand.cycles());
        CHECK(b.pst.oppIndex == 0 && b.pst.railOppIndex == 0 && m.pllActiveL == kPllConfigL);
        CHECK(m.mxc == kMxcSvs && m.mmcx == kMmcxNomL1 && m.mm1 == kBcmMm1On);
        checkVideoRequests(true);
        CHECK(!releaseLease(other) && due == kIdleCollapseMs);
    }
    const auto old = due;
    ticks = old - 1;
    {
        CoreHold hold;
        CHECK(!bringUp(first, 3) && !due && !b.idleDeadline);
        CHECK(!releaseLease(first) && due == ticks + kIdleCollapseMs);
    }
    fire(old);
    CHECK(b.pst.on && !masked && due > ticks);
    {
        CoreHold hold;
        const auto before = due;
        CHECK(!releaseLease(rejected) && due == before);
    }
    m.fw.wfi = m.fw.idle = m.fw.pcReady = false;
    const auto started = m.nowUs();
    fire(due);
    CHECK(m.nowUs() == started && !masked && b.pst.on && due == ticks + kIdleCollapseMs);
    checkVideoRequests(true);
    service.setPowerState(sm8750power::kOff, nullptr);
    CHECK(!due && gSystemSleeping && !masked && b.pst.on);
    fire(ticks + kIdleCollapseMs);
    CHECK(!due && b.pst.on);
    service.setPowerState(1, nullptr);
    CHECK(!gSystemSleeping && due == ticks + kIdleCollapseMs);
    m.fw.wfi = m.fw.idle = true;
    fire(due);
    CHECK(!due && masked && b.residentCollapsed && m.allOff() && b.rep.collapses == 1);
    checkVideoOff();
    service.setPowerState(sm8750power::kOff, nullptr);
    service.setPowerState(1, nullptr);
    CHECK(!due && b.residentCollapsed && m.allOff());
    {
        CoreHold hold;
        CHECK(!bringUp(first, 4) && !masked && b.pst.on && !b.residentCollapsed);
        CHECK(b.pst.oppIndex == kVideoOppCount - 1 && m.mxc > kMxcSvs && m.mm1 == kBcmMm1On);
        CHECK(!releaseLease(first) && due == ticks + kIdleCollapseMs);
    }
    latch = true;
    fire(due);
    CHECK(!b.firstHfi && m.allOff() && masked && !due && !locked && m.violations.empty());
    checkVideoOff();
    std::printf("video-idle: downclock, release votes, reopen, busy, sleep, resume, watchdog failures=%d\n", failures);
    return failures != 0;
}
