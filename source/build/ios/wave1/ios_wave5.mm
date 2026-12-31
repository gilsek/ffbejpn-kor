#import <Foundation/Foundation.h>
#include <dispatch/dispatch.h>
#include <fcntl.h>
#include <mach/mach_time.h>
#include <memory>
#include <pthread.h>
#include <sys/stat.h>
#include <unistd.h>

#include "ios_wave5.h"
#include "ios_wave5_queue.hpp"
#if WAVE6
#include "ios_wave6.h"
#endif
extern "C" {
#include "ios_wave1.h"
#include "ios_wave4.h"
uintptr_t exvkr_base(void);
}

namespace {
using namespace w5;
static_assert(sizeof(std::string) == 24 && sizeof(void *) == 8, "267 Apple libc++ only");
constexpr uintptr_t common = 0x1d5720, mission = 0x1295e08, ability = 0x1361e40;
std::atomic<bool> data_current{false};  // updater verdict, independent of the UI
std::atomic<int> prefetch_gate{0};  // unconfirmed, open, permanently cancelled
std::atomic<bool> registered{false}, requested{false}, loading{false};
std::atomic<uintptr_t> image{0};
std::shared_ptr<Queue> active;
std::atomic<unsigned> completed{0}, rejected{0}, outstanding{0};

template<class T> T load(uintptr_t p) {
    T v;
    std::memcpy(&v, reinterpret_cast<const void *>(p), sizeof v);
    return v;
}

bool signature(const struct stat &st, Signature &out) {
    if (!S_ISREG(st.st_mode) || !st.st_ino || st.st_size <= 0 ||
        static_cast<uint64_t>(st.st_size) > capacity - 4096) return false;
    out = {static_cast<uint64_t>(st.st_dev), st.st_ino, static_cast<uint64_t>(st.st_size),
           st.st_mtimespec.tv_sec * 1000000000LL + st.st_mtimespec.tv_nsec,
           st.st_ctimespec.tv_sec * 1000000000LL + st.st_ctimespec.tv_nsec};
    return true;
}

bool inspect(const char *path, Signature &out) {
    struct stat st{};
    return path && !lstat(path, &st) && signature(st, out);
}

struct File {
    int fd;
    ~File() { if (fd >= 0) close(fd); }
    bool matches(const Job &item) const {
        struct stat st{};
        Signature sig{};
        return fd >= 0 && !fstat(fd, &st) && signature(st, sig) && sig == item.file;
    }
};

// 0x6814f4 -> 0x4cd5d4 reads LF records and calls 0x4cd004 at 0x4cd824.
// Reuse that exact implementation with its immutable getter argument. A bounded
// reader permits cancellation between rows and drains each row's temporaries.
// Never call the file resolver, a table getter or the parser on this worker.
template<class Cancelled>
bool prepare(const Job &item, std::string &text, Cancelled abort, uintptr_t base) {
    @autoreleasepool {
        File file{open(item.path.c_str(), O_RDONLY | O_CLOEXEC | O_NOFOLLOW | O_NONBLOCK)};
        if (!file.matches(item) || abort()) return false;
        text.reserve(item.file.bytes);
        if (text.capacity() >= item.charge()) return false;
        Lines lines(item.file.bytes);
        auto decode = [&](const char *input, std::string &out) {
            if (abort()) return false;
            @autoreleasepool {
                using Original = bool (*)(const char *, const char *, std::string *);
                return reinterpret_cast<Original>(base + 0x4cd004)(input, item.argument, &out);
            }
        };
        char buffer[64 * 1024];
        size_t remaining = item.file.bytes;
        while (remaining) {
            if (abort()) return false;
            ssize_t n = read(file.fd, buffer, std::min(remaining, sizeof buffer));
            if (n <= 0 || !lines.feed(text, buffer, static_cast<size_t>(n), decode)) return false;
            remaining -= static_cast<size_t>(n);
        }
        Signature last{};
        return lines.finish(text, decode) && !text.empty() && !abort() &&
               file.matches(item) && inspect(item.path.c_str(), last) && last == item.file;
    }
}

// Resolve the ADRP/ADD/RET literal without making a virtual call. No strings
// are written to a trace. Only the pinned 267 read-only range is eligible.
const char *literal(uintptr_t base, uintptr_t fn) {
    if (fn < base + 0x4000 || fn > base + 0xf44628 - 12 || (fn & 3)) return nullptr;
    uint32_t adrp = load<uint32_t>(fn), add = load<uint32_t>(fn + 4);
    if ((adrp & 0x9f00001f) != 0x90000000 || (add & 0xffc003ff) != 0x91000000 ||
        load<uint32_t>(fn + 8) != 0xd65f03c0) return nullptr;
    int32_t pages = ((adrp >> 5) & 0x7ffff) * 4 + ((adrp >> 29) & 3);
    if (pages & 0x100000) pages -= 0x200000;
    uintptr_t ptr = (fn & ~uintptr_t(4095)) + int64_t(pages) * 4096 + ((add >> 10) & 4095);
    if (ptr < base + 0x10a1c30 || ptr >= base + 0x1163970) return nullptr;
    auto *v = reinterpret_cast<const char *>(ptr);
    return std::memchr(v, 0, std::min<uintptr_t>(96, base + 0x1163970 - ptr)) ? v : nullptr;
}

std::string resolveName(uintptr_t base, const char *name) {
    using Basename = std::string (*)(const std::string &);
    using Resolve = std::string (*)(const std::string &, bool *);
    // Both original path decisions execute on the main thread. The resolver's
    // out-flag is local, never the live field at table+0xc.
    std::string file = reinterpret_cast<Basename>(base + 0xa0ec)(std::string(name));
    bool flag = false;
    return file.empty() ? std::string() : reinterpret_cast<Resolve>(base + 0xa47c)(file, &flag);
}

bool snapshot(uintptr_t base, std::vector<Job> &jobs,
              std::string (*resolve)(uintptr_t, const char *) = resolveName) {
    if (!pthread_main_np() || !base || (base & 4095)) return false;
    // 0x2181b0..0x2182a0: the same in-order traversal as the original loader.
    uintptr_t manager = load<uintptr_t>(base + 0x15ed850);
    if (!manager || load<uintptr_t>(manager) != base + 0x1272720) return false;
    uintptr_t sentinel = manager + 0x10, node = load<uintptr_t>(manager + 8);
    size_t count = load<size_t>(manager + 0x18);
    if (!count || count > 512) return false;
    jobs.reserve(123);
    size_t edges = 0;
    for (size_t n = 0; n < count; ++n) {
        if (!node || node == sentinel) return false;
        uintptr_t table = load<uintptr_t>(node + 0x38);
        if (!table) return false;
        uintptr_t vt = load<uintptr_t>(table);
        if (vt < base + 0x11fce20 || vt > base + 0x1464c28 - 0x90 || (vt & 7)) return false;
        if (load<uintptr_t>(vt + 0x10) == base + common &&
            load<uintptr_t>(vt + 0x28) == base + 0x75a440 &&  // enabled, constant true
            load<uintptr_t>(vt + 0x88) == base + 0x1dc80) {
            const char *name = literal(base, load<uintptr_t>(vt + 0x30));
            const char *argument = literal(base, load<uintptr_t>(vt + 0x40));
            if (!name || !argument || !literal(base, load<uintptr_t>(vt + 0x38))) return false;
            uint32_t version = load<uint32_t>(table + 8);
            std::string path = resolve(base, name);
            Signature sig{};
            if (!path.empty() && path.front() == '/' && path.size() < 4096 &&
                path.find('\0') == std::string::npos && inspect(path.c_str(), sig)) {
                jobs.push_back({table, version, std::move(path), sig, argument, vt == base + ability});
            }
        }
        uintptr_t right = load<uintptr_t>(node + 8);
        if (right) {
            node = right;
            while (uintptr_t left = load<uintptr_t>(node)) {
                if (++edges > 2 * count) return false;
                node = left;
            }
        } else {
            for (;;) {
                uintptr_t parent = load<uintptr_t>(node + 0x10);
                if (!parent || ++edges > 2 * count) return false;
                if (node == load<uintptr_t>(parent)) { node = parent; break; }
                if (parent == sentinel) return false;
                node = parent;
            }
        }
    }
    return node == sentinel && jobs.size() <= 123 && !jobs.empty();
}

void drop() {
    auto previous = std::atomic_exchange(&active, std::shared_ptr<Queue>());
    if (previous) previous->cancel();
}

void start(uintptr_t base) {
    const uint64_t began = w1_now();
    std::vector<Job> jobs;
    if (!snapshot(base, jobs)) {
        w1_emit("w5_snapshot", 0, w1_now() - began, 0);
        return;
    }
    auto queue = std::make_shared<Queue>(std::move(jobs));
    std::atomic_store(&active, queue);
    if (prefetch_gate.load() != 1 || !registered.load() || loading.load()) { drop(); return; }
    w1_emit("w5_snapshot", queue->size(), w1_now() - began, capacity);
    for (size_t i = 0; i < workers; ++i) {
        ++outstanding;
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_UTILITY, 0), ^{
            @autoreleasepool {
                queue->work([&](const Job &item, std::string &out, auto abort) {
                    bool ok = false;
                    @try {
                        ok = prepare(item, out, abort, base);
                    } @catch (NSException *exception) {
                        ok = false;
                    }
                    if (ok) ++completed;
                    else ++rejected;
                    return ok;
                });
            }
            --outstanding;
        });
    }
}

