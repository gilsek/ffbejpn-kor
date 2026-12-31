// Private 267 only. No alternate stack and no recursive frame pump. Every
// return to Cocos is at a boundary with no borrowed stack object or JSON.
#include "ios_wave6.h"
#include "ios_wave5.h"
extern "C" {
#include "ios_wave1.h"
#include "ios_wave4.h"
uintptr_t exvkr_base(void);
}
#include "ios_wave6_metrics.hpp"
#include <array>
#include <atomic>
#include <cstring>
#include <string>
#include <utility>
#include <sys/stat.h>
#ifndef W6_HOST_TEST
#include <mach/mach.h>
#include <pthread.h>
#else
// Tests substitute game functions and memory, never the state machine.
extern uintptr_t w6_test_fn(uintptr_t);
extern bool w6_test_read(uintptr_t, void *, size_t);
extern bool w6_test_main();
#endif

namespace w6 {
using Ptr = uintptr_t;
using Text = std::string;
static_assert(sizeof(Ptr) == 8 && sizeof(Text) == 24, "267 libc++ ABI required");
constexpr Ptr loginVT = 0x13e1498, missionVT = 0x1295e08;
constexpr Ptr commonLoad = 0x1d5720, legacyLoad = 0x75a1c0;
constexpr Ptr postFunctions[] = {0x66b9a4, 0x3f3360, 0x201d60, 0x201d74, 0x201d88, 0x201d9c};

bool onMain() {
#ifdef W6_HOST_TEST
    return w6_test_main();
#else
    return pthread_main_np();
#endif
}

template<class T = Ptr> T readAt(Ptr p) {
    T result;
    std::memcpy(&result, reinterpret_cast<const void *>(p), sizeof result);
    return result;
}
template<class T> void writeAt(Ptr p, T value) {
    std::memcpy(reinterpret_cast<void *>(p), &value, sizeof value);
}
bool copyChecked(Ptr p, void *out, size_t size) {
    if (!p || (p & 7) || size > UINTPTR_MAX - p) return false;
#ifdef W6_HOST_TEST
    return w6_test_read(p, out, size);
#else
    vm_size_t copied = 0;
    return vm_read_overwrite(mach_task_self(), p, size, reinterpret_cast<vm_address_t>(out),
                             &copied) == KERN_SUCCESS && copied == size;
#endif
}
template<class F> F function(Ptr p) {
#ifdef W6_HOST_TEST
    p = w6_test_fn(p);
#endif
    return reinterpret_cast<F>(p);
}
template<class F> F method(Ptr obj, unsigned slot) {
    return function<F>(readAt(readAt(obj) + slot));
}
using Getter = const char *(*)(Ptr);
using Action = void (*)(Ptr);
using Status = int (*)(Ptr);
using Transform = Text (*)(const Text &);
using Resolve = Text (*)(const Text &, bool *);
using Decode = int (*)(Ptr, const Text &, const char *, Text *, int, int, bool *);
using ReadFile = int (*)(const Text &, Text *, size_t *);
using Row = int (*)(Ptr, Text &, uint32_t);

struct Json { uint32_t tag{}, padding{}; uint64_t data{}; };
static_assert(sizeof(Json) == 16 && offsetof(Json, data) == 8, "267 JSON layout");
using Parse = Text (*)(Json *, const char **, const char **);
using Apply = int (*)(Ptr, Json *);
struct JsonCleanup {
    Json *value;
    Ptr release;
    ~JsonCleanup() { function<Json *(*)(Json *)>(release)(value); }
};

struct Index {
    unsigned reason{}, attempts{}, deleted{}, removed{}, writes{}, exists{};
    uint64_t size{};
    bool checking{}, deleting{}, saving{};
    void observe(int id, uint64_t *x, Ptr sp) {
        if (checking && id >= W6_MISSING && id <= W6_HIT) reason = unsigned(id - W6_MISSING + 1);
        if (checking && id == W6_DELETE) { deleting = true; ++deleted; }
        if (deleting && id == W6_DELETED) { removed += x[0] & 1; deleting = false; }
        if (saving && id == W6_SAVED) {
            const auto &path = *reinterpret_cast<const Text *>(sp + 8);
            struct stat st{};
            ++writes;
            if (!path.empty() && !stat(path.c_str(), &st) && S_ISREG(st.st_mode)) {
                ++exists;
                size = static_cast<uint64_t>(st.st_size);
            }
        }
    }
    void emit() const {
        w1_emit("w6_index", attempts, reason, deleted);
        w1_emit("w6_index_write", writes, exists, size);
        w1_emit("w6_index_delete", deleted, removed, 0);
    }
};

struct Post {
    uint64_t empty{}, candidate{}, unknown{};
    // Never create the singleton or mutate the list. Require the original
    // clear to have executed. Read even unfamiliar memory without dereferencing
    // an unchecked game pointer. Zero rows is conclusive only for a live array.
    bool skip(Ptr base, unsigned which, Ptr result) {
        auto unknownList = [&] { ++unknown; return false; };
        if (result != base + (which ? 0x15eda60 : 0x15ede68) ||
            readAt(result) != readAt(result + 8) ||
            !(__atomic_load_n(reinterpret_cast<uint8_t *>(base + 0x1575438), __ATOMIC_ACQUIRE) & 1) ||
            readAt(base + 0x1575400) != base + 0x136f970) return unknownList();
        const Ptr data = readAt(base + 0x1575430);
        struct Array { size_t count, capacity; Ptr objects; } a{};
        if (!copyChecked(data, &a, sizeof a) || !a.capacity || a.count > a.capacity ||
            a.capacity > 65536 || !a.objects || (a.objects & 7) ||
            a.capacity > (UINTPTR_MAX - a.objects) / sizeof(Ptr)) return unknownList();
        Ptr scratch = 0;
        if (!a.count && !copyChecked(a.objects, &scratch, sizeof scratch)) return unknownList();
        // 0x685fa4 searches this same ccArray. Even a later duplicate that
        // could never win lookup makes us keep the complete original path.
        for (size_t i = 0; i < a.count; ++i) {
            Ptr object = 0;
            struct Condition { Ptr vt; uint8_t pad[0xc8]; int32_t d0, d4; } cond{};
            static_assert(offsetof(Condition, d0) == 0xd0 && offsetof(Condition, d4) == 0xd4);
            if (!copyChecked(a.objects + i * sizeof(Ptr), &object, sizeof object) ||
                !copyChecked(object, &cond, sizeof cond) || cond.vt != base + 0x13861d8)
                return unknownList();
            if (cond.d0 == 2 && cond.d4) { ++candidate; return false; }
        }
        Array after{};
        if (!copyChecked(data, &after, sizeof after) || std::memcmp(&a, &after, sizeof a) ||
            readAt(base + 0x1575430) != data || readAt(result) != readAt(result + 8)) return unknownList();
        ++empty;
        return true;
    }
};

static Frames frames;
static Timeline timeline;
static Post posts[2];
static std::atomic<uint64_t> generation{0};
// A rebuild invalidates the tree, but only destruction ends the manager's
// lifetime. A new singleton can occupy the old address.
static std::atomic<uint64_t> managerLifetime{0};

struct Entry {
    Ptr node{}, left{}, right{}, parent{}, table{}, vt{}, loader{};
    uint32_t version{};
    bool capture(Ptr p, Ptr base) {
        node = p;
        left = readAt(node);
        right = readAt(node + 8);
        parent = readAt(node + 0x10);
        table = readAt(node + 0x38);
        if (!table || (table & 7)) return false;
        vt = readAt(table);
        if (vt < base + 0x11fce20 || vt > base + 0x1464c28 - 0xc0 || (vt & 7)) return false;
        loader = readAt(vt + 0x10);
        version = readAt<uint32_t>(table + 8);
        return loader >= base + 0x4000 && loader < base + 0xf44628 && !(loader & 3);
    }
    bool valid() const {
        return readAt(node) == left && readAt(node + 8) == right && readAt(node + 0x10) == parent &&
               readAt(node + 0x38) == table && readAt(table) == vt &&
               readAt(vt + 0x10) == loader && readAt<uint32_t>(table + 8) == version;
    }
    // 7 direct and 33 path-saving thunks in 267. Reject even a different
    // argument or tail target before invoking *any* legacy side effect.
    int legacyKind(Ptr base) const {
        Ptr fn = readAt(vt + 0x50);
        if (fn == base + 0x75a448) return 1;
        if (fn < base + 0x4000 || fn > base + 0xf44628 - 48 || (fn & 3)) return 0;
        constexpr uint32_t words[] = {
            0xa9be4ff4, 0xa9017bfd, 0x910043fd, 0xaa0103f3, 0xaa0003f4, 0x91004000,
            0, 0xaa1403e0, 0xaa1303e1, 0xa9417bfd, 0xa8c24ff4, 0
        };
        for (size_t i = 0; i < 12; ++i) {
            uint32_t expected = words[i];
            if (i == 6 || i == 11) {
                auto target = base + (i == 6 ? 0xf45bdc : 0x75a448);
                expected = (i == 6 ? 0x94000000u : 0x14000000u) |
                           uint32_t(((target - (fn + i * 4)) >> 2) & 0x3ffffff);
            }
            if (readAt<uint32_t>(fn + i * 4) != expected) return 0;
        }
        return 2;
    }
};

struct Tree {
    Ptr manager{}, root{}, first{};
    size_t count{};
    uint64_t epoch{}, lifetime{};
    std::array<Entry, 512> entries{};
    void reset() {
        // Assigning a temporary Tree reserves another 32 KiB on the game stack.
        entries.fill({});
        manager = root = first = 0;
        count = epoch = lifetime = 0;
    }
    bool currentManager(Ptr base, Ptr m) const {
        return m && m == manager && lifetime == managerLifetime.load() &&
               readAt(base + 0x15ed850) == m && readAt(m) == base + 0x1272720;
    }
    bool capture(Ptr base, Ptr m) {
        epoch = generation.load();
        lifetime = managerLifetime.load();
        manager = m;
        if (!currentManager(base, m)) return false;
        first = readAt(m + 8);
        root = readAt(m + 0x10);
        count = readAt(m + 0x18);
        if (count > entries.size()) return false;
        Ptr node = first, sentinel = m + 0x10;
        size_t edges = 0;
        for (size_t i = 0; i < count; ++i) {
            if (!node || node == sentinel || (node & 7) || !entries[i].capture(node, base)) return false;
            if (Ptr right = entries[i].right) {
                node = right;
                while (Ptr left = readAt(node)) {
                    if (++edges > count * 2) return false;
                    node = left;
                }
            } else {
                for (;;) {
                    Ptr parent = readAt(node + 0x10);
                    if (!parent || ++edges > count * 2) return false;
                    if (node == readAt(parent)) { node = parent; break; }
                    if (parent == sentinel) return false;
                    node = parent;
                }
            }
        }
        return node == sentinel && generation.load() == epoch;
    }
    bool valid(Ptr base, Ptr m) const {
        // The lifecycle probes advance the epoch *before* node storage is freed.
        if (epoch != generation.load() || !currentManager(base, m) || readAt(m + 8) != first ||
            readAt(m + 0x10) != root || readAt(m + 0x18) != count) return false;
        for (size_t i = 0; i < count; ++i) if (!entries[i].valid()) return false;
        return true;
    }
};

enum class Phase {
    INIT, NEXT_TABLE, COMMON_BEGIN, COMMON_ROWS, COMMON_END,
    LEGACY_BEGIN, LEGACY_ROWS, LEGACY_END, POST_66B9A4, POST_3F3360, POST_REMAINING,
    DONE, FAILED, CANCELLED
};

struct Session {
    Phase phase{Phase::INIT};
    Tree tree{};
    Index index{};
    Ptr base{}, scene{}, bird{}, sprite{}, response{}, responseVT{};
    Text plaintext{}, line{};
    size_t cursor{}, offset{};
    uint32_t legacyOffset{};
    unsigned failures{}, commonTables{}, legacyTables{}, specialTables{}, nextPost{2};
    uint64_t commonRows{}, legacyRows{};
    int legacyKind{};
    bool active{}, busy{}, cancel{}, initialized{}, finalized{}, open{}, legacyPath{};
    unsigned stopped{};

