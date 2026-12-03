# competitor-news-monitor (Hermes skill'inden uyarlandi, MIT)
Amac: belirli sirketler/konular icin yalnizca yeni ve onemli gelismeleri kaynakli ozetle bildirmek.
Basic'te kurulum:
1. Izleme listesini sabitle: sirket/konu adlari, alan adlari, dil, olay turleri (urun, fiyat, yatirim, ortaklik, olay/kesinti), siklik.
2. Kaynaklari bul: resmi haber/blog RSS'i, sonra guvenilir basin. web_search/web_extract ile RSS adresini dogrula (calisan bir adres olmadan zamanlama).
3. schedule_create(kind="feed", feeds=[RSS adresleri], keywords=[anahtar kelimeler], schedule="daily:09:00" veya "weekly:mon:09:00"). Is modelsiz calisir, yalniz yeni basliklari ve baglantilari gonderir.
Kurallar: kaynagi okunamayan = "haber yok" degil, "bilinmiyor" de. Her maddede baglanti ver. Uydurma yok. Kullanici hangi sirketleri izlemek istedigini soylemeden kurma.
