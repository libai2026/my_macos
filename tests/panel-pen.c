// SPDX-License-Identifier: GPL-2.0-only
// Exercise the agent's callbacks without enumerating or reconfiguring a real display.
#include <ColorSync/ColorSync.h>
#include <CoreFoundation/CoreFoundation.h>
#include <CoreGraphics/CoreGraphics.h>
#include <IOKit/IOKitLib.h>
#include <IOKit/IOMessage.h>
#include <assert.h>
#include <stdio.h>

enum Availability { Ready, EnumerationError, ExternalOnly, MissingMode };
static enum Availability availability;
static bool inHand, failChange;
static unsigned restores, changes;
static double hz, target = 120;

static CGError online(uint32_t limit, CGDirectDisplayID *ids, uint32_t *count)
{
    assert(limit > 0);
    ids[0] = 1;
    *count = 1;
    return availability == EnumerationError ? kCGErrorFailure : kCGErrorSuccess;
}

static CFArrayRef fixtureModes(void)
{
    const void *entry = &target;
    return CFArrayCreate(NULL, &entry, 1, NULL);
}

static CGError complete(CGConfigureOption option)
{
    assert(option == kCGConfigureForAppOnly);
    ++changes;
    if (failChange) return kCGErrorFailure;
    hz = target;
    return kCGErrorSuccess;
}

static CFArrayRef seenDisplays(void)
{
    const void *entry = CFSTR("");
    return CFArrayCreate(NULL, &entry, 1, &kCFTypeArrayCallBacks);
}

#define main panel_program_main
#define CGGetOnlineDisplayList online
#define CGDisplayCreateUUIDFromDisplayID(id) NULL
#define CGDisplayIsBuiltin(id) (availability != ExternalOnly)
#define CGDisplayCopyDisplayMode(id) (availability == MissingMode ? NULL : (CGDisplayModeRef)&hz)
#define CGDisplayModeRelease(mode) ((void)(mode))
#define CGDisplayModeGetRefreshRate(mode) (*(const double *)(mode))
#define CGDisplayModeGetWidth(mode) 1696
#define CGDisplayModeGetPixelWidth(mode) 3392
#define CGDisplayModeGetPixelHeight(mode) 2400
#define CGDisplayCopyAllDisplayModes(panel, options) fixtureModes()
#define CGBeginDisplayConfiguration(config) (*(config) = NULL, kCGErrorSuccess)
#define CGConfigureDisplayWithDisplayMode(config, panel, mode, options) kCGErrorSuccess
#define CGCancelDisplayConfiguration(config) abort()
#define CGCompleteDisplayConfiguration(config, option) complete(option)
#define CGRestorePermanentDisplayConfiguration() (++restores, hz = 144)
#define IORegistryEntryCreateCFProperty(...) CFRetain(inHand ? kCFBooleanTrue : kCFBooleanFalse)
#define CFPreferencesCopyAppValue(...) seenDisplays()
#define CFPreferencesSetAppValue(...) abort()
#define CFPreferencesAppSynchronize(...) abort()
#include "erhai-panel-rate.c"
#undef main

static void notifyPen(bool held)
{
    inHand = held;
    touchSays(NULL, gTouch, kIOMessageServicePropertyChange, NULL);
}

int main(void)
{
    gTouch = 1;
    for (int gap = EnumerationError; gap <= MissingMode; ++gap) {
        availability = Ready;
        restores = changes = 0;
        hz = 144;
        notifyPen(true);
        assert(gLowered && hz == 120 && changes == 1);
        availability = gap;
        notifyPen(true);
        settled(NULL, NULL);
        assert(restores == EXPECT_OLD && gLowered == !EXPECT_OLD && changes == 1);
        availability = Ready;
        hz = 144;  // The display combination has changed while the pen is still in use.
        settled(NULL, NULL);
        assert(gLowered && hz == 120 && changes == 2);
        availability = gap;
        notifyPen(false);
        notifyPen(false);
        assert(!gLowered && restores == EXPECT_OLD + 1 && hz == 144);
    }
    availability = Ready;
    restores = changes = 0;
    hz = 119.877;
    notifyPen(true);
    notifyPen(false);
    assert(!gLowered && !changes && !restores && gRate == hz);
    hz = 144;
    failChange = true;
    notifyPen(true);
    notifyPen(false);
    assert(!gLowered && changes == 1 && !restores && gRate == hz);
    printf("panel-pen: 5 scenarios passed (premature restores: %d)\n", 3 * EXPECT_OLD);
    return 0;
}
