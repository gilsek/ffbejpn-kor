// GL 9.0.0 morale (사기) system + GL-only skill opcodes, ported as native static C hooks (no WebView).
//
// Moved from the reverse-engineering notes in docs/plans/gl-morale-so-analysis.md and
// docs/plans/v020-gl-port-full-spec.md. The GL engine functions were verified by disassembly:
//   * MoraleBarManager::calcProcessTypeScaleMultiplier  (GL 0x239a7d4)  -> jp_morale_logic.h morale_scale()
//   * MoraleBarManager::initParty / checkDeadUnit        (GL 0x2397b6c / 0x239a0e4)
//   * exitTurnBegin(2) finalizes pending -> displayed    (GL 0x239a254)
//
// State model (GL layout, mirrored in C globals):
//   g_morale          = finalized / displayed value   (GL manager +0x08)
//   g_morale_pending  = accumulating value            (GL manager +0x0c)
//   g_morale_max      = per-mission max (default 20000, m_maxPercent = 200)
//
// HUD: GL 9.0.0 Clash of Wills MoraleBarUIObj 1:1 native cocos2d-x Sprite + BMFont gauge attached to
// GameLayer (MORALE_LAYER=3, MORALE_Z=100 — matching GL 9.0.0 createBattleUI(this, layer=3) and JP 11.0.0
// BattleScene::setTurnNumLayout TURN backdrop layer=3), created once per battle with explicit Ref::retain/release
// lifetime management and updated in-place. Falls back to fillRect + setStringLabel only when assets/symbols lack.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "exvkr.h"
#include "exvkr_sites.h"
#include "jp_morale_logic.h"

#define MORALE_MAX_DEFAULT   20000
#define MORALE_KO_DELTA      200      // default F_MORALE_IN_BATTLE_RULE_MST type 5 fallback
#define MORALE_DEFAULT_DELTA 200      // fallback for a 1015 with no parseable amount
#define MORALE_STATE_DEAD    14       // BattleUnit+0x310 (iOS +0x2c8), see checkPassiveBuff

// JP standard process opcodes we delegate to. Verified against JP 11.0.0 libgame.so
// BattleUnit::procCommand (0x13308e8) + F_PROCESS_TYPE_MST:
//   * 1   = physical damage (0x13310b0): params "0,0,0,0,0,0,<power>,0"        (param[6] -> BattleCalc::calcAttack).
//   * 15  = magic damage    (0x1332d90): params "0,0,0,0,0,<power>,0"          (param[5] -> BattleCalc::calcMagic).
//   * 40  = hybrid damage   (0x1334814): params "0,0,0,0,0,0,0,0,<pow>,<pow>"  (param[8,9] -> calcAttackAndMagic).
//     89 is NOT damage -- it is a break/ailment-resist buff (category 4).
//   * 127 = HP barrier      (0x133ace8): params "<hp>,<turns>,1"               (-> BattleUnit::setBarrierBuff).
//   * 125 = LB gauge fill   (0x133ab18): params "<min>,<max>"                  (100=1 crystal, 99999=max).
//     157 has no procCommand handler in JP, so mapping 1003->157 was a silent no-op.
#define MORALE_JP_DAMAGE_OP        1
#define MORALE_JP_DAMAGE_OP_MAGIC  15
#define MORALE_JP_DAMAGE_OP_HYBRID 40
#define MORALE_JP_BARRIER_OP       127
#define MORALE_JP_LB_OP            125

// Verified by disassembling JP 11.0.0 libgame.so:
//   * layer=2:      battlefield units & effects (BattleUnit / MonsterUnit / BattleItemTreasureBox).
//   * layer=3:      BattleScene::setTurnNumLayout (0x1622528) TURN backdrop (z=0) & GL 9.0.0 MoraleBarUIObj.
//   * layer=4:      BattleScene::setTurnNumLayout (0x16225b8/6dc/7e8) TURN text & turn number (z=0..1).
//   * layer=9:      BattleScene::initialize / updateSystemMsgDisp (0x1619c74 / 0x161b054) skill name banner.
//   * layer=32..34: BattleMenuScene (0x163c514/5a8) MENU dim mask & popup / BattleFieldEffectScene.
//   * layer=40..46: BattleBuffListScene (0x14370c4 / 0x1607068 / 0x1634eb4) long-press unit/monster status window.
//   * layer=101:    subHeaderLayerID — unconditionally wiped by GameScene::onSceneInvisible (0x1a28bfc) whenever
//                   ANY modal/sub-scene closes (which previously deleted & freed the Morale HUD -> UAF on 1015).
// Placing Morale HUD on layer=3 (z=100..109) renders above battlefield sprites & TURN backdrop, naturally sits
// behind TURN text, skill banners, MENU, and status popups, and is never wiped by modal close.
#define MORALE_LAYER         3
#define MORALE_Z             100

static int g_morale;
static int g_morale_pending;
static int g_morale_max = MORALE_MAX_DEFAULT;
static int g_morale_ex_bonus;
static int g_morale_active;
static int g_use_count_1014;
// Re-entrancy suppression counter (>0 while delegating a pre-scaled morale opcode into JP BattleUnit::procCommand).
// Prevents exvkr_h_morale_coeff_up (called inside BattleCalc::calcAttack/calcMagic) from double-applying morale.
static int g_morale_delegating;

static void *g_scene;

// ---- logging (one line per unique opcode per battle to avoid log spam) ------------------------------------
static int g_logged_ops[64];
static int g_nlogged;

static int morale_mark_op(int op) {
  int i;
  for (i = 0; i < g_nlogged; i++)
    if (g_logged_ops[i] == op) return 0;
  if (g_nlogged < 64) g_logged_ops[g_nlogged++] = op;
  return 1;
}

// ---- BattleUnit helpers -----------------------------------------------------------------------------------
// GL/JP store the friendly flag at BattleUnit+0x37c; isPlayerUnit() is preferred when its export resolves.
typedef int (*morale_bool_fn)(void *);
static morale_bool_fn p_is_player;
static int g_is_player_tried;

static int morale_unit_is_player(void *unit) {
  if (!unit) return 1;
  if (!g_is_player_tried) {
    g_is_player_tried = 1;
    p_is_player = (morale_bool_fn)exvkr_sym("_ZN10BattleUnit12isPlayerUnitEv");
  }
  if (p_is_player) return p_is_player(unit) ? 1 : 0;
  return *(const uint8_t *)((const char *)unit + EXVKR_NODE_OFF(0x37c)) ? 1 : 0;
}

// ---- libc++ std::string CSV field extraction --------------------------------------------------------------
static int morale_str_csv_int(const void *s, int field_idx, int *out) {
  size_t len = 0;
  const char *d;
  if (!s) return 0;
  d = exvkr_str_data(s, &len);
  if (!d || len == 0 || len > 4096) return 0;
  return morale_csv_int(d, len, field_idx, out);
}

