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

    # TAB 7 — FPGA 计算器


    # ══════════════════════════════════════

    # TAB 7 — FPGA 计算器

    # ══════════════════════════════════════

    t7 = ttk.Frame(nb, style='TFrame')

    nb.add(t7, text='🧮 计算器')

    t7.grid_rowconfigure(1, weight=1)

    t7.grid_columnconfigure(0, weight=1)


    calc_nb = ttk.Notebook(t7)

    calc_nb.grid(row=1, column=0, sticky='nsew', padx=8, pady=(4, 8))


    # --- 公共 UI 工厂 ---

    def _mk_in(parent, text, var, r, c, unit='', w=12):

        # 列分配: c=0 -> 0,1,2,3   c=1 -> 4,5,6,7

        #        (label, entry, spacer, unit) 避免与下一组列冲突

        col = c * 4

        ttk.Label(parent, text=text, font=(F, 10)).grid(

            row=r, column=col, sticky='w', padx=(14, 4), pady=3)

        e = ttk.Entry(parent, textvariable=var, font=(M, 10), width=w)

        e.grid(row=r, column=col + 1, sticky='w', padx=(0, 4), pady=3)

        if unit:

            # 单位 label 与 Entry 之间加 12px 间隔 (用户要求: 数字与单位 M/bit 不要贴一起)

            ttk.Label(parent, text=unit, foreground=C['sub'],

                      font=(F, 9)).grid(row=r, column=col + 2,

                      sticky='w', padx=(12, 14), pady=3)

        return e


    def _mk_out(parent, text, var, r, c=0):

        col = c * 4

        ttk.Label(parent, text=text, font=(F, 10)).grid(

            row=r, column=col, sticky='w', padx=(14, 4), pady=3)

        # 结果值与名称之间也加 12px 间隔, 保持视觉一致

        ttk.Label(parent, textvariable=var, font=(M, 10, 'bold'),

                  foreground=C['blue']).grid(

            row=r, column=col + 1, sticky='w', padx=(12, 14), pady=3)


    # ═══════════════════════════════════

    # 子页 1 — FIFO 深度计算

    # ═══════════════════════════════════

    c1 = ttk.Frame(calc_nb, style='TFrame')

    calc_nb.add(c1, text='  FIFO 深度  ')

    c1.grid_columnconfigure(0, weight=1)


    f1i = ttk.LabelFrame(c1, text=' 输入参数 ', )

    f1i.grid(row=0, column=0, sticky='ew', padx=10, pady=(8, 4))


    v_fw, v_fr = tk.StringVar(value='100'), tk.StringVar(value='80')

    v_ww, v_rw = tk.StringVar(value='32'), tk.StringVar(value='32')

    v_burst = tk.StringVar(value='128')


    _mk_in(f1i, '写时钟频率',   v_fw,    0, 0, 'MHz')

    _mk_in(f1i, '读时钟频率',   v_fr,    1, 0, 'MHz')

    _mk_in(f1i, '写数据位宽',   v_ww,    0, 1, 'bit')

    _mk_in(f1i, '读数据位宽',   v_rw,    1, 1, 'bit')

    _mk_in(f1i, '突发长度',     v_burst, 2, 0, '次写')


    f1o = ttk.LabelFrame(c1, text=' 结果 ', )

    f1o.grid(row=1, column=0, sticky='ew', padx=10, pady=4)

    v_dmin, v_dsafe, v_rate = tk.StringVar(value='—'), tk.StringVar(value='—'), tk.StringVar(value='—')

    _mk_out(f1o, '最小深度',       v_dmin,  0)

    _mk_out(f1o, '推荐深度 (+20%)', v_dsafe, 1)

    _mk_out(f1o, '读写速率比',     v_rate,  2)


    def _calc_fifo_depth(*_):

        try:

            fw, fr = float(v_fw.get()), float(v_fr.get())

            ww, rw = float(v_ww.get()), float(v_rw.get())

            burst = float(v_burst.get())

            if min(fw, fr, ww, rw, burst) <= 0: raise ValueError

        except ValueError:

            v_dmin.set('输入无效'); v_dsafe.set('—'); v_rate.set('—'); return

        r = (fw * ww) / (fr * rw)

        if r <= 1:

            v_dmin.set('1'); v_rate.set(f'{r:.2f} (读 ≥ 写，无积压)')

        else:

            d = max(1, int(burst * (1 - 1 / r)) + 1)

            v_dmin.set(str(d)); v_rate.set(f'{r:.2f} (写快于读)')

        v_dsafe.set(str(max(4, int(int(v_dmin.get()) * 1.2 + 0.5))))


    for sv in (v_fw, v_fr, v_ww, v_rw, v_burst):

        sv.trace_add('write', _calc_fifo_depth)

    _calc_fifo_depth()


    # ═══════════════════════════════════

    # 子页 2 — FIFO 用量计算

    # ═══════════════════════════════════

    c2 = ttk.Frame(calc_nb, style='TFrame')

    calc_nb.add(c2, text='  FIFO 用量  ')

    c2.grid_columnconfigure(0, weight=1)


    f2i = ttk.LabelFrame(c2, text=' 输入参数 ', )

    f2i.grid(row=0, column=0, sticky='ew', padx=10, pady=(8, 4))


    v_depth  = tk.StringVar(value='512')

    v_wcnt   = tk.StringVar(value='0')

    v_rcnt   = tk.StringVar(value='0')


    _mk_in(f2i, 'FIFO 总深度', v_depth, 0, 0, '条目')

    _mk_in(f2i, '已写入计数', v_wcnt,  1, 0, '次')

    _mk_in(f2i, '已读出计数', v_rcnt,  2, 0, '次')


    f2o = ttk.LabelFrame(c2, text=' 结果 ', )

    f2o.grid(row=1, column=0, sticky='ew', padx=10, pady=4)

    v_used, v_free, v_pct, v_flag = (tk.StringVar(value='—') for _ in range(4))

    _mk_out(f2o, '已用条目',   v_used, 0)

    _mk_out(f2o, '空闲条目',   v_free, 1)

    _mk_out(f2o, '使用率',     v_pct,  2)

    _mk_out(f2o, '状态标志',   v_flag, 3)


    def _calc_fifo_usage(*_):

        try:

            d = int(v_depth.get())

            w = int(v_wcnt.get())

            r = int(v_rcnt.get())

            if d <= 0: raise ValueError

        except ValueError:

            v_used.set('输入无效'); v_free.set('—'); v_pct.set('—'); v_flag.set('—'); return

        used = max(0, w - r)

        if used > d: used = d

        free = d - used

        pct = used / d * 100

        v_used.set(str(used)); v_free.set(str(free)); v_pct.set(f'{pct:.1f} %')

        if used == 0:       v_flag.set('Empty (空)')

        elif used == d:     v_flag.set('Full (满)')

        elif pct >= 90:     v_flag.set(f'Almost-Full (将满, {pct:.0f}%)')

        elif pct <= 10:     v_flag.set(f'Almost-Empty (将空, {pct:.0f}%)')

        else:               v_flag.set('正常')


    for sv in (v_depth, v_wcnt, v_rcnt):

        sv.trace_add('write', _calc_fifo_usage)

    _calc_fifo_usage()


    # ═══════════════════════════════════

    # 子页 3 — 时钟换算

    # ═══════════════════════════════════

    c3 = ttk.Frame(calc_nb, style='TFrame')

    calc_nb.add(c3, text='  时钟换算  ')

    c3.grid_columnconfigure(0, weight=1)


    f3i = ttk.LabelFrame(c3, text=' 输入 (二选一) ', )

    f3i.grid(row=0, column=0, sticky='ew', padx=10, pady=(8, 4))


    v_fmhz   = tk.StringVar(value='100')

    v_period = tk.StringVar(value='10.000')


    _mk_in(f3i, '频率',      v_fmhz,   0, 0, 'MHz')

    _mk_in(f3i, '周期',      v_period, 1, 0, 'ns')


    f3o = ttk.LabelFrame(c3, text=' 结果 ', )

    f3o.grid(row=1, column=0, sticky='ew', padx=10, pady=4)

    v_fkhz, v_perps, v_perus = tk.StringVar(value='—'), tk.StringVar(value='—'), tk.StringVar(value='—')

    _mk_out(f3o, '频率',       v_fkhz,   0)

    _mk_out(f3o, '周期',       v_perps,  1)

    _mk_out(f3o, '周期',       v_perus,  2)


    def _calc_clk_from_freq(*_):

        try:

            fmhz = float(v_fmhz.get())

            if fmhz <= 0: raise ValueError

            ps = 1e6 / fmhz

            v_period.set(f'{ps / 1000:.3f}')

            v_fkhz.set(f'{fmhz:.3f} MHz  =  {fmhz * 1e3:.1f} KHz  =  {fmhz / 1e3:.4f} GHz')

            v_perps.set(f'{ps:.3f} ps')

            v_perus.set(f'{ps / 1e6:.6f} μs')

        except ValueError:

            v_fkhz.set('—'); v_perps.set('—'); v_perus.set('—')


    def _calc_clk_from_period(*_):

        try:

            pns = float(v_period.get())

            if pns <= 0: raise ValueError

            fmhz = 1e3 / pns

            v_fmhz.set(f'{fmhz:.3f}')

            v_fkhz.set(f'{fmhz:.3f} MHz  =  {fmhz * 1e3:.1f} KHz  =  {fmhz / 1e3:.4f} GHz')

            v_perps.set(f'{pns * 1e3:.3f} ps')

            v_perus.set(f'{pns / 1e3:.6f} μs')

        except ValueError:

            v_fkhz.set('—'); v_perps.set('—'); v_perus.set('—')


    v_fmhz.trace_add('write', lambda *_: _calc_clk_from_freq())

    v_period.trace_add('write', lambda *_: _calc_clk_from_period())

    _calc_clk_from_freq()


    # 常见频率参考

    f3r = ttk.LabelFrame(c3, text=' 常见 FPGA 时钟参考 ', )

    f3r.grid(row=2, column=0, sticky='nsew', padx=10, pady=4)

    refs = [

        ('100 MHz  (AXI4-Lite / 常用)',  '10.000 ns'),

        ('125 MHz  (Gigabit Ethernet)',   '8.000 ns'),

        ('150 MHz  (AXI4 常用)',          '6.667 ns'),

        ('200 MHz  (DDR3/4 控制器)',      '5.000 ns'),

        ('250 MHz  (高速 AXI4-Stream)',   '4.000 ns'),

        ('300 MHz  (UltraScale 典型)',     '3.333 ns'),

        ('27 MHz   (视频像素时钟)',        '37.037 ns'),

        ('148.5 MHz (1080p60 像素时钟)',   '6.734 ns'),

    ]

    for i, (f, p) in enumerate(refs):

        ttk.Label(f3r, text=f'{f:35s}', font=(M, 9),

                  foreground=C['sub']).grid(row=i, column=0, sticky='w',

                  padx=(14, 4), pady=1)

        ttk.Label(f3r, text=p, font=(M, 9),

                  foreground=C['sub']).grid(row=i, column=1, sticky='w',

                  padx=(0, 14), pady=1)


    # ═══════════════════════════════════

    # 子页 4 — 位宽 / 定点数换算

    # ═══════════════════════════════════

    c4 = ttk.Frame(calc_nb, style='TFrame')

    calc_nb.add(c4, text='  位宽/定点  ')

    c4.grid_columnconfigure(0, weight=1)


    f4i = ttk.LabelFrame(c4, text=' 位宽与符号 ', )

    f4i.grid(row=0, column=0, sticky='ew', padx=10, pady=(8, 4))


    v_bits  = tk.StringVar(value='16')

    v_signed = tk.BooleanVar(value=True)

    _mk_in(f4i, '位宽', v_bits, 0, 0, 'bit')

    ttk.Checkbutton(f4i, text='有符号 (signed)', variable=v_signed,

                    style='TCheckbutton').grid(row=0, column=3,

                    sticky='w', padx=(0, 14), pady=3)


    f4o = ttk.LabelFrame(c4, text=' 整数范围 ', )

    f4o.grid(row=1, column=0, sticky='ew', padx=10, pady=4)

    v_min, v_max, v_hexmin, v_hexmax = (tk.StringVar(value='—') for _ in range(4))

    _mk_out(f4o, 'Min (十进制)', v_min,    0)

    _mk_out(f4o, 'Max (十进制)', v_max,    1)

    _mk_out(f4o, 'Min (Hex)',   v_hexmin, 2)

    _mk_out(f4o, 'Max (Hex)',   v_hexmax, 3)


    def _calc_bitwidth(*_):

        try:

            n = int(v_bits.get())

            if n <= 0 or n > 64: raise ValueError

        except ValueError:

            v_min.set('输入无效'); v_max.set('—'); v_hexmin.set('—'); v_hexmax.set('—'); return

        if v_signed.get():

            lo, hi = -(1 << (n - 1)), (1 << (n - 1)) - 1

        else:

            lo, hi = 0, (1 << n) - 1

        v_min.set(str(lo)); v_max.set(str(hi))

        v_hexmin.set(hex(lo & ((1 << n) - 1))); v_hexmax.set(hex(hi))


    v_bits.trace_add('write', _calc_bitwidth)

    v_signed.trace_add('write', lambda *_: _calc_bitwidth())

    _calc_bitwidth()


    # 定点数 Qm.n 换算

    f4q = ttk.LabelFrame(c4, text=' 定点数 Qm.n 换算 ', )

    f4q.grid(row=2, column=0, sticky='nsew', padx=10, pady=4)


    v_qm = tk.StringVar(value='1')

    v_qn = tk.StringVar(value='15')

    v_qval = tk.StringVar(value='0')

    _mk_in(f4q, '整数位 m',  v_qm,   0, 0)

    _mk_in(f4q, '小数位 n',  v_qn,   0, 1)

    _mk_in(f4q, '定点整数值', v_qval, 1, 0, 'Q 格式整数')


    v_float, v_res = tk.StringVar(value='—'), tk.StringVar(value='—')

    _mk_out(f4q, '浮点值',      v_float, 2)

    _mk_out(f4q, '分辨率 (LSB)', v_res,   3)


    def _calc_fixedpt(*_):

        try:

            m = int(v_qm.get())

            n = int(v_qn.get())

            ival = int(v_qval.get())

            if m < 1 or n < 1: raise ValueError

        except ValueError:

            v_float.set('输入无效'); v_res.set('—'); return

        total = m + n

        fval = ival / (1 << n)

        lsb = 1.0 / (1 << n)

        v_float.set(f'{fval:.9f}')

        v_res.set(f'1 / 2^{n} = {lsb:.9f}')


    for sv in (v_qm, v_qn, v_qval):

        sv.trace_add('write', _calc_fixedpt)

    _calc_fixedpt()


    # ═══════════════════════════════════

    # 子页 5 — AXI DDR 带宽估算

    # ═══════════════════════════════════

    c5 = ttk.Frame(calc_nb, style='TFrame')

    calc_nb.add(c5, text='  DDR 带宽  ')

    c5.grid_columnconfigure(0, weight=1)


    f5i = ttk.LabelFrame(c5, text=' 输入参数 ', )

    f5i.grid(row=0, column=0, sticky='ew', padx=10, pady=(8, 4))


    v_bw   = tk.StringVar(value='64')

    v_dclk = tk.StringVar(value='200')

    v_eff  = tk.StringVar(value='80')


    _mk_in(f5i, '数据位宽',   v_bw,   0, 0, 'bit')

    _mk_in(f5i, 'DDR 时钟频率', v_dclk, 1, 0, 'MHz')

    _mk_in(f5i, '效率系数',   v_eff,  2, 0, '%')


    f5o = ttk.LabelFrame(c5, text=' 结果 ', )

    f5o.grid(row=1, column=0, sticky='ew', padx=10, pady=4)

    v_raw, v_effbw, v_gb = tk.StringVar(value='—'), tk.StringVar(value='—'), tk.StringVar(value='—')

    _mk_out(f5o, '理论峰值带宽',   v_raw,   0)

    _mk_out(f5o, '有效带宽',       v_effbw, 1)

    _mk_out(f5o, '有效带宽',       v_gb,    2)


    def _calc_ddr_bw(*_):

        try:

            bw  = float(v_bw.get())

            clk = float(v_dclk.get())

            eff = float(v_eff.get())

            if min(bw, clk, eff) <= 0: raise ValueError

        except ValueError:

            v_raw.set('输入无效'); v_effbw.set('—'); v_gb.set('—'); return

        raw_mb = bw / 8 * clk * 2  # DDR: ×2

        eff_mb = raw_mb * eff / 100

        v_raw.set(f'{raw_mb:.1f} MB/s')

        v_effbw.set(f'{eff_mb:.1f} MB/s')

        v_gb.set(f'{eff_mb / 1024:.2f} GB/s')


    for sv in (v_bw, v_dclk, v_eff):

        sv.trace_add('write', _calc_ddr_bw)

    _calc_ddr_bw()


    # ═══════════════════════════════════

    # 子页 6 — BRAM / DSP / LUT 估算

    # ═══════════════════════════════════

    c6 = ttk.Frame(calc_nb, style='TFrame')

    calc_nb.add(c6, text='  资源估算  ')

    c6.grid_columnconfigure(0, weight=1)


    # BRAM

    f6b = ttk.LabelFrame(c6, text=' BRAM 估算 (7 系列) ', )

    f6b.grid(row=0, column=0, sticky='ew', padx=10, pady=(8, 4))


    v_mdepth = tk.StringVar(value='1024')

    v_mwidth = tk.StringVar(value='32')

    _mk_in(f6b, '存储深度', v_mdepth, 0, 0, 'words')

    _mk_in(f6b, '数据位宽', v_mwidth, 0, 1, 'bit')


    v_b36, v_b18, v_bits_used = tk.StringVar(value='—'), tk.StringVar(value='—'), tk.StringVar(value='—')

    _mk_out(f6b, 'BRAM 36Kb',  v_b36, 1)

    _mk_out(f6b, 'BRAM 18Kb',  v_b18, 2)

    _mk_out(f6b, '总存储量',   v_bits_used, 3)


    def _calc_bram(*_):

        try:

            d = int(v_mdepth.get())

            w = int(v_mwidth.get())

            if d <= 0 or w <= 0: raise ValueError

        except ValueError:

            v_b36.set('—'); v_b18.set('—'); v_bits_used.set('—'); return

        total_bits = d * w

        # 按 36Kb 优先

        primitives = []

        for pbits, name in [(36864, '36Kb'), (18432, '18Kb')]:

            for cfg_w in [72, 36, 18, 9, 4, 2, 1]:

                cfg_d = pbits // cfg_w

                if cfg_d >= min(512, d) and cfg_w >= w:

                    n_prims = (d + cfg_d - 1) // cfg_d

                    primitives.append((n_prims, name, pbits))

                    break

        if not primitives:

            v_b36.set('无法实现'); v_b18.set('—'); v_bits_used.set(f'{total_bits} bits'); return


        n36 = sum(p[0] for p in primitives if '36' in p[1])

        n18 = sum(p[0] for p in primitives if '18' in p[1])

        v_b36.set(str(n36)); v_b18.set(str(n18))

        v_bits_used.set(f'{total_bits} bits  ({total_bits / 1024:.1f} Kb)')


    v_mdepth.trace_add('write', _calc_bram)

    v_mwidth.trace_add('write', _calc_bram)

    _calc_bram()


    # DSP

    f6d = ttk.LabelFrame(c6, text=' DSP48 估算 (7 系列) ', )

    f6d.grid(row=1, column=0, sticky='ew', padx=10, pady=4)


    v_ma = tk.StringVar(value='25')

    v_mb = tk.StringVar(value='18')

    _mk_in(f6d, '乘数 A 位宽', v_ma, 0, 0, 'bit')

    _mk_in(f6d, '乘数 B 位宽', v_mb, 0, 1, 'bit')


    v_dsp_cnt = tk.StringVar(value='—')

    _mk_out(f6d, '所需 DSP48E1', v_dsp_cnt, 1)


    def _calc_dsp(*_):

        try:

            a = int(v_ma.get()); b = int(v_mb.get())

            if a <= 0 or b <= 0: raise ValueError

        except ValueError:

            v_dsp_cnt.set('—'); return

        # DSP48E1: 25×18 乘法器

        n_a = (a + 24) // 25

        n_b = (b + 17) // 18

        v_dsp_cnt.set(str(n_a * n_b))


    v_ma.trace_add('write', _calc_dsp)

    v_mb.trace_add('write', _calc_dsp)

    _calc_dsp()


    # LUT 粗略估算

    f6l = ttk.LabelFrame(c6, text=' 粗略 LUT 估算 ', )

    f6l.grid(row=2, column=0, sticky='nsew', padx=10, pady=4)


    v_lut_bram  = tk.StringVar(value='0')

    v_lut_dsp   = tk.StringVar(value='0')

    v_lut_regs  = tk.StringVar(value='1000')

    _mk_in(f6l, 'BRAM 数量',  v_lut_bram, 0, 0)

    _mk_in(f6l, 'DSP 数量',   v_lut_dsp,  0, 1)

    _mk_in(f6l, '寄存器数',   v_lut_regs, 1, 0, 'approx')


    v_lut_total = tk.StringVar(value='—')

    _mk_out(f6l, '预估 LUT 总数', v_lut_total, 2)


    def _calc_lut(*_):

        try:

            nb = int(v_lut_bram.get()); nd = int(v_lut_dsp.get()); nr = int(v_lut_regs.get())

            if min(nb, nd, nr) < 0: raise ValueError

        except ValueError:

            v_lut_total.set('—'); return

        # BRAM: 每个约消耗 10 LUT (控制逻辑)

        # DSP:  每个约消耗 150 LUT (旁路逻辑 + 互连)

        # 寄存器: ~0.7 LUT / reg (粗略，一个 LUT 可做 2 个 FF 的简单逻辑)

        total = nb * 10 + nd * 150 + nr * 0.7

        v_lut_total.set(f'{int(total + 0.5):,}  LUT')


    for sv in (v_lut_bram, v_lut_dsp, v_lut_regs):

        sv.trace_add('write', _calc_lut)

    _calc_lut()


    # ══════════════════════════════════════

