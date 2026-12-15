// Protocol fixture only. No engine, documents, scores, files, or client calls.
#include "clash_sim.h"
#include <string.h>

int clash_initialize(const char *library, const char *assets) {
    return strcmp(library, "test-only") || strcmp(assets, "no-assets") ? 501 : 0;
}
#ifndef PARTIAL_PROVIDER
int clash_run_visual(const char *document, int32_t length, ClashFrame *frames, int32_t count,
                     ClashActorFrame *actors, int32_t actor_count, int health, ClashResult *result,
                     ClashProjectileCapture *shots, ClashDefenseCapture *defenses, ClashActorVisual **visuals) {
    return length == 2 && !memcmp(document, "{}", 2) && count == 0 && actor_count == 0 ? 501 : 400;
}
void clash_watch_actor_exits(ClashExitObserver observer) {}
int clash_load(const char *document, int32_t length, ClashSession **session) { return 501; }
int clash_reset(ClashSession *session) { return 501; }
int clash_state(ClashSession *session, ClashFrame *frame, ClashResult *result) { return 501; }
int clash_step(ClashSession *session, int32_t tick, const ClashDeployment *deployment) { return 501; }
int clash_live_visual(ClashSession *session, int32_t tick, const char *cmd, int32_t length,
                      ClashFrame *frame, ClashActorFrame *actors, int health, ClashResult *result,
                      ClashCommandReceipts *receipts, ClashProjectileCapture *shots, ClashDefenseCapture *defenses,
                      ClashActorVisual **visuals) { return 501; }
int32_t clash_recalled_groups(ClashSession *session, ClashRecallGroup *groups, int32_t capacity) { return 0; }
void clash_close(ClashSession *session) {}
void clash_release_frames(ClashFrame *frames, int32_t count) {}
void clash_release_actor_frames(ClashActorFrame *frames, int32_t count) {}
void clash_release_beam_frames(ClashBeamFrame *frames, int32_t count) {}
void clash_release_spell_frames(ClashSpellFrame *frames, int32_t count) {}
void clash_release_defense_frames(ClashDefenseFrame *frames, int32_t count) {}
#endif