uint64_t micros(uint64_t ticks) {
    static const mach_timebase_info_data_t scale = [] {
        mach_timebase_info_data_t info{};
        mach_timebase_info(&info);
        return info;
    }();
    return ticks * scale.numer / scale.denom / 1000;
}

struct Timer {
    uint64_t since, ticks, count;
    void begin() { since = mach_absolute_time(); }
    void end() {
        if (!since) return;
        ticks += mach_absolute_time() - since;
        ++count;
        since = 0;
    }
    void emit(const char *name) const { w1_emit(name, count, micros(ticks), since != 0); }
};
struct Metrics {
    bool enabled, commonTable, missionTable, hit;
    uintptr_t object, input, parser, stream;
    uint64_t hits, misses, swaps, bytes, slices, slicedBytes, cacheHits;
    Timer lookup, fallback, json, apply, cache, row, write, post[6], convert;
    unsigned postStage;
};
thread_local Metrics stats{};
// Paired with LDAR in the static BL stub. Only the main loader publishes
// eligibility. Other threads are still rejected by the thread-local tracker.
void line_gate(bool enabled) {
    auto *flag = reinterpret_cast<uint32_t *>(exvkr_base() + W5_LINE_FLAG_RVA);
    __atomic_store_n(flag, static_cast<uint32_t>(enabled), __ATOMIC_RELEASE);
}

