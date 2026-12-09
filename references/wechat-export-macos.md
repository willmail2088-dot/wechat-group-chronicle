# macOS：从微信库里把记录拿出来（仅 macOS）

> **Windows 用户不用读这一份。** 这一整套依赖 macOS 的容器机制、代码签名和 Frida attach，Windows 上无法复现。Windows 走 `windows.md` 的第三方工具路线。

这一份解决一个问题：**怎么把另一个账号（比如领导）的群聊记录，完整地拿到本机并解密成可读的数据库。**

前提：那个群在本机微信里只显示最近两三个月。PC 端记录是本地存储的，服务器只为多端同步短暂保留——**本机能看到的，才是能导出的上限**。所以要拿到更长的历史，得让那个账号在本机登录一次，并且做一次「聊天记录迁移」。

---

## 一、原理（不懂也能操作，但懂了少踩坑）

微信 4.x 的数据库是 WCDB，本质是 SQLCipher 4 变体：

| 参数 | 值 |
|---|---|
| 加密算法 | AES-256-CBC |
| 完整性 | HMAC-SHA512 |
| 页大小 | 4096 |
| 密钥派生 | PBKDF2，256,000 轮 |
| 密钥粒度 | **每个库一个独立的 32 字节 `enc_key`** |

关键结论：**密钥按机器生成，不跨机**。把 A 电脑的加密库拷到 B 电脑，用 B 电脑抓的密钥解不开；反过来 A 的密钥能解 A 的库，但库一旦被重装/重置也失效。

所以顺序必须是：**先在这台机器上登录 → 抓这台机器的密钥 → 解这台机器上的库**。

---

## 二、准备：做一个隔离的微信副本

**为什么需要副本**：本机已有的微信容器里有你自己账号的数据（可能几个 GB）。让领导在你的微信里登录，会把你的账号挤下线，数据也混在一起。所以需要一个**独立的 App + 独立的容器**。

### 2.1 确认官方容器的状态

```bash
ls -la ~/Library/Containers/ | grep -i tencent
du -sh ~/Library/Containers/com.tencent.xinWeChat
```

如果官方 `com.tencent.xinWeChat` 容器是空的（从未登录过），可以直接用它登录领导的号，不用做副本。**这是最省事的情况。**

有数据就得做副本：

```bash
# APFS 写时复制克隆，几乎不占额外空间、且不会重新同步
cp -cR /Applications/WeChat.app tools/wechat4-db-decrypt/.runtime/WeChat-Leader.app

# 改 Bundle ID（否则会共用同一个容器）
/usr/libexec/PlistBuddy -c "Set :CFBundleIdentifier com.tencent.xinWeChat3" \
  tools/wechat4-db-decrypt/.runtime/WeChat-Leader.app/Contents/Info.plist
```

### 2.2 重签（必须带三项授权）

```bash
cat > /tmp/ent.plist <<'EOF'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>com.apple.security.get-task-allow</key><true/>
  <key>com.apple.security.cs.disable-library-validation</key><true/>
  <key>com.apple.security.cs.allow-unsigned-executable-memory</key><true/>
</dict></plist>
EOF

codesign --force --deep --sign - \
  --entitlements /tmp/ent.plist \
  tools/wechat4-db-decrypt/.runtime/WeChat-Leader.app
```

验证：

```bash
codesign -d --entitlements - tools/wechat4-db-decrypt/.runtime/WeChat-Leader.app
# 必须看到上面三项都在
```

> **坑：`codesign --force --deep --sign -` 如果不带 `--entitlements`，会把原有授权全部清空**（实测重签前后条目从 3 掉到 0）。没有 `get-task-allow` 就 attach 不上，报错是含糊的 "attach 失败"。所以一定要显式带。

> **坑：`--deep` 会连带清掉沙盒开关。** 重签后的 App 是非沙盒的，数据目录可能不在 `~/Library/Containers/<bundleid>/` 而在 `~/Library/Application Support/`。用 `lsof -p <pid>` 看它实际打开了哪些路径，别猜。

