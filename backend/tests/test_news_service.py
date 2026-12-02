"""AI 新闻：RSS 解析、HTML 清洗与去重同步单测。"""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.models.news import NewsArticle, NewsSyncState
from app.services import news_service

SAMPLE_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
  <channel>
    <title>AIHOT — 精选全文</title>
    <item>
      <title><![CDATA[RAG 检索增强新进展]]></title>
      <link>https://aihot.news/items/abc123</link>
      <guid isPermaLink="false">abc123</guid>
      <description><![CDATA[<p>某团队发布新的混合检索方案。</p>
<p>🔗 <a href="https://example.com/post">阅读原文</a></p>
<p>via AIHOT</p>]]></description>
      <content:encoded><![CDATA[<p>正文第一段</p><script>alert(1)</script><p>正文第二段</p>]]></content:encoded>
      <category>论文</category>
      <author>noreply@aihot.news (示例)</author>
      <pubDate>Sat, 28 Nov 2026 12:52:31 GMT</pubDate>
    </item>
    <item>
      <title>第二条新闻</title>
      <link>https://aihot.news/items/def456</link>
      <description>没有正文的摘要</description>
      <pubDate>Fri, 27 Nov 2026 08:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""


def _make_db():
    engine = create_engine("sqlite://")
    NewsArticle.__table__.create(engine)
    NewsSyncState.__table__.create(engine)
    return sessionmaker(bind=engine)()


def test_parse_feed_fields():
    items = news_service.parse_feed(SAMPLE_XML)
    assert len(items) == 2
    first = items[0]
    assert first["external_id"] == "abc123"
    assert first["category"] == "论文"
    assert first["original_url"] == "https://example.com/post"
    assert "🔗" not in first["summary"]
    assert "via AIHOT" not in first["summary"]
    assert "<script" not in first["content"]
    assert "正文第二段" in first["content"]
    assert first["published_at"] is not None
    # 无 guid 时用 link 生成稳定标识
    assert items[1]["external_id"]
    assert items[1]["external_id"] == news_service.parse_feed(SAMPLE_XML)[1]["external_id"]


def test_sanitize_html_keeps_safe_tags_only():
    cleaned = news_service.sanitize_html(
        '<p onclick="x()">段落<a href="javascript:alert(1)">坏链接</a>'
        '<a href="https://ok.example">好链接</a></p><script>bad()</script>'
    )
    assert "javascript:" not in cleaned
    assert "onclick" not in cleaned
    assert "<script" not in cleaned
    assert 'href="https://ok.example"' in cleaned


def test_sync_dedupes_by_external_id(monkeypatch):
    db = _make_db()
    monkeypatch.setattr(news_service, "fetch_feed", lambda *args, **kwargs: SAMPLE_XML)

    first = news_service.sync_news(db)
    assert first["ok"] is True
    assert first["inserted"] == 2
    assert first["skipped"] == 0

    second = news_service.sync_news(db)
    assert second["ok"] is True
    assert second["inserted"] == 0
    assert second["skipped"] == 2

    listing = news_service.list_articles(db, page=1, page_size=20)
    assert listing["total"] == 2
    assert listing["unread_count"] == 2
    assert listing["sync"]["consecutive_failures"] == 0
    db.close()


def test_update_article_read_and_bookmark(monkeypatch):
    db = _make_db()
    monkeypatch.setattr(news_service, "fetch_feed", lambda *args, **kwargs: SAMPLE_XML)
    news_service.sync_news(db)
    listing = news_service.list_articles(db)
    news_id = listing["items"][0]["id"]

    updated = news_service.update_article(db, news_id, is_read=True, is_bookmarked=True)
    assert updated is not None
    assert updated["is_read"] is True
    assert updated["is_bookmarked"] is True

    unread = news_service.list_articles(db, filter_type="unread")
    assert unread["total"] == 1
    bookmarked = news_service.list_articles(db, filter_type="bookmarked")
    assert bookmarked["total"] == 1
    db.close()


def test_sync_failure_keeps_existing_rows(monkeypatch):
    db = _make_db()
    monkeypatch.setattr(news_service, "fetch_feed", lambda *args, **kwargs: SAMPLE_XML)
    news_service.sync_news(db)

    def _boom(*args, **kwargs):
        raise RuntimeError("源站不可达")

    monkeypatch.setattr(news_service, "fetch_feed", _boom)
    failed = news_service.sync_news(db)
    assert failed["ok"] is False
    assert "源站不可达" in failed["message"]
    assert news_service.list_articles(db)["total"] == 2
    state = news_service.get_state(db)
    assert state.consecutive_failures == 1
    db.close()
