import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

class Settings:
    # Ses Ayarları
    SPEECH_LANGUAGE = "tr-TR"
    SPEECH_RATE = 150
    SPEECH_VOLUME = 0.9
    
    # Sensör Ayarları
    SENSOR_UPDATE_INTERVAL = 5  # saniye
    DATA_RETENTION_DAYS = 30
    
    # Veritabanı
    DATABASE_URL = f"sqlite:///{BASE_DIR}/logs/sensor_logs.db"
    
    # MQTT (gelecekte kullanılacak)
    MQTT_BROKER = "localhost"
    MQTT_PORT = 1883

settings = Settings()