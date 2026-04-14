from __future__ import annotations

from pathlib import Path
from collections import Counter
import unicodedata
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data_builder import main as build_data_templates

BASE_DIR = Path(__file__).parent
RACE_DATA_PATH = BASE_DIR / "data" / "g1_results_2015_2024.csv"
PEDIGREE_DATA_PATH = BASE_DIR / "data" / "pedigree_db.csv"

COLORS = {
    "self": "#1f3a93",
    "sire": "#cfe8ff",
    "dam": "#ffd8e1",
    "inbreed": "#ffd700",
}


def ensure_data() -> None:
    if not RACE_DATA_PATH.exists() or not PEDIGREE_DATA_PATH.exists():
        build_data_templates()


@st.cache_data
def load_race_data(file_mtime: float) -> pd.DataFrame:
    del file_mtime
    df = pd.read_csv(RACE_DATA_PATH).fillna("")
    df["year"] = pd.to_numeric(df["year"], errors="coerce").astype("Int64")
    df["rank"] = pd.to_numeric(df["rank"], errors="coerce").astype("Int64")
    return df


@st.cache_data
def load_pedigree_data(file_mtime: float) -> pd.DataFrame:
    del file_mtime
    df = pd.read_csv(PEDIGREE_DATA_PATH).fillna("")
    df["horse_name_normalized"] = df["horse_name"].astype(str).map(normalize_name)
    return df


def normalize_name(name: str) -> str:
    return unicodedata.normalize("NFKC", str(name)).strip()


def safe_text(value: object, default: str = "") -> str:
    if value is None or pd.isna(value):
        return default
    text = str(value).strip()
    if not text or text.lower() == "none":
        return default
    return text


def normalize_missing(value: object, default: str = "データなし") -> str:
    text = safe_text(value, "")
    return text if text else default


def get_pedigree_row(ped_df: pd.DataFrame, horse_name: str) -> dict[str, str]:
    normalized = normalize_name(horse_name)
    row = ped_df[ped_df["horse_name_normalized"] == normalized]
    if row.empty:
        return {
            "horse_name": horse_name,
            "sire": "Unknown",
            "dam": "Unknown",
            "sire_sire": "Unknown",
            "sire_dam": "Unknown",
            "dam_sire": "Unknown",
            "dam_dam": "Unknown",
        }
    raw = row.iloc[0].to_dict()
    return {
        "horse_name": safe_text(raw.get("horse_name"), horse_name),
        "sire": safe_text(raw.get("sire"), "Unknown"),
        "dam": safe_text(raw.get("dam"), "Unknown"),
        "sire_sire": safe_text(raw.get("sire_sire"), "Unknown"),
        "sire_dam": safe_text(raw.get("sire_dam"), "Unknown"),
        "dam_sire": safe_text(raw.get("dam_sire"), "Unknown"),
        "dam_dam": safe_text(raw.get("dam_dam"), "Unknown"),
    }


def build_pedigree_chart(ped: dict[str, str]) -> go.Figure:
    nodes = {
        1: ped["horse_name"],
        2: ped["sire"],
        3: ped["dam"],
        4: ped["sire_sire"],
        5: ped["sire_dam"],
        6: ped["dam_sire"],
        7: ped["dam_dam"],
    }
    positions = {
        1: (0, 0),
        2: (1, 0.6),
        3: (1, -0.6),
        4: (2, 1.2),
        5: (2, 0.2),
        6: (2, -0.2),
        7: (2, -1.2),
    }
    edges = [(1, 2), (1, 3), (2, 4), (2, 5), (3, 6), (3, 7)]

    repeated = {name for name, count in Counter(nodes.values()).items() if count > 1 and name not in {"", "Unknown"}}

    fig = go.Figure()
    for frm, to in edges:
        x0, y0 = positions[frm]
        x1, y1 = positions[to]
        fig.add_trace(
            go.Scatter(
                x=[x0, x1],
                y=[y0, y1],
                mode="lines",
                line={"color": "#555", "width": 2},
                hoverinfo="skip",
                showlegend=False,
            )
        )

    for idx, name in nodes.items():
        x, y = positions[idx]
        if name in repeated:
            color = COLORS["inbreed"]
        elif idx == 1:
            color = COLORS["self"]
        elif idx in {2, 4, 5}:
            color = COLORS["sire"]
        else:
            color = COLORS["dam"]

        fig.add_trace(
            go.Scatter(
                x=[x],
                y=[y],
                mode="markers+text",
                marker={"size": 90, "symbol": "square", "color": color, "line": {"color": "#444", "width": 1}},
                text=[name],
                textposition="middle center",
                textfont={"size": 12, "color": "#111"},
                hovertemplate=f"{name}<extra></extra>",
                showlegend=False,
            )
        )

    fig.update_layout(
        margin={"l": 10, "r": 10, "t": 10, "b": 10},
        xaxis={"visible": False, "range": [-0.3, 2.4]},
        yaxis={"visible": False, "range": [-1.6, 1.6]},
        height=420,
    )
    return fig


