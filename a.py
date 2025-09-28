#!/usr/bin/env python3
"""
simulate_load_phases.py

Mô phỏng 3 giai đoạn: low, medium, high
Mỗi giai đoạn kéo dài 5 phút (300s)

Yêu cầu: pip install paramiko psutil
Chạy: python3 simulate_load_phases.py
"""

import time
import json
import threading
import paramiko
import psutil
import shlex
from datetime import datetime

# ---------- CONFIG từ bạn (đã cho) ----------
SSH_HOST = '192.168.29.129'  # UERANSIM IP
SSH_USERNAME = 'truc'
SSH_PASSWORD = '123456789'
UERANSIM_PATH = '/home/truc/UERANSIM'
IPERF_SERVER_IP = '192.168.29.128'  # Open5GS (iperf server)
IPERF_PORT = 5201

DATA_FILE = 'simulated_data.json'
# Câu lệnh UE CHÍNH XÁC (theo yêu cầu)
UE_COMMAND = './build/nr-ue -c config/open5gs-ue-68caca4995185f1111be196f.yaml'
# ------------------------------------------------

# Phase definitions (you can tune these)
PHASES = [
    {'name': 'low',    'ue_count': 1, 'bw_per_ue_mbps': 2,   'duration_s': 300},
    {'name': 'medium', 'ue_count': 2, 'bw_per_ue_mbps': 20,  'duration_s': 300},
    {'name': 'high',   'ue_count': 4, 'bw_per_ue_mbps': 200, 'duration_s': 300},
]

# Interval to collect metrics while a phase is running (seconds)
COLLECT_INTERVAL = 10


# ---------- SSH helper ----------
def ssh_connect():
    client = paramiko.SSHClient()
    client.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    client.connect(SSH_HOST, username=SSH_USERNAME, password=SSH_PASSWORD, timeout=10)
    return client


def ssh_exec(client, cmd, timeout=30):
    """
    Execute cmd on remote via paramiko robustly.
    - get_pty=True to allow sudo prompts that need a tty
    - đọc theo chunk, không block vô thời hạn
    Returns (stdout_str, stderr_str, exit_status)
    """
    stdin, stdout, stderr = client.exec_command(cmd, get_pty=True)
    out = []
    err = []
    chan = stdout.channel
    start = time.time()

    # Nếu cần gửi dữ liệu vào stdin, có thể dùng stdin.write(...) trước đây (không cần cho echo|sudo)
    # Loop until exit_status_ready or timeout
    while True:
        # read stdout if ready
        if chan.recv_ready():
            try:
                chunk = chan.recv(32768)
                if chunk:
                    out.append(chunk.decode('utf-8', errors='ignore'))
            except Exception:
                pass

        # read stderr if ready
        if chan.recv_stderr_ready():
            try:
                chunk = chan.recv_stderr(32768)
                if chunk:
                    err.append(chunk.decode('utf-8', errors='ignore'))
            except Exception:
                pass

        # if command finished, break
        if chan.exit_status_ready():
            break

        # timeout check
        if time.time() - start > timeout:
            # try to read whatever left briefly then break
            break

        time.sleep(0.05)

    # read any remaining data (non-blocking)
    while chan.recv_ready():
        out.append(chan.recv(32768).decode('utf-8', errors='ignore'))
    while chan.recv_stderr_ready():
        err.append(chan.recv_stderr(32768).decode('utf-8', errors='ignore'))

    # get exit status if available
    try:
        exit_status = chan.recv_exit_status() if chan.exit_status_ready() else -1
    except Exception:
        exit_status = -1

    return ''.join(out), ''.join(err), exit_status


# Thay thế start_ue_instance cũ bằng hàm sau
def start_ue_instance(client, idx):
    """
    Start a UE process on remote (in UERANSIM_PATH) using nohup and echo password -> sudo.
    Returns PID string or None.
    """
    logname = f'ue_{idx}.log'
    # Quote paths/passwords safely
    pw = shlex.quote(SSH_PASSWORD)
    remote_path = shlex.quote(UERANSIM_PATH)
    # UE_COMMAND may contain args; we wrap it in sh -c to be safe
    ue_cmd_escaped = UE_COMMAND  # if your UE_COMMAND has special chars, consider quoting differently
    # Use -p "" to suppress sudo prompt message, echo password into sudo -S
    cmd = f'cd {remote_path} && echo {pw} | sudo -S -p "" nohup {ue_cmd_escaped} > {logname} 2>&1 & echo $!'
    out, err, code = ssh_exec(client, cmd, timeout=20)
    # Log for debug
    if err:
        print(f"[SSH:start_ue] stderr: {err.strip()}")
    if out:
        # last line expected to be PID
        pid_line = out.strip().splitlines()[-1].strip()
        # sanitize PID (digits)
        pid = pid_line if pid_line.isdigit() else None
        if pid:
            print(f"[SSH] Started UE #{idx}, PID={pid}")
            return pid
    print(f"[SSH] Failed to start UE #{idx}. out={out!r} err={err!r} code={code}")
    return None


