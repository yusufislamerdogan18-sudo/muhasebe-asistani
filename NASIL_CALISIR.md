# Kod nasıl çalışıyor?

Bu doküman, projeyi mülakatta ya da sunumda anlatabilmen için hazırlandı. Her bölüm "ne yapıyor, neden böyle"
sorusuna cevap veriyor.

## 1. Veri nereden geliyor? (`asistan/sentetik.py`)

Gerçek müşteri verisi kullanmak KVKK ve meslek sırrı açısından risklidir. Bu yüzden veri üretici, uydurma bir
şirket ("Örnek Gıda Ticaret Ltd. Şti.") için dört aylık banka hareketi üretir:

- **Ağustos–Ekim:** işlem türü etiketli. Model bunlarla eğitilir.
- **Kasım:** etiketsiz. Asistan bu ay için öneri üretir.
- **Cevap anahtarı:** Kasım hareketlerinin doğru türleri. Doğruluk bununla ölçülür.
- **e-Faturalar:** 5 alış, 6 satış faturası, GİB'in UBL-TR biçiminde XML.

Modeli kolay sınava sokmamak için Kasım'a eğitimde hiç görülmemiş yazımlar ("PERSONEL ÜCRET", "SANAL POS
TAHSİLAT") ve yeni kişiler (yeni işe giren Burak Çelik) eklenir. Bankaların tutarsız yazımı da taklit edilir:
bazı açıklamalarda Türkçe karakterler kaybolur, bazıları küçük harfle gelir.

VKN'ler rastgele ama **kontrol hanesi doğru** üretilir (`asistan/kimlik.py`). Böylece veri gerçek gibi davranır.

## 2. Dosyalar nasıl okunuyor?

- **Banka ekstresi (`banka.py`):** Her banka farklı sütun adı kullanır ("İşlem Tarihi", "Tarih", "Tutar",
  "Borç/Alacak"). Okuyucu sütun adlarını sadeleştirip arar. Türkçe sayı biçimini ("1.234,56") çevirir.
  Borç/Alacak ayrı sütunlardaysa tutarı `alacak - borç` olarak hesaplar.
- **e-Fatura (`efatura.py`):** UBL-TR bir XML standardıdır. Satıcı/alıcı VKN'si, matrah, KDV, genel toplam ve
  kalemler okunur. Şirket faturada alıcıysa alış, satıcıysa satış faturasıdır.

## 3. Öneri motoru (`tahmin.py`)

Dört adım sırayla denenir, ilk sonuç veren kazanır. Sıralama güvenilirliğe göredir:

1. **Fatura eşleşmesi (`eslestirme.py`).** Çıkan para bir alış faturasının toplamına eşitse ve fatura tarihinden
   sonraki 90 gün içindeyse eşleşir. Açıklamada firmanın adı da geçiyorsa güven %98, yalnızca tutar tutuyorsa %85.
2. **Kurallar (`kurallar.py`).** Düzenli ifadeler (regex). Sıra önemli: "KREDİ KARTI" kuralı "KREDİ" kuralından
   önce gelir, yoksa kart ödemesi kredi taksiti sanılır. Kural ancak yön uyuyorsa uygulanır.
3. **Önceki cevaplar.** Açıklamadan karşı tarafın adı çıkarılır ("FAST BURAK ÇELİK" → "BURAK CELIK") ve
   müşavirin ya da müşterinin verdiği cevap bu isimle hatırlanır.
4. **Makine öğrenmesi.**
   - Metin, iki tür özelliğe çevrilir (TF-IDF): kelimeler ve kelime çiftleri ile 3–5 harflik parçalar. Harf
     parçaları yazım farklarına dayanıklıdır ("KIRA" ile "KİRASI" ortak parçalar taşır).
   - Hareketin yönü (giriş/çıkış) metne bir kelime olarak eklenir.
   - Lojistik regresyon her tür için bir olasılık verir. Yönü uymayan türler elenir: giriş hareketi "maaş
     ödemesi" olamaz.
   - **Açıklanabilirlik:** Modelin kararında en çok ağırlığı olan kelimeler bulunur ve "Açıklamadaki 'atlas
     otel' ifadesi geçmişte 'Müşteriden tahsilat' olarak kaydedilmiş" gibi bir cümle yazılır.
   - En yüksek olasılık %55'in altındaysa hareket "belirsiz" sayılır ve müşteriye sorulur.

