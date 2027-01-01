# MEMORY.md — UniAddQQ 工程长期记忆

> 每次在此工程工作前先读 `SOUL.md` 与本文件；排查历史问题时查 `docs/bug_log.md`；改完代码必须运行 `tests/regression_test.py` 回归。

---

## 1. 工程与运行环境基础

- **工程路径**：`E:\WorkPlace\7_AI_APP\UniAddQQ`
- **核心交付物**：单文件 `qq-session-tool.html`（约 3300 行），包含内联 CSS 和多个原生 `<script>` 块，无构建步骤、无 npm 依赖。
- **两种打开方式**：
  1. 直接双击 / 浏览器 `file:///E:/WorkPlace/7_AI_APP/UniAddQQ/qq-session-tool.html` 打开；
  2. 由外部 ERP（UniUltraOpenPlatForm）通过其同源路由 `/uniqq/qq-session-tool.html` 或 pywebview 独立窗口打开并导入参数。
  - 注意：本仓库独立维护，**不要在未获用户明确要求时去改 ERP（UniUltraOpenPlatForm）工程的代码**。
- **Git 与备份惯例**：
  - 这是独立 git 仓库，工作区常有用户未提交的改动（如外部导入桥代码），**不要 `git checkout --` 覆盖工作区**，不要擅自 `git commit` 或 `push`（推送由人工测试后手动执行）。
  - 修改前把当前 HTML 备份到 `back/qq-session-tool.before-<简短说明>-backup.html`。
- **本机工具链（Windows）**：
  - 跑 Playwright 用系统 Python：`C:/Users/96272/AppData/Local/Programs/Python/Python312/python.exe`（已装 `playwright`）。
  - 浏览器用 `p.chromium.launch(headless=True, channel="msedge")`（默认 chromium headless shell 可能缺失）。
  - JS 语法检查：把 `<script>` 块写到临时 `.js` 文件跑 `node --check`。
  - Windows 剪贴板测试需 `browser.new_context(permissions=["clipboard-read", "clipboard-write"])`。
  - 截屏窗口像素前必须调 `ctypes.windll.shcore.SetProcessDpiAwareness(2)`（非 DPI 感知进程 `GetWindowRect` 坐标缩放错位会截到前景别的窗口）。

## 2. 外部导入桥契约（对接 IC/华强采集器）

在 `qq-session-tool.html` 末尾的「外部导入桥」IIFE 中：

- **URL Hash 导入**：支持 `#icImport=<encodeURIComponent(JSON)>`，页面加载及 `hashchange` 时 `consumeImportHash()` 解析后调用 `applyImportPayload(payload)`，成功后在成功后抹掉 hash。
- **全局函数导入**：`window.applyExternalImport = applyImportPayload`，可直接传入对象（供同源窗口/脚本注入）。
- **payload 支持的字段**：
  - `qqs`（数组或文本，经 `parsQQList` 过滤 `/^\d{5,12}$/` 并去重）、`text`（备选）
  - `name`（任务标签 `taskLabel`，最长 120 字）
  - `model`（或 `partNumber`/`keyword`）：写入 `window.currentModel` 与 `#archive-model-input`
  - `inquiry`：询价语句，写入 `#inquiry-text` 并持久化 localStorage `uniqq_inquiry_text`
  - `source`：`'ic'` 或 `'hqew'`，用于显示对应平台「搜索直达 ↗」链接（`#search-source-links`，localStorage `uniqq_source_links_v1`）
- **行为边界**：导入只填参数，**绝不自动开始群发**；`applyImportPayload` 返回 `true`/`false`（`qqs` 为空返回 `false` 不更新）。导入后会 `resetBroadcast()` 并重置当前会话状态。
- **bridge IIFE 内的全局暴露**：内联 `onclick` 调用的函数必须挂到 `window`（如 `window.applyExternalImport`、`window.copyInquiryText`、`window.setInquiryText`、`window.toggleWindowTopmost` 等），否则报 `ReferenceError`。

## 3. 页面结构、主题与交互契约（截至最近用户确认的定稿）

