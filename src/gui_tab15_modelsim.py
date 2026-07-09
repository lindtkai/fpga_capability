# -*- coding: utf-8 -*-
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
import os, re, sys as _sys, io as _io
import threading, datetime, time
import subprocess, json, shutil
import csv
import html as html_mod


def build(ctx):
    """Build Tab 15 — ModelSim 仿真自动化 (Vivado 工程 → 一键生成 do/tcl/f + 跑)."""
    (tb_root, nb, C, F, M, _PROJECT_ROOT, _log, _log_widget,
     _sys, _io, _generate_fpga_gitignore, _load_config, _save_config,
     _url_to_ssh_and_https, _detect_reachable_url, _get_t3_repo_path,
     _git_set_identity, _fmt_size, _dcenter,
     _code_panel, _set_code, _highlight,
     t16, root) = ctx
    # TAB 15 — ModelSim 仿真自动化 (Vivado 工程 → 一键生成 do/tcl/f + 跑)
    # ══════════════════════════════════════════════════════════════
    t15 = ttk.Frame(nb, style='TFrame')
    nb.add(t15, text='🧪 仿真自动化')
    t15.grid_rowconfigure(2, weight=1)   # 文件列表
    t15.grid_rowconfigure(5, weight=1)   # 日志
    t15.grid_columnconfigure(0, weight=1)

    # ── 0) 状态变量 ──
    t15_proj_dir = tk.StringVar()                # Vivado 工程根目录
    t15_top_module = tk.StringVar()              # 顶层模块名 (下拉 + 可编辑)
    t15_top_manual = tk.StringVar()              # 手动输入的顶层 (覆盖下拉)
    t15_modelsim_path = tk.StringVar()           # vsim.exe 完整路径
    t15_run_time = tk.StringVar(value='200ns')   # run 时间
    t15_resolution = tk.StringVar(value='1ps')   # 仿真分辨率
    t15_gen_do = tk.BooleanVar(value=True)
    t15_gen_tcl = tk.BooleanVar(value=True)
    t15_gen_f = tk.BooleanVar(value=True)
    t15_file_rows = []   # list of dict {path, kind, enabled, order}
    t15_libraries = [('work', 'work')]   # (库名, 物理路径, 可空=默认 ./work)

    # ── 1) 顶部: 工程根 + Modelsim 路径 ──
    t15_topbar = ttk.LabelFrame(t15, text=' Vivado 工程 ')
    t15_topbar.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))
    t15_topbar.grid_columnconfigure(1, weight=1)

    ttk.Label(t15_topbar, text='工程根:', font=(F, 9)).grid(
        row=0, column=0, padx=(8, 4), pady=6, sticky='e')
    ttk.Entry(t15_topbar, textvariable=t15_proj_dir, font=(F, 10)).grid(
        row=0, column=1, sticky='ew', padx=2, pady=6)
    ttk.Button(t15_topbar, text='浏览', style='Normal.TButton',
               command=lambda: (d := filedialog.askdirectory(title='选择 Vivado 工程根目录'))
               and t15_proj_dir.set(os.path.abspath(d)) and t15_scan()
               ).grid(row=0, column=2, padx=2, pady=6)
    ttk.Button(t15_topbar, text='🔄 重新扫描', style='Accent.TButton',
               command=lambda: t15_scan()).grid(row=0, column=3, padx=2, pady=6)

    # 工程根路径变化时, 自动触发扫描 (用户手动敲路径后也能扫)
    def _on_proj_dir_change(*_):
        v = t15_proj_dir.get().strip()
        if v and os.path.isdir(v):
            try:
                root.after(200, t15_scan)
            except Exception:
                t15_scan()
    t15_proj_dir.trace_add('write', _on_proj_dir_change)

    ttk.Label(t15_topbar, text='vsim.exe:', font=(F, 9)).grid(
        row=1, column=0, padx=(8, 4), pady=(0, 6), sticky='e')
    ttk.Entry(t15_topbar, textvariable=t15_modelsim_path, font=(F, 9)).grid(
        row=1, column=1, sticky='ew', padx=2, pady=(0, 6))
    ttk.Button(t15_topbar, text='选 vsim.exe', style='Normal.TButton',
               command=lambda: (p := filedialog.askopenfilename(
                   title='选择 ModelSim/Questa 的 vsim.exe',
                   filetypes=[('vsim.exe', 'vsim.exe'), ('All', '*.*')]))
               and t15_modelsim_path.set(p)
               ).grid(row=1, column=2, padx=2, pady=(0, 6))
    ttk.Label(t15_topbar, text='(可留空 — 跑仿真时再选)',
              foreground=C['sub'], font=(F, 8)).grid(
        row=1, column=3, padx=2, pady=(0, 6))

    # ── 2) 顶层 + 库映射 ──
    t15_cfg = ttk.LabelFrame(t15, text=' 仿真配置 ')
    t15_cfg.grid(row=1, column=0, sticky='ew', padx=12, pady=4)
    t15_cfg.grid_columnconfigure(1, weight=1)
    t15_cfg.grid_columnconfigure(3, weight=1)

    ttk.Label(t15_cfg, text='顶层模块:', font=(F, 9)).grid(
        row=0, column=0, padx=(8, 4), pady=4, sticky='e')
    t15_top_combo = ttk.Combobox(t15_cfg, textvariable=t15_top_module,
                                 font=(F, 10), width=24, state='normal')
    t15_top_combo.grid(row=0, column=1, sticky='ew', padx=2, pady=4)

    ttk.Label(t15_cfg, text='库映射 (name=path):',
              font=(F, 9)).grid(row=0, column=2, padx=(16, 4), pady=4, sticky='e')
    t15_lib_list = tk.Listbox(t15_cfg, font=(F, 9), height=3,
                              relief='flat', borderwidth=1,
                              bg=C['bg'], fg=C['fg'],
                              selectbackground=C['blue'], selectforeground='white',
                              activestyle='none')
    t15_lib_list.grid(row=0, column=3, sticky='ew', padx=2, pady=4)
    for n, p in t15_libraries:
        t15_lib_list.insert('end', f'{n}={p or "(默认)"}')
    t15_lib_btn_frame = ttk.Frame(t15_cfg)
    t15_lib_btn_frame.grid(row=0, column=4, padx=(2, 8), pady=4)

    def t15_add_lib():
        s = tk.simpledialog.askstring('添加库', '格式: 库名=物理路径 (留空路径用默认)',
                                      parent=t15_cfg)
        if not s:
            return
        if '=' in s:
            n, p = s.split('=', 1)
        else:
            n, p = s, ''
        n, p = n.strip(), p.strip()
        t15_libraries.append((n, p))
        t15_lib_list.insert('end', f'{n}={p or "(默认)"}')

    def t15_del_lib():
        sel = t15_lib_list.curselection()
        if not sel:
            return
        # 至少保留一个 work
        if len(t15_libraries) <= 1:
            messagebox.showinfo('提示', '至少保留一个库 (work)', parent=t15_cfg)
            return
        for i in reversed(sel):
            t15_libraries.pop(i)
            t15_lib_list.delete(i)

    # === 库管理下拉按钮 (4 种加库方式) ===
    def t15_add_lib_quiet(name, path):
        if not name:
            return
        for i, (n, p) in enumerate(t15_libraries):
            if n == name:
                t15_libraries[i] = (name, path)
                t15_lib_list.delete(i)
                t15_lib_list.insert(i, f'{name}={(path or "(默认)")}')
                t15_lib_list.selection_clear(0, 'end')
                t15_lib_list.selection_set(i)
                t15_lib_list.see(i)
                return
        t15_libraries.append((name, path))
        t15_lib_list.insert('end', f'{name}={(path or "(默认)")}')
        idx_new = t15_lib_list.size() - 1
        t15_lib_list.selection_clear(0, 'end')
        t15_lib_list.selection_set(idx_new)
        t15_lib_list.see(idx_new)

    def t15_pick_xilinx_libs():
        opts = [
            ('ieee',         'IEEE 标准库 (std_logic_1164 / numeric_std)'),
            ('std',          'STD 标准库'),
            ('unisim',       'UNISIM (Xilinx 7-series VHDL 原语)'),
            ('unisims_ver',  'UNISIMS_VER (Xilinx 7-series Verilog 原语)'),
            ('simprim',      'SIMPRIM (Xilinx 仿真原语 VHDL)'),
            ('simprims_ver', 'SIMPRIMS_VER (Xilinx 仿真原语 Verilog)'),
            ('secureip',     'SecureIP (Xilinx 加密 IP)'),
            ('unifast',      'UNIFAST (Xilinx 快速仿真)'),
            ('unimacro',     'UNIMACRO (Xilinx 宏库)'),
            ('xilinxcorelib','XilinxCoreLib (Xilinx IP 核)'),
        ]
        sel_win = tk.Toplevel(t15_cfg)
        sel_win.title('选择 Xilinx 预置库')
        sel_win.geometry('480x420')
        ttk.Label(sel_win, text='勾选要添加的库, 路径留空则后续手动指定:',
                  font=(F, 9)).pack(anchor='w', padx=10, pady=(10, 4))
        cfr = ttk.Frame(sel_win)
        cfr.pack(fill='both', expand=True, padx=10)
        vars_ = []
        for name, desc in opts:
            v = tk.BooleanVar(value=False)
            ttk.Checkbutton(cfr, text=f'{name}  -  {desc}', variable=v).pack(anchor='w')
            vars_.append((name, v))
        path_frm = ttk.LabelFrame(sel_win, text=' 库根目录 (留空 = 仅记录库名) ')
        path_frm.pack(fill='x', padx=10, pady=6)
        path_var = tk.StringVar(value=r'C:\Xilinx\Vivado\2023.2\data\simulation\libraries')
        ttk.Entry(path_frm, textvariable=path_var, font=(F, 9)).pack(fill='x', padx=6, pady=6)

        def ok():
            picked = [n for n, v in vars_ if v.get()]
            if not picked:
                messagebox.showinfo('提示', '没勾选任何库', parent=sel_win)
                return
            base = path_var.get().strip()
            for n in picked:
                t15_add_lib_quiet(n, base)
            sel_win.destroy()
            if not base:
                messagebox.showinfo('已添加',
                                   f'已加入 {len(picked)} 个库 (name only), 记得双击每行改路径',
                                   parent=t15_cfg)
        btnf = ttk.Frame(sel_win)
        btnf.pack(fill='x', padx=10, pady=8)
        ttk.Button(btnf, text='✔ 添加', command=ok).pack(side='right', padx=4)
        ttk.Button(btnf, text='取消', command=sel_win.destroy).pack(side='right', padx=4)

    def t15_scan_vivado_libs():
        # 从 Tab 16 全局配置里拿 Vivado 路径 (不再弹文件选择器, 避免和 Tab 16 重复)
        try:
            from src.app_config import get_vivado_paths
            vivado_bins = list(get_vivado_paths() or [])
        except Exception as e:
            messagebox.showwarning('提示',
                f'读 Vivado 路径失败: {e}\n请去「⚙ 设置」Tab 配 Vivado 路径',
                parent=t15_cfg)
            return
        if not vivado_bins:
            messagebox.showinfo('提示',
                '还没配 Vivado 路径.\n\n请先去「⚙ 设置」Tab 加 Vivado 安装目录,\n'
                '再回来点这个按钮扫库.\n\n'
                '或用「📁 手动选目录」直接挑一个含 _primary.dat 的目录.',
                parent=t15_cfg)
            return
        # bin/ 路径 -> Vivado 根目录
        vivado_roots = []
        for p in vivado_bins:
            p = p.rstrip(r'\/')
            if p.lower().endswith(os.sep + 'bin'):
                vivado_roots.append(os.path.dirname(p))
            else:
                vivado_roots.append(p)  # 万一配的就是根目录
        # 扫每个 Vivado 根目录下的 data/simulation
        all_found = []
        for vivado_root in vivado_roots:
            sim_dir = os.path.join(vivado_root, 'data', 'simulation')
            if not os.path.isdir(sim_dir):
                continue
            for root_d, dirs, files in os.walk(sim_dir):
                depth = root_d[len(sim_dir):].count(os.sep)
                if depth > 3:
                    dirs[:] = []
                    continue
                if any(fn.endswith('_primary.dat') for fn in files):
                    name = os.path.basename(root_d)
                    # 跨 Vivado 版本去重, 同名只留第一个
                    if name not in {n for n, _, _ in all_found}:
                        all_found.append((name, root_d, vivado_root))
        if not all_found:
            messagebox.showwarning(
                '提示',
                f'在 {len(vivado_roots)} 个 Vivado 路径下都没找到预编译库 (_primary.dat)\n'
                f'提示: 先在 Vivado 里 Tools > Compile Simulation Libraries 跑一次,\n'
                f'或用「📁 手动选目录」指定已编译好的 libraries 目录',
                parent=t15_cfg)
            return
        for n, p, _root in all_found:
            t15_add_lib_quiet(n, p)
        # 按 Vivado 根分组预览
        by_root = {}
        for n, p, r in all_found:
            by_root.setdefault(os.path.basename(r) or r, []).append(n)
        preview_lines = []
        for r, names in by_root.items():
            preview_lines.append(f'[{r}]')
            for n in names[:5]:
                preview_lines.append(f'  {n}')
            if len(names) > 5:
                preview_lines.append(f'  ... 共 {len(names)} 个')
        preview = '\n'.join(preview_lines)
        messagebox.showinfo('✔ 已添加',
                            f'从 {len(by_root)} 个 Vivado 安装扫到 {len(all_found)} 个库, '
                            f'已加入映射列表:\n\n{preview}',
                            parent=t15_cfg)

    def t15_pick_lib_dir():
        d = filedialog.askdirectory(
            title='选择 VHDL/Verilog 库目录 (含 _primary.dat 的)',
            parent=t15_cfg)
        if not d:
            return
        name = os.path.basename(d.rstrip(r'\/'))
        t15_add_lib_quiet(name, d)

    t15_lib_add = ttk.Menubutton(t15_lib_btn_frame, text='+', width=3, direction='below')
    t15_lib_add.pack(pady=(0, 2))
    t15_lib_menu = tk.Menu(t15_lib_add, tearoff=0)
    t15_lib_menu.add_command(label='📚 预置 Xilinx 库...', command=t15_pick_xilinx_libs)
    t15_lib_menu.add_command(label='🔍 扫已配 Vivado 库的目录...', command=t15_scan_vivado_libs)
    t15_lib_menu.add_command(label='📁 手动选目录...', command=t15_pick_lib_dir)
    t15_lib_menu.add_separator()
    t15_lib_menu.add_command(label='✍ 手动输入 name=path...', command=t15_add_lib)
    t15_lib_add['menu'] = t15_lib_menu

    ttk.Button(t15_lib_btn_frame, text='-', width=3,
               command=lambda: t15_del_lib()).pack()

    # ── 3) 文件列表 ──
    t15_flist = ttk.LabelFrame(t15, text=' 文件列表 (勾选=参与仿真, ↑↓ 调顺序) ')
    t15_flist.grid(row=2, column=0, sticky='nsew', padx=12, pady=4)
    t15_flist.grid_rowconfigure(0, weight=1)
    t15_flist.grid_columnconfigure(0, weight=1)

    cols = ('on', 'order', 'kind', 'rel', 'size')
    t15_tree = ttk.Treeview(t15_flist, columns=cols, show='headings',
                            selectmode='extended', height=10)
    t15_tree.heading('on', text='✓')
    t15_tree.heading('order', text='#')
    t15_tree.heading('kind', text='类型')
    t15_tree.heading('rel', text='相对路径')
    t15_tree.heading('size', text='大小')
    t15_tree.column('on', width=30, anchor='center', stretch=False)
    t15_tree.column('order', width=40, anchor='e', stretch=False)
    t15_tree.column('kind', width=50, anchor='center', stretch=False)
    t15_tree.column('rel', width=420, anchor='w', stretch=True)
    t15_tree.column('size', width=70, anchor='e', stretch=False)
    t15_tree.tag_configure('vhdl', foreground='#1d4ed8')
    t15_tree.tag_configure('vlog', foreground='#15803d')
    t15_tree.tag_configure('skip', foreground=C['sub'])
    t15_tree.grid(row=0, column=0, sticky='nsew', padx=(8, 0), pady=6)
    t15_sb = ttk.Scrollbar(t15_flist, orient='vertical', command=t15_tree.yview)
    t15_sb.grid(row=0, column=1, sticky='ns', padx=(0, 4), pady=6)
    t15_tree.configure(yscrollcommand=t15_sb.set)

    def t15_render_tree():
        t15_tree.delete(*t15_tree.get_children())
        for i, r in enumerate(t15_file_rows):
            mark = '☑' if r['enabled'] else '☐'
            tag = ('skip',) if not r['enabled'] else (r['kind'],)
            size = r.get('size', 0)
            size_s = _fmt_size(size) if size else ''
            t15_tree.insert('', 'end', iid=str(i),
                            values=(mark, i+1, r['kind'].upper(), r['rel'], size_s),
                            tags=tag)
        # 刷新顶层下拉
        tops = sorted({r['top'] for r in t15_file_rows if r.get('top')})
        t15_top_combo['values'] = tops
        if not t15_top_module.get() and tops:
            t15_top_module.set(tops[0])

    def t15_toggle_selected():
        for iid in t15_tree.selection():
            i = int(iid)
            t15_file_rows[i]['enabled'] = not t15_file_rows[i]['enabled']
        t15_render_tree()

    def t15_move(delta):
        sels = t15_tree.selection()
        if not sels:
            return
        idxs = sorted([int(i) for i in sels], reverse=(delta > 0))
        for i in idxs:
            j = i + delta
            if 0 <= j < len(t15_file_rows):
                t15_file_rows[i], t15_file_rows[j] = t15_file_rows[j], t15_file_rows[i]
        t15_render_tree()
        # 保持选中
        for i in idxs:
            j = i + delta
            if 0 <= j < len(t15_file_rows):
                t15_tree.selection_add(str(j))

    t15_btnrow = ttk.Frame(t15_flist)
    t15_btnrow.grid(row=1, column=0, columnspan=2, sticky='w', padx=8, pady=(0, 6))
    ttk.Button(t15_btnrow, text='☑ 切换勾选', style='Small.TButton',
               command=t15_toggle_selected).pack(side='left', padx=2)
    ttk.Button(t15_btnrow, text='↑ 上移', style='Small.TButton',
               command=lambda: t15_move(-1)).pack(side='left', padx=2)
    ttk.Button(t15_btnrow, text='↓ 下移', style='Small.TButton',
               command=lambda: t15_move(1)).pack(side='left', padx=2)
    ttk.Button(t15_btnrow, text='全选', style='Small.TButton',
               command=lambda: (r.update(enabled=True) for r in t15_file_rows) or t15_render_tree()
               ).pack(side='left', padx=2)
    ttk.Button(t15_btnrow, text='全不选', style='Small.TButton',
               command=lambda: (r.update(enabled=False) for r in t15_file_rows) or t15_render_tree()
               ).pack(side='left', padx=2)

    # ── 4) 扫描 ──
    _T15_INCLUDE_DIRS = {'src', 'srcs', 'sim', 'hdl', 'rtl', 'tb', 'test', 'tests',
                         'testbench', 'ip_src', 'sim_src'}
    _T15_EXCLUDE_DIRS = {'.xpr.cache', '.runs', '.ip_user_files', '.sim',
                         '.git', '.svn', '.cache', '__pycache__', 'work',
                         '.Xil', 'vivado_ip', 'ip_repo'}

    def t15_scan():
        nonlocal t15_file_rows
        proj = t15_proj_dir.get().strip()
        if not proj or not os.path.isdir(proj):
            messagebox.showinfo('提示', '请先选择有效的工程根目录')
            return
        t15_file_rows = []
        vhdl_re = re.compile(r'^\s*(?:entity|architecture)\s+(\w+)', re.M)
        vlog_re = re.compile(r'^\s*module\s+(\w+)\s*(?:\(|;|#)', re.M)
        sv_class_re = re.compile(r'^\s*(?:class|interface|package)\s+(\w+)', re.M)

        for root, dirs, files in os.walk(proj):
            # 排除目录
            dirs[:] = [d for d in dirs
                       if d not in _T15_EXCLUDE_DIRS
                       and not d.startswith('.')]
            # 仅在 include 目录中扫 (除非目录里只有 .v/.sv/.vhd 几个常见扩展)
            rel = os.path.relpath(root, proj)
            top_dir = rel.split(os.sep)[0] if rel != '.' else ''
            in_include = (rel == '.' or top_dir.lower() in _T15_INCLUDE_DIRS)
            if not in_include:
                continue
            for fn in files:
                ext = os.path.splitext(fn)[1].lower()
                if ext in ('.vhd', '.vhdl'):
                    kind = 'vhdl'
                elif ext in ('.v', '.sv', '.svh'):
                    kind = 'vlog'
                else:
                    continue
                fp = os.path.join(root, fn)
                try:
                    sz = os.path.getsize(fp)
                except OSError:
                    sz = 0
                # 提取顶层名
                top = ''
                try:
                    with open(fp, 'r', encoding='utf-8', errors='replace') as fh:
                        src = fh.read(64 * 1024)
                    m = (vhdl_re.search(src) if kind == 'vhdl' else vlog_re.search(src))
                    if m:
                        top = m.group(1)
                except Exception:
                    pass
                t15_file_rows.append({
                    'path': fp,
                    'rel': os.path.relpath(fp, proj).replace('\\', '/'),
                    'kind': kind,
                    'enabled': True,
                    'size': sz,
                    'top': top,
                })

        # 排序: VHDL 先 (VHDL 必须先编译), 然后 VLOG; 同类内按 rel 字典序
        t15_file_rows.sort(key=lambda r: (0 if r['kind'] == 'vhdl' else 1, r['rel']))

        # 提升到模块作用域, 让其它函数访问
        globals()['t15_file_rows'] = t15_file_rows
        t15_render_tree()
        t15_status.set(f'✔ 扫描到 {len(t15_file_rows)} 个文件')

    t15_tree.bind('<space>', lambda e: t15_toggle_selected())

    # ── 5) 生成文件 ──
    t15_gen_box = ttk.LabelFrame(t15, text=' 生成与运行 ')
    t15_gen_box.grid(row=3, column=0, sticky='ew', padx=12, pady=4)
    t15_gen_box.grid_columnconfigure(8, weight=1)

    ttk.Checkbutton(t15_gen_box, text='生成 sim.do', variable=t15_gen_do
                    ).grid(row=0, column=0, padx=8, pady=6)
    ttk.Checkbutton(t15_gen_box, text='生成 sim.tcl', variable=t15_gen_tcl
                    ).grid(row=0, column=1, padx=8, pady=6)
    ttk.Checkbutton(t15_gen_box, text='生成 sim.f', variable=t15_gen_f
                    ).grid(row=0, column=2, padx=8, pady=6)
    ttk.Separator(t15_gen_box, orient='vertical').grid(
        row=0, column=3, sticky='ns', padx=6, pady=2)
    ttk.Label(t15_gen_box, text='Run:', font=(F, 9)).grid(
        row=0, column=4, padx=(4, 2), pady=6, sticky='e')
    ttk.Entry(t15_gen_box, textvariable=t15_run_time, width=8, font=(F, 9)
              ).grid(row=0, column=5, padx=2, pady=6)
    ttk.Label(t15_gen_box, text='分辨率:', font=(F, 9)).grid(
        row=0, column=6, padx=(8, 2), pady=6, sticky='e')
    ttk.Combobox(t15_gen_box, textvariable=t15_resolution, width=6,
                 values=['1fs', '10fs', '100fs', '1ps', '10ps', '100ps', '1ns'],
                 state='readonly', font=(F, 9)).grid(row=0, column=7, padx=2, pady=6)

    ttk.Button(t15_gen_box, text='📝 仅生成文件', style='Accent.TButton',
               command=lambda: t15_generate_files(run_after=False)).grid(
        row=0, column=8, padx=4, pady=6, sticky='e')
    ttk.Button(t15_gen_box, text='▶ 后台跑 (vsim -c)', style='Accent.TButton',
               command=lambda: t15_generate_files(run_after='batch')).grid(
        row=0, column=9, padx=4, pady=6, sticky='e')
    ttk.Button(t15_gen_box, text='🖥 GUI 加载 (vsim)', style='Accent.TButton',
               command=lambda: t15_generate_files(run_after='gui')).grid(
        row=0, column=10, padx=4, pady=6, sticky='e')

    # ── 6) 日志 ──
    t15_log_frame = ttk.LabelFrame(t15, text=' 运行日志 ')
    t15_log_frame.grid(row=5, column=0, sticky='nsew', padx=12, pady=(4, 10))
    t15_log_frame.grid_rowconfigure(0, weight=1)
    t15_log_frame.grid_columnconfigure(0, weight=1)
    t15_log = tk.Text(t15_log_frame, font=(M, 9), bg='#fafbfc', fg=C['fg'],
                      insertbackground=C['fg'], relief='flat',
                      padx=10, pady=6, wrap='word', height=8)
    t15_log.grid(row=0, column=0, sticky='nsew', padx=8, pady=6)
    t15_log_sb = ttk.Scrollbar(t15_log_frame, orient='vertical', command=t15_log.yview)
    t15_log_sb.grid(row=0, column=1, sticky='ns', padx=(0, 4), pady=6)
    t15_log.configure(yscrollcommand=t15_log_sb.set, state='disabled')

    def t15_log_append(msg, color=None):
        t15_log.configure(state='normal')
        if color:
            t15_log.insert('end', msg + '\n', color)
        else:
            t15_log.insert('end', msg + '\n')
        t15_log.see('end')
        t15_log.configure(state='disabled')

    t15_log.tag_configure('err', foreground=C['red'])
    t15_log.tag_configure('ok',  foreground=C['green'])
    t15_log.tag_configure('inf', foreground=C['blue'])

    # 占位 t15_status (在主状态栏也可, 但 t15 内部用)
    t15_status = tk.StringVar(value='● 就绪')
    ttk.Label(t15_gen_box, textvariable=t15_status, font=(F, 9),
              foreground=C['sub']).grid(row=0, column=11, padx=8, pady=6, sticky='e')

    # ── 7) 生成 do/tcl/f ──
    def t15_top_name():
        """优先用手动输入, 否则用下拉值"""
        m = t15_top_manual.get().strip()
        if m:
            return m
        return t15_top_module.get().strip()

    def t15_build_do(sim_dir, top):
        files = [r for r in t15_file_rows if r['enabled']]
        lines = [
            '# =====================================',
            '# sim.do — 自动生成 by FPGA Toolbox',
            f'# {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}',
            '# =====================================',
            '',
            '# 设置工作目录 (do 文件位置, 用正斜杠避开 Tcl \\ 转义问题)',
            f'set sim_dir {{{sim_dir.replace(chr(92), "/")}}}',
            'cd $sim_dir',
            '',
            '# 默认 run time, 调用方 (run.bat / 工具) 可在 do sim.do 之前 set RUN_TIME 覆盖',
            f'set RUN_TIME {{{t15_run_time.get()}}}',
            '',
        ]
        # 库
        for n, p in t15_libraries:
            if p:
                # 路径用正斜杠 + 花括号保护 (避开 \\ 转义)
                p_safe = p.replace(chr(92), '/')
                lines.append(f'vlib {{{p_safe}}}')
                lines.append(f'vmap {{{n}}} {{{p_safe}}}')
            else:
                lines.append(f'vlib {{{n}}}')
                lines.append(f'vmap {{{n}}} {{{n}}}')
        lines.append('')
        # 编译
        lines.append('# 编译源文件 (VHDL 先, VLOG 后)')
        for r in files:
            if r['kind'] == 'vhdl':
                lines.append(f'vcom -2008 -work work ../{r["rel"]}')
            else:
                sv = '-sv ' if r['rel'].endswith('.sv') or r['rel'].endswith('.svh') else ''
                lines.append(f'vlog {sv}-work work ../{r["rel"]}')
        lines.append('')
        # 顶层
        if top:
            lines.append('# 启动仿真')
            lines.append(f'vsim -t {t15_resolution.get()} work.{top}')
            lines.append('')
            lines.append('# 运行')
            lines.append('add wave -r /*')
            lines.append('run $RUN_TIME')
            lines.append('wave zoom full')
        else:
            lines.append('# 未指定顶层, 跳过 vsim')
        lines.append('')
        return '\n'.join(lines)

    def t15_build_tcl(sim_dir, top):
        files = [r for r in t15_file_rows if r['enabled']]
        lines = [
            '# =====================================',
            '# sim.tcl — 自动生成 by FPGA Toolbox',
            '# Vivado/Questa 通用 (Vivado: source sim.tcl)',
            '# =====================================',
            f'set RUN_TIME {{{t15_run_time.get()}}}',
            '',
        ]
        for n, p in t15_libraries:
            if p:
                lines.append(f'vlib {p}')
            else:
                lines.append(f'vlib {n}')
        for r in files:
            if r['kind'] == 'vhdl':
                lines.append(f'vcom -2008 -work work ../{r["rel"]}')
            else:
                sv = '-sv ' if r['rel'].endswith('.sv') or r['rel'].endswith('.svh') else ''
                lines.append(f'vlog {sv}-work work ../{r["rel"]}')
        if top:
            lines.append(f'vsim -t {t15_resolution.get()} work.{top}')
            lines.append('add wave -r /*')
            lines.append('run $RUN_TIME')
        lines.append('')
        return '\n'.join(lines)

    def t15_build_f(sim_dir):
        lines = [
            '# sim.f — 自动生成 by FPGA Toolbox',
            '# 用于:  vsim -f sim.f  /  vlog -f sim.f',
            '',
            '+libext+.v+.sv+.svh+.vhd+.vhdl',
        ]
        for r in t15_file_rows:
            if r['enabled']:
                lines.append(f'../{r["rel"]}')
        return '\n'.join(lines)

    def t15_generate_files(run_after=False):
        proj = t15_proj_dir.get().strip()
        if not proj:
            messagebox.showinfo('提示', '请先选择 Vivado 工程根目录')
            return
        if not t15_file_rows:
            t15_log_append('[!] 没有可生成的文件, 请先扫描', 'err')
            return
        sim_dir = os.path.join(proj, 'sim')
        try:
            os.makedirs(sim_dir, exist_ok=True)
        except Exception as e:
            t15_log_append(f'[!] 创建 sim 目录失败: {e}', 'err')
            return
        top = t15_top_name()
        if not top:
            t15_log_append('[!] 未指定顶层模块 (在 "仿真配置" 区选/输入)', 'err')
            return

        # 写文件
        written = []
        if t15_gen_do.get():
            p = os.path.join(sim_dir, 'sim.do')
            with open(p, 'w', encoding='utf-8') as f:
                f.write(t15_build_do(sim_dir, top))
            written.append(('sim.do', p))
        if t15_gen_tcl.get():
            p = os.path.join(sim_dir, 'sim.tcl')
            with open(p, 'w', encoding='utf-8') as f:
                f.write(t15_build_tcl(sim_dir, top))
            written.append(('sim.tcl', p))
        if t15_gen_f.get():
            p = os.path.join(sim_dir, 'sim.f')
            with open(p, 'w', encoding='utf-8') as f:
                f.write(t15_build_f(sim_dir))
            written.append(('sim.f', p))

        for name, p in written:
            t15_log_append(f'[+] 已生成: {name}  ({p})', 'ok')
        t15_status.set(f'✔ 已生成 {len(written)} 个文件')

        if not run_after:
            return
        if not t15_modelsim_path.get().strip():
            t15_log_append('[!] 未配置 vsim.exe, 跳过后续运行', 'err')
            return

        # 启动 vsim
        vsim = t15_modelsim_path.get().strip()
        try:
            if run_after == 'batch':
                # ── 智能检测: 用户经常错把 modelsim.exe (GUI launcher) 当 vsim.exe ──
                # modelsim.exe 不识别 -c / -do, 会炸 "bad window path name -do"
                if vsim:
                    vsim_lower = os.path.basename(vsim).lower()
                    if vsim_lower in ('modelsim.exe', 'modelsim'):
                        parent = os.path.dirname(vsim)
                        candidate = os.path.join(parent, 'vsim.exe')
                        if os.path.isfile(candidate):
                            t15_log_append(
                                f'[!] 检测到配的是 modelsim.exe (GUI 主程序), '
                                f'仿真器应该是 vsim.exe.\n'
                                f'    自动改用: {candidate}', 'err')
                            vsim = candidate
                            t15_modelsim_path.set(vsim)
                        else:
                            messagebox.showerror(
                                'vsim.exe 路径错',
                                f'你配的是 {vsim}\n'
                                f'这是 ModelSim 的 GUI 主程序 (modelsim.exe), '
                                f'不是仿真器 (vsim.exe).\n\n'
                                f'请在「vsim.exe:」框里填 vsim.exe 完整路径, 一般在:\n'
                                f'  {parent}\\vsim.exe',
                                parent=t15_cfg)
                            return
                t15_log_append(f'[→] 后台启动:  {vsim} -c -do "do sim.do"  (run={t15_run_time.get()})', 'inf')
                # 用 'do sim.do' 显式调用 do 文件, run_time 写进 sim.do (见 t15_build_do)
                proc = subprocess.Popen(
                    [vsim, '-c', '-do', 'do sim.do'],
                    cwd=sim_dir,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    text=True, env={**os.environ, 'TERM': 'dumb'})
                # 后台线程收集输出
                def _drain():
                    for line in proc.stdout:
                        try:
                            root.after(0, lambda l=line.rstrip(): t15_log_append(l, 'inf'))
                        except Exception:
                            pass
                    proc.wait()
                    root.after(0, lambda: t15_log_append(
                        f'[<] vsim 退出, rc={proc.returncode}', 'ok' if proc.returncode == 0 else 'err'))
                import threading as _thr
                _thr.Thread(target=_drain, daemon=True).start()
            else:  # gui
                t15_log_append(f'[→] GUI 启动:  {vsim} -do sim.do', 'inf')
                subprocess.Popen([vsim, '-do', 'sim.do'], cwd=sim_dir)
        except FileNotFoundError:
            t15_log_append(f'[!] 找不到 vsim: {vsim}', 'err')
        except Exception as e:
            t15_log_append(f'[!] 启动失败: {e}', 'err')

    # 加载上次保存的 Modelsim 路径
    _t15_cfg = _load_config()
    if _t15_cfg.get('modelsim_path'):
        t15_modelsim_path.set(_t15_cfg['modelsim_path'])

    def t15_save_modelsim_path(*_):
        c = _load_config()
        c['modelsim_path'] = t15_modelsim_path.get().strip()
        _save_config(c)
    t15_modelsim_path.trace_add('write', lambda *_: t15_save_modelsim_path())

    # 自动尝试扫描 (如果工程根已填)
    if t15_proj_dir.get().strip() and os.path.isdir(t15_proj_dir.get().strip()):
        t15_scan()
