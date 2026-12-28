#!/usr/bin/env python3
"""pico_check.py - deterministic host-side checks for Pico SDK work (RP2040 / RP2350).

Python 3.9+, standard library only. Every subcommand accepts --json and exits 0 when the check
passed, 1 when it failed, 2 when a tool it needed is missing.

  doctor                      what is installed: cmake, ninja, Arm GCC, picotool, pioasm, the SDK
  pio FILE.pio                assemble with pioasm for RP2040 (-v 0) and/or RP2350 (-v 1)
  image FILE.(elf|uf2|bin)    `picotool info -a` parsed into fields (program, pins, build, sizes)
  build DIR [--build]         configure a project for a board; optionally compile it or dry-run it

Tool lookup follows the SDK's own order, so this script and a real build cannot disagree:
  pioasm    --pioasm  >  $PIOASM  >  <project>/build/pioasm-install/pioasm/pioasm[.exe]  >
            pioasm on PATH  >  built once from $PICO_SDK_PATH/tools/pioasm into a cache directory
  picotool  --picotool > $PICOTOOL > picotool on PATH
  SDK       --sdk-path > $PICO_SDK_PATH
  compiler  --toolchain-path (the directory containing bin/) > $PICO_TOOLCHAIN_PATH > PATH

Examples
  pico_check.py doctor --json
  pico_check.py pio sniffer.pio --pio-version all
  pico_check.py image build/pio_sniffer.uf2
  pico_check.py build . --board pico2 --build
  pico_check.py build . --board pico --dry-run --cmake-arg CAPTURE_MODE=1
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

SCHEMA = 1
EXE = ".exe" if os.name == "nt" else ""
PIO_CAPACITY = {0: (32, "RP2040"), 1: (64, "RP2350")}

EXIT_OK, EXIT_FAIL, EXIT_TOOL = 0, 1, 2


class ToolError(Exception):
    """A required tool is missing or unusable: exit code 2."""


# --------------------------------------------------------------------------- running things

def run(cmd: list[str], timeout: int = 900) -> dict:
    """Run a command without raising on a non-zero exit. Never raises for a missing binary."""
    started = time.monotonic()
    try:
        p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout, input=b"")
        rc, out, err = p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")
    except FileNotFoundError:
        return {"command": cmd, "rc": None, "stdout": "", "stderr": "", "seconds": 0.0, "error": f"not found: {cmd[0]}"}
    except subprocess.TimeoutExpired:
        return {"command": cmd, "rc": None, "stdout": "", "stderr": "", "seconds": float(timeout), "error": f"timeout after {timeout}s"}
    return {"command": cmd, "rc": rc, "stdout": out, "stderr": err, "seconds": round(time.monotonic() - started, 3)}


def tail(text: str, n: int = 40) -> str:
    return "\n".join(text.splitlines()[-n:])


def emit(result: dict, ok: bool, as_json: bool, summary) -> int:
    result["ok"] = ok
    if as_json:
        print(json.dumps(result, indent=2))
    else:
        print(summary(result))
    return EXIT_OK if ok else EXIT_FAIL


def tool_missing(as_json: bool, message: str) -> int:
    if as_json:
        print(json.dumps({"schema": SCHEMA, "ok": False, "error": message}, indent=2))
    else:
        print(f"error: {message}", file=sys.stderr)
    return EXIT_TOOL


# --------------------------------------------------------------------------- tool lookup

def first_version(text: str) -> str | None:
    m = re.search(r"(\d+\.\d+(?:\.\d+)?(?:[-.][0-9A-Za-z.]+)*)", text)
    return m.group(1) if m else None


def probe(exe: str, args: list[str], root: str | None = None) -> dict:
    r = run([exe, *args], timeout=30)
    if r["rc"] != 0:
        return {"found": False, "path": exe, "error": tail(r["error"] or r["stderr"] or r["stdout"], 4)}
    return {"found": True, "path": exe, "version": first_version(r["stdout"] + r["stderr"]), "root": root}


def find_sdk(explicit: str | None) -> Path | None:
    for cand in (explicit, os.environ.get("PICO_SDK_PATH")):
        if cand and (Path(cand) / "pico_sdk_init.cmake").is_file():
            return Path(cand).resolve()
    return None


def sdk_version(sdk: Path) -> str:
    try:
        text = (sdk / "pico_sdk_version.cmake").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "unknown"
    parts = []
    for key in ("MAJOR", "MINOR", "REVISION"):
        m = re.search(rf"set\(PICO_SDK_VERSION_{key}\s+(\d+)\)", text)
        parts.append(m.group(1) if m else "?")
    pre = re.search(r"set\(PICO_SDK_VERSION_PRE_RELEASE_ID\s+(\S+)\)", text)
    return ".".join(parts) + (f"-{pre.group(1)}" if pre else "")


def find_compiler(explicit: str | None) -> dict:
    """PICO_TOOLCHAIN_PATH is the distribution root (the directory that contains bin/)."""
    for root in (explicit, os.environ.get("PICO_TOOLCHAIN_PATH")):
        if root:
            exe = Path(root) / "bin" / f"arm-none-eabi-gcc{EXE}"
            if exe.is_file():
                return probe(str(exe), ["--version"], str(Path(root).resolve()))
    on_path = shutil.which(f"arm-none-eabi-gcc{EXE}")
    if on_path:
        return probe(str(Path(on_path).resolve()), ["--version"], str(Path(on_path).resolve().parent.parent))
    return {"found": False}


def find_picotool(explicit: str | None) -> dict:
    for cand in (explicit, os.environ.get("PICOTOOL"), shutil.which(f"picotool{EXE}")):
        if cand and Path(cand).is_file():
            return probe(str(Path(cand).resolve()), ["version"])
    return {"found": False}


def cache_dir(explicit: str | None) -> Path:
    if explicit:
        p = Path(explicit)
    elif os.environ.get("PICO_CHECK_CACHE_DIR"):
        p = Path(os.environ["PICO_CHECK_CACHE_DIR"])
    elif os.name == "nt":
        p = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData/Local")) / "pico_check"
    else:
        p = Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "pico_check"
    return p.resolve()


def bootstrap_pioasm(sdk: Path, cache: Path, report: dict) -> Path:
    """Build pioasm from the SDK's pre-generated sources, as pico_init_pioasm() does as a fallback.
    The result is cached per SDK version; pioasm needs only cmake and a host C++ compiler."""
    cmake = shutil.which("cmake")
    if not cmake:
        raise ToolError("cmake is required to build pioasm from the SDK sources")
    work = cache / f"pioasm-{sdk_version(sdk)}"
    exe = work / "build" / f"pioasm{EXE}"
    if not exe.is_file():
        work.mkdir(parents=True, exist_ok=True)
        gen = ["-G", "Ninja"] if shutil.which("ninja") else []
        steps = report.setdefault("bootstrap", [])
        cfg = run([cmake, "-S", str(sdk / "tools" / "pioasm"), "-B", str(work / "build"), *gen,
                   f"-DPIOASM_VERSION_STRING={sdk_version(sdk)}"], timeout=300)
        steps.append(cfg)
        if cfg["rc"] != 0:
            raise ToolError(f"configuring pioasm failed:\n{tail(cfg['stdout'] + cfg['stderr'])}")
        bld = run([cmake, "--build", str(work / "build")], timeout=900)
        steps.append(bld)
        if bld["rc"] != 0 or not exe.is_file():
            raise ToolError(f"building pioasm failed:\n{tail(bld['stdout'] + bld['stderr'])}")
    return exe


def find_pioasm(args, sdk: Path | None, report: dict) -> Path:
    """Explicit path, $PIOASM, the project's own build output, PATH, then a cached bootstrap."""
    exe_name = f"pioasm{EXE}"
    project = Path(args.project_dir).resolve() if getattr(args, "project_dir", None) else Path.cwd()
    build_dir = Path(args.build_dir).resolve() if getattr(args, "build_dir", None) else project / "build"
    candidates: list[tuple[str, Path | None]] = [("explicit", args.pioasm), ("env PIOASM", os.environ.get("PIOASM")),
                                                  ("project build", build_dir / "pioasm-install" / "pioasm" / exe_name),
                                                  ("project build", build_dir / exe_name),
                                                  ("PATH", shutil.which(exe_name))]
    for source, cand in candidates:
        if cand and Path(cand).is_file():
            info = probe(str(Path(cand).resolve()), ["--version"])
            if info["found"]:
                report["pioasm"] = {**info, "source": source}
                return Path(info["path"])
    if args.no_bootstrap or sdk is None:
        report["pioasm"] = {"found": False}
        raise ToolError("no pioasm found: pass --pioasm or set $PIOASM, or let the script build it from "
                        "$PICO_SDK_PATH/tools/pioasm (needs PICO_SDK_PATH, cmake and a host C++ compiler)")
    exe = bootstrap_pioasm(sdk, cache_dir(args.cache_dir), report)
    report["pioasm"] = {**probe(str(exe), ["--version"]), "source": "bootstrap"}
    return exe


