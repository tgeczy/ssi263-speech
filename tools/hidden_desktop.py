"""A desktop nobody sees, for the Windows tests: no check's window comes up in front of the person at the machine, takes
the keyboard, or is read out by their screen reader.

A Windows desktop is a set of windows with a keyboard focus of its own; only the input desktop is on the screen.  A
process started on another desktop works as ever (its windows are made, shown, sent messages, read through MSAA), but
nothing of it is drawn and it can never be in front.  So the suite makes one desktop for the run and starts itself
again on it: every check, and whatever a check starts, is then on that desktop without knowing (a process starts on
its parent's desktop unless told otherwise).  Python's subprocess cannot name a desktop (its STARTUPINFO has no
lpDesktop), which is why the one start that needs it is made here with CreateProcessW.

With the windows out of sight, a process left behind would be out of sight too, so the run is held in a job that
ends every process of it when the runner goes (KILL_ON_JOB_CLOSE), and run_tests.py gives each check a job of its
own (job_around) so a check that runs out of time is ended with everything it started.  A box nobody can see cannot
be answered either: Windows' own are switched off for the run (no_system_boxes), and a check that stands still is
asked what box it has up (boxes_of), so its line says what it waits at.

    from hidden_desktop import rerun_hidden, hidden
    if not hidden():
        sys.exit(rerun_hidden())        # the same command line again, on a desktop of its own; its exit code

SSI263_TESTS_VISIBLE=1 leaves a run on the desktop it was started from: to watch a check by eye.  A desktop does
nothing about sound: see sound_watch.py for that.  Windows only; elsewhere hidden() is true and nothing is started.
"""
import ctypes
import ctypes.wintypes as wt
import os
import subprocess
import sys

PREFIX = "ssi263-tests-"
WINDOWS = os.name == "nt"

