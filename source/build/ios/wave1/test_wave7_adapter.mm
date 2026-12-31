// The Wave 6 host memory map is copied beside the actual staged code.
#include "mst.h"
static bool throwAfterJoin;
static void checkedJoin(MstAsync *group, bool cancel) {
    mst_async_join(group, cancel);
    if (throwAfterJoin) throw 17;
}
#define mst_async_join checkedJoin
#define main unused_wave6_main
#include "test_wave6_native.cpp"
#undef main
#undef mst_async_join
#include <thread>
#include <atomic>

static std::atomic<unsigned> live, completed, w7Reads, fields, destructors;
static unsigned getters;
static Ptr listGetter() { ++getters; return base + 0x1575400; }
static void construct(void *) { ++live; }
static void dispose(void *) { --live; }
static void constructPool(void *, const Text &name) {
    assert(mst_pool_manager() && name == "MST worker");
    ++live;
}
static void disposePool(void *) { assert(mst_pool_manager()); --live; }
static void clearPool(void *) { assert(mst_pool_manager()); }
static int waitForCancel(void *, MstJob *, const MstAsync *async) {
    assert(mst_pool_manager());
    ++w7Reads;
    while (!mst_cancelled(async)) std::this_thread::yield();
    // This acquisition deadlocks if *any* recursive owner still holds
    // lifetimeLock while waiting for us to finish.
    LifetimeGuard callback;
    assert(joining && !workers && mst_on_worker());
    ++completed;
    return 0;
}

static void checkLifecycle() {
    const char *events[] = {"error","hide","destroy","exit","rebuild","free","setter","generation"};
    auto api = ops(base);
    api.load = waitForCancel;
    for (unsigned i = 0; i < 240; ++i) {
        mode = events[i%8];
        session.active = true; session.busy = session.cancel = false;
        session.scene = owner; session.base = base;
        session.bird = player; session.sprite = animation;
        sceneWord(0x4e0,1);
        writeAt<uint32_t>(tables[2]+8,102);
        w7Reads = completed = 0;
        for (int j=0;j<4;++j)
            jobs[j] = {mst_policy("F_UNIT_MST"), tables[j], &session, -1};
        workers = mst_async_start(&api,jobs.data(),4,4);
        assert(workers);
        while (w7Reads != 4) std::this_thread::yield();
        registers[19] = owner;
        assert(w7_dispatch(0x4300, registers, 0, base) == 2);
        assert(dispatch(W6_GUARD_BEFORE) && dispatch(W6_GUARD_AFTER));
        registers[19] = owner+8;
        assert(!dispatch(W6_GUARD_BEFORE) && !dispatch(W6_GUARD_AFTER));
        assert(step(registers,base)==2);
        if (i%3 == 0) {
            LifetimeGuard outer;
            LifetimeGuard nested;
            interfere();
        } else interfere();
        assert(!workers && completed == 4 && live == 0);
        if (session.active) session.leave(5);
    }
}
static bool decodeLine(const char *s, const char *, Text *out) { *out = s; return true; }
static void rowStart(void *) { ++w7Reads; }
static void rowEnd(void *) { ++completed; }
static uint8_t rowField(void *, int row, int col, const char *k, const char *v, bool last) {
    assert(!row && !col && last && !strcmp(k,"12345678"));
    ++fields;
    return strcmp(v,"fail") != 0;
}
static Ptr responseNew(Ptr p) { return mode == "null_factory" ? 0 : p + 0x2000; }
static void releaseNew(Ptr) { ++destructors; }
static void legacyStart(Ptr) { ++w7Reads; }
static void legacyFinish(Ptr) { ++completed; }
static int legacyField(Ptr, Text &text, uint32_t at) {
    assert(text == "row" && at == fields*4);
    ++fields;
    return mode == "legacy_defer" ? MST_DEFER : 0;
}
static void checkStream() {
    auto api = ops(base);
    auto &p = snapshots[0];
    p.base = base; p.table = tables[0]; p.path = path; p.argument = "";
    setMethod(base + vt[0], 0xb8, responseNew);
    Ptr v = base + 0x138ee18;
    writeAt(tables[0]+0x2000, v);
    writeAt(v+16, base+MST_IOS267_RESPONSE);
    setMethod(v,24,rowField); setMethod(v,32,rowStart); setMethod(v,40,rowEnd);
    bindFunction(0x4cd004, decodeLine); bindFunction(0xd5376c, releaseNew);
    setMethod(base+vt[0],0x60,legacyStart); setMethod(base+vt[0],0x68,legacyFinish);
    setMethod(base+vt[0],0x58,legacyField);
    for (int i=0;i<6;++i) {
        mode = i == 4 ? "legacy_defer" : i == 5 ? "null_factory" : "";
        p.legacy = i == 3 || i == 4;
        std::ofstream f(path);
        for (int k=0;k<512;++k) f << (p.legacy ? "row\n" : "{\"12345678\":\"ok\"}\n");
        if (i==1) f << "bad\n";
        if (i==2) f << "{\"12345678\":\"fail\"}";
        f.close();
        assert(!lstat(path.c_str(), &p.info));
        p.rows = 0;
        jobs[0] = {mst_policy(p.legacy ? "F_MISSION_MST" : "F_UNIT_MST"), tables[0], &p, -1};
        w7Reads = completed = fields = destructors = 0;
        auto *a = mst_async_start(&api, jobs.data(), 1, 1);
        assert(a);
        mst_async_join(a,false);
        assert(!live);
        if (i==1 || i==5) assert(jobs[0].result == MST_DEFER && !w7Reads && !fields && !completed && !destructors);
        else if (i==2) assert(jobs[0].result == 2 && w7Reads == 1 && fields == 513 && !completed && destructors==1);
        else if (i==4) assert(jobs[0].result == 2 && w7Reads==1 && fields==1 && !completed);
        else assert(!jobs[0].result && w7Reads==1 && fields==512 && completed==1 && destructors==!p.legacy);
    }
}