# --------------------------------------------------------------------------- doctor

def cmd_doctor(args) -> int:
    sdk = find_sdk(args.sdk_path)
    report: dict = {"schema": SCHEMA, "python": sys.version.split()[0], "platform": sys.platform,
                    "sdk": {"found": True, "path": str(sdk), "version": sdk_version(sdk)} if sdk else {"found": False},
                    "cmake": probe(shutil.which("cmake"), ["--version"]) if shutil.which("cmake") else {"found": False},
                    "ninja": probe(shutil.which("ninja"), ["--version"]) if shutil.which("ninja") else {"found": False},
                    "compiler": find_compiler(args.toolchain_path),
                    "picotool": find_picotool(args.picotool)}
    try:
        find_pioasm(args, sdk, report)
    except ToolError as e:
        report["pioasm"] = {"found": False}
        report["error"] = str(e)
    ok = all(report[k].get("found") for k in ("sdk", "cmake", "compiler", "picotool", "pioasm"))
    return emit(report, ok, args.json, _doctor_summary)


def _doctor_summary(r: dict) -> str:
    def line(name: str, t: dict) -> str:
        if not t.get("found"):
            return f"{name:18} MISSING"
        return f"{name:18} {t.get('version') or '?':12} {t['path']}" + (f"   [{t['source']}]" if t.get("source") else "")
    out = [line("sdk", r["sdk"]), line("cmake", r["cmake"]), line("ninja", r["ninja"]),
           line("arm-none-eabi-gcc", r["compiler"]), line("picotool", r["picotool"]), line("pioasm", r["pioasm"])]
    if r.get("error"):
        out.append(f"error: {r['error']}")
    out.append("RESULT: " + ("OK" if r["ok"] else "INCOMPLETE"))
    return "\n".join(out)


