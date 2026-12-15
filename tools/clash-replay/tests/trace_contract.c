/* Synthetic wire vector, never a provider for game data. Requires test-only
 * arguments and exact test bytes. The samples encode tick counters, not combat. */
#include "clash_sim.h"
#include <string.h>

#define ORDER "{\"ct\":7,\"c\":{\"base\":{\"t\":3}}}"
#define START "{\"level\":{\"buildings\":[{\"id\":41,\"data\":42}]},\"end_tick\":16,\"cmd\":["
#define STOP "]}"
#define MATCH(p,n,s) ((n) == (int)(sizeof(s) - 1) && !memcmp((p), (s), sizeof(s) - 1))

struct ClashSession { int tick, seen; };
static ClashSession state;
static ClashBuilding buildings[17];
static ClashActor actors[17];
static ClashActorVisual visual = {.team=0, .level=2, .target_id=41, .flags=0};
static int ready;

int clash_initialize(const char *library, const char *assets) {
    ready = !strcmp(library, "trace-test-only") && !strcmp(assets, "no-assets");
    return ready ? 0 : 409;
}
static void row(int t, int seen, ClashFrame *f, ClashActorFrame *a, ClashActorVisual **v) {
    buildings[t] = (ClashBuilding){41,42,0,seen && t==16 ? 0 : 12345,12345};
    *f = (ClashFrame){t,1,&buildings[t]};
    if (a) {
        actors[t] = (ClashActor){43,44,t,-t,100,100};
        *a = (ClashActorFrame){t,seen && t>3,&actors[t]};
        *v = &visual;
    }
}
static void counters(int t, int seen, ClashResult *out) {
    *out = (ClashResult){.tick=t,.end_tick=16,.command_count=seen,.score_finalized=t==16,
                         .context_finished=t==16,.stars=seen && t==16 ? 3:0,.destruction=seen && t==16 ? 100:0};
}
int clash_run_visual(const char *p, int32_t n, ClashFrame *f, int32_t count, ClashActorFrame *a,
                     int32_t ac, int health, ClashResult *result, ClashProjectileCapture *shots,
                     ClashDefenseCapture *defenses, ClashActorVisual **v) {
    int seen=MATCH(p,n,START ORDER STOP);
    if (!ready || (!seen && !MATCH(p,n,START STOP)) || (ac && (!health || !v || count!=ac))) return 422;
    for (int i=0;i<count;i++) {
        if (f[i].tick<0 || f[i].tick>16 || (ac && a[i].tick!=f[i].tick)) return 422;
        row(f[i].tick,seen,&f[i],ac ? &a[i]:NULL,ac ? &v[i]:NULL);
    }
    counters(16,seen,result);
    return 0;
}
int clash_load(const char *p, int32_t n, ClashSession **s) {
    if (!ready || !MATCH(p,n,START STOP)) return 422;
    *s=&state;
    return clash_reset(*s);
}
int clash_reset(ClashSession *s) { *s=(ClashSession){0}; return 0; }
int clash_state(ClashSession *s, ClashFrame *f, ClashResult *r) {
    row(s->tick,s->seen,f,NULL,NULL);
    counters(s->tick,s->seen,r);
    return 0;
}
int clash_live_visual(ClashSession *s, int32_t tick, const char *cmd, int32_t length,
                      ClashFrame *f, ClashActorFrame *a, int health, ClashResult *r,
                      ClashCommandReceipts *receipts, ClashProjectileCapture *shots, ClashDefenseCapture *defenses,
                      ClashActorVisual **v) {
    if (!s || !a || !f || !v || !health || tick<s->tick || tick>16) return 422;
    receipts->count=0;
    if (length) {
        if (s->tick!=3 || tick!=4 || s->seen || !MATCH(cmd,length,"{\"cmd\":[" ORDER STOP)) return 422;
        receipts->count=1;
        receipts->applied[0]=1;
        s->seen=1;
    }
    s->tick=tick;
    row(tick,s->seen,f,a,v);
    counters(tick,s->seen,r);
    return 0;
}
void clash_watch_actor_exits(ClashExitObserver observer) {}
int clash_step(ClashSession *s, int32_t tick, const ClashDeployment *d) { return 501; }
int32_t clash_recalled_groups(ClashSession *s, ClashRecallGroup *g, int32_t cap) { return 0; }
void clash_close(ClashSession *s) {}
void clash_release_frames(ClashFrame *f, int32_t n) {}
void clash_release_actor_frames(ClashActorFrame *f, int32_t n) {}
void clash_release_beam_frames(ClashBeamFrame *f, int32_t n) {}
void clash_release_spell_frames(ClashSpellFrame *f, int32_t n) {}
void clash_release_defense_frames(ClashDefenseFrame *f, int32_t n) {}
