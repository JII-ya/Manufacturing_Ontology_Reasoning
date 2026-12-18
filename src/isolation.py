"""Fail-closed Linux filesystem isolation, without user namespaces or root.

Landlock is enforced before exec; its rules and seccomp restrictions descend to
all method subprocesses. No evaluator import, inherited secrets, open file
descriptors, host home directory, or unsandboxed fallback is provided.

Default networking is disabled. Explicit tcp_port mode permits TCP on exactly
that port, but Landlock does NOT restrict the destination host. Configure local
services on 127.0.0.1; this mode does not claim IP/loopback enforcement. AF_UNIX,
UDP, raw sockets and io_uring are denied in both modes to avoid proxy bypasses.
Anonymous AF_UNIX stream socketpairs remain available for local process
communication; named UNIX socket connections are denied. PostgreSQL workers
connect over loopback TCP.

Sources: https://docs.kernel.org/userspace-api/landlock.html
         https://docs.kernel.org/userspace-api/seccomp_filter.html
"""
from __future__ import annotations
import argparse
import ctypes
import errno
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_FORBIDDEN = []  # Explicit evaluator/config/source paths supplied by launcher.
SYS_CREATE, SYS_ADD, SYS_RESTRICT = 444, 445, 446
READ = (1 << 0) | (1 << 2) | (1 << 3)
WRITE = (1 << 1) | (1 << 4) | (1 << 5) | (1 << 7) | (1 << 8) | (1 << 12) | (1 << 13) | (1 << 14)
FILE_RIGHTS = (1 << 0) | (1 << 1) | (1 << 2) | (1 << 14) | (1 << 15)


class IsolationUnavailable(RuntimeError):
    pass


class Ruleset(ctypes.Structure):
    _fields_ = [('handled_access_fs',ctypes.c_uint64),('handled_access_net',ctypes.c_uint64),('scoped',ctypes.c_uint64)]


class PathRule(ctypes.Structure):
    _pack_ = 1
    _fields_ = [('allowed_access',ctypes.c_uint64),('parent_fd',ctypes.c_int32)]


class PortRule(ctypes.Structure):
    _fields_ = [('allowed_access',ctypes.c_uint64),('port',ctypes.c_uint64)]


class BPF(ctypes.Structure):
    _fields_ = [('code',ctypes.c_ushort),('jt',ctypes.c_ubyte),('jf',ctypes.c_ubyte),('k',ctypes.c_uint32)]


class BPFProgram(ctypes.Structure):
    _fields_ = [('length',ctypes.c_ushort),('filters',ctypes.POINTER(BPF))]


def _libc():
    if platform.system() != 'Linux' or platform.machine() != 'x86_64':
        raise IsolationUnavailable('UNSUPPORTED_ARCHITECTURE')
    libc = ctypes.CDLL(None,use_errno=True)
    libc.syscall.restype = ctypes.c_long
    return libc


def _checked(result,operation):
    if result < 0:
        raise IsolationUnavailable(operation+':'+errno.errorcode.get(ctypes.get_errno(),'UNKNOWN'))
    return result


def abi_version():
    libc = _libc()
    return _checked(libc.syscall(SYS_CREATE,ctypes.c_void_p(),ctypes.c_size_t(0),ctypes.c_uint(1)),'LANDLOCK_UNAVAILABLE')


def _runtime_paths():
    # No whole /etc, /proc, /sys, /home, /tmp or project tree is granted.
    paths = ['/usr','/lib','/lib64','/bin','/etc/ld.so.cache','/etc/localtime',
             '/dev/urandom','/dev/random','/proc/self/stat','/proc/self/status',
             '/proc/self/limits','/proc/meminfo','/proc/cpuinfo','/proc/sys/kernel/osrelease',
             '/sys/devices/system/cpu','/sys/fs/cgroup']
    return [Path(p) for p in paths if Path(p).exists()]


