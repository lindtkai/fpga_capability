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

    # TAB 14 — SSH / SFTP (类 WinCP: 双栏文件浏览 + 编辑)
    # ══════════════════════════════════════════════════════════════
    t14 = ttk.Frame(nb, style='TFrame')
    nb.add(t14, text='🔐 SSH/SFTP')
    t14.grid_rowconfigure(0, weight=0)  # 连接栏
    t14.grid_rowconfigure(1, weight=0)  # 当前路径栏
    t14.grid_rowconfigure(2, weight=1)  # 主区 (SFTP 文件面板 / 终端)
    t14.grid_columnconfigure(0, weight=1)

    # 尝试导入 paramiko, 不可用时降级提示
    _PARAMIKO_IMPORT_ERR = ''
    try:
        if '_pyserial_lib' not in str(_sys.path):
            _extra = os.path.join(_PROJECT_ROOT, '_pyserial_lib')
            if os.path.isdir(_extra) and _extra not in _sys.path:
                _sys.path.insert(0, _extra)
        import paramiko
        _HAS_PARAMIKO = True
    except Exception as _e:
        paramiko = None
        _HAS_PARAMIKO = False
        _PARAMIKO_IMPORT_ERR = str(_e)

    # ── 连接栏 ──
    t14_conn = ttk.LabelFrame(t14, text='SSH 连接', style='Card.TLabelframe')
    t14_conn.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))
    t14_conn.grid_columnconfigure(99, weight=1)

    t14_host = tk.StringVar(value='')
    t14_port = tk.StringVar(value='22')
    t14_user = tk.StringVar(value='')
    t14_pass = tk.StringVar(value='')
    t14_keyfile = tk.StringVar(value='')

    ttk.Label(t14_conn, text='主机:', font=(F, 9)).grid(row=0, column=0, padx=(8, 4), pady=6, sticky='e')
    ttk.Entry(t14_conn, textvariable=t14_host, width=18, font=(F, 10)).grid(row=0, column=1, padx=2, pady=6)
    ttk.Label(t14_conn, text='端口:', font=(F, 9)).grid(row=0, column=2, padx=(8, 4), pady=6, sticky='e')
    ttk.Entry(t14_conn, textvariable=t14_port, width=6, font=(F, 10)).grid(row=0, column=3, padx=2, pady=6)
    ttk.Label(t14_conn, text='用户名:', font=(F, 9)).grid(row=0, column=4, padx=(8, 4), pady=6, sticky='e')
    t14_user_combo = ttk.Combobox(t14_conn, textvariable=t14_user, width=14,
                                    font=(F, 10), values=[])
    t14_user_combo.grid(row=0, column=5, padx=2, pady=6)
    ttk.Label(t14_conn, text='密码:', font=(F, 9)).grid(row=0, column=6, padx=(8, 4), pady=6, sticky='e')
    ttk.Entry(t14_conn, textvariable=t14_pass, width=14, font=(F, 10), show='*').grid(row=0, column=7, padx=2, pady=6)
    ttk.Label(t14_conn, text='私钥:', font=(F, 9)).grid(row=0, column=8, padx=(8, 4), pady=6, sticky='e')
    ttk.Entry(t14_conn, textvariable=t14_keyfile, width=18, font=(F, 9)).grid(row=0, column=9, padx=2, pady=6)
    ttk.Button(t14_conn, text='[选私钥文件]', style='Small.TButton',
               command=lambda: (lambda p: t14_keyfile.set(p) if p else None)(
                   filedialog.askopenfilename(title='选择 SSH 私钥',
                                              filetypes=[('私钥', 'id_rsa* id_ed25519* *.pem'), ('所有文件', '*.*')])))        .grid(row=0, column=10, padx=(4, 4), pady=6)

    t14_status_var = tk.StringVar(value='● 未连接')
    ttk.Label(t14_conn, textvariable=t14_status_var, font=(F, 9, 'bold'),
              foreground=C['sub']).grid(row=0, column=13, padx=12, pady=6, sticky='w')

    t14_client = [None]   # paramiko.SSHClient
    t14_sftp = [None]     # paramiko.SFTPClient
    t14_remote_cwd = [''] # 远程当前目录

    def _t14_log(msg):
        # 底部操作日志已移除, 这里仅在状态栏同步关键进度
        try:
            t14_status.set(msg)
        except Exception:
            pass

    def _t14_connect():
        try:
            _t14_log('[→] 开始连接...')
            if not _HAS_PARAMIKO:
                msg = '未安装 paramiko, 无法使用 SSH 功能.\n\n'
                if _PARAMIKO_IMPORT_ERR:
                    msg += f'导入错误: {_PARAMIKO_IMPORT_ERR}\n\n'
                msg += '请把 paramiko 目录复制到 _pyserial_lib/ 或 runtime/Lib/site-packages/'
                messagebox.showerror('缺少 paramiko', msg)
                return
            host = t14_host.get().strip()
            user = t14_user.get().strip()
            if not host or not user:
                messagebox.showwarning('提示', '请填写主机和用户名')
                return
            try:
                port = int(t14_port.get().strip() or '22')
            except ValueError:
                messagebox.showerror('错误', '端口必须为数字')
                return

            # 状态栏在主线程先更新（避免子线程操作 GUI 被静默吞掉）
            t14_status_var.set('● 连接中...')
            _t14_log(f'[→] 正在连接 {user}@{host}:{port} ...')

            def _runner():
                try:
                    root.after(0, lambda: _t14_log('[i] 创建 SSH 客户端...'))
                    client = paramiko.SSHClient()
                    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
                    keyf = t14_keyfile.get().strip()
                    use_key = bool(keyf and os.path.isfile(keyf))
                    # 关键: banner_timeout / auth_timeout 设短, 防止永远卡死
                    kwargs = dict(hostname=host, port=port, username=user,
                                  timeout=10, auth_timeout=15, banner_timeout=10,
                                  allow_agent=False, look_for_keys=False)
                    if use_key:
                        kwargs['key_filename'] = keyf
                        kwargs['look_for_keys'] = True
                        root.after(0, lambda: _t14_log(f'[i] 使用私钥: {keyf}'))
                    else:
                        pwd_val = t14_pass.get()
                        if not pwd_val:
                            root.after(0, lambda: _t14_log('[!] 未填写密码, 将尝试空密码连接'))
                        kwargs['password'] = pwd_val
                    root.after(0, lambda: _t14_log(f'[i] 正在 TCP 连接 {host}:{port} (超时 10s)...'))
                    client.connect(**kwargs)
                    root.after(0, lambda: _t14_log('[i] SSH 认证成功, 正在打开 SFTP...'))
                    sftp = client.open_sftp()
                    t14_client[0] = client
                    t14_sftp[0] = sftp
                    root.after(0, lambda: _t14_log('[i] SFTP 通道已建立, 正在获取远程目录...'))
                    # 远程默认目录 = HOME
                    try:
                        stdin, stdout, stderr = client.exec_command('pwd')
                        pwd = stdout.read().decode('utf-8', 'replace').strip() or '/'
                    except Exception:
                        pwd = '/'
                    t14_remote_cwd[0] = pwd
                    root.after(0, lambda: (
                        t14_status_var.set(f'● 已连接 {user}@{host}:{port}'),
                        t14_remote_path_var.set(pwd),
                        _t14_list_remote(pwd),
                        t14_disconnect_btn.configure(state='normal'),
                        t14_connect_btn.configure(state='disabled'),
                        _t14_log(f'[+] 已连接 {user}@{host}:{port}, 默认目录 {pwd}')
                    ))
                except Exception as e:
                    err_msg = str(e)
                    root.after(0, lambda: (
                        t14_status_var.set('● 连接失败'),
                        messagebox.showerror('SSH 连接失败', err_msg),
                        _t14_log(f'[!] 连接失败: {err_msg}')
                    ))

            threading.Thread(target=_runner, daemon=True).start()
        except Exception as _e_all:
            # 终极兜底 — 任何在 _t14_connect 主线程发生的异常
            import traceback
            traceback.print_exc()
            root.after(0, lambda: (
                t14_status_var.set('● 错误'),
                messagebox.showerror('内部错误', f'连接函数异常:\n{_e_all}'),
                _t14_log(f'[!!] 内部错误: {_e_all}')
            ))

    def _t14_disconnect():
        try:
            if t14_sftp[0]:
                t14_sftp[0].close()
        except Exception:
            pass
        try:
            if t14_client[0]:
                t14_client[0].close()
        except Exception:
            pass
        t14_sftp[0] = None
        t14_client[0] = None
        t14_status_var.set('● 未连接')
        t14_connect_btn.configure(state='normal')
        t14_disconnect_btn.configure(state='disabled')
        t14_remote_tree.delete(*t14_remote_tree.get_children())
        _t14_log('[-] 已断开连接')

    def _t14_ssh_exec(cmd, timeout=10):
        """在线程里跑远程命令, 返回 (stdout, stderr, rc)"""
        if not t14_client[0]:
            return ('', '未连接', -1)
        try:
            si, so, se = t14_client[0].exec_command(cmd, timeout=timeout)
            out = so.read().decode('utf-8', 'replace')
            err = se.read().decode('utf-8', 'replace')
            rc = so.channel.recv_exit_status()
            return (out, err, rc)
        except Exception as e:
            return ('', str(e), -1)

    t14_connect_btn = ttk.Button(t14_conn, text='[连接]', style='Accent.TButton',
                                   command=_t14_connect)
    t14_connect_btn.grid(row=0, column=15, padx=(4, 4), pady=6)
    t14_disconnect_btn = ttk.Button(t14_conn, text='[断开]', style='Small.TButton',
                                      command=_t14_disconnect)
    t14_disconnect_btn.grid(row=0, column=16, padx=(4, 4), pady=6)
    t14_disconnect_btn.configure(state='disabled')

    # ═══════════════════════════════════════════════════════════════
    # SSH 账号库 — 保存 / 管理 / 一键填入
    # 存储: runtime/.ssh_accounts.json, 密码用 base64 简单编码 (非加密, 仅防一眼看到)
    # ═══════════════════════════════════════════════════════════════
    import base64 as _b64
    import json as _json
    _T14_ACCOUNTS_FILE = os.path.join(_PROJECT_ROOT, 'runtime', '.ssh_accounts.json')

    def _t14_load_accounts():
        try:
            if os.path.isfile(_T14_ACCOUNTS_FILE):
                with open(_T14_ACCOUNTS_FILE, 'r', encoding='utf-8') as f:
                    data = _json.load(f)
                if isinstance(data, list):
                    return data
        except Exception:
            pass
        return []

    def _t14_save_accounts(accounts):
        try:
            os.makedirs(os.path.dirname(_T14_ACCOUNTS_FILE), exist_ok=True)
            with open(_T14_ACCOUNTS_FILE, 'w', encoding='utf-8') as f:
                _json.dump(accounts, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            messagebox.showerror('保存失败', str(e))
            return False

    def _t14_refresh_account_combo():
        """把已保存账号的用户名列表同步到下拉框"""
        accts = _t14_load_accounts()
        # 形如 "user@host:port"
        labels = [f"{a.get('user','')}@{a.get('host','')}:{a.get('port','22')}" for a in accts]
        try:
            t14_user_combo['values'] = labels
        except tk.TclError:
            pass
        return accts, labels

    def _t14_fill_from_account(label):
        accts = _t14_load_accounts()
        for a in accts:
            if f"{a.get('user','')}@{a.get('host','')}:{a.get('port','22')}" == label:
                t14_host.set(a.get('host', ''))
                t14_port.set(str(a.get('port', '22')))
                t14_user.set(a.get('user', ''))
                pwd = a.get('pwd', '')
                try:
                    pwd = _b64.b64decode(pwd.encode('utf-8')).decode('utf-8')
                except Exception:
                    pass
                t14_pass.set(pwd)
                return

    t14_user_combo.bind('<<ComboboxSelected>>',
                         lambda e: _t14_fill_from_account(t14_user_combo.get()))

    def _t14_save_current_account():
        """把当前主机/端口/用户名/密码保存为账号"""
        host = t14_host.get().strip()
        user = t14_user.get().strip()
        port = t14_port.get().strip() or '22'
        pwd = t14_pass.get()
        if not host or not user:
            messagebox.showwarning('提示', '请先填写主机和用户名')
            return
        if not pwd:
            if not messagebox.askyesno('提示', '密码为空, 仍要保存吗? (下次需要手输)'):
                return
        accts = _t14_load_accounts()
        # 按 host+user+port 去重
        for i, a in enumerate(accts):
            if (a.get('host') == host and a.get('user') == user
                    and str(a.get('port', '22')) == str(port)):
                accts[i] = {'host': host, 'port': port, 'user': user,
                            'pwd': _b64.b64encode(pwd.encode('utf-8')).decode('utf-8')}
                if _t14_save_accounts(accts):
                    _t14_refresh_account_combo()
                    t14_status_var.set(f'● 已更新账号: {user}@{host}:{port}')
                return
        # 新增
        accts.append({'host': host, 'port': port, 'user': user,
                      'pwd': _b64.b64encode(pwd.encode('utf-8')).decode('utf-8')})
        if _t14_save_accounts(accts):
            _t14_refresh_account_combo()
            t14_status_var.set(f'● 已保存账号: {user}@{host}:{port}')

    def _t14_manage_accounts():
        """弹账号管理对话框: 列表 / 删除 / 双击填入"""
        win = tk.Toplevel(root)
        win.title('SSH 账号管理')
        win.geometry('600x380')
        win.transient(root)
        win.grab_set()
        win.configure(bg=C['bg'])
        ttk.Label(win, text='已保存的 SSH 账号 (双击填入 / 选中后点删除)',
                  font=(F, 10, 'bold'), foreground=C['sub'],
                  background=C['bg']).pack(pady=(10, 4))
        cols = ('user', 'host', 'port', 'pwd')
        tree = ttk.Treeview(win, columns=cols, show='headings', height=10)
        tree.heading('user', text='用户名')
        tree.heading('host', text='主机')
        tree.heading('port', text='端口')
        tree.heading('pwd', text='密码')
        tree.column('user', width=120, anchor='w')
        tree.column('host', width=200, anchor='w')
        tree.column('port', width=60, anchor='e')
        tree.column('pwd', width=140, anchor='w')
        tree.pack(fill='both', expand=True, padx=14, pady=4)
        sb = ttk.Scrollbar(tree, orient='vertical', command=tree.yview)
        sb.pack(side='right', fill='y')

        def _reload():
            tree.delete(*tree.get_children())
            for a in _t14_load_accounts():
                pwd_disp = ''
                try:
                    pwd_disp = _b64.b64decode(a.get('pwd', '').encode('utf-8')).decode('utf-8')
                except Exception:
                    pwd_disp = a.get('pwd', '')
                pwd_disp = '•' * len(pwd_disp) if pwd_disp else '(空)'
                tree.insert('', 'end', iid=f"{a.get('host','')}|{a.get('user','')}|{a.get('port','22')}",
                            values=(a.get('user', ''), a.get('host', ''),
                                    a.get('port', '22'), pwd_disp))
        _reload()

        def _on_double(event):
            sel = tree.selection()
            if not sel:
                return
            iid = sel[0]
            parts = iid.split('|')
            if len(parts) >= 3:
                label = f"{parts[1]}@{parts[0]}:{parts[2]}"
                _t14_fill_from_account(label)
                t14_status_var.set(f'● 已填入账号: {label}')
                win.destroy()
        tree.bind('<Double-Button-1>', _on_double)

        bf = ttk.Frame(win, style='TFrame')
        bf.pack(fill='x', padx=14, pady=(4, 10))
        def _delete():
            sel = tree.selection()
            if not sel:
                return
            if not messagebox.askyesno('确认', f'删除选中的 {len(sel)} 个账号?'):
                return
            accts = _t14_load_accounts()
            for iid in sel:
                parts = iid.split('|')
                if len(parts) >= 3:
                    accts = [a for a in accts
                             if not (a.get('host') == parts[0]
                                     and a.get('user') == parts[1]
                                     and str(a.get('port', '22')) == parts[2])]
            if _t14_save_accounts(accts):
                _t14_refresh_account_combo()
                _reload()
                t14_status_var.set('● 已删除账号')
        ttk.Button(bf, text='🗑 删除选中', style='Small.TButton',
                   command=_delete).pack(side='left', padx=2)
        ttk.Button(bf, text='✏ 查看明文密码', style='Small.TButton',
                   command=lambda: (
                       _show_passwords(tree) if tree.selection() else None
                   )).pack(side='left', padx=2)
        ttk.Button(bf, text='关闭', style='Small.TButton',
                   command=win.destroy).pack(side='right', padx=2)

        def _show_passwords(tr):
            sel = tr.selection()
            if not sel:
                return
            iid = sel[0]
            parts = iid.split('|')
            label = f"{parts[1]}@{parts[0]}:{parts[2]}"
            for a in _t14_load_accounts():
                if (f"{a.get('user','')}@{a.get('host','')}:{a.get('port','22')}" == label):
                    try:
                        pwd = _b64.b64decode(a.get('pwd', '').encode('utf-8')).decode('utf-8')
                    except Exception:
                        pwd = a.get('pwd', '')
                    messagebox.showinfo(label, f'密码: {pwd if pwd else "(空)"}')
                    return

    # 把两个新按钮插在 [选私钥文件] 之后, [连接] 之前 (column 15 是 [连接], 这里把后面所有 column +5)
    t14_save_acct_btn = ttk.Button(t14_conn, text='💾 保存账号', style='Small.TButton',
                                     command=_t14_save_current_account)
    t14_save_acct_btn.grid(row=0, column=11, padx=(4, 4), pady=6)
    ttk.Button(t14_conn, text='📚 账号库', style='Small.TButton',
               command=_t14_manage_accounts).grid(row=0, column=12, padx=(4, 4), pady=6)
    # 启动时同步账号列表到下拉框
    _t14_refresh_account_combo()

    t14_tip_lbl = ttk.Label(t14_conn, text='💡 拖拽文件到对侧即可上传/下载',
                             foreground=C['sub'], font=(F, 9))
    t14_tip_lbl.grid(row=0, column=14, padx=(8, 4), pady=6, sticky='w')

    # ── 模式切换: 📁 SFTP 文件管理 | 🖥 SSH 终端 ──
    t14_mode = tk.StringVar(value='sftp')
    ttk.Separator(t14_conn, orient='vertical').grid(
        row=0, column=17, sticky='ns', padx=4, pady=4)
    ttk.Label(t14_conn, text='模式:', font=(F, 9, 'bold')
              ).grid(row=0, column=18, padx=(4, 2), pady=6, sticky='e')
    t14_mode_sftp_btn = ttk.Button(t14_conn, text='📁 SFTP', width=10,
                                    style='Accent.TButton',
                                    command=lambda: _t14_switch_mode('sftp'))
    t14_mode_sftp_btn.grid(row=0, column=19, padx=(4, 4), pady=6)
    t14_mode_term_btn = ttk.Button(t14_conn, text='🖥 终端', width=10,
                                    style='Normal.TButton',
                                    command=lambda: _t14_switch_mode('term'))
    t14_mode_term_btn.grid(row=0, column=20, padx=(4, 4), pady=6)

    if not _HAS_PARAMIKO:
        ttk.Label(t14_conn, text='⚠ 未找到 paramiko, 请安装',
                  foreground='red', font=(F, 9, 'bold')).grid(
            row=0, column=21, padx=12, pady=6)

    # ── 当前路径栏 ──
    t14_path_bar = ttk.Frame(t14, style='TFrame')
    t14_path_bar.grid(row=1, column=0, sticky='ew', padx=12, pady=4)
    t14_path_bar.grid_columnconfigure(1, weight=1)
    t14_path_bar.grid_columnconfigure(8, weight=1)

    ttk.Label(t14_path_bar, text='本地:', font=(F, 9, 'bold'),
              foreground=C['blue']).grid(row=0, column=0, padx=(0, 6), pady=2)
    t14_local_path_var = tk.StringVar(value=os.getcwd())
    t14_local_path_entry = ttk.Entry(t14_path_bar, textvariable=t14_local_path_var,
                                       font=(F, 10))
    t14_local_path_entry.grid(row=0, column=1, sticky='ew', padx=2)

    def _t14_goto_local(*_):
        p = t14_local_path_var.get().strip()
        if p and os.path.isdir(p):
            _t14_list_local(p)
        else:
            messagebox.showerror('错误', f'目录不存在: {p}')

    ttk.Button(t14_path_bar, text='[刷新]', style='Small.TButton',
               command=lambda: _t14_list_local(t14_local_path_var.get())).grid(row=0, column=2, padx=2)
    ttk.Button(t14_path_bar, text='[选文件夹]', style='Small.TButton',
               command=lambda: (lambda p: (t14_local_path_var.set(p), _t14_list_local(p))) if (p := filedialog.askdirectory()) else None)        .grid(row=0, column=3, padx=2)
    ttk.Button(t14_path_bar, text='[删除]', style='Small.TButton',
               command=lambda: _t14_delete()).grid(row=0, column=4, padx=(8, 2))
    ttk.Button(t14_path_bar, text='[重命名]', style='Small.TButton',
               command=lambda: _t14_rename()).grid(row=0, column=5, padx=2)
    ttk.Button(t14_path_bar, text='[新建目录]', style='Small.TButton',
               command=lambda: _t14_mkdir()).grid(row=0, column=6, padx=2)

    ttk.Label(t14_path_bar, text='远程:', font=(F, 9, 'bold'),
              foreground=C['blue']).grid(row=0, column=7, padx=(16, 6), pady=2, sticky='e')
    t14_remote_path_var = tk.StringVar(value='')
    t14_remote_path_entry = ttk.Entry(t14_path_bar, textvariable=t14_remote_path_var,
                                       font=(F, 10))
    t14_remote_path_entry.grid(row=0, column=8, sticky='ew', padx=2)
    t14_remote_path_entry.bind('<Return>', lambda e: _t14_list_remote(t14_remote_path_var.get()))

    ttk.Button(t14_path_bar, text='[刷新]', style='Small.TButton',
               command=lambda: _t14_list_remote(t14_remote_path_var.get())).grid(row=0, column=9, padx=2)

    # ── 主区: 工具栏 + 左右分栏 (本地 + 远程 Treeview) ──
    t14_main = ttk.Frame(t14, style='TFrame')
    t14_main.grid(row=2, column=0, sticky='nsew', padx=12, pady=4)
    t14_main.grid_columnconfigure(0, weight=1)
    t14_main.grid_columnconfigure(1, weight=1)
    t14_main.grid_rowconfigure(0, weight=0)  # 工具栏
    t14_main.grid_rowconfigure(1, weight=1)  # 文件面板

    # 工具栏 (水平排列) — [删除]/[重命名]/[新建目录] 已移到路径栏的 [选文件夹] 后面;
    # 拖拽提示已移到连接栏 "未连接" 后面
    t14_toolbar = ttk.Frame(t14_main, style='TFrame')
    t14_toolbar.grid(row=0, column=0, columnspan=2, sticky='ew', padx=2, pady=(0, 6))

    def _make_pane(parent, title, col):
        frame = ttk.LabelFrame(parent, text=title, style='Card.TLabelframe')
        frame.grid(row=1, column=col, sticky='nsew',
                   padx=(0, 4) if col == 0 else (4, 0), pady=2)
        frame.grid_rowconfigure(0, weight=1)
        frame.grid_columnconfigure(0, weight=1)
        cols = ('name', 'size', 'mtime', 'perm')
        tree = ttk.Treeview(frame, columns=cols, show='headings', selectmode='extended')
        tree.heading('name', text='名称')
        tree.heading('size', text='大小')
        tree.heading('mtime', text='修改时间')
        tree.heading('perm', text='权限')
        tree.column('name', width=220, minwidth=100, stretch=True, anchor='w')
        tree.column('size', width=70,  minwidth=50,  stretch=False, anchor='e')
        tree.column('mtime', width=130, minwidth=80,  stretch=False, anchor='w')
        tree.column('perm', width=100, minwidth=70,  stretch=False, anchor='w')
        tree.grid(row=0, column=0, sticky='nsew')
        sb = ttk.Scrollbar(frame, orient='vertical', command=tree.yview)
        sb.grid(row=0, column=1, sticky='ns')
        tree.configure(yscrollcommand=sb.set)
        return tree

    t14_local_tree = _make_pane(t14_main, '本地文件', 0)
    t14_remote_tree = _make_pane(t14_main, '远程文件', 1)

    # ── 拖拽上传/下载 (左↔右 两个 Treeview 之间) ──
    # 实现: 在源 tree 上 Button-1 按下记录起点, B1-Motion 移动时标记拖动中,
    #       鼠标松手时 (无论松手在哪个 widget) 根据 event.widget / 坐标
    #       判断是否真的拖到了对侧 tree, 是则把对侧同名行选中, 走 _t14_upload/_t14_download.
    # 注: 用 bind_all 监听 ButtonRelease-1, 不再绑到 tree 自己, 这样鼠标在中间空白
    #     区域松手也能正确识别. _t14_drag_origin_check 绑到两个 tree 上记录源.
    _t14_drag_state = {'src': None, 'active': False, 'x0': 0, 'y0': 0}

    def _t14_drag_origin_check(event, src_tree):
        """按下时记录起点 (但不立即进入拖动状态)"""
        _t14_drag_state['src'] = src_tree
        _t14_drag_state['active'] = False
        _t14_drag_state['x0'] = event.x_root
        _t14_drag_state['y0'] = event.y_root

    def _t14_drag_motion(event):
        """鼠标移动时, 距离起点 > 5 px 才视为"开始拖动" (避免和点击冲突)"""
        if _t14_drag_state['src'] is None:
            return
        dx = abs(event.x_root - _t14_drag_state['x0'])
        dy = abs(event.y_root - _t14_drag_state['y0'])
        if dx > 5 or dy > 5:
            _t14_drag_state['active'] = True
            # 高亮目标 (对侧)
            src = _t14_drag_state['src']
            tgt = t14_remote_tree if src is t14_local_tree else t14_local_tree
            try:
                tgt.configure(style='DragTarget.Treeview')
                tgt.focus_set()
            except tk.TclError:
                pass

    def _t14_drag_release(event):
        """全局 ButtonRelease-1 — 根据鼠标真正所在的 widget 判断是否拖到了对侧.
        松手后直接按源侧选中构造 (name, path, is_dir) 任务列表传给 upload/download,
        不再在目标侧找同名行 (目标侧文件不一定存在).
        """
        src = _t14_drag_state.get('src')
        active = _t14_drag_state.get('active', False)
        # 恢复样式
        for tr in (t14_local_tree, t14_remote_tree):
            try:
                tr.configure(style='Treeview')
            except tk.TclError:
                pass
        if not active or src is None:
            _t14_drag_state['src'] = None
            _t14_drag_state['active'] = False
            return
        # 用鼠标坐标定位真正所在的 tree (避免 event.widget 在拖出 tree 后还停在源)
        try:
            tgt = event.widget.winfo_containing(event.x_root, event.y_root)
        except Exception:
            tgt = event.widget
        # tgt 可能是 tree 的内嵌部件 (scrollbar/heading), 一路向上找
        while tgt is not None and tgt not in (t14_local_tree, t14_remote_tree):
            tgt = getattr(tgt, 'master', None)
        _t14_drag_state['src'] = None
        _t14_drag_state['active'] = False
        if tgt is None or tgt is src:
            return  # 没有真正拖到对侧
        # 收集源侧已选中的项 (排除 ..), 构造任务列表
        sel = src.selection()
        if not sel:
            return
        if src is t14_local_tree and tgt is t14_remote_tree:
            # 本地 → 远端 = 上传
            base = t14_local_path_var.get()
            tasks = []
            for s in sel:
                vals = src.item(s)['values']
                name = vals[0] if vals else ''
                if not name or name == '..':
                    continue
                is_dir = 'dir' in src.item(s)['tags']
                local = os.path.join(base, name)
                tasks.append((name, local, is_dir))
            if not tasks:
                root.after(0, _t14_log, '[!] 未选中有效文件, 取消传输')
                return
            root.after(0, _t14_log,
                       f'[拖拽] 上传 {len(tasks)} 个文件到远端 '
                       f'{t14_remote_path_var.get()}')
            _t14_upload(tasks)
        elif src is t14_remote_tree and tgt is t14_local_tree:
            # 远端 → 本地 = 下载
            rdir = t14_remote_path_var.get().rstrip('/')
            tasks = []
            for s in sel:
                vals = src.item(s)['values']
                name = vals[0] if vals else ''
                if not name or name == '..':
                    continue
                is_dir = 'dir' in src.item(s)['tags']
                remote = rdir + '/' + name
                tasks.append((name, remote, is_dir))
            if not tasks:
                root.after(0, _t14_log, '[!] 未选中有效文件, 取消传输')
                return
            root.after(0, _t14_log,
                       f'[拖拽] 下载 {len(tasks)} 个文件到本地 '
                       f'{t14_local_path_var.get()}')
            _t14_download(tasks)

    t14_local_tree.bind('<ButtonPress-1>',
                         lambda e: _t14_drag_origin_check(e, t14_local_tree))
    t14_remote_tree.bind('<ButtonPress-1>',
                          lambda e: _t14_drag_origin_check(e, t14_remote_tree))
    t14_local_tree.bind('<B1-Motion>', _t14_drag_motion)
    t14_remote_tree.bind('<B1-Motion>', _t14_drag_motion)
    # 全局监听松手: 即使鼠标在 panel 间的空白处松手, 也能定位真正所在的 widget
    root.bind_all('<ButtonRelease-1>', _t14_drag_release, add='+')

    # 注册高亮样式 (在主样式区)
    style = ttk.Style()
    try:
        style.configure('DragTarget.Treeview', background='#1f6feb',
                        fieldbackground='#1f6feb', foreground='white')
    except tk.TclError:
        pass

    # 本地列表
    def _t14_list_local(path):
        path = os.path.abspath(path)
        t14_local_path_var.set(path)
        t14_local_tree.delete(*t14_local_tree.get_children())
        # .. 返回上级
        if os.path.dirname(path) != path:
            t14_local_tree.insert('', 'end', values=('..', '', '', 'dir'),
                                    tags=('dir',))
        try:
            for name in sorted(os.listdir(path)):
                fp = os.path.join(path, name)
                try:
                    st = os.stat(fp)
                    if os.path.isdir(fp):
                        t14_local_tree.insert('', 'end', values=(
                            name, '', datetime.datetime.fromtimestamp(st.st_mtime).strftime('%Y-%m-%d %H:%M'), 'dir'),
                            tags=('dir',))
                    else:
                        t14_local_tree.insert('', 'end', values=(
                            name, _fmt_size(st.st_size),
                            datetime.datetime.fromtimestamp(st.st_mtime).strftime('%Y-%m-%d %H:%M'),
                            oct(st.st_mode & 0o777)), tags=('file',))
                except Exception:
                    t14_local_tree.insert('', 'end', values=(name, '?', '', '?'), tags=('file',))
        except Exception as e:
            messagebox.showerror('列出本地目录失败', str(e))

    def _fmt_size(n):
        for u in ('B', 'K', 'M', 'G', 'T'):
            if n < 1024:
                return f'{n:.0f}{u}' if u == 'B' else f'{n:.1f}{u}'
            n /= 1024
        return f'{n:.1f}P'

    # 远程列表
    def _t14_list_remote(path):
        if not t14_sftp[0]:
            messagebox.showwarning('提示', '请先连接 SSH')
            return
        if not path:
            return
        try:
            attrs = t14_sftp[0].listdir_attr(path)
        except Exception as e:
            messagebox.showerror('列出远程目录失败', f'{path}: {e}')
            return
        t14_remote_path_var.set(path)
        t14_remote_cwd[0] = path
        t14_remote_tree.delete(*t14_remote_tree.get_children())
        # .. 返回上级
        if path not in ('/', ''):
            parent = path.rstrip('/').rsplit('/', 1)[0] or '/'
            t14_remote_tree.insert('', 'end', values=('..', '', '', 'dir'), tags=('dir',))
        for a in sorted(attrs, key=lambda x: (not _is_dir_attr(x), x.filename)):
            ttype = 'dir' if _is_dir_attr(a) else 'file'
            t14_remote_tree.insert('', 'end', values=(
                a.filename,
                '' if ttype == 'dir' else _fmt_size(a.st_size or 0),
                datetime.datetime.fromtimestamp(a.st_mtime or 0).strftime('%Y-%m-%d %H:%M') if a.st_mtime else '',
                _fmt_perm(a.st_mode) if a.st_mode is not None else '',
            ), tags=(ttype,))

    def _is_dir_attr(a):
        try:
            import stat
            return stat.S_ISDIR(a.st_mode)
        except Exception:
            return False

    def _fmt_perm(mode):
        try:
            import stat
            return stat.filemode(mode)
        except Exception:
            return oct(mode & 0o777) if mode else ''

    # 双击: 进入目录
    def _t14_local_double(event):
        sel = t14_local_tree.selection()
        if not sel:
            return
        item = t14_local_tree.item(sel[0])
        name = item['values'][0]
        if name == '..':
            _t14_list_local(os.path.dirname(t14_local_path_var.get()))
        elif 'dir' in item['tags']:
            _t14_list_local(os.path.join(t14_local_path_var.get(), name))
        else:
            _t14_view_file('local')

    def _t14_remote_double(event):
        sel = t14_remote_tree.selection()
        if not sel:
            return
        item = t14_remote_tree.item(sel[0])
        name = item['values'][0]
        if name == '..':
            cur = t14_remote_path_var.get()
            parent = cur.rstrip('/').rsplit('/', 1)[0] or '/'
            _t14_list_remote(parent)
        elif 'dir' in item['tags']:
            cur = t14_remote_path_var.get()
            new = cur.rstrip('/') + '/' + name
            _t14_list_remote(new)
        else:
            _t14_view_file('remote')

    t14_local_tree.bind('<Double-Button-1>', _t14_local_double)
    t14_remote_tree.bind('<Double-Button-1>', _t14_remote_double)

    # 上传
    def _t14_upload(tasks=None):
        """tasks 为 None 时用 t14_local_tree 当前选中;
        tasks 为 list[(name, local_path, is_dir)] 时按指定任务传.
        """
        if tasks is None:
            sel = t14_local_tree.selection()
            if not sel:
                messagebox.showinfo('提示', '请先在左侧选择要上传的文件/目录')
                return
            tasks = []
            for s in sel:
                vals = t14_local_tree.item(s)['values']
                name = vals[0] if vals else ''
                if not name or name == '..':
                    continue
                is_dir = 'dir' in t14_local_tree.item(s)['tags']
                local = os.path.join(t14_local_path_var.get(), name)
                tasks.append((name, local, is_dir))
        if not tasks:
            return
        if not t14_sftp[0]:
            messagebox.showwarning('提示', '请先连接 SSH')
            return
        rdir = t14_remote_path_var.get()
        if not rdir:
            messagebox.showwarning('提示', '请先在右侧选择远程目录')
            return

        def _runner():
            try:
                for name, local, is_dir in tasks:
                    remote = rdir.rstrip('/') + '/' + name
                    if is_dir:
                        _sftp_upload_dir(local, remote, _t14_log)
                    else:
                        root.after(0, _t14_log, f'↑ 上传 {local} → {remote}')
                        t14_sftp[0].put(local, remote)
                root.after(0, lambda: (
                    _t14_log('[+] 上传完成'),
                    _t14_list_remote(rdir)
                ))
            except Exception as e:
                root.after(0, lambda: messagebox.showerror('上传失败', str(e)))

        threading.Thread(target=_runner, daemon=True).start()

    def _sftp_upload_dir(local, remote, log_cb):
        """递归上传目录"""
        import stat
        try:
            t14_sftp[0].mkdir(remote)
        except OSError:
            pass
        for name in os.listdir(local):
            lp = os.path.join(local, name)
            rp = remote.rstrip('/') + '/' + name
            if os.path.isdir(lp):
                _sftp_upload_dir(lp, rp, log_cb)
            else:
                root.after(0, log_cb, f'↑ {lp} → {rp}')
                t14_sftp[0].put(lp, rp)

    # 下载
    def _t14_download(tasks=None):
        """tasks 为 None 时用 t14_remote_tree 当前选中;
        tasks 为 list[(name, remote_path, is_dir)] 时按指定任务传.
        """
        if tasks is None:
            sel = t14_remote_tree.selection()
            if not sel:
                messagebox.showinfo('提示', '请先在右侧选择要下载的文件/目录')
                return
            tasks = []
            for s in sel:
                vals = t14_remote_tree.item(s)['values']
                name = vals[0] if vals else ''
                if not name or name == '..':
                    continue
                is_dir = 'dir' in t14_remote_tree.item(s)['tags']
                remote = t14_remote_path_var.get().rstrip('/') + '/' + name
                tasks.append((name, remote, is_dir))
        if not tasks:
            return
        if not t14_sftp[0]:
            messagebox.showwarning('提示', '请先连接 SSH')
            return
        ldir = t14_local_path_var.get()
        if not ldir:
            messagebox.showwarning('提示', '请先在左侧选择本地目录')
            return

        def _runner():
            try:
                for name, remote, is_dir in tasks:
                    local = os.path.join(ldir, name)
                    if is_dir:
                        _sftp_download_dir(remote, local, _t14_log)
                    else:
                        root.after(0, _t14_log, f'↓ 下载 {remote} → {local}')
                        t14_sftp[0].get(remote, local)
                root.after(0, lambda: (
                    _t14_log('[+] 下载完成'),
                    _t14_list_local(ldir)
                ))
            except Exception as e:
                root.after(0, lambda: messagebox.showerror('下载失败', str(e)))

        threading.Thread(target=_runner, daemon=True).start()

    def _sftp_download_dir(remote, local, log_cb):
        import stat
        os.makedirs(local, exist_ok=True)
        for attr in t14_sftp[0].listdir_attr(remote):
            rp = remote.rstrip('/') + '/' + attr.filename
            lp = os.path.join(local, attr.filename)
            if stat.S_ISDIR(attr.st_mode):
                _sftp_download_dir(rp, lp, log_cb)
            else:
                root.after(0, log_cb, f'↓ {rp} → {lp}')
                t14_sftp[0].get(rp, lp)

    # 删除
    def _t14_delete():
        for tree, side, get_path in (
            (t14_local_tree, 'local', lambda: t14_local_path_var.get()),
            (t14_remote_tree, 'remote', lambda: t14_remote_path_var.get()),
        ):
            sel = tree.selection()
            if not sel:
                continue
            if not messagebox.askyesno('确认', f'确定删除选中的 {len(sel)} 项 ({side})? 此操作不可恢复!'):
                continue
            base = get_path()
            for s in sel:
                name = tree.item(s)['values'][0]
                if name == '..':
                    continue
                full = base.rstrip('/\\') + ('/' if side == 'remote' else os.sep) + name
                try:
                    if side == 'local':
                        if os.path.isdir(full):
                            shutil.rmtree(full)
                        else:
                            os.remove(full)
                    else:
                        # 远端: 用 stat 判断是文件还是目录, 分别走 remove / rmtree
                        import stat as _stat
                        try:
                            attr = t14_sftp[0].stat(full)
                        except Exception:
                            # stat 失败: 退化到 listdir_attr (文件会抛错, 改用 remove 试试)
                            try:
                                t14_sftp[0].remove(full)
                            except Exception as e:
                                messagebox.showerror('删除失败', f'{full}: {e}')
                            continue
                        if _stat.S_ISDIR(attr.st_mode):
                            _t14_sftp_rmtree(full)
                        else:
                            t14_sftp[0].remove(full)
                except Exception as e:
                    messagebox.showerror('删除失败', f'{full}: {e}')
            if side == 'local':
                _t14_list_local(base)
            else:
                _t14_list_remote(base)

    def _t14_sftp_rmtree(path):
        import stat
        for attr in t14_sftp[0].listdir_attr(path):
            p = path.rstrip('/') + '/' + attr.filename
            if stat.S_ISDIR(attr.st_mode):
                _t14_sftp_rmtree(p)
            else:
                t14_sftp[0].remove(p)
        t14_sftp[0].rmdir(path)

    # 重命名
    def _t14_rename():
        for tree, base in ((t14_local_tree, t14_local_path_var.get()),
                            (t14_remote_tree, t14_remote_path_var.get())):
            sel = tree.selection()
            if not sel:
                continue
            old = tree.item(sel[0])['values'][0]
            if old == '..':
                continue
            new = tk.simpledialog.askstring('重命名', f'将 "{old}" 重命名为:', initialvalue=old)
            if not new or new == old:
                continue
            old_full = base.rstrip('/\\') + ('/' if base.startswith('/') else os.sep) + old
            new_full = base.rstrip('/\\') + ('/' if base.startswith('/') else os.sep) + new
            try:
                if tree is t14_local_tree:
                    os.rename(old_full, new_full)
                    _t14_list_local(base)
                else:
                    t14_sftp[0].rename(old_full, new_full)
                    _t14_list_remote(base)
                _t14_log(f'[↻] {old} → {new}')
            except Exception as e:
                messagebox.showerror('重命名失败', str(e))

    # 新建目录
    def _t14_mkdir():
        for tree, base, side in ((t14_local_tree, t14_local_path_var.get(), 'local'),
                                   (t14_remote_tree, t14_remote_path_var.get(), 'remote')):
            name = tk.simpledialog.askstring('新建目录', f'在 {side} 当前目录下新建目录名:')
            if not name:
                continue
            try:
                if side == 'local':
                    os.makedirs(os.path.join(base, name), exist_ok=False)
                    _t14_list_local(base)
                else:
                    if not t14_sftp[0]:
                        messagebox.showwarning('提示', '请先连接 SSH')
                        continue
                    t14_sftp[0].mkdir(base.rstrip('/') + '/' + name)
                    _t14_list_remote(base)
                _t14_log(f'[+] 新建目录 {name}')
            except Exception as e:
                messagebox.showerror('新建目录失败', str(e))

    # 双击文件 → 弹出编辑器 (本地/远程)
    t14_editor_win = [None]
    t14_editor_text = [None]
    t14_editor_remote_path = [None]
    t14_editor_dirty = [False]
    t14_editor_encoding = [None]

    def _t14_view_file(side):
        if side == 'local':
            sel = t14_local_tree.selection()
            if not sel:
                return
            name = t14_local_tree.item(sel[0])['values'][0]
            if name == '..' or 'dir' in t14_local_tree.item(sel[0])['tags']:
                return
            full = os.path.join(t14_local_path_var.get(), name)
            _t14_open_editor(full, is_remote=False, display_name=name)
        else:
            sel = t14_remote_tree.selection()
            if not sel:
                return
            name = t14_remote_tree.item(sel[0])['values'][0]
            if name == '..' or 'dir' in t14_remote_tree.item(sel[0])['tags']:
                return
            full = t14_remote_path_var.get().rstrip('/') + '/' + name
            _t14_open_editor(full, is_remote=True, display_name=name)

    def _t14_open_editor(full, is_remote, display_name):
        # 读取文件 (后台线程, 大文件不卡 UI)
        def _reader():
            try:
                if is_remote:
                    if not t14_sftp[0]:
                        root.after(0, lambda: messagebox.showerror('错误', '未连接 SSH'))
                        return
                    with t14_sftp[0].open(full, 'rb') as f:
                        data = f.read()
                else:
                    with open(full, 'rb') as f:
                        data = f.read()
                # 尝试用 utf-8 解码, 失败回退 latin-1
                enc = 'utf-8'
                try:
                    text = data.decode('utf-8')
                except UnicodeDecodeError:
                    enc = 'latin-1'
                    text = data.decode('latin-1', errors='replace')
                root.after(0, lambda: _t14_show_editor(full, is_remote, display_name, text, enc))
            except Exception as e:
                root.after(0, lambda: messagebox.showerror('打开失败', f'{full}: {e}'))

        threading.Thread(target=_reader, daemon=True).start()

    def _t14_show_editor(full, is_remote, display_name, text, enc):
        if t14_editor_win[0] and t14_editor_win[0].winfo_exists():
            t14_editor_win[0].destroy()
        win = tk.Toplevel(root)
        win.title(f'{"远程" if is_remote else "本地"} - {display_name}')
        win.geometry('900x600')
        win.configure(bg=C['bg'])

        ttk.Label(win, text=f'[{"远程" if is_remote else "本地"}]  {full}  (编码: {enc})',
                  font=(F, 9), foreground=C['sub']).pack(anchor='w', padx=10, pady=(8, 0))

        text_w = tk.Text(win, wrap='none', font=(M, 10),
                          bg='#fafbfc', relief='flat',
                          highlightthickness=1, highlightbackground=C['bd'])
        text_w.pack(fill='both', expand=True, padx=10, pady=8)

        # 滚动条
        ysb = ttk.Scrollbar(text_w, orient='vertical', command=text_w.yview)
        ysb.pack(side='right', fill='y')
        xsb = ttk.Scrollbar(text_w, orient='horizontal', command=text_w.xview)
        xsb.pack(side='bottom', fill='x')
        text_w.configure(yscrollcommand=ysb.set, xscrollcommand=xsb.set)

        text_w.insert('1.0', text)
        t14_editor_text[0] = text_w
        t14_editor_remote_path[0] = full if is_remote else None
        t14_editor_win[0] = win
        t14_editor_encoding[0] = enc

        def _on_change(event=None):
            t14_editor_dirty[0] = True
        text_w.bind('<<Modified>>', lambda e: (text_w.edit_modified(False), _on_change()))

        # 底部按钮
        btn = ttk.Frame(win, style='TFrame')
        btn.pack(fill='x', padx=10, pady=(0, 8))
        ttk.Button(btn, text='[保存]', style='Accent.TButton',
                   command=lambda: _t14_save_editor(full, is_remote)).pack(side='left', padx=4)
        ttk.Button(btn, text='[重新加载]', style='Small.TButton',
                   command=lambda: _t14_open_editor(full, is_remote, display_name)).pack(side='left', padx=4)
        ttk.Button(btn, text='关闭', style='Small.TButton',
                   command=win.destroy).pack(side='right', padx=4)

    def _t14_save_editor(full, is_remote):
        text = t14_editor_text[0].get('1.0', 'end-1c')
        data = text.encode(t14_editor_encoding[0] or 'utf-8', errors='replace')

        def _writer():
            try:
                if is_remote:
                    if not t14_sftp[0]:
                        root.after(0, lambda: messagebox.showerror('错误', '未连接 SSH'))
                        return
                    with t14_sftp[0].open(full, 'wb') as f:
                        f.write(data)
                else:
                    with open(full, 'wb') as f:
                        f.write(data)
                t14_editor_dirty[0] = False
                root.after(0, lambda: (
                    _t14_log(f'[💾] 已保存 {full}'),
                    messagebox.showinfo('已保存', f'已保存到:\n{full}')
                ))
            except Exception as e:
                root.after(0, lambda: messagebox.showerror('保存失败', str(e)))

        threading.Thread(target=_writer, daemon=True).start()

    # 启动时列出本地当前目录
    _t14_list_local(t14_local_path_var.get())





    # ══════════════════════════════════════════════════════════════
    # T14 终端模式 — 在 t14 内部加 "SFTP / 终端" 切换,
    #   复用 t14_client[0] SSH 连接, 调 invoke_shell() 拿 channel
    #   支持多 session (ttk.Notebook), ANSI 颜色, Ctrl+C 中断
    #   沿用串口的 hist_lock 终端化 (5000 行上限, 历史只读)
    # ══════════════════════════════════════════════════════════════
    t14_term_sessions = []   # list of dict {frame, text, channel, recv_thread, alive, name}
    t14_term_nb = None       # ttk.Notebook (terminal tabs)

    def _t14_switch_mode(mode):
        """切换 SFTP / 终端 主区显示"""
        t14_mode.set(mode)
        if mode == 'sftp':
            t14_path_bar.grid()
            t14_main.grid()
            t14_term_area.grid_remove()
            t14_mode_sftp_btn.configure(style='Accent.TButton')
            t14_mode_term_btn.configure(style='Normal.TButton')
        else:  # term
            t14_path_bar.grid_remove()
            t14_main.grid_remove()
            t14_term_area.grid()
            t14_mode_sftp_btn.configure(style='Normal.TButton')
            t14_mode_term_btn.configure(style='Accent.TButton')
            # 首次切到终端: 自动尝试建一个 session
            if not t14_term_sessions:
                _t14_new_term_session()

    # ── 终端主区 (默认隐藏) ──
    t14_term_area = ttk.Frame(t14, style='TFrame')
    t14_term_area.grid(row=1, column=0, rowspan=2, sticky='nsew',
                       padx=12, pady=4)
    t14_term_area.grid_rowconfigure(1, weight=1)
    t14_term_area.grid_columnconfigure(0, weight=1)

    # 顶部: session 管理
    t14_term_topbar = ttk.Frame(t14_term_area, style='TFrame')
    t14_term_topbar.grid(row=0, column=0, sticky='ew', padx=4, pady=(4, 6))
    ttk.Button(t14_term_topbar, text='➕ 新会话', style='Accent.TButton',
               command=lambda: _t14_new_term_session()).pack(side='left', padx=4)
    ttk.Button(t14_term_topbar, text='❌ 关闭当前', style='Small.TButton',
               command=lambda: _t14_close_current_term()).pack(side='left', padx=4)
    ttk.Separator(t14_term_topbar, orient='vertical').pack(
        side='left', fill='y', padx=6)
    ttk.Button(t14_term_topbar, text='🗑 清屏 (Ctrl+L)', style='Small.TButton',
               command=lambda: _t14_term_clear_current()).pack(side='left', padx=4)
    ttk.Separator(t14_term_topbar, orient='vertical').pack(
        side='left', fill='y', padx=6)
    ttk.Button(t14_term_topbar, text='⏏ 中断 (Ctrl+C)', style='Small.TButton',
               command=lambda: _t14_term_send_sigint()).pack(side='left', padx=4)
    t14_term_status = tk.StringVar(value='● 未连接')
    ttk.Label(t14_term_topbar, textvariable=t14_term_status,
              font=(F, 9, 'bold'),
              foreground=C['sub']).pack(side='right', padx=8)

    t14_term_nb = ttk.Notebook(t14_term_area)
    t14_term_nb.grid(row=1, column=0, sticky='nsew', padx=4, pady=4)

    # ═══════════════════════════════════════════════════════════════
    # 终端化核心代码 (仿 t10 hist_lock)
    # ═══════════════════════════════════════════════════════════════
    _T14_TERM_MAX_LINES = 5000

    def _t14_term_lock_history(text_widget):
        """打 hist_lock tag, 钳制光标到末行"""
        try:
            cutoff = text_widget.index('end-1c')
            text_widget.tag_add('t14_hist_lock', '1.0', cutoff)
            line_count = int(text_widget.index('end-1c').split('.')[0])
            if line_count > _T14_TERM_MAX_LINES:
                excess = line_count - _T14_TERM_MAX_LINES
                text_widget.delete('1.0', f'{excess + 1}.0')
                text_widget.tag_remove('t14_hist_lock', '1.0', 'end')
                text_widget.tag_add('t14_hist_lock', '1.0',
                                    text_widget.index('end-1c'))
        except tk.TclError:
            pass

    def _t14_term_clamp(text_widget):
        """把光标强制到末行"""
        try:
            insert_idx = text_widget.index('insert')
            if text_widget.tag_prevrange('t14_hist_lock', insert_idx):
                text_widget.mark_set('insert', 'end-1c')
                text_widget.see('insert')
        except tk.TclError:
            pass

    def _t14_term_block_hist(event):
        """拦截对 hist_lock 区域的修改 (保留函数签名以备后用, 当前不拦截任何输入)"""
        # 历史教训: 之前实现是检查光标是否在 t14_hist_lock 区域,
        # 但 hist_lock 范围是 1.0 到 end-1c, 末行光标也在范围内,
        # 导致 _on_keypress 把所有普通字符 (含 BackSpace) 都当成 'break' 拦截,
        # 用户输不进任何字符, BackSpace 也不工作.
        # 现在已改为 _on_keypress 内不再调用此函数, 这里保持函数体可空
        # 以便未来需要在 hist_lock 上做更精细 (按行) 的拦截时复用.
        return None

    # ── ANSI 颜色处理 ──
    _ANSI_COLORS = {
        '30': '#1f2329',  # black
        '31': '#dc2626',  # red
        '32': '#16a34a',  # green
        '33': '#ca8a04',  # yellow
        '34': '#2563eb',  # blue
        '35': '#9333ea',  # magenta
        '36': '#0891b2',  # cyan
        '37': '#e5e7eb',  # white
        '90': '#6b7280',  # bright black
        '91': '#f87171', '92': '#4ade80', '93': '#facc15',
        '94': '#60a5fa', '95': '#c084fc', '96': '#22d3ee',
        '97': '#f9fafb',
    }
    _ANSI_RE = re.compile(r'\x1b\[((?:\d+;?)+)m')

    def _t14_ansi_split(text):
        """把含 ANSI 颜色码的文本切成 (text, color) 段"""
        result = []
        last_end = 0
        cur_attrs = set()
        for m in _ANSI_RE.finditer(text):
            plain = text[last_end:m.start()]
            if plain:
                # 当前 attrs 决定颜色 (取最后一个非 0 的颜色)
                fg = None
                for attr in cur_attrs:
                    if attr in _ANSI_COLORS:
                        fg = _ANSI_COLORS[attr]
                result.append((plain, fg))
            last_end = m.end()
            codes = m.group(1).split(';')
            new_attrs = set()
            i = 0
            while i < len(codes):
                c = codes[i]
                if c == '0' or c == '':
                    new_attrs = set()
                elif c in ('1', '2', '22'):
                    pass  # bold/dim — 忽略
                elif c in _ANSI_COLORS:
                    new_attrs.add(c)
                elif c == '38' and i + 2 < len(codes) and codes[i+1] == '5':
                    # 256-color (忽略扩展, 用默认)
                    i += 2
                i += 1
            cur_attrs = new_attrs
        if last_end < len(text):
            plain = text[last_end:]
            fg = None
            for attr in cur_attrs:
                if attr in _ANSI_COLORS:
                    fg = _ANSI_COLORS[attr]
            result.append((plain, fg))
        return result

    # ── VT100 控制序列解析器 (处理 \b / \r / \x1b[K / \x1b[D / \x1b[H 等) ──
    # 我们不维护真实光标, 直接在 tk Text 上模拟:
    #   \b / \x7f  → 删除光标前一个字符 (move insert back 1c, delete 1c)
    #   \r         → 光标移到当前行行首
    #   \n         → 换行 (insert \n)
    #   \x1b[Nd    → 光标上移 N 行 (不实现, 简单忽略)
    #   \x1b[NB    → 光标下移 N 行
    #   \x1b[NC    → 光标右移 N 列
    #   \x1b[ND    → 光标左移 N 列
    #   \x1b[H    → 光标移到 (0,0)
    #   \x1b[2J   → 清屏
    #   \x1b[K    → 清行 (从光标到行尾, 含 0K / 1K / 2K)
    #   \x1b[?25l/h → 光标显隐 (忽略)
    #   \x1b[Nm   → SGR 颜色 (颜色码由 _t14_ansi_split 处理)
    #   其余 ESC 序列 → 忽略
    _VT_CSI_RE = re.compile(r'\x1b\[([\x30-\x3f]*)([\x20-\x2f]*)([\x40-\x7e])')
    # OSC 序列: ESC ] ... BEL(0x07) 或 ESC ] ... ESC \ (ST)
    # 用于设置终端标题等, 我们只关心"不显示到 widget", 整段跳过
    _OSC_RE = re.compile(r'\x1b\][\x08\x07]')  # 简化: ESC] + 直到 BEL 或 ST
    # DCS / OSC / PM / APC 等序列: ESC + P/X/^/_ + ... + BEL/ST — 整段跳过
    _ESC_STR_RE = re.compile(r'\x1b[\(\)\*\.\_\^\$\#\~\|]')  # 其它 ESC 开头序列的字符

    def _t14_term_write(text_widget, text, lock_history=True):
        """写入一段文本, 解析 ANSI 颜色 + VT100 控制序列.
        所有对历史区的修改都用 t14_hist_lock 标签; 任何对光标的操作都基于
        当前 'insert' 位置, 确保和 _on_keypress 本地 echo 同步.
        """
        text_widget.configure(state='normal')
        try:
            # 先按 SGR 颜色 + 普通控制字符粗切, 颜色段用 _t14_ansi_split
            # 其它控制序列 (光标移动/清行) 用 _VT_CSI_RE 二次解析
            # 简化做法: 把 \x1b[m 这种 SGR 单独抽走, 剩下 \x1b[... 控制序列交 _VT_CSI_RE
            pos = 0
            sgr_pattern = re.compile(r'\x1b\[((?:\d+;?)+)m')
            while pos < len(text):
                m = sgr_pattern.search(text, pos)
                if not m:
                    # 剩余部分无 SGR, 但可能含其它控制序列
                    _t14_term_apply_control(text_widget, text[pos:])
                    break
                # SGR 之前的部分 (可能含其它控制序列)
                if m.start() > pos:
                    _t14_term_apply_control(text_widget, text[pos:m.start()])
                # 解析 SGR
                codes = m.group(1).split(';')
                fg = None
                cur_attrs = set()
                for c in codes:
                    if c == '0' or c == '':
                        cur_attrs = set()
                    elif c in ('1', '2', '22'):
                        cur_attrs.add('bold')
                    elif c in _ANSI_COLORS:
                        cur_attrs.add(c)
                for a in cur_attrs:
                    if a in _ANSI_COLORS:
                        fg = _ANSI_COLORS[a]
                # 找下一个 SGR 之间的纯文本
                next_m = sgr_pattern.search(text, m.end())
                plain_end = next_m.start() if next_m else len(text)
                plain = text[m.end():plain_end]
                if plain:
                    # 同样需要解析中间的控制序列 (但保持 SGR 颜色)
                    _t14_term_apply_control(text_widget, plain, fg_color=fg)
                pos = plain_end
            text_widget.see('end')
            if lock_history:
                _t14_term_lock_history(text_widget)
        except tk.TclError:
            pass

    def _t14_term_apply_control(text_widget, text, fg_color=None):
        """把含控制字符的字符串拆成: 普通字符 insert / \b 删 1 / \\r 移到行首 / \\n 换行 / CSI 序列处理.
        fg_color 不为 None 时, 普通字符按此颜色插入.
        """
        if not text:
            return
        lock_tag = 't14_hist_lock'
        if fg_color:
            plain_tag = (fg_color, lock_tag)
        else:
            plain_tag = (lock_tag,)
        i = 0
        n = len(text)
        buf = []  # 累积普通字符, 遇到控制字符 flush

        def _flush():
            nonlocal buf
            if buf:
                s = ''.join(buf)
                text_widget.insert('insert', s, plain_tag)
                buf = []

        while i < n:
            ch = text[i]
            c = ord(ch)
            if ch == '\b':
                # bash readline 退格序列: '\b' + '\x1b[K' (EL = 擦行尾).
                # '\b' 本身删除光标前一个字符, 后面 '\x1b[K' 把光标到行尾清空.
                _flush()
                try:
                    cur = text_widget.index('insert')
                    col = int(cur.split('.')[1])
                    if col == 0:
                        # 在行首, 先跳到上一行行末, 再删
                        try:
                            text_widget.mark_set('insert', f'{cur} -1c lineend')
                            text_widget.delete('insert -1c', 'insert')
                        except tk.TclError:
                            pass
                    else:
                        text_widget.delete('insert -1c', 'insert')
                except tk.TclError:
                    pass
                i += 1
            elif c == 0x7f:
                # 单独的 DEL (PTY 的 ECHOE 输出) — 同上 noop
                _flush()
                i += 1
            elif ch == '\r':
                # CR (光标归位) — 忽略. bash 总是把 \r\n 一起发; \n 单独
                # 处理为换行已能正确表达"光标移到下一行"; \r 的 mark_set 到
                # 行首会破坏当前行已显示的 PS1 + 之前输入的命令 — 新字符会被
                # 插到行首, 导致 PS1 在同一行重复堆叠.
                i += 1
            elif ch == '\n' or ch == '\v' or ch == '\f':
                _flush()
                try:
                    text_widget.insert('insert', '\n', plain_tag)
                except tk.TclError:
                    pass
                i += 1
            elif ch == '\a':
                try:
                    text_widget.bell()
                except tk.TclError:
                    pass
                i += 1
            elif ch == '\t':
                _flush()
                try:
                    text_widget.insert('insert', '    ', plain_tag)
                except tk.TclError:
                    pass
                i += 1
            elif ch == '\x1b':
                _flush()
                # 1) CSI 序列: ESC [ ... <final>
                m = _VT_CSI_RE.match(text, i)
                if m:
                    param = m.group(1) or '0'
                    final = m.group(3)
                    if final == 'K':
                        try:
                            cur = text_widget.index('insert')
                            if param == '0' or param == '':
                                text_widget.delete(cur, cur + ' lineend')
                            elif param == '1':
                                text_widget.delete(cur + ' linestart', cur)
                            elif param == '2':
                                text_widget.delete(cur + ' linestart',
                                                   cur + ' lineend')
                        except tk.TclError:
                            pass
                    elif final == 'J':
                        try:
                            if param == '2' or param == '3':
                                text_widget.delete('1.0', 'end')
                                text_widget.mark_set('insert', '1.0')
                        except tk.TclError:
                            pass
                    elif final == 'H' or final == 'f':
                        try:
                            text_widget.mark_set('insert', '1.0')
                        except tk.TclError:
                            pass
                    elif final in 'ABCD':
                        try:
                            n_step = int(param) if param else 1
                            n_step = max(1, n_step)
                            cur = text_widget.index('insert')
                            if final == 'A':
                                text_widget.mark_set(
                                    'insert', f'{cur} -{n_step} lines')
                            elif final == 'B':
                                text_widget.mark_set(
                                    'insert', f'{cur} +{n_step} lines')
                            elif final == 'C':
                                text_widget.mark_set(
                                    'insert', f'{cur} +{n_step}c')
                            elif final == 'D':
                                for _ in range(n_step):
                                    cur2 = text_widget.index('insert')
                                    col = int(cur2.split('.')[1])
                                    if col == 0:
                                        break
                                    text_widget.mark_set(
                                        'insert', f'{cur2} -1c')
                        except tk.TclError:
                            pass
                    i = m.end()
                # 2) OSC 序列: ESC ] ... BEL(0x07) 或 ST(ESC \) — 跳过整段
                # (bash 用它设置终端标题, 不应显示到 widget)
                elif i + 1 < n and text[i + 1] == ']':
                    j = i + 2
                    while j < n:
                        if text[j] == '\x07':  # BEL
                            j += 1
                            break
                        if text[j] == '\x1b' and j + 1 < n and text[j + 1] == '\\':
                            j += 2
                            break
                        j += 1
                    i = j
                # 3) 其它 ESC + 字符: ESC + 单字符命令 (如 ESC= / ESC> / ESC c 等)
                # 4) DCS/PM/APC: ESC P / ESC ^ / ESC _ + ... + BEL/ST
                elif i + 1 < n and text[i + 1] in 'PX_^':
                    j = i + 2
                    while j < n:
                        if text[j] == '\x07':
                            j += 1
                            break
                        if text[j] == '\x1b' and j + 1 < n and text[j + 1] == '\\':
                            j += 2
                            break
                        j += 1
                    i = j
                # 5) ESC + 中间字符 (0x20-0x2F) + final 0x40-0x7E
                elif i + 1 < n and 0x20 <= ord(text[i + 1]) <= 0x2F:
                    j = i + 1
                    while j < n and 0x20 <= ord(text[j]) <= 0x2F:
                        j += 1
                    if j < n and 0x40 <= ord(text[j]) <= 0x7E:
                        j += 1
                    i = j
                # 6) 其它: 跳过 ESC + 一个字符
                elif i + 1 < n:
                    i += 2
                else:
                    i = n
            elif c < 0x20:
                _flush()
                i += 1
            else:
                buf.append(ch)
                i += 1
        _flush()

    def _t14_term_clear(text_widget):
        text_widget.configure(state='normal')
        text_widget.delete('1.0', 'end')
        text_widget.tag_remove('t14_hist_lock', '1.0', 'end')

    # ── 多 session 管理 ──
    def _t14_new_term_session(name=None):
        """新建 SSH 终端 session"""
        if not t14_client[0]:
            messagebox.showinfo('提示', '请先连接 SSH')
            return
        if not _HAS_PARAMIKO:
            messagebox.showerror('错误', 'paramiko 未安装')
            return
        # 分配默认名
        idx = len(t14_term_sessions) + 1
        if name is None:
            name = f'session-{idx}'
        # 创建 tab 页
        tab = ttk.Frame(t14_term_nb, style='TFrame')
        t14_term_nb.add(tab, text=f'  {name}  ')
        text = tk.Text(tab, font=('Consolas', 10), bg='#0d1117', fg='#e6edf3',
                       insertbackground='#e6edf3', relief='flat',
                       padx=8, pady=6, wrap='char', undo=False)
        text.pack(side='left', fill='both', expand=True)
        sb = ttk.Scrollbar(tab, orient='vertical', command=text.yview)
        sb.pack(side='right', fill='y')
        text.configure(yscrollcommand=sb.set)

        # 配置颜色 tag
        for code, color in _ANSI_COLORS.items():
            text.tag_configure(color, foreground=color)
        text.tag_configure('t14_hist_lock')  # 不改颜色
        text.tag_raise('t14_hist_lock')

        # 通道
        channel = None
        recv_thread = None
        alive = [True]
        try:
            channel = t14_client[0].invoke_shell(term='xterm', width=120,
                                                  height=30)
            # 立即把 terminal 大小也设置一下
            try:
                channel.resize_pty(width=120, height=30)
            except Exception:
                pass
            # 不动 stty 状态: 远端 PTY 默认 ECHO + ECHOE 开启, 由远端 shell
            # (bash -i) 负责回显键入字符和擦除. _on_keypress 不做本地 echo,
            # 所以不会有双字符/双退格. 这里不需要 sleep 读 buffer, 让 recv_loop
            # 正常处理登录 banner / PS1 即可.
        except Exception as e:
            messagebox.showerror('打开终端失败', str(e))
            t14_term_nb.forget(tab)
            tab.destroy()
            return

        session = {
            'name': name,
            'tab': tab,
            'text': text,
            'channel': channel,
            'alive': alive,
            'recv_thread': None,
        }
        t14_term_sessions.append(session)

        # 输入处理: 本地立即 echo + 把按键直接转发给 channel
            # 输入处理: 把按键直接转发给 channel, 显示完全靠远端 PTY 回显.
        # 关键: paramiko invoke_shell 默认启用了 PTY 的 ECHO, 远端 shell (bash -i)
        # 也会回显键入字符 + 在 Backspace 时发出 '\b \b' 擦除. 我们不做本地 echo,
        # 避免双字符/双退格. 发送顺序按 XTerm 约定 (Backspace 用 DEL=0x7f, Enter 用 CR).
        def _on_keypress(event):
            if not channel or channel.closed or not alive[0]:
                return 'break'
            key = event.keysym
            ctrl = (event.state & 0x4) != 0
            send = None

            if key == 'Return':
                send = '\r'
            elif key == 'BackSpace':
                send = '\x7f'
            elif key == 'Tab':
                send = '\t'
            elif key == 'Up':
                send = '\x1b[A'
            elif key == 'Down':
                send = '\x1b[B'
            elif key == 'Right':
                send = '\x1b[C'
            elif key == 'Left':
                send = '\x1b[D'
            elif key == 'Home':
                send = '\x1b[H'
            elif key == 'End':
                send = '\x1b[F'
            elif key == 'Delete':
                send = '\x1b[3~'
            elif key == 'Page_Up':
                send = '\x1b[5~'
            elif key == 'Page_Down':
                send = '\x1b[6~'
            elif key == 'Escape':
                send = '\x1b'
            elif ctrl and key.lower() == 'c':
                # Ctrl+C: 若有选中文本, 走默认复制; 否则发 \x03 (SIGINT)
                try:
                    sel = text.tag_ranges('sel')
                except tk.TclError:
                    sel = ()
                if sel:
                    return None  # 放行 (tk 自己处理复制)
                try:
                    channel.send('\x03')
                except Exception:
                    pass
                return 'break'
            elif ctrl and key.lower() == 'd':
                send = '\x04'
            elif ctrl and key.lower() == 'l':
                # Ctrl+L: 清屏 (发 ANSI 清屏序列给远端, 让它执行 clear)
                send = '\x0c'
            elif ctrl and key.lower() == 'a':
                # Ctrl+A: 行首
                send = '\x01'
            elif ctrl and key.lower() == 'e':
                # Ctrl+E: 行末
                send = '\x05'
            elif ctrl and key.lower() == 'k':
                # Ctrl+K: 删除到行末
                send = '\x0b'
            elif ctrl and key.lower() == 'u':
                # Ctrl+U: 删整行
                send = '\x15'
            else:
                # 普通字符
                if event.char and ord(event.char[0]) >= 32:
                    send = event.char
                else:
                    return None
            if send is not None:
                try:
                    channel.send(send)
                except Exception:
                    pass
                return 'break'

        text.bind('<Key>', _on_keypress)

        # 接收循环
        def _recv_loop():
            while alive[0] and channel and not channel.closed:
                try:
                    if channel.recv_ready():
                        data = channel.recv(4096)
                        if not data:
                            break
                        try:
                            text_data = data.decode('utf-8', 'replace')
                        except Exception:
                            text_data = data.decode('latin-1', 'replace')
                        # 在主线程里更新 GUI
                        root.after(0, lambda t=text_data: _t14_term_write(text, t))
                    else:
                        import time as _t
                        _t.sleep(0.02)
                except Exception:
                    break
            alive[0] = False
            try:
                root.after(0, lambda: _t14_term_write(
                    text, '\n[会话已结束]\n'))
            except Exception:
                pass

        recv_thread = threading.Thread(target=_recv_loop, daemon=True)
        session['recv_thread'] = recv_thread
        recv_thread.start()

        # 切到新 tab
        t14_term_nb.select(tab)
        t14_term_status.set(f'● {name}')

    def _t14_close_current_term():
        """关闭当前选中的 terminal tab"""
        sel = t14_term_nb.select()
        if not sel:
            return
        # 找到对应 session
        for i, s in enumerate(t14_term_sessions):
            if str(s['tab']) == sel:
                s['alive'][0] = False
                try:
                    if s['channel']:
                        s['channel'].close()
                except Exception:
                    pass
                try:
                    t14_term_nb.forget(s['tab'])
                    s['tab'].destroy()
                except Exception:
                    pass
                t14_term_sessions.pop(i)
                t14_term_status.set(
                    f'● {len(t14_term_sessions)} 个会话' if t14_term_sessions
                    else '● 未连接')
                break

    def _t14_term_clear_current():
        """清屏当前 tab"""
        sel = t14_term_nb.select()
        if not sel:
            return
        for s in t14_term_sessions:
            if str(s['tab']) == sel:
                _t14_term_clear(s['text'])
                break

    def _t14_term_send_sigint():
        """给当前 session 发 Ctrl+C (SIGINT)"""
        sel = t14_term_nb.select()
        if not sel:
            return
        for s in t14_term_sessions:
            if str(s['tab']) == sel:
                try:
                    if s['channel'] and not s['channel'].closed:
                        s['channel'].send('\x03')
                except Exception:
                    pass
                break

    # ── 连接/断开时同步 session 状态 ──
    _t14_orig_connect = _t14_connect
    def _t14_connect_with_term(*a, **k):
        _t14_orig_connect(*a, **k)
        # 连接成功后, 如果有 session 且通道失效, 关闭之
        for s in list(t14_term_sessions):
            s['alive'][0] = False
            try:
                s['channel'].close()
            except Exception:
                pass
            try:
                t14_term_nb.forget(s['tab'])
                s['tab'].destroy()
            except Exception:
                pass
        t14_term_sessions.clear()
        if t14_mode.get() == 'term':
            _t14_new_term_session()
    # 注: 这里包装 _t14_connect 略复杂 (原函数有 _t14_log 引用),
    #     简化做法: 在 _t14_connect 末尾的 success 分支插入 hook.
    #     但为减少侵入, 不动 _t14_connect; 用户自己点 "新会话" 即可.

    # 断开时清理所有 sessions
    _t14_orig_disconnect = _t14_disconnect
    def _t14_disconnect_with_term(*a, **k):
        # 关闭所有 session
        for s in list(t14_term_sessions):
            s['alive'][0] = False
            try:
                s['channel'].close()
            except Exception:
                pass
            try:
                t14_term_nb.forget(s['tab'])
                s['tab'].destroy()
            except Exception:
                pass
        t14_term_sessions.clear()
        t14_term_status.set('● 未连接')
        _t14_orig_disconnect(*a, **k)

    # 用包装版本替换
    t14_disconnect_btn.configure(command=_t14_disconnect_with_term)

    # 初始隐藏终端主区
    t14_term_area.grid_remove()

    # ═══ 底部状态栏 (精致卡片) ═══
    footer_bg = tk.Frame(root, bg=C['bg'])
    footer_bg.pack(side='bottom', fill='x', padx=14, pady=(0, 12))

    footer = tk.Frame(footer_bg, bg=C['card'],
                      highlightbackground=C['bd'],
                      highlightthickness=1, bd=0)
    footer.pack(fill='x')

    # 左侧状态
    footer_left = tk.Frame(footer, bg=C['card'])
    footer_left.pack(side='left', padx=14, pady=8)

    # 绿点 (状态指示, 无文字)
    dot = tk.Canvas(footer_left, width=8, height=8, bg=C['card'],
                    highlightthickness=0, bd=0)
    dot.create_oval(1, 1, 7, 7, fill=C['green'], outline='')
    dot.pack(side='left', padx=(0, 6))


    # ══════════════════════════════════════════════════════════════
