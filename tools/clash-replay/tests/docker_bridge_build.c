// Read only the public build identifier exported by the project bridge.
#include <stdio.h>
#include <sys/utsname.h>

extern int replay_client_build(void);

int main(void) {
    struct utsname host;
    if (uname(&host) != 0) return 1;
    printf("{\"kernel\":\"%s\",\"machine\":\"%s\",\"bridgeBuild\":%d}\n",
           host.sysname, host.machine, replay_client_build());
    return 0;
}
