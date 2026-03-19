"""
AI Dev Team Pipeline Boilerplate
=================================
Pipeline orchestrator utilizing Anthropic Claude and custom roles (roles.py).
Takes tasks from task.txt or gen_task.py, and runs through 4 standard stages:
  Stage 1 (Sequential) : PM
  Stage 2 (Parallel)   : Dev (Frontend/Backend/etc) + Security ...
  Stage 3 (Sequential) : Tech Lead
  Stage 4 (Parallel)   : QA + Documenter

Usage:
  1. Write task in task.txt (or use `python gen_task.py`)
  2. Run `python team_pipeline.py`
"""

import argparse
import asyncio
import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

SCRIPT_DIR = Path(__file__).parent
load_dotenv(SCRIPT_DIR / ".env")

sys.path.insert(0, str(SCRIPT_DIR))
from llm_client import call_llm
from context_loader import load_context, PROJECT_PATH
from roles import (
    ROLES, PIPELINE_STAGES, make_system, get_role,
    STAGE_PLAN, STAGE_PARALLEL, STAGE_REVIEW, STAGE_FINALIZE,
)

# ─────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────
from llm_client import get_model_chain

MODEL_CHAIN = get_model_chain()    # danh sách models theo thứ tự fallback
MAX_TOKENS  = 4096
OUTPUT_DIR  = SCRIPT_DIR / "output"
TASK_FILE   = SCRIPT_DIR / "task.txt"
OUTPUT_DIR.mkdir(exist_ok=True)

# ─────────────────────────────────────────
# COLORS
# ─────────────────────────────────────────
class C:
    RESET  = "\033[0m";  BOLD   = "\033[1m"
    PURPLE = "\033[95m"; CYAN   = "\033[96m"
    GREEN  = "\033[92m"; YELLOW = "\033[93m"
    RED    = "\033[91m"; GRAY   = "\033[90m"
    WHITE  = "\033[97m"

def log(msg, color=C.WHITE):
    ts = datetime.now().strftime("%H:%M:%S")
    print(f"{C.GRAY}[{ts}]{C.RESET} {color}{msg}{C.RESET}", flush=True)

def header(msg):
    print(f"\n{C.BOLD}{C.PURPLE}{'='*60}{C.RESET}")
    print(f"{C.BOLD}{C.PURPLE}  {msg}{C.RESET}")
    print(f"{C.BOLD}{C.PURPLE}{'='*60}{C.RESET}\n", flush=True)

def section(stage_name: str, desc: str, roles: list[str]):
    role_names = " + ".join(
        f"{ROLES[r].emoji}{ROLES[r].name}" for r in roles if r in ROLES
    )
    print(f"\n{C.BOLD}{C.CYAN}── {stage_name}: {desc}{C.RESET}", flush=True)
    print(f"{C.GRAY}   Roles: {role_names}{C.RESET}\n", flush=True)

def show_model_chain():
    """Hiển thị model chain hiện tại."""
    chain_str = " → ".join(MODEL_CHAIN)
    print(f"{C.GRAY}Model chain: {C.CYAN}{chain_str}{C.RESET}")
    print(f"{C.GRAY}(Tự động fallback sang model tiếp theo nếu hết quota){C.RESET}\n")


# ─────────────────────────────────────────
# READ TASK FROM FILE
# ─────────────────────────────────────────
def read_task_file(task_file: Path) -> str:
    if not task_file.exists():
        template = "# Viết task của bạn vào file này\n# Hoặc dùng python gen_task.py để tạo từ ticket\n\nTask:\n"
        task_file.write_text(template, encoding="utf-8")
        return ""
    lines   = task_file.read_text(encoding="utf-8").splitlines()
    content = "\n".join(l for l in lines if not l.strip().startswith("#")).strip()
    return content

def preview_task(task: str):
    lines = task.splitlines()
    log(f"Task Lines: {len(lines)}, Length: {len(task)} chars", C.CYAN)
    for line in lines[:5]:
        log(f"  {line[:75]}{'...' if len(line)>75 else ''}", C.GRAY)
    if len(lines) > 5:
        log(f"  ... (+{len(lines)-5} dòng)", C.GRAY)

# ─────────────────────────────────────────
# CORE: CALL LLM API (với model chain fallback)
# ─────────────────────────────────────────
async def call_role(role_id: str, system_prompt: str, user_prompt: str) -> str:
    role = get_role(role_id)
    result, model_used = await call_llm(
        model_chain=MODEL_CHAIN,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.4,
        max_tokens=MAX_TOKENS,
        label=role.name,
    )
    return result

def save(filename: str, content: str) -> Path:
    path = OUTPUT_DIR / filename
    path.write_text(content, encoding="utf-8")
    log(f"  Saved: output/{filename}", C.GRAY)
    return path


