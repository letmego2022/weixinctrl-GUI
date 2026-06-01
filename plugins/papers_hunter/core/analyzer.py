"""
papers_hunter/core/analyzer.py - 论文分析
AI 驱动，带着"造假检测"视角批判性分析论文
"""
import json
import re
from typing import Dict, Optional


def build_analysis_prompt(paper: Dict, abstract: str = "") -> str:
    """构建论文分析提示词"""
    title = paper.get("title", "Unknown")
    venue = paper.get("venue", "Unknown")
    year = paper.get("year", "Unknown")
    # authors 可能是字符串列表或字典列表
    raw_authors = paper.get("authors", [])
    if raw_authors and isinstance(raw_authors[0], str):
        authors = raw_authors[:5]
    else:
        authors = [a.get("name", "") for a in raw_authors][:5]
    author_str = ", ".join(authors) if authors else "Unknown"
    abstract = abstract or paper.get("abstract", "") or "无摘要"

    return f"""你是学术造假检测专家。请批判性分析以下论文：

## 论文信息
标题：{title}
期刊/会议：{venue}
年份：{year}
作者：{author_str}

## 摘要
{abstract}

## 请按以下维度分析并输出 JSON：

{{
  "fraud_signals": [
    {{
      "type": "image_duplication | stat_anomaly | citation_issue | logic_contradiction | overstated",
      "severity": "high | medium | low",
      "description": "具体描述你发现的疑点",
      "evidence": "摘录原文作为证据"
    }}
  ],
  "overall_assessment": "high_risk | medium_risk | low_risk | likely Legitimate",
  "summary": "200字以内的核心发现总结",
  "recommendation": "需要深入调查 | 暂时可信 | 高度可信"
}}

分析规则：
1. 图片复用：同一 Figure 重复使用、数据图片疑似PS
2. 统计异常：结果太好太干净、p值可疑、样本量和方法不匹配
3. 引用可疑：引用撤稿论文、自引过度、引用不可重复的工作
4. 逻辑矛盾：方法不支持结论、夸大方法泛化能力
5. 标题夸大："首次"、"唯一"、"突破性"等词需有充分证据

请直接输出 JSON，不要有其他文字。"""


def analyze_with_ai(paper: Dict, abstract: str, api_key: str, api_url: str) -> Optional[Dict]:
    """调用 MiniMax AI 分析论文"""
    import requests

    prompt = build_analysis_prompt(paper, abstract)

    from v2.utils import minimax_model
    payload = {
        "model": minimax_model(),
        "max_tokens": 1500,
        "thinking": {"type": "disabled"},
        "messages": [{"role": "user", "content": prompt}],
    }

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    try:
        resp = requests.post(api_url, headers=headers, json=payload, timeout=60)
        if resp.status_code != 200:
            return None

        data = resp.json()
        content = data.get("content", "")
        if isinstance(content, list):
            content = "".join(b.get("text", "") for b in content if b.get("type") == "text")

        content = content.strip() if content else ""

        # 提取 JSON
        json_match = re.search(r'\{[\s\S]*\}', content)
        if json_match:
            return json.loads(json_match.group())
    except Exception:
        pass

    return None


def parse_analysis_result(raw_result: Dict) -> Dict:
    """标准化解析结果"""
    return {
        "fraud_signals": raw_result.get("fraud_signals", []),
        "overall_assessment": raw_result.get("overall_assessment", "unknown"),
        "summary": raw_result.get("summary", ""),
        "recommendation": raw_result.get("recommendation", ""),
    }