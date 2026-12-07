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
#include "morale_mst_data.h"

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
#define MORALE_LAYER           3
#define MORALE_Z               100
#define MORALE_POPUP_LAYER     34
#define MORALE_POPUP_Z         29000
#define MORALE_POPUP_MAX_NODES 64

static int g_morale;
static int g_morale_pending;
static int g_morale_max = MORALE_MAX_DEFAULT;
static int g_morale_ex_bonus;
static int g_morale_active;
static int g_use_count_1014;
// Re-entrancy suppression counter (>0 while delegating a pre-scaled morale opcode into JP BattleUnit::procCommand).
// Prevents exvkr_h_morale_coeff_up (called inside BattleCalc::calcAttack/calcMagic) from double-applying morale.
static int g_morale_delegating;
static int g_morale_stat_busy;

static void *g_scene;
static void *g_battle_mgr;
static const morale_mission_entry *g_mission;
static int g_mission_id;
static int g_ex_bonus_applied;
static int g_morale_action_busy;
#define MORALE_DESPAIR_MAX_WAIT_TICKS 180

static uint32_t g_in_rule_turn_mask;
static uint8_t g_despair_cd[8];
static uint8_t g_despair_used_mask;
static int g_despair_pending_turn;
static int g_despair_wait_ticks;
static uint8_t g_will_cd[8];

// Per-battle CoW mechanic state tables (fixed-size static arrays; zero heap alloc, reset on battle_init).
#define MORALE_MAX_UNIT_SLOTS 32
#define MORALE_MAX_USE_SLOTS  64
#define MORALE_MAX_PASS_SLOTS 64

typedef struct {
  void *unit;
  uint8_t mask;  // bit 0..7 = Fire..Dark
  int turns;
} morale_elem_abs_slot;

typedef struct {
  void *unit;
  int pct;
  int turns;
  int dispellable;
} morale_heal_red_slot;

typedef struct {
  void *unit;
  int skill_id;
  int used;
  int limit;
} morale_use_slot;

typedef struct {
  void *unit;
  int partner_id;
  int skill_id;
  int fired;
} morale_pass_10002_slot;

typedef struct {
  void *unit;
  int value;
  int turns;
  int hp_pct;
  int fired;
  char buffs_csv[64];
} morale_pass_10006_slot;

static morale_elem_abs_slot g_elem_abs[MORALE_MAX_UNIT_SLOTS];
static morale_heal_red_slot g_heal_red[MORALE_MAX_UNIT_SLOTS];
static morale_use_slot g_use_1014[MORALE_MAX_USE_SLOTS];
static morale_pass_10007_slot g_pass_10007[MORALE_MAX_PASS_SLOTS];
static int g_npass_10007;
static morale_pass_10002_slot g_pass_10002[MORALE_MAX_UNIT_SLOTS];
static int g_npass_10002;
static int g_pass_10002_pending;
static morale_pass_10006_slot g_pass_10006[MORALE_MAX_UNIT_SLOTS];
static int g_npass_10006;
static int g_pass_10006_pending;
static int g_morale_turn_seq;
static int g_morale_enemy_turn_seq;
static int g_p10007_done_tp = -1;
static int g_p10007_done_te = -1;
static int g_p10007_done_m = -1;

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

// ---- BattleUnit & Battle Engine helpers -------------------------------------------------------------------
// GL/JP store the friendly flag at BattleUnit+0x37c; isPlayerUnit() is preferred when its export resolves.
typedef int (*morale_bool_fn)(void *);
typedef void *(*morale_void0_fn)(void);
typedef void *(*morale_ptr1_fn)(void *);
typedef void *(*morale_ptr_i_fn)(void *, int);
typedef int (*morale_int_p_fn)(void *);
typedef int (*morale_int_pi_fn)(void *, int);
typedef void (*morale_void_pi_fn)(void *, int);
typedef int64_t (*morale_i64_p_fn)(void *);
typedef void (*morale_void_pi64_fn)(void *, int64_t);
typedef void (*morale_void_pp_fn)(void *, void *);
typedef void *(*morale_dict_obj_fn)(void *, long);
typedef void (*morale_set_buff_fn)(void *, int, int, const void *, int, int, int, void *);
typedef void *(*morale_add_interval_fn)(void *, int, int, int, int, int);
typedef void (*morale_sys_msg_fn)(void *, const void *, int, int, int);
typedef void (*morale_proc_cmd_fn)(int, int, const void *, void *, void *, int, int, int, const void *);
typedef void (*morale_void_p_fn)(void *);
typedef float (*morale_flt_p_fn)(void *);
typedef int (*morale_touch_obj_6f_fn)(void *, float, float, float, float, float, float);

static morale_bool_fn p_is_player;
static int g_is_player_tried;

static morale_void0_fn p_user_state_shared;
static morale_int_p_fn p_last_mission_id;
static morale_void0_fn p_last_mission_mst;
static morale_int_p_fn p_mission_area_id;

static morale_set_buff_fn p_set_buff;
static morale_ptr1_fn p_get_buff_list;
static morale_int_p_fn p_buff_count;
static morale_ptr_i_fn p_buff_get;
static morale_int_p_fn p_buff_id;
static morale_int_p_fn p_buff_get_turn;
static morale_void_pi_fn p_buff_set_turn;

static morale_ptr_i_fn p_get_interval;
static morale_add_interval_fn p_add_interval;
static morale_void_pi_fn p_dec_interval_cmd;

static morale_int_pi_fn p_dd_is_elem;
static morale_i64_p_fn p_dd_get_dmg;
static morale_void_pi64_fn p_dd_set_dmg;
static morale_ptr1_fn p_dd_get_act_unit;
static morale_void_pi64_fn p_unit_inc_hp;

static morale_int_pi_fn p_unit_elem_resist;
static morale_int_p_fn p_unit_ex_lv;
static morale_bool_fn p_unit_is_dead;
static morale_ptr1_fn p_bmgr_player_party;
static morale_ptr1_fn p_bmgr_enemy_party;
static morale_ptr_i_fn p_party_get_unit;

static morale_int_p_fn p_bmgr_now_turn;
static morale_void0_fn p_dmg_list_shared;
static morale_int_p_fn p_dmg_list_count;
static morale_void0_fn p_bish_list_shared;
static morale_int_pi_fn p_bish_list_count;
static morale_void_p_fn p_bmgr_update_state_icon;
static morale_void0_fn p_bstate_shared;
static morale_ptr1_fn p_bstate_get_mbm;
static morale_void_pi_fn p_mbm_update_status_icon;
static morale_bool_fn p_scene_touch_enable;
static morale_void_pi_fn p_play_ok_se;
static morale_touch_obj_6f_fn p_is_touch_obj_6f;
static morale_flt_p_fn p_node_get_x;
static morale_flt_p_fn p_node_get_y;

static morale_int_p_fn p_char_unit_id;
static morale_ptr1_fn p_char_unit_mst;
static morale_int_p_fn p_unit_series;
static morale_ptr1_fn p_unit_tribe;

static morale_sys_msg_fn p_scene_sys_msg;
static morale_void0_fn p_ab_mst_shared;
static morale_dict_obj_fn p_dict_obj_key;
static morale_void_pp_fn p_unit_auto_skill;
static morale_proc_cmd_fn p_proc_command;
static int g_battle_sym_tried;

static void morale_battle_resolve(void) {
  if (g_battle_sym_tried) return;
  g_battle_sym_tried = 1;
  p_user_state_shared = (morale_void0_fn)exvkr_sym("_ZN9UserState6sharedEv");
  p_last_mission_id = (morale_int_p_fn)exvkr_sym("_ZNK9UserState16getLastMissionIdEv");
  p_last_mission_mst = (morale_void0_fn)exvkr_sym("_ZN11MissionUtil17getLastMissionMstEv");
  p_mission_area_id = (morale_int_p_fn)exvkr_sym("_ZNK10MissionMst9getAreaIdEv");

  p_set_buff = (morale_set_buff_fn)exvkr_sym(
      "_ZN10BattleUnit7setBuffEiiNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEiiiPS_");
  p_get_buff_list = (morale_ptr1_fn)exvkr_sym("_ZN10BattleUnit15getUnitBuffListEv");
  p_buff_count = (morale_int_p_fn)exvkr_sym("_ZN18BattleUnitBuffList8getCountEv");
  p_buff_get = (morale_ptr_i_fn)exvkr_sym("_ZN18BattleUnitBuffList9getObjectEi");
  p_buff_id = (morale_int_p_fn)exvkr_sym("_ZN14BattleUnitBuff9getBuffIDEv");
  p_buff_get_turn = (morale_int_p_fn)exvkr_sym("_ZN14BattleUnitBuff11getRestTurnEv");
  p_buff_set_turn = (morale_void_pi_fn)exvkr_sym("_ZN14BattleUnitBuff11setRestTurnEi");

  p_get_interval = (morale_ptr_i_fn)exvkr_sym("_ZN10BattleUnit20getSkillIntervalDataEi");
  p_add_interval = (morale_add_interval_fn)exvkr_sym("_ZN10BattleUnit20addSkillIntervalDataEiiibb");
  p_dec_interval_cmd = (morale_void_pi_fn)exvkr_sym("_ZN10BattleUnit34decSkillIntervalTurnByCommnadSkillEi");

  p_dd_is_elem = (morale_int_pi_fn)exvkr_sym("_ZN10DamageData9isElementEi");
  p_dd_get_dmg = (morale_i64_p_fn)exvkr_sym("_ZN10DamageData9getDamageEv");
  p_dd_set_dmg = (morale_void_pi64_fn)exvkr_sym("_ZN10DamageData9setDamageEx");
  p_dd_get_act_unit = (morale_ptr1_fn)exvkr_sym("_ZN10DamageData13getActionUnitEv");
  p_unit_inc_hp = (morale_void_pi64_fn)exvkr_sym("_ZN10BattleUnit5incHpEx");

  p_unit_elem_resist = (morale_int_pi_fn)exvkr_sym("_ZN10BattleUnit21getTotalElementResistEi");
  p_unit_ex_lv = (morale_int_p_fn)exvkr_sym("_ZN10BattleUnit16getUnitLimitExLvEv");
  p_unit_is_dead = (morale_bool_fn)exvkr_sym("_ZN10BattleUnit11isDeadStateEv");
  p_bmgr_player_party = (morale_ptr1_fn)exvkr_sym("_ZN13BattleManager14getPlayerPartyEv");
  p_bmgr_enemy_party = (morale_ptr1_fn)exvkr_sym("_ZN13BattleManager13getEnemyPartyEv");
  p_party_get_unit = (morale_ptr_i_fn)exvkr_sym("_ZN11BattleParty13getBattleUnitEi");

  p_bmgr_now_turn = (morale_int_p_fn)exvkr_sym("_ZN13BattleManager10getNowTurnEv");
  p_dmg_list_shared = (morale_void0_fn)exvkr_sym("_ZN10DamageList6sharedEv");
  p_dmg_list_count = (morale_int_p_fn)exvkr_sym("_ZN10DamageList8getCountEv");
  p_bish_list_shared = (morale_void0_fn)exvkr_sym("_ZN16BishamonDataList6sharedEv");
  p_bish_list_count = (morale_int_pi_fn)exvkr_sym("_ZN16BishamonDataList8getCountEb");
  p_bmgr_update_state_icon = (morale_void_p_fn)exvkr_sym("_ZN13BattleManager19updateStateIconOnlyEv");
  p_bstate_shared = (morale_void0_fn)exvkr_sym("_ZN11BattleState6sharedEv");
  p_bstate_get_mbm = (morale_ptr1_fn)exvkr_sym("_ZN11BattleState23getMissionBattleManagerEv");
  p_mbm_update_status_icon = (morale_void_pi_fn)exvkr_sym("_ZN20MissionBattleManager16updateStatusIconEb");
  p_scene_touch_enable = (morale_bool_fn)exvkr_sym("_ZN11BattleScene13isTouchEnableEv");
  if (!p_scene_touch_enable) p_scene_touch_enable = (morale_bool_fn)exvkr_sym("_ZN9GameScene13isTouchEnableEv");
  p_play_ok_se = (morale_void_pi_fn)exvkr_sym("_ZN9GameScene8playOkSeEb");
  p_is_touch_obj_6f = (morale_touch_obj_6f_fn)exvkr_sym("_ZN11CommonUtils13isTouchObjectEPN7cocos2d4NodeEffffff");
  p_node_get_x = (morale_flt_p_fn)exvkr_sym("_ZNK7cocos2d4Node12getPositionXEv");
  p_node_get_y = (morale_flt_p_fn)exvkr_sym("_ZNK7cocos2d4Node12getPositionYEv");

  p_char_unit_id = (morale_int_p_fn)exvkr_sym("_ZN15BattleCharacter9getUnitIDEv");
  p_char_unit_mst = (morale_ptr1_fn)exvkr_sym("_ZN15BattleCharacter10getUnitMstEv");
  p_unit_series = (morale_int_p_fn)exvkr_sym("_ZNK7UnitMst13getUnitSeriesEv");
  p_unit_tribe = (morale_ptr1_fn)exvkr_sym("_ZNK7UnitMst8getTribeEv");

  p_scene_sys_msg = (morale_sys_msg_fn)exvkr_sym(
      "_ZN11BattleScene12setSystemMsgENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEiii");
  p_ab_mst_shared = (morale_void0_fn)exvkr_sym("_ZN14AbilityMstList6sharedEv");
  p_dict_obj_key = (morale_dict_obj_fn)exvkr_sym("_ZN7cocos2d12__Dictionary12objectForKeyEl");
  p_unit_auto_skill = (morale_void_pp_fn)exvkr_sym("_ZN10BattleUnit9autoSkillEP12SkillMstBase");
  p_proc_command = (morale_proc_cmd_fn)exvkr_sym(
      "_ZN10BattleUnit11procCommandEiiNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEPS_S7_bbiS6_");
}