// ---- native cocos2d-x HUD (GL 9.0.0 MoraleBarUIObj primary + simple rect fallback) ------------------------
typedef struct {
  float x;
  float y;
} morale_vec2;

typedef void *(*morale_rect_fn)(int, float, float, float, float, const void *, int, int, int);
typedef void *(*morale_label_fn)(void *, int, const void *, float, float, const void *, int, int, int);
typedef void (*morale_add_fn)(void *, int, int, void *);
typedef void (*morale_rm_fn)(void *, int, void *);
typedef void *(*morale_shared_fn)(void);
typedef void *(*morale_get_layer_fn)(void *, int);
typedef void (*morale_ref_fn)(void *);
typedef void *(*morale_get_parent_fn)(void *);
typedef int (*morale_int0_fn)(void);
// Verified ARM64 ABI against JP 11.0.0 libgame.so:
//   Sprite::create(const std::string&)                                                 -> x0=str*
//   Label::createWithBMFont(const str&, const str&, const TextHAlignment&, int, const Vec2&)
//                                                                                      -> x0, x1, x2=&int, w3, x4=&Vec2
//   Label::setString(const std::string&)                                               -> x0=this, x1=str*
//   Node/Sprite::setAnchorPoint(const Vec2&)                                           -> x0=this, x1=&Vec2
//   Node/Sprite::setPosition(float, float)                                             -> x0=this, s0=x, s1=y
//   Node/Sprite::setScaleX(float)                                                      -> x0=this, s0=sx
//   Node/Sprite::setVisible(bool)                                                      -> x0=this, w1=vis
//   Ref::retain() / Ref::release() (0x218ca7c / 0x218ca8c)                             -> x0=this
//   Node::getParent() const (0x131c9a0)                                                -> x0=this -> Node*
//   GameLayer::getLayer(int) (0x15b14bc)                                               -> x0=this, w1=layer -> ScrlLayer*
typedef void *(*morale_spr_create_fn)(const void *);
typedef void *(*morale_bmfont_create_fn)(const void *, const void *, const int *, int, const morale_vec2 *);
typedef void *(*morale_lbl_create_fn)(void);
typedef int (*morale_lbl_set_bmfont_fn)(void *, const void *, const morale_vec2 *, float);
typedef void (*morale_set_str_fn)(void *, const void *);
typedef void (*morale_set_anchor_fn)(void *, const morale_vec2 *);
typedef void (*morale_set_pos_fn)(void *, float, float);
typedef void (*morale_set_scalex_fn)(void *, float);
typedef void (*morale_set_vis_fn)(void *, int);
typedef void (*morale_add_sp_fn)(void *, const void *, int);

static morale_shared_fn p_layer;
static morale_get_layer_fn p_get_layer;
static morale_add_fn p_add;
static morale_rm_fn p_rm;
static morale_ref_fn p_ref_retain, p_ref_release;
static morale_get_parent_fn p_node_parent;
static morale_int0_fn p_ww, p_wh;

// Primary GL 9.0.0 sprite / BMFont symbols
static morale_spr_create_fn p_spr_create;
static morale_bmfont_create_fn p_bmfont_create;
static morale_lbl_create_fn p_lbl_create;
static morale_lbl_set_bmfont_fn p_lbl_set_bmfont;
static morale_set_str_fn p_lbl_set_str;
static morale_set_anchor_fn p_node_anchor, p_spr_anchor;
static morale_set_pos_fn p_node_pos, p_spr_pos;
static morale_set_scalex_fn p_node_scalex, p_spr_scalex;
static morale_set_vis_fn p_node_vis, p_spr_vis;
static morale_shared_fn p_fu_inst;
static morale_add_sp_fn p_fu_add_sp;
static int g_gl_sym_state;     // 0 unresolved, 1 ready, -1 unavailable
static int g_gl_assets_state;  // 0 unchecked, 1 ready, -1 missing
static int g_gl_sp_done;       // 1 once <ui_ko>/morale/ has been appended to FileUtils search paths

// Fallback rect / system-label symbols
static morale_rect_fn p_rect;
static morale_label_fn p_label;
static int g_fb_sym_state;  // 0 unresolved, 1 ready, -1 unavailable

static const uint8_t MORALE_BG[3] = {0, 0, 0};
static const uint8_t MORALE_FILL_HI[3] = {90, 200, 255};
static const uint8_t MORALE_FILL_LO[3] = {230, 120, 90};
static const uint8_t MORALE_TEXT[3] = {255, 255, 255};

enum { MORALE_HUD_NONE = 0, MORALE_HUD_GL = 1, MORALE_HUD_FALLBACK = 2 };

static void *g_hud_scene;
static int g_hud_mode = MORALE_HUD_NONE;
static int g_hud_morale = -1;
static int g_hud_pending = -1;
static int g_hud_wh = -1;
static int g_hud_player_pct = -1;
static int g_hud_enemy_pct = -1;

// Primary GL 9.0.0 MoraleBarUIObj nodes (created once per battle, explicitly Ref::retain()'d, updated in-place).
enum {
  GL_BLUE = 0,
  GL_RED,
  GL_YELLOW,
  GL_FRAME,
  GL_MIDMARKER,
  GL_INDICATOR,
  GL_LBL_RED,
  GL_LBL_BLUE,
  GL_NODE_COUNT
};
static const int kGlZOff[GL_NODE_COUNT] = {0, 1, 2, 3, 4, 5, 9, 9};
static void *g_gl_nodes[GL_NODE_COUNT];

// Fallback simple HUD nodes (used only when assets or cocos2d symbols are missing; also Ref::retain()'d).
enum { FB_PANEL = 0, FB_BG, FB_FILL, FB_LABEL, FB_NODE_COUNT };
static void *g_fb_nodes[FB_NODE_COUNT];

typedef union {
  uint64_t u[3];
  char raw[24];
} morale_str;

static void morale_str_make(morale_str *s, const char *v) { exvkr_str_init(s->raw, v ? v : ""); }
static void morale_str_free(morale_str *s) { exvkr_str_destroy(s->raw); }

static void morale_resolve_common(void) {
  if (!p_layer) p_layer = (morale_shared_fn)exvkr_sym("_ZN9GameLayer6sharedEv");
  if (!p_get_layer) p_get_layer = (morale_get_layer_fn)exvkr_sym("_ZN9GameLayer8getLayerEi");
  if (!p_rm) p_rm = (morale_rm_fn)exvkr_sym("_ZN9GameLayer11removeChildEiPN7cocos2d4NodeE");
  if (!p_ref_retain) p_ref_retain = (morale_ref_fn)exvkr_sym("_ZN7cocos2d3Ref6retainEv");
  if (!p_ref_release) p_ref_release = (morale_ref_fn)exvkr_sym("_ZN7cocos2d3Ref7releaseEv");
  if (!p_node_parent) p_node_parent = (morale_get_parent_fn)exvkr_sym("_ZNK7cocos2d4Node9getParentEv");
  if (!p_node_parent) p_node_parent = (morale_get_parent_fn)exvkr_sym("_ZN7cocos2d4Node9getParentEv");
  if (!p_wh) p_wh = (morale_int0_fn)exvkr_sym("_ZN11CommonUtils12getWinHeightEv");
}

