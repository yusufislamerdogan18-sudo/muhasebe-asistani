"""Muhasebe Kayıt Asistanı — Streamlit arayüzü.

Çalıştırmak için:  streamlit run app.py
"""
from __future__ import annotations

import html
from io import BytesIO
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from asistan import banka, efatura, fis, hafiza, kontrol, nakit_tahmini, olcum, rapor, sentetik, soru
from asistan.kategoriler import KATEGORILER, kategori_adi, kisa_ad
from asistan.metin import donem_adi as ay_adi, tl, tl_kisa
from asistan.oneri import KAYNAK_ADLARI
from asistan.tahmin import Siniflandirici

KOK = Path(__file__).parent
ORNEK = KOK / "veri" / "ornek"
HAFIZA = KOK / "veri" / "hafiza.json"  # Öğrenilen cevaplar; uygulama kapansa da kalır
DAKIKA_PER_HAREKET = 1.0  # Bir hareketi elle kaydetmenin ortalama süresi (varsayım)

st.set_page_config(page_title="Muhasebe Kayıt Asistanı", layout="wide")
st.markdown("""
<style>
.balon {background:#DCF8C6;color:#111;padding:10px 14px;border-radius:12px 12px 12px 2px;
        max-width:620px;margin:4px 0 8px;font-size:15px;line-height:1.45}
.balon small {display:block;color:#555;margin-top:6px;font-size:12px}
.cevap {background:#FFFFFF;color:#111;border:1px solid #ddd;padding:6px 12px;border-radius:12px 12px 2px 12px;
        max-width:420px;margin:2px 0 10px auto;font-size:14px;text-align:right}
</style>
""", unsafe_allow_html=True)

ETIKET = {k: f"{v['ad']} ({v['hesap']})" for k, v in KATEGORILER.items()}
ETIKETTEN = {v: k for k, v in ETIKET.items()}
s = st.session_state


# ---------------------------------------------------------------- Veri yükleme
def ornek_veri():
    if not (ORNEK / "banka_kasim.xlsx").exists():
        sentetik.uret(ORNEK)
    gecmis = banka.oku(ORNEK / "banka_gecmis_etiketli.xlsx", etiketli=True)
    hareketler = banka.oku(ORNEK / "banka_kasim.xlsx")
    faturalar = [efatura.oku(p) for p in sorted((ORNEK / "efatura").glob("*.xml"))]
    anahtar = pd.read_csv(ORNEK / "kasim_cevap_anahtari.csv")
    return gecmis, hareketler, faturalar, anahtar, sentetik.SIRKET["vkn"]


def temel_model() -> Siniflandirici:
    sinif = Siniflandirici()
    if s.gecmis is not None and len(s.gecmis):
        sinif.egit(s.gecmis)
    return sinif


def baslat(gecmis, hareketler, faturalar, anahtar, vkn, aciklama, sirket="", ayni_sirket=True):
    s.gecmis = gecmis
    # Geçmiş başka bir şirketinse (yalnızca model eğitimi için) nakit tahmininde kullanılmaz
    s.gecmis_ayni_sirket = ayni_sirket
    s.hareketler, s.faturalar, s.anahtar, s.vkn = hareketler, faturalar, anahtar, vkn
    s.veri_aciklama, s.sirket = aciklama, sirket or "Şirketiniz"
    s.manuel, s.cevaplar, s.sohbet = {}, {}, []
    s.surum = 0
    s.sinif = temel_model()
    # İlk tahmin hafızasız modelle yapılır: doğruluk ölçümü önceki cevaplardan etkilenmesin
    s.ilk_oneriler = hesapla()
    kayitli = hafiza.yukle(HAFIZA)
    if kayitli:
        s.sinif.ogren(kayitli)
        s.oneriler = hesapla()
    else:
        s.oneriler = s.ilk_oneriler.copy()


def ogret(ornekler) -> None:
    """Modeli günceller ve öğrenileni dosyaya yazar."""
    s.sinif.ogren(ornekler)
    hafiza.ekle(HAFIZA, ornekler)


def hesapla() -> pd.DataFrame:
    liste = s.sinif.oner_toplu(s.hareketler, s.faturalar, s.vkn)
    df = s.hareketler.copy()
    df["oneri"] = [o.kategori for o in liste]
    df["guven"] = [round(o.guven * 100) for o in liste]
    df["kaynak"] = [o.kaynak for o in liste]
    df["neden"] = [o.neden for o in liste]
    df["fatura_no"] = [o.fatura_no for o in liste]
    return df