static int morale_unit_is_player(void *unit) {
  if (!unit) return 1;
  if (!g_is_player_tried) {
    g_is_player_tried = 1;
    p_is_player = (morale_bool_fn)exvkr_sym("_ZN10BattleUnit12isPlayerUnitEv");
  }
  if (p_is_player) return p_is_player(unit) ? 1 : 0;
  return *(const uint8_t *)((const char *)unit + EXVKR_NODE_OFF(0x37c)) ? 1 : 0;
}

static int morale_unit_is_dead(void *unit) {
  if (!unit) return 1;
  if (p_unit_is_dead) return p_unit_is_dead(unit) ? 1 : 0;
  return *(const int *)((const char *)unit + EXVKR_NODE_OFF(0x310)) == MORALE_STATE_DEAD;
}

static void *morale_get_party(int is_player_party) {
  if (!g_battle_mgr) return NULL;
  morale_battle_resolve();
  if (is_player_party) {
    if (p_bmgr_player_party) return p_bmgr_player_party(g_battle_mgr);
    return *(void *const *)((const char *)g_battle_mgr + EXVKR_BMGR_OFF(0x310));
  }
  if (p_bmgr_enemy_party) return p_bmgr_enemy_party(g_battle_mgr);
  return *(void *const *)((const char *)g_battle_mgr + EXVKR_BMGR_OFF(0x318));
}

static void *morale_party_unit(void *party, int idx) {
  if (!party || idx < 0 || idx >= 16) return NULL;
  if (p_party_get_unit) return p_party_get_unit(party, idx);
  return NULL;
}

// Check whether a UnitMst std::vector<int> at byte offset `vec_off` (+0x1f0 role, +0x228 subcategory;
// verified identical on both Android and iOS) contains any value present in `&`-list `amp_f[0..amp_len)`.
static int morale_unit_mst_vec_matches(const void *mst, size_t vec_off, const char *amp_f, size_t amp_len) {
  const int *beg, *end;
  size_t n, i;
  if (!mst || !amp_f || amp_len == 0) return 0;
  beg = *(const int *const *)((const char *)mst + vec_off);
  end = *(const int *const *)((const char *)mst + vec_off + sizeof(void *));
  if (!beg || !end || end < beg) return 0;
  n = (size_t)(end - beg);
  if (n > 64) n = 64;
  for (i = 0; i < n; i++) {
    if (beg[i] != 0 && morale_amp_contains(amp_f, amp_len, beg[i])) return 1;
  }
  return 0;
}

