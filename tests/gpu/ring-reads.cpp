// SPDX-License-Identifier: GPL-2.0-only
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <vector>

static std::vector<unsigned> submitted, retired;
static constexpr uint64_t GpuNow() { return 200000000; }
static constexpr uint64_t GpuNsToAbs(uint64_t t) { return t; }

struct Ring {
    unsigned id;
    uint32_t issued_, fence_[2];
#include "loads.inc"
};

struct State {
    enum : unsigned { Desktop = 0, Count = 4 };
    Ring ring_[Count]{};
    unsigned current_ = Desktop;
    uint64_t waiting_ = 0, until_ = 0, least_ = 0, charged_ = GpuNow() - 1;
    std::array<uint64_t, Count> used_{};
    bool working_ = false;
#include "policy.inc"
};
struct Original : State { void charge(uint64_t); unsigned turn(uint64_t *); };
struct Revised : State { void charge(uint64_t); unsigned turn(uint64_t *); };
#include "Original.inc"
#include "Revised.inc"

template<class T>
static unsigned decide(T &s, uint64_t &again, const std::vector<unsigned> &order)
{
    submitted.clear();
    retired.clear();
    const unsigned to = s.turn(&again);
    assert(submitted == order && retired == order);
    return to;
}

int main()
{
    unsigned cases = 0;
    for (unsigned on = 0; on < State::Count; ++on)
    for (unsigned mask = 0; mask < 16; ++mask)
    for (int delta : {-1, 0, 1})
    for (int share : {-1, 0, 1})
    for (bool working : {false, true})
    for (bool waiting : {false, true}) {
        Original old;
        old.current_ = on;
        old.working_ = working && on != State::Desktop;
        old.waiting_ = waiting ? GpuNow() - State::PatienceNs + delta : 0;
        old.until_ = GpuNow() + delta;
        std::vector<unsigned> order{on};
        if (on) order.insert(order.begin(), State::Desktop);
        for (unsigned r = 0; r < State::Count; ++r) {
            old.ring_[r] = {r, 7 + ((mask >> r) & 1), {0, 7}};
            old.used_[r] = 100 + (r == on ? State::AheadNs + share : 0);
            if (r && r != on) order.push_back(r);
        }
        Revised revised;
        static_cast<State &>(revised) = old;
        auto previous = order;
        if (!on) previous.insert(previous.begin(), State::Desktop);
        uint64_t before = 0, after = 0;
        const auto to = decide(old, before, previous);
        assert(decide(revised, after, order) == to && before == after);
        assert(revised.waiting_ == old.waiting_ && revised.working_ == old.working_);
        assert(revised.least_ == old.least_ && revised.charged_ == old.charged_ && revised.used_ == old.used_);
        ++cases;
    }
    std::printf("ring-reads: %u matched turns, desktop 5 -> 4 pairs, applications 4 -> 4\n", cases);
}
