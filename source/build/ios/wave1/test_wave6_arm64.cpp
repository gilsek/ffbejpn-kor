// The generated assembly executes only new stubs and 267's context saver.
// All targets are numbered, synthetic host continuations.
#include "ios_wave6.h"
#include <array>
#include <cassert>
#include <cstdio>
#include <cstring>

extern "C" void run_w6(uintptr_t pc, uint64_t *x);
extern "C" void fake_w6_virtual();
extern "C" unsigned char w6_base[];
#include "cases.inc"

static int current, decision;
static unsigned seen[W6_LIMIT - W6_FIRST];
static uint64_t outcome, savedObject, savedScene;
extern "C" int dispatch_w6(int id, uint64_t *x) {
    assert(id >= W6_FIRST && id < W6_LIMIT);
    assert(id == current || (current == W6_DELETE && id == W6_DELETED));
    ++seen[id - W6_FIRST];
    assert(!(x[32] & 15) && x[19] == savedScene);
    assert(x[16] == 0x167a && x[17] == 0x177b && x[1] == 0x1234);
    assert(x[31] == 0xa0000000 && x[36] == 0x5a5a && x[37] == 0x5a5a);
    if (id == W6_STEP) {
        assert(x[0] == savedObject);
        if (decision == 1) x[0] = outcome;
    }
    if ((id == W6_POST_A || id == W6_POST_B) && decision) x[0] = 0;
    return decision;
}
int main() {
    static_assert(sizeof(sites)/sizeof(*sites) == W6_LIMIT - W6_FIRST);
    alignas(16) std::array<unsigned char, 0x600> scene{};
    alignas(16) std::array<uint64_t, 4> object{};
    savedScene = reinterpret_cast<uintptr_t>(scene.data());
    savedObject = reinterpret_cast<uintptr_t>(object.data());
    unsigned tests = 0;
    for (auto &s : sites) {
        current = s.id;
        for (int i = 0; i < s.paths; ++i) {
            decision = i == 3 ? 1 : i;
            outcome = i == 3 ? 1 : 0;
            std::array<uint64_t, 40> x{};
            x[0] = savedObject;
            x[1] = 0x1234;
            x[8] = reinterpret_cast<uintptr_t>(fake_w6_virtual);
            x[19] = savedScene;
            x[20] = savedObject;
            uint32_t state = 9, left = 0;
            std::memcpy(scene.data()+0x4dc, &state, 4);
            std::memcpy(scene.data()+0x4e0, &left, 4);
            run_w6(s.pc, x.data());
            std::memcpy(&state, scene.data()+0x4dc, 4);
            std::memcpy(&left, scene.data()+0x4e0, 4);
            assert(state == 9 && left == (current == W6_STEP && decision == 2 ? 1u : 0u));
            assert(x[16] == 0x167a && x[17] == 0x177b && x[19] == savedScene);
            assert(x[1] == (s.id == W6_VERSION ? x[32] + 0x28 : 0x1234));
            assert(x[31] == 0xa0000000 && x[32] == x[33]);
            assert(x[36] == 0x5a5a && x[37] == 0x5a5a);
            if (current == W6_STEP) {
                assert(x[15] == (decision == 2 ? 3 : decision == 1 ? 2 : 1));
                assert(x[0] == (decision == 1 ? outcome : savedObject));
            } else if (s.paths == 2) {
                assert(x[15] == (decision ? 3 : 1));
                assert(x[0] == (decision && (s.id == W6_POST_A || s.id == W6_POST_B) ? 0 : savedObject));
            } else if (current == W6_SHOW || current == W6_DISMISS) assert(x[15] == 4);
            if (s.link) assert(x[30] == reinterpret_cast<uintptr_t>(w6_base) + s.pc + 4);
            ++tests;
        }
    }
    for (unsigned count : seen) assert(count);
    std::printf("ARM64_W6_OK sites=%u paths=%u state9=ok continuations=ok sp=ok lr=ok nzcv=ok simd=ok\n",
                W6_LIMIT - W6_FIRST, tests);
}
