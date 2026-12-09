#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""月度剖面 / month profile

把一个月的群记录拆成五层，供渲染层使用：

  noise    —— 打卡提醒、「收到」、值班安排模板、纯图片（不是工作）
  standing —— 全年每期都有的常设条目（背景板，不占重点）
  campaign —— 有起止的专项战役（公告口径 + 群内证据量）
  leader   —— 班子成员活动原文（这份材料里信息密度最高的部分）
  project  —— 重点项目推进轨迹

口径全部来自 config，代码里不写死任何一个业务名。

用法：
  python3 scripts/profile_month.py                      # 全部月份
  python3 scripts/profile_month.py 2026-11              # 单月
  python3 scripts/profile_month.py 2025-07 2026-11      # 区间
  python3 scripts/profile_month.py --config chronicle.config.json
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import pathlib
import re
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import (  # noqa: E402
    banner, compile_or, compile_pairs, load_config, months_from_focus,
    norm_title, parse_month_args, paths, pop_config_arg, read_chat,
)


# ---------------------------------------------------------------- 噪音识别
def classify_noise(rows, cfg):
    """返回 (干净行, 噪音计数)。

    噪音不参与任何统计，只留计数。这一步决定成败：不剥噪音，
    按条数排序永远是打卡和值班排第一，看不出任何重点。
    """
    min_han = cfg["min_han"]
    pats = compile_pairs(cfg["noise"])
    greet = compile_or(cfg["greet"])
    noise = collections.Counter()
    clean = []
    for r in rows:
        t = (r["内容"] or "").strip()
        typ = r["类型"]
        if typ == "图片":
            noise["纯图片"] += 1
            continue
        if typ != "文本":
            noise[typ] += 1
            continue
        if not t:
            noise["空文本"] += 1
            continue
        hit = None
        for pat, name in pats:
            if pat.search(t):
                hit = name
                break
        if hit:
            noise[hit] += 1
            continue
        if greet and greet.search(t) and len(t) < 40:
            noise["寒暄"] += 1
            continue
        if len(re.findall(r"[\u4e00-\u9fa5]", t)) < min_han:
            noise["符号/表情"] += 1
            continue
        clean.append(r)
    return clean, noise


# ---------------------------------------------------------------- 公告 → 战役
def make_canon(cfg):
    pairs = [(re.compile(p), name) for p, name in cfg["canon"]]

    def canon(t: str) -> str:
        n = norm_title(t)
        for pat, name in pairs:
            if pat.search(n):
                return name
        return n[:10]

    return canon


def load_focus(cfg):
    p = paths(cfg)["focus"]
    if not p.exists():
        raise SystemExit(
            f"[FAIL] 找不到周公告: {p}\n"
            f"       见 references/data-model.md「weekly_focus.json」一节"
        )
    focus = json.loads(p.read_text(encoding="utf-8"))
    canon = make_canon(cfg)
    for x in focus:
        for it in x.get("items", []):
            it["name"] = canon(it.get("title", ""))
    return focus


def build_campaigns(focus, cfg):
    """按公告口径，把每个条目还原成有起止的战役。

    连续块 = 相邻两次出现间隔 <= block_gap_days。默认 35 天，
    用来跨过偶尔缺发的一两周而不把一件事拆成两段。
    """
    gap = cfg["block_gap_days"]
    dates = sorted({x["date"] for x in focus})
    occ = collections.defaultdict(list)
    for x in focus:
        for it in x.get("items", []):
            occ[it["name"]].append(dt.date.fromisoformat(x["date"]))

    campaigns = []
    for name, ds in occ.items():
        ds = sorted(set(ds))
        block = [ds[0]]
        for d in ds[1:]:
            if (d - block[-1]).days <= gap:
                block.append(d)
            else:
                campaigns.append((name, block))
                block = [d]
        campaigns.append((name, block))

    total_weeks = max(1, len(dates))
    out = []
    for name, block in campaigns:
        out.append({
            "name": name,
            "first": block[0].isoformat(),
            "last": block[-1].isoformat(),
            "weeks": len(block),
            "dates": [d.isoformat() for d in block],
            "share": len(block) / total_weeks,
        })
    out.sort(key=lambda x: (x["first"], -x["weeks"]))
    return out


# ---------------------------------------------------------------- 证据量
def evidence_count(name: str, rows: list[dict], cfg) -> int:
    kws = cfg["evidence"].get(name)
    if not kws:
        return 0
    hit = 0
    for r in rows:
        t = r["内容"] or ""
        if any(k in t for k in kws):
            hit += 1
    return hit


