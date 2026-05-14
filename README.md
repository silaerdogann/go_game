# GO OYUNU

İki oyunculu, sunucu-istemci mimarisine sahip Go tahta oyunu.

- **Programlama dili:** Python 3.8+
- **Arayüz kütüphanesi:** PyQt5 (Qt Designer `.ui` dosyaları ile tasarlandı)
- **Mimari:** TCP soket üzerinden, JSON tabanlı protokol
- **Sunucu:** Konsol uygulaması, AWS / herhangi bir Linux / Windows sunucuda çalışabilir
- **İstemci:** Grafik arayüzlü; sunucuya IP adresi ile bağlanır

---

## 1. Gereksinimler

- Python 3.8 veya üzeri
- PyQt5  (`pip install PyQt5`)

---

## 2. Kurulum

```bash
# Depo klasörüne gel
cd go_game

# Gerekli kütüphaneyi kur
pip install -r requirements.txt
```

---

## 3. Çalıştırma

### Yerel test (aynı bilgisayarda)

**Terminal 1  —  Sunucu**
```bash
python server.py
# veya farklı port:
python server.py 6000
```

**Terminal 2  —  1. Oyuncu**
```bash
python client.py
```
- Sunucu IP: `127.0.0.1`
- Port: `5555`
- Adınızı girin → **BAĞLAN**

**Terminal 3  —  2. Oyuncu**
```bash
python client.py
```
- Aynı IP/port, farklı isim → **BAĞLAN**

İkinci oyuncu bağlanınca oyun otomatik başlar.

### AWS üzerinde çalıştırma

1.  AWS EC2 örneği oluştur (Linux / Windows fark etmez)
2.  Python 3 kur:  `sudo apt install python3 python3-pip`
3.  Projeyi yükle ve `python3 server.py` ile başlat
4.  **Güvenlik grubunda 5555 portunu (TCP) aç**
5.  İstemci uygulamasında "SUNUCU IP" alanına EC2 örneğinin **public IPv4** adresini gir

---

## 4. Dosya Yapısı

```
go_game/
├── server.py              ← Konsol sunucusu (AWS'de çalıştırılır)
├── client.py              ← PyQt5 istemci uygulaması
├── go_logic.py            ← Go oyun mantığı (kurallar, yakalama, skor)
├── go_board.py            ← Tahta widget'ı (Qt Designer'da promoted widget)
├── requirements.txt       ← Python bağımlılıkları
├── start_server.bat       ← Windows için sunucu başlatma
├── start_client.bat       ← Windows için istemci başlatma
├── start_server.sh        ← Linux/Mac için sunucu başlatma
├── start_client.sh        ← Linux/Mac için istemci başlatma
└── ui/                    ← Qt Designer ile tasarlanan arayüz dosyaları
    ├── start_screen.ui    ← Bağlantı ekranı
    ├── waiting_screen.ui  ← Rakip bekleme ekranı
    ├── game_screen.ui     ← Oyun tahtası ve bilgi paneli
    └── end_screen.ui      ← Skor ve oyun sonu ekranı
```

---

## 5. Oyun Akışı

1.  **Başlangıç ekranı:** Sunucu IP, port, oyuncu adı ve tahta boyutu (9×9 / 13×13 / 19×19) seç
2.  **Bekleme ekranı:** Rakip bağlanana kadar
3.  **Oyun ekranı:**
    - Sıra sizdeyse tahtada **boş bir kavşağa tıklayın** (taş yerleştirir)
    - **"Pas Geç"** butonu ile sırayı geçebilirsiniz
    - **"Teslim Ol"** butonu ile oyundan çekilebilirsiniz
    - Sağ panelde yakalanan taşlar, hamle sayısı ve sohbet bulunur
    - **Hamle kısıtlamaları:** Sırası gelen oyuncu dışındaki istemci tahtaya hamle yapamaz; sunucu da bu hamleyi reddeder
4.  **Bitiş ekranı:** Skor tablosu ve "Tekrar Oyna" / "Çıkış" seçenekleri
    - "Tekrar Oyna" — uygulamayı kapatmadan yeni oyun başlatır

---

## 6. Go Kuralları (özet)

- **Amaç:** Tahtanın daha büyük bir bölgesini kontrol altına almak
- **Hamleler:** Boş bir kavşağa kendi renginden taş yerleştirme veya pas geçme
- **Yakalama:** Bir taş veya taş grubu, hiç boş kavşağa (özgürlüğüne) komşu kalmazsa tahtadan kaldırılır
- **Ko kuralı:** Önceki tahta durumuna anında geri dönecek hamle yasaktır
- **İntihar yasağı:** Yerleştirildiğinde kendi grubu hemen yakalanacak hamle yasaktır
- **Oyun sonu:** İki oyuncu da arka arkaya pas geçince oyun biter
- **Skor (Çin / alan puanlaması):** taşlar + bölge + yakalanan taşlar; beyaz oyuncuya 6.5 komi avantajı

---

## 7. Ağ Protokolü

Tüm mesajlar JSON formatındadır ve 4 byte big-endian uzunluk önekiyle gönderilir.

**İstemci → Sunucu:** `join`, `move`, `pass`, `resign`, `chat`, `play_again`
**Sunucu → İstemci:** `waiting`, `game_start`, `game_state`, `invalid_move`, `error`, `game_over`, `opponent_disconnected`, `opponent_play_again`, `chat`

---

## 8. Bilinen Sınırlamalar

- Skorlama Çin kurallarına göredir (alan puanlaması). Japon kurallarıyla küçük farklar olabilir.
- Ölü taş (dead stone) işaretleme aşaması (oyun sonunda manuel onay) yoktur — oyun çift pas ile bittiğinde puanlama otomatik yapılır.
- Aynı sunucuya 2'den fazla istemci bağlanırsa fazla istemciler eşleşene kadar bekler (oda sistemi).

Tüm temel Go kuralları (yakalama, Ko, intihar yasağı, pas, teslim) tam olarak uygulanmıştır.

---

## 9. Sorun Giderme

**"Could not find the Qt platform plugin 'windows'" hatası**
İstemci kendi içinde plugin yolunu otomatik ayarlar. Yine de sorun olursa:
```bash
pip uninstall PyQt5 PyQt5-Qt5 PyQt5-sip -y
pip install PyQt5
```

**"Bağlantı reddedildi"**
Sunucunun çalıştığından ve doğru port kullandığınızdan emin olun. AWS kullanıyorsanız güvenlik grubunda portun açık olduğunu kontrol edin.
