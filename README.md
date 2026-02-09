# Web Summarizer 智能网页抓取服务

独立服务/中间件 - 批量处理 URL，输出 Markdown 文件。

## 功能

- ✅ 批量处理多个 URL
- ✅ HTML → Markdown → LLM 智能整理
- ✅ 输出 Markdown 文件
- ✅ 提供 HTTP API 服务
- ✅ 支持命令行和 API 两种模式

## 安装

```bash
pip install -r requirements.txt
```

## 使用方法

### 1. 命令行模式

```bash
# 批量处理多个 URL
python main.py --urls "https://example.com" "https://openai.com"

# 从文件读取 URL 列表
python main.py --input urls.txt

# 不使用 LLM（纯 Markdown 输出）
python main.py --urls "https://example.com" --no-llm

# 指定输出目录
python main.py --urls "https://example.com" -o ./my-output

# 指定 LLM 模型
python main.py --urls "https://example.com" --model "claude-3-5-sonnet"
```

### 2. 启动 HTTP 服务

```bash
# 启动服务
python main.py --server --port 8080

# 测试健康检查
curl http://localhost:8080/health

# 处理 URL 列表 (POST)
curl -X POST http://localhost:8080/process \
  -H "Content-Type: application/json" \
  -d '{"urls": ["https://a.com", "https://b.com"], "use_llm": true}'

# 处理单个 URL
curl -X POST http://localhost:8080/process-url \
  -H "Content-Type: application/json" \
  -d '{"url": "https://example.com"}'
```

### 3. 作为 Python 模块

```python
from main import WebScraper, BatchProcessor

# 单个 URL
scraper = WebScraper(llm_api_key="your-api-key")
result = scraper.process_url("https://example.com")
print(result['description'])

# 批量处理
processor = BatchProcessor(scraper, output_dir="./output")
results = processor.process_urls(["https://a.com", "https://b.com"])
saved = processor.save_markdown(results)
```

## 输出格式

每个 URL 生成一个 Markdown 文件：

```markdown
---
url: https://example.com
title: 页面标题
processed_at: 2026-02-09T14:30:00
---

# 页面标题

## 页面概述

LLM 整理后的完整描述...

---

## 原始 Markdown

原始 Markdown 内容...
```

## 环境变量

```bash
export OPENAI_API_KEY="your-api-key"
```

## 依赖

- requests
- beautifulsoup4
- markdownify
- openai
- flask
- werkzeug

## 下一步优化

- [ ] 添加 Redis 队列（Celery）
- [ ] 添加数据库存储
- [ ] 添加认证和限流
- [ ] 支持更多 LLM（Claude、Gemini）
- [ ] Docker 容器化
