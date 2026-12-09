#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从解密后的微信 4.x 库里提取群公告（每周工作要点）→ weekly_focus.json

只做一件事：把群公告正文拆成「周次 → 编号要点」。
这是整份材料的「权威重点标签」——比按消息条数统计可靠得多。

需要：能读到的明文库（先跑 macOS 导出链路，或任何能给出明文 .db 的工具）
依赖：zstandard（pip install zstandard）

用法：
  python3 scripts/extract_notices.py --db-dir data/decrypted/message \
      --chatroom 7647112906@chatroom -o data/weekly_focus.json

关于表名：微信 4.x 的群消息表名是 `Msg_` + md5(群ID)。所以只要给对
--chatroom，表名可以自己算出来，不用去库里翻。
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import pathlib
import re
import sqlite3
import sys

# 群公告在 4.x 里的 local_type：一个极大值，不是常见的 1/3/49
NOTICE_LOCAL_TYPE = 373662154801


def table_name(chatroom: str) -> str:
    return "Msg_" + hashlib.md5(chatroom.encode()).hexdigest()


def decompress(raw: bytes, ct: int) -> bytes:
    if ct != 4:
        return raw
    try:
        import zstandard
        return zstandard.ZstdDecompressor().decompress(raw)
    except Exception:
        return raw


def fetch_notices(db_dir: pathlib.Path, chatroom: str) -> list[dict]:
    """遍历 message_0/1/2... 多个分片库——长周期数据按时间滚动分散在多个库里，
    只读 message_0.db 会漏掉一半以上。"""
    dbs = sorted(db_dir.glob("message_[0-9]*.db"))
    if not dbs:
        raise SystemExit(
            f"[FAIL] 没找到消息库: {db_dir}/message_[0-9]*.db\n"
            f"       先完成解密；或改用 scripts/import_notices.py 从文本导入"
        )
    table = table_name(chatroom)
    rows = []
    for db in dbs:
        con = sqlite3.connect(str(db))
        con.text_factory = bytes
        try:
            rows += con.execute(
                f"select create_time,message_content,coalesce(WCDB_CT_message_content,0) "
                f"from {table} where local_type={NOTICE_LOCAL_TYPE}"
            ).fetchall()
        except sqlite3.OperationalError:
            pass          # 该分片没有这个群
        con.close()
    rows.sort(key=lambda r: r[0])
    print(f"扫 {len(dbs)} 个库（表 {table}），命中公告类消息 {len(rows)} 条")

    out, seen = [], set()
    for ts, c, ct in rows:
        raw = c if isinstance(c, bytes) else str(c).encode()
        s = decompress(raw, ct).decode("utf-8", "replace")
        if "<type>87</type>" not in s:
            continue
        # 正文在 datatype="1" 的 datadesc 里。注意必须用 \b 边界，
        # 原来写 <datatype="1" 匹配不到，白白丢了几十期。
        m = re.search(r'<dataitem\b[^>]*\bdatatype="1"[^>]*>.*?<datadesc>(.*?)</datadesc>',
                      s, re.S)
        if not m:
            continue
        body = m.group(1).strip()
        if "工作要点" not in body and "工作重点" not in body:
            continue
        if (ts, body) in seen:
            continue
        seen.add((ts, body))
        d = dt.datetime.fromtimestamp(ts)
        out.append({"ts": ts, "date": d.strftime("%Y-%m-%d"),
                    "time": d.strftime("%H:%M"), "body": body})
    return out


def parse_items(body: str) -> list[dict]:
    """把正文拆成编号要点。支持 1. / 1、/ 1． 三种编号。"""
    lines = [l.strip() for l in body.split("\n")]
    items, cur = [], None
    for l in lines:
        m = re.match(r"^(\d{1,2})[.．、]\s*(.+)$", l)
        if m:
            if cur:
                items.append(cur)
            cur = [int(m.group(1)), m.group(2), m.group(2)]
        elif cur is not None and l and not l.startswith("上级部门"):
            cur[2] += l
    if cur:
        items.append(cur)

    out = []
    for no, head, full in items:
        title = re.split(r"[。；;]", head)[0].strip()
        title = re.sub(r"^[\(（]一[)）]|^[一二三四五六七八九十]+[、\s]", "", title).strip()
        out.append({"no": no, "title": title[:56], "cat": None, "text": full.strip()})
    return out


def main():
    ap = argparse.ArgumentParser(description="提取群公告")
    ap.add_argument("--db-dir", default="data/decrypted/message", help="明文消息库目录")
    ap.add_argument("--chatroom", required=True, help="群 ID，如 7647112906@chatroom")
    ap.add_argument("-o", "--out", default="data/weekly_focus.json")
    args = ap.parse_args()

    notices = fetch_notices(pathlib.Path(args.db_dir).expanduser(), args.chatroom)
    print(f"取到群公告 {len(notices)} 条")

    res = []
    for nt in notices:
        d = dt.date.fromisoformat(nt["date"])
        mon = d - dt.timedelta(days=d.weekday())
        y, w, _ = mon.isocalendar()
        items = parse_items(nt["body"])
        head = nt["body"].split("\n")[0][:60]
        res.append({
            "date": nt["date"], "time": nt["time"],
            "year": y, "week": w, "week_start": mon.isoformat(),
            "headline": head, "items": items, "body": nt["body"],
        })
        print(f"  第 {w} 周 {nt['date']} {len(items)} 条要点 · {head[:34]}")

    out = pathlib.Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[+] {out}（{len(res)} 期）")

    # 缺期提醒：相邻两期间隔 > 9 天，多半是漏抓
    ds = [dt.date.fromisoformat(x["date"]) for x in res]
    gaps = [(a.isoformat(), (b - a).days) for a, b in zip(ds, ds[1:]) if (b - a).days > 9]
    if gaps:
        print("\n[!] 以下相邻两期超过 9 天，先确认是「本周没发」还是「漏抓」：")
        for d, k in gaps:
            print(f"    {d} 之后隔 {k} 天")


if __name__ == "__main__":
    main()
