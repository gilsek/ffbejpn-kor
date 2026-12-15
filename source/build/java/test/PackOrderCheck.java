package com.exvius.local;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

public class PackOrderCheck {
    static int failed;

    static void eq(String name, Object want, Object got) {
        String w = want instanceof int[] ? Arrays.toString((int[]) want) : String.valueOf(want);
        String g = got instanceof int[] ? Arrays.toString((int[]) got) : String.valueOf(got);
        if (!w.equals(g)) {
            failed++;
            System.out.println("FAIL " + name + ": want " + w + " got " + g);
        } else {
            System.out.println("ok   " + name);
        }
    }

    static String[] ids(String... v) { return v; }

    static String sha(String id, int rev) { return id + "@" + rev; }

    static Map<String, String> map(String[] ids, String[] shas) {
        Map<String, String> m = new HashMap<String, String>();
        for (int i = 0; i < ids.length; i++) m.put(ids[i], shas[i]);
        return m;
    }

    public static void main(String[] args) {
        String[] a = ids("a", "b", "c", "d");
        String[] s1 = ids("a1", "b1", "c1", "d1");
        String[] s2 = ids("a1", "b2", "c1", "d1");
        Set<String> have = PackOrder.pairs(a, s1);

        eq("nothing installed -> all", new int[] {0, 1, 2, 3}, PackOrder.plan(a, s1, new String[4][0], null, null));
        eq("up to date -> none", new int[0], PackOrder.plan(a, s1, new String[4][0], have, null));
        String[][] none = {{}, {}, {}, {}};
        eq("changed b, empty hints -> only b", new int[] {1}, PackOrder.plan(a, s2, none, have, null));
        String[][] chain = {{}, {"c"}, {"d"}, {}};
        eq("overlaps chain b->c->d", new int[] {1, 2, 3}, PackOrder.plan(a, s2, chain, have, null));
        String[][] one = {{}, {"c"}, {}, {}};
        eq("overlaps b->c stops at c", new int[] {1, 2}, PackOrder.plan(a, s2, one, have, null));
        eq("overlap to earlier pack ignored", new int[] {1}, PackOrder.plan(a, s2, new String[][] {{"a"}, {"a"}, {}, {}}, have, null));
        eq("no hints -> first change to end", new int[] {1, 2, 3}, PackOrder.plan(a, s2, null, have, null));
        Set<String> done = new HashSet<String>(Arrays.asList("b2"));
        eq("completed sha skipped", new int[0], PackOrder.plan(a, s2, none, have, done));
        eq("completed b still re-extracts overlapped c", new int[] {2},
            PackOrder.plan(a, s2, one, have, done));
        eq("hasHints null", false, PackOrder.hasHints(null));
        eq("hasHints empty row", true, PackOrder.hasHints(none));

        String[] imm = new String[10];
        for (int i = 0; i < 10; i++) imm[i] = "data-" + (i < 9 ? "00" : "0") + (i + 1);
        String[] clean = new String[13];
        String[] cleanSha = new String[13];
        System.arraycopy(imm, 0, clean, 0, 10);
        for (int i = 0; i < 3; i++) clean[10 + i] = "mst-" + (i + 1);
        for (int i = 0; i < 13; i++) cleanSha[i] = i < 10 ? sha(clean[i], 0) : sha(clean[i], 30);

        String[] r20 = new String[17], r20s = new String[17];
        System.arraycopy(imm, 0, r20, 0, 10);
        for (int i = 0; i < 10; i++) r20s[i] = sha(imm[i], 0);
        for (int i = 10; i < 17; i++) { r20[i] = "old-" + i; r20s[i] = sha(r20[i], 20); }
        String[] r19 = Arrays.copyOf(r20, 16), r19s = Arrays.copyOf(r20s, 16);
        r19s[15] = sha(r19[15], 19);

        List<Map<String, String>> froms = new ArrayList<Map<String, String>>();
        froms.add(map(r20, r20s));
        froms.add(map(r19, r19s));
        String[] d20 = ids("delta-r20");
        String[] d20s = ids("dsha20");
        String[] d19 = ids("delta-r19a", "delta-r19b");
        String[] d19s = ids("dsha19a", "dsha19b");

        eq("rev20 exact -> migration 0", 0, PackOrder.matchMigration(map(r20, r20s), froms, clean, cleanSha));
        eq("rev20 delta plan 1 pack", new int[] {0}, PackOrder.planDelta(d20, d20s, null));
        eq("rev19 exact -> migration 1", 1, PackOrder.matchMigration(map(r19, r19s), froms, clean, cleanSha));
        eq("rev19 delta plan 2 packs", new int[] {0, 1}, PackOrder.planDelta(d19, d19s, null));
        eq("resume skips completed delta", new int[] {1},
            PackOrder.planDelta(d19, d19s, new HashSet<String>(Arrays.asList("dsha19a"))));
        eq("all deltas completed -> none", new int[0],
            PackOrder.planDelta(d19, d19s, new HashSet<String>(Arrays.asList("dsha19a", "dsha19b"))));
        eq("empty deltaPacks plan", new int[0], PackOrder.planDelta(new String[0], new String[0], null));
        eq("empty delta migration matched -> promote only", true,
            PackOrder.promoteOnly(PackOrder.matchMigration(map(r20, r20s), froms, clean, cleanSha) >= 0,
                PackOrder.planDelta(new String[0], new String[0], null).length));
        eq("migration with delta bytes -> download", false, PackOrder.promoteOnly(true, 1));
        eq("no migration, zero bytes -> not promote-only", false, PackOrder.promoteOnly(false, 0));
        eq("hint string ok", true, PackOrder.validHint("gl-events"));
        eq("hint blank rejected", false, PackOrder.validHint("  "));
        eq("hint null rejected", false, PackOrder.validHint(null));
        eq("hint number rejected", false, PackOrder.validHint(Integer.valueOf(3)));
        eq("hint nested array rejected", false, PackOrder.validHint(new String[] {"a"}));
        eq("hint boolean rejected", false, PackOrder.validHint(Boolean.TRUE));

        String[] badSha = r20s.clone();
        badSha[3] = "tampered";
        eq("one sha differs -> no match", -1, PackOrder.matchMigration(map(r20, badSha), froms, clean, cleanSha));
        eq("partial install (16 of 17) -> no match", -1,
            PackOrder.matchMigration(map(Arrays.copyOf(r20, 16), Arrays.copyOf(r20s, 16)), froms, clean, cleanSha));
        eq("superset install -> no match", -1,
            PackOrder.matchMigration(map(Arrays.copyOf(r20, 17), r20s), froms.subList(1, 2), clean, cleanSha));
        eq("already clean 13 -> no match", -1, PackOrder.matchMigration(map(clean, cleanSha), froms, clean, cleanSha));
        eq("old install vs unrelated manifest -> no match", -1,
            PackOrder.matchMigration(map(r20, r20s) , froms, new String[] {"data-001"}, new String[] {sha("data-001", 0)}));
        eq("nothing installed -> no match", -1, PackOrder.matchMigration(new HashMap<String, String>(), froms, clean, cleanSha));
        eq("no migrations -> no match", -1, PackOrder.matchMigration(map(r20, r20s), null, clean, cleanSha));
        eq("promoted manifest equal to installed -> no match", -1,
            PackOrder.matchMigration(map(clean, cleanSha), Arrays.asList(map(clean, cleanSha)), clean, cleanSha));
        eq("no match falls back to full re-extract of unchanged-hash-less manifest", new int[] {10, 11, 12},
            PackOrder.plan(clean, cleanSha, new String[13][0], PackOrder.pairs(imm, Arrays.copyOf(cleanSha, 10)), null));
        eq("no hints fallback from first changed pack", new int[] {10, 11, 12},
            PackOrder.plan(clean, cleanSha, null, PackOrder.pairs(imm, Arrays.copyOf(cleanSha, 10)), null));

        System.out.println(failed == 0 ? "ALL PASSED" : failed + " FAILED");
        if (failed != 0) System.exit(1);
    }
}