# --------------------------------------------------------------------------- pio

DIAG = re.compile(r"^(?P<file>.*):(?P<line>\d+)[.:](?P<col>\d+)(?:-(?P<end>\d+))?: (?P<msg>.*)$")


def parse_pioasm_stderr(stderr: str, failed: bool) -> list[dict]:
    """pioasm reports `file:LINE.COL-COL: message` (or `file:LINE:COL:`), then a caret-quoted
    excerpt, a blank line and the usage text. Positioned lines and `error:` lines are the
    diagnostics; everything else is skipped or informational."""
    diags = []
    for line in stderr.splitlines():
        if line.startswith("usage:"):
            break
        m = DIAG.match(line)
        if m:
            diags.append({"severity": "warning" if m["msg"].startswith("warning") else "error", "file": m["file"],
                          "line": int(m["line"]), "column": int(m["col"]),
                          "end_column": int(m["end"] or m["col"]), "message": m["msg"]})
        elif re.match(r"^\s*\d+\s+\|", line) or re.match(r"^\s*\|", line) or not line.strip():
            continue
        elif line.strip():
            diags.append({"severity": "error" if line.startswith("error:") else "info", "message": line.strip()})
    return diags


def summarize_programs(doc: dict, pio_version: int) -> list[dict]:
    capacity, _ = PIO_CAPACITY[pio_version]
    out = []
    for prog in doc.get("programs", []):
        listing = [i["instruction"].strip() for i in prog.get("instructions", [])]
        out.append({"name": prog["name"], "instructions": len(listing), "capacity": capacity, "free": capacity - len(listing),
                    "fits": len(listing) <= capacity, "wrap_target": prog.get("wrapTarget"), "wrap": prog.get("wrap"),
                    "origin": prog.get("origin"), "listing": listing})
    return out