static int morale_unit_mst_tribe_matches(const void *mst, const char *amp_f, size_t amp_len) {
  const void *tstr;
  const char *td;
  size_t tlen = 0;
  int i, n, v = 0;
  if (!mst || !amp_f || amp_len == 0 || !p_unit_tribe) return 0;
  tstr = p_unit_tribe((void *)mst);
  if (!tstr) return 0;
  td = exvkr_str_data(tstr, &tlen);
  if (!td || tlen == 0 || tlen > 128) return 0;
  n = morale_amp_count(td, tlen);
  for (i = 0; i < n; i++) {
    if (morale_amp_int(td, tlen, i, &v) && v != 0 && morale_amp_contains(amp_f, amp_len, v)) return 1;
  }
  return 0;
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

// Badge & Korean Will popup palette
static const uint8_t MORALE_BADGE_RDY_BORDER[3] = {80, 225, 255};
static const uint8_t MORALE_BADGE_RDY_BG[3] = {12, 62, 92};
static const uint8_t MORALE_BADGE_RDY_TXT[3] = {220, 250, 255};
static const uint8_t MORALE_BADGE_OFF_BORDER[3] = {95, 110, 130};
static const uint8_t MORALE_BADGE_OFF_BG[3] = {18, 24, 34};
static const uint8_t MORALE_BADGE_OFF_TXT[3] = {175, 185, 200};

static const uint8_t MORALE_POP_BORDER[3] = {90, 185, 235};
static const uint8_t MORALE_POP_BG[3] = {8, 20, 38};
static const uint8_t MORALE_POP_HDR_BG[3] = {16, 36, 64};
static const uint8_t MORALE_POP_CYAN[3] = {120, 240, 255};
static const uint8_t MORALE_POP_ORANGE[3] = {255, 180, 85};
static const uint8_t MORALE_POP_MUTED[3] = {160, 170, 185};
static const uint8_t MORALE_POP_ROW_RDY_BDR[3] = {75, 215, 255};
static const uint8_t MORALE_POP_ROW_RDY_BG[3] = {18, 54, 88};
static const uint8_t MORALE_POP_ROW_CD_BDR[3] = {150, 100, 50};
static const uint8_t MORALE_POP_ROW_CD_BG[3] = {28, 26, 36};
static const uint8_t MORALE_POP_ROW_LOW_BDR[3] = {70, 80, 95};
static const uint8_t MORALE_POP_ROW_LOW_BG[3] = {18, 25, 36};
static const uint8_t MORALE_POP_CLOSE_BDR[3] = {120, 155, 190};
static const uint8_t MORALE_POP_CLOSE_BG[3] = {24, 42, 68};

enum { MORALE_HUD_NONE = 0, MORALE_HUD_GL = 1, MORALE_HUD_FALLBACK = 2 };

static void *g_hud_scene;
static int g_hud_mode = MORALE_HUD_NONE;
static int g_hud_morale = -1;
static int g_hud_pending = -1;
static int g_hud_wh = -1;
static int g_hud_player_pct = -1;
static int g_hud_enemy_pct = -1;
static int g_hud_ready_cnt = -1;
static int g_hud_badge_wh = -1;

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

// Tap badge nodes on MORALE_LAYER (Ref::retain()'d, updated only when ready count or height changes).
enum { BADGE_BORDER = 0, BADGE_BG, BADGE_LBL, BADGE_NODE_COUNT };
static void *g_badge_nodes[BADGE_NODE_COUNT];

// Native Korean Will selection popup state (nodes live on MORALE_POPUP_LAYER, all Ref::retain()'d).
static int g_popup_open;
static void *g_popup_nodes[MORALE_POPUP_MAX_NODES];
static int g_popup_nnodes;
static void *g_popup_panel_node;
static void *g_popup_close_node;
static void *g_popup_row_nodes[8];
static int g_popup_row_will_idx[8];
static int g_popup_nrows;
static morale_popup_layout g_popup_layout;
static void *g_touch_owned;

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

static void morale_release_node_layer(void *layer, int layer_id, void *expected_parent, void **slot) {
  void *n = *slot;
  void *parent;
  if (!n) return;
  *slot = NULL;
  parent = p_node_parent ? p_node_parent(n) : NULL;
  if (layer && p_rm && parent && (!expected_parent || parent == expected_parent)) {
    p_rm(layer, layer_id, n);
  }
  if (p_ref_release) p_ref_release(n);
}

static void morale_release_node(void *layer, void *expected_parent, void **slot) {
  morale_release_node_layer(layer, MORALE_LAYER, expected_parent, slot);
}

static const morale_action_def *morale_get_wills(int *out_cnt) {
  if (g_mission && g_mission->will_cnt > 0) {
    int cnt = (int)g_mission->will_cnt;
    if (cnt > 8) cnt = 8;
    if (out_cnt) *out_cnt = cnt;
    return &kMoraleActions[g_mission->will_off];
  }
  if (out_cnt) *out_cnt = MORALE_DEFAULT_WILL_COUNT;
  return kMoraleDefaultWills;
}

static int morale_count_ready_wills(void) {
  int wcnt = 0, i;
  int32_t th[8];
  const morale_action_def *wills = morale_get_wills(&wcnt);
  if (!wills || wcnt <= 0 || g_morale_max <= 0) return 0;
  for (i = 0; i < wcnt; i++) th[i] = (int32_t)wills[i].threshold;
  return morale_will_ready_count(g_morale, g_morale_max, th, g_will_cd, wcnt);
}

static void morale_badge_clear(void) {
  void *layer = p_layer ? p_layer() : NULL;
  void *expected_parent = (layer && p_get_layer) ? p_get_layer(layer, MORALE_LAYER) : NULL;
  int i;
  for (i = 0; i < BADGE_NODE_COUNT; i++) morale_release_node(layer, expected_parent, &g_badge_nodes[i]);
  g_hud_ready_cnt = -1;
  g_hud_badge_wh = -1;
}

static void morale_popup_close(void) {
  void *layer = p_layer ? p_layer() : NULL;
  void *expected_parent = (layer && p_get_layer) ? p_get_layer(layer, MORALE_POPUP_LAYER) : NULL;
  int i;
  for (i = 0; i < g_popup_nnodes; i++) {
    morale_release_node_layer(layer, MORALE_POPUP_LAYER, expected_parent, &g_popup_nodes[i]);
  }
  g_popup_nnodes = 0;
  g_popup_open = 0;
  g_popup_panel_node = NULL;
  g_popup_close_node = NULL;
  g_popup_nrows = 0;
  for (i = 0; i < 8; i++) {
    g_popup_row_nodes[i] = NULL;
    g_popup_row_will_idx[i] = 0;
  }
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
  morale_popup_close();
  morale_badge_clear();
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

static int morale_badge_any_detached(void) {
  int i;
  if (!p_node_parent) return 0;
  for (i = 0; i < BADGE_NODE_COUNT; i++) {
    if (!g_badge_nodes[i] || p_node_parent(g_badge_nodes[i]) == NULL) return 1;
  }
  return 0;
}

static void morale_badge_draw(void *scene, int wh, int force) {
  int ready_cnt, detached;
  float bx, by, bw, bh;
  const uint8_t *bdr_c, *bg_c, *txt_c;
  char text[40];
  morale_str str;
  int i;

  if (!scene || wh <= 0 || !morale_fb_resolve()) return;
  ready_cnt = morale_count_ready_wills();
  detached = morale_badge_any_detached();
  if (!force && !detached && ready_cnt == g_hud_ready_cnt && wh == g_hud_badge_wh) return;

  morale_badge_clear();
  morale_badge_rect(wh, &bx, &by, &bw, &bh);
  if (ready_cnt > 0) {
    bdr_c = MORALE_BADGE_RDY_BORDER;
    bg_c = MORALE_BADGE_RDY_BG;
    txt_c = MORALE_BADGE_RDY_TXT;
    // "[사기스킬 N]"
    snprintf(text, sizeof text, "[\xEC\x82\xAC\xEA\xB8\xB0\xEC\x8A\xA4\xED\x82\xAC %d]", ready_cnt);
  } else {
    bdr_c = MORALE_BADGE_OFF_BORDER;
    bg_c = MORALE_BADGE_OFF_BG;
    txt_c = MORALE_BADGE_OFF_TXT;
    // "[사기스킬]"
    snprintf(text, sizeof text, "[\xEC\x82\xAC\xEA\xB8\xB0\xEC\x8A\xA4\xED\x82\xAC]");
  }

  g_badge_nodes[BADGE_BORDER] =
      p_rect(MORALE_LAYER, bx - 1.5f, by - 1.5f, bw + 3.0f, bh + 3.0f, bdr_c, MORALE_Z + 12, 240, 0);
  g_badge_nodes[BADGE_BG] = p_rect(MORALE_LAYER, bx, by, bw, bh, bg_c, MORALE_Z + 13, 230, 0);
  morale_str_make(&str, text);
  g_badge_nodes[BADGE_LBL] =
      p_label(scene, MORALE_LAYER, str.raw, bx + 12.0f, by + 4.0f, txt_c, 1, 16, MORALE_Z + 14);
  morale_str_free(&str);
  for (i = 0; i < BADGE_NODE_COUNT; i++) {
    if (g_badge_nodes[i]) p_ref_retain(g_badge_nodes[i]);
  }

  g_hud_ready_cnt = ready_cnt;
  g_hud_badge_wh = wh;
}

static void *morale_popup_push(void *n) {
  if (!n) return NULL;
  if (g_popup_nnodes < MORALE_POPUP_MAX_NODES) {
    if (p_ref_retain) p_ref_retain(n);
    g_popup_nodes[g_popup_nnodes++] = n;
    return n;
  }
  if (p_layer && p_rm) {
    void *layer = p_layer();
    if (layer) p_rm(layer, MORALE_POPUP_LAYER, n);
  }
  return NULL;
}

static void morale_popup_label(void *scene, const char *text, float x, float y, const uint8_t *col, int size,
                               int depth) {
  morale_str str;
  void *n;
  if (!scene || !text || !text[0] || !p_label) return;
  morale_str_make(&str, text);
  n = p_label(scene, MORALE_POPUP_LAYER, str.raw, x, y, col, 1, size, depth);
  morale_str_free(&str);
  morale_popup_push(n);
}

static void morale_popup_open(void *scene) {
  int ww, wh, wcnt = 0, nrows, r, cur_pct, passive_pct;
  int32_t th[8];
  int order[8];
  const morale_action_def *wills;
  morale_popup_layout *lay = &g_popup_layout;
  char buf[160];

  if (!scene || !morale_fb_resolve()) return;
  morale_battle_resolve();
  ww = p_ww ? p_ww() : 640;
  wh = p_wh ? p_wh() : 1136;
  if (ww <= 0) ww = 640;
  if (wh <= 0) wh = 1136;

  wills = morale_get_wills(&wcnt);
  if (!wills || wcnt <= 0) return;
  for (r = 0; r < wcnt; r++) th[r] = (int32_t)wills[r].threshold;
  nrows = morale_will_sort_indices(th, wcnt, order);
  if (nrows <= 0) return;

  morale_popup_close();
  morale_popup_compute_layout(ww, wh, nrows, lay);
  cur_pct = morale_pct(g_morale, g_morale_max);
  passive_pct = morale_passive_stat_bonus(g_morale, g_morale_max, 1);

  // Fullscreen dim mask
  morale_popup_push(p_rect(MORALE_POPUP_LAYER, 0.0f, 0.0f, (float)ww, (float)wh, MORALE_BG, MORALE_POPUP_Z, 175, 0));
  // Outer border + main panel
  morale_popup_push(p_rect(MORALE_POPUP_LAYER, lay->panel_x - 2.0f, lay->panel_y - 2.0f, lay->panel_w + 4.0f,
                           lay->panel_h + 4.0f, MORALE_POP_BORDER, MORALE_POPUP_Z + 1, 255, 0));
  g_popup_panel_node = morale_popup_push(p_rect(MORALE_POPUP_LAYER, lay->panel_x, lay->panel_y, lay->panel_w,
                                                lay->panel_h, MORALE_POP_BG, MORALE_POPUP_Z + 2, 245, 0));
  // Header band
  morale_popup_push(p_rect(MORALE_POPUP_LAYER, lay->panel_x + 2.0f, lay->panel_y + 2.0f, lay->panel_w - 4.0f,
                           lay->header_h - 4.0f, MORALE_POP_HDR_BG, MORALE_POPUP_Z + 3, 255, 0));
  // Header title: "사기 스킬 (아군 의지)"
  morale_popup_label(
      scene,
      "\xEC\x82\xAC\xEA\xB8\xB0 \xEC\x8A\xA4\xED\x82\xAC (\xEC\x95\x84\xEA\xB5\xB0 \xEC\x9D\x98\xEC\xA7\x80)",
      lay->panel_x + 18.0f, lay->panel_y + 12.0f, MORALE_TEXT, 21, MORALE_POPUP_Z + 5);
  // Header subtitle: "현재 사기: XXX%  |  패시브: 공·방·마·정 +XX%"
  snprintf(buf, sizeof buf,
           "\xED\x98\x84\xEC\x9E\xAC \xEC\x82\xAC\xEA\xB8\xB0: %d%%  |  "
           "\xED\x8C\xA8\xEC\x8B\x9C\xEB\xB8\x8C: "
           "\xEA\xB3\xB5\xC2\xB7\xEB\xB0\xA9\xC2\xB7\xEB\xA7\x88\xC2\xB7\xEC\xA0\x95 +%d%%",
           cur_pct, passive_pct);
  morale_popup_label(scene, buf, lay->panel_x + 18.0f, lay->panel_y + 44.0f,
                     (passive_pct > 0) ? MORALE_POP_CYAN : MORALE_POP_MUTED, 15, MORALE_POPUP_Z + 5);

  // Skill rows (sorted ascending by threshold)
  for (r = 0; r < nrows; r++) {
    int idx = order[r];
    const morale_action_def *act = &wills[idx];
    const morale_will_text *wt = morale_will_text_lookup(act->skill_id);
    const char *name_ko = (wt && wt->name_ko) ? wt->name_ko : "\xEC\x95\x84\xEA\xB5\xB0\xEC\x9D\x98 \xEC\x9D\x98\xEC\xA7\x80";
    const char *desc_ko = (wt && wt->desc_ko) ? wt->desc_ko : "";
    int req_pct = morale_pct((int)act->threshold, g_morale_max);
    int cd = (int)g_will_cd[idx];
    int ready = morale_will_ready(g_morale, g_morale_max, (int)act->threshold, cd);
    float ry = lay->row_y[r];
    const uint8_t *rbdr, *rbg, *title_col, *desc_col;
    char status_tag[40];

    if (ready) {
      rbdr = MORALE_POP_ROW_RDY_BDR;
      rbg = MORALE_POP_ROW_RDY_BG;
      title_col = MORALE_POP_CYAN;
      desc_col = MORALE_TEXT;
      // "[발동가능]"
      snprintf(status_tag, sizeof status_tag, "[\xEB\xB0\x9C\xEB\x8F\x99\xEA\xB0\x80\xEB\x8A\xA5]");
    } else if (cd > 0) {
      rbdr = MORALE_POP_ROW_CD_BDR;
      rbg = MORALE_POP_ROW_CD_BG;
      title_col = MORALE_POP_ORANGE;
      desc_col = MORALE_POP_MUTED;
      // "[쿨다운 N턴]"
      snprintf(status_tag, sizeof status_tag, "[\xEC\xBF\xA8\xEB\x8B\xA4\xEC\x9A\xB4 %d\xED\x84\xB4]", cd);
    } else {
      rbdr = MORALE_POP_ROW_LOW_BDR;
      rbg = MORALE_POP_ROW_LOW_BG;
      title_col = MORALE_POP_MUTED;
      desc_col = MORALE_POP_MUTED;
      // "[사기부족 XX%]"
      snprintf(status_tag, sizeof status_tag, "[\xEC\x82\xAC\xEA\xB8\xB0\xEB\xB6\x80\xEC\xA1\xB1 %d%%]", req_pct);
    }

    morale_popup_push(p_rect(MORALE_POPUP_LAYER, lay->row_x - 1.0f, ry - 1.0f, lay->row_w + 2.0f, lay->row_h + 2.0f,
                             rbdr, MORALE_POPUP_Z + 4, 255, 0));
    g_popup_row_nodes[r] = morale_popup_push(
        p_rect(MORALE_POPUP_LAYER, lay->row_x, ry, lay->row_w, lay->row_h, rbg, MORALE_POPUP_Z + 5, 255, 0));
    g_popup_row_will_idx[r] = idx;

    // Line 1: "[status] <name_ko> (필요 XX% · 쿨 N턴)"
    snprintf(buf, sizeof buf, "%s %s (\xED\x95\x84\xEC\x9A\x94 %d%% \xC2\xB7 \xEC\xBF\xA8 %d\xED\x84\xB4)",
             status_tag, name_ko, req_pct, (int)act->cooldown);
    morale_popup_label(scene, buf, lay->row_x + 12.0f, ry + 10.0f, title_col, 16, MORALE_POPUP_Z + 7);
    // Line 2: 1-line Korean effect description
    morale_popup_label(scene, desc_ko, lay->row_x + 12.0f, ry + 40.0f, desc_col, 15, MORALE_POPUP_Z + 7);
  }
  g_popup_nrows = nrows;

  // Footer "[ 닫기 ]" button
  morale_popup_push(p_rect(MORALE_POPUP_LAYER, lay->close_x - 1.5f, lay->close_y - 1.5f, lay->close_w + 3.0f,
                           lay->close_h + 3.0f, MORALE_POP_CLOSE_BDR, MORALE_POPUP_Z + 4, 255, 0));
  g_popup_close_node = morale_popup_push(p_rect(MORALE_POPUP_LAYER, lay->close_x, lay->close_y, lay->close_w,
                                                lay->close_h, MORALE_POP_CLOSE_BG, MORALE_POPUP_Z + 5, 255, 0));
  // "[ 닫기 ]"
  morale_popup_label(scene, "[ \xEB\x8B\xAB\xEA\xB8\xB0 ]", lay->close_x + 54.0f, lay->close_y + 8.0f, MORALE_TEXT, 18,
                     MORALE_POPUP_Z + 7);

  g_popup_open = 1;
  EXVKR_LOG("JP_MORALE popup open rows=%d morale=%d%% passive=+%d%%", nrows, cur_pct, passive_pct);
}

static void morale_hud_draw(void *scene, int force) {
  int wh, detached = 0, bar_dirty;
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
  bar_dirty = force || detached || g_hud_mode == MORALE_HUD_NONE || g_hud_scene != scene || g_hud_morale != g_morale ||
              g_hud_pending != g_morale_pending || g_hud_wh != wh;
  if (bar_dirty) {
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

  morale_badge_draw(scene, wh, force || bar_dirty);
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

static void morale_note_active(void) {
  if (g_mission) g_morale_active = 1;
}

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

// ---- CoW per-unit tracking helpers (1017 absorb, 1019 heal reduction, 1014 use limits) --------------------
static void morale_elem_abs_set(void *unit, uint8_t mask, int turns) {
  int i, free_idx = -1;
  if (!unit || mask == 0 || turns <= 0) return;
  for (i = 0; i < MORALE_MAX_UNIT_SLOTS; i++) {
    if (g_elem_abs[i].unit == unit) {
      g_elem_abs[i].mask |= mask;
      if (turns > g_elem_abs[i].turns) g_elem_abs[i].turns = turns;
      return;
    }
    if (free_idx < 0 && (!g_elem_abs[i].unit || g_elem_abs[i].turns <= 0)) free_idx = i;
  }
  if (free_idx >= 0) {
    g_elem_abs[free_idx].unit = unit;
    g_elem_abs[free_idx].mask = mask;
    g_elem_abs[free_idx].turns = turns;
  }
}

static uint8_t morale_elem_abs_get(void *unit) {
  int i;
  if (!unit) return 0;
  for (i = 0; i < MORALE_MAX_UNIT_SLOTS; i++) {
    if (g_elem_abs[i].unit == unit && g_elem_abs[i].turns > 0) return g_elem_abs[i].mask;
  }
  return 0;
}

static void morale_heal_red_set(void *unit, int pct, int turns, int dispellable) {
  int i, free_idx = -1;
  if (!unit || pct <= 0 || turns <= 0) return;
  for (i = 0; i < MORALE_MAX_UNIT_SLOTS; i++) {
    if (g_heal_red[i].unit == unit) {
      g_heal_red[i].pct = pct;
      g_heal_red[i].turns = turns;
      g_heal_red[i].dispellable = dispellable;
      return;
    }
    if (free_idx < 0 && (!g_heal_red[i].unit || g_heal_red[i].turns <= 0)) free_idx = i;
  }
  if (free_idx >= 0) {
    g_heal_red[free_idx].unit = unit;
    g_heal_red[free_idx].pct = pct;
    g_heal_red[free_idx].turns = turns;
    g_heal_red[free_idx].dispellable = dispellable;
  }
}

static int morale_heal_red_get(void *unit) {
  int i;
  if (!unit) return 0;
  for (i = 0; i < MORALE_MAX_UNIT_SLOTS; i++) {
    if (g_heal_red[i].unit == unit && g_heal_red[i].turns > 0) return g_heal_red[i].pct;
  }
  return 0;
}

static void morale_heal_red_dispel(void *unit) {
  int i;
  if (!unit) return;
  for (i = 0; i < MORALE_MAX_UNIT_SLOTS; i++) {
    if (g_heal_red[i].unit == unit && g_heal_red[i].turns > 0 && g_heal_red[i].dispellable) {
      g_heal_red[i].turns = 0;
      g_heal_red[i].pct = 0;
    }
  }
}

static void morale_tick_unit_effects(int is_player_turn) {
  int i;
  for (i = 0; i < MORALE_MAX_UNIT_SLOTS; i++) {
    if (g_elem_abs[i].unit && g_elem_abs[i].turns > 0 &&
        morale_unit_is_player(g_elem_abs[i].unit) == is_player_turn) {
      g_elem_abs[i].turns--;
      if (g_elem_abs[i].turns <= 0) g_elem_abs[i].mask = 0;
    }
    if (g_heal_red[i].unit && g_heal_red[i].turns > 0 &&
        morale_unit_is_player(g_heal_red[i].unit) == is_player_turn) {
      g_heal_red[i].turns--;
      if (g_heal_red[i].turns <= 0) g_heal_red[i].pct = 0;
    }
  }
}

static void morale_show_banner(const char *utf8_msg) {
  morale_str ms;
  if (!g_scene || !utf8_msg || !utf8_msg[0]) return;
  morale_battle_resolve();
  if (!p_scene_sys_msg) return;
  morale_str_make(&ms, utf8_msg);
  p_scene_sys_msg(g_scene, ms.raw, 0, 90, 60);
  morale_str_free(&ms);
}

// Execute one Morale Action step against `tu`, matching GL 9.0.0 BattleUnit::procMoraleBarSkill (@ 0x1c15994):
//   orig_procCommand(1, op, params, tu, tu, 0, 0, party_idx, safe_p9)
// Passes `tu` as BOTH caster (x3) and target (x4) so same-side checks (e.g. op 35 vfunc 0x8d0) and self-buffs
// succeed identically to GL, preserves/clears tu->m_pExecSkill (+0x360 Android / +0x318 iOS), supplies a valid
// 4-field hit-frame p9 ("0:100:0:0"), and routes standard JP opcodes (< 200) directly to the original trampoline
// while GL-only opcodes (e.g. 1019) execute via our hooked procCommand entry (which runs our handler then falls
// through to JP's default epilogue).
static void morale_exec_step_on_unit(const morale_skill_step *st, void *tu, int party_idx, const void *par_raw,
                                     const void *safe_p9_raw) {
  morale_proc_cmd_fn fn = p_proc_command;
  void **exec_slot;
  void *saved_exec;
  int op;
  if (!st || !tu) return;
  op = (int)st->op;
  if (!morale_is_gl_active_op(op)) {
    if (op == 59) morale_heal_red_dispel(tu);
#if defined(EXVKR_ORIG_morale_proc_command)
    if (EXVKR_ORIG_morale_proc_command != 0) {
      fn = (morale_proc_cmd_fn)exvkr_orig_fn(morale_proc_command);
    }
#endif
  }
  if (!fn) return;
  exec_slot = (void **)((char *)tu + EXVKR_NODE_OFF(0x360));
  saved_exec = *exec_slot;
  *exec_slot = NULL;
  fn(1, op, par_raw, tu, tu, 0, 0, party_idx, safe_p9_raw);
  *exec_slot = saved_exec;
}

// Execute a Morale Action skill (Enemy Despair or Player Will) via native BattleUnit::procCommand,
// then refresh overhead + bottom unit-card status icons immediately after execution.
static int morale_exec_action_skill(int32_t skill_id, void *caster, int caster_is_player) {
  const morale_action_skill *sk;
  morale_str safe_p9, par_s;
  uint8_t si;
  int i;
  if (!caster || g_morale_action_busy) return 0;
  morale_battle_resolve();
  if (!p_proc_command) return 0;
  sk = morale_action_skill_lookup(skill_id);
  if (!sk || sk->step_cnt == 0) return 0;

  g_morale_action_busy = 1;
  morale_str_make(&safe_p9, MORALE_SAFE_P9_STR);
  for (si = 0; si < sk->step_cnt; si++) {
    const morale_skill_step *st = &kMoraleSkillSteps[sk->step_off + si];
    void *tparty = NULL;
    morale_str_make(&par_s, st->params);
    if (st->target_type == 3) {
      morale_exec_step_on_unit(st, caster, 0, par_s.raw, safe_p9.raw);
    } else {
      // target_type==1: opposing party; target_type==2 (or other): caster's own party.
      int target_player = (st->target_type == 1) ? !caster_is_player : caster_is_player;
      tparty = morale_get_party(target_player);
      for (i = 0; i < 10; i++) {
        void *tu = morale_party_unit(tparty, i);
        if (!tu) break;
        if (morale_unit_is_dead(tu)) continue;
        morale_exec_step_on_unit(st, tu, i, par_s.raw, safe_p9.raw);
      }
    }
    morale_str_free(&par_s);
  }
  morale_str_free(&safe_p9);
  g_morale_action_busy = 0;

  // Immediately refresh battlefield state icons & bottom status icons.
  if (g_battle_mgr && p_bmgr_update_state_icon) p_bmgr_update_state_icon(g_battle_mgr);
  if (p_bstate_shared && p_bstate_get_mbm && p_mbm_update_status_icon) {
    void *bs = p_bstate_shared();
    void *mbm = bs ? p_bstate_get_mbm(bs) : NULL;
    if (mbm) p_mbm_update_status_icon(mbm, 1);
  }
  return 1;
}

static void morale_apply_party_ex_bonus(void) {
  void *pparty;
  int i, total_ex = 0, ex_only, delta;
  if (!g_mission || g_ex_bonus_applied) return;
  morale_battle_resolve();
  pparty = morale_get_party(1);
  if (!pparty || !morale_party_unit(pparty, 0)) return;  // wait until party units are spawned
  if (p_unit_ex_lv) {
    for (i = 0; i < 6; i++) {
      void *u = morale_party_unit(pparty, i);
      int ex;
      if (!u) break;
      ex = p_unit_ex_lv(u);
      if (ex > 0 && ex <= 3) total_ex += ex;
    }
  }
  ex_only = morale_calc_before_battle_bonus(g_mission, total_ex) - (int)g_mission->init_offset;
  delta = ex_only;
  g_morale_ex_bonus = ex_only;
  g_ex_bonus_applied = 1;
  if (delta != 0) {
    g_morale = morale_clampi(g_morale + delta, 0, g_morale_max);
    g_morale_pending = morale_clampi(g_morale_pending + delta, 0, g_morale_max);
    g_hud_morale = -1;
    g_hud_pending = -1;
  }
  EXVKR_LOG("JP_MORALE ex-bonus mission=%d total_ex=%d ex_bonus=%d init_off=%d cur=%d/%d", g_mission_id, total_ex,
            ex_only, (int)g_mission->init_offset, g_morale, g_morale_max);
}

// Evaluate F_MORALE_IN_BATTLE_RULE_MST (types 1, 2, 3, 4) with per-turn dedup bitmask.
static void morale_eval_in_battle_rules(uint8_t rtype, int cond_val, int caster_is_player) {
  uint8_t i;
  if (!g_mission || !g_morale_active || g_morale_action_busy) return;
  for (i = 0; i < g_mission->in_rule_cnt && i < 32; i++) {
    const morale_in_rule *r = &kMoraleInRules[kMoraleMissionRuleIdx[g_mission->in_rule_off + i]];
    uint32_t bit = 1u << i;
    int delta;
    if (r->type != rtype) continue;
    if (g_in_rule_turn_mask & bit) continue;
    if (r->side == 2 && !caster_is_player) continue;
    if (r->side == 1 && rtype != 5 && !caster_is_player) continue;
    if (!morale_rule_matches_cond(r, cond_val)) continue;
    delta = caster_is_player ? (int)r->value : -(int)r->value;
    g_morale_pending = morale_clampi(g_morale_pending + delta, 0, g_morale_max);
    g_hud_pending = -1;
    g_in_rule_turn_mask |= bit;
  }
}

// Map standard JP procCommand opcodes to representative buffId for F_MORALE_IN_BATTLE_RULE_MST type 2.
static int morale_jp_op_to_rule_buff_id(int op) {
  switch (op) {
    case 3:
      return 1;  // ATK/DEF/MAG/SPR buff (1..4)
    case 24:
      return 5;  // ATK/DEF/MAG/SPR break (5..8)
    case 18:
    case 101:
      return 11;  // damage mitigation
    case 7:
      return 12;  // ailment resist (12..19)
    case 33:
      return 23;  // elemental resist (23..30)
    case 34:
    case 35:
      return 32;  // elemental imperil (31..38)
    case 89:
      return 95;  // stat break resist (95..98)
    default:
      return 0;
  }
}

// Check if a unit matches op 1015 conditional filters (p2=roles, p3=series, p4=tribes, p6=is_or).
static int morale_unit_matches_1015(void *unit, const char *p2, size_t l2, const char *p3, size_t l3, const char *p4,
                                    size_t l4, int is_or) {
  int need_r = morale_amp_has_nonzero(p2, l2);
  int need_s = morale_amp_has_nonzero(p3, l3);
  int need_t = morale_amp_has_nonzero(p4, l4);
  int match_r = 0, match_s = 0, match_t = 0;
  void *mst = NULL;
  if (!unit || morale_unit_is_dead(unit)) return 0;
  if (!need_r && !need_s && !need_t) return 1;
  if (morale_unit_is_player(unit) && p_char_unit_mst) mst = p_char_unit_mst(unit);
  if (!mst) return 0;
  if (need_r) match_r = morale_unit_mst_vec_matches(mst, 0x1f0, p2, l2);
  if (need_s && p_unit_series) match_s = morale_amp_contains(p3, l3, p_unit_series(mst));
  if (need_t) match_t = morale_unit_mst_tribe_matches(mst, p4, l4);
  if (is_or) return (need_r && match_r) || (need_s && match_s) || (need_t && match_t);
  return (!need_r || match_r) && (!need_s || match_s) && (!need_t || match_t);
}

// 1015 (Phase 0 fix + conditional p1..p6):
// Verified GL 9.0.0 (0x1b9f13c..0x1ba13e0, DamageData::update 0x1b2d2bc):
//   * target == caster guard prevents multi-target AoE skills from applying morale delta N times.
//   * total_delta = p0 + match_count * p1 (scoped by p5: 0=both, 1=player, 2=enemy; p6: 0=AND, 1=OR).
//   * Player caster: pending += total_delta; Enemy caster: pending -= total_delta (clamped 0..g_morale_max).
static int morale_do_delta(exvkr_ctx *c, uint64_t p9) {
  const void *params = (const void *)(uintptr_t)c->x[2];
  void *caster = (void *)(uintptr_t)c->x[3];
  void *target = (void *)(uintptr_t)c->x[4];
  size_t len = 0;
  const char *s = params ? exvkr_str_data(params, &len) : NULL;
  int p0 = 0, p1 = 0, p5 = 0, p6 = 0, is_player, match_cnt = 0;

  if (!g_morale_active) return 1;  // non-CoW: 1015 morale delta is a clean no-op
  if (caster && target && target != caster) return 1;  // GL target == caster guard
  if (!s || len == 0 || len > 4096) {
    s = p9 ? exvkr_str_data((const void *)(uintptr_t)p9, &len) : NULL;
  }
  if (!s || len == 0 || !morale_csv_int(s, len, 0, &p0)) {
    p0 = MORALE_DEFAULT_DELTA;
  } else {
    morale_csv_int(s, len, 1, &p1);
    morale_csv_int(s, len, 5, &p5);
    morale_csv_int(s, len, 6, &p6);
  }

  morale_battle_resolve();
  if (p1 != 0 && s && len > 0) {
    const char *f2 = NULL, *f3 = NULL, *f4 = NULL;
    size_t l2 = 0, l3 = 0, l4 = 0;
    int side, i;
    morale_csv_field(s, len, 2, &f2, &l2);
    morale_csv_field(s, len, 3, &f3, &l3);
    morale_csv_field(s, len, 4, &f4, &l4);
    for (side = 0; side < 2; side++) {
      int check_player = (side == 0);
      void *party;
      if (p5 == 1 && !check_player) continue;
      if (p5 == 2 && check_player) continue;
      party = morale_get_party(check_player);
      for (i = 0; i < 10; i++) {
        void *u = morale_party_unit(party, i);
        if (!u) break;
        if (morale_unit_matches_1015(u, f2, l2, f3, l3, f4, l4, p6 != 0)) match_cnt++;
      }
    }
  }

  is_player = morale_unit_is_player(caster);
  g_morale_pending = morale_apply_delta(g_morale_pending, g_morale_max, is_player, p0, p1, match_cnt);
  g_hud_pending = -1;
  morale_note_active();
  EXVKR_LOG("JP_MORALE 1015 player=%d p0=%d p1=%d cnt=%d cur=%d pending=%d/%d (%d%%->%d%%)", is_player, p0, p1,
            match_cnt, g_morale, g_morale_pending, g_morale_max, morale_pct(g_morale, g_morale_max),
            morale_pct(g_morale_pending, g_morale_max));
  if (g_scene && g_hud_mode != MORALE_HUD_NONE) morale_hud_draw(g_scene, 0);
  return 1;
}

// 1014: per-battle use limit enforcement ("skill_id,cmd_type,max_uses,alt_uses,...").
// Tracks uses per (caster, skill_id); once used >= limit, locks the skill via BattleUnit::addSkillIntervalData.
static int morale_do_use_count(exvkr_ctx *c) {
  const void *params = (const void *)(uintptr_t)c->x[2];
  void *caster = (void *)(uintptr_t)c->x[3];
  void *target = (void *)(uintptr_t)c->x[4];
  size_t len = 0;
  const char *s = params ? exvkr_str_data(params, &len) : NULL;
  int skill_id = 0, p2 = 0, p3 = 0, limit, i, slot = -1;

  if (caster && target && target != caster) return 1;
  g_use_count_1014++;
  morale_note_active();
  if (!s || len == 0 || !morale_csv_int(s, len, 0, &skill_id) || skill_id <= 0) return 1;
  morale_csv_int(s, len, 2, &p2);
  morale_csv_int(s, len, 3, &p3);
  limit = (p2 > 0) ? p2 : (p3 > 0 ? p3 : 1);

  for (i = 0; i < MORALE_MAX_USE_SLOTS; i++) {
    if (g_use_1014[i].unit == caster && g_use_1014[i].skill_id == skill_id) {
      slot = i;
      break;
    }
    if (slot < 0 && !g_use_1014[i].unit) slot = i;
  }
  if (slot >= 0) {
    if (!g_use_1014[slot].unit) {
      g_use_1014[slot].unit = caster;
      g_use_1014[slot].skill_id = skill_id;
      g_use_1014[slot].used = 0;
      g_use_1014[slot].limit = limit;
    }
    g_use_1014[slot].used++;
    if (g_use_1014[slot].used >= g_use_1014[slot].limit) {
      morale_battle_resolve();
      if (caster && p_add_interval) p_add_interval(caster, skill_id, 999, 999, 1, 0);
      EXVKR_LOG("JP_MORALE 1014 locked skill=%d unit=%p (%d/%d)", skill_id, caster, g_use_1014[slot].used,
                g_use_1014[slot].limit);
    }
  }
  return 1;
}

// 1017: 10-param elemental damage -> HP absorb ("fire,ice,ltg,wat,wnd,ear,lgt,drk,turns,stack").
static int morale_do_elem_absorb(exvkr_ctx *c) {
  const void *params = (const void *)(uintptr_t)c->x[2];
  void *target = (void *)(uintptr_t)c->x[4];
  size_t len = 0;
  const char *s = params ? exvkr_str_data(params, &len) : NULL;
  uint8_t mask = 0;
  int turns = 1;
  if (!target || !s || !morale_parse_1017(s, len, &mask, &turns)) return 1;
  morale_elem_abs_set(target, mask, turns);
  morale_note_active();
  if (morale_mark_op(1017))
    EXVKR_LOG("JP_MORALE 1017 absorb unit=%p mask=0x%02x turns=%d", target, (unsigned)mask, turns);
  return 1;
}

// 1019: 4-param healing reduction ("pct,dispellable,turns,stack").
static int morale_do_heal_reduce(exvkr_ctx *c) {
  const void *params = (const void *)(uintptr_t)c->x[2];
  void *target = (void *)(uintptr_t)c->x[4];
  size_t len = 0;
  const char *s = params ? exvkr_str_data(params, &len) : NULL;
  int pct = 0, disp = 0, turns = 1, stack = 1;
  if (!target || !s || !morale_parse_1019(s, len, &pct, &disp, &turns, &stack)) return 1;
  morale_heal_red_set(target, pct, turns, disp);
  morale_note_active();
  if (morale_mark_op(1019))
    EXVKR_LOG("JP_MORALE 1019 heal-reduce unit=%p pct=%d%% disp=%d turns=%d", target, pct, disp, turns);
  return 1;
}

// 1021: 8-param active buff / skill cooldown turn modification ("dir,base_turns,kind,ids,step,div,cap,mode").
static int morale_do_turn_mod(exvkr_ctx *c) {
  const void *params = (const void *)(uintptr_t)c->x[2];
  void *caster = (void *)(uintptr_t)c->x[3];
  void *target = (void *)(uintptr_t)c->x[4];
  size_t len = 0, l3 = 0;
  const char *s = params ? exvkr_str_data(params, &len) : NULL;
  const char *f3 = NULL;
  int dir = 0, turns = 0, kind = 0, is_player, has_ids, i;

  if (!target || !s || len == 0) return 1;
  is_player = morale_unit_is_player(caster);
  if (!morale_parse_1021(s, len, g_morale, g_morale_active ? g_morale_max : 0, is_player, &dir, &turns, &kind))
    return 1;
  morale_note_active();
  if (turns <= 0) return 1;

  morale_csv_field(s, len, 3, &f3, &l3);
  has_ids = morale_amp_has_nonzero(f3, l3);
  morale_battle_resolve();

  if (kind == 1) {
    // Active buff/debuff remaining turn adjustment
    if (p_get_buff_list && p_buff_count && p_buff_get && p_buff_id && p_buff_get_turn && p_buff_set_turn) {
      void *bl = p_get_buff_list(target);
      if (bl) {
        int cnt = p_buff_count(bl);
        if (cnt > 256) cnt = 256;
        for (i = 0; i < cnt; i++) {
          void *b = p_buff_get(bl, i);
          int bid, cur, nxt;
          if (!b) continue;
          bid = p_buff_id(b);
          if (has_ids && !morale_amp_contains(f3, l3, bid)) continue;
          cur = p_buff_get_turn(b);
          if (cur <= 0 || cur >= 9000) continue;
          nxt = dir ? (cur - turns) : (cur + turns);
          if (nxt < 0) nxt = 0;
          if (nxt > 99) nxt = 99;
          p_buff_set_turn(b, nxt);
        }
      }
    }
    // Sync our tracked 1019 (buffId 5009) and 1017 (buffId 5001..5008) entries when referenced.
    if (!has_ids || morale_amp_contains(f3, l3, 5009)) {
      for (i = 0; i < MORALE_MAX_UNIT_SLOTS; i++) {
        if (g_heal_red[i].unit == target && g_heal_red[i].turns > 0) {
          int nxt = dir ? (g_heal_red[i].turns - turns) : (g_heal_red[i].turns + turns);
          g_heal_red[i].turns = morale_clampi(nxt, 0, 99);
          if (g_heal_red[i].turns == 0) g_heal_red[i].pct = 0;
        }
      }
    }
    for (i = 5001; i <= 5008; i++) {
      if (!has_ids || morale_amp_contains(f3, l3, i)) {
        int j;
        for (j = 0; j < MORALE_MAX_UNIT_SLOTS; j++) {
          if (g_elem_abs[j].unit == target && g_elem_abs[j].turns > 0) {
            int nxt = dir ? (g_elem_abs[j].turns - turns) : (g_elem_abs[j].turns + turns);
            g_elem_abs[j].turns = morale_clampi(nxt, 0, 99);
            if (g_elem_abs[j].turns == 0) g_elem_abs[j].mask = 0;
          }
        }
        break;
      }
    }
  } else {
    // Skill cooldown (interval) adjustment
    if (!has_ids) {
      if (dir == 1 && p_dec_interval_cmd) p_dec_interval_cmd(target, turns);
    } else if (p_get_interval) {
      int nids = morale_amp_count(f3, l3);
      for (i = 0; i < nids; i++) {
        int sid = 0;
        void *iv;
        if (!morale_amp_int(f3, l3, i, &sid) || sid <= 0) continue;
        iv = p_get_interval(target, sid);
        if (iv) {
          // Verified on both Android (0x136322c/0x13631f8) & iOS (0x10057b970/0x10057b988):
          // SkillIntervalData::getRestTurn = vtable+0x20, setRestTurn = vtable+0x28.
          void **vt = *(void ***)iv;
          if (vt && vt[4] && vt[5]) {
            int cur = ((morale_int_p_fn)vt[4])(iv);
            int nxt = dir ? (cur - turns) : (cur + turns);
            if (nxt < 0) nxt = 0;
            if (nxt > 99) nxt = 99;
            ((morale_void_pi_fn)vt[5])(iv, nxt);
          }
        }
      }
    }
  }
  if (morale_mark_op(1021))
    EXVKR_LOG("JP_MORALE 1021 unit=%p dir=%d turns=%d kind=%d", target, dir, turns, kind);
  return 1;
}

// 1027: 11-param conditional skill unlock (GL 0x1ba3ba0 -> JP native setBuff(203, 1, str, p2, p9, p10+i, nullptr)).
static int morale_do_cond_unlock(exvkr_ctx *c) {
  const void *params = (const void *)(uintptr_t)c->x[2];
  void *target = (void *)(uintptr_t)c->x[4];
  size_t len = 0;
  const char *s = params ? exvkr_str_data(params, &len) : NULL;
  const char *f0 = NULL, *f1 = NULL, *f4 = NULL, *f5 = NULL, *f6 = NULL, *f7 = NULL, *f8 = NULL;
  size_t l0 = 0, l1 = 0, l4 = 0, l5 = 0, l6 = 0, l7 = 0, l8 = 0;
  int turns = 1, mode_p3 = 0, stack_p9 = 1, src_p10 = 0;
  int n0, n1, n, i;

  if (!target || morale_unit_is_dead(target) || !s || morale_csv_count(s, len) < 11) return 1;
  morale_note_active();
  morale_battle_resolve();
  if (!p_set_buff) return 1;

  morale_csv_field(s, len, 0, &f0, &l0);
  morale_csv_field(s, len, 1, &f1, &l1);
  morale_csv_int(s, len, 2, &turns);
  morale_csv_int(s, len, 3, &mode_p3);
  morale_csv_field(s, len, 4, &f4, &l4);
  morale_csv_field(s, len, 5, &f5, &l5);
  morale_csv_field(s, len, 6, &f6, &l6);
  morale_csv_field(s, len, 7, &f7, &l7);
  morale_csv_field(s, len, 8, &f8, &l8);
  morale_csv_int(s, len, 9, &stack_p9);
  morale_csv_int(s, len, 10, &src_p10);
  turns = morale_clampi(turns, 1, 99);

  // Target filter (p4 inc roles, p5 inc subcats, p6 exc subcats, p7 inc unit/series, p8 exc unit/series).
  {
    int need_f4 = morale_amp_has_nonzero(f4, l4);
    int need_f5 = morale_amp_has_nonzero(f5, l5);
    int need_f6 = morale_amp_has_nonzero(f6, l6);
    int need_f7 = morale_amp_has_nonzero(f7, l7);
    int need_f8 = morale_amp_has_nonzero(f8, l8);
    if (need_f4 || need_f5 || need_f6 || need_f7 || need_f8) {
      void *mst = NULL;
      int uid = 0, ser = 0;
      if (!morale_unit_is_player(target)) return 1;
      if (p_char_unit_mst) mst = p_char_unit_mst(target);
      if (!mst) return 1;
      if (p_char_unit_id) uid = p_char_unit_id(target);
      if (p_unit_series) ser = p_unit_series(mst);
      if (need_f4 && !morale_unit_mst_vec_matches(mst, 0x1f0, f4, l4)) return 1;
      if (need_f5 && !morale_unit_mst_vec_matches(mst, 0x228, f5, l5)) return 1;
      if (need_f6 && morale_unit_mst_vec_matches(mst, 0x228, f6, l6)) return 1;
      if (need_f7 && !morale_amp_contains(f7, l7, uid) && !morale_amp_contains(f7, l7, ser)) return 1;
      if (need_f8 && (morale_amp_contains(f8, l8, uid) || morale_amp_contains(f8, l8, ser))) return 1;
    }
  }

  n0 = morale_amp_count(f0, l0);
  n1 = morale_amp_count(f1, l1);
  n = (n0 < n1) ? n0 : n1;
  for (i = 0; i < n; i++) {
    int cmd_t = 2, sid = 0;
    char buf[48];
    morale_str ms;
    if (!morale_amp_int(f0, l0, i, &cmd_t) || !morale_amp_int(f1, l1, i, &sid) || sid <= 0) continue;
    if (!morale_format_1027_unlock(buf, sizeof buf, mode_p3, cmd_t, sid, turns)) continue;
    morale_str_make(&ms, buf);
    p_set_buff(target, 203, 1, ms.raw, turns, stack_p9, src_p10 + i, NULL);
    morale_str_free(&ms);
  }
  if (morale_mark_op(1027))
    EXVKR_LOG("JP_MORALE 1027 unlock unit=%p count=%d turns=%d src=%d", target, n, turns, src_p10);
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
  power = morale_scaled_value(base, step, g_morale, g_morale_active ? g_morale_max : 0, is_player, div, cap, mode, 100,
                              999999);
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

  hp = morale_scaled_value(base_hp, step_hp, g_morale, g_morale_active ? g_morale_max : 0, is_player, div, cap, mode,
                           100, 999999);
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

// ---- passive 10007 / 10002 / 10006 evaluation -------------------------------------------------------------
static void morale_eval_unit_passives(void *unit) {
  int i, is_player, turn_seq;
  if (!unit || morale_unit_is_dead(unit)) return;
  morale_battle_resolve();
  is_player = morale_unit_is_player(unit);
  turn_seq = is_player ? g_morale_turn_seq : g_morale_enemy_turn_seq;

  // 10007: morale % threshold skill unlock -> JP native setBuff(203, 1, "0,2,<skill>,1", 1, 1, src, nullptr)
  // Guarded per-slot by applied_turn == turn_seq so 60~120Hz BattleUnit::checkPassiveBuff never spams setBuff.
  if (g_morale_active && p_set_buff && g_npass_10007 > 0 &&
      (g_p10007_done_tp != g_morale_turn_seq || g_p10007_done_te != g_morale_enemy_turn_seq ||
       g_p10007_done_m != g_morale)) {
    int all_done = 1;
    for (i = 0; i < g_npass_10007; i++) {
      morale_pass_10007_slot *p = &g_pass_10007[i];
      int slot_turn;
      if (p->unit == unit) {
        if (morale_pass_10007_try_trigger(p, turn_seq, g_morale, g_morale_max, is_player)) {
          char buf[48];
          morale_str ms;
          if (morale_format_1027_unlock(buf, sizeof buf, 0, 2, p->skill_id, 1)) {
            morale_str_make(&ms, buf);
            p_set_buff(unit, 203, 1, ms.raw, 1, 1, 10007000 + i, NULL);
            morale_str_free(&ms);
          }
        }
      }
      if (morale_unit_is_dead(p->unit)) continue;
      slot_turn = morale_unit_is_player(p->unit) ? g_morale_turn_seq : g_morale_enemy_turn_seq;
      if (!morale_pass_10007_slot_settled(p, slot_turn, g_morale, 0)) {
        all_done = 0;
      }
    }
    if (all_done) {
      g_p10007_done_tp = g_morale_turn_seq;
      g_p10007_done_te = g_morale_enemy_turn_seq;
      g_p10007_done_m = g_morale;
    }
  }

  // 10002: partner unit present -> auto-cast self skill once per battle
  if (g_pass_10002_pending > 0 && !g_morale_action_busy && p_ab_mst_shared && p_dict_obj_key && p_unit_auto_skill) {
    for (i = 0; i < g_npass_10002; i++) {
      morale_pass_10002_slot *p = &g_pass_10002[i];
      int ok = 0;
      if (p->unit != unit || p->fired) continue;
      if (p->partner_id <= 0) {
        ok = 1;
      } else if (is_player && p_char_unit_id) {
        void *pparty = morale_get_party(1);
        int j;
        for (j = 0; j < 6; j++) {
          void *ally = morale_party_unit(pparty, j);
          int aid;
          if (!ally) break;
          if (morale_unit_is_dead(ally)) continue;
          aid = p_char_unit_id(ally);
          if (aid == p->partner_id || (aid > 10 && aid / 10 == p->partner_id / 10)) {
            ok = 1;
            break;
          }
        }
      }
      if (ok) {
        void *ab_list = p_ab_mst_shared();
        void *ab = ab_list ? p_dict_obj_key(ab_list, (long)p->skill_id) : NULL;
        p->fired = 1;
        if (g_pass_10002_pending > 0) g_pass_10002_pending--;
        if (ab) {
          g_morale_action_busy = 1;
          p_unit_auto_skill(unit, ab);
          g_morale_action_busy = 0;
        }
      }
    }
  }

  // 10006: passive buff grant ("buff1&buff2,value,turns,hp_pct,mode,cond")
  if (g_pass_10006_pending > 0 && p_set_buff) {
    for (i = 0; i < g_npass_10006; i++) {
      morale_pass_10006_slot *p = &g_pass_10006[i];
      int n, j;
      size_t blen;
      char vbuf[24];
      if (p->unit != unit || p->fired) continue;
      p->fired = 1;
      if (g_pass_10006_pending > 0) g_pass_10006_pending--;
      blen = strlen(p->buffs_csv);
      n = morale_amp_count(p->buffs_csv, blen);
      snprintf(vbuf, sizeof vbuf, "%d", p->value);
      for (j = 0; j < n; j++) {
        int bid = 0;
        morale_str ms;
        if (!morale_amp_int(p->buffs_csv, blen, j, &bid) || bid <= 0) continue;
        morale_str_make(&ms, vbuf);
        p_set_buff(unit, bid, 1, ms.raw, p->turns, 1, 10006000 + i * 16 + j, NULL);
        morale_str_free(&ms);
      }
    }
  }
}

// ---- hooks ------------------------------------------------------------------------------------------------
int exvkr_h_morale_battle_init(exvkr_ctx *c) {
  void *bmgr = (void *)(uintptr_t)c->x[0];
  void *scene = (void *)(uintptr_t)c->x[1];
  int start, mid = 0, aid = 0;

  morale_battle_resolve();
  g_battle_mgr = bmgr;
  g_mission = NULL;
  g_mission_id = 0;
  g_ex_bonus_applied = 0;
  g_morale_action_busy = 0;
  g_in_rule_turn_mask = 0;
  memset(g_despair_cd, 0, sizeof g_despair_cd);
  g_despair_used_mask = 0;
  g_despair_pending_turn = 0;
  g_despair_wait_ticks = 0;
  memset(g_will_cd, 0, sizeof g_will_cd);
  memset(g_elem_abs, 0, sizeof g_elem_abs);
  memset(g_heal_red, 0, sizeof g_heal_red);
  memset(g_use_1014, 0, sizeof g_use_1014);
  memset(g_pass_10007, 0, sizeof g_pass_10007);
  g_npass_10007 = 0;
  g_npass_10002 = 0;
  g_pass_10002_pending = 0;
  g_npass_10006 = 0;
  g_pass_10006_pending = 0;
  g_morale_turn_seq = 1;
  g_morale_enemy_turn_seq = 1;
  g_p10007_done_tp = -1;
  g_p10007_done_te = -1;
  g_p10007_done_m = -1;

  if (p_user_state_shared && p_last_mission_id) {
    void *us = p_user_state_shared();
    if (us) mid = p_last_mission_id(us);
  }
  if (p_last_mission_mst && p_mission_area_id) {
    void *mmst = p_last_mission_mst();
    if (mmst) aid = p_mission_area_id(mmst);
  }
  g_mission_id = mid;
  g_mission = (mid > 0) ? morale_mission_lookup(mid, aid) : NULL;

  g_morale_max = g_mission ? (int)g_mission->max_morale : MORALE_MAX_DEFAULT;
  g_morale_ex_bonus = 0;
  start = morale_clampi(g_morale_max / 2 + (g_mission ? (int)g_mission->init_offset : 0), 0, g_morale_max);
  g_morale_pending = start;
  g_morale = start;
  g_morale_active = g_mission ? 1 : 0;
  g_use_count_1014 = 0;
  g_morale_delegating = 0;
  g_morale_stat_busy = 0;
  g_touch_owned = NULL;
  g_nlogged = 0;
  memset(g_dead_seen, 0, sizeof g_dead_seen);
  g_dead_idx = 0;
  // Detach (if still parented to MORALE_LAYER) and release any retained HUD nodes from a previous battle.
  morale_hud_clear();
  g_scene = scene;
  if (g_mission) morale_apply_party_ex_bonus();
  EXVKR_LOG("JP_MORALE init scene=%p mid=%d aid=%d cow=%d start=%d max=%d", scene, mid, aid, g_mission ? 1 : 0,
            g_morale, g_morale_max);
  return 0;
}

// CoW Fix #3A: Execute queued Enemy Despair skills safely inside BattleScene::loopBattle (at most ONE skill
// per tick once DamageList::getCount()==0 && BishamonDataList::getCount(true)==0, matching GL 9.0.0 states
// 0x60->0x61->0x08 and MoraleBarManager::useNextEnemySkill @ 0x239a768).
static void morale_tick_enemy_despair(void) {
  int now_turn = 2, dmg_cnt = 0, bish_cnt = 0, state, cnt, idx, k;
  int32_t th[8];
  const morale_action_def *act;
  void *eparty, *boss = NULL;

  if (!g_despair_pending_turn) return;
  if (!g_morale_active || !g_mission || !g_battle_mgr) {
    g_despair_pending_turn = 0;
    g_despair_wait_ticks = 0;
    return;
  }
  morale_battle_resolve();
  if (p_bmgr_now_turn) now_turn = p_bmgr_now_turn(g_battle_mgr);
  if (p_dmg_list_shared && p_dmg_list_count) {
    void *dl = p_dmg_list_shared();
    if (dl) dmg_cnt = p_dmg_list_count(dl);
  }
  if (p_bish_list_shared && p_bish_list_count) {
    void *bl = p_bish_list_shared();
    if (bl) bish_cnt = p_bish_list_count(bl, 1);
  }

  state = morale_despair_can_tick(g_morale_active, g_despair_pending_turn, g_morale_action_busy, now_turn, dmg_cnt,
                                  bish_cnt, g_despair_wait_ticks, MORALE_DESPAIR_MAX_WAIT_TICKS);
  if (state < 0) {
    g_despair_pending_turn = 0;
    g_despair_wait_ticks = 0;
    return;
  }
  if (state == 0) {
    if (dmg_cnt == 0 && bish_cnt > 0) g_despair_wait_ticks++;
    return;
  }

  cnt = (int)g_mission->despair_cnt;
  if (cnt > 8) cnt = 8;
  for (k = 0; k < cnt; k++) th[k] = (int32_t)kMoraleActions[g_mission->despair_off + k].threshold;
  idx = morale_despair_pick_next(g_morale, g_morale_max, th, g_despair_cd, g_despair_used_mask, cnt);
  if (idx < 0) {
    g_despair_pending_turn = 0;
    g_despair_wait_ticks = 0;
    return;
  }

  eparty = morale_get_party(0);
  for (k = 0; k < 10; k++) {
    void *u = morale_party_unit(eparty, k);
    if (!u) break;
    if (!morale_unit_is_dead(u)) {
      boss = u;
      break;
    }
  }
  if (!boss) {
    g_despair_pending_turn = 0;
    g_despair_wait_ticks = 0;
    return;
  }

  act = &kMoraleActions[g_mission->despair_off + idx];
  g_despair_used_mask |= (uint8_t)(1u << idx);
  g_despair_wait_ticks = 0;
  if (morale_exec_action_skill(act->skill_id, boss, 0)) {
    g_despair_cd[idx] = act->cooldown;
    morale_show_banner("\xEC\xA0\x81\xEC\x9D\x98 \xEC\xA0\x88\xEB\xA7\x9D \xEB\xB0\x9C\xEB\x8F\x99!");
    EXVKR_LOG("JP_MORALE despair(loop) fired idx=%d skill=%d cd=%d enemy_m=%d/%d", idx, act->skill_id,
              (int)act->cooldown, g_morale_max - g_morale, g_morale_max);
  }
}

int exvkr_h_morale_loop(exvkr_ctx *c) {
  void *scene = (void *)(uintptr_t)c->x[0];
  if (scene) {
    if (!g_scene) g_scene = scene;
    if (scene == g_scene && g_morale_active) {
      if (g_popup_open && p_bmgr_now_turn && g_battle_mgr && p_bmgr_now_turn(g_battle_mgr) != 1) {
        morale_popup_close();
        g_touch_owned = NULL;
      }
      morale_tick_enemy_despair();
      morale_hud_draw(scene, 0);
    }
  }
  return 0;
}

int exvkr_h_morale_scene_invisible(exvkr_ctx *c) {
  void *scene = (void *)(uintptr_t)c->x[0];
  if (scene && scene == g_scene) {
    morale_popup_close();
    g_touch_owned = NULL;
  }
  return 0;
}

int exvkr_h_morale_scene_dtor(exvkr_ctx *c) {
  void *scene = (void *)(uintptr_t)c->x[0];
  if (scene && scene == g_scene) {
    morale_hud_clear();
    g_touch_owned = NULL;
    g_scene = NULL;
    g_battle_mgr = NULL;
    g_mission = NULL;
    g_morale_active = 0;
    g_morale_delegating = 0;
    g_morale_stat_busy = 0;
    g_morale_action_busy = 0;
    g_despair_used_mask = 0;
    g_despair_pending_turn = 0;
    g_despair_wait_ticks = 0;
    g_npass_10007 = 0;
    g_npass_10002 = 0;
    g_pass_10002_pending = 0;
    g_npass_10006 = 0;
    g_pass_10006_pending = 0;
    g_morale_turn_seq = 0;
    g_morale_enemy_turn_seq = 0;
    g_p10007_done_tp = -1;
    g_p10007_done_te = -1;
    g_p10007_done_m = -1;
    EXVKR_LOG("JP_MORALE dtor scene=%p", scene);
  }
  return 0;
}

// Verified in JP 11.0.0 libgame.so: BattleParty::initTurn (0x13de850) is called at battle start
// (BattleScene::initBattle 0x161cf9c) and on every turn transition (BattleManager::changeNextTurn 0x1423d2c).
int exvkr_h_morale_init_turn(exvkr_ctx *c) {
  void *party = (void *)(uintptr_t)c->x[0];
  int is_enemy_party = 0;
  uint8_t i;

  morale_battle_resolve();
  if (g_mission && !g_ex_bonus_applied) morale_apply_party_ex_bonus();

  // Finalize pending -> displayed (clears yellow preview bar)
  g_morale = g_morale_pending;
  g_hud_morale = -1;
  g_hud_ready_cnt = -1;
  g_in_rule_turn_mask = 0;

  if (party) {
    void *ep = morale_get_party(0);
    if (ep && party == ep) {
      is_enemy_party = 1;
    } else {
      void *u0 = morale_party_unit(party, 0);
      if (u0 && !morale_unit_is_player(u0)) is_enemy_party = 1;
    }
  }

  if (is_enemy_party) {
    g_morale_enemy_turn_seq++;
    g_despair_used_mask = 0;
    g_despair_wait_ticks = 0;
    if (g_popup_open) {
      morale_popup_close();
      g_touch_owned = NULL;
    }
  } else {
    g_morale_turn_seq++;
    g_despair_pending_turn = 0;
    g_despair_used_mask = 0;
    g_despair_wait_ticks = 0;
  }

  // Tick down 1017/1019 turn counters for units on the party beginning its turn.
  morale_tick_unit_effects(!is_enemy_party);

  // Tick down Player Will cooldowns on player turn start for BOTH CoW and non-CoW (GL default set).
  if (!is_enemy_party && g_morale_active) {
    int wcnt = 0;
    morale_get_wills(&wcnt);
    for (i = 0; i < (uint8_t)wcnt && i < 8; i++) {
      if (g_will_cd[i] > 0) g_will_cd[i]--;
    }
    // Refresh morale-threshold 10007 unlocks for living player units on player turn start.
    if (g_npass_10007 > 0) {
      int k;
      for (k = 0; k < 6; k++) {
        void *u = morale_party_unit(party, k);
        if (!u) break;
        morale_eval_unit_passives(u);
      }
    }
  }

  // CoW Fix #3A: ONLY decrement Enemy Despair cooldowns and arm the per-turn loopBattle queue here
  // (matching GL 9.0.0 MoraleBarManager::updateSkillTurn; GL NEVER fires Enemy Despair inside initTurn).
  if (g_mission && g_morale_active && is_enemy_party) {
    for (i = 0; i < g_mission->despair_cnt && i < 8; i++) {
      if (g_despair_cd[i] > 0) g_despair_cd[i]--;
    }
    g_despair_pending_turn = (g_mission->despair_cnt > 0) ? 1 : 0;
  }

  if (g_scene && g_morale_active && g_hud_mode != MORALE_HUD_NONE) morale_hud_draw(g_scene, 0);
  return 0;
}

int exvkr_h_morale_init_dead(exvkr_ctx *c) {
  void *unit = (void *)(uintptr_t)c->x[0];
  if (unit && g_morale_active) {
    int state = *(const int *)((const char *)unit + EXVKR_NODE_OFF(0x310));
    if (state == MORALE_STATE_DEAD && !morale_dead_seen(unit)) {
      int is_player = morale_unit_is_player(unit);
      int ko_mag = g_mission ? (int)g_mission->ko_delta : MORALE_KO_DELTA;
      int delta = is_player ? -ko_mag : ko_mag;
      g_morale_pending = morale_clampi(g_morale_pending + delta, 0, g_morale_max);
      g_hud_pending = -1;
      morale_dead_mark(unit);
      EXVKR_LOG("JP_MORALE ko unit=%p player=%d delta=%d pending=%d", unit, is_player, delta, g_morale_pending);
      if (g_scene && g_hud_mode != MORALE_HUD_NONE) morale_hud_draw(g_scene, 0);
    }
  }
  return 0;
}

// BattleUnit::procCommand verified ABI (JP Android 0x13308e8; static member, no `this`):
//   w0 = target_type (1..6), w1 = opcode (process_type_id),
//   x2 = params std::string* (CSV Ha9G5sCS), x3 = caster BattleUnit*, x4 = target BattleUnit*,
//   w5 = is_check bool, w6 = bool, w7 = int,
//   [sp] = p9 std::string* (hit-frame/timing string, single 8-byte stack slot).
// Standard JP opcodes (including op 140 ValidateCmdBNegateUnitBadStateResist) fall through (return 0)
// so the stub restores [sp] and the original runs with p9 intact.
int exvkr_h_morale_proc_command(exvkr_ctx *c) {
  int op = (int)c->x[1];
  int act = morale_op_action(op);
  uint64_t p9;
  if (act == MORALE_ACT_FALLTHROUGH) {
    // Dispel (JP op 59) clears dispellable op 1019 healing reduction on target.
    if (op == 59) {
      morale_heal_red_dispel((void *)(uintptr_t)c->x[4]);
    }
    // Evaluate F_MORALE_IN_BATTLE_RULE_MST (type 1 heal/MP, type 2 buff/debuff, type 3 ailment).
    if (g_mission && g_morale_active && !g_morale_action_busy) {
      int is_player = morale_unit_is_player((void *)(uintptr_t)c->x[3]);
      int rule_bid = morale_jp_op_to_rule_buff_id(op);
      morale_eval_in_battle_rules(1, op, is_player);
      if (rule_bid > 0) morale_eval_in_battle_rules(2, rule_bid, is_player);
      if (op == 6) morale_eval_in_battle_rules(3, 0, is_player);
    }
    if (morale_mark_op(op)) {
      size_t plen = 0;
      const char *pstr = exvkr_str_data((const void *)(uintptr_t)c->x[2], &plen);
      EXVKR_LOG("JP_MORALE jp-op=%d target=%d caster=%p params=%.*s", op, (int)c->x[0],
                (void *)(uintptr_t)c->x[3], (int)(plen > 48 ? 48 : plen), pstr ? pstr : "");
    }
    return 0;  // standard JP opcode: run the original (p9 stack slot intact)
  }
  // Dry-run check (w5 is_check == true): apply no side effects and fall through cleanly to original procCommand.
  if (c->x[5] & 1u) return 0;

  // CoW Fix #3B: For non-delegated GL-only opcodes (>= 1000, verified above JP's max switch case 0xb0=176),
  // return 0 after executing our handler so the original procCommand runs JP's harmless default case ->
  // 0x1332888 BattleUnit::checkReserveState() epilogue with p9 intact. Delegated opcodes (1016/1024/1018/1003)
  // already invoke orig_procCommand via morale_delegate_proc_str and return 1.
  p9 = c->sp ? *(const uint64_t *)(uintptr_t)c->sp : 0;  // p9 std::string* at the site's [sp]
  {
    int non_delegated_ret = morale_op_should_run_orig_epilogue(op) ? 0 : 1;
    switch (act) {
      case MORALE_ACT_DELTA:
        morale_do_delta(c, p9);
        return non_delegated_ret;
      case MORALE_ACT_USE_COUNT:
        morale_do_use_count(c);
        return non_delegated_ret;
      case MORALE_ACT_DAMAGE:
        return morale_do_damage(c, p9, op);
      case MORALE_ACT_BARRIER:
        return morale_do_barrier(c, p9, op);
      case MORALE_ACT_LB_CHARGE:
        return morale_do_lb_charge(c, p9, op);
      case MORALE_ACT_ELEM_ABSORB:
        morale_do_elem_absorb(c);
        return non_delegated_ret;
      case MORALE_ACT_HEAL_REDUCE:
        morale_do_heal_reduce(c);
        return non_delegated_ret;
      case MORALE_ACT_TURN_MOD:
        morale_do_turn_mod(c);
        return non_delegated_ret;
      case MORALE_ACT_COND_UNLOCK:
        morale_do_cond_unlock(c);
        return non_delegated_ret;
      case MORALE_ACT_RESONANCE_A:
      case MORALE_ACT_RESONANCE_B:
      case MORALE_ACT_TIER_BUFF:
        // JP 84 (Runic), 68 (Berserk), and 73 (skill-ID mod buff) have incompatible param layouts with GL
        // 1022/1023/1028..1030; fall through with original op >= 1000 so JP's default epilogue runs safely.
        morale_note_active();
        if (morale_mark_op(op)) EXVKR_LOG("JP_MORALE op=%d consumed safely (gl-only buff)", op);
        return non_delegated_ret;
      default:
        if (morale_mark_op(op)) EXVKR_LOG("JP_MORALE op=%d consumed (safe fallback)", op);
        return non_delegated_ret;
    }
  }
}

int exvkr_h_morale_set_passive(exvkr_ctx *c) {
  void *unit = (void *)(uintptr_t)c->x[0];
  int op = (int)c->x[2];
  const void *params = (const void *)(uintptr_t)c->x[3];
  int act = morale_passive_action(op);
  if (act == MORALE_PASS_FALLTHROUGH) return 0;  // standard JP passive: run the original
  // Only CoW / morale-enabled missions (g_mission != NULL) activate the Morale HUD; non-CoW battles keep
  // g_morale_active = 0 while still translating GL passives/leader skills with 0 morale bonus.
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
    case MORALE_PASS_MORALE_UNLOCK: {
      size_t len = 0;
      const char *s = params ? exvkr_str_data(params, &len) : NULL;
      int sid = 0, thresh = 100, mode = 1, i, dup = 0;
      if (unit && s && morale_csv_int(s, len, 0, &sid) && sid > 0) {
        morale_csv_int(s, len, 1, &thresh);
        morale_csv_int(s, len, 2, &mode);
        for (i = 0; i < g_npass_10007; i++) {
          if (g_pass_10007[i].unit == unit && g_pass_10007[i].skill_id == sid) {
            dup = 1;
            break;
          }
        }
        if (!dup && g_npass_10007 < MORALE_MAX_PASS_SLOTS) {
          g_pass_10007[g_npass_10007].unit = unit;
          g_pass_10007[g_npass_10007].skill_id = sid;
          g_pass_10007[g_npass_10007].thresh_pct = morale_clampi(thresh, 0, 200);
          g_pass_10007[g_npass_10007].cmp_mode = mode ? 1 : 0;
          g_pass_10007[g_npass_10007].applied_turn = -1;
          g_pass_10007[g_npass_10007].checked_turn = -1;
          g_pass_10007[g_npass_10007].checked_morale = -1;
          g_npass_10007++;
          g_p10007_done_tp = -1;
        }
      }
      if (morale_mark_op(op)) EXVKR_LOG("JP_MORALE passive 10007 registered unit=%p skill=%d", unit, sid);
      return 1;
    }
    case MORALE_PASS_ALLY_AUTO: {
      size_t len = 0;
      const char *s = params ? exvkr_str_data(params, &len) : NULL;
      int partner = 0, sid = 0, i, dup = 0;
      if (unit && s && morale_csv_int(s, len, 2, &sid) && sid > 0) {
        morale_csv_int(s, len, 0, &partner);
        for (i = 0; i < g_npass_10002; i++) {
          if (g_pass_10002[i].unit == unit && g_pass_10002[i].skill_id == sid) {
            dup = 1;
            break;
          }
        }
        if (!dup && g_npass_10002 < MORALE_MAX_UNIT_SLOTS) {
          g_pass_10002[g_npass_10002].unit = unit;
          g_pass_10002[g_npass_10002].partner_id = partner;
          g_pass_10002[g_npass_10002].skill_id = sid;
          g_pass_10002[g_npass_10002].fired = 0;
          g_npass_10002++;
          g_pass_10002_pending++;
        }
      }
      if (morale_mark_op(op)) EXVKR_LOG("JP_MORALE passive 10002 registered unit=%p partner=%d skill=%d", unit, partner, sid);
      return 1;
    }
    case MORALE_PASS_HP_BUFF: {
      size_t len = 0, blen = 0;
      const char *s = params ? exvkr_str_data(params, &len) : NULL;
      const char *bf = NULL;
      int val = 0, turns = 9999, hp = 50;
      if (unit && s && morale_csv_field(s, len, 0, &bf, &blen) && blen > 0 && blen < 63 &&
          g_npass_10006 < MORALE_MAX_UNIT_SLOTS) {
        morale_csv_int(s, len, 1, &val);
        morale_csv_int(s, len, 2, &turns);
        morale_csv_int(s, len, 3, &hp);
        g_pass_10006[g_npass_10006].unit = unit;
        g_pass_10006[g_npass_10006].value = val;
        g_pass_10006[g_npass_10006].turns = morale_clampi(turns, 1, 9999);
        g_pass_10006[g_npass_10006].hp_pct = morale_clampi(hp, 0, 100);
        g_pass_10006[g_npass_10006].fired = 0;
        memcpy(g_pass_10006[g_npass_10006].buffs_csv, bf, blen);
        g_pass_10006[g_npass_10006].buffs_csv[blen] = '\0';
        g_npass_10006++;
        g_pass_10006_pending++;
      }
      if (morale_mark_op(op)) EXVKR_LOG("JP_MORALE passive 10006 registered unit=%p val=%d", unit, val);
      return 1;
    }
    default:
      if (morale_mark_op(op)) EXVKR_LOG("JP_MORALE passive op=%d consumed", op);
      return 1;
  }
  if (morale_mark_op(op)) EXVKR_LOG("JP_MORALE passive op=%d -> jp %d", op, (int)c->x[2]);
  exvkr_call_orig(c, morale_set_passive);
  return 1;
}

int exvkr_h_morale_check_passive(exvkr_ctx *c) {
  void *unit = (void *)(uintptr_t)c->x[0];
  int need_10007 = g_morale_active && g_npass_10007 > 0 &&
                   (g_p10007_done_tp != g_morale_turn_seq || g_p10007_done_te != g_morale_enemy_turn_seq ||
                    g_p10007_done_m != g_morale);
  if (unit && (need_10007 || g_pass_10002_pending > 0 || g_pass_10006_pending > 0)) {
    morale_eval_unit_passives(unit);
  }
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

// Phase 3: BattleUnit::incHp(int64_t amount) attach hook — enforces op 1019 healing reduction.
int exvkr_h_morale_inc_hp(exvkr_ctx *c) {
  void *unit = (void *)(uintptr_t)c->x[0];
  int64_t amt = (int64_t)c->x[1];
  int pct;
  if (!unit || amt <= 0) return 0;
  pct = morale_heal_red_get(unit);
  if (pct > 0) {
    c->x[1] = (uint64_t)morale_apply_heal_reduce(amt, pct);
  }
  return 0;
}

// Phase 3: BattleUnit::decHp(DamageData*) replace hook — enforces op 1017 elemental damage -> HP absorb
// and evaluates F_MORALE_IN_BATTLE_RULE_MST type 4 (attacking enemy elemental weakness).
int exvkr_h_morale_dec_hp(exvkr_ctx *c) {
  void *target = (void *)(uintptr_t)c->x[0];
  void *dd = (void *)(uintptr_t)c->x[1];
  uint8_t mask;
  int elem;

  if (!target || !dd) return 0;
  morale_battle_resolve();

  // Check op 1017 element absorb first.
  mask = morale_elem_abs_get(target);
  if (mask != 0 && p_dd_is_elem && p_dd_get_dmg) {
    for (elem = 1; elem <= 8; elem++) {
      if ((mask & (uint8_t)(1u << (elem - 1))) && p_dd_is_elem(dd, elem)) {
        int64_t dmg = p_dd_get_dmg(dd);
        if (dmg > 0) {
          if (p_dd_set_dmg) p_dd_set_dmg(dd, 0);
          if (p_unit_inc_hp) p_unit_inc_hp(target, dmg);
          return 1;  // absorbed as HP recovery; skip decHp completely
        }
        break;
      }
    }
  }

  // Evaluate F_MORALE_IN_BATTLE_RULE_MST type 4 (player hits enemy's elemental weakness).
  if (g_mission && g_morale_active && !g_morale_action_busy && !morale_unit_is_player(target) && p_dd_is_elem &&
      p_unit_elem_resist) {
    void *attacker = p_dd_get_act_unit ? p_dd_get_act_unit(dd) : NULL;
    if (!attacker || morale_unit_is_player(attacker)) {
      for (elem = 1; elem <= 8; elem++) {
        if (p_dd_is_elem(dd, elem) && p_unit_elem_resist(target, elem) < 0) {
          morale_eval_in_battle_rules(4, 0, 1);
          break;
        }
      }
    }
  }

  return 0;  // run original BattleUnit::decHp
}

// ---- touch helpers & BattleScene modal popup / bar tap hooks ----------------------------------------------
static void morale_stop_touch(void *event) {
  if (event && (uintptr_t)event > 0x10000) *(uint8_t *)((char *)event + 0x28) = 1;
}

static void morale_touch_point(void *touch, float *x, float *y) {
  if (!touch || (uintptr_t)touch <= 0x10000) {
    *x = 0.0f;
    *y = 0.0f;
    return;
  }
  *x = *(const float *)((const char *)touch + 0x34);
  *y = *(const float *)((const char *)touch + 0x38);
}

// Accurate resolution/notch/ScrlLayer-aware node hit-test using JP/iOS CommonUtils::isTouchObject(Node*, 6f).
static int morale_node_hit(int layer_id, void *node, void *touch) {
  float px, py, lx = 0.0f, ly = 0.0f;
  void *layer, *sl;
  if (!node || !touch || (uintptr_t)touch <= 0x10000 || !p_is_touch_obj_6f) return 0;
  if (p_node_parent && p_node_parent(node) == NULL) return 0;
  morale_touch_point(touch, &px, &py);
  layer = p_layer ? p_layer() : NULL;
  sl = (layer && p_get_layer) ? p_get_layer(layer, layer_id) : NULL;
  if (sl) {
    if (p_node_get_x) lx = p_node_get_x(sl);
    if (p_node_get_y) ly = p_node_get_y(sl);
  }
  return p_is_touch_obj_6f(node, px, py, lx, ly, 0.0f, 0.0f) ? 1 : 0;
}

static int morale_bar_hit(void *touch) {
  if (!touch || (uintptr_t)touch <= 0x10000) return 0;
  morale_battle_resolve();
  morale_resolve_common();
  if (p_is_touch_obj_6f) {
    if (morale_node_hit(MORALE_LAYER, g_badge_nodes[BADGE_BG], touch)) return 1;
    if (morale_node_hit(MORALE_LAYER, g_badge_nodes[BADGE_BORDER], touch)) return 1;
    if (morale_node_hit(MORALE_LAYER, g_gl_nodes[GL_FRAME], touch)) return 1;
    if (morale_node_hit(MORALE_LAYER, g_fb_nodes[FB_PANEL], touch)) return 1;
    return 0;
  }
  // Fallback bounding box if CommonUtils::isTouchObject symbol is unavailable.
  {
    float px, py, oy, bx, by, bw, bh;
    int wh = p_wh ? p_wh() : 1136;
    morale_touch_point(touch, &px, &py);
    oy = morale_bar_offset_y(wh);
    if (morale_rect_contains(16.0f, oy - 12.0f, 608.0f, 64.0f, px, py)) return 1;
    morale_badge_rect(wh, &bx, &by, &bw, &bh);
    if (morale_rect_contains(bx - 6.0f, by - 6.0f, bw + 12.0f, bh + 12.0f, px, py)) return 1;
  }
  return 0;
}

static int morale_can_interact(void *scene) {
  if (!scene || scene != g_scene || !g_morale_active || g_morale_action_busy) return 0;
  morale_battle_resolve();
  if (p_bmgr_now_turn && g_battle_mgr && p_bmgr_now_turn(g_battle_mgr) != 1) return 0;
  if (p_scene_touch_enable && !p_scene_touch_enable(scene)) return 0;
  return 1;
}

int exvkr_h_morale_battle_touch_began(exvkr_ctx *c) {
  void *scene = (void *)(uintptr_t)c->x[0];
  void *touch = (void *)(uintptr_t)c->x[1];
  void *event = (void *)(uintptr_t)c->x[2];

  if (!scene || scene != g_scene || !touch || (uintptr_t)touch <= 0x10000) return 0;
  if (g_touch_owned == touch) g_touch_owned = NULL;

  if (g_popup_open) {
    g_touch_owned = touch;
    morale_stop_touch(event);
    c->x[0] = 1;
    return 1;
  }
  if (morale_can_interact(scene) && morale_bar_hit(touch)) {
    g_touch_owned = touch;
    morale_stop_touch(event);
    c->x[0] = 1;
    return 1;
  }
  return 0;
}

int exvkr_h_morale_battle_touch_moved(exvkr_ctx *c) {
  void *scene = (void *)(uintptr_t)c->x[0];
  void *touch = (void *)(uintptr_t)c->x[1];
  void *event = (void *)(uintptr_t)c->x[2];

  if (!scene || scene != g_scene) return 0;
  if (g_popup_open || (g_touch_owned && g_touch_owned == touch)) {
    morale_stop_touch(event);
    c->x[0] = 1;
    return 1;
  }
  return 0;
}

int exvkr_h_morale_battle_touch_ended(exvkr_ctx *c) {
  void *scene = (void *)(uintptr_t)c->x[0];
  void *touch = (void *)(uintptr_t)c->x[1];
  void *event = (void *)(uintptr_t)c->x[2];
  int owned;

  if (!scene || scene != g_scene || !touch || (uintptr_t)touch <= 0x10000) return 0;
  owned = (g_touch_owned == touch);
  if (!owned && !g_popup_open) return 0;
  if (owned) g_touch_owned = NULL;
  morale_stop_touch(event);

  if (!g_popup_open) {
    if (morale_can_interact(scene) && morale_bar_hit(touch)) {
      morale_popup_open(scene);
      if (g_popup_open && p_play_ok_se) p_play_ok_se(scene, 1);
    }
    c->x[0] = 1;
    return 1;
  }

  // Popup is open: determine tapped row, close button, or outside panel.
  {
    int hit_row = -1;
    int hit_close = 0;
    int r;

    if (p_is_touch_obj_6f) {
      for (r = 0; r < g_popup_nrows && r < 8; r++) {
        if (morale_node_hit(MORALE_POPUP_LAYER, g_popup_row_nodes[r], touch)) {
          hit_row = r;
          break;
        }
      }
      if (hit_row < 0) {
        if (morale_node_hit(MORALE_POPUP_LAYER, g_popup_close_node, touch) ||
            !morale_node_hit(MORALE_POPUP_LAYER, g_popup_panel_node, touch)) {
          hit_close = 1;
        }
      }
    } else {
      float px, py;
      int res;
      morale_touch_point(touch, &px, &py);
      res = morale_popup_hit_test(&g_popup_layout, px, py);
      if (res >= 0) hit_row = res;
      else if (res == MORALE_HIT_CLOSE) hit_close = 1;
    }

    if (hit_row >= 0 && hit_row < g_popup_nrows) {
      int wcnt = 0;
      const morale_action_def *wills = morale_get_wills(&wcnt);
      int idx = g_popup_row_will_idx[hit_row];
      if (wills && idx >= 0 && idx < wcnt) {
        const morale_action_def *act = &wills[idx];
        int cd = (int)g_will_cd[idx];
        if (morale_will_ready(g_morale, g_morale_max, (int)act->threshold, cd)) {
          void *pparty = morale_get_party(1);
          void *caster = NULL;
          int k;
          morale_popup_close();
          for (k = 0; k < 6; k++) {
            void *u = morale_party_unit(pparty, k);
            if (!u) break;
            if (!morale_unit_is_dead(u)) {
              caster = u;
              break;
            }
          }
          if (caster && morale_exec_action_skill(act->skill_id, caster, 1)) {
            const morale_will_text *wt = morale_will_text_lookup(act->skill_id);
            char bmsg[96];
            g_will_cd[idx] = act->cooldown;
            g_hud_ready_cnt = -1;
            if (p_play_ok_se) p_play_ok_se(scene, 1);
            // "<skill_name> 발동!"
            snprintf(bmsg, sizeof bmsg, "%s \xEB\xB0\x9C\xEB\x8F\x99!",
                     (wt && wt->name_ko) ? wt->name_ko : "\xEC\x95\x84\xEA\xB5\xB0\xEC\x9D\x98 \xEC\x9D\x98\xEC\xA7\x80");
            morale_show_banner(bmsg);
            morale_hud_draw(scene, 0);
            EXVKR_LOG("JP_MORALE player will fired skill=%d idx=%d cd=%d player_m=%d/%d", act->skill_id, idx,
                      (int)act->cooldown, g_morale, g_morale_max);
          }
        } else if (cd > 0) {
          char bmsg[64];
          // "남은 쿨다운 N턴"
          snprintf(bmsg, sizeof bmsg, "\xEB\x82\xA8\xEC\x9D\x80 \xEC\xBF\xA8\xEB\x8B\xA4\xEC\x9A\xB4 %d\xED\x84\xB4", cd);
          morale_show_banner(bmsg);
        } else {
          char bmsg[64];
          int req_pct = morale_pct((int)act->threshold, g_morale_max);
          // "사기 XX% 이상 필요"
          snprintf(bmsg, sizeof bmsg, "\xEC\x82\xAC\xEA\xB8\xB0 %d%% \xEC\x9D\xB4\xEC\x83\x81 \xED\x95\x84\xEC\x9A\x94",
                   req_pct);
          morale_show_banner(bmsg);
        }
      }
    } else if (hit_close) {
      morale_popup_close();
    }
  }
  c->x[0] = 1;
  return 1;
}

// ---- F_MORALE_BONUS_RULE_MST passive stat bonus (+1% per +5% morale above 100%, up to +20% at 200%) -------
// Base stat vtable offsets verified identical on Android JP 11.0.0 and iOS Mach-O:
//   getBaseAtk = +0x910, getBaseDef = +0x918, getBaseIntl = +0x920, getBaseMnd = +0x928.
static void morale_post_total_stat(exvkr_ctx *c, void *unit, int is_buff, size_t base_vtable_off) {
  int bonus_pct;
  int64_t total, base;
  void **vt;
  morale_i64_p_fn get_base;
  if (!g_morale_active || !unit || !is_buff || g_morale_stat_busy) return;
  if (!morale_unit_is_player(unit)) return;
  bonus_pct = morale_passive_stat_bonus(g_morale, g_morale_max, 1);
  if (bonus_pct <= 0) return;
  total = (int64_t)c->x[0];
  if (total <= 0) return;
  vt = *(void ***)unit;
  if (!vt) return;
  get_base = (morale_i64_p_fn)vt[base_vtable_off / sizeof(void *)];
  if (!get_base) return;
  g_morale_stat_busy = 1;
  base = get_base(unit);
  g_morale_stat_busy = 0;
  c->x[0] = (uint64_t)morale_apply_passive_stat_bonus(total, base, bonus_pct);
}

int exvkr_h_morale_total_atk(exvkr_ctx *c) {
  void *unit;
  int is_buff;
  if (!g_morale_active || g_morale_stat_busy) return 0;
  unit = (void *)(uintptr_t)c->x[0];
  is_buff = (int)(c->x[1] & 1u);
  exvkr_call_orig(c, morale_total_atk);
  morale_post_total_stat(c, unit, is_buff, 0x910);
  return 1;
}

int exvkr_h_morale_total_def(exvkr_ctx *c) {
  void *unit;
  int is_buff;
  if (!g_morale_active || g_morale_stat_busy) return 0;
  unit = (void *)(uintptr_t)c->x[0];
  is_buff = (int)(c->x[1] & 1u);
  exvkr_call_orig(c, morale_total_def);
  morale_post_total_stat(c, unit, is_buff, 0x918);
  return 1;
}

int exvkr_h_morale_total_intl(exvkr_ctx *c) {
  void *unit;
  int is_buff;
  if (!g_morale_active || g_morale_stat_busy) return 0;
  unit = (void *)(uintptr_t)c->x[0];
  is_buff = (int)(c->x[1] & 1u);
  exvkr_call_orig(c, morale_total_intl);
  morale_post_total_stat(c, unit, is_buff, 0x920);
  return 1;
}

int exvkr_h_morale_total_mnd(exvkr_ctx *c) {
  void *unit;
  int is_buff;
  if (!g_morale_active || g_morale_stat_busy) return 0;
  unit = (void *)(uintptr_t)c->x[0];
  is_buff = (int)(c->x[1] & 1u);
  exvkr_call_orig(c, morale_total_mnd);
  morale_post_total_stat(c, unit, is_buff, 0x928);
  return 1;
}
