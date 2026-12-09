#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把任意来源的聊天记录规整成标准 chat.csv，并出一份体检报告。

这是整个 skill 的入口。不管记录是从 macOS 微信解密库导出的、还是
Windows 上用别的工具导出的 CSV、还是手工整理的文本，都先过这一步，
后面的分析脚本只认一种格式：

    时间, 发送者, 类型, 内容
    2026-11-03 09:12:44, 张建国, 文本, 上午到杏村督查帮扶台账

用法：
  # 自动识别列名（主流导出工具的列名都在映射表里）
  python3 scripts/prep_export.py 原始导出.csv -o data/chat.csv

  # 列名怪，手工指定
  python3 scripts/prep_export.py x.csv -o data/chat.csv \
      --map 时间=msg_time --map 发送者=nick --map 内容=body --map 类型=msg_type

  # 只体检，不落盘
  python3 scripts/prep_export.py data/chat.csv --check
"""
from __future__ import annotations

import argparse
import collections
import csv
import io
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import banner  # noqa: E402

# 列名候选。左边是标准名，右边是各工具的叫法。
COLUMN_ALIASES = {
    "时间": ["时间", "日期", "发送时间", "消息时间", "time", "strtime", "createtime",
             "create_time", "msgtime", "msg_time", "datatime", "sendtime"],
    "发送者": ["发送者", "发送人", "发送方", "发言人", "昵称", "姓名", "sender",
               "strtalker", "talker", "nickname", "nick_name", "from", "username"],
    "类型": ["类型", "消息类型", "消息种类", "type", "msgtype", "msg_type", "ctype"],
    "内容": ["内容", "消息内容", "正文", "文本", "content", "strcontent", "str_content",
             "msg", "message", "body", "text"],
}

# 各工具的类型名 → 本 skill 的五类
TYPE_MAP = {
    "文本": "文本", "文字": "文本", "text": "文本", "1": "文本", "txt": "文本",
    "图片": "图片", "image": "图片", "3": "图片", "img": "图片", "照片": "图片",
    "视频": "视频", "video": "视频", "43": "视频",
    "语音": "语音", "voice": "语音", "audio": "语音", "34": "语音",
    "文件": "文件", "file": "文件", "49": "文件",
    "群公告": "群公告", "公告": "群公告", "announcement": "群公告",
    "系统提示": "系统提示", "系统": "系统提示", "system": "系统提示",
    "10000": "系统提示", "10002": "系统提示",
}

ENCODINGS = ["utf-8-sig", "utf-8", "gb18030", "gbk", "big5"]


def sniff_encoding(path: pathlib.Path) -> str:
    raw = path.read_bytes()[:200000]
    for enc in ENCODINGS:
        try:
            raw.decode(enc)
            return enc
        except UnicodeDecodeError:
            continue
    return "utf-8-sig"


def detect_columns(fieldnames: list[str], overrides: dict) -> dict:
    """返回 {标准列: 实际列}。overrides 优先。"""
    lower = {f.strip().lower(): f for f in fieldnames}
    found = {}
    for std, aliases in COLUMN_ALIASES.items():
        if std in overrides:
            found[std] = overrides[std]
            continue
        for a in aliases:
            if a.lower() in lower:
                found[std] = lower[a.lower()]
                break
    return found


def norm_type(v: str) -> str:
    s = (v or "").strip().lower()
    if not s:
        return "文本"
    return TYPE_MAP.get(s, TYPE_MAP.get(s.split(".")[0], "其他"))


def norm_time(v: str) -> str:
    """统一成 YYYY-MM-DD HH:MM:SS。容忍 2026/11/3、2026-11-03 9:12、纯日期。"""
    s = (v or "").strip()
    if not s:
        return ""
    s = s.replace("/", "-").replace("年", "-").replace("月", "-").replace("日", " ")
    s = re.sub(r"\s+", " ", s)
    m = re.match(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T](\d{1,2}):(\d{1,2})(?::(\d{1,2}))?)?", s)
    if m:
        y, mo, d, H, M, S = m.groups()
        return f"{int(y):04d}-{int(mo):02d}-{int(d):02d} {int(H or 0):02d}:{int(M or 0):02d}:{int(S or 0):02d}"
    return s


def read_any(path: pathlib.Path) -> tuple[list[dict], list[str]]:
    """读 CSV 或 JSONL，返回 (行列表, 原始列名)。"""
    if path.suffix.lower() in (".jsonl", ".ndjson"):
        rows = []
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
        return rows, list(rows[0].keys()) if rows else []
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        if isinstance(data, dict):
            for k in ("messages", "data", "list", "rows"):
                if isinstance(data.get(k), list):
                    data = data[k]
                    break
        rows = [r for r in data if isinstance(r, dict)]
        return rows, list(rows[0].keys()) if rows else []

    enc = sniff_encoding(path)
    text = path.read_text(encoding=enc, errors="replace")
    for delim in (",", "\t", "|"):
        head = text.split("\n", 1)[0]
        if head.count(delim) >= 2:
            rdr = csv.DictReader(io.StringIO(text), delimiter=delim)
            rows = list(rdr)
            return rows, rdr.fieldnames or []
    raise SystemExit(f"[FAIL] 认不出分隔符: {path}")


def check(rows: list[dict]) -> None:
    """体检：月份覆盖、类型分布、空月、发送者数量。"""
    banner("体检报告")
    if not rows:
        print("[FAIL] 没有任何记录")
        return
    months = collections.Counter(r["时间"][:7] for r in rows if r["时间"])
    types = collections.Counter(r["类型"] for r in rows)
    senders = collections.Counter(r["发送者"] for r in rows)

    print(f"总记录     {len(rows):,}")
    print(f"时间跨度   {min(months)} ~ {max(months)}（{len(months)} 个自然月）")
    print(f"发送者     {len(senders)} 人")
    print(f"类型分布   " + " / ".join(f"{k} {v:,}" for k, v in types.most_common(8)))

    # 找空月：时间跨度内一个记录都没有的月份
    y0, m0 = map(int, min(months).split("-"))
    y1, m1 = map(int, max(months).split("-"))
    gap = []
    y, m = y0, m0
    while (y, m) <= (y1, m1):
        key = f"{y:04d}-{m:02d}"
        if key not in months:
            gap.append(key)
        m += 1
        if m > 12:
            y, m = y + 1, 1
    print(f"空月份     {('、'.join(gap)) if gap else '无，连续覆盖'}")

    print("\n逐月条数：")
    for k in sorted(months):
        bar = "█" * max(1, round(months[k] / max(months.values()) * 34))
        print(f"  {k} {months[k]:6,} {bar}")

    print("\n发言最多：" + "、".join(f"{k}({v})" for k, v in senders.most_common(8)))
    if gap:
        print("\n[!] 有空月份。若是「只迁了部分聊天记录」，回微信重迁；"
              "若是本来就没发消息，报告里该月会显示为缺月。")


def main():
    ap = argparse.ArgumentParser(description="规整聊天记录为标准 chat.csv")
    ap.add_argument("src", help="原始文件（csv / json / jsonl）")
    ap.add_argument("-o", "--out", help="输出路径，默认 data/chat.csv")
    ap.add_argument("--map", action="append", default=[], metavar="标准列=实际列",
                    help="手工指定列名映射，可重复")
    ap.add_argument("--check", action="store_true", help="只体检，不写文件")
    args = ap.parse_args()

    src = pathlib.Path(args.src).expanduser()
    if not src.exists():
        raise SystemExit(f"[FAIL] 文件不存在: {src}")

    overrides = {}
    for kv in args.map:
        if "=" not in kv:
            raise SystemExit(f"[FAIL] --map 格式应为 标准列=实际列，收到: {kv}")
        k, v = kv.split("=", 1)
        overrides[k.strip()] = v.strip()

    rows, fieldnames = read_any(src)
    print(f"读入 {len(rows):,} 行，原始列名：{'、'.join(fieldnames)}")

    # 已经是标准格式，直接体检
    if args.check and all(c in fieldnames for c in ("时间", "发送者", "内容")):
        check(rows)
        return

    colmap = detect_columns(fieldnames, overrides)
    miss = [c for c in ("时间", "发送者", "内容") if c not in colmap]
    if miss:
        raise SystemExit(
            f"[FAIL] 认不出这些列：{'、'.join(miss)}\n"
            f"       现有列名：{'、'.join(fieldnames)}\n"
            f"       用 --map 时间=xxx --map 发送者=xxx --map 内容=xxx 指定"
        )
    print("列映射   " + "  ".join(f"{k}←{v}" for k, v in colmap.items()))

    out_rows = []
    for r in rows:
        t = norm_time(str(r.get(colmap["时间"], "")))
        if not t or len(t) < 10:
            continue
        raw_type = r.get(colmap["类型"], "") if "类型" in colmap else ""
        out_rows.append({
            "时间": t,
            "发送者": str(r.get(colmap["发送者"], "") or "").strip(),
            "类型": norm_type(str(raw_type or "")),
            "内容": str(r.get(colmap["内容"], "") or "").strip(),
        })

    dropped = len(rows) - len(out_rows)
    out_rows.sort(key=lambda x: x["时间"])

    check(out_rows)

    if args.check:
        return

    out = pathlib.Path(args.out or "data/chat.csv")
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["时间", "发送者", "类型", "内容"])
        w.writeheader()
        w.writerows(out_rows)
    print(f"\n[+] {out}（{len(out_rows):,} 行"
          + (f"，丢弃 {dropped} 行无有效时间" if dropped else "") + "）")


if __name__ == "__main__":
    main()
