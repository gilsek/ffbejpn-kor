#pragma once
#include <algorithm>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdint>
#include <cstring>
#include <istream>
#include <mutex>
#include <string>
#include <utility>
#include <vector>

namespace w5 {
constexpr size_t MiB = 1024 * 1024;
constexpr size_t workers = 2;
constexpr size_t scratch = 2 * MiB;  // per worker, including bounded line/IO buffers
constexpr size_t capacity = 64 * MiB - workers * scratch;
constexpr size_t maxRow = 64 * 1024;

struct Signature {
    uint64_t device, inode, bytes;
    int64_t modified, changed;
    bool operator==(const Signature &b) const {
        return device == b.device && inode == b.inode && bytes == b.bytes &&
               modified == b.modified && changed == b.changed;
    }
};

struct Job {
    uintptr_t table;             // opaque identity, never dereferenced on a worker
    uint32_t version;
    std::string path;
    Signature file;
    const char *argument;        // immutable original getter result, never serialized
    bool prioritize;
    size_t charge() const { return static_cast<size_t>(file.bytes) + 4096; }
};

// Per-launch, single-use window. Workers can wait for budget. The consumer only
// tries the lock once and retires missed/in-flight entries by advancing through.
// File I/O, decoder calls and allocations are never performed under this lock.
class Queue {
    enum Phase { pending, running, ready, spent };
    struct Slot {
        Job job;
        Phase phase = pending;
        std::string text;
        explicit Slot(Job item) : job(std::move(item)) {}
    };
    std::vector<Slot> slots;
    mutable std::mutex mutex;
    std::condition_variable changed;
    std::atomic<bool> stopped{false}, started{false};
    std::atomic<size_t> through{0};
    size_t held = 0, high = 0;
    size_t retired = 0;

    void advance(size_t limit) {
        size_t old = through.load();
        while (old < limit && !through.compare_exchange_weak(old, limit)) {}
    }
    void release(Slot &s) {
        if (s.phase == ready || s.phase == running) held -= s.job.charge();
        std::string().swap(s.text);
        s.phase = spent;
    }
    void retire() {
        size_t limit = std::min(through.load(), slots.size());
        while (retired < limit) {
            Slot &s = slots[retired++];
            if (s.phase != running) release(s);
        }
    }
    size_t acquire() {
        std::unique_lock<std::mutex> lock(mutex);
        while (!stopped.load()) {
            retire();
            bool more = false;
            size_t choice = slots.size();
            for (size_t i = retired; i < slots.size(); ++i) {
                Slot &s = slots[i];
                if (s.phase != pending) continue;
                more = true;
                if (s.job.charge() <= capacity - held) {
                    if (choice == slots.size() || s.job.prioritize) choice = i;
                    if (s.job.prioritize) break;
                }
            }
            if (!more) break;
            if (choice != slots.size()) {
                Slot &s = slots[choice];
                s.phase = running;
                held += s.job.charge();
                high = std::max(high, held);
                return choice;
            }
            // An unlocked, nonblocking consumer notification may race us.
            changed.wait_for(lock, std::chrono::milliseconds(25));
        }
        retire();
        return slots.size();
    }

public:
    explicit Queue(std::vector<Job> jobs) {
        slots.reserve(jobs.size());
        for (auto &item : jobs) {
            if (item.file.bytes && item.file.bytes <= capacity - 4096)
                slots.emplace_back(std::move(item));
        }
    }
    size_t size() const { return slots.size(); }
    size_t peak() const { std::lock_guard<std::mutex> lock(mutex); return high; }
    size_t reserved() const { std::lock_guard<std::mutex> lock(mutex); return held; }
    bool cancelled() const { return stopped.load(); }
    const Job *find(uintptr_t table) const {
        for (const auto &s : slots) if (s.job.table == table) return &s.job;
        return nullptr;
    }
    void cancel() {
        stopped.store(true);
        advance(slots.size());
        // A version or signature mismatch on the consumer must never wait
        // for a worker. A running worker will also retire before leaving.
        std::unique_lock<std::mutex> lock(mutex, std::try_to_lock);
        if (lock.owns_lock()) retire();
        changed.notify_all();
    }