def gorunum() -> pd.DataFrame:
    """Önerilere müşavir düzeltmelerini ve müşteri cevaplarını uygular."""
    df = s.oneriler.copy()
    nihai, durum = [], []
    for sira, oneri, kaynak in zip(df["sira"], df["oneri"], df["kaynak"]):
        if sira in s.manuel:
            nihai.append(s.manuel[sira]); durum.append("Müşavir düzeltti")
        elif sira in s.cevaplar:
            nihai.append(s.cevaplar[sira]); durum.append("Müşteri cevapladı")
        else:
            nihai.append(oneri); durum.append("Sorulacak" if kaynak == "belirsiz" else "Otomatik")
    df["nihai"], df["durum"] = nihai, durum
    return df


def cevapla(satir, kategori: str) -> None:
    s.cevaplar[satir["sira"]] = kategori
    s.sohbet.append((soru.soru_metni(satir["tarih"], satir["tutar"]), kategori_adi(kategori)))
    once = (gorunum()["durum"] == "Sorulacak").sum()
    ogret([(satir["aciklama"], float(satir["tutar"]), kategori)])
    s.oneriler = hesapla()
    sonra = (gorunum()["durum"] == "Sorulacak").sum()
    if once - sonra > 1:
        s.bilgi = f"Bir cevap {once - sonra} soruyu çözdü: benzer hareketler artık otomatik tanınıyor."


# ---------------------------------------------------------------- Kenar çubuğu
with st.sidebar:
    st.header("Veri")
    kaynak = st.radio("Veri kaynağı", ["Örnek veri (sentetik)", "Kendi dosyalarım"])
    if kaynak.startswith("Örnek"):
        if "hareketler" not in s or st.button("Örnek veriyi baştan yükle"):
            baslat(*ornek_veri(), aciklama="Örnek veri: Örnek Gıda Ticaret Ltd. Şti., Kasım 2026 (sentetik)",
                   sirket=sentetik.SIRKET["ad"])
        st.caption("Bütün isimler, numaralar ve tutarlar uydurmadır. Model Ağustos–Ekim hareketleriyle "
                   "eğitildi, Kasım hareketleri için öneri üretiyor.")
    else:
        sirket_adi = st.text_input("Şirket adı", help="Müşteri raporunda görünür.")
        vkn = st.text_input("Şirketin VKN'si", help="Faturalarda alıcı bu VKN ise alış faturası sayılır.")
        banka_dosya = st.file_uploader("Bu ayın banka hareketleri", type=["xlsx", "xls", "csv"])
        xmls = st.file_uploader("e-Fatura XML'leri", type=["xml"], accept_multiple_files=True)
        gecmis_dosya = st.file_uploader("Geçmiş etiketli hareketler (isteğe bağlı)", type=["xlsx", "csv"],
                                        help="'Kategori' sütunu olan dosya. Yoksa örnek verinin geçmişi kullanılır.")
        if st.button("Önerileri oluştur", type="primary", disabled=banka_dosya is None):
            try:
                gecmis = banka.oku(gecmis_dosya, etiketli=True) if gecmis_dosya else ornek_veri()[0]
                faturalar = [efatura.oku(x.getvalue()) for x in xmls or []]
                baslat(gecmis, banka.oku(banka_dosya), faturalar, None, vkn.strip(),
                       aciklama=f"Yüklenen dosya: {banka_dosya.name}", sirket=sirket_adi.strip(),
                       ayni_sirket=gecmis_dosya is not None)
            except Exception as e:  # Kullanıcıya anlaşılır hata göster
                st.error(f"Dosya okunamadı: {e}")
    st.divider()
    st.subheader("Hafıza")
    ogrenilen = len(hafiza.yukle(HAFIZA))
    st.caption(f"{ogrenilen} öğrenilmiş cevap kayıtlı. Uygulama kapanıp açılsa da korunur.")
    if ogrenilen:
        with st.popover("Öğrenilenleri sıfırla"):
            st.write("Müşteri cevapları ve düzeltmelerden öğrenilen her şey silinir. Bu geri alınamaz.")
            if st.button("Evet, sıfırla", type="primary"):
                hafiza.sifirla(HAFIZA)
                s.sinif = temel_model()
                s.manuel, s.cevaplar, s.sohbet = {}, {}, []
                s.oneriler = hesapla()
                s.surum += 1
                s.bilgi = "Hafıza sıfırlandı. Model yalnızca geçmiş kayıtlarla çalışıyor."
                st.rerun()
    st.divider()
    st.caption("YBS öğrenci projesi · prototip. Gerçek müşteri verisi yüklemeyin.")

