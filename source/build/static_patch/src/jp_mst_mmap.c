#include "jp_mst_mmap.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

struct exvkr_mst_reader {
  const uint8_t *base;
  size_t size;
  uint32_t table_count;
  uint32_t record_count;
  uint64_t table_index_offset;
  uint64_t record_index_offset;
  uint64_t payload_offset;
  uint64_t payload_size;
  int mode; /* 0 = borrowed memory, 1 = malloc, 2 = POSIX mmap, 3 = Win32 MapViewOfFile */
#if defined(_WIN32)
  HANDLE hfile;
  HANDLE hmap;
#else
  int fd;
#endif
};

static uint16_t rd_u16_le(const uint8_t *p) {
  return (uint16_t)((uint16_t)p[0] | ((uint16_t)p[1] << 8));
}

static uint32_t rd_u32_le(const uint8_t *p) {
  return (uint32_t)p[0] |
         ((uint32_t)p[1] << 8) |
         ((uint32_t)p[2] << 16) |
         ((uint32_t)p[3] << 24);
}

static uint64_t rd_u64_le(const uint8_t *p) {
  return (uint64_t)rd_u32_le(p) | ((uint64_t)rd_u32_le(p + 4) << 32);
}

static int64_t rd_i64_le(const uint8_t *p) {
  return (int64_t)rd_u64_le(p);
}

uint64_t exvkr_mst_hash64(const char *s, size_t len) {
  uint64_t h = 14695981039346656037ULL;
  if (!s) return h;
  for (size_t i = 0; i < len; i++) {
    h ^= (uint8_t)s[i];
    h *= 1099511628211ULL;
  }
  return h;
}

uint32_t exvkr_mst_crc32(const uint8_t *data, size_t len) {
  uint32_t crc = 0xFFFFFFFFu;
  if (!data) return 0u;
  for (size_t i = 0; i < len; i++) {
    crc ^= data[i];
    for (int b = 0; b < 8; b++) {
      uint32_t mask = (uint32_t)-(int32_t)(crc & 1u);
      crc = (crc >> 1) ^ (0xEDB88320u & mask);
    }
  }
  return ~crc;
}

static uint32_t mst_crc32_header_zeroed(const uint8_t *data, size_t len) {
  uint32_t crc = 0xFFFFFFFFu;
  for (size_t i = 0; i < len; i++) {
    uint8_t byte = (i >= 56u && i < 60u) ? 0u : data[i];
    crc ^= byte;
    for (int b = 0; b < 8; b++) {
      uint32_t mask = (uint32_t)-(int32_t)(crc & 1u);
      crc = (crc >> 1) ^ (0xEDB88320u & mask);
    }
  }
  return ~crc;
}

static int mst_mul_overflow_u64(uint64_t a, uint64_t b, uint64_t *out) {
  if (a != 0 && b > UINT64_MAX / a) return 1;
  *out = a * b;
  return 0;
}

static int mst_add_overflow_u64(uint64_t a, uint64_t b, uint64_t *out) {
  if (b > UINT64_MAX - a) return 1;
  *out = a + b;
  return 0;
}

