from __future__ import annotations

import math
from collections import Counter
from pathlib import Path
import unicodedata

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from data_builder import main as build_data_templates
from lineage_rules import classify_lineage, is_placeholder_name

BASE_DIR = Path(__file__).parent
RACE_DATA_PATH = BASE_DIR / "data" / "g1_results_1965_2024.csv"
LEGACY_RACE_DATA_PATH = BASE_DIR / "data" / "g1_results_2015_2024.csv"
PEDIGREE_DATA_PATH = BASE_DIR / "data" / "pedigree_db.csv"

COLORS = {
    "self": "#1f3a93",
    "sire": "#cfe8ff",
    "dam": "#ffd8e1",
    "inbreed": "#ffd700",
    "edge_light": "#555555",
    "edge_dark": "#cfd8dc",
    "text_light": "#111111",
    "text_dark": "#eceff1",
    "compare_ring": "#00c853",
}


def ensure_data() -> None:
    if not RACE_DATA_PATH.exists() and LEGACY_RACE_DATA_PATH.exists():
        LEGACY_RACE_DATA_PATH.rename(RACE_DATA_PATH)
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
    df = df.drop_duplicates(subset=["horse_name_normalized"], keep="first").reset_index(drop=True)
    return df


def normalize_name(name: str) -> str:
    return unicodedata.normalize("NFKC", str(name)).strip().lower()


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


def max_index_for_ancestor_depth(depth: int) -> int:
    """祖先を何世代まで辿るか（従来の「2代」=祖父母までなら depth=2）。"""
    return 2 ** (depth + 1) - 1


def gen_of(idx: int) -> int:
    if idx <= 1:
        return 0
    return int(math.log2(idx))


def is_paternal_line(idx: int) -> bool:
    if idx <= 1:
        return True
    cur = idx
    while cur > 2:
        cur //= 2
    return cur == 2


def short_label(name: str, generation: int) -> str:
    if generation <= 2:
        return name
    if len(name) <= 11:
        return name
    return name[:10] + "…"


def row_to_ahnentafel(raw: dict[str, object], fallback_subject: str) -> dict[int, str]:
    if "a02" in raw and str(raw.get("a02", "")).strip() != "":
        ped: dict[int, str] = {1: safe_text(raw.get("horse_name"), fallback_subject)}
        for i in range(2, 64):
            key = f"a{i:02d}"
            ped[i] = safe_text(raw.get(key), "Unknown")
        return ped

    ped = {
        1: safe_text(raw.get("horse_name"), fallback_subject),
        2: safe_text(raw.get("sire"), "Unknown"),
        3: safe_text(raw.get("dam"), "Unknown"),
        4: safe_text(raw.get("sire_sire"), "Unknown"),
        5: safe_text(raw.get("sire_dam"), "Unknown"),
        6: safe_text(raw.get("dam_sire"), "Unknown"),
        7: safe_text(raw.get("dam_dam"), "Unknown"),
    }
    for i in range(8, 64):
        ped[i] = "Unknown"
    return ped


def get_pedigree_map(ped_df: pd.DataFrame, horse_name: str) -> dict[int, str]:
    normalized = normalize_name(horse_name)
    row = ped_df[ped_df["horse_name_normalized"] == normalized]
    if row.empty:
        return {
            1: horse_name,
            **{i: "Unknown" for i in range(2, 64)},
        }
    return row_to_ahnentafel(row.iloc[0].to_dict(), horse_name)


def real_name_keys(ped: dict[int, str]) -> dict[str, str]:
    mapping: dict[str, str] = {}
    for idx, name in ped.items():
        if idx == 1:
            continue
        if is_placeholder_name(name) or not safe_text(name):
            continue
        key = normalize_name(name)
        mapping.setdefault(key, name)
    return mapping


def common_ancestor_keys(peds: list[dict[int, str]]) -> set[str]:
    if len(peds) < 2:
        return set()
    key_sets = [set(real_name_keys(p).keys()) for p in peds]
    common = set.intersection(*key_sets) if key_sets else set()
    return common


