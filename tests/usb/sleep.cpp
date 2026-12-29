// SPDX-License-Identifier: GPL-2.0-only
#include <initializer_list>
#include "pm.inc"

static Sm8750Dwc3 usb;
static void off() { usb.setPowerState(sm8750power::kOff, nullptr); }
static void on() { usb.setPowerState(sm8750power::kOn, nullptr); }
static unsigned starts, restores, takeovers, disconnects;
static void (*duringRestore)();
static bool clocked = true, gResumeReady = true;
static uint32_t gDomainConfigured, gDomainNet, gSnpsId;
static uint64_t gWedgeSimAtMs;
static struct { unsigned smmu, wedgeSim; } gArgs;
namespace dwc3 { enum { DSTS, DCTL, GEVNTCOUNT }; }
static struct {
  unsigned rd(int) { return 0; }
  void note(const char *, ...) {}
} gHal;
static struct {
  bool sleepDisconnect() { ++disconnects; return true; }
} gGadget;

struct ColdHal {};
struct SleepPowerHal {};
static SleepPowerResult sleepPowerDown(SleepPowerHal &) { return {}; }
static SleepWakeResult sleepPowerUp(SleepPowerHal &)
{
  assert(!gSleepLock->held);
  ++restores;
  if (duringRestore) {
    auto callback = duringRestore;
    duringRestore = nullptr;
    callback();
  }
  return {clocked, clocked};
}
namespace cold {
constexpr unsigned kStepsDefault = 0, kStepBcr = 1;
struct Result {
  bool rptInit = false, phyInit = false;
  bool ok() const { return rptInit && phyInit; }
};
static Result coldStart(ColdHal &, unsigned) { ++starts; return {true, true}; }
}
static bool takeover(bool, bool) { ++takeovers; return true; }
static bool glueClocked() { return clocked; }
static bool coldMap() { return true; }
static bool identityVerify() { return true; }
static bool smmuSetup() { return true; }
static uint64_t nowNs() { return 0; }
static void lineOff() {}
static void dsb() {}
static void replayQscratch() {}
#include "worker.inc"

static void suspend()
{
  off();
  assert(!sleepStep() && gSleepDone == gSleepSeq && gSleepAsk == kAskNone);
  assert(gSleep.state() == SleepState::quiesced);
}

int main()
{
  gRunning = false;
  off();
  assert(gSleep.state() == SleepState::early);
  on();
  gRunning = true;
  assert(sleepStep() && !restores);

  for (bool timeout : {true, false}) {
    suspend();
    on();
    const unsigned before = restores;
    duringRestore = timeout ? +[] { off(); assert(gSleepAsk == kAskOff); on(); } : on;
    assert(sleepStep() && gSleepAsk == kAskOn);
    const bool usable = sleepStep();
    std::fprintf(stderr, "usb-sleep: timeout=%d restores=%u starts=%u usable=%d\n",
                 timeout, restores - before, starts - before, usable);
    assert(usable && gSleepAsk == kAskNone && restores == before + 1);
    assert(starts == restores && takeovers == restores);
  }

  suspend();
  on();
  duringRestore = on;
  clocked = false;
  assert(!sleepStep() && gSleepAsk == kAskOn && gSleep.state() == SleepState::quiesced);
  clocked = true;
  assert(sleepStep() && restores == 4 && takeovers == 3);

  suspend();
  on();
  duringRestore = off;
  assert(sleepStep() && gSleepAsk == kAskOff);
  assert(!sleepStep() && gSleepDone == gSleepSeq && disconnects == 5);
  on();
  assert(sleepStep() && restores == 6 && takeovers == 5 && !gSleepLock->held);
  std::puts("usb-sleep: duplicate wake, timed-out off, failed restore and retained off passed");
}
