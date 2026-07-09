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

    # TAB 11 — 网络助手
    # ══════════════════════════════════════
    import socket as _socket
    import time as _time
    import struct as _struct

    t11 = ttk.Frame(nb, style='TFrame')
    nb.add(t11, text='🌐 网络助手')
    t11.grid_rowconfigure(0, weight=0)  # 网络配置 (网卡+流列表)
    t11.grid_rowconfigure(1, weight=1)  # 收发日志 (主显示区, 按钮行已合并到日志框内)
    t11.grid_columnconfigure(0, weight=1)

    # --- 网卡枚举 ---
    def _t11_list_ips():
        """枚举本机所有非环回网卡, 返回 '名称 — IP' 格式列表, 方便识别"""
        items = []

        if _sys.platform == 'win32':
            # ── Windows: 多策略获取适配器名+IP ──
            _win_seen_ips = set()

            # 策略1: ipconfig (直接指定 gbk 编码 + errors=replace)
            try:
                r = subprocess.run(['ipconfig'], capture_output=True,
                                   encoding='gbk', errors='replace', timeout=5)
                lines = r.stdout.split('\n')
                adapter_name = ''
                for line in lines:
                    line = line.strip()
                    # 适配器行: 必须含 "adapter" 或 "适配器"
                    if ('adapter' in line.lower() or '适配器' in line) and line.endswith(':'):
                        # 去掉 "...adapter " 或 "...适配器 " 前缀, 再去掉冒号
                        name = re.sub(r'^.*(?:适配器|adapter)\s+', '', line, flags=re.IGNORECASE)
                        name = re.sub(r'\s*:+\s*$', '', name)
                        if name.strip():
                            adapter_name = name.strip()
                        continue
                    # 匹配 IPv4
                    m = re.search(r'(?:IPv4|IP\s*(?:Address|地址))[^:]*:\s*(\d+\.\d+\.\d+\.\d+)', line)
                    if m and adapter_name:
                        ip = m.group(1)
                        if not ip.startswith('127.') and ip not in _win_seen_ips:
                            _win_seen_ips.add(ip)
                            items.append(f'{adapter_name}  —  {ip}')
            except Exception:
                pass

            # 策略2: netsh (更通用的 Windows 网卡查询)
            if not items:
                try:
                    r = subprocess.run(
                        ['netsh', 'interface', 'ip', 'show', 'config'],
                        capture_output=True, encoding='gbk', errors='replace', timeout=10)
                    lines = r.stdout.split('\n')
                    adapter_name = ''
                    for line in lines:
                        line = line.strip()
                        # 检测接口名: 以 '"' 包裹且有 IP 的行之前
                        m = re.match(r'^[^"]*"([^"]+)"', line)
                        if m:
                            adapter_name = m.group(1).strip()
                        # 检测 IP 地址
                        m = re.search(r'IP\s*(?:地址|Address)[^:]*:\s*(\d+\.\d+\.\d+\.\d+)', line)
                        if m and adapter_name:
                            ip = m.group(1)
                            if not ip.startswith('127.') and ip not in _win_seen_ips:
                                _win_seen_ips.add(ip)
                                items.append(f'{adapter_name}  —  {ip}')
                except Exception:
                    pass

            # 策略3: wmic (万能 Windows 管理接口)
            if not items:
                try:
                    r = subprocess.run(
                        ['wmic', 'nicconfig', 'where', 'IPEnabled=TRUE',
                         'get', 'Description,IPAddress', '/format:list'],
                        capture_output=True, encoding='gbk', errors='replace', timeout=10)
                    # 按空行分隔每个适配器
                    blocks = re.split(r'\n\s*\n', r.stdout)
                    for block in blocks:
                        desc_m = re.search(r'Description\s*=\s*(.+?)\s*$', block, re.MULTILINE)
                        ip_m = re.search(r'IPAddress\s*=\s*\{?"?(\d+\.\d+\.\d+\.\d+)', block, re.MULTILINE)
                        if desc_m and ip_m:
                            name = desc_m.group(1).strip()
                            ip = ip_m.group(1)
                            if not ip.startswith('127.') and ip not in _win_seen_ips:
                                _win_seen_ips.add(ip)
                                items.append(f'{name}  —  {ip}')
                except Exception:
                    pass
        else:
            # ── Linux/macOS: 解析 ip addr / ifconfig, 提取接口名 + IPv4 ──
            iface_ip_list = []  # [(iface_name, ip), ...]

            # 策略1: ip addr (Linux 现代标配)
            try:
                r = subprocess.run(['ip', 'addr'], capture_output=True,
                                   text=True, timeout=5)
                current_iface = ''
                for line in r.stdout.split('\n'):
                    line = line.rstrip()
                    m = re.match(r'^\d+:\s+(\S+?)(?:@\S+)?:', line)
                    if m:
                        current_iface = m.group(1)  # 去掉 veth 的 @ifN 后缀
                        continue
                    m = re.search(r'inet\s+(\d+\.\d+\.\d+\.\d+)', line)
                    if m and current_iface and current_iface != 'lo':
                        ip = m.group(1)
                        if not ip.startswith('127.'):
                            iface_ip_list.append((current_iface, ip))
            except Exception:
                pass

            # 策略2: ifconfig (macOS / 某些 Linux 旧发行版)
            if not iface_ip_list:
                try:
                    r = subprocess.run(['ifconfig'], capture_output=True,
                                       text=True, timeout=5)
                    current_iface = ''
                    for line in r.stdout.split('\n'):
                        # 接口行: 非缩进, 以字母开头, 格式 "eth0: flags=..."
                        m = re.match(r'^(\S+?):\s+flags=', line)
                        if m:
                            current_iface = m.group(1)
                            continue
                        # inet 行 (缩进)
                        m = re.search(r'inet\s+(\d+\.\d+\.\d+\.\d+)', line)
                        if m and current_iface and current_iface != 'lo':
                            ip = m.group(1)
                            if not ip.startswith('127.'):
                                iface_ip_list.append((current_iface, ip))
                except Exception:
                    pass

            for iface, ip in iface_ip_list:
                label = f'{iface}  —  {ip}'
                if ip not in [x.split('—')[-1].strip() for x in items]:
                    items.append(label)

        # ── 兜底: socket 聚合 (可能只有 IP 没有名称) ──
        if not items:
            try:
                host = _socket.gethostname()
                for info in _socket.getaddrinfo(host, None):
                    ip = info[4][0]
                    if ip not in [x.split('—')[-1].strip() for x in items] \
                       and not ip.startswith('127.'):
                        items.append(f'{host}  —  {ip}')
            except Exception:
                pass

        return items or ['0.0.0.0 (默认)']

    def _t11_extract_ip(display_str):
        """从 'Wi-Fi  —  192.168.1.1' 提取 '192.168.1.1'"""
        m = re.search(r'(\d+\.\d+\.\d+\.\d+)', display_str or '')
        return m.group(1) if m else display_str

    # --- 原始发送 (不封装, 自定义Hex原样发出) ---
    # --- Packet.dll 发送器 (底层 API, 能发自定义 MAC 给真实网卡) ---
    _packet_loaded = False
    _packet_dll = None
    _packet_devices = []  # [(NPF_name, friendly)]  只含 NPF 设备
    _nic_guid_map = {}    # {name_lower/IP: ('guid', GUID) 或 ('name', 适配器名)}  共享映射表

    def _t11_build_guid_map():
        """构建 网卡名/IP → GUID 的映射表 (解决 Npcap/Packet desc 不准确的问题).
        调用: netsh wlan + netsh ip + Get-NetAdapter.
        返回: dict, 缓存在 _nic_guid_map 中."""
        nonlocal _nic_guid_map
        if _nic_guid_map:
            return _nic_guid_map
        _map = {}
        try:
            import subprocess as _sp
            # 策略1: netsh wlan show interfaces → Wi-Fi 名称+GUID
            r = _sp.run(['netsh', 'wlan', 'show', 'interfaces'],
                        capture_output=True, encoding='gbk', errors='replace', timeout=10)
            wlan_name = ''
            for line in r.stdout.split('\n'):
                m = re.match(r'^\s*Name\s*:\s*(.+)', line)
                if m: wlan_name = m.group(1).strip()
                m = re.match(r'^\s*GUID\s*:\s*([0-9A-Fa-f\-]+)', line)
                if m and wlan_name:
                    _map[wlan_name.lower()] = ('guid', m.group(1))
            # 策略2: netsh interface ip show config → 所有网卡 名称+IP
            r = _sp.run(['netsh', 'interface', 'ip', 'show', 'config'],
                        capture_output=True, encoding='gbk', errors='replace', timeout=10)
            current_name = ''
            for line in r.stdout.split('\n'):
                m = re.match(r'^[^"]*"([^"]+)"', line)
                if m:
                    current_name = m.group(1).strip()
                m = re.search(r'IP\s*(?:Address|地址)[^:]*:\s*(\d+\.\d+\.\d+\.\d+)', line)
                if m and current_name:
                    ip = m.group(1)
                    if not ip.startswith('127.'):
                        _map[ip] = ('name', current_name)
                        nl = current_name.lower()
                        if nl not in _map:
                            _map[nl] = ('name', current_name)
            # 策略3: Get-NetAdapter (PowerShell) → 所有网卡 Name+GUID (可靠)
            try:
                r = _sp.run(['powershell', '-NoProfile', '-Command',
                             'Get-NetAdapter | Select-Object Name, InterfaceGuid | Format-List'],
                            capture_output=True, encoding='gbk', errors='replace', timeout=10)
                ps_name = ''
                for line in r.stdout.split('\n'):
                    m = re.match(r'^Name\s*:\s*(.+)', line)
                    if m: ps_name = m.group(1).strip()
                    m = re.match(r'^InterfaceGuid\s*:\s*\{?([0-9A-Fa-f\-]{36})\}?', line)
                    if m and ps_name:
                        nl = ps_name.lower()
                        if nl not in _map:
                            _map[nl] = ('guid', m.group(1))
            except Exception:
                pass
        except Exception:
            pass
        _nic_guid_map = _map
        return _map

    def _t11_resolve_guid(nic_str, guid_map=None):
        """从用户选择的网卡字符串解析出 GUID.
        nic_str 格式: "WLAN 2  —  192.168.31.116"
        返回: GUID 字符串 (如 '805FC3E9-...') 或空字符串."""
        if guid_map is None:
            guid_map = _nic_guid_map
        if not guid_map:
            return ''
        # 提取 IP
        adapter_ip = ''
        m = re.search(r'(\d+\.\d+\.\d+\.\d+)', nic_str)
        if m:
            adapter_ip = m.group(1)
        adapter_name = nic_str.split('—')[0].strip() if '—' in nic_str else nic_str.split('-')[0].strip() if '-' in nic_str else nic_str.strip()

        target_guid = ''
        # 先查 IP
        if adapter_ip and adapter_ip in guid_map:
            entry = guid_map[adapter_ip]
            if entry[0] == 'guid':
                target_guid = entry[1]
            elif entry[0] == 'name' and entry[1].lower() in guid_map:
                e2 = guid_map[entry[1].lower()]
                if e2[0] == 'guid':
                    target_guid = e2[1]
        # 再查适配器名
        if not target_guid and adapter_name.lower() in guid_map:
            entry = guid_map[adapter_name.lower()]
            if entry[0] == 'guid':
                target_guid = entry[1]
            elif entry[0] == 'name' and entry[1].lower() in guid_map:
                e2 = guid_map[entry[1].lower()]
                if e2[0] == 'guid':
                    target_guid = e2[1]
        return target_guid

    def _t11_packet_init():
        nonlocal _packet_loaded, _packet_dll, _packet_devices, _nic_guid_map
        if _packet_loaded:
            return _packet_dll is not None
        _packet_loaded = True
        import ctypes as _ct
        from ctypes import c_char_p, c_bool, c_void_p, c_ulong, byref

        # 构建 GUID 映射表 (供 Packet 和 Npcap 共用)
        _t11_build_guid_map()

        for path in [r'C:\Windows\System32\Npcap\Packet.dll',
                     r'C:\Windows\SysWOW64\Npcap\Packet.dll',
                     'Packet.dll']:
            try:
                _packet_dll = _ct.windll.LoadLibrary(path)
                break
            except OSError:
                continue
        if not _packet_dll:
            return False

        _packet_dll.PacketGetAdapterNames.argtypes = [c_char_p, c_void_p]
        _packet_dll.PacketGetAdapterNames.restype = c_bool
        _packet_dll.PacketOpenAdapter.argtypes = [c_char_p]
        _packet_dll.PacketOpenAdapter.restype = c_void_p
        _packet_dll.PacketSendPacket.argtypes = [c_void_p, c_void_p, c_bool]
        _packet_dll.PacketSendPacket.restype = c_bool
        _packet_dll.PacketCloseAdapter.argtypes = [c_void_p]

        buf = _ct.create_string_buffer(8192)
        ulen = c_ulong(8192)
        if not _packet_dll.PacketGetAdapterNames(buf, byref(ulen)):
            return False

        raw = buf.raw[:ulen.value]
        parts = raw.split(b'\x00')
        # PacketGetAdapterNames 输出格式 (新版 Npcap):
        #   前段: NPF_name\0alt_NPF_name\0... (不靠谱, desc 可能是另一个 GUID)
        #   后段: 真正的友好名列表
        # 策略: 先收集 NPF 名, 再从后半段收集友好名, 最后用 GUID 交叉匹配 Npcap 设备列表
        npf_names = []
        friendly_candidates = []
        in_friendly_section = False
        for part in parts:
            s = part.decode('gbk', errors='replace').strip()
            if not s:
                in_friendly_section = True  # 空串后进入友好名段
                continue
            if not in_friendly_section:
                if s.startswith(r'\Device\NPF_') and 'Loopback' not in s:
                    npf_names.append(s)
            else:
                if not s.startswith(r'\Device\NPF_') and not s.startswith('WAN ') and not s.startswith('Bluetooth'):
                    friendly_candidates.append(s)

        # 从 GUID 提取函数 (支持 {GUID} 和 _GUID 两种格式)
        def _extract_guid(npf_name):
            m = re.search(r'\{([0-9A-Fa-f\-]{36})\}', npf_name)
            if m: return m.group(1).replace('-', '')
            m = re.search(r'_([0-9A-Fa-f\-]{36})$', npf_name)
            return m.group(1).replace('-', '') if m else ''

        # 构建 GUID→描述 映射 (使用已构建的 _nic_guid_map, 不加载 wpcap.dll)
        # 避免 wpcap.pcap_findalldevs 改变驱动状态导致后续 Npcap pcap_sendpacket 失败
        guid_to_desc = {}  # guid_lower → 友好描述
        for k, v in _nic_guid_map.items():
            if v[0] == 'guid':
                guid_lower = v[1].replace('-', '').lower()
                guid_to_desc[guid_lower] = k  # 先用 key (如 'wlan 2')
        # 第二轮: 用 name 类型条目替换为更好的描述 (原始大小写名称)
        for k, v in _nic_guid_map.items():
            if v[0] == 'name':
                raw_name = v[1]  # 如 'WLAN 2', 'VMware Network Adapter VMnet1'
                nl = raw_name.lower()
                if nl in _nic_guid_map and _nic_guid_map[nl][0] == 'guid':
                    guid_lower = _nic_guid_map[nl][1].replace('-', '').lower()
                    if guid_lower in guid_to_desc:
                        guid_to_desc[guid_lower] = raw_name  # 用原始名称

        # 配对: GUID 匹配优先, 失败则用 friendly_candidates 按顺序
        for idx, name in enumerate(npf_names):
            guid = _extract_guid(name)
            desc = guid_to_desc.get(guid.lower(), '')
            if not desc and idx < len(friendly_candidates):
                desc = friendly_candidates[idx]
            _packet_devices.append((name, desc))
        return len(_packet_devices) > 0

    def _t11_packet_send(data, errors_out=None):
        nonlocal _packet_dll, _packet_devices, _nic_guid_map
        import ctypes as _ct
        if not _t11_packet_init():
            if errors_out is not None: errors_out.append('Packet.dll N/A')
            return False, '', ''
        nic_str = t11_nic.get()
        hint = nic_str.split('—')[0].strip() if '—' in nic_str else nic_str.split('-')[0].strip() if '-' in nic_str else nic_str.strip()

        # 通过 GUID 映射精确找到用户选中的网卡
        target_guid = _t11_resolve_guid(nic_str, _nic_guid_map)

        al = hint.lower()
        want_wifi = any(k in al for k in ('wlan', 'wi-fi', 'wifi', 'wireless'))
        want_eth = any(k in al for k in ('以太', 'ethernet', 'eth'))

        ordered = list(_packet_devices)
        # 规范化 GUID: 去掉连字符, 用于比较
        _norm_guid = target_guid.replace('-', '').lower() if target_guid else ''
        def _sort_key(x):
            d = x[1].lower()
            # 最高优先级: GUID 精确匹配用户选中的网卡 (去掉连字符比较)
            _dev_guid = x[0].lower().replace('-', '').replace('{', '').replace('}', '')
            if _norm_guid and _norm_guid in _dev_guid:
                return -2
            # 次高: 适配器名文本匹配
            if hint and (hint.lower() in d or d in hint.lower()):
                return -1
            # 类型匹配: 用户选的 WiFi → 优先 WiFi 设备
            if want_wifi and ('wi-fi' in d or 'wireless' in d): return 0
            if want_eth and ('ethernet' in d or 'gbe' in d or 'realtek' in d): return 1
            if 'vmware' in d: return 2
            return 3
        ordered.sort(key=_sort_key)

        # 调试: 记录前3个尝试的设备
        _top3 = [f'{d[1]}({d[0][-30:]})' for d in ordered[:3]]
        _t11_log(f'[Packet] target_guid={target_guid}, 尝试顺序: {_top3}')

        for name, desc in ordered:
            h = _packet_dll.PacketOpenAdapter(name.encode('utf-8'))
            if not h:
                continue
            try:
                buf = _ct.create_string_buffer(data, len(data))
                ok = _packet_dll.PacketSendPacket(h, buf, True)
            finally:
                _packet_dll.PacketCloseAdapter(h)
            if ok:
                return True, f'Packet({desc or name[-20:]})', ''
        if errors_out is not None:
            errors_out.append('Packet.dll: 所有设备发送失败')
        return False, '', ''

    # --- Npcap 发送器 (wpcap.dll 高层, 回退) ---
    _npcap_loaded = False
    _npcap_wpcap = None
    _npcap_pcap_if_t = None
    _npcap_devs_cache = []

    def _t11_npcap_init():
        """加载 Npcap DLL 并缓存设备列表."""
        nonlocal _npcap_loaded, _npcap_wpcap, _npcap_devs_cache
        if _npcap_loaded:
            return _npcap_wpcap is not None and isinstance(_npcap_devs_cache, tuple) and len(_npcap_devs_cache[0]) > 0
        _npcap_loaded = True
        import ctypes as _ct
        from ctypes import c_char_p, c_int, c_uint, c_void_p, POINTER, Structure

        # 尝试加载 wpcap.dll
        for dll_path in ['wpcap.dll',
                         r'C:\Windows\System32\Npcap\wpcap.dll',
                         r'C:\Windows\SysWOW64\Npcap\wpcap.dll']:
            try:
                _npcap_wpcap = _ct.windll.LoadLibrary(dll_path)
                break
            except OSError:
                continue
        if not _npcap_wpcap:
            return False

        # 定义结构体
        class pcap_if(Structure):
            pass
        pcap_if._fields_ = [
            ('next', POINTER(pcap_if)),
            ('name', c_char_p),
            ('description', c_char_p),
            ('addresses', c_void_p),
            ('flags', c_uint),
        ]
        _npcap_pcap_if_t = pcap_if

        # 定义函数签名
        _npcap_wpcap.pcap_findalldevs.argtypes = [POINTER(POINTER(pcap_if)), c_char_p]
        _npcap_wpcap.pcap_findalldevs.restype = c_int
        _npcap_wpcap.pcap_open_live.argtypes = [c_char_p, c_int, c_int, c_int, c_char_p]
        _npcap_wpcap.pcap_open_live.restype = c_void_p
        _npcap_wpcap.pcap_sendpacket.argtypes = [c_void_p, c_void_p, c_int]
        _npcap_wpcap.pcap_sendpacket.restype = c_int
        _npcap_wpcap.pcap_close.argtypes = [c_void_p]
        _npcap_wpcap.pcap_freealldevs.argtypes = [POINTER(pcap_if)]

        # 枚举设备并缓存 (过滤虚拟设备)
        _VSKIP = ('wan miniport', 'loopback', 'bluetooth', 'vpn', 
                  'wi-fi direct virtual', 'network monitor')
        errbuf = _ct.create_string_buffer(256)
        alldevs = POINTER(pcap_if)()
        if _npcap_wpcap.pcap_findalldevs(_ct.byref(alldevs), errbuf) != 0:
            return False

        dev = alldevs
        raw_devs = []
        while dev:
            name = dev.contents.name.decode('utf-8', errors='replace') if dev.contents.name else ''
            desc = dev.contents.description.decode('utf-8', errors='replace') if dev.contents.description else name
            dl = desc.lower()
            if not any(k in dl for k in _VSKIP):
                raw_devs.append((name, desc))
            dev = dev.contents.next
        _npcap_wpcap.pcap_freealldevs(alldevs)

        # 排序: 匹配用户选择优先 (物理网卡现在 promisc=0 可以工作)
        def _dev_rank(x):
            d = x[1].lower()
            if 'wi-fi' in d or 'wireless' in d: return 0
            if 'ethernet' in d or 'gbe' in d or 'realtek' in d or 'intel' in d: return 1
            if 'vmware' in d: return 2
            return 3
        raw_devs.sort(key=_dev_rank)
        # 复用共享 GUID 映射表
        _npcap_name_map = _t11_build_guid_map()
        _npcap_devs_cache = (raw_devs, _npcap_name_map)
        return len(raw_devs) > 0

    def _t11_npcap_send(data):
        """通过 Npcap 发送完整以太网帧 (含自定义 MAC).
        逐个设备尝试, 直到成功或全部失败.
        关键: promisc=0, timeout=1 才能在物理网卡上成功 (promisc=1 会被驱动拒绝).
        返回: (成功True, 设备描述, 错误信息)"""
        nonlocal _npcap_wpcap, _npcap_devs_cache
        import ctypes as _ct

        if not _t11_npcap_init():
            return False, '', 'Npcap 未安装或不可用'

        nic_str = t11_nic.get()
        raw_devs, name_map = _npcap_devs_cache

        # 通过共享 GUID 映射精确找到用户选中的网卡
        adapter_name = nic_str.split('—')[0].strip() if '—' in nic_str else nic_str.split('-')[0].strip() if '-' in nic_str else nic_str.strip()
        target_guid = _t11_resolve_guid(nic_str, name_map)

        # 排序: 目标网卡 GUID 匹配排第一
        al = adapter_name.lower()
        want_wifi = any(k in al for k in ('wlan', 'wi-fi', 'wifi', 'wireless', '无线'))
        want_eth = any(k in al for k in ('以太', 'ethernet', 'eth', '本地连接'))

        ordered = list(raw_devs)
        _norm_guid = target_guid.replace('-', '').lower() if target_guid else ''
        def _sort_key(x):
            dl = x[1].lower()
            # 最高优先级: GUID 精确匹配 (去掉连字符比较)
            _dev_guid = x[0].lower().replace('-', '').replace('{', '').replace('}', '')
            if _norm_guid and _norm_guid in _dev_guid:
                return -2
            # 次高: 适配器名匹配描述
            if adapter_name and adapter_name.lower() in dl:
                return -1
            # 类型匹配: 用户选的 WiFi → 优先 WiFi 设备, VMware 靠后
            if want_wifi and ('wi-fi' in dl or 'wireless' in dl): return 0
            if want_eth and ('ethernet' in dl or 'gbe' in dl or 'realtek' in dl or 'intel' in dl): return 1
            if 'vmware' in dl: return 2
            return 3
        ordered.sort(key=_sort_key)

        errors = []
        for name, desc in ordered:
            dev_name = name.encode('utf-8')
            # 关键: promisc=0 (非混杂), timeout=1 (最小) 才能在物理网卡上成功
            errbuf = _ct.create_string_buffer(256)
            handle = _npcap_wpcap.pcap_open_live(dev_name, 65536, 0, 1, errbuf)
            if not handle:
                errors.append(f'{desc}: open失败')
                continue
            try:
                buf = _ct.create_string_buffer(data, len(data))
                ret = _npcap_wpcap.pcap_sendpacket(handle, buf, len(data))
            finally:
                _npcap_wpcap.pcap_close(handle)

            if ret == 0:
                return True, desc, ''
            errors.append(f'{desc}: send返回{ret}')

        return False, '', '; '.join(errors) if errors else 'Npcap: 无可用设备'

    def _t11_raw_send(data):
        """原始发送: 将自定义Hex原样发到线路上, 不做任何协议封装.
        Linux: AF_PACKET.  Windows: Packet.dll > Npcap(wpcap) > SOCK_RAW.
        用户选中的网卡排第一 (GUID 精确匹配).
        返回 (len, info), info 为成功设备或失败原因."""
        nic_str = t11_nic.get()

        # ── Linux/macOS: AF_PACKET ──
        if _sys.platform != 'win32':
            iface = nic_str.split('—')[0].strip() if '—' in nic_str else nic_str
            sock = _socket.socket(_socket.AF_PACKET, _socket.SOCK_RAW)
            sock.bind((iface, 0))
            sock.send(data)
            sock.close()
            return len(data), f'AF_PACKET ({iface})'

        # ── Windows: 预热 Npcap (必须在 Packet.dll 之前, 避免 PacketGetAdapterNames 污染驱动状态) ──
        _t11_npcap_init()

        # ── Windows: 策略1 Packet.dll (底层, 小兵以太网同款) ──
        # 日志: 显示用户选择 + 解析出的 GUID
        target_guid = _t11_resolve_guid(nic_str)
        _t11_log(f'[raw_send] 用户选择={nic_str}, 解析GUID={target_guid}')
        packet_errors = []
        ok, dev, _err = _t11_packet_send(data, packet_errors)
        if ok:
            _t11_log(f'[raw_send] Packet.dll 成功: {dev}')
            return len(data), dev

        # ── 策略2: Npcap wpcap.dll (使用预热时缓存的设备列表) ──
        ok, dev, err = _t11_npcap_send(data)
        if ok:
            _t11_log(f'[raw_send] Npcap 成功: {dev}')
            return len(data), f'wpcap({dev})'

        # ── 全失败: 物理网卡驱动拒绝 raw, 且没有 VMware 可用 ──
        all_info = '; '.join(filter(None, packet_errors + [err]))
        npcap_info = f'物理网卡不支持raw({all_info})' if all_info else '无可用的发包设备'

        # 回退: SOCK_RAW + IPPROTO_RAW (OS 替换 Eth 头, MAC 不保留)
        ip_and_above = data[14:] if len(data) > 14 else data
        if len(ip_and_above) < 20:
            raise ValueError(f'IP头不足20字节 (共{len(data)}B)')
        src_ip = '.'.join(str(b) for b in ip_and_above[12:16])
        dst_ip = '.'.join(str(b) for b in ip_and_above[16:20])
        sock = _socket.socket(_socket.AF_INET, _socket.SOCK_RAW, _socket.IPPROTO_RAW)
        sock.setsockopt(_socket.IPPROTO_IP, _socket.IP_HDRINCL, 1)
        try:
            sock.bind((src_ip, 0))
        except Exception:
            pass
        try:
            sock.sendto(ip_and_above, (dst_ip, 0))
        finally:
            sock.close()
        return len(data), f'SOCK_RAW (OS替换Eth头, MAC不保留; {npcap_info})'

    # --- 协议发送核心 ---
    def _t11_udp_send(src_ip, dst_ip, dst_port, data):
        sock = _socket.socket(_socket.AF_INET, _socket.SOCK_DGRAM)
        sock.setsockopt(_socket.SOL_SOCKET, _socket.SO_REUSEADDR, 1)
        try:
            sock.bind((src_ip, 0))
        except Exception:
            pass  # 绑不了就用默认
        sock.sendto(data, (dst_ip, dst_port))
        sock.close()
        return len(data)

    def _t11_tcp_send(src_ip, dst_ip, dst_port, data, timeout=3):
        sock = _socket.socket(_socket.AF_INET, _socket.SOCK_STREAM)
        sock.settimeout(timeout)
        sock.setsockopt(_socket.SOL_SOCKET, _socket.SO_REUSEADDR, 1)
        try:
            sock.bind((src_ip, 0))
        except Exception:
            pass
        try:
            sock.connect((dst_ip, dst_port))
            sock.sendall(data)
            # 尝试接收响应
            try:
                resp = sock.recv(4096)
            except _socket.timeout:
                resp = b''
            sock.close()
            return len(data), resp
        except Exception as e:
            sock.close()
            raise e

    def _t11_ping(ip, size=64, count=4):
        cmd = ['ping', '-n' if _sys.platform == 'win32' else '-c',
               str(count),
               '-l' if _sys.platform == 'win32' else '-s',
               str(size), ip]
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=count * 3 + 5)
        return r.stdout

    def _t11_arp_table():
        r = subprocess.run(['arp', '-a'], capture_output=True,
                          text=True, timeout=5)
        return r.stdout

    def _t11_gen_data(length, mode='random', custom_hex=''):
        if mode == 'random':
            return os.urandom(length)
        elif mode == 'zero':
            return b'\x00' * length
        elif mode == 'ff':
            return b'\xff' * length
        elif mode == 'aa':
            return b'\xaa' * length
        elif mode == 'inc':
            return bytes(i % 256 for i in range(length))
        elif mode == 'custom' and custom_hex:
            try:
                h = re.sub(r'[\s,;]+', '', custom_hex)
                raw = bytes.fromhex(h)
                # 重复填充到目标长度
                return (raw * ((length // len(raw)) + 1))[:length]
            except ValueError:
                return b'\x00' * length
        return b'\x00' * length

    # --- Tab 11 UI ---
    # ===== 流 (Stream) 系统: 每条流独立配置 (协议/网卡/IP/端口/长度/模式/速率/hex) =====
    t11_streams = []           # list[dict], 每个 dict 是一条流的完整配置
    t11_current_idx = 0        # 当前选中的流索引
    t11_loading_stream = False # 同步 StringVar 时防止回环

    def _t11_new_stream(name=None, copy_from=None):
        """新建一条流 (默认名 stream_N)"""
        if copy_from is not None and 0 <= copy_from < len(t11_streams):
            base = dict(t11_streams[copy_from])
        else:
            base = {
                'proto': 'UDP', 'dst_ip': '192.168.1.100',
                'dst_port': '8080', 'len': '64', 'mode': 'random',
                'rate': '100', 'custom': '',
            }
        if name is None:
            name = f'stream_{len(t11_streams) + 1}'
        base['name'] = name
        base['enabled'] = True   # 默认启用发送
        t11_streams.append(base)
        return len(t11_streams) - 1

    def _t11_save_current_to_stream():
        """把 StringVar 当前值保存到 t11_current_idx 指向的流
        (注: nic 是全局的, 不存到流 dict)"""
        if 0 <= t11_current_idx < len(t11_streams):
            s = t11_streams[t11_current_idx]
            s['proto'] = t11_proto.get()
            s['dst_ip'] = t11_dst_ip.get()
            s['dst_port'] = t11_dst_port.get()
            s['len'] = t11_len.get()
            s['mode'] = t11_mode.get()
            s['rate'] = t11_rate.get()
            s['custom'] = t11_custom.get()

    def _t11_load_stream(idx):
        """从流 idx 加载到 StringVar (使用 nonlocal 标志防止 trace 回环)
        (注: nic 是全局的, 不加载)"""
        nonlocal t11_loading_stream
        if not (0 <= idx < len(t11_streams)):
            return
        s = t11_streams[idx]
        t11_loading_stream = True
        try:
            t11_proto.set(s['proto'])
            t11_dst_ip.set(s['dst_ip'])
            t11_dst_port.set(s['dst_port'])
            t11_len.set(s['len'])
            t11_mode.set(s['mode'])
            t11_rate.set(s['rate'])
            t11_custom.set(s['custom'])
        finally:
            t11_loading_stream = False

    # 默认添加一条流
    _t11_new_stream(name='stream_1')
    t11_streams[0].update({
        'proto': 'UDP', 'dst_ip': '192.168.1.100',
        'dst_port': '8080', 'len': '64', 'mode': 'random',
        'rate': '100', 'custom': '',
    })

    # 其他 StringVar (弹窗内编辑) — 必须在 UI 控件之前定义
    t11_proto     = tk.StringVar(value='UDP')   # 协议 (弹窗内编辑)
    t11_dst_ip    = tk.StringVar(value='192.168.1.100')
    t11_dst_port  = tk.StringVar(value='8080')
    t11_len       = tk.StringVar(value='64')
    t11_mode      = tk.StringVar(value='random')
    t11_rate      = tk.StringVar(value='100')
    t11_custom    = tk.StringVar(value='')      # 用户编辑的完整 hex (含协议头)
    t11_save_log  = tk.BooleanVar(value=False)  # 勾选后自动写文件

    # 顶部: 流管理区 (左: 流列表, 右: 网卡与流操作框 — 左右平分)
    fc11 = ttk.LabelFrame(t11, text=' 网络配置 ', )
    fc11.grid(row=0, column=0, sticky='ew', padx=12, pady=(10, 4))
    fc11.grid_columnconfigure(0, weight=1)  # 左: 流列表列 (50%)
    fc11.grid_columnconfigure(1, weight=1)  # 右: 网卡与流操作框 (50%)
    fc11.grid_rowconfigure(0, weight=1)

    # --- 左: 流列表 (整宽, Treeview 带复选框) ---
    stream_frame = ttk.Frame(fc11, style='TFrame')
    stream_frame.grid(row=0, column=0, sticky='nsew',
                      padx=(8, 4), pady=6)
    ttk.Label(stream_frame, text='流列表', font=(F, 9, 'bold'),
              foreground=C['blue']).pack(side='left', padx=(0, 6), anchor='n', pady=2)
    # Treeview 列: 启用 / 流名称 / 协议 (3 列, 不再有"当前"列)
    t11_stream_list = ttk.Treeview(stream_frame,
                                   columns=('en', 'name', 'proto'),
                                   show='headings', height=6,
                                   selectmode='browse')
    t11_stream_list.heading('en', text='启用')
    t11_stream_list.heading('name', text='流名称')
    t11_stream_list.heading('proto', text='协议')
    t11_stream_list.column('en', width=50, anchor='center')
    t11_stream_list.column('name', width=200, anchor='w')
    t11_stream_list.column('proto', width=80, anchor='center')
    t11_stream_list.pack(side='left', fill='both', expand=True, padx=(0, 4))
    t11_stream_list.tag_configure('cur_row', background='#dbeafe',
                                  font=(M, 10, 'bold'))
    t11_stream_list.tag_configure('dis_row', foreground='#9ca3af')
    # 点击 '启用' 列切换 enabled, 点击其他列切换当前流
    def _t11_on_tree_click(event):
        col = t11_stream_list.identify_column(event.x)  # '#1'..'#3'
        row = t11_stream_list.identify_row(event.y)
        if not row or not col:
            return
        item = t11_stream_list.identify('item', event.x, event.y)
        if not item:
            return
        if col == '#1':  # 启用列
            idx = int(item)
            t11_streams[idx]['enabled'] = not t11_streams[idx].get('enabled', True)
            _t11_refresh_stream_list()
        # 切换当前流 (任意非启用列点击都切换)
        else:
            idx = int(item)
            if idx != t11_current_idx:
                _t11_save_current_to_stream()
                t11_current_idx = idx
                _t11_load_stream(idx)
                _t11_refresh_stream_list()
    t11_stream_list.bind('<Button-1>', _t11_on_tree_click)

    # --- 右: 网卡与流操作框 (与左列平分) ---
    right_box = ttk.LabelFrame(fc11, text=' 网卡与流操作 ', )
    right_box.grid(row=0, column=1, sticky='nsew', padx=(4, 8), pady=6)
    right_box.grid_columnconfigure(0, weight=1)
    right_box.grid_rowconfigure(0, weight=1)

    # 内层 Frame, 填满右侧框
    right_inner = ttk.Frame(right_box, style='TFrame')
    right_inner.grid(row=0, column=0, sticky='nsew', padx=8, pady=6)
    right_inner.grid_columnconfigure(0, weight=1)  # 让内容列可拉伸
    right_inner.grid_columnconfigure(1, weight=0)  # 按钮列固定

    # 网卡行 (在 right_inner 内)
    ttk.Label(right_inner, text='网卡', font=(F, 9),
              foreground=C['sub']).grid(row=0, column=0, sticky='w',
              padx=(4, 4), pady=(4, 2))
    t11_nic = tk.StringVar(value='')
    t11_nic_cb = ttk.Combobox(right_inner, textvariable=t11_nic,
                              values=_t11_list_ips(), state='readonly',
                              font=(F, 10), width=24)
    t11_nic_cb.grid(row=1, column=0, sticky='ew', padx=4, pady=(0, 2))
    ttk.Button(right_inner, text='↻', command=lambda: (
        t11_nic_cb.configure(values=_t11_list_ips()) or
        t11_nic.set(_t11_list_ips()[0] if _t11_list_ips() else '')),
        style='Small.TButton', width=3).grid(row=1, column=1, sticky='w',
        padx=(2, 4), pady=(0, 2))

    # 报文编辑按钮 (放到网卡行下面, 居中)
    ttk.Button(right_inner, text='⚙ 报文编辑', style='Accent.TButton',
               command=lambda: _t11_open_pkt_editor()).grid(
        row=2, column=0, columnspan=2, sticky='ew', padx=4, pady=(6, 4))

    # 4 个流操作按钮 (放到 right_box 第 2 行, 居中)
    stream_btn_bar = ttk.Frame(right_box, style='TFrame')
    stream_btn_bar.grid(row=1, column=0, sticky='', padx=4, pady=(4, 4))
    ttk.Button(stream_btn_bar, text='➕', width=4, style='Small.TButton',
               command=lambda: _t11_add_stream()).pack(
        side='left', padx=(0, 4))
    ttk.Button(stream_btn_bar, text='📋', width=4, style='Small.TButton',
               command=lambda: _t11_copy_stream()).pack(side='left', padx=4)
    ttk.Button(stream_btn_bar, text='🗑', width=4, style='Small.TButton',
               command=lambda: _t11_del_stream()).pack(side='left', padx=4)
    ttk.Button(stream_btn_bar, text='✎', width=4, style='Small.TButton',
               command=lambda: _t11_rename_stream()).pack(side='left', padx=4)



    # 加载第一条流到 StringVar
    _t11_load_stream(0)

    def _t11_refresh_stream_list():
        # 清空旧行
        for iid in t11_stream_list.get_children():
            t11_stream_list.delete(iid)
        for i, s in enumerate(t11_streams):
            en = '☑' if s.get('enabled', True) else '☐'
            name = s.get('name', f'stream_{i+1}')
            proto = s.get('proto', '?')
            tags = ('cur_row',) if i == t11_current_idx else (
                ('dis_row',) if not s.get('enabled', True) else ())
            t11_stream_list.insert('', 'end', iid=str(i),
                                   values=(en, name, proto),
                                   tags=tags)
        # 选中并滚动到当前流
        if 0 <= t11_current_idx < len(t11_streams):
            try:
                t11_stream_list.selection_set(str(t11_current_idx))
                t11_stream_list.focus(str(t11_current_idx))
                t11_stream_list.see(str(t11_current_idx))
            except Exception:
                pass
    _t11_refresh_stream_list()

    def _t11_add_stream():
        _t11_save_current_to_stream()
        _t11_new_stream()
        t11_current_idx = len(t11_streams) - 1
        _t11_load_stream(t11_current_idx)
        _t11_refresh_stream_list()

    def _t11_copy_stream():
        if not t11_streams:
            return
        _t11_save_current_to_stream()
        new_idx = _t11_new_stream(
            name=f'{t11_streams[t11_current_idx]["name"]}_copy',
            copy_from=t11_current_idx)
        t11_current_idx = new_idx
        _t11_load_stream(t11_current_idx)
        _t11_refresh_stream_list()

    def _t11_del_stream():
        if len(t11_streams) <= 1:
            messagebox.showinfo('提示', '至少保留 1 条流')
            return
        if not messagebox.askyesno('确认',
                f'确定删除 "{t11_streams[t11_current_idx]["name"]}"?'):
            return
        del t11_streams[t11_current_idx]
        t11_current_idx = min(t11_current_idx, len(t11_streams) - 1)
        _t11_load_stream(t11_current_idx)
        _t11_refresh_stream_list()

    def _t11_rename_stream():
        if not t11_streams:
            return
        from tkinter import simpledialog
        new_name = simpledialog.askstring(
            '重命名流', '新名称:', initialvalue=t11_streams[t11_current_idx]['name'],
            parent=root)
        if new_name:
            t11_streams[t11_current_idx]['name'] = new_name
            _t11_refresh_stream_list()

    # ── 报文编辑弹窗 (单例, 可调整大小) ──
    _t11_pkt_win = None

    def _t11_open_pkt_editor():
        nonlocal _t11_pkt_win
        if _t11_pkt_win is not None and _t11_pkt_win.winfo_exists():
            _t11_pkt_win.deiconify()
            _t11_pkt_win.lift()
            _t11_pkt_win.focus_force()
            return
        win = tk.Toplevel(root)
        win.title('报文编辑')
        win.resizable(True, True)
        win.geometry('640x580')
        win.minsize(540, 480)
        win.transient(root)

        def _on_pkt_close():
            nonlocal _t11_pkt_win
            try:
                win.destroy()
            finally:
                _t11_pkt_win = None
        win.protocol('WM_DELETE_WINDOW', _on_pkt_close)
        _t11_pkt_win = win

        main = ttk.Frame(win, style='TFrame', padding=12)
        main.pack(fill='both', expand=True)

        # ── 分组 1: 协议 + 模式 + 速率 + 长度 (一行) ──
        gp1 = ttk.LabelFrame(main, text=' 协议设置 ')
        gp1.pack(fill='x', pady=(0, 8))
        for c in range(10):
            gp1.grid_columnconfigure(c, weight=0)
        gp1.grid_columnconfigure(9, weight=1)

        ttk.Label(gp1, text='协议', font=(F, 9, 'bold'),
                  foreground=C['blue']).grid(row=0, column=0, padx=(8,2),
                                             pady=8, sticky='w')
        ttk.Combobox(gp1, textvariable=t11_proto,
                     values=['UDP','TCP','ICMP','ARP'],
                     state='readonly', font=(F, 10), width=6).grid(
            row=0, column=1, sticky='w', padx=(0, 6))

        ttk.Label(gp1, text='模式', font=(F, 9),
                  foreground=C['sub']).grid(row=0, column=2, padx=(4,2),
                                             pady=8, sticky='w')
        ttk.Combobox(gp1, textvariable=t11_mode,
                     values=['random','zero','ff','aa','inc','custom'],
                     state='readonly', font=(F, 10), width=7).grid(
            row=0, column=3, sticky='w', padx=(0, 6))

        ttk.Label(gp1, text='速率', font=(F, 9),
                  foreground=C['sub']).grid(row=0, column=4, padx=(4,2),
                                             pady=8, sticky='w')
        ttk.Entry(gp1, textvariable=t11_rate, font=(M, 10),
                  width=5).grid(row=0, column=5, sticky='w', padx=(0, 2), pady=8)
        ttk.Label(gp1, text='包/秒', font=(F, 9),
                  foreground=C['sub']).grid(row=0, column=6, padx=(2,6), pady=8)

        ttk.Separator(gp1, orient='vertical').grid(
            row=0, column=7, sticky='ns', padx=4, pady=5)

        ttk.Label(gp1, text='长度', font=(F, 9),
                  foreground=C['sub']).grid(row=0, column=8, padx=(2,2),
                                             pady=8, sticky='w')
        len_entry = ttk.Entry(gp1, textvariable=t11_len, font=(M, 10), width=5)
        len_entry.grid(row=0, column=9, sticky='w', padx=(0, 2), pady=8)

        # ── 分组 2: 报文结构 (可编辑 Treeview, 双击行编辑字段) ──
        gp2 = ttk.LabelFrame(main, text=' 报文结构 (双击行编辑字段值) ')
        gp2.pack(fill='both', expand=True, pady=(0, 8))
        gp2.grid_columnconfigure(0, weight=1)
        gp2.grid_rowconfigure(0, weight=1)

        # Treeview 字段: #0=字段名(可展开), value=hex+十进制, bytes, offset, desc
        # 分层结构: 父节点=协议层 (Ethernet/IP/UDP...), 子节点=字段
        # 列: hex / dec / 字节(基于MAC首字节的偏移) / 说明
        tree_cols = ('hex', 'dec', 'bytes', 'desc')
        tree = ttk.Treeview(gp2, columns=tree_cols, show='tree headings',
                            height=8, selectmode='browse')
        tree.heading('#0', text='报文结构 (▶ 点击行 → 自定义hex高亮该字段)')
        tree.heading('hex', text='值 (hex)')
        tree.heading('dec', text='值 (dec/IP/MAC)')
        tree.heading('bytes', text='字节 (基于MAC首字节偏移)')
        tree.heading('desc', text='说明')
        tree.column('#0', width=180, anchor='w', stretch=True)
        tree.column('hex', width=200, anchor='w')
        tree.column('dec', width=180, anchor='w')
        tree.column('bytes', width=150, anchor='w')
        tree.column('desc', width=180, anchor='w')
        # 行样式
        tree.tag_configure('layer', foreground=C['blue'],
                           font=(M, 9, 'bold'))
        tree.tag_configure('field', foreground=C['fg'])
        tree.tag_configure('edit', foreground='#16a34a',
                           font=(M, 9, 'bold'))
        tree.grid(row=0, column=0, sticky='nsew', padx=4, pady=4)
        tree_sc = ttk.Scrollbar(gp2, orient='vertical', command=tree.yview)
        tree_sc.grid(row=0, column=1, sticky='ns', padx=(0, 4), pady=4)
        tree.configure(yscrollcommand=tree_sc.set)

        # ── 分组 3: 自定义Hex (直接编辑完整报文) ──
        gp3 = ttk.LabelFrame(main, text=' 自定义Hex (完整报文, 可直接编辑) ')
        gp3.pack(fill='x', pady=(0, 8))
        gp3.grid_columnconfigure(0, weight=1)
        gp3.grid_rowconfigure(0, weight=1)

        pkt_hex_text = tk.Text(gp3, font=(M, 10), height=4, wrap='word',
                               relief='flat', padx=8, pady=4, bg='#fafbfc',
                               undo=True)
        pkt_hex_text.grid(row=0, column=0, sticky='nsew', padx=4, pady=(4,0))
        pkt_hex_sc = ttk.Scrollbar(gp3, orient='vertical',
                                  command=pkt_hex_text.yview)
        pkt_hex_sc.grid(row=0, column=1, sticky='ns', padx=(0, 4), pady=(4,0))
        pkt_hex_text.configure(yscrollcommand=pkt_hex_sc.set)

        # 实时字节计数器
        _pkt_byte_label = ttk.Label(gp3, text='', font=(F, 8),
                                     foreground=C['sub'])
        _pkt_byte_label.grid(row=1, column=0, sticky='w', padx=8, pady=(0, 4))

        def _update_byte_counter(*_):
            try:
                h = re.sub(r'[\s,;]+', '', pkt_hex_text.get('1.0', 'end-1c'))
                n = len(bytes.fromhex(h)) if h else 0
                try:
                    target = int(t11_len.get())
                except ValueError:
                    target = 0
                if t11_mode.get() == 'custom' and target > 0 and target != n:
                    _pkt_byte_label.config(
                        text=f'🞕 当前 {n} 字节 → 发送时按设置长度截断/补零到 {target} 字节',
                        foreground='#d97706')
                else:
                    _pkt_byte_label.config(
                        text=f'🞕 当前 {n} 字节',
                        foreground=C['sub'])
            except Exception:
                _pkt_byte_label.config(text='')
        pkt_hex_text.bind('<<Modified>>',
                          lambda e: (pkt_hex_text.edit_modified(False),
                                     root.after_idle(_update_byte_counter)))
        t11_len.trace_add('write', _update_byte_counter)
        t11_mode.trace_add('write', _update_byte_counter)
        root.after(50, _update_byte_counter)

        # 弹窗内 Text <-> StringVar 双向同步
        _t11_pkt_guard = [False]
        def _sync_var_to_pkt(*_):
            if _t11_pkt_guard[0]:
                return
            cur = t11_custom.get()
            if pkt_hex_text.get('1.0', 'end-1c') != cur:
                _t11_pkt_guard[0] = True
                try:
                    pkt_hex_text.delete('1.0', 'end')
                    pkt_hex_text.insert('1.0', cur)
                finally:
                    _t11_pkt_guard[0] = False
        def _sync_pkt_to_var(*_):
            if _t11_pkt_guard[0]:
                return
            _t11_pkt_guard[0] = True
            try:
                t11_custom.set(pkt_hex_text.get('1.0', 'end-1c'))
            finally:
                _t11_pkt_guard[0] = False
        t11_custom.trace_add('write', _sync_var_to_pkt)
        def _on_pkt_modified(event=None):
            # 必须重置 modified 标志, 否则后续修改不再触发
            pkt_hex_text.edit_modified(False)
            root.after_idle(_sync_pkt_to_var)
        pkt_hex_text.bind('<<Modified>>', _on_pkt_modified)
        _sync_var_to_pkt()

        # === 报文结构定义 (按协议类型) ===
        # 字段定义: (name, size, desc, parser, builder)
        # parser(text) -> int  (从用户输入解析为整数)
        # builder(int)  -> bytes
        def _u8(s):
            v = int(s, 0) & 0xff
            return v
        def _u16(s):
            v = int(s, 0) & 0xffff
            return v
        def _u32(s):
            v = int(s, 0) & 0xffffffff
            return v
        def _u48(s):
            # 6 字节 MAC / SHA
            s2 = re.sub(r'[\s:-]', '', s)
            if len(s2) == 12 and all(c in '0123456789abcdefABCDEF' for c in s2):
                return int(s2, 16)
            v = int(s2, 0) & ((1 << 48) - 1)
            return v
        def _ip(s):
            parts = s.strip().split('.')
            if len(parts) == 4:
                return (int(parts[0]) << 24) | (int(parts[1]) << 16) | \
                       (int(parts[2]) << 8) | int(parts[3])
            return int(s, 0) & 0xffffffff
        def _str(s):
            return s.encode('latin-1', errors='replace')
        def _hex(s):
            # 任意字节 hex 字符串 (空格分隔或连续)
            s2 = re.sub(r'[\s,;]+', '', s)
            return int(s2, 16) if s2 else 0

        # 协议模板: 嵌套结构, 每层是一个 dict:
        #   {'name': 层名, 'fields': [...], 'editable': True/False}
        # fields: (name, size, desc, parser, builder)
        #   size=None 表示 data 字段, 占剩余字节
        #   parser(text) -> int
        #   builder(int)  -> bytes
        ETH_FIELDS = [
            ('dmac', 6, '目标 MAC', _u48, lambda v: v.to_bytes(6, 'big')),
            ('smac', 6, '源 MAC',   _u48, lambda v: v.to_bytes(6, 'big')),
            ('etype', 2, 'EtherType', _u16, lambda v: v.to_bytes(2, 'big')),
        ]
        IPV4_FIELDS = [
            ('ver_ihl', 1, '版本+IHL',     _u8,  lambda v: v.to_bytes(1, 'big')),
            ('tos',     1, 'TOS/DSCP',     _u8,  lambda v: v.to_bytes(1, 'big')),
            ('tlen',    2, '总长度',       _u16, lambda v: v.to_bytes(2, 'big')),
            ('ident',   2, '标识',         _u16, lambda v: v.to_bytes(2, 'big')),
            ('flags',   2, '标志+片偏移',   _u16, lambda v: v.to_bytes(2, 'big')),
            ('ttl',     1, 'TTL',          _u8,  lambda v: v.to_bytes(1, 'big')),
            ('proto',   1, '协议号',       _u8,  lambda v: v.to_bytes(1, 'big')),
            ('csum',    2, 'IP 校验和',    _u16, lambda v: v.to_bytes(2, 'big')),
            ('sip',     4, '源 IP',        _ip,  lambda v: v.to_bytes(4, 'big')),
            ('dip',     4, '目标 IP',      _ip,  lambda v: v.to_bytes(4, 'big')),
        ]
        UDP_FIELDS = [
            ('sport', 2, '源端口',     _u16, lambda v: v.to_bytes(2, 'big')),
            ('dport', 2, '目标端口',   _u16, lambda v: v.to_bytes(2, 'big')),
            ('len',   2, '长度(含头)', _u16, lambda v: v.to_bytes(2, 'big')),
            ('csum',  2, '校验和',     _u16, lambda v: v.to_bytes(2, 'big')),
            ('data',  None, '数据(剩余字节)', _hex, None),
        ]
        TCP_FIELDS = [
            ('sport', 2, '源端口',     _u16, lambda v: v.to_bytes(2, 'big')),
            ('dport', 2, '目标端口',   _u16, lambda v: v.to_bytes(2, 'big')),
            ('seq',   4, '序列号',     _u32, lambda v: v.to_bytes(4, 'big')),
            ('ack',   4, '确认号',     _u32, lambda v: v.to_bytes(4, 'big')),
            ('flags', 2, 'DataOff+Flags', _u16, lambda v: v.to_bytes(2, 'big')),
            ('win',   2, '窗口大小',   _u16, lambda v: v.to_bytes(2, 'big')),
            ('csum',  2, '校验和',     _u16, lambda v: v.to_bytes(2, 'big')),
            ('urg',   2, '紧急指针',   _u16, lambda v: v.to_bytes(2, 'big')),
            ('data',  None, '数据(剩余字节)', _hex, None),
        ]
        ICMP_FIELDS = [
            ('type',  1, '类型',       _u8,  lambda v: v.to_bytes(1, 'big')),
            ('code',  1, '代码',       _u8,  lambda v: v.to_bytes(1, 'big')),
            ('csum',  2, '校验和',     _u16, lambda v: v.to_bytes(2, 'big')),
            ('id',    2, '标识',       _u16, lambda v: v.to_bytes(2, 'big')),
            ('seq',   2, '序列号',     _u16, lambda v: v.to_bytes(2, 'big')),
            ('data',  None, '数据(剩余字节)', _hex, None),
        ]
        ARP_FIELDS = [
            ('htype', 2, '硬件类型',   _u16, lambda v: v.to_bytes(2, 'big')),
            ('ptype', 2, '协议类型',   _u16, lambda v: v.to_bytes(2, 'big')),
            ('hlen',  1, '硬件地址长度', _u8, lambda v: v.to_bytes(1, 'big')),
            ('plen',  1, '协议地址长度', _u8, lambda v: v.to_bytes(1, 'big')),
            ('oper',  2, '操作码',     _u16, lambda v: v.to_bytes(2, 'big')),
            ('sha',   6, '发送方 MAC', _u48, lambda v: v.to_bytes(6, 'big')),
            ('spa',   4, '发送方 IP',  _ip,  lambda v: v.to_bytes(4, 'big')),
            ('tha',   6, '目标 MAC',   _u48, lambda v: v.to_bytes(6, 'big')),
            ('tpa',   4, '目标 IP',    _ip,  lambda v: v.to_bytes(4, 'big')),
        ]

        # 协议模板 (分层): 每条流显示完整包结构: Ethernet II + (IP) + 传输层
        PROTO_TEMPLATES = {
            'UDP': [
                {'name': 'Ethernet II', 'fields': ETH_FIELDS, 'editable': True},
                {'name': 'IPv4',        'fields': IPV4_FIELDS, 'editable': True},
                {'name': 'UDP',         'fields': UDP_FIELDS,  'editable': True},
            ],
            'TCP': [
                {'name': 'Ethernet II', 'fields': ETH_FIELDS, 'editable': True},
                {'name': 'IPv4',        'fields': IPV4_FIELDS, 'editable': True},
                {'name': 'TCP',         'fields': TCP_FIELDS,  'editable': True},
            ],
            'ICMP': [
                {'name': 'Ethernet II', 'fields': ETH_FIELDS, 'editable': True},
                {'name': 'IPv4',        'fields': IPV4_FIELDS, 'editable': True},
                {'name': 'ICMP',        'fields': ICMP_FIELDS, 'editable': True},
            ],
            'ARP': [
                {'name': 'Ethernet II', 'fields': ETH_FIELDS, 'editable': True},
                {'name': 'ARP',         'fields': ARP_FIELDS,  'editable': True},
            ],
        }

        def _get_field_size(template, idx, total_len):
            """计算字段实际占用字节数"""
            name, size, desc, parser, builder = template[idx]
            if size is not None:
                return size
            # data 字段: 剩余字节
            used = sum((t[1] or 0) for t in template[:idx] if t[1])
            return max(0, total_len - used)

        def _format_hex(raw_bytes):
            """只格式化为 hex 字符串: "AA BB CC DD" """
            if not raw_bytes:
                return '(空)'
            return ' '.join(f'{b:02X}' for b in raw_bytes)

        def _format_dec(raw_bytes, name='', size=None):
            """格式化为十进制/IP/MAC/文本表示, 单独一列"""
            if not raw_bytes:
                return ''
            n = len(raw_bytes)
            lname = name.lower()
            if n == 1:
                return f'{raw_bytes[0]}'
            elif n == 2 and 'port' in lname:
                val = (raw_bytes[0] << 8) | raw_bytes[1]
                return f'{val}'
            elif n == 2 and ('len' in lname or 'tlen' == lname):
                val = (raw_bytes[0] << 8) | raw_bytes[1]
                return f'{val}'
            elif n == 2 and lname in ('type', 'code'):
                val = (raw_bytes[0] << 8) | raw_bytes[1]
                return f'{val}'
            elif n == 2 and lname == 'flags':
                val = (raw_bytes[0] << 8) | raw_bytes[1]
                return f'0x{val:04X}'
            elif n == 2:
                val = (raw_bytes[0] << 8) | raw_bytes[1]
                return f'{val}'
            elif n == 4 and 'ip' in lname:
                return f'{raw_bytes[0]}.{raw_bytes[1]}.' \
                       f'{raw_bytes[2]}.{raw_bytes[3]}'
            elif n == 4 and lname in ('seq', 'ack', 'ident'):
                val = int.from_bytes(raw_bytes, 'big')
                return f'{val}'
            elif n == 4:
                val = int.from_bytes(raw_bytes, 'big')
                return f'0x{val:08X}'
            elif n == 6:
                return f'{raw_bytes[0]:02X}:{raw_bytes[1]:02X}:' \
                       f'{raw_bytes[2]:02X}:{raw_bytes[3]:02X}:' \
                       f'{raw_bytes[4]:02X}:{raw_bytes[5]:02X}'
            return ''

        # 记录每行对应的字节范围 (offset, size), 用于 hex 高亮
        _field_ranges = {}  # iid -> (offset, size)

        def _refresh_tree(*_):
            """根据 t11_custom 当前 hex 重生成 Treeview 字段值
            分层结构: 父节点=协议层 (可展开/折叠), 子节点=字段"""
            tree.delete(*tree.get_children())
            _field_ranges.clear()
            proto = t11_proto.get()
            layers = PROTO_TEMPLATES.get(proto, [])
            h = re.sub(r'[\s,;]+', '', t11_custom.get())
            try:
                pkt = bytes.fromhex(h) if h else b''
            except ValueError:
                pkt = b''
            total_len = len(pkt)
            global_offset = 0
            for layer_idx, layer in enumerate(layers):
                lname = layer['name']
                fields = layer['fields']
                # 估算本层总字节数
                layer_bytes = 0
                for fname, fsize, fdesc, fp, fb in fields:
                    if fsize is not None:
                        layer_bytes += fsize
                layer_end = min(global_offset + layer_bytes, total_len)
                # 插入父节点 (协议层), 可展开
                layer_iid = f'L{layer_idx}'
                tree.insert('', 'end', iid=layer_iid,
                            text=f'  ▼ {lname}  [{global_offset:#06x}-{layer_end-1:#06x}]',
                            values=(f'{layer_bytes} 字节', f'0x{global_offset:04X}', ''),
                            tags=('layer',), open=True)
                # 插入子节点 (字段)
                field_offset = global_offset
                for field_idx, (fname, fsize, fdesc, fp, fb) in enumerate(fields):
                    # 实际占字节数
                    if fsize is None:
                        # data 字段 = 剩余字节
                        used = sum(f[1] for f in fields[:field_idx] if f[1])
                        actual_size = max(0, total_len - field_offset)
                    else:
                        actual_size = fsize
                    fdata = pkt[field_offset:field_offset + actual_size]
                    hex_str = _format_hex(fdata)
                    dec_str = _format_dec(fdata, fname, fsize)
                    tag = 'edit' if fdata else 'field'
                    child_iid = f'L{layer_idx}.{field_idx}'
                    # "字节"列: 显示该字段第一个字节的偏移 (基于 MAC 首字节 0)
                    # 例如 dmac 起始偏移 0x0000, smac 起始偏移 0x0006, sip 起始偏移 0x001A
                    # 后面附"4 字节"表示该字段长度
                    bytes_str = f'@{field_offset:#06x} ({actual_size}字节)'
                    tree.insert(layer_iid, 'end', iid=child_iid,
                                text=f'  {fname}',
                                values=(hex_str, dec_str, bytes_str, fdesc),
                                tags=(tag,))
                    _field_ranges[child_iid] = (field_offset, actual_size)
                    field_offset += actual_size
                global_offset = field_offset
            # 剩余未解析字节
            if global_offset < total_len:
                rest = pkt[global_offset:]
                rest_bytes = f'@{global_offset:#06x} ({len(rest)}字节)'
                tree.insert('', 'end', iid='rest',
                            text='  extra (未解析)',
                            values=(_format_hex(rest), '', rest_bytes,
                                    '未解析字节'),
                            tags=('field',))
                _field_ranges['rest'] = (global_offset, len(rest))

        def _on_tree_double_click(event):
            """双击行 -> 弹输入框编辑该字段值 (子节点/字段行才能编辑)"""
            item = tree.identify_row(event.y)
            if not item or item == 'rest':
                return
            # 只允许编辑子节点 (字段行, e.g. 'L0.1')
            if '.' not in item:
                return  # 父节点 (协议层) 不直接编辑
            try:
                layer_idx, field_idx = item.split('.')
                layer_idx = int(layer_idx[1:])
                field_idx = int(field_idx)
            except (ValueError, IndexError):
                return
            proto = t11_proto.get()
            layers = PROTO_TEMPLATES.get(proto, [])
            if layer_idx >= len(layers):
                return
            fields = layers[layer_idx]['fields']
            if field_idx >= len(fields):
                return
            name, size, desc, parser, builder = fields[field_idx]
            # 当前值 (hex 列在第 0 列)
            cur_vals = tree.item(item, 'values')
            cur_hex = cur_vals[0] if cur_vals else ''
            cur_dec = cur_vals[1] if len(cur_vals) > 1 else ''
            # 弹输入框
            from tkinter import simpledialog
            prompt = f'编辑 {layers[layer_idx]["name"]} / {name} ({desc})\n\n' \
                     f'支持格式: 十进制 123 / 十六进制 0x7B / MAC aa:bb:cc:dd:ee:ff / IP 1.2.3.4 / hex "AA BB CC"\n' \
                     f'当前 hex: {cur_hex}\n当前 dec: {cur_dec}'
            new_text = simpledialog.askstring(
                f'编辑 {name}', prompt,
                initialvalue=cur_hex.replace(' ', ''),
                parent=win)
            if new_text is None:
                return
            try:
                parsed = parser(new_text)
            except (ValueError, TypeError) as e:
                messagebox.showerror('格式错误', f'无法解析 "{new_text}":\n{e}',
                                     parent=win)
                return
            # 重新拼接 hex: 找到此字段在包中的 offset
            h = re.sub(r'[\s,;]+', '', t11_custom.get())
            try:
                pkt = bytearray(bytes.fromhex(h)) if h else bytearray()
            except ValueError:
                pkt = bytearray()
            # 计算字段 offset (遍历所有前置层 + 字段)
            offset = 0
            for li in range(layer_idx):
                for fn, fs, fd, fp, fb in layers[li]['fields']:
                    if fs is None:
                        offset += max(0, len(pkt) - offset)
                    else:
                        offset += fs
            for fi in range(field_idx):
                fn, fs, fd, fp, fb = fields[fi]
                if fs is None:
                    offset += max(0, len(pkt) - offset)
                else:
                    offset += fs
            if size is not None:
                new_bytes = builder(parsed)
                fsize = size
                pkt[offset:offset + fsize] = new_bytes
            else:
                # data 字段: 用 hex 字符串直接替换
                s2 = re.sub(r'[\s,;]+', '', new_text)
                try:
                    new_bytes = bytes.fromhex(s2)
                except ValueError:
                    messagebox.showerror('格式错误',
                        'data 字段需为 hex 字符串 (如 "AA BB CC DD")',
                        parent=win)
                    return
                pkt[offset:offset + len(new_bytes)] = new_bytes
            # 自动重算所有 checksum (IP/UDP/TCP/ICMP)
            _recalc_all_checksums(pkt)
            t11_custom.set(' '.join(f'{b:02X}' for b in pkt))
            # 同步字段到 StringVar, 避免下次重生成覆盖用户编辑
            # (sip/dip 是 4 字节 IP, sport/dport 是端口, dmac/smac 是 MAC, tlen/len 是长度)
            if name == 'sip' and size == 4:
                t11_dst_ip.set(f'{new_bytes[0]}.{new_bytes[1]}.'
                               f'{new_bytes[2]}.{new_bytes[3]}')
                t11_loading_stream = True
                t11_loading_stream = False
            elif name == 'dip' and size == 4:
                t11_dst_ip.set(f'{new_bytes[0]}.{new_bytes[1]}.'
                               f'{new_bytes[2]}.{new_bytes[3]}')
            elif name in ('dport', 'sport') and size == 2:
                val = (new_bytes[0] << 8) | new_bytes[1]
                t11_dst_port.set(str(val))
            # Treeview 通过 trace 自动刷新

        def _on_tree_select(event=None):
            """选中行 -> 在 自定义hex 框高亮对应字节范围"""
            sel = tree.selection()
            if not sel:
                return
            item = sel[0]
            if item not in _field_ranges:
                return
            off, sz = _field_ranges[item]
            try:
                h = re.sub(r'[\s,;]+', '', t11_custom.get())
                pkt = bytes.fromhex(h) if h else b''
            except ValueError:
                return
            if off >= len(pkt):
                return
            # hex 显示格式固定为 "AA BB CC DD ..." (每字节 2 个 hex + 1 个空格)
            # 字节 i 的字符位置 = i*3 (起始), i*3+2 (结束)
            c1 = off * 3
            c2 = min(off + sz, len(pkt)) * 3
            # 转换到 Text 索引 (1-based 行, 0-based 列)
            start_idx = f'1.0+{c1}c'
            end_idx = f'1.0+{c2}c'
            pkt_hex_text.tag_remove('hl', '1.0', 'end')
            pkt_hex_text.tag_add('hl', start_idx, end_idx)
            # 滚动到可见
            pkt_hex_text.see(start_idx)
        pkt_hex_text.tag_config('hl', background='#fef08a',
                                foreground='#7c2d12')

        tree.bind('<Double-1>', _on_tree_double_click)
        tree.bind('<<TreeviewSelect>>', _on_tree_select)

        # 当协议变化或 hex 变化, 刷新 Treeview
        def _on_proto_or_hex_change(*_):
            _refresh_tree()
        t11_proto.trace_add('write', _on_proto_or_hex_change)
        t11_custom.trace_add('write', _on_proto_or_hex_change)
        # 初次填充: 确保有内容可显示, 若 hex 为空则生成默认报文
        if not t11_custom.get().strip():
            _t11_preview_hex()
        else:
            root.after(50, _refresh_tree)

        # ── 底部按钮 ──
        btn_bar = ttk.Frame(main, style='TFrame')
        btn_bar.pack(fill='x', pady=(8, 0))

        def _t11_load_default_pkt():
            """加载默认报文: 完整 Ethernet II + IPv4 + UDP + payload"""
            t11_proto.set('UDP')
            t11_mode.set('random')
            _t11_preview_hex()

        ttk.Button(btn_bar, text='📋 默认报文',
                   command=_t11_load_default_pkt,
                   style='Small.TButton').pack(side='left', padx=(0, 6))
        ttk.Button(btn_bar, text='↻ 重置模式',
                   command=lambda: _t11_apply_mode(),
                   style='Small.TButton').pack(side='left', padx=(0, 6))

        # 最大化切换 (记录原始几何用于还原)
        _pkt_geo_before_max = [None]
        def _toggle_pkt_max():
            try:
                if _pkt_geo_before_max[0] is None:
                    # 当前是普通状态 -> 最大化
                    _pkt_geo_before_max[0] = win.geometry()
                    # 获取屏幕大小
                    sw = win.winfo_screenwidth()
                    sh = win.winfo_screenheight()
                    win.geometry(f'{sw}x{sh}+0+0')
                    _pkt_max_btn.config(text='🗗 还原')
                else:
                    # 还原
                    win.geometry(_pkt_geo_before_max[0])
                    _pkt_geo_before_max[0] = None
                    _pkt_max_btn.config(text='⛶ 最大化')
            except Exception:
                pass
        _pkt_max_btn = ttk.Button(btn_bar, text='⛶ 最大化',
                                  command=_toggle_pkt_max,
                                  style='Small.TButton')
        _pkt_max_btn.pack(side='right', padx=(6, 6))
        ttk.Button(btn_bar, text='关闭',
                   command=_on_pkt_close,
                   style='Accent.TButton').pack(side='right')

        # 拦截窗口自身的最大化按钮 (双击标题栏), 同步我们的按钮文字
        def _on_win_state(event=None):
            try:
                if win.state() == 'zoomed':
                    _pkt_max_btn.config(text='🗗 还原')
                    if _pkt_geo_before_max[0] is None:
                        _pkt_geo_before_max[0] = '640x580'
                else:
                    _pkt_max_btn.config(text='⛶ 最大化')
                    _pkt_geo_before_max[0] = None
            except Exception:
                pass
        win.bind('<Configure>', _on_win_state)

        def _t11_apply_mode():
            """按当前模式重新生成 hex (覆盖整个报文, UDP 头+payload)"""
            mode = t11_mode.get()
            proto = t11_proto.get()
            try:
                length = max(0, min(int(t11_len.get()), 256))
            except ValueError:
                length = 16
            import random as _r
            src_port = _r.randint(1024, 65535)
            try:
                dst_port = int(t11_dst_port.get()) if t11_dst_port.get() else 0
            except ValueError:
                dst_port = 0
            if mode == 'random':
                payload = os.urandom(length)
            elif mode == 'zero':
                payload = b'\x00' * length
            elif mode == 'ff':
                payload = b'\xff' * length
            elif mode == 'aa':
                payload = b'\xaa' * length
            elif mode == 'inc':
                payload = bytes(i % 256 for i in range(length))
            else:
                return  # 'custom' 不自动生成
            if proto == 'UDP':
                hdr = (src_port.to_bytes(2, 'big') +
                       dst_port.to_bytes(2, 'big') +
                       (8 + length).to_bytes(2, 'big') + b'\x00\x00')
            elif proto == 'TCP':
                hdr = (src_port.to_bytes(2, 'big') +
                       dst_port.to_bytes(2, 'big') +
                       _r.randint(0, 0xffffffff).to_bytes(4, 'big') +
                       (0).to_bytes(4, 'big') +
                       (0x5002).to_bytes(2, 'big') +  # data_offset=5, SYN
                       (65535).to_bytes(2, 'big') + b'\x00\x00\x00\x00')
            elif proto == 'ICMP':
                hdr = bytes([0x08, 0x00, 0x00, 0x00]) + \
                      _r.randint(0, 0xffff).to_bytes(2, 'big') + \
                      _r.randint(0, 0xffff).to_bytes(2, 'big')
            else:
                hdr = b''
            pkt = hdr + payload
            t11_custom.set(' '.join(f'{b:02X}' for b in pkt))

    # 模式变化时自动生成对应 hex 预览到 自定义Hex 框
    # 用户要求: 预览只显示"数据前 N 字节" (即 payload, 不含协议头)
    PREVIEW_PAYLOAD_LEN = 16  # 默认 payload 预览长度

    # ── 校验和算法 ──
    def _ip_checksum(header: bytes) -> int:
        """计算 IP/ICMP 校验和 (反码求和)"""
        if len(header) % 2:
            header += b'\x00'
        s = 0
        for i in range(0, len(header), 2):
            s += (header[i] << 8) | header[i+1]
        while s >> 16:
            s = (s & 0xffff) + (s >> 16)
        return (~s) & 0xffff

    def _udp_checksum(src_ip: str, dst_ip: str, udp_hdr: bytes, payload: bytes) -> int:
        """计算 UDP 校验和 (含伪头: src_ip + dst_ip + 0 + 17 + udp_len)"""
        s_ip = _ip_to_bytes(src_ip)
        d_ip = _ip_to_bytes(dst_ip)
        pseudo = s_ip + d_ip + b'\x00\x11' + len(udp_hdr + payload).to_bytes(2, 'big')
        data = pseudo + udp_hdr + payload
        if len(data) % 2:
            data += b'\x00'
        s = 0
        for i in range(0, len(data), 2):
            s += (data[i] << 8) | data[i+1]
        while s >> 16:
            s = (s & 0xffff) + (s >> 16)
        csum = (~s) & 0xffff
        return 0 if csum == 0 else csum  # 0 等同于无校验 (RFC 768)

    def _tcp_checksum(src_ip: str, dst_ip: str, tcp_segment: bytes) -> int:
        """计算 TCP 校验和 (含伪头: src_ip + dst_ip + 0 + 6 + tcp_len)"""
        s_ip = _ip_to_bytes(src_ip)
        d_ip = _ip_to_bytes(dst_ip)
        pseudo = s_ip + d_ip + b'\x00\x06' + len(tcp_segment).to_bytes(2, 'big')
        data = pseudo + tcp_segment
        if len(data) % 2:
            data += b'\x00'
        s = 0
        for i in range(0, len(data), 2):
            s += (data[i] << 8) | data[i+1]
        while s >> 16:
            s = (s & 0xffff) + (s >> 16)
        csum = (~s) & 0xffff
        return csum

    def _recalc_all_checksums(pkt: bytearray):
        """重算报文中所有 checksum (IP/UDP/TCP/ICMP).
        pkt 必须是完整的 Ethernet II 帧 (>=14字节).
        自动识别 EtherType 和 IP proto 来确定 checksum 位置.
        """
        if len(pkt) < 14:
            return  # 太短, 不处理
        etype = (pkt[12] << 8) | pkt[13]
        # 提取 IP 层 src/dst (用于 UDP/TCP 伪头)
        if etype == 0x0800 and len(pkt) >= 34:
            # IPv4: offset 14, IHL 在 byte[14] 低 4 位
            ihl = (pkt[14] & 0x0f) * 4
            ip_start = 14
            ip_proto = pkt[14 + 9]
            sip_bytes = bytes(pkt[ip_start + 12 : ip_start + 16])
            dip_bytes = bytes(pkt[ip_start + 16 : ip_start + 20])
            src_ip = f'{sip_bytes[0]}.{sip_bytes[1]}.{sip_bytes[2]}.{sip_bytes[3]}'
            dst_ip = f'{dip_bytes[0]}.{dip_bytes[1]}.{dip_bytes[2]}.{dip_bytes[3]}'

            # 1) IP checksum (offset 14+10=24, 2字节)
            ip_hdr = bytes(pkt[ip_start : ip_start + ihl])
            ip_hdr_no_csum = ip_hdr[:10] + b'\x00\x00' + ip_hdr[12:]
            ip_cs = _ip_checksum(ip_hdr_no_csum)
            pkt[ip_start + 10] = (ip_cs >> 8) & 0xff
            pkt[ip_start + 11] = ip_cs & 0xff

            trans_start = ip_start + ihl
            if trans_start >= len(pkt):
                return

            if ip_proto == 17 and len(pkt) >= trans_start + 8:
                # 2) UDP checksum (offset trans_start+6, 2字节)
                udp_hdr = bytes(pkt[trans_start : trans_start + 8])
                payload = bytes(pkt[trans_start + 8 :])
                udp_hdr_no_csum = udp_hdr[:6] + b'\x00\x00'
                udp_cs = _udp_checksum(src_ip, dst_ip, udp_hdr_no_csum, payload)
                pkt[trans_start + 6] = (udp_cs >> 8) & 0xff
                pkt[trans_start + 7] = udp_cs & 0xff
            elif ip_proto == 6 and len(pkt) >= trans_start + 20:
                # 3) TCP checksum (offset trans_start+16, 2字节)
                tcp_seg = bytes(pkt[trans_start : ])
                tcp_seg_no_csum = tcp_seg[:16] + b'\x00\x00' + tcp_seg[18:]
                tcp_cs = _tcp_checksum(src_ip, dst_ip, tcp_seg_no_csum)
                pkt[trans_start + 16] = (tcp_cs >> 8) & 0xff
                pkt[trans_start + 17] = tcp_cs & 0xff
            elif ip_proto == 1 and len(pkt) >= trans_start + 4:
                # 4) ICMP checksum (offset trans_start+2, 2字节)
                icmp = bytes(pkt[trans_start : ])
                icmp_no_csum = icmp[:2] + b'\x00\x00' + icmp[4:]
                icmp_cs = _ip_checksum(icmp_no_csum)
                pkt[trans_start + 2] = (icmp_cs >> 8) & 0xff
                pkt[trans_start + 3] = icmp_cs & 0xff

    def _ip_to_bytes(ip: str) -> bytes:
        try:
            parts = ip.strip().split('.')
            if len(parts) == 4:
                return bytes(int(p) & 0xff for p in parts)
        except Exception:
            pass
        return b'\x00\x00\x00\x00'

    def _mac_to_bytes(mac: str) -> bytes:
        try:
            s = re.sub(r'[\s:-]', '', mac)
            if len(s) == 12:
                return bytes.fromhex(s)
        except Exception:
            pass
        return b'\x00' * 6

    # ── 默认 MAC (从网卡选中的条目提取; 没解析到则用全 0) ──
    def _t11_get_smac() -> bytes:
        nic = t11_nic.get() if 't11_nic' in dir() else ''
        # 简单返回 0, 实际硬件 MAC 需要额外 API; 这里用占位
        return b'\x00\x11\x22\x33\x44\x55'

    def _t11_get_dmac(dst_ip: str) -> bytes:
        # 用 ff:ff:ff:ff:ff:ff (广播) 作为默认目标 MAC
        return b'\xff\xff\xff\xff\xff\xff'

    def _t11_preview_hex(*_):
        """根据配置生成完整包: Ethernet II + (IPv4) + 传输层 + payload
        并自动计算 IP/UDP/ICMP 校验和
        ⚠ 关键: 从当前 t11_custom 中提取已编辑过的字段值, 避免覆盖用户编辑"""
        mode = t11_mode.get()
        proto = t11_proto.get()
        try:
            payload_len = max(0, min(int(t11_len.get()), 256))
        except ValueError:
            payload_len = PREVIEW_PAYLOAD_LEN
        if mode == 'custom':
            return
        # ── 关键: 从当前 hex 解析已有字段值 (避免覆盖用户编辑) ──
        try:
            h = re.sub(r'[\s,;]+', '', t11_custom.get())
            old_pkt = bytes.fromhex(h) if h else b''
        except ValueError:
            old_pkt = b''

        def _take(old, off, size, default):
            """从 old_pkt 的 [off, off+size) 取 size 字节, 不够则用 default"""
            if off < len(old) and off + size <= len(old):
                return old[off:off+size]
            return default

        if mode == 'random':
            payload = os.urandom(payload_len)
        elif mode == 'zero':
            payload = b'\x00' * payload_len
        elif mode == 'ff':
            payload = b'\xff' * payload_len
        elif mode == 'aa':
            payload = b'\xaa' * payload_len
        else:  # 'inc'
            payload = bytes(i % 256 for i in range(payload_len))

        import random as _r
        # 端口: 优先保留用户编辑的
        try:
            dst_port = int(t11_dst_port.get()) if t11_dst_port.get() else 0
        except ValueError:
            dst_port = 0
        # UDP/TCP 头在 Eth(14)+IP(20) 之后, sport/dport 在 34-37 字节
        old_sport = _take(old_pkt, 34, 2, None)
        old_dport = _take(old_pkt, 36, 2, None)
        if old_sport is not None:
            src_port = (old_sport[0] << 8) | old_sport[1]
        else:
            src_port = _r.randint(1024, 65535)
        if old_dport is not None and old_dport != b'\x00\x00':
            dst_port = (old_dport[0] << 8) | old_dport[1]

        # IP 地址: 优先保留用户编辑的 (sip 在 26-29, dip 在 30-33)
        old_sip = _take(old_pkt, 26, 4, None)
        old_dip = _take(old_pkt, 30, 4, None)
        if old_sip is not None:
            src_ip = f'{old_sip[0]}.{old_sip[1]}.{old_sip[2]}.{old_sip[3]}'
        else:
            src_ip = '192.168.1.10'
        if old_dip is not None and old_dip != b'\x00\x00\x00\x00':
            dst_ip = f'{old_dip[0]}.{old_dip[1]}.{old_dip[2]}.{old_dip[3]}'
        else:
            dst_ip = t11_dst_ip.get() or '192.168.1.100'
        sip_b = _ip_to_bytes(src_ip)
        dip_b = _ip_to_bytes(dst_ip)

        # MAC: 优先保留用户编辑的 (dmac 0-5, smac 6-11)
        old_dmac = _take(old_pkt, 0, 6, None)
        old_smac = _take(old_pkt, 6, 6, None)
        dmac = old_dmac if old_dmac is not None else b'\xff\xff\xff\xff\xff\xff'
        smac = old_smac if old_smac is not None else _t11_get_smac()

        # 协议号
        proto_num = {'UDP': 17, 'TCP': 6, 'ICMP': 1}.get(proto, 0)

        # 1) Ethernet II
        if proto == 'ARP':
            etype = b'\x08\x06'  # ARP
        else:
            etype = b'\x08\x00'  # IPv4
        eth = dmac + smac + etype

        # 2) 传输层 + IPv4 头
        if proto == 'UDP':
            udp_len = 8 + payload_len
            udp_hdr_no_csum = (src_port.to_bytes(2, 'big') +
                                dst_port.to_bytes(2, 'big') +
                                udp_len.to_bytes(2, 'big') +
                                b'\x00\x00')
            udp_csum = _udp_checksum(src_ip, dst_ip, udp_hdr_no_csum, payload)
            udp_hdr = udp_hdr_no_csum[:6] + udp_csum.to_bytes(2, 'big')
            trans = udp_hdr + payload
        elif proto == 'TCP':
            trans = (src_port.to_bytes(2, 'big') +
                     dst_port.to_bytes(2, 'big') +
                     _r.randint(0, 0xffffffff).to_bytes(4, 'big') +
                     (0).to_bytes(4, 'big') +
                     (0x5002).to_bytes(2, 'big') +
                     (65535).to_bytes(2, 'big') +
                     b'\x00\x00\x00\x00' +
                     payload)
        elif proto == 'ICMP':
            icmp_data = payload if payload else b'\x00' * 32
            # ICMP id/seq 保留
            old_id = _take(old_pkt, 38, 2, None)
            old_seq = _take(old_pkt, 40, 2, None)
            icmp_no_csum = bytes([0x08, 0x00]) + b'\x00\x00' + \
                            (old_id or _r.randint(0, 0xffff).to_bytes(2, 'big')) + \
                            (old_seq or _r.randint(0, 0xffff).to_bytes(2, 'big')) + \
                            icmp_data
            cs = _ip_checksum(icmp_no_csum)
            trans = bytes([0x08, 0x00]) + cs.to_bytes(2, 'big') + \
                     icmp_no_csum[4:]
        elif proto == 'ARP':
            arp = (b'\x00\x01' + b'\x08\x00' + b'\x06\x04' +
                   b'\x00\x01' +  # request
                   smac +  # SHA
                   sip_b +  # SPA
                   b'\x00\x00\x00\x00\x00\x00' +  # THA
                   dip_b)  # TPA
            pkt = eth + arp
            t11_custom.set(' '.join(f'{b:02X}' for b in pkt))
            return
        else:
            trans = payload

        # IPv4 头 (20 字节)
        ip_total_len = 20 + len(trans)
        # ident/flags 保留
        old_ident = _take(old_pkt, 18, 2, None)
        ip_hdr_no_csum = bytes([0x45, 0x00]) + \
                          ip_total_len.to_bytes(2, 'big') + \
                          (old_ident or _r.randint(0, 0xffff).to_bytes(2, 'big')) + \
                          b'\x40\x00' + \
                          bytes([64]) + \
                          bytes([proto_num]) + \
                          b'\x00\x00' + \
                          sip_b + dip_b
        ip_cs = _ip_checksum(ip_hdr_no_csum)
        ip_hdr = ip_hdr_no_csum[:10] + ip_cs.to_bytes(2, 'big') + ip_hdr_no_csum[12:]

        pkt = eth + ip_hdr + trans
        t11_custom.set(' '.join(f'{b:02X}' for b in pkt))

    # 模式 / 长度 变化重生成预览 (协议/端口/IP 只影响 ARP 例外分支, 已在函数内处理)
    t11_mode.trace_add('write', _t11_preview_hex)
    t11_len.trace_add('write', _t11_preview_hex)
    t11_proto.trace_add('write', _t11_preview_hex)  # ARP 例外处理

    # 自动同步 StringVar -> 当前流 dict (用户改任意 StringVar 即保存到当前流)
    def _t11_auto_save(*_):
        if t11_loading_stream:
            return
        _t11_save_current_to_stream()
    # nic 是全局的, 不加入自动保存 (切换流时不丢失)
    for _sv in (t11_proto, t11_dst_ip, t11_dst_port, t11_len,
                t11_mode, t11_rate, t11_custom):
        _sv.trace_add('write', _t11_auto_save)

    # 初始化一次: 让默认模式 (random) 也有预览
    try:
        _t11_preview_hex()
    except Exception as e:
        # 初始化预览失败时, 用基础 UDP 报文填充
        import random as _r2
        _default = (
            b'\xff\xff\xff\xff\xff\xff'  # dmac (广播)
            b'\x00\x11\x22\x33\x44\x55'  # smac
            b'\x08\x00'                   # EtherType IPv4
            b'\x45\x00'                   # ver_ihl, tos
            + (20 + 8 + 16).to_bytes(2, 'big')  # tlen
            + b'\x00\x01\x00\x00'         # ident, flags
            b'\x40\x11'                   # ttl, proto=UDP
            + b'\x00\x00'                 # csum (先填 0)
            + b'\xc0\xa8\x01\x0a'         # sip 192.168.1.10
            + b'\xc0\xa8\x01\x64'         # dip 192.168.1.100
            + (49152).to_bytes(2, 'big')  # sport
            + (8080).to_bytes(2, 'big')   # dport
            + (8 + 16).to_bytes(2, 'big') # udp len
            + b'\x00\x00'                 # udp csum
            + b'\x00' * 16                # payload
        )
        t11_custom.set(' '.join(f'{b:02X}' for b in _default))

    # 收发日志区 (按钮行放在日志框内的右下角)
    f11log = ttk.LabelFrame(t11, text=' 收发日志 ', )
    f11log.grid(row=1, column=0, sticky='nsew', padx=12, pady=(4, 8))
    f11log.grid_rowconfigure(1, weight=1)  # 日志 Text 占主区域
    f11log.grid_columnconfigure(0, weight=1)

    # 顶部工具栏: 勾选框 + 清空按钮 (右侧)
    log_toolbar = ttk.Frame(f11log, style='TFrame')
    log_toolbar.grid(row=0, column=0, columnspan=2, sticky='ew', padx=8, pady=(6, 2))
    ttk.Label(log_toolbar, text='每行: [HH:MM:SS.ms] [Tx/Rx] 内容', font=(F, 9),
              foreground=C['sub']).pack(side='left')
    ttk.Button(log_toolbar, text='🧹 清空日志', style='Small.TButton',
               command=lambda: _t11_clear_log()).pack(side='right', padx=(4, 0))
    ttk.Checkbutton(log_toolbar, text='保存日志', variable=t11_save_log,
                    command=lambda: _t11_toggle_save_log(),
                    style='TCheckbutton').pack(side='right', padx=(0, 6))

    # (流操作按钮已移至网络配置区右侧框内)

    t11_log = tk.Text(f11log, font=(M, 10), bg=C['ebg'], fg=C['fg'],
                      relief='flat', padx=10, pady=6, wrap='word',
                      state='normal')  # state=normal 允许框选 Ctrl+C 复制
    t11_log.bind('<Key>', lambda e: 'break')  # 拦截所有按键输入, 但允许 Ctrl+C 选择复制
    t11_log.grid(row=1, column=0, sticky='nsew', padx=4, pady=(2, 4))
    t11_ls = ttk.Scrollbar(f11log, orient='vertical', command=t11_log.yview)
    t11_ls.grid(row=1, column=1, sticky='ns', padx=(0, 4), pady=(2, 4))
    t11_log.configure(yscrollcommand=t11_ls.set)
    # 标签样式
    t11_log.tag_config('ts', foreground=C['sub'], font=(M, 8))
    t11_log.tag_config('tx_tag', foreground='#ea580c',
                       font=(M, 10, 'bold'))  # 发送: 橙色
    t11_log.tag_config('rx_tag', foreground='#16a34a',
                       font=(M, 10, 'bold'))  # 接收: 绿色
    t11_log.tag_config('sys_tag', foreground=C['blue'],
                       font=(M, 10, 'bold'))  # 系统: 蓝色

    # 按钮行 (放在收发日志框内的右下角, 右对齐)
    f11btn = ttk.Frame(f11log, style='TFrame')
    f11btn.grid(row=2, column=0, columnspan=2, sticky='e',
                padx=8, pady=(2, 6))

    t11_send_btn = ttk.Button(f11btn, text='▶ 开始发送',
                              style='Accent.TButton')
    t11_send_btn.pack(side='left', padx=(0, 6))
    t11_stop_btn = ttk.Button(f11btn, text='■ 停止', state='disabled',
                              style='Normal.TButton')
    t11_stop_btn.pack(side='left', padx=(0, 6))
    t11_single_btn = ttk.Button(f11btn, text='发送单包',
                                style='Normal.TButton')
    t11_single_btn.pack(side='left', padx=(0, 12))

    t11_sent_var = tk.StringVar(value='已发送: 0')
    t11_recv_var = tk.StringVar(value='已接收: 0')
    t11_rate_var = tk.StringVar(value='速率: 0 pps')
    ttk.Label(f11btn, textvariable=t11_sent_var, font=(F, 9, 'bold'),
              foreground=C['blue']).pack(side='left', padx=(0, 12))
    ttk.Label(f11btn, textvariable=t11_recv_var, font=(F, 9, 'bold'),
              foreground=C['green']).pack(side='left', padx=(0, 12))
    ttk.Label(f11btn, textvariable=t11_rate_var, font=(F, 9),
              foreground=C['sub']).pack(side='left')

    # (自定义Hex 已移至 "⚙ 报文编辑" 弹窗内)

    # --- 发送状态 ---
    t11_running = False
    t11_thread = None
    t11_sent_cnt = 0
    t11_recv_cnt = 0
    t11_rate_cnt = 0
    t11_rate_t0 = 0.0
    # --- 日志保存状态 ---
    t11_log_fp = None
    t11_log_path = ''

    def _t11_clear_log():
        t11_log.delete('1.0', 'end')

    def _t11_toggle_save_log():
        """复选框回调: 勾选时弹文件选择, 取消勾选时关闭文件句柄"""
        nonlocal t11_log_fp, t11_log_path
        if t11_save_log.get():
            default_name = ('net_log_' +
                            datetime.datetime.now().strftime('%Y%m%d_%H%M%S') +
                            '.log')
            fp = filedialog.asksaveasfilename(
                title='选择日志保存路径',
                defaultextension='.log',
                initialfile=default_name,
                filetypes=[('日志文件', '*.log'),
                           ('文本文件', '*.txt'),
                           ('所有文件', '*.*')])
            if not fp:
                t11_save_log.set(False)
                return
            try:
                t11_log_fp = open(fp, 'a', encoding='utf-8')
                t11_log_path = fp
                t11_log_fp.write(
                    f'# FPGA Toolbox Net Log\n'
                    f'# Started: {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}\n'
                    f'# Proto: {t11_proto.get()}  Dst: {t11_dst_ip.get()}:{t11_dst_port.get()}\n'
                    f'# ---\n')
                t11_log_fp.flush()
                t11_log.config(state='normal')
                now = datetime.datetime.now().strftime('%H:%M:%S')
                t11_log.insert('end', f'[{now}.000] ', 'ts')
                t11_log.insert('end', '[系统] ', 'sys_tag')
                t11_log.insert('end', f'日志已开启: {os.path.basename(fp)}\n')
                t11_log.see('end')
            except Exception as e:
                messagebox.showerror('打开日志失败', str(e))
                t11_log_fp = None
                t11_log_path = ''
                t11_save_log.set(False)
        else:
            if t11_log_fp:
                try:
                    t11_log_fp.write(
                        f'# Closed: {datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}\n')
                    t11_log_fp.close()
                except Exception:
                    pass
                t11_log_fp = None
                t11_log_path = ''
                t11_log.config(state='normal')
                now = datetime.datetime.now().strftime('%H:%M:%S')
                t11_log.insert('end', f'[{now}.000] ', 'ts')
                t11_log.insert('end', '[系统] ', 'sys_tag')
                t11_log.insert('end', '日志已关闭\n')
                t11_log.see('end')

    def _t11_write_log_to_file(direction, text):
        """把一行 [Rx]/[Tx]/[系统] 写入日志文件 (如已开启)"""
        if not t11_log_fp or t11_log_fp.closed:
            return
        try:
            now = datetime.datetime.now()
            ts = now.strftime('%Y-%m-%d %H:%M:%S') + \
                 f'.{now.microsecond // 1000:03d}'
            # 去除颜色/控制字符, 替换换行
            text = text.replace('\r', '').replace('\n', '\\n')
            t11_log_fp.write(f'[{ts}] [{direction}] {text}\n')
            t11_log_fp.flush()
        except Exception:
            try:
                t11_log_fp.close()
            except Exception:
                pass

    def _t11_log(msg, color=None, direction=None):
        """向日志框写入一条记录 (带时间戳 + 收发标志, 默认开启)
        direction: 'Tx' / 'Rx' / '系统' / None
        """
        t11_log.config(state='normal')
        # 时间戳 (毫秒级)
        now = datetime.datetime.now()
        ts = now.strftime('[%H:%M:%S.') + f'{now.microsecond // 1000:03d}] '
        t11_log.insert('end', ts, 'ts')
        # 收发标志
        if direction == 'Tx':
            t11_log.insert('end', '[Tx] ', 'tx_tag')
        elif direction == 'Rx':
            t11_log.insert('end', '[Rx] ', 'rx_tag')
        elif direction == '系统':
            t11_log.insert('end', '[系统] ', 'sys_tag')
        # 内容
        t11_log.insert('end', msg + '\n')
        t11_log.see('end')  # 自动滚动
        t11_log.config(state='normal')  # 保持 normal 以允许复制
        # 写文件
        if direction:
            _t11_write_log_to_file(direction, msg)

    def _t11_update_stats():
        t11_sent_var.set(f'已发送: {t11_sent_cnt}')
        t11_recv_var.set(f'已接收: {t11_recv_cnt}')
        elapsed = _time.time() - t11_rate_t0
        if elapsed > 0:
            t11_rate_var.set(f'速率: {int(t11_rate_cnt / elapsed)} pps')

    def _t11_send_one(stream=None):
        """发送单个包: 优先 raw socket (无封装), 失败自动回退 UDP socket (有封装)."""
        nonlocal t11_sent_cnt, t11_recv_cnt
        if stream is None:
            _t11_save_current_to_stream()
            stream = t11_streams[t11_current_idx]
        proto = stream.get('proto', 'UDP')
        dst_ip = stream.get('dst_ip', '').strip()
        try:
            dst_port = int(stream.get('dst_port', '0'))
        except ValueError:
            dst_port = 0
        custom = stream.get('custom', '').strip()
        nic = t11_nic.get()
        name = stream.get('name', '?')

        # 解析 hex
        try:
            h = re.sub(r'[\s,;]+', '', custom)
            data = bytearray(bytes.fromhex(h)) if h else bytearray()
        except ValueError:
            _t11_log('错误: 自定义Hex 格式无效', direction='系统')
            return False

        # custom 模式: 按 t11_len 自动补零/截断到目标长度
        _mode = stream.get('mode', 'random')
        if _mode == 'custom':
            try:
                target_len = max(0, min(int(stream.get('len', '0')), 65536))
            except ValueError:
                target_len = len(data)  # 无效则不干预
            if target_len > 0 and target_len != len(data):
                if target_len > len(data):
                    # 补零到目标长度
                    data += b'\x00' * (target_len - len(data))
                else:
                    # 截断
                    data = data[:target_len]

        # 自动重算 checksum, 确保发送的包校验正确
        _recalc_all_checksums(data)
        data = bytes(data)  # bytearray → bytes (ctypes.create_string_buffer 只认 bytes)

        # --- 默认发送: raw 优先 (ARP/ICMP/UDP/TCP/自定义), 失败回退 UDP socket ---
        if not data:
            _t11_log('⚠ 自定义Hex 为空', direction='系统')
            return False

        # 1) 尝试 raw (Npcap -> SOCK_RAW), 无封装
        try:
            n, info = _t11_raw_send(data)
            if info:
                _t11_log(f'[{name}] → raw {n}B [{info}]', direction='Tx')
            else:
                _t11_log(f'[{name}] → raw {n}B', direction='Tx')
            t11_sent_cnt += 1
            _t11_update_stats()
            return True
        except PermissionError:
            _t11_log('⚠ 无管理员权限, raw 不可用 → 回退 UDP 封装发送', direction='系统')
        except Exception as e:
            _t11_log(f'⚠ raw 失败 ({e}) → 回退 UDP 封装发送', direction='系统')

        # 2) 回退: UDP socket (用户 hex 被 OS 包一层, 但 Wireshark 能看到)
        try:
            n = _t11_udp_send(_t11_extract_ip(nic), dst_ip, dst_port, data)
            _t11_log(f'[{name}] → {dst_ip}:{dst_port}  UDP(OS封装) {n}B', direction='Tx')
            t11_sent_cnt += 1
            _t11_update_stats()
            return True
        except Exception as e:
            _t11_log(f'✘ 发送失败: {e}', direction='系统')
            return False


    def _t11_send_loop():
        """后台线程：持续发送 (遍历所有 enabled=True 的流, 各按各自速率发送)"""
        nonlocal t11_rate_cnt
        # 1) 先保存当前 StringVar 到流
        _t11_save_current_to_stream()
        # 2) 锁定所有启用的流 (深拷贝, 避免发送过程中配置被改)
        locked_streams = [dict(s) for s in t11_streams if s.get('enabled', True)]
        if not locked_streams:
            _t11_log('⚠ 没有启用的流, 停止发送', direction='系统')
            root.after(0, _t11_stop)
            return

        t11_rate_cnt = 0
        # 各流的间隔 (按各自 rate)
        next_t = []
        for s in locked_streams:
            try:
                pps = max(0, int(s.get('rate', '100')))
            except ValueError:
                pps = 0
            interval = 1.0 / pps if pps > 0 else 0
            next_t.append(_time.time() + interval if interval > 0 else float('inf'))

        idx = 0
        n = len(locked_streams)
        while t11_running:
            now = _time.time()
            stream = locked_streams[idx]
            # 到时间了就发
            if now >= next_t[idx]:
                try:
                    pps = max(1, int(stream.get('rate', '100')))
                except ValueError:
                    pps = 1
                interval = 1.0 / pps
                ok = _t11_send_one(stream)
                if ok:
                    t11_rate_cnt += 1
                next_t[idx] = now + interval
            # 找下一个最快要发的流
            idx = (idx + 1) % n
            # 短暂 sleep 避免 CPU 100%
            _time.sleep(0.001)
            # 每 1 秒更新速率显示
            if t11_rate_cnt > 0 and t11_rate_cnt % 50 == 0:
                root.after(0, _t11_update_stats)

    def _t11_start():
        nonlocal t11_running, t11_thread, t11_sent_cnt, t11_recv_cnt
        nonlocal t11_rate_cnt, t11_rate_t0
        if t11_running:
            return
        # 先保存当前 StringVar 到流, 然后开始发送
        _t11_save_current_to_stream()
        enabled_names = [s.get('name', '?') for s in t11_streams
                         if s.get('enabled', True)]
        if not enabled_names:
            messagebox.showinfo('提示', '请至少勾选 1 条流再开始发送')
            return
        t11_running = True
        t11_sent_cnt = 0
        t11_recv_cnt = 0
        t11_rate_cnt = 0
        t11_rate_t0 = _time.time()
        t11_send_btn.config(state='disabled')
        t11_stop_btn.config(state='normal')
        t11_thread = threading.Thread(target=_t11_send_loop, daemon=True)
        t11_thread.start()
        _t11_log(f'▶ 开始发送 {len(enabled_names)} 条流: '
                 f'{", ".join(enabled_names)}', direction='系统')

    def _t11_stop():
        nonlocal t11_running
        t11_running = False
        t11_send_btn.config(state='normal')
        t11_stop_btn.config(state='disabled')
        _t11_update_stats()
        _t11_log('■ 已停止', direction='系统')

    t11_send_btn.config(command=_t11_start)
    t11_stop_btn.config(command=_t11_stop)
    def _t11_send_all_single():
        """发送单包: 对所有启用的流各发 1 包 (按列表顺序)"""
        if t11_running:
            return
        _t11_save_current_to_stream()
        enabled = [s for s in t11_streams if s.get('enabled', True)]
        if not enabled:
            _t11_log('⚠ 没有启用的流', direction='系统')
            return
        for s in enabled:
            _t11_send_one(s)
    t11_single_btn.config(command=_t11_send_all_single)

    # 协议切换：隐藏/显示端口
    def _t11_proto_changed(*_):
        p = t11_proto.get()
        if p in ('ARP', 'ICMP'):
            t11_port_entry.config(state='disabled')
            t11_dst_port.set('')
        else:
            t11_port_entry.config(state='normal')
            if not t11_dst_port.get():
                t11_dst_port.set('8080')
    t11_proto.trace_add('write', _t11_proto_changed)

    # 初始化网卡
    ips = _t11_list_ips()
    if ips:
        t11_nic.set(ips[0])

    # ═══ 快捷键 + 拖拽 ═══
    root.bind('<F5>', lambda e: (
        t1_refresh() if nb.index(nb.select()) == 0 else None))
    # 全局快捷键：仅当焦点不在 Text 控件时生效
    def _global_ctrl_c(e):
        if not isinstance(root.focus_get(), tk.Text):
            t1_copy()
    def _global_ctrl_s(e):
        if not isinstance(root.focus_get(), tk.Text):
            t1_save_both()
    root.bind('<Control-c>', _global_ctrl_c)
    root.bind('<Control-s>', _global_ctrl_s)

    if _sys.platform == 'win32':
        try:
            import ctypes
            from ctypes import wintypes

            WM_DROPFILES = 0x0233
            GWLP_WNDPROC = -4

            hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
            ctypes.windll.shell32.DragAcceptFiles(hwnd, True)

            old_proc = ctypes.windll.user32.GetWindowLongPtrW(
                hwnd, GWLP_WNDPROC)

            WNDPROC = ctypes.WINFUNCTYPE(
                ctypes.c_longlong, ctypes.c_longlong,
                wintypes.UINT, ctypes.c_longlong, ctypes.c_longlong)

            @WNDPROC
            def wndproc(hwnd, msg, wparam, lparam):
                if msg == WM_DROPFILES:
                    buf = ctypes.create_unicode_buffer(260)
                    ctypes.windll.shell32.DragQueryFileW(
                        wparam, 0, buf, 260)
                    ctypes.windll.shell32.DragFinish(wparam)
                    root.after(0, t1_load, buf.value)
                    return 0
                return ctypes.windll.user32.CallWindowProcW(
                    WNDPROC(old_proc), hwnd, msg, wparam, lparam)

            ctypes.windll.user32.SetWindowLongPtrW(
                hwnd, GWLP_WNDPROC,
                ctypes.cast(wndproc, ctypes.c_void_p).value)
        except Exception:
            pass

    # ══════════════════════════════════════════════════════════════
    # ══════════════════════════════════════════════════════════════
