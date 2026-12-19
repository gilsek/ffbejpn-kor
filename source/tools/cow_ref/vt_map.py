import re
import sys

sys.path.insert(0, "tools/cow_ref")
vt = {}
for line in open("build/out/cow_ref/vt_rfm.txt", encoding="utf-8"):
    m = re.match(r"\[\s*(\d+)\]\s+(REL|raw)\s+(\S+)", line)
    if m:
        vt[int(m.group(1))] = m.group(3)

src = open("build/static_patch/src/jp_cow_rfm.inc", encoding="utf-8").read()

def short(n):
    n = n.replace("_ZN", "").replace("_ZNK", "K").replace("_ZThn16_N", "th16:")
    return n

print("=== P group (base 2, this=obj) ===")
for off in sorted({int(x, 16) for x in re.findall(r"COW_RFM_VT_P\((0x[0-9a-f]+)\)", src)}):
    i = 2 + off // 8
    print("P 0x%03x idx %3d  %s" % (off, i, short(vt.get(i, "?"))))
print("=== S group (base 59, this=obj+0x10) ===")
for off in sorted({int(x, 16) for x in re.findall(r"COW_RFM_VT_S\((0x[0-9a-f]+)\)", src)}):
    i = 59 + off // 8
    print("S 0x%03x idx %3d  %s" % (off, i, short(vt.get(i, "?"))))
print("=== S group name scan ===")
for i in range(59, 417):
    n = vt.get(i, "")
    if re.search(r"initSubHeader|TouchFooter|TouchHeader|setLayout|ScrlList|Deck|touchEnded|backScene|isEnable|"
                 r"LockTouch|onSelected|Skill|UnitBg|EditBox|Total|Enabled|updateEvent|initialize|loadFiles", n):
        print("S 0x%03x idx %3d  %s" % ((i - 59) * 8, i, short(n)))