def node_y(idx: int) -> float:
    generation = gen_of(idx)
    if generation == 0:
        return 0.0
    rank = idx - (1 << generation)
    count = 1 << generation
    return rank - (count - 1) / 2.0


def build_pedigree_chart(
    ped: dict[int, str],
    ancestor_depth: int,
    *,
    use_lineage_colors: bool,
    dark: bool,
    highlight_name_keys: set[str] | None = None,
) -> go.Figure:
    highlight_name_keys = highlight_name_keys or set()
    max_idx = max_index_for_ancestor_depth(ancestor_depth)
    nodes = {i: ped.get(i, "Unknown") for i in range(1, max_idx + 1)}

    repeated = {
        normalize_name(name)
        for name, count in Counter(nodes.values()).items()
        if count > 1 and not is_placeholder_name(name) and safe_text(name)
    }

    edges: list[tuple[int, int]] = []
    for parent in range(1, max_idx + 1):
        s = parent * 2
        d = parent * 2 + 1
        if s <= max_idx:
            edges.append((parent, s))
        if d <= max_idx:
            edges.append((parent, d))

    edge_color = COLORS["edge_dark"] if dark else COLORS["edge_light"]
    text_color = COLORS["text_dark"] if dark else COLORS["text_light"]
    paper = "#0e1117" if dark else "#ffffff"

    fig = go.Figure()
    for frm, to in edges:
        x0, y0 = float(gen_of(frm)), node_y(frm)
        x1, y1 = float(gen_of(to)), node_y(to)
        fig.add_trace(
            go.Scatter(
                x=[x0, x1],
                y=[y0, y1],
                mode="lines",
                line={"color": edge_color, "width": 2},
                hoverinfo="skip",
                showlegend=False,
            )
        )

    for idx, name in nodes.items():
        generation = gen_of(idx)
        x = float(generation)
        y = node_y(idx)
        label = short_label(name, generation)

        nk = normalize_name(name)
        compare_hit = nk in highlight_name_keys and idx != 1

        if nk in repeated and not is_placeholder_name(name):
            fill = COLORS["inbreed"]
        elif idx == 1:
            fill = COLORS["self"]
        elif use_lineage_colors:
            lineage_color, _label = classify_lineage(name)
            if lineage_color:
                fill = lineage_color
            else:
                fill = COLORS["sire"] if is_paternal_line(idx) else COLORS["dam"]
        else:
            fill = COLORS["sire"] if is_paternal_line(idx) else COLORS["dam"]

        line_width = 3 if compare_hit else 1
        line_color = COLORS["compare_ring"] if compare_hit else "#444444"

        size = max(22.0, 88.0 - 11.0 * generation)
        font_size = max(7, min(12, 13 - generation))

        fig.add_trace(
            go.Scatter(
                x=[x],
                y=[y],
                mode="markers+text",
                marker={
                    "size": size,
                    "symbol": "square",
                    "color": fill,
                    "line": {"color": line_color, "width": line_width},
                },
                text=[label],
                textposition="middle center",
                textfont={"size": font_size, "color": text_color},
                hovertemplate=f"{name}<extra></extra>",
                showlegend=False,
            )
        )

    fig.update_layout(
        template="plotly_dark" if dark else "plotly_white",
        paper_bgcolor=paper,
        plot_bgcolor=paper,
        margin={"l": 10, "r": 10, "t": 10, "b": 10},
        xaxis={"visible": False, "range": [-0.35, float(ancestor_depth) + 0.45]},
        yaxis={"visible": False},
        height=int(min(2200, max(420, 260 + 55 * 2**ancestor_depth))),
    )
    return fig