# ---------------------------------------------------------------- Üst bilgi
st.title("Muhasebe Kayıt Asistanı")
st.caption("Banka hareketlerini ve e-faturaları muhasebe kaydına çevirir. Emin olmadığı hareketi "
           "müşteriye WhatsApp'tan sorar. " + s.get("veri_aciklama", ""))

df = gorunum()
sorulacak = int((df["durum"] == "Sorulacak").sum())
islenen = len(df) - sorulacak
c1, c2, c3, c4 = st.columns(4)
c1.metric("Banka hareketi", len(df))
c2.metric("Otomatik önerilen", int((df["durum"] == "Otomatik").sum()))
c3.metric("Müşteriye sorulacak", sorulacak)
c4.metric("Tahmini kazanılan süre", f"{islenen * DAKIKA_PER_HAREKET / 60:.1f} saat",
          help="Hareket başına ortalama 1 dakikalık elle kayıt süresi varsayılarak hesaplandı.")

if "bilgi" in s:
    st.success(s.pop("bilgi"))

# st.tabs her cevaptan sonra ilk sekmeye döndüğü için seçimi hatırlayan bir menü kullanılıyor.
SAYFALAR = ["Kayıt önerileri", "Müşteriye sor", "Faturalar", "Yevmiye fişleri", "Kontroller",
            "Müşteri raporu", "Nakit tahmini", "Doğruluk", "Nasıl çalışır?"]
sayfa = st.radio("Bölüm", SAYFALAR, horizontal=True, key="sayfa", label_visibility="collapsed",
                 format_func=lambda p: f"{p} ({sorulacak})" if p == "Müşteriye sor" else p)
st.divider()

# ---------------------------------------------------------------- Kayıt önerileri
if sayfa == "Kayıt önerileri":
    filtre = st.radio("Göster", ["Hepsi", "Sorulacak", "Otomatik", "Düzeltilen / cevaplanan"], horizontal=True)
    gorunen = df
    if filtre == "Sorulacak":
        gorunen = df[df["durum"] == "Sorulacak"]
    elif filtre == "Otomatik":
        gorunen = df[df["durum"] == "Otomatik"]
    elif filtre.startswith("Düzeltilen"):
        gorunen = df[df["durum"].isin(["Müşavir düzeltti", "Müşteri cevapladı"])]

    tablo = pd.DataFrame({
        "sira": gorunen["sira"],
        "Tarih": gorunen["tarih"].dt.date,
        "Açıklama": gorunen["aciklama"],
        "Tutar": gorunen["tutar"],
        "Kayıt": gorunen["nihai"].map(ETIKET),
        "Güven": gorunen["guven"],
        "Kaynak": gorunen["kaynak"].map(KAYNAK_ADLARI),
        "Durum": gorunen["durum"],
        "Neden": gorunen["neden"],
    })
    duzenlenen = st.data_editor(
        tablo, hide_index=True, use_container_width=True, key=f"editor_{s.surum}",
        disabled=[c for c in tablo.columns if c != "Kayıt"],
        column_config={
            "sira": st.column_config.NumberColumn("#", width="small"),
            "Tutar": st.column_config.NumberColumn("Tutar (TL)", format="%.2f"),
            "Kayıt": st.column_config.SelectboxColumn("Kayıt önerisi (değiştirilebilir)",
                                                      options=list(ETIKET.values()), required=True, width="medium"),
            "Güven": st.column_config.ProgressColumn("Güven", min_value=0, max_value=100, format="%d%%"),
            "Neden": st.column_config.TextColumn("Neden bu öneri?", width="large"),
        },
    )
    degisen = duzenlenen[duzenlenen["Kayıt"] != tablo["Kayıt"]]
    if st.button(f"Düzeltmeleri kaydet ve öğren ({len(degisen)})", type="primary", disabled=degisen.empty):
        ornekler = []
        for _, r in degisen.iterrows():
            kat = ETIKETTEN[r["Kayıt"]]
            s.manuel[int(r["sira"])] = kat
            ornekler.append((r["Açıklama"], float(r["Tutar"]), kat))
        ogret(ornekler)
        s.oneriler = hesapla()
        s.surum += 1
        s.bilgi = f"{len(ornekler)} düzeltme kaydedildi. Benzer hareketler yeniden tahmin edildi."
        st.rerun()