def cycle_hint(name: str, month: str, allname: dict) -> str:
    """去年同月是否也出现过同一战役 —— 年度规律的核心证据。

    这是整个方法里最关键的一个判据：去年同月也有的是固定动作，
    去年没有的才是今年真正的变化。必须用同名的全部日期（跨连续块），
    不能用当前这一段，否则会把「去年 10 月也做过」误判成「今年新增」。
    """
    mo = month[5:7]
    ds = allname.get(name, [])
    prev = [d for d in ds if d[5:7] == mo and d[:4] < month[:4]]
    if prev:
        return f"{prev[0][:4]} 年同月亦有（{len(prev)} 期）"
    return ""


def campaign_state(c: dict, month: str) -> str:
    """战役在本月的状态：新起 / 持续 / 收尾 / 单月。"""
    ds = c["dates"]
    if not any(d.startswith(month) for d in ds):
        return ""
    before = [d for d in ds if d < month + "-01"]
    after = [d for d in ds if d >= month + "-32"]
    if not before and after:
        return "新起"
    if before and after:
        return "持续"
    if before and not after:
        return "收尾"
    return "单月"


# ---------------------------------------------------------------- 领导活动
def leader_acts(clean, cfg):
    """抓「某人 + 动词 + 事项」的整句。

    刻意不抽三元组：群里多是短句，整条呈现比拆成结构化字段信息更完整，
    也避免正则分组错位（试过，错得很离谱）。
    """
    board = cfg["board"]
    verb = compile_or(cfg["act_verbs"])
    maxlen = cfg["max_act_len"]
    out = []
    for r in clean:
        t = (r["内容"] or "").strip().replace("\n", " ")
        if len(t) > maxlen:
            continue
        who = [n for n in board if n in t]
        if not who:
            continue
        if "带班领导" in t or "值班领导" in t:
            continue
        if verb and not verb.search(t):
            continue
        out.append({
            "date": r["时间"][:10],
            "time": r["时间"][11:16],
            "who": who,
            "text": t,
            "reporter": r["发送者"],
        })
    return out


# ---------------------------------------------------------------- 项目
def find_projects(clean, cfg):
    suffix = cfg["project_suffix"]
    if not suffix:
        return collections.Counter(), collections.defaultdict(list)
    proj_re = re.compile(rf"([\u4e00-\u9fa5A-Za-z0-9]{{2,10}}?)(?:{suffix})")
    dirty = compile_or(cfg["project_dirty_head"])
    c = collections.Counter()
    where = collections.defaultdict(list)
    for r in clean:
        t = r["内容"] or ""
        for m in proj_re.finditer(t):
            name = dirty.sub("", m.group(0)) if dirty else m.group(0)
            if len(name) < 3:
                continue
            c[name] += 1
            where[name].append(r["时间"][:10])
    return c, where


