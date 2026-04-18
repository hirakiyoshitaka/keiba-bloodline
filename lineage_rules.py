"""系統別の配色ルール（実装前にルールを固定するための単一ソース）。

評価は上から順に行い、最初にマッチした系統の色を採用する。
馬名は NFKC 正規化後に小文字化し、キーワードが部分一致したらヒットとみなす
（英名・和名・略称の揺れを吸収するため）。

色は WCAG 的なコントラストより「系統のイメージ」を優先したトーン。
ダークテーマ時は app 側で線色・文字色を調整する。
"""

from __future__ import annotations

import unicodedata

# (キーワードのタプル, 塗りつぶし色, 凡例ラベル)
LINEAGE_SPECS: list[tuple[tuple[str, ...], str, str]] = [
    # 日本で頻出する大系統
    (("sunday silence", "サンデーサイレンス", "サンデー系"), "#b22222", "Sunday Silence 系"),
    (("deep impact", "ディープインパクト", "ディープ系"), "#7b1fa2", "Deep Impact 系"),
    (("king kamehameha", "キングカメハメハ", "キングカメ"), "#1565c0", "King Kamehameha 系"),
    (("kitasan black", "キタサンブラック", "キタサン"), "#2e7d32", "Kitasan Black 系"),
    (("heart's cry", "ハーツクライ"), "#00838f", "Heart's Cry 系"),
    (("duramente", "ドゥラメンテ"), "#6a1b9a", "Duramente 系"),
    (("kizuna", "キズナ"), "#4527a0", "Kizuna 系"),
    (("epiphaneia", "エピファネイア"), "#283593", "Epiphaneia 系"),
    (("harbinger", "ハービンジャー"), "#37474f", "Harbinger 系"),
    (("lord kanaloa", "ロードカナロア", "ロード"), "#c62828", "Lord Kanaloa 系"),
    (("satono crown", "サトノクラウン"), "#00695c", "Satono Crown 系"),
    (("orfevre", "オルフェーヴル"), "#ad1457", "Orfevre 系"),
    (("manhattan cafe", "マンハッタンカフェ"), "#4e342e", "Manhattan Cafe 系"),
    (("daiwa major", "ダイワメジャー"), "#5d4037", "Daiwa Major 系"),
    (("symboli kris s", "シンボリクリスエス", "クリスエス"), "#37474f", "Symboli Kris S 系"),
    (("stay gold", "ステイゴールド"), "#f9a825", "Stay Gold 系"),
    (("neo universe", "ネオユニヴァース"), "#0277bd", "Neo Universe 系"),
    (("fuji kiseki", "フジキセキ"), "#558b2f", "Fuji Kiseki 系"),
    (("sunday", "サンデー"), "#b22222", "Sunday 系（広義）"),
    # 北米・欧州の代表系統
    (("mr. prospector", "mr prospector", "ミスタープロスペクター", "miesque"), "#1565c0", "Mr. Prospector 系"),
    (("northern dancer", "ノーザンダンサー", "northern dancer系"), "#2e7d32", "Northern Dancer 系"),
    (("danzig", "ダンジグ"), "#1976d2", "Danzig 系"),
    (("sadler's wells", "sadlers wells", "セイラーズウェルズ", "montjeu", "モンジュー"), "#3949ab", "Sadler's Wells 系"),
    (("galileo", "ガリレオ"), "#303f9f", "Galileo 系"),
    (("danehill", "デインヒル", "danehill dancer"), "#6d4c41", "Danehill 系"),
    (("storm cat", "ストームキャット"), "#00897b", "Storm Cat 系"),
    (("giant's causeway", "ジャイアンツコーズウェイ"), "#00695c", "Giant's Causeway 系"),
    (("tapit", "タピット"), "#5e35b1", "Tapit 系"),
    (("curlin", "カーリン"), "#4a148c", "Curlin 系"),
    (("speightstown", "スピートスタウン"), "#c2185b", "Speightstown 系"),
    (("street cry", "ストリートクライ"), "#455a64", "Street Cry 系"),
    (("war front", "ウォーフロント"), "#546e7a", "War Front 系"),
    (("into mischief", "イントゥミスチーフ"), "#6d4c41", "Into Mischief 系"),
    (("unbridled's song", "アンブライドルズソング"), "#5d4037", "Unbridled's Song 系"),
    (("aplomado", "アプラマド"), "#616161", "A.P. Indy 系（広義）"),
    (("a.p. indy", "エーピーインディ"), "#424242", "A.P. Indy 系"),
    (("seattle slew", "シアトルスルー"), "#37474f", "Seattle Slew 系"),
    (("secretariat", "シークレタリアート"), "#c62828", "Secretariat 系"),
    (("native dancer", "ネイティブダンサー"), "#2e7d32", "Native Dancer 系"),
    (("raise a native", "レイズアネイティブ"), "#1b5e20", "Raise a Native 系"),
    (("nureyev", "ヌレイエフ"), "#512da8", "Nureyev 系"),
    (("lyphard", "リファード"), "#303f9f", "Lyphard 系"),
    (("blushing groom", "ブラッシンググルーム"), "#d84315", "Blushing Groom 系"),
    (("mill reef", "ミルリーフ"), "#0277bd", "Mill Reef 系"),
    (("roberto", "ロベルト"), "#5d4037", "Roberto 系"),
    (("halo", "ヘイロー"), "#bf360c", "Halo 系"),
    (("in reality", "インレアリティ"), "#4e342e", "In Reality 系"),
    (("fappiano", "ファッピアーノ"), "#795548", "Fappiano 系"),
]


def normalize_for_match(name: str) -> str:
    text = unicodedata.normalize("NFKC", str(name)).strip().lower()
    return text


def is_placeholder_name(name: str) -> bool:
    n = normalize_for_match(name)
    if not n or n == "unknown":
        return True
    if "推定" in str(name):
        return True
    return False


def classify_lineage(name: str) -> tuple[str | None, str | None]:
    """(塗色, 凡例ラベル) を返す。マッチしなければ (None, None)。"""
    if is_placeholder_name(name):
        return None, None
    key = normalize_for_match(name)
    for keywords, color, label in LINEAGE_SPECS:
        if any(kw in key for kw in keywords):
            return color, label
    return None, None
