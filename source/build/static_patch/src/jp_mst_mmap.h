#ifndef EXVKR_JP_MST_MMAP_H
#define EXVKR_JP_MST_MMAP_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define EXVKR_MST_MAGIC "MSTBIN01"
#define EXVKR_MST_VERSION 1u
#define EXVKR_MST_FLAG_CRC32 1u

#define EXVKR_MST_HEADER_SIZE 64u
#define EXVKR_MST_TABLE_ENTRY_SIZE 24u
#define EXVKR_MST_RECORD_ENTRY_SIZE 16u

typedef struct exvkr_mst_reader exvkr_mst_reader;

typedef struct {
  uint8_t magic[8];
  uint32_t version;
  uint32_t flags;
  uint32_t table_count;
  uint32_t record_count;
  uint64_t table_index_offset;
  uint64_t record_index_offset;
  uint64_t payload_offset;
  uint64_t total_size;
  uint32_t crc32;
  uint32_t reserved;
} exvkr_mst_header;

typedef struct {
  uint64_t table_token;
  uint32_t first_record;
  uint32_t record_count;
  uint32_t name_off;
  uint16_t name_len;
  uint16_t reserved;
} exvkr_mst_table_entry;

typedef struct {
  int64_t record_id;
  uint32_t payload_off;
  uint32_t payload_len;
} exvkr_mst_record_entry;

enum {
  EXVKR_MST_OK = 0,
  EXVKR_MST_ERR_ARG = -1,
  EXVKR_MST_ERR_IO = -2,
  EXVKR_MST_ERR_MAGIC = -3,
  EXVKR_MST_ERR_VERSION = -4,
  EXVKR_MST_ERR_BOUNDS = -5,
  EXVKR_MST_ERR_CRC = -6,
  EXVKR_MST_ERR_NOMEM = -7,
  EXVKR_MST_ERR_NOT_FOUND = -8
};

uint64_t exvkr_mst_hash64(const char *s, size_t len);
uint32_t exvkr_mst_crc32(const uint8_t *data, size_t len);

/* Open a .mstbin container zero-copy (mmap on POSIX, MapViewOfFile/fread on Windows).
 * Performs O(1) header/bounds validation only for instant lazy-paged startup. */
int exvkr_mst_open(const char *path, exvkr_mst_reader **out);
int exvkr_mst_open_memory(const uint8_t *data, size_t size, exvkr_mst_reader **out);
/* Explicitly verify full-file IEEE CRC32 (if EXVKR_MST_FLAG_CRC32 is set). */
int exvkr_mst_verify_crc(const exvkr_mst_reader *r);
void exvkr_mst_close(exvkr_mst_reader *r);

/* Metadata accessors */
uint32_t exvkr_mst_table_count(const exvkr_mst_reader *r);
uint32_t exvkr_mst_record_count(const exvkr_mst_reader *r);
uint64_t exvkr_mst_total_size(const exvkr_mst_reader *r);

/* O(log T + log R) zero-copy lookup returning pointer into mapped payload (not NUL-terminated). */
int exvkr_mst_find(const exvkr_mst_reader *r, uint64_t table_token, int64_t record_id,
                   const char **out_ptr, uint32_t *out_len);

int exvkr_mst_find_by_name(const exvkr_mst_reader *r, const char *table_name, int64_t record_id,
                           const char **out_ptr, uint32_t *out_len);

/* Find the contiguous record range for a table token. */
int exvkr_mst_table_range(const exvkr_mst_reader *r, uint64_t table_token,
                          uint32_t *out_first, uint32_t *out_count);

#ifdef __cplusplus
}
#endif

#endif /* EXVKR_JP_MST_MMAP_H */
