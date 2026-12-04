"""JP weekly login bonus (F_LOGIN_BONUS_MST) + JP cumulative ladder (F_LOGIN_BONUS_TOTAL_REWARD_MST)
+ 3-slot rotating Special Event login bonus (F_LOGIN_BONUS_SP_REWARD_MST).

Install: `import jp_login_bonus; jp_login_bonus.install(server)` at the END of jp_compat.install(server).
Nothing here edits the engine: names are rebound on the already-imported modules (the jp_compat pattern,
jp_compat.py:140-144 / 371-372), and capture_server.reply_pipeline is wrapped once (jp_compat.py:441-446).

POPUP CHAIN & SEPARATION (Option 3 + 3-Slot SP Campaigns per Connection)
------------------------------------------------------------------------
Each slot draws from its length bucket in validated JP `F_LOGIN_BONUS_SP_REWARD_MST` campaigns:
* Slot 0: 3..9 days (80 campaigns), Slot 1: 10 days (180 campaigns), Slot 2: 11..31 days (109 campaigns).

On EVERY connection (`new_session == True`):
* All 3 active Special Login Bonus slots (`A`, `B`, `C`) advance +1 step and credit their day reward.
  When any slot finished `N/N` on the previous connection, this connection rotates ONLY that slot to a new
  randomly selected campaign from its bucket, keeping the other active slots on their own counts.
* If it is the first connection of the device-local calendar day (`week_due == True`), the weekly 7-day
  calendar also advances +1 day and `68Vn2FrK = str(week_day)`.
* On a 2nd+ connection of the SAME local day (`week_due == False`), the weekly calendar does not advance and
  `68Vn2FrK = "0"`. The static patch on `LoginBonusUtil::getNextLoginBonusSceneId` skips
  `WeeklyLoginBonusScene` (`0x4652`) and returns cleanly to `HomeScene` (`100`) after the SP/Total scenes.
"""
import copy
import datetime
import json
import os
import random
import time

# --- reply tokens (libgame 11.0.0; see notes.md SS2) -----------------------------------------------------------
HOME_REQUEST = 'Daud71Hn'          # RoutineHomeUpdateRequest
HOME_GROUP = 'QB47tpMF'            # RoutineHomeUpdateRespose
HOME_FLAG = 'ecK58yUC'             # -> UserState::loginBonusFlg (+0x164)
LOGIN_REQUEST = 'vw9RP3i4'         # LoginBonusRequest
OPE_GROUP = 'yL2jdmM3'             # OpeLoginBonusUpdateResponse
OPE_SERIAL = '68Vn2FrK'            # +0x24 serialLoginCnt
OPE_CROSSED = 'cksL9bW8'           # +0x28 loginBonusDayInfo (empty -> weekly scene, else total scene);
                                   # the client uses the LAST value as the reward ROW ID (M1nFiTG2)
OPE_PROCESS_DAY = 'fHSZ74Qm'       # +0x40 process day (YYYYMMDD; 0 = "use device clock" = the gate rejects it)
TOTAL_GROUP = 'Bbc6pF9Q'           # UserLoginBonusTotalInfoResponse (the ladder's axis)
TOTAL_DAYS = '1ACjIe9S'            # total login days
TOTAL_SWITCH = 'juA0Z4m7'          # received-tier bit string (4 bits per hex digit, MSB first)
SP_GROUP = 'n5W9Et2I'              # UserLoginBonusSpInfoResponse (active slot popups on day's 1st login)
SP_MST_GROUP = 'x14KARPJ'          # SpecialLoginBonusMstResponse (campaign start/end windows for scene)

# --- connection detection (the login chain, and only it -- see the docstring's CONNECTIONS section) -----------
LOGIN_FLOW_IDS = ('X07iYtp5', '2eK5Vkr8', '4rjw5pnv')   # GetUserInfo / GetUserInfo2 / GetUserInfo3
INITIALIZE_ID = '75fYdNxq'         # InitializeRequest: the same title -> login chain, twice per launch

# --- master tables ------------------------------------------------------------------------------------------
BONUS_TABLE = 'F_LOGIN_BONUS_MST.ndjson'
BONUS_ID, BONUS_START, BONUS_END, BONUS_REWARD = 'a3ZcU6gv', 'IFQ70DYS', 'c46Ayz8I', 'dX6cor8j'
FIRST_NEW_ID = 508               # build/add_login_bonus_rows.py appends 508..
TIER_TABLE = 'F_LOGIN_BONUS_TOTAL_REWARD_MST.ndjson'
TIER_ID, TIER_DAYS, TIER_REWARD, TIER_BIT = 'M1nFiTG2', '7oUX6QZK', 'dX6cor8j', 'QLfe23bu'
SP_TABLE = 'F_LOGIN_BONUS_SP_REWARD_MST.ndjson'
SP_ID, SP_DAY, SP_REWARD = 'deDr9L46', 'FXAYo1p5', 'dX6cor8j'
SP_SLOT_COUNT = 3
SP_MIN_DAYS = 3
SP_SLOT_DAY_RANGES = ((3, 9), (10, 10), (11, 31))  # short (80), medium 10d (180), long (109)
MONTHLY_PASS_SP_SLOT = 3
MONTHLY_PASS_SP_IDS = (2001, 2002)
MONTHLY_PASS_SP_BANNER = 'login_top_banner_monthly.png'

