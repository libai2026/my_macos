// SPDX-License-Identifier: GPL-2.0-only
// Host substitutes for IOPM assertions, registry flags and the reserve callback.
#include <cassert>
#include <cstring>
#include <cstdio>

static unsigned creates, releases, notifications, awake;
static bool reported;
static constexpr unsigned kIOPMDriverAssertionCPUBit = 1, kIOPMDriverAssertionLevelOn = 1;
static struct { void *service; } runtime;
struct IOPMrootDomain {
    unsigned createPMAssertion(unsigned, unsigned, void *, const char *) { return ++creates; }
    void releasePMAssertion(unsigned id) { assert(id && id == creates); ++releases; }
};
struct IOService {
    static IOPMrootDomain *getPMRootDomain() {
        static IOPMrootDomain domain;
        return &domain;
    }
};
static void flag(const char *name, bool value) {
    assert(!std::strcmp(name, "ChargeCpuAssertion"));
    reported = value;
}
static void usbPowerChanged() { ++notifications; }

#include "keep-awake.inc"
static void resetService([[maybe_unused]] bool ready) {
#include "service-reset.inc"
}
static void woke(bool plugged, [[maybe_unused]] bool ready) {
#include "usb-hold.inc"
}

int main() {
    woke(false, true);
    assert(!notifications && !creates);
    woke(true, false);
    assert(notifications == 1 && !creates && !reported);
    woke(true, true);
    assert(notifications == 2 && creates == 1 && awake && reported);
    resetService(true);
    assert(!releases && reported);
    resetService(false);
    resetService(false);
    assert(!awake && !reported && releases == 1);

    // The worker sampled ready before waiting. The next iteration observes loss.
    woke(true, true);
    resetService(false);
    assert(notifications == 3 && !awake && !reported && releases == 2);
    resetService(true);
    assert(!awake);
    keepAwake(true);
    woke(true, true);
    assert(notifications == 4 && awake && reported && creates == 3);
    keepAwake(false);
    assert(!awake && !reported && releases == 3);
    puts("charge-hold: service loss, USB reserve notification and restored supervision passed");
}
