"""Send a rich Microsoft Teams Adaptive Card notification with pipeline insights.

Success cards pull live data from Gold Delta tables (via Spark) and expose it
through expandable ShowCard buttons — designed for business consumers with no
Databricks access.

Webhook URL is resolved at runtime: first from the TEAMS_WEBHOOK_URL environment
variable, then from Databricks secret secrets/gasum/teams_webhook_url via dbutils.
If neither is available the notification is skipped and the job task still succeeds.
"""

import argparse
import logging
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


def _truncate(text: str) -> str:
    return text if text else "—"


def _bullet_list(items: list[str]) -> str:
    return "\n\n".join(f"• {item.capitalize()}" for item in items) if items else "—"


def _topic_map(dist: dict) -> str:
    if not dist:
        return "—"
    return "\n\n".join(
        f"• {topic.capitalize()}: {count} articles"
        for topic, count in sorted(dist.items(), key=lambda x: x[1], reverse=True)
    )


def _show_card(text: str) -> dict:
    """Inline card revealed when the user clicks an Action.ShowCard button."""
    return {
        "type": "AdaptiveCard",
        "body": [{"type": "TextBlock", "text": text, "wrap": True, "spacing": "None"}],
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", required=True, choices=["daily", "weekly", "monthly"])
    parser.add_argument("--status", choices=["success", "failure"], default="success")
    parser.add_argument("--catalog", required=True)
    parser.add_argument("--gold-schema", default="gold")
    args = parser.parse_args()

    sys.path.insert(0, str(Path(sys.argv[0]).resolve().parent.parent))
    from utils.spark_session import get_spark  # noqa: E402

    spark = get_spark()

    webhook_url = os.environ.get("TEAMS_WEBHOOK_URL")
    if not webhook_url:
        try:
            from pyspark.dbutils import DBUtils

            webhook_url = DBUtils(spark).secrets.get("gasum", "teams_webhook_url")
        except Exception:
            pass
    if not webhook_url:
        logger.warning("TEAMS_WEBHOOK_URL is not set — skipping Teams notification")
        return

    # ── Query Gold tables ────────────────────────────────────────────────────────
    insight_text = "Insight not available."
    entity_text = "No mentions of Gasum or competitors in this period's articles."
    topics_text = "—"
    cross_source_text = "—"
    period_label = args.stage.capitalize()
    extra_facts: list[dict] = []
    gold = f"{args.catalog}.{args.gold_schema}"

    try:
        if args.stage == "daily":
            rows = spark.sql(f"""
                SELECT insight_en, article_count, top_topics, sources_covered, entity_highlights
                FROM {gold}.daily_insights
                WHERE insight_date = CURRENT_DATE() - INTERVAL 1 DAY
            """).collect()
            if rows:
                r = rows[0]
                insight_text = _truncate(r["insight_en"])
                entity_text = _truncate(r["entity_highlights"]) if r["entity_highlights"] else entity_text
                topics_text = _bullet_list(list(r["top_topics"] or []))
                yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%B %d, %Y")
                period_label = f"Daily — {yesterday}"
                extra_facts = [
                    {"title": "Articles processed", "value": str(r["article_count"] or 0)},
                    {"title": "Sources", "value": ", ".join(r["sources_covered"] or []) or "—"},
                ]

        elif args.stage == "weekly":
            iso_week = spark.sql("""
                SELECT concat(
                    year(date_trunc('week', current_date() - INTERVAL 7 DAYS)), '-W',
                    lpad(weekofyear(current_date() - INTERVAL 7 DAYS), 2, '0')
                ) AS w
            """).collect()[0]["w"]
            rows = spark.sql(f"""
                SELECT insight_en, article_count, sources_covered, cross_source_themes, entity_highlights
                FROM {gold}.weekly_insights
                WHERE iso_week = '{iso_week}'
            """).collect()
            if rows:
                r = rows[0]
                insight_text = _truncate(r["insight_en"])
                entity_text = _truncate(r["entity_highlights"]) if r["entity_highlights"] else entity_text
                cross_source_text = _truncate(r["cross_source_themes"])
                period_label = f"Weekly — {iso_week}"
                extra_facts = [
                    {"title": "Articles processed", "value": str(r["article_count"] or 0)},
                    {"title": "Sources", "value": ", ".join(r["sources_covered"] or []) or "—"},
                ]

        elif args.stage == "monthly":
            report_month = spark.sql("SELECT date_format(add_months(current_date(), -1), 'yyyy-MM') AS m").collect()[0][
                "m"
            ]
            rows = spark.sql(f"""
                SELECT insight_en, article_count, topic_distribution, sentiment_trend, entity_highlights
                FROM {gold}.monthly_insights
                WHERE report_month = '{report_month}'
            """).collect()
            if rows:
                r = rows[0]
                insight_text = _truncate(r["insight_en"])
                entity_text = _truncate(r["entity_highlights"]) if r["entity_highlights"] else entity_text
                topics_text = _topic_map(dict(r["topic_distribution"] or {}))
                period_label = f"Monthly — {report_month}"
                extra_facts = [
                    {"title": "Articles processed", "value": str(r["article_count"] or 0)},
                    {"title": "Sentiment trend", "value": r["sentiment_trend"] or "—"},
                ]

    except Exception as exc:
        logger.warning("Could not query Gold tables: %s — sending basic card", exc)

    # ── Build action buttons ──────────────────────────────────────────────────────
    if args.stage == "daily":
        actions = [
            {"type": "Action.ShowCard", "title": "📰 Yesterday's Insights", "card": _show_card(insight_text)},
            {"type": "Action.ShowCard", "title": "🏷️ Topics Covered", "card": _show_card(topics_text)},
            {"type": "Action.ShowCard", "title": "🏢 Gasum & Competitors", "card": _show_card(entity_text)},
        ]
    elif args.stage == "weekly":
        actions = [
            {"type": "Action.ShowCard", "title": "📰 Weekly Synthesis", "card": _show_card(insight_text)},
            {"type": "Action.ShowCard", "title": "🔗 Cross-Source Themes", "card": _show_card(cross_source_text)},
            {"type": "Action.ShowCard", "title": "🏢 Gasum & Competitors", "card": _show_card(entity_text)},
        ]
    else:  # monthly
        actions = [
            {"type": "Action.ShowCard", "title": "📰 Monthly Analysis", "card": _show_card(insight_text)},
            {"type": "Action.ShowCard", "title": "📊 Topic Distribution", "card": _show_card(topics_text)},
            {"type": "Action.ShowCard", "title": "🏢 Gasum & Competitors", "card": _show_card(entity_text)},
        ]

    # ── Assemble the Adaptive Card ────────────────────────────────────────────────
    body = [
        {
            "type": "Container",
            "style": "good",
            "bleed": True,
            "items": [
                {
                    "type": "TextBlock",
                    "text": "📊  Gasum Energy Intelligence",
                    "weight": "Bolder",
                    "size": "Large",
                    "color": "Good",
                    "wrap": True,
                },
                {"type": "TextBlock", "text": period_label, "isSubtle": True, "spacing": "None", "wrap": True},
            ],
        },
    ]

    if extra_facts:
        body.append({"type": "FactSet", "spacing": "Medium", "facts": extra_facts})

    payload = {
        "type": "message",
        "attachments": [
            {
                "contentType": "application/vnd.microsoft.card.adaptive",
                "contentUrl": None,
                "content": {
                    "type": "AdaptiveCard",
                    "$schema": "http://adaptivecards.io/schemas/adaptive-card.json",
                    "version": "1.4",
                    "msteams": {"width": "Full"},
                    "body": body,
                    "actions": actions,
                },
            }
        ],
    }

    try:
        response = requests.post(webhook_url, json=payload, timeout=15)
        response.raise_for_status()
        logger.info("Teams notification sent (status=%s, HTTP %d)", args.status, response.status_code)
    except Exception as exc:
        logger.warning("Failed to send Teams notification: %s — continuing", exc)


if __name__ == "__main__":
    main()
