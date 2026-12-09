#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从群记录反推班子名单 —— 新单位冷启动用。

场景：换了一个单位（乡镇→街道、A镇→B街道），手上一时拿不到通讯录，
或者通讯录是旧的。但只要有群记录，班子名单大部分能自己浮出来。

原理是「种子驱动」，不靠通用人名识别（中文人名没有词边界，直接正则
抽会抽出一堆「党政办」「各村」）：

  1. 先用强边界抓种子：
     · 值班模板  「带班领导：王建国　值班领导：孙涛」——每周轮换一次，
       轮值的人必然是班子成员，这是最好的名单来源
     · 职务紧邻  「王建国书记」「由陈志远镇长带队」——姓名和职务互相印证
  2. 再用种子去全文统计：被 @ 次数、出现在「带队/强调/要求」句里的次数
  3. 交叉验证：同时命中两类以上信号的，权重叠加

输出两份东西：
  · board_candidates.json  —— 候选名单 + 每人的证据，供人工核对
  · 屏幕上打印一段可直接粘进 config 的 board 片段

用法：
  # 基本用法：看名单
  python3 scripts/discover_board.py --chat data/chat.csv

  # 落盘 + 生成配置片段
  python3 scripts/discover_board.py --chat data/chat.csv -o data/board_candidates.json

  # 单位是街道（职务体系不同，默认按乡镇+街道合并识别，加这个只是提示语更准）
  python3 scripts/discover_board.py --chat data/chat.csv --org-type street
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from _common import banner, read_chat  # noqa: E402

# Windows 控制台默认 GBK，打中文会炸
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass


# ---------------------------------------------------------------- 职务词表
# 长词在前：不这样排，「副镇长」会被切成「镇长」，「党工委书记」会剩下「书记」
TITLES = [
    # 街道口径
    "党工委副书记", "党工委书记", "党工委委员", "纪工委书记",
    "办事处副主任", "办事处主任", "人大工委主任", "人大工委副主任",
    "综合行政执法队队长", "便民服务中心主任", "网格化服务管理中心主任",
    # 乡镇口径
    "党委副书记", "党委书记", "副镇长", "镇长", "乡长", "副乡长",
    "人大副主席", "人大主席", "纪委书记", "武装部长", "武装部副部长",
    "组织委员", "宣传委员", "政法委员", "统战委员", "党委委员",
    "主任科员", "副主任科员",
    # 通用短词，放最后
    "副书记", "副主任", "主任", "书记", "主席", "部长", "队长", "所长", "站长", "委员",
]

# 姓氏表（覆盖绝大多数汉语姓氏，够用）
SURNAMES = set(
    "王李张刘陈杨黄赵吴周徐孙马朱胡郭何高林罗郑梁谢宋唐许韩冯邓曹彭曾肖田董袁潘于蒋蔡余杜叶程苏魏吕丁任沈姚卢姜崔钟谭陆汪范金石廖贾夏韦付方白邹孟熊秦邱江尹薛闫段雷侯龙史陶黎贺顾毛郝龚邵万钱严覃武戴莫孔向汤"
    "欧阳司马上官诸葛"
)

# 明显不是人名的 2-3 字组合（机构、行政单元、泛指）
NOT_NAME = set(
    """
    党政办 党建办 综合办 平安办 执法队 财政所 派出所 卫生院 中心校 社区 村委 村支部
    全镇 全街 全县 全区 各村 各社区 各位 大家 我们 你们 他们 领导 干部 同志 老板
    今天 明天 昨天 上午 下午 晚上 本周 下周 上周 本月 下月 今年 去年 明年
    工作 值班 带班 会议 通知 文件 台账 材料 报告 情况 问题 事项 任务 要求 安排
    """.split()
)

# 机构/单元后缀：以这些字结尾的两三字串，基本不是人名
ORG_SUFFIX = tuple("办室局科站所院校队组委中心公司集团社村部")

# 领导动作词（证明这个人是「说话算话」的那个）
LEAD_VERBS = re.compile(
    r"(陪同|带队|调度|调研|检查|督查|督导|慰问|接访|主持|出席|考察|走访|察看|推进|"
    r"部署|督办|召开|踏勘|指导|汇报|会见|座谈|强调|指出|要求|批示|过问)"
)

