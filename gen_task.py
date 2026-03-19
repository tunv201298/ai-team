"""
gen_task.py — AI Team Boilerplate Task Generator
=================================================
Paste nội dung ticket (Backlog/Notion/JIRA/v.v.)
→ AI phân tích → sinh task.txt chuẩn
→ Mở VS Code để review → Xác nhận

Cách dùng:
  python gen_task.py                  # Dán ticket interactive
  python gen_task.py --ticket file    # Đọc ticket từ file
"""

import argparse
import os
import sys
import asyncio
from pathlib import Path
from datetime import datetime

from dotenv import load_dotenv

SCRIPT_DIR = Path(__file__).parent
load_dotenv(SCRIPT_DIR / ".env")

sys.path.insert(0, str(SCRIPT_DIR))
from llm_client import call_llm, get_model_chain

TASK_FILE   = SCRIPT_DIR / "task.txt"
MODEL_CHAIN = get_model_chain()   # list models, auto-fallback khi hết quota

# ─────────────────────────────────────────
# COLORS
# ─────────────────────────────────────────
class C:
    RESET  = "\033[0m";  BOLD   = "\033[1m"
    PURPLE = "\033[95m"; CYAN   = "\033[96m"
    GREEN  = "\033[92m"; YELLOW = "\033[93m"
    GRAY   = "\033[90m"; WHITE  = "\033[97m"
    RED    = "\033[91m"

def log(msg, color=C.WHITE):
    print(f"{color}{msg}{C.RESET}", flush=True)

def header(msg):
    print(f"\n{C.BOLD}{C.PURPLE}{'='*55}{C.RESET}")
    print(f"{C.BOLD}{C.PURPLE}  {msg}{C.RESET}")
    print(f"{C.BOLD}{C.PURPLE}{'='*55}{C.RESET}\n", flush=True)

# ─────────────────────────────────────────
# SYSTEM PROMPT
# ─────────────────────────────────────────
GENERATOR_SYSTEM = """You are a Technical Project Manager who analyzes tickets 
and converts them into structured task prompts for an AI Dev Team.

You work neutrally with ANY technology stack based on what the ticket indicates.

Task:
Receive ticket content (any language: English, Japanese, Vietnamese, mixed) →
Generate task.txt in EXACTLY this format (do not add any markdown block wrapper like ```txt around it, output raw text):

# [TICKET_ID] Ticket title (English)
# Branch: feature/TICKET_ID or fix/TICKET_ID
# Generated: DATETIME
# Size: Small | Medium | Large
# Scope: Frontend | Backend | Infrastructure | Mixed

## Background
[Clear summary of why this task is needed, 2-3 sentences]
Ticket: TICKET_ID

## Technical Requirements
[Specific list of technical instructions]
- What needs to change / add / remove
- Potentially affected files (if known)
- Constraints, rules, edge cases

## Packages & Dependencies
[Only if dependency changes are needed]
- Add: ...
- Remove: ...

## Expected Output
[What AI Team needs to produce]
- Files to create/modify: ...
- Test coverage requirements: ...

## OUT OF SCOPE
[Clear scope boundaries]
- Do NOT modify ...
- Do NOT change ...

---
# TASK_ANALYSIS (read by AI Team pipeline)
Size_estimate: [Small=<2h | Medium=2-8h | Large=>8h]
Recommended_devs: [1-5]
Critical_security_check: [Yes/No]
Affected_layers: [frontend | backend | aws | ci-cd | all]
Notes: [Special considerations for the AI Pipeline]"""

# ─────────────────────────────────────────
# HELPER READ TICKET
# ─────────────────────────────────────────
def read_ticket_interactive() -> str:
    log(f"{C.CYAN}Paste nội dung ticket vào đây.", C.CYAN)
    log(f"{C.GRAY}(Kết thúc bằng dòng chỉ có '---' hoặc Ctrl+Z / Ctrl+D){C.RESET}")
    log(f"{C.GRAY}Hỗ trợ: Tiếng Việt, Anh, Nhật, JSON, Markdown, email...{C.RESET}\n")

    lines = []
    try:
        while True:
            line = input()
            if line.strip() == "---":
                break
            lines.append(line)
    except EOFError:
        pass

    return "\n".join(lines).strip()

def read_ticket_from_file(filepath: str) -> str:
    p = Path(filepath)
    if not p.exists():
        log(f"Không tìm thấy file: {filepath}", C.RED)
        sys.exit(1)
    return p.read_text(encoding="utf-8").strip()

# ─────────────────────────────────────────
# API CALL
# ─────────────────────────────────────────
async def generate_task(ticket_content: str) -> str:
    prompt = (
        f"Phân tích ticket sau:\n\n=== TICKET ===\n{ticket_content}\n=== END TICKET ===\n\n"
        f"Sinh file task.txt theo format yêu cầu. Thay string DATETIME bằng: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"
    )
    
    chain_str = " → ".join(MODEL_CHAIN)
    log(f"AI đang phân tích ticket... | Model chain: {chain_str}", C.YELLOW)
    
    result, model_used = await call_llm(
        model_chain=MODEL_CHAIN,
        system_prompt=GENERATOR_SYSTEM,
        user_prompt=prompt,
        temperature=0.3,
        max_tokens=2048,
        label="gen-task",
    )
    result = result.strip()
    # Xoá markdown wrapper nếu AI bao trong ```
    if result.startswith("```"):
        lines = result.splitlines()
        if lines[-1].strip() == "```":
            result = "\n".join(lines[1:-1])
    log(f"OK: task.txt được sinh bởi {model_used}", C.GREEN)
    return result