static int mst_validate(exvkr_mst_reader *r) {
  if (!r->base || r->size < EXVKR_MST_HEADER_SIZE) return EXVKR_MST_ERR_BOUNDS;
  if (memcmp(r->base, EXVKR_MST_MAGIC, 8) != 0) return EXVKR_MST_ERR_MAGIC;

  uint32_t version = rd_u32_le(r->base + 8);
  if (version != EXVKR_MST_VERSION) return EXVKR_MST_ERR_VERSION;

  uint32_t flags = rd_u32_le(r->base + 12);
  uint32_t table_count = rd_u32_le(r->base + 16);
  uint32_t record_count = rd_u32_le(r->base + 20);
  uint64_t tbl_off = rd_u64_le(r->base + 24);
  uint64_t rec_off = rd_u64_le(r->base + 32);
  uint64_t pay_off = rd_u64_le(r->base + 40);
  uint64_t total_size = rd_u64_le(r->base + 48);
  uint32_t stored_crc = rd_u32_le(r->base + 56);

  if (total_size != (uint64_t)r->size) return EXVKR_MST_ERR_BOUNDS;

  uint64_t tbl_bytes = 0, tbl_end = 0;
  uint64_t rec_bytes = 0, rec_end = 0;
  if (mst_mul_overflow_u64(table_count, EXVKR_MST_TABLE_ENTRY_SIZE, &tbl_bytes) ||
      mst_add_overflow_u64(tbl_off, tbl_bytes, &tbl_end))
    return EXVKR_MST_ERR_BOUNDS;
  if (mst_mul_overflow_u64(record_count, EXVKR_MST_RECORD_ENTRY_SIZE, &rec_bytes) ||
      mst_add_overflow_u64(rec_off, rec_bytes, &rec_end))
    return EXVKR_MST_ERR_BOUNDS;

  if (tbl_off < EXVKR_MST_HEADER_SIZE || tbl_end > total_size) return EXVKR_MST_ERR_BOUNDS;
  if (rec_off < EXVKR_MST_HEADER_SIZE || rec_end > total_size) return EXVKR_MST_ERR_BOUNDS;
  if (pay_off < EXVKR_MST_HEADER_SIZE || pay_off > total_size) return EXVKR_MST_ERR_BOUNDS;
  if (tbl_end > rec_off || rec_end > pay_off) return EXVKR_MST_ERR_BOUNDS;

  (void)flags;
  (void)stored_crc;

  r->table_count = table_count;
  r->record_count = record_count;
  r->table_index_offset = tbl_off;
  r->record_index_offset = rec_off;
  r->payload_offset = pay_off;
  r->payload_size = total_size - pay_off;
  return EXVKR_MST_OK;
}

int exvkr_mst_verify_crc(const exvkr_mst_reader *r) {
  if (!r || !r->base || r->size < EXVKR_MST_HEADER_SIZE) return EXVKR_MST_ERR_ARG;
  uint32_t flags = rd_u32_le(r->base + 12);
  if (!(flags & EXVKR_MST_FLAG_CRC32)) return EXVKR_MST_OK;
  uint32_t stored_crc = rd_u32_le(r->base + 56);
  uint32_t calc = mst_crc32_header_zeroed(r->base, r->size);
  return (calc == stored_crc) ? EXVKR_MST_OK : EXVKR_MST_ERR_CRC;
}

int exvkr_mst_open_memory(const uint8_t *data, size_t size, exvkr_mst_reader **out) {
  if (!data || !out) return EXVKR_MST_ERR_ARG;
  *out = NULL;
  exvkr_mst_reader *r = (exvkr_mst_reader *)calloc(1, sizeof *r);
  if (!r) return EXVKR_MST_ERR_NOMEM;
  r->base = data;
  r->size = size;
  r->mode = 0;
#if !defined(_WIN32)
  r->fd = -1;
#endif
  int rc = mst_validate(r);
  if (rc != EXVKR_MST_OK) {
    free(r);
    return rc;
  }
  *out = r;
  return EXVKR_MST_OK;
}