# ─────────────────────────────────────────
# RUN SINGLE ROLE
# ─────────────────────────────────────────
async def run_role(
    role_id:     str,
    task:        str,
    ctx:         str,
    project_name:str,
    extra:       str = "",   
    delay:       float = 0,
) -> tuple[str, str]:
    """Chạy 1 role, trả về (role_id, output)."""
    role   = get_role(role_id)
    system = make_system(role_id, ctx, project_name)

    await asyncio.sleep(delay)
    log(f"  {role.emoji} {role.name} bắt đầu...", C.YELLOW)

    user_prompt = f"=== TASK CHÍNH ===\n{task}"
    if extra:
        user_prompt += f"\n\n=== NGỮ CẢNH TỪ CÁC BƯỚC TRƯỚC ===\n{extra}"

    output = await call_role(role_id, system, user_prompt)
    save(role.output_file, output)
    log(f"  {role.emoji} {role.name} XONG", C.GREEN)
    return role_id, output


# ─────────────────────────────────────────
# MAIN PIPELINE 
# ─────────────────────────────────────────
async def run_pipeline(task: str, project_path: Path):
    start        = time.time()
    project_name = project_path.name
    outputs: dict[str, str] = {}

    header(f"AI TEAM ORCHESTRATOR  x  {project_name}")
    log(f"Project : {project_path}", C.CYAN)
    show_model_chain()

    all_roles = STAGE_PLAN + STAGE_PARALLEL + STAGE_REVIEW + STAGE_FINALIZE
    log(f"Pipeline: {len(all_roles)} agents tham gia\n", C.GRAY)
    for rid in all_roles:
        r = ROLES[rid]
        log(f"  {r.emoji} {r.name:<22} → output/{r.output_file}", C.GRAY)
    print()

    preview_task(task)

    # ĐỌC CONTEXT
    log("\nĐang load project context...", C.CYAN)
    try:
        ctx = load_context(project_path)
        log(f"OK: {len(ctx):,} chars loaded", C.GREEN)
    except Exception as e:
        log(f"Lỗi đọc context: {e}", C.RED)
        sys.exit(1)

    # ─── STAGE 1: PM ────────────────────────
    section("Stage 1", "PM lên kế hoạch", STAGE_PLAN)
    _, pm_out = await run_role("pm", task, ctx, project_name)
    outputs["pm"] = pm_out

    subtasks = []
    notes = ""
    try:
        clean = re.sub(r"```(?:json)?|```", "", pm_out).strip()
        start_idx = clean.find('{')
        end_idx = clean.rfind('}')
        if start_idx != -1 and end_idx != -1:
            clean = clean[start_idx:end_idx+1]
        
        parsed = json.loads(clean)
        subtasks = parsed.get("subtasks", [])
        affected = parsed.get("affected_files", [])
        notes    = parsed.get("notes", "")
        log(f"  PM: {len(subtasks)} subtasks, {len(affected)} file bị ảnh hưởng", C.GREEN)
    except Exception as e:
        log(f"  PM: PM output không đúng chuẩn JSON ({str(e)}). Phân rã thất bại.", C.YELLOW)

    pm_summary = f"PM Plan:\n{pm_out}\nNotes: {notes}"

    # ─── STAGE 2: PARALLEL ──────────────────
    section("Stage 2", "Parallel Dev & Code Review", STAGE_PARALLEL)
    
    # Delay nhẹ để khỏi hit rate limit liên tục
    parallel_tasks = [
        run_role(rid, task, ctx, project_name, extra=pm_summary, delay=i * 5)
        for i, rid in enumerate(STAGE_PARALLEL)
    ]
    results = await asyncio.gather(*parallel_tasks, return_exceptions=True)

    for res in results:
        if isinstance(res, Exception):
            log(f"  LỖI KHI CHẠY AGENT: {res}", C.RED)
        else:
            role_id, output = res
            outputs[role_id] = output

    # ─── STAGE 3: TECH LEAD ─────────────────
    section("Stage 3", "Tech Lead tổng hợp & review", STAGE_REVIEW)

    stage2_combined = "\n\n".join([
        f"{'='*50}\n{ROLES[rid].emoji} {ROLES[rid].name.upper()}\n{'='*50}\n{outputs.get(rid,'(Không có dữ liệu)')}"
        for rid in STAGE_PARALLEL if rid in outputs
    ])

    _, lead_out = await run_role(
        "tech_lead", task, ctx, project_name,
        extra=f"{pm_summary}\n\n=== KẾT QUẢ DEV/SEC TỪ STAGE 2 ===\n{stage2_combined}"
    )
    outputs["tech_lead"] = lead_out

    verdict = "REQUEST CHANGES ⚠️" if "request changes" in lead_out.lower() or "reject" in lead_out.lower() else "APPROVED ✅"
    log(f"  Tech Lead verdict: {verdict}", C.YELLOW if "⚠️" in verdict else C.GREEN)

    # ─── STAGE 4: QA + DOCUMENTER ───────────
    section("Stage 4", "QA Test Plan + Documentation", STAGE_FINALIZE)

    finalize_tasks = [
        run_role(
            rid, task, ctx, project_name,
            extra=f"{pm_summary}\n\n=== Tech Lead Review ===\n{lead_out}",
            delay=i * 5
        )
        for i, rid in enumerate(STAGE_FINALIZE)
    ]
    results4 = await asyncio.gather(*finalize_tasks, return_exceptions=True)
    for res in results4:
        if isinstance(res, Exception):
            log(f"  LỖI KHI CHẠY AGENT: {res}", C.RED)
        else:
            role_id, output = res
            outputs[role_id] = output

    # ─── TỔNG HỢP LOG ───────────────────────
    ts      = datetime.now().strftime("%Y%m%d_%H%M%S")
    elapsed = time.time() - start

    summary_sections = []
    for stage_id, role_ids, stage_desc in PIPELINE_STAGES:
        summary_sections.append(f"\n## {stage_desc}")
        for rid in role_ids:
            if rid in outputs:
                r = ROLES[rid]
                summary_sections.append(
                    f"\n### {r.emoji} {r.name}\n{outputs[rid]}"
                )

    full_summary = f"""# AI Team Execution Summary — {project_name}
Date      : {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
Model     : {MODEL}
Duration  : {elapsed:.1f}s
Verdict   : {verdict}

## Original Task
{task}

{"".join(summary_sections)}
"""
    save(f"pipeline_summary_{ts}.md", full_summary)

    header(f"HOÀN THÀNH trong {elapsed:.1f}s  |  {verdict}")
    log("Tất cả output file:", C.GREEN)
    for rid in all_roles:
        r = ROLES[rid]
        exists = (OUTPUT_DIR / r.output_file).exists()
        log(f"  [{'OK' if exists else 'ERR'}] output/{r.output_file}", C.GRAY if exists else C.YELLOW)

    log(f"  [OK] output/pipeline_summary_{ts}.md", C.CYAN)
    log(f"\nMở kết quả trong VS Code: code output/", C.WHITE)


