# 🛍️ Zara Stock Checker Bot for Girlies (Telegram Mesajı + Bildirim Sesi)

Bu Python kodu ürünlerin stoklarını kontrol edip istediğiniz beden stoğa gelince size telegram mesajı ve bildirim sesi yollar.

---

## Özellikler

- Zara, Bershka ve Mango desteği (mağaza linkten bulunur)
- Arka planda (headless) Chrome ile kontrol
- İsteğe bağlı Telegram mesajı
- Bildirim sesi (Windows ve macOS; Linux'ta `ffplay` veya `mpg123` gerekir)
- Ürün başına beden ve ayarlanabilir bekleme süresi
- Beden stoğa girince bir kez haber verir; tükenip yeniden gelirse tekrar haber verir

---

## Gereklilikler

- Python 3.10+
- Google Chrome

---

## Nasıl Kullanılır?

### 1. Repository'i klonlayın veya zip olarak indirin

### 2. Gerekli paketleri indirin
`pip install -r requirements.txt` terminale yazarak indirebilirsiniz

### 3. Config dosyasına istediğiniz linkleri kurun
 ```json
{
    "urls": [
        {
            "store": "zara",
            "url": "https://www.zara.com/tr/tr/godeli-halter-yaka-kisa-elbise-p02858777.html?v1=459502627&v2=2420896",
            "sizes": ["XS"]
        },
        {
            "store": "bershka",
            "url": "https://www.bershka.com/tr/keten-halter-mini-elbise-c0p181385566.html?colorId=700",
            "sizes": ["36"]
        },
        {
            "store": "mango",
            "url": "https://shop.mango.com/tr/tr/p/kadin/aksesuarlar/canta/suni-deri-canta_17000000",
            "sizes": ["-"]
        }
    ],
    "sleep_min_seconds": 500,
    "sleep_max_seconds": 800
}
```
Her ürün için `sizes` alanını ayrı ayrı yazın. Kıyafet için `"XS"`, ayakkabı için `"36"` gibi değerler kullanabilirsiniz. Bedensiz ürünlerde `"-"` kullanın. Bekleme sürelerini çok kısaltmayın: sık istek, sitenin sizi engelleme ihtimalini artırır. Eski `sizes_to_check` alanı hala fallback olarak desteklenir ama yeni formatta gerekli değildir.

## 4. Botu çalıştırın!
`python main.py` yazmanız yeterli

## GUI
Basit bir arayüz ile çalıştırmak için:
`python gui.py`

Arayüz ürünleri ve bekleme süresini `config.json` dosyasından okur ve değişiklikleri oraya kaydeder. Telegram bilgilerini kaydetmez; her seferinde yazmamak için `.env` kullanın.

"Stok bilgisi okunamadı" mesajı ürünün tükendiği anlamına gelmez: sayfa açılmamış, site botu engellemiş veya sayfa yapısı değişmiş olabilir.

## Bilgisayarsız çalıştırma (GitHub Actions)
Bot, GitHub'ın sunucusunda yaklaşık 5 dakikada bir çalışır ve telefonunuza Telegram mesajı atar. Bilgisayarınızın açık olması gerekmez.

1. Projeyi kendi GitHub reponuza yükleyin.
2. Telegram botunu kurun (aşağıdaki 5. adım). Token'ı dosyalara yazmayın.
3. Repoda **Settings → Secrets and variables → Actions → New repository secret** ile `BOT_API` ve `CHAT_ID` ekleyin.
4. `config.json` içindeki örnekleri silip kendi ürününüzü yazın. Bunu telefondan, GitHub sitesinde de yapabilirsiniz.
5. **Actions → Stok kontrol → Run workflow** ile deneyin. Telefonunuza her ürünün durumunu yazan bir mesaj gelir.

Bilmeniz gerekenler:
- Mesajda "okunamadı" yazıyorsa site GitHub'ın sunucusunu engelliyor olabilir; o zaman botu ev internetinde çalıştırın. Bir ürün 3 kontrol üst üste okunamazsa bot sizi bir kez uyarır.
- Zamanlanmış çalışmalar gecikebilir; bekleme süresi ayarları burada kullanılmaz.
- Public repoda ücretsizdir ama ürün linkleriniz herkese görünür (token ve chat id görünmez). Private repoda aylık dakika sınırı vardır; `cron` satırını seyrekleştirin.
- GitHub, 60 gün değişiklik yapılmayan public repolarda zamanlamayı kapatır; Actions sayfasından yeniden açabilirsiniz.

## Desktop App Build
Önce derleme paketlerini kurun:
`pip install -r requirements-build.txt`

macOS'ta masaüstü uygulaması oluşturmak için:
`./build_desktop.sh`

Build tamamlanınca uygulama burada oluşur:
`dist/ZaraStockChecker.app`

Windows'ta `python -m PyInstaller --noconfirm ZaraStockChecker.spec` komutunu kullanın; uygulama `dist/ZaraStockChecker` klasöründe oluşur.

Masaüstü uygulaması `config.json` ve `.env` dosyalarını şu klasörde arar:
- macOS: `~/Library/Application Support/ZaraStockChecker`
- Windows: `%APPDATA%\ZaraStockChecker`

## Testler
`python -m unittest`

## 5. Opsiyonel: Telegram Mesaj Botu Kurulumu
+ Telegram'a girin -> BotFather'ı seçip /newbot komutunu kullanın.
+ Botunuza isim verin. İsim verdikten sonra HTTP API anahtarını (token) size yollayacak.
+ Yeni botunuza Telegram'dan bir mesaj yazın (yazmazsanız bot size mesaj atamaz).
+ Tarayıcıda `https://api.telegram.org/bot<TOKEN>/getUpdates` adresini açın; `"chat":{"id": ...}` içindeki sayı chat id'nizdir. Token'ı kimseyle paylaşmayın.
+ .env isimli bir dosya kurun ve bu iki variable'ı şu formatta yazın:
```env
BOT_API=your_telegram_bot_api_key
CHAT_ID=your_chat_id
``` 

+ İşte bu kadar ^_^

## Disclaimer!
Bu repository sadece eğitim ve eğlence amaçlı yapılmıştır. Asla ama asla herhangi bir kar amacı gütme amacı yoktur!
