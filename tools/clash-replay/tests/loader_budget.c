/* Observe the public loader boundary, never the library's memory or functions.
 * The caller can be the main thread or an NDK worker. Report only clocks and
 * resource counters for this disposable process. A device-side timeout is the
 * outer deadline, including when a library prevents further telemetry. */
#include <android/looper.h>
#include <dlfcn.h>
#include <errno.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include <sys/resource.h>
#include <time.h>
#include <unistd.h>

static clockid_t caller_clock;
static long long origin;
static atomic_int finished, started, polls;
static pthread_mutex_t output = PTHREAD_MUTEX_INITIALIZER;

static long long micros(clockid_t clock) {
    struct timespec t;
    if (clock_gettime(clock, &t)) _exit(70);
    return t.tv_sec * 1000000LL + t.tv_nsec / 1000;
}

static void report(const char *stage) {
    pthread_mutex_lock(&output);
    if (!atomic_load(&finished)) {
        struct rusage usage;
        if (getrusage(RUSAGE_SELF, &usage)) _exit(71);
        long long wall = micros(CLOCK_MONOTONIC) - origin;
        long long caller_cpu = micros(caller_clock);
        long long process_cpu = micros(CLOCK_PROCESS_CPUTIME_ID);
        printf("budget:%s:%lld:%lld:%lld:%ld:%ld:%ld:%d\n", stage, wall, caller_cpu, process_cpu,
               usage.ru_maxrss, usage.ru_minflt, usage.ru_majflt, atomic_load(&polls));
        if (!strcmp(stage, "loaded") || !strcmp(stage, "error")) atomic_store(&finished, 1);
    }
    pthread_mutex_unlock(&output);
}

static void *load(void *path) {
    if (pthread_getcpuclockid(pthread_self(), &caller_clock)) _exit(65);
    origin = micros(CLOCK_MONOTONIC);
    report("enter");
    atomic_store(&started, 1);
    void *handle = dlopen(path, RTLD_NOW | RTLD_LOCAL);
    report(handle ? "loaded" : "error");
    /* No calls into the candidate. Do not include teardown in load time. */
    _exit(handle ? 0 : 1);
}

static void *watch(void *loop) {
    int samples = 0;
    long long next = 100000;
    while (!atomic_load(&finished)) {
        if (loop) {
            if (ALooper_pollOnce(25, NULL, NULL, NULL) == ALOOPER_POLL_ERROR) _exit(72);
            atomic_fetch_add(&polls, 1);
        } else {
            struct timespec delay = samples < 5 ? (struct timespec){0, 100000000} : (struct timespec){1, 0};
            while (nanosleep(&delay, &delay) && errno == EINTR) {}
        }
        if (!atomic_load(&started)) continue;
        long long elapsed = micros(CLOCK_MONOTONIC) - origin;
        if (elapsed < next) continue;
        report("sample");
        next = elapsed + (++samples < 5 ? 100000 : 1000000);
    }
    return NULL;
}

int main(int argc, char **argv) {
    if (argc != 3 || setvbuf(stdout, NULL, _IONBF, 0)) return 64;
    pthread_t thread;
    if (!strcmp(argv[2], "main")) {
        if (pthread_create(&thread, NULL, watch, NULL)) return 66;
        load(argv[1]);
    } else if (!strcmp(argv[2], "looper")) {
        ALooper *loop = ALooper_prepare(ALOOPER_PREPARE_ALLOW_NON_CALLBACKS);
        if (!loop || ALooper_pollOnce(0, NULL, NULL, NULL) == ALOOPER_POLL_ERROR) return 72;
        atomic_fetch_add(&polls, 1);
        if (pthread_create(&thread, NULL, load, argv[1])) return 66;
        watch(loop);
        pthread_join(thread, NULL);
    }
    return 64;
}
