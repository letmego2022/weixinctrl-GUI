"""
papers_hunter/core/pdf_loader.py - 论文 PDF 获取
从多个来源下载学术论文 PDF
"""
import os
import requests
from pathlib import Path
from typing import Optional, Tuple


def get_pdf_url_via_unpaywall(doi: str, email: str) -> Optional[str]:
    """通过 UnpayWall API 获取免费 PDF 链接"""
    try:
        url = f"https://api.unpaywall.org/v2/{doi}?email={email}"
        resp = requests.get(url, timeout=15)
        if resp.status_code == 200:
            data = resp.json()
            best = data.get("best_oa_location", {})
            if best and best.get("url_for_pdf"):
                return best["url_for_pdf"]
            # 遍历所有 oa_locations
            for loc in data.get("oa_locations", []):
                if loc.get("url_for_pdf"):
                    return loc["url_for_pdf"]
        elif resp.status_code == 422:
            pass  # email 无效
    except Exception:
        pass
    return None


def get_pdf_url(doi: str) -> Optional[str]:
    """根据 DOI 判断 PDF 下载地址（用于直接下载）"""
    doi_lower = doi.lower()

    if "10.1038/s41586" in doi_lower:
        suffix = doi.split("/", 1)[1]
        return f"https://www.nature.com/articles/{suffix}.pdf"
    elif "10.1126/science" in doi_lower:
        suffix = doi.split("/", 1)[1]
        return f"https://www.science.org/doi/pdf/{suffix}"
    elif "10.1016/j.cell" in doi_lower:
        suffix = doi.split("/", 1)[1]
        return f"https://www.cell.com/cell/pdf/{suffix}.pdf"

    return None


def download_pdf(
    doi: str,
    output_dir: Path,
    email: str = "researcher@example.com",
    timeout: int = 60,
) -> Tuple[bool, str]:
    """
    下载论文 PDF

    策略：
    1. 先尝试 UnpayWall（需要配置真实 email）
    2. 再尝试出版社直接链接

    Returns:
        (success, file_path or error_message)
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    safe_doi = doi.replace("/", "_").replace(":", "_")
    output_path = output_dir / f"{safe_doi}.pdf"

    # 已下载则跳过
    if output_path.exists() and output_path.stat().st_size > 10000:
        return True, str(output_path)

    pdf_url = None

    # 1. UnpayWall（需要真实 email）
    if "@" in email and "example" not in email:
        pdf_url = get_pdf_url_via_unpaywall(doi, email)

    # 2. 出版社直接链接
    if not pdf_url:
        pdf_url = get_pdf_url(doi)

    if not pdf_url:
        return False, f"无法获取 PDF URL: {doi}"

    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Accept": "application/pdf,*/*",
        }
        resp = requests.get(pdf_url, headers=headers, timeout=timeout, stream=True)

        if resp.status_code == 200:
            content = resp.content
            if len(content) > 10000:
                output_path.write_bytes(content)
                return True, str(output_path)
            else:
                return False, f"文件太小非 PDF: {len(content)} bytes"
        else:
            return False, f"HTTP {resp.status_code}"
    except Exception as e:
        return False, str(e)


def extract_pdf_text(pdf_path: str) -> str:
    """从 PDF 提取文本"""
    try:
        import fitz  # PyMuPDF
    except ImportError:
        return ""

    doc = fitz.open(pdf_path)
    parts = []

    for page_num in range(len(doc)):
        page = doc[page_num]
        text = page.get_text()
        if text.strip():
            parts.append(f"=== 第 {page_num+1} 页 ===\n{text}")

    return "\n\n".join(parts)


def pdf_to_images(pdf_path: str, dpi: int = 150) -> list:
    """将 PDF 每页转为图片"""
    try:
        import fitz
    except ImportError:
        return []

    doc = fitz.open(pdf_path)
    page_paths = []
    output_dir = Path(pdf_path).parent
    base_name = Path(pdf_path).stem

    for page_num in range(len(doc)):
        page = doc[page_num]
        mat = fitz.Matrix(dpi/72, dpi/72)
        pix = page.get_pixmap(matrix=mat)
        page_path = output_dir / f"{base_name}_p{page_num+1}.png"
        pix.save(str(page_path))
        page_paths.append(str(page_path))

    return page_paths