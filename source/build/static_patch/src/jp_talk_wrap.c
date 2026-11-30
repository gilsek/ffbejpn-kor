// Hooks moved from build/frida/jp_talk_wrap.js (sites/jp_talk_wrap.json).
//
// (1) TagString::parse measures a line by summing per-character advances into s12 and breaking when s12 exceeds the
//     width (s0). At 0x1542e20 (`fadd s12, s12, s13`) the handler rewrites the character advance (24/26 scale,
//     punctuation 0), fits one-line names, and forces a word wrap by pushing s12 over the width. The cave applies
//     the modified s13/s12 to ctx before the displaced fadd runs, so the original instruction still adds as before.
// (2) A depth counter of script-text entry points decides the font of StringLabel::init / CustomLabelTTF::create.
// (3) The dynamic "<frame>프레임 간격" repeat-button label list gets its label spacing/size and an outline.
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "exvkr.h"
#include "exvkr_sites.h"

// ---- (1) TagString::parse advance --------------------------------------------------------------
#define TW_OFF_PARSE        0x15429b8
#define TW_SCALE            (24.0 / 26.0)
#define TW_NAME_WIDTH       315.0
#define TW_PUNCT_MAX        42
#define TW_MAX_ENTRIES      65535u

// PUNCT of the Frida script: .,!?…‥~～・、。，．！？：；:;'"“”‘’「」『』()（）[]［］-－—–
typedef struct { unsigned char n; char b[4]; } tw_punct;
static const tw_punct TW_PUNCT[] = {
  {1, "\x2e"}, {1, "\x2c"}, {1, "\x21"}, {1, "\x3f"}, {3, "\xe2\x80\xa6"}, {3, "\xe2\x80\xa5"},
  {1, "\x7e"}, {3, "\xef\xbd\x9e"}, {3, "\xe3\x83\xbb"}, {3, "\xe3\x80\x81"}, {3, "\xe3\x80\x82"},
  {3, "\xef\xbc\x8c"}, {3, "\xef\xbc\x8e"}, {3, "\xef\xbc\x81"}, {3, "\xef\xbc\x9f"}, {3, "\xef\xbc\x9a"},
  {3, "\xef\xbc\x9b"}, {1, "\x3a"}, {1, "\x3b"}, {1, "\x27"}, {1, "\x22"}, {3, "\xe2\x80\x9c"},
  {3, "\xe2\x80\x9d"}, {3, "\xe2\x80\x98"}, {3, "\xe2\x80\x99"}, {3, "\xe3\x80\x8c"}, {3, "\xe3\x80\x8d"},
  {3, "\xe3\x80\x8e"}, {3, "\xe3\x80\x8f"}, {1, "\x28"}, {1, "\x29"}, {3, "\xef\xbc\x88"},
  {3, "\xef\xbc\x89"}, {1, "\x5b"}, {1, "\x5d"}, {3, "\xef\xbc\xbb"}, {3, "\xef\xbc\xbd"}, {1, "\x2d"},
  {3, "\xef\xbc\x8d"}, {3, "\xe2\x80\x94"}, {3, "\xe2\x80\x93"},
};

static int tw_is_punct(const char *s, size_t n) {
  unsigned i;
  for (i = 0; i < sizeof TW_PUNCT / sizeof TW_PUNCT[0] && i < TW_PUNCT_MAX; i++)
    if (TW_PUNCT[i].n == n && memcmp(TW_PUNCT[i].b, s, n) == 0) return 1;
  return 0;
}

static double tw_advance(const char *s, size_t n, double full, double half) {
  if (tw_is_punct(s, n)) return 0.0;
  return (n == 1 ? half : full) * TW_SCALE;
}

static int tw_eq(const char *s, size_t n, char ch) { return n == 1 && s[0] == ch; }
static int tw_break(const char *s, size_t n) { return tw_eq(s, n, ' ') || tw_eq(s, n, '<') || tw_eq(s, n, '\n'); }

static const char *tw_entry(const void *begin, uint32_t idx, size_t *len) {
  return exvkr_str_data((const char *)begin + (size_t)idx * 24, len);
}

// TagString::parse keeps the character vector end pointer on the stack (sp+0xa0 on Android, sp+0x58 on iOS).
#ifdef __APPLE__
static void *tw_vec_end(exvkr_ctx *c) { return *(void *const *)((const char *)(uintptr_t)c->sp + 0x58); }
#else
static void *tw_vec_end(exvkr_ctx *c) { return *(void *const *)((const char *)(uintptr_t)c->sp + 0xa0); }
#endif

