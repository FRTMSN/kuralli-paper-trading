"""rapor/dogrulama_raporu.html üretir (dogrulama_gelistirme.json + dogrulama_muhur.json + data/ledger.csv)."""
from __future__ import annotations

import html
import json
from datetime import datetime

import pandas as pd

import dogrulama as d

FARKLAR = [
    ("Swing giriş", "Açılış fiyatı + %0,05 kayma", "09:30:05 piyasa emri; referans = o anki son işlem fiyatı"),
    ("Swing çıkış", "Açılış fiyatı − %0,05", "Açılış + 5 sn doğrulamalı piyasa emri (3 deneme)"),
    ("7B çıkış", "Kapanış fiyatı (MOC)", "15:50 piyasa emri (5 Ara'dan beri; paper MOC güvenilmez)"),
    ("ORB açığa satış", "S&P 100 hep ödünç alınabilir varsayılır", "Her gün Alpaca 'easy to borrow' kontrolü"),
    ("Düşüş freni", "5 gün sonra otomatik yeniden başlar", "Yeniden başlatma kullanıcı onayıyla"),
    ("Gün içi doğrulama", "Swing'de tutulan hisse dışlanmadı (strateji tek başına ölçüldü)", "Swing'de tutulan hisseye gün içi işlem açılmaz"),
    ("Günlük veri", "Yahoo (temettü+bölünme düzeltilmiş)", "Alpaca (adj=all) — aynı tanım, farklı sağlayıcı"),
    ("Bayat fiyat", "Yok (tarihsel veri)", "Girişte son fiyat 15 dk'dan eskiyse emir verilmez"),
]


def _y(x, ondalik=1, isaret=True):
    if x is None or (isinstance(x, float) and x != x):
        return "—"
    return f"{x*100:+.{ondalik}f}%" if isaret else f"{x*100:.{ondalik}f}%"


def _r(x):
    return "—" if x is None or (isinstance(x, float) and x != x) else f"{x:+.3f}R"


def _ok(x):
    return {True: '<b class="ok">✓</b>', False: '<b class="no">✗</b>', None: '<span class="na">yetersiz örnek</span>'}[x]


def _tablo(basliklar, satirlar):
    b = "".join(f"<th>{html.escape(str(h))}</th>" for h in basliklar)
    s = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in satirlar)
    return f"<table><tr>{b}</tr>{s}</table>"


def _ist_tablo(t):
    return _tablo(["İşlem", "Kazanma oranı", "Ort. kazanç", "Ort. kayıp", "BEKLENEN R", "Bootstrap %95",
                   "En iyi işlem hariç", "Yıllık getiri", "En büyük düşüş"],
                  [[t["islem"], _y(t["kazanma_orani"], 0, False), _r(t["ort_kazanc_r"]), _r(t["ort_kayip_r"]),
                    f"<b>{_r(t['beklenen_r'])}</b>", f"{_r(t['bootstrap95'][0])} … {_r(t['bootstrap95'][1])}",
                    _r(t["en_iyi_haric_r"]), _y(t["hesap"]["yillik_getiri"]), _y(t["hesap"]["max_dusus"])]])


def kayma_canli():
    yol = d.KOK / "data" / "ledger.csv"
    if not yol.exists():
        return "<p>Henüz canlı dolum yok.</p>"
    l = pd.read_csv(yol).dropna(subset=["kayma_yuzde"])
    if l.empty:
        return "<p>Henüz ölçülebilir dolum yok.</p>"
    l["bolum"] = l["strateji"].astype(str).str[0].map({"6": "swing", "7": "gun_ici"})
    varsayim = {"swing": 0.05, "gun_ici": 0.10}
    satir = []
    for b, g in l.groupby("bolum"):
        satir.append([b, len(g), f"{g['kayma_yuzde'].mean():+.3f}%", f"{g['kayma_yuzde'].median():+.3f}%",
                      f"{g['kayma_yuzde'].max():+.3f}%", f"{varsayim[b]:.2f}%",
                      '<b class="no">varsayımdan kötü</b>' if g["kayma_yuzde"].mean() > varsayim[b]
                      else '<b class="ok">varsayım içinde</b>'])
    tum = _tablo(["Bölüm", "Dolum", "Ort. kayma", "Medyan", "En kötü", "Backtest varsayımı", "Sonuç"], satir)
    detay = _tablo(["Zaman", "Hisse", "Strateji", "İşlem", "Referans", "Dolum", "Kayma"],
                   [[str(r.zaman)[:16], r.sembol, r.strateji, r.islem, r.emir_fiyati, f"{r.fiyat:.2f}",
                     f"{r.kayma_yuzde:+.3f}%"] for r in l.itertuples()])
    return (tum + "<p class='k'>Kayma = referans fiyat (sinyal/emir anındaki son işlem, ORB'de tetik) ile Alpaca "
            "dolumu arasındaki aleyhte fark; her dolumda data/ledger.csv'ye yazılır. Paper dolumları gerçek piyasayı "
            "tam yansıtmaz; az sayıda dolumla kesin sonuç çıkmaz.</p>" + detay)