- **主题**：金蓝主题（深邃午夜藏蓝 `#0a1430`/`#101e40` + 香槟金 `#d6b878`，顶部金细线中央金菱形装饰、淡星芒背景）。
  - 三态切换按钮：`◐ 跟随系统`（监听 `prefers-color-scheme` 变化实时变）、`◆ 金蓝`、`☀ 浅色`，存 localStorage `qq_theme_mode`（`'system'|'dark'|'light'`），兼容旧键 `qq_theme`。
  - 浅色模式文字色阶已加深确保对比度（`--text #0b1936`、`--text2 #25395d`、`--text3 #475d82`）。
- **布局**：`.bc-layout` 左右比例 **2 : 1**（`minmax(0, 2fr) minmax(340px, 1fr)`，小于 1060px 自动单栏）。
  - **左栏顺序**：`#task-label-card`（📋 当前任务，常驻显示，无任务显示占位文字）→ `#inquiry-card`（💬 询价语句，双击文本复制整句）→ `#settings-card`（⚙️ 群发设置）→ `#success-card`（✅ 已成功的 QQ）→ `#failed-list-card`（无法发起会话 / 未打开的 QQ）→ `#progress-shell`（进度统计，空闲自动隐藏）。
  - **右栏顺序**：`.right-top-bar`（左侧 `有效 QQ：N 个` 计数，右侧常驻按钮：`✕ 关闭所有窗口`、`⏹ 停止自动批次`（仅自动批次运行时显示）、`↺ 重置`）→ `▶ 打开临时会话` 按钮行 → QQ 号列表（`#bc-qq-list`）→ 🗂️ 结果归档（`#archive-card`）。
- **各列表交互（用户多次调整后的定稿，勿回退）**：
  - **✅ 已成功的 QQ**：只收录成功弹出的号码；**单击号码直接打开该 QQ**（先预检拿官方最新签名链接再拉起）；显示绿色「✔ 已打开」标记（`localStorage: uniqq_clicked_map_v1`，按型号记忆）。头部有「清除标记」「复制全部」。卡片上的「打开第一个/下一个」按钮已被用户要求删除（`.seq-bar` 不存在，勿加回）。
  - **无法发起会话 / 未打开的 QQ**：
    - 卡片**只显示 QQ 大号码**（不显示原因小字、不放「复制+唤起QQ」「资料页」按钮；原因只放在悬停 `title` 里）。
    - **单击 = 复制 QQ 号到剪贴板并显示「✔ 已复制」标签**（存 localStorage `uniqq_copied_map_v1`，按型号记忆），**不打开窗口**；双击也只复制、不开窗口（已去掉 `ondblclick` 打开绑定）。
    - 不显示「已打开过」标签（只有单击复制才显示「已复制」）。
    - 「清除标记」和「重置」会一并清掉当前型号的已复制标记。
- **重置按钮（`#bc-reset-btn` → `resetToInitialState()`）**：
  - **不是清空成空白页**，而是恢复「刚刚打开导入参数时的状态」：原 QQ 列表、当前任务标签、询价语句（快照存 `window.__importSnapshot` + `sessionStorage: uniqq_open_snapshot_v1`）；
  - 同时清掉运行进度、成功/失败列表、已打开/已复制标记、关闭本页网页跳转窗口、停止自动批次倒计时，开始按钮恢复 `▶ 打开临时会话` 可点状态；
  - 若是手动录入（无导入快照），保留当前手动输入的 QQ/任务/询价语句不抹空。
- **「已完成」弹框**：当成功列表全部「已打开」且失败列表全部「已复制」（其中某列表为空不阻塞）时，`closeAllOpenedWindows()` 关闭所有跟踪的网页跳转窗口（原生 QQ 聊天窗不在 `openedWindows` 内不受影响），弹出金蓝居中大弹框「🎉 已完成」。同轮只弹一次（`window.__doneModalShown`），新批次/重置/清标记后重新允许。

## 4. 企点预检与 QQ NT 协议关键事实（实测结论，勿反复踩坑）

