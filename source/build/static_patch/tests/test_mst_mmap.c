#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#include "../src/jp_mst_mmap.h"

static void wr_u16_le(uint8_t *p, uint16_t v) {
  p[0] = (uint8_t)(v & 0xffu);
  p[1] = (uint8_t)((v >> 8) & 0xffu);
}

static void wr_u32_le(uint8_t *p, uint32_t v) {
  p[0] = (uint8_t)(v & 0xffu);
  p[1] = (uint8_t)((v >> 8) & 0xffu);
  p[2] = (uint8_t)((v >> 16) & 0xffu);
  p[3] = (uint8_t)((v >> 24) & 0xffu);
}

static void wr_u64_le(uint8_t *p, uint64_t v) {
  wr_u32_le(p, (uint32_t)(v & 0xffffffffu));
  wr_u32_le(p + 4, (uint32_t)(v >> 32));
}

static uint64_t now_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}

static uint8_t *build_synth_mstbin(size_t rec_per_table, size_t *out_size) {
  const char *tname = "F_MISSION_MST";
  uint64_t tok = exvkr_mst_hash64(tname, strlen(tname));
  uint64_t tbl_off = 16384u;
  uint64_t rec_off = tbl_off + EXVKR_MST_TABLE_ENTRY_SIZE;
  uint64_t pay_off = ((rec_off + rec_per_table * EXVKR_MST_RECORD_ENTRY_SIZE + 16383u) / 16384u) * 16384u;

  size_t pay_cap = rec_per_table * 32u + 64u;
  uint8_t *buf = (uint8_t *)calloc(1, (size_t)pay_off + pay_cap);
  assert(buf != NULL);

  uint32_t cur_off = 0;
  for (size_t i = 0; i < rec_per_table; i++) {
    char tmp[64];
    int n = snprintf(tmp, sizeof tmp, "{\"id\":%zu,\"ok\":1}", i);
    assert(n > 0);
    memcpy(buf + pay_off + cur_off, tmp, (size_t)n);
    uint8_t *re = buf + rec_off + i * EXVKR_MST_RECORD_ENTRY_SIZE;
    wr_u64_le(re, (uint64_t)(i + 1));
    wr_u32_le(re + 8, cur_off);
    wr_u32_le(re + 12, (uint32_t)n);
    cur_off += (uint32_t)n;
  }

  size_t total = (size_t)pay_off + cur_off;
  uint8_t *te = buf + tbl_off;
  wr_u64_le(te, tok);
  wr_u32_le(te + 8, 0u);
  wr_u32_le(te + 12, (uint32_t)rec_per_table);
  wr_u32_le(te + 16, 0u);
  wr_u16_le(te + 20, 0u);
  wr_u16_le(te + 22, 0u);

  memcpy(buf, EXVKR_MST_MAGIC, 8);
  wr_u32_le(buf + 8, EXVKR_MST_VERSION);
  wr_u32_le(buf + 12, EXVKR_MST_FLAG_CRC32);
  wr_u32_le(buf + 16, 1u);
  wr_u32_le(buf + 20, (uint32_t)rec_per_table);
  wr_u64_le(buf + 24, tbl_off);
  wr_u64_le(buf + 32, rec_off);
  wr_u64_le(buf + 40, pay_off);
  wr_u64_le(buf + 48, (uint64_t)total);
  wr_u32_le(buf + 56, 0u);
  wr_u32_le(buf + 60, 0u);
  wr_u32_le(buf + 56, exvkr_mst_crc32(buf, total));

  *out_size = total;
  return buf;
}

int main(void) {
  const size_t N = 10000;
  size_t sz = 0;
  uint8_t *buf = build_synth_mstbin(N, &sz);

  exvkr_mst_reader *r = NULL;
  assert(exvkr_mst_open_memory(buf, sz, &r) == EXVKR_MST_OK);
  assert(exvkr_mst_table_count(r) == 1u);
  assert(exvkr_mst_record_count(r) == N);

  const char *ptr = NULL;
  uint32_t len = 0;
  assert(exvkr_mst_find_by_name(r, "F_MISSION_MST", 1, &ptr, &len) == EXVKR_MST_OK);
  assert(len == 15u && memcmp(ptr, "{\"id\":0,\"ok\":1}", 15) == 0);
  assert(exvkr_mst_find_by_name(r, "F_MISSION_MST", 999999, &ptr, &len) == EXVKR_MST_ERR_NOT_FOUND);
  assert(exvkr_mst_find_by_name(r, "MISSING_MST", 1, &ptr, &len) == EXVKR_MST_ERR_NOT_FOUND);

  uint64_t tok = exvkr_mst_hash64("F_MISSION_MST", strlen("F_MISSION_MST"));
  uint64_t t0 = now_ns();
  int found = 0;
  for (int i = 0; i < 100000; i++) {
    int64_t id = (int64_t)((i % (int)N) + 1);
    if (exvkr_mst_find(r, tok, id, &ptr, &len) == EXVKR_MST_OK) found++;
  }
  uint64_t t1 = now_ns();
  assert(found == 100000);
  double ms = (double)(t1 - t0) / 1e6;
  printf("TEST_MST_MMAP=PASS records=%zu lookups=100000 elapsed_ms=%.2f\n", N, ms);

  exvkr_mst_close(r);

  /* Corrupt 1 byte in payload -> CRC must fail */
  buf[sz - 1] ^= 0x55u;
  assert(exvkr_mst_open_memory(buf, sz, &r) == EXVKR_MST_OK);
  assert(exvkr_mst_verify_crc(r) == EXVKR_MST_ERR_CRC);
  exvkr_mst_close(r);
  free(buf);
  return 0;
}
