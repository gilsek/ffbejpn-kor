const JP_RM_NOSCENE =  [];
function installJpRmNoscene(m, note) {
  const ids = new Set(JP_RM_NOSCENE.map(Number));
  if (!ids.size) { note('RM_NOSCENE list empty; hook not installed'); return; }
  const userState = new NativeFunction(m.getExportByName('_ZN9UserState6sharedEv'), 'pointer', []);
  const changeById = new NativeFunction(m.getExportByName('_ZN9GameScene22changeSceneWithSceneIDEib'), 'void', ['pointer', 'int', 'bool']);
  const SCENE_RM_MISSION_END = 13009, WAIT_FRAMES = 45;
  let scene = null, frames = 0, done = false;
  Interceptor.attach(m.getExportByName('_ZN8MapSceneC1Ev'), { onEnter(a) { scene = a[0]; frames = 0; done = false; } });
  Interceptor.attach(m.getExportByName('_ZN8MapScene11updateEventEv'), {
    onEnter(a) { this.t = a[0]; },
    onLeave() {
      if (done || scene === null || !this.t.equals(scene)) return;
      if (++frames < WAIT_FRAMES) return;
      done = true;
      try {
        const mission = userState().add(0x118).readS32();
        if (!ids.has(mission)) return;
        note('RM_NOSCENE_CLEAR ' + mission);
        changeById(this.t, SCENE_RM_MISSION_END, 0);
      } catch (e) { note('RM_NOSCENE_CLEAR failed ' + e); }
    } });
  note('RM_NOSCENE ready n=' + ids.size);
}
