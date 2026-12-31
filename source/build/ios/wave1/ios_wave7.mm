// Included in the disposable Wave 6 translation unit, inside namespace w6.
// The login state machine, recovery and frame accounting remain single-owner.
struct Snapshot {
    Ptr base{}, table{};
    Text path;
    const char *argument{};
    struct stat info{};
    bool legacy{}, bundled{}, cached{}, save{};
    unsigned rows{};
    bool same(int fd) const {
        struct stat st{}, current{};
        auto match = [&](const struct stat &v) {
            return info.st_dev == v.st_dev && info.st_ino == v.st_ino &&
                info.st_size == v.st_size && info.st_mtimespec.tv_sec == v.st_mtimespec.tv_sec &&
                info.st_mtimespec.tv_nsec == v.st_mtimespec.tv_nsec &&
                info.st_ctimespec.tv_sec == v.st_ctimespec.tv_sec &&
                info.st_ctimespec.tv_nsec == v.st_ctimespec.tv_nsec;
        };
        return !fstat(fd, &st) && match(st) && !lstat(path.c_str(), &current) && match(current);
    }
};

static std::array<Snapshot, 8> snapshots;
static unsigned satisfied, parallelCount;
static thread_local char *strtokState;
static bool enabled(const char *name) {
    const char *v = getenv(name);
    return !v || std::strcmp(v, "0");
}

static MstReply reply(Ptr base, Ptr obj) {
    if (!obj || !enabled("EXVKR_MST_ROWS")) return {};
    Ptr v = readAt(obj);
    if (!v || readAt(v+16) != base + MST_IOS267_RESPONSE) return {};
    return {reinterpret_cast<void *>(obj), readAt(v+16)-base, MST_IOS267_RESPONSE,
            method<decltype(MstReply::start)>(obj, 32), method<decltype(MstReply::field)>(obj, 24),
            method<decltype(MstReply::finish)>(obj, 40)};
}

static Ptr addr(void *ctx, Ptr offset) {
    return reinterpret_cast<Ptr>(ctx) + offset;
}

static void makeText(void *out, const char *data, size_t n) { new(out) Text(data, n); }
static const char *sortFrame(void *ctx, void *out, void *input, size_t *n) {
    // Apple libc++: indirect non-trivial argument in x0, sret in x8.
    using Sort = Text (*)(Text *);
    auto s = new(out) Text(function<Sort>(addr(ctx, 0x9cf1ec))(static_cast<Text *>(input)));
    *n = s->size();
    return s->data();
}
static void *newManager(void *ctx) {
    @autoreleasepool {
        void *p = ::operator new(0x18, std::nothrow);
        if (!p) return nullptr;
        try { function<void (*)(void *)>(addr(ctx, 0xcc17c8))(p); }
        catch (...) { ::operator delete(p); return nullptr; }
        return p;
    }
}
static void *newPool(void *ctx, const char *name) {
    @autoreleasepool {
        void *p = ::operator new(0x30, std::nothrow);
        if (!p) return nullptr;
        try { function<void (*)(void *, const Text &)>(addr(ctx, 0xcc1618))(p, Text(name)); }
        catch (...) { ::operator delete(p); return nullptr; }
        return p;
    }
}
template<Ptr Rva> static void destroy(void *ctx, void *p) {
    @autoreleasepool {
        function<void (*)(void *)>(addr(ctx, Rva))(p);
        ::operator delete(p);
    }
}
static void drain(void *ctx, void *p) {
    @autoreleasepool { function<void (*)(void *)>(addr(ctx, 0xcc171c))(p); }
}

struct Input {
    int fd;
    char bytes[32768];
    size_t at{}, end{};
    bool eof{};
    explicit Input(const Text &path)
        : fd(open(path.c_str(), O_RDONLY | O_NOFOLLOW | O_NONBLOCK | O_CLOEXEC)) {}
    ~Input() { if (fd >= 0) close(fd); }
    bool line(Text &s) {
        s.clear();
        for (;;) {
            if (at == end) {
                ssize_t n;
                do { n = read(fd, bytes, sizeof bytes); } while (n < 0 && errno == EINTR);
                if (n < 0) return false;
                if (!n) { eof = true; return !s.empty(); }
                at = 0; end = size_t(n);
            }
            const char *first = bytes + at;
            auto lf = static_cast<const char *>(std::memchr(first, '\n', end-at));
            size_t n = lf ? size_t(lf-first) : end-at;
            if (n > MST_MAX_LINE - s.size() || std::memchr(first, 0, n)) return false;
            s.append(first, n);
            at += n + (lf != nullptr);
            if (lf) return true;
        }
    }
};