# ---------------------------------------------------------------- Müşteriye sor
if sayfa == "Müşteriye sor":
    st.write("Model bir hareketten emin olmadığında müşteriye WhatsApp'tan butonlu bir soru gider. "
             "Bu demoda müşterinin yerine siz cevaplıyorsunuz. Cevap kayda yazılır ve model ondan öğrenir.")
    st.caption("Gizlilik: mesajda karşı tarafın adı, IBAN'ı ya da açıklama metni yer almaz; "
               "yalnızca tarih, tutar ve yön bulunur.")
    bekleyen = df[df["durum"] == "Sorulacak"]
    if s.get("anahtar") is not None and len(bekleyen):
        if st.button("Bütün soruları doğru cevaplarla yanıtla (demo kısayolu)"):
            dogru = dict(zip(s.anahtar["sira"], s.anahtar["kategori"]))
            ornekler = []
            for _, r in bekleyen.iterrows():
                kat = dogru[r["sira"]]
                s.cevaplar[r["sira"]] = kat
                s.sohbet.append((soru.soru_metni(r["tarih"], r["tutar"]), kategori_adi(kat)))
                ornekler.append((r["aciklama"], r["tutar"], kat))
            ogret(ornekler)
            s.oneriler = hesapla()
            st.rerun()
    if bekleyen.empty:
        st.info("Bekleyen soru yok.")
    for _, r in bekleyen.head(8).iterrows():
        with st.container(border=True):
            st.markdown(f'<div class="balon">{html.escape(soru.soru_metni(r["tarih"], r["tutar"]))}'
                        f'<small>Mali müşaviriniz · otomatik mesaj</small></div>', unsafe_allow_html=True)
            st.caption(f"Büronun gördüğü: {r['aciklama']} · model tahmini: {kategori_adi(r['oneri'])} (%{r['guven']})")
            secenekler = soru.secenekler(r["tutar"], r["oneri"], r["guven"] / 100)
            kolonlar = st.columns(len(secenekler))
            for kol, kat in zip(kolonlar, secenekler):
                if kol.button(kisa_ad(kat), key=f"cevap_{r['sira']}_{kat}", use_container_width=True):
                    cevapla(r, kat)
                    st.rerun()
    if len(bekleyen) > 8:
        st.caption(f"{len(bekleyen) - 8} soru daha bekliyor.")
    if s.sohbet:
        st.subheader("Gelen cevaplar")
        for mesaj, cevap in reversed(s.sohbet[-10:]):
            st.markdown(f'<div class="balon">{html.escape(mesaj)}</div>'
                        f'<div class="cevap">{html.escape(cevap)}</div>', unsafe_allow_html=True)

# ---------------------------------------------------------------- Faturalar
if sayfa == "Faturalar":
    if not s.faturalar:
        st.info("e-Fatura yüklenmedi.")
    else:
        eslesen = {no: sira for no, sira in zip(df["fatura_no"], df["sira"]) if no}
        st.dataframe(pd.DataFrame([{
            "Fatura No": f.no,
            "Tarih": f.tarih,
            "Tür": "Alış" if f.alis_mi(s.vkn) else "Satış",
            "Karşı taraf": f.karsi_taraf(s.vkn),
            "Matrah": f.matrah,
            "KDV": f.kdv,
            "Toplam": f.toplam,
            "Banka eşleşmesi": f"Hareket #{eslesen[f.no]}" if f.no in eslesen else "Ödeme bulunamadı",
        } for f in s.faturalar]), hide_index=True, use_container_width=True)
        st.caption("Alış faturasının kalemlerine göre gider hesabı seçilir (mal: 153, hizmet: 770, reklam: 760).")

