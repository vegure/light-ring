#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "lr/controller.h"
#include "lr/ring.h"

/* Corresponds to a live Codex lease, 11 of 12 tasks, 75% / 50% remaining. */
static const uint8_t sample[] = {
    1, 1, 2, 4, 0x78, 0x56, 0x34, 0x12, 0xff, 0xff, 11, 0, 12, 0, 75, 50, 42, 0, 0, 0
};

static void wire(void)
{
    lr_agent_frame f;
    lr_agent_stream stream = {0};
    uint8_t b[LR_AGENT_LEN];
    assert(!lr_agent_decode(NULL, 0, &f));
    assert(!lr_agent_decode(sample, sizeof(sample), NULL));
    for (size_t n = 0; n <= 64; ++n) {
        assert(lr_agent_decode(sample, n, &f) == (n == 20));
    }
    assert(f.token == 0x12345678 && f.seq == 65535 && f.done == 11 && f.total == 12);
    assert(f.provider == 1 && f.state == 2 && f.flags == 4 && f.volume == 42);
    static const uint8_t bad[][2] = {
        {0, 0}, {0, 2}, {1, 2}, {1, 3}, {2, 9}, {3, 16}, {10, 13}, {12, 0},
        {14, 101}, {15, 254}, {16, 101}, {17, 1}, {18, 1}, {19, 1}
    };
    for (size_t i = 0; i < sizeof(bad) / sizeof(bad[0]); ++i) {
        memcpy(b, sample, sizeof(b));
        b[bad[i][0]] = bad[i][1];
        assert(!lr_agent_receive(&stream, b, sizeof(b), 0) && !stream.seen);
    }
    memcpy(b, sample, sizeof(b));
    b[1] = 0;
    assert(lr_agent_decode(b, sizeof(b), &f) && f.provider == 0);
    memset(b + 4, 0, 4);
    assert(!lr_agent_decode(b, sizeof(b), &f));
    assert(lr_agent_receive(&stream, sample, sizeof(sample), 800));
    assert(!lr_agent_receive(&stream, sample, sizeof(sample), 5000));
    assert(!lr_agent_fresh(&stream, 6800));
    assert(!lr_agent_receive(&stream, sample, sizeof(sample), 8000));
    memcpy(b, sample, sizeof(b));
    b[8] = b[9] = 0;
    b[14] = b[15] = 255;
    assert(lr_agent_receive(&stream, b, sizeof(b), UINT32_MAX - 9));
    assert(!lr_agent_receive(&stream, sample, sizeof(sample), 5000));
    b[9] = 128;
    assert(!lr_agent_receive(&stream, b, sizeof(b), 70));
    assert(lr_agent_fresh(&stream, 5989));
    assert(!lr_agent_fresh(&stream, 5990));
    const uint8_t event[] = {
        1, 3, 255, 0, 0x78, 0x56, 0x34, 0x12, 0x22, 0x11, 0x44, 0x33, 0, 0, 0, 0, 0, 0, 0, 0
    };
    assert(!lr_agent_event(b, 0, f.token, 1, 1));
    assert(!lr_agent_event(b, 6, f.token, 1, 1));
    assert(!lr_agent_event(b, 3, 0, 1, 1));
    assert(lr_agent_event(b, LR_AGENT_ASK_QUOTA, f.token, 1, 1) && b[1] == 2);
    assert(lr_agent_event(b, LR_AGENT_BEGIN, f.token, 0x1122, 0x3344));
    assert(!memcmp(event, b, sizeof(b)));
}

static bool lit(lr_rgb rgb)
{
    return rgb.r || rgb.g || rgb.b;
}

static int lit_count(const lr_rgb *rgb, int ring)
{
    int n = 0;
    const lr_ring_def *r = lr_rings + ring;
    for (int i = 0; i < r->count; ++i) n += lit(rgb[r->first + i]);
    return n;
}

