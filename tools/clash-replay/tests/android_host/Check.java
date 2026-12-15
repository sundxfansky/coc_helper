package local.worker.loadcheck;

import android.app.Instrumentation;
import android.os.Bundle;
import android.os.Looper;
import android.os.SystemClock;
import java.io.File;
import java.util.Arrays;

/** Local, single-use test runner. No game application, activity or account. */
public final class Check extends Instrumentation {
    private String library;
    private String mode;
    private long startMs;
    private final Bundle result = new Bundle();

    private static native String load(String name);
    private static native String checkApi(boolean control);

    @Override public void onCreate(Bundle args) {
        library = args.getString("library", "");
        mode = args.getString("mode", "");
        start();
    }

    private void stage(String marker) {
        Bundle status = new Bundle();
        status.putString("step", marker);
        status.putLong("elapsed", SystemClock.elapsedRealtime() - startMs);
        sendStatus(1, status);
    }

    private void nativeLoad(String name) {
        stage("beforeDlopen:" + name);
        String problem = load(name);
        if (problem != null) throw new UnsatisfiedLinkError(problem);
        stage("afterDlopen:" + name);
    }

    private void test() {
        try {
            stage(Looper.myLooper() == Looper.getMainLooper() ? "main" : "worker");
            if (library.equals("dependencies") || mode.endsWith("-preload")) {
                // Use only the host's installed, unmodified library set in a separate process.
                File dir = new File(getTargetContext().getApplicationInfo().nativeLibraryDir);
                String[] names = dir.list();
                if (names == null) throw new IllegalStateException("library directory missing");
                Arrays.sort(names);
                int count = 0;
                for (String name: names) {
                    if (!name.endsWith(".so") || name.equals("libg.so") ||
                        name.equals("libhostcheck.so") || name.equals("libclash_sim.so")) continue;
                    nativeLoad(name);
                    ++count;
                }
                if (library.equals("dependencies")) {
                    result.putString("api", "loadedDependencies=" + count);
                    return;
                }
                stage("dependenciesReady:" + count);
            }
            if (mode.startsWith("java")) {
                stage("beforeJavaLoad");
                System.loadLibrary(library);
                stage("afterJavaLoad");
            }
            nativeLoad(System.mapLibraryName(library));
            stage("beforeNativeCheck");
            String api = checkApi(library.equals("clash_sim"));
            stage("afterNativeCheck");
            result.putString("api", api);
        } catch (LinkageError | RuntimeException error) {
            result.putString("failure", error.toString().replace('\n', ' '));
        }
    }

    @Override public void onStart() {
        startMs = SystemClock.elapsedRealtime();
        if (!library.equals("clash_sim") && !library.equals("g") && !library.equals("dependencies"))
            throw new IllegalArgumentException("unrecognized library");
        if (getTargetContext().getApplicationContext() == null)
            throw new IllegalStateException("no application context");
        stage("context");
        System.loadLibrary("hostcheck");
        if (mode.endsWith("-main")) runOnMainSync(this::test);
        else test();
        stage("finished");
        finish(0, result);
    }
}