- **`wpa.qq.com/msgrd` 的真实行为**：302 → 企点商通跳转页 → `https://admin.qidian.qq.com/static_proxy/b2b-qq/wpa-link/index.html#/person?uin=<QQ>`。
  - 对方未开通临时会话时页面显示「抱歉，无法发起临时会话，您可以先添加对方为好友」，仅凭 `window.open` 返回非空窗口句柄**无法区分**，必须靠接口预检。
- **企点官方判定接口**：`GET https://gateway.qidian.qq.com/v1/b2b/wpa/getWpaUrl?terminal=1&uin=<QQ>&_t=<ts_ms>`
  - 返回 `code: 0` 且 `data.url` 非空 = 真正能发起会话；且 `data.url` 是**带官方签名的 `tencent://` 链接**（如 `tencent://QQInterLive?...` 或 `tencent://message/?...&SigT=...`），直接拉起可跳过网页直开 QQ 聊天窗。
  - 返回 `code: 459003`（`message: 未开通临时会话`）= 确定无法发起临时会话；其他非 0 code 亦为失败。
- **SHA1 签名算法**（由官方公开 JS `major`/`vendors` 包还原并实测验证，纯 HTTP 调用 3 个 QQ 并发约 0.2s）：
  - `query = f"terminal=1&uin={uin}&_t={ts}"`
  - `raw = f"wpaIJSOD29whda@hqfD#21;;{query};{nonce};{ts}"`（`skey` 为空所以 `signKey` 后两个分号 `;;`，分隔符 `;`，`x-nonce` 为 uuid4，`x-ts` 与 `_t` 同值毫秒时间戳）
  - 请求头需带：`Origin: https://admin.qidian.qq.com`、`Referer: https://admin.qidian.qq.com/`、`X-Requested-With: XMLHttpRequest`、`x-app-version: 1.0.0`、`x-platform: web`、`x-nonce`、`x-ts`、`x-sign = sha1(raw).hexdigest()`。
  - 注意：裸请求不带签名头会返回 `{"code":10001,"message":"parameter error"}`。
  - 在本机系统签名逻辑由 ERP 后端 `Sills/wpa_precheck.py` 提供（接口 `POST /api/uniqq/precheck`）；若 `file://` 直接打开 UniAdd 时预检接口未登录返回非 200，前端回退普通链接打开并 toast 提示。测试本文件内部逻辑时可 mock `precheckQQsRemote` 做确定性回归。

- **QQ NT（本机 `C:\Program Files\Tencent\QQNT`，版本 9.9.38）实测协议边界**：
  - `tencent://` 与 `mqqapi://` 由 `Timwp.exe` 转发到本机 QQ NT 的本地 HTTP 服务 `POST /tencent`。
  - 实测 `tencent://AddBuddy/...`、`tencent://Search/...` 弹「当前QQ暂不支持该内容」；`tencent://AddContact/...` 参数不符不弹窗（乱传 `ntqq-open` JSON schema 会弹「schema 不合法！」提示框）。
  - **不存在可用的链接把 QQ 号自动预填进 QQ NT 内部搜索框**。替代方案（由 ERP 侧提供过安全辅助按钮，现页面已按用户要求撤下入口）：只复制 QQ 到剪贴板 + 只切窗口焦点，由人工粘贴搜索。**永远不要模拟键盘往 QQ 里打字**（曾实测因弹窗拦截导致文字误入聊天输入框，已清理，列为安全红线教训）。

## 5. 常用文件与文档索引

- `SOUL.md`：开发者行为准则与强制工作纪律（含安全红线、回归纪律）。
- `MEMORY.md`：本文件（长期工程记忆与定稿契约）。
- `docs/bug_log.md`：历史 Bug 日志（含根因、修复、防复发规则，出现 ≥2 次的问题重点标注）。
- `tests/regression_test.py`：一键回归脚本（只测本工程 HTML，不依赖外部 ERP、不碰真实数据），每次修改后必跑。
- `back/`：历次修改前的 HTML 备份。
