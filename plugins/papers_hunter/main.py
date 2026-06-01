"""
papers_hunter/main.py - 独立入口
论文猎手独立运行进程，不依赖 GUI
只分析能下载到 PDF 的论文
"""
import argparse
import logging
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent.parent))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
)
logger = logging.getLogger("papers_hunter")


def run_once(journals, max_per_round, api_key, api_url, unpaywall_email):
    """执行一轮探索 - 只分析能下载 PDF 的论文"""
    from v2.plugins.papers_hunter.core.searcher import search_papers
    from v2.plugins.papers_hunter.core.analyzer import analyze_with_ai, parse_analysis_result
    from v2.plugins.papers_hunter.core.knowledge_graph import KnowledgeGraph
    from v2.plugins.papers_hunter.core.github_writer import GitHubWriter
    from v2.plugins.papers_hunter.core.pdf_loader import download_pdf, extract_pdf_text

    storage_path = Path(__file__).parent / "assets"
    kg = KnowledgeGraph(str(storage_path))

    repo_path = Path(__file__).parent / "paperchecer"
    writer = GitHubWriter(str(repo_path))

    logger.info(f"开始探索: {journals}")
    stats = {"searched": 0, "pdf_ok": 0, "analyzed": 0, "flagged": 0, "errors": 0}

    papers = search_papers(journals=journals, max_results=max_per_round * 3, api_key=api_key)
    stats["searched"] = len(papers)

    if not papers:
        logger.info("未发现新论文")
        return stats

    pdf_dir = Path(__file__).parent / "assets" / "pdfs"

    for paper in papers:
        paper_id = paper.get("paperId", "")
        if not paper_id:
            continue

        doi = paper.get("doi", "")

        # 只下载能下载 PDF 的论文
        pdf_success, pdf_result = download_pdf(doi, pdf_dir, email=unpaywall_email)
        if not pdf_success:
            logger.debug(f"PDF下载失败，跳过: {doi[:50]}")
            continue

        stats["pdf_ok"] += 1
        logger.info(f"📄 PDF已下载: {paper.get('title', '')[:50]}...")

        # 提取文本
        paper_text = extract_pdf_text(pdf_result)
        if not paper_text:
            logger.info(f"PDF无文字内容，跳过: {doi[:50]}")
            continue

        # 分析论文
        try:
            result = analyze_with_ai(paper, paper_text, api_key, api_url)
            if result:
                parsed = parse_analysis_result(result)
                kg.add_paper(paper_id, paper, parsed)

                if parsed.get("overall_assessment") in ("high_risk", "medium_risk"):
                    stats["flagged"] += 1
                    writer.save_fraud_evidence(paper_id, paper.get("title", ""), parsed)
                    logger.warning(f"🚨 可疑论文: {paper.get('title', '')[:60]}")
                    _notify_wechat(paper, parsed)

                log_entry = _format_log(paper, parsed)
                writer.append_log(log_entry)
                stats["analyzed"] += 1

            time.sleep(2)

        except Exception as e:
            logger.error(f"分析失败: {e}")
            stats["errors"] += 1

        # 达到目标数量就停止
        if stats["pdf_ok"] >= max_per_round:
            logger.info(f"已达到目标 PDF 数量: {max_per_round}")
            break

    if stats["analyzed"] > 0:
        writer.push()

    return stats


def _notify_wechat(paper, analysis):
    """发送微信通知"""
    try:
        from v2.client import send_message, load_account

        account = load_account()
        user_id = account.get("user_id", "")
        if not user_id:
            return

        title = paper.get("title", "Unknown")
        signals = analysis.get("fraud_signals", [])
        signal_list = "\n".join(
            f"🔸 [{s['type']}] {s['description']}" for s in signals[:3]
        )

        msg = f"""🚨 论文造假预警

📌 {title}
📅 {paper.get('venue', '')} · {paper.get('year', '')}

{signal_list}

⚠️ {analysis.get('overall_assessment', '')}"""

        send_message(account, user_id, msg, "")
        logger.info("微信通知已发送")

    except Exception as e:
        logger.error(f"微信通知失败: {e}")


def _format_log(paper, analysis) -> str:
    """格式化日志"""
    title = paper.get("title", "")
    paper_id = paper.get("paperId", "")[:8]
    venue = paper.get("venue", "")
    year = paper.get("year", "")
    assessment = analysis.get("overall_assessment", "")
    signals = analysis.get("fraud_signals", [])
    signal_summary = "; ".join(f"{s['type']}({s['severity']})" for s in signals[:3]) if signals else "无明显疑点"

    return f"""
## {datetime.now().strftime('%H:%M:%S')}

**[{assessment}]** [{venue} {year}] [{paper_id}]

{title}

**疑点**: {signal_summary}
**摘要**: {analysis.get('summary', 'N/A')}"""


def _load_config():
    """加载配置"""
    config_path = Path(__file__).parent / "config.json"
    if config_path.exists():
        import json
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {}


def main():
    parser = argparse.ArgumentParser(description="论文猎手 - 只分析能下载 PDF 的论文")
    parser.add_argument("--journals", nargs="+", default=["Nature", "Science", "Cell"],
                        help="目标期刊")
    parser.add_argument("--max", type=int, default=10, help="每轮最大分析数（实际分析数）")
    parser.add_argument("--interval", type=int, default=1200, help="探索间隔(秒)，默认20分钟")
    parser.add_argument("--once", action="store_true", help="只运行一次")
    args = parser.parse_args()

    from v2.utils import minimax_key, minimax_url
    api_key = minimax_key()
    api_url = minimax_url()

    if not api_key:
        logger.error("未配置 MiniMax API Key")
        return

    config = _load_config()
    unpaywall_email = config.get("unpaywall_email", "researcher@example.com")

    if args.once:
        logger.info("单次运行模式")
        stats = run_once(args.journals, args.max, api_key, api_url, unpaywall_email)
        logger.info(f"完成: {stats}")
        return

    logger.info(f"持续运行模式，间隔 {args.interval} 秒 ({args.interval // 60} 分钟)")
    while True:
        stats = run_once(args.journals, args.max, api_key, api_url, unpaywall_email)
        logger.info(f"本轮完成: {stats}")
        time.sleep(args.interval)


if __name__ == "__main__":
    main()