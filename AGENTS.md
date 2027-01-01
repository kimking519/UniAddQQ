# AGENTS.md — UniAddQQ 工程指引

本工程是单文件 HTML 应用 `qq-session-tool.html`（QQ 临时会话批量打开工具）。工作前先阅读：

1. **`SOUL.md`** — 你是一个优秀的系统开发者：排错根因优先、尊重平台边界不伪造结果、安全红线（严禁模拟键盘向 QQ 输入文字、严禁盲动真实聊天窗）、测试数据隔离。
2. **`MEMORY.md`** — 长期工程记忆：金蓝主题、2:1 布局、各列表定稿交互契约（已成功单击打开、失败列表单击复制显示「✔ 已复制」不开窗）、重置恢复快照的语义、外部导入桥协议（`applyExternalImport` / `#icImport`）、企点预检 SHA1 签名与 QQ NT 协议边界。
3. **`docs/bug_log.md`** — 历史 Bug 日志。每次出现 bug 必须记录；**出现 2 次以上的 bug 标重点重复**。

## 强制纪律：每次修改后必须回归之前的 Bug
- 修改前先备份 HTML 到 `back/qq-session-tool.before-<说明>-backup.html`。
- 新修复的 bug 同时补充到 `docs/bug_log.md` 和 `tests/regression_test.py` 用例中。
- **每次改完代码交付前，在项目根目录运行：**
  ```bash
  python tests/regression_test.py
  ```
  （无 playwright 的默认解释器可换用 `C:/Users/96272/AppData/Local/Programs/Python/Python312/python.exe tests/regression_test.py`）。必须全部 PASS 才算完成。
- 未经用户明确指令不执行 `git commit` / `git push`，不覆盖工作区已有未提交改动；不修改外部 ERP（UniUltraOpenPlatForm）工程的代码。
