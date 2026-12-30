// SPDX-License-Identifier: GPL-2.0-only
// Use the same registered callback harness and low load on both revisions.
#define main upstream_governor_tests
#include "tests/envelope_governor.cpp"
#undef main

static uint32_t handoff(int kind)
{
    using namespace registered_callbacks;
    TestDomain domain;
    clockNow = 100000;
    governor::ThreadLoad a{clockNow, governor::kUtilOne / 32, governor::kUtilOne / 32, 0, 0};
    governor::ThreadLoad b = a;
    perfcontrol_thread_data first{kind, &a}, second{kind, &b};
    perfcontrol_thread_data *previous = nullptr;
    for (int i = 0; i < 4; ++i) {
        auto *next = i % 2 ? &second : &first;
        clockNow += 200;
        installed.csw(CONTEXT_SWITCH, 0, clockNow, 0, previous, next, nullptr, nullptr);
        previous = next;
    }
    return tracker.coreInteractiveFloorKhz(0, clockNow);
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
    std::printf("interactive floor (kHz): NONUI %u, UI %u\n", normal, ui);
}
