"""
gen_gui.py — FPGA 工具箱 GUI (ttkbootstrap 现代化主题)
被 gen_inst.py 的 run_gui() 调用

路径说明:
  - _PROJECT_ROOT = gen_gui.py 所在 src/ 的上级, 即工程根目录
  - 所有对 ip_docs/ _pyserial_lib/ runtime/ assets/ 等的引用都基于此
"""
import tkinter as tk
import os
import re
import csv
import threading
import datetime
import time
import subprocess
import json
import shutil
import sys as _sys
import io as _io

# ── 从 gen_inst 导入 ctx 需要的工具函数 ──
from gen_inst import (_generate_fpga_gitignore, _load_config, _save_config, _fmt_size)

# 工程根目录 (gen_gui.py 在 src/ 子目录, 根目录是它的上级)
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__ or '.')))
from tkinter import filedialog, messagebox

# ── subprocess 编码修复 ──
# Windows 中文系统默认 GBK, gh/git/curl 等输出含 UTF-8 时会触发
# UnicodeDecodeError, 把 subprocess.run 默认编码改为 utf-8 + errors='replace'
# 此外, 对已知会读用户配置/SSH known_hosts 的命令 (git / ssh / gh / glab)
# 自动重试 3 次, 间隔 200ms, 解决内网环境下 WinError 32
# ("另一个程序正在使用此文件") 导致的偶发失败.
_orig_subprocess_run = subprocess.run


def _patched_subprocess_run(*args, **kwargs):
    """默认 text=True 时强制 utf-8 + replace, 避免 GBK 解码崩溃.
    对 git 命令自动注入 GIT_SSH_COMMAND 跳过 host key 验证."""
    if kwargs.get('text') or kwargs.get('universal_newlines'):
        kwargs.setdefault('encoding', 'utf-8')
        kwargs.setdefault('errors', 'replace')

    # 决定是否启用 WinError 32 重试
    cmd = None
    if args and isinstance(args[0], (list, tuple)) and args[0]:
        cmd = str(args[0][0]).lower()
    elif kwargs.get('args') and isinstance(kwargs['args'], (list, tuple)) and kwargs['args']:
        cmd = str(kwargs['args'][0]).lower()
    retryable = cmd in {'git', 'ssh', 'gh', 'glab', 'curl'}

    # ── git/ssh 命令自动跳过 host key 验证(内网 IP/GitLab 常见问题) ──
    # BatchMode=yes 禁止交互输入(避免卡在 passphrase 提示), ConnectTimeout 快速失败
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

    import time as _time
    last_err = None
    for attempt in range(3):
        try:
            return _orig_subprocess_run(*args, **kwargs)
        except (PermissionError, OSError) as e:
            # 只对 WinError 32 (errno 13, "另一个程序正在使用此文件") 重试
            winerr = getattr(e, 'winerror', None)
            errno = getattr(e, 'errno', None)
            is_lock_err = (winerr == 32) or (errno == 13) or (errno == 32)
            if not is_lock_err or attempt == 2:
                last_err = e
                break
            _time.sleep(0.2)
    # 3 次都失败, 抛出原始异常, 让调用方的 except 接住
    if last_err is not None:
        raise last_err
    return _orig_subprocess_run(*args, **kwargs)


subprocess.run = _patched_subprocess_run


def _detect_reachable_url(ssh_url, https_url, timeout=10):
    """并行检测 SSH 和 HTTPS, 先通的先用, 两条路都保留.
    返回: (url, protocol) 或 (None, None)"""
    if not ssh_url and not https_url:
        return None, None
    if not ssh_url:
        return (https_url, 'https')  # 只有一条路就直接走
    if not https_url:
        return (ssh_url, 'ssh')

    result = {}

    def _git_test(url, proto):
        env = {**os.environ, 'GIT_TERMINAL_PROMPT': '0', 'GCM_INTERACTIVE': 'Never'}
        if proto == 'ssh':
            env['GIT_SSH_COMMAND'] = 'ssh -o BatchMode=yes -o ConnectTimeout=8 -o StrictHostKeyChecking=accept-new'
        try:
            r = subprocess.run(
                ['git', 'ls-remote', '--heads', url],
                capture_output=True, text=True, timeout=timeout, env=env)
            if r.returncode == 0:
                result[proto] = url
        except (subprocess.TimeoutExpired, Exception):
            pass

    t1 = threading.Thread(target=_git_test, args=(ssh_url, 'ssh'))
    t2 = threading.Thread(target=_git_test, args=(https_url, 'https'))
    t1.daemon = t2.daemon = True
    t1.start(); t2.start()

    deadline = time.time() + timeout + 3
    while time.time() < deadline:
        # 谁先通用谁, SSH 和 HTTPS 平等
        for proto in ('ssh', 'https'):
            if proto in result:
                return result[proto], proto
        time.sleep(0.1)
    return None, None


