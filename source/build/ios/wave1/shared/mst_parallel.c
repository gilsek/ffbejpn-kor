#include "mst.h"
#include <stdlib.h>

/* The owner consumes the sorted tail only after joining the worker prefix.
 * A worker returning MST_DEFER stays in place for a serial retry. */
void mst_order(MstJob *jobs, size_t n) {
    for (size_t i = 0; i < n; ++i) {
        MstJob item = jobs[i];
        item.result = MST_DEFER;
        size_t j = i;
        while (j && jobs[j-1].rule.tier > item.rule.tier) {
            jobs[j] = jobs[j-1];
            --j;
        }
        jobs[j] = item;
    }
}

int mst_threads(void) {
    const char *enabled = getenv("EXVKR_MST_ASYNC");
    if (enabled && !strcmp(enabled, "0")) return 0;
    const char *n = getenv("EXVKR_MST_THREADS");
    if (!n || !*n) return MST_MAX_WORKERS;
    int value = 0;
    for (; *n; ++n) {
        if (*n < '0' || *n > '9') return 0;
        if (value < MST_MAX_WORKERS) value = value * 10 + (*n - '0');
    }
    return value > MST_MAX_WORKERS ? MST_MAX_WORKERS : value;
}
