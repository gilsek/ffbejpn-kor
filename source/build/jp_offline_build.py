from pathlib import Path
import argparse, hashlib, json, os, re, shutil, subprocess, sys, tempfile, zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/out/jp_offline'
JP_DEC, GL_DEC = OUT / 'dec', ROOT / 'build/out/gl_offline/dec'
WORK, DIST = OUT / 'work', OUT / 'dist'
DEV_DIST = OUT / 'dist-dev'
APKTOOL = ROOT / 'build/out/apktool_3.0.3.jar'
SDK = Path.home() / 'AppData/Local/Android/Sdk/build-tools/35.0.0'
ANDROID_JAR = Path.home() / 'AppData/Local/Android/Sdk/platforms/android-36/android.jar'
KEYSTORE = Path.home() / '.android/debug.keystore'
OLD_PKG, NEW_PKG = 'com.square_enix.ffbejpn', 'com.exvius.jpkorean.app'
JPP = 'com/square_enix/ffbejpn'
ANDROID = '{http://schemas.android.com/apk/res/android}'
RUNTIME_SRC = ROOT / 'build/android_runtime/src'
DEX_TO_SMALI = ROOT / 'build/android_runtime/tools/DexToSmali.java'
RUNTIME_CLASSES = ('DataUpdates.java', 'CowCpkSeed.java', 'DataPack.java', 'PackOrder.java',
                   'DataDownloadActivity.java', 'DataDownloadService.java',
                   'UpdateProvider.java', 'AccountManagerActivity.java', 'RestartActivity.java')
RELEASE_VERSION_CODE, RELEASE_VERSION_NAME = 269, '0.2.9.2'

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common_inputs import upstream_source  # noqa: E402
import deploy_jp_frida as FRIDA  # noqa: E402


def replace_method(text, signature, body):
    pattern = r'(?m)^\.method ' + re.escape(signature) + r'\n.*?^\.end method'
    text, count = re.subn(pattern, lambda _: '.method ' + signature + '\n' + body + '\n.end method', text, flags=re.S)
    if count != 1:
        raise ValueError(f'Expected exactly one method: {signature}; found {count}')
    return text


def sub1(text, pattern, repl, what, flags=0):
    text, count = re.subn(pattern, repl, text, flags=flags)
    if count != 1:
        raise ValueError(f'Expected one {what}; found {count}')
    return text


def edit(path, fn):
    path.write_text(fn(path.read_text(encoding='utf-8')), encoding='utf-8')


def patch_java(smali):
    L = smali / 'org/cocos2dx/lib'
    edit(L / 'Cocos2dxHttpURLConnection.smali', lambda t: sub1(t,
        r'invoke-virtual \{([^}]+)\}, Ljava/net/URL;->openConnection\(\)Ljava/net/URLConnection;',
        r'invoke-static {\1}, Lcom/exvius/local/LocalGameBridge;->openConnection(Ljava/net/URL;)Ljava/net/HttpURLConnection;',
        'Cocos HTTP openConnection'))
    def downloader(t):
        t = sub1(t, r'    new-instance v0, Ld/d/a/a/a;\n.*?    iput-object v0, p0, Lorg/cocos2dx/lib/Cocos2dxDownloader;->_httpClient:Ld/d/a/a/a;',
                 '    nop', 'downloader HTTP client constructor', flags=re.S)
        return replace_method(t, 'public static createDownloader(IILjava/lang/String;I)Lorg/cocos2dx/lib/Cocos2dxDownloader;', '''    .locals 1
    new-instance v0, Lorg/cocos2dx/lib/Cocos2dxDownloader;
    invoke-direct {v0}, Lorg/cocos2dx/lib/Cocos2dxDownloader;-><init>()V
    iput p0, v0, Lorg/cocos2dx/lib/Cocos2dxDownloader;->_id:I
    iput-object p2, v0, Lorg/cocos2dx/lib/Cocos2dxDownloader;->_tempFileNameSufix:Ljava/lang/String;
    iput p3, v0, Lorg/cocos2dx/lib/Cocos2dxDownloader;->_countOfMaxProcessingTasks:I
    return-object v0''')
    edit(L / 'Cocos2dxDownloader.smali', downloader)
    edit(L / 'Cocos2dxDownloader$3.smali', lambda t: replace_method(t, 'public run()V', '''    .locals 5
    new-instance v0, Lorg/cocos2dx/lib/DownloadTask;
    invoke-direct {v0}, Lorg/cocos2dx/lib/DownloadTask;-><init>()V
    iget-object v1, p0, Lorg/cocos2dx/lib/Cocos2dxDownloader$3;->val$downloader:Lorg/cocos2dx/lib/Cocos2dxDownloader;
    invoke-static {v1}, Lorg/cocos2dx/lib/Cocos2dxDownloader;->access$400(Lorg/cocos2dx/lib/Cocos2dxDownloader;)Ljava/util/HashMap;
    move-result-object v2
    iget v3, p0, Lorg/cocos2dx/lib/Cocos2dxDownloader$3;->val$id:I
    invoke-static {v3}, Ljava/lang/Integer;->valueOf(I)Ljava/lang/Integer;
    move-result-object v4
    invoke-virtual {v2, v4, v0}, Ljava/util/HashMap;->put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;
    iget-object v2, p0, Lorg/cocos2dx/lib/Cocos2dxDownloader$3;->val$url:Ljava/lang/String;
    iget-object v4, p0, Lorg/cocos2dx/lib/Cocos2dxDownloader$3;->val$path:Ljava/lang/String;
    invoke-static {v1, v3, v2, v4}, Lcom/exvius/local/LocalCocosTasks;->load(Ljava/lang/Object;ILjava/lang/String;Ljava/lang/String;)V
    return-void'''))
    edit(L / 'Cocos2dxDownloader$4.smali', lambda t: replace_method(t, 'public run()V', '''    .locals 1
    iget-object v0, p0, Lorg/cocos2dx/lib/Cocos2dxDownloader$4;->val$downloader:Lorg/cocos2dx/lib/Cocos2dxDownloader;
    invoke-static {v0}, Lcom/exvius/local/LocalCocosTasks;->cancel(Ljava/lang/Object;)V
    return-void'''))
    edit(L / 'Cocos2dxVideoView.smali', lambda t: sub1(t,
        r'invoke-virtual \{([^}]+)\}, Landroid/media/MediaPlayer;->setDataSource\(Landroid/content/Context;Landroid/net/Uri;\)V',
        r'invoke-static {\1}, Lcom/exvius/local/LocalGameBridge;->setLocalMediaSource(Landroid/media/MediaPlayer;Landroid/content/Context;Landroid/net/Uri;)V',
        'URI video loader'))
    edit(smali / JPP / 'webview/a$b.smali', lambda t: sub1(t,
        r'invoke-virtual \{([^}]+)\}, Landroid/webkit/WebView;->postUrl\(Ljava/lang/String;\[B\)V',
        r'invoke-static {\1}, Lcom/exvius/local/LocalGameBridge;->postLocalPage(Landroid/webkit/WebView;Ljava/lang/String;[B)V',
        'web page submission'))
    for path in (smali / JPP / 'webview/a$a.smali', L / 'Cocos2dxWebView.smali'):
        edit(path, lambda t: sub1(t,
            r'(?m)^(    invoke-virtual \{([^,]+), [^}]+\}, Landroid/webkit/WebView;->setWebViewClient\(Landroid/webkit/WebViewClient;\)V)$',
            r'    invoke-static {\2}, Lcom/exvius/local/LocalGameBridge;->configureWebView(Landroid/webkit/WebView;)V\n\1',
            'web view setup'))
    intercept = '''
.method public shouldInterceptRequest(Landroid/webkit/WebView;Ljava/lang/String;)Landroid/webkit/WebResourceResponse;
    .locals 1
    invoke-static {p2}, Lcom/exvius/local/LocalGameBridge;->webResource(Ljava/lang/String;)Landroid/webkit/WebResourceResponse;
    move-result-object v0
    return-object v0
.end method

.method public shouldInterceptRequest(Landroid/webkit/WebView;Landroid/webkit/WebResourceRequest;)Landroid/webkit/WebResourceResponse;
    .locals 1
    invoke-interface {p2}, Landroid/webkit/WebResourceRequest;->getUrl()Landroid/net/Uri;
    move-result-object v0
    invoke-virtual {v0}, Landroid/net/Uri;->toString()Ljava/lang/String;
    move-result-object v0
    invoke-static {v0}, Lcom/exvius/local/LocalGameBridge;->webResource(Ljava/lang/String;)Landroid/webkit/WebResourceResponse;
    move-result-object v0
    return-object v0
.end method
'''
    for path in (smali / JPP / 'webview/b.smali', L / 'Cocos2dxWebView$Cocos2dxWebViewClient.smali'):
        t = path.read_text(encoding='utf-8')
        if 'shouldInterceptRequest(' in t:
            raise ValueError('Review existing web resource interception in ' + path.name)
        path.write_text(t + intercept, encoding='utf-8')
    edit(L / 'Cocos2dxHelper.smali', lambda t: replace_method(t, 'public static openURL(Ljava/lang/String;)Z',
                                                             '    .locals 1\n    const/4 v0, 0x0\n    return v0'))
    edit(smali / JPP / 'Lapis.smali', lambda t: replace_method(t, 'public static getNetworkState()I', '''    .locals 1
    invoke-static {}, Lcom/exvius/local/LocalGameBridge;->localDataState()I
    move-result v0
    return v0'''))
    edit(smali / JPP / 'c.smali', lambda t: replace_method(t, 'public h(Landroid/app/Activity;)V',
                                                            '    .locals 0\n    return-void'))