static int morale_gl_resolve(void) {
  if (g_gl_sym_state) return g_gl_sym_state > 0;
  morale_resolve_common();
  p_add = (morale_add_fn)exvkr_sym("_ZN9GameLayer8addChildEiiPN7cocos2d4NodeE");
  p_spr_create = (morale_spr_create_fn)exvkr_sym(
      "_ZN7cocos2d6Sprite6createERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE");
  p_bmfont_create = (morale_bmfont_create_fn)exvkr_sym(
      "_ZN7cocos2d5Label16createWithBMFontERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE"
      "S9_RKNS_14TextHAlignmentEiRKNS_4Vec2E");
  if (!p_bmfont_create) {
    // iOS dead-strips Label::createWithBMFont; fall back to Label::create() + setBMFontFilePath() + setString().
    p_lbl_create = (morale_lbl_create_fn)exvkr_sym("_ZN7cocos2d5Label6createEv");
    p_lbl_set_bmfont = (morale_lbl_set_bmfont_fn)exvkr_sym(
        "_ZN7cocos2d5Label17setBMFontFilePathERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE"
        "RKNS_4Vec2Ef");
  }
  p_lbl_set_str = (morale_set_str_fn)exvkr_sym(
      "_ZN7cocos2d5Label9setStringERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE");
  p_node_anchor = (morale_set_anchor_fn)exvkr_sym("_ZN7cocos2d4Node14setAnchorPointERKNS_4Vec2E");
  p_node_pos = (morale_set_pos_fn)exvkr_sym("_ZN7cocos2d4Node11setPositionEff");
  p_node_scalex = (morale_set_scalex_fn)exvkr_sym("_ZN7cocos2d4Node9setScaleXEf");
  p_node_vis = (morale_set_vis_fn)exvkr_sym("_ZN7cocos2d4Node10setVisibleEb");
  // Prefer Sprite's virtual overrides for Sprite* nodes when present (fall back to Node::* if absent).
  p_spr_anchor = (morale_set_anchor_fn)exvkr_sym("_ZN7cocos2d6Sprite14setAnchorPointERKNS_4Vec2E");
  p_spr_pos = (morale_set_pos_fn)exvkr_sym("_ZN7cocos2d6Sprite11setPositionEff");
  p_spr_scalex = (morale_set_scalex_fn)exvkr_sym("_ZN7cocos2d6Sprite9setScaleXEf");
  p_spr_vis = (morale_set_vis_fn)exvkr_sym("_ZN7cocos2d6Sprite10setVisibleEb");
  // Optional belt-and-suspenders FileUtils::addSearchPath for <ui_ko>/morale/ (BMFontConfiguration::parseImageFileName
  // already resolves relative `page file="..."` via FileUtils::fullPathFromRelativeFile against the absolute .fnt path).
  p_fu_inst = (morale_shared_fn)exvkr_sym("_ZN7cocos2d9FileUtils11getInstanceEv");
  p_fu_add_sp = (morale_add_sp_fn)exvkr_sym(
      "_ZN7cocos2d9FileUtils13addSearchPathERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEEb");
  if (!p_layer || !p_add || !p_rm || !p_ref_retain || !p_ref_release || !p_node_parent || !p_wh || !p_spr_create ||
      (!p_bmfont_create && (!p_lbl_create || !p_lbl_set_bmfont)) || !p_lbl_set_str || !p_node_anchor || !p_node_pos ||
      !p_node_scalex || !p_node_vis) {
    EXVKR_LOG("JP_MORALE GL UI symbols unavailable, using fallback HUD");
    g_gl_sym_state = -1;
    return 0;
  }
  g_gl_sym_state = 1;
  return 1;
}

static int morale_fb_resolve(void) {
  if (g_fb_sym_state) return g_fb_sym_state > 0;
  morale_resolve_common();
  p_rect = (morale_rect_fn)exvkr_sym("_ZN12GraphicUtils8fillRectEiffffRKN7cocos2d7Color3BEiib");
  p_label = (morale_label_fn)exvkr_sym(
      "_ZN9GameScene14setStringLabelEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEff"
      "RKN7cocos2d7Color3BEiii");
  p_ww = (morale_int0_fn)exvkr_sym("_ZN11CommonUtils11getWinWidthEv");
  if (!p_rect || !p_label || !p_rm || !p_layer || !p_ref_retain || !p_ref_release || !p_node_parent || !p_ww || !p_wh) {
    EXVKR_LOG("JP_MORALE fallback draw resolve failed");
    g_fb_sym_state = -1;
    return 0;
  }
  g_fb_sym_state = 1;
  return 1;
}

static void morale_spr_anchor(void *spr, const morale_vec2 *v) {
  (p_spr_anchor ? p_spr_anchor : p_node_anchor)(spr, v);
}
static void morale_spr_pos(void *spr, float x, float y) {
  (p_spr_pos ? p_spr_pos : p_node_pos)(spr, x, y);
}
static void morale_spr_scalex(void *spr, float sx) {
  (p_spr_scalex ? p_spr_scalex : p_node_scalex)(spr, sx);
}
static void morale_spr_vis(void *spr, int vis) {
  (p_spr_vis ? p_spr_vis : p_node_vis)(spr, vis ? 1 : 0);
}

static int morale_dir_path(char *out, size_t cap) {
  const char *dir = exvkr_ui_ko_dir();
  size_t len;
  int n;
  if (!dir || !dir[0]) return 0;
  len = strlen(dir);
  n = snprintf(out, cap, (dir[len - 1] == '/') ? "%smorale/" : "%s/morale/", dir);
  return n > 0 && (size_t)n < cap;
}

static int morale_asset_path(char *out, size_t cap, const char *name) {
  const char *dir = exvkr_ui_ko_dir();
  size_t len;
  int n;
  if (!dir || !dir[0] || !name) return 0;
  len = strlen(dir);
  n = snprintf(out, cap, (dir[len - 1] == '/') ? "%smorale/%s" : "%s/morale/%s", dir, name);
  return n > 0 && (size_t)n < cap;
}