**Neden derin öğrenme ya da büyük dil modeli değil?** Veri küçük (birkaç yüz satır), sonuç açıklanabilir
olmalı, ücretsiz ve çevrimdışı çalışmalı. Lojistik regresyon bu üç şartı da karşılıyor. Büyük dil modeli,
ileride yalnızca belirsiz satırlar için ikinci görüş olarak eklenebilir.

## 4. Müşteriye soru (`soru.py`)

Mesajda yalnızca tarih, tutar ve yön bulunur; karşı tarafın adı, IBAN ve açıklama yer almaz. Sebebi: WhatsApp
mesajı yurt dışındaki sunuculardan geçer ve KVKK'ya göre bu bir yurt dışı aktarımdır. Mesajı en aza indirmek
riski azaltır. Butonlar hareketin yönüne göre değişir.

Müşteri cevap verince cevap hem o satıra yazılır hem model yeniden eğitilir. Aynı kişiye giden diğer hareketler
de çözülür ve arayüz "Bir cevap 3 soruyu çözdü" gibi bir mesaj gösterir.

## 5. Yevmiye fişi (`fis.py`)

Çift taraflı kayıt: her fişte borç = alacak.

| Hareket | Borç | Alacak |
|---|---|---|
| Bankaya para girişi (ör. tahsilat) | 102 Bankalar | 120 Alıcılar |
| Bankadan çıkış (ör. kira) | 770 Genel Yönetim Giderleri | 102 Bankalar |
| Alış faturası | 153 / 770 / 760 + 191 İndirilecek KDV | 320 Satıcılar |
| Satış faturası | 120 Alıcılar | 600 Yurt İçi Satışlar + 391 Hesaplanan KDV |

Alış faturasında gider hesabı kalem adlarından seçilir: reklam → 760, hizmet → 770, diğerleri ticari mal → 153.

## 6. Doğruluk ölçümü (`olcum.py`)

- **Otomatik önerilerin doğruluğu:** Asistanın soru sormadan karar verdiği hareketlerde doğru oranı. En önemli
  ölçü budur, çünkü müşavirin göz atmadan onaylayacağı kısım burası.
- **Otomatik karar oranı:** Hareketlerin yüzde kaçında soru gerekmedi. Kazanılan zamanı bu belirler.
- **Karışıklık matrisi:** Hangi türün hangisiyle karıştığını gösterir.

Eşik (%55) bu iki ölçü arasındaki dengeyi ayarlar: yükseltirsen daha az hata ama daha çok soru olur.

## 7. Kalıcı hafıza (`hafiza.py`)

Müşteri cevapları ve müşavir düzeltmeleri `veri/hafiza.json` dosyasına yazılır. Uygulama açılırken model önce
geçmiş aylarla eğitilir, sonra bu dosyadaki cevaplarla güncellenir.

Önemli bir ayrıntı: **"İlk tahmin" doğruluğu hafızasız modelle ölçülür.** Yoksa demo kısayoluyla doğru cevapları
verip uygulamayı yeniden açtığında model cevap anahtarını "ezberlemiş" olur ve doğruluk yapay olarak %100 çıkar.
Buna veri sızıntısı (data leakage) denir; mülakatta anlatılabilecek iyi bir örnektir.

## 8. Beyanname öncesi kontroller (`kontrol.py`)

- **KDV özeti:** Satış faturalarındaki KDV "hesaplanan KDV" (391), alış faturalarındaki "indirilecek KDV" (191)
  olur. Fark pozitifse ödenecek, negatifse sonraki aya devreden KDV'dir. Faturalar tarihlerine göre aylara ayrılır.
