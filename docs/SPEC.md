# IT Info Hub — 仕様書

- **バージョン**: 3.2（2026-12-01 アップデート: セキュリティ強化・採点ルーブリック厳格化・軽量インデックス/データ分割・UX/オンボーディング刷新・CIスリム化）
- **リポジトリ**: https://github.com/muu0726/IT-News
- **ライセンス**: MIT（ソースコードのみ。[LICENSE](../LICENSE) 参照。収集・生成データは各著作権者に帰属）
- **UIデザイン方針**: 絵文字不使用（SVGアイコン・タイポグラフィ・テキストバッジに統一）

---

## 1. 概要

IT 技術ニュースを 8 ソースから1日2回（朝・昼）並列自動収集し、`robots.txt` 準拠・SSRF防御付きで記事本文・OGP/JSON-LD・RSS抜粋・はてなブックマーク件数を取得したうえで **Gemini 2.5 Flash**（Structured Outputs対応、環境変数 `GEMINI_MODEL` で変更可、`x-goog-api-key` ヘッダー認証）により要約・実務示唆・GitHub連携・翻訳・タグ付け・カテゴリ分類・厳格ルーブリックによる重要度スコアリング・デイリーブリーフィング生成を行い、静的サイト（PWA）として GitHub Pages 上で閲覧できるシステム。高スコアの新着記事は Discord / Slack / LINE に自動通知され、収集結果は ITニュース総合 (`feed.xml`)、AI・機械学習 (`feed_ai.xml`)、セキュリティ (`feed_security.xml`)、Web & インフラ (`feed_web.xml`)、ガジェット新製品 (`gadget_feed.xml`) のマルチ系統 RSS フィードとして配信される。

## 2. システム構成

```
┌──────────────────────────────────────────────────────────────┐
│ GitHub Actions (.github/workflows/update.yml)                 │
│   毎日2回（06:45/14:45 収集開始 → 07:00/15:00 通知）         │
│   + workflow_dispatch                                         │
│                                                               │
│  gather.py                                                    │
│   1. 並列収集   Hacker News API + RSS×7 (ThreadPoolExecutor)  │
│   2. 重複除去   URL正規化（トラッキング除去・IDクエリ保持）     │
│   3. 差分再利用 当日分 + 過去3日分の解析済み記事を再利用（当日失敗分は再解析） │
│   4. 本文取得   SSRF/robots.txt検証付き並列8ワーカー抽出      │
│   5. AI解析     Gemini バッチ解析（systemInstruction・XML隔離）│
│   6. 指標付加   複数ソースHOT加点 + はてなブックマーク一括取得  │
│   7. 関連記事   埋め込みベクトルで同一話題をグルーピング        │
│   8. 総括生成   朝刊/夕刊 AIデイリーブリーフィング生成          │
│   9. 保存       data.json / archive/ / search_index(_30d) / trends_30d / 各種RSS │
│  10. 通知       Discord / Slack / LINE（新規かつ score>=80）   │
└──────────────────────────────────────────────────────────────┘
```

## 3. ファイル構成