struct Home {
    uint64_t calls, first, reasons[W5_DECODE_END - W5_HOME_RETURN];
    bool done;
};
thread_local Home home{};

int consume(uint64_t *x, uintptr_t sp) {
    auto &s = stats;
    s.lookup.begin();
    auto queue = std::atomic_load(&active);
    auto *path = reinterpret_cast<const char *>(x[0]);
    auto *out = reinterpret_cast<std::string *>(x[2]);
    Signature file{};
    bool ok = false;
    if (prefetch_gate.load() == 1 && queue && !queue->cancelled() && s.object &&
        x[1] == x[20] && x[2] == x[19] && out && path &&
        reinterpret_cast<const std::string *>(sp + 0x28)->c_str() == path &&
        queue->find(s.object)) {
        if (inspect(path, file)) {
            ok = queue->consume(s.object, load<uint32_t>(s.object + 8), path,
                                reinterpret_cast<const char *>(x[1]), file, *out);
        } else {
            queue->cancel();
        }
    }
    s.lookup.end();
    s.hit = ok;
    if (!ok) {
        ++s.misses;
        s.fallback.begin();
        return 0;
    }
    ++s.hits;
    s.input = x[2];
    s.bytes += out->size();
    x[0] = 1;
    return 1;
}

int stream(uint64_t *x) {
    auto &s = stats;
    if (!s.parser || !s.hit || !s.input || x[1] != s.input || x[1] != x[22] ||
        x[0] != x[19] + 0x40 || x[21] != 8 || s.stream) return 0;
    auto &dest = *reinterpret_cast<std::string *>(x[0]);
    auto &src = *reinterpret_cast<std::string *>(x[1]);
    if (!dest.empty() || src.empty()) return 0;
    // The original input is a disposable local at 0x21858c. The only access
    // after parsing is its destructor. Transfer to the empty stringbuf member
    // immediately before 267 initializes its get area at 0x1da4b0.
    dest.swap(src);
    s.stream = x[19] - 0x10;
    line_gate(true);
    ++s.swaps;
    return 1;  // operator= would return the destination already in x0
}

