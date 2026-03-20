import streamlit as st
import requests
import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import koreanize_matplotlib
import hashlib, hmac, base64, time
from datetime import datetime, timedelta
from urllib.parse import urlencode

st.set_page_config(page_title="네이버 키워드 분석기", page_icon="🔍", layout="wide")

st.markdown("""
<div style="background:linear-gradient(135deg,#1a1a2e,#16213e);
            padding:20px 28px;border-radius:12px;margin-bottom:24px">
  <h1 style="color:#00d4aa;margin:0;font-size:28px">🔍 네이버 키워드 분석기</h1>
  <p style="color:#94a3b8;margin:6px 0 0">데이터랩 + 검색광고 API 기반 키워드 리서치 도구</p>
</div>
""", unsafe_allow_html=True)

# ── 사이드바 API 설정 ──────────────────────────────────────
with st.sidebar:
    st.markdown("### ⚙️ API 키 설정")
    client_id     = st.text_input("Naver Client ID",     type="password")
    client_secret = st.text_input("Naver Client Secret", type="password")
    customer_id   = st.text_input("광고 Customer ID",    value="3953082")
    access_license= st.text_input("광고 Access License", type="password")
    secret_key    = st.text_input("광고 Secret Key",     type="password")
    st.markdown("---")
    st.caption("API 키는 저장되지 않아요.\n매번 입력하거나 secrets 설정을 이용하세요.")

CATEGORIES = {
    "주방": "50000803", "가구/인테리어": "50000804",
    "패션의류": "50000000", "생활건강": "50000002",
    "스포츠/레저": "50000075", "디지털/가전": "50000006",
    "식품": "50000008", "뷰티": "50000001", "출산/육아": "50000005",
}

# ── 입력 폼 ───────────────────────────────────────────────
col1, col2, col3, col4 = st.columns([3, 2, 1.5, 1])
with col1:
    keyword = st.text_input("🔑 분석할 키워드", placeholder="예: 주방, 에어프라이어, 텀블러...")
with col2:
    cat_name = st.selectbox("📦 카테고리", list(CATEGORIES.keys()))
with col3:
    months = st.selectbox("📅 기간", [3, 6, 12], index=2, format_func=lambda x: f"{x}개월")
with col4:
    st.markdown("<br>", unsafe_allow_html=True)
    run = st.button("🔍 분석하기", use_container_width=True, type="primary")

# ── API 함수 ───────────────────────────────────────────────
def get_signature(ts, method, path, secret):
    msg = f"{ts}.{method}.{path}".encode()
    sig = hmac.new(secret.encode(), msg, digestmod=hashlib.sha256).digest()
    return base64.b64encode(sig).decode()

def get_related_keywords(kw, cid, lic, skey, custid):
    path = "/keywordstool"
    ts   = str(int(time.time() * 1000))
    sig  = get_signature(ts, "GET", path, skey)
    url  = f"https://api.naver.com{path}?" + urlencode({"hintKeywords": kw, "showDetail": "1"})
    res  = requests.get(url, headers={
        "Content-Type": "application/json; charset=UTF-8",
        "X-Timestamp": ts, "X-API-KEY": lic,
        "X-Customer": custid, "X-Signature": sig
    })
    res.raise_for_status()
    rows = []
    for item in res.json().get("keywordList", []):
        pc  = int(item["monthlyPcQcCnt"])     if str(item["monthlyPcQcCnt"]).isdigit()     else 5
        mob = int(item["monthlyMobileQcCnt"]) if str(item["monthlyMobileQcCnt"]).isdigit() else 5
        rows.append({"키워드": item["relKeyword"], "PC검색량": pc,
                     "모바일검색량": mob, "월간총검색량": pc+mob,
                     "경쟁정도": item.get("compIdx", "-")})
    df = pd.DataFrame(rows).sort_values("월간총검색량", ascending=False).head(20).reset_index(drop=True)
    df.index += 1
    return df

