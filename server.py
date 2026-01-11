import html
import json
import os
import re
import urllib.request
from urllib.parse import quote_plus
from fastmcp import FastMCP

# 创建 FastMCP 实例，名称为 IconGenerator
mcp = FastMCP("IconGenerator")


@mcp.tool()
def generate_text_icon(text: str, color: str = "blue", width: int = 100, height: int = 100, font_family: str = "Arial", font_size: int = 40, rx: int = 20) -> str:
    """
    根据输入文本和颜色生成一个简单的 SVG 图标并返回 SVG 字符串。

    Args:
        text: 图标中心显示的文字（建议 1-2 个字符）
        color: 图标背景颜色
    Returns:
        SVG 文本（字符串）
    """
    safe_text = html.escape((text or "")[:2].upper())
    svg = f'''<svg width="{width}" height="{height}" xmlns="http://www.w3.org/2000/svg">
  <rect width="{width}" height="{height}" rx="{rx}" fill="{color}" />
  <text x="50%" y="50%" font-family="{font_family}" font-size="{font_size}" fill="white" text-anchor="middle" dominant-baseline="central">{safe_text}</text>
</svg>'''
    return svg


@mcp.tool()
def search_icon(project_root: str, name: str, count: int = 5) -> str:
    """在指定的项目根目录下处理图标, 使用 Iconify 搜索 API，返回并保存指定数量的近似图标 SVG。

    - `project_root`: 项目的绝对路径（AI 会根据当前上下文自动填充）
    - `name`：图标关键词，允许在末尾附带数字（例如 "arrow 3"）来指定数量。
    - `count`：可选参数，默认 5；若 `name` 中包含数字则以该数字为准。
    返回 JSON 字符串，包含已保存的相对路径和任何下载错误。
    """
    raw_name = (name or "").strip()
    if not raw_name:
        return "未提供图标名称。"
    # 如果 name 中末尾包含数字（比如 'arrow 3'），解析并作为数量优先使用
    parsed_count = None
    m = re.search(r"(?:\s|^)(\d+)\s*$", raw_name)
    if m:
        try:
            parsed_count = int(m.group(1))
            raw_name = raw_name[:m.start()].strip()
        except Exception:
            parsed_count = None

    # 最终结果数量，限制在 1..20
    n = parsed_count if parsed_count is not None else count
    try:
        n = int(n)
    except Exception:
        n = 5
    n = max(1, min(n, 20))

    url_name = quote_plus(raw_name)
    api_url = f"https://api.iconify.design/search?query={url_name}&limit=10"
    try:
        with urllib.request.urlopen(api_url, timeout=5) as resp:
            data = json.load(resp)
    except Exception as e:
        return f"调用 Iconify API 出错: {html.escape(str(e))}"

    # 尝试从返回数据中提取候选图标列表（兼容多种可能的 JSON 结构）
    candidates = []
    if isinstance(data, list):
        candidates = data
    elif isinstance(data, dict):
        for key in ("icons", "results", "data", "rows"):
            if key in data and isinstance(data[key], list):
                candidates = data[key]
                break
        else:
            # 若字典中没有标准键，尝试从 'items' 或直接查看 values
            if "items" in data and isinstance(data["items"], list):
                candidates = data["items"]
            else:
                # 最后尝试取第一个列表值
                for v in data.values():
                    if isinstance(v, list):
                        candidates = v
                        break

    # 根据候选项构建 icon identifier（collection:name）
    icon_ids = []
    for item in candidates:
        if len(icon_ids) >= n:
            break
        if isinstance(item, str):
            icon_ids.append(item)
            continue
        if isinstance(item, dict):
            if "prefix" in item and "name" in item:
                icon_ids.append(f"{item['prefix']}:{item['name']}")
                continue
            if "collection" in item and "name" in item:
                icon_ids.append(f"{item['collection']}:{item['name']}")
                continue
            if "name" in item:
                icon_ids.append(item["name"])
                continue
            # 尝试在 dict 的值中找到类似 'prefix:name' 的字符串
            found = False
            for v in item.values():
                if isinstance(v, str) and ":" in v:
                    icon_ids.append(v)
                    found = True
                    break
            if found:
                continue

    # 去重并限制数量
    seen = set()
    final_icons = []
    for i in icon_ids:
        if i not in seen:
            seen.add(i)
            final_icons.append(i)
        if len(final_icons) >= 5:
            break

    # 最终修剪为需要的数量 n
    final_icons = final_icons[:n]

    if not final_icons:
        return f"未找到与 {html.escape(raw_name)} 匹配的图标。"

    # 使用进程工作目录作为输出根目录
    dist_dir = os.path.join(project_root, "mcp_icon_dist")
    print("Saving icons to:", dist_dir)
    os.makedirs(dist_dir, exist_ok=True)

    saved = []
    errors = []
    for icon in final_icons:
        url = f"https://api.iconify.design/{quote_plus(icon)}.svg"
        # 构造安全文件名
        fname = icon.replace(':', '__')
        fname = re.sub(r'[^A-Za-z0-9_.-]', '_', fname)
        path = os.path.join(dist_dir, f"{fname}.svg")
        try:
            with urllib.request.urlopen(url, timeout=6) as resp:
                content = resp.read()
            with open(path, 'wb') as f:
                f.write(content)
            saved.append(os.path.relpath(path, dist_dir))
        except Exception as e:
            errors.append(f"{icon}: {e}")

    if not saved:
        return json.dumps({"saved": [], "errors": errors}, ensure_ascii=False)

    return json.dumps({"saved": saved, "errors": errors}, ensure_ascii=False)


if __name__ == "__main__":
    mcp.run()
