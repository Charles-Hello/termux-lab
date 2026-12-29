package io.github.local.termux.tests;

import android.app.Activity;
import android.app.Instrumentation;
import android.accessibilityservice.AccessibilityServiceInfo;
import android.content.Intent;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.accessibility.AccessibilityNodeInfo;
import java.io.File;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

/** Real-device checks run inside only the independent Lab package. */
public class LabUi extends Instrumentation {
    Activity activity;
    StringBuilder checks = new StringBuilder();
    @Override public void onCreate(Bundle args) { super.onCreate(args); start(); }
    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            AccessibilityServiceInfo automationInfo = getUiAutomation().getServiceInfo();
            automationInfo.flags |= AccessibilityServiceInfo.FLAG_RETRIEVE_INTERACTIVE_WINDOWS;
            getUiAutomation().setServiceInfo(automationInfo);
            Intent launch = getTargetContext().getPackageManager().getLaunchIntentForPackage("io.github.local.termux");
            launch.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            activity = startActivitySync(launch);
            long deadline = SystemClock.uptimeMillis() + 20000;
            while (call(activity, "getCurrentSession") == null && SystemClock.uptimeMillis() < deadline) SystemClock.sleep(100);
            Object first = call(activity, "getCurrentSession");
            check(first != null, "terminal session created");
            File home = new File(getTargetContext().getFilesDir(), "home");
            check(home.getCanonicalPath().contains("/io.github.local.termux/"), "independent HOME");
            File marker = new File(home, ".lab-ui-smoke");
            marker.delete();
            onMain(() -> call(first, "write", new Class[]{String.class},
                "printf 'LAB_OK\\n' > \"$HOME/.lab-ui-smoke\"; id >> \"$HOME/.lab-ui-smoke\"; printf '%s\\n' \"$HOME\" >> \"$HOME/.lab-ui-smoke\"\n"));
            deadline = SystemClock.uptimeMillis() + 10000;
            while ((!marker.exists() || marker.length() < 20) && SystemClock.uptimeMillis() < deadline) SystemClock.sleep(100);
            String output = new String(Files.readAllBytes(marker.toPath()), StandardCharsets.UTF_8);
            check(output.startsWith("LAB_OK\n") && output.contains("io.github.local.termux"), "commands execute in Lab PTY");
            check(!output.contains("uid=0("), "shell runs as app user, not root");
            marker.delete();

            check(view("lab_action_row").isShown(), "third action row visible");
            Object extra = call(call(activity, "getTermuxTerminalExtraKeys"), "getExtraKeysInfo");
            check(((Object[])call(extra, "getMatrix")).length == 2, "original two shortcut rows retained");
            check(view("terminal_toolbar_view_pager").isShown(), "shortcut rows are visible, not merely configured");

            Object service = call(activity, "getTermuxService");
            int before = (Integer)call(service, "getTermuxSessionsSize");
            click("lab_new_session");
            SystemClock.sleep(500);
            Object second = call(activity, "getCurrentSession");
            check((Integer)call(service, "getTermuxSessionsSize") == before + 1 && second != first, "third-row new session works");
            click("lab_session_ball");
            SystemClock.sleep(350);
            AccessibilityNodeInfo target = null;
            deadline = SystemClock.uptimeMillis() + 5000;
            while (target == null && SystemClock.uptimeMillis() < deadline) {
                for (android.view.accessibility.AccessibilityWindowInfo window : getUiAutomation().getWindows()) {
                    AccessibilityNodeInfo root = window.getRoot();
                    if (root != null && "io.github.local.termux".contentEquals(root.getPackageName())) {
                        target = findText(root, "会话 1");
                        if (target != null) break;
                    }
                }
                if (target == null) SystemClock.sleep(100);
            }
            check(clickNode(target), "floating picker exposes first session");
            SystemClock.sleep(300);
            check(call(activity, "getCurrentSession") == first, "floating picker switches session");