# ─────────────────────────────────────────
# ENTRY POINT
# ─────────────────────────────────────────
def parse_args():
    p = argparse.ArgumentParser(
        prog="ai-team",
        description="AI Dev Team Orchestrator",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Ví dụ:
  ai-team                              # dùng PROJECT_PATH và model từ .env
  ai-team --project /path/to/project   # chỉ định project thủ công
  ai-team --task-file issue.txt        # dùng file task khác
  ai-team --models claude-3-5-sonnet-20241022,gemini-2.5-pro
"""
    )
    p.add_argument("--project",   type=str, help="Đường dẫn tuyệt đối đến thư mục dự án")
    p.add_argument("--task-file", type=str, help="Path đến file task (mặc định: task.txt)")
    p.add_argument("--models",    type=str, help="Override model chain: 'claude-3-5-sonnet-20241022,gemini-2.5-pro'")
    return p.parse_args()


def _resolve_and_run(args):
    global MODEL_CHAIN
    if args.models:
        MODEL_CHAIN = [m.strip() for m in args.models.split(",") if m.strip()]

    if args.project:
        project_path = Path(args.project)
    else:
        print(f"\n{C.BOLD}{C.PURPLE}AI Team Orchestrator — {SCRIPT_DIR}{C.RESET}")
        show_model_chain()
        print(f"[{C.GRAY}1{C.RESET}] Dùng project mặc định: {C.CYAN}{PROJECT_PATH}{C.RESET}")
        print(f"[{C.GRAY}2{C.RESET}] Nhập đường dẫn thủ công")
        choice = input(f"{C.CYAN}Chọn (1/2) [mặc định 1]: {C.RESET}").strip()
        if choice == "2":
            project_path = Path(input(f"{C.CYAN}Đường dẫn tuyệt đối: {C.RESET}").strip())
        else:
            project_path = PROJECT_PATH

    if not project_path.exists():
        print(f"{C.RED}Không tìm thấy dự án: {project_path}{C.RESET}")
        sys.exit(1)

    task_file = Path(args.task_file) if args.task_file else TASK_FILE
    task      = read_task_file(task_file)

    if not task:
        print(f"\n{C.YELLOW}task.txt trống — hãy viết task hoặc tạo từ ticket:{C.RESET}")
        print(f"  ai-gen          ← Tạo task từ ticket")
        print(f"  code {task_file} ← Mở để sửa thủ công")
        sys.exit(0)

    print(f"\n{C.BOLD}Project:{C.RESET} {project_path.name}  |  Task file: {task_file.name}")
    print(f"{C.GRAY}{'-'*55}{C.RESET}")
    for line in task.splitlines()[:5]:
        print(f"  {C.GRAY}{line[:75]}{C.RESET}")
    print(f"{C.GRAY}{'-'*55}{C.RESET}")

    confirm = input(f"\n{C.CYAN}Bắt đầu chạy pipeline? (Enter=Yes / n=No): {C.RESET}").strip().lower()
    if confirm == "n":
        sys.exit(0)

    try:
        asyncio.run(run_pipeline(task, project_path))
    except KeyboardInterrupt:
        print(f"\n{C.RED}Pipeline bị gián đoạn.{C.RESET}")
        sys.exit(1)


def main_cli():
    """Entry point cho lệnh `ai-team` (pyproject.toml)."""
    _resolve_and_run(parse_args())


if __name__ == "__main__":
    main_cli()
