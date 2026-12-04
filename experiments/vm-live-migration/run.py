#!/usr/bin/env python3
"""Move a minimal Linux guest between two local QEMU processes."""
import argparse
import json
import re
import shutil
import socket
import subprocess
import tempfile
import time
from contextlib import ExitStack, contextmanager
from datetime import datetime
from pathlib import Path


GUEST_INIT = """#!/bin/busybox sh
/bin/busybox mount -t devtmpfs devtmpfs /dev || exit 1
exec >/dev/ttyS0 2>&1
echo counter-start
count=0
while true; do
    count=$((count + 1))
    echo "counter=$count"
    /bin/busybox sleep 1
done
"""


def build_initramfs(work, busybox):
    root = work / "root"
    for name in ("bin", "dev"):
        (root / name).mkdir(parents=True)
    (root / "init").write_text(GUEST_INIT, encoding="ascii")
    (root / "init").chmod(0o755)
    shutil.copy2(busybox, root / "bin/busybox")
    archive = work / "guest.cpio"
    with archive.open("wb") as output:
        subprocess.run(
            ["cpio", "--quiet", "-o", "-H", "newc"],
            cwd=root,
            input=b"bin\nbin/busybox\ndev\ninit\n",
            stdout=output,
            check=True,
        )
    return archive


@contextmanager
def emulator(args, log):
    with log.open("wb") as output:
        process = subprocess.Popen(args, stdout=output, stderr=subprocess.STDOUT)
        try:
            yield process
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


def wait_for(description, check, processes, timeout=90):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for process in processes:
            if process.poll() is not None:
                raise RuntimeError(f"QEMU exited ({process.returncode}) while waiting for {description}")
        result = check()
        if result:
            return result
        time.sleep(0.1)
    raise RuntimeError(f"Timed out waiting for {description}")


@contextmanager
def qmp(path):
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as conn:
        conn.settimeout(5)
        conn.connect(str(path))
        with conn.makefile("rb") as reader:
            hello = json.loads(reader.readline())
            if "QMP" not in hello:
                raise RuntimeError(f"Invalid QMP greeting: {hello}")

            def call(command, **arguments):
                request = {"execute": command, "arguments": arguments}
                conn.sendall(json.dumps(request).encode("utf-8") + b"\n")
                for line in reader:
                    response = json.loads(line)
                    if "error" in response:
                        raise RuntimeError(f"QMP {command}: {response['error']}")
                    if "return" in response:
                        return response["return"]
                raise RuntimeError(f"QMP disconnected during {command}")

            call("qmp_capabilities")
            yield call


def counters(path):
    if not path.exists():
        return []
    log = path.read_text(encoding="ascii", errors="replace")
    return [int(value) for value in re.findall(r"^counter=(\d+)\n", log, re.MULTILINE)]


def finished(call):
    result = call("query-migrate")
    status = result["status"]
    if status in {"failed", "cancelled"}:
        raise RuntimeError(f"Migration {status}: {result}")
    return result if status == "completed" else None


def migrate(kernel, busybox, output):
    output = output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    print(f"Logs: {output}", flush=True)
    serial_a, serial_b = (output / f"{side}.serial.log" for side in ("A", "B"))
    with tempfile.TemporaryDirectory(prefix="vm-migrate-", dir="/tmp") as tmp, ExitStack() as stack:
        work = Path(tmp)
        initrd = build_initramfs(work, busybox)
        common = [
            "qemu-system-x86_64", "-machine", "pc,accel=tcg", "-m", "256",
            "-smp", "1", "-display", "none", "-monitor", "none", "-nic", "none",
            "-kernel", str(kernel), "-initrd", str(initrd),
            "-append", "console=ttyS0 rdinit=/init quiet", "-no-reboot",
        ]
        management_a, management_b = (work / f"{side}.qmp" for side in ("A", "B"))
        channel = work / "migration.sock"

        source = stack.enter_context(emulator(
            common + ["-serial", f"file:{serial_a}", "-qmp", f"unix:{management_a},server=on,wait=off"],
            output / "A.qemu.log",
        ))
        wait_for("three guest counter entries on A", lambda: len(counters(serial_a)) >= 3, [source])

        destination = stack.enter_context(emulator(
            common + ["-serial", f"file:{serial_b}", "-qmp", f"unix:{management_b},server=on,wait=off",
                      "-incoming", f"unix:{channel}"],
            output / "B.qemu.log",
        ))
        processes = [source, destination]
        wait_for("migration sockets", lambda: all(
            path.exists() for path in (management_a, management_b, channel)
        ), processes)

        with qmp(management_a) as a, qmp(management_b) as b:
            a("migrate", uri=f"unix:{channel}")
            outcome = wait_for("completed migration", lambda: finished(a), processes)
            wait_for("three guest counter entries on B", lambda: len(counters(serial_b)) >= 3, processes)
            state_a, state_b = a("query-status"), b("query-status")

        first_b = counters(serial_b)[0]
        last_a = counters(serial_a)[-1]
        evidence = {
            "migration": outcome, "source": state_a, "destination": state_b,
            "last_counter_a": last_a, "first_counter_b": first_b,
        }
        (output / "result.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")
        if state_a["running"] or not state_b["running"] or first_b != last_a + 1:
            raise RuntimeError(f"Counter or VM state did not carry over: {evidence}")
        print(f"PASS: last counter on A = {last_a}, first counter on B = {first_b}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("kernel", type=Path, help="Path to an x86_64 Linux bzImage")
    parser.add_argument("--busybox", type=Path, default=Path("/usr/bin/busybox"))
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    for command in ("qemu-system-x86_64", "cpio"):
        if shutil.which(command) is None:
            parser.error(f"{command} is missing. See README.md for the WSL setup command.")
    for path in (args.kernel, args.busybox):
        if not path.is_file():
            parser.error(f"File not found: {path}")
    output = args.out
    if output is None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
        output = Path(__file__).resolve().parents[2] / ".local-analysis" / "vm-live-migration" / stamp
    migrate(args.kernel.resolve(), args.busybox.resolve(), output)


if __name__ == "__main__":
    main()
