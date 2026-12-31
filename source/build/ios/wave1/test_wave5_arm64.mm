// Compiled for the synthetic macOS fixture only, never into a diagnostic IPA.
// Include the implementation so the real worker and private tracker can be
// exercised without exporting a test interface or reading game data.
#include "ios_wave5.mm"
#include <array>
#include <cassert>
#include <cstdio>
#include <fstream>
#include <sstream>
#include <sys/mman.h>
#include <thread>

extern "C" {
extern unsigned char fixture_base[];
extern unsigned char fixture_data_page[];
void run_site(uintptr_t pc, uint64_t *x);
void read_logos(float *out);
void fake_virtual(void);
}

namespace {
const uintptr_t base = reinterpret_cast<uintptr_t>(fixture_base);
using Registers = std::array<uint64_t, 34>;
using Stream = std::istringstream;
using Text = std::string;
std::array<unsigned, W5_LIMIT - W5_FIRST> seen{};
std::string path, sample, expected;
const char arg[] = "mock";
unsigned copies, originals, lineFallback, logs;
std::atomic<unsigned> decoded{0};
}

extern "C" uint64_t w1_now() { return micros(mach_absolute_time()); }
extern "C" void w1_emit(const char *, int64_t, int64_t, int64_t) { ++logs; }
extern "C" uintptr_t exvkr_base() { return base; }
#if WAVE6
static unsigned invalidations;
extern "C" void w6_invalidate() { ++invalidations; }
extern "C" int w6_pending(uintptr_t) { return 0; }
#endif

extern "C" int fixture_dispatch(int id, uint64_t *x) {
    assert(id >= W5_FIRST && id < W5_LIMIT);
    ++seen[id - W5_FIRST];
    return w5_dispatch(id, x, x[32], base);
}

extern "C" bool decode_row(const char *input, const char *argument, Text *out) {
    assert(!pthread_main_np() && argument == arg);
    ++decoded;
    out->assign(input);
    return *out != "FAIL";
}
extern "C" bool original_decode(const char *p, const char *argument, Text *out) {
    assert(pthread_main_np() && path == p && argument == arg);
    ++originals;
    return !out->empty();
}
extern "C" Text *original_copy(Text *dst, const Text *src) {
    ++copies;
    *dst = *src;
    return dst;
}
extern "C" std::istream *original_line(std::istream *in, Text *out, int c) {
    ++lineFallback;
    return &std::getline(*in, *out, static_cast<char>(c));
}

extern "C" void make_frame(uintptr_t site, uint64_t *x, unsigned char *sp) {
    if (site == 0x2183f0) {
        Text *p = new (sp + 0x28) Text(path);
        x[0] = reinterpret_cast<uintptr_t>(p->c_str());
    }
    if (site == 0x1d9e2c) {
        static_assert(sizeof(Stream) + 0x48 < 0x1c0);
        new (sp + 0x30) Text;
        auto *in = new (sp + 0x48) Stream(sample);
        x[0] = reinterpret_cast<uintptr_t>(in);
        x[1] = reinterpret_cast<uintptr_t>(sp + 0x30);
        stats.stream = x[0];
    }
}
extern "C" void finish_frame(uintptr_t site, uint64_t *x, unsigned char *sp) {
    if (site == 0x2183f0) reinterpret_cast<Text *>(sp + 0x28)->~Text();
    if (site == 0x1d9e2c) {
        Text &out = *reinterpret_cast<Text *>(sp + 0x30);
        auto &in = *reinterpret_cast<Stream *>(sp + 0x48);
        if (x[0] == 77) {
            assert(Text(reinterpret_cast<const char *>(x[21])) == expected);
            assert(in.rdbuf()->in_avail() == 4);
        } else assert(out == expected);
        out.~Text();
        in.~Stream();
    }
}