static int selfCancel(void *, MstJob *, const MstAsync *a) {
    if (mode == "worker_rebuild") w6_manager_event(W5_REBUILD, registers);
    else w6_invalidate();
    assert(mst_cancelled(a));
    return 2;
}
static Text sortExit(Text *) {
    session.leave(4);
    if (mode == "throw_sort") throw 1;
    return "sorted";
}
static void sortTeardown() {
    bindFunction(0x9cf1ec,sortExit);
    Text key = "test";
    alignas(Text) unsigned char output[sizeof(Text)];
    uint64_t x[9]{reinterpret_cast<Ptr>(&key)};
    x[8] = reinterpret_cast<Ptr>(output);
    for (int i=0;i<2;++i) {
        mode = i ? "throw_sort" : "exit_sort";
        session.active = session.busy = true;
        session.cancel = false;
        session.beginFrames();
        assert(w7_dispatch(0x4302,x,0,base) == (i ? 0 : 1));
        if (!i) {
            auto out = reinterpret_cast<Text *>(output);
            assert(*out == "sorted");
            out->~Text();
        }
        assert(!session.scopedFrames && !w7_dispatch(0x4302,x,0,base));
        session.busy = false;
        session.close(Phase::CANCELLED);
        session.stopped = 0;
    }
}
static void boundaries() {
    sortTeardown();
    session.tree.count = snapshots.size()+1;
    session.cursor = snapshots.size();
    jobs[session.cursor].result = 0;
    assert(!take(session));
    session.cursor = 0;
    jobs[0] = {mst_policy("F_UNIT_MST"),tables[0],nullptr,0};
    assert(!take(session));
    session.tree.count = 0;
    jobs[0].snapshot = &snapshots[0];
    assert(!take(session) && !session.cursor);
    session.active = session.busy = true;
    session.tree.epoch = generation.load();
    session.tree.count = jobs.size()+1;
    session.phase = Phase::INIT;
    session.advance();
    assert(session.cancel && session.stopped == 10 && session.phase == Phase::INIT);
    session.busy = false;
    session.close(Phase::CANCELLED);
    for (unsigned i=0; i<4; ++i) {
        session.active = true; session.cancel = false;
        session.beginFrames(); session.beginFrames();
        if (i == 0) session.leave(4);
        if (i == 1) session.invalidate(5);
        if (i == 2) session.close(Phase::FAILED);
        if (i == 3) session.resetTable();
        assert(!session.scopedFrames);
        mst_frames_begin();
        auto api = ops(base);
        api.make_string = [](void *,const char *,size_t) {};
        api.sort = [](void *,void *,void *,size_t *n) -> const char * { *n=1; return "k"; };
        char key = 'k';
        assert(mst_frames_sort(&api,&key,&key,&key,1));
        mst_frames_end();
    }
    for (bool *flag : {&session.index.checking,&session.index.saving}) {
        try { IndexScope scope(*flag); assert(*flag); throw 1; }
        catch (...) { assert(!*flag); }
    }
    auto prepare = [] {
        session.scene = owner;
        session.bird = player; session.sprite = animation;
        session.phase = Phase::NEXT_TABLE;
        session.active = true; session.cancel = false; session.stopped = 0;
        assert(session.tree.capture(base,manager));
        session.launchGen = generation.load();
        session.launchLifetime = managerLifetime.load();
        registers[19] = owner;
        registers[0] = 0x11223344;
        sceneWord(0x4e0, 37);
    };
    auto api = ops(base);
    api.load = [](void *, MstJob *, const MstAsync *) { return 0; };
    {
        LifetimeGuard guard;
        workers = mst_async_start(&api,jobs.data(),1,1);
        assert(workers);
        throwAfterJoin = true;
        try { joinJobs(false); assert(false); }
        catch (int value) { assert(value == 17 && held->owns_lock() && !joining && !workers); }
        throwAfterJoin = false;
    }
    api.load = selfCancel;
    for (auto event : {"worker_invalidate","worker_rebuild"}) {
        prepare();
        mode = event;
        {
            LifetimeGuard guard;
            workers = mst_async_start(&api,jobs.data(),1,1);
            assert(workers);
        }
        while (!mst_async_done(workers)) std::this_thread::yield();
        assert(session.cancel && generation.load() == session.launchGen+1);
        assert(w7_dispatch(0x4300,registers,0,base)==0 && !workers && !session.active);
        assert(session.stopped == 7 && registers[0] == 0x11223344);
    }
    prepare();
    mainThread = false;
    std::thread other([] { w6_manager_event(W5_DESTROY, registers); });
    other.join();
    mainThread = true;
    assert(session.cancel && session.active && generation.load()==session.launchGen+1);
    assert(managerLifetime.load()==session.launchLifetime+1);
    assert(!w7_dispatch(0x4300,registers,0,base) && !session.active);
    for (int i=0; i<2; ++i) {
        prepare();
        if (i) ++session.launchLifetime; else ++session.launchGen;
        assert(!w7_dispatch(0x4300,registers,0,base) && session.stopped == 7);
        assert(readAt<uint32_t>(owner+0x4e0)==37 && registers[0]==0x11223344);
    }
    prepare();
    session.response = tables[0];
    bindFunction(0xd5376c, +[](Ptr) { session.beginFrames(); throw 23; });
    try { step(registers,base); assert(false); }
    catch (int value) { assert(value == 23 && !session.busy && !session.scopedFrames); }
    bindFunction(0xd5376c, release);
    // Force a live-scene fallback at the second guard, after join. No
    // original loader is bound at 0x21816c in this host map.
    prepare();
    current = false;
    assert(w7_dispatch(0x4300,registers,0,base)==0 && !session.active);
    assert(session.stopped == 6 && !session.scene && !session.busy && !session.scopedFrames);
    assert(registers[0]==0x11223344 && readAt<uint32_t>(owner+0x4e0)==37);
    current = true;
}

