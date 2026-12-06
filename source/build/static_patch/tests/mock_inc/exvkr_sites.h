// Host unit-test stub for the generated build/out/static_patch_<profile>/gen/exvkr_sites.h.
//
// The host tests include src/jp_ui_override.c + src/jp_ui_override_art.c directly and provide their own
// EXVKR_ORIG_* values (0x1000u + n) so exvkr_call_orig_abs() can be faked without the real site table.
// Only the handlers the tests drag in are declared; keep the values in sync with the #defines at the top of
// tests/test_jp_ui_override_art.c.
#pragma once

#ifndef EXVKR_ORIG_uiovr_binder_find
#define EXVKR_ORIG_uiovr_binder_find 0x1000u
#endif
#ifndef EXVKR_ORIG_uiovr_icon_name
#define EXVKR_ORIG_uiovr_icon_name 0x2000u
#endif
#ifndef EXVKR_ORIG_uiovr_tex_init
#define EXVKR_ORIG_uiovr_tex_init 0x3000u
#endif
#ifndef EXVKR_ORIG_uiovr_shop_banner_add
#define EXVKR_ORIG_uiovr_shop_banner_add 0x4000u
#endif
#ifndef EXVKR_ORIG_uiovr_pool_mgr
#define EXVKR_ORIG_uiovr_pool_mgr 0x5000u
#endif
#ifndef EXVKR_ORIG_uiovr_mst_load
#define EXVKR_ORIG_uiovr_mst_load 0x6000u
#endif
