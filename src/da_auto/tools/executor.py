import ast
import inspect
import os
import re
import subprocess
import sys
from pathlib import Path, PureWindowsPath
from time import time_ns

from ..artifacts import internal
from ..checkpoint import write
from ..config import Config, checked_path, input_files


def _is_devnull(name):
    import os
    return name.casefold() in {os.devnull.casefold(), "nul", r"\\.\nul", "/dev/null"}


def _literal_writes(call: ast.Call):
    """Recognize direct mutations. Computed paths are checked again at runtime."""
    name = ast.unparse(call.func)
    args = call.args
    if isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Call):
        owner = call.func.value
        if ast.unparse(owner.func) in {"Path", "pathlib.Path"}:
            name = "Path." + call.func.attr
            args = owner.args[:1] + args
    if name in {"open", "io.open", "Path.open"}:
        if args and isinstance(args[0], ast.Constant) and isinstance(args[0].value, str):
            if _is_devnull(args[0].value):
                return []
        mode = next((k.value for k in call.keywords if k.arg == "mode"),
                    args[1] if len(args) > 1 else None)
        if isinstance(mode, ast.Constant) and any(c in str(mode.value) for c in "wax+"):
            return args[:1]
    elif name in {"os.rename", "os.replace", "shutil.move", "Path.rename", "Path.replace"}:
        return args[:2]
    elif name in {"Path.write_text", "Path.write_bytes", "Path.unlink", "Path.touch",
                  "os.unlink", "os.remove", "shutil.rmtree", "os.rmdir", "os.mkdir",
                  "Path.mkdir", "Path.rmdir"} or name.endswith((".to_csv", ".savefig")):
        return args[:1]
    return []


def _preflight(source: str, root: Path):
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return  # Let the interpreter return the actual script traceback.
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            for arg in _literal_writes(node):
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    path = checked_path(root, arg.value)
                    if not (path.is_relative_to(root / "outputs")
                            or path.is_relative_to(root / "report/images")):
                        raise PermissionError(path)
        if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        value = node.value
        path = PureWindowsPath(value)
        if "target_study" in value.casefold() or ".." in path.parts:
            raise PermissionError(value)


def _install_guard():
    """Embedded in each saved script so replay needs only Python and analysis packages."""
    import os
    import sys
    from pathlib import Path

    root = Path.cwd()
    writable = (root / "outputs", root / "report/images")
    libraries = {Path(p).resolve() for p in sys.path if p and not Path(p).is_relative_to(root)}
    libraries.update([Path(sys.base_prefix), Path(sys.prefix)])
    if os.name == "nt":
        import platform
        platform.machine()  # Cache NumPy's Windows version probe before blocking subprocesses.
        libraries.add(Path(os.environ["SystemRoot"]) / "Fonts")
    else:
        libraries.update(map(Path, ["/usr/share/fonts", "/usr/local/share/fonts",
                                    "/usr/share/zoneinfo", "/etc/localtime"]))

    def deny(reason):
        print("DA_AUTO_DENIED:", reason, file=sys.stderr, flush=True)
        raise PermissionError(reason)

    def check(name, write=False):
        if isinstance(name, int):
            return
        name = os.fsdecode(name)
        if _is_devnull(name):
            return
        path = Path(name)
        dest = path.resolve()
        if "target_study" in str(dest).casefold() or "target_study" in str(path).casefold():
            deny(name)
        if write:
            if (".." in path.parts or not any(dest.is_relative_to(d) for d in writable)
                    or (dest.is_file() and dest.stat().st_nlink > 1)):
                deny(name)
        elif dest.suffix.lower() in {".ttf", ".ttc", ".otf", ".afm"}:
            return  # Matplotlib scans fonts registered by third-party applications.
        elif not dest.is_relative_to(root) and not any(dest.is_relative_to(d) for d in libraries):
            deny(name)

    def audit(event, args):
        if event == "open":
            name, _, flags = args
            check(name, flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND))
        elif event in {"os.remove", "os.mkdir", "os.rmdir", "os.chmod", "os.utime",
                       "os.truncate", "os.chown", "os.rename"}:
            if args[-1] not in (-1, None) and event != "os.truncate":
                deny(event + " with dir_fd")
            check(args[0], True)
            if event == "os.rename":
                check(args[1], True)
        elif event == "subprocess.Popen":
            cmd = args[1] if len(args) > 1 else None
            if isinstance(cmd, (list, tuple)) and cmd:
                head = str(cmd[0])
            elif isinstance(cmd, str) and cmd.strip():
                head = cmd.strip().split()[0].strip('"')
            else:
                head = str(args[0] or "")
            head = head.casefold()
            if head in {"fc-list", "wmic", "lscpu", "sysctl"} or head.endswith(("\\wmic.exe", "/lscpu", "/sysctl")):
                raise PermissionError("Blocked library hardware/font probe")
            deny(event)
        elif event in {"os.chdir", "os.link", "os.symlink", "os.system", "os.exec",
                       "os.posix_spawn", "os.spawn", "socket.connect",
                       "socket.getaddrinfo", "os.fork"}:
            deny(event)
        elif event in {"os.listdir", "os.scandir"} and args[0] is not None:
            if "target_study" in str(args[0]).casefold():
                deny(args[0])

    sys.addaudithook(audit)


