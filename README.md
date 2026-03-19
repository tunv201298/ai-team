# 🤖 AI Dev Team Boilerplate

Bộ khung (boilerplate) chuẩn hóa dành cho AI Dev Team, hỗ trợ đa nguồn AI model: **Anthropic Claude**, **Google Gemini**, và **OpenAI GPTs / DeepSeek**.
Sẵn sàng để setup cho mọi dự án mới. Đọc hiểu toàn bộ dự án của bạn trước khi làm việc.

Thiết kế kết hợp những luồng pipeline đa role tốt nhất với các chức năng phân rã và validate từ AI Orchestrator.

---

## Tính năng nổi bật

1. **Multi-Agent Pipeline Cố Định:**
   - **Stage 1 (Plan):** PM phân tích task, đọc context, lên subtasks.
   - **Stage 2 (Parallel):** Developer và Security Reviewer chạy song song để tiết kiệm thời gian.
   - **Stage 3 (Review):** Tech Lead đánh giá và Approve/Request Changes.
   - **Stage 4 (Finalize):** QA Engineer và Documenter hoàn tất quy trình.
2. **Generic Roles (`roles.py`):** Các file prompt module hóa giúp bạn dễ dàng tuỳ biến cho bất kỳ tech-stack nào.
3. **Ticket to Task (`gen_task.py`):** Copy paste ticket/yêu cầu chắp vá (Notion, JIRA, email), AI sẽ tự format thành `task.txt` chuẩn cho team.

---

## Cấu trúc thư mục

```
ai-team\                   ← Thư mục này (AI Team engine boilerplate)
├── team_pipeline.py      ← Pipeline chính chạy 4 stages
├── roles.py              ← Định nghĩa các AI Agents (PM, Dev, Tech Lead...)
├── gen_task.py           ← Tool tạo task từ Ticket thô
├── llm_client.py         ← Unified module điều hướng SDK của Claude, Gemini, GPT
├── task.txt              ← File task đầu vào (do bạn tự viết hoặc tạo qua gen_task)
├── context_loader.py     ← Core engine load code thực tế vào prompt AI
├── requirements.txt
├── .env                  ← Chứa API Keys và Cấu hình Model ưu tiên
└── output\               ← Nơi lưu log và subtask output sau mỗi lần chạy
```

---

## Cài đặt (Setup)

**1. Cài đặt thư viện**

```bash
pip install -r requirements.txt
```

**2. Cài đặt CLI commands** _(chỉ cần chạy 1 lần)_

```bash
pip install -e .
# Sau đó bạn có thể gõ `ai-team` và `ai-gen` từ bất kỳ đâu trong terminal
```

**3. Tạo file `.env`** (copy từ `.env.example`)

```env
# Đường dẫn đến dự án cần AI đọc code
# Windows:  PROJECT_PATH=C:\Users\yourname\projects\my-app
# Mac/Linux: PROJECT_PATH=/home/yourname/projects/my-app
PROJECT_PATH=/path/to/your/project

# Model chain: fallback từ trái sang phải khi hết quota
ACTIVE_MODEL=claude-3-5-sonnet-20241022,gemini-2.5-pro,gpt-4o

ANTHROPIC_API_KEY=sk-ant-...
GEMINI_API_KEY=AIzaSyB...
OPENAI_API_KEY=sk-proj-...
DEEPSEEK_API_KEY=sk-deepseek-...
```

---

## Cách sử dụng

Sau khi đã chạy `pip install -e .`, bạn có 3 lệnh mới:

| Lệnh                                                         | Mô tả                                           |
| ------------------------------------------------------------ | ----------------------------------------------- |
| `ai-team`                                                    | Chạy pipeline chính (PM → Dev → Tech Lead → QA) |
| `ai-gen`                                                     | Tạo `task.txt` từ ticket thô                    |
| `ai-gen --ticket jira.md`                                    | Đọc ticket từ file                              |
| `ai-team --models claude-3-5-sonnet-20241022,gemini-2.5-pro` | Override model chain tạm thời                   |
| `ai-team --project /path/to/project`                         | Chỉ định project khác thủ công                  |

### Cách 1: Tự viết task

Mở file `task.txt`, nhập thủ công các yêu cầu chi tiết. Sau đó chạy:

```bash
python team_pipeline.py
```

_(Bạn cũng có thể ép chạy bằng model cụ thể thay cho `.env` qua cờ `--model`):_

```bash
python team_pipeline.py --model gemini-2.5-pro
```

### Cách 2: Sinh task chuẩn từ Yêu cầu thô (Khuyên dùng)

Dùng `gen_task.py` nếu bạn có 1 user story hoặc JIRA ticket dài nhưng chưa cấu trúc.
Chạy tool:

```bash
python gen_task.py
```

_(Paste nội dung ticket vào terminal và gõ `---` để hoàn tất, nó sẽ tự sinh ra file `task.txt` đẹp đẽ và bạn có quyền review trước khi chạy pipeline)._

Bạn cũng có thể pass file text trực tiếp:

```bash
python gen_task.py --ticket ./my-jira-ticket.md
```

---

## Tùy biến cho dự án Mới

Tính năng mạnh mẽ nhất của boilerplate này là Generic Roles.

1. **Mở file `roles.py`**.
2. **Tìm các role** như `developer`, `qc`, `security`.
3. **Chỉnh sửa mảng `skills`**.
   Ví dụ, nếu dự án của bạn dùng **Next.js + Tailwind**, hãy update skills của `developer` thành:
   `["Next.js App Router", "TailwindCSS chuyên sâu", "Zustand state management"]` thay vì chung chung.
4. (Tùy chọn) Thêm role mới vào `ROLES` dictionary và đăng ký vào `PIPELINE_STAGES` ở cuối file.

---

## Context Cache Mechanism

Quá trình gửi code dự án cho AI rất nặng. `context_loader.py` sẽ **cache** source tree của dự án trong 10 phút để giảm API call. Lần chạy thứ 2 trong 10 phút sẽ nhanh hơn do xài cache.
