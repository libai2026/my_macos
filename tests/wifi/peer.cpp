// SPDX-License-Identifier: GPL-2.0-only
// Reuse the upstream radio model and the real station machine. No live network.
#define main upstream_sta_tests
#include "tests/sta_host.cpp"
#undef main
#include <algorithm>
#include <cassert>

static auto receipt(const Model &m, uint32_t status)
{
    auto e = Model::fixed(kWmiTagPeerAssocConfEvent, {m.sta.options.vdevId, 0, 0, status});
    Model::macInto(e, 1, m.bssid());
    return e;
}

static void deliver(Model &m, const std::vector<uint8_t> &e)
{
    staOnEvent(m.sta, kWmiEvtPeerAssocConf, e.data(), uint32_t(e.size()), m.now);
}

static void untilPosted(Model &m)
{
    const auto end = m.now + 10000;
    while (m.now < end && !staFinished(m.sta) &&
           !(m.sta.step == kStaPeerAssoc && m.sta.peerAssocSent && !m.sta.outLength))
        m.turn();
    assert(m.sta.step == kStaPeerAssoc && m.sta.peerAssocSent && !m.sta.outLength);
    assert(!m.sta.peerAssocConf && m.commands.back() == kWmiCmdPeerAssoc);
}

static void start(Model &m, bool next = false)
{
    m.networks();
    m.confirmAssoc = false;
    auto options = fastOptions();
    if (!next) options.flags &= ~kStaFlagNextAp;
    m.begin(options);
    untilPosted(m);
}

static void nextCandidate(bool cancel)
{
    Model m;
    start(m, true);
    const auto old = receipt(m, 1);
    deliver(m, old);
    assert(m.sta.step == kStaTeardown && m.sta.nextCandidate && !m.upAid);
    m.turn();
    const auto phase = m.sta.tdPhase;
    deliver(m, receipt(m, 0));
    assert(!m.sta.peerAssocConf && m.sta.tdPhase == phase && staAppleAssociateResult(m.sta) == 0);
    if (cancel) {
        staStop(m.sta, m.now, 300);
        assert(m.run() == kStaStopped && staAppleAssociateResult(m.sta) == 2 && !m.upAid);
        assert(std::count(m.commands.begin(), m.commands.end(), kWmiCmdPeerCreate) == 1);
        return;
    }
    untilPosted(m);
    assert(m.sta.candAt == 1 && std::memcmp(m.bssid(), kAp24, 6) == 0);
    deliver(m, old);
    assert(m.sta.step == kStaPeerAssoc && !m.sta.peerAssocConf);
    deliver(m, receipt(m, 0));
    deliver(m, receipt(m, 1));
    assert(m.sta.peerAssocConf && m.run() == kStaDone);
    assert(std::memcmp(m.upBssid, kAp24, 6) == 0 && m.upAid == 5);
}

static void deadline()
{
    // In the worker, events are delivered before staRun evaluates the step deadline.
    for (int offset : {-1, 0, 1}) {
        Model m;
        start(m);
        m.now = m.sta.deadline + offset;
        m.event(0, kWmiEvtPeerAssocConf, receipt(m, 1));
        m.turn(0);
        assert(m.sta.step == kStaTeardown && !m.sta.peerAssocConf);
        assert(m.run() == kStaStopped && !m.upAid && m.peerDeleted && m.stopped);
    }
    Model m;
    start(m);
    m.now = m.sta.deadline;
    m.turn(0);
    assert(m.sta.step == kStaPeerAssoc && !m.upAid);
    m.turn(1);
    assert(m.sta.step == kStaVdevUp && m.upAid == 5 && m.hasReport(kStaRepPeerAssocConf, 0));
    deliver(m, receipt(m, 1));
    assert(!m.sta.peerAssocConf && m.run() == kStaDone);
}

static void samePeer(bool replace)
{
    Model m;
    WifiJoinRequest request;
    request.accept(1, m.now, 0);
    request.consume(m.now);
    start(m);
    const auto old = receipt(m, 1);
    assert(request.result(request.deadline - 1) == 0);
    if (replace) {
        request.accept(2, m.now, 0);
        assert(!request.finish(1, 2, m.now, 0) && request.canStart(m.now));
    } else {
        m.now = request.deadline;
        assert(request.result(m.now) == 9 && request.finish(1, 9, m.now, 0));
    }
    // Exercise the station stop used by the worker for replacement or expiry.
    staStop(m.sta, m.now, 300);
    deliver(m, old);
    assert(m.run() == kStaStopped && !m.upAid && m.sta.peerDeleted && m.sta.vdevStopped);
    if (!replace) return;

    request.consume(m.now);
    m.notSendTurns = 1;
    m.begin(fastOptions());
    while (m.now < request.deadline && m.sta.step != kStaPeerAssoc) m.turn();
    assert(m.sta.step == kStaPeerAssoc && m.sta.outLength);
    deliver(m, old);
    assert(!m.sta.peerAssocConf && m.sta.step == kStaPeerAssoc);
    untilPosted(m);
    // A matching old receipt and a fresh one have identical wire bytes. This
    // demonstrates the protocol limit, not a measured firmware reordering.
    assert(old == receipt(m, 1));
    deliver(m, old);
    assert(m.sta.step == kStaTeardown && m.sta.nextCandidate && !m.upAid);
    staStop(m.sta, m.now);
    assert(m.run() == kStaStopped);
}

int main()
{
    nextCandidate(false);
    nextCandidate(true);
    deadline();
    samePeer(false);
    samePeer(true);
    if (failures) return 1;
    std::puts("wifi-peer: candidate switch, stop, expiry and replacement passed; same-peer receipts indistinguishable");
}
