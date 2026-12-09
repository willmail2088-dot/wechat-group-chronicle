# 故障排查

按「你看到的症状」查。每条都给原因和改法，都是实际踩过的。

---

## 先做这三步自检

```bash
# 1. 输入体检：条数、时间跨度、空月、类型分布
python3 scripts/prep_export.py data/chat.csv --check

# 2. 公告体检：期数、每期解析出几条要点
python3 -c "import json;d=json.load(open('data/weekly_focus.json'));\
print(len(d),'期');print(d[0]['items'])"

# 3. 分析体检：干净文本量、常设数、战役段数
python3 scripts/profile_month.py --config chronicle.config.json | head -8
```

三个数对照着看，多数问题定位得出来：

| 数 | 正常范围 | 异常说明 |
|---|---|---|
| 干净文本 | 原始量的 20%–35% | 接近 0 → 类型列没对上；接近 100% → 噪音规则一条没匹配到 |
| 常设条目 | 3–8 条 | 0 → 阈值太高或数据不足 12 个月；>15 → `canon` 没归并，条目碎 |
| 战役段 | 30–80 段 | 个位数 → `canon` 几乎没匹配上；>200 → 同上 |

---

## 编码与乱码

### 中文全变问号 / 乱码

**原因**：源文件是 GBK，或输出被 PowerShell 用 GBK 重定向过。

**改法**：`prep_export.py` 会依次试 utf-8-sig / utf-8 / gb18030 / gbk / big5，一般能自动过。还乱就是输入本身就坏了，用 VSCode 打开确认编码。

Windows 上如果是**控制台输出**乱码（不是文件乱码）：

```powershell
chcp 65001
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
```

`run.ps1` 已经设了，直接跑脚本时不会。见 `windows.md`。

### CSV 用 Excel 打开后中文坏了

**原因**：脚本输出的是 UTF-8 **with BOM**，Excel 认 BOM 正常；但如果你用 Excel 另存成 CSV，会变成 GBK。

**改法**：不要用 Excel 编辑 `chat.csv`。要改就用文本编辑器，或者改完重新跑一遍 `prep_export.py`。

---

## 输入阶段

### `[FAIL] 认不出这些列：时间、发送者、内容`

**原因**：导出工具的列名不在映射表里。

**改法**：

```bash
# 先看它到底有哪些列
head -1 原始.csv

python3 scripts/prep_export.py 原始.csv -o data/chat.csv \
    --map 时间=它的时间列名 --map 发送者=它的发送者列名 --map 内容=它的内容列名
```

映射表在 `prep_export.py` 的 `COLUMN_ALIASES`，认得的别名有三十多个，常见工具（PyWxDump / 留痕 / WeChatMsg / 本项目导出器）都在里面。

### `[FAIL] 认不出分隔符`

**原因**：不是 CSV/TSV，或只有一列。

**改法**：转成标准 CSV，或先看 `file 原始文件`。

### `总记录 0` / `丢弃 N 行无有效时间`

**原因**：时间列格式怪，`norm_time()` 认不出。

能认的：`2026-11-03 09:12:44`、`2026/11/3 9:12`、`2026年11月3日`、纯日期。
不能认的：Unix 时间戳（`1730595000`）、`11/03/2026`（月日年）。

时间戳要预处理：

```bash
python3 -c "
import csv,datetime
rows=list(csv.DictReader(open('x.csv',encoding='utf-8-sig')))
for r in rows:
    r['时间']=datetime.datetime.fromtimestamp(int(r['时间'])).strftime('%Y-%m-%d %H:%M:%S')
w=csv.DictWriter(open('y.csv','w',encoding='utf-8-sig',newline=''),fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
"
```

### 类型列是英文或数字（`1` / `Type 1` / `text`）

**原因**：`TYPE_MAP` 里没有该写法。

**改法**：`prep_export.py` 的 `TYPE_MAP` 已覆盖 `文本/text/1`、`图片/image/3`、`视频/43`、`语音/34`、`文件/49`、`系统提示/10000`。若你的工具用别的编码，直接加：

```python
TYPE_MAP["你的值"] = "文本"
```

**这一列错了后果很重**：类型全变「其他」时，`classify_noise` 会把它们全部当噪音扔掉，`干净文本` 直接归 0。

---

## 公告阶段

### 公告 0 期，但库里明明有

按顺序查这四处，每一处都真的出过问题：

