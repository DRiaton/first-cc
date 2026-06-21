#!/usr/bin/env python3
"""
番茄钟 (Pomodoro Timer) — 桌面番茄钟软件
一个简洁、美观的生产力计时器，帮助专注工作和规律休息。
"""

import tkinter as tk
from tkinter import ttk, messagebox
import time
import threading
import json
import os
import sys
import winsound
from pathlib import Path

# ── 配置路径 ─────────────────────────────────────────────
CONFIG_PATH = Path.home() / ".pomodoro_config.json"

# ── 默认设置 ─────────────────────────────────────────────
DEFAULTS = {
    "work_minutes": 25,
    "short_break_minutes": 5,
    "long_break_minutes": 15,
    "long_break_interval": 4,  # 每 N 个番茄后长休
    "always_on_top": True,
    "sound_enabled": True,
    "notification_enabled": True,
}

COLORS = {
    "work":       "#E74C3C",  # 番茄红
    "short_break": "#2ECC71",  # 翠绿
    "long_break":  "#3498DB",  # 宝石蓝
    "paused":      "#95A5A6",  # 灰色
    "bg":          "#FDF6F0",  # 米白背景
    "fg":          "#2C3E50",  # 深蓝灰文字
    "btn_bg":      "#FFFFFF",
    "btn_active":  "#ECF0F1",
    "progress":    "#E67E22",  # 金色进度
}

FONTS = {
    "timer":   ("Segoe UI", 72, "bold"),
    "status":  ("Segoe UI", 14, "bold"),
    "label":   ("Segoe UI", 11),
    "counter": ("Segoe UI", 18, "bold"),
    "button":  ("Segoe UI", 10),
}


# ═══════════════════════════════════════════════════════════
#  核心计时逻辑
# ═══════════════════════════════════════════════════════════

class PomodoroEngine:
    """番茄钟核心引擎：管理状态、倒计时、会话统计。"""

    def __init__(self):
        self.settings = self.load_settings()
        self.reset()

    # ── 状态属性 ──────────────────────────────────────
    def reset(self):
        """重置到初始状态（工作模式）。"""
        self.mode = "work"                # work | short_break | long_break
        self.remaining = self.settings["work_minutes"] * 60
        self.running = False
        self.paused = False
        self.session_count = 0            # 完成的番茄数（总计）
        self._last_tick = 0

    @property
    def total_seconds(self):
        """当前模式的总秒数。"""
        return self.settings[f"{self.mode}_minutes"] * 60

    @property
    def progress_fraction(self):
        """已过时间占比 (0~1)，用于进度条。"""
        elapsed = self.total_seconds - self.remaining
        return max(0, min(1, elapsed / self.total_seconds))

    @property
    def minutes(self):
        return self.remaining // 60

    @property
    def seconds(self):
        return self.remaining % 60

    @property
    def time_str(self):
        return f"{self.minutes:02d}:{self.seconds:02d}"

    # ── 设置持久化 ────────────────────────────────────
    @staticmethod
    def load_settings():
        if CONFIG_PATH.exists():
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    saved = json.load(f)
                return {**DEFAULTS, **saved}
            except (json.JSONDecodeError, IOError):
                pass
        return dict(DEFAULTS)

    def save_settings(self):
        try:
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(self.settings, f, indent=2, ensure_ascii=False)
        except IOError:
            pass

    # ── 计时推进 ──────────────────────────────────────
    def tick(self):
        """每秒调用一次。返回 (mode_changed, finished) 标志。"""
        if not self.running or self.paused:
            return False, False

        self.remaining -= 1

        if self.remaining <= 0:
            self.running = False
            return True, True  # 当前阶段结束

        return False, False

    # ── 阶段切换 ──────────────────────────────────────
    def advance_mode(self):
        """当前阶段结束，推进到下一阶段。"""
        if self.mode == "work":
            self.session_count += 1
            if self.session_count % self.settings["long_break_interval"] == 0:
                self.mode = "long_break"
            else:
                self.mode = "short_break"
        else:
            self.mode = "work"

        self.remaining = self.settings[f"{self.mode}_minutes"] * 60

    # ── 控制方法 ──────────────────────────────────────
    def start(self):
        self.running = True
        self.paused = False

    def pause(self):
        self.paused = True

    def resume(self):
        self.paused = False

    def skip(self):
        """跳过当前阶段。"""
        self.advance_mode()
        self.running = False
        self.paused = False


