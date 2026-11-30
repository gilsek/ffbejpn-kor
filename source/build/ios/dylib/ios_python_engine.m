#define PY_SSIZE_T_CLEAN
#import <Foundation/Foundation.h>
#import <CommonCrypto/CommonCryptor.h>
#include <Python.h>
#include <pthread.h>
#include <stdlib.h>
#include <string.h>

#include "exvkr.h"

static pthread_mutex_t g_py_init_lock = PTHREAD_MUTEX_INITIALIZER;
static int g_py_init_state = 0; // 0 = uninitialized, 1 = active, -1 = failed
static PyObject *g_py_android_game = NULL;
static PyObject *g_py_game = NULL;

// ---- Built-in CommonCrypto AES-128 extension module (_exv_cc) ---------------------------------------------

static PyObject *py_exv_cc_aes128_cbc(PyObject *self, PyObject *args) {
    (void)self;
    int decrypt = 0;
    Py_buffer key = {0};
    Py_buffer iv = {0};
    Py_buffer data = {0};

    if (!PyArg_ParseTuple(args, "iy*y*y*", &decrypt, &key, &iv, &data)) {
        return NULL;
    }

    PyObject *result = NULL;
    if (key.len != kCCKeySizeAES128) {
        PyErr_SetString(PyExc_ValueError, "key must be 16 bytes");
        goto cleanup;
    }
    if (iv.len != kCCBlockSizeAES128) {
        PyErr_SetString(PyExc_ValueError, "iv must be 16 bytes");
        goto cleanup;
    }
    if ((data.len % kCCBlockSizeAES128) != 0) {
        PyErr_SetString(PyExc_ValueError, "data must be a multiple of 16 bytes");
        goto cleanup;
    }
    if (data.len == 0) {
        result = PyBytes_FromStringAndSize("", 0);
        goto cleanup;
    }

    result = PyBytes_FromStringAndSize(NULL, data.len);
    if (!result) {
        goto cleanup;
    }

    size_t moved = 0;
    CCCryptorStatus st = CCCrypt(
        decrypt ? kCCDecrypt : kCCEncrypt,
        kCCAlgorithmAES128,
        0, // raw CBC (no PKCS7 padding, matches cryptography's CBC without padder)
        key.buf,
        kCCKeySizeAES128,
        iv.buf,
        data.buf,
        (size_t)data.len,
        PyBytes_AS_STRING(result),
        (size_t)data.len,
        &moved
    );
    if (st != kCCSuccess) {
        Py_DECREF(result);
        result = NULL;
        PyErr_Format(PyExc_RuntimeError, "CCCrypt AES-128 CBC failed: %d", (int)st);
        goto cleanup;
    }
    if (moved != (size_t)data.len) {
        if (_PyBytes_Resize(&result, (Py_ssize_t)moved) < 0) {
            result = NULL;
        }
    }

cleanup:
    PyBuffer_Release(&key);
    PyBuffer_Release(&iv);
    PyBuffer_Release(&data);
    return result;
}

static PyObject *py_exv_cc_aes128_ecb_decrypt(PyObject *self, PyObject *args) {
    (void)self;
    Py_buffer key = {0};
    Py_buffer data = {0};

    if (!PyArg_ParseTuple(args, "y*y*", &key, &data)) {
        return NULL;
    }

    PyObject *result = NULL;
    if (key.len != kCCKeySizeAES128) {
        PyErr_SetString(PyExc_ValueError, "key must be 16 bytes");
        goto cleanup;
    }
    if ((data.len % kCCBlockSizeAES128) != 0) {
        PyErr_SetString(PyExc_ValueError, "data must be a multiple of 16 bytes");
        goto cleanup;
    }
    if (data.len == 0) {
        result = PyBytes_FromStringAndSize("", 0);
        goto cleanup;
    }

    result = PyBytes_FromStringAndSize(NULL, data.len);
    if (!result) {
        goto cleanup;
    }

    size_t moved = 0;
    CCCryptorStatus st = CCCrypt(
        kCCDecrypt,
        kCCAlgorithmAES128,
        kCCOptionECBMode, // raw ECB (no PKCS7 padding)
        key.buf,
        kCCKeySizeAES128,
        NULL,
        data.buf,
        (size_t)data.len,
        PyBytes_AS_STRING(result),
        (size_t)data.len,
        &moved
    );
    if (st != kCCSuccess) {
        Py_DECREF(result);
        result = NULL;
        PyErr_Format(PyExc_RuntimeError, "CCCrypt AES-128 ECB decrypt failed: %d", (int)st);
        goto cleanup;
    }
    if (moved != (size_t)data.len) {
        if (_PyBytes_Resize(&result, (Py_ssize_t)moved) < 0) {
            result = NULL;
        }
    }

cleanup:
    PyBuffer_Release(&key);
    PyBuffer_Release(&data);
    return result;
}