def merge_runtime(work, release=False):
    for i, src in enumerate(('smali_classes4', 'smali_classes5', 'smali_classes6', 'smali_classes7'), start=2):
        dst = work / f'smali_classes{i}'
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(GL_DEC / src, dst)
    if release:
        for root in work.glob('smali_classes*'):
            test = root / 'com/exvius/offline/test'
            if test.is_dir():
                shutil.rmtree(test)
    for root in work.glob('smali_classes*'):
        local = root / 'com/exvius/local'
        if not local.is_dir():
            continue
        for pattern in ('DataUpdates*.smali', 'DataPack*.smali', 'DataDownloadActivity*.smali', 'RestartActivity*.smali', 'AccountManagerActivity*.smali'):
            for path in local.glob(pattern):
                path.unlink()
    shutil.copytree(GL_DEC / 'assets/chaquopy', work / 'assets/chaquopy', dirs_exist_ok=True)
    patch_engine(work / 'assets/chaquopy/app.imy', release=release)


def install_runtime(work, manifest_url=None, assets_prefix=None, require_installed=True):
    if not ANDROID_JAR.is_file():
        raise FileNotFoundError(ANDROID_JAR)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        src = tmp / 'src'
        shutil.copytree(RUNTIME_SRC, src)
        java = src / 'com/exvius/local/DataUpdates.java'
        text = java.read_text(encoding='utf-8')
        if manifest_url:
            text = sub1(text, r'(private static final String LATEST = )"[^"]*"',
                        lambda m: m[1] + '"' + manifest_url + '"', 'LATEST constant')
        if assets_prefix:
            if not assets_prefix.endswith('/'):
                assets_prefix += '/'
            text = sub1(text, r'(private static final String ASSETS = )"[^"]*"',
                        lambda m: m[1] + '"' + assets_prefix + '"', 'ASSETS constant')
        if not require_installed:
            text = sub1(text, r'private static final boolean REQUIRE_INSTALLED = true;',
                        'private static final boolean REQUIRE_INSTALLED = false;', 'REQUIRE_INSTALLED constant')
        java.write_text(text, encoding='utf-8')
        cls, dex, tool, smali = tmp / 'cls', tmp / 'dex', tmp / 'tool', tmp / 'smali'
        for folder in (cls, dex, tool, smali):
            folder.mkdir()
        run(['javac', '-encoding', 'UTF-8', '--release', '8', '-classpath', ANDROID_JAR, '-d', cls,
             *[src / 'com/exvius/local' / name for name in RUNTIME_CLASSES]])
        run([SDK / 'd8.bat', '--release', '--min-api', '21', '--lib', ANDROID_JAR, '--output', dex,
             *sorted(map(str, cls.rglob('*.class')))])
        run(['javac', '-encoding', 'UTF-8', '--release', '8', '-classpath', APKTOOL, '-d', tool, DEX_TO_SMALI])
        java_cp = os.pathsep.join([str(APKTOOL), str(tool)])
        run(['java', '-cp', java_cp, 'DexToSmali', dex / 'classes.dex', smali])
        dst = work / 'smali_classes5/com/exvius/local'
        produced = sorted((smali / 'com/exvius/local').glob('*.smali'))
        if not produced:
            raise RuntimeError('DexToSmali produced no classes')
        for path in produced:
            shutil.copyfile(path, dst / path.name)
        print('runtime classes ->', ', '.join(p.name for p in produced))



ENGINE_SRC = upstream_source('memorial/android/src/main/python/android_game.py')
JP_VERSIONS = r'''
    # JP: the client's own registry is authoritative for EVERY table version. The Global reply templates
    # author a few Global-only versions (e.g. F_DEFINE_MST=227; JP ships 337) that the JP client would then
    # try to fetch. FORCE_TABLE_VERSIONS is the engine's existing last-applied override, read at import.
    import re as _re
    _registry = static / 'client' / 'shared_prefs' / 'gamedata.xml'
    if _registry.is_file():
        _rows = _re.findall(r'<string name="key(F_[A-Za-z0-9_]+)">(-?\d+)</string>', _registry.read_text(encoding='utf-8'))
        os.environ['FORCE_TABLE_VERSIONS'] = ','.join(n + '=' + v for n, v in _rows)
'''


JP_PRELOAD = r'''
    os.environ.setdefault('FFBE_DATA', str(root.resolve()))
    import jp_equip_grow as _jp_equip_grow
    _jp_equip_grow.install_preload()
'''


