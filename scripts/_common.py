#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公共层：配置加载、路径解析、字体选择、平台适配。

这个文件是所有脚本的地基。改口径先改 config，不要改代码。
"""
from __future__ import annotations

import json
import os
import pathlib
import platform
import re
import sys

SKILL_ROOT = pathlib.Path(__file__).resolve().parent.parent

# ---------------------------------------------------------------- 字体
# 三个平台的可用字体差别很大。写死 macOS 的字体名，到 Windows 上会全变成
# Times New Roman 风格的兜底衬线，宋体的骨感完全丢掉。所以按平台给默认值。
FONT_PRESETS = {
    "darwin": {
        "title": '"Songti SC","Source Han Serif SC","Noto Serif SC",Georgia,serif',
        "body": '"PingFang SC","Hiragino Sans GB","Microsoft YaHei",system-ui,sans-serif',
        "mono": '"SF Mono",Menlo,Consolas,monospace',
    },
    "win32": {
        # Windows 自带宋体（SimSun），但思源宋体更接近设计意图；有就用，没有退 SimSun
        "title": '"Source Han Serif SC","Noto Serif SC","SimSun",serif',
        "body": '"Microsoft YaHei","PingFang SC",system-ui,sans-serif',
        "mono": 'Consolas,"Cascadia Mono",monospace',
    },
    "linux": {
        "title": '"Noto Serif CJK SC","Source Han Serif SC",serif',
        "body": '"Noto Sans CJK SC","Source Han Sans SC",sans-serif',
        "mono": '"DejaVu Sans Mono",monospace',
    },
}

# ---------------------------------------------------------------- 默认主题
DEFAULT_THEME = {
    "paper": "#faf8f4",
    "ink": "#1a1a18",
    "stone": "#6f6a61",
    "faint": "#a8a29a",
    "rule": "#e2ddd2",
    "main": "#1c4b3c",
    "main_soft": "#e8efea",
    "accent": "#b4432e",
    "accent_soft": "#f6e8e4",
    "gold": "#a8874a",
}

CONFIG_CANDIDATES = [
    "chronicle.config.json",
    "config/huitang.local.json",
    "config/example.json",
]


def _platform_key() -> str:
    p = sys.platform
    if p.startswith("darwin"):
        return "darwin"
    if p.startswith("win"):
        return "win32"
    return "linux"


def find_config(explicit: str | None = None) -> pathlib.Path:
    """配置查找顺序：命令行 > 环境变量 > 当前目录 > skill 自带。"""
    if explicit:
        p = pathlib.Path(explicit).expanduser().resolve()
        if not p.exists():
            raise SystemExit(f"[FAIL] 配置文件不存在: {p}")
        return p
    env = os.environ.get("CHRONICLE_CONFIG")
    if env:
        p = pathlib.Path(env).expanduser().resolve()
        if p.exists():
            return p
    for rel in CONFIG_CANDIDATES:
        p = pathlib.Path.cwd() / rel
        if p.exists():
            return p
        p2 = SKILL_ROOT / rel
        if p2.exists():
            return p2
    raise SystemExit(
        "[FAIL] 没找到配置。请复制 config/example.json 到工作目录并改名为 "
        "chronicle.config.json，或显式传 --config"
    )


def load_config(explicit: str | None = None) -> dict:
    """读配置并补齐缺省值。所有脚本都从这里拿口径。"""
    path = find_config(explicit)
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg["_path"] = str(path)
    cfg["_root"] = str(pathlib.Path.cwd())

    # 字体：配置可写 font_preset（darwin/win32/linux）或直接覆盖 fonts 三项
    preset = cfg.get("font_preset") or _platform_key()
    fonts = dict(FONT_PRESETS.get(preset, FONT_PRESETS["linux"]))
    fonts.update(cfg.get("fonts") or {})
    cfg["_fonts"] = fonts

    theme = dict(DEFAULT_THEME)
    theme.update(cfg.get("theme") or {})
    cfg["_theme"] = theme

    # 常用缺省
    cfg.setdefault("org", "")
    cfg.setdefault("group", "")
    cfg.setdefault("board", {})
    cfg.setdefault("board_order", list(cfg["board"].keys()))
    cfg.setdefault("canon", [])
    cfg.setdefault("drop_campaigns", [])
    cfg.setdefault("evidence", {})
    cfg.setdefault("noise", [])
    cfg.setdefault("greet", "")
    cfg.setdefault("project_suffix", "")
    cfg.setdefault("project_dirty_head", "")
    cfg.setdefault("act_verbs", "")
    cfg.setdefault("beyond_kw", ["考察", "座谈", "踏勘", "招商", "客商", "签约"])
    cfg.setdefault("standing_share", 0.45)
    cfg.setdefault("block_gap_days", 35)
    cfg.setdefault("min_han", 6)
    cfg.setdefault("max_act_len", 220)
    cfg.setdefault("top_projects", 10)
    cfg.setdefault("paths", {})
    return cfg


def paths(cfg: dict) -> dict:
    """把 config 里的相对路径解析成绝对路径（相对当前工作目录）。"""
    root = pathlib.Path(cfg.get("_root") or pathlib.Path.cwd())
    raw = {
        "chat": "data/chat.csv",
        "focus": "data/weekly_focus.json",
        "profile": "data/month_profile.json",
        "outdir": "output/chronicle",
    }
    raw.update(cfg.get("paths") or {})
    out = {}
    for k, v in raw.items():
        p = pathlib.Path(v).expanduser()
        out[k] = p if p.is_absolute() else (root / p)
    return out


# ---------------------------------------------------------------- 文本工具
def compile_pairs(pairs):
    """[[正则, 标签], ...] → [(compiled, 标签), ...]。配置里写正则字符串。"""
    out = []
    for item in pairs or []:
        if isinstance(item, str):
            out.append((re.compile(item), item))
        else:
            pat, label = item[0], item[1]
            out.append((re.compile(pat), label))
    return out


def compile_or(patterns, flags=0):
    """把字符串或字符串列表合成一个正则。空则返回 None。"""
    if not patterns:
        return None
    if isinstance(patterns, str):
        return re.compile(patterns, flags) if patterns else None
    return re.compile("|".join(p for p in patterns if p), flags)


def norm_title(t: str) -> str:
    """公告条目名归一：去掉冒号后的要求描述、去掉年度前缀。"""
    t = re.split(r"[：:]", t)[0].strip()
    t = re.sub(r"^(20\d\d年度?|全力做好|持续做好|扎实推进)", "", t)
    return t.strip()


def read_chat(path: pathlib.Path) -> list[dict]:
    """读标准 chat.csv。列固定为 时间/发送者/类型/内容，缺列直接报错。"""
    import csv

    if not path.exists():
        raise SystemExit(f"[FAIL] 找不到聊天记录: {path}\n       先跑 scripts/prep_export.py")
    with open(path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise SystemExit(f"[FAIL] {path} 是空的")
    need = {"时间", "发送者", "类型", "内容"}
    miss = need - set(rows[0].keys())
    if miss:
        raise SystemExit(
            f"[FAIL] {path} 缺少必需列: {'、'.join(sorted(miss))}\n"
            f"       现有列: {'、'.join(rows[0].keys())}\n"
            f"       用 scripts/prep_export.py 做列名映射"
        )
    return rows


def months_from_focus(focus: list[dict]) -> list[str]:
    return sorted({x["date"][:7] for x in focus})


def parse_month_args(argv: list[str], allm: list[str]) -> list[str]:
    """支持三种写法：空=全部；2026-11=单月；2025-07 2026-11=区间。"""
    args = [a for a in argv if not a.startswith("-")]
    if not args:
        return allm
    if len(args) == 1 and re.fullmatch(r"\d{4}-\d{2}", args[0]):
        return [args[0]] if args[0] in allm else [args[0]]
    a, b = args[0], args[-1]
    return [m for m in allm if a <= m <= b]


def pop_config_arg(argv: list[str]) -> tuple[list[str], str | None]:
    """从 argv 里摘出 --config X / --config=X，返回 (剩余参数, 配置路径)。"""
    rest, cfg = [], None
    i = 0
    while i < len(argv):
        a = argv[i]
        if a == "--config" and i + 1 < len(argv):
            cfg = argv[i + 1]
            i += 2
            continue
        if a.startswith("--config="):
            cfg = a.split("=", 1)[1]
            i += 1
            continue
        rest.append(a)
        i += 1
    return rest, cfg


def banner(msg: str) -> None:
    print(f"\n{'=' * 62}\n{msg}\n{'=' * 62}")
