// SPDX-License-Identifier: GPL-2.0-only
// Use the register model with the current shared-PMU contract, after sm8750_wcn_rails_get.
#define main upstream_bringup_tests
#include "tests/bringup_host.cpp"
#undef main

enum class Fault { None, Unreadable, Off, LostRead, Disabled, LowVoltage, LowMode };

struct SharedRails : Model {
    unsigned target;
    Fault fault;
    static int readRail(void *ctx, uint16_t ppid, uint8_t *status, uint8_t *enable, uint8_t *mode, uint16_t *mv)
    {
        auto &m = *static_cast<SharedRails *>(static_cast<Model *>(ctx));
        const bool after = m.pmicReads >= kRailCount;
        const int rc = mPmic(ctx, ppid, status, enable, mode, mv);
        if (rc || ppid != 0x100 + m.target) return rc;
        if (m.fault == (after ? Fault::LostRead : Fault::Unreadable)) return -5;
        if (m.fault == (after ? Fault::Disabled : Fault::Off)) *enable = 0;
        if (after && m.fault == Fault::LowVoltage) --*mv;
        if (after && m.fault == Fault::LowMode) --*mode;
        return 0;
    }
};

static void exercise(unsigned target, Fault fault, int expected)
{
    SharedRails model;
    model.target = target;
    model.fault = fault;
    for (unsigned i = 0; i < kRailCount; ++i) {
        model.rail(i, kRails[i].minMv, 0x80);
        model.rails.at(0x100 + i).mode = kRails[i].minMode;
    }
    auto hw = hwOf(model);
    hw.pmic = SharedRails::readRail;
    PowerState power;
    fillState(power);
    Options options;
    options.release = 1;
    CHECK(powerUp(power, hw, options) == expected);
    if (expected) {
        checkSafeOff(model);
        CHECK(power.step == -(expected == kErrRailRead ? kStepRailsRead :
                              expected == kErrRailVote ? kStepRailVote : kStepRailsCheck));
    } else {
        CHECK(power.step == kStepWlanEn && power.kept == kVotedRails);
        CHECK(model.pmicReads == 2 * kRailCount);
        safeOff(hw, power, options);
        checkSafeOff(model);
    }
    CHECK(model.vrm.empty());
}

int main()
{
    exercise(0, Fault::None, kErrNone);
    for (unsigned i = 0; i < kVotedRails; ++i) {
        exercise(i, Fault::Unreadable, kErrRailRead);
        exercise(i, Fault::Off, kErrRailVote);
        for (auto fault : {Fault::LostRead, Fault::Disabled, Fault::LowVoltage, Fault::LowMode})
            exercise(i, fault, kErrRailDropped);
    }
    testMsi();
    if (failures) return 1;
    std::printf("wifi-rails: shared supplies, %u fault cases, no repeated votes and MSI passed\n", 6 * kVotedRails);
}
