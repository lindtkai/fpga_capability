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

    # TAB 9 — 分析辅助 (CDC / 时序 / Log)
    # ══════════════════════════════════════
    from src.app_config import get_vivado_bin_dirs as _t9_viv_dirs

    t9 = ttk.Frame(nb, style='TFrame')
    nb.add(t9, text='🔍 分析辅助')
    t9.grid_rowconfigure(1, weight=1)
    t9.grid_columnconfigure(0, weight=1)

    # ── Vivado 路径历史 (两子页共享, 持久化到 ~/.fpga_tool/vivado_paths.json) ──
    _VIVADO_HIST_DIR = os.path.join(os.path.expanduser('~'), '.fpga_tool')
    _VIVADO_HIST_FILE = os.path.join(_VIVADO_HIST_DIR, 'vivado_paths.json')
    _VIVADO_HIST_MAX = 10   # 最多保留 10 条

    def _vivado_hist_load():
        try:
            if os.path.isfile(_VIVADO_HIST_FILE):
                with open(_VIVADO_HIST_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                if isinstance(data, list):
                    return [d for d in data if isinstance(d, str) and d]
        except Exception:
            pass
        return []

    def _vivado_hist_save(items):
        try:
            os.makedirs(_VIVADO_HIST_DIR, exist_ok=True)
            with open(_VIVADO_HIST_FILE, 'w', encoding='utf-8') as f:
                json.dump(items[:_VIVADO_HIST_MAX], f, ensure_ascii=False, indent=2)
        except Exception:
            pass

    def _vivado_hist_add(path, combobox, var):
        """把 path 加进历史, 刷新 combobox 内容"""
        if not path:
            return
        p = os.path.abspath(path)
        items = _vivado_hist_load()
        # 移除旧的同名项, 头插
        items = [x for x in items if os.path.abspath(x) != p]
        items.insert(0, p)
        items = items[:_VIVADO_HIST_MAX]
        _vivado_hist_save(items)
        combobox['values'] = items
        var.set(p)

    def _vivado_hist_del(path, combobox, var):
        if not path:
            return
        p = os.path.abspath(path)
        items = _vivado_hist_load()
        items = [x for x in items if os.path.abspath(x) != p]
        _vivado_hist_save(items)
        combobox['values'] = items
        if var.get() and os.path.abspath(var.get()) == p:
            var.set('')

    aux_nb = ttk.Notebook(t9)
    aux_nb.grid(row=1, column=0, sticky='nsew', padx=8, pady=(4, 8))

    # ═══════════════════════════════════
    # 子页 1 — CDC 检查提示
    # ═══════════════════════════════════
    a1 = ttk.Frame(aux_nb, style='TFrame')
    aux_nb.add(a1, text='  CDC 检查  ')
    a1.grid_columnconfigure(0, weight=1)
    a1.grid_rowconfigure(3, weight=1)

    # CDC 场景数据库
    _CDC_SCENARIOS = [
        ('single_slow2fast', '单 bit 信号 — 慢时钟域 → 快时钟域',
         '推荐方案：双寄存器同步器 (2-FF Synchronizer)',
         '适用条件：目的时钟频率 ≥ 源时钟频率 × 1.5，单 bit 信号。\n'
         'MTBF 取决于时钟频率差和寄存器翻转速率。需添加 ASYNC_REG 约束。\n'
         'Verilog 需使用 `(* ASYNC_REG = "TRUE" *)` 或 XDC 约束。',
         'reg sync_ff1, sync_ff2;\n'
         'always @(posedge clk_dst) begin\n'
         '    {sync_ff2, sync_ff1} <= {sync_ff1, sig_src};\n'
         'end\n'
         'assign sig_dst = sync_ff2;',
         'signal sync_ff1, sync_ff2 : std_logic;\n'
         'process(clk_dst)\n'
         'begin\n'
         '    if rising_edge(clk_dst) then\n'
         '        sync_ff2 <= sync_ff1;\n'
         '        sync_ff1 <= sig_src;\n'
         '    end if;\n'
         'end process;\n'
         'sig_dst <= sync_ff2;'),
        ('single_fast2slow', '单 bit 信号 — 快时钟域 → 慢时钟域',
         '推荐方案：脉冲展宽 + 双寄存器同步器',
         '适用条件：目的时钟频率 < 源时钟频率，脉冲宽度可能 < 目的时钟周期。\n'
         '需要将脉冲展宽到 ≥ 目的时钟周期的 1.5 倍。\n'
         '在源域中检测边沿并翻转 toggle，在目的域同步后检测 toggle 变化。',
         '// 源域：边沿检测 → toggle\n'
         'reg pulse_toggle;\n'
         'always @(posedge clk_src) begin\n'
         '    if (pulse_in) pulse_toggle <= ~pulse_toggle;\n'
         'end\n'
         '// 目的域：2-FF 同步 + 边沿检测\n'
         'reg [2:0] sync_ff;\n'
         'always @(posedge clk_dst) begin\n'
         '    sync_ff <= {sync_ff[1:0], pulse_toggle};\n'
         'end\n'
         'assign pulse_out = sync_ff[2] ^ sync_ff[1];',
         'signal pulse_toggle : std_logic := \'0\';\n'
         '-- 源域\n'
         'process(clk_src)\n'
         'begin\n'
         '    if rising_edge(clk_src) then\n'
         '        if pulse_in = \'1\' then\n'
         '            pulse_toggle <= not pulse_toggle;\n'
         '        end if;\n'
         '    end if;\n'
         'end process;\n'
         '-- 目的域: 2-FF sync + edge detect\n'
         'signal sync_ff : std_logic_vector(2 downto 0);\n'
         'process(clk_dst)\n'
         'begin\n'
         '    if rising_edge(clk_dst) then\n'
         '        sync_ff <= sync_ff(1 downto 0) & pulse_toggle;\n'
         '    end if;\n'
         'end process;\n'
         'pulse_out <= sync_ff(2) xor sync_ff(1);'),
        ('multi_lowbw', '多 bit 数据 — 低速传输',
         '推荐方案：握手协议 (Req/Ack Handshake)',
         '适用条件：数据带宽低，延迟不敏感。\n'
         '发送端置 req，接收端采样后置 ack，发送端见 ack 后撤 req。\n'
         '每条数据都需要 req/ack 来回，效率约 1/3~1/5 时钟周期。',
         '// 发送端\n'
         'reg req, data_valid;\n'
         'always @(posedge clk_src) begin\n'
         '    if (send && !req) begin\n'
         '        data_buf <= data_in;\n'
         '        req <= 1\'b1;\n'
         '    end else if (req && ack_sync) begin\n'
         '        req <= 1\'b0;\n'
         '    end\n'
         'end\n'
         '// 接收端\n'
         'reg [1:0] req_ff;\n'
         'always @(posedge clk_dst) begin\n'
         '    req_ff <= {req_ff[0], req};\n'
         '    if (req_ff[1]) begin\n'
         '        data_out <= data_buf;\n'
         '        ack <= 1\'b1;\n'
         '    end else ack <= 1\'b0;\n'
         'end\n'
         '// ack 同步回源域 (2-FF)...',
         '-- 发送端\n'
         'process(clk_src)\n'
         'begin\n'
         '    if rising_edge(clk_src) then\n'
         '        if send = \'1\' and req = \'0\' then\n'
         '            data_buf <= data_in;\n'
         '            req <= \'1\';\n'
         '        elsif req = \'1\' and ack_sync = \'1\' then\n'
         '            req <= \'0\';\n'
         '        end if;\n'
         '    end if;\n'
         'end process;\n'
         '-- ack 同步回源域需额外 2-FF...'),
        ('multi_highbw', '多 bit 数据 — 高速传输',
         '推荐方案：异步 FIFO (含格雷码指针)',
         '适用条件：持续高速数据流，对延迟敏感。\n'
         '经典结构：双端口 RAM + 读写指针 + 格雷码转换 + 2-FF 同步。\n'
         '需配合 set_max_delay / set_false_path 约束。',
         '// 写指针 → 格雷码\n'
         'wire [ADDR_W:0] wptr_gray = wptr ^ (wptr >> 1);\n'
         '// 同步到读域\n'
         'reg [ADDR_W:0] rq1_wptr, rq2_wptr;\n'
         'always @(posedge rclk) rq1_wptr <= wptr_gray;\n'
         'always @(posedge rclk) rq2_wptr <= rq1_wptr;\n'
         '// 格雷码 → 二进制\n'
         'function [ADDR_W:0] gray2bin;\n'
         '    input [ADDR_W:0] g;\n'
         '    integer i;\n'
         '    begin\n'
         '        gray2bin = g;\n'
         '        for (i=ADDR_W-1; i>=0; i=i-1)\n'
         '            gray2bin[i] = gray2bin[i+1] ^ g[i];\n'
         '    end\n'
         'endfunction\n'
         '// Empty/Full 判断...',
         '-- 写指针 → 格雷码\n'
         'wptr_gray <= wptr xor (\'0\' & wptr(ADDR_W downto 1));\n'
         '-- 同步到读域 (2-FF)\n'
         'process(rclk)\n'
         'begin\n'
         '    if rising_edge(rclk) then\n'
         '        rq1_wptr <= wptr_gray;\n'
         '        rq2_wptr <= rq1_wptr;\n'
         '    end if;\n'
         'end process;\n'
         '-- Gray→Bin (XOR chain)...'),
        ('reset_sync', '复位同步 — 异步复位同步释放',
         '推荐方案：异步复位同步释放电路',
         '适用条件：外部异步复位输入，内部需同步释放避免亚稳态。\n'
         '复位有效时立即复位 (异步)，释放时被目的时钟同步 (同步释放)。',
         'reg rst_sync1, rst_sync2;\n'
         'always @(posedge clk or negedge rst_n_async) begin\n'
         '    if (!rst_n_async) begin\n'
         '        rst_sync1 <= 1\'b0;\n'
         '        rst_sync2 <= 1\'b0;\n'
         '    end else begin\n'
         '        rst_sync1 <= 1\'b1;\n'
         '        rst_sync2 <= rst_sync1;\n'
         '    end\n'
         'end\n'
         'assign rst_n_sync = rst_sync2;',
         'process(clk, rst_n_async)\n'
         'begin\n'
         '    if rst_n_async = \'0\' then\n'
         '        rst_sync1 <= \'0\';\n'
         '        rst_sync2 <= \'0\';\n'
         '    elsif rising_edge(clk) then\n'
         '        rst_sync1 <= \'1\';\n'
         '        rst_sync2 <= rst_sync1;\n'
         '    end if;\n'
         'end process;\n'
         'rst_n_sync <= rst_sync2;'),
    ]

    # CDC 选择器
    fa1 = ttk.LabelFrame(a1, text=' CDC 场景 ', )
    fa1.grid(row=0, column=0, sticky='ew', padx=10, pady=(8, 4))
    fa1.grid_columnconfigure(1, weight=1)

    a1_scenario = tk.StringVar(value='single_slow2fast')
    a1_combo = ttk.Combobox(fa1, textvariable=a1_scenario,
                            values=[s[0] for s in _CDC_SCENARIOS],
                            state='readonly', font=(F, 10), width=40)
    a1_combo.grid(row=0, column=0, sticky='w', padx=(14, 8), pady=(8, 6))
    ttk.Label(fa1, text=f'← 共 {len(_CDC_SCENARIOS)} 种场景', font=(F, 9),
              foreground=C['sub']).grid(row=0, column=1, sticky='w',
              padx=(0, 14), pady=(8, 6))

    # 推荐说明
    fa1o = ttk.LabelFrame(a1, text=' 推荐方案 ', )
    fa1o.grid(row=1, column=0, sticky='ew', padx=10, pady=4)
    a1_title  = tk.StringVar()
    a1_cond   = tk.StringVar()
    ttk.Label(fa1o, textvariable=a1_title, font=(F, 11, 'bold'),
              foreground=C['blue']).grid(row=0, column=0, sticky='w',
              padx=14, pady=(8, 2))
    ttk.Label(fa1o, textvariable=a1_cond, font=(F, 9),
              foreground=C['sub'], wraplength=700).grid(row=1, column=0,
              sticky='w', padx=14, pady=(0, 8))

    # 代码面板 (Verilog / VHDL)
    a1_nb = ttk.Notebook(a1)
    a1_nb.grid(row=3, column=0, sticky='nsew', padx=10, pady=(4, 8))

    a1_vf = ttk.Frame(a1_nb, style='TFrame')
    a1_vf.grid_rowconfigure(0, weight=1)
    a1_vf.grid_columnconfigure(0, weight=1)
    a1_nb.add(a1_vf, text='  Verilog  ')
    a1_v_text = tk.Text(a1_vf, font=(M, 9), bg=C['ebg'], fg=C['fg'],
                        relief='flat', padx=12, pady=10, wrap='none')
    a1_v_text.grid(row=0, column=0, sticky='nsew')
    a1_v_text.bind('<Key>', lambda e: 'break')
    a1_vs = ttk.Scrollbar(a1_vf, orient='vertical', command=a1_v_text.yview)
    a1_vs.grid(row=0, column=1, sticky='ns')
    a1_v_text.configure(yscrollcommand=a1_vs.set)

    a1_hf = ttk.Frame(a1_nb, style='TFrame')
    a1_hf.grid_rowconfigure(0, weight=1)
    a1_hf.grid_columnconfigure(0, weight=1)
    a1_nb.add(a1_hf, text='  VHDL  ')
    a1_h_text = tk.Text(a1_hf, font=(M, 9), bg=C['ebg'], fg=C['fg'],
                        relief='flat', padx=12, pady=10, wrap='none')
    a1_h_text.grid(row=0, column=0, sticky='nsew')
    a1_h_text.bind('<Key>', lambda e: 'break')
    a1_hs = ttk.Scrollbar(a1_hf, orient='vertical', command=a1_h_text.yview)
    a1_hs.grid(row=0, column=1, sticky='ns')
    a1_h_text.configure(yscrollcommand=a1_hs.set)

    def _cdc_update(*_):
        key = a1_scenario.get()
        for s in _CDC_SCENARIOS:
            if s[0] == key:
                a1_title.set(s[2])
                a1_cond.set(s[3])
                a1_v_text.delete('1.0', 'end')
                a1_v_text.insert('1.0', s[4])
                a1_h_text.delete('1.0', 'end')
                a1_h_text.insert('1.0', s[5])
                break

    a1_combo.bind('<<ComboboxSelected>>', _cdc_update)
    _cdc_update()

    # ═══════════════════════════════════
    # 子页 2 — 时序报告解析
    # ═══════════════════════════════════
    a2 = ttk.Frame(aux_nb, style='TFrame')
    aux_nb.add(a2, text='  时序报告  ')
    a2.grid_columnconfigure(0, weight=1)
    a2.grid_rowconfigure(5, weight=1)   # Treeview
    a2.grid_rowconfigure(6, weight=0)   # path_detail Text (动态显示/隐藏)

    # ── 工程根 + Vivado 路径 (可缺省, 后面手动浏览报告也行) ──
    fa2p = ttk.LabelFrame(a2, text=' 工程信息 (缺报告时自动调 Vivado 生成) ')
    fa2p.grid(row=0, column=0, sticky='ew', padx=10, pady=(8, 4))
    fa2p.grid_columnconfigure(1, weight=1)

    a2_proj = tk.StringVar()                 # Vivado 工程根 (含 .xpr)
    a2_vivado = tk.StringVar()               # vivado.bat / vivado 完整路径
    a2_ver = tk.StringVar()                  # Vivado 版本号 (用于估计 tcl 命令兼容性)

    ttk.Label(fa2p, text='工程路径:', font=(F, 9)).grid(
        row=0, column=0, sticky='w', padx=(14, 4), pady=(6, 2))
    ttk.Entry(fa2p, textvariable=a2_proj, font=(F, 9)).grid(
        row=0, column=1, sticky='ew', padx=2, pady=(6, 2))
    ttk.Button(fa2p, text='浏览',
               command=lambda: (d := filedialog.askdirectory(
                   title='选择 Vivado 工程根目录')) and a2_proj.set(d),
               style='Normal.TButton').grid(row=0, column=2, padx=(4, 14), pady=(6, 2))

    # Vivado 路径 — 来自 ⚙设置 Tab
    ttk.Label(fa2p, text='Vivado 路径:', font=(F, 9)).grid(
        row=1, column=0, sticky='w', padx=(14, 4), pady=(2, 2))
    _a2_viv_var = tk.StringVar()
    _a2_viv_label = ttk.Label(fa2p, textvariable=_a2_viv_var, font=(F, 8))
    _a2_viv_label.grid(row=1, column=1, sticky='w', padx=2, pady=(2, 2))
    _a2_viv_btn = ttk.Button(fa2p, text='⚙ 打开设置', command=lambda: nb.select(t16),
                              style='Small.TButton')

    # 从 Vivado 路径提取版本号 (a2/a3共享)
    def _t9_extract_versions():
        vers = []
        for d in _t9_viv_dirs():
            d = d.replace('\\', '/')
            parts = d.split('/')
            for p in parts:
                if re.match(r'^\d{4}\.\d$', p): vers.append(p); break
        return vers

    def _a2_refresh_viv():
        dirs = _t9_viv_dirs()
        if dirs:
            _a2_viv_var.set(f'✔ 已配置 {len(dirs)} 个 Vivado 路径')
            _a2_viv_label.config(foreground=C['green'])
            a2_vivado.set('')  # 由 _a2_resolve_vivado 按版本匹配
            _a2_viv_btn.grid_remove()
        else:
            _a2_viv_var.set('✘ 未配置 — 请到 ⚙设置 Tab 添加')
            _a2_viv_label.config(foreground=C['red'])
            a2_vivado.set('')
            _a2_viv_btn.grid(row=1, column=2, padx=(4, 14), pady=(2, 2))
        versions = _t9_extract_versions()
        a2_ver_combo['values'] = versions
        # 默认选第一个可用版本, 避免留空时回退到 PATH 随机版本
        if versions and not a2_ver.get().strip():
            a2_ver.set(versions[0])

    ttk.Label(fa2p, text='版本:', font=(F, 9)).grid(
        row=2, column=0, sticky='w', padx=(14, 4), pady=(2, 6))
    a2_ver_combo = ttk.Combobox(fa2p, textvariable=a2_ver, font=(F, 9),
                                 width=10, values=_t9_extract_versions())
    a2_ver_combo.grid(row=2, column=1, sticky='w', padx=2, pady=(2, 6))
    _a2_refresh_viv()  # Combobox 创建后调用
    # 监听工程路径变化 → 自动扫描报告 (带防抖, 500ms)
    _a2_proj_timer = None
    def _a2_on_proj_change(*_):
        nonlocal _a2_proj_timer
        if _a2_proj_timer is not None:
            a2.after_cancel(_a2_proj_timer)
        _a2_proj_timer = a2.after(500, _a2_refresh_reports)
    a2_proj.trace_add('write', _a2_on_proj_change)
    ttk.Label(fa2p, text='  ⓘ 版本决定用哪个 Vivado 生成报告',
              foreground=C['sub'], font=(F, 8)).grid(
        row=2, column=2, sticky='w', padx=(4, 14), pady=(2, 6))

    # 按钮栏: 统一检测/生成 (timing + cdc 一键搞定)
    a2_btn_frame = ttk.Frame(fa2p, style='TFrame')
    a2_btn_frame.grid(row=3, column=0, columnspan=3, sticky='ew', padx=14, pady=(2, 8))

    ttk.Button(a2_btn_frame, text='🔍 检测 / 自动生成报告 (Timing + CDC)',
               command=lambda: _a2_detect_and_gen(),
               style='Accent.TButton').grid(row=0, column=0, sticky='ew')

    # 报告文件选择 (用户自己选)
    a2_path = tk.StringVar()
    a2_report_combo = ttk.Combobox(fa2p, textvariable=a2_path,
        state='readonly', font=(F, 9))
    a2_report_combo.grid(row=4, column=0, columnspan=2, sticky='ew',
                         padx=(14, 4), pady=(2, 2))
    a2_report_combo.bind('<<ComboboxSelected>>', lambda e: _a2_parse())
    ttk.Button(fa2p, text='🔄 刷新解析', command=lambda: _a2_parse(),
               style='Small.TButton').grid(row=4, column=2, padx=(4, 14), pady=(2, 2))

    a2_status = tk.StringVar(value='填写工程路径后自动搜索报告, 或直接点检测生成')
    ttk.Label(fa2p, textvariable=a2_status, foreground=C['sub'],
              font=(F, 8)).grid(row=5, column=0, columnspan=3,
                                sticky='w', padx=14, pady=(0, 6))

    # 摘要行
    fa2s = ttk.LabelFrame(a2, text=' 汇总 ', )
    fa2s.grid(row=2, column=0, sticky='ew', padx=10, pady=4)
    a2_wns = tk.StringVar(value='—')
    a2_tns = tk.StringVar(value='—')
    a2_fail = tk.StringVar(value='—')
    for i, (lbl, var) in enumerate([('WNS (最差负 Slack)', a2_wns),
                                     ('TNS (总负 Slack)', a2_tns),
                                     ('违例路径数', a2_fail)]):
        ttk.Label(fa2s, text=lbl, font=(F, 9),
                  foreground=C['sub']).grid(row=0, column=i*2, sticky='w',
                  padx=(14 if i==0 else 8, 2), pady=(6, 6))
        ttk.Label(fa2s, textvariable=var, font=(M, 10, 'bold'),
                  foreground=C['red']).grid(row=0, column=i*2+1, sticky='w',
                  padx=(0, 14), pady=(6, 6))

    # ── 视图切换工具栏 ──
    a2_view = tk.StringVar(value='timing')  # timing | clock_domain | cdc | path_detail
    fa2v = ttk.Frame(a2, style='TFrame')
    fa2v.grid(row=4, column=0, columnspan=2, sticky='ew', padx=10, pady=(4, 0))
    for i, (vid, vlbl, vtip) in enumerate([
        ('timing', '时序摘要', '违例路径列表'),
        ('clock_domain', '时钟域', '按时钟对分组统计 WNS/TNS'),
        ('cdc', 'CDC 检查', '跨时钟域违例分析'),
        ('path_detail', '路径详情', '展开单条违例路径的 cell-net 明细'),
    ]):
        def _switch_view(v=vid):
            a2_view.set(v)
            _a2_reconfigure_treeview()
            _a2_reparse()
        rb = ttk.Radiobutton(fa2v, text=vlbl, variable=a2_view,
                             value=vid, command=_switch_view)
        rb.grid(row=0, column=i, padx=(0, 2), pady=2)
        # tooltip
        try:
            from idlelib.tooltip import Hovertip
            Hovertip(rb, vtip)
        except Exception:
            pass

    # 路径列表 — 列动态切换
    a2_tree = ttk.Treeview(a2, columns=('col0','col1','col2','col3'),
                          show='headings', selectmode='browse', style='Treeview')
    a2_tree.grid(row=5, column=0, sticky='nsew', padx=10, pady=(0, 8))
    a2_sc = ttk.Scrollbar(a2, orient='vertical', command=a2_tree.yview)
    a2_sc.grid(row=5, column=1, sticky='ns', pady=(0, 8))
    a2_tree.configure(yscrollcommand=a2_sc.set)

    # 路径详情展开 Text (path_detail 视图用)
    a2_detail_text = tk.Text(a2, font=(M, 9), height=6, wrap='none',
                             relief='flat', padx=8, pady=4, bg='#fafbfc',
                             state='disabled')
    a2_detail_sc = ttk.Scrollbar(a2, orient='horizontal',
                                 command=a2_detail_text.xview)
    a2_detail_text.configure(xscrollcommand=a2_detail_sc.set)
    # 初始隐藏
    a2_detail_text.grid_remove()
    a2_detail_sc.grid_remove()

    def _a2_reconfigure_treeview():
        """根据 a2_view 切换列头/列宽"""
        v = a2_view.get()
        if v == 'timing':
            a2_tree.configure(columns=('col0','col1','col2','col3'))
            a2_tree.heading('col0', text='Slack')
            a2_tree.heading('col1', text='Source')
            a2_tree.heading('col2', text='Destination')
            a2_tree.heading('col3', text='Logic Levels')
            a2_tree.column('col0', width=120)
            a2_tree.column('col1', width=280)
            a2_tree.column('col2', width=280)
            a2_tree.column('col3', width=160)
            a2_detail_text.grid_remove()
            a2_detail_sc.grid_remove()
        elif v == 'clock_domain':
            a2_tree.configure(columns=('col0','col1','col2','col3'))
            a2_tree.heading('col0', text='时钟对')
            a2_tree.heading('col1', text='WNS')
            a2_tree.heading('col2', text='TNS')
            a2_tree.heading('col3', text='违例路径数 / 总路径数')
            a2_tree.column('col0', width=240)
            a2_tree.column('col1', width=100)
            a2_tree.column('col2', width=100)
            a2_tree.column('col3', width=200)
            a2_detail_text.grid_remove()
            a2_detail_sc.grid_remove()
        elif v == 'cdc':
            a2_tree.configure(columns=('col0','col1','col2','col3'))
            a2_tree.heading('col0', text='CDC 类型')
            a2_tree.heading('col1', text='源时钟')
            a2_tree.heading('col2', text='目标时钟')
            a2_tree.heading('col3', text='状态')
            a2_tree.column('col0', width=180)
            a2_tree.column('col1', width=140)
            a2_tree.column('col2', width=140)
            a2_tree.column('col3', width=100)
            a2_detail_text.grid_remove()
            a2_detail_sc.grid_remove()
        elif v == 'path_detail':
            a2_tree.configure(columns=('col0','col1','col2','col3'))
            a2_tree.heading('col0', text='Slack')
            a2_tree.heading('col1', text='Source')
            a2_tree.heading('col2', text='Destination')
            a2_tree.heading('col3', text='Logic Levels')
            a2_tree.column('col0', width=120)
            a2_tree.column('col1', width=240)
            a2_tree.column('col2', width=240)
            a2_tree.column('col3', width=120)
            # 显示详情面板
            a2_detail_text.grid(row=6, column=0, sticky='nsew', padx=10, pady=(4, 8))
            a2_detail_sc.grid(row=7, column=0, sticky='ew', padx=10, pady=(0, 4))

    _a2_reconfigure_treeview()  # 初始列头

    # ── 路径详情: 点击违例路径展开 cell-net 明细 ──
    def _a2_on_path_select(event):
        if a2_view.get() != 'path_detail':
            return
        sel = a2_tree.selection()
        if not sel:
            return
        vals = a2_tree.item(sel[0], 'values')
        if not vals or len(vals) < 2:
            return
        fp = a2_path.get().strip()
        if not fp or not os.path.isfile(fp):
            return
        try:
            with open(fp, 'r', encoding='utf-8', errors='replace') as f:
                text = f.read()
        except OSError:
            return
        # 找匹配的 Source/Dest 路径详情
        src_str = vals[1]
        dst_str = vals[2]
        # 定位 Source 在文本中的位置
        idx = text.find(src_str)
        if idx < 0:
            idx = 0
        # 截取该路径附近 3000 字符
        ctx = text[max(0, idx - 200):idx + 3000]
        # 提取 data path 详情
        detail_parts = []
        # 尝试匹配 "Location / Delay type / Incr(ns) / Path(ns) / Netlist Resource(s)"
        dp = re.search(
            r'((?:-{3,}.*\n)+.*?(?:Location.*Delay.*Incr.*Path.*Netlist.*\n.*?))'
            r'(?:\n\s*\n|-----|$)',
            ctx, re.DOTALL)
        if dp:
            detail_parts.append(dp.group(1))
        else:
            # 回退: 直接展示找到 Source 后的 40 行
            lines = ctx.split('\n')
            detail_parts.append('\n'.join(lines[:40]))

        a2_detail_text.configure(state='normal')
        a2_detail_text.delete('1.0', 'end')
        a2_detail_text.insert('1.0', '\n'.join(detail_parts))
        a2_detail_text.configure(state='disabled')

    a2_tree.bind('<<TreeviewSelect>>', _a2_on_path_select)

    def _a2_parse():
        """解析时序报告 (在后台线程执行, 避免阻塞 UI)"""
        a2_tree.delete(*a2_tree.get_children())
        a2_detail_text.configure(state='normal')
        a2_detail_text.delete('1.0', 'end')
        a2_detail_text.configure(state='disabled')
        raw_val = a2_path.get().strip()
        # 从 Combobox 标签映射到真实路径
        fp = _a2_report_map_ref[0].get(raw_val, raw_val)
        if not fp or not os.path.isfile(fp):
            messagebox.showerror('错误', '请从下拉框选择一个时序报告文件')
            return

        a2_status.set('⏳ 正在解析报告 ...')

        def _worker():
            try:
                with open(fp, 'r', encoding='utf-8', errors='replace') as f:
                    text = f.read()
            except OSError as e:
                root.after(0, lambda: messagebox.showerror('读取失败', str(e)))
                root.after(0, lambda: a2_status.set('✘ 读取报告失败'))
                return

            view = a2_view.get()

            # ── 始终提取 WNS/TNS ──
            wns = tns = None
            # 模式1: "WNS: -1.23 ns" 或 "WNS(ns)      TNS(ns)" 表头+数值行
            # 真实 Vivado 格式: "    WNS(ns)      TNS(ns)  ...\n      3.683        0.000  ..."
            m_table = re.search(
                r'WNS\(ns\)\s+TNS\(ns\).*?\n.*?\n\s*([+-]?\d+\.?\d+)\s+([+-]?\d+\.?\d+)',
                text, re.I)
            if m_table:
                wns = float(m_table.group(1))
                tns = float(m_table.group(2))
            else:
                m_wns = re.search(r'WNS[:\s]*([+-]?\d+\.?\d*)\s*(ns|ps)?', text, re.I)
                m_tns = re.search(r'TNS[:\s]*([+-]?\d+\.?\d*)\s*(ns|ps)?', text, re.I)
                if m_wns: wns = float(m_wns.group(1))
                if m_tns: tns = float(m_tns.group(1))

            # ── 通用: 先提取所有违例路径 (供各视图共用) ──
            # 使用逐行状态机替代多行 DOTALL 正则, 避免大型 rpt 文件灾难性回溯导致 UI 假死
            all_violated = []  # [(slack, src, dst, logic, ctx_text), ...]
            lines = text.split('\n')
            _viol_slack = re.compile(r'Slack\s*\(\s*VIOLATED\s*\)\s*:\s*([+-]?\d+\.?\d*)', re.I)
            _met_slack = re.compile(r'Slack\s*\(\s*(?:VIOLATED|MET)\s*\)\s*:\s*([+-]?\d+\.?\d*)', re.I)
            _src_re = re.compile(r'Source:\s*(.+)', re.I)
            _dst_re = re.compile(r'Destination:\s*(.+)', re.I)
            _logic_re = re.compile(r'Logic Levels:\s*(.+)', re.I)

            i = 0
            while i < len(lines):
                line = lines[i]
                m = _viol_slack.search(line)
                if m:
                    slack = float(m.group(1))
                    src = '?'; dst = '?'; logic = '?'
                    ctx_lines = [line]
                    j = i + 1
                    # 向前扫描最多 60 行找 Source/Destination/Logic Levels
                    while j < len(lines) and j - i < 60:
                        ctx_lines.append(lines[j])
                        if src == '?' and _src_re.search(lines[j]):
                            src = _src_re.search(lines[j]).group(1).strip()
                        if dst == '?' and _dst_re.search(lines[j]):
                            dst = _dst_re.search(lines[j]).group(1).strip()
                        if _logic_re.search(lines[j]):
                            logic = _logic_re.search(lines[j]).group(1).strip()
                            break
                        j += 1
                    ctx_zone = '\n'.join(ctx_lines[:20])  # 只保留前 20 行上下文
                    all_violated.append((slack, src, dst, logic, ctx_zone))
                    i = j  # 跳到 Logic Levels 之后
                i += 1

            if not all_violated:
                # 回退: 匹配所有 Slack (VIOLATED|MET) 格式, 只取 slack < 0
                for i, line in enumerate(lines):
                    m = _met_slack.search(line)
                    if m:
                        slack = float(m.group(1))
                        if slack < 0:
                            src = '?'; dst = '?'; logic = '?'
                            j = i + 1
                            while j < len(lines) and j - i < 40:
                                if src == '?' and _src_re.search(lines[j]):
                                    src = _src_re.search(lines[j]).group(1).strip()
                                if dst == '?' and _dst_re.search(lines[j]):
                                    dst = _dst_re.search(lines[j]).group(1).strip()
                                if _logic_re.search(lines[j]):
                                    logic = _logic_re.search(lines[j]).group(1).strip()
                                    break
                                j += 1
                            ctx_zone = '\n'.join(lines[max(0, i-3):min(len(lines), i+15)])
                            all_violated.append((slack, src, dst, logic, ctx_zone))

            # ── 在主线程更新 UI ──
            def _update_ui():
                if wns is not None:
                    a2_wns.set(f'{wns:.3f} ns {"⚠" if wns < 0 else "✅"}')
                else:
                    a2_wns.set('未找到')
                a2_tns.set(f'{tns:.3f} ns' if tns is not None else '未找到')

                if view == 'timing':
                    a2_fail.set(str(len(all_violated)))
                    for slack, src, dst, logic, _ in all_violated:
                        a2_tree.insert('', 'end',
                                      values=(f'{slack:.3f} ns', src, dst, logic),
                                      tags=('violated',))

                elif view == 'clock_domain':
                    clock_groups = {}
                    clk_re = re.compile(r'(?:clk|clock)[_\s]*(\w+)', re.I)
                    def _extract_clk(s):
                        m = clk_re.search(s)
                        return m.group(0) if m else '?'
                    for slack, src, dst, logic, _ in all_violated:
                        sc = _extract_clk(src)
                        dc = _extract_clk(dst)
                        key = (sc, dc)
                        if key not in clock_groups:
                            clock_groups[key] = {'wns': slack, 'tns': slack, 'cnt': 0}
                        else:
                            clock_groups[key]['wns'] = min(clock_groups[key]['wns'], slack)
                            clock_groups[key]['tns'] += slack
                        clock_groups[key]['cnt'] += 1

                    # 也解析表格行中的时钟对
                    for line in text.split('\n'):
                        m2 = re.search(
                            r'(\w+)\s*(?:to|->|→)\s*(\w+).*?'
                            r'([+-]?\d+\.?\d+).*?([+-]?\d+\.?\d+).*?'
                            r'(\d+).*?(\d+)',
                            line, re.I)
                        if m2:
                            sc, dc, w, t, fail_n, total_n = m2.groups()
                            key = (sc.strip(), dc.strip())
                            if key not in clock_groups:
                                clock_groups[key] = {'wns': float(w), 'tns': float(t), 'cnt': 0}

                    a2_fail.set(str(len(clock_groups)) + ' 对')
                    for (sc, dc), info in sorted(clock_groups.items(),
                                                  key=lambda x: x[1]['wns']):
                        tag = 'violated' if info['wns'] < 0 else 'met'
                        a2_tree.insert('', 'end',
                                      values=(
                                          f'{sc} → {dc}',
                                          f'{info["wns"]:.3f} ns',
                                          f'{info["tns"]:.3f} ns',
                                          f'{info["cnt"]} 条' if info['cnt'] > 0 else '—',
                                      ),
                                      tags=(tag,))

                elif view == 'cdc':
                    cdc_items = []
                    # 逐行匹配, 避免 DOTALL 回溯
                    _unsafe_re = re.compile(r'(Unsafe\s*CDC|CDC-?\s*unsafe|No\s*Constraint)', re.I)
                    _from_clk_re = re.compile(r'From\s+Clock\s*:\s*(\S+)', re.I)
                    _to_clk_re = re.compile(r'To\s+Clock\s*:\s*(\S+)', re.I)
                    _cdc_path_re = re.compile(r'(?:CDC Path|Cross Clock Domain).*?:\s*(\S+)\s*→\s*(\S+)', re.I)
                    _from_to_re = re.compile(r'From\s+Clock\s*:\s*(\S+)\s+To\s+Clock\s*:\s*(\S+)', re.I)
                    _unsafe_desc_re = re.compile(r'(unsafe|CDC)', re.I)

                    for i, line in enumerate(lines):
                        um = _unsafe_re.search(line)
                        if um:
                            ctype = um.group(1).strip()
                            src_c = '?'; dst_c = '?'
                            # 向前后各 5 行找 From/To Clock
                            for k in range(max(0, i-2), min(len(lines), i+6)):
                                fm = _from_clk_re.search(lines[k])
                                if fm: src_c = fm.group(1)
                                tm = _to_clk_re.search(lines[k])
                                if tm: dst_c = tm.group(1)
                            cdc_items.append((ctype, src_c, dst_c, '🔴 危险'))

                        cpm = _cdc_path_re.search(line)
                        if cpm:
                            cdc_items.append(('跨时钟域路径', cpm.group(1), cpm.group(2), '🟡 需检查'))

                        ftm = _from_to_re.search(line)
                        if ftm:
                            src_c, dst_c = ftm.groups()
                            desc = line[ftm.end():].strip()[:60] if ftm.end() < len(line) else ''
                            if _unsafe_desc_re.search(desc):
                                cdc_items.append((desc, src_c, dst_c, '🔴 危险'))

                    a2_fail.set(str(len(cdc_items)))
                    if not cdc_items:
                        a2_tree.insert('', 'end',
                                      values=('(未检测到 CDC 违例)', '', '', '✅ 安全'),
                                      tags=('met',))
                    else:
                        for ctype, sc, dc, status in cdc_items:
                            tag = 'violated' if '危险' in status else 'met'
                            a2_tree.insert('', 'end',
                                          values=(ctype, sc, dc, status),
                                          tags=(tag,))

                elif view == 'path_detail':
                    a2_fail.set(str(len(all_violated)))
                    for slack, src, dst, logic, _ in all_violated:
                        a2_tree.insert('', 'end',
                                      values=(f'{slack:.3f} ns', src, dst, logic),
                                      tags=('violated',))

                a2_tree.tag_configure('violated', foreground=C['red'])
                a2_tree.tag_configure('met', foreground=C['green'])
                a2_status.set(f'✔ 解析完成: {len(all_violated)} 条违例路径, {len(text)//1024} KB')

            root.after(0, _update_ui)

        threading.Thread(target=_worker, daemon=True).start()

    def _a2_reparse():
        """视图切换时重新解析 (如果已有文件路径)"""
        if a2_path.get().strip():
            _a2_parse()

    # ══════════════════════════════════════════════════════════
    # 自动检测 / 生成 时序报告
    # ══════════════════════════════════════════════════════════
    def _find_xpr_recursive(project_dir, max_depth=3):
        """递归查找 .xpr 文件 (支持粗略路径)"""
        if not project_dir or not os.path.isdir(project_dir):
            return None
        try:
            for f in os.listdir(project_dir):
                if f.lower().endswith('.xpr'):
                    return os.path.join(project_dir, f)
            if max_depth > 0:
                for item in os.listdir(project_dir):
                    sub = os.path.join(project_dir, item)
                    if os.path.isdir(sub) and not item.startswith('.') and item not in ('.git', '__pycache__', '.Xil'):
                        result = _find_xpr_recursive(sub, max_depth - 1)
                        if result:
                            return result
        except (OSError, PermissionError):
            pass
        return None

    def _a2_find_xpr(project_dir):
        return _find_xpr_recursive(project_dir)

    def _a2_resolve_vivado(vivado_path):
        """解析 Vivado 可执行路径: 优先版本匹配 → 全局第一个 → PATH"""
        if vivado_path and os.path.isfile(vivado_path):
            return vivado_path
        dirs = _t9_viv_dirs()
        # 按版本匹配
        ver = a2_ver.get().strip()
        if ver and dirs:
            for d in dirs:
                if ver in d.replace('\\', '/'):
                    for exe in ('vivado.exe','vivado.bat','vivado'):
                        fp = os.path.join(d, exe)
                        if os.path.isfile(fp): return fp
        # 回退第一个
        if dirs:
            for exe in ('vivado.exe','vivado.bat','vivado'):
                fp = os.path.join(dirs[0], exe)
                if os.path.isfile(fp): return fp
        import shutil
        return shutil.which('vivado') or shutil.which('vivado.bat')

    def _a2_scan_reports(project_dir, max_depth=4):
        """递归扫描工程树下所有 .rpt 报告文件, 按类型分类并排序

        返回: [(fullpath, category, label, mtime), ...]
          fullpath: 报告绝对路径
          category: 'timing' | 'cdc' | 'util' | 'drc' | 'other'
          label: 用于 Combobox 显示 (含相对路径和文件时间)
          mtime: 文件修改时间戳
        搜索策略:
          1. 标准 Vivado 结构: *.runs/{impl_N,synth_N}/*.rpt
          2. 工程根目录: *.rpt
          3. 递归子目录 (排除 .git, .Xil, __pycache__, ip_cache 等)
        """
        results = []
        if not project_dir or not os.path.isdir(project_dir):
            return results

        def _cat(fname):
            """根据文件名推断报告类别"""
            fn = fname.lower()
            if 'cdc' in fn:
                return 'cdc'
            if 'timing' in fn or 'route' in fn:
                return 'timing'
            if 'util' in fn or 'utilization' in fn:
                return 'util'
            if 'drc' in fn or 'methodology' in fn:
                return 'drc'
            return 'other'

        _SKIP_DIRS = {'.git', '.Xil', '__pycache__', 'ip_cache', '.idea', 'hw_handoff',
                       'ip', 'bd', 'srcs', 'sim', '.run', 'NA', 'xsim.dir'}
        _SKIP_PREFIXES = ('.', '_')

        def _scan_dir(d, depth):
            if depth < 0:
                return
            try:
                items = os.listdir(d)
            except (OSError, PermissionError):
                return
            for item in items:
                fp = os.path.join(d, item)
                try:
                    if os.path.isfile(fp) and item.lower().endswith('.rpt'):
                        cat = _cat(item)
                        mtime = os.path.getmtime(fp)
                        # 构建显示标签: 类别图标 + 相对路径 + 时间
                        rel = os.path.relpath(fp, project_dir)
                        if len(rel) > 80:
                            rel = '...' + rel[-77:]
                        cat_icon = {'timing':'⏱', 'cdc':'🛡', 'util':'📊', 'drc':'⚠', 'other':'📄'}.get(cat, '📄')
                        ts = datetime.datetime.fromtimestamp(mtime).strftime('%m-%d %H:%M')
                        label = f'{cat_icon} [{cat.upper():5s}] {ts}  {rel}'
                        results.append((fp, cat, label, mtime))
                    elif os.path.isdir(fp) and not item.startswith(_SKIP_PREFIXES) and item not in _SKIP_DIRS:
                        _scan_dir(fp, depth - 1)
                except (OSError, PermissionError):
                    continue

        _scan_dir(project_dir, max_depth)

        # 排序: 按类别优先级 (timing > cdc > util > drc > other), 同类别按时间降序
        _cat_order = {'timing': 0, 'cdc': 1, 'util': 2, 'drc': 3, 'other': 4}
        results.sort(key=lambda x: (_cat_order.get(x[1], 9), -x[3]))
        return results

    # 报告 Combobox label→fullpath 映射 (用 list 包装实现闭包可变引用)
    _a2_report_map_ref = [{}]

    def _a2_refresh_reports():
        """刷新报告下拉框: 扫描工程目录, 填充 Combobox (不自动选, 不自动解析)"""
        proj = a2_proj.get().strip()
        if not proj or not os.path.isdir(proj):
            a2_status.set('⚠ 请先填写 Vivado 工程路径')
            return
        results = _a2_scan_reports(proj)
        if not results:
            a2_status.set('⚠ 工程下未找到 .rpt 报告, 点"检测/自动生成报告"后台生成')
            a2_report_combo['values'] = []
            return
        # 构建 Combobox 选项: 显示 (类别标签) 相对路径, 值=完整路径
        a2_report_map = {}  # label -> fullpath
        cb_values = []
        cat_labels = {'timing': '⏱时序', 'cdc': '🔄CDC', 'util': '📊利用率',
                      'drc': '✅DRC', 'other': '📄其他'}
        for fullpath, cat, _label, _mtime in results:
            rel = os.path.relpath(fullpath, proj)
            cat_tag = cat_labels.get(cat, cat)
            cb_label = f'[{cat_tag}] {rel}'
            a2_report_map[cb_label] = fullpath
            cb_values.append(cb_label)
        a2_report_combo['values'] = cb_values
        # 不自动选 — 让用户自己选
        if not a2_path.get() or a2_path.get() not in [a2_report_map.get(v, '') for v in cb_values]:
            a2_path.set('')  # 清空旧的无效选择
        # 保存映射供回调使用
        _a2_report_map_ref[0] = a2_report_map
        n_timing = len([r for r in results if r[1] == 'timing'])
        n_cdc = len([r for r in results if r[1] == 'cdc'])
        _log(None, f'[时序报告] 找到 {len(results)} 个报告 ({n_timing} timing, {n_cdc} cdc), 请从下拉框选择', C['green'])
        a2_status.set(f'✔ 找到 {len(results)} 个报告 ({n_timing} timing, {n_cdc} cdc) — 请从下拉框选择要分析的报告')
        # 如果只有一个报告, 自动选它并解析
        if len(results) == 1:
            a2_path.set(cb_values[0])
            _a2_parse()

    def _a2_detect_and_gen():
        """统一检测/生成入口: 扫描工程 → 有报告就解析, 缺什么就后台生成

        优先级:
          1. 已有 impl timing 报告 + CDC 报告 → 直接刷新解析
          2. 有 impl timing 但缺 CDC → 生成 CDC (需要 synth_1)
          3. 无 impl timing → 跑 synth+impl (同时生成 timing+CDC)
        """
        proj = a2_proj.get().strip()
        viv = a2_vivado.get().strip()
        if not proj:
            messagebox.showerror('错误', '请先填写 Vivado 工程路径 (含 .xpr 的目录)')
            return
        xpr = _a2_find_xpr(proj)
        if not xpr:
            messagebox.showerror('错误', f'在 {proj} 下未找到 .xpr 工程文件')
            return

        results = _a2_scan_reports(proj)
        all_paths = [r[0] for r in results]
        has_impl_timing = any(('impl' in p) and ('timing' in p.lower() or 'route' in p.lower()) for p in all_paths)
        has_cdc = any('cdc' in p.lower() for p in all_paths)
        has_synth = any('synth_1' in p for p in all_paths)

        # ── 情况1: 时序报告和 CDC 都有, 直接分析 ──
        if has_impl_timing and has_cdc:
            _a2_refresh_reports()
            return

        # ── 情况2: 有时序但缺 CDC ──
        if has_impl_timing and not has_cdc:
            if not has_synth:
                # 需要 synth 后才能出 CDC
                a2_status.set('⏳ 有时序但缺 CDC, 先跑 synth_1 再生成 ...')
                _a2_run_vivado(xpr, viv,
                    ['open_project "{}"'.format(xpr),
                     'launch_runs synth_1 -to_step write_synth_checkpoint -jobs 4',
                     'wait_on_run synth_1',
                     'open_run synth_1',
                     'report_cdc -file [get_property DIRECTORY [current_run]]/synth_1_cdc.rpt',
                     'exit'],
                    on_done=lambda: _a2_after_gen(xpr))
            else:
                a2_status.set('⏳ 生成 CDC 报告 ... (可能 2-5 分钟)')
                _a2_run_vivado(xpr, viv,
                    ['open_project "{}"'.format(xpr),
                     'open_run synth_1',
                     'report_cdc -file [get_property DIRECTORY [current_run]]/synth_1_cdc.rpt',
                     'exit'],
                    on_done=lambda: _a2_after_gen(xpr))
            return

        # ── 情况3: 缺时序报告 → 跑 synth+impl (一次出 timing+path_detail+CDC) ──
        if not has_synth:
            a2_status.set('⏳ 工程还未综合, 跑 synth_1 + impl_1 生成全部报告 ... (可能 5-30 分钟)')
            tcl = [
                  'open_project "{}"'.format(xpr),
                  'launch_runs synth_1 -to_step write_synth_checkpoint -jobs 4',
                  'wait_on_run synth_1',
                  'open_run synth_1',
                  'report_cdc -file [get_property DIRECTORY [current_run]]/synth_1_cdc.rpt',
                  'launch_runs impl_1 -to_step write_bitstream -jobs 4',
                  'wait_on_run impl_1',
                  'open_run impl_1',
                  'report_timing_summary -delay_type max -max_paths 10 -file [get_property DIRECTORY [current_run]]/impl_1_timing_summary_routed.rpt',
                  'report_timing_summary -delay_type min -max_paths 10 -file [get_property DIRECTORY [current_run]]/impl_1_timing_summary_routed_min.rpt',
                  'report_timing -delay_type max -max_paths 10 -nworst 3 -detail_type full_path -file [get_property DIRECTORY [current_run]]/impl_1_timing_path_detail.rpt',
                  'exit']
        else:
            a2_status.set('⏳ 工程已综合, 跑 impl_1 生成时序报告 ... (可能 5-15 分钟)')
            tcl = [
                  'open_project "{}"'.format(xpr),
                  'open_run synth_1',
                  'report_cdc -file [get_property DIRECTORY [current_run]]/synth_1_cdc.rpt',
                  'launch_runs impl_1 -to_step write_bitstream -jobs 4',
                  'wait_on_run impl_1',
                  'open_run impl_1',
                  'report_timing_summary -delay_type max -max_paths 10 -file [get_property DIRECTORY [current_run]]/impl_1_timing_summary_routed.rpt',
                  'report_timing_summary -delay_type min -max_paths 10 -file [get_property DIRECTORY [current_run]]/impl_1_timing_summary_routed_min.rpt',
                  'report_timing -delay_type max -max_paths 10 -nworst 3 -detail_type full_path -file [get_property DIRECTORY [current_run]]/impl_1_timing_path_detail.rpt',
                  'exit']
        _a2_run_vivado(xpr, viv, tcl, on_done=lambda: _a2_after_gen(xpr))

    def _a2_after_gen(xpr):
        """Vivado 跑完后重新扫描, 填入最新报告并解析"""
        _a2_refresh_reports()

    def _a2_gen_cdc():
        """生成 CDC 报告 (report_cdc) 并切换到 CDC 视图"""
        proj = a2_proj.get().strip()
        if not proj:
            messagebox.showerror('错误', '请先填写 Vivado 工程路径 (含 .xpr 的目录)')
            return
        xpr = _a2_find_xpr(proj)
        if not xpr:
            messagebox.showerror('错误', f'在 {proj} 下未找到 .xpr 工程文件')
            return
        viv = a2_vivado.get().strip()

        # 先刷新 Combobox 再检查是否已有 CDC 报告
        _a2_refresh_reports()
        cdc_reports = [(fp, cat, _label, _mtime) for fp, cat, _label, _mtime in _a2_scan_reports(proj) if cat == 'cdc']
        if cdc_reports:
            best = max(cdc_reports, key=lambda x: x[3])[0]  # x[0]=fullpath, x[3]=mtime
            # 通过映射表找到 Combobox 标签
            rmap = _a2_report_map_ref[0]
            cb_label = next((k for k, v in rmap.items() if v == best), best)
            a2_path.set(cb_label)
            a2_view.set('cdc')
            _a2_reconfigure_treeview()
            _a2_parse()
            a2_status.set(f'✔ 找到已有 CDC 报告: {os.path.basename(best)}')
            return

        # 需检查是否已综合 (CDC 需要 synth 后的网表)
        has_synth = any('synth_1' in p for p in all_paths)
        if not has_synth:
            a2_status.set('⏳ 工程未综合, 先跑 synth_1 再生成 CDC ... (可能 5-15 分钟)')
            _a2_run_vivado(xpr, viv,
                [
                  'open_project "{}"'.format(xpr),
                  'launch_runs synth_1 -to_step write_synth_checkpoint -jobs 4',
                  'wait_on_run synth_1',
                  'open_run synth_1',
                  'report_cdc -file [get_property DIRECTORY [current_run]]/synth_1_cdc.rpt',
                  'exit',
                ],
                on_done=lambda: _a2_after_cdc(xpr))
        else:
            a2_status.set('⏳ 生成 CDC 报告 ... (可能 2-5 分钟)')
            _a2_run_vivado(xpr, viv,
                [
                  'open_project "{}"'.format(xpr),
                  'open_run synth_1',
                  'report_cdc -file [get_property DIRECTORY [current_run]]/synth_1_cdc.rpt',
                  'exit',
                ],
                on_done=lambda: _a2_after_cdc(xpr))

    def _a2_after_cdc(xpr):
        """CDC 报告生成后回调"""
        proj = a2_proj.get().strip()
        _a2_refresh_reports()
        cdc_reports = [(fp, cat, _label, _mtime) for fp, cat, _label, _mtime in _a2_scan_reports(proj) if cat == 'cdc']
        if cdc_reports:
            best = max(cdc_reports, key=lambda x: x[3])[0]  # x[0]=fullpath, x[3]=mtime
            rmap = _a2_report_map_ref[0]
            cb_label = next((k for k, v in rmap.items() if v == best), best)
            a2_path.set(cb_label)
            a2_view.set('cdc')
            _a2_reconfigure_treeview()
            _a2_parse()
            a2_status.set(f'✔ CDC 报告已生成: {os.path.basename(best)}')
        else:
            a2_status.set('⚠ Vivado 跑完但未找到 CDC 报告, 请检查 synth_1 是否成功')

    def _a2_run_vivado(xpr, vivado_path, tcl_cmds, on_done=None):
        """在后台线程跑 vivado -mode batch -source <tmp.tcl>"""
        viv_bin = _a2_resolve_vivado(vivado_path)
        if not viv_bin:
            messagebox.showerror('错误', '找不到 vivado 可执行文件, 请手动指定 Vivado 路径')
            a2_status.set('✘ 找不到 vivado, 请在"Vivado 路径"字段指定')
            return
        # 写临时 tcl — 使用系统临时目录, 不污染工程目录
        import tempfile
        tmp_tcl = os.path.join(tempfile.gettempdir(), f'_fpga_tool_{os.path.basename(xpr)}_a2_gen.tcl')
        try:
            with open(tmp_tcl, 'w', encoding='utf-8') as f:
                content = '\n'.join(tcl_cmds).replace('\\', '/')
                f.write(content)
        except OSError as e:
            messagebox.showerror('错误', f'写 tcl 失败: {e}')
            return

        a2_status.set('⏳ Vivado 后台运行中 ... (可继续浏览工具其他 Tab)')

        def _worker():
            try:
                cmd = [viv_bin, '-mode', 'batch', '-source', tmp_tcl]
                if os.name == 'nt' and not viv_bin.lower().endswith('.bat'):
                    cmd = ['cmd', '/c', viv_bin, '-mode', 'batch', '-source', tmp_tcl]
                # 不捕获 stdout/stderr 避免内存膨胀; Vivado 日志写入文件
                proc = subprocess.run(cmd,
                                      timeout=60*30,
                                      stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL)
                rc = proc.returncode
                if rc == 0:
                    root.after(0, lambda: a2_status.set(
                        '✔ Vivado 执行完成 (rc=0), 正在重新扫描报告 ...'))
                    if on_done:
                        root.after(0, on_done)
                else:
                    root.after(0, lambda: a2_status.set(
                        f'✘ Vivado 返回 rc={rc}, 请检查 Vivado 控制台或工程下的日志'))
            except subprocess.TimeoutExpired:
                root.after(0, lambda: a2_status.set('✘ Vivado 超过 30 分钟超时'))
            except Exception as e:
                root.after(0, lambda: a2_status.set(f'✘ Vivado 调用失败: {e}'))
            finally:
                # 清理临时 tcl
                try:
                    os.remove(tmp_tcl)
                except OSError:
                    pass

        threading.Thread(target=_worker, daemon=True).start()

    # ═══════════════════════════════════
    # 子页 3 — Log/报告清洗
    # ═══════════════════════════════════
    a3 = ttk.Frame(aux_nb, style='TFrame')
    aux_nb.add(a3, text='  Log 清洗  ')
    a3.grid_columnconfigure(0, weight=1)
    a3.grid_rowconfigure(5, weight=1)

    # ── 工程根 + Vivado 路径 (无 log 时自动跑 synth 生成 vivado.log) ──
    fa3p = ttk.LabelFrame(a3, text=' 工程信息 (缺 log 时自动调 Vivado 综合) ')
    fa3p.grid(row=0, column=0, sticky='ew', padx=10, pady=(8, 4))
    fa3p.grid_columnconfigure(1, weight=1)

    a3_proj = tk.StringVar()
    a3_vivado = tk.StringVar()
    a3_ver = tk.StringVar()

    ttk.Label(fa3p, text='工程路径:', font=(F, 9)).grid(
        row=0, column=0, sticky='w', padx=(14, 4), pady=(6, 2))
    ttk.Entry(fa3p, textvariable=a3_proj, font=(F, 9)).grid(
        row=0, column=1, sticky='ew', padx=2, pady=(6, 2))
    ttk.Button(fa3p, text='浏览',
               command=lambda: (d := filedialog.askdirectory(
                   title='选择 Vivado 工程根目录')) and a3_proj.set(d),
               style='Normal.TButton').grid(row=0, column=2, padx=(4, 14), pady=(6, 2))

    # Vivado 路径 — 来自 ⚙设置 Tab
    ttk.Label(fa3p, text='Vivado 路径:', font=(F, 9)).grid(
        row=1, column=0, sticky='w', padx=(14, 4), pady=(2, 2))
    _a3_viv_var = tk.StringVar()
    _a3_viv_label = ttk.Label(fa3p, textvariable=_a3_viv_var, font=(F, 8))
    _a3_viv_label.grid(row=1, column=1, sticky='w', padx=2, pady=(2, 2))
    _a3_viv_btn = ttk.Button(fa3p, text='⚙ 打开设置', command=lambda: nb.select(t16),
                              style='Small.TButton')

    def _a3_refresh_viv():
        dirs = _t9_viv_dirs()
        if dirs:
            _a3_viv_var.set(f'✔ 已配置 {len(dirs)} 个 Vivado 路径')
            _a3_viv_label.config(foreground=C['green'])
            a3_vivado.set('')  # 由 _a3_resolve_vivado 按版本匹配
            _a3_viv_btn.grid_remove()
        else:
            _a3_viv_var.set('✘ 未配置 — 请到 ⚙设置 Tab 添加')
            _a3_viv_label.config(foreground=C['red'])
            a3_vivado.set('')
            _a3_viv_btn.grid(row=1, column=2, padx=(4, 14), pady=(2, 2))
        a3_ver_combo['values'] = _t9_extract_versions()

    ttk.Label(fa3p, text='版本:', font=(F, 9)).grid(
        row=2, column=0, sticky='w', padx=(14, 4), pady=(2, 6))
    a3_ver_combo = ttk.Combobox(fa3p, textvariable=a3_ver, font=(F, 9),
                                 width=10, values=_t9_extract_versions())
    a3_ver_combo.grid(row=2, column=1, sticky='w', padx=2, pady=(2, 6))
    _a3_refresh_viv()
    ttk.Label(fa3p, text='  ⓘ 留空时按 PATH 自动找 vivado',
              foreground=C['sub'], font=(F, 8)).grid(
        row=2, column=2, sticky='w', padx=(4, 14), pady=(2, 6))

    ttk.Button(fa3p, text='🔍 检测 / 自动生成 vivado.log',
               command=lambda: _a3_detect_and_gen(),
               style='Accent.TButton').grid(row=3, column=0, columnspan=3,
                                            sticky='ew', padx=14, pady=(2, 8))
    a3_status = tk.StringVar(value='点击上面按钮自动检测/生成 vivado.log, 或直接在下方选已有 log')
    ttk.Label(fa3p, textvariable=a3_status, foreground=C['sub'],
              font=(F, 8)).grid(row=4, column=0, columnspan=3,
                                sticky='w', padx=14, pady=(0, 6))

    # ── Log 路径 (手动选或自动填) ──
    fa3 = ttk.LabelFrame(a3, text=' Log / 报告文件 (从下拉框选择要清洗的文件) ', )
    fa3.grid(row=1, column=0, sticky='ew', padx=10, pady=4)
    fa3.grid_columnconfigure(1, weight=1)

    a3_path = tk.StringVar()
    a3_log_combo = ttk.Combobox(fa3, textvariable=a3_path,
        state='readonly', font=(F, 10))
    a3_log_combo.grid(row=0, column=0, sticky='ew', padx=(14, 4), pady=(8, 4), columnspan=2)
    ttk.Button(fa3, text='浏览',
               command=lambda: (f := filedialog.askopenfilename(
                   title='选择 Log 文件',
                   filetypes=[('Log/报告','*.log;*.rpt;*.txt'),('All','*.*')])) and a3_path.set(f),
               style='Normal.TButton').grid(row=0, column=2, padx=(4, 4), pady=(8, 4))
    ttk.Button(fa3, text='清洗', command=lambda: _a3_clean(),
               style='Accent.TButton').grid(row=0, column=3,
               padx=(0, 14), pady=(8, 4))

    # 过滤选项
    fa3o = ttk.LabelFrame(a3, text=' 关注类型 ', )
    fa3o.grid(row=2, column=0, sticky='ew', padx=10, pady=4)

    _WARN_TYPES = [
        ('latch',     'Latch 推断',        r'inferring latch|inferred latch|LATCH'),
        ('unconnected','端口未连接',        r'unconnected port|has no connect|is not connected'),
        ('undriven',  '未驱动',             r'undriven|has no driver|without a driver'),
        ('multidrv',  '多驱动',             r'multi[- ]driven|multiple drivers'),
        ('comb_loop', '组合环',             r'combinational loop|feedback loop'),
        ('width_mis', '位宽不匹配',         r'width mismatch|width.*truncat|size mismatch'),
        ('unused',    '未使用寄存器/信号',   r'unused sequential|unused.*removed|removed'),
        ('blackbox',  '黑盒/空模块',         r'black box|empty module|unresolved'),
        ('timing',    '时序违例',            r'timing.*not met|timing violation|VIOLATED'),
        ('dsp_bram',  'DSP/BRAM 级联警告',  r'(DSP|BRAM).*cascade|cascade.*limit'),
        ('clk_skew',  '时钟歪斜/不稳定',     r'clock.*skew|phase.*mismatch|clock.*unstable'),
        ('other',     '其他 Warning',       r'^(WARNING|CRITICAL WARNING|Warning)'),
    ]

    a3_filters = {}
    for i, (key, label, _) in enumerate(_WARN_TYPES):
        var = tk.BooleanVar(value=True)
        a3_filters[key] = var
        ttk.Checkbutton(fa3o, text=label, variable=var,
                        style='TCheckbutton').grid(
            row=i // 4, column=i % 4, sticky='w',
            padx=(14 if i%4==0 else 4, 4), pady=3)

    # 统计 + 详情
    a3_tree = ttk.Treeview(a3, columns=('type','line','message'),
                           show='headings', selectmode='browse', style='Treeview')
    a3_tree.heading('type',    text='类型')
    a3_tree.heading('line',    text='行号')
    a3_tree.heading('message', text='消息')
    a3_tree.column('type',    width=130)
    a3_tree.column('line',    width=60)
    a3_tree.column('message', width=600)
    a3_tree.grid(row=5, column=0, sticky='nsew', padx=10, pady=(0, 8))
    a3_sc = ttk.Scrollbar(a3, orient='vertical', command=a3_tree.yview)
    a3_sc.grid(row=5, column=1, sticky='ns', pady=(0, 8))
    a3_tree.configure(yscrollcommand=a3_sc.set)

    # 统计标签
    a3_stats = tk.StringVar(value='就绪')
    ttk.Label(a3, textvariable=a3_stats, foreground=C['sub'],
              font=(F, 9)).grid(row=6, column=0, sticky='w', padx=16,
              pady=(0, 8))

    # 保存最后一次扫描到的 log 文件列表 (用于 Combobox 标签→真实路径映射)
    _a3_log_list_ref = [[]]  # [fullpath, ...]

    def _a3_clean():
        a3_tree.delete(*a3_tree.get_children())
        raw_val = a3_path.get().strip()
        # 从 Combobox 标签解析真实路径: 用当前选中索引去拿 _a3_log_list_ref 里的路径
        proj = a3_proj.get().strip()
        cur_idx = a3_log_combo.current()
        if cur_idx >= 0 and cur_idx < len(_a3_log_list_ref[0]):
            fp = _a3_log_list_ref[0][cur_idx]
        elif os.path.isfile(raw_val):
            fp = raw_val  # 手动浏览选择的
        else:
            messagebox.showerror('错误', '请从下拉框选择一个 Log 文件\n\n提示: 先填写工程路径 → 点"检测/自动生成" → 从下拉框选 log → 再清洗')
            _log(None, f'[Log清洗] ✘ 未选择有效 Log 文件 (值={raw_val!r})', C['red'])
            return
        if not os.path.isfile(fp):
            messagebox.showerror('错误', f'Log 文件不存在: {fp}')
            _log(None, f'[Log清洗] ✘ 文件不存在: {fp}', C['red'])
            return
        try:
            with open(fp, 'r', encoding='utf-8', errors='replace') as f:
                lines = f.readlines()
        except OSError as e:
            messagebox.showerror('读取失败', str(e))
            _log(None, f'[Log清洗] ✘ 读取失败: {e}', C['red'])
            return

        fsize = os.path.getsize(fp)
        fname = os.path.basename(fp)
        _log(None, f'[Log清洗] 开始清洗: {fname} ({fsize//1024}KB, {len(lines)} 行)', C['blue'])

        # 预建 key->pattern 字典, 避免内层 O(n) 查找
        _key_pattern = {w[0]: w[2] for w in _WARN_TYPES}

        # 按类型分类
        categorized = {k: [] for k in a3_filters}
        for lineno, line in enumerate(lines, 1):
            for key, var in a3_filters.items():
                if not var.get():
                    continue
                pattern = _key_pattern.get(key)
                if not pattern:
                    continue
                try:
                    if re.search(pattern, line, re.IGNORECASE):
                        categorized[key].append((lineno, line.strip()))
                        break  # 每条消息只归入第一个匹配类型
                except re.error:
                    pass

        # 显示
        type_labels = {w[0]: w[1] for w in _WARN_TYPES}
        total = 0
        stats_parts = []
        for key in categorized:
            cat = categorized[key]
            if not a3_filters[key].get():
                continue
            total += len(cat)
            if cat:
                stats_parts.append(f'{type_labels[key]}: {len(cat)}')
            # 最多显示 500 条
            for lineno, msg in cat[:500]:
                a3_tree.insert('', 'end',
                              values=(type_labels[key], str(lineno), msg[:200]))

        a3_stats.set('  |  '.join(stats_parts) if stats_parts else '未匹配到警告')
        if total > 500:
            a3_stats.set(a3_stats.get() + f'  (显示前500 / 共{total})')

        # 输出到全局日志面板
        color = C['red'] if total > 0 else C['green']
        summary = a3_stats.get()
        _log(None, f'[Log清洗] ✔ {summary}', color)
        if total == 0:
            _log(None, '[Log清洗] ℹ 所有勾选的类型均未匹配到警告, 设计质量良好', C['sub'])

    # ══════════════════════════════════════════════════════════
    # 自动检测 / 生成 vivado.log
    # ══════════════════════════════════════════════════════════
    def _a3_find_xpr(project_dir):
        return _find_xpr_recursive(project_dir)

    def _a3_resolve_vivado(vivado_path):
        # 1) 用户指定的路径
        if vivado_path and os.path.isfile(vivado_path):
            return vivado_path
        # 2) 全局设置 (按版本匹配, 只找 vivado)
        dirs = _t9_viv_dirs()
        ver = a3_ver.get().strip()
        if ver and dirs:
            for d in dirs:
                if ver in d.replace('\\', '/'):
                    for exe in ('vivado.exe','vivado.bat','vivado'):
                        fp = os.path.join(d, exe)
                        if os.path.isfile(fp): return fp
        # 3) 回退第一个 / PATH
        if dirs:
            for exe in ('vivado.exe','vivado.bat','vivado'):
                fp = os.path.join(dirs[0], exe)
                if os.path.isfile(fp): return fp
        import shutil
        return shutil.which('vivado') or shutil.which('vivado.bat')

    def _a3_scan_logs(project_dir):
        """扫描工程下所有 Vivado log 文件 (vivado.log / runme.log / vivado.jou / .pb)

        递归深度扫描, 覆盖:
          - 工程根: vivado.log, vivado.jou, vivado.pb
          - *.runs/ 下所有 run 的: vivado.log, runme.log, vivado.pb
          - 更深层子目录 (某些工程 runs 嵌套)
        """
        cands = []
        if not project_dir or not os.path.isdir(project_dir):
            return cands

        _LOG_NAMES = {'vivado.log', 'vivado.jou', 'vivado.pb', 'runme.log'}
        _SKIP_DIRS = {'.git', '.Xil', '__pycache__', '.idea', 'ip_cache', 'hw_handoff', 'NA'}

        def _walk(d, depth):
            if depth < 0:
                return
            try:
                items = os.listdir(d)
            except (OSError, PermissionError):
                return
            for item in items:
                if item.startswith('.') and item not in _LOG_NAMES:
                    continue
                fp = os.path.join(d, item)
                try:
                    if os.path.isfile(fp) and item.lower() in _LOG_NAMES:
                        cands.append(fp)
                    elif os.path.isdir(fp) and item not in _SKIP_DIRS:
                        _walk(fp, depth - 1)
                except (OSError, PermissionError):
                    continue

        _walk(project_dir, 4)

        # 按时间降序, 同时间按大小降序
        cands.sort(key=lambda p: (-os.path.getmtime(p), -os.path.getsize(p)))
        return cands

    def _a3_detect_and_gen():
        proj = a3_proj.get().strip()
        viv = a3_vivado.get().strip()
        if not proj:
            messagebox.showerror('错误', '请先填写 Vivado 工程路径 (含 .xpr 的目录)')
            return
        xpr = _a3_find_xpr(proj)
        if not xpr:
            messagebox.showerror('错误', f'在 {proj} 下未找到 .xpr 工程文件')
            return

        _log(None, f'[Log清洗] 扫描工程: {proj}', C['blue'])
        existing = _a3_scan_logs(proj)
        if existing:
            # 保存真实路径列表, 供 _a3_clean 通过 Combobox 索引映射
            _a3_log_list_ref[0] = existing
            # 填充 Combobox, 让用户自己选
            cb_vals = []
            for p in existing:
                rel = os.path.relpath(p, proj)
                sz = os.path.getsize(p) // 1024
                cb_vals.append(f'{rel} ({sz}KB)')
            a3_log_combo['values'] = cb_vals
            _log(None, f'[Log清洗] 找到 {len(existing)} 个 log 文件:', C['green'])
            for n in cb_vals[:5]:
                _log(None, f'           {n}', C['sub'])
            if len(cb_vals) > 5:
                _log(None, f'           ... 还有 {len(cb_vals)-5} 个', C['sub'])
            a3_status.set(
                f'✔ 找到 {len(existing)} 个 log — 请从下拉框选择要清洗的文件, 再点"清洗"')
            # 只有一个时自动选 (但不自动清洗)
            if len(existing) == 1:
                a3_path.set(cb_vals[0])
            else:
                a3_path.set('')
            return

        # 没有 log → 跑 synth 生成
        _log(None, '[Log清洗] ⚠ 工程下未找到任何 log 文件, 自动调 Vivado 跑 synth_1 ...', C['red'])
        a3_status.set('⏳ 工程无 log, 调 Vivado 跑 synth_1 生成 vivado.log ... (3-15 分钟)')
        _a3_run_vivado(xpr, viv,
            [
              'open_project "{}"'.format(xpr),
              'launch_runs synth_1 -to_step write_synth_checkpoint -jobs 4',
              'wait_on_run synth_1',
              'exit',
            ],
            on_done=lambda: _a3_after_gen(xpr))

    def _a3_after_gen(xpr):
        proj = a3_proj.get().strip()
        _log(None, '[Log清洗] Vivado 执行完成, 重新扫描 ...', C['blue'])
        logs = _a3_scan_logs(proj)
        if logs:
            _a3_log_list_ref[0] = logs
            cb_vals = []
            for p in logs:
                rel = os.path.relpath(p, proj)
                sz = os.path.getsize(p) // 1024
                cb_vals.append(f'{rel} ({sz}KB)')
            a3_log_combo['values'] = cb_vals
            _log(None, f'[Log清洗] ✔ 新生成 {len(logs)} 个 log, 请从下拉框选择并点"清洗"', C['green'])
            a3_status.set(f'✔ Vivado 已生成 {len(logs)} 个 log — 请从下拉框选择, 再点"清洗"')
            if len(logs) == 1:
                a3_path.set(cb_vals[0])
            else:
                a3_path.set('')
        else:
            _log(None, '[Log清洗] ✘ Vivado 跑完但未找到任何 log, 请检查工程', C['red'])
            a3_status.set('⚠ Vivado 跑完但未找到任何 log, 请检查工程')

    def _a3_run_vivado(xpr, vivado_path, tcl_cmds, on_done=None):
        viv_bin = _a3_resolve_vivado(vivado_path)
        if not viv_bin:
            messagebox.showerror('错误', '找不到 vivado 可执行文件, 请手动指定 Vivado 路径')
            a3_status.set('✘ 找不到 vivado, 请在"Vivado 路径"字段指定')
            return
        import tempfile
        tmp_tcl = os.path.join(tempfile.gettempdir(), f'_fpga_tool_{os.path.basename(xpr)}_a3_gen.tcl')
        try:
            with open(tmp_tcl, 'w', encoding='utf-8') as f:
                content = '\n'.join(tcl_cmds).replace('\\', '/')
                f.write(content)
        except OSError as e:
            messagebox.showerror('错误', f'写 tcl 失败: {e}')
            return

        a3_status.set('⏳ Vivado 后台运行中 ... (可继续浏览工具其他 Tab)')

        def _worker():
            try:
                cmd = [viv_bin, '-mode', 'batch', '-source', tmp_tcl]
                if os.name == 'nt' and not viv_bin.lower().endswith('.bat'):
                    cmd = ['cmd', '/c', viv_bin, '-mode', 'batch', '-source', tmp_tcl]
                proc = subprocess.run(cmd,
                                      timeout=60*30,
                                      stdin=subprocess.DEVNULL,
                                      stdout=subprocess.DEVNULL,
                                      stderr=subprocess.DEVNULL)
                rc = proc.returncode
                if rc == 0:
                    root.after(0, lambda: a3_status.set(
                        '✔ Vivado 执行完成 (rc=0), 正在重新扫描 log ...'))
                    if on_done:
                        root.after(0, on_done)
                else:
                    root.after(0, lambda: a3_status.set(
                        f'✘ Vivado 返回 rc={rc}, 请检查 Vivado 控制台或工程下的日志'))
            except subprocess.TimeoutExpired:
                root.after(0, lambda: a3_status.set('✘ Vivado 超过 30 分钟超时'))
            except Exception as e:
                root.after(0, lambda: a3_status.set(f'✘ Vivado 调用失败: {e}'))
            finally:
                try:
                    os.remove(tmp_tcl)
                except OSError:
                    pass

        threading.Thread(target=_worker, daemon=True).start()

    # ═══════════════════════════════════
    # 子页 4 — 代码模板 (Verilog / VHDL 常用片段)
    # ═══════════════════════════════════
    a4 = ttk.Frame(aux_nb, style='TFrame')
    aux_nb.add(a4, text='  代码模板  ')
    a4.grid_columnconfigure(0, weight=1)
    a4.grid_rowconfigure(2, weight=1)

    try:
        from _t9_templates import TEMPLATES as _T9_TPL
    except Exception as _e:
        _T9_TPL = [('err', f'加载失败: {_e}', '-- 模板库未找到 --', '-- 模板库未找到 --')]

    # 上: 选择行
    fa4 = ttk.Frame(a4, style='TFrame')
    fa4.grid(row=0, column=0, sticky='ew', padx=10, pady=(8, 4))
    ttk.Label(fa4, text='模板:', font=(F, 10)).pack(side='left', padx=(4, 6))
    a4_tpl_var = tk.StringVar()
    a4_combo = ttk.Combobox(fa4, textvariable=a4_tpl_var,
                            values=[f'{name}  ({key})' for key, name, _, _ in _T9_TPL],
                            state='readonly', width=42, font=(F, 10))
    a4_combo.pack(side='left', padx=(0, 8), pady=4)
    if _T9_TPL:
        a4_combo.current(0)
    ttk.Label(fa4, text='Verilog / VHDL 都提供, 可直接复制',
              foreground=C['sub'], font=(F, 9)).pack(side='left', padx=(6, 0))

    # 中: 代码区 (Notebook 切 Verilog / VHDL)
    a4_nb = ttk.Notebook(a4)
    a4_nb.grid(row=2, column=0, sticky='nsew', padx=10, pady=(4, 4))

    a4_vf = ttk.Frame(a4_nb, style='TFrame')
    a4_vf.grid_rowconfigure(0, weight=1)
    a4_vf.grid_columnconfigure(0, weight=1)
    a4_nb.add(a4_vf, text='  Verilog  ')
    a4_v_text = tk.Text(a4_vf, font=(M, 9), bg=C['ebg'], fg=C['fg'],
                        relief='flat', padx=12, pady=10, wrap='none')
    a4_v_text.grid(row=0, column=0, sticky='nsew')
    a4_vs = ttk.Scrollbar(a4_vf, orient='vertical', command=a4_v_text.yview)
    a4_vs.grid(row=0, column=1, sticky='ns')
    a4_v_text.configure(yscrollcommand=a4_vs.set)

    a4_hf = ttk.Frame(a4_nb, style='TFrame')
    a4_hf.grid_rowconfigure(0, weight=1)
    a4_hf.grid_columnconfigure(0, weight=1)
    a4_nb.add(a4_hf, text='  VHDL  ')
    a4_h_text = tk.Text(a4_hf, font=(M, 9), bg=C['ebg'], fg=C['fg'],
                        relief='flat', padx=12, pady=10, wrap='none')
    a4_h_text.grid(row=0, column=0, sticky='nsew')
    a4_hs = ttk.Scrollbar(a4_hf, orient='vertical', command=a4_h_text.yview)
    a4_hs.grid(row=0, column=1, sticky='ns')
    a4_h_text.configure(yscrollcommand=a4_hs.set)

    # 下: 操作按钮
    fa4b = ttk.Frame(a4, style='TFrame')
    fa4b.grid(row=3, column=0, sticky='ew', padx=10, pady=(4, 8))
    ttk.Button(fa4b, text='📋  复制 Verilog',
               command=lambda: (_t9_clip(a4_v_text.get('1.0', 'end')), None)[1],
               style='Normal.TButton').pack(side='left', padx=(0, 6))
    ttk.Button(fa4b, text='📋  复制 VHDL',
               command=lambda: (_t9_clip(a4_h_text.get('1.0', 'end')), None)[1],
               style='Normal.TButton').pack(side='left', padx=(0, 6))
    ttk.Button(fa4b, text='💾  保存为 .v',
               command=lambda: _t9_save(a4_v_text.get('1.0', 'end'), '.v'),
               style='Normal.TButton').pack(side='left', padx=(0, 6))
    ttk.Button(fa4b, text='💾  保存为 .vhd',
               command=lambda: _t9_save(a4_h_text.get('1.0', 'end'), '.vhd'),
               style='Normal.TButton').pack(side='left', padx=(0, 6))

    def _t9_clip(txt):
        try:
            root.clipboard_clear()
            root.clipboard_append(txt.rstrip())
            root.update()
        except Exception:
            pass

    def _t9_save(content, ext):
        from tkinter import filedialog as _fd
        fp = _fd.asksaveasfilename(
            title='保存模板代码',
            defaultextension=ext,
            filetypes=[(f'{ext} 文件', f'*{ext}'), ('All', '*.*')])
        if fp:
            try:
                with open(fp, 'w', encoding='utf-8') as f:
                    f.write(content.rstrip() + '\n')
                messagebox.showinfo('已保存', f'模板已保存到:\n{fp}')
            except OSError as e:
                messagebox.showerror('保存失败', str(e))

    def _a4_update(*_):
        sel = a4_tpl_var.get()
        # 从显示串里找 key
        for key, name, v_code, h_code in _T9_TPL:
            if sel.startswith(name):
                a4_v_text.delete('1.0', 'end')
                a4_v_text.insert('1.0', v_code)
                a4_h_text.delete('1.0', 'end')
                a4_h_text.insert('1.0', h_code)
                break

    a4_combo.bind('<<ComboboxSelected>>', _a4_update)
    _a4_update()  # 初始化显示第一个模板

    # ═══════════════════════════════════════
    # 子页 5 — 仿真报告分析 (xvlog/xelab/xsim 日志)
    # ═══════════════════════════════════════
    a5 = ttk.Frame(aux_nb, style='TFrame')
    aux_nb.add(a5, text='  仿真报告  ')
    a5.grid_columnconfigure(0, weight=1)
    a5.grid_rowconfigure(3, weight=1)

    # Row 0 — 工程路径 + Vivado 路径 + 版本 (缺 log 时自动调 xvlog 生成)
    fc5 = ttk.LabelFrame(a5, text=' 工程信息 (缺 xvlog 时自动调 Vivado 跑仿真) ')
    fc5.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))
    fc5.grid_columnconfigure(1, weight=1)

    a5_path = tk.StringVar()
    a5_vivado = tk.StringVar()  # 由 _a5_refresh_viv 自动填充
    a5_ver = tk.StringVar()

    ttk.Label(fc5, text='工程路径:', font=(F, 9)).grid(
        row=0, column=0, sticky='w', padx=(14, 4), pady=(6, 2))
    ttk.Entry(fc5, textvariable=a5_path, font=(F, 10)).grid(
        row=0, column=1, sticky='ew', padx=4, pady=(6, 2))
    ttk.Button(fc5, text='浏览', command=lambda: (
        d := filedialog.askdirectory(title='选择工程目录')) and a5_path.set(d),
        style='Normal.TButton').grid(row=0, column=2, padx=4, pady=(6, 2))

    # Vivado 路径 — 来自 ⚙设置 Tab (与 a2 共享逻辑)
    ttk.Label(fc5, text='Vivado 路径:', font=(F, 9)).grid(
        row=1, column=0, sticky='w', padx=(14, 4), pady=(2, 2))
    _a5_viv_var = tk.StringVar()
    _a5_viv_label = ttk.Label(fc5, textvariable=_a5_viv_var, font=(F, 8))
    _a5_viv_label.grid(row=1, column=1, sticky='w', padx=2, pady=(2, 2))
    _a5_viv_btn = ttk.Button(fc5, text='⚙ 打开设置', command=lambda: nb.select(t16),
                              style='Small.TButton')

    def _a5_refresh_viv():
        dirs = _t9_viv_dirs()
        if dirs:
            _a5_viv_var.set(f'✔ 已配置 {len(dirs)} 个 Vivado 路径')
            _a5_viv_label.config(foreground=C['green'])
            a5_vivado.set('')
            _a5_viv_btn.grid_remove()
        else:
            _a5_viv_var.set('✘ 未配置 — 请到 ⚙设置 Tab 添加')
            _a5_viv_label.config(foreground=C['red'])
            a5_vivado.set('')
            _a5_viv_btn.grid(row=1, column=2, padx=(4, 14), pady=(2, 2))
        versions = _t9_extract_versions()
        a5_ver_cb['values'] = versions
        if versions and not a5_ver.get().strip():
            a5_ver.set(versions[0])

    ttk.Label(fc5, text='版本:', font=(F, 9)).grid(
        row=2, column=0, sticky='w', padx=(14, 4), pady=(2, 6))
    a5_ver_cb = ttk.Combobox(fc5, textvariable=a5_ver, font=(F, 9),
        width=12, state='readonly')
    a5_ver_cb.grid(row=2, column=1, sticky='w', padx=2, pady=(2, 6))

    ttk.Button(fc5, text='🔍 检测仿真日志', command=lambda: _a5_detect_and_gen(),
               style='Accent.TButton').grid(row=2, column=2,
               padx=(4, 14), pady=(2, 6))
    _a5_refresh_viv()

    # Row 1 — 文件列表
    a5_list_frame = ttk.LabelFrame(a5, text=' xvlog / xelab / xsim 文件列表 ')
    a5_list_frame.grid(row=1, column=0, sticky='ew', padx=12, pady=(2, 4))

    a5_file_var = tk.StringVar(value='')
    a5_file_combo = ttk.Combobox(a5_list_frame, textvariable=a5_file_var,
                                  state='readonly', font=(F, 10))
    a5_file_combo.pack(fill='x', padx=14, pady=(6, 4))
    a5_file_combo.bind('<<ComboboxSelected>>', lambda e: _a5_load_file())

    a5_status = tk.StringVar(value='请选择工程路径后点击"检测仿真日志"')
    ttk.Label(a5_list_frame, textvariable=a5_status, font=(F, 9),
              foreground=C['sub']).pack(fill='x', padx=14, pady=(0, 6))

    # Row 2 — 日志内容
    a5_content_frame = ttk.LabelFrame(a5, text=' 日志内容 ')
    a5_content_frame.grid(row=2, column=0, sticky='nsew', padx=12, pady=(2, 8))
    a5_content_frame.grid_rowconfigure(0, weight=1)
    a5_content_frame.grid_columnconfigure(0, weight=1)

    a5_text = tk.Text(a5_content_frame, font=(M, 9), bg='#fafbfc', fg=C['fg'],
                      relief='flat', padx=10, pady=6, wrap='none')
    a5_text.grid(row=0, column=0, sticky='nsew')
    a5_scroll_y = ttk.Scrollbar(a5_content_frame, orient='vertical',
                                 command=a5_text.yview)
    a5_scroll_y.grid(row=0, column=1, sticky='ns')
    a5_text.configure(yscrollcommand=a5_scroll_y.set)
    a5_scroll_x = ttk.Scrollbar(a5_content_frame, orient='horizontal',
                                 command=a5_text.xview)
    a5_scroll_x.grid(row=1, column=0, sticky='ew')
    a5_text.configure(xscrollcommand=a5_scroll_x.set)
    a5_text.bind('<Key>', lambda e: 'break')  # 只读

    # --- 数据 ---
    a5_files = []  # [(rel_path, full_path), ...]

    # 扩展扫描: xvlog*.log, xelab*.log, xsim*.log, elaborate*.log, simulate*.log
    _A5_LOG_PATTERNS = ['xvlog*.log', 'xelab*.log', 'xsim*.log',
                        'elaborate*.log', 'simulate*.log', '*.sim.log']

    def _a5_scan():
        nonlocal a5_files
        a5_files = []
        a5_text.delete('1.0', 'end')
        a5_file_combo['values'] = []
        a5_file_var.set('')
        root_p = a5_path.get().strip()
        if not root_p or not os.path.isdir(root_p):
            a5_status.set('⚠ 请选择有效的工程目录')
            return
        import fnmatch
        found = []
        for dirpath, _, filenames in os.walk(root_p):
            # 跳过 .git, .Xil, ip_cache 等
            if any(skip in dirpath for skip in ('.git', '.Xil', 'ip_cache', '__pycache__')):
                continue
            for fn in filenames:
                for pat in _A5_LOG_PATTERNS:
                    if fnmatch.fnmatch(fn.lower(), pat.lower()):
                        full = os.path.join(dirpath, fn)
                        rel = os.path.relpath(full, root_p)
                        found.append((rel, full, os.path.getmtime(full), os.path.getsize(full)))
                        break
        # 按修改时间降序 (最新的在前)
        found.sort(key=lambda x: (-x[2], -x[3]))
        a5_files = [(r, f) for r, f, _, _ in found]
        names = [f[0] for f in a5_files]
        a5_file_combo['values'] = names
        if names:
            a5_status.set(f'找到 {len(a5_files)} 个仿真日志 — 请从下拉框选择')
            _log(None, f'[仿真报告] 找到 {len(a5_files)} 个仿真日志:', C['green'])
            for n in names[:5]:
                _log(None, f'           {n}', C['sub'])
            if len(names) > 5:
                _log(None, f'           ... 还有 {len(names)-5} 个', C['sub'])
            # 只有一个时自动选并加载, 多个时让用户自己选
            if len(names) == 1:
                a5_file_var.set(names[0])
                _a5_load_file()
            else:
                a5_file_var.set('')
                a5_text.delete('1.0', 'end')
        else:
            a5_status.set('未找到仿真日志 — 可点击按钮自动生成')
            _log(None, '[仿真报告] ⚠ 未找到仿真日志文件', C['red'])

    def _a5_load_file():
        sel = a5_file_var.get()
        for rel, full in a5_files:
            if rel == sel:
                a5_text.delete('1.0', 'end')
                try:
                    with open(full, 'r', encoding='utf-8', errors='replace') as f:
                        content = f.read()
                    a5_text.insert('1.0', content)
                    a5_text.see('1.0')
                    a5_status.set(f'已加载: {rel}')
                    _log(None, f'[仿真报告] 已加载: {rel} ({len(content)} 字符)', C['sub'])
                except Exception as e:
                    a5_text.insert('1.0', f'[读取失败] {e}')
                    a5_status.set(f'⚠ 读取失败: {rel}')
                    _log(None, f'[仿真报告] ✘ 读取失败: {rel} — {e}', C['red'])
                return

    # ── Vivado 路径解析 (复用 a2 逻辑) ──
    def _a5_detect_and_gen():
        """检测入口: 扫描工程 → 有仿真日志就显示, 没有就直接报"""
        proj = a5_path.get().strip()
        if not proj:
            messagebox.showerror('错误', '请先填写 Vivado 工程路径 (含 .xpr 的目录)')
            return

        _log(None, f'[仿真报告] 扫描工程: {proj}', C['blue'])
        _log(None, f'[仿真报告] 检测类型: xvlog*.log / xelab*.log / xsim*.log / elaborate*.log / simulate*.log / *.sim.log', C['sub'])
        _a5_scan()
        if a5_files:
            _log(None, f'[仿真报告] ✔ 找到 {len(a5_files)} 个仿真日志', C['green'])
        else:
            _log(None, '[仿真报告] ✘ 该工程未找到任何仿真报告', C['red'])
            a5_status.set('✘ 该工程未找到任何仿真报告 (已检测: xvlog/xelab/xsim/elaborate/simulate)')

    # ═══════════════════════════════════
    # 子页 6 — Debug 屏蔽 (递归 VHDL, 注释 attribute debug)
    # ═══════════════════════════════════
    a6 = ttk.Frame(aux_nb, style='TFrame')
    aux_nb.add(a6, text='  Debug 屏蔽  ')
    a6.grid_columnconfigure(0, weight=1)
    a6.grid_rowconfigure(4, weight=1)

    fa6 = ttk.LabelFrame(a6, text=' 工程信息 ')
    fa6.grid(row=0, column=0, sticky='ew', padx=10, pady=(8, 4))
    fa6.grid_columnconfigure(1, weight=1)
    a6_path = tk.StringVar()
    ttk.Label(fa6, text='工程路径:', font=(F, 9)).grid(row=0, column=0, sticky='w', padx=(14, 4), pady=(8, 4))
    ttk.Entry(fa6, textvariable=a6_path, font=(F, 9)).grid(row=0, column=1, sticky='ew', padx=2, pady=(8, 4))
    ttk.Button(fa6, text='浏览',
               command=lambda: (d := filedialog.askdirectory(title='选择 FPGA 工程根目录')) and a6_path.set(d),
               style='Normal.TButton').grid(row=0, column=2, padx=(4, 14), pady=(8, 4))

    a6_btn_frame = ttk.Frame(a6, style='TFrame')
    a6_btn_frame.grid(row=1, column=0, sticky='ew', padx=10, pady=(2, 4))
    ttk.Button(a6_btn_frame, text='🔄 扫描并屏蔽', command=lambda: _a6_execute(),
               style='Accent.TButton').pack(side='left', padx=(0, 6))

    a6_status = tk.StringVar(value='选择工程路径，递归扫描 VHDL 文件，屏蔽 attribute debug')
    ttk.Label(a6, textvariable=a6_status, foreground=C['sub'], font=(F, 8)).grid(
        row=2, column=0, sticky='w', padx=16, pady=(2, 2))

    a6_lf, a6_log = _log_widget(a6, 12)
    a6_lf.grid(row=4, column=0, sticky='nsew', padx=10, pady=(2, 8))

    def _a6_execute():
        root_p = a6_path.get().strip()
        if not root_p or not os.path.isdir(root_p):
            messagebox.showerror('错误', '请选择有效的工程目录')
            return

        # ── 安全: 复制到新目录再屏蔽, 不修改原工程 ──
        parent = os.path.dirname(root_p.rstrip('/\\'))
        name = os.path.basename(root_p.rstrip('/\\'))
        dst_p = os.path.join(parent, f'{name}_debug_masked')
        if os.path.exists(dst_p):
            i = 1
            while os.path.exists(f'{dst_p}_{i}'):
                i += 1
            dst_p = f'{dst_p}_{i}'

        def _bg():
            def l(msg, color=None):
                root.after(0, lambda: _log(a6_log, msg, color or C['fg']))
            l(f'扫描目录: {root_p}', C['blue'])
            l(f'输出副本: {dst_p}', C['sub'])

            # 复制工程到新目录
            try:
                shutil.copytree(root_p, dst_p,
                                ignore=lambda dp, names: [n for n in names
                                    if n in ('.git', '.runs', '.srcs', '.sim', '.cache', '.gen', '.hw')])
            except Exception as e:
                l(f'✘ 复制工程失败: {e}', C['red'])
                root.after(0, lambda: a6_status.set(f'复制失败: {e}'))
                return

            import fnmatch
            vhdl_files = []
            for dirpath, _, filenames in os.walk(dst_p):
                for fn in filenames:
                    if fnmatch.fnmatch(fn.lower(), '*.vhd') or fnmatch.fnmatch(fn.lower(), '*.vhdl'):
                        vhdl_files.append(os.path.join(dirpath, fn))
            l(f'找到 {len(vhdl_files)} 个 VHDL 文件', C['sub'])
            total = len(vhdl_files)
            masked = 0
            modified_files = 0

            # 需要屏蔽的调试属性关键词
            debug_patterns = [
                'attribute mark_debug',
                'attribute dont_touch',
                'attribute keep',
                'attribute syn_keep',
                'attribute debug',
            ]

            for i_idx, fp in enumerate(vhdl_files):
                rel = os.path.relpath(fp, dst_p)
                try:
                    with open(fp, 'r', encoding='utf-8', errors='replace') as f:
                        lines = f.readlines()
                except OSError as e:
                    l(f'  ✘ {rel}: 读取失败 {e}', C['red'])
                    continue

                changed = False
                for j, line in enumerate(lines):
                    stripped = line.lstrip().lower()
                    for pat in debug_patterns:
                        if pat in stripped and not stripped.startswith('--'):
                            lines[j] = '-- ' + line
                            masked += 1
                            changed = True
                            break

                if changed:
                    try:
                        with open(fp, 'w', encoding='utf-8') as f:
                            f.writelines(lines)
                        l(f'  ✔ {rel}', C['green'])
                        modified_files += 1
                    except OSError as e:
                        l(f'  ✘ {rel}: 写入失败 {e}', C['red'])
                else:
                    l(f'  · {rel} (无变更)', C['sub'])

            t = f'完成: 扫描 {total} 文件, 修改 {modified_files} 文件, 屏蔽 {masked} 行 → {dst_p}'
            root.after(0, lambda: a6_status.set(t))
            l(t, C['green' if masked else 'sub'])
            # 打开输出目录
            def _open():
                try:
                    if _sys.platform == 'win32':
                        os.startfile(dst_p)
                    elif _sys.platform == 'darwin':
                        subprocess.run(['open', dst_p])
                    else:
                        subprocess.run(['xdg-open', dst_p])
                except Exception:
                    pass
            root.after(0, _open)

        threading.Thread(target=_bg, daemon=True).start()

    # ══════════════════════════════════════════════════════════════
