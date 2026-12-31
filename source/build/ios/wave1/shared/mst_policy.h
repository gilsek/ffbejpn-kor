#pragma once
#include <string.h>

enum { MST_MAIN, MST_COMMON, MST_LEGACY };
enum { MST_ABILITY = 1, MST_MAGIC = 2, MST_DICTIONARIES = 3 };
typedef struct {
    const char *name;
    unsigned tier, kind, produces, requires_mask;
} MstRule;

/* A stable topological order. Epoch 0/1 can overlap. Even on a worker
 * miss the producers run before the first unclassified main-thread table.
 * All unclassified tables keep the original relative order. */
static inline MstRule mst_policy(const char *name) {
    static const MstRule rules[] = {
        {"F_ABILITY_MST", 0, MST_COMMON, MST_ABILITY, 0},
        {"F_MISSION_MST", 0, MST_LEGACY, 0, 0},
        {"F_UNIT_MST", 0, MST_COMMON, 0, 0},
        {"F_LIMITBURST_MST", 0, MST_COMMON, 0, 0},
        {"F_UNIT_SERIES_LV_ACQUIRE_MST", 1, MST_COMMON, 0, 0},
        {"F_ABILITY_EXPLAIN_MST", 1, MST_COMMON, 0, 0},
        {"F_SUMALLY_REWARD_MST", 1, MST_COMMON, 0, 0},
        {"F_SEASON_EVENT_REWARD_MST", 1, MST_COMMON, 0, 0},
        {"F_MAGIC_MST", 2, MST_MAIN, MST_MAGIC, 0},
        {"F_EQUIP_ITEM_MST", 3, MST_MAIN, 0, MST_DICTIONARIES},
        {"F_GUEST_UNIT_MST", 3, MST_MAIN, 0, MST_DICTIONARIES}
    };
    if (name) for (unsigned i = 0; i < sizeof rules / sizeof *rules; ++i)
        if (!strcmp(name, rules[i].name)) return rules[i];
    /* Includes SWITCH, TEAM_LV, RESOURCE_MAP, EFFECT, season ability
     * (0x15ed78c), gacha selection (0x1548b80) and future tables. */
    MstRule serial = {name, 3, MST_MAIN, 0, 0};
    return serial;
}
