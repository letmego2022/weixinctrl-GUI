"""
frpc.py - FRP 启动插件
触发: /frps  → 运行 frpcstart.bat
"""
import subprocess
import time
from typing import Optional

from v2.plugins import PluginBase


FRPC_BAT = "C:/Users/Administrator/AppData/Roaming/Microsoft/Windows/Start Menu/Programs/Startup/frpcstart.bat"


class FRPCPlugin(PluginBase):
    name = "frpc"
    tool_name = "frpc"
    interval = 0
    enabled = True
    description = "【命令型】发送「/frps」启动FRP服务，「/frpstop」关闭FRP服务"

    def on_start(self, account, user_id: str) -> Optional[str]:
        return None

    def on_interval(self, account, user_id: str) -> Optional[str]:
        return None

    def on_message(self, msg, account, from_user: str) -> Optional[str]:
        from v2.client import extract_text
        text = extract_text(msg)
        if not text:
            return None

        if text == "/frps":
            try:
                # 防止3秒内重复运行
                now = time.time()
                if hasattr(self, '_last_run') and (now - self._last_run) < 3:
                    return None
                self._last_run = now

                subprocess.Popen(
                    ["cmd", "/c", "start", "", FRPC_BAT],
                    shell=True,
                    creationflags=0x00000010,
                )
                return "✅ 已运行 frpcstart.bat"
            except Exception as e:
                return f"❌ 运行失败: {e}"

        elif text == "/frpstop":
            try:
                subprocess.run(
                    ["taskkill", "/IM", "frpc.exe", "/F"],
                    capture_output=True,
                )
                return "✅ frpc.exe 已关闭"
            except Exception as e:
                return f"❌ 关闭失败: {e}"

        return None