int exvkr_mst_open(const char *path, exvkr_mst_reader **out) {
  if (!path || !out) return EXVKR_MST_ERR_ARG;
  *out = NULL;
  exvkr_mst_reader *r = (exvkr_mst_reader *)calloc(1, sizeof *r);
  if (!r) return EXVKR_MST_ERR_NOMEM;

#if defined(_WIN32)
  r->hfile = CreateFileA(path, GENERIC_READ, FILE_SHARE_READ, NULL,
                         OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, NULL);
  if (r->hfile != INVALID_HANDLE_VALUE) {
    LARGE_INTEGER fsz;
    if (GetFileSizeEx(r->hfile, &fsz) && fsz.QuadPart >= EXVKR_MST_HEADER_SIZE) {
      r->hmap = CreateFileMappingA(r->hfile, NULL, PAGE_READONLY, 0, 0, NULL);
      if (r->hmap) {
        void *view = MapViewOfFile(r->hmap, FILE_MAP_READ, 0, 0, 0);
        if (view) {
          r->base = (const uint8_t *)view;
          r->size = (size_t)fsz.QuadPart;
          r->mode = 3;
          int rc = mst_validate(r);
          if (rc != EXVKR_MST_OK) { exvkr_mst_close(r); return rc; }
          *out = r;
          return EXVKR_MST_OK;
        }
        CloseHandle(r->hmap);
        r->hmap = NULL;
      }
    }
    CloseHandle(r->hfile);
    r->hfile = INVALID_HANDLE_VALUE;
  }
  /* Fallback to fread if mapping failed */
  FILE *fp = fopen(path, "rb");
  if (!fp) { free(r); return EXVKR_MST_ERR_IO; }
  if (fseek(fp, 0, SEEK_END) != 0) { fclose(fp); free(r); return EXVKR_MST_ERR_IO; }
  long sz = ftell(fp);
  if (sz < (long)EXVKR_MST_HEADER_SIZE || fseek(fp, 0, SEEK_SET) != 0) {
    fclose(fp); free(r); return EXVKR_MST_ERR_BOUNDS;
  }
  uint8_t *buf = (uint8_t *)malloc((size_t)sz);
  if (!buf) { fclose(fp); free(r); return EXVKR_MST_ERR_NOMEM; }
  if (fread(buf, 1, (size_t)sz, fp) != (size_t)sz) {
    free(buf); fclose(fp); free(r); return EXVKR_MST_ERR_IO;
  }
  fclose(fp);
  r->base = buf;
  r->size = (size_t)sz;
  r->mode = 1;
#else
  r->fd = open(path, O_RDONLY);
  if (r->fd < 0) { free(r); return EXVKR_MST_ERR_IO; }
  struct stat st;
  if (fstat(r->fd, &st) != 0 || st.st_size < (off_t)EXVKR_MST_HEADER_SIZE) {
    close(r->fd); free(r); return EXVKR_MST_ERR_BOUNDS;
  }
  void *map = mmap(NULL, (size_t)st.st_size, PROT_READ, MAP_PRIVATE, r->fd, 0);
  if (map == MAP_FAILED) {
    close(r->fd); free(r); return EXVKR_MST_ERR_IO;
  }
  r->base = (const uint8_t *)map;
  r->size = (size_t)st.st_size;
  r->mode = 2;
#endif
  int rc = mst_validate(r);
  if (rc != EXVKR_MST_OK) {
    exvkr_mst_close(r);
    return rc;
  }
  *out = r;
  return EXVKR_MST_OK;
}

void exvkr_mst_close(exvkr_mst_reader *r) {
  if (!r) return;
#if defined(_WIN32)
  if (r->mode == 3) {
    if (r->base) UnmapViewOfFile(r->base);
    if (r->hmap) CloseHandle(r->hmap);
    if (r->hfile && r->hfile != INVALID_HANDLE_VALUE) CloseHandle(r->hfile);
  } else if (r->mode == 1) {
    free((void *)r->base);
  }
#else
  if (r->mode == 2) {
    if (r->base) munmap((void *)r->base, r->size);
    if (r->fd >= 0) close(r->fd);
  } else if (r->mode == 1) {
    free((void *)r->base);
  }
#endif
  free(r);
}

uint32_t exvkr_mst_table_count(const exvkr_mst_reader *r) {
  return r ? r->table_count : 0u;
}

uint32_t exvkr_mst_record_count(const exvkr_mst_reader *r) {
  return r ? r->record_count : 0u;
}

