"""Manual local metadata check. No file bodies, paths in reports, or network APIs."""
import os
import stat
import sys
from datetime import datetime
from pathlib import Path


def accessible_folder(path):
    if not path.is_absolute() or path.parent == path or '..' in path.parts:
        return False
    if os.name == 'nt':
        import ctypes
        if len(path.drive) != 2 or ctypes.windll.kernel32.GetDriveTypeW(path.anchor) != 3:
            return False
    for entry in (*reversed(path.parents), path):
        meta = entry.lstat()
        if not stat.S_ISDIR(meta.st_mode) or linked(meta):
            return False
    return True


def linked(meta):
    return stat.S_ISLNK(meta.st_mode) or bool(getattr(meta, 'st_file_attributes', 0) & 0x400)


def summary(folder, limit=500000, progress=None):
    count = size = seen = 0
    latest = None
    pending = [folder]
    partial = False
    while pending:
        current = pending.pop()
        try:
            if not accessible_folder(current):
                partial = True
                continue
            with os.scandir(current) as entries:
                for entry in entries:
                    seen += 1
                    if seen > limit:
                        partial = True
                        pending.clear()
                        break
                    if progress and seen % 10000 == 0:
                        progress(seen)
                    try:
                        meta = entry.stat(follow_symlinks=False)
                        if linked(meta):
                            partial = True
                        elif stat.S_ISDIR(meta.st_mode):
                            pending.append(Path(entry.path))
                        elif stat.S_ISREG(meta.st_mode):
                            count += 1
                            size += meta.st_size
                            latest = meta.st_mtime if latest is None else max(latest, meta.st_mtime)
                        else:
                            partial = True
                    except OSError:
                        partial = True
        except OSError:
            partial = True
    try:
        stamp = datetime.fromtimestamp(latest).strftime('%Y-%m-%d %H:%M') if latest is not None else '无'
    except (ValueError, OverflowError, OSError):
        stamp = '未知'
    return ('部分统计（存在链接、访问限制或超出上限）' if partial else '已统计') + (
        f' · 文件 {count:,} 个 · 逻辑大小 {size:,} 字节 · 最近文件修改时间 {stamp}')


def parse_extents(payload):
    """Windows VOLUME_DISK_EXTENTS with 8-byte aligned DISK_EXTENT records."""
    import struct
    if len(payload) < 8:
        return None
    count = struct.unpack_from('<I', payload)[0]
    if not 1 <= count <= 256 or len(payload) != 8 + count * 24:
        return None
    disks = set()
    for index in range(count):
        number, offset, size = struct.unpack_from('<I4xqq', payload, 8 + index * 24)
        if number == 0xffffffff or offset < 0 or size <= 0:
            return None
        disks.add(number)
    return disks


def disk_numbers(drive):
    """Query only volume layout, without read/write access to volume data."""
    if (sys.platform != 'win32' or len(drive) != 2 or drive[1] != ':' or
            drive[0] not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ'):
        return None
    import ctypes as ct
    from ctypes import wintypes as win
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    create = kernel.CreateFileW
    create.restype = win.HANDLE
    create.argtypes = (win.LPCWSTR, win.DWORD, win.DWORD, win.LPVOID,
                       win.DWORD, win.DWORD, win.HANDLE)
    query = kernel.DeviceIoControl
    query.restype = win.BOOL
    query.argtypes = (win.HANDLE, win.DWORD, win.LPVOID, win.DWORD, win.LPVOID,
                      win.DWORD, ct.POINTER(win.DWORD), win.LPVOID)
    close = kernel.CloseHandle
    close.restype = win.BOOL
    close.argtypes = (win.HANDLE,)
    handle = create('\\\\.\\' + drive, 0, 3, None, 3, 0, None)
    if handle in (None, win.HANDLE(-1).value):
        return None
    try:
        buffer = ct.create_string_buffer(8 + 256 * 24)
        used = win.DWORD()
        # IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS
        if query(handle, 0x00560000, None, 0, buffer, len(buffer), ct.byref(used), None):
            return parse_extents(buffer.raw[:used.value])
        return None
    finally:
        close(handle)


def storage_note(first, second, lookup=disk_numbers):
    if first.drive and first.drive.casefold() == second.drive.casefold():
        return '同一盘符，不能作为独立硬盘备份。'
    try:
        left, right = lookup(first.drive), lookup(second.drive)
    except (AttributeError, OSError):
        left = right = None
    if not left or not right:
        return '磁盘编号未知。请用 Windows 磁盘管理核对，不要仅凭盘符判断。'
    shared = left & right
    if shared:
        ids = '、'.join(map(str, sorted(shared)))
        return f'两个盘符共用 Windows 磁盘编号 {ids}，存在同时丢失风险，不能当作独立硬盘备份。'
    return 'Windows 磁盘编号未重合。虚拟磁盘或存储池仍可能共用硬件，不能据此确认备份安全。'


def relation(first, second):
    if first == second or os.path.samefile(first, second):
        return '两个目录相同，请重新核对微信中的备份位置。'
    if any(os.path.samefile(first, parent) for parent in second.parents) or any(
            os.path.samefile(second, parent) for parent in first.parents):
        return '两个目录存在包含关系，统计可能重叠，请勿相加。'
    return '两个目录路径分开。'


def main():
    if sys.platform != 'win32':
        print('请在 Windows 本机运行。')
        return 1
    import tkinter as tk
    from tkinter.filedialog import askdirectory
    root = tk.Tk()
    root.withdraw()
    print('仅选微信设置中显示的专用文件夹。不要选择用户主目录、整个文档目录或云盘。')
    print('按所选用途分别统计，不识别账号或备份格式。每个目录最多检查 50 万个条目。')
    print('只检查本机固定盘编号和文件属性，跳过链接，不打开正文。取消可跳过，Ctrl+C 停止。')
    print('微信备份状态待核实。请在微信管理备份中核对完成时间与会话范围。')
    first = None
    try:
        for index, label in enumerate(('微信数据目录', '微信管理备份中显示的备份目录')):
            print('\n请选择' + label, flush=True)
            raw = askdirectory(parent=root, title='选择后统计文件属性 · ' + label, mustexist=True)
            if not raw:
                print('未选择，状态未知。')
                continue
            folder = Path(raw)
            try:
                if not accessible_folder(folder) or folder in (Path.home(), Path.home() / 'Documents',
                                                               Path.home() / 'Desktop', Path.home() / 'Downloads'):
                    print('请选本机固定盘的专用子目录，不支持链接或常用个人根目录。')
                    continue
                if not index:
                    if folder.name.lower() not in ('xwechat_files', 'wechat files'):
                        print('未识别为常用数据目录，已跳过。')
                        continue
                    first = folder
                elif first:
                    print(relation(first, folder))
                    print(storage_note(first, folder))
                    if os.path.samefile(first, folder):
                        continue
                print(label, summary(folder, progress=lambda n: print(f'已检查 {n:,} 个条目', flush=True)))
            except OSError:
                print('目录不可访问，状态未知。')
    finally:
        root.destroy()
    print('\n文件修改时间不能代表备份时间。无法确认完整性或可恢复性。未执行导入。')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (KeyboardInterrupt, EOFError):
        print('已停止。')
        sys.exit(1)
    except ImportError:
        print('当前 Python 缺少图形目录选择组件。请在微信管理备份内核对。')
        sys.exit(1)
    except Exception:
        print('无法完成检查，请在微信管理备份内核对。')
        sys.exit(1)
