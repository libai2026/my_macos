// SPDX-License-Identifier: GPL-2.0-only
// Run with the decoder headers from v1.0.0 and the current pin. Allocate empty surfaces only.
#include "Sm8750VideoVTContract.h"
#include <CoreVideo/CoreVideo.h>
#include <IOSurface/IOSurface.h>
#ifdef NDEBUG
#error This test requires active assertions for CoreVideo calls.
#endif
#include <cassert>
#include <cstdio>

using namespace sm8750video;

static void measure(uint32_t w, uint32_t h, uint32_t cw, uint32_t ch, uint32_t depth) {
    const auto format = depth == 10 ? vtwire::cc("x420") : vtwire::cc("420v");
    const auto geometry = zerocopy::directAttributes(w, h, cw, ch, depth);
    vtwire::Plist plist;
    const int root = vtcontract::pixelBufferAttributes(plist, w, h, cw, ch, format, depth);
    uint8_t bytes[768];
    const auto n = plist.write(root, bytes, sizeof bytes);
    assert(n && plist.ok());
    CFDataRef data = CFDataCreate(nullptr, bytes, n);
    auto attrs = static_cast<CFMutableDictionaryRef>(const_cast<void *>(
        CFPropertyListCreateWithData(nullptr, data, kCFPropertyListMutableContainers, nullptr, nullptr)));
    assert(attrs && CFGetTypeID(attrs) == CFDictionaryGetTypeID());
    auto props = static_cast<CFDictionaryRef>(CFDictionaryGetValue(attrs, kCVPixelBufferIOSurfacePropertiesKey));
    assert(props && CFGetTypeID(props) == CFDictionaryGetTypeID());
    auto size = static_cast<CFNumberRef>(CFDictionaryGetValue(props, kIOSurfaceAllocSize));
    int64_t request = 0;
    assert(size && CFGetTypeID(size) == CFNumberGetTypeID() && CFNumberGetValue(size, kCFNumberSInt64Type, &request));
    assert(request == int64_t(geometry.allocationBytes) + (EXPECT_PREFIX ? geometry.planeAlignment : 0));

    // Dpba advertises an array of formats. The caller has already selected one for CVPixelBufferCreate.
    CFDictionaryRemoveValue(attrs, kCVPixelBufferPixelFormatTypeKey);
    CVPixelBufferRef buffer = nullptr;
    assert(CVPixelBufferCreate(nullptr, w, h, format, attrs, &buffer) == kCVReturnSuccess);
    IOSurfaceRef surface = CVPixelBufferGetIOSurface(buffer);
    assert(surface && IOSurfaceGetPlaneCount(surface) == 2);
    assert(CVPixelBufferLockBaseAddress(buffer, kCVPixelBufferLock_ReadOnly) == kCVReturnSuccess);
    const auto base = reinterpret_cast<uintptr_t>(IOSurfaceGetBaseAddress(surface));
    const auto y = reinterpret_cast<uintptr_t>(IOSurfaceGetBaseAddressOfPlane(surface, 0));
    const auto uv = reinterpret_cast<uintptr_t>(IOSurfaceGetBaseAddressOfPlane(surface, 1));
    const auto actual = IOSurfaceGetAllocSize(surface);
    assert(base && y >= base && uv > y && uv - base < actual);
    const size_t prefix = y - base;
    const size_t pages = (actual - prefix) / 4096;
    const size_t required = geometry.allocationBytes / 4096;
    std::printf("video-surface: prefix=%d %ux%u depth=%u request=%lld actual=%zu y=%zu uv=%zu pages=%zu/%zu\n",
                EXPECT_PREFIX, w, h, depth, static_cast<long long>(request), actual, prefix,
                size_t(uv - base), pages, required);
    assert(actual >= uint64_t(request));
    if (EXPECT_PREFIX) assert(pages >= required);
    assert(CVPixelBufferUnlockBaseAddress(buffer, kCVPixelBufferLock_ReadOnly) == kCVReturnSuccess);
    CVPixelBufferRelease(buffer);
    CFRelease(attrs);
    CFRelease(data);
}

int main() {
    measure(852, 480, 864, 480, 8);
    measure(1920, 1090, 1920, 1104, 8);
    measure(1920, 1080, 1920, 1088, 8);
    measure(1280, 720, 1280, 720, 10);
    measure(640, 360, 640, 368, 8);
}
