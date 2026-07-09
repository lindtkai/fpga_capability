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

    # TAB 4 — 国产化导出

    # ══════════════════════════════════════

    from src.app_config import get_vivado_bin_dirs as _t4_viv_dirs


    t4 = ttk.Frame(nb, style='TFrame')

    nb.add(t4, text='🏭 国产化')

    t4.grid_rowconfigure(4, weight=1)

    t4.grid_columnconfigure(0, weight=1)


    # Vivado 路径 — 来自 ⚙设置 Tab (对齐 Tab2 样式)

    _t4_viv_bar = ttk.LabelFrame(t4, text=' Vivado 路径 (来自 ⚙设置 Tab) ', )

    _t4_viv_bar.grid(row=0, column=0, sticky='ew', padx=12, pady=(8, 2))

    _t4_viv_bar.grid_columnconfigure(0, weight=1)

    _t4_viv_var = tk.StringVar()

    _t4_viv_label = ttk.Label(_t4_viv_bar, textvariable=_t4_viv_var,

                               font=(F, 9), foreground=C['sub'])

    _t4_viv_label.grid(row=0, column=0, sticky='w', padx=14, pady=(8, 4))

    _t4_viv_btn = ttk.Button(_t4_viv_bar, text='⚙ 打开设置', command=lambda: nb.select(t16),

                              style='Small.TButton')


    # 从 Vivado 路径提取版本号 (延迟到 t4_ver_combo 创建后)

    def _t4_extract_versions():

        vers = []

        for d in _t4_viv_dirs():

            d = d.replace('\\', '/')

            parts = d.split('/')

            for p in parts:

                if re.match(r'^\d{4}\.\d$', p): vers.append(p); break

        return vers


    def _t4_refresh_viv():

        dirs = _t4_viv_dirs()

        if dirs:

            _t4_viv_var.set(f'✔ 已配置 {len(dirs)} 个 Vivado 路径')

            _t4_viv_label.config(foreground=C['green'])

            _t4_viv_btn.grid_remove()

        else:

            _t4_viv_var.set('✘ 未配置 Vivado 路径 — 请到 ⚙设置 Tab 添加')

            _t4_viv_label.config(foreground=C['red'])

            _t4_viv_btn.grid(row=0, column=1, padx=(0, 14), pady=(8, 4))

        if t4_ver_combo is not None:

            vers = _t4_extract_versions()

            t4_ver_combo['values'] = vers

            if vers and not t4_ver.get():

                t4_ver.set(vers[0])


    fc4 = ttk.LabelFrame(t4, text=' 导出设置 ', )

    fc4.grid(row=1, column=0, sticky='ew', padx=12, pady=(4, 4))

    fc4.grid_columnconfigure(1, weight=1)


    ttk.Label(fc4, text='工程路径:', font=(F, 10)).grid(

        row=0, column=0, sticky='w', padx=14, pady=(8, 2))

    t4_src = tk.StringVar()

    ttk.Entry(fc4, textvariable=t4_src, font=(F, 10)).grid(

        row=0, column=1, sticky='ew', padx=(4, 4), pady=(8, 2))

    ttk.Button(fc4, text='浏览',

               command=lambda: (d := filedialog.askdirectory(title='选择 FPGA 工程根目录')) and t4_src.set(d),

               style='Normal.TButton').grid(row=0, column=2, padx=(0, 14), pady=(8, 2))


    ttk.Label(fc4, text='导出路径:', font=(F, 10)).grid(

        row=1, column=0, sticky='w', padx=14, pady=(2, 2))

    t4_dst = tk.StringVar()

    ttk.Entry(fc4, textvariable=t4_dst, font=(F, 10)).grid(

        row=1, column=1, sticky='ew', padx=(4, 4), pady=(2, 2))

    ttk.Button(fc4, text='浏览',

               command=lambda: (d := filedialog.askdirectory(title='选择导出输出目录')) and t4_dst.set(d),

               style='Normal.TButton').grid(row=1, column=2, padx=(0, 14), pady=(2, 2))


    ttk.Label(fc4, text='国产平台:', font=(F, 10)).grid(

        row=2, column=0, sticky='w', padx=14, pady=(2, 2))

    t4_plat = tk.StringVar(value='复旦微')

    t4_plat_combo = ttk.Combobox(fc4, textvariable=t4_plat,

                                 values=['复旦微', '国微'], font=(F, 10),

                                 width=10, state='readonly')

    t4_plat_combo.grid(row=2, column=1, sticky='w', padx=(4, 4), pady=(2, 2))


    ttk.Label(fc4, text='Vivado 版本:', font=(F, 10)).grid(

        row=3, column=0, sticky='w', padx=14, pady=(2, 8))

    t4_ver = tk.StringVar()

    t4_ver_combo = ttk.Combobox(fc4, textvariable=t4_ver, font=(F, 10),

                                 width=10, values=[])

    t4_ver_combo.grid(row=3, column=1, sticky='w', padx=(4, 4), pady=(2, 8))

    _t4_refresh_viv()  # Combobox 创建后调用


    t4_btn = ttk.Button(t4, text='\u25b6 执行导出', style='Accent.TButton')

    t4_btn.grid(row=2, column=0, sticky='w', padx=12, pady=(2, 4))


    t4_lf, t4_log = _log_widget(t4, 12)

    t4_lf.grid(row=4, column=0, sticky='nsew', padx=12, pady=(2, 8))


    def t4_execute():

        p = t4_src.get().strip()

        if not p or not os.path.isdir(p):

            messagebox.showerror('错误', '请选择有效的工程目录')

            return


        # 递归查找 .xpr 文件

        xpr = _find_xpr_recursive(p)

        if not xpr:

            _log(t4_log, '\u2718 未找到 .xpr 工程文件 (已递归查找)', C['red'])

            return

        proj_name = os.path.splitext(os.path.basename(xpr))[0]


        out_dir = t4_dst.get().strip() or os.path.join(p, 'output_soft')

        os.makedirs(out_dir, exist_ok=True)


        _log(t4_log, f'工程: {proj_name}', C['fg'])

        _log(t4_log, f'平台: {t4_plat.get()}', C['blue'])

        _log(t4_log, f'输出: {out_dir}', C['sub'])

        _log(t4_log, '', '')


        def _bg():

            def l(msg, color=None):

                if color is None:

                    color = C['fg']

                root.after(0, lambda: _log(t4_log, msg, color))


            # 辅助: 在 bin 目录找 vivado/vitis 可执行文件

            def _find_vivado(d):

                # 只找 vivado (支持 -mode batch), vitis 不支持批量模式

                for exe in ['vivado.exe','vivado.bat','vivado'] if _sys.platform=='win32' else ['vivado']:

                    fp = os.path.join(d, exe)

                    if os.path.isfile(fp): return fp

                return None


            # 优先按版本匹配合适的 Vivado, 回退第一个 / PATH

            _vdirs = _t4_viv_dirs()

            vivado_bin = None

            ver = t4_ver.get().strip()

            if ver and _vdirs:

                for d in _vdirs:

                    if ver in d.replace('\\', '/'):

                        vivado_bin = _find_vivado(d)

                        break

            if not vivado_bin and _vdirs:

                vivado_bin = _find_vivado(_vdirs[0])

            if not vivado_bin:

                vivado_bin = 'vivado'


            # 0. 检测器件 + BD (从 .xpr XML 解析 + 文件扫描)

            import xml.etree.ElementTree as ET

            is_zynq = False

            bd_files = []

            try:

                tree = ET.parse(xpr)

                for el in tree.iter():

                    if el.attrib.get('Name') == 'Part':

                        part = el.attrib.get('Val', '')

                        is_zynq = any(k in part.lower() for k in ('xcz', 'xc7z', 'zynq'))

                        l(f'  [检测] 器件: {part}', C['blue'] if is_zynq else C['sub'])

                        if is_zynq: l('  [检测] Zynq 器件', C['blue'])

                        break

                # 扫描 BD 文件

                for dirpath, _, fnames in os.walk(p):

                    for f in fnames:

                        if f.endswith('.bd'):

                            bd_files.append(os.path.join(dirpath, f))

                if bd_files:

                    l(f'  [检测] BD: {len(bd_files)} 个 ({os.path.basename(bd_files[0])})', C['blue'])

                else:

                    l('  [检测] 无 Block Design', C['sub'])

            except Exception as e:

                l(f'  [检测失败] {str(e)[:80]}', C['red'])


            # 1. 导出 HDF/XSA (国产化需要硬件平台定义, 不需要 BD Tcl)
            import shutil as _shutil

            xsa_out = os.path.join(out_dir, f'{proj_name}.xsa')
            hdf_out = os.path.join(out_dir, f'{proj_name}.hdf')

            # 先在 .sdk 目录搜已有 HDF/XSA
            sdk_dir = os.path.join(p, f'{proj_name}.sdk')
            found_hdf = None
            if os.path.isdir(sdk_dir):
                for root_d, _, files in os.walk(sdk_dir):
                    for f in files:
                        if f.lower().endswith(('.hdf', '.xsa')):
                            found_hdf = os.path.join(root_d, f); break
                    if found_hdf: break

            if found_hdf:
                shutil.copy2(found_hdf, os.path.join(out_dir, os.path.basename(found_hdf)))
                l(f'  \u2714 HDF/XSA (已缓存): {os.path.basename(found_hdf)} ({_fmt_size(os.path.getsize(found_hdf))})', C['green'])
            else:
                # Vivado batch 导出 HDF/XSA (参考 check_and_supplement_bd_tcl 的 Vivado 调用模式)
                l('  [创建] 正在通过 Vivado batch 导出 HDF/XSA ...', C['blue'])

                viv_ver = ver or ''
                try: viv_major = int(re.match(r'(\d{4})', viv_ver).group(1))
                except: viv_major = 0

                tmp_tcl = os.path.join(out_dir, '_t4_export.tcl')

                if viv_major >= 2020:
                    tcl_lines = [
                        f'open_project {{{xpr}}}',
                        f'if {{[catch {{write_hw_platform -fixed -force -file {{{xsa_out}}}}} err]}} {{ puts "ERROR: write_hw_platform: $err" }}',
                        f'if {{[catch {{write_hwdef -force -file {{{hdf_out}}}}} err]}} {{ puts "WARNING: write_hwdef: $err" }}',
                        f'close_project',
                    ]
                else:
                    tcl_lines = [
                        f'open_project {{{xpr}}}',
                        f'if {{[catch {{write_hwdef -force -file {{{hdf_out}}}}} err]}} {{ puts "ERROR: write_hwdef: $err" }}',
                        f'close_project',
                    ]

                with open(tmp_tcl, 'w', encoding='utf-8') as f:
                    f.write('\n'.join(tcl_lines) + '\n')

                r = subprocess.run([vivado_bin, '-mode', 'batch', '-source', tmp_tcl, '-notrace'],
                                   capture_output=True, text=True, timeout=300, cwd=p)
                for line in (r.stdout + r.stderr).split('\n'):
                    lower = line.lower()
                    if 'error' in lower and 'hw_platform' not in lower:
                        l(f'  Vivado: {line.strip()[:120]}', C['red'])

                # 检查导出结果
                if os.path.exists(xsa_out) and os.path.getsize(xsa_out) > 0:
                    l(f'  \u2714 XSA: {_fmt_size(os.path.getsize(xsa_out))}', C['green'])
                elif os.path.exists(hdf_out) and os.path.getsize(hdf_out) > 0:
                    l(f'  \u2714 HDF: {_fmt_size(os.path.getsize(hdf_out))}', C['green'])
                else:
                    l('  \u26a0 HDF/XSA 未生成 (可能是纯 Verilog 工程, 可忽略)', C['yellow'])

                try: os.remove(tmp_tcl)
                except: pass


            # 3. BIT — 保留原始文件名

            found_bit = False

            runs_dir = os.path.join(p, f'{proj_name}.runs')

            if os.path.isdir(runs_dir):

                for root_d, _, files in os.walk(runs_dir):

                    for f in files:

                        if f.endswith('.bit'):

                            bit = os.path.join(out_dir, f)

                            shutil.copy2(os.path.join(root_d, f), bit)

                            l(f'  \u2714 BIT: {f} ({_fmt_size(os.path.getsize(bit))})', C['green'])

                            found_bit = True; break

                    if found_bit: break

            if not found_bit:

                l('  \u26a0 BIT 未找到 (需先完成实现)', C['yellow'])


            # 4. Zynq: 导出 PS IP XCI — 保留原始文件名

            if is_zynq:

                ps_xci = None

                for dirpath, _, fnames in os.walk(p):

                    for f in fnames:

                        if f.endswith('.xci') and 'processing_system' in f.lower():

                            ps_xci = os.path.join(dirpath, f); break

                    if ps_xci: break

                if ps_xci:

                    xci_name = os.path.basename(ps_xci)

                    shutil.copy2(ps_xci, os.path.join(out_dir, xci_name))

                    l(f'  \u2714 Zynq XCI: {xci_name} ({_fmt_size(os.path.getsize(os.path.join(out_dir, xci_name)))})', C['green'])

                else:

                    l('  \u26a0 Zynq XCI 未找到', C['yellow'])


            l('')

            l(f'导出完成 → {out_dir}', C['green'])

            exported = [f for f in os.listdir(out_dir) if not f.startswith('_')]

            l(f'文件 ({len(exported)}): ' + ', '.join(exported), C['sub'])


        threading.Thread(target=_bg, daemon=True).start()


    t4_btn.config(command=t4_execute)


    # ══════════════════════════════════════

