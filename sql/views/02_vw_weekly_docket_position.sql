-- =============================================================================
-- Purpose: Weekly Docket Position view matching VUVL_report_formats.pdf (p. 1)
--          columns: Subdivision, Brought fwd, Logged, Closed, Pending,
--          Beyond std., plus explicit unknown-standard pending count and
--          weekly feeder event count for Remarks (BRD R9, Section 9).
-- Grain:   1 row per (week_ending_date, subdivision_key).
-- Upstream Dependencies:
--   - agg_daily_docket_position, dim_calendar, fct_dockets_enriched, fct_feeder_events
-- Assumptions & Provisional Rules:
--   - Uses ISO calendar weeks from dim_calendar (Monday to Sunday).
--   - brought_fwd equals EOD backlog on (week_start_date - 1 DAY), preserving the
--     stock-flow identity: brought_fwd + logged - closed = pending.
--   - Partial weeks expose `effective_week_end_date`, `effective_reporting_cutoff_ts`,
--     `is_partial_week`, and global `as_of_cutoff_ts` so incomplete weeks are
--     unmistakable in weekly stock-flow tables.
-- =============================================================================

CREATE OR REPLACE VIEW vw_weekly_docket_position AS
WITH cutoff AS (
    SELECT CAST(config_value AS TIMESTAMP) AS as_of_cutoff_ts
    FROM ops_rule_config
    WHERE config_key = 'as_of_cutoff_ts'
    LIMIT 1
),
active_weeks AS (
    SELECT DISTINCT
        cal.week_start_date,
        LEAST(cal.week_ending_date, CAST(c.as_of_cutoff_ts AS DATE)) AS effective_week_end_date,
        cal.week_ending_date,
        LEAST(
            CAST(cal.week_ending_date AS TIMESTAMP) + INTERVAL '23 hours 59 minutes 59 seconds',
            c.as_of_cutoff_ts
        ) AS effective_reporting_cutoff_ts,
        c.as_of_cutoff_ts < (
            CAST(cal.week_ending_date AS TIMESTAMP) + INTERVAL '23 hours 59 minutes 59 seconds'
        ) AS is_partial_week,
        c.as_of_cutoff_ts
    FROM dim_calendar AS cal
    CROSS JOIN cutoff AS c
    WHERE cal.date_key IN (SELECT DISTINCT date_key FROM agg_daily_docket_position)
),
week_subdiv_grid AS (
    SELECT DISTINCT
        aw.week_start_date,
        aw.effective_week_end_date,
        aw.week_ending_date,
        aw.effective_reporting_cutoff_ts,
        aw.is_partial_week,
        aw.as_of_cutoff_ts,
        f.subdivision_key
    FROM active_weeks AS aw
    CROSS JOIN (SELECT DISTINCT subdivision_key FROM fct_dockets_enriched) AS f
),
brought_fwd_agg AS (
    SELECT
        g.week_ending_date,
        a.subdivision_key,
        SUM(a.still_open_eod_count) AS brought_fwd
    FROM week_subdiv_grid AS g
    JOIN agg_daily_docket_position AS a
      ON a.subdivision_key = g.subdivision_key
     AND a.date_key = (g.week_start_date - INTERVAL 1 DAY)::DATE
    GROUP BY g.week_ending_date, a.subdivision_key
),
flow_agg AS (
    SELECT
        g.week_ending_date,
        a.subdivision_key,
        SUM(a.opened_count) AS logged,
        SUM(a.closed_count) AS closed
    FROM week_subdiv_grid AS g
    JOIN agg_daily_docket_position AS a
      ON a.subdivision_key = g.subdivision_key
     AND a.date_key BETWEEN g.week_start_date AND g.effective_week_end_date
    GROUP BY g.week_ending_date, a.subdivision_key
),
end_agg AS (
    SELECT
        g.week_ending_date,
        a.subdivision_key,
        SUM(a.still_open_eod_count) AS pending,
        SUM(a.open_beyond_std_eod_count) AS beyond_std,
        SUM(a.open_unknown_std_eod_count) AS unknown_std_pending
    FROM week_subdiv_grid AS g
    JOIN agg_daily_docket_position AS a
      ON a.subdivision_key = g.subdivision_key
     AND a.date_key = g.effective_week_end_date
    GROUP BY g.week_ending_date, a.subdivision_key
),
weekly_events AS (
    SELECT
        cal.week_ending_date,
        e.subdivision_key,
        COUNT(*) AS feeder_event_count
    FROM fct_feeder_events AS e
    JOIN dim_calendar AS cal
      ON cal.date_key = CAST(e.first_docket_ts AS DATE)
    GROUP BY cal.week_ending_date, e.subdivision_key
)
SELECT
    g.week_start_date,
    g.week_ending_date,
    g.effective_week_end_date,
    g.effective_reporting_cutoff_ts,
    g.is_partial_week,
    g.as_of_cutoff_ts,
    g.subdivision_key,
    COALESCE(b.brought_fwd, 0) AS brought_fwd,
    COALESCE(fl.logged, 0) AS logged,
    COALESCE(fl.closed, 0) AS closed,
    COALESCE(ea.pending, 0) AS pending,
    COALESCE(ea.beyond_std, 0) AS beyond_std,
    COALESCE(ea.unknown_std_pending, 0) AS unknown_std_pending,
    COALESCE(we.feeder_event_count, 0) AS feeder_event_count
FROM week_subdiv_grid AS g
LEFT JOIN brought_fwd_agg AS b
  ON b.week_ending_date = g.week_ending_date
 AND b.subdivision_key = g.subdivision_key
LEFT JOIN flow_agg AS fl
  ON fl.week_ending_date = g.week_ending_date
 AND fl.subdivision_key = g.subdivision_key
LEFT JOIN end_agg AS ea
  ON ea.week_ending_date = g.week_ending_date
 AND ea.subdivision_key = g.subdivision_key
LEFT JOIN weekly_events AS we
  ON we.week_ending_date = g.week_ending_date
 AND we.subdivision_key = g.subdivision_key
WHERE COALESCE(b.brought_fwd, 0) > 0
   OR COALESCE(fl.logged, 0) > 0
   OR COALESCE(fl.closed, 0) > 0
   OR COALESCE(ea.pending, 0) > 0
ORDER BY g.week_ending_date, g.subdivision_key;
