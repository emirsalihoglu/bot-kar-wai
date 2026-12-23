# Bot Kar-Wai

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![discord.py](https://img.shields.io/badge/discord.py-2.7-5865F2?logo=discord&logoColor=white)
![SQLite](https://img.shields.io/badge/SQLite-003B57?logo=sqlite&logoColor=white)

> Saiou'nun elçisi, asistanı ve tek kadrolu çalışanı.

Bot Kar-Wai, tek bir patrona bağlı çalışan Türkçe bir Discord asistanıdır. Sohbet eder, hatırlatır, anket açar, gerektiğinde sunucuda düzeni sağlar. Herkese kibardır; kuru esprilerini ise yalnızca Patron'a saklar.

Mesai saatleri yoktur: Saiou onu başlattığında çalışır, kapattığında itiraz etmez.

## Neler yapar?

- **Sohbet:** Etiketlendiğinde veya DM'den yazıldığında yapay zekâ ile cevap verir. Yalnızca Patron ile olan konuşmalarını hatırlar.
- **Hatırlatıcı:** `30dk`, `yarın 09:00`, `cuma 18:00` gibi günlük ifadelerden anlar. O sırada kapalıysa açılınca gecikmeli olarak iletir.
- **Anket:** Discord'un kendi anket sistemini kullanır.
- **Not defteri:** Patron'un izin verdiği kişilere özel notlar tutar.
- **Karşılama:** Yeni üyelere hoş geldin der, Patron'u günde bir kez selamlar.
- **Mesaj kaydı:** Silinen ve düzenlenen mesajları seçilen kanala yazar.
- **Moderasyon:** Mesaj temizler, susturur, atar. Silme ve atma işlemlerinden önce onay ister.

## Komutlar

### Herkes

| Komut | Ne yapar? |
|---|---|
| `/yardım` | Kullanabileceğiniz komutları gösterir |
| `/hatırlat` | Belirttiğiniz zamanda hatırlatır |
| `/hatırlatıcılarım` | Bekleyen hatırlatıcıları gösterir ve siler |
| `/anket` | Bulunduğunuz kanalda anket başlatır |
| `/not-ekle`, `/notlarım`, `/not-sil` | Not defteri (izin gerekir) |
| `/kimim` | Botun sizi nasıl tanıdığını gösterir |
| `/ping` | Botun gecikmesini gösterir |

### Yalnızca Patron

| Komut | Ne yapar? |
|---|---|
| `/brifing` | Günün hatırlatıcıları ve kuru bir espri |
| `/çağır` | Birini Patron adına çağırır |
| `/duyuru` | Önizleme ve onayla duyuru yayınlar |
| `/temizle` | Kanaldaki son mesajları siler |
| `/sustur`, `/susturma-kaldır` | Süreli susturma ve kaldırma |
| `/at` | Birini sunucudan atar |
| `/kanal-ayarla`, `/kanal-kapat` | Karşılama ve mesaj kaydı kanalları |
| `/izin-ver`, `/izin-al` | Not defteri izinleri |
| `/ayarlar` | Sunucudaki ayarları gösterir |
| `/unut` | Patron'un sohbet hafızasını siler |
| `/patron-testi` | Patron yetkisini doğrular |

## Kurulum

Python 3.12, bir Discord bot token'ı ve bir [Groq](https://console.groq.com) API anahtarı gerekir. Adımlar Windows içindir.

**1. Projeyi indirin ve bağımlılıkları kurun:**

```
git clone https://github.com/emirsalihoglu/bot-kar-wai.git
cd bot-kar-wai
python -m venv venv
venv\Scripts\python.exe -m pip install -r requirements.txt
```

**2. Ana klasörde `.env` dosyası oluşturun:**

```env
DISCORD_TOKEN=discord_bot_tokeniniz
GROQ_API_KEY=groq_anahtariniz
OWNER_ID=discord_kullanici_idniz
# İsteğe bağlı:
# GROQ_MODEL=openai/gpt-oss-120b
```

**3. Discord Developer Portal'da** *Bot* sayfasından **Server Members Intent** ve **Message Content Intent** seçeneklerini açın.

**4. Başlatın:** `start.bat` dosyasına çift tıklayın ya da:

```
venv\Scripts\python.exe main.py
```

Moderasyon komutları için botun ilgili sunucu izinlerine sahip olması ve rolünün, yöneteceği kişilerin rollerinin üstünde durması gerekir.

## Veriler ve gizlilik

- Hatırlatıcılar, notlar, ayarlar ve Patron'un sohbet hafızası yerel bir SQLite dosyasında (`data/bot.db`) tutulur.
- Bota yazılan sohbet mesajları, cevap üretilmesi için Groq'a gönderilir.
- Mesaj kaydı, bir kanal seçilmedikçe çalışmaz. Kayıt kanalını özel tutmanız önerilir.
- Veritabanı, günün ilk açılışında yedeklenir. Ek kopya için `backup.bat` kullanılabilir.
- `.env`, veritabanı ve log dosyaları repoya dahil değildir.

## Proje yapısı

```
main.py            Giriş noktası
bot/core.py        Bot, komut yükleme, hata yönetimi
bot/ai.py          Groq bağlantısı
bot/personality.py Botun karakteri
bot/database.py    SQLite işlemleri
bot/cogs/          Komutlar ve otomatik özellikler
```