static int morale_gl_assets_ready(void) {
  static const char *const kAssets[] = {
      "moralebar_frame.png",   "moralebar_blue.png",      "moralebar_red.png",
      "moralebar_yellow.png",  "tfa_tier_arrows.png",     "moralebar_middlemarker.png",
      "morale_num_blue.fnt",   "morale_num_blue.png",     "morale_num_red.fnt",
      "morale_num_red.png",
  };
  const char *dir;
  char path[512];
  if (g_gl_assets_state) return g_gl_assets_state > 0;
  dir = exvkr_ui_ko_dir();
  if (!dir || !dir[0]) return 0;  // wait until exvkr_files_dir() is initialized before caching
  for (size_t i = 0; i < sizeof kAssets / sizeof kAssets[0]; i++) {
    if (!morale_asset_path(path, sizeof path, kAssets[i]) || !exvkr_file_exists(path)) {
      EXVKR_LOG("JP_MORALE GL UI asset missing (%s), using fallback HUD", kAssets[i]);
      g_gl_assets_state = -1;
      return 0;
    }
  }
  g_gl_assets_state = 1;
  return 1;
}

// Verified in JP 11.0.0 libgame.so:
//   * BMFontConfiguration::parseConfigFile (0x2213258) passes the absolute .fnt path to
//     parseImageFileName (0x2213e5c), which calls FileUtils::fullPathFromRelativeFile (0x2148ecc,
//     vtable +0x68 on both FileUtils and FileUtilsAndroid).
//   * fullPathFromRelativeFile joins fntFile.substr(0, rfind('/') + 1) with `page file="morale_num_*.png"`,
//     producing "<ui_ko>/morale/morale_num_*.png", which FileUtilsAndroid::isAbsolutePath (0x1eedd80)
//     recognizes on leading '/' so TextureCache::addImage loads it directly.
//   * Appending "<ui_ko>/morale/" to FileUtils search paths once (front=false) adds a safe fallback
//     without shadowing any stock game asset.
static void morale_gl_ensure_search_path(void) {
  char dir[512];
  void *fu;
  morale_str s;
  if (g_gl_sp_done || !p_fu_inst || !p_fu_add_sp) return;
  if (!morale_dir_path(dir, sizeof dir)) return;
  fu = p_fu_inst();
  if (!fu) return;
  morale_str_make(&s, dir);
  p_fu_add_sp(fu, s.raw, 0);
  morale_str_free(&s);
  g_gl_sp_done = 1;
}

static void *morale_make_sprite(const char *name) {
  char path[512];
  morale_str s;
  void *spr;
  if (!morale_asset_path(path, sizeof path, name)) return NULL;
  morale_str_make(&s, path);
  spr = p_spr_create(s.raw);
  morale_str_free(&s);
  return spr;
}

static void *morale_make_bmfont(const char *fnt_name, const char *text, int halign) {
  static const morale_vec2 kZero = {0.0f, 0.0f};
  char path[512];
  morale_str fnt_s, txt_s;
  void *lbl;
  if (!morale_asset_path(path, sizeof path, fnt_name)) return NULL;
  morale_str_make(&fnt_s, path);
  morale_str_make(&txt_s, text);
  if (p_bmfont_create) {
    lbl = p_bmfont_create(fnt_s.raw, txt_s.raw, &halign, 0, &kZero);
  } else {
    lbl = p_lbl_create();
    if (lbl) {
      if (!p_lbl_set_bmfont(lbl, fnt_s.raw, &kZero, 0.0f)) {
        lbl = NULL;
      } else {
        p_lbl_set_str(lbl, txt_s.raw);
      }
    }
  }
  morale_str_free(&txt_s);
  morale_str_free(&fnt_s);
  return lbl;
}

static void morale_release_node(void *layer, void *expected_parent, void **slot) {
  void *n = *slot;
  void *parent;
  if (!n) return;
  *slot = NULL;
  parent = p_node_parent ? p_node_parent(n) : NULL;
  if (layer && p_rm && parent && (!expected_parent || parent == expected_parent)) {
    p_rm(layer, MORALE_LAYER, n);
  }
  if (p_ref_release) p_ref_release(n);
}

// Safely detach (only if still parented to MORALE_LAYER) and release our retained reference to every cached HUD node.
// Verified in JP 11.0.0 libgame.so: BattleScene::onSceneInvisible (0x161a85c) calls GameScene::clearAllLayer ->
// GameLayer::clear(true) BEFORE BattleScene::~BattleScene (0x161915c). Because every cached node holds an explicit
// Ref::retain(), GameLayer::clear only drops refcount 2->1 and sets _parent=NULL (zero UAF); here getParent()==NULL
// skips removeChild and Ref::release() drops refcount 1->0 cleanly.
static void morale_hud_clear(void) {
  void *layer = p_layer ? p_layer() : NULL;
  void *expected_parent = (layer && p_get_layer) ? p_get_layer(layer, MORALE_LAYER) : NULL;
  int i;
  for (i = 0; i < GL_NODE_COUNT; i++) morale_release_node(layer, expected_parent, &g_gl_nodes[i]);
  for (i = 0; i < FB_NODE_COUNT; i++) morale_release_node(layer, expected_parent, &g_fb_nodes[i]);
  g_hud_scene = NULL;
  g_hud_mode = MORALE_HUD_NONE;
  g_hud_morale = -1;
  g_hud_pending = -1;
  g_hud_wh = -1;
  g_hud_player_pct = -1;
  g_hud_enemy_pct = -1;
}

static int morale_gl_any_detached(void) {
  int i;
  if (!p_node_parent) return 0;
  for (i = 0; i < GL_NODE_COUNT; i++) {
    if (!g_gl_nodes[i] || p_node_parent(g_gl_nodes[i]) == NULL) return 1;
  }
  return 0;
}

static int morale_fb_any_detached(void) {
  int i;
  if (!p_node_parent) return 0;
  for (i = 0; i < FB_NODE_COUNT; i++) {
    if (g_fb_nodes[i] && p_node_parent(g_fb_nodes[i]) == NULL) return 1;
  }
  return 0;
}

// Ensure all 8 retained GL nodes are attached to MORALE_LAYER before mutating sprite/label state. If an unexpected
// engine clear ever detached them (getParent()==NULL), re-attach safely (they stay alive via Ref::retain()).
// Returns 1 if any node was re-attached, 0 if all already attached, -1 if nodes/layer unavailable.
static int morale_gl_ensure_attached(void) {
  void *layer;
  int i, reattached = 0;
  if (!p_layer || !p_add || !p_node_parent) return -1;
  layer = p_layer();
  if (!layer) return -1;
  for (i = 0; i < GL_NODE_COUNT; i++) {
    if (!g_gl_nodes[i]) return -1;
    if (p_node_parent(g_gl_nodes[i]) == NULL) {
      p_add(layer, MORALE_LAYER, MORALE_Z + kGlZOff[i], g_gl_nodes[i]);
      reattached = 1;
    }
  }
  if (reattached) EXVKR_LOG("JP_MORALE GL MoraleBarUIObj re-attached layer=%d", MORALE_LAYER);
  return reattached;
}

