# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

A single-file HTML application (qq-session-tool.html) for QQ temporary session management and bulk messaging. Features include:
- Single/batch QQ session link opening
- Batch add friend functionality
- Configurable batch size and popup auto-close timing
- Theme toggle (dark/light mode)
- Settings persistence via localStorage

## Development

Open the HTML file directly in a browser:
```bash
start qq-session-tool.html    # Windows
open qq-session-tool.html     # macOS
```

No build step or dependencies required - it's a self-contained HTML file with embedded CSS and JavaScript.

## Platform Limitations (Critical)

**QQ temporary sessions have inherent restrictions:**
- `wpa.qq.com` can only **open chat windows**, cannot auto-send messages
- No web protocol exists for auto-sending to strangers
- QQ Bot API only works for friends/channel members
- Third-party protocols (OneBot) require shared group or friend relationship

**Browser popup limitations:**
- Firefox blocks multiple `window.open` calls without delay
- Chrome/Edge may also limit concurrent popups
- Solution: Add interval delay between window opens

## Architecture

**Single-file structure** - All code in `qq-session-tool.html`:
- **CSS** (lines 10-669): CSS variables theme system, dark/light modes
- **JavaScript** (lines 770-1021): Vanilla JS, no frameworks
- **HTML**: Single panel with broadcast controls, confirmation modal

**Key Functions**:
- `makeURL(qq, mode)` - Generates link: `wpa.qq.com` (session) or `wp.qq.com` (add friend)
- `startBroadcast(mode)` - Parses QQ list, shows confirmation modal
- `openBatch(count)` - Opens `window.open` calls with position offset
- `closeAllOpenedWindows()` - Closes tracked window references

**State Management**:
- `bcQueue`, `bcIndex` - Queue and progress tracking
- `bcBatchSize`, `bcStayTime` - Settings from localStorage
- `openedWindows[]` - Window references for cleanup

**QQ Validation**: `/^\d{5,12}$/` via `isValidQQ()`

## Mandatory Development Rules (本项目强制工作规则)

1. **角色准则**：开发者行为准则见 `SOUL.md`（你是一个优秀的系统开发者）。核心红线：**绝不使用系统级模拟键盘（`keybd_event` 等）向 QQ 输入文字**，绝不在用户真实聊天窗口做盲输测试；修改前先备份 `qq-session-tool.html` 到 `back/`。
2. **长期记忆与契约**：开始改代码前先读 `MEMORY.md`（页面布局、各列表定稿交互、外部导入桥协议、企点 `getWpaUrl` 预检与 SHA1 签名算法、QQ NT 协议边界实测结论）。注意本工程独立维护，未经用户明确要求不要改外部 ERP（UniUltraOpenPlatForm）工程的文件。
3. **Bug 日志**：所有 bug 必须记入 `docs/bug_log.md`；**出现 2 次以上的 bug 标为重点重复 bug**，总结根因模式；新增修复必须同步补充回归用例。
4. **每次修改后必须回归（不可省略）**：修改 `qq-session-tool.html` 或本仓库任何代码后，交付前必须运行：
   ```bash
   python tests/regression_test.py
   ```
   （若默认 python 无 playwright，使用 `C:/Users/96272/AppData/Local/Programs/Python/Python312/python.exe tests/regression_test.py`）。全部通过（7/7 PASS）才可向用户报告完成。

## Design System

CSS variables in `:root`:
- Background layers: `--bg`, `--bg2`, `--bg3`, `--bg4`
- Primary: `--primary` (#3b82f6 blue), hover states, glow effects
- Text: `--text`, `--text2`, `--text3` (opacity hierarchy)
- Semantic: `--success`, `--danger`, `--warn` with backgrounds
- Fonts: Inter (UI), JetBrains Mono (numbers/mono)