def cmd_pio(args) -> int:
    src = Path(args.file).resolve()
    report: dict = {"schema": SCHEMA, "file": str(src), "results": [], "diagnostics": []}
    if not src.is_file():
        report["diagnostics"].append({"severity": "error", "message": f"no such file: {src}"})
        return emit(report, False, args.json, _pio_summary)
    try:
        pioasm = find_pioasm(args, find_sdk(args.sdk_path), report)
    except ToolError as e:
        report["diagnostics"].append({"severity": "error", "message": str(e)})
        return emit(report, False, args.json, _pio_summary)
    versions = sorted(PIO_CAPACITY) if args.pio_version == "all" else [int(args.pio_version)]
    ok = True
    for v in versions:
        r = run([str(pioasm), "-v", str(v), "-o", "json", str(src), "-"], timeout=60)
        failed = r["rc"] != 0
        entry: dict = {"pio_version": v, "chip": PIO_CAPACITY[v][1], "rc": r["rc"], "command": r["command"], "ok": False}
        diags = parse_pioasm_stderr(r["stderr"], failed)
        if failed:
            entry["stderr"] = diags[0]["message"] if diags else tail(r.get("error") or r["stderr"], 20)
        else:
            try:
                doc = json.loads(r["stdout"])
                progs = summarize_programs(doc, v)
                entry.update(programs=progs, pioasm_version=doc.get("pioASMVersion"),
                             ok=all(p["fits"] for p in progs) and not any(d["severity"] == "error" for d in diags))
            except (json.JSONDecodeError, KeyError) as e:
                entry["error"] = f"unparseable pioasm output: {e}"
        report["results"].append(entry)
        report["diagnostics"].extend(dict(d, pio_version=v) for d in diags)
        ok = ok and entry["ok"]
    return emit(report, ok, args.json, _pio_summary)


def _pio_summary(r: dict) -> str:
    p = r.get("pioasm", {})
    out = [f"{r['file']}   pioasm {p.get('version', '?')} [{p.get('source', 'unavailable')}]"]
    for res in r["results"]:
        if not res.get("programs"):
            out.append(f"  -v {res['pio_version']}  {res['chip']:7} FAILED  {res.get('stderr', res.get('error', ''))}")
            continue
        out.append(f"  -v {res['pio_version']}  {res['chip']:7} {'OK' if res['ok'] else 'FAILED'}")
        for prog in res["programs"]:
            out.append(f"      {prog['name']:22} {prog['instructions']:2}/{prog['capacity']} instructions"
                       + ("" if prog["fits"] else "   DOES NOT FIT"))
    for d in r["diagnostics"]:
        pos = f"{Path(d['file']).name}:{d['line']}:{d['column']}: " if "line" in d else ""
        out.append(f"  {d['severity']}: {pos}{d['message']}")
    out.append("RESULT: " + ("OK" if r["ok"] else "FAILED"))
    return "\n".join(out)


# --------------------------------------------------------------------------- image

FILE_LINE = re.compile(r"^File\s+(?P<file>.*?)\s+family ID\s+'(?P<family>[^']*)'")


