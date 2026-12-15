// Check only the two project API names. Never invoke candidate game code directly.
#include <dlfcn.h>
#include <jni.h>
#include <stdio.h>
#include "clash_sim.h"

// Splitting load and lookup makes a timeout distinguishable from an API mismatch.
// Each test gets its own process and runs once. Handles live until process exit.
static void *candidate;
JNIEXPORT jstring JNICALL Java_local_worker_loadcheck_Check_load(
        JNIEnv *env, jclass cls, jstring name) {
    (void)cls;
    const char *file = (*env)->GetStringUTFChars(env, name, NULL);
    if (!file) return NULL;
    candidate = dlopen(file, RTLD_NOW | RTLD_LOCAL);
    jstring error = candidate ? NULL : (*env)->NewStringUTF(env, dlerror());
    (*env)->ReleaseStringUTFChars(env, name, file);
    return error;
}

JNIEXPORT jstring JNICALL Java_local_worker_loadcheck_Check_checkApi(
        JNIEnv *env, jclass cls, jboolean control) {
    (void)cls;
    if (!candidate) return NULL;
    __typeof__(&clash_initialize) init = dlsym(candidate, "clash_initialize");
    __typeof__(&clash_run) run = dlsym(candidate, "clash_run");
    char status[100];
    int code = -1;
    if (control && init && run && dlsym(candidate, "clash_control_only"))
        code = init("coc-ai-control", "cn-hp-input");
    snprintf(status, sizeof status, "initialize=%d,run=%d,controlStatus=%d", !!init, !!run, code);
    return (*env)->NewStringUTF(env, status);
}