**① 正则少了 `\b`。**
```python
# ❌ 匹配不到：实际是 <dataitem ... datatype="1" ...>，属性前是空格不是 <
r'<datatype="1"[^>]*>.*?<datadesc>'
# ✅
r'<dataitem\b[^>]*\bdatatype="1"[^>]*>.*?<datadesc>'
```

**② 只读了 `message_0.db`。**
微信 4.x 的消息库按时间滚动分片（`message_0/1/2.db`），长周期数据分散在多个库里。只读第一个会漏掉一半以上。`extract_notices.py` 已经遍历所有分片。

**③ 表名算错。**
表名 = `Msg_` + `md5(群ID)`。验证一下：

```bash
python3 -c "import hashlib;print('Msg_'+hashlib.md5('1234567890@chatroom'.encode()).hexdigest())"
```

对不上说明群 ID 给错了。群 ID 在 `contact.db` 的 `contact` 或 `chat_room` 表里，`username` 字段，形如 `xxx@chatroom`。

**④ `local_type` 不对。**
群公告是 `373662154801`（一个刻意取的极大值），不是常见的 `1`/`3`/`49`。正文里还必须含 `<type>87</type>`。

### 公告期数比预期少很多（比如 18 个月只有 20 期）

**先别改代码，先确认是"真没发"还是"漏抓"。**

```bash
python3 -c "
import csv,collections
rows=[r for r in csv.DictReader(open('data/chat.csv',encoding='utf-8-sig')) if r['类型']=='群公告']
print('公告类消息',len(rows))
c=collections.Counter(r['时间'][:7] for r in rows)
for m in sorted(c): print(m,c[m])
"
```

如果 `群公告` 类型的条数明显多于解析出的期数 → 解析漏了。
如果两者都少 → 那几周确实没发（实测有单位 10 月只发 3 期、11 月只发 2 期）。

**这是正常现象，如实标出来**：`notice_gap` 字段算的就是"本月应有的周一数 - 实际期数"，页面上不显示，但会影响重点判断的完整性，值得跟用户提一句。

### `没解析出编号要点，检查是不是忘了写「1.」`

**原因**：`parse_items` 靠 `^\d{1,2}[.．、]` 切分。用中文顿号编号（`一、二、`）或没有编号，切不出来。

**改法**：把正文改成 `1. 2. 3.` 编号。或改 `extract_notices.py` 的 `parse_items` 加一个中文数字分支。

---

## 分析阶段

### 干净文本接近 0

见上文「类型列」和「`min_han`」。另一种可能：`noise` 规则写得太宽，比如加了 `["^.", "全部"]` 这种。

### 常设条目 0 条

`standing_share` 默认 0.45，意思是某条目要在 45% 以上的公告期出现。数据只有 3 个月、公告才 12 期时，很难有稳定常设。

**改法**：数据不足 12 个月时设 `"standing_share": 0.35`。

### 战役卡片里出现 `xx工作`、`关于xx`、`通知` 这种碎名

**原因**：`canon` 没覆盖，走了截前 10 字的兜底。

**改法**：把该条目在 `canon` 里加规则。越具体越靠前。

### 群内证据量普遍是 0 / 数字明显偏小

**原因**：`evidence` 里没给该战役配词表，或词表太窄。

**改法**：给每个战役配 4–8 个检索词。宁可宽一点——它只是"相关记录量"，不是精确分类。

**绝对不要用 `name[:2]` 模糊匹配**。试过：「安全生产」会匹到「安全稳定」的记录，两个战役的证据量互相污染，卡片上的数字全错。

### 「今年新立条目」特别多，几乎每个月都在新增

**原因**：数据不足 13 个月，`cycle` 判据没有"去年同月"可比，全部落到 `fresh`。

**改法**：少于 13 个月就别用这个判据。改看环比，或把判断句换成"本月条目数最多的是 X"——但要跟用户说清可信度降了一档。

### 「今年新增」判断错了，某个战役明明去年也有

**原因**：`cycle_hint` 用的是"该战役名下当前连续块的日期"，而不是全部日期。中间断两个月就会被判成新增。

**正确写法**（`profile_month.py` 里已经是这样）：

```python
# ✅ 查该战役名下的全部出现日期
ALLNAME = defaultdict(list)
for x in focus:
    for it in x["items"]:
        ALLNAME[it["name"]].append(x["date"])
prev = [d for d in ALLNAME[name] if d[5:7] == month[5:7] and d[:4] < month[:4]]
```

### 同比时 12 月数据明显不对（投入下降 90%）

**原因**：数据截止到月初，12 月只有两三天记录，参与同比就是拿三天比三十天。

