# 群记录月志 · wechat-group-chronicle

把机关、单位工作群里的聊天记录，做成一份**能给人看**的月度画像。

不是统计报表，是复盘材料：每月一页，讲清这个月在打哪几仗、班子成员各自在干什么、公告之外还发生了什么。

---

## 一、它解决的具体问题

很多单位的工作群是这么用的：干部下村、检查、走访，拍张照片发群里，配一句话说明。日积月累几千上万条。

想从中看出"这一年到底干了什么"，最直接的做法是按条数列 TOP。**但这个做法必然失败**，原因有三个，都能在真实数据上验证：

| 现象 | 实测（某镇 18 个月 / 29,953 条） | 后果 |
|---|---|---|
| 噪音占绝对多数 | 打卡提醒（同一个句子 317 次）、值班排班模板（26 次/月）、"收到"、无文字图片 —— 合计 **76%** | 按条数排序，前三名永远是打卡、值班、图片 |
| 常态工作量最大 | 交通巡查、人居环境这类事全年每月都在，累计量最高 | 它每月都进"重点"，等于没有重点 |
| 一个月有多个重心 | 某个 11 月同时在跑 4 个专项 + 3 条常设 | 压成一个关键词，丢掉八成信息 |

所以本 skill 换了三个切口：

**① 先剥噪音。** 噪音不参与任何统计，只留一个计数，在页脚一行带过。剥完只剩 7,000 多条真正的工作记录。

**② 把"常设"和"战役"分开。** 每期公告都出现的条目（安全稳定、农业生产）是背景板，占一整行灰度块，不占重点版面。有起止的才叫战役。

**③ 主次由"去年同月有没有"决定。** 这是整个方法里最关键的判据：

- 去年同月也做过 → 固定动作（年度节律，正常）
- 去年同月没有 → **今年真正的变化**，这才值得放最前面

比消息量可靠得多。因为"禁烧防火"去年 9 月也有、今年 9 月也有，量再大也是照例；而"安全生产"去年没单列、今年单列了，即使量不大也是一件值得说的事。

---

## 二、产出长什么样

每月一页，四块：

```
┌─────────────────────────────────────────────────┐
│ 11 月 · 2026          ← 标题                     │
│                    判断句（今年新立 / 去年同月也做）│
│ 30天  445条  5期  56条  4个                      │  ← 五个数字
├─────────────────────────────────────────────────┤
│ 本月战役                                          │
│  ┌──────────────┐ ┌──────────────┐               │
│  │ 安全生产       │ │ 重大活动保障   │  ← 朱砂＝今年新立 │
│  │ 公告原文引用   │ │ 公告原文引用   │               │
│  │ 5期·43条·累计9期│ │ 2期·19条       │               │
│  └──────────────┘ └──────────────┘               │
│  ┌──────────────┐ ┌──────────────┐               │
│  │ 帮扶迎检 墨绿  │ │ 医保征缴 墨绿  │  ← 墨绿＝去年同月也做 │
│  └──────────────┘ └──────────────┘               │
│  ┌────────────────────────────────┐              │
│  │ 常设：安全稳定、农业生产  灰度弱化 │              │
│  └────────────────────────────────┘              │
├─────────────────────────────────────────────────┤
│ 领导在场（两栏，按人聚合，原文照排）                │
│  周红 人大副主席 20      陈志远 镇长 6               │
│  11/03 到长塘村督查帮扶台账…  11/05 陪同客商考察…    │
├─────────────────────────────────────────────────┤
│ 公告之外（公告没写但确实发生了：招商/踏勘/图斑）      │
├─────────────────────────────────────────────────┤
│ 底噪：值班排班 26 条 · 打卡提醒 22 条 · 图片 210 张  │
└─────────────────────────────────────────────────┘
```

`月志-合订.html` 是把 N 个月纵向拼成一本，直接用浏览器打开或打印成 PDF。

---

## 零、怎么装到另一台机器上

这个仓库整体就是一个 skill 目录。装法分三种情况：

**A. 另一台 WorkBuddy（macOS / Windows 都行）**

```bash
git clone https://github.com/willmail2088-dot/wechat-group-chronicle.git
```

