# Türkiye şarj istasyonları listesi

EPDK lisanslı bütün ağların halka açık elektrikli araç şarj istasyonları. Her gece EPDK'nın açık web servisinden kendiliğinden yenilenir.

- **`istasyonlar.json`**: liste. `{"date", "brands", "rows": [[no, ad, ağ sırası, enlem, boylam, "CCS:2:180;Type2:1:22", adres], ...]}`. Sokette sıra: tür, adet, en yüksek güç (kW, 0: yazılmamış).
- **`durum.json`**: ağ başına istasyon sayısı ve son başarılı gün.
- **`guncelle.py`**: listeyi üreten betik. Test: `python3 test_guncelle.py`

Kaynak: Enerji Piyasası Düzenleme Kurumu (EPDK), [apigateway.epdk.gov.tr/sarjIstasyonlari](https://apigateway.epdk.gov.tr/sarjIstasyonlari). Bu depo EPDK'nın resmî yayını değildir; adlar okunur hale getirilir, konumu adresiyle uyuşmayan kayıtlar alınmaz. Fiyat ve doluluk bilgisi yoktur.
