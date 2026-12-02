import pytest
import json
from datetime import datetime

import gather
from gather import JST, parse_json_safely, extract_text_from_gemini_response, wait_until_notify_time

def test_parse_json_safely_pure_json():
    text = '[{"id": 1, "title": "Test"}]'
    res = parse_json_safely(text)
    assert isinstance(res, list)
    assert res[0]["title"] == "Test"

def test_parse_json_safely_with_markdown():
    text = "```json\n[{\"id\": 1}]\n```"
    res = parse_json_safely(text)
    assert res == [{"id": 1}]

def test_parse_json_safely_with_prefix_suffix():
    text = "以下が要求されたJSONです：\n```json\n[{\"id\": 2}]\n```\nよろしくお願いします。"
    res = parse_json_safely(text)
    assert res == [{"id": 2}]

def test_parse_json_safely_object():
    text = "```json\n{\"error\": \"failed\"}\n```"
    res = parse_json_safely(text)
    assert res == {"error": "failed"}

def test_parse_json_safely_invalid_json():
    text = "これはJSONではありません"
    res = parse_json_safely(text)
    assert res is None

def test_extract_text_from_gemini_response_valid():
    data = {
        "candidates": [
            {
                "finishReason": "STOP",
                "content": {
                    "parts": [{"text": "Hello world"}]
                }
            }
        ]
    }
    assert extract_text_from_gemini_response(data) == "Hello world"

def test_extract_text_from_gemini_response_invalid_finish_reason():
    data = {
        "candidates": [
            {
                "finishReason": "SAFETY",
                "content": {
                    "parts": [{"text": "Blocked"}]
                }
            }
        ]
    }
    assert extract_text_from_gemini_response(data) is None

def test_extract_text_from_gemini_response_malformed():
    data = {"unexpected": "format"}
    assert extract_text_from_gemini_response(data) is None

@pytest.fixture
def sleeps(monkeypatch):
    calls = []
    monkeypatch.setattr(gather.time, "sleep", lambda sec: calls.append(sec))
    return calls

def test_wait_until_notify_time_unset(monkeypatch, sleeps):
    monkeypatch.delenv("NOTIFY_AT_JST", raising=False)
    now = datetime(2026, 9, 14, 4, 30, tzinfo=JST)
    assert wait_until_notify_time(now) == 0.0
    assert sleeps == []

def test_wait_until_notify_time_before(monkeypatch, sleeps):
    monkeypatch.setenv("NOTIFY_AT_JST", "07:00")
    # 06:15 -> 07:00 まで 45分 (2700秒 <= 3600秒) 待機
    now = datetime(2026, 9, 14, 6, 15, tzinfo=JST)
    assert wait_until_notify_time(now) == 45 * 60
    assert sleeps == [45 * 60]

def test_wait_until_notify_time_exceeds_max_wait(monkeypatch, sleeps):
    monkeypatch.setenv("NOTIFY_AT_JST", "07:00")
    # 04:30 -> 07:00 は 2.5時間 (> デフォルト 1時間) のため待機せず即時通知
    now = datetime(2026, 9, 14, 4, 30, tzinfo=JST)
    assert wait_until_notify_time(now) == 0.0
    assert sleeps == []

def test_wait_until_notify_time_custom_max_wait(monkeypatch, sleeps):
    monkeypatch.setenv("NOTIFY_AT_JST", "07:00")
    monkeypatch.setenv("NOTIFY_MAX_WAIT_SEC", "10800")
    # max_wait_sec が 3時間の場合は 2.5時間待機する
    now = datetime(2026, 9, 14, 4, 30, tzinfo=JST)
    assert wait_until_notify_time(now) == 2.5 * 3600
    assert sleeps == [2.5 * 3600]

def test_wait_until_notify_time_after(monkeypatch, sleeps):
    monkeypatch.setenv("NOTIFY_AT_JST", "07:00")
    now = datetime(2026, 9, 14, 7, 45, tzinfo=JST)
    assert wait_until_notify_time(now) == 0.0
    assert sleeps == []

def test_wait_until_notify_time_invalid(monkeypatch, sleeps):
    monkeypatch.setenv("NOTIFY_AT_JST", "7時")
    now = datetime(2026, 9, 14, 6, 15, tzinfo=JST)
    assert wait_until_notify_time(now) == 0.0
    assert sleeps == []

def test_wait_until_notify_time_multiple_slots(monkeypatch, sleeps):
    monkeypatch.setenv("NOTIFY_AT_JST", "07:00,15:00")
    # 06:15 -> 07:00 まで 45分待機 (<= 1h)
    now_morning = datetime(2026, 9, 14, 6, 15, tzinfo=JST)
    assert wait_until_notify_time(now_morning) == 45 * 60
    # 09:57 -> 07:00 は過ぎており、15:00 までは 5時間 (> 1h) なので遅延とみなし即時通知
    now_delay = datetime(2026, 9, 14, 9, 57, tzinfo=JST)
    assert wait_until_notify_time(now_delay) == 0.0
    # 14:15 -> 15:00 まで 45分待機 (<= 1h)
    now_afternoon = datetime(2026, 9, 14, 14, 15, tzinfo=JST)
    assert wait_until_notify_time(now_afternoon) == 45 * 60
    # 15:30 -> 両方過ぎているので即時 (0秒)
    now_evening = datetime(2026, 9, 14, 15, 30, tzinfo=JST)
    assert wait_until_notify_time(now_evening) == 0.0
    assert sleeps == [45 * 60, 45 * 60]


def test_wait_until_notify_time_cross_day(monkeypatch, sleeps):
    monkeypatch.setenv("NOTIFY_AT_JST", "00:00")
    now = datetime(2026, 9, 14, 23, 50, tzinfo=JST)
    assert wait_until_notify_time(now) == 10 * 60
    assert sleeps == [10 * 60]

class _FakeResp:
    status_code = 200
    def json(self):
        return {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "[]"}]}}]}

def _capture_gemini_payload(monkeypatch, model):
    captured = {}
    def fake_post(url, json=None, headers=None, timeout=None):
        assert "key=" not in url
        assert headers == {"x-goog-api-key": "dummy-key"}
        captured["payload"] = json
        return _FakeResp()
    monkeypatch.setattr(gather, "GEMINI_MODEL", model)
    monkeypatch.setattr(gather.requests, "post", fake_post)
    assert gather.call_gemini_rest("prompt", "dummy-key") == []
    return captured["payload"]["generationConfig"]

def test_call_gemini_rest_disables_thinking_for_flash(monkeypatch):
    config = _capture_gemini_payload(monkeypatch, "gemini-2.5-flash")
    assert config["thinkingConfig"] == {"thinkingBudget": 0}

def test_call_gemini_rest_keeps_thinking_for_non_flash(monkeypatch):
    config = _capture_gemini_payload(monkeypatch, "gemini-2.5-pro")
    assert "thinkingConfig" not in config