| パス | 役割 |
|---|---|
| `gather.py` | バックエンド一式（収集・本文取得・解析・グルーピング・保存・通知） |
| `index.html` | フロントエンド SPA（Vanilla JS、共通部分は `shared.css` / `shared.js` を利用） |
| `shared.css` | `index.html` / `gadget.html` 共通のデザイントークン・ベースコンポーネント CSS |
| `shared.js` | `index.html` / `gadget.html` 共通のユーティリティ JS（`window.ITInfoHub`） |
| `sw.js` | Service Worker（HTML/CSS/JS/JSON/XML は Network First、その他静的アセットは Cache First） |
| `manifest.json` | PWA マニフェスト |
| `requirements.txt` | Python 依存（feedparser, requests） |
| `data.json` | 最新の収集結果（自動生成・コミット、スキーマ v2） |
| `feed.xml` | RSS 2.0 フィード（スコア上位20件、自動生成） |
| `digest.json` | 週間ダイジェスト（毎週日曜に自動生成） |
| `archive/YYYY-MM-DD.json` | 日次アーカイブ（自動生成、180日で自動削除） |
| `archive/index.json` | アーカイブファイル名一覧（降順） |
| `gadget.py` | 最新ガジェット情報の収集・解析・保存・通知（§4.12） |
| `gadget.html` | 最新ガジェット情報ページ（§5.5） |
| `gadgets.json` | ガジェット情報（直近30日分を蓄積、自動生成・コミット） |
| `gadgets_new.json` | 新製品のみの軽量ガジェット情報（初期表示用、自動生成・コミット） |
| `icons/` | PWA 用 PNG アイコン（192x192 / 512x512 / apple-touch-icon） |
| `archive/search_index_30d.json` | 直近30日間の高速検索インデックス |
| `wait_until.py` | JST 指定時刻までの共通待機モジュール（日またぎ・2段階分割・ドリフト補正） |
| `.github/workflows/update.yml` | 定期実行ワークフロー |
| `.github/workflows/deploy.yml` | `main` プッシュ時・手動実行時の GitHub Pages デプロイワークフロー |
| `.github/workflows/deploy-pages.yml` | GitHub Pages デプロイ用再利用ワークフロー（`workflow_call`） |
| `.github/actions/setup-python-env` | Python 3.12＋依存インストール共通 Composite Action |
| `.github/actions/upload-pages-site` | `_site/` ステージング＋Pages アーティファクトアップロード共通 Composite Action |
| `docs/SPEC.md` | 本仕様書 |

## 4. バックエンド仕様（gather.py）

### 4.1 データソース

| ソース | 取得方法 | 件数 |
|---|---|---|
| Hacker News | Firebase API（topstories → item） | 上位 8 件 |
| Zenn | `https://zenn.dev/feed` | 5 件 |
| Qiita | 人気記事 Atom フィード | 5 件 |
| はてなブックマーク | ホットエントリー（IT）RSS | 5 件 |
| Publickey | `https://www.publickey1.jp/atom.xml` | 5 件 |
| Dev.to | `https://dev.to/feed` | 5 件 |
| GitHub Blog | `https://github.blog/feed/` | 5 件 |
| arXiv cs.AI | `https://rss.arxiv.org/rss/cs.AI` | 5 件（※土日は配信なし＝0件） |

- HTTP は共通で User-Agent `IT-Info-Collector/1.0 (GitHub Actions Bot)`、タイムアウト 15 秒。
- 取得失敗はソース単位でスキップ（他ソースには影響しない）。
- `published` は `feedparser` の `published_parsed` / `updated_parsed` から **ISO8601 (UTC) に正規化**。パース不能な場合のみ生文字列。

### 4.2 重複除去

`normalize_url()` で `scheme://netloc/path`（末尾 `/` 除去・小文字化・トラッキングパラメータ等の除去、識別用パラメータ `id` / `v` / `p` は保持）に正規化し、最初に出現した記事を保持する。

### 4.3 記事本文の取得

- `ThreadPoolExecutor`（8 ワーカー）で全記事の URL を並列取得（タイムアウト 10 秒）。
- SSRF 防御（`_is_safe_public_url` により `localhost` / プライベートIP / メタデータIP等を拒否、リダイレクト先も検証）および `robots.txt` 確認（`_is_allowed_by_robots`、`RESPECT_ROBOTS_TXT=0` で無効化可）を実施。
- HTML から `<script>/<style>/<nav>` 等を除去し、`<p>` ブロックを優先して本文テキストを抽出（依存パッケージなしの簡易抽出）。先頭 1,500 文字を解析に使用。
- 取得失敗時は RSS 抜粋（`source_basis: "excerpt"`）またはタイトル（`source_basis: "title"`）ベース解析にフォールバックし、UI へ根拠種別を表示する。

### 4.4 Gemini バッチ解析