static PyObject *py_exv_cc_http_request(PyObject *self, PyObject *args) {
    (void)self;
    const char *urlStr = NULL;
    const char *methodStr = NULL;
    PyObject *headersObj = Py_None;
    PyObject *bodyObj = Py_None;
    double timeout = 20.0;

    if (!PyArg_ParseTuple(args, "ssOOd", &urlStr, &methodStr, &headersObj, &bodyObj, &timeout)) {
        return NULL;
    }
    if (timeout <= 0.0) {
        timeout = 20.0;
    }

    @autoreleasepool {
        NSString *urlNS = [NSString stringWithUTF8String:urlStr];
        NSURL *nsUrl = urlNS ? [NSURL URLWithString:urlNS] : nil;
        if (!nsUrl) {
            PyErr_SetString(PyExc_ValueError, "invalid url");
            return NULL;
        }

        NSString *methodNS = [NSString stringWithUTF8String:methodStr];
        if (!methodNS || methodNS.length == 0) {
            PyErr_SetString(PyExc_ValueError, "invalid method");
            return NULL;
        }

        NSMutableURLRequest *req = [NSMutableURLRequest requestWithURL:nsUrl
                                                           cachePolicy:NSURLRequestReloadIgnoringLocalCacheData
                                                       timeoutInterval:timeout];
        req.HTTPMethod = methodNS;

        if (headersObj != Py_None) {
            if (!PyDict_Check(headersObj)) {
                PyErr_SetString(PyExc_TypeError, "headers must be a dict or None");
                return NULL;
            }
            PyObject *k = NULL;
            PyObject *v = NULL;
            Py_ssize_t pos = 0;
            while (PyDict_Next(headersObj, &pos, &k, &v)) {
                if (!PyUnicode_Check(k) || !PyUnicode_Check(v)) {
                    PyErr_SetString(PyExc_TypeError, "header keys and values must be str");
                    return NULL;
                }
                const char *ks = PyUnicode_AsUTF8(k);
                const char *vs = PyUnicode_AsUTF8(v);
                if (!ks || !vs) {
                    return NULL;
                }
                NSString *kNS = [NSString stringWithUTF8String:ks];
                NSString *vNS = [NSString stringWithUTF8String:vs];
                if (kNS && vNS) {
                    [req setValue:vNS forHTTPHeaderField:kNS];
                }
            }
        }

        if (bodyObj != Py_None) {
            Py_buffer bodyBuf = {0};
            if (PyObject_GetBuffer(bodyObj, &bodyBuf, PyBUF_SIMPLE) != 0) {
                return NULL;
            }
            NSData *nsBody = [NSData dataWithBytes:bodyBuf.buf length:(NSUInteger)bodyBuf.len];
            PyBuffer_Release(&bodyBuf);
            req.HTTPBody = nsBody;
        }

        NSURLSessionConfiguration *cfg = [NSURLSessionConfiguration ephemeralSessionConfiguration];
        NSMutableArray<Class> *classes = [NSMutableArray array];
        Class protoCls = NSClassFromString(@"ExvURLProtocol");
        for (Class c in cfg.protocolClasses) {
            if (c != protoCls) {
                [classes addObject:c];
            }
        }
        cfg.protocolClasses = classes;
        cfg.HTTPAdditionalHeaders = @{@"X-Exv-Bypass": @"1"};
        cfg.timeoutIntervalForRequest = timeout;
        cfg.timeoutIntervalForResource = timeout + 10.0;
        cfg.requestCachePolicy = NSURLRequestReloadIgnoringLocalCacheData;

        NSURLSession *session = [NSURLSession sessionWithConfiguration:cfg];
        dispatch_semaphore_t sem = dispatch_semaphore_create(0);

        __block NSData *respData = nil;
        __block NSHTTPURLResponse *httpResp = nil;
        __block NSError *respErr = nil;

        NSURLSessionDataTask *task = [session dataTaskWithRequest:req
                                                completionHandler:^(NSData *data, NSURLResponse *response, NSError *error) {
            respData = data;
            if ([response isKindOfClass:[NSHTTPURLResponse class]]) {
                httpResp = (NSHTTPURLResponse *)response;
            }
            respErr = error;
            dispatch_semaphore_signal(sem);
        }];
        [task resume];

        Py_BEGIN_ALLOW_THREADS
        dispatch_semaphore_wait(sem, DISPATCH_TIME_FOREVER);
        Py_END_ALLOW_THREADS

        [session finishTasksAndInvalidate];

        if (respErr) {
            const char *msg = respErr.localizedDescription.UTF8String ?: "NSURLSession error";
            PyErr_Format(PyExc_OSError, "%s", msg);
            return NULL;
        }

        long status = httpResp ? (long)httpResp.statusCode : 0;
        PyObject *pyHeaders = PyDict_New();
        if (!pyHeaders) {
            return NULL;
        }
        if (httpResp && httpResp.allHeaderFields) {
            for (id key in httpResp.allHeaderFields) {
                id val = httpResp.allHeaderFields[key];
                NSString *keyStr = [[key description] lowercaseString];
                NSString *valStr = [val description] ?: @"";
                PyObject *pyK = PyUnicode_FromString(keyStr.UTF8String ?: "");
                PyObject *pyV = PyUnicode_FromString(valStr.UTF8String ?: "");
                if (!pyK || !pyV || PyDict_SetItem(pyHeaders, pyK, pyV) < 0) {
                    Py_XDECREF(pyK);
                    Py_XDECREF(pyV);
                    Py_DECREF(pyHeaders);
                    return NULL;
                }
                Py_DECREF(pyK);
                Py_DECREF(pyV);
            }
        }

        PyObject *pyBody = NULL;
        if (!respData || respData.length == 0) {
            pyBody = PyBytes_FromStringAndSize("", 0);
        } else {
            pyBody = PyBytes_FromStringAndSize((const char *)respData.bytes, (Py_ssize_t)respData.length);
        }
        if (!pyBody) {
            Py_DECREF(pyHeaders);
            return NULL;
        }

        return Py_BuildValue("(lNN)", status, pyHeaders, pyBody);
    }
}