def _write_json(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")

def test_load_today_digest(monkeypatch, tmp_path):
    digest_file = tmp_path / "digest.json"
    monkeypatch.setattr(gather, "DIGEST_FILE", str(digest_file))
    assert gather.load_today_digest() is None  # ファイルなし

    _write_json(digest_file, {"generated_at": "2020-01-05T07:00:00+09:00"})
    assert gather.load_today_digest() is None  # 古いダイジェスト

    today = datetime.now(JST).isoformat()
    _write_json(digest_file, {"generated_at": today, "overview": "x"})
    assert gather.load_today_digest()["overview"] == "x"

def _setup_notify_env(monkeypatch, tmp_path, data_obj, digest_obj=None):
    data_file = tmp_path / "data.json"
    digest_file = tmp_path / "digest.json"
    _write_json(data_file, data_obj)
    if digest_obj is not None:
        _write_json(digest_file, digest_obj)
    monkeypatch.setattr(gather, "DATA_FILE", str(data_file))
    monkeypatch.setattr(gather, "DIGEST_FILE", str(digest_file))
    monkeypatch.delenv("NOTIFY_AT_JST", raising=False)
    sent = {}
    monkeypatch.setattr(gather, "send_notifications", lambda arts: sent.setdefault("articles", arts))
    monkeypatch.setattr(gather, "send_digest_notification", lambda d: sent.setdefault("digest", d))
    return sent


def test_notify_from_saved(monkeypatch, tmp_path, sleeps):
    run_at = datetime.now(JST).isoformat()
    sent = _setup_notify_env(
        monkeypatch,
        tmp_path,
        {"generated_at": run_at, "articles": [{"title": "A", "score": 90}]},
        digest_obj={"generated_at": run_at},
    )

    gather.notify_from_saved()
    assert sent["articles"] == [{"title": "A", "score": 90}]
    assert "digest" in sent
    assert sleeps == []


def test_normalize_url_keeps_id_params_and_strips_utm():
    u1 = "https://example.com/post/?utm_source=rss&utm_medium=feed"
    assert gather.normalize_url(u1) == "https://example.com/post"
    hn1 = "https://news.ycombinator.com/item?id=100&utm_source=x"
    hn2 = "https://news.ycombinator.com/item?id=200"
    assert gather.normalize_url(hn1) == "https://news.ycombinator.com/item?id=100"
    assert gather.normalize_url(hn1) != gather.normalize_url(hn2)


def test_extract_main_text_prefers_article_block():
    sidebar = "<div class='sidebar'><p>" + ("ノイズ " * 120) + "</p></div>"
    main = "<article><p>" + ("本文テキストです。" * 40) + "</p></article>"
    text = gather.extract_main_text(f"<html><body>{sidebar}{main}</body></html>")
    assert "本文テキストです" in text
    assert "ノイズ" not in text


def test_extract_main_text_falls_back_to_ogp_and_json_ld():
    html_doc = """
    <html>
    <head>
      <meta property="og:description" content="OGPの概要説明テキストです。">
      <script type="application/ld+json">
        {"@context": "https://schema.org", "articleBody": "JSON-LD構造化データの本文です。"}
      </script>
    </head>
    <body><div id="app">Loading...</div></body>
    </html>
    """
    text = gather.extract_main_text(html_doc)
    assert "OGPの概要説明テキストです" in text
    assert "JSON-LD構造化データの本文です" in text


def test_call_gemini_rest_passes_response_schema(monkeypatch):
    captured = {}

    def fake_post(url, json=None, headers=None, timeout=None):
        assert "key=" not in url
        assert headers == {"x-goog-api-key": "dummy-key"}
        captured["payload"] = json
        return _FakeResp()

    monkeypatch.setattr(gather.requests, "post", fake_post)
    gather.call_gemini_rest("prompt", "dummy-key", response_schema=gather.BATCH_ANALYSIS_SCHEMA)
    config = captured["payload"]["generationConfig"]
    assert config["responseSchema"] == gather.BATCH_ANALYSIS_SCHEMA


def test_reuse_and_merge_today_articles():
    run1_ts = "2026-10-29T07:00:00+09:00"
    run2_ts = "2026-10-29T15:00:00+09:00"
    existing_today = [
        {
            "title": "Article A",
            "url": "https://example.com/a",
            "score": 85,
            "summary": "a\nb\nc",
            "score_reason": "Good",
            "tags": ["AI"],
            "category": "AI・機械学習",
            "analysis_status": "ok",
            "new_at": run1_ts,
        },
        {
            "title": "Article B (Morning only)",
            "url": "https://example.com/b",
            "score": 75,
            "summary": "x\ny\nz",
            "analysis_status": "ok",
            "new_at": run1_ts,
        },
    ]
    fetched = [
        {"title": "Article A", "url": "https://example.com/a?utm_source=rss", "is_hot": True},
        {"title": "Article C (Afternoon new)", "url": "https://example.com/c", "is_hot": False},
    ]
    reused, to_analyze = gather.reuse_analyzed_articles(fetched, existing_today)
    assert len(reused) == 1
    assert len(to_analyze) == 1
    assert reused[0]["score"] == 85
    assert reused[0]["new_at"] == run1_ts
    assert to_analyze[0]["title"] == "Article C (Afternoon new)"

    # Simulate analyzing Article C
    to_analyze[0].update({"score": 92, "analysis_status": "ok"})
    merged = gather.merge_today_articles(existing_today, reused + to_analyze, run2_ts)
    assert len(merged) == 3
    by_title = {m["title"]: m for m in merged}
    assert by_title["Article A"]["new_at"] == run1_ts
    assert by_title["Article B (Morning only)"]["new_at"] == run1_ts
    assert by_title["Article C (Afternoon new)"]["new_at"] == run2_ts


def test_notify_from_saved_filters_only_latest_run(monkeypatch, tmp_path, sleeps):
    sent = _setup_notify_env(
        monkeypatch,
        tmp_path,
        {
            "generated_at": "2026-10-29T15:00:00+09:00",
            "articles": [
                {"title": "Morning Art", "score": 90, "new_at": "2026-10-29T07:00:00+09:00"},
                {"title": "Afternoon Art", "score": 88, "new_at": "2026-10-29T15:00:00+09:00"},
            ],
        },
    )
    gather.notify_from_saved(now=datetime(2026, 10, 29, 15, 0, tzinfo=JST))
    assert len(sent["articles"]) == 1
    assert sent["articles"][0]["title"] == "Afternoon Art"


def test_build_search_index(tmp_path):
    arch_dir = tmp_path / "archive"
    arch_dir.mkdir()
    _write_json(
        arch_dir / "2026-10-28.json",
        {"articles": [{"title": "Old", "url": "https://example.com/1", "score": 70, "body": "heavy"}]},
    )
    _write_json(
        arch_dir / "2026-10-29.json",
        {
            "articles": [
                {"title": "Updated", "url": "https://example.com/1", "score": 80, "body": "heavy"},
                {"title": "New", "url": "https://example.com/2", "score": 90},
            ]
        },
    )
    idx_path = arch_dir / "search_index.json"

    payload = gather.build_search_index(str(arch_dir), str(idx_path))
    assert payload["total_count"] == 2
    assert payload["days_count"] == 2
    assert payload["articles"][0]["title"] == "Updated"
    assert "body" not in payload["articles"][0]
    assert idx_path.exists()


def test_estimate_reading_minutes_ja_and_en(monkeypatch):
    # 日本語: 1800文字 -> 約3分
    ja_text = "あ" * 1800
    assert gather.estimate_reading_minutes(ja_text) == 3
    # 英語: 660単語 -> 約3分
    en_text = " ".join(["architecture"] * 660)
    assert gather.estimate_reading_minutes(en_text) == 3
    # 短文は最小1分
    assert gather.estimate_reading_minutes("短いテキスト") == 1

    class _HtmlResp:
        ok = True
        headers = {"Content-Type": "text/html; charset=utf-8"}
        text = "<html><body><article><p>" + ("技術記事の本文テキストです。" * 200) + "</p></article></body></html>"

    monkeypatch.setattr(gather.requests, "get", lambda *a, **kw: _HtmlResp())
    art = {"url": "https://example.com/long-article"}
    gather._fetch_one_body(art)
    assert len(art["_body"]) <= gather.BODY_MAX_CHARS
    assert art["reading_min"] >= 4


def test_fetch_hatena_counts_batches_and_normalizes(monkeypatch):
    calls = []

    class _HatenaResp:
        status_code = 200

        def __init__(self, params):
            self._urls = [u for k, u in params if k == "url"]

        def json(self):
            return {u: idx + 10 for idx, u in enumerate(self._urls)}

    def fake_get(url, params=None, headers=None, timeout=None):
        calls.append(params)
        return _HatenaResp(params)

    monkeypatch.setattr(gather.requests, "get", fake_get)
    articles = [{"url": f"https://example.com/item-{i}"} for i in range(55)]
    gather.fetch_hatena_counts(articles)
    # 55件 -> 50件 + 5件 の2バッチに分割されること
    assert len(calls) == 2
    assert articles[0]["hatena_count"] == 10
    assert articles[54]["hatena_count"] == 14


def test_load_recent_past_articles_and_prev_seen_suppression(monkeypatch, tmp_path, sleeps):
    arch_dir = tmp_path / "archive"
    arch_dir.mkdir()
    monkeypatch.setattr(gather, "ARCHIVE_DIR", str(arch_dir))

    # 2026-10-28 (前日) のアーカイブ
    _write_json(
        arch_dir / "2026-10-28.json",
        {
            "generated_at": "2026-10-28T15:00:00+09:00",
            "articles": [
                {
                    "title": "Yesterday Hit",
                    "url": "https://example.com/yesterday",
                    "summary": "s1\ns2\ns3",
                    "tags": ["Rust"],
                    "category": "プログラミング言語",
                    "score": 92,
                    "score_reason": "Great",
                    "analysis_status": "ok",
                    "new_at": "2026-10-28T15:00:00+09:00",
                }
            ],
        },
    )

    now = datetime(2026, 10, 29, 7, 0, tzinfo=JST)
    run_at = now.isoformat()
    past_map = gather.load_recent_past_articles(now, days=3)
    assert "https://example.com/yesterday" in past_map

    fetched = [
        {"title": "Yesterday Hit raw", "url": "https://example.com/yesterday?utm_source=hn"},
        {"title": "Brand New Today", "url": "https://example.com/today-new"},
    ]
    reused, to_analyze = gather.reuse_analyzed_articles(fetched, [], past_map)
    assert len(reused) == 1
    assert reused[0]["is_prev_seen"] is True
    assert reused[0]["new_at"] == "2026-10-28T15:00:00+09:00"
    assert len(to_analyze) == 1

    to_analyze[0].update({"score": 88, "analysis_status": "ok", "new_at": run_at})
    merged = gather.merge_today_articles([], reused + to_analyze, run_at)

    # 保存して notify_from_saved が既出記事を通知しないことを確認
    data_file = tmp_path / "data.json"
    digest_file = tmp_path / "digest.json"
    _write_json(data_file, {"generated_at": run_at, "articles": merged})
    monkeypatch.setattr(gather, "DATA_FILE", str(data_file))
    monkeypatch.setattr(gather, "DIGEST_FILE", str(digest_file))
    monkeypatch.delenv("NOTIFY_AT_JST", raising=False)

    sent = {}
    monkeypatch.setattr(gather, "send_notifications", lambda arts: sent.setdefault("articles", arts))
    gather.notify_from_saved(now=now)
    assert [a["title"] for a in sent["articles"]] == ["Brand New Today"]


def test_generate_daily_briefing_ai_and_fallback(monkeypatch):
    articles = [
        {"title": "LLM高速化", "source": "Zenn", "score": 90, "tags": ["LLM", "AI"], "category": "AI・機械学習", "analysis_status": "ok"},
        {"title": "Rust 2.0動向", "source": "Publickey", "score": 85, "tags": ["Rust", "AI"], "category": "プログラミング言語", "analysis_status": "ok"},
        {"title": "ゼロトラスト設計", "source": "Qiita", "score": 80, "tags": ["Security"], "category": "セキュリティ", "analysis_status": "ok"},
    ]

    # 1. APIキー未設定時のフォールバック検証（朝刊）
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    bf_fallback = gather.generate_daily_briefing(articles, run_at="2026-10-29T06:30:00+09:00")
    assert bf_fallback["edition"] == "朝刊"
    assert len(bf_fallback["summary_lines"]) == 3
    assert bf_fallback["focus_tags"][0] == "AI"

    # 2. Gemini API 成功時の検証（夕刊 + 絵文字除去）
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key")
    monkeypatch.setattr(
        gather,
        "call_gemini_rest",
        lambda prompt, key, response_schema=None: {
            "edition": "夕刊",
            "summary_lines": ["\U0001F680 LLM推論最適化が急進", "Rust採用事例が拡大", "ゼロトラスト運用が標準化"],
            "focus_tags": ["\U0001F525LLM", "Rust"],
        },
    )
    bf_ai = gather.generate_daily_briefing(articles, run_at="2026-10-29T14:30:00+09:00")
    assert bf_ai["edition"] == "夕刊"
    assert bf_ai["summary_lines"][0] == "LLM推論最適化が急進"
    assert bf_ai["focus_tags"][0] == "LLM"


def test_fetch_hackernews_preserves_story_order(monkeypatch):
    class _TopResp:
        def json(self):
            return [101, 102, 103]

    class _ItemResp:
        def __init__(self, sid):
            self._sid = sid

        def json(self):
            return {"title": f"HN-{self._sid}", "url": f"https://example.com/{self._sid}", "time": 1700000000, "score": self._sid, "descendants": 5}

    def fake_safe_get(url, timeout=15):
        if url == gather.HN_TOP_URL:
            return _TopResp()
        sid = int(url.split("/")[-1].replace(".json", ""))
        return _ItemResp(sid)

    monkeypatch.setattr(gather, "safe_get", fake_safe_get)
    res = gather.fetch_hackernews()
    assert [a["title"] for a in res] == ["HN-101", "HN-102", "HN-103"]


def test_extract_github_repo():
    # URL 判定
    assert gather.extract_github_repo("https://github.com/facebook/react") == "facebook/react"
    assert gather.extract_github_repo("https://github.com/astral-sh/uv/releases/tag/0.1.0") == "astral-sh/uv"
    assert gather.extract_github_repo("https://github.com/torvalds/linux.git") == "torvalds/linux"
    # 予約語の除外
    assert gather.extract_github_repo("https://github.com/features") is None
    assert gather.extract_github_repo("https://github.com/pricing") is None
    # 本文テキストからの抽出
    body = "詳細は https://github.com/huggingface/transformers を参照してください。"
    assert gather.extract_github_repo("https://example.com/article", body) == "huggingface/transformers"


def test_batch_analysis_schema_and_item_mapping():
    props = gather.BATCH_ANALYSIS_SCHEMA["items"]["properties"]
    required = gather.BATCH_ANALYSIS_SCHEMA["items"]["required"]
    assert "actionable_takeaway" in props
    assert "github_repo" in props
    assert "actionable_takeaway" in required
    assert "github_repo" in required


def test_generate_rss_feed_category_and_overall(tmp_path, monkeypatch):
    feed_file = tmp_path / "feed.xml"
    monkeypatch.setattr(gather, "FEED_FILE", str(feed_file))

    cat_feeds = {
        str(tmp_path / "feed_ai.xml"): {
            "title": "IT Info Hub — AI・機械学習",
            "description": "AI関連",
            "categories": ["AI・機械学習"],
            "top_n": 10,
        },
        str(tmp_path / "feed_security.xml"): {
            "title": "IT Info Hub — セキュリティ",
            "description": "セキュリティ関連",
            "categories": ["セキュリティ"],
            "top_n": 10,
        },
    }
    monkeypatch.setattr(gather, "CATEGORY_FEEDS", cat_feeds)

    articles = [
        {
            "title": "AI Article",
            "url": "https://example.com/ai",
            "category": "AI・機械学習",
            "score": 95,
            "summary": "AI summary",
            "actionable_takeaway": "Try the new model weights",
            "github_repo": "owner/ai-repo",
            "published": "2026-11-01T00:00:00+00:00",
        },
        {
            "title": "Sec Article",
            "url": "https://example.com/sec",
            "category": "セキュリティ",
            "score": 88,
            "summary": "Sec summary",
            "actionable_takeaway": "Update lockfile immediately",
            "published": "2026-11-01T01:00:00+00:00",
        },
    ]

    gather.generate_rss_feed(articles)

    assert feed_file.exists()
    feed_content = feed_file.read_text(encoding="utf-8")
    assert "AI Article" in feed_content
    assert "Sec Article" in feed_content
    assert "実務示唆: Try the new model weights" in feed_content

    ai_feed = tmp_path / "feed_ai.xml"
    assert ai_feed.exists()
    ai_content = ai_feed.read_text(encoding="utf-8")
    assert "AI Article" in ai_content
    assert "Sec Article" not in ai_content

    sec_feed = tmp_path / "feed_security.xml"
    assert sec_feed.exists()
    sec_content = sec_feed.read_text(encoding="utf-8")
    assert "Sec Article" in sec_content
    assert "AI Article" not in sec_content


def test_parse_iso_datetime():
    # 有効な ISO8601 UTC
    dt = gather.parse_iso_datetime("2026-11-05T12:30:00Z")
    assert dt is not None
    assert dt.year == 2026 and dt.month == 11 and dt.day == 5 and dt.hour == 12

    # タイムゾーンオフセット付き
    dt_jst = gather.parse_iso_datetime("2026-11-05T21:30:00+09:00")
    assert dt_jst is not None
    assert dt_jst.utcoffset().total_seconds() == 9 * 3600

    # 無効な入力
    assert gather.parse_iso_datetime("") is None
    assert gather.parse_iso_datetime(None) is None
    assert gather.parse_iso_datetime("invalid-date-string") is None


def test_format_pub_date():
    # 有効な日時文字列
    tag = gather.format_pub_date("2026-11-05T12:00:00Z")
    assert "<pubDate>" in tag
    assert "2026" in tag

    # 空文字・無効文字の場合は空文字
    assert gather.format_pub_date("") == ""
    assert gather.format_pub_date("not-a-date") == ""


def test_post_webhook_success(monkeypatch):
    called = []
    class DummyResponse:
        status_code = 200
        text = "ok"

    def fake_post(url, json=None, headers=None, timeout=None):
        called.append((url, json, headers, timeout))
        return DummyResponse()

    monkeypatch.setattr(gather.requests, "post", fake_post)
    res = gather.post_webhook("https://example.com/webhook", {"msg": "hello"}, "TestWebhook")
    assert res is True
    assert len(called) == 1
    assert called[0][0] == "https://example.com/webhook"
    assert called[0][1] == {"msg": "hello"}
    assert called[0][2]["Content-Type"] == "application/json"


def test_post_webhook_failure(monkeypatch):
    class DummyResponse:
        status_code = 500
        text = "internal error"

    monkeypatch.setattr(gather.requests, "post", lambda *a, **k: DummyResponse())
    assert gather.post_webhook("https://example.com/webhook", {}, "FailedWebhook") is False

    # 空 URL の場合はリクエストせず False
    assert gather.post_webhook("", {}, "EmptyUrl") is False


def test_notify_from_saved_skips_digest_from_earlier_run(monkeypatch, tmp_path, sleeps):
    today = datetime.now(JST).date()
    morning_run = datetime(today.year, today.month, today.day, 6, 45, tzinfo=JST).isoformat()
    afternoon_run = datetime(today.year, today.month, today.day, 14, 45, tzinfo=JST).isoformat()
    sent = _setup_notify_env(
        monkeypatch,
        tmp_path,
        {"generated_at": afternoon_run, "articles": [{"title": "A", "score": 90, "new_at": afternoon_run, "analysis_status": "ok"}]},
        digest_obj={"generated_at": morning_run, "overview": "morning digest"},
    )

    gather.notify_from_saved()
    assert len(sent["articles"]) == 1
    assert "digest" not in sent


def test_notify_from_saved_skips_error_articles(monkeypatch, tmp_path, sleeps):
    run_at = "2026-11-21T06:45:00+09:00"
    sent = _setup_notify_env(
        monkeypatch,
        tmp_path,
        {
            "generated_at": run_at,
            "articles": [
                {"title": "OK Art", "score": 90, "new_at": run_at, "analysis_status": "ok"},
                {"title": "Err Art", "score": 95, "new_at": run_at, "analysis_status": "error"},
                {"title": "Skip Art", "score": 92, "new_at": run_at, "analysis_status": "skipped"},
            ],
        },
    )
    gather.notify_from_saved(now=datetime(2026, 11, 21, 7, 0, tzinfo=JST))
    assert [a["title"] for a in sent["articles"]] == ["OK Art"]


def test_parse_json_safely_repairs_invalid_backslash_escape(capsys):
    raw = '[{"id": 0, "summary": "path foo\\_bar and \\(test\\) \\n line2"}]'
    res = parse_json_safely(raw)
    assert res == [{"id": 0, "summary": "path foo\\_bar and \\(test\\) \n line2"}]

    # quiet=True で失敗時の [WARN] を抑制
    assert parse_json_safely("not json at all", quiet=True) is None
    assert capsys.readouterr().out == ""


def test_call_gemini_rest_retries_on_json_parse_failure(monkeypatch, sleeps):
    responses = [
        {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "broken {json"}]}}]},
        {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": '[{"id": 0}]'}]}}]},
    ]

    class _Resp:
        status_code = 200

        def __init__(self, payload):
            self._payload = payload

        def json(self):
            return self._payload

    idx = {"i": 0}

    def fake_post(url, json=None, headers=None, timeout=None):
        assert "key=" not in url
        assert headers == {"x-goog-api-key": "dummy-key"}
        r = _Resp(responses[idx["i"]])
        idx["i"] += 1
        return r

    monkeypatch.setattr(gather.requests, "post", fake_post)
    res = gather.call_gemini_rest("prompt", "dummy-key")
    assert res == [{"id": 0}]
    assert idx["i"] == 2
    assert sleeps == [gather.GEMINI_SLEEP_SEC]