### 2.3 确认能启动到扫码页

```bash
open tools/wechat4-db-decrypt/.runtime/WeChat-Leader.app
sleep 5
pgrep -fl "WeChat-Leader.app/Contents/MacOS/WeChat"
```

看到二维码就对了。**先不扫。**

---

## 三、抓密钥：必须在扫码之前挂上

顺序错了就白扫一次码（要领导再扫一次是很麻烦的事）。

```bash
# 1. 取 PID
PID=$(pgrep -f "WeChat-Leader.app/Contents/MacOS/WeChat$")

# 2. 挂 hook（后台跑，窗口 90 分钟）
python3 scripts/macos/attach_hunt.py "$PID" 5400

# 看到 ARMED 才算挂上。没看到 ARMED 就停下，别让领导扫码。
```

### 为什么要在扫码前挂

密钥是**写库时**经由 `CCKeyDerivationPBKDF` 派生出来的。扫码登录、拉取数据、迁移聊天记录，每一步都在写库。挂晚了就错过前面那些库的密钥，后面 map 校验会不通过。

覆盖窗口要够长：一年聊天记录迁移通常十几分钟到半小时，加上登录、建库，留 90 分钟比较稳。

### 然后才扫码

**手机这边操作**：

| 步骤 | 操作 |
|---|---|
| 1 | 用那个账号的手机微信扫屏幕上的二维码，点「登录」 |
| 2 | 我 → 设置 → 通用 → **聊天记录迁移与备份** → 迁移到电脑 |
| 3 | 选 **「迁移部分聊天记录」**（不要选「全部」——会附带几万张图片，多花一两小时） |
| 4 | 只勾选目标群 |
| 5 | 手机和电脑连**同一个 WiFi**；迁移时不要锁屏，不要切走 |
| 6 | 电脑端弹「是否接收聊天记录」→ 点**接收** |

迁移是**合并**，不会覆盖电脑上已有的记录。

### 进程会退出怎么办

副本的 UI 进程可能在登录后重建，导致 attach 的会话断开。日志里会看到 `会话断开`。这种情况用**兜底路线**：

1. 等微信完全启动、数据落盘
2. 用 `pgrep` 重新取 PID（可能是新的子进程）
3. 重新 `attach_hunt.py`，然后在微信里随便点几下触发一次写库
4. 如果还是抓不全，就只能再扫一次码

---

## 四、密钥匹配校验（不要跳过）

抓到的是**候选**密钥，必须验证每个库都能开：

```bash
cd tools/wechat4-db-decrypt
./.venv/bin/python -m wxexport.keys.map \
  --db-dir "<db_storage 绝对路径>" \
  --key-file <抓到的密钥文件>
```

输出必须是 **N/N 全匹配**。不是全匹配就停下——说明有库的密钥没抓到（通常是挂 hook 晚了，或某个库在此期间没被写过）。

然后解密：

```bash
./.venv/bin/python -m wxexport.decrypt \
  --db-dir "<db_storage>" \
  --out-dir data/decrypted \
  --keys data/all_keys.json
```

要求 **0 失败**。

---

## 五、导出群聊

```bash
WXEXPORT_DECRYPTED_DIR=data/decrypted ./.venv/bin/python -m wxexport.export.chats \
  --username "<群ID>@chatroom" \
  --out data/export
```

群 ID 在 `contact.db` 里查：

```bash
python3 -c "
import sqlite3
c=sqlite3.connect('data/decrypted/contact/contact.db'); c.text_factory=bytes
for u,n in c.execute(\"select username,nickname from contact where nickname like '%关键词%'\"):
    print(u.decode('utf-8','ignore'), n.decode('utf-8','ignore'))
"
```

---

## 六、归档：让它一次抓完，永远不用再抓

**这一步比导出更重要。** 做完之后，后面的所有分析、重跑、换口径，都不再需要登录、不需要扫码、不需要微信在跑。

要归档三样：

