// Portable game doubles for the real private loader. No device, game files,
// real-time sleeps, or copied game data. Each CLI case has a fresh Wave 4 gate.
#define W6_HOST_TEST 1
#include "ios_wave6.cpp"
#include <cassert>
#include <cstdio>
#include <memory>
#include <vector>
#include <map>
#include <fstream>

using namespace w6;
#if defined(__APPLE__) && defined(__arm64__)
// Tail-call the actual parser double, retaining the compiler's hidden return
// address and the three explicit argument registers unchanged.
extern "C" {
Ptr w6_indirect_result, w6_parse_target;
void w6_parse_bridge();
}
asm(".text\n.p2align 2\n.globl _w6_parse_bridge\n_w6_parse_bridge:\n"
    "adrp x9, _w6_indirect_result@PAGE\nstr x8, [x9, _w6_indirect_result@PAGEOFF]\n"
    "adrp x9, _w6_parse_target@PAGE\nldr x9, [x9, _w6_parse_target@PAGEOFF]\nbr x9\n");
#endif
namespace {
constexpr size_t size = 0x1600000;
std::unique_ptr<unsigned char[]> image;
Ptr base, owner, manager, player, animation;
std::array<Ptr, 6> tables, nodes;
using Log = std::vector<std::array<int64_t, 3>>;
std::map<Text, Log> logs;
Text mode, path;
uint64_t clockUs = 1000000;
unsigned begins, ends, activeTable, actions, releases, starts, parsed, applied, freed, finalizedCount;
unsigned reads, cached, written, legacyStarts, legacyEnds, originals, faults, fileErrors;
unsigned calls[W5_LIMIT - W5_FIRST]{};
bool current = true, mainThread = true, hit, trackingTable;
std::vector<unsigned> order, postOrder, offsets;
std::vector<Text> rows;
std::map<Ptr, Ptr> functions;
constexpr Ptr vt[] = {0x1361e40, 0x1295e08, 0x1270100, 0x1270200, 0x135be38, 0x1270400};

template<class F> void bindFunction(Ptr rva, F fn) {
    functions[base + rva] = reinterpret_cast<Ptr>(fn);
}
template<class F> void setMethod(Ptr table, unsigned slot, F fn) {
    writeAt<Ptr>(table + slot, reinterpret_cast<Ptr>(fn));
}
uint64_t registers[34]{};
int dispatch(int id) { return w6_dispatch(id, registers, 0, base); }
void sceneWord(unsigned off, uint32_t value) { writeAt(owner + off, value); }
int enabled(Ptr obj) { return obj != tables[2]; }
const char *getter(Ptr) { return "fixture"; }
Ptr makeResponse(Ptr) {
    auto p = base + 0x780000;
    assert(!readAt<uint32_t>(p + 8) && actions == releases);
    writeAt(p, base + 0x138ee18);
    writeAt<uint32_t>(p + 8, 1);
    ++actions;
    return p;
}
void release(Ptr response) {
    assert(readAt<uint32_t>(response + 8) == 1);
    assert(!session.response && actions == releases + 1);
    writeAt<uint32_t>(response + 8, 0);
    ++releases;
    if (mode == "release_destroy") {
        uint64_t nested[20]{owner};
        assert(!w6_dispatch(W6_DESTROY, nested, 0, base));
    }
    if (mode == "release_free") w6_manager_event(W5_DESTROY, registers);
}
void initialize(Ptr) { ++starts; if (mode == "begin_boundary") clockUs += 20000; }
void finalize(Ptr) { ++finalizedCount; }
Text basename267(const Text &name) { assert(name == "fixture"); return "file"; }
int decode(Ptr m, const Text &file, const char *arg, Text *out, int a, int b, bool *flag) {
    assert(m == manager && file == "file" && Text(arg) == "fixture" && !a && b == 1);
    assert(reinterpret_cast<Ptr>(flag) == tables[activeTable] + 0xc);
    if (mode == "decode_error" && !activeTable) return 1;
    hit = !activeTable;
    if (!hit) { out->assign("miss"); return 0; }
    out->assign("\n");
    for (int i = 0; i < 97; ++i) out->append(std::to_string(i) + "\n");
    out->append("embedded\0after\nlast", 19);
    return 0;
}
int originalParse(Ptr response, const Text &input) {
    assert(response && input == "miss" && activeTable == 3);
    ++originals;
    return 1;
}
Text parse(Json *value, const char **start, const char **end) {
#if defined(__APPLE__) && defined(__arm64__)
    assert(w6_indirect_result && !(w6_indirect_result & 7));
    assert(w6_indirect_result != reinterpret_cast<Ptr>(value));
    w6_indirect_result = 0;
#endif
    assert(!value->tag && *end == *start + std::strlen(*start));
    auto str = new Text(*start, *end);
    value->tag = 3;
    value->data = reinterpret_cast<Ptr>(str);
    ++parsed;
    clockUs += 470;
    return Text(128, 'x');  // exercise non-SSO x8 storage and destruction
}
Json *destroyJson(Json *value) {
    assert(value->tag == 3);
    delete reinterpret_cast<Text *>(value->data);
    ++freed;
    return value;
}
int apply(Ptr p, Json *value) {
    assert(p == session.response && starts == 1 && finalizedCount == 0);
    const auto &row = *reinterpret_cast<Text *>(value->data);
    assert(row == (applied < 97 ? std::to_string(applied) : applied == 97 ? "embedded" : "last"));
    ++applied;
    if (applied == 12 && mode == "nested_cancel") w6_exit(owner);
    if (applied == 12 && (mode == "exception" || mode == "release_destroy" || mode == "release_free")) throw 1;
    if (applied == 12 && mode == "nested_setter") {
        uint64_t nested[10]{};
        nested[8] = tables[2]; nested[9] = 777;
        w6_manager_event(W5_VERSION, nested);
        writeAt<uint32_t>(tables[2] + 8, 777);
    }
    if (applied == 12 && (mode == "nested_rebuild" || mode == "rebuild_exit")) {
        w6_manager_event(W5_REBUILD, registers);
        if (mode == "rebuild_exit") w6_exit(owner);
    }
    if (applied == 12 && mode == "nested_free") w6_manager_event(W5_DESTROY, registers);
    if (applied == 12 && mode == "nested_step") {
        uint64_t nested[20]{manager}; nested[19] = owner;
        assert(w6_dispatch(W6_STEP, nested, 0, base) == 1 && !nested[0]);
    }
    return (mode != "apply_error" && mode != "multi_error") || applied != 12;
}
void fileError(const Text &v) { assert(v == "fixture"); ++fileErrors; }
void report(int code, const Text &name, const Text &file) {
    assert(code && name == "fixture" && file == "fixture"); ++faults;
}
void handle(Ptr p, int code) { assert(p == manager && code); }
Text resolve(const Text &name, bool *flag) {
    assert(name == "fixture"); *flag = (mode == "cache_disabled");
    return "legacy/fixture";
}
Text &copyPath(Text *dst, const Text &src) { return *dst = src; }
int cacheable(Ptr obj) { return obj == tables[1]; }
int cache(Ptr obj) {
    assert(obj == tables[1] && !reads);
    assert(*reinterpret_cast<const Text *>(obj + 0x10) == "legacy/fixture");
    ++cached;
    unsigned stop = mode == "cache_hit" ? 7 : mode == "open" ? 2 : mode == "header" ? 3 :
                    mode == "version" ? 4 : mode == "body" ? 5 : mode == "trailer" ? 6 : 1;
    if (stop == 1) dispatch(W6_MISSING);
    else {
        for (unsigned i = 2; i <= stop; ++i) dispatch(W6_MISSING + i - 1);
        if (stop >= 3 && stop < 7) { dispatch(W6_DELETE); registers[0] = 1; }
        if (stop < 7) dispatch(W6_DELETED);
    }
    return stop == 7;
}
int readFile(const Text &name, Text *out, size_t *length) {
    assert(name == "legacy/fixture");
    ++reads;
    if (mode == "read_error" && activeTable == 1) return 0;
    if (activeTable == 1) {
        *out = "\nA\n\n\xc3\xa9\r\n";
        for (unsigned i = 0; i < 70; ++i) out->append("X\n");
        out->append("tail");
    } else out->assign("direct");
    *length = out->size();
    return 1;
}
void legacyInit(Ptr) { ++legacyStarts; }
void legacyEnd(Ptr) { ++legacyEnds; }
int row(Ptr obj, Text &str, uint32_t offset) {
    if (obj == tables[1]) {
        offsets.push_back(offset);
        rows.push_back(str);
        clockUs += 500;
        if (mode == "legacy_exception" && rows.size() == 3) throw 1;
        if (mode == "legacy_error" && rows.size() == 3) return 2;
    } else assert(obj == tables[4] && offset == 0 && str == "direct");
    return 0;
}
void writeCache(Ptr obj) {
    assert(obj == tables[1] && legacyEnds == 1);
    ++written;
    alignas(8) unsigned char buf[64]{};
    auto p = new(buf + 8) Text(path);
    { std::ofstream out(path, std::ios::binary); out << "123456789"; }
    w6_dispatch(W6_SAVED, registers, reinterpret_cast<Ptr>(buf), base);
    p->~Text();
}
int special(Ptr obj) { assert(obj == tables[5]); return mode == "multi_error" ? 2 : 0; }
template<int N> void post() {
    postOrder.push_back(N);
    clockUs += 18000;
}

void setup() {
    image.reset(new unsigned char[size]());
    base = reinterpret_cast<Ptr>(image.get());
    owner = base + 0x720000;
    manager = base + 0x730000;
    player = base + 0x740000;
    animation = base + 0x750000;
    writeAt(owner, base + loginVT);
    writeAt(owner + 0x500, player);
    writeAt(owner + 0x508, animation);
    writeAt(player, base + 0x1231058);
    writeAt(animation, base + 0x13a8408);
    writeAt(animation + 0x528, base + 0x750800);
    writeAt(base + 0x750858, base + 0x750900);
    writeAt<int16_t>(base + 0x750914, 10);
    writeAt<int16_t>(base + 0x750916, 30);
    sceneWord(0x4dc, 9);
    sceneWord(0x4e0, 30);
    writeAt(base + 0x15ed850, manager);
    writeAt(manager, base + 0x1272720);
    new(reinterpret_cast<void *>(base + 0x15edf58)) Text(100, 'E');
    for (unsigned i = 0; i < 6; ++i) {
        tables[i] = base + 0x760000 + i * 128;
        nodes[i] = base + 0x770000 + i * 128;
        auto v = base + vt[i];
        writeAt(tables[i], v);
        writeAt<uint32_t>(tables[i] + 8, 100 + i);
        writeAt(nodes[i] + 0x38, tables[i]);
        writeAt(v + 0x10, base + (i == 5 ? 0xabc00 : i == 1 || i == 4 ? legacyLoad : commonLoad));
        setMethod(v, 0x28, enabled);
        setMethod(v, 0x30, getter); setMethod(v, 0x38, getter); setMethod(v, 0x40, getter);
        setMethod(v, 0xb8, makeResponse);
        writeAt(v + 0x50, base + (i == 1 ? 0x2b5164 : 0x75a448));
        setMethod(v, 0x58, row); setMethod(v, 0x60, legacyInit); setMethod(v, 0x68, legacyEnd);
        setMethod(v, 0x70, cacheable);
    }
    new(reinterpret_cast<void *>(tables[1] + 0x10)) Text();
    const uint32_t thunk[] = {
        0xa9be4ff4,0xa9017bfd,0x910043fd,0xaa0103f3,0xaa0003f4,0x91004000,
        0x94324298,0xaa1403e0,0xaa1303e1,0xa9417bfd,0xa8c24ff4,0x141294ae
    };
    std::memcpy(reinterpret_cast<void *>(base + 0x2b5164), thunk, sizeof thunk);
    auto link = [](int parent, int left, int right) {
        if (left >= 0) { writeAt(nodes[parent], nodes[left]); writeAt(nodes[left] + 16, nodes[parent]); }
        if (right >= 0) { writeAt(nodes[parent] + 8, nodes[right]); writeAt(nodes[right] + 16, nodes[parent]); }
    };
    link(3, 1, 5); link(1, 0, 2); link(5, 4, -1);
    writeAt(nodes[3] + 16, manager + 16);
    writeAt(manager + 8, nodes[0]); writeAt(manager + 16, nodes[3]); writeAt<Ptr>(manager + 24, 6);
    setMethod(base + 0x138ee18, 0x20, initialize);
    setMethod(base + 0x138ee18, 0x28, finalize);
    bindFunction(0xd5376c, release); bindFunction(0xa0ec, basename267); bindFunction(0x218380, decode);
    bindFunction(0x1d9d8c, originalParse); bindFunction(0xae44, parse);
#if defined(__APPLE__) && defined(__arm64__)
    w6_parse_target = reinterpret_cast<Ptr>(parse);
    bindFunction(0xae44, w6_parse_bridge);
#endif
    bindFunction(0x10a40, destroyJson); bindFunction(0x1da0ec, apply);
    bindFunction(0xa9c8, fileError); bindFunction(0x75b0ec, report); bindFunction(0x218304, handle);
    bindFunction(0xa410, resolve); bindFunction(0xf45bdc, copyPath); bindFunction(0x75a6f4, cache);
    bindFunction(0xabc4, readFile); bindFunction(0x75aa20, writeCache); bindFunction(0xabc00, special);
    bindFunction(postFunctions[0], post<0>); bindFunction(postFunctions[1], post<1>);
    bindFunction(postFunctions[2], post<2>); bindFunction(postFunctions[3], post<3>);
    bindFunction(postFunctions[4], post<4>); bindFunction(postFunctions[5], post<5>);
}

void checkPost() {
    const Ptr data = base + 0x790000, array = data + 0x100, row = array + 0x100;
    writeAt<uint8_t>(base + 0x1575438, 1);
    writeAt(base + 0x1575400, base + 0x136f970);
    writeAt(base + 0x1575430, data);
    writeAt<Ptr>(data + 8, 2); writeAt(data + 16, array);
    writeAt(array, row); writeAt(array + 8, row + 0x200);
    writeAt(row, base + 0x13861d8); writeAt(row + 0x200, base + 0x13861d8);
    for (int i = 0; i != 2; ++i) {
        int id = W6_POST_A + i;
        Ptr result = base + (i ? 0x15eda60 : 0x15ede68);
        registers[20] = result;
        writeAt<Ptr>(result, 8); writeAt<Ptr>(result + 8, 16);
        assert(!dispatch(id));  // never skip before original clear
        writeAt<Ptr>(result + 8, 8);
        writeAt<Ptr>(data, 0); assert(dispatch(id));
        writeAt<Ptr>(data + 16, 8); assert(!dispatch(id));
        writeAt<Ptr>(data + 16, array);
        writeAt<Ptr>(data, 2);
        writeAt<uint32_t>(row + 0xd0, 2); writeAt<uint32_t>(row + 0xd4, 0);
        writeAt<uint32_t>(row + 0x2d0, 1); writeAt<uint32_t>(row + 0x2d4, 7);
        assert(dispatch(id) && registers[0] == 0);
        writeAt<uint32_t>(row + 0x2d0, 2); registers[0] = 41;
        assert(!dispatch(id) && registers[0] == 41);
        writeAt<uint32_t>(row + 0xd4, 1);
        assert(!dispatch(id));
        writeAt<uint32_t>(row + 0xd4, 0); writeAt<uint32_t>(row + 0x2d4, 0);
        writeAt<Ptr>(array + 8, UINTPTR_MAX - 7); assert(!dispatch(id));
        writeAt(array + 8, row + 0x200);
        writeAt<Ptr>(data, 3); assert(!dispatch(id));
        writeAt<Ptr>(data, 2);
        writeAt<uint8_t>(base + 0x1575438, 0); assert(!dispatch(id));
        writeAt<uint8_t>(base + 0x1575438, 1);
        assert(posts[i].empty == 2 && posts[i].candidate == 2 && posts[i].unknown == 5);
    }
}

void checkFrames() {
    Gaps g{};
    uint64_t t = 20;
    g.tick(t);
    for (uint64_t delta : {50000, 50001, 100000, 100001, 250000, 250001, 500000, 500001}) {
        t += delta; g.tick(t);
    }
    assert(g.intervals == 8 && g.longest == 500001 && g.end == t && g.start == t - 500001);
    assert(g.over[0] == 7 && g.over[1] == 5 && g.over[2] == 3 && g.over[3] == 1);
    Frames f;
    f.begin(100); assert(f.budget(100) == 13000);
    f.end(6500); f.begin(17000); assert(f.budget(17100) == 9267);
    f.end(41000); f.begin(44000); assert(f.budget(44100) == 1000);
    Motion sample;
    sample.sprite(9, 0, 10, 30); sample.sprite(0.5f, 1, 10, 30); sample.sprite(0.5f, 1, 10, 30);
    assert(sample.advances == 1 && sample.frames == 1.5 && sample.seconds == .05);
    sample.bird(4); sample.bird(5); sample.bird(5); sample.bird(0);
    assert(sample.changes == 2);
    w6_frame_begin(); w6_login();
    for (int i = 0; i < 5; ++i) {
        Ptr obj = base + 0x7a0000;
        writeAt(obj, base + Timeline::vtables[i]); registers[0] = obj;
        dispatch(W6_CREATE + i); clockUs += 5; dispatch(W6_CREATED + i);
        dispatch(W6_SHOW); clockUs += 50;
        if (i == 4) dispatch(W6_CONNECT_DONE);
        dispatch(W6_DISMISS);
    }
    dispatch(W6_HOME); clockUs += 230; dispatch(W6_BANNER); clockUs += 410;
    dispatch(W6_BANNER_END); clockUs += 7; dispatch(W6_HOME_END);
    w6_auto(0, 651000, 112); w6_auto(1, 654000, 109); w6_auto(3, 1000000, 107);
    w6_home(); w6_home(); w6_frame_end(); w6_frame_begin();
    assert(logs["w6_created"].size() == 5 && logs["w6_created"][4][2] == 5);
    assert(logs["w6_visible"][4][2] == 50 && logs["w6_exited"][3][1] == 1);
    assert(logs["w6_auto"][0][2] == 651000 && logs["w6_auto_call"][1][2] == 109);
    assert(logs["w6_home_init"][0][1] == 647 && logs["w6_banner"][0][1] == 410);
    assert(logs["w6_connect"][0][0] == 1 && logs["w6_l_gap"].size() == 1);
    assert(logs["w6_auto_at"].size() == 3 && logs["w6_home_at"].size() == 4);
    assert(logs["w6_home_at"][2][2] == 410 && logs["w6_home_at"][3][2] == 647);
    Timeline capped;
    for (unsigned n = 0; n < 256; ++n) capped.event("cap", n, 0, 0);
    assert(logs["cap"].size() == 96 && capped.events == 256);
}

void interfere() {
    if (mode == "error" || mode == "hide" || mode == "destroy") {
        registers[0] = owner;
        dispatch(mode == "hide" ? W6_HIDE : mode == "destroy" ? W6_DESTROY : W6_ERROR);
    } else if (mode == "exit" || mode == "legacy_cancel") w6_exit(owner);
    else if (mode == "rebuild" || mode == "free" || mode == "legacy_rebuild" || mode == "post_rebuild")
        w6_manager_event(mode == "free" ? W5_DESTROY : W5_REBUILD, registers);
    else if (mode == "setter" || mode == "same_version") {
        registers[8] = tables[2];
        registers[9] = mode == "setter" ? 777 : readAt<uint32_t>(tables[2] + 8);
        w6_manager_event(W5_VERSION, registers);
        writeAt<uint32_t>(tables[2] + 8, uint32_t(registers[9]));
    } else if (mode == "response") {
        assert(session.response && session.owned());
        session.responseVT += 8;
    } else if (mode == "state") {
        sceneWord(0x4dc, 10);
        assert(!dispatch(W6_GUARD_BEFORE) && !session.active);
        sceneWord(0x4dc, 9);
    } else if (mode == "different_scene") {
        auto guards = frames.guards;
        registers[19] = owner + 8;
        assert(!dispatch(W6_GUARD_BEFORE) && session.active);
        assert(!dispatch(W6_GUARD_AFTER) && session.active && frames.guards == guards);
        registers[19] = owner;
    } else if (mode == "manager") writeAt(base + 0x15ed850, owner);
    else if (mode == "manager_vt") writeAt(manager, base + 0x1272728);
    else if (mode == "node") writeAt(nodes[0] + 0x38, tables[3]);
    else if (mode == "tree") writeAt<Ptr>(manager + 24, 5);
    else if (mode == "changed_version") writeAt<uint32_t>(tables[5] + 8, 333);
    else if (mode == "scene") writeAt(owner + 0x508, player);
    else if (mode == "current") current = false;
    else if (mode == "generation") {
        mainThread = false; w6_invalidate(); mainThread = true;
    } else if (mode == "free_reuse") {
        mainThread = false; w6_manager_event(W5_DESTROY, registers); mainThread = true;
        // A replacement singleton can have both the same address and vtable.
        assert(readAt(base + 0x15ed850) == manager && session.active);
    }
}

void checkOriginal() {
    registers[0] = manager; registers[19] = owner;
    assert(dispatch(W6_STEP) == 0 && registers[0] == manager && registers[19] == owner);
    assert(!session.active && !session.response && begins == 1 && ends == 1 && releases == actions);
    assert(logs["w6_load"].size() == 1 && logs["w6_work"].size() == 1);
}

void run() {
    w4_current(); w4_manual(); w6_login();
    const bool fallback = mode == "rebuild" || mode == "setter" || mode == "node" || mode == "tree" ||
        mode == "changed_version" || mode == "current" || mode == "generation" || mode == "response" ||
        mode == "nested_step" || mode == "exception" || mode == "nested_rebuild" || mode == "nested_setter" ||
        mode == "legacy_exception" || mode == "legacy_rebuild" || mode == "post_rebuild";
    const bool departed = mode == "error" || mode == "hide" || mode == "destroy" || mode == "exit" ||
        mode == "free" || mode == "legacy_cancel" || mode == "state" || mode == "invalid_leave";
    const bool cancelled = fallback || departed || mode == "manager" || mode == "scene" || mode == "nested_cancel" ||
        mode == "wrong_manager" || mode == "manager_vt" || mode == "free_reuse" || mode == "nested_free" ||
        mode == "rebuild_exit" || mode == "release_destroy" || mode == "release_free";
    const bool failed = mode == "apply_error" || mode == "read_error" || mode == "legacy_error" ||
                        mode == "decode_error" || mode == "multi_error";
    unsigned pending = 0, result = 100;
    for (unsigned i = 0; i < 60 && result == 100; ++i) {
        clockUs += 1000;
        w6_frame_begin();
        w4_enter(reinterpret_cast<unsigned char *>(owner));
        auto left = readAt<uint32_t>(owner + 0x4e0);
        assert(left == (i == 0 ? 2 : 1));
        sceneWord(0x4e0, left - 1);
        if (!i) { w4_leave(); w6_frame_end(); continue; }
        registers[0] = mode == "wrong_manager" && pending ? manager + 8 : manager;
        registers[19] = owner;
        auto decision = dispatch(W6_STEP);
        if (decision == 2) {
            ++pending;
            sceneWord(0x4e0, 1);  // the standalone ARM test executes this instruction
            assert(readAt<uint32_t>(owner + 0x4dc) == 9);
            assert(begins == 1 && ends == 0 && session.active);
            assert(dispatch(W6_GUARD_AFTER) && dispatch(W6_GUARD_BEFORE));
            if (session.response) assert(session.owned());
        } else if (decision == 0) {
            // The ARM stub must receive the original manager, even when the
            // exception or invalidation occurred in the current load callback.
            assert(fallback && registers[0] == manager && registers[19] == owner);
            assert(!session.active && !session.response && !session.open && !session.tree.manager);
            assert(session.plaintext.empty() && session.line.empty() && actions == releases);
            assert(!w4_split_allowed(owner) && ends == 1);
            if (mode == "setter" || mode == "rebuild") {
                assert(i == 2 && pending == 1 && applied == 31 && actions == 1);
                assert(!finalizedCount && session.stopped == 7);
            }
            result = 2;
        } else {
            assert(decision == 1 && registers[0] <= 1);
            result = unsigned(registers[0]);
        }
        if (mode == "invalid_leave" && decision == 2) sceneWord(0x4e0, 0);
        w4_leave();
        if (mode == "invalid_leave" && decision == 2) {
            assert(!session.active && ends == 1);
            sceneWord(0x4e0, 1);
        }
        bool legacy = mode == "legacy_cancel" || mode == "legacy_rebuild";
        if (decision == 2 && ((legacy && session.phase == Phase::LEGACY_ROWS) ||
                              (mode == "post_rebuild" && session.phase == Phase::POST_3F3360) ||
                              (!legacy && mode != "post_rebuild" && pending == 1))) {
            if (mode == "setter" || mode == "rebuild") {
                assert(session.response && actions == 1 && !releases && !session.plaintext.empty());
            }
            interfere();
            if (mode == "setter" || mode == "rebuild") {
                assert(!session.active && !session.response && actions == releases && ends == 1);
            }
        }
        if (decision == 2 && departed && !session.active) result = 0;  // no tick on a dead scene
        writeAt<uint32_t>(player + 0x3a4, i % 4);
        writeAt<float>(animation + 0x54c, float(i % 10));
        writeAt<uint32_t>(animation + 0x558, i / 10);
        clockUs += 1100; w6_frame_end();
        clockUs += i == 1 ? 501000 : 2000;
    }
    w6_frame_begin();
    assert(begins == 1 && ends == 1 && result == (fallback ? 2u : unsigned(!cancelled && !failed)));
    assert(!dispatch(W6_GUARD_AFTER) && !dispatch(W6_GUARD_BEFORE));
    assert(logs["w6_load"].size() == 1 && logs["w6_work"].size() == 1);
    assert(actions == releases && !session.response && session.plaintext.empty() && session.line.empty());
    assert(parsed == applied && applied == freed);
    assert(logs["w4_wait"][0][1] == 2);
    assert(reinterpret_cast<Text *>(base + 0x15edf58)->empty());
    if (cancelled) {
        assert(session.phase == Phase::CANCELLED && !session.scene && !session.bird && !session.sprite);
        assert(!session.tree.manager && !session.tree.count && !session.tree.entries[0].table);
        assert(!session.initialized && !session.finalized && !session.open && !session.responseVT);
        if (mode == "post_rebuild") assert((postOrder == std::vector<unsigned>{0}));
        else assert(postOrder.empty());
        if (mode == "legacy_rebuild" || mode == "legacy_exception")
            assert(!rows.empty() && !legacyEnds && !written && actions == 1);
        if (mode == "exception" || mode == "nested_rebuild" || mode == "nested_setter")
            assert(applied == 12 && actions == 1 && !finalizedCount);
        // A fresh original invocation after a cancelled load never inherits failure.
        checkOriginal();
        return;
    }
    assert((order == std::vector<unsigned>{0, 1, 3, 4, 5}));
    assert(originals == 1 && session.cursor == 6);
    assert(session.phase == (failed ? Phase::FAILED : Phase::DONE));
    assert(!session.active && session.scene == owner);
    if (mode == "reuse_done") {
        // Replace LoginScene at the same heap address without a destroy notification.
        sceneWord(0x4dc, 10);
        writeAt(owner + 0x500, player + 8);
        writeAt(owner + 0x508, animation + 8);
        sceneWord(0x4dc, 9);
    }
    checkOriginal();  // including a same-scene retry after each real table error
    if (mode == "inactive_destroy" || failed) {
        registers[0] = owner + 8;
        assert(!dispatch(W6_DESTROY) && session.scene == owner);
        registers[0] = owner;
        assert(!dispatch(W6_DESTROY) && !session.scene && !session.bird && !session.sprite);
        assert(!dispatch(W6_DESTROY));  // idempotent
        checkOriginal();
    }
    assert(logs["w4_tables"][0][0] == 5 && logs["w4_tables"][0][1] < 500000);
    assert(logs["w6_m_gap"][0][0] > 500000 && logs["w6_m_250"][0][1] == 1);
    if (!failed) {
        assert((postOrder == std::vector<unsigned>{0, 1, 2, 3, 4, 5}));
        for (int id = W5_POST_0; id <= W5_POST_5; ++id) assert(calls[id - W5_FIRST] == 1);
        assert(logs["w6_chocobo"][0][1] == pending && logs["w6_sprite"][0][0] == pending);
        assert(frames.yields == pending && pending >= 8);
        assert(!faults && !fileErrors);
    } else {
        assert(postOrder.empty() && faults == (mode == "multi_error" ? 2u : 1u));
        assert(fileErrors == 1);
    }
    bool bad = mode == "apply_error" || mode == "decode_error" || mode == "multi_error";
    assert(starts == (mode == "decode_error" ? 0u : 1u));
    assert(finalizedCount == !bad && readAt<uint8_t>(tables[0] + 0xd) == !bad);
    if (!bad) assert(applied == 99);
    assert(cached == (mode != "cache_disabled"));
    if (mode == "cache_hit") {
        assert(rows.empty() && reads == 1 && !written && legacyStarts == 1 && legacyEnds == 1);
        assert(session.index.reason == 7);
    } else if (mode == "read_error") {
        assert(rows.empty() && reads == 2 && !written);
    } else if (mode == "legacy_error") {
        assert(rows.size() == 3 && !written && legacyEnds == 1);
    } else {
        assert(rows.size() == 73 && rows[1] == "\xc3\xa9\r" && rows.back() == "tail");
        assert(offsets[0] == 1 && offsets[1] == 4 && offsets[2] == 8 && offsets.back() == 148);
        assert(legacyStarts == 2 && legacyEnds == 2 && reads == 2);
        assert(written == (mode != "cache_disabled"));
        if (written) assert(session.index.writes == 1 && session.index.exists == 1 && session.index.size == 9);
        unsigned reason = mode == "open" ? 2 : mode == "header" ? 3 : mode == "version" ? 4 :
                          mode == "body" ? 5 : mode == "trailer" ? 6 : mode == "cache_disabled" ? 9 : 1;
        assert(session.index.reason == reason);
        assert(session.index.removed == (reason >= 3 && reason <= 6));
    }
}
} // namespace