def test_call_gemini_rest_429_respects_retry_after_and_no_sleep_on_last(monkeypatch, sleeps):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    class _Resp429:
        status_code = 429
        headers = {"Retry-After": "42"}
        text = '{"error": "rate limit"}'

    monkeypatch.setattr(gather.random, "uniform", lambda a, b: 0.5)
    monkeypatch.setattr(gather.requests, "post", lambda *a, **kw: _Resp429())
    res = gather.call_gemini_rest("prompt", "dummy-key")
    assert res == {"error": "All retries exhausted"}
    # 試行回数は GEMINI_MAX_RETRIES (4回)、最終回は sleep しないため 3 回待機
    assert len(sleeps) == gather.GEMINI_MAX_RETRIES - 1
    # 1回目は Retry-After (42) + 1.0 + jitter (0.5) = 43.5 > 指数バックオフ 8
    assert sleeps[0] == 43.5
    # 3回目は exp_wait (4 * 2^3 = 32) < 43.0 のため 43.5
    assert sleeps[2] == 43.5


def test_fetch_rss_feeds_uses_safe_get_with_timeout(monkeypatch):
    calls = []

    class _Resp:
        content = (
            b'<?xml version="1.0" encoding="UTF-8"?>'
            b'<rss version="2.0"><channel><item>'
            b'<title>Feed Story</title><link>https://example.com/story</link>'
            b'<pubDate>Sat, 21 Nov 2026 01:00:00 +0000</pubDate>'
            b'</item></channel></rss>'
        )

    def fake_safe_get(url, timeout=15):
        calls.append((url, timeout))
        return _Resp()

    monkeypatch.setattr(gather, "safe_get", fake_safe_get)
    articles = gather._fetch_one_rss_feed(("TestFeed", "https://example.com/rss"))
    assert len(articles) == 1
    assert articles[0]["title"] == "Feed Story"
    assert calls == [("https://example.com/rss", 15)]


