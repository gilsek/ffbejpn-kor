// No assets or device access. Use the production queue, reader and slice code.
#include "ios_wave5_queue.hpp"
#include <cassert>
#include <cstdio>
#include <sstream>
#include <thread>

using namespace w5;
static const char arg[] = "fixture";

static Job job(uintptr_t number, size_t bytes = 4096, bool first = false) {
    return {number, 7, "/fixture/" + std::to_string(number), {7, number, bytes, 4, 5}, arg, first};
}

static bool take(Queue &q, Job j, std::string &out) {
    return q.consume(j.table, j.version, j.path.c_str(), j.argument, j.file, out);
}

static void fallbacks() {
    for (int trial = 0; trial <= 10; ++trial) {
        Job j = job(1);
        Queue q({j});
        std::string out;
        const char *heap = nullptr;
        q.work([&](const Job &, std::string &s, auto) {
            s.assign(1024, 'a');
            heap = s.data();
            if (trial == 8) throw 1;
            if (trial == 9) s.resize(9000);
            return trial != 10;
        });
        switch (trial) {
            case 1: j.version++; break;
            case 2: j.path += "changed"; break;
            case 3: j.argument = nullptr; break;
            case 4: j.file.inode++; break;
            case 5: j.file.changed++; break;
            case 6: j.file.modified++; break;
            case 7: q.cancel(); break;
        }
        bool ok = take(q, j, out);
        assert(ok == (trial == 0));
        if (ok) assert(heap == out.data() && out == std::string(1024, 'a'));
        else assert(out.empty());
        assert(!take(q, j, out));
        assert(q.reserved() == 0 && q.peak() <= capacity);
    }
    Queue too_big({job(1, capacity), job(2, SIZE_MAX), job(3, 0)});
    assert(too_big.size() == 0);
    Queue cold({job(1), job(2)});
    std::string out;
    assert(!take(cold, job(1), out));
    cold.work([](const Job &j, std::string &s, auto) { assert(j.table == 2); s = "ok"; return true; });
    assert(take(cold, job(2), out) && out == "ok");
}

static void blocked() {
    Queue q({job(1), job(2)});
    std::atomic<int> in{0};
    std::atomic<bool> allow{false};
    auto worker = [&] {
        q.work([&](const Job &, std::string &text, auto abort) {
            ++in;
            while (!allow.load()) std::this_thread::yield();
            assert(abort());
            text = "stale";
            return true;
        });
    };
    std::thread a(worker), b(worker);
    while (in.load() != 2) std::this_thread::yield();
    std::string out;
    // Would deadlock if the consumer waited on the workers.
    assert(!take(q, job(1), out));
    q.cancel();
    assert(!take(q, job(2), out));
    allow = true;
    a.join(); b.join();
    assert(q.reserved() == 0 && out.empty());
}

static void budget() {
    std::vector<Job> all;
    for (unsigned i = 1; i <= 12; ++i) all.push_back(job(i, (i == 4 ? 44 : 8) * MiB, i == 4));
    Queue q(all);
    std::atomic<unsigned> finished{0};
    auto worker = [&] {
        q.work([&](const Job &item, std::string &text, auto) {
            text.assign(4096, static_cast<char>(item.table));
            ++finished;
            return true;
        });
    };
    std::thread a(worker), b(worker);
    while (finished.load() < 2) std::this_thread::yield();
    assert(q.reserved() == 52 * MiB + 8192);
    for (auto &item : all) {
        std::string out;
        if (take(q, item, out)) assert(out == std::string(4096, static_cast<char>(item.table)));
        assert(q.peak() <= capacity);
    }
    a.join(); b.join();
    q.cancel();
    assert(q.reserved() == 0 && q.peak() >= 52 * MiB);
}

static void stress(int trials) {
    for (int n = 0; n < trials; ++n) {
        std::vector<Job> all;
        for (unsigned i = 1; i <= 123; ++i) all.push_back(job(i, 512 * 1024, i == 40));
        Queue q(all);
        std::atomic<unsigned> started{0};
        auto worker = [&] {
            ++started;
            q.work([](const Job &j, std::string &out, auto cancel) {
                if (!(j.table % 7)) std::this_thread::yield();
                out = std::string(256, static_cast<char>(j.table));
                return !cancel();
            });
        };
        std::thread a(worker), b(worker);
        while (started.load() != 2) std::this_thread::yield();
        std::thread c([&] {
            if (n % 3 == 0) { std::this_thread::yield(); q.cancel(); }
        });
        for (const auto &item : all) {
            std::string out;
            if (take(q, item, out)) assert(out == std::string(256, static_cast<char>(item.table)));
            else assert(out.empty());
        }
        c.join(); a.join(); b.join();
        q.cancel();
        assert(q.reserved() == 0 && q.peak() <= capacity);
    }
}

static void reader() {
    auto decode = [](const char *v, std::string &out) { out = v; return out != "!"; };
    const std::string input = "\nabc\n\n한글\r\nlast", want = "abc\n한글\r\nlast";
    for (size_t chunk = 1; chunk <= input.size(); ++chunk) {
        Lines reader(input.size());
        std::string out;
        for (size_t offset = 0; offset < input.size(); offset += chunk)
            assert(reader.feed(out, input.data() + offset, std::min(input.size() - offset, chunk), decode));
        assert(reader.finish(out, decode) && out == want);
    }
    std::string out;
    assert(!Lines(10).feed(out, "a\0b", 3, decode));
    assert(!Lines(10).feed(out, "!\n", 2, decode));
    assert(!Lines(2).feed(out, "abc\n", 4, decode));
    const std::string large(maxRow + 1, 'x');
    assert(!Lines(large.size()).feed(out, large.data(), large.size(), decode));
}

static void slices() {
    const std::string text = "\nalpha\n\n한글\r\n" + std::string("a\0b\n", 4) +
                             std::string(MiB + 1, 'q') + "\nunterminated";
    std::istringstream test(text), ref(text);
    size_t n = 0, hits = 0;
    for (;;) {
        std::string expected, actual;
        bool ok = !!std::getline(ref, expected);
        char *p = Window::slice(test, n);
        if (p) {
            ++hits;
            actual.assign(p, n - 1);
            assert(p[n - 1] == 0 && !std::strcmp(expected.c_str(), p));
        } else {
            assert(!!std::getline(test, actual) == ok);
        }
        assert(actual == expected && test.rdstate() == ref.rdstate());
        assert(test.rdbuf()->in_avail() == ref.rdbuf()->in_avail());
        if (!ok) break;
    }
    assert(hits == 3);
    std::istringstream guard("data\n");
    std::ostringstream other;
    guard.tie(&other);
    assert(!Window::slice(guard, n));
    guard.tie(nullptr);
    guard.exceptions(std::ios::badbit);
    assert(!Window::slice(guard, n));
    guard.exceptions(std::ios::goodbit);
    guard.setstate(std::ios::failbit);
    assert(!Window::slice(guard, n) && guard.rdbuf()->in_avail() == 5);
}

int main(int argc, char **argv) {
    const int trials = argc == 2 ? std::stoi(argv[1]) : 150;
    fallbacks();
    blocked();
    budget();
    reader();
    slices();
    stress(trials);
    std::printf("QUEUE_OK threads=2 stress=%d items=123 capacity=%zu scratch=%zu\n",
                trials, capacity, scratch * workers);
}
