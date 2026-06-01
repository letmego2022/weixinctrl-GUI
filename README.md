# weixinctrl v2

[![Python](https://img.shields.io/badge/Python-3.10+-blue.svg)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Platform](https://img.shields.io/badge/Platform-Windows_10%2B-blue.svg)](https://github.com/letmego2022/weixinctrl-GUI)

> 一个 sci-fi 风格的微信机器人桌面客户端 —— 在电脑上收发微信消息，用本地 AI 自动回复，插件扩展天气/股市/汇率/号码查询。

## 截图

| 桌面端 | 移动端 |
|:---:|:---:|
| ![电脑端](pic/电脑端.png) | ![微信端](pic/微信端.png) |

## 为什么做这个

出门不带手机时在电脑上回微信；让 AI 帮忙处理重复性的聊天任务；下班前收到今天的聊天总结；随时查天气、股市、汇率不用打开 App。

**所有数据存在本地，不上传云端。**

## 功能

### 消息引擎
- 收发文本、图片、文件、语音、视频 — 基于微信 iLink Bot API
- 媒体文件自动下载，CDN + AES-128 解密
- 聊天记录按天存为 OpenAI 兼容 JSON，可喂给任意 AI 训练

### AI 意图分发

非 `/` 消息由 **unified_chat** 一次调用完成判断 + 回复，不再单独分类：

```
"帮我写首歌"   → AI 判断需调用工具 → [TOOL:music]    → 音乐插件
"今天热不热"   → AI 判断需调用工具 → [TOOL:weather]  → 天气插件
"你可以创作歌曲吗？" → AI 判断是能力询问 → 直接回复 "可以的！"
"你好啊"      → AI 判断是闲聊      → 直接回复
```

- 询问能力（"你能…吗？"）→ 直接对话，不触发插件
- 明确请求（"帮我…"）→ AI 输出 `[TOOL:xxx]` 标记 → 路由到对应插件
- `/` 命令直通插件，零延迟

### 插件系统

| 插件 | 能力 | 触发 |
|------|------|------|
| `weather` | Open-Meteo 实时预报 + 降雨预警 | 自然语言 / 每 3h |
| `market` | 10 个全球指数（腾讯财经 + akshare） | 自然语言 / 收盘推送 |
| `cmb_exchange` | 招行美元牌价 | 自然语言 / 每天 8:00 |
| `minimax_music` | AI 音乐创作 | 自然语言 或 `/music` |
| `web_search` | 联网搜索 + AI 总结 | 自然语言 或 `/search` |
| `fetch_url` | 抓取链接页面 → Markdown | 消息含 URL 时自动 |
| `phone` | MongoDB 号码反查 | `/phone 138...` |
| `cc` | Claude Code + Obsidian | `/cc <需求>` |
| `daily_summary` | AI 每日总结 | 每天 20:00 |
| `frpc` | FRP 隧道状态查询 | `/frpc` |
| `watchdog` | 外联IP / 进程安全监控 | 每天 0 点 + `/watchdog` |
| `gpu` | GPU 温度查询 | `/gpu` |

### AI 引擎

全部 AI 调用使用 **MiniMax M3**（`.env` 中的 `MODEL_ID` 控制，无需本地 GPU）：unified_chat（对话 + 意图分发合一）、每日总结、音乐歌词、搜索结果总结、关键词提取、论文分析。`.env` 配置 `ANTHROPIC_API_KEY` 即可。

在聊天框输入 `/help` 查看所有命令：

- **系统信息** — CPU、内存、磁盘、网络状态
- **进程管理** — 搜索 / 结束进程
- **文件搜索** — 集成 Everything (es.exe)
- **网络诊断** — ping、nslookup、netstat、ipconfig
- **窗口管理** — 列出 / 关闭窗口
- **截图** — 截取屏幕发送到微信
- **剪贴板** — 读 / 写剪贴板内容

## 快速开始

在 `v2/` 根目录下直接用 `uv` 启动，无需手动激活虚拟环境：

```bash
cp .env.example .env               # 编辑 .env 填入 MiniMax API Key
uv venv                            # 首次：创建 .venv
uv pip install -r requirements.txt # 安装依赖
uv run main.py                     # 启动 GUI（uv 自动激活 venv）
```

后续再次启动只需一行：

```bash
uv run main.py
```

> `uv` 会自动接管 `.venv/`，无需再 `pip install` / `python main.py`。

启动后操作：

1. 点 **登录** → 终端弹出二维码 → 微信扫码确认 → 账号自动保存
2. 日志面板显示"登录完成"后，点 **启动** → 开始收发消息

**前置条件：**

| 软件 | 用途 | 必须 |
|------|------|:---:|
| [uv](https://docs.astral.sh/uv/) | 运行环境 + 依赖管理（自动下载 Python 3.10+） | ✓ |
| Node.js | 媒体加密 | ✓ |
| MiniMax API | AI 对话 / 音乐 / 搜索（`.env` 配置） | ✓ |
| MongoDB | phone 插件反查 | 可选 |
| Everything (es.exe) | 文件搜索命令 | 可选 |

## 架构

```
┌─────────────────────────────────────────────────┐
│                main.py (GUI)                     │
│  ┌───────────┐  ┌──────────┐  ┌──────────────┐  │
│  │ 消息面板   │  │ 插件面板  │  │  日志面板     │  │
│  │ sci-fi主题 │  │ 一键开关  │  │  按级过滤     │  │
│  └───────────┘  └──────────┘  └──────────────┘  │
└───────────────────┬─────────────────────────────┘
                    │ bridge.py  观察者模式（线程安全）
┌───────────────────▼─────────────────────────────┐
│           worker/poller.py  (后台轮询)            │
│                                                   │
│   get_updates ──► / 命令? ──► PluginManager         │
│                      │ 否                            │
│                      ├─► unified_chat(M3)             │
│                      │   ├ [TOOL:xxx] → 插件          │
│                      │   └ 无标记 → 直接回复          │
│                      ├ 定时推送                      │
└───────────────────┬─────────────────────────────┘
                    │
┌───────────────────▼─────────────────────────────┐
│              client.py  (核心引擎)                 │
│  微信 API  │  MiniMax AI  │  聊天记录  │  媒体处理   │
└─────────────────────────────────────────────────┘
```

## 项目结构

```
v2/
├── main.py                 # GUI 入口
├── client.py               # 微信 API / AI / 聊天记录 / 媒体
├── bridge.py               # 事件总线（观察者模式，线程安全）
├── commands.py             # 内置系统命令注册表
├── standalone-login.mjs    # Node.js 扫码登录
├── encrypt-image.mjs       # 媒体文件 AES-128-ECB 加密
├── gui/
│   ├── main_window.py      # 主窗口 + 工具栏
│   ├── message_panel.py    # 消息日志（终端风格排版）
│   ├── plugin_panel.py     # 插件管理（启用/禁用/上次运行）
│   └── log_panel.py        # 日志面板（ALL/INFO/WARN/ERROR）
├── plugins/
│   ├── __init__.py          # PluginBase（ABC）+ PluginManager
│   ├── weather.py           # Open-Meteo 天气
│   ├── market.py            # 全球股市
│   ├── cmb_exchange.py      # 招行汇率
│   ├── phone.py             # 号码反查
│   ├── cc.py                # Claude Code 知识库
│   ├── daily_summary.py     # 每日总结
│   ├── minimax_music.py     # MiniMax 音乐生成
│   ├── web_search.py        # MiniMax 联网搜索
│   ├── fetch_url.py         # 链接页面抓取
│   ├── frpc.py              # FRP 隧道
│   ├── watchdog.py          # 安全监控
│   ├── gpu.py               # GPU 温度
│   └── papers_hunter/       # 论文猎手（独立子系统）
└── worker/
    └── poller.py            # 消息轮询线程
```

## 写插件

继承 `PluginBase`，放在 `plugins/` 目录即可：

```python
from v2.plugins import PluginBase
from typing import Optional

class MyPlugin(PluginBase):
    name = "my_plugin"
    interval = 0        # 定时秒数，0 = 仅消息触发
    enabled = True

    def on_start(self, account, user_id: str) -> Optional[str]:
        return None     # 启动时执行

    def on_interval(self, account, user_id: str) -> Optional[str]:
        return None     # 定时执行，返回要发送的消息

    def on_message(self, msg, account, from_user: str) -> Optional[str]:
        from v2.client import extract_text
        text = extract_text(msg)
        if text and "关键词" in text:
            return "匹配到关键词的回复"
        return None     # 不处理则交给下一个插件或 AI
```

## 聊天记录格式

按天分文件在 `chat_logs/`，OpenAI SDK 兼容：

```json
{
  "messages": [
    {"role": "user", "content": "今天天气怎么样", "timestamp": "2026-05-14 10:30:00"},
    {"role": "assistant", "content": "## 📍 上海浦东新区 当前天气\n\n...", "timestamp": "2026-05-14 10:30:05"}
  ]
}
```

## 许可证

MIT — [LICENSE](LICENSE)