def test_slack_and_line_notifications_contain_no_emoji(monkeypatch):
    payloads = []
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://hooks.slack.example/test")
    monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "line-token")
    monkeypatch.setattr(gather, "post_webhook", lambda url, payload, name, headers=None, timeout=15: payloads.append((name, payload)) or True)

    arts = [{
        "title": "Test Article",
        "url": "https://example.com/test",
        "score": 90,
        "summary": "s1\ns2\ns3",
        "actionable_takeaway": "Upgrade dependencies",
        "tags": ["Python"],
        "source": "Zenn",
    }]
    gather.send_slack_notification(arts)
    gather.send_line_notification(arts)
    assert len(payloads) == 2
    serialized = json.dumps(payloads, ensure_ascii=False)
    assert "\U0001f4a1" not in serialized  # 💡 絵文字なし
    assert "実務示唆" in serialized


def test_collect_today_retry_articles_requeues_failed_with_cap():
    existing_today = [
        {"title": "OK", "url": "https://example.com/ok", "analysis_status": "ok"},
        {"title": "Err1", "url": "https://example.com/e1", "source": "Zenn", "published": "2026-11-21T00:00:00Z", "analysis_status": "error", "first_seen": "2026-11-21T06:45:00+09:00"},
        {"title": "Skip2", "url": "https://example.com/e2", "source": "Qiita", "published": "2026-11-21T00:00:00Z", "analysis_status": "skipped", "hn_score": 42},
        {"title": "Err3-Queued", "url": "https://example.com/e3", "source": "Dev.to", "analysis_status": "error"},
        {"title": "Err4-OverCap", "url": "https://example.com/e4", "source": "Dev.to", "analysis_status": "error"},
    ]
    already_queued = [{"url": "https://example.com/e3?utm_source=rss"}]
    retries = gather.collect_today_retry_articles(existing_today, already_queued, max_retry=2)
    assert [r["url"] for r in retries] == ["https://example.com/e1", "https://example.com/e2"]
    assert "analysis_status" not in retries[0]
    assert retries[0]["first_seen"] == "2026-11-21T06:45:00+09:00"
    assert retries[1]["hn_score"] == 42