static void pixels(void)
{
    uint8_t b[LR_AGENT_LEN];
    memcpy(b, sample, sizeof(b));
    lr_rgb frame[LR_LED_COUNT], preview[LR_LED_COUNT];
    lr_agent_frame f;
    assert(lr_agent_decode(b, sizeof(b), &f));
    lr_agent_render(&f, 0, 100, frame);
    assert(lit_count(frame, 0) == 33 && lit_count(frame, 1) > 0);
    b[3] = LR_AGENT_QUOTA;
    assert(lr_agent_decode(b, sizeof(b), &f));
    assert(!lr_agent_preview(b, 20, 0, 20, (uint8_t *)preview, 227));
    assert(!lr_agent_preview(b, 18, 0, 20, (uint8_t *)preview, sizeof(preview)));
    assert(lr_frame_current_ma(preview) == 0);
    assert(lr_agent_preview(NULL, 0, 0, 100, (uint8_t *)preview, sizeof(preview)));
    assert(lit_count(preview, 0) == 1);
    for (unsigned cap = 10; cap <= 100; ++cap) {
        lr_agent_render(&f, 0, cap, frame);
        assert(lr_agent_preview(b, 20, 0, cap, (uint8_t *)preview, sizeof(preview)));
        assert(!memcmp(frame, preview, sizeof(frame)));
        assert(lit_count(frame, 0) == 27 && lit_count(frame, 1) == 12 && !lit_count(frame, 2));
        assert(lit(frame[8]) && !lit(frame[9]) && lit(frame[42]) && !lit(frame[43]));
        assert(lr_frame_current_ma(frame) <= cap);
    }
    f.short_left = 255;
    f.week_left = 0;
    lr_agent_render(&f, 0, 30, frame);
    assert(!lit_count(frame, 0) && !lit_count(frame, 1) && lit_count(frame, 2) == 2);
    assert(frame[64].g && !frame[72].g);
    f.flags |= LR_AGENT_MIC;
    f.volume = 100;
    lr_agent_render(&f, 0, 30, frame);
    assert(lit_count(frame, 2) == 16 && !lit_count(frame, 0) && !lit_count(frame, 1));
    f.state = LR_AGENT_APPROVAL;
    lr_agent_render(&f, 0, 30, frame);
    assert(!lit_count(frame, 2) && lit_count(frame, 0) == 12);
    f.flags = 0;
    const unsigned budgets[] = {0, 1, 3, 10, 15, 30, 100, 500};
    for (int state = 0; state <= LR_AGENT_STOPPED; ++state) {
        f.state = state;
        for (int t = 0; t < 7000; t += 20) {
            for (size_t i = 0; i < sizeof(budgets) / sizeof(budgets[0]); ++i) {
                lr_agent_render(&f, t, budgets[i], frame);
                unsigned current = lr_frame_current_ma(frame);
                assert(current <= budgets[i] && current <= 30);
            }
        }
    }
}

typedef struct {
    lr_agent_controller c;
    lr_app app;
    lr_app_input in;
    lr_app_output out;
    lr_agent_peer peer;
    lr_agent_command cmd;
    uint32_t now, n, pairs, forgets;
    bool imu, heartbeat;
    uint8_t events[12][LR_AGENT_LEN];
} bench;

static void init(bench *s)
{
    memset(s, 0, sizeof(*s));
    s->imu = s->heartbeat = true;
    s->peer.ready = s->peer.paired = true;
    s->peer.generation = 1;
    assert(lr_agent_receive(&s->peer.stream, sample, sizeof(sample), 0));
    s->in = (lr_app_input){
        .accel = {0, 0, 1}, .dt_ms = 10, .elapsed_ms = 10,
        .power = {.cap_ma = 500, .boost_ready = true}
    };
    lr_app_init(&s->app, NULL, LR_WAKE_COLD);
    lr_agent_controller_init(&s->c, LR_WAKE_COLD);
}

static void run(bench *s, int ms, bool down)
{
    s->in.key_down = down;
    for (int t = 0; t < ms; t += 10) {
        s->now += 10;
        if (s->heartbeat && s->now % 2000 == 0) {
            s->peer.stream.received_ms = s->now;
            ++s->peer.stream.frame.seq;
        }
        lr_agent_step(&s->c, &s->app, &s->in, &s->out, &s->peer, s->now, s->imu, &s->cmd);
        if (s->cmd.notify) {
            assert(s->n < 12);
            memcpy(s->events[s->n++], s->cmd.bytes, LR_AGENT_LEN);
        }
        s->pairs += s->cmd.pair;
        s->forgets += s->cmd.forget;
        assert(lr_frame_current_ma(s->out.frame) <= s->in.power.cap_ma);
        if (!s->c.offline) {
            assert(!s->out.mic_on && !s->out.mag_on);
            assert(lr_frame_current_ma(s->out.frame) <= 30);
        }
        if (s->out.sleep != LR_SLEEP_NONE) break;
    }
}