把克隆下来的整个目录放到用户级技能目录：

| 平台 | 目标路径 |
|---|---|
| macOS / Linux | `~/.workbuddy/skills/wechat-group-chronicle/` |
| Windows | `%USERPROFILE%\.workbuddy\skills\wechat-group-chronicle\` |

放好后重启 WorkBuddy，对话里让它「用 wechat-group-chronicle 出月志」即可被识别。
别把仓库里的 `.git` 一起搬进去也能用，但建议保留，方便以后 `git pull` 升级。

**B. 豆包 / 其他不认技能目录的 agent**

直接把仓库地址丢给它，并指定读 `SKILL.md`：

> 这是个 skill 仓库：https://github.com/willmail2088-dot/wechat-group-chronicle
> 请先读 SKILL.md 和 references/architecture.md，再按里面的流程执行。

`SKILL.md` 是给 agent 看的执行说明（短、可操作），`README.md` 是给人的说明书。

**C. 只想要产物、不想跑脚本**

`references/architecture.md` 里写了五层剖面模型和判定规则，把聊天记录 CSV 交给任意大模型，附上那份规则，让它按同样口径输出也能得到结构相近的结果（只是稳定性和可复现性不如脚本）。

### 要把整个包交给不懂技术的人

比如把工具交给一位刚调任的领导，让他自己跑。这时候**不要让他读 README**，
让他读 `START-HERE.md`——那份是按「不懂技术、也不想知道原理」写的，
开头就是「把这个文件夹发给 AI，再说这句话」。

三种交付形态，按可靠性排：

| 形态 | 适合 |
|---|---|
| 打成一个 zip 直接发过去（微信/邮件） | 最稳。不依赖网络和账号，对方解压就能发给 AI |
| 发 GitHub 链接 | 方便，但对方的环境要能访问 GitHub |
| 拷 U 盘 | 内网环境没外网时唯一选择 |

配一句话：

> 这个文件夹是一个分析工具，请先读 `START-HERE.md`，然后按里面的流程
> 帮我把「XXX单位机关干部群」的记录做成月志。我不懂技术，需要我操作的地方
> 请一步步告诉我。

`START-HERE.md` 末尾专门有一节是写给 agent 看的，agent 读到就知道该按
`SKILL.md` 走、遇到缺通讯录先跑 `discover_board.py`、以及不要自己编名单。

### 装完必须做的一件事：填配置

仓库里只有 `config/example.json`（占位人名：王建国 / 陈志远 / 周红）。

**真实姓名、村名、办公室名单不进仓库**，因为那属于内部信息。使用前复制一份：

```bash
cp config/example.json config/myorg.json
```

然后在 `config/myorg.json` 里改：班子名单、办公室归并表、专项检索词、模板消息判定阈值。
各字段含义见 `references/config.md`。所有脚本都支持 `--config config/myorg.json`。

`.gitignore` 已忽略 `config/*.local.json`，你把自己的配置命名为 `myorg.local.json` 就不会被误提交。

---

## 三、快速开始

### 环境

只需要 **Python 3.9+**，核心脚本零第三方依赖。
两个可选依赖：

| 依赖 | 只在什么时候需要 |
|---|---|
| `zstandard` | 从微信解密库里直接提群公告时（`extract_notices.py`） |
| Node + Playwright | 想批量转 PDF 时（不装也行，浏览器里 Ctrl+P 一样） |

```bash
python3 --version          # 确认 3.9+
pip install zstandard      # 可选
```

### 三步

```bash
# 1) 把记录规整成标准格式，顺便体检
#    已经是标准 CSV：
python3 scripts/prep_export.py 原始文件.csv -o data/chat.csv
#    如果是导出工具的 JSON / SQLite，或微信多选复制的文本，先转换：
python3 scripts/convert_export.py 导出.json -o data/chat.csv
python3 scripts/convert_export.py 粘贴.txt  -o data/chat.csv --mode text

# 1.5) 没有通讯录时：从群记录反推班子名单（换新单位的第一件事）
python3 scripts/discover_board.py --chat data/chat.csv --recent 90 -o data/board.json

# 2) 周公告
python3 scripts/extract_notices.py --db-dir data/decrypted/message \
        --chatroom 1234567890@chatroom -o data/weekly_focus.json
#    没有解密库就走文本导入：
#    python3 scripts/import_notices.py data/notices -o data/weekly_focus.json

# 3) 出页面
cp config/example.json chronicle.config.json    # 改 board 名单
./scripts/run.sh                                # Windows: .\scripts\run.ps1
```

打开 `output/chronicle/月志-合订.html`。

### 到岗第一周：没有通讯录怎么开局

换个单位（乡镇调街道、A 镇调 B 街道）最卡的一步是「不知道班子有谁」。

`discover_board.py` 专门解这个：扫群记录里的值班模板（「带班领导：X
值班领导：Y」，每周轮换，轮值必是班子成员）和「姓名+职务」紧邻表述，
反推候选名单，按证据强度和信号类型打分，附带每人最后一次在群里露面的日期。

```bash
# --recent 90 只保留最近 90 天还活动的人，用来判断「现任」班子
python3 scripts/discover_board.py --chat data/chat.csv --recent 90 --org-type street
```

输出三块：班子候选（带职务和证据）、其他相关的人（多为线办负责人）、
带班天数汇总（能看出班子规模和值班节奏）。最后打印一段可直接粘进 config
的 `board` / `board_order`。

已实测的一个 16 个月、约 3 万条的乡镇群：全时段推出 27 人，近 90 天 18 人，
排名靠前的全是书记、镇长、部长一级。**但自动化只能给候选**：

- 职务取的是词频最高项，同一个人可能因为中途提拔，同时有「副镇长」和「镇长」两种叫法，`title_votes` 里保留了分布
- 从没在群里留过名的领导推不出来（比如刚调来的、只管外部协调的）
- 名字是两三个字的常见词有误判可能，看 `evidence` 里的证据条数再定

所以正确用法是：跑一遍 → 拿结果去问「这些人里哪些还在任、职务对不对」→
有通讯录就以通讯录为准。比让人凭空回忆一份名单快得多。

### 配置文件最小改动

打开 `chronicle.config.json`，只改三处：

```jsonc
{
  "org": "示例镇",                              // ① 单位名
  "group": "机关干部群",                         // ② 群名
  "board": {                                    // ③ 班子成员：姓名 → 职务
    "张建国": "党委书记",
    "李国强": "镇长"
  },
  "board_order": ["张建国", "李国强"]            // 按职务高低排，影响呈现顺序
}
```

`board` 是这一整份材料能不能成立的前提——没有名单，"领导在场"整块都是空的。

其余字段（归并表、证据词、噪音规则、配色）多数情况不用动，见 `references/config.md`。

---

## 四、两种输入路线

### 路线 A：有解密后的微信库（macOS）

拿到明文 `.db` 之后：

```bash
python3 scripts/extract_notices.py --db-dir <明文库>/message --chatroom <群ID>
```

群 ID 形如 `1234567890@chatroom`，表名是 `Msg_` + `md5(群ID)`，脚本自己算，不用去库里翻。

完整链路（容器隔离、抓密钥、副本重签、归档校验）见 `references/wechat-export-macos.md`。
**注意：那套东西是 macOS 专属的，Windows 上不适用。**

### 路线 B：只有 CSV / 文本（Windows 常用）

市面上的导出工具（PyWxDump、留痕、WeChatMsg 等）都能给 CSV。列名五花八门，`prep_export.py` 内置了映射表，会自动识别：

| 标准列 | 可识别的别名（部分） |
|---|---|
| 时间 | 时间 / 日期 / 发送时间 / time / StrTime / CreateTime |
| 发送者 | 发送者 / 发送人 / 昵称 / sender / StrTalker / NickName |
| 类型 | 类型 / 消息类型 / type / Type |
| 内容 | 内容 / 消息内容 / content / StrContent / msg |

认不出来就手工指定：

```bash
python3 scripts/prep_export.py x.csv -o data/chat.csv \
    --map 时间=msg_time --map 发送者=nick --map 内容=body
```

群公告拿不到明文库，就手工整理成文本（每周一份 `2026-11-03.txt`，正文用 `1. 2. 3.` 编号），走 `import_notices.py`。

> **没有周公告怎么办？**
> 分析仍能跑，但 `campaigns` 会退化成"群内高频词"归并，可信度明显下降。
> 这种情况必须跟用户说明：重点判断来自记录量，不是来自组织自己认定的重点。

---

## 五、目录结构

```
wechat-group-chronicle/
├── START-HERE.md                 ★整个包发给不懂技术的人时，让他先读这个
├── SKILL.md                      入口，agent 先读这个
├── README.md                     本文件
├── config/
│   ├── example.json              完整可运行示例（占位姓名）
│   └── huitang.local.json        某镇实际配置（含真名，已 gitignore）
├── scripts/
│   ├── _common.py                配置加载 / 字体 / 路径 / 文本工具
│   ├── prep_export.py            任意格式 → 标准 chat.csv + 体检
│   ├── convert_export.py         ★导出工具的 JSON/文本 → 标准 chat.csv
│   ├── discover_board.py         群记录 → 班子候选名单（冷启动用）
│   ├── extract_notices.py        解密库 → weekly_focus.json
│   ├── import_notices.py         文本 → weekly_focus.json
│   ├── profile_month.py          ★核心：五层剖面 → month_profile.json
│   ├── build_chronicle.py        ★渲染：月志 HTML + 合订本
│   ├── run.sh                    macOS/Linux 一键
│   └── run.ps1                   Windows 一键
├── references/
│   ├── architecture.md           方法论：五层模型为什么这么切
│   ├── new-unit-checklist.md     ★换新单位要准备什么材料（可直接转发）
│   ├── data-model.md             三种输入/中间文件/输出的完整字段表
│   ├── config.md                 每个配置字段的作用与改法
│   ├── troubleshooting.md        症状 → 原因 → 解决
│   ├── windows.md                Windows 全流程
│   ├── wechat-export-windows.md  ★Windows 上导聊天记录（工具选择+版本边界）
│   └── wechat-export-macos.md    macOS 抓密钥与解密完整链路
└── samples/
    ├── chat.sample.csv           20 行脱敏样本
    └── weekly_focus.sample.json  3 期公告样本
```

---

## 六、数据流

```
                    ┌─ 微信解密库 (.db) ──┐
                    │                     │
原始 CSV/JSONL ─────┤                     │
                    │                     ▼
                    └──► prep_export ──► data/chat.csv ──┐
                                                          │
公告文本 ──► import_notices ──┐                            │
                              ├──► data/weekly_focus.json ─┤
解密库 ──► extract_notices ───┘                            │
                                                          ▼
                                              profile_month.py
                                                          │
                                                          ▼
                                              data/month_profile.json
                                                          │
                                                          ▼
                                              build_chronicle.py
                                                          │
                                                          ▼
                                    output/chronicle/月志-YYYY-MM.html
                                    output/chronicle/月志-合订.html
```

每一层都可以单独重跑。改了归并表只重跑 `profile_month` + `build_chronicle`；只改配色只重跑 `build_chronicle`。

---

## 七、常见任务

| 想做什么 | 怎么做 |
|---|---|
| 加一个月 | `./scripts/run.sh` 会按 `weekly_focus.json` 里的月份全量重出，直接跑 |
| 换单位 / 换群 | 改 `chronicle.config.json` 的 `org` / `group` / `board`，重跑 |
| 新增一个战役名 | 在 `canon` 数组**前面**加一条 `["你的正则", "标准名"]`，越靠前优先级越高 |
| 某战役匹配不到群内记录 | 在 `evidence` 里给它补检索词。用名称前两字硬匹配会错（"安全"会匹配到"安全生产""安全稳定"） |
| 某个月明显不对 | 先看该月 `notice_count` 和 `notice_gap`，缺期会让"重点"整体偏移 |
| 改配色 | 改 `theme` 的 `main`（战役）和 `accent`（新起），两个色就够 |
| 调字号 | `build_chronicle.py` 的 `build_css()`，正文 `font-size` 和 `line-height` |
| 转 PDF | 浏览器打开合订本 → 打印 → A4 / 边距无 / 勾选背景图形 |
| 只要某几个月 | `./scripts/run.sh 2025-09 2025-12`（合订本仍全量重出，保证对比可用） |

---

## 八、故障排查速查

详细的在 `references/troubleshooting.md`，这里是最常见的六个：

| 症状 | 原因 | 解决 |
|---|---|---|
| `认不出这些列` | 导出工具列名不在映射表里 | 用 `--map 时间=xxx` 手工指定 |
| 中文全是问号 / 乱码 | 源文件是 GBK，或被 PowerShell 重定向过 | `prep_export.py` 会自动嗅探；Windows 控制台另见 `windows.md` |
| `干净文本 0 条` | `类型` 列全是英文或数字，没映射上 | 检查 `TYPE_MAP`，或在 `prep_export` 后看体检的类型分布 |
| 战役卡片一个都没有 | `weekly_focus.json` 为空，或 `items[].title` 为空 | 跑 `import_notices.py --check` 看解析结果 |
| 领导在场是空的 | `board` 名单和群里叫法对不上 | 名单里要写**群里实际出现的名字**（昵称里的姓名部分） |
| 今年新立条目特别多 | 只有不到 13 个月数据，"去年同月"判据失效 | 少于 13 个月就别用这个判据，改看环比 |

---

## 九、几个设计决策，以及为什么

这些是踩过坑之后定下来的，改之前先看理由。

**为什么领导活动整句呈现，不抽三元组？**
试过"某人 + 动词 + 事项"的正则抽取，分组反复错位，抽出"织召开某某职校"这种半截词。群里多是短句，整条呈现信息更完整，也不用维护复杂的抽取规则。代价是没法做量化统计——但这一块本来就不该量化。

**为什么项目名不能收裸的"桥""村""厂"？**
某镇的村名大量以"桥"结尾（古桥村、石桥村、枫桥村），一收就把村名当项目。后缀表只留强特征词（工程/项目/大道/水厂/产业园…），并且对候选名做左窗清洗（切掉"组织召开""前往"这类动词前缀），再用频次择优。

**为什么公告正文的正则要写 `\bdatatype="1"`？**
写成 `<datatype="1"` 匹配不到，因为实际是 `<dataitem ... datatype="1" ...>`，属性前有空格不是 `<`。这一个字符白丢了几十期公告。

**为什么"去年同月"要用同名条目的全部日期？**
用当前连续块判断，会把"去年 10 月也做过、中间断了两个月、今年 10 月又做"误判成"今年新增"。必须查该战役名下所有出现过的日期。

**为什么 12 月常常不参与同比？**
数据截止到月初时，12 月只有两三天记录。参与同比会把"投入下降 90%"这种假结论算出来。

**为什么字号定在 15.5px、行距 1.85？**
12.7px 密排读起来像后台报表，不像材料。这个 skill 的输出是给人看的，不是给屏幕扫的。窄屏（<760px）会自动降级为单栏。

---

## 十、平台支持

| 平台 | 状态 | 说明 |
|---|---|---|
| macOS | 完整 | 含微信库导出链路 |
| Windows | 完整（不含导出） | 字体自动切到微软雅黑 + 宋体；`run.ps1`；GBK 编码坑见 `windows.md` |
| Linux | 可用 | 字体走 Noto CJK |

字体不是写死的。`_common.py` 按 `sys.platform` 选三套字体栈，也可以在配置里用 `font_preset` 或 `fonts` 覆盖。原因很实际：把 macOS 的 `"Songti SC"` 写死，到 Windows 上会整体退化成 Georgia，宋体的骨感全丢。

---

## 十一、隐私与合规

这份材料的输入是单位内部工作记录，输出带**真实姓名、职务、工作原文**。

- 本仓库**不包含**任何真实数据。`config/huitang.local.json` 含真实名单，已加入 `.gitignore`。
- `samples/` 里的样本是构造的脱敏数据，不对应任何真实单位。
- 发布到公网（如生成分享链接）前，务必让使用者确认分享范围。链接一旦发出，任何拿到链接的人都能打开。

---

## 十二、许可

MIT。可自由修改、二次分发；用于对外交付时保留出处即可。
