#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把各种导出工具的产物统一成标准 chat.csv。

为什么需要这一步：解密/导出类工具没有统一格式。`wechatauto-replica` 出
JSON（字段是 sender_name / create_time 这一套），`WeChatMsg` 出 HTML 或
CSV（列名又不一样），`wxview` 能出 csv 但嵌套层数不同。而本 skill 后面
所有脚本只认一种格式：

    时间, 发送者, 类型, 内容

与其为每个工具写一个适配器（工具换代就失效），这里做成**结构探测式**：
不假设字段名，而是递归找到「看起来像消息列表」的数组，再用别名表匹配
时间/发送者/类型/内容。匹配不上会列出实际字段名，方便手工补 --map。

支持：
  · JSON（顶层数组、{"messages": [...]}、任意嵌套）
  · JSONL（每行一个 JSON 对象）
  · 微信 PC 端「多选消息 → 复制」粘出来的纯文本
  · 已经是标准格式的 CSV（直接透传规范化）

用法：
  # 最基本：探测并转换
  python3 scripts/convert_export.py 导出.json -o data/chat.csv

  # 字段名太怪，先看看有哪些字段
  python3 scripts/convert_export.py 导出.json --list-fields

  # 手工指定（左=标准名，右=源文件字段名）
  python3 scripts/convert_export.py x.json -o data/chat.csv \
      --map 时间=msgTime --map 发送者=fromUser --map 内容=msgBody

  # 微信多选复制的文本
  python3 scripts/convert_export.py 粘贴.txt -o data/chat.csv --mode text
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import re
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from prep_export import COLUMN_ALIASES, TYPE_MAP  # noqa: E402

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# 在 prep_export 的别名基础上，补一批导出工具实际会用的字段名
EXTRA_ALIASES = {
    "时间": ["createtime", "create_time", "createtimesecond", "timestamp", "ts",
             "send_time", "sendtime", "msg_time", "msgtimestamp", "strat_time"],
    "发送者": ["sender_name", "sendername", "sender_username", "sendernickname",
               "display_name", "displayname", "from_user", "fromuser", "fromusername",
               "nick", "remark", "real_sender", "real_sender_name", "senderid"],
    "类型": ["local_type", "localtype", "msg_local_type", "sub_type", "subtype"],
    "内容": ["str_content", "strcontent", "msg_content", "msgcontent", "plain_text",
             "plaintext", "display_content", "text_content"],
}

# 微信原始消息类型数字 → 五类
WX_TYPE_MAP = {
    1: "文本", 3: "图片", 34: "语音", 42: "文件", 43: "视频",
    47: "图片", 48: "文本", 49: "文件", 50: "文本",
    10000: "系统提示", 10002: "系统提示", 10003: "系统提示",
}


def canon_keys() -> dict[str, list[str]]:
    """标准名 → 所有可能的源字段名（小写比对）。"""
    out = {}
    for k, names in COLUMN_ALIASES.items():
        merged = list(names) + EXTRA_ALIASES.get(k, [])
        out[k] = sorted({n.lower().replace("-", "").replace("_", "") for n in merged})
    return out


CANON = canon_keys()


def norm_key(s: str) -> str:
    return str(s).lower().replace("-", "").replace("_", "").replace(" ", "")


def pick(obj: dict, canon: str):
    """在一个字典里按别名找对应字段的值。"""
    idx = {norm_key(k): k for k in obj}
    for alias in CANON[canon]:
        if alias in idx:
            v = obj[idx[alias]]
            if v not in (None, ""):
                return v
    return None


# ---------------------------------------------------------------- 时间
def norm_time(v) -> str:
    if v is None or v == "":
        return ""
    # 时间戳：秒或毫秒
    if (isinstance(v, (int, float))
            or (isinstance(v, str) and re.fullmatch(r"\d{9,13}", v.strip()))):
        try:
            n = int(float(v))
            if n > 10 ** 12:          # 毫秒
                n //= 1000
            if n > 10 ** 9:           # 2001 年以后，合理性检查
                return datetime.fromtimestamp(n).strftime("%Y-%m-%d %H:%M:%S")
        except Exception:
            pass
    s = str(v).strip().strip('"')
    s = (s.replace("年", "-").replace("月", "-").replace("日", " ")
          .replace("/", "-").replace("T", " "))
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:[ ]+(\d{1,2}):(\d{1,2})(?::(\d{1,2}))?)?", s)
    if m:
        y, mo, d, h, mi, se = m.groups()
        return (f"{y}-{mo.zfill(2)}-{d.zfill(2)} "
                f"{(h or '0').zfill(2)}:{(mi or '0').zfill(2)}:{(se or '0').zfill(2)}")
    return s


