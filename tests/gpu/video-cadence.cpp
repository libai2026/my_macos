// SPDX-License-Identifier: GPL-2.0-only
// Replay synthetic work with upstream's Desk, power model and actual DCVS implementation.
// One submission per synthetic frame. Real WindowServer submissions need not be 1:1.
#include "GpuDesk.h"
#include "ErhaiGpuInputs.h"
#include <deque>

static const Adreno830Level levels[]=SM8750_GPU_BIN2_LEVELS;
static const A830DcvsTable table={levels, SM8750_GPU_BIN2_COUNT, kDdr, 12};

struct Result {
    double fps, mhz, highPct, busyPct, dragFps;
};

static Result replay(bool extra, uint32_t ceiling)
{
    resetAll();
    A830PowerState power;
    A830Recovery recovery;
    A830Dcvs dcvs;
    A830DcvsConfig config;
    config.acd=true;
    config.initialLevel=1;
    config.idleWindowMs=250;
    CHECK(power.init(A830PowerConfig{},gIo,gPowerEnv,gPowerOps)==kIOReturnSuccess);
    CHECK(recovery.init(A830RecoveryConfig{},gIo,gPowerEnv,gPowerOps,gRecoveryOps,&power)==kIOReturnSuccess);
    power.start(config.initialLevel,config.initialBus);
    CHECK(dcvs.init(config,table,gIo,gPowerEnv,gDcvsOps,&power,&recovery,nullptr)==kIOReturnSuccess);
    CHECK(dcvs.start()==kIOReturnSuccess);
    adreno830_dcvs_set_ceiling(ceiling);

    Desk desk(dcvs);
    // 4.1 M cycles is an estimate in #929. The phase and extra work are hypotheses.
    const Desk::Load video{.kcycles=4100,.startMs=3.5,.everyRefresh=2};
    const Desk::Load redraw{.kcycles=4100,.startMs=3.5};
    struct Request {uint64_t refresh; bool redraw, measured;};
    struct Stats {unsigned requested=0, skipped=0, shown=0, missedFirst=0;};
    Stats normal, added;
    std::deque<Request> queued;
    bool measuring=false;
    const auto play=[&](unsigned ms) {
        const auto end=gEnv.now+uint64_t(ms)*1000000;
        while(gEnv.now<end) {
            // An extra redraw between two regular frames once every 22 video frames.
            const auto refresh=gEnv.now/Desk::Refresh;
            const bool insert=extra && refresh%44==1;
            const auto &load=insert?redraw:video;
            const bool wanted=(refresh!=desk.refresh || desk.fresh) && refresh%load.everyRefresh==0 &&
                              gEnv.now%Desk::Refresh>=uint64_t(load.startMs*1e6);
            const auto frames=desk.frames, submissions=dcvs.submissions();
            desk.run(&load,Desk::Step/1e6);
            if(desk.frames!=frames) {
                CHECK(!queued.empty());
                const auto request=queued.front();
                queued.pop_front();
                if(request.measured) {
                    auto &stats=request.redraw?added:normal;
                    ++stats.shown;
                    if(refresh>request.refresh+1)++stats.missedFirst;
                }
            }
            if(wanted && measuring) {
                auto &stats=insert?added:normal;
                ++stats.requested;
                if(dcvs.submissions()==submissions)++stats.skipped;
            }
            if(dcvs.submissions()!=submissions) {
                CHECK(wanted);
                queued.push_back({refresh,insert,measuring});
            }
            CHECK(queued.size()==desk.shown.size());
        }
    };
    play(2000);
    measuring=true;
    desk.count();
    const auto before=dcvs.stats();
    const auto submits=dcvs.submissions();
    play(10000);
    const auto after=dcvs.stats();
    uint64_t high=0,total=0;
    for(unsigned i=0;i<=table.count;++i) {
        const auto ns=after.levelNs[i]-before.levelNs[i];
        total+=ns;
        if(i && levels[i-1].khz>=967000)high+=ns;
    }
    CHECK(total>0 && normal.shown>0);
    CHECK(normal.requested==600 && added.requested==(extra?27u:0u));
    CHECK(!normal.skipped && !added.skipped);
    Result result{desk.fps(),desk.mhz(),100.*high/total,100.*(after.busyNs-before.busyNs)/total,0};
    const auto count=dcvs.submissions()-submits;
    CHECK(count==normal.requested+added.requested);
    desk.count();
    const Desk::Load drag{.kcycles=4200,.ahead=1};
    desk.run(&drag,1000);
    result.dragFps=desk.fps();
    std::printf("Video extra=%d cap_khz=%u submits=%u fps=%.1f avg_mhz=%.1f ge967_pct=%.1f busy_pct=%.1f video_late=%u/%u extra_late=%u/%u drag_fps=%.1f\n",
                extra,ceiling,count,result.fps,result.mhz,result.highPct,result.busyPct,
                normal.missedFirst,normal.shown,added.missedFirst,added.shown,result.dragFps);
    adreno830_dcvs_set_ceiling(0);
    return result;
}

int main()
{
    const auto steady=replay(false,0);
    const auto mixed=replay(true,0);
    const auto capped=replay(true,525000);
    const auto low=replay(true,342000);
    CHECK(steady.fps>59 && steady.fps<61 && steady.highPct==0);
    CHECK(mixed.fps>62 && mixed.fps<64);
    CHECK(capped.mhz<=525 && low.mhz<=342 && capped.highPct==0 && low.highPct==0);
    CHECK(mixed.dragFps>112);
}