def test_fetch_embeddings_chunks_over_batch_limit(monkeypatch, sleeps):
    batch_sizes = []

    class _EmbedResp:
        status_code = 200

        def __init__(self, n):
            self._n = n

        def json(self):
            return {"embeddings": [{"values": [1.0, 0.0]} for _ in range(self._n)]}

    def fake_post(url, json=None, headers=None, timeout=None):
        assert "key=" not in url
        assert headers == {"x-goog-api-key": "dummy-key"}
        n = len(json["requests"])
        batch_sizes.append(n)
        return _EmbedResp(n)

    monkeypatch.setattr(gather, "EMBED_BATCH_SIZE", 50)
    monkeypatch.setattr(gather.requests, "post", fake_post)
    texts = [f"text-{i}" for i in range(120)]
    vecs = gather.fetch_embeddings(texts, "dummy-key")
    assert vecs is not None
    assert len(vecs) == 120
    assert batch_sizes == [50, 50, 20]
    assert sleeps == [gather.GEMINI_SLEEP_SEC, gather.GEMINI_SLEEP_SEC]


def test_fetch_one_body_caps_size_and_detects_japanese_encoding(monkeypatch):
    # 1. Shift_JIS + Content-Type に charset なし + <meta charset="shift_jis"> の読み取り
    sjis_html = (
        '<html><head><meta charset="shift_jis"></head>'
        '<body><article><p>' + ("日本語の技術記事テストです。" * 25) + '</p></article></body></html>'
    ).encode("cp932")

    class _StreamResp:
        ok = True
        headers = {"Content-Type": "text/html"}
        closed = False

        def iter_content(self, chunk_size=16384):
            for i in range(0, len(sjis_html), 64):
                yield sjis_html[i:i + 64]

        def close(self):
            self.closed = True

    resp_obj = _StreamResp()
    monkeypatch.setattr(gather.requests, "get", lambda *a, **kw: resp_obj)
    art = {"url": "https://example.com/sjis"}
    gather._fetch_one_body(art)
    assert resp_obj.closed is True
    assert "日本語の技術記事テストです" in art["_body"]

    # 2. 上限バイト数超過で途中打ち切り
    big_chunk = b"a" * 20000

    class _BigResp:
        ok = True
        headers = {"Content-Type": "text/html; charset=utf-8"}
        read_chunks = 0
        closed = False

        def iter_content(self, chunk_size=16384):
            for _ in range(100):
                self.read_chunks += 1
                yield big_chunk

        def close(self):
            self.closed = True

    big = _BigResp()
    monkeypatch.setattr(gather, "BODY_FETCH_MAX_BYTES", 50000)
    monkeypatch.setattr(gather.requests, "get", lambda *a, **kw: big)
    html_out = gather._read_response_html(big, max_bytes=50000)
    assert len(html_out) == 50000
    assert big.read_chunks == 3
    assert big.closed is True


def test_build_trends_summary(tmp_path):
    arch_dir = tmp_path / "archive"
    arch_dir.mkdir()
    _write_json(
        arch_dir / "2026-11-20.json",
        {"articles": [
            {"title": "A", "source": "Zenn", "category": "AI・機械学習", "score": 80, "tags": ["AI", "LLM"]},
        ]},
    )
    _write_json(
        arch_dir / "2026-11-21.json",
        {"articles": [
            {"title": "B", "source": "Zenn", "category": "AI・機械学習", "score": 90, "tags": ["AI"]},
            {"title": "C", "source": "Hacker News", "category": "セキュリティ", "score": 70, "tags": ["Sec"]},
        ]},
    )
    out_file = arch_dir / "trends_30d.json"
    summary = gather.build_trends_summary(str(arch_dir), str(out_file), days=30)
    assert summary["days_count"] == 2
    assert summary["daily"] == [{"label": "11-20", "value": 1}, {"label": "11-21", "value": 2}]
    assert summary["topTags"][0] == {"label": "AI", "value": 2}
    assert summary["sources"][0] == {"label": "Zenn", "value": 85.0, "display": "85.0"}
    assert summary["categories"][0] == {"label": "AI・機械学習", "value": 2, "display": "2件"}
    assert out_file.exists()


def test_notify_from_saved_skips_stale_data(monkeypatch, tmp_path, sleeps):
    sent = _setup_notify_env(
        monkeypatch,
        tmp_path,
        {
            "generated_at": "2026-11-20T14:45:00+09:00",
            "articles": [{"title": "Yesterday", "score": 95, "new_at": "2026-11-20T14:45:00+09:00", "analysis_status": "ok"}],
        },
    )
    monkeypatch.setenv("NOTIFY_AT_JST", "07:00")

    gather.notify_from_saved(now=datetime(2026, 11, 21, 6, 50, tzinfo=JST))
    assert "articles" not in sent
    assert sleeps == []


def test_build_search_index_namespaces_topic_group(tmp_path):
    arch_dir = tmp_path / "archive"
    arch_dir.mkdir()
    _write_json(
        arch_dir / "2026-11-20.json",
        {"articles": [{"title": "Day1", "url": "https://example.com/d1", "score": 80, "topic_group": 1, "topic_size": 2}]},
    )
    _write_json(
        arch_dir / "2026-11-21.json",
        {"articles": [{"title": "Day2", "url": "https://example.com/d2", "score": 85, "topic_group": 1, "topic_size": 2}]},
    )
    payload = gather.build_search_index(str(arch_dir), str(arch_dir / "search_index.json"))
    groups = {a["title"]: a["topic_group"] for a in payload["articles"]}
    assert groups["Day1"] == "2026-11-20#1"
    assert groups["Day2"] == "2026-11-21#1"


def test_fetch_hackernews_handles_invalid_json(monkeypatch):
    class _BadResp:
        def json(self):
            raise ValueError("invalid json")

    monkeypatch.setattr(gather, "safe_get", lambda url, timeout=15: _BadResp())
    assert gather.fetch_hackernews() == []
    assert gather._fetch_one_hn_item(123) is None


def test_apply_hot_scoring_requires_distinct_sources_and_skips_errors():
    articles = [
        {"url": "https://example.com/same-src", "source": "Zenn", "score": 70, "analysis_status": "ok"},
        {"url": "https://example.com/same-src?utm_source=x", "source": "Zenn", "score": 70, "analysis_status": "ok"},
        {"url": "https://example.com/cross-src", "source": "Zenn", "score": 75, "analysis_status": "ok"},
        {"url": "https://example.com/cross-src", "source": "Hacker News", "score": 75, "analysis_status": "ok"},
        {"url": "https://example.com/err-cross", "source": "Zenn", "score": 50, "analysis_status": "error"},
        {"url": "https://example.com/err-cross", "source": "Hacker News", "score": 50, "analysis_status": "error"},
    ]
    gather.apply_hot_scoring(articles)
    assert articles[0]["is_hot"] is False and articles[0]["score"] == 70
    assert articles[2]["is_hot"] is True and articles[2]["score"] == 95
    assert articles[4]["is_hot"] is False and articles[4]["score"] == 50


def test_validate_analysis_item_rejects_bool():
    ok = {"id": 0, "title": "t", "summary": "s", "tags": ["AI"], "score": 80}
    assert gather.validate_analysis_item(ok) is True
    assert gather.validate_analysis_item({**ok, "id": True}) is False
    assert gather.validate_analysis_item({**ok, "score": True}) is False


def test_send_discord_notification_truncates_and_caps_total_length(monkeypatch):
    captured = []
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://discord.example/hook")
    monkeypatch.setattr(
        gather,
        "post_webhook",
        lambda url, payload, name, headers=None, timeout=15: captured.append(payload) or True,
    )
    long_articles = [
        {
            "title": f"Article {i}",
            "url": f"https://example.com/{i}",
            "score": 95 - i,
            "tags": ["AI", "LLM"],
            "source": "Zenn",
            "summary": "S" * 1500,
            "actionable_takeaway": "A" * 800,
            "score_reason": "R" * 800,
            "analysis_status": "ok",
        }
        for i in range(5)
    ]
    gather.send_discord_notification(long_articles)
    assert len(captured) == 1
    embeds = captured[0]["embeds"]
    assert 1 <= len(embeds) < 5  # 5500文字上限で途中打ち切り
    assert len(embeds[0]["description"]) <= 800
    total_chars = sum(gather._embed_char_count(e) for e in embeds)
    assert total_chars <= 5500