// Stream twice from one checked descriptor. The first pass is side-effect
// free. A failure after start is a real table error, never a retry.
static int load(void *, MstJob *job, const MstAsync *group) {
    auto &snap = *static_cast<Snapshot *>(job->snapshot);
    Ptr t = snap.table, base = snap.base;
    bool started = false;
    @autoreleasepool {
        try {
            auto input = std::make_unique<Input>(snap.path);
            Input &in = *input;
            if (in.fd < 0 || !snap.same(in.fd)) return MST_DEFER;
            Text line, plain;
            MstSchema schema{};
            auto scratch = std::make_unique<char[]>(MST_MAX_LINE);
            unsigned expectedRows = 0;
            struct Owned {
                Ptr base, ptr;
                ~Owned() { if (ptr) function<Action>(base + 0xd5376c)(ptr); }
            } response{base, 0};
            MstReply r{};
            const int first = snap.legacy ? 1 : 0;
            for (int pass = first; pass <= 1; ++pass) {
                uint32_t offset = 0;
                if (pass) {
                    if (!snap.same(in.fd) || mst_cancelled(group) || lseek(in.fd, 0, SEEK_SET) != 0)
                        return MST_DEFER;
                    in.at = in.end = 0;
                    in.eof = false;
                    if (!snap.legacy) {
                        if (!expectedRows) return MST_DEFER;
                        response.ptr = method<Ptr (*)(Ptr)>(t, 0xb8)(t);
                        if (!response.ptr) return MST_DEFER;
                        r = reply(base, response.ptr);
                        if (!mst_eligible(&r)) return MST_DEFER;
                    }
                    started = true;
                    writeAt<uint8_t>(t+0xc, snap.bundled);
                    if (snap.legacy) method<Action>(t, 0x60)(t);
                    else r.start(r.self);
                }
                while (!in.eof && in.line(line)) {
                    if (mst_cancelled(group)) return started ? 2 : MST_DEFER;
                    if (line.empty()) { ++offset; continue; }
                    @autoreleasepool {
                        if (snap.legacy) {
                            int rc = method<Row>(t, 0x58)(t, line, offset);
                            if (rc) return rc == MST_DEFER ? 2 : rc;
                            offset += uint32_t(line.size()) + 1;
                        } else {
                            plain.clear();
                            using DecodeLine = bool (*)(const char *, const char *, Text *);
                            if (!function<DecodeLine>(base + 0x4cd004)(line.c_str(), snap.argument, &plain)
                                || plain.empty() || plain.find('\n') != Text::npos ||
                                !mst_unpack(plain.data(), plain.size(), &schema, scratch.get()))
                                return started ? 2 : MST_DEFER;
                            if (pass && !mst_emit_row(&r, &schema, scratch.get())) return 2;
                        }
                    }
                    if (pass && (++snap.rows % 256 == 0)) mst_pool_drain();
                }
                if (!in.eof || !snap.same(in.fd)) return started ? 2 : MST_DEFER;
                if (!pass) expectedRows = schema.rows;
            }
            if (snap.legacy) method<Action>(t, 0x68)(t);
            else {
                if (snap.rows != expectedRows || schema.rows - expectedRows != expectedRows) return 2;
                r.finish(r.self);
            }
            return 0;
        } catch (...) { return started ? 2 : MST_DEFER; }
    }
}

static MstOps ops(Ptr base) {
    return {reinterpret_cast<void *>(base), makeText, sortFrame, newManager, destroy<0xcc1814>,
            newPool, drain, destroy<0xcc16c4>, load};
}

