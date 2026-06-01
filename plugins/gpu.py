"""
gpu.py - GPU 温度查询插件
触发: /gpu
"""
import subprocess
from typing import Optional

from v2.plugins import PluginBase


class GPUPlugin(PluginBase):
    name = "gpu"
    tool_name = "gpu"
    interval = 0
    enabled = True
    description = "【命令型】发送「/gpu」查询NVIDIA显卡GPU温度"

    def on_start(self, account, user_id: str) -> Optional[str]:
        return None

    def on_interval(self, account, user_id: str) -> Optional[str]:
        return None

    def on_message(self, msg, account, from_user: str) -> Optional[str]:
        from v2.client import extract_text
        text = extract_text(msg)
        if not text:
            return None

        if text.strip() == "/gpu":
            try:
                result = subprocess.run(
                    ["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"],
                    capture_output=True, text=True, timeout=10,
                )
                if result.returncode == 0:
                    temp = result.stdout.strip()
                    return f"🌡️ GPU 温度: {temp}°C"
                else:
                    return f"❌ GPU 查询失败: {result.stderr.strip()}"
            except FileNotFoundError:
                return "❌ 未找到 nvidia-smi，请安装 NVIDIA 驱动"
            except Exception as e:
                return f"❌ 执行失败: {e}"

        return None