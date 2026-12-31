#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <thread>

extern "C" void run_w6(uintptr_t, uint64_t *);
extern "C" unsigned char w6_base[];
static const struct { unsigned pc, id, link; } sites[] = {
#include "sites.inc"
};
static unsigned decision, current, called;
extern "C" int dispatch_w6(int id, uint64_t *x) {
    assert(unsigned(id)==current && x[16]==0x167a && x[17]==0x177b);
    assert(!(x[32]&15) && x[31]==0xa0000000 && x[36]==0x5a5a && x[8]==0x5abc);
    ++called;
    if (decision) x[0]=0x1234;
    return decision;
}
int main() {
    alignas(16) unsigned char scene[0x600]{};
    unsigned tests=0;
    for (auto site:sites) {
        if (site.pc==0xd536b0) continue;
        current=site.id;
        for (decision=0;decision<(site.pc==0x888cdc ? 3u : 2u);++decision) {
            std::array<uint64_t,40> x{};
            x[0]=0xabc; x[1]=0xdef; x[8]=0x5abc; x[19]=reinterpret_cast<uintptr_t>(scene);
            run_w6(site.pc,x.data());
            assert(x[0]==(decision ? 0x1234 : 0xabc) && x[1]==0xdef);
            assert(x[19]==reinterpret_cast<uintptr_t>(scene));
            assert(x[32]==x[33] && x[31]==0xa0000000 && x[36]==0x5a5a && x[37]==0x5a5a);
            if (site.link) assert(x[30]==reinterpret_cast<uintptr_t>(w6_base)+site.pc+4);
            if (site.pc==0x888cdc) assert(x[15]==decision+1 && x[16]==0x167a);
            else assert(x[15]==(!decision || site.pc==0x889e3c));
            ++tests;
        }
    }
    assert(called==tests);
    alignas(16) std::array<uint32_t,1024> ids{};
    std::array<std::thread,4> threads;
    std::array<std::array<unsigned,5000>,4> seen{};
    for (unsigned i=0;i<4;++i) threads[i]=std::thread([&,i] {
        for (auto &n:seen[i]) {
            std::array<uint64_t,40> x{};
            x[9]=reinterpret_cast<uintptr_t>(ids.data());
            x[8]=33;
            run_w6(0xd536b0,x.data());
            n=unsigned(x[10]);
            assert(x[16]==0x167a && x[17]==0x177b && x[8]==33);
            assert(x[31]==0xa0000000 && x[32]==x[33]);
        }
    });
    for (auto &t:threads) t.join();
    assert(ids[0xd84/4]==20000);
    std::array<bool,20001> used{};
    for (auto &list:seen) for (auto n:list) { assert(n>0 && n<=20000 && !used[n]); used[n]=true; }
    std::printf("ARM64_W7_OK paths=%u atomic_ids=20000 sp=ok lr=ok nzcv=ok simd=ok\n",tests);
}