JP_TUTORIAL = r'''
    # JP VersionInfoResponse queues every supplied master, including equal versions.
    # Send pending versions only; LoginScene still checks actual local files and queues missing ones.
    import jp_versions as _jp_versions
    _jp_versions.install(native_files)
    import jp_korean as _jp_korean
    _jp_korean.install(game.server)
    # JP start-up switches, granted through the engine's own switch state (served in the 8J1R5PXG container
    # like every other switch). Ids are the JP F_DEFINE_MST values; positions agree in JP and Global F_SWITCH_MST.
    #  * TUTORIAL_END_SWITCH_ID 10003001 (type 100 bit 4): off -> LoginScene::changeNextScene calls
    #    restartMission for the suspended tutorial mission, which a new local save does not have (black screen).
    #  * UPDATE_TERMS_OF_SERVICE_SWITCH_ID 10000826 (JP; Global uses 10000140), type 10 bit 366: off ->
    #    LoginScene::isUpdatedPolicy is false, the terms web page (live notice server) is required and
    #    LoginScene::initConnect skips GetUserInfo/2/3 + GetReinforcementInfo, the user-state chain.
    from player_state import switch_position
    def _jp_startup_switches(_player):
        _granted = False
        for _sid in (10003001, 10000826):
            _pos = switch_position(_sid)
            if _pos and _player is not None and _pos[1] not in _player.switches.get(_pos[0], set()):
                _player.grant_switch(*_pos)
                _granted = True
                print('JP: start-up switch ' + str(_sid) + ' granted ' + repr(_pos), flush=True)
        return _granted
    if _jp_startup_switches(game.server.State.player):
        game.server.State.state_dirty = True
    try:
        import jp_accounts as _jp_accounts
        _jp_accounts.apply_pending_resume_clear(game.server)
    except Exception as _err:
        print('JP: pending resume clear failed: ' + repr(_err), flush=True)
    try:
        import jp_accounts as _jp_accounts
        _jp_accounts.auto_pull_on_startup(game.server, background=True)
    except Exception as _err:
        print('JP: auto-pull on startup failed: ' + repr(_err), flush=True)
    # Title New Game (build/frida/jp_title_menu.js -> LocalGameBridge.titleAction("new") -> title_action):
    # offline_menu.new_game backs the save up to state/backups/ and loads a fresh one, which lacks the start-up
    # switches above (granted only here, at engine start). Grant them again and save before the client logs in.
    _title_action = title_action
    def _jp_title_action(game, action):
        _raw = str(action)
        if _raw.lstrip().startswith('{'):
            import jp_accounts as _jp_accounts
            return _jp_accounts.handle_action(game, _raw)
        _result = _title_action(game, action)
        if _raw == 'new':
            _server = game.server
            with _server.STATE_LOCK:
                if _jp_startup_switches(_server.State.player):
                    _server.State.player.save(_server.st.STATE_FILE, force=True)
                try:
                    import jp_accounts as _jp_accounts
                    _jp_accounts.on_new_game_created(_server)
                except Exception as _err:
                    print('JP: accounts sync after new game failed: ' + repr(_err), flush=True)
            print('JP: title New Game -> fresh save with start-up switches', flush=True)
        return _result
    globals()['title_action'] = _jp_title_action
    _orig_request = request
    def _jp_request(game, method, path, body, headers):
        try:
            import jp_accounts as _jp_accounts
            _jp_accounts.wait_for_startup_pull_if_login(game.server, str(path))
        except Exception as _err:
            print('JP: wait for startup pull failed: ' + repr(_err), flush=True)
        _resp = _orig_request(game, method, path, body, headers)
        try:
            import jp_accounts as _jp_accounts
            _jp_accounts.maybe_auto_push_for_request(game.server, str(path))
        except Exception as _err:
            print('JP: checkpoint auto-push failed: ' + repr(_err), flush=True)
        return _resp
    globals()['request'] = _jp_request
    # JP-only reply group: UserTermsOfServiceInfoResponse (GameResponseFactory tag ApeF67xo, field 73b1uBje ->
    # UserTermsOfServiceInfo+0x21). LoginScene::isUpdatedPolicy checks it FIRST, at LoginScene::initConnect,
    # before DefineMst (and so the terms switch above) is loaded. 1 = terms accepted. Global has no such group.
    _replies = game.server.State.replies
    _init = _replies.get('75fYdNxq')
    if isinstance(_init, dict) and 'ApeF67xo' not in _init:
        _replies['75fYdNxq'] = dict(_init, ApeF67xo=[{'73b1uBje': '1'}])
        print('JP: Initialize reply carries ApeF67xo terms-accepted', flush=True)
    # Summon list banner. Global 9.0.0 splits GachaScheduleMst.bannerInfo (4yT7FUqj) "<list>,0:<detail>" into a
    # bare list slot and a detail vector (engine _gacha_schedule_banner_string). JP 11.0.0 keeps ONE string and
    # GachaTopScene::setListLayout passes it whole to FileUtils::fullPathForFilename (traced 2026-11-08), so the
    # mixed form names no file and the list row draws nothing. Serve the bare list image for JP.
    # Challenge "clear without continuing": JP MissionEnd has no continue-count group, so count the
    # start/continue requests in the engine (build/engine_overlay/jp_mission.py).
    import jp_mission as _jp_mission
    _jp_mission.install(game.server.st.STATE_FILE, game.server.STATE_LOCK)
    # Mailbox: the Global daily 8th-anniversary ticket (item 1209002123) is not in JP F_ITEM_MST and crashes the
    # JP mail list; stop issuing it and drop existing ones (build/engine_overlay/jp_mail.py).
    import jp_mail as _jp_mail
    _jp_mail.install(game.server)
    # Other Global-engine -> JP reply differences (special-challenge titles, ...): build/engine_overlay/jp_compat.py.
    import jp_compat as _jp_compat
    _jp_compat.install(game.server)
    import ffbe_gacha as _fg
    import jp_gacha as _jp_gacha
    _jp_gacha.install(_fg)
    _fg._gacha_schedule_banner_string = lambda banner, detail='', extras=(): banner or _fg.GACHA_DEFAULT_BANNER_ART
    print('JP: gacha schedule bannerInfo = bare list image', flush=True)
    # Summon effect pattern (zoU5J3Kq). The engine picks it from the GLOBAL F_GACHA_EFFECT_PATTERN_MST (69 rows,
    # e.g. NV -> 20), but the JP client looks it up in the JP table (1473 rows; 20 does not exist there) and shows
    # 召喚演出の再生に失敗しました. Use the JP generic rows (gachaId 0, group 200010 = standard summon, the
    # heaviest weight per rarity; 6 has none in that group -> the 5 row) and JP Vision Card group 200011
    # (ids 6210..6215 = card rarity 1..6). Source: JP F_GACHA_EFFECT_PATTERN_MST (ffbejpdata), 2026-11-08.
    # Weighted like the original: (pattern id, weight ixDq7yJ8) of the JP generic rows per rarity.
    # Upgrade animation only from one rarity below, 1% (user decision 2026-11-20; was the original weights 2026-11-08).
    import player_state as _ps, random as _rnd
    _JP_PATTERN = {1: [('12', 100)], 2: [('13', 100)], 3: [('6200', 100)], 4: [('6201', 99), ('6202', 1)],
                   5: [('6203', 99), ('6205', 1)], 6: [('6203', 99), ('6205', 1)],
                   7: [('6206', 99), ('6209', 1)],
                   8: [('6228', 99), ('6227', 1)]}
    def _jp_pattern(rarity, gacha_id=None):
        rows = _JP_PATTERN.get(int(rarity or 1), _JP_PATTERN[5])
        return _rnd.choices([p for p, _ in rows], weights=[w for _, w in rows])[0]
    _ps.effect_pattern_for = _jp_pattern
    _fg.VC_EFFECT_PATTERN_BASE = 6209
    print('JP: gacha effect patterns from the JP table (weighted)', flush=True)
    # Summon archive groups: Global seasons 1-4 + JP Season 5 (from 2024-12-27; JP banners carry 'season').
    import gacha_archive as _ga
    # JP 11.0.0 has three summon tabs (GachaMst::isPayType / isFreeType / isExchangeType) and no Global
    # "Limited Time" tab: file Global event code 50 on the pay tab. JP box code 7 is FREE.
    _wire = _ga.wire_type
    _ga.wire_type = lambda banner, code: _jp_gacha.wire_type(banner, code, _wire)
    if not any(k == 'season5' for k, _ in _ga.GROUPS):
        _ga.GROUPS = tuple(g for g in _ga.GROUPS if g[0] != 'collaborations') + (('season5', 'Season 5'),) + \
            tuple(g for g in _ga.GROUPS if g[0] == 'collaborations')
    # Global banner art map / dims / area CPK map / rm areas (stat-stamp cached atomic sync on boot).
    import os as _os, json as _json, ffbe_config as _cfg
    _sync_stamp_path = str(root / 'jp_tutorial_sync.stamp.json')
    try:
        with open(_sync_stamp_path, 'r', encoding='utf-8') as _stf:
            _sync_stamp = _json.load(_stf)
        if not isinstance(_sync_stamp, dict):
            _sync_stamp = {}
    except (OSError, ValueError):
        _sync_stamp = {}
    _sync_dirty = [False]

    def _jp_sync_stat(_path):
        _st = _os.stat(_path)
        _sig = [_st.st_size, _st.st_mtime_ns, _st.st_ctime_ns, _st.st_dev, _st.st_ino]
        # Android ctime tracks writes even when mtime is restored. On Windows
        # ctime is creation time and cannot detect an in-place edit.
        if _os.name == 'nt':
            import hashlib as _hashlib
            with open(_path, 'rb') as _fh:
                _sig.append(_hashlib.sha256(_fh.read()).hexdigest())
        return _sig

    def _jp_sync_one(_src, _dst, _key, _label):
        if not _os.path.isfile(_src):
            return
        _src_sig = _jp_sync_stat(_src)
        _dst_sig = _jp_sync_stat(_dst) if _os.path.isfile(_dst) else None
        if _dst_sig and _sync_stamp.get(_key) == [_src_sig, _dst_sig]:
            return
        with open(_src, 'rb') as _fh:
            _data = _fh.read()
        _need = True
        if _dst_sig and _dst_sig[0] == len(_data):
            with open(_dst, 'rb') as _fh:
                _need = _fh.read() != _data
        if _need:
            _os.makedirs(_os.path.dirname(_dst), exist_ok=True)
            _tmp = _dst + '.tmp'
            try:
                with open(_tmp, 'wb') as _fh:
                    _fh.write(_data)
                _os.replace(_tmp, _dst)
            finally:
                try:
                    _os.remove(_tmp)
                except OSError:
                    pass
            _dst_sig = _jp_sync_stat(_dst)
            print('JP: ' + _label + ' -> ' + _dst, flush=True)
        _sync_stamp[_key] = [_src_sig, _dst_sig]
        _sync_dirty[0] = True

    for _fname, _label in (
        ('jp_banner_art.json', 'banner art map'),
        ('jp_art_dims.json', 'banner art dims'),
        ('area_resource_cpk.json', 'area resource cpk map'),
        ('jp_rm_areas.json', 'rm area list'),
    ):
        _jp_sync_one(_os.path.join(_cfg.HERE, _fname), str(root / _fname), 'root:' + _fname, _label)
    _banner_dir = root / 'data' / 'static' / 'client' / 'files' / 'ko' / 'vortex_banner'
    _banner_restore = _os.path.join(_cfg.HERE, 'banner_restore')
    for _fname in sorted(_os.listdir(_banner_restore)) if _os.path.isdir(_banner_restore) else ():
        if not _fname.endswith('.png'):
            continue
        try:
            _jp_sync_one(_os.path.join(_banner_restore, _fname), str(_banner_dir / _fname),
                         'restore:' + _fname, 'restored banner')
        except Exception as _exc:  # noqa: BLE001
            print('JP: banner restore skipped (%r)' % (_exc,), flush=True)
    _banner_ko = _os.path.join(_cfg.HERE, 'banner_ko')
    for _fname in sorted(_os.listdir(_banner_ko)) if _os.path.isdir(_banner_ko) else ():
        if not _fname.endswith('.png'):
            continue
        _jp_sync_one(_os.path.join(_banner_ko, _fname), str(_banner_dir / _fname), 'bko:' + _fname, 'locked banner')
    _ui_ko_dir = root / 'ui_ko'
    _banner_ui = _os.path.join(_cfg.HERE, 'banner_ko_ui')
    for _fname in sorted(_os.listdir(_banner_ui)) if _os.path.isdir(_banner_ui) else ():
        if not _fname.endswith('.png'):
            continue
        _jp_sync_one(_os.path.join(_banner_ui, _fname), str(_ui_ko_dir / _fname), 'bui:' + _fname, 'locked ui banner')
    _morale_dir = root / 'ui_ko' / 'morale'
    _morale_src = _os.path.join(_cfg.HERE, 'morale_ko')
    if _os.path.isdir(_morale_src):
        _os.makedirs(str(_morale_dir), exist_ok=True)
        for _fname in sorted(_os.listdir(_morale_src)):
            if not (_fname.endswith('.png') or _fname.endswith('.fnt')):
                continue
            _jp_sync_one(_os.path.join(_morale_src, _fname), str(_morale_dir / _fname),
                         'morale:' + _fname, 'morale asset')
    if _sync_dirty[0]:
        try:
            with open(_sync_stamp_path + '.tmp', 'w', encoding='utf-8') as _stf:
                _json.dump(_sync_stamp, _stf, separators=(',', ':'))
            _os.replace(_sync_stamp_path + '.tmp', _sync_stamp_path)
        except OSError:
            pass

    def _patch_raid_coin_mst(_static_dir=None, _native_files_dir=None):
        import sys as _sys
        _patch_path = _os.path.join(_cfg.HERE, 'raid_coin_mst_patch.json')
        if not _os.path.isfile(_patch_path):
            return
        with open(_patch_path, 'r', encoding='utf-8') as _pf:
            _patch = json.load(_pf)
        _rows = _patch.get('rows') or []
        if not _rows:
            return
        _nd_name = _patch.get('ndjson_file', 'F_ITEM_MST.ndjson')
        _dat_name = _patch.get('mst_file', 'Ver982_1CUX0Qwr.dat')
        _nd_cands = []
        _env_mst = _os.environ.get('MST_DIR')
        if _env_mst:
            _nd_cands.append(Path(_env_mst) / _nd_name)
        if _static_dir:
            _nd_cands.append(Path(_static_dir) / 'mst_decoded' / _nd_name)
        _nd_cands.append(root / 'data' / 'static' / 'mst_decoded' / _nd_name)
        _nd_cands.append(root / 'static' / 'mst_decoded' / _nd_name)
        _dat_cands = []
        if _native_files_dir:
            _nf = Path(_native_files_dir)
            _dat_cands.append(_nf / _dat_name)
            _dat_cands.append(_nf / 'mst' / _dat_name)
        _dat_cands.append(root / 'data' / 'res' / 'mst' / _dat_name)
        _dat_cands.append(root / 'res' / 'mst' / _dat_name)
        _stamp_path = root / 'raid_coin_mst.stamp.json'

        def _raid_sig():
            try:
                from jp_fast_index import module_code_digest
                _sig = ['raid_coin_mst_v2', module_code_digest(__file__, __name__, getattr(globals().get('__spec__'), 'loader', None) or globals().get('__loader__')).hex()]
            except (ImportError, OSError) as exc:
                print('JP_RAID_COIN_MST sig_err=' + repr(exc), flush=True)
                return None
            for _candidate in [Path(_patch_path), *_nd_cands, *_dat_cands]:
                try:
                    _value = _jp_sync_stat(_candidate)
                    if not _value[0]:
                        return None
                except FileNotFoundError:
                    _value = None
                except OSError:
                    return None
                _sig.append([str(_candidate), _value])
            return _sig

        _before = _raid_sig()
        try:
            if _before and json.loads(_stamp_path.read_bytes()) == _before:
                print('JP_RAID_COIN_MST fast_stamp_hit', flush=True)
                return
        except (OSError, ValueError, RecursionError):
            pass
        _failed = False
        _seen_nd = set()
        for _p in _nd_cands:
            try:
                if not _p.is_file():
                    continue
                _rp = _os.path.realpath(str(_p))
                if _rp in _seen_nd:
                    continue
                _seen_nd.add(_rp)
                _raw = _p.read_bytes()
                _nl = b'\r\n' if b'\r\n' in _raw else b'\n'
                _lines = _raw.decode('utf-8').splitlines()
                _existing_ids = set()
                for _ln in _lines:
                    _s = _ln.strip()
                    if not _s:
                        continue
                    try:
                        _obj = json.loads(_s)
                        _idv = _obj.get('tL6G9egd')
                        if _idv is not None:
                            _existing_ids.add(str(_idv))
                    except Exception:
                        pass
                _add = [
                    _r['ndjson_line'].encode('utf-8')
                    for _r in _rows
                    if str(_r['id']) not in _existing_ids
                ]
                if _add:
                    _sep = b'' if (not _raw or _raw.endswith(b'\n')) else _nl
                    _new_raw = _raw + _sep + _nl.join(_add) + _nl
                    _tmp = str(_p) + '.tmp'
                    with open(_tmp, 'wb') as _tf:
                        _tf.write(_new_raw)
                    _os.replace(_tmp, str(_p))
                    print(f'JP_RAID_COIN_MST ndjson patched + {len(_add)} -> {_p}', flush=True)
                else:
                    print(f'JP_RAID_COIN_MST ndjson up-to-date -> {_p}', flush=True)
            except Exception as _nd_exc:  # noqa: BLE001
                _failed = True
                _sys.stderr.write(f'JP_RAID_COIN_MST ndjson failed -> {_p}: {_nd_exc!r}\n')
                _sys.stderr.flush()
        _seen_dat = set()
        for _p in _dat_cands:
            try:
                if not _p.is_file():
                    continue
                _rp = _os.path.realpath(str(_p))
                if _rp in _seen_dat:
                    continue
                _seen_dat.add(_rp)
                _raw = _p.read_bytes()
                _nl = b'\r\n' if b'\r\n' in _raw else b'\n'
                _existing = set(_ln.strip() for _ln in _raw.decode('ascii', errors='ignore').splitlines() if _ln.strip())
                _add = [
                    _r['dat_line'].encode('ascii')
                    for _r in _rows
                    if _r['dat_line'].strip() not in _existing
                ]
                if _add:
                    _sep = b'' if (not _raw or _raw.endswith(b'\n')) else _nl
                    _new_raw = _raw + _sep + _nl.join(_add) + _nl
                    _tmp = str(_p) + '.tmp'
                    with open(_tmp, 'wb') as _tf:
                        _tf.write(_new_raw)
                    _os.replace(_tmp, str(_p))
                    print(f'JP_RAID_COIN_MST dat patched + {len(_add)} -> {_p}', flush=True)
                else:
                    print(f'JP_RAID_COIN_MST dat up-to-date -> {_p}', flush=True)
            except Exception as _dat_exc:  # noqa: BLE001
                _failed = True
                _sys.stderr.write(f'JP_RAID_COIN_MST dat failed -> {_p}: {_dat_exc!r}\n')
                _sys.stderr.flush()
        if not _failed and (_seen_nd or _seen_dat):
            try:
                from jp_fast_index import atomic
                _after = _raid_sig()
                if _after and _before and _before[:3] == _after[:3]:
                    atomic(_stamp_path, json.dumps(_after).encode())
            except (OSError, ImportError):
                pass
    try:
        _patch_raid_coin_mst(static, native_files)
    except Exception as _rc_exc:  # noqa: BLE001
        print('JP_RAID_COIN_MST skipped (%r)' % (_rc_exc,), flush=True)
''' + r'''
    # CoW screens (build/static_patch/src/jp_cow.c) ask through LocalGameBridge.shopArchive("cow_top:<area>"):
    # shopArchive is the only String(String) bridge the C side reaches without new Java (build/engine_overlay/jp_cow_ui.py).
    try:
        import jp_cow_ui as _jp_cow_ui_boot
        _jp_cow_ui_boot.install_cow_party_bridge()
    except Exception as _cow_boot_err:
        print('JP: cow party bridge boot skipped: ' + repr(_cow_boot_err), flush=True)
    _shop_archive = shop_archive
    def _jp_shop_archive(game, selection=''):
        _sel = str(selection)
        if _sel.startswith('cow_'):
            import jp_cow_ui as _jp_cow_ui
            try:
                with game.server.STATE_LOCK:
                    _row = getattr(_ps, 'mission_row', None)
                    _jp_cow_ui.set_state_file(getattr(getattr(game.server, 'st', None), 'STATE_FILE', None))
                    return json.dumps(_jp_cow_ui.handle(game.server.State.player, _sel, _row), ensure_ascii=False)
            except Exception as _err:
                print('JP: ' + _sel + ' failed: ' + repr(_err), flush=True)
                return json.dumps({'ok': 0, 'error': repr(_err)})
        return _shop_archive(game, selection)
    globals()['shop_archive'] = _jp_shop_archive
'''


