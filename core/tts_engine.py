#!/usr/bin/env python3
"""
TTS Engine Modülü - Cartesia için cızırdama düzeltmeli
"""

import os
import tempfile
import time
import threading
import queue
import numpy as np
from abc import ABC, abstractmethod
import logging
from typing import Optional

logger = logging.getLogger(__name__)

class AudioPlayer:
    """Optimize edilmiş audio player - cızırdama önleyici"""
    
    def __init__(self, sample_rate=24000, channels=1):
        import pygame
        import sounddevice as sd
        
        self.sample_rate = sample_rate
        self.channels = channels
        self.pygame = pygame
        self.sd = sd
        
        # Audio buffer için queue
        self.audio_queue = queue.Queue(maxsize=50)
        self.is_playing = False
        self.current_stream = None
        
        # Thread safety
        self.lock = threading.Lock()
        
        # Ses seviyesi (cızırdamayı azaltmak için)
        self.volume = 0.7
        
        logger.info(f"AudioPlayer başlatıldı: {sample_rate}Hz, {channels} channels")
    
    def _apply_audio_filter(self, audio_data: np.ndarray) -> np.ndarray:
        """Audio dataya cızırdama önleyici filter uygula"""
        try:
            # Normalize et (clipping'i önle)
            max_val = np.max(np.abs(audio_data))
            if max_val > 0:
                audio_data = audio_data / max_val * self.volume
            
            # Fade in/out ekle (pop sesini önler)
            fade_samples = min(100, len(audio_data) // 10)
            if fade_samples > 0:
                # Fade in
                fade_in = np.linspace(0, 1, fade_samples)
                audio_data[:fade_samples] *= fade_in
                
                # Fade out
                fade_out = np.linspace(1, 0, fade_samples)
                audio_data[-fade_samples:] *= fade_out
            
            return audio_data
            
        except Exception as e:
            logger.warning(f"Audio filter hatası: {e}")
            return audio_data
    
    def _audio_callback(self, outdata, frames, time_info, status):
        """Ses çalma callback'i - optimize edilmiş"""
        if status:
            logger.debug(f"Audio callback status: {status}")
        
        try:
            # Kuyruktan data al
            data = self.audio_queue.get_nowait()
            
            # Buffer boyutunu kontrol et
            if len(data) < frames:
                padding = np.zeros((frames - len(data), self.channels), dtype=np.float32)
                data = np.concatenate([data, padding])
            
            outdata[:] = data[:frames]
            
        except queue.Empty:
            # Kuyruk boşsa sıfır gönder
            outdata.fill(0)
    
    def play_audio_stream(self, audio_generator, speed=1.0):
        """Audio stream'i çal"""
        with self.lock:
            try:
                # Önceki stream'i temizle
                self.stop()
                
                # Kuyruğu temizle
                while not self.audio_queue.empty():
                    try:
                        self.audio_queue.get_nowait()
                    except queue.Empty:
                        break
                
                # Yeni stream oluştur
                self.current_stream = self.sd.OutputStream(
                    samplerate=int(self.sample_rate * speed),
                    channels=self.channels,
                    dtype=np.float32,
                    callback=self._audio_callback,
                    blocksize=2048,  # Daha büyük buffer
                    latency='high',   # Daha az cızırdama
                    device=None
                )
                
                self.current_stream.start()
                self.is_playing = True
                
                # Audio dataları işle ve kuyruğa ekle
                for audio_chunk in audio_generator:
                    if audio_chunk is not None:
                        # Audio chunk'u işle
                        audio_data = np.frombuffer(audio_chunk, dtype=np.float32)
                        audio_data = self._apply_audio_filter(audio_data)
                        audio_data = audio_data.reshape(-1, self.channels)
                        
                        # Kuyruğa ekle
                        try:
                            self.audio_queue.put_nowait(audio_data)
                        except queue.Full:
                            time.sleep(0.01)
                            self.audio_queue.put_nowait(audio_data)
                
                # Tüm dataların işlenmesini bekle
                max_wait_time = 5.0
                start_time = time.time()
                
                while not self.audio_queue.empty():
                    if time.time() - start_time > max_wait_time:
                        logger.warning("Audio queue timeout")
                        break
                    time.sleep(0.05)
                
                # Ekstra buffer süresi
                time.sleep(0.3)
                
                return True
                
            except Exception as e:
                logger.error(f"Audio play error: {e}")
                self.stop()
                return False
    
    def play_wav_file(self, wav_data: bytes):
        """WAV dosyasını çal"""
        try:
            # Pygame ile çal (daha basit, daha az cızırdama)
            self.pygame.mixer.init(frequency=self.sample_rate, size=-16, channels=self.channels)
            self.pygame.mixer.music.set_volume(self.volume)
            
            # Geçici dosyaya kaydet
            with tempfile.NamedTemporaryFile(delete=False, suffix='.wav') as f:
                tmp_path = f.name
                f.write(wav_data)
            
            # Çal
            self.pygame.mixer.music.load(tmp_path)
            self.pygame.mixer.music.play()
            
            # Bitene kadar bekle
            while self.pygame.mixer.music.get_busy():
                time.sleep(0.1)
            
            # Temizle
            try:
                os.unlink(tmp_path)
            except:
                pass
            
            return True
            
        except Exception as e:
            logger.error(f"WAV play error: {e}")
            return False
    
    def stop(self):
        """Sesi durdur"""
        try:
            if self.current_stream:
                self.current_stream.stop()
                self.current_stream.close()
                self.current_stream = None
            
            self.pygame.mixer.music.stop()
            self.is_playing = False
            
            # Kuyruğu temizle
            while not self.audio_queue.empty():
                try:
                    self.audio_queue.get_nowait()
                except queue.Empty:
                    break
                    
        except Exception as e:
            logger.error(f"Stop error: {e}")
    
    def set_volume(self, volume: float):
        """Ses seviyesini ayarla (0.0 - 1.0)"""
        self.volume = max(0.0, min(1.0, volume))
    
    def cleanup(self):
        """Kaynakları temizle"""
        self.stop()


class CartesiaEngine:
    """Cartesia TTS Engine - Cızırdama Düzeltmeli"""
    
    def __init__(self, api_key: str, model_id: str = "sonic", voice_id: Optional[str] = None):
        try:
            import cartesia
            
            self.cartesia = cartesia
            self.client = cartesia.Cartesia(api_key=api_key)
            self.model_id = model_id
            
            # Ses ID - Türkçe için optimize
            if voice_id:
                self.voice_id = voice_id
            else:
                # Türkçe sesleri ara
                self.voice_id = self._find_turkish_voice() or "8a01e2a2-bc23-40e6-9814-8c63e2e0ce5a"
            
            # Audio player
            self.audio_player = AudioPlayer(sample_rate=24000, channels=1)
            
            # Cache için
            self.text_cache = {}
            self.cache_size = 10
            
            logger.info(f"CartesiaEngine başlatıldı: model={model_id}, voice={self.voice_id}")
            
        except ImportError as e:
            logger.error(f"Cartesia import error: {e}")
            raise
        except Exception as e:
            logger.error(f"Cartesia init error: {e}")
            raise
    
    def _find_turkish_voice(self) -> Optional[str]:
        """Türkçe ses bul"""
        try:
            voices = self.client.voices.list()
            
            # Türkçe ses ara
            for voice in voices:
                voice_lower = voice.name.lower()
                if any(lang in voice_lower for lang in ['turkish', 'türkçe', 'turkey', 'türkiye', 'tr']):
                    logger.info(f"Türkçe ses bulundu: {voice.name}")
                    return voice.id
            
            # Türkçe bulunamazsa ilk ses
            if voices:
                logger.info(f"Varsayılan ses kullanılıyor: {voices[0].name}")
                return voices[0].id
            
            return None
            
        except Exception as e:
            logger.warning(f"Voice search error: {e}")
            return None
    
    def _split_text(self, text: str, max_length: int = 150) -> list:
        """Metni konuşma için parçalara böl"""
        import re
        
        # Cümlelere böl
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
    
    def _generate_speech_chunk(self, text: str, use_cache: bool = True) -> bytes:
        """Tek chunk için ses oluştur"""
        try:
            # Cache kontrolü
            cache_key = f"{self.model_id}_{self.voice_id}_{text}"
            if use_cache and cache_key in self.text_cache:
                logger.debug(f"Cache hit: {text[:50]}...")
                return self.text_cache[cache_key]
            
            # Cartesia'dan ses oluştur
            logger.debug(f"Generating speech for: {text[:50]}...")
            
            audio_data = self.client.tts.sync(
                model_id=self.model_id,
                voice_id=self.voice_id,
                transcript=text,
                output_format={
                    "container": "wav",  # WAV formatı daha stabil
                    "sample_rate": 24000
                },
                voice_settings={
                    "speed": 1.0,
                    "similarity_boost": 0.8,
                    "stability": 0.8
                }
            )
            
            # Cache'e ekle
            if use_cache:
                self.text_cache[cache_key] = audio_data
                
                # Cache boyutunu kontrol et
                if len(self.text_cache) > self.cache_size:
                    # En eski entry'yi sil
                    first_key = next(iter(self.text_cache))
                    del self.text_cache[first_key]
            
            return audio_data
            
        except Exception as e:
            logger.error(f"Speech generation error: {e}")
            raise
    
    def speak(self, text: str, **kwargs) -> bool:
        """Metni konuş - Ana metod"""
        if not text or not text.strip():
            return False
        
        try:
            # Metni temizle
            import re
            clean_text = " ".join(text.split())
            clean_text = re.sub(r'\s+([,.!?;:])', r'\1', clean_text)
            clean_text = re.sub(r'([,.!?;:])\s*([,.!?;:])', r'\1 \2', clean_text)
            clean_text = clean_text.strip()
            
            # Çok uzun metinleri parçala
            if len(clean_text) > 200:
                chunks = self._split_text(clean_text, max_length=150)
                logger.info(f"Splitting text into {len(chunks)} chunks")
                
                for i, chunk in enumerate(chunks):
                    if chunk.strip():
                        logger.debug(f"Processing chunk {i+1}/{len(chunks)}: {chunk[:50]}...")
                        
                        # Her chunk için ses oluştur ve çal
                        success = self._speak_chunk(chunk, **kwargs)
                        
                        if not success:
                            logger.error(f"Chunk {i+1} failed")
                            return False
                        
                        # Chunk'lar arası kısa bekleme (cızırdamayı önler)
                        if i < len(chunks) - 1:
                            time.sleep(0.15)
                
                return True
            else:
                return self._speak_chunk(clean_text, **kwargs)
                
        except Exception as e:
            logger.error(f"Speak error: {e}")
            return False
    
    def _speak_chunk(self, text: str, **kwargs) -> bool:
        """Tek chunk'u konuş"""
        try:
            # Ses oluştur
            wav_data = self._generate_speech_chunk(text)
            
            # Audio player ile çal
            success = self.audio_player.play_wav_file(wav_data)
            
            if not success:
                logger.warning("WAV play failed, trying alternative method...")
                # Alternatif yöntem deneyelim
                return self._speak_chunk_alternative(text)
            
            return success
            
        except Exception as e:
            logger.error(f"Chunk speak error: {e}")
            return False
    
    def _speak_chunk_alternative(self, text: str) -> bool:
        """Alternatif konuşma yöntemi"""
        try:
            # Async stream deneyelim
            import asyncio
            
            async def stream_audio():
                stream = self.client.tts.stream(
                    model_id=self.model_id,
                    voice_id=self.voice_id,
                    transcript=text,
                    output_format={
                        "container": "raw",
                        "encoding": "pcm_f32le",
                        "sample_rate": 24000
                    },
                    voice_settings={
                        "speed": 1.0,
                        "similarity_boost": 0.8
                    }
                )
                
                audio_chunks = []
                async for chunk in stream:
                    if chunk:
                        audio_chunks.append(chunk)
                
                return audio_chunks
            
            # Async stream'i al
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            audio_chunks = loop.run_until_complete(stream_audio())
            loop.close()
            
            # Audio player ile çal
            if audio_chunks:
                return self.audio_player.play_audio_stream(audio_chunks)
            else:
                return False
                
        except Exception as e:
            logger.error(f"Alternative speak error: {e}")
            return False
    
    def cleanup(self):
        """Kaynakları temizle"""
        try:
            self.audio_player.cleanup()
            self.text_cache.clear()
        except:
            pass


class GTTSEngine:
    """Google TTS Engine - Fallback için"""
    
    def __init__(self, tld='com', slow=False, volume=0.7):
        from gtts import gTTS
        import pygame
        
        self.gTTS = gTTS
        self.pygame = pygame
        pygame.mixer.init()
        pygame.mixer.music.set_volume(volume)
        
        self.tld = tld
        self.slow = slow
        self.volume = volume
        
        logger.info("GTTSEngine başlatıldı")
    
    def speak(self, text: str, **kwargs) -> bool:
        """Google TTS ile konuş"""
        try:
            import re
            clean_text = " ".join(text.split())
            clean_text = re.sub(r'\s+([,.!?;:])', r'\1', clean_text)
            clean_text = re.sub(r'([,.!?;:])\s*([,.!?;:])', r'\1 \2', clean_text)
            clean_text = clean_text.strip()
            
            # Uzun metinleri parçala
            if len(clean_text) > 300:
                sentences = re.split(r'([.!?]\s+)', clean_text)
                chunks = []
                current_chunk = ""
                
                for i in range(0, len(sentences), 2):
                    sentence = sentences[i]
                    punctuation = sentences[i+1] if i+1 < len(sentences) else ""
                    
                    combined = sentence + punctuation
                    
                    if len(current_chunk) + len(combined) <= 200:
                        current_chunk += combined
                    else:
                        if current_chunk:
                            chunks.append(current_chunk.strip())
                        current_chunk = combined
                
                if current_chunk:
                    chunks.append(current_chunk.strip())
                
                for i, chunk in enumerate(chunks):
                    if chunk.strip():
                        # Her chunk'tan önce mixer'ı resetle
                        self.pygame.mixer.music.stop()
                        self.pygame.mixer.quit()
                        self.pygame.mixer.init()
                        self.pygame.mixer.music.set_volume(self.volume)
                        
                        if not self._speak_chunk(chunk, **kwargs):
                            return False
                        
                        if i < len(chunks) - 1:
                            time.sleep(0.1)
                
                return True
            else:
                return self._speak_chunk(clean_text, **kwargs)
                
        except Exception as e:
            logger.error(f"Google TTS error: {e}")
            return False
    
    def _speak_chunk(self, text: str, **kwargs) -> bool:
        """Tek chunk'u konuş"""
        try:
            tld = kwargs.get('tld', self.tld)
            slow = kwargs.get('slow', self.slow)
            
            with tempfile.NamedTemporaryFile(delete=False, suffix='.mp3') as f:
                tmp_path = f.name
                
                tts = self.gTTS(text=text, lang='tr', slow=slow, tld=tld)
                tts.save(tmp_path)
            
            self.pygame.mixer.music.load(tmp_path)
            self.pygame.mixer.music.play()
            
            while self.pygame.mixer.music.get_busy():
                time.sleep(0.1)
            
            try:
                os.unlink(tmp_path)
            except:
                pass
            
            time.sleep(0.05)
            return True
            
        except Exception as e:
            logger.error(f"Chunk speak error: {e}")
            return False
    
    def cleanup(self):
        """Kaynakları temizle"""
        try:
            self.pygame.mixer.quit()
        except:
            pass


def create_tts_engine(engine_type: str, **kwargs):
    """
    TTS Engine oluştur
    """
    engine_type = engine_type.lower()
    
    try:
        if engine_type == "cartesia":
            api_key = kwargs.get('api_key')
            if not api_key:
                raise ValueError("Cartesia API key required")
            
            model_id = kwargs.get('model_id', "sonic")
            voice_id = kwargs.get('voice_id')
            
            return CartesiaEngine(
                api_key=api_key,
                model_id=model_id,
                voice_id=voice_id
            )
        
        else:  # gtts
            tld = kwargs.get('tld', 'com')
            slow = kwargs.get('slow', False)
            volume = kwargs.get('volume', 0.7)
            
            return GTTSEngine(tld=tld, slow=slow, volume=volume)
            
    except Exception as e:
        logger.error(f"Engine creation error: {e}")
        return GTTSEngine()