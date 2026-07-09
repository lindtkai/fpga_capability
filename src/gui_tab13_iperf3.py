# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import os, re, sys as _sys, io as _io
import threading, datetime, time
import subprocess, json, shutil
import csv
import html as html_mod

def build(ctx):
    """Build the tab UI."""
    # ── Unpack shared context ──
    (tb_root, nb, C, F, M, _PROJECT_ROOT, _log, _log_widget,
     _sys, _io, _generate_fpga_gitignore, _load_config, _save_config,
     _url_to_ssh_and_https, _detect_reachable_url, _get_t3_repo_path,
     _git_set_identity, _fmt_size, _dcenter,
     _code_panel, _set_code, _highlight,
     t16, root) = ctx

    # TAB 13 — iperf3 网络打流 (多版本 / 自定义命令)

    # ══════════════════════════════════════════════════════════════

    t13 = ttk.Frame(nb, style='TFrame')

    nb.add(t13, text='📡 iperf3')

    t13.grid_rowconfigure(0, weight=0)

    t13.grid_rowconfigure(1, weight=0)

    t13.grid_rowconfigure(2, weight=1)

    t13.grid_columnconfigure(0, weight=1)


    # ── 顶部: 模式选择 (客户端 / 服务端) ──

    t13_top = ttk.Frame(t13, style='TFrame')

    t13_top.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 6))


    t13_mode_var = tk.StringVar(value='client')

    ttk.Label(t13_top, text='模式:', font=(F, 10, 'bold')).pack(side='left', padx=(0, 6))

    ttk.Radiobutton(t13_top, text='客户端 (打流方)', variable=t13_mode_var,

                    value='client', style='Toolbutton').pack(side='left', padx=4)

    ttk.Radiobutton(t13_top, text='服务端 (接收方)', variable=t13_mode_var,

                    value='server', style='Toolbutton').pack(side='left', padx=4)

    ttk.Radiobutton(t13_top, text='自定义命令', variable=t13_mode_var,

                    value='custom', style='Toolbutton').pack(side='left', padx=4)


    # ── iperf3 可执行文件选择 (多版本) ──

    t13_ver_frame = ttk.LabelFrame(t13, text='iperf3 可执行文件 (多版本)',

                                    style='Card.TLabelframe')

    t13_ver_frame.grid(row=1, column=0, sticky='ew', padx=12, pady=4)

    t13_ver_frame.grid_columnconfigure(1, weight=1)


    t13_iperf_var = tk.StringVar(value='iperf3')

    t13_iperf_map = {}  # {display_name: full_path}


    def _t13_scan_iperf():

        """扫描 iperf3_bin/ 子目录 + PATH 的 iperf3, 返回 {版本名: 完整路径}"""

        import shutil

        mapping = {}

        # iperf3_bin/ 子目录 (版本名作为显示名)

        iperf_bin_dir = os.path.join(_PROJECT_ROOT, 'iperf3_bin')

        try:

            for n in sorted(os.listdir(iperf_bin_dir)):

                sub = os.path.join(iperf_bin_dir, n)

                if not os.path.isdir(sub) or not n.lower().startswith('iperf3'):

                    continue

                for exe_name in ('iperf3.exe', 'iperf3', 'iperf3.bin'):

                    exe_path = os.path.join(sub, exe_name)

                    if os.path.isfile(exe_path):

                        mapping[n] = exe_path

                        break

        except Exception:

            pass

        # PATH 里

        w = shutil.which('iperf3')

        if w and 'iperf3 (PATH)' not in mapping:

            mapping['iperf3 (PATH)'] = w

        return mapping


    ttk.Label(t13_ver_frame, text='iperf3 版本:',

              font=(F, 10)).grid(row=0, column=0, sticky='w', padx=8, pady=6)

    t13_iperf_combo = ttk.Combobox(t13_ver_frame, textvariable=t13_iperf_var,

                                    width=30, font=(F, 10), state='readonly')

    t13_iperf_combo.grid(row=0, column=1, sticky='ew', padx=4, pady=6)


    def _t13_refresh_iperf():

        t13_iperf_map.clear()

        t13_iperf_map.update(_t13_scan_iperf())

        names = list(t13_iperf_map.keys())

        t13_iperf_combo['values'] = names

        if names:

            t13_iperf_combo.current(0)

            t13_iperf_var.set(names[0])

        _t13_refresh_cmd()


    ttk.Button(t13_ver_frame, text='🔄 扫描', style='Small.TButton',

               command=_t13_refresh_iperf).grid(row=0, column=2, padx=4, pady=6)


    # ── 中部: 参数 / 命令区 (左右分栏) ──

    t13_mid = ttk.Frame(t13, style='TFrame')

    t13_mid.grid(row=2, column=0, sticky='nsew', padx=12, pady=4)

    t13_mid.grid_columnconfigure(0, weight=1)

    t13_mid.grid_columnconfigure(1, weight=1)

    t13_mid.grid_rowconfigure(1, weight=1)


    # 左: 参数化表单

    t13_params = ttk.LabelFrame(t13_mid, text='参数化表单 (客户端 / 服务端)',

                                 style='Card.TLabelframe')

    t13_params.grid(row=0, column=0, rowspan=2, sticky='nsew', padx=(0, 6), pady=4)

    t13_params.grid_columnconfigure(1, weight=1)


    t13_p_server = tk.StringVar(value='127.0.0.1')

    t13_p_port = tk.StringVar(value='')

    t13_p_time = tk.StringVar(value='10')

    t13_p_parallel = tk.StringVar(value='1')

    t13_p_bw = tk.StringVar(value='')  # 限速, e.g. 100M

    t13_p_proto = tk.StringVar(value='TCP')

    t13_p_len = tk.StringVar(value='')

    t13_p_extra = tk.StringVar(value='')

    t13_p_reverse = tk.BooleanVar(value=False)

    t13_p_zerocopy = tk.BooleanVar(value=False)

    t13_p_interval = tk.StringVar(value='1')  # 进度打印间隔(秒), 默认 1, 0=只在结尾汇总

    t13_p_logfile = tk.StringVar(value='')   # JSON 日志文件(可选, 便于事后分析丢包)


    def _t13_add_param(row, label, var, width=14):

        ttk.Label(t13_params, text=label, font=(F, 9)).grid(

            row=row, column=0, sticky='w', padx=8, pady=4)

        if isinstance(var, tk.BooleanVar):

            ttk.Checkbutton(t13_params, variable=var).grid(

                row=row, column=1, sticky='w', padx=4, pady=4)

        else:

            ttk.Entry(t13_params, textvariable=var, width=width,

                      font=(F, 10)).grid(row=row, column=1, sticky='ew', padx=4, pady=4)


    _t13_add_param(0,  '服务端 IP:',       t13_p_server, 20)

    _t13_add_param(1,  '端口 -p (可选, 默认 5201):', t13_p_port)

    _t13_add_param(2,  '时长 -t (秒):',    t13_p_time)

    _t13_add_param(3,  '并发流 -P:',       t13_p_parallel)

    _t13_add_param(4,  '限速 -b (可选):',  t13_p_bw)

    _t13_add_param(5,  '协议:',            t13_p_proto)

    t13_proto_combo = ttk.Combobox(t13_params, textvariable=t13_p_proto,

                                    values=['TCP', 'UDP'], width=12, state='readonly',

                                    font=(F, 10))

    t13_proto_combo.grid(row=5, column=1, sticky='w', padx=4, pady=4)

    t13_proto_combo.bind('<<ComboboxSelected>>',

                         lambda e: (t13_p_proto.set(t13_proto_combo.get()),

                                    _t13_refresh_cmd()))

    _t13_add_param(6,  '块大小 -l (可选, 默认128B):', t13_p_len)

    _t13_add_param(7,  'UDP 填充 (可选):',  t13_p_extra)

    _t13_add_param(8,  '反向模式 -R:',    t13_p_reverse)

    _t13_add_param(9,  '零拷贝 -Z:',      t13_p_zerocopy)

    _t13_add_param(10, '进度间隔 -i (秒, 0=只在结尾):', t13_p_interval)

    # JSON 日志路径: 单独画一行, 旁边加"📁 选目录"按钮, 自动拼时间戳文件名
    ttk.Label(t13_params, text='JSON 日志 --logfile (可选):',
              font=(F, 9)).grid(row=11, column=0, sticky='w', padx=8, pady=4)
    t13_logfile_entry = ttk.Entry(t13_params, textvariable=t13_p_logfile,
                                  font=(F, 10))
    t13_logfile_entry.grid(row=11, column=1, sticky='ew', padx=4, pady=4)

    def _t13_pick_logdir():
        """选目录, 自动拼上 iperf_YYYYMMDD_HHMMSS.json 时间戳文件名"""
        d = filedialog.askdirectory(
            title='选择 JSON 日志保存目录',
            initialdir=os.path.dirname(t13_p_logfile.get()) or os.path.expanduser('~/Desktop'))
        if not d:
            return
        ts = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
        t13_p_logfile.set(os.path.join(d, f'iperf_{ts}.json'))
    ttk.Button(t13_params, text='📁 选目录', style='Small.TButton',
               command=_t13_pick_logdir).grid(row=11, column=2, padx=4, pady=4)


    # 右: 完整命令显示 + 自定义命令

    t13_cmd_frame = ttk.LabelFrame(t13_mid, text='命令预览 / 自定义',

                                    style='Card.TLabelframe')

    t13_cmd_frame.grid(row=0, column=1, sticky='nsew', padx=(6, 0), pady=4)

    t13_cmd_frame.grid_columnconfigure(0, weight=1)

    t13_cmd_frame.grid_rowconfigure(1, weight=1)


    ttk.Label(t13_cmd_frame, text='命令预览 (自动生成, 可手动编辑):',

              font=(F, 9), foreground=C['sub']).grid(row=0, column=0, sticky='w', padx=8, pady=(6, 0))

    t13_cmd_text = tk.Text(t13_cmd_frame, height=6, font=(M, 10), wrap='word',

                            bg='#fafbfc', relief='flat',

                            highlightthickness=1, highlightbackground=C['bd'])

    t13_cmd_text.grid(row=1, column=0, sticky='nsew', padx=8, pady=4)


    t13_custom_frame = ttk.Frame(t13_cmd_frame, style='TFrame')

    t13_custom_frame.grid(row=2, column=0, sticky='ew', padx=8, pady=4)


    def _t13_build_cmd():

        mode = t13_mode_var.get()

        iperf = t13_iperf_map.get(t13_iperf_var.get().strip(), \

                 t13_iperf_var.get().strip())

        if mode == 'custom':

            return t13_cmd_text.get('1.0', 'end').strip()

        if mode == 'server':

            parts = [iperf, '-s']

            if t13_p_port.get().strip():

                parts += ['-p', t13_p_port.get().strip()]

            if t13_p_zerocopy.get():

                parts.append('-Z')

            return ' '.join(parts)

        # client

        parts = [iperf, '-c', t13_p_server.get().strip() or '127.0.0.1']

        if t13_p_port.get().strip():

            parts += ['-p', t13_p_port.get().strip()]

        if t13_p_time.get().strip():

            parts += ['-t', t13_p_time.get().strip()]

        if t13_p_parallel.get().strip() and t13_p_parallel.get().strip() != '1':

            parts += ['-P', t13_p_parallel.get().strip()]

        if t13_p_bw.get().strip():

            parts += ['-b', t13_p_bw.get().strip()]

        if t13_p_proto.get() == 'UDP':

            parts.append('-u')

        if t13_p_len.get().strip():

            parts += ['-l', t13_p_len.get().strip()]

        if t13_p_extra.get().strip():

            parts += ['--extra-data', t13_p_extra.get().strip()]

        if t13_p_reverse.get():

            parts.append('-R')

            parts.append('-Z')

        # 进度打印间隔 -i (默认 1 秒, 0 表示只在结尾汇总)
        # 注意: iperf3 不带 -i 时只在结尾打印一次; 想看每秒进度必须显式传 -i 1
        iv = t13_p_interval.get().strip()
        if iv:
            parts += ['-i', iv]

        # JSON 日志 --logfile (事后分析丢包/抖动)
        lf = t13_p_logfile.get().strip()
        if lf:
            parts += ['--logfile', lf]

        return ' '.join(parts)


    def _t13_refresh_cmd():

        cmd = _t13_build_cmd()

        # 预览统一用 iperf3，不显示版本名

        if cmd:

            parts = cmd.split(' ', 1)

            parts[0] = 'iperf3'

            cmd = ' '.join(parts)

        # 临时切回 normal 状态以保证 delete/insert 真正生效
        # (切到 server 时控件被置为 disabled, 直接写可能不更新显示)
        prev_state = str(t13_cmd_text.cget('state'))
        if prev_state == 'disabled':
            t13_cmd_text.configure(state='normal')
        t13_cmd_text.delete('1.0', 'end')
        t13_cmd_text.insert('1.0', cmd)
        if prev_state == 'disabled':
            t13_cmd_text.configure(state=prev_state)


    ttk.Button(t13_custom_frame, text='🛠 生成命令', style='Small.TButton',

               command=_t13_refresh_cmd).pack(side='left', padx=2)

    ttk.Button(t13_custom_frame, text='📋 复制', style='Small.TButton',

               command=lambda: (root.clipboard_clear(),

                                root.clipboard_append(t13_cmd_text.get('1.0', 'end').strip()),

                                messagebox.showinfo('已复制', '命令已复制到剪贴板'))).pack(side='left', padx=2)


    # 模式切换/参数变化时刷新命令

    def _t13_on_mode_change(*_):

        is_custom = (t13_mode_var.get() == 'custom')

        state = 'disabled' if is_custom else 'normal'

        for child in t13_params.winfo_children():

            try:

                child.configure(state=state)

            except Exception:

                pass

        # 自定义模式下, 命令框可编辑

        t13_cmd_text.configure(state='normal' if is_custom else 'disabled')

        _t13_refresh_cmd()


    t13_mode_var.trace_add('write', _t13_on_mode_change)

    t13_iperf_var.trace_add('write', lambda *_: _t13_refresh_cmd())

    t13_iperf_combo.bind('<<ComboboxSelected>>', lambda e: (t13_iperf_var.set(t13_iperf_combo.get()), _t13_refresh_cmd()))

    for v in (t13_p_server, t13_p_port, t13_p_time, t13_p_parallel,

              t13_p_bw, t13_p_proto, t13_p_len, t13_p_extra,

              t13_p_reverse, t13_p_zerocopy, t13_p_interval, t13_p_logfile):

        v.trace_add('write', lambda *_: _t13_refresh_cmd())

    _t13_refresh_iperf()  # 先扫+填下拉框

    _t13_refresh_cmd()


    # 启动 / 停止 按钮

    t13_btn_frame = ttk.Frame(t13_cmd_frame, style='TFrame')

    t13_btn_frame.grid(row=3, column=0, sticky='ew', padx=8, pady=(4, 8))


    t13_proc = [None]

    t13_running = [False]


    t13_status_var = tk.StringVar(value='● 就绪')


    def _t13_log(msg):

        t13_log_text.insert('end', msg + '\n')

        t13_log_text.see('end')

        # 智能诊断: 识别 iperf3 典型错误, 追加中文排查建议

        if 'unable to connect to server' in msg.lower() or 'connection refused' in msg.lower():

            t13_log_text.insert('end',

                '\n────────────────────────────────────────\n'

                '  ⚠  iperf3 客户端无法连接服务器\n'

                '────────────────────────────────────────\n'

                '  常见原因 (按概率排序):\n'

                '  1. 服务端未启动:  请在另一台/同一台机器上以\n'

                '       iperf3 -s [-p 端口]\n'

                '     模式先启动服务端\n'

                '  2. IP/端口写错:  确认上方"服务器地址"和\n'

                '     "端口"与服务端实际监听一致 (默认 5201)\n'

                '  3. 防火墙拦截:  Windows 防火墙 / Linux iptables\n'

                '     放通该端口 (或临时关闭测试)\n'

                '  4. 服务端绑定 0.0.0.0:  iperf3 服务端默认只绑\n'

                '     0.0.0.0 即可, 但若指定了 -B 仅绑特定 IP,\n'

                '     客户端必须连那个 IP\n'

                '  5. 网络不通:  先用 ping <服务器IP> 验证\n'

                '  6. 协议不匹配:  服务端 UDP 时客户端也需 -u\n'

                '────────────────────────────────────────\n')

            t13_log_text.see('end')

        elif 'control socket has closed' in msg.lower():

            t13_log_text.insert('end',

                '\n[!] iperf3 控制连接已关闭, 通常因为参数不兼容\n'

                '    或服务端版本与客户端差异过大, 建议两端使用\n'

                '    相同主版本号 (如 3.x 互相兼容)\n')

            t13_log_text.see('end')

        elif 'the server is busy running a test' in msg.lower():

            t13_log_text.insert('end',

                '\n[!] 服务端正在被另一个客户端占用\n'

                '    iperf3 默认单连接, 需等前一个测试结束,\n'

                '    或服务端加 --one-off 允许串行多客户端\n')

            t13_log_text.see('end')

        elif 'unable to start listener' in msg.lower():

            t13_log_text.insert('end',

                '\n[!] 服务端无法绑定端口\n'

                '    常见原因: 端口被占用 / 权限不足 (<1024) /\n'

                '    防火墙阻止绑定\n')

            t13_log_text.see('end')


    def _t13_check_port_busy(port):
        """检查端口是否被占用. 返回 (是否占用, 占用进程 PID, 进程名) 或 (False, None, None)."""
        if _sys.platform == 'win32':
            try:
                conns = subprocess.run(
                    ['powershell', '-NoProfile', '-Command',
                     f'Get-NetTCPConnection -LocalPort {int(port)} -State Listen -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess'],
                    capture_output=True, text=True, timeout=5)
                pids = [int(x) for x in conns.stdout.strip().split() if x.strip().isdigit()]
                if pids:
                    pid = pids[0]
                    name = ''
                    try:
                        np = subprocess.run(
                            ['powershell', '-NoProfile', '-Command',
                             f'(Get-Process -Id {pid} -ErrorAction SilentlyContinue).ProcessName'],
                            capture_output=True, text=True, timeout=5)
                        name = np.stdout.strip()
                    except Exception:
                        pass
                    return True, pid, name
            except Exception:
                pass
        else:
            # Linux/macOS: 用 lsof / ss 探测
            try:
                r = subprocess.run(['lsof', '-i', f':{port}', '-t'],
                                   capture_output=True, text=True, timeout=5)
                if r.stdout.strip():
                    pid = int(r.stdout.strip().split()[0])
                    return True, pid, ''
            except Exception:
                pass
        return False, None, None


    def _t13_kill_port_owner(port, name_hint=''):
        """尝试杀掉占用端口的进程. 返回 (ok, msg). 失败通常因为权限不足."""
        busy, pid, pname = _t13_check_port_busy(port)
        if not busy:
            return True, '端口已空闲'
        if _sys.platform == 'win32':
            # 先按进程名过滤(只杀 iperf3 系列, 避免误杀), 拿不到名字就按 PID 杀
            targets = [str(pid)]
            if pname and 'iperf3' in pname.lower():
                # 用 wmic 拿同名所有 PID, 一起杀
                try:
                    r = subprocess.run(
                        ['powershell', '-NoProfile', '-Command',
                         f"Get-Process -Name 'iperf3*' -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Id"],
                        capture_output=True, text=True, timeout=5)
                    extra = [x for x in r.stdout.strip().split() if x.strip().isdigit()]
                    targets = sorted(set(extra + targets))
                except Exception:
                    pass
            errs = []
            for tpid in targets:
                try:
                    rv = subprocess.run(
                        ['taskkill', '/T', '/F', '/PID', tpid],
                        capture_output=True, text=True, timeout=5)
                    if rv.returncode == 0:
                        return True, f'已终止 {pname or "进程"} (PID {tpid})'
                    errs.append(f'PID {tpid}: {rv.stderr.strip() or rv.stdout.strip()}')
                except Exception as e:
                    errs.append(f'PID {tpid}: {e}')
            return False, '; '.join(errs) or '杀进程失败'
        else:
            try:
                subprocess.run(['kill', '-9', str(pid)], timeout=5)
                return True, f'已终止 PID {pid}'
            except Exception as e:
                return False, f'kill 失败: {e}'


    def _t13_start():

        # 用全路径执行, 预览显示短名

        cmd = _t13_build_cmd()

        preview = t13_cmd_text.get('1.0', 'end').strip()

        if not cmd:

            messagebox.showwarning('提示', '请先生成或输入命令')

            return

        # 服务端模式: 先检查端口占用, 残留进程提示用户授权清理
        if t13_mode_var.get() == 'server':
            try:
                p = int(t13_p_port.get().strip() or '5201')
            except ValueError:
                p = 5201
            busy, pid, pname = _t13_check_port_busy(p)
            if busy:
                hint = f'{pname or "未知进程"} (PID {pid})' if pid else '未知进程'
                if messagebox.askyesno(
                    '端口被占用',
                    f'端口 {p} 已被 {hint} 占用。\n\n'
                    f'通常是因为上次"停止"没杀干净。\n'
                    f'是否尝试自动清理并继续? (需管理员权限)\n\n'
                    f'选"否"将取消本次启动。',
                    parent=root):
                    _t13_log(f'⏳ 尝试清理占用 {p} 端口的进程 {hint} ...')
                    ok, msg = _t13_kill_port_owner(p, pname)
                    if ok:
                        _t13_log(f'✔ {msg}', C['green'])
                        time.sleep(0.5)  # 给 OS 一点时间释放端口
                    else:
                        _t13_log(f'✘ {msg}', C['red'])
                        messagebox.showerror(
                            '清理失败',
                            f'无法终止占用进程: {msg}\n\n'
                            f'请以管理员身份手动运行:\n'
                            f'  taskkill /F /PID {pid}\n\n'
                            f'然后再重新启动 iperf3 服务端。',
                            parent=root)
                        return
                else:
                    _t13_log(f'⚠ 取消启动 (端口 {p} 仍被占用)', C['yellow'])
                    return

        _t13_log(f'\n>>> {preview}\n')

        t13_status_var.set('● 运行中...')

        t13_running[0] = True

        t13_start_btn.configure(state='disabled')

        t13_stop_btn.configure(state='normal')


        def _runner():

            try:

                # 启动 iperf3.
                # Windows: iperf3 写管道时全缓冲(进度只在退出时 flush),
                #          用 winpty (ConPTY) 启进程, 强制走行缓冲, 实时可见.
                # 离线场景: pywinpty 已在 _wheels/, 移植时 setup_offline.bat 装.
                if isinstance(cmd, str):
                    import shlex as _shlex
                    try:
                        cmd_list = _shlex.split(cmd, posix=False)
                    except ValueError:
                        cmd_list = cmd.split()
                    if cmd_list and (' ' in cmd_list[0] or '\t' in cmd_list[0]):
                        cmd_list[0] = cmd_list[0].strip('"')
                else:
                    cmd_list = list(cmd)

                use_winpty = (_sys.platform == 'win32')
                if use_winpty:
                    try:
                        import winpty as _winpty
                    except ImportError:
                        root.after(0, _t13_log,
                            '[!] 未安装 pywinpty, 实时进度不可见\n'
                            '    离线包: _wheels/pywinpty-*.whl\n'
                            '    安装: pip install _wheels/pywinpty-3.0.5-cp313-cp313-win_amd64.whl')
                        use_winpty = False

                if use_winpty:
                    proc = _winpty.PtyProcess.spawn(cmd_list)
                else:
                    proc = subprocess.Popen(
                        cmd_list,
                        stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        shell=False,
                        bufsize=0,
                        start_new_session=(_sys.platform != 'win32'))

                t13_proc[0] = proc

                if use_winpty:
                    # winpty: 按块读, 按 \n 切
                    buf = ''
                    while proc.isalive():
                        try:
                            data = proc.read(4096)
                        except EOFError:
                            break
                        if not data:
                            time.sleep(0.05)
                            continue
                        buf += data
                        while '\n' in buf:
                            line, buf = buf.split('\n', 1)
                            # winpty 会带 ANSI 控制序列, 简单剥一下 \r
                            root.after(0, _t13_log, line.rstrip('\r').rstrip())
                    if buf.strip():
                        root.after(0, _t13_log, buf.rstrip('\r').rstrip())
                    proc.wait()
                else:
                    # 普通管道: 按字节读
                    raw_buf = bytearray()
                    while True:
                        chunk = proc.stdout.read(1)
                        if not chunk:
                            break
                        raw_buf += chunk
                        if chunk == b'\n':
                            try:
                                line = raw_buf.decode('utf-8', errors='replace').rstrip()
                            except Exception:
                                line = raw_buf.decode('gbk', errors='replace').rstrip()
                            root.after(0, _t13_log, line)
                            raw_buf = bytearray()
                    if raw_buf:
                        try:
                            line = raw_buf.decode('utf-8', errors='replace').rstrip()
                        except Exception:
                            line = raw_buf.decode('gbk', errors='replace').rstrip()
                        if line:
                            root.after(0, _t13_log, line)
                    proc.wait()

                root.after(0, _t13_log, f'\n[退出码 {proc.exitstatus if use_winpty else proc.returncode}]')

            except FileNotFoundError as e:

                root.after(0, _t13_log, f'[!] 未找到 iperf3: {e}\n请到上方"iperf3 可执行文件"处选择路径')

            except Exception as e:

                root.after(0, _t13_log, f'[!] 启动失败: {e}')

            finally:

                t13_proc[0] = None

                t13_running[0] = False

                root.after(0, lambda: (

                    t13_status_var.set('● 就绪'),

                    t13_start_btn.configure(state='normal'),

                    t13_stop_btn.configure(state='disabled')))


        threading.Thread(target=_runner, daemon=True).start()


    def _t13_stop():

        if t13_proc[0]:

            try:

                proc = t13_proc[0]

                # winpty 进程: 用其自带 terminate (内部 taskkill ConPTY 树)
                if hasattr(proc, 'isalive') and not hasattr(proc, 'pid'):
                    try:
                        proc.terminate(force=True)
                    except TypeError:
                        proc.terminate()
                    _t13_log('[!] 已终止 winpty 进程')
                elif _sys.platform == 'win32':
                    # Windows: Popen 走 winpty/spawn 时 taskkill 整棵进程树
                    subprocess.run(
                        ['taskkill', '/T', '/F', '/PID', str(proc.pid)],
                        capture_output=True, text=True, timeout=5)
                    _t13_log('[!] 已终止进程树 (taskkill /T /F)')
                else:
                    # Linux/macOS: 进程组方式杀 iperf3 及其子进程
                    import signal as _sig
                    try:
                        os.killpg(os.getpgid(proc.pid), _sig.SIGTERM)
                    except Exception:
                        proc.terminate()
                    _t13_log('[!] 已发送终止信号 (进程组)')

            except Exception as e:

                _t13_log(f'[!] 终止失败: {e}')


    t13_start_btn = ttk.Button(t13_btn_frame, text='▶ 启动',

                                 command=_t13_start, style='Accent.TButton')

    t13_start_btn.pack(side='left', padx=4)

    t13_stop_btn = ttk.Button(t13_btn_frame, text='■ 停止',

                                command=_t13_stop, style='Small.TButton')

    t13_stop_btn.pack(side='left', padx=4)

    t13_stop_btn.configure(state='disabled')

    ttk.Label(t13_btn_frame, textvariable=t13_status_var,

              font=(F, 9, 'bold'), foreground=C['blue']).pack(side='left', padx=12)


    # 日志区

    t13_log_frame = ttk.LabelFrame(t13_mid, text='iperf3 输出',

                                    style='Card.TLabelframe')

    t13_log_frame.grid(row=1, column=1, sticky='nsew', padx=(6, 0), pady=4)

    t13_log_frame.grid_columnconfigure(0, weight=1)

    t13_log_frame.grid_rowconfigure(0, weight=1)


    t13_log_text = tk.Text(t13_log_frame, font=(M, 9), wrap='word',

                            bg='#1e1e1e', fg='#d4d4d4', relief='flat',

                            insertbackground='#d4d4d4',

                            highlightthickness=1, highlightbackground=C['bd'])

    t13_log_text.grid(row=0, column=0, sticky='nsew', padx=4, pady=4)


    t13_log_scroll = ttk.Scrollbar(t13_log_frame, orient='vertical',

                                    command=t13_log_text.yview)

    t13_log_scroll.grid(row=0, column=1, sticky='ns')

    t13_log_text.configure(yscrollcommand=t13_log_scroll.set)


    t13_log_btn = ttk.Frame(t13_log_frame, style='TFrame')

    t13_log_btn.grid(row=1, column=0, columnspan=2, sticky='ew', padx=4, pady=4)

    ttk.Button(t13_log_btn, text='🗑 清空日志', style='Small.TButton',

               command=lambda: t13_log_text.delete('1.0', 'end')).pack(side='left', padx=2)

    ttk.Button(t13_log_btn, text='💾 保存日志', style='Small.TButton',

               command=lambda: (lambda p: (_t13_log(_save_text(t13_log_text, p))) if p else None)(

                   filedialog.asksaveasfilename(title='保存 iperf3 日志',

                                                defaultextension='.log',

                                                filetypes=[('日志', '*.log'), ('文本', '*.txt')])))        .pack(side='left', padx=2)


    # ══════════════════════════════════════════════════════════════

