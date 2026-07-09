"""
gui_context.py — 共享上下文 + 工具函数
供各 gui_tabN_xxx.py 和 gen_gui.py 使用
"""
import tkinter as tk
from tkinter import filedialog, messagebox
from tkinter import ttk
import os
import re
import datetime
import subprocess
import time as _time

# ── 工程根目录 ──
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__ or '.')))

# ── subprocess 编码修复 ──
_orig_subprocess_run = subprocess.run

def _patched_subprocess_run(*args, **kwargs):
    """默认 text=True 时强制 utf-8 + replace, 避免 GBK 解码崩溃."""
    if kwargs.get('text') or kwargs.get('universal_newlines'):
        kwargs.setdefault('encoding', 'utf-8')
        kwargs.setdefault('errors', 'replace')
    cmd = None
    if args and isinstance(args[0], (list, tuple)) and args[0]:
        cmd = str(args[0][0]).lower()
    elif kwargs.get('args') and isinstance(kwargs['args'], (list, tuple)) and kwargs['args']:
        cmd = str(kwargs['args'][0]).lower()
    retryable = cmd in {'git', 'ssh', 'gh', 'glab', 'curl'}
    if cmd in {'git', 'ssh'}:
        env = kwargs.pop('env', None)
        if env is None:
            env = os.environ.copy()
        else:
            env = {**os.environ, **env}
        env.setdefault('GIT_SSH_COMMAND',
            'ssh -o BatchMode=yes -o ConnectTimeout=10'
            ' -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=/dev/null')
        kwargs['env'] = env
    if not retryable:
        return _orig_subprocess_run(*args, **kwargs)
    last_err = None
    for attempt in range(3):
        try:
            return _orig_subprocess_run(*args, **kwargs)
        except (PermissionError, OSError) as e:
            winerr = getattr(e, 'winerror', None)
            errno = getattr(e, 'errno', None)
            is_lock_err = (winerr == 32) or (errno == 13) or (errno == 32)
            if not is_lock_err or attempt == 2:
                last_err = e
                break
            _time.sleep(0.2)
    if last_err is not None:
        raise last_err
    return _orig_subprocess_run(*args, **kwargs)

subprocess.run = _patched_subprocess_run


def _detect_reachable_url(ssh_url, https_url, timeout=10):
    """并行检测 SSH 和 HTTPS, 先通的先用."""
    import threading as _thr
    if not ssh_url and not https_url:
        return None, None
    if not ssh_url:
        return (https_url, 'https')
    if not https_url:
        return (ssh_url, 'ssh')
    result = {}

    def _git_test(url, proto):
        import time as _t2
        try:
            _t2.sleep(0 if proto == 'ssh' else 0.1)
            subprocess.run(
                ['git', 'ls-remote', '--exit-code', url, 'HEAD'],
                capture_output=True, timeout=timeout)
            result[proto] = url
        except Exception:
            pass

    t1 = _thr.Thread(target=_git_test, args=(ssh_url, 'ssh'), daemon=True)
    t2 = _thr.Thread(target=_git_test, args=(https_url, 'https'), daemon=True)
    t1.start()
    t2.start()
    t1.join(timeout)
    t2.join(timeout)
    return result.get('ssh') or result.get('https') or None, \
           ('ssh' if 'ssh' in result else 'https' if 'https' in result else None)


def _url_to_ssh_and_https(url):
    """把 git@host:repo 或 https://host/repo 转为 (ssh_url, https_url) 对."""
    if url.startswith('git@'):
        ssh = url.rstrip('.git')
        host = ssh.split('@')[1].split(':')[0]
        path = ssh.split(':')[1]
        https = f'https://{host}/{path}.git'
        return ssh, https
    if url.startswith('https://') or url.startswith('http://'):
        https = url.rstrip('/').rstrip('.git')
        host = https.split('://')[1].split('/')[0]
        path = https.split('://')[1].split('/', 1)[1]
        ssh = f'git@{host}:{path}.git'
        return ssh, f'{https}.git'
    return url, url


