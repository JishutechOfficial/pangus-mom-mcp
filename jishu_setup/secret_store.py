# -*- coding: utf-8 -*-
"""密钥存储：只用标准库，按平台选后端。

  Windows  凭据管理器（advapi32 CredWriteW / CredReadW，ctypes 直调，不装任何包）
  macOS    钥匙串（/usr/bin/security）
  Linux    Secret Service（secret-tool，GNOME Keyring / KWallet）
  兜底     ~/.jishutech/secrets.json，权限 600（只有找不到上面三种时才用，status 里会如实标出）

条目名：jishutech-mcp/<产品>/<键>，例如 jishutech-mcp/pangus/pass
"""
import json
import os
import shutil
import subprocess
import sys

SERVICE = 'jishutech-mcp'


def _target(product, key):
    return f'{SERVICE}/{product}/{key}'


# ---------------------------------------------------------------- Windows
class _WinCred:
    name = 'Windows 凭据管理器'

    def __init__(self):
        import ctypes
        from ctypes import wintypes
        self.ct = ctypes
        self.adv = ctypes.WinDLL('advapi32', use_last_error=True)

        class FILETIME(ctypes.Structure):
            _fields_ = [('dwLowDateTime', wintypes.DWORD), ('dwHighDateTime', wintypes.DWORD)]

        class CREDENTIAL(ctypes.Structure):
            _fields_ = [('Flags', wintypes.DWORD), ('Type', wintypes.DWORD), ('TargetName', wintypes.LPWSTR),
                        ('Comment', wintypes.LPWSTR), ('LastWritten', FILETIME),
                        ('CredentialBlobSize', wintypes.DWORD), ('CredentialBlob', ctypes.POINTER(ctypes.c_char)),
                        ('Persist', wintypes.DWORD), ('AttributeCount', wintypes.DWORD),
                        ('Attributes', ctypes.c_void_p), ('TargetAlias', wintypes.LPWSTR),
                        ('UserName', wintypes.LPWSTR)]
        self.CRED = CREDENTIAL
        P = ctypes.POINTER(CREDENTIAL)
        self.adv.CredWriteW.argtypes = [P, wintypes.DWORD]
        self.adv.CredWriteW.restype = wintypes.BOOL
        self.adv.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(P)]
        self.adv.CredReadW.restype = wintypes.BOOL
        self.adv.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
        self.adv.CredDeleteW.restype = wintypes.BOOL
        self.adv.CredFree.argtypes = [ctypes.c_void_p]

    def set(self, product, key, value):
        ct = self.ct
        blob = value.encode('utf-8')
        buf = ct.create_string_buffer(blob, len(blob))
        c = self.CRED()
        c.Type = 1                      # CRED_TYPE_GENERIC
        c.TargetName = _target(product, key)
        c.Comment = '极枢 MCP 连接密钥'
        c.CredentialBlobSize = len(blob)
        c.CredentialBlob = ct.cast(buf, ct.POINTER(ct.c_char))
        c.Persist = 2                   # CRED_PERSIST_LOCAL_MACHINE
        c.UserName = f'{product}.{key}'
        if not self.adv.CredWriteW(ct.byref(c), 0):
            raise OSError(f'写入凭据管理器失败（错误码 {ct.get_last_error()}）')

    def get(self, product, key):
        ct = self.ct
        p = ct.POINTER(self.CRED)()
        if not self.adv.CredReadW(_target(product, key), 1, 0, ct.byref(p)):
            return None
        try:
            n = p.contents.CredentialBlobSize
            return ct.string_at(p.contents.CredentialBlob, n).decode('utf-8') if n else ''
        finally:
            self.adv.CredFree(p)

    def delete(self, product, key):
        self.adv.CredDeleteW(_target(product, key), 1, 0)


