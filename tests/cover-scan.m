// SPDX-License-Identifier: GPL-2.0-only
// Exercise the actual main-queue callbacks without starting the daemon or a radio.
#import <Foundation/Foundation.h>
#import <CoreBluetooth/CoreBluetooth.h>
#include <IOKit/IOKitLib.h>
#include <assert.h>

static BOOL attachedFixture;
static dispatch_block_t timers[2];
static unsigned scheduled;
static void enqueue(dispatch_time_t when, dispatch_queue_t queue, dispatch_block_t block) {
    assert(when != DISPATCH_TIME_NOW && queue == dispatch_get_main_queue());
    assert(scheduled < 2);
    timers[scheduled++] = [block copy];
}

#define main cover_program_main
#define dispatch_after enqueue
#define IORegistryEntryCreateCFProperty(...) CFRetain(attachedFixture ? kCFBooleanTrue : kCFBooleanFalse)
#include "erhai-cover.m"
#undef IORegistryEntryCreateCFProperty
#undef dispatch_after
#undef main

@interface Radio : NSObject
@property CBManagerState state;
@property unsigned starts, stops, connections;
@property BOOL scanning;
@end
@implementation Radio
- (void)scanForPeripheralsWithServices:(NSArray *)services options:(NSDictionary *)options {
    assert(!services && !options && self.state == CBManagerStatePoweredOn);
    self.starts++;
    self.scanning = YES;
}
- (void)stopScan {
    self.stops++;
    self.scanning = NO;
}
- (void)connectPeripheral:(CBPeripheral *)peer options:(NSDictionary *)options {
    assert(peer && !options && !self.scanning);
    self.connections++;
}
@end

enum Scenario {Normal, Detached, Reattached, Restored, Found};
static void replay(enum Scenario scenario) {
    scheduled = 0;
    Radio *radio = [Radio new];
    radio.state = CBManagerStatePoweredOn;
    // Skip -init, which registers hardware notifications. Supply the manager before attachment.
    Cover *cover = [Cover alloc];
    [cover setValue:radio forKey:@"central"];
    attachedFixture = YES;
    [cover attachChanged];
    [cover attachChanged];
    assert(radio.starts == 1 && scheduled == 1 && radio.scanning);
    if (scenario == Detached || scenario == Reattached) {
        attachedFixture = NO;
        [cover attachChanged];
        [cover centralManagerDidUpdateState:(id)radio];
        assert(scheduled == 1);
        if (scenario == Reattached) {
            attachedFixture = YES;
            [cover attachChanged];
        }
    } else if (scenario == Restored) {
        radio.state = CBManagerStatePoweredOff;
        radio.scanning = NO;
        [cover centralManagerDidUpdateState:(id)radio];
        assert(scheduled == 1);
        radio.state = CBManagerStatePoweredOn;
        [cover centralManagerDidUpdateState:(id)radio];
    } else if (scenario == Found) {
        for (NSString *name in @[@"Other Keyboard", @"OPPO Pad 4 Pro Keyboard"]) {
            assert(!radio.connections && radio.scanning);
            [cover centralManager:(id)radio didDiscoverPeripheral:(id)[NSObject new]
                advertisementData:@{CBAdvertisementDataLocalNameKey:name} RSSI:@(-42)];
        }
        assert(radio.connections == 1 && !radio.scanning);
    }
    const BOOL restarted = scenario == Reattached || scenario == Restored;
    assert(scheduled == (restarted ? 2 : 1) && radio.starts == scheduled);
    timers[0]();
    timers[0] = nil;
    if (restarted) {
#if EXPECT_OLD
        assert(!radio.scanning && radio.stops == 1);
#else
        assert(radio.scanning && radio.stops == 0);
#endif
        timers[1]();
        timers[1] = nil;
    }
    assert(!radio.scanning && radio.connections == (scenario == Found));
}

int main(void) {
    @autoreleasepool {
        for (int i = Normal; i <= Found; ++i) replay((enum Scenario)i);
        printf("cover-scan: 5 scenarios passed (old expiry stops new scan: %d)\n", EXPECT_OLD);
    }
    return 0;
}
