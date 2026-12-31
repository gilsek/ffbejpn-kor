#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>

namespace w6 {
// All clocks are monotonic microseconds. Counters are main-thread only.
struct Gaps {
    uint64_t last{}, longest{}, start{}, end{}, intervals{}, over[4]{};
    void tick(uint64_t now) {
        if (last && now >= last) {
            uint64_t dt = now - last;
            ++intervals;
            if (dt > longest) { longest = dt; start = last; end = now; }
            constexpr unsigned limits[] = {50000, 100000, 250000, 500000};
            for (unsigned i = 0; i != 4; ++i) over[i] += dt > limits[i];
        }
        last = now;
    }
    void emit(bool master, uint64_t epoch) const {
        w1_emit(master ? "w6_m_gap" : "w6_l_gap", longest,
                start >= epoch ? start - epoch : 0, end >= epoch ? end - epoch : 0);
        w1_emit(master ? "w6_m_50" : "w6_l_50", intervals, over[0], over[1]);
        w1_emit(master ? "w6_m_250" : "w6_l_250", over[2], over[3], 0);
    }
};

struct Motion {
    uint64_t cells{}, changes{}, samples{}, advances{};
    uint32_t cell{}, loops{};
    double frame{}, frames{}, seconds{};
    void bird(uint32_t index) {
        if (cells++ && cell != index) ++changes;
        cell = index;
    }
    // 0x794e4c..0x794f80 stores a fractional frame, not seconds. Account
    // for wrapping with the actual loop counter, frame count and animation FPS.
    void sprite(float next, uint32_t turns, int length, int rate) {
        if (!std::isfinite(next) || next < 0 || next >= length || rate <= 0) return;
        if (samples++ && turns >= loops && turns - loops <= 1024) {
            double delta = double(next) - frame + double(turns - loops) * length;
            if (delta > 0) { ++advances; frames += delta; seconds += delta / rate; }
        }
        frame = next;
        loops = turns;
    }
    void emit() const {
        w1_emit("w6_chocobo", cells, changes, samples);
        w1_emit("w6_sprite", advances, std::llround(frames * 1000), std::llround(seconds * 1e6));
    }
};

struct Frames {
    Gaps login{}, master{};
    bool measuring{}, loading{}, finishLogin{}, finishMaster{}, closed{};
    uint64_t start{}, work{}, overhead{2667}, total{}, peak{}, slices{}, yields{}, guards{};
    Motion animation{};

    void begin(uint64_t now) {
        start = now;
        work = 0;
        if (loading) {
            master.tick(now);
            if (finishMaster) { loading = false; master.emit(true, w6_epoch()); }
        }
        if (measuring) {
            login.tick(now);
            if (finishLogin) {
                measuring = false;
                closed = true;
                login.emit(false, w6_epoch());
            }
        }
    }
    void startLogin() {
        if (closed || measuring) return;
        measuring = true;
        login.last = start;
    }
    void startMaster() {
        loading = true;
        master.last = start;
    }
    void end(uint64_t now) {
        if (start && now >= start && now - start >= work) overhead = now - start - work;
    }
    uint64_t budget(uint64_t now) const {
        // Allow the previous frame's Cocos rendering/pool drain plus 1 ms
        // margin. A slow frame still gets one bounded quantum to make progress.
        auto spent = start && now > start ? now - start : 0;
        auto other = std::max(overhead, spent);
        return other >= 14667 ? 1000 : std::min<uint64_t>(14000, 15667 - other);
    }
    void record(uint64_t elapsed, bool pending) {
        ++slices;
        total += elapsed;
        work += elapsed;
        peak = std::max(peak, elapsed);
        if (pending) ++yields;
        else {
            finishMaster = true;
            w1_emit("w6_work", slices, total, peak);
            w1_emit("w6_yields", yields, guards, 0);
            animation.emit();
        }
    }
};

struct Scene {
    uintptr_t object{};
    uint64_t building{}, shown{}, creates{}, cost{}, shows{}, exits{}, duration{};
    void create(uintptr_t p, uint64_t now) { object = p; building = now; ++creates; }
    void created(uintptr_t p, uint64_t now) {
        if (p == object && building) { cost += now - building; building = 0; }
    }
    void show(uintptr_t p, uint64_t now) { object = p; shown = now; ++shows; }
    void dismiss(uintptr_t p, uint64_t now) {
        if (object == p && shown) { duration += now - shown; shown = 0; ++exits; }
    }
};
struct Counter {
    uint64_t count{}, duration{}, waited{}, since{};
    void begin(uint64_t now) { since = now; }
    void end(uint64_t now) {
        if (since) { duration += now - since; ++count; since = 0; }
    }
};
struct Timeline {
    static constexpr uintptr_t vtables[] = {0x1306340, 0x13ab238, 0x1235f60, 0x1406218, 0x12f29e8};
    Scene scenes[5]{};
    Counter close[4]{}, home{}, banner{};
    uint64_t connectDone{}, events{};
    // Bounded transition timestamps disambiguate overlapping intervals.
    void event(const char *tag, unsigned kind, uint64_t value, uint64_t elapsed) {
        if (events++ < 96) w1_emit(tag, kind, value, elapsed);
    }
    void transition(unsigned kind, unsigned phase, uint64_t elapsed = 0) {
        event("w6_scene", kind, phase, elapsed);
    }
    void homeEvent(bool isBanner, bool start, uint64_t now) {
        auto &timer = isBanner ? banner : home;
        uint64_t before = timer.duration;
        if (start) timer.begin(now); else timer.end(now);
        event("w6_home_at", isBanner, !start, timer.duration - before);
    }
    void emit() const {
        for (unsigned i = 0; i < 5; ++i) {
            auto &s = scenes[i];
            w1_emit("w6_created", i, s.creates, s.cost);
            w1_emit("w6_visible", i, s.shows, s.duration);
            w1_emit("w6_exited", i, s.exits, s.shown != 0);
        }
        for (unsigned i = 0; i < 4; ++i) {
            auto &c = close[i];
            w1_emit("w6_auto", i, c.count, c.waited);
            w1_emit("w6_auto_call", i, c.count, c.duration);
        }
        w1_emit("w6_connect", connectDone, events, events > 96);
        w1_emit("w6_home_init", home.count, home.duration, home.since != 0);
        w1_emit("w6_banner", banner.count, banner.duration, banner.since != 0);
    }
};
} // namespace w6
