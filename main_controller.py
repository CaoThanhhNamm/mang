import time
import yaml
import subprocess
from data_collection import collect_data
from ai_model import AIModel

AMF_CONFIG = '/etc/open5gs/amf.yaml'
SMF_CONFIG = '/etc/open5gs/smf.yaml'

def apply_config(load_category, max_bitrate, qos_priority, max_ue_count):
    print(f"Áp dụng config: {load_category} - Max Bitrate: {max_bitrate} Mbps, QoS Priority: {qos_priority}, Max UE: {max_ue_count}")
    
    # Edit AMF.yaml: Update max_ue dưới section amf
    try:
        with open(AMF_CONFIG, 'r') as f:
            amf_data = yaml.safe_load(f)
        if 'amf' in amf_data:
            amf_data['amf']['max_ue'] = max_ue_count
        with open(AMF_CONFIG, 'w') as f:
            yaml.safe_dump(amf_data, f)
    except Exception as e:
        print(f"Lỗi edit AMF config: {e}")
    
    # Edit SMF.yaml: Giả định update max_bitrate và qos dưới smf (thay bằng section thực nếu khác)
    try:
        with open(SMF_CONFIG, 'r') as f:
            smf_data = yaml.safe_load(f)
        if 'smf' in smf_data:
            # Giả định có 'max_bitrate' và 'qos_priority', thay bằng key thực
            smf_data['smf']['max_bitrate'] = max_bitrate
            smf_data['smf']['qos_priority'] = qos_priority
        with open(SMF_CONFIG, 'w') as f:
            yaml.safe_dump(smf_data, f)
    except Exception as e:
        print(f"Lỗi edit SMF config: {e}")
    
    # Restart services
    try:
        subprocess.call(['sudo', 'systemctl', 'restart', 'open5gs-amfd'])
        subprocess.call(['sudo', 'systemctl', 'restart', 'open5gs-smfd'])
        print("Restart services thành công")
    except Exception as e:
        print(f"Lỗi restart: {e}")

if __name__ == '__main__':
    ai = AIModel()
    
    # Bootstrap: Thu thập 15 data points
    print("Bootstrap: Thu thập 15 data points...")
    for _ in range(15):
        collect_data()
        time.sleep(2)
    
    # Huấn luyện ban đầu
    try:
        ai.train()
        print("Model huấn luyện thành công")
    except ValueError as e:
        print(e)
        exit(1)
    
    # Optimization loop: Mỗi 30s
    while True:
        current_metrics = collect_data()
        load_score = ai.predict(current_metrics)
        load_category, max_bitrate, qos_priority, max_ue_count = ai.classify_load(load_score)
        
        apply_config(load_category, max_bitrate, qos_priority, max_ue_count)
        
        # Continuous learning: Retrain với data mới
        ai.train()
        
        time.sleep(30)
