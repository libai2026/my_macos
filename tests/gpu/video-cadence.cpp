// SPDX-License-Identifier: GPL-2.0-only
// Replay synthetic work with upstream's Desk, power model and actual DCVS implementation.
// One submission per synthetic frame. Real WindowServer submissions need not be 1:1.
#include "GpuDesk.h"
#include "ErhaiGpuInputs.h"
#include <deque>
#include <string>
#include <string_view>

static const Adreno830Level levels[]=SM8750_GPU_BIN2_LEVELS;
static const A830DcvsTable table={levels, SM8750_GPU_BIN2_COUNT, kDdr, 12};

struct Result {
    double fps, mhz, highPct, busyPct;
    unsigned firstDrag, drag, missedFirst;
    unsigned fiveRefreshGaps=0, changedGaps=0;
};

struct Scenario {
    const char *name;
    Desk::Load load;
    std::string_view pattern; // One character per refresh, 1 requests a frame.
    unsigned expected, warmMs=2000, sampleMs=10000;
    unsigned extraPeriod=0, expectedExtra=0;
};

static Result replay(const Scenario &scene, uint32_t ceiling=0)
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
    const Desk::Load drag{.kcycles=4200,.ahead=1};
    enum Phase {Warm, Video, Drag};
    struct Stats {unsigned requested=0, skipped=0, shown=0, missedFirst=0;};
    struct Request {uint64_t refresh; Stats *stats;};
    Stats normal, added, animation;
    std::deque<Request> queued;
    uint64_t prevRequest=0, prevShown=0;
    unsigned fiveRefreshGaps=0, changedGaps=0;
    const auto play=[&](unsigned ms, Phase phase) {
        const auto end=gEnv.now+uint64_t(ms)*1000000;
        while(gEnv.now<end) {
            const auto refresh=gEnv.now/Desk::Refresh;
            const bool insert=scene.extraPeriod && refresh%scene.extraPeriod==1;
            const bool draw=phase==Drag || insert || scene.pattern[refresh%scene.pattern.size()]=='1';
            Stats *stats=phase==Warm?nullptr:phase==Drag?&animation:insert?&added:&normal;
            const auto &load=phase==Drag?drag:scene.load;
            const bool wanted=draw && (refresh!=desk.refresh || desk.fresh) &&
                              gEnv.now%Desk::Refresh>=uint64_t(load.startMs*1e6);
            const auto frames=desk.frames, submissions=dcvs.submissions();
            desk.run(draw?&load:nullptr,Desk::Step/1e6);
            if(desk.frames!=frames) {
                CHECK(!queued.empty());
                const auto request=queued.front();
                queued.pop_front();
                // A queued video frame can be displayed after the switch. It is not a drag frame.
                if(request.stats && (phase!=Drag || request.stats==&animation)) {
                    if(request.stats==&normal) {
                        if(normal.shown) {
                            const auto planned=request.refresh-prevRequest;
                            if(planned==5)++fiveRefreshGaps;
                            if(refresh-prevShown!=planned)++changedGaps;
                        }
                        prevRequest=request.refresh;
                        prevShown=refresh;
                    }
                    ++request.stats->shown;
                    if(refresh>request.refresh+1)++request.stats->missedFirst;
                }
            }
            if(wanted && stats) {
                ++stats->requested;
                if(dcvs.submissions()==submissions)++stats->skipped;
            }
            if(dcvs.submissions()!=submissions) {
                CHECK(wanted);
                queued.push_back({refresh,stats});
            }
            CHECK(queued.size()==desk.shown.size());
        }
    };
    play(scene.warmMs,Warm);
    desk.count();
    const auto before=dcvs.stats();
    const auto submits=dcvs.submissions();
    play(scene.sampleMs,Video);
    const auto after=dcvs.stats();
    uint64_t high=0,total=0;
    for(unsigned i=0;i<=table.count;++i) {
        const auto ns=after.levelNs[i]-before.levelNs[i];
        total+=ns;
        if(i && levels[i-1].khz>=967000)high+=ns;
    }
    CHECK(total>0 && normal.shown>0);
    CHECK(normal.requested==scene.expected && added.requested==scene.expectedExtra);
    CHECK(!normal.skipped && !added.skipped);
    if(scene.extraPeriod==18)
        CHECK(normal.shown==scene.expected && added.shown==scene.expectedExtra && !added.missedFirst);
    Result result{desk.fps(),desk.mhz(),100.*high/total,100.*(after.busyNs-before.busyNs)/total,0,0,normal.missedFirst};
    result.fiveRefreshGaps=fiveRefreshGaps;
    result.changedGaps=changedGaps;
    const auto count=dcvs.submissions()-submits;
    CHECK(count==normal.requested+added.requested);
    play(250,Drag);
    result.firstDrag=animation.shown;
    play(750,Drag);
    result.drag=animation.shown;
    CHECK(animation.requested==120);
    std::printf("Video scene=%s cap_khz=%u submits=%u fps=%.1f avg_mhz=%.1f ge967_pct=%.1f busy_pct=%.1f video_late=%u/%u extra_late=%u/%u drag_250ms=%u drag_1s=%u drag_skipped=%u\n",
                scene.name,ceiling,count,result.fps,result.mhz,result.highPct,result.busyPct,
                normal.missedFirst,normal.shown,added.missedFirst,added.shown,result.firstDrag,result.drag,animation.skipped);
    std::printf("Cadence scene=%s cap_khz=%u planned_5=%u changed=%u/%u\n",
                scene.name,ceiling,fiveRefreshGaps,changedGaps,normal.shown-1);
    // Keep slumber disabled in this model to isolate DCVS after motion stops.
    // Count attempted GMU votes too, so rejected duplicate requests cannot hide.
    if (std::string_view(scene.name)=="steady") {
        desk.run(nullptr, 1500);
        CHECK(desk.gpu.empty() && desk.shown.empty() && power.phase()==A830PowerActive);
        const auto votes=gOps.count("perfVote");
        const auto windows=dcvs.stats().windows;
        const auto beforeIdle=dcvs.submissions();
        desk.run(nullptr, 1000);
        CHECK(power.phase()==A830PowerActive && dcvs.submissions()==beforeIdle);
        CHECK(dcvs.stats().windows>windows && gOps.count("perfVote")==votes);
        desk.run(&drag, 250);
        CHECK(dcvs.submissions()>beforeIdle && gOps.count("perfVote")>votes);
        std::puts("gpu-idle: no repeat GMU vote during 1 s active idle, resumed on drag");
    }
    adreno830_dcvs_set_ceiling(0);
    return result;
}