static void morale_gl_apply(int wh, const morale_bar_geom *g, int reposition_all) {
  float y_bar = morale_bar_y_gl(wh, g->offset_y, -6.0f);
  float y_frame = morale_bar_y_gl(wh, g->offset_y, -7.0f);
  float y_mid = morale_bar_y_gl(wh, g->offset_y, 23.0f);
  float y_lbl = morale_bar_y_gl(wh, g->offset_y, 17.0f);
  char buf[16];
  morale_str s;

  if (reposition_all) {
    morale_spr_pos(g_gl_nodes[GL_BLUE], 32.0f, y_bar);
    morale_spr_pos(g_gl_nodes[GL_RED], 32.0f, y_bar);
    morale_spr_pos(g_gl_nodes[GL_FRAME], 0.0f, y_frame);
    morale_spr_pos(g_gl_nodes[GL_MIDMARKER], 307.0f, y_mid);
    p_node_pos(g_gl_nodes[GL_LBL_RED], 44.0f, y_lbl);
    p_node_pos(g_gl_nodes[GL_LBL_BLUE], 603.0f, y_lbl);
  }

  morale_spr_scalex(g_gl_nodes[GL_RED], g->enemy_ratio);
  if (g->yellow_visible) {
    morale_spr_pos(g_gl_nodes[GL_YELLOW], g->yellow_x, y_bar);
    morale_spr_scalex(g_gl_nodes[GL_YELLOW], g->yellow_scale_x);
    morale_spr_vis(g_gl_nodes[GL_YELLOW], 1);
  } else {
    morale_spr_vis(g_gl_nodes[GL_YELLOW], 0);
  }
  morale_spr_pos(g_gl_nodes[GL_INDICATOR], g->divider_x, y_mid);

  if (reposition_all || g->enemy_pct != g_hud_enemy_pct) {
    snprintf(buf, sizeof buf, "%d%%", g->enemy_pct);
    morale_str_make(&s, buf);
    p_lbl_set_str(g_gl_nodes[GL_LBL_RED], s.raw);
    morale_str_free(&s);
    g_hud_enemy_pct = g->enemy_pct;
  }
  if (reposition_all || g->player_pct != g_hud_player_pct) {
    snprintf(buf, sizeof buf, "%d%%", g->player_pct);
    morale_str_make(&s, buf);
    p_lbl_set_str(g_gl_nodes[GL_LBL_BLUE], s.raw);
    morale_str_free(&s);
    g_hud_player_pct = g->player_pct;
  }
}

static int morale_gl_create(void *scene, int wh, const morale_bar_geom *g) {
  static const morale_vec2 kAnchTL = {0.0f, 1.0f};
  static const morale_vec2 kAnchTR = {1.0f, 1.0f};
  static const morale_vec2 kAnchCC = {0.5f, 0.5f};
  void *layer, *nodes[GL_NODE_COUNT];
  char red_txt[16], blue_txt[16];
  int i;

  if (!morale_gl_resolve() || !morale_gl_assets_ready()) return 0;
  morale_gl_ensure_search_path();
  layer = p_layer();
  if (!layer) return 0;

  snprintf(red_txt, sizeof red_txt, "%d%%", g->enemy_pct);
  snprintf(blue_txt, sizeof blue_txt, "%d%%", g->player_pct);

  // Create all 8 autoreleased cocos2d nodes first; retain & attach only if every node succeeds so a partial
  // failure leaves nothing dangling on the scene and lets the autorelease pool reclaim partial nodes cleanly.
  nodes[GL_BLUE] = morale_make_sprite("moralebar_blue.png");
  nodes[GL_RED] = morale_make_sprite("moralebar_red.png");
  nodes[GL_YELLOW] = morale_make_sprite("moralebar_yellow.png");
  nodes[GL_FRAME] = morale_make_sprite("moralebar_frame.png");
  nodes[GL_MIDMARKER] = morale_make_sprite("moralebar_middlemarker.png");
  nodes[GL_INDICATOR] = morale_make_sprite("tfa_tier_arrows.png");
  nodes[GL_LBL_RED] = morale_make_bmfont("morale_num_red.fnt", red_txt, 0);    // TextHAlignment::LEFT
  nodes[GL_LBL_BLUE] = morale_make_bmfont("morale_num_blue.fnt", blue_txt, 2); // TextHAlignment::RIGHT
  for (i = 0; i < GL_NODE_COUNT; i++) {
    if (!nodes[i]) {
      EXVKR_LOG("JP_MORALE GL UI node creation failed (idx=%d), falling back", i);
      return 0;
    }
  }

  morale_spr_anchor(nodes[GL_BLUE], &kAnchTL);
  morale_spr_scalex(nodes[GL_BLUE], 1.0f);
  morale_spr_anchor(nodes[GL_RED], &kAnchTL);
  morale_spr_anchor(nodes[GL_YELLOW], &kAnchTL);
  morale_spr_anchor(nodes[GL_FRAME], &kAnchTL);
  morale_spr_anchor(nodes[GL_MIDMARKER], &kAnchTL);
  morale_spr_anchor(nodes[GL_INDICATOR], &kAnchCC);
  p_node_anchor(nodes[GL_LBL_RED], &kAnchTL);
  p_node_anchor(nodes[GL_LBL_BLUE], &kAnchTR);

  for (i = 0; i < GL_NODE_COUNT; i++) {
    p_ref_retain(nodes[i]);
    g_gl_nodes[i] = nodes[i];
  }

  g_hud_enemy_pct = g->enemy_pct;
  g_hud_player_pct = g->player_pct;
  morale_gl_apply(wh, g, 1);

  for (i = 0; i < GL_NODE_COUNT; i++) {
    p_add(layer, MORALE_LAYER, MORALE_Z + kGlZOff[i], g_gl_nodes[i]);
  }

  g_hud_mode = MORALE_HUD_GL;
  g_hud_scene = scene;
  EXVKR_LOG("JP_MORALE GL MoraleBarUIObj created scene=%p wh=%d layer=%d z=%d", scene, wh, MORALE_LAYER, MORALE_Z);
  return 1;
}

