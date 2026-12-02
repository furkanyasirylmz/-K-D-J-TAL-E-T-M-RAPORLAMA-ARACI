import re
from io import StringIO
import pandas as pd
import streamlit as st

st.title("Dijital Eğitim Raporlama Aracı")
st.write("Yeni CSV dosyanızı yükleyin ve tarih aralığını seçerek raporu alın.")

uploaded_file = st.file_uploader("CSV dosyanızı yükleyin", type=["csv"])


def decode_csv_bytes(raw_bytes: bytes):
    for enc in ("utf-8-sig", "utf-8", "cp1254", "iso-8859-9", "latin1"):
        try:
            return raw_bytes.decode(enc), enc
        except UnicodeDecodeError:
            continue
    return None, None


def normalize_tr_datetime(x):
    if pd.isna(x):
        return None
    s = str(x).strip().replace("\xa0", " ")
    if not s or s == "-":
        return None

    s = (
        s.replace("ÖÖ", "AM")
        .replace("ÖS", "PM")
        .replace("öğleden önce", "AM")
        .replace("öğleden sonra", "PM")
        .replace("öö", "AM")
        .replace("ös", "PM")
    )
    s = re.sub(r"^[A-Za-zÇĞİÖŞÜçğıöşü\s]+,\s*", "", s)

    tr_months = {
        "ocak": "01", "şubat": "02", "mart": "03", "nisan": "04",
        "mayıs": "05", "haziran": "06", "temmuz": "07", "ağustos": "08",
        "eylül": "09", "ekim": "10", "kasım": "11", "aralık": "12",
    }

    m = re.match(
        r"^\s*(?P<gun>\d{1,2})\s+(?P<ay>[A-Za-zÇĞİÖŞÜçğıöşü]+)\s+(?P<yil>\d{4}),\s*"
        r"(?P<saat>\d{1,2}:\d{2}(?::\d{2})?)\s*(?P<ampm>(AM|PM))?\s*$",
        s,
        flags=re.I,
    )
    if m:
        day = int(m.group("gun"))
        mon_num = tr_months.get(m.group("ay").lower())
        year = m.group("yil")
        timepart = m.group("saat")
        ampm = m.group("ampm")

        if mon_num:
            iso_like = f"{year}-{mon_num}-{day:02d} {timepart}"
            if ampm:
                iso_like += f" {ampm.upper()}"
            return iso_like

    return s


def parse_datetime_series(series: pd.Series):
    tmp = series.apply(normalize_tr_datetime)
    formats = [
        "%Y-%m-%d %I:%M:%S %p",
        "%Y-%m-%d %I:%M %p",
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
    ]
    dt = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    for fmt in formats:
        mask = dt.isna() & tmp.notna()
        if mask.any():
            dt.loc[mask] = pd.to_datetime(tmp.loc[mask], format=fmt, errors="coerce")

    mask = dt.isna() & tmp.notna()
    if mask.any():
        dt.loc[mask] = pd.to_datetime(tmp.loc[mask], errors="coerce", dayfirst=True)

    return dt, tmp


def convert_to_seconds(time_val) -> int:
    if pd.isna(time_val):
        return 0
    s = str(time_val).strip()
    if not s or s == "-":
        return 0

    if ":" in s:
        parts = [p.strip() for p in s.split(":")]
        try:
            nums = [int(float(p)) for p in parts]
            if len(nums) == 3:
                h, m, sec = nums
                return h * 3600 + m * 60 + sec
            if len(nums) == 2:
                m, sec = nums
                return m * 60 + sec
        except ValueError:
            return 0

    total = 0
    h_match = re.search(r"(\d+)\s*(?:sa|saat|h)", s, flags=re.I)
    m_match = re.search(r"(\d+)\s*(?:dk|dakika|m)", s, flags=re.I)
    s_match = re.search(r"(\d+)\s*(?:sn|saniye|s)", s, flags=re.I)
    if h_match:
        total += int(h_match.group(1)) * 3600
    if m_match:
        total += int(m_match.group(1)) * 60
    if s_match:
        total += int(s_match.group(1))
    return total


