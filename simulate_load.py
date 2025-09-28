import time
import subprocess
import numpy as np
import threading
import os

# Config cập nhật, bỏ UE_IPS và SSH liên quan đến UE
IPERF_SERVER_IP = '192.168.29.129'  # Open5GS (hoặc server iperf)

def stress_cpu(level=1):
    """Tăng CPU: level 1=low, 2=medium, 3=high - Tăng threads để stress mạnh hơn"""
    def cpu_task():
        while True:
            x = sum(i**2 for i in range(1000000))
    
    threads = []
    for _ in range(level * 5):  # 5 low, 10 medium, 15 high
        t = threading.Thread(target=cpu_task)
        t.daemon = True
        t.start()
        threads.append(t)
    return threads

def stress_memory(level=1):
    """Tăng memory: Allocate array lớn, tăng size để memory cao hơn"""
    size = level * 2000 * 1024 * 1024 // 8  # 2GB low, 4GB medium, 6GB high
    arr = np.random.rand(size)
    return arr

def stress_traffic(level=1):
    """Tăng throughput: chỉ dùng iperf, bỏ ping flood, level 1=low, 2=medium, 3=high"""
    def iperf_task():
        try:
            subprocess.call(['iperf3', '-c', IPERF_SERVER_IP, '-t', '60', '-b', f'{level*50}M'])
        except:
            pass
    
    threads = []
    t_iperf = threading.Thread(target=iperf_task)
    t_iperf.daemon = True
    t_iperf.start()
    threads.append(t_iperf)
    
    return threads

def simulate_phase(phase_name, level, duration=300):
    """Mô phỏng một phase (low/medium/high) trong duration giây"""
    print(f"Bắt đầu phase {phase_name} (level {level}) trong {duration}s...")
    
    # Stress CPU
    cpu_threads = stress_cpu(level)
    
    # Stress memory
    mem_alloc = stress_memory(level)
    
    # Stress traffic (chỉ iperf)
    traffic_threads = stress_traffic(level)
    
    time.sleep(duration)
    
    # Cleanup
    print(f"Kết thúc phase {phase_name}")
    del mem_alloc  # Release memory

if __name__ == '__main__':
    while True:
        # Phase low: 5 phút
        simulate_phase('Low Load', 1, 1)
        
        # Phase medium: 5 phút
        simulate_phase('Medium Load', 2, 1)
        
        # Phase high: 5 phút
        simulate_phase('High Load', 3, 300)
        
        # Reset: Ngủ 2 phút trước loop lại
        print("Reset và chờ 2 phút...")
        time.sleep(120)
