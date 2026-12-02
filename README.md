# IT Info Hub — AI技術ニュース & ガジェット情報ダッシュボード

IT技術情報を 8 つの主要ソースから自動収集し、**Gemini 2.5 Flash**（thinking 無効・Structured Outputs対応）で本文解析・スコアリング・自動要約を行い、絵文字を排したミニマルな PWA ダッシュボードで閲覧できるサーバーレスシステムです。

## 主な機能

### 収集・解析（バックエンド）
| 機能 | 説明 |
|------|------|
| **マルチソース並列収集** | Hacker News, Zenn, Qiita, はてなブックマーク, Publickey, Dev.to, GitHub Blog, arXiv cs.AI を `ThreadPoolExecutor` で高速並列取得 |
| **本文ベースのAI解析 & 読了時間算出** | `robots.txt` 準拠・SSRF防御付きで記事本文（`<article>/<main>` + OGP / JSON-LD / RSS抜粋フォールバック）を取得し、推定読了時間（`reading_min`）・解析根拠（`source_basis`）と Gemini による3行要約・実務示唆（`actionable_takeaway`）・GitHub連携（`github_repo`）・タグ・カテゴリ・厳格ルーブリックに基づく重要度スコア（0〜100）を生成（環境変数 `GEMINI_MODEL` でモデル変更可能、APIキーは `x-goog-api-key` ヘッダー送信、プロンプトインジェクション防御付き） |
| **AIデイリーブリーフィング** | 朝刊・夕刊ごとに上位記事から3行のトレンド総括と注目トピックタグ（`briefing`）を自動生成 |
| **はてなブックマーク数連携** | はてなブックマーク件数取得APIで最大50件ずつ一括取得（`hatena_count`）し、社会的注目度を可視化 |
| **Structured Outputs** | Gemini REST API の `responseSchema` により JSON スキーマ準拠の出力を保証 |
| **差分解析・過去3日既出抑制** | 当日および直近3日間のアーカイブと照合して解析結果をキャッシュ再利用し、既出記事（`is_prev_seen`）の重複通知を自動抑制 |
| **バッチ解析** | 6記事を1リクエストでバッチ処理し、APIレート制限（15 RPM）との衝突を回避 |
| **英語記事の日本語化** | 英語タイトル・要約を自動で自然な日本語に翻訳 |
| **HOT検知** | 複数ソースに出現する注目記事を自動検知しスコア加点（+20点） |
| **関連記事グルーピング** | 埋め込みベクトル（`gemini-embedding-001`）のコサイン類似度で同一話題の記事を自動グループ化 |
| **重複除去** | URL正規化（トラッキングパラメータ除去・IDパラメータ保持）で同一記事の重複を自動排除 |
| **階層化検索インデックス生成** | 直近30日の高速インデックス `archive/search_index_30d.json` および全期間統合インデックス `archive/search_index.json` を自動生成 |
| **週間ダイジェスト** | 毎週日曜に1週間の総括をAI生成（`digest.json` + Discord投稿） |
| **マルチ系統RSSフィード出力** | 総合 `feed.xml`（上位20件）、AI・機械学習 `feed_ai.xml`、セキュリティ `feed_security.xml`、Web & インフラ `feed_web.xml`、ガジェット新製品 `gadget_feed.xml`（RSS 2.0）をカテゴリ別自動配信 |
| **マルチ通知** | 新着の高重要度記事（スコア80+）を Discord / Slack / LINE に実務示唆・GitHubリンク付きで自動投稿 |
| **アーカイブローテーション** | 180日を超えた古い日次アーカイブを自動削除 |

