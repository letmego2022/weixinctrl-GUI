"""
papers_hunter/notifier.py - 造假预警通知
发现可疑论文时通过微信推送
"""
import requests
from datetime import datetime
from typing import Dict

from v2.utils import minimax_key, minimax_url


def notify_fraud(
    paper: Dict,
    analysis: Dict,
    account,
    to_user: str,
    context_token: str = "",
) -> bool:
    """
    发现疑似造假论文，发送微信通知

    Returns:
        True if sent successfully
    """
    from v2.client import send_message

    title = paper.get("title", "Unknown")
    venue = paper.get("venue", "")
    year = paper.get("year", "")
    signals = analysis.get("fraud_signals", [])

    # 格式化预警消息
    signal_list = "\n".join(
        f"🔸 [{s['type']}] {s['description']}"
        for s in signals[:3]
    )

    msg = f"""🚨 论文造假预警

📌 {title}
📅 {venue} · {year}

{signal_list}

⚠️ 评估: {analysis.get('overall_assessment', '')}
💬 {analysis.get('summary', '')}"""

    try:
        result = send_message(account, to_user, msg, context_token)
        ret = result.get("ret", -1)
        return ret in (0, None, 200)
    except Exception:
        return False


def notify_daily_summary(
    stats: Dict,
    account,
    to_user: str,
    context_token: str = "",
) -> bool:
    """每日探索汇总推送"""
    from v2.client import send_message

    msg = f"""📊 论文猎手日报 {datetime.now().strftime('%Y-%m-%d')}

🔍 搜索: {stats.get('searched', 0)} 篇
📖 分析: {stats.get('analyzed', 0)} 篇
🚨 标记: {stats.get('flagged', 0)} 篇
❌ 异常: {stats.get('errors', 0)} 次"""

    try:
        result = send_message(account, to_user, msg, context_token)
        ret = result.get("ret", -1)
        return ret in (0, None, 200)
    except Exception:
        return False