static bool joinJobs(bool cancel) {
    LifetimeGuard guard;
    if (mst_worker_cancel()) return false;
    MstAsync *w = std::exchange(workers, nullptr);
    if (!w) return true;
    const auto epoch = generation.load(), lifetime = managerLifetime.load();
    const Ptr scene = session.scene;
    const bool active = session.active;
    {
        struct JoinScope {
            JoinScope() { joining = true; held->unlock(); }
            ~JoinScope() {
                held->lock();
                joining = false;
                joined.notify_all();
            }
        } scope;
        mst_async_join(w, cancel);
    }
    return generation.load() == epoch && managerLifetime.load() == lifetime &&
           active == session.active && scene == session.scene;
}

static void launch(Session &s) {
    s.launchGen = generation.load();
    s.launchLifetime = managerLifetime.load();
    const Ptr base = s.base;
    satisfied = parallelCount = 0;
    auto &tree = s.tree;
    if (tree.count > jobs.size() || workers || joining) { s.invalidate(10); return; }
    auto &entries = tree.entries;
    for (size_t i = 0; i < tree.count; ++i) {
        auto &e = entries[i];
        const char *name = method<Getter>(e.table, 0x30)(e.table);
        jobs[i] = {mst_policy(name), e.table, nullptr, MST_DEFER};
    }
    mst_order(jobs.data(), tree.count);
    // Reorder the private snapshot only. The RB-tree and links stay untouched.
    for (size_t i = 0; i < tree.count; ++i) {
        size_t k = i;
        while (k < tree.count && entries[k].table != jobs[i].owner) ++k;
        if (k == tree.count) { s.invalidate(10); return; }
        std::swap(entries[i], entries[k]);
    }
    const int threads = mst_threads();
    if (!threads || !s.bird || !s.sprite ||
        !function<Ptr (*)()>(base + 0xd5f72c)() || !function<Ptr (*)()>(base + 0xd4f628)() ||
        !readAt(base + 0x1596d60)) return;
    for (size_t i = 0; i < tree.count && i < snapshots.size() && jobs[i].rule.tier < 2; ++i) {
        const auto &e = entries[i];
        const Ptr t = e.table;
        auto &p = snapshots[i];
        p = {};
        p.base = base; p.table = t;
        if (readAt(e.vt + 0x28) != base + 0x75a440 || readAt(e.vt + 0x88) != base + 0x1dc80)
            continue;
        Text name(jobs[i].rule.name);
        p.legacy = jobs[i].rule.kind == MST_LEGACY;
        if (p.legacy) {
            if (e.vt != base + missionVT || e.loader != base + legacyLoad || e.legacyKind(base) != 2)
                continue;
            p.path = function<Resolve>(base + 0xa410)(name, &p.bundled);
        } else {
            if (e.loader != base + commonLoad || !enabled("EXVKR_MST_ROWS")) continue;
            (void)method<Getter>(t, 0x38)(t);
            p.argument = method<Getter>(t, 0x40)(t);
            Text file = function<Transform>(base + 0xa0ec)(name);
            p.path = function<Resolve>(base + 0xa47c)(file, &p.bundled);
        }
        if (p.path.empty() || p.path.front() != '/' || p.path.find('\0') != Text::npos ||
            lstat(p.path.c_str(), &p.info) || !S_ISREG(p.info.st_mode) ||
            p.info.st_size <= 0 || p.info.st_size > MST_MAX_BYTES) continue;
        if (p.legacy) {
            writeAt<uint8_t>(t+0xd, 0);
            writeAt<uint8_t>(t+0xc, p.bundled);
            *reinterpret_cast<Text *>(t+0x10) = p.path;
            p.save = method<Status>(t, 0x70)(t) && !p.bundled;
            if (p.save) {
                ++s.index.attempts;
                IndexScope checking(s.index.checking);
                p.cached = function<Status>(base + 0x75a6f4)(t) & 1;
                if (p.cached) { jobs[i].result = 0; continue; }
            }
        }
        jobs[i].snapshot = &p;
    }
    if (s.aborted() || !tree.valid(base, tree.manager)) { s.invalidate(10); return; }
    auto api = ops(base);
    // A null group leaves deferred jobs for the serial main-thread loader.
    workers = mst_async_start(&api, jobs.data(), tree.count, threads);
    w1_emit("w7_workers", workers ? threads : 0, tree.count, 0);
}

