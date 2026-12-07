# DURUM — Kurallı Paper Trading Sistemi

## Şu an
- 2026-12-08: trade-bot-starter REVİZYONU TAMAMLANDI ve yüklendi. Doğrulama kapısının kararı: 4 stratejinin HİÇBİRİ
  geçemedi → config.yaml strateji_acik: hepsi false, bolumler.gun_ici: false. Sistem YENİ GİRİŞ YAPMIYOR; açık swing
  pozisyonları (GILD/UPS/WMT) kendi çıkış kuralı + stopuyla kapanır, sabah mutabakatı fazla adetleri temizler.
  Raporlar ESKİ düzende (günde 2). Cuma'ya (11 Ara) kadar bu hâliyle; Cuma değerlendirmesinde kullanıcı karar verir
  (ör. sadece 6B için kural istisnası ister mi — 6B yalnız kriter 5'te kaldı). Kural gereği geçemeyen yeniden ayarlanmaz.
- BEKLEYEN KARAR (kullanıcı: "yarın karar vereceğiz", 2026-12-08): seçenekler sunuldu →
  1) böyle kalsın (yeni giriş yok), 2) sadece 6B açılsın (önerilen; kullanıcı istisnası olarak kaydedilir, gün içi kapalı),
  3) hepsi açılsın (önerilmedi). Seçilince config.yaml → strateji_acik güncellenir, test + push.
- Aralık 2026 PROVA ayı: sistem GitHub Actions'ta gerçek paper emirlerle çalışıyor (ilk gün 2026-12-02).
- 2026-12-07: Pazartesi temizliği BAŞARISIZ oldu (4 hata türü), kök nedenler bulundu ve düzeltildi (299cdfe).
  Öğleden sonra işi elle başlatıldı (run 47890549423, yeni kodla): 15:50'de SPY (devreden) + ORB kapanacak.
- 8 Aralık sabahı beklenen: GILD/UPS/WMT fazla stoplar iptal + fazla hisseler satılır; GILD çıkış kuralı
  hâlâ geçerliyse açılışta piyasa emriyle satılır. Emirsiz simülasyonda gerçek Alpaca verisiyle doğrulandı.
- Sıradaki adım: 7 Ara akşam raporu + 8 Ara sabah özetini kontrol et (DÜZELTME satırları, MUTABAKAT kalmamalı).
- 11 Aralık Cuma: haftalık değerlendirme (kullanıcıyla).
- 2026-12-07 akşam: "trade-bot-starter doğrulama revizyonu" görevi geldi. README okundu, eşleştirme planı
  kullanıcıya sunuldu → 2026-12-07 ONAYLANDI ("Onaylıyorum, uygula"). Eşikler docs/varyant_kaydi.md (commit 12d444f,
  sonuçlardan ÖNCE). Mühürlü 2026 verisi data/cache/gunluk_2008_2026.pkl + dakika_2026/ (indirildi, bir kez açılır).
  Yapılanlar: backtest/dogrulama.py (+ dogrulama_rapor.py), bayat fiyat koruması, araclar/acil_durdur.py +
  ACİL DURDUR workflow, actions SHA sabit, .gitignore, requirements-backtest.txt, tests/test_guvenlik.py,
  sabah özeti gün içi kapalıyken de gider. SIRADA: geliştirme çalıştırması → mühür → karar → config → prova → commit.
## Kullanıcının kararları ve onayları
- 30k Alpaca paper hesap, sistem 10k sanal defterle hesaplar (config.yaml → sermaye)
- Public repo; tam sayı hisse; swing + gün içi ikisi de açık (config.yaml → bolumler)
- ORB pozisyon ≤ %6 (config.yaml → gun_ici.orb.pozisyon_max)
- Aralık prova; 3 Ocak 2027 sıfırlama; 4 Ocak 2027 asıl 1 aylık deneme (config.yaml → deneme)
- Canlı mod kilitli: yazılı onay + live_onayi: true olmadan açılmaz
- JARVIS tarzı kişisel ajan: "şimdilik bir şey yapma", ileride değerlendirilecek
- 2026-12-05: Telegram raporları "daha basit ve anlaşılır" olsun → sade.py
- 2026-12-05: Kullanıcı çift emir düzeltmesini onayladı; fazla GILD 7 adet + fazla stopların temizlenmesini istedi
  (UPS/WMT fazlası da aynı mantıkla temizlenir) → isler.mutabakat_duzelt
