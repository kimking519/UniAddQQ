# UniAddQQ Bug 日志与回归规则

> **维护规则（强制）**：
> 1. 本工程中出现的 bug 和错误必须记录到本文件，写明日期、现象、根因、修复方案和防复发用例。
> 2. **同一个问题出现 2 次以上必须标为「重点重复 bug」**，重点总结根因模式，下次动手前先看相关条目。
> 3. **每次修改代码后必须运行历史 Bug 回归脚本**：`python tests/regression_test.py`（在项目根目录执行）。新修的 bug 要同步往回归脚本里补用例。
> 4. 测试脚本失败先区分是「测试脚本自身的竞态/状态污染」还是「产品真实缺陷」：测试脚本本身也要写对（曾因测试脚本没重置按钮状态/用了 `about:blank` 加载时序/未考虑闭包等原因误报失败，见 BUG-UQ-08 后附测试工程教训）。

---

## 🔥 重点重复 Bug（出现 2 次以上，务必警惕同类模式）

### 重点 1（BUG-UQ-01）：「无法发起会话 / 未打开的 QQ」误判与把未开通 QQ 标成功（共反复 4 轮）

- **首次出现**：2027-01-01
- **各轮现象与根因演变**：
  1. **旧自动关闭计时逻辑乱判失败**：`openBatch` 在 `autoCloseEnabled` 开启时设置 `setTimeout(bcStayTime)`，只要时间到时 `win && !win.closed`（窗口还开着）就推入 `failedQQs` 并把状态标成红色「失败」，然后关窗。实际上用户还在往窗口里粘贴询价话术（一批 10 个窗口只有 20 秒停留，根本粘不完），或者窗口停在网页上，于是大量 QQ 被误判进「无法发起会话的 QQ」。「收集失败」按钮（`collectFailedQQs`）也是把所有未关窗口一锅端。
  2. **改成「窗口弹出即成功」后反向误判**：按反馈修掉了「窗口没关 = 失败」，改成了「窗口成功 `window.open` 出来（非空句柄）就算成功，加入 `successQQs`」。但用户实测 `https://admin.qidian.qq.com/...uin=3868350295` 窗口里显示的是「抱歉，无法发起临时会话 / 您可以先添加对方为好友」，却被标成了成功！
  3. **失败列表标记又混了「已打开」**：后续给号码加「已打开」标记时，`openFailedQQDirectly`（打开失败卡）也调用 `markQQClickedOpened`，导致没复制过的失败 QQ 被标上「已打开过」；再后来单击改复制、双击仍调打开，浏览器 `dblclick` 先触发两次 `click`，双击又把「已复制」标上了。
- **最终修复方案（定稿，勿回退）**：
  - **成功与失败的权威判定走后端企点官方网关预检**：调用 `gateway.qidian.qq.com/v1/b2b/wpa/getWpaUrl`（带正确 SHA1 签名头），`code === 0` 才表示可发起会话并返回官方 `tencent://` 签名协议 URL；`code === 459003` 明确表示「未开通临时会话」；网络超时 `ok = null` 标为未知待核查，**绝不归成功**。
  - **未开通的不开网页**：`precheck` 模式对 `ok === false` 的 QQ 绝不 `window.open` 也不拉起协议，直接进失败列表；即使选 wpa 网页模式也先预检过滤。
  - **失败卡纯复制语义**：失败卡只显示 QQ 号；单击 = 复制到剪贴板并显示「✔ 已复制」（存 localStorage `uniqq_copied_map_v1`，按型号记忆）；去掉了双击打开绑定，去掉了「已打开过」标记与原因小字、复制/资料页按钮。
- **防复发回归用例**：`tests/regression_test.py` 中 `case_precheck_filter`、`case_failed_list_copy_only`。

---

## 各专项 Bug 详细记录

