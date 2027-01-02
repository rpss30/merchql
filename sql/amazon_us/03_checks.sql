-- Quality checks. The expected totals are fixed values for this dataset, first
-- checked against the raw files. Any failed check undoes the whole build.

CREATE TEMP TABLE check_results AS
SELECT check_name, expected::numeric, actual::numeric, expected = actual AS passed
FROM (VALUES
    ('products', 5500, (SELECT count(*) FROM market.products)),
    ('products without a brand', 288,
        (SELECT count(*) FROM market.products WHERE brand IS NULL)),
    ('daily rows', 249878, (SELECT count(*) FROM market.daily_prices)),
    ('daily rows with a price', 234238, (SELECT count(price) FROM market.daily_prices)),
    ('daily rows with a list price', 125727,
        (SELECT count(list_price) FROM market.daily_prices)),
    ('suspect prices', 22,
        (SELECT count(*) FROM market.daily_prices WHERE is_suspect_price)),
    ('list prices not above the price', 0,
        (SELECT count(*) FROM market.daily_prices WHERE list_price <= price)),
    ('days covered', 46, (SELECT count(DISTINCT price_date) FROM market.daily_prices)),
    -- The publisher's own Black Friday figures, worked out again from our tables.
    ('Black Friday discounts that differ from the source', 0, (
        WITH usual AS (
            SELECT product_id, percentile_cont(0.5) WITHIN GROUP (ORDER BY price) AS price
            FROM market.daily_prices
            WHERE price_date BETWEEN '2026-11-05' AND '2026-11-18'
            GROUP BY product_id
            HAVING count(price) >= 9
        ),
        ours AS (
            SELECT product_id, 100 * (1 - d.price / u.price) AS discount
            FROM market.daily_prices AS d
            JOIN usual AS u USING (product_id)
            WHERE d.price_date = '2026-11-27' AND d.price IS NOT NULL
        )
        SELECT count(*)
        FROM raw_products AS r
        FULL JOIN ours AS o USING (product_id)
        WHERE (r.real_discount_vs_two_weeks IS NULL) <> (o.discount IS NULL)
           OR abs(r.real_discount_vs_two_weeks - o.discount) > 0.06  -- theirs is rounded
    ))
) AS checks (check_name, expected, actual);

SELECT check_name, expected, actual, CASE WHEN passed THEN 'PASS' ELSE 'FAIL' END AS result
FROM check_results;

DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM check_results WHERE NOT passed) THEN
        RAISE EXCEPTION 'quality checks failed';
    END IF;
END $$;
