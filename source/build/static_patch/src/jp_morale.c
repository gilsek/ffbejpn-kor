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
#define MORALE_POPUP_MAX_NODES 448 // 2-column cards x8 + icons/labels/tabs + 32 trigger rows + scroll masks/bar (r7u94)

static int g_morale;
static int g_morale_pending;
static int g_bar_anim_from;
static int g_bar_anim_to;
static int g_bar_anim_tick;
static int g_bar_anim_dur;
static int g_morale_max = MORALE_MAX_DEFAULT;

static void morale_bar_anim_snap(void) {
  g_bar_anim_from = g_morale;
  g_bar_anim_to = g_morale;
  g_bar_anim_tick = 0;
  g_bar_anim_dur = 0;
}
static int g_morale_ex_bonus;
static int g_morale_active;
static int g_leader_ready;
static int g_leader_logged;
static int g_use_count_1014;
// Re-entrancy suppression counter (>0 while delegating a pre-scaled morale opcode into JP BattleUnit::procCommand).
// Prevents exvkr_h_morale_coeff_up (called inside BattleCalc::calcAttack/calcMagic) from double-applying morale.
static int g_morale_delegating;
static int g_morale_stat_busy;
// CoW gambit state: reset on every battle_init / scene dtor / scene invisible (non-CoW untouched).
static morale_gambit_state g_gambit;
static int g_cow_active;
static int g_in_elem_absorb;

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
static int g_morale_player_turn_seen;
static int g_despair_wait_ticks;
static int g_despair_chain_wait; // frames remaining before the next chained Enemy Despair may fire (60 on fire)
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

// r7u65 M3-A: CoW battle-result stat counters (fed to cow_tfa_end at
// MissionEndScene). Live counters reset on battle_init; the snapshot copy
// is taken in exvkr_h_morale_scene_dtor BEFORE the scene reset below, so
// it survives into the MissionEnd/result flow. Read-only accessor:
// exvkr_cow_battle_stats_snapshot (exvkr.h).
static int64_t g_cow_stat_turn_dmg;
static int64_t g_cow_stat_max_dmg_turn;
static int g_cow_stat_weak_hits;
static int g_cow_stat_turns;
static int g_cow_stat_max_chain;
static int g_cow_stat_dead_count;
static int g_cow_stat_morale_gained;
static int64_t g_cow_snap_max_dmg_turn;
static int g_cow_snap_weak_hits;
static int g_cow_snap_turns;
static int g_cow_snap_max_chain;
static int g_cow_snap_dead_count;
static int g_cow_snap_final_morale;
static int g_cow_snap_morale_gained;
static int g_cow_snap_valid;
static int g_cow_snap_another_active;
static int g_cow_snap_another_season;
static int g_cow_snap_another_tier;
static int g_cow_snap_another_chance_clear;
static morale_another_state g_another;
static morale_heal_charge_state g_heal_charge;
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
typedef struct {
  uint64_t a, b, c;
} morale_cipher_i64;
typedef morale_cipher_i64 (*morale_get_hp_fn)(const void *);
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
static morale_get_hp_fn p_unit_get_hp;
static morale_void_pi64_fn p_unit_set_hp;
static morale_i64_p_fn p_unit_total_max_hp;

static morale_int_pi_fn p_unit_elem_resist;
static morale_int_p_fn p_unit_get_chain; /* r7u65: BattleUnit::getChainCnt (dynsym-verified in JP libgame) */
static morale_ptr1_fn p_get_unit_info;
static morale_int_p_fn p_get_nv_ex_lv;
static morale_bool_fn p_unit_is_dead;
static morale_ptr1_fn p_bmgr_player_party;
static morale_ptr1_fn p_bmgr_enemy_party;
static morale_ptr_i_fn p_party_get_unit;

static morale_int_p_fn p_bmgr_now_turn;
static morale_int_p_fn p_bmgr_turn_cnt;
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
  /* ARM64 Itanium ABI: _ZN10BattleUnit5incHpEx 'x' = long long (64-bit); getTotalUnitAtk/Def/Intl/Mnd return 64-bit int64_t in x0. */
  p_unit_inc_hp = (morale_void_pi64_fn)exvkr_sym("_ZN10BattleUnit5incHpEx");
  p_unit_get_hp = (morale_get_hp_fn)exvkr_sym("_ZNK10BattleUnit5getHpEv");
  p_unit_set_hp = (morale_void_pi64_fn)exvkr_sym("_ZN10BattleUnit5setHpEx");
  p_unit_total_max_hp = (morale_i64_p_fn)exvkr_sym("_ZN10BattleUnit13getTotalMaxHpEv");

  p_unit_elem_resist = (morale_int_pi_fn)exvkr_sym("_ZN10BattleUnit21getTotalElementResistEi");
  p_unit_get_chain = (morale_int_p_fn)exvkr_sym("_ZNK10BattleUnit11getChainCntEv");
  p_get_unit_info = (morale_ptr1_fn)exvkr_sym("_ZNK15BattleCharacter11getUnitInfoEv");
  p_get_nv_ex_lv = (morale_int_p_fn)exvkr_sym("_ZNK12UnitInfoBase9getNvExLvEv");
  p_unit_is_dead = (morale_bool_fn)exvkr_sym("_ZN10BattleUnit11isDeadStateEv");
  p_bmgr_player_party = (morale_ptr1_fn)exvkr_sym("_ZN13BattleManager14getPlayerPartyEv");
  p_bmgr_enemy_party = (morale_ptr1_fn)exvkr_sym("_ZN13BattleManager13getEnemyPartyEv");
  p_party_get_unit = (morale_ptr_i_fn)exvkr_sym("_ZN11BattleParty13getBattleUnitEi");

  p_bmgr_now_turn = (morale_int_p_fn)exvkr_sym("_ZN13BattleManager10getNowTurnEv");
  p_bmgr_turn_cnt = (morale_int_p_fn)exvkr_sym("_ZN13BattleManager10getTurnCntEv");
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
typedef struct {
  float w;
  float h;
} morale_size;
typedef struct {
  uint8_t r;
  uint8_t g;
  uint8_t b;
} morale_color3;
typedef void *(*morale_spr_create_fn)(const void *);
// Node::getContentSize() const (JP 0x2121ce0: `add x0, x0, #0x80; ret`) returns
// `const Size&` — a POINTER in x0 to the Node's embedded Size at +0x80, NOT an HFA s0/s1 value.
typedef const morale_size *(*morale_get_size_fn)(void *);
// LayoutUtils::createGameSpriteByImage(const char*, int layer, float x/y/w/h, int z, const Vec2& anchor)
// — same symbol jp_cow.c resolves as p_spr_img (screen 6 / jp_cow_rfm.inc loose-PNG path; top-origin coords).
typedef void *(*morale_spr_img_fn)(const char *, int, float, float, float, float, int, const morale_vec2 *);
typedef void *(*morale_bmfont_create_fn)(const void *, const void *, const int *, int, const morale_vec2 *);
typedef void *(*morale_lbl_create_fn)(void);
typedef int (*morale_lbl_set_bmfont_fn)(void *, const void *, const morale_vec2 *, float);
typedef void (*morale_set_str_fn)(void *, const void *);
typedef void (*morale_set_anchor_fn)(void *, const morale_vec2 *);
typedef void (*morale_set_pos_fn)(void *, float, float);
typedef void (*morale_set_scalex_fn)(void *, float);
typedef void (*morale_set_scale_fn)(void *, float);
typedef void (*morale_set_vis_fn)(void *, int);
typedef void (*morale_set_opacity_fn)(void *, uint8_t);
typedef void (*morale_set_color_fn)(void *, const void *);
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
static morale_get_size_fn p_node_get_size;
static morale_spr_img_fn p_spr_img; // independently resolved in popup path (NULL-safe: skill icons skipped)
static morale_bmfont_create_fn p_bmfont_create;
static morale_lbl_create_fn p_lbl_create;
static morale_lbl_set_bmfont_fn p_lbl_set_bmfont;
static morale_set_str_fn p_lbl_set_str;
static morale_set_anchor_fn p_node_anchor, p_spr_anchor;
static morale_set_pos_fn p_node_pos, p_spr_pos;
static morale_set_scalex_fn p_node_scalex, p_spr_scalex;
static morale_set_scale_fn p_node_scale, p_spr_scale;
static morale_set_scale_fn p_node_scaley, p_spr_scaley;
static morale_set_vis_fn p_node_vis, p_spr_vis;
static morale_set_opacity_fn p_node_opacity;
static morale_set_color_fn p_node_color;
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

// Korean in-battle morale popup palette
static const uint8_t MORALE_POP_CYAN[3] = {120, 240, 255};
static const uint8_t MORALE_POP_ORANGE[3] = {255, 185, 95};
static const uint8_t MORALE_POP_MUTED[3] = {178, 190, 205};
static const uint8_t MORALE_POP_DARK[3] = {10, 16, 28};
static const uint8_t MORALE_POP_GOLD[3] = {255, 232, 140};
static const uint8_t MORALE_POP_GAIN[3] = {120, 235, 255};
static const uint8_t MORALE_TOAST_ALLY_GAIN[3] = {220, 120, 255};
static const uint8_t MORALE_TOAST_ENEMY[3] = {255, 100, 90};
static const uint8_t MORALE_POP_LOSS[3] = {255, 130, 90};
static const uint8_t MORALE_POP_MISSION_BG[3] = {8, 40, 54};
static const uint8_t MORALE_POP_MISSION_BORDER[3] = {190, 164, 96};
static const uint8_t MORALE_POP_TAB_OFF_BG[3] = {24, 34, 44};
static const uint8_t MORALE_POP_TAB_ON_TXT[3] = {240, 255, 245};
static const uint8_t MORALE_POP_BTN_BG[3] = {18, 48, 74};
static const uint8_t MORALE_POP_BTN_BDR[3] = {110, 175, 220};
static const uint8_t MORALE_POP_BAR_BLUE[3] = {48, 110, 200};
static const uint8_t MORALE_POP_BAR_RED[3] = {214, 84, 44};
static const uint8_t MORALE_POP_SYM_RED[3] = {230, 70, 60};
static const uint8_t MORALE_POP_SYM_BLUE[3] = {90, 190, 255};
static const uint8_t MORALE_POP_ARROW_UP[3] = {80, 230, 130};
static const uint8_t MORALE_POP_ARROW_DOWN[3] = {240, 80, 70};
static const uint8_t MORALE_POP_MASK_BG[3] = {8, 20, 34};
static const uint8_t MORALE_POP_TAB_MASK_BG[3] = {4, 8, 16};
static const uint8_t MORALE_POP_MASK_RED[3] = {58, 6, 12};
static const uint8_t MORALE_POP_MASK_BLUE[3] = {6, 26, 82};

enum { MORALE_HUD_NONE = 0, MORALE_HUD_GL = 1, MORALE_HUD_FALLBACK = 2 };

static void *g_hud_scene;
static int g_hud_mode = MORALE_HUD_NONE;
static int g_hud_morale = -1;
static int g_hud_pending = -1;
static int g_hud_wh = -1;
static int g_hud_player_pct = -1;
static int g_hud_enemy_pct = -1;
static int g_hud_tick;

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

// Optional GL extras (never required for the core bar): end buff arrows (enemy/ally x up/down),
// the enemy-ready arrow, per-skill symbols and remaining-turn numbers (indexed by orig_idx 0..5).
enum { BUF_ENEMY_UP = 0, BUF_ENEMY_DOWN, BUF_ALLY_UP, BUF_ALLY_DOWN, BUF_NODE_COUNT };
static void *g_buff_nodes[BUF_NODE_COUNT];
static void *g_enemy_arrow_node;
static void *g_sym_enemy_nodes[6];
static void *g_sym_ally_nodes[6];
static void *g_num_enemy_nodes[6];
static void *g_num_ally_nodes[6];
static int g_num_enemy_cache[6];
static int g_num_ally_cache[6];

// Floating morale delta toasts (8-slot ring buffer; zero new symbols/assets).
// Placed on layer=10 (above units on layer=2 and skill name banner on layer=9, below menu/status windows on 32+).
#define MORALE_TOAST_LAYER        10
#define MORALE_TOAST_Z            (MORALE_Z + 100)
#define MORALE_DELTA_TOAST_MAX    8
#define MORALE_DELTA_TOAST_LIFE   84
#define MORALE_DELTA_TOAST_FADE   24
#define MORALE_DELTA_TOAST_RISE   40.0f
#define MORALE_DELTA_TOAST_STACK  28.0f
#define MORALE_DELTA_TOAST_FONT   28

typedef struct {
  void *node;
  float base_x;
  float base_cocos_y;
  int age;
  int side; // 0 = enemy (left, diff < 0), 1 = ally (right, diff > 0)
} morale_delta_toast;

static morale_delta_toast g_delta_toasts[MORALE_DELTA_TOAST_MAX];
static int g_delta_toast_next;
static int g_popup_open;

static void morale_node_set_visible(void *n, int vis) {
  if (!n) return;
  if (!p_node_vis) p_node_vis = (morale_set_vis_fn)exvkr_sym("_ZN7cocos2d4Node10setVisibleEb");
  if (p_node_vis) p_node_vis(n, vis ? 1 : 0);
}

static void morale_hud_set_visible(int vis) {
  int i;
  for (i = 0; i < GL_NODE_COUNT; i++) morale_node_set_visible(g_gl_nodes[i], vis);
  for (i = 0; i < FB_NODE_COUNT; i++) morale_node_set_visible(g_fb_nodes[i], vis);
  for (i = 0; i < BUF_NODE_COUNT; i++) morale_node_set_visible(g_buff_nodes[i], vis);
  morale_node_set_visible(g_enemy_arrow_node, vis);
  for (i = 0; i < 6; i++) {
    morale_node_set_visible(g_sym_enemy_nodes[i], vis);
    morale_node_set_visible(g_sym_ally_nodes[i], vis);
    morale_node_set_visible(g_num_enemy_nodes[i], vis);
    morale_node_set_visible(g_num_ally_nodes[i], vis);
  }
  for (i = 0; i < MORALE_DELTA_TOAST_MAX; i++) {
    morale_node_set_visible(g_delta_toasts[i].node, vis);
  }
}

static void morale_hud_draw(void *scene, int force);

static int morale_hud_visible(void) {
  return (g_morale_active && (g_hud_mode == MORALE_HUD_GL || g_hud_mode == MORALE_HUD_FALLBACK)) ? 1 : 0;
}

// Native Korean Will selection popup state (nodes live on MORALE_POPUP_LAYER, all Ref::retain()'d).
static int g_popup_skip_restore;
static void *g_popup_nodes[MORALE_POPUP_MAX_NODES];
static int g_popup_nnodes;
// r7u94: vertical scroll state for the three independent scroll groups
//   0 = tab0 enemy column (left), 1 = tab0 ally column (right), 2 = tab1 condition rows.
typedef struct {
  void *node;
  float base_x;
  float base_cocos_y;
  float item_top_y;
  float item_bot_y;
  int group;
  uint8_t is_sprite;
} morale_scroll_node;
static morale_scroll_node g_scroll_nodes[MORALE_POPUP_MAX_NODES];
static int g_scroll_nnodes;
static int g_scroll_ctx_group = -1;
static float g_scroll_ctx_top;
static float g_scroll_ctx_bot;
static float g_popup_scroll_enemy;
static float g_popup_scroll_ally;
static float g_popup_scroll_cond;
static float g_popup_scroll_max_enemy;
static float g_popup_scroll_max_ally;
static float g_popup_scroll_max_cond;
static void *g_scroll_thumb_node[3];
static float g_scroll_thumb_x[3];
static float g_scroll_thumb_base_y[3];
static float g_scroll_thumb_travel[3];
static float g_touch_start_x;
static float g_touch_start_y;
static float g_touch_start_scroll;
static int g_touch_start_group = -1;
static int g_touch_dragged;
static void *g_popup_panel_node;
static void *g_popup_close_node;
static void *g_popup_row_nodes[8]; // player (right column) card rects only; enemy cards are view-only
static int g_popup_row_will_idx[8];
static void *g_popup_tab_nodes[2];
static int g_popup_tab; // 0 = 사기 어빌리티, 1 = 사기 변동 조건
static int g_popup_help; // footer help tips toggled by tuto_help_icon1
static int g_popup_nrows;
static morale_popup_layout g_popup_layout;
static void *g_touch_owned;
static int g_touch_started_in_popup; // 1 only when touch_began occurred while popup was open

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
  if (!p_node_vis) p_node_vis = (morale_set_vis_fn)exvkr_sym("_ZN7cocos2d4Node10setVisibleEb");
}

