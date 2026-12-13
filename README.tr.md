# GenLayer yağış karşılaştırması

Aynı gün için iki veri sağlayıcısı farklı sonuç verirse sözleşme ne yapmalı? İstanbul örneğinde 4 ve 7 Ocak 2024 günlerinde yalnızca bir kaynak 5 mm eşiğine ulaştı. Kütüphane her iki tahmini de saklıyor ve bu iki gün için `disagree` döndürüyor. Eşik örnek amaçlı seçildi.

[İki dilli grafik](evidence/report.html) yerelde tarayıcıda açılabilir. [Ham verilerin bağlantıları ve özetleri](evidence/sources.json) ile [beklenen sonuç](evidence/report.json) depoda yer alır.

### Çevrimdışı deneme

Python 3.12 ile proje klasöründe çalıştırın. Cüzdan, üyelik ve API anahtarı gerekmiyor.

```sh
python3 replay.py
python3 replay.py --threshold-cmm 700 --json
python3 -m unittest -q
```

İkinci komut örnek eşiği 7 mm yapar. Her birim 0,01 mm'dir. Kayıtlı örnekler değişmez. Açık arşivlerden güncel bir sorgu için `python3 replay.py --live --site ankara --start 2024-02-26` kullanılabilir.

### Sözleşme

[RainWeek.py](RainWeek.py) tek dosyadır. Kurucuda şehir anahtarı ve ilk UTC günü verilir. `observe()` iki kaynaktan birer haftalık veri alır. Doğrulayıcı, liderin sunduğu 14 sayının tamamını kendi aldığı verilerle karşılaştırır. Tek bir sayı farklıysa eşik kararı aynı kalsa bile sonucu reddeder. Saat dilimi, birimler, konum, tarih aralığı veya bir değer geçersizse hafta kaydedilmez. `report()` başarılı kayıttan sonra yedi günlük JSON döndürür.

Kaynaklar arasındaki fark ile doğrulayıcılar arasındaki fark ayrı değerlendirilir. Aynı iki veriyi gören doğrulayıcılar, kaynakların belirli bir günde ayrıştığı konusunda uzlaşabilir.

Sözleşme SDK ile yerel olarak sınandı. Canlı sorgular ayrıca Python üzerinden yapıldı. Zincire dağıtım, ödül veya ödeme işlemi yapılmadı. [Doğrulama adımları](VERIFICATION.md) ve [veri lisansları](README.md#data-credits-and-limits) İngilizce kılavuzda yer alıyor. Open-Meteo'nun ücretsiz hizmeti ticari olmayan kullanımlarla sınırlıdır.
