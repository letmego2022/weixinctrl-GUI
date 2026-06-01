"""
papers_hunter/core/github_writer.py - GitHub 读写提交
将分析结果和探索日志同步到本地已有的 GitHub 仓库
"""
import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Dict, Optional


class GitHubWriter:
    """GitHub 仓库写入器（无需 Token，直接使用本地 git 认证）"""

    def __init__(self, repo_path: str, repo_name: str = ""):
        self.repo_path = Path(repo_path)
        self.repo_name = repo_name
        # 不再自动 clone，假设仓库已存在

    def _git(self, *args) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", "-C", str(self.repo_path)] + list(args),
            capture_output=True,
            text=True,
        )

    def _has_changes(self) -> bool:
        """检查是否有待提交更改"""
        result = self._git("status", "--porcelain")
        return bool(result.stdout.strip())

    def write_file(self, relative_path: str, content: str, commit_message: str = ""):
        """写入文件并提交"""
        file_path = self.repo_path / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)

        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)

        self._git("add", str(file_path))

        if not commit_message:
            commit_message = f"Update {relative_path} at {datetime.now().isoformat()}"

        result = self._git("commit", "-m", commit_message)
        return result.returncode == 0

    def push(self):
        """推送到远程（无需 Token，git config 已配置认证）"""
        if not self._has_changes():
            return True

        result = self._git("push", "-u", "origin", "main")
        if result.returncode != 0:
            raise RuntimeError(f"Git push failed: {result.stderr}")
        return True

    def append_log(self, log_entry: str, filename: str = ""):
        """追加探索日志"""
        if not filename:
            filename = f"exploration_log/{datetime.now().strftime('%Y-%m-%d')}.md"

        existing = ""
        file_path = self.repo_path / filename
        if file_path.exists():
            existing = file_path.read_text(encoding="utf-8")

        new_content = existing + f"\n{log_entry}\n"
        self.write_file(filename, new_content, commit_message=f"Exploration log {datetime.now().strftime('%Y-%m-%d')}")

    def save_fraud_evidence(self, paper_id: str, paper_title: str, analysis: Dict):
        """保存造假证据"""
        # 用安全的目录名（DOI 作为目录名）
        safe_id = paper_id.replace("/", "_").replace(":", "_")
        evidence_dir = f"fraud_evidence/{safe_id}"

        metadata = {
            "paper_id": paper_id,
            "title": paper_title,
            "flagged_at": datetime.now().isoformat(),
            "assessment": analysis.get("overall_assessment", ""),
            "signals": analysis.get("fraud_signals", []),
            "summary": analysis.get("summary", ""),
        }

        self.write_file(
            f"{evidence_dir}/metadata.json",
            json.dumps(metadata, ensure_ascii=False, indent=2),
            commit_message=f"Fraud evidence: {paper_title[:50]}",
        )

        signals_md = "\n\n".join(
            f"- **[{s['type']}]** ({s['severity']}) {s['description']}\n  证据：{s.get('evidence', 'N/A')}"
            for s in analysis.get("fraud_signals", [])
        ) if analysis.get("fraud_signals") else "- 无明显疑点记录"

        self.write_file(
            f"{evidence_dir}/analysis.md",
            f"# {paper_title}\n\n"
            f"**评估**: {analysis.get('overall_assessment', '')}\n\n"
            f"## 分析摘要\n{analysis.get('summary', 'N/A')}\n\n"
            f"## 疑点\n{signals_md}",
        )

    def get_last_commit_date(self) -> Optional[str]:
        """获取上次提交日期"""
        result = self._git("log", "-1", "--format=%ci")
        if result.returncode == 0:
            return result.stdout.strip()
        return None