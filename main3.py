#!/usr/bin/env python3
"""
Akıllı Ev Sesli Asistanı - Ana Dosya
Mevcut çalışan kod ile modüler yapıyı entegre eder
"""

import os
import sys
from pathlib import Path
import asyncio
import threading

# Proje dizinini PATH'a ekle
sys.path.insert(0, str(Path(__file__).parent))

# Mevcut kodun importları
import speech_recognition as sr
import google.generativeai as genai
from dotenv import load_dotenv
import requests
from datetime import datetime
from gtts import gTTS
import pygame
import tempfile
import re
import json

# Yeni modüller
from sensors.sensor_manager import SensorManager
from core.command_handler import CommandHandler
from core.tts_engine import create_tts_engine, TTSEngine
from config.settings import settings
import logging

# .env dosyasından API key'i yükle
load_dotenv()

# Cartesia API Key (eğer .env'de yoksa buraya eklenebilir)
if not os.getenv("CARTESIA_API_KEY"):
    os.environ["CARTESIA_API_KEY"] = "sk_car_1mWBHWic2RTQGrgN2ekuir"

# Loglama ayarla
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Gemini API yapılandırması
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    GEMINI_API_KEY = "AIzaSyCp0aQCSzsPYZiZ5Oldh5OEZkYb2XCF30Q"

genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel('gemini-2.5-flash')

# Ses tanıma motoru
recognizer = sr.Recognizer()

# Pygame mixer'ı başlat (ses çalmak için)
pygame.mixer.init()

# TTS Engine ayarları
# Seçenekler: "gtts", "cartesia", "pyttsx3"
TTS_ENGINE_TYPE = os.getenv("TTS_ENGINE", "cartesia")  # Varsayılan: Cartesia

# Ses ayarları (gTTS için)
VOICE_TLD = 'com'  # 'com', 'com.tr', 'com.au', 'co.uk' gibi değerler
VOICE_SLOW = False  # False = hızlı, True = yavaş

