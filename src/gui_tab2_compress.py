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

    # TAB 2 — 工程压缩
    # ══════════════════════════════════════
    from gen_inst import (_generate_fpga_gitignore, _fmt_size,
                          _load_config, _save_config)

    t2 = ttk.Frame(nb, style='TFrame')
    nb.add(t2, text='📦 工程压缩')
    t2.grid_rowconfigure(3, weight=1)
    t2.grid_columnconfigure(0, weight=1)
    t2.grid_rowconfigure(0, weight=0)

    # ============================================
    # Vivado 路径 — 来自 ⚙设置 Tab 全局配置
    # ============================================
    from src.app_config import get_vivado_bin_dirs as _t2_viv_dirs

    vc2 = ttk.LabelFrame(t2, text=' Vivado 路径 (来自 ⚙设置 Tab) ', )
    vc2.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))
    vc2.grid_columnconfigure(0, weight=1)

    t2_viv_path_var = tk.StringVar()
    t2_viv_label = ttk.Label(vc2, textvariable=t2_viv_path_var,
                             font=(F, 9), foreground=C['sub'])
    t2_viv_label.grid(row=0, column=0, sticky='w', padx=14, pady=(8, 4))
    _t2_viv_btn = ttk.Button(vc2, text='⚙ 打开设置', command=lambda: nb.select(t16),
                              style='Small.TButton')

    # 从 Vivado 路径提取版本号 (延迟到 t2_ver_combo 创建后调用)
    def _t2_extract_versions():
        vers = []
        for d in _t2_viv_dirs():
            d = d.replace('\\', '/')
            parts = d.split('/')
            for p in parts:
                if re.match(r'^\d{4}\.\d$', p): vers.append(p); break
        return vers

    def t2_refresh_viv_path():
        dirs = _t2_viv_dirs()
        if dirs:
            t2_viv_path_var.set(f'✔ 已配置 {len(dirs)} 个 Vivado 路径')
            t2_viv_label.config(foreground=C['green'])
            _t2_viv_btn.grid_remove()
        else:
            t2_viv_path_var.set('未配置 Vivado 路径 — 请到 ⚙设置 Tab 添加')
            t2_viv_label.config(foreground=C['red'])
            _t2_viv_btn.grid(row=0, column=1, padx=(0, 14), pady=(8, 4))
        if t2_ver_combo is not None:
            t2_ver_combo['values'] = _t2_extract_versions()

    def _t2_find_exe(d):
        for exe in ['vitis.exe','vitis.bat','vivado.exe','vivado.bat','vivado','vitis']:
            fp = os.path.join(d, exe)
            if os.path.isfile(fp): return fp
        return None

    def t2_get_selected_vivado_bin():
        """从全局设置读取 Vivado bin 路径: 按版本号匹配"""
        dirs = _t2_viv_dirs()
        if not dirs:
            return None
        ver = t2_ver_var.get().strip()
        # 按版本匹配
        if ver and dirs:
            for d in dirs:
                if ver in d.replace('\\', '/'):
                    exe = _t2_find_exe(d)
                    if exe: return exe
        # 回退第一个
        if dirs:
            exe = _t2_find_exe(dirs[0])
            if exe: return exe
        return None

    # 提前定义，避免闭包引用未赋值变量
    t2_src = tk.StringVar()
    t2_ver_var = tk.StringVar()
    t2_ver_combo = None  # 稍后替换为实际 Combobox

    fc2 = ttk.LabelFrame(t2, text=' 路径设置 ', )
    fc2.grid(row=1, column=0, sticky='ew', padx=12, pady=(6, 4))
    fc2.grid_columnconfigure(1, weight=1)

    ttk.Label(fc2, text='工程路径:', font=(F, 10)).grid(
        row=0, column=0, sticky='w', padx=14, pady=(10, 2))
    ttk.Entry(fc2, textvariable=t2_src, font=(F, 10)).grid(
        row=0, column=1, sticky='ew', padx=(4, 4), pady=(10, 2))

    def t2_br_src():
        d = filedialog.askdirectory(title='选择 FPGA 工程根目录')
        if d:
            t2_src.set(d)

    ttk.Button(fc2, text='浏览', command=t2_br_src,
               style='Normal.TButton').grid(
        row=0, column=2, padx=(0, 14), pady=(10, 2))
    ttk.Label(fc2, text='  ℹ 含 .xpr 的 Vivado 工程根目录',
              foreground=C['sub'], font=(F, 8)).grid(
        row=1, column=1, columnspan=2, sticky='w', padx=(4, 14), pady=(0, 4))

    # Vivado 版本 (从设置的路径自动提取)
    def _t2_extract_versions():
        vers = []
        for d in _t2_viv_dirs():
            d = d.replace('\\', '/')
            parts = d.split('/')
            for p in parts:
                if re.match(r'^\d{4}\.\d$', p): vers.append(p); break
        return vers
    ttk.Label(fc2, text='Vivado 版本:', font=(F, 10)).grid(
        row=2, column=0, sticky='w', padx=14, pady=(6, 2))
    t2_ver_combo = ttk.Combobox(fc2, textvariable=t2_ver_var, font=(F, 10),
                                 width=10, values=_t2_extract_versions())
    t2_ver_combo.grid(row=2, column=1, sticky='w', padx=(4, 4), pady=(6, 2))
    t2_refresh_viv_path()  # Combobox 创建后调用

    # t2_ver_combo 创建后才能加载和监听
    # 从旧配置恢复版本号 (仅版本号, 路径从设置Tab读)
    def _t2_load_version():
        cfg = _load_config()
        last_ver = cfg.get('last_vivado_ver', '')
        if last_ver:
            t2_ver_var.set(last_ver)
        lcp = cfg.get('last_compress_path', '')
        if lcp and os.path.isdir(lcp):
            t2_src.set(lcp)
    def _t2_save_version(*args):
        cfg = _load_config()
        cfg['last_vivado_ver'] = t2_ver_var.get().strip()
        if t2_src.get().strip():
            cfg['last_compress_path'] = t2_src.get().strip()
        _save_config(cfg)
    _t2_load_version()
    t2_ver_var.trace_add('write', lambda *_: _t2_save_version())
    ttk.Label(fc2, text='留空=不自动导出  参考: 2023.2',
              foreground=C['sub'], font=(F, 8)).grid(
        row=2, column=2, sticky='w', padx=(0, 14), pady=(6, 2))

    ttk.Label(fc2,
              text='输出路径 (留空=自动生成 *_git/ 目录):',
              font=(F, 10), foreground=C['sub']).grid(
        row=3, column=0, sticky='w', padx=14, pady=(2, 2))

    t2_dst = tk.StringVar()
    ttk.Entry(fc2, textvariable=t2_dst, font=(F, 10)).grid(
        row=3, column=1, sticky='nsew', padx=(4, 4), pady=(2, 10))

    def t2_br_dst():
        d = filedialog.askdirectory(title='选择输出目录')
        if d:
            t2_dst.set(d)

    ttk.Button(fc2, text='浏览', command=t2_br_dst,
               style='Normal.TButton').grid(
        row=3, column=2, padx=(0, 14), pady=(2, 10))

    # 自动导出始终开启，不显示在 UI 上
    t2_auto_export = tk.BooleanVar(value=True)

    t2_lf, t2_log = _log_widget(t2, 10)
    t2_lf.grid(row=3, column=0, sticky='nsew', padx=12, pady=(2, 4))

    def t2_run():
        """整理为 Git 工程: 复制+重组+用 Vivado 自动补齐缺失文件"""
        p = t2_src.get().strip()
        if not p or not os.path.isdir(p):
            messagebox.showerror('错误', '请选择有效的工程目录')
            return

        vb = t2_get_selected_vivado_bin()
        ver = t2_ver_var.get().strip()  # vivado 版本 (如 2023.2)
        _t2_save_version()

        # 检查 Vivado 路径是否已配置
        if not vb or not _t2_viv_dirs():
            messagebox.showerror(
                '未配置 Vivado',
                '请先到 ⚙设置 Tab 添加 Vivado bin 路径,\n'
                '然后返回本页执行整理。\n\n'
                '没有 Vivado 无法自动导出 BD Tcl / HDF 等文件。')
            return

        from gen_inst import audit_project, organize_project_to_git

        # 1) 审核 (只读, 不修改工程) — 快速预览有哪些项
        try:
            items, summary = audit_project(
                p, vivado_bin=vb, vivado_ver_str=ver)
        except Exception as e:
            messagebox.showerror('审核失败', str(e))
            return

        # 2) 确认: 显示概要 + 全部自动补全, 无需用户手动勾选
        n_total = len(items) if items else 0
        n_missing = sum(1 for it in (items or []) if not it['exists'])
        n_has = n_total - n_missing

        proj_name = summary.get('proj_name', os.path.basename(p.rstrip('/\\')))
        info_lines = [
            f"工程: {proj_name}",
            f"源目录: {p}",
            f"输出: {os.path.join(os.path.dirname(p), proj_name + '_git')}",
            f"",
            f"审核结果: 共 {n_total} 项",
            f"  已存在: {n_has} 项",
            f"  需补全: {n_missing} 项 (将自动调用 Vivado batch 补齐)",
            f"",
            f"⚠ 不会修改原工程, 所有操作在副本中进行。",
        ]

        if n_total == 0:
            messagebox.showwarning('无项目', '该目录没有任何需要处理的项')
            return

        if not messagebox.askyesno(
                '确认 — 整理为 Git 工程',
                '\n'.join(info_lines) + '\n\n确认执行?'):
            return

        _log(t2_log, f'工程: {proj_name}', C['blue'])
        _log(t2_log, f'审核: {n_total} 项, 缺 {n_missing} 项 → 自动补齐', C['sub'])
        _log(t2_log, '正在整理为 Git 工程 ...', C['sub'])

        def _bg():
            try:
                # organize_project_to_git 内部: copytree → 重组目录 → Vivado batch 补全
                # skip_keys=None → 自动补全所有项, 不跳过
                new_dir, log_str = organize_project_to_git(
                    p, vivado_bin=vb, vivado_ver=ver,
                    skip_keys=None)
                root.after(0, lambda: _show_result(new_dir, log_str))
            except Exception as e:
                root.after(0, lambda: _show_result(None, '错误: ' + str(e)))

        def _show_result(new_dir, log_str):
            _log(t2_log, log_str, C['green'] if new_dir else C['red'])
            if new_dir:
                _log(t2_log, f'\n✔ 完成! Git 工程: {new_dir}', C['green'])
                _log(t2_log, '下一步: 在输出目录下 git init / add / commit / push', C['sub'])
                # 打开新目录
                try:
                    if _sys.platform == 'win32':
                        os.startfile(new_dir)
                    elif _sys.platform == 'darwin':
                        subprocess.run(['open', new_dir])
                    else:
                        subprocess.run(['xdg-open', new_dir])
                except Exception:
                    pass

        threading.Thread(target=_bg, daemon=True).start()

    ttk.Button(t2, text='▶ 整理为 Git 工程', command=t2_run,
               style='Accent.TButton').grid(
        row=4, column=0, sticky='w', padx=12, pady=(2, 8))

    # ══════════════════════════════════════