int line(uint64_t *x, uintptr_t sp, uintptr_t base) {
    auto &s = stats;
    if (s.stream && x[0] == s.stream && x[19] == s.parser && x[0] == sp + 0x48 &&
        x[1] == sp + 0x30 && static_cast<uint8_t>(x[2]) == '\n') {
        size_t n = 0;
        auto *p = Window::slice(*reinterpret_cast<std::istream *>(x[0]), n);
        if (p) {
            ++s.slices;
            s.slicedBytes += n;
            x[21] = reinterpret_cast<uintptr_t>(p);
            // Reproduce ANDS w25,w8,w24 on the successful getline edge.
            // The parser uses w25 for its return value if row application fails.
            x[25] = 0;
            return 1;
        }
    }
    return w4_dispatch(W4_LINE, x, sp, base) ? 2 : 0;
}
} // namespace

extern "C" void w5_current(void) {
    data_current.store(true);
    int expected = 0;
    prefetch_gate.compare_exchange_strong(expected, 1);
}
extern "C" int w5_is_current(void) { return data_current.load(); }
extern "C" void w5_data_invalidate(void) {
    data_current.store(false);
#if WAVE6
    w6_invalidate();
#endif
    w5_cancel();
}
extern "C" void w5_cancel(void) {
    prefetch_gate.store(2);
    requested.store(false);
    drop();
}
extern "C" void w5_frame(void) {
    if (!requested.load() || !pthread_main_np() || !image.load() || !registered.load() ||
        outstanding.load() || loading.load() || prefetch_gate.load() != 1 || !requested.exchange(false)) return;
    @autoreleasepool {
        @try {
            try { start(image.load()); } catch (...) { w5_cancel(); }
        } @catch (NSException *exception) {
            w5_cancel();
        }
    }
}
extern "C" void w5_title(uintptr_t base) {
    if (!pthread_main_np() || prefetch_gate.load() != 1) return;
    uintptr_t empty = 0;
    if (image.compare_exchange_strong(empty, base)) {
        requested.store(true);
        w5_frame();
    }
}

extern "C" void w5_begin(void) {
    loading.store(true);
    stats = {};
    stats.enabled = pthread_main_np();
}
extern "C" void w5_table(uintptr_t object, uintptr_t vt, uintptr_t method) {
    auto &s = stats;
    s.commonTable = method == common;
    s.missionTable = vt == mission;
    s.object = object;
    s.input = s.stream = s.parser = 0;
    s.hit = false;
    // Only the ability parser has the Wave 4 copy path on a prefetch miss.
    if (s.enabled) line_gate(s.commonTable && vt == ability);
}
extern "C" void w5_parser(uintptr_t parser, uintptr_t input) {
    if (stats.commonTable && stats.input == input) stats.parser = parser;
}

#if WAVE6
extern "C" int w5_move_input(void *from, void *to) {
    if (!stats.enabled || !stats.commonTable || !stats.hit ||
        stats.input != reinterpret_cast<uintptr_t>(from) || !to) return 0;
    auto &dest = *static_cast<std::string *>(to);
    if (!dest.empty()) return 0;
    dest.swap(*static_cast<std::string *>(from));
    stats.input = reinterpret_cast<uintptr_t>(to);
    ++stats.swaps;
    line_gate(false);
    return 1;
}
extern "C" void w5_slices(uint64_t lines, uint64_t bytes) {
    stats.slices += lines;
    stats.slicedBytes += bytes;
}
#endif