RE_VALUE = re.compile(
    r"(?:带班领导|值班领导|带班|值班)\s*[：:]\s*([^\s，。、；：:]{2,4})"
)
RE_DUTY = re.compile(r"值班人员\s*[：:]\s*([^\n]{2,40})")
RE_AT = re.compile(r"@\s*([\u4e00-\u9fa5]{2,4})")


def norm_title(t: str) -> str:
    """把职务归一到词表里的标准写法（取最长匹配）。"""
    for x in TITLES:
        if t == x or t.endswith(x):
            return x
    return t


def looks_like_name(s: str) -> bool:
    """粗筛：是不是像个人名。宁可放过，后面还有交叉验证兜。"""
    s = s.strip()
    if not (2 <= len(s) <= 4):
        return False
    if s in NOT_NAME:
        return False
    if any(ch.isdigit() or not ("\u4e00" <= ch <= "\u9fa5") for ch in s):
        return False
    if s.endswith(ORG_SUFFIX):
        return False
    if LEAD_VERBS.search(s):
        return False
    # 首字得是姓（复姓单独看前两字）
    return s[0] in SURNAMES or s[:2] in SURNAMES


def collect(rows: list[dict], org_type: str):
    """扫全量文本，收集各类信号。

    特别注意「带班领导/值班领导」和「值班人员」要分开：前者是班子成员
    （每天或每周轮一人），后者往往包含全体普通干部。混在一起会让候选名单
    从十几人膨胀到两三百人，把真正要看的领导淹掉。
    """
    value_seeds = Counter()      # 带班领导 / 值班领导 —— 班子
    staff_seeds = Counter()      # 值班人员 —— 普通干部，只作弱证据
    value_rotation = []          # 按时间排的带班记录
    title_hits = defaultdict(Counter)   # 姓名 -> 职务 -> 次数
    at_hits = Counter()
    act_hits = Counter()
    last_seen = {}               # 姓名 -> 最后一次出现日期（判断是否仍在任）
    samples = defaultdict(list)  # 姓名 -> 原文证据

    title_re = "|".join(re.escape(t) for t in TITLES)
    pre_re = re.compile(rf"([\u4e00-\u9fa5]{{2,3}})({title_re})")
    post_re = re.compile(rf"({title_re})([\u4e00-\u9fa5]{{2,3}})")

    for r in rows:
        t = (r.get("内容") or "").strip().replace("\n", " ")
        if not t or r.get("类型") not in ("文本", ""):
            continue
        date = (r.get("时间") or "")[:10]

        # 信号 A：值班模板（领导与普通干部分开记）
        for m in RE_VALUE.finditer(t):
            n = m.group(1)
            if looks_like_name(n):
                value_seeds[n] += 1
                last_seen[n] = max(last_seen.get(n, ""), date)
                if "带班" in m.group(0):
                    value_rotation.append((date, n))
        dm = RE_DUTY.search(t)
        if dm:
            for part in re.split(r"[、，,／/\s]+", dm.group(1)):
                if looks_like_name(part):
                    staff_seeds[part] += 1
                    last_seen[part] = max(last_seen.get(part, ""), date)

        # 信号 B：姓名 + 职务 / 职务 + 姓名
        for m in pre_re.finditer(t):
            n, ti = m.group(1), m.group(2)
            if looks_like_name(n):
                title_hits[n][norm_title(ti)] += 1
                last_seen[n] = max(last_seen.get(n, ""), date)
                if len(samples[n]) < 3:
                    samples[n].append(t[:90])
        for m in post_re.finditer(t):
            ti, n = m.group(1), m.group(2)
            if looks_like_name(n):
                title_hits[n][norm_title(ti)] += 1
                last_seen[n] = max(last_seen.get(n, ""), date)

        # 信号 C：被 @
        for m in RE_AT.finditer(t):
            n = m.group(1)
            if looks_like_name(n):
                at_hits[n] += 1

        # 信号 D：出现在领导动作句里的（限短句，长文里人名是顺带提的）
        if len(t) <= 120:
            for m in LEAD_VERBS.finditer(t):
                head = t[: m.start()]
                for n in set(re.findall(r"[\u4e00-\u9fa5]{2,3}", head[-6:])):
                    if looks_like_name(n) and (n in title_hits or n in value_seeds):
                        act_hits[n] += 1

    return value_seeds, staff_seeds, value_rotation, title_hits, at_hits, act_hits, last_seen, samples