- **モデル**: `gemini-2.5-flash`（REST API、認証は `x-goog-api-key` ヘッダー、ログ出力時は機密情報を自動マスク、`responseMimeType: application/json`、temperature 0.2、`thinkingConfig.thinkingBudget: 0` で thinking 無効。flash 系モデルのときのみ付与）
- **プロンプトインジェクション対策 & 採点基準**: `systemInstruction` と `<article>` XML タグで外部テキストを隔離し、記事内の指示文を無視。重要度スコアは高得点インフレを防ぐ厳格ルーブリック（通常記事 55〜75 点、80+ は主要トピックのみ）を採用し、根拠不足時の推測生成を禁止。
- **6 記事を 1 リクエストにまとめて解析**。約 45 記事でもリクエスト数は 8 回程度となり、無料枠 15 RPM と衝突しない。
- 出力（記事ごと）: `id` / `title`（英語なら日本語訳）/ `summary`（3 行）/ `tags`（3 個）/ `category`（固定リストから 1 つ）/ `score`（0–100、クランプ済み）/ `score_reason`
- カテゴリ固定リスト: AI・機械学習 / Web・フロントエンド / バックエンド・インフラ / セキュリティ / プログラミング言語 / モバイル / ハードウェア・ガジェット / ビジネス・業界動向 / その他
- **解析状態は `analysis_status` フィールド**（`ok` / `error` / `skipped`）で管理（文字列マッチによる判定は廃止）。
- レート制限対策: リクエスト間 4 秒、429/5xx は指数バックオフ（上限 60 秒、429 の `Retry-After` / `retryDelay` は最大 90 秒まで尊重）で最大 4 回試行（初回 + リトライ 3 回）。
- **Groq API フォールバック**: `GROQ_API_KEY` が設定されている場合、Gemini が 429 で即座にファストフェイル（5xx は短い 1 回リトライ後にファストフェイル）し、Groq OpenAI 互換 REST API（既定 `openai/gpt-oss-20b`、環境変数 `GROQ_MODEL` で変更可、Strict JSON Schema / `json_object` 自動ダウングレード対応）へ自動フォールバックする。バッチ解析は `GROQ_BATCH_SIZE`（既定 2 件）単位でサブ分割して TPM 制限を回避する（週間ダイジェスト・デイリーブリーフィング・ガジェット解析にも対応）。
- 全体タイムアウト 840 秒。超過分は `analysis_status: "skipped"` で埋める。

### 4.5 HOT スコアリング

正規化 URL が複数ソースに出現した記事に `is_hot: true` を付与し、スコアに +20（上限 100）。

### 4.6 関連記事グルーピング

- `gemini-embedding-001`（`batchEmbedContents`、256 次元）でタイトル＋要約の埋め込みを一括取得し、コサイン類似度 ≥ 0.82 のペアを Union-Find でグループ化。
- グループ（2 件以上）に属する記事へ `topic_group`（int）と `topic_size` を付与。
- 埋め込み取得に失敗した場合はタイトルトークンの Jaccard 係数（≥ 0.5）にフォールバック。

### 4.7 出力スキーマ（v2）

`data.json` / `archive/YYYY-MM-DD.json`（同一内容、スコア降順ソート済み）:

```jsonc
{
  "schema_version": 2,
  "generated_at": "2026-07-05T07:58:33+09:00",
  "total_count": 45,
  "success_count": 43,
  "error_count": 2,            // analysis_status が error/skipped の合計
  "gemini_model": "gemini-2.5-flash",
  "briefing": {                // AI デイリーブリーフィング（朝刊/夕刊）
    "edition": "朝刊",
    "generated_at": "2026-07-05T07:58:33+09:00",
    "summary_lines": ["…", "…", "…"],
    "focus_tags": ["AI", "LLM"]
  },
  "articles": [
    {
      "title": "…",             // 日本語化済みタイトル
      "url": "…",
      "source": "Hacker News",
      "published": "…",         // ISO8601 (UTC) に正規化済み
      "hn_score": 48,           // HN のみ
      "hn_comments": 4,         // HN のみ
      "hatena_count": 12,       // はてなブックマーク件数
      "reading_min": 4,         // 推定読了時間（分）
      "summary": "1行目\n2行目\n3行目",
      "actionable_takeaway": "エンジニア実務への影響・実践的示唆",
      "github_repo": "owner/repo", // 該当記事のみ
      "tags": ["AI", "LLM", "GPT"],
      "category": "AI・機械学習",
      "score": 85,              // 0-100
      "score_reason": "…",
      "analysis_status": "ok",  // ok | error | skipped
      "is_hot": false,
      "is_prev_seen": false,    // 過去アーカイブ既出フラグ
      "first_seen": "…",        // 初回観測時刻 (JST)
      "new_at": "…",            // 初回解析成功時刻 (JST)
      "topic_group": 1,         // 関連記事グループID（search_index.json では YYYY-MM-DD#ID に名前空間化）
      "topic_size": 3           // グループ内の記事数（同上）
    }
  ]
}
```