static const char *tableName(Ptr obj) {
    const char *names[]={"F_EQUIP_ITEM_MST","F_UNIT_MST","F_ABILITY_MST",
                         "F_LIMITBURST_MST","F_MAGIC_MST","F_SUMALLY_REWARD_MST"};
    for (unsigned i=0;i<6;++i) if (tables[i]==obj) return names[i];
    std::abort();
}
static Text fileName(const Text &s) { return s; }
static Text filePath(const Text &, bool *bundled) { *bundled=false; return path; }
static Ptr warm() { return base+64; }
static int always(Ptr) { return 1; }
static int serialDecode(Ptr m,const Text &file,const char *,Text *s,int,int,bool *) {
    assert(m==manager && !workers && !live);
    if (file == "F_EQUIP_ITEM_MST") assert(satisfied == MST_DICTIONARIES);
    else assert(file == "F_MAGIC_MST" && (satisfied & MST_ABILITY));
    *s = "{\"12345678\":\"ok\"}";
    return 0;
}
static Ptr tableResponse(Ptr obj) {
    Ptr r = obj+0x2000;
    writeAt<uint32_t>(r+8,1);
    return r;
}
static void login() {
    bindFunction(0xd5f72c,warm); bindFunction(0xd4f628,warm);
    writeAt(base+0x1596d60,base+64);
    bindFunction(0x75a440,always); bindFunction(0xa0ec,fileName); bindFunction(0xa47c,filePath);
    bindFunction(0x4cd004,decodeLine); bindFunction(0xd5376c,releaseNew);
    bindFunction(0x218380,serialDecode);
    Ptr v = base+0x138ee18;
    writeAt(v+16,base+MST_IOS267_RESPONSE);
    setMethod(v,24,rowField); setMethod(v,32,rowStart); setMethod(v,40,rowEnd);
    for (unsigned i=0;i<6;++i) {
        Ptr t = base+vt[i];
        writeAt(t+16,base+commonLoad); writeAt(t+0x28,base+0x75a440);
        setMethod(t,0x30,tableName); setMethod(t,0xb8,tableResponse);
        writeAt(t+0x88,base+0x1dc80); writeAt(tables[i]+0x2000,v);
    }
    std::ofstream(path) << "{\"12345678\":\"ok\"}\n";
    w6_invalidate(); // An idle invalidation must not poison a fresh capture.
    w4_current(); w4_manual(); w6_login();
    unsigned startsAtSite=0;
    for (unsigned i=0;i<100000;++i) {
        w6_frame_begin();
        w4_enter(reinterpret_cast<unsigned char *>(owner));
        registers[19]=owner;
        int code=w7_dispatch(0x4300,registers,0,base);
        if (!code) {
            unsigned left = readAt<uint32_t>(owner+0x4e0);
            sceneWord(0x4e0,left-1);
            if (left>1) { w4_leave(); w6_frame_end(); continue; }
            ++startsAtSite;
            registers[0]=manager;
            code=dispatch(W6_STEP);
            if (code==2) sceneWord(0x4e0,1);
        }
        w4_leave(); w6_frame_end();
        if (code==1) {
            assert(registers[0]==1 && !workers && !session.active && !live);
            assert(startsAtSite==1 && getters==1 && satisfied==MST_DICTIONARIES);
            assert(fields==6 && completed==6 && destructors==6 && parallelCount==4);
            assert((order==std::vector<unsigned>{1,2,3,5,4,0}));
            assert((postOrder==std::vector<unsigned>{0,1,2,3,4,5}));
            return;
        }
        assert(code==2);
        std::this_thread::yield();
    }
    std::abort();
}