static PyMethodDef g_exv_cc_methods[] = {
    {"aes128_cbc", py_exv_cc_aes128_cbc, METH_VARARGS, "Raw AES-128 CBC encrypt/decrypt"},
    {"aes128_ecb_decrypt", py_exv_cc_aes128_ecb_decrypt, METH_VARARGS, "Raw AES-128 ECB decrypt"},
    {"http_request", py_exv_cc_http_request, METH_VARARGS, "Perform HTTPS/HTTP request via NSURLSession"},
    {NULL, NULL, 0, NULL}
};

static struct PyModuleDef g_exv_cc_module = {
    PyModuleDef_HEAD_INIT,
    "_exv_cc",
    "iOS CommonCrypto AES-128 helpers for FFBE offline engine",
    -1,
    g_exv_cc_methods,
    NULL,
    NULL,
    NULL,
    NULL
};

static PyObject *PyInit__exv_cc(void) {
    return PyModule_Create(&g_exv_cc_module);
}

// ---- Helpers ------------------------------------------------------------------------------------------------

static NSString *exv_py_lapis_dir(void) {
    const char *raw = exvkr_ios_files_dir();
    if (!raw || !raw[0]) return nil;
    NSString *s = [NSString stringWithUTF8String:raw];
    while (s.length > 1 && [s hasSuffix:@"/"]) {
        s = [s substringToIndex:s.length - 1];
    }
    return s;
}

static NSString *exv_py_resolve_static_root(NSString *lapisDir, NSString *bundlePath) {
    NSFileManager *fm = [NSFileManager defaultManager];
    NSArray<NSString *> *candidates = @[
        [lapisDir stringByAppendingPathComponent:@"exvius/data/static"],
        [bundlePath stringByAppendingPathComponent:@"exvius_seed/data/static"],
        [bundlePath stringByAppendingPathComponent:@"exvius_seed/data"],
    ];
    for (NSString *cand in candidates) {
        NSString *probe = [cand stringByAppendingPathComponent:@"mst_decoded/F_UNIT_MST.ndjson"];
        if ([fm fileExistsAtPath:probe]) {
            return cand;
        }
    }
    return nil;
}