フロントエンドは旧スキーマ（v1: `analysis_status`/`category` なし）のアーカイブも文字列マッチへのフォールバックで表示できる。

### 4.8 RSS フィード出力（feed.xml & カテゴリ別RSS）

総合スコア上位 20 件を `feed.xml` として出力するほか、カテゴリ別フィード（`feed_ai.xml`: AI・機械学習、`feed_security.xml`: セキュリティ、`feed_web.xml`: Web & インフラ）を自動配信。タイトル・リンク・要約・実務示唆・GitHubリンク・pubDate を含み、全テキストは XML エスケープ済み。`index.html` の `<link rel="alternate">` および設定パネルからも参照可能。

### 4.9 週間ダイジェスト（digest.json）

- **毎週日曜（JST）** に生成（ローカル検証用に `FORCE_DIGEST=1` で強制実行可）。
- 直近 7 日分のアーカイブ＋当日分をマージ・重複除去し、スコア 70 以上の上位 25 件を Gemini に渡して総括を生成。
- 出力: `overview`（3〜4 文の総括）/ `trends`（3〜5 個）/ `highlights`（5 件、選定理由付き）/ 期間・件数メタデータ。
- 今回実行で生成された場合（`generated_at == run_at`）のみ Discord にも同内容を embed 投稿（同日 2 回目以降の実行での重複通知を防止）。

### 4.10 通知（Discord / Slack / LINE）

`analysis_status == "ok"` かつ `new_at == generated_at`（今回新着）かつ score ≥ 80 の上位 5 件を対象に、設定済みのチャネルすべてへ送信（絵文字不使用）。`--notify-only` 実行時は `is_generated_today` により `data.json` が当日（JST）生成分であることを検証し、全ソース取得 0 件時は異常終了（`sys.exit(1)`）して前日分による再通知や無言失敗を防ぐ:

| チャネル | 環境変数 | 形式 |
|---|---|---|
| Discord | `DISCORD_WEBHOOK_URL` | embeds（スコアで色分け: 90+ 赤 / 80+ 金、総文字数上限ガード付き） |
| Slack | `SLACK_WEBHOOK_URL` | Block Kit（mrkdwn セクション） |
| LINE | `LINE_CHANNEL_ACCESS_TOKEN` | Messaging API broadcast（テキスト、上位 5 件）※LINE Notify は 2025 年 3 月終了のため Messaging API を使用 |

### 4.11 アーカイブローテーション

`archive/YYYY-MM-DD.json` のうち 180 日より古いものを毎回削除し、`index.json` を再生成する。

### 4.12 最新ガジェット情報（gadget.py）

`gather.py` の共通関数（本文取得・Gemini 呼び出し・URL 正規化・通知時刻待機）を import して動く別スクリプト。
`python gadget.py [--no-notify | --notify-only]`（モードは gather.py と同じ）。

| ソース | フィード |
|---|---|
| ITmedia Mobile / ITmedia PC USER | `rss.itmedia.co.jp/rss/2.0/{mobile,pcuser}.xml` |
| PC Watch / ケータイ Watch / AV Watch | `*.watch.impress.co.jp/data/rss/1.0/{pcw,ktw,avw}/feed.rdf` |
| GIZMODO Japan | `www.gizmodo.jp/index.xml` |