### 閲覧（フロントエンド PWA: `index.html` / `gadget.html`）
| 機能 | 説明 |
|------|------|
| **AIブリーフィングバナー** | 朝刊・夕刊の3行サマリーと注目トピックタグを上部に表示（タグクリックで即座に絞り込み） |
| **パーソナライズ「おすすめ順」** | お気に入り・既読履歴・購読キーワードからローカルで関心プロファイルを構築し、AIスコアに親和性ボーナスを加算してソート |
| **検索 & 多軸ソート/フィルタ & URL状態同期** | 複数語 AND・除外検索（`-word`）・一言メモ横断検索、スコア順 / おすすめ順 / 新着順 / はてブ数順 / HN注目度順 / ソース順、「既出を隠す」フィルタ、30日高速＋180日オンデマンド全期間検索、URLクエリによる状態共有（ディープリンク） |
| **初回オンボーディング & 透明性表示** | 初回訪問時に関心タグを選択して即座にパーソナライズ可能。本文未取得の記事には「タイトル推測」「抜粋要約」バッジを表示し、AI免責事項・著作権表示モーダルを提供 |
| **実務示唆・GitHub連携・一言メモ & 読了時間** | 各記事にインラインで「実務示唆」バッジ、GitHubリポジトリリンク、個人メモ（`n` キー対応）を記録・検索・エクスポート可能。本文長に基づく推定読了時間（`読了 約N分`）と `B!` 件数を表示 |
| **トピック集約モード** | 同一話題（`topic_group`）の関連記事を代表カードの折りたたみスレッドに集約表示 |
| **ガジェット横並びスペック比較** | `Gadget Hub` で最大4製品を選択し、メーカー・分類・価格・発売日・注目度・要約を横並びテーブルで比較＆Markdown表コピー（`b` キー対応） |
| **ガジェット名寄せ & ブランド検索・価格帯フィルタ** | 軽量 `gadgets_new.json` による高速初期表示、主要メーカー表記ゆれ正規化＋検索付きブランド入力、`price_yen` による価格帯フィルタ・価格順ソートに対応 |
| **お気に入り・既読管理（スナップショット保存）** | 正規化URLで統一管理し、お気に入り記事スナップショットをローカル保持（アーカイブ期限切れ後も閲覧・削除可能）、既読/未読切替（局所DOM更新） |
| **キーワード購読 & ミュート機能** | 登録キーワードのハイライト・絞り込み、NGワード・ドメイン・タグのミュート除外 |
| **Markdownコピー & 一括出力** | 個別記事または表示中記事一覧をワンクリック（または `y` キー）で Markdown コピー |
| **表示密度切替 & キーボード操作** | 標準 / コンパクト表示切替、`j`/`k`/`o`/`f`/`b`/`n`/`m`/`c`/`y`/`x`/`u`/`v`/`d`/`/`/`?` ショートカット |
| **インタラクティブ統計** | 直近30日の記事数推移・頻出タグTOP10・ソース別平均スコア・カテゴリ別件数を SVG チャート表示（クリックで連動フィルタ） |
| **PWA・テーマ・セキュリティ** | ダーク/ライトテーマ切替、Service Worker（Network First + PNGアイコン）、CSPヘッダー対応 |

## セットアップ & デプロイ

### 1. リポジトリ作成 & プッシュ
```bash
git init
git add .
git commit -m "feat: 初期構築"
git remote add origin https://github.com/muu0726/IT-News.git
git push -u origin main
```

### 2. GitHub Secrets 設定
リポジトリの **Settings → Secrets and variables → Actions** で以下を設定します:

| Secret名 | 必須 | 説明 |
|-----------|------|------|
| `GEMINI_API_KEY` | 必須 | Google AI Studio で取得した Gemini API キー |
| `GROQ_API_KEY` | 任意 | Groq Console で取得した API キー。Gemini の 429/503 発生時に自動フォールバック（既定モデル `openai/gpt-oss-20b`、環境変数 `GROQ_MODEL` / `GROQ_BATCH_SIZE` で調整可） |
| `DISCORD_WEBHOOK_URL` | 任意 | Discord チャンネルの Webhook URL（高スコア通知・失敗時アラート用） |
| `SLACK_WEBHOOK_URL` | 任意 | Slack Incoming Webhook URL |
| `LINE_CHANNEL_ACCESS_TOKEN` | 任意 | LINE Messaging API のチャネルアクセストークン（broadcast 送信） |

