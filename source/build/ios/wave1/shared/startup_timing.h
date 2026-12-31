#pragma once
/* Android: 11 sites, with s8 reused for both fades in SQEX and Middleware.
 * Thus 6 fade operands drive 8 fade actions. With 5 waits this matches all
 * 13 iOS operands: 8*0.1875 + 0.125 + 3*0.625 + 0.875 = 4.375 seconds. */
#if defined(__GNUC__) || defined(__clang__)
#define START_UNUSED __attribute__((unused))
#else
#define START_UNUSED
#endif
#define START_INITIAL 0.125
#define START_FADE    0.1875
#define START_LOGO    0.625
#define START_NOTICE  0.875

typedef struct { unsigned rva, reg; double seconds; } StartupSite;
static const StartupSite START_UNUSED startup_android[] = {
    {0x1c380c4, 0, START_INITIAL}, {0x1c380cc, 8, START_FADE}, {0x1c380dc, 0, START_LOGO},
    {0x1c382ac, 0, START_LOGO}, {0x1c382b4, 0, START_FADE}, {0x1c382dc, 0, START_FADE},
    {0x1c384c8, 8, START_FADE}, {0x1c384d8, 0, START_LOGO},
    {0x1c386a4, 0, START_NOTICE}, {0x1c386ac, 0, START_FADE}, {0x1c386d4, 0, START_FADE}
};
static const StartupSite START_UNUSED startup_ios267[] = {
    {0x4e90c4, 0, START_INITIAL}, {0x4e90d0, 0, START_FADE},
    {0x4e90dc, 0, START_LOGO}, {0x4e90e8, 0, START_FADE},
    {0x4e9274, 0, START_LOGO}, {0x4e9280, 0, START_FADE}, {0x4e929c, 0, START_FADE},
    {0x4e9438, 0, START_FADE}, {0x4e9444, 0, START_LOGO}, {0x4e9450, 0, START_FADE},
    {0x4e95b8, 0, START_NOTICE}, {0x4e95c4, 0, START_FADE}, {0x4e95e0, 0, START_FADE}
};
#undef START_UNUSED