def _find_git_root(start):
    """向上查找 .git 目录."""
    d = os.path.abspath(start)
    while True:
        if os.path.isdir(os.path.join(d, '.git')):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return None


def _git_set_identity(user_name, user_email, scope='auto', repo=None):
    """安全写入 Git 身份."""
    scopes = []
    if scope == 'auto':
        if repo:
            scopes.append(('--local', repo))
        scopes.append(('--global', None))
    elif scope == 'local':
        if not repo:
            return False
        scopes.append(('--local', repo))
    else:
        scopes.append(('--global', None))

    def _try_include_file():
        try:
            inc = os.path.join(os.path.expanduser('~'), '.gitconfig_fpga_tool')
            with open(inc, 'w', encoding='utf-8') as f:
                f.write(f'[user]\n\tname = {user_name}\n\temail = {user_email}\n')
            r = subprocess.run(
                ['git', 'config', '--global', '--add', 'include.path', inc.replace('\\', '/')],
                capture_output=True, timeout=5)
            return r.returncode == 0
        except (PermissionError, OSError, subprocess.TimeoutExpired):
            return False

    def _try_once(flag, cwd):
        try:
            r1 = subprocess.run(['git', 'config', flag, 'user.name', user_name],
                                capture_output=True, cwd=cwd, timeout=5)
            r2 = subprocess.run(['git', 'config', flag, 'user.email', user_email],
                                capture_output=True, cwd=cwd, timeout=5)
            return r1.returncode == 0 and r2.returncode == 0
        except (PermissionError, OSError, subprocess.TimeoutExpired):
            return None

    any_ok = False
    for flag, cwd in scopes:
        result = _try_once(flag, cwd)
        if result is True:
            any_ok = True
            break
        elif result is False and '--local' not in flag:
            _time.sleep(0.2)
            result = _try_once(flag, cwd)
            if result is True:
                any_ok = True
                break

    if not any_ok:
        any_ok = _try_include_file()
    return any_ok


def _gen_tcl_wrapper(xdc_text, pins_data):
    """把 XDC 包成 Vivado Tcl 脚本."""
    header = f'''# ═══════════════════════════════════════════════════════════
# Vivado Pin Constraints (Tcl wrapper)
# Generated by FPGA Toolbox v5.0
# Date: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
# Pins: {len(pins_data)}
# ═══════════════════════════════════════════════════════════

# 用法: 在 Vivado Tcl Console 中执行
#   source <本文件>.tcl
# 或在 Vivado GUI: Tools → Run Tcl Script

'''
    tcl = [header]
    tcl.append('# 临时文件路径 (与本 tcl 同目录)')
    tcl.append('set _xdc_tmp "[file dirname [file normalize [info script]]]/_generated_pins.xdc"')
    tcl.append('')
    tcl.append('# --- 写入 XDC ---')
    tcl.append('set _fp [open $_xdc_tmp w]')
    for line in xdc_text.split('\n'):
        esc = line.replace('\\', '\\\\').replace('"', '\\"').replace('[', '\\[').replace('$', '\\$')
        tcl.append(f'puts $_fp "{esc}"')
    tcl.append('close $_fp')
    tcl.append('')
    tcl.append('# --- 读取并应用约束 ---')
    tcl.append('if {{[catch {{read_xdc $_xdc_tmp}} err]}} {{')
    tcl.append('    puts "WARNING: read_xdc failed: $err"')
    tcl.append('} else {{')
    tcl.append('    puts "✔ Loaded [llength [get_ports]] ports from $::argv0"')
    tcl.append('}}')
    tcl.append('')
    tcl.append('# --- 清理临时文件 ---')
    tcl.append('file delete -force $_xdc_tmp')
    tcl.append('puts "✔ Pin constraints applied."')
    return '\n'.join(tcl)