uintptr_t w6_test_fn(Ptr p) {
    if (p < base || p >= base + size) return p;
    assert(functions.count(p));
    return functions.at(p);
}
bool w6_test_main() { return mainThread; }
bool w6_test_read(Ptr p, void *out, size_t n) {
    if (p < base || p > base + size - n) return false;
    std::memcpy(out, reinterpret_cast<void *>(p), n);
    return true;
}
extern "C" uintptr_t exvkr_base() { return base; }
extern "C" void w1_emit(const char *tag, int64_t a, int64_t b, int64_t c) { logs[tag].push_back({a,b,c}); }
extern "C" uint64_t w1_now() { return clockUs; }
extern "C" uint64_t w6_epoch() { return 900000; }
extern "C" void w5_begin() { ++begins; }
extern "C" void w5_end() { assert(!trackingTable); ++ends; }
extern "C" int w5_is_current() { return current; }
extern "C" void w5_table(Ptr p, Ptr, Ptr) {
    trackingTable = p != 0;
    if (!p) return;
    for (unsigned i = 0; i < tables.size(); ++i) {
        if (tables[i] == p) { activeTable = i; order.push_back(i); return; }
    }
    assert(false);
}
extern "C" void w5_parser(Ptr, Ptr) {}
extern "C" int w5_move_input(void *from, void *to) {
    if (!hit) return 0;
    static_cast<Text *>(from)->swap(*static_cast<Text *>(to));
    return 1;
}
extern "C" void w5_slices(uint64_t, uint64_t) {}
extern "C" int w5_dispatch(int id, uint64_t *, Ptr, Ptr) { ++calls[id-W5_FIRST]; return 0; }
extern "C" unsigned w4_read_line(void *, void *) { assert(false); return 0; }

int main(int argc, char **argv) {
    assert(argc == 3);
    mode = argv[1]; path = argv[2];
    setup();
    if (mode == "post") checkPost();
    else if (mode == "frames") checkFrames();
    else run();
    reinterpret_cast<Text *>(base + 0x15edf58)->~Text();
    reinterpret_cast<Text *>(tables[1] + 0x10)->~Text();
    std::printf("W6_NATIVE_OK %s\n", mode.c_str());
}