# 240 event login bonus banners (600x96) shipped in the JP client's `banner2.cpk` (bound as the "banner" CPK
# group by `SpecialLoginBonusBaseScene::loadFiles`). When `SpecialLoginBonusMstResponse` (`x14KARPJ`) sets
# `4yT7FUqj` (`SpecialLoginBonusMst::bannerInfo`, +0x30) to a non-empty filename, `SpecialLoginBonusBaseScene`
# loads that texture on demand via `cricocos2d::LibraryContext::getTexture` instead of falling back to the
# single generic ribbon `special_login_bonus_title` (`lgb_title_sp.png`).
SP_BANNER_FILES = (
    'login_top_banner_20210112_FFBE.png', 'login_top_banner_20210115.png', 'login_top_banner_20210121_FF15.png',
    'login_top_banner_20210129_FF9.png', 'login_top_banner_20210129_sp202102.png', 'login_top_banner_2021014_sp_FFBE.png',
    'login_top_banner_2021014_sp_FFBE_02.png', 'login_top_banner_20210205_valentine.png', 'login_top_banner_20210210_FFBE.png',
    'login_top_banner_20210215_sp.png', 'login_top_banner_20210219_seiken3.png', 'login_top_banner_20210225_sp202102.png',
    'login_top_banner_20210305.png', 'login_top_banner_2021030_sp_FFBE13.png', 'login_top_banner_20210315.png',
    'login_top_banner_20210324.png', 'login_top_banner_20210324_pre.png', 'login_top_banner_20210331_FF7.png',
    'login_top_banner_20210331_sp.png', 'login_top_banner_20210409_FF7.png', 'login_top_banner_20210419_FFBE.png',
    'login_top_banner_20210430.png', 'login_top_banner_20210430gw_FFBE.png', 'login_top_banner_20210510_4thseason.png',
    'login_top_banner_20210531.png', 'login_top_banner_20210610_DQMSL.png', 'login_top_banner_20210621_LOM.png',
    'login_top_banner_20210630_FFX.png', 'login_top_banner_20210630_comeback.png', 'login_top_banner_20210706_FFX_2.png',
    'login_top_banner_20210712_FFX.png', 'login_top_banner_20210721_FFBE.png', 'login_top_banner_20210730.png',
    'login_top_banner_20210810_FF5.png', 'login_top_banner_20210820_xeno.png', 'login_top_banner_20210831_FF4.png',
    'login_top_banner_20210906_sinoalice.png', 'login_top_banner_20210921.png', 'login_top_banner_20210921_FFBE6th.png',
    'login_top_banner_20210930.png', 'login_top_banner_20211029.png', 'login_top_banner_20211110.png',
    'login_top_banner_20211130_AR.png', 'login_top_banner_20211130_FF.png', 'login_top_banner_20211210.png',
    'login_top_banner_20211228_FFfoam.png', 'login_top_banner_20211228_Newyear.png', 'login_top_banner_20211228_Newyearevent.png',
    'login_top_banner_20211228_Yearend.png', 'login_top_banner_20220120_dai.png', 'login_top_banner_20220131_dai.png',
    'login_top_banner_20220210.png', 'login_top_banner_20220218.png', 'login_top_banner_20220228.png',
    'login_top_banner_20220310.png', 'login_top_banner_20220318.png', 'login_top_banner_20220331.png',
    'login_top_banner_20220411.png', 'login_top_banner_20220428_FF10-2.png', 'login_top_banner_20220428_GW.png',
    'login_top_banner_20220511_FF9.png', 'login_top_banner_20220531_FF4.png', 'login_top_banner_20220610_ChronoCross.png',
    'login_top_banner_20220610_sanka.png', 'login_top_banner_20220621_FF3.png', 'login_top_banner_20220630_FF6.png',
    'login_top_banner_20220711_xeno.png', 'login_top_banner_20220720_FFBE.png', 'login_top_banner_20220729_FF7.png',
    'login_top_banner_20220729_comeback.png', 'login_top_banner_20220810_FF7.png', 'login_top_banner_20220822_FFBE.png',
    'login_top_banner_20220831_FF5.png', 'login_top_banner_20220909_FF5.png', 'login_top_banner_20220921_FFBE.png',
    'login_top_banner_20220921_FFBE7th.png', 'login_top_banner_20220921_comeback.png', 'login_top_banner_20220930_7th.png',
    'login_top_banner_20220930_FFBE.png', 'login_top_banner_20221011_FFBE.png', 'login_top_banner_20221021_FFBE.png',
    'login_top_banner_20221031_FFBE.png', 'login_top_banner_20221110_FF11.png', 'login_top_banner_20221120_ROTO.png',
    'login_top_banner_20221120_comeback.png', 'login_top_banner_20221130_CCFF7R.png', 'login_top_banner_20221130_FF35th.png',
    'login_top_banner_20221209_CCFF7R.png', 'login_top_banner_20221220_LoM.png', 'login_top_banner_20221228_FF8.png',
    'login_top_banner_20221228_yearend.png', 'login_top_banner_20230101_Newyear.png', 'login_top_banner_20230111_FF8.png',
    'login_top_banner_20230120_FFBE.png', 'login_top_banner_20230131_DL.png', 'login_top_banner_20230131_FF0.png',
    'login_top_banner_20230131_comeback.png', 'login_top_banner_20230210_FF0.png', 'login_top_banner_20230217_FFBE.png',
    'login_top_banner_20230228_FF9.png', 'login_top_banner_20230310_FF9.png', 'login_top_banner_20230320_WOTV.png',
    'login_top_banner_20230329_EX.png', 'login_top_banner_20230329_FFBE.png', 'login_top_banner_20230329_comeback.png',
    'login_top_banner_20230410_FFBE.png', 'login_top_banner_20230421.png', 'login_top_banner_20230428.png',
    'login_top_banner_20230511_FF.png', 'login_top_banner_20230519_beginner.png', 'login_top_banner_20230519_comeback.png',
    'login_top_banner_20230519_dai.png', 'login_top_banner_20230531_dai.png', 'login_top_banner_20230612_FF.png',
    'login_top_banner_20230620_FF.png', 'login_top_banner_20230630_DX.png', 'login_top_banner_20230630_FFT.png',
    'login_top_banner_20230710_FFT.png', 'login_top_banner_20230720_seiken.png', 'login_top_banner_20230731_DX.png',
    'login_top_banner_20230731_FF15.png', 'login_top_banner_20230731_comeback.png', 'login_top_banner_20230810_FF15.png',
    'login_top_banner_20230821_FFBE.png', 'login_top_banner_20230831_FA.png', 'login_top_banner_20230831_SP.png',
    'login_top_banner_20230831_comeback.png', 'login_top_banner_20230911_FA.png', 'login_top_banner_20230919_FFBE.png',
    'login_top_banner_20230919_SPcomeback.png', 'login_top_banner_20230919_SPcomeback_2.png', 'login_top_banner_20230919_SPcomeback_3.png',
    'login_top_banner_20230919_SPcomeback_4.png', 'login_top_banner_20230919_comeback.png', 'login_top_banner_20230930.png',
    'login_top_banner_20230930_DX.png', 'login_top_banner_20231010.png', 'login_top_banner_20231020.png',
    'login_top_banner_20231031_PE.png', 'login_top_banner_20231110_WOTV.png', 'login_top_banner_20231120_xeno.png',
    'login_top_banner_20231130_xeno.png', 'login_top_banner_20231211_FF10.png', 'login_top_banner_20231220_FF10.png',
    'login_top_banner_20231228_3000.png', 'login_top_banner_20231228_EX.png', 'login_top_banner_20231228_comeback.png',
    'login_top_banner_20231228_yearend.png', 'login_top_banner_20240111_saga.png', 'login_top_banner_20240119_saga.png',
    'login_top_banner_20240131_FF12.png', 'login_top_banner_20240209_FF12.png', 'login_top_banner_20240219_ROTO.png',
    'login_top_banner_20240228_ROTO.png', 'login_top_banner_20240310_FF2.png', 'login_top_banner_20240318_DX.png',
    'login_top_banner_20240318_FF7RB.png', 'login_top_banner_20240318_comeback.png', 'login_top_banner_20240329_FF7RB.png',
    'login_top_banner_20240411_FF16.png', 'login_top_banner_20240419_FF16.png', 'login_top_banner_20240430.png',
    'login_top_banner_20240510.png', 'login_top_banner_20240520_FF3.png', 'login_top_banner_20240531_FF6.png',
    'login_top_banner_20240610_FF6.png', 'login_top_banner_20240620_SO2.png', 'login_top_banner_20240630.png',
    'login_top_banner_20240630_DX.png', 'login_top_banner_20240710.png', 'login_top_banner_20240719_WOTV.png',
    'login_top_banner_20240731.png', 'login_top_banner_20240809.png', 'login_top_banner_20240819.png',
    'login_top_banner_20240819_SPcomeback.png', 'login_top_banner_20240819_SPcomeback_2.png', 'login_top_banner_20240819_SPcomeback_3.png',
    'login_top_banner_20240819_SPcomeback_4.png', 'login_top_banner_20240819_comeback.png', 'login_top_banner_20240831.png',
    'login_top_banner_20240831_9th.png', 'login_top_banner_20240911.png', 'login_top_banner_20240920.png',
    'login_top_banner_20240930.png', 'login_top_banner_20240930_9th.png', 'login_top_banner_20241002_HUB.png',
    'login_top_banner_20241011.png', 'login_top_banner_20241022.png', 'login_top_banner_20241031.png',
    'login_top_banner_20241111.png', 'login_top_banner_20241120_VoM.png', 'login_top_banner_20241130_FF8.png',
    'login_top_banner_20241209_FF8.png', 'login_top_banner_20241220.png', 'login_top_banner_20241227_FF7R.png',
    'login_top_banner_20241227_comeback.png', 'login_top_banner_20241227_papuwa.png', 'login_top_banner_20241227_yearend.png',
    'login_top_banner_20250101_EX.png', 'login_top_banner_20250101_ticket.png', 'login_top_banner_20250110_FF7R.png',
    'login_top_banner_20250120_guruguru.png', 'login_top_banner_20250131_FF4.png', 'login_top_banner_20250210_FF4.png',
    'login_top_banner_20250220_xeno.png', 'login_top_banner_20250228_FF9.png', 'login_top_banner_20250310_FF9.png',
    'login_top_banner_20250319_WOTV.png', 'login_top_banner_20250319_comeback.png', 'login_top_banner_20250331.png',
    'login_top_banner_20250331_DX.png', 'login_top_banner_20250411.png', 'login_top_banner_20250421.png',
    'login_top_banner_20250430.png', 'login_top_banner_20250515_FF5.png', 'login_top_banner_20250530.png',
    'login_top_banner_20250616.png', 'login_top_banner_20250630.png', 'login_top_banner_20250715.png',
    'login_top_banner_20250731.png', 'login_top_banner_20250815.png', 'login_top_banner_20250901_finale.png',
    'login_top_banner_20250916_finale.png', 'login_top_banner_20250930_finale.png', 'login_top_banner_20250930_finale_ex.png',
    'login_top_banner_20251015_finale.png', 'login_top_banner_20251016_countdown.png', 'login_top_banner_20251022_10th.png',
    'login_top_banner_dx20220331.png', 'login_top_banner_sp05.png', 'login_top_banner_sp06.png',
    'login_top_banner_sp20210630.png', 'login_top_banner_sp20210831.png', 'login_top_banner_sp20210930.png',
    'login_top_banner_sp20211029.png', 'login_top_banner_sp20211130.png', 'login_top_banner_sp20211228.png',
    'login_top_banner_sp20220131.png', 'login_top_banner_sp20220228.png', 'login_top_banner_sp20220331.png',
)
# Table -> (id token) for the ids a reward row can name. A row whose id is absent is NOT paid (the client
# would draw an empty icon, and for kind 10 a roster row the unit tables cannot resolve).
ID_TABLES = {10: ('F_UNIT_MST.ndjson', '3HriTp6B'),
             20: ('F_ITEM_MST.ndjson', 'tL6G9egd'),
             21: ('F_EQUIP_ITEM_MST.ndjson', 'J1YX9kmM'),
             22: ('F_MATERIA_MST.ndjson', 'H5jBL0Vf'),
             23: ('F_IMPORTANT_ITEM_MST.ndjson', '2dfixko3'),
             27: ('F_VISION_CARD_MST.ndjson', '5giCMUd2')}
CURRENCY_KINDS = (30, 50, 51)
SUPPORTED_REWARD_KINDS = frozenset(set(ID_TABLES) | set(CURRENCY_KINDS))
WEEK_DAYS = 7