static void morale_fb_draw(void *scene, int wh, int force_redraw) {
  int pct, ww, cv, fillw, i;
  float barw, barh, left, top;
  const uint8_t *fill;
  void *layer, *expected_parent;
  char text[48];
  morale_str str;

  if (!morale_fb_resolve()) return;
  ww = p_ww();
  if (ww <= 0 || wh <= 0) return;

  pct = morale_pct(g_morale, g_morale_max);
  if (!force_redraw && g_hud_mode == MORALE_HUD_FALLBACK && g_hud_scene == scene && pct == g_hud_player_pct &&
      wh == g_hud_wh) {
    return;
  }

  barw = (float)ww - 160.0f;
  if (barw > 260.0f) barw = 260.0f;
  if (barw < 120.0f) barw = 120.0f;
  barh = 14.0f;
  left = 20.0f;
  top = 74.0f;

  cv = morale_clampi(g_morale, 0, g_morale_max);
  fillw = (int)((double)(barw - 2.0f) * (double)cv / (double)g_morale_max);
  if (fillw < 0) fillw = 0;
  fill = (pct >= 100) ? MORALE_FILL_HI : MORALE_FILL_LO;

  layer = p_layer ? p_layer() : NULL;
  expected_parent = (layer && p_get_layer) ? p_get_layer(layer, MORALE_LAYER) : NULL;
  for (i = 0; i < FB_NODE_COUNT; i++) morale_release_node(layer, expected_parent, &g_fb_nodes[i]);

  g_fb_nodes[FB_PANEL] =
      p_rect(MORALE_LAYER, left - 8.0f, top - 28.0f, barw + 16.0f, barh + 36.0f, MORALE_BG, MORALE_Z - 1, 165, 0);
  g_fb_nodes[FB_BG] = p_rect(MORALE_LAYER, left, top, barw, barh, MORALE_BG, MORALE_Z, 230, 0);
  g_fb_nodes[FB_FILL] =
      p_rect(MORALE_LAYER, left + 1.0f, top + 1.0f, (float)fillw, barh - 2.0f, fill, MORALE_Z + 1, 255, 0);
  snprintf(text, sizeof text, "MORALE %3d%%", pct);
  morale_str_make(&str, text);
  g_fb_nodes[FB_LABEL] =
      p_label(scene, MORALE_LAYER, str.raw, left + 4.0f, top - 14.0f, MORALE_TEXT, 1, 18, MORALE_Z + 2);
  morale_str_free(&str);
  for (i = 0; i < FB_NODE_COUNT; i++) {
    if (g_fb_nodes[i]) p_ref_retain(g_fb_nodes[i]);
  }

  g_hud_mode = MORALE_HUD_FALLBACK;
  g_hud_scene = scene;
  g_hud_player_pct = pct;
}

static void morale_hud_draw(void *scene, int force) {
  int wh, detached = 0;
  morale_bar_geom geom;

  if (!scene || g_morale_max <= 0) return;
  morale_resolve_common();
  if (!p_wh) return;
  if (g_hud_scene != scene) morale_hud_clear();

  wh = p_wh();
  if (wh <= 0) return;
  if (g_hud_mode == MORALE_HUD_GL) {
    detached = morale_gl_any_detached();
  } else if (g_hud_mode == MORALE_HUD_FALLBACK) {
    detached = morale_fb_any_detached();
  }
  if (!force && !detached && g_hud_mode != MORALE_HUD_NONE && g_hud_scene == scene && g_hud_morale == g_morale &&
      g_hud_pending == g_morale_pending && g_hud_wh == wh) {
    return;
  }

  morale_bar_compute(g_morale, g_morale_pending, g_morale_max, wh, &geom);
  if (g_hud_mode == MORALE_HUD_NONE) {
    if (!morale_gl_create(scene, wh, &geom)) morale_fb_draw(scene, wh, 1);
  } else if (g_hud_mode == MORALE_HUD_GL) {
    int ra = morale_gl_ensure_attached();
    if (ra < 0) {
      morale_hud_clear();
      return;
    }
    morale_gl_apply(wh, &geom, (wh != g_hud_wh) || ra);
  } else {
    morale_fb_draw(scene, wh, force || detached);
  }

  g_hud_morale = g_morale;
  g_hud_pending = g_morale_pending;
  g_hud_wh = wh;
}

// ---- dead-unit bookkeeping (avoid double counting) --------------------------------------------------------
static void *g_dead_seen[32];
static int g_dead_idx;

static int morale_dead_seen(void *unit) {
  int i;
  for (i = 0; i < 32; i++)
    if (g_dead_seen[i] == unit) return 1;
  return 0;
}

static void morale_dead_mark(void *unit) {
  g_dead_seen[g_dead_idx] = unit;
  g_dead_idx = (g_dead_idx + 1) % 32;
}

static void morale_note_active(void) { g_morale_active = 1; }

// ---- procCommand delegation -------------------------------------------------------------------------------
// Delegate to a JP opcode in BattleUnit::procCommand, optionally replacing c->x[2] (params std::string*) with a
// JP-formatted CSV string for the duration of the call. Wraps the call in g_morale_delegating so that
// exvkr_h_morale_coeff_up (invoked from BattleCalc::calcAttack / calcMagic) never double-applies morale scaling.
//
// Ownership / lifetime (Itanium C++ ABI §3.1.1 — non-trivial copy ctor by-value => pointer passed, CALLER-destroy):
// Verified by disassembling JP 11.0.0 libgame.so:
//   * BattleUnit::procCommand (0x13308e8) saves x2 -> x23 at 0x1330938, jumps straight to the sole epilogue
//     (0x1332900..0x1332938) on `cbz x4, 0x1332900` (0x1330924), and never destroys x23 (x2) or [sp] (p9).
//   * Every callsite runs inline ~basic_string (ldrb bit0 + bl _ZdlPv@plt) on BOTH [sp] (p9) and x2 immediately
//     after `bl procCommand`:
//       - BattleUnit::autoSkill  (0x1330794): 0x1330798..0x13307a4 frees p9, 0x13307a8..0x13307b4 frees x2.
//       - BattleUnit::procCommand (0x13378d8): 0x13378dc..0x13378f8 frees p9, 0x13378e4..0x1337908 frees x2.
//       - BattleUnit::nvxSkill   (0x13420e4): 0x13420e8..0x13420f4 frees p9, 0x13420f8..0x1342104 frees x2.
// Therefore we MUST free `tmp` here (no double-free, even for >22-byte heap strings such as hybrid op=40) and
// restore `saved_x2` so the original caller destroys its own temporary on return (no leak).
static int morale_delegate_proc_str(exvkr_ctx *c, uint64_t p9, int jp_op, const char *override_params) {
  uint64_t saved_x2 = c->x[2];
  morale_str tmp;
  int has_tmp = 0;
  if (override_params) {
    morale_str_make(&tmp, override_params);
    c->x[2] = (uint64_t)(uintptr_t)tmp.raw;
    has_tmp = 1;
  }
  c->x[1] = (uint64_t)(uint32_t)jp_op;
  g_morale_delegating++;
  exvkr_call_orig_stack1_m(c, morale_proc_command, p9);
  if (g_morale_delegating > 0) g_morale_delegating--;
  c->x[2] = saved_x2;
  if (has_tmp) morale_str_free(&tmp);
  return 1;
}