// Must be called with the Python GIL held.
static void exv_py_log_exception(const char *tag) {
    PyObject *ptype = NULL, *pvalue = NULL, *ptb = NULL;
    PyErr_Fetch(&ptype, &pvalue, &ptb);
    if (!ptype && !pvalue && !ptb) return;
    PyErr_NormalizeException(&ptype, &pvalue, &ptb);

    BOOL logged = NO;
    PyObject *tbMod = PyImport_ImportModule("traceback");
    if (tbMod) {
        PyObject *lines = PyObject_CallMethod(
            tbMod, "format_exception", "OOO",
            ptype ? ptype : Py_None,
            pvalue ? pvalue : Py_None,
            ptb ? ptb : Py_None
        );
        if (lines) {
            PyObject *empty = PyUnicode_FromString("");
            PyObject *joined = empty ? PyUnicode_Join(empty, lines) : NULL;
            if (joined) {
                const char *utf8 = PyUnicode_AsUTF8(joined);
                if (utf8) {
                    @autoreleasepool {
                        NSString *full = [NSString stringWithUTF8String:utf8];
                        for (NSString *line in [full componentsSeparatedByString:@"\n"]) {
                            if (line.length > 0) {
                                exvkr_ios_log("%s %s", tag, line.UTF8String);
                            }
                        }
                    }
                    logged = YES;
                }
                Py_DECREF(joined);
            }
            Py_XDECREF(empty);
            Py_DECREF(lines);
        }
        Py_DECREF(tbMod);
    }

    if (!logged && pvalue) {
        PyObject *s = PyObject_Str(pvalue);
        if (s) {
            const char *utf8 = PyUnicode_AsUTF8(s);
            if (utf8) exvkr_ios_log("%s %s", tag, utf8);
            Py_DECREF(s);
        }
    }
    PyErr_Clear();
    Py_XDECREF(ptype);
    Py_XDECREF(pvalue);
    Py_XDECREF(ptb);
}

// Must be called with the Python GIL held.
static int exv_py_prepend_sys_path(const char *dirPath) {
    if (!dirPath || !dirPath[0]) return 0;
    PyObject *sysPath = PySys_GetObject("path"); // borrowed
    if (!sysPath || !PyList_Check(sysPath)) return -1;
    PyObject *item = PyUnicode_DecodeFSDefault(dirPath);
    if (!item) return -1;
    int rc = PyList_Insert(sysPath, 0, item);
    Py_DECREF(item);
    return rc;
}

static char *exv_py_camel_to_snake(const char *name) {
    if (!name) return NULL;
    size_t len = strlen(name);
    char *out = (char *)malloc(len * 2 + 1);
    if (!out) return NULL;
    size_t j = 0;
    for (size_t i = 0; i < len; i++) {
        unsigned char c = (unsigned char)name[i];
        if (c >= 'A' && c <= 'Z') {
            if (i > 0 && name[i - 1] != '_' &&
                ((name[i - 1] >= 'a' && name[i - 1] <= 'z') ||
                 (name[i - 1] >= '0' && name[i - 1] <= '9'))) {
                out[j++] = '_';
            }
            out[j++] = (char)(c - 'A' + 'a');
        } else {
            out[j++] = (char)c;
        }
    }
    out[j] = '\0';
    return out;
}