# The weekly calendar the user decided on: `day@kind:id:count` per entry (the JP row format, verified against
# rows 1..507: "1@50:1:100,2@23:100:3,..."). 50 = lapis, id 1, count = lapis. Lapis-heavy by decision.
WEEKLY_REWARDS = '1@50:1:500,2@50:1:500,3@50:1:1000,4@50:1:500,5@50:1:500,6@50:1:1000,7@50:1:3000'
# F_LOGIN_BONUS_MST rows appended by build/add_login_bonus_rows.py, id 508.., 20260413..2035-12-31 (508 rows,
# seven-day windows that do not overlap; the last one is one day). The dialogue column VC9F3eJn is copied from
# row 507. This module does not read them (the client does); the guard below only checks that SOME window covers
# today, and the engine-side copy must be the one carrying them.
STATE_KEY = 'jp_login_bonus'

# Fallback copy of the JP 79-tier ladder (days|switch bit|reward), used only when the engine's own
# F_LOGIN_BONUS_TOTAL_REWARD_MST.ndjson is missing or is still the Global 29-tier table. Frozen from
# build/out/jp_offline/engine/static/mst_decoded/F_LOGIN_BONUS_TOTAL_REWARD_MST.ndjson (79 rows).
_FALLBACK_TIERS = (
    '2|1|30:10000', '3|2|51:2000', '5|3|23:50:1', '7|4|10:900020301:10:100:1', '14|5|50:1:500',
    '30|6|10:904000104:1:100:1:0:100000001', '60|7|10:900000301:1:100:1', '100|8|50:1:500',
    '150|9|10:900001301:1:100:1', '200|10|50:1:500', '250|11|10:900002301:1:100:1',
    '300|12|10:904000105:1:100:1:0:100000002', '350|13|10:900003301:1:100:1', '400|14|50:1:500',
    '450|15|10:900004301:1:100:1', '500|16|50:1:500', '550|17|10:900005301:1:100:1', '600|18|50:1:500',
    '650|19|10:905000104:1:100:1', '700|20|50:1:500', '750|21|10:900000301:1:100:1', '800|22|50:1:500',
    '850|23|10:900001301:1:100:1', '900|24|50:1:500', '950|25|10:900002301:1:100:1', '1000|26|50:1:500',
    '1050|27|10:900003301:1:100:1', '1100|28|50:1:500', '1150|29|10:900004301:1:100:1', '1200|30|50:1:500',
    '1250|31|10:900005301:1:100:1', '1300|32|50:1:500', '1350|33|10:905000104:1:100:1', '1400|34|50:1:500',
    '1450|35|10:900000301:1:100:1', '1500|36|50:1:500', '1550|37|10:900002301:1:100:1', '1600|38|50:1:500',
    '1650|39|10:900003301:1:100:1', '1700|40|50:1:500', '1750|41|10:900004301:1:100:1', '1800|42|50:1:500',
    '1850|43|10:900005301:1:100:1', '1900|44|50:1:500', '1950|45|10:905000104:1:100:1', '2000|46|50:1:500',
    '2050|47|10:900000301:1:100:1', '2100|48|20:106213510:10:100', '2150|49|50:1:500',
    '2200|50|20:106211340:10:100', '2250|51|20:106213510:10:100', '2300|52|50:1:500',
    '2350|53|23:260:10', '2400|54|20:106211340:10:100', '2450|55|20:106213510:10:100',
    '2500|56|50:1:5000', '2550|57|50:1:500', '2600|58|50:1:1000', '2650|59|50:1:500',
    '2700|60|50:1:1000', '2750|61|50:1:500', '2800|62|50:1:1000', '2850|63|50:1:500',
    '2900|64|50:1:1000', '2950|65|50:1:500', '3000|66|50:1:5000', '3050|67|50:1:500',
    '3100|68|50:1:1000', '3150|69|50:1:500', '3200|70|50:1:1000', '3250|71|50:1:500',
    '3300|72|50:1:1000', '3350|73|50:1:500', '3400|74|50:1:1000', '3450|75|50:1:500',
    '3500|76|50:1:5000', '3550|77|50:1:500', '3600|78|50:1:1000', '3650|79|50:1:500',
)

# MST_DIR can be overridden (the local test points it at a directory whose F_LOGIN_BONUS_MST has the new rows);
# otherwise the engine's own data path is used at call time (local_game.py sets FFBE_DATA before the import).
MST_DIR = None

_INSTALLED = False
_ROWS_CACHE = {}
_ID_CACHE = {}
_SP_CACHE = {}
_META_CACHE = {}
_MEDAL_CACHE = {}
_TIERS_CACHE = None
_WEEKLY_CACHE = None
_BLOCKED_LOGGED = ''
_SERVER = None

# Standard usable gacha tickets & active exchange-shop ticket currencies preserved verbatim when credited.
_PRESERVED_STANDARD_TICKETS = frozenset({
    (23, 50), (23, 70), (23, 80),
    (23, 160), (23, 170), (23, 180),
    (23, 210), (23, 220), (23, 230), (23, 240), (23, 250),
    (23, 10001), (23, 10002), (23, 10003), (23, 10004), (23, 10005), (23, 10006), (23, 10007),
    (20, 106213510),  # 欠片セレクト交換チケット (507-unit Fragment Select Exchange in jp_compat.py)
    (20, 106211340),  # スーパートラストモーグリ交換チケット (Moogle Minister / medal exchange)
    (20, 106212070),  # 復刻FFBE装備交換チケット
    (20, 106212080),  # ファミチケ
    (20, 106212110),  # アニバーサリー祭交換チケット 虹
    (20, 106212120),  # アニバーサリー祭交換チケット 金
    (20, 106212130),  # アニバーサリー祭交換チケット 銀
    (20, 106212140),  # アニバーサリー祭交換チケット 白
    (20, 106303100),  # おしばいのチケット
})
# Fallback in case jp_gacha is unavailable; kept in sync with jp_gacha.PRESERVED_TICKET_ITEMS.
_FALLBACK_COLLAB_TICKET_ITEMS = frozenset({
    (20, 106224700), (20, 106223500), (20, 106232020), (20, 106232010), (23, 10117),
    (20, 106212250), (20, 106223100), (20, 106212210), (20, 106216600), (20, 106216800),
    (23, 10010), (23, 10165), (23, 10016), (23, 10125), (23, 10014),
    (23, 10009), (20, 106231620), (20, 106212660), (23, 10012),
})
_NON_TICKET_USE5_ITEMS = frozenset({
    106210200, 293000100, 293000200,
    110001800,  # スーパートラストモーグリ交換チケットの金地図
    400000000, 400000010, 400000020, 400000030, 400000040,  # ミニ〜タワー ギルガメ（売却用）
})
_UNUSABLE_IMP_TICKETS = frozenset({260, 10013, 10015, 10017, 10175})
# Armed at process start: HOME is unreachable without the login screen, so the first `Daud71Hn` of a fresh
# process is a connection. Consumed by that arrival; re-armed only by the login chain (see _note_login_flow).
_SESSION_ARMED = True


def _note_login_flow(reply_id):
    """Remember that the client is in its login chain; the next `Daud71Hn` is that connection's HOME arrival."""
    global _SESSION_ARMED
    if reply_id in LOGIN_FLOW_IDS or reply_id == INITIALIZE_ID:
        _SESSION_ARMED = True


def _consume_session():
    """True exactly once per login chain: the first HOME arrival after it."""
    global _SESSION_ARMED
    if not _SESSION_ARMED:
        return False
    _SESSION_ARMED = False
    return True


# --- device-local date ---------------------------------------------------------------------------------------
def _now():
    """Seam for the test: the module asks here for 'now' and the test moves the clock."""
    return time.time()