def validate_policy(policy):
    if {'HOME','home','CODEX_HOME'}.intersection(policy.get('env',{})):
        raise ValueError('RESERVED_ENVIRONMENT_KEY')
    protected = [p.resolve() for p in DEFAULT_FORBIDDEN] + [Path(p).resolve() for p in policy.get('forbidden',[])]
    # Resolved roots prevent an allowlisted symlink from granting its target.
    read = [Path(p).resolve(strict=True) for p in policy.get('read_only',[])]
    write = [Path(p).resolve(strict=True) for p in policy.get('read_write',[])]
    for root in read+write:
        if root in {Path('/'), PROJECT, PROJECT.parent, Path('/tmp'), Path('/home')}:
            raise ValueError('OVERBROAD_ALLOWLIST')
        if any(secret == root or secret.is_relative_to(root) or root.is_relative_to(secret) for secret in protected):
            raise ValueError('ALLOWLIST_OVERLAPS_EVALUATOR')
    port = policy.get('tcp_port')
    if port is not None and (type(port) is not int or not 1024 <= port <= 65535):
        raise ValueError('INVALID_TCP_PORT')
    cwd = Path(policy['cwd']).resolve(strict=True)
    if not any(cwd == root or cwd.is_relative_to(root) for root in read+write):
        raise ValueError('CWD_OUTSIDE_ALLOWLIST')
    # Runtime paths must not be used to smuggle method/evaluator trees.
    runtime = [p.resolve(strict=True) for p in _runtime_paths()]
    if any(secret == root or secret.is_relative_to(root) for root in runtime for secret in protected):
        raise ValueError('EVALUATOR_INSIDE_RUNTIME')
    return read,write,runtime,cwd


def _seccomp(libc,tcp_enabled):
    # x86_64 native ABI only; reject x32/foreign ABI, ptrace/process memory/fd
    # acquisition and io_uring bypasses. EPERM is fail-closed.
    deny = 0x00050000 | errno.EPERM
    allow = 0x7fff0000
    ins = [BPF(0x20,0,0,4),BPF(0x15,1,0,0xc000003e),BPF(0x06,0,0,0x80000000),
           BPF(0x20,0,0,0),BPF(0x45,0,1,0x40000000),BPF(0x06,0,0,deny)]
    forbidden = [101,310,311,425,426,427,438]
    if not tcp_enabled:
        forbidden += [41,42,43,44,45,46,47,49,50,288,299,307]
    for number in forbidden:
        ins += [BPF(0x15,0,1,number),BPF(0x06,0,0,deny)]
    # Allow private connected stream pairs without a filesystem/abstract endpoint.
    # AF_UNIX socket() remains denied below.
    ins += [BPF(0x15,0,8,53),BPF(0x20,0,0,16),BPF(0x15,1,0,1),
            BPF(0x06,0,0,deny),BPF(0x20,0,0,24),BPF(0x54,0,0,15),
            BPF(0x15,0,1,1),BPF(0x06,0,0,allow),BPF(0x06,0,0,deny)]
    if tcp_enabled:
        # If socket: domain must be AF_INET/AF_INET6 and type SOCK_STREAM.
        ins += [BPF(0x15,0,8,41),BPF(0x20,0,0,16),BPF(0x15,2,0,2),
                BPF(0x15,1,0,10),BPF(0x06,0,0,deny),BPF(0x20,0,0,24),
                BPF(0x54,0,0,15),BPF(0x15,1,0,1),BPF(0x06,0,0,deny)]
    ins += [BPF(0x06,0,0,allow)]
    array = (BPF*len(ins))(*ins)
    program = BPFProgram(len(ins),array)
    _checked(libc.prctl(22,2,ctypes.byref(program),0,0),'SECCOMP_ENFORCEMENT_FAILED')


