/* Independent cross-architecture control. No game binaries are loaded.
 * Accepts only the local CoC-AI case schema; tick unit is 100 ms. */
#include "clash_sim.h"
#include <stddef.h>
#include <string.h>

extern int32_t control_score(const unsigned char *data, size_t length, int32_t values[5]);
static int ready;
// Explicitly distinguish this fixture from providers accepting a game library.
const int clash_control_only = 1;

int clash_initialize(const char *library, const char *assets) {
    ready = !strcmp(library, "coc-ai-control") && !strcmp(assets, "cn-hp-input");
    return ready ? 0 : 409;
}

int clash_run(const char *document, int32_t length, ClashFrame *frames, int32_t count, ClashResult *result) {
    if (!ready || !document || !result || length <= 0 || frames || count) return 400;
    int32_t values[5];
    int status = control_score((const unsigned char *)document, (size_t)length, values);
    if (status) return status;
    *result = (ClashResult){.end_tick = values[0], .tick = values[0], .command_count = values[1],
                            .stars = values[2], .destruction = values[3], .context_finished = 1,
                            .score_finalized = 1, .pending_commands = values[4]};
    return 0;
}
