# KURULUM REHBERİ

Bu rehber adım adım ilerler. Her bölümü bitirince Claude'a "bitti" yazman yeterli; komutları Claude çalıştırır.

> Not: Sitelerin görünümü zaman zaman değişir. Bir düğmenin adı burada yazandan biraz farklıysa en yakın anlamlı düğmeyi seç; emin olamazsan ekran görüntüsünü Claude'a gönder.

---

## BÖLÜM 1 — Alpaca Paper (sanal para) hesabı

Alpaca'da sadece sanal para hesabı açmak için kimlik, banka bilgisi veya para gerekmez. Sadece e-posta ve şifre yeterli.

### 1.1 Kayıt ol
1. Tarayıcıda **https://alpaca.markets** adresine git.
2. Sağ üstteki **Sign Up** düğmesine tıkla.
3. E-posta adresini yaz, kendine bir şifre belirle ve kaydı tamamla.
4. E-posta kutuna Alpaca'dan gelen doğrulama mesajındaki bağlantıya tıkla.
5. Giriş yaptıktan sonra gerçek hesap için kimlik bilgisi isteyen bir form görürsen **doldurma**. Sayfanın üstündeki veya sol menüdeki **Paper Trading / Paper Account** seçeneğine geç. Gerçek hesaba hiç ihtiyacımız yok.

### 1.2 Sanal hesabı 30.000 $ yap
Neden 30.000 $: ABD'deki gün içi işlem kuralına (PDT) takılmamak için. Sistem kendi defterinde tüm hesapları **10.000 $** üzerinden yapacak.

1. Sol üstte hesap adının yanındaki açılır menüye tıkla. Hesap numarası **PA** ile başlayan bir hesap görmelisin; bu sanal hesaptır.
2. Sanal hesabın ana sayfasında (Home / Overview) **Reset** ya da **Account Settings → Reset Account** seçeneğini bul.
   - Yeni sanal hesap açma seçeneği çıkarsa (**Open New Paper Account** / **+**) onu da kullanabilirsin.
3. Bakiye (**Balance / Starting Equity**) kutusuna **30000** yaz ve onayla.
4. Ana sayfada hesap değerinin (Equity / Portfolio Value) **$30,000.00** göründüğünü kontrol et.

### 1.3 API anahtarı al
1. Sanal hesabın ana sayfasında sağ tarafta **API Keys** kutusunu bul.
2. **Generate New Keys** (veya **Regenerate**) düğmesine tıkla.
3. İki değer görünecek:
   - **API Key ID**: genellikle **PK** ile başlar.
   - **Secret Key**: uzun bir metindir. **Sadece bir kez gösterilir.**
4. İkisini de hemen kopyalayıp bir sonraki adımda dosyaya yapıştır.

⚠️ Bu anahtarları kimseyle paylaşma, sohbet penceresine de yazma. Claude'un da onları görmesine gerek yok.

### 1.4 Anahtarları bilgisayardaki dosyaya yapıştır
1. Masaüstündeki **FİNANSAL ANALİZ PROGRAMI** klasörünü aç.
2. **.env** adlı dosyaya sağ tıkla → **Birlikte aç** → **Not Defteri**.
   - Dosyayı göremiyorsan klasörün üstündeki **Görünüm → Göster → Gizli öğeler** seçeneğini işaretle.
3. Şu iki satırı değiştir:
   - `BURAYA_API_KEY_YAPISTIR` yazan yere API Key ID'yi yapıştır.
   - `BURAYA_SECRET_KEY_YAPISTIR` yazan yere Secret Key'i yapıştır.
   - Tırnak ve boşluk koyma. Örneğin: `ALPACA_API_KEY=PKABC123...`
4. **Ctrl + S** ile kaydet ve Not Defteri'ni kapat.
5. Claude'a **"Alpaca bitti"** yaz. Claude anahtarları ekrana yazdırmadan bağlantıyı, bakiyeyi ve veri erişimini kontrol edecek.

---

## BÖLÜM 2 — Telegram botu (5 dakika)

Günlük rapor ve acil uyarılar bu bottan gelecek.

### 2.1 Botu oluştur
1. Telefonda veya bilgisayarda **Telegram**'ı aç.
2. Üstteki aramaya **BotFather** yaz. Adının yanında **mavi onay işareti** olan hesabı seç; taklitleri olabilir.
3. **Başlat / Start** düğmesine bas.
4. Sohbete **/newbot** yaz ve gönder.
5. BotFather botun görünen adını sorar. Örneğin **Paper Rapor** yaz.
6. Ardından kullanıcı adını sorar. Bu ad **bot** ile bitmeli ve daha önce kimse tarafından alınmamış olmalı. Örneğin **paper_rapor_2027_bot**. Alınmışsa sonuna birkaç rakam ekle.
7. BotFather sana uzun bir **token** gönderir. `123456789:AA...` biçimindedir. Bu token botun şifresidir; kimseyle paylaşma ve sohbete yazma.

