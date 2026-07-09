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

    # TAB 8 — 约束生成器 (管脚 / 时序 / 其他)
    # ══════════════════════════════════════
    t8 = ttk.Frame(nb, style='TFrame')
    nb.add(t8, text='🔌 约束生成')
    t8.grid_rowconfigure(0, weight=1)
    t8.grid_columnconfigure(0, weight=1)

    # 子页 Notebook
    t8_nb = ttk.Notebook(t8)
    t8_nb.grid(row=0, column=0, sticky='nsew', padx=4, pady=(4, 4))


    # ══════════════════════════════════════
    # 子页 4 — 名称映射 (管脚表 Port ↔ 顶层信号)
    # ══════════════════════════════════════
    t8_a4 = ttk.Frame(t8_nb, style='TFrame')
    t8_nb.add(t8_a4, text='  🔗 名称映射  ')
    t8_a4.grid_columnconfigure(0, weight=1)
    t8_a4.grid_rowconfigure(2, weight=1)  # PanedWindow 可扩展

    # ── 管脚表 ──
    fm4_pin = ttk.LabelFrame(t8_a4, text=' 管脚表 (CSV/Excel) ')
    fm4_pin.grid(row=0, column=0, sticky='ew', padx=12, pady=(8, 2))
    fm4_pin.grid_columnconfigure(1, weight=1)
    m4_pin_file = tk.StringVar()
    ttk.Entry(fm4_pin, textvariable=m4_pin_file, font=(F, 10)).grid(row=0, column=0, sticky='ew', padx=(14, 4), pady=(6, 4), columnspan=2)
    ttk.Button(fm4_pin, text='浏览', command=lambda: (f := filedialog.askopenfilename(
        title='选择管脚表', filetypes=[('表格文件','*.csv *.xlsx'),('CSV','*.csv'),('Excel','*.xlsx'),('All','*.*')])) and m4_pin_file.set(f),
        style='Normal.TButton').grid(row=0, column=2, padx=(4, 4), pady=(6, 4))
    ttk.Button(fm4_pin, text='解析', command=lambda: _m4_parse_pin(),
               style='Accent.TButton').grid(row=0, column=3, padx=(0, 14), pady=(6, 4))

    # ── 顶层文件 ──
    fm4_top = ttk.LabelFrame(t8_a4, text=' 顶层文件 (.v/.sv/.vhd) ')
    fm4_top.grid(row=1, column=0, sticky='ew', padx=12, pady=2)
    fm4_top.grid_columnconfigure(1, weight=1)
    m4_top_file = tk.StringVar()
    ttk.Entry(fm4_top, textvariable=m4_top_file, font=(F, 10)).grid(row=0, column=0, sticky='ew', padx=(14, 4), pady=(6, 4), columnspan=2)
    ttk.Button(fm4_top, text='浏览', command=lambda: (f := filedialog.askopenfilename(
        title='选择顶层文件', filetypes=[('Verilog/VHDL','*.v *.sv *.vhd *.vhdl'),('All','*.*')])) and m4_top_file.set(f),
        style='Normal.TButton').grid(row=0, column=2, padx=(4, 4), pady=(6, 4))
    ttk.Button(fm4_top, text='解析', command=lambda: _m4_parse_top(),
               style='Accent.TButton').grid(row=0, column=3, padx=(0, 14), pady=(6, 4))

    # ── 可拖拽分隔: 上=端口匹配区, 下=已匹配列表 ──
    m4_pane = ttk.PanedWindow(t8_a4, orient='vertical')
    m4_pane.grid(row=2, column=0, sticky='nsew', padx=12, pady=(0, 0))

    # ── 上区: 主映射区 (左列表 | 匹配按钮 | 右列表) ──
    m4_map_frame = ttk.Frame(m4_pane, style='TFrame')
    m4_map_frame.grid_columnconfigure(0, weight=1)  # 左列表
    m4_map_frame.grid_columnconfigure(2, weight=1)  # 右列表
    m4_map_frame.grid_rowconfigure(0, weight=1)

    # 左: 管脚表 Port 列表
    m4_left_frame = ttk.Frame(m4_map_frame, style='TFrame')
    m4_left_frame.grid(row=0, column=0, sticky='nsew', padx=(8, 2), pady=(6, 4))
    m4_left_frame.grid_columnconfigure(0, weight=1)
    m4_left_frame.grid_rowconfigure(0, weight=0)
    m4_left_frame.grid_rowconfigure(1, weight=1)

    ttk.Label(m4_left_frame, text='管脚表 Port', font=(F, 9, 'bold'),
              foreground=C['sub']).grid(row=0, column=0, sticky='w', padx=2, pady=(0, 2))
    m4_left_list = tk.Listbox(m4_left_frame, selectmode='extended', exportselection=False,
                               font=(M, 10), bg=C['ebg'], fg=C['fg'], relief='flat',
                               highlightthickness=0, activestyle='none')
    m4_left_scroll = ttk.Scrollbar(m4_left_frame, orient='vertical', command=m4_left_list.yview)
    m4_left_list.configure(yscrollcommand=m4_left_scroll.set)
    m4_left_list.grid(row=1, column=0, sticky='nsew')
    m4_left_scroll.grid(row=1, column=1, sticky='ns')

    # 中: 匹配按钮 (在左右列表之间居中)
    m4_mid_frame = ttk.Frame(m4_map_frame, style='TFrame')
    m4_mid_frame.grid(row=0, column=1, sticky='', padx=8, pady=(6, 4))
    ttk.Button(m4_mid_frame, text='→  匹配  →', command=lambda: _m4_match(),
               style='Accent.TButton').pack(pady=(0, 4))
    ttk.Button(m4_mid_frame, text='← 取消匹配 ←', command=lambda: _m4_unmatch(),
               style='Normal.TButton').pack()
    # 同名自动匹配
    ttk.Button(m4_mid_frame, text='⚡ 自动匹配', command=lambda: _m4_auto_match(),
               style='Normal.TButton').pack(pady=(12, 0))

    # 右: 顶层信号列表
    m4_right_frame = ttk.Frame(m4_map_frame, style='TFrame')
    m4_right_frame.grid(row=0, column=2, sticky='nsew', padx=(2, 8), pady=(6, 4))
    m4_right_frame.grid_columnconfigure(0, weight=1)
    m4_right_frame.grid_rowconfigure(0, weight=0)
    m4_right_frame.grid_rowconfigure(1, weight=1)

    ttk.Label(m4_right_frame, text='顶层信号', font=(F, 9, 'bold'),
              foreground=C['sub']).grid(row=0, column=0, sticky='w', padx=2, pady=(0, 2))
    m4_right_list = tk.Listbox(m4_right_frame, selectmode='extended', exportselection=False,
                                font=(M, 10), bg=C['ebg'], fg=C['fg'], relief='flat',
                                highlightthickness=0, activestyle='none')
    m4_right_scroll = ttk.Scrollbar(m4_right_frame, orient='vertical', command=m4_right_list.yview)
    m4_right_list.configure(yscrollcommand=m4_right_scroll.set)
    m4_right_list.grid(row=1, column=0, sticky='nsew')
    m4_right_scroll.grid(row=1, column=1, sticky='ns')

    # ── 下区: 已匹配列表 ──
    m4_matched_frame = ttk.Frame(m4_pane, style='TFrame')
    m4_matched_frame.grid_columnconfigure(0, weight=1)
    m4_matched_frame.grid_rowconfigure(0, weight=1)
    # 可滚动 Canvas
    m4_matched_canvas = tk.Canvas(m4_matched_frame, bg=C['ebg'], highlightthickness=0)
    m4_matched_scroll = ttk.Scrollbar(m4_matched_frame, orient='vertical',
                                       command=m4_matched_canvas.yview)
    m4_matched_inner = ttk.Frame(m4_matched_canvas, style='TFrame')
    m4_matched_canvas.configure(yscrollcommand=m4_matched_scroll.set)
    m4_matched_canvas.create_window((0, 0), window=m4_matched_inner, anchor='nw')
    m4_matched_inner.bind('<Configure>',
        lambda e: m4_matched_canvas.configure(scrollregion=m4_matched_canvas.bbox('all')))
    m4_matched_canvas.bind('<Configure>',
        lambda e: m4_matched_canvas.itemconfig('all', width=m4_matched_canvas.winfo_width()-4) if m4_matched_canvas.find_all() else None)
    m4_matched_canvas.grid(row=0, column=0, sticky='nsew', padx=0, pady=0)
    m4_matched_scroll.grid(row=0, column=1, sticky='ns')

    # 添加两个面板到 PanedWindow
    m4_pane.add(m4_map_frame, weight=3)
    m4_pane.add(m4_matched_frame, weight=1)

    # 状态栏
    m4_status = tk.StringVar(value='分别加载管脚表和顶层文件后开始匹配')
    m4_btn_frame = ttk.Frame(t8_a4, style='TFrame')
    m4_btn_frame.grid(row=3, column=0, sticky='ew', padx=12, pady=(2, 8))
    ttk.Label(m4_btn_frame, textvariable=m4_status, foreground=C['sub'], font=(F, 8)).pack(side='left', padx=(4, 8))
    ttk.Button(m4_btn_frame, text='💾 生成新文件', command=lambda: _m4_save_csv(),
               style='Accent.TButton').pack(side='right', padx=(0, 4))
    ttk.Button(m4_btn_frame, text='❌ 清除所有匹配', command=lambda: _m4_clear_all(),
               style='Normal.TButton').pack(side='right', padx=(0, 4))

    m4_parsed_pins = []     # [{port, pin, dir, iostd, ...}, ...]  from CSV
    m4_top_signals = []     # ['sys_clk', 'cpu_rst_n', ...]  from top file
    m4_port_map = {}        # {pin_port: top_signal}  -- current matches
    m4_matched_labels = {}  # {pin_port: tk.Label widget} -- for easy removal

    # ── 解析管脚表 ──
    def _m4_parse_pin():
        import csv as _csv
        fp = m4_pin_file.get().strip()
        if not fp or not os.path.isfile(fp):
            messagebox.showerror('错误', '请选择有效的管脚表文件')
            return
        m4_parsed_pins.clear()
        m4_port_map.clear()
        _m4_refresh_all()
        ext = os.path.splitext(fp)[1].lower()
        try:
            if ext == '.csv':
                header, rows = _parse_csv(fp)
            elif ext == '.xlsx':
                full = _xlsx_fallback_via_stdlib(fp)
                if not full:
                    m4_status.set('xlsx 解析失败'); return
                header = full[0] if full else None
                rows = full[1:] if len(full) > 1 else []
            else:
                m4_status.set(f'不支持的文件格式: {ext}'); return
        except Exception as e:
            m4_status.set(f'文件读取失败: {e}'); return

        if not header:
            m4_status.set('管脚表解析失败: 无表头'); return

        col_map = _detect_columns(header)
        if 'port' not in col_map.values():
            m4_status.set('未找到 Port 列 (尝试了: port/signal/name 等)'); return

        for row in rows:
            entry = {}
            for ci, field in col_map.items():
                if ci < len(row):
                    entry[field] = row[ci].strip()
            pp = entry.get('port', '').strip()
            if not pp: continue
            # 处理多位宽: ddr_addr[14:0] → 展开为 ddr_addr[0]..ddr_addr[14]
            bus_match = re.match(r'^(\w+)\s*\[(\d+):(\d+)\]\s*$', pp)
            if bus_match:
                base = bus_match.group(1); hi = int(bus_match.group(2)); lo = int(bus_match.group(3))
                step = 1 if hi >= lo else -1
                for bit in range(hi, lo - step, -step):
                    bp = f'{base}[{bit}]'
                    e2 = dict(entry); e2['port'] = bp; e2['_bus_base'] = base
                    m4_parsed_pins.append(e2)
            else:
                entry['_bus_base'] = pp  # 单bit的bus_base就是自己
                m4_parsed_pins.append(entry)

        _m4_refresh_left_list()
        m4_status.set(f'管脚表: {len(m4_parsed_pins)} 个端口 | 顶层: {len(m4_top_signals)} 个信号')

    # ── 解析顶层 ──
    def _m4_parse_top():
        fp = m4_top_file.get().strip()
        if not fp or not os.path.isfile(fp):
            messagebox.showerror('错误', '请选择有效的顶层文件'); return
        with open(fp, 'r', encoding='utf-8', errors='replace') as f:
            content = f.read()
        import re as _re
        ports_found = []  # [(name, width), ...]
        ext = os.path.splitext(fp)[1].lower()
        if ext in ('.vhd', '.vhdl'):
            port_blocks = _re.findall(r'PORT\s*\((.*?)\)\s*;', content, _re.DOTALL | _re.IGNORECASE)
            for pb in port_blocks:
                for line in pb.split('\n'):
                    line = line.strip()
                    if not line or line.startswith('--'): continue
                    m = _re.match(r'(\w+)\s*:\s*(in|out|inout|buffer)\s+', line, _re.IGNORECASE)
                    if m:
                        nm = m.group(1); w = '1'
                        wm = _re.search(r'VECTOR\s*\(\s*(\d+)\s+downto\s+(\d+)\)', line, _re.IGNORECASE)
                        if wm: w = str(int(wm.group(1)) - int(wm.group(2)) + 1)
                        ports_found.append((nm, w))
        else:
            mods = _re.findall(r'module\s+\w+\s*(?:#\s*\(.*?\)\s*)?\s*\((.*?)\)\s*;', content, _re.DOTALL | _re.IGNORECASE)
            if not mods:
                m4_status.set('未找到 module 定义'); return
            body = mods[0]
            body = _re.sub(r'//.*', '', body)
            body = _re.sub(r'/\*.*?\*/', '', body, flags=_re.DOTALL)
            sv_kw = {'input','output','inout','wire','reg','logic','signed','integer',
                     'tri','wand','wor','supply0','supply1','tri0','tri1','triand','trior','trireg'}
            depth = 0; cur = ''
            for ch in body:
                if ch == '(': depth += 1
                elif ch == ')': depth -= 1
                if ch == ',' and depth == 0:
                    tokens = cur.strip().split()
                    # 提取宽度
                    w = '1'
                    wm = _re.search(r'\[(\d+)\s*:\s*(\d+)\]', cur)
                    if wm: w = str(abs(int(wm.group(1)) - int(wm.group(2))) + 1)
                    for tok in reversed(tokens):
                        tok_clean = tok.rstrip(',; ').rstrip(')').rstrip(']')
                        if tok_clean.lower() not in sv_kw and _re.match(r'^\w+$', tok_clean) and not tok_clean.startswith('['):
                            ports_found.append((tok_clean, w)); break
                    cur = ''
                else: cur += ch
            if cur.strip():
                tokens = cur.strip().split()
                w = '1'
                wm = _re.search(r'\[(\d+)\s*:\s*(\d+)\]', cur)
                if wm: w = str(abs(int(wm.group(1)) - int(wm.group(2))) + 1)
                for tok in reversed(tokens):
                    tok_clean = tok.rstrip(',; ').rstrip(')').rstrip(']')
                    if tok_clean.lower() not in sv_kw and _re.match(r'^\w+$', tok_clean) and not tok_clean.startswith('['):
                        ports_found.append((tok_clean, w)); break

        m4_top_signals[:] = ports_found
        _m4_refresh_right_list()
        m4_status.set(f'管脚表: {len(m4_parsed_pins)} 个端口 | 顶层: {len(m4_top_signals)} 个信号')

    # ── 刷新左列表(管脚表端口) ──
    def _m4_refresh_left_list():
        m4_left_list.delete(0, 'end')
        # 按名称排序, 同一前缀的信号聚在一起便于框选
        sorted_pins = sorted(m4_parsed_pins, key=lambda x: x.get('port', ''))
        for pin in sorted_pins:
            pp = pin.get('port', '').strip()
            if not pp: continue
            m4_left_list.insert('end', pp)
            if pp in m4_port_map and m4_port_map[pp]:
                m4_left_list.itemconfig('end', fg=C['green'], selectforeground=C['green'])

    # ── 刷新右列表(顶层信号) ──
    def _m4_refresh_right_list():
        m4_right_list.delete(0, 'end')
        used_signals = set(m4_port_map.values())  # 现在都是单 bit 如 ddr3_addr[0]
        for sig, width in m4_top_signals:
            w_int = int(width)
            if w_int > 1:
                # 展开总线为单 bit
                for bit in range(w_int):
                    entry = f'{sig}[{bit}]'
                    m4_right_list.insert('end', entry)
                    if entry in used_signals:
                        m4_right_list.itemconfig('end', fg=C['blue'], selectforeground=C['blue'])
            else:
                m4_right_list.insert('end', sig)
                if sig in used_signals:
                    m4_right_list.itemconfig('end', fg=C['blue'], selectforeground=C['blue'])

    # ── 刷新已匹配区 ──
    def _m4_refresh_matched():
        for w in m4_matched_inner.winfo_children():
            w.destroy()
        m4_matched_labels.clear()
        # 表头
        ttk.Label(m4_matched_inner, text='已匹配 (双击或点 ✕ 取消)', font=(F, 9, 'bold'),
                  foreground=C['sub']).pack(anchor='w', padx=14, pady=(6, 4))
        if not m4_port_map:
            ttk.Label(m4_matched_inner, text='  暂无匹配', foreground=C['sub'],
                      font=(F, 8, 'italic')).pack(anchor='w', padx=4)
            return
        import itertools as _it
        for i, (pin_port, top_sig) in enumerate(m4_port_map.items()):
            if not top_sig: continue
            frame = ttk.Frame(m4_matched_inner, style='TFrame')
            frame.pack(fill='x', padx=2, pady=1)
            lbl = ttk.Label(frame, text=f'{pin_port}  →  {top_sig}',
                           font=(M, 9), foreground=C['green'])
            lbl.pack(side='left', padx=4)
            btn = ttk.Button(frame, text='✕', width=3,
                            command=lambda pp=pin_port: _m4_remove_pair(pp),
                            style='Normal.TButton')
            btn.pack(side='right', padx=(8, 4))
            # 双击取消
            lbl.bind('<Double-1>', lambda e, pp=pin_port: _m4_remove_pair(pp))
            m4_matched_labels[pin_port] = frame
        _m4_update_status()

    # ── 匹配 ──
    def _m4_match():
        left_sel = [m4_left_list.get(i).strip() for i in m4_left_list.curselection()]
        right_sel = [m4_right_list.get(i).strip() for i in m4_right_list.curselection()]
        if not left_sel:
            messagebox.showinfo('提示', '请在左侧选择管脚表端口')
            return
        if not right_sel:
            messagebox.showinfo('提示', '请在右侧选择顶层信号')
            return
        # 一一对应, 按数量少的来
        count = min(len(left_sel), len(right_sel))
        for i in range(count):
            m4_port_map[left_sel[i]] = right_sel[i]
        _m4_refresh_all()

    # ── 取消匹配 ──
    def _m4_unmatch():
        left_sel = [m4_left_list.get(i).strip() for i in m4_left_list.curselection()]
        if not left_sel:
            messagebox.showinfo('提示', '请在左侧选择要取消匹配的端口')
            return
        for pp in left_sel:
            if pp in m4_port_map:
                del m4_port_map[pp]
        _m4_refresh_all()

    # ── 移除单对 ──
    def _m4_remove_pair(pp):
        if pp in m4_port_map:
            del m4_port_map[pp]
        _m4_refresh_all()

    # ── 自动匹配同名 ──
    def _m4_auto_match():
        if not m4_parsed_pins or not m4_top_signals:
            messagebox.showinfo('提示', '请先解析管脚表和顶层文件')
            return
        # 构建右列表所有展开后的单 bit 信号集合
        all_top_bits = set()
        for s, w in m4_top_signals:
            w_int = int(w)
            if w_int > 1:
                for bit in range(w_int):
                    all_top_bits.add(f'{s}[{bit}]')
            else:
                all_top_bits.add(s)
        auto = 0
        for pin in m4_parsed_pins:
            pp = pin.get('port', '').strip()
            if not pp or pp in m4_port_map:
                continue
            if pp in all_top_bits:
                m4_port_map[pp] = pp
                auto += 1
        _m4_refresh_all()
        m4_status.set(f'自动匹配 {auto} 个同名端口')

    # ── 清除所有匹配 ──
    def _m4_clear_all():
        if m4_port_map:
            if messagebox.askyesno('确认', f'确定清除所有 {len(m4_port_map)} 个匹配?'):
                m4_port_map.clear()
                _m4_refresh_all()

    # ── 刷新全部 ──
    def _m4_refresh_all():
        _m4_refresh_left_list()
        _m4_refresh_right_list()
        _m4_refresh_matched()
        _m4_update_status()

    # ── 更新状态 ──
    def _m4_update_status():
        matched = sum(1 for v in m4_port_map.values() if v)
        m4_status.set(f'已匹配 {matched}/{len(m4_parsed_pins)} 个端口 | 管脚表: {len(m4_parsed_pins)} | 顶层: {len(m4_top_signals)}')

    # ── 生成新文件 ──
    def _m4_save_csv():
        if not m4_port_map:
            messagebox.showinfo('提示', '没有匹配的端口，请先进行匹配'); return
        initial = os.path.splitext(os.path.basename(m4_pin_file.get() or 'pinout'))[0] + '_mapped.csv'
        fp = filedialog.asksaveasfilename(title='保存映射后的管脚表 (仅匹配的端口)', defaultextension='.csv',
            filetypes=[('CSV','*.csv'),('Excel','*.xlsx')], initialfile=initial)
        if not fp:
            return
        try:
            # 从原文件获取表头和列映射
            orig_fp = m4_pin_file.get()
            if os.path.isfile(orig_fp):
                hdr, _ = _parse_csv(orig_fp)
                col_map = _detect_columns(hdr)
            else:
                hdr = list(m4_parsed_pins[0].keys()) if m4_parsed_pins else []
                col_map = {i: k for i, k in enumerate(hdr)}

            # 建立反向索引: 原始header名 → entry中的key
            hdr_to_key = {}
            for i, h in enumerate(hdr):
                if i in col_map:
                    hdr_to_key[h] = col_map[i]

            ext = os.path.splitext(fp)[1].lower()
            if ext == '.csv':
                import csv as _csv
                with open(fp, 'w', newline='', encoding='utf-8-sig') as f:
                    w = _csv.writer(f)
                    w.writerow(hdr)
                    count = 0
                    for pin in m4_parsed_pins:
                        pp = pin.get('port', '').strip()
                        if pp not in m4_port_map or not m4_port_map[pp]:
                            continue
                        mapped_name = m4_port_map[pp]
                        row = []
                        for h in hdr:
                            key = hdr_to_key.get(h, h)
                            if key in ('port',) or h.lower() in ('port',):
                                row.append(mapped_name)  # 替换为映射后的名
                            else:
                                row.append(pin.get(key, pin.get(h, '')))
                        w.writerow(row)
                        count += 1
                    m4_status.set(f'已保存: {os.path.basename(fp)} — {count} 个匹配端口')
            elif ext == '.xlsx':
                _save_xlsx_simple(fp, hdr, m4_parsed_pins, m4_port_map, hdr_to_key,
                                  'Port' if 'Port' in hdr else (next((h for h in hdr if h.lower()=='port'), hdr[0])))
                count = sum(1 for pin in m4_parsed_pins
                           if pin.get('port','').strip() in m4_port_map and m4_port_map[pin.get('port','').strip()])
                m4_status.set(f'已保存: {os.path.basename(fp)} — {count} 个匹配端口')
            else:
                messagebox.showerror('格式错误', '仅支持 .csv 和 .xlsx')
        except Exception as e:
            messagebox.showerror('保存失败', str(e))

    def _save_xlsx_simple(fp, hdr, pins, port_map, hdr_to_key=None, port_col_name='Port'):
        """简单的 xlsx 保存 (不使用 openpyxl)"""
        import zipfile
        if hdr_to_key is None:
            hdr_to_key = {h: h for h in hdr}
        count = 0
        rows_xml = ['<sheetData>']
        for pin in pins:
            pp = pin.get('port', '').strip()
            if pp not in port_map or not port_map[pp]:
                continue
            mapped_name = port_map[pp]
            cells = []
            for ci, h in enumerate(hdr):
                col_letter = chr(65 + ci) if ci < 26 else 'A' + chr(65 + ci - 26)
                key = hdr_to_key.get(h, h)
                if key in ('port',) or h.lower() in ('port',):
                    val = mapped_name
                else:
                    val = pin.get(key, pin.get(h, ''))
                cells.append(f'<c r="{col_letter}{count+1}" t="inlineStr"><is><t>{_xml_esc(val)}</t></is></c>')
            rows_xml.append(f'<row r="{count+1}">{"".join(cells)}</row>')
            count += 1
        rows_xml.append('</sheetData>')

        # 表头行
        hdr_cells = []
        for ci, h in enumerate(hdr):
            col_letter = chr(65 + ci) if ci < 26 else 'A' + chr(65 + ci - 26)
            hdr_cells.append(f'<c r="{col_letter}1" t="inlineStr"><is><t>{_xml_esc(h)}</t></is></c>')
        rows_xml.insert(1, f'<row r="1">{"".join(hdr_cells)}</row>')

        sheet_xml = f'''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
        <worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">
        {''.join(rows_xml)}
        </worksheet>'''

        with zipfile.ZipFile(fp, 'w', zipfile.ZIP_DEFLATED) as zf:
            zf.writestr('[Content_Types].xml', '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
<Default Extension="xml" ContentType="application/xml"/>
<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>
<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
</Types>''')
            zf.writestr('_rels/.rels', '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>''')
            zf.writestr('xl/workbook.xml', '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
<sheets><sheet name="mapped_ports" sheetId="1" r:id="rId1"/></sheets>
</workbook>''')
            zf.writestr('xl/_rels/workbook.xml.rels', '''<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>
</Relationships>''')
            zf.writestr('xl/worksheets/sheet1.xml', sheet_xml)

    def _xml_esc(s):
        return str(s).replace('&','&amp;').replace('<','&lt;').replace('>','&gt;').replace('"','&quot;')
    # ── 子页 1: 管脚约束 (原 Tab 8 全部内容) ──
    t8_a1 = ttk.Frame(t8_nb, style='TFrame')
    t8_nb.add(t8_a1, text='  📌 管脚约束  ')
    t8_a1.grid_rowconfigure(3, weight=1)  # PanedWindow (管脚表 + XDC, 可拖拽分界)
    t8_a1.grid_columnconfigure(0, weight=1)

    # --- I/O 标准 → VCCO 电压映射 (7 系列) ---
    _IO_VCCO = {
        'LVCMOS33':3.3,'LVCMOS25':2.5,'LVCMOS18':1.8,'LVCMOS15':1.5,'LVCMOS12':1.2,
        'LVTTL':3.3,'PCI33_3':3.3,
        'SSTL15':1.5,'SSTL135':1.35,'SSTL18':1.8,
        'SSTL15_R':1.5,'SSTL135_R':1.35,'SSTL18_R':1.8,
        'HSTL_I':1.5,'HSTL_II':1.5,'HSTL_I_18':1.8,'HSTL_II_18':1.8,
        'HSTL_I_R':1.5,'HSTL_II_R':1.5,'HSUL_12':1.2,'POD12':1.2,
        'LVDS_25':2.5,'LVDS':2.5,'BLVDS_25':2.5,'MINI_LVDS_25':2.5,
        'PPDS_25':2.5,'RSDS_25':2.5,'TMDS_33':3.3,
        'DIFF_SSTL15':1.5,'DIFF_SSTL135':1.35,'DIFF_SSTL18':1.8,
        'DIFF_HSTL_I':1.5,'DIFF_HSTL_II':1.5,
        'DIFF_HSTL_I_18':1.8,'DIFF_HSTL_II_18':1.8,
        'DIFF_HSUL_12':1.2,'DIFF_POD12':1.2,'MOBILE_DDR':1.8,
    }

    def _get_vcco(iostd):
        """查找 I/O 标准对应的 VCCO，返回 (voltage, matched_key) 或 (None, None)
        兼容: LVCMOS33V3 / LVCMOS33V2 / LVCMOS33_BANK13 等"电平+Bank后缀"写法
        """
        if not iostd: return None, None
        k = iostd.strip().upper()
        if k in _IO_VCCO: return _IO_VCCO[k], k
        # 模糊匹配：去掉尾部 _V\d / _BANK\d / _R / _T / _D / _S 等后缀
        base = re.sub(r'(_V\d+|_BANK\d+|_(R|T|D|S))$', '', k)
        if base in _IO_VCCO: return _IO_VCCO[base], base
        return None, None

    # --- 列名自动识别 ---
    _COL_ALIASES = {
        'port': ['port','signal','name','pin_name','net','信号名','端口名','信号',
                 'adr','address','addr','fpga_name','efr_name','signal_name'],
        'pin':  ['pin','package_pin','location','loc','管脚','引脚','pin#','package',
                 'pin_number','pin#'],
        'dir':  ['dir','direction','io','mode','方向','in/out','i/o'],
        'iostd':['iostandard','io_standard','standard','lvcmos','lvds','电平标准','电平','iostd'],
        'bank': ['bank','bank#','bank号','bank编号','fpga_bank'],
        'drive':['drive','drive_strength','驱动','驱动强度','drive(ma)'],
        'slew': ['slew','slew_rate','斜率','slew_rate','sr'],
        'pull': ['pull','pulltype','pull_type','上下拉','pullup'],
    }

    def _detect_columns(header_row):
        """返回 {col_index: field_key} 映射
        匹配策略: 1) 完全相等  2) header 含别名  3) 别名含 header (短别名)
        """
        idx_map = {}
        for i, col_name in enumerate(header_row):
            cn = col_name.strip().lower().replace(' ', '_').replace('-', '_')
            if not cn:
                continue
            for field, aliases in _COL_ALIASES.items():
                if field in idx_map.values():
                    continue
                for a in aliases:
                    an = a.lower().replace(' ', '_')
                    if cn == an or an in cn or cn in an:
                        idx_map[i] = field
                        break
        return idx_map

    # --- 解析 ---
    def _parse_csv(filepath):
        import csv
        with open(filepath, 'r', encoding='utf-8-sig', errors='replace') as f:
            # 检测分隔符
            sample = f.read(8192)
            f.seek(0)
            dialect = csv.Sniffer().sniff(sample, delimiters=',;\t')
            reader = csv.reader(f, dialect)
            header = next(reader, None)
            if not header: return None, None
            rows = [row for row in reader if any(c.strip() for c in row)]
        return header, rows

    def _xlsx_fallback_via_stdlib(filepath):
        """
        纯标准库解析 .xlsx: zipfile + xml.etree.
        当 openpyxl 不可用 (便携/离线环境) 时, _parse_xlsx 会静默回退到这里.
        返回值: full_grid (list[list[str]]) 或 None (文件不是合法 .xlsx).
        设计目标: 输出与 openpyxl 分支的 full_grid 形状完全一致,
                  让后续的合并单元格传播 / 表头探测 / 行过滤逻辑直接复用.
        .xlsx = zip 容器, 内含:
          xl/sharedStrings.xml        共享字符串池
          xl/worksheets/sheet1.xml    单元格; 字符串引用 t="s" + 池下标,
                                       或 t="inlineStr" + <is><t>...</t></is>
        """
        import zipfile
        import xml.etree.ElementTree as ET
        import re as _re

        NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
        _CELL_REF = _re.compile(r'^([A-Za-z]+)(\d+)$')

        def _col_idx(letters):
            n = 0
            for ch in letters:
                n = n * 26 + (ord(ch.upper()) - ord('A') + 1)
            return n - 1

        def _ref_to_rc(ref):
            """'B3' -> (row_idx=2, col_idx=1) 全部 0-indexed"""
            m = _CELL_REF.match(ref)
            if not m:
                return None
            return int(m.group(2)) - 1, _col_idx(m.group(1))

        def _cell_text(c):
            """统一提取一个 <c> 元素的文本内容"""
            t = c.get('t', 'n')
            if t == 's':
                # 共享字符串池引用
                v = c.find(f'{NS}v')
                if v is None or v.text is None:
                    return ''
                try:
                    idx = int(v.text)
                except (TypeError, ValueError):
                    return ''
                return shared[idx] if 0 <= idx < len(shared) else ''
            if t == 'inlineStr':
                # <is><t>...</t></is>
                is_el = c.find(f'{NS}is')
                if is_el is None:
                    return ''
                t_el = is_el.find(f'{NS}t')
                return t_el.text if (t_el is not None and t_el.text is not None) else ''
            if t == 'str':
                # 公式字符串结果
                v = c.find(f'{NS}v')
                return v.text if (v is not None and v.text is not None) else ''
            # 数值/布尔/日期/空: 转为字符串
            v = c.find(f'{NS}v')
            if v is None or v.text is None:
                return ''
            return v.text

        try:
            with zipfile.ZipFile(filepath, 'r') as zf:
                names = set(zf.namelist())

                # 1) 共享字符串池
                shared = []
                if 'xl/sharedStrings.xml' in names:
                    root = ET.fromstring(zf.read('xl/sharedStrings.xml'))
                    for si in root.findall(f'{NS}si'):
                        # 一个 si 可能有多个 <t> (富文本拼接)
                        parts = [t_el.text or ''
                                 for t_el in si.iter(f'{NS}t')]
                        shared.append(''.join(parts).strip())

                # 2) 找第一个 sheet 的 xml 路径
                sheet_path = None
                for cand in ('xl/worksheets/sheet1.xml',
                             'xl/worksheets/sheet.xml'):
                    if cand in names:
                        sheet_path = cand
                        break
                if not sheet_path:
                    # 兜底: 扫描 worksheets/ 目录
                    for n in names:
                        if n.startswith('xl/worksheets/sheet') and n.endswith('.xml'):
                            sheet_path = n
                            break
                if not sheet_path:
                    return None

                # 3) 解析 sheet xml
                root = ET.fromstring(zf.read(sheet_path))
                sheet_data = root.find(f'{NS}sheetData')
                if sheet_data is None:
                    return None

                # 收集每个 row 的所有 cell 引用, 同时算出行/列范围
                max_row = 0
                max_col = 0
                rows_meta = []  # [(row_idx, [(col_idx, cell_text), ...]), ...]
                for row in sheet_data.findall(f'{NS}row'):
                    r_attr = row.get('r')
                    if r_attr:
                        try:
                            r_idx = int(r_attr) - 1
                        except ValueError:
                            r_idx = max_row
                    else:
                        r_idx = max_row
                    if r_idx > max_row:
                        max_row = r_idx
                    cells = []
                    for c in row.findall(f'{NS}c'):
                        ref = c.get('r')
                        if not ref:
                            continue
                        rc = _ref_to_rc(ref)
                        if rc is None:
                            continue
                        _, c_idx = rc
                        if c_idx > max_col:
                            max_col = c_idx
                        cells.append((c_idx, _cell_text(c)))
                    rows_meta.append((r_idx, cells))

                # 4) 构造全零填充的二维表
                if max_row < 0 or max_col < 0:
                    return None
                full_grid = [[''] * (max_col + 1) for _ in range(max_row + 1)]
                for r_idx, cells in rows_meta:
                    for c_idx, txt in cells:
                        full_grid[r_idx][c_idx] = (txt or '').strip()

                # 5) 合并单元格值传播 (sheet xml 里 <mergeCells><mergeCell ref="A1:B2"/>)
                merged_value = {}
                mc = root.find(f'{NS}mergeCells')
                if mc is not None:
                    for mr in mc.findall(f'{NS}mergeCell'):
                        ref = mr.get('ref', '')
                        if ':' not in ref:
                            continue
                        start, end = ref.split(':', 1)
                        s = _ref_to_rc(start)
                        e = _ref_to_rc(end)
                        if s is None or e is None:
                            continue
                        r1, c1 = s
                        r2, c2 = e
                        v = (full_grid[r1][c1] if r1 < len(full_grid) and c1 < len(full_grid[r1]) else '')
                        v = (v or '').strip()
                        if not v:
                            continue
                        for rr in range(r1, r2 + 1):
                            for cc in range(c1, c2 + 1):
                                merged_value[(rr, cc)] = v
                for (rr, cc), v in merged_value.items():
                    if 0 <= rr < len(full_grid) and 0 <= cc < len(full_grid[rr]):
                        if not full_grid[rr][cc]:
                            full_grid[rr][cc] = v

                return full_grid
        except Exception:
            # zip 损坏 / xml 非法 / 缺关键文件 → 视为不可解析, 让上层提示
            return None

    def _parse_xlsx(filepath):
        """
        解析 Excel 管脚表 (.xlsx 用 openpyxl, .xls 用 xlrd)
        当 openpyxl 不可用时, 自动回退到内置标准库解析 (_xlsx_fallback_via_stdlib),
        对用户完全透明 — 不会弹 "需安装 openpyxl" 的错误框.
        """
        ext = os.path.splitext(filepath)[1].lower()
        # 把内置提示集中到模块属性, 方便统一维护
        missing = lambda pkg, hint: (
            f'需安装 {pkg} 以读取 {hint} 文件。\n'
            f'  方法 1 (联网):  pip install {pkg}\n'
            f'  方法 2 (离线):  把对应的 .whl 放进 _wheels\\ 目录后重跑 setup_offline.bat\n'
            f'  方法 3 (兜底):  打开 Excel, 「另存为 CSV UTF-8」再用本工具导入'
        )
        if ext == '.xls':
            # .xls 是旧二进制 BIFF 格式, 纯标准库无法解析, 必须用 xlrd
            try:
                import xlrd
            except ImportError:
                return None, missing('xlrd', '.xls')
            wb = xlrd.open_workbook(filepath)
            ws = wb.sheet_by_index(0)
            full_grid = []
            for r in range(ws.nrows):
                full_grid.append([str(ws.cell_value(r, c)).strip() if ws.cell_value(r, c) != '' else ''
                                  for c in range(ws.ncols)])
            if not full_grid:
                return None, 'Excel 文件为空'
            # .xls 没有合并单元格 API, 跳过传播
            n_cols = ws.ncols
        else:
            # .xlsx 是 ZIP 容器, 优先用 openpyxl; 缺失时静默回退到内置 zipfile+xml
            full_grid = None
            try:
                import openpyxl
                wb = openpyxl.load_workbook(filepath, read_only=False, data_only=True)
                ws = wb.active
                _ogrid = []
                for row in ws.iter_rows(values_only=True):
                    _ogrid.append([(str(v).strip() if v is not None else '') for v in row])
                if _ogrid:
                    full_grid = _ogrid
                else:
                    wb.close()
                    return None, 'Excel 文件为空'
                _max_col = max((len(r) for r in full_grid), default=0)
                for r in full_grid:
                    if len(r) < _max_col:
                        r.extend([''] * (_max_col - len(r)))
                # 用 openpyxl 的合并单元格 API 做值传播
                _merged_value = {}
                for mr in ws.merged_cells.ranges:
                    try:
                        _r1, _c1, _r2, _c2 = mr.min_row, mr.min_col, mr.max_row, mr.max_col
                    except Exception:
                        continue
                    _v = ws.cell(row=_r1, column=_c1).value
                    _v = str(_v).strip() if _v is not None else ''
                    if not _v:
                        continue
                    for _rr in range(_r1, _r2 + 1):
                        for _cc in range(_c1, _c2 + 1):
                            if 1 <= _rr <= len(full_grid) and 1 <= _cc <= _max_col:
                                _merged_value[(_rr, _cc)] = _v
                for (_rr, _cc), _v in _merged_value.items():
                    if 1 <= _rr <= len(full_grid) and 1 <= _cc <= len(full_grid[_rr - 1]):
                        if not full_grid[_rr - 1][_cc - 1]:
                            full_grid[_rr - 1][_cc - 1] = _v
                wb.close()
            except ImportError:
                # openpyxl 不在 → 静默走内置标准库, 不要弹错误框
                full_grid = _xlsx_fallback_via_stdlib(filepath)
                if full_grid is None:
                    return None, ('无法解析 .xlsx 文件 (zip 结构异常或非标准格式)。\n'
                                  '建议:  打开 Excel, 「另存为 CSV UTF-8」再导入。')
            if not full_grid:
                return None, 'Excel 文件为空'
            n_cols = max((len(r) for r in full_grid), default=0)

        # --- 3) 探测表头行 (在前 30 行内) ---
        _HDR_KW = ('port', 'pin', 'signal', 'name', '管脚', '引脚', '端口', 'iostandard', 'direction')
        header_idx = -1
        probe_limit = min(30, len(full_grid))
        for i in range(probe_limit):
            row = full_grid[i]
            non_empty = [c for c in row if c]
            if len(non_empty) < 2:
                continue  # 合并占位行, 跳过
            if len(set(non_empty)) == 1:
                continue  # 整行同一个值 (行内合并), 跳过
            low = ' '.join(row).lower()
            if any(kw in low for kw in _HDR_KW):
                header_idx = i
                break
        if header_idx < 0:
            # 兜底: 找第一个"非空值种类 >= 3"的行当表头
            for i in range(probe_limit):
                row = full_grid[i]
                non_empty = [c for c in row if c]
                if len(non_empty) >= 3 and len(set(non_empty)) >= 3:
                    header_idx = i
                    break
        if header_idx < 0:
            header_idx = 0  # 最终兜底
        header = full_grid[header_idx]

        # --- 4) 数据行: 表头之后的非空行 ---
        rows = []
        for row in full_grid[header_idx + 1:]:
            if any(c for c in row):
                rows.append(row)

        # --- 5) 排除"组标题行" (整行同一值) 与 中文描述行 ---
        filtered = []
        for row in rows:
            non_empty = [c for c in row if c]
            if not non_empty:
                continue
            unique = set(non_empty)
            if len(unique) == 1:
                # 整行同一个值 → 合并单元格组标题, 跳过
                continue
            # 首列含中文 + 不像英文标识符 → 描述/分组行, 跳过
            first = non_empty[0]
            if re.search(r'[\u4e00-\u9fff]', first) and not re.match(r'^[A-Za-z_][\w\[\]:]*$', first):
                continue
            filtered.append(row)
        rows = filtered

        if ext != '.xls':
            wb.close()
        return header, rows

    # --- XDC 生成 ---
    def _gen_xdc(pins_data, opts):
        """
        pins_data: list[{port, pin, dir, iostd, bank, drive, slew, pull}]
        opts: {drive, slew, pull}
        返回 (xdc_str, bank_warnings)
        """
        lines = []
        lines.append('# ====== Auto-generated by FPGA Toolbox ======')
        lines.append(f'# {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}')
        lines.append('')

        # 按方向分组
        groups = {'IN': [], 'OUT': [], 'INOUT': [], '': []}
        for p in pins_data:
            d_raw = (p.get('dir') or '').strip().upper()
            # 归一化: input→IN, output→OUT, bidir/inout/io→INOUT
            d_norm = {'INPUT': 'IN', 'OUTPUT': 'OUT',
                      'INOUT': 'INOUT', 'BIDIR': 'INOUT', 'BIDIRECTIONAL': 'INOUT',
                      'BI': 'INOUT', 'IO': 'INOUT', 'I/O': 'INOUT', 'IN/OUT': 'INOUT',
                      'I': 'IN', 'O': 'OUT'}.get(d_raw, d_raw)
            if d_norm in groups:
                groups[d_norm].append(p)
            else:
                groups[''].append(p)

        for grp_name in ('IN', 'OUT', 'INOUT', ''):
            grp = groups[grp_name]
            if not grp: continue
            section = {'IN':'Input Ports','OUT':'Output Ports',
                       'INOUT':'Inout Ports','':'Other Ports'}[grp_name]
            lines.append(f'# --- {section} ---')
            lines.append('')
            for p in grp:
                port = p.get('port','')
                pin  = p.get('pin','')
                iostd = p.get('iostd','')
                if not port or not pin: continue
                lines.append(f'# {port}  (dir={grp_name or "?"})')
                lines.append(f'set_property PACKAGE_PIN {pin} [get_ports {{{port}}}]')
                if iostd:
                    lines.append(f'set_property IOSTANDARD {iostd} [get_ports {{{port}}}]')
                if opts.get('drive') and p.get('drive'):
                    lines.append(f'set_property DRIVE {p["drive"]} [get_ports {{{port}}}]')
                if opts.get('slew') and p.get('slew'):
                    lines.append(f'set_property SLEW {p["slew"]} [get_ports {{{port}}}]')
                if opts.get('pull') and p.get('pull'):
                    lines.append(f'set_property PULLTYPE {p["pull"]} [get_ports {{{port}}}]')
                lines.append('')

        # Bank 电压检查
        bank_warnings = []
        bank_map = {}  # bank → [(port, iostd, vcco)]
        for p in pins_data:
            bank = p.get('bank','').strip()
            iostd = p.get('iostd','').strip()
            if not bank or not iostd: continue
            v, _ = _get_vcco(iostd)
            bank_map.setdefault(bank, []).append((p.get('port',''), iostd, v))

        for bank, entries in sorted(bank_map.items(), key=lambda x: int(x[0]) if x[0].isdigit() else 999):
            vccos = set(e[2] for e in entries if e[2] is not None)
            if not vccos: continue
            if len(vccos) > 1:
                detail = ', '.join(f'{p}({s}→{v}V)' for p, s, v in entries[:8])
                bank_warnings.append(f'⚠ Bank {bank}: 电压冲突! {detail}')
            else:
                v = list(vccos)[0]
                bank_warnings.append(f'✅ Bank {bank}: 统一 {v}V')

        return '\n'.join(lines), bank_warnings

    # --- Tab 8 UI (子页 1: 管脚约束) ---
    # Row 0 — 文件选择
    fc8 = ttk.LabelFrame(t8_a1, text=' 管脚表文件 ', )
    fc8.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))
    fc8.grid_columnconfigure(1, weight=1)

    t8_file = tk.StringVar()
    ttk.Entry(fc8, textvariable=t8_file, font=(F, 10)).grid(
        row=0, column=0, sticky='ew', padx=(14, 4), pady=(8, 4), columnspan=2)
    ttk.Button(fc8, text='浏览',
               command=lambda: (f := filedialog.askopenfilename(
                   title='选择管脚表',
                   filetypes=[('表格文件','*.csv *.xlsx'),
                              ('CSV','*.csv'),('Excel','*.xlsx'),
                              ('All','*.*')])) and t8_file.set(f),
               style='Normal.TButton').grid(row=0, column=2, padx=(4, 4), pady=(8, 4))
    ttk.Button(fc8, text='解析', command=lambda: _t8_parse(),
               style='Accent.TButton').grid(row=0, column=3,
               padx=(0, 14), pady=(8, 4))

    # Row 1 — 选项
    fc8o = ttk.LabelFrame(t8_a1, text=' 生成选项 ', )
    fc8o.grid(row=1, column=0, sticky='ew', padx=12, pady=4)

    v8_drive = tk.BooleanVar(value=False)
    v8_slew  = tk.BooleanVar(value=False)
    v8_pull  = tk.BooleanVar(value=False)
    v8_bankcheck = tk.BooleanVar(value=False)
    _chk_row = ttk.Frame(fc8o, style='TFrame')
    _chk_row.pack(fill='x', padx=14, pady=(6, 6))
    for var, lbl in [(v8_drive,'DRIVE'),(v8_slew,'SLEW'),(v8_pull,'PULLTYPE'),
                     (v8_bankcheck,'Bank 电压检查')]:
        ttk.Checkbutton(_chk_row, text=lbl, variable=var,
                        style='TCheckbutton').pack(side='left', padx=(0, 10))


    # Row 2 — 预览表头
    ttk.Label(t8_a1, text='管脚表预览 (解析后自动显示)', foreground=C['sub'],
              font=(F, 9, 'bold')).grid(row=2, column=0, sticky='w',
              padx=16, pady=(6, 2))

    _t8_all_checked = True  # 初始全选
    # _t8_toggle_all 在后面按钮区定义 (需要 t8_tree 先存在)

    # Row 3 — PanedWindow (可拖拽调整预览/XDC分界)
    t8_pane = ttk.PanedWindow(t8_a1, orient='vertical')
    t8_pane.grid(row=3, column=0, sticky='nsew', padx=12, pady=(0, 4))
    # 上半: 管脚表预览 + Bank 日志 + 按钮
    t8_top = ttk.Frame(t8_pane, style='TFrame')
    t8_top.grid_rowconfigure(0, weight=1)  # tree
    t8_top.grid_rowconfigure(1, weight=0)  # bank
    t8_top.grid_rowconfigure(2, weight=0)  # buttons
    t8_top.grid_columnconfigure(0, weight=1)
    t8_pane.add(t8_top, weight=2)
    # 下半: XDC 预览
    t8_bot = ttk.Frame(t8_pane, style='TFrame')
    t8_bot.grid_rowconfigure(0, weight=1)
    t8_bot.grid_columnconfigure(0, weight=1)
    t8_pane.add(t8_bot, weight=1)

    # ── 上半: Treeview ──
    _T8_COLS = ('_sel','port','pin','dir','iostd','bank','drive','slew','pull')
    _T8_NAMES = {'_sel':'选择','port':'Port','pin':'Pin','dir':'Dir','iostd':'IOSTD',
                 'bank':'Bank','drive':'Drive','slew':'Slew','pull':'Pull'}
    t8_tree = ttk.Treeview(t8_top, columns=_T8_COLS, show='headings',
                           selectmode='browse', style='Treeview')
    for c in _T8_COLS:
        t8_tree.heading(c, text=_T8_NAMES.get(c, c))
        t8_tree.column(c, width=90, minwidth=60)
    t8_tree.column('_sel', width=44, minwidth=40)
    t8_tree.column('port', width=160)
    t8_tree.column('pin', width=100)
    t8_tree.column('iostd', width=120)
    t8_tree.grid(row=0, column=0, sticky='nsew')

    # ── 列宽拖拽状态 ──
    _t8_drag_col = None
    _t8_drag_start_x = 0
    _t8_drag_start_w = 0
    def _t8_get_col_edges():
        edges = {}
        x = 0
        for c in t8_tree['columns']:
            w = t8_tree.column(c, 'width')
            edges[c] = (x, x + w)
            x += w
        return edges
    def _t8_col_press(event):
        nonlocal _t8_drag_col, _t8_drag_start_x, _t8_drag_start_w
        if t8_tree.identify_region(event.x, event.y) != 'heading':
            return
        col = t8_tree.identify_column(event.x)
        if not col:
            return
        edges = _t8_get_col_edges()
        if col not in edges:
            return
        left, right = edges[col]
        if abs(event.x - right) > 6:
            return
        _t8_drag_col = col
        _t8_drag_start_x = event.x_root
        _t8_drag_start_w = t8_tree.column(col, 'width')
        t8_tree.configure(cursor='sb_h_double_arrow')
    def _t8_col_move(event):
        nonlocal _t8_drag_col, _t8_drag_start_w
        if _t8_drag_col:
            new_w = max(20, _t8_drag_start_w + event.x_root - _t8_drag_start_x)
            t8_tree.column(_t8_drag_col, width=new_w, minwidth=20)
    def _t8_col_release(event):
        nonlocal _t8_drag_col
        _t8_drag_col = None
        t8_tree.configure(cursor='')

    # 复选框切换 — release 避免和拖拽冲突
    def _t8_check_toggle(event):
        nonlocal _t8_drag_col
        if _t8_drag_col:
            return
        if t8_tree.identify_column(event.x) != '#1':
            return
        item = t8_tree.identify_row(event.y)
        if not item:
            return
        # locate pin by item ID
        children = t8_tree.get_children()
        if item not in children:
            return
        idx = children.index(item)
        if idx < len(t8_parsed_pins):
            pin = t8_parsed_pins[idx]
            pin['_sel'] = not pin.get('_sel', True)
            t8_tree.set(item, '_sel', '☑' if pin['_sel'] else '☐')
            # 更新状态栏选中计数
            sel_cnt = sum(1 for p in t8_parsed_pins if p.get('_sel', True))
            total = len(t8_parsed_pins)
            t8_status.set(f'已解析 {total} 个引脚（已选 {sel_cnt}/{total}）')
    t8_tree.bind('<ButtonRelease-1>', _t8_check_toggle)
    t8_tree.bind('<ButtonPress-1>', _t8_col_press, add='+')
    t8_tree.bind('<B1-Motion>', _t8_col_move, add='+')
    t8_tree.bind('<ButtonRelease-1>', _t8_col_release, add='+')

    t8_scroll = ttk.Scrollbar(t8_top, orient='vertical', command=t8_tree.yview)
    t8_scroll.grid(row=0, column=1, sticky='ns')
    t8_tree.configure(yscrollcommand=t8_scroll.set)

    # Row 1 — Bank 检查日志
    t8_bank_lf, t8_bank_log = _log_widget(t8_top, 4)
    t8_bank_lf.grid(row=1, column=0, sticky='nsew', pady=(2, 2))

    # ── 全选/取消全选 (需在 t8_tree 和 t8_parsed_pins 之后, f8btn 之前) ──
    def _t8_toggle_all():
        nonlocal _t8_all_checked
        _t8_all_checked = not _t8_all_checked
        mark = '☑' if _t8_all_checked else '☐'
        _t8_select_all_btn.config(text='☐ 取消全选' if _t8_all_checked else '☑ 全选')
        children = t8_tree.get_children()
        for i, pin in enumerate(t8_parsed_pins):
            pin['_sel'] = _t8_all_checked
            if i < len(children):
                t8_tree.set(children[i], '_sel', mark)
        total = len(t8_parsed_pins)
        sel_cnt = total if _t8_all_checked else 0
        t8_status.set(f'已解析 {total} 个引脚（已选 {sel_cnt}/{total}）')

    # Row 2 — 操作按钮 (全选在最前)
    f8btn = ttk.Frame(t8_top, style='TFrame')
    f8btn.grid(row=2, column=0, sticky='nsew', pady=4)
    _t8_select_all_btn = ttk.Button(f8btn, text='☐ 取消全选',
        command=_t8_toggle_all, style='Small.TButton')
    _t8_select_all_btn.pack(side='left', padx=(0, 10))
    ttk.Separator(f8btn, orient='vertical').pack(side='left', fill='y', padx=4)
    ttk.Button(f8btn, text='⚙  生成 XDC', command=lambda: _t8_gen_xdc(),
               style='Accent.TButton').pack(side='left', padx=(6, 6))
    ttk.Button(f8btn, text='💾  保存为 .xdc', command=lambda: _t8_save_xdc(),
               style='Success.TButton').pack(side='left', padx=(0, 6))
    ttk.Button(f8btn, text='📋  复制', command=lambda: _t8_copy_xdc(),
               style='Info.TButton').pack(side='left', padx=(0, 6))
    ttk.Button(f8btn, text='📤  导出更多...', command=lambda: _t8_export_menu(),
               style='Normal.TButton').pack(side='left', padx=(0, 6))
    t8_status = tk.StringVar(value='就绪')
    ttk.Label(f8btn, textvariable=t8_status, foreground=C['sub'],
              font=(F, 9)).pack(side='right', padx=(20, 0))

    # ── 下半: XDC 预览 ──
    t8_xdc_frame = ttk.LabelFrame(t8_bot, text=' XDC 预览 ', )
    t8_xdc_frame.grid(row=0, column=0, sticky='nsew')
    t8_xdc_frame.grid_rowconfigure(0, weight=1)
    t8_xdc_frame.grid_columnconfigure(0, weight=1)
    t8_xdc_text = tk.Text(t8_xdc_frame, font=(M, 9), bg=C['ebg'], fg=C['fg'],
                          insertbackground=C['fg'], relief='flat',
                          padx=10, pady=8, wrap='none')
    t8_xdc_text.grid(row=0, column=0, sticky='nsew')
    t8_xh_scroll = ttk.Scrollbar(t8_xdc_frame, orient='horizontal',
                                 command=t8_xdc_text.xview)
    t8_xh_scroll.grid(row=1, column=0, sticky='ew')
    t8_xdc_text.configure(xscrollcommand=t8_xh_scroll.set)
    # 阻止编辑但允许选择
    t8_xdc_text.bind('<Key>', lambda e: 'break')

    # --- 数据 ---
    t8_parsed_pins = []   # 解析后的引脚数据 [{port,pin,dir,iostd,...}, ...]
    t8_active_cols = list(_T8_COLS)  # 当前输入文件中实际存在的列
    t8_xdc_output = ''    # 生成的 XDC 文本

    def _t8_parse():
        """解析管脚表文件"""
        nonlocal t8_xdc_output, t8_active_cols, _t8_all_checked
        t8_parsed_pins.clear()
        t8_active_cols = list(_T8_COLS)
        t8_tree.delete(*t8_tree.get_children())
        t8_xdc_text.delete('1.0', 'end')
        t8_xdc_output = ''
        t8_bank_log.delete('1.0', 'end')

        fp = t8_file.get().strip()
        if not fp or not os.path.isfile(fp):
            messagebox.showerror('错误', '请选择有效的管脚表文件')
            return
        ext = os.path.splitext(fp)[1].lower()
        try:
            if ext == '.csv':
                header, rows = _parse_csv(fp)
                if header is None:
                    messagebox.showerror('错误', 'CSV 文件为空或格式不正确')
                    return
                if isinstance(rows, str):
                    messagebox.showerror('错误', rows)
                    return
            elif ext in ('.xlsx', '.xls'):
                result = _parse_xlsx(fp)
                if isinstance(result, tuple) and len(result) == 2 and result[0] is None:
                    messagebox.showerror('Excel 读取失败', result[1])
                    return
                header, rows = result
                if header is None:
                    messagebox.showerror('错误', 'Excel 文件为空或格式不正确')
                    return
            else:
                messagebox.showerror('错误', f'不支持的文件类型: {ext}\n请使用 .csv 或 .xlsx')
                return
        except Exception as e:
            messagebox.showerror('解析失败', str(e))
            return

        # 检测列
        col_map = _detect_columns(header)
        if 'port' not in col_map.values() or 'pin' not in col_map.values():
            t8_status.set(f'解析失败: 未识别到 Port/Pin 列。表头: {", ".join(header[:6])}')
            return

        # ── 根据输入表实际列, 动态识别活动列 ──
        t8_active_cols = ['_sel'] + [f for f in _T8_COLS if f in col_map.values() and f != '_sel']
        active_cols = t8_active_cols

        # 动态配置 Treeview 列 (按文件实际列, _sel 固定在首列)
        t8_tree.configure(columns=active_cols)
        for c in active_cols:
            t8_tree.heading(c, text=_T8_NAMES.get(c, c))
            t8_tree.column(c, width=90, minwidth=60)
        _T8_WIDE = {'port': 160, 'pin': 100, 'iostd': 120}
        for c, w in _T8_WIDE.items():
            if c in active_cols:
                t8_tree.column(c, width=w)
        # _sel 列窄
        if '_sel' in active_cols:
            t8_tree.column('_sel', width=44, minwidth=40)

        # 重置全选状态
        nonlocal _t8_all_checked
        _t8_all_checked = True
        _t8_select_all_btn.config(text='☐ 取消全选')

        # 映射行数据 (组标题行已在 _parse_xlsx 内被排除)
        for row in rows:
            entry = {f: '' for f in active_cols if f != '_sel'}
            for ci, field in col_map.items():
                if ci < len(row) and field in entry:
                    entry[field] = row[ci].strip()
            if entry['port'] and entry['pin']:
                entry['_sel'] = True  # 默认选中
                t8_parsed_pins.append(entry)
                t8_tree.insert('', 'end', values=['☑'] + [entry.get(c, '') for c in active_cols if c != '_sel'])

        t8_status.set(f'已解析 {len(t8_parsed_pins)} 个引脚（已选 {len(t8_parsed_pins)}/{len(t8_parsed_pins)}）')
        t8_bank_log.delete('1.0', 'end')

    def _t8_gen_xdc():
        """生成 XDC + Bank 检查 (仅生成勾选的引脚)"""
        nonlocal t8_xdc_output
        t8_xdc_output = ''
        t8_xdc_text.delete('1.0', 'end')
        t8_bank_log.delete('1.0', 'end')

        if not t8_parsed_pins:
            messagebox.showinfo('提示', '请先解析管脚表')
            return

        # 只生成勾选的引脚
        selected = [p for p in t8_parsed_pins if p.get('_sel', True)]
        if not selected:
            messagebox.showinfo('提示', '没有选中任何引脚，请先在左侧勾选')
            return

        opts = {'drive': v8_drive.get(), 'slew': v8_slew.get(),
                'pull': v8_pull.get()}
        xdc, warnings = _gen_xdc(selected, opts)
        t8_xdc_output = xdc
        t8_xdc_text.insert('1.0', xdc)

        if v8_bankcheck.get() and warnings:
            for w in warnings:
                color = C['red'] if '⚠' in w else C['green']
                _log(t8_bank_log, w, color)
        elif v8_bankcheck.get():
            _log(t8_bank_log, '✅ 无 Bank 电压冲突（或缺少 Bank 列信息）', C['green'])

        t8_status.set(f'XDC 已生成 ({len(selected)}/{len(t8_parsed_pins)} 个端口)')

    def _t8_save_xdc():
        if not t8_xdc_output:
            messagebox.showinfo('提示', '请先生成 XDC')
            return
        fp = filedialog.asksaveasfilename(
            title='保存 XDC 文件',
            defaultextension='.xdc',
            filetypes=[('XDC 文件','*.xdc'),('All','*.*')],
            initialfile=os.path.splitext(os.path.basename(
                t8_file.get() or 'pinout'))[0] + '.xdc')
        if fp:
            try:
                with open(fp, 'w', encoding='utf-8') as f:
                    f.write(t8_xdc_output)
                t8_status.set(f'已保存: {fp}')
            except OSError as e:
                messagebox.showerror('保存失败', str(e))

    def _t8_copy_xdc():
        """一键复制 XDC 到剪贴板"""
        if not t8_xdc_output:
            messagebox.showinfo('提示', '请先生成 XDC')
            return
        root.clipboard_clear()
        root.clipboard_append(t8_xdc_output)
        root.update()
        t8_status.set(f'✔ 已复制 {len(t8_xdc_output)} 字符到剪贴板')

    def _t8_export_menu():
        """导出更多选项弹窗"""
        if not t8_xdc_output:
            messagebox.showinfo('提示', '请先生成 XDC')
            return
        if not t8_parsed_pins:
            messagebox.showinfo('提示', '请先解析管脚表')
            return

        dlg = tk.Toplevel(root)
        dlg.title('导出选项')
        dlg.resizable(False, False)
        dlg.transient(root)
        dlg.grab_set()
        dlg.configure(bg=C['card'])
        dlg.geometry('540x440')

        # 标题
        header = tk.Frame(dlg, bg=C['blue'])
        header.pack(fill='x')
        tk.Label(header, text='📤  导出管脚约束', bg=C['blue'], fg='#ffffff',
                 font=(F, 12, 'bold'),
                 padx=20, pady=12).pack(anchor='w')

        body = tk.Frame(dlg, bg=C['card'])
        body.pack(fill='both', expand=True, padx=24, pady=16)

        tk.Label(body, text='选择导出格式:', bg=C['card'], fg=C['fg'],
                 font=(F, 10, 'bold')).pack(anchor='w', pady=(0, 10))

        def _opt_btn(text, desc, cmd, primary=False):
            f = tk.Frame(body, bg=C['card'])
            f.pack(fill='x', pady=4)
            btn = ttk.Button(f, text=text, command=cmd,
                             style='Accent.TButton' if primary else 'Normal.TButton')
            btn.pack(side='left', padx=(0, 12))
            tk.Label(f, text=desc, bg=C['card'], fg=C['sub'],
                     font=(F, 9)).pack(side='left')

        _opt_btn('📄  保存为 .xdc',
                 'Vivado 约束文件, 标准格式',
                 lambda: (dlg.destroy(), _t8_save_xdc()),
                 primary=True)
        _opt_btn('📜  保存为 .tcl',
                 'Vivado Tcl 脚本 (source xdc.tcl 可加载)',
                 lambda: (dlg.destroy(), _t8_save_tcl()))
        _opt_btn('📊  保存为 .csv',
                 '管脚表 (回写, 便于工程归档)',
                 lambda: (dlg.destroy(), _t8_save_csv()))
        _opt_btn('🏗  导出到 Vivado 工程',
                 '直接写入工程的 src/constrs 目录',
                 lambda: (dlg.destroy(), _t8_export_to_vivado()))
        _opt_btn('📋  生成完整报告 (HTML)',
                 '管脚表 + Bank 检查 + XDC 一体化',
                 lambda: (dlg.destroy(), _t8_export_html_report()))
        _opt_btn('📑  生成完整报告 (Markdown)',
                 '适合贴入 GitLab / 文档',
                 lambda: (dlg.destroy(), _t8_export_md_report()))

        # 底部关闭
        ttk.Button(dlg, text='关闭', command=dlg.destroy,
                   style='Normal.TButton').pack(pady=(0, 14))

        dlg.update_idletasks()
        x = root.winfo_x() + (root.winfo_width() - dlg.winfo_width()) // 2
        y = root.winfo_y() + (root.winfo_height() - dlg.winfo_height()) // 2
        dlg.geometry(f'+{x}+{y}')

    def _t8_save_tcl():
        """导出为 Vivado Tcl 脚本 (可直接 source)"""
        fp = filedialog.asksaveasfilename(
            title='保存 TCL 脚本',
            defaultextension='.tcl',
            filetypes=[('Tcl 脚本', '*.tcl'), ('All', '*.*')],
            initialfile=os.path.splitext(os.path.basename(
                t8_file.get() or 'pinout'))[0] + '.tcl')
        if not fp:
            return
        try:
            tcl = _gen_tcl_wrapper(t8_xdc_output, t8_parsed_pins)
            with open(fp, 'w', encoding='utf-8') as f:
                f.write(tcl)
            t8_status.set(f'✔ TCL 已保存: {os.path.basename(fp)}')
        except OSError as e:
            messagebox.showerror('保存失败', str(e))

    def _t8_save_csv():
        """导出回 CSV 格式 (规范化)"""
        fp = filedialog.asksaveasfilename(
            title='保存管脚表 (CSV)',
            defaultextension='.csv',
            filetypes=[('CSV', '*.csv'), ('All', '*.*')],
            initialfile=os.path.splitext(os.path.basename(
                t8_file.get() or 'pinout'))[0] + '_export.csv')
        if not fp:
            return
        try:
            with open(fp, 'w', encoding='utf-8-sig', newline='') as f:
                w = csv.writer(f)
                w.writerow(t8_active_cols)
                for p in t8_parsed_pins:
                    w.writerow([p.get(c, '') for c in t8_active_cols])
            t8_status.set(f'✔ CSV 已保存: {os.path.basename(fp)}')
        except OSError as e:
            messagebox.showerror('保存失败', str(e))

    def _t8_export_to_vivado():
        """导出到 Vivado 工程的 src/constrs 目录"""
        # 1. 选 Vivado 工程根目录
        proj_dir = filedialog.askdirectory(title='选择 Vivado 工程根目录 (含 .xpr)')
        if not proj_dir:
            return
        # 2. 智能识别 conctr/constraints 目录
        cand_dirs = []
        for sub in ['src', 'constrs', 'constraints', 'sources/constrs']:
            d = os.path.join(proj_dir, sub)
            if os.path.isdir(d):
                cand_dirs.append(d)
        # 3. 让用户选
        target_dir = None
        if len(cand_dirs) == 1:
            target_dir = cand_dirs[0]
        elif len(cand_dirs) > 1:
            dlg = tk.Toplevel(root)
            dlg.title('选择约束目录')
            dlg.resizable(False, False)
            dlg.transient(root)
            dlg.grab_set()
            dlg.configure(bg=C['card'])
            tk.Label(dlg, text='找到多个约束目录, 选择写入位置:',
                     bg=C['card'], fg=C['fg'], font=(F, 10),
                     padx=20, pady=(14, 8)).pack(anchor='w')
            sel = tk.StringVar(value=cand_dirs[0])
            for d in cand_dirs:
                rel = os.path.relpath(d, proj_dir)
                ttk.Radiobutton(dlg, text=rel, variable=sel, value=d).pack(
                    anchor='w', padx=28, pady=2)
            ttk.Button(dlg, text='确定',
                       command=lambda: (setattr(dlg, '_sel', sel.get()),
                                        dlg.destroy()),
                       style='Accent.TButton').pack(pady=12)
            dlg.update_idletasks()
            x = root.winfo_x() + (root.winfo_width() - dlg.winfo_width()) // 2
            y = root.winfo_y() + (root.winfo_height() - dlg.winfo_height()) // 2
            dlg.geometry(f'+{x}+{y}')
            dlg.wait_window()
            target_dir = getattr(dlg, '_sel', None)
        else:
            # 找不到, 直接用工程根
            target_dir = proj_dir
        if not target_dir:
            return
        # ── 安全: 写入导出目录, 不直接修改 Vivado 工程 ──
        export_dir = os.path.join(os.path.dirname(proj_dir.rstrip('/\\')),
                                  f'{os.path.basename(proj_dir.rstrip("/\\\\"))}_constraints_export')
        os.makedirs(export_dir, exist_ok=True)
        bn = os.path.splitext(os.path.basename(
            t8_file.get() or 'pinout'))[0] + '.xdc'
        fp = os.path.join(export_dir, bn)
        try:
            with open(fp, 'w', encoding='utf-8') as f:
                f.write(t8_xdc_output)
            t8_status.set(f'✔ 已导出到: {export_dir}  (原工程未修改)')
            messagebox.showinfo('导出成功',
                                f'XDC 文件已写入:\n{fp}\n\n'
                                f'提示: 请手动复制此文件到 Vivado 工程的约束目录中。')
        except OSError as e:
            messagebox.showerror('保存失败', str(e))

    def _t8_export_html_report():
        """导出完整 HTML 报告"""
        fp = filedialog.asksaveasfilename(
            title='保存 HTML 报告',
            defaultextension='.html',
            filetypes=[('HTML', '*.html'), ('All', '*.*')],
            initialfile=os.path.splitext(os.path.basename(
                t8_file.get() or 'pinout'))[0] + '_report.html')
        if not fp:
            return
        try:
            html = _build_html_report(
                t8_parsed_pins, t8_xdc_output,
                t8_bank_log.get('1.0', 'end'),
                t8_file.get())
            with open(fp, 'w', encoding='utf-8') as f:
                f.write(html)
            t8_status.set(f'✔ HTML 报告已保存: {os.path.basename(fp)}')
            if messagebox.askyesno('打开报告', '已生成 HTML 报告, 是否打开?'):
                try:
                    os.startfile(fp)  # Windows
                except AttributeError:
                    import subprocess
                    subprocess.Popen(['xdg-open', fp])  # Linux/Mac
        except OSError as e:
            messagebox.showerror('保存失败', str(e))

    def _t8_export_md_report():
        """导出 Markdown 报告"""
        fp = filedialog.asksaveasfilename(
            title='保存 Markdown 报告',
            defaultextension='.md',
            filetypes=[('Markdown', '*.md'), ('All', '*.*')],
            initialfile=os.path.splitext(os.path.basename(
                t8_file.get() or 'pinout'))[0] + '_report.md')
        if not fp:
            return
        try:
            md = _build_md_report(
                t8_parsed_pins, t8_xdc_output,
                t8_bank_log.get('1.0', 'end'),
                t8_file.get())
            with open(fp, 'w', encoding='utf-8') as f:
                f.write(md)
            t8_status.set(f'✔ MD 报告已保存: {os.path.basename(fp)}')
        except OSError as e:
            messagebox.showerror('保存失败', str(e))

    # ═══════════════════════════════════
    # 子页 2 — 时序约束 (主时钟 / 衍生时钟 / 异步)
    # ═══════════════════════════════════
    t8_a2 = ttk.Frame(t8_nb, style='TFrame')
    t8_nb.add(t8_a2, text='  ⏱ 时序约束  ')
    t8_a2.grid_columnconfigure(0, weight=1)
    # 与子页1对称: 按钮 row (2) 之后, 预览 row (3) 占剩余空间
    t8_a2.grid_rowconfigure(0, weight=0, minsize=0)  # 主时钟 (按内容)
    t8_a2.grid_rowconfigure(1, weight=0, minsize=0)  # 衍生时钟 (按内容)
    t8_a2.grid_rowconfigure(2, weight=0, minsize=0)  # 按钮 (按内容, 不被拉伸)
    t8_a2.grid_rowconfigure(3, weight=1)              # 预览 (主要, 占剩余空间)

    # 主时钟列表 (可多行添加)
    t8_clocks = []  # [{name, period_ns, waveform}, ...]

    fc2a = ttk.LabelFrame(t8_a2, text=' 主时钟配置 (输入多个 create_clock) ')
    fc2a.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))
    fc2a.grid_columnconfigure(0, weight=1)

    # 时钟列表 (Treeview)
    t8_clk_list = ttk.Treeview(fc2a,
                                columns=('name', 'period', 'waveform', 'source'),
                                show='headings', height=2)
    t8_clk_list.heading('name',     text='时钟名')
    t8_clk_list.heading('period',   text='周期 (ns)')
    t8_clk_list.heading('waveform', text='波形 (0,5)')
    t8_clk_list.heading('source',   text='源端 / 对象')
    t8_clk_list.column('name',     width=120, anchor='w')
    t8_clk_list.column('period',   width=90,  anchor='center')
    t8_clk_list.column('waveform', width=120, anchor='center')
    t8_clk_list.column('source',   width=180, anchor='w')
    t8_clk_list.grid(row=0, column=0, sticky='nsew', padx=(8, 4), pady=(8, 4))

    t8_clk_scr = ttk.Scrollbar(fc2a, orient='vertical', command=t8_clk_list.yview)
    t8_clk_scr.grid(row=0, column=1, sticky='ns', pady=(8, 4))
    t8_clk_list.configure(yscrollcommand=t8_clk_scr.set)

    # 输入区
    fi2 = ttk.Frame(fc2a, style='TFrame')
    fi2.grid(row=1, column=0, columnspan=2, sticky='ew', padx=8, pady=(0, 8))
    ttk.Label(fi2, text='名称').grid(row=0, column=0, padx=(0, 4), pady=4)
    t8_clk_name = tk.StringVar(value='sys_clk')
    ttk.Entry(fi2, textvariable=t8_clk_name, width=14).grid(row=0, column=1, padx=(0, 8))
    ttk.Label(fi2, text='周期(ns)').grid(row=0, column=2, padx=(0, 4))
    t8_clk_period = tk.StringVar(value='10.0')
    ttk.Entry(fi2, textvariable=t8_clk_period, width=8).grid(row=0, column=3, padx=(0, 8))
    ttk.Label(fi2, text='波形').grid(row=0, column=4, padx=(0, 4))
    t8_clk_wave = tk.StringVar(value='0,5')
    ttk.Entry(fi2, textvariable=t8_clk_wave, width=8).grid(row=0, column=5, padx=(0, 8))
    ttk.Label(fi2, text='源端').grid(row=0, column=6, padx=(0, 4))
    t8_clk_src = tk.StringVar(value='[get_ports clk]')
    ttk.Entry(fi2, textvariable=t8_clk_src, width=22).grid(row=0, column=7, padx=(0, 8))

    def _t8_add_clk(*_):
        nm = t8_clk_name.get().strip()
        pd_ = t8_clk_period.get().strip()
        wv = t8_clk_wave.get().strip()
        sc = t8_clk_src.get().strip()
        if not nm or not pd_:
            messagebox.showerror('错误', '时钟名和周期不能为空')
            return
        t8_clocks.append({'name': nm, 'period_ns': pd_, 'waveform': wv, 'source': sc})
        t8_clk_list.insert('', 'end', values=(nm, pd_, wv, sc))
        t8_clk_name.set(f'clk{len(t8_clocks) + 1}')

    def _t8_del_clk():
        sel = t8_clk_list.selection()
        if not sel:
            return
        idx = t8_clk_list.index(sel[0])
        t8_clk_list.delete(sel[0])
        if 0 <= idx < len(t8_clocks):
            t8_clocks.pop(idx)

    ttk.Button(fi2, text='➕ 添加', command=_t8_add_clk, style='Accent.TButton').grid(
        row=0, column=8, padx=(8, 4))
    ttk.Button(fi2, text='🗑 删除', command=_t8_del_clk, style='Normal.TButton').grid(
        row=0, column=9, padx=(0, 4))

    # 衍生时钟 + 异步选项
    fc2b = ttk.LabelFrame(t8_a2, text=' 衍生时钟 / 异步组 / 跨时钟域 ')
    fc2b.grid(row=1, column=0, sticky='ew', padx=12, pady=(4, 4))
    fc2b.grid_columnconfigure(1, weight=1)

    v8_gen_dcm = tk.BooleanVar(value=True)   # generate_clock

    ttk.Checkbutton(fc2b, text='启用 generate_clock (衍生时钟)', variable=v8_gen_dcm,
                    style='TCheckbutton').grid(row=0, column=0, columnspan=2, sticky='w',
                                               padx=(8, 4), pady=(6, 4))

    # ── 衍生时钟参数配置 ──
    # 来源主时钟 / 衍生名 / multiply / divide / source pin / edges
    t8_gen_list = ttk.Treeview(fc2b,
                               columns=('name', 'src_clk', 'mult', 'div', 'pin', 'edges'),
                               show='headings', height=1)
    t8_gen_list.heading('name', text='衍生名')
    t8_gen_list.heading('src_clk', text='源时钟')
    t8_gen_list.heading('mult', text='×')
    t8_gen_list.heading('div', text='÷')
    t8_gen_list.heading('pin', text='源引脚')
    t8_gen_list.heading('edges', text='边沿')
    for c, w in [('name', 100), ('src_clk', 90), ('mult', 50), ('div', 50),
                 ('pin', 130), ('edges', 80)]:
        t8_gen_list.column(c, width=w, anchor='center')
    t8_gen_list.grid(row=1, column=0, columnspan=2, sticky='ew', padx=8, pady=(2, 2))

    # 默认示例: sys_clk → sys_clk_div2 (multiply=1, divide=2)
    t8_gen_clocks = []  # [{name, src, mult, div, pin, edges}, ...]

    fi2b = ttk.Frame(fc2b, style='TFrame')
    fi2b.grid(row=2, column=0, columnspan=2, sticky='ew', padx=8, pady=(2, 2))
    for i in range(10):
        fi2b.grid_columnconfigure(i, weight=0)
    ttk.Label(fi2b, text='名:').grid(row=0, column=0, padx=(0, 2))
    t8_gen_name = tk.StringVar(value='sys_clk_div2')
    ttk.Entry(fi2b, textvariable=t8_gen_name, width=12).grid(row=0, column=1, padx=(0, 6))
    ttk.Label(fi2b, text='源:').grid(row=0, column=2, padx=(0, 2))
    t8_gen_src = tk.StringVar(value='sys_clk')
    ttk.Entry(fi2b, textvariable=t8_gen_src, width=10).grid(row=0, column=3, padx=(0, 6))
    ttk.Label(fi2b, text='×').grid(row=0, column=4, padx=(0, 2))
    t8_gen_mult = tk.StringVar(value='1')
    ttk.Entry(fi2b, textvariable=t8_gen_mult, width=4).grid(row=0, column=5, padx=(0, 6))
    ttk.Label(fi2b, text='÷').grid(row=0, column=6, padx=(0, 2))
    t8_gen_div = tk.StringVar(value='2')
    ttk.Entry(fi2b, textvariable=t8_gen_div, width=4).grid(row=0, column=7, padx=(0, 6))
    ttk.Label(fi2b, text='源引脚:').grid(row=0, column=8, padx=(0, 2))
    t8_gen_pin = tk.StringVar(value='[get_pins u_pll/CLK_OUT]')
    ttk.Entry(fi2b, textvariable=t8_gen_pin, width=20).grid(row=0, column=9, padx=(0, 6), sticky='ew')
    fi2b.grid_columnconfigure(9, weight=1)
    ttk.Label(fi2b, text='边沿:').grid(row=0, column=10, padx=(0, 2))
    t8_gen_edges = tk.StringVar(value='')
    ttk.Entry(fi2b, textvariable=t8_gen_edges, width=10).grid(row=0, column=11, padx=(0, 6))

    fi2c = ttk.Frame(fc2b, style='TFrame')
    fi2c.grid(row=3, column=0, columnspan=2, sticky='ew', padx=8, pady=(2, 6))

    def _t8_add_gen(*_):
        nm = t8_gen_name.get().strip()
        sc = t8_gen_src.get().strip()
        if not nm or not sc:
            messagebox.showerror('错误', '衍生名和源时钟不能为空')
            return
        try:
            m = int(t8_gen_mult.get() or '1')
            d = int(t8_gen_div.get() or '1')
        except ValueError:
            messagebox.showerror('错误', 'multiply/divide 必须为整数')
            return
        if m < 1 or d < 1:
            messagebox.showerror('错误', 'multiply/divide 必须 ≥ 1')
            return
        pin = t8_gen_pin.get().strip() or '[get_pins <divider>/Q]'
        edges = t8_gen_edges.get().strip()
        t8_gen_clocks.append({'name': nm, 'src': sc, 'mult': m, 'div': d,
                              'pin': pin, 'edges': edges})
        t8_gen_list.insert('', 'end', values=(nm, sc, m, d, pin, edges))
        # 自动递增衍生名
        if nm.endswith('_div2'):
            t8_gen_name.set(nm[:-1] + '3')
        else:
            t8_gen_name.set(nm + '_new')

    def _t8_del_gen():
        sel = t8_gen_list.selection()
        if not sel:
            return
        idx = t8_gen_list.index(sel[0])
        t8_gen_list.delete(sel[0])
        if 0 <= idx < len(t8_gen_clocks):
            t8_gen_clocks.pop(idx)

    ttk.Button(fi2c, text='➕ 添加衍生', command=_t8_add_gen,
               style='Accent.TButton').pack(side='left', padx=(0, 6))
    ttk.Button(fi2c, text='🗑 删除', command=_t8_del_gen,
               style='Normal.TButton').pack(side='left', padx=(0, 6))

    # 预填一个示例: sys_clk_div2 (1/2)
    t8_gen_clocks.append({'name': 'sys_clk_div2', 'src': 'sys_clk', 'mult': 1,
                          'div': 2, 'pin': '[get_pins u_pll/CLK_OUT]', 'edges': ''})
    t8_gen_list.insert('', 'end', values=('sys_clk_div2', 'sys_clk', 1, 2,
                                          '[get_pins u_pll/CLK_OUT]', ''))

    # 预填主时钟示例 (与衍生时钟 sys_clk_div2 配套, 用户一点"生成"就能看到 XDC)
    t8_clocks.append({'name': 'sys_clk', 'period_ns': '10.0', 'waveform': '0,5',
                      'source': '[get_ports clk]'})
    t8_clk_list.insert('', 'end', values=('sys_clk', '10.0', '0,5', '[get_ports clk]'))

    # 生成 / 保存按钮
    fc2c = ttk.Frame(t8_a2, style='TFrame')
    fc2c.grid(row=2, column=0, sticky='ew', padx=12, pady=4)
    ttk.Button(fc2c, text='⚙  生成时序约束', command=lambda: _t8_gen_timing_xdc(),
               style='Accent.TButton').pack(side='left', padx=(0, 6))
    ttk.Button(fc2c, text='💾  保存 .xdc', command=lambda: _t8_save_timing_xdc(),
               style='Success.TButton').pack(side='left', padx=(0, 6))
    ttk.Button(fc2c, text='📋  复制', command=lambda: _t8_copy_timing_xdc(),
               style='Info.TButton').pack(side='left', padx=(0, 6))
    ttk.Button(fc2c, text='📤  导出更多...', command=lambda: _t8_export_timing_menu(),
               style='Normal.TButton').pack(side='left', padx=(0, 6))
    t8_timing_status = tk.StringVar(value='就绪')
    ttk.Label(fc2c, textvariable=t8_timing_status, foreground=C['sub'],
              font=(F, 9)).pack(side='right', padx=(20, 0))

    # 预览
    t8_timing_frame = ttk.LabelFrame(t8_a2, text=' 时序约束预览 ')
    t8_timing_frame.grid(row=3, column=0, sticky='nsew', padx=12, pady=(4, 8))
    t8_timing_frame.grid_rowconfigure(0, weight=1)
    t8_timing_frame.grid_columnconfigure(0, weight=1)
    t8_timing_text = tk.Text(t8_timing_frame, font=(M, 9), bg=C['ebg'], fg=C['fg'],
                             relief='flat', padx=10, pady=8, wrap='none', height=14)
    t8_timing_text.grid(row=0, column=0, sticky='nsew')
    t8_timing_text.bind('<Key>', lambda e: 'break')
    t8_timing_xh = ttk.Scrollbar(t8_timing_frame, orient='horizontal',
                                  command=t8_timing_text.xview)
    t8_timing_xh.grid(row=1, column=0, sticky='ew')
    t8_timing_text.configure(xscrollcommand=t8_timing_xh.set)

    t8_timing_output = ''

    def _build_timing_xdc():
        lines = ['# ====== Auto-generated Timing Constraints ======',
                 f'# {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}', '']
        # 主时钟
        for c in t8_clocks:
            wv = c['waveform'] or '0,5'
            wv_args = f' -waveform {{{wv}}}' if wv else ''
            lines.append(f'create_clock -name {c["name"]} -period {c["period_ns"]}'
                         f'{wv_args} {c["source"]}')
        lines.append('')
        # 衍生时钟 (使用 t8_gen_clocks 中实际配置的 multiply/divide/pin/edges)
        if v8_gen_dcm.get() and t8_gen_clocks:
            lines.append('# === 衍生时钟 (create_generated_clock) ===')
            for g in t8_gen_clocks:
                # 校验源时钟必须存在
                src_names = {c['name'] for c in t8_clocks}
                if g['src'] not in src_names:
                    lines.append(f'# ⚠ 源时钟 {g["src"]} 未在主时钟列表中, 已跳过 {g["name"]}')
                    continue
                src_clk = next(c for c in t8_clocks if c['name'] == g['src'])
                # 计算新周期 (ns) 用于波形默认值
                new_period = float(src_clk['period_ns']) * g['div'] / g['mult']
                half = new_period / 2
                edges = g['edges']
                if edges:
                    # 边沿 1 2 3 → 1,half+1,half+1+half... 用简单均分替代
                    edges_arg = f' -edge {{ {edges} }}'
                else:
                    edges_arg = f' -waveform {{0 {half}}}'
                lines.append(f'create_generated_clock -name {g["name"]} '
                             f'-source {src_clk["source"]} \\')
                lines.append(f'    -multiply_by {g["mult"]} -divide_by {g["div"]}'
                             f'{edges_arg} {g["pin"]}')
        return '\n'.join(lines) + '\n'

    def _t8_gen_timing_xdc():
        nonlocal t8_timing_output
        if not t8_clocks:
            messagebox.showinfo('提示', '请先添加至少一个主时钟')
            return
        t8_timing_output = _build_timing_xdc()
        t8_timing_text.delete('1.0', 'end')
        t8_timing_text.insert('1.0', t8_timing_output)
        t8_timing_status.set(f'✔ 已生成 {len(t8_clocks)} 个时钟约束')

    def _t8_save_timing_xdc():
        nonlocal t8_timing_output
        if not t8_timing_output:
            _t8_gen_timing_xdc()
        if not t8_timing_output:
            return
        fp = filedialog.asksaveasfilename(
            title='保存时序约束',
            defaultextension='.xdc',
            filetypes=[('XDC', '*.xdc'), ('All', '*.*')],
            initialfile='timing_constraints.xdc')
        if fp:
            try:
                with open(fp, 'w', encoding='utf-8') as f:
                    f.write(t8_timing_output)
                t8_timing_status.set(f'✔ 已保存: {os.path.basename(fp)}')
            except OSError as e:
                messagebox.showerror('保存失败', str(e))

    def _t8_copy_timing_xdc():
        """复制时序约束 XDC 到系统剪贴板"""
        nonlocal t8_timing_output
        if not t8_timing_output:
            _t8_gen_timing_xdc()
        if not t8_timing_output:
            return
        try:
            root.clipboard_clear()
            root.clipboard_append(t8_timing_output)
            root.update()
            t8_timing_status.set('✔ 已复制到剪贴板')
        except tk.TclError as e:
            messagebox.showerror('复制失败', str(e))

    # ── 时序约束的"导出更多"弹窗 ──
    # 时序约束只有纯 XDC 文本, 没有管脚表, 因此 .csv/导出到 Vivado 不可用
    def _t8_save_timing_tcl():
        """把时序约束包装为 Vivado Tcl 脚本"""
        fp = filedialog.asksaveasfilename(
            title='保存 TCL 脚本',
            defaultextension='.tcl',
            filetypes=[('Tcl 脚本', '*.tcl'), ('All', '*.*')],
            initialfile='timing_constraints.tcl')
        if not fp:
            return
        try:
            tcl = _gen_tcl_wrapper(t8_timing_output, [])
            with open(fp, 'w', encoding='utf-8') as f:
                f.write(tcl)
            t8_timing_status.set(f'✔ TCL 已保存: {os.path.basename(fp)}')
        except OSError as e:
            messagebox.showerror('保存失败', str(e))

    def _t8_save_timing_html():
        """导出时序约束 HTML 报告"""
        fp = filedialog.asksaveasfilename(
            title='保存时序约束报告 (HTML)',
            defaultextension='.html',
            filetypes=[('HTML', '*.html'), ('All', '*.*')],
            initialfile='timing_constraints_report.html')
        if not fp:
            return
        try:
            html = f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>时序约束报告</title>
<style>
body {{ font-family: -apple-system, "Microsoft YaHei", sans-serif;
        margin: 24px; background: #f4f6f9; color: #1f2329; }}
.box {{ max-width: 960px; margin: 0 auto; background: #fff;
        padding: 24px; border-radius: 8px;
        box-shadow: 0 1px 3px rgba(0,0,0,.08); }}
h1 {{ color: #2b6cb0; }}
pre {{ background: #1e1e1e; color: #d4d4d4; padding: 16px;
       border-radius: 6px; overflow-x: auto; font-size: 12px; line-height: 1.5; }}
.meta {{ color: #6c757d; font-size: 13px; margin-bottom: 16px; }}
</style></head><body>
<div class="box">
<h1>⏱ 时序约束报告</h1>
<div class="meta">生成时间: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}</div>
<pre>{html_mod.escape(t8_timing_output)}</pre>
</div></body></html>'''
            with open(fp, 'w', encoding='utf-8') as f:
                f.write(html)
            t8_timing_status.set(f'✔ HTML 已保存: {os.path.basename(fp)}')
        except OSError as e:
            messagebox.showerror('保存失败', str(e))

    def _t8_export_timing_menu():
        """时序约束的导出更多弹窗 (.tcl / .html)"""
        if not t8_timing_output:
            _t8_gen_timing_xdc()
        if not t8_timing_output:
            return
        dlg = tk.Toplevel(root)
        dlg.title('导出选项')
        dlg.resizable(False, False)
        dlg.transient(root)
        dlg.grab_set()
        dlg.configure(bg=C['card'])
        dlg.geometry('540x300')
        header = tk.Frame(dlg, bg=C['blue'])
        header.pack(fill='x')
        tk.Label(header, text='📤  导出时序约束', bg=C['blue'], fg='#ffffff',
                 font=(F, 12, 'bold'), padx=20, pady=12).pack(anchor='w')
        body = tk.Frame(dlg, bg=C['card'])
        body.pack(fill='both', expand=True, padx=24, pady=16)
        tk.Label(body, text='选择导出格式:', bg=C['card'], fg=C['fg'],
                 font=(F, 10, 'bold')).pack(anchor='w', pady=(0, 10))
        def _opt_btn(text, desc, cmd, primary=False):
            f = tk.Frame(body, bg=C['card']); f.pack(fill='x', pady=4)
            ttk.Button(f, text=text, command=cmd,
                       style='Accent.TButton' if primary else 'Normal.TButton'
                       ).pack(side='left', padx=(0, 12))
            tk.Label(f, text=desc, bg=C['card'], fg=C['sub'],
                     font=(F, 9)).pack(side='left')
        _opt_btn('📄  保存为 .xdc',
                 'Vivado 约束文件, 标准格式',
                 lambda: (dlg.destroy(), _t8_save_timing_xdc()),
                 primary=True)
        _opt_btn('📜  保存为 .tcl',
                 'Vivado Tcl 脚本 (source 可加载)',
                 lambda: (dlg.destroy(), _t8_save_timing_tcl()))
        _opt_btn('📋  生成完整报告 (HTML)',
                 '时序约束可读性报告',
                 lambda: (dlg.destroy(), _t8_save_timing_html()))
        ttk.Button(dlg, text='关闭', command=dlg.destroy,
                   style='Normal.TButton').pack(pady=(0, 14))
        dlg.update_idletasks()
        x = root.winfo_x() + (root.winfo_width() - dlg.winfo_width()) // 2
        y = root.winfo_y() + (root.winfo_height() - dlg.winfo_height()) // 2
        dlg.geometry(f'+{x}+{y}')

    # 预填一个示例
    t8_clocks.append({'name': 'sys_clk', 'period_ns': '10.0',
                      'waveform': '0,5', 'source': '[get_ports clk]'})
    t8_clk_list.insert('', 'end', values=('sys_clk', '10.0', '0,5', '[get_ports clk]'))


    # ═══════════════════════════════════
    # 子页 3 — 其他约束 (工程压缩 / 未用管脚 / Flash / 跳过)
    # ═══════════════════════════════════
    t8_a3 = ttk.Frame(t8_nb, style='TFrame')
    t8_nb.add(t8_a3, text='  🔧 其他约束  ')
    t8_a3.grid_columnconfigure(0, weight=1)
    # 不给非预览行 weight, 紧凑排列
    t8_a3.grid_rowconfigure(0, weight=0, minsize=0)  # 工程配置
    t8_a3.grid_rowconfigure(1, weight=0, minsize=0)  # 未用管脚
    t8_a3.grid_rowconfigure(2, weight=0, minsize=0)  # Flash / 配置选项
    t8_a3.grid_rowconfigure(3, weight=0, minsize=0)  # 按钮 (按内容, 不被拉伸)
    t8_a3.grid_rowconfigure(4, weight=1)              # 预览行 (占用剩余空间)

    # 复选框组
    fc3a = ttk.LabelFrame(t8_a3, text=' 工程配置 ')
    fc3a.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))
    fc3a.grid_columnconfigure(0, weight=1)

    v8_compress = tk.BooleanVar(value=False)
    v8_no_compress = tk.BooleanVar(value=True)

    def _on_compress_toggle():
        """压缩 / 不压缩 互斥: 选中一个时自动取消另一个"""
        if v8_compress.get() and v8_no_compress.get():
            # 当前被勾的就是触发者; 通过 _state_aware 区分
            pass
        # 使用 trace 模式更可靠:
        #  - 当 v8_compress 变成 True 时, v8_no_compress = False
        #  - 当 v8_no_compress 变成 True 时, v8_compress = False
    def _trace_compress(*_):
        if v8_compress.get():
            v8_no_compress.set(False)
    def _trace_no_compress(*_):
        if v8_no_compress.get():
            v8_compress.set(False)
    v8_compress.trace_add('write', _trace_compress)
    v8_no_compress.trace_add('write', _trace_no_compress)

    ttk.Checkbutton(fc3a, text='启用工程压缩 (set_property BITSTREAM.GENERAL.COMPRESS TRUE)',
                    variable=v8_compress, style='TCheckbutton').grid(
        row=0, column=0, sticky='w', padx=8, pady=(6, 2))
    ttk.Checkbutton(fc3a, text='不压缩位流 (set_property BITSTREAM.GENERAL.COMPRESS FALSE)',
                    variable=v8_no_compress, style='TCheckbutton').grid(
        row=1, column=0, sticky='w', padx=8, pady=(2, 6))

    fc3b = ttk.LabelFrame(t8_a3, text=' 未用管脚 (UNUSED PINS) ')
    fc3b.grid(row=1, column=0, sticky='ew', padx=12, pady=(4, 4))
    fc3b.grid_columnconfigure(0, weight=1)

    t8_unused_mode = tk.StringVar(value='pullup')
    rb_frame = ttk.Frame(fc3b, style='TFrame')
    rb_frame.grid(row=0, column=0, sticky='w', padx=8, pady=6)
    for i, (val, lbl) in enumerate([
        ('pullup',  '上拉 (PULLUP)'),
        ('pulldown','下拉 (PULLDOWN)'),
        ('float',   '悬空 (FLOAT)'),
    ]):
        ttk.Radiobutton(rb_frame, text=lbl, variable=t8_unused_mode, value=val,
                        style='TRadiobutton').grid(row=0, column=i, padx=(0, 14), pady=2)

    # Flash 启动速度
    fc3c = ttk.LabelFrame(t8_a3, text=' Flash / 配置选项 ')
    fc3c.grid(row=2, column=0, sticky='ew', padx=12, pady=(4, 4))
    fc3c.grid_columnconfigure(0, weight=1)
    # 不再给 row 2 设 weight, 避免把单个复选框撑成弹簧

    # SPI Flash 速度 (单行靠左, 单位 MHz 紧随下拉)
    fl_frame = ttk.Frame(fc3c, style='TFrame')
    fl_frame.grid(row=0, column=0, sticky='w', padx=8, pady=(8, 4))
    ttk.Label(fl_frame, text='SPI Flash 速度:').pack(side='left', padx=(0, 6))
    t8_flash_speed = tk.StringVar(value='50')
    ttk.Combobox(fl_frame, textvariable=t8_flash_speed, width=8, state='readonly',
                 values=['3', '6', '10', '12', '16', '20', '25', '33', '40', '50',
                         '66', '80', '100', '125', '133']).pack(side='left', padx=(0, 4))
    ttk.Label(fl_frame, text='MHz').pack(side='left', padx=(0, 4))

    # ── 4 个附加选项, 用同一行 pack 横向排, 紧凑不拉伸 ──
    v8_skip_unused = tk.BooleanVar(value=False)  # 不使用管脚约束 (抑制 DRC 警告)
    opt_frame = ttk.Frame(fc3c, style='TFrame')
    opt_frame.grid(row=1, column=0, sticky='w', padx=8, pady=(2, 8))
    ttk.Checkbutton(opt_frame, text='CONFIG_VOLTAGE = 3.3',
                    variable=tk.BooleanVar(value=True),
                    style='TCheckbutton').pack(side='left', padx=(0, 16))
    ttk.Checkbutton(opt_frame, text='CFGBVS VCCO (Bank 0/14/15)',
                    variable=tk.BooleanVar(value=True),
                    style='TCheckbutton').pack(side='left', padx=(0, 16))
    ttk.Checkbutton(opt_frame, text='USR_ACCESS TIMESTAMP',
                    variable=tk.BooleanVar(value=False),
                    style='TCheckbutton').pack(side='left', padx=(0, 16))
    ttk.Checkbutton(opt_frame, text='不使用管脚约束 (抑制 NSTD/RTSTAT/UCIO DRC 警告)',
                    variable=v8_skip_unused,
                    style='TCheckbutton').pack(side='left', padx=(0, 16))

    # 生成 / 保存 / 复制
    fc3d = ttk.Frame(t8_a3, style='TFrame')
    fc3d.grid(row=3, column=0, sticky='ew', padx=12, pady=(4, 4))
    ttk.Button(fc3d, text='⚙  生成其他约束', command=lambda: _t8_gen_misc_xdc(),
               style='Accent.TButton').pack(side='left', padx=(0, 6))
    ttk.Button(fc3d, text='💾  保存 .xdc', command=lambda: _t8_save_misc_xdc(),
               style='Success.TButton').pack(side='left', padx=(0, 6))
    ttk.Button(fc3d, text='📋  复制', command=lambda: _t8_copy_misc_xdc(),
               style='Info.TButton').pack(side='left', padx=(0, 6))
    ttk.Button(fc3d, text='📤  导出更多...', command=lambda: _t8_export_misc_menu(),
               style='Normal.TButton').pack(side='left', padx=(0, 6))
    t8_misc_status = tk.StringVar(value='就绪')
    ttk.Label(fc3d, textvariable=t8_misc_status, foreground=C['sub'],
              font=(F, 9)).pack(side='right', padx=(20, 0))

    t8_misc_frame = ttk.LabelFrame(t8_a3, text=' 其他约束预览 ')
    t8_misc_frame.grid(row=4, column=0, sticky='nsew', padx=12, pady=(4, 8))
    t8_misc_frame.grid_rowconfigure(0, weight=1)
    t8_misc_frame.grid_columnconfigure(0, weight=1)
    t8_misc_text = tk.Text(t8_misc_frame, font=(M, 9), bg=C['ebg'], fg=C['fg'],
                           relief='flat', padx=10, pady=8, wrap='none', height=12)
    t8_misc_text.grid(row=0, column=0, sticky='nsew')
    t8_misc_text.bind('<Key>', lambda e: 'break')
    t8_misc_xh = ttk.Scrollbar(t8_misc_frame, orient='horizontal',
                                command=t8_misc_text.xview)
    t8_misc_xh.grid(row=1, column=0, sticky='ew')
    t8_misc_text.configure(xscrollcommand=t8_misc_xh.set)

    t8_misc_output = ''

    def _build_misc_xdc():
        lines = ['# ====== Other Constraints ======',
                 f'# {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}', '']
        # 工程压缩
        if v8_compress.get():
            lines.append('set_property BITSTREAM.GENERAL.COMPRESS TRUE [current_design]')
        if v8_no_compress.get():
            lines.append('set_property BITSTREAM.GENERAL.COMPRESS FALSE [current_design]')
        # 未用管脚
        mode = t8_unused_mode.get()
        if mode == 'pullup':
            lines.append('set_property CFGBVS VCCO [current_design]')
            lines.append('set_property CONFIG_VOLTAGE 3.3 [current_design]')
            lines.append('set_property BITSTREAM.CONFIG.UNUSEDPIN Pullup [current_design]')
        elif mode == 'pulldown':
            lines.append('set_property BITSTREAM.CONFIG.UNUSEDPIN Pulldown [current_design]')
        elif mode == 'float':
            lines.append('set_property BITSTREAM.CONFIG.UNUSEDPIN Float [current_design]')
        # Flash 速度
        sp = t8_flash_speed.get()
        lines.append(f'set_property BITSTREAM.CONFIG.SPI_BUSWIDTH 4 [current_design]')
        lines.append(f'set_property BITSTREAM.CONFIG.SPI_FREQUENCY {sp} [current_design]')
        # 可选
        lines.append('set_property BITSTREAM.CONFIG.CONFIGRATE {0} [current_design]'.format(sp))
        # 跳过未使用管脚 — 仅抑制 DRC 警告, 不修改 BitGen 配置
        if v8_skip_unused.get():
            lines.append('')
            lines.append('# --- 抑制未使用管脚相关 DRC 警告 (Vivado 默认 Error) ---')
            lines.append('set_property SEVERITY {Warning} [get_drc_checks NSTD-1]')
            lines.append('set_property SEVERITY {Warning} [get_drc_checks RTSTAT-1]')
            lines.append('set_property SEVERITY {Warning} [get_drc_checks UCIO-1]')
        return '\n'.join(lines) + '\n'

    def _t8_gen_misc_xdc():
        import sys as _dbg_sys
        nonlocal t8_misc_output
        t8_misc_output = _build_misc_xdc()
        print(f'[DEBUG _t8_gen_misc_xdc] output len={len(t8_misc_output)}', file=_dbg_sys.stderr)
        print(f'[DEBUG _t8_gen_misc_xdc] output preview={t8_misc_output[:200]!r}', file=_dbg_sys.stderr)
        t8_misc_text.delete('1.0', 'end')
        t8_misc_text.insert('1.0', t8_misc_output)
        print(f'[DEBUG _t8_gen_misc_xdc] after insert text widget content={t8_misc_text.get("1.0", "end")[:200]!r}', file=_dbg_sys.stderr)
        t8_misc_status.set('✔ 其他约束已生成')

    def _t8_save_misc_xdc():
        nonlocal t8_misc_output
        if not t8_misc_output:
            _t8_gen_misc_xdc()
        if not t8_misc_output:
            return
        fp = filedialog.asksaveasfilename(
            title='保存其他约束',
            defaultextension='.xdc',
            filetypes=[('XDC', '*.xdc'), ('All', '*.*')],
            initialfile='misc_constraints.xdc')
        if fp:
            try:
                with open(fp, 'w', encoding='utf-8') as f:
                    f.write(t8_misc_output)
                t8_misc_status.set(f'✔ 已保存: {os.path.basename(fp)}')
            except OSError as e:
                messagebox.showerror('保存失败', str(e))

    def _t8_copy_misc_xdc():
        """复制其他约束 XDC 到系统剪贴板"""
        nonlocal t8_misc_output
        if not t8_misc_output:
            _t8_gen_misc_xdc()
        if not t8_misc_output:
            return
        try:
            root.clipboard_clear()
            root.clipboard_append(t8_misc_output)
            root.update()  # 确保剪贴板内容保留
            t8_misc_status.set('✔ 已复制到剪贴板')
        except tk.TclError as e:
            messagebox.showerror('复制失败', str(e))

    # ── 其他约束的"导出更多"弹窗 ──
    # 其他约束只有纯 XDC 文本, 没有管脚表, 因此 .csv/导出到 Vivado 不可用
    def _t8_save_misc_tcl():
        """把其他约束包装为 Vivado Tcl 脚本"""
        fp = filedialog.asksaveasfilename(
            title='保存 TCL 脚本',
            defaultextension='.tcl',
            filetypes=[('Tcl 脚本', '*.tcl'), ('All', '*.*')],
            initialfile='misc_constraints.tcl')
        if not fp:
            return
        try:
            tcl = _gen_tcl_wrapper(t8_misc_output, [])
            with open(fp, 'w', encoding='utf-8') as f:
                f.write(tcl)
            t8_misc_status.set(f'✔ TCL 已保存: {os.path.basename(fp)}')
        except OSError as e:
            messagebox.showerror('保存失败', str(e))

    def _t8_save_misc_html():
        """导出其他约束 HTML 报告"""
        fp = filedialog.asksaveasfilename(
            title='保存其他约束报告 (HTML)',
            defaultextension='.html',
            filetypes=[('HTML', '*.html'), ('All', '*.*')],
            initialfile='misc_constraints_report.html')
        if not fp:
            return
        try:
            html = f'''<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>其他约束报告</title>
<style>
body {{ font-family: -apple-system, "Microsoft YaHei", sans-serif;
        margin: 24px; background: #f4f6f9; color: #1f2329; }}
.box {{ max-width: 960px; margin: 0 auto; background: #fff;
        padding: 24px; border-radius: 8px;
        box-shadow: 0 1px 3px rgba(0,0,0,.08); }}
h1 {{ color: #2b6cb0; }}
pre {{ background: #1e1e1e; color: #d4d4d4; padding: 16px;
       border-radius: 6px; overflow-x: auto; font-size: 12px; line-height: 1.5; }}
.meta {{ color: #6c757d; font-size: 13px; margin-bottom: 16px; }}
</style></head><body>
<div class="box">
<h1>🔧 其他约束报告</h1>
<div class="meta">生成时间: {datetime.datetime.now():%Y-%m-%d %H:%M:%S}</div>
<pre>{html_mod.escape(t8_misc_output)}</pre>
</div></body></html>'''
            with open(fp, 'w', encoding='utf-8') as f:
                f.write(html)
            t8_misc_status.set(f'✔ HTML 已保存: {os.path.basename(fp)}')
        except OSError as e:
            messagebox.showerror('保存失败', str(e))

    def _t8_export_misc_menu():
        """其他约束的导出更多弹窗 (.tcl / .html)"""
        if not t8_misc_output:
            _t8_gen_misc_xdc()
        if not t8_misc_output:
            return
        dlg = tk.Toplevel(root)
        dlg.title('导出选项')
        dlg.resizable(False, False)
        dlg.transient(root)
        dlg.grab_set()
        dlg.configure(bg=C['card'])
        dlg.geometry('540x300')
        header = tk.Frame(dlg, bg=C['blue'])
        header.pack(fill='x')
        tk.Label(header, text='📤  导出其他约束', bg=C['blue'], fg='#ffffff',
                 font=(F, 12, 'bold'), padx=20, pady=12).pack(anchor='w')
        body = tk.Frame(dlg, bg=C['card'])
        body.pack(fill='both', expand=True, padx=24, pady=16)
        tk.Label(body, text='选择导出格式:', bg=C['card'], fg=C['fg'],
                 font=(F, 10, 'bold')).pack(anchor='w', pady=(0, 10))
        def _opt_btn(text, desc, cmd, primary=False):
            f = tk.Frame(body, bg=C['card']); f.pack(fill='x', pady=4)
            ttk.Button(f, text=text, command=cmd,
                       style='Accent.TButton' if primary else 'Normal.TButton'
                       ).pack(side='left', padx=(0, 12))
            tk.Label(f, text=desc, bg=C['card'], fg=C['sub'],
                     font=(F, 9)).pack(side='left')
        _opt_btn('📄  保存为 .xdc',
                 'Vivado 约束文件, 标准格式',
                 lambda: (dlg.destroy(), _t8_save_misc_xdc()),
                 primary=True)
        _opt_btn('📜  保存为 .tcl',
                 'Vivado Tcl 脚本 (source 可加载)',
                 lambda: (dlg.destroy(), _t8_save_misc_tcl()))
        _opt_btn('📋  生成完整报告 (HTML)',
                 '其他约束可读性报告',
                 lambda: (dlg.destroy(), _t8_save_misc_html()))
        ttk.Button(dlg, text='关闭', command=dlg.destroy,
                   style='Normal.TButton').pack(pady=(0, 14))
        dlg.update_idletasks()
        x = root.winfo_x() + (root.winfo_width() - dlg.winfo_width()) // 2
        y = root.winfo_y() + (root.winfo_height() - dlg.winfo_height()) // 2
        dlg.geometry(f'+{x}+{y}')


    # ══════════════════════════════════════
