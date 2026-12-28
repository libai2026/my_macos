// SPDX-License-Identifier: GPL-2.0-only
// Deterministic callback order, with microseconds as virtual clock ticks.
#include "ErhaiPumpCpuHold.h"
#include "UfsCpuQos.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>

namespace {
bool kernelLocked;
uint32_t sm8750_latency_us = UINT32_MAX;
#define simple_lock(...) do { assert(!kernelLocked); kernelLocked = true; } while (0)
#define simple_unlock(...) do { assert(kernelLocked); kernelLocked = false; } while (0)
#define os_atomic_store(ptr, value, order) do { assert(kernelLocked); *(ptr) = (value); } while (0)
#include "latency.inc"
#undef simple_lock
#undef simple_unlock
#undef os_atomic_store

using erhaipower::PumpStatus;
using erhaipower::PumpWant;
using erhaipump::CpuLatencyHold;

struct ClockPort {
    uint64_t time = 0, deadline = 0;
    bool locked = false;
    int hold(uint32_t limit) { return sm8750_cpuidle_latency_hold(limit); }
    void release(int handle) { sm8750_cpuidle_latency_release(handle); }
    uint64_t now() const { return time; }
    uint64_t ticks(uint32_t us) const { return us; }
    bool wanted() const { return true; }
    void arm(uint64_t delay) { assert(delay); deadline = time + delay; }
    void cancel() { deadline = 0; }
    void lock() { assert(!locked); locked = true; }
    void unlock() { assert(locked); locked = false; }
};

void expectLimit(uint32_t expected, unsigned count) {
    unsigned active = 0;
    for (auto slot : sm8750_latency_slot) active += slot != 0;
    assert(!kernelLocked && sm8750_latency_us == expected && active == count);
}

void overlap(bool pumpFirst, bool releasePumpFirst, bool sleep) {
    ClockPort port;
    UfsCpuQos ufs;
    CpuLatencyHold pump;
    PumpStatus state{};
    auto setPump = [&](PumpStatus::End end) {
        state.end = end;
        pump.sync(port, CpuLatencyHold::shouldHold(true, false, state, PumpWant::Svooc));
    };
    if (pumpFirst) setPump(PumpStatus::Running);
    ufsCpuQosBegin(port, ufs);
    if (!pumpFirst) setPump(PumpStatus::Running);
    assert(pump.active() && ufs.handle >= 0 && pump.handle != ufs.handle);
    expectLimit(44, 2);
    // Simulate the tighter request in Sm8750ScmLock.h while both are live.
    int scm = port.hold(1);
    expectLimit(1, 3);
    port.release(scm);
    expectLimit(44, 2);

    port.time = 1500;
    ufsCpuQosEnd(port, ufs);
    assert(port.deadline == 11500);
    // Another burst ends 2 ms later, before the first timer fires.
    port.time += 2000;
    ufsCpuQosBegin(port, ufs);
    ufsCpuQosEnd(port, ufs);
    assert(port.deadline == 11500 && ufs.holds == 1);
    port.time = port.deadline;
    port.deadline = 0;
    ufsCpuQosTimer(port, ufs);
    assert(port.deadline == 13500 && ufs.releases == 0);
    if (releasePumpFirst) setPump(PumpStatus::Tail);
    expectLimit(44, releasePumpFirst ? 1 : 2);

    if (sleep) {
        ufsCpuQosQuiesce(port, ufs);
        assert(port.deadline == 0);
        ufsCpuQosTimer(port, ufs); // a previously dispatched callback
        ufsCpuQosResume(port, ufs);
    } else {
        port.time = port.deadline;
        port.deadline = 0;
        ufsCpuQosTimer(port, ufs);
    }
    assert(!port.locked && !port.deadline && !ufs.armed && ufs.handle < 0);
    assert(ufs.releases == 1 && ufs.heldTicks == (sleep ? 11500 : 13500));
    if (!releasePumpFirst) {
        expectLimit(44, 1);
        setPump(PumpStatus::Tail);
    }
    assert(pump.holds == 1 && pump.releases == 1);
    expectLimit(UINT32_MAX, 0);
}

void fullTable() {
    ClockPort port;
    UfsCpuQos ufs;
    CpuLatencyHold pump;
    int holds[SM8750_LATENCY_SLOTS];
    for (auto &handle : holds) handle = port.hold(129);
    ufsCpuQosBegin(port, ufs);
    pump.sync(port, true);
    ufsCpuQosEnd(port, ufs);
    assert(!pump.active() && ufs.handle < 0 && !port.deadline);
    expectLimit(129, SM8750_LATENCY_SLOTS);
    for (auto handle : holds) port.release(handle);
    expectLimit(UINT32_MAX, 0);
    pump.sync(port, true);
    expectLimit(44, 1);
    pump.release(port);
    expectLimit(UINT32_MAX, 0);
}
} // namespace

int main() {
    for (bool pumpFirst : {false, true})
        for (bool releaseFirst : {false, true})
            for (bool sleep : {false, true})
                overlap(pumpFirst, releaseFirst, sleep);
    fullTable();
    std::puts("idle: 8 UFS/pump orderings, nested latency and slot exhaustion passed");
}
