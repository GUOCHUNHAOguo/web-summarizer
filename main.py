#!/usr/bin/env python3
"""
智能网页抓取服务
独立服务/中间件 - 批量处理 URL，输出 Markdown 文件

功能：
- 输入多个 URL
- 获取 HTML → 转 Markdown → LLM 整理
- 保存为 Markdown 文件
- 提供 HTTP API 服务模式
"""

import argparse
import json
import os
import sys
import time
import uuid
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import List, Optional, Dict, Any

import requests
from bs4 import BeautifulSoup
from markdownify import markdownify as md_convert
from flask import Flask, request, jsonify
from werkzeug.utils import secure_filename

# 大模型支持
try:
    from openai import OpenAI
    LLM_AVAILABLE = True
except ImportError:
    LLM_AVAILABLE = False


class OutputFormat(Enum):
    MARKDOWN = "markdown"
    JSON = "json"
    TEXT = "text"


class WebScraper:
    """网页抓取器"""
    
    def __init__(self, llm_api_key: Optional[str] = None, llm_model: str = "gpt-4o"):
        self.llm_api_key = llm_api_key or os.environ.get("OPENAI_API_KEY")
        self.llm_model = llm_model
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'
        })
    
    def fetch_html(self, url: str) -> str:
        """获取网页 HTML"""
        try:
            response = self.session.get(url, timeout=30)
            response.raise_for_status()
            return response.text
        except requests.RequestException as e:
            raise RuntimeError(f"获取网页失败 [{url}]: {e}")
    
    def html_to_markdown(self, html: str) -> str:
        """HTML 转 Markdown"""
        soup = BeautifulSoup(html, 'html.parser')
        
        # 移除不需要的元素
        for tag in soup(['script', 'style', 'nav', 'footer', 'header', 'aside']):
            tag.decompose()
        
        # 转换
        markdown = md_convert(str(soup), heading_style="atx")
        return markdown.strip()
    
    def clean_markdown(self, markdown: str, max_length: int = 10000) -> str:
        """清理 Markdown"""
        lines = markdown.split('\n')
        cleaned = []
        
        for line in lines:
            line = line.strip()
            if line and len(line) > 2:
                cleaned.append(line)
        
        result = '\n'.join(cleaned)
        return result[:max_length] if len(result) > max_length else result
    
    def summarize_with_llm(self, markdown: str, url: str = "") -> str:
        """LLM 整理生成页面描述"""
        if not LLM_AVAILABLE or not self.llm_api_key:
            return markdown
        
        prompt = f"""请分析以下网页内容，生成一个完整的 Markdown 格式页面描述，包括：

1. **页面标题** (从内容中提取或推断)
2. **页面类型** (文章、产品页、文档、博客、首页等)
3. **核心内容摘要** (关键信息点，用列表呈现)
4. **页面结构** (主要区块划分)
5. **适用场景** (这个页面可以用于什么)

用中文回复，使用 Markdown 格式，保持结构清晰。"""

        client = OpenAI(api_key=self.llm_api_key)
        
        try:
            response = client.chat.completions.create(
                model=self.llm_model,
                messages=[
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": f"URL: {url}\n\n网页内容:\n\n{markdown}"}
                ],
                temperature=0.3,
                max_tokens=3000
            )
            return response.choices[0].message.content
        except Exception as e:
            raise RuntimeError(f"LLM 调用失败: {e}")
    
    def process_url(self, url: str, use_llm: bool = True) -> Dict[str, Any]:
        """处理单个 URL"""
        # 1. 获取 HTML
        html = self.fetch_html(url)
        
        # 2. 转 Markdown
        raw_md = self.html_to_markdown(html)
        raw_md = self.clean_markdown(raw_md)
        
        # 3. LLM 整理
        if use_llm:
            description = self.summarize_with_llm(raw_md, url)
        else:
            description = raw_md
        
        return {
            "url": url,
            "title": self._extract_title(html),
            "description": description,
            "raw_markdown": raw_md,
            "processed_at": datetime.now().isoformat()
        }
    
    def _extract_title(self, html: str) -> str:
        """提取页面标题"""
        soup = BeautifulSoup(html, 'html.parser')
        title = soup.find('title')
        return title.text.strip() if title else ""


class BatchProcessor:
    """批量处理器"""
    
    def __init__(self, scraper: WebScraper, output_dir: str = "output"):
        self.scraper = scraper
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
    
    def process_urls(self, urls: List[str], use_llm: bool = True) -> List[Dict[str, Any]]:
        """批量处理 URL"""
        results = []
        
        for i, url in enumerate(urls, 1):
            print(f"[{i}/{len(urls)}] 处理: {url}")
            try:
                result = self.scraper.process_url(url, use_llm)
                results.append(result)
                print(f"  ✅ 成功")
            except Exception as e:
                print(f"  ❌ 失败: {e}")
                results.append({
                    "url": url,
                    "error": str(e),
                    "processed_at": datetime.now().isoformat()
                })
            time.sleep(1)  # 礼貌性延迟
        
        return results
    
    def save_markdown(self, results: List[Dict[str, Any]], prefix: str = "page") -> List[str]:
        """保存为 Markdown 文件"""
        saved_files = []
        
        for i, result in enumerate(results, 1):
            if "error" in result:
                continue
            
            # 生成文件名
            safe_title = secure_filename(result.get("title", f"page-{i}"))[:50]
            filename = f"{prefix}-{safe_title}-{uuid.uuid4().hex[:8]}.md"
            filepath = self.output_dir / filename
            
            # 构建 Markdown 内容
            content = f"""---
url: {result['url']}
title: {result.get('title', '')}
processed_at: {result['processed_at']}
---

# {result.get('title', '页面描述')}

## 页面概述

{result['description']}

---

## 原始 Markdown

```
{result['raw_markdown']}
```
"""
            # 保存
            with open(filepath, 'w', encoding='utf-8') as f:
                f.write(content)
            saved_files.append(str(filepath))
        
        return saved_files
    
    def save_batch_summary(self, results: List[Dict[str, Any]], filename: str = "batch-summary.json") -> str:
        """保存批量处理摘要"""
        filepath = self.output_dir / filename
        
        summary = {
            "total": len(results),
            "success": sum(1 for r in results if "error" not in r),
            "failed": sum(1 for r in results if "error" in r),
            "processed_at": datetime.now().isoformat(),
            "results": results
        }
        
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
        
        return str(filepath)