def test_fetch_embeddings_retries_on_429(monkeypatch, sleeps):
    calls = {"n": 0}

    class _Resp429:
        status_code = 429
        headers = {"Retry-After": "10"}
        text = "rate limited"

    class _Resp200:
        status_code = 200

        def json(self):
            return {"embeddings": [{"values": [0.1, 0.2]}]}

    def fake_post(url, json=None, headers=None, timeout=None):
        assert "key=" not in url
        assert headers == {"x-goog-api-key": "dummy-key"}
        calls["n"] += 1
        return _Resp429() if calls["n"] == 1 else _Resp200()

    monkeypatch.setattr(gather.random, "uniform", lambda a, b: 0.0)
    monkeypatch.setattr(gather.requests, "post", fake_post)
    vecs = gather.fetch_embeddings(["hello"], "dummy-key")
    assert vecs == [[0.1, 0.2]]
    assert calls["n"] == 2
    assert len(sleeps) == 1 and sleeps[0] == 11.0


def test_save_results_uses_run_at_date_for_archive(monkeypatch, tmp_path):
    data_file = tmp_path / "data.json"
    arch_dir = tmp_path / "archive"
    monkeypatch.setattr(gather, "DATA_FILE", str(data_file))
    monkeypatch.setattr(gather, "ARCHIVE_DIR", str(arch_dir))
    monkeypatch.setattr(gather, "SEARCH_INDEX_FILE", str(arch_dir / "search_index.json"))
    monkeypatch.setattr(gather, "SEARCH_INDEX_30D_FILE", str(arch_dir / "search_index_30d.json"))
    monkeypatch.setattr(gather, "TRENDS_FILE", str(arch_dir / "trends_30d.json"))

    run_at = "2026-10-15T23:59:50+09:00"
    gather.save_results([{"title": "Late Run", "url": "https://example.com/late", "score": 80, "analysis_status": "ok"}], run_at=run_at)
    assert (arch_dir / "2026-10-15.json").exists()


def test_load_recent_archives_skips_missing_without_warn(monkeypatch, tmp_path, capsys):
    arch_dir = tmp_path / "archive"
    arch_dir.mkdir()
    today_str = datetime.now(JST).date().strftime("%Y-%m-%d")
    (arch_dir / f"{today_str}.json").write_text("{broken json", encoding="utf-8")
    monkeypatch.setattr(gather, "ARCHIVE_DIR", str(arch_dir))

    articles = gather.load_recent_archives(days=3)
    assert articles == []
    out = capsys.readouterr().out
    # 存在しない過去日では警告を出さず、破損ファイルのみ警告する
    assert out.count("[WARN] Failed to read archive") == 1
    assert f"{today_str}.json" in out


def test_call_gemini_rest_stops_retry_when_deadline_exceeded(monkeypatch, sleeps):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    class _Resp429:
        status_code = 429
        headers = {"Retry-After": "30"}
        text = "rate limited"

    monkeypatch.setattr(gather.random, "uniform", lambda a, b: 0.0)
    monkeypatch.setattr(gather.requests, "post", lambda *a, **kw: _Resp429())

    deadline = gather.time.monotonic() + 5.0
    res = gather.call_gemini_rest("prompt", "dummy-key", deadline=deadline)
    assert res == {"error": "Retry deadline exceeded"}
    assert sleeps == []


def test_detect_hot_urls_across_existing_and_new_runs():
    existing_today = [
        {"url": "https://example.com/cross-run?utm_source=morning", "source": "Zenn"},
    ]
    new_fetched = [
        {"url": "https://example.com/cross-run", "source": "Hacker News"},
        {"url": "https://example.com/same-src", "source": "Zenn"},
    ]
    hot = gather._detect_hot_urls(existing_today + new_fetched)
    assert hot == {"https://example.com/cross-run"}


def test_apply_topic_grouping_embeddings_and_jaccard_fallback(monkeypatch):
    # 1. 埋め込み類似度によるグルーピング
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key")
    monkeypatch.setattr(
        gather,
        "fetch_embeddings",
        lambda texts, key: [[1.0, 0.0], [0.99, 0.05], [0.0, 1.0]],
    )
    arts_emb = [
        {"title": "Topic A1", "summary": "s1"},
        {"title": "Topic A2", "summary": "s2"},
        {"title": "Different B", "summary": "s3"},
    ]
    gather.apply_topic_grouping(arts_emb)
    assert arts_emb[0]["topic_group"] == arts_emb[1]["topic_group"]
    assert arts_emb[0]["topic_size"] == 2
    assert "topic_group" not in arts_emb[2]

    # 2. API キー未設定時はタイトルトークン Jaccard へフォールバック
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    arts_jac = [
        {"title": "Rust 2.0 release notes"},
        {"title": "Rust 2.0 release overview"},
        {"title": "PostgreSQL indexing guide"},
    ]
    gather.apply_topic_grouping(arts_jac)
    assert arts_jac[0]["topic_group"] == arts_jac[1]["topic_group"]
    assert arts_jac[0]["topic_size"] == 2
    assert "topic_group" not in arts_jac[2]


def test_rotate_archives_removes_only_expired_date_files(monkeypatch, tmp_path):
    arch_dir = tmp_path / "archive"
    arch_dir.mkdir()
    monkeypatch.setattr(gather, "ARCHIVE_DIR", str(arch_dir))
    monkeypatch.setattr(gather, "ARCHIVE_KEEP_DAYS", 30)

    today = datetime.now(JST).date()
    from datetime import timedelta
    expired = (today - timedelta(days=31)).strftime("%Y-%m-%d") + ".json"
    recent = (today - timedelta(days=5)).strftime("%Y-%m-%d") + ".json"
    for fn in (expired, recent, "index.json", "search_index.json", "trends_30d.json"):
        (arch_dir / fn).write_text("{}", encoding="utf-8")

    gather.rotate_archives()
    assert not (arch_dir / expired).exists()
    assert (arch_dir / recent).exists()
    assert (arch_dir / "index.json").exists()
    assert (arch_dir / "search_index.json").exists()
    assert (arch_dir / "trends_30d.json").exists()


def test_analyze_with_gemini_maps_fields_handles_missing_and_timeout(monkeypatch, sleeps):
    run_at = "2026-11-26T07:00:00+09:00"

    # 1. API キー未設定時は全件 skipped
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    no_key_arts = [{"title": "A", "url": "https://example.com/a"}]
    gather.analyze_with_gemini(no_key_arts, run_at=run_at)
    assert no_key_arts[0]["analysis_status"] == "skipped"

    # 2. 正常マッピング + 応答欠落エラー + タイムアウトスキップ
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-key")
    monkeypatch.setattr(gather, "ANALYSIS_BATCH_SIZE", 2)
    monkeypatch.setattr(gather, "GLOBAL_TIMEOUT_SEC", 10)
    t_state = {"now": 100.0}
    monkeypatch.setattr(gather.time, "monotonic", lambda: t_state["now"])

    def fake_gemini(prompt, key, response_schema=None, deadline=None, system_instruction=None):
        t_state["now"] = 120.0  # 1バッチ後に全体タイムアウト超過させる
        return [{
            "id": 0,
            "title": "日本語タイトル",
            "summary": "1行目\n2行目\n3行目",
            "actionable_takeaway": "アップデートを確認する",
            "github_repo": "owner/repo.git",
            "tags": ["AI", "LLM"],
            "category": "AI・機械学習",
            "score": 120,
            "score_reason": "重要",
        }]  # id=1 は意図的に欠落

    monkeypatch.setattr(gather, "call_gemini_rest", fake_gemini)
    arts = [
        {"title": "Raw 0", "url": "https://example.com/0"},
        {"title": "Raw 1", "url": "https://example.com/1"},
        {"title": "Raw 2", "url": "https://example.com/2"},
    ]
    gather.analyze_with_gemini(arts, start_time=100.0, run_at=run_at)
    assert arts[0]["analysis_status"] == "ok"
    assert arts[0]["github_repo"] == "owner/repo"
    assert arts[0]["score"] == gather.SCORE_MAX
    assert arts[0]["new_at"] == run_at
    assert arts[1]["analysis_status"] == "error"
    assert arts[2]["analysis_status"] == "skipped"


