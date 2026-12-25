#!/usr/bin/env python3
# -*- coding: utf-8 -*-
import bisect
import json
import math
import re
import struct
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

import capstone
from elftools.elf.elffile import ELFFile

ROOT = Path(__file__).resolve().parents[2]
SITES_DIR = ROOT / 'build/static_patch/sites'
SRC_DIR = ROOT / 'build/static_patch/src'


def _resolve_read_input(rel: str) -> Path:
    cand = ROOT / rel
    if cand.exists():
        return cand
    try:
        common = subprocess.check_output(
            ['git', 'rev-parse', '--git-common-dir'], cwd=ROOT, text=True, stderr=subprocess.DEVNULL
        ).strip()
        alt = (ROOT / common).resolve().parent / rel
        if alt.exists():
            return alt
    except Exception:
        pass
    return cand


ANDROID_SO = _resolve_read_input('inputs/jp1100/arm64/lib/arm64-v8a/libgame.so')
IOS_BIN = _resolve_read_input('build/ios_probe/ipa_extract/Payload/FF EXVIUS.app/FF EXVIUS')
ANDROID_JSONL = _resolve_read_input('build/ios_probe/features_android.jsonl')
IOS_JSONL = _resolve_read_input('build/ios_probe/features_ios.jsonl')
OUT_JSON = ROOT / 'build/ios/ios_addr_map.json'
OUT_TXT = ROOT / 'build/ios/ios_addr_report.txt'

ABASE = 0x100000
IBASE = 0x100000000

CS = capstone.Cs(capstone.CS_ARCH_ARM64, capstone.CS_MODE_ARM)
CS.detail = True