int main()
{
    // 4.1 M cycles is an estimate in #929. The phase and extra work are hypotheses.
    const Desk::Load video{.kcycles=4100,.startMs=3.5};
    const Scenario extra{"redraw",video,"10",600,2000,10000,44,27};
    const auto steady=replay({"steady",video,"10",600});
    const auto mixed=replay(extra);
    const auto capped=replay(extra,525000);
    const auto low=replay(extra,342000);
    const auto alternating=replay({"2-1",video,"101",800});
    const auto uneven=replay({"2-2-1",video,"10101",720});
    const auto fixed=replay({"fixed",{.kcycles=1000,.fixedMs=7.5},"10",300,1500,5000});
    const auto late=replay({"offset",{.kcycles=500,.fixedMs=6,.startMs=4.5},"10",300,1500,5000});
    // Nine video frames between redraws can just qualify for a relaxed deadline.
    const auto frequent=replay({"redraw18",video,"10",300,1500,5000,18,33});
    // At ideal 120 Hz, 30000/1001 fps spans 1001 refreshes per 250 frames.
    // Round each presentation timestamp up, not each frame duration.
    std::string fractional(1001,'0');
    for(unsigned i=0;i<250;++i)fractional[(i*1001+249)/250]='1';
    const auto integerRate=replay({"30",video,"1000",751,1500,25025});
    const auto fractionalRate=replay({"30000/1001",video,fractional,750,1500,25025});
    CHECK(integerRate.fiveRefreshGaps==0 && fractionalRate.fiveRefreshGaps==3);
    CHECK(integerRate.changedGaps==0 && fractionalRate.changedGaps==0);
    CHECK(steady.changedGaps==0 && mixed.changedGaps<=50);
    CHECK(frequent.missedFirst==0);
    CHECK(steady.fps>59 && steady.fps<61 && steady.highPct==0);
    CHECK(mixed.fps>62 && mixed.fps<64);
    CHECK(capped.mhz<=525 && low.mhz<=342 && capped.highPct==0 && low.highPct==0);
    CHECK(alternating.fps>79 && uneven.fps>71 && fixed.fps>59 && late.fps>59);
    CHECK(alternating.missedFirst==0 && uneven.missedFirst==0);
    CHECK(mixed.missedFirst<=271);
    // The 30th and 120th requests can only appear after the measurement ends.
    for(const auto &r:{steady,mixed,alternating,uneven,fixed,late,frequent,integerRate,fractionalRate})
        CHECK(r.firstDrag==29 && r.drag==119);
    CHECK(capped.firstDrag<steady.firstDrag && low.firstDrag<steady.firstDrag);
}