### 2.2 Token'ı dosyaya yapıştır
1. **FİNANSAL ANALİZ PROGRAMI** klasöründeki **.env** dosyasını Not Defteri ile aç (Bölüm 1.4'teki gibi).
2. `BURAYA_TELEGRAM_TOKEN_YAPISTIR` yazan yere token'ı yapıştır. Tırnak ve boşluk koyma.
3. **Ctrl + S** ile kaydet.

### 2.3 Bota ilk mesajı gönder
1. BotFather'ın mesajındaki **t.me/...** bağlantısına tıkla; senin botun açılır.
2. **Başlat / Start**'a bas ve **merhaba** yaz.
3. Claude'a **"Telegram bitti"** yaz. Claude sohbet kimliğini otomatik bulup deneme mesajı gönderecek.

---

## BÖLÜM 3 — GitHub (sistemin bulutta çalışacağı yer)

### 3.1 GitHub hesabı aç
1. **https://github.com/signup** adresine git.
2. E-posta adresini gir, bir şifre ve kullanıcı adı belirle. Kullanıcı adı panel adresinde görünecek: `kullaniciadi.github.io/...`.
3. Gelen doğrulama kodunu gir.
4. Plan sorulursa **Free** (ücretsiz) planı seç. Ek sorular çıkarsa **Skip / Atla** diyebilirsin.

### 3.2 Git ve GitHub programlarını kur
Claude, bilgisayarına iki resmî programı kuracak: **Git** ve **GitHub CLI**. Bunun için senden onay isteyecek. Kurulum sırasında Windows "Bu uygulamanın değişiklik yapmasına izin verilsin mi?" diye sorarsa **Evet** de.

### 3.3 GitHub'a bilgisayardan giriş yap
1. Claude sana içinde `gh auth login` geçen bir komut verecek. Komut kutusundaki **Run** düğmesine bas.
2. Bir soru çıkarsa **Enter**'a bas ve varsayılanı kabul et.
3. Ekranda **XXXX-XXXX** biçiminde 8 haneli bir kod görünecek ve tarayıcı açılacak.
4. Tarayıcıda GitHub'a giriş yap, kodu yapıştır, **Continue** ve ardından **Authorize GitHub** düğmesine bas.
5. "Congratulations, you're all set" yazısını görünce Claude'a **"GitHub girişi bitti"** yaz.

### 3.4 Claude'un yapacakları
Bu adımda senin bir şey yapmana gerek yok. Claude şunları yapacak:
- **Herkese açık (public)** bir repo açıp kodu yükleyecek. `.env` dosyası yüklenmeyecek; anahtarların bilgisayarında kalacak.
- GitHub Pages panelini açacak.
- Panel adresini sana bildirecek: `https://kullaniciadi.github.io/repo-adi/`.

### 3.5 Anahtarları GitHub'a gizli olarak ekle (Secrets)
1. Claude sana içinde `gh secret set -f .env` geçen bir komut verecek; **Run**'a bas.
2. Bu komut `.env` dosyasındaki 4 anahtarı GitHub'ın **şifreli kasasına** (Secrets) koyar: Alpaca anahtarları ve Telegram bilgileri.
3. Secrets'a eklenen bir değeri sen dahil hiç kimse geri okuyamaz; sadece çalışan işler kullanabilir. Repo herkese açık olsa da anahtarlar görünmez.
4. Kontrol etmek istersen: GitHub'da repo → **Settings** → **Secrets and variables** → **Actions**. Burada 4 adın listelendiğini görürsün.

### 3.6 Sistemi açma ve kapatma
- İşler repo yüklendiği anda zamanlanmış olarak çalışmaya başlar. GitHub zamanlanmış işleri 1 saatten fazla geç başlatabildiği için her iş birkaç saat erken ve birden fazla yedek saatle başlar. İlk başlayan iş Alpaca saatine göre doğru anı bekler. Hafta içi her gün:
  - **Sabah işi:** 06:07 ET'den itibaren başlar; emirler 09:10, 09:30 ve 09:36'da verilir. Bitince Telegram'a 🌅 **sabah özeti** gelir (kışın Türkiye saatiyle ~17:40).
  - **Öğleden sonra ve akşam işi:** 12:37 ET'den itibaren başlar; 15:30'da 7B, 15:50'de kapatma, 16:20'de rapor. 📊 **Akşam raporu** kışın Türkiye saatiyle ~00:30'da gelir.
  - **Erken kapanış işi:** 09:37 ET'den itibaren başlar; sadece borsanın erken kapandığı günlerde bir şey yapar.
- **Sistemi geçici olarak durdurmak için:** repo → **Actions** → soldaki iş adı → sağ üstteki **···** → **Disable workflow**. Tekrar açmak için aynı yerden **Enable workflow**.
- **Alpaca sitesinde elle işlem yapma.** Sistem kendi defterini Alpaca ile karşılaştırıyor; elle yapılan bir işlem her gün "defter farkı" uyarısı üretir.
