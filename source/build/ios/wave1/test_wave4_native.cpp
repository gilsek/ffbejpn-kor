// Host-only test. No iOS SDK, game code or data files are executed.
#include <array>
#include <cassert>
#include <cstring>
#include <new>
#include <random>
#include <sstream>
#include <string>
#include <vector>

extern "C" {
#include "ios_wave1.h"
#include "ios_wave4.h"
}

struct Entry { std::string tag; int64_t a, b, c; };
static std::vector<Entry> log_rows;
static uint64_t ticks;

extern "C" uint64_t w1_now() { return ++ticks; }
extern "C" void w1_emit(const char *tag, int64_t a, int64_t b, int64_t c) {
    log_rows.push_back({tag, a, b, c});
}

static void compare(const std::string &input) {
    std::istringstream original(input), candidate(input);
    std::string a("initial"), b("initial");
    do {
        auto prior = b;
        std::getline(original, a);
        unsigned consumed = w4_read_line(&candidate, &b);
        if (!consumed) {
            assert(b == prior);
            std::getline(candidate, b);
        } else {
            assert(consumed == b.size() + 1);
        }
        assert(a == b && original.rdstate() == candidate.rdstate());
        assert(original.gcount() == candidate.gcount());
        assert(original.rdbuf()->in_avail() == candidate.rdbuf()->in_avail());
    } while (original);
}

struct SplitBuffer : std::streambuf {
    char first[3] = {'a', 'b', 'c'};
    char second[3] = {'d', '\n', 'e'};
    SplitBuffer() { setg(first, first, first + 3); }
    int_type underflow() override {
        if (eback() == second) return traits_type::eof();
        setg(second, second, second + 3);
        return traits_type::to_int_type(*gptr());
    }
};

static void lines() {
    compare("");
    compare("\n\n");
    compare(" \r\n한글 日本語 \nend");
    compare(std::string("ab\0cd\n\xff\n", 8));
    compare(std::string(1 << 20, 'a') + "\nshort\nlast");
    std::mt19937 rng(267);
    std::string random;
    for (int i = 0; i < 4000; ++i) {
        int n = rng() % 600;
        for (int j = 0; j < n; ++j) random += static_cast<char>(rng());
        random += '\n';
    }
    compare(random);
    std::istringstream in("test\nlast");
    std::ostringstream tied;
    std::string s = "keep";
    in.tie(&tied);
    assert(!w4_read_line(&in, &s));
    in.tie(nullptr);
    in.exceptions(std::ios::badbit);
    assert(!w4_read_line(&in, &s));
    in.exceptions(std::ios::goodbit);
    in.setstate(std::ios::failbit);
    assert(!w4_read_line(&in, &s));
    in.clear();
    assert(!w4_read_line(nullptr, &s) && !w4_read_line(&in, nullptr));
    assert(s == "keep" && in.tellg() == 0);
    assert(w4_read_line(&in, &s) == 5 && s == "test");
    assert(!w4_read_line(&in, &s) && s == "test" && in.tellg() == 5);
    SplitBuffer chunks;
    std::istream split(&chunks);
    assert(!w4_read_line(&split, &s) && s == "test" && chunks.in_avail() == 3);
    assert(std::getline(split, s) && s == "abcd");
    assert(!w4_read_line(&split, &s) && s == "abcd");
    assert(std::getline(split, s) && s == "e" && split.eof());
}

static void put(unsigned char *scene, int offset, uint32_t n) {
    std::memcpy(scene + offset, &n, sizeof n);
}