    const Entry &entry() const { return tree.entries[cursor]; }
    Ptr object() const { return entry().table; }
    bool mission() const { return entry().vt == base + missionVT; }
    bool validScene(Ptr owner) const {
        return owner && owner == scene && readAt(owner) == base + loginVT &&
               readAt<uint32_t>(owner + 0x4dc) == 9 && !readAt<uint8_t>(owner + 0x512) &&
               readAt(owner + 0x500) == bird && readAt(owner + 0x508) == sprite;
    }
    bool owned() const {
        if (!response) return phase != Phase::COMMON_ROWS && phase != Phase::COMMON_END;
        return responseVT && readAt(response) == responseVT && readAt<uint32_t>(response + 8) > 0 &&
               initialized && !finalized && (phase == Phase::COMMON_ROWS || phase == Phase::COMMON_END);
    }
    bool valid(Ptr owner, Ptr manager) const {
        return !cancel && validScene(owner) && tree.valid(base, manager) && owned() &&
               (!open || (cursor < tree.count && entry().valid())) && offset <= plaintext.size();
    }
    void sample() const {
        auto &motion = frames.animation;
        if (bird && readAt(bird) == base + 0x1231058) motion.bird(readAt<uint32_t>(bird + 0x3a4));
        if (sprite && readAt(sprite) == base + 0x13a8408) {
            Ptr anime = readAt(sprite + 0x528);
            Ptr meta = anime ? readAt(anime + 0x58) : 0;
            if (meta) motion.sprite(readAt<float>(sprite + 0x54c), readAt<uint32_t>(sprite + 0x558),
                                    readAt<int16_t>(meta + 0x14), readAt<int16_t>(meta + 0x16));
        }
    }
    void clearTable() {
        // The factory's +1 was never autoreleased. Detach before calling
        // release so reentrant scene teardown cannot free it twice.
        Ptr ownedResponse = std::exchange(response, Ptr{});
        if (ownedResponse) function<Action>(base + 0xd5376c)(ownedResponse);
        responseVT = 0;
        Text().swap(plaintext);
        Text().swap(line);
        offset = legacyOffset = 0;
        initialized = finalized = legacyPath = open = false;
    }
    bool close(Phase status, Ptr owner = 0, Ptr manager = 0) {
        active = false;
        phase = status;
        clearTable();
        w1_emit("w6_load", status == Phase::DONE ? 1 : status == Phase::FAILED ? 0 : -1,
                failures, stopped);
        w1_emit("w6_tables", commonTables, legacyTables, specialTables);
        w1_emit("w6_rows", commonRows, legacyRows, cursor);
        index.emit();
        index.checking = index.deleting = index.saving = false;
        bool fallback = false;
        if (status == Phase::CANCELLED) {
            // End Wave 4/5 before the original loader sees any table. Recheck
            // after release callbacks, without touching old nodes on rebuild.
            w4_split_cancel();
            fallback = validScene(owner) && readAt<uint32_t>(owner + 0x4e0) == 0 &&
                       tree.currentManager(base, manager);
            scene = bird = sprite = 0;
        }
        tree.reset();
        return fallback;
    }
    void invalidate(unsigned why) {
        if (!active) return;
        cancel = true;
        if (!stopped) stopped = why;
        if (!busy) {
            close(Phase::CANCELLED);
            frames.finishMaster = true;
            w1_emit("w6_work", frames.slices, frames.total, frames.peak);
            w1_emit("w6_yields", frames.yields, frames.guards, 0);
            frames.animation.emit();
        }
    }
    void leave(unsigned why) {
        // Also forget an inactive owner, including teardown during release.
        scene = bird = sprite = 0;
        invalidate(why);
    }
    bool aborted() {
        if (!cancel && tree.epoch != generation.load()) invalidate(7);
        return cancel;
    }
    void w5(int id, uint64_t value = 0) const {
        w5_dispatch(id, &value, 0, base);
    }
    void markParse(Text &input) const {
        uint64_t x[2]{response, reinterpret_cast<Ptr>(&input)};
        w4_dispatch(W4_PARSE, x, 0, base);
    }
    void finish(int code, bool original = false) {
        if (aborted()) return;
        Ptr obj = object();
        if (!original) {
            if (code && (response || legacyPath)) {
                Text name(method<Getter>(obj, 0x30)(obj));
                function<void (*)(const Text &)>(base + 0xa9c8)(name);
            }
            writeAt<uint8_t>(obj + 0xd, !code);
        }
        uint64_t value = static_cast<uint32_t>(code);
        w4_dispatch(W4_END, &value, 0, base);
        clearTable();
        if (code && !aborted()) {
            ++failures;
            Text name(method<Getter>(obj, 0x30)(obj));
            Text file(method<Getter>(obj, 0x38)(obj));
            function<void (*)(int, const Text &, const Text &)>(base + 0x75b0ec)(code, name, file);
            function<void (*)(Ptr, int)>(base + 0x218304)(tree.manager, code);
        }
        ++cursor;
        phase = Phase::NEXT_TABLE;
    }
    void next() {
        if (cursor == tree.count) {
            phase = failures ? Phase::FAILED : Phase::POST_66B9A4;
            return;
        }
        const auto &e = entry();
        if (!method<Status>(e.table, 0x28)(e.table)) { ++cursor; return; }
        if (aborted()) return;
        uint64_t x[9]{e.table};
        x[8] = e.loader;
        w4_dispatch(W4_BEGIN, x, 0, base);
        open = true;
        if (e.loader == base + commonLoad) {
            phase = Phase::COMMON_BEGIN;
        } else if (e.loader == base + legacyLoad && (legacyKind = e.legacyKind(base))) {
            phase = Phase::LEGACY_BEGIN;
        } else {
            ++specialTables;
            finish(function<Status>(e.loader)(e.table), true);
        }
    }
    void commonBegin() {
        // Same getters, path resolution, +0xc and decode (including the
        // Wave 5 nonblocking queue consumer) as 1d5720 -> 218530 -> 218380.
        Ptr obj = object();
        const char *name = method<Getter>(obj, 0x30)(obj);
        (void)method<Getter>(obj, 0x38)(obj);
        const char *arg = method<Getter>(obj, 0x40)(obj);
        response = method<Ptr (*)(Ptr)>(obj, 0xb8)(obj);
        if (!response) { finish(2); return; }
        responseVT = readAt(response);
        if (aborted()) return;
        Text file = function<Transform>(base + 0xa0ec)(Text(name)), input;
        int code = function<Decode>(base + 0x218380)(tree.manager, file, arg, &input, 0, 1,
                                                     reinterpret_cast<bool *>(obj + 0xc));
        if (aborted()) return;
        if (code) { finish(code); return; }
        if (!w5_move_input(&input, &plaintext)) {
            // Miss: 218380 has already executed the original file loader.
            // Use the unmodified parser exactly once. Never repeat file I/O.
            ++specialTables;
            markParse(input);
            int parsed = function<int (*)(Ptr, const Text &)>(base + 0x1d9d8c)(response, input);
            finish((parsed & 1) ? 0 : 2);
            return;
        }
        markParse(plaintext);
        method<Action>(response, 0x20)(response);
        initialized = true;
        ++commonTables;
        phase = Phase::COMMON_ROWS;
    }
    bool apply(char *text) {
        // 1d9e68 uses strlen, not the stream length. The two input pointers
        // are passed by address. Apple clang supplies x8 for the nontrivial
        // 24-byte std::string result and destroys it before 1da0ec.
        const char *p = text, *end = text + std::strlen(text);
        Json value{};
        JsonCleanup cleanup{&value, base + 0x10a40};
        w5(W5_JSON);
        {
            Text result = function<Parse>(base + 0xae44)(&value, &p, &end);
            w5(W5_JSON_END);
        }
        w5(W5_APPLY);
        int ok = function<Apply>(base + 0x1da0ec)(response, &value);
        w5(W5_APPLY_END);
        return ok & 1;
    }
    void commonBatch() {
        uint64_t rows = 0, bytes = 0;
        bool ok = true;
        for (unsigned i = 0; i < 32 && offset < plaintext.size() && !aborted(); ++i) {
            size_t start = offset, lf = plaintext.find('\n', start);
            size_t end = lf == Text::npos ? plaintext.size() : lf;
            offset = end + (lf != Text::npos);
            if (start == end) continue;
            if (lf != Text::npos) plaintext[lf] = '\0';
            ++rows;
            bytes += offset - start;
            if (!apply(plaintext.data() + start)) { ok = false; break; }
        }
        commonRows += rows;
        w5_slices(rows, bytes);
        if (!ok) finish(2);  // original failure skips +0x28
        else if (offset == plaintext.size()) phase = Phase::COMMON_END;
    }
    bool cacheable() const {
        return method<Status>(object(), 0x70)(object()) && !readAt<uint8_t>(object() + 0xc);
    }
    void legacyBegin() {
        ++legacyTables;
        Ptr obj = object();
        writeAt<uint8_t>(obj + 0xd, 0);
        Text name(method<Getter>(obj, 0x30)(obj));
        Text path = function<Resolve>(base + 0xa410)(name, reinterpret_cast<bool *>(obj + 0xc));
        if (path.empty()) { finish(1); return; }
        legacyPath = true;
        if (legacyKind == 2)
            function<Text &(*)(Text *, const Text &)>(base + 0xf45bdc)(reinterpret_cast<Text *>(obj + 0x10), path);
        if (cacheable()) {
            if (mission()) { index.checking = true; ++index.attempts; w5(W5_MISSION_CACHE); }
            int cached = function<Status>(base + 0x75a6f4)(obj);
            if (mission()) { w5(W5_MISSION_CACHE_END, cached); index.checking = false; }
            if (aborted()) return;
            if (cached & 1) { finish(0); return; }
        } else if (mission()) {
            index.reason = readAt<uint8_t>(obj + 0xc) ? 9 : 8;
        }
        size_t size = 0;
        if (!function<ReadFile>(base + 0xabc4)(path, &plaintext, &size)) { finish(1); return; }
        if (aborted()) return;
        method<Action>(obj, 0x60)(obj);
        initialized = true;
        phase = Phase::LEGACY_ROWS;
    }
    void legacyBatch() {
        const Ptr obj = object();
        const bool timed = mission();
        for (unsigned i = 0; i < 32 && offset < plaintext.size() && !aborted(); ++i) {
            size_t start = offset, lf = plaintext.find('\n', start);
            size_t end = lf == Text::npos ? plaintext.size() : lf;
            offset = end + (lf != Text::npos);
            if (start == end) { ++legacyOffset; continue; }
            line.assign(plaintext.data() + start, end - start);
            if (timed) w5(W5_MISSION_ROW);
            int code = method<Row>(obj, 0x58)(obj, line, legacyOffset);
            if (timed) w5(W5_MISSION_ROW_END);
            ++legacyRows;
            if (code) { finish(code); return; }
            // Original 75a590 reads the encoded string length after +0x58.
            legacyOffset += static_cast<uint32_t>(line.size()) + 1;
        }
        if (offset == plaintext.size()) phase = Phase::LEGACY_END;
    }
    void legacyEnd() {
        Ptr obj = object();
        finalized = true;
        method<Action>(obj, 0x68)(obj);
        if (!aborted() && cacheable()) {
            if (mission()) { index.saving = true; w5(W5_MISSION_WRITE); }
            function<Action>(base + 0x75aa20)(obj);
            if (mission()) { w5(W5_MISSION_WRITE_END); index.saving = false; }
        }
        finish(0);
    }
    void post(unsigned i) const {
        w5(W5_POST_0 + i);
        function<void (*)()>(base + postFunctions[i])();
        w5(W5_POST_END);
    }
    void advance() {
        switch (phase) {
        case Phase::INIT:
            // 218188..2181ac resets the previous manager error string.
            Text().swap(*reinterpret_cast<Text *>(base + 0x15edf58));
            phase = Phase::NEXT_TABLE;
            break;
        case Phase::NEXT_TABLE: next(); break;
        case Phase::COMMON_BEGIN: commonBegin(); break;
        case Phase::COMMON_ROWS: commonBatch(); break;
        case Phase::COMMON_END:
            finalized = true;
            method<Action>(response, 0x28)(response);
            finish(0);
            break;
        case Phase::LEGACY_BEGIN: legacyBegin(); break;
        case Phase::LEGACY_ROWS: legacyBatch(); break;
        case Phase::LEGACY_END: legacyEnd(); break;
        case Phase::POST_66B9A4: post(0); phase = Phase::POST_3F3360; break;
        case Phase::POST_3F3360: post(1); phase = Phase::POST_REMAINING; break;
        case Phase::POST_REMAINING:
            post(nextPost++);
            if (nextPost == 6) phase = Phase::DONE;
            break;
        default: break;
        }
    }
};

static Session session;

int step(uint64_t *x, Ptr base) {
    auto &s = session;
    Ptr owner = x[19], manager = x[0];
    if (s.busy) {
        s.invalidate(8);
        x[0] = 0;
        return 1;
    }
    // 888d38 advances a successful login to state 10. A later call is a
    // retry or another scene, even if the allocator reused the same address.
    if (!s.active && s.phase != Phase::INIT) return 0;
    auto now = w1_now(), budget = frames.budget(now);
    if (!s.active) {
        if (!w4_split_allowed(owner) || !w5_is_current() || !owner ||
            readAt(owner) != base + loginVT || readAt<uint32_t>(owner + 0x4dc) != 9 ||
            readAt<uint8_t>(owner + 0x512) || !s.tree.capture(base, manager)) return 0;
        s.base = base;
        s.scene = owner;
        s.bird = readAt(owner + 0x500);
        s.sprite = readAt(owner + 0x508);
        s.active = true;
        frames.startMaster();
    }
    s.busy = true;
    try {
        if (!w4_split_allowed(owner) || !w5_is_current() || s.base != base ||
            !s.valid(owner, manager) || readAt<uint32_t>(owner + 0x4e0) != 0) s.invalidate(6);
        if (!s.cancel) s.sample();
        while (!s.aborted() && s.phase != Phase::FAILED && s.phase != Phase::DONE) {
            s.advance();
            if (w1_now() - now >= budget) break;
        }
    } catch (...) {
        s.invalidate(9);
    }
    bool fallback = false;
    if (s.aborted()) fallback = s.close(Phase::CANCELLED, s.base == base ? owner : 0, manager);
    else if (s.phase == Phase::FAILED || s.phase == Phase::DONE) s.close(s.phase);
    s.busy = false;
    frames.record(w1_now() - now, s.active);
    if (s.active) return 2;
    // 267 reinitializes common (+0x20) and legacy (+0x60) collections
    // before replay. Leave x0 intact for the stub's branch to 21816c.
    if (fallback) return 0;
    x[0] = s.phase == Phase::DONE ? 1 : 0;
    return 1;
}

void sceneEvent(int id, Ptr object, Ptr base) {
    if (!frames.measuring || frames.finishLogin) return;
    uint64_t now = w1_now();
    if (id >= W6_CREATE && id < W6_CREATED) {
        unsigned kind = id - W6_CREATE;
        timeline.scenes[kind].create(object, now);
        timeline.transition(kind, 0);
    } else if (id >= W6_CREATED && id < W6_SHOW) {
        unsigned kind = id - W6_CREATED;
        timeline.scenes[kind].created(object, now);
    } else if ((id == W6_SHOW || id == W6_DISMISS) && object) {
        Ptr vt = readAt(object) - base;
        for (unsigned i = 0; i < 5; ++i) {
            if (vt != Timeline::vtables[i]) continue;
            auto &s = timeline.scenes[i];
            if (id == W6_SHOW) {
                s.show(object, now);
                timeline.transition(i, 1);
            } else {
                auto shown = s.shown;
                s.dismiss(object, now);
                timeline.transition(i, 2, shown && !s.shown ? now - shown : 0);
            }
        }
    } else if (id == W6_CONNECT_DONE) {
        ++timeline.connectDone;
        timeline.transition(4, 3);
    } else if (id >= W6_HOME && id < W6_LIMIT) {
        timeline.homeEvent(id >= W6_BANNER, id == W6_HOME || id == W6_BANNER, now);
    }
}
} // namespace w6