static void tap(bench *s)
{
    run(s, 80, true);
    run(s, 80, false);
}

static void gestures(void)
{
    bench s;
    init(&s);
    tap(&s);
    run(&s, 320, false);
    assert(s.n == 1 && s.events[0][1] == LR_AGENT_NEXT);
    tap(&s);
    tap(&s);
    run(&s, 320, false);
    assert(s.n == 2 && s.events[1][1] == LR_AGENT_ASK_QUOTA);
    run(&s, 500, true);
    assert(s.n == 2);
    run(&s, 100, true);
    assert(s.c.recording && s.n == 3 && s.events[2][1] == LR_AGENT_BEGIN);
    run(&s, 100, false);
    assert(!s.c.recording && s.n == 4 && s.events[3][1] == LR_AGENT_END);
    assert(!memcmp(s.events[2] + 10, s.events[3] + 10, 2));
    assert(s.events[2][8] + 1 == s.events[3][8]);
    run(&s, 8300, true);
    run(&s, 400, false);
    assert(s.n == 6 && s.events[5][1] == LR_AGENT_CANCEL && s.out.sleep == LR_SLEEP_NONE);
    tap(&s);
    run(&s, 1700, true);
    run(&s, 400, false);
    assert(s.c.offline && s.n == 6 && !s.cmd.enable);
    for (int i = 1; i <= LR_PLAY_COUNT; ++i) {
        tap(&s);
        run(&s, 400, false);
        assert(s.app.settings.play == i % LR_PLAY_COUNT);
    }
    tap(&s);
    run(&s, 1700, true);
    run(&s, 400, false);
    assert(!s.c.offline && s.n == 6 && s.cmd.enable);
    init(&s);
    s.peer.paired = false;
    run(&s, 1800, true);
    assert(!s.pairs);
    run(&s, 500, true);
    run(&s, 400, false);
    assert(s.pairs == 1 && !s.n);
    init(&s);
    s.in.accel.z = -1;
    run(&s, 1700, true);
    run(&s, 200, false);
    assert(!s.n && !s.forgets && s.out.sleep == LR_SLEEP_OFF);
    for (int expire = 0; expire < 2; ++expire) {
        init(&s);
        s.in.accel.z = -1;
        run(&s, 8200, true);
        run(&s, 200, false);
        assert(s.c.reset_pending && !s.forgets && !s.n);
        s.in.accel.z = 1;
        run(&s, expire ? 11000 : 100, false);
        tap(&s);
        tap(&s);
        assert(s.forgets == (unsigned)!expire && !s.c.reset_pending);
    }
}