static int exv_py_ensure_started(void) {
    int st = __atomic_load_n(&g_py_init_state, __ATOMIC_ACQUIRE);
    if (st == 1) return 1;
    if (st < 0) return 0;

    @autoreleasepool {
        NSString *lapisDir = exv_py_lapis_dir();
        if (!lapisDir) return 0;

        NSBundle *mainBundle = [NSBundle mainBundle];
        NSString *bundlePath = [mainBundle bundlePath];
        NSString *execPath = [mainBundle executablePath];
        if (bundlePath.length == 0 || execPath.length == 0) return 0;

        NSString *pythonHome = [bundlePath stringByAppendingPathComponent:@"python"];
        NSString *engineApp = [bundlePath stringByAppendingPathComponent:@"engine_app"];
        NSString *overlayDir = [lapisDir stringByAppendingPathComponent:@"exvius/engine_overlay"];

        NSFileManager *fm = [NSFileManager defaultManager];
        if (![fm fileExistsAtPath:[pythonHome stringByAppendingPathComponent:@"lib/python3.12"]] ||
            ![fm fileExistsAtPath:[engineApp stringByAppendingPathComponent:@"android_game.py"]]) {
            return 0;
        }

        NSString *staticRoot = exv_py_resolve_static_root(lapisDir, bundlePath);
        if (!staticRoot) {
            // Data not downloaded yet (or updater skipped without data); don't latch permanent failure.
            return 0;
        }

        NSString *writableRoot = [lapisDir stringByAppendingPathComponent:@"exvius"];
        [fm createDirectoryAtPath:writableRoot withIntermediateDirectories:YES attributes:nil error:nil];

        pthread_mutex_lock(&g_py_init_lock);
        st = __atomic_load_n(&g_py_init_state, __ATOMIC_RELAXED);
        if (st == 1) {
            pthread_mutex_unlock(&g_py_init_lock);
            return 1;
        }
        if (st < 0) {
            pthread_mutex_unlock(&g_py_init_lock);
            return 0;
        }

        exvkr_ios_log("PY_INIT home=%s static=%s writable=%s",
                      pythonHome.UTF8String, staticRoot.UTF8String, writableRoot.UTF8String);

        if (PyImport_AppendInittab("_exv_cc", &PyInit__exv_cc) != 0) {
            exvkr_ios_log("PY_INIT_ERR PyImport_AppendInittab(_exv_cc) failed");
            __atomic_store_n(&g_py_init_state, -1, __ATOMIC_RELEASE);
            pthread_mutex_unlock(&g_py_init_lock);
            return 0;
        }

        PyPreConfig pre;
        PyPreConfig_InitIsolatedConfig(&pre);
        pre.utf8_mode = 1;
        PyStatus pstatus = Py_PreInitialize(&pre);
        if (PyStatus_Exception(pstatus)) {
            exvkr_ios_log("PY_INIT_ERR Py_PreInitialize: %s", pstatus.err_msg ?: "unknown");
            __atomic_store_n(&g_py_init_state, -1, __ATOMIC_RELEASE);
            pthread_mutex_unlock(&g_py_init_lock);
            return 0;
        }

        PyConfig cfg;
        PyConfig_InitIsolatedConfig(&cfg);
        cfg.buffered_stdio = 0;
        cfg.write_bytecode = 0;
        cfg.install_signal_handlers = 0;

        pstatus = PyConfig_SetBytesString(&cfg, &cfg.home, pythonHome.fileSystemRepresentation);
        if (!PyStatus_Exception(pstatus)) {
            pstatus = PyConfig_SetBytesString(&cfg, &cfg.executable, execPath.fileSystemRepresentation);
        }
        if (!PyStatus_Exception(pstatus)) {
            pstatus = PyConfig_Read(&cfg);
        }
        if (!PyStatus_Exception(pstatus)) {
            pstatus = Py_InitializeFromConfig(&cfg);
        }
        PyConfig_Clear(&cfg);

        if (PyStatus_Exception(pstatus)) {
            exvkr_ios_log("PY_INIT_ERR Py_InitializeFromConfig: %s", pstatus.err_msg ?: "unknown");
            __atomic_store_n(&g_py_init_state, -1, __ATOMIC_RELEASE);
            pthread_mutex_unlock(&g_py_init_lock);
            return 0;
        }

        // CPython is now initialized and this thread holds the GIL.
        if (exv_py_prepend_sys_path(engineApp.fileSystemRepresentation) != 0) {
            exv_py_log_exception("PY_INIT_ERR sys.path(engine_app)");
        }
        BOOL isDir = NO;
        if ([fm fileExistsAtPath:overlayDir isDirectory:&isDir] && isDir) {
            if (exv_py_prepend_sys_path(overlayDir.fileSystemRepresentation) != 0) {
                exv_py_log_exception("PY_INIT_ERR sys.path(engine_overlay)");
            } else {
                exvkr_ios_log("PY_INIT overlay=%s", overlayDir.UTF8String);
            }
        }

        PyObject *mod = PyImport_ImportModule("android_game");
        if (!mod) {
            exv_py_log_exception("PY_INIT_ERR import android_game");
            __atomic_store_n(&g_py_init_state, -1, __ATOMIC_RELEASE);
            (void)PyEval_SaveThread();
            pthread_mutex_unlock(&g_py_init_lock);
            return 0;
        }

        PyObject *pyWritable = PyUnicode_DecodeFSDefault(writableRoot.fileSystemRepresentation);
        PyObject *pyStatic = PyUnicode_DecodeFSDefault(staticRoot.fileSystemRepresentation);
        PyObject *game = (pyWritable && pyStatic)
            ? PyObject_CallMethod(mod, "start", "OO", pyWritable, pyStatic)
            : NULL;
        Py_XDECREF(pyWritable);
        Py_XDECREF(pyStatic);

        if (!game) {
            exv_py_log_exception("PY_INIT_ERR android_game.start");
            Py_DECREF(mod);
            __atomic_store_n(&g_py_init_state, -1, __ATOMIC_RELEASE);
            (void)PyEval_SaveThread();
            pthread_mutex_unlock(&g_py_init_lock);
            return 0;
        }

        g_py_android_game = mod;
        g_py_game = game;
        __atomic_store_n(&g_py_init_state, 1, __ATOMIC_RELEASE);

        // Release the GIL so worker threads can acquire it via PyGILState_Ensure().
        (void)PyEval_SaveThread();
        pthread_mutex_unlock(&g_py_init_lock);

        exvkr_ios_log("PY_INIT ready (embedded CPython standalone mode)");
        return 1;
    }
}