def _snapshot(root: Path, *folders: str) -> dict:
    result = {}
    for folder in folders:
        for path in input_files(root, folder):
            stat = path.stat()
            result[path.relative_to(root).as_posix()] = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
    return result


def execute(root: Path, cfg: Config, source: str, round_no: int, query_no: int) -> str:
    return execute_with_status(root, cfg, source, round_no, query_no)[1]


def execute_with_status(root: Path, cfg: Config, source: str, round_no: int,
                        query_no: int, suffix: str = "", request: str = "") -> tuple[int | None, str]:
    root = root.resolve()
    script = checked_path(root, f"code/r{round_no:02d}_q{query_no:02d}{suffix}.py")
    stamp = time_ns()
    if script.exists():
        script = checked_path(root, script.with_stem(f"{script.stem}_{stamp}"))
    attempt_id = f"{stamp}_{script.stem}"
    record = f"da_auto_trace/round_{round_no:02d}/attempts/{attempt_id}.json"
    attempt = dict(attempt_id=attempt_id, round=round_no, query=query_no, script=script.name,
                   request=request, repair=bool(suffix))
    try:
        _preflight(source, root)
    except PermissionError:
        write(root, record, dict(attempt, returncode=None, changed=[], stdout_figures={},
                                 error="PermissionError during preflight"))
        raise
    for folder in ("code", "outputs", "report/images"):
        checked_path(root, folder).mkdir(parents=True, exist_ok=True)
    before = _snapshot(root, "data", "related_work")
    previous = _snapshot(root, "outputs", "report/images")
    guard = inspect.getsource(_is_devnull) + "\n" + inspect.getsource(_install_guard)
    script.write_text(guard + "\n_install_guard()\n" + source + "\n", encoding="utf-8")
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "PATH", "SYSTEMROOT", "WINDIR", "HOME", "USERPROFILE", "LOCALAPPDATA", "APPDATA",
    }}
    env.update(PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", PYTHONSAFEPATH="1",
               MPLBACKEND="Agg", MPLCONFIGDIR=str(checked_path(root, "outputs/.mpl")),
               LOKY_MAX_CPU_COUNT="1",
               TMPDIR=str(root / "outputs"), TEMP=str(root / "outputs"), TMP=str(root / "outputs"))
    try:
        proc = subprocess.run([sys.executable, script], cwd=root, env=env, capture_output=True,
                              timeout=cfg.execution_timeout_sec)
        rc = proc.returncode
        status = f"returncode={rc}"
        stdout, stderr = proc.stdout, proc.stderr
    except subprocess.TimeoutExpired as error:
        rc = None
        status = f"returncode=None TimeoutExpired: {error}"
        stdout, stderr = error.stdout or b"", error.stderr or b""
    stderr = stderr.decode("utf-8", errors="replace")
    stdout = stdout.decode("utf-8", errors="replace")
    tampered = before != _snapshot(root, "data", "related_work")
    denied = "DA_AUTO_DENIED:" in stderr
    changed = [name for name, stat in _snapshot(root, "outputs", "report/images").items()
               if previous.get(name) != stat and not internal(Path(name))]
    figures = {k: v.strip() for k, v in re.findall(r"(?m)^FIGURE:[ \t]*(?:report/)?(images/[^|\r\n]+?\.png)[ \t]*\|[ \t]*(.*)$", stdout)}
    if tampered or denied:
        attempt["error"] = "Read-only inputs changed" if tampered else "PermissionError"
    write(root, record, dict(attempt, returncode=rc, changed=changed, stdout_figures=figures))
    if tampered:
        raise RuntimeError("Read-only inputs changed during execution")
    if denied:
        raise PermissionError(stderr)
    header = f"{script.name}: {status}\nNew or updated files: {changed}"
    details = f"{header}\nstdout:\n{stdout}\nstderr:\n{stderr}"
    passive = checked_path(root, "outputs/_procedural_passive.md")
    with passive.open("a", encoding="utf-8") as log:
        log.write(f"\n## {script.name}\n{source}\n{details}\n")
    active = checked_path(root, "outputs/_procedural_active.md")
    prior = active.read_text(encoding="utf-8") if active.exists() else ""
    active.write_text((prior + header + "\n")[-1800:], encoding="utf-8")
    return rc, f"{header}\nstdout:\n{stdout[-3000:]}\nstderr:\n{stderr}"