```
db_backup/
├── xwechat_files/db_storage/    加密库原始副本（含 wal）
├── all_keys.json                每个库的 32 字节 enc_key
├── hunted_keys.txt              N 条候选原始记录（留档，便于排查）
└── SHA256SUMS.txt               校验清单
```

```bash
# 生成校验清单
cd db_backup
shasum -a 256 all_keys.json hunted_keys.txt > SHA256SUMS.txt
find xwechat_files/db_storage -name "*.db" | sort | while read f; do
  shasum -a 256 "$f" >> SHA256SUMS.txt
done

# 验证
shasum -a 256 -c SHA256SUMS.txt | grep -c "OK$"
```

### 为什么可以「永远不用再抓」

`all_keys.json` 里存的是每个库最终的 **32 字节 `enc_key`**，不是账号密码、不含盐、不含机器指纹。解密流程是：

```
enc_key → 页 1 HMAC 校验 → 逐页 AES 解密
```

纯数学，跟微信、跟登录态、跟这台电脑都没有关系。领导退出登录、微信卸载、换台电脑，密钥照样能用（只要库文件还是那一份）。

### 怎么证明这一点

把加密库和密钥**只**拷到一个隔离目录（脱离微信进程），重解一遍，比对条数：

```bash
mkdir -p /tmp/offline_test && cd /tmp/offline_test
cp -R <归档>/db_storage .
cp <归档>/all_keys.json .

cd <工具目录>
./.venv/bin/python -m wxexport.decrypt \
  --db-dir /tmp/offline_test/db_storage \
  --out-dir /tmp/offline_test/out \
  --keys /tmp/offline_test/all_keys.json

# 与原始解密结果比对条数、时间戳，必须完全一致
```

这一步能过，就说明归档是自足的。**别只口头保证，跑给他看。**

### 边界

- 归档是**那一刻的快照**。以后再来的新消息不在里面。
- 已有库的密钥永久有效，只需重新拷库文件。
- 万一微信日后滚出**新库**（`message_3.db` 之类），那一个新库才需要补密钥。

---

## 七、清理

领导那边：登录状态下退出、关窗口、走人即可。**之后不需要再做任何操作。**

本机这边：

```bash
# 副本 App 与容器（归档完成后可以删）
rm -rf ~/Library/Containers/com.tencent.xinWeChat3
rm -rf tools/wechat4-db-decrypt/.runtime/WeChat-Leader.app
```

**归档目录不要删。** 它是唯一的数据来源。

---

## 八、坑清单

| 症状 | 原因 | 改法 |
|---|---|---|
| `attach 失败` | 重签没带 `get-task-allow` | 按 2.2 重签，必须带 `--entitlements` |
| 挂上了但一个密钥都没抓到 | 挂晚了（扫码之后才挂） | 退出重来，**先挂 hook 再扫码** |
| map 校验 N/M（部分匹配） | 有几个库在 hook 挂上之前就写过 | 补抓：重新 attach 后触发写库；或接受缺失（那部分库解不开） |
| 解密 0 成功 | 密钥文件格式不对，或拿去解了别的库 | 确认是同一批库的密钥 |
| 副本启动就崩 | Gadget 注入版与微信 fork 冲突 | 改用外部 attach（本文件的方式），不要注入 |
| 数据目录找不到 | `--deep` 重签清掉了沙盒 | `lsof -p <pid>` 看实际路径 |
| 迁移很慢 | 选了「全部聊天记录」，附带大量图片 | 重来，选「迁移部分聊天记录」只勾目标群 |
| 迁移后记录还是不全 | 手机端本地就没那么多 | 手机上先看那个群能翻多久，那就是上限 |

---

## 九、法律与伦理

- 这套流程只应用于**账号本人授权的设备与数据**。让领导登录、授权你导出，是合法前提。
- 导出的是单位内部工作记录，含真实姓名。传播范围自己把握。
- 密钥和加密库等同于数据本身，归档要放在受控位置，不要随手传到网盘或聊天工具。
