#!/usr/bin/env python3
"""
Akıllı Ev Sesli Asistanı - Cartesia TTS ile Güncellenmiş
Cartesia API uyumlu hale getirildi
"""

import os
import sys
from pathlib import Path
import threading
import time
import re
import json
import tempfile
import asyncio

# Proje dizinini PATH'a ekle
sys.path.insert(0, str(Path(__file__).parent))

# Mevcut kodun importları
import speech_recognition as sr
import google.generativeai as genai
from dotenv import load_dotenv
import requests
from datetime import datetime
import pygame

# Yeni modüller
from sensors.sensor_manager import SensorManager
from core.command_handler import CommandHandler
from config.settings import settings
import logging

# .env dosyasından API key'i yükle
load_dotenv()

# Cartesia API Key
CARTESIA_API_KEY = os.getenv("CARTESIA_API_KEY", "sk_car_1mWBHWic2RTQGrgN2ekuir")

# Loglama ayarla
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('logs/assistant.log'),
        logging.StreamHandler()
    ]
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

# Audio Player sınıfı
class AudioPlayer:
    """Optimize edilmiş audio player"""
    
    def __init__(self):
        pygame.mixer.init(frequency=24000, size=-16, channels=1, buffer=4096)
        pygame.mixer.music.set_volume(0.7)
        
        self.current_file = None
        self.is_playing = False
        
    def play_wav(self, wav_data: bytes) -> bool:
        """WAV data'yı çal"""
        try:
            # Önceki sesi durdur
            self.stop()
            
            # Geçici dosyaya kaydet
            with tempfile.NamedTemporaryFile(delete=False, suffix='.wav') as f:
                tmp_path = f.name
                f.write(wav_data)
                self.current_file = tmp_path
            
            # Ses seviyesini ayarla
            pygame.mixer.music.set_volume(0.7)
            
            # Yükle ve çal
            pygame.mixer.music.load(tmp_path)
            pygame.mixer.music.play()
            
            self.is_playing = True
            
            # Bitene kadar bekle
            while pygame.mixer.music.get_busy():
                time.sleep(0.05)
            
            # Temizle
            self._cleanup()
            
            return True
            
        except Exception as e:
            logger.error(f"WAV play error: {e}")
            self._cleanup()
            return False
    
    def play_mp3(self, mp3_data: bytes) -> bool:
        """MP3 data'yı çal"""
        try:
            self.stop()
            
            with tempfile.NamedTemporaryFile(delete=False, suffix='.mp3') as f:
                tmp_path = f.name
                f.write(mp3_data)
                self.current_file = tmp_path
            
            pygame.mixer.music.set_volume(0.7)
            pygame.mixer.music.load(tmp_path)
            pygame.mixer.music.play()
            
            self.is_playing = True
            
            while pygame.mixer.music.get_busy():
                time.sleep(0.05)
            
            self._cleanup()
            return True
            
        except Exception as e:
            logger.error(f"MP3 play error: {e}")
            self._cleanup()
            return False
    
    def stop(self):
        """Sesi durdur"""
        try:
            if pygame.mixer.music.get_busy():
                pygame.mixer.music.stop()
            self.is_playing = False
        except:
            pass
    
    def set_volume(self, volume: float):
        """Ses seviyesini ayarla"""
        try:
            volume = max(0.0, min(1.0, volume))
            pygame.mixer.music.set_volume(volume)
        except:
            pass
    
    def _cleanup(self):
        """Geçici dosyayı temizle"""
        try:
            if self.current_file and os.path.exists(self.current_file):
                os.unlink(self.current_file)
                self.current_file = None
        except:
            pass
    
    def cleanup(self):
        """Kaynakları temizle"""
        self.stop()
        self._cleanup()