# ═══════════════════════════════════════════════════════════
#  GUI 主界面
# ═══════════════════════════════════════════════════════════

class PomodoroApp:
    """番茄钟桌面应用。"""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.engine = PomodoroEngine()

        self._setup_window()
        self._build_ui()
        self._apply_always_on_top()
        self._start_loop()

    # ── 窗口设置 ──────────────────────────────────────
    def _setup_window(self):
        self.root.title("🍅 番茄钟")
        self.root.geometry("420x580")
        self.root.minsize(360, 500)
        self.root.configure(bg=COLORS["bg"])

        # 图标（Windows 上用内置图标）
        try:
            self.root.iconbitmap(default="")
        except Exception:
            pass

        # 关闭时保存设置
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

    # ── 构建界面 ──────────────────────────────────────
    def _build_ui(self):
        # 主容器
        self.main_frame = tk.Frame(self.root, bg=COLORS["bg"])
        self.main_frame.pack(fill="both", expand=True, padx=24, pady=16)

        # ── 顶部工具栏 ─────────────────────────────
        toolbar = tk.Frame(self.main_frame, bg=COLORS["bg"])
        toolbar.pack(fill="x", pady=(0, 8))

        self.pin_btn = tk.Button(
            toolbar,
            text="📌 置顶" if self.engine.settings["always_on_top"] else "📌",
            font=FONTS["label"],
            bg=COLORS["btn_bg"],
            relief="flat",
            cursor="hand2",
            command=self._toggle_always_on_top,
        )
        self.pin_btn.pack(side="left")

        self.settings_btn = tk.Button(
            toolbar,
            text="⚙️ 设置",
            font=FONTS["label"],
            bg=COLORS["btn_bg"],
            relief="flat",
            cursor="hand2",
            command=self._open_settings,
        )
        self.settings_btn.pack(side="right")

        # ── 番茄计数 ───────────────────────────────
        self.counter_label = tk.Label(
            self.main_frame,
            text=self._counter_text(),
            font=FONTS["counter"],
            bg=COLORS["bg"],
            fg=COLORS["fg"],
        )
        self.counter_label.pack(pady=(0, 12))

        # ── 进度条 ────────────────────────────────
        self.progress = tk.Canvas(
            self.main_frame,
            height=8,
            bg=COLORS["btn_active"],
            highlightthickness=0,
        )
        self.progress.pack(fill="x", pady=(0, 20))

        # ── 计时器圆圈 ─────────────────────────────
        self.canvas = tk.Canvas(
            self.main_frame,
            width=280,
            height=280,
            bg=COLORS["bg"],
            highlightthickness=0,
        )
        self.canvas.pack(pady=(0, 8))

        # ── 时间文字 ───────────────────────────────
        self.time_label = tk.Label(
            self.main_frame,
            text=self.engine.time_str,
            font=FONTS["timer"],
            bg=COLORS["bg"],
            fg=COLORS["work"],
        )
        self.time_label.pack(pady=(0, 4))

        # ── 状态标签 ───────────────────────────────
        status_texts = {
            "work":       "🍅 专注工作",
            "short_break": "☕ 短休息",
            "long_break":  "🌴 长休息",
        }
        self.status_label = tk.Label(
            self.main_frame,
            text=status_texts[self.engine.mode],
            font=FONTS["status"],
            bg=COLORS["bg"],
            fg=COLORS["work"],
        )
        self.status_label.pack(pady=(0, 16))

        # ── 控制按钮 ───────────────────────────────
        btn_frame = tk.Frame(self.main_frame, bg=COLORS["bg"])
        btn_frame.pack()

        self.reset_btn = tk.Button(
            btn_frame,
            text="↺ 重置",
            font=FONTS["button"],
            bg=COLORS["btn_bg"],
            fg=COLORS["fg"],
            relief="flat",
            padx=16,
            pady=8,
            cursor="hand2",
            command=self._reset,
        )
        self.reset_btn.pack(side="left", padx=4)

        self.main_btn = tk.Button(
            btn_frame,
            text="▶ 开始",
            font=FONTS["button"],
            bg=self._accent_color(),
            fg="#FFFFFF",
            relief="flat",
            padx=24,
            pady=10,
            cursor="hand2",
            command=self._toggle_start_pause,
        )
        self.main_btn.pack(side="left", padx=4)

        self.skip_btn = tk.Button(
            btn_frame,
            text="⏭ 跳过",
            font=FONTS["button"],
            bg=COLORS["btn_bg"],
            fg=COLORS["fg"],
            relief="flat",
            padx=16,
            pady=8,
            cursor="hand2",
            command=self._skip,
        )
        self.skip_btn.pack(side="left", padx=4)

        # ── 重绘圆形 ───────────────────────────────
        self._draw_circle(self.engine.progress_fraction)

        # ── 初始更新按钮文字 ────────────────────────
        self._update_button_texts()

    # ── 绘制 ──────────────────────────────────────────
    def _accent_color(self):
        if self.engine.mode == "work":
            return COLORS["work"]
        elif self.engine.mode == "short_break":
            return COLORS["short_break"]
        return COLORS["long_break"]

    def _draw_circle(self, fraction):
        """绘制倒计时圆环。"""
        self.canvas.delete("all")
        cx, cy, r = 140, 140, 110
        line_width = 18

        # 背景圆环
        self.canvas.create_oval(
            cx - r, cy - r, cx + r, cy + r,
            outline=COLORS["btn_active"],
            width=line_width,
        )

        # 进度圆弧（逆时针减少）
        if fraction > 0:
            extent = -fraction * 360  # 负值表示逆时针
            self.canvas.create_arc(
                cx - r, cy - r, cx + r, cy + r,
                start=90, extent=extent,
                outline=self._accent_color(),
                width=line_width,
                style="arc",
            )

        # 中央文字
        self.canvas.create_text(
            cx, cy,
            text=self.engine.time_str,
            font=FONTS["timer"],
            fill=self._accent_color(),
            tags="center_time",
        )

    def _update_progress_bar(self, fraction):
        """更新顶部进度条。"""
        self.progress.delete("all")
        w = self.progress.winfo_width()
        if w < 2:
            w = 370
        fill_w = int(w * fraction)
        self.progress.create_rectangle(
            0, 0, fill_w, 8,
            fill=self._accent_color(),
            outline="",
        )

    def _counter_text(self):
        current = self.engine.session_count
        return f"🍅 × {current}"

    def _update_button_texts(self):
        if self.engine.running and not self.engine.paused:
            self.main_btn.config(text="⏸ 暂停", bg=COLORS["paused"])
            self.skip_btn.config(state="normal")
        elif self.engine.paused:
            self.main_btn.config(text="▶ 继续", bg=self._accent_color())
            self.skip_btn.config(state="normal")
        else:
            self.main_btn.config(text="▶ 开始", bg=self._accent_color())
            self.skip_btn.config(state="disabled")

    # ── 动作 ──────────────────────────────────────────
    def _toggle_start_pause(self):
        if self.engine.running and not self.engine.paused:
            self.engine.pause()
        elif self.engine.paused:
            self.engine.resume()
        else:
            self.engine.start()

        self._update_button_texts()
        self._refresh_display()

    def _reset(self):
        if self.engine.session_count > 0 or self.engine.running:
            ok = messagebox.askyesno(
                "重置番茄钟",
                "确定要重置当前会话吗？\n（番茄计数将被清零）",
                parent=self.root,
            )
            if not ok:
                return
        self.engine.reset()
        self._refresh_display()
        self._update_button_texts()

    def _skip(self):
        if self.engine.running or self.engine.paused:
            ok = messagebox.askyesno(
                "跳过当前阶段",
                "确定要跳过当前计时吗？",
                parent=self.root,
            )
            if not ok:
                return
        self.engine.skip()
        self._on_mode_change()
        self._update_button_texts()

    def _toggle_always_on_top(self):
        self.engine.settings["always_on_top"] = not self.engine.settings["always_on_top"]
        self.engine.save_settings()
        self._apply_always_on_top()

    def _apply_always_on_top(self):
        on_top = self.engine.settings["always_on_top"]
        self.root.attributes("-topmost", on_top)
        self.pin_btn.config(
            text="📌 置顶" if on_top else "📌",
        )

    def _open_settings(self):
        SettingsDialog(self.root, self.engine)

    def _on_close(self):
        self.engine.save_settings()
        self.root.destroy()

    # ── 定时器循环 ────────────────────────────────────
    def _start_loop(self):
        self._last_update = time.time()
        self._do_tick()

    def _do_tick(self):
        now = time.time()
        elapsed = now - self._last_update
        self._last_update = now

        # 推进计时
        if self.engine.running and not self.engine.paused:
            mode_changed, finished = self.engine.tick()

            if finished:
                self._on_session_end()
            elif mode_changed:
                self._on_mode_change()

        self._refresh_display()

        # 安排下一次 tick
        self._tick_job = self.root.after(200, self._do_tick)

    def _refresh_display(self):
        """刷新界面（不改变模式，仅更新进度和时间）。"""
        fraction = self.engine.progress_fraction
        self._draw_circle(fraction)
        self._update_progress_bar(fraction)
        self.counter_label.config(text=self._counter_text())

        status_texts = {
            "work":       "🍅 专注工作",
            "short_break": "☕ 短休息",
            "long_break":  "🌴 长休息",
        }
        self.status_label.config(
            text=status_texts[self.engine.mode],
            fg=self._accent_color(),
        )
        self.time_label.config(fg=self._accent_color())

    def _on_mode_change(self):
        """切换模式时调用。"""
        self._refresh_display()
        self._update_button_texts()

    def _on_session_end(self):
        """一个阶段结束时调用。"""
        mode_name = {
            "work":       "工作",
            "short_break": "短休息",
            "long_break":  "长休息",
        }
        ended_mode = mode_name.get(self.engine.mode, "计时")
        self.engine.advance_mode()

        next_mode = mode_name.get(self.engine.mode, "下一个")

        # 声音提醒
        if self.engine.settings["sound_enabled"]:
            self._play_sound()

        # 系统通知
        if self.engine.settings["notification_enabled"]:
            self._send_notification(
                f"{ended_mode}结束！",
                f"进入「{next_mode}」阶段",
            )

        # 弹窗提示
        messagebox.showinfo(
            f"🍅 {ended_mode}结束",
            f"{ended_mode}时间到！\n\n开始「{next_mode}」阶段。",
            parent=self.root,
        )

        self._on_mode_change()

    def _play_sound(self):
        """播放系统提示音。"""
        try:
            winsound.MessageBeep(winsound.MB_ICONEXCLAMATION)
            # 额外播放一段简单旋律
            for _ in range(3):
                winsound.Beep(880, 150)
                time.sleep(0.1)
        except Exception:
            pass

    def _send_notification(self, title, message):
        """发送桌面通知。"""
        try:
            from win10toast import ToastNotifier
            toaster = ToastNotifier()
            toaster.show_toast(title, message, duration=5, threaded=True)
        except ImportError:
            # win10toast 不可用，静默处理
            pass