static void master(bool fast, const std::string &scenario) {
    constexpr uintptr_t base = 0x100000000ULL;
    uintptr_t table = base + 0x1361e40, parser = base + 0x138ee18;
    std::array<uint64_t, 31> x{};
    auto dispatch = [&](int id, uintptr_t sp = 0) { return w4_dispatch(id, x.data(), sp, base); };
    std::array<unsigned char, 0x520> scene{};
    put(scene.data(), 0x4dc, 9);
    put(scene.data(), 0x4e0, 30);
    const auto original = scene;
    auto ignored = [&]() {
        auto before = scene;
        w4_enter(scene.data());
        assert(!dispatch(W4_BEGIN));
        w4_leave();
        assert(scene == before && log_rows.empty());
    };
    w4_enter(nullptr);
    w4_leave();
    ignored();
    w4_current();
    ignored();
    w4_manual();
    if (scenario == "menu") {
        w4_disable();
        w4_manual();
        w4_current();
        ignored();
        return;
    }
    put(scene.data(), 0x4dc, 8);
    ignored();
    scene = original;
    scene[0x512] = 1;
    ignored();
    scene = original;
    put(scene.data(), 0x4e0, 29);
    ignored();
    scene = original;
    w4_enter(scene.data());
    auto expected = original;
    if (fast) put(expected.data(), 0x4e0, 2);
    assert(scene == expected && log_rows.size() == 1);
    assert(log_rows[0].tag == "w4_wait" && log_rows[0].a == 30 &&
           log_rows[0].b == (fast ? 2 : 30) && log_rows[0].c == fast);
    w4_leave();
    bool interrupted = scenario != "normal";
    if (scenario == "interrupt") w4_disable();
    if (scenario == "counter") {
        put(scene.data(), 0x4e0, 4);
        w4_enter(scene.data());
        w4_leave();
    }
    for (int left = fast ? 1 : 29; left > 0; --left) {
        put(scene.data(), 0x4e0, left);
        w4_enter(scene.data());
        if (left > 1) w4_leave();
    }
    // Simulate the real register layout of the 267 caller for a single row.
    alignas(16) unsigned char space[0x48 + sizeof(std::istringstream)]{};
    auto sp = reinterpret_cast<uintptr_t>(space);
    static_assert(sizeof(std::string) <= 0x18, "test requires Apple-compatible libc++");
    auto line = new (space + 0x30) std::string("old");
    auto input = new (space + 0x48) std::istringstream("한글\r\nend");
    auto begin = [&](uintptr_t method) {
        x[0] = reinterpret_cast<uintptr_t>(&table);
        x[8] = base + method;
        assert(!dispatch(W4_BEGIN));
        ticks += 9;
        x[0] = reinterpret_cast<uintptr_t>(&parser);
        assert(!dispatch(W4_PARSE));
        ticks += 9;
        x[19] = x[0];
        x[0] = sp + 0x48;
        x[1] = sp + 0x30;
        x[2] = 10;
    };
    auto end = [&](int result) { x[0] = result; assert(!dispatch(W4_END)); };
    table++;
    begin(0x1d5720);
    assert(!dispatch(W4_LINE, sp));
    end(0);
    table--;
    parser += 8;
    begin(0x1d5720);
    assert(!dispatch(W4_LINE, sp));
    end(0);
    parser -= 8;
    begin(0x75a1c0);
    assert(!dispatch(W4_LINE, sp));
    end(1);
    begin(0x1d5720);
    assert(!dispatch(W4_LINE, sp + 8));
    x[2] = '\r';
    assert(!dispatch(W4_LINE, sp));
    x[2] = 0xfeed0000000aULL;  // only the character argument's low byte is defined
    ++x[19];
    assert(!dispatch(W4_LINE, sp));
    --x[19];
    w4_enter(nullptr);
    assert(!dispatch(W4_LINE, sp));
    w4_leave();
    assert(input->tellg() == 0 && *line == "old");
    const auto before = x;
    assert(dispatch(W4_LINE, sp) == int(fast && !interrupted));
    assert(x == before);
    if (fast && !interrupted) {
        assert(*line == "한글\r" && !dispatch(W4_LINE, sp));
    } else {
        assert(*line == "old" && input->tellg() == 0);
    }
    ticks += 1000;
    end(0);
    for (int i = 0; i < 10; ++i) {
        table += 8;
        begin(0x1d5720);
        ticks += i;
        end(0);
    }
    w4_leave();
    using Stream = std::istringstream;
    using Text = std::string;
    input->~Stream();
    line->~Text();
    if (interrupted) {
        assert(log_rows.size() == 1);
    } else {
        assert(log_rows.size() == 13);
        assert(log_rows[1].tag == "w4_tables" && log_rows[1].a == 14 && log_rows[1].b > log_rows[1].c);
        assert(log_rows[2].tag == "w4_split" && log_rows[2].a == 13 && log_rows[2].c == 19);
        assert(log_rows[2].b + log_rows[2].c + log_rows[1].c == log_rows[1].b);
        assert(log_rows[3].tag == "w4_errors" && log_rows[3].a == 1 &&
               log_rows[3].b == 0 && log_rows[3].c == 0);
        assert(log_rows[4].tag == "w4_rows" && log_rows[4].b == fast &&
               log_rows[4].c == (fast ? 8 : 0));
        assert(log_rows[5].tag == "w4_table" && log_rows[5].a == 0x1361e40 && log_rows[5].c >= 1000);
        for (int i = 6; i < 13; ++i) assert(log_rows[i].b <= log_rows[i - 1].b);
    }
    scene = original;
    w4_enter(scene.data());
    w4_leave();
    assert(scene == original);  // never alter a retry or a subsequent login
}

int main(int argc, char **argv) {
    assert(argc == 3);
    lines();
    master(std::string(argv[1]) == "fast", argv[2]);
}