KNOWN_IOS_SYMBOLS = {
    '_ZN17BattleSlbFrameObj24updateBraveShiftBtnAnimeEb': {
        'ios_va': 0x100934b98, 'ios_expect': 0xa9bb67fa,
        'reason': 'BattleAbilityMenuScene at 0x10091bc24 loads frame +0x618 and calls update(bool) at 0x100934b94, branching to this entry. Same initial +0x90/+0x98 sprite loads and vtable +0x170 as Android 0x132cbd0.',
    },
    '_ZN12RmResumeInfoC2Ev': {'ios_va': 0x1003e4f94, 'reason': 'verified RmResumeInfo::RmResumeInfo via RTTI 0x1012db1c8 (vtable 0x1012db108)'},
    '_ZN11RmEventInfo6sharedEv': {'ios_va': 0x10047f64c, 'reason': 'RmEventInfo RTTI, GateScene and SealRoom via 0x10053d4d4; area id at +8'},
    '_ZN8GateUtil14isOpenMoveAreaEP7AreaMst': {'ios_va': 0x10066c538, 'reason': 'verified prologue sub sp,sp,#0x40 and the call at GateScene::touchEnded 0x1002c5bcc'},
    '_ZN17OpeLoginBonusInfo6sharedEv': {'ios_va': 0x1004c5cb0, 'reason': 'verified in LoginBonusUtil::getNextLoginBonusSceneId'},
    '_ZN9GameScene22changeSceneWithSceneIDEi': {'ios_va': 0x1000d6674, 'reason': 'verified pair with changeSceneWithSceneID(int, bool)'},
    '_ZN9TicketMstC1Ev': {'ios_va': 0x1002b6d98, 'reason': 'verified in TicketMstList::getObjectList'},
    'criFsBinder_BindCpk': {'ios_va': 0x100ea242c, 'reason': 'verified callee in CriFileLoader bind helper 0x10022b704'},
    'criAtomExAcb_LoadAcbData': {'ios_va': 0x100e33f84, 'reason': 'verified via E2011091420/E2011112901/E2010030110 strings'},
    '_ZN11CommonUtils11getWinWidthEv': {'ios_va': 0x10067f378, 'reason': 'verified ldr s0,[x0]; fcvtzs w0,s0'},
    '_ZN11CommonUtils12getWinHeightEv': {'ios_va': 0x10067f398, 'reason': 'verified ldr s0,[x0,#4]; fcvtzs w0,s0'},
    '_ZN8GachaMst9isPayTypeEv': {'ios_va': 0x100799374, 'reason': 'verified cmp #8,#6,#0,#7 on [x0,#0xbc]'},
    '_ZN8GachaMst10isFreeTypeEv': {'ios_va': 0x100799394, 'reason': 'verified cmp #0,#7 on [x0,#0xbc]'},
    '_ZN8GachaMst14isExchangeTypeEv': {'ios_va': 0x1007993a8, 'reason': 'verified cmp #8,#6 on [x0,#0xbc]'},
    '_ZNK13LayoutControl4getXEv': {'ios_va': 0x100457de8, 'reason': 'verified ICF getter ldr s0,[x0,#0x24]'},
    '_ZNK13LayoutControl4getYEv': {'ios_va': 0x100457df0, 'reason': 'verified ICF getter ldr s0,[x0,#0x28]'},
    '_ZNK13LayoutControl8getWidthEv': {'ios_va': 0x100457df8, 'reason': 'verified ICF getter ldr s0,[x0,#0x2c]'},
    '_ZNK13LayoutControl9getHeightEv': {'ios_va': 0x100457e00, 'reason': 'verified ICF getter ldr s0,[x0,#0x30]'},
    '_ZN11LayoutCache8getWidthEv': {'ios_va': 0x100457df8, 'reason': 'verified ICF getter ldr s0,[x0,#0x2c]'},
    '_ZN11LayoutCache9getHeightEv': {'ios_va': 0x100457e00, 'reason': 'verified ICF getter ldr s0,[x0,#0x30]'},
    '_ZN11LayoutCache4getXEv': {'ios_va': 0x100457de8, 'reason': 'verified ICF getter ldr s0,[x0,#0x24]'},
    '_ZN11LayoutCache4getYEv': {'ios_va': 0x100457df0, 'reason': 'verified ICF getter ldr s0,[x0,#0x28]'},
    '_ZN11LayoutCache11getFontSizeEv': {'ios_va': 0x100457e08, 'reason': 'verified ldrh w0,[x0,#0x34]; ret (same field as Android 0x14846c0)'},
    '_ZNK11LayoutCache12getImageFileEv': {'ios_va': 0x1001ca79c, 'reason': 'verified ICF-folded add x0,x0,#0x38; ret (Android 0x14846e0 body); duplicate copy at 0x100d2f2bc'},
    '_ZN16GameSceneFactory15createGameSceneEi': {'ios_va': 0x1003bac74, 'ios_expect': 0xa9be4ff4, 'reason': 'verified factory body: 0x1000d66ac is a 4-byte b stub into 0x1003bac74; switch constants 0x3a97/0x2edf and 0x4e0 GameScene allocation match Android 0x1a1d288'},
    '_ZN9GameScene11changeSceneEP9BaseSceneb': {'ios_va': 0x1000d795c, 'ios_expect': 0x17fd0fa8, 'reason': 'verified iOS vtable slot 215 == 0x1000d795c, same slot as Android _ZTV9GameScene[215]; body forwards to virtual 2+0x6b0'},
    '_ZN15UnitPartyCommon15getActiveDeckNoEv': {'ios_va': 0x1009714b0, 'ios_expect': 0x6dbd23e9, 'reason': 'verified same stp d9,d8 prologue + divide/modulo sequence as Android 0x16ab978; deck list field 0x578->0x510'},
    '_ZTV9GameScene': {'ios_va': 0x10122cc00, 'reason': 'verified RTTI 9GameScene at 0x10122d4b8, address point 0x10122cc10, 277 slots + 2 header = 279 qwords'},
    '_ZTV20ReadyForMissionScene': {'ios_va': 0x1012cb940, 'reason': 'verified RTTI 20ReadyForMissionScene at 0x1012cc648, address point 0x1012cb950, secondary vtables at +0x1c8/+0xc58/+0xcb8'},
    # Verified virtual / touch / sprite / node methods
    '_ZN10GameSprite7setSizeEff': {'ios_va': 0x10048c994, 'reason': 'verified vtable #0x6c8/#0x6d0 + fmov s0,s8'},
    '_ZN18GachaDetailScrlObjD1Ev': {'ios_va': 0x100149e2c, 'reason': 'verified vtable slot[2] of GachaDetailScrlObj'},
    '_ZN7cocos2d4Node12setPositionXEf': {'ios_va': 0x100ce9ca8, 'reason': 'verified vtable slot[29]'},
    '_ZNK7cocos2d4Node12getPositionXEv': {'ios_va': 0x100ce9ca0, 'reason': 'verified vtable slot[30] ldr s0,[x0,#0x50]'},
    '_ZN7cocos2d4Node12setPositionYEf': {'ios_va': 0x100ce9cdc, 'reason': 'verified vtable slot[31]'},
    '_ZNK7cocos2d4Node12getPositionYEv': {'ios_va': 0x100ce9cd4, 'reason': 'verified vtable slot[32] ldr s0,[x0,#0x54]'},
    '_ZNK7cocos2d4Node14getAnchorPointEv': {'ios_va': 0x100ce9de0, 'reason': 'verified add x0,x0,#0x78; ret'},
    '_ZN9GateScene10initializeEv': {'ios_va': 0x1002c2668, 'reason': 'verified UserState::shared + str wzr,[x0,#0xb8]'},
    '_ZN9GateScene10touchBeganEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1002c5654, 'reason': 'verified GateScene vtable before touchMoved'},
    '_ZN9GateScene10touchMovedEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1002c5694, 'reason': 'verified GateScene vtable before touchEnded'},
    '_ZN9GameScene12onTouchBeganEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1000dfbb8, 'reason': 'verified GameScene vtable slot[186]'},
    '_ZN9GameScene12onTouchMovedEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1000dfd64, 'reason': 'verified GameScene vtable slot[187]'},
    '_ZN9GameScene12onTouchEndedEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1000dfe48, 'reason': 'verified GameScene vtable slot[188]'},
    '_ZN9GameScene16onTouchCancelledEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1000e00c8, 'reason': 'verified GameScene vtable slot[189]'},
    '_ZN9GameScene14onTouchesBeganERKNSt6__ndk16vectorIPN7cocos2d5TouchENS0_9allocatorIS4_EEEEPNS2_5EventE': {'ios_va': 0x1000e0148, 'reason': 'verified GameScene vtable slot[190]'},
    '_ZN9GameScene14onTouchesMovedERKNSt6__ndk16vectorIPN7cocos2d5TouchENS0_9allocatorIS4_EEEEPNS2_5EventE': {'ios_va': 0x1000e019c, 'reason': 'verified GameScene vtable slot[191]'},
    '_ZN9GameScene14onTouchesEndedERKNSt6__ndk16vectorIPN7cocos2d5TouchENS0_9allocatorIS4_EEEEPNS2_5EventE': {'ios_va': 0x1000e01ec, 'reason': 'verified GameScene vtable slot[192]'},
    '_ZN9GameScene16buttonTouchEndedEPN7cocos2d5TouchEPNS0_5EventEb': {'ios_va': 0x1000dffa0, 'reason': 'verified callee of GameScene::onTouchEnded & onTouchesEnded'},
    '_ZTV18UserVisionCardInfo': {'ios_va': 0x1012a9938, 'reason': 'verified in UserVisionCardInfo ctor 0x10030b978 (vptr 0x1012a9948 - 0x10; 0x1012a9988 was 15ReductionExtMst)'},
    '_ZN16MapScriptManager4procEi': {'ios_va': 0x1005c7f90, 'reason': 'verified MapScriptManager::proc(int) switching on m_state +0x28'},
    '_ZN14UserConfigInfo6sharedEv': {'ios_va': 0x10037bc68, 'reason': 'verified UserConfigInfo::shared() singleton'},
    '_ZN14UserConfigInfo18getMessageAutoModeEv': {'ios_va': 0x10037bfe8, 'reason': 'verified UserConfigInfo::getMessageAutoMode()'},
    '_ZN11IconMstList11getFileNameEi': {'ios_va': 0x1008d9d10, 'reason': 'verified 2026-11-20: same sxtw w1 -> lookup -> vtable+0x10 -> sret x8 string copy as Android 0x1cafe84 (iOS inlines the copy); runner-up 0x1008d9c0c is a guarded singleton getter'},
    '_ZN7cocos2d5ImageD2Ev': {'ios_va': 0x100cb19b8, 'reason': 'verified Image::~Image D2Ev right before initWithImageData (0x100cb1b40)'},
    '_ZN12SpriteButton19initForChangeSpriteEiffiP10GameSpriteS1_ib': {'ios_va': 0x1000e855c, 'reason': 'verified in GachaTopScene::setListLayout callees (156B, x19=x5, x20=x3)'},
    'criAtomExVoicePool_CalculateWorkSizeForHcaMxVoicePool': {'skip_ios': True, 'reason': 'unused on iOS; AllocateHcaMxVoicePool (0x100e3b394) called directly with NULL work at 0x1008a402c'},
    '_ZN10GameSprite8getWidthEv': {'ios_va': 0x10048c82c, 'reason': 'verified GameSprite::getWidth via getImageWidth'},
    '_ZN10GameSprite9getHeightEv': {'ios_va': 0x10048c878, 'reason': 'verified GameSprite::getHeight via getImageHeight'},
    '_ZN12MenuTopScene6setBtnEPN7cocos2d15SpriteBatchNodeES2_iiNSt6__ndk112basic_stringIcNS3_11char_traitsIcEENS3_9allocatorIcEEEES9_S9_S9_': {'ios_va': 0x1004e7578, 'reason': 'verified MenuTopScene::setBtn called 11x from setMainLayout'},
    '_ZN14EncountLogList13getEncountNumEii': {'ios_va': 0x1000357d4, 'reason': 'verified EncountLogList::getEncountNum'},
    '_ZN12RmResumeInfo6sharedEv': {'ios_va': 0x1003e4f00, 'reason': 'verified RmResumeInfo::shared singleton 0x101561890 calling ctor 0x1003e4f94'},
    '_ZN15LayoutCacheList9getObjectERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE': {'ios_va': 0x1008bbe68, 'reason': 'verified LayoutCacheList::getObject'},
    'criAtomExHcaMx_SetConfigForWorkSizeCalculation': {'ios_va': 0x100e48444, 'reason': 'verified criAtomExHcaMx_SetConfigForWorkSizeCalculation'},
    '_ZNSt3__112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEE6assignEPKc': {'skip_ios': True, 'reason': 'resolved via dlsym(RTLD_DEFAULT) in libc++.1.dylib on iOS'},
    '_ZNSt3__112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEE6assignEPKcm': {'skip_ios': True, 'reason': 'resolved via dlsym(RTLD_DEFAULT) in libc++.1.dylib on iOS'},
    '_ZNSt3__112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEED1Ev': {'skip_ios': True, 'reason': 'resolved via dlsym(RTLD_DEFAULT) in libc++.1.dylib on iOS'},
    '_ZN7cocos2d6GLView12setFrameSizeEff': {'skip_ios': True, 'reason': 'used only in #ifndef __APPLE__ in jp_orientation.c'},
    '_ZN7cocos2d6GLView26updateDesignResolutionSizeEv': {'skip_ios': True, 'reason': 'used only in #ifndef __APPLE__ in jp_orientation.c'},
    '_ZN7cocos2d8Director11setViewportEv': {'skip_ios': True, 'reason': 'used only in #ifndef __APPLE__ in jp_orientation.c'},
    '_ZN8GachaMst12setGachaNameENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE': {'skip_ios': True, 'reason': 'replaced by exvkr_str_assign((char*)mst + 0x28, name) on iOS'},
    '_ZNK13GachaTopScene13getSceneStateEv': {'skip_ios': True, 'reason': 'replaced by *(int32_t*)((char*)scene + EXVKR_SCENE_OFF(0x580)) on iOS'},
    '_ZN13GachaTopScene13m_selectedTabE': {'skip_ios': True, 'reason': 'replaced by direct EXVKR_PTR(0x15ed5cc) on iOS'},
    '_ZNK14GachaDetailMst12getGachaNameEv': {'skip_ios': True, 'reason': 'replaced by (const char*)detail + 0x50 on iOS'},
    '_ZNK8GachaMst10getGachaIdEv': {'skip_ios': True, 'reason': 'replaced by *(int32_t*)((char*)mst + 0x24) on iOS'},
    '_ZN9TagString5parseEv': {'ios_va': 0x1004c4660, 'reason': 'verified TagString::parse prologue sub sp,sp,#0x130'},
    '_ZN7cocos2d5Label13enableOutlineERKNS_7Color4BEi': {'ios_va': 0x100d0d9f8, 'reason': 'verified Label::enableOutline using [x20,#0x454]=EXVKR_NODE_OFF(0x49c)'},
    '_ZN14CustomLabelTTF6createEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEPKcfRKN7cocos2d4RectEi': {'ios_va': 0x1008c0f40, 'reason': 'verified CustomLabelTTF::create'},
    '_ZN11LayoutUtils21createStringLabelListEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEffffPKcRKN7cocos2d7Color3BEiiibibi': {'ios_va': 0x1004ee400, 'reason': 'verified LayoutUtils::createStringLabelList'},
    '_ZN15StringLabelList9addObjectEP11StringLabel': {'ios_va': 0x1005d1e70, 'reason': 'verified StringLabelList::addObject reading [x20,#0x2dc]=EXVKR_NODE_OFF(0x324)'},
    '_ZN16ParadeEntryScene10setAreaMstEP7AreaMst': {'ios_va': 0x1008c6fc0, 'reason': 'verified ParadeEntryScene::setAreaMst'},
    '_ZN26UserVisionCardInfoResponseC1Ev': {'ios_va': 0x10030b56c, 'reason': 'verified UserVisionCardInfoResponse::UserVisionCardInfoResponse'},
    '_ZN8UIFooter15needUpdateBadgeEii': {'ios_va': 0x100495528, 'reason': 'verified UIFooter::needUpdateBadge'},
    '_ZN10TitleScene10touchEndedEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x100013f08, 'reason': 'verified TitleScene::touchEnded'},
    '_ZN10TitleScene17onTouchInfoButtonEv': {'ios_va': 0x100012fd0, 'reason': 'verified TitleScene::onTouchInfoButton'},
    '_ZN10TitleScene16confirmAnswerYesEi': {'ios_va': 0x100014238, 'reason': 'verified TitleScene::confirmAnswerYes'},
    '_ZN10TitleScene15confirmAnswerNoEi': {'ios_va': 0x100014248, 'reason': 'verified TitleScene::confirmAnswerNo'},
    '_ZN10TitleScene9backSceneEv': {'ios_va': 0x100014040, 'reason': 'verified TitleScene::backScene'},
    '_ZN9GateScene13initSubHeaderEv': {'ios_va': 0x1002c4b58, 'reason': 'verified GateScene::initSubHeader'},
    '_ZN9GateSceneD1Ev': {'ios_va': 0x1002c21a4, 'reason': 'verified GateScene::~GateScene'},
    '_ZN11LayoutUtils26getOrCreateSpriteBatchNodeERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEP13CriFileLoaderiij': {'ios_va': 0x1004ecfc8, 'reason': 'verified LayoutUtils::getOrCreateSpriteBatchNode'},
    '_ZN19GachaPayDetailScene13initSubHeaderEv': {'ios_va': 0x100848bbc, 'reason': 'verified GachaPayDetailScene::initSubHeader reading [x0,#0x538]=EXVKR_SCENE_OFF(0x5a0)'},
    '_ZN19GachaPayDetailScene19setSubHeaderUiLabelENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEi': {'ios_va': 0x100848c3c, 'reason': 'verified GachaPayDetailScene::setSubHeaderUiLabel'},
    '_ZN16GachaDetailScene13initSubHeaderEv': {'ios_va': 0x1006f0bfc, 'reason': 'verified GachaDetailScene::initSubHeader reading [x0,#0x4e8]=EXVKR_SCENE_OFF(0x550)'},
    '_ZN16GachaDetailScene19setSubHeaderUiLabelENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEi': {'ios_va': 0x1006f0cec, 'reason': 'verified GachaDetailScene::setSubHeaderUiLabel'},
    '_ZN17GachaConfirmScene19setSubHeaderUiLabelENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEi': {'ios_va': 0x1002e297c, 'reason': 'verified GachaConfirmScene::setSubHeaderUiLabel'},
    '_ZN19GachaBoxDetailScene13initSubHeaderEv': {'ios_va': 0x10002892c, 'reason': 'verified GachaBoxDetailScene::initSubHeader reading [x0,#0x4f0]=EXVKR_SCENE_OFF(0x558)'},
    '_ZN23GachaTicketConfirmScene13initSubHeaderEv': {'ios_va': 0x1005b8668, 'reason': 'verified GachaTicketConfirmScene::initSubHeader reading [x0,#0x4e0]=EXVKR_SCENE_OFF(0x548)'},
    '_ZN23GachaTicketConfirmScene19setSubHeaderUiLabelENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEi': {'ios_va': 0x1005b8754, 'reason': 'verified GachaTicketConfirmScene::setSubHeaderUiLabel'},
    '_ZN13GachaTopScene13initSubHeaderEv': {'ios_va': 0x10008c9dc, 'reason': 'verified GachaTopScene::initSubHeader'},
    '_ZN13GachaTopSceneD1Ev': {'ios_va': 0x10008bb94, 'reason': 'verified GachaTopScene::~GachaTopScene'},
    '_ZN13GachaTopScene6setTabENS_9GACHA_TABE': {'ios_va': 0x10008cb5c, 'reason': 'verified GachaTopScene::setTab'},
    '_ZN13GachaTopScene10touchEndedEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x10008fb9c, 'reason': 'verified GachaTopScene::touchEnded (2-tier Phase 1)'},
    '_ZN13GachaTopScene9backSceneEv': {'ios_va': 0x1000902bc, 'reason': 'verified GachaTopScene::backScene (2-tier Phase 1)'},
    '_ZN13GachaTopScene13onTouchFooterEv': {'ios_va': 0x10008cb50, 'reason': 'verified GachaTopScene::onTouchFooter (2-tier Phase 1)'},
    '_ZN13GachaTopScene17slideOutListLayerEv': {'ios_va': 0x1000901e4, 'reason': 'verified GachaTopScene::slideOutListLayer (2-tier Phase 1)'},
    '_ZN9BaseScene13isTouchObjectEiPN7cocos2d5TouchEffffb': {'ios_va': 0x10001b414, 'reason': 'verified BaseScene::isTouchObject (2-tier Phase 1)'},
    '_ZN9GameScene14touchScrlEndedEPN7cocos2d5TouchEPNS0_5EventEi': {'ios_va': 0x1000deab8, 'reason': 'verified GameScene::touchScrlEnded (2-tier Phase 1)'},
    '_ZN9GameScene13isTouchButtonEP12SpriteButtonPN7cocos2d5TouchE': {'ios_va': 0x1000e0f84, 'reason': 'verified GameScene::isTouchButton(SpriteButton*) (2-tier Phase 1)'},
    '_ZN9GameScene12playCancelSeEb': {'ios_va': 0x1000d84c8, 'reason': 'verified GameScene::playCancelSe (2-tier Phase 1)'},
    '_ZN9ScrlLayer17getScrollPositionEv': {'ios_va': 0x1003964fc, 'reason': 'verified ScrlLayer::getScrollPosition (2-tier Phase 1)'},
    '_ZN9GameUtils11isTouchRectEPN7cocos2d5TouchEP11LayoutCache': {'ios_va': 0x100101a68, 'reason': 'verified GameUtils::isTouchRect (2-tier Phase 1)'},
    '_ZN9GameScene24updateSubHeaderLabelTextENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE': {'ios_va': 0x1000da960, 'reason': 'verified GameScene::updateSubHeaderLabelText (2-tier Phase 1)'},
    '_ZN23GachaDetailSceneFactory25createGachaPayDetailSceneEi': {'ios_va': 0x1000cfd14, 'reason': 'verified GachaDetailSceneFactory::createGachaPayDetailScene (2-tier Phase 1)'},
    '_ZN23GachaDetailSceneFactory22createGachaDetailSceneEi': {'ios_va': 0x1000cfc1c, 'reason': 'verified GachaDetailSceneFactory::createGachaDetailScene (2-tier Phase 1)'},
    '_ZN12GraphicUtils8fillRectEiffffRKN7cocos2d7Color3BEiib': {'ios_va': 0x10032b7cc, 'reason': 'verified GraphicUtils::fillRect'},
    '_ZN9GameScene14setStringLabelEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEffRKN7cocos2d7Color3BEiii': {'ios_va': 0x1000d7da8, 'reason': 'verified GameScene::setStringLabel'},
    '_ZN9GameScene18getLayoutCacheListEv': {'ios_va': 0x1000d8328, 'reason': 'verified GameScene::getLayoutCacheList'},
    '_ZN9GameScene24onCheckTouchFooterSummonEv': {'ios_va': 0x1000df930, 'reason': 'verified GameScene::onCheckTouchFooterSummon'},
    '_ZN9LayerUtil13setScrollPosYEiiii': {'ios_va': 0x1008aca28, 'reason': 'verified LayerUtil::setScrollPosY'},
    '_ZN25RoutineWorldUpdateRequestC1Ev': {'ios_va': 0x1001a1274, 'reason': 'verified RoutineWorldUpdateRequest ctor vtable 0x101256910'},
    '_ZN9GameScene9accessPhpEP11RequestData': {'ios_va': 0x1000d869c, 'reason': 'verified GameScene::accessPhp in GateScene::checkRoutineConnect'},
    '_ZN9GateScene11updateEventEv': {'ios_va': 0x1002c4d10, 'reason': 'verified GateScene::updateEvent right after onSceneInvisible'},
    '_ZN20SpDungeonCondMstList6sharedEv': {'ios_va': 0x100685ec8, 'reason': 'verified SpDungeonCondMstList::shared singleton vtable 0x10136f970'},
    '_ZN9GateScene13m_refreshWaitE': {'ios_va': 0x10152cbb8, 'reason': 'verified GateScene::m_refreshWait static int32 (=0xe10 in GateScene::updateEvent)'},
    '_ZN9GateScene22m_selectedMainTabIndexE': {'ios_va': 0x1015ed934, 'reason': 'verified GateScene::m_selectedMainTabIndex static int32 in setLayoutList/setLayoutSubTab/setEventType'},
    '_ZN20FriendSuggestRequestC1Ev': {'ios_va': 0x10019e68c, 'reason': 'verified FriendSuggestRequest ctor before getRequestID iAs67PhJ'},
    '_ZN18FriendSuggestSceneD1Ev': {'ios_va': 0x1007c795c, 'reason': 'verified FriendSuggestScene dtor after ctor 0x1007c78f4'},
    '_ZN18FriendSuggestScene18checkConnectResultEv': {'ios_va': 0x1007c7a50, 'reason': 'verified FriendSuggestScene::checkConnectResult via FRIEND_SUGGEST_MARGIN_TIME'},
    '_ZN18FriendSuggestScene13initSubHeaderEv': {'ios_va': 0x1007c82dc, 'reason': 'verified FriendSuggestScene::initSubHeader via FRIEND_SUGGEST'},
    '_ZN18FriendSuggestScene16onSceneInvisibleEv': {'ios_va': 0x1007c8668, 'reason': 'verified FriendSuggestScene::onSceneInvisible'},
    '_ZN18FriendSuggestScene10touchBeganEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1007c95c8, 'reason': 'verified FriendSuggestScene::touchBegan'},
    '_ZN18FriendSuggestScene10touchMovedEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1007c9608, 'reason': 'verified FriendSuggestScene::touchMoved'},
    '_ZN18FriendSuggestScene10touchEndedEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1007c9648, 'reason': 'verified FriendSuggestScene::touchEnded'},
    '_ZN17VisionCardGrowMst13getGrowthRateEiii': {'ios_va': 0x1003879b8, 'reason': 'verified VisionCardGrowMst::getGrowthRate(maxlv, grow_type, lv) via ERROR log string 0x10cba6a'},
    '_ZN15BattleCharacter15setLimitBurstIDEii': {'ios_va': 0x1008f8580, 'reason': 'verified BattleCharacter::setLimitBurstID(int, int) via not found LimitBurstMst Id log 0x10fd4cd ([x19,#0x1110/#0x1118])'},
    '_ZN15BattleCharacter23reserveLimitBurstActionEib': {'ios_va': 0x1008fee18, 'reason': 'verified BattleCharacter::reserveLimitBurstAction(int, bool) from v0.1.18-hotfix4 iOS crash game+0x8fee9c ([x19,#0x1110/#0x1118])'},
    '_ZN12MonsterParty17entryMonsterGroupEib': {'ios_va': 0x100443670, 'reason': 'verified MonsterParty::entryMonsterGroup(int, bool) via group_id: log string 0x10d2548'},
    '_ZN11MonsterUnit20reserveSpecialActionEi': {'ios_va': 0x10089b0a8, 'ios_expect': 0xa9ba6ffc, 'reason': 'verified MonsterUnit::reserveSpecialAction(int) iOS mirror of Android 0x131b838: alloc 0x270 BattleUnitSkill, retain, str xzr [x19,#0x318], MonsterSkillMstList::shared(0x10075b4b8) + objectForKey(sxtw w20), BattleUtils::setSkillParams(0x1009cb0d8), then getter 0x100037a5c ldr w0,[x0,#0x168] (Android inline crash load game+0x131b8fc, no NULL check); vtable slots 0x1013ba6f8/0x1013e4718'},
    '_ZN19MonsterSkillMstList6sharedEv': {'ios_va': 0x10075b4b8, 'ios_expect': 0xa9be4ff4, 'reason': 'verified MonsterSkillMstList::shared() singleton (guard 0x10157b8d8, storage 0x10157b898, vtable 0x10139e0d0) called at MonsterUnit::reserveSpecialAction+0x44 before objectForKey(long)'},
    '_ZN18BattleGroupMstList6sharedEv': {'ios_va': 0x1005199f4, 'reason': 'verified BattleGroupMstList::shared() called at MonsterParty::entryMonsterGroup+0x24'},
    '_ZN7cocos2d12__Dictionary12objectForKeyEl': {'ios_va': 0x100cb874c, 'reason': 'verified cocos2d::__Dictionary::objectForKey(long) called at MonsterParty::entryMonsterGroup+0x2c'},
    '_ZN15BattleCharacter18isPermitBraveShiftEv': {'ios_va': 0x100900738, 'reason': 'verified BattleCharacter::isPermitBraveShift() from v0.1.18-hotfix4 iOS crash game+0x900768 ([x19,#0x1140] -> vtable+0x548)'},
    '_ZN27VisionCardMixDirectionScene10initializeEv': {'ios_va': 0x10002e4e4, 'reason': 'verified VisionCardMixDirectionScene::initialize() via vtable 0x1012042e8 slot[171]'},
    '_ZN27VisionCardMixDirectionScene17setLayoutBaseCardEv': {'ios_va': 0x10002eed8, 'reason': 'verified VisionCardMixDirectionScene::setLayoutBaseCard() called at setLayout+0x90 (0x10002e688)'},
    '_ZN27VisionCardMixDirectionScene11updateEventEv': {'ios_va': 0x10002e87c, 'reason': 'verified VisionCardMixDirectionScene::updateEvent() via vtable 0x1012042e8 slot[236]'},
    '_ZN23UserVisionCardMixResult6sharedEv': {'ios_va': 0x1000650d4, 'reason': 'verified UserVisionCardMixResult::shared() called at VisionCardMixDirectionScene::initialize+0x18'},
    '_ZN18UserVisionCardInfo6getMstEv': {'ios_va': 0x10030ba68, 'reason': 'verified UserVisionCardInfo::getMst() called at VisionCardMixDirectionScene::setLayoutBaseCard+0x50'},
    '_ZN15UnitDetailScene19pushItemDetailSceneEP8BaseItemP17UserEquipItemInfoP12UnitInfoBase': {'ios_va': 0x100960384, 'reason': 'verified UnitDetailScene::pushItemDetailScene(BaseItem*, UserEquipItemInfo*, UnitInfoBase*) between touchEnded and onFlick'},
    '_ZN15SupportInfoList20deleteUseSupportInfoERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE': {'ios_va': 0x10099048c, 'reason': 'verified SupportInfoList::deleteUseSupportInfo (36B) -> ReinforcementInfoList::shared(0x10009e528) + removeObject(0x10009e8c4), sole callee of MissionUtil::deleteReinforcementInfo(0x10086f9e4)'},
    '_ZN18FriendUnitInfoList8isFriendERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE': {'ios_va': 0x100446164, 'reason': 'verified FriendUnitInfoList::isFriend (44B) -> getObjectByFriendID(0x1004457c4) + vtable+0x730 == 1'},
    '_ZN31LibraryUnitBraveShiftCutinScene10touchEndedEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x100402f6c, 'reason': 'verified LibraryUnitBraveShiftCutinScene::touchEnded (mov w0,#0; ret) via vtable'},
    '_ZN31LibraryUnitBraveShiftCutinScene9backSceneEv': {'ios_va': 0x10040364c, 'reason': 'verified LibraryUnitBraveShiftCutinScene::backScene (ret) via vtable'},
    '_ZN9ScrlLayer16setLayerPositionEN7cocos2d4Vec2E': {'ios_va': 0x100396470, 'reason': 'verified ScrlLayer::setLayerPosition(Vec2) indirect x1 pointer ABI'},
    '_ZN16BishamonDataList6sharedEv': {'ios_va': 0x1000855b0, 'reason': 'verified BishamonDataList::shared singleton'},
    '_ZN16BishamonDataList8getCountEb': {'ios_va': 0x100086334, 'reason': 'verified BishamonDataList::getCount(bool)'},
    '_ZN16BishamonDataList15getBishamonDataEi': {'ios_va': 0x100086770, 'reason': 'verified BishamonDataList::getBishamonData(int)'},
    '_ZN16BishamonDataList15updateOffsetPosEv': {'ios_va': 0x1000866ec, 'reason': 'verified BishamonDataList::updateOffsetPos()'},
    '_ZN9EdgeAnime10pauseAnimeEv': {'ios_va': 0x1001185dc, 'reason': 'verified EdgeAnime::pauseAnime() called from loopZoomOut/loopReleaseShift'},
    '_ZN11BattleScene10loopBattleEv': {'ios_va': 0x1001af7a8, 'reason': 'verified BattleScene::loopBattle()'},
    '_ZN11BattleParty8initTurnEv': {'ios_va': 0x10022c908, 'reason': 'verified BattleParty::initTurn()'},
    '_ZN10BattleUnit8initDeadEv': {'ios_va': 0x100570628, 'reason': 'verified BattleUnit::initDead()'},
    '_ZN10BattleUnit11procCommandEiiNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEPS_S7_bbiS6_': {'ios_va': 0x100554310, 'reason': 'verified BattleUnit::procCommand static ABI with [x29,#0x10] p9 stack slot'},
    '_ZN10BattleUnit9autoSkillEP12SkillMstBase': {'ios_va': 0x100554120, 'reason': 'verified BattleUnit::autoSkill(SkillMstBase*) immediately before procCommand, alloc 0x270 BattleUnitSkill + bl setSkillParams + bl procCommand(3)'},
    '_ZN10BattleUnit8nvxSkillEP12SkillMstBase': {'ios_va': 0x1005629e0, 'reason': 'verified BattleUnit::nvxSkill(SkillMstBase*) sibling of autoSkill, alloc 0x270 BattleUnitSkill + bl setSkillParams + bl procCommand(4)'},
    '_ZN15BattleUnitSkill10getSkillIDEv': {'ios_va': 0x100036670, 'reason': 'verified BattleUnitSkill::getSkillID() (ldr w0,[x0,#0x24]; ret) called by procCommand with [x20,#0x318]'},
    '_ZN10BattleUnit15setPassiveParamEiiNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE': {'ios_va': 0x100584fd0, 'reason': 'verified BattleUnit::setPassiveParam'},
    '_ZN10BattleUnit19setLeaderSkillParamEiNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE': {'ios_va': 0x100585518, 'ios_expect': 0xd10683ff, 'reason': 'verified BattleUnit::setLeaderSkillParam(int,string), x2 params, caller 0x1008fc638'},
    '_ZN10BattleUnit16checkPassiveBuffEv': {'ios_va': 0x10056bbc4, 'reason': 'verified BattleUnit::checkPassiveBuff calling isDead(0x1005669f4)'},
    '_ZN10BattleUnit16getCoefficientUpEbb': {'ios_va': 0x100597974, 'reason': 'verified BattleUnit::getCoefficientUp(bool, bool)'},
    '_ZN10BattleUnit12isPlayerUnitEv': {'ios_va': 0x100562d78, 'reason': 'verified BattleUnit::isPlayerUnit()'},
    '_ZN9GameLayer8getLayerEi': {'ios_va': 0x1006dbcf0, 'reason': 'verified GameLayer::getLayer(int)'},
    '_ZN7cocos2d3Ref7releaseEv': {'ios_va': 0x100d5376c, 'reason': 'verified cocos2d::Ref::release()'},
    '_ZN7cocos2d4Node9getParentEv': {'ios_va': 0x100cb0a0c, 'reason': 'verified cocos2d::Node::getParent()'},
    '_ZNK7cocos2d4Node9getParentEv': {'ios_va': 0x100cb0a14, 'reason': 'verified cocos2d::Node::getParent() const'},
    '_ZN7cocos2d4Node14setAnchorPointERKNS_4Vec2E': {'ios_va': 0x100ce9de8, 'reason': 'verified cocos2d::Node::setAnchorPoint'},
    '_ZN7cocos2d4Node11setPositionEff': {'ios_va': 0x100ce9be0, 'reason': 'verified cocos2d::Node::setPosition(float, float)'},
    '_ZN7cocos2d4Node9setScaleXEf': {'ios_va': 0x100ce9b14, 'reason': 'verified cocos2d::Node::setScaleX(float)'},
    '_ZN7cocos2d4Node10setVisibleEb': {'ios_va': 0x100ce9db0, 'reason': 'verified cocos2d::Node::setVisible(bool)'},
    '_ZN7cocos2d6Sprite6createERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE': {'ios_va': 0x100d2af48, 'reason': 'verified cocos2d::Sprite::create(const string&)'},
    '_ZN7cocos2d6Sprite14setAnchorPointERKNS_4Vec2E': {'ios_va': 0x100d2d558, 'reason': 'verified cocos2d::Sprite::setAnchorPoint'},
    '_ZN7cocos2d6Sprite11setPositionEff': {'ios_va': 0x100d2d0b4, 'reason': 'verified cocos2d::Sprite::setPosition(float, float)'},
    '_ZN7cocos2d6Sprite9setScaleXEf': {'ios_va': 0x100d2d33c, 'reason': 'verified cocos2d::Sprite::setScaleX(float)'},
    '_ZN7cocos2d6Sprite10setVisibleEb': {'ios_va': 0x100d2d5c8, 'reason': 'verified cocos2d::Sprite::setVisible(bool)'},
    '_ZN7cocos2d5Label16createWithBMFontERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEES9_RKNS_14TextHAlignmentEiRKNS_4Vec2E': {'skip_ios': True, 'reason': 'dead-stripped on iOS; jp_morale.c falls back to Label::create() + setBMFontFilePath() + setString()'},
    '_ZN7cocos2d5Label6createEv': {'ios_va': 0x100d0b874, 'reason': 'verified cocos2d::Label::create() for iOS BMFont morale HUD'},
    '_ZN7cocos2d5Label17setBMFontFilePathERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEERKNS_4Vec2Ef': {'ios_va': 0x100d0ca14, 'reason': 'verified cocos2d::Label::setBMFontFilePath for iOS BMFont morale HUD'},
    '_ZN7cocos2d5Label9setStringERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE': {'ios_va': 0x100d0cadc, 'reason': 'verified cocos2d::Label::setString(const string&)'},
    '_ZN7cocos2d9FileUtils11getInstanceEv': {'ios_va': 0x100d5f72c, 'reason': 'verified cocos2d::FileUtils::getInstance()'},
    '_ZN7cocos2d9FileUtils13addSearchPathERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEEb': {'skip_ios': True, 'reason': 'optional on iOS; FileUtils::isAbsolutePath (0x100cfb0cc) resolves absolute .fnt + relative page image directly'},
    '_ZN11BattleScene10touchBeganEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1001b271c, 'reason': 'verified BattleScene vtable slot[225] touchBegan'},
    '_ZN11BattleScene10touchMovedEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1001b2820, 'reason': 'verified BattleScene vtable slot[226] touchMoved'},
    '_ZN11BattleScene10touchEndedEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1001b283c, 'reason': 'verified BattleScene vtable slot[227] touchEnded'},
    '_ZN11BattleScene16onSceneInvisibleEv': {'ios_va': 0x1001aed60, 'reason': 'verified BattleScene vtable slot[175] onSceneInvisible'},
    '_ZN11BattleScene13isTouchEnableEv': {'ios_va': 0x1001b48f4, 'reason': 'verified BattleScene::isTouchEnable (ldrb [x0,#0x73c] -> GameScene::isTouchEnable)'},
    '_ZN13BattleManager10getNowTurnEv': {'ios_va': 0x10099772c, 'reason': 'verified BattleManager::getNowTurn -> BattleState::shared(0x1004c9158) + getNowTurn(0x1001d59f8)'},
    '_ZN13BattleManager19updateStateIconOnlyEv': {'ios_va': 0x100997bc8, 'reason': 'verified BattleManager::updateStateIconOnly (playerParty +0x2c8 & enemyParty +0x2d0)'},
    '_ZN11BattleState6sharedEv': {'ios_va': 0x1004c9158, 'reason': 'verified BattleState::shared singleton called at procCommand+0x50'},
    '_ZN11BattleState23getMissionBattleManagerEv': {'ios_va': 0x1004c93d0, 'reason': 'verified BattleState::getMissionBattleManager (ldr x0,[x0,#0x38]; ret)'},
    '_ZN20MissionBattleManager16updateStatusIconEb': {'ios_va': 0x1001c2984, 'reason': 'verified MissionBattleManager::updateStatusIcon(bool) ([x19,#0x638] + vtable+0x940)'},
    '_ZN10BattleUnit15getTotalUnitAtkEbbb': {'ios_va': 0x100580808, 'reason': 'verified BattleUnit::getTotalUnitAtk(bbb) ([x0,#0x580] vtable+0xb0, base vtable+0x910)'},
    '_ZN10BattleUnit15getTotalUnitDefEbbb': {'ios_va': 0x100580a44, 'reason': 'verified BattleUnit::getTotalUnitDef(bbb) ([x0,#0x580] vtable+0xc0, base vtable+0x918)'},
    '_ZN10BattleUnit16getTotalUnitIntlEbbbb': {'ios_va': 0x100580c04, 'reason': 'verified BattleUnit::getTotalUnitIntl(bbbb) ([x0,#0x580] vtable+0xe0, base vtable+0x920)'},
    '_ZN10BattleUnit15getTotalUnitMndEbbb': {'ios_va': 0x100580de0, 'reason': 'verified BattleUnit::getTotalUnitMnd(bbb) ([x0,#0x580] vtable+0x100, base vtable+0x928)'},
    '_ZN11CommonUtils13isTouchObjectEPN7cocos2d4NodeEffffff': {'ios_va': 0x10067f654, 'reason': 'verified CommonUtils::isTouchObject(Node*, 6f)'},
    '_ZN11CommonUtils13isTouchObjectEiPN7cocos2d4NodeEPNS0_5TouchE': {'ios_va': 0x10067f78c, 'reason': 'verified CommonUtils::isTouchObject(int, Node*, Touch*)'},
    '_ZN10DamageList6sharedEv': {'ios_va': 0x10092b270, 'reason': 'verified DamageList::shared() called at BattleScene::loopBattle+0x58 (0x1001af800)'},
    '_ZN10DamageList8getCountEv': {'ios_va': 0x10092b548, 'reason': 'verified DamageList::getCount() (ldr x8,[x0,#0x28]; ldr x8,[x8,#0x30]; ldr w0,[x8]; ret) called at BattleScene::loopBattle+0x5c'},
    '_ZN10MapManager6sharedEv': {'ios_va': 0x100375f50, 'reason': 'verified MapManager::shared() called by MapCharacter::updateAnime (0x100805af0) and MapEventData::update (0x10022002c)'},
    '_ZN17MissionStartScene11moveMapInitEv': {'ios_va': 0x1009a188c, 'reason': 'verified MissionStartScene::moveMapInit() via vtable 0x1014239e0 slot+0x8c0 (calls MissionChallengeLog/MissionResumeInfo clear, EXVKR_SCENE_OFF(0x544)=0x4dc)'},
    '_ZN17MissionResultInfo6sharedEv': {'ios_va': 0x1001cac50, 'reason': 'verified MissionResultInfo::shared() singleton (vtable 0x10125cb70) called from MissionResultResponse::C2Ev (0x100276f98)'},
    '_ZN21MissionResultInfoBase5clearEv': {'ios_va': 0x1007fcf34, 'reason': 'verified MissionResultInfoBase::clear() called from MissionResultResponse::C2Ev (0x100276fa0)'},
    '_ZN14MapDrawManager14loadAppendDataEP15AppendEventDatai': {
        'ios_va': 0x1007c1358,
        'ios_expect': 0xd10383ff,
        'reason': 'verified MapDrawManager::loadAppendData(AppendEventData*, int) prologue sub sp,sp,#0xe0 and [x20,#0x2540] m_layer/m_mapData',
    },
    '_ZN13PartyDeckUtil22setPartyDeckLinkedInfoEP13UserPartyDeckP17UserBeastDeckInfo': {
        'ios_va': 0x1005211e0,
        'ios_expect': 0xd10183ff,
        'reason': 'verified PartyDeckUtil::setPartyDeckLinkedInfo(UserPartyDeck*, UserBeastDeckInfo*) called by 0x1005210d0 (+3 siblings), calling UserBeastInfoList::shared(0x1001fbfe8) + BasePartyInfoList::getObjectWithOrder(0x100076cbc)',
    },
    '_ZN11LayoutCache8getPointERKN7cocos2d4Vec2E': {
        'skip_ios': True,
        'reason': 'iOS Vec2 return uses HFA s0/s1 rather than x8 sret ABI; unverified on iOS (no-op stub under __APPLE__)',
    },
    '_ZN10PlayerUnit14continueReviveEv': {
        'ios_va': 0x10006684c,
        'ios_expect': 0xa9be4ff4,
        'reason': 'verified 104B PlayerUnit::continueRevive() called by PlayerParty::continueRevive (0x10074d97c); calls revive(100,100,1), fullLbp, removeAllObjects([x19,#0xf58]), setLimitulletFull, setIgnoreBattleStartAbility(1), [x19,#0x2e8]=-1',
    },
    '_ZN10BattleUnit16clearMultiActionEv': {
        'ios_va': 0x100553220,
        'ios_expect': 0xa9be4ff4,
        'reason': 'verified 40B BattleUnit::clearMultiAction() clearing [x0,#0x1018] and [x19,#0x910] (-0x48 from Android +0x1060/+0x958) via __Array::removeAllObjects (0x100d62864)',
    },
    '_ZN10BattleUnit20clearLastMultiActionEv': {
        'ios_va': 0x10058fe94,
        'ios_expect': 0xf9481000,
        'reason': 'verified 8B BattleUnit::clearLastMultiAction(): ldr x0,[x0,#0x1020] (-0x48 from Android +0x1068); b __Array::removeAllObjects (0x100d62864)',
    },
    '_ZN10BattleUnit17repeatMultiActionEv': {
        'ios_va': 0x10058fe9c,
        'ios_expect': 0xa9bd57f6,
        'reason': 'verified 160B BattleUnit::repeatMultiAction() immediately after clearLastMultiAction(0x10058fe94), clearing [x0,#0x1018]/[x19,#0x910] and re-arming from [x19,#0x1020] (-0x48 from Android +0x1060/+0x958/+0x1068)',
    },
    '_ZN10BattleUnit23getRepeatMultiActionCntEv': {
        'ios_va': 0x10058ff3c,
        'ios_expect': 0xf9481008,
        'reason': 'verified 16B BattleUnit::getRepeatMultiActionCnt() immediately after repeatMultiAction(0x10058fe9c): ldr x8,[x0,#0x1020]; ldr x8,[x8,#0x30]; ldr w0,[x8]; ret',
    },
    '_ZN16StoreCommonScene17getMaxPurchaseNumEiiii': {
        'ios_va': 0x100668574,
        'ios_expect': 0xa9bd57f6,
        'reason': 'verified StoreCommonScene::getMaxPurchaseNum(int kind, int itemId, int price, int addHave) matching kind 10->99, 15/60->1, 23/50/51/default->999',
    },
    '_ZN9BaseScene11changeSceneEPS_bi': {
        'ios_va': 0x10001b80c,
        'ios_expect': 0xa9bb67fa,
        'reason': 'verified BaseScene::changeScene(BaseScene*, bool, int) storing x1 to [x0,#0x360]=EXVKR_SCENE_OFF(0x3c8) and calling cocos2d::Ref::retain(0x100d5375c)',
    },
    '_ZN15UnitPartyCommon18onChangeActiveDeckEi': {
        'ios_va': 0x100971c80,
        'ios_expect': 0x6dbb23e9,
        'reason': 'verified UnitPartyCommon::onChangeActiveDeck(int) called by ReadyForMissionScene::onChangeActiveDeck(0x10039adac+0x18), looking up ScrlObjectList at [x0,#0x510]=EXVKR_SCENE_OFF(0x578) via 0x100971da8 with vtable+0x578 before UnitPartyScrlObj::getUnitUi(0x10066e79c)',
    },
    '_ZNK7cocos2d4Node19convertToWorldSpaceERKNS_4Vec2E': {
        'ios_va': 0x100cec34c,
        'ios_expect': 0xd10203ff,
        'reason': 'verified cocos2d::Node::convertToWorldSpace(const Vec2&) calling vtable+0x430 nodeToWorldTransform, Mat4::transformPoint(0x100d21504), and writing Vec2 to x8 sret (str d0,[x19])',
    },
    '_ZN20ReadyForMissionScene16isEnabledAreaMapEv': {
        'ios_va': 0x10039ad50,
        'ios_expect': 0xa9be4ff4,
        'reason': 'verified ReadyForMissionScene::isEnabledAreaMap() in vtable 0x1012850a8 slot[14], calling helper 0x100397cc8 ([x0,#0x548]=EXVKR_SCENE_OFF(0x5b0), global 0x1015eda18, MissionMstList) and MissionMst::isGlory(0x1000c28c0)',
    },
    '_ZN14MissionMstList6sharedEv': {
        'ios_va': 0x1002b3ffc,
        'ios_expect': 0xa9be4ff4,
        'reason': 'verified MissionMstList::shared() singleton called at 0x100397cf0',
    },
    '_ZN14MissionMstList13getMissionMstEi': {
        'ios_va': 0x1002b48b8,
        'ios_expect': 0xd10083ff,
        'reason': 'verified MissionMstList::getMissionMst(int) called at 0x100397cf8 and searching RB-tree at [x0,#0x38] in 0x1000b6184',
    },
    '_ZN14ScrlObjectList8getCountEv': {
        'ios_va': 0x1004695d4,
        'ios_expect': 0xf9401408,
        'reason': 'verified 16B ScrlObjectList::getCount(): ldr x8,[x0,#0x28]; ldr x8,[x8,#0x30]; ldr w0,[x8]; ret',
    },
    '_ZN14ScrlObjectList9getObjectEi': {
        'ios_va': 0x1004695e4,
        'ios_expect': 0xf9401408,
        'reason': 'verified 20B ScrlObjectList::getObject(int): ldr x8,[x0,#0x28]; ldr x8,[x8,#0x30]; ldr x8,[x8,#0x10]; ldr x0,[x8,w1,sxtw #3]; ret',
    },
    '_ZN17BasePartyInfoList8getCountEv': {
        'ios_va': 0x100076c04,
        'ios_expect': 0xf9401408,
        'reason': 'verified 16B BasePartyInfoList::getCount(): ldr x8,[x0,#0x28]; ldr x8,[x8,#0x30]; ldr w0,[x8]; ret (v0.2.3 D1 crash game+0x1d333ac NULL this from BattleManager::initialize)',
    },
    '_ZN20MissionBattleManager15initializeChildEv': {'ios_va': 0x1001b615c, 'reason': 'verified MissionBattleManager vtable 0x10125bc98 slot+0x7e8 (RTTI 0x10125c680 name 20MissionBattleManager); strings reset_btn/battle_com_reload_btn1.png, AUTO stored [mgr,#0x4c8]'},
    '_ZN20MissionBattleManager15touchBeganChildEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1001bea30, 'reason': 'verified MissionBattleManager vtable 0x10125bc98 chain touchBeganChild 0x1001bea30 -> touchMovedChild 0x1001bebc4 -> touchEndedChild 0x1001bef10 (slot+0x828); body mirrors Android 0x1435cf0: strb w8,[x0,#0x500] set flag, getLocationInView result stored [x19,#0x340]'},
    '_ZN20MissionBattleManager15touchEndedChildEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1001bef10, 'reason': 'verified same vtable slot+0x828; callees include GameScene::isTouchButton 0x1000e0e14 and SpriteButton::setIsVisible 0x1000e8880'},
    '_ZN20MissionBattleManager15updateFooterBtnEv': {'ios_va': 0x1001c16e4, 'reason': 'verified same vtable slot+0x6b0 (896B vs Android 888B); callees include SpriteButton::setIsVisible 0x1000e8880'},
    '_ZN20MissionBattleManager12getBatchNodeEi': {'ios_va': 0x1001b8a64, 'reason': 'verified called from initializeChild with mov w1,#0x3a (58) and #0x37; singleton + batchnode string head mirrors Android 0x142e634'},
    '_ZN12BattleBgUtil17setBattleBgSpriteEPN7cocos2d9Texture2DEiffiRKNS0_4Vec2E': {'ios_va': 0x10023d7cc, 'ios_expect': 0xd101c3ff, 'reason': 'verified callee of MissionBattleManager::setBackGround iOS (vtable 0x10125bc98 slot+0x7b0 = 0x1001bd968) at bl 0x1001bda24; body mirrors Android 0x1446d6c: mov x22,x0 texture, bl getGameCanvasWidth 0x10067f428, mov x0,x22 bl Texture2D::getContentSize 0x100d3d454, Rect ctor, createGameSpriteByImage 0x1004ed95c (D1 game+0x21c49d4 NULL texture)'},
    '_ZN2ss9CellCache10addTextureERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEES9_': {'ios_va': 0x1007962b8, 'ios_expect': 0xd10183ff, 'reason': 'verified via "Can\'t load image > " string 0x1010f21ac xref adrp at 0x1007963c0 inside body; prologue sub sp,#0x60 and FileUtils isFileExists vtable+0x140 check mirror Android 0x15c24d8 (D1 game+0x218ca7c retain NULL from lr 0x15c2664 inside addTexture)'},
    '_ZN7cocos2d9Texture2DC1Ev': {'ios_va': 0x100d3d2a4, 'ios_expect': 0xd10103ff, 'reason': 'verified Texture2D::Texture2D() via body mirror of Android 0x21c4638: bl Ref ctor 0x100d53694, str xzr [x19,#0x24]/[#0x34]/[#0x2c], bl 0x100d3616c; layout offsets 0x28/0x2c/0x3c/0x40 match iOS getContentSize 0x100d3d454 (indexed by JP crash guard dummy texture; stripped binary so dlsym unavailable)'},
    '_ZN10UnitUIList18updateUserUnitInfoEv': {'ios_va': 0x1006da7d4, 'ios_expect': 0xb40003a0, 'reason': 'verified unique ldr x21,[x8,#0x120] / ldr x19,[x8,#0x108] pair at 0x1006da7f0; body mirrors Android 0x14d05cc: dict [x0,#0x30], vcall slots 0x70/0x218, bl shared 0x1005e8efc, getObjectWithUserUnitID 0x1005eb5b0, UnitUI::updateUnitInfo 0x1005356f4 str x1,[x0,#0x248] (D1 game+0x14d0614 dangling UnitInfoBase vptr)'},
    '_ZN11LayoutCache4getXEv': {'ios_va': 0x100457de8, 'reason': 'verified ldr s0,[x0,#0x24]; ret identical to Android 0x14846a0; callee of footer helper 0x1001b8b18 (ICF-merged with LayoutControl::getX)'},
    '_ZN11LayoutCache4getYEv': {'ios_va': 0x100457df0, 'reason': 'verified ldr s0,[x0,#0x28]; ret identical to Android 0x14846a8; callee of footer helper 0x1001b8b18 (ICF-merged with LayoutControl::getY)'},
    '_ZN10GameSprite25createWithSpriteFrameNameERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE': {'ios_va': 0x10048c668, 'reason': 'verified alloc 0x518 (Android 0x560-0x48) + ctor 0x10048c4fc; called 20x from initializeChild with frame-name strings incl battle_com_reload_btn1.png'},
    '_ZN12SpriteButton13setBaseSpriteEP10GameSprite': {'ios_va': 0x1000e88d8, 'reason': 'verified retain/release store [x0,#0x308] body identical to Android setBaseSprite (field +0x360) including cmp/b.eq early-out'},
    '_ZN12SpriteButton14setAnimeSpriteEP10GameSprite': {'ios_va': 0x1000e85f8, 'reason': 'verified retain/release store [x0,#0x310] body identical to Android setAnimeSprite (field +0x368)'},
    '_ZN12SpriteButton12setIsVisibleEb': {'ios_va': 0x1000e8880, 'reason': 'verified Node::setVisible(0x100ce9db0) then vtable+0x170 on sprites [0x308]/[0x318], mirroring Android [+0x360]/[+0x370]'},
    '_ZN12SpriteButton11setIsEnableEb': {'ios_va': 0x1000e8c98, 'reason': 'verified SpriteButton vtable 0x10122e190 slot169; setMask/clearMask on [0x308]/[0x318], touch obj [0x328] vt+0x170, strb enable [0x2c8] (Android +0x310)'},
    '_ZN12SpriteButton11getIsEnableEv': {'ios_va': 0x1000e8d14, 'reason': 'verified ldrb w0,[x0,#0x2c8]; ret identical to Android getIsEnable (field +0x310)'},
    '_ZN12SpriteButton9stopAnimeEv': {'ios_va': 0x1000e9498, 'reason': 'verified mov w8,#1; strb w8,[x0,#0x2e1]; ret identical to Android stopAnime (flag +0x329); called by footer helper 0x1001b8b18'},
    '_ZN9GameScene19addSpriteButtonListEP12SpriteButtont': {'ios_va': 0x1000dd4ec, 'reason': 'verified in initializeChild tag-2123 block: scene=[mgr,#0x2c0], btn=[mgr,#0x718], w2=0, then retain 0x100d5375c (Android 0x142ddd4 sequence)'},
    '_ZN9GameScene13isTouchButtonEiPN7cocos2d5TouchE': {'ios_va': 0x1000e0e14, 'reason': 'verified ldr x8,[x0,#0x4b0] pressed-button slot (Android [x0,#0x518] scene shift), Touch::getLocation + tag compare; callee of MissionBattleManager::touchEndedChild'},
    '_ZN7cocos2d3Ref6retainEv': {'ios_va': 0x100d5375c, 'reason': 'verified Ref::retain called in SpriteButton::setBaseSprite/setAnimeSprite bodies and the initializeChild 2123 block (adjacent to verified release 0x100d5376c)'},
    '_ZN10GameSprite17changeSpriteFrameERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE': {'ios_va': 0x10048c794, 'reason': 'verified GameSprite cluster after createWithSpriteFrameName(0x10048c668): getInstance 0x100d30b44, string copy, getSpriteFrameByName 0x100d32440, Sprite::setSpriteFrame(Frame*) 0x100d2d8fc; mirrors Android 0x15b46e0'},
    '_ZN7cocos2d16SpriteFrameCache11getInstanceEv': {'ios_va': 0x100d30b44, 'reason': 'verified singleton: ldr cached ptr [0x101596b70], alloc 0x80 + ctor 0x100d53694 on miss; callee of GameSprite::changeSpriteFrame 0x10048c794'},
    '_ZN7cocos2d16SpriteFrameCache20getSpriteFrameByNameERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE': {'ios_va': 0x100d32440, 'reason': 'verified unordered_map find on [cache,#0x28] then [cache,#0x50] fallback with .png suffix path; callee of GameSprite::changeSpriteFrame 0x10048c794'},
    '_ZN12SpriteButton9playAnimeEv': {'ios_va': 0x1000e8e0c, 'reason': 'verified mov w1,#0; b anime(bool) 0x1000e8e14 (8B tail before anime), called 5x from MissionBattleManager::touchEndedChild footer branches; anime() vtable+0x540 entry 0x1000e8ed0 branches to same anime(bool)'},
    '_ZN10GameSprite7setMaskEv': {'ios_va': 0x10048cb8c, 'reason': 'verified Color3B(100,100,100) via 0x100d0b39c then vtable+0x4c0; callee of SpriteButton::setIsEnable(0x1000e8c98) disable path on [0x308]/[0x318]'},
    '_ZN10GameSprite9clearMaskEv': {'ios_va': 0x10048cbd8, 'reason': 'verified Color3B(255,255,255) via 0x100d0b39c then vtable+0x4c0; callee of SpriteButton::setIsEnable(0x1000e8c98) enable path on [0x308]/[0x318]'},
    '_ZNK7cocos2d5Touch17getLocationInViewEv': {'ios_va': 0x100d44fe0, 'reason': 'verified 12B Touch::getLocationInView: ldur d0,[x0,#0x34]; str d0,[x8]; ret identical to Android 0x21927cc (point field +0x34, sret x8); callee of GameScene::isTouchButton 0x1000e0e14 and MissionBattleManager::touchBeganChild 0x1001bea30'},
    '_ZN10BattleUnit11isDeadStateEv': {'ios_va': 0x100564418, 'reason': 'verified ldr w8,[x0,#0x2c8]=EXVKR_NODE_OFF(0x310); cmp w8,#0xe; cset w0,eq; ret'},
    '_ZN10BattleUnit15getUnitBuffListEv': {'ios_va': 0x10056cf44, 'reason': 'verified ldr x0,[x0,#0x5a8] = EXVKR_NODE_OFF(0x5f0) right before BattleUnit::setBuff'},
    '_ZN10BattleUnit16getUnitLimitExLvEv': {'ios_va': 0x10058e9f4, 'reason': 'verified ldr w0,[x0,#0x330]=EXVKR_NODE_OFF(0x378) in BattleUnit.o'},
    '_ZN10BattleUnit20addSkillIntervalDataEiiibb': {'ios_va': 0x100579918, 'reason': 'verified 236B SkillIntervalData creator/updater on [x0,#0xf58]'},
    '_ZN10BattleUnit20getSkillIntervalDataEi': {'ios_va': 0x100573be4, 'reason': 'verified 128B loop over [x0,#0xf58] = EXVKR_NODE_OFF(0xfa0)'},
    '_ZN10BattleUnit21getTotalElementResistEi': {'ios_va': 0x1005815d4, 'reason': 'verified 240B calling vtable #0xa58 and #0x610 in BattleUnit.o'},
    '_ZN10BattleUnit34decSkillIntervalTurnByCommnadSkillEi': {'ios_va': 0x10057b930, 'reason': 'verified 208B loop calling SkillIntervalData vtable+0x20/+0x28 on [x0,#0xf58]'},
    '_ZN10BattleUnit5decHpEP10DamageData': {'ios_va': 0x10057d07c, 'reason': 'verified vtable BattleUnit[181] / BattleCharacter[181]'},
    '_ZN10BattleUnit5incHpEx': {'ios_va': 0x10057a51c, 'reason': 'verified ldrb w8,[x0,#0xeb9]=EXVKR_NODE_OFF(0xf01) called by DamageData::update 0x10087f450'},
    '_ZN10BattleUnit7setBuffEiiNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEiiiPS_': {'ios_va': 0x10056d268, 'reason': 'verified callee of BattleUnit::procCommand #0xcb (buffId=203) at 0x10055c9e8'},
    '_ZN10DamageData13getActionUnitEv': {'ios_va': 0x10087f99c, 'reason': 'verified ldr x0,[x0,#0x2b0]=EXVKR_NODE_OFF(0x2f8) called by BattleUnit::decHp 0x10057d1f8'},
    '_ZN10DamageData9getDamageEv': {'ios_va': 0x10087f944, 'reason': 'verified ldr x0,[x0,#0x2d0]=EXVKR_NODE_OFF(0x318) called by BattleUnit::decHp 0x10057d100'},
    '_ZN10DamageData9isElementEi': {'ios_va': 0x10087eee0, 'reason': 'verified 228B reading [x0,#0x328]=EXVKR_NODE_OFF(0x370) right before DamageData::update 0x10087efc4'},
    '_ZN10DamageData9setDamageEx': {'ios_va': 0x10087f94c, 'reason': 'verified str x1,[x0,#0x2d0]=EXVKR_NODE_OFF(0x318) immediately after DamageData::getDamage'},
    '_ZN11BattleParty13getBattleUnitEi': {'ios_va': 0x10022c438, 'reason': 'verified bounds-checked [x0,#0x28]->[0x30]->[0x10][w1] right before BattleParty::initTurn'},
    '_ZN11BattleScene12setSystemMsgENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEiii': {'ios_va': 0x1001b14c0, 'reason': 'verified 292B allocating 0x60 SystemMsgDispData with dispFrame #0x1e'},
    '_ZN11MissionUtil17getLastMissionMstEv': {'ios_va': 0x10086fb94, 'reason': 'verified calls UserState::shared(0x1007993cc) + getLastMissionId(0x1000340c4) + MissionMstList::getObject'},
    '_ZN12EdgeAnimeCgg4readEPN7cocos2d7__ArrayEb': {'ios_va': 0x1000800d0, 'ios_expect': 0xd10203ff, 'reason': 'verified EdgeAnimeCgg::read(__Array*, bool) called by cggWithArray (0x100080070); ldr x8,[x1,#0x30] at +0x30'},
    '_ZN12EdgeAnimeCgs4readEPN7cocos2d7__ArrayEb': {'ios_va': 0x10070c07c, 'ios_expect': 0xd101c3ff, 'reason': 'verified EdgeAnimeCgs::read(__Array*, bool) called by cgsWithArray (0x10070c01c); ldr x8,[x1,#0x30] at +0x2c'},
    '_ZN13BattleManager13getEnemyPartyEv': {'ios_va': 0x100997850, 'reason': 'verified ldr x0,[x0,#0x2d0]=EXVKR_BMGR_OFF(0x318); ret in BattleManager.o'},
    '_ZN13BattleManager14getPlayerPartyEv': {'ios_va': 0x100997848, 'reason': 'verified ldr x0,[x0,#0x2c8]=EXVKR_BMGR_OFF(0x310); ret in BattleManager.o'},
    '_ZN14AbilityMstList6sharedEv': {'ios_va': 0x100644a68, 'reason': 'verified 144B singleton calling AbilityMstList ctor 0x1006448dc (vtable 0x101361dc8)'},
    '_ZN14BattleUnitBuff11getRestTurnEv': {'ios_va': 0x1004ea4f8, 'reason': 'verified ldr w0,[x0,#0x50]; ret called by BattleUnit::setBuff 0x10056d948'},
    '_ZN14BattleUnitBuff11setRestTurnEi': {'ios_va': 0x1004ea514, 'reason': 'verified str w1,[x0,#0x50]; ret immediately after BattleUnitBuff::getCopyRestTurn'},
    '_ZN14BattleUnitBuff9getBuffIDEv': {'ios_va': 0x1004ea4e8, 'reason': 'verified ldr w0,[x0,#0x4c]; ret called by BattleUnit::setBuff 0x10056d884'},
    '_ZN14UserConfigInfo18getMessageSkipModeEv': {'ios_va': 0x10037bff8, 'ios_expect': 0xb9405400, 'reason': 'verified ldr w0,[x0,#0x54]; ret immediately after getMessageAutoMode (0x10037bfe8, +0x50)'},
    '_ZN15BattleCharacter10getUnitMstEv': {'ios_va': 0x1008fca34, 'reason': 'verified vtable BattleCharacter[737] ldr x0,[x0,#0x1070]=EXVKR_NODE_OFF(0x10b8); ret'},
    '_ZN15BattleCharacter9getUnitIDEv': {'ios_va': 0x1008faa2c, 'reason': 'verified vtable BattleCharacter[286]'},
    '_ZN15ItemMstResponse9readParamEiiPKcS1_b': {'ios_va': 0x10025d984, 'reason': 'verified via 15ItemMstResponse RTTI vtable +3; identical prologue & this+0x28 ItemMst*'},
    '_ZN15WaveBattleScene24switchWaveBattleProgressEv': {'ios_va': 0x1000b6300, 'reason': 'verified WaveBattleScene::switchWaveBattleProgress calling playSystemSe(0x46) and BattleScene::clearBattle(1) at 0x1001b223c'},
    '_ZN18BattleUnitBuffList8getCountEv': {'ios_va': 0x10061328c, 'reason': 'verified ldr x8,[x0,#0x30]; ldr x8,[x8,#0x30]; ldr w0,[x8]; ret'},
    '_ZN18BattleUnitBuffList9getObjectEi': {'ios_va': 0x1006137fc, 'reason': 'verified ldr x8,[x0,#0x30]; ldr x8,[x8,#0x30]; ldr x8,[x8,#0x10]; ldr x0,[x8,w1,sxtw #3]; ret'},
    '_ZN19SpChallengeTopScene10touchEndedEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1002ee0d0, 'reason': 'verified vtable SpChallengeTopScene[227]; contains 5th-tab cmp w8,#4 at 0x1002ee534'},
    '_ZN21MonsterExplainMstList9getObjectEi': {'ios_va': 0x1003d1d08, 'ios_expect': 0xd10083ff, 'reason': 'verified MonsterExplainMstList::getObject(int) called solely by LibraryMonsterDetailScene::setLayout (0x100097628, 0x100097678)'},
    '_ZN7cocos2d8Director9pushSceneEPNS_5SceneE': {'ios_va': 0x100cdaf48, 'reason': 'verified Director::pushScene right before replaceScene (0x100cdaf88): _sendCleanupToScene=0, _scenesStack.pushBack, _nextScene=scene'},
    '_ZN8SortUtil17compReinforceInfoEPKvS1_': {'ios_va': 0x10012d1dc, 'reason': 'verified SortUtil::compReinforceInfo (prologue 0xa9bb67fa, vtable+0x630 getFriendID -> bl FriendUnitInfoList::isFriend 0x100446164 at 0x10012d2a4/0x10012d2cc)'},
    '_ZN9EdgeAnime4initEiPN7cocos2d7__ArrayEP12EdgeAnimeCggbb': {'ios_va': 0x100117624, 'ios_expect': 0xa9bc5ff8, 'reason': 'verified EdgeAnime::init(int, __Array*, EdgeAnimeCgg*, bool, bool) tail-called by Texture2D* overload (0x1001177ac)'},
    '_ZN9EdgeAnime4initEiPN7cocos2d9Texture2DEP12EdgeAnimeCggbb': {'ios_va': 0x10011772c, 'ios_expect': 0xa9bb67fa, 'reason': 'verified EdgeAnime::init(int, Texture2D*, EdgeAnimeCgg*, bool, bool) called by LibraryMonsterDetailScene::setLayout (0x100096e38)'},
    '_ZN9GameUtils16getLimitFrameCntEii': {'ios_va': 0x1000ea230, 'reason': 'verified via ShopExtensionSelectScene::initialize bl & identical switch(10,20,21,22,27)'},
    '_ZNK10MissionMst9getAreaIdEv': {'ios_va': 0x100006c50, 'reason': 'verified vtable MissionMst[12] ldr w0,[x8,#0x4c]'},
    '_ZNK7UnitMst13getUnitSeriesEv': {'ios_va': 0x10003fe78, 'reason': 'verified vtable UnitMst[80] ldr w0,[x8,#0x120]'},
    '_ZNK7UnitMst8getTribeEv': {'ios_va': 0x1000664a0, 'reason': 'verified vtable UnitMst[62] add x0,x8,#0xf0'},
    '_ZNK9UserState16getLastMissionIdEv': {'ios_va': 0x1000340c4, 'reason': 'verified vtable UserState[50] ldr w0,[x8,#0x118]; called by MissionUtil::getLastMissionMst 0x10086fb94'},
    '_ZN9GameScene19pushEndOfSalesPopupEv': {'ios_va': 0x1000d68fc, 'ios_expect': 0xd101c3ff, 'reason': 'verified GameScene::pushEndOfSalesPopup() entry via SHOP_END_OF_SALES_POPUP and ShopTopScene::touchEnded caller 0x10065fa60'},
    '_ZN19NVShopItemListSceneC1Eii': {'ios_va': 0x100006410, 'ios_expect': 0xa9be4ff4, 'reason': 'verified NVShopItemListScene::NVShopItemListScene(int, int) via ShopTopScene::touchEnded 0x10065fcf8 (alloc 0x5f8, BaseScene +0x18, shopType +0x5f4)'},
    '_ZN9GameScene15changeStepSceneEPS_b': {'ios_va': 0x1000d7b28, 'ios_expect': 0xa9bd57f6, 'reason': 'verified GameScene::changeStepScene(BaseScene*, bool) via ShopTopScene::touchEnded 0x10065fd4c'},
    '_ZN11LayoutUtils26getOrCreateSpriteBatchNodeERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEiij': {'ios_va': 0x1004ecf7c, 'reason': 'verified 2026-12-09: 76B body == Android 0x1547050 (76B), 2 calls, tail-call b to verified sibling getOrCreateSpriteBatchNode(CriFileLoader) 0x1004ecfc8 exactly as Android 0x1547050 tail-calls 0x154709c'},
    '_ZN11LayoutUtils33createGameSpriteBySpriteFrameNameEPN7cocos2d15SpriteBatchNodeERKNSt6__ndk112basic_stringIcNS3_11char_traitsIcEENS3_9allocatorIcEEEEffffiRKNS0_4Vec2E': {'ios_va': 0x1004ed1fc, 'reason': 'verified 2026-12-09: 228B == Android 0x154736c (228B), single bl to 0x10048c668, same call shape as verified createGameSpriteBySpriteFrame 0x1004ed424 (Android 0x1547690), sits between verified siblings 0x1004ed088/0x1004ed424'},
    '_ZN11LayoutUtils33createGameSpriteBySpriteFrameNameERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEiffi': {'ios_va': 0x1004ed6b0, 'status': 'high', 'reason': '2026-12-09: 128B == Android 0x1547a44 (128B) with the same 3-call pattern (sprite create 0x10048c668 + 0x1006db7dc + 0x1006dd1d8); ordered between verified createGSByImage 0x1004ed788 and createGSBySF 0x1004ed424'},
    '_ZN11LayoutUtils23createGameSpriteByImageEPKcRKNSt6__ndk112basic_stringIcNS2_11char_traitsIcEENS2_9allocatorIcEEEEii': {'ios_va': 0x1004ed788, 'status': 'high', 'reason': '2026-12-09: 156B == Android 0x1547b7c (156B); reads LayoutCacheList::getObject 0x1008bbe68 + LayoutCache getX/Y/W/H then tail-call b to the anchor overload 0x1004ed824, mirroring Android 0x1547b7c tail b 0x1122840'},
    '_ZN11LayoutUtils23createGameSpriteByImageEPKciffffiRKN7cocos2d4Vec2E': {'ios_va': 0x1004ed824, 'status': 'high', 'reason': '2026-12-09: tail-call target of verified-neighbour 0x1004ed788 (Android 0x1547b7c tail-calls sibling 0x1547c18); function immediately after it, 284B vs Android 344B'},
    '_ZN11LayoutUtils19createBitmapLabelExEiiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEfffffRKN7cocos2d4Vec2Ei': {'ios_va': 0x1004edd54, 'status': 'high', 'reason': '2026-12-09: ordered between createBitmapLabelEx siblings matched by exact size (setBitmapLabelExAnchorPosition 204==204 at 0x1004ede34; the 288/344 string-overload pair at 0x1004edf00/0x1004edfb4)'},
    '_ZN11LayoutUtils21createStringLabelListERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEiS8_PKcRKN7cocos2d7Color3BEiibibi': {'ios_va': 0x1004ee304, 'reason': 'verified 2026-12-09: 252B vs Android 0x15489a8 (256B), same 7-call string/LayoutUtils pattern and tail-call b to the verified (int,...) overload 0x1004ee400, exactly as Android 0x15489a8 tail-calls sibling 0x1548aa8'},
    '_ZN11LayoutUtils37createStringLabelListWithFixWidthSizeEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEffffPKcRKN7cocos2d7Color3BEiiiib': {'ios_va': 0x1004eeedc, 'reason': 'verified 2026-12-09: byte-patch anchor of jp_ui_override store_item_name_fix_width (iOS bl at 0x100424e44 retargeted from 0x1004ee400 to this address, the same substitution the Android patch makes for 0x1549834)'},
    '_ZN14ScrlObjectList11setObjWidthEf': {'ios_va': 0x100468ee0, 'reason': 'verified 2026-12-09: 8B str s0,[x0,#0x30]; ret identical to Android 0x1591a40, inside the byte-identical accessor run headed by touchEnded (mov w8,#1 / strb w8,[x0,#0x58]) 0x100468ed4'},
    '_ZN14ScrlObjectList12setObjHeightEf': {'ios_va': 0x100468ee8, 'reason': 'verified 2026-12-09: 8B str s0,[x0,#0x34]; ret identical to Android 0x1591a48 (same accessor run as setObjWidth)'},
    '_ZN14ScrlObjectList15setListPositionEff': {'ios_va': 0x100468ef0, 'reason': 'verified 2026-12-09: 8B stp s0,s1,[x0,#0x38]; ret identical to Android 0x1591a60 (same accessor run)'},
    '_ZN14ScrlObjectList16setListDispWidthEf': {'ios_va': 0x1004695f8, 'reason': 'verified 2026-12-09: 8B str s0,[x0,#0x40]; ret identical to Android 0x1592218; immediately follows byte-identical getObject 0x1004695e4'},
    '_ZN14ScrlObjectList17setListDispHeightEf': {'ios_va': 0x100469600, 'reason': 'verified 2026-12-09: 8B str s0,[x0,#0x44]; ret identical to Android 0x1592220 (same run)'},
    '_ZN14ScrlObjectList14setPageScrlFlgEb': {'ios_va': 0x100469754, 'reason': 'verified 2026-12-09: 8B strb w1,[x0,#0x60]; ret (Android 0x159251c stores the same #0x60 flag); follows the 88B getNowIndex 0x1004696fc that matches Android 0x15924c4 (88B)'},
    '_ZN14ScrlObjectList8addLayerEi': {'ios_va': 0x100469478, 'reason': 'verified 2026-12-09: 248B (Android 0x1592078 264B) immediately before the byte-identical addObject 0x100469570, same order as Android 0x1592078/0x1592180'},
    '_ZN14ScrlObjectList9addObjectEP10ScrlObject': {'ios_va': 0x100469570, 'reason': 'verified 2026-12-09: 60B == Android 0x1592180 (60B), 2 identical calls, instruction-token ratio 0.93'},
    '_ZN15StringLabelList14getStringWidthEv': {'ios_va': 0x1005d2700, 'status': 'high', 'reason': '2026-12-09: 172B vs Android 0x14c5320 (180B), ordered between getStringHeight (276 vs 284 at 0x1005d25ec) and setOpacity (128 vs 136), anchored by verified setVisible 0x1005d282c at the same relative position'},
    '_ZN16UnitPartyScrlObjC1Eibi': {'ios_va': 0x10066e4dc, 'status': 'high', 'reason': '2026-12-09: first function of the UnitPartyScrlObj block (192B vs Android 232B), followed by verified getUnitUi 0x10066e79c / getBeastUi 0x10066e7b0 (20B) / getObjRect 0x10066e7c4 (24B) / addObject 0x10066e7dc'},
    '_ZN22ParadeUnitPartyScrlObjC1Eibi': {'ios_va': 0x10066e4dc, 'status': 'high', 'reason': '2026-12-09: Android 0x18786b4 is 232B with the same 8 callees as UnitPartyScrlObj::C1 0x16b2400 (already ICF-folded on Android) -> shared iOS address 0x10066e4dc'},
    '_ZN9GameScene18createSpriteButtonEiffiP10GameSpriteS1_S1_S1_': {'ios_va': 0x1000e13bc, 'status': 'high', 'reason': '2026-12-09: 84B == Android 0x1a36740 (84B), inside the GameScene method block, agreed by the feature matcher and the instruction-token scorer'},
    '_ZN9GameScene30createSpriteButtonForBatchNodeEiffiP10GameSpriteS1_S1_S1_t': {'ios_va': 0x1000da7ec, 'status': 'high', 'reason': '2026-12-09: 92B == Android 0x1a2e854 (92B), same 2-call shape'},
    '_ZN9GameScene15setSubHeaderNewENSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE': {'ios_va': 0x100526514, 'status': 'high', 'reason': '2026-12-09: 164B == Android 0x1a2cf04 (164B)'},
    '_ZN9GameScene28loadDispLayoutFromFileLoaderERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEP13CriFileLoader': {'ios_va': 0x1000d8dec, 'status': 'high', 'reason': '2026-12-09: 136B vs Android 0x1a2cc68 (196B); immediately precedes loadLayoutFromFileLoader 0x1000d8e90, same order as Android 0x1a2cc68 -> 0x1a2cd2c'},
    '_ZN9GameScene24loadLayoutFromFileLoaderERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEES8_P13CriFileLoader': {'ios_va': 0x1000d8e90, 'status': 'high', 'reason': '2026-12-09: 148B vs Android 0x1a2cd2c (152B), follows its sibling loadDispLayoutFromFileLoader 0x1000d8dec'},
    '_ZN17UserPartyDeckList9getObjectEi': {'ios_va': 0x100611858, 'status': 'high', 'reason': '2026-12-09: 120B vs Android 0x1d40c20 (68B); tail of the block aligned by addObject 8B==8B (0x100611850), getCount 16B==16B (0x100611924) and removeAllObjects 88B==88B (0x100611934)'},
    '_ZN17UserPartyDeckList16getObjectAtIndexEi': {'ios_va': 0x1006118d0, 'status': 'high', 'reason': '2026-12-09: follows getObject 0x100611858 in the same order as Android 0x1d40c20 -> 0x1d40c64; 44B vs 64B'},
    # CoW screens 1/4 (v0.2.2): verified 2026-12-09 against the Android JP 11.0.0 bodies
    '_ZN11LayoutUtils33createGameSpriteBySpriteFrameNameERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEPN7cocos2d15SpriteBatchNodeEi': {'ios_va': 0x1004ed150, 'reason': 'verified 2026-12-09: LayoutCacheList::shared 0x1008bbbb0 + getObject 0x1008bbe68 + vtable+0x10 getImageFile + verified getX/getY/getWidth/getHeight 0x100457de8..e00 then tail b 0x1004ed1fc, same shape/arg order as Android 0x1547244; between verified siblings 0x1004ecfc8 and 0x1004ed1fc'},
    '_ZN14ScrlObjectListC1Ev': {'ios_va': 0x1004683c0, 'reason': 'verified 2026-12-09: constructor called right after operator new(0xb0) and before verified setListDispWidth 0x1004695f8 inside native ReadyForMissionScene::setScrlList (RFM vtable slot 0x900 = 0x1009720a0), mirroring Android 0x15903fc; earlier matcher candidate 0x100469478 is addLayer'},
    '_ZN9BaseScene13isTouchObjectEiPN7cocos2d5TouchEffffb': {'ios_va': 0x10001b414, 'reason': 'verified 2026-12-09: same (int, Touch*, 4 floats, bool) marshal as Android 0x15e1160 -> Touch location 0x100d44fe0 then BaseScene::isTouchObject(int,Node*,Touch*) 0x10001b2c8'},
    '_ZN17BasePartyInfoList18getObjectWithOrderEi': {'ios_va': 0x100076cbc, 'reason': 'verified 2026-12-09: same list walk as Android 0x1d33428 (ldr [x0,#0x28] -> [x8,#0x30] count -> [x8,#0x10] data) with the order compare inlined through 0x10001e1c0'},
    '_ZNK10MissionMst14getMissionNameEv': {'skip_ios': True, 'reason': 'Android body is add x0,x0,#0x28; ret (returns &std::string, not sret); CoW screen 1 renders the JSON dungeon_name fallback on both platforms'},
    '_ZN11LayoutCache12setImageFileERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE': {'skip_ios': True, 'reason': 'replaced by exvkr_str_assign((char*)lc + 0x38, "") in jp_cow_rfm.inc (iOS getImageFile 0x1001ca79c returns &field +0x38)'},
    '_ZN7cocos2d16SpriteFrameCache23addSpriteFramesWithFileERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE': {'skip_ios': True, 'reason': 'no call site in CoW screens 1-4; sprite sheets load through CriFileLoader + LayoutUtils::getOrCreateSpriteBatchNode'},
    '_ZN7cocos2d6Sprite25createWithSpriteFrameNameERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE': {'skip_ios': True, 'reason': 'no call site in CoW screens 1-4; GameSprite::createWithSpriteFrameName 0x10048c668 is used instead'},
    '_ZN2ss15ResourceManager11getInstanceEv': {'skip_ios': True, 'reason': 'no call site in CoW screens 1-4 (SpriteStudio resolve removed)'},
    '_ZN2ss15ResourceManager7addDataERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEES9_': {'skip_ios': True, 'reason': 'no call site in CoW screens 1-4 (SpriteStudio resolve removed)'},
    '_ZN2ss15ResourceManager7getDataERKNSt6__ndk112basic_stringIcNS1_11char_traitsIcEENS1_9allocatorIcEEEE': {'skip_ios': True, 'reason': 'no call site in CoW screens 1-4 (SpriteStudio resolve removed)'},
    # Release-map conflicts (1113313f) resolved against the iOS binary: these are the addresses that map
    # to the Android body, overriding whatever the feature matcher or the release map claimed.
    '_ZN7cocos2d8Director12replaceSceneEPNS_5SceneE': {'ios_va': 0x100cdaf88, 'reason': 'verified 2026-12-09: 288B body matches Android 0x227a010 (396B) one-to-one: guarded _nextScene [x0,#0x160], virtual calls vtable+0x318/+0x330/+0x340, _scenesStack push at 0x178, history vector 0x190 loop, and the no-running-scene branch ending in the virtual call with w1=1'},
    '_ZN7cocos2d8Director8popSceneEv': {'ios_va': 0x100cdb0a8, 'reason': 'verified 2026-12-09: 84B body pops _scenesStack (0x180/0x178) and calls 0x100d5376c exactly as Android 0x217a19c calls 0x120f1a0; Director field offsets are unshifted on both platforms'},
    '_ZN17UserPartyDeckList6sharedEv': {'ios_va': 0x100611364, 'reason': 'verified 2026-12-09: double-checked lazy singleton (0x1015ed000+0xdd8 then +0xd88, alloc 0x38, ctor 0x100611788) exactly as Android 0x1d403c8 (0x2f4a000+0x150 then +0xb98, alloc 0x38, same ctor order)'},
    '_ZN22ParadePartyCommonScene15getActiveDeckNoEv': {'ios_va': 0x1003a6a84, 'reason': 'verified 2026-12-09: identical body to Android 0x187f560 apart from the scene shift (ldr [x0,#0x558] = 0x5c0-0x68, ldr [x19,#0x554] = 0x5bc-0x68) and the modulo-by-16 codegen variant (and/negs/csneg vs and #0xfffffff0)'},
    # CoW screens 2/3 (v0.2.2): JP ScrlLayer / GameScene / GraphicUtils helpers resolved against the iOS JP binary.
    '_ZN9ScrlLayer7setClipEffff': {'ios_va': 0x100396f24, 'ios_expect': 0xd10143ff, 'reason': 'verified 2026-12-09: 112B vs Android 0x15af128 (152B, canary removed); same sret Vec2 helper (0x10067ea18), same fadd of layer offset [x19,#0x39c]/[x19,#0x3a0] (= Android 0x3e4/0x3e8 - 0x48 as in verified setLayerPosition 0x15ae3c0->0x100396470), same Rect build + store into the clip rect at [x19,#0x41c] (= Android 0x494, the field read by 0x1003969b0 isScrlArea), and it precedes setScrlArea 0x100396f94 in the same order as Android 0x15af128 -> 0x15af1c0'},
    '_ZN9ScrlLayer11setScrlAreaEffff': {'ios_va': 0x100396f94, 'ios_expect': 0xd10143ff, 'reason': 'verified 2026-12-09: 96B vs Android 0x15af1c0 (136B); same sret Vec2 (0x10067ea18) + fsub height + Rect + store into the scroll area at [x19,#0x388] (= Android 0x3d0 - 0x48); the same 0x388 field is written by the initScrlArea twin 0x1003963ac (Android initScrlArea 0x15ae2d4 writes 0x3d0), and the function sits directly after verified setClip 0x100396f24 as Android 0x15af1c0 follows 0x15af128'},
    '_ZN9ScrlLayer9clearClipEv': {'ios_va': 0x100396350, 'ios_expect': 0xd10103ff, 'reason': 'verified 2026-12-09: 92B vs Android 0x15ae254 (128B); calls the verified CommonUtils getWinWidth/getWinHeight 0x10067f378/0x10067f398 (Android 0x112c560/0x111bf90, the same pair ScrlLayer::init uses to reset the clip), builds Rect(0,0,w,h) and stores it into [x19,#0x41c], the clip field setClip writes; it is invoked from the ScrlLayer::init body 0x1003962c4 together with initScrlArea 0x1003963ac'},
    '_ZN9GameScene12setScrollBarEiifffffbb': {'ios_va': 0x1000de6dc, 'ios_expect': 0x6dba2beb, 'reason': 'verified 2026-12-09: 404B vs Android 0x1a331d0 (412B); identical prologue stp d11,d10 and identical argument register map (x1/x2 ints, s0-s4 floats, x3/x4 bools), identical GameLayer shared -> getLayer -> ScrlLayer::getScrollBar 0x100396dc8 chain, vtable+0x830 create sprite, setScrollBar/transform/content-size tail (Android bl 0x10e0800 = iOS bl 0x10046a9ec); immediately precedes removeScrollBar 0x1000de994 as Android 0x1a331d0 precedes 0x1a334a4'},
    '_ZN9GameScene15removeScrollBarEi': {'ios_va': 0x1000de994, 'ios_expect': 0xa9be4ff4, 'reason': 'verified 2026-12-09: 88B == Android 0x1a334a4 (88B); same 5-call shape (GameLayer::shared, getLayer(0), shared, GameLayer::getLayer(tag) 0x1006dbcf0, ScrlLayer::getScrollBar 0x100396dc8 = ldr x0,[x0,#0x380] matching Android getScrollBar 0x15aefdc [x0,#0x3c8]), then vtable+0x4f8 tail branch; follows setScrollBar 0x1000de6dc exactly as Android'},
    '_ZN12GraphicUtils16drawSystemWindowEiffff': {'ios_va': 0x10032bfb4, 'ios_expect': 0xa9bf7bfd, 'reason': 'verified 2026-12-09: 20B wrapper identical to Android 0x1482ba4 (bl SystemWindow::init, tail b SystemWindow::draw); iOS callees 0x1004a4464/0x1004a457c are the SystemWindow pair (init alloc 0x40 + draw 112B == Android SystemWindow::draw 0x1586774 112B), while the sibling wrapper 0x10032bfc8 calls the WideUseFrame pair 0x1006887ac/0x100688d48 (draw 108B == Android WideUseFrame::draw 0x1586394 108B = drawWideUseFrame 0x1482f9c); it follows the 304B drawString 0x10032be84 (== Android 0x1482a74 304B) in the GraphicUtils block'},
    '_ZN9GameScene7setMaskERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEiffffRKN7cocos2d7Color3BEii': {'ios_va': 0x1000d80d8, 'ios_expect': 0xd10283ff, 'reason': 'verified 2026-12-09: 344B vs Android 0x1a2b888 (392B); identical 9-argument map (x1 string, x2 int, s0-s3 floats, x3 Color3B*, x4/x5 ints) and identical two-path body: empty string -> GameLayer::shared + default window name helper 0x1006ddc34 + mask create 0x1006dda6c, non-empty -> inline string copy + same create, Color3B packed with orr lsl #16 instead of Android bfi; it is the last setMask overload, followed by removeMask 0x1000d8264 (20B) and removeMask(string) 0x1000d8278 as Android 0x1a2b888 -> 0x1a2ba10/0x1a2ba24'},
    '_ZN15BitmapLabelUtil18FONT_RESOURCE_PATHE': {'ios_va': 0x1014080b0, 'reason': 'verified 2026-12-09: 82 consecutive const char* entries in __DATA,__const all naming font/* .fnt resources, in the exact order of the Android JP table _ZN15BitmapLabelUtil18FONT_RESOURCE_PATHE 0x2b91300 (656B = 82*8, same first font/unit_num12 and last font/gacha_num28_red_gd_outline); engine code indexes it as adrp 0x101408000 + add #0xb0 + ldr [x8, wN, sxtw #3] at 0x100923220/0x10092339c/0x100922f50 (BMFont label path lookup)'},
    '_ZN9GameScene7setMaskERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEiffffRKN7cocos2d7Color3BEi': {'ios_va': 0x1000d7e10, 'ios_expect': 0x52801685, 'reason': 'verified 2026-12-09: 8B body mov w5,#0xb4; b 0x1000d80d8 byte-for-byte the same forwarder as Android 0x1a2b530 (mov w5,#0xb4; b setMask 9-arg 0x1a2b888), i.e. the 7-argument overload the plan names; sits at the head of the iOS setMask overload cluster 0x1000d7e10/0x1000d7f7c/... that mirrors Android 0x1a2b530/0x1a2b6e4/...'},
    '_ZN9GameScene16slideInSubHeaderEf': {'ios_va': 0x1000dcff8, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): GameLayer::shared->getLayer->vt+0x250 cmp #1 guard, const -43.0f(0xc42c0000), fdiv 6.0f, stack Vec2 sub, tail 0x1000dcf20'},
    '_ZN9GameScene18getSubHeaderButtonEv': {'ios_va': 0x1000e141c, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): ldr x0,[x0,#0x448] -> 0x400 (-0x48); siblings Bg 0x440->0x3f8 / Label 0x450->0x408 fix the assignment'},
    '_ZN9GameScene18setMaskToSubHeaderEb': {'ios_va': 0x1000dd0c8, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): composite of 3 callees 0x1000d6158/0x1000dd100/0x1000dd15c = Android setMaskToSubHeader inline segments (vt 0x888/0x890/0x898, csel 0xff/0x60)'},
    '_ZN9GameScene16slideInWorkLayerEv': {'ios_va': 0x1000d5c24, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): strb [x0,#0x508] -> 0x4a0 (-0x68), GameLayer::shared/getLayer, vt+0x250, loop cmp #0x63'},
    '_ZN9GameScene12updateFooterEv': {'ios_va': 0x1000d5df8, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): ldrb [x19,#0x40d] -> 0x3c5 (-0x48); UIFooter/TextManager calls then sdiv by [x0,#0x38]'},
    '_ZN9GameScene9pushSceneEP9BaseSceneb': {'ios_va': 0x1000d79c4, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): DelayTime::create(0x100cddf0c) + scene push; between verified changeScene 0x1000d795c and setStringLabel 0x1000d7da8'},
    '_ZN9GameScene8popSceneEbb': {'ios_va': 0x1000d7a3c, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): DelayTime::create + release/changeScene; inside verified 0x1000d795c..0x1000d7da8 (gap 0x44c)'},
    '_ZN9GameScene14onSceneVisibleEv': {'ios_va': 0x1000d5f74, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): [0x508]->0x4a0 (-0x68), [0x378]->0x330 (-0x48), loop to 0x63, calls FadeOut::create 0x100cdfbc8 and Sequence::create 0x100cdce50'},
    '_ZN9GameScene16onSceneInvisibleEv': {'ios_va': 0x1000d61d4, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): vt+0x890 x2 -> GameLayer::clear(0x1006dcf80) -> Ref::release; fields -0x68/-0x48'},
    '_ZN9GameScene14touchScrlBeganEPN7cocos2d5TouchEPNS0_5EventEi': {'ios_va': 0x1000de9ec, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): thin 15-insn wrapper: GameLayer::shared then tail with (touch,event,index); Began<Moved<Ended order matches Android'},
    '_ZN9GameScene14touchScrlMovedEPN7cocos2d5TouchEPNS0_5EventEi': {'ios_va': 0x1000dea28, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): getLayer + node move + TextManager; sits between Began 0x1000de9ec and Ended 0x1000deab8 as in Android'},
    '_ZN9GameScene14touchScrlEndedEPN7cocos2d5TouchEPNS0_5EventEi': {'ios_va': 0x1000deab8, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): thin 15-insn wrapper, tail 0x1006dd6a4 vs Began 0x1006dd67c; relative order matches Android'},
    '_ZN9GameScene10removeMaskERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE': {'ios_va': 0x1000d8278, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): GameLayer::shared -> string copy -> GameLayer::removeChild(0x1006ddba4) -> SSO dtor'},
    '_ZN9GameScene12unlockScrollEv': {'ios_va': 0x1000df214, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): 6-insn body identical: bl helper, mov w1,#1, tail call'},
    '_ZN9GameScene13initSubHeaderEv': {'ios_va': 0x1000d6568, 'reason': 'verified 2026-12-09 (vtable slot): Android _ZTV9GameScene slot[242] reloc == _ZN9GameScene13initSubHeaderEv; iOS GameScene vtable (typeinfo 9GameScene 0x10122d4b8, base 0x10122cc10, 277 slots) index 240 (slot-2) == 0x1000d6568; both bodies are a bare ret; slot base proven by verified slot[186]=0x1000dfbb8, slot[215]=0x1000d795c, slot[275]=0x1000e141c'},
    '_ZN9GameScene10touchBeganEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1000d5abc, 'reason': 'verified 2026-12-09 (vtable slot): Android _ZTV9GameScene slot[227] reloc == touchBegan; iOS GameScene vtable index 225 (slot-2) == 0x1000d5abc; both bodies `mov w0,#0; ret`; same alignment as verified slot[186]/slot[215]/slot[275]; neighbour slots 228/229 hold the Moved/Ended entries in Android order'},
    '_ZN9GameScene10touchMovedEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1000d5ac4, 'reason': 'verified 2026-12-09 (vtable slot): Android _ZTV9GameScene slot[228] reloc == touchMoved; iOS GameScene vtable index 226 (slot-2) == 0x1000d5ac4; both bodies `mov w0,#0; ret`; same alignment as verified slot[186]/slot[215]/slot[275]'},
    '_ZN9GameScene10touchEndedEPN7cocos2d5TouchEPNS0_5EventE': {'ios_va': 0x1000d5acc, 'reason': 'verified 2026-12-09 (vtable slot): Android _ZTV9GameScene slot[229] reloc == touchEnded; iOS GameScene vtable index 227 (slot-2) == 0x1000d5acc; both bodies `mov w0,#0; ret`; same alignment as verified slot[186]/slot[215]/slot[275]; following entry 0x1000d5ad4 is a distinct `ret` body'},
    '_ZN9GameLayer5clearEib': {'ios_va': 0x1006dcf80, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): GameLayer::clear: cmp w1,#0xb2 special case, ldr x21,[x8,w19,sxtw #3], bool arg branch'},
    '_ZN9ScrlLayer14getSlideEnableEv': {'ios_va': 0x10039707c, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): ldrb [x0,#0x3ec] -> 0x3a4 (-0x48)'},
    '_ZN15LayoutCacheList6sharedEv': {'ios_va': 0x1008bbbb0, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): singleton guard/obj 0x8d8/0x8a8 delta -0x30 matches Android 0xe10/0xde0; guard_acquire -> ctor -> atexit'},
    '_ZN11LayoutCache7getRectEv': {'ios_va': 0x100457e18, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): 4-insn body identical (ldp s0,s1,[x0,#0x24]; ldp s2,s3,[x0,#0x2c]); isTouchRect calls 0x100457e18'},
    '_ZN11LayoutUtils17createStringLabelEiRKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEffPKcRKN7cocos2d7Color3BEiii': {'ios_va': 0x1004eea44, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): createStringLabel: 7 int + 2 float arg shuffle, Color3B 4B load, string SSO + operator delete'},
    '_ZN11StringLabel12changeStringEPKc': {'ios_va': 0x1005c5bf0, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): string ctor -> vt+0x580 -> dtor -> [0x64c/0x644/0x648] (Android 0x6ac/0x6a4/0x6a8, -0x60)'},
    '_ZN11StringLabel8getWidthEv': {'ios_va': 0x1005c5ca8, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): 9-insn body identical: vt+0x168 blr, ldr s0,[x0], fcvtzs'},
    '_ZN13BitmapLabelEx12updateStringERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEE': {'ios_va': 0x10030778c, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): add #0x548 -> 0x500 (-0x48), SSO copy, __Array::removeAllObjects(0x100d62864), 0xaaab div3 loop'},
    '_ZN13BitmapLabelEx13setUIPositionEff': {'ios_va': 0x1003076ec, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): str s0,[x0,#0x584]->0x53c, s1 0x588->0x540 (-0x48); same helpers and w1=0 relayout call'},
    '_ZN13BitmapLabelEx12getPositionXEv': {'ios_va': 0x100308060, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): ldr s0,[x0,#0x584] -> 0x53c (-0x48); Y at 0x540 keeps X<Y order'},
    '_ZN13BitmapLabelEx12getPositionYEv': {'ios_va': 0x100308068, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): ldr s0,[x0,#0x588] -> 0x540 (-0x48); X at 0x53c'},
    '_ZN13BitmapLabelEx10setOpacityEi': {'ios_va': 0x1003076c0, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): mask w1,#0xff then tail call with w1=0; BitmapLabelEx cluster order preserved'},
    '_ZN12SpriteButton13getBaseSpriteEv': {'ios_va': 0x1000e96e8, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): getBaseSprite: ldr x0,[x0,#0x360] -> 0x308 (-0x58)'},
    '_ZN12SpriteButton8addLayerEv': {'ios_va': 0x1000e8a08, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): addLayer: ldrb [0x328]->0x2e0 (-0x48), [0x390]->0x338 (-0x58), GameLayer::shared'},
    '_ZN10GameSprite12getPositionXEv': {'ios_va': 0x10048c9d8, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): Director::getInstance -> vt+0xb0 -> sret at sp+8, loads sp+8 (x component)'},
    '_ZN10GameSprite12getPositionYEv': {'ios_va': 0x10048ca28, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): same path loads sp+0xc (y component); +0x50 after X as in Android (+0x78)'},
    '_ZN11CommonUtils18getGameContentsTopEv': {'ios_va': 0x10067f4a8, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): struct-return path (obj -> member getter -> struct copy) loading 2nd component; distinct from getWinWidth/Height 0x10067f378/0x10067f398'},
    '_ZN9GameUtils13getTouchPointEPN7cocos2d5TouchE': {'ios_va': 0x1001019ac, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): Touch location (sret) -> GameLayer origin add helper 0x1001019e4; precedes isTouchRect'},
    '_ZN9GameUtils11isTouchRectEPN7cocos2d5TouchEP11LayoutCache': {'ios_va': 0x100101a68, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): calls LayoutCache::getRect(0x100457e18) then 4-way fcmp/b.hi compare helper 0x100101aa4'},
    '_ZN8CriUtils12groupBindCpkEPKc': {'ios_va': 0x100880a70, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): 6-insn body identical, groupBindCpk argument forwarding + tail call'},
    '_ZN7cocos2d4Node9runActionEPNS_6ActionE': {'ios_va': 0x100ceb794, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): Node::runAction: [0x1e8]/[0x1f8] fields, cset w3,eq, vt+0x10 blr'},
    '_ZN7cocos2d9DelayTime6createEf': {'ios_va': 0x100cddf0c, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): alloc 0x60, s8 stored at 0x4c, zeros 0x50/0x54, Ref::autorelease(0x100d537e8)'},
    '_ZN7cocos2d7FadeOut6createEf': {'ios_va': 0x100cdfbc8, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): alloc 0x60, 2 vtable writes (add #0x60), 0x58/0x4c/0x50/0x54/0x56, autorelease; called from item8 onSceneVisible'},
    '_ZN7cocos2d6FadeIn6createEf': {'ios_va': 0x100cdfad8, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): alloc 0x60, same field set without 0x56 strb, 0xff constant, autorelease'},
    '_ZN7cocos2d8Sequence6createEPNS_16FiniteTimeActionEz': {'ios_va': 0x100cdce50, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): variadic: va_list = register save area (x29+0x10) -> core 0x100cdce78; called from onSceneVisible 0x1000d5f74'},
    '_ZN7cocos2d13RepeatForever6createEPNS_14ActionIntervalE': {'ios_va': 0x100cddab8, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): alloc 0x60, Ref ctor arg from GOT, vtable write; order before FadeIn/FadeOut as in Android'},
    '_ZN7cocos2d7__Array16removeAllObjectsEv': {'ios_va': 0x100d62864, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): __Array::removeAllObjects: ldr x0,[x0,#0x30]; tail 0x100d3ca24 (same field 0x30); used by updateString 0x10030778c'},
    '_ZN11UICacheList6sharedEv': {'ios_va': 0x10044a0ec, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): guard/obj 0xae8/0xae0 delta -8 (distinct from LayoutCacheList -0x30); guard_acquire -> ctor -> atexit'},
    '_ZN11UICacheList16removeAllObjectsEv': {'ios_va': 0x10044a1fc, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): UICacheList::removeAllObjects: ldr x0,[x0]; tail 0x100cb81b0 (field 0, vs __Array field 0x30)'},
    '_ZN7cocos2d16SpriteFrameCache18removeSpriteFramesEv': {'ios_va': 0x100d323f4, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): add #0x28 init, walk [0x78], ldr x1,[x20,#8]! unlink idiom identical'},

    'CriFileLoader_getTexture_wrapper (unexported sub_0x15a2794)': {'ios_va': 0x10007bd2c, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): getTexture thunk: ldr x0,[x0]; ldrsb [x1,#0x17](__1 short flag); ldr x2,[x8,#0x30]; br x2; called 0x100398410 with getAnimeImgFile .png'},
    'CriFileLoader_getCsvArray_wrapper (unexported sub_0x15a27c4)': {'ios_va': 0x10007bd5c, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): 8B thunk ldr x0,[x0]; b 0x1000a1864; used at 0x100398444/0x1003984d0 for .csv -> cggWithArray/cgsWithArray'},
    'CriFileLoader_sync_wrapper (unexported sub_0x15a2758)': {'ios_va': 0x10007bcf8, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): 8B thunk ldr x0,[x0]; b PR_OFF_LOADER_SYNC 0x1000a0c94; used 0x1003979c8 right after PR_OFF_MGR_GET in loadFiles'},
    '_ZN13EdgeAnimeList6sharedEv': {'ios_va': 0x1005dd3f4, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): guard 0x10156f618 / obj 0x10156f5e0; ctor 0x1005dd4bc stores vtable 0x101343080 and allocs 0x38 __Array at +0x28; RTTI 0x101343070 = 13EdgeAnimeList'},
    '_ZN13EdgeAnimeList8addAnimeEP9EdgeAnime': {'ios_va': 0x1005dd568, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): 8B ldr x0,[x0,#0x28]; b __Array::addObject 0x100d62704; called 0x100398614/0x100226254 after setZorder'},
    '_ZN13EdgeAnimeList11removeAnimeEP9EdgeAnime': {'ios_va': 0x1005dd658, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): 20B cbz x1; ldr x0,[x0,#0x28]; mov w2,#1; b __Array::removeObject 0x100d62848; 60 call sites; next func 0x1005dd66c'},
    '_ZN13EdgeAnimeList14removeAllAnimeEv': {'ios_va': 0x1005dd5f4, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): walks [x0,#0x28] __Array (+0x30/+0x10) calling 0x100117cac then b __Array::removeAllObjects 0x100d62864; called 0x100398368/0x100225fa8'},
    '_ZN13EdgeAnimeList6actionEf': {'ios_va': 0x1005dd6f4, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): new 0x38 + __Array ctor 0x100d62604 + EdgeAnime::action 0x100118134 + getIsEnable 0x1001185f8 + setIsVisible; exactly 2 callers 0x10001ae74/0x10067127c matching Android'},
    '_ZN12EdgeAnimeCgg12cggWithArrayEPN7cocos2d7__ArrayEb': {'ios_va': 0x100080070, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): new 0x68 + EdgeAnimeCgg ctor 0x10007ff58 + read(__Array*,bool) 0x1000800d0; called 0x100398464/0x1002260a4'},
    '_ZN12EdgeAnimeCgs12cgsWithArrayEPN7cocos2d7__ArrayEb': {'ios_va': 0x10070c01c, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): new 0x78 + EdgeAnimeCgs ctor 0x10070bee0 + read 0x10070c07c; called 0x1003984f0/0x100226130'},
    '_ZN9EdgeAnimeC1Ev': {'ios_va': 0x10011720c, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): 4B C1 stub b 0x1001172a4; body stores vtable 0x101231058, Node ctor 0x100ce8ff4, 2x__Dictionary 0x40 / 2x__Array 0x38, fields = Android 0x15c6298 ctor exact -0x48 shift; called 0x100398478 after new 0x3b0'},
    '_ZN9EdgeAnime10setIsFlipXEb': {'ios_va': 0x100118588, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): strb w1,[x0,#0x308] (Android +0x350, -0x48); flipX/flipY pair confirmed at setCggSprite 0x100117af8; called 0x1003984b0/0x1002260f0'},
    '_ZN9EdgeAnime6addCgsEiP12EdgeAnimeCgsi': {'ios_va': 0x100117814, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): dict [x0,#0x2e0](=0x328-0x48) setObject 0x100cb9194 + setAfterMode 0x10070c284 + release + count 0x100cb8324==1 -> tail setActiveCgs 0x100117210; called 0x100226144'},
    '_ZN9EdgeAnime11setPositionEff': {'ios_va': 0x100118104, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): str s0,[x0,#0x2b0]; str s1,[x0,#0x2b4] (Android 0x2f8/0x2fc, -0x48); vtable addr point 0x101231058 +0xc8 = this; blr at 0x1003985b4'},
    '_ZN9EdgeAnime12setActiveCgsEii': {'ios_va': 0x100117898, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): mov w2,#0; mov w3,#0; b 0x100117210 (3-arg setActiveCgs); called 0x1003985c4/0x100226204; next func 0x1001178a4 existCgs'},
    '_ZN9EdgeAnime8setScaleEf': {'ios_va': 0x10011811c, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): str s0,[x0,#0x2b8]; str s0,[x0,#0x2bc] (Android 0x300/0x304, -0x48); vtable +0x80 = this via addr point 0x101231058; +0x90 = 0x100118128'},
    '_ZN9EdgeAnime9setZorderEi': {'ios_va': 0x100118590, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): ldr/cmp/str w1,[x0,#0x314] + strb #1,[x0,#0x341] (Android 0x35c/0x389, -0x48); called 0x100398608 w1=#0xa; next 0x1001185ac getZorder'},
    '_ZN9EdgeAnime12setIsVisibleEb': {'ios_va': 0x10011771c, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): strb w1,[x0,#0x32c] (Android +0x374, -0x48); ctor 0x100117364 and init set same field to 1; called from EdgeAnimeList::action 0x1005dd768'},
    '_ZTV9EdgeAnime': {'ios_va': 0x101231048, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): vtable at 0x101231048: offtop 0, typeinfo 0x1012315b0 name 9EdgeAnime, addr point 0x101231058 = value stored by ctor; slots +0x80 setScale, +0x90 setScale2, +0xc8 setPosition'},
    '_ZN14CaptureMstList6sharedEv': {'ios_va': 0x1004aade4, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): guard 0x101567e38 / obj 0x101567df0, ctor 0x1004aacc4; RTTI 14CaptureMstList at vtable 0x101308848; called 0x10039836c before getMstListWithMissionId'},
    '_ZN14CaptureMstList23getMstListWithMissionIdEi': {'ios_va': 0x1004ab334, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): std::map at [x0,#0x38] walk with node key +0x20, helper 0x1004ab3d4, returns __Array*; caller 0x100398384 takes first element via [x0,#0x30]/[x8,#0x10] and checks CaptureMst vtable 0x101250708 (same as Android 0x19a3138)'},
    '_ZNK10CaptureMst8getScaleEv': {'ios_va': 0x10002c190, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): ldr w0,[x8,#0x64] with Android identical +0x64; _ZTV10CaptureMst addr point 0x101250708 +0x68 = this; called 0x1003985cc then /100 via 0x51eb851f before vtable+0x80 setScale'},
    '_ZN24MonsterDictionaryMstList6sharedEv': {'ios_va': 0x10099fc54, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): guard 0x10158dad8 / obj 0x10158da88, ctor 0x10099faec; next func 0x10099fcec returns F_MONSTER_DICTIONARY_MST; called 0x1003983e0'},
    '_ZN24MonsterDictionaryMstList25getObjectWithDictionaryIdEi': {'ios_va': 0x10099fce4, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): 8B sxtw x1,w1; b __Dictionary::objectForKey 0x100cb874c; called 0x1003983ec/0x10022602c'},
    '_ZNK20MonsterDictionaryMst15getDictionaryIdEv': {'ios_va': 0x100006764, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): ICF: ldr w0,[x8,#0x24] shared by 350+ vtable slots (ArmsUnitBonusMst +0x20, DiamondMst +0x28, CaptureMst +0x18) i.e. truly folded; used by getAnime*File to build monster_anime_<id>'},
    '_ZNK20MonsterDictionaryMst13getReverseFlgEv': {'ios_va': 0x1000982c0, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): ldrb w8,[x8,#0x88]; uxtb w0,w8 with Android identical +0x88; called 0x1003984a0/0x1002260e0 immediately before setIsFlipX(1)'},
    '_ZN11CommonUtils5splitERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEPKc': {'ios_va': 0x10067de2c, 'reason': "verified 2026-12-09 (blind disasm, independent review + candidates file both agree): zeroes sret vector (3 words) then delegates to 3-arg split 0x10067de78; called 0x1003983c8 with CaptureMst::getBossInfo() and ','"},
    '_ZN11CommonUtils8splitIntERKNSt6__ndk112basic_stringIcNS0_11char_traitsIcEENS0_9allocatorIcEEEEPKc': {'ios_va': 0x10067e220, 'reason': "verified 2026-12-09 (blind disasm, independent review + candidates file both agree): zeroes sret vector<int> then delegates to 3-arg splitInt 0x10067e268; called 0x1003983dc with ':' to parse dict_id:off_x:off_y"},
    '_ZN20ReadyForMissionScene17drawBossAnimationEv': {'ios_va': 0x100398314, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): add x0,x0,#0x10; mov w1,#6; bl getLayerId; [x19,#0x788] (0x7f0-0x68), [x19,#0x548] (0x5b0-0x68); parade_mission_start_boss_img ref at 0x100398510; caller 0x100398194; distinct from Parade (layer 3, [x19,#0x690])'},
    '_ZN20ReadyForMissionScene15getAnimeImgFileEP20MonsterDictionaryMst': {'ios_va': 0x10039f3e0, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): "monster_anime_" ref at 0x10039f408 + getDictionaryId -> IntToString 0x10067cfa8; single caller 0x100398404'},
    '_ZN20ReadyForMissionScene15getAnimeCggFileEP20MonsterDictionaryMst': {'ios_va': 0x10039f4bc, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): "monster_cgg_" ref at 0x10039f4e4; single caller 0x100398438; between Img 0x10039f3e0 and Cgs 0x10039f598'},
    '_ZN20ReadyForMissionScene15getAnimeCgsFileEP20MonsterDictionaryMst': {'ios_va': 0x10039f598, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): "monster_idle_cgs_" ref at 0x10039f5c0; single caller 0x1003984c4'},
    '_ZN26ParadeReadyForMissionScene17drawBossAnimationEv': {'ios_va': 0x100225f58, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): x0=this; mov w1,#3; bl getLayerId; [x19,#0x690] (0x6f8-0x68), [x19,#0x518] (0x580-0x68); parade_mission_start_boss_img ref at 0x100226150; caller tail 0x100225f44'},
    '_ZN26ParadeReadyForMissionScene15getAnimeImgFileEP20MonsterDictionaryMst': {'ios_va': 0x100227ea4, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): "monster_anime_" ref at 0x100227ecc; single caller 0x100226044'},
    '_ZN26ParadeReadyForMissionScene15getAnimeCggFileEP20MonsterDictionaryMst': {'ios_va': 0x100227f80, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): "monster_cgg_" ref at 0x100227fa8; single caller 0x100226078'},
    '_ZN26ParadeReadyForMissionScene15getAnimeCgsFileEP20MonsterDictionaryMst': {'ios_va': 0x10022805c, 'reason': 'verified 2026-12-09 (blind disasm, independent review + candidates file both agree): "monster_idle_cgs_" ref at 0x100228084; single caller 0x100226104'},
}

KNOWN_IOS_OFFSETS = {
    'site:jp_crash_guards.json:crash_guard_party_slot_count': {'ios_va': 0x1009711e4, 'ios_expect': 0xaa0003f4, 'note': 'UnitPartyCommon::updateEvent mov x20, x0 right after blr [vtable+0x8c0] (x19=this, w0=slot count, ScrlObjectList at [x19,#0x510]=EXVKR_SCENE_OFF(0x578))'},
    'site:jp_crash_guards.json:crash_guard_bu_resist_death_equip': {'ios_va': 0x10013e22c, 'ios_expect': 0xd10043ff, 'note': 'EquipItemMst::getStatusResistDeath prologue (sub sp,sp,#0x10); guard NULL x0 before ldrh [x8,#0x16e] at 0x10013e238, shared by getTotal/getEquipStatusResistDeath'},
    'site:jp_crash_guards.json:crash_guard_map_update_player_chip': {'ios_va': 0x100376de4, 'ios_expect': 0xb40008c8, 'note': 'MapManager::updatePlayer cbz x8, #0x100376efc (x19=this, x8=m_mapData); clear x8 when MapChipData* is NULL or OOB'},
    'site:jp_crash_guards.json:crash_guard_map_char_update_anime_chip': {'ios_va': 0x100805afc, 'ios_expect': 0x34fff5f6, 'note': 'MapCharacter::updateAnime cbz w22, #0x1008059b8 (x19=self, x0=m_mapData); clear w22 when MapChipData* is NULL or OOB'},
    'site:jp_crash_guards.json:crash_guard_map_event_update_chip': {'ios_va': 0x10021ffd0, 'ios_expect': 0x34000c00, 'note': 'MapEventData::update cbz w0, #0x100220150 (x19=self); clear w0 when m_mapData or MapChipData* is NULL or OOB'},
    'site:jp_crash_guards.json:crash_guard_unit_detail_lb_name': {
        'ios_va': 0x100692390,
        'ios_expect': 0x39c05c08,
        'note': 'UnitDetailObj::setLayout ldrsb w8, [x0, #0x17] after SkillMstBase::getName (x21=LimitBurstMst*, x0=name); substitute empty std::string when x21 is NULL',
    },
    'site:jp_crash_guards.json:crash_guard_rule_broken_piece': {'ios_va': 0x10086f590, 'ios_expect': 0x910143e8, 'note': 'MissionUtil::isBrokenPieceMission add x8, sp, #0x50 right after bl RuleMstList::getObject (0x10003fe90); guard NULL RuleMst* before RuleMst::getCondInfo'},
    'site:jp_crash_guards.json:crash_guard_rule_static_party': {'ios_va': 0x10086f394, 'ios_expect': 0x52800001, 'note': 'MissionUtil::isStaticPartyMission mov w1, #0 right after bl RuleMstList::getObject (0x10003fe90); guard NULL RuleMst* before RuleMst::getCondInfoParam'},
    'site:jp_crash_guards.json:crash_guard_rule_type_mission': {'ios_va': 0x10086de48, 'ios_expect': 0x97de6241, 'note': 'MissionUtil::getRuleTypeByMission bl RuleMst::getRuleType (0x10000674c) right after bl RuleMstList::getObject (0x10003fe90); guard NULL RuleMst*'},
    'site:jp_crash_guards.json:crash_guard_rule_type_cond': {'ios_va': 0x10086ef58, 'ios_expect': 0x97de5dfd, 'note': 'MissionUtil::getRuleTypeCondList bl RuleMst::getRuleType (0x10000674c) right after bl RuleMstList::getObject (0x10003fe90); guard NULL RuleMst*'},
    'site:jp_crash_guards.json:crash_guard_bu_auto_skill_bind': {'ios_va': 0x100554160, 'ios_expect': 0xaa1403e0, 'note': 'BattleUnit::autoSkill mov x0, x20 right after bl BattleUtils::setSkillParams(x20=skill, x21=mst, x19=unit); bind [x19,#0x318]'},
    'site:jp_crash_guards.json:crash_guard_bu_nvx_skill_bind': {'ios_va': 0x100562a20, 'ios_expect': 0xaa1403e0, 'note': 'BattleUnit::nvxSkill mov x0, x20 right after bl BattleUtils::setSkillParams(x20=skill, x21=mst, x19=unit); bind [x19,#0x318]'},
    'site:jp_crash_guards.json:crash_guard_shop_exchange_currency_item': {'ios_va': 0x1006fe058, 'ios_expect': 0xf9400008, 'note': 'ShopExchangeItemListScene::updateCurrencyItem ldr x8, [x0] after GameUtils::getItemMst (0x1000ebe30); skip to 0x1006fe11c when x0 is NULL'},
    'site:jp_crash_guards.json:crash_guard_shop_exchange_currency_layout': {'ios_va': 0x1006fd6e4, 'ios_expect': 0xf9400008, 'note': 'ShopExchangeItemListScene::setCurrencyItemLayout ldr x8, [x0] after GameUtils::getItemMst (0x1000ebe30); skip to 0x1006fd7a8 when x0 is NULL'},
    'site:jp_crash_guards.json:crash_guard_ss_cell_add_texture': {'ios_va': 0x1007963e4, 'ios_expect': 0x91010260, 'note': 'ss::CellCache::addTexture add x0,x19,#0x40 at converge after texture lookup (mov x20,x0 at 0x1007963b8, cbnz to here); x20 holds TextureCache result, substitute 1x1 dummy when NULL before vector push/retain (Android site 0x15c2634 str x20,[sp,#8])'},
    'site:jp_crash_guards.json:crash_guard_battle_bg_effect_tex': {'ios_va': 0x1001bdad0, 'ios_expect': 0xb40002e9, 'note': 'MissionBattleManager::setBackGround iOS 0x1001bd968 cbz x9 on BattleBgMst +0x48 effect string length before mov x0,x22 (x22=texture lookup at 0x1001bda04) bl Texture2D::getContentSize 0x1001bdadc; force x9=0 when x22 NULL to skip effect branch (Android site 0x1434348 cbz x9,#0x14343e0)'},
    'site:jp_crash_guards.json:crash_guard_battle_bg_set_tex': {'ios_va': 0x10023d72c, 'ios_expect': 0xaa0003f6, 'note': 'BattleBgUtil::setBattleBg iOS 0x10023d6bc mov x22,x0 right after texture lookup bl 0x10007bd2c at 0x10023d728; substitute 1x1 dummy in x0 before displaced mov when NULL so getContentSize at 0x10023d774 (mov x0,x22 at 0x10023d770) and setBattleBgSprite call at 0x10023d748 never see NULL (Android site 0x1446c20 mov x22,x0)'},
    'site:jp_offline.json:offline_builtin_acb': {'ios_va': 0x100e33f84, 'ios_expect': 0xa9ba6ffc, 'note': 'criAtomExAcb_LoadAcbData prologue stp x28,x27,[sp,#-0x60]! (no 4B thunk on iOS)'},
    'site:jp_offline.json:offline_gate_tap': {'ios_va': 0x1002c5d74, 'ios_expect': 0x6b15001f, 'note': 'cmp w0, w21 (touched=x0, RM=x21); equal selects 13000 before Tower 20000'},
    'site:jp_gate_lock.json:gate_lock_force_check': {'ios_va': 0x1002c5bc4, 'ios_expect': 0x34000d40, 'note': 'GateScene::touchEnded cbz w0, #0x1002c5d6c after AreaMst::haveMoveDestination 0x1002c5bc0 (x20=AreaMst*); force w0=1 for a locked area id'},
    'site:jp_offline.json:offline_seal_tap': {'ios_va': 0x1008b03c8, 'ios_expect': 0x6b15001f, 'note': 'cmp w0, w21'},
    'patch:jp_offline.json:define_mst_recover_time_arms_orb_180s': {'ios_va': 0x10062b278, 'ios_expect': 0x940a2d38, 'ios_word': 0x52801680, 'note': 'bl atoi -> mov w0, #180'},
    'site:jp_offline.json:offline_gacha_ticket_multi_label': {'ios_va': 0x1005b80dc, 'ios_expect': 0x9400074a, 'note': 'bl ParamList::setValue'},
    'patch:jp_profile_hangul.json:profile_hangul_lead_max': {'ios_va': 0x1003c7e14, 'ios_expect': 0x7100195f, 'ios_word': 0x7100295f, 'note': 'cmp w10, #6 -> cmp w10, #10'},
    'patch:jp_offline.json:offline_gacha_ticket_multi_enable': {'ios_va': 0x1005b7880, 'ios_expect': 0x97f341f3, 'ios_word': 0x52800020, 'note': 'bl isTicketOnlyGacha -> mov w0, #1 in GachaTicketConfirmScene::setLayout'},
    'c:jp_stepup_tab.c:OFF_TICKET_SET_LAYOUT_RET': {'ios_va': 0x1005b7884, 'ios_expect': 0xaa0003f7, 'note': 'mov x23, x0 immediately after bl isTicketOnlyGacha'},
    'c:jp_offline_gacha.c:OFF_REMATCH_RET': {'ios_va': 0x100712848, 'ios_expect': 0x34002640, 'note': 'cbz w0, #0x100712d10 (+0x328 in ResultBaseScene::setRematchBtn)'},
    'site:jp_event_menu.json:evt_broken_piece': {'ios_va': 0x1002c3810, 'ios_expect': 0x34000a00, 'note': 'cbz w0, #0x1002c3950 right after bl MissionUtil::isBrokenPieceMission (0x10086f4b0) in GateScene::setLayoutList'},
    'site:jp_event_menu.json:evt_subtab_lbl0': {'ios_va': 0x1002c6770, 'ios_expect': 0xd103c3a0, 'note': 'sub x0, x29, #0xf0 right after loading GATE_TAB_NAME_2_SUB_TAB_1 into x1 in GateScene::setLayoutSubTab'},
    'site:jp_event_menu.json:evt_subtab_lbl1': {'ios_va': 0x1002c69f4, 'ios_expect': 0x910403e0, 'note': 'add x0, sp, #0x100 right after loading GATE_TAB_NAME_2_SUB_TAB_2 into x1 in GateScene::setLayoutSubTab'},
    'site:jp_event_menu.json:evt_subtab_lbl2': {'ios_va': 0x1002c6a40, 'ios_expect': 0x910343e0, 'note': 'add x0, sp, #0xd0 right after loading GATE_TAB_NAME_2_SUB_TAB_3 into x1 in GateScene::setLayoutSubTab'},
    'site:jp_event_menu.json:evt_subtab_lbl3': {'ios_va': 0x1002c6a8c, 'ios_expect': 0x910283e0, 'note': 'add x0, sp, #0xa0 right after loading GATE_TAB_NAME_2_SUB_TAB_4 into x1 in GateScene::setLayoutSubTab'},
    'site:jp_event_menu.json:evt_subtab_lbl4': {'ios_va': 0x1002c6ad8, 'ios_expect': 0x9101c3e0, 'note': 'add x0, sp, #0x70 right after loading GATE_TAB_NAME_2_SUB_TAB_5 into x1 in GateScene::setLayoutSubTab'},
    'patch:jp_event_menu.json:gate_set_event_type_subtabs': {'ios_va': 0x1002c2154, 'ios_expect': [0x51001a69, 0x7100153f, 0x54000062, 0x5280002a, 0x14000005, 0x51002e69, 0x7100053f, 0x540000a8, 0x5280004a], 'ios_word': [0x51002e69, 0x7100b13f, 0x54000148, 0x5280014b, 0x1acb092a, 0x1b0ba549, 0x7100113f, 0x540000a8, 0xd503201f], 'note': 'GateScene::setEventType wire in 11..55 & (wire-11)%10<=4 -> main=(wire-11)/10, sub=(wire-11)%10'},
    'patch:jp_event_menu.json:gate_list_all_subtabs': {'ios_va': 0x1002c312c, 'ios_expect': [0x540000c8], 'ios_word': [0xd503201f], 'note': 'GateScene::setLayoutList b.hi #0x1002c3144 -> nop so all 5 main tabs render the sub-tab bar and reserve 70px'},
    'patch:jp_event_menu.json:gate_list_wire_formula': {'ios_va': 0x1002c3280, 'ios_expect': [0x7100051f, 0x540000a1, 0xd0009948, 0xb9493908, 0x11001908, 0x14000008], 'ios_word': [0xd0009949, 0xb9493929, 0x11002d29, 0x0b080529, 0x0b080d28, 0x14000008], 'note': 'GateScene::setLayoutList wire = 11 + 10*main + sub (11..55)'},
    'patch:jp_event_menu.json:gate_subtab_dispatch': {'ios_va': 0x1002c6434, 'ios_expect': [0x7100091f], 'ios_word': [0x14000004], 'note': 'GateScene::setLayoutSubTab cmp w8,#2 -> b #0x1002c6444 (native 5-subtab branch)'},
    'patch:jp_event_menu.json:sp_challenge_5th_tab_list': {'ios_va': 0x1002ee534, 'ios_expect': 0x7100111f, 'ios_word': 0x7100151f, 'note': 'SpChallengeTopScene::touchEnded cmp w8,#4 -> cmp w8,#5 so 5th tab (캐릭터) opens SpChallengeListScene without empty Moogle banner'},
    'site:jp_stepup_tab.json:stepup_right_btn': {'ios_va': 0x10084c178, 'ios_expect': 0x910023e0, 'note': 'add x0, sp, #8 right after loading gacha_pay_summon_left_btn into x1 in GachaPayDetailScene::setLayout'},
    'c:jp_stepup_tab.c:OFF_PAY_LIST_TICKET_RET': {'ios_va': 0x10008dd28, 'ios_expect': 0x34002220, 'note': 'return address after bl GachaMst::isPayType in GachaTopScene::setListLayout pay ticket box'},
    'c:jp_stepup_tab.c:OFF_FREE_LIST_TICKET_RET': {'ios_va': 0x10008e174, 'ios_expect': 0x340058c0, 'note': 'return address after bl GachaMst::isFreeType in GachaTopScene::setListLayout free ticket box'},
    'c:jp_stepup_tab.c:OFF_LIST_BADGE_RET': {'ios_va': 0x10008ec94, 'ios_expect': 0x340016c0, 'note': 'return address after bl GachaMst::isExchangeType in GachaTopScene::setListLayout badge block'},
    'site:jp_talk_wrap.json:talk_wrap_advance': {'ios_va': 0x1004c4994, 'ios_expect': 0x1e2c296b, 'note': 'fadd s11, s11, s12 in TagString::parse'},
    'site:jp_talk_depth.json:talk_script_depth_1': {'ios_va': 0x1005c6d98, 'ios_expect': 0xd10343ff, 'note': 'MapScriptManager::initialize'},
    'site:jp_talk_depth.json:talk_script_depth_2': {'ios_va': 0x1005c72e0, 'ios_expect': 0xd104c3ff, 'note': 'MapScriptManager::initializeForStorySummary'},
    'site:jp_talk_wrap.json:talk_item_name_pre': {'ios_va': 0x1008b74b4, 'ios_expect': 0x52800027, 'note': 'mov w7, #1 right before bl LayoutUtils::createStringLabelList(x1=sp+0x28 itemName, s2=162.0f, w5=18) in ItemFrameBase::setFrameLayout (fixes iOS v0.1.18-hotfix4 SIGSEGV exvkr+0x4324)'},
    'site:jp_talk_depth.json:talk_script_depth_3': {'ios_va': 0x1005c7888, 'ios_expect': 0xd10343ff, 'note': 'MapScriptManager::createShowTextListForStorySummary'},
    'site:jp_talk_depth.json:talk_script_depth_4': {'ios_va': 0x1005c7c9c, 'ios_expect': 0xd10283ff, 'note': 'MapScriptManager::initializeChoice'},
    'site:jp_talk_depth.json:talk_script_depth_5': {'ios_va': 0x1005c7f90, 'ios_expect': 0xa9be4ff4, 'note': 'MapScriptManager::proc prologue stp x20,x19,[sp,#-0x20]!'},
    'site:jp_talk_depth.json:talk_script_depth_6': {'ios_va': 0x1005c8f0c, 'ios_expect': 0xd10483ff, 'note': 'MapScriptManager::procChoice'},
    'site:jp_talk_depth.json:talk_script_depth_7': {'ios_va': 0x1005c946c, 'ios_expect': 0xd103c3ff, 'note': 'MapScriptManager::changeText'},
    'site:jp_talk_depth.json:talk_script_depth_8': {'ios_va': 0x1005c9bc8, 'ios_expect': 0xd10303ff, 'note': 'MapScriptManager::remakeSummaryForNextPage'},
    'site:jp_talk_depth.json:talk_script_depth_9': {'ios_va': 0x1001b3468, 'ios_expect': 0xd10303ff, 'note': 'BattleScene::setTalkWindow'},
    'site:jp_talk_depth.json:talk_script_depth_10': {'ios_va': 0x100300e84, 'ios_expect': 0xd10203ff, 'note': 'StoreMessageWindow::initialize'},
    'site:jp_talk_depth.json:talk_script_depth_11': {'ios_va': 0x1003011b8, 'ios_expect': 0xd10143ff, 'note': 'StoreMessageWindow::changeString'},
    'site:jp_talk_wrap.json:talk_repeat_ret_a': {'ios_va': 0x10069faac, 'ios_expect': 0xf903c260, 'note': 'MenuSettingScene::setLayout createSLL return site str x0,[x19,#0x780]'},
    'site:jp_talk_wrap.json:talk_repeat_ret_b': {'ios_va': 0x100016f28, 'ios_expect': 0xf902b260, 'note': 'UnitOptionTopScene::setLayout createSLL return site str x0,[x19,#0x560]'},
    'site:jp_label_marquee.json:marquee_create': {'ios_va': 0x1004ee400, 'ios_expect': 0xd10283ff, 'note': 'LayoutUtils::createStringLabelList 4f entry'},
    'site:jp_label_marquee.json:marquee_fixsize1': {'ios_va': 0x1004eec28, 'ios_expect': 0xd10143ff, 'note': 'LayoutUtils::createStringLabelListWithFixSize entry (fontSize in x5)'},
    'site:jp_label_marquee.json:marquee_revised_lines': {'ios_va': 0x1004ee590, 'ios_expect': 0xd10343ff, 'note': 'LayoutUtils::getRevisedLinesLabel entry'},
    'site:jp_label_marquee.json:marquee_revised_width': {'ios_va': 0x1004ef014, 'ios_expect': 0xd10343ff, 'note': 'LayoutUtils::getRevisedWidthSizeLabel entry'},
    'site:jp_label_marquee.json:marquee_revised_size': {'ios_va': 0x1004eeca0, 'ios_expect': 0xd10343ff, 'note': 'LayoutUtils::getRevisedSizeLabel entry'},
    'site:jp_label_marquee.json:marquee_single_line': {'ios_va': 0x1004ef234, 'ios_expect': 0xd10203ff, 'note': 'LayoutUtils::createStringLabelListSingleLine entry'},
    'site:jp_label_marquee.json:marquee_draw2': {'ios_va': 0x10032be84, 'ios_expect': 0x6dba23e9, 'note': 'GraphicUtils::drawString 2f entry'},
    'site:jp_label_marquee.json:marquee_init_string': {'ios_va': 0x10032bb10, 'ios_expect': 0x6db82beb, 'note': 'GraphicUtils::initString 4f entry'},
    'site:jp_label_marquee.json:marquee_init_color': {'ios_va': 0x10032bc94, 'ios_expect': 0x6db82beb, 'note': 'GraphicUtils::initStringColorBaseOnly entry'},
    'site:jp_label_marquee.json:marquee_change_string': {'ios_va': 0x1005d2030, 'ios_expect': 0x6dbb23e9, 'note': 'StringLabelList::changeString entry'},
    'site:jp_label_marquee.json:marquee_dtor': {'ios_va': 0x1005d1d8c, 'ios_expect': 0xa9be4ff4, 'note': 'StringLabelList::~StringLabelList D2Ev entry'},
    'site:jp_label_marquee.json:marquee_slide_a': {'ios_va': 0x1000fb3dc, 'ios_expect': 0xd10243ff, 'note': 'GameUtils::setSlideStringLabelList entry 1'},
    'site:jp_label_marquee.json:marquee_slide_b': {'ios_va': 0x1000fb5d8, 'ios_expect': 0xd10243ff, 'note': 'GameUtils::setSlideStringLabelList entry 2'},
    'site:jp_label_marquee.json:marquee_set_position': {'ios_va': 0x1005d251c, 'ios_expect': 0x6dbb2beb, 'note': 'StringLabelList::setPosition(float,float) entry (vptr+0xc8)'},
    'site:jp_talk_wrap.json:talk_set_tag_str': {'ios_va': 0x1004c5b3c, 'ios_expect': 0x9100a000, 'note': 'TagString::setTagStr add x0,x0,#0x28 before b std::string::operator='},
    'c:jp_talk_wrap.c:TW_OFF_CALLER_REPEAT_A': {'ios_va': 0x10069faac, 'ios_expect': 0xf903c260, 'note': 'MenuSettingScene::setLayout createSLL return site'},
    'c:jp_talk_wrap.c:TW_OFF_CALLER_REPEAT_B': {'ios_va': 0x100016f28, 'ios_expect': 0xf902b260, 'note': 'UnitOptionTopScene::setLayout createSLL return site'},
    'patch:jp_lb_index.json:lb_index_read_mov_w2': {'ios_va': 0x1004c325c, 'ios_expect': 0x52800042, 'ios_word': 0x52800082, 'note': 'LimitBurstLvMst index reader mov w2,#2 -> #4'},
    'patch:jp_lb_index.json:lb_index_read_str_count': {'ios_va': 0x1004c3250, 'ios_expect': [0x79005fff, 0x9100bbe1], 'ios_word': [0xb9002fff, 0x9100b3e1], 'note': 'strh wzr,[sp,#0x2e]; add x1,sp,#0x2e -> str wzr,[sp,#0x2c]; add x1,sp,#0x2c'},
    'patch:jp_lb_index.json:lb_index_read_cmp_x8': {'ios_va': 0x1004c3270, 'ios_expect': 0xf100091f, 'ios_word': 0xf100111f, 'note': 'cmp x8,#2 -> cmp x8,#4'},
    'patch:jp_lb_index.json:lb_index_read_ldr_count': {'ios_va': 0x1004c3278, 'ios_expect': 0x79405fe8, 'ios_word': 0xb9402fe8, 'note': 'ldrh w8,[sp,#0x2e] -> ldr w8,[sp,#0x2c]'},
    'patch:jp_lb_index.json:lb_index_check_ldr_count': {'ios_va': 0x1004c3320, 'ios_expect': 0x79405fe8, 'ios_word': 0xb9402fe8, 'note': 'trailer check ldrh w8,[sp,#0x2e] -> ldr w8,[sp,#0x2c]'},
    'patch:jp_lb_index.json:lb_index_check_cmp_count': {'ios_va': 0x1004c3324, 'ios_expect': 0x6b0802ff, 'ios_word': 0x6b0802ff, 'note': 'cmp w23,w8 is already 32-bit on iOS'},
    'patch:jp_lb_index.json:lb_index_write_mov_w2': {'ios_va': 0x1004c3380, 'ios_expect': 0x52800042, 'ios_word': 0x52800082, 'note': 'LimitBurstLvMst index writer mov w2,#2 -> #4'},
    'patch:jp_lb_index.json:lb_index_write_str_count': {'ios_va': 0x1004c3374, 'ios_expect': [0x79001fe8, 0x91003be1], 'ios_word': [0xb9000fe8, 0x910033e1], 'note': 'strh w8,[sp,#0xe]; add x1,sp,#0xe -> str w8,[sp,#0xc]; add x1,sp,#0xc'},
    'patch:jp_qol.json:qol_gacha_autodemo_no_bs_push': {'ios_va': 0x100854c90, 'ios_expect': 0x34001b68, 'ios_word': 0xd503201f, 'note': 'GachaPayDetailScene::changeUnitAnimation cbz w8,#0x100854ffc -> nop (skip auto-demo BS push)'},
    'patch:jp_qol.json:qol_gacha_autodemo_no_bs_return_push': {'ios_va': 0x100855240, 'ios_expect': 0x36001240, 'ios_word': 0xd503201f, 'note': 'GachaPayDetailScene::changeUnitAnimation tbz w0,#0,#0x100855488 -> nop (skip auto-demo BS return push)'},
    'patch:jp_ui_override.json:store_item_name_w7_zero': {'ios_va': 0x100424e40, 'ios_expect': 0x52800027, 'ios_word': 0x2a1f03e7, 'note': 'AbstractStoreScene::setListLayout mov w7,#1 -> mov w7,wzr (before bl createStringLabelList)'},
    'patch:jp_ui_override.json:store_item_name_fix_width': {'ios_va': 0x100424e44, 'ios_expect': 0x9403256f, 'ios_word': 0x94032826, 'note': 'AbstractStoreScene::setListLayout bl createStringLabelList (0x1004ee400) -> bl createStringLabelListWithFixWidthSize (0x1004eeedc)'},
    'patch:jp_survival.json:gate_survival_tile_skip': {'ios_va': 0x1002c34c4, 'ios_expect': [0x36000068], 'ios_word': [0x14000003], 'note': 'GateScene::setLayoutList tbz w8,#0,#0x1002c34d0 -> b #0x1002c34d0 so every survival area keeps its tile'},
    'patch:jp_survival.json:gate_survival_tap_area_always': {'ios_va': 0x1002c5ef0, 'ios_expect': [0x9a800294], 'ios_word': [0xd503201f], 'note': 'GateScene::touchEnded csel x20,x20,x0,eq (banner area wins) -> nop so the tapped tile AreaMst always survives'},
    'patch:jp_survival.json:tower_lap_keep_deck': {'ios_va': 0x100366974, 'ios_expect': 0x97fe2e66, 'ios_word': 0xd503201f, 'note': 'SurvivalResultTowerConquestEffectScene::updateEvent bl SurvivalUtil::removePartyDeck (0x1002f230c) at 0x100366974 -> nop so the tower deck survives the lap (Android site 0x1c432e8)'},
    'patch:jp_survival.json:date_weekday_kanji': {'ios_va': 0x1010a2fae, 'ios_expect': [0x20003d, 0xa597e6, 0x889ce6, 0xab81e7, 0xb4b0e6, 0xa89ce6, 0x9187e9, 0x9f9ce5], 'ios_word': [0x20003d, 0xbc9dec, 0x949bec, 0x9499ed, 0x9888ec, 0xa9aaeb, 0x88b8ea, 0xa086ed], 'note': 'GateUtil::getDateTime weekday table 日月火水木金土 -> 일월화수목금토'},
    'patch:jp_survival.json:date_year_month_kanji': {'ios_va': 0x1010e4c10, 'ios_expect': [0xb9e5004d, 0xe60020b4, 0x20889c], 'ios_word': [0x85eb004d, 0xec002084, 0x20949b], 'note': 'GateUtil::getDateTime 年 / 月 -> 년 / 월'},
    'patch:jp_cow_shop.json:cow_shop_hide_lapis_shadow': {'ios_va': 0x10065e2e4, 'ios_expect': 0x97f3353a, 'ios_word': 0xd503201f, 'note': 'ShopTopScene::setLayout bl GraphicUtils::fillRect on btn_shop1 shadow -> nop'},
    'patch:jp_cow_shop.json:cow_shop_allow_type7': {'ios_va': 0x1000066dc, 'ios_expect': 0x7100091f, 'ios_word': 0x71000d1f, 'note': 'NVShopItemListScene::checkDispLineUp allow shopType 4..7 (cmp w8, #3)'},
    'patch:jp_monthly_pass_icon.json:monthly_pass_open_webview': {'ios_va': 0x1000d6a64, 'ios_expect': [0xd101c3ff, 0xa9054ff4], 'ios_word': [0x5284e0e1, 0x1417cc5a], 'note': 'monthly pass open webview patch (GameScene::pushEndOfMonthlyPass prologue, iOS beta words in ios_word)'},
}

KNOWN_IOS_OFFSET_SKIPS = {
    'site:jp_qol.json:qol_vc_max_frame':
        'Android-only VisionCardUtils::getMaxFrameCnt site (0x14792a0); iOS native frame limit is raised via the shared GameUtils::getLimitFrameCnt kind 27 branch (6000) instead - no unverified iOS address registered',
    'site:jp_qol.json:qol_vc_limit_frame':
        'Android-only VisionCardUtils::getLimitFrameCnt site (0x14792e8); iOS native frame limit is raised via the shared GameUtils::getLimitFrameCnt kind 27 branch (6000) instead - no unverified iOS address registered',
    'site:jp_crash_guards.json:crash_guard_node_on_enter':
        'Android arm64 only: cocos2d::Node::onEnter entry 0x2123924 (onEnter child slot +0x320); '
        'no verified iOS address/layout was mapped, so the guard is intentionally not installed on iOS',
    'site:jp_label_marquee.json:marquee_fixsize2':
        'iOS WithFixSize_2 tail-calls WithFixSize_1; internal bl site is Android-only',
    'site:jp_crash_guards.json:crash_guard_bu_resist_death_total':
        'iOS BattleUnit::getTotalStatusResistDeath (0x100581974) delegates to getEquipStatusResistDeath '
        '(0x1005819bc); both read the +0x16e equip-mst resist through the single EquipItemMst::getStatusResistDeath '
        'accessor (0x10013e22c) guarded by crash_guard_bu_resist_death_equip',
}

RELEASE_BASELINE_REV = '1113313f'
RELEASE_BASELINE_MAP = 'build/ios/ios_addr_map.json'
RELEASE_PRESERVED_STATUSES = frozenset(('verified', 'high', 'low', 'medium', 'skip_ios', 'android_only'))
RELEASE_EMIT_EXCLUDED_STATUSES = frozenset(('skip_ios', 'android_only'))
RELEASE_EMIT_STATUSES = frozenset(('verified', 'high'))
RELEASE_EMIT_OPT_IN = frozenset()
RELEASE_MATCHER_ONLY_KEYS = ('alternatives', 'evidence', 'top_score', 'a_size', 'ios_size')
STATUS_RANK = {'verified': 4, 'high': 3, 'medium': 2, 'low': 1, 'missing': 0}



def load_android_elf():
    raw = ANDROID_SO.read_bytes()
    with ANDROID_SO.open('rb') as f:
        elf = ELFFile(f)
        dynsym = {}
        addr_to_syms = defaultdict(list)
        sym_names = []
        sym_vals = []
        for sym in elf.get_section_by_name('.dynsym').iter_symbols():
            sym_names.append(sym.name)
            sym_vals.append(sym['st_value'])
            if sym['st_value']:
                dynsym[sym.name] = sym['st_value']
                addr_to_syms[sym['st_value']].append(sym.name)
        segs = [
            (seg['p_vaddr'], seg['p_vaddr'] + seg['p_filesz'], seg['p_offset'])
            for seg in elf.iter_segments()
            if seg['p_type'] == 'PT_LOAD'
        ]
        rela_data = elf.get_section_by_name('.rela.dyn').data()
        vt_relocs = {}
        for o in range(0, len(rela_data), 24):
            roff, rinfo, radd = struct.unpack_from('<QQq', rela_data, o)
            rt = rinfo & 0xffffffff
            sidx = rinfo >> 32
            if rt == 257 and sidx < len(sym_names):
                vt_relocs[roff] = (sym_names[sidx], sym_vals[sidx] + radd)
            elif rt == 1027:
                vt_relocs[roff] = ('<rel>', radd)
    return raw, segs, dynsym, addr_to_syms, vt_relocs


def elf_va_to_off(segs, va):
    for s, e, off in segs:
        if s <= va < e:
            return off + (va - s)
    return None


def load_ios_macho():
    raw = IOS_BIN.read_bytes()
    ncmds, _ = struct.unpack_from('<II', raw, 16)
    symoff = nsyms = stroff = strsize = 0
    indirectsymoff = 0
    text_segs = []
    sections = {}
    off = 32
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from('<II', raw, off)
        if cmd == 0x2:
            symoff, nsyms, stroff, strsize = struct.unpack_from('<IIII', raw, off + 8)
        elif cmd == 0xb:
            indirectsymoff = struct.unpack_from('<I', raw, off + 56)[0]
        elif cmd == 0x19:
            segname = raw[off + 8:off + 24].rstrip(b'\x00').decode('latin-1')
            vmaddr, vmsize, fileoff, filesize, _, _, nsects, _ = struct.unpack_from('<QQQQIIII', raw, off + 24)
            text_segs.append((segname, vmaddr, vmaddr + filesize, fileoff))
            soff = off + 72
            for _ in range(nsects):
                sname = raw[soff:soff + 16].rstrip(b'\x00').decode('latin-1')
                saddr, ssize, sfileoff, align, reloff, nreloc, flags, res1, res2, res3 = \
                    struct.unpack_from('<QQIIIIIIII', raw, soff + 32)
                sections[(segname, sname)] = {
                    'addr': saddr, 'size': ssize, 'fileoff': sfileoff,
                    'res1': res1, 'res2': res2,
                }
                soff += 80
        off += cmdsize

    strtab = raw[stroff:stroff + strsize]
    def sym_name(idx):
        if idx >= nsyms:
            return ''
        n_strx = struct.unpack_from('<I', raw, symoff + idx * 16)[0]
        e = strtab.find(b'\0', n_strx)
        return strtab[n_strx:e].decode('utf-8', 'replace')

    stubs = {}
    st = sections.get(('__TEXT', '__stubs'))
    if st and st['res2']:
        count = st['size'] // st['res2']
        for i in range(count):
            sidx = struct.unpack_from('<I', raw, indirectsymoff + (st['res1'] + i) * 4)[0]
            stubs[st['addr'] + i * st['res2']] = sym_name(sidx)

    return raw, text_segs, sections, stubs


def ios_va_to_off(segs, va):
    for _, s, e, off in segs:
        if s <= va < e:
            return off + (va - s)
    return None


def norm_ext(name):
    n = name
    if '::' in n:
        _, tail = n.rsplit('::', 1)
        if not tail.startswith('_Z') and not tail.startswith('__Z'):
            n = tail
    if n.startswith('__Z'):
        n = n[1:]
    elif not n.startswith('_Z') and n.startswith('_'):
        n = n[1:]
    n = n.replace('6__ndk1', '3__1')
    return n



def load_jsonl(path):
    funcs = {}
    meta = {}
    with path.open('r', encoding='utf-8', errors='replace') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            if line.startswith('{"__meta__"'):
                for kv in line.strip('{}').split(','):
                    if ':' in kv:
                        k, v = kv.split(':', 1)
                        meta[k.strip('"')] = v.strip('"')
                continue
            try:
                d = json.loads(line)
            except Exception:
                continue
            if d.get('__meta__'):
                continue
            a = int(d['a'], 16)
            d['addr'] = a
            d['s'] = int(d.get('s', 0))
            d['b'] = int(d.get('b', 0))
            d['th'] = int(d.get('th', 0))
            d['c'] = [int(x, 16) for x in d.get('c', [])]
            d['st'] = [s for s in d.get('st', []) if s]
            d['x'] = [s for s in d.get('x', []) if s]
            d['k'] = [s for s in d.get('k', [])]
            funcs[a] = d
    return funcs, meta


def prepare_graphs(android, ios, ios_stubs, a_raw, a_segs):
    thunk_map = {}
    for a, f in android.items():
        if f['th'] == 1 and len(f['c']) == 1 and f['c'][0] in android:
            thunk_map[a] = f['c'][0]
        elif f['s'] == 4:
            off = elf_va_to_off(a_segs, a - ABASE)
            if off is not None:
                w = struct.unpack_from('<I', a_raw, off)[0]
                if (w & 0xfc000000) == 0x14000000:
                    imm = w & 0x03ffffff
                    if imm & 0x02000000:
                        imm -= 0x04000000
                    tgt = a + imm * 4
                    if tgt in android:
                        thunk_map[a] = tgt

    for a in list(thunk_map):
        cur = thunk_map[a]
        seen = {a}
        while cur in thunk_map and cur not in seen:
            seen.add(cur)
            cur = thunk_map[cur]
        thunk_map[a] = cur

    a_callees = {}
    a_callers = defaultdict(set)
    a_ext = {}
    for a, f in android.items():
        if f['th'] == 1:
            a_callees[a] = []
            a_ext[a] = set()
            continue
        cs = []
        exts = {norm_ext(x) for x in f['x']}
        for c in f['c']:
            rc = thunk_map.get(c, c)
            if rc in android and android[rc]['th'] == 1:
                for x in android[rc]['x']:
                    exts.add(norm_ext(x))
                continue
            cs.append(rc)
            a_callers[rc].add(a)
        a_callees[a] = cs
        a_ext[a] = exts

    i_objc_stubs = {}
    for a, f in ios.items():
        if 0x100f4a620 <= a < 0x100f64080 and f['st']:
            i_objc_stubs[a] = f['st'][0]

    i_callees = {}
    i_callers = defaultdict(set)
    i_ext = {}
    i_sels = {}
    for a, f in ios.items():
        cs = []
        exts = {norm_ext(x) for x in f['x']}
        sels = set()
        for c in f['c']:
            if c in ios_stubs:
                exts.add(norm_ext(ios_stubs[c]))
            elif c in i_objc_stubs:
                sels.add(i_objc_stubs[c])
            else:
                cs.append(c)
                i_callers[c].add(a)
        i_callees[a] = cs
        i_ext[a] = exts
        i_sels[a] = sels

    return {
        'thunk_map': thunk_map,
        'a_callees': a_callees, 'a_callers': a_callers, 'a_ext': a_ext,
        'i_callees': i_callees, 'i_callers': i_callers, 'i_ext': i_ext, 'i_sels': i_sels,
    }



ANDROID_ONLY_SYMS = {
    '_ZN7cocos2d9JniHelper19getStaticMethodInfoERNS_14JniMethodInfo_EPKcS4_S4_',
    '_ZNSt6__ndk112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEE6assignEPKc',
    '_ZNSt6__ndk112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEE6assignEPKcm',
    '_ZNSt6__ndk112basic_stringIcNS_11char_traitsIcEENS_9allocatorIcEEED1Ev',
    'Java_org_cocos2dx_lib_Cocos2dxRenderer_nativeOnSurfaceChanged',
}


def collect_targets(dynsym, addr_to_syms):
    site_syms = {}
    off_sites = []
    word_patches = []
    for p in sorted(SITES_DIR.glob('*.json')):
        for s in json.loads(p.read_text(encoding='utf-8')):
            if s.get('kind') == 'patch':
                word_patches.append((p.name, s))
            elif 'symbol' in s:
                site_syms.setdefault(s['symbol'], []).append((p.name, s['handler'], s['kind']))
            else:
                off_sites.append((p.name, s))

    src_syms = defaultdict(list)
    tok_re = re.compile(r'"(?:\\.|[^"\\])*"|//[^\n]*|/\*[\s\S]*?\*/')
    for p in sorted(SRC_DIR.glob('*.c')) + sorted(SRC_DIR.glob('*.inc')):
        t = p.read_text(encoding='utf-8')
        t_clean = tok_re.sub(lambda m: '' if m.group(0).startswith('/') else m.group(0), t)
        t_joined = re.sub(r'"\s*\n\s*"', '', t_clean)
        t_joined = re.sub(r'"\s+"', '', t_joined)
        for m in re.finditer(r'"((?:_Z|cri(?=[A-Z])|Java_)[A-Za-z0-9_]+)"', t_joined):
            s = m.group(1)
            if s != '_Znwm' and p.name not in src_syms[s]:
                src_syms[s].append(p.name)
        for m in re.finditer(r'#define\s+\w+_SYM\s+"(_Z[^"]+)"', t_clean):
            s = m.group(1)
            if s not in src_syms:
                src_syms[s].append(p.name)

    # Preserve curated KNOWN symbols even when no current src/site references
    # them, so regenerating this map cannot silently drop verified entries.
    for sym, ov in KNOWN_IOS_SYMBOLS.items():
        if ov.get('skip_ios') or sym in site_syms or sym in src_syms:
            continue
        if sym in dynsym:
            src_syms[sym] = []

    return site_syms, src_syms, off_sites, word_patches



def build_global_anchors(android, ios, g):
    a_str_idx = defaultdict(set)
    for a, f in android.items():
        if f['th'] == 1:
            continue
        for s in set(f['st']):
            a_str_idx[s].add(a)
    i_str_idx = defaultdict(set)
    for ia, f in ios.items():
        for s in set(f['st']):
            i_str_idx[s].add(ia)

    a_freq = {s: len(v) for s, v in a_str_idx.items()}
    i_freq = {s: len(v) for s, v in i_str_idx.items()}

    def str_weight(s):
        f = max(1, a_freq.get(s, 1), i_freq.get(s, 1))
        return 1.0 / (1.0 + math.log2(f))

    def size_ok(sa, si):
        if sa < 60 or si < 40:
            return True
        r = si / sa
        return 0.16 <= r <= 6.2

    anchors = {}
    rev_anchors = {}

    for a, f in android.items():
        if f['th'] == 1:
            continue
        rs = [s for s in set(f['st']) if len(s) >= 5 and a_freq.get(s, 999) <= 10 and i_freq.get(s, 999) <= 10]
        if not rs:
            continue
        cand = defaultdict(float)
        for s in rs:
            w = str_weight(s)
            for ia in i_str_idx.get(s, ()):
                if size_ok(f['s'], ios[ia]['s']):
                    cand[ia] += w
        if not cand:
            continue
        ranked = sorted(cand.items(), key=lambda kv: -kv[1])
        best_ia, best_sc = ranked[0]
        second_sc = ranked[1][1] if len(ranked) > 1 else 0.0
        shared = set(rs) & set(ios[best_ia]['st'])
        uni = any(a_freq.get(s, 0) == 1 and i_freq.get(s, 0) == 1 for s in shared)
        if (uni and best_sc >= second_sc * 1.5) or (len(shared) >= 2 and best_sc >= 1.2 and best_sc >= second_sc * 1.8):
            anchors[a] = best_ia

    best_for_i = defaultdict(list)
    for a, ia in anchors.items():
        shared = len(set(android[a]['st']) & set(ios[ia]['st']))
        best_for_i[ia].append((shared, -abs(android[a]['s'] - ios[ia]['s']), a))
    clean_anchors = {}
    for ia, items in best_for_i.items():
        items.sort(reverse=True)
        if len(items) == 1 or items[0][0] > items[1][0]:
            a = items[0][2]
            clean_anchors[a] = ia
            rev_anchors[ia] = a
    anchors = clean_anchors
    print(f'Round 0 anchors: {len(anchors)}')

    a_callees, a_callers = g['a_callees'], g['a_callers']
    i_callees, i_callers = g['i_callees'], g['i_callers']

    for rnd in range(1, 6):
        proposals = {}
        for a, f in android.items():
            if f['th'] == 1 or a in anchors:
                continue
            cand = defaultdict(float)
            edges = 0
            for c in set(a_callees[a]):
                ic = anchors.get(c)
                if ic:
                    edges += 1
                    for ia in i_callers.get(ic, ()):
                        if ia not in rev_anchors:
                            cand[ia] += 1.5
            for p in set(a_callers.get(a, ())):
                ip = anchors.get(p)
                if ip:
                    edges += 1
                    for ia in i_callees.get(ip, ()):
                        if ia not in rev_anchors:
                            cand[ia] += 1.5
            if not cand or edges == 0:
                continue
            ast_rare = {s for s in f['st'] if len(s) >= 4 and a_freq.get(s, 999) <= 25}
            aex = g['a_ext'][a]
            for ia in list(cand):
                if not size_ok(f['s'], ios[ia]['s']):
                    del cand[ia]
                    continue
                for s in ast_rare & set(ios[ia]['st']):
                    cand[ia] += 2.0 * str_weight(s)
                if aex:
                    cand[ia] += 0.25 * len(aex & g['i_ext'][ia])
                if f['s'] > 0 and ios[ia]['s'] > 0:
                    r = min(f['s'], ios[ia]['s']) / max(f['s'], ios[ia]['s'])
                    cand[ia] += 0.3 * r
            if not cand:
                continue
            ranked = sorted(cand.items(), key=lambda kv: -kv[1])
            best_ia, best_sc = ranked[0]
            second_sc = ranked[1][1] if len(ranked) > 1 else 0.0
            if best_sc >= 3.0 and (len(ranked) == 1 or best_sc >= second_sc * 1.45):
                proposals[a] = (best_ia, best_sc - second_sc)

        by_i = defaultdict(list)
        for a, (ia, margin) in proposals.items():
            by_i[ia].append((margin, a))
        added = 0
        for ia, items in by_i.items():
            items.sort(reverse=True)
            if len(items) == 1 or items[0][0] >= items[1][0] * 1.3:
                a = items[0][1]
                anchors[a] = ia
                rev_anchors[ia] = a
                added += 1
        print(f'Round {rnd} added {added} anchors (total {len(anchors)})')
        if added == 0:
            break

    return anchors, rev_anchors, a_str_idx, i_str_idx, a_freq, i_freq


def build_vtable_matches(dynsym, vt_relocs, i_raw, i_sections, anchors, thunk_map):
    dc = i_sections.get(('__DATA', '__const'))
    if not dc:
        return {}
    dc_bytes = i_raw[dc['fileoff']:dc['fileoff'] + dc['size']]
    dc_va = dc['addr']

    ptr_locs = defaultdict(list)
    for pos in range(0, len(dc_bytes) - 8, 8):
        q = struct.unpack_from('<Q', dc_bytes, pos)[0]
        if 0x100004000 <= q < 0x100f44628:
            ptr_locs[q].append(pos)

    vtable_sym_matches = {}
    for vt_sym, vt_va in dynsym.items():
        if not vt_sym.startswith('_ZTV'):
            continue
        slots = []
        for idx in range(2, 220):
            ent = vt_relocs.get(vt_va + idx * 8)
            if not ent:
                if idx > 10 and (vt_va + (idx + 1) * 8) not in vt_relocs:
                    break
                continue
            nm, target_eva = ent
            if nm.startswith('_ZTV') or nm.startswith('_ZTS') or nm.startswith('_ZTI'):
                break
            ga = thunk_map.get(target_eva + ABASE, target_eva + ABASE)
            slots.append((idx, nm, ga))
        if len(slots) < 4:
            continue

        base_votes = defaultdict(int)
        for idx, nm, ga in slots:
            ia = anchors.get(ga)
            if ia and ia in ptr_locs:
                for pos in ptr_locs[ia]:
                    base_votes[pos - idx * 8] += 1
        if not base_votes:
            continue
        best_base, votes = max(base_votes.items(), key=lambda kv: kv[1])
        if votes < 3 or best_base < 0:
            continue

        for idx, nm, ga in slots:
            slot_pos = best_base + idx * 8
            if 0 <= slot_pos <= len(dc_bytes) - 8:
                iq = struct.unpack_from('<Q', dc_bytes, slot_pos)[0]
                if 0x100004000 <= iq < 0x100f44628 and nm != '<rel>':
                    vtable_sym_matches.setdefault(nm, set()).add((iq, vt_sym, votes))

    return vtable_sym_matches



def disasm_func(raw, va_to_off_fn, va, size):
    off = va_to_off_fn(va)
    if off is None or size <= 0:
        return []
    return list(CS.disasm(raw[off:off + size], va))


def insn_signature(insns):
    calls = 0
    imms = []
    mem_offs = []
    mnems = []
    for ins in insns:
        mnems.append(ins.mnemonic)
        if ins.mnemonic == 'bl':
            calls += 1
        for op in ins.operands:
            if op.type == capstone.arm64_const.ARM64_OP_IMM:
                v = op.imm
                if 0x10 <= abs(v) <= 0x10000000 and ins.mnemonic not in ('b', 'bl', 'cbz', 'cbnz', 'tbz', 'tbnz', 'adrp', 'adr') and not ins.mnemonic.startswith('b.'):
                    imms.append(v)
            elif op.type == capstone.arm64_const.ARM64_OP_MEM and op.mem.disp != 0:
                if op.mem.base not in (capstone.arm64_const.ARM64_REG_SP, capstone.arm64_const.ARM64_REG_X29):
                    mem_offs.append(op.mem.disp)
    return {'calls': calls, 'imms': imms, 'mem_offs': mem_offs, 'mnems': mnems}


def jaccard(a, b):
    sa, sb = set(a), set(b)
    if not sa and not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def parse_cpp_class(mangled):
    if mangled.startswith('_ZNK'):
        rest = mangled[4:]
    elif mangled.startswith('_ZN'):
        rest = mangled[3:]
    else:
        return None
    parts = []
    while rest and rest[0].isdigit():
        m = re.match(r'^(\d+)', rest)
        if not m:
            break
        n = int(m.group(1))
        rest = rest[len(m.group(1)):]
        parts.append(rest[:n])
        rest = rest[n:]
        if len(parts) >= 2 and parts[0] != 'cocos2d':
            break
    if not parts:
        return None
    if parts[0] == 'cocos2d' and len(parts) >= 2:
        return 'cocos2d::' + parts[1]
    return parts[0]


def score_target_func(taddr, sym_name, ctx):
    android, ios = ctx['android'], ctx['ios']
    g = ctx['g']
    anchors = ctx['anchors']
    a_freq, i_freq = ctx['a_freq'], ctx['i_freq']
    i_str_idx = ctx['i_str_idx']

    taddr = g['thunk_map'].get(taddr, taddr)
    f = android.get(taddr)
    if f is None:
        return None, {'error': f'missing in features_android at {hex(taddr)}'}

    if taddr in anchors:
        ia = anchors[taddr]
        return [{
            'ios': hex(ia), 'ios_int': ia, 'score': 999.0,
            'size': ios[ia]['s'], 'blocks': ios[ia]['b'],
            'evidence': ['direct_anchor'], 'strings': ios[ia]['st'][:6],
        }], {'direct_anchor': True, 'a_size': f['s'], 'a_blocks': f['b']}

    scores = defaultdict(float)
    why = defaultdict(list)

    def str_weight(s):
        fr = max(1, a_freq.get(s, 1), i_freq.get(s, 1))
        return 1.0 / (1.0 + math.log2(fr))

    rare_st = sorted(s for s in set(f['st']) if len(s) >= 3 and a_freq.get(s, 999) <= 40)
    for s in rare_st:
        w = 2.5 * str_weight(s)
        for ia in i_str_idx.get(s, ()):
            scores[ia] += w
            why[ia].append(f'str:{s[:45]}')
    for s in sorted(set(f['st']) - set(rare_st)):
        if len(s) >= 6:
            for ia in i_str_idx.get(s, ()):
                scores[ia] += 0.15
                why[ia].append(f'str_weak:{s[:35]}')

    callees = g['a_callees'].get(taddr, [])
    callers = g['a_callers'].get(taddr, set())
    for c in sorted(set(callees)):
        ic = anchors.get(c)
        if ic:
            for ia in g['i_callers'].get(ic, ()):
                scores[ia] += 3.0
                why[ia].append(f'callee_anchor:{hex(c)}')
    for p in sorted(callers):
        ip = anchors.get(p)
        if ip:
            for ia in g['i_callees'].get(ip, ()):
                scores[ia] += 3.0
                why[ia].append(f'caller_anchor:{hex(p)}')

    if sym_name and sym_name in ctx['vt_matches']:
        for iq, vt_sym, votes in ctx['vt_matches'][sym_name]:
            scores[iq] += 10.0 + min(votes, 10)
            why[iq].append(f'vtable:{vt_sym}:{votes}')

    if not scores:
        for p in sorted(callers)[:25]:
            p_rare = [s for s in android[p]['st'] if len(s) >= 6 and a_freq.get(s, 999) <= 5]
            for s in p_rare[:3]:
                for ip in i_str_idx.get(s, ()):
                    for ia in g['i_callees'].get(ip, ()):
                        scores[ia] += 0.6
                        why[ia].append(f'soft_caller:{hex(p)}')
        for c in sorted(set(callees))[:15]:
            c_rare = [s for s in android[c]['st'] if len(s) >= 6 and a_freq.get(s, 999) <= 5]
            for s in c_rare[:3]:
                for ic in i_str_idx.get(s, ()):
                    for ia in g['i_callers'].get(ic, ()):
                        scores[ia] += 0.6
                        why[ia].append(f'soft_callee:{hex(c)}')

    cls = parse_cpp_class(sym_name) if sym_name else None
    if cls and cls in ctx['cls_anchors']:
        near_ios = [(ca, cia) for ca, cia in ctx['cls_anchors'][cls] if abs(ca - taddr) <= 0x20000]
        if near_ios:
            if not scores:
                for _, cia in near_ios[:4]:
                    for ia in ctx['ios_near'](cia, 0x8000):
                        if f['s'] <= 48 and ios[ia]['s'] <= 64:
                            scores[ia] += 0.5
                            why[ia].append(f'cls_near:{hex(cia)}')
            for ia in list(scores):
                for ca, cia in near_ios:
                    if abs(ia - cia) <= 0x10000:
                        same_order = ((taddr > ca) == (ia > cia))
                        scores[ia] += 0.8 if same_order else 0.3
                        why[ia].append(f'cls_loc:{hex(cia)}')
                        break

    a_insns = disasm_func(ctx['a_raw'], lambda va: elf_va_to_off(ctx['a_segs'], va - ABASE), taddr, min(f['s'], 512))
    a_sig = insn_signature(a_insns)
    aex = g['a_ext'].get(taddr, set())
    kset = set(f['k'])

    pre_ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))[:40]
    cands = []
    for ia, sc in pre_ranked:
        if ia not in ios:
            continue
        gf = ios[ia]
        if f['s'] >= 80 and gf['s'] > 0:
            ratio = gf['s'] / f['s']
            if ratio > 6.5 or ratio < 0.15:
                continue
        if f['s'] <= 24 and gf['s'] > 120:
            continue
        if f['s'] > 0 and gf['s'] > 0:
            sr = min(f['s'], gf['s']) / max(f['s'], gf['s'])
            sc += 1.2 * sr
            if f['b'] > 0 and gf['b'] > 0:
                br = min(f['b'], gf['b']) / max(f['b'], gf['b'])
                sc += 0.6 * br
        if kset and gf['k']:
            ck = len(kset & set(gf['k']))
            if ck:
                sc += 0.4 * ck
                why[ia].append(f'const:{ck}')
        if aex and g['i_ext'][ia]:
            ce = len(aex & g['i_ext'][ia])
            if ce:
                sc += 0.5 * ce
                why[ia].append(f'ext:{ce}')
        i_insns = disasm_func(ctx['i_raw'], lambda va: ios_va_to_off(ctx['i_segs'], va), ia, min(gf['s'], 512))
        i_sig = insn_signature(i_insns)
        if a_sig['imms'] and i_sig['imms']:
            ci = jaccard(a_sig['imms'], i_sig['imms'])
            if ci > 0:
                sc += 1.5 * ci
                why[ia].append(f'imm:{ci:.2f}')
        if f['s'] <= 64 and a_sig['mnems'] and i_sig['mnems']:
            cm = jaccard(a_sig['mnems'], i_sig['mnems'])
            sc += 1.5 * cm
            if f['s'] <= 24 and a_insns and i_insns:
                a_m0 = f"{a_insns[0].mnemonic} {a_insns[0].op_str.split(',')[0]}"
                i_m0 = f"{i_insns[0].mnemonic} {i_insns[0].op_str.split(',')[0]}"
                if a_m0 == i_m0:
                    sc += 1.2
                    why[ia].append(f'op0:{a_m0}')

        cands.append({
            'ios': hex(ia), 'ios_int': ia, 'score': round(sc, 3),
            'size': gf['s'], 'blocks': gf['b'],
            'callees': len(g['i_callees'][ia]), 'callers': len(g['i_callers'][ia]),
            'strings': gf['st'][:6],
            'evidence': sorted(why[ia])[:15],
        })

    cands.sort(key=lambda c: (-c['score'], c['ios_int']))
    return cands[:10], {
        'a_size': f['s'], 'a_blocks': f['b'],
        'a_callees': len(callees), 'a_callers': len(callers),
        'a_strings': f['st'][:8],
    }


def classify_confidence(cands, ev):
    if not cands:
        return 'missing', 'no candidates'
    top = cands[0]
    sec = cands[1] if len(cands) > 1 else None
    if 'direct_anchor' in top['evidence']:
        return 'high', 'direct_anchor'
    vts = [e for e in top['evidence'] if e.startswith('vtable:')]
    strong = [e for e in top['evidence'] if e.startswith(('str:', 'callee_anchor:', 'caller_anchor:', 'vtable:'))]
    ratio = top['score'] / sec['score'] if sec and sec['score'] > 0 else 99.0
    if vts and (len(cands) == 1 or ratio >= 1.25):
        return 'high', f'top={top["score"]} sec={sec["score"] if sec else 0} {vts[0]}'
    if len(strong) >= 2 and (len(cands) == 1 or ratio >= 1.5):
        return 'high', f'top={top["score"]} sec={sec["score"] if sec else 0} strong={len(strong)}'
    if len(strong) >= 1 and (len(cands) == 1 or ratio >= 1.35):
        return 'medium', f'top={top["score"]} sec={sec["score"] if sec else 0} strong={len(strong)}'
    return 'low', f'top={top["score"]} sec={sec["score"] if sec else 0} strong={len(strong)}'


def find_ios_cstring(raw, sections, text_b):
    cs = sections[('__TEXT', '__cstring')]
    seg = raw[cs['fileoff']:cs['fileoff'] + cs['size']]
    needle = text_b + b'\x00'
    pos = seg.find(needle)
    while pos >= 0:
        if pos == 0 or seg[pos - 1] == 0:
            return cs['addr'] + pos
        pos = seg.find(needle, pos + 1)
    return None


def find_static_var_m_refresh_wait(a_raw, a_segs, ios_raw, ios_segs, android, ctx):
    a_fn = 0x1bdd4a8 + ABASE
    cands, _ = score_target_func(a_fn, '_ZN9GateScene13setLayoutListEv', ctx)
    if not cands:
        return None
    ia_fn = cands[0]['ios_int']

    def extract_bss_refs(raw, va_to_off_fn, fn_va, size, min_bss, max_bss):
        insns = disasm_func(raw, va_to_off_fn, fn_va, size)
        pages = {}
        refs = []
        for ins in insns:
            if ins.mnemonic == 'adrp':
                pages[ins.operands[0].reg] = ins.operands[1].imm
            elif ins.mnemonic in ('add', 'ldr', 'str') and len(ins.operands) >= 2:
                if ins.mnemonic == 'add' and ins.operands[1].type == capstone.arm64_const.ARM64_OP_REG:
                    breg = ins.operands[1].reg
                    if breg in pages and ins.operands[2].type == capstone.arm64_const.ARM64_OP_IMM:
                        tgt = pages[breg] + ins.operands[2].imm
                        if min_bss <= tgt < max_bss:
                            refs.append((ins.address, ins.mnemonic, tgt))
                elif ins.operands[1].type == capstone.arm64_const.ARM64_OP_MEM:
                    breg = ins.operands[1].mem.base
                    if breg in pages:
                        tgt = pages[breg] + ins.operands[1].mem.disp
                        if min_bss <= tgt < max_bss:
                            refs.append((ins.address, ins.mnemonic, tgt))
        return refs

    a_mrefresh = ctx['dynsym'].get('_ZN9GateScene13m_refreshWaitE')
    i_refs = extract_bss_refs(ios_raw, lambda va: ios_va_to_off(ios_segs, va), ia_fn, ctx['ios'][ia_fn]['s'], 0x101500000, 0x1015f8000)
    return {'android_va': hex(a_mrefresh) if a_mrefresh else None, 'ios_gate_bss_refs': [(hex(a), m, hex(t)) for a, m, t in i_refs]}


def match_in_func_offset(elf_va, label, expect_words, a_raw, a_segs, i_raw, i_segs, android, ios, a_starts, ctx):
    if label in KNOWN_IOS_OFFSETS:
        ov = KNOWN_IOS_OFFSETS[label]
        iva = ov['ios_va']
        ioff = ios_va_to_off(i_segs, iva)
        exp_spec = ov['ios_expect']
        if isinstance(exp_spec, list):
            got = list(struct.unpack_from(f'<{len(exp_spec)}I', i_raw, ioff))
            if got != exp_spec:
                raise RuntimeError(f'{label}: iOS words mismatch at {hex(iva)}: got {[hex(w) for w in got]} != {[hex(w) for w in exp_spec]}')
            insns = list(CS.disasm(i_raw[ioff:ioff + 4 * len(exp_spec)], iva))
            word_spec = ov.get('ios_word')
            return {
                'label': label,
                'status': 'verified',
                'android_elf': hex(elf_va),
                'ios_va': hex(iva),
                'ios_off': hex(iva - IBASE),
                'ios_expect': [hex(w) for w in got],
                'ios_word': [hex(w) for w in word_spec] if isinstance(word_spec, list) else (hex(word_spec) if word_spec is not None else None),
                'insn': '; '.join(f'{ins.mnemonic} {ins.op_str}' for ins in insns),
                'note': ov['note'],
            }
        word = struct.unpack_from('<I', i_raw, ioff)[0]
        if word != exp_spec:
            raise RuntimeError(f'{label}: iOS word mismatch at {hex(iva)}: got {hex(word)} != {hex(exp_spec)}')
        ins = next(CS.disasm(i_raw[ioff:ioff + 4], iva))
        return {
            'label': label,
            'status': 'verified',
            'android_elf': hex(elf_va),
            'ios_va': hex(iva),
            'ios_off': hex(iva - IBASE),
            'ios_expect': hex(word),
            'ios_word': hex(ov['ios_word']) if 'ios_word' in ov else None,
            'insn': f'{ins.mnemonic} {ins.op_str}',
            'note': ov['note'],
        }

    ga = elf_va + ABASE
    idx = bisect.bisect_right(a_starts, ga) - 1
    fa = a_starts[idx]
    fd = android[fa]
    parent_elf = fa - ABASE
    parent_syms = ctx['addr_to_syms'].get(parent_elf, [])
    parent_sym = parent_syms[0] if parent_syms else fd['n']

    cands, ev = score_target_func(fa, parent_sym, ctx)
    if not cands:
        return {'label': label, 'status': 'missing', 'android_elf': hex(elf_va), 'parent_elf': hex(parent_elf), 'error': 'parent not matched'}

    ia_fn = cands[0]['ios_int']
    ifd = ios[ia_fn]
    a_insns = disasm_func(a_raw, lambda va: elf_va_to_off(a_segs, va - ABASE), fa, fd['s'])
    i_insns = disasm_func(i_raw, lambda va: ios_va_to_off(i_segs, va), ia_fn, ifd['s'])

    t_idx = next((i for i, ins in enumerate(a_insns) if ins.address == ga), None)
    if t_idx is None:
        return {'label': label, 'status': 'missing', 'android_elf': hex(elf_va), 'error': 'target insn not disassembled'}

    t_ins = a_insns[t_idx]
    a_ctx_mnems = [a_insns[j].mnemonic for j in range(max(0, t_idx - 4), min(len(a_insns), t_idx + 5))]
    t_rel_pos = t_idx / max(1, len(a_insns))

    prev_a_callee_ios = None
    if t_idx > 0 and a_insns[t_idx - 1].mnemonic == 'bl':
        rc = ctx['g']['thunk_map'].get(a_insns[t_idx - 1].operands[0].imm, a_insns[t_idx - 1].operands[0].imm)
        prev_a_callee_ios = ctx['anchors'].get(rc) or ctx['sym_by_ga'].get(rc)

    t_callee_ios = None
    if t_ins.mnemonic == 'bl':
        rc = ctx['g']['thunk_map'].get(t_ins.operands[0].imm, t_ins.operands[0].imm)
        t_callee_ios = ctx['anchors'].get(rc) or ctx['sym_by_ga'].get(rc)

    scored = []
    for k, iins in enumerate(i_insns):
        if iins.mnemonic != t_ins.mnemonic:
            if not ({iins.mnemonic, t_ins.mnemonic} <= {'ldr', 'ldur'} or
                    {iins.mnemonic, t_ins.mnemonic} <= {'str', 'stur'} or
                    {iins.mnemonic, t_ins.mnemonic} <= {'ldrh', 'ldurh'} or
                    {iins.mnemonic, t_ins.mnemonic} <= {'strh', 'sturh'}):
                continue
        sc = 0.0
        i_ctx_mnems = [i_insns[j].mnemonic for j in range(max(0, k - 4), min(len(i_insns), k + 5))]
        sc += sum(1.0 for a_m, i_m in zip(a_ctx_mnems, i_ctx_mnems) if a_m == i_m)
        if t_ins.mnemonic == 'bl' and t_callee_ios and iins.operands[0].imm == t_callee_ios:
            sc += 15.0
        if k > 0 and prev_a_callee_ios and i_insns[k - 1].mnemonic == 'bl' and i_insns[k - 1].operands[0].imm == prev_a_callee_ios:
            sc += 15.0
        if t_ins.mnemonic in ('cmp', 'mov', 'movz', 'strh', 'ldrh', 'tbz', 'tbnz', 'add', 'sub'):
            a_imms = [op.imm for op in t_ins.operands if op.type == capstone.arm64_const.ARM64_OP_IMM]
            i_imms = [op.imm for op in iins.operands if op.type == capstone.arm64_const.ARM64_OP_IMM]
            if a_imms and i_imms and a_imms == i_imms:
                sc += 5.0
        if t_ins.mnemonic in ('mov', 'movz') and t_ins.operands and iins.operands:
            if (t_ins.operands[0].type == capstone.arm64_const.ARM64_OP_REG and
                    iins.operands[0].type == capstone.arm64_const.ARM64_OP_REG and
                    t_ins.operands[0].reg == iins.operands[0].reg):
                sc += 5.0
        sc += max(0.0, 2.0 - 4.0 * abs(t_rel_pos - (k / max(1, len(i_insns)))))
        ioff = ios_va_to_off(i_segs, iins.address)
        word = struct.unpack_from('<I', i_raw, ioff)[0] if ioff is not None else 0
        scored.append((sc, iins.address, word, f'{iins.mnemonic} {iins.op_str}'))

    scored.sort(key=lambda x: -x[0])
    top = scored[0] if scored else None
    return {
        'label': label,
        'status': 'auto',
        'android_elf': hex(elf_va),
        'android_insn': f'{t_ins.mnemonic} {t_ins.op_str}',
        'parent_sym': parent_sym,
        'parent_ios': hex(ia_fn),
        'ios_va': hex(top[1]) if top else None,
        'ios_off': hex(top[1] - IBASE) if top else None,
        'ios_expect': hex(top[2]) if top else None,
        'insn': top[3] if top else None,
        'score': round(top[0], 2) if top else 0,
        'candidates': [{'ios_va': hex(a), 'ios_word': hex(w), 'score': round(s, 2), 'insn': insn} for s, a, w, insn in scored[:4]],
    }


def load_release_baseline():
    try:
        blob = subprocess.check_output(
            ['git', 'show', f'{RELEASE_BASELINE_REV}:{RELEASE_BASELINE_MAP}'],
            cwd=ROOT, stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(
            f'release baseline {RELEASE_BASELINE_REV}:{RELEASE_BASELINE_MAP} is required to preserve the '
            f'release address map but could not be read from git: {exc}'
        ) from exc
    return json.loads(blob.decode('utf-8'))['symbols']


def known_ios_override(sym):
    for known in (KNOWN_IOS_SYMBOLS, KNOWN_IOS_OFFSETS):
        ov = known.get(sym)
        if ov and ov.get('ios_va') and not ov.get('skip_ios'):
            return ov
    return None


def load_confirmed_untargeted(dynsym):
    path = ROOT / 'build/ios/known_screen23_verdicts.json'
    if not path.exists():
        return {}
    out = {}
    for ent in json.loads(path.read_text(encoding='utf-8')):
        if ent.get('verdict') != '일치':
            continue
        sym = ent.get('android_mangled')
        ov = KNOWN_IOS_SYMBOLS.get(sym)
        if not sym or not ov or not ov.get('ios_va') or ov.get('skip_ios'):
            continue
        if int(ov['ios_va']) != int(ent['ios_va'], 16):
            raise RuntimeError(
                f'{sym}: KNOWN_IOS_SYMBOLS ios_va {ov["ios_va"]:#x} disagrees with '
                f'known_screen23_verdicts.json {ent["ios_va"]}'
            )
        out[sym] = ov
    return out


def preserve_release_symbols(sym_results, baseline):
    conflicts, added, upgraded, known_fixed, regressions, unresolved = [], [], [], [], [], []
    for sym, ref in baseline.items():
        if ref.get('status') not in RELEASE_PRESERVED_STATUSES:
            continue
        cur = sym_results.get(sym)
        if cur is None:
            added.append(sym)
            merged = {'sites': ref.get('sites', []), 'src': ref.get('src', [])}
        else:
            merged = dict(cur)
        ov = known_ios_override(sym)
        va_diff = cur is not None and cur.get('ios_va') != ref.get('ios_va')
        if va_diff:
            rec = {
                'symbol': sym,
                'matcher_status': cur.get('status'), 'matcher_ios_va': cur.get('ios_va'),
                'release_status': ref.get('status'), 'release_ios_va': ref.get('ios_va'),
            }
            if ov is None:
                unresolved.append(rec)
                continue
            conflicts.append(dict(rec, resolved_by_known=hex(ov['ios_va'])))
        elif cur is not None and cur.get('status') != ref.get('status'):
            conflicts.append({
                'symbol': sym,
                'matcher_status': cur.get('status'), 'matcher_ios_va': cur.get('ios_va'),
                'release_status': ref.get('status'), 'release_ios_va': ref.get('ios_va'),
                'resolved_by_status': ref.get('status'),
            })
        for k, v in ref.items():
            if k in RELEASE_MATCHER_ONLY_KEYS:
                continue
            merged[k] = v
        if 'ios_expect' not in ref:
            merged.pop('ios_expect', None)
        if ov is not None:
            merged['ios_va'] = hex(ov['ios_va'])
            merged['ios_off'] = hex(ov['ios_va'] - IBASE)
            merged['status'] = ov.get('status', 'verified')
            merged['reason'] = ov.get('reason', merged.get('reason', ''))
            merged.pop('ios_expect', None)
            if ov.get('ios_expect') is not None:
                exp = ov['ios_expect']
                merged['ios_expect'] = [hex(w) for w in exp] if isinstance(exp, list) else hex(exp)
            if va_diff:
                known_fixed.append(sym)
        if cur is not None and merged.get('ios_va') == ref.get('ios_va'):
            if STATUS_RANK.get(cur.get('status'), 0) > STATUS_RANK.get(merged.get('status'), 0):
                merged['status'] = cur['status']
                upgraded.append(sym)
        merged['release_baseline'] = RELEASE_BASELINE_REV
        opt_in = sym in RELEASE_EMIT_OPT_IN
        merged['release_emit_opt_in'] = opt_in
        merged['release_emit'] = bool(merged.get('ios_va')) and (
            merged.get('status') in RELEASE_EMIT_STATUSES or opt_in
        )
        emitted_at_release = bool(ref.get('ios_va')) and ref.get('status') not in RELEASE_EMIT_EXCLUDED_STATUSES
        merged['release_emitted_at_baseline'] = emitted_at_release
        if emitted_at_release and not merged['release_emit']:
            regressions.append({
                'symbol': sym, 'status': merged.get('status'), 'ios_va': merged.get('ios_va'),
                'reason': merged.get('reason', ''),
            })
        sym_results[sym] = merged
    if unresolved:
        lines = [f'  {r["symbol"]}: matcher={r["matcher_status"]}/{r["matcher_ios_va"]} '
                 f'release={r["release_status"]}/{r["release_ios_va"]}' for r in unresolved]
        raise RuntimeError(
            f'{len(unresolved)} symbol(s) disagree with the {RELEASE_BASELINE_REV} release map and have no '
            'KNOWN_IOS_SYMBOLS/KNOWN_IOS_OFFSETS entry; resolve each against the iOS binary and add the '
            'confirmed ios_va before building:\n' + '\n'.join(lines)
        )
    if regressions:
        lines = [f'  {r["symbol"]}: status={r["status"]} ios_va={r["ios_va"]} | {r["reason"]}' for r in regressions]
        raise RuntimeError(
            f'{len(regressions)} symbol(s) emitted by the {RELEASE_BASELINE_REV} release would be dropped from '
            'the iOS release because their merged status is not verified/high; promote them with binary evidence '
            'or list them in RELEASE_EMIT_OPT_IN:\n' + '\n'.join(lines)
        )
    return conflicts, added, upgraded, known_fixed


def main():
    print('Loading binaries and feature graphs...')
    a_raw, a_segs, dynsym, addr_to_syms, vt_relocs = load_android_elf()
    i_raw, i_segs, i_sections, i_stubs = load_ios_macho()
    android, _ = load_jsonl(ANDROID_JSONL)
    ios, _ = load_jsonl(IOS_JSONL)
    g = prepare_graphs(android, ios, i_stubs, a_raw, a_segs)
    anchors, rev_anchors, a_str_idx, i_str_idx, a_freq, i_freq = build_global_anchors(android, ios, g)
    vt_matches = build_vtable_matches(dynsym, vt_relocs, i_raw, i_sections, anchors, g['thunk_map'])
    print(f'Vtable matched symbols: {len(vt_matches)}')

    cls_anchors = defaultdict(list)
    for sym, eva in dynsym.items():
        ga = g['thunk_map'].get(eva + ABASE, eva + ABASE)
        if ga in anchors:
            cls = parse_cpp_class(sym)
            if cls:
                cls_anchors[cls].append((ga, anchors[ga]))

    ios_sorted = sorted(ios.keys())
    def ios_near(center, radius):
        lo = bisect.bisect_left(ios_sorted, center - radius)
        hi = bisect.bisect_right(ios_sorted, center + radius)
        return ios_sorted[lo:hi]

    ctx = {
        'android': android, 'ios': ios, 'g': g,
        'anchors': anchors, 'rev_anchors': rev_anchors,
        'a_str_idx': a_str_idx, 'i_str_idx': i_str_idx,
        'a_freq': a_freq, 'i_freq': i_freq,
        'a_raw': a_raw, 'a_segs': a_segs,
        'i_raw': i_raw, 'i_segs': i_segs,
        'dynsym': dynsym, 'addr_to_syms': addr_to_syms,
        'cls_anchors': cls_anchors, 'ios_near': ios_near,
        'vt_matches': vt_matches, 'sym_by_ga': {},
    }

    site_syms, src_syms, off_sites, word_patches = collect_targets(dynsym, addr_to_syms)
    all_syms = sorted(set(site_syms) | set(src_syms))

    sym_results = {}
    counts = defaultdict(int)
    for sym in all_syms:
        if sym in ANDROID_ONLY_SYMS:
            sym_results[sym] = {'status': 'android_only', 'sites': site_syms.get(sym, []), 'src': src_syms.get(sym, [])}
            counts['android_only'] += 1
            continue
        if sym in KNOWN_IOS_SYMBOLS:
            ov = KNOWN_IOS_SYMBOLS[sym]
            if ov.get('skip_ios'):
                sym_results[sym] = {'status': 'skip_ios', 'android_elf': hex(dynsym.get(sym, 0)), 'reason': ov['reason'], 'sites': site_syms.get(sym, []), 'src': src_syms.get(sym, [])}
                counts['skip_ios'] += 1
                continue
            iva = ov['ios_va']
            st = ov.get('status', 'verified')
            entry = {
                'status': st, 'reason': ov['reason'],
                'android_elf': hex(dynsym.get(sym, 0)),
                'ios_va': hex(iva), 'ios_off': hex(iva - IBASE),
                'sites': site_syms.get(sym, []), 'src': src_syms.get(sym, []),
            }
            if 'ios_expect' in ov:
                exp = ov['ios_expect']
                entry['ios_expect'] = hex(exp) if isinstance(exp, int) else exp
            sym_results[sym] = entry
            if sym in dynsym:
                ctx['sym_by_ga'][g['thunk_map'].get(dynsym[sym] + ABASE, dynsym[sym] + ABASE)] = iva
            counts[st] += 1
            continue
        if sym not in dynsym:
            sym_results[sym] = {'status': 'missing_android_dynsym', 'sites': site_syms.get(sym, []), 'src': src_syms.get(sym, [])}
            counts['missing_android_dynsym'] += 1
            continue

        eva = dynsym[sym]
        if sym == '_ZN9GateScene13m_refreshWaitE':
            sv = find_static_var_m_refresh_wait(a_raw, a_segs, i_raw, i_segs, android, ctx)
            sym_results[sym] = {'status': 'data_static', 'android_elf': hex(eva), 'static_var': sv, 'src': src_syms.get(sym, [])}
            counts['data_symbol'] += 1
            continue

        ga = eva + ABASE
        cands, ev = score_target_func(ga, sym, ctx)
        conf, reason = classify_confidence(cands, ev)
        counts[conf] += 1
        iva = cands[0]['ios_int'] if cands else None
        if iva:
            ctx['sym_by_ga'][g['thunk_map'].get(ga, ga)] = iva
        sym_results[sym] = {
            'status': conf, 'reason': reason,
            'android_elf': hex(eva),
            'ios_va': hex(iva) if iva else None,
            'ios_off': hex(iva - IBASE) if iva else None,
            'top_score': cands[0]['score'] if cands else 0,
            'alternatives': [{'ios': c['ios'], 'score': c['score'], 'size': c['size'], 'ev': c['evidence'][:4]} for c in (cands[1:4] if cands else [])],
            'evidence': cands[0]['evidence'] if cands else [],
            'a_size': ev.get('a_size'), 'ios_size': cands[0]['size'] if cands else None,
            'sites': site_syms.get(sym, []), 'src': src_syms.get(sym, []),
        }

    release_baseline = load_release_baseline()
    confirmed_untargeted = []
    for sym, ov in sorted(load_confirmed_untargeted(dynsym).items()):
        if sym in sym_results:
            continue
        iva = ov['ios_va']
        sym_results[sym] = {
            'status': ov.get('status', 'verified'),
            'reason': ov['reason'],
            'android_elf': hex(dynsym.get(sym, 0)),
            'ios_va': hex(iva), 'ios_off': hex(iva - IBASE),
            'sites': site_syms.get(sym, []), 'src': src_syms.get(sym, []),
            'confirmed_source': 'build/ios/known_screen23_verdicts.json',
        }
        confirmed_untargeted.append(sym)
    if confirmed_untargeted:
        print(f'Confirmed CoW screen 2/3 symbols added without a build target: {len(confirmed_untargeted)}')
    release_conflicts, release_added, release_upgraded, release_known_fixed = preserve_release_symbols(sym_results, release_baseline)
    for sym, ent in sym_results.items():
        if 'release_baseline' not in ent or not ent.get('ios_va') or sym not in dynsym:
            continue
        ga = g['thunk_map'].get(dynsym[sym] + ABASE, dynsym[sym] + ABASE)
        ctx['sym_by_ga'][ga] = int(ent['ios_va'], 16)
    counts = defaultdict(int)
    for ent in sym_results.values():
        st = ent.get('status')
        counts['data_symbol' if st == 'data_static' else st] += 1
    print(f'Release baseline {RELEASE_BASELINE_REV}: preserved={sum(1 for e in sym_results.values() if "release_baseline" in e)}, '
          f'added={len(release_added)}, overridden={len(release_conflicts)}, status-upgraded={len(release_upgraded)}, '
          f'known-fixes={len(release_known_fixed)}')

    c_helpers = {
        'PR_OFF_BIND_CPK': {'android_elf': '0x15dc78c', 'ios_va': '0x1000a0bc4', 'ios_off': '0xa0bc4', 'status': 'verified', 'reason': 'anchor + disassembly verified'},
        'PR_OFF_MGR_GET': {'android_elf': '0x15a246c', 'ios_va': '0x10007bb14', 'ios_off': '0x7bb14', 'status': 'verified', 'reason': 'anchor verified'},
        'PR_OFF_IS_EXIST': {'android_elf': '0x15ddafc', 'ios_va': '0x1000a1908', 'ios_off': '0xa1908', 'status': 'verified', 'reason': 'anchor verified'},
        'PR_OFF_LOADER_SYNC': {'android_elf': '0x15dc894', 'ios_va': '0x1000a0c94', 'ios_off': '0xa0c94', 'status': 'verified', 'reason': 'adjacent to PR_OFF_BIND_CPK'},
        'NEW_OP': {'android_elf': '0x10efd30', 'ios_va': '0x100f45f6c', 'ios_off': '0xf45f6c', 'status': 'verified', 'reason': 'macho_stub:__Znwm'},
    }
    c_strings = {}
    for label, text in [
        ('OFF_SUMMON_RIGHT_BTN_STR', b'gacha_pay_summon_right_btn'),
        ('TW_OFF_UI_FONT', b'TT_RodinCattleya-B.ttf'),
        ('TW_OFF_SCRIPT_FONT', b'FOT-SkipStd-E.otf'),
    ]:
        va = find_ios_cstring(i_raw, i_sections, text)
        c_strings[label] = {'text': text.decode(), 'ios_va': hex(va) if va else None, 'ios_off': hex(va - IBASE) if va else None}

    a_starts = sorted(android.keys())
    in_func_offsets = []
    for fn, s in off_sites:
        label = f'site:{fn}:{s["handler"]}'
        if label in KNOWN_IOS_OFFSET_SKIPS:
            in_func_offsets.append({
                'label': label, 'status': 'skip_ios',
                'android_elf': hex(int(s['offset'], 16)),
                'reason': KNOWN_IOS_OFFSET_SKIPS[label],
            })
            continue
        in_func_offsets.append(match_in_func_offset(
            int(s['offset'], 16), label, [int(s['expect'], 16)],
            a_raw, a_segs, i_raw, i_segs, android, ios, a_starts, ctx))
    for fn, s in word_patches:
        label = f'patch:{fn}:{s["name"]}'
        if label in KNOWN_IOS_OFFSET_SKIPS:
            in_func_offsets.append({
                'label': label, 'status': 'skip_ios',
                'android_elf': hex(int(s['offset'], 16)),
                'reason': KNOWN_IOS_OFFSET_SKIPS[label],
            })
            continue
        in_func_offsets.append(match_in_func_offset(
            int(s['offset'], 16), label, [int(w, 16) for w in s['expect']],
            a_raw, a_segs, i_raw, i_segs, android, ios, a_starts, ctx))
    for label, eva in [
        ('c:jp_stepup_tab.c:OFF_PAY_LIST_TICKET_RET', 0x1ab49d8),
        ('c:jp_stepup_tab.c:OFF_FREE_LIST_TICKET_RET', 0x1ab4c50),
        ('c:jp_stepup_tab.c:OFF_LIST_BADGE_RET', 0x1ab5254),
        ('c:jp_stepup_tab.c:OFF_TICKET_SET_LAYOUT_RET', 0x1b03a84),
        ('c:jp_talk_wrap.c:TW_OFF_CALLER_REPEAT_A', 0x1bace4c),
        ('c:jp_talk_wrap.c:TW_OFF_CALLER_REPEAT_B', 0x16c38e8),
        ('c:jp_offline_gacha.c:OFF_REMATCH_RET', dynsym['_ZN15ResultBaseScene13setRematchBtnEiiiii'] + 0x314),
    ]:
        in_func_offsets.append(match_in_func_offset(eva, label, [], a_raw, a_segs, i_raw, i_segs, android, ios, a_starts, ctx))

    counts.setdefault('missing', 0)
    out = {
        'summary': dict(counts),
        'release_baseline': {
            'rev': RELEASE_BASELINE_REV,
            'preserved': sum(1 for e in sym_results.values() if 'release_baseline' in e),
            'added': release_added,
            'status_upgraded': release_upgraded,
            'overridden': release_conflicts,
            'known_fixed': release_known_fixed,
            'confirmed_untargeted': confirmed_untargeted,
        },
        'struct_shifts': {'node': -0x48, 'scene': -0x68},
        'symbols': sym_results,
        'c_helpers': c_helpers,
        'c_strings': c_strings,
        'in_func_offsets': in_func_offsets,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding='utf-8')

    lines = [
        '# iOS Static Patch Address Match Report (Step 1-B)',
        f'Summary: {dict(counts)}',
        f'Release baseline {RELEASE_BASELINE_REV}: preserved={out["release_baseline"]["preserved"]} '
        f'added={len(release_added)} matcher-overrides={len(release_conflicts)} status-upgraded={len(release_upgraded)} '
        f'known-fixes={len(release_known_fixed)}',
        '',
        '## 0. Release baseline overrides',
    ]
    for c in release_conflicts:
        resolved = f' -> known={c["resolved_by_known"]}' if 'resolved_by_known' in c else ''
        lines.append(f'  {c["symbol"]:75s} | matcher={c["matcher_status"]}/{c["matcher_ios_va"]} -> release={c["release_status"]}/{c["release_ios_va"]}{resolved}')
    for sym in release_known_fixed:
        lines.append(f'  {sym:75s} | address fixed to the KNOWN confirmed value (release map disagreed)')
    for sym in release_upgraded:
        lines.append(f'  {sym:75s} | release status upgraded to the matcher status at the same address')
    for sym in release_added:
        lines.append(f'  {sym:75s} | restored from release baseline (absent from current match set)')
    lines.append('')
    lines.append('## 1. Symbols')
    for tier in ('missing', 'low', 'medium', 'high', 'verified', 'skip_ios', 'data_symbol', 'android_only'):
        items = [(k, v) for k, v in sym_results.items() if v.get('status') == tier or (tier == 'data_symbol' and v.get('status') == 'data_static')]
        if not items:
            continue
        lines.append(f'### {tier.upper()} ({len(items)})')
        for sym, v in items:
            ios_va = v.get('ios_va') or '-'
            reason = v.get('reason', '')
            sites = [s if isinstance(s, str) else ':'.join(str(x) for x in s) for s in v.get('sites', [])]
            lines.append(f'  {sym:75s} | and={v.get("android_elf","-"):10s} -> ios={ios_va:12s} | {reason} | sites={sites}')
        lines.append('')

    lines.append('## 2. C Helpers & Strings')
    for k, v in c_helpers.items():
        lines.append(f'  {k:25s} | {v["status"]:8s} | and={v["android_elf"]} -> ios={v["ios_va"]}')
    for k, v in c_strings.items():
        lines.append(f'  {k:25s} | text={v["text"]!r} -> ios={v["ios_va"]}')

    lines.append('')
    lines.append('## 3. In-function offsets & word patches')
    for item in in_func_offsets:
        lines.append(
            f'  {item["label"]:52s} | {item.get("status","-"):8s} | and={item["android_elf"]} '
            f'-> ios={item.get("ios_va","-")} [{item.get("insn","-")}] expect={item.get("ios_expect","-")}'
        )

    OUT_TXT.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('Summary:', dict(counts))
    print('Wrote:', OUT_JSON)


if __name__ == '__main__':
    main()