def _utc_offset(epoch=None):
    """Seconds east of UTC for the device. Python under Chaquopy may not see Android's zone (no TZ variable),
    so ask java.util.TimeZone first (same helper as jp_compat.py:36-43)."""
    epoch = _now() if epoch is None else epoch
    try:
        from java.util import TimeZone
        return int(TimeZone.getDefault().getOffset(int(epoch * 1000)) // 1000)
    except Exception:  # noqa: BLE001 - not on Android / no java bridge: fall back to Python's own zone
        try:
            return int(time.localtime(epoch).tm_gmtoff or 0)
        except Exception:  # noqa: BLE001
            return 0


def _local(epoch=None):
    epoch = _now() if epoch is None else epoch
    return time.gmtime(epoch + _utc_offset(epoch))


def _dates(epoch=None):
    """(YYYY-MM-DD, YYYYMMDD) for the device-local day."""
    t = _local(epoch)
    return time.strftime('%Y-%m-%d', t), time.strftime('%Y%m%d', t)


# --- logging (engine stdout does not reach logcat) -----------------------------------------------------------
def _log(server, message):
    print('JP login bonus: ' + message, flush=True)
    try:
        path = os.path.join(os.path.dirname(os.path.dirname(server.st.STATE_FILE)), 'jp_login_bonus.log')
        with open(path, 'a', encoding='utf-8') as fh:
            fh.write(time.strftime('%H:%M:%S ') + message + chr(10))
    except Exception:  # noqa: BLE001 - tracing must never break a reply
        pass


# --- master access ------------------------------------------------------------------------------------------
def _mst_dir():
    if MST_DIR:
        return MST_DIR
    import data_paths
    return data_paths.MST_DIR


def _mst_rows(name):
    if not MST_DIR:
        try:
            import player_state as ps
            tbl = getattr(ps, '_TABLES', None)
            if isinstance(tbl, dict):
                for (fname, ktok), val in tbl.items():
                    if fname == name and isinstance(val, dict):
                        if ktok is None and '__rows__' in val:
                            return val['__rows__']
                        if ktok is not None:
                            return list(val.values())
        except Exception:  # noqa: BLE001
            pass
    path = os.path.join(_mst_dir(), name)
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return []
    cache_key = (path, mtime)
    if cache_key in _ROWS_CACHE:
        return _ROWS_CACHE[cache_key]
    rows = []
    try:
        with open(path, encoding='utf-8') as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except ValueError:
                    continue
                if isinstance(row, dict):
                    rows.append(row)
    except OSError:
        rows = []
    _ROWS_CACHE[cache_key] = rows
    while len(_ROWS_CACHE) > 16:              # keep prewarmed ID_TABLES + bonus tables resident
        _ROWS_CACHE.pop(next(iter(_ROWS_CACHE)))
    return rows


def _window_row(ymd):
    """The appended F_LOGIN_BONUS_MST row whose [start, end] contains `ymd`, or None.

    Only a row this project added counts (id >= FIRST_NEW_ID, or the chosen reward string): the deployed
    Global 1-row table has an evergreen window too, and it must not be mistaken for the JP calendar. The
    client reads its own copy of the table, so this is the deploy interlock -- no row here means the popup
    stays closed rather than sending the client into WeeklyLoginBonusScene with a null row.
    """
    for row in _mst_rows(BONUS_TABLE):
        start, end = str(row.get(BONUS_START) or ''), str(row.get(BONUS_END) or '')
        if not (len(start) == 8 and len(end) == 8 and start.isdigit() and end.isdigit()
                and start <= ymd <= end):
            continue
        ident = str(row.get(BONUS_ID) or '')
        if (ident.isdigit() and int(ident) >= FIRST_NEW_ID) or str(row.get(BONUS_REWARD) or '') == WEEKLY_REWARDS:
            return row
    return None


def _id_set(table, token):
    key = (_mst_dir(), table, token)
    if key not in _ID_CACHE:
        try:
            _ID_CACHE[key] = {str(row.get(token) or '') for row in _mst_rows(table)}
        except Exception:  # noqa: BLE001
            _ID_CACHE[key] = None
    return _ID_CACHE[key]


def _known_reward(kind, iid):
    """Whether the JP masters can resolve this reward id. Unknown tables/kinds are left to _grant_items."""
    if kind in CURRENCY_KINDS:
        return True
    spec = ID_TABLES.get(kind)
    if not spec:
        return True
    ids = _id_set(*spec)
    if not ids:
        return True              # table not deployed: do not block the reward on our own missing data
    return str(iid) in ids


def _ymd_add_days(ymd_str, delta_days):
    """Add `delta_days` calendar days to a YYYYMMDD string/int and return int YYYYMMDD."""
    s = str(ymd_str)
    d = datetime.date(int(s[:4]), int(s[4:6]), int(s[6:8])) + datetime.timedelta(days=int(delta_days))
    return int(d.strftime('%Y%m%d'))


def _sp_pool():
    """Return validated JP Special Login Bonus campaigns grouped overall and by day length.

    Only campaigns with contiguous days `1..N` (`N >= SP_MIN_DAYS`) whose every reward entry parses into
    supported kinds (`ID_TABLES | CURRENCY_KINDS`) with valid master IDs are kept.
    Returns `{'campaigns': {cid: [reward_str_day1, ...]}, 'by_days': {days: [cid, ...]}}`.
    """
    folder = _mst_dir()
    path = os.path.join(folder, SP_TABLE)
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {'campaigns': {}, 'by_days': {}}
    cache_key = (path, mtime)
    if cache_key in _SP_CACHE:
        return _SP_CACHE[cache_key]

    by_cid = {}
    for row in _mst_rows(SP_TABLE):
        cid_s, day_s = str(row.get(SP_ID) or ''), str(row.get(SP_DAY) or '')
        if not (cid_s.isdigit() and day_s.isdigit()):
            continue
        by_cid.setdefault(int(cid_s), {})[int(day_s)] = str(row.get(SP_REWARD) or '').strip()

    campaigns = {}
    by_days = {}
    for cid in sorted(by_cid):
        day_map = by_cid[cid]
        total = len(day_map)
        if total < SP_MIN_DAYS or sorted(day_map) != list(range(1, total + 1)):
            continue
        seq = []
        valid = True
        for d in range(1, total + 1):
            rstr = day_map[d]
            parsed = _parse_rewards(rstr)
            if not parsed:
                valid = False
                break
            for item in parsed:
                kind = int(item.get('kind', 0) or 0)
                if kind not in SUPPORTED_REWARD_KINDS or not _known_reward(kind, item.get('id', 0)):
                    valid = False
                    break
            if not valid:
                break
            seq.append(rstr)
        if valid:
            campaigns[cid] = seq
            by_days.setdefault(total, []).append(cid)

    pool = {'campaigns': campaigns, 'by_days': by_days}
    _SP_CACHE.clear()
    _SP_CACHE[cache_key] = pool
    return pool


def sp_campaigns_by_days():
    """Public inspection helper: {day_count: [valid_campaign_id, ...]} from F_LOGIN_BONUS_SP_REWARD_MST."""
    return {days: list(cids) for days, cids in sorted(_sp_pool()['by_days'].items())}


def _tiers():
    """The JP 79-tier ladder as the dicts PlayerState.pay_catchup_ladder wants (days/bit/index/label)."""
    global _TIERS_CACHE
    if _TIERS_CACHE is not None:
        return _TIERS_CACHE
    tiers = []
    for row in _mst_rows(TIER_TABLE):
        try:
            days, bit = int(row.get(TIER_DAYS) or 0), int(row.get(TIER_BIT) or 0)
        except (TypeError, ValueError):
            continue
        reward = str(row.get(TIER_REWARD) or '')
        if days <= 0 or bit <= 0 or not reward:
            continue
        tiers.append({'index': str(row.get(TIER_ID) or ''), 'days': days, 'bit': bit,
                      'reward': reward, 'label': reward})
    if len(tiers) < 50:              # Global 29 tiers, or the table is absent -> the frozen JP copy
        tiers = [{'index': str(i + 1), 'days': int(entry.split('|')[0]),
                  'bit': int(entry.split('|')[1]), 'reward': entry.split('|')[2],
                  'label': entry.split('|')[2]} for i, entry in enumerate(_FALLBACK_TIERS)]
        print('JP login bonus: %s has %d tier(s), using the frozen JP 79-tier copy'
              % (TIER_TABLE, len(_mst_rows(TIER_TABLE))), flush=True)
    _TIERS_CACHE = tiers
    return tiers


def _weekly():
    """{day: [reward row, ...]} for WEEKLY_REWARDS."""
    global _WEEKLY_CACHE
    if _WEEKLY_CACHE is None:
        out = {}
        for part in WEEKLY_REWARDS.split(','):
            day, sep, rest = part.strip().partition('@')
            if not sep or not day.isdigit():
                continue
            rows = _parse_rewards(rest)
            if rows:
                out[int(day)] = rows
        _WEEKLY_CACHE = out
    return _WEEKLY_CACHE


# --- reward strings -----------------------------------------------------------------------------------------
def _switch_bits(indices):
    """`juA0Z4m7`: a bit container with 4 switch bits per hex digit, MSB first inside a digit.

    Same encoding as `ffbe_battle._set_switch_bit` (exvius convention) and the client's
    `UserLoginBonusTotalInfo::isValid` (0x1d542d4 -> 0x152b018 decodes digit `index//4`, bit `3-(index%4)`).
    `[]` -> `''` (the client then reports every row invalid, i.e. "no condition").
    """
    digits = []
    for index in sorted({int(i) for i in indices if int(i) >= 0}):
        digit, bit = divmod(index, 4)
        while len(digits) <= digit:
            digits.append(0)
        digits[digit] |= 8 >> bit
    return ''.join('%x' % digit for digit in digits)


def _parse_rewards(text):
    """`kind:id:count[:...]` rows (comma separated) -> reward dicts, keeping unit level/metadata.

    The native tuple grammar is exvius_rewards.parse (it rejects an unknown shape rather than guessing); the
    two-field currency shorthand `30:10000` / `51:2000` is the shipped form for gil and friend points and is
    read with the same convention the engine uses (_parse_reward, ffbe_player.py:1161-1180): the amount is in
    `id` as well as in `count`.
    """
    out = []
    for part in str(text or '').split(','):
        part = part.strip()
        if not part:
            continue
        fields = part.split(':')
        if len(fields) == 2 and all(f.isdigit() for f in fields):
            kind, iid = int(fields[0]), int(fields[1])
            count = iid if kind in (0, 30, 50, 51) else 0
            if count > 0:
                out.append({'kind': kind, 'id': iid, 'count': count})
            continue
        try:
            import exvius_rewards
            out.extend(exvius_rewards.parse(part))
        except Exception as exc:  # noqa: BLE001 - a malformed shipped row is reported, never guessed
            print('JP login bonus: reward row %r skipped (%r)' % (part, exc), flush=True)
    return out


# --- player state -------------------------------------------------------------------------------------------
def _player():
    import ffbe_player as fp
    return fp.State.player


def _block(player):
    """The module's own counters (weekly day, SP slots, and guards), created on demand.

    `conn_seq`/`crossed_conn`/`week_due_conn`/`sp_conn` identify a CONNECTION: the login reply (`vw9RP3i4`)
    arrives after the HOME reply of the same connection, so per-connection popup decisions stay keyed to it.
    """
    block = player.data.get(STATE_KEY)
    if not isinstance(block, dict):
        block = {}
        player.data[STATE_KEY] = block
    defaults = {'week_day': 0, 'paid_day': '', 'shown_day': '', 'crossed_day': '', 'crossed': [],
                'credited_day': '', 'credited_kinds': [], 'conn_seq': 0, 'crossed_conn': 0,
                'week_due_conn': 0, 'sp_conn': 0, 'sp_slots': [], 'sp_history': []}
    for key, value in defaults.items():
        if key not in block or not isinstance(block.get(key), type(value)):
            block[key] = list(value) if isinstance(value, list) else value
    return block


def _pick_sp_campaign(block, pool, slot_idx, active_ids, active_lengths, rng):
    """Choose the next valid campaign id for `slot_idx`, respecting forced queues / target day counts."""
    campaigns = pool.get('campaigns') or {}
    if not campaigns:
        return None
    targets = block.get('sp_slot_target_days')
    target_days = None
    if isinstance(targets, (list, tuple)) and slot_idx < len(targets) and targets[slot_idx]:
        try:
            target_days = int(targets[slot_idx])
        except (TypeError, ValueError):
            target_days = None

    forced = block.get('sp_forced_ids')
    if isinstance(forced, list) and forced:
        pick_idx = None
        for idx, raw_cid in enumerate(forced):
            try:
                cid = int(raw_cid)
            except (TypeError, ValueError):
                continue
            if cid in campaigns and cid not in active_ids:
                if target_days is None or len(campaigns[cid]) == target_days:
                    pick_idx = idx
                    break
                if pick_idx is None:
                    pick_idx = idx
        if pick_idx is not None:
            return int(forced.pop(pick_idx))

    if target_days is not None and pool.get('by_days', {}).get(target_days):
        base_candidates = [c for c in pool['by_days'][target_days] if c not in active_ids]
    elif 0 <= slot_idx < len(SP_SLOT_DAY_RANGES):
        min_d, max_d = SP_SLOT_DAY_RANGES[slot_idx]
        base_candidates = [c for c in campaigns if c not in active_ids and min_d <= len(campaigns[c]) <= max_d]
    else:
        base_candidates = [c for c in campaigns if c not in active_ids]
    if not base_candidates:
        base_candidates = sorted(campaigns)

    history = {int(c) for c in (block.get('sp_history') or []) if str(c).isdigit()}
    fresh = [c for c in base_candidates if c not in history]
    if fresh:
        candidates = fresh
    else:
        # Pool exhausted for this bucket: clear only this bucket's non-active IDs so rotation continues indefinitely.
        bucket_set = set(base_candidates)
        block['sp_history'] = [
            int(c) for c in (block.get('sp_history') or [])
            if str(c).isdigit() and (int(c) not in bucket_set or int(c) in active_ids)
        ]
        candidates = base_candidates

    if target_days is None:
        staggered = [c for c in candidates if len(campaigns[c]) not in active_lengths]
        if staggered:
            candidates = staggered
    return int(rng.choice(candidates))


def _safe_int(val, default=0):
    try:
        return int(val)
    except (TypeError, ValueError):
        return default


def _advance_sp_slots(server, player, block, ymd, conn, pool, rng=None):
    """Advance/rotate all 3 Special Login Bonus slots on each connection and credit their rewards."""
    campaigns = pool.get('campaigns') or {}
    if block.get('sp_enabled') is False or not campaigns:
        block['sp_conn'] = 0
        return set(), []
    rng = random if rng is None else rng

    existing = {}
    for entry in block.get('sp_slots') or []:
        if isinstance(entry, dict) and 'slot' in entry:
            existing[int(entry['slot'])] = entry

    new_slots = []
    # Seed active_ids/active_lengths with ongoing campaigns so newly drawn slots never collide.
    ongoing_ids = set(MONTHLY_PASS_SP_IDS)
    ongoing_lengths = set()
    for slot_idx in range(SP_SLOT_COUNT):
        cur = existing.get(slot_idx)
        if not isinstance(cur, dict):
            continue
        cid = int(cur.get('id') or 0)
        cur_day = int(cur.get('day') or 0)
        if cid in campaigns and 1 <= cur_day < len(campaigns[cid]):
            ongoing_ids.add(cid)
            ongoing_lengths.add(len(campaigns[cid]))

    credited_kinds = set()
    summary = []
    for slot_idx in range(SP_SLOT_COUNT):
        cur = existing.get(slot_idx)
        cur_cid = int(cur.get('id') or 0) if isinstance(cur, dict) else 0
        cur_day = int(cur.get('day') or 0) if isinstance(cur, dict) else 0
        if cur_cid in campaigns and 1 <= cur_day < len(campaigns[cur_cid]):
            cid = cur_cid
            max_days = len(campaigns[cid])
            new_day = cur_day + 1
            start_ymd = _safe_int(cur.get('start_ymd'), int(ymd)) or int(ymd)
            day_ymds = [int(x) for x in (cur.get('day_ymds') or []) if str(x).isdigit()]
            if len(day_ymds) != cur_day:
                day_ymds = [int(ymd)] * cur_day
            day_ymds.append(int(ymd))
            end_ymd = max(_safe_int(cur.get('end_ymd'), 0), _ymd_add_days(ymd, max_days - new_day))
        else:
            if cur_cid:
                history = list(block.get('sp_history') or [])
                if cur_cid not in history:
                    history.append(cur_cid)
                block['sp_history'] = history[-400:]
            cid = _pick_sp_campaign(block, pool, slot_idx, ongoing_ids, ongoing_lengths, rng)
            if cid is None:
                continue
            max_days = len(campaigns[cid])
            new_day = 1
            start_ymd = int(ymd)
            end_ymd = _ymd_add_days(ymd, max_days - 1)
            day_ymds = [int(ymd)]
            ongoing_ids.add(cid)
            ongoing_lengths.add(max_days)

        slot_rec = {
            'slot': slot_idx,
            'id': int(cid),
            'day': int(new_day),
            'max_days': int(max_days),
            'start_ymd': int(start_ymd),
            'end_ymd': int(end_ymd),
            'day_ymds': day_ymds,
        }
        new_slots.append(slot_rec)

        reward_str = campaigns[cid][new_day - 1]
        rows = _parse_rewards(reward_str)
        credited, kinds, _ = _credit(player, rows, 'special slot %d (%d day %d/%d)' % (slot_idx, cid, new_day, max_days))
        credited_kinds |= kinds
        summary.append('#%d:%d(%d/%d)=%s' % (
            slot_idx + 1, cid, new_day, max_days,
            '+'.join('%d:%d x%d' % (r['kind'], r['id'], r['count']) for r in credited) or 'none',
        ))

    # Slot 3: Monthly Pass SP Login Bonus (advances on every reconnect, auto-resets on 30-day completion).
    try:
        import jp_home_features
        mp = jp_home_features.ensure_monthly_pass(player)
        default_mp_cid = 2002 if int(mp.get('continues') or 1) >= 3 else 2001
    except Exception:
        jp_home_features = None
        default_mp_cid = 2001
    cur = existing.get(MONTHLY_PASS_SP_SLOT)
    cur_cid = int(cur.get('id') or 0) if isinstance(cur, dict) else 0
    cur_day = int(cur.get('day') or 0) if isinstance(cur, dict) else 0
    if default_mp_cid in campaigns:
        if cur_cid in MONTHLY_PASS_SP_IDS and cur_cid in campaigns and 1 <= cur_day < len(campaigns[cur_cid]):
            cid = cur_cid
            max_days = len(campaigns[cid])
            new_day = cur_day + 1
            start_ymd = _safe_int(cur.get('start_ymd'), int(ymd)) or int(ymd)
            day_ymds = [int(x) for x in (cur.get('day_ymds') or []) if str(x).isdigit()]
            if len(day_ymds) != cur_day:
                day_ymds = [int(ymd)] * cur_day
            day_ymds.append(int(ymd))
            end_ymd = max(_safe_int(cur.get('end_ymd'), 0), _ymd_add_days(ymd, max_days - new_day))
        else:
            # New pass or 30-day cycle completed: rotate pass id and renew 30-day Monthly Pass window.
            if cur_cid in MONTHLY_PASS_SP_IDS and cur_cid in campaigns and cur_day >= len(campaigns[cur_cid]):
                cid = 2002 if cur_cid == 2001 and 2002 in campaigns else 2001
                if jp_home_features is not None and isinstance(player.data, dict):
                    now_ts = int(time.time())
                    prev_c = int((player.data.get('jp_monthly_pass') or {}).get('continues') or 1)
                    player.data['jp_monthly_pass'] = {
                        'start_ts': now_ts,
                        'end_ts': now_ts + jp_home_features.PASS_DURATION_SECONDS,
                        'continues': prev_c + 1,
                    }
                    player.dirty = True
            else:
                cid = default_mp_cid
            max_days = len(campaigns[cid])
            new_day = 1
            start_ymd = int(ymd)
            end_ymd = _ymd_add_days(ymd, max_days - 1)
            day_ymds = [int(ymd)]
        new_slots.append({
            'slot': MONTHLY_PASS_SP_SLOT,
            'id': int(cid),
            'day': int(new_day),
            'max_days': int(max_days),
            'start_ymd': int(start_ymd),
            'end_ymd': int(end_ymd),
            'day_ymds': day_ymds,
        })
        rows = _parse_rewards(campaigns[cid][new_day - 1])
        credited, kinds, _ = _credit(player, rows, 'monthly pass (%d day %d/%d)' % (cid, new_day, max_days))
        credited_kinds |= kinds
        block['mp_paid_day'] = str(ymd)
        player.dirty = True
        summary.append('MP:%d(%d/%d)=%s' % (
            cid, new_day, max_days,
            '+'.join('%d:%d x%d' % (r['kind'], r['id'], r['count']) for r in credited) or 'none',
        ))

    block['sp_slots'] = new_slots
    block['sp_conn'] = int(conn)
    if summary:
        _log(server, 'special slots %s: %s' % (ymd, ', '.join(summary)))
    return credited_kinds, new_slots


def reset_monthly_pass_progress(player, now=None):
    """Reset Monthly Pass progress to day 0 on the alternate pass and start a fresh 30-day period."""
    if player is None or not isinstance(getattr(player, 'data', None), dict):
        return 2001
    now_ts = int(time.time() if now is None else now)
    block = player.data.setdefault('jp_login_bonus', {})
    slots = [dict(s) for s in (block.get('sp_slots') or []) if isinstance(s, dict)]
    cur_cid = 2001
    kept = []
    for s in slots:
        if int(s.get('slot') or 0) == MONTHLY_PASS_SP_SLOT:
            cur_cid = int(s.get('id') or 2001)
        else:
            kept.append(s)
    next_cid = 2002 if cur_cid == 2001 else 2001
    kept.append({
        'slot': MONTHLY_PASS_SP_SLOT,
        'id': next_cid,
        'day': 0,
        'max_days': 30,
        'start_ymd': int(time.strftime('%Y%m%d', time.localtime(now_ts))),
        'end_ymd': int(time.strftime('%Y%m%d', time.localtime(now_ts + 29 * 86400))),
        'day_ymds': [],
    })
    block['sp_slots'] = kept
    block['mp_paid_day'] = ''
    prev_c = int((player.data.get('jp_monthly_pass') or {}).get('continues') or 1)
    player.data['jp_monthly_pass'] = {
        'start_ts': now_ts,
        'end_ts': now_ts + 30 * 86400,
        'continues': prev_c + 1,
    }
    player.dirty = True
    return next_cid


def _count_connection(player, today):
    """+1 total_login_days for ONE more connection on a day `advance_catchup` has already advanced.

    `advance_catchup` is guarded by `last_advance == today` (player_state.py:3351), so the day's first
    connection is counted there and every later connection needs this +1. Nothing is paid here: the ladder's
    idempotence key is still `ladder_bit` (pay_catchup_ladder), so a tier already received is never re-paid.
    `serial_days` is deliberately left alone -- it is the consecutive-DAY counter (68Vn2FrK).
    """
    cu = player.catchup()                     # read-only accessor: the live block when one exists
    if cu is not player.data.get('catchup'):  # no block yet (never advanced): adopt the fresh one
        player.data['catchup'] = cu
    cu['total_login_days'] = int(cu.get('total_login_days', 0) or 0) + 1
    cu['last_advance'] = str(today)
    cu['prev_advance'] = str(today)
    player.dirty = True


def _save(server, player):
    try:
        player.dirty = True
        player.save(server.st.STATE_FILE)
    except Exception as exc:  # noqa: BLE001 - a failed write must not break the reply
        _log(server, 'state save failed %r' % (exc,))


def _preserved_ticket_items():
    try:
        import jp_gacha
        return jp_gacha.PRESERVED_TICKET_ITEMS
    except Exception:  # noqa: BLE001
        return _FALLBACK_COLLAB_TICKET_ITEMS


def _item_meta():
    """Cached `(F_ITEM_MST meta, F_IMPORTANT_ITEM_MST names)` keyed by directory and file mtimes."""
    folder = _mst_dir()
    p_item = os.path.join(folder, 'F_ITEM_MST.ndjson')
    p_imp = os.path.join(folder, 'F_IMPORTANT_ITEM_MST.ndjson')
    try:
        m_item = os.path.getmtime(p_item)
    except OSError:
        m_item = None
    try:
        m_imp = os.path.getmtime(p_imp)
    except OSError:
        m_imp = None
    key = (folder, m_item, m_imp)
    if key in _META_CACHE:
        return _META_CACHE[key]
    items_meta = {}
    for r in _mst_rows('F_ITEM_MST.ndjson'):
        iid = str(r.get('tL6G9egd') or '')
        if iid:
            items_meta[iid] = (
                str(r.get('G4L0YIB2') or ''),
                str(r.get('2odVXyT8') or ''),
                str(r.get('A86KwrGh') or ''),
            )
    imp_names = {}
    for r in _mst_rows('F_IMPORTANT_ITEM_MST.ndjson'):
        iid = str(r.get('2dfixko3') or '')
        if iid:
            imp_names[iid] = str(r.get('G4L0YIB2') or '')
    res = (items_meta, imp_names)
    _META_CACHE.clear()
    _META_CACHE[key] = res
    return res


def _medal_exchange_currencies():
    """Cached set of kind-20 item IDs spent as currency in F_MEDAL_EXCHANGE_MST."""
    folder = _mst_dir()
    p_medal = os.path.join(folder, 'F_MEDAL_EXCHANGE_MST.ndjson')
    try:
        m_medal = os.path.getmtime(p_medal)
    except OSError:
        m_medal = None
    key = (folder, m_medal)
    if key in _MEDAL_CACHE:
        return _MEDAL_CACHE[key]
    currencies = set()
    for r in _mst_rows('F_MEDAL_EXCHANGE_MST.ndjson'):
        raw = str(r.get('ak2dhKm3') or '').strip()
        if raw.isdigit():
            currencies.add(int(raw))
    res = frozenset(currencies)
    _MEDAL_CACHE.clear()
    _MEDAL_CACHE[key] = res
    return res


def _ticket_grade_from_name(name):
    """Map a ticket item's Japanese name to a spendable group-10020/EX ticket item_id (23:<id>)."""
    if '★4' in name:
        return 70
    if any(tok in name for tok in ('NV確定', 'NV SP', '★5', 'セレクト', '交換', 'スーパー')):
        return 180
    if '10連' in name:
        return 70
    return 50


def _normalize_reward_row(row):
    """Preserve collab/series & usable standard tickets; convert orphaned event/SP tickets & unspendables."""
    kind = int(row.get('kind', 0) or 0)
    iid = int(row.get('id', 0) or 0)
    count = int(row.get('count', 0) or 0)
    if count <= 0:
        return dict(row)
    key = (kind, iid)
    if key in _PRESERVED_STANDARD_TICKETS or key in _preserved_ticket_items():
        return dict(row)
    if key == (20, 400000040):
        gil = 500000 * count
        return {'kind': 30, 'id': gil, 'count': gil}
    if kind == 20 and iid in _medal_exchange_currencies():
        return dict(row)
    if key == (23, 310):
        return {'kind': 23, 'id': 270, 'count': count}
    items_meta, imp_names = _item_meta()
    if kind == 20 and iid not in _NON_TICKET_USE5_ITEMS:
        name, use_type, sell_flag = items_meta.get(str(iid), ('', '', ''))
        if ('チケット' in name or '券' in name or (use_type == '5' and sell_flag == '0')):
            if '欠片' in name:
                return {'kind': 20, 'id': 106213510, 'count': count}
            return {'kind': 23, 'id': _ticket_grade_from_name(name), 'count': count}
    if kind == 23 and iid in _UNUSABLE_IMP_TICKETS:
        name = imp_names.get(str(iid), '')
        target = 180 if iid == 260 else _ticket_grade_from_name(name)
        return {'kind': 23, 'id': target, 'count': count}
    return dict(row)


def migrate_special_tickets(player):
    """Convert non-collab special tickets already sitting in `player`'s bag into standard tickets.

    Preserves all collab/series tickets matched to banners (e.g., 20:106224700 SINoALICE).
    Returns the set of touched storage kinds (`set()`) if nothing changed.
    """
    if player is None or getattr(player, 'mode', None) == 'frozen':
        return set()
    inv_items = (player.data.get('inventory') or {}).get('items')
    if not isinstance(inv_items, list):
        return set()
    to_convert = []
    for entry in list(inv_items):
        if not isinstance(entry, dict):
            continue
        k = int(entry.get('item_type', 0) or 0)
        iid = int(entry.get('item_id', 0) or 0)
        cnt = int(entry.get('count', 0) or 0)
        if cnt <= 0:
            continue
        conv = _normalize_reward_row({'kind': k, 'id': iid, 'count': cnt})
        if (conv['kind'], conv['id']) != (k, iid):
            to_convert.append((k, iid, cnt, conv))
    if not to_convert:
        return set()
    touched = set()
    before_data = copy.deepcopy(player.data)
    before_dirty = player.dirty
    try:
        for orig_k, orig_iid, cnt, conv in to_convert:
            if player.spend_item(orig_k, orig_iid, cnt):
                granted = player._grant_items([conv])
                if granted != [conv]:
                    raise RuntimeError(f'special ticket grant failed for {conv!r}')
                touched.add(orig_k)
                touched.add(int(conv['kind']))
        if touched:
            # Remove zeroed entries left behind by spend_item for migrated legacy ticket IDs.
            gone = {(k, iid) for k, iid, _, _ in to_convert}
            player.data['inventory']['items'] = [
                it for it in player.data['inventory']['items']
                if not (int(it.get('count', 0) or 0) <= 0 and (int(it.get('item_type', 0) or 0), int(it.get('item_id', 0) or 0)) in gone)
            ]
            player.dirty = True
    except Exception as exc:  # noqa: BLE001
        player.data = before_data
        player.dirty = before_dirty
        print(f'JP login bonus: special ticket migration rolled back ({exc!r})', flush=True)
        return set()
    return touched


def _credit(player, rows, where):
    """Credit reward dicts through the engine's one grant path. Returns (credited rows, kinds, skipped)."""
    accepted, skipped = [], []
    for row in rows:
        if _known_reward(int(row.get('kind', 0) or 0), row.get('id', 0)):
            accepted.append(_normalize_reward_row(row))
        else:
            skipped.append('%s:%s' % (row.get('kind'), row.get('id')))
    credited = player._grant_items(accepted) if accepted else []
    if skipped:
        print('JP login bonus: %s skipped (not in the JP masters): %s' % (where, ', '.join(skipped)), flush=True)
    kinds = {int(row.get('kind', 0) or 0) for row in credited}
    return credited, kinds, skipped


def _credit_groups(player, kinds):
    """The reply groups that PROJECT what was just credited (so the client sees the new values)."""
    groups = {}
    if kinds & (set(CURRENCY_KINDS) | {23}):
        groups.update(player.currency_groups())      # J3pAG0I5 lapis, 3oU9Ktb7 team, Md0N5abE type 23
    if 20 in kinds:
        groups['0dNXQa3R'] = player.item_rows()
    if 21 in kinds:
        # Exclude custom Item World ids (>= CUSTOM_OFFSET / 1.52e9) from wire MBPCGT84; they ride uRZxw78i only.
        try:
            import jp_equip_grow as _jeg
            _custom_offset = int(_jeg.CUSTOM_OFFSET)
        except Exception:  # noqa: BLE001
            _custom_offset = 1_520_000_000
        groups['MBPCGT84'] = [
            r for r in player.equip_item_rows()
            if not (str((r or {}).get('J1YX9kmM') or '').isascii()
                    and str((r or {}).get('J1YX9kmM') or '').isdigit()
                    and int(r['J1YX9kmM']) >= _custom_offset)
        ]
    if 22 in kinds:
        rows = player.materia_rows()
        if rows:
            groups['rL81fVUI'] = rows
    if 10 in kinds:
        groups['B71MekS8'] = player._unit_rows()
    if 27 in kinds:
        rows = player.vision_card_rows()
        if rows:
            groups['4hPYneL3'] = rows
    return groups


def _ensure_day(server, new_session=False, save=True):
    """Advance the counters for this request and pay what fell due.

    `new_session` is True only for the FIRST HOME update after the login chain (see _note_login_flow): that is
    the connection's arrival. It counts +1 in total_login_days, advances the weekly calendar if this is the
    day's first connection, pays every newly reached ladder tier and decides the popup. A repeated HOME update,
    a return from another scene or a resume (new_session False) does none of that; it only re-serves what the
    connection already produced, because the login reply (`vw9RP3i4`) arrives after this HOME reply.

    Returns {'blocked'}/None when nothing may be served, else the values the reply groups need:
    today, ymd, serial, total, crossed (tier ROW IDS crossed on THIS connection), popup, bits, credited,
    credited_now, changed, week_day, conn, week_due.
    """
    player = _player()
    if player is None:
        return None
    if str(getattr(player, 'mode', 'live')) != 'live':
        return {'blocked': True, 'reason': 'state mode %r' % (getattr(player, 'mode', ''),)}
    today, ymd = _dates()
    if _window_row(ymd) is None:
        global _BLOCKED_LOGGED
        if _BLOCKED_LOGGED != today:
            _BLOCKED_LOGGED = today
            _log(server, 'no appended %s row covers %s -- popup stays closed (deploy build/out/login_bonus/'
                         'F_LOGIN_BONUS_MST.ndjson to the engine data and Ver63_P3raZX89.dat to the client)'
                 % (BONUS_TABLE, ymd))
        return {'blocked': True, 'reason': 'no master window for ' + ymd}

    block = _block(player)
    changed = False
    credited_kinds = set()
    crossed = []
    conn = int(block.get('conn_seq') or 0)

    migrated = migrate_special_tickets(player)
    if migrated:
        changed = True
        credited_kinds |= migrated
        _log(server, 'migrated legacy special ticket(s) in inventory (kinds %s)' % (sorted(migrated),))

    if new_session:
        # A CONNECTION: one more number, then the day's advance (a no-op when the engine already advanced today).
        conn += 1
        block['conn_seq'] = conn
        due = player.advance_catchup(today, '', 0)
        if not due.get('advanced'):
            _count_connection(player, today)
        changed = True

        # The weekly 7-day calendar: the day's FIRST connection only, once per local date.
        if str(block.get('paid_day') or '') != today:
            block['week_due_conn'] = conn
            week_day = int(block.get('week_day') or 0) + 1
            if week_day > WEEK_DAYS:
                week_day = 1
            block['week_day'] = week_day
            block['paid_day'] = today
            rows = _weekly().get(week_day) or []
            credited, kinds, _ = _credit(player, rows, 'weekly day %d' % week_day)
            credited_kinds |= kinds
            _log(server, 'week day %d (%s): %s' % (week_day, today, ', '.join(
                '%d:%d x%d' % (r['kind'], r['id'], r['count']) for r in credited) or 'nothing'))

        # The 3 rotating SP slots: advance +1 step on EVERY connection (`new_session`).
        sp_kinds, _ = _advance_sp_slots(server, player, block, ymd, conn, _sp_pool())
        credited_kinds |= sp_kinds

        # The JP 79-tier cumulative ladder: pay every tier reached and not yet paid (the tier's QLfe23bu bit is
        # the idempotence key). pay_catchup_ladder marks the bits; the credit is ours. `crossed` holds the tier
        # ROW IDS (M1nFiTG2 == QLfe23bu): cksL9bW8 is read as a row id by the client (see the docstring), and the
        # day of a tier is not its row id (2 days -> id 1, 3 days -> id 2, 5 days -> id 3 ...).
        for tier in player.pay_catchup_ladder(_tiers()):
            rows = _parse_rewards(str(tier.get('reward') or ''))
            credited, kinds, _ = _credit(player, rows, 'ladder %s days (%s)' % (tier.get('days'), tier.get('reward')))
            credited_kinds |= kinds
            crossed.append(int(tier.get('index') or 0))
            _log(server, 'ladder tier %s (total %s days): %s' % (tier.get('index'), tier.get('days'), ', '.join(
                '%d:%d x%d' % (r['kind'], r['id'], r['count']) for r in credited) or 'nothing'))

        # What was crossed is remembered PER CONNECTION: the login reply that opens the calendar arrives after
        # this HOME reply, so it must still carry those row ids. A later connection that crosses nothing clears it
        # (and then opens no total popup -- the client shows the total scene only for a non-empty cksL9bW8).
        block['crossed'] = crossed
        block['crossed_conn'] = conn
        block['crossed_day'] = today

    # What was credited TODAY is remembered: the payment lands on the connection's first request (HOME), while
    # the login reply that opens the calendar arrives after it and must still carry the new balances.
    if credited_kinds:
        prev = (
            set(int(k) for k in (block.get('credited_kinds') or []))
            if str(block.get('credited_day') or '') == today
            else set()
        )
        block['credited_day'] = today
        block['credited_kinds'] = sorted(prev | {int(k) for k in credited_kinds})
    kinds_today = set(int(kind) for kind in (block.get('credited_kinds') or [])) \
        if str(block.get('credited_day') or '') == today else set()

    if changed and save:
        _save(server, player)
    catchup = player.catchup()
    total = int(catchup.get('total_login_days', 0) or 0)
    # `juA0Z4m7`: every ladder tier already received (days <= total). The scene needs the row it animates to
    # be valid as well as `cksL9bW8` pointing at it, or its confirm button never enables (docstring).
    received = [int(tier.get('bit') or 0) for tier in _tiers() if int(tier.get('days') or 0) <= total]
    serve = [int(i) for i in (block.get('crossed') or [])] if int(block.get('crossed_conn') or 0) == conn else []
    week_due = int(block.get('week_due_conn') or 0) == conn
    sp_due = int(block.get('sp_conn') or 0) == conn
    sp_slots = [dict(s) for s in (block.get('sp_slots') or []) if isinstance(s, dict)]
    return {'today': today, 'ymd': ymd,
            'serial': int(catchup.get('serial_days', 0) or 0),
            'total': total,
            'crossed': serve,
            'popup': bool(new_session) and (week_due or sp_due or bool(serve)),
            'bits': _switch_bits(received),
            'credited': kinds_today, 'credited_now': set(int(kind) for kind in credited_kinds),
            'changed': changed, 'week_day': int(block.get('week_day') or 0),
            'conn': conn, 'week_due': week_due,
            'sp_due': sp_due, 'sp_slots': sp_slots}



# --- reply handlers -----------------------------------------------------------------------------------------
def _home(server, spec, reply_id):
    """`Daud71Hn`: the login-bonus switch, once per CONNECTION (see CONNECTIONS in the module docstring)."""
    if reply_id != HOME_REQUEST or not isinstance(spec, dict):
        return spec
    new_session = _consume_session()
    player = _player()
    if player is None:
        return spec
    info = _ensure_day(server, new_session, save=False)
    out = dict(spec)
    rows = out.get(HOME_GROUP)
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        rows = [dict(row) for row in rows]
    else:
        rows = [{}]
    today, _ = _dates()
    changed = bool(info and info.get('changed'))
    if info is not None and not info.get('blocked'):
        if info.get('popup'):
            block = _block(player)
            rows[0][HOME_FLAG] = '1'
            block['shown_day'] = today
            changed = True
            reasons = []
            if info.get('sp_due'):
                reasons.append('sp 3-slot')
            if info.get('crossed'):
                reasons.append('total ladder row ids %s' % (info['crossed'],))
            if info.get('week_due'):
                reasons.append('weekly calendar')
            _log(server, 'home popup flag set for connection %s (%s): %s'
                 % (info.get('conn'), today, ', '.join(reasons) or 'login bonus'))
        else:
            rows[0][HOME_FLAG] = '0'
    else:
        rows[0][HOME_FLAG] = '0'         # keep today's behaviour (no popup) until the master is deployed
    out[HOME_GROUP] = rows
    if info and info.get('credited_now'):      # the groups the pipeline built are pre-credit: refresh them
        out.update(_credit_groups(player, info['credited_now']))
    if changed:
        _save(server, player)
    return out


def _assign_sp_banners(sp_slots):
    """Map each active Special Login Bonus slot to a distinct `login_top_banner_*.png` from `banner2.cpk`."""
    if not SP_BANNER_FILES:
        return ['' for _ in sp_slots]
    n = len(SP_BANNER_FILES)
    used = set()
    out = []
    for idx, slot in enumerate(sp_slots):
        try:
            cid = int(slot.get('id') if isinstance(slot, dict) else 0)
        except (TypeError, ValueError):
            cid = idx
        if cid in MONTHLY_PASS_SP_IDS:
            out.append(MONTHLY_PASS_SP_BANNER)
            continue
        pos = ((cid * 73) + idx * 17) % n
        while pos in used and len(used) < n:
            pos = (pos + 1) % n
        used.add(pos)
        out.append(SP_BANNER_FILES[pos])
    return out


def _serve_login(server, spec, reply_id):
    """`vw9RP3i4`: process day, weekly stamp count (or 0 on same-day reconnect), crossed tiers, and SP slots."""
    if reply_id != LOGIN_REQUEST or not isinstance(spec, dict):
        return spec
    player = _player()
    if player is None:
        return spec
    info = _ensure_day(server, save=False)
    out = dict(spec)
    out.pop(SP_GROUP, None)              # emit n5W9Et2I when sp_due is True (each new connection)
    if info is None or info.get('blocked'):
        return out
    week_due = bool(info.get('week_due'))
    ope_serial = str(info['week_day']) if week_due and int(info.get('week_day') or 0) > 0 else '0'
    out[OPE_GROUP] = [{OPE_SERIAL: ope_serial,
                       OPE_CROSSED: ','.join(str(day) for day in info['crossed']),
                       OPE_PROCESS_DAY: info['ymd']}]
    total_row = {TOTAL_DAYS: str(info['total'])}
    if info.get('bits'):                 # empty string would mean "no tier received" -- omit it instead
        total_row[TOTAL_SWITCH] = info['bits']
    out[TOTAL_GROUP] = [total_row]
    sp_slots = info.get('sp_slots') or []
    if sp_slots:
        banners = _assign_sp_banners(sp_slots)
        out[SP_MST_GROUP] = [
            {
                SP_ID: str(slot['id']),
                'xm7c08IS': '0',
                '89EvGKHx': '0',
                BONUS_START: str(slot['start_ymd']),
                BONUS_END: str(slot['end_ymd']),
                '4yT7FUqj': banner_name,
                'IS4s7uYk': '',
            }
            for slot, banner_name in zip(sp_slots, banners)
        ]
        if info.get('sp_due'):
            out[SP_GROUP] = [
                {
                    SP_ID: str(slot['id']),
                    'uJK9ac2V': ','.join(str(d) for d in slot['day_ymds']),
                    BONUS_START: str(slot['start_ymd']),
                    BONUS_END: str(slot['end_ymd']),
                }
                for slot in sp_slots
            ]
    # The balances always ride this reply: the award was credited on this connection's FIRST request (HOME),
    # and the calendar opens on this one, so the top bar must show the paid lapis here even when nothing was
    # paid now.
    out.update(player.currency_groups())
    if info.get('credited'):
        for tag, rows in _credit_groups(player, info['credited']).items():
            out[tag] = rows
    out.setdefault('0dNXQa3R', player.item_rows())
    out.setdefault('Md0N5abE', player.important_item_rows())
    if info.get('changed'):
        _save(server, player)
    _log(server, 'login reply %s (connection %s): week_due=%s (68Vn2FrK=%s), total %s, crossed %s, sp=%s'
         % (info['ymd'], info.get('conn'), week_due, ope_serial, info['total'], info['crossed'] or '-',
            ','.join('%s(%d/%d)' % (s['id'], s['day'], s['max_days']) for s in sp_slots)
            if info.get('sp_due') and sp_slots else '-'))
    return out

# --- install ------------------------------------------------------------------------------------------------
def install(server):
    global _INSTALLED, _SERVER
    import capture_server as cs
    import ffbe_player as fp
    import ffbe_pipeline as pl
    if _INSTALLED:
        _log(server, 'already installed')
        return
    _SERVER = server

    def _no_calendar(spec, *args, **kwargs):
        """The Global 28-day calendar path: JP has no response class for it and its rewards are Global ids."""
        return spec

    # ffbe_pipeline imported both names by value (ffbe_pipeline.py:43,49) and its Steps call THOSE objects, so
    # both module names must be replaced (the jp_compat.py:140-144 precedent).
    for module in (fp, pl):
        module.serve_login_bonus = _no_calendar
        module.deliver_login_mail = _no_calendar
        module.deliver_catchup_rewards = _no_calendar

    inner = cs.reply_pipeline

    def reply_pipeline(spec, *args, **kwargs):
        reply_id = kwargs.get('reply_id')
        if reply_id is None and args:
            reply_id = args[0]
        _note_login_flow(reply_id)      # the login chain arms the next HOME arrival (a CONNECTION)
        out = inner(spec, *args, **kwargs)
        try:
            out = _home(server, out, reply_id)
            out = _serve_login(server, out, reply_id)
        except Exception as exc:  # noqa: BLE001 - the login bonus must never break a reply
            _log(server, 'reply %s failed: %r' % (reply_id, exc))
        return out

    cs.reply_pipeline = reply_pipeline
    _INSTALLED = True
    _log(server, 'installed: weekly %s lapis calendar (once per local day), JP ladder counted per '
                 'CONNECTION (%s), %d-slot rotating SP campaigns per CONNECTION, Option 3 popup split (lazy master tables)'
         % (WEEKLY_REWARDS, '/'.join(LOGIN_FLOW_IDS + (INITIALIZE_ID,)), SP_SLOT_COUNT))
