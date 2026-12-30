// SPDX-License-Identifier: GPL-2.0-only
// Check both addresses emitted by the real AWDL ladder, including the upper word.
#define main upstream_awdl_tests
#include "tests/awdl_bridge_host.cpp"
#undef main
#include <memory>

enum class Stop { BeforeFirst, AfterFirst, AfterSecond, Complete };

static void exercise(uint32_t slot, Stop stop)
{
    constexpr uint32_t bytes = 256 * 1024;
    auto *mem = static_cast<uint8_t *>(std::aligned_alloc(4096, bytes));
    assert(mem);
    Arena arena;
    arenaInit(arena, mem, 0x193000000ull, bytes);
    MockRadio radio;
    AwdlBridgeIo io{&radio, MockRadio::sendWmi, MockRadio::onChan,
                    MockRadio::onPeer, MockRadio::onRxAct, nullptr, MockRadio::setRxFilter};
    auto b = std::make_unique<WifiAwdlBridge>();
    assert(b->initDma(arena));
    b->setRadioReady(true, 2, 0);
    // Begin at the mapped peer. The upstream fixture exercises full bring-up and teardown.
    b->state = AwdlState::StartingVdev;
    b->stateEnteredMs = 100;
    b->reoqSlotIdx = slot;
    uint64_t now = b->stateEnteredMs;
    auto step = [&](int credits, bool expire = false) {
        radio.credits = credits;
        now = expire ? b->stateEnteredMs + kAwdlStepTimeoutMs : now + 1;
        b->step(io, now, now * 1000, nullptr);
    };
    const uint32_t next = (slot + 1) % kAwdlReoqSlots;
    const uint64_t base = b->reoqDma.bus + slot * kAwdlReoqBytes;
    auto check = [&](uint32_t tid, uint64_t address) {
        const auto &msg = radio.wmiPayloads.back();
        assert(msg.size() >= 4 && wmiGet(msg.data(), 0) == kWmiCmdPeerReorderQueueSetup);
        uint32_t n = 0;
        const auto *cmd = wmiFind(msg.data() + 4, uint32_t(msg.size() - 4), kWmiTagReorderQueueSetupCmd, &n);
        assert(cmd && n == kWmiReorderQueueSetupWords * 4 && wmiGet(cmd, 3) == tid);
        assert((uint64_t(wmiGet(cmd, 5)) << 32 | wmiGet(cmd, 4)) == address);
    };
    step(1); // Default routing.
    step(0);
    assert(b->reoqSlotIdx == slot && radio.wmiCmds.size() == 1);
    if (stop != Stop::BeforeFirst) {
        step(1);
        check(0, base);
        step(0);
        assert(b->reoqSlotIdx == next && radio.wmiCmds.size() == 2);
        if (stop != Stop::AfterFirst) {
            step(1);
            check(kStaNonQosTid, base + kReoQueueQosBytes);
            assert(b->reoqSlotIdx == next && radio.wmiCmds.size() == 3);
        }
    }
    if (stop == Stop::Complete) {
        step(1);
        assert(b->state == AwdlState::WaitingStartResp && radio.wmiCmds.back() == kWmiCmdVdevStart);
    } else {
        const size_t posted = radio.wmiCmds.size();
        step(0, true);
        assert(b->state == AwdlState::TeardownBssPeer && radio.wmiCmds.size() == posted);
    }
    assert(b->reoqSlotIdx == (stop == Stop::BeforeFirst ? slot : next));
    std::free(mem);
}

int main()
{
    for (uint32_t slot = 0; slot < kAwdlReoqSlots; ++slot)
        for (auto stop : {Stop::BeforeFirst, Stop::AfterFirst, Stop::AfterSecond, Stop::Complete})
            exercise(slot, stop);
    std::printf("wifi-reoq: %u slots x 4 submission paths and 64-bit queue addresses passed\n", kAwdlReoqSlots);
    return 0;
}