# ---------------------------------------------------------------- 主流程
def profile(months, cfg):
    rows = read_chat(paths(cfg)["chat"])
    clean, noise_total = classify_noise(rows, cfg)
    focus = load_focus(cfg)
    campaigns = build_campaigns(focus, cfg)
    acts = leader_acts(clean, cfg)
    pc, pwhere = find_projects(clean, cfg)
    top_n = cfg["top_projects"]

    # 同名战役的全部出现日期（跨连续块），供年度同月判断
    ALLNAME = collections.defaultdict(list)
    for x in focus:
        for it in x.get("items", []):
            ALLNAME[it["name"]].append(x["date"])

    total_weeks = max(1, len({x["date"] for x in focus}))
    all_camp = collections.Counter()
    for c in campaigns:
        all_camp[c["name"]] += c["weeks"]

    skip = set(cfg["drop_campaigns"])
    standing_share = cfg["standing_share"]

    result = {}
    for m in months:
        mrows = [r for r in rows if r["时间"][:7] == m]
        mclean = [r for r in clean if r["时间"][:7] == m]
        _, mnoise = classify_noise(mrows, cfg)

        mfocus = [x for x in focus if x["date"][:7] == m]

        # 本月应有周数（周一数），用于判断「缺了几期公告」
        d0 = dt.date.fromisoformat(m + "-01")
        d1 = (d0.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
        mondays = sum(1 for i in range((d1 - d0).days + 1)
                      if (d0 + dt.timedelta(days=i)).weekday() == 0)

        items = []
        for x in mfocus:
            for it in x.get("items", []):
                items.append({"date": x["date"], "name": it["name"],
                              "title": it.get("title", ""), "text": it.get("text", "")})
        item_c = collections.Counter(i["name"] for i in items)

        # 每个战役在本月的公告原文（取最近一期，保留原话）
        ctext = {}
        for i in items:
            body = (i.get("text") or "").strip()
            if not body:
                continue
            k = i["name"]
            if k not in ctext or i["date"] > ctext[k]["date"]:
                ctext[k] = {"date": i["date"], "text": body}

        mc = []
        for c in campaigns:
            if c["name"] in skip:
                continue
            if not any(d.startswith(m) for d in c["dates"]):
                continue
            mc.append({**c,
                       "state": campaign_state(c, m),
                       "evidence": evidence_count(c["name"], mclean, cfg),
                       "weeks_month": len([d for d in c["dates"] if d.startswith(m)]),
                       "notice_text": ctext.get(c["name"], {}).get("text", ""),
                       "notice_date": ctext.get(c["name"], {}).get("date", ""),
                       "cycle": cycle_hint(c["name"], m, ALLNAME),
                       "standing": all_camp[c["name"]] / total_weeks >= standing_share})
        mc.sort(key=lambda x: (x["standing"], -x["weeks_month"]))

        lact = [a for a in acts if a["date"].startswith(m)]
        by_leader = collections.defaultdict(list)
        for a in lact:
            for n in a["who"]:
                by_leader[n].append(a)

        mp = []
        for name, ds in pwhere.items():
            k = len([d for d in ds if d.startswith(m)])
            if k >= 2:
                mp.append((name, k, ds))
        mp.sort(key=lambda x: -x[1])

        result[m] = {
            "month": m,
            "days_recorded": len({r["时间"][:10] for r in mrows}),
            "raw_msgs": len(mrows),
            "clean_texts": len(mclean),
            "noise": dict(mnoise),
            "notices": [{"date": x["date"],
                         "items": [it["name"] for it in x.get("items", [])]}
                        for x in mfocus],
            "notice_count": len(mfocus),
            "notice_gap": max(0, mondays - len(mfocus)),
            "item_rank": item_c.most_common(),
            "campaigns": mc,
            "leaders": {n: [{"date": a["date"], "text": a["text"], "who": a["who"]} for a in v]
                        for n, v in sorted(by_leader.items(), key=lambda x: -len(x[1]))},
            "projects": [{"name": n, "n": k, "dates": sorted(set(ds))}
                         for n, k, ds in mp[:top_n]],
        }

    standing = [{"name": n, "weeks": w, "share": w / total_weeks}
                for n, w in all_camp.items()
                if w / total_weeks >= standing_share and n not in skip]
    standing.sort(key=lambda x: -x["weeks"])

    result["_meta"] = {
        "months": months,
        "org": cfg.get("org", ""),
        "group": cfg.get("group", ""),
        "board": cfg["board"],
        "board_order": cfg["board_order"],
        "standing": standing,
        "campaigns_all": campaigns,
        "noise_global": dict(noise_total),
        "clean_total": len(clean),
        "config": cfg["_path"],
    }
    return result


def main():
    argv, cfg_path = pop_config_arg(sys.argv[1:])
    cfg = load_config(cfg_path)
    focus = load_focus(cfg)
    allm = months_from_focus(focus)
    months = parse_month_args(argv, allm)

    res = profile(months, cfg)
    out = paths(cfg)["profile"]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")

    meta = res["_meta"]
    print(f"配置 {meta['config']}")
    print(f"月份 {len(months)}: {months[0]} ~ {months[-1]}")
    print(f"干净文本 {meta['clean_total']} / 噪音 {sum(meta['noise_global'].values())}")
    print(f"常设条目 {len(meta['standing'])}: "
          + "、".join(f"{s['name']}({s['weeks']}期)" for s in meta["standing"]))
    print(f"战役 {len(meta['campaigns_all'])} 段")
    for m in months:
        r = res[m]
        top = "、".join(f"{n}×{c}" for n, c in r["item_rank"][:3])
        print(f"\n{m}  {r['days_recorded']}天 {r['clean_texts']}条 公告{r['notice_count']}期"
              + (f"（缺{r['notice_gap']}期）" if r["notice_gap"] else ""))
        print(f"   重点: {top}")
        print(f"   领导: " + "、".join(f"{n}·{len(v)}" for n, v in list(r["leaders"].items())[:6]))
    print(f"\n-> {out}")


if __name__ == "__main__":
    main()
