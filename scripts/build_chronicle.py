#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""月志渲染 / month chronicle

一份月报不该只有一个关键词。把一个月拆成四块：

  ① 战役板  —— 本月在打哪几仗（周公告口径 + 群内证据 + 起止 + 公告原文）
  ② 领导在场 —— 班子成员这个月具体做了什么（原文，按人聚合）
  ③ 公告之外 —— 公告没写、但群里真实发生的事（招商 / 项目 / 突发）
  ④ 底噪    —— 值班、打卡、图片，一行带过

用法：
  python3 scripts/build_chronicle.py                # 全部月份 + 合订本
  python3 scripts/build_chronicle.py 2026-11        # 只打印这几月的生成日志
"""
from __future__ import annotations

import html
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from _common import load_config, paths, pop_config_arg  # noqa: E402

E = html.escape

# 由 load() 填充
C = {}
FONT_TITLE = FONT_BODY = FONT_MONO = ""
STATE_COLOR = {"新起": "accent", "持续": "main", "收尾": "stone", "单月": "gold"}

_glob = {}


def n(x):
    return f"{x:,}"


def load(cfg):
    global C, FONT_TITLE, FONT_BODY, FONT_MONO
    C = cfg["_theme"]
    f = cfg["_fonts"]
    FONT_TITLE, FONT_BODY, FONT_MONO = f["title"], f["body"], f["mono"]

    p = paths(cfg)["profile"]
    if not p.exists():
        raise SystemExit(f"[FAIL] 找不到分析结果: {p}\n       先跑 scripts/profile_month.py")
    d = json.loads(p.read_text(encoding="utf-8"))
    meta = d["_meta"]
    _glob["meta"] = meta
    _glob["board"] = meta.get("board") or {}
    _glob["order"] = meta.get("board_order") or list(_glob["board"].keys())
    _glob["org"] = meta.get("org") or ""
    _glob["group"] = meta.get("group") or ""
    _glob["beyond_kw"] = cfg["beyond_kw"]
    return d


def board_rank(name):
    order = _glob["order"]
    return order.index(name) if name in order else 99


# ---------------------------------------------------------------- 判断句
def headline(r):
    """判断句只说两件事：今年新增了什么，哪些是照例。

    这是「复盘」和「统计」的区别。不写关键词概括——一个词压不住一个月。
    """
    camp = [c for c in r["campaigns"] if not c["standing"]]
    fresh = [c for c in camp if not c["cycle"]]
    same = [c for c in camp if c["cycle"]]
    fresh.sort(key=lambda x: (-x["evidence"], x["first"]))

    bits = []
    if fresh:
        bits.append("、".join(c["name"] for c in fresh[:2]) + " 今年才单列条目")
    if same:
        bits.append("、".join(c["name"] for c in same[:3]) + " 去年同月也做")

    out = set()
    for who, acts in r["leaders"].items():
        for a in acts:
            if any(k in a["text"] for k in ("考察", "座谈", "踏勘", "招商", "客商")):
                out.add(a["text"])
    if out:
        bits.append(f"对外接待 {len(out)} 场")
    return "；".join(bits) if bits else "本月以常规运转为主"


# ---------------------------------------------------------------- 战役板
def campaign_board(r):
    camp = [c for c in r["campaigns"] if not c["standing"]]
    stand = [c for c in r["campaigns"] if c["standing"]]
    camp.sort(key=lambda c: (bool(c["cycle"]), -c["evidence"]))

    cards = []
    n_camp = len(camp)
    for idx, c in enumerate(camp):
        is_new = not c["cycle"]
        tone = "accent" if is_new else "main"
        color = C[tone]
        soft = C[tone + "_soft"]
        # 奇数张时最后一张占满两栏，否则会露出半格底色
        cls = "camp wide" if (n_camp % 2 == 1 and idx == n_camp - 1) else "camp"
        span = c["first"][5:].replace("-", "/")
        if c["last"] != c["first"]:
            span += " — " + c["last"][5:].replace("-", "/")

        tag = "今年新立条目" if is_new else (c["cycle"] or "年度同月亦有")
        st = STATE_COLOR.get(c["state"], "stone")
        src = (f'<cite>—— {c["notice_date"][5:].replace("-", "/")} 周公告</cite>'
               if c["notice_text"] else "")
        quote = (f'<p class="q">{E(c["notice_text"])}</p>{src}'
                 if c["notice_text"] else "")

        cards.append(f"""
      <div class="{cls}" style="--c:{color};--cs:{soft}">
        <div class="camp-top">
          <span class="badge">{tag}</span>
          <span class="state c-{st}">{c['state']}</span>
          <span class="camp-span">{span}</span>
        </div>
        <h3>{E(c['name'])}</h3>
        {quote}
        <div class="camp-meta">
          <b>{c['weeks_month']}</b> 期点名
          <span class="dot">·</span>
          群内 <b>{c['evidence']}</b> 条
          <span class="dot">·</span>
          累计 {c['weeks']} 期
        </div>
      </div>""")

    if stand:
        s = "、".join(f"{E(c['name'])}（本月 {c['weeks_month']} 期）" for c in stand)
        cards.append(f"""
      <div class="camp standing">
        <div class="camp-top"><span class="badge ghost">常设</span>
        <span class="camp-span">每期公告固定栏目 · 属背景板，不占重点</span></div>
        <p class="stand-txt">{s}</p>
      </div>""")

    return "\n".join(cards)


# ---------------------------------------------------------------- 领导在场
def leader_block(r):
    """同一条原文只出现一次，挂在文本中最先提到的人名下；
    其他在场的人只在末尾用「同场」标注，避免重复占版面。"""
    board = _glob["board"]
    seen = set()
    per = {}
    for who, acts in r["leaders"].items():
        for a in acts:
            key = a["text"]
            if key in seen:
                continue
            seen.add(key)
            first = next((x for x in a["who"] if x in board), a["who"][0])
            per.setdefault(first, []).append(a)

    if not per:
        return '<p class="empty">本月领导活动记录较少</p>'

    order = sorted(per.items(), key=lambda x: (-len(x[1]), board_rank(x[0])))
    cols = []
    for who, acts in order:
        title = board.get(who, "")
        lis = []
        for a in sorted(acts, key=lambda x: x["date"]):
            others = [x for x in a["who"] if x != who]
            same = f'<em>同场 {E("、".join(others))}</em>' if others else ""
            lis.append(
                f'<li><span class="d">{a["date"][5:].replace("-", "/")}</span>'
                f'{E(a["text"])}{same}</li>'
            )
        cols.append(f"""
      <div class="lead">
        <div class="lead-h"><b>{E(who)}</b><span>{E(title)}</span><i>{len(acts)}</i></div>
        <ul>{"".join(lis)}</ul>
      </div>""")
    return "\n".join(cols)


# ---------------------------------------------------------------- 公告之外
def beyond_block(r):
    """公告没点名、但群里真实发生的事。同一条只留一次。"""
    kws = _glob["beyond_kw"]
    hits, seen = [], set()
    for who, acts in r["leaders"].items():
        for a in acts:
            t = a["text"]
            if t in seen:
                continue
            if any(k in t for k in kws):
                seen.add(t)
                hits.append((a["date"], who, t))
    if not hits:
        return ""
    hits.sort()
    lis = "".join(
        f'<li><span class="d">{d[5:].replace("-", "/")}</span>{E(t)}</li>'
        for d, w, t in hits[:8]
    )
    return f"""
    <section class="blk">
      <h2>公告之外<span>周公告没写进条目，但群里确实发生了</span></h2>
      <ul class="beyond">{lis}</ul>
    </section>"""


# ---------------------------------------------------------------- 底噪
def noise_line(r):
    z = r["noise"]
    items = []
    for k, label in (("值班安排", "值班排班"), ("打卡提醒", "打卡提醒"),
                     ("收到", "「收到」应答"), ("纯图片", "无文字图片"),
                     ("视频", "视频"), ("寒暄", "节日寒暄")):
        if z.get(k):
            items.append(f"{label} {n(z[k])} 条")
    return " · ".join(items) or "无"


# ---------------------------------------------------------------- 样式
def build_css():
    """主题色与字体全部来自 config；这里只写布局。

    字号是有意的：正文 15.5px、行距 1.85。小字密排读起来像后台报表，
    不像一份能给人看的材料。
    """
    c = C
    return f"""
