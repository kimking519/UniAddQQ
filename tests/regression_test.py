"""
UniAddQQ 工程历史 Bug 一键回归测试（自包含，只测本仓库 qq-session-tool.html）。

用法（在 UniAddQQ 项目根目录执行）：
  python tests/regression_test.py
若默认 python 未安装 playwright，可显式使用装有 playwright 的解释器：
  C:/Users/96272/AppData/Local/Programs/Python/Python312/python.exe tests/regression_test.py

安全与隔离承诺：
- 全部测试在 Playwright 隔离无痕上下文中打开 file:// 页面运行，不读写任何外部工程。
- 绝不向操作系统发送模拟键盘输入；window.open 与协议 <a> 点击均做记录替身，不会真实弹 QQ/网页窗口。
- 预检接口用确定性 mock 替身，不依赖外网与第三方登录态。
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
HTML_FILE = ROOT / "qq-session-tool.html"
FILE_URL = "file:///" + str(HTML_FILE).replace("\\", "/")
RESULTS = []


def run_case(case_id, title, fn):
    try:
        fn()
        RESULTS.append((case_id, title, True, ""))
        print(f"✅ PASS [{case_id}] {title}", flush=True)
    except Exception as e:
        import traceback
        detail = f"{type(e).__name__}: {e}\n{traceback.format_exc(limit=3)}"
        RESULTS.append((case_id, title, False, detail))
        print(f"❌ FAIL [{case_id}] {title} -> {type(e).__name__}: {e}", flush=True)


def check_js_syntax(code, label):
    fd, fp = tempfile.mkstemp(suffix=".js")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(code)
    try:
        r = subprocess.run(["node", "--check", fp], capture_output=True, text=True, timeout=30)
        assert r.returncode == 0, f"{label} 语法错误: {r.stderr[:400]}"
    finally:
        if os.path.exists(fp):
            os.unlink(fp)


def fresh_page(browser, init_script=None, perms=True):
    opts = {"viewport": {"width": 1440, "height": 980}}
    if perms:
        opts["permissions"] = ["clipboard-read", "clipboard-write"]
    ctx = browser.new_context(**opts)
    if init_script:
        ctx.add_init_script(init_script)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(FILE_URL, wait_until="domcontentloaded")
    pg.wait_for_timeout(350)
    return ctx, pg, errs


# ---------------- B1: 静态结构、JS 语法、内联事件全局可达性、布局比例 ----------------

def case_static_and_layout(browser):
    txt = HTML_FILE.read_text(encoding="utf-8")
    blocks = re.findall(r"<script>(.*?)</script>", txt, re.S)
    for i, b in enumerate(blocks):
        check_js_syntax(b, f"script#{i}")

    ctx, pg, errs = fresh_page(browser)
    try:
        # 所有内联 onclick 调用的函数必须在 window 全局可访问（防 IIFE 未导出 ReferenceError）
        missing = pg.evaluate("""() => {
            const names = new Set();
            document.querySelectorAll('[onclick]').forEach(el => {
                const code = el.getAttribute('onclick') || '';
                const m = code.match(/([A-Za-z_$][A-Za-z0-9_$]*)\\s*\\(/);
                if (m && typeof window[m[1]] !== 'function') names.add(m[1]);
            });
            return Array.from(names);
        }""")
        assert not missing, f"内联 onclick 调用了未暴露到 window 的函数: {missing}"

        # 已删除的顺序按钮不得复活
        assert pg.locator(".seq-bar").count() == 0
        assert "打开第一个" not in pg.evaluate("document.body.innerText")

        # 左栏定稿顺序与 2:1 比例
        order = pg.evaluate("Array.from(document.querySelectorAll('.bc-col-left > .card')).map(e => e.id)")
        assert order[:4] == ["task-label-card", "inquiry-card", "settings-card", "success-card"], f"左栏卡片顺序不符: {order}"
        ratio = pg.evaluate("""() => {
            const l = document.querySelector('.bc-col-left').getBoundingClientRect().width;
            const r = document.querySelector('.bc-col-right').getBoundingClientRect().width;
            return l / r;
        }""")
        assert abs(ratio - 2.0) < 0.05, f"左右比例不是 2:1: {ratio:.3f}"

        # 常驻关闭按钮可见、默认自动间隔 3 秒
        assert pg.locator("#bc-close-all-top-btn").is_visible()
        assert pg.input_value("#bc-auto-seq-interval") == "3"
        assert not errs, f"页面 JS 异常: {errs}"
    finally:
        ctx.close()


# ---------------- B2: 置顶开关按钮切换与记忆 ----------------

def case_topmost_toggle(browser):
    ctx = browser.new_context(viewport={"width": 1440, "height": 980})
    ctx.add_init_script("""
        window.__topCalls = [];
        window.pywebview = { api: { set_window_on_top: async function(on) { window.__topCalls.push(on); return true; } } };
    """)
    pg = ctx.new_page()
    errs = []
    pg.on("pageerror", lambda e: errs.append(str(e)))
    try:
        # 加载后立即（先于 600ms 启动定时器）取消置顶，再等 900ms 验证启动延迟任务不会覆盖用户手动选择（BUG-UQ-09）
        pg.goto(FILE_URL, wait_until="domcontentloaded")
        pg.evaluate("window.toggleWindowTopmost()")
        pg.wait_for_function("window.__winTopmost === false && document.getElementById('topmostToggleBtn').textContent.includes('开启置顶')", timeout=5000)
        pg.wait_for_timeout(900)
        assert pg.text_content("#topmostToggleBtn") == "📌 开启置顶", "启动延迟任务覆盖了用户刚手动切换的置顶状态"

        pg.click("#topmostToggleBtn")
        pg.wait_for_function("window.__winTopmost === true && document.getElementById('topmostToggleBtn').textContent === '📌 置顶中'", timeout=5000)
        assert pg.evaluate("localStorage.getItem('uniqq_on_top_pref_v1')") == "1"
        assert not errs, errs
    finally:
        ctx.close()


# ---------------- B3: 导入桥、询价复制、搜索直达链接、重置快照 ----------------

def case_import_and_reset_snapshot(browser):
    ctx, pg, errs = fresh_page(browser)
    payload = {
        "name": "MAX4649EKA+T | IC网采集 | 3个", "model": "MAX4649EKA+T", "source": "ic",
        "qqs": ["111112222", "333334444", "555556666"],
        "inquiry": "你好，MAX4649EKA+T | ADI | 35 pcs，这个料有吗？"
    }
    try:
        # 空 QQ 列表导入应拒绝且不清空已有内容
        pg.evaluate("(p) => window.applyExternalImport(p)", payload)
        pg.wait_for_timeout(100)
        ok_false = pg.evaluate("window.applyExternalImport({name:'empty', qqs:[]})")
        assert ok_false is False and pg.evaluate("document.getElementById('bc-qq-list').value.split('\\n').length") == 3

        assert pg.input_value("#inquiry-text") == payload["inquiry"]
        pg.dblclick("#inquiry-text")
        pg.wait_for_timeout(200)
        assert pg.evaluate("navigator.clipboard.readText()") == payload["inquiry"], "询价语句双击复制剪贴板不符"

        ic_href = pg.get_attribute('#search-source-links a[data-src-link="ic"]', "href")
        assert ic_href == "https://www.ic.net.cn/search/MAX4649EKA%2BT.html", ic_href
        # 特殊字符 / # 编码
        pg.evaluate("window.applyExternalImport({name:'RM/12#P | IC网采集', model:'RM/12#P', source:'ic', qqs:['123456789'], inquiry:'x'})")
        assert pg.get_attribute('#search-source-links a[data-src-link="ic"]', "href") == "https://www.ic.net.cn/search/RM%2F12%23P.html"
        # 切回主测试型号再导入一次以该型号做快照（不同型号链接互不串）
        pg.evaluate("(p) => window.applyExternalImport(p)", payload)
        pg.evaluate("window.applyExternalImport({name:'MAX4649EKA+T | 华强网采集', model:'MAX4649EKA+T', source:'hqew', qqs:" + repr(payload["qqs"]) + ", inquiry:" + repr(payload["inquiry"]) + "})")
        assert pg.get_attribute('#search-source-links a[data-src-link="hqew"]', "href") == "https://s.hqew.com/MAX4649EKA%2BT.html"
        assert pg.locator('#search-source-links a[data-src-link="ic"]').count() == 1, "同型号 IC 与华强直达链接应并存"

        # 改乱页面与运行状态后点重置：恢复最近导入的 QQ/任务/询价语句，运行痕迹清空
        pg.evaluate(r"""() => {
            document.getElementById('bc-qq-list').value = '999999999';
            document.getElementById('inquiry-text').value = '改乱的话术';
            taskLabel = '乱改任务'; updateTaskLabelUI();
            markFailedQQ('333334444', '测试');
            document.getElementById('bc-stats').style.display = 'flex';
            document.getElementById('bc-start-btn').textContent = '✓ 全部完成';
            document.getElementById('bc-start-btn').disabled = true;
        }""")
        pg.click("#bc-reset-btn")
        pg.wait_for_timeout(100)
        assert pg.input_value("#bc-qq-list").splitlines() == payload["qqs"], "重置未恢复原 QQ 列表"
        assert pg.input_value("#inquiry-text") == payload["inquiry"], "重置未恢复原询价语句"
        assert pg.input_value("#bc-qq-list") != "999999999"
        assert pg.text_content("#task-name").startswith("MAX4649EKA+T")
        assert pg.evaluate("successQQs.length === 0 && failedQQs.length === 0")
        assert pg.text_content("#bc-start-btn") == "▶ 打开临时会话" and pg.is_enabled("#bc-start-btn")
        assert not errs, errs
    finally:
        ctx.close()

    # 手动录入无导入快照时重置保留原录入值
    ctx2, pg2, errs2 = fresh_page(browser)
    try:
        pg2.evaluate(r"""() => {
            document.getElementById('bc-qq-list').value = '666665555\n777776666';
            taskLabel = '手动任务'; updateTaskLabelUI();
            document.getElementById('inquiry-text').value = '手动询价句';
            markFailedQQ('666665555', '待核查');
        }""")
        pg2.click("#bc-reset-btn")
        pg2.wait_for_timeout(100)
        assert pg2.input_value("#bc-qq-list").replace("\r\n", "\n") == "666665555\n777776666"
        assert pg2.evaluate("taskLabel") == "手动任务"
        assert pg2.input_value("#inquiry-text") == "手动询价句"
        assert pg2.evaluate("failedQQs.length") == 0
        assert not errs2, errs2
    finally:
        ctx2.close()


# ---------------- B4: 失败列表纯复制交互（单击复制才标已复制，不开窗、无多余元素） ----------------

def case_failed_list_copy_only(browser):
    ctx, pg, errs = fresh_page(browser)
    try:
        pg.evaluate(r"""() => {
            window.currentModel = 'REG-FAIL-COPY';
            window.__opens = [];
            window.open = function (u) { window.__opens.push(u); return { closed: false, close() {} }; };
            failedQQs = ['111110001', '222220002'];
            failReasonMap['111110001'] = '未开通临时会话（需先加好友）';
            renderFailedList();
        }""")
        s1, s2 = '[data-fail-qq="111110001"]', '[data-fail-qq="222220002"]'
        assert pg.text_content(s1) == "111110001", f"失败卡初始只应含 QQ 号: {pg.text_content(s1)!r}"
        assert pg.locator(f"{s1} button, {s1} a").count() == 0, "失败卡仍残留按钮/链接"
        assert pg.locator(".fail-act-btn, .fail-act-link").count() == 0

        pg.click(s1)
        pg.wait_for_timeout(120)
        assert pg.evaluate("navigator.clipboard.readText()") == "111110001"
        assert "✔ 已复制" in pg.text_content(s1)
        assert "已复制" not in pg.text_content(s2), "未单击复制的卡被误标已复制"
        assert pg.evaluate("window.__opens.length") == 0, "单击复制打开了窗口"

        # 双击也只复制，不弹窗口，不出现「已打开」标签
        pg.dblclick(s2)
        pg.wait_for_timeout(150)
        assert pg.evaluate("window.__opens.length") == 0, "失败卡双击仍打开了窗口"
        assert "已打开" not in pg.text_content(s2)
        assert "✔ 已复制" in pg.text_content(s1)

        # 刷新后已复制保留；清除标记可清空
        pg.reload(wait_until="domcontentloaded")
        pg.evaluate("window.currentModel='REG-FAIL-COPY'; failedQQs=['111110001','333330003']; renderFailedList();")
        assert "✔ 已复制" in pg.text_content(s1), "刷新后已复制记忆丢失"
        assert "已复制" not in pg.text_content('[data-fail-qq="333330003"]')
        pg.evaluate("clearClickedMarks()")
        assert "已复制" not in pg.text_content(s1)
        assert not errs, errs
    finally:
        ctx.close()


# ---------------- B5: 预检过滤（未开通不进成功列表、不弹网页） ----------------

def case_precheck_filter(browser):
    ctx, pg, errs = fresh_page(browser)
    try:
        pg.evaluate(r"""() => {
            window.__wpaOpens = [];
            window.__protos = [];
            window.open = function (u) { window.__wpaOpens.push(u); return { closed: false, close() {} }; };
            HTMLAnchorElement.prototype.click = function () { window.__protos.push(this.href); };
            window.precheckQQsRemote = async (qqs) => {
                const m = {};
                (qqs || []).forEach(q => {
                    if (q === '3868350295') m[q] = { qq: q, ok: false, code: 459003, message: '未开通临时会话（需先加好友）' };
                    else m[q] = { qq: q, ok: true, code: 0, url: 'tencent://Message/?uin=' + q, message: '可发起会话' };
                });
                return m;
            };
            document.getElementById('bc-auto-seq-run').checked = false;
            document.getElementById('bc-auto-copy-inquiry').checked = false;
            autoCopyInquiryEnabled = false;
            document.getElementById('bc-session-mode').value = 'precheck';
            bcQueue = ['3868350295', '2885726643'];
            bcIndex = 0; bcMode = 'session'; bcBatchSize = 2; bcDelay = 50;
            taskLabel = '预检回归'; bcBatchSize = 2;
            openBatch(2);
        }""")
        pg.wait_for_function("document.getElementById('bc-start-btn').textContent === '✓ 全部完成'", timeout=8000)
        assert pg.evaluate("successQQs.slice()") == ["2885726643"], f"成功列表错误: {pg.evaluate('successQQs')}"
        assert pg.evaluate("failedQQs.slice()") == ["3868350295"], f"失败列表错误: {pg.evaluate('failedQQs')}"
        assert pg.evaluate("window.__wpaOpens.length") == 0, "预检直开模式弹出了网页窗口"
        assert pg.evaluate("window.__protos.length") == 1 and "uin=2885726643" in pg.evaluate("window.__protos[0]")

        # 已成功芯片点击打开也不重复入列
        pg.evaluate("window.precheckQQsRemote = async (qqs) => { const m={}; (qqs||[]).forEach(q => m[q]={qq:q,ok:true,url:'tencent://Message/?uin='+q}); return m; };")
        cnt_before = pg.evaluate("successQQs.length")
        pg.click('.succ-qq-chip[data-succ-qq="2885726643"]')
        pg.wait_for_timeout(200)
        assert pg.evaluate("successQQs.length") == cnt_before
        assert not errs, errs
    finally:
        ctx.close()


# ---------------- B6: 常驻「关闭所有窗口」一键关闭跟踪网页 ----------------

def case_close_all_windows(browser):
    ctx, pg, errs = fresh_page(browser)
    try:
        assert pg.locator("#bc-close-all-top-btn").is_visible()
        pg.evaluate(r"""() => {
            openedWindows = [
                { win: { closed: false, close() { this.closed = true; } }, qq: '111', status: 'opened', closeTimer: null },
                { win: { closed: false, close() { this.closed = true; } }, qq: '222', status: 'opened', closeTimer: null }
            ];
        }""")
        pg.click("#bc-close-all-top-btn")
        pg.wait_for_timeout(100)
        assert pg.evaluate("openedWindows.length") == 0
        assert "已关闭 2 个" in pg.text_content("#toast"), pg.text_content("#toast")
        pg.click("#bc-close-all-top-btn")
        pg.wait_for_timeout(100)
        assert "没有仍开着" in pg.text_content("#toast")
        assert not errs, errs
    finally:
        ctx.close()


# ---------------- B7: 自动连续执行批次、间隔记忆、手动停止 ----------------

def case_auto_seq(browser):
    ctx, pg, errs = fresh_page(browser)
    try:
        assert pg.input_value("#bc-auto-seq-interval") == "3"
        assert pg.is_checked("#bc-auto-seq-run")
        pg.evaluate(r"""() => {
            window.__launched = [];
            window.__pvCount = 0;
            HTMLAnchorElement.prototype.click = function () { window.__launched.push(this.href); };
            window.precheckQQsRemote = async (qqs) => {
                const m = {};
                (qqs || []).forEach(q => { m[q] = { qq: q, ok: true, url: 'tencent://Message/?uin=' + q }; });
                return m;
            };
            const pm = document.getElementById('preview-modal');
            new MutationObserver(() => { if (pm.classList.contains('show')) window.__pvCount++; }).observe(pm, { attributes: true, attributeFilter: ['class'] });
            document.getElementById('bc-session-mode').value = 'precheck';
            document.getElementById('bc-auto-copy-inquiry').checked = false;
            autoCopyInquiryEnabled = false;
        }""")
        pg.fill("#bc-auto-seq-interval", "1")
        pg.dispatch_event("#bc-auto-seq-interval", "change")
        pg.evaluate(r"""() => {
            document.getElementById('bc-qq-list').value = ['111111111','222222222','333333333','444444444','555555555'].join('\n');
            taskLabel = '自动批次'; updateTaskLabelUI();
        }""")
        pg.fill("#bc-batch-size", "2")
        pg.click("#bc-start-btn")
        pg.wait_for_selector("#preview-modal.show")
        pg.click("#preview-modal .btn-primary")
        pg.wait_for_selector("#bc-stop-auto-btn:visible", timeout=8000)
        pg.wait_for_function("window.__launched.length === 5 && document.getElementById('bc-start-btn').textContent === '✓ 全部完成'", timeout=15000)
        assert pg.evaluate("window.__pvCount") == 1, f"自动批次中途弹了多余确认框（次数 {pg.evaluate('window.__pvCount')}）"

        # 手动停止按钮取消倒计时
        pg.evaluate(r"""() => {
            resetToInitialState();
            window.__launched = [];
            document.getElementById('bc-qq-list').value = Array.from({length:10}, (_,i) => '50000000' + (10+i)).join('\n');
            taskLabel = '停止测试'; updateTaskLabelUI();
        }""")
        pg.fill("#bc-auto-seq-interval", "2")
        pg.dispatch_event("#bc-auto-seq-interval", "change")
        pg.fill("#bc-batch-size", "2")
        pg.evaluate("document.getElementById('bc-start-btn').disabled = false; document.getElementById('bc-start-btn').textContent = '▶ 打开临时会话';")
        pg.click("#bc-start-btn")
        pg.wait_for_selector("#preview-modal.show")
        pg.click("#preview-modal .btn-primary")
        pg.wait_for_selector("#bc-stop-auto-btn:visible", timeout=8000)
        pg.click("#bc-stop-auto-btn")
        assert pg.evaluate("window.__autoSeqTimer === null")
        pg.wait_for_timeout(2800)
        assert pg.evaluate("window.__launched.length") == 2, f"手动停止后仍自动开了批次: {pg.evaluate('window.__launched.length')}"
        assert not errs, errs
    finally:
        ctx.close()


def main():
    if not HTML_FILE.is_file():
        print(f"找不到目标文件: {HTML_FILE}")
        return 1
    t0 = time.time()
    print(f"=== UniAddQQ 历史 Bug 回归开始（{time.strftime('%Y-%m-%d %H:%M:%S')}）===", flush=True)
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True, channel="msedge")
        try:
            run_case("BUG-UQ-05/04", "JS语法/内联事件全局可达/无已删顺序按钮/左栏顺序与2:1布局/关闭按钮常驻/默认间隔3秒", lambda: case_static_and_layout(b))
            run_case("BUG-UQ-05", "窗口置顶开关切换与记忆（IIFE 函数已暴露全局）", lambda: case_topmost_toggle(b))
            run_case("BUG-UQ-03", "导入桥/询价双击复制/搜索直达链接特殊字符/重置恢复导入快照不抹空", lambda: case_import_and_reset_snapshot(b))
            run_case("BUG-UQ-01/04", "失败卡纯复制：无原因小字与按钮、单击复制才标已复制、不自动开窗口", lambda: case_failed_list_copy_only(b))
            run_case("BUG-UQ-01", "企点预检过滤：未开通 QQ 不进成功列表不弹网页，可发起用官方链接拉起", lambda: case_precheck_filter(b))
            run_case("常驻关闭", "常驻「关闭所有窗口」按钮一键关闭本页跟踪的网页跳转窗口", lambda: case_close_all_windows(b))
            run_case("BUG-UQ-06", "自动连续执行按间隔连跑不再重复弹确认框，手动停止取消倒计时", lambda: case_auto_seq(b))
        finally:
            b.close()

    ok = sum(1 for r in RESULTS if r[2])
    total = len(RESULTS)
    print(f"\n=== 回归汇总：{ok}/{total} 通过，耗时 {round(time.time() - t0, 1)}s ===", flush=True)
    for cid, title, passed, detail in RESULTS:
        if not passed:
            print(f"失败明细 [{cid}] {title}:\n{detail}", flush=True)
    return 0 if ok == total else 1


if __name__ == "__main__":
    sys.exit(main())