static bool take(Session &s) {
    if (s.cursor >= s.tree.count || s.cursor >= jobs.size()) return false;
    auto &job = jobs[s.cursor];
    if ((job.rule.requires_mask & satisfied) != job.rule.requires_mask) {
        // A failed producer cannot be consumed even on the error path.
        s.finish(2);
        return true;
    }
    if (s.cursor >= snapshots.size() || job.result == MST_DEFER) return false;
    if (!(job.snapshot != nullptr || snapshots[s.cursor].cached)) return false;
    auto &p = snapshots[s.cursor];
    if (p.legacy) {
        ++s.legacyTables;
        s.legacyRows += p.rows;
        if (!job.result && !p.cached && p.save) {
            IndexScope saving(s.index.saving);
            function<Action>(s.base + 0x75aa20)(p.table);
        }
    } else {
        ++s.commonTables;
        s.commonRows += p.rows;
    }
    ++parallelCount;
    s.legacyPath = true; // worker failures require the original main-thread invalidation
    s.finish(job.result);
    return true;
}

extern "C" int w7_dispatch(int id, uint64_t *x, uintptr_t sp, uintptr_t base) {
    if (id == 0x4300) {
        if (!onMain()) return 0;
        LifetimeGuard guard;
        auto &s = session;
        if (!s.active || x[19] != s.scene) return 0;
        if (s.busy || !s.validScene(s.scene)) { s.invalidate(5); return 0; }
        if (!mst_async_done(workers)) return 2;
        if (!joinJobs(false) || generation.load() != s.launchGen ||
            managerLifetime.load() != s.launchLifetime || !s.active || s.cancel ||
            s.base != base || s.scene != x[19] ||
            !s.validScene(x[19]) || !s.tree.valid(base, s.tree.manager)) {
            s.invalidate(7);
            return 0;
        }
        const Ptr scene = s.scene; // close(CANCELLED) clears s.scene before returning zero.
        const uint64_t origX0 = x[0];
        const uint32_t origWait = readAt<uint32_t>(scene + 0x4e0);
        writeAt<uint32_t>(scene + 0x4e0, 0);
        x[0] = s.tree.manager;
        int result = step(x, base);
        if (result == 2) writeAt<uint32_t>(s.scene + 0x4e0, 1);
        // A zero from direct W6_STEP can ask its own stub to retry. Here
        // the scene may already have left. Never call a saved manager.
        if (!result) {
            x[0] = origX0;
            writeAt<uint32_t>(scene + 0x4e0, origWait);
            return 0;
        }
        return result;
    }
    if (id == 0x4301) {
        w4_dispatch(W4_PARSE, x, sp, base);
        MstReply r = reply(base, x[0]);
        if (!mst_eligible(&r) || !x[1]) return 0;
        auto &text = *reinterpret_cast<const Text *>(x[1]);
        struct FrameScope {
            FrameScope() { mst_frames_begin(); }
            ~FrameScope() { mst_frames_end(); }
        } scope;
        int rc = mst_read_rows(&r, text.data(), text.size());
        if (rc == MST_DEFER) return 0;
        x[0] = unsigned(rc);
        return 1;
    }
    if (id == 0x4302 && x[0] && x[8] && enabled("EXVKR_MST_FRAMES")) {
        auto *input = reinterpret_cast<Text *>(x[0]);
        auto api = ops(base);
        try {
            return mst_frames_sort(&api, reinterpret_cast<void *>(x[8]), input,
                                   input->data(), input->size());
        } catch (...) {
            mst_frames_unpin();
            return 0;
        }
    }
    if (id >= 0x4303 && id <= 0x4307) {
        using Tokenize = char *(*)(char *, const char *, char **);
        x[0] = reinterpret_cast<Ptr>(function<Tokenize>(base + 0xf4752c)(
            reinterpret_cast<char *>(x[0]), reinterpret_cast<const char *>(x[1]), &strtokState));
        return 1;
    }
    return 0;
}
