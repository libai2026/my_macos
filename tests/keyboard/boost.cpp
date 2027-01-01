// SPDX-License-Identifier: GPL-2.0-only
#include <cassert>
#include <cstddef>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include "KeyState.h"

static unsigned cpu, gpu, released, handled;
static bool refuse, noMemory;
static void sm8750_cpu_input_boost() { ++cpu; }
static void sm8750_gpu_input_boost() { ++gpu; }
constexpr int kIODirectionNone = 0, kIOReturnSuccess = 0;
struct IOBufferMemoryDescriptor {
    uint8_t bytes[9]{};
    unsigned length;
    static IOBufferMemoryDescriptor *withBytes(const uint8_t *data, unsigned n, int) {
        if (noMemory) return nullptr;
        static IOBufferMemoryDescriptor r;
        assert(n == (data[0] == 5 ? 9u : 5u));
        std::memcpy(r.bytes, data, n);
        r.length = n;
        return &r;
    }
    void release() { ++released; }
};
struct Device {
    uint8_t last[9]{};
    int handleReport(IOBufferMemoryDescriptor *r) {
        ++handled;
        std::memcpy(last, r->bytes, r->length);
        return refuse ? -1 : kIOReturnSuccess;
    }
} device;
static Device *devices[] = {&device};
static struct { unsigned reports, failedReports; } session;
#include "deliver.inc"

int main() {
    erhaiwire::KeyDelivery delivery{};
    uint8_t keys[9]{5}, media[5]{6};
    auto publish = [&] { delivery.publish(keys, media, deliverKey); };
    publish();
    assert(!cpu && !gpu && handled == 2);
    publish();
    assert(handled == 2);
    // Both report IDs, including modifier, Fn and high consumer bytes.
    for (auto report : {keys, media}) {
        const unsigned length = report == keys ? sizeof(keys) : sizeof(media);
        for (unsigned i = 1; i < length; ++i) {
            const auto old = cpu, sent = handled;
            report[i] = 1;
            publish();
            assert(cpu == old + 1 && gpu == cpu && !std::memcmp(device.last, report, length));
            report[i] = 0;
            publish();
            assert(cpu == old + 1 && gpu == cpu && handled == sent + 2);
            assert(!std::memcmp(device.last, report, length));
        }
    }
    keys[1] = keys[3] = media[1] = 1;
    publish();
    assert(cpu == 14 && gpu == cpu);
    keys[3] = 0; // modifier remains, still active
    publish();
    assert(cpu == 15 && gpu == cpu);
    media[1] = 0;
    refuse = true;
    publish();
    assert(cpu == 15 && delivery.media[1] && session.failedReports == 1);
    refuse = false;
    publish();
    assert(cpu == 15 && !delivery.media[1] && delivery.keys[1]);
    keys[1] = 0;
    noMemory = true;
    publish();
    assert(cpu == 15 && delivery.keys[1]);
    keys[4] = 1;
    publish();
    assert(cpu == 16 && gpu == cpu && session.failedReports == 3);
    noMemory = false;
    publish();
    assert(cpu == 17 && gpu == cpu && delivery.keys[4]);
    assert(released == handled && session.reports + 1 == handled);
    std::puts("cover-boost: 12 payload positions, partial release and failed HID retries passed");
}