### BUG-UQ-02：状态被覆盖与闭包共享变量导致更新错行（2027-01-01）
- **现象**：
  1. 浏览器拦截了弹窗（`window.open` 返回 `null`），代码在 `else` 分支把状态设成红色「拦截」，但紧接着几行代码无条件执行 `statusEl.textContent = '已打开'; className = 'status-sent'`，队列里显示「已打开」，失败列表里却又有它，自相矛盾。
  2. 自动关闭计时器的 `setTimeout` 回调里用了循环共享变量 `currentIdx`（外层 `let currentIdx` 在批次循环跑完后已经等于列表长度 `N`），导致到期回调去更新 `#bcstatus-N`（根本不存在的节点），真正的第 1 页状态永远停在「已弹出窗口」。
- **修复**：拦截分支用独立标记避免后面覆盖；闭包定时器改用 `itemRec.idx`（创建对象时的快照值），不再引用会被循环修改的 `currentIdx`。
- **回归用例**：`case_failed_list_copy_only`（DOM 结构稳定）与源码静态约束检查。

### BUG-UQ-03：「重置」按钮行为反复改错，清空或恢复了错误状态（共 2 轮，2027-01-01）
- **第 1 轮**：最初点「重置」调用 `resetBroadcast()`，保留 `failedQQs`（注释「不清空 failedQQs，保持累加」），也不清 QQ 列表和询价框，状态不干净。
- **第 2 轮**：改成全清空成空白页（清空 QQ、任务标签、询价语句）。结果用户反馈：「重置后保留原来的 qq、当前任务、询价语句，要和刚刚打开的一样」。
- **最终修复**：维护「打开/导入快照」`window.__importSnapshot`（并写入 `sessionStorage: uniqq_open_snapshot_v1`，刷新不带 hash 后仍可用；归档「载入列表」时同步更新快照）。点重置时恢复到快照里的 `qqsText`、`taskLabel`、`inquiry`；同时清掉进度条、成功/失败列表、已打开/已复制标记、关闭跳转网页、停止自动批次倒计时；无导入快照的手动录入则保留当前录入值不抹空。
- **防复发回归用例**：`case_import_and_reset_snapshot`。

### BUG-UQ-04：「处理队列」与「已成功 QQ」切换、进度容器显隐异常（2027-01-01）
- **现象**：按要求去掉处理队列改成「已成功的 QQ」列表，并加「已打开」芯片与顺序按钮，出现了几个细节 bug：
  1. 进度容器 `#progress-shell` CSS 写了 `display: none`，JS 显隐时用 `shell.style.display = ''` 清空行内样式，导致它仍然命中 CSS 的 `display: none` 一直隐藏。
  2. 「✔ 已打开」标签芯片在鼠标悬停时芯片背景变成金色渐变，而标签本身仍是浅绿字，绿字贴金底看不清。
  3. 加入的「打开第一个 / 打开下一个」控制条后来被用户要求移除，需要连 HTML 和函数干净删除、不留 `null` 引用报错。
- **修复**：显隐显式赋 `'block' / 'none'`；补 `.succ-qq-chip:hover .opened-tag` 白底深绿字样式；删除 `.seq-bar` HTML 与 `openListFirst`/`openListNext` 函数，并检查全文无残留引用。
- **防复发回归用例**：`case_static_and_layout`（断言无 `.seq-bar`、所有 JS 通过 `node --check`）。

### BUG-UQ-05：外部桥 IIFE 内函数未挂 window，内联 `onclick` 点击无效（2027-01-01）
- **现象**：新增的置顶按钮 `onclick="toggleWindowTopmost()"` 点击没反应；测试发现按钮文案没变。原因是 `toggleWindowTopmost` 定义在「外部导入桥」的 IIFE 闭包内部，没有挂到 `window` 上，HTML 全局内联事件找不到它。
- **修复**：在桥内显式挂载 `window.toggleWindowTopmost = toggleWindowTopmost;`（以及 `applyWindowTopmost`、`syncTopmostOnStartup`）。同时桌面 API `set_window_on_top(False)` 在成功关闭置顶后返回了当前状态值 `False`，被前端当成失败，已统一改为「返回 True 代表调用成功」。
- **防复发回归用例**：`case_topmost_toggle`。