def get_search_trend(keywords, start, end, cid, csecret):
    groups = [{"groupName": k, "keywords": [k]} for k in keywords[:5]]
    res = requests.post(
        "https://openapi.naver.com/v1/datalab/search",
        headers={"X-Naver-Client-Id": cid, "X-Naver-Client-Secret": csecret,
                 "Content-Type": "application/json"},
        json={"startDate": start, "endDate": end, "timeUnit": "month", "keywordGroups": groups}
    )
    res.raise_for_status()
    return res.json().get("results", [])

# ── 분석 실행 ─────────────────────────────────────────────
if run:
    if not keyword:
        st.warning("⚠️ 키워드를 입력해주세요!")
        st.stop()
    if not all([client_id, client_secret, access_license, secret_key]):
        st.error("⚠️ 왼쪽 사이드바에서 API 키를 입력해주세요!")
        st.stop()

    end_date   = datetime.today().strftime("%Y-%m-%d")
    start_date = (datetime.today() - timedelta(days=months*30)).strftime("%Y-%m-%d")
    cat_id     = CATEGORIES[cat_name]

    # 연관 키워드
    with st.spinner("📌 연관 키워드 조회 중..."):
        try:
            df_kw = get_related_keywords(keyword, client_id, access_license, secret_key, customer_id)

            st.markdown(f"### 📋 TOP 20 연관 키워드 — *'{keyword}'* 기준")
            c1, c2, c3 = st.columns(3)
            c1.metric("총 연관 키워드", f"{len(df_kw)}개")
            c2.metric("TOP 키워드", df_kw.iloc[0]["키워드"])
            c3.metric("TOP 검색량", f"{df_kw.iloc[0]['월간총검색량']:,}")

            st.dataframe(df_kw.style.background_gradient(subset=["월간총검색량"], cmap="Blues")
                         .format({"PC검색량": "{:,}", "모바일검색량": "{:,}", "월간총검색량": "{:,}"}),
                         use_container_width=True, height=560)

            # 막대 그래프
            fig, ax = plt.subplots(figsize=(12, 6))
            top15 = df_kw.head(15)
            colors = sns.color_palette("Blues_r", len(top15))
            bars = ax.barh(top15["키워드"][::-1], top15["월간총검색량"][::-1], color=colors[::-1])
            for bar, val in zip(bars, top15["월간총검색량"][::-1]):
                ax.text(bar.get_width() + top15["월간총검색량"].max()*0.01,
                        bar.get_y() + bar.get_height()/2, f"{val:,}", va="center", fontsize=9)
            ax.set_title(f"TOP 15 연관 키워드 검색량 — '{keyword}'", fontsize=14, fontweight="bold")
            ax.grid(True, axis="x", alpha=0.3)
            plt.tight_layout()
            st.pyplot(fig)

        except Exception as e:
            st.error(f"❌ 연관 키워드 오류: {e}")
            df_kw = None

    # 트렌드 그래프
    with st.spinner("📈 트렌드 조회 중..."):
        try:
            top_kws = [keyword] + (list(df_kw["키워드"].head(4)) if df_kw is not None else [])
            top_kws = list(dict.fromkeys(top_kws))[:5]
            trend   = get_search_trend(top_kws, start_date, end_date, client_id, client_secret)

            if trend:
                st.markdown(f"### 📈 검색어 트렌드 — 최근 {months}개월")
                fig, ax = plt.subplots(figsize=(13, 5))
                colors = ["#00d4aa","#3b82f6","#f59e0b","#ec4899","#8b5cf6"]
                for i, r in enumerate(trend):
                    dates  = [d["period"][:7] for d in r["data"]]
                    ratios = [d["ratio"] for d in r["data"]]
                    ax.plot(dates, ratios, marker="o", markersize=4,
                            label=r["title"], color=colors[i], linewidth=2.5)
                ax.set_ylabel("검색 비율 (최대=100)")
                ax.legend(); ax.grid(True, alpha=0.3)
                plt.xticks(rotation=45); plt.tight_layout()
                st.pyplot(fig)

        except Exception as e:
            st.error(f"❌ 트렌드 오류: {e}")

    st.success(f"🎉 '{keyword}' 분석 완료!")