def patch_engine(imy, release=False):
    src = ENGINE_SRC.read_text(encoding='utf-8')
    anchor = "    root = Path(writable_root)\n"
    if src.count(anchor) != 1:
        raise ValueError('android_game.start layout changed')
    src = src.replace(anchor, JP_VERSIONS + anchor)
    anchor = "    from local_game import LocalGame\n"
    if src.count(anchor) != 1:
        raise ValueError('android_game.start LocalGame import line changed')
    preload = JP_PRELOAD
    if release:
        preload += "    os.environ['EXVKR_RELEASE'] = '1'\n"
    src = src.replace(anchor, preload + anchor)
    anchor = "    game = LocalGame(root)\n"
    if src.count(anchor) != 1:
        raise ValueError('android_game.start LocalGame line changed')
    src = src.replace(anchor, anchor + JP_TUTORIAL)
    tmp = imy.with_suffix('.new')
    overlay_dir = ROOT / 'build/engine_overlay'
    overlay = {
        p.relative_to(overlay_dir).as_posix(): p.read_bytes()
        for p in sorted(overlay_dir.rglob('*'))
        if p.is_file()
        and '__pycache__' not in p.relative_to(overlay_dir).parts
        and p.relative_to(overlay_dir).parts[0] != 'tests'
        and p.suffix != '.pyc'
    }
    overlay['exvkr_app_version.txt'] = RELEASE_VERSION_NAME.encode('utf-8')
    with zipfile.ZipFile(imy) as zin, zipfile.ZipFile(tmp, 'w', zipfile.ZIP_DEFLATED) as zout:
        for info in zin.infolist():
            if info.filename in overlay:
                zout.writestr(info.filename, overlay.pop(info.filename))
            elif info.filename != 'android_game.pyc':
                zout.writestr(info, zin.read(info.filename))
        for name, data in overlay.items():
            zout.writestr(name, data)
        print('engine overlay applied')
        zout.writestr('android_game.py', src)
    tmp.replace(imy)
    build_json_path = imy.parent / 'build.json'
    if build_json_path.is_file():
        bj = json.loads(build_json_path.read_text(encoding='utf-8'))
        bj.setdefault('assets', {})['app.imy'] = hashlib.sha1(imy.read_bytes()).hexdigest()
        build_json_path.write_text(json.dumps(bj, indent=4) + '\n', encoding='utf-8')