static void check_snapshot() {
    // Layout of the 267 manager, including the end node and parent links.
    // A synthetic read-only image contains only a dummy constant getter.
    struct Table { uintptr_t vt; uint32_t version, flag; };
    struct Node { uintptr_t left, right, parent, unused[4], table; };
    struct Manager { uintptr_t vt, first, root, count; };
    static_assert(offsetof(Node, table) == 0x38);
    std::array<Node, 163> nodes{};
    std::array<Table, 163> tables{};
    std::vector<unsigned char> bytes(0x15ee000 + 4096);
    uintptr_t addr = (reinterpret_cast<uintptr_t>(bytes.data()) + 4095) & ~uintptr_t(4095);
    auto store = [](uintptr_t p, auto value) { std::memcpy(reinterpret_cast<void *>(p), &value, sizeof value); };
    auto start = reinterpret_cast<uintptr_t>(&nodes[0]);
    Manager manager{addr + 0x1272720, start, 0, nodes.size()};
    store(addr + 0x15ed850, reinterpret_cast<uintptr_t>(&manager));
    auto build = [&](auto &self, unsigned lo, unsigned hi, uintptr_t parent) -> uintptr_t {
        if (lo == hi) return 0;
        const unsigned mid = (lo + hi) / 2;
        auto &n = nodes[mid];
        auto current = reinterpret_cast<uintptr_t>(&n);
        n.parent = parent;
        n.left = self(self, lo, mid, current);
        n.right = self(self, mid + 1, hi, current);
        n.table = reinterpret_cast<uintptr_t>(&tables[mid]);
        tables[mid] = {addr + (mid % 4 == 3 ? mission : ability), mid, 0x3344};
        return current;
    };
    manager.root = build(build, 0, nodes.size(), reinterpret_cast<uintptr_t>(&manager.root));
    uintptr_t vt = addr + ability;
    store(vt + 0x10, addr + common);
    store(vt + 0x28, addr + 0x75a440);
    store(vt + 0x88, addr + 0x1dc80);
    for (unsigned off : {0x30, 0x38, 0x40}) store(vt + off, addr + 0x4000);
    uint32_t pages = 0x10a2 - 4;
    store(addr + 0x4000, 0x90000000U | (pages & 3) << 29 | (pages >> 2) << 5);
    store(addr + 0x4004, 0x91000000U | (0x100U << 10));
    store(addr + 0x4008, 0xd65f03c0U);
    std::memcpy(reinterpret_cast<void *>(addr + 0x10a2100), arg, sizeof arg);
    auto resolver = +[](uintptr_t, const char *name) {
        assert(pthread_main_np() && !std::strcmp(name, arg));
        char cwd[4096];
        assert(getcwd(cwd, sizeof cwd));
        return Text(cwd) + "/" + path;
    };
    std::vector<Job> jobs;
    std::thread denied([&] { assert(!snapshot(addr, jobs, resolver)); });
    denied.join();
    assert(jobs.empty() && snapshot(addr, jobs, resolver) && jobs.size() == 123);
    unsigned index = 0;
    for (unsigned i = 0; i < tables.size(); ++i) {
        assert(tables[i].flag == 0x3344);
        if (i % 4 == 3) continue;
        const Job &item = jobs[index++];
        assert(item.table == nodes[i].table && item.version == i && item.prioritize);
        assert(item.argument == reinterpret_cast<const char *>(addr + 0x10a2100));
    }
    jobs.clear();
    store(addr + 0x4008, 0U);
    assert(!snapshot(addr, jobs, resolver) && jobs.empty());
    store(addr + 0x4008, 0xd65f03c0U);
    --manager.count;
    assert(!snapshot(addr, jobs, resolver));
}