1. **収集**: 各フィード先頭 10 件のうち公開 48 時間以内のもの。
2. **新着抽出・再解析**: `gadgets.json` で解析済み（`analysis_status: ok`）の URL は除外。前回失敗した記事（直近 3 日以内）は 48 時間窓から外れた分も含め残余枠（最大 12 件）で再解析。1 回あたり合計最大 30 件。
3. **解析**: 6 件/リクエストのバッチ（`GADGET_SYSTEM_INSTRUCTION` ＋ `<article>` XML 隔離）で `title` / `summary` / `product_name` / `brand`（主要メーカー表記ゆれを `normalize_brand` で正規化） / `category`（スマートフォン・PC・タブレット・ウェアラブル・オーディオ・カメラ・ゲーム・スマートホーム・その他）/ `is_new_product`（新製品の発表・発売・予約開始なら true。レビュー・セール・アップデート等は false）/ `price` / `price_yen`（本体一括価格の日本円整数、月額・不明は null）/ `release_date` / `score`（注目度）/ `score_reason` を生成。解析に初めて成功した記事に `new_at`（その実行の `generated_at`）を付与。
4. **保存**: `gadgets.json`（`schema_version: 1`、`generated_at`、`items` 新着順）および新製品のみの軽量版 `gadgets_new.json` を保存。`analysis_status == "ok"` の記事は `first_seen` から 30 日、未解析失敗記事（`error` / `skipped`）は 3 日を超えたものを削除。
5. **通知**: `new_at == generated_at` かつ `is_new_product` かつ `score >= 60` の記事を注目度順に最大 **3 件**（`product_name` を正規化して同一製品は 1 件に集約）。IT ニュースとは別メッセージで Discord / Slack / LINE に送信し、該当 0 件なら送らない。同日に再実行しても新着が無いため二重通知にならない。`generated_at` が今日（JST）でない `gadgets.json`（収集失敗日にリポジトリに残る前日分）からは通知しない。

## 5. フロントエンド仕様（index.html）

依存フレームワークなしの Vanilla JS SPA。Google Fonts のみ外部依存。

### 5.1 セキュリティ（XSS / CSP 対策）

- Content-Security-Policy (CSP) メタタグによりスクリプト/スタイル/接続先を制限（`default-src 'self'`、`object-src 'none'`、`connect-src 'self'`）。
- 記事データ由来の全テキスト（タイトル・要約・タグ・カテゴリ・スコア理由・ソース名）は `esc()` で HTML エスケープしてから挿入。
- URL は `safeUrl()` で `http(s)://` 以外を `#` に置換。
- イベントハンドラは URL 等を DOM 属性に埋め込まず、描画済み配列のインデックス（`data-idx`）参照で解決。
- 設定パネル・ダイジェスト・タブ等の動的 UI は `textContent` / `createElement` で構築。

### 5.2 機能一覧

| 機能 | 実装 |
|---|---|
| 初回オンボーディング | 初回訪問時に関心タグ選択バナーを表示し、即座にキーワード登録＆おすすめ順を有効化 |
| 記事カード | スコアバッジ、金/銀ボーダー、HOT・NEW・既出・FOR YOU・抜粋要約/タイトル推測・解析エラー・未解析・KW・関連 バッジ、カテゴリ、読了時間、B!数、3行要約、一言メモ、タグ、ソース、公開日、スコア理由 |
| AIブリーフィング | `data.briefing`（朝刊/夕刊・3行要約・注目トピックタグ）を折りたたみバナーで表示 |
| ソースタブ | **データから動的生成**（件数順、件数バッジ付き）。ソース追加は gather.py の 1 行変更で反映 |
| 並び替え | スコア順 / おすすめ順（ローカル親和性スコア加算）/ 新着順 / はてブ数順 / HN注目度順 / ソース順 |
| カテゴリフィルタ | プルダウン（件数付き、データから動的生成） |
| テキスト検索 | タイトル・要約・タグ・カテゴリ・ドメイン・個人メモの AND / 除外（`-word`）検索 |
| 全期間検索 | `archive/search_index_30d.json` を優先読込し、必要時に `archive/search_index.json`（180日分）へ拡張 |
| URL状態同期 | 検索・ソース・カテゴリ・タグ・ソート・アーカイブ日付等を `URLSearchParams` で URL に同期・復元 |
| タグ / 関連グループ絞り込み | クリックで絞り込み、ツールバーのチップから解除。トピック集約モード対応 |
| お気に入り & 一言メモ | 正規化URLで統一管理しお気に入りスナップショットを保存 + インライン一言メモ（`n` キー対応、局所DOM更新） |
| 既読・既出管理 | 既読記録（上限3,000件）、「未読のみ」フィルタ、「既出を隠す」フィルタ |
| キーワード購読 & ミュート | 最大20語のキーワード購読（KWバッジ・絞り込み）、最大30件のNGワード・ドメイン・タグミュート |
| トレンド統計 | 直近30日のアーカイブから日別記事数・頻出タグ TOP10・ソース別平均スコア・カテゴリ別記事数を SVG 描画 |
| 週間ダイジェスト | digest.json（8日以内のもの）をバナー表示。総括・トレンドチップ・ハイライト5件 |
| 新着通知 | オプトイン（Notification API）。ページ表示時に未通知の高スコア記事（80+）をブラウザ通知 |
| 設定の書き出し/読み込み | IT News / Gadget Hub 両方の設定・お気に入り・メモ・既読を検証付き Base64 コードでエクスポート/インポート |
| テーマ | OS 連動 + 手動トグル、チャートも追随 |
| アーカイブ切替 | プルダウンで過去日データ読み込み（旧スキーマ互換） |

