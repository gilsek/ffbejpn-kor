"""Native map and battle effects for 806, scoped to one director visit."""


# JP recording: mountain steps 117 s, striped forest light 137/331/532/648/1847 s,
# coloured mist 151/278/878 s, broad clearing light 1129 s, white haze on the
# forest road and at camp, ochre haze 2193 s. The bridge has no mountain cloud.
AMBIENCE = {
    2: "cloud_mt",
    4: "sunbeam",
    5: "mist",
    6: "mist",
    7: "sunbeam",
    8: "sunbeam",
    9: "sunlight",
    11: "fog_white",
    12: "fog_white",
    13: "fog_white",
    14: "sunbeam",
    17: "fog_sunset",
    18: "fog_white",
    21: "fog_white",
}

# The outer flame is dark indigo. The two lightning emitters trace thin arcs
# at the feet (JP 2348.8, 2398.2, 2581.7), independent of the attack clips.
FAIRY_AURA = "map_chapter_2_episode_5_koutei_aura_01.bmb"


def verify_transitions(stem, doc, flags):
    """The Bomb's defeat is a visibility animation (EN 2038.80..2040.13)."""
    expected = []
    if stem == "398060502":
        scene, = (m for m in doc["maps"] if m["map_id"] == 12)
        bomb, = (e for e in scene["events"] if e["event_id"] == 200005)
        if bomb["pages"][0].get("npc_id") != 900103700:
            raise ValueError("0504 blink requires the Bomb NPC")
        # Six lit phases, separated by three short and two long gaps at 60 Hz.
        for i, tick in enumerate((10, 14, 20, 24, 30, 34, 40, 50, 60, 70, 80)):
            expected.append(("onscreen_pop", 12, 200000, 0, 200005, [492, 511],
                             [552, 800], tick, "0->1" if i % 2 else "1->0"))
    keys = ("kind", "map_id", "event_id", "page", "actor_id", "pos", "cam", "frame", "transition")
    if [tuple(f.get(k) for k in keys) for f in flags] != expected:
        raise RuntimeError(f"{stem}: unexpected scene transitions: {flags}")


def _effect(effect_id, name, x, y, layer=7, *, loop=0, scale=100):
    return {"raw_cmd": dict(op="play_bishamon", group=str(effect_id), effect_id=effect_id,
                            name=name, x=x, y=y, layer=layer, scale=scale, loop=loop, flag=0)}


def black_magic(x, y):
    """Back and front of the casting circle at the caster's feet."""
    return [_effect(2334, "bm_2000_activation_back.bmb", x, y, layer=1),
            _effect(2335, "bm_2000_activation_front.bmb", x, y)]


def transform_smoke(x, y, effect_id=2336):
    return _effect(effect_id, "map_story17_smoke_pink.bmb", x, y)


def binding_light():
    """Magna is caught in small white rings at both JP restraint cues."""
    return _effect(2338, "battle_generic_ball1_white.bmb", 580, 646, scale=70)


def restore_light():
    """Green arcs and a trail of stars over Magna before line 39 (JP 969.6..970.8)."""
    return _effect(2339, "wm_1012_regen.bmb", 580, 650)


def fairy_aura(pos):
    """Bind the loop to the lower body of Elephim's 58x116 NPC cell at 186%."""
    x, y = pos
    return _effect(2655, FAIRY_AURA, x + 54, y + 166, loop=1, scale=130)


def project_aura(script):
    """Only Elephim's looping aura uses viewport coordinates in these scenes."""
    camera = None
    entry = None
    start = None
    end = None
    for i, cmd in enumerate(script):
        if cmd["op"] == "camera":
            camera = cmd
        elif cmd["op"] == "fade" and cmd["mode"] == 0:
            entry = i
        elif cmd["op"] == "dialogue":
            # 0801 only gains its aura between lines 11 and 12.
            entry = None
        elif cmd["op"] == "play_bishamon" and cmd["name"] == FAIRY_AURA:
            if camera is None or camera["mode"] != 0 or cmd["layer"] != 7 or cmd["loop"] != 1:
                raise ValueError("806 aura requires an absolute camera and a layer 7 loop")
            # The one-shot blasts and sword flash already follow the world camera.
            cmd["x"] += 320 - camera["x"]
            cmd["y"] += 568 - camera["y"]
            if entry is not None:
                start = entry, i
        elif cmd["op"] == "stop_bishamon" and cmd["effect_id"] == 2655:
            # A stop just before the final fade belongs under the blackout.
            # Leave the explicit recoil and duel stops at their authored time.
            if i + 2 < len(script) and script[i+1]["op"] == "fade" and script[i+1]["mode"] == 1:
                if script[i+2]["op"] != "sync":
                    raise ValueError("Unsynchronised exit for 806 aura")
                end = i
    if start is not None:
        fade, cue = start
        script.insert(fade, script.pop(cue))
    if end is not None:
        script.insert(end + 2, script.pop(end))


def add_ambience(slot, script):
    """Start under the entry fade, stop after the exit fade, including the camp blackout."""
    if slot not in AMBIENCE:
        return
    fades = [i for i, c in enumerate(script) if c["op"] == "fade"]
    if len(fades) < 2 or script[fades[0]]["mode"] != 0 or script[fades[-1]]["mode"] != 1:
        raise ValueError(f"Unexpected entry/exit fades for 806 map {slot}")
    # The duel ends under the first white flash. Its later fades only
    # show the unlit backdrop, which must not carry the forest fog.
    exit_fade = fades[1] if slot == 18 else fades[-1]
    if script[exit_fade]["mode"] != 1:
        raise ValueError(f"Unexpected exit for 806 map {slot}")
    stop = exit_fade + 1
    if stop >= len(script) or script[stop]["op"] != "sync":
        raise ValueError(f"Unsynchronised exit for 806 map {slot}")
    effect = 8060 + slot
    clip = AMBIENCE[slot]
    # These weather clips use the screen origin. A centre offset clips the pond
    # beams and puts the clearing's mist below the actors. The flashback vignette
    # is a different effect and keeps its own centre in the event script.
    script[stop+1:stop+1] = [dict(op="stop_ssbp", effect_id=effect), dict(op="sync")]
    start = fades[0]
    script[start:start] = [
        dict(op="play_ssbp", effect_id=effect, ssbp_file="map_effect.ssbp", project="map_effect",
             anim=clip + "/anime", x=0, y=0, layer=7, loop=1, flag=2),
        dict(op="sync"),
    ]
