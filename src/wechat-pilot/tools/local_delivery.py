"""Extract a pinned offline trial on a local fixed drive, without launching it."""
import hashlib
import io
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import sys
import zipfile


def check_folder(path):
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 1024:
        raise ValueError('目标路径中有链接或非目录')


def verify_tree(target, files):
    """Check the entire directory layout before opening any expected file."""
    children = {}
    for name in files:
        path = target / name
        while path != target:
            children.setdefault(path.parent, set()).add(path.name)
            path = path.parent
    for folder in sorted(children, key=lambda path: len(path.parts)):
        check_folder(folder)
        if {p.name for p in folder.iterdir()} != children[folder]:
            raise ValueError('目录缺件或有额外文件，未覆盖。请使用完整的独立版本目录')
    for name, data in files.items():
        path = target / name
        info = path.lstat()
        if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                or getattr(info, 'st_file_attributes', 0) & 1024
                or info.st_size != len(data)):
            raise ValueError('文件类型或大小异常，未覆盖')
    for name, data in files.items():
        with (target / name).open('rb') as stream:
            if stream.read(len(data) + 1) != data:
                raise ValueError('文件内容与随附版本不同，未覆盖')


def unpack(blob, digest, root, folders, version, *, verify_only=False):
    if hashlib.sha256(blob).hexdigest() != digest:
        raise ValueError('压缩包校验失败')
    if not re.fullmatch(r'V0\.\d+', version):
        raise ValueError('版本号无效')
    files = {}
    with zipfile.ZipFile(io.BytesIO(blob)) as archive:
        seen = set()
        if sum(e.file_size for e in archive.infolist()) > 32 * 1024**2:
            raise ValueError('解压大小超限')
        for e in archive.infolist():
            name = e.filename
            if (name.lower() in seen or stat.S_ISLNK(e.external_attr >> 16)
                    or any(not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*', part)
                           or part.endswith('.') or PureWindowsPath(part).is_reserved()
                           for part in name.split('/'))):
                raise ValueError('包内文件名异常')
            seen.add(name.lower())
            files[name] = archive.read(e)
    if not all(files.get(n) for n in ['Start.cmd', 'serve.py', 'Secretary.html']) or (
            "const deviceVersion='" + version + "';").encode() not in files['Secretary.html']:
        raise ValueError('缺少启动文件或版本不符')
    check_folder(root)
    for part in folders:
        if not part or part in ('.', '..') or any(c in part for c in ':/\\') or part.endswith((' ', '.')) or 'onedrive' in part.lower():
            raise ValueError('交付路径异常')
        root = root / part
        if not verify_only:
            root.mkdir(exist_ok=True)
        check_folder(root)
    target = root / version
    if not verify_only:
        target.mkdir(exist_ok=True)
    check_folder(target)
    if verify_only or any(target.iterdir()):
        verify_tree(target, files)
        return target / 'Start.cmd'
    for name in sorted(files, key=lambda n: n == 'Start.cmd'):
        path = target / name
        parent = target
        for part in name.split('/')[:-1]:
            parent = parent / part
            parent.mkdir(exist_ok=True)
            check_folder(parent)
        with path.open('xb') as stream:
            stream.write(files[name])
    verify_tree(target, files)
    return target / 'Start.cmd'


def main(drive, folders, version, digest):
    if sys.argv[1:] not in ([], ['--verify']):
        raise ValueError('只支持 --verify 只读复核或不加参数部署')
    verify_only = bool(sys.argv[1:])
    if os.name != 'nt':
        raise ValueError('请在目标 Windows 电脑运行')
    import ctypes
    if ctypes.windll.kernel32.GetDriveTypeW(ctypes.c_wchar_p(drive)) != 3:
        raise ValueError('指定盘符不是本机固定磁盘')
    target = Path(drive, *folders, version)
    for key in ('OneDrive', 'OneDriveCommercial', 'OneDriveConsumer'):
        if os.environ.get(key) and Path(os.environ[key]) in (target, *target.parents):
            raise ValueError('目标位于已知同步目录')
    with zipfile.ZipFile(sys.argv[0]) as delivery:
        blob = delivery.read('trial.zip')
    launcher = unpack(blob, digest, Path(drive), folders, version, verify_only=verify_only)
    print(version, '只读复核通过' if verify_only else '部署复核通过', '· 未启动程序')
    print('启动文件位于')
    print(launcher)