def main() -> None:
    st.set_page_config(page_title="競馬血統ガンチャート", page_icon="🏇", layout="wide")
    ensure_data()

    st.title("🏇 競馬血統ガンチャート（Python版）")
    st.caption("1965年〜2024年のGIテンプレート、最大5代（63頭分）血統。系統色・上位3頭比較に対応。")

    race_df = load_race_data(RACE_DATA_PATH.stat().st_mtime)
    ped_df = load_pedigree_data(PEDIGREE_DATA_PATH.stat().st_mtime)

    years = [int(y) for y in race_df["year"].dropna().unique()]
    if not years:
        st.error("レースデータが空です。`data/g1_results_1965_2024.csv` を確認してください。")
        return

    with st.sidebar:
        st.header("表示設定")
        ancestor_depth = st.slider("血統の深さ（祖先の世代数）", min_value=2, max_value=5, value=5, step=1)
        use_lineage_colors = st.toggle("系統別の色分け", value=True)
        dark_chart = st.toggle("チャートをダーク背景", value=False)
        st.caption("2=祖父母まで、5=五代前まで（計63頭分）。")

    selected_year = st.selectbox("年度", sorted(years, reverse=True))
    races = sorted(race_df.loc[race_df["year"] == selected_year, "race_name"].dropna().unique())
    if not races:
        st.error("選択年度にレースデータがありません。CSVを確認してください。")
        return
    selected_race = st.selectbox("G1レース", races)

    race_ctx = (int(selected_year), str(selected_race))
    if st.session_state.get("last_race_ctx") != race_ctx:
        st.session_state["last_race_ctx"] = race_ctx
        st.session_state.pop("selected_horse", None)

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

    st.markdown("### 馬名をクリックして血統チャート表示")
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
        ped = get_pedigree_map(ped_df, current_horse)
        selected_row = target[target["horse_name"].map(normalize_name) == normalize_name(current_horse)]
        if not selected_row.empty:
            row = selected_row.iloc[0]
            odds_text = (
                f"人気: {normalize_missing(row.get('popularity'))} / "
                f"単勝: {normalize_missing(row.get('win_odds'))} / "
                f"複勝: {normalize_missing(row.get('place_odds'))}"
            )
            st.caption(odds_text)
        st.plotly_chart(
            build_pedigree_chart(
                ped,
                ancestor_depth,
                use_lineage_colors=use_lineage_colors,
                dark=dark_chart,
                highlight_name_keys=set(),
            ),
            use_container_width=True,
        )
        legend = (
            "濃紺=本馬 / 金色=インブリード（同一祖先の重複） / 緑枠=比較モード共通祖先。"
            + (" 系統色は凡例どおり（`lineage_rules.py` で編集可能）。" if use_lineage_colors else " 系統色オフ時は水色=父方・ピンク=母方。")
        )
        st.info(legend)
    else:
        st.warning("1〜3着の馬ボタンを押すと、血統チャートを表示します。")

    st.markdown("### 1〜3着 血統比較（共通祖先を緑枠）")
    top_rows = [target[target["rank"] == r] for r in (1, 2, 3)]
    top_names = [safe_text(r.iloc[0]["horse_name"]) if not r.empty else "" for r in top_rows]
    if all(top_names):
        peds = [get_pedigree_map(ped_df, h) for h in top_names]
        common_keys = common_ancestor_keys(peds)
        if common_keys:
            st.caption(f"3頭共通の祖先（正規化名一致）: {len(common_keys)} 頭分を検出")
        else:
            st.caption("3頭に共通する実名祖先は検出されませんでした（推定名は除外）。")
        c1, c2, c3 = st.columns(3)
        for col, horse, ped in zip((c1, c2, c3), top_names, peds, strict=True):
            with col:
                st.markdown(f"**{horse}**")
                st.plotly_chart(
                    build_pedigree_chart(
                        ped,
                        ancestor_depth,
                        use_lineage_colors=use_lineage_colors,
                        dark=dark_chart,
                        highlight_name_keys=common_keys,
                    ),
                    use_container_width=True,
                )
    else:
        st.info("1〜3着の馬名が揃うと、比較チャートを表示します。")

    with st.expander("データ入力・更新方法"):
        st.markdown(
            "- `python3 data_builder.py` で `data/g1_results_1965_2024.csv` と `data/pedigree_db.csv` を再生成（1965〜2024・5代列 `a02`〜`a63`）\n"
            "- 手編集する場合は `pedigree_db.csv` の `a02`〜`a63`（Ahnentafel 順）を埋める\n"
            "- 系統色のルールは `lineage_rules.py` の `LINEAGE_SPECS` を編集\n"
            "- 保存後、画面を再読み込み"
        )


if __name__ == "__main__":
    main()