def score_all(value_seeds, staff_seeds, title_hits, at_hits, act_hits, last_seen):
    """加权汇总。系数是按灰汤那份数据试出来的，量级不重要，排序才重要。"""
    people = set(value_seeds) | set(staff_seeds) | set(title_hits) | set(at_hits) | set(act_hits)
    out = []
    for n in people:
        s = 0.0
        ev = []
        v = value_seeds.get(n, 0)
        if v:
            s += min(v, 10) * 1.5          # 带班/值班领导是最强证据
            ev.append(f"带班/值班领导 {v} 次")
        st = staff_seeds.get(n, 0)
        if st:
            s += min(st, 10) * 0.3         # 只是值班人员，弱证据
            ev.append(f"值班人员 {st} 次")
        th = title_hits.get(n)
        if th:
            total = sum(th.values())
            s += min(total, 8) * 1.2
            top = th.most_common(1)[0][0]
            ev.append(f"「{n}{top}」类表述 {total} 次")
        a = at_hits.get(n, 0)
        if a:
            s += min(a, 10) * 0.6
            ev.append(f"被 @ {a} 次")
        c = act_hits.get(n, 0)
        if c:
            s += min(c, 10) * 0.5
            ev.append(f"出现在带队/强调类句中 {c} 次")
        # 交叉命中加分：两类以上独立信号同时指向，可信度高
        kinds = sum(1 for x in (v, st, th, a, c) if x)
        if kinds >= 3:
            s += 3
        elif kinds == 2:
            s += 1
        # 只在值班人员表里出现过、没有任何职务/动作信号 → 极可能是普通干部
        tier = "班子" if v else ("干部" if st else "存疑")
        out.append({
            "name": n,
            "score": round(s, 1),
            "tier": tier,
            "kinds": kinds,
            "last_seen": last_seen.get(n, ""),
            "title_guess": (th.most_common(1)[0][0] if th else ""),
            "title_votes": dict(th.most_common(4)) if th else {},
            "evidence": ev,
        })
    out.sort(key=lambda x: (-x["score"], -x["kinds"], x["name"]))
    return out


def rotation_summary(pairs):
    """带班情况汇总。

    不再输出「连续段」——实测很多单位是每天轮一人，连续段就是逐日交替，
    看着像流水账没有信息量。改成按人聚合：谁带班多少天、从哪天到哪天，
    这样一眼能看出班子规模和轮换节奏。
    """
    per = defaultdict(list)
    for d, n in pairs:
        if d:
            per[n].append(d)
    rows = []
    for n, ds in per.items():
        ds.sort()
        rows.append({
            "name": n,
            "days": len(ds),
            "from": ds[0],
            "to": ds[-1],
        })
    rows.sort(key=lambda x: (-x["days"], x["name"]))
    return rows


def title_rank_key(title: str) -> int:
    """按职务高低给个粗略排序，方便 board_order。"""
    order = ["党工委书记", "党委书记", "办事处主任", "镇长", "乡长",
             "党工委副书记", "党委副书记", "人大工委主任", "人大主席",
             "纪工委书记", "纪委书记", "武装部长",
             "办事处副主任", "副镇长", "副乡长", "人大副主席",
             "党工委委员", "党委委员", "组织委员", "宣传委员", "政法委员", "统战委员",
             "主任科员", "副主任科员", "主任", "副主任"]
    for i, x in enumerate(order):
        if title == x:
            return i
    return 99


