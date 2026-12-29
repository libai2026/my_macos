/* SPDX-License-Identifier: GPL-2.0-only */
/* Replay the exact policy assembled by run-idle, independently of UCSI. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include "sm8750_pm_policy.h"

enum role { NONE, SINK, SOURCE };

/* TYPE_C_MISC_STATUS, v1.0.1 arm64-wake-from-sleep-when-the-USB-C-port-s-power-changes.
 * Only partner, VBUS and direction affect USB wake. Group by power role. */
static enum role role_of(uint8_t status)
{
    switch (status & 0x61u) {
    case 0x21: return SINK;
    case 0x41: case 0x61: return SOURCE;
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

int main(void)
{
    /* Columns and rows: no power, receiving power, supplying a partner.
     * An incoming charger needs the system up. A departing load needs power off. */
    const bool wake[3][3] = {{false, true, false}, {false, false, false}, {true, true, false}};
    unsigned empty = 0, transitions = 0;
    for (unsigned from = 0; from <= UINT8_MAX; ++from) {
        for (unsigned to = 0; to <= UINT8_MAX; ++to) {
            struct sm8750_pm_wake b = arm(from, true);
            assert(!check(&b, to, false));
            const int reason = check(&b, to, true);
            assert(reason == (wake[role_of(from)][role_of(to)] ? SM8750_PM_WAKE_USB : 0));
            if (!(from & 1) && !(to & 1)) {
                assert(!reason);
                ++empty;
            }
            ++transitions;
            b = arm(from, false);
            assert(!check(&b, to, true));
        }
    }
    /* #787 did not capture these bytes. These are alternative synthetic histories. */
    struct sm8750_pm_wake b = arm(0, true);
    assert(!check(&b, 0x60, true) && !check(&b, 0x20, true));
    assert(!check(&b, 0x69, true) && check(&b, 0, true) == SM8750_PM_WAKE_USB);
    b = arm(0, true);
    assert(check(&b, 0x29, true) == SM8750_PM_WAKE_USB);
    printf("usb-wake: %u transitions, %u empty-to-empty pairs without wake, read failures passed\n",
           transitions, empty);
}
