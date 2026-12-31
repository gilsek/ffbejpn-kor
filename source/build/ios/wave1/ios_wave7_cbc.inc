/* The four missing tables use their own immutable 267 getter pair.
 * Keep the CBC argument inside native code. No generic getter is exported. */
static PyObject *py_w7_table_cbc(PyObject *self, PyObject *args) {
    const char *name, *iv, *data;
    Py_ssize_t ivlen = 0, n = 0;
    if (!PyArg_ParseTuple(args, "sy#y#", &name, &iv, &ivlen, &data, &n)) return NULL;
    const uintptr_t base = exvkr_base();
    const uintptr_t tables[] = {0x120b410, 0x1353f30, 0x14235d0, 0x1438298};
    if (!base || ivlen != 16 || n <= 0 || n > 1048576 || n % 16) Py_RETURN_NONE;
    for (size_t i = 0; i < sizeof(tables)/sizeof(*tables); ++i) {
        typedef const char *(*Getter)(void *);
        const Getter *vt = (const Getter *)(base + tables[i]);
        /* Each getter is a checked ADRP/ADD/RET, independent of this. */
        const char *tname = vt[7](NULL);
        if (!tname || strcmp(tname, name)) continue;
        const char *arg = vt[8](NULL);
        if (!arg) break;
        unsigned char material[16] = {0};
        memcpy(material, arg, strnlen(arg, sizeof material));
        PyObject *out = PyBytes_FromStringAndSize(NULL, n);
        size_t moved = 0;
        CCCryptorStatus rc = out ? CCCrypt(kCCDecrypt, kCCAlgorithmAES128, 0, material, 16,
            iv, data, (size_t)n, PyBytes_AS_STRING(out), (size_t)n, &moved) : kCCMemoryFailure;
        memset_s(material, sizeof material, 0, sizeof material);
        if (!out) return NULL;
        if (rc == kCCSuccess && moved == (size_t)n) return out;
        Py_DECREF(out);
        break;
    }
    Py_RETURN_NONE;
}