def main() -> int:
    ap = argparse.ArgumentParser(description="从群记录反推班子名单")
    ap.add_argument("--chat", required=True, help="标准格式 chat.csv")
    ap.add_argument("-o", "--out", help="候选名单 JSON 输出路径")
    ap.add_argument("--org-type", choices=["town", "street"], default="town",
                    help="单位类型，影响提示语（职务词表两者都认）")
    ap.add_argument("--min-score", type=float, default=3.0, help="低于此分不进建议名单")
    ap.add_argument("--recent", type=int, default=0,
                    help="只看最近 N 天仍在活动的人（判断现任班子用；0=不限）")
    ap.add_argument("--top", type=int, default=20, help="打印前 N 个候选")
    args = ap.parse_args()

    rows = read_chat(Path(args.chat))
    banner(f"读取 {len(rows)} 条消息")

    value_seeds, staff_seeds, value_rotation, title_hits, at_hits, act_hits, last_seen, samples = collect(
        rows, args.org_type
    )
    cands = score_all(value_seeds, staff_seeds, title_hits, at_hits, act_hits, last_seen)
    officers = [c for c in cands if c["tier"] == "班子"]

    # 只在最近 N 天还露过面的人，才算现任
    cutoff = ""
    if args.recent:
        dates = [d for d in last_seen.values() if d]
        if dates:
            import datetime as _dt
            newest = _dt.date.fromisoformat(max(dates))
            cutoff = (newest - _dt.timedelta(days=args.recent)).isoformat()
            officers = [c for c in officers if c["last_seen"] >= cutoff]
            cands = [c for c in cands if c["last_seen"] >= cutoff]

    unit = "街道" if args.org_type == "street" else "乡镇"
    print()
    scope = f"最近 {args.recent} 天（{cutoff} 之后）仍在活动" if cutoff else "全时段"
    print(f"一、班子候选（{unit}口径，{scope}）—— 共 {len(officers)} 人")
    print("=" * 72)
    for c in officers[: args.top]:
        title = c["title_guess"] or "职务未明"
        print(f"{c['score']:>5.1f}  {c['name']:<4} {title:<10} [{c['kinds']} 类信号]  末次 {c['last_seen']}")
        for e in c["evidence"]:
            print(f"        · {e}")
    print("=" * 72)

    others = [c for c in cands if c["tier"] != "班子" and c["score"] >= args.min_score]
    if others:
        print()
        print(f"二、其他可能相关的人（只在职务/动作句里出现，{len(others)} 人，多为线办负责人）")
        for c in others[:10]:
            title = c["title_guess"] or "职务未明"
            print(f"      {c['name']:<4} {title:<10} {c['score']:>5.1f}")
        if len(others) > 10:
            print(f"      …… 另有 {len(others) - 10} 人，见 JSON")

    rot = rotation_summary(value_rotation)
    if rot:
        print()
        print(f"三、带班情况（{len(rot)} 人轮值，总 {sum(x['days'] for x in rot)} 天）")
        for x in rot[:10]:
            print(f"      {x['name']:<4} {x['days']:>3} 天   {x['from']} ~ {x['to']}")
        print()

    # 可直接粘进 config 的片段
    chosen = [c for c in officers if c["score"] >= args.min_score]
    board = {}
    for c in chosen:
        board[c["name"]] = c["title_guess"] or "职务待补"
    ordered = sorted(chosen, key=lambda c: (title_rank_key(c["title_guess"]), -c["score"]))

    print("把下面这段放进 config 的 board / board_order（请人工核对一遍再粘）：")
    print("-" * 72)
    print('"board": ' + json.dumps(board, ensure_ascii=False, indent=2))
    print('"board_order": ' + json.dumps([c["name"] for c in ordered], ensure_ascii=False))
    print("-" * 72)
    print()
    print("注意：自动识别只认「值班模板 + 姓名职务紧邻」两类强信号，")
    print("      没在群里留过名字的领导不会出现。有通讯录的话，以通讯录为准。")

    if args.out:
        payload = {
            "_comment": "自动反推的班子候选，需人工核对。title_guess 是词频最高的职务，不等于真实分工。tier=班子 表示在带班/值班领导位置出现过。",
            "org_type": args.org_type,
            "candidates": cands,
            "value_rotation": rot,
            "suggest_board": board,
            "suggest_order": [c["name"] for c in ordered],
        }
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"已写入 {out}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