**改法**：做同比时排除记录天数不足的月份（比如 < 15 天），或明确标注"12 月为不完整月"。

### `KeyError: '2026-12'`

**原因**：`month_profile.json` 里没有这个月（该月没有公告，`months` 由公告日期推出），但渲染层按月份列表去取。

**改法**：`build_chronicle.py` 已经改成遍历 `month_profile.json` 里实际存在的键，不会再 KeyError。如果自己写渲染，记得判空。

---

## 项目抽取

这一块最容易失控，三个坑都真踩过。

### 抽出一堆村名

**原因**：后缀表里收了裸的「桥」「村」「厂」。乡镇村名大量以「桥」结尾：古桥村、石桥村、枫桥村。

**改法**：后缀表只留强特征词（工程/项目/大道/水厂/产业园/合作社/有限公司…），不要收「桥」「村」「厂」。

### 项目名前面粘着动词：「组织召开某某职校」

**原因**：正则的字符类从左往右贪心，把动词一起吃进去了。

**改法**：`project_dirty_head` 词表切前缀 + 频次择优：

```python
DIRTY_HEAD = r"^(值班组|检查组|各村|全镇|组织|召开|前往|来到|开展|进行|参加|陪同|带队|在|到|对|与|和)+"
name = DIRTY_HEAD.sub("", raw)
if len(name) < 3: skip
```

### 试过 n-gram 方案，混进「值班组利剑护蕾」「金海科长」

**结论：放弃 n-gram，回到"后缀词 + 左窗清洗 + 频次择优"。**
n-gram 会把人名碎片、部门名重组词都当成候选，清洗成本比分词还高。

---

## 渲染阶段

### 页面打开是白屏

**原因**：`month_profile.json` 是空的，或 `render()` 抛异常被吞了。

**改法**：直接看异常：

```bash
python3 scripts/build_chronicle.py --config chronicle.config.json
```

### 领导在场是空的

**原因**：`board` 名单里的名字和群里实际叫法对不上。

**查法**：

```bash
python3 -c "
import csv,collections
c=collections.Counter(r['发送者'] for r in csv.DictReader(open('data/chat.csv',encoding='utf-8-sig')))
for k,v in c.most_common(20): print(v,k)
"
```

看昵称怎么写的（`某镇副镇长吴斌` → 正文里通常叫 `吴斌`），把**正文里出现的那个名字**写进 `board`。

注意：`board` 用于**正文匹配**，不是用于发言人匹配。发言人是昵称，正文里是姓名。

### Windows 上字体变丑 / 标题不是宋体

**原因**：字体栈里第一个是 `"Songti SC"`（macOS 专有），Windows 上找不到，退到 Georgia。

**改法**：`_common.py` 的 `FONT_PRESETS["win32"]` 已经处理。如果显式写了 `fonts`，确认没有硬写 macOS 字体名。

### 合订本太大 / 打开卡

一个月的 HTML 约 12–18 KB。18 个月合订约 170 KB，浏览器打开没问题。
如果超过 1 MB，多半是某个月的 `leaders` 异常膨胀（比如名单里放了太短的名字，匹配到大量无关文本）。

### 转 PDF 时版面被切

浏览器打印 → 纸张 A4 → 边距「无」→ 勾选「背景图形」。
合订本的每个 `.sheet` 已经设了 `page-break-after: always`，会自动分页。

用 Playwright 批量转时注意版本匹配（装的是 1243、缓存里只有 1223 会报错）：

```js
chromium.launch({
  executablePath: '~/Library/Caches/ms-playwright/chromium_headless_shell-1223/chrome-headless-shell-mac-arm64/chrome-headless-shell'
})
```

---

## 环境

### `ModuleNotFoundError: No module named 'zstandard'`

只有 `extract_notices.py` 需要它。`pip install zstandard`，或改用 `import_notices.py` 走文本。

### macOS 上 `/bin/bash` 是 3.2，脚本里报 `unbound variable`

变量名不能紧贴全角字符。`"未找到 $SRC，请…"` 会把逗号的多字节字节吞进变量名，`set -u` 下直接报错。

**凡中文文案里插变量，一律写 `${VAR}`。**

### 路径带空格或中文

脚本里所有路径都用 `pathlib`，不要手工拼字符串。shell 里一律加引号。

### 运行时报 `[FAIL] 找不到周公告`

`paths.focus` 指向的文件不存在。跑 `import_notices.py` 或 `extract_notices.py` 生成，或改 `paths`。