def strateji_bolumu(st, v, muh, k):
    t = v["tum_donem"]
    m = t["maliyet"]
    wf = v["walk_forward"]
    ds = v["deflated_sharpe"]
    mc = t["mc_dusus"]
    parca = [f"<h2 id='{st}'>{st} · {html.escape(v['ad'])} — "
             + ('<span class="ok">KAPIDAN GEÇTİ</span>' if k["gecti"] else '<span class="no">KAPIDAN GEÇEMEDİ → KAPATILDI</span>')
             + "</h2>"]
    if k["nedenler"]:
        parca.append("<p><b>Neden:</b> " + "; ".join(map(html.escape, k["nedenler"])) + "</p>")
    if k["zayif"]:
        parca.append("<p class='uyari'><b>Zayıf işaretler:</b> " + "; ".join(map(html.escape, k["zayif"])) + "</p>")
    parca.append(f"<h3>Tüm geliştirme dönemi ({' … '.join(d.DONEM[v['bolum']]['gel'])}), bugünkü ayarlar</h3>")
    parca.append(_ist_tablo(t))
    parca.append("<h3>Örneklem içi / dışı ve walk-forward</h3>")
    parca.append(_tablo(["Dilim", "Yıllar", "İşlem", "Beklenen R"],
                        [["Örneklem içi (IS)", "–".join(map(str, v["is"]["yillar"])), v["is"]["islem"], _r(v["is"]["beklenen_r"])],
                         ["Örneklem dışı (OOS)", "–".join(map(str, v["oos"]["yillar"])), v["oos"]["islem"], _r(v["oos"]["beklenen_r"])],
                         ["Walk-forward birleşik OOS", f"{len(wf['dilimler'])} dilim", wf["oos_islem"],
                          f"<b>{_r(wf['oos_beklenen_r'])}</b> ({_r(wf['oos_bootstrap95'][0])} … {_r(wf['oos_bootstrap95'][1])})"]]))
    parca.append("<details><summary>Walk-forward dilimleri</summary>" + _tablo(
        ["Test yılı", "Eğitimde seçilen ayar", "Eğitim R", "Test R", "Test işlem"],
        [[s["yil"], html.escape(", ".join(f"{a}={b}" for a, b in s["secilen"].items())), _r(s["egitim_r"]),
          _r(s["test_r"]), s["test_islem"]] for s in wf["dilimler"]]) + "</details>")
    mh = muh["strateji"][st] if muh else None
    parca.append("<h3>Mühürlü test: Ocak–Kasım 2026 (tek kullanım)</h3>")
    if mh is None:
        parca.append("<p>Henüz açılmadı.</p>")
    elif mh["ist"]["islem"] == 0:
        parca.append("<p>Bu dönemde işlem yok.</p>")
    else:
        parca.append(_ist_tablo(mh["ist"]) + (f"<p>Kriter 3: {_ok(mh['kriter_3'])}</p>"))
    parca.append(f"<h3>Parametre hassasiyeti (plato): grid'in %{v['plato_orani']*100:.0f}'i kârlı (eşik %60)</h3>")
    parca.append("<details><summary>Grid tablosu</summary>" + _tablo(
        ["Ayar", "İşlem", "Beklenen R"],
        [[("<b>" if g["temel"] else "") + html.escape(", ".join(f"{a}={b}" for a, b in g["param"].items()))
          + (" (bugünkü)</b>" if g["temel"] else ""), g["islem"], _r(g["beklenen_r"])] for g in v["grid"]]) + "</details>")
    parca.append("<h3>Kontrol, çoklu test, maliyet, şans</h3>")
    parca.append(_tablo(["Ölçüm", "Değer", "Ne anlama geliyor"], [
        ["Rastgele kontrol (10 çalıştırma) R", f"{min(v['kontrol_r']):+.3f} … {max(v['kontrol_r']):+.3f}",
         f"Gerçek {_r(t['beklenen_r'])} hepsinden büyük olmalı: {_ok(v['kriter']['5_kontrol'])}"],
        ["Deflated Sharpe olasılığı", _y(ds.get("dsr"), 0, False),
         f"{ds.get('n_deneme')} deneme sonrası Sharpe'ın şanstan iyi olma olasılığı (yıllık Sharpe {ds.get('sharpe_yillik', 0):.2f}); ≥%95 güçlü"],
        ["İşlem başına gidiş-dönüş maliyet", _r(m.get("maliyet_r_islem_basi")),
         "Kaymanın R cinsinden bedeli (saha notu: hedeflenen hareket maliyetin birkaç katı olmalı)"],
        ["Maliyet 0 / 2× / 3×", f"{_r(m.get('sifir_maliyet'))} / {_r(m.get('kat2'))} / {_r(m.get('kat3'))}", "Maliyete dayanıklılık"],
        ["Başabaş kayma (her yönde)", _y(m.get("basabas_kayma"), 3, False),
         f"Varsayım {_y(m.get('varsayilan_kayma'), 2, False)}; canlı kayma bunu geçerse strateji zarar eder"],
        ["Monte Carlo en büyük düşüş", f"gerçek sıra {_y(mc.get('gercek_sira'))}, medyan {_y(mc.get('medyan'))}, kötü %5 {_y(mc.get('p95_kotu'))}",
         "İşlem sırası karıştırılınca düşüş ne kadar kötüleşebilir"],
        ["Bir hisse çıkarılınca R", f"{_r(t['loo_min'])} … {_r(t['loo_max'])}", "Sonuç tek hisseye mi bağlı"],
        ["Kârlı yıl oranı", _y(t["pozitif_yil_orani"], 0, False), "Zaman dilimlerine bölünce işaret korunuyor mu"],
        ["Fiyat bandına göre R", html.escape(", ".join(f"{a}: {b:+.3f}" for a, b in t["fiyat_bandi"].items())), "Ucuz/orta/pahalı hisselerde"],
    ]))
    parca.append("<details><summary>Yıllara göre beklenen R</summary>" + _tablo(
        ["Yıl", "Beklenen R", "İşlem"], [[y, _r(a), b] for y, (a, b) in t["yillara_gore"].items()]) + "</details>")
    return "\n".join(parca)