extern "C" int w6_dispatch(int id, uint64_t *x, uintptr_t sp, uintptr_t base) {
    using namespace w6;
    if (!onMain()) return 0;
    auto &s = session;
    if (id == W6_STEP) return step(x, base);
    if (id == W6_GUARD_BEFORE || id == W6_GUARD_AFTER) {
        // e0788 is shared. x19 retains the receiver across the +0x760 call.
        if (!s.active || x[19] != s.scene) return 0;
        if (id == W6_GUARD_BEFORE) {
            if (s.busy) return 0;
            // A scene can leave state 9 between Cocos ticks without reaching
            // 888d34 again. Do not hold the response or force another update.
            if (!w6_pending(x[19])) return 0;
        }
        if (id == W6_GUARD_AFTER) ++frames.guards;
        return 1;
    }
    if (id >= W6_ERROR && id <= W6_DESTROY) {
        if (x[0] == s.scene) s.leave(unsigned(id - W6_ERROR + 1));
    } else if (id == W6_POST_A || id == W6_POST_B) {
        unsigned i = id - W6_POST_A;
        if (posts[i].skip(base, i, x[20])) { x[0] = 0; return 1; }
    } else if (id >= W6_MISSING && id <= W6_SAVED) {
        s.index.observe(id, x, sp);
    } else if (id >= W6_CREATE && id < W6_LIMIT) sceneEvent(id, x[0], base);
    return 0;
}