// ---- Public Entry Points (exvkr.h) --------------------------------------------------------------------------

int exvkr_ios_py_is_active(void) {
    return __atomic_load_n(&g_py_init_state, __ATOMIC_ACQUIRE) == 1 ? 1 : 0;
}

void exvkr_ios_py_prewarm(void) {
    static dispatch_once_t onceToken;
    dispatch_once(&onceToken, ^{
        dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
            (void)exv_py_ensure_started();
        });
    });
}

int exvkr_ios_py_handle_http(NSString *method, NSString *path, NSDictionary *headers,
                             NSData *body, int *outStatus, NSDictionary **outHeaders,
                             NSData **outBody) {
    if (!exv_py_ensure_started()) {
        return 0;
    }

    PyGILState_STATE gstate = PyGILState_Ensure();

    int status = 500;
    NSMutableDictionary *respHeaders = [NSMutableDictionary dictionary];
    NSData *respBody = [NSData data];

    const char *cMethod = [(method ?: @"GET") UTF8String];
    const char *cPath = [(path.length > 0 ? path : @"/") UTF8String];
    PyObject *pyBody = PyBytes_FromStringAndSize(
        (body && body.length > 0) ? (const char *)body.bytes : "",
        body ? (Py_ssize_t)body.length : 0
    );
    PyObject *pyHeaders = PyDict_New();
    if (pyHeaders && headers) {
        for (id rawKey in headers) {
            id rawVal = headers[rawKey];
            NSString *kStr = [rawKey isKindOfClass:[NSString class]] ? rawKey : [rawKey description];
            NSString *vStr = [rawVal isKindOfClass:[NSString class]] ? rawVal : [rawVal description];
            if (!kStr || !vStr) continue;
            PyObject *pv = PyUnicode_FromString(vStr.UTF8String);
            if (pv) {
                PyDict_SetItemString(pyHeaders, kStr.UTF8String, pv);
                Py_DECREF(pv);
            }
        }
    }

    PyObject *resp = (pyBody && pyHeaders && cMethod && cPath)
        ? PyObject_CallMethod(g_py_game, "request", "ssOO",
                              cMethod, cPath, pyBody, pyHeaders)
        : NULL;
    Py_XDECREF(pyBody);
    Py_XDECREF(pyHeaders);

    if (!resp) {
        exv_py_log_exception("PY_HTTP_ERR");
        status = 500;
        respHeaders[@"Content-Type"] = @"application/json; charset=utf-8";
    } else {
        PyObject *stObj = PyObject_GetAttrString(resp, "status");
        if (stObj) {
            if (PyLong_Check(stObj)) {
                long v = PyLong_AsLong(stObj);
                if (!PyErr_Occurred()) status = (int)v;
                else PyErr_Clear();
            }
            Py_DECREF(stObj);
        }

        PyObject *hdrObj = PyObject_GetAttrString(resp, "headers");
        if (hdrObj) {
            if (PyDict_Check(hdrObj)) {
                PyObject *hk = NULL, *hv = NULL;
                Py_ssize_t pos = 0;
                while (PyDict_Next(hdrObj, &pos, &hk, &hv)) {
                    PyObject *hkStr = PyUnicode_Check(hk) ? Py_NewRef(hk) : PyObject_Str(hk);
                    PyObject *hvStr = PyUnicode_Check(hv) ? Py_NewRef(hv) : PyObject_Str(hv);
                    const char *ck = hkStr ? PyUnicode_AsUTF8(hkStr) : NULL;
                    const char *cv = hvStr ? PyUnicode_AsUTF8(hvStr) : NULL;
                    if (ck && cv) {
                        NSString *nk = [NSString stringWithUTF8String:ck];
                        NSString *nv = [NSString stringWithUTF8String:cv];
                        if (nk && nv) respHeaders[nk] = nv;
                    }
                    Py_XDECREF(hkStr);
                    Py_XDECREF(hvStr);
                }
            }
            Py_DECREF(hdrObj);
        }

        PyObject *bObj = PyObject_GetAttrString(resp, "body");
        if (bObj) {
            if (PyBytes_Check(bObj)) {
                Py_ssize_t blen = PyBytes_GET_SIZE(bObj);
                if (blen > 0) {
                    respBody = [NSData dataWithBytes:PyBytes_AS_STRING(bObj) length:(NSUInteger)blen];
                }
            } else if (PyByteArray_Check(bObj)) {
                Py_ssize_t blen = PyByteArray_GET_SIZE(bObj);
                if (blen > 0) {
                    respBody = [NSData dataWithBytes:PyByteArray_AS_STRING(bObj) length:(NSUInteger)blen];
                }
            } else if (PyUnicode_Check(bObj)) {
                Py_ssize_t blen = 0;
                const char *s = PyUnicode_AsUTF8AndSize(bObj, &blen);
                if (s && blen > 0) {
                    respBody = [NSData dataWithBytes:s length:(NSUInteger)blen];
                }
            }
            Py_DECREF(bObj);
        }

        if (PyErr_Occurred()) {
            exv_py_log_exception("PY_HTTP_POST");
        }
        Py_DECREF(resp);
    }

    PyGILState_Release(gstate);

    if (outStatus) *outStatus = status;
    if (outHeaders) *outHeaders = respHeaders;
    if (outBody) *outBody = respBody;
    return 1;
}