def _url_to_ssh_and_https(url):
    """从 git URL 推导出对应的 SSH 和 HTTPS 地址."""
    url = url.strip()
    ssh = https = None
    if url.startswith('git@'):
        # SSH → 推导 HTTPS
        ssh = url
        parts = url.replace('git@', '').replace(':', '/', 1).replace('.git', '')
        https = f'https://{parts}.git'
    elif url.startswith('https://') or url.startswith('http://'):
        https = url
        # HTTPS → 推导 SSH
        parts = url.replace('https://', '').replace('http://', '').replace('.git', '')
        host, _, path = parts.partition('/')
        ssh = f'git@{host}:{path}.git'
    return ssh, https

# ── 向上查找 .git 目录, 返回仓库根路径; 找不到返回 None ──
def _find_git_root(start):
    d = os.path.abspath(start)
    for _ in range(10):
        if os.path.isdir(os.path.join(d, '.git')):
            return d
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    return None

# ── git config 安全写入: 解决内网环境下 ~/.gitconfig 被其它工具占用 (WinError 32) ──
def _git_set_identity(user_name, user_email, scope='auto', repo=None):
    """
    安全地写入 Git 身份 (user.name / user.email).
    策略:
      1) scope='auto' 时, 优先写到 repo/.git/config (--local),
         避免抢占 C:\\Users\\<user>\\.gitconfig 文件锁;
      2) repo 为 None 时回退到 --global;
      3) 任何 PermissionError (WinError 32) / OSError / 超时一律吞掉,
         并对 --global 冷却重试 1 次 (其它进程刚好释放锁的情况);
      4) 全失败返回 False, 让上层弹友好提示, 不再裸 traceback.
    返回: True=成功写入至少一处, False=完全失败.
    """
    import time as _time

    scopes = []
    if scope == 'auto':
        if repo:
            scopes.append(('--local', repo))
        scopes.append(('--global', None))
    elif scope == 'local':
        if not repo:
            return False
        scopes.append(('--local', repo))
    else:  # global
        scopes.append(('--global', None))

    # ── 内网环境下 C:\Users\<user>\.gitconfig 经常被 IDE 插件 / 杀软长时间占用,
    #     任何 --global 操作都会撞 WinError 32.  兜底策略: 把 user.name/email
    #     写入一份独立的 include 文件 ~/.gitconfig_fpga_tool, 然后在主
    #     .gitconfig 里加一行 [include] path = "..." 指向它.  写入 include
    #     文件本身不会触发主 .gitconfig 的文件锁 (因为它就是普通文本). ──
    def _try_include_file():
        try:
            inc = os.path.join(os.path.expanduser('~'), '.gitconfig_fpga_tool')
            with open(inc, 'w', encoding='utf-8') as f:
                f.write(f'[user]\n\tname = {user_name}\n\temail = {user_email}\n')
            # 用 git config --global include.path ... 把它注册进去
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
            return None  # None 表示被锁, 与"returncode != 0"区别开

    any_ok = False
    for flag, cwd in scopes:
        result = _try_once(flag, cwd)
        if result is True:
            any_ok = True
            # ── 关键: --local 已经写成功, 就不要再动 --global ──
            # 否则会覆盖用户在主目录 .gitconfig 中已设置的其它身份
            if flag == '--local':
                return True
            continue
        if result is None and flag == '--global':
            # ── 冷却重试: 其它进程 (VSCode 等) 偶尔短暂锁住, 200ms 后通常释放 ──
            _time.sleep(0.2)
            result = _try_once(flag, cwd)
            if result is True:
                any_ok = True
                continue
        # result 是 False/None → 此 scope 失败, 继续下一个 scope (--local 兜底)

    # ── 终极兜底: 上面全部失败, 说明 ~/.gitconfig 被强占, 改写独立 include 文件.
    #     这种方式下 user.name/email 仍然对 git 全局生效, 但不再触碰主 .gitconfig. ──
    if not any_ok:
        if _try_include_file():
            any_ok = True
    return any_ok