uint64_t exvkr_mst_total_size(const exvkr_mst_reader *r) {
  return r ? (uint64_t)r->size : 0u;
}

static int mst_find_table(const exvkr_mst_reader *r, uint64_t table_token,
                          exvkr_mst_table_entry *out) {
  uint32_t lo = 0, hi = r->table_count;
  const uint8_t *tbl_base = r->base + r->table_index_offset;
  while (lo < hi) {
    uint32_t mid = lo + (hi - lo) / 2;
    const uint8_t *p = tbl_base + (size_t)mid * EXVKR_MST_TABLE_ENTRY_SIZE;
    uint64_t tok = rd_u64_le(p);
    if (tok == table_token) {
      out->table_token = tok;
      out->first_record = rd_u32_le(p + 8);
      out->record_count = rd_u32_le(p + 12);
      out->name_off = rd_u32_le(p + 16);
      out->name_len = rd_u16_le(p + 20);
      out->reserved = rd_u16_le(p + 22);
      return EXVKR_MST_OK;
    }
    if (tok < table_token) lo = mid + 1;
    else hi = mid;
  }
  return EXVKR_MST_ERR_NOT_FOUND;
}

int exvkr_mst_table_range(const exvkr_mst_reader *r, uint64_t table_token,
                          uint32_t *out_first, uint32_t *out_count) {
  if (!r) return EXVKR_MST_ERR_ARG;
  exvkr_mst_table_entry te;
  int rc = mst_find_table(r, table_token, &te);
  if (rc != EXVKR_MST_OK) return rc;
  if ((uint64_t)te.first_record + te.record_count > r->record_count)
    return EXVKR_MST_ERR_BOUNDS;
  if (out_first) *out_first = te.first_record;
  if (out_count) *out_count = te.record_count;
  return EXVKR_MST_OK;
}

int exvkr_mst_find(const exvkr_mst_reader *r, uint64_t table_token, int64_t record_id,
                   const char **out_ptr, uint32_t *out_len) {
  if (!r || !out_ptr || !out_len) return EXVKR_MST_ERR_ARG;
  *out_ptr = NULL;
  *out_len = 0;

  exvkr_mst_table_entry te;
  int rc = mst_find_table(r, table_token, &te);
  if (rc != EXVKR_MST_OK) return rc;
  if ((uint64_t)te.first_record + te.record_count > r->record_count)
    return EXVKR_MST_ERR_BOUNDS;

  const uint8_t *rec_base = r->base + r->record_index_offset +
                            (size_t)te.first_record * EXVKR_MST_RECORD_ENTRY_SIZE;
  uint32_t lo = 0, hi = te.record_count;
  while (lo < hi) {
    uint32_t mid = lo + (hi - lo) / 2;
    const uint8_t *p = rec_base + (size_t)mid * EXVKR_MST_RECORD_ENTRY_SIZE;
    int64_t id = rd_i64_le(p);
    if (id == record_id) {
      uint32_t off = rd_u32_le(p + 8);
      uint32_t len = rd_u32_le(p + 12);
      if ((uint64_t)off + (uint64_t)len > r->payload_size)
        return EXVKR_MST_ERR_BOUNDS;
      *out_ptr = (const char *)(r->base + r->payload_offset + off);
      *out_len = len;
      return EXVKR_MST_OK;
    }
    if (id < record_id) lo = mid + 1;
    else hi = mid;
  }
  return EXVKR_MST_ERR_NOT_FOUND;
}

int exvkr_mst_find_by_name(const exvkr_mst_reader *r, const char *table_name, int64_t record_id,
                           const char **out_ptr, uint32_t *out_len) {
  if (!table_name) return EXVKR_MST_ERR_ARG;
  uint64_t tok = exvkr_mst_hash64(table_name, strlen(table_name));
  return exvkr_mst_find(r, tok, record_id, out_ptr, out_len);
}