- **Bankayla karşılaştırma:** Bir ayın KDV'si izleyen ay ödenir. Kod, izleyen ayın banka hareketlerinde "KDV"
  geçen vergi ödemelerini toplayıp hesaplananla karşılaştırır. Fark tek başına hata değildir (devreden KDV,
  yüklenmemiş fatura, tevkifat), ama muhasebecinin bakması gereken bir işarettir.
- **Ba-Bs:** Aynı firmayla bir ayda KDV hariç 5.000 TL ve üzeri alışlar Form Ba'da, satışlar Form Bs'de bildirilir.
  Kod faturaları ay + form + karşı taraf VKN'sine göre gruplar ve eşiği aşanları listeler.
- **Bulgular:** Kontrol hanesi tutmayan VKN, aynı numaralı iki fatura, matrah + KDV ≠ toplam, cevap bekleyen
  hareketler, ödemesi görünmeyen faturalar ve faturası eşleşmeyen tedarikçi ödemeleri.

## 9. Müşteri raporu (`rapor.py`)

Aynı veriden işletme sahibine aylık özet çıkar: giriş/çıkış, türlere göre dağılım, ay içi birikimli nakit akışı
ve en büyük giderler. Özet metni karşı taraf adı içermez (gizlilik). Fikir şu: muhasebeci ek iş yapmadan
müşterisine "katma değer" sunabilir ve bu, ücret pazarlığında elini güçlendirir.

## 10. Gelecek ayın nakit tahmini (`nakit_tahmini.py`)

Geçmiş ayların ve bu ayın sınıflandırılmış hareketleri işlem türüne göre aylık toplanır. Son 3 ayın en az 2'sinde
görülen türler "rutin" sayılır.

| Tür | Yöntem | Neden |
|---|---|---|
| Sabit giderler (kira, maaş, SGK, kredi) | Son ayın tutarı | Kira değişmez; maaşta yeni işe giren varsa son ay en güncel bilgidir |
| Değişkenler (tahsilat, POS, tedarikçi, faturalar...) | Son 3 ayın ortalaması | Her ay dalgalanır, ortalama en makul tahmindir |

- **Senaryolar:** Her türün en kötü ve en iyi ayı tekrar ederse ne olur? İkisi tahminin aralığını verir.
- **Güven:** Tür her ay görülüyor ve aylar arası oynaklık %10'un altındaysa "Yüksek", %35'in altındaysa "Orta".
- **Günlük bakiye:** Her tür genelde ödendiği güne yerleştirilir (hafta sonuysa sonraki iş günü); ayda 4'ten fazla
  olanlar (POS, banka masrafı) iş günlerine eşit dağıtılır. Ekstredeki son bakiyeden başlanarak her günün bakiyesi
  hesaplanır; eksiye düşen gün varsa uyarı verilir.
- **Geriye dönük test:** Aynı yöntemle son ay, ondan önceki aylarla tahmin edilip gerçekleşenle karşılaştırılır.
  Örnek veride sabit kalemler (kira, SGK, kredi) neredeyse tam tuttu; sapmanın çoğu tedarikçi ödemeleri ve
  tahsilatlardan geldi.

**Neden ARIMA, Prophet gibi bir zaman serisi modeli değil?** Elimizde yalnızca 3–4 aylık veri var; bu kadar az
veriyle karmaşık modeller güvenilir sonuç vermez. Ayrıca muhasebeci "bu rakam nereden çıktı?" sorusuna cevap
verebilmeli. Veri biriktikçe (12 ay ve üzeri) mevsimselliği yakalayan bir model eklenebilir.

## Mülakatta sorulabilecekler

- *Neden önce kural, sonra model?* Kurallar kesin ve açıklanabilir; modele yalnızca kuralların çözemediği
  zor satırlar kalır.
- *Model yanlış öğrenirse?* Müşavir her öneriyi görür ve düzeltebilir; düzeltme modele geri beslenir.
  Kaynak ve neden her satırda yazdığı için hatanın nereden geldiği izlenebilir.
- *Gerçek veride ne değişir?* Banka açıklamaları daha dağınık olur ve doğruluk düşer. Bu yüzden sonraki adım,
  bir uzmanın etiketlediği anonim gerçek veriyle ölçüm yapmak.