class SmartHomeVoiceAssistant:
    def __init__(self):
        logger.info("Akıllı Ev Sesli Asistanı başlatılıyor...")
        
        # Mevcut komponentleri başlat
        self.setup_existing_components()
        
        # Yeni akıllı ev komponentlerini başlat
        self.setup_smart_home_components()
        
        # Sensör verilerini izleme thread'i
        self.monitoring_active = True
        self.monitor_thread = threading.Thread(target=self.monitor_sensors, daemon=True)
        self.monitor_thread.start()
        
        logger.info("Asistan hazır! Sensör izleme aktif.")
    
    def setup_existing_components(self):
        """Mevcut çalışan komponentleri kur"""
        print("🔧 Mevcut ses ve AI komponentleri yükleniyor...")
        
        # TTS Engine'i başlat
        try:
            if TTS_ENGINE_TYPE.lower() == "cartesia":
                print("🎤 Cartesia TTS Engine yükleniyor...")
                cartesia_api_key = os.getenv("CARTESIA_API_KEY")
                if not cartesia_api_key:
                    print("⚠️  CARTESIA_API_KEY bulunamadı, gTTS'e geçiliyor...")
                    self.tts_engine = create_tts_engine("gtts", tld=VOICE_TLD, slow=VOICE_SLOW)
                else:
                    self.tts_engine = create_tts_engine(
                        "cartesia",
                        api_key=cartesia_api_key,
                        model_id="sonic",  # veya "sonic-3"
                        voice_id=None  # Varsayılan ses kullanılacak
                    )
                    print("✅ Cartesia TTS Engine hazır!")
            elif TTS_ENGINE_TYPE.lower() == "pyttsx3":
                print("🎤 Pyttsx3 TTS Engine yükleniyor...")
                self.tts_engine = create_tts_engine("pyttsx3", rate=150, volume=0.9)
            else:
                print("🎤 Google TTS (gTTS) Engine yükleniyor...")
                self.tts_engine = create_tts_engine("gtts", tld=VOICE_TLD, slow=VOICE_SLOW)
        except Exception as e:
            print(f"⚠️  TTS Engine hatası: {e}")
            print("🔄 Varsayılan gTTS'e geçiliyor...")
            self.tts_engine = create_tts_engine("gtts", tld=VOICE_TLD, slow=VOICE_SLOW)
        
        # Ses ayarları (geriye dönük uyumluluk için)
        self.voice_tld = VOICE_TLD
        self.voice_slow = VOICE_SLOW
        
        # Ses tanıma
        self.recognizer = recognizer
        
        # AI modeli
        self.gemini_model = model
        
    def setup_smart_home_components(self):
        """Yeni akıllı ev komponentlerini kur"""
        print("🏠 Akıllı ev sensör sistemi başlatılıyor...")
        
        # Sensör yöneticisi
        db_path = str(Path(__file__).parent / "logs" / "sensor_logs.db")
        self.sensor_manager = SensorManager(db_path)
        
        # Komut işleyici
        self.command_handler = CommandHandler(self.sensor_manager)
        
        # Varsayılan sensörleri ekle
        self.add_default_sensors()
        
        # Demo sensör verileri ekle (gerçek sensörler olana kadar)
        self.add_demo_sensor_data()
    
    def add_default_sensors(self):
        """Varsayılan sensörleri ekle"""
        default_sensors = [
            ('salon_light', 'light', 'Salon'),
            ('mutfak_light', 'light', 'Mutfak'),
            ('yatak_odası_light', 'light', 'Yatak Odası'),
            ('motion_mutfak', 'motion', 'Mutfak'),
            ('motion_salon', 'motion', 'Salon'),
            ('temperature_indoor', 'temperature', 'Indoor'),
            ('humidity_indoor', 'humidity', 'Indoor'),
            ('energy_main', 'energy', 'Main'),
            ('door_front', 'security', 'Front Door'),
            ('window_salon', 'security', 'Salon Window')
        ]
        
        for sensor_id, sensor_type, location in default_sensors:
            self.sensor_manager.add_sensor(sensor_id, sensor_type, location)
            print(f"  ✅ {location} - {sensor_type} sensörü eklendi")
    
    def add_demo_sensor_data(self):
        """Demo sensör verileri ekle (gerçek sensörler bağlanana kadar)"""
        from datetime import datetime, timedelta
        import random
        
        # Son 24 saat için demo veri oluştur
        now = datetime.now()
        
        for sensor_id in self.sensor_manager.sensors.keys():
            sensor_info = self.sensor_manager.sensors[sensor_id]
            sensor_type = sensor_info['type']
            
            # Sensör tipine göre demo veri
            for i in range(24):  # Her saat için
                timestamp = now - timedelta(hours=i)
                
                if sensor_type == 'light':
                    value = random.randint(0, 100)  # Işık seviyesi 0-100
                    unit = 'lux'
                elif sensor_type == 'temperature':
                    value = random.uniform(18.0, 25.0)  # Sıcaklık
                    unit = '°C'
                elif sensor_type == 'humidity':
                    value = random.uniform(40.0, 70.0)  # Nem
                    unit = '%'
                elif sensor_type == 'motion':
                    value = random.choice([0, 1])  # Hareket yok/var
                    unit = 'binary'
                elif sensor_type == 'energy':
                    value = random.uniform(0.5, 3.0)  # Enerji tüketimi
                    unit = 'kWh'
                else:
                    value = random.randint(0, 1)
                    unit = 'state'
                
                # Sensör verisini logla
                from sensors.sensor_manager import SensorData
                sensor_data = SensorData(
                    timestamp=timestamp,
                    sensor_id=sensor_id,
                    sensor_type=sensor_type,
                    value=value,
                    unit=unit
                )
                self.sensor_manager.log_data(sensor_data)
        
        print("  📊 Demo sensör verileri eklendi")
    
    def clean_text_for_speech(self, text):
        """Metni konuşma için optimize et - daha akıcı hale getir"""
        # Mevcut fonksiyonun aynısı
        text = " ".join(text.split())
        text = re.sub(r'\s+([,.!?;:])', r'\1', text)
        text = re.sub(r'([,.!?;:])\s*([,.!?;:])', r'\1 \2', text)
        return text.strip()
    
    def speak(self, text, tld=None, slow=None, **kwargs):
        """Metni TTS engine ile sese çevir ve konuş"""
        print(f"🤖 Asistan: {text}")
        
        try:
            # TTS engine kullan
            if hasattr(self, 'tts_engine') and self.tts_engine:
                # gTTS için özel parametreler
                from core.tts_engine import GTTSEngine
                if isinstance(self.tts_engine, GTTSEngine):
                    use_tld = tld if tld else self.voice_tld
                    use_slow = slow if slow is not None else self.voice_slow
                    success = self.tts_engine.speak(text, tld=use_tld, slow=use_slow, **kwargs)
                else:
                    # Diğer engine'ler için (Cartesia, pyttsx3)
                    success = self.tts_engine.speak(text, **kwargs)
                
                if not success:
                    print(f"[SES ÇALINAMADI - Metin: {text}]")
            else:
                print("[UYARI] TTS Engine bulunamadı, metin yazdırılıyor.")
                print(f"Metin: {text}")
                    
        except Exception as e:
            print(f"Ses oynatma hatası: {e}")
            print(f"[SES ÇALINAMADI - Metin: {text}]")
    
    def listen(self):
        """Mikrofon'dan sesli komutu dinle"""
        with sr.Microphone() as source:
            print("🎤 Dinliyorum... (konuşabilirsiniz)")
            self.recognizer.adjust_for_ambient_noise(source, duration=1)
            try:
                audio = self.recognizer.listen(source, timeout=5, phrase_time_limit=10)
                print("🔊 Ses kaydedildi, işleniyor...")
                text = self.recognizer.recognize_google(audio, language='tr-TR')
                print(f"👤 Sen: {text}")
                return text
            except sr.WaitTimeoutError:
                print("⏰ Zaman aşımı - ses algılanamadı")
                return None
            except sr.UnknownValueError:
                print("❓ Ses anlaşılamadı, tekrar deneyin")
                return None
            except sr.RequestError as e:
                print(f"🌐 Ses tanıma servisi hatası: {e}")
                return None
    
    def search_web(self, query):
        """Web'de arama yap (Geliştirilmiş arama)"""
        try:
            url = f"https://api.duckduckgo.com/?q={query}&format=json&no_html=1&skip_disambig=1"
            response = requests.get(url, timeout=5)
            data = response.json()
            
            result_text = ""
            
            if data.get('AbstractText'):
                result_text = data['AbstractText']
            
            if data.get('RelatedTopics') and len(data['RelatedTopics']) > 0:
                topics_text = ""
                for topic in data['RelatedTopics'][:2]:
                    if isinstance(topic, dict) and topic.get('Text'):
                        topics_text += topic['Text'] + " "
                if topics_text:
                    result_text += " " + topics_text
            
            if not result_text:
                try:
                    wiki_url = f"https://tr.wikipedia.org/api/rest_v1/page/summary/{query.replace(' ', '_')}"
                    wiki_response = requests.get(wiki_url, timeout=5)
                    if wiki_response.status_code == 200:
                        wiki_data = wiki_response.json()
                        if wiki_data.get('extract'):
                            result_text = wiki_data['extract'][:500]
                except:
                    pass
            
            if result_text:
                return result_text.strip()
            else:
                return None
        except Exception as e:
            print(f"🔍 Web arama hatası: {e}")
            return None
    
    def get_current_time(self):
        """Şu anki zamanı detaylı olarak döndür"""
        now = datetime.now()
        hour = now.hour
        minute = now.minute
        return f"{hour:02d}:{minute:02d}"
    
    def get_current_date(self):
        """Şu anki tarihi döndür"""
        now = datetime.now()
        return now.strftime("%d %B %Y")
    
    def get_weather(self, city="Istanbul"):
        """Anlık hava durumu bilgisi al"""
        try:
            url = f"https://wttr.in/{city}?format=j1&lang=tr"
            response = requests.get(url, timeout=10)
            
            if response.status_code == 200:
                data = response.json()
                current = data.get('current_condition', [{}])[0]
                
                temp_c = current.get('temp_C', 'N/A')
                desc = current.get('lang_tr', [{}])[0].get('value', current.get('weatherDesc', [{}])[0].get('value', 'Bilinmiyor'))
                feels_like = current.get('FeelsLikeC', 'N/A')
                humidity = current.get('humidity', 'N/A')
                
                weather_info = f"{city} için hava durumu: {desc}, sıcaklık {temp_c} derece"
                if feels_like != 'N/A':
                    weather_info += f", hissedilen {feels_like} derece"
                
                return weather_info
            else:
                return None
        except Exception as e:
            print(f"☀️ Hava durumu hatası: {e}")
            return None
    
    def handle_smart_home_command(self, user_input):
        """Akıllı ev komutlarını işle"""
        user_lower = user_input.lower()
        
        # Sensör durum sorguları
        if any(keyword in user_lower for keyword in ['sensör', 'sıcaklık', 'nem', 'hareket', 'ışık seviyesi', 'enerji']):
            result = self.command_handler.process_command(user_input)
            return result.get('message', 'Komut işlendi')
        
        # Işık kontrolü
        elif any(keyword in user_lower for keyword in ['ışık aç', 'ışık kapat', 'lamba aç', 'lamba kapat']):
            result = self.command_handler.process_command(user_input)
            
            # Gerçek cihaz kontrolü burada yapılacak
            # Örnek: Philips Hue, TP-Link vs. entegrasyonu
            return result.get('message', 'Işık kontrol edildi')
        
        # Geçmiş veri sorgusu
        elif 'son' in user_lower and ('saat' in user_lower or 'dakika' in user_lower):
            result = self.command_handler.process_command(user_input)
            return result.get('message', 'Geçmiş veriler getirildi')
        
        return None
    
    def chat_with_gemini(self, user_input):
        """Gemini API ile sohbet et - Akıllı ev entegrasyonlu"""
        try:
            user_lower = user_input.lower()
            
            # Önce akıllı ev komutunu dene
            smart_home_response = self.handle_smart_home_command(user_input)
            if smart_home_response:
                return smart_home_response
            
            # Hava durumu sorgusu
            if any(keyword in user_lower for keyword in ['hava durumu', 'hava nasıl', 'hava', 'sıcaklık']):
                city = "Istanbul"
                cities = ['istanbul', 'ankara', 'izmir', 'antalya', 'bursa', 'adana','çorum' ,'çankırı' , 'konya' , 'gaziantep']
                for c in cities:
                    if c in user_lower:
                        city = c.capitalize()
                        break
                
                weather = self.get_weather(city)
                if weather:
                    return weather
                else:
                    return f"Üzgünüm, {city} için hava durumu bilgisi alınamadı."
            
            # Saat sorgusu
            if any(keyword in user_lower for keyword in ['saat kaç', 'zaman', 'ne zaman']):
                if 'saat' in user_lower or 'zaman' in user_lower:
                    current_time = self.get_current_time()
                    return f"Saat {current_time}."
            
            # Tarih sorgusu
            if any(keyword in user_lower for keyword in ['tarih', 'bugün', 'hangi gün', 'hangi tarih']):
                current_date = self.get_current_date()
                return f"Bugün {current_date}."
            
            # Ses değiştirme komutları
            if 'ses değiştir' in user_lower or 'ses tonu' in user_lower or 'ses' in user_lower:
                if 'erkek' in user_lower or 'daha derin' in user_lower:
                    self.voice_tld = 'com.au'
                    return "Ses tonu değiştirildi."
                elif 'kadın' in user_lower or 'daha yüksek' in user_lower:
                    self.voice_tld = 'com'
                    return "Ses tonu değiştirildi."
                elif 'yavaş' in user_lower:
                    self.voice_slow = True
                    return "Konuşma hızı yavaşlatıldı."
                elif 'hızlı' in user_lower:
                    self.voice_slow = False
                    return "Konuşma hızı artırıldı."
                else:
                    return "Ses ayarları: 'ses değiştir erkek/kadın' veya 'ses hızlı/yavaş' diyebilirsiniz."
            
            # Web araması
            web_keywords = ['ara', 'arama yap', 'web\'de ara', 'internette ara', 'google\'da ara', 'haber', 'güncel']
            needs_web_search = any(keyword in user_lower for keyword in web_keywords)
            
            if needs_web_search:
                search_query = user_input
                for keyword in ['web\'de', 'internette', 'google\'da', 'ara', 'arama yap']:
                    search_query = search_query.replace(keyword, '').strip()
                
                if search_query:
                    web_result = self.search_web(search_query)
                    
                    if web_result and len(web_result) > 50:
                        prompt = f"""Kullanıcı: "{user_input}"

Web sonucu: {web_result[:600]}

KISA CEVAP: Web sonucunu kullanarak maksimum 2-3 cümle ile öz ve doğru cevap ver. Gereksiz detay verme."""
                    else:
                        prompt = f"""Kullanıcı: "{user_input}"

KISA CEVAP: Maksimum 2-3 cümle ile kısa, öz ve doğru cevap ver."""
                else:
                    prompt = user_input
            else:
                # Sensör durumu hakkında bilgi ekle
                sensor_status = self.sensor_manager.get_current_status()
                sensor_info = ""
                
                for sensor_id, data in sensor_status.items():
                    if sensor_id.startswith('temperature_'):
                        sensor_info += f"{sensor_id}: {data['value']}°{data['unit']}, "
                    elif sensor_id.startswith('motion_'):
                        status = "hareket var" if data['value'] > 0 else "hareket yok"
                        sensor_info += f"{sensor_id}: {status}, "
                
                prompt = f"""Kullanıcı: "{user_input}"

Ev durumu: {sensor_info}

KISA CEVAP: Maksimum 2-3 cümle ile kısa, öz, doğru ve anlaşılır Türkçe cevap ver. Gereksiz detay veya açıklama ekleme. Direkt soruya cevap ver."""
            
            # Gemini'ye gönder
            response = self.gemini_model.generate_content(prompt)
            result_text = response.text.strip()
            
            if result_text.startswith('*') or result_text.startswith('#'):
                result_text = result_text.lstrip('*#').strip()
            
            if len(result_text) > 200:
                sentences = re.split(r'[.!?]', result_text)
                if len(sentences) > 1:
                    result_text = '. '.join(sentences[:2]) + '.'
                else:
                    result_text = result_text[:200] + "..."
            
            return result_text
        except Exception as e:
            print(f"Gemini hatası: {e}")
            return f"Hata oluştu, tekrar deneyin."
    
    def monitor_sensors(self):
        """Sensör durumlarını arka planda izle"""
        import time
        from datetime import datetime
        
        print("👁️  Sensör izleme başlatıldı...")
        
        while self.monitoring_active:
            try:
                # Her 30 saniyede bir sensör durumunu kontrol et
                time.sleep(30)
                
                # Kritik durumları kontrol et
                sensor_status = self.sensor_manager.get_current_status()
                
                for sensor_id, data in sensor_status.items():
                    sensor_info = self.sensor_manager.sensors.get(sensor_id, {})
                    
                    # Sıcaklık için kritik seviye kontrolü
                    if sensor_info.get('type') == 'temperature' and data['value'] > 30:
                        warning = f"⚠️ Uyarı: {sensor_id} sıcaklığı {data['value']}°C'ye ulaştı!"
                        print(warning)
                        # Sesli uyarı verebilirsiniz:
                        # self.speak(warning)
                    
                    # Hareket algılandığında
                    if sensor_info.get('type') == 'motion' and data['value'] > 0:
                        print(f"👣 Hareket algılandı: {sensor_id}")
                        
            except Exception as e:
                print(f"Sensör izleme hatası: {e}")
    
    def show_sensor_dashboard(self):
        """Sensör durumlarını göster"""
        print("\n" + "="*50)
        print("🏠 AKILLI EV DURUM PANELİ")
        print("="*50)
        
        sensor_status = self.sensor_manager.get_current_status()
        
        if not sensor_status:
            print("Henüz sensör verisi yok")
            return
        
        for sensor_id, data in sensor_status.items():
            sensor_info = self.sensor_manager.sensors.get(sensor_id, {})
            location = sensor_info.get('location', 'Bilinmeyen')
            sensor_type = sensor_info.get('type', 'Bilinmeyen')
            
            # Sensör tipine göre görsel
            icon = "📊"
            if sensor_type == 'light': icon = "💡"
            elif sensor_type == 'temperature': icon = "🌡️"
            elif sensor_type == 'humidity': icon = "💧"
            elif sensor_type == 'motion': icon = "👣"
            elif sensor_type == 'energy': icon = "⚡"
            elif sensor_type == 'security': icon = "🔒"
            
            print(f"{icon} {location} ({sensor_type}): {data['value']} {data['unit']}")
        
        print("="*50)
        print("Komutlar: 'ışıkları aç', 'sıcaklık kaç', 'hareket var mı', 'son 2 saat'")
        print("Çıkmak için 'dur' veya 'çıkış' deyin")
        print("="*50 + "\n")
    
    def run(self):
        """Ana döngüyü çalıştır"""
        self.speak("Merhaba! Akıllı ev sesli asistanı hazır. Hem sohbet edebilir hem de evinizi kontrol edebilirsiniz!")
        
        # Sensör panelini göster
        self.show_sensor_dashboard()
        
        while True:
            try:
                # Sesli komutu dinle
                user_input = self.listen()
                
                if user_input is None:
                    continue
                
                # Çıkış komutları
                if any(word in user_input.lower() for word in ['çıkış', 'kapat', 'bitir', 'görüşürüz', 'hoşça kal', 'dur']):
                    self.speak("Görüşmek üzere! Sensör izleme durduruluyor.")
                    self.monitoring_active = False
                    break
                
                # Panel göster komutu
                if any(word in user_input.lower() for word in ['panel', 'durum', 'sensör durumu', 'ev durumu']):
                    self.show_sensor_dashboard()
                    continue
                
                # Komutu işle
                response = self.chat_with_gemini(user_input)
                self.speak(response)
                
            except KeyboardInterrupt:
                self.speak("Program sonlandırılıyor. Görüşmek üzere!")
                self.monitoring_active = False
                break
            except Exception as e:
                print(f"Hata: {e}")
                self.speak("Bir hata oluştu, lütfen tekrar deneyin.")
        
        # Cleanup
        self.cleanup()
    
    def cleanup(self):
        """Kaynakları temizle"""
        if hasattr(self, 'tts_engine'):
            try:
                self.tts_engine.cleanup()
            except:
                pass
        print("🔌 Kaynaklar temizlendi.")

def main():
    """Program giriş noktası"""
    print("🚀 Akıllı Ev Sesli Asistanı Başlatılıyor...")
    print("🔧 Sensör sistemi kuruluyor...")
    
    # Gerekli dizinleri oluştur
    logs_dir = Path(__file__).parent / "logs"
    logs_dir.mkdir(exist_ok=True)
    
    assistant = SmartHomeVoiceAssistant()
    assistant.run()

if __name__ == "__main__":
    main()