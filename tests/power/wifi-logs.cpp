// SPDX-License-Identifier: GPL-2.0-only
#include "WifiApple80211.h"
#include "Sm8750WifiUcTransport.h"
#include <atomic>
#include <cassert>
#include <cstdio>
#include <thread>

namespace {
using namespace sm8750wifi::a80211;
#include "ids.inc"
using IOReturn = int;
constexpr IOReturn kIOReturnSuccess = 0, kIOReturnError = -1;

struct Replay {
    uint32_t fSeen = 0, fUcSelectorErrorLogs = 0, fUcFailureLogs = 0;
    std::atomic<unsigned> selectors{0}, failures{0};

#include "gate.inc"

    void noteUcFailure(const char *, void *, uint32_t, unsigned, unsigned, int, int, int)
    {
#include "failure.inc"
        ++failures;
    }

    int status(uint32_t cmd, int type, int e, bool &expectedStatus)
    {
        void *args = nullptr;
        const unsigned length = 0, data = 0;
        const int val = 0;
#include "result.inc"
    }

    void submit(uint32_t selector, uint32_t cmd, int type, int error)
    {
        bool expectedStatus = false;
        const int result = status(cmd, type, error, expectedStatus);
        assert(result == error);
        auto *fOwner = this;
#include "selector.inc"
    }
};

template<class F> void concurrent(F run)
{
    std::thread workers[8];
    for (auto &worker : workers) worker = std::thread(run);
    for (auto &worker : workers) worker.join();
}
} // namespace

int main()
{
    Replay r;
    concurrent([&] {
        for (unsigned i = 0; i < 1000; ++i) {
            r.submit(kUcSelRequest, kUcGetCmd, kSsid, kErrNotAssociated);
            r.submit(kUcSelRequest, kUcGetCmd, kScanResult, kErrEndOfResults);
            r.submit(kUcSelRequestBig, kUcGetCmd, 563, kErrUnsupported);
            r.submit(kUcSelRequestBig, kUcSetCmd, kScanReq, kErrPowerOff);
        }
    });
    assert(r.selectors == 2 && r.failures == 0);
    assert(!r.fUcFailureLogs && !r.fUcSelectorErrorLogs);
    r.submit(kUcSelRequest, kUcSetCmd, kAssociate, kErrNotAssociated);
    r.submit(kUcSelRequestBig, kUcGetCmd, kSsid, kErrEndOfResults);
    assert(r.selectors == 4 && r.failures == 2);
    concurrent([&] {
        for (unsigned i = 0; i < 1000; ++i)
            r.submit(kUcSelRequest, kUcGetCmd, kSsid, kErrFault);
    });
    assert(r.selectors == 2 + kUcFailureLogLimit && r.failures == kUcFailureLogLimit);
    std::puts("wifi-logs: 32000 routine statuses, 2 first lines, 32 unexpected and 32 detailed errors");
}
