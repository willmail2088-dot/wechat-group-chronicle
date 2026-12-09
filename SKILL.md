---
name: wechat-group-chronicle
description: 把机关/单位工作群的聊天记录做成「月志」——每月一页，讲清这个月在打哪几仗、班子成员各自在干什么、公告之外还发生了什么。先按五层拆开（噪音/常设/战役/领导/项目），再渲染成极简 HTML 并合订。适用于「把这个工作群一年的记录做成复盘」「月度工作画像」「领导行踪梳理」「周公告重点与实际执行的对照」等场景。触发词：群记录复盘、月志、工作群年度复盘、聊天记录做成月报、机关干部群分析、weekly focus 对照。
---

# 群记录月志 · wechat-group-chronicle

把「每天一张照片 + 一句话」的群记录，做成一份**能给人看**的月度画像。

核心不是统计，是**判断**：这个月新起了什么、哪些是照例、谁在场、公告之外还有什么。

---

## 什么时候用

- 有单位工作群的聊天记录（CSV / 解密库 / 文本），想知道每月重点
- 要向上汇报一年干了什么，按条数统计出来的东西没法看
- 想对照「周公告说的重点」和「群里实际干的事」有没有偏差
- 想梳理班子成员各自的行踪

---

## 三条铁律（做错了整份材料就废了）

**一、先剥噪音，再谈统计。**
打卡提醒、值班排班模板、「收到」、无文字图片，这些每天都有。不剥掉，按条数排序永远是它们排第一。实测一份 18 个月、29,953 条记录里，**76% 是噪音**，剩 7,000 多条才是工作记录。

**二、不要用一个关键词概括一个月。**
2026 年 11 月同时有 4 个专项 + 3 条常设在跑，压成一个词丢掉八成信息。让原文说话。

**三、主次由「去年同月有没有」决定，不由数量决定。**
去年同月也做的 = 固定动作（背景板）；去年没有的 = 今年真正的变化。这个判据比消息量可靠，因为交通巡查、值班这类事全年都在，量最大但没有信息量。

---

## 三条命令跑完

```bash
# 0) 先自检：python 3.9+，不需要第三方库
python3 scripts/prep_export.py 原始导出.csv -o data/chat.csv   # 规整 + 体检

# 1) 周公告（二选一）
python3 scripts/extract_notices.py --db-dir data/decrypted/message \
        --chatroom 7647112906@chatroom -o data/weekly_focus.json
python3 scripts/import_notices.py data/notices -o data/weekly_focus.json  # 手工文本

# 2) 分析 + 渲染
python3 scripts/profile_month.py --config chronicle.config.json
python3 scripts/build_chronicle.py --config chronicle.config.json
# 或一键： ./scripts/run.sh       （Windows： .\scripts\run.ps1）
```

产出在 `output/chronicle/`：`月志-YYYY-MM.html` × N + `月志-合订.html`。

---

## 开工前必须问清的三件事

| 问题 | 为什么 |
|---|---|
| 群名、单位名，以及**班子成员名单 + 职务** | 没有名单，「领导在场」这一整块就是空的 |
| 周公告（每周工作要点）拿得到吗？ | 拿不到就只能靠群记录推断重点，可信度降一档，要跟用户说明 |
| 聊天记录能覆盖多久，有没有断月？ | 只有几个月就别做「去年同月对比」，判据失效会得出错误结论 |

---

## 下一步读哪里

| 想知道 | 去看 |
|---|---|
| 为什么这么设计、每层在解决什么问题 | `references/architecture.md` |
| 输入输出每个字段是什么 | `references/data-model.md` |
| 配置怎么改（换单位、加战役、调颜色） | `references/config.md` |
| 报错、结果不对、中文乱码 | `references/troubleshooting.md` |
| 在 Windows 上怎么跑 | `references/windows.md` |
| macOS 上怎么从微信库里把记录和密钥拿出来 | `references/wechat-export-macos.md` |

---

## 交付时要注意的

- 材料里有真实姓名、职务、工作原文。**发布到公网前提醒用户确认分享范围。**
- 不要替用户下「这个月重点是 X」的定论——给原文，让人判断。
- 缺月要如实标出来，不要用插值或平均补齐。