# ---------------------------------------------------------------- Yevmiye fişleri
if sayfa == "Yevmiye fişleri":
    satirlar, no = [], 1
    for f in s.faturalar:
        satirlar += fis.fatura_fisi(no, f, s.vkn)
        no += 1
    for _, r in df[df["durum"] != "Sorulacak"].iterrows():
        satirlar += fis.banka_fisi(no, r["tarih"], r["aciklama"], r["tutar"], r["nihai"])
        no += 1
    yevmiye = pd.DataFrame(satirlar)
    if yevmiye.empty:
        st.info("Henüz fiş yok.")
    else:
        b, a = yevmiye["Borç"].sum(), yevmiye["Alacak"].sum()
        k1, k2, k3 = st.columns(3)
        k1.metric("Fiş sayısı", no - 1)
        k2.metric("Borç toplamı", f"{tl(b)} TL")
        k3.metric("Alacak toplamı", f"{tl(a)} TL")
        if fis.dengeli(satirlar):
            st.success("Borç ve alacak toplamları eşit.")
        else:
            st.error("Borç ve alacak toplamları tutmuyor.")
        if sorulacak:
            st.warning(f"{sorulacak} hareket müşteri cevabı beklediği için fişe alınmadı.")
        st.dataframe(yevmiye, hide_index=True, use_container_width=True)
        tampon = BytesIO()
        yevmiye.to_excel(tampon, index=False)
        st.download_button("Excel olarak indir", tampon.getvalue(), "yevmiye_fisleri.xlsx",
                           mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")

# ---------------------------------------------------------------- Kontroller
def tl_tablo(tablo: pd.DataFrame, sutunlar: list[str]) -> pd.DataFrame:
    """Tutar sütunlarını Türkçe biçimde (1.234,56) gösterir."""
    kopya = tablo.copy()
    for c in sutunlar:
        kopya[c] = kopya[c].map(tl)
    return kopya


if sayfa == "Kontroller":
    st.write("Beyanname öncesi ön kontroller. Yalnızca yüklenen e-faturalara ve banka hareketlerine bakar; "
             "muhasebe programındaki diğer kayıtları (kağıt faturalar, devreden KDV) görmez.")
    for b in kontrol.bulgular(s.faturalar, s.vkn, df):
        goster = {"uyari": st.warning, "bilgi": st.info, "tamam": st.success}[b["seviye"]]
        goster(f"**{b['baslik']}**  \n{b['ayrinti']}")

    if not s.faturalar:
        st.info("KDV ve Ba-Bs kontrolleri için e-fatura yükleyin.")
    else:
        st.subheader("KDV özeti")
        ozet = kontrol.kdv_ozeti(s.faturalar, s.vkn)
        tutar_sutunlari = [c for c in ozet.columns if c not in ("ay", "Dönem")]
        st.dataframe(tl_tablo(ozet.drop(columns="ay"), tutar_sutunlari), hide_index=True, use_container_width=True)
        st.caption("Ödenecek KDV = Hesaplanan KDV (satışlar, 391) − İndirilecek KDV (alışlar, 191). "
                   "Fatura tarihine göre gruplanır; önceki aydan devreden KDV hesaba katılmaz.")

        karsilastirma = kontrol.kdv_karsilastir(ozet, df)
        if not karsilastirma.empty:
            st.subheader("Bankadan ödenen KDV ile karşılaştırma")
            st.dataframe(tl_tablo(karsilastirma, ["Faturalardan hesaplanan", "Bankadan ödenen", "Fark"]),
                         hide_index=True, use_container_width=True)
            st.caption("Fark çıkması tek başına hata değildir: yüklenmemiş faturalar, devreden KDV ya da tevkifat "
                       "farka yol açar. Büyük farklar beyannameden önce incelenmeli.")

        st.subheader("Ba-Bs bildirimi")
        st.write(f"Aynı firmayla bir ayda KDV hariç {tl(kontrol.BABS_ESIGI)} TL ve üzeri alışlar Form Ba'da, "
                 "satışlar Form Bs'de bildirilir. Son gün izleyen ayın sonudur.")
        babs = kontrol.babs_listesi(s.faturalar, s.vkn)
        if babs.empty:
            st.success("Bildirim sınırını aşan firma yok.")
        else:
            st.dataframe(tl_tablo(babs, ["KDV hariç tutar"]), hide_index=True, use_container_width=True)
        st.caption("Eşik genel kuraldır; güncel tutarı GİB duyurularından kontrol edin.")

# ---------------------------------------------------------------- Müşteri raporu
if sayfa == "Müşteri raporu":
    donem_adi = rapor.donem(df)
    st.subheader(f"{s.sirket} · {donem_adi}")
    st.caption("İşletme sahibine gönderilecek aylık özet. Aynı veriden üretilir; muhasebeciye ek iş çıkarmaz.")
    nakit = rapor.nakit_ozeti(df)
    n1, n2 = st.columns(2)
    n3, n4 = st.columns(2)
    n1.metric("Giren (TL)", tl_kisa(nakit["giris"]), help=f"{tl(nakit['giris'])} TL")
    n2.metric("Çıkan (TL)", tl_kisa(nakit["cikis"]), help=f"{tl(nakit['cikis'])} TL")
    n3.metric("Net akış (TL)", ("+" if nakit["net"] >= 0 else "") + tl_kisa(nakit["net"]),
              help=f"{tl(nakit['net'])} TL")
    n4.metric("Hareket sayısı", nakit["hareket"])

    def yatay_cubuk(tablo: pd.DataFrame, renk: str):
        """En büyükten küçüğe sıralı, etiketleri kesilmeyen yatay çubuk grafik."""
        return (alt.Chart(tablo).mark_bar(color=renk, cornerRadiusEnd=3)
                .encode(x=alt.X("Tutar:Q", title="TL", axis=alt.Axis(format=",.0f")),
                        y=alt.Y("Tür:N", sort="-x", title=None, axis=alt.Axis(labelLimit=220)),
                        tooltip=["Tür", alt.Tooltip("Tutar:Q", format=",.2f")])
                .properties(height=alt.Step(26)))

    gider = rapor.dagilim(df, "cikis")
    sol, sag = st.columns(2)
    with sol:
        st.markdown("**Para nereye gitti?**")
        st.altair_chart(yatay_cubuk(gider, "#C0504D"), use_container_width=True)
    with sag:
        st.markdown("**Para nereden geldi?**")
        st.altair_chart(yatay_cubuk(rapor.dagilim(df, "giris"), "#4F8A5B"), use_container_width=True)

    st.markdown("**Ay içinde nakit akışı** (ay başına göre birikimli net)")
    st.line_chart(rapor.gunluk_akis(df)[["Dönem içi net"]], height=260)

    st.markdown("**En büyük 5 gider**")
    st.dataframe(tl_tablo(rapor.en_buyuk_giderler(df), ["Tutar"]), hide_index=True, use_container_width=True)

    odenecek = None
    if s.faturalar:
        kdv = kontrol.kdv_ozeti(s.faturalar, s.vkn)
        if not kdv.empty:
            odenecek = float(kdv["Ödenecek KDV"].iloc[-1])
    st.markdown("**Müşteriye gönderilecek özet**")
    st.text_area("Özet metni", rapor.ozet_metni(s.sirket, donem_adi, nakit, gider, odenecek),
                 height=300, label_visibility="collapsed")
    st.caption("WhatsApp ya da e-postaya kopyalanabilir. Karşı taraf adları gizlilik için metne eklenmez.")

# ---------------------------------------------------------------- Nakit tahmini
if sayfa == "Nakit tahmini":
    veri = nakit_tahmini.birlestir(s.gecmis if s.get("gecmis_ayni_sirket", True) else None, df)
    try:
        tahmin = nakit_tahmini.tahmin_et(veri)
    except ValueError as hata:
        st.info(f"{hata} Kendi dosyalarınızla çalışıyorsanız aynı şirketin geçmiş aylarına ait "
                "etiketli hareketleri de yükleyin (kenar çubuğu: 'Geçmiş etiketli hareketler').")
        tahmin = None

    if tahmin:
        hedef = ay_adi(tahmin["hedef_ay"])
        st.subheader(f"{s.sirket} · {hedef} nakit akışı tahmini")
        st.caption(f"{', '.join(ay_adi(a) for a in tahmin['kullanilan_aylar'])} hareketlerindeki rutin işlemlerden "
                   f"hesaplandı. Müşteri cevabı bekleyen {sorulacak} hareket hesaba katılmadı.")

        bakiyeler = s.hareketler.sort_values("tarih", kind="stable").get("bakiye")
        baslangic = float(bakiyeler.dropna().iloc[-1]) if bakiyeler is not None and bakiyeler.notna().any() else None
        egri = nakit_tahmini.bakiye_egrisi(tahmin, baslangic or 0.0)

        t1, t2 = st.columns(2)
        t3, t4 = st.columns(2)
        t1.metric("Tahmini giriş (TL)", tl_kisa(tahmin["giris"]), help=f"{tl(tahmin['giris'])} TL")
        t2.metric("Tahmini çıkış (TL)", tl_kisa(tahmin["cikis"]), help=f"{tl(tahmin['cikis'])} TL")
        t3.metric("Net akış (TL)", ("+" if tahmin["net"] >= 0 else "") + tl_kisa(tahmin["net"]),
                  help=f"Kötü senaryo: {tl(tahmin['net_kotu'])} TL · İyi senaryo: {tl(tahmin['net_iyi'])} TL")
        if baslangic is not None:
            t4.metric("Ay sonu bakiye (TL)", tl_kisa(egri["Tahmini bakiye"].iloc[-1]),
                      help=f"Bu ayın son bakiyesi {tl(baslangic)} TL'den başlanarak hesaplandı.")
        else:
            t4.metric("Ay sonu bakiye", "Bilinmiyor", help="Ekstrede 'Bakiye' sütunu yoksa başlangıç bakiyesi bilinemez.")

        ozet = nakit_tahmini.ozet_cumlesi(tahmin, baslangic, egri if baslangic is not None else None)
        (st.warning if baslangic is not None and egri["Tahmini bakiye"].min() < 0 else st.info)(ozet)
        st.caption(f"Senaryo aralığı: en kötü ayların tekrarı halinde net {tl(tahmin['net_kotu'])} TL, "
                   f"en iyi ayların tekrarı halinde {tl(tahmin['net_iyi'])} TL.")

        baslik = "Tahmini günlük bakiye" if baslangic is not None else "Ay başına göre birikimli değişim"
        st.markdown(f"**{baslik}**")
        cizgi = (alt.Chart(egri).mark_line(point=True, color="#3B6EA8")
                 .encode(x=alt.X("Tarih:T", title=None, axis=alt.Axis(format="%d.%m")),
                         y=alt.Y("Tahmini bakiye:Q", title="TL", axis=alt.Axis(format=",.0f")),
                         tooltip=[alt.Tooltip("Tarih:T", format="%d.%m.%Y"),
                                  alt.Tooltip("Tahmini bakiye:Q", format=",.2f")]))
        sifir = alt.Chart(pd.DataFrame({"y": [0]})).mark_rule(color="#C0504D", strokeDash=[4, 4]).encode(y="y:Q")
        st.altair_chart((cizgi + sifir).properties(height=280), use_container_width=True)

        st.markdown("**Kalem kalem tahmin**")
        kalemler = tahmin["kalemler"]
        st.dataframe(pd.DataFrame({
            "Tür": kalemler["Tür"],
            "Yön": kalemler["Yön"],
            "Tahmin (TL)": kalemler["Tahmin"].abs().map(tl),
            "Aralık (TL)": [f"{tl(min(abs(a), abs(b)))} – {tl(max(abs(a), abs(b)))}"
                            for a, b in zip(kalemler["Kötü senaryo"], kalemler["İyi senaryo"])],
            "Güven": kalemler["Güven"],
            "Dayanak": kalemler["Dayanak"],
        }), hide_index=True, use_container_width=True)
        if tahmin["duzensiz"]:
            st.caption("Düzensiz olduğu için tahmine katılmayanlar: " + ", ".join(tahmin["duzensiz"]))

        with st.expander("Bu tahmin ne kadar güvenilir? (geçmişe dönük test)"):
            test = nakit_tahmini.geriye_donuk_test(veri)
            if test is None:
                st.write("Geçmişe dönük test için en az 3 aylık veri gerekiyor.")
            else:
                st.write(f"Aynı yöntemle **{ay_adi(test['ay'])}** ayı, ondan önceki aylarla tahmin edildi ve "
                         "gerçekleşenle karşılaştırıldı.")
                g1, g2 = st.columns(2)
                g1.metric("Giriş tahmininin sapması", f"%{test['giris_sapma'] * 100:.0f}",
                          help=f"Tahmin {tl(test['tahmin']['giris'])} TL, gerçekleşen {tl(test['gercek_giris'])} TL")
                g2.metric("Çıkış tahmininin sapması", f"%{test['cikis_sapma'] * 100:.0f}",
                          help=f"Tahmin {tl(test['tahmin']['cikis'])} TL, gerçekleşen {tl(test['gercek_cikis'])} TL")
                st.dataframe(tl_tablo(test["tablo"], ["Tahmin", "Gerçekleşen", "Fark"]),
                             hide_index=True, use_container_width=True)
                st.caption("Sapmanın büyük kısmı tutarı her ay değişen kalemlerden gelir (tedarikçi ödemeleri, "
                           "tahsilatlar). Kira, SGK ve kredi gibi sabit kalemler neredeyse tam tutar.")

# ---------------------------------------------------------------- Doğruluk
if sayfa == "Doğruluk":
    if s.get("anahtar") is None:
        st.info("Doğruluk ölçümü için cevap anahtarı gerekir; şu an yalnızca örnek veride var.")
    else:
        ilk = olcum.degerlendir(s.ilk_oneriler.rename(columns={"oneri": "kategori"}), s.anahtar)
        simdi = olcum.degerlendir(df.assign(kategori=df["nihai"],
                                            kaynak=df["durum"].map(lambda d: "belirsiz" if d == "Sorulacak" else "x")),
                                  s.anahtar)
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Otomatik önerilerin doğruluğu", f"%{ilk['otomatik_dogruluk'] * 100:.1f}",
                  help="Asistanın soru sormadan karar verdiği hareketlerde doğru tür oranı (ilk tahmin).")
        m2.metric("Otomatik karar oranı", f"%{ilk['otomatik_oran'] * 100:.0f}",
                  help="Hareketlerin yüzde kaçında asistan soru sormadan karar verdi.")
        m3.metric("İlk tahminde soru gereken", ilk["sorulacak"])
        m4.metric("Cevaplar ve düzeltmelerden sonra", f"%{simdi['genel_dogruluk'] * 100:.1f}",
                  help="Müşteri cevapları ve müşavir düzeltmeleri uygulandıktan sonra bütün hareketlerde doğruluk.")
        st.warning("Bu sonuçlar sentetik veriyle ölçüldü ve gerçek banka verisinde daha düşük çıkması beklenir. "
                   "Güvenilir ölçüm için bir uzmanın etiketlediği anonim gerçek veri kullanılmalı.")
        sol, sag = st.columns(2)
        sol.subheader("İşlem türüne göre (ilk tahmin)")
        sol.dataframe(ilk["kategori_tablosu"], use_container_width=True)
        sag.subheader("Hatalı ilk tahminler")
        hatalar = ilk["hatalar"].merge(s.hareketler[["sira", "aciklama"]], on="sira")
        sag.dataframe(pd.DataFrame({
            "#": hatalar["sira"], "Açıklama": hatalar["aciklama"],
            "Tahmin": hatalar["kategori"].map(kategori_adi), "Doğrusu": hatalar["kategori_dogru"].map(kategori_adi),
            "Soruldu mu": hatalar["kaynak"].eq("belirsiz").map({True: "Evet", False: "Hayır"}),
        }), hide_index=True, use_container_width=True)
        with st.expander("Karışıklık matrisi"):
            st.dataframe(ilk["karisiklik"], use_container_width=True)