- 2026-12-05: 7B çıkışı MOC yerine 15:50 piyasa emri (Alpaca paper MOC'u kısmen/hiç doldurmadı)
- 2026-12-06: Kullanıcı sade raporları ONAYLADI ("başarılı, anlaşılır, böyle devam"). Çalışma biçimi:
  hata olunca ve kâr gelmeyince Telegram haber verir (⚠️ Dikkat + 📉 Performans uyarısı → trader/sade.py);
  kullanıcı Claude'a hata/performans analizi ve revizyon isteyecek. Her analizde: data/olaylar.csv,
  islemler.csv, equity.csv, GitHub Actions logları (gh run list/view) incelenir; bulgu ve çözüm "Sorunlar" bölümüne.
  NOT: Kural parametreleri (config.yaml) deneme ayında donuk — performans revizyonu kural değiştirecekse
  önce kullanıcıya sor; teknik hata düzeltmeleri serbest.
- 2026-12-07: Önerilen 2 ek güvenlik katmanı ERTELENDİ ("şimdilik yapma, düzelterek devam"):
  (4) her akşam yarının planını emirsiz Alpaca provası, (5) emir öncesi "adet defterle tutacak mı" kilidi.
  Kullanıcı istemeden kurma; hatalar tekrarlarsa yeniden hatırlat.
- 2026-12-07: "Cumaya (11 Aralık) kadar devam, değişiklik yapma." Sadece hata düzeltmesi serbest; kural/strateji
  değişikliği yok. Kaldıraç sorusu cevaplandı (gün içi testte kaldıraçsız −%56 → kaldıraç zararı büyütür);
  kaldıraçlı 1x/2x/4x backtest ÖNERİLDİ, kullanıcı istemedi — cuma değerlendirmesinde tekrar sorulabilir.

- 2026-12-07: Kullanıcı "cumaya kadar değişiklik yok" kararını BU REVİZYON İÇİN kaldırdı (kaynak: github.com/cemdenizexe/
  trade-bot-starter). DEĞİŞMEYECEKLER: Alpaca 30k + 10k sanal defter, Actions zamanlaması, Telegram akşam/sabah
  biçimi, panel, canlı kilit, 3 Ocak sıfırlama + 4 Ocak deneme. Yeni bilgiler AYRI rapora. Kapıdan geçemeyen
  strateji (beklenen R ≤ 0 veya örneklem dışında çöküş) config'de kapatılır, payı geçenlere dağıtılır.
  Yeni strateji EKLENMEZ. Güvenlik sorunu bulunursa önce kullanıcıya söylenir. Revize config 4 Ocak öncesi dondurulur.


## Tamamlananlar
- 2026-12-08: DOĞRULAMA KAPISI (rapor/dogrulama_raporu.html, backtest/dogrulama.py, eşikler docs/varyant_kaydi.md commit 12d444f/c2ab819
  sonuçlardan önce). Sonuçlar (maliyet düşülmüş beklenen R; tüm dönem / walk-forward OOS / mühürlü 2026; en büyük düşüş):
  6A RSI2: +0,028 / +0,040 / −0,007; düşüş −%19 → kontrolü yenemedi + 2026'da negatif → KAPALI
  6B Donchian: +0,625 / +1,253 / +2,55 (12 işlem); düşüş −%15 → sadece kriter 5 (karıştırılmış fiyat kontrolü 0,37–1,04R) → KAPALI
  7A ORB: −0,764 / −0,125 / −0,713; maliyet riskin 1,8 katı → KAPALI
  7B SPY: −0,417 / −0,204 / −0,430; maliyetsiz bile −0,017 → KAPALI
  Geleceği görme taraması: 525 kontrol, 0 fark. Hayatta kalan yanlılığı: evren bugünkü S&P100 (düzeltilemedi, raporda).
  Güvenlik: .env geçmişte yok, anahtarlar sadece Secrets, gizli tarama + push koruması açık, geçmiş taraması 0 bulgu.
  Eklenenler: bayat fiyat koruması (15 dk), araclar/acil_durdur.py + "ACİL DURDUR" workflow (EVET onaylı), actions SHA,
  .gitignore genişletildi, requirements-backtest.txt, tests/test_guvenlik.py. Kayma zaten data/ledger.csv'de; raporda
  backtest varsayımıyla karşılaştırma var (canlı swing girişi ~%0,25 > varsayım %0,05).
- 2026-11-30: kurallar, göstergeler, risk, backtest (rapor/backtest_raporu.html)
- 2026-12-01: canlı işler, defter, panel, kuru çalıştırma
- 2026-12-02: GitHub repo + Secrets + Pages, Telegram bot, emir tipi testi, zamanlama yedekli cron
- 2026-12-05: sade Telegram raporu (akşam + sabah) → trader/sade.py, tests/test_sade.py
- 2026-12-06: sabah özeti bu sabah kapanan TÜM işlemleri gösteriyor (devreden SPY dahil); örnek 2 mesaj Telegram'a gönderildi
- 2026-12-05: çift emir koruması + kapanışı doğrulayan yeniden deneme + sabah mutabakat düzeltmesi
  → trader/isler.py, broker.py, calistir.py, workflows (ref: main), tests/test_cift_emir.py (42 test geçiyor)

## Açık işler / bekleyenler
- 7 Aralık: pazartesi temizliğinin sonucunu kontrol et (olaylar.csv'de DÜZELTME satırları, MUTABAKAT kalmamalı)
- [ERTELENDİ] Akşam provası + emir öncesi adet kilidi (bkz. kararlar 2026-12-07)
- 3 Ocak öncesi sıfırlama aracı (pozisyon kapat, defter sıfırla, universe yeniden dondur)
- Ay sonu değerlendirme scripti
- İleride: gecikme verisine göre VPS; Türkiye'den canlı aracı kurum/vergi araştırması

## Sorunlar ve çözümleri
- GitHub cron 1 saate kadar gecikiyor → erken + çoklu cron, iş Alpaca saatine göre bekliyor (3444d8c)
- Çift emir (2026-12-03/04): ORB emri Alpaca'da reddedilince (422 "stop price must be less than current price")
  iş çöktü, verilen emirler durum.json'a kaydedilmedi; yedek cron tetiklendiği andaki ESKİ commit'i açtığı için
  adım kilidini görmedi ve emirleri tekrar verdi. Çözüm: emirden önce Alpaca kontrolü, sabit client_order_id,
  hata anında defter kaydı, checkout ref: main, tek emir hatası işi çökertmez.
- 7B MOC kapanış emri Alpaca paper'da 3 Ara kısmen (2'nin 1'i), 4 Ara hiç dolmadı → 15:50 piyasa emri + 3 deneme;
  kapanmazsa stop konur ve ertesi sabah açılışta kapatılır.
- 2026-12-07 (1) Fazla stoplar iptal edilmedi: SPY'nin stop_emir_id'si None iken "bilinen emirler" kümesine None
  girdi; üst emri olmayan (ust=None) tüm fazla stoplar bilinen sayıldı. Çözüm: bilinen.discard(None) + test.
  DERS: simülasyonlar stopsuz pozisyon gibi uç durumları da içermeli.
- 2026-12-07 (2) "insufficient qty available / held_for_orders": stop iptali açılışta ~5 sn sürüyor, 2 sn sonra
  verilen kapatma emri reddedildi. Çözüm: broker.iptal_bekle (iptal Alpaca'da tamamlanana kadar bekle).
- 2026-12-07 (3) SPY kapatma piyasa emri açılışta 15 sn'de dolmadı, iptal edildi. Çözüm: dolum 60 sn'ye kadar beklenir.
- 2026-12-07 (4) GILD OPG (açılış) satış emri Alpaca paper'da dolmadan expired. Çözüm: swing çıkışları açılış+5 sn
  doğrulamalı piyasa emri (kapat_dogrula).
- 2026-12-07 (5) ORB MDLZ: tetik emir anından önce geçilmişti (422). Çözüm: emirden önce anlık fiyat kontrolü,
  geçilmişse "kovalanmadı" diye atlanır (HATA değil).
- Ekstra işlemlerin kâr/zararı defterde yok → düzeltme günü akşamı "hesap_farki_baz" yeniden ayarlanır.

## Önemli dosyalar
- config.yaml: tüm parametreler (deneme ayı boyunca dondurulmuş)
- trader/isler.py: canlı işlerin akışı; trader/sade.py: Telegram metinleri; trader/rapor.py: panel
- data/: durum.json, ledger/islemler/equity/signals/olaylar.csv
- KURULUM.md, SORUN_GIDERME.md: kullanıcı rehberleri
- Panel: https://frtmsn.github.io/kuralli-paper-trading/
