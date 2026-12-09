#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""attach 模式的密钥抓取（仅 macOS）

不注入 Gadget，而是从外部挂载到**已经运行**的微信进程上，hook 掉
CommonCrypto 的 CCCrypt / CCKeyDerivationPBKDF，把每次派生的 32 字节
密钥抓出来。

为什么用外部 attach 而不是 Gadget：
  Gadget 版要改微信二进制并重签，微信 fork 子进程时容易崩。
  外部 attach 不动二进制，只靠 get-task-allow 授权（重签时加上），
  实测更稳，而且能覆盖整个「扫码 → 聊天记录迁移」窗口。

依赖：frida（pip install frida），hook 脚本来自 wechat4-db-decrypt
（没有就自己写一个 hook CCKeyDerivationPBKDF 的脚本，见参考文档）。

用法：
  # 1. 先在微信副本里打开登录页，取 PID
  pgrep -fl "WeChat-Leader.app/Contents/MacOS/WeChat"

  # 2. 扫码之前挂上去（覆盖整个迁移窗口，建议 5400 秒）
  python3 attach_hunt.py <pid> 5400

  # 3. 然后再扫码、迁移。抓到的密钥逐个追加到 HUNT_OUT

环境变量：
  HUNT_HOOK   hook.js 路径
  HUNT_OUT    密钥输出文件
  HUNT_LOG    日志文件
"""
from __future__ import annotations

import os
import pathlib
import sys
import time

import frida

HOOK = pathlib.Path(os.environ.get(
    "HUNT_HOOK",
    pathlib.Path(__file__).resolve().parent / "wechat4-db-decrypt/src/wxexport/keys/hook.js",
))
OUT = pathlib.Path(os.environ.get("HUNT_OUT", "data/hunted_keys.txt"))
LOG = pathlib.Path(os.environ.get("HUNT_LOG", "/tmp/attach_hunt.log"))


def log(line: str) -> None:
    print(line, flush=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with open(LOG, "a", encoding="utf-8") as stream:
        stream.write(line + "\n")


def main() -> int:
    if len(sys.argv) < 2:
        print("用法: attach_hunt.py <pid> [timeout秒]", file=sys.stderr)
        return 2
    pid = int(sys.argv[1])
    timeout = int(sys.argv[2]) if len(sys.argv) > 2 else 900

    if not HOOK.exists():
        log(f"[FAIL] 找不到 hook 脚本: {HOOK}")
        log("       用 HUNT_HOOK 环境变量指定路径")
        return 2

    keys: set[str] = set()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    LOG.write_text("")

    try:
        session = frida.attach(pid)
    except Exception as exc:
        log(f"[!] attach 失败: {exc}")
        log("    常见原因：进程没有 get-task-allow 授权（重签时忘了加）、"
            "SIP 限制、或 pid 不对")
        return 1
    log(f"[+] 已挂载 pid={pid}")

    def on_message(message, data):
        if message["type"] == "send":
            payload = message["payload"]
            if not isinstance(payload, str):
                return
            if payload.startswith("KEY32 "):
                hexkey = payload.split()[-1]
                if hexkey not in keys:
                    keys.add(hexkey)
                    with open(OUT, "a", encoding="utf-8") as stream:
                        stream.write(hexkey + "\n")
                    log(f"[+] 密钥 #{len(keys)}: {hexkey[:16]}... ({payload.split()[1]})")
            elif payload.startswith(("ARMED", "MISS")):
                log(f"[*] {payload}")
        elif message["type"] == "error":
            log("[!] script error: " + str(message.get("stack", message)))

    detached = {"flag": False}

    def on_detached(reason, crash):
        detached["flag"] = True
        log(f"[!] 会话断开 reason={reason} crash={crash}")

    session.on("detached", on_detached)

    script = session.create_script(HOOK.read_text(encoding="utf-8"))
    script.on("message", on_message)
    script.load()
    log(f"[*] 耐心等：扫码 + 迁移全程不要关窗口，最多挂 {timeout} 秒")

    deadline = time.time() + timeout
    while time.time() < deadline:
        if detached["flag"]:
            log("[!] 目标进程已退出，停止抓取")
            break
        time.sleep(0.5)

    log(f"[+] 结束，共捕获 {len(keys)} 个候选密钥 → {OUT}")
    log("    下一步：用 keys.map 做 N/N 全匹配校验，不要跳过这一步")
    return 0 if keys else 3


if __name__ == "__main__":
    raise SystemExit(main())
