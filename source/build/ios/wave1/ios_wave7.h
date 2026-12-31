#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
int w7_dispatch(int id, uint64_t *x, uintptr_t sp, uintptr_t base);
void *mst_pool_manager(void);
#ifdef __cplusplus
}
#endif
