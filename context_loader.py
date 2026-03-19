"""
Context Loader
==============
Đọc source code từ project thực tế, tóm tắt và chuẩn bị context cho AI Team.
"""

import os
import json
from pathlib import Path
from dotenv import load_dotenv

# Nạp .env từ cùng thư mục với script này
load_dotenv(Path(__file__).parent / ".env")

# ─────────────────────────────────────────
# CẤU HÌNH — Đặt PROJECT_PATH trong .env
# ─────────────────────────────────────────

# Đọc từ biến môi trường PROJECT_PATH trong .env
# Fallback về thư mục hiện tại nếu không set
_raw_path = os.getenv("PROJECT_PATH", ".")
PROJECT_PATH = Path(_raw_path)

# Các thư mục/file KHÔNG đọc (quá lớn hoặc không cần thiết)
IGNORE_DIRS = {
    "node_modules", ".git", "__pycache__", ".venv", "venv",
    "dist", "build", ".next", ".nuxt", "coverage", ".pytest_cache",
    "amplify", ".amplify", "public", "static", "assets",
    "migrations", ".cache", "tmp", "logs", "output"
}

IGNORE_EXTENSIONS = {
    ".png", ".jpg", ".jpeg", ".gif", ".svg", ".ico", ".webp",
    ".pdf", ".zip", ".tar", ".gz", ".exe", ".dll", ".so",
    ".lock", ".log", ".map", ".min.js", ".min.css",
    ".pyc", ".pyo", ".db", ".sqlite", ".sqlite3"
}

# Chỉ đọc các file có extension này
READ_EXTENSIONS = {
    # Code
    ".py", ".js", ".ts", ".jsx", ".tsx", ".vue",
    ".java", ".go", ".rs", ".rb", ".php", ".cs", ".cpp",
    # Config
    ".json", ".yaml", ".yml", ".toml", ".env.example",
    # Docs
    ".md", ".txt", ".rst",
    # Web
    ".html", ".css", ".scss",
    # DB / API
    ".sql", ".graphql", ".proto",
    # Shell
    ".sh", ".bash", ".zsh", ".ps1",
    # Docker
    "Dockerfile", ".dockerfile",
}

MAX_FILE_SIZE_KB = 100   # Bỏ qua file > 100KB
MAX_TOTAL_CHARS  = 80000 # Giới hạn tổng context gửi cho AI (~20K tokens)

# ─────────────────────────────────────────
# CORE: ĐỌC PROJECT
# ─────────────────────────────────────────

def should_read(path: Path) -> bool:
    """Kiểm tra có nên đọc file này không."""
    # Bỏ qua thư mục ignore
    for part in path.parts:
        if part in IGNORE_DIRS or part.startswith("."):
            # Cho phép .env.example
            if path.name == ".env.example":
                return True
            if part.startswith(".") and part not in IGNORE_DIRS:
                continue
            if part in IGNORE_DIRS:
                return False

    # Kiểm tra extension
    suffix = path.suffix.lower()
    name   = path.name

    if name in {"Dockerfile", "Makefile", "docker-compose.yml", "docker-compose.yaml"}:
        return True
    if suffix in IGNORE_EXTENSIONS:
        return False
    if suffix in READ_EXTENSIONS:
        return True
    return False


def read_project(project_path: Path) -> dict:
    """
    Đọc toàn bộ project, trả về dict:
    {
      "structure": "cây thư mục dạng text",
      "files": { "relative/path": "content" },
      "summary": { "total_files": N, "languages": [...] }
    }
    """
    if not project_path.exists():
        raise FileNotFoundError(f"Không tìm thấy project: {project_path}")

    files = {}
    skipped = []
    total_chars = 0

    # Đọc files
    for file_path in sorted(project_path.rglob("*")):
        if not file_path.is_file():
            continue
        if not should_read(file_path):
            continue

        # Kiểm tra size
        size_kb = file_path.stat().st_size / 1024
        if size_kb > MAX_FILE_SIZE_KB:
            skipped.append(str(file_path.relative_to(project_path)))
            continue

        # Đọc content
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
            rel_path = str(file_path.relative_to(project_path))

            if total_chars + len(content) > MAX_TOTAL_CHARS:
                skipped.append(rel_path + " (context limit)")
                continue

            files[rel_path] = content
            total_chars += len(content)
        except Exception as e:
            skipped.append(f"{file_path.name} (error: {e})")

    # Tạo cây thư mục
    structure = build_tree(project_path)

    # Phân tích languages
    lang_count = {}
    for path in files:
        ext = Path(path).suffix.lower() or Path(path).name
        lang_count[ext] = lang_count.get(ext, 0) + 1

    return {
        "project_path": str(project_path),
        "structure":    structure,
        "files":        files,
        "summary": {
            "total_files":    len(files),
            "total_chars":    total_chars,
            "skipped_files":  skipped,
            "languages":      dict(sorted(lang_count.items(), key=lambda x: -x[1])),
        }
    }