            View ball = view("lab_session_ball");
            int[] loc = new int[2];
            onMain(() -> ball.getLocationOnScreen(loc));
            float x = loc[0] + ball.getWidth()/2f, y = loc[1] + ball.getHeight()/2f;
            long down = SystemClock.uptimeMillis();
            pointer(down, down, MotionEvent.ACTION_DOWN, x, y);
            pointer(down, down+100, MotionEvent.ACTION_MOVE, x-120, y-100);
            pointer(down, down+200, MotionEvent.ACTION_UP, x-120, y-100);
            SystemClock.sleep(200);
            check(getTargetContext().getSharedPreferences("lab-ui", 0).contains("ball-y"), "drag position persisted");

            click("lab_open_keyboard");
            SystemClock.sleep(800);
            check((Boolean)call(call(activity, "getPreferences"), "isSoftKeyboardEnabled"), "keyboard button enables input");
            View container = view("lab_terminal_container");
            check(ball.getY() >= 0 && ball.getY()+ball.getHeight() <= container.getHeight(), "ball stays inside terminal after keyboard resize");
            Object drawer = call(activity, "getDrawer");
            onMain(() -> call(drawer, "openDrawer", new Class[]{int.class}, Gravity.LEFT));
            SystemClock.sleep(500);
            check((Boolean)call(drawer, "isDrawerOpen", new Class[]{int.class}, Gravity.LEFT), "original drawer remains accessible");
            check(view("new_session_button").isShown() && view("toggle_keyboard_button").isShown(), "original drawer buttons retained");
            onMain(() -> call(drawer, "closeDrawers"));
            onMain(() -> call(activity, "toggleTerminalToolbar"));
            try {
                SystemClock.sleep(200);
                check(view("lab_action_row").isShown() && view("lab_action_row").getBottom() <= view("lab_controls_panel").getHeight(), "action row survives shortcut toolbar hiding");
            } finally {
                onMain(() -> call(activity, "toggleTerminalToolbar"));
            }
            result.putString("checks", checks.toString());
            result.putString("result", "PASS");
            finish(Activity.RESULT_OK, result);
        } catch (Throwable e) {
            result.putString("checks", checks.toString());
            result.putString("error", android.util.Log.getStackTraceString(e));
            finish(Activity.RESULT_CANCELED, result);
        }
    }
    void pointer(long down, long time, int action, float x, float y) {
        MotionEvent e=MotionEvent.obtain(down,time,action,x,y,0);
        sendPointerSync(e); e.recycle();
    }
    void check(boolean ok, String name) { if(!ok) throw new AssertionError(name); checks.append("PASS: ").append(name).append('\n'); }
    void onMain(Runnable task) { runOnMainSync(task); waitForIdleSync(); }
    void click(String name) { onMain(() -> view(name).performClick()); }
    View view(String name) { return activity.findViewById(activity.getResources().getIdentifier(name,"id","io.github.local.termux")); }
    static Object call(Object target, String name) { return call(target,name,new Class[0]); }
    static Object call(Object target, String name, Class[] types, Object... args) {
        try { return target.getClass().getMethod(name,types).invoke(target,args); }
        catch(Exception e) { throw new RuntimeException(name,e); }
    }
    static AccessibilityNodeInfo findText(AccessibilityNodeInfo node, String prefix) {
        if(node==null) return null;
        if(node.getText()!=null && node.getText().toString().startsWith(prefix)) return node;
        for(int i=0;i<node.getChildCount();i++) { AccessibilityNodeInfo found=findText(node.getChild(i),prefix); if(found!=null) return found; }
        return null;
    }
    static boolean clickNode(AccessibilityNodeInfo node) {
        for (int i=0; node!=null && i<4; i++,node=node.getParent())
            if(node.performAction(AccessibilityNodeInfo.ACTION_CLICK)) return true;
        return false;
    }
}
