# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import os, re, sys as _sys, io as _io
import threading, datetime, time
import subprocess, json, shutil
import csv


def build(ctx):
    """Build the tab UI."""
    # ── Unpack shared context ──
    (tb_root, nb, C, F, M, _PROJECT_ROOT, _log, _log_widget,
     _sys, _io, _generate_fpga_gitignore, _load_config, _save_config,
     _url_to_ssh_and_https, _detect_reachable_url, _get_t3_repo_path,
     _git_set_identity, _fmt_size, _dcenter,
     _code_panel, _set_code, _highlight,
     t16, root) = ctx

    # TAB 3 — Git 提交
    # ══════════════════════════════════════
    t3 = ttk.Frame(nb, style='TFrame')
    nb.add(t3, text='🔀 Git提交')
    t3.grid_rowconfigure(5, weight=1)
    t3.grid_columnconfigure(0, weight=1)

    # 提前声明，避免闭包引用未定义变量
    t3_log = None
    t3_lf = None
    t3_log_obj = None

    # ── Git 账户状态栏 ──
    ac3 = ttk.LabelFrame(t3, text=' Git 账户 ', )
    ac3.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 2))
    ac3.grid_columnconfigure(2, weight=1)

    t3_user_var = tk.StringVar(value='检测中...')

    def t3_check_git_user():
        """读取 git 配置 (优先本地仓库, 回退全局), 更新状态显示"""
        gu = ge = ''
        # 优先读取本地仓库配置 (login 优先写入 --local)
        repo = _get_t3_repo_path()
        for scope in (['--local'], ['--global']):
            if scope == ['--local'] and repo is None:
                continue
            cwd = repo if scope == ['--local'] else None
            try:
                r = subprocess.run(['git', 'config', *scope, 'user.name'],
                                  capture_output=True, text=True, cwd=cwd)
                gu = r.stdout.strip()
            except Exception: pass
            try:
                r = subprocess.run(['git', 'config', *scope, 'user.email'],
                                  capture_output=True, text=True, cwd=cwd)
                ge = r.stdout.strip()
            except Exception: pass
            if gu:
                break
        if gu:
            t3_user_var.set(f'已登录: {gu} <{ge or "无邮箱"}>')
            t3_login_btn.configure(text='切换')
            t3_logout_btn.grid()
        else:
            t3_user_var.set('未登录 — 请先登录才能提交')
            t3_login_btn.configure(text='登录')
            t3_logout_btn.grid_remove()

    def _t3_choose_local_repo():
        """从本地已克隆的 git 仓库中选择 (备选方案)"""
        d = filedialog.askdirectory(title='选择本地已克隆的 git 仓库')
        if not d:
            return
        # 提取远程地址
        try:
            r = subprocess.run(
                ['git', '-C', d, 'remote', 'get-url', 'origin'],
                capture_output=True, text=True, timeout=5)
            if r.returncode == 0 and r.stdout.strip():
                t3_remote.set(r.stdout.strip())
                _log(t3_log, f'✔ 已选择本地仓库: {d}\n  远程: {r.stdout.strip()}',
                     C['green'])
            else:
                t3_path.set(d)
                _log(t3_log, f'✔ 本地仓库: {d} (无 origin 远程)',
                     C['yellow'])
        except Exception as e:
            _log(t3_log, f'读取远程地址失败: {e}', C['red'])

    def t3_manual_input_repo():
        """手动输入仓库地址的快捷助手"""
        dlg = tk.Toplevel(root)
        dlg.title('手动输入仓库地址')
        dlg.resizable(False, False)
        dlg.transient(root)
        dlg.grab_set()
        dlg.configure(bg=C['card'])

        # 注意: tk.Label 构造时不能用 padx/pady tuple (会触发 bad screen distance)
        # 只能用 .pack()/.grid() 的 padx/pady tuple
        tk.Label(dlg, text='仓库地址', bg=C['card'],
                 fg=C['fg'], font=(F, 10, 'bold')
                 ).pack(anchor='w', padx=20, pady=(14, 4))

        tk.Label(dlg, text='支持任意 Git 远程地址:\n'
                            '  git@github.com:owner/repo.git\n'
                            '  git@gitlab.internal:group/repo.git\n'
                            '  https://github.com/owner/repo.git\n'
                            '  http://192.168.1.100/gitlab/ns/repo.git',
                 bg=C['card'], fg=C['sub'],
                 font=(F, 9), justify='left'
                 ).pack(anchor='w', padx=20, pady=(0, 8))

        v = tk.StringVar(value=t3_remote.get() or
                         'git@github.com:')
        entry = ttk.Entry(dlg, textvariable=v, font=(F, 10), width=44)
        entry.pack(padx=20, pady=(0, 8))
        entry.focus_set()
        entry.select_range(0, 'end')

        def _ok():
            url = v.get().strip()
            if not url or '@' not in url and '://' not in url and '.git' not in url:
                messagebox.showwarning('提示', '请输入有效的 Git 仓库地址\n(SSH 或 HTTPS 格式)', parent=dlg)
                return
            t3_remote.set(url)
            dlg.destroy()
            t3_query_branches()

        bf = ttk.Frame(dlg)
        bf.pack(padx=20, pady=(4, 14))
        ttk.Button(bf, text='确定', command=_ok,
                   style='Accent.TButton').pack(side='left', padx=(0, 6))
        ttk.Button(bf, text='取消', command=dlg.destroy,
                   style='Normal.TButton').pack(side='left')

        dlg.bind('<Return>', lambda e: _ok())
        dlg.bind('<Escape>', lambda e: dlg.destroy())

        dlg.update_idletasks()
        x = root.winfo_x() + (root.winfo_width() - dlg.winfo_width()) // 2
        y = root.winfo_y() + (root.winfo_height() - dlg.winfo_height()) // 2
        dlg.geometry(f'+{x}+{y}')

    def t3_do_login():
        """弹出登录框, 录入用户名/邮箱并保存到全局 git config"""
        dlg = tk.Toplevel(root)
        dlg.title('Git 登录')
        dlg.resizable(False, False)
        dlg.transient(root)
        dlg.grab_set()
        dlg.configure(bg=C['card'])

        tk.Label(dlg, text='Git 提交身份', bg=C['card'],
                 fg=C['fg'], font=(F, 10, 'bold')).pack(padx=24, pady=(14, 8))
        tk.Label(dlg, text='用户名:', bg=C['card'], fg=C['sub'],
                 font=(F, 9)).pack(padx=24, anchor='w')
        vu = tk.StringVar()
        vu_entry = ttk.Entry(dlg, textvariable=vu, font=(F, 11), width=32)
        vu_entry.pack(padx=24, pady=(0, 8))
        tk.Label(dlg, text='邮箱:', bg=C['card'], fg=C['sub'],
                 font=(F, 9)).pack(padx=24, anchor='w')
        ve = tk.StringVar()
        ve_entry = ttk.Entry(dlg, textvariable=ve, font=(F, 11), width=32)
        ve_entry.pack(padx=24, pady=(0, 10))

        def _do_save():
            u = vu.get().strip()
            e = ve.get().strip()
            if not u:
                messagebox.showwarning('提示', '用户名不能为空', parent=dlg)
                return
            if not e:
                e = u + '@users.noreply.github.com'
            # ── 改用 _git_set_identity: 优先写到当前仓库的 .git/config (--local),
            #  避免与其它工具 (VSCode / SourceTree / IDE 插件) 抢占
            #  C:\Users\<user>\.gitconfig 文件锁 (WinError 32).
            #  当前仓库为 None 时 (无 repo 上下文) 才回退到 --global. ──
            repo = _get_t3_repo_path()  # 可能为 None
            try:
                ok_global = _git_set_identity(u, e, scope='auto', repo=repo)
            except PermissionError as ex:
                # ── 兜底: 极端情况下 _patched_subprocess_run 重试 3 次仍失败
                #  (比如杀软正在扫描 git.exe 本身), 把 PermissionError 转成
                #  友好提示, 不再让 traceback 弹到 cmd 黑色窗口. ──
                if getattr(ex, 'winerror', None) == 32 or 'WinError 32' in str(ex):
                    messagebox.showwarning(
                        'Git 登录',
                        'git.exe 正在被其它程序占用 (常见原因:\n'
                        '  • 杀软 (Windows Defender / 360 / 火绒) 正在扫描 git.exe\n'
                        '  • 另一个 git 进程正在运行\n'
                        '  • 资源管理器正在预览 .git 目录\n\n'
                        '请等待 5-10 秒后重试, 或临时关闭杀软实时监控后重试。',
                        parent=dlg)
                else:
                    messagebox.showerror('Git 登录', f'保存失败: {ex}', parent=dlg)
                return
            except Exception as ex:
                messagebox.showerror('Git 登录', f'保存失败: {ex}', parent=dlg)
                return
            if not ok_global:
                # 实在写不进 (文件被强占) — 弹出友好提示, 不再裸 traceback
                messagebox.showwarning(
                    'Git 登录',
                    '无法保存 Git 身份 — 配置文件正被其它程序占用。\n\n'
                    '请关闭 VSCode / SourceTree / GitHub Desktop 等正在使用\n'
                    'git 的工具, 然后重试。\n\n'
                    '(本工具下次启动会再次尝试。)',
                    parent=dlg)
            dlg.destroy()
            t3_check_git_user()

        bf = ttk.Frame(dlg)
        bf.pack(padx=24, pady=(4, 14))
        ttk.Button(bf, text='保存并登录', command=_do_save,
                   style='Accent.TButton').pack(side='left', padx=(0, 6))
        ttk.Button(bf, text='取消', command=dlg.destroy,
                   style='Normal.TButton').pack(side='left')

        dlg.update_idletasks()
        x = root.winfo_x() + (root.winfo_width()-dlg.winfo_width())//2
        y = root.winfo_y() + (root.winfo_height()-dlg.winfo_height())//2
        dlg.geometry(f'+{x}+{y}')
        vu_entry.focus_set()
        dlg.bind('<Return>', lambda e: _do_save())
        dlg.bind('<Escape>', lambda e: dlg.destroy())

    def t3_do_logout():
        if messagebox.askyesno('确认注销', '将清除全局 Git 用户名和邮箱, 确认?'):
            # ── 注销时同时尝试 --local + --global, 谁存在就清谁 ──
            # ── 同时吞掉 WinError 32 (文件被占), 不让用户看到 traceback ──
            repo = _get_t3_repo_path()
            for scope_args in (['--local'], ['--global']):
                if repo is None and scope_args == ['--local']:
                    continue
                cwd = repo if scope_args == ['--local'] else None
                try:
                    subprocess.run(['git', 'config', *scope_args, '--unset', 'user.name'],
                                   capture_output=True, cwd=cwd, timeout=5)
                    subprocess.run(['git', 'config', *scope_args, '--unset', 'user.email'],
                                   capture_output=True, cwd=cwd, timeout=5)
                except (PermissionError, OSError, subprocess.TimeoutExpired):
                    continue
            t3_check_git_user()

    ttk.Label(ac3, textvariable=t3_user_var, font=(F, 10),
              foreground=C['green']).grid(row=0, column=0, sticky='w',
              padx=14, pady=(6, 6))
    ttk.Label(ac3, text='', font=(F, 10)).grid(row=0, column=1)  # spacer
    t3_login_btn = ttk.Button(ac3, text='登录', command=t3_do_login,
                               style='Normal.TButton')
    t3_login_btn.grid(row=0, column=2, sticky='e', padx=(4, 2), pady=(6, 6))
    t3_logout_btn = ttk.Button(ac3, text='注销', command=t3_do_logout,
                                style='Normal.TButton')
    t3_logout_btn.grid(row=0, column=3, sticky='e', padx=(0, 14), pady=(6, 6))

    t3_check_git_user()

    fc3 = ttk.LabelFrame(t3, text=' 提交设置 ', )
    fc3.grid(row=1, column=0, sticky='ew', padx=12, pady=(4, 4))
    fc3.grid_columnconfigure(1, weight=1)  # Entry 区域
    # 按钮列 (2/3/4) 宽度固定, 最后一列右贴边

    # 本地路径
    ttk.Label(fc3, text='本地工程:', font=(F, 10)).grid(
        row=0, column=0, sticky='w', padx=14, pady=(8, 2))
    t3_path = tk.StringVar()
    ttk.Entry(fc3, textvariable=t3_path, font=(F, 10)).grid(
        row=0, column=1, sticky='ew', padx=(4, 4), pady=(8, 2))

    def t3_br():
        d = filedialog.askdirectory(title='选择本地工程目录')
        if d:
            t3_path.set(d)
            # 自动读取该工程的远程地址
            try:
                r = subprocess.run(
                    ['git', '-C', d, 'remote', 'get-url', 'origin'],
                    capture_output=True, text=True, timeout=5)
                if r.returncode == 0 and r.stdout.strip():
                    t3_remote.set(r.stdout.strip())
            except Exception:
                pass

    ttk.Button(fc3, text='浏览', command=t3_br,
               style='Normal.TButton').grid(
        row=0, column=2, padx=(0, 4), pady=(8, 2), sticky='e')

    # 远程仓库
    ttk.Label(fc3, text='远程仓库:', font=(F, 10)).grid(
        row=1, column=0, sticky='w', padx=14, pady=2)
    t3_remote = tk.StringVar()
    ttk.Entry(fc3, textvariable=t3_remote, font=(F, 10)).grid(
        row=1, column=1, sticky='ew', padx=(4, 4), pady=2)
    ttk.Button(fc3, text='\U0001f50d 查询分支', command=None,  # 函数稍后赋值
               style='Normal.TButton').grid(
        row=1, column=2, padx=(0, 4), pady=2, sticky='e')
    ttk.Button(fc3, text='\U0001f310 获取仓库',
               command=lambda: t3_fetch_my_repos(),
               style='Normal.TButton').grid(
        row=1, column=3, padx=(0, 4), pady=2, sticky='e')
    ttk.Button(fc3, text='✏ 手动输入',
               command=t3_manual_input_repo,
               style='Normal.TButton').grid(
        row=1, column=4, padx=(0, 4), pady=2, sticky='e')

    # "获取仓库" 函数 (需在按钮引用前定义)
    # ── 通用 CLI 检测 ──
    def _check_cli(cmd):
        """检查 cmd 是否可执行, 返回 (bool, version_string)"""
        try:
            r = subprocess.run([cmd, '--version'],
                               capture_output=True, text=True, timeout=5)
            if r.returncode == 0:
                return True, r.stdout.strip().split('\n')[0]
        except (FileNotFoundError, Exception):
            pass
        return False, ''

    # ── 获取 GitLab 仓库 (通过 API) ──
    def _fetch_gitlab_repos(api_url, token=None):
        """通过 GitLab REST API 获取仓库列表
        返回 (repos, err_msg):
          - repos: 成功时为 list, 失败时为 []
          - err_msg: 失败时的可读错误 (空字符串=成功)
        """
        url = f'{api_url.rstrip("/")}/api/v4/projects?membership=true&per_page=50&order_by=last_activity_at'
        try:
            cmd = ['curl', '-sS', '--max-time', '15']
            if token:
                cmd += ['-H', f'PRIVATE-TOKEN: {token}']
            cmd.append(url)
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
            if r.returncode != 0:
                # curl 自身失败 (网络/DNS/SSL)
                curl_err = (r.stderr or '').strip() or f'curl 返回码 {r.returncode}'
                return [], f'curl 调用失败: {curl_err}'
            if not r.stdout.strip():
                return [], '服务器返回空内容'
            try:
                data = json.loads(r.stdout)
            except json.JSONDecodeError as e:
                return [], f'返回内容非 JSON: {e}\n前 200 字符: {r.stdout[:200]}'
            if isinstance(data, dict):
                err_msg = data.get('message') or data.get('error') or json.dumps(data, ensure_ascii=False)[:200]
                return [], f'API 错误: {err_msg}'
            if not isinstance(data, list):
                return [], f'返回类型异常: {type(data).__name__}'
            return data, ''
        except subprocess.TimeoutExpired:
            return [], '请求超时 (15 秒未响应)'
        except FileNotFoundError:
            return [], '未找到 curl, 请先安装 Git for Windows 或把 curl 加入 PATH'
        except Exception as e:
            return [], f'未知异常: {type(e).__name__}: {e}'

    def t3_fetch_my_repos():
        """通用仓库获取: 支持 GitHub (gh)/GitLab (glab/API)/手动/本地 — 不弹打扰窗"""
        # 检查可用 CLI
        gh_ok, gh_ver = _check_cli('gh')
        glab_ok, glab_ver = _check_cli('glab')

        # === 构建选择弹窗 ===
        dlg = tk.Toplevel(root)
        dlg.title('获取远程仓库')
        dlg.resizable(False, False)
        dlg.transient(root)
        dlg.configure(bg='white')
        # 关键: 先给 dlg 一个固定尺寸, 否则子控件算不出 reqsize
        dlg.geometry('560x460+200+100')

        # 用一个 Frame 占满 dlg, 强制白色背景, 防止系统主题污染
        root_frame = tk.Frame(dlg, bg='white', bd=0, highlightthickness=0)
        root_frame.pack(fill='both', expand=True)

        # 标题栏
        header = tk.Frame(root_frame, bg='#2b6cb0', height=44)
        header.pack(fill='x')
        header.pack_propagate(False)
        tk.Label(header, text='🔗  获取远程仓库', bg='#2b6cb0', fg='white',
                 font=(F, 11, 'bold'),
                 padx=20, pady=12).pack(anchor='w', side='left')

        # 主内容区
        body = tk.Frame(root_frame, bg='white')
        body.pack(fill='both', expand=True, padx=20, pady=14)

        tk.Label(body, text='选择获取方式:', bg='white', fg='#1f2329',
                 font=(F, 10, 'bold'),
                 anchor='w').grid(row=0, column=0, columnspan=2, sticky='w',
                                  pady=(0, 10))

        def _add_opt(row, text, desc, cmd, color='#1f2329'):
            b = tk.Button(body, text=text, command=cmd,
                          bg='#eef1f5', fg='#1f2329', font=(F, 9),
                          activebackground='#e0e4ea', activeforeground='#1f2329',
                          relief='flat', bd=0, padx=14, pady=6, cursor='hand2',
                          anchor='w')
            b.grid(row=row, column=0, sticky='w', pady=3, padx=(0, 10))
            tk.Label(body, text=desc, bg='white', fg=color,
                     font=(F, 9)).grid(row=row, column=1, sticky='w', pady=3)

        row = 1
        if gh_ok:
            _add_opt(row, '📦 GitHub (gh CLI)', f'已安装 · {gh_ver}',
                     lambda: (dlg.destroy(), _t3_fetch_github_repos()),
                     '#2f855a')
        else:
            _add_opt(row, '📦 GitHub (gh CLI)', '未安装 — 点击查看安装指引',
                     lambda: (dlg.destroy(), _t3_show_gh_install()))
        row += 1

        if glab_ok:
            _add_opt(row, '🦊 GitLab (glab CLI)', f'已安装 · {glab_ver}',
                     lambda: (dlg.destroy(), _t3_fetch_gitlab_repos()),
                     '#2f855a')
        else:
            _add_opt(row, '🦊 GitLab (glab CLI)', '未安装 — 点击查看安装指引',
                     lambda: (dlg.destroy(), _t3_show_glab_install()))
        row += 1

        _add_opt(row, '🌐 GitLab API 获取', '适用于内网 GitLab (需 Access Token)',
                 lambda: (dlg.destroy(), _t3_fetch_gitlab_api()))
        row += 1

        # 分组标题
        sep = tk.Label(body, text='💡  无需任何 CLI 的方式:', bg='white', fg='#8a929e',
                       font=(F, 9, 'bold'), anchor='w')
        sep.grid(row=row, column=0, columnspan=2, sticky='w', pady=(14, 6))
        row += 1

        _add_opt(row, '✏  手动输入仓库地址', '支持 SSH / HTTPS 格式',
                 lambda: (dlg.destroy(), t3_manual_input_repo()))
        row += 1
        _add_opt(row, '📂 从本地已克隆仓库选择', '自动提取 origin 远程地址',
                 lambda: (dlg.destroy(), _t3_choose_local_repo()))

        # 底部
        tk.Button(root_frame, text='关闭', command=dlg.destroy,
                  bg='#eef1f5', fg='#1f2329', font=(F, 10),
                  activebackground='#e0e4ea', activeforeground='#1f2329',
                  relief='flat', bd=0, padx=24, pady=8, cursor='hand2'
                  ).pack(side='bottom', pady=(6, 12))

        # 居中到 root
        dlg.update_idletasks()
        try:
            rx, ry = root.winfo_rootx(), root.winfo_rooty()
            rw, rh = root.winfo_width(), root.winfo_height()
            dw, dh = 560, 460
            dlg.geometry(f'+{rx + max(0, (rw - dw) // 2)}+{ry + max(0, (rh - dh) // 2)}')
        except Exception:
            pass
        dlg.update()

    def _t3_show_gh_install():
        """⚠ 精简的 gh 安装提示"""
        msg = ('未安装 gh (GitHub CLI)。\n\n'
               '安装命令:\n'
               '  winget install --id GitHub.cli\n'
               '  (或: scoop install gh)\n\n'
               '安装后需登录:\n'
               '  gh auth login\n\n'
               '💡  目前可用替代方式:\n'
               '  · 手动输入仓库地址\n'
               '  · 从本地已克隆仓库选择')
        messagebox.showinfo('gh CLI 安装指引', msg)

    def _t3_show_glab_install():
        """⚠ 精简的 glab 安装提示"""
        msg = ('未安装 glab (GitLab CLI)。\n\n'
               '安装命令:\n'
               '  winget install --id GitLab.GitLabCLI\n'
               '  (或: scoop install glab)\n\n'
               '安装后需配置:\n'
               '  glab auth login --hostname gitlab.example.com\n\n'
               '💡  目前可用替代方式:\n'
               '  · GitLab API 获取 (需 Token)\n'
               '  · 手动输入仓库地址\n'
               '  · 从本地已克隆仓库选择')
        messagebox.showinfo('glab CLI 安装指引', msg)

    def _t3_fetch_github_repos():
        """通过 gh CLI 获取 GitHub 仓库 (同时返回 SSH 和 HTTPS 地址)"""
        try:
            r = subprocess.run(
                ['gh', 'repo', 'list', '--json', 'nameWithOwner,sshUrl,url',
                 '--limit', '50', '--no-archived'],
                capture_output=True, text=True, timeout=15,
                env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'})
        except FileNotFoundError:
            messagebox.showerror('错误', '未找到 gh CLI')
            return
        except Exception as e:
            messagebox.showerror('错误', f'gh 调用失败:\n{e}')
            return
        if r.returncode != 0:
            messagebox.showerror('gh 错误', (r.stderr or r.stdout or '未知')[:300])
            return
        try:
            data = json.loads(r.stdout)
        except json.JSONDecodeError:
            messagebox.showerror('错误', 'gh 输出非 JSON 格式')
            return
        if not data:
            messagebox.showinfo('提示', '未找到 GitHub 仓库')
            return
        # 每个仓库生成两条: SSH 和 HTTPS, 用户根据网络环境选择
        repos = []
        for r in data:
            name = r.get('nameWithOwner', '')
            ssh = r.get('sshUrl', '')
            https = r.get('url', '')
            if ssh:
                repos.append({'url': ssh, 'name': f'{name}  [SSH]'})
            if https:
                repos.append({'url': https, 'name': f'{name}  [HTTPS]'})
        _show_repo_list_dlg('GitHub', repos,
                            lambda r: r['url'],
                            lambda r: r['name'])

    def _t3_fetch_gitlab_repos():
        """通过 glab CLI 获取 GitLab 仓库 (同时返回 SSH 和 HTTP 地址)"""
        try:
            r = subprocess.run(
                ['glab', 'repo', 'list', '--all', '--per-page', '50',
                 '--output', 'json'],
                capture_output=True, text=True, timeout=15,
                env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'})
        except FileNotFoundError:
            messagebox.showerror('错误', '未找到 glab CLI')
            return
        except Exception as e:
            messagebox.showerror('错误', f'glab 调用失败:\n{e}')
            return
        if r.returncode != 0:
            # 尝试备用格式 (纯文本)
            try:
                r = subprocess.run(
                    ['glab', 'repo', 'list', '--all', '--per-page', '50'],
                    capture_output=True, text=True, timeout=15,
                    env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'})
                if r.returncode != 0:
                    messagebox.showerror('glab 错误',
                                         (r.stderr or '未知错误')[:300])
                    return
                # 解析文本格式: url\tpath
                repos = []
                for line in r.stdout.strip().split('\n'):
                    parts = line.split('\t')
                    if len(parts) >= 2:
                        repos.append({'url': parts[0], 'name': parts[1]})
            except Exception as e:
                messagebox.showerror('glab 错误', str(e)[:300])
                return
        else:
            try:
                data = json.loads(r.stdout)
            except json.JSONDecodeError:
                messagebox.showerror('错误', 'glab 输出非 JSON 格式')
                return
            # 每个仓库生成两条: SSH 和 HTTP
            repos = []
            for r in data:
                name = (r.get('nameWithOwner')
                        or r.get('path_with_namespace')
                        or r.get('name', ''))
                ssh = r.get('sshUrl') or r.get('ssh_url_to_repo', '')
                http = r.get('httpUrl') or r.get('http_url_to_repo', '')
                if ssh:
                    repos.append({'url': ssh, 'name': f'{name}  [SSH]'})
                if http:
                    repos.append({'url': http, 'name': f'{name}  [HTTP]'})
        if not repos:
            messagebox.showinfo('提示', '未找到 GitLab 仓库')
            return
        _show_repo_list_dlg('GitLab', repos,
                            lambda r: r['url'],
                            lambda r: r['name'])

    def _t3_fetch_gitlab_api():
        """通过 GitLab REST API 获取仓库, 适用于内网 GitLab
        单一登录态: 1 个 token 槽位, 登录/登出按钮, 自动记忆"""
        dlg = tk.Toplevel(root)
        dlg.title('GitLab API 配置')
        dlg.resizable(False, False)
        dlg.transient(root)
        dlg.configure(bg='white')
        dlg.geometry('520x420+250+150')

        root_frame = tk.Frame(dlg, bg='white', bd=0, highlightthickness=0)
        root_frame.pack(fill='both', expand=True)
        root_frame.columnconfigure(0, weight=1)
        root_frame.columnconfigure(1, weight=1)

        # ── 标题 + 当前登录态 ──
        tk.Label(root_frame, text='🛰  GitLab API 配置', bg='white', fg='#1f2329',
                 font=(F, 11, 'bold'), anchor='w'
                 ).grid(row=0, column=0, sticky='w', padx=20, pady=(14, 4))

        # 右上角: 登录状态徽章
        gl_cfg = _load_config()
        gl_default_url = gl_cfg.get('gitlab_url') or 'https://gitlab.com'
        gl_stored_token = gl_cfg.get('gitlab_token', '')

        def _update_status():
            """根据当前状态刷新徽章颜色"""
            tok_now = token_var.get().strip() or gl_stored_token
            if tok_now:
                status_lbl.config(text='● 已登录', fg='#38a169')
            else:
                status_lbl.config(text='○ 未登录', fg='#a0aec0')

        status_lbl = tk.Label(root_frame, text='', bg='white',
                              font=(F, 9, 'bold'), anchor='e')
        status_lbl.grid(row=0, column=1, sticky='e', padx=(0, 20), pady=(14, 4))

        tip = ('输入内网 GitLab 地址 + Access Token, 点 "登录" 保存并使用。\n'
               'Token 获取: GitLab → Settings → Access Tokens\n'
               '勾选 read_api + read_repository 权限即可。')
        tk.Label(root_frame, text=tip, bg='white', fg='#8a929e',
                 font=(F, 9), justify='left', wraplength=460, anchor='w'
                 ).grid(row=1, column=0, columnspan=2, sticky='ew',
                        padx=20, pady=(0, 10))

        # ── GitLab 地址 ──
        tk.Label(root_frame, text='GitLab 地址:', bg='white', fg='#1f2329',
                 font=(F, 10), anchor='w'
                 ).grid(row=2, column=0, columnspan=2, sticky='w',
                        padx=20, pady=(4, 0))
        url_var = tk.StringVar(value=gl_default_url)
        url_entry = tk.Entry(root_frame, textvariable=url_var, font=(F, 10),
                             relief='solid', bd=1, bg='white', fg='#1f2329',
                             highlightthickness=1, highlightbackground='#cccccc',
                             highlightcolor='#2b6cb0')
        url_entry.grid(row=3, column=0, columnspan=2, sticky='ew',
                       padx=20, pady=(2, 8))

        # ── Access Token ──
        tk.Label(root_frame, text='Access Token:', bg='white', fg='#1f2329',
                 font=(F, 10), anchor='w'
                 ).grid(row=4, column=0, columnspan=2, sticky='w',
                        padx=20, pady=(4, 0))
        token_var = tk.StringVar(value=gl_stored_token)
        token_entry = tk.Entry(root_frame, textvariable=token_var, font=(F, 10),
                               show='*', relief='solid', bd=1, bg='white',
                               fg='#1f2329',
                               highlightthickness=1, highlightbackground='#cccccc',
                               highlightcolor='#2b6cb0')
        token_entry.grid(row=5, column=0, columnspan=2, sticky='ew',
                         padx=20, pady=(2, 6))
        token_var.trace_add('write', lambda *_: _update_status())
        _update_status()

        # 显示切换 checkbox
        show_var = tk.BooleanVar(value=False)
        tk.Checkbutton(root_frame, text='显示明文 Token',
                       variable=show_var, bg='white', font=(F, 9),
                       command=lambda: token_entry.config(show='' if show_var.get() else '*')
                       ).grid(row=6, column=0, columnspan=2, sticky='w',
                              padx=20, pady=(0, 4))

        # ── 登录 / 登出 按钮 ──
        login_frame = tk.Frame(root_frame, bg='white')
        login_frame.grid(row=7, column=0, columnspan=2, sticky='ew', pady=(6, 4))
        login_frame.columnconfigure(0, weight=0)
        login_frame.columnconfigure(1, weight=0)
        login_frame.columnconfigure(2, weight=1)

        def _do_login():
            """登录: 保存 token + url 到配置文件"""
            url = url_var.get().strip()
            tok = token_var.get().strip()
            if not url:
                messagebox.showwarning('提示', '请输入 GitLab 地址', parent=dlg)
                return
            if not tok:
                messagebox.showwarning('提示', '请输入 Access Token', parent=dlg)
                return
            cfg = _load_config()
            cfg['gitlab_url'] = url
            cfg['gitlab_token'] = tok
            _save_config(cfg)
            gl_stored_token = tok  # 局部缓存
            _update_status()
            messagebox.showinfo('登录成功', f'已登录 GitLab:\n{url}', parent=dlg)

        def _do_logout():
            """登出: 清空配置文件中的 token (其他人可重新登录)"""
            nonlocal gl_stored_token
            if not gl_stored_token and not token_var.get().strip():
                messagebox.showinfo('提示', '当前未登录任何 GitLab 账号', parent=dlg)
                return
            if not messagebox.askyesno('确认登出',
                                       '登出后 token 会被清除, 下次使用需重新输入。\n'
                                       '确认登出?', parent=dlg):
                return
            cfg = _load_config()
            cfg.pop('gitlab_token', None)
            _save_config(cfg)
            gl_stored_token = ''
            token_var.set('')
            _update_status()
            messagebox.showinfo('已登出', 'GitLab 账号已登出', parent=dlg)

        tk.Button(login_frame, text='🔑  登录', command=_do_login,
                  bg='#38a169', fg='white', font=(F, 10, 'bold'),
                  activebackground='#2f855a', activeforeground='white',
                  relief='flat', bd=0, padx=20, pady=6, cursor='hand2'
                  ).grid(row=0, column=0, padx=(20, 6))
        tk.Button(login_frame, text='🚪  登出', command=_do_logout,
                  bg='#ed8936', fg='white', font=(F, 10),
                  activebackground='#dd6b20', activeforeground='white',
                  relief='flat', bd=0, padx=20, pady=6, cursor='hand2'
                  ).grid(row=0, column=1, padx=6)
        tk.Label(login_frame, text='(登录后 token 自动保存, 关闭窗口不影响)',
                 bg='white', fg='#8a929e', font=(F, 8)
                 ).grid(row=0, column=2, padx=(12, 0), sticky='w')

        # ── 底部: 查询仓库 / 取消 ──
        btn_frame = tk.Frame(root_frame, bg='white')
        btn_frame.grid(row=8, column=0, columnspan=2, sticky='ew', pady=(8, 14))
        btn_frame.columnconfigure(0, weight=0)
        btn_frame.columnconfigure(1, weight=0)

        def _do_fetch():
            url = url_var.get().strip()
            # 优先用输入框临时值, 否则用存储的
            token = token_var.get().strip() or gl_stored_token
            if not url:
                messagebox.showwarning('提示', '请输入 GitLab 地址', parent=dlg)
                return
            if not token:
                if not messagebox.askyesno('无 Token',
                                           '未输入 Token, 将尝试匿名访问 (可能失败)。\n'
                                           '继续?', parent=dlg):
                    return
            dlg.destroy()
            repos, err = _fetch_gitlab_repos(url, token)
            if not repos:
                # 把具体错误原因告诉用户, 不再用空泛的"网络/curl"清单
                msg = '未能获取仓库列表。\n\n'
                if err:
                    msg += f'原因: {err}\n\n'
                msg += ('可能原因:\n'
                        '  · GitLab 地址是否正确 (含子路径如 /gitlab)\n'
                        '  · Token 是否有效 + 已勾选 read_api 权限\n'
                        '  · 网络是否可达 (能否浏览器打开此 URL)\n'
                        '  · 是否安装了 curl (Git for Windows 自带)\n'
                        '  · 内网是否需要代理 (HTTP_PROXY 环境变量)')
                messagebox.showerror('获取失败', msg)
                return
            _show_repo_list_dlg('GitLab API', repos,
                                lambda r: r.get('ssh_url_to_repo',
                                         r.get('http_url_to_repo', '')),
                                lambda r: r.get('path_with_namespace',
                                         r.get('name', '')))

        tk.Button(btn_frame, text='查询仓库', command=_do_fetch,
                  bg='#2b6cb0', fg='white', font=(F, 10, 'bold'),
                  activebackground='#1f5380', activeforeground='white',
                  relief='flat', bd=0, padx=24, pady=8, cursor='hand2'
                  ).grid(row=0, column=0, sticky='w', padx=(20, 6))
        tk.Button(btn_frame, text='取消', command=dlg.destroy,
                  bg='#eef1f5', fg='#1f2329', font=(F, 10),
                  activebackground='#e0e4ea', activeforeground='#1f2329',
                  relief='flat', bd=0, padx=24, pady=8, cursor='hand2'
                  ).grid(row=0, column=1, sticky='w', padx=(6, 0))

        url_entry.focus_set()

        # 居中到 root (固定 520x420)
        dlg.update_idletasks()
        try:
            rx, ry = root.winfo_rootx(), root.winfo_rooty()
            rw, rh = root.winfo_width(), root.winfo_height()
            dlg.geometry(f'+{rx + max(0, (rw - 520) // 2)}+{ry + max(0, (rh - 420) // 2)}')
        except Exception:
            pass
        dlg.update()

    def _show_repo_list_dlg(title_prefix, repos, url_getter, name_getter):
        """通用仓库列表选择弹窗 (grid 布局, 搜索/列表/按钮互不遮挡)"""
        dlg = tk.Toplevel(root)
        dlg.title(f'选择 {title_prefix} 仓库')
        dlg.resizable(True, True)
        dlg.transient(root)
        dlg.grab_set()
        dlg.configure(bg=C['card'])
        dlg.geometry('560x480')

        # grid 布局: row0 标题, row1 搜索, row2 列表(weight=1), row3 按钮
        dlg.columnconfigure(0, weight=1)
        dlg.rowconfigure(2, weight=1)

        # 标题
        tk.Label(dlg, text=f'{title_prefix}: 共 {len(repos)} 个仓库',
                 bg=C['card'], fg=C['fg'], font=(F, 10, 'bold')
                 ).grid(row=0, column=0, sticky='ew', padx=14, pady=(12, 4))

        # 搜索框
        sf = ttk.Frame(dlg)
        sf.grid(row=1, column=0, sticky='ew', padx=14, pady=(0, 4))
        sf.columnconfigure(0, weight=1)
        sv = tk.StringVar()
        ttk.Entry(sf, textvariable=sv, font=(F, 10)).grid(
            row=0, column=0, sticky='ew', padx=(0, 6))
        ttk.Label(sf, text='搜索过滤', foreground=C['sub'],
                  font=(F, 8)).grid(row=0, column=1)

        # 列表 (Listbox + Scrollbar)
        lf = ttk.Frame(dlg)
        lf.grid(row=2, column=0, sticky='nsew', padx=14, pady=(0, 4))
        lf.columnconfigure(0, weight=1)
        lf.rowconfigure(0, weight=1)
        lb = tk.Listbox(lf, font=(F, 10), bg=C['ebg'], fg=C['fg'],
                        relief='flat', selectbackground='#cfe2f3',
                        selectforeground=C['blue'],
                        highlightthickness=0, bd=0,
                        activestyle='dotbox')
        lb.grid(row=0, column=0, sticky='nsew')
        sb = ttk.Scrollbar(lf, orient='vertical', command=lb.yview)
        sb.grid(row=0, column=1, sticky='ns')
        lb.configure(yscrollcommand=sb.set)

        # 填充列表
        repo_urls = []
        repo_names = []
        for r in repos:
            name = name_getter(r)
            url = url_getter(r)
            repo_names.append(name)
            repo_urls.append(url)
            lb.insert('end', name if name else '(无名称)')
        print(f'[_show_repo_list_dlg] {title_prefix} 填充 {len(repo_names)} 项, '
              f'前 3 项示例: {repo_names[:3]}', file=_sys.stderr)

        # 搜索过滤
        def on_search(*_):
            q = sv.get().strip().lower()
            lb.delete(0, 'end')
            for name in repo_names:
                if q in name.lower():
                    lb.insert('end', name if name else '(无名称)')
        sv.trace_add('write', on_search)

        def on_select(e=None):
            sel = lb.curselection()
            if not sel:
                return
            idx = sel[0]
            selected_name = lb.get(idx)
            try:
                orig_idx = repo_names.index(selected_name)
            except ValueError:
                orig_idx = idx
            if orig_idx < len(repo_urls):
                t3_remote.set(repo_urls[orig_idx])
                if not t3_branch.get().strip():
                    t3_branch.set('feature/update')
            dlg.destroy()
            t3_query_branches()

        lb.bind('<Double-Button-1>', on_select)
        lb.bind('<Return>', on_select)

        # 底部按钮
        bf = ttk.Frame(dlg)
        bf.grid(row=3, column=0, sticky='ew', padx=14, pady=(4, 10))
        ttk.Button(bf, text='选择', command=on_select,
                   style='Accent.TButton').pack(side='left', padx=(0, 6))
        ttk.Button(bf, text='取消', command=dlg.destroy,
                   style='Normal.TButton').pack(side='left')

        _dcenter(dlg)

    # 分支查询结果显示
    t3_branch_info = tk.StringVar(value='输入仓库链接或点 "获取仓库" 自动填充')
    ttk.Label(fc3, textvariable=t3_branch_info, font=(F, 9),
              foreground=C['blue'], anchor='w').grid(
        row=2, column=1, columnspan=2, sticky='nsew', padx=(4, 14), pady=(0, 6))

    # 日期 + 改动
    ttk.Label(fc3, text='日期:', font=(F, 10)).grid(
        row=3, column=0, sticky='w', padx=14, pady=2)
    t3_date = tk.StringVar(value=datetime.date.today().isoformat())
    ttk.Entry(fc3, textvariable=t3_date, font=(F, 10), width=14).grid(
        row=3, column=1, sticky='w', padx=(4, 4), pady=2)

    ttk.Label(fc3, text='改动说明:', font=(F, 10)).grid(
        row=4, column=0, sticky='w', padx=14, pady=(2, 2))
    t3_msg = tk.StringVar()
    ttk.Entry(fc3, textvariable=t3_msg, font=(F, 10)).grid(
        row=4, column=1, columnspan=2, sticky='nsew',
        padx=(4, 14), pady=(2, 2))

    ttk.Label(fc3, text='分支名:', font=(F, 10)).grid(
        row=5, column=0, sticky='w', padx=14, pady=(2, 8))
    t3_branch = tk.StringVar()
    ttk.Entry(fc3, textvariable=t3_branch, font=(F, 10), width=16).grid(
        row=5, column=1, sticky='w', padx=(4, 4), pady=(2, 8))
    ttk.Label(fc3, text='留空=当前分支; 填名称=新建/切换到该分支',
              foreground=C['sub'], font=(F, 8)).grid(
        row=5, column=2, sticky='w', padx=(0, 14), pady=(2, 8))

    t3_gen_gi = tk.BooleanVar(value=False)
    ttk.Checkbutton(fc3, text='按照FPGA规则过滤 (勾选=过滤中间文件 / 不勾=上传全部)',
                    variable=t3_gen_gi).grid(
        row=6, column=0, columnspan=3, sticky='w', padx=14, pady=(2, 8))

    # 按钮
    b3 = ttk.Frame(t3, style='TFrame')
    b3.grid(row=2, column=0, sticky='nsew', padx=12, pady=(2, 4))

    t3_submit_btn = ttk.Button(b3, text='\u25b6 提交到当前分支',
                               style='Accent.TButton')
    t3_submit_btn.grid(row=0, column=0, padx=(0, 6))
    t3_merge_btn = ttk.Button(b3, text='\u21c4 合并到 main',
                              style='Success.TButton')
    t3_merge_btn.grid(row=0, column=1, padx=(0, 6))
    t3_clone_btn = ttk.Button(b3, text='\u2b07 下载仓库',
                              style='Normal.TButton')
    t3_clone_btn.grid(row=0, column=2, padx=(0, 6))
    t3_refresh_btn = ttk.Button(b3, text='\u21bb 刷新历史',
                                style='Normal.TButton')
    t3_refresh_btn.grid(row=0, column=3)
    t3_delete_btn = ttk.Button(b3, text='\U0001f5d1 删除仓库文件',
                                style='Danger.TButton')
    t3_delete_btn.grid(row=0, column=4, padx=(6, 0))

    def t3_delete_repo_files():
        """删除远程仓库文件: 临时克隆→删→推→销毁, 不碰本地任何文件"""
        remote_url = t3_remote.get().strip()
        if not remote_url:
            messagebox.showerror('错误', '请先填写远程仓库地址 (SSH 或 HTTP)')
            return

        # 从远程获取分支列表 (检测协议放在后台线程里)
        _log(t3_log, '')
        _log(t3_log, f'🔍 查询远程仓库...', C['blue'])

        def _bg_list():
            nonlocal remote_url
            def l(msg, color=None):
                root.after(0, lambda: _log(t3_log, msg, color or C['fg']))

            # 先直接查, 失败再切协议
            l('正在查询分支...', C['sub'])
            try:
                rv = subprocess.run(['git', 'ls-remote', '--heads', remote_url],
                                    capture_output=True, text=True, timeout=15)
            except subprocess.TimeoutExpired:
                rv = subprocess.CompletedProcess([''], 1, '', '超时')
            except Exception as e:
                rv = subprocess.CompletedProcess([''], 1, '', str(e))

            # 失败自动切另一条路
            if rv.returncode != 0:
                sh, ht = _url_to_ssh_and_https(remote_url)
                alt_url = sh if remote_url.startswith('https://') else ht
                if alt_url and alt_url != remote_url:
                    l(f'切换协议重试...', C['yellow'])
                    try:
                        rv = subprocess.run(
                            ['git', 'ls-remote', '--heads', alt_url],
                            capture_output=True, text=True, timeout=15,
                            env={**os.environ, 'GIT_TERMINAL_PROMPT': '0',
                                 'GCM_INTERACTIVE': 'Never'})
                    except Exception:
                        rv.returncode = 1
                    if rv.returncode == 0:
                        remote_url = alt_url
                        root.after(0, lambda: t3_remote.set(alt_url))
            if rv.returncode != 0:
                l((rv.stderr or '未知错误').strip()[:300], C['red'])
                return

            branches = []
            for line in rv.stdout.strip().split('\n'):
                if line and 'refs/heads/' in line:
                    b = line.split('refs/heads/')[-1].strip()
                    if b:
                        branches.append(b)
            if not branches:
                l('未找到任何分支', C['yellow'])
                return

            l(f'共 {len(branches)} 个远程分支', C['sub'])

            # 直接用当前分支名
            cur_branch = (t3_branch.get().strip()
                          or t3_branch_info.get().split('|')[0].replace('\u2714', '').strip()
                          or 'main')
            l(f'分支: {cur_branch}', C['sub'])
            root.after(0, lambda: _do_clone_and_show(cur_branch))

            def _do_clone_and_show(cur_branch):
                import tempfile
                tmp = tempfile.mkdtemp(prefix='git_del_')
                l(f'⏳ 克隆 {cur_branch} ...', C['sub'])

                try:
                    rv = subprocess.run(
                        ['git', 'clone', '--depth=1', '--single-branch', '-b', cur_branch,
                         remote_url, tmp],
                        capture_output=True, text=True, timeout=120,
                        env={**os.environ, 'GIT_TERMINAL_PROMPT': '0',
                             'GCM_INTERACTIVE': 'Never'})
                except subprocess.TimeoutExpired:
                    l('克隆超时 (120s)', C['red'])
                    shutil.rmtree(tmp, ignore_errors=True)
                    return
                if rv.returncode != 0:
                    err = (rv.stderr or rv.stdout).strip()[:400]
                    l(f'克隆失败: {err}', C['red'])
                    if 'authentication' in err.lower() or 'Permission denied' in err:
                        l('提示: 内网 GitLab 可能只支持 HTTP, 非 SSH', C['yellow'])
                    shutil.rmtree(tmp, ignore_errors=True)
                    return

                l(f'✔ {cur_branch} 克隆完成', C['green'])

                # 获取文件列表
                rv2 = subprocess.run(['git', '-C', tmp, 'ls-files', '-z'],
                                    capture_output=True, timeout=15)
                enc = _sys.getfilesystemencoding()
                files = sorted([f for f in rv2.stdout.decode(enc, errors='replace').split('\0') if f.strip()])

                if not files:
                    l(f'{cur_branch} 分支无文件', C['yellow'])
                    shutil.rmtree(tmp, ignore_errors=True)
                    return

                l(f'文件: {len(files)} 个', C['sub'])

                # ── 弹窗 ──
                def _show_dlg():
                    dlg = tk.Toplevel(root)
                    dlg.title(f'删除远程文件 — {cur_branch}')
                    dlg.resizable(True, True)
                    dlg.transient(root)
                    dlg.grab_set()
                    dlg.configure(bg=C['card'])
                    dlg.geometry('700x550')
                    dlg.minsize(500, 350)
    
                    tk.Label(dlg, text=f'远程: {remote_url}', bg=C['card'],
                             fg=C['sub'], font=(F, 9)).pack(anchor='w', padx=16, pady=(12, 0))
                    tk.Label(dlg, text=f'分支: {cur_branch}  |  文件: {len(files)} 个  |  ⚠ 不影响本地文件',
                             bg=C['card'], fg=C['sub'], font=(F, 9)).pack(anchor='w', padx=16, pady=(2, 8))
    
                    sf = ttk.Frame(dlg, style='TFrame')
                    sf.pack(fill='x', padx=16, pady=(0, 4))
                    tk.Label(sf, text='过滤:', bg=C['card'], fg=C['fg'], font=(F, 9)).pack(side='left', padx=(0, 6))
                    filter_var = tk.StringVar()
                    fe = ttk.Entry(sf, textvariable=filter_var, font=(F, 9))
                    fe.pack(side='left', fill='x', expand=True)
    
                    lf = ttk.Frame(dlg, style='TFrame')
                    lf.pack(fill='both', expand=True, padx=16, pady=(4, 8))
                    lb = tk.Listbox(lf, selectmode='extended', font=(F, 9),
                                    bg='#ffffff', fg=C['fg'], activestyle='none',
                                    selectbackground='#2b6cb0', selectforeground='#ffffff',
                                    exportselection=False)
                    sb = ttk.Scrollbar(lf, orient='vertical', command=lb.yview)
                    lb.configure(yscrollcommand=sb.set)
                    lb.pack(side='left', fill='both', expand=True)
                    sb.pack(side='right', fill='y')
    
                    def _refresh_list(*_):
                        filt = filter_var.get().lower()
                        lb.delete(0, 'end')
                        for f in files:
                            if not filt or filt in f.lower():
                                lb.insert('end', f)
                    _refresh_list()
                    filter_var.trace_add('write', _refresh_list)
    
                    bf = ttk.Frame(dlg, style='TFrame')
                    bf.pack(fill='x', padx=16, pady=(0, 12))
                    ttk.Button(bf, text='全选', command=lambda: lb.selection_set(0, lb.size()-1),
                               style='Normal.TButton').pack(side='left', padx=(0, 6))
                    ttk.Button(bf, text='取消全选', command=lambda: lb.selection_clear(0, lb.size()-1),
                               style='Normal.TButton').pack(side='left')
    
                    def _do_delete():
                        indices = lb.curselection()
                        if not indices:
                            messagebox.showwarning('提示', '请至少选择一个文件', parent=dlg)
                            return
                        sel_files = [lb.get(i) for i in indices]
                        if not messagebox.askyesno('确认删除',
                                                   f'从远程仓库删除 {len(sel_files)} 个文件\n'
                                                   f'(不影响本地文件)\n\n'
                                                   f'分支: {cur_branch}\n远程: {remote_url}\n\n' +
                                                   '\n'.join(sel_files[:15]) +
                                                   (f'\n... 共 {len(sel_files)} 个' if len(sel_files) > 15 else ''),
                                                   parent=dlg):
                            return
                        dlg.destroy()
    
                        _log(t3_log, '')
                        _log(t3_log, f'🗑 删除远程 {len(sel_files)} 个文件... {cur_branch}', C['blue'])
    
                        def _bg_del():
                            def ll(msg, color=None):
                                root.after(0, lambda: _log(t3_log, msg, color or C['fg']))
    
                            # git rm + commit + push 全部在临时目录
                            enc = _sys.getfilesystemencoding()
                            rv = subprocess.run(['git', '-C', tmp, 'rm'] + sel_files,
                                                capture_output=True, text=True, timeout=30,
                                                encoding=enc, errors='replace')
                            if rv.returncode != 0:
                                ll(f'✘ git rm 失败: {(rv.stderr or rv.stdout).strip()[:300]}', C['red'])
                                shutil.rmtree(tmp, ignore_errors=True)
                                return
    
                            rv = subprocess.run(['git', '-C', tmp, 'commit', '-m',
                                                 f'delete(remote): remove {len(sel_files)} file(s)'],
                                                capture_output=True, text=True, timeout=30)
                            if rv.returncode != 0:
                                err = (rv.stderr or rv.stdout).strip()[:300]
                                if 'nothing to commit' in err.lower():
                                    ll('没有需要提交的变更', C['yellow'])
                                else:
                                    ll(f'✘ git commit 失败: {err}', C['red'])
                                shutil.rmtree(tmp, ignore_errors=True)
                                return
                            ll(rv.stdout.strip(), C['green'])
    
                            ll(f'↑ 推送 {cur_branch} → origin ...', C['blue'])
                            try:
                                rv = subprocess.run(['git', '-C', tmp, 'push', '--force', 'origin', cur_branch],
                                                    capture_output=True, text=True, timeout=60,
                                                    env={**os.environ, 'GIT_TERMINAL_PROMPT': '0',
                                                         'GCM_INTERACTIVE': 'Never'})
                            except subprocess.TimeoutExpired:
                                ll('推送超时 (60s)', C['red'])
                                shutil.rmtree(tmp, ignore_errors=True)
                                return
                            if rv.returncode == 0:
                                ll(rv.stdout.strip(), C['green'])
                                if rv.stderr:
                                    ll(rv.stderr.strip(), C['yellow'])
                                ll(f'✔ 远程已删除 {len(sel_files)} 个文件', C['green'])
                                # 同步本地仓库引用, 避免后续提交出现 fetch first
                                local_repo = t3_path.get().strip()
                                if local_repo and os.path.isdir(os.path.join(local_repo, '.git')):
                                    subprocess.run(['git', '-C', local_repo, 'fetch', 'origin', cur_branch],
                                                   capture_output=True, timeout=15)
                                    ll('  已同步本地引用', C['sub'])
                            else:
                                ll((rv.stderr or rv.stdout).strip()[:500], C['red'])
                                if 'rejected' in (rv.stderr or '').lower():
                                    ll('提示: 推送被拒绝，可能需要先 pull', C['yellow'])
    
                            # 清理临时目录
                            shutil.rmtree(tmp, ignore_errors=True)
                            root.after(100, t3_history)
    
                        threading.Thread(target=_bg_del, daemon=True).start()
    
                    ttk.Button(bf, text='🗑 确认删除', command=_do_delete,
                               style='Danger.TButton').pack(side='right')
                    ttk.Button(bf, text='取消', command=lambda: (dlg.destroy(), shutil.rmtree(tmp, ignore_errors=True)),
                               style='Normal.TButton').pack(side='right', padx=(0, 6))
                    fe.focus_set()
    
                root.after(0, _show_dlg)

        threading.Thread(target=_bg_list, daemon=True).start()

    t3_delete_btn.config(command=t3_delete_repo_files)

    # ── 删除远程分支按钮 ──
    t3_del_branch_btn = ttk.Button(b3, text='\U0001f5d1 删除分支',
                                    style='Danger.TButton')
    t3_del_branch_btn.grid(row=0, column=5, padx=(6, 0))

    def t3_delete_branch():
        remote_url = t3_remote.get().strip()
        if not remote_url:
            messagebox.showerror('错误', '请先填写远程仓库地址')
            return
        cur_branch = (t3_branch.get().strip()
                      or t3_branch_info.get().split('|')[0].replace('\u2714', '').strip()
                      or '')
        if not cur_branch:
            cur_branch = tk.simpledialog.askstring('分支名', '请输入要删除的远程分支名:', parent=root)
            if not cur_branch:
                return
        if not messagebox.askyesno('确认删除分支',
                                   f'确定删除远程分支 {cur_branch} ?\n\n'
                                   f'远程: {remote_url}\n此操作不可恢复!',
                                   parent=root):
            return

        _log(t3_log, '')
        _log(t3_log, f'\U0001f5d1 删除远程分支 {cur_branch} ...', C['blue'])

        def _bg():
            def l(msg, color=None):
                root.after(0, lambda: _log(t3_log, msg, color or C['fg']))

            # 后台检测最佳协议
            nonlocal remote_url
            sh, ht = _url_to_ssh_and_https(remote_url)
            best, _ = _detect_reachable_url(sh, ht, timeout=6)
            if best:
                remote_url = best
                root.after(0, lambda: t3_remote.set(best))

            def _do_push(url):
                """用指定 URL 做 push --delete, 返回 (ok, err_msg)"""
                # 先设 origin
                subprocess.run(['git', 'remote', 'set-url', 'origin', url],
                               capture_output=True, timeout=5)
                try:
                    rv = subprocess.run(
                        ['git', 'push', 'origin', '--delete', cur_branch],
                        capture_output=True, text=True, timeout=30,
                        env={**os.environ, 'GIT_TERMINAL_PROMPT': '0',
                             'GCM_INTERACTIVE': 'Never'})
                    if rv.returncode == 0:
                        return True, rv.stdout.strip()
                    return False, (rv.stderr or rv.stdout).strip()[:300]
                except subprocess.TimeoutExpired:
                    return False, '连接超时'

            # 尝试当前协议, 失败自动切另一种
            ok, err = _do_push(remote_url)
            if not ok:
                alt_url = None
                if remote_url.startswith('https://'):
                    alt_url, _ = _url_to_ssh_and_https(remote_url)
                elif remote_url.startswith('git@'):
                    _, alt_url = _url_to_ssh_and_https(remote_url)
                if alt_url and alt_url != remote_url:
                    l(f'{err} — 切换到 {alt_url[:8]}... 重试', C['yellow'])
                    ok, err = _do_push(alt_url)
                    if ok:
                        t3_remote.set(alt_url)

            if ok:
                l(f'\u2714 远程分支 {cur_branch} 已删除', C['green'])
                # 同步本地仓库引用
                local_repo = t3_path.get().strip()
                if local_repo and os.path.isdir(os.path.join(local_repo, '.git')):
                    subprocess.run(['git', '-C', local_repo, 'fetch', 'origin', '--prune'],
                                   capture_output=True, timeout=15)
                root.after(500, t3_query_branches)
            else:
                l(f'✘ 删除失败: {err}', C['red'])
                l('HTTPS 和 SSH 均无法连接', C['yellow'])
            root.after(100, t3_history)
        threading.Thread(target=_bg, daemon=True).start()

    t3_del_branch_btn.config(command=t3_delete_branch)

    def t3_query_branches():
        """查询远程分支: 自动检测 SSH/HTTPS 可用性, 选能通的协议"""
        url = t3_remote.get().strip()
        if not url:
            t3_branch_info.set('请先输入远程仓库地址')
            return

        ssh_url, https_url = _url_to_ssh_and_https(url)
        _log(t3_log, f'\U0001f50d 检测连通性 ...', C['blue'])
        t3_branch_info.set('检测网络...')

        def _bg():
            # 先直接查用户选的 URL, 失败再切另一条
            use_url = url
            _log(t3_log, f'\U0001f50d 正在查询 {use_url} ...', C['blue'])
            t3_branch_info.set('查询中...')

            try:
                def _try_query(u):
                    return subprocess.run(
                        ['git', 'ls-remote', '--heads', u],
                        capture_output=True, text=True, timeout=30,
                        env={**os.environ, 'GIT_TERMINAL_PROMPT': '0',
                             'GCM_INTERACTIVE': 'Never',
                             'GIT_SSH_COMMAND': 'ssh -o BatchMode=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new'})

                r = _try_query(use_url)
                # 失败自动切另一条路
                if r.returncode != 0:
                    alt_url = ssh_url if use_url.startswith('https://') else https_url
                    if alt_url and alt_url != use_url:
                        root.after(0, lambda: _log(
                            t3_log, f'切换协议重试...', C['yellow']))
                        try:
                            r = _try_query(alt_url)
                        except Exception:
                            r.returncode = 1
                        if r.returncode == 0:
                            t3_remote.set(alt_url)
                            use_url = alt_url

                if r.returncode != 0:
                    err = (r.stderr or '查询失败').strip()[:200]
                    root.after(0, lambda: _log(t3_log, f'✘ {err}', C['red']))
                    root.after(0, lambda: t3_branch_info.set(f'查询失败: {err[:60]}'))
                    return

                lines = [l for l in r.stdout.strip().split('\n') if l.strip()]
                branches = []
                for line in lines:
                    parts = line.split('\t')
                    if len(parts) >= 2:
                        ref = parts[-1]
                        if ref.startswith('refs/heads/'):
                            branches.append(ref[11:])

                if not branches:
                    root.after(0, lambda: _log(t3_log, '未找到任何分支', C['yellow']))
                    root.after(0, lambda: t3_branch_info.set('此仓库没有分支'))
                    return

                # 识别主分支
                main_branch = None
                for b in branches:
                    if b.lower() in ('main', 'master'):
                        main_branch = b
                        break
                if not main_branch:
                    main_branch = branches[0]  # 第一个作为默认主分支

                # 更新摘要标签
                cnt = len(branches)
                info = f'✔ 共 {cnt} 个分支 | 主分支: {main_branch}'
                root.after(0, lambda: t3_branch_info.set(info))

                # 日志输出详细列表
                root.after(0, lambda: _log(
                    t3_log,
                    f'✔ 远程仓库包含 {cnt} 个分支 (主分支: {main_branch}):',
                    C['green']))
                for b in branches:
                    marker = '★' if b == main_branch else '  '
                    clr = C['blue'] if b == main_branch else C['fg']
                    # 闭包陷阱修复
                    root.after(0, lambda b=b, marker=marker, clr=clr:
                        _log(t3_log, f'{marker} {b}', clr))

            except subprocess.TimeoutExpired:
                root.after(0, lambda: _log(t3_log, '查询超时 (30s)', C['red']))
                root.after(0, lambda: t3_branch_info.set('查询超时'))
            except Exception as e:
                # ── 把 WinError 32 / PermissionError 翻译成友好提示 ──
                # 内网常因其它 SSH 客户端 (VSCode Remote / SourceTree /
                # Termius 等) 占用 ~/.ssh/config 或 known_hosts 而短暂失败,
                # _patched_subprocess_run 已重试 3 次仍失败, 说明占用较久.
                err_str = str(e)
                winerr = getattr(e, 'winerror', None)
                is_lock = (winerr == 32) or ('WinError 32' in err_str)
                if is_lock:
                    msg = ('SSH 配置文件正被其它程序占用 (WinError 32)。\n'
                           '请临时关闭以下任一工具, 然后重新点 "查询分支":\n'
                           '  • VSCode (Remote-SSH 扩展)\n'
                           '  • SourceTree / GitHub Desktop / Fork\n'
                           '  • Termius / Xshell / WinSCP / MobaXterm\n'
                           '  • 任何正在用此 SSH 密钥的 ssh.exe 进程\n'
                           '  (占用文件:  C:\\Users\\<你>\\.ssh\\config 或 known_hosts)')
                else:
                    msg = f'查询失败: {err_str[:200]}'
                root.after(0, lambda: _log(t3_log, msg, C['red']))
                root.after(0, lambda: t3_branch_info.set('查询失败 (见日志)'))

        threading.Thread(target=_bg, daemon=True).start()

    # 将查询按钮的回调绑定到已定义的函数
    for child in fc3.grid_slaves(row=1, column=2):
        if isinstance(child, ttk.Button):
            child.config(command=t3_query_branches)

    def t3_submit(merge_to_main=False):
        p = t3_path.get().strip()
        r = t3_remote.get().strip()
        m = t3_msg.get().strip()
        d = t3_date.get().strip()

        if not p or not os.path.isdir(p):
            messagebox.showerror('错误', '请选择有效的工程目录')
            return
        if not m:
            messagebox.showerror('错误', '请填写改动说明')
            return

        # ── 直接在原工程上提交, 不再复制到副本目录 ──
        orig_p = p
        # 如果远程地址为空但工程目录有 .git, 自动读取 origin
        if not r and p and os.path.isdir(os.path.join(p, '.git')):
            try:
                rv = subprocess.run(
                    ['git', '-C', p, 'remote', 'get-url', 'origin'],
                    capture_output=True, text=True, timeout=5)
                if rv.returncode == 0 and rv.stdout.strip():
                    r = rv.stdout.strip()
                    t3_remote.set(r)
            except Exception:
                pass

        _log(t3_log, '', '')
        _log(t3_log, '\u25b6 开始提交...', C['blue'])
        cm = f'[{d}] {m}'

        # 收集 git 用户信息（优先本地仓库, 回退全局 — 与登录逻辑一致）
        git_user = ''
        git_email = ''
        repo = _get_t3_repo_path()
        for scope in (['--local'], ['--global']):
            if scope == ['--local'] and repo is None:
                continue
            cwd = repo if scope == ['--local'] else None
            try:
                gu = subprocess.run(['git', 'config', *scope, 'user.name'],
                                    capture_output=True, text=True, cwd=cwd)
                git_user = gu.stdout.strip()
            except Exception:
                pass
            try:
                ge = subprocess.run(['git', 'config', *scope, 'user.email'],
                                    capture_output=True, text=True, cwd=cwd)
                git_email = ge.stdout.strip()
            except Exception:
                pass
            if git_user:
                break

        if not git_user:
            root.after(0, lambda: _log(
                t3_log,
                '✘ 未登录 Git 账户! 请点击顶部 "登录" 按钮设置用户名和邮箱',
                C['red']))
            root.after(0, t3_history)
            return

        def _bg():
            nonlocal r
            def l(msg, color=None):
                if color is None:
                    color = C['fg']
                root.after(0, lambda: _log(t3_log, msg, color))

            # 0. 直接在原工程上操作 (不再复制副本)
            l(f'📂 操作目录: {p}', C['sub'])

            # 1. 检查 git
            try:
                subprocess.run(['git', '--version'],
                               capture_output=True, check=True)
            except Exception:
                l('\u2718 未找到 Git，请先安装 Git', C['red'])
                root.after(0, t3_history)
                return

            # 2. .gitignore (可选)
            gi = os.path.join(p, '.gitignore')
            if t3_gen_gi.get():
                if not os.path.exists(gi):
                    with open(gi, 'w', encoding='utf-8') as f:
                        f.write(_generate_fpga_gitignore())
                    l('\u2714 已自动创建 .gitignore', C['green'])
                else:
                    l('.gitignore 已存在, 跳过创建', C['sub'])
            else:
                # 不勾选 = 全部上传, 直接删 .gitignore
                if os.path.exists(gi):
                    os.remove(gi)
                    l('\u2714 已删除 .gitignore (全部文件将上传)', C['green'])
                else:
                    l('未使用 .gitignore (全部文件将上传)', C['sub'])

            # 3. git init
            dg = os.path.join(p, '.git')
            if not os.path.exists(dg):
                rv = subprocess.run(['git', 'init'],
                                    capture_output=True, text=True, cwd=p)
                l(rv.stdout.strip())
                if rv.stderr:
                    l(rv.stderr.strip(), C['yellow'])

            # 3.5 切换到指定分支
            target_branch = t3_branch.get().strip()
            if target_branch:
                rv = subprocess.run(['git', 'checkout', '-B', target_branch],
                                    capture_output=True, text=True, cwd=p)
                if rv.returncode == 0:
                    l(f'\u21c4 已切换到分支: {target_branch}', C['green'])
                else:
                    l((rv.stderr or rv.stdout).strip()[:120], C['yellow'])

                        # 3.6 提交用户信息
            l(f'提交用户: {git_user} <{git_email}>', C['sub'])

            # 3.7 自动创建/更新 说明.txt (含上传时间 + 改动说明)
            try:
                notes_path = os.path.join(p, '说明.txt')
                now_ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')
                note_lines = [
                    '═══════════════════════════════════════════════════════════════',
                    f'  FPGA 工程上传说明',
                    '═══════════════════════════════════════════════════════════════',
                    '',
                    f'  上传时间:  {now_ts}',
                    f'  提交用户:  {git_user} <{git_email}>',
                    f'  改动说明:  {m}',
                    f'  日期标签:  [{d}]',
                ]
                if t3_branch.get().strip():
                    note_lines.append(f'  分支:      {t3_branch.get().strip()}')
                note_lines += [
                    '',
                    '───────────────────────────────────────────────────────────────',
                    '  历史记录 (从下到上 = 从旧到新):',
                    '───────────────────────────────────────────────────────────────',
                    '',
                ]
                # 若已存在说明.txt, 把旧内容追加到下面 (历史)
                old_content = ''
                if os.path.isfile(notes_path):
                    try:
                        with open(notes_path, 'r', encoding='utf-8') as fh:
                            old_content = fh.read()
                    except Exception:
                        pass
                full = '\n'.join(note_lines) + '\n' + old_content
                with open(notes_path, 'w', encoding='utf-8') as fh:
                    fh.write(full)
                l(f'✔ 已生成说明.txt (含本次上传信息)', C['green'])
            except Exception as e:
                l(f'· 说明.txt 生成失败 (非致命): {e}', C['yellow'])

            # 4. git add
            rv = subprocess.run(['git', 'add', '.'],
                                capture_output=True, text=True, cwd=p)
            if rv.stdout:
                l(rv.stdout.strip())
            if rv.stderr:
                l(rv.stderr.strip(), C['yellow'])

            # 4.5 检查暂存情况
            rv2 = subprocess.run(['git', 'diff', '--cached', '--name-only'],
                                 capture_output=True, text=True, cwd=p)
            staged = [x for x in rv2.stdout.strip().split('\n') if x]
            if staged:
                l(f'\u2714 已暂存 {len(staged)} 个文件:', C['green'])
                for f in staged[:20]:
                    l(f'  + {f}', C['green'])
                if len(staged) > 20:
                    l(f'    ... 共 {len(staged)} 个', C['sub'])
            else:
                l('\u26a0 没有文件被暂存!', C['red'])
                l('  .gitignore 可能过滤了所有文件', C['yellow'])
                l('  请检查工程目录或删除 .gitignore 重试', C['sub'])
                # 显示 git status
                rv3 = subprocess.run(['git', 'status', '--short'],
                                     capture_output=True, text=True, cwd=p)
                if rv3.stdout.strip():
                    l('  git status:', C['sub'])
                    for line in rv3.stdout.strip().split('\n')[:10]:
                        l(f'    {line}', C['sub'])

            # 5. git commit (使用全局配置)
            commit_cmd = ['git', 'commit', '-m', cm]
            rv = subprocess.run(commit_cmd, capture_output=True, text=True, cwd=p)
            if rv.returncode == 0:
                l(rv.stdout.strip(), C['green'])
            else:
                # 可能是 nothing to commit 或其它错误
                out = rv.stdout.strip() or rv.stderr.strip()
                l(out, C['yellow'])
                if 'nothing to commit' in out.lower():
                    l('没有需要提交的变更', C['sub'])
                elif 'not a git repository' in out.lower():
                    return  # 致命错误
                else:
                    # 非致命，继续尝试 push
                    pass

            # 6. 获取当前分支名
            target_branch = t3_branch.get().strip()
            if target_branch:
                cur_branch = target_branch
            else:
                cur_branch = 'master'
                rv = subprocess.run(['git', 'branch', '--show-current'],
                                    capture_output=True, text=True, cwd=p)
                if rv.stdout.strip():
                    cur_branch = rv.stdout.strip()

            # 7. git remote + push (自动检测最佳协议)
            if r:
                l('🔍 检测网络...', C['sub'])
                ssh_url, https_url = _url_to_ssh_and_https(r)
                best_url, proto = _detect_reachable_url(ssh_url, https_url)
                if best_url is None:
                    l('推送无法进行: SSH 和 HTTPS 均无法连接', C['red'])
                    l('本地提交已完成, 可稍后手动 push', C['yellow'])
                    root.after(0, t3_history)
                    return
                if best_url != r:
                    l(f'已自动切换到 {proto.upper()}: {best_url}', C['green'])
                    r = best_url

                rv = subprocess.run(['git', 'remote', '-v'],
                                    capture_output=True, text=True, cwd=p)
                if 'origin' in rv.stdout:
                    subprocess.run(
                        ['git', 'remote', 'set-url', 'origin', r],
                        capture_output=True, text=True, cwd=p)
                    l('origin 已更新', C['yellow'])
                else:
                    r2 = subprocess.run(
                        ['git', 'remote', 'add', 'origin', r],
                        capture_output=True, text=True, cwd=p)
                    l(f'\u2714 remote add: {r}', C['green'])
                    if r2.stderr:
                        l(r2.stderr.strip(), C['yellow'])

                # 决定推送目标分支
                if merge_to_main:
                    l(f'⇄ 合并 {cur_branch} → main ...', C['blue'])

                    # 1) 确保 main 分支存在
                    rv_m = subprocess.run(
                        ['git', 'show-ref', '--verify', '--quiet',
                         'refs/heads/main'],
                        capture_output=True, cwd=p)
                    if rv_m.returncode != 0:
                        subprocess.run(['git', 'branch', 'main', 'HEAD'],
                                       capture_output=True, cwd=p)
                        l('  已创建本地 main 分支', C['sub'])

                    # 2) 切到 main，合并功能分支
                    subprocess.run(['git', 'checkout', 'main'],
                                   capture_output=True, cwd=p)
                    mr_rv = subprocess.run(
                        ['git', 'merge', cur_branch, '--allow-unrelated-histories',
                         '--no-edit'],
                        capture_output=True, text=True, cwd=p,
                        env={**os.environ, 'GIT_TERMINAL_PROMPT': '0'})
                    if mr_rv.returncode == 0:
                        l(f'  已合并 {cur_branch} → main', C['green'])
                    elif mr_rv.stderr:
                        l(f'  合并警告: {(mr_rv.stderr or mr_rv.stdout).strip()[:120]}',
                          C['yellow'])

                    push_branch = 'main'
                else:
                    push_branch = cur_branch

                def _do_push(url):
                    """推送, 返回 (ok, err_msg)"""
                    try:
                        subprocess.run(['git', 'remote', 'set-url', 'origin', url],
                                       capture_output=True, text=True, cwd=p, timeout=5)
                    except Exception:
                        pass  # set-url 失败不阻塞 push
                    push_cmd = ['git', 'push', '-u', 'origin', push_branch]
                    if merge_to_main:
                        push_cmd.insert(2, '--force-with-lease')
                    try:
                        rv = subprocess.run(
                            push_cmd, capture_output=True, text=True,
                            cwd=p, timeout=20,
                            env={**os.environ, 'GIT_TERMINAL_PROMPT': '0',
                                 'GCM_INTERACTIVE': 'Never'})
                        if rv.returncode == 0:
                            return (True, rv.stdout.strip())
                        return (False, (rv.stderr or rv.stdout).strip())
                    except subprocess.TimeoutExpired:
                        return (False, '连接超时')
                    except Exception as e:
                        return (False, str(e)[:200])

                l(f'↑ 推送 {push_branch} → origin ...', C['blue'])
                push_ok = False
                ok, err = _do_push(r)
                if not ok and ('connect' in err.lower() or 'timeout' in err.lower() or 'unable to access' in err.lower() or 'permission denied' in err.lower()):
                    alt_url = None
                    if r.startswith('https://'):
                        alt_url, _ = _url_to_ssh_and_https(r)
                    elif r.startswith('git@'):
                        _, alt_url = _url_to_ssh_and_https(r)
                    if alt_url and alt_url != r:
                        l(f'{err[:60]} — 切换到 {alt_url[:8]}... 重试', C['yellow'])
                        ok, err = _do_push(alt_url)
                        if ok:
                            t3_remote.set(alt_url)

                if ok:
                    l((ok if isinstance(ok, str) else 'ok'), C['green'])
                    push_ok = True
                else:
                    l(err, C['red'])
                    l('本地提交已完成，可稍后手动 push', C['yellow'])

                # 3) 推送成功后删除源分支 (本地 + 远程)
                if merge_to_main and push_ok and cur_branch != 'main':
                    l(f'\U0001f5d1 删除分支 {cur_branch} ...', C['sub'])
                    # 本地删除
                    dl = subprocess.run(
                        ['git', 'branch', '-d', cur_branch],
                        capture_output=True, text=True, cwd=p)
                    if dl.returncode == 0:
                        l(f'  本地 {cur_branch} 已删除', C['sub'])
                    elif dl.stderr:
                        l(f'  (本地) {(dl.stderr or dl.stdout).strip()[:120]}',
                          C['yellow'])
                    # 远程删除
                    dr = subprocess.run(
                        ['git', 'push', 'origin', '--delete', cur_branch],
                        capture_output=True, text=True, cwd=p, timeout=20,
                        env={**os.environ, 'GIT_TERMINAL_PROMPT': '0',
                             'GCM_INTERACTIVE': 'Never'})
                    if dr.returncode == 0:
                        l(f'  远程 {cur_branch} 已删除', C['green'])
                    elif dr.stderr:
                        l(f'  (远程) {(dr.stderr or dr.stdout).strip()[:120]}',
                          C['yellow'])

                # 最终确认停留在 main
                if merge_to_main:
                    subprocess.run(['git', 'checkout', 'main'],
                                   capture_output=True, cwd=p)

            l('✔ 提交完成', C['green'])
            root.after(100, t3_history)

        threading.Thread(target=_bg, daemon=True).start()

    t3_submit_btn.config(command=lambda: t3_submit(merge_to_main=False))
    t3_merge_btn.config(command=lambda: t3_submit(merge_to_main=True))

    # ── 下载仓库 (git clone 到本地工程路径) ──
    def t3_clone_repo():
        """把选好的仓库+分支下载到 t3_path 指定的本地目录"""
        url = t3_remote.get().strip()
        if not url:
            messagebox.showerror('错误', '请先填写远程仓库地址')
            return
        local = t3_path.get().strip()
        branch = t3_branch.get().strip()
        if not local:
            messagebox.showerror('错误', '请先填写本地工程路径 (作为下载目标)')
            return
        # local 是"父目录", 仓库会克隆到 <local>/<repo_name>/
        if not os.path.isdir(local):
            try:
                os.makedirs(local, exist_ok=True)
            except Exception as e:
                messagebox.showerror('错误', f'无法创建本地目录: {e}')
                return
        _log(t3_log, '')
        _log(t3_log, f'⬇ 开始下载仓库...', C['blue'])
        _log(t3_log, f'   URL:   {url}')
        _log(t3_log, f'   本地:  {local}')
        if branch:
            _log(t3_log, f'   分支:  {branch}')

        def _bg():
            def l(msg, color=None):
                if color is None:
                    color = C['fg']
                root.after(0, lambda: _log(t3_log, msg, color))

            # 后台检测最佳协议
            nonlocal url
            sh, ht = _url_to_ssh_and_https(url)
            best, _ = _detect_reachable_url(sh, ht, timeout=6)
            if best:
                url = best
                root.after(0, lambda: t3_remote.set(best))

            try:
                cmd = ['git', 'clone', url]
                if branch:
                    cmd += ['-b', branch]
                # 推到 local/<repo_name>/
                # 先解析仓库名
                import re as _re
                m = _re.search(r'/([^/]+?)(?:\.git)?/?$', url)
                repo_name = m.group(1) if m else 'repo'
                dst = os.path.join(local, repo_name)
                if os.path.exists(dst):
                    l(f'⚠ 目标已存在: {dst}', C['yellow'])
                    l('  请先删除或重命名后再下载', C['sub'])
                    root.after(100, t3_history)
                    return

                # ── 预检: 目标父目录里的压缩/工程制品可能会被 WinRAR / 资源管理器
                #  预览长期占用, git clone 时容易撞 WinError 32.
                #  仅警告, 不阻塞 (用户可能故意放在这里) ──
                _WARN_EXTS = ('.rar', '.7z', '.zip', '.tar', '.gz', '.tgz')
                _found_lockable = []
                try:
                    for _fn in os.listdir(local):
                        if _fn.lower().endswith(_WARN_EXTS):
                            _found_lockable.append(_fn)
                except OSError:
                    pass
                if _found_lockable:
                    l(f'⚠ 目标目录里有 {len(_found_lockable)} 个压缩文件, '
                      f'可能与 WinRAR 冲突:', C['yellow'])
                    for _fn in _found_lockable[:5]:
                        l(f'  · {_fn}', C['sub'])
                    if len(_found_lockable) > 5:
                        l(f'  · ... 共 {len(_found_lockable)} 个', C['sub'])
                    l('  建议: 关闭 WinRAR / 资源管理器对此目录的预览后重试',
                      C['yellow'])

                def _do_clone(clone_url):
                    clone_cmd = ['git', 'clone', clone_url]
                    if branch:
                        clone_cmd += ['-b', branch]
                    clone_cmd.append(dst)
                    try:
                        rv = subprocess.run(
                            clone_cmd, capture_output=True, text=True, timeout=300,
                            env={**os.environ, 'GIT_TERMINAL_PROMPT': '0',
                                 'GCM_INTERACTIVE': 'Never'})
                        if rv.returncode == 0:
                            return (True, rv.stdout.strip())
                        return (False, (rv.stderr or rv.stdout).strip())
                    except subprocess.TimeoutExpired:
                        return (False, '克隆超时')

                l(f'  $ git clone {url}' + (f' -b {branch}' if branch else ''), C['sub'])
                ok, err = _do_clone(url)
                if not ok and ('connect' in err.lower() or 'unable to access' in err.lower()):
                    alt_url = None
                    if url.startswith('https://'):
                        alt_url, _ = _url_to_ssh_and_https(url)
                    elif url.startswith('git@'):
                        _, alt_url = _url_to_ssh_and_https(url)
                    if alt_url and alt_url != url:
                        l(f'{err[:60]} — 切换到 {alt_url[:8]}... 重试', C['yellow'])
                        ok, err = _do_clone(alt_url)
                        if ok:
                            t3_remote.set(alt_url)

                if ok:
                    l((ok if isinstance(ok, str) else 'ok'), C['green'])
                    l(f'✔ 下载完成: {dst}', C['green'])
                    root.after(0, lambda: t3_path.set(dst))
                else:
                    l(f'✘ 克隆失败: {err[:300]}', C['red'])
                    if 'authentication' in err.lower() or 'credentials' in err.lower():
                        l('提示: 需要认证. 使用 SSH 地址 git@github.com:user/repo.git',
                          C['yellow'])
                    # ── WinError 32 归因: 多由 WinRAR / 资源管理器预览占用 .rar 等压缩文件 ──
                    elif ('WinError 32' in err
                          or '另一个程序正在使用' in err
                          or 'unable to access' in err.lower()
                          or 'could not create directory' in err.lower()):
                        l('提示: 失败原因可能与 WinRAR / 资源管理器预览冲突。',
                          C['yellow'])
                        l('  解决方法: 关闭 WinRAR, 然后在资源管理器里', C['sub'])
                        l(f'  右键目录 "{local}" → 属性 → 自定义 → 优化"常规项",', C['sub'])
                        l('  取消"始终显示图标,从不显示缩略图"以外的预览选项。', C['sub'])
                        l('  或者把"工程路径"改到一个没有 .rar/.7z 文件的目录。', C['sub'])
            except subprocess.TimeoutExpired:
                l('克隆超时 (5分钟)', C['red'])
            except Exception as e:
                l(f'错误: {e}', C['red'])
            root.after(100, t3_history)

        threading.Thread(target=_bg, daemon=True).start()

    t3_clone_btn.config(command=t3_clone_repo)

    def t3_history():
        t3_tree.delete(*t3_tree.get_children())
        p = t3_path.get().strip()
        if not p or not os.path.exists(os.path.join(p, '.git')):
            return
        try:
            r = subprocess.run(
                ['git', '-C', p, 'log', '--oneline',
                 '--format=%ad|%h|%s', '--date=short', '-20'],
                capture_output=True, text=True)
            for ln in r.stdout.strip().split('\n'):
                parts = ln.split('|', 2)
                if len(parts) == 3:
                    t3_tree.insert('', 'end', values=parts)
        except Exception:
            pass

    t3_refresh_btn.config(command=t3_history)

    # 日志 + 历史
    pan = ttk.Panedwindow(t3, orient='vertical')
    pan.grid(row=5, column=0, sticky='nsew', padx=12, pady=(2, 8))

    t3_lf, t3_log = _log_widget(pan, 5)
    pan.add(t3_lf, weight=1)

    hf = ttk.LabelFrame(pan, text=' 提交历史 ',
                         )
    pan.add(hf, weight=2)

    t3_tree = ttk.Treeview(hf,
                           columns=('date', 'hash', 'message'),
                           show='headings', height=5)
    t3_tree.heading('date', text='日期')
    t3_tree.heading('hash', text='哈希')
    t3_tree.heading('message', text='提交信息')
    t3_tree.column('date', width=90)
    t3_tree.column('hash', width=100)
    t3_tree.column('message', width=400)
    t3_tree.pack(side='left', fill='both', expand=True)

    tsb = tk.Scrollbar(hf, orient='vertical', bg=C['card'],
                       troughcolor=C['bg'], relief='flat')
    tsb.pack(side='right', fill='y')
    t3_tree.config(yscrollcommand=tsb.set)
    tsb.config(command=t3_tree.yview)

    # ══════════════════════════════════════
