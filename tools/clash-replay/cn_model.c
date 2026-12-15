/* Project adapter for the offline release-specific input model. Not a game SDK.
 * One thread per worker. finalTick uses model steps, not vendor ticks. */
#include "clash_sim.h"
#include <stddef.h>
#include <string.h>

extern int32_t cn_model_init(void);
extern int32_t cn_model_run(const unsigned char *, size_t, int32_t values[5], char **report);
extern void cn_model_release(char *report);

#ifdef INTL_190032019
#define MODEL_NAME "intl-model-190032019"
#else
#define MODEL_NAME "cn-model-191000001"
#endif
const int clash_control_only = 1;
static int ready;
static char *trace;

static void clear_trace(void) {
    cn_model_release(trace);
    trace = NULL;
}

/* Valid only until the next run or initialization. */
const char *clash_model_trace(void) { return trace; }

int clash_initialize(const char *library, const char *assets) {
    ready = 0;
    clear_trace();
    if (!library || !assets || strcmp(library, MODEL_NAME) ||
        strcmp(assets, "compiled-tables")) return 409;
    int status = cn_model_init();
    ready = !status;
    return status;
}

int clash_run(const char *document, int32_t length, ClashFrame *frames, int32_t count, ClashResult *result) {
    clear_trace();
    if (!ready || !document || !result || length <= 0 || frames || count) return 400;
    int32_t values[5];
    int status = cn_model_run((const unsigned char *)document, (size_t)length, values, &trace);
    if (status) return status;
    *result = (ClashResult){.end_tick = values[0], .tick = values[0], .command_count = values[1],
        .stars = values[2], .destruction = values[3], .context_finished = 1,
        .score_finalized = 1, .pending_commands = values[4]};
    return 0;
}