if uploaded_file is not None:
    decoded_text, used_encoding = decode_csv_bytes(uploaded_file.getvalue())
    if decoded_text is None:
        st.error("Dosya karakter kodlaması okunamadı.")
        st.stop()

    try:
        df = pd.read_csv(
            StringIO(decoded_text),
            sep=";",
            on_bad_lines="skip",
            skipinitialspace=True,
        )
        st.success(f"Dosya başarıyla yüklendi ve okundu ({used_encoding}).")

        df.columns = df.columns.str.strip()

        if "Ad" in df.columns and "Soyad" in df.columns:
            ad_soyad = (
                df["Ad"].fillna("").astype(str).str.strip()
                + " "
                + df["Soyad"].fillna("").astype(str).str.strip()
            ).str.strip()
            if "Ad Soyad" in df.columns:
                df["Ad Soyad"] = df["Ad Soyad"].fillna("").astype(str).str.strip()
                df["Ad Soyad"] = df["Ad Soyad"].where(df["Ad Soyad"].ne(""), ad_soyad)
            else:
                df["Ad Soyad"] = ad_soyad

        incoming_to_target = {
            "Ad Soyad": "Ad Soyad",
            "Ad Soyad.1": "Ad Soyad",
            "Katılımcı Adı": "Ad Soyad",
            "Eğitim Adı": "Eğitim Adı",
            "Etkinlik Adı": "Eğitim Adı",
            "Eğitim/Konu": "Eğitim Adı",
            "Kategori": "Kategori",
            "Eğitim Kategorisi": "Kategori",
            "Etkinlik Kategorisi": "Kategori",
            "Kayıt Tarihi": "Kayıt Tarihi",
            "Etkinlik Kayıt Tarihi": "Kayıt Tarihi",
            "Tarih": "Kayıt Tarihi",
            "Tarih/Saat": "Kayıt Tarihi",
            "Tamamlanma Durumu": "Tamamlanma Durumu",
            "Etkinlik Tamamlanma Durumu": "Tamamlanma Durumu",
            "Durum": "Tamamlanma Durumu",
            "Eğitimde Geçirilen Süre": "Eğitimde Geçirilen Süre",
            "Etkinlikte Harcanan Zaman": "Eğitimde Geçirilen Süre",
            "Süre": "Eğitimde Geçirilen Süre",
        }

        if "Ad Soyad.1" in df.columns and "Ad Soyad" in df.columns:
            ad1 = df["Ad Soyad.1"].fillna("").astype(str).str.strip()
            ad0 = df["Ad Soyad"].fillna("").astype(str).str.strip()
            df["Ad Soyad"] = ad0.where(ad0.ne(""), ad1)

        available_map = {
            c: incoming_to_target[c]
            for c in df.columns
            if c in incoming_to_target and c != "Ad Soyad.1"
        }
        if available_map:
            df = df.rename(columns=available_map)

        target_to_internal_alias = {
            "Kayıt Tarihi": "Etkinlik Kayıt Tarihi",
            "Eğitim Adı": "Etkinlik Adı",
            "Kategori": "Etkinlik Kategorisi",
            "Tamamlanma Durumu": "Etkinlik Tamamlanma Durumu",
            "Eğitimde Geçirilen Süre": "Etkinlikte Harcanan Zaman",
        }
        for src, alias in target_to_internal_alias.items():
            if src in df.columns:
                df[alias] = df[src]

        if "Etkinlik Kayıt Tarihi" in df.columns:
            parsed_dt, raw_tmp = parse_datetime_series(df["Etkinlik Kayıt Tarihi"])
            df["Etkinlik Kayıt Tarihi"] = parsed_dt

            unparsed_mask = df["Etkinlik Kayıt Tarihi"].isna() & raw_tmp.notna()
            if unparsed_mask.any():
                kalan = raw_tmp[unparsed_mask].head(5).tolist()
                st.warning(f"Tarih formatı çözülemeyen kayıt örnekleri: {kalan}")

            years = sorted(
                df["Etkinlik Kayıt Tarihi"].dt.year.dropna().unique().astype(int).tolist()
            )
            if not years:
                st.error("Geçerli hiçbir kayıt tarihi çözümlenemedi.")
                st.stop()

            months = {
                1: "Ocak", 2: "Şubat", 3: "Mart", 4: "Nisan", 5: "Mayıs", 6: "Haziran",
                7: "Temmuz", 8: "Ağustos", 9: "Eylül", 10: "Ekim", 11: "Kasım", 12: "Aralık",
            }

            col1, col2 = st.columns(2)
            with col1:
                selected_year = st.selectbox("Yıl Seçin", options=years, index=len(years) - 1)
            with col2:
                all_months_option = "Tüm Aylar"
                month_options = list(months.values())
                selected_months = st.multiselect(
                    "Ay Seçin",
                    options=[all_months_option] + month_options,
                    default=[all_months_option],
                )

            if all_months_option in selected_months:
                selected_month_numbers = list(months.keys())
                donem_etiketi = all_months_option
            else:
                selected_month_numbers = [
                    num for num, name in months.items() if name in selected_months
                ]
                donem_etiketi = ", ".join(selected_months) if selected_months else "Yok"

            if st.button("Rapor Oluştur"):
                df_filtered = df[
                    (df["Etkinlik Kayıt Tarihi"].dt.year == selected_year)
                    & (df["Etkinlik Kayıt Tarihi"].dt.month.isin(selected_month_numbers))
                ].copy()

                if df_filtered.empty:
                    st.warning("Seçilen tarih aralığında veri bulunamadı.")
                else:
                    df_filtered = df_filtered.rename(
                        columns={
                            "Etkinlik Adı": "Eğitim Adı",
                            "Etkinlik Tamamlanma Durumu": "Tamamlanma Durumu",
                            "Etkinlikte Harcanan Zaman": "Harcanan Süre",
                        }
                    )

                    if "Ad Soyad" in df_filtered.columns:
                        df_filtered["Katılımcı Tam Adı"] = (
                            df_filtered["Ad Soyad"].fillna("").astype(str).str.strip()
                        )
                    else:
                        st.error("İsim sütunu bulunamadı. Dosyada 'Ad Soyad' bekleniyor.")
                        st.stop()

                    if "Harcanan Süre" not in df_filtered.columns:
                        st.error("Dosyada 'Etkinlikte Harcanan Zaman' sütunu bulunamadı.")
                        st.stop()

                    df_filtered = df_filtered[
                        df_filtered["Harcanan Süre"].astype(str).str.strip().ne("-")
                        & df_filtered["Harcanan Süre"].notna()
                    ].copy()

                    df_filtered["Harcanan Süre"] = df_filtered["Harcanan Süre"].apply(
                        convert_to_seconds
                    )

                    tamamlanan_egitim_baslik_sayisi = df_filtered[
                        df_filtered["Tamamlanma Durumu"] == "Tamamlandı"
                    ]["Eğitim Adı"].nunique()

                    devam_eden_egitim_baslik_sayisi = df_filtered[
                        df_filtered["Tamamlanma Durumu"] != "Tamamlandı"
                    ]["Eğitim Adı"].nunique()

                    tamamlanan_etkilesim_sayisi = df_filtered[
                        df_filtered["Tamamlanma Durumu"] == "Tamamlandı"
                    ].shape[0]

                    devam_eden_etkilesim_sayisi = df_filtered[
                        df_filtered["Tamamlanma Durumu"] != "Tamamlandı"
                    ].shape[0]

                    toplam_katilimci_sayisi = df_filtered["Katılımcı Tam Adı"].nunique()
                    toplam_saniye = int(df_filtered["Harcanan Süre"].sum())
                    toplam_saat = toplam_saniye // 3600
                    toplam_dakika = (toplam_saniye % 3600) // 60

                    st.markdown("---")
                    st.subheader(f"Eğitim İstatistikleri: {donem_etiketi} {selected_year}")

                    col1_m, col2_m = st.columns(2)
                    with col1_m:
                        st.metric("Tamamlanan Dijital Eğitim Sayısı", tamamlanan_egitim_baslik_sayisi)
                    with col2_m:
                        st.metric("Devam Eden Dijital Eğitim Sayısı", devam_eden_egitim_baslik_sayisi)

                    col3_m, col4_m = st.columns(2)
                    with col3_m:
                        st.metric("Tamamlanan Katılımcı Sayısı", tamamlanan_etkilesim_sayisi)
                    with col4_m:
                        st.metric("Devam Eden Katılımcı Sayısı", devam_eden_etkilesim_sayisi)

                    st.metric("Toplam Katılımcı Sayısı", toplam_katilimci_sayisi)
                    st.metric("Toplam Eğitim Süresi", f"{toplam_saat} saat {toplam_dakika} dakika")

                    st.markdown("---")
                    st.subheader("En Çok Tercih Edilen 25 Eğitim")

                    group_cols = (
                        ["Eğitim Adı", "Etkinlik Kategorisi"]
                        if "Etkinlik Kategorisi" in df_filtered.columns
                        else ["Eğitim Adı"]
                    )
                    top_25_egitim = (
                        df_filtered.groupby(group_cols, dropna=False)
                        .size()
                        .reset_index(name="Katılım Sayısı")
                        .sort_values(by="Katılım Sayısı", ascending=False)
                        .head(25)
                    )
                    st.dataframe(top_25_egitim)

                    st.markdown("---")
                    st.subheader("Filtrelenmiş Veri Tablosu")
                    column_order = [
                        "Eğitim Adı",
                        "Katılımcı Tam Adı",
                        "Etkinlik Kategorisi",
                        "Tamamlanma Durumu",
                        "Etkinlik Kayıt Tarihi",
                        "Harcanan Süre",
                    ]
                    column_order = [c for c in column_order if c in df_filtered.columns]
                    st.dataframe(df_filtered[column_order])

        else:
            st.error("Hata: Dosyanızdaki sütun başlıkları eşleşmiyor. Lütfen sütun başlıklarını kontrol edin.")

    except Exception as e:
        st.error(f"Dosya işlenirken bir hata oluştu: {e}")
        st.warning("Lütfen dosya formatının doğru olduğundan (noktalı virgül ile ayrılmış CSV) emin olun.")
