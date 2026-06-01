"""
main_window.py - 主窗口 (sci-fi 主题)
基于 customtkinter 的科幻风 GUI
"""
import sys
import os
import threading

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import customtkinter as ctk
from customtkinter import CTkFrame, CTkLabel, CTkButton, CTkEntry

from v2.gui.message_panel import MessagePanel

from v2.gui.message_panel import MessagePanel
from v2.gui.plugin_panel import PluginPanel
from v2.gui.log_panel import LogPanel
from v2.bridge import bridge

# ── Sci-fi 调色板 ──────────────────────────────────────────────────────────
C = {
    "bg":       "#0b0b10",
    "surface":  "#12121c",
    "elevated": "#181825",
    "border":   "#1e1e30",
    "cyan":     "#00e5ff",
    "green":    "#00e676",
    "purple":   "#bb86fc",
    "red":      "#ff5252",
    "amber":    "#ffd740",
    "text":     "#c8ccd4",
    "dim":      "#626278",
    "white":    "#ffffff",
}
FONT = ("Cascadia Code", 12)
FONT_SM = ("Cascadia Code", 10)
FONT_BOLD = ("Cascadia Code", 12, "bold")


class MainWindow(ctk.CTkFrame):
    def __init__(self, master=None, auto_login=False):
        super().__init__(master, fg_color=C["bg"])

        self._poller = None
        self._running = False

        self._setup_ui()
        self._bind_bridge()
        self._start_status_timer()

        if auto_login:
            self.after(500, self._open_login)

    def _bind_bridge(self):
        bridge.on_message_received(self._on_message_received)
        bridge.on_message_sent(self._on_message_sent)
        bridge.on_plugin_update(self._on_plugin_update)
        bridge.on_polling_status(self._on_polling_status)

    # ── UI 构建 ─────────────────────────────────────────────────────────────

    def _setup_ui(self):
        self._build_toolbar()
        self._build_main_area()
        self._build_bottom_area()

    def _build_toolbar(self):
        bar = CTkFrame(self, height=42, corner_radius=0,
                       fg_color=C["surface"], border_width=1, border_color=C["border"])
        bar.pack(fill="x")
        bar.pack_propagate(False)

        # 左侧：状态指示灯 + 标题
        left = CTkFrame(bar, fg_color="transparent")
        left.pack(side="left", padx=(10, 0))

        self._status_dot = CTkLabel(left, text="●", font=("Consolas", 16),
                                    text_color=C["dim"])
        self._status_dot.pack(side="left")

        self._status_label = CTkLabel(left, text=" 待机", font=FONT_BOLD,
                                      text_color=C["text"])
        self._status_label.pack(side="left", padx=(2, 0))

        ver = CTkLabel(bar, text="v2.0", font=FONT_SM, text_color=C["dim"])
        ver.pack(side="left", padx=(6, 0))

        # 右侧：快捷按钮
        right = CTkFrame(bar, fg_color="transparent")
        right.pack(side="right", padx=6)

        for text, cmd, w in [
            ("≡ 插件", self._toggle_plugin, 68),
            ("◷ 日志", self._toggle_log, 68),
        ]:
            CTkButton(right, text=text, width=w, height=26, command=cmd,
                      corner_radius=3, font=FONT_SM,
                      fg_color="transparent", hover_color=C["elevated"],
                      text_color=C["dim"], border_width=0
                      ).pack(side="left", padx=1)

        # 登录
        CTkButton(right, text="🔐 登录", width=64, height=26,
                  command=self._open_login, corner_radius=3, font=FONT_SM,
                  fg_color="transparent", hover_color=C["elevated"],
                  text_color=C["dim"], border_width=0
                  ).pack(side="left", padx=1)

        # 电源按钮
        self._power_btn = CTkButton(
            right, text="▶ 启动", width=68, height=26, command=self._toggle_polling,
            corner_radius=3, font=FONT_SM,
            fg_color="transparent", hover_color=C["elevated"],
            text_color=C["cyan"], border_width=1, border_color=C["cyan"]
        )
        self._power_btn.pack(side="left", padx=(4, 2))

        # 退出
        CTkButton(right, text="✕", width=30, height=26, command=self._quit,
                  corner_radius=3, font=FONT_SM,
                  fg_color="transparent", hover_color="#2a1515",
                  text_color=C["red"], border_width=0
                  ).pack(side="left", padx=1)

    def _build_main_area(self):
        body = CTkFrame(self, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=6, pady=(6, 2))

        # 消息面板：细边框发光效果
        msg_frame = CTkFrame(body, fg_color=C["surface"],
                             border_width=1, border_color=C["border"])
        msg_frame.pack(side="left", fill="both", expand=True, padx=(0, 3))

        self._message_panel = MessagePanel(master=msg_frame)
        self._message_panel.pack(fill="both", expand=True)

        # 插件面板
        self._plugin_panel = PluginPanel(master=body, width=250)
        self._plugin_panel.pack(side="right", fill="y", padx=(3, 0))
        self._plugin_panel.pack_forget()

    def _build_bottom_area(self):
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(fill="x", padx=6, pady=(2, 6))

        # 输入栏
        input_frame = ctk.CTkFrame(bottom, height=44, corner_radius=4,
                                   fg_color=C["surface"],
                                   border_width=1, border_color=C["border"])
        input_frame.pack(fill="x", pady=(0, 2))
        input_frame.pack_propagate(False)

        self._input_entry = ctk.CTkEntry(
            input_frame, placeholder_text="输入消息，Enter 发送…",
            font=FONT, corner_radius=0,
            fg_color="transparent", border_width=0,
            placeholder_text_color=C["dim"]
        )
        self._input_entry.pack(side="left", fill="x", expand=True, padx=(10, 4), pady=6)
        self._input_entry.bind("<Return>", lambda e: self._send_message())

        self._send_btn = ctk.CTkButton(
            input_frame, text="↵", width=40, height=30,
            command=self._send_message, corner_radius=3, font=("Consolas", 14),
            fg_color=C["cyan"], hover_color="#00c8e0", text_color=C["bg"]
        )
        self._send_btn.pack(side="right", padx=4, pady=6)

        # 日志面板
        self._log_panel = LogPanel(master=bottom, height=140, corner_radius=4)
        self._log_panel.pack(fill="x", pady=0)
        self._log_panel.pack_forget()

        # ── 底部状态栏 ──
        self._status_bar = CTkFrame(self, height=22, corner_radius=0,
                                     fg_color=C["surface"], border_width=1,
                                     border_color=C["border"])
        self._status_bar.pack(fill="x", padx=6, pady=(0, 4))
        self._status_bar.pack_propagate(False)

        self._sb_conn = CTkLabel(self._status_bar, text="● 待机", font=FONT_SM,
                                  text_color=C["dim"])
        self._sb_conn.pack(side="left", padx=(8, 0))

        self._sb_count = CTkLabel(self._status_bar, text="", font=FONT_SM,
                                   text_color=C["dim"])
        self._sb_count.pack(side="right", padx=(0, 8))

        self._sb_uptime = CTkLabel(self._status_bar, text="", font=FONT_SM,
                                    text_color=C["dim"])
        self._sb_uptime.pack(side="right", padx=(0, 12))

        # 消息计数 & 启动时间
        self._msg_count = 0
        self._start_time = None

    # ── bridge 回调 ─────────────────────────────────────────────────────────

    def _start_status_timer(self):
        """每秒刷新状态栏时间"""
        self._update_status_bar()
        self.after(1000, self._start_status_timer)

    def _update_status_bar(self):
        conn = "● 运行中" if self._running else "● 待机"
        color = C["green"] if self._running else C["dim"]
        self._sb_conn.configure(text=conn, text_color=color)

        rest = ""
        if self._msg_count:
            rest += f"消息 {self._msg_count}  ·  "
        if self._start_time:
            delta = int(__import__('time').time() - self._start_time)
            h, m = divmod(delta, 3600)
            m, s = divmod(m, 60)
            if h:
                rest += f"{h}h{m:02d}m"
            else:
                rest += f"{m}m{s:02d}s"
        self._sb_count.configure(text=rest)

    def _on_message_received(self, data: dict):
        self._msg_count += 1
        self._update_status_bar()

    def _on_message_sent(self, text: str):
        self._msg_count += 1
        self._update_status_bar()

    def _on_plugin_update(self, plugins: list):
        self.after(0, lambda: self._plugin_panel.update_plugins(plugins))

    def _on_polling_status(self, running: bool):
        self.after(0, lambda: self._update_power_ui(running))

    def _update_power_ui(self, running: bool):
        self._running = running
        if running:
            self._status_dot.configure(text="●", text_color=C["green"])
            self._status_label.configure(text=" 运行中")
            self._power_btn.configure(text="■ 停止", text_color=C["red"],
                                      border_color=C["red"])
        else:
            self._status_dot.configure(text="●", text_color=C["dim"])
            self._status_label.configure(text=" 待机")
            self._power_btn.configure(text="▶ 启动", text_color=C["cyan"],
                                      border_color=C["cyan"])

    # ── 操作 ─────────────────────────────────────────────────────────────────

    def _toggle_polling(self):
        if self._running:
            self._stop_polling()
        else:
            self._start_polling()

    def _start_polling(self):
        if self._poller and self._poller.is_alive():
            return
        import time
        self._start_time = time.time()
        from v2.worker.poller import PollerThread
        self._poller = PollerThread()
        self._poller.start()
        bridge.set_poller(self._poller)
        # 延迟检测：如果线程因登录失败快速退出，复位 UI
        self.after(1500, self._check_poller_alive)
        self._running = True
        self._update_power_ui(True)
        self._update_status_bar()

    def _check_poller_alive(self):
        """轮询线程启动后检测是否因登录失败退出"""
        if self._poller and not self._poller.is_alive() and self._running:
            self._running = False
            self._update_power_ui(False)
            self._start_time = None
            if self._log_panel:
                self._log_panel.append("启动失败：未登录，请先扫码登录", 3)

    def _stop_polling(self):
        if self._poller:
            self._poller._running = False
            self._poller.join(timeout=3)
        self._running = False
        self._start_time = None
        self._update_power_ui(False)

    def _send_message(self):
        text = self._input_entry.get().strip()
        if not text:
            return
        if not self._running:
            self._input_entry.delete(0, "end")
            return
        if not self._poller or not self._poller._account:
            self._input_entry.delete(0, "end")
            if self._log_panel:
                self._log_panel.append("无法发送：未登录或连接已断开", 3)
            return

        self._input_entry.delete(0, "end")
        self._send_btn.configure(state="disabled")

        def do_send():
            from v2.client import send_message
            account = self._poller._account
            user_id = self._poller._user_id
            result = send_message(account, user_id, text, "")
            ret = result.get("ret")
            self.after(0, lambda: self._send_btn.configure(state="normal"))
            if ret == 0 or ret is None or ret == -2:
                bridge.emit_message_sent(text)
            else:
                self.after(0, lambda: self._log_panel.append(
                    f"发送失败: {result.get('errmsg', '未知')}", 3))

        threading.Thread(target=do_send, daemon=True).start()

    def _toggle_plugin(self):
        if self._plugin_panel.winfo_viewable():
            self._plugin_panel.pack_forget()
        else:
            self._plugin_panel.pack(side="right", fill="y", padx=(3, 0))

    def _toggle_log(self):
        if self._log_panel.winfo_viewable():
            self._log_panel.pack_forget()
        else:
            self._log_panel.pack(fill="x")

    def _quit(self):
        import os
        self._stop_polling()
        os._exit(0)

    def _open_login(self):
        """运行 standalone-login.mjs 完成扫码登录"""
        import subprocess
        import os as _os

        if self._log_panel and not self._log_panel.winfo_viewable():
            self._toggle_log()

        self._log_panel.append("启动扫码登录…", 1)

        script_dir = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
        script_path = _os.path.join(script_dir, "standalone-login.mjs")

        def do_login():
            try:
                proc = subprocess.run(
                    ["node", script_path],
                    cwd=script_dir,
                    capture_output=True, text=True, timeout=300,
                )
                output = proc.stdout + proc.stderr
                for line in output.splitlines():
                    if line.strip():
                        self.after(0, lambda l=line: self._log_panel.append(l.strip(), 1))
                if proc.returncode == 0 and "登录成功" in output:
                    self.after(0, lambda: self._log_panel.append("登录完成，可点击启动", 1))
                    self.after(0, lambda: self._on_login_success())
                else:
                    self.after(0, lambda: self._log_panel.append("登录失败，请重试", 3))
            except subprocess.TimeoutExpired:
                self.after(0, lambda: self._log_panel.append("登录超时", 3))
            except FileNotFoundError:
                self.after(0, lambda: self._log_panel.append("未找到 Node.js，请安装后重试", 3))
            except Exception as e:
                self.after(0, lambda e=e: self._log_panel.append(f"登录异常: {e}", 3))

        threading.Thread(target=do_login, daemon=True).start()

    def _on_login_success(self):
        """登录成功后显示提示"""
        if hasattr(self, "_plugin_panel"):
            self._plugin_panel.pack_forget()
