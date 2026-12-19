import json, os, sys
p = os.path.join(os.environ["TEMP"], "campaign_dbg.json")
d = json.load(open(p, encoding="utf-8"))
cow = d.get("cow_data") or {}
print("cow keys", list(cow.keys())[:12])
print("cow_levels", cow.get("cow_levels"))
sp = d.get("special_party")
print("special_party:", json.dumps(sp, ensure_ascii=False)[:800] if sp else None)
roster = {str(u.get("instance_id")): u for u in (d.get("roster") or [])}
print("roster", len(roster))
deck = ((sp or {}).get("decks") or [{}])[0]
print("deck0 keys", list(deck.keys()))
for m in deck.get("members") or []:
    u = roster.get(str(m.get("instance_id"))) or {}
    print(m.get("disp_order"), m.get("instance_id"), u.get("name"), "lv", u.get("level"),
          "ex", u.get("nv_ex_level"), "rarity", u.get("rarity"), "granted", u.get("granted_rarity"),
          "beast", m.get("beast_id"), m.get("beast_level"))
print("main party active:", (d.get("party") or {}).get("active_deck"))