def parse_picotool_info(text: str) -> dict:
    """picotool prints `File <path> family ID '<family>':` and then sections of ` key: value` lines.
    Entries are kept verbatim per section; Program Information and Build Information are also
    flattened into `fields` so callers can look keys up directly."""
    out: dict = {"family": None, "sections": {}, "fields": {}, "pins": []}
    section = None
    for raw in text.splitlines():
        m = FILE_LINE.match(raw)
        if m:
            out["family"] = m["family"]
            continue
        if not raw.strip():
            continue
        if not raw[0].isspace():
            section = raw.strip()
            out["sections"].setdefault(section, [])
            continue
        key, sep, value = raw.strip().partition(":")
        item = {"key": key.strip(), "value": value.strip() if sep else ""}
        if section is None:
            continue
        out["sections"][section].append(item)
        if section in ("Program Information", "Build Information") and sep:
            out["fields"][key.strip()] = value.strip()
        elif section == "Fixed Pin Information":
            out["pins"].append(item)
    return out


def parse_size_output(text: str) -> dict | None:
    """Parse `arm-none-eabi-size` output: `text data bss dec hex filename`."""
    m = re.search(r"^\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\S+)", text, re.M)
    if not m:
        return None
    return {"text": int(m[1]), "data": int(m[2]), "bss": int(m[3]), "flash": int(m[1]) + int(m[2])}


def elf_size(size_exe: Path, elf: Path) -> dict | None:
    r = run([str(size_exe), str(elf)], timeout=30)
    return parse_size_output(r["stdout"])


def cmd_image(args) -> int:
    src = Path(args.file).resolve()
    report: dict = {"schema": SCHEMA, "file": str(src)}
    if not src.is_file():
        report["diagnostics"] = [{"severity": "error", "message": f"no such file: {src}"}]
        return emit(report, False, args.json, _image_summary)
    picotool = find_picotool(args.picotool)
    if not picotool["found"]:
        return tool_missing(args.json, "picotool not found: install it, pass --picotool or set $PICOTOOL")
    report["picotool"] = picotool
    cmd = [picotool["path"], "info", "-a", *(["-t", args.type] if args.type else []), str(src)]
    r = run(cmd, timeout=60)
    report.update(command=cmd, rc=r["rc"], size_bytes=src.stat().st_size, raw=r["stdout"] + r["stderr"])
    if r["rc"] != 0:
        report["diagnostics"] = [{"severity": "error", "message": tail(r["error"] or r["stderr"] or r["stdout"], 5)}]
        return emit(report, False, args.json, _image_summary)
    parsed = parse_picotool_info(r["stdout"])
    f = parsed["fields"]
    program_keys = ("name", "version", "web site", "description", "features", "binary start", "binary end")
    report.update(family=parsed["family"], program={k: f[k] for k in program_keys if k in f},
                  build={k: v for k, v in f.items() if k not in program_keys}, pins=parsed["pins"], sections=parsed["sections"])
    try:
        report["flash_bytes"] = int(f["binary end"], 16) - int(f["binary start"], 16)
    except (KeyError, ValueError):
        pass
    comp = find_compiler(args.toolchain_path)
    if src.suffix == ".elf" and comp.get("found"):
        size_exe = Path(comp["path"]).with_name(f"arm-none-eabi-size{EXE}")
        if size_exe.is_file():
            report["size"] = elf_size(size_exe, src)
    diags = []
    if "name" not in f:
        diags.append({"severity": "warning", "message": "binary_info has no program name (pico_set_program_name)"})
    if "features" not in f:
        diags.append({"severity": "warning", "message": "binary_info has no features"})
    if "sdk version" not in f:
        diags.append({"severity": "warning", "message": "binary_info has no sdk version (link pico_standard_binary_info)"})
    report["diagnostics"] = diags
    return emit(report, True, args.json, _image_summary)


