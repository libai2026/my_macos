// SPDX-License-Identifier: GPL-2.0-only
// Join the real UFS vote path to the existing host SCMI and scheduler fixtures.
#define main thermalTests
#include "tests/envelope_governor.cpp"
#undef main
#include "qos.h"
#include <functional>
#include <thread>
#include <utility>

using namespace registered_callbacks;
#include "callbacks.inc"

static std::mutex qosLock;
static auto *gCpuQosLock = &qosLock;
static UfsCpuQos gCpuQos;
struct Port {
    bool available = true, interrupt = true, held = false;
    unsigned bandwidthVotes = 0;
    std::function<void()> onLock, onGive;
    void lock() {
        if (auto run = std::exchange(onLock, nullptr)) run();
        qosLock.lock();
        held = true;
    }
    void unlock() { held = false; qosLock.unlock(); }
    void beforeGive() { if (auto run = std::exchange(onGive, nullptr)) run(); }
    uint64_t now() const { return clockNow; }
    uint64_t ticks(uint32_t us) const { return us; }
    bool wanted() const { return interrupt; }
    void arm(uint64_t) {}
    void cancel() {}
    int sm8750_cpuidle_latency_hold(uint32_t limit) {
        CHECK(held && limit == kUfsCpuQosLimitUs);
        return available ? 1 : -1;
    }
    void sm8750_cpuidle_latency_release(int handle) { CHECK(held && handle == 1); }
    static constexpr unsigned kUfsMemoryKbps = 1; // token only, no bandwidth model
    void sm8750_bandwidth(unsigned user, unsigned avg, unsigned peak) {
        CHECK(held && user == SM8750_BANDWIDTH_STORAGE && !avg);
        CHECK(peak ? !bandwidthVotes : bandwidthVotes == 1);
        bandwidthVotes = peak ? 1 : 0;
    }
#include "port.inc"
} gCpuQosPort;

static void begin(uint64_t mpidr) {
#include "begin.inc"
}
static void end() { ufsCpuQosEnd(gCpuQosPort, gCpuQos); }
static void expire() {
    clockNow += kUfsCpuQosLingerUs;
    ufsCpuQosTimer(gCpuQosPort, gCpuQos);
}
static void floors(bool perf, bool prime) {
    CHECK(bool(tracker.boostFloorKhz(0, clockNow)) == perf);
    CHECK(bool(tracker.boostFloorKhz(1, clockNow)) == prime);
}

int main() {
    auto &port = gCpuQosPort;
    auto &q = gCpuQos;
    constexpr unsigned perf = 0x500, prime = 0x10000;
    for (unsigned cpu : {0u, 0x100u, 0x200u, 0x300u, 0x400u, perf, prime, 0x10100u}) {
        TestDomain hw;
        clockNow = 500000;
        memoryPeak[0] = memoryPeak[1] = 0;
        begin(cpu);
        floors(true, cpu >= prime);
        CHECK(hw.mmio && bool(hw.mmio1) == (cpu >= prime));
        CHECK(memoryPeak[0] == 3187 * 4000 && memoryPeak[1] == (cpu >= prime ? 3686 * 4000u : 0u));
        begin(prime); begin(perf);
        floors(true, true);
        CHECK(schedState.levelChanges[0] == 1 && schedState.levelChanges[1] == 1);
        end(); end(); end();
        floors(true, true);
        expire();
        floors(false, false);
        CHECK(!port.bandwidthVotes);
    }
    {
        TestDomain hw;
        clockNow = 500000;
        tracker.setTsensAvailable(1, false);
        begin(prime);
        CHECK(hw.mmio && !hw.mmio1);
        CHECK(!tracker.domainDemandKhz(1ull << 6, clockNow, kPrimeOpps[0], kPrimeOpps[15], 0, 1));
        end(); expire();
        tracker.setTsensAvailable(1, true);
        schedState.sched[1].maxLevel = 3;
        begin(prime);
        CHECK(hw.mmio1 == schedState.domains[1].levels[3].key);
        end(); expire();
    }
    // Closed callbacks must not touch the tracker being reset for registration.
    boostStorage(true);
    boostStoragePrime();
    floors(false, false);
    {
        // A hold obtained while callbacks are closed is not replayed on registration.
        begin(perf);
        CHECK(q.handle >= 0);
        TestDomain hw;
        clockNow = 500000;
        begin(prime);
        floors(false, false);
        end(); end(); expire();
        begin(prime);
        floors(true, true);
        end(); expire();
    }
    TestDomain hw;
    clockNow = 500000;
    port.available = false;
    begin(prime); floors(false, false); end();
    port.available = true;
    port.interrupt = false;
    begin(prime); floors(false, false); end();
    port.interrupt = true;
    CHECK(!hw.mmio && !hw.mmio1 && !port.bandwidthVotes);
    // Another entrant obtains the hold before the Prime submitter gets the lock.
    port.onLock = [] { begin(0); };
    begin(prime);
    floors(true, true);
    end(); end();
    // A Prime submission arrives after the timer's zero test with the old handle still valid.
    std::thread submitter;
    std::promise<void> waiting;
    port.onGive = [&] {
        auto arrived = waiting.get_future();
        port.onLock = [&] { waiting.set_value(); };
        submitter = std::thread([&] { begin(prime); });
        CHECK(arrived.wait_for(std::chrono::seconds(5)) == std::future_status::ready);
    };
    const auto holds = q.holds;
    expire();
    submitter.join();
    CHECK(q.inflight == 1 && q.holds == holds + 1);
    floors(true, true);
    end(); expire();
    begin(perf);
    port.onLock = [&] { ufsCpuQosQuiesce(port, q); };
    begin(prime);
    floors(false, false);
    end(); end();
    ufsCpuQosResume(port, q);
    begin(perf);
    floors(true, false);
    boostInputNow();
    floors(true, true);
    end(); expire();
    floors(true, true);
    clockNow += schedState.inputBoostDurationAbs;
    floors(false, false);
    CHECK(!q.inflight && q.holds == q.releases && !port.bandwidthVotes);
    std::puts("storage: eight CPUs, mixed I/O, timer handoff, quiesce and input overlap passed");
}
