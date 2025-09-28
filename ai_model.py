import json
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.preprocessing import StandardScaler
from data_collection import DATA_FILE

class AIModel:
    def __init__(self):
        self.model = RandomForestRegressor(n_estimators=100, random_state=42)
        self.scaler = StandardScaler()
        self.max_ue = 50  # Từ tài liệu
        self.max_latency = 20  # Giả định

    def calculate_load_score(self, features):
        cpu, mem, ue, tp, lat, pl = features
        ue_ratio = ue / self.max_ue
        lat_ratio = lat / self.max_latency
        load = (cpu * 0.3) + (mem * 0.2) + (ue_ratio * 0.3) + (lat_ratio * 0.2)
        return min(max(load, 0), 100)  # Normalize 0-100

    def load_data(self):
        try:
            with open(DATA_FILE, 'r') as f:
                data = json.load(f)
            features = []
            labels = []
            for record in data:
                feat = [
                    record['cpu_usage'],
                    record['memory_usage'],
                    record['active_ue_count'],
                    record['throughput_mbps'],
                    record['latency_ms'],
                    record['packet_loss_percent']
                ]
                label = self.calculate_load_score(feat)
                features.append(feat)
                labels.append(label)
            return np.array(features), np.array(labels)
        except FileNotFoundError:
            return np.array([]), np.array([])

    def train(self):
        X, y = self.load_data()
        if len(X) < 10:
            raise ValueError("Không đủ dữ liệu để huấn luyện (cần ít nhất 10 samples)")
        X_scaled = self.scaler.fit_transform(X)
        self.model.fit(X_scaled, y)

    def predict(self, current_metrics):
        features = np.array([[
            current_metrics['cpu_usage'],
            current_metrics['memory_usage'],
            current_metrics['active_ue_count'],
            current_metrics['throughput_mbps'],
            current_metrics['latency_ms'],
            current_metrics['packet_loss_percent']
        ]])
        features_scaled = self.scaler.transform(features)
        load_score = self.model.predict(features_scaled)[0]
        return load_score

    def classify_load(self, load_score):
        if load_score < 30:
            return 'low_load', 50, 1, 50  # Thêm max_ue cho AMF
        elif load_score < 70:
            return 'medium_load', 100, 5, 100
        else:
            return 'high_load', 200, 9, 200
