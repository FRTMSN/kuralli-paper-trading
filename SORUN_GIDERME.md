# SORUN GİDERME REHBERİ

## Önce bil: bir iş başarısız olursa ne olur?
- **Açık pozisyonlar korunur.** Her pozisyonun stop emri Alpaca'nın sunucusunda bekler. GitHub'daki iş çökse, bilgisayarın kapalı olsa bile stop çalışır.
- **Aynı iş iki kez emir vermez.** Her adım (sabah çıkışları, girişler, ORB, 7B, kapatma, akşam) günde bir kez işaretlenir. Bir işi yeniden çalıştırmak çift emir oluşturmaz; sadece eksik kalan adımları tamamlar.
- **Haber gelir.** Telegram'a **❌ İŞ BAŞARISIZ** veya **❌ GitHub işi başarısız** mesajı düşer. Mesajda GitHub sayfasının bağlantısı vardır.

---

## Durum 1 — Telegram'a "❌ İŞ BAŞARISIZ" geldi
1. Mesajdaki bağlantıya tıkla. Kırmızı çarpılı adımı aç; en alttaki hata satırlarını kopyalayıp Claude'a gönder.
2. Saatine göre ne kaçmış olabilir:

   | Başarısız iş | Kaçmış olabilecekler | Ne yapmalı |
   |---|---|---|
   | Sabah | Swing çıkış/girişleri, ORB | 09:30 ET'den önce fark edersen: Actions → **Sabah işi** → **Run workflow**. Sonra fark edersen bir şey yapma; akşam raporu durumu gösterir. |
   | Öğleden sonra | 7B, gün içi kapatma, akşam raporu | 15:45 ET'den önceyse: Actions → **Öğleden sonra** → **Run workflow**. Gün içi pozisyonlar açık kaldıysa aşağıdaki "Acil kapatma" bölümüne bak. |

3. **Gün içi pozisyonlar kapanmadıysa (acil kapatma):** Bu, kuralların "gece pozisyon taşımaz" maddesine aykırı olur.
   - Alpaca sitesinde **Positions** sayfasında 7A/7B pozisyonlarını görürsün.
   - Bu durumda, sadece bu durumda, Claude'a haber ver. Claude kapatma komutunu senin onayınla çalıştırır ve olayı deftere işler.

## Durum 2 — Akşam raporu gelmedi
Rapor normalde 16:30 ET'de gelir; Türkiye saatiyle kışın 00:30, yazın 23:30.
- **Borsa tatil miydi?** Tatil günlerinde mesaj gelmez; bu normaldir.
- GitHub zamanlanmış işleri bazen 20–30 dakika geç başlatır. 01:15'e kadar bekle.
- Hâlâ gelmediyse: repo → **Actions** sekmesi.
  - İş sarı (çalışıyor) görünüyorsa bekle.
  - İş hiç başlamamışsa: **Öğleden sonra ve akşam işi** → **Run workflow** → yeşil **Run workflow** düğmesi. Saat 16:20 ET'yi geçtiyse sadece akşam raporunu üretir.

## Durum 3 — Raporda "MUTABAKAT" uyarısı var
Sistemin kendi defteri ile Alpaca hesabı birbirini tutmuyor demektir.
- Alpaca'da **elle işlem yaptıysan** sebep budur. O pozisyonu kapat ve Claude'a haber ver.
- Elle işlem yapmadıysan uyarıyı Claude'a gönder. Alpaca paper hesaplarında ara sıra bu tür hatalar görülüyor. Claude farkın nereden geldiğini bulup defteri düzeltir ve düzeltmeyi kayda geçirir.

## Durum 4 — "🚨 ACİL: Düşüş freni" mesajı geldi
Sanal hesap zirvesinden −%10 düştü demektir.
- **Yeni işlem açılmaz.** Açık swing pozisyonları kendi stopları ve çıkış kurallarıyla kapanmaya devam eder.
- Repoda **durdur.txt** adlı bir dosya oluşur. Bu dosya durduğu sürece sistem yeni işlem açmaz.
- **Yeniden başlatma kararı senin.** Önce durumu Claude ile birlikte değerlendir. Karar verdiysen:
  1. GitHub'da repoyu aç → **durdur.txt** dosyasına tıkla.
  2. Sağ üstteki **···** → **Delete file**.
  3. **Commit changes** → tekrar **Commit changes**.
  4. Ertesi işlem gününden itibaren sistem yeni işlem açmaya başlar.

## Durum 5 — Raporda "TANIMSIZ DURUM" var
Kurallarda tanımlı olmayan bir durumla karşılaşıldı demektir. Örneğin veri gelmemiş ya da çıkış emri dolmamış olabilir. Sistem bu durumda bilerek işlem yapmadı. Senin bir şey yapman gerekmez. Aynı uyarı birkaç gün üst üste gelirse Claude'a göster.

## Durum 6 — Raporda "GECİKME" var
GitHub işi geç başlattı demektir.
- **Swing girişi** geç kaldıysa yine de yapılır ve gecikme rapora yazılır.
- **ORB** 10 dakikadan, **7B** 5 dakikadan fazla gecikirse o gün yapılmaz. Kural dışı fiyattan işlem açmak yerine sinyal atlanır.

Ara sıra görülmesi normaldir. Sık görülürse Claude'a söyle; başlama saatleri öne alınabilir.

## Durum 7 — Alpaca anahtarlarını yenilemen gerekti
Bu, Alpaca'da anahtarları yeniden ürettiğinde veya sanal hesabı sıfırladığında olur.
1. Yeni anahtarları `.env` dosyasına yapıştır ve kaydet (KURULUM.md 1.4).
2. Şu komutu çalıştır:
   ```powershell
   gh secret set -f .env
   ```
3. Claude'a haber ver. Hesap sıfırlandıysa defterin de sıfırlanması gerekir.

## Durum 8 — Sistemi tamamen durdurmak istiyorum
Repo → **Actions** → üç işin her biri için **···** → **Disable workflow**.
- Açık swing pozisyonlarının stopları Alpaca'da durmaya devam eder.
- Onları da kapatmak istersen Claude'a söyle.

## Durum 9 — ACİL: her şeyi hemen kapat (tek düğme)
Bir şeyler ters gidiyorsa ve beklemek istemiyorsan:
1. Telefonda ya da bilgisayarda GitHub'da repoyu aç → **Actions**.
2. Soldan **ACİL DURDUR** işini seç → **Run workflow**.
3. Onay kutusuna büyük harflerle **EVET** yaz → **Run workflow**.

Ne olur: Alpaca'daki tüm açık emirler (stoplar dahil) iptal edilir, tüm pozisyonlar piyasa emriyle kapatılır,
`durdur.txt` yazılır (zamanlanmış işler yeni işlem açmaz) ve Telegram'a "🛑 ACİL DURDUR çalıştı" gelir.
EVET yazmazsan hiçbir şey yapılmaz. Sonra Claude'a haber ver: defterin Alpaca ile eşitlenmesi gerekir.

---

## Nereye bakılır?
| Ne görmek istiyorsun | Yer |
|---|---|
| Günlük rapor (detaylı) | Panel: `https://KULLANICIADIN.github.io/REPO/` |
| İşler çalıştı mı? | GitHub repo → **Actions** sekmesi (yeşil ✓ = başarılı, kırmızı ✗ = hata) |
| Anlık pozisyon ve emirler | **app.alpaca.markets** → Paper hesabı |
| Tüm işlem kayıtları | Repo → `data/` klasörü (`islemler.csv`, `ledger.csv`, `olaylar.csv`) |
