package com.exvius.local;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;

/** Size-gated atomic copy of a bundled asset into files/ (CoW CPK bootstrap). */
final class CowCpkSeed {
    private CowCpkSeed() {}

    static boolean copyIfChanged(InputStream input, long expectedBytes, File filesDir, String name)
            throws IOException {
        return copyIfChanged(input, expectedBytes, filesDir, name, false);
    }

    static boolean copyIfChanged(InputStream input, long expectedBytes, File filesDir, String name,
                                 boolean force) throws IOException {
        if (input == null || filesDir == null || name == null || name.length() == 0
                || name.indexOf('/') >= 0 || name.indexOf('\\') >= 0) return false;
        File target = new File(filesDir, name);
        if (!force && expectedBytes >= 0 && target.isFile() && target.length() == expectedBytes) {
            input.close();
            return false;
        }
        if (!filesDir.isDirectory() && !filesDir.mkdirs()) throw new IOException("Cannot create files dir");
        // One fixed .part name: a killed write is overwritten next run instead of accumulating.
        File[] leftovers = filesDir.listFiles();
        if (leftovers != null) {
            String prefix = name + ".";
            for (File old : leftovers) {
                String n = old.getName();
                if (old.isFile() && n.startsWith(prefix) && n.endsWith(".tmp")) old.delete();
            }
        }
        File partial = new File(filesDir, name + ".part");
        long total = 0;
        try {
            try (InputStream in = input; FileOutputStream out = new FileOutputStream(partial)) {
                byte[] buffer = new byte[262144];
                int count;
                while ((count = in.read(buffer)) != -1) {
                    out.write(buffer, 0, count);
                    total += count;
                }
            }
            if (expectedBytes >= 0 && total != expectedBytes)
                throw new IOException("Incomplete bundled asset " + name);
            if (partial.renameTo(target)) return true;
            // Windows test hosts cannot replace an existing target with rename; Android/Linux can.
            if (target.isFile() && target.delete() && partial.renameTo(target)) return true;
            throw new IOException("Cannot finish installing " + name);
        } finally {
            if (partial.exists()) partial.delete();
        }
    }
}