// 1015: GL MoraleBarManager::addPlayerMorale / addCurrentTurnMorale (0x2397d48 / 0x2397e0c) only mutates
// `pending` (clamped 0..max) and refreshes the HUD so the yellow preview bar (`moralebar_yellow.png`) is shown
// during the turn; `cur` (bar divider + numeric labels, per MoraleBarUIObj::updateMoraleLabel 0x23a1888) is
// finalized on the next turn transition in exvkr_h_morale_init_turn (BattleParty::initTurn).
static int morale_do_delta(exvkr_ctx *c, uint64_t p9) {
  int delta = 0;
  if (!morale_str_csv_int((const void *)(uintptr_t)c->x[2], 0, &delta) &&
      !morale_str_csv_int((const void *)(uintptr_t)p9, 0, &delta))
    delta = MORALE_DEFAULT_DELTA;
  g_morale_pending = morale_clampi(g_morale_pending + delta, 0, g_morale_max);
  g_hud_pending = -1;
  morale_note_active();
  EXVKR_LOG("JP_MORALE 1015 delta=%d cur=%d pending=%d/%d (%d%%->%d%%)", delta, g_morale, g_morale_pending,
            g_morale_max, morale_pct(g_morale, g_morale_max), morale_pct(g_morale_pending, g_morale_max));
  if (g_scene && g_hud_mode != MORALE_HUD_NONE) morale_hud_draw(g_scene, 0);
  return 1;
}

// 1016 ("base,dtype,stat,step,div,cap,mode") and 1024 ("base,0,100:0,step:0,div,cap,mode"):
// Compute the exact morale-scaled power and pass a JP-compatible params string to JP 1 (physical),
// JP 15 (magic), or JP 40 (hybrid).
// Note: BattleUnit::procCommand reads params from c->x[2] (NOT p9, which is the hit-frame string).
static int morale_do_damage(exvkr_ctx *c, uint64_t p9, int op) {
  const void *params = (const void *)(uintptr_t)c->x[2];
  void *caster = (void *)(uintptr_t)c->x[3];
  int is_player = morale_unit_is_player(caster);
  int base = 1000, dtype = 1, step = 0, div = 1, cap = 100, mode = 0;
  int jp_op, power;
  char buf[48];

  morale_str_csv_int(params, 0, &base);
  morale_str_csv_int(params, 1, &dtype);
  morale_str_csv_int(params, 3, &step);
  morale_str_csv_int(params, 4, &div);
  morale_str_csv_int(params, 5, &cap);
  morale_str_csv_int(params, 6, &mode);

  jp_op = morale_damage_opcode(op, dtype);
  power = morale_scaled_value(base, step, g_morale, g_morale_max, is_player, div, cap, mode, 100, 999999);
  if (jp_op == MORALE_JP_DAMAGE_OP_HYBRID) {
    snprintf(buf, sizeof buf, "0,0,0,0,0,0,0,0,%d,%d", power, power);
  } else if (jp_op == MORALE_JP_DAMAGE_OP_MAGIC) {
    snprintf(buf, sizeof buf, "0,0,0,0,0,%d,0", power);
  } else {
    jp_op = MORALE_JP_DAMAGE_OP;
    snprintf(buf, sizeof buf, "0,0,0,0,0,0,%d,0", power);
  }

  morale_note_active();
  if (morale_mark_op(op))
    EXVKR_LOG("JP_MORALE op=%d damage dtype=%d base=%d step=%d power=%d player=%d -> jp %d (%s)", op, dtype, base,
              step, power, is_player, jp_op, buf);
  return morale_delegate_proc_str(c, p9, jp_op, buf);
}

// 1018 ("base_hp,step_hp,div,cap,mode,turns,flag") -> JP 127 ("<hp>,<turns>,1", BattleUnit::setBarrierBuff).
static int morale_do_barrier(exvkr_ctx *c, uint64_t p9, int op) {
  const void *params = (const void *)(uintptr_t)c->x[2];
  void *caster = (void *)(uintptr_t)c->x[3];
  int is_player = morale_unit_is_player(caster);
  int base_hp = 1000, step_hp = 0, div = 1, cap = 100, mode = 1, turns = 3;
  int hp;
  char buf[48];

  morale_str_csv_int(params, 0, &base_hp);
  morale_str_csv_int(params, 1, &step_hp);
  morale_str_csv_int(params, 2, &div);
  morale_str_csv_int(params, 3, &cap);
  morale_str_csv_int(params, 4, &mode);
  morale_str_csv_int(params, 5, &turns);
  turns = morale_clampi(turns, 1, 99);

  hp = morale_scaled_value(base_hp, step_hp, g_morale, g_morale_max, is_player, div, cap, mode, 100, 999999);
  snprintf(buf, sizeof buf, "%d,%d,1", hp, turns);

  morale_note_active();
  if (morale_mark_op(op))
    EXVKR_LOG("JP_MORALE op=%d barrier hp=%d turns=%d player=%d -> jp %d (%s)", op, hp, turns, is_player,
              MORALE_JP_BARRIER_OP, buf);
  return morale_delegate_proc_str(c, p9, MORALE_JP_BARRIER_OP, buf);
}

// 1003 ("0,100" / "0,20" / "0,50") -> JP 125 ("<val>,<val>", LB gauge recovery).
static int morale_do_lb_charge(exvkr_ctx *c, uint64_t p9, int op) {
  const void *params = (const void *)(uintptr_t)c->x[2];
  int p0 = 0, p1 = 0, fill;
  char buf[32];

  morale_str_csv_int(params, 0, &p0);
  morale_str_csv_int(params, 1, &p1);
  fill = morale_lb_fill_value(p0, p1);
  snprintf(buf, sizeof buf, "%d,%d", fill, fill);

  morale_note_active();
  if (morale_mark_op(op))
    EXVKR_LOG("JP_MORALE op=%d lb-charge p0=%d p1=%d -> jp %d (%s)", op, p0, p1, MORALE_JP_LB_OP, buf);
  return morale_delegate_proc_str(c, p9, MORALE_JP_LB_OP, buf);
}

// ---- hooks ------------------------------------------------------------------------------------------------
int exvkr_h_morale_battle_init(exvkr_ctx *c) {
  void *scene = (void *)(uintptr_t)c->x[1];
  int start;
  g_morale_max = MORALE_MAX_DEFAULT;
  g_morale_ex_bonus = 0;
  start = morale_clampi(g_morale_max / 2 + g_morale_ex_bonus, 0, g_morale_max);
  g_morale_pending = start;
  g_morale = start;
  g_morale_active = 0;
  g_use_count_1014 = 0;
  g_morale_delegating = 0;
  g_nlogged = 0;
  memset(g_dead_seen, 0, sizeof g_dead_seen);
  g_dead_idx = 0;
  // Detach (if still parented to MORALE_LAYER) and release any retained HUD nodes from a previous battle.
  morale_hud_clear();
  g_scene = scene;
  EXVKR_LOG("JP_MORALE init scene=%p start=%d max=%d", scene, start, g_morale_max);
  return 0;
}

int exvkr_h_morale_loop(exvkr_ctx *c) {
  void *scene = (void *)(uintptr_t)c->x[0];
  if (scene) {
    if (!g_scene) g_scene = scene;
    if (scene == g_scene && g_morale_active) morale_hud_draw(scene, 0);
  }
  return 0;
}

