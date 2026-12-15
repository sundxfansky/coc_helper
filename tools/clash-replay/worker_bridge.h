#ifndef WORKER_BRIDGE_H
#define WORKER_BRIDGE_H

// The external backend implements only the project's public C contract.
// Never treat an APK's game library as a worker backend.
#if !defined(__ANDROID__) || !defined(__aarch64__)
#error The external worker build currently targets Android arm64-v8a.
#endif
#include <dlfcn.h>
#include "clash_sim.h"

#define WORKER_METHODS(X) \
    X(initialize) X(run_visual) X(watch_actor_exits) X(load) X(reset) \
    X(state) X(step) X(live_visual) X(recalled_groups) X(close) \
    X(release_frames) X(release_actor_frames) X(release_beam_frames) \
    X(release_spell_frames) X(release_defense_frames)

struct WorkerBridge {
#define DECLARE(name) __typeof__(&clash_##name) clash_##name;
    WORKER_METHODS(DECLARE)
    DECLARE(run)
    int control_only;
    const char *(*model_trace)(void);
#undef DECLARE
};
static struct WorkerBridge bridge;

// No game or assets are opened by this check. Resolve the selected API before
// publishing it; a partial provider must never reach the protocol handshake.
static const char *open_bridge(int scores_only) {
    void *handle = dlopen("libclash_sim.so", RTLD_NOW | RTLD_LOCAL);
    if (!handle) {
        fprintf(stderr, "ARM64 bridge unavailable: %s\n", dlerror());
        return "bridge_unavailable";
    }
    struct WorkerBridge candidate = {0};
#define RESOLVE(name) do { \
        candidate.clash_##name = (__typeof__(&clash_##name))dlsym(handle, "clash_" #name); \
        if (!candidate.clash_##name) { \
            dlclose(handle); \
            return "missing_clash_" #name; \
        } \
    } while (0);
    if (scores_only) {
        RESOLVE(initialize)
        RESOLVE(run)
        candidate.control_only = dlsym(handle, "clash_control_only") != NULL;
        if (candidate.control_only) {
            candidate.model_trace = (const char *(*)(void))dlsym(handle, "clash_model_trace");
        }
    } else {
        if (dlsym(handle, "clash_control_only") || dlsym(handle, "clash_model_trace")) {
            dlclose(handle);
            return "control_not_full_runtime";
        }
        WORKER_METHODS(RESOLVE)
    }
#undef RESOLVE
    // The provider stays loaded for the worker's lifetime.
    bridge = candidate;
    return NULL;
}
#undef WORKER_METHODS
#endif
