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

    # TAB 12 — QCI功能处理流程图 (显示原图, 缩放/平移/导出)

    # ══════════════════════════════════════════════════════════════

    t12 = ttk.Frame(nb, style='TFrame')

    nb.add(t12, text='🖼 QCI测试图')

    t12.grid_rowconfigure(0, weight=0)  # 工具栏

    t12.grid_rowconfigure(1, weight=1)  # 图片区

    t12.grid_columnconfigure(0, weight=1)


    # ── 顶部工具栏 ──

    t12_toolbar = ttk.Frame(t12, style='TFrame')

    t12_toolbar.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))

    ttk.Label(t12_toolbar, text='QCI 功能处理流程图',

              font=(F, 11, 'bold'), foreground=C['blue']).pack(side='left', padx=(0, 12))

    ttk.Label(t12_toolbar, text='右键拖动平移 / 滚轮缩放',

              font=(F, 9), foreground=C['sub']).pack(side='left')


    t12_zoom_level = [1.0]

    t12_image_path = os.path.join(_PROJECT_ROOT, 'assets', 'qci_flow.png')


    # ── 加载原图 (PIL) ──

    t12_pil_img = None

    t12_pil_img_orig = None  # 原始全图 (用于重新缩放)

    try:

        from PIL import Image, ImageTk

        if os.path.isfile(t12_image_path):

            # 加载并合成到白底 (兼容透明 PNG)

            _im = Image.open(t12_image_path)

            if _im.mode in ('RGBA', 'LA') or (_im.mode == 'P' and 'transparency' in _im.info):

                _bg = Image.new('RGB', _im.size, (255, 255, 255))

                if _im.mode == 'P':

                    _im = _im.convert('RGBA')

                _bg.paste(_im, mask=_im.split()[-1] if _im.mode in ('RGBA', 'LA') else None)

                t12_pil_img_orig = _bg

            else:

                t12_pil_img_orig = _im.convert('RGB')

        else:

            print(f'[QCI] 图片不存在: {t12_image_path}')

    except ImportError:

        print('[QCI] PIL 未安装, 无法加载图片')


    # ── 画布 + 滚动条 ──

    t12_canvas_frame = ttk.Frame(t12, style='TFrame')

    t12_canvas_frame.grid(row=1, column=0, sticky='nsew', padx=12, pady=(0, 8))

    t12_canvas_frame.grid_rowconfigure(0, weight=1)

    t12_canvas_frame.grid_columnconfigure(0, weight=1)


    t12_canvas = tk.Canvas(t12_canvas_frame, bg='#fafbfc',

                           highlightthickness=1, highlightbackground=C['bd'])

    t12_canvas.grid(row=0, column=0, sticky='nsew')


    t12_hs = ttk.Scrollbar(t12_canvas_frame, orient='horizontal',

                           command=t12_canvas.xview)

    t12_hs.grid(row=1, column=0, sticky='ew')

    t12_vs = ttk.Scrollbar(t12_canvas_frame, orient='vertical',

                           command=t12_canvas.yview)

    t12_vs.grid(row=0, column=1, sticky='ns')


    t12_canvas.configure(xscrollcommand=t12_hs.set, yscrollcommand=t12_vs.set)


    t12_tk_img = [None]  # 防止被 GC

    t12_img_id = [None]


    def _t12_render():

        """根据当前缩放重新渲染图片"""

        if t12_pil_img_orig is None:

            return

        cw = t12_canvas.winfo_width()

        ch = t12_canvas.winfo_height()

        if cw < 50 or ch < 50:

            return

        iw, ih = t12_pil_img_orig.size

        # 默认 1.0 比例, 把图片按原比例缩放到画布内

        # 缩放后尺寸

        scale = t12_zoom_level[0]

        new_w = max(50, int(iw * scale))

        new_h = max(50, int(ih * scale))

        # 缩放

        try:

            resized = t12_pil_img_orig.resize((new_w, new_h), Image.LANCZOS)

        except Exception:

            return

        from PIL import ImageTk

        t12_tk_img[0] = ImageTk.PhotoImage(resized)

        # 删除旧图

        if t12_img_id[0] is not None:

            t12_canvas.delete(t12_img_id[0])

        t12_img_id[0] = t12_canvas.create_image(0, 0, anchor='nw', image=t12_tk_img[0])

        t12_canvas.configure(scrollregion=(0, 0, new_w, new_h))


    def _t12_fit_to_window():

        """自动适配: 缩放图片铺满画布 (留 5% 边距)"""

        if t12_pil_img_orig is None:

            return

        t12_canvas.update_idletasks()

        cw = t12_canvas.winfo_width()

        ch = t12_canvas.winfo_height()

        if cw < 50 or ch < 50:

            return

        iw, ih = t12_pil_img_orig.size

        if iw <= 0 or ih <= 0:

            return

        # 90% 边距, 但不超过 1.0 (避免放大失真)

        scale = min((cw * 0.95) / iw, (ch * 0.95) / ih, 1.0)

        if scale < 0.1:

            scale = 0.1

        t12_zoom_level[0] = scale

        _t12_render()

        t12_canvas.xview_moveto(0)

        t12_canvas.yview_moveto(0)


    def _t12_zoom_in():

        t12_zoom_level[0] *= 1.2

        _t12_render()


    def _t12_zoom_out():

        t12_zoom_level[0] /= 1.2

        _t12_render()


    def _t12_zoom_reset():

        t12_zoom_level[0] = 1.0

        _t12_fit_to_window()


    def _t12_export_png():

        if t12_pil_img_orig is None:

            messagebox.showerror('错误', '没有原图可导出')

            return

        try:

            fp = filedialog.asksaveasfilename(

                title='导出流程图原图', defaultextension='.png',

                filetypes=[('PNG 图片', '*.png')],

                initialfile='qci_flow.png')

            if not fp:

                return

            t12_pil_img_orig.save(fp, 'PNG')

            messagebox.showinfo('提示', f'已导出原图:\n{fp}')

        except Exception as e:

            messagebox.showerror('导出失败', str(e))


    ttk.Button(t12_toolbar, text='[导出原图]', style='Small.TButton',

               command=_t12_export_png).pack(side='right', padx=(4, 0))

    ttk.Button(t12_toolbar, text='[重置视图]', style='Small.TButton',

               command=_t12_zoom_reset).pack(side='right', padx=(4, 0))

    ttk.Button(t12_toolbar, text='[- 缩小]', style='Small.TButton',

               command=_t12_zoom_out).pack(side='right', padx=(4, 0))

    ttk.Button(t12_toolbar, text='[+ 放大]', style='Small.TButton',

               command=_t12_zoom_in).pack(side='right', padx=(4, 0))


    # ── 拖动 / 缩放 支持 ──

    t12_canvas.bind('<ButtonPress-2>', lambda e: t12_canvas.scan_mark(e.x, e.y))

    t12_canvas.bind('<B2-Motion>', lambda e: t12_canvas.scan_dragto(e.x, e.y, gain=1))

    t12_canvas.bind('<ButtonPress-3>', lambda e: t12_canvas.scan_mark(e.x, e.y))

    t12_canvas.bind('<B3-Motion>', lambda e: t12_canvas.scan_dragto(e.x, e.y, gain=1))


    def _t12_on_wheel(event):

        if event.delta > 0 or event.num == 4:

            factor = 1.1

        else:

            factor = 1 / 1.1

        # 以鼠标位置为中心缩放

        t12_zoom_level[0] *= factor

        old_sr = t12_canvas.cget('scrollregion').split()

        if len(old_sr) == 4:

            iw = float(old_sr[2]) - float(old_sr[0])

            ih = float(old_sr[3]) - float(old_sr[1])

            # 当前鼠标在画布上的位置 (含 scroll 偏移)

            cx = t12_canvas.canvasx(event.x)

            cy = t12_canvas.canvasy(event.y)

            # 缩放后, 把鼠标下的像素保持在原位

            new_w = iw * factor

            new_h = ih * factor

            t12_canvas.xview_moveto((cx * factor - event.x) / new_w)

            t12_canvas.yview_moveto((cy * factor - event.y) / new_h)

        _t12_render()


    t12_canvas.bind('<MouseWheel>', _t12_on_wheel)

    t12_canvas.bind('<Button-4>', _t12_on_wheel)

    t12_canvas.bind('<Button-5>', _t12_on_wheel)


    # ── 自适应: Tab 切换 / 窗口大小变化 → 自动重渲染 ──

    def _t12_refit():

        try:

            t12_canvas.update_idletasks()

            cw = t12_canvas.winfo_width()

            ch = t12_canvas.winfo_height()

            if cw < 50 or ch < 50:

                return

            try:

                cur = nb.select()

                if nb.index(cur) != nb.index(t12):

                    return

            except Exception:

                pass

            if t12_zoom_level[0] == 1.0:

                _t12_fit_to_window()

            else:

                _t12_render()

        except Exception:

            pass


    nb.bind('<<NotebookTabChanged>>', lambda e: root.after(200, _t12_refit))

    t12_canvas.bind('<Configure>', lambda e: root.after(200, _t12_refit))


    # 首次渲染

    if t12_pil_img_orig is not None:

        # 等画布完成布局再渲染

        root.after(500, _t12_refit)

    else:

        # 没图时显示提示

        t12_canvas.create_text(

            400, 300,

            text=f'未找到图片: qci_flow.png\n请把流程图 PNG 放在工具目录',

            fill=C['red'], font=(F, 12, 'bold'),

            justify='center')




    def _save_text(widget, path):

        try:

            with open(path, 'w', encoding='utf-8') as f:

                f.write(widget.get('1.0', 'end'))

            return f'已保存到 {path}'

        except Exception as e:

            return f'保存失败: {e}'


    # ══════════════════════════════════════════════════════════════

