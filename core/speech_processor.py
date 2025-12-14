import speech_recognition as sr
import pyttsx3
from typing import Optional
import whisper
import tempfile
import os

class SpeechProcessor:
    def __init__(self):
        self.recognizer = sr.Recognizer()
        self.engine = pyttsx3.init()
        self.whisper_model = whisper.load_model("base")
        
    def listen(self, timeout: int = 5) -> Optional[str]:
        """Mikrofondan ses dinle"""
        with sr.Microphone() as source:
            print("Dinliyorum...")
            self.recognizer.adjust_for_ambient_noise(source)
            try:
                audio = self.recognizer.listen(source, timeout=timeout)
                text = self.recognizer.recognize_google(audio, language="tr-TR")
                return text.lower()
            except sr.UnknownValueError:
                return None
            except sr.RequestError:
                # Fallback: Whisper kullan
                return self._fallback_listen(source)
    
    def _fallback_listen(self, source) -> Optional[str]:
        """Whisper ile fallback ses tanıma"""
        try:
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                audio_data = source.stream.read(16000)
                f.write(audio_data)
                temp_path = f.name
            
            result = self.whisper_model.transcribe(temp_path, language="tr")
            os.unlink(temp_path)
            return result["text"].lower()
        except:
            return None
    
    def speak(self, text: str):
        """Metni sese çevir"""
        self.engine.say(text)
        self.engine.runAndWait()