def stop_remote_pid(client, pid):
    try:
        # use sudo kill -9
        cmd = f'echo {SSH_PASSWORD!r} | sudo -S kill -9 {pid} || true'
        ssh_exec(client, cmd)
        print(f"[SSH] Killed PID {pid}")
    except Exception as e:
        print(f"[SSH] Error killing PID {pid}: {e}")


# ---------- Start iperf stream on UERANSIM ----------
def start_iperf_stream(client, idx, bw_mbps, duration_s):
    """
    Start an iperf3 client in background on remote. Uses UDP (-u) to control bandwidth.
    Returns pid of iperf process if possible.
    """
    logname = f'iperf_{idx}.log'
    # iperf3 -c <server> -p <port> -u -b <bw>M -t <duration>
    cmd = f'cd {UERANSIM_PATH} && nohup iperf3 -c {IPERF_SERVER_IP} -p {IPERF_PORT} -u -b {bw_mbps}M -t {duration_s} > {logname} 2>&1 & echo $!'
    out, err, code = ssh_exec(client, cmd, timeout=10)
    if code == 0 and out.strip():
        pid = out.strip().splitlines()[-1].strip()
        print(f"[SSH] Started iperf #{idx}, PID={pid}, bw={bw_mbps}M")
        return pid
    else:
        print(f"[SSH] Failed to start iperf #{idx}. out={out!r} err={err!r} code={code}")
        return None


# ---------- Data collection ----------
def collect_local_metrics():
    """Fallback local metrics if no external collect_data available."""
    cpu = psutil.cpu_percent(interval=1)
    mem = psutil.virtual_memory().percent
    net = psutil.net_io_counters()
    net_total = net.bytes_sent + net.bytes_recv
    return {
        'timestamp': datetime.now().isoformat(),
        'cpu_percent': cpu,
        'mem_percent': mem,
        'net_bytes_total': net_total
    }


def append_record(record):
    try:
        try:
            with open(DATA_FILE, 'r') as f:
                data = json.load(f)
        except FileNotFoundError:
            data = []
        data.append(record)
        with open(DATA_FILE, 'w') as f:
            json.dump(data, f, indent=2)
    except Exception as e:
        print(f"[DATA] Error writing data file: {e}")


# Try to import data_collection.collect_data() if exists (user provided code)
try:
    from data_collection import collect_data as external_collect_data
    def collect_metrics_wrapper():
        try:
            rec = external_collect_data()
            return rec
        except Exception as e:
            print(f"[DATA] external collect_data error: {e}. Falling back to local metrics.")
            return collect_local_metrics()
except Exception:
    def collect_metrics_wrapper():
        return collect_local_metrics()


# ---------- Main orchestration ----------
def run_phase(phase):
    name = phase['name']
    ue_count = phase['ue_count']
    bw = phase['bw_per_ue_mbps']
    duration = phase['duration_s']
    print(f"\n=== PHASE: {name.upper()} | UE={ue_count} | BW/UE={bw}M | DUR={duration}s ===")

    client = ssh_connect()
    ue_pids = []
    iperf_pids = []

    try:
        # Start UEs
        for i in range(ue_count):
            pid = start_ue_instance(client, i+1)
            if pid:
                ue_pids.append(pid)
            time.sleep(0.5)  # small gap

        # Start iperf streams (one per UE)
        for i in range(ue_count):
            pid = start_iperf_stream(client, i+1, bw, duration)
            if pid:
                iperf_pids.append(pid)
            time.sleep(0.2)

        # Collect metrics periodically during the phase
        start_t = time.time()
        next_collect = 0
        while time.time() - start_t < duration:
            if time.time() >= next_collect:
                rec = collect_metrics_wrapper()
                # enrich with phase info
                rec.update({
                    'phase': name,
                    'phase_ue_count': ue_count,
                    'phase_bw_per_ue_mbps': bw
                })
                append_record(rec)
                print(f"[COLLECT] {name} - saved metric @ {rec.get('timestamp')}")
                next_collect = time.time() + COLLECT_INTERVAL
            time.sleep(1)

        print(f"[PHASE] {name} completed. Waiting a moment before cleanup...")
        time.sleep(2)

    except KeyboardInterrupt:
        print("[MAIN] KeyboardInterrupt - cleaning up now.")
    finally:
        # Stop iperf (they should stop automatically after duration but ensure)
        for pid in iperf_pids:
            if pid:
                try:
                    ssh_exec(client, f'kill -9 {pid} || true')
                except Exception:
                    pass

        # Stop UE processes
        for pid in ue_pids:
            if pid:
                stop_remote_pid(client, pid)

        client.close()


def main():
    print("Starting load phases simulation (low -> medium -> high). Press Ctrl+C to stop and cleanup.")
    try:
        for phase in PHASES:
            run_phase(phase)
            # short pause between phases
            time.sleep(3)
    except KeyboardInterrupt:
        print("Interrupted by user. Exiting.")
    finally:
        print("Simulation finished. Collected data saved to", DATA_FILE)


if __name__ == '__main__':
    main()

