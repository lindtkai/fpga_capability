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

    # TAB 6 — IP 文档查寻 (离线 PDF, 搜 ip_docs/ 文件夹)
    # ══════════════════════════════════════
    from urllib.parse import quote_plus

    _DOC_DIR = os.path.join(_PROJECT_ROOT, 'ip_docs')

    def _scan_pdfs(root_dir):
        docs = []
        if not root_dir or not os.path.isdir(root_dir):
            return docs
        for dirpath, _d, filenames in os.walk(root_dir):
            for f in filenames:
                if f.lower().endswith('.pdf'):
                    fp = os.path.join(dirpath, f)
                    rel = os.path.relpath(dirpath, root_dir)
                    docs.append({'name': f, 'path': fp, 'dir': rel, 'ext': '.pdf'})
        return sorted(docs, key=lambda x: x['name'].lower())

    # --- UI ---
    t6 = ttk.Frame(nb, style='TFrame')
    nb.add(t6, text='📚 IP文档')
    t6.grid_rowconfigure(1, weight=0)   # 搜索栏(固定)
    t6.grid_rowconfigure(2, weight=0)   # DocNav状态条(固定)
    t6.grid_rowconfigure(3, weight=1)   # PanedWindow(可拖拽分隔)
    t6.grid_columnconfigure(0, weight=1)

    # DocNav 路径 — 来自 ⚙设置 Tab 全局配置 (对齐 Tab2 Vivado 样式)
    from src.app_config import get_xdocs_xml_path as _app_xdocs
    from src.amd_doc_downloader import find_xdocs_xml

    t6_dn_frame = ttk.LabelFrame(t6, text=' DocNav 路径 (来自 ⚙设置 Tab) ', )
    t6_dn_frame.grid(row=2, column=0, sticky='ew', padx=12, pady=(4, 4))
    t6_dn_frame.grid_columnconfigure(0, weight=1)

    _t6_dn_var = tk.StringVar()
    _t6_dn_label = ttk.Label(t6_dn_frame, textvariable=_t6_dn_var,
                              font=(F, 9), foreground=C['sub'])
    _t6_dn_label.grid(row=0, column=0, sticky='w', padx=14, pady=(8, 4))

    _t6_dn_btn = ttk.Button(t6_dn_frame, text='⚙ 打开设置',
                             command=lambda: nb.select(t16), style='Small.TButton')

    def _t6_refresh_dn():
        """刷新 DocNav 路径状态 (设置Tab变更时感知)"""
        from src.app_config import get_valid_docnav_dirs as _t6_dn_dirs
        dirs = _t6_dn_dirs()
        if dirs:
            _t6_dn_var.set(f'✔ 已配置 {len(dirs)} 个 DocNav 路径')
            _t6_dn_label.config(foreground=C['green'])
            _t6_dn_btn.grid_remove()
        else:
            _t6_dn_var.set('✘ 未配置 DocNav 路径 — 请到 ⚙设置 Tab 添加')
            _t6_dn_label.config(foreground=C['red'])
            _t6_dn_btn.grid(row=0, column=1, padx=(0, 14), pady=(8, 4))

    _t6_refresh_dn()

    # PanedWindow: 上=离线搜索 / 下=DocNav下载
    t6_pane = ttk.PanedWindow(t6, orient='vertical')
    t6_pane.grid(row=3, column=0, sticky='nsew', padx=8, pady=(2, 4))

    # 上半: 离线搜索区
    t6_offline = ttk.Frame(t6_pane, style='TFrame')
    t6_offline.grid_rowconfigure(0, weight=1)  # tree
    t6_offline.grid_rowconfigure(1, weight=0)  # status
    t6_offline.grid_columnconfigure(0, weight=1)
    t6_offline.grid_columnconfigure(1, weight=0)  # scrollbar
    t6_pane.add(t6_offline, weight=1)

    # 下半: DocNav 下载区 (延后添加, 等 t6_dl_frame 创建)
    # t6_pane.add(t6_dl_frame, weight=1)  -- 在创建 t6_dl_frame 后执行

    # 提示条
    fc6 = ttk.LabelFrame(t6, text=' 搜索 IP 文档 (PDF) ', )
    fc6.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))
    fc6.grid_columnconfigure(0, weight=1)

    ttk.Label(fc6, text=f'📂 文档文件夹: {_DOC_DIR}    将下载的 IP PDF 丢进去即可',
              foreground=C['sub'], font=(F, 8)).grid(
        row=0, column=0, sticky='w', padx=14, pady=(8, 2))
    ttk.Button(fc6, text='📂 打开文件夹', command=lambda: os.startfile(_DOC_DIR) if _sys.platform == 'win32' else None,
               style='Small.TButton').grid(row=0, column=1, padx=(0, 14), pady=(8, 2))

    # 搜索行
    fc6s = ttk.LabelFrame(t6, text=' 关键词 ', )
    fc6s.grid(row=1, column=0, sticky='ew', padx=12, pady=(4, 4))
    fc6s.grid_columnconfigure(0, weight=1)

    t6_search = tk.StringVar()
    t6_search_entry = ttk.Entry(fc6s, textvariable=t6_search, font=(M, 12))
    t6_search_entry.grid(row=0, column=0, sticky='ew', padx=14, pady=(8, 8))

    def _t6_do_search():
        t6_tree.delete(*t6_tree.get_children())
        kw = t6_search.get().strip().lower()
        if not os.path.isdir(_DOC_DIR):
            t6_status.set('📂 ip_docs 文件夹不存在, 请先放入 PDF 文件')
            return
        # 每次搜索都重新扫描, 确保删除/新增文件即时生效
        t6_status.set('⏳ 正在扫描 ip_docs ...')
        def _bg():
            nonlocal t6_all_docs
            t6_all_docs = _scan_pdfs(_DOC_DIR)
            root.after(0, lambda: _t6_do_filter())
        threading.Thread(target=_bg, daemon=True).start()

    def _t6_do_filter():
        kw = t6_search.get().strip().lower()
        t6_tree.delete(*t6_tree.get_children())
        if not kw:
            filtered = t6_all_docs
        else:
            kws = kw.split()
            # 用 IP 映射表反向扩展: "can" → ["PG096","UG765","PG223","PG050"]
            expanded = set()
            for k in kws:
                for key, ids in _IP_DOC_MAP.items():
                    if k in key or key in k:
                        expanded.update([id.lower() for id in ids])
            title_map = _t6_load_title_map()
            filtered = [d for d in t6_all_docs
                        if all(k in d['name'].lower() or k in d['dir'].lower()
                               or k in title_map.get(os.path.splitext(d['name'])[0], '').lower()
                               or os.path.splitext(d['name'])[0].lower() in expanded
                               for k in kws)]
        for d in filtered:
            name, title = _t6_display_name(d)
            t6_tree.insert('', 'end', values=(name, title), iid=d['path'])
        t6_status.set(f'找到 {len(filtered)} / {len(t6_all_docs)} 个 PDF')

    t6_search_entry.bind('<Return>', lambda e: _t6_do_search())
    ttk.Button(fc6s, text='🔍  搜索', command=_t6_do_search,
               style='Accent.TButton').grid(row=0, column=1,
               padx=(4, 2), pady=(8, 8))
    ttk.Button(fc6s, text='刷新', command=_t6_do_search,
               style='Small.TButton').grid(row=0, column=2,
               padx=(0, 2), pady=(8, 8))
    ttk.Button(fc6s, text='删除', command=lambda: _t6_delete_pdf(),
               style='Normal.TButton').grid(row=0, column=3,
               padx=(0, 14), pady=(8, 8))

    # 结果列表 (在 PanedWindow 上半 pane 中)
    t6_tree = ttk.Treeview(t6_offline, columns=('name', 'title'), show='headings',
                           selectmode='extended', style='Treeview')
    t6_tree.heading('name', text='文档')
    t6_tree.heading('title', text='标题 / 路径')
    t6_tree.column('name', width=110, minwidth=80)
    t6_tree.column('title', width=650, minwidth=350)
    t6_tree.grid(row=0, column=0, sticky='nsew', padx=(6, 0), pady=(2, 0))

    t6_scroll = ttk.Scrollbar(t6_offline, orient='vertical', command=t6_tree.yview)
    t6_scroll.grid(row=0, column=1, sticky='ns', pady=(2, 0))
    t6_tree.configure(yscrollcommand=t6_scroll.set)

    def _t6_open(event=None):
        sel = t6_tree.selection()
        if not sel or not os.path.isfile(sel[0]):
            return
        try:
            os.startfile(sel[0]) if _sys.platform == 'win32' else subprocess.Popen(['xdg-open', sel[0]])
        except Exception as e:
            messagebox.showerror('打开失败', str(e))
    t6_tree.bind('<Double-Button-1>', _t6_open)

    def _t6_delete_pdf():
        sel = t6_tree.selection()
        if not sel:
            messagebox.showinfo('提示', '请先在列表中选中要删除的 PDF (支持Ctrl多选)')
            return
        paths = [s for s in sel if os.path.isfile(s)]
        if not paths:
            return
        names = [os.path.basename(p) for p in paths]
        if not messagebox.askyesno('确认删除', f'确定要删除 {len(paths)} 个文件吗？\n\n' + '\n'.join(names) + '\n\n此操作不可撤销'):
            return
        deleted = 0
        for path in paths:
            try:
                os.remove(path); deleted += 1
            except OSError:
                pass
        t6_status.set(f'✔ 已删除 {deleted}/{len(paths)} 个文件')
        _t6_do_search()  # 刷新列表

    t6_status = tk.StringVar(value='就绪 - 在 ip_docs 文件夹放入 PDF, 输入关键词搜索')
    ttk.Label(t6_offline, textvariable=t6_status, foreground=C['sub'],
              font=(F, 9)).grid(row=1, column=0, sticky='w', padx=10, pady=(0, 4))

    t6_all_docs = _scan_pdfs(_DOC_DIR)
    if t6_all_docs:
        t6_status.set(f'已索引 {len(t6_all_docs)} 个 PDF  ·  输入关键词搜索')

    # ══════════════════════════════════════
    # DocNav 搜索下载 (解析 xdocs.xml → 搜索 → 直链下载 PDF 到 ip_docs/)
    # ══════════════════════════════════════
    # Use compat layer (19.1/20.x/25.2/future, khub fallback)
    from src.amd_docnav_compat import (
        parse_xdocs_compat, search_docs_compat, download_pdf_smart, batch_download_smart,
    )
    from src.app_config import get_xdocs_xml_path as _app_xdocs

    # ====== 常用 IP → 文档 ID 映射表 (后台智能搜索) ======
    _IP_DOC_MAP = {
        # CAN
        'can': ['PG096', 'UG765', 'PG223', 'PG050'],
        'canfd': ['PG223', 'PG050'],
        # Ethernet
        'ethernet': ['PG051', 'UG470', 'PG082', 'PG138'],
        'tri mode ethernet': ['PG051'],
        'axi ethernet': ['PG138'],
        'gige': ['PG051', 'UG470'],
        # PCIe
        'pcie': ['PG054', 'PG213', 'PG023'],
        'axi pcie': ['PG054'],
        # DMA
        'dma': ['PG021', 'PG085', 'PG195'],
        'axi dma': ['PG021'],
        'vdma': ['PG085'],
        'cdma': ['PG195'],
        # Memory/DDR
        'ddr': ['PG150', 'UG586'],
        'mig': ['PG150'],
        'axi bram': ['PG058'],
        'block memory': ['PG058'],
        # FIFO
        'fifo': ['PG057', 'PG073'],
        'fifo generator': ['PG057'],
        'axi fifo': ['PG073'],
        # UART
        'uart': ['PG142'],
        'axi uart': ['PG142'],
        'uartlite': ['PG142'],
        # I2C
        'i2c': ['PG090'],
        'axi i2c': ['PG090'],
        # SPI
        'spi': ['PG153'],
        'axi spi': ['PG153'],
        'qspi': ['PG153'],
        # GPIO
        'gpio': ['PG144'],
        'axi gpio': ['PG144'],
        # Timer
        'timer': ['PG086', 'PG128'],
        'axi timer': ['PG086'],
        'watchdog': ['PG128'],
        # Interrupt
        'interrupt': ['PG099'],
        'axi intc': ['PG099'],
        # Video
        'video': ['PG103', 'PG231', 'PG236'],
        'vtc': ['PG103'],
        'hdmi': ['PG236'],
        'displayport': ['PG233'],
        # Transceiver
        'gtx': ['UG476'],
        'gth': ['UG476'],
        'gtp': ['UG482'],
        'transceiver': ['UG476', 'UG482'],
        'aurora': ['PG074', 'PG221'],
        # Zynq
        'zynq': ['UG585', 'UG821'],
        'zynq7000': ['UG585'],
        'zynq ultra': ['UG1085'],
        'ps': ['UG585'],
        # Clock
        'clock': ['PG065'],
        'clocking wizard': ['PG065'],
        'pll': ['PG065'],
        'mmcm': ['PG065'],
        # AXI
        'axi': ['PG059', 'PG087', 'PG247'],
        'axi interconnect': ['PG059'],
        'axi crossbar': ['PG059'],
        'axi smartconnect': ['PG247'],
        # Crypto/Math
        'dsp': ['PG151'],
        'fir': ['PG149'],
        'fftw': ['PG109'],
        'cordic': ['PG105'],
        # Misc
        'jtag': ['PG153'],
        'mdio': ['PG047'],
        'xadc': ['UG480'],
        'sysmon': ['UG480'],
        'icap': ['PG134'],
        'sem': ['PG036'],
        # Vivado/Zynq基础
        'trm': ['UG585'],
        'ug585': ['UG585'],
        'ug476': ['UG476'],
        'ug470': ['UG470'],
    }

    def _t6_expand_keyword(kw):
        """关键词智能扩展: 映射表匹配 + 子串匹配"""
        kw_lower = kw.lower().strip()
        expanded = set()
        expanded.add(kw)  # 保留原词
        for key, doc_ids in _IP_DOC_MAP.items():
            if kw_lower == key or kw_lower in key or key in kw_lower:
                expanded.update(doc_ids)
        return list(expanded)

    # ── 搜索 + 下载行 (PanedWindow 下半 pane) ──
    t6_dl_frame = ttk.LabelFrame(t6_pane, text=' 🔍 搜索 IP 文档 (DocNav) → 下载到 ip_docs/docnav/ ')
    t6_pane.add(t6_dl_frame, weight=1)
    t6_dl_frame.grid_rowconfigure(1, weight=1)  # Treeview 行可拉伸
    t6_dl_frame.grid_columnconfigure(0, weight=1)
    t6_dl_frame.grid_columnconfigure(1, weight=1)

    t6_dl_kw = tk.StringVar()
    t6_dl_entry = ttk.Entry(t6_dl_frame, textvariable=t6_dl_kw, font=(M, 12))
    t6_dl_entry.grid(row=0, column=0, sticky='ew', padx=14, pady=(8, 4))
    t6_dl_entry.bind('<Return>', lambda e: _t6_do_docnav_search())

    t6_dl_btn_frame = ttk.Frame(t6_dl_frame, style='TFrame')
    t6_dl_btn_frame.grid(row=0, column=1, sticky='ew', padx=(0, 14), pady=(8, 4))

    ttk.Button(t6_dl_btn_frame, text='🔍 搜索 DocNav',
               command=lambda: _t6_do_docnav_search(),
               style='Accent.TButton').pack(side='left', padx=(0, 8))
    ttk.Button(t6_dl_btn_frame, text='📥 下载选中',
               command=lambda: _t6_download_selected(),
               style='Success.TButton').pack(side='left', padx=(0, 8))
    ttk.Button(t6_dl_btn_frame, text='📥 下载全部',
               command=lambda: _t6_download_all(),
               style='Normal.TButton').pack(side='left')

    # ── 搜索结果列表 (docID + title) ──
    t6_dl_tree = ttk.Treeview(t6_dl_frame, columns=('docid', 'title'),
                              show='headings', selectmode='extended',
                              style='Treeview')
    t6_dl_tree.heading('docid', text='Doc ID')
    t6_dl_tree.heading('title', text='文档标题')
    t6_dl_tree.column('docid', width=120, minwidth=80)
    t6_dl_tree.column('title', width=520, minwidth=200)
    t6_dl_tree.grid(row=1, column=0, columnspan=2, sticky='nsew',
                    padx=14, pady=(4, 4))

    t6_dl_scroll = ttk.Scrollbar(t6_dl_frame, orient='vertical',
                                 command=t6_dl_tree.yview)
    t6_dl_scroll.grid(row=1, column=2, sticky='ns', pady=(4, 4))
    t6_dl_tree.configure(yscrollcommand=t6_dl_scroll.set)

    # ── 下载状态 ──
    t6_dl_progress = ttk.Progressbar(t6_dl_frame, mode='determinate', length=400)
    t6_dl_progress.grid(row=2, column=0, columnspan=2, sticky='ew',
                        padx=14, pady=(4, 2))
    t6_dl_progress.grid_remove()  # 默认隐藏

    t6_dl_status = tk.StringVar(value='输入关键词搜索 DocNav 数据库')
    ttk.Label(t6_dl_frame, textvariable=t6_dl_status,
              foreground=C['sub'], font=(F, 9)).grid(
        row=3, column=0, columnspan=2, sticky='w', padx=16, pady=(2, 8))

    # ── 内部状态 ──
    t6_dl_results = []  # 当前搜索结果 [{docID, title, downloadURL}, ...]

    def _t6_do_docnav_search():
        """智能搜索: 关键词 → IP映射表扩展 → DocNav 数据库"""
        kw = t6_dl_kw.get().strip()
        t6_dl_tree.delete(*t6_dl_tree.get_children())
        t6_dl_results.clear()

        if not kw:
            t6_dl_status.set('请输入 IP 名称，如 CAN / Ethernet / PCIe / AXI / DMA ...')
            return

        # 优先从 app_config 读取 DocNav 路径
        xml_path = _app_xdocs() or find_xdocs_xml()[0]
        if not xml_path:
            t6_dl_status.set('❌ 未找到 DocNav 数据库, 请到 ⚙设置 Tab 添加 DocNav 路径')
            messagebox.showwarning('未找到 DocNav',
                '请先安装 AMD/Xilinx DocNav 工具,\n'
                '或到 ⚙设置 Tab 添加 DocNav 安装目录\n'
                '(包含 resources/xdocs.xml 的文件夹)')
            return

        # 智能关键词扩展
        expanded_kws = _t6_expand_keyword(kw)
        t6_dl_status.set(f'⏳ 正在搜索 "{kw}" (扩展: {",".join(expanded_kws[:6])}) ...')

        def _bg():
            nonlocal t6_dl_results
            try:
                all_docs = {}
                for ekw in expanded_kws:
                    results = search_docs_compat(ekw, xml_path)
                    for d in results:
                        if d['docID'] not in all_docs:
                            all_docs[d['docID']] = d
                t6_dl_results = list(all_docs.values())
            except Exception as e:
                root.after(0, lambda: t6_dl_status.set(f'❌ 搜索出错: {str(e)[:60]}'))
                return
            root.after(0, _fill_results)

        threading.Thread(target=_bg, daemon=True).start()

    def _fill_results():
        tree = t6_dl_tree
        for d in t6_dl_results:
            title_text = d['title'][:100] if d['title'] else ''
            tree.insert('', 'end', values=(d['docID'], f'{title_text} ({d["docID"]})' if title_text else d['docID']),
                       iid=d['docID'])
        n = len(t6_dl_results)
        t6_dl_status.set(f'找到 {n} 篇文档  ·  勾选后点击"下载选中"或"下载全部"')

    def _t6_download_all():
        """下载全部搜索结果"""
        if not t6_dl_results:
            messagebox.showinfo('提示', '请先搜索文档')
            return
        _t6_do_download(t6_dl_results)

    def _t6_download_selected():
        """下载选中的文档"""
        sel = t6_dl_tree.selection()
        if not sel:
            messagebox.showinfo('提示', '请先勾选要下载的文档 (可多选)')
            return
        to_dl = [d for d in t6_dl_results if d['docID'] in sel]
        if not to_dl:
            return
        _t6_do_download(to_dl)

    def _t6_do_download(docs_to_dl):
        """执行下载, 同时保存标题映射到 _meta.json"""
        output_dir = os.path.join(_PROJECT_ROOT, 'ip_docs', 'docnav')
        os.makedirs(output_dir, exist_ok=True)

        total = len(docs_to_dl)
        t6_dl_progress.config(maximum=total, value=0)
        t6_dl_progress.grid()
        t6_dl_status.set(f'⏳ 下载中 0/{total} ...')

        success_count = [0]
        fail_count = [0]
        title_map = {}  # {docID: title}

        def _bg():
            # 先加载已有映射
            meta_file = os.path.join(output_dir, '_meta.json')
            if os.path.exists(meta_file):
                try:
                    with open(meta_file, 'r', encoding='utf-8') as f:
                        title_map.update(json.load(f))
                except Exception:
                    pass

            for i, doc in enumerate(docs_to_dl):
                key = doc['docID']
                # Compat dict: prefer downloadURL, fallback to url
                url = doc.get('downloadURL') or doc.get('url') or ''
                title_map[key] = doc.get('title', '')
                output_path = os.path.join(output_dir, f'{key}.pdf')

                # Smart download: direct URL fails -> AMD khub API fallback
                ok, msg = download_pdf_smart(url, output_path, doc_id=key)
                if ok:
                    success_count[0] += 1
                else:
                    fail_count[0] += 1

                # 每下载一个就即时保存映射 (防中途崩溃丢失)
                try:
                    with open(meta_file, 'w', encoding='utf-8') as f:
                        json.dump(title_map, f, indent=2, ensure_ascii=False)
                except Exception:
                    pass

                # 更新 UI
                cur = i + 1
                root.after(0, lambda c=cur, s=success_count[0], f=fail_count[0],
                                  m=msg, k=key: (
                    t6_dl_progress.config(value=c),
                    t6_dl_status.set(
                        f'⏳ [{c}/{total}]  {k}  {"✓" if "成功" in m or "已存在" in m else "✗"} {m}'),
                ))

            # 完成
            root.after(0, lambda: (
                t6_dl_progress.config(value=total),
                t6_dl_status.set(
                    f'✅ 下载完成! 成功 {success_count[0]}, 失败 {fail_count[0]}  '
                    f'→ {output_dir}'),
                t6_dl_progress.grid_remove(),
                _t6_refresh_offline(),
            ))

        threading.Thread(target=_bg, daemon=True).start()

    # ── 标题映射加载 ──
    def _t6_load_title_map():
        """从 ip_docs/docnav/_meta.json 加载 {docID: title}"""
        meta_file = os.path.join(_DOC_DIR, 'docnav', '_meta.json')
        if os.path.exists(meta_file):
            try:
                with open(meta_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def _t6_display_name(doc):
        """组装显示名: '文档'列=docID, '标题'列='CAN LogiCORE IP Product Guide (PG096)'"""
        stem = os.path.splitext(doc['name'])[0]
        title_map = _t6_load_title_map()
        display_title = title_map.get(stem, '') or title_map.get(doc['name'], '')
        if display_title:
            return (stem, f'{display_title} ({stem})')
        # 无标题映射: 显示 docID + 路径
        return (stem, f'{stem} ({doc["dir"]})')

    def _t6_refresh_offline():
        """刷新离线 PDF 搜索列表"""
        nonlocal t6_all_docs
        t6_all_docs = _scan_pdfs(_DOC_DIR)
        t6_status.set(f'已索引 {len(t6_all_docs)} 个 PDF  ·  输入关键词搜索')
        t6_tree.delete(*t6_tree.get_children())
        for d in t6_all_docs:
            name, title = _t6_display_name(d)
            t6_tree.insert('', 'end', values=(name, title), iid=d['path'])

    def _t6_open_dl(event=None):
        """双击搜索结果: 如果已下载则打开, 否则下载"""
        sel = t6_dl_tree.selection()
        if not sel:
            return
        doc_id = sel[0]
        output_path = os.path.join(_PROJECT_ROOT, 'ip_docs', 'docnav', f'{doc_id}.pdf')
        if os.path.isfile(output_path) and os.path.getsize(output_path) > 0:
            try:
                os.startfile(output_path) if _sys.platform == 'win32' else subprocess.Popen(['xdg-open', output_path])
            except Exception as e:
                messagebox.showerror('打开失败', str(e))
        else:
            # 未下载, 自动下载
            to_dl = [d for d in t6_dl_results if d['docID'] == doc_id]
            if to_dl:
                _t6_do_download(to_dl)
    t6_dl_tree.bind('<Double-Button-1>', _t6_open_dl)

    # ══════════════════════════════════════
