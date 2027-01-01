// SPDX-License-Identifier: GPL-2.0-only
// Reuse the pinned upstream EDID encoder, AUX sink and link model.
#define main upstreamDpTests
#include "tests/dp_d0_host.cpp"
#undef main

// Synthetic Type I timings for the four cases in upstream #1056.
// Keep the 160 x 41 blanking of the model's 2560x1440 timing. DisplayID
// encodes each dimension minus one, and the clock in units of 10 kHz.
static Block wideDisplayId(uint8_t product, uint8_t length)
{
    Block block{0x70, 0x12, length, product, 0, 3, 1, 60};
    const auto model = displayIdTimingBlock(false);
    size_t pos = 8;
    for (unsigned hz : {60u, 70u, 30u}) {
        std::copy_n(model.begin() + 8, 20, block.begin() + pos);
        const unsigned clock = (5120 + 160) * (1440 + 41) * hz / 10000 - 1;
        block[pos] = uint8_t(clock);
        block[pos + 1] = uint8_t(clock >> 8);
        block[pos + 2] = uint8_t(clock >> 16);
        block[pos + 4] = uint8_t(5120 - 1);
        block[pos + 5] = uint8_t((5120 - 1) >> 8);
        pos += 20;
    }
    sealDisplayId(block);
    return block;
}

int main()
{
    constexpr DpTiming base{266640, 3840, 160, 48, 32, 1080, 31, 3, 5, true, false};
    Block cta{2, 3, 4, 0};
    seal(cta.data());
    for (unsigned product : {0u, 3u}) {
        for (unsigned length : {63u, 121u}) {
            const auto bytes = wireEdid({baseBlock(base, 2), cta, wideDisplayId(product, length)});
            EdidInfo info{};
            const auto status = parseEdid(bytes.data(), bytes.size(), info);
            const bool accepted = status == Edid::Ok;
            // Require the valid control. Report progress on the other inputs
            // without making rejection a requirement for future drivers.
            if (product == 3 && length == 63) CHECK(accepted);
            CHECK(accepted || status == Edid::BadExtension);

            // With HBR2 x4 available, the base mode needs only HBR x4.
            HotplugSink sink{{{accepted ? kDpHbr2Khz : kDpHbrKhz, 4}}};
            sink.edid = bytes;
            DpHotplug port;
            CHECK(port.hpd(sink, true, false, 4) == Hotplug::Active);
            unsigned width = 0;
            const auto &modes = port.modes();
            for (size_t i = 0; i < modes.count; ++i)
                width = std::max(width, unsigned(modes.modes[i].horizontal.active));
            CHECK(width == (accepted ? 5120u : 3840u));
            CHECK(modes.count == (accepted ? 4u : 1u));
            std::printf("displayid: product=%u payload=%u full=%s width=%u modes=%zu\n",
                        product, length, accepted ? "OK" : "rejected", width, modes.count);
        }
    }
    return failures != 0;
}