def test_build_rss_feed_xml_empty_and_category():
    from datetime import timezone
    now = datetime(2026, 11, 26, 0, 0, tzinfo=timezone.utc)
    empty_xml = gather.build_rss_feed_xml("Title", "Desc", "https://example.com/", [], now)
    assert "<channel>" in empty_xml and "<item>" not in empty_xml

    xml_with_cat = gather.build_rss_feed_xml(
        "Feed & Title",
        "Desc <1>",
        "https://example.com/",
        [{
            "title": "Item <A>",
            "url": "https://example.com/a?x=1&y=2",
            "description": "Body & Notes",
            "published": "2026-11-26T00:00:00Z",
            "category": "AI & ML",
        }],
        now,
    )
    assert "<title>Feed &amp; Title</title>" in xml_with_cat
    assert "<title>Item &lt;A&gt;</title>" in xml_with_cat
    assert "<category>AI &amp; ML</category>" in xml_with_cat
    assert "https://example.com/a?x=1&amp;y=2" in xml_with_cat


def test_rss_feeds_excludes_broken_reddit():
    assert "Reddit" not in gather.RSS_FEEDS


def test_send_notifications_reports_webhook_failures(monkeypatch):
    arts = [{"title": "Hot Art", "url": "https://example.com/1", "score": 90, "tags": ["AI"], "source": "Zenn"}]
    for env_key in ("DISCORD_WEBHOOK_URL", "SLACK_WEBHOOK_URL", "LINE_CHANNEL_ACCESS_TOKEN"):
        monkeypatch.delenv(env_key, raising=False)
    assert gather.send_notifications(arts) is True

    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://discord.example/hook")
    monkeypatch.setenv("SLACK_WEBHOOK_URL", "https://slack.example/hook")
    monkeypatch.setattr(
        gather,
        "post_webhook",
        lambda url, payload, name, headers=None, timeout=15: "Discord" in name,
    )
    assert gather.send_notifications(arts) is False

    monkeypatch.setattr(gather, "post_webhook", lambda url, payload, name, headers=None, timeout=15: True)
    assert gather.send_notifications(arts) is True


def test_notify_from_saved_exits_nonzero_on_notification_failure(monkeypatch, tmp_path, sleeps):
    run_at = datetime.now(JST).isoformat()
    _setup_notify_env(
        monkeypatch,
        tmp_path,
        {"generated_at": run_at, "articles": [{"title": "A", "score": 90}]},
        digest_obj={"generated_at": run_at},
    )
    monkeypatch.setattr(gather, "send_notifications", lambda arts: False)
    with pytest.raises(SystemExit) as exc_info:
        gather.notify_from_saved()
    assert exc_info.value.code == 1

    monkeypatch.setattr(gather, "send_notifications", lambda arts: True)
    monkeypatch.setattr(gather, "send_digest_notification", lambda d: False)
    with pytest.raises(SystemExit) as exc_info2:
        gather.notify_from_saved()
    assert exc_info2.value.code == 1


def test_sanitize_log_text_redacts_key_and_secret():
    msg = "Error at https://api.example.com/v1?key=AIzaSecret123&alt=json with secret token my-super-secret"
    out = gather._sanitize_log_text(msg, secret="my-super-secret")
    assert "AIzaSecret123" not in out
    assert "my-super-secret" not in out
    assert "key=[REDACTED]" in out
    assert "[REDACTED]" in out


def test_is_safe_public_url_blocks_private_and_non_http(monkeypatch):
    assert gather._is_safe_public_url("http://localhost/a") is False
    assert gather._is_safe_public_url("http://127.0.0.1/a") is False
    assert gather._is_safe_public_url("http://169.254.169.254/latest/meta-data") is False
    assert gather._is_safe_public_url("http://10.0.0.1/internal") is False
    assert gather._is_safe_public_url("file:///etc/passwd") is False

    import socket
    monkeypatch.setattr(
        gather.socket,
        "getaddrinfo",
        lambda host, port, proto=0: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))],
    )
    assert gather._is_safe_public_url("https://internal.example.test/post") is False

    assert gather._is_safe_public_url("https://93.184.216.34/post") is True


def test_is_allowed_by_robots_respects_disallow(monkeypatch):
    gather._robots_cache.clear()
    monkeypatch.setattr(gather, "_is_safe_public_url", lambda url: True)
    monkeypatch.setenv("RESPECT_ROBOTS_TXT", "1")

    class _RobotsResp:
        status_code = 200
        text = "User-agent: *\nDisallow: /private/\n"

    monkeypatch.setattr(gather.requests, "get", lambda url, headers=None, timeout=None: _RobotsResp())
    assert gather._is_allowed_by_robots("https://example.org/private/a") is False
    assert gather._is_allowed_by_robots("https://example.org/public/a") is True
    gather._robots_cache.clear()


def test_build_batch_prompt_uses_xml_isolation_and_source_basis():
    chunk = [
        {
            "title": "AI & <Security> Update",
            "source": "TechCrunch",
            "_body": "",
            "_rss_excerpt": "Summary <script>alert(1)</script> text",
        }
    ]
    prompt = gather.build_batch_prompt(chunk)
    assert '<article id="0">' in prompt
    assert "<source_basis>excerpt</source_basis>" in prompt
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in prompt
    assert "AI &amp; &lt;Security&gt; Update" in prompt
    assert "scoring" in gather.BATCH_SYSTEM_INSTRUCTION.lower() or "採点基準" in gather.BATCH_SYSTEM_INSTRUCTION
    assert "命令" in gather.BATCH_SYSTEM_INSTRUCTION


def test_build_search_index_respects_max_days(tmp_path):
    import json
    arch = tmp_path / "archive"
    arch.mkdir()
    for i in range(1, 36):
        day = f"2026-01-{i:02d}" if i <= 31 else f"2026-02-{i - 31:02d}"
        (arch / f"{day}.json").write_text(
            json.dumps({
                "date": day,
                "articles": [{"title": f"Art {day}", "url": f"https://example.com/{day}", "source": "Test"}],
            }),
            encoding="utf-8",
        )
    out_30 = tmp_path / "search_index_30d.json"
    idx = gather.build_search_index(archive_dir=str(arch), out_file=str(out_30), max_days=30)
    assert idx["days_count"] == 30
    assert idx["total_count"] == 30
    assert len(idx["articles"]) == 30
    assert idx["articles"][0]["title"] == "Art 2026-02-04"
    assert idx["articles"][-1]["title"] == "Art 2026-01-06"


def test_gemini_schema_to_openai_json_schema_conversion():
    import gadget

    batch_schema, batch_wrapped = gather._gemini_schema_to_openai_json_schema(gather.BATCH_ANALYSIS_SCHEMA)
    assert batch_wrapped is True
    assert batch_schema["type"] == "object"
    assert batch_schema["required"] == ["items"]
    assert batch_schema["additionalProperties"] is False
    item_schema = batch_schema["properties"]["items"]["items"]
    assert item_schema["type"] == "object"
    assert item_schema["additionalProperties"] is False
    assert set(item_schema["required"]) == set(item_schema["properties"].keys())
    assert item_schema["properties"]["score"]["type"] == "integer"

    gadget_schema, gadget_wrapped = gather._gemini_schema_to_openai_json_schema(gadget.GADGET_ANALYSIS_SCHEMA)
    assert gadget_wrapped is True
    g_item = gadget_schema["properties"]["items"]["items"]
    assert g_item["properties"]["price"]["type"] == ["string", "null"]
    assert g_item["properties"]["price_yen"]["type"] == ["integer", "null"]
    assert "nullable" not in g_item["properties"]["price"]
    assert set(g_item["required"]) == set(g_item["properties"].keys())

    digest_schema, digest_wrapped = gather._gemini_schema_to_openai_json_schema(gather.DIGEST_RESPONSE_SCHEMA)
    assert digest_wrapped is False
    assert digest_schema["type"] == "object"
    assert digest_schema["additionalProperties"] is False
    assert digest_schema["properties"]["highlights"]["items"]["additionalProperties"] is False


