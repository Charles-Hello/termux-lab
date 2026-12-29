package io.github.local.termux.tests;

import android.app.Activity;
import android.app.Instrumentation;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

/** Execute runtime checks through the actual app PTY, using its SELinux domain. */
public class CodexSmoke extends Instrumentation {
    boolean network;
    @Override public void onCreate(Bundle args) { super.onCreate(args); network = "true".equals(args.getString("network")); start(); }
    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            Intent launch = getTargetContext().getPackageManager().getLaunchIntentForPackage("io.github.local.termux");
            launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            Activity activity = startActivitySync(launch);
            long deadline = SystemClock.uptimeMillis()+15000;
            while (LabUi.call(activity, "getCurrentSession") == null && SystemClock.uptimeMillis()<deadline) SystemClock.sleep(100);
            Object session = LabUi.call(activity, "getCurrentSession");
            File marker = new File(getTargetContext().getFilesDir(), "home/.codex-lab-pty-check");
            marker.delete();
            String command = ". \"$PREFIX/etc/codex-lab-env\"; (id; codex-full --version && codex login status && bash -lc 'echo BASH_OK' && node --version && npm --version && python3 -c 'import ssl,sqlite3; print(\"PYTHON_OK\")' && git --version && rg --version && agentdock --version && echo LAB_RUNTIME_PASS) > \"$HOME/.codex-lab-pty-check\" 2>&1\n";
            runOnMainSync(() -> LabUi.call(session, "write", new Class[]{String.class}, command));
            String output = "";
            deadline = SystemClock.uptimeMillis()+20000;
            while (SystemClock.uptimeMillis()<deadline) {
                if(marker.exists()) output = new String(Files.readAllBytes(marker.toPath()), StandardCharsets.UTF_8);
                if(output.contains("LAB_RUNTIME_PASS")) break;
                SystemClock.sleep(100);
            }
            if(!output.contains("LAB_RUNTIME_PASS") || !output.contains("uid=10671") || output.contains("Permission denied")) throw new AssertionError(output);
            result.putString("checks", output);
            if(network) {
                File answer = new File(getTargetContext().getFilesDir(), "home/.codex-lab-answer");
                File done = new File(getTargetContext().getFilesDir(), "home/.codex-lab-network-done");
                answer.delete(); done.delete();
                String request = "codex-full exec --skip-git-repo-check --ephemeral -o \"$HOME/.codex-lab-answer\" 'Reply with exactly LAB_CODEX_OK. Do not use tools or inspect files.' > \"$HOME/.codex-lab-network-test.log\" 2>&1; echo $? > \"$HOME/.codex-lab-network-done\"\n";
                runOnMainSync(() -> LabUi.call(session, "write", new Class[]{String.class}, request));
                deadline = SystemClock.uptimeMillis()+120000;
                while(!done.exists() && SystemClock.uptimeMillis()<deadline) SystemClock.sleep(200);
                if(!done.exists()) throw new AssertionError("Network smoke timed out; inspect private log");
                String code = new String(Files.readAllBytes(done.toPath()), StandardCharsets.UTF_8).trim();
                String text = answer.exists() ? new String(Files.readAllBytes(answer.toPath()), StandardCharsets.UTF_8).trim() : "";
                if(!"0".equals(code) || !"LAB_CODEX_OK".equals(text)) throw new AssertionError("Network smoke failed, exit="+code+"; inspect private log");
                result.putString("network", "PASS: model returned LAB_CODEX_OK in the real app PTY");
            }
            result.putString("result", "PASS");
            marker.delete();
            finish(Activity.RESULT_OK, result);
        } catch(Throwable e) {
            result.putString("error", android.util.Log.getStackTraceString(e));
            finish(Activity.RESULT_CANCELED, result);
        }
    }
}
