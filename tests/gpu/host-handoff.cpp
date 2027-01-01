// SPDX-License-Identifier: GPL-2.0-only
// Include the host double so we can synchronize on its actual mode change.
#include "HostSched.cpp"
#include <cassert>
#include <cstdio>

struct Probe {
    std::thread::id owner = std::this_thread::get_id();
    bool started = false;
    unsigned manualRuns = 0;
};

static void callback(void *data, void *)
{
    auto &probe = *static_cast<Probe *>(data);
    std::unique_lock<std::mutex> held(lock());
    if (std::this_thread::get_id() == probe.owner) {
        assert(gManual);
        ++probe.manualRuns;
        return;
    }
    assert(!probe.started);
    probe.started = true;
    changed().notify_all();
    // The first invocation cannot finish before the switch begins.
    changed().wait(held, [] { return gManual; });
}

int main()
{
    for (unsigned i = 0; i < 100; ++i) {
        Probe probe;
        HostManualCalls(false);
        auto *call = GpuCallAllocate(callback, &probe);
        assert(!GpuCallEnter(call));
        {
            std::unique_lock<std::mutex> held(lock());
            changed().wait(held, [&] { return probe.started; });
        }
        // Requeue the same call while the worker is still inside it.
        assert(!GpuCallEnter(call));
        HostManualCalls(true);
        assert(HostCallRuns(call) == 1);
        assert(HostCallPending(call));
        assert(HostRunCalls(false) == 1);
        assert(probe.manualRuns == 1 && HostCallRuns(call) == 2);
        assert(HostCallsIdle(0));
        HostShutdown();
    }
    std::puts("host handoff: 100 active and requeued callbacks passed");
}
