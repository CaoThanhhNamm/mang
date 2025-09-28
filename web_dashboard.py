from flask import Flask, jsonify
import json
from datetime import datetime
from data_collection import DATA_FILE

app = Flask(__name__)

@app.route('/status', methods=['GET'])
def get_status():
    try:
        with open(DATA_FILE, 'r') as f:
            data = json.load(f)
        latest = data[-1]  # Record mới nhất
        
        # Giả định predicted_load từ main, ở đây simulate hoặc lấy từ file
        predicted_load = 68.4  # Placeholder, tích hợp với AI nếu cần
        
        response = {
            "current_metrics": latest,
            "config": {
                "predicted_load": predicted_load,
                "load_category": "medium_load",  # Placeholder
                "max_bitrate": 100,
                "qos_priority": 5,
                "applied_at": latest['timestamp']
            },
            "timestamp": datetime.now().isoformat()
        }
        return jsonify(response)
    except:
        return jsonify({"error": "No data available"}), 404

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)  # Chạy trên port 5000
