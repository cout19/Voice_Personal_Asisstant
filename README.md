# Sesli Kişisel Asistan (Cartesia API)

Bu proje, Google Gemini Pro API kullanarak çalışan Türkçe sesli kişisel asistan uygulamasıdır.

## Özellikler

- 🎤 **Sesli Giriş**: Mikrofon ile komut verebilirsiniz
- 🔊 **Sesli Çıkış**: Asistan cevaplarını sesli olarak verir
- 🌐 **İnternet Bağlantısı**: Web'de arama yapabilir ve güncel bilgiler verebilir
- 💬 **Doğal Konuşma**: Gemini Pro ile akıcı sohbet
- 🇹🇷 **Türkçe Dil Desteği**: Tam Türkçe dil desteği

## Kurulum

### 1. Gerekli Paketleri Yükleyin

```bash
pip install -r requirements.txt
```
sanal ortamı aktive et 
```bash
.venv\Scripts\activate
```

**Not**: Windows'ta PyAudio yüklemek için önce şunu çalıştırmanız gerekebilir:

```bash
pip install pipwin
pipwin install pyaudio
```

veya

```bash
pip install pipwin
pipwin install pyaudio
```

### 2. API Key Yapılandırması

`.env` dosyasında API key'iniz zaten mevcut. İsterseniz değiştirebilirsiniz.

## Kullanım

### Programı Başlatın

```bash
python main2.py
```

### Kullanım Örnekleri

- "Merhaba" - Asistanı selamlayın
- "Bugün hava nasıl?" - Hava durumu sorusu
- "Web'de Python hakkında ara" - Web araması
- "Saat kaç?" - Şu anki saati öğrenin
- "Bugün hangi gün?" - Bugünün tarihini öğrenin
- "Çıkış" veya "Kapat" - Programı sonlandırın

### Sesli Komut Verme

1. Program başladığında "Dinliyorum..." mesajı göreceksiniz
2. Mikrofona konuşun (maksimum 10 saniye)
3. Program sesinizi tanıyıp Gemini'ye gönderecek
4. Asistan cevabı sesli olarak verecek

## Gereksinimler

- Python 3.7+
- İnternet bağlantısı
- Çalışan bir mikrofon
- Hoparlör veya kulaklık

## Sorun Giderme

### Mikrofon Çalışmıyor

- Sistem mikrofon ayarlarınızı kontrol edin
- Farklı bir mikrofon deneyin
- PyAudio'nun doğru yüklendiğinden emin olun

### Ses Tanıma Çalışmıyor

- İnternet bağlantınızı kontrol edin (Google Speech Recognition kullanıyor)
- Ortam gürültüsünü azaltın
- Daha yüksek sesle konuşun

### API Hatası

- `.env` dosyasındaki API key'in doğru olduğundan emin olun
- İnternet bağlantınızı kontrol edin
- Gemini API limitlerinizi kontrol edin

## Lisans

Bu proje eğitim amaçlıdır.