def build_tree(path: Path, prefix: str = "", max_depth: int = 4, depth: int = 0) -> str:
    """Tạo cây thư mục dạng text."""
    if depth > max_depth:
        return ""

    lines = []
    try:
        items = sorted(path.iterdir(), key=lambda x: (x.is_file(), x.name))
    except PermissionError:
        return ""

    for i, item in enumerate(items):
        if item.name in IGNORE_DIRS or (item.name.startswith(".") and item.name not in {".env.example", ".github"}):
            continue

        is_last   = i == len(items) - 1
        connector = "└── " if is_last else "├── "
        lines.append(f"{prefix}{connector}{item.name}")

        if item.is_dir() and depth < max_depth:
            extension = "    " if is_last else "│   "
            subtree = build_tree(item, prefix + extension, max_depth, depth + 1)
            if subtree:
                lines.append(subtree)

    return "\n".join(lines)


def format_context_for_ai(project_data: dict, max_chars: int = MAX_TOTAL_CHARS) -> str:
    """
    Format context để đưa vào system prompt của AI agents.
    Ưu tiên: package.json/requirements.txt → config → source chính → tests
    """
    PRIORITY_FILES = [
        "package.json", "requirements.txt", "pyproject.toml", "go.mod",
        "docker-compose.yml", "Dockerfile", ".env.example",
        "README.md", "readme.md",
    ]

    lines = [
        "## PROJECT CONTEXT",
        f"Path: {project_data['project_path']}",
        "",
        "### Directory Structure",
        "```",
        project_data["structure"][:3000],  # giới hạn tree
        "```",
        "",
        f"### Stats: {project_data['summary']['total_files']} files | "
        f"Languages: {', '.join(list(project_data['summary']['languages'].keys())[:8])}",
        "",
        "### Source Files",
    ]

    files = project_data["files"]
    used_chars = sum(len(l) for l in lines)

    # Ưu tiên file quan trọng trước
    ordered_paths = []
    for pf in PRIORITY_FILES:
        if pf in files:
            ordered_paths.append(pf)
    for p in files:
        if p not in ordered_paths:
            ordered_paths.append(p)

    for rel_path in ordered_paths:
        content = files[rel_path]
        block = f"\n#### {rel_path}\n```\n{content}\n```"

        if used_chars + len(block) > max_chars:
            lines.append(f"\n#### {rel_path}\n[truncated — file too large for context]")
            break

        lines.append(block)
        used_chars += len(block)

    return "\n".join(lines)


# ─────────────────────────────────────────
# CACHE — Tránh đọc lại mỗi lần chạy
# ─────────────────────────────────────────

CACHE_FILE = Path("output/.project_context_cache.json")

def load_context(project_path: Path = PROJECT_PATH, force_reload: bool = False) -> str:
    """Load context, có cache để chạy nhanh hơn."""
    CACHE_FILE.parent.mkdir(exist_ok=True)

    # Kiểm tra cache còn mới không (dưới 10 phút)
    if not force_reload and CACHE_FILE.exists():
        cache_age = (Path(CACHE_FILE).stat().st_mtime)
        import time
        if time.time() - cache_age < 600:  # 10 phút
            try:
                cached = json.loads(CACHE_FILE.read_text(encoding="utf-8"))
                if cached.get("project_path") == str(project_path):
                    print(f"   📦 Dùng context cache (< 10 phút cũ)")
                    return cached["context_text"]
            except Exception:
                pass

    # Đọc mới
    print(f"   📂 Đang đọc project: {project_path}")
    data = read_project(project_path)

    print(f"   ✅ Đọc xong: {data['summary']['total_files']} files, "
          f"{data['summary']['total_chars']:,} chars")

    if data["summary"]["skipped_files"]:
        print(f"   ⚠️  Bỏ qua {len(data['summary']['skipped_files'])} files (quá lớn / ignored)")

    context_text = format_context_for_ai(data)

    # Lưu cache
    CACHE_FILE.write_text(
        json.dumps({"project_path": str(project_path), "context_text": context_text},
                   ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    return context_text


if __name__ == "__main__":
    # Test chạy độc lập
    ctx = load_context(force_reload=True)
    print(f"\n--- Context preview (500 chars) ---\n{ctx[:500]}\n...")
    print(f"\nTotal context: {len(ctx):,} chars")