char *exvkr_ios_py_bridge(const char *method, int nargs, const char *const *args) {
    if (!method || nargs < 0 || (nargs > 0 && !args)) return NULL;
    if (!exv_py_ensure_started()) return NULL;

    PyGILState_STATE gstate = PyGILState_Ensure();
    char *out = NULL;

    PyObject *fn = PyObject_GetAttrString(g_py_android_game, method);
    if (!fn) {
        PyErr_Clear();
        char *snake = exv_py_camel_to_snake(method);
        if (snake) {
            fn = PyObject_GetAttrString(g_py_android_game, snake);
            free(snake);
        }
    }

    if (!fn) {
        exv_py_log_exception("PY_BRIDGE_LOOKUP");
        PyGILState_Release(gstate);
        return NULL;
    }

    PyObject *callArgs = PyTuple_New((Py_ssize_t)(nargs + 1));
    if (callArgs) {
        Py_INCREF(g_py_game);
        PyTuple_SET_ITEM(callArgs, 0, g_py_game);
        for (int i = 0; i < nargs; i++) {
            PyObject *s = args[i] ? PyUnicode_FromString(args[i]) : Py_NewRef(Py_None);
            if (!s) {
                Py_DECREF(callArgs);
                callArgs = NULL;
                break;
            }
            PyTuple_SET_ITEM(callArgs, i + 1, s);
        }
    }

    PyObject *ret = callArgs ? PyObject_CallObject(fn, callArgs) : NULL;
    Py_XDECREF(callArgs);
    Py_DECREF(fn);

    if (!ret) {
        exv_py_log_exception("PY_BRIDGE_ERR");
    } else {
        if (ret == Py_None) {
            out = NULL;
        } else if (PyBool_Check(ret)) {
            out = strdup(ret == Py_True ? "true" : "false");
        } else if (PyUnicode_Check(ret)) {
            const char *utf8 = PyUnicode_AsUTF8(ret);
            if (utf8) out = strdup(utf8);
        } else {
            PyObject *sObj = PyObject_Str(ret);
            if (sObj) {
                const char *utf8 = PyUnicode_AsUTF8(sObj);
                if (utf8) out = strdup(utf8);
                Py_DECREF(sObj);
            }
        }
        if (PyErr_Occurred()) {
            exv_py_log_exception("PY_BRIDGE_CONV");
        }
        Py_DECREF(ret);
    }

    PyGILState_Release(gstate);
    return out;
}
