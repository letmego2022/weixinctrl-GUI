"""
papers_hunter/core/knowledge_graph.py - 知识图谱
持久化已读论文、疑点记录、与旧知识的关联
"""
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional


class KnowledgeGraph:
    """知识图谱管理器"""

    def __init__(self, storage_path: str):
        self.storage_path = Path(storage_path)
        self.storage_path.mkdir(parents=True, exist_ok=True)
        self.graph_file = self.storage_path / "knowledge_graph.json"
        self._graph: Dict = self._load()

    def _load(self) -> Dict:
        if self.graph_file.exists():
            with open(self.graph_file, "r", encoding="utf-8") as f:
                return json.load(f)
        return {
            "version": 1,
            "initialized_at": datetime.now().isoformat(),
            "papers": {},       # paper_id -> paper_record
            "tags": {},         # tag -> [paper_ids]
            "fraud_papers": [],  # 有疑点的 paper_ids
        }

    def save(self):
        with open(self.graph_file, "w", encoding="utf-8") as f:
            json.dump(self._graph, f, ensure_ascii=False, indent=2)

    def add_paper(self, paper_id: str, paper_data: Dict, analysis_result: Dict = None):
        """添加论文到图谱"""
        if "papers" not in self._graph:
            self._graph["papers"] = {}

        record = {
            "paper_id": paper_id,
            "title": paper_data.get("title", ""),
            "venue": paper_data.get("venue", ""),
            "year": paper_data.get("year", ""),
            "added_at": datetime.now().isoformat(),
            "last_analyzed_at": datetime.now().isoformat(),
            "analysis": analysis_result,
            "fraud_signals": analysis_result.get("fraud_signals", []) if analysis_result else [],
            "assessment": analysis_result.get("overall_assessment", "") if analysis_result else "",
        }

        self._graph["papers"][paper_id] = record

        if analysis_result and analysis_result.get("fraud_signals"):
            self._graph.setdefault("fraud_papers", []).append(paper_id)

        self.save()

    def has_paper(self, paper_id: str) -> bool:
        return paper_id in self._graph.get("papers", {})

    def get_paper(self, paper_id: str) -> Optional[Dict]:
        return self._graph.get("papers", {}).get(paper_id)

    def get_recent_papers(self, limit: int = 10) -> List[Dict]:
        papers = list(self._graph.get("papers", {}).values())
        papers.sort(key=lambda x: x.get("added_at", ""), reverse=True)
        return papers[:limit]

    def get_fraud_papers(self) -> List[Dict]:
        fraud_ids = self._graph.get("fraud_papers", [])
        return [
            self._graph["papers"][pid]
            for pid in fraud_ids
            if pid in self._graph.get("papers", {})
        ]

    def tag_paper(self, paper_id: str, tag: str):
        self._graph.setdefault("tags", {}).setdefault(tag, []).append(paper_id)
        self.save()

    def get_papers_by_tag(self, tag: str) -> List[str]:
        return self._graph.get("tags", {}).get(tag, [])

    def get_stats(self) -> Dict:
        total = len(self._graph.get("papers", {}))
        fraud = len(self._graph.get("fraud_papers", []))
        return {
            "total_papers": total,
            "fraud_flagged": fraud,
            "last_updated": self._graph.get("papers", {}).values(),
        }