# ---------------------------------------------------------------- Nasıl çalışır
if sayfa == "Nasıl çalışır?":
    st.markdown("""
Her banka hareketi için dört adım sırayla denenir; ilk sonuç veren kazanır:

1. **e-Fatura eşleşmesi.** Hareketin tutarı bir faturanın genel toplamına eşitse ve açıklamada firmanın adı
   geçiyorsa, hareket o faturanın ödemesi ya da tahsilatıdır (320 Satıcılar / 120 Alıcılar).
2. **Kurallar.** "SGK", "MAAŞ", "KİRA", "KOMİSYON" gibi kesin ifadeler doğrudan ilgili hesaba gider.
3. **Önceki cevaplar.** Müşavir bir hareketi düzelttiyse ya da müşteri bir soruya cevap verdiyse,
   aynı kişiye/firmaya giden sonraki hareketler aynı şekilde kaydedilir.
4. **Makine öğrenmesi.** Geçmiş aylarda kaydedilmiş hareketlerden öğrenen bir model (TF-IDF + lojistik
   regresyon) türü tahmin eder ve kararında etkili olan kelimeleri gösterir. Model %55'ten az eminse
   hareket **müşteriye sorulur**.

Onaylanan her hareketten çift taraflı bir yevmiye fişi oluşturulur ve Excel'e aktarılabilir.
""")
