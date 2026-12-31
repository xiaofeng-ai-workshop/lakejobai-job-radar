"""附件简历与职位描述附件：白名单校验、本地存储、纯文本解析。

- 支持 PDF / DOCX / TXT；原文件存 `.boss_profile/resumes/`，数据库只存路径与解析文本；
- 解析依赖（pypdf / python-docx）缺失时明确报错，不静默降级；
- 路径一律由本文件位置相对派生，不写绝对路径。
"""

import hashlib
import io
import uuid
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ATTACHMENT_DIR = ROOT / ".boss_profile" / "resumes"
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 单文件 5MB 上限
ALLOWED_EXTS = (".pdf", ".docx", ".txt")
SIDES = ("resume", "jd")


class AttachmentError(ValueError):
    """附件校验/解析失败（消息可直接回给用户）。"""


def text_hash(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def _extract_pdf(data: bytes) -> str:
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError as exc:  # pragma: no cover - 依赖缺失分支
        raise AttachmentError("缺少 PDF 解析依赖 pypdf，请先安装（pip install pypdf）或改用文本粘贴") from exc
    reader = PdfReader(io.BytesIO(data))
    parts = [(page.extract_text() or "").strip() for page in reader.pages]
    return "\n".join(p for p in parts if p)


def _extract_docx(data: bytes) -> str:
    try:
        import docx  # type: ignore
    except ImportError as exc:  # pragma: no cover - 依赖缺失分支
        raise AttachmentError("缺少 DOCX 解析依赖 python-docx，请先安装（pip install python-docx）或改用文本粘贴") from exc
    document = docx.Document(io.BytesIO(data))
    parts = [p.text.strip() for p in document.paragraphs if p.text and p.text.strip()]
    for table in document.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text and c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts)


def _extract_txt(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gbk"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="ignore")


def extract_text(ext: str, data: bytes) -> str:
    ext = (ext or "").lower()
    try:
        if ext == ".pdf":
            text = _extract_pdf(data)
        elif ext == ".docx":
            text = _extract_docx(data)
        elif ext == ".txt":
            text = _extract_txt(data)
        else:
            raise AttachmentError(f"不支持的附件类型: {ext or '未知'}（仅支持 PDF / DOCX / TXT）")
    except AttachmentError:
        raise
    except Exception as exc:
        raise AttachmentError(f"附件解析失败（文件可能损坏或加密）: {str(exc)[:120]}") from exc
    text = (text or "").strip()
    if not text:
        raise AttachmentError("附件未解析出任何文本（可能是扫描件或空文件），请改用文本粘贴")
    return text


def save_attachment(side: str, filename: str, data: bytes) -> dict:
    """校验并保存附件，返回 {file_path, file_type, text, text_hash, original_name}。

    file_path 存相对仓库根的子路径（`.boss_profile/resumes/...`），不落绝对路径。
    """
    if side not in SIDES:
        raise AttachmentError("side 只能是 resume 或 jd")
    original = Path(filename or "").name
    if not original:
        raise AttachmentError("缺少文件名")
    ext = Path(original).suffix.lower()
    if ext not in ALLOWED_EXTS:
        raise AttachmentError(f"不支持的附件类型: {ext or '未知'}（仅支持 PDF / DOCX / TXT）")
    if not data:
        raise AttachmentError("上传内容为空")
    if len(data) > MAX_UPLOAD_BYTES:
        raise AttachmentError(f"附件过大（上限 {MAX_UPLOAD_BYTES // (1024 * 1024)}MB）")

    text = extract_text(ext, data)

    ATTACHMENT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    stored_name = f"{side}_{stamp}_{uuid.uuid4().hex[:8]}{ext}"
    target = ATTACHMENT_DIR / stored_name
    target.write_bytes(data)
    rel_path = f".boss_profile/resumes/{stored_name}"
    return {
        "file_path": rel_path,
        "file_type": ext.lstrip("."),
        "text": text,
        "text_hash": text_hash(text),
        "original_name": original,
    }


def resolve_attachment(rel_path: str) -> Path:
    """把库里的相对路径解析成绝对路径（仅限附件目录内）。"""
    p = (ROOT / (rel_path or "")).resolve()
    base = ATTACHMENT_DIR.resolve()
    if base not in p.parents and p != base:
        raise AttachmentError("非法附件路径")
    return p
