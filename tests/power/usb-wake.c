/* SPDX-License-Identifier: GPL-2.0-only */
/* Replay the exact policy assembled by run-idle, independently of UCSI. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#if REQUIRE_VBUS
#include "usb-vbus.h"
#else
#include "sm8750_pm_policy.h"
#endif

enum role { NONE, SINK, SOURCE };

/* TYPE_C_MISC_STATUS, v1.0.1 arm64-wake-from-sleep-when-the-USB-C-port-s-power-changes.
 * Only partner, VBUS and direction affect USB wake. Group by power role. */
static enum role role_of(uint8_t status)
{
    switch (status & 0x61u) {
    case 0x21: return SINK;
    case 0x41: return REQUIRE_VBUS ? NONE : SOURCE;
    case 0x61: return SOURCE;
    default: return NONE;
    }
}

static struct sm8750_pm_wake arm(uint8_t status, bool ok)
{
    struct sm8750_pm_wake b = {0};
    sm8750_pm_wake_arm(&b, SM8750_SRC_USB, true, true, 0, true, 1, false, 0, ok, status);
    return b;
}

static int check(struct sm8750_pm_wake *b, uint8_t status, bool ok)
{
    return sm8750_pm_wake_check(b, true, 0, 0, 0, ok, status);
}

/* Observe what the actual sleep loop samples, including failed reads.
 * Only USB is armed. No real SPMI, GPIO or interrupt controller access. */
static const int sm8750_typec_apid = 7, sm8750_pon_apid = 8;
static const bool sm8750_pdc_pon_armed = true, sm8750_pdc_hall_armed = true;
static const unsigned SM8750_PON_RT_STS = 0;
static uint32_t erhai_hall[2], sm8750_kbd_status[4];
static unsigned reads;
static int port;

static int sm8750_spmi_read(int apid, unsigned offset, uint8_t *data, unsigned length)
{
    assert(apid == sm8750_typec_apid && offset == 0x0b && length == 1);
    ++reads;
    if (port < 0) return -1;
    *data = (uint8_t)port;
    return 0;
}

#include "wake-poll.inc"

static void histories(void)
{
    /* Pick one representative of each role plus a transport error.
     * Stop at the first wake, as sm8750_s2idle_loop does. */
    const int sample[] = {0x60, 0x21, 0x61, -1};
    unsigned inbound = 0, removed = 0, quiet = 0;
    for (unsigned path = 0; path < 256; ++path) {
        struct sm8750_pm_wake b = arm(0, true);
        enum role prior = NONE;
        bool woke = false;
        reads = 0;
        for (unsigned i = 0; i < 4; ++i) {
            port = sample[(path >> (i * 2)) & 3];
            enum role next = port < 0 ? prior : role_of((uint8_t)port);
            const bool charging = next == SINK && prior != SINK;
            const bool unplugged = prior == SOURCE && next != SOURCE;
            int reason = sm8750_wake_poll(&b);
            assert(reads == i + 1);
            assert(reason == (charging || unplugged ? SM8750_PM_WAKE_USB : 0));
            if (reason) {
                woke = true;
                if (charging) ++inbound;
                else ++removed;
                break;
            }
            assert(b.power_out == (next == SOURCE) && b.power_in == (next == SINK));
            prior = next;
        }
        if (!woke) ++quiet;
    }
    assert(inbound + removed + quiet == 256);
    struct sm8750_pm_wake b = arm(0, false);
    reads = 0;
    port = 0x21;
    assert(!(b.src & SM8750_SRC_USB) && !sm8750_wake_poll(&b) && !reads);
    printf("usb-poll: 256 histories, %u incoming, %u source loss alone, %u quiet, unarmed skipped\n",
           inbound, removed, quiet);
}

static void port_samples(void)
{
    /* OPD2409 #1117 v1 captured the baseline and last two good bytes.
     * Replay those bytes only. The v2 table omits intermediate reads. */
    for (unsigned i = 0; i < 2; ++i) {
        struct sm8750_pm_wake b = arm(i ? 0x01 : 0x41, true);
        port = 0x41;
        assert(!sm8750_wake_poll(&b));
        port = 0x01;
        assert(sm8750_wake_poll(&b) == (REQUIRE_VBUS ? 0 : SM8750_PM_WAKE_USB));
    }
    /* Synthetic controls: VBUS drops before role, a failed read
     * between powered source and detach, and reversal to a charger. */
    struct sm8750_pm_wake b = arm(0x61, true);
    assert(check(&b, 0x41, true) == (REQUIRE_VBUS ? SM8750_PM_WAKE_USB : 0));
    b = arm(0x61, true);
    assert(!check(&b, 0, false) && check(&b, 0, true) == SM8750_PM_WAKE_USB);
    b = arm(0x41, true);
    assert(check(&b, 0x29, true) == SM8750_PM_WAKE_USB);
    b = arm(0x29, true);
    assert(!check(&b, 0x29, true));
}

int main(void)
{
    /* Columns and rows: no power, receiving power, supplying a partner.
     * An incoming charger needs the system up. A departing load needs power off. */
    const bool wake[3][3] = {{false, true, false}, {false, false, false}, {true, true, false}};
    unsigned empty = 0, transitions = 0, added = 0, removed = 0;
    for (unsigned from = 0; from <= UINT8_MAX; ++from) {
        for (unsigned to = 0; to <= UINT8_MAX; ++to) {
            struct sm8750_pm_wake b = arm(from, true);
            assert(!check(&b, to, false));
            const int reason = check(&b, to, true);
            assert(reason == (wake[role_of(from)][role_of(to)] ? SM8750_PM_WAKE_USB : 0));
            const enum role old_from = (from & 0x61) == 0x41 ? SOURCE : role_of(from);
            const enum role old_to = (to & 0x61) == 0x41 ? SOURCE : role_of(to);
            if (!!reason != wake[old_from][old_to]) {
                if (reason) {
                    assert((from & 0x61) == 0x61 && (to & 0x61) == 0x41);
                    ++added;
                } else {
                    assert((from & 0x61) == 0x41 && old_to == NONE);
                    ++removed;
                }
            }
            if (!(from & 1) && !(to & 1)) {
                assert(!reason);
                ++empty;
            }
            ++transitions;
            b = arm(from, false);
            assert(!check(&b, to, true));
        }
    }
    assert(added == (REQUIRE_VBUS ? 1024u : 0u));
    assert(removed == (REQUIRE_VBUS ? 5120u : 0u));
    port_samples();
    printf("usb-vbus: required=%d, #1117 wakes=%d/2, added=%u removed=%u\n",
           REQUIRE_VBUS, REQUIRE_VBUS ? 0 : 2, added, removed);
    histories();
    /* #787 did not capture these bytes. These are alternative synthetic histories. */
    struct sm8750_pm_wake b = arm(0, true);
    assert(!check(&b, 0x60, true) && !check(&b, 0x20, true));
    assert(!check(&b, 0x69, true) && check(&b, 0, true) == SM8750_PM_WAKE_USB);
    b = arm(0, true);
    assert(check(&b, 0x29, true) == SM8750_PM_WAKE_USB);
    printf("usb-wake: %u transitions, %u empty-to-empty pairs without wake, read failures passed\n",
           transitions, empty);
}