def _image_summary(r: dict) -> str:
    if r.get("rc") != 0:
        return "\n".join([f"{r['file']}: picotool failed"] + [f"  {d['message']}" for d in r.get("diagnostics", [])] + ["RESULT: FAILED"])
    out = [f"{Path(r['file']).name}: family {r.get('family')}, {r['size_bytes']} bytes"]
    out += [f"  {k:14} {v}" for k, v in r["program"].items()]
    out += [f"  {k:14} {v}" for k, v in r["build"].items()]
    if "flash_bytes" in r:
        out.append(f"  {'flash':14} {r['flash_bytes']} bytes")
    if r.get("size"):
        z = r["size"]
        out.append(f"  {'elf size':14} text {z['text']}  data {z['data']}  bss {z['bss']}  (flash {z['flash']})")
    out += [f"  {'pin ' + p['key']:14} {p['value']}" for p in r["pins"]]
    out += [f"  {d['severity']}: {d['message']}" for d in r.get("diagnostics", [])]
    out.append("RESULT: OK")
    return "\n".join(out)


# --------------------------------------------------------------------------- build

def artifacts(build_dir: Path) -> list[dict]:
    out = []
    for pattern in ("*.uf2", "*.elf", "*.bin", "*.hex"):
        out += [{"file": str(p), "kind": p.suffix.lstrip("."), "size_bytes": p.stat().st_size}
                for p in sorted(build_dir.glob(pattern))]
    return out


def cmd_build(args) -> int:
    src = Path(args.project_dir).resolve()
    build_dir = Path(args.build_dir).resolve() if args.build_dir else src / "build"
    report: dict = {"schema": SCHEMA, "project": str(src), "board": args.board, "build_dir": str(build_dir), "steps": []}
    cmake = shutil.which("cmake")
    if not cmake:
        return tool_missing(args.json, "cmake not found on PATH")
    if not (src / "CMakeLists.txt").is_file():
        report["steps"].append({"name": "preflight", "ok": False, "error": f"no CMakeLists.txt in {src}"})
        return emit(report, False, args.json, _build_summary)
    sdk = find_sdk(args.sdk_path)
    if not sdk:
        return tool_missing(args.json, "Pico SDK not found: set PICO_SDK_PATH or pass --sdk-path")
    comp = find_compiler(args.toolchain_path)
    if (args.build or args.dry_run) and not comp.get("found"):
        return tool_missing(args.json, "arm-none-eabi-gcc not found: set PICO_TOOLCHAIN_PATH or pass --toolchain-path")
    report["tools"] = {"cmake": first_version(run([cmake, "--version"])["stdout"]), "sdk": sdk_version(sdk),
                       "compiler": comp.get("version"), "ninja": bool(shutil.which("ninja"))}
    if args.clean and build_dir.exists():
        shutil.rmtree(build_dir)
    configure = [cmake, "-S", str(src), "-B", str(build_dir)]
    configure += ["-G", "Ninja"] if shutil.which("ninja") else []
    configure += [f"-DPICO_BOARD={args.board}", f"-DPICO_SDK_PATH={sdk}"]
    if comp.get("found"):
        configure += [f"-DPICO_TOOLCHAIN_PATH={comp['root']}"]
    configure += [f"-D{extra}" for extra in args.cmake_arg or []]
    steps = [("configure", configure, 600)]
    if args.dry_run:
        steps.append(("dry-run", [cmake, "--build", str(build_dir), "--", "-n"], 600))
    if args.build:
        steps.append(("build", [cmake, "--build", str(build_dir)], 1800))
    ok = True
    for name, cmd, timeout in steps:
        r = run(cmd, timeout=timeout)
        step: dict = {"name": name, "command": cmd, "rc": r["rc"], "ok": r["rc"] == 0, "seconds": r["seconds"]}
        if r["rc"] != 0:
            step["output_tail"] = tail(r["error"] or r["stdout"] + r["stderr"], 60)
        elif name == "dry-run":
            step["planned_steps"] = sum(1 for line in r["stdout"].splitlines() if re.match(r"^\[\d+/\d+\]", line))
            step["output_tail"] = tail(r["stdout"], 15)
        report["steps"].append(step)
        ok = ok and step["ok"]
        if not step["ok"]:
            break
    if args.build and ok:
        report["artifacts"] = artifacts(build_dir)
        size_exe = Path(comp["path"]).with_name(f"arm-none-eabi-size{EXE}")
        elf = next((a for a in report["artifacts"] if a["kind"] == "elf"), None)
        if elf and size_exe.is_file():
            report["size"] = elf_size(size_exe, Path(elf["file"]))
    return emit(report, ok, args.json, _build_summary)