*{{box-sizing:border-box;margin:0;padding:0}}
body{{background:{c['paper']};color:{c['ink']};font-family:{FONT_BODY};
  font-size:15.5px;line-height:1.85;-webkit-font-smoothing:antialiased}}
.page{{max-width:940px;margin:0 auto;padding:72px 56px 96px}}
h1,h2,h3{{font-family:{FONT_TITLE};font-weight:600;letter-spacing:.01em}}

.hero{{border-bottom:2px solid {c['ink']};padding-bottom:34px}}
.kicker{{font-size:12.5px;letter-spacing:.22em;color:{c['stone']};margin-bottom:18px}}
.hero-row{{display:flex;align-items:flex-end;gap:32px}}
.hero h1{{font-size:74px;line-height:1;letter-spacing:-.02em}}
.hero h1 small{{font-size:22px;color:{c['stone']};margin-left:10px;font-family:{FONT_BODY}}}
.hero-judge{{font-size:19px;line-height:1.6;color:{c['main']};font-weight:500;
  border-left:3px solid {c['main']};padding-left:16px;margin-left:auto;max-width:430px}}
.figs{{display:flex;gap:0;margin-top:30px;border-top:1px solid {c['rule']}}}
.fig{{flex:1;padding:18px 0 0;border-right:1px solid {c['rule']}}}
.fig:last-child{{border-right:0}}
.fig b{{display:block;font-family:{FONT_MONO};font-size:27px;font-weight:500;
  letter-spacing:-.02em}}
