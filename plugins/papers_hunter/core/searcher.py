"""
papers_hunter/core/searcher.py - 论文搜索
基于 CrossRef，完全免费，无需 API Key
只返回学术论文，通过 DOI 前缀过滤新闻稿
"""
import requests
from typing import List, Dict, Optional


CROSSREF_API = "https://api.crossref.org/works"
OPENALEX_API = "https://api.openalex.org/works"

# 新闻 DOI 前缀（黑名单）
NEWS_DOI_PREFIXES = [
    "10.1038/d41586",   # Nature News
    "10.1126/sciencead",  # Science News (非学术)
]

# 学术论文 DOI 前缀（白名单）
ACADEMIC_DOI_PREFIXES = [
    "10.1038/s41586",   # Nature main
    "10.1038/s41467",   # Nature Communications
    "10.1038/s41591",   # Nature Medicine
    "10.1038/s41589",   # Nature Immunology
    "10.1038/s41592",   # Nature Methods
    "10.1038/s41590",   # Nature Neuroscience
    "10.1038/s41586",   # Nature
    "10.1126/science.",  # Science (学术, 注意有个点)
    "10.1016/j.cell",   # Cell
    "10.1016/j.lancet", # Lancet
]


def _is_news_by_doi(doi: str) -> bool:
    """通过 DOI 前缀判断是否为新闻稿"""
    if not doi:
        return False
    doi_lower = doi.lower()
    for prefix in NEWS_DOI_PREFIXES:
        if doi_lower.startswith(prefix.lower()):
            return True
    return False


def _is_academic_by_doi(doi: str) -> bool:
    """通过 DOI 前缀判断是否为学术论文"""
    if not doi:
        return False
    doi_lower = doi.lower()
    for prefix in ACADEMIC_DOI_PREFIXES:
        if doi_lower.startswith(prefix.lower()):
            return True
    return False


def _normalize_journal_name(name: str) -> str:
    """标准化期刊名"""
    mapping = {
        "nature": "Nature",
        "science": "Science",
        "cell": "Cell",
        "the lancet": "The Lancet",
        "nejm": "The New England Journal of Medicine",
        "lancet": "The Lancet",
    }
    return mapping.get(name.lower(), name)


def search_crossref(
    journals: List[str] = None,
    query: str = "",
    year_from: int = 2020,
    max_results: int = 10,
) -> List[Dict]:
    """通过 CrossRef 搜索学术论文"""
    results = []

    for journal in (journals or []):
        jname = _normalize_journal_name(journal)
        params = {
            "filter": f"container-title:{jname},from-pub-date:{year_from}",
            "rows": max_results * 3,  # 多拿一些，过滤后可能不够
            "select": "DOI,title,author,published,container-title,is-referenced-by-count,type",
        }

        if query:
            params["query"] = query

        try:
            resp = requests.get(CROSSREF_API, params=params, timeout=20)
            if resp.status_code != 200:
                continue

            data = resp.json()
            for item in data.get("message", {}).get("items", []):
                doi = item.get("DOI", "")
                if not doi:
                    continue

                # 用 DOI 前缀过滤新闻稿
                if _is_news_by_doi(doi):
                    continue

                # 用 DOI 前缀确认是学术论文
                if not _is_academic_by_doi(doi):
                    continue

                authors = []
                for a in item.get("author", [])[:5]:
                    given = a.get("given", "")
                    family = a.get("family", "")
                    authors.append(f"{given} {family}".strip())

                pub_date = item.get("published", {})
                year = pub_date.get("date-parts", [[None]])[0][0]

                container = item.get("container-title", [""])
                venue = container[0] if container else jname

                results.append({
                    "paperId": doi,
                    "doi": doi,
                    "title": item.get("title", [""])[0] if item.get("title") else "",
                    "abstract": "",
                    "authors": authors,
                    "year": year,
                    "venue": venue,
                    "citationCount": item.get("is-referenced-by-count", 0),
                    "source": "crossref",
                    "type": "journal-article",
                })

                if len(results) >= max_results:
                    break
        except Exception:
            continue

    return results