def engine_data():
    static = OUT / 'engine/static'
    if not (static / 'mst_decoded/F_UNIT_MST.ndjson').is_file():
        raise FileNotFoundError('extract static/ from the Global data release into ' + str(static))
    rows = json.loads((ROOT / 'translations/server/replies/InitializeRequest.json').read_text(encoding='utf-8'))['c1qYg84Q']
    prefs = static / 'client/shared_prefs'
    prefs.mkdir(parents=True, exist_ok=True)
    body = ''.join(f'<string name="key{r["a4hXTIm0"]}">{r["wM9AfX6I"]}</string>' for r in rows)
    (prefs / 'gamedata.xml').write_text("<?xml version='1.0' encoding='utf-8'?>\n<map>" + body + '</map>\n', encoding='utf-8')
    print('JP version registry rows:', len(rows))


KO_FONT = OUT.parent / 'ko_font/ko_game_font.ttf'
KO_UI_FONT = OUT.parent / 'ko_font/ko_ui_font.ttf'


def apply_ko_font(work):
    if not KO_FONT.is_file():
        print('Korean font not built (python -E -P build/make_ko_font.py); JP fonts kept')
        return
    ui_src = KO_UI_FONT if KO_UI_FONT.is_file() else KO_FONT
    shutil.copyfile(ui_src, work / 'assets/font/TT_RodinCattleya-B.ttf')
    shutil.copyfile(KO_FONT, work / 'assets/font/FOT-SkipStd-E.otf')
    print('Korean font -> TT_RodinCattleya-B.ttf:', ui_src.stat().st_size,
          'bytes; FOT-SkipStd-E.otf:', KO_FONT.stat().st_size, 'bytes')