static void safety(void)
{
    bench s;
    for (int scenario = 0; scenario < 11; ++scenario) {
        init(&s);
        run(&s, 800, true);
        assert(s.n == 1 && s.c.recording);
        switch (scenario) {
        case 0: s.peer.stream.frame.token = 88; break;
        case 1: ++s.peer.generation; break;
        case 2: s.peer.stream.frame.flags = 0; break;
        case 3: s.peer.stream = (lr_agent_stream){0}; break;
        case 4: s.in.accel.z = -1; break;
        case 5: s.imu = false; break;
        case 6: s.in.power.cap_ma = 30; break;
        case 7: s.in.power.rilim_blocked = true; break;
        case 8: s.in.power.cap_ma = 0; break;
        case 9: s.in.elapsed_ms = 160; break;
        case 10: s.peer.stream.frame.state = LR_AGENT_APPROVAL; break;
        }
        run(&s, 1000, true);
        run(&s, 500, false);
        assert(s.n == 2 && !s.c.recording && s.events[1][1] == LR_AGENT_CANCEL);
        assert(!memcmp(s.events[0] + 4, s.events[1] + 4, 4));
        assert(!memcmp(s.events[0] + 10, s.events[1] + 10, 2));
    }
    init(&s);
    s.peer.stream.frame.flags = 0;
    run(&s, 300, true);
    s.peer.stream.frame.flags = LR_AGENT_ARMED;
    run(&s, 500, true);
    run(&s, 400, false);
    assert(!s.n && !s.c.recording);
    init(&s);
    s.in.power = (lr_power_limit){.cap_ma = 0, .shutdown = true};
    run(&s, 10, false);
    assert(!s.cmd.enable && s.out.sleep == LR_SLEEP_OFF);
    init(&s);
    s.in.external_power = true;
    s.in.power = (lr_power_limit){0};
    run(&s, 310000, false);
    assert(s.out.sleep == LR_SLEEP_NONE && !s.cmd.enable && !lr_frame_current_ma(s.out.frame));
    init(&s);
    s.in.external_power = true;
    s.in.power = (lr_power_limit){.cap_ma = 30};
    run(&s, 700, true);
    assert(!s.n && !s.cmd.enable);
    s.in.power = (lr_power_limit){.cap_ma = 100, .rilim = true};
    run(&s, 500, false);
    run(&s, 700, true);
    assert(s.n == 1 && s.cmd.enable);
    init(&s);
    s.heartbeat = false;
    run(&s, 5550, false);
    run(&s, 1000, true);
    run(&s, 200, false);
    assert(!s.n && !s.c.recording);
    run(&s, LR_IDLE_TIMEOUT_MS + 100, false);
    assert(s.out.sleep == LR_SLEEP_STANDBY && !s.cmd.enable);
}

static void endurance(void)
{
    bench s;
    init(&s);
    s.peer.stream.frame.state = LR_AGENT_IDLE;
    unsigned on = 0;
    const unsigned ticks = 8 * 3600 * 100;
    for (unsigned i = 0; i < ticks; ++i) {
        run(&s, 10, false);
        on += !!lr_frame_current_ma(s.out.frame);
        assert(s.out.sleep == LR_SLEEP_NONE && s.cmd.enable && !s.n);
    }
    assert(on == ticks / 5 && !s.app.settings.level && !s.app.boost_ms);
    printf("8 h logical idle: %u ticks, %u VLED-on ticks. No battery, thermal or BLE measurement.\n",
           ticks, on);
    /* Integrate actual post-limit RGB codes, not the rounded peak guard.
     * 12 s shows duty cycling and the one-shot successful-completion effect. */
    const char *names[] = {"unknown", "idle", "running11of12", "input", "approval", "service",
                           "success", "failed", "stopped", "quota75and50", "mic42"};
    lr_agent_frame f;
    assert(lr_agent_decode(sample, sizeof(sample), &f));
    for (unsigned kind = 0; kind < sizeof(names) / sizeof(*names); ++kind) {
        f.state = kind <= LR_AGENT_STOPPED ? kind : LR_AGENT_IDLE;
        f.flags = kind == 9 ? LR_AGENT_QUOTA : (kind == 10 ? LR_AGENT_MIC : 0);
        unsigned codes = 0, powered = 0;
        for (unsigned i = 0; i < 600; ++i) {
            lr_rgb frame[LR_LED_COUNT];
            lr_agent_render(&f, 20 * i, 100, frame);
            powered += !!lr_frame_current_ma(frame);
            for (unsigned j = 0; j < LR_LED_COUNT; ++j)
                codes += frame[j].r + frame[j].g + frame[j].b;
        }
        unsigned mean_ua = (codes * (uint64_t)LR_LED_CHANNEL_MA * 1000u) / (600u * 255u);
        if (kind == LR_AGENT_IDLE) assert(powered == 120 && mean_ua < 300);
        printf("estimate %s %u uA RGB %u of 600 frames lit\n", names[kind], mean_ua, powered);
    }
}

int main(int argc, char **argv)
{
    if (argc != 2) return 2;
    if (!strcmp(argv[1], "wire")) wire();
    else if (!strcmp(argv[1], "pixels")) pixels();
    else if (!strcmp(argv[1], "gestures")) gestures();
    else if (!strcmp(argv[1], "safety")) safety();
    else if (!strcmp(argv[1], "endurance")) endurance();
    else return 2;
    printf("PASS %s\n", argv[1]);
    return 0;
}