if WINDOWS:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    u32 = ctypes.WinDLL("user32", use_last_error=True)

    class STARTUPINFOW(ctypes.Structure):
        _fields_ = [("cb", wt.DWORD), ("lpReserved", wt.LPWSTR), ("lpDesktop", wt.LPWSTR), ("lpTitle", wt.LPWSTR),
                    ("dwX", wt.DWORD), ("dwY", wt.DWORD), ("dwXSize", wt.DWORD), ("dwYSize", wt.DWORD),
                    ("dwXCountChars", wt.DWORD), ("dwYCountChars", wt.DWORD), ("dwFillAttribute", wt.DWORD),
                    ("dwFlags", wt.DWORD), ("wShowWindow", wt.WORD), ("cbReserved2", wt.WORD),
                    ("lpReserved2", ctypes.c_void_p), ("hStdInput", wt.HANDLE), ("hStdOutput", wt.HANDLE),
                    ("hStdError", wt.HANDLE)]

    class PROCESS_INFORMATION(ctypes.Structure):
        _fields_ = [("hProcess", wt.HANDLE), ("hThread", wt.HANDLE), ("dwProcessId", wt.DWORD),
                    ("dwThreadId", wt.DWORD)]

    class IO_COUNTERS(ctypes.Structure):
        _fields_ = [(n, ctypes.c_ulonglong) for n in ("r", "w", "o", "rb", "wb", "ob")]

    class JOBOBJECT_BASIC_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
                    ("LimitFlags", wt.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                    ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wt.DWORD),
                    ("Affinity", ctypes.c_size_t), ("PriorityClass", wt.DWORD), ("SchedulingClass", wt.DWORD)]

    class JOBOBJECT_EXTENDED_LIMIT_INFORMATION(ctypes.Structure):
        _fields_ = [("BasicLimitInformation", JOBOBJECT_BASIC_LIMIT_INFORMATION), ("IoInfo", IO_COUNTERS),
                    ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
                    ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

    for f, res, args in (
            (u32.CreateDesktopW, wt.HANDLE, [wt.LPCWSTR, wt.LPCWSTR, ctypes.c_void_p, wt.DWORD, wt.DWORD,
                                             ctypes.c_void_p]),
            (u32.CloseDesktop, wt.BOOL, [wt.HANDLE]),
            (u32.GetThreadDesktop, wt.HANDLE, [wt.DWORD]),
            (u32.OpenInputDesktop, wt.HANDLE, [wt.DWORD, wt.BOOL, wt.DWORD]),
            (u32.GetUserObjectInformationW, wt.BOOL, [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD,
                                                      ctypes.POINTER(wt.DWORD)]),
            (k32.CreateProcessW, wt.BOOL, [wt.LPCWSTR, wt.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, wt.BOOL, wt.DWORD,
                                           ctypes.c_void_p, wt.LPCWSTR, ctypes.POINTER(STARTUPINFOW),
                                           ctypes.POINTER(PROCESS_INFORMATION)]),
            (k32.GetCurrentProcess, wt.HANDLE, []),
            (k32.GetStdHandle, wt.HANDLE, [wt.DWORD]),
            (k32.DuplicateHandle, wt.BOOL, [wt.HANDLE, wt.HANDLE, wt.HANDLE, ctypes.POINTER(wt.HANDLE), wt.DWORD,
                                            wt.BOOL, wt.DWORD]),
            (k32.CloseHandle, wt.BOOL, [wt.HANDLE]),
            (k32.ResumeThread, wt.DWORD, [wt.HANDLE]),
            (k32.WaitForSingleObject, wt.DWORD, [wt.HANDLE, wt.DWORD]),
            (k32.GetExitCodeProcess, wt.BOOL, [wt.HANDLE, ctypes.POINTER(wt.DWORD)]),
            (k32.TerminateProcess, wt.BOOL, [wt.HANDLE, wt.UINT]),
            (k32.CreateJobObjectW, wt.HANDLE, [ctypes.c_void_p, wt.LPCWSTR]),
            (k32.SetInformationJobObject, wt.BOOL, [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD]),
            (k32.QueryInformationJobObject, wt.BOOL, [wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD,
                                                      ctypes.POINTER(wt.DWORD)]),
            (k32.AssignProcessToJobObject, wt.BOOL, [wt.HANDLE, wt.HANDLE]),
            (k32.TerminateJobObject, wt.BOOL, [wt.HANDLE, wt.UINT]),
            (k32.OpenProcess, wt.HANDLE, [wt.DWORD, wt.BOOL, wt.DWORD]),
            (k32.QueryFullProcessImageNameW, wt.BOOL, [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)])):
        f.restype, f.argtypes = res, args

    ENUM_PROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    for f, res, args in (
            (u32.EnumWindows, wt.BOOL, [ENUM_PROC, wt.LPARAM]),
            (u32.GetWindowThreadProcessId, wt.DWORD, [wt.HWND, ctypes.POINTER(wt.DWORD)]),
            (u32.GetClassNameW, ctypes.c_int, [wt.HWND, wt.LPWSTR, ctypes.c_int]),
            (u32.GetWindowTextW, ctypes.c_int, [wt.HWND, wt.LPWSTR, ctypes.c_int]),
            (u32.IsWindowVisible, wt.BOOL, [wt.HWND]),
            (u32.GetDlgItem, wt.HWND, [wt.HWND, ctypes.c_int]),
            (k32.SetErrorMode, wt.UINT, [wt.UINT]),
            (k32.GetErrorMode, wt.UINT, [])):
        f.restype, f.argtypes = res, args

SYSTEM_BOXES_OFF = 0x0001 | 0x0002 | 0x8000     # SEM_FAILCRITICALERRORS, _NOGPFAULTERRORBOX, _NOOPENFILEERRORBOX
UOI_NAME = 2
GENERIC_ALL = 0x10000000
DESKTOP_READOBJECTS = 0x0001
STARTF_USESTDHANDLES = 0x100
CREATE_SUSPENDED, CREATE_NO_WINDOW = 0x4, 0x08000000
DUPLICATE_SAME_ACCESS = 2
JOB_EXTENDED_LIMITS, JOB_PROCESS_IDS = 9, 3      # JobObjectExtendedLimitInformation, JobObjectBasicProcessIdList
JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _name_of(desktop):
    buf, need = ctypes.create_unicode_buffer(256), wt.DWORD()
    if not desktop or not u32.GetUserObjectInformationW(desktop, UOI_NAME, buf, ctypes.sizeof(buf), ctypes.byref(need)):
        return ""
    return buf.value