static int tw_layout = 0;  // 0 = not checked, 1 = installed, -1 = layout differs
static unsigned tw_wrapped, tw_fitted;
static uintptr_t tw_fit_begin;  // 0 = none
static double tw_fit_scale = 1.0;

static int tw_resolve(void) {
  if (tw_layout) return tw_layout > 0;
  tw_layout = -1;
  void *parse = exvkr_sym("_ZN9TagString5parseEv");
#ifdef __APPLE__
  if (!parse) {
#else
  if (!parse || parse != EXVKR_PTR(TW_OFF_PARSE)) {
#endif
    EXVKR_LOG("TEXTWRAP layout differs, not installed (parse %p)", parse);
    return 0;
  }
  tw_layout = 1;
  EXVKR_LOG("TEXTWRAP hook installed scale=%.4f", TW_SCALE);
  return 1;
}

int exvkr_h_talk_wrap_advance(exvkr_ctx *c) {
  if (!tw_resolve()) return 0;
#ifdef __APPLE__
  float *const p_adv = &c->q[12].s;
  float *const p_line = &c->q[11].s;
  void *begin = (void *)(uintptr_t)c->x[26];
  uint32_t i = (uint32_t)c->x[23];
  double width = c->x[19] ? (double)*(const float *)((const char *)(uintptr_t)c->x[19] + 0x68) : 0.0;
#else
  float *const p_adv = &c->q[13].s;
  float *const p_line = &c->q[12].s;
  void *begin = (void *)(uintptr_t)c->x[8];
  uint32_t i = (uint32_t)c->x[24];
  double width = c->q[0].s;
#endif
  double adv = *p_adv;
  if (!(adv > 0.0)) return 0;
  if (!begin || i > TW_MAX_ENTRIES) return 0;
  size_t n = 0;
  const char *t = tw_entry(begin, i, &n);
  if (!t) return 0;
  double full = c->q[8].s, half = c->q[9].s;
  double a = tw_advance(t, n, full, half);
  *p_adv = (float)a;

  // character-vector end / count for the name-fit and word-wrap scans
  void *end = tw_vec_end(c);
  uint32_t count = 0;
  int have_vec = 0;
  if (end && (uintptr_t)end >= (uintptr_t)begin) {
    uintptr_t bytes = (uintptr_t)end - (uintptr_t)begin;
    if (bytes <= (uintptr_t)TW_MAX_ENTRIES * 24u) {
      count = (uint32_t)(bytes / 24);
      have_vec = 1;
    }
  }

  // summon field unit name / detail-confirm subheader: keep one line, squeeze the advance instead of wrapping
  if (i == 0) {
    double d = width - TW_NAME_WIDTH;
    tw_fit_begin = 0;
    if (d < 0.0) d = -d;
    if ((d < 0.5) || exvkr_in_gacha_subheader) {
      if (have_vec) {
        int nl = 0;
        double tot = 0.0;
        uint32_t j;
        for (j = 0; j < count; j++) {
          size_t nj = 0;
          const char *tj = tw_entry(begin, j, &nj);
          if (!tj) { nl = 1; break; }  // unreadable entry: do not risk the rest
          if (tw_eq(tj, nj, '<') || tw_eq(tj, nj, '\n')) { nl = 1; break; }
          tot += tw_advance(tj, nj, full, half);
        }
        if (!nl && tot > width) {
          tw_fit_begin = (uintptr_t)begin;
          tw_fit_scale = (width / tot) * 0.995;
          if (tw_fitted++ < 5) EXVKR_LOG("TEXTWRAP name fit width %.1f text %.1f", width, tot);
        }
      }
    }
  }
  if (tw_fit_begin && (uintptr_t)begin == tw_fit_begin) {
    *p_adv = (float)(a * tw_fit_scale);
    return 0;
  }

  // word wrap: at the first character of a word (previous character is a space) measure the whole word; if it
  // does not fit, push line_w over the width so the engine inserts <br> before this character.
  double line_w = *p_line;
  if (i == 0 || tw_eq(t, n, ' ')) return 0;
  if (!(line_w > 0.0) || !(width > 0.0)) return 0;
  size_t pn = 0;
  const char *pt = tw_entry(begin, i - 1, &pn);
  if (!pt || !tw_eq(pt, pn, ' ')) return 0;
  if (!have_vec) return 0;
  double w = a;
  uint32_t j;
  for (j = i + 1; j < count && line_w + w <= width; j++) {
    size_t nj = 0;
    const char *tj = tw_entry(begin, j, &nj);
    if (!tj) break;
    if (tw_break(tj, nj)) break;
    w += tw_advance(tj, nj, full, half);
  }
  if (line_w + w > width && w <= width) {
    *p_line = (float)(width + 0.01);
    if (tw_wrapped++ < 2)
      EXVKR_LOG("TEXTWRAP word wrap at \"%.*s\" line %.1f word %.1f width %.1f", (int)(n > 16 ? 16 : n), t, line_w, w, width);
  }
  return 0;
}

// ---- (2) script font route ---------------------------------------------------------------------
#ifdef __APPLE__
#define TW_OFF_UI_FONT     0x10a1f45  // "TT_RodinCattleya-B.ttf"
#define TW_OFF_SCRIPT_FONT 0x10abb4c  // "FOT-SkipStd-E.otf"
#else
#define TW_OFF_UI_FONT     0x25704b7  // "font/TT_RodinCattleya-B.ttf" (NotoSansKR UI)
#define TW_OFF_SCRIPT_FONT 0x257f7db  // "font/FOT-SkipStd-E.otf" (Binggrae script/talk)
#define TW_OFF_SL_INIT     0x15ba654
#define TW_OFF_CL_CREATE   0x15bb018
#endif

#define TW_SL_INIT_SYM   "_ZN11StringLabel4initEiPKcffffRKN7cocos2d7Color3BEiS1_i"
#define TW_CL_CREATE_SYM "_ZN14CustomLabelTTF6createEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEPKcfRKN7cocos2d4RectEi"

static volatile int tw_script_depth;
static int tw_font_state;  // 0 = not checked, 1 = installed, -1 = differs
static void *tw_ui_font, *tw_script_font;

typedef struct {
  const char *jp;
  const char *ko;
  size_t jp_len;
  size_t ko_len;
} tw_ro_entry;

#define TW_RO_ENTRY(jp, ko) { jp, ko, sizeof(jp) - 1, sizeof(ko) - 1 }

// Hardcoded .rodata Japanese UI strings in libgame.so (unit conversion, gear/enhance dialogs, ranking/debug labels).
static const tw_ro_entry TW_RO_MAP[] = {
  TW_RO_ENTRY("ユニット固有", "유닛 고유"),
  TW_RO_ENTRY("フレンドIDが正しくありません", "친구 ID가 올바르지 않습니다"),
  TW_RO_ENTRY("欠片変換報酬", "조각 변환 보상"),
  TW_RO_ENTRY("輝源変換報酬", "휘원 변환 보상"),
  TW_RO_ENTRY("ユニットを素材に変換します。", "유닛을 소재로 변환합니다."),
  TW_RO_ENTRY("変換した場合、<color=255:255:0>ユニットに戻すことはできません。</color>", "변환한 경우, <color=255:255:0>유닛으로 되돌릴 수 없습니다.</color>"),
  TW_RO_ENTRY("変換した場合、", "변환한 경우, "),
  TW_RO_ENTRY("ユニットに戻すことはできません。", "유닛으로 되돌릴 수 없습니다."),
  TW_RO_ENTRY("本当に変換しますか？", "정말 변환하시겠습니까?"),
  TW_RO_ENTRY("欠片一括変換確認", "조각 일괄 변환 확인"),
  TW_RO_ENTRY("輝源一括変換確認", "휘원 일괄 변환 확인"),
  TW_RO_ENTRY("（変換前のユニットが獲得したトラスト値、スーパートラスト値は継承されません）", "(변환 전 유닛이 획득한 트러스트, 슈퍼 트러스트 수치는 계승되지 않습니다)"),
  TW_RO_ENTRY("（変換前のユニットがトラストマスターを獲得していない場合、トラストマスターを継承した", "(변환 전 유닛이 트러스트 마스터를 획득하지 않은 경우, 트러스트 마스터를 계승한"),
  TW_RO_ENTRY("<color=255:255:0>トラストモーグリ（すっぴん）</color>を獲得できます。）", "<color=255:255:0>트러스트 모그리(노말)</color>를 획득할 수 있습니다.)"),
  TW_RO_ENTRY("トラストモーグリ（すっぴん）", "트러스트 모그리(노말)"),
  TW_RO_ENTRY("を獲得できます。）", "를 획득할 수 있습니다.)"),
  TW_RO_ENTRY("ユニット選択数", "유닛 선택 수"),
  TW_RO_ENTRY("<color=255:255:0>マスターカード装備済みユニット</color>が選択されています。", "<color=255:255:0>마스터 카드 장착 유닛</color>이 선택되어 있습니다."),
  TW_RO_ENTRY("マスターカード装備済みユニット", "마스터 카드 장착 유닛"),
  TW_RO_ENTRY("が選択されています。", "이 선택되어 있습니다."),
  TW_RO_ENTRY("変換した場合、<color=255:255:0>マスターカードは失われます。</color>", "변환한 경우, <color=255:255:0>마스터 카드는 소멸됩니다.</color>"),
  TW_RO_ENTRY("マスターカードは失われます。", "마스터 카드는 소멸됩니다."),
  TW_RO_ENTRY("よろしいですか？", "진행하시겠습니까?"),
  TW_RO_ENTRY("※装備画面＞ビジョンカードからマスターカードを解除できます。", "※장비 화면 > 비전 카드에서 마스터 카드를 해제할 수 있습니다."),
  TW_RO_ENTRY("<color=255:255:0>EXLVUP済みのユニット</color>が選択されています。", "<color=255:255:0>EX Lv UP 완료 유닛</color>이 선택되어 있습니다."),
  TW_RO_ENTRY("EXLVUP済みのユニット", "EX Lv UP 완료 유닛"),
  TW_RO_ENTRY("変換した場合、<color=255:255:0>EXLVUPに使用したユニットは返却されません。", "변환한 경우, <color=255:255:0>EX Lv UP에 사용한 유닛은 반환되지 않습니다."),
  TW_RO_ENTRY("EXLVUPに使用したユニットは返却されません。", "EX Lv UP에 사용한 유닛은 반환되지 않습니다."),
  TW_RO_ENTRY("※EXLVUP用ユニットは専用の解除ユニットを合成することで返却されます。", "※EX Lv UP용 유닛은 전용 해제 유닛을 합성하면 반환됩니다."),
  TW_RO_ENTRY("ユニットを変換しました", "유닛을 변환했습니다"),
  TW_RO_ENTRY("所持ギル：", "소지 길:"),
  TW_RO_ENTRY("所持素材：", "소지 소재:"),
  TW_RO_ENTRY("未強化状態", "미강화 상태"),
  TW_RO_ENTRY("ボーナス情報", "보너스 정보"),
  TW_RO_ENTRY("レシピ所持", "레시피 보유"),
  TW_RO_ENTRY("現在のトロフィー総数<br>目標のトロフィー数", "현재 트러피 총수<br>목표 트러피 수"),
  TW_RO_ENTRY("現在のトロフィー総数", "현재 트러피 총수"),
  TW_RO_ENTRY("目標のトロフィー数", "목표 트러피 수"),
  TW_RO_ENTRY("お気に入り解除しました", "즐겨찾기를 해제했습니다"),
  TW_RO_ENTRY("お気に入り登録しました", "즐겨찾기에 등록했습니다"),
  TW_RO_ENTRY("リミットバースト", "리미트 버스트"),
  TW_RO_ENTRY("召喚に設定", "소환으로 설정"),
  TW_RO_ENTRY("召喚から解除", "소환에서 해제"),
  TW_RO_ENTRY("入力(100で等倍)", "입력(100=1배)"),
  TW_RO_ENTRY("上振固定", "최대치 고정"),
  TW_RO_ENTRY("武器の振り幅", "무기 배율 범위"),
  TW_RO_ENTRY("ダメージ振り幅", "피해 배율 범위"),
  TW_RO_ENTRY("装備中のユニットがいます。装備を解除して強化しますか？", "장착 중인 유닛이 있습니다. 장비를 해제하고 강화하시겠습니까?"),
  TW_RO_ENTRY("進行状況", "진행 상황"),
  TW_RO_ENTRY("挑戦回数 ", "도전 횟수 "),
  TW_RO_ENTRY("ランキングバトル", "랭킹 배틀"),
  TW_RO_ENTRY("ランキング", "랭킹"),
  TW_RO_ENTRY("同名ユニットは編成できません", "동명 유닛은 편성할 수 없습니다"),
  TW_RO_ENTRY("<br>…など", "<br>…등"),
  TW_RO_ENTRY("…など", "…등"),
};

static const char *tw_translate_len(const char *s, size_t len, size_t *out_len) {
  unsigned i;
  unsigned char c0;
  if (!s || len < 6) return NULL;
  c0 = (unsigned char)s[0];
  if (c0 < 0x80 && c0 != '<' && c0 != '(' && c0 != 'E') return NULL;
  for (i = 0; i < sizeof TW_RO_MAP / sizeof TW_RO_MAP[0]; i++) {
    if (TW_RO_MAP[i].jp_len == len && memcmp(s, TW_RO_MAP[i].jp, len) == 0) {
      if (out_len) *out_len = TW_RO_MAP[i].ko_len;
      return TW_RO_MAP[i].ko;
    }
  }
  return NULL;
}

static const char *tw_translate_cstr(const char *s) {
  unsigned char c0;
  if (!s) return NULL;
  c0 = (unsigned char)s[0];
  if (c0 < 0x80 && c0 != '<' && c0 != '(' && c0 != 'E') return NULL;
  return tw_translate_len(s, strlen(s), NULL);
}

int exvkr_h_talk_set_tag_str(exvkr_ctx *c) {
  size_t out_len = 0;
#ifdef __APPLE__
  size_t in_len = 0;
  const char *in_s = exvkr_str_data((const void *)(uintptr_t)c->x[1], &in_len);
  const char *tr = tw_translate_len(in_s, in_len, &out_len);
  if (tr) {
    static _Alignas(8) unsigned char s_ko[24];
    exvkr_str_assign(s_ko, tr);
    c->x[1] = (uint64_t)(uintptr_t)s_ko;
  }
#else
  const char *tr = tw_translate_len((const char *)(uintptr_t)c->x[1], (size_t)c->x[2], &out_len);
  if (tr) {
    c->x[1] = (uint64_t)(uintptr_t)tr;
    c->x[2] = (uint64_t)out_len;
  }
#endif
  return 0;
}

static int tw_font_resolve(void) {
  if (tw_font_state) return tw_font_state > 0;
  tw_font_state = -1;
  const char *ui = (const char *)EXVKR_PTR(TW_OFF_UI_FONT);
  const char *sf = (const char *)EXVKR_PTR(TW_OFF_SCRIPT_FONT);
  void *init = exvkr_sym(TW_SL_INIT_SYM);
  void *create = exvkr_sym(TW_CL_CREATE_SYM);
#ifdef __APPLE__
  if (strcmp(ui, "TT_RodinCattleya-B.ttf") != 0 || strcmp(sf, "FOT-SkipStd-E.otf") != 0 ||
      !init || !create) {
#else
  if (strcmp(ui, "font/TT_RodinCattleya-B.ttf") != 0 || strcmp(sf, "font/FOT-SkipStd-E.otf") != 0 ||
      init != EXVKR_PTR(TW_OFF_SL_INIT) || create != EXVKR_PTR(TW_OFF_CL_CREATE)) {
#endif
    EXVKR_LOG("TEXTWRAP FONTROUTE layout differs, not installed");
    return 0;
  }
  tw_ui_font = (void *)ui;
  tw_script_font = (void *)sf;
  tw_font_state = 1;
  EXVKR_LOG("TEXTWRAP FONTROUTE installed (UI=NotoSansKR, Script=Binggrae)");
  return 1;
}

int exvkr_h_talk_font_sl_init(exvkr_ctx *c) {
  const char *tr;
  if (!tw_font_resolve()) return 0;
  c->x[4] = (uint64_t)(uintptr_t)(tw_script_depth > 0 ? tw_script_font : tw_ui_font);
  tr = tw_translate_cstr((const char *)(uintptr_t)c->x[1]);
  if (tr) c->x[1] = (uint64_t)(uintptr_t)tr;
  return 0;
}

int exvkr_h_talk_font_cl_create(exvkr_ctx *c) {
  if (!tw_font_resolve()) return 0;
  c->x[2] = (uint64_t)(uintptr_t)(tw_script_depth > 0 ? tw_script_font : tw_ui_font);
  return 0;
}

// The 11 script-text entry points: Frida's onEnter/onLeave depth counter, as a wrap (call original, return 1).
#define TW_DEPTH_HANDLER(name)                 \
  int exvkr_h_##name(exvkr_ctx *c) {           \
    tw_script_depth++;                         \
    exvkr_call_orig(c, name);                  \
    if (tw_script_depth > 0) tw_script_depth--; \
    return 1;                                  \
  }

TW_DEPTH_HANDLER(talk_script_depth_1)
TW_DEPTH_HANDLER(talk_script_depth_2)
TW_DEPTH_HANDLER(talk_script_depth_3)
TW_DEPTH_HANDLER(talk_script_depth_4)
int exvkr_auto_wait_proc(exvkr_ctx *c);
int exvkr_h_talk_script_depth_5(exvkr_ctx *c) {
  tw_script_depth++;
  if (!exvkr_auto_wait_proc(c)) {
    exvkr_call_orig(c, talk_script_depth_5);
  }
  if (tw_script_depth > 0) tw_script_depth--;
  return 1;
}
TW_DEPTH_HANDLER(talk_script_depth_6)
TW_DEPTH_HANDLER(talk_script_depth_7)
TW_DEPTH_HANDLER(talk_script_depth_8)
TW_DEPTH_HANDLER(talk_script_depth_9)
TW_DEPTH_HANDLER(talk_script_depth_10)
TW_DEPTH_HANDLER(talk_script_depth_11)

// ---- (3) repeat-button label list --------------------------------------------------------------
#ifdef __APPLE__
#define TW_OFF_CALLER_REPEAT_A  0x069faac
#define TW_OFF_CALLER_REPEAT_B  0x0016f28
#else
#define TW_OFF_CALLER_REPEAT_A  0x1bace4c  // return address of the "<frame>프레임 간격" createSLL call
#define TW_OFF_CALLER_REPEAT_B  0x16c38e8  // return address of the other createSLL call
#define TW_OFF_CREATE_SLL       0x1548aa8
#define TW_OFF_ADD_OBJ_SLL      0x14c47c0
#define TW_OFF_ENABLE_OUTLINE   0x21143d8
#endif
#define TW_LIST_FLAG            EXVKR_NODE_OFF(0x324)     // StringLabelList byte cleared for the styled label
#define TW_REPEAT_MAX           64

#define TW_CREATE_SLL_SYM     "_ZN11LayoutUtils21createStringLabelListEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEffffPKcRKN7cocos2d7Color3BEiiibibi"
#define TW_ADD_OBJ_SLL_SYM    "_ZN15StringLabelList9addObjectEP11StringLabel"
#define TW_ENABLE_OUTLINE_SYM "_ZN7cocos2d5Label13enableOutlineERKNS_7Color4BEi"

typedef void (*tw_outline_fn)(void *, void *, int);

static tw_outline_fn tw_outline;
static uint8_t tw_outline_color[4] = {8, 18, 36, 255};
static uintptr_t tw_repeat_lists[TW_REPEAT_MAX];
static int tw_repeat_n, tw_repeat_next, tw_repeat_depth, tw_repeat_logged;

static int tw_list_has(uintptr_t p) {
  int i;
  for (i = 0; i < tw_repeat_n; i++)
    if (tw_repeat_lists[i] == p) return 1;
  return 0;
}
static void tw_list_add(uintptr_t p) {
  if (tw_list_has(p)) return;
  // ring: once full, the oldest (long dead) repeat list is replaced instead of new ones being dropped
  tw_repeat_lists[tw_repeat_next] = p;
  tw_repeat_next = (tw_repeat_next + 1) % TW_REPEAT_MAX;
  if (tw_repeat_n < TW_REPEAT_MAX) tw_repeat_n++;
}

static int tw_repeat_resolve(void) {
  static int state;
  if (state) return state > 0;
  state = -1;
  void *create = exvkr_sym(TW_CREATE_SLL_SYM);
  void *add = exvkr_sym(TW_ADD_OBJ_SLL_SYM);
  void *outline = exvkr_sym(TW_ENABLE_OUTLINE_SYM);
#ifdef __APPLE__
  if (!create || !add || !outline) {
#else
  if (!create || create != EXVKR_PTR(TW_OFF_CREATE_SLL) ||
      !add || add != EXVKR_PTR(TW_OFF_ADD_OBJ_SLL) ||
      !outline || outline != EXVKR_PTR(TW_OFF_ENABLE_OUTLINE)) {
#endif
    EXVKR_LOG("TEXTWRAP REPEATBTN layout differs, not installed");
    return 0;
  }
  tw_outline = (tw_outline_fn)outline;
  state = 1;
  EXVKR_LOG("TEXTWRAP REPEATBTN hook installed");
  return 1;
}

// createSLL onEnter: only the two repeat-button callers change the list (x5 = 22, s1 += 1.5) and raise the depth.
// (createSLL has 10 register-heavy arguments plus two stack arguments, so a call_orig wrap would lose them; the
// onLeave half lives in the return-site handlers instead. Frida's else-branch "delete a non-repeat return value
// from the set" is not reproduced - there is no hook point for the return of the other ~800 call sites. Harm is
// limited to a stale pointer being styled again if the heap reuses a dead repeat list's address.)
int exvkr_h_talk_repeat_create(exvkr_ctx *c) {
  if (!tw_repeat_resolve()) return 0;
  uint32_t caller = (uint32_t)(c->x[30] - exvkr_base());
  if (caller != TW_OFF_CALLER_REPEAT_A && caller != TW_OFF_CALLER_REPEAT_B) return 0;
  tw_repeat_depth++;
  c->x[5] = 22;
  c->q[1].s = c->q[1].s + 1.5f;
  return 0;
}

// Return sites: createSLL returned its list in x0; finish Frida's onLeave (depth--, remember the list).
static int tw_repeat_return(exvkr_ctx *c) {
  if (!tw_repeat_resolve()) return 0;
  if (tw_repeat_depth > 0) tw_repeat_depth--;
  uintptr_t list = (uintptr_t)c->x[0];
  if (list) {
    tw_list_add(list);
    if (!tw_repeat_logged) {
      tw_repeat_logged = 1;
      EXVKR_LOG("TEXTWRAP REPEATBTN styled list=%p", (void *)list);
    }
  }
  return 0;
}

int exvkr_h_talk_repeat_ret_a(exvkr_ctx *c) { return tw_repeat_return(c); }
int exvkr_h_talk_repeat_ret_b(exvkr_ctx *c) { return tw_repeat_return(c); }

int exvkr_h_talk_repeat_add(exvkr_ctx *c) {
  if (!tw_repeat_resolve()) return 0;
  void *list = (void *)(uintptr_t)c->x[0];
  if (!list || !c->x[1]) return 0;
  if (tw_repeat_depth > 0 || tw_list_has((uintptr_t)list)) {
    *((uint8_t *)list + TW_LIST_FLAG) = 0;
    tw_outline((void *)(uintptr_t)c->x[1], tw_outline_color, 2);
  }
  return 0;
}

// ---- (4) ItemFrameBase name label fontSize reduction (keep 1 line, shrink fontSize when > 180px) ----
#define TW_ITEM_NAME_MAX_W 180.0f

int exvkr_h_talk_item_name_pre(exvkr_ctx *c) {
  static int logged;
  c->q[2].s = 1000.0f;
  const void *str_obj = (const void *)(uintptr_t)c->x[1];
  if ((uintptr_t)str_obj < 0x10000u) return 0;
  size_t len = 0;
  const char *s = exvkr_str_data(str_obj, &len);
  if (!s || !len) return 0;
  float ems = 0.0f;
  for (size_t i = 0; i < len; i++) {
    unsigned char ch = (unsigned char)s[i];
    if (ch >= 0xC0u) {
      ems += 1.0f;
    } else if (ch >= 0x80u) {
      continue;
    } else if (ch == ' ') {
      ems += 0.35f;
    } else {
      ems += 0.55f;
    }
  }
  float est_w = ems * 14.2f;
  if (est_w > TW_ITEM_NAME_MAX_W) {
    int fs = (int)(18.0f * (TW_ITEM_NAME_MAX_W / est_w));
    if (fs < 12) fs = 12;
    if (fs > 17) fs = 17;
    c->x[5] = (uint64_t)fs;
    if (logged < 8) {
      logged++;
      EXVKR_LOG("ITEM_NAME_FS ems=%.1f est=%.1f fs=%d", ems, est_w, fs);
    }
  }
  return 0;
}
