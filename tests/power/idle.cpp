// SPDX-License-Identifier: GPL-2.0-only
// Deterministic callback order, with microseconds as virtual clock ticks.
#include "ErhaiPumpCpuHold.h"
#include "UfsCpuQos.h"
#include "sm8750_s2idle_policy.h"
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
    void boostPrime() { assert(false); } // This fixture submits only on Perf.
    bool wanted() const { return true; }
    void arm(uint64_t delay) { assert(delay); deadline = time + delay; }
    void cancel() { deadline = 0; }
    void lock() { assert(!locked); locked = true; }
    void unlock() { assert(locked); locked = false; }
};

// Use the kernel's level selectors with one microsecond per tick. The last
// idle CPU has enough time to let the entire domain enter ss3 unless noted.
void expectLevel(const sm8750_pm_state *table, int expected, unsigned reads,
                 bool reserved = true, uint64_t deadline = 20000, int max = 3) {
    uint64_t residency[SM8750_PM_LEVELS];
    uint8_t disabled[SM8750_PM_LEVELS]{};
    for (int i = 0; i < SM8750_PM_LEVELS; ++i) residency[i] = table[i].residency_us;
    sm8750_pm_pick pick{};
    pick.table = table;
    pick.residency = residency;
    pick.disabled = disabled;
    pick.max = max;
    pick.until = pick.cluster_until = pick.all_until = deadline;
    pick.latency_us = sm8750_latency_us;
    pick.cluster_mask = table == sm8750_pm_states_e ? 0x3f : 0xc0;
    pick.idle = pick.all_mask = 0xff;
    struct Island { bool reserved; unsigned reads; } island{reserved, 0};
    auto probe = [](void *data) {
        auto &state = *static_cast<Island *>(data);
        ++state.reads;
        return state.reserved;
    };
    uint32_t param = 0;
    int level = sm8750_pm_pick_cpu(&pick);
    if (level) level = max >= 3 ? sm8750_pm_pick_domain_island(&pick, &param, probe, &island)
                                : sm8750_pm_pick_domain(&pick, &param);
    assert(level == expected && param == table[expected].param && island.reads == reads);
}

void expectLimit(uint32_t expected, unsigned count) {
    unsigned active = 0;
    for (auto slot : sm8750_latency_slot) active += slot != 0;
    assert(!kernelLocked && sm8750_latency_us == expected && active == count);
    for (auto table : {sm8750_pm_states_e, sm8750_pm_states_p}) {
        if (expected == 44 || expected == 1) expectLevel(table, 0, 0);
        if (expected == UINT32_MAX) expectLevel(table, 3, 1);
    }
}

void boundaries() {
    ClockPort port;
    for (auto table : {sm8750_pm_states_e, sm8750_pm_states_p}) {
        for (int level = 1; level <= 3; ++level) {
            int handle = port.hold(table[level].exit_us - 1);
            expectLevel(table, level - 1, 0);
            port.release(handle);
            handle = port.hold(table[level].exit_us);
            expectLevel(table, level, level == 3);
            port.release(handle);
            expectLevel(table, level - 1, 0, true, table[level].residency_us - 1);
            expectLevel(table, level, level == 3, true, table[level].residency_us);
        }
        expectLevel(table, 2, 1, false); // Missing LLCC reservation.
        expectLevel(table, 2, 0, true, 20000, 2); // Ordinary idle cap.
    }
    expectLimit(UINT32_MAX, 0);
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
    ufsCpuQosBegin(port, ufs, false);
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
    ufsCpuQosBegin(port, ufs, false);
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
    ufsCpuQosBegin(port, ufs, false);
    pump.sync(port, true);
    ufsCpuQosEnd(port, ufs);
    assert(!pump.active() && ufs.handle < 0 && !port.deadline);
    expectLimit(129, SM8750_LATENCY_SLOTS);
    expectLevel(sm8750_pm_states_e, 1, 0);
    expectLevel(sm8750_pm_states_p, 0, 0);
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
    boundaries();
    std::puts("idle: E/P latency, residency and LLCC boundaries passed");
    std::puts("idle: 8 UFS/pump orderings, nested latency and slot exhaustion passed");
}