    template<class Decode>
    void work(Decode decode) {
        started.store(true);
        for (;;) {
            const size_t index = acquire();
            if (index == slots.size()) return;
            Slot &s = slots[index];
            const auto abandon = [&] { return stopped.load() || index < through.load(); };
            std::string value;
            bool ok = false;
            try {
                ok = !abandon() && decode(s.job, value, abandon) && !value.empty() &&
                     value.capacity() < s.job.charge() && value.size() <= s.job.file.bytes;
            } catch (...) {
                // Never send a partial string to the loader.
            }
            {
                std::lock_guard<std::mutex> lock(mutex);
                if (ok && !abandon()) {
                    s.text.swap(value);
                    s.phase = ready;
                } else {
                    std::string().swap(value);
                    release(s);
                }
            }
            changed.notify_all();
        }
    }

    // Single consumer follows the manager's in-order traversal.
    bool consume(uintptr_t table, uint32_t version, const char *path, const char *argument,
                 Signature file, std::string &out) {
        if (stopped.load() || !out.empty()) return false;
        size_t index = through.load();
        while (index < slots.size() && slots[index].job.table != table) ++index;
        if (index == slots.size()) return false;
        const Job &job = slots[index].job;
        if (version != job.version || argument != job.argument || !path || job.path != path ||
            !(file == job.file)) {
            cancel();
            return false;
        }
        bool hit = false;
        {
            std::unique_lock<std::mutex> lock(mutex, std::try_to_lock);
            advance(index + 1);
            if (lock.owns_lock()) {
                Slot &s = slots[index];
                if (!stopped.load() && started.load() && s.phase == ready) {
                    out.swap(s.text);
                    hit = true;
                }
                retire();
            }
        }
        changed.notify_all();
        return hit;
    }
};

// Same LF and empty-line rules as 267's file loader. The decoder is the game's
// original single-line helper. No external buffers, Cocos objects or paths escape.
class Lines {
    std::string pending, decoded;
    size_t limit;

    template<class Decode>
    bool line(std::string &out, Decode decode) {
        if (pending.empty()) return true;
        decoded.clear();
        if (!decode(pending.c_str(), decoded)) return false;
        const size_t separator = !out.empty();
        if (decoded.size() + separator > limit - out.size()) return false;
        if (separator) out.push_back('\n');
        out.append(decoded);
        pending.clear();
        return true;
    }

public:
    explicit Lines(size_t bound) : limit(bound) {}
    template<class Decode>
    bool feed(std::string &out, const char *bytes, size_t length, Decode decode) {
        while (length) {
            auto lf = static_cast<const char *>(std::memchr(bytes, '\n', length));
            size_t n = lf ? static_cast<size_t>(lf - bytes) : length;
            if (n > maxRow - pending.size() || std::memchr(bytes, 0, n)) return false;
            pending.append(bytes, n);
            if (!lf) break;
            if (!line(out, decode)) return false;
            bytes += n + 1;
            length -= n + 1;
        }
        return true;
    }
    template<class Decode>
    bool finish(std::string &out, Decode decode) { return line(out, decode); }
};

// A private, moved-in stringbuf is read once. Terminate only an already
// consumed LF. The caller still owns the string and its normal destruction.
// Keep the original getline for empty/unterminated lines, EOF and sentry cases.
struct Window : std::streambuf {
    static char *slice(std::istream &in, size_t &length) {
        if (!in.good() || in.tie() || in.exceptions() != std::ios::goodbit || !in.rdbuf()) return nullptr;
        auto &b = *in.rdbuf();
        char *p = (b.*&Window::gptr)(), *end = (b.*&Window::egptr)();
        if (!p || !end || end <= p) return nullptr;
        auto *lf = static_cast<char *>(std::memchr(p, '\n', std::min<size_t>(end - p, MiB)));
        if (!lf || lf == p) return nullptr;
        length = static_cast<size_t>(lf - p) + 1;
        (b.*&Window::gbump)(static_cast<int>(length));
        *lf = '\0';
        return p;
    }
};
} // namespace w5