class CartesiaTTS:
    """Cartesia TTS Engine - Güncellenmiş API"""
    
    def __init__(self, api_key: str):
        try:
            import cartesia
            self.cartesia = cartesia
            self.client = cartesia.AsyncCartesia(api_key=api_key)
            
            # Ses ayarları
            self.model_id = "sonic"
            
            # Audio player
            self.audio_player = AudioPlayer()
            
            # Cache için
            self.cache = {}
            self.max_cache_size = 20
            
            logger.info(f"CartesiaTTS başlatıldı")
            
        except ImportError:
            logger.error("Cartesia kütüphanesi yüklenmemiş!")
            print("💡 Lütfen çalıştırın: pip install cartesia")
            raise
        except Exception as e:
            logger.error(f"Cartesia init error: {e}")
            raise
    
    async def _get_voice_id_async(self) -> str:
        """Async olarak Türkçe ses bul"""
        try:
            voices = await self.client.voices.list()
            
            # Türkçe ses ara
            for voice in voices:
                voice_lower = voice.name.lower()
                if any(lang in voice_lower for lang in ['turkish', 'türkçe', 'turkey', 'türkiye', 'tr']):
                    logger.info(f"Türkçe ses bulundu: {voice.name}")
                    return voice.id
            
            # Varsayılan ses
            if voices:
                logger.info(f"Varsayılan ses: {voices[0].name}")
                return voices[0].id
            
            return "8a01e2a2-bc23-40e6-9814-8c63e2e0ce5a"
            
        except Exception as e:
            logger.warning(f"Voice search error: {e}")
            return "8a01e2a2-bc23-40e6-9814-8c63e2e0ce5a"
    
    def _clean_text(self, text: str) -> str:
        """Metni konuşma için optimize et"""
        text = " ".join(text.split())
        text = re.sub(r'\s+([,.!?;:])', r'\1', text)
        text = re.sub(r'([,.!?;:])\s*([,.!?;:])', r'\1 \2', text)
        return text.strip()
    
    def _split_text(self, text: str, max_length: int = 150) -> list:
        """Metni konuşma için parçalara böl"""
        sentences = re.findall(r'[^.!?]+[.!?]?', text)
        chunks = []
        current_chunk = ""
        
        for sentence in sentences:
            if len(current_chunk) + len(sentence) <= max_length:
                current_chunk += sentence
            else:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                current_chunk = sentence
        
        if current_chunk:
            chunks.append(current_chunk.strip())
        
        return chunks
    
    async def _generate_speech_async(self, text: str, voice_id: str) -> bytes:
        """Async olarak ses oluştur"""
        try:
            # Stream kullanarak ses oluştur
            stream = await self.client.tts.stream(
                model_id=self.model_id,
                voice_id=voice_id,
                transcript=text,
                output_format={
                    "container": "wav",
                    "sample_rate": 24000
                },
                voice_settings={
                    "speed": 1.0,
                    "similarity_boost": 0.8,
                    "stability": 0.8
                }
            )
            
            # Stream'den gelen dataları topla
            audio_chunks = []
            async for chunk in stream:
                if chunk:
                    audio_chunks.append(chunk)
            
            # Tüm chunk'ları birleştir
            if audio_chunks:
                return b''.join(audio_chunks)
            else:
                raise Exception("No audio data received")
                
        except Exception as e:
            logger.error(f"Speech generation error: {e}")
            raise
    
    async def speak_async(self, text: str) -> bool:
        """Async olarak metni konuş"""
        if not text or not text.strip():
            return False
        
        try:
            # Metni temizle
            clean_text = self._clean_text(text)
            
            # Voice ID al
            voice_id = await self._get_voice_id_async()
            
            # Cache kontrolü
            cache_key = f"{self.model_id}_{voice_id}_{clean_text}"
            if cache_key in self.cache:
                logger.debug(f"Cache hit: {clean_text[:50]}...")
                wav_data = self.cache[cache_key]
            else:
                # Ses oluştur
                logger.debug(f"Generating speech: {clean_text[:50]}...")
                wav_data = await self._generate_speech_async(clean_text, voice_id)
                
                # Cache'e ekle
                self.cache[cache_key] = wav_data
                
                # Cache boyutunu kontrol et
                if len(self.cache) > self.max_cache_size:
                    first_key = next(iter(self.cache))
                    del self.cache[first_key]
            
            # Audio player ile çal
            success = self.audio_player.play_wav(wav_data)
            
            return success
            
        except Exception as e:
            logger.error(f"Speak error: {e}")
            return False
    
    def speak(self, text: str, **kwargs) -> bool:
        """Metni konuş - sync wrapper"""
        try:
            # Async fonksiyonu sync olarak çalıştır
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            result = loop.run_until_complete(self.speak_async(text))
            loop.close()
            return result
        except Exception as e:
            logger.error(f"Sync speak error: {e}")
            return False
    
    def cleanup(self):
        """Kaynakları temizle"""
        try:
            self.audio_player.cleanup()
            self.cache.clear()
        except:
            pass


