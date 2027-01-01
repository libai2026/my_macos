// SPDX-License-Identifier: GPL-2.0-only
#include "sim.inc"
#include <map>
#include <string>

struct Snapshot {
    std::map<std::string, bool> flags;
    std::map<std::string, uint64_t> timers;
    void setObject(const char *key, bool value) { assert(flags.emplace(key, value).second); }

    Snapshot(const ChargeModel &m, uint64_t clock) {
        [[maybe_unused]] constexpr bool kOSBooleanTrue = true, kOSBooleanFalse = false;
        [[maybe_unused]] auto *d = this;
        auto put = [&](const char *key, uint64_t value) { assert(timers.emplace(key, value).second); };
#include "publish.inc"
        assert(timers.size() == 2 && flags.size() == 3);
    }
};

int main() {
    Sim s;
    s.brick();
    s.f.usb.adapterType = 9;
    s.tick(1000);
    assert(s.m.pumpWant.session);
    s.f.pump.end = PumpStatus::Failed;
    s.tick(1000);
    const auto due = s.m.supply.pump.retryAt;
    assert(due > s.now);
    Snapshot silent(s.m, s.now);
    assert(silent.timers.at("BackoffMS") == 0 && silent.timers.at("SvoocBackoffMS") == due - s.now);
    assert(silent.flags.at("BrickIdTried") && !silent.flags.at("SvoocEvidence") && !silent.flags.at("SvoocReserved"));
    assert(Snapshot(s.m, due).timers.at("SvoocBackoffMS") == 0);
    s.run(60000);
    assert(!s.m.pumpWant.session && s.m.supply.reason == Supply::PumpDeclined);
    assert(Snapshot(s.m, s.now).timers.at("SvoocBackoffMS") == 0);
    s.f.usb.adapterType = 2;
    s.tick(1000);
    assert(s.m.pumpWant.session);

    Sim a;
    a.brick();
    a.tick(1000);
    a.f.pump.responded = a.f.pump.delivering = true;
    a.tick(1000);
    a.f.pump.delivering = false;
    a.f.pump.end = PumpStatus::Failed;
    a.tick(1000);
    a.tick(1000);
    Snapshot answered(a.m, a.now);
    assert(answered.flags.at("SvoocEvidence") && !answered.flags.at("BrickIdTried"));
    assert(a.m.supply.reason == Supply::PumpBackoff && answered.timers.at("SvoocBackoffMS") > 0);
    a.run(36000);
    assert(a.m.pumpWant.session);
    a.f.usb.online = a.f.port.connected = false;
    a.run(20000);
    assert(!Snapshot(a.m, a.now).flags.at("SvoocEvidence"));

    // Deliberately isolate independent timer, reservation and stale deadline fields.
    ChargeModel m{};
    m.supply.backoffUntil = 420;
    m.supply.pump.retryAt = 600;
    Snapshot stale(m, 400);
    assert(stale.timers.at("BackoffMS") == 20 && stale.timers.at("SvoocBackoffMS") == 0);
    m.supply.pump.backoff = m.supply.pump.reserved = true;
    Snapshot reserved(m, 400);
    assert(reserved.flags.at("SvoocReserved") && reserved.timers.at("SvoocBackoffMS") == 200);
    puts("charge: independent backoffs, BrickID probe, response, expiry and detach passed");
}