int main(int argc, char **argv) {
    assert(argc==2 || argc==3);
    path=argv[1];
    setup();
    bindFunction(0x685ec8,listGetter);
    bindFunction(0xcc17c8,construct); bindFunction(0xcc1814,dispose);
    bindFunction(0xcc1618,constructPool); bindFunction(0xcc16c4,disposePool); bindFunction(0xcc171c,clearPool);
    if (argc==3) {
        login();
        reinterpret_cast<Text *>(base + 0x15edf58)->~Text();
        reinterpret_cast<Text *>(tables[1] + 0x10)->~Text();
        puts("W7_LOGIN_OK workers=4 dictionaries=2 post=6 manager_acquire=1");
        return 0;
    }
    checkPost();
    for (auto &p : posts) {
        assert(p.causes[0]==1 && p.causes[1]==1 && p.causes[4]==1 && p.causes[5]==1 && p.causes[6]==1);
    }
    writeAt<uint8_t>(base + 0x1575438, 0);
    session.base = base;
    session.phase = Phase::POST_66B9A4;
    session.tree.epoch = generation.load();
    session.advance();
    assert(getters==1 && postOrder.size()==1 && postOrder.front()==0);
    assert(!posts[0].skip(base,0,base+0x15ede68) && posts[0].causes[1]==2);
    boundaries();
    checkLifecycle();
    checkStream();
    reinterpret_cast<Text *>(base + 0x15edf58)->~Text();
    reinterpret_cast<Text *>(tables[1] + 0x10)->~Text();
    puts("W7_ADAPTER_OK events=8 cancel=240 workers=4 sources=6 nested_sort=2 post=ok r2=ok");
}
