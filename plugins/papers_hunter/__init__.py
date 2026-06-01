"""
papers_hunter - 论文猎手
独立运行的论文探索与造假检测 Agent
可通过 `python -m v2.plugins.papers_hunter.main` 启动
"""
from v2.plugins.papers_hunter.notifier import notify_fraud, notify_daily_summary

__all__ = ["notify_fraud", "notify_daily_summary"]