### 5.3 localStorage キー

| キー | 内容 |
|---|---|
| `itinfohub_favorites` | お気に入り正規化 URL の配列 |
| `itinfohub_favorite_items` | お気に入り記事のスナップショット辞書（最大 1,000 件） |
| `itinfohub_memos` | 正規化 URL ごとの一言メモ連想配列（各最大300文字、最大500件） |
| `itinfohub_theme` | `"light"` / `"dark"` |
| `itinfohub_read` | 既読正規化 URL の配列（上限 3,000） |
| `itinfohub_keywords` | 購読キーワードの配列（上限 20） |
| `itinfohub_muted` | ミュート語の配列（上限 30） |
| `itinfohub_hide_seen` | 既出記事非表示フラグ（bool） |
| `itinfohub_topic_collapse` | トピック集約表示フラグ（bool） |
| `itinfohub_briefing_open` | デイリーブリーフィング展開状態（bool） |
| `itinfohub_onboarded` | 初回オンボーディング完了フラグ（bool） |
| `itinfohub_notify` | 通知オプトイン（bool） |
| `itinfohub_notified` | 通知済み URL の配列（上限 500） |
| `itinfohub_density` | 表示密度（`"standard"` / `"compact"`） |
| `itinfohub_gadget_favorites` | ガジェットお気に入り正規化 URL の配列 |
| `itinfohub_gadget_favorite_items` | ガジェットお気に入りスナップショット辞書（最大 1,000 件） |
| `itinfohub_gadget_read` | ガジェット既読正規化 URL の配列（上限 3,000） |
| `itinfohub_gadget_group` | ガジェット製品名寄せ表示フラグ（bool） |
| `itinfohub_gadget_compare` | ガジェット比較選択正規化 URL の配列（最大 4） |

### 5.4 PWA / Service Worker

- キャッシュ名 `itinfohub-v13`。PNG アイコン（`icons/icon-192.png`, `icons/icon-512.png`, `icons/apple-touch-icon.png`）を同梱。
- **HTML（ナビゲーション）・CSS・JS・JSON・XML**: Network First（クエリ文字列を除いた正規化 URL キーでキャッシュ管理、オフラインかつ未キャッシュ時は 503 応答。大容量の `archive/search_index.json` / `archive/search_index_30d.json` / `gadgets.json` および個別 `archive/YYYY-MM-DD.json` はキャッシュ肥大防止のためキャッシュ対象外、軽量 `gadgets_new.json` はキャッシュ対象） — フロント更新・データ更新が即時反映され、オフライン時のみキャッシュを返す。
- その他静的アセット: Cache First（オフライン時 503 フォールバック）。非 `GET` や非 `http(s)` リクエストは素通り。

### 5.5 最新ガジェット情報ページ（gadget.html）

- 初期表示では軽量な `gadgets_new.json` を読み込み、「新製品のみ」を解除した場合のみ全量 `gadgets.json` を遅延取得する Vanilla JS ページ。`shared.css` / `shared.js`（`window.ITInfoHub`）およびテーマ `itinfohub_theme` を `index.html` と共有。
- カード: 注目度バッジ、製品名（記事リンク）、新製品 / 関連記事 バッジ、今回の新着に NEW、抜粋要約/タイトル推測バッジ、カテゴリ・ブランド・価格・発売日、3 行要約、複数メディア記事の名寄せ表示。
- 横並びスペック比較: 最大 4 製品を選択し、メーカー・分類・価格・発売日・注目度・メディア・要約をモーダル表で比較＆Markdownテーブルとしてコピー可能。
- 絞り込み・ソート: カテゴリタブ、「新製品のみ」、「製品名寄せ」、検索対応ブランドコンボボックス（datalist）・価格帯・メディアフィルタ、新着順 / 注目度順 / ブランド順 / 価格順ソート、URL 状態同期。専用 RSS (`gadget_feed.xml`) 配信対応。
- index.html ヘッダーのナビゲーションスイッチから遷移。SW のプリキャッシュ対象。