def _build_html_report(pins_data, xdc_text, bank_log, src_file):
    """构建完整 HTML 管脚约束报告."""
    import html as _html_mod
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    rows_html = []
    for p in pins_data:
        cells = ''.join(
            f'<td>{_html_mod.escape(str(p.get(c, "")))}</td>'
            for c in ('port', 'pin', 'dir', 'iostd', 'bank', 'voltage', 'pull', 'note')
        )
        rows_html.append(f'<tr>{cells}</tr>')
    n_total = len(pins_data)
    n_input = sum(1 for p in pins_data if p.get('dir', '').lower() == 'input')
    n_output = sum(1 for p in pins_data if p.get('dir', '').lower() == 'output')
    n_inout = sum(1 for p in pins_data if p.get('dir', '').lower() == 'inout')
    banks = sorted({p.get('bank', '') for p in pins_data if p.get('bank')})
    return f'''<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>FPGA 管脚约束报告</title>
<style>
  body {{ font-family: -apple-system, "Microsoft YaHei", sans-serif;
          margin: 0; padding: 24px; background: #f4f6f9; color: #1f2329; }}
  .container {{ max-width: 1100px; margin: 0 auto; background: #fff;
                padding: 32px; border-radius: 8px;
                box-shadow: 0 1px 3px rgba(0,0,0,0.08); }}
  h1 {{ color: #2b6cb0; margin-top: 0; }}
  h2 {{ color: #1f2329; border-bottom: 2px solid #2b6cb0;
        padding-bottom: 6px; margin-top: 32px; }}
  .meta {{ color: #6c757d; font-size: 14px; margin-bottom: 24px; }}
  .stats {{ display: grid; grid-template-columns: repeat(5, 1fr);
            gap: 12px; margin: 20px 0; }}
  .stat {{ background: #f4f6f9; padding: 16px; border-radius: 6px;
           text-align: center; }}
  .stat-num {{ font-size: 24px; font-weight: bold; color: #2b6cb0; }}
  .stat-label {{ color: #6c757d; font-size: 12px; margin-top: 4px; }}
  table {{ width: 100%; border-collapse: collapse; margin: 12px 0;
           font-size: 14px; }}
  th, td {{ padding: 8px 12px; text-align: left;
            border-bottom: 1px solid #e4e7ec; }}
  th {{ background: #f4f6f9; color: #1f2329; font-weight: bold; }}
  tr:hover {{ background: #f8f9fa; }}
  pre {{ background: #1e1e1e; color: #d4d4d4; padding: 16px;
         border-radius: 6px; overflow-x: auto; font-size: 12px;
         line-height: 1.5; }}
  .bank-log {{ background: #f4f6f9; padding: 12px; border-radius: 6px;
               white-space: pre-wrap; font-size: 13px; }}
  .footer {{ color: #6c757d; font-size: 12px; text-align: center;
             margin-top: 32px; padding-top: 16px; border-top: 1px solid #e4e7ec; }}
</style>
</head>
<body>
<div class="container">
  <h1>⚡ FPGA 管脚约束报告</h1>
  <div class="meta">
    生成时间: {now} &nbsp;|&nbsp;
    源文件: {_html_mod.escape(src_file or 'N/A')} &nbsp;|&nbsp;
    由 FPGA Toolbox v5.0 生成
  </div>
  <div class="stats">
    <div class="stat"><div class="stat-num">{n_total}</div><div class="stat-label">总引脚</div></div>
    <div class="stat"><div class="stat-num">{n_input}</div><div class="stat-label">Input</div></div>
    <div class="stat"><div class="stat-num">{n_output}</div><div class="stat-label">Output</div></div>
    <div class="stat"><div class="stat-num">{n_inout}</div><div class="stat-label">Inout</div></div>
    <div class="stat"><div class="stat-num">{len(banks)}</div><div class="stat-label">Banks</div></div>
  </div>
  <h2>📋 管脚分配</h2>
  <table>
    <thead>
      <tr>
        <th>Port</th><th>Pin</th><th>Direction</th><th>IO Std</th>
        <th>Bank</th><th>Voltage</th><th>Pull</th><th>Note</th>
      </tr>
    </thead>
    <tbody>
      {''.join(rows_html)}
    </tbody>
  </table>
  <h2>🔍 Bank 电压检查</h2>
  <div class="bank-log">{_html_mod.escape(bank_log)}</div>
  <h2>📝 XDC 约束 (源)</h2>
  <pre>{_html_mod.escape(xdc_text)}</pre>
  <div class="footer">
    FPGA Toolbox v5.0 · HDL 例化 · 工程压缩 · Git 提交流水线
  </div>
</div>
</body>
</html>
'''


