#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "../src/jp_fast_decode_native.h"

int main(void) {
  /* 1. MIME Base64 decode test (with whitespace/newline ignored) */
  uint8_t out[256];
  size_t out_len = 0;
  const char *b64 = "SGVs\r\nbG8sIFdvcmxkIQ==";
  assert(exvkr_fd_b64_decode(b64, strlen(b64), out, sizeof out, &out_len) == 0);
  assert(out_len == 13u && memcmp(out, "Hello, World!", 13) == 0);

  /* 2. AES-128-CBC argument / block-alignment / error-path tests */
  const char *key = "0123456789abcdef";
  const char *iv = "dZMjkk8gFDzKHlsx";
  uint8_t bad_len[15] = {0};
  assert(exvkr_fd_aes128_cbc_decrypt(bad_len, sizeof bad_len, key, iv, out, &out_len) < 0);
  assert(exvkr_fd_aes128_cbc_decrypt(bad_len, 0u, key, iv, out, &out_len) < 0);
  assert(exvkr_fd_aes128_cbc_decrypt(NULL, 16u, key, iv, out, &out_len) < 0);

  /* 3. AES-128-CBC decrypt on 16-byte ciphertext (must reject corrupt PKCS5 padding) */
  uint8_t ct16[16];
  memset(ct16, 0xaa, sizeof ct16);
  int rc_pad = exvkr_fd_aes128_cbc_decrypt(ct16, sizeof ct16, key, iv, out, &out_len);
  assert(rc_pad == 0 || rc_pad == -3);

  /* 4. AES-128-CBC decrypt on 32-byte ciphertext (exercises CBC XOR chaining) */
  uint8_t ct32[32];
  for (size_t i = 0; i < sizeof ct32; i++) ct32[i] = (uint8_t)(i * 7u + 3u);
  int rc32 = exvkr_fd_aes128_cbc_decrypt(ct32, sizeof ct32, key, iv, out, &out_len);
  assert(rc32 == 0 || rc32 == -3);

  /* 5. fixMissionLine tests matching FastDecode.java */
  char line1[256];
  strcpy(line1, "{\"qo3PECw6\":\"32910102\",\"69fVGgcI\":\"0\"}");
  size_t l1 = exvkr_fd_fix_mission_line(line1, strlen(line1), sizeof line1);
  assert(l1 == strlen("{\"qo3PECw6\":\"32910102\",\"69fVGgcI\":\"1\"}"));
  assert(strcmp(line1, "{\"qo3PECw6\":\"32910102\",\"69fVGgcI\":\"1\"}") == 0);

  char line2[256];
  strcpy(line2, "{\"qo3PECw6\":\"32910101\",\"69fVGgcI\":\"0\"}");
  exvkr_fd_fix_mission_line(line2, strlen(line2), sizeof line2);
  assert(strcmp(line2, "{\"qo3PECw6\":\"32910101\",\"69fVGgcI\":\"0\"}") == 0);

  char line3[256];
  strcpy(line3, "{\"qo3PECw6\":\"100\",\"9Pb24aSy\":\"2\",\"1C7GDEv4\":\"abc\",\"dIPkNn61\":\"abc\"}");
  exvkr_fd_fix_mission_line(line3, strlen(line3), sizeof line3);
  assert(strcmp(line3, "{\"qo3PECw6\":\"100\",\"9Pb24aSy\":\"2\",\"1C7GDEv4\":\"\",\"dIPkNn61\":\"abc\"}") == 0);

  /* 6. Enabled flag default */
  assert(exvkr_fd_is_enabled() == 1);

  printf("TEST_FAST_DECODE_NATIVE=PASS\n");
  return 0;
}