## 6. CI/CD（.github/workflows/update.yml）

- トリガー: cron `37 13 * * *`（前日 JST 22:37 起動 → `06:45` 収集 → `07:00` 通知）および `37 21 * * *`（当日 JST 06:37 起動 → `14:45` 収集 → `15:00` 通知）の 1 日 2 回 + `workflow_dispatch`（任意入力 `notify_at_jst`）
  - GitHub Actions の cron 遅延（4〜9時間）を吸収するため、奇数分に約 8 時間 23 分前倒し起動し、2 段階の待機ジョブ（`wait_1`: 最大 250 分 / `wait_2`: 最大 260 分）で収集開始時刻（`06:45` / `14:45` JST）まで待機する（`workflow_dispatch` 時は自動スキップ）。
- Python 3.12、pip キャッシュあり、全公式アクションは Node 24 対応版を使用。6 ジョブ構成:
  - **wait_1**（`schedule` 時のみ、timeout 270 分）: `github.event.schedule` から枠別の収集/通知時刻（`06:45`/`07:00` または `14:45`/`15:00`）を出力し、`wait_until.py` で最大 15,000 秒待機
  - **wait_2**（`schedule` かつ `wait_1.outputs.done != 'true'` のときのみ、timeout 280 分）: `wait_until.py` で残り時間（最大 15,600 秒）を待機
  - **collect**（`needs: [wait_1, wait_2]`、timeout 30 分、concurrency `collect`、`ref: main` 明示チェックアウト）: `./.github/actions/setup-python-env` → `pytest` & `node --test test_frontend.mjs` → `gather.py --no-notify` → `gadget.py --no-notify`（`continue-on-error: true` かつ `gadget_outcome` を出力）→ 通知用データを artifact 保存 → `git commit` 後に `git pull --rebase --autostash origin main` & `git push` → `./.github/actions/upload-pages-site` で静的配信ファイルのみ `_site/` にステージングして Pages artifact をアップロード
  - **deploy**（`needs: collect`、`.github/workflows/deploy-pages.yml` を呼び出し、timeout 15 分、concurrency `pages`）: `github-pages` artifact の反映を待機後、`actions/deploy-pages` で GitHub Pages へデプロイ
  - **notify**（`needs: [wait_1, collect, deploy]`、timeout 45 分、`ref: main` 明示チェックアウト）: artifact を取得 → `gather.py --notify-only`（`wait_1.outputs.notify_at` を優先、最大待機 1800 秒）→ `gadget.py --notify-only`（`continue-on-error: true` かつ `gadget_notify_outcome` を出力）
  - **alert**: `wait_1` / `wait_2` の失敗・キャンセル、または `collect` / `deploy` / `notify` が `success` 以外、またはガジェット収集/通知の `outcome == 'failure'` 時に確実に Discord アラート送信
- Secrets: `GEMINI_API_KEY`（必須）, `GROQ_API_KEY`（任意: Gemini 429/503 時のフォールバック用）, `DISCORD_WEBHOOK_URL` / `SLACK_WEBHOOK_URL` / `LINE_CHANNEL_ACCESS_TOKEN`（任意）
- **外部スケジューラとの併用（任意）**: より厳密な定時配信を行いたい場合は、任意の外部 cron サービスから `POST https://api.github.com/repos/muu0726/IT-News/actions/workflows/update.yml/dispatches` へ `{"ref": "main", "inputs": {"notify_at_jst": "07:00"}}`（または `"15:00"`）を 06:50 / 14:50 JST 等に送信できる。

## 7. 残存する制約

1. **要約の正確性**: SPA サイトやペイウォール記事では OGP / JSON-LD またはタイトルベースの解析にフォールバックする。
2. **プッシュ通知**: 静的ホスティングのみで購読管理サーバーがないため、ブラウザのバックグラウンド Web Push は不可（Discord / Slack / LINE 通知で補完）。
3. **お気に入り・メモの同期**: 自動クラウド同期ではなく、Base64 設定コードのエクスポート/インポート方式。