# ---------------------------------------------------------------- 类型
def norm_type(v) -> str:
    if v is None or v == "":
        return "文本"
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return WX_TYPE_MAP.get(int(v), "其他")
    s = str(v).strip().lower()
    if s.isdigit():
        return WX_TYPE_MAP.get(int(s), "其他")
    if s in TYPE_MAP:
        return TYPE_MAP[s]
    for k, val in TYPE_MAP.items():
        if k and k in s:
            return val
    return "其他"


# ---------------------------------------------------------------- 载入
def _looks_like_msg_list(items) -> bool:
    """判断一个 list 是不是消息数组：元素是 dict 且含疑似时间/内容字段。"""
    if not isinstance(items, list) or not items:
        return False
    sample = [x for x in items[:5] if isinstance(x, dict)]
    if not sample:
        return False
    hit = 0
    for x in sample:
        if pick(x, "时间") or pick(x, "内容"):
            hit += 1
    return hit >= max(1, len(sample) // 2)


def find_msg_list(obj, depth=0):
    """递归找消息数组。返回 (list, 路径描述)。"""
    if depth > 6:
        return None, ""
    if _looks_like_msg_list(obj):
        return obj, ""
    if isinstance(obj, dict):
        # 常见容器键优先
        for key in ("messages", "data", "list", "items", "records", "rows", "msgs", "chats"):
            for k, v in obj.items():
                if norm_key(k) == key:
                    got, path = find_msg_list(v, depth + 1)
                    if got:
                        return got, f"{k}.{path}".strip(".")
        for k, v in obj.items():
            got, path = find_msg_list(v, depth + 1)
            if got:
                return got, f"{k}.{path}".strip(".")
    if isinstance(obj, list):
        for i, v in enumerate(obj[:20]):
            got, path = find_msg_list(v, depth + 1)
            if got:
                return got, f"[{i}].{path}".strip(".")
    return None, ""


def load_json_like(path: Path):
    text = path.read_text(encoding="utf-8-sig", errors="replace").strip()
    # JSONL
    if text.startswith("{") and "\n{" in text:
        rows = []
        ok = 0
        for line in text.splitlines():
            line = line.strip().rstrip(",")
            if not line:
                continue
            try:
                rows.append(json.loads(line))
                ok += 1
            except Exception:
                pass
        if ok >= max(1, len(rows)):
            got, _ = find_msg_list(rows)
            return got or rows
    obj = json.loads(text)
    got, where = find_msg_list(obj)
    if got:
        if where:
            print(f"（在 JSON 的 {where} 处找到消息数组，共 {len(got)} 条）")
        return got
    # 兜底：整个文件就是一个对象
    if isinstance(obj, dict):
        return [obj]
    return obj if isinstance(obj, list) else []


def load_text(path: Path):
    """微信 PC 端「多选消息 → 复制」粘出来的文本。

    典型形态（一条消息两行，消息之间空行）：
        王建国 2026/11/3 9:12:44
        上午到长塘村督查帮扶台账
    """
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    lines = [l.rstrip() for l in text.splitlines()]
    rows = []
    head = re.compile(r"^(.{1,20}?)\s+(\d{4}[-/]\d{1,2}[-/]\d{1,2}\s+\d{1,2}:\d{2}(?::\d{2})?)\s*$")
    cur = None
    for line in lines:
        m = head.match(line.strip())
        if m:
            if cur:
                rows.append(cur)
            cur = {"发送者": m.group(1).strip(), "时间": norm_time(m.group(2)), "内容": ""}
        elif cur is not None:
            if line.strip():
                cur["内容"] = (cur["内容"] + "\n" + line.strip()).strip()
        elif line.strip():
            # 没有头部信息，孤立成行，发送者留空
            rows.append({"发送者": "", "时间": "", "内容": line.strip()})
    if cur:
        rows.append(cur)
    return rows


# ---------------------------------------------------------------- 转换
def to_rows(items: list, manual: dict[str, str]) -> tuple[list[dict], list[str]]:
    rows, missing = [], []
    seen_fields = set()
    for it in items:
        if not isinstance(it, dict):
            continue
        seen_fields.update(it.keys())

        def get(canon):
            if canon in manual:
                v = it.get(manual[canon])
                if v not in (None, ""):
                    return v
            return pick(it, canon)

        typ = norm_type(get("类型"))
        content = (str(get("内容") or "")
                   .replace("\r\n", "\n").replace("\r", "\n").strip())
        # 图片/语音/视频本身没有文字，但「那天发了多少张图」是月志底噪统计
        # 的一部分，不能丢。用占位符保留下来，跟样本数据的 [图片] 约定一致。
        if not content and typ != "文本":
            content = f"[{typ}]"
        rows.append({
            "时间": norm_time(get("时间")),
            "发送者": str(get("发送者") or "").strip(),
            "类型": typ,
            "内容": content,
        })
    if not rows:
        missing.append("没有解析出任何消息记录")
    return rows, sorted(seen_fields)


def main() -> int:
    ap = argparse.ArgumentParser(description="把任意导出格式转成标准 chat.csv")
    ap.add_argument("src", help="JSON / JSONL / 文本 / CSV")
    ap.add_argument("-o", "--out", default="data/chat.csv")
    ap.add_argument("--mode", choices=["auto", "json", "text", "csv"], default="auto")
    ap.add_argument("--map", action="append", default=[], metavar="标准名=源字段",
                    help="手工指定字段，可多次：--map 发送者=sender_name")
    ap.add_argument("--list-fields", action="store_true", help="只打印源文件里有哪些字段")
    args = ap.parse_args()

    src = Path(args.src)
    if not src.exists():
        print(f"找不到文件：{src}")
        return 2

    manual = {}
    for m in args.map:
        if "=" in m:
            k, v = m.split("=", 1)
            manual[k.strip()] = v.strip()

    mode = args.mode
    if mode == "auto":
        ext = src.suffix.lower()
        mode = "json" if ext in (".json", ".jsonl") else ("csv" if ext == ".csv" else "text")

    if mode == "json":
        try:
            items = load_json_like(src)
        except Exception as e:
            print(f"JSON 解析失败：{e}")
            print("如果其实是微信多选复制的文本，加 --mode text")
            return 2
    elif mode == "text":
        items = load_text(src)
    else:
        # CSV：交给 prep_export 处理更稳妥，这里做个简单透传
        with open(src, encoding="utf-8-sig", errors="replace") as f:
            items = list(csv.DictReader(f))

    if not items:
        print("没读到任何记录。检查一下文件是不是空的，或者格式判断错了。")
        return 2

    if args.list_fields:
        fields = sorted({k for it in items[:200] if isinstance(it, dict) for k in it})
        print(f"共 {len(items)} 条记录，字段 {len(fields)} 个：")
        for f in fields:
            hit = [c for c in CANON if any(norm_key(f) == a for a in CANON[c])]
            print(f"  {f:28s} {'→ ' + hit[0] if hit else ''}")
        return 0

    rows, fields = to_rows(items, manual)

    # 体检
    no_time = sum(1 for r in rows if not r["时间"])
    no_who = sum(1 for r in rows if not r["发送者"])
    no_text = sum(1 for r in rows if not r["内容"])
    rows = [r for r in rows if r["内容"]]
    rows.sort(key=lambda r: r["时间"])

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["时间", "发送者", "类型", "内容"])
        w.writeheader()
        w.writerows(rows)

    print(f"转换完成：{len(rows)} 条 → {out}")
    if no_time:
        print(f"  · {no_time} 条没匹配到时间字段（找的是：{'/'.join(CANON['时间'][:6])}…）")
    if no_who:
        print(f"  · {no_who} 条没匹配到发送者字段")
    if no_text:
        print(f"  · {no_text} 条内容为空，已丢弃")
    if no_time or no_who:
        print(f"\n源文件实际字段（前 20 个）：{', '.join(fields[:20])}")
        print("用 --map 时间=某字段 / --map 发送者=某字段 指定，例如：")
        print(f"  python3 scripts/convert_export.py {args.src} -o {args.out} --map 时间=create_time")
    return 0


if __name__ == "__main__":
    sys.exit(main())
