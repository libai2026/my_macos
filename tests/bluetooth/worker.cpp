// SPDX-License-Identifier: GPL-2.0-only
// Replay the worker's post-pump decisions. No kernel, real TTY or UART.
#include "BtBringup.h"
#include "ErhaiBtHciShim.h"
#include "ErhaiBtUartIrq.h"
#include <cassert>
#include <cstdio>
#include <initializer_list>

using namespace sm8750bt;

namespace {
Bringup gB;
ErhaiBtHciShim shim;
auto *fShim = &shim;
bool fBootError, fWant, fPowerRequest, fSuspended, gAbort;
uint32_t qbt_transport_drain_waiters, queued, rxStatus;
uint64_t fTxPackets, fShimRxDelivered;
bool qbt_transport_active() { return true; }
uint32_t qbt_transport_tx_pending() { return queued; }

struct {
    ErhaiBtWakeGate wake;
    bool sleepIfIdle(bool idle, uint32_t obs, bool pending) {
        return idle && !pending && obs == wake.load();
    }
} fUartIrq;

enum Decision { InterruptWait, PacedRetry, Immediate };

Decision decide() {
    bool slept = false, fastYield = false;
    const uint32_t obs = fUartIrq.wake.load();
    const uint64_t rxBefore = gB.port.rxBytes, txBefore = fTxPackets, shimBefore = fShimRxDelivered;
    // Include the actual idle and fastYield branches, with no progress in pump().
#include "post-pump.inc"
    assert(!(slept && fastYield));
    return slept ? InterruptWait : fastYield ? Immediate : PacedRetry;
}

void translations() {
    using Scan = ErhaiBtHciShim::ScanTrans;
    using Adv = ErhaiBtHciShim::AdvRandTrans;
    assert(decide() == InterruptWait);
    queued = 4;
    assert(decide() == PacedRetry);  // Host bytes alone do not justify a tight loop.
    for (auto phase : {Scan::WaitDisable, Scan::WaitParams, Scan::WaitFinalEnable}) {
        shim.scanTrans = phase;
        assert(decide() == InterruptWait && shim.txPending());
        shim.synthTxLen = 1;
        assert(decide() == Immediate);
        shim.synthTxLen = 0;
    }
    shim.scanTrans = Scan::Idle;
    for (auto phase : {Adv::WaitParams, Adv::WaitSetRand}) {
        shim.advRandTrans = phase;
        assert(decide() == InterruptWait && shim.txPending());
        shim.txReady = true;
        assert(decide() == Immediate);
        shim.txReady = false;
    }
    qbt_transport_drain_waiters = 1;
    assert(decide() == PacedRetry);
    qbt_transport_drain_waiters = 0;
    shim.advRandTrans = Adv::Idle;
    assert(decide() == PacedRetry);
    queued = 0;
}

// With an outstanding TX completion, RX can end the wait only for a whole snapshot.
bool waitsForTx(const Port &p) {
    ErhaiBtWakeGate gate;
    bool blocked = false;
    const bool slept = ErhaiBtGeniIrqOps::waitTx(
        gate, true, 16, true, p.rawHave < p.rawCap, 123,
        [](uint32_t reg) { assert(reg == kRxFifoStatus || reg == kMIrqStatus); return reg == kRxFifoStatus ? rxStatus : 0u; },
        [&](const RxStatus &rs) { return portCanPoll(p, rs); },
        [](bool done, bool rx) { assert(done && !rx); return true; },
        [](uint64_t deadline) { assert(deadline == 123); return true; },
        [&] { blocked = true; }, [] { assert(false); }, [] {});
    assert(blocked == slept);
    return slept;
}

void parkedTail() {
    uint8_t raw[8 + kSleepRxTail] = {};
    auto &p = gB.port;
    p.raw = raw;
    p.rawCap = 8;
    rxStatus = 1 | kRxLast | (3u << kRxLastValidShift);
    for (auto held : {15u, 8u, 6u}) {
        p.rawHave = held;
        assert(decide() == PacedRetry && waitsForTx(p));
    }
    p.rawHave = 5;
    assert(decide() == Immediate && !waitsForTx(p));
    p.raw = nullptr;
}
} // namespace

int main() {
    Hw hw;
    hw.read = [](void *, unsigned window, uint32_t reg) {
        assert(window == kWinSe && reg == kRxFifoStatus);
        return rxStatus;
    };
    gB.port.hw = &hw;
    gB.uart.clocked = true;
    translations();
    parkedTail();
    std::puts("bluetooth-worker: 5 reply phases, drain, 4 RX capacities passed");
}