def _build_summary(r: dict) -> str:
    out = [f"{r['project']}   board={r['board']}   build dir {r['build_dir']}"]
    for s in r["steps"]:
        out.append(f"  {s['name']:10} {'OK' if s.get('ok') else 'FAILED'}  {s.get('seconds', 0):.1f}s"
                   + (f"   {s['planned_steps']} steps planned" if "planned_steps" in s else ""))
        if not s.get("ok"):
            out += ["      " + line for line in s.get("output_tail", s.get("error", "")).splitlines()[-15:]]
    if r.get("size"):
        z = r["size"]
        out.append(f"  size       flash {z['flash']} bytes (text {z['text']} + data {z['data']}), bss {z['bss']} bytes")
    out += [f"  artifact   {a['kind']:4} {a['size_bytes']:>8} bytes  {Path(a['file']).name}" for a in r.get("artifacts", [])]
    out.append("RESULT: " + ("OK" if r["ok"] else "FAILED"))
    return "\n".join(out)


# --------------------------------------------------------------------------- CLI

def _json_flag(p: argparse.ArgumentParser) -> None:
    p.add_argument("--json", action="store_true", help="print a JSON report instead of text")


def _pioasm_opts(p: argparse.ArgumentParser) -> None:
    p.add_argument("--pioasm", help="pioasm executable (default: search order in the module docstring)")
    p.add_argument("--sdk-path", help="Pico SDK directory (default: $PICO_SDK_PATH)")
    p.add_argument("--project-dir", help="project whose build/ may already hold a pioasm (default: current directory)")
    p.add_argument("--build-dir", help="build directory to look in (default: <project>/build)")
    p.add_argument("--cache-dir", help="where a bootstrapped pioasm is kept (default: $PICO_CHECK_CACHE_DIR or a per-user cache)")
    p.add_argument("--no-bootstrap", action="store_true", help="never build pioasm from the SDK sources")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("doctor", help="report which tools are installed")
    _json_flag(p)
    p.add_argument("--toolchain-path", help="directory containing bin/arm-none-eabi-gcc")
    p.add_argument("--picotool")
    _pioasm_opts(p)
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("pio", help="assemble a .pio file for RP2040 and/or RP2350")
    _json_flag(p)
    p.add_argument("file")
    p.add_argument("--pio-version", default="all", choices=["0", "1", "all"], help="0 = RP2040, 1 = RP2350, all = both (default)")
    _pioasm_opts(p)
    p.set_defaults(func=cmd_pio)

    p = sub.add_parser("image", help="parse `picotool info -a` for an ELF, UF2 or BIN")
    _json_flag(p)
    p.add_argument("file")
    p.add_argument("--type", choices=["elf", "uf2", "bin", "hex"], help="file type when the extension is not enough")
    p.add_argument("--picotool")
    p.add_argument("--toolchain-path", help="enables the ELF size summary via arm-none-eabi-size")
    p.set_defaults(func=cmd_image)

    p = sub.add_parser("build", help="configure (and optionally build or dry-run) a project for a board")
    _json_flag(p)
    p.add_argument("project_dir", nargs="?", default=".")
    p.add_argument("--board", default="pico", help="PICO_BOARD: pico, pico2, pico_w, pico2_w, ...")
    p.add_argument("--build-dir")
    p.add_argument("--build", action="store_true", help="compile after configuring")
    p.add_argument("--dry-run", action="store_true", help="list the build steps without compiling")
    p.add_argument("--clean", action="store_true", help="delete the build directory first")
    p.add_argument("--cmake-arg", action="append", help="extra -D definition for configure (repeatable)")
    p.add_argument("--sdk-path")
    p.add_argument("--toolchain-path")
    p.set_defaults(func=cmd_build)

    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except ToolError as e:
        return tool_missing(args.json, str(e))


if __name__ == "__main__":
    sys.exit(main())
