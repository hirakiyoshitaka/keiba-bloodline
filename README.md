# 競馬血統ガンチャート（Python版）

過去10年（2015-2024）の各年G1レースを対象に、
- 1〜3着馬
- 人気
- 単勝オッズ
- 複勝オッズ

を管理し、クリックした馬の2代血統チャートを表示するアプリです。

## セットアップ

```bash
cd "/Users/macbookprohiraki/韓国クーパン自動物販サイト/config/競馬血統ガンチャート"
python3 -m pip install -r requirements.txt
python3 data_builder.py
streamlit run app.py
```

## スマホで見る方法

1. PCで `streamlit run app.py --server.address 0.0.0.0 --server.port 8501` を実行
2. 同じWi-Fi内のスマホブラウザで `http://PCのIPアドレス:8501` を開く

## データ編集

- `data/g1_results_2015_2024.csv`
  - 10年 x 24レース x 1〜3着 のテンプレートを自動生成
  - `horse_name`, `popularity`, `win_odds`, `place_odds` を入力
- `data/pedigree_db.csv`
  - 馬名ごとの2代血統を入力

## 色分け

- 濃紺: 本馬
- 水色: 父系
- ピンク: 母系
- 金色: インブリード（同一祖先の重複）