### 3. GitHub Pages 有効化
リポジトリの **Settings → Pages → Build and deployment → Source** で **GitHub Actions** を選択。
`update.yml` ワークフローにより、自動的にデプロイが行われます。

### 4. ローカル実行・テスト
```bash
# 依存ライブラリのインストール
pip install -r requirements.txt

# ユニットテストの実行
pytest

# データ収集 & 解析の実行
export GEMINI_API_KEY="your-api-key"
export GROQ_API_KEY="your-groq-api-key"  # 任意: Gemini 429/503 時のフォールバック用
python gather.py                 # FORCE_DIGEST=1 を付けると週間ダイジェストも強制生成

# ローカルWebサーバーでフロントエンド動作確認
python -m http.server 8000
# http://localhost:8000 で確認
```

## ファイル構成
```
├── gather.py                  # バックエンド（収集・本文取得・差分解析・グルーピング・保存・通知）
├── gadget.py                  # ガジェット新製品バックエンド（RSS収集・解析・30日蓄積・通知）
├── wait_until.py              # JST 指定時刻までの共通待機モジュール（日またぎ・2段階分割対応）
├── test_gather.py             # gather.py ユニットテスト
├── test_gadget.py             # gadget.py ユニットテスト
├── test_wait_until.py         # wait_until.py ユニットテスト
├── test_frontend.mjs          # フロントエンド共通処理・HTMLスクリプト構文テスト
├── index.html                 # IT News フロントエンド（PWA SPA、バニラJS）
├── gadget.html                # Gadget Hub フロントエンド（名寄せ・価格帯フィルタ対応）
├── shared.css                 # index.html / gadget.html 共通スタイル・トークン
├── shared.js                  # index.html / gadget.html 共通ユーティリティ (window.ITInfoHub)
├── manifest.json              # PWA マニフェスト
├── sw.js                      # Service Worker（キャッシュ・オフライン対応）
├── requirements.txt           # Python 依存パッケージ（feedparser, requests, pytest）
├── data.json                  # 最新の収集データ（自動生成・スコア降順）
├── gadgets.json               # ガジェット収集データ（直近30日分・自動生成）
├── gadgets_new.json           # ガジェット新製品のみ軽量データ（初期表示用・自動生成）
├── icons/                     # PWA アプリアイコン (192x192 / 512x512 / apple-touch-icon)
├── feed.xml                   # ITニュース RSS 2.0 フィード（スコア上位20件・自動生成）
├── feed_ai.xml                # AI・機械学習 RSS 2.0 フィード（自動生成）
├── feed_security.xml          # セキュリティ RSS 2.0 フィード（自動生成）
├── feed_web.xml               # Web & インフラ RSS 2.0 フィード（自動生成）
├── gadget_feed.xml            # ガジェット新製品 RSS 2.0 フィード（新製品上位20件・自動生成）
├── digest.json                # 週間ダイジェスト（毎週日曜に自動生成）
├── archive/                   # 日付別アーカイブ（自動生成・180日保持）
│   ├── index.json             # アーカイブ一覧
│   ├── search_index_30d.json  # 直近30日高速検索用インデックス
│   ├── search_index.json      # 全期間横断検索用統合インデックス
│   ├── trends_30d.json        # 直近30日トレンド統計事前集計データ
│   └── YYYY-MM-DD.json
├── docs/
│   └── SPEC.md                # 詳細仕様書
├── .github/
│   ├── actions/
│   │   ├── setup-python-env/  # Python 3.12＋依存インストール共通 Composite Action
│   │   └── upload-pages-site/ # _site/ ステージング＋Pages Artifact 共通 Composite Action
│   └── workflows/
│       ├── deploy.yml         # main プッシュ時・手動実行時の GitHub Pages デプロイ
│       ├── deploy-pages.yml   # GitHub Pages デプロイ用再利用ワークフロー (workflow_call)
│       └── update.yml         # GitHub Actions 定期実行 & Pages デプロイ
├── LICENSE                    # MIT ライセンス（収集・生成データは対象外）
└── README.md                  # 本ファイル
```

