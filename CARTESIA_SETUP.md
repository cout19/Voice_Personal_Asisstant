# Cartesia TTS Kurulum Kılavuzu

## Cartesia TTS Kullanımı

Bu projede Cartesia TTS engine'i kullanmak için aşağıdaki adımları izleyin.

## 1. API Key Alma

1. [Cartesia.ai](https://www.cartesia.ai) web sitesine gidin
2. Hesap oluşturun veya giriş yapın
3. Dashboard'dan API key'inizi alın

## 2. Environment Variable Ayarlama

API key'inizi `.env` dosyasına ekleyin:

```env
CARTESIA_API_KEY=your_cartesia_api_key_here
```

Veya ortam değişkeni olarak ayarlayın:

**Windows (PowerShell):**
```powershell
$env:CARTESIA_API_KEY="your_api_key_here"
```

**Linux/Mac:**
```bash
export CARTESIA_API_KEY="your_api_key_here"
```

## 3. TTS Engine Seçimi

Programı başlatmadan önce hangi TTS engine'i kullanmak istediğinizi belirtin:

### Option 1: Environment Variable ile

```env
TTS_ENGINE=cartesia
```

### Option 2: Kod İçinde Değiştirme

`voice_assistant.py` dosyasında:
```python
TTS_ENGINE_TYPE = os.getenv("TTS_ENGINE", "cartesia")  # Varsayılan
```

## 4. Paket Kurulumu

```bash
pip install cartesia pyaudio
```

## 5. Ses ve Model Ayarları

Cartesia'da farklı modeller ve sesler mevcut. `core/tts_engine.py` dosyasında ayarlayabilirsiniz:

```python
self.tts_engine = create_tts_engine(
    "cartesia",
    api_key=cartesia_api_key,
    model_id="sonic",  # veya "sonic-3"
    voice_id=None  # Varsayılan ses, veya spesifik voice ID
)
```

### Kullanılabilir Sesleri Listeleme

Kodda sesleri listelemek için:

```python
voices = assistant.tts_engine.list_voices()
for voice in voices:
    print(voice)
```

## 6. TTS Engine Karşılaştırması

| Engine | Kalite | Hız | İnternet | Türkçe Desteği |
|--------|--------|-----|----------|----------------|
| **Cartesia** | ⭐⭐⭐⭐⭐ | ⭐⭐⭐⭐⭐ | ✅ Gerekli | ⚠️ Sınırlı |
| **gTTS** | ⭐⭐⭐ | ⭐⭐⭐ | ✅ Gerekli | ✅ İyi |
| **pyttsx3** | ⭐⭐ | ⭐⭐⭐⭐ | ❌ Gerekmez | ⚠️ Sınırlı |

## 7. Sorun Giderme

### API Key Hatası
```
ValueError: Cartesia API key bulunamadı
```
**Çözüm:** `.env` dosyasına `CARTESIA_API_KEY` ekleyin veya environment variable olarak ayarlayın.

### Import Hatası
```
ImportError: Cartesia kütüphaneleri yüklü değil
```
**Çözüm:** `pip install cartesia pyaudio`

### Ses Oynatma Hatası
Eğer Cartesia çalışmıyorsa, otomatik olarak gTTS'e geri dönecektir.

## 8. Örnek Kullanım

```python
from core.tts_engine import create_tts_engine

# Cartesia TTS oluştur
tts = create_tts_engine(
    "cartesia",
    api_key="your_key",
    model_id="sonic",
    voice_id=None
)

# Konuş
tts.speak("Merhaba, bu bir test mesajıdır.")

# Temizle
tts.cleanup()
```

## Notlar

- Cartesia gerçek zamanlı, yüksek kaliteli ses üretir
- Türkçe desteği sınırlı olabilir, İngilizce daha iyi çalışır
- API kullanım limitleri olabilir (ücretsiz planlarda)
- İnternet bağlantısı gereklidir