KO_UI = Path(os.environ['KO_UI_DIR']) if os.environ.get('KO_UI_DIR') else OUT.parent / 'ko_ui'


COW_CPK = ROOT / 'build/out/cow_ref/tfa_cow.cpk'


def bundle_cow_cpk(work, src=None):
    """Bundle tfa_cow.cpk as assets/cpk/tfa_cow.cpk (stored) for DataUpdates.seedCowCpk."""
    src = COW_CPK if src is None else Path(src)
    if not src.is_file():
        raise FileNotFoundError('tfa_cow.cpk missing: ' + str(src))
    dst = work / 'assets/cpk/tfa_cow.cpk'
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dst)
    yml = work / 'apktool.yml'
    if yml.is_file():
        text = yml.read_text(encoding='utf-8')
        entry = '- assets/cpk/tfa_cow.cpk'
        lines = text.splitlines()
        if entry not in lines:
            idx = max((i for i, line in enumerate(lines) if line.startswith('- ')), default=-1)
            lines.insert(idx + 1, entry)
            yml.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print('CoW CPK -> assets/cpk/tfa_cow.cpk', dst.stat().st_size, 'bytes')
    return dst


def apply_ko_ui(work):
    for name in ('common.cpk', 'resources.cpk', 'layout.cpk', 'spritestudio.cpk'):
        src = KO_UI / name
        if not src.is_file():
            print('Korean UI not built (python -I build/apply_ko_ui.py); JP', name, 'kept')
            continue
        if name == 'layout.cpk':
            import apply_ko_ui as _ko_ui
            _ko_ui.check_battle_common_layout_cpk(src)
        shutil.copyfile(src, work / 'assets/cpk' / name)
        print('Korean UI ->', 'assets/cpk/' + name, src.stat().st_size, 'bytes')


RELEASE_PERMISSIONS = (
    '<uses-permission android:name="android.permission.FOREGROUND_SERVICE_DATA_SYNC"/>'
    '<uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES"/>')
RELEASE_COMPONENTS = (
    '<service android:exported="false" android:name="com.exvius.local.DataDownloadService"'
    ' android:foregroundServiceType="dataSync"/>'
    '<activity android:configChanges="keyboardHidden|orientation|screenSize" android:exported="true"'
    ' android:label="Exvius KR" android:name="com.exvius.local.DataDownloadActivity"'
    ' android:screenOrientation="portrait" android:theme="@android:style/Theme.NoTitleBar.Fullscreen">'
    '<intent-filter><action android:name="android.intent.action.MAIN"/>'
    '<category android:name="android.intent.category.LAUNCHER"/></intent-filter></activity>'
    '<activity android:exported="false" android:name="com.exvius.local.RestartActivity"'
    ' android:process=":restart" android:taskAffinity="" android:noHistory="true"'
    ' android:excludeFromRecents="true" android:theme="@android:style/Theme.Translucent.NoTitleBar"/>'
    '<provider android:authorities="__PKG__.updates" android:exported="false"'
    ' android:grantUriPermissions="true" android:name="com.exvius.local.UpdateProvider"/>')
FILE_PATHS_XML = '''<?xml version="1.0" encoding="utf-8"?>
<paths>
    <files-path name="updates" path="exvius/updates/"/>
</paths>
'''


