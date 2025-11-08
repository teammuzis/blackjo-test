import os
import requests
import pandas as pd
import streamlit as st
import plotly.express as px

st.set_page_config(page_title="AI Bitcoin Trading Dashboard", layout="wide")
st.title("💹 AI Bitcoin Trading Dashboard")
st.markdown("자동매매 내역, 공포·탐욕지수, **실질 총자산 기준 수익률**을 시각화합니다.")

CSV_FILE = "trade_history.csv"

# -------------------------------
# 현재 BTC 가격 (KRW) 가져오기
# -------------------------------
def _get_price_from_upbit():
    url = "https://api.upbit.com/v1/ticker?markets=KRW-BTC"
    r = requests.get(url, timeout=5)
    r.raise_for_status()
    data = r.json()
    return float(data[0]["trade_price"])

def _get_price_from_bithumb_public():
    url = "https://api.bithumb.com/public/ticker/BTC_KRW"
    r = requests.get(url, timeout=5)
    r.raise_for_status()
    data = r.json()
    return float(data["data"]["closing_price"])

@st.cache_data(show_spinner=False, ttl=30)  # 30초 캐시
def get_current_btc_price_krw():
    # 1) python_bithumb (있으면 사용)
    try:
        import python_bithumb
        p = python_bithumb.get_current_price("BTC")
        if p and float(p) > 0:
            return float(p)
    except Exception:
        pass
    # 2) Upbit 퍼블릭 API
    try:
        return _get_price_from_upbit()
    except Exception:
        pass
    # 3) Bithumb 퍼블릭 API
    try:
        return _get_price_from_bithumb_public()
    except Exception as e:
        raise RuntimeError(f"모든 시세 API 호출 실패: {e}")

# -------------------------------
# CSV 확인 및 로드
# -------------------------------
if not os.path.exists(CSV_FILE):
    st.warning("⚠️ 아직 거래 내역 CSV 파일이 없습니다. 트레이딩 코드 실행 후 다시 확인해주세요.")
    st.stop()

df = pd.read_csv(CSV_FILE)

required_cols = {"datetime", "krw_balance", "btc_balance"}
missing = required_cols - set(df.columns)
if missing:
    st.error(f"❌ CSV에 필수 컬럼이 없습니다: {', '.join(sorted(missing))}")
    st.stop()

# datetime 처리 및 정리
df["datetime"] = pd.to_datetime(df["datetime"], errors="coerce")
df = df.dropna(subset=["datetime", "krw_balance", "btc_balance"], how="any")
df = df.sort_values("datetime").reset_index(drop=True)

# ------------------------------------
# 실시간 가격 반영 방식 선택(사이드바)
# ------------------------------------
st.sidebar.header("설정")
use_realtime = st.sidebar.toggle("실시간 BTC 시세로 평가(없으면 btc_price 컬럼 사용)", value=True)

# 과거 캔들별 체결가(백필)까지 반영하고 싶다면 CSV에 'btc_price' 로 기록해두고 체크 해제
if not use_realtime and "btc_price" not in df.columns:
    st.sidebar.info("CSV에 'btc_price' 컬럼이 없어 실시간 시세를 사용합니다.")
    use_realtime = True

# -------------------------------------------------
# 평가단가 소스 결정: 실시간 or CSV의 btc_price
# -------------------------------------------------
if use_realtime:
    try:
        current_price = get_current_btc_price_krw()
        df["btc_price_used"] = current_price
        price_label = f"(실시간) ₩{current_price:,.0f}"
    except Exception as e:
        st.error(f"BTC 시세 조회 실패: {e}")
        st.stop()
else:
    # CSV 기록가 사용
    df["btc_price_used"] = pd.to_numeric(df["btc_price"], errors="coerce")
    if df["btc_price_used"].isna().any():
        st.error("CSV의 'btc_price'에 결측치가 있어 평가가 불가능합니다. 실시간 시세 사용으로 전환하세요.")
        st.stop()
    price_label = "(CSV 기록가 사용)"

# ------------------------------------
# 총자산/수익률 계산 (평가손익 포함)
# ------------------------------------
df["total_asset"] = df["krw_balance"] + df["btc_balance"] * df["btc_price_used"]
initial_asset = df["total_asset"].iloc[0]
df["profit_rate"] = (df["total_asset"] / initial_asset - 1.0) * 100.0

