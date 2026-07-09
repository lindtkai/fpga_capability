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

    # TAB 16 — 设置 (Vivado 路径 / DocNav 路径 全局管理)

    # ══════════════════════════════════════════════════════════════

    from src.app_config import (

        get_vivado_paths, add_vivado_path, remove_vivado_path, validate_vivado_bin,

        get_docnav_paths, add_docnav_path, remove_docnav_path, validate_docnav_dir,

        get_vivado_bin_dirs, get_valid_docnav_dirs, reload as appcfg_reload,

    )


    t16 = ttk.Frame(nb, style='TFrame')

    nb.add(t16, text='⚙ 设置')

    t16.grid_rowconfigure(0, weight=0)   # 工具栏

    t16.grid_rowconfigure(1, weight=1)   # 主内容区 (Vivado/DocNav 列表)

    t16.grid_rowconfigure(2, weight=0)   # 状态栏

    t16.grid_rowconfigure(3, weight=0)   # 路径汇总 (固定高度)

    t16.grid_columnconfigure(0, weight=1)


    # ═══ 工具按钮栏 (row 0) ═══

    t16_toolbar = ttk.Frame(t16, style='TFrame')

    t16_toolbar.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))

    ttk.Button(t16_toolbar, text='🔄 刷新所有路径状态',

               command=lambda: _t16_refresh_all(),

               style='Accent.TButton').pack(side='left', padx=(0, 10))


    t16_status = tk.StringVar(value='配置全局路径后，其他 Tab 将自动读取')

    ttk.Label(t16, textvariable=t16_status, foreground=C['sub'],

              font=(F, 9)).grid(row=2, column=0, sticky='w', padx=16, pady=(2, 2))


    # ═══ 主内容区: 左右两栏 (Vivado | DocNav) ═══

    t16_main = ttk.Frame(t16, style='TFrame')

    t16_main.grid(row=1, column=0, sticky='nsew', padx=12, pady=(4, 4))

    t16_main.grid_rowconfigure(0, weight=1)

    t16_main.grid_columnconfigure(0, weight=1)

    t16_main.grid_columnconfigure(1, weight=1)


    # ─── 左栏: Vivado 路径管理 ───

    t16_viv_frame = ttk.LabelFrame(t16_main, text=' 🛠 Vivado 路径 (到 bin/ 层) ')

    t16_viv_frame.grid(row=0, column=0, sticky='nsew', padx=(0, 8))

    t16_viv_frame.grid_rowconfigure(1, weight=1)

    t16_viv_frame.grid_columnconfigure(0, weight=1)


    ttk.Label(t16_viv_frame, text='设置 Vivado 安装的 bin 目录，供 压缩/国产化/约束生成 等 Tab 使用',

              foreground=C['sub'], font=(F, 8)).grid(

        row=0, column=0, sticky='w', padx=14, pady=(8, 4))


    # Vivado 路径 Listbox

    t16_viv_list_frame = tk.Frame(t16_viv_frame, bg=C['card'],

                                  highlightbackground=C['bd'],

                                  highlightthickness=1, bd=0)

    t16_viv_list_frame.grid(row=1, column=0, sticky='nsew', padx=14, pady=(2, 4))

    t16_viv_list_frame.grid_rowconfigure(0, weight=1)

    t16_viv_list_frame.grid_columnconfigure(0, weight=1)


    t16_viv_list = tk.Listbox(t16_viv_list_frame, font=(M, 9), bg=C['ebg'],

                               fg=C['fg'], selectbackground='#cfe2f3',

                               selectforeground=C['fg'], relief='flat',

                               activestyle='none', exportselection=False,

                               selectmode='extended')

    t16_viv_list.grid(row=0, column=0, sticky='nsew', padx=1, pady=1)

    t16_viv_scroll = tk.Scrollbar(t16_viv_list_frame, orient='vertical',

                                   bg=C['card'], troughcolor=C['bg'],

                                   relief='flat', width=10)

    t16_viv_scroll.grid(row=0, column=1, sticky='ns', pady=1)

    t16_viv_list.config(yscrollcommand=t16_viv_scroll.set)

    t16_viv_scroll.config(command=t16_viv_list.yview)


    # Vivado 按钮

    t16_viv_btns = ttk.Frame(t16_viv_frame, style='TFrame')

    t16_viv_btns.grid(row=2, column=0, sticky='ew', padx=14, pady=(2, 8))

    ttk.Button(t16_viv_btns, text='➕ 添加路径',

               command=lambda: _t16_add_vivado(),

               style='Accent.TButton').pack(side='left', padx=(0, 6))

    ttk.Button(t16_viv_btns, text='➖ 删除选中',

               command=lambda: _t16_del_vivado(),

               style='Normal.TButton').pack(side='left', padx=(0, 6))

    ttk.Button(t16_viv_btns, text='✔ 验证路径',

               command=lambda: _t16_validate_vivado(),

               style='Small.TButton').pack(side='left')


    # ─── 右栏: DocNav 路径管理 ───

    t16_dn_frame = ttk.LabelFrame(t16_main, text=' 📚 DocNav 路径 (安装目录) ')

    t16_dn_frame.grid(row=0, column=1, sticky='nsew', padx=(8, 0))

    t16_dn_frame.grid_rowconfigure(1, weight=1)

    t16_dn_frame.grid_columnconfigure(0, weight=1)


    ttk.Label(t16_dn_frame, text='设置 DocNav 安装目录 (含 resources/xdocs.xml)，供 IP文档 Tab 搜索下载使用',

              foreground=C['sub'], font=(F, 8)).grid(

        row=0, column=0, sticky='w', padx=14, pady=(8, 4))


    # DocNav 路径 Listbox

    t16_dn_list_frame = tk.Frame(t16_dn_frame, bg=C['card'],

                                  highlightbackground=C['bd'],

                                  highlightthickness=1, bd=0)

    t16_dn_list_frame.grid(row=1, column=0, sticky='nsew', padx=14, pady=(2, 4))

    t16_dn_list_frame.grid_rowconfigure(0, weight=1)

    t16_dn_list_frame.grid_columnconfigure(0, weight=1)


    t16_dn_list = tk.Listbox(t16_dn_list_frame, font=(M, 9), bg=C['ebg'],

                              fg=C['fg'], selectbackground='#cfe2f3',

                              selectforeground=C['fg'], relief='flat',

                              activestyle='none', exportselection=False,

                              selectmode='extended')

    t16_dn_list.grid(row=0, column=0, sticky='nsew', padx=1, pady=1)

    t16_dn_scroll = tk.Scrollbar(t16_dn_list_frame, orient='vertical',

                                  bg=C['card'], troughcolor=C['bg'],

                                  relief='flat', width=10)

    t16_dn_scroll.grid(row=0, column=1, sticky='ns', pady=1)

    t16_dn_list.config(yscrollcommand=t16_dn_scroll.set)

    t16_dn_scroll.config(command=t16_dn_list.yview)


    # DocNav 按钮

    t16_dn_btns = ttk.Frame(t16_dn_frame, style='TFrame')

    t16_dn_btns.grid(row=2, column=0, sticky='ew', padx=14, pady=(2, 8))

    ttk.Button(t16_dn_btns, text='➕ 添加路径',

               command=lambda: _t16_add_docnav(),

               style='Accent.TButton').pack(side='left', padx=(0, 6))

    ttk.Button(t16_dn_btns, text='➖ 删除选中',

               command=lambda: _t16_del_docnav(),

               style='Normal.TButton').pack(side='left', padx=(0, 6))

    ttk.Button(t16_dn_btns, text='✔ 验证路径',

               command=lambda: _t16_validate_docnav(),

               style='Small.TButton').pack(side='left')


    # ═══ 底部: 路径汇总 (row 3) ═══

    t16_summary_frame = ttk.LabelFrame(t16, text=' 📋 全局路径汇总 (其他 Tab 将使用这些路径) ')

    t16_summary_frame.grid(row=3, column=0, sticky='ew', padx=12, pady=(4, 10))

    t16_summary_frame.grid_columnconfigure(0, weight=1)


    t16_summary_text = tk.Text(t16_summary_frame, font=(M, 9), bg=C['ebg'],

                                fg=C['fg'], relief='flat', padx=14, pady=10,

                                wrap='word', height=4, state='disabled')

    t16_summary_text.grid(row=0, column=0, sticky='ew', padx=12, pady=(6, 8))


    # ─── 刷新函数 ───

    def _t16_populate_vivado():

        t16_viv_list.delete(0, 'end')

        valid = get_vivado_bin_dirs()

        all_paths = get_vivado_paths()

        for p in all_paths:

            marker = '✔ ' if p in valid else '✘ '

            t16_viv_list.insert('end', marker + p)

            if p not in valid:

                t16_viv_list.itemconfig('end', fg=C['red'])


    def _t16_populate_docnav():

        t16_dn_list.delete(0, 'end')

        valid = get_valid_docnav_dirs()

        all_paths = get_docnav_paths()

        for p in all_paths:

            marker = '✔ ' if p in valid else '✘ '

            t16_dn_list.insert('end', marker + p)

            if p not in valid:

                t16_dn_list.itemconfig('end', fg=C['red'])


    def _t16_update_summary():

        appcfg_reload()

        viv_paths = get_vivado_bin_dirs()

        dn_paths = get_valid_docnav_dirs()

        lines = []

        lines.append(f'Vivado 有效路径 ({len(viv_paths)} 个):')

        if viv_paths:

            for p in viv_paths:

                lines.append(f'    ✔ {p}')

        else:

            lines.append('    (未配置)')

        lines.append('')

        lines.append(f'DocNav 有效路径 ({len(dn_paths)} 个):')

        if dn_paths:

            for p in dn_paths:

                lines.append(f'    ✔ {p}')

        else:

            lines.append('    (未配置)')

        lines.append('')

        lines.append(f'配置文件: {os.path.join(os.path.expanduser("~"), ".fpga_tool", "app_config.json")}')


        t16_summary_text.config(state='normal')

        t16_summary_text.delete('1.0', 'end')

        t16_summary_text.insert('1.0', '\n'.join(lines))

        t16_summary_text.config(state='disabled')


    def _t16_add_vivado():

        d = filedialog.askdirectory(title='选择 Vivado 安装目录 或 bin 目录 (自动探测)')

        if not d:

            return

        ok, msg = add_vivado_path(d)

        if ok:

            t16_status.set(f'✔ 已添加 Vivado: {msg}')

        else:

            messagebox.showwarning('无效路径', f'{msg}\n{d}')

            t16_status.set(f'✘ {msg}')

        _t16_refresh_all()


    def _t16_del_vivado():

        sel = t16_viv_list.curselection()

        if not sel:

            messagebox.showinfo('提示', '请先在列表中选中要删除的路径 (支持Ctrl多选)')

            return

        all_paths = get_vivado_paths()

        to_del = [all_paths[i] for i in reversed(sel) if i < len(all_paths)]

        if not to_del:

            return

        if not messagebox.askyesno('确认删除', f'确定要删除 {len(to_del)} 个 Vivado 路径吗？\n\n' + '\n'.join(to_del)):

            return

        for p in to_del:

            remove_vivado_path(p)

        _t16_refresh_all()

        t16_status.set(f'已删除 {len(to_del)} 个 Vivado 路径')


    def _t16_validate_vivado():

        sel = t16_viv_list.curselection()

        if not sel:

            messagebox.showinfo('提示', '请先选中要验证的路径')

            return

        all_paths = get_vivado_paths()

        idx = sel[0]

        if idx < len(all_paths):

            p = all_paths[idx]

            if validate_vivado_bin(p):

                messagebox.showinfo('验证结果', f'✔ 有效\nvivado.exe 存在\n{p}')

            else:

                messagebox.showwarning('验证结果', f'✘ 无效\n未找到 vivado.exe\n{p}')


    def _t16_add_docnav():

        d = filedialog.askdirectory(title='选择 DocNav 安装目录')

        if not d:

            return

        ok, msg = add_docnav_path(d)

        if ok:

            t16_status.set(f'✔ 已添加 DocNav: {msg}')

        else:

            messagebox.showwarning('无效路径', f'{msg}\n{d}')

            t16_status.set(f'✘ {msg}')

        _t16_refresh_all()


    def _t16_del_docnav():

        sel = t16_dn_list.curselection()

        if not sel:

            messagebox.showinfo('提示', '请先选中要删除的路径 (支持Ctrl多选)')

            return

        all_paths = get_docnav_paths()

        to_del = [all_paths[i] for i in reversed(sel) if i < len(all_paths)]

        if not to_del:

            return

        if not messagebox.askyesno('确认删除', f'确定要删除 {len(to_del)} 个 DocNav 路径吗？\n\n' + '\n'.join(to_del)):

            return

        for p in to_del:

            remove_docnav_path(p)

        _t16_refresh_all()

        t16_status.set(f'已删除 {len(to_del)} 个 DocNav 路径')


    def _t16_validate_docnav():

        sel = t16_dn_list.curselection()

        if not sel:

            messagebox.showinfo('提示', '请先选中要验证的路径')

            return

        all_paths = get_docnav_paths()

        idx = sel[0]

        if idx < len(all_paths):

            p = all_paths[idx]

            if validate_docnav_dir(p):

                messagebox.showinfo('验证结果', f'✔ 有效\nresources/xdocs.xml 存在\n{p}')

            else:

                messagebox.showwarning('验证结果', f'✘ 无效\n未找到 resources/xdocs.xml\n{p}')


    def _t16_refresh_all():

        _t16_populate_vivado()

        _t16_populate_docnav()

        _t16_update_summary()


    # 初始化

    _t16_refresh_all()


    # Tab 切换时自动刷新路径状态条

    def _on_tab_change(event=None):

        try:

            cur = str(nb.select())

            if cur == str(t2): t2_refresh_viv_path()

            elif cur == str(t4): _t4_refresh_viv()

            elif cur == str(t6): _t6_refresh_dn()

            elif cur == str(t9):

                _a2_refresh_viv()

                _a3_refresh_viv()

        except Exception:

            pass

    nb.bind('<<NotebookTabChanged>>', _on_tab_change, add='+')


    root.mainloop()