def _get_t3_repo_path():
    """
    获取当前 GUI 上下文的"主仓库"路径, 用于 git config --local.
    优先: GUI 上"项目目录"输入框 > 脚本所在目录的上一级 (项目根).
    找不到 .git 时返回 None (调用方应回退到 --global).
    """
    # 1) GUI 上的 t3_dir_var 输入框 (顶栏"项目目录")
    try:
        v = t3_dir_var.get().strip()  # noqa: F821 — 此函数定义在 t3 之前,
                                       # 但 _git_set_identity 调用点都在
                                       # t3_do_login / t3_do_logout 里,
                                       # 那时候 t3_dir_var 一定已存在.
        if v and os.path.isdir(v) and os.path.isdir(os.path.join(v, '.git')):
            return v
    except (NameError, AttributeError):
        pass
    # 2) 脚本所在目录的上一级 (FPGA Toolbox 项目根)
    try:
        proj_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if os.path.isdir(os.path.join(proj_root, '.git')):
            return proj_root
    except Exception:
        pass
    return None


# ── 永远不尝试 pip install, 直接用标准 ttk ──
_HAS_BOOTSTRAP = False
from tkinter import ttk


def _gen_tcl_wrapper(xdc_text, pins_data):
    """把 XDC 包成 Vivado Tcl 脚本 (source <file>.tcl 直接加载)"""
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
    # 把 XDC 嵌进 readback-writefile 流程
    tcl = []
    tcl.append(header)
    tcl.append('# 临时文件路径 (与本 tcl 同目录)')
    tcl.append('set _xdc_tmp "[file dirname [file normalize [info script]]]/_generated_pins.xdc"')
    tcl.append('')
    tcl.append('# --- 写入 XDC ---')
    # 把 xdc_text 逐行 quote
    tcl.append('set _fp [open $_xdc_tmp w]')
    for line in xdc_text.split('\n'):
        # 转义: \ → \\, " → \", [ → \[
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
    """构建完整 HTML 报告 (管脚表 + Bank 检查 + XDC)"""
    now = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    rows_html = []
    for p in pins_data:
        cells = ''.join(
            f'<td>{html_mod.escape(str(p.get(c, "")))}</td>'
            for c in ('port', 'pin', 'dir', 'iostd', 'bank', 'voltage', 'pull', 'note')
        )
        rows_html.append(f'<tr>{cells}</tr>')

    # 统计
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
    源文件: {html_mod.escape(src_file or 'N/A')} &nbsp;|&nbsp;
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
  <div class="bank-log">{html_mod.escape(bank_log)}</div>

  <h2>📝 XDC 约束 (源)</h2>
  <pre>{html_mod.escape(xdc_text)}</pre>

  <div class="footer">
    FPGA Toolbox v5.0 · HDL 例化 · 工程压缩 · Git 提交流水线
  </div>