class GoogleTTS:
    """Google TTS Engine - Fallback için"""
    
    def __init__(self):
        from gtts import gTTS
        self.gTTS = gTTS
        self.audio_player = AudioPlayer()
        
    def speak(self, text: str, **kwargs) -> bool:
        """Google TTS ile konuş"""
        try:
            clean_text = self._clean_text(text)
            
            # TTS oluştur
            tts = self.gTTS(text=clean_text, lang='tr', slow=False, tld='com')
            
            # Geçici dosyaya kaydet
            with tempfile.NamedTemporaryFile(delete=False, suffix='.mp3') as f:
                tmp_path = f.name
                tts.save(tmp_path)
            
            # Çal
            success = self.audio_player.play_mp3(open(tmp_path, 'rb').read())
            
            # Temizle
            try:
                os.unlink(tmp_path)
            except:
                pass
            
            return success
            
        except Exception as e:
            logger.error(f"Google TTS error: {e}")
            return False
    
    def _clean_text(self, text: str) -> str:
        """Metni temizle"""
        text = " ".join(text.split())
        text = re.sub(r'\s+([,.!?;:])', r'\1', text)
        text = re.sub(r'([,.!?;:])\s*([,.!?;:])', r'\1 \2', text)
        return text.strip()
    
    def cleanup(self):
        """Kaynakları temizle"""
        self.audio_player.cleanup()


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
        print("🎤 TTS Engine yükleniyor...")
        
        try:
            # Önce Cartesia'yı dene
            self.tts_engine = CartesiaTTS(api_key=CARTESIA_API_KEY)
            print("✅ Cartesia TTS Engine hazır!")
            
            # Test konuşması
            test_result = self.tts_engine.speak("Sistem hazır.")
            if test_result:
                print("✅ Cartesia test konuşması başarılı!")
            else:
                print("⚠️ Cartesia test başarısız, Google TTS'e geçiliyor...")
                self.tts_engine = GoogleTTS()
                print("✅ Google TTS Engine hazır!")
                
        except Exception as e:
            print(f"❌ Cartesia hatası: {e}")
            print("🔄 Google TTS'e geçiliyor...")
            
            try:
                self.tts_engine = GoogleTTS()
                print("✅ Google TTS Engine hazır!")
            except Exception as e2:
                print(f"❌ Google TTS hatası: {e2}")
                self.tts_engine = None
        
        # Ses tanıma
        self.recognizer = recognizer
        
        # AI modeli
        self.gemini_model = model
        
        # Kullanıcı adı
        self.user_name = "Kübra"
    
    def setup_smart_home_components(self):
        """Yeni akıllı ev komponentlerini kur"""
        print("🏠 Akıllı ev sensör sistemi başlatılıyor...")
        
        # Sensör yöneticisi
        db_path = str(Path(__file__).parent / "logs" / "sensor_logs.db")
        os.makedirs(os.path.dirname(db_path), exist_ok=True)
        
        try:
            self.sensor_manager = SensorManager(db_path)
        except Exception as e:
            print(f"⚠️ Sensör yöneticisi hatası: {e}")
            # Geçici sensör yöneticisi oluştur
            class TempSensorManager:
                def __init__(self):
                    self.sensors = {}
                    self.db_path = db_path
                
                def add_sensor(self, sensor_id, sensor_type, location=None):
                    self.sensors[sensor_id] = {'type': sensor_type, 'location': location}
                
                def log_data(self, sensor_data):
                    pass
                
                def get_current_status(self, sensor_type=None):
                    return {
                        'motion_mutfak': {'value': 1, 'unit': 'binary'},
                        'motion_salon': {'value': 1, 'unit': 'binary'},
                        'temperature_indoor': {'value': 23.3, 'unit': '°C'}
                    }
                
                def get_sensor_history(self, sensor_id, hours=24):
                    return []
            
            self.sensor_manager = TempSensorManager()
            print("⚠️ Geçici sensör yöneticisi kullanılıyor")
        
        # Komut işleyici
        try:
            self.command_handler = CommandHandler(self.sensor_manager)
        except Exception as e:
            print(f"⚠️ Komut işleyici hatası: {e}")
            # Geçici komut işleyici
            class TempCommandHandler:
                def process_command(self, text):
                    return {'message': f"Komut işlendi: {text}"}
            
            self.command_handler = TempCommandHandler()
        
        # Varsayılan sensörleri ekle
        self.add_default_sensors()
        
        # Demo sensör verileri ekle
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
        ]
        
        for sensor_id, sensor_type, location in default_sensors:
            self.sensor_manager.add_sensor(sensor_id, sensor_type, location)
            print(f"  ✅ {location} - {sensor_type} sensörü eklendi")
    
    def add_demo_sensor_data(self):
        """Demo sensör verileri ekle"""
        from datetime import datetime, timedelta
        import random
        
        now = datetime.now()
        
        for sensor_id in self.sensor_manager.sensors.keys():
            sensor_info = self.sensor_manager.sensors[sensor_id]
            sensor_type = sensor_info.get('type', 'unknown')
            
            for i in range(24):
                timestamp = now - timedelta(hours=i)
                
                if sensor_type == 'light':
                    value = random.randint(0, 100)
                    unit = 'lux'
                elif sensor_type == 'temperature':
                    value = random.uniform(18.0, 25.0)
                    unit = '°C'
                elif sensor_type == 'humidity':
                    value = random.uniform(40.0, 70.0)
                    unit = '%'
                elif sensor_type == 'motion':
                    value = random.choice([0, 1])
                    unit = 'binary'
                else:
                    value = random.randint(0, 1)
                    unit = 'state'
                
                # Sensör verisini logla
                try:
                    from sensors.sensor_manager import SensorData
                    sensor_data = SensorData(
                        timestamp=timestamp,
                        sensor_id=sensor_id,
                        sensor_type=sensor_type,
                        value=value,
                        unit=unit
                    )
                    self.sensor_manager.log_data(sensor_data)
                except:
                    pass
        
        print("  📊 Demo sensör verileri eklendi")
    
    def clean_text_for_speech(self, text):
        """Metni konuşma için optimize et"""
        text = " ".join(text.split())
        text = re.sub(r'\s+([,.!?;:])', r'\1', text)
        text = re.sub(r'([,.!?;:])\s*([,.!?;:])', r'\1 \2', text)
        return text.strip()
    
    def speak(self, text, **kwargs):
        """Metni TTS engine ile sese çevir ve konuş"""
        print(f"🤖 Asistan: {text}")
        
        if not text or not text.strip():
            return
        
        try:
            # TTS engine kullan
            if hasattr(self, 'tts_engine') and self.tts_engine:
                # Metni temizle
                clean_text = self.clean_text_for_speech(text)
                
                # Çok uzun metinleri parçala
                if len(clean_text) > 300:
                    chunks = self._split_text_for_speech(clean_text)
                    for chunk in chunks:
                        if chunk.strip():
                            success = self.tts_engine.speak(chunk, **kwargs)
                            if not success:
                                print(f"[SES ÇALINAMADI - Chunk: {chunk[:50]}...]")
                                break
                            time.sleep(0.1)
                    return
                else:
                    # Konuş
                    success = self.tts_engine.speak(clean_text, **kwargs)
                    
                    if not success:
                        print(f"[SES ÇALINAMADI - Metin: {text}]")
                        self._fallback_speak(clean_text)
            else:
                print("[UYARI] TTS Engine bulunamadı, fallback kullanılıyor.")
                self._fallback_speak(text)
                    
        except Exception as e:
            print(f"Ses oynatma hatası: {e}")
            print(f"[SES ÇALINAMADI - Metin: {text}]")
            self._fallback_speak(text)
    
    def _split_text_for_speech(self, text: str, max_length: int = 200) -> list:
        """Metni konuşma için parçalara böl"""
        sentences = re.split(r'([.!?]\s+)', text)
        chunks = []
        current_chunk = ""
        
        for i in range(0, len(sentences), 2):
            sentence = sentences[i]
            punctuation = sentences[i+1] if i+1 < len(sentences) else ""
            
            combined = sentence + punctuation
            
            if len(current_chunk) + len(combined) <= max_length:
                current_chunk += combined
            else:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                current_chunk = combined
        
        if current_chunk:
            chunks.append(current_chunk.strip())
        
        return chunks
    
    def _fallback_speak(self, text):
        """Fallback Google TTS"""
        try:
            from gtts import gTTS
            import pygame
            
            clean_text = self.clean_text_for_speech(text)
            
            tts = gTTS(text=clean_text, lang='tr', slow=False, tld='com')
            
            with tempfile.NamedTemporaryFile(delete=False, suffix='.mp3') as f:
                tmp_path = f.name
                tts.save(tmp_path)
            
            pygame.mixer.init()
            pygame.mixer.music.set_volume(0.7)
            pygame.mixer.music.load(tmp_path)
            pygame.mixer.music.play()
            
            while pygame.mixer.music.get_busy():
                time.sleep(0.1)
            
            try:
                os.unlink(tmp_path)
            except:
                pass
            
            print("✅ Fallback TTS başarılı")
            
        except Exception as e:
            print(f"Fallback TTS hatası: {e}")
            print(f"[SES ÇALINAMADI] {text}")
    
    def listen(self):
        """Mikrofon'dan sesli komutu dinle"""
        with sr.Microphone() as source:
            print("🎤 Dinliyorum... (konuşabilirsiniz)")
            self.recognizer.adjust_for_ambient_noise(source, duration=1)
            try:
                audio = self.recognizer.listen(source, timeout=5, phrase_time_limit=10)
                print("🔊 Ses kaydedildi, işleniyor...")
                text = self.recognizer.recognize_google(audio, language='tr-TR')
                print(f"👤 {self.user_name}: {text}")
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
        """Web'de arama yap"""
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
        """Şu anki zamanı döndür"""
        now = datetime.now()
        hour = now.hour
        minute = now.minute
        
        hour_names = {
            1: "bir", 2: "iki", 3: "üç", 4: "dört", 5: "beş",
            6: "altı", 7: "yedi", 8: "sekiz", 9: "dokuz", 10: "on",
            11: "on bir", 12: "on iki", 13: "on üç", 14: "on dört",
            15: "on beş", 16: "on altı", 17: "on yedi", 18: "on sekiz",
            19: "on dokuz", 20: "yirmi", 21: "yirmi bir", 22: "yirmi iki",
            23: "yirmi üç", 0: "sıfır"
        }
        
        hour_str = hour_names.get(hour, str(hour))
        
        if minute == 0:
            return f"Saat {hour_str}."
        else:
            return f"Saat {hour_str} {minute}."
    
    def get_current_date(self):
        """Şu anki tarihi döndür"""
        now = datetime.now()
        
        months_tr = {
            1: "Ocak", 2: "Şubat", 3: "Mart", 4: "Nisan",
            5: "Mayıs", 6: "Haziran", 7: "Temmuz", 8: "Ağustos",
            9: "Eylül", 10: "Ekim", 11: "Kasım", 12: "Aralık"
        }
        
        day = now.day
        month = months_tr.get(now.month, now.month)
        year = now.year
        
        return f"Bugün {day} {month} {year}"
    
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
        
        # Çıkış komutları
        if any(word in user_lower for word in ['çıkış', 'kapat', 'bitir', 'görüşürüz', 'hoşça kal', 'dur']):
            return "ÇIKIS"
        
        # Yardım komutu
        elif any(word in user_lower for word in ['yardım', 'ne yapabilirsin', 'komutlar', 'help']):
            return self.get_help_message()
        
        # Sensör durum sorguları
        elif any(keyword in user_lower for keyword in ['sensör', 'sıcaklık', 'nem', 'hareket', 'ışık seviyesi', 'durum']):
            try:
                result = self.command_handler.process_command(user_input)
                return result.get('message', 'Sensör verileri alınamadı.')
            except Exception as e:
                return f"Sensör komutu işlenirken hata: {str(e)[:50]}"
        
        # Işık kontrolü
        elif any(keyword in user_lower for keyword in ['ışık aç', 'ışık kapat', 'lamba aç', 'lamba kapat', 'ışıkları aç', 'ışıkları kapat']):
            try:
                result = self.command_handler.process_command(user_input)
                return result.get('message', 'Işık kontrol edilemedi.')
            except Exception as e:
                return f"Işık komutu işlenirken hata: {str(e)[:50]}"
        
        # Geçmiş veri sorgusu
        elif 'son' in user_lower and ('saat' in user_lower or 'dakika' in user_lower):
            try:
                result = self.command_handler.process_command(user_input)
                return result.get('message', 'Geçmiş veriler getirilemedi.')
            except Exception as e:
                return f"Geçmiş veri komutu işlenirken hata: {str(e)[:50]}"
        
        return None
    
    def get_help_message(self):
        """Yardım mesajını döndür"""
        return """Size şu konularda yardımcı olabilirim:

🏠 Akıllı Ev Kontrolü:
• Işıkları aç/kapat
• Sıcaklık kaç?
• Hareket var mı?
• Son 2 saatlik verileri göster

🌤️ Hava Durumu:
• İstanbul'da hava durumu
• Ankara için hava nasıl?

⏰ Zaman ve Tarih:
• Saat kaç?
• Bugün tarih ne?

🔍 Genel Sohbet:
• Herhangi bir konuda sohbet edebilirim
• Sorularınızı yanıtlayabilirim"""
    
    def chat_with_gemini(self, user_input):
        """Gemini API ile sohbet et"""
        try:
            user_lower = user_input.lower()
            
            # Önce akıllı ev komutunu dene
            smart_home_response = self.handle_smart_home_command(user_input)
            if smart_home_response:
                if smart_home_response == "ÇIKIS":
                    return smart_home_response
                return smart_home_response
            
            # Hava durumu sorgusu
            if any(keyword in user_lower for keyword in ['hava durumu', 'hava nasıl', 'hava', 'sıcaklık']):
                city = "Istanbul"
                cities = ['istanbul', 'ankara', 'izmir', 'antalya', 'bursa', 'adana', 'çorum', 'çankırı', 'konya', 'gaziantep']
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
                return self.get_current_time()
            
            # Tarih sorgusu
            if any(keyword in user_lower for keyword in ['tarih', 'bugün', 'hangi gün', 'hangi tarih']):
                return self.get_current_date()
            
            # Gemini ile sohbet
            prompt = f"""Kullanıcı: "{user_input}"

KISA CEVAP: Maksimum 2-3 cümle ile kısa, öz, doğru ve anlaşılır Türkçe cevap ver. Gereksiz detay veya açıklama ekleme. Direkt soruya cevap ver."""
            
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
        print("👁️  Sensör izleme başlatıldı...")
        
        while self.monitoring_active:
            try:
                time.sleep(30)
                
                try:
                    sensor_status = self.sensor_manager.get_current_status()
                    
                    for sensor_id, data in sensor_status.items():
                        sensor_info = self.sensor_manager.sensors.get(sensor_id, {})
                        
                        if sensor_info.get('type') == 'temperature' and data.get('value', 0) > 30:
                            warning = f"⚠️ Uyarı: {sensor_id} sıcaklığı {data.get('value', 0)}°C'ye ulaştı!"
                            print(warning)
                        
                        if sensor_info.get('type') == 'motion' and data.get('value', 0) > 0:
                            print(f"👣 Hareket algılandı: {sensor_id}")
                            
                except Exception as e:
                    print(f"Sensör kontrol hatası: {e}")
                        
            except Exception as e:
                print(f"Sensör izleme hatası: {e}")
    
    def show_sensor_dashboard(self):
        """Sensör durumlarını göster"""
        print("\n" + "="*60)
        print("🏠 AKILLI EV DURUM PANELİ")
        print("="*60)
        
        try:
            sensor_status = self.sensor_manager.get_current_status()
            
            if not sensor_status:
                print("Henüz sensör verisi yok")
            else:
                for sensor_id, data in sensor_status.items():
                    sensor_info = self.sensor_manager.sensors.get(sensor_id, {})
                    location = sensor_info.get('location', 'Bilinmeyen')
                    sensor_type = sensor_info.get('type', 'Bilinmeyen')
                    
                    icon = "📊"
                    if sensor_type == 'light': icon = "💡"
                    elif sensor_type == 'temperature': icon = "🌡️"
                    elif sensor_type == 'humidity': icon = "💧"
                    elif sensor_type == 'motion': icon = "👣"
                    elif sensor_type == 'energy': icon = "⚡"
                    elif sensor_type == 'security': icon = "🔒"
                    
                    value = data.get('value', 'N/A')
                    unit = data.get('unit', '')
                    
                    print(f"{icon} {location:15} ({sensor_type:12}): {value:6} {unit}")
        except Exception as e:
            print(f"Sensör paneli hatası: {e}")
        
        print("="*60)
        print("🎤 **Sesli Komutlar:**")
        print("  • 'ışıkları aç/kapat'")
        print("  • 'sıcaklık kaç'")
        print("  • 'hareket var mı'")
        print("  • 'son 2 saat'")
        print("  • 'hava durumu'")
        print("  • 'saat kaç'")
        print("  • 'yardım'")
        print("  • 'dur' veya 'çıkış'")
        print("="*60 + "\n")
    
    def run(self):
        """Ana döngüyü çalıştır"""
        self.speak(f"Merhaba {self.user_name}! Akıllı ev sesli asistanı hazır.")
        
        self.show_sensor_dashboard()
        
        while True:
            try:
                user_input = self.listen()
                
                if user_input is None:
                    continue
                
                if any(word in user_input.lower() for word in ['çıkış', 'kapat', 'bitir', 'görüşürüz', 'hoşça kal', 'dur']):
                    self.speak(f"Görüşmek üzere {self.user_name}!")
                    self.monitoring_active = False
                    break
                
                if any(word in user_input.lower() for word in ['panel', 'durum', 'sensör durumu', 'ev durumu', 'dashboard']):
                    self.show_sensor_dashboard()
                    continue
                
                if any(word in user_input.lower() for word in ['yardım', 'help', 'ne yapabilirsin', 'komutlar']):
                    self.speak(self.get_help_message())
                    continue
                
                response = self.chat_with_gemini(user_input)
                
                if response == "ÇIKIS":
                    self.speak(f"Görüşmek üzere {self.user_name}!")
                    self.monitoring_active = False
                    break
                
                self.speak(response)
                
            except KeyboardInterrupt:
                self.speak("Program sonlandırılıyor. Görüşmek üzere!")
                self.monitoring_active = False
                break
            except Exception as e:
                print(f"Hata: {e}")
                self.speak("Bir hata oluştu, lütfen tekrar deneyin.")
        
        self.cleanup()
    
    def cleanup(self):
        """Kaynakları temizle"""
        if hasattr(self, 'tts_engine'):
            try:
                self.tts_engine.cleanup()
            except:
                pass
        
        try:
            pygame.mixer.quit()
        except:
            pass
        
        print("\n🔌 Kaynaklar temizlendi.")
        print("👋 Program sonlandı.")


def main():
    """Program giriş noktası"""
    print("🚀 Akıllı Ev Sesli Asistanı Başlatılıyor...")
    print(f"🔑 Cartesia Key: {CARTESIA_API_KEY[:15]}...")
    print("🔧 Sensör sistemi kuruluyor...")
    
    logs_dir = Path(__file__).parent / "logs"
    logs_dir.mkdir(exist_ok=True)
    
    try:
        assistant = SmartHomeVoiceAssistant()
        assistant.run()
    except KeyboardInterrupt:
        print("\n👋 Program kullanıcı tarafından sonlandırıldı.")
    except Exception as e:
        print(f"❌ Kritik hata: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()