def _build_md_report(pins_data, xdc_text, bank_log, src_file):
    """构建 Markdown 管脚约束报告."""
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    n_total = len(pins_data)
    n_input = sum(1 for p in pins_data if p.get('dir', '').lower() == 'input')
    n_output = sum(1 for p in pins_data if p.get('dir', '').lower() == 'output')
    n_inout = sum(1 for p in pins_data if p.get('dir', '').lower() == 'inout')
    banks = sorted({p.get('bank', '') for p in pins_data if p.get('bank')})
    lines = []
    lines.append('# ⚡ FPGA 管脚约束报告')
    lines.append('')
    lines.append(f'- **生成时间**: {now}')
    lines.append(f'- **源文件**: `{src_file or "N/A"}`')
    lines.append(f'- **工具**: FPGA Toolbox v5.0')
    lines.append('')
    lines.append('## 📊 统计')
    lines.append('')
    lines.append('| 指标 | 数量 |')
    lines.append('| --- | ---: |')
    lines.append(f'| 总引脚 | {n_total} |')
    lines.append(f'| Input | {n_input} |')
    lines.append(f'| Output | {n_output} |')
    lines.append(f'| Inout | {n_inout} |')
    lines.append(f'| Bank 数 | {len(banks)} |')
    lines.append('')
    lines.append('## 📋 管脚分配')
    lines.append('')
    lines.append('| Port | Pin | Direction | IO Std | Bank | Voltage | Pull | Note |')
    lines.append('| --- | --- | --- | --- | --- | --- | --- | --- |')
    for p in pins_data:
        cells = [p.get(c, '') for c in
                 ('port', 'pin', 'dir', 'iostd', 'bank', 'voltage', 'pull', 'note')]
        lines.append('| ' + ' | '.join(cells) + ' |')
    lines.append('')
    lines.append('## 🔍 Bank 电压检查')
    lines.append('')
    lines.append('```')
    lines.append(bank_log.rstrip())
    lines.append('```')
    lines.append('')
    lines.append('## 📝 XDC 约束')
    lines.append('')
    lines.append('```tcl')
    lines.append(xdc_text.rstrip())
    lines.append('```')
    lines.append('')
    lines.append('---')
    lines.append('*Generated by FPGA Toolbox v5.0*')
    return '\n'.join(lines)


# ─────────────────────────────────────────────
# GuiContext: 各 TAB 模块共享的运行时上下文
# ─────────────────────────────────────────────

class GuiContext:
    """存放根窗口、Notebook、字体、颜色等所有共享状态.
    在 gen_gui.py 中创建后传给各 gui_tabN_xxx.py 的 build(ctx) 函数."""

    def __init__(self):
        self.root = None          # tk.Tk / ttk.Window
        self.nb = None            # ttk.Notebook
        self.F = 'Microsoft YaHei'
        self.M = 'Cascadia Code'
        self.C = {}               # 色板 dict
        self.s = None             # ttk.Style

        # 工具函数 (由 gen_gui.py 在创建 ctx 后注入)
        self._save_text = None
        self._dcenter = None
        self._log = None
        self._log_widget = None
        self._code_panel = None
        self._highlight = None
        self._set_code = None

        # 跨 Tab 导出 (每个 tab build 后注册到这里)
        self.exports = {}