static int morale_gl_resolve(void) {
  if (g_gl_sym_state) return g_gl_sym_state > 0;
  morale_resolve_common();
  p_add = (morale_add_fn)exvkr_sym("_ZN9GameLayer8addChildEiiPN7cocos2d4NodeE");
  p_spr_create = (morale_spr_create_fn)exvkr_sym(
      "_ZN7cocos2d6Sprite6createERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE");
  p_node_get_size = (morale_get_size_fn)exvkr_sym("_ZNK7cocos2d4Node14getContentSizeEv");
  if (!p_node_get_size) EXVKR_LOG("JP_MORALE getContentSize (_ZNK7cocos2d4Node14getContentSizeEv) unresolved");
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
  p_node_scale = (morale_set_scale_fn)exvkr_sym("_ZN7cocos2d4Node8setScaleEf");
  p_node_scaley = (morale_set_scale_fn)exvkr_sym("_ZN7cocos2d4Node9setScaleYEf");
  p_node_vis = (morale_set_vis_fn)exvkr_sym("_ZN7cocos2d4Node10setVisibleEb");
  p_node_opacity = (morale_set_opacity_fn)exvkr_sym("_ZN7cocos2d4Node10setOpacityEh");
  p_node_color = (morale_set_color_fn)exvkr_sym("_ZN7cocos2d10__NodeRGBA8setColorERKNS_7Color3BE");
  // Prefer Sprite's virtual overrides for Sprite* nodes when present (fall back to Node::* if absent).
  p_spr_anchor = (morale_set_anchor_fn)exvkr_sym("_ZN7cocos2d6Sprite14setAnchorPointERKNS_4Vec2E");
  p_spr_pos = (morale_set_pos_fn)exvkr_sym("_ZN7cocos2d6Sprite11setPositionEff");
  p_spr_scalex = (morale_set_scalex_fn)exvkr_sym("_ZN7cocos2d6Sprite9setScaleXEf");
  p_spr_scale = (morale_set_scale_fn)exvkr_sym("_ZN7cocos2d6Sprite8setScaleEf");
  p_spr_scaley = (morale_set_scale_fn)exvkr_sym("_ZN7cocos2d6Sprite9setScaleYEf");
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
static void morale_spr_scaley(void *spr, float sy) {
  morale_set_scale_fn fn = p_spr_scaley ? p_spr_scaley : p_node_scaley;
  if (spr && fn) fn(spr, sy);
}
static void morale_spr_scale(void *spr, float s) {
  morale_set_scale_fn fn = p_spr_scale ? p_spr_scale : p_node_scale;
  if (spr && fn) fn(spr, s);
}
static void morale_spr_vis(void *spr, int vis) {
  (p_spr_vis ? p_spr_vis : p_node_vis)(spr, vis ? 1 : 0);
}
static void morale_node_opacity(void *n, uint8_t op) {
  if (n && p_node_opacity) p_node_opacity(n, op);
}
static void morale_node_tint(void *n, uint8_t r, uint8_t g, uint8_t b) {
  morale_color3 c;
  if (!n || !p_node_color) return;
  c.r = r;
  c.g = g;
  c.b = b;
  p_node_color(n, &c);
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

static void morale_popup_close(void) {
  void *layer = p_layer ? p_layer() : NULL;
  void *expected_parent = (layer && p_get_layer) ? p_get_layer(layer, MORALE_POPUP_LAYER) : NULL;
  int i;
  int was_open = g_popup_open;
  for (i = 0; i < g_popup_nnodes; i++) {
    morale_release_node_layer(layer, MORALE_POPUP_LAYER, expected_parent, &g_popup_nodes[i]);
  }
  g_popup_nnodes = 0;
  g_scroll_nnodes = 0;
  g_scroll_ctx_group = -1;
  for (i = 0; i < 3; i++) {
    g_scroll_thumb_node[i] = NULL;
    g_scroll_thumb_x[i] = 0.0f;
    g_scroll_thumb_base_y[i] = 0.0f;
    g_scroll_thumb_travel[i] = 0.0f;
  }
  g_popup_scroll_max_enemy = 0.0f;
  g_popup_scroll_max_ally = 0.0f;
  g_popup_scroll_max_cond = 0.0f;
  g_touch_dragged = 0;
  g_touch_start_group = -1;
  g_popup_open = 0;
  g_popup_panel_node = NULL;
  g_popup_close_node = NULL;
  g_popup_nrows = 0;
  for (i = 0; i < 8; i++) {
    g_popup_row_nodes[i] = NULL;
    g_popup_row_will_idx[i] = 0;
  }
  g_popup_tab_nodes[0] = NULL;
  g_popup_tab_nodes[1] = NULL;
  if (was_open && !g_popup_skip_restore) {
    if (g_hud_scene && g_hud_mode != MORALE_HUD_NONE) {
      morale_hud_draw(g_hud_scene, 1);
    } else {
      morale_hud_set_visible(1);
    }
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
  if (g_popup_open) {
    g_popup_skip_restore = 1;
    morale_popup_close();
    g_popup_skip_restore = 0;
  }
  morale_hud_set_visible(1);
  for (i = 0; i < BUF_NODE_COUNT; i++) morale_release_node(layer, expected_parent, &g_buff_nodes[i]);
  morale_release_node(layer, expected_parent, &g_enemy_arrow_node);
  for (i = 0; i < 6; i++) {
    morale_release_node(layer, expected_parent, &g_sym_enemy_nodes[i]);
    morale_release_node(layer, expected_parent, &g_sym_ally_nodes[i]);
    morale_release_node(layer, expected_parent, &g_num_enemy_nodes[i]);
    morale_release_node(layer, expected_parent, &g_num_ally_nodes[i]);
    g_num_enemy_cache[i] = -1;
    g_num_ally_cache[i] = -1;
  }
  for (i = 0; i < GL_NODE_COUNT; i++) morale_release_node(layer, expected_parent, &g_gl_nodes[i]);
  for (i = 0; i < FB_NODE_COUNT; i++) morale_release_node(layer, expected_parent, &g_fb_nodes[i]);
  {
    void *toast_parent = (layer && p_get_layer) ? p_get_layer(layer, MORALE_TOAST_LAYER) : NULL;
    for (i = 0; i < MORALE_DELTA_TOAST_MAX; i++) {
      morale_release_node_layer(layer, MORALE_TOAST_LAYER, toast_parent, &g_delta_toasts[i].node);
      g_delta_toasts[i].age = 0;
      g_delta_toasts[i].side = 0;
    }
  }
  g_delta_toast_next = 0;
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
  for (i = 0; i < BUF_NODE_COUNT; i++) {
    if (g_buff_nodes[i] && p_node_parent(g_buff_nodes[i]) == NULL) return 1;
  }
  if (g_enemy_arrow_node && p_node_parent(g_enemy_arrow_node) == NULL) return 1;
  for (i = 0; i < 6; i++) {
    if ((g_sym_enemy_nodes[i] && p_node_parent(g_sym_enemy_nodes[i]) == NULL) ||
        (g_sym_ally_nodes[i] && p_node_parent(g_sym_ally_nodes[i]) == NULL) ||
        (g_num_enemy_nodes[i] && p_node_parent(g_num_enemy_nodes[i]) == NULL) ||
        (g_num_ally_nodes[i] && p_node_parent(g_num_ally_nodes[i]) == NULL))
      return 1;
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
  for (i = 0; i < BUF_NODE_COUNT; i++) {
    if (g_buff_nodes[i] && p_node_parent(g_buff_nodes[i]) == NULL) {
      p_add(layer, MORALE_LAYER, MORALE_Z + 6, g_buff_nodes[i]);
      reattached = 1;
    }
  }
  if (g_enemy_arrow_node && p_node_parent(g_enemy_arrow_node) == NULL) {
    p_add(layer, MORALE_LAYER, MORALE_Z + 6, g_enemy_arrow_node);
    reattached = 1;
  }
  for (i = 0; i < 6; i++) {
    if (g_sym_enemy_nodes[i] && p_node_parent(g_sym_enemy_nodes[i]) == NULL) {
      p_add(layer, MORALE_LAYER, MORALE_Z + 7, g_sym_enemy_nodes[i]);
      reattached = 1;
    }
    if (g_sym_ally_nodes[i] && p_node_parent(g_sym_ally_nodes[i]) == NULL) {
      p_add(layer, MORALE_LAYER, MORALE_Z + 7, g_sym_ally_nodes[i]);
      reattached = 1;
    }
    if (g_num_enemy_nodes[i] && p_node_parent(g_num_enemy_nodes[i]) == NULL) {
      p_add(layer, MORALE_LAYER, MORALE_Z + 8, g_num_enemy_nodes[i]);
      reattached = 1;
    }
    if (g_num_ally_nodes[i] && p_node_parent(g_num_ally_nodes[i]) == NULL) {
      p_add(layer, MORALE_LAYER, MORALE_Z + 8, g_num_ally_nodes[i]);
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
  // Left enemy % label sits in the upper-left slot and right ally % label in the lower-right slot so
  // the high-threshold ally symbols (150/180% hang below the bar's lower row) never collide with 112%.
  float y_lbl_e = morale_bar_y_gl(wh, g->offset_y, 7.0f);
  float y_lbl_p = morale_bar_y_gl(wh, g->offset_y, 34.0f);
  char buf[16];
  morale_str s;

  if (reposition_all) {
    morale_spr_pos(g_gl_nodes[GL_BLUE], 32.0f, y_bar);
    morale_spr_pos(g_gl_nodes[GL_RED], 32.0f, y_bar);
    morale_spr_pos(g_gl_nodes[GL_FRAME], 0.0f, y_frame);
    morale_spr_pos(g_gl_nodes[GL_MIDMARKER], 307.0f, y_mid);
    p_node_pos(g_gl_nodes[GL_LBL_RED], 36.0f, y_lbl_e);
    p_node_pos(g_gl_nodes[GL_LBL_BLUE], 604.0f, y_lbl_p);
  }
  // Keep the core bar visible when repositioned after closing the morale popup (which hides the HUD).
  morale_node_set_visible(g_gl_nodes[GL_BLUE], 1);
  morale_node_set_visible(g_gl_nodes[GL_RED], 1);
  morale_node_set_visible(g_gl_nodes[GL_FRAME], 1);
  morale_node_set_visible(g_gl_nodes[GL_INDICATOR], 1);
  morale_node_set_visible(g_gl_nodes[GL_LBL_RED], 1);
  morale_node_set_visible(g_gl_nodes[GL_LBL_BLUE], 1);
  // The extracted moralebar_middlemarker art is the protruding "^ 0" glyph; keep the clean moving
  // X divider (GL_INDICATOR) and never draw the confusing fixed 0 marker.
  morale_spr_vis(g_gl_nodes[GL_MIDMARKER], 0);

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


// ---- Optional GL extras: symbols, enemy arrow, remaining-turn numbers, end buff arrows ----
// Each node is created only when its loose file exists AND Sprite/Label creation succeeds;
// a failure leaves that slot NULL and is skipped everywhere (core bar is never disabled).
// Measured native sizes: mb_icon_* = 49x49 (shown 28x28, scale 28/49 so the shape stays
// identifiable over the shrunk number), mb_arrow_red = 48x32 (28/48), morale_num_20 glyphs
// are 22px tall shown at 0.58 (~13px), buff arrows are native 34x57 / 29x54 shown 28px tall.
#define MORALE_SYM_BASE_SCALE   (28.0f / 49.0f)
#define MORALE_NUM_SCALE        0.58f
#define MORALE_BUFF_UP_SCALE    (28.0f / 57.0f)
#define MORALE_BUFF_DOWN_SCALE  (28.0f / 54.0f)
#define MORALE_EARROW_BASE_SCALE (28.0f / 48.0f)

static void *morale_make_sprite_optional(const char *name) {
  char path[512];
  if (!morale_asset_path(path, sizeof path, name) || !exvkr_file_exists(path)) return NULL;
  return morale_make_sprite(name);
}

static void *morale_make_bmfont_optional(const char *fnt_name, const char *text) {
  char path[512];
  if (!morale_asset_path(path, sizeof path, fnt_name) || !exvkr_file_exists(path)) return NULL;
  return morale_make_bmfont(fnt_name, text, 1); // TextHAlignment::CENTER
}

static void morale_gl_create_extras(void *layer) {
  static const morale_vec2 kAnchCC2 = {0.5f, 0.5f};
  static const char *const kShapes[6] = {"circle", "square", "triangle", "pentagon", "star", "leaf"};
  int i;
  g_buff_nodes[BUF_ENEMY_UP] = morale_make_sprite_optional("morale_arrow_up.png");
  g_buff_nodes[BUF_ENEMY_DOWN] = morale_make_sprite_optional("morale_arrow_down.png");
  g_buff_nodes[BUF_ALLY_UP] = morale_make_sprite_optional("morale_arrow_up.png");
  g_buff_nodes[BUF_ALLY_DOWN] = morale_make_sprite_optional("morale_arrow_down.png");
  if (g_buff_nodes[BUF_ENEMY_UP]) morale_spr_anchor(g_buff_nodes[BUF_ENEMY_UP], &kAnchCC2);
  if (g_buff_nodes[BUF_ENEMY_DOWN]) morale_spr_anchor(g_buff_nodes[BUF_ENEMY_DOWN], &kAnchCC2);
  if (g_buff_nodes[BUF_ALLY_UP]) morale_spr_anchor(g_buff_nodes[BUF_ALLY_UP], &kAnchCC2);
  if (g_buff_nodes[BUF_ALLY_DOWN]) morale_spr_anchor(g_buff_nodes[BUF_ALLY_DOWN], &kAnchCC2);
  for (i = 0; i < BUF_NODE_COUNT; i++) {
    if (g_buff_nodes[i]) {
      morale_spr_scale(g_buff_nodes[i],
                       (i == BUF_ENEMY_DOWN || i == BUF_ALLY_DOWN) ? MORALE_BUFF_DOWN_SCALE : MORALE_BUFF_UP_SCALE);
      p_ref_retain(g_buff_nodes[i]);
      p_add(layer, MORALE_LAYER, MORALE_Z + 6, g_buff_nodes[i]);
    }
  }
  g_enemy_arrow_node = morale_make_sprite_optional("mb_arrow_red.png");
  if (g_enemy_arrow_node) {
    morale_spr_anchor(g_enemy_arrow_node, &kAnchCC2);
    morale_spr_scale(g_enemy_arrow_node, MORALE_EARROW_BASE_SCALE);
    p_ref_retain(g_enemy_arrow_node);
    p_add(layer, MORALE_LAYER, MORALE_Z + 6, g_enemy_arrow_node);
  }
  for (i = 0; i < 6; i++) {
    char name[64];
    snprintf(name, sizeof name, "mb_icon_blue_%s.png", kShapes[i]);
    g_sym_ally_nodes[i] = morale_make_sprite_optional(name);
    if (g_sym_ally_nodes[i]) {
      morale_spr_anchor(g_sym_ally_nodes[i], &kAnchCC2);
      morale_spr_scale(g_sym_ally_nodes[i], MORALE_SYM_BASE_SCALE);
      p_ref_retain(g_sym_ally_nodes[i]);
      p_add(layer, MORALE_LAYER, MORALE_Z + 7, g_sym_ally_nodes[i]);
    }
    snprintf(name, sizeof name, "mb_icon_red_%s.png", kShapes[i]);
    g_sym_enemy_nodes[i] = morale_make_sprite_optional(name);
    if (g_sym_enemy_nodes[i]) {
      morale_spr_anchor(g_sym_enemy_nodes[i], &kAnchCC2);
      morale_spr_scale(g_sym_enemy_nodes[i], MORALE_SYM_BASE_SCALE);
      p_ref_retain(g_sym_enemy_nodes[i]);
      p_add(layer, MORALE_LAYER, MORALE_Z + 7, g_sym_enemy_nodes[i]);
    }
    g_num_ally_nodes[i] = morale_make_bmfont_optional("morale_num_20.fnt", "0");
    if (g_num_ally_nodes[i]) {
      p_node_anchor(g_num_ally_nodes[i], &kAnchCC2);
      if (p_node_scale) p_node_scale(g_num_ally_nodes[i], MORALE_NUM_SCALE);
      p_ref_retain(g_num_ally_nodes[i]);
      p_add(layer, MORALE_LAYER, MORALE_Z + 8, g_num_ally_nodes[i]);
    }
    g_num_enemy_nodes[i] = morale_make_bmfont_optional("morale_num_20.fnt", "0");
    if (g_num_enemy_nodes[i]) {
      p_node_anchor(g_num_enemy_nodes[i], &kAnchCC2);
      if (p_node_scale) p_node_scale(g_num_enemy_nodes[i], MORALE_NUM_SCALE);
      p_ref_retain(g_num_enemy_nodes[i]);
      p_add(layer, MORALE_LAYER, MORALE_Z + 8, g_num_enemy_nodes[i]);
    }
    if (g_num_ally_nodes[i]) p_node_vis(g_num_ally_nodes[i], 0);
    if (g_num_enemy_nodes[i]) p_node_vis(g_num_enemy_nodes[i], 0);
    g_num_ally_cache[i] = -1;
    g_num_enemy_cache[i] = -1;
  }
}

static void morale_gl_apply_extras(int wh, const morale_bar_geom *g) {
  // ANCHOR_MIDDLE (CC) positions are CENTERS, so use center td values: enemy sym/num
  // centered at 12 (upper bar, clear of the 17 label line), ally sym/num at 37 (just
  // below the bar frame, clear of 112%/88%); buff arrows centered on the bar middle (22).
  float y_buf = morale_bar_y_gl(wh, g->offset_y, 22.0f);
  float y_sym_e = morale_bar_y_gl(wh, g->offset_y, 12.0f);
  float y_earrow = morale_bar_y_gl(wh, g->offset_y, 11.0f); // stays aligned with enemy sym center
  float y_sym_a = morale_bar_y_gl(wh, g->offset_y, 37.0f);
  float y_num_e = y_sym_e;
  float y_num_a = y_sym_a;
  int phase = g_hud_tick % 60;
  float wave = (phase < 30) ? (float)phase / 30.0f : (float)(60 - phase) / 30.0f;
  int enemy_state = 0, ally_state = 0, pct, i, wcnt = 0, dcnt = 0, first_ready_e_x_set = 0;
  float first_ready_e_x = 0.0f;
  const morale_action_def *wills, *despairs = NULL;

  pct = morale_pct(g_morale, g_morale_max);
  morale_buff_arrow_states(pct, 0, 0, &enemy_state, &ally_state);
  {
    float ax_left, ax_right;
    morale_hud_buff_arrow_x(&ax_left, &ax_right);
    if (g_buff_nodes[BUF_ENEMY_UP]) {
      morale_spr_pos(g_buff_nodes[BUF_ENEMY_UP], ax_left, y_buf);
      morale_spr_vis(g_buff_nodes[BUF_ENEMY_UP], enemy_state == 1);
    }
    if (g_buff_nodes[BUF_ENEMY_DOWN]) {
      morale_spr_pos(g_buff_nodes[BUF_ENEMY_DOWN], ax_left, y_buf);
      morale_spr_vis(g_buff_nodes[BUF_ENEMY_DOWN], enemy_state == 2);
    }
    if (g_buff_nodes[BUF_ALLY_UP]) {
      morale_spr_pos(g_buff_nodes[BUF_ALLY_UP], ax_right, y_buf);
      morale_spr_vis(g_buff_nodes[BUF_ALLY_UP], ally_state == 1);
    }
    if (g_buff_nodes[BUF_ALLY_DOWN]) {
      morale_spr_pos(g_buff_nodes[BUF_ALLY_DOWN], ax_right, y_buf);
      morale_spr_vis(g_buff_nodes[BUF_ALLY_DOWN], ally_state == 2);
    }
  }

  wills = morale_get_wills(&wcnt);
  if (wills) {
    for (i = 0; i < wcnt && i < 8; i++) {
      int idx = morale_skill_shape_index((int)wills[i].skill_id, i, 0);
      int field, cd, ready;
      float x;
      char buf[16];
      morale_str s;
      if (idx < 0) continue;
      field = (int)wills[i].threshold;
      cd = (int)g_will_cd[i];
      ready = morale_skill_ready(g_morale, g_morale_max, 1, field) && cd == 0;
      x = morale_skill_icon_x(g_morale_max, field);
      if (g_sym_ally_nodes[idx]) {
        uint8_t op = 255, tr = 255, tg = 255, tb = 255;
        morale_hud_sym_style(ready, &op, &tr, &tg, &tb);
        morale_spr_pos(g_sym_ally_nodes[idx], x, y_sym_a);
        morale_node_opacity(g_sym_ally_nodes[idx], op);
        morale_node_tint(g_sym_ally_nodes[idx], tr, tg, tb);
        morale_spr_scale(g_sym_ally_nodes[idx], morale_hud_sym_scale(ready, MORALE_SYM_BASE_SCALE, wave));
        morale_spr_vis(g_sym_ally_nodes[idx], 1);
      }
      if (g_num_ally_nodes[idx]) {
        p_node_pos(g_num_ally_nodes[idx], x, y_num_a);
        if (morale_hud_show_cd(cd)) {
          if (cd != g_num_ally_cache[idx]) {
            snprintf(buf, sizeof buf, "%d", cd);
            morale_str_make(&s, buf);
            p_lbl_set_str(g_num_ally_nodes[idx], s.raw);
            morale_str_free(&s);
            g_num_ally_cache[idx] = cd;
          }
          morale_node_tint(g_num_ally_nodes[idx], 255, 235, 170);
          p_node_vis(g_num_ally_nodes[idx], 1);
        } else {
          p_node_vis(g_num_ally_nodes[idx], 0);
        }
      }
    }
  }
  if (g_mission && g_mission->despair_cnt > 0) {
    despairs = &kMoraleActions[g_mission->despair_off];
    dcnt = (int)g_mission->despair_cnt;
  }
  if (despairs) {
    for (i = 0; i < dcnt && i < 8; i++) {
      int idx = morale_skill_shape_index((int)despairs[i].skill_id, i, 1);
      int field, cd, ready;
      float x;
      char buf[16];
      morale_str s;
      if (idx < 0) continue;
      field = g_morale_max - (int)despairs[i].threshold;
      cd = (int)g_despair_cd[i];
      ready = morale_skill_ready(g_morale, g_morale_max, 0, field) && cd == 0;
      x = morale_skill_icon_x(g_morale_max, field);
      if (ready && !first_ready_e_x_set) {
        first_ready_e_x = x;
        first_ready_e_x_set = 1;
      }
      if (g_sym_enemy_nodes[idx]) {
        uint8_t op = 255, tr = 255, tg = 255, tb = 255;
        morale_hud_sym_style(ready, &op, &tr, &tg, &tb);
        morale_spr_pos(g_sym_enemy_nodes[idx], x, y_sym_e);
        morale_node_opacity(g_sym_enemy_nodes[idx], op);
        morale_node_tint(g_sym_enemy_nodes[idx], tr, tg, tb);
        morale_spr_scale(g_sym_enemy_nodes[idx], morale_hud_sym_scale(ready, MORALE_SYM_BASE_SCALE, wave));
        morale_spr_vis(g_sym_enemy_nodes[idx], 1);
      }
      if (g_num_enemy_nodes[idx]) {
        p_node_pos(g_num_enemy_nodes[idx], x, y_num_e);
        if (morale_hud_show_cd(cd)) {
          if (cd != g_num_enemy_cache[idx]) {
            snprintf(buf, sizeof buf, "%d", cd);
            morale_str_make(&s, buf);
            p_lbl_set_str(g_num_enemy_nodes[idx], s.raw);
            morale_str_free(&s);
            g_num_enemy_cache[idx] = cd;
          }
          morale_node_tint(g_num_enemy_nodes[idx], 255, 235, 170);
          p_node_vis(g_num_enemy_nodes[idx], 1);
        } else {
          p_node_vis(g_num_enemy_nodes[idx], 0);
        }
      }
    }
  }
  if (g_enemy_arrow_node) {
    if (first_ready_e_x_set) {
      morale_spr_pos(g_enemy_arrow_node, first_ready_e_x, y_earrow);
      morale_spr_vis(g_enemy_arrow_node, 1);
    } else {
      morale_spr_vis(g_enemy_arrow_node, 0);
    }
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
  // r7u89 contrast: extracted morale_num_blue/red have mid-luminance complementary fills
  // (blue on red bar ~1.0-1.8:1, red on blue bar ~1.1-1.4:1). Use the white-core / black-outline
  // morale_num_20 atlas (recolored at extraction) scaled to 15px for both labels:
  // white vs red/blue fills ~3.4-5.5:1 plus black outline (~3.8-6.1:1).
  nodes[GL_LBL_RED] = morale_make_bmfont("morale_num_20.fnt", red_txt, 0);   // TextHAlignment::LEFT
  nodes[GL_LBL_BLUE] = morale_make_bmfont("morale_num_20.fnt", blue_txt, 2); // TextHAlignment::RIGHT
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
  if (p_node_scale) {
    if (nodes[GL_LBL_RED]) p_node_scale(nodes[GL_LBL_RED], 15.0f / 22.0f);
    if (nodes[GL_LBL_BLUE]) p_node_scale(nodes[GL_LBL_BLUE], 15.0f / 22.0f);
  }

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
  morale_gl_create_extras(layer);
  morale_gl_apply_extras(wh, g);

  g_hud_mode = MORALE_HUD_GL;
  g_hud_scene = scene;
  EXVKR_LOG("JP_MORALE GL MoraleBarUIObj created scene=%p wh=%d layer=%d z=%d getContentSize=%s", scene, wh,
            MORALE_LAYER, MORALE_Z, p_node_get_size ? "ok" : "missing");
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
  snprintf(text, sizeof text, "사기 %3d%%", pct);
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

static void *morale_popup_push(void *n, int is_sprite) {
  if (!n) return NULL;
  if (g_popup_nnodes < MORALE_POPUP_MAX_NODES) {
    if (p_ref_retain) p_ref_retain(n);
    g_popup_nodes[g_popup_nnodes++] = n;
    if (g_scroll_ctx_group >= 0 && g_scroll_nnodes < MORALE_POPUP_MAX_NODES && p_node_get_x && p_node_get_y) {
      morale_scroll_node *sn = &g_scroll_nodes[g_scroll_nnodes++];
      sn->node = n;
      sn->base_x = p_node_get_x(n);
      sn->base_cocos_y = p_node_get_y(n);
      sn->item_top_y = g_scroll_ctx_top;
      sn->item_bot_y = g_scroll_ctx_bot;
      sn->group = g_scroll_ctx_group;
      sn->is_sprite = is_sprite ? 1 : 0;
    }
    return n;
  }
  if (p_layer && p_rm) {
    void *layer = p_layer();
    if (layer) p_rm(layer, MORALE_POPUP_LAYER, n);
  }
  return NULL;
}

static void morale_popup_label_a(void *scene, const char *text, float x, float y, const uint8_t *col, int size,
                                 int align, int depth) {
  morale_str str;
  void *n;
  if (!scene || !text || !text[0] || !p_label) return;
  // r7u92/r7u94: the measured ~5.3px ink-above-anchor bias belongs ONLY to top-anchored labels
  // (align1/2/3) so their y is the visual top; vertical-centre labels (align4/5/6) are already
  // centred by StringLabel and must NOT receive the bias (it pushed ribbons/tabs/deltas onto borders).
  if (morale_popup_label_uses_y_bias(align)) y += MORALE_POPUP_LABEL_Y_BIAS;
  morale_str_make(&str, text);
  n = p_label(scene, MORALE_POPUP_LAYER, str.raw, x, y, col, align, size, depth);
  morale_str_free(&str);
  morale_popup_push(n, 0);
}

static void morale_popup_shadow_label(void *scene, const char *text, float x, float y, const uint8_t *col, int size,
                                      int align, int depth) {
  morale_popup_label_a(scene, text, x + 1.5f, y + 1.5f, MORALE_POP_DARK, size, align, depth);
  morale_popup_label_a(scene, text, x, y, col, size, align, depth + 1);
}

static void *morale_popup_fill(float x, float y, float w, float h, const uint8_t *col, int depth, int alpha) {
  if (!p_rect || w <= 0.0f || h <= 0.0f) return NULL;
  return morale_popup_push(p_rect(MORALE_POPUP_LAYER, x, y, w, h, col, depth, alpha, 0), 0);
}

static void *morale_popup_panel(float x, float y, float w, float h, const uint8_t *fill, const uint8_t *border,
                                int depth) {
  morale_popup_fill(x - 2.0f, y - 2.0f, w + 4.0f, h + 4.0f, border, depth, 255);
  return morale_popup_fill(x, y, w, h, fill, depth + 1, 245);
}

// LayoutUtils::createGameSpriteByImage — independently resolved here (same symbol jp_cow.c uses as
// p_spr_img; iOS ios_addr_map status "high" for both overloads). NULL-safe: every caller skips
// sprite art and keeps the rect fallback when the symbol or the loose file is unavailable.
static void morale_popup_resolve_spr_img(void) {
  if (!p_spr_img) {
    p_spr_img = (morale_spr_img_fn)exvkr_sym("_ZN11LayoutUtils23createGameSpriteByImageEPKciffffiRKN7cocos2d4Vec2E");
  }
}

// Popup backdrop/card/tab art uses the verified morale_make_sprite() path (cocos2d::Sprite::create(abs))
// instead of LayoutUtils::createGameSpriteByImage, whose UIKO index loader returns a non-NULL empty object
// on failure and left every popup asset invisible. Skills icons keep the p_spr_img path above.
static void *morale_popup_asset_sprite(const char *name, float x, float y, float w, float h, int z) {
  static const morale_vec2 kAnchorTL = {0.0f, 1.0f};
  char path[512];
  void *spr, *layer;
  const morale_size *psz;
  morale_size sz;
  int wh;
  if (!name || !p_spr_create || !p_node_get_size) return NULL;
  if (!morale_asset_path(path, sizeof path, name) || !exvkr_file_exists(path)) return NULL;
  if (!p_layer || !p_add || !p_wh || !(p_spr_anchor || p_node_anchor) || !(p_spr_pos || p_node_pos) ||
      !(p_spr_scalex || p_node_scalex) || !(p_spr_scaley || p_node_scaley)) {
    return NULL;
  }
  layer = p_layer();
  wh = p_wh();
  if (!layer || wh <= 0) return NULL;
  spr = morale_make_sprite(name);
  if (!spr) return NULL;
  psz = p_node_get_size(spr);
  if (!psz || !(psz->w > 0.0f) || !(psz->h > 0.0f)) return NULL; // keep rect fallback when texture is invalid
  sz = *psz;
  morale_spr_anchor(spr, &kAnchorTL);
  morale_spr_scalex(spr, w / sz.w);
  morale_spr_scaley(spr, h / sz.h);
  morale_spr_pos(spr, x, (float)wh - y); // top-down layout (x, y) -> bottom-left cocos origin
  if (!morale_popup_push(spr, 1)) return NULL;
  p_add(layer, MORALE_POPUP_LAYER, z, spr);
  return spr;
}

static void morale_popup_skill_icon(const char *icon_file, float x, float y, float w, float h, int z) {
  static const morale_vec2 kAnchorTL = {0.0f, 1.0f};
  if (!icon_file || !icon_file[0] || !p_spr_img) return; // NULL-safe: shape symbol + text still show
  morale_popup_push(p_spr_img(icon_file, MORALE_POPUP_LAYER, x, y, w, h, z, &kAnchorTL), 1);
}

// One morale bar threshold symbol inside the popup (or HUD); cd > 0 draws a white number, cd == 0 hides it.
static void morale_popup_bar_symbol(void *scene, int is_enemy, int shape_idx, float x, float y_center, int cd, int z) {
  char sym[64];
  float sz = 28.0f;
  const uint8_t *fb = is_enemy ? MORALE_POP_SYM_RED : MORALE_POP_SYM_BLUE;
  snprintf(sym, sizeof sym, "mb_icon_%s_%s.png", is_enemy ? "red" : "blue", morale_symbol_shape(shape_idx));
  if (!morale_popup_asset_sprite(sym, x - sz * 0.5f, y_center - sz * 0.5f, sz, sz, z)) {
    morale_popup_fill(x - sz * 0.42f, y_center - sz * 0.42f, sz * 0.84f, sz * 0.84f, fb, z, 235);
  }
  if (cd > 0) {
    char cbuf[16];
    snprintf(cbuf, sizeof cbuf, "%d", cd);
    morale_popup_shadow_label(scene, cbuf, x, y_center, MORALE_POP_GOLD, 13, 5, z + 1);
  }
}

// One two-column morale ability card (layout_moralepageabilities).
static void morale_popup_draw_card(void *scene, int row, const morale_action_def *act, int orig, int is_enemy,
                                   float x, float y, float w, float h, int cd) {
  const morale_will_text *wt =
      is_enemy ? morale_despair_text_lookup(act->skill_id) : morale_will_text_lookup(act->skill_id);
  const char *name_ko = (wt && wt->name_ko && wt->name_ko[0]) ? wt->name_ko : (is_enemy ? "적 어빌리티" : "아군 어빌리티");
  const char *desc_ko = (wt && wt->desc_ko) ? wt->desc_ko : "";
  const uint8_t *title_col, *desc_col, *stat_col;
  morale_popup_card_geom cg;
  float ty_name, ty_desc, ty_stat, desc_pitch;
  int field, met, ready, req_pct, req_raw, nlines, li, status_code;
  char sym[64], status[64];
  char lines[3][MORALE_WRAP_LINE_CAP];
  void *hit;

  if (is_enemy) {
    field = g_morale_max - (int)act->threshold;
    met = morale_skill_ready(g_morale, g_morale_max, 0, field);
    ready = met && cd == 0;
    req_raw = (int)act->threshold;
  } else {
    field = (int)act->threshold;
    met = morale_skill_ready(g_morale, g_morale_max, 1, field);
    ready = met && cd == 0;
    req_raw = (int)act->threshold;
  }
  req_pct = morale_pct(req_raw, g_morale_max);
  morale_popup_card_geom_compute(x, y, w, h, is_enemy, &cg);

  // Card frame sprite (official monster_ability_btn1 / button_item1) or dark panel fallback.
  hit = NULL;
  if (is_enemy) {
    hit = morale_popup_asset_sprite("monster_ability_btn1.png", x, y, w, h, MORALE_POPUP_Z + 10);
    if (!hit) hit = morale_popup_panel(x, y, w, h, MORALE_POP_TAB_OFF_BG, MORALE_POP_ORANGE, MORALE_POPUP_Z + 10);
    title_col = ready ? MORALE_POP_GOLD : MORALE_POP_ORANGE;
    desc_col = MORALE_POP_MUTED;
    stat_col = (cd > 0) ? MORALE_POP_ORANGE : (ready ? MORALE_POP_GOLD : MORALE_POP_MUTED);
  } else {
    hit = morale_popup_asset_sprite("button_item1.png", x, y, w, h, MORALE_POPUP_Z + 10);
    if (!hit) hit = morale_popup_panel(x, y, w, h, MORALE_POP_TAB_OFF_BG, MORALE_POP_BTN_BDR, MORALE_POPUP_Z + 10);
    if (!ready) morale_popup_fill(x + 2.0f, y + 2.0f, w - 4.0f, h - 4.0f, MORALE_POP_DARK, MORALE_POPUP_Z + 11, 70);
    title_col = ready ? MORALE_POP_CYAN : MORALE_POP_MUTED;
    desc_col = ready ? MORALE_POP_TAB_ON_TXT : MORALE_POP_MUTED;
    stat_col = (cd > 0) ? MORALE_POP_ORANGE : (ready ? MORALE_POP_GOLD : MORALE_POP_MUTED);
    g_popup_row_nodes[row] = hit;
    g_popup_row_will_idx[row] = orig;
  }

  morale_popup_skill_icon(morale_action_icon_file(act->skill_id), cg.icon_x, cg.icon_y, cg.icon_sz, cg.icon_sz,
                          MORALE_POPUP_Z + 12);
  {
    snprintf(sym, sizeof sym, "mb_icon_%s_%s.png", is_enemy ? "red" : "blue", morale_symbol_shape(orig));
    if (!morale_popup_asset_sprite(sym, cg.sym_x, cg.sym_y, cg.sym_sz, cg.sym_sz, MORALE_POPUP_Z + 13)) {
      morale_popup_fill(cg.sym_x, cg.sym_y, cg.sym_sz * 0.7f, cg.sym_sz * 0.7f,
                        is_enemy ? MORALE_POP_SYM_RED : MORALE_POP_SYM_BLUE, MORALE_POPUP_Z + 13, 230);
    }
  }

  nlines = morale_wrap_lines(desc_ko, cg.tw, (float)cg.fs_desc, cg.max_desc_lines, lines, 3);
  morale_popup_card_y_metrics(y, h, cg.fs_name, cg.fs_desc, cg.fs_stat, nlines, &ty_name, &ty_desc, &ty_stat,
                              &desc_pitch);
  {
    int nfs = morale_popup_fit_name_font(name_ko, cg.fs_name, cg.tw);
    const char *render_name = name_ko;
    char nbuf[1][MORALE_WRAP_LINE_CAP];
    if (morale_text_width(name_ko, (float)nfs) > cg.tw) {
      morale_wrap_lines(name_ko, cg.tw, (float)nfs, 1, nbuf, 1);
      render_name = nbuf[0];
    }
    morale_popup_label_a(scene, render_name, cg.tx, ty_name, title_col, nfs, 1, MORALE_POPUP_Z + 14);
  }
  for (li = 0; li < nlines; li++) {
    morale_popup_label_a(scene, lines[li], cg.tx, ty_desc + (float)li * desc_pitch, desc_col, cg.fs_desc, 1,
                         MORALE_POPUP_Z + 14);
  }

  status_code = morale_popup_card_status(!is_enemy, met, cd, req_pct, status, sizeof status);
  if (status_code == 0 && is_enemy) stat_col = MORALE_POP_ORANGE;
  morale_popup_label_a(scene, status, cg.tx, ty_stat, stat_col, cg.fs_stat, 1, MORALE_POPUP_Z + 14);

  // Readiness stamp inside the icon cell's lower edge, centred on the icon box (never touches its bottom line).
  if (cg.stamp_show && ((is_enemy && (ready || cd == 1)) || (!is_enemy && ready))) {
    const char *sname = is_enemy ? "monster_ability_warning_text.png" : "player_ability_ready_text.png";
    const uint8_t *fcol = is_enemy ? MORALE_POP_ORANGE : MORALE_POP_CYAN;
    if (!morale_popup_asset_sprite(sname, cg.stamp_x, cg.stamp_y, cg.stamp_w, cg.stamp_h, MORALE_POPUP_Z + 15)) {
      morale_popup_fill(cg.stamp_x, cg.stamp_y, cg.stamp_w, cg.stamp_h, fcol, MORALE_POPUP_Z + 15, 220);
    }
  }
}

// ---- r7u94 vertical scroll helpers (pure state update, no node recreation) ----
static float morale_scroll_value(int group) {
  if (group == 0) return g_popup_scroll_enemy;
  if (group == 1) return g_popup_scroll_ally;
  if (group == 2) return g_popup_scroll_cond;
  return 0.0f;
}

static float morale_scroll_max_value(int group) {
  if (group == 0) return g_popup_scroll_max_enemy;
  if (group == 1) return g_popup_scroll_max_ally;
  if (group == 2) return g_popup_scroll_max_cond;
  return 0.0f;
}

static void morale_scroll_set(int group, float value) {
  float v = morale_popup_scroll_clamp(value, morale_scroll_max_value(group));
  if (group == 0) g_popup_scroll_enemy = v;
  else if (group == 1) g_popup_scroll_ally = v;
  else if (group == 2) g_popup_scroll_cond = v;
}

static void morale_scroll_begin_item(int group, float top, float bot) {
  g_scroll_ctx_group = group;
  g_scroll_ctx_top = top;
  g_scroll_ctx_bot = bot;
}

static void morale_scroll_end_item(void) { g_scroll_ctx_group = -1; }

static void morale_popup_apply_scroll(void) {
  int i, g;
  for (i = 0; i < g_scroll_nnodes; i++) {
    const morale_scroll_node *sn = &g_scroll_nodes[i];
    float sv = morale_scroll_value(sn->group);
    float vt = (sn->group == 2) ? MORALE_POPUP_TAB1_VIEW_TOP : MORALE_POPUP_TAB0_VIEW_TOP;
    float vb = (sn->group == 2) ? MORALE_POPUP_TAB1_VIEW_BOT : MORALE_POPUP_TAB0_VIEW_BOT;
    int vis = morale_popup_item_visible(sn->item_top_y, sn->item_bot_y, sv, vt, vb);
    if (sn->is_sprite) {
      if (p_spr_pos) p_spr_pos(sn->node, sn->base_x, sn->base_cocos_y + sv);
      else if (p_node_pos) p_node_pos(sn->node, sn->base_x, sn->base_cocos_y + sv);
    } else if (p_node_pos) {
      p_node_pos(sn->node, sn->base_x, sn->base_cocos_y + sv);
    }
    morale_node_set_visible(sn->node, vis);
  }
  for (g = 0; g < 3; g++) {
    void *tn = g_scroll_thumb_node[g];
    float mx = morale_scroll_max_value(g);
    float sv = morale_scroll_value(g);
    float frac;
    if (!tn || !p_node_pos || !(mx > 0.0f)) continue;
    frac = sv / mx;
    if (frac < 0.0f) frac = 0.0f;
    if (frac > 1.0f) frac = 1.0f;
    p_node_pos(tn, g_scroll_thumb_x[g], g_scroll_thumb_base_y[g] - frac * g_scroll_thumb_travel[g]);
  }
}

static void morale_popup_make_scrollbar(float x, float top, float view_h, float max_scroll, int group) {
  float content_h, thumb_h, thumb_y;
  void *thumb;
  if (!(max_scroll > 0.0f) || !p_node_pos || !p_node_get_y) return;
  content_h = view_h + max_scroll;
  morale_popup_fill(x, top, 5.0f, view_h, MORALE_POP_MUTED, MORALE_POPUP_Z + 18, 45);
  thumb_h = view_h * view_h / content_h;
  if (thumb_h < 24.0f) thumb_h = 24.0f;
  if (thumb_h > view_h) thumb_h = view_h;
  thumb_y = top;
  thumb = morale_popup_fill(x, thumb_y, 5.0f, thumb_h, MORALE_POP_TAB_ON_TXT, MORALE_POPUP_Z + 19, 180);
  g_scroll_thumb_node[group] = thumb;
  g_scroll_thumb_x[group] = x;
  g_scroll_thumb_travel[group] = view_h - thumb_h;
  if (thumb) g_scroll_thumb_base_y[group] = p_node_get_y(thumb);
}

static void morale_popup_open(void *scene) {
  int ww, wh, wcnt = 0, dcnt = 0, r, i, cur_pct, enemy_pct, passive_pct, bonus_side = 0, bonus, cv;
  int n_ally = 0, n_enemy = 0, lay_nrows, enemy_state = 0, ally_state = 0;
  const morale_action_def *wills, *despairs = NULL;
  const morale_action_def *ally_list[6];
  const morale_action_def *enemy_list[6];
  int ally_orig[6], enemy_orig[6];
  morale_popup_layout *lay = &g_popup_layout;
  char buf[256];
  float ratio, divider_x, ene_w;
  void *spr;

  if (!scene || !morale_fb_resolve()) return;
  morale_battle_resolve();
  morale_gl_resolve(); // resolve Sprite::create/getContentSize/setScaleY/addChild for popup asset sprites
  morale_popup_resolve_spr_img();
  ww = p_ww ? p_ww() : 640;
  wh = p_wh ? p_wh() : 1136;
  if (ww <= 0) ww = 640;
  if (wh <= 0) wh = 1136;

  wills = morale_get_wills(&wcnt);
  if (!wills || wcnt <= 0) return;
  if (g_mission && g_mission->despair_cnt > 0) {
    despairs = &kMoraleActions[g_mission->despair_off];
    dcnt = (int)g_mission->despair_cnt;
  }
  // Display lists in ORIGINAL slot order (orig_idx 0..5): 915924 skipped, shape stays bound to orig_idx.
  for (r = 0; r < wcnt && r < 6; r++) {
    if (morale_skill_shape_index((int)wills[r].skill_id, r, 0) < 0) continue;
    ally_list[n_ally] = &wills[r];
    ally_orig[n_ally] = r;
    n_ally++;
  }
  if (despairs) {
    for (r = 0; r < dcnt && r < 6; r++) {
      if (morale_skill_shape_index((int)despairs[r].skill_id, r, 1) < 0) continue;
      enemy_list[n_enemy] = &despairs[r];
      enemy_orig[n_enemy] = r;
      n_enemy++;
    }
  }
  lay_nrows = n_ally > n_enemy ? n_ally : n_enemy;
  if (lay_nrows < 1) lay_nrows = 1;

  g_popup_skip_restore = 1;
  morale_popup_close();
  g_popup_skip_restore = 0;
  morale_popup_compute_layout(ww, wh, lay_nrows, lay);
  cur_pct = morale_pct(g_morale, g_morale_max);
  enemy_pct = morale_pct(g_morale_max - morale_clampi(g_morale, 0, g_morale_max), g_morale_max);
  passive_pct = morale_passive_stat_bonus(g_morale, g_morale_max, 1);
  bonus = morale_passive_bonus(g_morale, g_morale_max, &bonus_side);
  cv = morale_clampi(g_morale, 0, g_morale_max > 0 ? g_morale_max : 1);
  ratio = (g_morale_max > 0) ? (float)(g_morale_max - cv) / (float)g_morale_max : 0.5f;
  divider_x = 32.0f + 575.0f * ratio;
  ene_w = 575.0f * ratio;

  // Full-screen dim backdrop (blocks battlefield touches; 640x1136 design space).
  morale_popup_fill(0.0f, 0.0f, (float)ww, (float)wh, MORALE_BG, MORALE_POPUP_Z, 225);

  // ---- Disclaimer (5,48,630,36) ----
  morale_popup_shadow_label(scene, "전투 사기에 따라 아군·적의 특수 어빌리티가 개방됩니다.", 320.0f, 66.0f,
                            MORALE_POP_TAB_ON_TXT, 17, 5, MORALE_POPUP_Z + 5);

  // ---- Full-width morale bar y=94..164 (h=70) ----
  if (!morale_popup_asset_sprite("moralebar_blue.png", 32.0f, 95.0f, 575.0f, 70.0f, MORALE_POPUP_Z + 4)) {
    morale_popup_fill(32.0f, 95.0f, 575.0f, 70.0f, MORALE_POP_BAR_BLUE, MORALE_POPUP_Z + 4, 255);
  }
  if (ene_w > 0.5f) {
    if (!morale_popup_asset_sprite("moralebar_red.png", 32.0f, 95.0f, ene_w, 70.0f, MORALE_POPUP_Z + 5)) {
      morale_popup_fill(32.0f, 95.0f, ene_w, 70.0f, MORALE_POP_BAR_RED, MORALE_POPUP_Z + 5, 255);
    }
  }
  if (!morale_popup_asset_sprite("moralebar_frame.png", 0.0f, 94.0f, 640.0f, 70.0f, MORALE_POPUP_Z + 6)) {
    morale_popup_fill(0.0f, 94.0f, 640.0f, 3.0f, MORALE_POP_MISSION_BORDER, MORALE_POPUP_Z + 6, 230);
    morale_popup_fill(0.0f, 161.0f, 640.0f, 3.0f, MORALE_POP_MISSION_BORDER, MORALE_POPUP_Z + 6, 230);
    morale_popup_fill(30.0f, 95.0f, 2.0f, 70.0f, MORALE_POP_MISSION_BORDER, MORALE_POPUP_Z + 6, 200);
    morale_popup_fill(607.0f, 95.0f, 2.0f, 70.0f, MORALE_POP_MISSION_BORDER, MORALE_POPUP_Z + 6, 200);
  }
  if (!morale_popup_asset_sprite("tfa_tier_arrows.png", divider_x - 20.0f, 124.0f, 40.0f, 39.0f, MORALE_POPUP_Z + 8)) {
    morale_popup_fill(divider_x - 1.0f, 100.0f, 2.0f, 42.0f, MORALE_POP_TAB_ON_TXT, MORALE_POPUP_Z + 8, 230);
  }
  for (r = 0; r < n_enemy; r++) {
    const morale_action_def *act = enemy_list[r];
    int orig = enemy_orig[r];
    float x = morale_skill_icon_x(g_morale_max, g_morale_max - (int)act->threshold);
    morale_popup_bar_symbol(scene, 1, orig, x, 121.0f, (int)g_despair_cd[orig], MORALE_POPUP_Z + 9);
  }
  for (r = 0; r < n_ally; r++) {
    const morale_action_def *act = ally_list[r];
    int orig = ally_orig[r];
    float x = morale_skill_icon_x(g_morale_max, (int)act->threshold);
    morale_popup_bar_symbol(scene, 0, orig, x, 138.0f, (int)g_will_cd[orig], MORALE_POPUP_Z + 9);
  }
  snprintf(buf, sizeof buf, "%d%%", enemy_pct);
  morale_popup_shadow_label(scene, buf, 68.0f, 129.0f, MORALE_POP_GOLD, 18, 5, MORALE_POPUP_Z + 10);
  snprintf(buf, sizeof buf, "%d%%", cur_pct);
  morale_popup_shadow_label(scene, buf, 572.0f, 129.0f, MORALE_POP_TAB_ON_TXT, 18, 5, MORALE_POPUP_Z + 10);
  morale_buff_arrow_states(cur_pct, 0, 0, &enemy_state, &ally_state);
  if (enemy_state == 1) {
    if (!morale_popup_asset_sprite("morale_arrow_up.png", 18.0f, 115.0f, 26.0f, 28.0f, MORALE_POPUP_Z + 9))
      morale_popup_fill(24.0f, 118.0f, 14.0f, 20.0f, MORALE_POP_ARROW_UP, MORALE_POPUP_Z + 9, 230);
  } else if (enemy_state == 2) {
    if (!morale_popup_asset_sprite("morale_arrow_down.png", 18.0f, 115.0f, 26.0f, 28.0f, MORALE_POPUP_Z + 9))
      morale_popup_fill(24.0f, 118.0f, 14.0f, 20.0f, MORALE_POP_ARROW_DOWN, MORALE_POPUP_Z + 9, 230);
  }
  if (ally_state == 1) {
    if (!morale_popup_asset_sprite("morale_arrow_up.png", 594.0f, 115.0f, 26.0f, 28.0f, MORALE_POPUP_Z + 9))
      morale_popup_fill(600.0f, 118.0f, 14.0f, 20.0f, MORALE_POP_ARROW_UP, MORALE_POPUP_Z + 9, 230);
  } else if (ally_state == 2) {
    if (!morale_popup_asset_sprite("morale_arrow_down.png", 594.0f, 115.0f, 26.0f, 28.0f, MORALE_POPUP_Z + 9))
      morale_popup_fill(600.0f, 118.0f, 14.0f, 20.0f, MORALE_POP_ARROW_DOWN, MORALE_POPUP_Z + 9, 230);
  }

  // ---- Mission / passive banner y=184..404 (h=220) ----
  if (!morale_popup_asset_sprite("tfa_campaign_frame_center.png", -5.0f, 215.0f, 649.0f, 172.0f, MORALE_POPUP_Z + 3)) {
    morale_popup_fill(0.0f, 195.0f, 640.0f, 220.0f, MORALE_POP_MISSION_BORDER, MORALE_POPUP_Z + 2, 255);
    morale_popup_fill(2.0f, 197.0f, 636.0f, 216.0f, MORALE_POP_MISSION_BG, MORALE_POPUP_Z + 3, 250);
  }
  if (!morale_popup_asset_sprite("tfa_mission_frame_top.png", 0.0f, 195.0f, 640.0f, 48.0f, MORALE_POPUP_Z + 4)) {
    morale_popup_fill(0.0f, 195.0f, 640.0f, 48.0f, MORALE_POP_MISSION_BORDER, MORALE_POPUP_Z + 4, 210);
    morale_popup_fill(2.0f, 199.0f, 636.0f, 40.0f, MORALE_POP_MISSION_BG, MORALE_POPUP_Z + 4, 250);
  }
  if (!morale_popup_asset_sprite("tfa_plate_left.png", 213.0f, 184.0f, 72.0f, 48.0f, MORALE_POPUP_Z + 5))
    morale_popup_fill(213.0f, 184.0f, 72.0f, 48.0f, MORALE_POP_MISSION_BORDER, MORALE_POPUP_Z + 5, 200);
  if (!morale_popup_asset_sprite("tfa_plate_middle.png", 285.0f, 184.0f, 80.0f, 48.0f, MORALE_POPUP_Z + 5))
    morale_popup_fill(285.0f, 184.0f, 80.0f, 48.0f, MORALE_POP_GOLD, MORALE_POPUP_Z + 5, 200);
  if (!morale_popup_asset_sprite("tfa_plate_right.png", 365.0f, 184.0f, 72.0f, 48.0f, MORALE_POPUP_Z + 5))
    morale_popup_fill(365.0f, 184.0f, 72.0f, 48.0f, MORALE_POP_MISSION_BORDER, MORALE_POPUP_Z + 5, 200);
  if (!morale_popup_asset_sprite("tfa_score_bonus_frame.png", 0.0f, 367.0f, 640.0f, 40.0f, MORALE_POPUP_Z + 4)) {
    morale_popup_fill(0.0f, 367.0f, 640.0f, 40.0f, MORALE_POP_MISSION_BORDER, MORALE_POPUP_Z + 4, 210);
    morale_popup_fill(2.0f, 371.0f, 636.0f, 32.0f, MORALE_POP_MISSION_BG, MORALE_POPUP_Z + 4, 250);
  }
  // Ribbon plate spans y=184..232 (centre 208).
  morale_popup_shadow_label(scene, "전투 사기 효과", 320.0f, 208.0f, MORALE_POP_GOLD, 21, 5, MORALE_POPUP_Z + 6);
  snprintf(buf, sizeof buf, "아군 사기 %d%%  ·  적 사기 %d%%", cur_pct, enemy_pct);
  morale_popup_shadow_label(scene, buf, 320.0f, 260.0f, MORALE_POP_TAB_ON_TXT, 22, 5, MORALE_POPUP_Z + 6);
  if (bonus_side == 2 && bonus > 0) {
    snprintf(buf, sizeof buf, "적 우세 보정: 적 공격·방어·마력·정신 +%d%%", bonus);
    morale_popup_shadow_label(scene, buf, 320.0f, 300.0f, MORALE_POP_ORANGE, 18, 5, MORALE_POPUP_Z + 6);
  } else if (bonus_side == 1 && bonus > 0) {
    snprintf(buf, sizeof buf, "아군 보정: 공격·방어·마력·정신 +%d%%", bonus);
    morale_popup_shadow_label(scene, buf, 320.0f, 300.0f, MORALE_POP_CYAN, 18, 5, MORALE_POPUP_Z + 6);
  } else {
    morale_popup_shadow_label(scene, "현재 사기 보정 없음 (아군 100% 초과 시 5%당 +1%)", 320.0f, 300.0f, MORALE_POP_MUTED, 18,
                              5, MORALE_POPUP_Z + 6);
  }
  if (g_mission && g_mission->in_rule_cnt > 0) {
    snprintf(buf, sizeof buf, "활성 사기 변동 조건 %d개 · 등록 의지 %d개", (int)g_mission->in_rule_cnt, n_ally);
  } else {
    snprintf(buf, sizeof buf, "등록된 사기 변동 조건 없음 · 등록 의지 %d개", n_ally);
  }
  morale_popup_label_a(scene, buf, 320.0f, 338.0f, MORALE_POP_MUTED, 16, 5, MORALE_POPUP_Z + 6);

  // ---- Tabs (2,416,316,64) / (320,416,316,64) ----
  // Opaque backdrop behind the tab strip (y=412..484): blocks scrolled card art from
  // showing through the tab sprites' top transparent band (y=416..432).
  morale_popup_fill(0.0f, 412.0f, 640.0f, 484.0f - 412.0f, MORALE_POP_TAB_MASK_BG, MORALE_POPUP_Z + 55, 255);
  for (i = 0; i < 2; i++) {
    int active = (g_popup_tab == i);
    const char *sprname = (i == 0) ? (active ? "mba_tab_abilities_on.png" : "mba_tab_abilities_off.png")
                                   : (active ? "mba_tab_triggers_on.png" : "mba_tab_triggers_off.png");
    float txx = lay->tab_x[i], tyy = lay->tab_y;
    spr = morale_popup_asset_sprite(sprname, txx, tyy, lay->tab_w, lay->tab_h, MORALE_POPUP_Z + 56);
    if (!spr) {
      spr = morale_popup_fill(txx, tyy, lay->tab_w, lay->tab_h, active ? MORALE_POP_MISSION_BORDER : MORALE_POP_DARK,
                              MORALE_POPUP_Z + 56, 255);
    }
    g_popup_tab_nodes[i] = spr;
    morale_popup_shadow_label(scene, (i == 0) ? "사기 어빌리티" : "사기 변동 조건", txx + lay->tab_w * 0.5f,
                              tyy + lay->tab_h * 0.5f, active ? MORALE_POP_TAB_ON_TXT : MORALE_POP_MUTED, 22, 5,
                              MORALE_POPUP_Z + 58);
  }
  if (!morale_popup_asset_sprite("eg_web_frame_top.png", 0.0f, 476.0f, 640.0f, 12.0f, MORALE_POPUP_Z + 57)) {
    morale_popup_fill(0.0f, 476.0f, 640.0f, 3.0f, MORALE_POP_BTN_BDR, MORALE_POPUP_Z + 57, 220);
  }

  if (g_popup_tab == 0) {
    // ---- Tab 0: morale abilities — fixed 124px cards in 3 independently scrolling columns ----
    const float row_y0 = lay->row_y[0];
    morale_popup_asset_sprite("morale_bg.png", 0.0f, 484.0f, 640.0f, 490.0f, MORALE_POPUP_Z + 2);
    // Opaque header mask (y=484..538) clips scrolled cards at the viewport top. Split at x=320
    // to match morale_bg.png's dark red (left) / dark blue (right) halves with minimal seam.
    morale_popup_fill(0.0f, 484.0f, 320.0f, MORALE_POPUP_TAB0_VIEW_TOP - 484.0f, MORALE_POP_MASK_RED, MORALE_POPUP_Z + 55,
                      255);
    morale_popup_fill(320.0f, 484.0f, 320.0f, MORALE_POPUP_TAB0_VIEW_TOP - 484.0f, MORALE_POP_MASK_BLUE,
                      MORALE_POPUP_Z + 55, 255);
    if (!morale_popup_asset_sprite("tfa_gambit_line.png", 0.0f, 520.0f, 640.0f, 24.0f, MORALE_POPUP_Z + 57)) {
      morale_popup_fill(0.0f, 532.0f, 640.0f, 2.0f, MORALE_POP_MISSION_BORDER, MORALE_POPUP_Z + 57, 210);
    }
    morale_popup_shadow_label(scene, "적 어빌리티", 164.0f, 509.0f, MORALE_POP_ORANGE, 20, 5, MORALE_POPUP_Z + 58);
    morale_popup_shadow_label(scene, "아군 어빌리티", 476.0f, 509.0f, MORALE_POP_CYAN, 20, 5, MORALE_POPUP_Z + 58);
    if (n_enemy == 0) {
      morale_popup_label_a(scene, "적 어빌리티가 없습니다.", 164.0f, 760.0f, MORALE_POP_MUTED, 15, 5,
                           MORALE_POPUP_Z + 20);
    }
    if (n_ally == 0) {
      morale_popup_label_a(scene, "아군 어빌리티가 없습니다.", 476.0f, 760.0f, MORALE_POP_MUTED, 15, 5,
                           MORALE_POPUP_Z + 20);
    }
    g_popup_scroll_max_enemy = morale_popup_scroll_max(n_enemy, row_y0, lay->row_pitch, lay->row_h,
                                                       MORALE_POPUP_TAB0_VIEW_TOP, MORALE_POPUP_TAB0_VIEW_BOT);
    g_popup_scroll_max_ally = morale_popup_scroll_max(n_ally, row_y0, lay->row_pitch, lay->row_h,
                                                      MORALE_POPUP_TAB0_VIEW_TOP, MORALE_POPUP_TAB0_VIEW_BOT);
    g_popup_scroll_enemy = morale_popup_scroll_clamp(g_popup_scroll_enemy, g_popup_scroll_max_enemy);
    g_popup_scroll_ally = morale_popup_scroll_clamp(g_popup_scroll_ally, g_popup_scroll_max_ally);
    for (r = 0; r < n_enemy; r++) {
      const morale_action_def *act = enemy_list[r];
      int orig = enemy_orig[r];
      float ry = lay->row_y[r];
      morale_scroll_begin_item(0, ry, ry + lay->row_h);
      morale_popup_draw_card(scene, r, act, orig, 1, lay->enemy_x, ry, lay->enemy_w, lay->row_h,
                             (int)g_despair_cd[orig]);
      morale_scroll_end_item();
    }
    for (r = 0; r < n_ally; r++) {
      const morale_action_def *act = ally_list[r];
      int orig = ally_orig[r];
      float ry = lay->row_y[r];
      morale_scroll_begin_item(1, ry, ry + lay->row_h);
      morale_popup_draw_card(scene, r, act, orig, 0, lay->row_x, ry, lay->row_w, lay->row_h,
                             (int)g_will_cd[orig]);
      morale_scroll_end_item();
    }
    for (r = n_ally; r < 8; r++) g_popup_row_nodes[r] = NULL;
    g_popup_nrows = n_ally;
    morale_popup_make_scrollbar(312.0f, MORALE_POPUP_TAB0_VIEW_TOP,
                                MORALE_POPUP_TAB0_VIEW_BOT - MORALE_POPUP_TAB0_VIEW_TOP, g_popup_scroll_max_enemy, 0);
    morale_popup_make_scrollbar(628.0f, MORALE_POPUP_TAB0_VIEW_TOP,
                                MORALE_POPUP_TAB0_VIEW_BOT - MORALE_POPUP_TAB0_VIEW_TOP, g_popup_scroll_max_ally, 1);
  } else {
    // ---- Tab 1: influences to morale — header/guide y=484..612, all rows scroll below ----
    if (!morale_popup_asset_sprite("common_bg.png", 0.0f, 484.0f, 640.0f, 490.0f, MORALE_POPUP_Z + 2)) {
      if (!morale_popup_asset_sprite("morale_bg.png", 0.0f, 484.0f, 640.0f, 490.0f, MORALE_POPUP_Z + 2)) {
        morale_popup_panel(4.0f, 486.0f, 632.0f, 486.0f, MORALE_POP_TAB_OFF_BG, MORALE_POP_BTN_BDR, MORALE_POPUP_Z + 2);
      }
    }
    // Opaque header + guide mask (y=484..612) clips scrolled condition rows at the top.
    morale_popup_fill(0.0f, 484.0f, 640.0f, MORALE_POPUP_TAB1_VIEW_TOP - 484.0f, MORALE_POP_MASK_BG, MORALE_POPUP_Z + 55,
                      255);
    morale_popup_shadow_label(scene, "조건", 28.0f, 498.0f, MORALE_POP_TAB_ON_TXT, 20, 1, MORALE_POPUP_Z + 58);
    morale_popup_shadow_label(scene, "사기 변화", 556.0f, 509.0f, MORALE_POP_TAB_ON_TXT, 20, 5, MORALE_POPUP_Z + 58);
    if (!morale_popup_asset_sprite("tfa_gambit_line.png", 0.0f, 524.0f, 640.0f, 20.0f, MORALE_POPUP_Z + 57)) {
      morale_popup_fill(20.0f, 533.0f, 600.0f, 2.0f, MORALE_POP_MISSION_BORDER, MORALE_POPUP_Z + 57, 190);
    }
    if (g_mission && g_mission->in_rule_off < 1450) {
      if (bonus_side == 1 && passive_pct > 0) {
        snprintf(buf, sizeof buf, "현재 보정: 아군 공격·방어·마력·정신 +%d%%", passive_pct);
      } else {
        snprintf(buf, sizeof buf, "현재 보정: 없음 (아군 100%% 초과 시 5%%당 +1%%)");
      }
    } else {
      snprintf(buf, sizeof buf, "현재 보정: 없음");
    }
    morale_popup_label_a(scene, buf, 28.0f, 544.0f, (passive_pct > 0) ? MORALE_POP_CYAN : MORALE_POP_MUTED, 18, 1,
                         MORALE_POPUP_Z + 58);
    morale_popup_label_a(scene, "조건을 충족하면 아래 규칙에 따라 사기 게이지가 변동됩니다.", 28.0f, 572.0f,
                         MORALE_POP_MUTED, 15, 1, MORALE_POPUP_Z + 58);
    if (!morale_popup_asset_sprite("tfa_gambit_line.png", 0.0f, 592.0f, 640.0f, 20.0f, MORALE_POPUP_Z + 57)) {
      morale_popup_fill(20.0f, 601.0f, 600.0f, 2.0f, MORALE_POP_MISSION_BORDER, MORALE_POPUP_Z + 57, 190);
    }
    {
      const float cond_y0 = 616.0f;
      const float cond_h = 44.0f;
      int total = (g_mission && g_mission->in_rule_cnt > 0) ? (int)g_mission->in_rule_cnt : 0;
      g_popup_scroll_max_cond = morale_popup_scroll_max(total, cond_y0, cond_h, cond_h, MORALE_POPUP_TAB1_VIEW_TOP,
                                                         MORALE_POPUP_TAB1_VIEW_BOT);
      g_popup_scroll_cond = morale_popup_scroll_clamp(g_popup_scroll_cond, g_popup_scroll_max_cond);
      for (i = 0; i < total; i++) {
        const morale_in_rule *rule = &kMoraleInRules[kMoraleMissionRuleIdx[g_mission->in_rule_off + i]];
        char lab[96], dbuf[48];
        char wrapped[1][MORALE_WRAP_LINE_CAP];
        int cond_first = (rule->cond_cnt > 0) ? (int)kMoraleRuleConds[rule->cond_off] : 0;
        int is_gain;
        float ry = cond_y0 + (float)i * cond_h;
        morale_trigger_label((int)rule->type, (int)rule->side, cond_first, (int)rule->cond_cnt, lab, sizeof lab);
        is_gain = morale_trigger_format_delta((int)rule->type, (int)rule->side, (int)rule->value, g_morale_max, dbuf,
                                             sizeof dbuf);
        morale_wrap_lines(lab, 465.0f, 19.0f, 1, wrapped, 1);
        morale_scroll_begin_item(2, ry, ry + cond_h);
        morale_popup_fill(20.0f, ry + 43.5f, 600.0f, 1.0f, MORALE_POP_MUTED, MORALE_POPUP_Z + 10, 55);
        morale_popup_label_a(scene, wrapped[0], 28.0f, ry + 11.0f, MORALE_POP_TAB_ON_TXT, 19, 1, MORALE_POPUP_Z + 14);
        morale_popup_shadow_label(scene, dbuf, 556.0f, ry + 22.0f, is_gain ? MORALE_POP_GAIN : MORALE_POP_LOSS, 19, 5,
                                  MORALE_POPUP_Z + 14);
        morale_scroll_end_item();
      }
      if (total == 0) {
        morale_popup_label_a(scene, "이 미션에 등록된 사기 변동 조건이 없습니다.", 28.0f, 640.0f, MORALE_POP_MUTED, 16,
                             1, MORALE_POPUP_Z + 20);
      }
      morale_popup_make_scrollbar(628.0f, MORALE_POPUP_TAB1_VIEW_TOP,
                                  MORALE_POPUP_TAB1_VIEW_BOT - MORALE_POPUP_TAB1_VIEW_TOP, g_popup_scroll_max_cond, 2);
    }
    for (r = 0; r < 8; r++) g_popup_row_nodes[r] = NULL;
    g_popup_nrows = 0;
  }

  // ---- Footer mask y=974..wh + footer controls (help 6,990,96,96 / back 508,984,126,106) ----
  morale_popup_fill(0.0f, MORALE_POPUP_TAB0_VIEW_BOT, (float)ww, (float)wh - MORALE_POPUP_TAB0_VIEW_BOT,
                    MORALE_POP_MASK_BG, MORALE_POPUP_Z + 55, 255);
  if (g_popup_help) {
    morale_popup_label_a(scene, "아군 어빌리티 카드를 탭하면 조건을 충족한 의지가 발동합니다.", 306.0f, 1022.0f,
                         MORALE_POP_CYAN, 13, 5, MORALE_POPUP_Z + 59);
    morale_popup_label_a(scene, "상단 탭으로 사기 어빌리티와 사기 변동 조건을 오갈 수 있습니다.", 306.0f, 1050.0f,
                         MORALE_POP_CYAN, 13, 5, MORALE_POPUP_Z + 59);
  } else {
    morale_popup_label_a(scene, "카드를 탭해 발동 · 드래그로 스크롤 · 상단 탭 전환", 306.0f, 1038.0f, MORALE_POP_MUTED,
                         15, 5, MORALE_POPUP_Z + 59);
  }
  if (!morale_popup_asset_sprite("tuto_help_icon1.png", lay->help_x, lay->help_y, lay->help_w, lay->help_h,
                                 MORALE_POPUP_Z + 57)) {
    morale_popup_panel(lay->help_x + 8.0f, lay->help_y + 8.0f, 80.0f, 80.0f, MORALE_POP_BTN_BG, MORALE_POP_BTN_BDR,
                       MORALE_POPUP_Z + 57);
    morale_popup_label_a(scene, "?", lay->help_x + lay->help_w * 0.5f, lay->help_y + lay->help_h * 0.5f, MORALE_POP_GOLD,
                         32, 5, MORALE_POPUP_Z + 59);
  }
  g_popup_close_node = morale_popup_asset_sprite("battle_list_return_btn1.png", lay->close_x, lay->close_y, lay->close_w,
                                                 lay->close_h, MORALE_POPUP_Z + 57);
  if (!g_popup_close_node) {
    g_popup_close_node = morale_popup_panel(lay->close_x, lay->close_y, lay->close_w, lay->close_h, MORALE_POP_BTN_BG,
                                            MORALE_POP_BTN_BDR, MORALE_POPUP_Z + 57);
    morale_popup_label_a(scene, "돌아가기", lay->close_x + lay->close_w * 0.5f, lay->close_y + lay->close_h * 0.5f,
                         MORALE_POP_TAB_ON_TXT, 16, 5, MORALE_POPUP_Z + 59);
  }

  morale_popup_apply_scroll();
  g_popup_open = 1;
  morale_hud_set_visible(0); // hide the battle HUD morale bar/labels/symbols while the popup is open
  EXVKR_LOG("JP_MORALE popup open tab=%d ally=%d enemy=%d rows=%d compact=%d morale=%d%%/%d%% passive=+%d%%",
            g_popup_tab, n_ally, n_enemy, lay_nrows, lay->compact, cur_pct, enemy_pct, passive_pct);
}

static void morale_hud_draw(void *scene, int force) {
  int wh, detached = 0, bar_dirty;
  int anim_done = 1, disp_cur, pct_morale;
  morale_bar_geom geom;

  if (!scene || g_morale_max <= 0) return;
  if (g_popup_open) {
    morale_hud_set_visible(0);
    return;
  }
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
  disp_cur = morale_bar_anim_value(g_bar_anim_from, g_bar_anim_to, g_bar_anim_tick, g_bar_anim_dur, &anim_done);
  if (g_bar_anim_dur <= 0 || anim_done) disp_cur = g_morale;
  pct_morale = (g_bar_anim_dur > 0 && !anim_done) ? g_bar_anim_from : g_morale;
  bar_dirty = force || detached || g_hud_mode == MORALE_HUD_NONE || g_hud_scene != scene || g_hud_morale != disp_cur ||
              g_hud_pending != g_morale_pending || g_hud_wh != wh;
  morale_bar_compute(disp_cur, g_morale_pending, g_morale_max, wh, &geom);
  geom.player_pct = morale_pct(pct_morale, g_morale_max);
  geom.enemy_pct = 200 - geom.player_pct;
  if (bar_dirty) {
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
    g_hud_morale = disp_cur;
    g_hud_pending = g_morale_pending;
    g_hud_wh = wh;
  }
  if (g_bar_anim_dur > 0 && anim_done) g_bar_anim_dur = 0;

  if (g_hud_mode == MORALE_HUD_GL) morale_gl_apply_extras(wh, &geom);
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

static int morale_ptr_in_list(const void *p, void *const *list, int n) {
  int i;
  if (!p || !list || n <= 0) return 0;
  for (i = 0; i < n; i++)
    if (list[i] == p) return 1;
  return 0;
}

static int morale_collect_live_units(void **out, int cap, int include_dead) {
  int n = 0, side, k;
  if (!out || cap <= 0) return 0;
  for (side = 0; side < 2; side++) {
    void *party = morale_get_party(side ? 1 : 0);
    if (!party) continue;
    for (k = 0; k < 16; k++) {
      void *v = morale_party_unit(party, k);
      if (!v) break;
      if (!include_dead && morale_unit_is_dead(v)) continue;
      if (n < cap) out[n++] = v;
    }
  }
  return n;
}

static void morale_tick_unit_effects(int is_player_turn) {
  void *alive[MORALE_MAX_UNIT_SLOTS];
  int nalive = morale_collect_live_units(alive, MORALE_MAX_UNIT_SLOTS, 0);
  int i;
  if (nalive <= 0) return;  // wait until parties are populated; never wipe effects during early init
  for (i = 0; i < MORALE_MAX_UNIT_SLOTS; i++) {
    if (g_elem_abs[i].unit) {
      if (!morale_ptr_in_list(g_elem_abs[i].unit, alive, nalive)) {
        memset(&g_elem_abs[i], 0, sizeof g_elem_abs[i]);
      } else if (g_elem_abs[i].turns > 0 && morale_unit_is_player(g_elem_abs[i].unit) == is_player_turn) {
        g_elem_abs[i].turns--;
        if (g_elem_abs[i].turns <= 0) g_elem_abs[i].mask = 0;
      }
    }
    if (g_heal_red[i].unit) {
      if (!morale_ptr_in_list(g_heal_red[i].unit, alive, nalive)) {
        memset(&g_heal_red[i], 0, sizeof g_heal_red[i]);
      } else if (g_heal_red[i].turns > 0 && morale_unit_is_player(g_heal_red[i].unit) == is_player_turn) {
        g_heal_red[i].turns--;
        if (g_heal_red[i].turns <= 0) g_heal_red[i].pct = 0;
      }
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
static void morale_exec_step_on_unit(const morale_skill_step *st, void *caster, void *tu, int party_idx,
                                     const void *par_raw, const void *safe_p9_raw) {
  morale_proc_cmd_fn fn = p_proc_command;
  void **exec_slot;
  void *saved_exec;
  void **caster_exec_slot = NULL;
  void *saved_caster_exec = NULL;
  void *cmd_caster;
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
  cmd_caster = morale_resolve_step_caster(st->op, caster, tu);
  if (cmd_caster && cmd_caster != tu) {
    caster_exec_slot = (void **)((char *)cmd_caster + EXVKR_NODE_OFF(0x360));
    saved_caster_exec = *caster_exec_slot;
    *caster_exec_slot = NULL;
  }
  fn(1, op, par_raw, cmd_caster, tu, 0, 0, party_idx, safe_p9_raw);
  if (caster_exec_slot) *caster_exec_slot = saved_caster_exec;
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

  int picked_st_by_side[2] = {-1, -1};
  g_morale_action_busy = 1;
  morale_str_make(&safe_p9, MORALE_SAFE_P9_STR);
  for (si = 0; si < sk->step_cnt; si++) {
    const morale_skill_step *st = &kMoraleSkillSteps[sk->step_off + si];
    void *tparty = NULL;
    morale_str_make(&par_s, st->params);
    if (st->target_type == 3) {
      morale_exec_step_on_unit(st, caster, caster, 0, par_s.raw, safe_p9.raw);
    } else {
      // target_type==1: opposing party; target_type==2 (or other): caster's own party.
      // gl_target_type==3 (917610) is GL's ally-all buff (oPD4yL58=3, a4hXTIm0=2), so it uses the target_type==2 party loop.
      int target_player = (st->target_type == 1) ? !caster_is_player : caster_is_player;
      int side_idx = target_player ? 1 : 0;
      tparty = morale_get_party(target_player);
      if ((st->target_type == 1 || st->target_type == 2) && st->gl_target_type == 1) {
        static uint32_t s_morale_st_call = 0;
        uint8_t alive_mask[10];
        void *units[10];
        int n_slots = 0;
        int picked;
        for (i = 0; i < 10; i++) {
          void *tu = morale_party_unit(tparty, i);
          if (!tu) break;
          units[n_slots] = tu;
          alive_mask[n_slots] = morale_unit_is_dead(tu) ? 0 : 1;
          n_slots++;
        }
        picked = picked_st_by_side[side_idx];
        if (picked < 0 || picked >= n_slots || !alive_mask[picked]) {
          uint32_t seed = (++s_morale_st_call * 40503u) ^ ((uint32_t)skill_id * 2654435761u) ^
                          (uint32_t)((uintptr_t)caster >> 4);
          picked = morale_pick_single_target_slot(alive_mask, n_slots, seed);
          picked_st_by_side[side_idx] = picked;
        }
        if (picked >= 0) {
          morale_exec_step_on_unit(st, caster, units[picked], picked, par_s.raw, safe_p9.raw);
        }
      } else {
        for (i = 0; i < 10; i++) {
          void *tu = morale_party_unit(tparty, i);
          if (!tu) break;
          if (morale_unit_is_dead(tu)) continue;
          morale_exec_step_on_unit(st, caster, tu, i, par_s.raw, safe_p9.raw);
        }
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

// r7u65 / DC118366-1: accumulate positive pre-clamp morale deltas for the result stats.
// Using the raw delta (instead of pending-after minus pending-before) keeps gains earned
// while the gauge is capped at g_morale_max, with an overflow cap.
static void morale_stat_note_gain(int delta) {
  if (!g_morale_active) return;
  g_cow_stat_morale_gained = morale_stat_gain_add(g_cow_stat_morale_gained, delta);
}

static int morale_mission_type1_rule_fired(void) {
  uint8_t i;
  if (!g_mission || !g_morale_active) return 0;
  for (i = 0; i < g_mission->in_rule_cnt && i < 32; i++) {
    const morale_in_rule *r = &kMoraleInRules[kMoraleMissionRuleIdx[g_mission->in_rule_off + i]];
    if (r->type == 1 && morale_rule_matches_cond(r, 16) && (g_in_rule_turn_mask & (1u << i))) return 1;
  }
  return 0;
}

static int morale_mission_has_heal_type1_rule(void) {
  uint8_t i;
  if (!g_mission) return 0;
  for (i = 0; i < g_mission->in_rule_cnt && i < 32; i++) {
    const morale_in_rule *r = &kMoraleInRules[kMoraleMissionRuleIdx[g_mission->in_rule_off + i]];
    if (r->type == 1 && morale_rule_matches_cond(r, 16)) return 1;
  }
  return 0;
}

static void morale_toast_resolve(void) {
  morale_resolve_common();
  if (!p_label) {
    p_label = (morale_label_fn)exvkr_sym(
        "_ZN9GameScene14setStringLabelEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEff"
        "RKN7cocos2d7Color3BEiii");
  }
  if (!p_node_pos) p_node_pos = (morale_set_pos_fn)exvkr_sym("_ZN7cocos2d4Node11setPositionEff");
  if (!p_node_opacity) p_node_opacity = (morale_set_opacity_fn)exvkr_sym("_ZN7cocos2d4Node10setOpacityEh");
}

typedef struct {
  float x, y, w, h;
} morale_rect;

// Invoke BattleUnit::getEffectDispRect(false) via vtable slot +0xa00 (verified identical on Android
// 0x1382fc0 and iOS 0x10058ee2c). Both platforms return cocos2d::Rect (non-trivial, x8 sret) in top-down
// coordinates where smaller Y is higher on screen (matching GameScene::setStringLabel).
static int morale_unit_head_pos_td(void *unit, int wh, float *out_x, float *out_y_td) {
#if defined(__aarch64__)
  uintptr_t u = (uintptr_t)unit;
  void **vt;
  uintptr_t fn;
  morale_rect r = {0.0f, 0.0f, 0.0f, 0.0f};
  if (!unit || (u & 7u) || u <= 0x10000u || wh <= 0) return 0;
  vt = *(void ***)unit;
  if (!vt || ((uintptr_t)vt & 7u) || (uintptr_t)vt <= 0x10000u) return 0;
  fn = (uintptr_t)vt[0xa00 / 8];
  if (!fn || (fn & 3u) || fn <= 0x10000u) return 0;
  {
    register void *x0 __asm__("x0") = unit;
    register uint64_t x1 __asm__("x1") = 0;
    register void *x8 __asm__("x8") = &r;
    __asm__ volatile("blr %3"
                     : "+r"(x0), "+r"(x1), "+r"(x8)
                     : "r"(fn)
                     : "x2", "x3", "x4", "x5", "x6", "x7", "x9", "x10", "x11", "x12", "x13", "x14", "x15", "x16",
                       "x17", "x30", "v0", "v1", "v2", "v3", "v4", "v5", "v6", "v7", "v16", "v17", "v18", "v19", "v20",
                       "v21", "v22", "v23", "v24", "v25", "v26", "v27", "v28", "v29", "v30", "v31", "cc", "memory");
  }
  if (r.x != r.x || r.y != r.y || r.w != r.w || r.h != r.h) return 0;
  if (r.w <= 0.0f || r.h <= 0.0f) return 0;
  {
    float cx = r.x + r.w * 0.5f;
    float hy = r.y - 12.0f;
    if (cx < -16.0f || cx > 656.0f || hy < 0.0f || hy > (float)wh) return 0;
    if (out_x) *out_x = cx;
    if (out_y_td) *out_y_td = hy;
    return 1;
  }
#else
  (void)unit;
  (void)wh;
  (void)out_x;
  (void)out_y_td;
  return 0;
#endif
}

static void morale_push_delta_toast(int signed_delta, void *unit) {
  void *layer, *expected_parent, *n;
  morale_delta_toast *t;
  morale_str str;
  char buf[24];
  const uint8_t *col;
  int wh, side, i, stack = 0, has_unit_pos;
  unsigned int mag;
  float x = 320.0f, y_td, base_cocos_y;

  if (signed_delta == 0 || !g_morale_active || !g_scene) return;
  morale_toast_resolve();
  if (!p_label || !p_wh || !p_ref_retain || !p_ref_release) return;
  wh = p_wh();
  if (wh <= 0) return;

  side = (signed_delta > 0) ? 1 : 0;
  mag = (signed_delta > 0) ? (unsigned int)signed_delta : (unsigned int)(-(int64_t)signed_delta);
  col = side ? MORALE_TOAST_ALLY_GAIN : MORALE_TOAST_ENEMY;

  for (i = 0; i < MORALE_DELTA_TOAST_MAX; i++) {
    if (g_delta_toasts[i].node && g_delta_toasts[i].side == side) stack++;
  }
  if (stack > 4) stack = 4;

  layer = p_layer ? p_layer() : NULL;
  expected_parent = (layer && p_get_layer) ? p_get_layer(layer, MORALE_TOAST_LAYER) : NULL;
  t = &g_delta_toasts[g_delta_toast_next];
  if (t->node) morale_release_node_layer(layer, MORALE_TOAST_LAYER, expected_parent, &t->node);
  g_delta_toast_next = (g_delta_toast_next + 1) % MORALE_DELTA_TOAST_MAX;

  has_unit_pos = morale_unit_head_pos_td(unit, wh, &x, &y_td);
  if (has_unit_pos) {
    // Both getEffectDispRect(0) and GameScene::setStringLabel use top-down Y (smaller Y = higher).
    if (x < 56.0f) x = 56.0f;
    if (x > 584.0f) x = 584.0f;
    y_td -= (float)stack * MORALE_DELTA_TOAST_STACK;
    if (y_td < 60.0f) y_td = 60.0f;
    if (y_td > (float)wh - 120.0f) y_td = (float)wh - 120.0f;
  } else {
    x = 320.0f;
    y_td = morale_bar_offset_y(wh) + 56.0f + (float)stack * MORALE_DELTA_TOAST_STACK;
  }

  snprintf(buf, sizeof buf, "%c%u", side ? '+' : '-', mag);
  morale_str_make(&str, buf);
  n = p_label(g_scene, MORALE_TOAST_LAYER, str.raw, x, y_td, col, 5, MORALE_DELTA_TOAST_FONT, MORALE_TOAST_Z);
  morale_str_free(&str);
  if (!n) return;

  p_ref_retain(n);
  // StringLabel::init converts top-down Y to GL bottom-up via Director::convertToGL;
  // Node::setPosition (non-virtual) operates in GL bottom-up, so +RISE moves upward on screen.
  base_cocos_y = (float)wh - y_td;
  if (p_node_get_y) base_cocos_y = p_node_get_y(n);
  if (g_popup_open) morale_node_set_visible(n, 0);

  t->node = n;
  t->base_x = x;
  t->base_cocos_y = base_cocos_y;
  t->age = 0;
  t->side = side;
}

static void morale_delta_toasts_tick(void) {
  void *layer = NULL;
  void *expected_parent = NULL;
  int i;
  for (i = 0; i < MORALE_DELTA_TOAST_MAX; i++) {
    morale_delta_toast *t = &g_delta_toasts[i];
    if (!t->node) continue;
    t->age++;
    if (t->age >= MORALE_DELTA_TOAST_LIFE || (p_node_parent && p_node_parent(t->node) == NULL)) {
      if (!layer) {
        layer = p_layer ? p_layer() : NULL;
        expected_parent = (layer && p_get_layer) ? p_get_layer(layer, MORALE_TOAST_LAYER) : NULL;
      }
      morale_release_node_layer(layer, MORALE_TOAST_LAYER, expected_parent, &t->node);
      t->age = 0;
      t->side = 0;
      continue;
    }
    if (p_node_pos) {
      float y = t->base_cocos_y + MORALE_DELTA_TOAST_RISE * ((float)t->age / (float)MORALE_DELTA_TOAST_LIFE);
      p_node_pos(t->node, t->base_x, y);
    }
    if (t->age >= MORALE_DELTA_TOAST_LIFE - MORALE_DELTA_TOAST_FADE) {
      int rem = MORALE_DELTA_TOAST_LIFE - t->age;
      uint8_t op = (uint8_t)(255 * rem / MORALE_DELTA_TOAST_FADE);
      morale_node_opacity(t->node, op);
    }
  }
}

static void morale_apply_party_ex_bonus(void) {
  void *pparty;
  int i, total_ex = 0, ex_only, delta;
  if (!g_mission || g_ex_bonus_applied) return;
  morale_battle_resolve();
  pparty = morale_get_party(1);
  if (!pparty || !morale_party_unit(pparty, 0)) return;  // wait until party units are spawned
  if (p_get_unit_info && p_get_nv_ex_lv) {
    for (i = 0; i < 6; i++) {
      void *u = morale_party_unit(pparty, i);
      void *info;
      int ex;
      if (!u) break;
      if (!morale_unit_is_player(u)) continue;
      info = p_get_unit_info(u);
      if (!info) continue;
      ex = p_get_nv_ex_lv(info);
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
    morale_bar_anim_snap();
    g_hud_morale = -1;
    g_hud_pending = -1;
  }
  EXVKR_LOG("JP_MORALE ex-bonus mission=%d total_ex=%d ex_bonus=%d init_off=%d cur=%d/%d", g_mission_id, total_ex,
            ex_only, (int)g_mission->init_offset, g_morale, g_morale_max);
}

// Evaluate F_MORALE_IN_BATTLE_RULE_MST (types 1, 2, 3, 4) with per-turn dedup bitmask.
static void morale_eval_in_battle_rules(uint8_t rtype, int cond_val, int caster_is_player, void *unit) {
  uint8_t i;
  if (!g_mission || !g_morale_active || g_morale_action_busy) return;
  for (i = 0; i < g_mission->in_rule_cnt && i < 32; i++) {
    const morale_in_rule *r = &kMoraleInRules[kMoraleMissionRuleIdx[g_mission->in_rule_off + i]];
    uint32_t bit = 1u << i;
    uint16_t cond_first = r->cond_cnt > 0 ? kMoraleRuleConds[r->cond_off] : 0;
    int delta;
    if (r->type != rtype) continue;
    if (g_in_rule_turn_mask & bit) continue;
    if (!morale_rule_allows_caster(r->type, r->side, r->cond_cnt, cond_first, caster_is_player)) continue;
    if (!morale_rule_matches_cond(r, cond_val)) continue;
    delta = morale_rule_delta(r->type, r->side, r->cond_cnt, cond_first, r->value, caster_is_player);
    {
      int before = g_morale_pending;
      int diff;
      g_morale_pending = morale_clampi(g_morale_pending + delta, 0, g_morale_max);
      morale_stat_note_gain(delta);
      diff = g_morale_pending - before;
      if (diff != 0) morale_push_delta_toast(diff, unit);
    }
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
  {
    int before = g_morale_pending;
    int diff;
    long long total = (long long)p0 + (long long)match_cnt * (long long)p1;
    long long signed_delta = is_player ? total : -total;
    if (signed_delta > MORALE_STAT_GAIN_CAP) signed_delta = MORALE_STAT_GAIN_CAP;
    if (signed_delta < 0) signed_delta = 0;
    g_morale_pending = morale_apply_delta(g_morale_pending, g_morale_max, is_player, p0, p1, match_cnt);
    morale_stat_note_gain((int)signed_delta);
    diff = g_morale_pending - before;
    if (diff != 0) morale_push_delta_toast(diff, caster);
  }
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
// Verified in JP 11.0.0 BattleUnit::procSkill (0x134c218/0x134c244/0x134cd1c): w7 is the target index
// starting at 0 (autoSkill/nvxSkill also pass w7=0), so counting target_idx==0 records AoE/self/all-ally
// skills (including 917062/917872) once per cast while still counting each cast of a W-casted limit>=2 skill.
static int morale_do_use_count(exvkr_ctx *c) {
  const void *params = (const void *)(uintptr_t)c->x[2];
  void *caster = (void *)(uintptr_t)c->x[3];
  int target_idx = (int)(int32_t)c->x[7];
  size_t len = 0;
  const char *s = params ? exvkr_str_data(params, &len) : NULL;
  int skill_id = 0, key = 0, p2 = 0, p3 = 0, limit, used = 0, eff_limit = 0;

  if (!morale_use_count_should_record(target_idx)) return 1;
  g_use_count_1014++;
  morale_note_active();
  if (!s || len == 0 || !morale_csv_int(s, len, 0, &skill_id) || skill_id <= 0) return 1;
  key = (int)morale_limited_skill_key((uint32_t)skill_id);
  morale_csv_int(s, len, 2, &p2);
  morale_csv_int(s, len, 3, &p3);
  limit = (p2 > 0) ? p2 : (p3 > 0 ? p3 : 1);

  if (morale_use_record(g_use_1014, MORALE_MAX_USE_SLOTS, caster, key, limit, target_idx, &used, &eff_limit)) {
    morale_battle_resolve();
    if (caster && p_add_interval) p_add_interval(caster, skill_id, 999, 999, 1, 0);
    EXVKR_LOG("JP_MORALE 1014 locked skill=%d key=%d unit=%p (%d/%d)", skill_id, key, caster, used, eff_limit);
  }
  return 1;
}

// Remaining uses of a GL Grandis (op 1014) limited skill for a BattleUnit.
// Returns -1 when the skill has no usage limit, otherwise limit - used clamped to >= 0.
int morale_limited_skill_remaining(void *unit, int skill_id) {
  uint32_t key;
  int limit, used;
  if (skill_id <= 0) return -1;
  key = morale_limited_skill_key((uint32_t)skill_id);
  limit = morale_limited_skill_limit(key);
  if (limit <= 0) return -1;
  used = ((uintptr_t)unit > 0x10000u) ? morale_use_get(g_use_1014, MORALE_MAX_USE_SLOTS, unit, (int)key) : 0;
  if (used > limit) used = limit;
  return limit - used;
}

// ---- Battle ability menu name marks (Grandis remaining count / morale charge skill) ----
// libc++ std::string::assign(const char*, unsigned long) at dynsym 0x131e718.
// SkillData+0x40 is a real libc++ std::string (getName 0x1600af0 adds #0x40),
// so assign() mutates the member directly with no fabricated string object.
// If the symbol is unavailable (Android only), the pointer stays NULL and all
// name mutation below is skipped safely.
typedef void *(*morale_str_assign_fn)(void *, const char *, size_t);
static morale_str_assign_fn p_skill_name_assign;
static int g_skill_name_resolved;

static void morale_skill_name_resolve(void) {
  if (g_skill_name_resolved) return;
  p_skill_name_assign = (morale_str_assign_fn)exvkr_sym(
      "_ZNSt6__ndk112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEE6assignEPKcm");
  g_skill_name_resolved = 1;
}

// Android SkillData::getName/setName operate on a libc++ std::string at SkillData+0x40
// (verified from JP 11.0.0 disassembly: getName 0x1600af0 add x1,x0,#0x40; setName 0x1600afc).
static int morale_skill_name_read(void *skill, char *out, size_t cap) {
  const unsigned char *s;
  uint64_t sz = 0, ptr = 0;
  const char *data;
  if (!skill || (uintptr_t)skill <= 0x10000u || cap == 0) return -1;
  s = (const unsigned char *)skill + 0x40;
  if (s[0] & 1u) {
    memcpy(&sz, s + 8, sizeof sz);
    memcpy(&ptr, s + 16, sizeof ptr);
    if ((uintptr_t)ptr <= 0x10000u || sz > 511u) return -1;
    data = (const char *)(uintptr_t)ptr;
  } else {
    sz = (uint64_t)(s[0] >> 1);
    if (sz > 22u) return -1;
    data = (const char *)(s + 1);
  }
  if (sz >= cap) return -1;
  if (sz) memcpy(out, data, (size_t)sz);
  out[sz] = 0;
  return (int)sz;
}

static int morale_skill_marker_tail(const char *tail) {
  if (tail[0] != '[') return 0;
  if (strcmp(tail, "[사기]") == 0) return 1;
  if (strncmp(tail, "[잔여", strlen("[잔여")) == 0) return 1;
  if (strncmp(tail, "[사기·잔여", strlen("[사기·잔여")) == 0) return 1;
  return 0;
}

static int morale_skill_name_strip_marker(char *buf) {
  size_t len = strlen(buf);
  if (len < 2) return 0;
  while (len >= 2) {
    if (buf[len - 2] == ' ' && buf[len - 1] == '[') {
      char *tail = buf + len - 1;
      if (tail[strlen(tail) - 1] == ']' && morale_skill_marker_tail(tail)) {
        buf[len - 2] = 0;
        return 1;
      }
    }
    len--;
  }
  return 0;
}

static void morale_skill_name_write(void *skill, const char *name, size_t len) {
  if (!p_skill_name_assign || !skill || !name) return;
  p_skill_name_assign((uint8_t *)skill + 0x40, name, len);
}

static void morale_skill_apply_marks(void *skill, int skill_id, int remaining, int is_charge) {
  char cur[192], base_name[192], next_name[192], marker[48];
  int len, stripped;
  (void)skill_id;
  if (!skill || (uintptr_t)skill <= 0x10000u) return;
  morale_skill_name_resolve();
  if (!p_skill_name_assign) return;
  len = morale_skill_name_read(skill, cur, sizeof cur);
  if (len < 0) return;

  if (remaining >= 0 && is_charge) snprintf(marker, sizeof marker, " [사기·잔여%d]", remaining);
  else if (remaining >= 0) snprintf(marker, sizeof marker, " [잔여%d]", remaining);
  else if (is_charge) snprintf(marker, sizeof marker, " [사기]");
  else marker[0] = 0;

  memcpy(base_name, cur, (size_t)len + 1);
  stripped = morale_skill_name_strip_marker(base_name);
  if (!marker[0] && !stripped) return;
  if ((size_t)snprintf(next_name, sizeof next_name, "%s%s", base_name, marker) >= sizeof next_name) return;
  if (strcmp(cur, next_name) == 0) return;
  morale_skill_name_write(skill, next_name, strlen(next_name));
}

// Block duplicate selection of GL Grandis (op 1014) skills inside multicast queues before turn execution.
// Also marks battle-ability names with remaining uses (Grandis) and/or a morale-charge tag.
int exvkr_h_morale_ability_is_use_enable(exvkr_ctx *c) {
  void *scene = (void *)(uintptr_t)c->x[0];
  void *skill = (void *)(uintptr_t)c->x[1];
  int *out_reason = (int *)(uintptr_t)c->x[2];
  void *const *svt;
  morale_int_p_fn get_sid;
  uint32_t skill_id, key;
  int limit, used, queued = 0, remaining = -1, is_charge;
  void *unit, *arr;

  if ((uintptr_t)scene <= 0x10000u || (uintptr_t)skill <= 0x10000u) return 0;
  svt = *(void *const *const *)skill;
  if ((uintptr_t)svt <= 0x10000u) return 0;
  get_sid = (morale_int_p_fn)svt[0x20 / sizeof(void *)];
  if ((uintptr_t)get_sid <= 0x10000u) return 0;

  skill_id = (uint32_t)get_sid(skill);
  key = morale_limited_skill_key(skill_id);
  limit = morale_limited_skill_limit(key);
  is_charge = morale_is_charge_skill(skill_id) || morale_is_charge_skill(key);
  if (limit <= 0 && !is_charge) return 0;

  unit = *(void *const *)((const char *)scene + EXVKR_SCENE_OFF(0x5a0));
  if ((uintptr_t)unit <= 0x10000u) return 0;
  used = (limit > 0) ? morale_use_get(g_use_1014, MORALE_MAX_USE_SLOTS, unit, (int)key) : 0;
  remaining = (limit > 0) ? morale_limited_skill_remaining(unit, (int)skill_id) : -1;

  if (limit > 0) {
    arr = *(void *const *)((const char *)scene + EXVKR_SCENE_OFF(0x5d8));
    if ((uintptr_t)arr > 0x10000u) {
      const void *data = *(const void *const *)((const char *)arr + 0x30);
      if ((uintptr_t)data > 0x10000u) {
        int num = *(const int *)data;
        void *const *elems = *(void *const *const *)((const char *)data + 0x10);
        if (num > 0 && num <= 16 && (uintptr_t)elems > 0x10000u) {
          int i;
          for (i = 0; i < num; i++) {
            void *elem = elems[i];
            void *const *evt, *sd;
            morale_ptr1_fn get_sd;
            void *const *sdvt;
            morale_int_p_fn get_sd_id;
            if ((uintptr_t)elem <= 0x10000u) continue;
            evt = *(void *const *const *)elem;
            if ((uintptr_t)evt <= 0x10000u) continue;
            get_sd = (morale_ptr1_fn)evt[0x10 / sizeof(void *)];
            if ((uintptr_t)get_sd <= 0x10000u) continue;
            sd = get_sd(elem);
            if ((uintptr_t)sd <= 0x10000u) continue;
            sdvt = *(void *const *const *)sd;
            if ((uintptr_t)sdvt <= 0x10000u) continue;
            get_sd_id = (morale_int_p_fn)sdvt[0x20 / sizeof(void *)];
            if ((uintptr_t)get_sd_id <= 0x10000u) continue;
            if (morale_limited_skill_key((uint32_t)get_sd_id(sd)) == key) queued++;
          }
        }
      }
    }
    if (remaining >= 0) {
      remaining -= queued;
      if (remaining < 0) remaining = 0;
    }
  }

  morale_skill_apply_marks(skill, (int)skill_id, remaining, is_charge);

  if (limit > 0 && morale_limited_skill_is_blocked(limit, used, queued)) {
    if ((uintptr_t)out_reason > 0x10000u) *out_reason = 6;
    c->x[0] = 0;
    return 1;
  }
  return 0;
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
  void *live[MORALE_MAX_UNIT_SLOTS];
  int live_n, i, is_player, turn_seq;
  if (!unit) return;
  morale_battle_resolve();
  live_n = morale_collect_live_units(live, MORALE_MAX_UNIT_SLOTS, 1);
  if (live_n <= 0 || !morale_ptr_in_list(unit, live, live_n)) return;
  if (morale_unit_is_dead(unit)) return;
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
      if (!p->unit) continue;
      if (!morale_ptr_in_list(p->unit, live, live_n)) {
        memset(p, 0, sizeof *p);
        continue;
      }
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
      if (!p->unit) continue;
      if (!morale_ptr_in_list(p->unit, live, live_n)) {
        if (!p->fired && g_pass_10002_pending > 0) g_pass_10002_pending--;
        memset(p, 0, sizeof *p);
        continue;
      }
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
      if (!p->unit) continue;
      if (!morale_ptr_in_list(p->unit, live, live_n)) {
        if (!p->fired && g_pass_10006_pending > 0) g_pass_10006_pending--;
        memset(p, 0, sizeof *p);
        continue;
      }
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

int exvkr_cow_morale_calc(int mission_id, int area_id, int total_ex, int *cur, int *max) {
  const morale_mission_entry *m = morale_mission_lookup(mission_id, area_id);
  int mx, c;
  if (!m || (int)m->max_morale <= 0) {
    if (cur) *cur = 0;
    if (max) *max = 0;
    return 0;
  }
  mx = (int)m->max_morale;
  c = morale_clampi(mx / 2 + morale_calc_before_battle_bonus(m, total_ex), 0, mx);
  if (cur) *cur = c;
  if (max) *max = mx;
  return 1;
}

/* r7u59: read-only detail for the 940007 morale-info scene. Shares only the
   mission/action/rule tables (no battle-scene or popup calls), so the
   screen-4 scene can never disturb an ongoing battle. Player Will falls
   back to kMoraleDefaultWills exactly like morale_get_wills.
   r7u60 HIGH-1: defs[].threshold is a raw morale amount on the mission's
   0..max_morale scale, NOT a percent. Convert with the canonical
   morale_pct(threshold, max_morale) (jp_morale_logic.h: clamp*200/max,
   0..200) exactly like the battle checks at :1135/:2869. The old /100
   assumed max_morale == 20000 and misreported every other mission. */
static void morale_fill_skill_infos(const morale_action_def *defs, int cnt, int max_morale,
                                    exvkr_morale_skill_info *out, int cap, int *out_cnt, int is_despair) {
  int i, stored = 0;
  if (!defs || !out) return;
  for (i = 0; i < cnt; i++) {
    /* r7u63: 915924 (Empty Skill dummy) is never a display skill; in the original
       F_MORALE_MISSION_MST it only occurs as enemy Despair, so classify it enemy
       even when is_despair==0. i is the original per-side slot index and is never
       renumbered by the skip. */
    if (morale_skill_is_enemy((int)defs[i].skill_id, is_despair) && defs[i].skill_id == 915924) continue;
    if (stored < cap) {
      const morale_will_text *wt =
          is_despair ? morale_despair_text_lookup(defs[i].skill_id) : morale_will_text_lookup(defs[i].skill_id);
      if (!wt && is_despair) wt = morale_will_text_lookup(defs[i].skill_id);
      out[stored].skill_id = defs[i].skill_id;
      out[stored].threshold_pct = morale_pct((int)defs[i].threshold, max_morale);
      out[stored].cooldown = defs[i].cooldown;
      out[stored].name_ko = wt ? wt->name_ko : "";
      out[stored].desc_ko = wt ? wt->desc_ko : "";
      out[stored].icon_file = morale_action_icon_file(defs[i].skill_id);
      out[stored].symbol_code = (i >= 0 && i < 6) ? (uint8_t)(i + 1) : 0;
    }
    stored++;
  }
  if (out_cnt) *out_cnt = stored;
}

int exvkr_cow_morale_detail(int mission_id, int area_id, int total_ex, int *cur, int *max, int *init_offset,
                            int *ko_delta, exvkr_morale_skill_info *wills, int will_cap, int *will_cnt,
                            exvkr_morale_skill_info *despairs, int despair_cap, int *despair_cnt,
                            exvkr_morale_trigger_info *triggers, int trigger_cap, int *trigger_cnt) {
  const morale_mission_entry *m = morale_mission_lookup(mission_id, area_id);
  int i;
  if (cur) *cur = 0;
  if (max) *max = 0;
  if (init_offset) *init_offset = 0;
  if (ko_delta) *ko_delta = MORALE_KO_DELTA;
  if (will_cnt) *will_cnt = 0;
  if (despair_cnt) *despair_cnt = 0;
  if (trigger_cnt) *trigger_cnt = 0;
  if (!m || (int)m->max_morale <= 0) return 0;
  if (max) *max = (int)m->max_morale;
  if (cur)
    *cur = morale_clampi((int)m->max_morale / 2 + morale_calc_before_battle_bonus(m, total_ex), 0,
                         (int)m->max_morale);
  if (init_offset) *init_offset = (int)m->init_offset;
  if (ko_delta) *ko_delta = (int)m->ko_delta;
  if (m->will_cnt > 0)
    morale_fill_skill_infos(&kMoraleActions[m->will_off], (int)m->will_cnt, (int)m->max_morale, wills, will_cap,
                            will_cnt, 0);
  else
    morale_fill_skill_infos(kMoraleDefaultWills, MORALE_DEFAULT_WILL_COUNT, (int)m->max_morale, wills, will_cap,
                            will_cnt, 0);
  if (m->despair_cnt > 0)
    morale_fill_skill_infos(&kMoraleActions[m->despair_off], (int)m->despair_cnt, (int)m->max_morale, despairs,
                            despair_cap, despair_cnt, 1);
  if (triggers && trigger_cnt) {
    int stored = 0;
    for (i = 0; i < (int)m->in_rule_cnt && stored < trigger_cap; i++) {
      const morale_in_rule *r = &kMoraleInRules[kMoraleMissionRuleIdx[m->in_rule_off + i]];
      /* r7u64: the condition id/count joins the dedup key so rules that
         differ only by their buff group (e.g. elemental-resist subsets)
         each keep their own Influences row and label. */
      int cond_first = r->cond_cnt > 0 ? (int)kMoraleRuleConds[r->cond_off] : 0;
      int j, dup = 0;
      for (j = 0; j < stored; j++) {
        if (triggers[j].type == r->type && triggers[j].side == r->side && triggers[j].value == r->value &&
            triggers[j].cond_first == cond_first && triggers[j].cond_cnt == (int)r->cond_cnt) {
          dup = 1;
          break;
        }
      }
      if (dup) continue;
      triggers[stored].type = r->type;
      triggers[stored].side = r->side;
      triggers[stored].value = r->value;
      triggers[stored].cond_first = cond_first;
      triggers[stored].cond_cnt = (int)r->cond_cnt;
      stored++;
    }
    *trigger_cnt = stored;
  }
  return 1;
}

// ---- hooks ------------------------------------------------------------------------------------------------
// CoW gambit sync: Python writes <files>/exvius/cow_gambit_sync.txt ("season=..;area=..;ids=..").
// When present it is authoritative (matching area restores ids, empty ids clears; mismatch/corrupt = empty).
// When absent, fall back to the in-process RAM snapshot only if it belongs to the same mission area.
static int morale_load_cow_sync_ids(int mid, int32_t *ids, int cap) {
  const char *dir = exvkr_exvius_dir();
  char path[512];
  size_t len = 0;
  char *data;
  int season = 0, area = 0, cnt = 0;
  int cur_area = morale_cow_cur_area(mid);
  if (!ids || cap <= 0) return 0;
  if (dir && dir[0]) {
    snprintf(path, sizeof path, "%scow_gambit_sync.txt", dir);
    data = exvkr_read_file(path, &len);
    if (data) {
      int ok = morale_parse_cow_gambit_sync(data, &season, &area, ids, cap, &cnt);
      free(data);
      if (ok == 0 && area == cur_area) {
        exvkr_cow_set_sel_ids(ids, cnt);
        return cnt;
      }
      return 0;
    }
  }
  if (cur_area <= 0 || exvkr_cow_get_sel_area() != cur_area) return 0;
  return exvkr_cow_get_sel_ids(ids, cap);
}

int exvkr_h_morale_battle_init(exvkr_ctx *c) {
  void *bmgr = (void *)(uintptr_t)c->x[0];
  void *scene = (void *)(uintptr_t)c->x[1];
  int start, mid = 0, aid = 0;

  morale_battle_resolve();
  g_battle_mgr = bmgr;
  g_leader_ready = g_leader_logged = 0;
  g_mission = NULL;
  g_mission_id = 0;
  g_ex_bonus_applied = 0;
  g_morale_action_busy = 0;
  g_in_rule_turn_mask = 0;
  memset(g_despair_cd, 0, sizeof g_despair_cd);
  g_despair_used_mask = 0;
  g_despair_pending_turn = 0;
  g_morale_player_turn_seen = 0;
  g_despair_wait_ticks = 0;
  g_despair_chain_wait = 0;
  memset(g_will_cd, 0, sizeof g_will_cd);
  memset(g_elem_abs, 0, sizeof g_elem_abs);
  memset(g_heal_red, 0, sizeof g_heal_red);
  memset(g_use_1014, 0, sizeof g_use_1014);
  memset(g_pass_10007, 0, sizeof g_pass_10007);
  g_npass_10007 = 0;
  memset(g_pass_10002, 0, sizeof g_pass_10002);
  g_npass_10002 = 0;
  g_pass_10002_pending = 0;
  memset(g_pass_10006, 0, sizeof g_pass_10006);
  g_npass_10006 = 0;
  g_pass_10006_pending = 0;
  g_morale_turn_seq = 1;
  g_morale_enemy_turn_seq = 1;
  /* r7u65: per-battle result counters + stale snapshot invalidation. */
  g_cow_stat_turn_dmg = 0;
  g_cow_stat_max_dmg_turn = 0;
  g_cow_stat_weak_hits = 0;
  g_cow_stat_turns = 0;
  g_cow_stat_max_chain = 0;
  g_cow_stat_dead_count = 0;
  g_cow_stat_morale_gained = 0;
  g_cow_snap_valid = 0;
  g_cow_snap_max_dmg_turn = 0;
  g_cow_snap_weak_hits = 0;
  g_cow_snap_turns = 0;
  g_cow_snap_max_chain = 0;
  g_cow_snap_dead_count = 0;
  g_cow_snap_final_morale = 0;
  g_cow_snap_morale_gained = 0;
  g_cow_snap_another_active = 0;
  g_cow_snap_another_season = 0;
  g_cow_snap_another_tier = 0;
  g_cow_snap_another_chance_clear = 0;
  morale_another_reset(&g_another);
  morale_heal_charge_reset(&g_heal_charge);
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
  morale_another_init(&g_another, mid, aid);
  if (g_another.active)
    EXVKR_LOG("JP_MORALE another init season=%d tier=%d mania_thresh=%d", g_another.season, g_another.tier,
              g_another.mania_threshold_pct);
  /* r7u70 HIGH: a non-CoW battle start must never inherit a stale
     CoW result latch left by a retire/defeat (retire -> next normal
     quest / DV battle). Release it structurally here. */
  if (mid < 98000000 || mid > 98009999) exvkr_cow_clear_result_latch();
  g_mission = (mid > 0) ? morale_mission_lookup(mid, aid) : NULL;
  memset(&g_gambit, 0, sizeof g_gambit);
  g_in_elem_absorb = 0;
  g_cow_active = morale_cow_active_mission(mid) ? 1 : 0;
  if (g_cow_active) {
    int32_t gids[16];
    int gcnt = morale_load_cow_sync_ids(mid, gids, 16);
    morale_gambit_init(&g_gambit, gids, gcnt);
    if (gcnt > 0) {
      char glog[160];
      size_t gused = 0;
      int gi;
      glog[0] = '\0';
      for (gi = 0; gi < gcnt; gi++) {
        char item[16];
        int len = snprintf(item, sizeof item, "%s%d", gi ? "," : "", (int)gids[gi]);
        if (len <= 0 || gused + (size_t)len + 1 >= sizeof glog) break;
        memcpy(glog + gused, item, (size_t)len);
        gused += (size_t)len;
        glog[gused] = '\0';
      }
      EXVKR_LOG("JP_MORALE gambits cnt=%d ids=%s stats=%d,%d,%d,%d elem=%d status=%d chain=%d heal=%d init=%d hplock=%d",
                gcnt, glog, g_gambit.party_stat_pct[0], g_gambit.party_stat_pct[1], g_gambit.party_stat_pct[2],
                g_gambit.party_stat_pct[3], g_gambit.party_elem_add, g_gambit.party_status_add,
                g_gambit.chain_cap_pct, g_gambit.party_heal_pct, g_gambit.party_init_hp_pct, g_gambit.hp_lock_cnt);
    }
  }

  g_morale_max = g_mission ? (int)g_mission->max_morale : MORALE_MAX_DEFAULT;
  g_morale_ex_bonus = 0;
  start = morale_clampi(g_morale_max / 2 + (g_mission ? (int)g_mission->init_offset : 0), 0, g_morale_max);
  g_morale_pending = start;
  g_morale = start;
  morale_bar_anim_snap();
  g_morale_active = g_mission ? 1 : 0;
  if (!g_morale_active) {
    morale_another_reset(&g_another);
    morale_heal_charge_reset(&g_heal_charge);
  }
  g_use_count_1014 = 0;
  g_morale_delegating = 0;
  g_morale_stat_busy = 0;
  g_touch_owned = NULL;
  g_touch_started_in_popup = 0;
  g_nlogged = 0;
  memset(g_dead_seen, 0, sizeof g_dead_seen);
  g_dead_idx = 0;
  // Detach (if still parented to MORALE_LAYER) and release any retained HUD nodes from a previous battle.
  morale_hud_clear();
  g_scene = scene;
  g_leader_ready = scene != NULL;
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
  if (g_despair_chain_wait > 0) return; // ~1s minimum gap between chained Despair fires (no frame-level overlap)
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
  if (cnt > 6) cnt = 6;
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
  // Mark used + set cooldown + arm the 60-frame chain guard BEFORE executing: each skill fires at
  // most once per enemy turn (used_mask), so a cd==0 skill can never re-pick in a tight loop.
  g_despair_used_mask |= (uint8_t)(1u << idx);
  g_despair_cd[idx] = act->cooldown;
  g_despair_chain_wait = 60;
  g_despair_wait_ticks = 0;
  if (morale_exec_action_skill(act->skill_id, boss, 0)) {
    morale_show_banner("\xEC\xA0\x81\xEC\x9D\x98 \xEC\xA0\x88\xEB\xA7\x9D \xEB\xB0\x9C\xEB\x8F\x99!");
    EXVKR_LOG("JP_MORALE despair(loop) fired idx=%d skill=%d cd=%d enemy_m=%d/%d", idx, act->skill_id,
              (int)act->cooldown, g_morale_max - g_morale, g_morale_max);
  }
  if (g_scene) morale_hud_draw(g_scene, 1); // refresh HUD icon remaining-turn numbers immediately
}

int exvkr_h_morale_loop(exvkr_ctx *c) {
  void *scene = (void *)(uintptr_t)c->x[0];
  if (scene) {
    if (!g_scene) g_scene = scene;
    if (scene == g_scene && g_morale_active) {
      g_hud_tick++;
      if (g_bar_anim_dur > 0 && g_bar_anim_tick < g_bar_anim_dur) {
        g_bar_anim_tick++;
        g_hud_morale = -1;
      }
      if (g_despair_chain_wait > 0) g_despair_chain_wait--;
      if (g_popup_open && p_bmgr_now_turn && g_battle_mgr && p_bmgr_now_turn(g_battle_mgr) != 1) {
        morale_popup_close();
        g_touch_owned = NULL;
      }
      morale_tick_enemy_despair();
      morale_delta_toasts_tick();
      morale_hud_draw(scene, 0);
    }
  }
  return 0;
}

int exvkr_h_morale_scene_invisible(exvkr_ctx *c) {
  void *scene = (void *)(uintptr_t)c->x[0];
  if (scene && scene == g_scene) {
    if (g_popup_open) morale_popup_close();
    g_touch_owned = NULL;
    g_touch_started_in_popup = 0;
    g_in_elem_absorb = 0;
    g_cow_active = 0;
    g_leader_ready = 0;
  }
  return 0;
}

// r7u65: read-only snapshot of the last CoW battle's result stats, taken
// in the scene destructor before the reset below. Returns 1 when a valid
// snapshot exists (outs filled, NULL-safe), else 0 with zeroed outs.
int exvkr_cow_battle_stats_snapshot(int64_t *max_dmg_turn, int *weak_hits, int *max_chain, int *turns,
                                    int *final_morale, int *morale_gained, int *dead_count) {
  if (max_dmg_turn) *max_dmg_turn = g_cow_snap_valid ? g_cow_snap_max_dmg_turn : 0;
  if (weak_hits) *weak_hits = g_cow_snap_valid ? g_cow_snap_weak_hits : 0;
  if (max_chain) *max_chain = g_cow_snap_valid ? g_cow_snap_max_chain : 0;
  if (turns) *turns = g_cow_snap_valid ? g_cow_snap_turns : 0;
  if (final_morale) *final_morale = g_cow_snap_valid ? g_cow_snap_final_morale : 0;
  if (morale_gained) *morale_gained = g_cow_snap_valid ? g_cow_snap_morale_gained : 0;
  if (dead_count) *dead_count = g_cow_snap_valid ? g_cow_snap_dead_count : 0;
  return g_cow_snap_valid ? 1 : 0;
}

int exvkr_cow_another_result(int *season, int *tier, int *chance_time_clear) {
  int valid = (g_cow_snap_valid && g_cow_snap_another_active) ? 1 : 0;
  if (season) *season = valid ? g_cow_snap_another_season : 0;
  if (tier) *tier = valid ? g_cow_snap_another_tier : 0;
  if (chance_time_clear) *chance_time_clear = valid ? g_cow_snap_another_chance_clear : 0;
  return valid;
}

int exvkr_cow_another_chance_defeated(void) {
  return (g_cow_snap_valid && g_cow_snap_another_active && g_cow_snap_another_chance_clear) ? 1 : 0;
}

int exvkr_morale_active_mission_id(void) {
  if (!g_morale_active) return -1;
  return g_mission_id > 0 ? g_mission_id : -1;
}

int exvkr_h_morale_scene_dtor(exvkr_ctx *c) {
  void *scene = (void *)(uintptr_t)c->x[0];
  if (scene && scene == g_scene) {
    /* r7u65: snapshot BEFORE any reset below (final turn flush included;
       turns backs up to BattleManager::getTurnCnt converted to party turns). */
    if (g_morale_active) {
      int turn_cnt = 0;
      if (g_cow_stat_turn_dmg > g_cow_stat_max_dmg_turn) g_cow_stat_max_dmg_turn = g_cow_stat_turn_dmg;
      if (p_bmgr_turn_cnt && g_battle_mgr) {
        int raw_turn = p_bmgr_turn_cnt(g_battle_mgr);
        if (raw_turn > 0) turn_cnt = (raw_turn - 1) / 2 + 1;
      }
      g_cow_snap_max_dmg_turn = g_cow_stat_max_dmg_turn;
      g_cow_snap_weak_hits = g_cow_stat_weak_hits;
      g_cow_snap_turns = g_cow_stat_turns > turn_cnt ? g_cow_stat_turns : turn_cnt;
      if (g_cow_snap_turns < 1) g_cow_snap_turns = 1; /* valid victory: >= 1 turn */
      g_cow_snap_max_chain = g_cow_stat_max_chain;
      g_cow_snap_dead_count = g_cow_stat_dead_count;
      g_cow_snap_final_morale = g_morale_pending;
      g_cow_snap_morale_gained = g_cow_stat_morale_gained;
      g_cow_snap_another_active = g_another.active;
      g_cow_snap_another_season = g_another.season;
      g_cow_snap_another_tier = g_another.tier;
      g_cow_snap_another_chance_clear = g_another.chance_time_clear_armed;
      g_cow_snap_valid = 1;
    }
    morale_hud_clear();
    g_touch_owned = NULL;
    g_touch_started_in_popup = 0;
    g_scene = NULL;
    g_leader_ready = g_leader_logged = 0;
    g_battle_mgr = NULL;
    g_mission = NULL;
    g_morale_active = 0;
    g_morale_delegating = 0;
    g_morale_stat_busy = 0;
    g_morale_action_busy = 0;
    g_despair_used_mask = 0;
    g_despair_pending_turn = 0;
    g_morale_player_turn_seen = 0;
    g_despair_wait_ticks = 0;
    g_despair_chain_wait = 0;
    memset(g_pass_10007, 0, sizeof g_pass_10007);
    g_npass_10007 = 0;
    memset(g_pass_10002, 0, sizeof g_pass_10002);
    g_npass_10002 = 0;
    g_pass_10002_pending = 0;
    memset(g_pass_10006, 0, sizeof g_pass_10006);
    g_npass_10006 = 0;
    g_pass_10006_pending = 0;
    g_morale_turn_seq = 0;
    g_morale_enemy_turn_seq = 0;
    g_p10007_done_tp = -1;
    g_p10007_done_te = -1;
    g_p10007_done_m = -1;
    memset(&g_gambit, 0, sizeof g_gambit);
    memset(g_elem_abs, 0, sizeof g_elem_abs);
    memset(g_heal_red, 0, sizeof g_heal_red);
    memset(g_use_1014, 0, sizeof g_use_1014);
    g_in_elem_absorb = 0;
    g_cow_active = 0;
    morale_another_reset(&g_another);
    morale_heal_charge_reset(&g_heal_charge);
    morale_bar_anim_snap();
    EXVKR_LOG("JP_MORALE dtor scene=%p", scene);
  }
  return 0;
}

// Called from WaveBattleScene::switchWaveBattleProgress hook before the next wave begins so
// preemptive Turn 0 in wave 2/3 (e.g. CoW S35) skips Enemy Despair just like wave 1.
void exvkr_morale_on_wave_switch(void) {
  g_morale_player_turn_seen = 0;
  g_despair_pending_turn = 0;
  g_despair_used_mask = 0;
  g_despair_wait_ticks = 0;
  g_despair_chain_wait = 0;
}

// Verified in JP 11.0.0 libgame.so: BattleParty::initTurn (0x13de850) is called at battle start
// (BattleScene::initBattle 0x161cf9c) and on every turn transition (BattleManager::changeNextTurn 0x1423d2c).
int exvkr_h_morale_init_turn(exvkr_ctx *c) {
  void *party = (void *)(uintptr_t)c->x[0];
  int is_enemy_party = 0;

  morale_battle_resolve();
  if (g_popup_open) morale_popup_close(); // g_touch_owned deliberately kept: in-flight touch is consumed by moved/ended
  if (g_mission && !g_ex_bonus_applied) morale_apply_party_ex_bonus();

  if (party) {
    void *ep = morale_get_party(0);
    if (ep && party == ep) {
      is_enemy_party = 1;
    } else {
      void *u0 = morale_party_unit(party, 0);
      if (u0 && !morale_unit_is_player(u0)) is_enemy_party = 1;
    }
  }

  // GL changeNextTurn(2) timing: pending -> displayed is finalized ONLY at enemy-party turn
  // start. Player-party turn start must not finalize (pending keeps accumulating).
  {
    int old_morale = g_morale;
    g_morale = morale_turn_finalize_pending(g_morale, g_morale_pending, is_enemy_party);
    if (g_morale != old_morale) {
      g_bar_anim_from = (g_bar_anim_dur > 0 && g_bar_anim_tick < g_bar_anim_dur)
                            ? morale_bar_anim_value(g_bar_anim_from, g_bar_anim_to, g_bar_anim_tick, g_bar_anim_dur, NULL)
                            : old_morale;
      g_bar_anim_to = g_morale;
      g_bar_anim_tick = 0;
      g_bar_anim_dur = MORALE_BAR_ANIM_FRAMES;
    }
  }
  g_hud_morale = -1;
  g_in_rule_turn_mask = 0;

  if (is_enemy_party) {
    g_morale_enemy_turn_seq++;
    g_despair_used_mask = 0;
    g_despair_chain_wait = 0;
    g_despair_wait_ticks = 0;
    // Multi-wave transition: reset Type 8 enemy slots when any tracked enemy pointer is no longer in the party.
    if (g_gambit.active && g_gambit.enemy_slot_cnt > 0) {
      void *ep = morale_get_party(0);
      int si, k, stale = 0;
      for (si = 0; si < g_gambit.enemy_slot_cnt; si++) {
        void *sp = g_gambit.enemy_slots[si].unit_ptr;
        int found = 0;
        if (sp && ep) {
          for (k = 0; k < 16; k++) {
            void *v = morale_party_unit(ep, k);
            if (!v) break;
            if (v == sp) {
              found = 1;
              break;
            }
          }
        }
        if (!found) {
          stale = 1;
          break;
        }
      }
      if (stale) morale_gambit_reset_enemy_slots(&g_gambit);
    }
    // Right after finalizing, tick BOTH colors' cooldowns (strict-inequality interval in
    // morale_skill_tick_cd; only while remaining > 0). Valid skills only: orig_idx < 6, no 915924.
    if (g_morale_active) {
      int wcnt = 0, k;
      const morale_action_def *wills = morale_get_wills(&wcnt);
      if (wills) {
        for (k = 0; k < wcnt && k < 6; k++) {
          if (morale_skill_shape_index((int)wills[k].skill_id, k, 0) < 0) continue;
          g_will_cd[k] = (uint8_t)morale_skill_tick_cd(g_morale, 1, (int)wills[k].threshold, (int)g_will_cd[k]);
        }
      }
      if (g_mission) {
        for (k = 0; k < (int)g_mission->despair_cnt && k < 6; k++) {
          const morale_action_def *dact = &kMoraleActions[g_mission->despair_off + k];
          if (morale_skill_shape_index((int)dact->skill_id, k, 1) < 0) continue;
          g_despair_cd[k] = (uint8_t)morale_skill_tick_cd(g_morale, 0, g_morale_max - (int)dact->threshold,
                                                           (int)g_despair_cd[k]);
        }
        // Arm the per-turn loopBattle queue here (GL NEVER fires Enemy Despair inside initTurn).
        // Skip preemptive Turn 0 before the player's first turn has started.
        g_despair_pending_turn = (g_morale_player_turn_seen && g_mission->despair_cnt > 0) ? 1 : 0;
      }
    }
  } else {
    g_morale_player_turn_seen = 1;
    morale_heal_charge_reset(&g_heal_charge); /* reset once per player turn only, not on enemy turns */
    g_morale_turn_seq++;
    if (g_another.active && g_morale_active) {
      int aev = morale_another_on_player_turn(&g_another, morale_pct(g_morale, g_morale_max), g_morale_turn_seq);
      if (aev & MORALE_ANOTHER_EVT_MANIA) morale_show_banner("ANOTHER: Mania Mode");
      if (aev & MORALE_ANOTHER_EVT_CT_START) morale_show_banner("ANOTHER: Chance Time");
      if (aev)
        EXVKR_LOG("JP_MORALE another turn ev=%d season=%d pct=%d focus=%d/%d ct=%d left=%d", aev, g_another.season,
                  morale_pct(g_morale, g_morale_max), g_another.focus_pts, g_another.focus_cap,
                  g_another.chance_time_active, g_another.chance_time_turns_left);
    }
    g_despair_pending_turn = 0;
    g_despair_used_mask = 0;
    g_despair_wait_ticks = 0;
    // Type 8 HP Lock advances only at player-party turn start (not enemy-party initTurn,
    // which fires in the same round and would clear triggered_this_turn before the next player turn).
    if (g_gambit.active) morale_gambit_on_turn_advance(&g_gambit);
    /* r7u65: player turn boundary — flush last turn's damage, count turns. */
    if (g_morale_active) {
      if (g_cow_stat_turn_dmg > g_cow_stat_max_dmg_turn) g_cow_stat_max_dmg_turn = g_cow_stat_turn_dmg;
      g_cow_stat_turn_dmg = 0;
      g_cow_stat_turns++;
    }
  }

  // Tick down 1017/1019 turn counters for units on the party beginning its turn.
  morale_tick_unit_effects(!is_enemy_party);

  // Type 8 gambit 8003: party initial HP 20%. Runs on the first valid initTurn regardless of which side
  // acts first, over the living player party (damaged or full), and latches only after a valid unit is processed.
  if (g_gambit.active && g_gambit.party_init_hp_pct > 0 && !g_gambit.party_init_hp_done) {
    void *pp = morale_get_party(1);
    int k, valid = 0, applied = 0;
    for (k = 0; k < 16 && pp; k++) {
      void *u = morale_party_unit(pp, k);
      int64_t max_hp, cur_hp, target = 0;
      if (!u) break;
      if (morale_unit_is_dead(u)) continue;
      if (!p_unit_total_max_hp) continue;
      max_hp = p_unit_total_max_hp(u);
      if (max_hp <= 0) continue;
      cur_hp = max_hp;
      if (p_unit_get_hp) {
        morale_cipher_i64 hpval = p_unit_get_hp(u);
        cur_hp = morale_decode_cipher_i64(hpval.a, hpval.b, hpval.c);
      }
      if (cur_hp <= 0) continue;
      valid++;
      if (morale_gambit_should_set_init_hp(&g_gambit, max_hp, cur_hp, &target) && p_unit_set_hp) {
        p_unit_set_hp(u, target);
        applied++;
      }
    }
    if (valid > 0) {
      g_gambit.party_init_hp_done = 1;
      EXVKR_LOG("JP_MORALE gambit 8003 init_hp pct=%d valid=%d applied=%d done=1", g_gambit.party_init_hp_pct,
                valid, applied);
    }
  }

  // Player Will cooldowns tick at enemy-party turn start (after pending finalize, above) — never here.
  if (!is_enemy_party && g_morale_active) {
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

  if (g_scene && g_morale_active && g_hud_mode != MORALE_HUD_NONE) morale_hud_draw(g_scene, 0);
  return 0;
}

int exvkr_h_morale_init_dead(exvkr_ctx *c) {
  void *unit = (void *)(uintptr_t)c->x[0];
  if (unit) {
    int i;
    for (i = 0; i < MORALE_MAX_UNIT_SLOTS; i++) {
      if (g_elem_abs[i].unit == unit) memset(&g_elem_abs[i], 0, sizeof g_elem_abs[i]);
      if (g_heal_red[i].unit == unit) memset(&g_heal_red[i], 0, sizeof g_heal_red[i]);
    }
    morale_gambit_remove_enemy_slot(&g_gambit, unit);
  }
  if (unit && g_morale_active) {
    int state = *(const int *)((const char *)unit + EXVKR_NODE_OFF(0x310));
    if (state == MORALE_STATE_DEAD && !morale_dead_seen(unit)) {
      int is_player = morale_unit_is_player(unit);
      int ko_mag = g_mission ? (int)g_mission->ko_delta : MORALE_KO_DELTA;
      int delta = is_player ? -ko_mag : ko_mag;
      if (g_morale_active && !is_player && g_another.active && morale_another_on_boss_dead(&g_another)) {
        morale_show_banner("ANOTHER: Chance Time Clear!");
        EXVKR_LOG("JP_MORALE another chance_time boss defeated armed=1");
      }
      {
        int before = g_morale_pending;
        int diff;
        g_morale_pending = morale_clampi(g_morale_pending + delta, 0, g_morale_max);
        morale_stat_note_gain(delta);
        diff = g_morale_pending - before;
        if (diff != 0) morale_push_delta_toast(diff, unit);
      }
      if (is_player) g_cow_stat_dead_count++;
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
      void *caster = (void *)(uintptr_t)c->x[3];
      int is_player = morale_unit_is_player(caster);
      int rule_bid = morale_jp_op_to_rule_buff_id(op);
      morale_eval_in_battle_rules(1, op, is_player, caster);
      if (rule_bid > 0) morale_eval_in_battle_rules(2, rule_bid, is_player, caster);
      if (op == 6) morale_eval_in_battle_rules(3, 0, is_player, caster);
    }
    if (g_another.active && g_mission && g_morale_active && !g_morale_action_busy && !(c->x[5] & 1u)) {
      void *fcaster = (void *)(uintptr_t)c->x[3];
      if (fcaster && (uintptr_t)fcaster > 0x10000u && morale_unit_is_player(fcaster) &&
          morale_another_add_focus(&g_another, MORALE_ANOTHER_FOCUS_PER_CMD) && g_another.chance_time_pending)
        EXVKR_LOG("JP_MORALE another focus ready=%d/%d op=%d", g_another.focus_pts, g_another.focus_threshold, op);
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

// Both setters take a string by value. Leave the caller's object intact
// and give the original function its own six-field temporary, as in morale_delegate_proc_str.
static int morale_delegate_leader(exvkr_ctx *c, int passive) {
  const int op_reg = passive ? 2 : 1;
  const int param_reg = op_reg + 1;
  uint64_t saved_op = c->x[op_reg], saved_param = c->x[param_reg];
  size_t len = 0, made_len = 0;
  const char *s = exvkr_str_data((const void *)(uintptr_t)saved_param, &len);
  // Bonuses depend on a morale battle (including non-CoW morale missions).
  int morale = g_leader_ready && g_mission != NULL;
  char buf[64];
  int n = morale_leader_convert(s, len, morale, buf, sizeof buf);
  if (n < 0) return 0;
  morale_str tmp;
  morale_str_make(&tmp, buf);
  const char *made = exvkr_str_data(tmp.raw, &made_len);
  if (!made || made_len != (size_t)n || memcmp(made, buf, made_len)) {
    morale_str_free(&tmp);
    return 0;
  }
  c->x[op_reg] = 1001;
  c->x[param_reg] = (uint64_t)(uintptr_t)tmp.raw;
  if (!passive && !g_leader_logged) {
    g_leader_logged = 1;
    EXVKR_LOG("JP_MORALE leader mid=%d morale=%d cow=%d ready=%d", g_leader_ready ? g_mission_id : 0,
              morale, g_leader_ready && g_cow_active, g_leader_ready);
  }
  if (passive) exvkr_call_orig(c, morale_set_passive);
  else exvkr_call_orig(c, morale_set_leader);
  c->x[op_reg] = saved_op;
  c->x[param_reg] = saved_param;
  morale_str_free(&tmp);
  return 1;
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
      return morale_delegate_leader(c, 1);
    case MORALE_PASS_MORALE_UNLOCK: {
      size_t len = 0;
      const char *s = params ? exvkr_str_data(params, &len) : NULL;
      int sid = 0, thresh = 100, mode = 1, i, dup = -1, free_idx = -1;
      if (!g_morale_active || !unit) return 1;
      // Do not filter by live party here: PlayerParty::entry calls BattleCharacter::initialize ->
      // setPassiveList BEFORE BattleParty::addBattleUnit. Non-party objects are pruned at eval time.
      if (s && morale_csv_int(s, len, 0, &sid) && sid > 0) {
        int clamped_thresh, clamped_mode;
        morale_csv_int(s, len, 1, &thresh);
        morale_csv_int(s, len, 2, &mode);
        clamped_thresh = morale_clampi(thresh, 0, 200);
        clamped_mode = mode ? 1 : 0;
        for (i = 0; i < g_npass_10007; i++) {
          if (!g_pass_10007[i].unit) {
            if (free_idx < 0) free_idx = i;
            continue;
          }
          if (g_pass_10007[i].unit == unit && g_pass_10007[i].skill_id == sid) {
            dup = i;
            break;
          }
        }
        if (dup >= 0) {
          if (g_pass_10007[dup].thresh_pct != clamped_thresh || g_pass_10007[dup].cmp_mode != clamped_mode) {
            g_pass_10007[dup].thresh_pct = clamped_thresh;
            g_pass_10007[dup].cmp_mode = clamped_mode;
            g_pass_10007[dup].applied_turn = -1;
            g_pass_10007[dup].checked_turn = -1;
            g_pass_10007[dup].checked_morale = -1;
            g_p10007_done_tp = -1;
          }
        } else {
          int slot_idx = (free_idx >= 0) ? free_idx : (g_npass_10007 < MORALE_MAX_PASS_SLOTS ? g_npass_10007++ : -1);
          if (slot_idx >= 0) {
            g_pass_10007[slot_idx].unit = unit;
            g_pass_10007[slot_idx].skill_id = sid;
            g_pass_10007[slot_idx].thresh_pct = clamped_thresh;
            g_pass_10007[slot_idx].cmp_mode = clamped_mode;
            g_pass_10007[slot_idx].applied_turn = -1;
            g_pass_10007[slot_idx].checked_turn = -1;
            g_pass_10007[slot_idx].checked_morale = -1;
            g_p10007_done_tp = -1;
          }
        }
      }
      if (morale_mark_op(op)) EXVKR_LOG("JP_MORALE passive 10007 registered unit=%p skill=%d", unit, sid);
      return 1;
    }
    case MORALE_PASS_ALLY_AUTO: {
      size_t len = 0;
      const char *s = params ? exvkr_str_data(params, &len) : NULL;
      int partner = 0, sid = 0, i, dup = -1, free_idx = -1;
      if (!g_battle_mgr || !unit) return 1;
      if (s && morale_csv_int(s, len, 2, &sid) && sid > 0) {
        morale_csv_int(s, len, 0, &partner);
        for (i = 0; i < g_npass_10002; i++) {
          if (!g_pass_10002[i].unit) {
            if (free_idx < 0) free_idx = i;
            continue;
          }
          if (g_pass_10002[i].unit == unit && g_pass_10002[i].skill_id == sid) {
            dup = i;
            break;
          }
        }
        if (dup >= 0) {
          g_pass_10002[dup].partner_id = partner;
        } else {
          int slot_idx = (free_idx >= 0) ? free_idx : (g_npass_10002 < MORALE_MAX_UNIT_SLOTS ? g_npass_10002++ : -1);
          if (slot_idx >= 0) {
            g_pass_10002[slot_idx].unit = unit;
            g_pass_10002[slot_idx].partner_id = partner;
            g_pass_10002[slot_idx].skill_id = sid;
            g_pass_10002[slot_idx].fired = 0;
            g_pass_10002_pending++;
          }
        }
      }
      if (morale_mark_op(op)) EXVKR_LOG("JP_MORALE passive 10002 registered unit=%p partner=%d skill=%d", unit, partner, sid);
      return 1;
    }
    case MORALE_PASS_HP_BUFF: {
      size_t len = 0, blen = 0;
      const char *s = params ? exvkr_str_data(params, &len) : NULL;
      const char *bf = NULL;
      int val = 0, turns = 9999, hp = 50, i, dup = -1, free_idx = -1;
      if (!g_battle_mgr || !unit) return 1;
      if (s && morale_csv_field(s, len, 0, &bf, &blen) && blen > 0 && blen < 63) {
        char bcsv[64];
        int clamped_turns, clamped_hp;
        memcpy(bcsv, bf, blen);
        bcsv[blen] = '\0';
        morale_csv_int(s, len, 1, &val);
        morale_csv_int(s, len, 2, &turns);
        morale_csv_int(s, len, 3, &hp);
        clamped_turns = morale_clampi(turns, 1, 9999);
        clamped_hp = morale_clampi(hp, 0, 100);
        for (i = 0; i < g_npass_10006; i++) {
          if (!g_pass_10006[i].unit) {
            if (free_idx < 0) free_idx = i;
            continue;
          }
          if (g_pass_10006[i].unit == unit && strcmp(g_pass_10006[i].buffs_csv, bcsv) == 0) {
            dup = i;
            break;
          }
        }
        if (dup >= 0) {
          g_pass_10006[dup].value = val;
          g_pass_10006[dup].turns = clamped_turns;
          g_pass_10006[dup].hp_pct = clamped_hp;
        } else {
          int slot_idx = (free_idx >= 0) ? free_idx : (g_npass_10006 < MORALE_MAX_UNIT_SLOTS ? g_npass_10006++ : -1);
          if (slot_idx >= 0) {
            g_pass_10006[slot_idx].unit = unit;
            g_pass_10006[slot_idx].value = val;
            g_pass_10006[slot_idx].turns = clamped_turns;
            g_pass_10006[slot_idx].hp_pct = clamped_hp;
            g_pass_10006[slot_idx].fired = 0;
            memcpy(g_pass_10006[slot_idx].buffs_csv, bcsv, blen + 1);
            g_pass_10006_pending++;
          }
        }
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

int exvkr_h_morale_set_leader(exvkr_ctx *c) {
  if ((int)c->x[1] != 20001) return 0;
  return morale_delegate_leader(c, 0);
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
  int64_t eff_amt;
  if (!unit || amt <= 0) return 0;
  pct = morale_heal_red_get(unit);
  if (pct > 0) {
    c->x[1] = (uint64_t)morale_apply_heal_reduce(amt, pct);
  }
  eff_amt = (int64_t)c->x[1];
  /* DC118366-2: ally HP recovery charges morale (+150 per unit per turn, 1200 turn cap).
     Skipped only when this mission has a type-1 heal rule (op 16 in its cond list) and that
     rule already fired this turn: procCommand evaluates rules before returning 0, so the
     original op-16 incHp call sees the mask bit and never double-charges. */
  if (eff_amt > 0 && g_morale_active && (uintptr_t)unit > 0x10000u && morale_unit_is_player(unit) &&
      !g_in_elem_absorb && !g_morale_action_busy && g_mission) {
    int eligible = !(morale_mission_has_heal_type1_rule() && morale_mission_type1_rule_fired());
    int gain = morale_heal_charge_next(&g_heal_charge, unit, eligible);
    if (gain > 0) {
      int before = g_morale_pending;
      int diff;
      g_morale_pending = morale_clampi(g_morale_pending + gain, 0, g_morale_max);
      morale_stat_note_gain(gain);
      diff = g_morale_pending - before;
      if (diff != 0) morale_push_delta_toast(diff, unit);
      g_hud_pending = -1;
      EXVKR_LOG("JP_MORALE heal-charge unit=%p eff=%lld gain=%d pending=%d/%d", unit, (long long)eff_amt, gain,
                g_morale_pending, g_morale_max);
      if (g_scene && g_hud_mode != MORALE_HUD_NONE) morale_hud_draw(g_scene, 0);
    }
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

  // r7u65 M3-A stats: player->enemy damage this turn + attacker chain count,
  // taken BEFORE the absorb branch (absorbed damage was still dealt).
  if (g_morale_active && !morale_unit_is_player(target) && p_dd_get_dmg) {
    void *attacker = p_dd_get_act_unit ? p_dd_get_act_unit(dd) : NULL;
    if (!attacker || morale_unit_is_player(attacker)) {
      int64_t dmg = p_dd_get_dmg(dd);
      if (dmg > 0) g_cow_stat_turn_dmg += dmg;
      if (attacker && p_unit_get_chain) {
        int cc = p_unit_get_chain(attacker);
        if (cc > g_cow_stat_max_chain) g_cow_stat_max_chain = cc;
      }
    }
  }

  // Check op 1017 element absorb first.
  mask = morale_elem_abs_get(target);
  if (mask != 0 && p_dd_is_elem && p_dd_get_dmg) {
    for (elem = 1; elem <= 8; elem++) {
      if ((mask & (uint8_t)(1u << (elem - 1))) && p_dd_is_elem(dd, elem)) {
        int64_t dmg = p_dd_get_dmg(dd);
        if (dmg > 0) {
          if (p_dd_set_dmg) p_dd_set_dmg(dd, 0);
          if (p_unit_inc_hp) {
            g_in_elem_absorb = 1;
            p_unit_inc_hp(target, dmg);
            g_in_elem_absorb = 0;
          }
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
          g_cow_stat_weak_hits++; /* r7u65: after the absorb branch */
          morale_eval_in_battle_rules(4, 0, 1, attacker ? attacker : target);
          break;
        }
      }
    }
  }

  return 0;  // run original BattleUnit::decHp
}

// Type 8 gambit enemy HP Lock: attach at BattleUnit::decHp 0x13663b0 (mov x0, x19, just before
// setDamageEx(x21) at 0x13663b8 and the HP subtract at 0x13663c4..0x1366400). This is the single
// post-chain/pre-HP-subtract merge point for every decHp damage path: x19 = DamageData*, x21 = final
// damage (after chain multiplier and clampDamageEx), x27 = target BattleUnit*, x24 = decoded cur_hp
// (decoded at 0x1365a20, restored from [sp,#0x30] at 0x1366120, unmodified through 0x1366400).
// Clamping x21 here makes both the displayed setDamageEx value and the HP subtraction reflect the lock,
// and reusing x24 avoids the extra getHp virtual call (and its RNG consumption).
int exvkr_h_morale_hplock_final_dmg(exvkr_ctx *c) {
#ifdef __APPLE__
  void *target = (void *)(uintptr_t)c->x[20];
  int64_t final_dmg = (int64_t)c->x[22];
#else
  void *target = (void *)(uintptr_t)c->x[27];
  int64_t final_dmg = (int64_t)c->x[21];
#endif
  if (!target || (uintptr_t)target <= 0x10000 || morale_unit_is_player(target)) return 0;
  if (final_dmg <= 0) return 0;
  /* DC118366-4: ANOTHER Chance Time increases damage taken by the enemy boss. */
  if (g_morale_active && g_another.active && g_another.chance_time_active) {
    int permille = morale_another_dmg_permille(&g_another, 0);
    int64_t nd = morale_scale_permille_i64(final_dmg, permille);
    if (nd != final_dmg) {
      final_dmg = nd;
#ifdef __APPLE__
      c->x[22] = (uint64_t)final_dmg;
#else
      c->x[21] = (uint64_t)final_dmg;
#endif
    }
  }
  if (!g_gambit.active || g_gambit.hp_lock_cnt <= 0) return 0;
  if (!p_unit_total_max_hp) return 0;
  {
#ifdef __APPLE__
    int64_t cur_hp = (int64_t)c->x[27];
#else
    int64_t cur_hp = (int64_t)c->x[24];
#endif
    int64_t max_hp = p_unit_total_max_hp(target);
    if (cur_hp > 0 && max_hp > 0) {
      int64_t nd = morale_gambit_clamp_enemy_dmg(&g_gambit, target, cur_hp, max_hp, final_dmg);
      if (nd != final_dmg) {
        if (nd < 0) nd = 0;
#ifdef __APPLE__
        c->x[22] = (uint64_t)nd;
#else
        c->x[21] = (uint64_t)nd;
#endif
      }
    }
  }
  return 0;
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
  if (!g_morale_active || !morale_hud_visible()) return 0;
  morale_battle_resolve();
  morale_resolve_common();
  if (p_is_touch_obj_6f) {
    if (morale_node_hit(MORALE_LAYER, g_gl_nodes[GL_FRAME], touch)) return 1;
    if (morale_node_hit(MORALE_LAYER, g_fb_nodes[FB_PANEL], touch)) return 1;
    // On-device (r7u87 diag): CommonUtils::isTouchObject misses valid bar taps
    // (JP Touch px,py are top-origin design coords; can=1 hit=0), so fall through
    // to the rect test below instead of dropping the tap.
  }
  // Fallback bounding box if CommonUtils::isTouchObject symbol is unavailable or misses.
  {
    float px, py, oy;
    int wh = p_wh ? p_wh() : 1136;
    morale_touch_point(touch, &px, &py);
    oy = morale_bar_offset_y(wh);
    if (morale_rect_contains(16.0f, oy - 12.0f, 608.0f, 64.0f, px, py)) return 1;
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

  if (g_touch_owned && g_touch_owned != touch) {
    if (g_popup_open) {
      // Second finger while a touch is already tracked: consume and ignore without touching state.
      morale_stop_touch(event);
      c->x[0] = 1;
      return 1;
    }
    return 0;
  }
  if (g_popup_open) {
    float px, py;
    g_touch_owned = touch;
    g_touch_started_in_popup = 1;
    morale_touch_point(touch, &px, &py);
    g_touch_start_x = px;
    g_touch_start_y = py;
    g_touch_start_group = morale_popup_scroll_group_at(g_popup_tab, px, py);
    g_touch_start_scroll = morale_scroll_value(g_touch_start_group);
    g_touch_dragged = 0;
    morale_stop_touch(event);
    c->x[0] = 1;
    return 1;
  }
  if (morale_can_interact(scene) && morale_bar_hit(touch)) {
    g_touch_owned = touch;
    g_touch_started_in_popup = 0;
    morale_stop_touch(event);
    c->x[0] = 1;
    return 1;
  }
  g_touch_started_in_popup = 0;
  return 0;
}

int exvkr_h_morale_battle_touch_moved(exvkr_ctx *c) {
  void *scene = (void *)(uintptr_t)c->x[0];
  void *touch = (void *)(uintptr_t)c->x[1];
  void *event = (void *)(uintptr_t)c->x[2];

  if (!scene || scene != g_scene) return 0;
  if (g_popup_open || (g_touch_owned && g_touch_owned == touch)) {
    if (g_popup_open && g_touch_started_in_popup && g_touch_owned == touch) {
      float px, py, dy;
      morale_touch_point(touch, &px, &py);
      (void)px;
      dy = py - g_touch_start_y;
      if (dy < 0.0f) dy = -dy;
      if (dy >= 10.0f) g_touch_dragged = 1;
      if (g_touch_dragged && g_touch_start_group >= 0) {
        float ns = morale_popup_scroll_clamp(g_touch_start_scroll + (g_touch_start_y - py),
                                             morale_scroll_max_value(g_touch_start_group));
        morale_scroll_set(g_touch_start_group, ns);
        morale_popup_apply_scroll();
      }
    }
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
  int dragged;

  if (!scene || scene != g_scene || !touch || (uintptr_t)touch <= 0x10000) return 0;
  dragged = g_touch_dragged;
  {
    owned = (g_touch_owned == touch);
    // Capture where this touch STARTED before clearing it: a touch that began on the
    // morale bar while the popup was closed must open the popup on ended (below),
    // while a touch that began inside the popup and lost it mid-touch (turn change)
    // is consumed safely and must never reopen.
    int started_in_popup = owned ? g_touch_started_in_popup : g_popup_open;
    if (!owned) {
      if (!g_popup_open) return 0;
      morale_stop_touch(event);
      c->x[0] = 1;
      return 1;
    }
    if (owned) {
      g_touch_owned = NULL;
      g_touch_started_in_popup = 0;
    }
    morale_stop_touch(event);
    if (owned && started_in_popup && !g_popup_open) {
      c->x[0] = 1;
      return 1;
    }
  }

  if (!g_popup_open) {
    if (morale_can_interact(scene) && morale_bar_hit(touch)) {
      g_popup_tab = 0; // fresh open always starts on the alt-tab abilities view
      g_popup_help = 0;
      g_popup_scroll_enemy = 0.0f;
      g_popup_scroll_ally = 0.0f;
      g_popup_scroll_cond = 0.0f;
      g_touch_dragged = 0;
      g_touch_start_group = -1;
      morale_popup_open(scene);
      if (g_popup_open && p_play_ok_se) p_play_ok_se(scene, 1);
    }
    c->x[0] = 1;
    return 1;
  }

  if (dragged) {
    // Touch was a vertical scroll drag: consume without firing any tap action.
    g_touch_dragged = 0;
    g_touch_start_group = -1;
    c->x[0] = 1;
    return 1;
  }
  g_touch_dragged = 0;
  g_touch_start_group = -1;

  // Popup is open: determine tapped row, close button, or outside panel.
  {
    int hit_row = -1;
    int hit_close = 0;
    int hit_tab = -1;
    int hit_help = 0;
    int r;
    float px = 0.0f, py = 0.0f;
    int touch_in_view;

    morale_touch_point(touch, &px, &py);
    touch_in_view = (g_popup_tab == 0 && py >= MORALE_POPUP_TAB0_VIEW_TOP && py <= MORALE_POPUP_TAB0_VIEW_BOT);

    if (p_is_touch_obj_6f) {
      if (touch_in_view) {
        for (r = 0; r < g_popup_nrows && r < 8; r++) {
          if (morale_node_hit(MORALE_POPUP_LAYER, g_popup_row_nodes[r], touch)) {
            hit_row = r;
            break;
          }
        }
      }
      if (hit_row < 0) {
        for (r = 0; r < 2; r++) {
          if (morale_node_hit(MORALE_POPUP_LAYER, g_popup_tab_nodes[r], touch)) {
            hit_tab = r;
            break;
          }
        }
      }
      if (hit_row < 0 && hit_tab < 0 &&
          morale_node_hit(MORALE_POPUP_LAYER, g_popup_close_node, touch)) {
        hit_close = 1;
      }
    }
    if (hit_row < 0 && hit_tab < 0 && !hit_close) {
      // Layout hit test (top-origin touch coords): authoritative fallback when the
      // node hit-test misses (r7u87 on-device diag) and the only path when the
      // CommonUtils symbol is unavailable. Scrolled rows map py -> py + scroll and are
      // only hittable inside the visible viewport.
      int res;
      if (g_popup_tab == 0) {
        res = morale_popup_hit_test_scrolled(&g_popup_layout, px, py, g_popup_scroll_ally,
                                              MORALE_POPUP_TAB0_VIEW_TOP, MORALE_POPUP_TAB0_VIEW_BOT);
      } else {
        res = morale_popup_hit_test(&g_popup_layout, px, py);
        if (res >= 0) res = MORALE_HIT_PANEL_IDLE;
      }
      if (res >= 0) hit_row = res;
      else if (res == MORALE_HIT_TAB0) hit_tab = 0;
      else if (res == MORALE_HIT_TAB1) hit_tab = 1;
      else if (res == MORALE_HIT_HELP) hit_help = 1;
      else if (res == MORALE_HIT_CLOSE) hit_close = 1;
    }

    if (hit_tab >= 0 && hit_tab != g_popup_tab) {
      g_popup_tab = hit_tab;
      g_popup_help = 0;
      g_popup_scroll_enemy = 0.0f;
      g_popup_scroll_ally = 0.0f;
      g_popup_scroll_cond = 0.0f;
      morale_popup_open(scene); // immediate redraw on the new tab
      c->x[0] = 1;
      return 1;
    }
    if (hit_help) {
      g_popup_help = !g_popup_help;
      if (p_play_ok_se) p_play_ok_se(scene, 1);
      morale_popup_open(scene);
      c->x[0] = 1;
      return 1;
    }

    if (hit_row >= 0 && hit_row < g_popup_nrows) {
      int wcnt = 0;
      const morale_action_def *wills = morale_get_wills(&wcnt);
      int idx = g_popup_row_will_idx[hit_row];
      if (wills && idx >= 0 && idx < wcnt) {
        const morale_action_def *act = &wills[idx];
        int cd = (int)g_will_cd[idx];
        // Full revalidation immediately before executing (state may have changed since open):
        // active, player turn, not busy, morale threshold met, cooldown elapsed.
        morale_battle_resolve();
        if (g_popup_tab == 0 && g_morale_active && p_bmgr_now_turn && g_battle_mgr &&
            p_bmgr_now_turn(g_battle_mgr) == 1 && !g_morale_action_busy &&
            morale_skill_ready(g_morale, g_morale_max, 1, (int)act->threshold) && cd == 0) {
          void *pparty = morale_get_party(1);
          void *caster = NULL;
          int k;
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
            const char *sname = (wt && wt->name_ko) ? wt->name_ko : "아군의 의지";
            g_will_cd[idx] = act->cooldown;
            if (p_scene_sys_msg) {
              morale_str ms;
              morale_str_make(&ms, sname);
              p_scene_sys_msg(scene, ms.raw, 0, 60, 0); // original: setSystemMsg(name, 0, 60, 0)
              morale_str_free(&ms);
            } else {
              morale_show_banner(sname);
            }
            if (p_play_ok_se) p_play_ok_se(scene, 1);
            morale_popup_close(); // immediate close: no delayed timer (no UAF / double-tap re-entry)
            morale_hud_draw(scene, 1); // HUD icon remaining-turn numbers refresh at once
            EXVKR_LOG("JP_MORALE player will fired skill=%d idx=%d cd=%d player_m=%d/%d", act->skill_id, idx,
                      (int)act->cooldown, g_morale, g_morale_max);
          } else {
            morale_show_banner("발동할 수 없습니다.");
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
static void morale_post_total_stat(exvkr_ctx *c, void *unit, int is_buff, size_t base_vtable_off, int stat_idx) {
  int bonus_pct;
  int64_t total, base;
  void **vt;
  morale_i64_p_fn get_base;
  if (!g_morale_active || !unit || g_morale_stat_busy) return;
  if (!morale_unit_is_player(unit)) {
    if (g_another.active) {
      int permille = morale_another_stat_permille(&g_another, 0, stat_idx);
      total = (int64_t)c->x[0];
      if (permille != 1000 && total > 0) c->x[0] = (uint64_t)morale_scale_permille_i64(total, permille);
    }
    return;
  }
  if (!is_buff) return;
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

// Type 1 gambit (4001/4002) is applied at the tail of getTotalAtkWithEquipAtk / getTotalDef / getTotalIntl /
// getTotalMnd (after equipment + weapon totals), not inside the getTotalUnit* replacement hooks.
int exvkr_h_morale_total_atk(exvkr_ctx *c) {
  void *unit;
  int is_buff;
  if (!g_morale_active || g_morale_stat_busy) return 0;
  unit = (void *)(uintptr_t)c->x[0];
  is_buff = (int)(c->x[1] & 1u);
  exvkr_call_orig(c, morale_total_atk);
  morale_post_total_stat(c, unit, is_buff, 0x910, 0);
  return 1;
}

int exvkr_h_morale_total_def(exvkr_ctx *c) {
  void *unit;
  int is_buff;
  if (!g_morale_active || g_morale_stat_busy) return 0;
  unit = (void *)(uintptr_t)c->x[0];
  is_buff = (int)(c->x[1] & 1u);
  exvkr_call_orig(c, morale_total_def);
  morale_post_total_stat(c, unit, is_buff, 0x918, 1);
  return 1;
}

int exvkr_h_morale_total_intl(exvkr_ctx *c) {
  void *unit;
  int is_buff;
  if (!g_morale_active || g_morale_stat_busy) return 0;
  unit = (void *)(uintptr_t)c->x[0];
  is_buff = (int)(c->x[1] & 1u);
  exvkr_call_orig(c, morale_total_intl);
  morale_post_total_stat(c, unit, is_buff, 0x920, 2);
  return 1;
}

int exvkr_h_morale_total_mnd(exvkr_ctx *c) {
  void *unit;
  int is_buff;
  if (!g_morale_active || g_morale_stat_busy) return 0;
  unit = (void *)(uintptr_t)c->x[0];
  is_buff = (int)(c->x[1] & 1u);
  exvkr_call_orig(c, morale_total_mnd);
  morale_post_total_stat(c, unit, is_buff, 0x928, 3);
  return 1;
}

// Attach hooks at the `b checkStatusValue` tail of each total-stat getter: x0 = BattleUnit* this,
// x2 = final total (equip/weapon included), before status modification. stat idx: ATK=0 DEF=1 INTL=2 MND=3.
static void morale_gambit_apply_total_stat_reg(exvkr_ctx *c, int stat_idx) {
  void *unit;
  int pct;
  if (!c || !g_gambit.active) return;
  pct = g_gambit.party_stat_pct[stat_idx];
  if (pct == 0) return;
  unit = (void *)(uintptr_t)c->x[0];
  if (!unit || (uintptr_t)unit <= 0x10000 || !morale_unit_is_player(unit)) return;
  c->x[2] = (uint64_t)morale_gambit_apply_party_stat(&g_gambit, stat_idx, (int64_t)c->x[2]);
}

int exvkr_h_morale_gambit_atk(exvkr_ctx *c) {
  morale_gambit_apply_total_stat_reg(c, 0);
  return 0;
}

int exvkr_h_morale_gambit_def(exvkr_ctx *c) {
  morale_gambit_apply_total_stat_reg(c, 1);
  return 0;
}

int exvkr_h_morale_gambit_intl(exvkr_ctx *c) {
  morale_gambit_apply_total_stat_reg(c, 2);
  return 0;
}

int exvkr_h_morale_gambit_mnd(exvkr_ctx *c) {
  morale_gambit_apply_total_stat_reg(c, 3);
  return 0;
}

// Type 5 healing hooks: JP calcMagicRecover return path (attach 0x13ffbbc, d10 = random factor, x20 = caster
// still live before restore) and procCommand op 16's fixed-amount HP recover site (x21 amount, x20 caster).
int exvkr_h_morale_gambit_heal_calc(exvkr_ctx *c) {
  void *caster;
  if (!c || !g_gambit.active || g_gambit.party_heal_pct == 0) return 0;
  caster = (void *)(uintptr_t)c->x[20];
  if (!caster || (uintptr_t)caster <= 0x10000 || !morale_unit_is_player(caster)) return 0;
  c->q[10].d *= (double)morale_gambit_heal_scale(g_gambit.party_heal_pct);
  return 0;
}

static void morale_gambit_scale_heal_reg(exvkr_ctx *c, int reg, int64_t amount) {
  double m;
  if (!c || !g_gambit.active || g_gambit.party_heal_pct == 0 || amount <= 0) return;
  m = (double)morale_gambit_heal_scale(g_gambit.party_heal_pct);
  c->x[reg] = (uint64_t)(int64_t)(m * (double)amount);
}

int exvkr_h_morale_gambit_heal_proc1(exvkr_ctx *c) {
  void *caster;
  if (!c || !g_gambit.active || g_gambit.party_heal_pct == 0) return 0;
  caster = (void *)(uintptr_t)c->x[20];
  if (!caster || (uintptr_t)caster <= 0x10000 || !morale_unit_is_player(caster)) return 0;
  morale_gambit_scale_heal_reg(c, 21, (int64_t)c->x[21]);
  return 0;
}

// Type 2 gambit: BattleUnit::getTotalElementResist(int elem) (elem is 1-based 1..8; verified in
// BattleUnitPassive::getElemResistPer which subtracts 1 before indexing; returns int in w0).
int exvkr_h_morale_elem_resist(exvkr_ctx *c) {
  void *unit;
  int elem, val;
  if (!g_gambit.active || g_gambit.party_elem_add == 0) return 0;
  unit = (void *)(uintptr_t)c->x[0];
  elem = (int)c->x[1];
  exvkr_call_orig(c, morale_elem_resist);
  if (unit && elem >= 1 && elem <= 8 && morale_unit_is_player(unit)) {
    val = morale_gambit_apply_party_elem(&g_gambit, (int)c->x[0]);
    c->x[0] = (uint64_t)(uint32_t)val;
  }
  return 1;
}

// Type 3 gambit: BattleUnit::getTotalStatusResist(int status) (1-based 1..8; verified in
// BattleUnitPassive::getStatusResist which subtracts 1; returns int in w0 clamped [-100,100]).
int exvkr_h_morale_status_resist(exvkr_ctx *c) {
  void *unit;
  int idx, val;
  if (!g_gambit.active || g_gambit.party_status_add == 0) return 0;
  unit = (void *)(uintptr_t)c->x[0];
  idx = (int)c->x[1];
  exvkr_call_orig(c, morale_status_resist);
  if (unit && idx >= 1 && idx <= 8 && morale_unit_is_player(unit)) {
    val = morale_gambit_apply_party_status(&g_gambit, (int)c->x[0]);
    c->x[0] = (uint64_t)(uint32_t)val;
  }
  return 1;
}

// Type 4 gambit 4003 (GL ground truth):
//   * BattleChainDetailManager::update (GL 0x1b174f8): after getChainDamageLimitUpRate()+300, the TFA
//     display chain is clamped to getChainCapPercent(0)=400 (0x1b175dc..0x1b175ec).
//     JP 0x13f64e8 is `add w8, w0, #0x12c`; setting w0=cap-300 makes w8=400 so the display min clamps to 400.
//   * BattleUnit::decHp (GL 0x1bd0768): TFA cap is w21 = getChainDamageLimitUpRate()+capPercent (0x1bd0ee0)
//     instead of +300; JP 0x1365ff4 is `add w8, w0, #0x12c`, so adding 100 to w0 yields rate+400.
int exvkr_h_morale_chain_cap_display(exvkr_ctx *c) {
  if (!g_gambit.active || g_gambit.chain_cap_pct <= 0) return 0;
  c->x[0] = (uint64_t)morale_gambit_chain_display_rate(&g_gambit, 1, (int64_t)c->x[0]);
  return 0;
}

int exvkr_h_morale_chain_cap_dec_hp(exvkr_ctx *c) {
#ifdef __APPLE__
  void *defender = (void *)(uintptr_t)c->x[20];
#else
  void *defender = (c->sp > 0x10000u) ? *(void **)(uintptr_t)(c->sp + 0x40) : NULL;
#endif
  int bonus = morale_gambit_chain_damage_bonus(&g_gambit);
  if (bonus > 0 && (uintptr_t)defender > 0x10000u && !morale_unit_is_player(defender))
    c->x[0] = (uint64_t)((int64_t)c->x[0] + bonus);
  return 0;
}