# ═══════════════════════════════════════════════════════════
#  设置对话框
# ═══════════════════════════════════════════════════════════

class SettingsDialog:
    """设置弹窗。"""

    def __init__(self, parent: tk.Tk, engine: PomodoroEngine):
        self.engine = engine
        self.settings = dict(engine.settings)  # 副本
        self.result = False

        self.dialog = tk.Toplevel(parent)
        self.dialog.title("⚙️ 番茄钟设置")
        self.dialog.geometry("380x420")
        self.dialog.configure(bg=COLORS["bg"])
        self.dialog.resizable(False, False)
        self.dialog.transient(parent)
        self.dialog.grab_set()

        self._build()
        self._center_on(parent)

    def _build(self):
        frame = tk.Frame(self.dialog, bg=COLORS["bg"])
        frame.pack(fill="both", expand=True, padx=28, pady=20)

        # 标题
        tk.Label(
            frame, text="计时设置",
            font=("Segoe UI", 16, "bold"), bg=COLORS["bg"], fg=COLORS["fg"],
        ).pack(anchor="w", pady=(0, 16))

        # 工作时长
        self.work_var = tk.IntVar(value=self.settings["work_minutes"])
        self._add_slider(frame, "🍅 工作时长（分钟）", self.work_var, 5, 60)

        # 短休息
        self.short_var = tk.IntVar(value=self.settings["short_break_minutes"])
        self._add_slider(frame, "☕ 短休息（分钟）", self.short_var, 1, 30)

        # 长休息
        self.long_var = tk.IntVar(value=self.settings["long_break_minutes"])
        self._add_slider(frame, "🌴 长休息（分钟）", self.long_var, 5, 60)

        # 长休息间隔
        self.interval_var = tk.IntVar(value=self.settings["long_break_interval"])
        self._add_slider(frame, "🔁 长休息间隔（番茄数）", self.interval_var, 2, 8)

        # 分隔线
        ttk.Separator(frame, orient="horizontal").pack(fill="x", pady=14)

        # 开关选项
        self.always_top_var = tk.BooleanVar(value=self.settings["always_on_top"])
        self._add_check(frame, "📌 窗口置顶", self.always_top_var)

        self.sound_var = tk.BooleanVar(value=self.settings["sound_enabled"])
        self._add_check(frame, "🔊 结束提示音", self.sound_var)

        # 按钮行
        btn_frame = tk.Frame(frame, bg=COLORS["bg"])
        btn_frame.pack(fill="x", pady=(20, 0))

        tk.Button(
            btn_frame, text="取消",
            font=FONTS["button"], bg=COLORS["btn_bg"], relief="flat",
            padx=20, pady=8, cursor="hand2",
            command=self.dialog.destroy,
        ).pack(side="right", padx=(8, 0))

        tk.Button(
            btn_frame, text="✓ 保存",
            font=FONTS["button"], bg=COLORS["work"], fg="#FFFFFF",
            relief="flat", padx=20, pady=8, cursor="hand2",
            command=self._save,
        ).pack(side="right")

    def _add_slider(self, parent, label_text, var, min_val, max_val):
        """添加标签 + 数值 + 滑块的组合行。"""
        row = tk.Frame(parent, bg=COLORS["bg"])
        row.pack(fill="x", pady=3)

        tk.Label(
            row, text=label_text,
            font=FONTS["label"], bg=COLORS["bg"], fg=COLORS["fg"],
        ).pack(side="left")

        val_label = tk.Label(
            row, text=f"{var.get()}",
            font=FONTS["label"], bg=COLORS["bg"], fg=COLORS["fg"],
            width=3,
        )
        val_label.pack(side="right")

        def on_change(v):
            val_label.config(text=f"{int(float(v))}")
            var.set(int(float(v)))

        scale = ttk.Scale(
            row, from_=min_val, to=max_val, orient="horizontal",
            variable=var, command=on_change, length=160,
        )
        scale.pack(side="right", padx=(0, 8))

    def _add_check(self, parent, text, var):
        cb = tk.Checkbutton(
            parent, text=text,
            variable=var,
            font=FONTS["label"],
            bg=COLORS["bg"],
            fg=COLORS["fg"],
            activebackground=COLORS["bg"],
            selectcolor=COLORS["bg"],
            cursor="hand2",
        )
        cb.pack(anchor="w", pady=2)

    def _save(self):
        self.engine.settings["work_minutes"] = self.work_var.get()
        self.engine.settings["short_break_minutes"] = self.short_var.get()
        self.engine.settings["long_break_minutes"] = self.long_var.get()
        self.engine.settings["long_break_interval"] = self.interval_var.get()
        self.engine.settings["always_on_top"] = self.always_top_var.get()
        self.engine.settings["sound_enabled"] = self.sound_var.get()
        self.engine.save_settings()

        # 如果当前不在运行且在工作模式，重置时间
        if self.engine.mode == "work" and not self.engine.running:
            self.engine.remaining = self.engine.settings["work_minutes"] * 60
        elif self.engine.mode == "short_break" and not self.engine.running:
            self.engine.remaining = self.engine.settings["short_break_minutes"] * 60
        elif self.engine.mode == "long_break" and not self.engine.running:
            self.engine.remaining = self.engine.settings["long_break_minutes"] * 60

        # 更新父窗口的置顶状态
        parent = self.dialog.master
        if hasattr(parent, "attributes"):
            parent.attributes("-topmost", self.engine.settings["always_on_top"])

        self.dialog.destroy()

    def _center_on(self, parent):
        self.dialog.update_idletasks()
        pw, ph = parent.winfo_width(), parent.winfo_height()
        px, py = parent.winfo_x(), parent.winfo_y()
        dw, dh = self.dialog.winfo_width(), self.dialog.winfo_height()
        x = px + (pw - dw) // 2
        y = py + (ph - dh) // 2
        self.dialog.geometry(f"+{x}+{y}")


# ═══════════════════════════════════════════════════════════
#  入口
# ═══════════════════════════════════════════════════════════

def main():
    root = tk.Tk()
    app = PomodoroApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
