// SPDX-License-Identifier: GPL-2.0-only
// #1072: the upstream timing and colour register models have separate clocks.
// Check each side of the handoff without inferring which frame reached the glass.
#define main upstreamRefreshTests
#include "tests/dpu_refresh_host.cpp"
#undef main
#include "DpuNightShift.h"
#include "tests/dpu_model.h"
#include <cassert>

using namespace sm8750dpu::pcc;

static const Mode &mode(unsigned hz)
{
    for (const Mode &m : kModes) if (m.hz == hz) return m;
    std::abort();
}

int main()
{
    Lit panel(0);
    const Mode *from = &mode(144);
    if (from != kModes) assert(!timing::change(panel, kCtl, kModes[0], *from));
    model::Dpu io;
    io.regs[ctlReg(0, kCtlLayerActive)] = 0xf;
    const LivePath path = readPath(io);
    PanelPcc base;
    assert(path.dspps == 0xf && capturePanelPcc(io, path, base));
    PanelPcc last = base;
    NightShift state;
    constexpr uint64_t one = 1ull << 32;
    const uint64_t warm[9] = {one, 0, 0, 0, one * 3 / 4, 0, 0, 0, one / 2};
    assert(state.setMatrix(warm) == NightShift::Input::accepted);
    const auto wanted = nightShiftPrograms(base, state);
    assert(updateNightShift(io, path, wanted, last, false).result.ok);
    unsigned switches = 0;
    for (unsigned cycle = 0; cycle < 6; ++cycle) {
        for (unsigned hz : {120u, 144u}) {
            const auto &to = mode(hz);
            assert(!timing::change(panel, kCtl, *from, to));
            assert(panel.scans(to) && !panel.mixed && !panel.flush);
            from = &to;
            // Synthetic partial loss, rotated across DSPPs. A software-only
            // equality check would leave the selected unit disabled.
            unsigned lost = switches % kDsppCount;
            io.pccShadow[lost][0] = io.pccActive[lost][0] = 0;
            const unsigned before = io.storesTo(ctlReg(0, kCtlFlush));
            assert(!updateNightShift(io, path, wanted, last, false).attempted);
            assert(!io.pccActive[lost][0]);
            const auto replay = updateNightShift(io, path, wanted, last, true);
            assert(replay.result.ok && replay.result.dspps == 0xf && same(last, wanted));
            assert(io.storesTo(ctlReg(0, kCtlFlush)) == before + 1);
            PanelPcc live;
            assert(capturePanelPcc(io, path, live) && same(live, wanted));
            ++switches;
        }
    }
    assert(!failures && io.refused.empty());
    std::printf("panel-color: %u switches, four DSPPs restored on each forced replay\n", switches);
}