</div>
</body>
</html>
'''


def _build_md_report(pins_data, xdc_text, bank_log, src_file):
    """构建完整 Markdown 报告 (适合 GitLab / 文档)"""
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


# import html 模块 (供 _build_html_report 用)
import html as html_mod


def run_gui():
    import sys as _sys
    print(f'[FPGA Toolbox] gen_gui loaded from: {__file__}', file=_sys.stderr, flush=True)

    # ── Windows: 自动提权 (网络助手 raw 发送需要管理员) ──
    # 设计原则: 缺管理员时**不退出 GUI**, 继续跑. 真正需要管理员的
    # 子功能 (网络助手 raw 模式) 在调用时自己再检测并提示.
    # 用户也可以用环境变量 FPGA_TOOLBOX_NO_ELEVATE=1 完全跳过此检测.
    if _sys.platform == 'win32' and not os.environ.get('FPGA_TOOLBOX_NO_ELEVATE'):
        try:
            import ctypes as _ct
            if not _ct.windll.shell32.IsUserAnAdmin():
                # 尝试提权 (弹 UAC)
                print('[FPGA Toolbox] 当前非管理员, 尝试提权 (网络助手 raw 模式需要)...',
                      file=_sys.stderr, flush=True)
                try:
                    _rc = _ct.windll.shell32.ShellExecuteW(
                        None, 'runas', _sys.executable,
                        ' '.join(f'"{a}"' if ' ' in a else a for a in _sys.argv),
                        None, 1)
                    # ShellExecuteW 返回 >32 表示成功 (启动了新进程)
                    # 失败 (用户点否 / UAC 禁用) 也**不退出**, 让用户能用普通权限
                    # 跑其他 Tab, 只是网络助手 raw 模式会回退到 UDP
                    if _rc > 32:
                        # 提权成功, 新进程会接管, 当前进程退出
                        _sys.exit(0)
                    else:
                        print(f'[FPGA Toolbox] 提权被拒 (ShellExecuteW rc={_rc}), '
                              f'以普通权限继续运行', file=_sys.stderr, flush=True)
                except Exception as _exc:
                    print(f'[FPGA Toolbox] 提权失败: {_exc}, 以普通权限继续运行',
                          file=_sys.stderr, flush=True)
        except Exception:
            pass  # 提权失败就继续跑, raw 发送时会自动回退 UDP

    # ═══ 现代化主题 (ttkbootstrap — flatly: 干净扁平的浅色风) ═══
    if _HAS_BOOTSTRAP:
        import datetime as _dt
        _build_tag = ' [build ' + _dt.datetime.now().strftime('%H:%M:%S') + ']'
        root = ttk.Window(themename='flatly', title='FPGA 工具箱' + _build_tag)
        root.geometry('1280x1280')
        root.minsize(1080, 720)
        s = root.style
    else:
        root = tk.Tk()
        import datetime as _dt
        _build_tag = ' [build ' + _dt.datetime.now().strftime('%H:%M:%S') + ']'
        root.title('FPGA 工具箱' + _build_tag)
        root.geometry('1280x1280')
        root.minsize(1080, 720)
        s = ttk.Style()
        s.theme_use('clam')

    # ═══ 精致浅色配色 (用于 tk.Text / tk.Label / tk.Listbox 等非 ttk 控件) ═══
    # 高级灰阶 + 沉稳强调色, 替代原来过饱和的 Bootstrap 默认色
    C = {
        'bg':   '#f4f6f9', 'card': '#ffffff', 'bd': '#e4e7ec',
        'fg':   '#1f2329', 'sub':  '#8a929e',
        'blue': '#2b6cb0', 'green':'#2f855a', 'red':  '#c53030',
        'yellow':'#b7791f','purple':'#6b46c1',
        'btn':  '#eef1f5', 'btn_h':'#e0e4ea', 'ebg': '#fcfcfd',
    }
    F = 'Microsoft YaHei'
    M = 'Cascadia Code'

    # ═══ 样式精修 (ttkbootstrap) ═══
    if _HAS_BOOTSTRAP:
        # 按钮统一圆角 padding, 更舒展精致
        s.configure('TButton', padding=(14, 7), font=(F, 10))
        s.configure('Accent.TButton', font=(F, 10, 'bold'), padding=(16, 8))
        s.configure('Success.TButton', font=(F, 10, 'bold'), padding=(16, 8))
        s.configure('Info.TButton', font=(F, 10), padding=(14, 7))
        s.configure('Danger.TButton', font=(F, 10, 'bold'), padding=(14, 7))
        s.configure('Warning.TButton', font=(F, 10), padding=(14, 7))
        s.configure('Normal.TButton', font=(F, 10), padding=(14, 7))
        s.configure('Small.TButton', font=(F, 11, 'bold'), padding=(8, 2))

        # 卡片式 LabelFrame: 蓝色加粗标题, 提升信息层次
        s.configure('TLabelframe.Label', font=(F, 10, 'bold'),
                    foreground=C['blue'])

        # Notebook Tab: 精修 — padding + 选中态蓝色下划线感
        # (ttkbootstrap flatly 主题已较精致, 此处微调)
        # 缩小 padding/font 确保 11 个 Tab 在最小窗口(880px)内不截断
        s.configure('TNotebook.Tab', padding=(10, 6), font=(F, 9))
        s.configure('TNotebook', tabmargins=(3, 2, 0, 0))

        # Treeview: 行高 + 表头加粗
        s.configure('Treeview', rowheight=28, font=(F, 9))
        s.configure('Treeview.Heading', font=(F, 9, 'bold'),
                    padding=(6, 5))

        # Entry / Combobox 内边距, 输入区更通透
        s.configure('TEntry', padding=(7, 5))
        s.configure('Big.TEntry', padding=(8, 7), font=(F, 12, 'bold'))
        s.configure('TCombobox', padding=(7, 5))
        s.configure('TCheckbutton', font=(F, 10))

        # 滚动条更纤细 (ttkbootstrap 部分主题不允许, 用 try 保护)
        try:
            s.configure('Vertical.TScrollbar', arrowsize=14)
            s.configure('Horizontal.TScrollbar', arrowsize=14)
        except tk.TclError:
            pass
    else:
        # 标准 ttk (clam) 回退 — 手工着色让无 ttkbootstrap 时也精致
        s.configure('TFrame', background=C['bg'])
        s.configure('TLabel', background=C['bg'], font=(F, 10))
        s.configure('TButton', padding=(12, 6), font=(F, 10))
        s.configure('Accent.TButton', font=(F, 10, 'bold'),
                    background=C['blue'], foreground='#ffffff')
        s.map('Accent.TButton', background=[('active', '#22589c')])
        s.configure('Success.TButton', font=(F, 10, 'bold'),
                    background=C['green'], foreground='#ffffff')
        s.map('Success.TButton', background=[('active', '#276748')])
        s.configure('Normal.TButton', font=(F, 10),
                    background=C['card'], foreground=C['fg'])
        s.map('Normal.TButton', background=[('active', C['btn_h'])])
        s.configure('Small.TButton', font=(F, 11, 'bold'),
                    background=C['btn'], foreground=C['fg'])
        s.map('Small.TButton', background=[('active', C['btn_h'])])
        s.configure('TLabelframe', background=C['card'],
                    bordercolor=C['bd'], borderwidth=1, relief='solid')
        s.configure('TLabelframe.Label', background=C['card'],
                    foreground=C['blue'], font=(F, 10, 'bold'))
        s.configure('Card.TLabelframe', background=C['card'])
        s.configure('Card.TLabelframe.Label', background=C['card'],
                    foreground=C['blue'], font=(F, 10, 'bold'))
        s.configure('TNotebook', background=C['bg'], tabmargins=(3, 2, 0, 0))
        s.configure('TNotebook.Tab', padding=(8, 4), font=(F, 9),
                    background=C['btn'])
        s.map('TNotebook.Tab',
              background=[('selected', C['card'])],
              foreground=[('selected', C['blue'])])
        s.configure('Treeview', rowheight=26, font=(F, 9),
                    background=C['ebg'], fieldbackground=C['ebg'])
        s.configure('Treeview.Heading', font=(F, 9, 'bold'))
        s.configure('TEntry', padding=(6, 4))
        s.configure('Big.TEntry', padding=(8, 7), font=(F, 12, 'bold'))
        s.configure('TCombobox', padding=(6, 4))

    # ═══ 全局 Header 栏 (白卡片 + 立体感 + 状态徽章) ═══
    header_bg = tk.Frame(root, bg=C['bg'])
    header_bg.pack(side='top', fill='x', padx=14, pady=(14, 0))

    # 白色卡片 + 投影感 (用双层 Frame 模拟)
    header = tk.Frame(header_bg, bg=C['card'], bd=0)
    header.pack(side='top', fill='x')

    # 左侧: 标题区
    title_box = tk.Frame(header, bg=C['card'])
    title_box.pack(side='left', anchor='w', padx=18, pady=14)

    # Logo (皮卡丘图标)
    _logo_path = os.path.join(_PROJECT_ROOT, 'assets', 'pikachu.png')
    _logo_img_ref = [None]  # 防止被 GC
    try:
        from PIL import Image, ImageTk
        _img = Image.open(_logo_path)
        _img = _img.resize((64, 64), Image.LANCZOS)
        _logo_img_ref[0] = ImageTk.PhotoImage(_img)
        logo = tk.Label(title_box, image=_logo_img_ref[0], bg=C['card'])
        logo.pack(side='left', padx=(0, 14))
    except Exception:
        # PIL 缺失或图片读取失败时, 回退到黄色 emoji 占位
        logo = tk.Frame(title_box, bg='#f6c84a', width=64, height=64)
        logo.pack(side='left', padx=(0, 14))
        logo.pack_propagate(False)
        tk.Label(logo, text='⚡', bg='#f6c84a', fg='#ffffff',
                 font=('Segoe UI Emoji', 32, 'bold')).pack(expand=True)

    # 标题 + 副标题
    title_text = tk.Frame(title_box, bg=C['card'])
    title_text.pack(side='left')
    tk.Label(title_text, text='FPGA 工具箱', bg=C['card'],
             fg=C['fg'], font=(F, 15, 'bold')).pack(anchor='w')


    # 随机 FPGA 小 Tips (每次打开一句)
    _FPGA_TIPS = [
        "💡 先仿真再板级，先写 Testbench 再写 RTL",
        "💡 时序是物理，不是数字——读懂数据手册再画模块",
        "💡 避免隐式锁存器，else 分支和 default 永远要补全",
        "💡 跨时钟域用 FIFO 或同步器，不要打赌亚稳态不会发生",
        "💡 一个 always 块只干一件事，不要混着写",
        "💡 异步复位同步释放，避免恢复移除时间违例",
        "💡 不要把 X 当真，propagate 到最后只会坑自己",
        "💡 约束文件不是摆设，不加 XDC 综合工具就是瞎子",
        "💡 管脚锁定前先检查 bank 电压，7 系和 Ultra 系别混用",
        "💡 状态机用独热码还是二进制？看资源还是看速度，选准再写",
        "💡 不要用除法器，除非你知道综合工具能把它变成什么",
        "💡 时钟域画边界，CDC 路径越清晰，后期调试越轻松",
        "💡 资源报告是冰山一角，看看 Slice LUT 里有多少用的是 MUX",
        "💡 综合警告不能无视，一个逻辑锥被优化掉，可能就是 bug",
        "💡 同一个模块在 UG 和 DS 里参数不一致，以 DS 为准",
        "💡 每个 bit 文件必须知道对应哪个 git hash——养成版本管理习惯",
        "💡 芯片价格比 debug 时间便宜，先上 ILA 再猜",
        "💡 先做好 Floorplan，再怪 Placement 不好看",
        "💡 generate 里别写组合逻辑，出来的是层次地狱",
        "💡 设计复杂度 = 状态机数量 + 跨时钟域数量 + 你以为是 0 的输入",
    ]
    import random
    _tip_text = random.choice(_FPGA_TIPS)

    # 右侧: 小 Tips 区域
    right_box = tk.Frame(header, bg=C['card'])
    right_box.pack(side='right', anchor='e', padx=18, pady=14)

    tip_label = tk.Label(right_box, text=_tip_text, bg=C['card'],
                         fg=C['sub'], font=(F, 9))
    tip_label.pack(side='right')


    # ═══ Notebook 容器 (单独白卡片包裹, 让 Tab 与内容成为一体) ═══
    body_bg = tk.Frame(root, bg=C['bg'])
    body_bg.pack(side='top', fill='both', expand=True, padx=14, pady=10)
    body_bg.pack_propagate(False)  # 锁定, 只跟随 root 缩放

    # 白色卡片包裹
    body_card = tk.Frame(body_bg, bg=C['card'],
                         highlightbackground=C['bd'],
                         highlightthickness=1, bd=0)
    body_card.pack(fill='both', expand=True)
    body_card.pack_propagate(False)  # 锁定, 只跟随 body_bg 缩放

    nb = ttk.Notebook(body_card)
    nb.pack(fill='both', expand=True, padx=0, pady=0)

    # ── 自适应: 所有 Tab Frame 禁止子控件撑大父级, 让内容跟随窗口缩放 ──
    # 类级别 monkey-patch, 覆盖主 Notebook 及所有子 Notebook (t1_nb / calc_nb / aux_nb / a1_nb 等)
    _orig_cls_add = ttk.Notebook.add
    def _cls_add_with_resize(self, child, **kw):
        child.grid_propagate(False)
        child.pack_propagate(False)
        return _orig_cls_add(self, child, **kw)
    ttk.Notebook.add = _cls_add_with_resize

    # ═══ 工具函数 ═══
    def _dcenter(dlg):
        """把 Toplevel 居中到 root 窗口中央 (只设位置, 尺寸由 pack 决定)"""
        try:
            dlg.update_idletasks()
            root.update_idletasks()
            root.update()
            x = root.winfo_rootx() + max(0, (root.winfo_width()  - dlg.winfo_reqwidth())  // 2)
            y = root.winfo_rooty() + max(0, (root.winfo_height() - dlg.winfo_reqheight()) // 2)
            dlg.geometry(f'+{x}+{y}')
        except Exception:
            pass

    def _log_widget(parent, h=8):
        # 容器: 浅色边框 + 圆角感
        f = tk.Frame(parent, bg=C['card'],
                     highlightbackground=C['bd'],
                     highlightthickness=1, bd=0)
        f.pack_propagate(False)  # 禁止子控件撑大, 跟随父级缩放
        inner = ttk.Frame(f, style='TFrame')
        inner.pack(fill='both', expand=True, padx=1, pady=1)

        t = tk.Text(inner, font=(M, 9), bg=C['ebg'], fg=C['fg'],
                    insertbackground=C['fg'], relief='flat',
                    padx=12, pady=10, wrap='word', height=h,
                    selectbackground='#cfe2f3',
                    selectforeground=C['fg'])
        t.pack(fill='both', expand=True)
        # 阻止编辑但允许 Ctrl+C / Ctrl+A / 鼠标选中
        def _sel_all(e):
            t.tag_add('sel', '1.0', 'end')
            return 'break'
        def _do_copy(e):
            if not t.tag_ranges('sel'):
                t.tag_add('sel', '1.0', 'end')
            try:
                t.clipboard_clear()
                t.clipboard_append(t.get('sel.first', 'sel.last'))
            except Exception:
                pass
            return 'break'
        t.bind('<Control-a>', _sel_all)
        t.bind('<Control-c>', _do_copy)
        t.bind('<Control-C>', _do_copy)
        t.bind('<Control-Insert>', _do_copy)
        def _block_edit(e):
            if e.state & 4:
                if e.keysym in ('c','C','a','A','Insert'):
                    return None
            if e.keysym in ('Up','Down','Left','Right','Prior','Next',
                            'Home','End','Shift_L','Shift_R','Control_L',
                            'Control_R','Tab','Escape'):
                return None
            return 'break'
        t.bind('<Key>', _block_edit)
        for ev in ('<<Paste>>', '<<Cut>>', '<<Clear>>'):
            t.bind(ev, lambda e: 'break')
        sb = tk.Scrollbar(inner, orient='vertical', bg=C['card'],
                          troughcolor=C['bg'], relief='flat',
                          width=10)
        sb.pack(side='right', fill='y')
        t.config(yscrollcommand=sb.set)
        sb.config(command=t.yview)
        return f, t

    def _log(txt, msg, color=None):
        if color is None:
            color = C['fg']
        tag = 'c_' + color.lstrip('#')  # 根据颜色创建唯一tag
        if txt is None:
            # 无指定输出面板时回退到控制台
            print(msg)
            return
        txt.tag_configure(tag, foreground=color)
        txt.insert('end', msg + '\n', (tag,))
        txt.see('end')

    def _code_panel(parent):
        """代码预览面板 (Text + 滚动条 + 语法高亮, 圆角卡片感)"""
        f = tk.Frame(parent, bg=C['card'],
                     highlightbackground=C['bd'],
                     highlightthickness=1, bd=0)
        f.grid_propagate(False)  # 禁止子控件撑大, 跟随父级缩放
        f.grid_rowconfigure(0, weight=1)
        f.grid_columnconfigure(0, weight=1)
        t = tk.Text(f, font=(M, 10), bg=C['ebg'], fg=C['fg'],
                    insertbackground=C['fg'], relief='flat',
                    padx=16, pady=14, wrap='none',
                    selectbackground='#cfe2f3',
                    selectforeground=C['fg'])
        # 阻止编辑但允许 Ctrl+C / Ctrl+A / 鼠标选中
        def _sel_all(e):
            t.tag_add('sel', '1.0', 'end')
            return 'break'
        def _do_copy(e):
            if not t.tag_ranges('sel'):
                t.tag_add('sel', '1.0', 'end')
            try:
                t.clipboard_clear()
                t.clipboard_append(t.get('sel.first', 'sel.last'))
            except Exception:
                pass
            return 'break'
        t.bind('<Control-a>', _sel_all)
        t.bind('<Control-c>', _do_copy)
        t.bind('<Control-C>', _do_copy)
        t.bind('<Control-Insert>', _do_copy)
        def _block_edit(e):
            if e.state & 4 and e.keysym in ('c','C','a','A','Insert'):
                return None
            if e.keysym in ('Up','Down','Left','Right','Prior','Next',
                            'Home','End','Shift_L','Shift_R','Control_L',
                            'Control_R','Tab','Escape'):
                return None
            return 'break'
        t.bind('<Key>', _block_edit)
        for ev in ('<<Paste>>', '<<Cut>>', '<<Clear>>'):
            t.bind(ev, lambda e: 'break')
        t.grid(row=0, column=0, sticky='nsew', padx=1, pady=(1, 0))
        sy = tk.Scrollbar(f, orient='vertical', bg=C['card'],
                          troughcolor=C['bg'], relief='flat', width=10)
        sy.grid(row=0, column=1, sticky='ns', pady=(1, 0))
        t.config(yscrollcommand=sy.set)
        sy.config(command=t.yview)
        sx = tk.Scrollbar(f, orient='horizontal', bg=C['card'],
                          troughcolor=C['bg'], relief='flat', width=10)
        sx.grid(row=1, column=0, sticky='ew')
        t.config(xscrollcommand=sx.set)
        sx.config(command=t.xview)
        t.tag_configure('comment', foreground='#5a8a6a', font=(M, 10, 'italic'))
        t.tag_configure('keyword', foreground=C['blue'], font=(M, 10, 'bold'))
        t.tag_configure('string', foreground=C['purple'])
        t.tag_configure('number', foreground=C['yellow'])
        return f, t

    def _highlight(tw, code):
        for m in re.finditer(r'//.*$|--.*$', code, re.MULTILINE):
            try:
                tw.tag_add('comment',
                           f'1.0+{m.start()}c', f'1.0+{m.end()}c')
            except tk.TclError:
                pass
        for m in re.finditer(
                r'\b(module|endmodule|input|output|inout|wire|reg|'
                r'entity|end|component|port|generic|signal|begin|'
                r'architecture|std_logic|std_logic_vector|'
                r'parameter|localparam|assign|always|initial|'
                r'if|else|case|endcase|for|while|function|task)\b',
                code, re.IGNORECASE):
            try:
                tw.tag_add('keyword',
                           f'1.0+{m.start()}c', f'1.0+{m.end()}c')
            except tk.TclError:
                pass
        # 数字高亮
        for m in re.finditer(r'\b\d+\'?[bdh][a-fA-F0-9]+\b|\b\d+\b', code):
            try:
                tw.tag_add('number',
                           f'1.0+{m.start()}c', f'1.0+{m.end()}c')
            except tk.TclError:
                pass

    def _set_code(tw, code):
        tw.delete('1.0', 'end')
        tw.insert('1.0', code)
        _highlight(tw, code)

    # ══════════════════════════════════════

    # ══════════════════════════════════════
    # TAB modules — auto-generated from split
    # ══════════════════════════════════════

    # Shared context passed to each tab
    tb_root = None  # placeholder, not used by any tab
    t16 = None      # placeholder, not used by any tab
    ctx = (tb_root, nb, C, F, M, _PROJECT_ROOT, _log, _log_widget,
           _sys, _io, _generate_fpga_gitignore, _load_config, _save_config,
           _url_to_ssh_and_https, _detect_reachable_url, _get_t3_repo_path,
           _git_set_identity, _fmt_size, _dcenter,
           _code_panel, _set_code, _highlight,
           t16, root)

    import src.gui_tab1_inst
    src.gui_tab1_inst.build(ctx)

    import src.gui_tab2_compress
    src.gui_tab2_compress.build(ctx)

    import src.gui_tab3_git
    src.gui_tab3_git.build(ctx)

    import src.gui_tab4_localize
    src.gui_tab4_localize.build(ctx)

    import src.gui_tab5_lint
    src.gui_tab5_lint.build(ctx)

    import src.gui_tab6_ipdoc
    src.gui_tab6_ipdoc.build(ctx)

    import src.gui_tab7_calc
    src.gui_tab7_calc.build(ctx)

    import src.gui_tab8_constraints
    src.gui_tab8_constraints.build(ctx)

    import src.gui_tab9_analysis
    src.gui_tab9_analysis.build(ctx)

    import src.gui_tab10_serial_uart
    src.gui_tab10_serial_uart.build(ctx)

    import src.gui_tab11_network
    src.gui_tab11_network.build(ctx)

    import src.gui_tab12_qci
    src.gui_tab12_qci.build(ctx)

    import src.gui_tab13_iperf3
    src.gui_tab13_iperf3.build(ctx)

    import src.gui_tab14_ssh_sftp
    src.gui_tab14_ssh_sftp.build(ctx)

    import src.gui_tab15_modelsim
    src.gui_tab15_modelsim.build(ctx)

    import src.gui_tab16_settings
    src.gui_tab16_settings.build(ctx)

    root.mainloop()