def patch_manifest(work, release=False, allow_cleartext=False):
    path = work / 'AndroidManifest.xml'
    t = path.read_text(encoding='utf-8')
    providers = (f'<provider android:authorities="{NEW_PKG}.localgame" android:exported="false" android:initOrder="2147483647" '
                 f'android:name="com.exvius.local.LocalGameProvider"/>'
                 f'<activity android:configChanges="keyboardHidden|orientation|screenSize" android:exported="false" '
                 f'android:name="com.exvius.local.AccountManagerActivity" '
                 f'android:theme="@android:style/Theme.NoTitleBar.Fullscreen"/>')
    if not release:
        providers = (f'<provider android:authorities="{NEW_PKG}.init" android:exported="false" android:initOrder="2147483647" '
                     f'android:name="com.exvius.offline.test.TestInitProvider"/>' + providers)
    if release:
        extra = ' android:pageSizeCompat="enabled"'
        if allow_cleartext:
            extra += ' android:usesCleartextTraffic="true"'
            nsc = work / 'res/xml/network_security_config.xml'
            edit(nsc, lambda s: s.replace('</network-security-config>',
                 '    <domain-config cleartextTrafficPermitted="true">\n'
                 '        <domain includeSubdomains="false">127.0.0.1</domain>\n'
                 '    </domain-config>\n</network-security-config>'))
        t = sub1(t, r'(<application [^>]*?)( android:debuggable="[^"]*")?(\s*>)',
                 lambda m: m[1] + extra + m[3], '<application> tag')
        t = sub1(t, r'\s*android:requiredSplitTypes="[^"]*"', '', 'requiredSplitTypes attribute')
        t = sub1(t, r'\s*android:splitTypes="[^"]*"', '', 'splitTypes attribute')
        t = sub1(t, r'\s*<meta-data android:name="com\.android\.vending\.splits\.required"[^>]*/>',
                 '', 'com.android.vending.splits.required meta-data')
        t = sub1(t, r'\s*<meta-data android:name="com\.android\.vending\.splits"[^>]*/>',
                 '', 'com.android.vending.splits meta-data')
        t = sub1(t, r'\s*<provider\b[^>]*android:name="com\.google\.android\.gms\.ads\.MobileAdsInitProvider"[^>]*/>',
                 '', 'MobileAdsInitProvider')
        t = t.replace('android:label="FFBE"', 'android:label="Exvius KR"')
        t = sub1(t, r'\s*<intent-filter>\s*<action android:name="android\.intent\.action\.MAIN"/>\s*'
                    r'<category android:name="android\.intent\.category\.LAUNCHER"/>\s*</intent-filter>',
                 '', 'Lapis launcher filter')
        t = sub1(t, r'(<uses-permission android:name="android\.permission\.POST_NOTIFICATIONS"/>)',
                 lambda m: m[1] + RELEASE_PERMISSIONS, 'POST_NOTIFICATIONS tag')
        t = sub1(t, r'</application>', providers + RELEASE_COMPONENTS.replace('__PKG__', NEW_PKG) + '</application>', '</application>')
        xml = work / 'res/xml/exvius_file_paths.xml'
        xml.parent.mkdir(parents=True, exist_ok=True)
        xml.write_text(FILE_PATHS_XML, encoding='utf-8')
    else:
        t = sub1(t, r'(<application [^>]*?)( android:debuggable="[^"]*")?(\s*>)',
                 lambda m: m[1] + ' android:debuggable="true"' + m[3], '<application> tag')
        t = t.replace('android:label="FFBE"', 'android:label="Exvius KR 개발"')
        t = sub1(t, r'</application>', providers + '</application>', '</application>')
    path.write_text(t, encoding='utf-8')
    yml = work / 'apktool.yml'
    if release:
        edit(yml, lambda s: s.replace('versionCode: 193', f'versionCode: {RELEASE_VERSION_CODE}')
             .replace('versionName: 11.0.0', f'versionName: {RELEASE_VERSION_NAME}'))
    else:
        edit(yml, lambda s: s.replace('versionName: 11.0.0', 'versionName: 11.0.0-offline'))


PUBLIC_RE = re.compile(r'<public type="([^"]+)" name="([^"]+)"(?: id="(0x[0-9a-f]+)")?')
RESOURCE_EXTS = ('.9.png', '.png', '.xml', '.jpg', '.jpeg', '.webp')


def merge_split_resources(work):
    split = OUT / 'orig/split_config.xhdpi.apk'
    if not split.is_file():
        raise FileNotFoundError(split)
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        run(['java', '-jar', APKTOOL, 'd', '-s', '-f', '-o', tmp / 'dec', split])
        dec_res = tmp / 'dec/res'
        pub_path = work / 'res/values/public.xml'
        pub_text = pub_path.read_text(encoding='utf-8')
        have = {(t, n) for t, n, _ in PUBLIC_RE.findall(pub_text) if _}
        split_ids = {(t, n): i for t, n, i in PUBLIC_RE.findall((dec_res / 'values/public.xml').read_text(encoding='utf-8')) if i}
        copied, pinned = [], []
        for folder in sorted(p for p in dec_res.iterdir() if p.is_dir() and p.name != 'values'):
            ftype = folder.name.split('-', 1)[0]
            target = work / 'res' / folder.name
            target.mkdir(parents=True, exist_ok=True)
            for src in sorted(folder.iterdir()):
                if not src.is_file():
                    continue
                name = src.name
                for ext in RESOURCE_EXTS:
                    if name.endswith(ext):
                        name = name[:-len(ext)]
                        break
                key = (ftype, name)
                if key not in split_ids:
                    raise ValueError(f'{split.name}: no resource id for {key}')
                dst = target / src.name
                if not dst.exists():
                    shutil.copyfile(src, dst)
                    copied.append(f'{folder.name}/{src.name}')
                if key not in have:
                    pub_text = pub_text.replace('</resources>',
                        f'    <public type="{key[0]}" name="{key[1]}" id="{split_ids[key]}" />\n</resources>')
                    have.add(key)
                    pinned.append(f'{key[0]}/{key[1]}={split_ids[key]}')
        if not copied:
            raise ValueError(f'{split.name}: nothing to merge (already merged?)')
        pub_path.write_text(pub_text, encoding='utf-8')
    print(f'xhdpi split -> WORK: {len(copied)} files, {len(pinned)} resource ids pinned: '
          + ', '.join(pinned), flush=True)


def merge_native_libs(base_apk, native_apk, out):
    added = 0
    with zipfile.ZipFile(base_apk) as base, zipfile.ZipFile(native_apk) as native, \
            zipfile.ZipFile(out, 'w') as zout:
        names = set()
        for info in base.infolist():
            if info.filename.startswith('lib/'):
                raise ValueError(f'{base_apk.name} already contains {info.filename}')
            zi = zipfile.ZipInfo(info.filename, info.date_time)
            zi.compress_type = info.compress_type
            zi.external_attr = info.external_attr
            zout.writestr(zi, base.read(info.filename))
            names.add(info.filename)
        for info in native.infolist():
            if not info.filename.startswith('lib/'):
                continue
            if info.filename in names:
                raise ValueError(f'duplicate entry {info.filename}')
            zi = zipfile.ZipInfo(info.filename, info.date_time)
            zi.compress_type = zipfile.ZIP_STORED
            zi.external_attr = info.external_attr
            zout.writestr(zi, native.read(info.filename))
            names.add(info.filename)
            added += 1
    if added == 0:
        raise ValueError(f'{native_apk.name} contributed no lib/ entries')
    print(f'universal APK: {added} native libraries merged into {out.name} (STORED)', flush=True)


def run(cmd, **kw):
    print('$', ' '.join(map(str, cmd))[:200], flush=True)
    subprocess.run([str(c) for c in cmd], check=True, **kw)


def rename(src, dst, version_code=None):
    cmd = [sys.executable, '-I', ROOT / 'build/rename_package.py', src, dst, OLD_PKG, NEW_PKG]
    run(cmd + ([version_code] if version_code else []))


def align_sign(unsigned, final):
    aligned = final.with_suffix('.aligned.apk')
    run([SDK / 'zipalign.exe', '-f', '-p', '4', unsigned, aligned])
    run([SDK / 'apksigner.bat', 'sign', '--ks', KEYSTORE, '--ks-pass', 'pass:android', '--key-pass', 'pass:android',
         '--out', final, aligned], shell=False)
    aligned.unlink()


