#include <stdint.h>

#include "exvkr.h"
#include "exvkr_sites.h"

#define TW_DEPTH_HANDLER(name)                     \
  int exvkr_h_##name(exvkr_ctx *c) {               \
    exvkr_in_talk_script++;                        \
    exvkr_call_orig(c, name);                      \
    if (exvkr_in_talk_script > 0) exvkr_in_talk_script--; \
    return 1;                                      \
  }

TW_DEPTH_HANDLER(talk_script_depth_1)
TW_DEPTH_HANDLER(talk_script_depth_2)
TW_DEPTH_HANDLER(talk_script_depth_3)
TW_DEPTH_HANDLER(talk_script_depth_4)
int exvkr_auto_wait_proc(exvkr_ctx *c);
int exvkr_h_talk_script_depth_5(exvkr_ctx *c) {
  exvkr_in_talk_script++;
  if (!exvkr_auto_wait_proc(c)) {
    exvkr_call_orig(c, talk_script_depth_5);
  }
  if (exvkr_in_talk_script > 0) exvkr_in_talk_script--;
  return 1;
}
TW_DEPTH_HANDLER(talk_script_depth_6)
TW_DEPTH_HANDLER(talk_script_depth_7)
TW_DEPTH_HANDLER(talk_script_depth_8)
TW_DEPTH_HANDLER(talk_script_depth_9)
TW_DEPTH_HANDLER(talk_script_depth_10)
TW_DEPTH_HANDLER(talk_script_depth_11)
