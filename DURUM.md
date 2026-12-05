# DURUM — Kurallı Paper Trading Sistemi

## Şu an
- Aralık 2026 PROVA ayı: sistem GitHub Actions'ta gerçek paper emirlerle çalışıyor (ilk gün 2026-12-02).
- 2026-12-05: Telegram raporları sade dile çevrildi (trader/sade.py). Örnek mesaj Telegram'a gönderildi.
- ⚠️ ACİL HATA BULUNDU (2026-12-05), henüz DÜZELTİLMEDİ — kullanıcının onayı bekleniyor:
  Sabah işi hata verip yedek saatte tekrar çalışınca swing alımları İKİ KEZ verildi.
  Alpaca'da UPS 38 / WMT 22 / GILD 14 adet var; defterde 19 / 11 / 7.
- Sıradaki adım: çift emir hatasını düzelt + Alpaca'daki fazla hisseleri temizle (kullanıcı onayıyla).

## Kullanıcının kararları ve onayları
- 30k Alpaca paper hesap, sistem 10k sanal defterle hesaplar (config.yaml → sermaye)
- Public repo; tam sayı hisse; swing + gün içi ikisi de açık (config.yaml → bolumler)
- ORB pozisyon ≤ %6 (config.yaml → gun_ici.orb.pozisyon_max)
- Aralık prova; 3 Ocak 2027 sıfırlama; 4 Ocak 2027 asıl 1 aylık deneme (config.yaml → deneme)
- Canlı mod kilitli: yazılı onay + live_onayi: true olmadan açılmaz
- JARVIS tarzı kişisel ajan: "şimdilik bir şey yapma", ileride değerlendirilecek
- 2026-12-05: Telegram raporları "daha basit ve anlaşılır" olsun → sade.py

## Tamamlananlar
- 2026-11-30: kurallar, göstergeler, risk, backtest (rapor/backtest_raporu.html)
- 2026-12-01: canlı işler, defter, panel, kuru çalıştırma
- 2026-12-02: GitHub repo + Secrets + Pages, Telegram bot, emir tipi testi, zamanlama yedekli cron
- 2026-12-05: sade Telegram raporu (akşam + sabah) → trader/sade.py, tests/test_sade.py

## Açık işler / bekleyenler
- [ACİL] Çift emir hatası (bkz. Sorunlar) + Alpaca fazla hisse temizliği
- [ACİL] SPY 7B çıkış emri 4 Ara'da "expired" oldu, SPY short pozisyonu açık kaldı
- ORB stop-giriş emri fiyat tetiği geçmişse APIError ile tüm sabah işi çöküyor → atlanmalı
- 3 Ocak öncesi sıfırlama aracı (pozisyon kapat, defter sıfırla, universe yeniden dondur)
- Ay sonu değerlendirme scripti
- İleride: gecikme verisine göre VPS; Türkiye'den canlı aracı kurum/vergi araştırması

## Sorunlar ve çözümleri
- GitHub cron 1 saate kadar gecikiyor → erken + çoklu cron, iş Alpaca saatine göre bekliyor (3444d8c)
- Çift emir (2026-12-03/04): sabah işi hata verince durum.json kaydedilmiyor; yedek cron tetiklenmiş
  SHA'yı checkout ettiği için adım kilidini görmüyor ve emirleri tekrar veriyor. Çözüm bekliyor.

## Önemli dosyalar
- config.yaml: tüm parametreler (deneme ayı boyunca dondurulmuş)
- trader/isler.py: canlı işlerin akışı; trader/sade.py: Telegram metinleri; trader/rapor.py: panel
- data/: durum.json, ledger/islemler/equity/signals/olaylar.csv
- KURULUM.md, SORUN_GIDERME.md: kullanıcı rehberleri
- Panel: https://frtmsn.github.io/kuralli-paper-trading/
