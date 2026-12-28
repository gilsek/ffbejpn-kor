#ifndef EXVKR_JP_FAST_DECODE_NATIVE_H
#define EXVKR_JP_FAST_DECODE_NATIVE_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* Returns 1 if EXVKR_NATIVE_DECODE is enabled (default), 0 if set to "0". */
int exvkr_fd_is_enabled(void);

/* MIME Base64 decoder matching Java Base64.getMimeDecoder() (ignores non-alphabet bytes). */
int exvkr_fd_b64_decode(const char *src, size_t src_len,
                        uint8_t *out, size_t out_cap, size_t *out_len);

/* AES-128-CBC decrypt with key zero-padded/truncated to 16 bytes + LapisJNI.i unpad. */
int exvkr_fd_aes128_cbc_decrypt(const uint8_t *in, size_t in_len,
                                const char *key, const char *iv,
                                uint8_t *out, size_t *out_len);

/* In-place port of FastDecode.fixMissionLine(). Returns new length (NUL-terminated). */
size_t exvkr_fd_fix_mission_line(char *buf, size_t len, size_t cap);

/* End-to-end Base64 -> AES-128-CBC -> unpad -> fixMissionLine. Returns 0 on success. */
int exvkr_fd_decode_cstring(const char *b64_in, size_t b64_len,
                            const char *key, const char *iv,
                            char *out, size_t out_cap, size_t *out_len);

#ifdef __cplusplus
}
#endif

#endif /* EXVKR_JP_FAST_DECODE_NATIVE_H */