def search_openalex(
    journals: List[str] = None,
    query: str = "",
    year_from: int = 2020,
    max_results: int = 10,
) -> List[Dict]:
    """通过 OpenAlex 搜索（期刊过滤）"""
    results = []

    for journal in (journals or []):
        jname = _normalize_journal_name(journal)

        search_parts = [jname]
        if query:
            search_parts.append(query)

        params = {
            "search": " ".join(search_parts),
            "filter": f"from_publication_date:{year_from},type:article",
            "per_page": max_results * 2,
        }

        try:
            resp = requests.get(OPENALEX_API, params=params, timeout=20)
            if resp.status_code != 200:
                continue

            data = resp.json()
            for item in data.get("results", []):
                doi = item.get("doi", "")
                if not doi:
                    continue

                # 用 DOI 前缀过滤
                if _is_news_by_doi(doi):
                    continue

                if not _is_academic_by_doi(doi):
                    continue

                authors = []
                for a in item.get("authorships", [])[:5]:
                    author = a.get("author", {})
                    name = author.get("display_name", "")
                    if name:
                        authors.append(name)

                year = item.get("publication_year")
                location = item.get("primary_location", {})
                venue = location.get("source", {}).get("display_name", jname) if location else jname

                counts = item.get("counts_by_year", [])
                citation_count = sum(c.get("cited_by_count", 0) for c in counts) if counts else 0

                results.append({
                    "paperId": doi,
                    "doi": doi,
                    "title": item.get("display_name", ""),
                    "abstract": "",
                    "authors": authors,
                    "year": year,
                    "venue": venue,
                    "citationCount": citation_count,
                    "source": "openalex",
                    "type": "article",
                })

                if len(results) >= max_results:
                    break
        except Exception:
            continue

    return results


def search_papers(
    journals: List[str] = None,
    query: str = "",
    year_from: int = 2020,
    max_results: int = 10,
    api_key: str = "",
) -> List[Dict]:
    """搜索学术论文"""
    results = []

    crossref_results = search_crossref(journals, query, year_from, max_results)
    results.extend(crossref_results)

    if len(results) < max_results:
        remaining = max_results - len(results)
        openalex_results = search_openalex(journals, query, year_from, remaining)
        existing_ids = {r["paperId"] for r in results}
        for r in openalex_results:
            if r["paperId"] not in existing_ids:
                results.append(r)

    results.sort(key=lambda x: x.get("year") or 0, reverse=True)
    return results[:max_results]


def get_paper_by_doi(doi: str) -> Optional[Dict]:
    """通过 DOI 获取论文详情"""
    try:
        resp = requests.get(f"{CROSSREF_API}/{doi}", timeout=15)
        if resp.status_code == 200:
            item = resp.json().get("message", {})
            authors = [
                f"{a.get('given', '')} {a.get('family', '')}".strip()
                for a in item.get("author", [])[:5]
            ]
            container = item.get("container-title", [""])
            return {
                "paperId": doi,
                "doi": doi,
                "title": item.get("title", [""])[0] if item.get("title") else "",
                "abstract": item.get("abstract", ""),
                "authors": authors,
                "year": item.get("published", {}).get("date-parts", [[None]])[0][0],
                "venue": container[0] if container else "",
                "citationCount": item.get("is-referenced-by-count", 0),
                "source": "crossref",
            }
    except Exception:
        pass

    return None


def get_pdf_url(doi: str) -> Optional[str]:
    """通过 DOI 获取 PDF 链接"""
    try:
        unpaywall_url = f"https://api.unpaywall.org/v2/{doi}?email=test@example.com"
        resp = requests.get(unpaywall_url, timeout=10)
        if resp.status_code == 200:
            data = resp.json()
            oa_locations = data.get("oa_locations", [])
            for loc in oa_locations:
                if loc.get("url_for_pdf"):
                    return loc["url_for_pdf"]
    except Exception:
        pass

    return None