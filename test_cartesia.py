#!/usr/bin/env python3
"""
Cartesia TTS Test Scripti
Bu script Cartesia TTS'in çalışıp çalışmadığını test eder.
"""

import os
import sys
from pathlib import Path

# Proje dizinini PATH'a ekle
sys.path.insert(0, str(Path(__file__).parent))

from dotenv import load_dotenv
from core.tts_engine import create_tts_engine

# .env dosyasını yükle
load_dotenv()

def test_cartesia_tts():
    """Cartesia TTS'i test et"""
    print("=" * 60)
    print("[TTS] Cartesia TTS Test Baslatiliyor...")
    print("=" * 60)
    
    # API key'i al (önce env'den, yoksa doğrudan)
    api_key = os.getenv("CARTESIA_API_KEY") or "sk_car_1mWBHWic2RTQGrgN2ekuir"
    
    if not api_key:
        print("[HATA] CARTESIA_API_KEY bulunamadi!")
        print("[BILGI] Lutfen .env dosyasina CARTESIA_API_KEY ekleyin.")
        return False
    
    print(f"[OK] API Key bulundu: {api_key[:10]}...")
    
    try:
        # Cartesia TTS engine oluştur
        print("\n[TTS] Cartesia TTS Engine olusturuluyor...")
        tts = create_tts_engine(
            "cartesia",
            api_key=api_key,
            model_id="sonic",  # "sonic" veya "sonic-3"
            voice_id=None  # Varsayılan ses
        )
        print("[OK] Cartesia TTS Engine basariyla olusturuldu!")
        
        # Test metinleri
        test_texts = [
            "Merhaba, bu bir test mesajidir.",
            "Cartesia TTS basariyla calisiyor!",
            "Ses kalitesi cok iyi gorunuyor."
        ]
        
        print("\n" + "=" * 60)
        print("[TEST] Test mesajlari oynatiliyor...")
        print("=" * 60)
        
        for i, text in enumerate(test_texts, 1):
            print(f"\n[{i}/{len(test_texts)}] Konusuluyor: '{text}'")
            success = tts.speak(text)
            
            if success:
                print(f"[OK] Basarili!")
            else:
                print(f"[HATA] Basarisiz!")
                return False
            
            # Kısa bekleme
            import time
            time.sleep(1)
        
        print("\n" + "=" * 60)
        print("[OK] TUM TESTLER BASARILI!")
        print("=" * 60)
        
        # Kaynakları temizle
        tts.cleanup()
        
        return True
        
    except ImportError as e:
        print(f"\n[HATA] Gerekli paketler yuklu degil!")
        print(f"   Detay: {e}")
        print("\n[BILGI] Lutfen sunu calistirin:")
        print("   pip install cartesia pyaudio")
        return False
        
    except ValueError as e:
        print(f"\n[HATA] API Key hatasi!")
        print(f"   Detay: {e}")
        return False
        
    except Exception as e:
        print(f"\n[HATA] {type(e).__name__}")
        print(f"   Detay: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_cartesia_tts()
    sys.exit(0 if success else 1)