static void fixture() {
    static_assert(W5_LIMIT - W5_FIRST == 44);
    assert((base & 0x3fff) == 0);
    // Only the explicitly reserved zero page in the synthetic executable
    // becomes anonymous RW memory. Leave every instruction and stub RX.
    auto *page = fixture_data_page;
    assert(reinterpret_cast<uintptr_t>(page) == base + (W5_LINE_FLAG_RVA & ~0x3fff));
    assert(getpagesize() == 0x4000);
    assert(mmap(page, 0x4000, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON | MAP_FIXED,
                -1, 0) == page);
    auto *flag = reinterpret_cast<uint32_t *>(base + W5_LINE_FLAG_RVA);
    auto *dispatch = reinterpret_cast<uintptr_t *>(base + W5_LINE_FLAG_RVA - 8);
    *dispatch = 0x123456789abcdef0ULL;
    assert(!*flag);
    float times[13]{};
    read_logos(times);
    const float want[] = {.125, .1875, .625, .1875, .625, .1875, .1875,
                          .1875, .625, .1875, .875, .1875, .1875};
    assert(!std::memcmp(times, want, sizeof times));
    Registers x{};
    auto run = [&](uintptr_t pc) { run_site(pc, x.data()); return x[0]; };
    unsigned bypasses = 0;
    auto bypass = [&] {
        assert(!*flag);
        unsigned calls = seen[W5_LINE - W5_FIRST];
        auto saved = x;
        sample = "inactive\nlast";
        expected = "inactive";
        x[2] = 0xfeed00000000000aULL;
        x[21] = 0x1234;
        x[25] = 0x5678;
        x[31] = 0xa0000000;
        unsigned count = lineFallback;
        run(0x1d9e2c);
        assert(seen[W5_LINE - W5_FIRST] == calls && lineFallback == count + 1);
        assert(x[32] == base + 0x1d9e30 && x[33] == x[31]);
        assert(x[2] == 0xfeed00000000000aULL && x[21] == 0x1234 && x[25] == 0x5678);
        assert(*dispatch == 0x123456789abcdef0ULL);
        ++bypasses;
        x = saved;
    };
    bypass();  // before begin
    run(0x216fc4);
    run(0x216f70);
    run(0x4c3d24);
    assert(registered.load());
    w5_current();
    assert(w5_is_current());
    struct Table { uintptr_t vt; uint32_t version; } table{base + ability, 5};
    const uintptr_t object = reinterpret_cast<uintptr_t>(&table);
    x[8] = object;
    x[9] = 7;
    image.store(base);
    auto stale = std::make_shared<Queue>(std::vector<Job>{});
    std::atomic_store(&active, stale);
    run(0x1dcac);
    assert(table.version == 7 && stale->cancelled() && requested.load());
    requested.store(false);

    path = "mock-input.dat";
    Text raw(4096, 'x');
    { std::ofstream f(path); f << raw << "\n\nsecond\nlast"; }
    check_snapshot();
    Signature sig{};
    assert(inspect(path.c_str(), sig));
    Job job{object, 7, path, sig, arg, true};
    auto queue = std::make_shared<Queue>(std::vector<Job>{job});
    std::atomic_store(&active, queue);
    const char *originalPointer = nullptr;
    std::thread worker([&] {
        @autoreleasepool {
            queue->work([&](const Job &item, Text &out, auto abort) {
                bool ok = prepare(item, out, abort, base);
                originalPointer = out.data();
                return ok;
            });
        }
    });
    worker.join();
    assert(decoded.load() == 3 && originalPointer);
    w5_begin();
    w5_table(object, ability + 8, common);
    bypass();  // ordinary parser without a ready buffer
    w5_table(object, ability + 8, common);
    Text text, dst;
    x[19] = x[2] = reinterpret_cast<uintptr_t>(&text);
    x[20] = x[1] = reinterpret_cast<uintptr_t>(arg);
    assert(run(0x2183f0) == 42 && !originals);
    assert(text == raw + "\nsecond\nlast" && originalPointer == text.data());
    assert(queue->reserved() == 0);
    uintptr_t parser = base + 0x1000;
    w5_parser(parser, reinterpret_cast<uintptr_t>(&text));
    x[0] = reinterpret_cast<uintptr_t>(&dst);
    x[19] = x[0] - 0x40;
    x[1] = x[22] = reinterpret_cast<uintptr_t>(&text);
    x[21] = 8;
    assert(run(0x1da4a8) == reinterpret_cast<uintptr_t>(&dst));
    assert(*flag && !copies && dst.data() == originalPointer && text.empty());
    x[19] = parser;
    x[2] = 0xdeadbeef0000000aULL;
    expected = raw;
    sample = raw + "\nlast";
    x[25] = 0x1234;
    assert(run(0x1d9e2c) == 77 && lineFallback == bypasses && x[25] == 0);
    expected = sample = "unterminated";
    run(0x1d9e2c);
    assert(lineFallback == bypasses + 1);
    expected = "abc";
    sample = "abc\rxyz";
    x[2] = '\r';
    run(0x1d9e2c);
    assert(lineFallback == bypasses + 2);
    auto before = logs;
    for (int i = 0; i < 100; ++i) {
        x[8] = 42;
        assert(run(0x1d9e90) == 15);
        assert(run(0x1d9eac) == 17 && x[21] == 17);
    }
    assert(before == logs && stats.json.count == 100 && stats.apply.count == 100);
    w5_table(object, ability, common);
    x[19] = x[2] = reinterpret_cast<uintptr_t>(&text);
    x[20] = x[1] = reinterpret_cast<uintptr_t>(arg);
    assert(run(0x2183f0) == 41 && originals == 1 && stats.fallback.count == 1);
    x[0] = reinterpret_cast<uintptr_t>(&text);
    x[1] = reinterpret_cast<uintptr_t>(&dst);
    run(0x1da4a8);
    assert(copies == 1 && text == dst);
    w5_table(object, mission, 0x75a1c0);
    bypass();  // non-common table after a successful transfer
    x[0] = 0;
    assert(run(0x75a488) == 52);
    x[0] = 1;
    assert(run(0x75a488) == 51 && stats.cacheHits == 1 && stats.cache.count == 2);
    x[8] = reinterpret_cast<uintptr_t>(&fake_virtual);
    assert(run(0x75a584) == 213 && x[22] == 213 && stats.row.count == 1);
    run(0x75a5f0);
    assert(x[22] == 0 && stats.write.count == 1);
    w5_table(0, 0, 0);
    run(0x218364);
    run(0x2182ac);
    for (auto &p : stats.post) assert(p.count == 1);
    run(0xb06c);
    run(0xb110);
    assert(stats.convert.count == 1);
    w5_table(object, ability, common);
    assert(*flag);  // an early exit can skip the normal end-of-table event
#if WAVE6
    // Run the real consumer again, this time transferring its output into the
    // long-lived session buffer. Rejection and release must not consume twice.
    assert(!w5_move_input(&text, &dst));
    auto second = std::make_shared<Queue>(std::vector<Job>{job});
    std::atomic_store(&active, second);
    std::thread next([&] {
        @autoreleasepool {
            second->work([&](const Job &item, Text &out, auto abort) {
                bool ok = prepare(item, out, abort, base);
                originalPointer = out.data();
                return ok;
            });
        }
    });
    next.join();
    Text from, pendingText, occupied("keep");
    x[19] = x[2] = reinterpret_cast<uintptr_t>(&from);
    x[20] = x[1] = reinterpret_cast<uintptr_t>(arg);
    assert(run(0x2183f0) == 42 && from.data() == originalPointer);
    assert(!w5_move_input(&text, &pendingText) && !w5_move_input(&from, &occupied));
    assert(occupied == "keep" && from.data() == originalPointer);
    assert(w5_move_input(&from, &pendingText) && pendingText.data() == originalPointer);
    assert(!*flag && from.empty() && !w5_move_input(&from, &text));
    w5_parser(parser, reinterpret_cast<uintptr_t>(&pendingText));
    assert(stats.parser == parser && stats.input == reinterpret_cast<uintptr_t>(&pendingText));
    auto slices = stats.slices, bytes = stats.slicedBytes;
    w5_slices(3, pendingText.size());
    assert(stats.slices == slices + 3 && stats.slicedBytes == bytes + pendingText.size());
    assert(second->reserved() == 0 && !second->cancelled());
    assert(pendingText == raw + "\nsecond\nlast");
    assert(stats.hits == 2 && stats.swaps == 2);
    queue = second;
#endif
    w5_end();
    assert(queue->cancelled());
    bypass();  // after end
    // If the file changes between publication and use, never swap a stale buffer.
    Queue changed({job});
    changed.work([](const Job &, Text &out, auto) { out = "stale"; return true; });
    { std::ofstream f(path); f << "changed"; }
    Signature replacement{};
    assert(inspect(path.c_str(), replacement) && !(replacement == sig));
    Text untouched;
    assert(!changed.consume(object, 7, path.c_str(), arg, replacement, untouched));
    assert(untouched.empty() && changed.cancelled() && changed.reserved() == 0);
    assert(!prepare(job, untouched, [] { return false; }, base));
    // Exercise the third line-stub outcome via the real W4 tracker. A cold
    // ability table can still use the older copying fast path on a full LF line.
    std::array<unsigned char, 0x520> scene{};
    auto put32 = [&](size_t offset, uint32_t n) { std::memcpy(scene.data() + offset, &n, sizeof n); };
    put32(0x4dc, 9);
    put32(0x4e0, 30);
    w4_current();
    w4_manual();
    w4_enter(scene.data());
    w4_leave();
    assert(scene[0x4e0] == 2);
    put32(0x4e0, 1);
    w4_enter(scene.data());
    x[0] = object;
    x[8] = base + common;
    assert(!w4_dispatch(W4_BEGIN, x.data(), 0, base));
    uintptr_t abilityParser = base + 0x138ee18;
    x[19] = x[0] = reinterpret_cast<uintptr_t>(&abilityParser);
    x[1] = reinterpret_cast<uintptr_t>(&dst);
    assert(!w4_dispatch(W4_PARSE, x.data(), 0, base));
    sample = "fallback\nlast";
    expected = "fallback";
    x[2] = 0xabcd00000000000aULL;
    assert(*flag && run(0x1d9e2c) != 77 && lineFallback == bypasses + 2);
    x[0] = 0;
    assert(!w4_dispatch(W4_END, x.data(), 0, base));
    w4_leave();
    bypass();
    assert(bypasses == 5 && seen[W5_LINE - W5_FIRST] == 4);
    const uintptr_t edges[] = {0x6c7e24,0x6c7e94,0x6c7eb0,0x6c7f28,0x6c8078,0x6c82d4,0x6c83b4,
                               0x6c83c0,0x6c83d8,0x6c83e4,0x6c83fc,0x6c8408,0x6c89e0,0x6c89f8,
                               0x6c8a60,0x6c8a74};
    for (unsigned i = 0; i < 16; ++i) {
        run(0x6c7df4);
        x[0] = i == 0;
        x[8] = x[31] = 0;
        run(edges[i]);
        assert(home.reasons[i] == 1);
    }
    x[0] = 0; run(edges[0]);
    x[31] = 1U << 30; run(edges[2]);
    x[8] = 1U << 31; run(edges[6]);
    x[0] = 1; run(edges[8]); run(edges[10]);
    for (auto n : home.reasons) assert(n == 1);
    w5_home_summary();
    for (auto n : seen) assert(n > 0);
    auto pending = std::make_shared<Queue>(std::vector<Job>{job});
    std::atomic_store(&active, pending);
    requested.store(true);
    w5_current();
    w5_cancel();
    assert(w5_is_current() && pending->cancelled() && !std::atomic_load(&active));
    assert(!requested.load() && prefetch_gate.load() == 2);
    w5_data_invalidate();
    assert(!w5_is_current() && prefetch_gate.load() == 2);
#if WAVE6
    assert(invalidations == 1);
    std::printf("W6_W5_BRIDGE_OK zero_copy=1 release=1 invalidation=1\n");
#endif
    std::printf("ARM64_W5_OK sites=%zu fmov=13 snapshot=123/163 hit=1 miss=1 line_paths=3 bypass=5 "
                "inactive_dispatch=0 gates=ok json=100 apply=100 post=6 home=16\n",
                seen.size());
}

int main() {
    @autoreleasepool { fixture(); }
}