def desktop_name():
    """the name of the desktop this thread is on ("Default" is the one on the screen of an ordinary session)"""
    return _name_of(u32.GetThreadDesktop(k32.GetCurrentThreadId())) if WINDOWS else ""


def input_desktop_name():
    """the name of the desktop that has the screen and the keyboard now; "" when it may not be asked (a locked screen)"""
    if not WINDOWS:
        return ""
    d = u32.OpenInputDesktop(0, False, DESKTOP_READOBJECTS)
    try:
        return _name_of(d)
    finally:
        if d:
            u32.CloseDesktop(d)


def hidden():
    """this process is on a desktop of the tests' own (always true where there are no desktops to hide on)"""
    return not WINDOWS or desktop_name().startswith(PREFIX)


def no_system_boxes():
    """Windows' own boxes for a program that cannot start or has crashed (a missing DLL, a fault) are not shown for
    this process or anything it starts from here on: such a box would ding, and wait unseen on the tests' desktop
    until the check ran out of time.  The program ends with its error instead."""
    if WINDOWS:
        k32.SetErrorMode(SYSTEM_BOXES_OFF)


def error_mode():
    """this process's error mode (SYSTEM_BOXES_OFF's bits set: no such box is shown)"""
    return k32.GetErrorMode() if WINDOWS else SYSTEM_BOXES_OFF


def boxes_of(pids):
    """["title: text"] for each dialog box these processes have up on this thread's desktop: what a check that
    stands still is waiting at (a message box's text is its control 0xFFFF)"""
    if not WINDOWS:
        return []
    pids, out = set(pids), []

    def text(h):
        buf = ctypes.create_unicode_buffer(400)
        u32.GetWindowTextW(h, buf, 400)
        return " ".join(buf.value.split())

    def each(h, _l):
        pid, cls = wt.DWORD(), ctypes.create_unicode_buffer(64)
        u32.GetWindowThreadProcessId(h, ctypes.byref(pid))
        u32.GetClassNameW(h, cls, 64)
        if pid.value in pids and cls.value == "#32770" and u32.IsWindowVisible(h):
            said = u32.GetDlgItem(h, 0xFFFF)
            out.append("%s: %s" % (text(h), text(said) if said else "(no text)"))
        return True
    u32.EnumWindows(ENUM_PROC(each), 0)
    return out


def kill_on_close_job():
    """a job that ends every process in it when its last handle closes; None where Windows gives none"""
    job = k32.CreateJobObjectW(None, None)
    if not job:
        return None
    info = JOBOBJECT_EXTENDED_LIMIT_INFORMATION()
    info.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not k32.SetInformationJobObject(job, JOB_EXTENDED_LIMITS, ctypes.byref(info), ctypes.sizeof(info)):
        k32.CloseHandle(job)
        return None
    return job


def job_pids(job=None):
    """the processes of a job (None: the job this process is in); [] when there is none to ask"""
    if not WINDOWS:
        return []
    cap = 1024

    class LIST(ctypes.Structure):
        _fields_ = [("assigned", wt.DWORD), ("in_list", wt.DWORD), ("pids", ctypes.c_size_t * cap)]
    got = LIST()
    if not k32.QueryInformationJobObject(job, JOB_PROCESS_IDS, ctypes.byref(got), ctypes.sizeof(got), None):
        return []
    return [int(got.pids[i]) for i in range(min(got.in_list, cap))]


def image_name(pid):
    """a process's program, without its folder; "" when it is gone or may not be asked"""
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid) if WINDOWS else None
    if not h:
        return ""
    try:
        buf, n = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
        return os.path.basename(buf.value) if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
    finally:
        k32.CloseHandle(h)