# ------------------------------------
# 데이터 미리보기
# ------------------------------------
st.subheader("📊 Raw Data (최근 20개)")
st.caption(f"BTC 평가단가 {price_label}")
st.dataframe(df.tail(20), use_container_width=True)

# ------------------------------------
# 공포·탐욕지수
# ------------------------------------
if "fear_and_greed" in df.columns:
    st.subheader("😨 Fear and Greed Index Trend")
    fig_fng = px.line(
        df, x="datetime", y="fear_and_greed", markers=True,
        title="Fear & Greed Index Over Time"
    )
    st.plotly_chart(fig_fng, use_container_width=True)
    st.caption("Source: Alternative.me – Fear & Greed Index (api.alternative.me)")

# ------------------------------------
# 잔고 그래프 (KRW, BTC)
# ------------------------------------
col1, col2 = st.columns(2)

with col1:
    st.subheader("💰 KRW Balance")
    fig_krw = px.line(
        df, x="datetime", y="krw_balance", markers=True,
        title="KRW Balance Over Time (₩)"
    )
    st.plotly_chart(fig_krw, use_container_width=True)

with col2:
    st.subheader("🪙 BTC Balance")
    fig_btc = px.line(
        df, x="datetime", y="btc_balance", markers=True,
        title="BTC Balance Over Time (BTC)"
    )
    st.plotly_chart(fig_btc, use_container_width=True)

# ------------------------------------
# 총자산 및 수익률 그래프
# ------------------------------------
st.subheader("💼 Total Asset (₩) Over Time")
fig_asset = px.line(
    df, x="datetime", y="total_asset", markers=True,
    title="Total Evaluated Asset (KRW)"
)
st.plotly_chart(fig_asset, use_container_width=True)

st.subheader("📈 Profit Rate (%) Over Time")
fig_profit = px.line(
    df, x="datetime", y="profit_rate", markers=True,
    title="Cumulative Profit Rate (%)"
)
st.plotly_chart(fig_profit, use_container_width=True)

# ------------------------------------
# 요약 지표
# ------------------------------------
latest_profit = df["profit_rate"].iloc[-1]
delta_profit = (df["profit_rate"].iloc[-1] - df["profit_rate"].iloc[-2]) if len(df) > 1 else None
st.metric("현재 누적 수익률(평가손익 포함)", f"{latest_profit:.2f} %",
          delta=f"{delta_profit:.2f} %" if delta_profit is not None else None)

st.metric("현재 총자산(평가)", f"₩{df['total_asset'].iloc[-1]:,.0f}")
st.metric("현재 BTC 평가단가", f"{price_label}")

# ------------------------------------
# AI 판단 통계
# ------------------------------------
if "decision" in df.columns:
    st.subheader("🤖 AI Decision Statistics")
    decision_counts = df["decision"].value_counts(dropna=False).reset_index()
    decision_counts.columns = ["Decision", "Count"]
    fig_decision = px.pie(
        decision_counts, names="Decision", values="Count",
        title="Distribution of AI Trading Decisions",
        color_discrete_sequence=px.colors.qualitative.Pastel
    )
    st.plotly_chart(fig_decision, use_container_width=True)

# ------------------------------------
# 거래 로그
# ------------------------------------
st.subheader("🧾 Trade Execution Log (최근 10건)")
for _, row in df.tail(10).iterrows():
    dt = row["datetime"]
    decision = str(row.get("decision", "UNKNOWN")).upper()
    with st.expander(f"{dt} | {decision}"):
        st.write(f"**Reason:** {row.get('reason', 'No reason provided')}")
        st.write(f"**Fear & Greed Index:** {row.get('fear_and_greed', 'N/A')}")
        st.write(f"**KRW Balance:** ₩{row.get('krw_balance', 0):,.0f}")
        st.write(f"**BTC Balance:** {row.get('btc_balance', 0):.6f} BTC")
        st.write(f"**BTC Price Used:** ₩{row.get('btc_price_used', 0):,.0f}")
        st.write(f"**Action Result:** {row.get('action_result', 'N/A')}")

st.markdown("---")
st.caption("ⓒ 2025 JoCoding AI Trading Dashboard — Powered by Streamlit")