def enforce(policy):
    """Only call in the dedicated single-threaded launcher before exec."""
    read,write,runtime,cwd = validate_policy(policy)
    abi = abi_version()
    if abi < 6:
        raise IsolationUnavailable('LANDLOCK_ABI_6_REQUIRED')
    libc = _libc()
    # ABI >= 5 supports through IOCTL_DEV; ABI >= 6 scopes signals/abstract IPC.
    attr = Ruleset((1 << 16)-1,3,3)
    ruleset = _checked(libc.syscall(SYS_CREATE,ctypes.byref(attr),ctypes.sizeof(attr),0),'RULESET_CREATE_FAILED')
    try:
        def path_rule(path,rights):
            if not path.is_dir():
                rights &= FILE_RIGHTS
            fd = os.open(path,os.O_PATH | os.O_CLOEXEC)
            try:
                rule = PathRule(rights,fd)
                _checked(libc.syscall(SYS_ADD,ruleset,1,ctypes.byref(rule),0),'PATH_RULE_FAILED')
            finally:
                os.close(fd)
        for path in sorted(set(read+runtime)):
            path_rule(path,READ)
        for path in sorted(set(write)):
            path_rule(path,READ | WRITE)
        path_rule(Path('/dev/null'),(1 << 1) | (1 << 2) | (1 << 14))
        if policy.get('tcp_port') is not None:
            rule = PortRule(3,policy['tcp_port'])
            _checked(libc.syscall(SYS_ADD,ruleset,2,ctypes.byref(rule),0),'PORT_RULE_FAILED')
        _checked(libc.prctl(38,1,0,0,0),'NO_NEW_PRIVS_FAILED')
        _checked(libc.syscall(SYS_RESTRICT,ruleset,0),'LANDLOCK_ENFORCEMENT_FAILED')
    finally:
        os.close(ruleset)
    _seccomp(libc,policy.get('tcp_port') is not None)
    os.chdir(cwd)
    return abi


def command_for(command,*,read_only,read_write,forbidden=(),cwd=None,tcp_port=None,env=None):
    if not command or not read_write:
        raise ValueError('COMMAND_AND_WRITABLE_WORKDIR_REQUIRED')
    policy = {'read_only':[str(Path(p).absolute()) for p in read_only],
              'read_write':[str(Path(p).absolute()) for p in read_write],
              'forbidden':[str(Path(p).absolute()) for p in forbidden],
              'cwd':str(Path(cwd or read_write[0]).absolute()),'tcp_port':tcp_port,
              'env':dict(env or {})}
    validate_policy(policy)
    return [sys.executable,'-I',str(Path(__file__).resolve()),'--policy-json',json.dumps(policy),'--',*map(str,command)]


def launch(command,*,read_only,read_write,forbidden=(),cwd=None,tcp_port=None,env=None,timeout=60):
    args = command_for(command,read_only=read_only,read_write=read_write,forbidden=forbidden,
                       cwd=cwd,tcp_port=tcp_port,env=env)
    return subprocess.run(args,stdin=subprocess.DEVNULL,capture_output=True,text=True,
                          close_fds=True,timeout=timeout,env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'})


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--policy-json',required=True)
    parser.add_argument('command',nargs=argparse.REMAINDER)
    args=parser.parse_args()
    command=args.command[1:] if args.command[:1]==['--'] else args.command
    try:
        policy=json.loads(args.policy_json)
        if not command:
            raise ValueError('COMMAND_REQUIRED')
        # All existing fds except public stdio are closed before enforcement.
        fds=[int(fd) for fd in os.listdir('/proc/self/fd') if fd.isdigit() and int(fd)>2]
        for fd in fds:
            try: os.close(fd)
            except OSError: pass
        clean={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','TZ':'UTC',
               'TMPDIR':policy['read_write'][0],
               'PYTHONDONTWRITEBYTECODE':'1','PYTHONNOUSERSITE':'1'}
        clean.update(policy.get('env',{}))
        os.environ.clear();os.environ.update(clean)
        enforce(policy)
        os.execvpe(command[0],command,clean)
    except (OSError,ValueError,IsolationUnavailable) as exc:
        # Never echo private content or arbitrary subprocess arguments.
        print(json.dumps({'isolation_ready':False,'error_type':type(exc).__name__,
                          'error_code':str(exc).split(':',1)[0] if isinstance(exc,(ValueError,IsolationUnavailable)) else errno.errorcode.get(exc.errno,'OS_ERROR')}),file=sys.stderr)
        return 125


if __name__=='__main__':
    raise SystemExit(main())