## 自動実行スケジュール
- **毎日 2回（JST 7:00 / 15:00 通知）** に定期実行・通知を行います。
  - GitHub Actions の `schedule` トリガー実測遅延（4〜9時間）を吸収するため、奇数分（UTC 13:37 = 前日 JST 22:37 / UTC 21:37 = 当日 JST 06:37）に約 8 時間 23 分前倒し起動し、2 段階の待機ジョブ（`wait_1` / `wait_2`）で収集直前（`06:45` / `14:45` JST）まで待機します（遅延して到着した場合はその分だけ待機を短縮し、超過時は待機せず即実行）。
- 実行フロー:
  1. wait_1 / wait_2 ジョブ（`schedule` 時のみ、`wait_until.py`）: `github.event.schedule` から枠別の収集/通知時刻（`06:45`/`07:00` または `14:45`/`15:00` JST）を解決し、目標時刻まで最大 2 段階で待機（`workflow_dispatch` 時は自動スキップ）
  2. collect ジョブ: 最新 `main` をチェックアウトし `pytest` & `node --test test_frontend.mjs` → `gather.py --no-notify`（8 ソース並列収集・差分解析・当日失敗記事再解析・既出抑制・ブリーフィング生成・30日統計/30日検索インデックス生成・カテゴリ別RSS生成）→ `gadget.py --no-notify`（ガジェット収集・`gadgets_new.json`・専用RSS生成、失敗時は `alert` へ連携）
  3. 生成データ (`data.json`, `archive/`, `feed.xml`, `feed_*.xml`, `gadgets.json`, `gadgets_new.json`, `gadget_feed.xml` 等) を Git コミット・`pull --rebase --autostash`・プッシュし、公開用静的ファイルのみ `_site/` にまとめて Pages artifact をアップロード（アクションは Node 24 対応版）
  4. deploy ジョブ: `github-pages` artifact の反映待機後、GitHub Pages へデプロイ
  5. notify ジョブ: `wait_1` が解決した枠別時刻（`07:00` または `15:00` JST）まで最大 30 分待機して今回新着の IT ニュース通知 → ガジェット通知（最大3件、別メッセージ）（目標超過時は即時送信）
  6. wait_1 / wait_2 / collect / deploy / notify またはガジェット収集/通知の失敗・タイムアウト時は Discord Webhook へ失敗アラートを通知
- **毎週日曜** は週間ダイジェスト (`digest.json`) を自動生成し、生成回に限り Discord へ 1 回投稿。
- **手動実行・外部トリガー**: GitHub の Actions タブ → `IT Info Collector - 定期実行` → `Run workflow`（`notify_at_jst` 空欄なら即時通知）。外部の cron サービス等からさらに厳密な時刻に起動したい場合は、GitHub REST API の `workflow_dispatch`（`POST /repos/muu0726/IT-News/actions/workflows/update.yml/dispatches` に `{"ref": "main", "inputs": {"notify_at_jst": "07:00"}}` 等）を 06:45 / 14:45 JST に呼び出すことで通知時刻を厳密に揃えることも可能です。

## デプロイ互換性
- **GitHub Pages**: GitHub Actions 連携による即時自動デプロイ（推奨）
- **Vercel / Cloudflare Pages / Netlify**: リポジトリ連携で静的ホスティング可能（ビルドステップ不要）

## ライセンス
ソースコードは [MIT License](LICENSE) です（収集・生成された記事データ・要約・RSSフィードは各著作権者に帰属するため対象外）。

