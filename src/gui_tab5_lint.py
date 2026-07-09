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

    # TAB 5 — 代码规范整理

    # ══════════════════════════════════════

    from gen_inst import format_fpga_code


    t5 = ttk.Frame(nb, style='TFrame')

    nb.add(t5, text='🧹 代码整理')

    # ── 布局: row 0 (fc5) + row 3 (日志) 都设 weight=1, 平分 t5 高度, 保证日志框不被挤掉

    t5.grid_columnconfigure(0, weight=1)

    t5.grid_rowconfigure(0, weight=1)   # 整理设置框占 1 份

    t5.grid_rowconfigure(3, weight=40)  # 日志框占 40 份 (1:40 比例)


    fc5 = ttk.LabelFrame(t5, text=' 整理设置 ', )

    fc5.grid(row=0, column=0, sticky='nsew', padx=12, pady=(10, 4))

    fc5.grid_columnconfigure(1, weight=1)

    fc5.grid_rowconfigure(1, weight=1)   # fc5 内 row=1 (路径列表) 撑开吃空白


    t5_src = tk.StringVar()

    ttk.Entry(fc5, textvariable=t5_src, font=(F, 10)).grid(

        row=0, column=1, sticky='ew', padx=(4, 4), pady=(8, 2))

    ttk.Button(fc5, text='浏览', style='Normal.TButton',

               command=lambda: (d := filedialog.askdirectory(title='选择目录')) and t5_add_path(d)

               ).grid(row=0, column=2, padx=(0, 4), pady=(8, 2))

    ttk.Button(fc5, text='➕ 添加文件', style='Normal.TButton',

               command=lambda: t5_add_files()

               ).grid(row=0, column=3, padx=(0, 14), pady=(8, 2))


    # ── 路径列表 ──

    t5_paths_frame = ttk.Frame(fc5, style='TFrame')

    t5_paths_frame.grid(row=1, column=0, columnspan=4, sticky='nsew',

                        padx=14, pady=(2, 4))

    t5_paths_frame.grid_columnconfigure(0, weight=1)


    t5_paths_list = tk.Listbox(t5_paths_frame, font=(F, 9), height=8,

                               relief='flat', borderwidth=1,

                               bg=C['bg'], fg=C['fg'],

                               selectbackground=C['blue'], selectforeground='white',

                               activestyle='none')

    t5_paths_list.pack(side='left', fill='both', expand=True)

    t5_paths_sb = tk.Scrollbar(t5_paths_frame, orient='vertical',

                                bg='#8a96a3', troughcolor=C['bg'],

                                activebackground='#5a6573',

                                highlightthickness=0, relief='flat',

                                width=16, borderwidth=1)

    t5_paths_sb.pack(side='right', fill='y')

    t5_paths_list.config(yscrollcommand=t5_paths_sb.set)

    t5_paths_sb.config(command=t5_paths_list.yview)


    t5_paths_btn_frame = ttk.Frame(fc5, style='TFrame')

    t5_paths_btn_frame.grid(row=1, column=4, sticky='ns', padx=(4, 14), pady=(2, 4))


    def t5_add_path(d):

        if not d or not os.path.isdir(d):

            return

        d = os.path.abspath(d)

        # 去重

        for i in range(t5_paths_list.size()):

            if t5_paths_list.get(i) == d:

                return

        t5_paths_list.insert('end', d)


    def t5_add_files():

        files = filedialog.askopenfilenames(

            title='选择 HDL 源文件',

            filetypes=[('HDL files', '*.v *.sv *.vhd *.vhdl'),

                       ('All files', '*.*')])

        for f in files:

            f = os.path.abspath(f)

            # 去重

            for i in range(t5_paths_list.size()):

                if t5_paths_list.get(i) == f:

                    break

            else:

                t5_paths_list.insert('end', f)


    def t5_del_path():

        sel = t5_paths_list.curselection()

        if sel:

            for i in reversed(sel):

                t5_paths_list.delete(i)


    ttk.Button(t5_paths_btn_frame, text='删除', command=t5_del_path,

               style='Normal.TButton').pack(pady=(0, 4))


    ttk.Label(fc5, text='可混合添加目录(递归扫 .v/.sv/.vhd) 和单独文件  添加注释头 / 统一缩进 / 对齐声明',

              foreground=C['sub'], font=(F, 8)).grid(

        row=2, column=0, columnspan=5, sticky='w', padx=14, pady=(0, 8))


    t5_btn_row = ttk.Frame(t5)

    t5_btn_row.grid(row=1, column=0, sticky='w', padx=12, pady=(2, 4))

    t5_btn = ttk.Button(t5_btn_row, text='▶ 执行整理', style='Accent.TButton')

    t5_btn.pack(side='left', padx=(0, 6))


    t5_lf, t5_log = _log_widget(t5, 6)

    t5_lf.grid(row=3, column=0, sticky='nsew', padx=12, pady=(2, 8))


    def _t5_collect_hdl_files():

        """收集列表中所有目录和文件的 HDL 文件, 返回 (file_paths, base_dir)"""

        results = []

        seen = set()

        default_base = None


        for i in range(t5_paths_list.size()):

            p = t5_paths_list.get(i)

            if not os.path.exists(p):

                continue

            if default_base is None:

                default_base = os.path.dirname(p) if os.path.isfile(p) else p


            if os.path.isdir(p):

                for root_d, dirs, files in os.walk(p):

                    dirs[:] = [d for d in dirs

                               if d not in ('.git', '.runs', '.srcs',

                                            '.sim', '.cache', '.gen', '.hw')]

                    for f in files:

                        if f.endswith(('.v', '.sv', '.vhd', '.vhdl')):

                            fp = os.path.join(root_d, f)

                            if fp not in seen:

                                seen.add(fp)

                                results.append(fp)

            elif os.path.isfile(p) and p.endswith(('.v', '.sv', '.vhd', '.vhdl')):

                if p not in seen:

                    seen.add(p)

                    results.append(p)

        return results, default_base or ''


    def t5_execute():

        hdl_files, base = _t5_collect_hdl_files()

        if not hdl_files:

            if t5_paths_list.size() == 0:

                messagebox.showerror('错误', '请先添加目录或 HDL 文件')

            else:

                _log(t5_log, '  未找到 HDL 文件', C['yellow'])

            return


        # ── 安全: 复制到新目录再格式化, 不修改原工程 ──
        # 输出目录: <原工程目录>_formatted/
        src_dir = os.path.dirname(base) if os.path.isfile(base) else base
        if not src_dir:
            src_dir = os.path.dirname(hdl_files[0]) if hdl_files else os.getcwd()
        out_dir = os.path.join(src_dir, f'{os.path.basename(src_dir.rstrip("/\\\\"))}_formatted')
        if os.path.exists(out_dir):
            i = 1
            while os.path.exists(f'{out_dir}_{i}'):
                i += 1
            out_dir = f'{out_dir}_{i}'

        _log(t5_log, f'扫描: {len(hdl_files)} 个 HDL 文件', C['fg'])
        _log(t5_log, f'输出: {out_dir}  (原工程不会做任何修改)', C['sub'])
        _log(t5_log, '', '')

        def _bg():
            changed = 0
            total = len(hdl_files)
            for fp in hdl_files:
                try:
                    rel = os.path.relpath(fp, base)
                except ValueError:
                    rel = os.path.basename(fp)
                if len(rel) > 60:
                    rel = '...' + rel[-57:]
                try:
                    # 只读检查, 不写入原文件
                    old_sz, new_sz, c, _, formatted = format_fpga_code(fp, dry_run=True)
                    # 写入到副本目录
                    if c and formatted:
                        dst = os.path.join(out_dir, rel)
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        # 检测原文件编码
                        try:
                            with open(fp, 'r', encoding='utf-8') as _f:
                                _f.read(1)
                            enc = 'utf-8'
                        except UnicodeDecodeError:
                            enc = 'latin-1'
                        with open(dst, 'w', encoding=enc, newline='') as _f:
                            _f.write(formatted)
                        _log(t5_log, f'  ✔ {rel}', C['green'])
                        changed += 1
                    else:
                        # 无变化: 直接复制原文件到副本目录
                        dst = os.path.join(out_dir, rel)
                        os.makedirs(os.path.dirname(dst), exist_ok=True)
                        shutil.copy2(fp, dst)
                        _log(t5_log, f'  - {rel} (无变化)', C['sub'])
                except Exception as e:
                    _log(t5_log, f'  ✘ {rel}: {e}', C['red'])

            _log(t5_log, '', '')
            _log(t5_log, f'✔ 格式化完成! {changed}/{total} 个文件已格式化 → {out_dir}', C['green'])

            # 打开输出目录
            def _open_out():
                try:
                    if _sys.platform == 'win32':
                        os.startfile(out_dir)
                    elif _sys.platform == 'darwin':
                        subprocess.run(['open', out_dir])
                    else:
                        subprocess.run(['xdg-open', out_dir])
                except Exception:
                    pass
            root.after(0, _open_out)

        threading.Thread(target=_bg, daemon=True).start()


    t5_btn.config(command=t5_execute)


    # --- 文件列表生成 ---

    t5_list_btn = ttk.Button(t5_btn_row, text='📋 生成文件列表 (.f)',

                             style='Normal.TButton')

    t5_list_btn.pack(side='left', padx=6)


    # --- 仿真产物清理 ---

    _SIM_TRASH_DIRS  = ['work', 'xsim.dir', 'obj_dir', 'sim_build',

                        'INCA_libs', 'csrc']

    _SIM_TRASH_FILES = ['transcript', 'vsim.wlf', '*.vcd', '*.vpd',

                        '*.wlf', '*.vvp', '*.lxt', '*.lxt2', '*.fst',

                        '*.ghw', '*.cf', '*.backup.jou', '*.backup.log',

                        'webtalk*', '*.stacktrace', '*.pb', '*.jou']


    t5_clean_btn = ttk.Button(t5_btn_row, text='🧹 清理仿真产物',

                              style='Normal.TButton')

    t5_clean_btn.pack(side='left', padx=6)


    def t5_gen_filelist():

        hdl_files, base = _t5_collect_hdl_files()

        if not hdl_files:

            messagebox.showerror('错误', '未找到 HDL 文件')

            return


        _log(t5_log, f'📋 收集到 {len(hdl_files)} 个 HDL 文件', C['blue'])

        # ── 安全: 写入导出目录, 不修改原工程 ──
        out_dir = base if os.path.isdir(base) else os.path.dirname(base)
        export_name = f'{os.path.basename(out_dir.rstrip("/\\\\"))}_filelist'
        export_dir = os.path.join(os.path.dirname(out_dir.rstrip('/\\')), export_name)
        os.makedirs(export_dir, exist_ok=True)
        flist_path = os.path.join(export_dir, 'filelist.f')

        with open(flist_path, 'w', encoding='utf-8') as f:
            for fp in sorted(hdl_files):
                try:
                    rel = os.path.relpath(fp, out_dir).replace('\\', '/')
                except ValueError:
                    rel = os.path.basename(fp)
                f.write(f'{rel}\n')

        _log(t5_log, f'  已保存: {flist_path}', C['green'])


        # 预览前 20 行

        for fp in sorted(hdl_files)[:20]:

            try:

                rel = os.path.relpath(fp, out_dir)

            except ValueError:

                rel = os.path.basename(fp)

            _log(t5_log, f'    {rel}', C['sub'])

        if len(hdl_files) > 20:

            _log(t5_log, f'    ... 还有 {len(hdl_files) - 20} 个文件', C['sub'])


    def t5_clean_sim():
        # 收集所有目录项（跳过单独文件）
        dirs_to_clean = []
        for i in range(t5_paths_list.size()):
            p = t5_paths_list.get(i)
            if os.path.isdir(p):
                dirs_to_clean.append(p)

        if not dirs_to_clean:
            messagebox.showerror('错误', '列表中没有目录, 无法清理仿真产物')
            return

        if not messagebox.askyesno('确认清理',
            f'将为 {len(dirs_to_clean)} 个目录创建副本并清理仿真产物。\n\n'
            '包括: ModelSim/Questa, Vivado XSim, Verilator,\n'
            '      GHDL, Icarus Verilog 的临时文件。\n\n'
            '⚠ 原工程不会做任何修改。\n'
            '清理后的副本保存在 <原名>_cleaned/ 目录。\n\n'
            '确认继续?'):
            return

        def _bg():
            import fnmatch as _fn5
            cleaned_dirs = []
            for p in dirs_to_clean:
                # 创建副本目录
                parent = os.path.dirname(p.rstrip('/\\'))
                name = os.path.basename(p.rstrip('/\\'))
                dst = os.path.join(parent, f'{name}_cleaned')
                if os.path.exists(dst):
                    i_idx = 1
                    while os.path.exists(f'{dst}_{i_idx}'):
                        i_idx += 1
                    dst = f'{dst}_{i_idx}'

                try:
                    import shutil as _sh5
                    _sh5.copytree(p, dst, ignore=lambda dp, names: [n for n in names if n == '.git'])
                except Exception as e:
                    _log(t5_log, f'  ✘ {name}: 复制失败 ({e})', C['red'])
                    continue

                # 在副本中清理
                deleted = []
                for root_d, dirs, files in os.walk(dst, topdown=True):
                    for d in dirs[:]:
                        if d in _SIM_TRASH_DIRS or d.startswith('work.'):
                            full = os.path.join(root_d, d)
                            try:
                                _sh5.rmtree(full, ignore_errors=True)
                                deleted.append(('dir', os.path.relpath(full, dst)))
                                dirs.remove(d)
                            except OSError:
                                pass
                    for f in files:
                        for pat in _SIM_TRASH_FILES:
                            if _fn5.fnmatch(f, pat):
                                full = os.path.join(root_d, f)
                                try:
                                    os.unlink(full)
                                    deleted.append(('file', os.path.relpath(full, dst)))
                                except OSError:
                                    pass
                                break

                d_dirs  = sum(1 for t, _ in deleted if t == 'dir')
                d_files = sum(1 for t, _ in deleted if t == 'file')
                _log(t5_log, f'🧹 {name} → {os.path.basename(dst)}: 清理 {d_dirs} 目录 + {d_files} 文件', C['green'])
                for t, path in deleted[:15]:
                    _log(t5_log, f'  {"[目录]" if t=="dir" else "[文件]"} {path}', C['sub'])
                if len(deleted) > 15:
                    _log(t5_log, f'  ... 还有 {len(deleted) - 15} 个', C['sub'])
                cleaned_dirs.append(dst)

            _log(t5_log, '', '')
            _log(t5_log, f'✔ 全部完成! 清理后副本: {len(cleaned_dirs)} 个', C['green'])

            # 打开第一个清理后的目录
            if cleaned_dirs:
                def _open():
                    try:
                        if _sys.platform == 'win32':
                            os.startfile(cleaned_dirs[0])
                        elif _sys.platform == 'darwin':
                            subprocess.run(['open', cleaned_dirs[0]])
                        else:
                            subprocess.run(['xdg-open', cleaned_dirs[0]])
                    except Exception:
                        pass
                root.after(0, _open)

        threading.Thread(target=_bg, daemon=True).start()


    t5_list_btn.config(command=t5_gen_filelist)

    t5_clean_btn.config(command=t5_clean_sim)


    # ══════════════════════════════════════

