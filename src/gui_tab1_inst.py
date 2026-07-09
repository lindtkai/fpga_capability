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

    # TAB 1 — 例化模板

    # ══════════════════════════════════════

    from gen_inst import parse_file, generate_templates


    t1 = ttk.Frame(nb, style='TFrame')

    nb.add(t1, text='⚡ 例化模板')

    t1.grid_rowconfigure(2, weight=1)

    t1.grid_columnconfigure(0, weight=1)


    t1_mod = [None]

    t1_fp = [None]

    t1_v = [None]

    t1_h = [None]


    # 源文件卡片

    fc1 = ttk.LabelFrame(t1, text=' 源文件 ', )

    fc1.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))

    fc1.grid_columnconfigure(0, weight=1)


    t1_info = ttk.Label(

        fc1,

        text='\U0001f4c4 点击按钮或将 .v/.vhd 拖入窗口',

        foreground=C['sub'], font=(F, 10))

    t1_info.grid(row=0, column=0, sticky='w', padx=14, pady=(10, 4))


    br1 = ttk.Frame(fc1, style='TFrame')

    br1.grid(row=1, column=0, sticky='ew', padx=14, pady=(4, 12))


    def t1_load(fp):

        try:

            t1_fp[0] = fp

            t1_mod[0] = parse_file(fp)

            bn = os.path.basename(fp)

            m = t1_mod[0]

            t1_info.config(

                text=(f'\u2714 {bn}  |  {m.name} ({m.lang.upper()})  |  '

                      f'端口:{len(m.ports)}  参数:{len(m.params)}'),

                foreground=C['green'])

            t1_refresh()

        except Exception as e:

            messagebox.showerror('解析错误', str(e))


    def t1_choose():

        fp = filedialog.askopenfilename(

            title='选择硬件描述文件',

            filetypes=[('HDL 文件', '*.v *.sv *.vhd *.vhdl'),

                       ('Verilog', '*.v *.sv'),

                       ('VHDL', '*.vhd *.vhdl')])

        if fp:

            t1_load(fp)


    ttk.Button(br1, text='\U0001f4c2 选择文件',

               command=t1_choose,

               style='Accent.TButton').grid(row=0, column=0, sticky='w')


    # 设置卡片

    sc1 = ttk.LabelFrame(t1, text=' 设置 ', )

    sc1.grid(row=1, column=0, sticky='ew', padx=12, pady=(2, 4))


    si1 = ttk.Frame(sc1, style='TFrame')

    si1.grid(row=0, column=0, sticky='w', padx=14, pady=10)


    ttk.Label(si1, text='例化个数:', font=(F, 10)).grid(

        row=0, column=0, sticky='w', padx=(0, 8))


    t1_cnt = tk.StringVar(value='1')

    ttk.Entry(si1, textvariable=t1_cnt, width=6,

              style='Big.TEntry', justify='center').grid(

        row=0, column=1, padx=(0, 4))


    def _cnt_chg(d):

        try:

            v = int(t1_cnt.get() or '1') + d

            if v >= 1:

                t1_cnt.set(str(v))

                t1_refresh()

        except ValueError:

            pass


    ttk.Button(si1, text='+', command=lambda: _cnt_chg(1),

               style='Small.TButton').grid(row=0, column=2, padx=1)

    ttk.Button(si1, text='\u2212', command=lambda: _cnt_chg(-1),

               style='Small.TButton').grid(row=0, column=3, padx=(1, 20))


    ttk.Label(si1, text='F5 刷新  Ctrl+C 复制  Ctrl+S 保存',

              foreground=C['bd'], font=(F, 9)).grid(

        row=0, column=4, padx=(20, 0))


    # 代码预览卡片

    cc1 = ttk.LabelFrame(t1, text=' 生成代码 ', )

    cc1.grid(row=2, column=0, sticky='nsew', padx=12, pady=(2, 8))

    cc1.grid_rowconfigure(0, weight=1)

    cc1.grid_columnconfigure(0, weight=1)


    t1_nb = ttk.Notebook(cc1)

    t1_nb.grid(row=0, column=0, sticky='nsew', padx=4, pady=(2, 6))


    t1_vf, t1_vt = _code_panel(t1_nb)

    t1_nb.add(t1_vf, text='  Verilog  ')

    t1_hf, t1_ht = _code_panel(t1_nb)

    t1_nb.add(t1_hf, text='  VHDL  ')


    def t1_refresh(*_):

        if not t1_mod[0]:

            return

        try:

            n = int(t1_cnt.get() or '1')

        except ValueError:

            n = 1

        if n < 1:

            n = 1

            t1_cnt.set('1')

        t1_v[0], t1_h[0] = generate_templates(t1_mod[0], n)

        _set_code(t1_vt, t1_v[0])

        _set_code(t1_ht, t1_h[0])


    # 底部按钮

    bb1 = ttk.Frame(t1, style='TFrame')

    bb1.grid(row=3, column=0, sticky='nsew', padx=12, pady=(0, 10))

    bb1.grid_columnconfigure(100, weight=1)


    t1_copy_btn = ttk.Button(bb1, text='\U0001f4cb 复制',

                             style='Normal.TButton')

    t1_copy_btn.grid(row=0, column=0, padx=2)


    def t1_copy():

        code = (t1_v[0]

                if t1_nb.index(t1_nb.select()) == 0

                else t1_h[0])

        root.clipboard_clear()

        root.clipboard_append(code)

        root.update()

        t1_copy_btn.config(text='\u2714 已复制!')

        root.after(1500,

                   lambda: t1_copy_btn.config(text='\U0001f4cb 复制'))


    t1_copy_btn.config(command=t1_copy)


    def t1_save(ext):

        if not t1_mod[0]:

            messagebox.showinfo('提示', '请先加载文件')

            return

        code = t1_v[0] if ext == '.v' else t1_h[0]

        d = (os.path.dirname(t1_fp[0])

             if t1_fp[0] else os.path.expanduser('~'))

        bn = (os.path.splitext(os.path.basename(t1_fp[0]))[0]

              if t1_fp[0] else t1_mod[0].name)

        fp = filedialog.asksaveasfilename(

            initialdir=d,

            initialfile=f'{bn}_inst{ext}',

            title=f'保存 {ext} 例化文件',

            filetypes=([('Verilog', '*.v')]

                       if ext == '.v' else [('VHDL', '*.vhd')]))

        if fp:

            with open(fp, 'w', encoding='utf-8') as f:

                f.write(code)

            messagebox.showinfo('保存成功', f'已保存到:\n{fp}')


    def t1_save_both():

        if not t1_mod[0]:

            messagebox.showinfo('提示', '请先加载文件')

            return

        d = (os.path.dirname(t1_fp[0])

             if t1_fp[0] else os.path.expanduser('~'))

        bn = (os.path.splitext(os.path.basename(t1_fp[0]))[0]

              if t1_fp[0] else t1_mod[0].name)

        dp = filedialog.askdirectory(initialdir=d, title='选择保存目录')

        if dp:

            vp = os.path.join(dp, f'{bn}_inst.v')

            hp = os.path.join(dp, f'{bn}_inst.vhd')

            with open(vp, 'w', encoding='utf-8') as f:

                f.write(t1_v[0])

            with open(hp, 'w', encoding='utf-8') as f:

                f.write(t1_h[0])

            messagebox.showinfo('保存成功', f'{vp}\n{hp}')


    ttk.Button(bb1, text=' 保存 .v ',

               command=lambda: t1_save('.v'),

               style='Normal.TButton').grid(row=0, column=1, padx=2)

    ttk.Button(bb1, text=' 保存 .vhd ',

               command=lambda: t1_save('.vhd'),

               style='Normal.TButton').grid(row=0, column=2, padx=2)

    ttk.Button(bb1, text='\u2605 同时保存',

               command=t1_save_both,

               style='Success.TButton').grid(row=0, column=3, padx=2)


    # ══════════════════════════════════════

