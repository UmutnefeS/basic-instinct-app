# product-price-monitor (Hermes skill'inden uyarlandi, MIT)
Amac: tek bir urun/ilan icin hedef fiyata dusunce uyarmak.
1. Tam urunu netlestir: adres, varyant, para birimi, vergili/vergisiz, kargo.
2. Once web_extract ile sayfayi bir kez cek ve fiyatin sayfa metninde nasil gectigini gor. Fiyati yakalayan bir regex yaz (ilk grup sayi: orn. "([\d.,]+)\s*TL"). Calismayan regex ile zamanlama yapma.
3. schedule_create(kind="price", url=..., regex=..., max_price=<hedef>, schedule="every:6h"). Is modelsiz calisir, hedef veya altinda ilk kez gorunce mesaj atar, ayni fiyati tekrar bildirmez.
Kurallar: bot-korumali/giris gerektiren sayfalar calismaz, durumu bilinmiyor de. Siklik en az 30 dk, tercihen 6 saat. Fiyati sen tahmin etme.
