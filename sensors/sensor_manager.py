import sqlite3
from datetime import datetime
from dataclasses import dataclass
from typing import Dict, Any, List, Optional

@dataclass
class SensorData:
    timestamp: datetime
    sensor_id: str
    sensor_type: str
    value: float
    unit: str

class SensorManager:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self.sensors: Dict[str, Dict[str, Any]] = {}
        self._init_database()
    
    def _init_database(self):
        """Veritabanını başlat"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS sensor_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
                sensor_id TEXT,
                sensor_type TEXT,
                value REAL,
                unit TEXT
            )
        ''')
        
        cursor.execute('''
            CREATE INDEX IF NOT EXISTS idx_sensor_time 
            ON sensor_logs(sensor_id, timestamp)
        ''')
        conn.commit()
        conn.close()
    
    def add_sensor(self, sensor_id: str, sensor_type: str, location: str = "Unknown", callback=None):
        """Sensör ekle"""
        self.sensors[sensor_id] = {
            'type': sensor_type,
            'location': location,
            'callback': callback,
            'last_value': None
        }
    
    def log_data(self, sensor_data: SensorData):
        """Sensör verisini kaydet"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO sensor_logs (timestamp, sensor_id, sensor_type, value, unit)
            VALUES (?, ?, ?, ?, ?)
        ''', (
            sensor_data.timestamp.isoformat(),
            sensor_data.sensor_id,
            sensor_data.sensor_type,
            sensor_data.value,
            sensor_data.unit
        ))
        
        conn.commit()
        conn.close()
        
        # Sensör bilgisini güncelle
        if sensor_data.sensor_id in self.sensors:
            self.sensors[sensor_data.sensor_id]['last_value'] = sensor_data.value
        
        # Callback çağır
        if sensor_data.sensor_id in self.sensors:
            callback = self.sensors[sensor_data.sensor_id]['callback']
            if callback:
                callback(sensor_data)
    
    def get_sensor_history(self, sensor_id: str, hours: int = 24) -> List[Dict]:
        """Sensör geçmişini getir"""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT * FROM sensor_logs 
            WHERE sensor_id = ? 
            AND timestamp >= datetime('now', ?)
            ORDER BY timestamp DESC
        ''', (sensor_id, f'-{hours} hours'))
        
        rows = cursor.fetchall()
        conn.close()
        
        return [dict(row) for row in rows]
    
    def get_current_status(self, sensor_type: str = None) -> Dict:
        """Mevcut sensör durumlarını getir"""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        if sensor_type:
            cursor.execute('''
                SELECT sensor_id, value, unit, MAX(timestamp)
                FROM sensor_logs
                WHERE sensor_type = ?
                GROUP BY sensor_id
            ''', (sensor_type,))
        else:
            cursor.execute('''
                SELECT sensor_id, value, unit, MAX(timestamp)
                FROM sensor_logs
                GROUP BY sensor_id
            ''')
        
        result = {}
        for row in cursor.fetchall():
            result[row[0]] = {
                'value': row[1],
                'unit': row[2],
                'last_update': row[3]
            }
        
        conn.close()
        return result