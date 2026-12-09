# Windows 使用说明

核心脚本是纯 Python，Windows 上一样跑。需要额外注意的是**编码、字体、路径**三件事，以及**导出环节要换工具**。

---

## 一、装环境

### Python

到 python.org 下 3.9+，安装时勾选 **Add python.exe to PATH**。

```powershell
python --version
```

> **别用 Microsoft Store 版 Python。** 它的沙箱会重定向文件写入，脚本往 `data\` 写文件时可能写进一个虚拟目录，你以为没生成。用官网安装包。

### 可选依赖

```powershell
pip install zstandard          # 只有从微信解密库提公告时需要
```

### 代码页

Windows 控制台默认 GBK（代码页 936）。中文输出在这种环境下有两种坏法：控制台显示乱码，或重定向到文件时被转码。

`run.ps1` 已经在开头设了：

```powershell
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
$OutputEncoding = [System.Text.Encoding]::UTF8
```

直接调单个脚本时，先在 PowerShell 里执行一次 `chcp 65001`。

### 执行策略

第一次跑 `.ps1` 可能被拦：

```
无法加载文件 ...run.ps1，因为在此系统上禁止运行脚本
```

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

只改当前用户，不需要管理员。如果公司策略锁死了，就绕开 ps1 直接跑 python：

```powershell
python scripts\profile_month.py --config chronicle.config.json
python scripts\build_chronicle.py --config chronicle.config.json
```

---

## 二、拿数据：Windows 上没有本章的导出链路

`references/wechat-export-macos.md` 里那套（容器隔离、Frida 抓密钥、副本重签）是 **macOS 专属**，Windows 上完全用不了，别照做。

Windows 上的常规路径：

| 路线 | 做法 | 得到什么 |
|---|---|---|
| A. 第三方导出工具 | 用 PyWxDump / 留痕 / WeChatMsg 等工具，从本机微信库导出指定群为 CSV | 直接进 `prep_export.py` |
| B. 官方「导出聊天记录」 | 微信 → 聊天记录管理 → 导出为文本/HTML | 需要自己写几行清洗成 CSV |
| C. 手工整理 | 每周的「工作要点」直接抄成 txt | 只够喂 `import_notices.py` |

**A 路线最省事。** 这些工具的列名基本都在 `prep_export.py` 的映射表里，多数情况零配置直接过：

```powershell
python scripts\prep_export.py 导出.csv -o data\chat.csv
```

报表会告诉你条数、时间跨度、空月。**先看空月**——如果目标是一年但中间断了好几个月，回去重新导出，不要硬跑。

> 本 skill **不包含**微信数据库解密代码。那部分依赖具体版本、具体机器，跟着上游工具走更稳。这个 skill 从「已经拿到消息」这一步开始。

---

## 三、跑

```powershell
cd 你的工作目录

# 第一次：建配置
copy wechat-group-chronicle\config\example.json chronicle.config.json
notepad chronicle.config.json          # 改 org / group / board

# 分析 + 渲染
.\wechat-group-chronicle\scripts\run.ps1

# 指定月份
.\wechat-group-chronicle\scripts\run.ps1 2026-11
```

产出在 `output\chronicle\`：

```powershell
start output\chronicle\月志-合订.html
```

---

## 四、字体

`_common.py` 按 `sys.platform` 自动选字体栈：

```python
"win32": {
    "title": '"Source Han Serif SC","Noto Serif SC","SimSun",serif',
    "body":  '"Microsoft YaHei","PingFang SC",system-ui,sans-serif',
    "mono":  'Consolas,"Cascadia Mono",monospace',
}
```

- 标题优先思源宋体（装了就用，更接近设计意图），退到系统自带 **SimSun（宋体）**
- 正文 **Microsoft YaHei（微软雅黑）**
- 数字用 **Consolas**

不装思源宋体也能看，只是标题会变成 SimSun，笔画比设计稿略细。想更接近原稿，装一下 [思源宋体](https://github.com/adobe-fonts/source-han-serif/releases)（免费）。

**不要**在配置里硬写 `"Songti SC"`——Windows 没有这个字体，会退到 Georgia，中文直接变衬线西文字形。

---

## 五、转 PDF

浏览器打开 `月志-合订.html` → 打印（Ctrl+P）：

| 设置 | 值 |
|---|---|
| 目标 | Microsoft Print to PDF |
| 纸张 | A4 |
| 边距 | 无 |
| 背景图形 | **勾选**（不勾选配色全丢） |
| 缩放 | 默认 |

合订本每个 `.sheet` 已经设了 `page-break-after: always`，会自动一月一页。

批量转（需要 Node + Playwright）：

```powershell
npm i playwright
node -e "..."   # 见 troubleshooting.md「转 PDF 时版面被切」
```

---

## 六、Windows 上特有的坑

| 症状 | 原因 | 改法 |
|---|---|---|
| 文件生成了但 `data\` 里找不到 | Microsoft Store 版 Python 的虚拟化 | 换官网版 Python |
| 中文全问号 | 控制台 GBK | `chcp 65001` 或走 `run.ps1` |
| `\.\run.ps1 不是内部或外部命令` | 少了 `.\` | `.\scripts\run.ps1` |
| 报 `UnicodeEncodeError: 'gbk' codec` | 脚本 print 中文到重定向文件 | `set PYTHONIOENCODING=utf-8` |
| 路径含中文报错 | 老式 cmd 的代码页问题 | 用 PowerShell，别用 cmd |
| 标题变西文衬线 | 字体栈里硬写了 macOS 字体 | 见上一节 |

### 一个必查项

跑完先看这行输出：

```
干净文本 7675 / 噪音 22278
```

如果 `干净文本` 是 0 或个位数，一定是 `类型` 列没对上（导出工具的编码是英文/数字），去看 `troubleshooting.md` 的「类型列」一节。**别急着调渲染，问题在输入。**

---

## 七、和 macOS 的差异清单

| 项 | macOS | Windows |
|---|---|---|
| 微信库导出 | 完整支持（见 `wechat-export-macos.md`） | 用第三方工具，产出 CSV |
| 一键脚本 | `./scripts/run.sh` | `.\scripts\run.ps1` |
| Python | 系统自带或 brew | 官网安装包（**不要 Store 版**） |
| 标题字体 | Songti SC | Source Han Serif / SimSun |
| 控制台编码 | UTF-8 | 需 `chcp 65001` |
| 换行 | LF | 脚本用 `newline=''` 写 CSV，Excel 打开正常 |