.fig span{{font-size:12.5px;color:{c['stone']};letter-spacing:.04em}}

.blk{{margin-top:56px}}
.blk>h2{{font-size:23px;padding-bottom:12px;border-bottom:1px solid {c['ink']};
  display:flex;align-items:baseline;gap:14px}}
.blk>h2 span{{font-size:12.5px;color:{c['faint']};font-family:{FONT_BODY};
  font-weight:400;letter-spacing:.02em}}

.camps{{display:grid;grid-template-columns:1fr 1fr;gap:1px;background:{c['rule']};
  margin-top:1px}}
.camp{{background:{c['paper']};padding:22px 24px 20px;position:relative}}
.camp:before{{content:"";position:absolute;left:0;top:0;bottom:0;width:4px;
  background:var(--c)}}
.camp-top{{display:flex;align-items:center;gap:10px;margin-bottom:9px}}
.badge{{font-size:11px;letter-spacing:.08em;color:#fff;
  background:var(--c);padding:3px 9px;border-radius:2px;font-weight:500}}
.badge.ghost{{color:{c['stone']};background:#efece4}}
.state{{font-size:11.5px;color:{c['faint']}}}
.state.c-accent{{color:{c['accent']}}}
.state.c-main{{color:{c['main']}}}
.camp-span{{margin-left:auto;font-family:{FONT_MONO};font-size:11.5px;color:{c['faint']}}}
.camp h3{{font-size:22px;margin-bottom:10px}}
.camp .q{{font-size:13.5px;line-height:1.75;color:#4a463f;
  border-left:2px solid var(--cs);padding-left:12px;margin-bottom:5px}}
.camp cite{{display:block;font-style:normal;font-size:11px;
  color:{c['faint']};padding-left:14px;margin-bottom:12px}}
.camp-meta{{font-size:13px;color:{c['stone']};padding-top:11px;
  border-top:1px solid {c['rule']}}}
.camp-meta b{{color:var(--c);font-family:{FONT_MONO};font-size:15px}}
.camp-meta .dot{{margin:0 6px;color:{c['rule']}}}
.camp.standing{{grid-column:1/-1;--c:{c['faint']};background:#f4f1ea}}
.camp.wide{{grid-column:1/-1}}
.camp.standing:before{{background:{c['rule']}}}
.stand-txt{{font-size:14px;color:{c['stone']};margin-top:2px}}

.leads{{margin-top:1px;column-count:2;column-gap:44px}}
.lead{{break-inside:avoid;padding:20px 0;border-bottom:1px solid {c['rule']}}}
.lead-h{{display:flex;align-items:baseline;gap:9px;margin-bottom:7px}}
.lead-h b{{font-family:{FONT_TITLE};font-size:19px;font-weight:600}}
.lead-h span{{font-size:11.5px;color:{c['stone']};letter-spacing:.04em}}
.lead-h i{{margin-left:auto;font-family:{FONT_MONO};font-size:11.5px;
  font-style:normal;color:{c['faint']}}}
.lead ul{{list-style:none}}
.lead li{{font-size:15px;line-height:1.8;padding-left:46px;position:relative;
  margin-bottom:9px;color:#2c2a26}}
.lead li .d{{position:absolute;left:0;top:.28em;font-family:{FONT_MONO};
  font-size:11px;color:{c['faint']}}}
.lead li em{{font-style:normal;font-size:10.5px;color:#bdb6ab;
  margin-left:7px;white-space:nowrap}}

.beyond{{list-style:none;margin-top:18px}}
.beyond li{{font-size:15.5px;padding:11px 0 11px 64px;position:relative;
  border-bottom:1px solid {c['rule']};color:#2c2a26}}
.beyond li:last-child{{border-bottom:0}}
.beyond li .d{{position:absolute;left:0;top:12px;font-family:{FONT_MONO};
  font-size:12px;color:{c['accent']}}}

.noise{{margin-top:56px;padding-top:18px;border-top:1px solid {c['rule']};
  font-size:12.5px;color:{c['faint']};line-height:1.9}}
.noise b{{color:{c['stone']};font-weight:500}}
.empty{{color:{c['faint']};font-size:14px;padding:20px 0}}

@media (max-width:760px){{
  .page{{padding:40px 22px 64px}}
  .hero h1{{font-size:52px}}
  .hero-row{{flex-direction:column;align-items:flex-start;gap:18px}}
  .hero-judge{{margin-left:0;max-width:none}}
  .camps{{grid-template-columns:1fr}}
  .leads{{column-count:1}}
  .figs{{flex-wrap:wrap}}
  .fig{{flex:1 1 45%;border-right:0}}
}}
@media print{{
  body{{background:#fff}}
  .page{{max-width:none;padding:0}}
  .sheet{{page-break-after:always}}
}}
"""


def render(m, r, css):
    y, mo = m[:4], int(m[5:7])
    judge = headline(r)
    nb = sum(1 for who, acts in r["leaders"].items() for _ in acts)
    kick = f"{_glob['org']}{_glob['group']} · 月度剖面" if _glob["org"] else "月度剖面"

    return f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{y} 年 {mo} 月 · 月志</title><style>{css}</style></head><body>
<main class="page">

  <header class="hero">
    <p class="kicker">{E(kick)}</p>
    <div class="hero-row">
      <h1>{mo}<small>月 · {y}</small></h1>
      <p class="hero-judge">{E(judge)}</p>
    </div>
    <div class="figs">
      <div class="fig"><b>{r['days_recorded']}</b><span>天有记录</span></div>
      <div class="fig"><b>{n(r['clean_texts'])}</b><span>条有效工作记录</span></div>
      <div class="fig"><b>{r['notice_count']}</b><span>期周公告</span></div>
      <div class="fig"><b>{nb}</b><span>条领导活动</span></div>
      <div class="fig"><b>{len([c for c in r['campaigns'] if not c['standing']])}</b><span>个专项战役</span></div>
    </div>
  </header>

  <section class="blk">
    <h2>本月战役<span>周公告点名的专项，及其群内执行量</span></h2>
    <div class="camps">
{campaign_board(r)}
    </div>
  </section>

  <section class="blk">
    <h2>领导在场<span>班子成员本月在群里的实际行踪，原文</span></h2>
    <div class="leads">
{leader_block(r)}
    </div>
  </section>

{beyond_block(r)}

  <p class="noise"><b>底噪</b>（不计入工作事项）：{noise_line(r)}</p>

</main></body></html>"""


def main():
    argv, cfg_path = pop_config_arg(sys.argv[1:])
    cfg = load_config(cfg_path)
    d = load(cfg)
    css = build_css()

    outdir = paths(cfg)["outdir"]
    outdir.mkdir(parents=True, exist_ok=True)

    allmonths = sorted(k for k in d if not k.startswith("_"))
    if not allmonths:
        raise SystemExit("[FAIL] month_profile.json 里没有月份数据")

    show = set(argv) if argv else set(allmonths)
    book = []
    for m in allmonths:
        html_text = render(m, d[m], css)
        (outdir / f"月志-{m}.html").write_text(html_text, encoding="utf-8")
        if m in show:
            print(f"[+] 月志-{m}.html")
        book.append((m, html_text))

    parts = []
    for m, html_text in book:
        body = html_text.split("<body>", 1)[1].rsplit("</body>", 1)[0]
        parts.append(f'<div class="sheet">{body}</div>')

    bookhtml = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>月志合订</title><style>{css}
.sheet{{page-break-after:always;border-bottom:1px solid {C['rule']}}}
.sheet:last-child{{border-bottom:0}}
</style></head><body>{''.join(parts)}</body></html>"""
    (outdir / "月志-合订.html").write_text(bookhtml, encoding="utf-8")
    print(f"[+] 月志-合订.html（{len(book)} 个月）")
    print(f"-> {outdir}")


if __name__ == "__main__":
    main()