### BUG-UQ-09：置顶开关启动延迟任务覆盖用户手动快速点击（回归脚本抓出的真实竞态，2027-01-01）
- **现象**：`syncTopmostOnStartup()` 在页面加载后延迟 600ms 执行 `applyWindowTopmost(want)`，且 `want` 是启动时闭包捕获的旧值。若用户在页面刚打开 600ms 内手动点了置顶切换按钮，600ms 定时器到点后会把用户刚改的状态覆盖回启动时的旧状态。首次回归测试时有时能过、有时失败，正是定时器竞态的典型特征。
- **修复**：新增 `window.__topmostUserTouched` 标记——用户手动调用 `toggleWindowTopmost()` 时置为 `true`；启动 `setTimeout` 回调与 `pywebviewready` 事件检查该标记，若用户已手动操作则直接跳过；同时定时器内实时重新读取 `localStorage` 最新偏好而不是用旧的闭包变量。
- **防复发回归用例**：`case_topmost_toggle`（页面 `domcontentloaded` 后立刻切换，再等 900ms 越过 600ms 定时器断言用户状态未被覆盖）。

### BUG-UQ-06：自动连续执行批次间隔确认框反复弹 & 停止失效风险（2027-01-01）
- **需求**：设置里加自动执行与每批间隔（默认 3 秒）。
- **风险点**：如果直接循环调 `startBroadcast()` 会每一批都弹预览确认框打断自动流程。
- **实现**：在 `openBatch` 完成末尾（含 `openBatchLegacy` 分支）调用 `scheduleAutoNextBatch()`：倒计时期间把按钮置灰显示 `⏳ N 秒后自动打开下一批...`，右侧显示「⏹ 停止自动批次」按钮；计时器到点直接调用 `confirmBroadcast()`（内部直接跑批次不弹预览框）。取消勾选、点停止按钮、点重置都会 `clearTimeout(window.__autoSeqTimer)` 并置 `__autoSeqRunning = false` 中止后续。
- **防复发回归用例**：`case_auto_seq`。

### BUG-UQ-07（安全红线教训）：模拟系统键盘误输入到 QQ 聊天框 & DPI 截图错位（2027-01-01）
- **现象**：为了验证「能否把 QQ 号填到 QQ 搜索框」，脚本用 Win32 `keybd_event` 发送 `Ctrl+F` + `Ctrl+V`。由于当时 QQ 上弹着一个测试产生的「schema 不合法！」模态框，快捷键被拦截，QQ 号被粘进了客户「丹兴达电感」的**聊天消息输入框**（处于未发送草稿状态）。另外早先非 DPI 感知的 `ImageGrab` 因坐标缩放错位截到了前景其他窗口（Kimi 窗口）造成误判。
- **处置**：立即用鼠标坐标点击取消模态框、点击消息框 `Ctrl+A + Delete` 清空未发送草稿并截图核验恢复空白，聊天记录与发送状态未受影响。所有测试临时文件清理。
- **固化红线**（写入 `SOUL.md`）：
  - **本工程测试与功能代码严禁使用系统级模拟键盘（`keybd_event`/`SendInput`）往 QQ 里输入任何文字**；需要用户提供文本时用复制到剪贴板 + 人工粘贴。
  - 回归测试脚本一律在 Playwright 隔离上下文中运行，并 mock `window.open` 与协议 `<a>` 点击，绝不真实弹外部窗口或拉起本机 QQ 协议。

### 附：测试工程教训（回归脚本编写防踩坑）
1. **按钮状态跨场景污染**：连续在一份页面测多个流程时，前一轮结束把按钮置 `disabled`（如 `✓ 全部完成`），后一轮直接点按钮会超时失败。每个场景用独立 `browser.new_context()`，或先显式调用 `resetToInitialState()`。
2. **`file://` 与未登录态预检 fetch 失败**：本地 `file://` 下页面默认调 `/api/uniqq/precheck` 需要 ERP 登录 cookie，纯前端测试要用 mock `precheckQQsRemote` 替身做确定性验证，不能依赖用户网络实时状态。
3. **`node --check` 与剪贴板权限**：JS 抽 `<script>` 块用 `node --check` 验证（注意桥内模板字符串转义）；复制测试必须给 context 授予 `clipboard-read`/`clipboard-write` 权限。