def test_call_groq_rest_success_downgrade_retry_and_masking(monkeypatch, sleeps, capsys):
    captured = []

    class _Resp:
        def __init__(self, status_code, json_data=None, text="", headers=None):
            self.status_code = status_code
            self._json = json_data
            self.text = text
            self.headers = headers or {}

        def json(self):
            return self._json

    # 1. 正常系: 配列ラップのアンラップ + Bearer + reasoning_effort
    def fake_post_ok(url, json=None, headers=None, timeout=None):
        captured.append((url, json, headers))
        return _Resp(
            200,
            json_data={
                "choices": [
                    {"message": {"content": '{"items": [{"id": 0, "title": "T"}]}'}}
                ]
            },
        )

    monkeypatch.setattr(gather, "GROQ_MODEL", "openai/gpt-oss-20b")
    monkeypatch.setattr(gather.requests, "post", fake_post_ok)
    res = gather.call_groq_rest(
        "analyze",
        "gsk_secret_123",
        response_schema=gather.BATCH_ANALYSIS_SCHEMA,
        system_instruction="sys",
    )
    assert res == [{"id": 0, "title": "T"}]
    url, payload, headers = captured[-1]
    assert url == gather.GROQ_API_URL
    assert headers["Authorization"] == "Bearer gsk_secret_123"
    assert payload["reasoning_effort"] == "low"
    assert payload["response_format"]["type"] == "json_schema"
    assert payload["messages"][0]["role"] == "system"

    # 2. json_schema 400 -> json_object へ自動ダウングレード
    calls_downgrade = []

    def fake_post_downgrade(url, json=None, headers=None, timeout=None):
        calls_downgrade.append(json["response_format"]["type"])
        if len(calls_downgrade) == 1:
            return _Resp(400, text='{"error": "response_format json_schema is not supported"}')
        return _Resp(200, json_data={"choices": [{"message": {"content": '{"items": [{"id": 0}]}'}}]})

    monkeypatch.setattr(gather.requests, "post", fake_post_downgrade)
    res_dg = gather.call_groq_rest("analyze", "gsk_secret_123", response_schema=gather.BATCH_ANALYSIS_SCHEMA)
    assert calls_downgrade == ["json_schema", "json_object"]
    assert res_dg == [{"id": 0}]

    # 3. 429 リトライ (x-ratelimit-reset-tokens を尊重) + エラー時キーマスク
    sleeps.clear()
    monkeypatch.setattr(gather.random, "uniform", lambda a, b: 0.0)
    attempts = {"n": 0}

    def fake_post_429(url, json=None, headers=None, timeout=None):
        attempts["n"] += 1
        if attempts["n"] == 1:
            return _Resp(429, text="rate limit", headers={"x-ratelimit-reset-tokens": "9.5s"})
        return _Resp(401, text="invalid key gsk_secret_123")

    monkeypatch.setattr(gather.requests, "post", fake_post_429)
    res_err = gather.call_groq_rest("analyze", "gsk_secret_123", response_schema=gather.BRIEFING_SCHEMA)
    assert sleeps == [10.5]
    assert "gsk_secret_123" not in str(res_err)
    out = capsys.readouterr().out
    assert "gsk_secret_123" not in out


def test_call_gemini_rest_fast_fails_when_groq_key_present(monkeypatch, sleeps):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_dummy")
    monkeypatch.setattr(gather.random, "uniform", lambda a, b: 0.0)

    class _Resp:
        def __init__(self, status_code):
            self.status_code = status_code
            self.headers = {"Retry-After": "30"}
            self.text = "error"

    # 429 はリトライ待機せず即ファストフェイル
    calls_429 = {"n": 0}

    def post_429(*a, **kw):
        calls_429["n"] += 1
        return _Resp(429)

    monkeypatch.setattr(gather.requests, "post", post_429)
    res_429 = gather.call_gemini_rest("prompt", "gemini-key")
    assert res_429 == {"error": "429 Rate limited"}
    assert calls_429["n"] == 1
    assert sleeps == []

    # 503 は短い 1 回リトライ後にファストフェイル
    calls_503 = {"n": 0}

    def post_503(*a, **kw):
        calls_503["n"] += 1
        return _Resp(503)

    monkeypatch.setattr(gather.requests, "post", post_503)
    res_503 = gather.call_gemini_rest("prompt", "gemini-key")
    assert res_503 == {"error": "503 Server error"}
    assert calls_503["n"] == 2
    assert len(sleeps) == 1


def test_analyze_with_gemini_falls_back_to_groq_subbatches(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "gem-key")
    monkeypatch.setenv("GROQ_API_KEY", "gsk-key")
    monkeypatch.setattr(gather, "GROQ_BATCH_SIZE", 2)
    monkeypatch.setattr(gather.time, "sleep", lambda s: None)

    monkeypatch.setattr(
        gather,
        "call_gemini_rest",
        lambda *a, **kw: {"error": "429 Rate limited"},
    )

    groq_calls = []

    def fake_groq(prompt, key, response_schema=None, deadline=None, system_instruction=None):
        idx = len(groq_calls)
        groq_calls.append(prompt)
        if idx == 0:
            return [
                {
                    "id": 0, "title": "記事0", "summary": "s1\ns2\ns3",
                    "actionable_takeaway": "t0", "github_repo": "",
                    "tags": ["AI"], "category": "AI・機械学習", "score": 70, "score_reason": "r0",
                },
                {
                    "id": 1, "title": "記事1", "summary": "s1\ns2\ns3",
                    "actionable_takeaway": "t1", "github_repo": "",
                    "tags": ["Web"], "category": "Web・フロントエンド", "score": 75, "score_reason": "r1",
                },
            ]
        return [
            {
                "id": 0, "title": "記事2", "summary": "s1\ns2\ns3",
                "actionable_takeaway": "t2", "github_repo": "",
                "tags": ["Sec"], "category": "セキュリティ", "score": 82, "score_reason": "r2",
            },
        ]

    monkeypatch.setattr(gather, "call_groq_rest", fake_groq)
    arts = [
        {"title": "Raw 0", "url": "https://example.com/0"},
        {"title": "Raw 1", "url": "https://example.com/1"},
        {"title": "Raw 2", "url": "https://example.com/2"},
    ]
    gather.analyze_with_gemini(arts, run_at="2026-12-02T07:00:00+09:00")
    assert len(groq_calls) == 2
    assert [a["analysis_status"] for a in arts] == ["ok", "ok", "ok"]
    assert [a["title"] for a in arts] == ["記事0", "記事1", "記事2"]
    assert [a["score"] for a in arts] == [70, 75, 82]


def test_briefing_and_weekly_digest_fallback_to_groq(monkeypatch, tmp_path):
    monkeypatch.setenv("GEMINI_API_KEY", "gem-key")
    monkeypatch.setenv("GROQ_API_KEY", "gsk-key")
    monkeypatch.setenv("FORCE_DIGEST", "1")
    monkeypatch.setattr(gather.time, "sleep", lambda s: None)
    monkeypatch.setattr(gather, "DIGEST_FILE", str(tmp_path / "digest.json"))
    monkeypatch.setattr(gather, "ARCHIVE_DIR", str(tmp_path / "archive"))
    (tmp_path / "archive").mkdir()

    monkeypatch.setattr(gather, "call_gemini_rest", lambda *a, **kw: {"error": "429 Rate limited"})

    def fake_groq(prompt, key, response_schema=None, deadline=None, system_instruction=None):
        if response_schema == gather.BRIEFING_SCHEMA:
            return {
                "edition": "朝刊",
                "summary_lines": ["Groq要約1", "Groq要約2", "Groq要約3"],
                "focus_tags": ["Groq", "AI"],
            }
        return {
            "overview": "週間総括テスト",
            "trends": ["トレンド1"],
            "highlights": [{"title": "記事A", "url": "https://example.com/a", "comment": "注目"}],
        }

    monkeypatch.setattr(gather, "call_groq_rest", fake_groq)
    articles = [
        {"title": f"Art {i}", "url": f"https://example.com/{i}", "source": "Zenn", "score": 85, "tags": ["AI"], "category": "AI・機械学習", "summary": "a\nb\nc", "analysis_status": "ok"}
        for i in range(3)
    ]

    bf = gather.generate_daily_briefing(articles, run_at="2026-12-02T07:00:00+09:00", sleep_before=False)
    assert bf["summary_lines"] == ["Groq要約1", "Groq要約2", "Groq要約3"]
    assert bf["focus_tags"] == ["Groq", "AI"]

    digest = gather.generate_weekly_digest(articles, run_at="2026-12-02T07:00:00+09:00")
    assert digest is not None
    assert digest["overview"] == "週間総括テスト"
    assert digest["highlights"][0]["title"] == "記事A"





