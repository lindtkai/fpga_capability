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

    # TAB 10 — 串口助手 (XCOM/SSCOM 风格: 简洁清爽, 单数据框显示收发)
    # ══════════════════════════════════════════════════════════════
    t10 = ttk.Frame(nb, style='TFrame')
    nb.add(t10, text='📡 串口助手')
    # 整体行布局:
    #   row 0: 顶部数据区 (单框, [Rx]/[Tx] 前缀区分收发) + 极简工具栏
    #   row 1: 接收/发送 设置行 (横向流式, 含自动换行/编码/转义/HEX/定时)
    #   row 2: 发送输入区 (3 行: 提示文字 / 输入框 / 文件操作)
    #   row 3: 状态栏 (最右: ⚙ 串口设置 按钮)
    t10.grid_rowconfigure(0, weight=4)   # 数据区
    t10.grid_rowconfigure(1, weight=0)   # 设置行
    t10.grid_rowconfigure(2, weight=2, minsize=100)  # 发送区 (3行)
    t10.grid_rowconfigure(3, weight=0)   # 状态栏
    t10.grid_columnconfigure(0, weight=1)

    # --- pyserial 检测 ---
    # 离线/便携环境: 优先从两条静态路径找, 找不到再尝试 pip 装.
    #   1) _pyserial_lib/serial/    — 仓库自带副本 (开发/源码运行)
    #   2) runtime/Lib/site-packages/ — build_portable_runtime.py 装进去的 (便携)
    #   3) 兜底: 尝试 pip 装 (会失败于无网环境, 不影响启动)
    _HAS_SERIAL = False
    _SERIAL_INSTALL_ERR = ''
    _SERIAL_HINT = ''   # 离线环境友好的"手动解决"提示

    def _try_import_serial_from(p):
        """把目录 p 临时塞进 sys.path 头, 试 import serial,
        成功返回 serial 模块, 失败返回 None. 不改全局状态."""
        if not p or not os.path.isdir(p):
            return None
        if p not in _sys.path:
            _sys.path.insert(0, p)
        try:
            import serial as _s
            import serial.tools.list_ports  # noqa: F401
            return _s
        except Exception:
            return None

    # 候选路径 (按优先级)
    _serial_search_paths = [
        os.path.join(_PROJECT_ROOT, '_pyserial_lib'),                       # 仓库自带
        os.path.join(_PROJECT_ROOT, 'runtime', 'Lib', 'site-packages'),     # 便携 runtime
        os.path.join(_PROJECT_ROOT, 'runtime', 'python', 'Lib', 'site-packages'),
    ]
    _serial_pkg = None
    for _p in _serial_search_paths:
        _serial_pkg = _try_import_serial_from(_p)
        if _serial_pkg is not None:
            break

    if _serial_pkg is not None:
        _HAS_SERIAL = True
        # 拿到真正的 serial 模块后, 让后续代码用的 'serial' 就是它
        serial = _serial_pkg
    else:
        # 兜底: 再试一次"系统已装 pyserial"的情况
        try:
            import serial
            import serial.tools.list_ports
            _HAS_SERIAL = True
        except ImportError:
            pass

    if not _HAS_SERIAL:
        # 离线环境友好提示 — 不调用任何 subprocess, 不联网, 不强求用户懂 pip
        # 列出已经搜过的路径, 告诉用户把 serial/ 放到哪个位置就能用
        tried = '\n'.join(f'    • {p}' for p in _serial_search_paths)
        _SERIAL_HINT = (
            f'未在以下位置找到 pyserial:\n{tried}\n\n'
            f'解决方法 (二选一):\n'
            f'  A) 重新跑一次 setup_offline.bat (会装 pyserial 到 runtime\\)\n'
            f'  B) 把 _pyserial_lib\\serial\\ 整个目录复制到:\n'
            f'     {os.path.join(_PROJECT_ROOT, "runtime", "Lib", "site-packages")}\\serial\\\n\n'
            f'完成后重启工具即可。'
        )
        _SERIAL_INSTALL_ERR = _SERIAL_HINT

    # --- 串口状态变量 ---
    t10_ser = None
    t10_reader_job = None
    t10_rx_buf = b''
    t10_rx_total = 0
    t10_tx_total = 0
    t10_packet_pending = False
    t10_timed_job = None

    # --- 配置变量 (放底部 Tab) ---
    t10_port    = tk.StringVar(value='')
    t10_baud    = tk.StringVar(value='115200')
    t10_data    = tk.StringVar(value='8')
    t10_stop    = tk.StringVar(value='1')
    t10_parity  = tk.StringVar(value='None')
    t10_flow    = tk.StringVar(value='None')
    t10_dtr_on  = tk.BooleanVar(value=False)
    t10_rts_on  = tk.BooleanVar(value=False)

    # --- 显示选项 ---
    t10_hex_disp   = tk.BooleanVar(value=False)
    t10_latest     = tk.BooleanVar(value=True)
    t10_timestamp  = tk.BooleanVar(value=False)
    t10_autoscroll = tk.BooleanVar(value=True)

    # --- 自动记录日志 (勾选后弹文件选择, 后续 [Rx]/[Tx] 自动写入文件) ---
    t10_auto_log   = tk.BooleanVar(value=False)
    t10_log_fp     = None   # 当前打开的日志文件句柄
    t10_log_path   = ''    # 当前日志文件路径 (用于状态提示)

    # --- 发送选项 ---
    t10_hex_send    = tk.BooleanVar(value=False)
    t10_append_rn   = tk.BooleanVar(value=True)
    t10_suffix      = tk.StringVar(value='\\r\\n')
    t10_escape      = tk.BooleanVar(value=True)
    t10_encoding    = tk.StringVar(value='UTF-8')
    t10_timed_enable = tk.BooleanVar(value=False)
    t10_timed_ms    = tk.StringVar(value='1000')

    # --- 信号指示灯 ---
    t10_cts_var = tk.StringVar(value='CTS ○')
    t10_dsr_var = tk.StringVar(value='DSR ○')
    t10_dcd_var = tk.StringVar(value='DCD ○')
    t10_ri_var  = tk.StringVar(value='RI  ○')
    t10_status  = tk.StringVar(value='● 未连接')

    # --- 占位 widget (挂在独立的隐藏容器, 不占 t10 布局)
    #     实际显示在 ⚙ 弹窗里, 这里只是占位以保证
    #     _t10_open/_t10_close/_t10_refresh_ports 等函数不会因
    #     弹窗未打开/已销毁而崩溃 ---
    _hidden_holder = tk.Frame(root)  # 独立容器, 不显示
    t10_port_cb = ttk.Combobox(_hidden_holder, textvariable=t10_port,
                               state='readonly' if _HAS_SERIAL else 'disabled',
                               font=(F, 10), width=10)
    t10_open_btn = ttk.Button(_hidden_holder, text='⛔ 打开串口',
                              command=lambda: _t10_toggle(),
                              style='Accent.TButton', width=12)

    # =================================================================
    # Row 0: 顶部数据区 (单数据框, 通过前缀 [Rx]/[Tx] 区分)
    # =================================================================
    f10rx = ttk.LabelFrame(t10, text=' 数据 ')
    f10rx.grid(row=0, column=0, sticky='nsew', padx=12, pady=(10, 4))
    f10rx.grid_rowconfigure(0, weight=1)   # 文本框
    f10rx.grid_columnconfigure(0, weight=1)

    # 数据文本框 (终端模式: 历史只读, 末行可输入)
    t10_rx_text = tk.Text(f10rx, font=(M, 10), bg='#fafbfc', fg=C['fg'],
                          insertbackground=C['fg'], relief='flat',
                          padx=10, pady=6, wrap='word')
    t10_rx_text.grid(row=0, column=0, sticky='nsew', padx=10, pady=(8, 8))

    # ── 终端输入追踪: Rx 数据写入后, 光标之后才是用户输入区 ──
    t10_input_start_mark = None  # 用户输入起始位置 (Tkinter index 或 None)
    t10_password_mode = False   # 收到密码提示后自动隐藏下次输入

    def _t10_send_from_box(event):
        """Enter 发送当前行中用户输入的部分 (跳过接收到的提示符)"""
        nonlocal t10_input_start_mark, t10_tx_total, t10_password_mode
        if not t10_ser or not t10_ser.is_open:
            return 'break'
        cur = t10_rx_text.index('insert')
        line_start = cur.split('.')[0] + '.0'
        # ── 只取用户输入部分 (input_start 之后到光标) ──
        if t10_input_start_mark:
            try:
                # 确保 mark 在当前行 (防止跨行错位)
                start_ls = t10_rx_text.index(f'{t10_input_start_mark} linestart')
                cur_ls = t10_rx_text.index(f'{cur} linestart')
                if start_ls == cur_ls:
                    user_text = t10_rx_text.get(t10_input_start_mark, cur).strip()
                else:
                    user_text = ''  # input_start 不在当前行, 发送空行
            except tk.TclError:
                user_text = ''
        else:
            # 无 input_start (空行直接打字), 取整行
            user_text = t10_rx_text.get(line_start, cur).strip()
        if not user_text:
            # 空行也发送: 很多终端协议需要空行确认
            if t10_append_rn.get():
                t10_ser.write(b'\r\n')
                t10_tx_total += 2
                _t10_update_counts()
            t10_input_start_mark = None
            t10_password_mode = False
            # 不手动插 \n — 设备回显自带换行
            t10_rx_text.see('end')
            _t10_lock_history()
            return 'break'
        # 编码发送
        raw = _t10_apply_escape(user_text)
        try:
            if t10_hex_send.get():
                hex_str = re.sub(r'[\s,;]+', ' ', raw).strip()
                data = bytes.fromhex(hex_str.replace(' ', ''))
            else:
                data = raw.encode(t10_encoding.get(), errors='replace')
        except ValueError:
            messagebox.showerror('格式错误', 'Hex 格式错误')
            return 'break'
        if t10_append_rn.get():
            data += b'\r\n'
        try:
            t10_ser.write(data)
            t10_tx_total += len(data)
            _t10_update_counts()
            # ── 删除用户本地输入 (仅当前行), 等设备回显换行 ──
            if t10_input_start_mark:
                line_idx = t10_input_start_mark.split('.')[0]
                t10_rx_text.delete(t10_input_start_mark, f'{line_idx}.end')
                # 密码模式: 用 * 替代明文显示
                if t10_password_mode:
                    masked = '*' * len(user_text) if user_text else '***'
                    t10_rx_text.insert(f'{line_idx}.end', masked)
            # 不手动插 \n — 设备回显自带换行, 手动插会导致双换行
            t10_rx_text.see('end')
            t10_input_start_mark = None
            t10_password_mode = False
            _t10_lock_history()
            _t10_write_log('Tx', data)
        except (serial.SerialException, OSError) as e:
            messagebox.showerror('发送失败', str(e))
            _t10_close()
        return 'break'  # 阻止默认换行

    # Shift+Enter 正常换行, 纯 Enter 触发发送
    t10_rx_text.bind('<Return>', _t10_send_from_box)
    t10_rx_text.bind('<Shift-Return>', lambda e: None)  # Shift+Enter 正常换行
    t10_rx_sc = ttk.Scrollbar(f10rx, orient='vertical',
                              command=t10_rx_text.yview)
    t10_rx_sc.grid(row=0, column=1, sticky='ns', padx=(0, 4), pady=(8, 8))
    t10_rx_text.configure(yscrollcommand=t10_rx_sc.set)

    # =================================================================
    # 终端化: 让接收框像 Xshell 那样 — 历史只读, 只能在最后一行输入
    #   • hist_lock  tag 覆盖 "已存在的" 所有内容
    #   • 每次 _t10_print_text() 追加新内容前, 自动给光标之前的所有行打 tag
    #   • 任何对 hist_lock 区域的修改 (Backspace / Delete / Cut / 粘贴 /
    #     光标移动 / 鼠标选择 / 输入) 都被拦截并强制钳制到末行
    #   • 5000 行上限, 溢出时自动从顶部删除最老行
    # =================================================================
    t10_rx_text.tag_configure('hist_lock', foreground=C['fg'])  # 不改颜色, 只用于范围
    t10_rx_text.tag_raise('hist_lock')  # 确保不被其它 tag 覆盖 (避免 tag 优先级冲突)

    _T10_MAX_LINES = 5000

    def _t10_lock_history():
        """把当前 'end-1c 之前' 的所有内容打上 hist_lock tag.
        调用时机: 任何准备"切换到下一行" 之前 (即用户按 Enter 发送后, 或新数据追加前)."""
        try:
            # 'end - 1 char' 即最后一行的行末; 之前的内容都属于历史
            cutoff = t10_rx_text.index('end-1c')
            t10_rx_text.tag_add('hist_lock', '1.0', cutoff)
            # 5000 行上限: 多出来的从最顶删
            line_count = int(t10_rx_text.index('end-1c').split('.')[0])
            if line_count > _T10_MAX_LINES:
                excess = line_count - _T10_MAX_LINES
                t10_rx_text.delete('1.0', f'{excess + 1}.0')
                # 删除后 hist_lock 范围要相应更新 (1.0 起点变了)
                t10_rx_text.tag_remove('hist_lock', '1.0', 'end')
                t10_rx_text.tag_add('hist_lock', '1.0', t10_rx_text.index('end-1c'))
        except tk.TclError:
            pass

    def _t10_clamp_cursor_to_input():
        """强制把光标钳制在 '输入区' (= 末行).
        只在光标离开末行时纠正 — 末行是合法输入区, 不能动.
        """
        try:
            insert_idx = t10_rx_text.index('insert')
            end_idx = t10_rx_text.index('end-1c')
            # 末行 = linestart(end) == linestart(insert)
            ins_ls = t10_rx_text.index(f'{insert_idx} linestart')
            end_ls = t10_rx_text.index(f'{end_idx} linestart')
            if ins_ls != end_ls:
                # 光标在历史区, 强制钳到末行
                t10_rx_text.mark_set('insert', 'end-1c')
                t10_rx_text.see('insert')
        except tk.TclError:
            pass

    def _t10_block_in_history(event):
        """拦截对历史区 (= 非末行) 的修改操作.
        末行是合法输入区, 不拦截. 仅当光标真的在历史区才 return 'break'.
        """
        try:
            insert_idx = t10_rx_text.index('insert')
            end_idx = t10_rx_text.index('end-1c')
            ins_ls = t10_rx_text.index(f'{insert_idx} linestart')
            end_ls = t10_rx_text.index(f'{end_idx} linestart')
            if ins_ls != end_ls:
                # 光标在历史区 (非末行), 钳制到末行后阻止默认行为
                t10_rx_text.mark_set('insert', 'end-1c')
                t10_rx_text.see('insert')
                return 'break'
        except tk.TclError:
            pass
        return None  # 放行 (末行正常编辑)

    # ── 绑定: 拦截历史区的所有修改 ──
    # 1) Backspace / Delete
    t10_rx_text.bind('<BackSpace>', _t10_block_in_history)
    t10_rx_text.bind('<Delete>', _t10_block_in_history)
    # 2) 剪切 (Ctrl+X) — 末行内允许剪切, 跨历史区禁止
    t10_rx_text.bind('<Control-x>', _t10_block_in_history)
    t10_rx_text.bind('<Control-X>', _t10_block_in_history)
    # 3) 鼠标点击 — 先钳制光标, 再放行
    t10_rx_text.bind('<Button-1>',
                     lambda e: (t10_rx_text.after_idle(_t10_clamp_cursor_to_input), None)[1])
    # 4) 方向键 / Home — 历史区钳制后放行, 末行放行
    for _k in ('<Left>', '<Up>', '<Home>'):
        t10_rx_text.bind(_k, _t10_block_in_history)
    # 5) 任意按键后钳制 (兜底, 防止上面漏掉的组合键把光标带到历史区)
    t10_rx_text.bind('<KeyRelease>',
                     lambda e: t10_rx_text.after_idle(_t10_clamp_cursor_to_input))
    # 6) Ctrl+V 粘贴 — 强制粘贴到末行
    def _t10_paste_in_history(event=None):
        try:
            insert_idx = t10_rx_text.index('insert')
            end_idx = t10_rx_text.index('end-1c')
            ins_ls = t10_rx_text.index(f'{insert_idx} linestart')
            end_ls = t10_rx_text.index(f'{end_idx} linestart')
            if ins_ls != end_ls:
                t10_rx_text.mark_set('insert', 'end-1c')
        except tk.TclError:
            pass
        return None  # 放行粘贴
    t10_rx_text.bind('<Control-v>', _t10_paste_in_history)
    t10_rx_text.bind('<Control-V>', _t10_paste_in_history)

    # =================================================================
    # Row 1: 设置行 (选项: HEX显示 / 时间戳 / 自动换行 / 编码 / 转义 / HEX发送 / 定时)
    # =================================================================
    hint = ttk.Frame(t10, style='TFrame')
    hint.grid(row=1, column=0, sticky='ew', padx=14, pady=2)

    # 接收组
    ttk.Label(hint, text='接收:', font=(F, 9, 'bold'),
              foreground=C['blue']).pack(side='left', padx=(0, 4))
    ttk.Checkbutton(hint, text='HEX显示', variable=t10_hex_disp,
                    style='TCheckbutton').pack(side='left', padx=(0, 4))
    ttk.Checkbutton(hint, text='时间戳', variable=t10_timestamp,
                    style='TCheckbutton').pack(side='left', padx=(0, 4))

    ttk.Separator(hint, orient='vertical').pack(
        side='left', fill='y', padx=6)

    # 发送组
    ttk.Label(hint, text='发送:', font=(F, 9, 'bold'),
              foreground=C['blue']).pack(side='left', padx=(0, 4))
    ttk.Checkbutton(hint, text='自动换行(\\r\\n)', variable=t10_append_rn,
                    style='TCheckbutton').pack(side='left', padx=(0, 4))
    ttk.Label(hint, text='编码', font=(F, 9),
              foreground=C['sub']).pack(side='left', padx=(0, 1))
    ttk.Combobox(hint, textvariable=t10_encoding,
                 values=['UTF-8', 'GBK', 'GB2312', 'ASCII', 'Latin-1', 'UTF-16'],
                 state='readonly', font=(M, 9), width=7).pack(
        side='left', padx=(0, 4))
    ttk.Checkbutton(hint, text='转义', variable=t10_escape,
                    style='TCheckbutton').pack(side='left', padx=(0, 4))
    ttk.Checkbutton(hint, text='HEX发送', variable=t10_hex_send,
                    style='TCheckbutton').pack(side='left', padx=(0, 4))
    ttk.Checkbutton(hint, text='定时', variable=t10_timed_enable,
                    command=lambda: _t10_toggle_timer(),
                    style='TCheckbutton').pack(side='left', padx=(8, 1))
    ttk.Entry(hint, textvariable=t10_timed_ms,
              font=(M, 9), width=5, justify='center').pack(
        side='left', padx=(0, 1))
    ttk.Label(hint, text='ms', font=(F, 9),
              foreground=C['sub']).pack(side='left', padx=(0, 4))

    # 最右: 自动记录日志复选框 (右边距 12, 避免贴边)
    ttk.Checkbutton(hint, text='自动记录日志', variable=t10_auto_log,
                    command=lambda: _t10_toggle_auto_log(),
                    style='TCheckbutton').pack(
        side='right', padx=(4, 12))

    # =================================================================
    # Row 2: 发送输入行 (提示 + 输入框 + 发送按钮, 高度优先保证可见)
    # =================================================================
    send_row = ttk.Frame(t10, style='TFrame')
    send_row.grid(row=2, column=0, sticky='nsew', padx=12, pady=(2, 2))
    send_row.grid_columnconfigure(0, weight=1)
    send_row.grid_rowconfigure(0, weight=1, minsize=40)  # 输入框

    # 输入框: tk.Text(height=1) 填满高度 + 文字左上角
    t10_send_entry = tk.Text(send_row, font=(M, 11), bg='white', fg=C['fg'],
                              insertbackground=C['fg'], relief='solid', bd=1,
                              height=1, wrap='none', undo=False)
    t10_send_entry.grid(row=0, column=0, sticky='nsew', padx=(4, 6), pady=4)
    t10_send_entry.bind('<Return>', lambda e: _t10_send())
    # Shift+Enter 换行 (单行一般不需要, 但保留)
    t10_send_entry.bind('<Shift-Return>', lambda e: None)

    # 发送按钮 (右侧醒目大按钮)
    t10_send_btn = ttk.Button(send_row, text='▶ 发送',
                              command=lambda: _t10_send(),
                              style='Accent.TButton')
    t10_send_btn.grid(row=0, column=1, sticky='nse', padx=(0, 4), pady=4,
                       ipady=4)

    # 第 2 行: (文件操作按钮已移至状态栏最右侧, 此行不再使用)
    # (留空, 仅保留 grid 行配置以防布局错位)

    # =================================================================
    # (Row 3 已删除 - 文件/导出/清屏 已合并到 send_row 第 3 行)
    # (Row 3 状态栏在下面)
    # =================================================================

    # =================================================================
    # Row 3: 状态栏 (右侧带 ⚙ 串口设置 按钮)
    # =================================================================
    sbar = tk.Frame(t10, bg=C['card'], highlightbackground=C['bd'],
                    highlightthickness=1, bd=0)
    sbar.grid(row=3, column=0, sticky='ew', padx=12, pady=(0, 8))

    dot = tk.Canvas(sbar, width=10, height=10, bg=C['card'],
                    highlightthickness=0, bd=0)
    dot.create_oval(2, 2, 8, 8, fill=C['red'], outline='')
    dot.pack(side='left', padx=(14, 6), pady=8)

    ttk.Label(sbar, textvariable=t10_status, font=(F, 9, 'bold'),
              foreground=C['fg']).pack(side='left', padx=(0, 16), pady=8)

    ttk.Separator(sbar, orient='vertical').pack(side='left', fill='y', padx=4)

    info_text = tk.StringVar(value='端口: --  波特率: 115200  '
                                   '数据位: 8  停止位: 1  校验: None')
    ttk.Label(sbar, textvariable=info_text, font=(F, 9),
              foreground=C['sub']).pack(side='left', padx=(4, 16), pady=8)

    ttk.Separator(sbar, orient='vertical').pack(side='left', fill='y', padx=4)

    t10_rx_label = tk.StringVar(value='Rx: 0')
    t10_tx_label = tk.StringVar(value='Tx: 0')
    ttk.Label(sbar, textvariable=t10_rx_label, font=(F, 9),
              foreground=C['sub']).pack(side='left', padx=(4, 8), pady=8)
    ttk.Label(sbar, textvariable=t10_tx_label, font=(F, 9),
              foreground=C['sub']).pack(side='left', padx=(0, 8), pady=8)

    ttk.Separator(sbar, orient='vertical').pack(side='left', fill='y', padx=4)

    for _v in [t10_cts_var, t10_dsr_var, t10_dcd_var, t10_ri_var]:
        ttk.Label(sbar, textvariable=_v, font=(F, 9),
                  foreground=C['sub']).pack(side='left', padx=(0, 6), pady=8)

    # 最右: 操作按钮区 (串口设置 / 清屏 / 发送文件)
    # 顺序从右往左: 串口设置 | 清屏 | 发送文件
    # (⚙ 串口设置 放最右, 方便一键访问; 📁 发送文件 放最左)
    ttk.Separator(sbar, orient='vertical').pack(side='right', fill='y', padx=4)
    ttk.Button(sbar, text='⚙ 串口设置', style='Accent.TButton',
               command=lambda: _t10_open_settings()).pack(
        side='right', padx=(0, 4), pady=6)
    ttk.Button(sbar, text='🧹 清屏', style='Small.TButton',
               command=lambda: _t10_clear_rx()).pack(
        side='right', padx=(0, 4), pady=6)
    ttk.Button(sbar, text='📁 发送文件', style='Small.TButton',
               command=lambda: _t10_send_file()).pack(
        side='right', padx=(0, 4), pady=6)


    def _goto_con_tab():
        # 不再使用 (已无底部 Tab)
        pass

    # (已移除"串口设置"跳转按钮, 所有参数已直接显示在主界面)

    # =================================================================
    # 工具函数
    # =================================================================
    def _t10_copy_to_clip(text):
        try:
            root.clipboard_clear()
            root.clipboard_append(text)
            root.update()
        except Exception:
            pass

    def _t10_toast(msg):
        old = t10_status.get()
        t10_status.set(f'✓ {msg}')
        root.after(2000, lambda: t10_status.set(old))

    def _t10_reset_defaults():
        t10_baud.set('115200')
        t10_data.set('8')
        t10_stop.set('1')
        t10_parity.set('None')
        t10_flow.set('None')
        t10_hex_disp.set(False)
        t10_latest.set(True)
        t10_timestamp.set(False)
        t10_autoscroll.set(True)
        t10_hex_send.set(False)
        t10_append_rn.set(True)
        t10_escape.set(True)
        t10_encoding.set('UTF-8')
        t10_timed_enable.set(False)
        t10_timed_ms.set('1000')
        _t10_update_info()
        _t10_toast('已重置为默认设置')

    def _t10_update_info():
        if t10_ser and t10_ser.is_open:
            port = t10_port.get()
        else:
            port = '--'
        info_text.set(
            f'端口: {port}  波特率: {t10_baud.get()}  '
            f'数据位: {t10_data.get()}  '
            f'停止位: {t10_stop.get()}  校验: {t10_parity.get()}')

    # =================================================================
    # 串口设置弹窗
    # =================================================================
    _t10_settings_win = None  # 单例: 避免重复打开

    def _t10_open_settings():
        nonlocal _t10_settings_win
        if _t10_settings_win is not None and _t10_settings_win.winfo_exists():
            _t10_settings_win.deiconify()
            _t10_settings_win.lift()
            _t10_settings_win.focus_force()
            return

        win = tk.Toplevel(root)
        win.title('串口设置')
        # 在 geometry 之前先禁用调整 (Windows 上更可靠)
        win.resizable(False, False)
        win.geometry('600x520')
        win.transient(root)
        # 二次确认: 通过 wm_resizable 强制设置, 避免主题/重绘时重置
        try:
            win.wm_resizable(False, False)
        except Exception:
            pass
        # 关闭时清理引用
        def _on_close():
            nonlocal _t10_settings_win
            try:
                win.destroy()
            finally:
                _t10_settings_win = None
        win.protocol('WM_DELETE_WINDOW', _on_close)
        _t10_settings_win = win

        # 弹窗主容器
        main = ttk.Frame(win, style='TFrame', padding=12)
        main.pack(fill='both', expand=True)

        # ── 分组 0: 串口连接 (Port / Baud / 打开串口) ──
        gp_conn = ttk.LabelFrame(main, text=' 串口连接 ')
        gp_conn.pack(fill='x', pady=(0, 8))
        for c in range(8):
            gp_conn.grid_columnconfigure(c, weight=0)

        ttk.Label(gp_conn, text='端口', font=(F, 9, 'bold'),
                  foreground=C['fg']).grid(row=0, column=0, padx=(10, 4),
                                            pady=8, sticky='w')
        # 注意: 用 _win_port_cb 本地名, 不要覆盖外层 t10_port_cb (会破坏外层函数引用)
        _win_port_cb = ttk.Combobox(gp_conn, textvariable=t10_port,
                                    state='readonly' if _HAS_SERIAL else 'disabled',
                                    font=(F, 10), width=10)
        _win_port_cb.grid(row=0, column=1, padx=(0, 4))
        ttk.Button(gp_conn, text='↻', width=2, style='Small.TButton',
                   command=lambda: _t10_refresh_ports()).grid(
            row=0, column=2, padx=(0, 12))

        ttk.Label(gp_conn, text='波特率', font=(F, 9, 'bold'),
                  foreground=C['fg']).grid(row=0, column=3, padx=(0, 4),
                                            pady=8, sticky='w')
        ttk.Combobox(gp_conn, textvariable=t10_baud,
                     values=['9600','19200','38400','57600','115200',
                             '230400','460800','921600','1000000',
                             '2000000','3000000', '自定义'],
                     state='readonly', font=(F, 10), width=10).grid(
            row=0, column=4, padx=(0, 12))

        # 打开串口按钮 (放在弹窗里, 用本地名避免覆盖外层 t10_open_btn)
        _win_open_btn = ttk.Button(gp_conn, text='⛔ 打开串口',
                                   command=lambda: _t10_toggle(),
                                   style='Accent.TButton', width=12)
        _win_open_btn.grid(row=0, column=5, padx=(0, 10), sticky='w')

        # ── 分组 1: 串口参数 (数据/停止/校验/流控) ──
        gp1 = ttk.LabelFrame(main, text=' 串口参数 ')
        gp1.pack(fill='x', pady=(0, 8))
        for c in range(8):
            gp1.grid_columnconfigure(c, weight=0)

        ttk.Label(gp1, text='数据位', font=(F, 9),
                  foreground=C['sub']).grid(row=0, column=0, padx=(10, 4),
                                             pady=8, sticky='w')
        ttk.Combobox(gp1, textvariable=t10_data, values=['5','6','7','8'],
                     state='readonly', font=(F, 10), width=5).grid(
            row=0, column=1, padx=(0, 12))
        ttk.Label(gp1, text='停止位', font=(F, 9),
                  foreground=C['sub']).grid(row=0, column=2, padx=(0, 4),
                                             pady=8, sticky='w')
        ttk.Combobox(gp1, textvariable=t10_stop, values=['1','1.5','2'],
                     state='readonly', font=(F, 10), width=5).grid(
            row=0, column=3, padx=(0, 12))
        ttk.Label(gp1, text='校验', font=(F, 9),
                  foreground=C['sub']).grid(row=0, column=4, padx=(0, 4),
                                             pady=8, sticky='w')
        ttk.Combobox(gp1, textvariable=t10_parity,
                     values=['None','Even','Odd','Mark','Space'],
                     state='readonly', font=(F, 10), width=7).grid(
            row=0, column=5, padx=(0, 12))
        ttk.Label(gp1, text='流控', font=(F, 9),
                  foreground=C['sub']).grid(row=0, column=6, padx=(0, 4),
                                             pady=8, sticky='w')
        ttk.Combobox(gp1, textvariable=t10_flow,
                     values=['None','RTS/CTS','XON/XOFF'],
                     state='readonly', font=(F, 10), width=10).grid(
            row=0, column=7, padx=(0, 10), sticky='ew')

        # ── 分组 2: 驱动安装 ──
        gp2 = ttk.LabelFrame(main, text=' 驱动安装 (USB-串口芯片) ')
        gp2.pack(fill='x', pady=(0, 8))
        ttk.Label(gp2, text='将对应驱动 .inf/.exe 放入子目录后点击安装:',
                  font=(F, 9), foreground=C['sub']).grid(
            row=0, column=0, columnspan=3, sticky='w', padx=10, pady=(8, 4))
        ttk.Button(gp2, text='⚙ 安装 CP210x', width=14,
                   style='Small.TButton',
                   command=lambda: _t10_auto_install_driver('CP210x', 'cp210x')
                   ).grid(row=1, column=0, padx=(10, 6), pady=(0, 8))
        ttk.Button(gp2, text='⚙ 安装 CH340/CH341', width=14,
                   style='Small.TButton',
                   command=lambda: _t10_auto_install_driver('CH340/CH341', 'ch340')
                   ).grid(row=1, column=1, padx=(0, 6), pady=(0, 8))
        ttk.Button(gp2, text='⚙ 安装 FT232', width=14,
                   style='Small.TButton',
                   command=lambda: _t10_auto_install_driver('FT232', 'ft232')
                   ).grid(row=1, column=2, padx=(0, 10), pady=(0, 8))

        # ── 分组 3: DTR / RTS 手动控制 ──
        gp3 = ttk.LabelFrame(main, text=' DTR / RTS 手动控制 ')
        gp3.pack(fill='x', pady=(0, 8))
        ttk.Label(gp3, text='仅在已连接时生效 (用于复位/进入 Bootloader)',
                  font=(F, 9), foreground=C['sub']).grid(
            row=0, column=0, columnspan=4, sticky='w', padx=10, pady=(6, 4))
        ttk.Checkbutton(gp3, text='DTR', variable=t10_dtr_on,
                        command=lambda: _t10_set_dtr_rts(),
                        style='TCheckbutton').grid(
            row=1, column=0, padx=(10, 12), pady=(0, 8), sticky='w')
        ttk.Checkbutton(gp3, text='RTS', variable=t10_rts_on,
                        command=lambda: _t10_set_dtr_rts(),
                        style='TCheckbutton').grid(
            row=1, column=1, padx=(0, 12), pady=(0, 8), sticky='w')
        ttk.Label(gp3, text='提示: 切换 RTS/DTR 可触发 ESP32/STM32 进入下载模式',
                  font=(F, 8), foreground=C['sub']).grid(
            row=1, column=2, columnspan=2, sticky='w', padx=(4, 10), pady=(0, 8))

        # ── 分组 4: 当前参数摘要 ──
        gp4 = ttk.LabelFrame(main, text=' 当前参数 ')
        gp4.pack(fill='x', pady=(0, 8))
        _summary_text = tk.StringVar()
        def _refresh_summary():
            _summary_text.set(
                f'端口: {t10_port.get() or "--"}    '
                f'波特率: {t10_baud.get()}    '
                f'数据位: {t10_data.get()}    '
                f'停止位: {t10_stop.get()}    '
                f'校验: {t10_parity.get()}    '
                f'流控: {t10_flow.get()}')
        _refresh_summary()
        ttk.Label(gp4, textvariable=_summary_text, font=(F, 9),
                  foreground=C['fg']).pack(padx=10, pady=8, anchor='w')
        # 主界面变量变化时同步
        for _v in (t10_port, t10_baud, t10_data, t10_stop, t10_parity, t10_flow):
            _v.trace_add('write', lambda *a: _refresh_summary())

        # ── 底部按钮 ──
        btn_bar = ttk.Frame(main, style='TFrame')
        btn_bar.pack(fill='x', pady=(8, 0))
        ttk.Button(btn_bar, text='🔄 恢复默认',
                   command=lambda: _t10_reset_defaults(),
                   style='Small.TButton').pack(side='left', padx=(0, 6))
        ttk.Button(btn_bar, text='关闭',
                   command=_on_close,
                   style='Accent.TButton').pack(side='right')

        # ── 终极防调整: 布局完成后再次禁用 resizable
        # (某些 ttk 主题在子控件初始化时会重置窗口属性)
        win.update_idletasks()
        win.resizable(False, False)
        try:
            win.wm_resizable(False, False)
        except Exception:
            pass
        # 强制固定窗口尺寸 (用户硬拖拽时也会被拉回)
        win.minsize(600, 520)
        win.maxsize(600, 520)

    # =================================================================
    # 驱动安装
    # =================================================================
    _DRV_DIR = (os.path.join(getattr(_sys, '_MEIPASS', ''), 'serial_drivers')
                if getattr(_sys, '_MEIPASS', '')
                else os.path.join(_PROJECT_ROOT, 'serial_drivers'))

    def _t10_auto_install_driver(chip_name, subdir):
        d = os.path.join(_DRV_DIR, subdir)
        if not os.path.isdir(d):
            messagebox.showinfo('未找到驱动',
                f'请将 {chip_name} 驱动文件(.inf 或 .exe)放到:\n'
                f'  {d}\n\n然后重新点击安装。')
            return
        files = os.listdir(d)
        inf_file = next((f for f in files if f.lower().endswith('.inf')), None)
        exe_file = next((f for f in files
                        if f.lower().endswith(('.exe', '.msi'))), None)
        if not inf_file and not exe_file:
            messagebox.showinfo('未找到驱动',
                f'目录存在但无 .inf 或 .exe:\n  {d}\n\n'
                f'请放入 {chip_name} 驱动文件后重试。')
            return
        if inf_file:
            inf_path = os.path.join(d, inf_file)
            try:
                r = subprocess.run(
                    ['pnputil', '/add-driver', inf_path, '/install'],
                    capture_output=True, text=True, timeout=60)
                if r.returncode == 0:
                    messagebox.showinfo('安装成功',
                        f'{chip_name} 驱动安装成功!\n请重新插拔 USB 设备。')
                else:
                    if exe_file:
                        subprocess.Popen([os.path.join(d, exe_file)], shell=True)
                        messagebox.showinfo('提示', 'pnputil 失败，已启动安装程序。')
                    else:
                        messagebox.showerror('安装失败',
                            f'pnputil 返回:\n{(r.stderr or r.stdout)[:300]}')
            except FileNotFoundError:
                os.startfile(d) if _sys.platform == 'win32' else None
                messagebox.showinfo('提示', f'请手动安装:\n{inf_path}')
            except Exception as e:
                messagebox.showerror('错误', str(e))
        elif exe_file:
            exe_path = os.path.join(d, exe_file)
            try:
                subprocess.Popen([exe_path], shell=True)
                messagebox.showinfo('提示',
                    f'已启动 {chip_name} 驱动安装程序。\n'
                    f'请按向导完成安装后重新插拔 USB。')
            except Exception as e:
                messagebox.showerror('错误', str(e))

    # =================================================================
    # 收发逻辑
    # =================================================================
    def _t10_safe_widget(name):
        """安全访问可能已被销毁的 widget, 返回 None 如果不存在"""
        try:
            w = eval(name)
            if w and hasattr(w, 'winfo_exists') and w.winfo_exists():
                return w
        except Exception:
            pass
        return None

    def _t10_refresh_ports():
        if not _HAS_SERIAL:
            return
        try:
            ports = [p.device for p in serial.tools.list_ports.comports()]
        except Exception:
            ports = []
        # ── 添加虚拟测试端口 ──
        ports.append('[测试] 虚拟设备 (socket://localhost:9876)')
        cb = _t10_safe_widget('t10_port_cb')
        if cb is not None:
            try:
                cb['values'] = ports or ['(无可用串口)']
            except Exception:
                pass
        if ports and not t10_port.get():
            t10_port.set(ports[0])

    def _t10_toggle():
        if t10_ser and t10_ser.is_open:
            _t10_close()
        else:
            _t10_open()

    def _t10_open():
        nonlocal t10_ser, t10_reader_job
        if not _HAS_SERIAL:
            messagebox.showerror('缺少依赖',
                '需要 pyserial 库。请执行:\n    pip install pyserial')
            return
        port_raw = t10_port.get().strip()
        if not port_raw:
            messagebox.showerror('错误', '请选择串口')
            return
        # ── 提取实际 port (虚拟端口格式: [测试] 虚拟设备 (socket://host:port)) ──
        import re as _re
        m = _re.search(r'\((socket://[^)]+)\)', port_raw)
        if m:
            port = m.group(1)
        else:
            port = port_raw

        try:
            parity_map = {'None': 'N', 'Even': 'E', 'Odd': 'O',
                          'Mark': 'M', 'Space': 'S'}
            if port.startswith('socket://'):
                t10_ser = serial.serial_for_url(port, do_not_open=True)
                t10_ser.baudrate = int(t10_baud.get())
                t10_ser.timeout = 0.05
                t10_ser.open()
            else:
                t10_ser = serial.Serial(
                    port=port,
                    baudrate=int(t10_baud.get()),
                bytesize=int(t10_data.get()),
                stopbits=float(t10_stop.get()),
                parity=parity_map.get(t10_parity.get(), 'N'),
                timeout=0.05,
            )
            t10_ser.reset_input_buffer()
            t10_ser.reset_output_buffer()
            t10_ser.dtr = t10_dtr_on.get()
            t10_ser.rts = t10_rts_on.get()
        except Exception as e:
            messagebox.showerror('打开失败', str(e))
            t10_ser = None
            return

        # 安全更新 UI (控件可能存在于弹窗或主界面, 任一位置)
        btn = _t10_safe_widget('t10_open_btn')
        if btn is not None:
            try:
                btn.config(text='⛔ 关闭串口', style='Success.TButton')
            except Exception:
                pass
        cb = _t10_safe_widget('t10_port_cb')
        if cb is not None:
            try:
                cb.config(state='disabled')
            except Exception:
                pass
        t10_status.set(f'● 已连接 {port} @ {t10_baud.get()}')
        try:
            dot.delete('all')
            dot.create_oval(2, 2, 8, 8, fill=C['green'], outline='')
        except Exception:
            pass
        t10_rx_buf = b''
        t10_rx_total = 0
        t10_tx_total = 0
        _t10_update_counts()
        _t10_update_signals()
        _t10_update_info()
        _t10_start_reader()
        # 打开串口后: 接收区光标归零, 输入起点设在1.0
        t10_rx_text.mark_set('insert', '1.0')
        t10_input_start_mark = '1.0'
        t10_rx_text.focus_set()

    def _t10_close():
        nonlocal t10_ser, t10_reader_job
        if t10_reader_job:
            root.after_cancel(t10_reader_job)
            t10_reader_job = None
        if t10_ser and t10_ser.is_open:
            try:
                t10_ser.close()
            except Exception:
                pass
        t10_ser = None
        # 安全更新 UI
        btn = _t10_safe_widget('t10_open_btn')
        if btn is not None:
            try:
                btn.config(text='⛔ 打开串口', style='Accent.TButton')
            except Exception:
                pass
        cb = _t10_safe_widget('t10_port_cb')
        if cb is not None and _HAS_SERIAL:
            try:
                cb.config(state='readonly')
            except Exception:
                pass
        t10_status.set('● 未连接')
        try:
            dot.delete('all')
            dot.create_oval(2, 2, 8, 8, fill=C['red'], outline='')
        except Exception:
            pass
        t10_dtr_on.set(False)
        t10_rts_on.set(False)
        t10_cts_var.set('CTS ○')
        t10_dsr_var.set('DSR ○')
        t10_dcd_var.set('DCD ○')
        t10_ri_var.set('RI  ○')
        _t10_stop_timer()
        t10_timed_enable.set(False)
        _t10_update_info()

    def _t10_set_dtr_rts():
        if t10_ser and t10_ser.is_open:
            try:
                t10_ser.dtr = t10_dtr_on.get()
                t10_ser.rts = t10_rts_on.get()
            except Exception:
                pass

    def _t10_update_signals():
        if not t10_ser or not t10_ser.is_open:
            return
        try:
            t10_cts_var.set(f'CTS ●' if t10_ser.cts else 'CTS ○')
            t10_dsr_var.set(f'DSR ●' if t10_ser.dsr else 'DSR ○')
            t10_dcd_var.set(f'DCD ●' if t10_ser.cd  else 'DCD ○')
            t10_ri_var.set(f'RI  ●' if t10_ser.ri  else 'RI  ○')
        except Exception:
            pass

    def _t10_start_reader():
        nonlocal t10_reader_job
        _sig_counter = 0

        def _read_loop():
            nonlocal t10_reader_job, _sig_counter
            try:
                if t10_ser and t10_ser.is_open:
                    data = t10_ser.read(t10_ser.in_waiting or 1)
                    if data:
                        root.after(0, lambda d=data: _t10_on_rx(d))
                    _sig_counter += 1
                    if _sig_counter >= 25:
                        _sig_counter = 0
                        root.after(0, lambda: _t10_update_signals())
            except (serial.SerialException, OSError):
                root.after(0, lambda: _t10_handle_error())
                return
            t10_reader_job = root.after(20, _read_loop)

        t10_reader_job = root.after(20, _read_loop)

    def _t10_on_rx(data):
        nonlocal t10_rx_buf, t10_rx_total, t10_packet_pending
        t10_rx_buf += data
        t10_rx_total += len(data)
        _t10_update_counts()

        if not t10_packet_pending:
            t10_packet_pending = True
            root.after(80, _t10_flush_packet)

    def _t10_flush_packet():
        nonlocal t10_rx_buf, t10_packet_pending, t10_input_start_mark, t10_password_mode
        t10_packet_pending = False
        if not t10_rx_buf:
            return

        data = t10_rx_buf
        t10_rx_buf = b''

        if t10_timestamp.get():
            now = datetime.datetime.now()
            ts = now.strftime('[%H:%M:%S.') + f'{now.microsecond // 1000:03d}]'
            t10_rx_text.insert('end', ts + ' ', 'ts')

        decoded_text = ''
        if t10_hex_disp.get():
            hex_str = ' '.join(f'{b:02X}' for b in data)
            t10_rx_text.insert('end', hex_str + '\n', 'hex')
        else:
            try:
                text = data.decode(t10_encoding.get(), errors='replace')
            except Exception:
                text = data.decode('latin-1', errors='replace')
            decoded_text = text  # 保存解码文本用于密码检测
            # ── 逐字符处理控制字符: \r=换行, \n=换行, \r\n=一个换行, \b=退格 ──
            i = 0
            n = len(text)
            _buf = []
            def _flush():
                nonlocal _buf
                if _buf:
                    t10_rx_text.insert('insert', ''.join(_buf))
                    _buf = []
            while i < n:
                ch = text[i]
                if ch == '\r':
                    _flush()
                    # \r 作为换行: 插入新行, 如果后面紧跟 \n 就跳过它
                    t10_rx_text.insert('insert', '\n')
                    if i + 1 < n and text[i + 1] == '\n':
                        i += 1  # skip \n after \r
                    i += 1
                elif ch == '\n':
                    _flush()
                    t10_rx_text.insert('insert', '\n')
                    i += 1
                elif ch == '\b':
                    _flush()
                    try:
                        t10_rx_text.delete('insert -1c', 'insert')
                    except tk.TclError:
                        pass
                    i += 1
                else:
                    _buf.append(ch)
                    i += 1
            _flush()
            # ── 自动识别密码提示: 下次输入用 * 隐藏 ──
            if re.search(r'(?i)(password|passwd|passcode|密钥|密码|PIN)\s*[:：]', decoded_text):
                t10_password_mode = True

        t10_rx_text.see('end')  # 自动滚动
        # ── 标记输入起点: 最后一行起始位置 ──
        last_nl = t10_rx_text.index('end-1l linestart')
        if t10_rx_text.get(last_nl, 'end-1c').strip() == '':
            t10_input_start_mark = last_nl  # 最后一行为空行, 这就是输入区
        else:
            t10_input_start_mark = t10_rx_text.index('end-1c')
        t10_rx_text.mark_set('insert', t10_input_start_mark)
        _t10_lock_history()
        _t10_write_log('Rx', data)  # 写入日志 (如已开启)

    def _t10_clear_rx():
        nonlocal t10_rx_total, t10_input_start_mark
        t10_rx_text.delete('1.0', 'end')
        t10_rx_text.tag_remove('hist_lock', '1.0', 'end')
        t10_input_start_mark = '1.0'
        t10_rx_text.mark_set('insert', '1.0')
        t10_rx_text.focus_set()
        t10_rx_total = 0
        _t10_update_counts()

    def _t10_toggle_auto_log():
        """复选框回调: 勾选时弹文件选择, 取消勾选时关闭文件句柄"""
        nonlocal t10_log_fp, t10_log_path
        if t10_auto_log.get():
            # 勾选 -> 让用户选保存位置
            default_name = ('serial_log_' +
                            datetime.datetime.now().strftime('%Y%m%d_%H%M%S') +
                            '.log')
            fp = filedialog.asksaveasfilename(
                title='选择日志保存路径',
                defaultextension='.log',
                initialfile=default_name,
                filetypes=[('日志文件', '*.log'),
                           ('文本文件', '*.txt'),
                           ('所有文件', '*.*')])
            if not fp:
                # 用户取消 -> 回退到不勾选
                t10_auto_log.set(False)
                return
            try:
                t10_log_fp = open(fp, 'a', encoding='utf-8')
                t10_log_path = fp
                # 写文件头 (注释行, 方便后期回溯会话)
                t10_log_fp.write(
                    f'# FPGA Toolbox Serial Log\n'
                    f'# Started: {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}\n'
                    f'# Port: {t10_port.get() or "--"}  '
                    f'Baud: {t10_baud.get()}  '
                    f'Data: {t10_data.get()}{t10_stop.get()}  '
                    f'Parity: {t10_parity.get()}\n'
                    f'# ---\n')
                t10_log_fp.flush()
                _t10_toast(f'📝 已开启日志: {os.path.basename(fp)}')
            except Exception as e:
                messagebox.showerror('打开日志失败', str(e))
                t10_log_fp = None
                t10_log_path = ''
                t10_auto_log.set(False)
        else:
            # 取消勾选 -> 关闭文件
            if t10_log_fp:
                try:
                    t10_log_fp.write(
                        f'# Closed: {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}\n')
                    t10_log_fp.close()
                except Exception:
                    pass
                t10_log_fp = None
                t10_log_path = ''
                _t10_toast('📝 日志已关闭')

    def _t10_write_log(direction, data):
        """把一条 [Rx]/[Tx] 写入日志文件 (已开启时)"""
        if not t10_log_fp or t10_log_fp.closed:
            return
        try:
            ts = datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S') + \
                 f'.{datetime.datetime.now().microsecond // 1000:03d}'
            if direction == 'Tx' and t10_hex_send.get():
                content = ' '.join(f'{b:02X}' for b in data)
            elif t10_hex_disp.get():
                content = ' '.join(f'{b:02X}' for b in data)
            else:
                try:
                    content = data.decode(t10_encoding.get(), errors='replace')
                except Exception:
                    content = data.decode('latin-1', errors='replace')
            # 一行一条, \n 替换为空格避免日志里多行
            content = content.replace('\r', '').replace('\n', '\\n')
            t10_log_fp.write(f'[{ts}] [{direction}] {content}\n')
            t10_log_fp.flush()
        except Exception:
            # 写失败 -> 静默关闭, 避免刷屏
            try:
                t10_log_fp.close()
            except Exception:
                pass



    def _t10_apply_escape(text):
        if not t10_escape.get():
            return text
        text = text.replace('\\r', '\r').replace('\\n', '\n')\
                   .replace('\\t', '\t').replace('\\0', '\0')
        def _hex_repl(m):
            try:
                return chr(int(m.group(1), 16))
            except Exception:
                return m.group(0)
        text = re.sub(r'\\x([0-9a-fA-F]{2})', _hex_repl, text)
        def _oct_repl(m):
            try:
                return chr(int(m.group(1), 8))
            except Exception:
                return m.group(0)
        text = re.sub(r'\\([0-7]{1,3})', _oct_repl, text)
        return text

    def _t10_send(silent=False):
        if not t10_ser or not t10_ser.is_open:
            if not silent:
                messagebox.showinfo('提示', '请先打开串口')
            return
        raw = t10_send_entry.get('1.0', 'end-1c')
        if not raw and not t10_append_rn.get():
            return
        raw = _t10_apply_escape(raw)
        try:
            if t10_hex_send.get():
                hex_str = re.sub(r'[\s,;]+', ' ', raw).strip()
                data = bytes.fromhex(hex_str.replace(' ', ''))
            else:
                data = raw.encode(t10_encoding.get(), errors='replace')
        except ValueError:
            messagebox.showerror('格式错误',
                'Hex 格式错误，请使用 "AA BB 0D" 格式')
            return

        # 自动换行: 勾选后固定追加 \r\n (简化: 不再提供后缀选项)
        if t10_append_rn.get():
            data += b'\r\n'

        try:
            t10_ser.write(data)
            nonlocal t10_tx_total
            t10_tx_total += len(data)
            _t10_update_counts()
            _t10_log_to_box(data, is_tx=True, is_hex=t10_hex_send.get())
            # 不清空发送框 — 保留内容方便重复发送
        except (serial.SerialException, OSError) as e:
            messagebox.showerror('发送失败', str(e))
            _t10_close()

    def _t10_log_to_box(data, is_tx=True, is_hex=False):
        nonlocal t10_input_start_mark
        """向数据框写入一条发送记录 (带 [Tx] 标签, 仅发送框触发)"""
        # 前缀 (发送框走这里, 带标签)
        prefix = '[Tx] ' if is_tx else '[Rx] '
        tag = 'tx_tag' if is_tx else 'rx_tag'
        t10_rx_text.insert('end', prefix, tag)
        # 内容
        if is_hex:
            text = ' '.join(f'{b:02X}' for b in data)
        else:
            try:
                text = data.decode(t10_encoding.get(), errors='replace')
            except Exception:
                text = data.decode('latin-1', errors='replace')
        t10_rx_text.insert('end', text)
        t10_rx_text.see('end')
        # ── 更新输入起点 + 终端化 ──
        t10_input_start_mark = t10_rx_text.index('end-1c')
        t10_rx_text.mark_set('insert', t10_input_start_mark)
        _t10_lock_history()
        # 写入日志 (如已开启)
        if is_tx:
            _t10_write_log('Tx', data)

    def _t10_toggle_timer():
        nonlocal t10_timed_job
        if t10_timed_enable.get():
            _t10_start_timer()
        else:
            _t10_stop_timer()

    def _t10_start_timer():
        nonlocal t10_timed_job
        _t10_stop_timer()
        try:
            interval = max(50, int(t10_timed_ms.get()))
        except ValueError:
            interval = 1000
            t10_timed_ms.set('1000')

        def _timed_loop():
            nonlocal t10_timed_job
            if t10_ser and t10_ser.is_open and t10_timed_enable.get():
                _t10_send(silent=True)
                t10_timed_job = root.after(interval, _timed_loop)

        t10_timed_job = root.after(interval, _timed_loop)

    def _t10_stop_timer():
        nonlocal t10_timed_job
        if t10_timed_job:
            root.after_cancel(t10_timed_job)
            t10_timed_job = None

    def _t10_update_counts():
        t10_rx_label.set(f'Rx: {t10_rx_total:,}')
        t10_tx_label.set(f'Tx: {t10_tx_total:,}')

    def _t10_handle_error():
        messagebox.showwarning('串口断开', '串口连接异常断开')
        _t10_close()
        _t10_update_counts()

    def _t10_send_file():
        if not t10_ser or not t10_ser.is_open:
            messagebox.showinfo('提示', '请先打开串口')
            return
        fp = filedialog.askopenfilename(
            title='选择要发送的文件',
            filetypes=[('所有文件', '*.*'),
                       ('二进制文件', '*.bin'),
                       ('文本文件', '*.txt'),
                       ('Hex 文件', '*.hex')])
        if not fp:
            return
        try:
            with open(fp, 'rb') as f:
                data = f.read()
        except Exception as e:
            messagebox.showerror('读取失败', str(e))
            return
        if not data:
            messagebox.showinfo('提示', '文件为空')
            return
        if len(data) > 1024 * 1024:
            if not messagebox.askyesno('确认',
                f'文件大小 {len(data):,} 字节 ({len(data)/1024/1024:.1f} MB)\n'
                f'发送可能需要较长时间，确认发送？'):
                return
        try:
            chunk_size = 4096
            sent = 0
            for i in range(0, len(data), chunk_size):
                chunk = data[i:i+chunk_size]
                t10_ser.write(chunk)
                sent += len(chunk)
            nonlocal t10_tx_total
            t10_tx_total += sent
            _t10_update_counts()
            _t10_log_to_box(
                f'📁 {os.path.basename(fp)} ({sent:,} 字节)\n'.encode(),
                is_tx=True, is_hex=False)
        except (serial.SerialException, OSError) as e:
            messagebox.showerror('发送失败', str(e))
            _t10_close()

    # --- 样式标签 ---
    t10_rx_text.tag_config('ts', foreground=C['sub'], font=(M, 8))
    t10_rx_text.tag_config('hex', foreground=C['blue'], font=(M, 10))
    t10_rx_text.tag_config('rx_tag', foreground='#16a34a',
                           font=(M, 10, 'bold'))  # 接收前缀: 绿色
    t10_rx_text.tag_config('tx_tag', foreground='#ea580c',
                           font=(M, 10, 'bold'))  # 发送前缀: 橙色

    # --- 初始化 ---
    if _HAS_SERIAL:
        _t10_refresh_ports()
        _t10_update_info()
    else:
        t10_port_cb['values'] = ['(pyserial 未安装)']
        t10_port.set('(pyserial 未安装)')
        t10_status.set('⚠ pyserial 未安装')
        hint = _SERIAL_HINT or _SERIAL_INSTALL_ERR.strip() or '(无详细信息)'
        t10_rx_text.insert('1.0',
            f'⚠ 串口助手需要 pyserial 库，但当前环境找不到它。\n\n'
            f'Python: {_sys.executable}\n\n'
            f'━━━━━━━━━━━━━━━━━━━━━━━\n'
            f'{hint}\n')
        # ── 终端化: 错误提示一次性写入, 也立即锁住 ──
        _t10_lock_history()

