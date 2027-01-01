// SPDX-License-Identifier: GPL-2.0-only
#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <errno.h>
#include <poll.h>
#include <stdio.h>
#include <sys/socket.h>
#include <time.h>
#include <unistd.h>
#include "EnterpriseState.h"
#include "HandshakeTimeout.h"
#include "SaeCrypto.h"

enum { ASSOC = SM8750_WIFI_8021X_STATE_ASSOCIATED, UP = SM8750_WIFI_8021X_STATE_AUTHORIZED,
       DOWN = SM8750_WIFI_8021X_STATE_IDLE, OTHER = 99, gSock = 12 };
struct step {
    int wait, at, events, result; // negative events/result inject poll/recv errors
    unsigned generation;
};
static const struct step *steps;
static size_t count, next;
static unsigned left, cleaned;
static int now;
static struct profile { int unused; } ps;

static int fake_clock(clockid_t id, struct timespec *ts)
{
    assert(id == CLOCK_MONOTONIC);
    if (now < 0) { errno = EINVAL; return -1; }
    ts->tv_sec = now / 1000;
    ts->tv_nsec = (now % 1000) * 1000000L;
    return 0;
}

static int fake_poll(struct pollfd *p, nfds_t n, int wait)
{
    assert(n == 1 && p->fd == gSock && p->events == POLLIN && next < count);
    const struct step *s = &steps[next++];
    assert(wait == s->wait);
    now = s->at;
    if (s->events < 0) { errno = -s->events; return -1; }
    p->revents = s->events;
    return !!s->events;
}

static ssize_t fake_recv(int fd, void *buf, size_t size, int flags)
{
    const struct step *s = &steps[next - 1];
    assert(fd == gSock && flags == MSG_DONTWAIT && (s->events & POLLIN));
    if (s->result < 0) { errno = -s->result; return -1; }
    if (!s->generation) return 0;
    struct sm8750_wifi_8021x_link link = {
        .state = s->result, .generation = s->generation, .aid = 1, .security = 1, .akm = 2
    };
    struct sm8750_wifi_8021x_hdr hd = { .type = SM8750_WIFI_8021X_LINK, .length = sizeof hd + sizeof link };
    if (s->result == OTHER) hd.type = SM8750_WIFI_8021X_RESULT;
    assert(size >= hd.length);
    memcpy(buf, &hd, sizeof hd);
    memcpy((char *)buf + sizeof hd, &link, sizeof link);
    return hd.length;
}

static void sock_send(void *ctx, int type, const struct sm8750_wifi_8021x_request *r,
                      size_t len, const void *tail, size_t extra)
{
    assert(!ctx && type == SM8750_WIFI_8021X_LEAVE && len == sizeof *r && !tail && !extra);
    assert(!left && r->generation && r->reason == 15);
    left = r->generation;
}

static void wipe(void *p, size_t n)
{
    if (p == &ps) ++cleaned;
    memset(p, 0, n);
}

#define say(...) ((void)0)
#define clock_gettime fake_clock
#define poll fake_poll
#define recv fake_recv
#include "run.inc"

static void check(const struct step *script, size_t length, bool once, int status, unsigned leave)
{
    steps = script;
    count = length;
    next = now = left = cleaned = 0;
    assert(replay(once) == status);
    assert(next == count && left == leave && cleaned == 1);
}

#define RUN(script, once, status, leave) check(script, sizeof(script) / sizeof(*script), once, status, leave)
int main(void)
{
    const struct step timeout[] = {
        {-1, 1000, POLLIN, ASSOC, 1}, {10000, 1400, -EINTR, 0, 0}, {9600, 2000, POLLIN, -EINTR, 0},
        {9000, 3500, POLLIN, -EAGAIN, 0}, {7500, 10999, 0, 0, 0}, {1, 11000, 0, 0, 0},
        {0, 11000, POLLIN, OTHER, 1}, {0, 11000, POLLIN, OTHER, 1},
        {0, 11000, 0, 0, 0}, {-1, 12000, POLLIN, DOWN, 1}
    };
    RUN(timeout, true, 0, 1);
    const struct step resume[] = {
        {-1, 1000, POLLIN, ASSOC, 2}, {10000, 81000, 0, 0, 0}, {0, 81000, POLLIN, UP, 2},
        {-1, 90000, POLLIN, DOWN, 2}, {-1, 95000, POLLIN, ASSOC, 3},
        {10000, 105000, -EINTR, 0, 0}, {0, 105000, POLLIN, -EWOULDBLOCK, 0}, {-1, 105010, POLLHUP, 0, 0}
    };
    RUN(resume, false, 1, 3);
    const struct step rejoin[] = {
        {-1, 1000, POLLIN, ASSOC, 4}, {10000, 11000, 0, 0, 0}, {0, 11000, POLLIN, ASSOC, 5},
        {10000, 12000, POLLIN | POLLHUP, DOWN, 5}
    };
    RUN(rejoin, true, 0, 0);
    const struct step closing[] = {
        {-1, 1000, POLLIN, ASSOC, 6}, {10000, 11000, 0, 0, 0}, {0, 11000, POLLIN | POLLERR, -EAGAIN, 0}
    };
    RUN(closing, false, 1, 0);
    const struct step faults[] = {
        {-1, 0, POLLNVAL, 0, 0}, {-1, 0, POLLERR, 0, 0}, {-1, 0, -EBADF, 0, 0},
        {-1, 0, POLLIN, -EIO, 0}, {-1, 0, POLLIN, 0, 0}, {-1, -1, POLLIN, ASSOC, 7}
    };
    for (size_t i = 0; i < sizeof faults / sizeof *faults; ++i) check(&faults[i], 1, true, 1, 0);
    puts("wifi-wait: idle, deadline, queued links, reconnect, interrupted reads and failure cleanup passed");
}
