# DKKY – NIMV veri formu

Verileri bölüm bölüm alan, skorları hesaplayan ve Google Sheets'e yazan Streamlit uygulaması.

> **Gerçek hasta girmeden önce:** Streamlit Community Cloud uygulamaları ABD'de çalıştırır, veriler de Google sunucularında durur. Sağlık verisi yurt dışına çıkacağı için etik kurul başvurunuzda bunu ve TC numarasının tabloda açık tutulduğunu yazın ve hastanenizin KVKK biriminden yazılı onay alın. O zamana kadar yalnız uydurma hastayla deneyin.

## Kurulum

### 1. Google tablosu
1. ebubahar3@gmail.com ile sheets.google.com adresinde boş bir tablo açın, adını "DKKY Veri" yapın.
2. Adres çubuğunda `/d/` ile `/edit` arasındaki uzun kodu bir yere not edin. Bu, **tablo kimliğidir**.
3. Tabloya başka bir şey yazmayın. Uygulama `Veri`, `Günlük` ve `Sözlük` sekmelerini kendisi açar.

### 2. Google servis hesabı (uygulamanın tabloya yazma izni)
1. console.cloud.google.com adresine aynı hesapla girin, üstteki proje menüsünden **New project** ile `dkky-form` projesini oluşturup seçin.
2. Arama kutusuna `Google Sheets API` yazın, açın, **Enable** deyin. Aynısını `Google Drive API` için yapın.
3. **APIs & Services > Credentials > Create credentials > Service account**. Ad: `dkky-form`. **Create**, sonra **Done**. Rol seçmeniz gerekmez.
4. Oluşan servis hesabına tıklayın: **Keys > Add key > Create new key > JSON > Create**. Bilgisayara bir JSON dosyası iner.
5. JSON dosyasını Not Defteri ile açın, `client_email` satırındaki adresi kopyalayın.
6. Google tablosunda **Paylaş** deyip bu adresi **Düzenleyici** olarak ekleyin.

JSON dosyası bir anahtardır. GitHub'a yüklemeyin, e-postayla veya sohbetle göndermeyin.

### 3. GitHub deposu
1. github.com'da hesap açın veya girin. Sağ üstte **+ > New repository**.
2. Ad: `dkky-nimv-form`. **Private** seçin. Başka kutu işaretlemeden **Create repository**.
3. Açılan sayfada **uploading an existing file** bağlantısına tıklayın.
4. Zip'ten çıkan klasörün **içindekileri** sürükleyip bırakın, **Commit changes** deyin.
5. Depoda `streamlit_app.py` dosyasının en üst düzeyde göründüğünü kontrol edin.

`.streamlit` ve `.gitignore` Mac'te gizli görünür; Cmd+Shift+. ile açılır. Yüklenmezlerse uygulama yine çalışır, yalnız renkler değişir.

### 4. Streamlit
1. share.streamlit.io adresine **GitHub hesabınızla** girin. Özel depoya erişim izni istenirse onaylayın.
2. **Create app > Yup, I have an app**. Depo: `dkky-nimv-form`, dal: `main`, dosya: `streamlit_app.py`.
3. **Advanced settings** açın. Python sürümünü **3.12** bırakın.
4. `secrets_ornek.toml` içeriğini **Secrets** kutusuna yapıştırıp şunları değiştirin:
   - `tablo_id`: 1. adımdaki kod
   - `kimlik_sifresi`: en az 32 rastgele karakter
   - `servis_hesabi`: `{ }` yerine JSON dosyasının tamamı (üç tırnaklar kalmalı)
   - `sifresiz_giris`: `true` ise uygulama doğrudan TC ekranıyla açılır, `[kullanicilar]` bölümüne dokunmanız gerekmez
5. **Save**, ardından **Deploy**. İlk açılış birkaç dakika sürebilir.

`kimlik_sifresi` değerini güvenli bir yerde saklayın. Kaybolur veya değişirse kayıtlı hastalar TC ile bulunamaz (çalışma numarasıyla yine açılır).

### 5. Tuğçe'ye erişim
Özel depodan kurulan uygulama yalnız size açıktır. Uygulamada **Share** deyip e-postasını ekleyin; kendi e-postasıyla girer.

**Settings > Sharing** bölümünde **Only specific people can view this app** seçili kalmalı. Şifresiz girişte hasta verilerini koruyan tek şey budur; uygulamayı herkese açarsanız önce `sifresiz_giris = false` yapıp ad ve şifre tanımlayın.

### 6. Deneme
1. Girin, deneme TC'si olarak `10000000146` yazın, yeni hasta oluşturun.
2. Birkaç alan doldurup **Kaydet ve ilerle** deyin. Tabloda `Veri` sekmesinde satırı görün.
3. **Kaydet ve hastayı kapat** deyin, aynı TC'yi yazın. Form kaldığınız bölümden açılmalı.
4. Gerçek hastaya geçmeden önce `Veri` sekmesinde deneme satırını silin.

## Kullanım
- Sayfa değiştirince veya **Kaydet** deyince yazılır. Kaydetmeden sekmeyi kapatırsanız o sayfadaki son değişiklikler kaybolur.
- **TC tabloda açık olarak görünür** (`Veri` sekmesi, `kimlik_no` sütunu). Tabloyu yalnız çalışma ekibiyle paylaşın, "bağlantıya sahip herkes" seçeneğini açmayın. Analiz veya istatistikçi için indirdiğiniz kopyada `kimlik_no` ve `hasta_anahtar` sütunlarını silin.
- Seçim, tarih-saat ve sayı alanları boş bırakılabilir; eksikler `eksik` sütununda listelenir.
- Verileri doğrudan tabloda düzeltmeyin: skorlar o hasta uygulamadan yeniden kaydedilene kadar güncellenmez.
- Skorların tedavi eden ekibe görünmemesi için Secrets'ta `skorlari_goster = false` yapın.
- Analiz için: tabloda **Dosya > İndir > Excel**. Sütun açıklamaları `Sözlük` sekmesindedir.

## Veri tabloya gitmiyorsa
Hasta seçimi ekranında, soldaki **Google tablosu bağlantı testi** düğmesine basın. Test tabloya bir satır yazıp geri okur, olmazsa nedenini ve çözümünü yazar.

Test başarılıysa tablonun altındaki **Veri** sekmesine bakın; ilk açılan `Sayfa1` boş kalır. Veriler yalnız **Kaydet**'e basınca veya bölüm değiştirince gider.

## Dosyalar
`streamlit_app.py` ekranlar · `alanlar.py` sorular ve sınırlar · `hesap.py` skorlar · `depo.py` Google Sheets kaydı
