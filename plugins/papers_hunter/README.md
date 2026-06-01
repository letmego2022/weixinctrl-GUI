# papers_hunter

论文猎手 —— 独立运行的论文探索与造假检测 Agent。带"批判性视角"分析论文，自动推送到微信或写入 GitHub。

## 目录结构

```
plugins/papers_hunter/
├── __init__.py            # 包入口（导出 notify_* 函数）
├── main.py                # 独立运行入口
├── config.example.json    # 配置示例
├── notifier.py            # 微信 / GitHub 通知
├── core/
│   ├── searcher.py        # 论文搜索 (Semantic Scholar)
│   ├── analyzer.py        # AI 分析
│   ├── knowledge_graph.py # 知识图谱
│   ├── github_writer.py   # GitHub 写入
│   └── pdf_loader.py      # PDF 解析
└── scheduler/
    └── explorer.py        # 自主探索循环
```

## 配置

复制 `config.example.json` 为 `config.json` 并填写：

```json
{
  "github_token": "ghp_xxxx",
  "github_repo": "your-username/fraud-papers",
  "target_journals": ["Nature", "Science", "Cell"],
  "max_papers_per_round": 10,
  "exploration_interval_hours": 6
}
```

## 独立运行

```bash
# 在 v2/ 根目录下
python -m v2.plugins.papers_hunter.main
```