class job_around:
    """A job of its own for a process already started (subprocess.Popen): whatever it starts from here on is in it.

    kill() ends the lot; left() names what is still running in it besides `but` (the check's own process, gone or
    not); close() ends what is left and lets the job go.  Where no job can be made every method does nothing."""

    def __init__(self, popen):
        self.job = kill_on_close_job() if WINDOWS else None
        if self.job and not k32.AssignProcessToJobObject(self.job, wt.HANDLE(int(popen._handle))):
            k32.CloseHandle(self.job)
            self.job = None

    def pids(self):
        return job_pids(self.job) if self.job else []

    def left(self, but=()):
        return [image_name(p) or "pid %d" % p for p in self.pids() if p not in but]

    def kill(self):
        if self.job:
            k32.TerminateJobObject(self.job, 1)

    def close(self):
        if self.job:
            k32.TerminateJobObject(self.job, 1)
            k32.CloseHandle(self.job)
            self.job = None


def _inheritable(std):
    """a copy of one of this process's standard handles that a child inherits; None when there is none"""
    h = k32.GetStdHandle(std)
    if not h or h == wt.HANDLE(-1).value:
        return None
    dup, me = wt.HANDLE(), k32.GetCurrentProcess()
    if not k32.DuplicateHandle(me, h, me, ctypes.byref(dup), 0, True, DUPLICATE_SAME_ACCESS):
        return None
    return dup


def start_on(desktop, argv, flags=0):
    """argv started on the named desktop with this process's standard handles and environment: its PROCESS_INFORMATION"""
    si = STARTUPINFOW()
    si.cb = ctypes.sizeof(si)
    si.lpDesktop = desktop
    std = [_inheritable(n) for n in (-10, -11, -12)]        # STD_INPUT_HANDLE, _OUTPUT_, _ERROR_
    if any(std):
        si.dwFlags = STARTF_USESTDHANDLES
        si.hStdInput, si.hStdOutput, si.hStdError = std
    pi = PROCESS_INFORMATION()
    line = ctypes.create_unicode_buffer(subprocess.list2cmdline(argv))
    try:
        if not k32.CreateProcessW(None, line, None, None, True, flags, None, None, ctypes.byref(si), ctypes.byref(pi)):
            raise ctypes.WinError(ctypes.get_last_error())
    finally:
        for h in std:
            if h:
                k32.CloseHandle(h)
    return pi


def run_on(desktop, argv, no_window=False):
    """argv run to its end on the named desktop, in a job that goes when this process does: its exit code.
    no_window: it is given no console window of its own (for a start on a desktop somebody sees)"""
    job = kill_on_close_job()
    pi = start_on(desktop, argv, CREATE_SUSPENDED | (CREATE_NO_WINDOW if no_window else 0))
    try:
        if job:
            k32.AssignProcessToJobObject(job, pi.hProcess)      # (refused inside a job that allows none: run without)
        k32.ResumeThread(pi.hThread)
        while k32.WaitForSingleObject(pi.hProcess, 200) == 0x102:   # WAIT_TIMEOUT: Ctrl+C is still heard here
            pass
        code = wt.DWORD()
        k32.GetExitCodeProcess(pi.hProcess, ctypes.byref(code))
        return ctypes.c_int32(code.value).value
    except BaseException:
        k32.TerminateProcess(pi.hProcess, 1)
        raise
    finally:
        k32.CloseHandle(pi.hThread)
        k32.CloseHandle(pi.hProcess)
        if job:
            k32.CloseHandle(job)                                # ends whatever of the run is still there


def rerun_hidden(argv=None):
    """This command line (or argv after the interpreter) run again on a new desktop nobody sees: its exit code.

    The desktop is named for this process and goes when the run does.  Raises OSError where no desktop can be made:
    the tests are not run in front of the person instead."""
    name = "%s%d" % (PREFIX, os.getpid())
    if argv is None:                    # as it was typed, the interpreter's own options with it
        argv = list(getattr(sys, "orig_argv", None) or [""] + sys.argv)[1:]
    desk = u32.CreateDesktopW(name, None, None, 0, GENERIC_ALL, None)
    if not desk:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        return run_on(name, [sys.executable] + list(argv))
    finally:
        u32.CloseDesktop(desk)


def quiet_start():
    """For a test's own main(): None when it may go on (hidden already, not Windows, or asked to be seen); else the
    exit code of its run on a desktop of its own, to leave with."""
    if hidden() or os.environ.get("SSI263_TESTS_VISIBLE"):
        return None
    return rerun_hidden()
