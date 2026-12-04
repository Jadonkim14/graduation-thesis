#!/usr/bin/env python3
"""Migrate the CPC guest while one WSL client is receiving an SSE response."""

import json
import subprocess
import tempfile
from contextlib import ExitStack
from datetime import datetime
from pathlib import Path

from run import emulator, finished, qmp, wait_for


ROOT = Path(__file__).resolve().parents[2]
GUEST = ROOT / ".local-analysis/vm-live-migration/cpc-guest"
GATEWAY = "http://192.168.180.2:8080"
REQUEST = {"model": "cpc", "stream": True, "max_tokens": 1000,
           "messages": [{"role": "user", "content": "hello"}]}
DONE = "data: [DONE]"


def stream_lines(path):
    # Ignore a final line while curl is still writing it.
    return path.read_bytes().split(b"\n")[:-1]


def stream_active(path):
    lines = stream_lines(path)
    if DONE.encode() in lines:
        raise RuntimeError("Stream ended before migration could start")
    return sum(line.startswith(b"data: {") for line in lines) >= 5


def check_stream(path):
    lines = [line for line in stream_lines(path) if line.startswith(b"data: ")]
    events = [json.loads(line[6:]) for line in lines[:-1]]
    completion_ids = {event["id"] for event in events}
    if (not lines or lines[-1] != DONE.encode() or len(completion_ids) != 1
            or events[-1]["choices"][0]["finish_reason"] != "length"):
        raise RuntimeError("Expected one completed CPC stream ending with [DONE]")
    return {"completion_id": completion_ids.pop(), "json_events": len(events), "done": True}


def ready():
    response = subprocess.run(
        ["curl", "-fsS", "--max-time", "2", f"{GATEWAY}/readyz"],
        capture_output=True,
    )
    return response.returncode == 0 and json.loads(response.stdout).get("ready") is True


def now():
    return datetime.now().astimezone().isoformat(timespec="microseconds")


def main():
    for name in ("guest.qcow2", "seed.img", "baseline.sse"):
        if not (GUEST / name).is_file():
            raise SystemExit(f"Missing {GUEST / name}. Complete the baseline run first.")

    output = GUEST / datetime.now().strftime("migration-%Y%m%d-%H%M%S-%f")
    output.mkdir()
    print(f"Logs: {output}", flush=True)
    body = output / "stream.sse"
    headers = output / "stream.headers"
    evidence = {}

    try:
        with tempfile.TemporaryDirectory(prefix="cpc-migrate-", dir="/tmp") as tmp, ExitStack() as stack:
            work = Path(tmp)
            disk = work / "cpc.qcow2"
            subprocess.run(["qemu-img", "create", "-f", "qcow2", "-F", "qcow2", "-b",
                            str(GUEST / "guest.qcow2"), str(disk)], check=True)
            channel = work / "migration.sock"
            common = [
                "qemu-system-x86_64", "-machine", "pc,accel=tcg", "-cpu", "max", "-smp", "2", "-m", "2048",
                "-display", "none", "-monitor", "none",
                "-drive", f"file={disk},format=qcow2,if=virtio",
                "-drive", f"file={GUEST / 'seed.img'},format=raw,if=virtio,readonly=on",
            ]
            sockets = {side: work / f"{side}.qmp" for side in ("A", "B")}
            vms = {}
            for side in ("A", "B"):
                tap = f"cpctap-{side.lower()}"
                nic = f"tap,ifname={tap},script=no,downscript=no,model=virtio-net-pci,mac=52:54:00:18:00:02"
                options = ["-nic", nic, "-qmp", f"unix:{sockets[side]},server=on,wait=off",
                           "-serial", f"file:{output / f'{side}.serial.log'}"]
                if side == "B":
                    options.extend(["-incoming", f"unix:{channel}"])
                vms[side] = stack.enter_context(emulator(common + options, output / f"{side}.qemu.log"))

            processes = list(vms.values())
            wait_for("QMP and migration sockets", lambda: all(
                path.exists() for path in (*sockets.values(), channel)
            ), processes)
            wait_for("CPC readiness on A", ready, processes, timeout=240)
            print("CPC ready on A. Starting one streaming request.", flush=True)

            with (
                qmp(sockets["A"]) as a,
                qmp(sockets["B"]) as b,
                body.open("wb") as stream,
                (output / "curl.errors.log").open("wb") as errors,
            ):
                evidence["source_before"] = a("query-status")
                evidence["destination_before"] = b("query-status")
                if not evidence["source_before"]["running"] or evidence["destination_before"]["running"]:
                    raise RuntimeError("Expected A to be running and B to be waiting for migration")
                command = [
                    "curl", "--fail-with-body", "--no-buffer", "--silent", "--show-error", "--max-time", "120",
                    "--dump-header", str(headers), "--trace-time", "--trace-ascii", str(output / "stream.trace"),
                    f"{GATEWAY}/v1/chat/completions", "-H", "Content-Type: application/json",
                    "-H", "x-cpc-source: east", "-d", json.dumps(REQUEST),
                ]
                with subprocess.Popen(command, stdout=stream, stderr=errors) as client:
                    try:
                        wait_for("five CPC response events", lambda: stream_active(body), [*processes, client])
                        evidence["migration_requested_at"] = now()
                        print("Stream active. Migrating A → B.", flush=True)
                        a("migrate", uri=f"unix:{channel}")
                        evidence["migration"] = wait_for("completed migration", lambda: finished(a), processes)
                        evidence["migration_observed_complete_at"] = now()
                        evidence["source_after"] = a("query-status")
                        wait_for("B running", lambda: b("query-status")["running"], processes)
                        evidence["destination_after"] = b("query-status")
                        if evidence["source_after"]["status"] != "postmigrate":
                            raise RuntimeError("A did not enter postmigrate state")
                        if client.wait(timeout=125) != 0:
                            raise RuntimeError(f"curl failed ({client.returncode}); see curl.errors.log")
                        evidence["http_status"] = headers.read_text().splitlines()[0]
                        if evidence["http_status"].split()[1] != "200":
                            raise RuntimeError(f"Unexpected HTTP status: {evidence['http_status']}")
                        evidence["stream"] = check_stream(body)
                    finally:
                        if client.poll() is None:
                            client.terminate()

                b("system_powerdown")
                vms["B"].wait(timeout=60)
    finally:
        (output / "result.json").write_text(json.dumps(evidence, indent=2) + "\n", encoding="utf-8")

    print("PASS: A → B completed and the same HTTP request reached [DONE].")


if __name__ == "__main__":
    main()