extern "C" void w5_end(void) {
    auto &s = stats;
    if (s.enabled) line_gate(false);
    s.enabled = false;
    auto queue = std::atomic_load(&active);
    drop();
    w1_emit("w5_prefetch", s.hits, s.misses, micros(s.lookup.ticks));
    w1_emit("w5_window", queue ? queue->peak() : 0, completed.load(), rejected.load());
    w1_emit("w5_transfer", s.bytes, s.swaps, 0);  // never wait for a worker
    s.fallback.emit("w5_original");
    w1_emit("w5_slices", s.slices, s.slicedBytes, 0);
    s.json.emit("w5_json");
    s.apply.emit("w5_apply");
    w1_emit("w5_mission_cache", s.cache.count, s.cacheHits, micros(s.cache.ticks));
    s.row.emit("w5_mission_row");
    s.write.emit("w5_mission_write");
    for (int i = 0; i < 6; ++i)
        w1_emit("w5_post", i, s.post[i].count, micros(s.post[i].ticks));
    s.convert.emit("w5_convert");
}
extern "C" void w5_home_summary(void) {
    if (home.done) return;
    home.done = true;
    uint64_t total = 0;
    for (unsigned i = 0; i < W5_DECODE_END - W5_HOME_RETURN; ++i) {
        total += home.reasons[i];
        if (home.reasons[i]) w1_emit("w5_home_exit", i, home.reasons[i], 0);
    }
    w1_emit("w5_home", home.calls, total, home.first ? w1_now() - home.first : 0);
}

extern "C" int w5_dispatch(int id, uint64_t *x, uintptr_t sp, uintptr_t base) {
    if (id == W5_REGISTERED) {
        registered.store(true);
    } else if (id == W5_REBUILD || id == W5_DESTROY) {
        if (registered.exchange(false) && image.load()) w5_cancel();
    } else if (id == W5_VERSION) {
        if (image.load() && prefetch_gate.load() == 1 &&
            load<uint32_t>(x[8] + 8) != static_cast<uint32_t>(x[9])) {
            if (loading.load()) { w5_cancel(); return 0; }
            drop();  // invalidate now, snapshot only after the setter returns
            requested.store(true);
        }
    } else if (id == W5_HOME) {
        if (!home.done && !home.calls++) {
            home.first = w1_now();
            W1("w5_home_first");
        }
    } else if (id >= W5_HOME_RETURN && id < W5_DECODE_END) {
        if (!home.done) ++home.reasons[id - W5_HOME_RETURN];
    } else if (stats.enabled) {
        auto &s = stats;
        if (id == W5_DECODE && s.commonTable) return consume(x, sp);
        if (id == W5_DECODE_END && s.commonTable && !s.hit) s.fallback.end();
        if (id == W5_STREAM && s.commonTable) return stream(x);
        if (id == W5_LINE && s.commonTable) return line(x, sp, base);
        if (s.commonTable) {
            if (id == W5_JSON) s.json.begin();
            if (id == W5_JSON_END) s.json.end();
            if (id == W5_APPLY) s.apply.begin();
            if (id == W5_APPLY_END) s.apply.end();
        }
        if (s.missionTable) {
            if (id == W5_MISSION_CACHE) s.cache.begin();
            if (id == W5_MISSION_CACHE_END) { s.cache.end(); s.cacheHits += x[0] & 1; }
            if (id == W5_MISSION_ROW) s.row.begin();
            if (id == W5_MISSION_ROW_END) s.row.end();
            if (id == W5_MISSION_WRITE) s.write.begin();
            if (id == W5_MISSION_WRITE_END) s.write.end();
        }
        if (id >= W5_POST_0 && id <= W5_POST_END) {
            if (s.postStage) s.post[s.postStage - 1].end();
            s.postStage = id == W5_POST_END ? 0 : id - W5_POST_0 + 1;
            if (s.postStage) s.post[s.postStage - 1].begin();
        }
        if (id == W5_CONVERT) s.convert.begin();
        if (id == W5_CONVERT_END) s.convert.end();
    }
    return 0;
}