extern "C" void w6_invalidate(void) {
    ++w6::generation;
    if (w6::onMain()) w6::session.invalidate(7);
}
extern "C" int w6_mission_name(const char *name) {
    uintptr_t base = exvkr_base();
    // The pinned table's +0x38 literal. Never copy identifiers to the trace.
    return base && name && std::strstr(name, reinterpret_cast<const char *>(base + 0x10c272e));
}
extern "C" void w6_manager_event(int id, const uint64_t *x) {
    if (id == W5_DESTROY) ++w6::managerLifetime;
    if (id == W5_REBUILD || id == W5_DESTROY ||
        (id == W5_VERSION && w6::readAt<uint32_t>(x[8] + 8) != static_cast<uint32_t>(x[9])))
        w6_invalidate();
}
extern "C" void w6_exit(uintptr_t scene) {
    if (w6::onMain() && w6::session.scene == scene) w6::session.leave(4);
}
extern "C" int w6_pending(uintptr_t scene) {
    auto &s = w6::session;
    if (!s.active || s.busy) return 0;
    if (!s.validScene(scene) || w6::readAt<uint32_t>(scene + 0x4e0) != 1) s.invalidate(5);
    return s.active;
}
extern "C" void w6_login(void) { w6::frames.startLogin(); }
extern "C" void w6_frame_begin(void) {
    using namespace w6;
    if (!frames.closed || frames.loading) frames.begin(w1_now());
}
extern "C" void w6_frame_end(void) {
    using namespace w6;
    if (!frames.closed || frames.loading) frames.end(w1_now());
}
extern "C" void w6_auto(unsigned stage, uint64_t waited, uint64_t elapsed) {
    if (stage >= 4 || !w6::frames.measuring || w6::frames.finishLogin) return;
    auto &c = w6::timeline.close[stage];
    ++c.count;
    c.waited += waited;
    c.duration += elapsed;
    w6::timeline.event("w6_auto_at", stage, waited, elapsed);
}
extern "C" void w6_home(void) {
    using namespace w6;
    if (!frames.measuring || frames.finishLogin) return;
    frames.finishLogin = true;
    timeline.emit();
    for (unsigned i = 0; i < 2; ++i) {
        auto &p = posts[i];
        w1_emit(i ? "w6_post_b" : "w6_post_a", p.empty, p.candidate, p.unknown);
    }
}
