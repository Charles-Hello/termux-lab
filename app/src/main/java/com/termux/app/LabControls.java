package com.termux.app;

import android.annotation.SuppressLint;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;

import com.termux.R;
import com.termux.shared.termux.shell.command.runner.terminal.TermuxSession;
import com.termux.shared.view.KeyboardUtils;
import com.termux.terminal.TerminalSession;

import java.util.ArrayList;
import java.util.List;

/** Extra action row and an in-app, draggable session picker. The upstream drawer is retained. */
final class LabControls {
    static void attach(TermuxActivity activity) {
        activity.findViewById(R.id.lab_open_keyboard).setOnClickListener(v -> {
            activity.getPreferences().setSoftKeyboardEnabled(true);
            KeyboardUtils.clearDisableSoftKeyboardFlags(activity);
            activity.getTerminalView().requestFocus();
            activity.getTerminalView().postDelayed(() -> {
                if (!activity.isFinishing() && !activity.isDestroyed())
                    KeyboardUtils.showSoftKeyboard(activity, activity.getTerminalView());
            }, 150);
        });
        activity.findViewById(R.id.lab_new_session).setOnClickListener(v ->
            activity.getTermuxTerminalSessionClient().addNewSession(false, null));
        activity.findViewById(R.id.lab_new_session).setOnLongClickListener(v ->
            activity.findViewById(R.id.new_session_button).performLongClick());
        View ball = activity.findViewById(R.id.lab_session_ball);
        ball.setOnClickListener(v -> showSessions(activity));
        attachDrag(activity, ball, activity.findViewById(R.id.lab_terminal_container));
    }

    private static void showSessions(TermuxActivity activity) {
        TermuxService service = activity.getTermuxService();
        if (service == null) return;
        // Keep session identities, not mutable indexes, while the picker is open.
        List<TermuxSession> sessions = new ArrayList<>(service.getTermuxSessions());
        String[] labels = new String[sessions.size()];
        int selected = -1;
        for (int i = 0; i < sessions.size(); i++) {
            TerminalSession session = sessions.get(i).getTerminalSession();
            String name = session.mSessionName;
            if (name == null || name.trim().isEmpty()) name = session.getTitle();
            labels[i] = activity.getString(R.string.lab_session_label, i + 1);
            if (name != null && !name.trim().isEmpty()) labels[i] += " · " + name;
            if (!session.isRunning()) labels[i] += " · " + activity.getString(R.string.lab_session_finished);
            if (session == activity.getCurrentSession()) selected = i;
        }
        new AlertDialog.Builder(activity)
            .setTitle(R.string.lab_sessions_title)
            .setSingleChoiceItems(labels, selected, (dialog, index) -> {
                TermuxSession target = sessions.get(index);
                if (service.getTermuxSessions().contains(target)) {
                    activity.getTermuxTerminalSessionClient().setCurrentSession(target.getTerminalSession());
                }
                dialog.dismiss();
                activity.getTerminalView().requestFocus();
            })
            .setPositiveButton(R.string.lab_new_session, (dialog, which) ->
                activity.getTermuxTerminalSessionClient().addNewSession(false, null))
            .setNegativeButton(android.R.string.cancel, null)
            .show();
    }

    @SuppressLint("ClickableViewAccessibility")
    private static void attachDrag(TermuxActivity activity, View ball, View container) {
        SharedPreferences prefs = activity.getSharedPreferences("lab-ui", 0);
        final float[] position = {prefs.getFloat("ball-x", 1f), prefs.getFloat("ball-y", 0.65f)};
        float inset = 8 * activity.getResources().getDisplayMetrics().density;
        int slop = ViewConfiguration.get(activity).getScaledTouchSlop();
        Runnable place = () -> {
            float width = Math.max(0, container.getWidth() - ball.getWidth() - 2 * inset);
            float height = Math.max(0, container.getHeight() - ball.getHeight() - 2 * inset);
            ball.setX(inset + width * position[0]);
            ball.setY(inset + height * position[1]);
        };
        container.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> place.run());
        ball.post(place);
        ball.setOnTouchListener(new View.OnTouchListener() {
            float downX, downY, startX, startY;
            boolean dragging;

            @Override public boolean onTouch(View view, MotionEvent event) {
                switch (event.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        downX = event.getRawX(); downY = event.getRawY();
                        startX = ball.getX(); startY = ball.getY();
                        dragging = false;
                        ball.setPressed(true);
                        container.getParent().requestDisallowInterceptTouchEvent(true);
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        float dx = event.getRawX() - downX, dy = event.getRawY() - downY;
                        if (Math.hypot(dx, dy) > slop) dragging = true;
                        if (dragging) {
                            float width = Math.max(1, container.getWidth() - ball.getWidth() - 2 * inset);
                            float height = Math.max(1, container.getHeight() - ball.getHeight() - 2 * inset);
                            position[0] = clamp((startX + dx - inset) / width);
                            position[1] = clamp((startY + dy - inset) / height);
                            place.run();
                        }
                        return true;
                    case MotionEvent.ACTION_UP:
                    case MotionEvent.ACTION_CANCEL:
                        ball.setPressed(false);
                        container.getParent().requestDisallowInterceptTouchEvent(false);
                        if (dragging) {
                            position[0] = position[0] < 0.5f ? 0f : 1f;
                            place.run();
                            prefs.edit().putFloat("ball-x", position[0]).putFloat("ball-y", position[1]).apply();
                        } else if (event.getActionMasked() == MotionEvent.ACTION_UP) {
                            ball.performClick();
                        }
                        return true;
                    default: return false;
                }
            }
        });
    }

    private static float clamp(float value) { return Math.max(0f, Math.min(1f, value)); }
}
