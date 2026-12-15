/* Contract-only link check. Never call any function in the candidate library. */
#include "clash_sim.h"
#ifdef TEST_LINK
__typeof__(&clash_initialize) const init_entry = clash_initialize;
__typeof__(&clash_run) const run_entry = clash_run;
#else
#include <dlfcn.h>
#include <stdio.h>

int main(int argc, char **argv) {
    if (argc != 2) return 2;
    setvbuf(stdout, NULL, _IONBF, 0);
    puts("probe:dlopen");
    void *library = dlopen(argv[1], RTLD_NOW | RTLD_LOCAL);
    if (!library) {
        fprintf(stderr, "%s\n", dlerror());
        return 1;
    }
    puts("probe:loaded");
    printf("probe:api:{\"clash_initialize\":%s,\"clash_run\":%s}\n",
           dlsym(library, "clash_initialize") ? "true" : "false",
           dlsym(library, "clash_run") ? "true" : "false");
    return 0;
}
#endif