def build_native_split(script_path, release=False):
    src = OUT / 'orig/split_config.arm64_v8a.apk'
    out = OUT / 'tmp_arm64.apk'
    gl_lib = GL_DEC / 'lib/arm64-v8a'
    skip = {'libgame.so', 'libbacktrace-native.so', 'libcrashpad_handler.so', 'libexviustest.js.so', 'libexviustest.config.so'}
    if release:
        skip.add('libexviustest.so')
    with zipfile.ZipFile(src) as zin, zipfile.ZipFile(out, 'w') as zout:
        for info in zin.infolist():
            if info.filename.startswith('META-INF/') or info.filename == 'stamp-cert-sha256':
                continue
            zout.writestr(info, zin.read(info.filename))
        for lib in sorted(gl_lib.iterdir()):
            if lib.name in skip:
                continue
            name = 'lib/arm64-v8a/' + lib.name
            zout.write(lib, name, compress_type=zipfile.ZIP_STORED)
        if not release:
            cfg = {'interaction': {'type': 'script', 'path': script_path, 'on_change': 'reload'}, 'runtime': 'qjs'}
            zout.writestr(zipfile.ZipInfo('lib/arm64-v8a/libexviustest.config.so'), json.dumps(cfg, indent=2))
    return out


DEV_GADGETS = ('lib/arm64-v8a/libexviustest.so', 'lib/arm64-v8a/libexviustest.config.so')


def apply_dev_static_patch(split_apk):
    sys.path.insert(0, str(ROOT / 'build/static_patch'))
    import build_static_patch as SP  # noqa: E402
    out = OUT / 'tmp_arm64.static.apk'
    expected = SP.patch_apk_unsigned(split_apk, out)
    print('dev static patch: libgame', expected['libgame'][:16], 'shim', expected['libexvkr'][:16], flush=True)
    return out, expected


def apply_dev_fast_decode(parts):
    stage, out = OUT / 'dev_stage', OUT / 'dev_stage_out'
    for path in (stage, out):
        if path.exists():
            shutil.rmtree(path)
    stage.mkdir(parents=True)
    for key, src in parts.items():
        shutil.copyfile(src, stage / f'{key}.apk')
    run([sys.executable, '-I', '-X', 'utf8', ROOT / 'build/patch_jp_fast_decode.py',
         '--source', stage, '--out', out])
    result = {key: out / f'{key}.apk' for key in parts}
    missing = [str(p) for p in result.values() if not p.is_file()]
    if missing:
        raise RuntimeError('FastDecode stage did not produce: ' + ', '.join(missing))
    return result


def check_dev_apks(dist, expected=None, fast_decode=False):
    split = dist / 'split_config.arm64_v8a.apk'
    with zipfile.ZipFile(split) as z:
        names = set(z.namelist())
        for name in DEV_GADGETS:
            if name not in names:
                raise RuntimeError(f'{split.name}: Frida Gadget entry missing: {name}')
        if expected:
            for key in ('libgame', 'libexvkr'):
                entry = f'lib/arm64-v8a/{key}.so'
                if entry not in names:
                    raise RuntimeError(f'{split.name}: static patch entry missing: {entry}')
                got = hashlib.sha256(z.read(entry)).hexdigest()
                if got != expected[key]:
                    raise RuntimeError(f'{split.name}: {key} sha256 {got[:16]} != expected {expected[key][:16]}')
    base = dist / 'base.apk'
    with zipfile.ZipFile(base) as z:
        names = set(z.namelist())
    if fast_decode and 'classes6.dex' not in names:
        raise RuntimeError(f'{base.name}: FastDecode classes6.dex missing')
    print('dev check:', 'static patch OK' if expected else 'no static patch (--no-static-patch)',
          '| Frida Gadget OK | FastDecode', 'OK' if fast_decode else 'off', flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--script-path', default='/data/local/tmp/frida_script.js',
                    help='Frida Gadget script location on the device (dev: pushed with adb).')
    ap.add_argument('--release', action='store_true',
                    help='distribution build: download activity launcher, debuggable off, no Frida Gadget '
                         '(static patch only).')
    ap.add_argument('--manifest-url', help='override DataUpdates.LATEST (local test manifest server).')
    ap.add_argument('--assets-prefix', help='override DataUpdates.ASSETS (local test asset server).')
    ap.add_argument('--allow-cleartext', action='store_true',
                    help='usesCleartextTraffic for a local http test build (release only).')
    ap.add_argument('--no-static-patch', action='store_true',
                    help='dev: do not replace libgame.so / add libexvkr.so (Frida-only app).')
    ap.add_argument('--no-fast-decode', action='store_true',
                    help='dev: do not add the FastDecode classes6.dex patch to the base APK.')
    args = ap.parse_args()
    if args.release and (args.no_static_patch or args.no_fast_decode):
        ap.error('--no-static-patch/--no-fast-decode are dev-build options (release builds patch elsewhere)')
    if args.release:
        global NEW_PKG
        NEW_PKG = FRIDA.RELEASE_PKG
        assert len(NEW_PKG) == len(OLD_PKG), 'rename_package.py needs a same-length package name'
    for need in (JP_DEC / 'apktool.yml', GL_DEC / 'smali_classes7', APKTOOL, KEYSTORE, ANDROID_JAR):
        if not need.exists():
            raise FileNotFoundError(need)
    if WORK.exists():
        shutil.rmtree(WORK)
    shutil.copytree(JP_DEC, WORK)
    apply_ko_font(WORK)
    apply_ko_ui(WORK)
    bundle_cow_cpk(WORK)
    _morale_src = ROOT / 'build/out/v020_gl_port/ui_ko/morale'
    if _morale_src.is_dir():
        _morale_dst = WORK / 'assets/ui_ko/morale'
        _morale_dst.mkdir(parents=True, exist_ok=True)
        _n = 0
        for _p in sorted(_morale_src.iterdir()):
            if _p.is_file():
                shutil.copyfile(_p, _morale_dst / _p.name)
                _n += 1
        print('morale assets -> assets/ui_ko/morale:', _n, 'files')
    patch_java(WORK / 'smali')
    merge_runtime(WORK, release=args.release)
    install_runtime(WORK, args.manifest_url, args.assets_prefix, require_installed=args.release)
    patch_manifest(WORK, release=args.release, allow_cleartext=args.allow_cleartext)
    if args.release:
        merge_split_resources(WORK)
    engine_data()
    dist = DIST if args.release else DEV_DIST
    dist.mkdir(parents=True, exist_ok=True)
    tmp_base = OUT / 'tmp_base.apk'
    run(['java', '-jar', APKTOOL, 'b', '-f', '-o', tmp_base, WORK])
    expected = None
    if args.release:
        universal = OUT / 'tmp_universal.apk'
        merge_native_libs(tmp_base, build_native_split(args.script_path, release=True), universal)
        parts = {'base': universal}
        for stale in sorted(DIST.glob('split_*.apk')) + sorted(DIST.glob('split_*.apk.idsig')):
            stale.unlink()
            print('removed stale:', stale.name, flush=True)
    else:
        parts = {'base': tmp_base, 'split_config.arm64_v8a': build_native_split(args.script_path),
                 'split_config.xhdpi': OUT / 'orig/split_config.xhdpi.apk', 'split_config.ja': OUT / 'orig/split_config.ja.apk'}
        if not args.no_static_patch:
            parts['split_config.arm64_v8a'], expected = apply_dev_static_patch(parts['split_config.arm64_v8a'])
        if not args.no_fast_decode:
            parts = apply_dev_fast_decode(parts)
    for name, src in parts.items():
        renamed = OUT / f'tmp_{name}.renamed.apk'
        rename(src, renamed, RELEASE_VERSION_CODE if args.release else None)
        align_sign(renamed, dist / f'{name}.apk')
        renamed.unlink()
    if not args.release:
        check_dev_apks(dist, expected, fast_decode=not args.no_fast_decode)
    print('built:', *sorted(p.name for p in dist.glob('*.apk')))


if __name__ == '__main__':
    main()