def main() -> None:
    st.set_page_config(page_title="競馬血統ガンチャート", page_icon="🏇", layout="wide")
    ensure_data()

    st.title("🏇 競馬血統ガンチャート（Python版）")
    st.caption("過去10年（2015-2024）× 各年G1全レーステンプレート対応。スマホ表示を意識したUIです。")

    race_df = load_race_data(RACE_DATA_PATH.stat().st_mtime)
    ped_df = load_pedigree_data(PEDIGREE_DATA_PATH.stat().st_mtime)

    years = [int(y) for y in race_df["year"].dropna().unique()]
    if not years:
        st.error("レースデータが空です。`data/g1_results_2015_2024.csv` を確認してください。")
        return

    selected_year = st.selectbox("年度", sorted(years, reverse=True))
    races = sorted(race_df.loc[race_df["year"] == selected_year, "race_name"].dropna().unique())
    if not races:
        st.error("選択年度にレースデータがありません。CSVを確認してください。")
        return
    selected_race = st.selectbox("G1レース", races)

    target = (
        race_df[(race_df["year"] == selected_year) & (race_df["race_name"] == selected_race)]
        .sort_values("rank")
        .reset_index(drop=True)
    )

    st.subheader("レース結果（1〜3着）")
    if target.empty:
        st.info("データなし")
        display_df = pd.DataFrame(
            [
                {
                    "rank": "1",
                    "horse_name": "データなし",
                    "sire": "データなし",
                    "dam": "データなし",
                    "dam_sire": "データなし",
                    "popularity": "データなし",
                    "win_odds": "データなし",
                    "place_odds": "データなし",
                }
            ]
        )
    else:
        display_df = target[["rank", "horse_name", "sire", "dam", "dam_sire", "popularity", "win_odds", "place_odds"]].copy()
        for col in ["horse_name", "sire", "dam", "dam_sire", "popularity", "win_odds", "place_odds"]:
            display_df[col] = display_df[col].map(lambda x: normalize_missing(x, "データなし"))
        display_df["rank"] = display_df["rank"].map(lambda x: normalize_missing(x, ""))

    st.dataframe(display_df, use_container_width=True, hide_index=True)

    st.markdown("### 馬名をクリックして2代血統チャート表示")
    cols = st.columns(3)
    selected_horse = None
    for i, col in enumerate(cols, start=1):
        row = target[target["rank"] == i]
        horse = row.iloc[0]["horse_name"] if not row.empty else ""
        horse_name = safe_text(horse)
        label = horse_name if horse_name else f"{i}着（データなし）"
        if col.button(label, key=f"btn_{i}", use_container_width=True, disabled=not bool(horse_name)):
            selected_horse = horse_name

    if selected_horse:
        st.session_state["selected_horse"] = selected_horse

    current_horse = st.session_state.get("selected_horse")
    if current_horse:
        st.subheader(f"血統チャート: {current_horse}")
        ped = get_pedigree_row(ped_df, current_horse)
        selected_row = target[target["horse_name"].map(normalize_name) == normalize_name(current_horse)]
        if not selected_row.empty:
            row = selected_row.iloc[0]
            odds_text = (
                f"人気: {normalize_missing(row.get('popularity'))} / "
                f"単勝: {normalize_missing(row.get('win_odds'))} / "
                f"複勝: {normalize_missing(row.get('place_odds'))}"
            )
            st.caption(odds_text)
        st.plotly_chart(build_pedigree_chart(ped), use_container_width=True)
        st.info("色分け: 濃紺=本馬 / 水色=父系 / ピンク=母系 / 金色=インブリード")
    else:
        st.warning("1〜3着の馬ボタンを押すと、2代遡り血統チャートを表示します。")

    with st.expander("データ入力方法"):
        st.markdown(
            "- `data/g1_results_2015_2024.csv` の `horse_name/sire/dam/dam_sire/popularity/win_odds/place_odds` を埋める\n"
            "- `data/pedigree_db.csv` に馬名と2代血統を追加\n"
            "- 保存後、画面を再読み込み"
        )


if __name__ == "__main__":
    main()
