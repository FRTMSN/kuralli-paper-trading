# Varyant kaydı ve önceden kaydedilmiş eleme kriterleri

Kaynak: github.com/cemdenizexe/trade-bot-starter, "Doğrulama kontrol listesi" ve "Saha notları".
Bu dosya **doğrulama çalıştırılmadan önce** yazıldı ve commit edildi (2026-12-07). Commit tarihi kanıttır.
Aşağıdaki eşikler sonuç görüldükten sonra DEĞİŞTİRİLMEZ.

## 1. Veri bölümleri

| Bölüm | Swing (6A, 6B) — günlük | Gün içi (7A, 7B) — 1 dk IEX |
|---|---|---|
| Geliştirme (tümü) | 2010-01-04 … 2025-12-31 | 2019-01-02 … 2025-12-31 |
| Örneklem içi (IS) | 2010 … 2017 | 2019 … 2022 |
| Örneklem dışı (OOS) | 2018 … 2025 | 2023 … 2025 |
| Walk-forward | 4 yıl eğit → 1 yıl test, test yılları 2014 … 2025 (12 dilim) | 2 yıl eğit → 1 yıl test, test yılları 2021 … 2025 (5 dilim) |
| **Mühürlü test** | **2026-01-01 … 2026-11-30** | **2026-01-01 … 2026-11-30** |

Mühürlü veri geliştirme sırasında hiç kullanılmadı (eski backtest'ler 2025-12-31'de bitiyor). `backtest/veri_2026.py`
ile ayrı dosyalara indirilir ve `backtest/dogrulama.py --muhur` ile **bir kez** açılır. Başarısız olursa strateji
yeniden ayarlanmaz, kapatılır.

## 2. Eleme kriterleri (bir stratejinin açık kalması için HEPSİ)

Tüm R değerleri maliyet (config.yaml → maliyet: swing %0,05, gün içi %0,10 her yönde) düşülmüş hâliyle.
Her strateji ayrı değerlendirilir; swing stratejileri tek başına çalıştırılır (diğerinin pozisyon sayısı 0).

1. **Tüm dönem:** dondurulmuş (bugünkü config) ayarlarla, geliştirme döneminde beklenen R > 0.
2. **Walk-forward:** her dilimde eğitim yıllarında en yüksek ortalama R'yi veren grid noktası (en az 30 işlem) seçilir,
   sonraki yılda test edilir; tüm test dilimlerinin işlemleri birleştirildiğinde beklenen R > 0.
3. **Mühürlü test:** dondurulmuş ayarlarla 2026'da beklenen R > 0. (10'dan az işlem olursa "yetersiz örnek" yazılır,
   bu kriter karara katılmaz.)
4. **Plato:** aşağıdaki grid noktalarının en az %60'ında geliştirme dönemi beklenen R > 0.
5. **Kontrol (hiçbir şey tahmin edemeyen sinyal):** aynı strateji, yön/giriş kararı rastgele verilerek
   (swing: getirileri karıştırılmış sahte fiyatlar; gün içi: rastgele yön) 10 kez çalıştırılır. Gerçek stratejinin
   beklenen R'si 10 kontrolün hepsinden büyük olmalı.

**Zayıf işareti (kapatmaz, raporda gösterilir):** bootstrap %95 güven aralığının alt ucu ≤ 0; deflated Sharpe
olasılığı < %95; maliyet 2 katında beklenen R ≤ 0; en iyi işlem çıkarılınca beklenen R ≤ 0.

**Karar kuralı (kullanıcı, 2026-12-07):** kapıdan geçemeyen strateji config.yaml'da kapatılır; sermaye payı
geçen stratejilere dağıtılır. Yeni strateji eklenmez, geçen stratejinin ayarları değiştirilmez (walk-forward'ın
seçtiği ayarlar sadece rapor içindir).

## 3. Grid (parametre hassasiyeti + walk-forward), toplam 75 varyant

| Strateji | Parametre | Değerler (kalın = bugünkü) | Nokta |
|---|---|---|---|
| 6A RSI2 | giris_esik × cikis_sma × stop_atr_kat | 5/**10**/15 × 3/**5**/7 × 2/**3**/4 | 27 |
| 6B Donchian | giris_gun × cikis_gun × stop_atr_kat | 40/**55**/70 × 10/**20**/30 × 1,5/**2**/3 | 27 |
| 7A ORB | stop_atr_orani × min_rvol | 0,05/**0,10**/0,20/0,50 × **1,0**/1,5/2,0 | 12 |
| 7B SPY | esik × stop_orani | **0,0005**/0,001/0,002 × 0,0025/**0,005**/0,01 | 9 |

## 4. Deneme sayacı (çoklu test için)

Bu projede bugüne kadar sonucuna bakılmış her varyant. Deflated Sharpe hesabında N = bu sayı kullanılır.

| Tarih | Ne denendi | Varyant |
|---|---|---|
| 2026-11-30 | Swing temel (6A+6B, %50 pay) | 1 |
| 2026-11-30 | Swing %100 pay (swing100) | 1 |
| 2026-11-30 | Gün içi temel (7A+7B) | 1 |
| 2026-11-30 | Gün içi sıfır maliyet | 1 |
| 2026-11-30 | Birleşik (swing + gün içi) | 1 |
| 2026-12-07 | Doğrulama grid'i (yukarıdaki tablo) | 75 |
| | **Toplam** | **80** |

Kurallar literatürden alındı (Connors RSI2, Turtle/Donchian, Zarattini ORB, Gao vd. SPY gün içi momentum);
ayarlar bu verilerde optimize edilmedi.

## 5. Bilinen kısıtlar (önceden yazıldı)

- **Hayatta kalan yanlılığı:** evren bugünkü S&P 100. Geçmişte endeksten çıkan/batan hisseler yok. Ücretsiz
  tarihsel üyelik verisi olmadığı için düzeltilemiyor; raporda tahmini etkisiyle açıkça yazılır.
- Gün içi veri IEX (piyasanın bir kısmı); canlı sistem de IEX kullanıyor, tutarlı.
- Paper dolumları gerçek değildir: canlıdaki sinyal → dolum kayması `data/kayma.csv`'ye yazılır ve backtest
  varsayımıyla karşılaştırılır.
