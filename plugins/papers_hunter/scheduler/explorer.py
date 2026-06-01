"""
papers_hunter/scheduler/explorer.py - 自主探索循环
每天定时执行多轮论文探索
"""
import logging
import time
from datetime import datetime
from typing import Optional

logger = logging.getLogger("papers_hunter.explorer")


class Explorer:
    """论文探索器"""

    def __init__(
        self,
        searcher,
        analyzer,
        knowledge_graph,
        github_writer,
        max_per_round: int = 10,
    ):
        self.searcher = searcher
        self.analyzer = analyzer
        self.kg = knowledge_graph
        self.writer = github_writer
        self.max_per_round = max_per_round
        self._last_exploration = None

    def run_round(self, journals: list, api_key: str, api_url: str) -> dict:
        """执行一轮探索"""
        logger.info(f"开始探索轮次，期刊列表: {journals}")
        stats = {"searched": 0, "analyzed": 0, "flagged": 0, "errors": 0}

        # Step 1: 搜索新论文
        papers = self.searcher.search_papers(
            journals=journals,
            max_results=self.max_per_round,
            api_key=api_key,
        )
        stats["searched"] = len(papers)

        if not papers:
            logger.info("本轮未发现新论文")
            return stats

        # Step 2: 分析每篇论文
        log_entries = []
        for paper in papers:
            paper_id = paper.get("paperId", "")
            if not paper_id or self.kg.has_paper(paper_id):
                continue

            try:
                # 分析
                result = self.analyzer.analyze_with_ai(
                    paper,
                    paper.get("abstract", ""),
                    api_key,
                    api_url,
                )

                if result:
                    parsed = self.analyzer.parse_analysis_result(result)
                    self.kg.add_paper(paper_id, paper, parsed)

                    # 高风险论文保存证据
                    if parsed.get("overall_assessment") in ("high_risk", "medium_risk"):
                        stats["flagged"] += 1
                        self.writer.save_fraud_evidence(
                            paper_id,
                            paper.get("title", ""),
                            parsed,
                        )

                    # 探索日志
                    log_entries.append(
                        self._format_log_entry(paper, parsed)
                    )

                    stats["analyzed"] += 1
                else:
                    stats["errors"] += 1

                time.sleep(1)  # 避免 API 限流

            except Exception as e:
                logger.error(f"分析论文失败: {paper.get('title','')[:30]} - {e}")
                stats["errors"] += 1

        # Step 3: 写入探索日志
        if log_entries:
            for entry in log_entries:
                self.writer.append_log(entry)
            self.writer.push()

        self._last_exploration = datetime.now()
        return stats

    def _format_log_entry(self, paper: Dict, analysis: Dict) -> str:
        """格式化探索日志条目"""
        title = paper.get("title", "Unknown")
        paper_id = paper.get("paperId", "")
        venue = paper.get("venue", "")
        year = paper.get("year", "")
        assessment = analysis.get("overall_assessment", "")

        signals = analysis.get("fraud_signals", [])
        signal_summary = (
            "; ".join(f"{s['type']}({s['severity']})" for s in signals[:3])
            if signals
            else "无明显疑点"
        )

        return f"""## {datetime.now().strftime('%H:%M:%S')}

**[{assessment}]** [{venue} {year}] [{paper_id[:8]}]

{title}

**疑点概览**: {signal_summary}

**摘要**: {analysis.get('summary', 'N/A')}"""

    def should_explore(self, interval_hours: int) -> bool:
        """判断是否应该执行新一轮探索"""
        if self._last_exploration is None:
            return True

        elapsed = (datetime.now() - self._last_exploration).total_seconds()
        return elapsed >= interval_hours * 3600