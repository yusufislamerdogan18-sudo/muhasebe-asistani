# Muhasebe Kayıt Asistanı

Banka hareketlerini ve e-faturaları muhasebe kaydına (yevmiye fişine) çeviren, emin olmadığı hareketi
müşteriye WhatsApp tarzı butonlu bir soruyla soran bir prototip.

> YBS öğrenci projesi. Bütün örnek veriler sentetiktir (uydurma isim, numara ve tutarlar); gerçek müşteri
> verisi kullanılmaz.

## Hangi problemi çözüyor?

Türkiye'de yaklaşık 62 bin muhasebe bürosu var ve büro başına ortalama 60 müşteri düşüyor. Bir mali müşavirin
hesabına göre, ayda 2.000 banka hareketi olan yoğun bir müşterinin ekstrelerini toplamak, kaydetmek ve belirsiz
kalemleri araştırmak **ayda yaklaşık 40 saat** sürüyor. En can sıkıcı kısım, "bu 15.000 TL ne ödemesi?" diye
müşterinin peşine düşmek.

Problem seçilmeden önce sektör araştırıldı: mali müşavirlerin 2026'daki şikayetleri, pazar büyüklüğü, rakipler
ve yurt dışındaki örnekler. Raporlar: [sektör ve fırsat analizi](docs/arastirma/01-muhasebeci-sikayetleri-ve-urun-firsatlari.md),
[yeniliklerin doğrulanması](docs/arastirma/02-urun-yeniliklerinin-dogrulanmasi.md).

Bu proje üç şeyi bir araya getiriyor:

1. **Otomatik kayıt önerisi.** Her banka hareketi için işlem türü ve hesap kodu (Tekdüzen Hesap Planı) önerir
   ve **neden** öyle önerdiğini gösterir.
2. **Müşteriye soru.** Emin olmadığı hareketi müşteriye butonlu bir soruyla sorar (Kira / Maaş / Tedarikçi /
   Ortak). Mesajda karşı tarafın adı yer almaz.
3. **Öğrenme.** Müşavirin her düzeltmesi ve müşterinin her cevabı modeli günceller; aynı kişiye giden sonraki
   ödemeler artık sorulmaz.

## Nasıl çalışıyor?

Her hareket için dört adım sırayla denenir:

| Adım | Ne yapar | Örnek |
|---|---|---|
| 1. e-Fatura eşleşmesi | Tutar bir faturanın genel toplamına eşitse ve isim tutuyorsa o faturanın ödemesidir | `EFT GİDEN KUZEY AMBALAJ` → 320 Satıcılar |
| 2. Kurallar | Kesin ifadeler doğrudan hesaba gider | `SGK PRİM ÖDEMESİ` → 361 |
| 3. Önceki cevaplar | Müşavirin/müşterinin daha önce verdiği cevap | `FAST BURAK ÇELİK` → 335 Personele Borçlar |
| 4. Makine öğrenmesi | Geçmiş aylardan öğrenen TF-IDF + lojistik regresyon modeli | `FAST GELEN ATLAS OTEL` → 120 Alıcılar |

Model %55'ten az eminse hareket müşteriye sorulur. Onaylanan hareketlerden borç/alacak dengeli yevmiye fişleri
üretilir ve Excel'e aktarılır. Ayrıntılar: [NASIL_CALISIR.md](NASIL_CALISIR.md).

Bunlara ek olarak:

- **Kalıcı hafıza:** Müşteri cevapları ve müşavir düzeltmeleri `veri/hafiza.json` dosyasına kaydedilir; uygulama
  kapanıp açılınca model bunları hatırlar.
- **Beyanname öncesi kontroller:** Faturalardan aylık KDV özeti (hesaplanan − indirilecek), bankadan ödenen KDV ile
  karşılaştırma, Ba-Bs bildirimine girecek firmalar (aylık KDV hariç 5.000 TL ve üzeri) ve tutarsızlık bulguları
  (hatalı VKN, mükerrer fatura, faturası eşleşmeyen ödemeler).
- **Müşteri raporu:** İşletme sahibine aylık özet: para nereye gitti, nereden geldi, ay içi nakit akışı, en büyük
  giderler ve WhatsApp/e-postaya yapıştırılabilir özet metni.
- **Gelecek ayın nakit tahmini:** Rutin işlemlerden (kira, maaş, tahsilat, POS...) bir sonraki ayın giriş/çıkış
  tahmini, kötü/iyi senaryo aralığı ve günlük bakiye eğrisi. Bakiyenin eksiye düşeceği gün varsa uyarır.
  Geçmişe dönük testle ne kadar isabetli olduğu ölçülür (örnek veride Kasım tahmini: çıkışlarda ~%7,
  girişlerde ~%21 sapma).

## Çalıştırma

Python 3.10 veya üstü gerekir.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Kurulumdan sonra Windows'ta `baslat.bat` dosyasına çift tıklamak da yeterli. Tarayıcıda açılan sayfada
örnek veri kendiliğinden yüklenir. Testler için:

```bash
pytest
```

## Proje yapısı

```
app.py                  Streamlit arayüzü
asistan/
  sentetik.py           Sentetik banka hareketi ve UBL-TR e-fatura üretici
  banka.py              Excel/CSV ekstre okuyucu (farklı banka sütun adlarını tanır)
  efatura.py            UBL-TR e-Fatura XML okuyucu
  eslestirme.py         Banka hareketi ↔ fatura eşleştirme
  kurallar.py           Kesin ifade kuralları
  tahmin.py             Öneri motoru ve makine öğrenmesi modeli
  fis.py                Yevmiye fişi üretimi
  soru.py               Müşteriye gönderilen soru metni
  olcum.py              Doğruluk ölçümü
  hafiza.py             Öğrenilen cevapların kalıcı kaydı
  kontrol.py            KDV özeti, Ba-Bs listesi ve tutarsızlık bulguları
  rapor.py              Müşteriye aylık özet rapor
  nakit_tahmini.py      Gelecek ayın nakit akışı tahmini ve geçmişe dönük test
tests/                  Otomatik testler
veri/ornek/             Üretilen örnek veri (uygulama ilk açılışta oluşturur)
```

## Sınırlamalar

- Doğruluk sentetik veriyle ölçülüyor; gerçek banka verisinde daha düşük çıkması beklenir. Sonraki adım, bir
  uzmanın etiketlediği anonim gerçek veriyle ölçmek.
- WhatsApp gönderimi simülasyon; gerçek gönderim için Meta WhatsApp Cloud API ve KVKK kapsamında yurt dışı
  aktarım şartları gerekir.
- Hesap planı sadeleştirildi (ör. kredi taksiti anapara/faiz diye ayrılmıyor, kira stopajı hesaplanmıyor).
- Fişler genel bir Excel biçiminde; Luca, Zirve gibi programların içe aktarma biçimleri henüz yok.

## Gelecek çalışmalar

- Bürolar arası anonim öğrenme: "bu tedarikçi çoğu büroda şu hesaba gidiyor" istatistiğiyle yeni bürolara
  ilk günden öneri.
- PDF ekstre okuma ve bankaların kurumsal web servisleriyle otomatik hareket çekme.
- Beyanname öncesi tutarlılık kontrolü (KDV beyanı, Ba-Bs ve banka hareketlerinin karşılaştırılması).
