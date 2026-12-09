#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从纯文本导入群公告 → weekly_focus.json（不需要解密库）

用在两种场合：
  1. Windows 上拿不到明文库，只能手工把群里每周的「工作要点」贴出来
  2. 想补几期漏抓的公告

支持两种输入：
  A. 一个目录，里面是若干 .txt，日期取文件名或首行
        data/notices/2026-11-03.txt
        data/notices/2026-11-10.txt
  B. 一个 .md，用 `## 2026-11-03` 这样的标题分节

正文格式跟微信里发的一致即可：
  1. 安全生产。排查燃气、校车、消防隐患。
  2. 医保征缴。完成率低于 85% 的村，本周必须清零。

用法：
  python3 scripts/import_notices.py data/notices -o data/weekly_focus.json
  python3 scripts/import_notices.py 公告合集.md -o data/weekly_focus.json
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from extract_notices import parse_items  # noqa: E402

DATE_RE = re.compile(r"(20\d\d)[-年/.](\d{1,2})[-月/.](\d{1,2})")


def grab_date(text: str, fallback_name: str = "") -> str:
    for src in (text[:200], fallback_name):
        m = DATE_RE.search(src)
        if m:
            y, mo, d = m.groups()
            return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}"
    return ""


def read_dir(d: pathlib.Path) -> list[tuple[str, str]]:
    out = []
    for f in sorted(d.glob("*.txt")) + sorted(d.glob("*.md")):
        body = f.read_text(encoding="utf-8", errors="replace")
        date = grab_date(body, f.stem)
        if not date:
            print(f"[!] 跳过（认不出日期）: {f.name}")
            continue
        out.append((date, body))
    return out


def read_md(f: pathlib.Path) -> list[tuple[str, str]]:
    text = f.read_text(encoding="utf-8", errors="replace")
    # 以 ## 或 # 开头的行作为分节，节内第一行若含日期就用它
    parts = re.split(r"\n(?=#{1,3}\s)", text)
    out = []
    for p in parts:
        head, _, rest = p.partition("\n")
        date = grab_date(head) or grab_date(rest[:120])
        if not date:
            continue
        out.append((date, rest.strip()))
    if not out:                      # 没有标题结构，当单期处理
        date = grab_date(text)
        if date:
            out.append((date, text))
    return out


def build(pairs: list[tuple[str, str]]) -> list[dict]:
    res = []
    seen = set()
    for date, body in sorted(pairs):
        if date in seen:
            print(f"[!] 重复日期 {date}，只保留第一条")
            continue
        seen.add(date)
        d = dt.date.fromisoformat(date)
        mon = d - dt.timedelta(days=d.weekday())
        y, w, _ = mon.isocalendar()
        items = parse_items(body)
        if not items:
            print(f"[!] {date} 没解析出编号要点，检查是不是忘了写「1.」「2.」")
            continue
        head = body.split("\n")[0][:60]
        res.append({
            "date": date, "time": "09:00",
            "year": y, "week": w, "week_start": mon.isoformat(),
            "headline": head, "items": items, "body": body,
        })
    return res


def main():
    ap = argparse.ArgumentParser(description="从文本导入群公告")
    ap.add_argument("src", help="公告目录 或 单个 md 文件")
    ap.add_argument("-o", "--out", default="data/weekly_focus.json")
    args = ap.parse_args()

    src = pathlib.Path(args.src).expanduser()
    if not src.exists():
        raise SystemExit(f"[FAIL] 不存在: {src}")
    pairs = read_dir(src) if src.is_dir() else read_md(src)
    if not pairs:
        raise SystemExit("[FAIL] 一期都没认出来。目录模式下文件名要带日期，"
                         "如 2026-11-03.txt")

    res = build(pairs)
    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[+] {out}（{len(res)} 期，{res[0]['date']} ~ {res[-1]['date']}）")
    for x in res:
        print(f"    {x['date']} 第{x['week']}周 {len(x['items'])} 条 · {x['headline'][:40]}")


if __name__ == "__main__":
    main()