# ============ Flask API 服务 ============
app = Flask(__name__)
processor = None


@app.route('/health', methods=['GET'])
def health():
    return jsonify({"status": "ok", "service": "web-summarizer"})


@app.route('/process', methods=['POST'])
def process():
    """处理 URL 或 URL 列表"""
    global processor
    
    data = request.get_json()
    urls = data.get('urls', [])
    use_llm = data.get('use_llm', True)
    
    if not urls:
        return jsonify({"error": "缺少 urls 参数"}), 400
    
    if isinstance(urls, str):
        urls = [urls]
    
    results = processor.process_urls(urls, use_llm)
    saved_files = processor.save_markdown(results)
    
    return jsonify({
        "success": True,
        "total": len(urls),
        "results": results,
        "saved_files": saved_files
    })


@app.route('/process-url', methods=['POST'])
def process_single():
    """处理单个 URL"""
    global processor
    
    data = request.get_json()
    url = data.get('url')
    
    if not url:
        return jsonify({"error": "缺少 url 参数"}), 400
    
    result = processor.scraper.process_url(url, use_llm=data.get('use_llm', True))
    
    return jsonify({
        "success": True,
        "result": result
    })


# ============ CLI 入口 ============
def create_cli():
    parser = argparse.ArgumentParser(
        description="智能网页抓取服务 - 批量处理 URL，输出 Markdown 文件",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  # 批量处理 URLs
  python main.py --urls "https://a.com" "https://b.com"
  
  # 从文件读取 URLs
  python main.py --input urls.txt
  
  # 不使用 LLM
  python main.py --urls "https://a.com" --no-llm
  
  # 启动 HTTP 服务
  python main.py --server --port 8080
        """
    )
    
    parser.add_argument('--urls', nargs='+', help='URL 列表')
    parser.add_argument('--input', '-i', help='从文件读取 URL 列表（每行一个）')
    parser.add_argument('--output', '-o', default='output', help='输出目录')
    parser.add_argument('--no-llm', action='store_true', help='不使用 LLM')
    parser.add_argument('--model', default='gpt-4o', help='LLM 模型')
    parser.add_argument('--api-key', help='OpenAI API Key')
    
    # 服务模式
    parser.add_argument('--server', action='store_true', help='启动 HTTP 服务')
    parser.add_argument('--port', type=int, default=8080, help='服务端口')
    parser.add_argument('--host', default='0.0.0.0', help='服务地址')
    
    return parser


def main():
    global processor
    
    parser = create_cli()
    args = parser.parse_args()
    
    # 初始化
    scraper = WebScraper(
        llm_api_key=args.api_key or os.environ.get("OPENAI_API_KEY"),
        llm_model=args.model
    )
    processor = BatchProcessor(scraper, output_dir=args.output)
    
    # 服务模式
    if args.server:
        print(f"🚀 启动服务: http://{args.host}:{args.port}")
        print(f"📁 输出目录: {args.output}")
        app.run(host=args.host, port=args.port, debug=False)
        return
    
    # 批量处理模式
    urls = []
    
    if args.urls:
        urls = args.urls
    elif args.input:
        input_file = Path(args.input)
        if input_file.exists():
            urls = [line.strip() for line in input_file.read().split('\n') if line.strip()]
        else:
            print(f"错误: 文件不存在 {args.input}")
            sys.exit(1)
    else:
        parser.print_help()
        print("\n错误: 请指定 --urls 或 --input")
        sys.exit(1)
    
    if not urls:
        print("错误: URL 列表为空")
        sys.exit(1)
    
    print(f"📋 待处理: {len(urls)} 个 URL")
    print(f"🤖 LLM: {'启用' if not args.no_llm else '禁用'}")
    print(f"📁 输出目录: {args.output}")
    print()
    
    # 处理
    results = processor.process_urls(urls, use_llm=not args.no_llm)
    
    # 保存
    saved_files = processor.save_markdown(results)
    summary_file = processor.save_batch_summary(results)
    
    # 报告
    success = sum(1 for r in results if "error" not in r)
    failed = len(results) - success
    
    print()
    print("=" * 50)
    print(f"✅ 成功: {success}")
    print(f"❌ 失败: {failed}")
    print(f"📄 保存文件: {len(saved_files)}")
    print(f"📊 摘要: {summary_file}")
    print("=" * 50)


if __name__ == "__main__":
    main()
