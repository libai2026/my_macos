// SPDX-License-Identifier: GPL-2.0-only
// Use the same registered callback harness and low load on both revisions.
#define main upstream_governor_tests
#include "tests/envelope_governor.cpp"
#undef main

static uint32_t handoff(int kind, unsigned cluster = 0, bool saturated = false)
{
    using namespace registered_callbacks;
    TestDomain domain;
    const unsigned cpu = cluster ? 6 : 0;
    schedState.coreDomain[cpu] = cluster;
    const auto &opps = schedState.domains[cluster];
    const auto mask = schedState.domainMask[cluster];
    const auto max = schedState.maxKhz[cluster];
    clockNow = 100000;
    const auto load = saturated ? governor::kUtilOne : governor::kUtilOne / 32;
    governor::ThreadLoad a{clockNow, load, load, 0, 0};
    governor::ThreadLoad b = a;
    perfcontrol_thread_data first{kind, &a}, second{kind, &b};
    perfcontrol_thread_data *previous = nullptr;
    for (int i = 0; i < 4; ++i) {
        auto *next = i % 2 ? &second : &first;
        clockNow += 200;
        installed.csw(CONTEXT_SWITCH, cpu, clockNow, 0, previous, next, nullptr, nullptr);
        previous = next;
    }
    const auto floor = tracker.coreInteractiveFloorKhz(cpu, clockNow);
    auto demand = [&](uint32_t cap = 0) {
        return tracker.domainDemandKhz(mask, clockNow, opps.levels[0].khz, max, cap, cluster);
    };
    const auto withoutBoost = demand();
    if (saturated) {
        CHECK(withoutBoost == max);
        CHECK(demand(opps.levels[1].khz) == opps.levels[1].khz);
        return floor;
    }
    if (floor) CHECK(withoutBoost == floor);
    else CHECK(withoutBoost < governor::kInteractiveFloorKhz);
    // The same burst under an input or storage vote can still ask for
    // more than the interactive floor. Check the domain request and cap.
    boostStorage(true);
    CHECK(demand() == governor::boostTargetKhz(cluster));
    boostInputNow();
    boostStorage(false);
    CHECK(demand() == governor::boostTargetKhz(cluster));
    CHECK(demand(opps.levels[1].khz) == opps.levels[1].khz);
    installed.csw(CONTEXT_SWITCH, cpu, ++clockNow, 0, previous, nullptr, nullptr, nullptr);
    CHECK(tracker.coreInteractiveFloorKhz(cpu, clockNow) == 0);
    CHECK(demand() == governor::boostTargetKhz(cluster));
    clockNow = tracker.inputBoostUntilAbs;
    CHECK(tracker.boostFloorKhz(cluster, clockNow) == 0);
    return floor;
}

int main()
{
    using namespace registered_callbacks;
    CHECK(upstream_governor_tests() == 0);
    const auto normal = handoff(PERFCONTROL_CLASS_NONUI);
    const auto ui = handoff(PERFCONTROL_CLASS_UI);
#ifdef CANDIDATE
    CHECK(normal == 0);
#else
    CHECK(normal == governor::kInteractiveFloorKhz);
#endif
    CHECK(ui == governor::kInteractiveFloorKhz);
    CHECK(handoff(PERFCONTROL_CLASS_KERNEL) == ui);
    CHECK(handoff(PERFCONTROL_CLASS_REALTIME) == ui);
    CHECK(handoff(PERFCONTROL_CLASS_BACKGROUND) == 0);
    CHECK(handoff(PERFCONTROL_CLASS_UTILITY) == 0);
    CHECK(handoff(PERFCONTROL_CLASS_NONUI, 1) == normal);
    CHECK(handoff(PERFCONTROL_CLASS_UI, 1) == ui);
    for (unsigned cluster : {0u, 1u})
        CHECK(handoff(PERFCONTROL_CLASS_NONUI, cluster, true) == normal);
    std::printf("interactive floor (kHz): NONUI %u, UI %u\n", normal, ui);
}