def yaz():
    gel = json.loads(d.GEL_JSON.read_text(encoding="utf-8"))
    muh = json.loads(d.MUHUR_JSON.read_text(encoding="utf-8")) if d.MUHUR_JSON.exists() else None
    karar = d.karar(gel, muh)
    ozet = _tablo(["Strateji", "1 Tüm dönem", "2 Walk-forward", "3 Mühürlü 2026", "4 Plato", "5 Kontrol",
                   "Beklenen R (tüm / OOS / 2026)", "KARAR"],
                  [[f"<a href='#{st}'>{st}</a> {html.escape(v['ad'])}", _ok(karar[st]["kriter"]["1_tum_donem"]),
                    _ok(karar[st]["kriter"]["2_walk_forward"]), _ok(karar[st]["kriter"]["3_muhur"]),
                    _ok(karar[st]["kriter"]["4_plato"]), _ok(karar[st]["kriter"]["5_kontrol"]),
                    f"{_r(v['tum_donem']['beklenen_r'])} / {_r(v['walk_forward']['oos_beklenen_r'])} / "
                    f"{_r(muh['strateji'][st]['ist']['beklenen_r']) if muh else '—'}",
                    '<b class="ok">AÇIK</b>' if karar[st]["gecti"] else '<b class="no">KAPALI</b>']
                   for st, v in gel["strateji"].items()])
    st_tam = gel["swing_tam"]
    son = _tablo(["Dönem", "İşlem", "Beklenen R", "Yıllık getiri", "En büyük düşüş", "SPY (aynı dönem)"],
                 [["2010–2025", st_tam["islem"], _r(st_tam["beklenen_r"]), _y(st_tam["hesap"]["yillik_getiri"]),
                   _y(st_tam["hesap"]["max_dusus"]), f"yıllık {_y(gel['spy']['yillik_getiri'])}, düşüş {_y(gel['spy']['max_dusus'])}"]]
                 + ([["Oca–Kas 2026 (mühürlü)", muh["swing_tam"]["islem"], _r(muh["swing_tam"]["beklenen_r"]),
                      "dönem " + _y(muh["swing_tam"]["hesap"]["yillik_getiri"]), _y(muh["swing_tam"]["hesap"]["max_dusus"]),
                      f"dönem {_y(muh['spy']['getiri'])}, düşüş {_y(muh['spy']['max_dusus'])}"]] if muh else []))
    gt = gel["gelecek_taramasi"]
    govde = f"""
<h1>Doğrulama raporu — kurallı paper trading</h1>
<p class="k">Üretildi: {datetime.now():%Y-%m-%d %H:%M} · config parmak izi (doğrulama anı) {gel['config_hash']} ·
Kaynak: trade-bot-starter "Doğrulama kontrol listesi". Eşikler ve grid sonuçlara bakılmadan önce
<code>docs/varyant_kaydi.md</code>'ye yazılıp commit edildi. Tüm R değerleri maliyet düşülmüş hâliyle.</p>
<h2>Karar tablosu</h2>{ozet}
<p class="k">Bir stratejinin açık kalması için 5 kriterin hepsi gerekir (yetersiz örneklemli kriter 3 karara katılmaz).
Kapanan stratejinin sermaye payı geçen stratejilere verilir.</p>
<h2>Kapıdan sonra kalan sistem: tüm sermaye swing'de (6A + 6B birlikte)</h2>{son}
<p class="uyari">Not: geçmişte bu sistem SPY'yi al-tut stratejisinin gerisinde kaldı. Kapıdan geçmek "SPY'yi yener"
anlamına gelmez; sadece beklenen getirinin maliyetlerden sonra pozitif ve şanstan ayırt edilebilir olduğunu gösterir.</p>
{"".join(strateji_bolumu(st, v, muh, karar[st]) for st, v in gel["strateji"].items())}
<h2>Geleceği görme (look-ahead) ve ileri doldurma taraması</h2>
<p>Kesme testi: göstergeler o güne kadarki veriyle yeniden hesaplandı ve tam veriyle karşılaştırıldı:
<b>{gt['kontrol_sayisi']} kontrol, {gt['fark_sayisi']} fark</b>. Kod taraması (geriye doldurma / interpolasyon / gelecek kaydırma):
{html.escape('; '.join(gt['kod_taramasi']) or 'bulgu yok')}. {html.escape(gt['not'])}</p>
<h2>Hayatta kalan yanlılığı</h2>
<p class="uyari">Evren bugünkü S&amp;P 100. 2010'dan bu yana endeksten çıkan ya da batan hisseler testte yok; bu geçmiş
sonuçları <b>iyimser</b> gösterir (özellikle uzun pozisyonlu swing için). Ücretsiz tarihsel üyelik verisi olmadığı için
düzeltilemedi. Mühürlü 2026 testi bu yanlılıktan büyük ölçüde etkilenmez (evren 2026 sonunda donduruldu, 11 ay).</p>
<h2>Canlı dolum kayması ve backtest varsayımı</h2>{kayma_canli()}
<h2>Backtest = canlı kod: farkların listesi</h2>
<p>Strateji kuralları (sinyal, adet, stop) backtest'te ve canlıda <b>aynı fonksiyonlar</b> (trader/swing.py, trader/gun_ici.py).
Farklar:</p>{_tablo(["Konu", "Backtest", "Canlı"], [[html.escape(a), html.escape(b), html.escape(c)] for a, b, c in FARKLAR])}
"""
    sayfa = f"""<!DOCTYPE html><html lang="tr"><head><meta charset="utf-8"><title>Doğrulama raporu</title>
<meta name="viewport" content="width=device-width,initial-scale=1"><style>
body{{font-family:system-ui,Segoe UI,sans-serif;max-width:1100px;margin:24px auto;padding:0 16px;color:#1b1f24;line-height:1.45}}
table{{border-collapse:collapse;margin:8px 0 14px;font-size:14px;width:100%}}
td,th{{border:1px solid #d0d7de;padding:5px 8px;text-align:left;vertical-align:top}} th{{background:#f3f5f7}}
.ok{{color:#1a7f37}} .no{{color:#cf222e}} .na{{color:#6e7781}} .k{{color:#57606a;font-size:13px}}
.uyari{{background:#fff8c5;border:1px solid #d4a72c;padding:8px 10px;border-radius:6px}}
h2{{margin-top:34px;border-bottom:2px solid #d0d7de;padding-bottom:4px}} details{{margin:6px 0}} code{{background:#f3f5f7;padding:1px 4px}}
</style></head><body>{govde}</body></html>"""
    d.RAPOR.write_text(sayfa, encoding="utf-8")
    print("yazıldı:", d.RAPOR)
    return karar


if __name__ == "__main__":
    yaz()