# ---------------------------------------------------------------- macOS
class _MacKeychain:
    name = 'macOS 钥匙串'

    def _run(self, args, inp=None):
        return subprocess.run(['/usr/bin/security'] + args, input=inp, capture_output=True, text=True,
                              stdin=None if inp is not None else subprocess.DEVNULL)

    def set(self, product, key, value):
        # security 不支持从标准输入读密码；-U 覆盖已有条目
        r = self._run(['add-generic-password', '-U', '-s', SERVICE, '-a', f'{product}/{key}',
                       '-l', _target(product, key), '-w', value])
        if r.returncode != 0:
            raise OSError('写入钥匙串失败：' + (r.stderr or '').strip()[:200])

    def get(self, product, key):
        r = self._run(['find-generic-password', '-s', SERVICE, '-a', f'{product}/{key}', '-w'])
        return r.stdout.rstrip('\n') if r.returncode == 0 else None

    def delete(self, product, key):
        self._run(['delete-generic-password', '-s', SERVICE, '-a', f'{product}/{key}'])


# ---------------------------------------------------------------- Linux
class _SecretTool:
    name = 'Secret Service（secret-tool）'

    def _attrs(self, product, key):
        return ['service', SERVICE, 'account', f'{product}/{key}']

    def set(self, product, key, value):
        r = subprocess.run(['secret-tool', 'store', '--label', _target(product, key)] + self._attrs(product, key),
                           input=value, capture_output=True, text=True)
        if r.returncode != 0:
            raise OSError('写入 Secret Service 失败：' + (r.stderr or '').strip()[:200])

    def get(self, product, key):
        r = subprocess.run(['secret-tool', 'lookup'] + self._attrs(product, key), capture_output=True, text=True,
                           stdin=subprocess.DEVNULL)
        return r.stdout if r.returncode == 0 and r.stdout != '' else None

    def delete(self, product, key):
        subprocess.run(['secret-tool', 'clear'] + self._attrs(product, key), capture_output=True,
                       stdin=subprocess.DEVNULL)


# ---------------------------------------------------------------- 兜底文件
class _File:
    name = '本地文件（仅当前用户可读，未加密）'

    def __init__(self, path):
        self.path = path

    def _load(self):
        try:
            with open(self.path, encoding='utf-8') as f:
                return json.load(f)
        except Exception:
            return {}

    def _save(self, d):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        tmp = self.path + '.tmp'
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False)
        os.replace(tmp, self.path)
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def set(self, product, key, value):
        d = self._load()
        d[_target(product, key)] = value
        self._save(d)

    def get(self, product, key):
        return self._load().get(_target(product, key))

    def delete(self, product, key):
        d = self._load()
        if d.pop(_target(product, key), None) is not None:
            self._save(d)


class _Memory:
    """测试用。"""
    name = '内存（测试）'

    def __init__(self):
        self.d = {}

    def set(self, product, key, value):
        self.d[(product, key)] = value

    def get(self, product, key):
        return self.d.get((product, key))

    def delete(self, product, key):
        self.d.pop((product, key), None)


_BACKEND = None


def backend(config_dir):
    global _BACKEND
    if _BACKEND is not None:
        return _BACKEND
    forced = os.environ.get('JISHU_SECRET_BACKEND', '').lower()
    if forced == 'memory':
        _BACKEND = _Memory()
    elif forced == 'file':
        _BACKEND = _File(os.path.join(config_dir, 'secrets.json'))
    elif sys.platform == 'win32':
        _BACKEND = _WinCred()
    elif sys.platform == 'darwin' and os.path.exists('/usr/bin/security'):
        _BACKEND = _MacKeychain()
    elif shutil.which('secret-tool') and os.environ.get('DBUS_SESSION_BUS_ADDRESS'):
        _BACKEND = _SecretTool()
    else:
        _BACKEND = _File(os.path.join(config_dir, 'secrets.json'))
    return _BACKEND


def reset_backend():
    global _BACKEND
    _BACKEND = None