int exvkr_h_morale_scene_dtor(exvkr_ctx *c) {
  void *scene = (void *)(uintptr_t)c->x[0];
  if (scene && scene == g_scene) {
    morale_hud_clear();
    g_scene = NULL;
    g_morale_active = 0;
    g_morale_delegating = 0;
    EXVKR_LOG("JP_MORALE dtor scene=%p", scene);
  }
  return 0;
}

// Verified in JP 11.0.0 libgame.so: BattleParty::initTurn (0x13de850) is called at battle start
// (BattleScene::initBattle 0x161cf9c) and on every turn transition (BattleManager::changeNextTurn 0x1423d2c).
int exvkr_h_morale_init_turn(exvkr_ctx *c) {
  (void)c;
  g_morale = g_morale_pending;  // finalize pending -> displayed (clears yellow preview bar)
  g_hud_morale = -1;
  if (g_scene && g_morale_active && g_hud_mode != MORALE_HUD_NONE) morale_hud_draw(g_scene, 0);
  return 0;
}

int exvkr_h_morale_init_dead(exvkr_ctx *c) {
  void *unit = (void *)(uintptr_t)c->x[0];
  if (unit) {
    int state = *(const int *)((const char *)unit + EXVKR_NODE_OFF(0x310));
    if (state == MORALE_STATE_DEAD && !morale_dead_seen(unit)) {
      int is_player = morale_unit_is_player(unit);
      int delta = is_player ? -MORALE_KO_DELTA : MORALE_KO_DELTA;
      g_morale_pending = morale_clampi(g_morale_pending + delta, 0, g_morale_max);
      morale_dead_mark(unit);
      g_morale_active = 1;
      EXVKR_LOG("JP_MORALE ko unit=%p player=%d pending=%d", unit, is_player, g_morale_pending);
    }
  }
  return 0;
}

// BattleUnit::procCommand verified ABI (JP Android 0x13308e8; static member, no `this`):
//   w0 = target_type (1..6), w1 = opcode (process_type_id),
//   x2 = params std::string* (CSV Ha9G5sCS), x3 = caster BattleUnit*, x4 = target BattleUnit*,
//   w5 = is_check bool, w6 = bool, w7 = int,
//   [sp] = p9 std::string* (hit-frame/timing string, single 8-byte stack slot).
// Standard JP opcodes fall through (return 0) so the stub restores [sp] and the original runs with p9 intact.
int exvkr_h_morale_proc_command(exvkr_ctx *c) {
  int op = (int)c->x[1];
  int act = morale_op_action(op);
  uint64_t p9;
  if (act == MORALE_ACT_FALLTHROUGH) {
    if (morale_mark_op(op)) {
      size_t plen = 0;
      const char *pstr = exvkr_str_data((const void *)(uintptr_t)c->x[2], &plen);
      EXVKR_LOG("JP_MORALE jp-op=%d target=%d caster=%p params=%.*s", op, (int)c->x[0],
                (void *)(uintptr_t)c->x[3], (int)(plen > 48 ? 48 : plen), pstr ? pstr : "");
    }
    return 0;  // standard JP opcode: run the original (p9 stack slot intact)
  }
  p9 = c->sp ? *(const uint64_t *)(uintptr_t)c->sp : 0;  // p9 std::string* at the site's [sp]
  switch (act) {
    case MORALE_ACT_DELTA:
      return morale_do_delta(c, p9);
    case MORALE_ACT_USE_COUNT:
      g_use_count_1014++;
      if (g_use_count_1014 == 1) EXVKR_LOG("JP_MORALE 1014 use-tracking active");
      morale_note_active();
      return 1;
    case MORALE_ACT_DAMAGE:
      return morale_do_damage(c, p9, op);
    case MORALE_ACT_BARRIER:
      return morale_do_barrier(c, p9, op);
    case MORALE_ACT_LB_CHARGE:
      return morale_do_lb_charge(c, p9, op);
    case MORALE_ACT_RESONANCE_A:
    case MORALE_ACT_RESONANCE_B:
    case MORALE_ACT_TIER_BUFF:
      // JP 84 (Runic), 68 (Berserk), and 73 (skill-ID mod buff) have incompatible param layouts with GL
      // 1022/1023/1028..1030; consume safely rather than risking OOB vector reads or self-Berserk.
      morale_note_active();
      if (morale_mark_op(op)) EXVKR_LOG("JP_MORALE op=%d consumed safely (gl-only buff)", op);
      return 1;
    default:
      if (morale_mark_op(op)) EXVKR_LOG("JP_MORALE op=%d consumed (safe fallback)", op);
      return 1;
  }
}

int exvkr_h_morale_set_passive(exvkr_ctx *c) {
  int op = (int)c->x[2];
  int act = morale_passive_action(op);
  if (act == MORALE_PASS_FALLTHROUGH) return 0;  // standard JP passive: run the original
  // A GL passive on any party unit activates the native Morale HUD for this battle.
  morale_note_active();
  switch (act) {
    case MORALE_PASS_TDH:
      c->x[2] = 13;
      break;
    case MORALE_PASS_ATTR:
      c->x[2] = 40;
      break;
    case MORALE_PASS_LEADER:
      c->x[2] = 1001;
      break;
    default:
      if (morale_mark_op(op)) EXVKR_LOG("JP_MORALE passive op=%d consumed", op);
      return 1;
  }
  if (morale_mark_op(op)) EXVKR_LOG("JP_MORALE passive op=%d -> jp %d", op, (int)c->x[2]);
  exvkr_call_orig(c, morale_set_passive);
  return 1;
}

int exvkr_h_morale_check_passive(exvkr_ctx *c) {
  (void)c;
  return 0;  // run the original passive buff/check pass
}

int exvkr_h_morale_coeff_up(exvkr_ctx *c) {
  void *unit;
  // Delegated 1016/1024/1018/1003 already baked morale scaling into their JP params; suppress any extra
  // coefficient bonus when BattleCalc::calcAttack / calcMagic calls getCoefficientUp during delegation.
  if (g_morale_delegating > 0) return 0;
  // c->x[0] is `this` (BattleUnit*) on entry, but exvkr_call_orig overwrites x0 with the int return value of
  // getCoefficientUp. Save the unit pointer FIRST, then post-process the return in x0.
  unit = (void *)(uintptr_t)c->x[0];
  exvkr_call_orig(c, morale_coeff_up);  // x0 <- int result of BattleUnit::getCoefficientUp
  if (g_morale_active) {
    int is_player = morale_unit_is_player(unit);
    int bonus = morale_coeff_bonus(g_morale_active, g_morale_delegating, g_morale, g_morale_max, is_player);
    if (bonus > 0) c->x[0] = (uint64_t)(uint32_t)((int)(uint32_t)c->x[0] + bonus);
  }
  return 1;
}
