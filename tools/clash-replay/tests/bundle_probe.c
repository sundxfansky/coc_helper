// Reproduce the upstream executable -> shared library -> platform loader boundary.
// This is not a provider: it never invokes private game methods or simulates battles.
#include <stdio.h>
#ifdef LOADER_DSO
#include <dlfcn.h>
#include <string.h>
#include "clash_sim.h"

int check_load(const char *path, const char *assets, int control) {
    char name[1024];
    const char *samples[] = {"logic/buildings.csv", "logic/effects.csv", "csv/particle_emitters.csv"};
    for (unsigned i = 0; i < sizeof samples / sizeof samples[0]; ++i) {
        int n = snprintf(name, sizeof name, "%s/%s", assets, samples[i]);
        if (n <= 0 || (size_t)n >= sizeof name) return 2;
        FILE *file = fopen(name, "rb");
        if (!file) return 2;
        int c = fgetc(file);
        fclose(file);
        if (c == EOF) return 2;
    }
    puts("assetsReadable");
    puts("loaderEntered");
    void *handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    if (!handle) {
        fprintf(stderr, "%s\n", dlerror());
        return 3;
    }
    puts("loaderReturned");
    if (control) {
        __typeof__(&clash_initialize) init = dlsym(handle, "clash_initialize");
        if (!init || !dlsym(handle, "clash_control_only") || !dlsym(handle, "clash_run")) return 4;
        if (init("coc-ai-control", "cn-hp-input")) return 5;
        puts("controlInitialized");
    }
    return 0;
}
#else
#include <string.h>
extern int check_load(const char *, const char *, int);
int main(int argc, char **argv) {
    if (argc != 4) return 1;
    setvbuf(stdout, NULL, _IONBF, 0);
    puts("linkedProbeReady");
    return check_load(argv[1], argv[2], !strcmp(argv[3], "control"));
}
#endif
