package com.exvius.local;

import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/**
 * Which data packs an install has to (re)extract, and in which order.
 *
 * Packs are extracted in manifest order into one flat tree, so the last pack that carries a path
 * wins. The rev17 incident: a text fix shipped as a rebuild of the early {@code gl-units} pack, whose
 * masters were also carried by the later {@code gl-events} pack. Only the changed pack was extracted,
 * so the older copy landed on top of the newer one and updated users lost 28 masters that a clean
 * install keeps or CoW equipment rows. Nothing compared the final tree with a clean install.
 *
 * The fix is local and cheap: after deciding the packs that are not installed yet, every later pack
 * listed in the changed pack's {@code overlaps} array is extracted again too (ascending order keeps
 * the last writer last). {@code overlaps} is written by {@code build/verify_data_packs.py} and holds,
 * for each pack, only the packs that are the final writer of a path both of them carry, so the extra
 * download is the minimum needed to reach the clean-install state.
 *
 * When the manifest carries no {@code overlaps} hints at all (a manifest made before this release),
 * every pack after the first changed one is re-applied. That is slower but still correct, because
 * ending on the clean-install state is what matters. A release gate should not ship a pack set that
 * needs it: the extra download is a full re-install's worth in the worst case.
 *
 * Package-private, no Android or org.json dependency, so build/java/test/PackOrderCheck.java can
 * compile and run it on the desktop.
 */
final class PackOrder {
    private static final char SEP = '\u0000';

    private PackOrder() {}

    /** Key for the id+sha256 pair the updaters compare against installed.json. */
    static String key(String id, String sha) {
        return String.valueOf(id) + SEP + String.valueOf(sha);
    }

    /**
     * @param ids      pack ids in manifest order
     * @param shas     pack sha256 values in manifest order
     * @param overlaps per pack: ids of later packs that carry the same paths, or null for the whole
     *                 array when the manifest has no hints at all (fall back to re-applying every
     *                 later pack)
     * @param installed {@link #key} of the packs recorded in installed.json
     * @param completed sha256 values already extracted in this run (install-progress.json), may be null
     * @return indices to extract, ascending
     */
    static int[] plan(String[] ids, String[] shas, String[][] overlaps,
                      Set<String> installed, Set<String> completed) {
        int n = Math.min(ids.length, shas.length);
        boolean[] extract = new boolean[n];
        boolean any = false;
        for (int i = 0; i < n; i++) {
            if (installed != null && installed.contains(key(ids[i], shas[i]))) continue;
            extract[i] = true;
            any = true;
        }
        if (!any) return new int[0];
        if (overlaps == null) {
            // No hints: the safe reading is "a re-extract may overwrite anything after it".
            int first = 0;
            while (first < n && !extract[first]) first++;
            for (int i = first; i < n; i++) extract[i] = true;
        } else {
            // Ascending order: every pack added here has a higher index, so its own overlaps are
            // visited later in this same loop until nothing changes (transitive closure).
            for (int i = 0; i < n; i++) {
                if (!extract[i]) continue;
                String[] later = i < overlaps.length ? overlaps[i] : null;
                if (later == null) continue;
                for (String id : later) {
                    if (id == null) continue;
                    int j = indexOf(ids, n, id);
                    if (j > i) extract[j] = true;
                }
            }
        }
        if (completed != null)
            for (int i = 0; i < n; i++) if (shas[i] != null && completed.contains(shas[i])) extract[i] = false;
        int count = 0;
        for (int i = 0; i < n; i++) if (extract[i]) count++;
        int[] out = new int[count];
        int at = 0;
        for (int i = 0; i < n; i++) if (extract[i]) out[at++] = i;
        return out;
    }

    /** True when the manifest declares overlap hints (an empty array for a pack counts as a hint). */
    static boolean hasHints(String[][] overlaps) {
        if (overlaps == null) return false;
        for (String[] row : overlaps) if (row != null) return true;
        return false;
    }

    static int indexOf(String[] ids, int n, String id) {
        for (int i = 0; i < n; i++) if (id.equals(ids[i])) return i;
        return -1;
    }

    static int matchMigration(Map<String, String> installed, List<Map<String, String>> froms,
                              String[] ids, String[] shas) {
        if (froms == null || installed == null || installed.isEmpty()) return -1;
        int n = Math.min(ids.length, shas.length), have = 0;
        for (int i = 0; i < n; i++) if (shas[i] != null && shas[i].equals(installed.get(ids[i]))) have++;
        if (n > 0 && have == n) return -1;
        for (int k = 0; k < froms.size(); k++) if (installed.equals(froms.get(k))) return k;
        return -1;
    }

    static boolean validHint(Object id) {
        return id instanceof String && ((String) id).trim().length() > 0;
    }

    /** A matched migration with nothing to download only needs installed.json promoted. */
    static boolean promoteOnly(boolean migrated, long dataBytes) {
        return migrated && dataBytes == 0;
    }

    static int[] planDelta(String[] ids, String[] shas, Set<String> completed) {
        String[][] noHints = new String[ids.length][0];
        return plan(ids, shas, noHints, null, completed);
    }

    /** Convenience for tests and callers that build the installed set from two arrays. */
    static Set<String> pairs(String[] ids, String[] shas) {
        Set<String> out = new HashSet<String>();
        for (int i = 0; i < Math.min(ids.length, shas.length); i++) out.add(key(ids[i], shas[i]));
        return out;
    }
}