# ─────────────────────────────────────────
# REVIEW & CONFIRM
# ─────────────────────────────────────────
def show_preview(task_content: str):
    print(f"\n{C.BOLD}{C.GREEN}{'='*55}{C.RESET}")
    print(f"{C.BOLD}{C.GREEN}  task.txt đã được sinh:{C.RESET}")
    print(f"{C.BOLD}{C.GREEN}{'='*55}{C.RESET}\n")

    lines = task_content.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("##"):
            print(f"{C.CYAN}{line}{C.RESET}")
        elif line.startswith("#"):
            print(f"{C.PURPLE}{line}{C.RESET}")
        elif line.startswith("-"):
            print(f"{C.GRAY}  {line}{C.RESET}")
        else:
            print(f"{C.WHITE}{line}{C.RESET}")

        if i == 39 and len(lines) > 40:
            print(f"\n{C.GRAY}... (+{len(lines)-40} dòng nữa){C.RESET}")
            break

    print(f"\n{C.GRAY}{'='*55}{C.RESET}")
    print(f"{C.GRAY}Total: {len(lines)} dòng, {len(task_content)} ký tự{C.RESET}\n")

def confirm_and_edit(task_content: str) -> tuple[str, bool]:
    while True:
        print(f"{C.CYAN}Bạn muốn làm gì với task.txt này?{C.RESET}")
        print(f"  {C.GREEN}[Enter]{C.RESET} Lưu và mở VS Code để review")
        print(f"  {C.YELLOW}[r]{C.RESET}     Chạy pipeline ngay lập tức")
        print(f"  {C.YELLOW}[e]{C.RESET}     Thêm chú thích/hướng dẫn vào cuối")
        print(f"  {C.YELLOW}[n]{C.RESET}     Hủy bỏ, không lưu")
        print()

        choice = input(f"{C.CYAN}>{C.RESET} ").strip().lower()

        if choice == "":
            return task_content, False
        elif choice == "r":
            return task_content, True
        elif choice == "e":
            print(f"\n{C.YELLOW}Nhập nội dung cần THÊM vào cuối task.txt{C.RESET}")
            print(f"{C.GRAY}(Kết thúc bằng dòng '---'){C.RESET}\n")
            extra_lines = []
            try:
                while True:
                    line = input()
                    if line.strip() == "---":
                        break
                    extra_lines.append(line)
            except EOFError:
                pass
            extra = "\n".join(extra_lines).strip()
            if extra:
                task_content = task_content + "\n\n# BỔ SUNG TỪ NGƯỜI DÙNG\n" + extra
            show_preview(task_content)
        elif choice == "n":
            log("Đã hủy task.txt.", C.GRAY)
            return "", False
        else:
            log("Nhấn Enter, r, e, hoăc n", C.GRAY)

# ─────────────────────────────────────────
# MAIN execution
# ─────────────────────────────────────────
async def main(ticket_source: str | None = None):
    header("Task Generator — Boilerplate AI Team")

    if ticket_source:
        log(f"Đọc ticket file: {ticket_source}", C.CYAN)
        ticket = read_ticket_from_file(ticket_source)
    else:
        ticket = read_ticket_interactive()

    if not ticket:
        log("Ticket trống, thoát...", C.YELLOW)
        sys.exit(0)
    log(f"\nĐã đọc {len(ticket)} ký tự ticket.", C.GREEN)

    generated = await generate_task(ticket)
    log("Tạo file task.txt thành công!", C.GREEN)

    show_preview(generated)
    final_content, run_now = confirm_and_edit(generated)
    if not final_content:
        sys.exit(0)

    # Backup cũ
    if TASK_FILE.exists():
        old_content = TASK_FILE.read_text(encoding="utf-8").strip()
        if old_content and not old_content.startswith("# [TICKET_ID]"):
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            backup = TASK_FILE.parent / f"task_backup_{ts}.txt"
            TASK_FILE.rename(backup)
            log(f"Backup file cũ → {backup.name}", C.GRAY)

    TASK_FILE.write_text(final_content, encoding="utf-8")
    log(f"\nĐã lưu task mới tại: {TASK_FILE}", C.GREEN)

    if run_now:
        log("\nChuyển sang chạy pipeline...", C.CYAN)
        os.system(f'ai-team')
    else:
        log("\nMở file trong VS Code để kiểm tra...", C.CYAN)
        os.system(f'code "{TASK_FILE}"')
        print()
        log("Sau khi review xong, chạy:", C.WHITE)
        log("  ai-team", C.CYAN)

def parse_args():
    p = argparse.ArgumentParser(
        prog="ai-gen",
        description="Sinh task.txt chuẩn từ ticket/user story",
        epilog="""
Ví dụ:
  ai-gen                        # dán ticket interactive
  ai-gen --ticket jira.md       # đọc từ file
  ai-gen --models gemini-2.5-pro,claude-3-5-sonnet-20241022
"""
    )
    p.add_argument("--ticket", type=str, help="Path đến file chứa nội dung ticket")
    p.add_argument("--models", type=str, help="Override model chain (phân cách bằng dấu phẩy)")
    return p.parse_args()


async def _main(args):
    global MODEL_CHAIN
    if args.models:
        MODEL_CHAIN = [m.strip() for m in args.models.split(",") if m.strip()]
    await main(ticket_source=args.ticket)


def main_cli():
    """Entry point cho lệnh `ai-gen` (pyproject.toml)."""
    args = parse_args()
    asyncio.run(_main(args))


if __name__ == "__main__":
    main_cli()
