// macOS arm64, synthetic input only. The assembly fixture calls these callbacks.
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <new>
#include <sstream>
#include <string>

extern "C" {
#include "ios_wave1.h"
#include "ios_wave4.h"
extern unsigned char fixture_base[];
int load_fixture(uintptr_t *, uintptr_t *);
}

using std::getline;
using std::istream;
using std::istringstream;
using std::string;

static const uintptr_t base = reinterpret_cast<uintptr_t>(fixture_base);
static string data, line;
static istringstream reference;
static int status, observed[4], original, fast, count;
static constexpr int texts = 4;

extern "C" uint64_t w1_now() {
    static uint64_t t;
    return ++t;
}

extern "C" void w1_emit(const char *tag, int64_t a, int64_t b, int64_t c) {
    if (!strcmp(tag, "w4_tables"))
        assert(a == texts && b > c);
    if (!strcmp(tag, "w4_errors"))
        assert(a == 1 && b == 0 && c == 0);
    if (!strcmp(tag, "w4_rows")) {
        assert(a == 2 * count);
        assert(b == (fast ? 2 * (count - 2) : 0));
    }
}

extern "C" int fixture_dispatch(int id, const uint64_t *regs) {
    assert(id >= W4_BEGIN && id <= W4_LINE);
    ++observed[id - W4_BEGIN];
    if (id == W4_BEGIN)
        assert(regs[8] == base + 0x1d5720);
    if (id == W4_LINE)
        assert(regs[0] == regs[32] + 0x48 && regs[1] == regs[32] + 0x30 && regs[2] == 10);
    return w4_dispatch(id, regs, regs[32], base);
}

extern "C" void new_input(unsigned char *sp) {
    static_assert(sizeof(string) == 0x18 && sizeof(istringstream) <= 0x190 - 0x48);
    reference.clear();
    reference.str(data);
    line.clear();
    new (sp + 0x30) string;
    new (sp + 0x48) istringstream(data);
}

extern "C" istream *fallback(istream *in, string *out, int delim) {
    assert(delim == 10);
    ++original;
    return &getline(*in, *out, '\n');
}

extern "C" int check_input(unsigned char *sp, istream *input) {
    assert((void *)input == sp + 0x48);
    getline(reference, line);
    auto &out = *reinterpret_cast<string *>(sp + 0x30);
    assert(input->rdstate() == reference.rdstate() && out == line);
    assert(input->rdbuf()->in_avail() == reference.rdbuf()->in_avail());
    return !!reference;
}

extern "C" int delete_input(unsigned char *sp) {
    reinterpret_cast<string *>(sp + 0x30)->~string();
    reinterpret_cast<istringstream *>(sp + 0x48)->~istringstream();
    return status;
}

int main(int argc, char **argv) {
    assert(argc == 2);
    fast = string(argv[1]) == "fast";
    assert(!(base & 4095));
    data = "\n한글\r\n日本語\n" + string("ab\0cd\n", 6) + string(10000, 'x') + "\nlast";
    count = static_cast<int>(std::count(data.begin(), data.end(), '\n')) + 2;
    unsigned char scene[0x520] = {};
    scene[0x4dc] = 9;
    w4_current();
    w4_manual();
    scene[0x4e0] = 30;
    for (;;) {
        w4_enter(scene);
        if (--scene[0x4e0] == 0)
            break;
        w4_leave();
    }
    uintptr_t table = base + 0x1361e40, parser = base + 0x138ee18;
    status = 0;
    assert(load_fixture(&table, &parser) == 77);
    assert(original == (fast ? 2 : count));
    parser += 8;
    assert(load_fixture(&table, &parser) == 77);
    assert(observed[3] == count); // skipped at the machine-code type check
    parser -= 8;
    table += 8;
    assert(load_fixture(&table, &parser) == 77);
    table -= 8;
    status = 2;
    assert(load_fixture(&table, &parser) == 11);
    assert(original == (fast ? 4 + 2 * count : 4 * count));
    assert(observed[0] == 4 && observed[1] == 4 && observed[2] == 4 && observed[3] == 3 * count);
    w4_leave();
    printf("ARM64_STUB_OK %s sites=4 calls=4 lines=%d original=%d fast=%d success=3 failure=1\n", argv[1],
           4 * count, original, 4 * count - original);
}
