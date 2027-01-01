// SPDX-License-Identifier: GPL-2.0-only
#include <cassert>
#include <cstdint>
#include <cstdio>

struct Power {
    bool grant=true, held=false;
    unsigned requests=0, releases=0;
    bool accessBegin(bool gx) {
        assert(gx && !held);
        ++requests;
        held=grant;
        return held;
    }
    void accessEnd(bool gx) {
        assert(gx && held);
        ++releases;
        held=false;
    }
};
struct Board { uint32_t irq_gpu=332; } board;
struct Irq {
    Power &power;
    bool polling=false, fallback=false, refuse=false;
    unsigned attempts=0;
    bool polled() const { return polling; }
    bool off() const { return fallback; }
    int setUserEnabled(bool enabled, uint32_t line) {
        assert(power.held && line==board.irq_gpu && enabled==polling);
        ++attempts;
        if(refuse)return -1;
        polling=!enabled;
        return 0;
    }
};
struct Device {
    Power power_state;
    Irq irq{power_state};
    Board *board=&::board;
} g830;
uint32_t runtimeIrqWanted=1;
unsigned faultPolls=0;
#include "transition.inc"

int main() {
    auto &irq=g830.irq;
    auto &p=g830.power_state;
    auto poll=[&](bool wanted, unsigned requests, unsigned switches, bool polled) {
        const unsigned before=faultPolls;
        runtimeIrqWanted=wanted;
        dcvsPollFaults(nullptr);
        assert(faultPolls==before+1 && !p.held && p.requests==requests);
        assert(p.releases==switches && irq.attempts==switches && irq.polling==polled);
    };
    poll(true,0,0,false);
    p.grant=false;
    poll(false,1,0,false);
    p.grant=true;
    poll(false,2,1,true);
    poll(false,2,1,true);
    irq.fallback=true;
    poll(true,2,1,true);
    irq.fallback=false;
    irq.refuse=true;
    poll(true,3,2,true);
    irq.refuse=false;
    poll(true,4,3,false);
    poll(true,4,3,false);
    std::puts("gpu-irq: 8 polls, 4 GX requests, 3 balanced transitions attempted");
}
