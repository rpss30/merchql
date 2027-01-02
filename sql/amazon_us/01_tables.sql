-- The Amazon US warehouse: products, and one price per product per day.
-- The CSV files go into temporary tables first. Those disappear when the build
-- ends, and with them the columns we leave out: descriptions, images, links, and
-- prices that only repeat the daily ones.
-- Run from the repository root (relative \copy paths).

-- The columns are in the same order as the file.
CREATE TEMP TABLE raw_products (
    product_id                 text,
    product_name               text,
    brand                      text,
    category                   text,
    category_path              text,
    discounted_price           numeric,
    actual_price               numeric,
    discount_percentage        numeric,
    rating                     numeric,
    rating_count               numeric,
    about_product              text,
    product_link               text,
    img_link                   text,
    is_best_seller             boolean,
    is_amazon_choice           boolean,
    is_prime                   boolean,
    bought_last_month          numeric,
    bsr_main                   numeric,
    sold_by_amazon             boolean,
    price_min_nov              numeric,
    price_max_nov              numeric,
    price_median_nov           numeric,
    price_black_friday         numeric,
    price_two_weeks_before     numeric,
    real_discount_vs_two_weeks numeric,
    snapshot_date              date
);

CREATE TEMP TABLE raw_prices (
    asin                text,
    date                date,
    price               numeric,
    original_price      numeric,
    discount_percentage numeric,
    is_available        boolean
);

\copy raw_products FROM 'data/raw/amazon_us/amazon_products_us_2026.csv' WITH (FORMAT csv, HEADER true)
\copy raw_prices FROM 'data/raw/amazon_us/price_history_us_2026.csv' WITH (FORMAT csv, HEADER true)

DROP SCHEMA IF EXISTS market CASCADE;
CREATE SCHEMA market;

-- products: one row per product, as it looked on snapshot_date.
CREATE TABLE market.products (
    product_id        text PRIMARY KEY,
    product_name      text    NOT NULL,
    brand             text,
    category          text    NOT NULL,
    rating            numeric(2, 1),
    rating_count      integer,
    is_best_seller    boolean NOT NULL,
    is_amazon_choice  boolean NOT NULL,
    is_prime          boolean NOT NULL,
    sold_by_amazon    boolean,
    bought_last_month integer,
    best_seller_rank  integer,
    snapshot_date     date    NOT NULL
);

-- A few brands appear with different capitals. Use the most common spelling.
-- COLLATE "C" sorts capitals first, so a tie goes the same way on any computer.
WITH brand_names AS (
    SELECT lower(brand) AS lowercase, mode() WITHIN GROUP (ORDER BY brand COLLATE "C") AS brand
    FROM raw_products
    GROUP BY lower(brand)
)
INSERT INTO market.products
SELECT
    r.product_id,
    r.product_name,
    b.brand,
    r.category,
    r.rating,
    r.rating_count,
    r.is_best_seller,
    r.is_amazon_choice,
    r.is_prime,
    r.sold_by_amazon,
    r.bought_last_month,
    r.bsr_main,
    r.snapshot_date
FROM raw_products AS r
LEFT JOIN brand_names AS b ON b.lowercase = lower(r.brand)
ORDER BY r.product_id;

-- daily_prices: one row per product per day, read at 06:00 UTC.
CREATE TABLE market.daily_prices (
    product_id       text    NOT NULL REFERENCES market.products (product_id),
    price_date       date    NOT NULL,
    price            numeric(10, 2),
    list_price       numeric(10, 2),   -- the crossed-out price
    discount_percent smallint,         -- the badge Amazon showed
    is_available     boolean,
    is_suspect_price boolean NOT NULL,
    PRIMARY KEY (product_id, price_date)
);

-- A price more than 10 times above or below the product's median is marked as
-- suspect. The publisher says these are listing or variant swaps.
WITH medians AS (
    SELECT asin, percentile_cont(0.5) WITHIN GROUP (ORDER BY price) AS median_price
    FROM raw_prices
    GROUP BY asin
)
INSERT INTO market.daily_prices
SELECT
    r.asin,
    r.date,
    r.price,
    r.original_price,
    r.discount_percentage,
    r.is_available,
    -- A missing price can't be suspect.
    coalesce(r.price > m.median_price * 10 OR r.price < m.median_price / 10, false)
FROM raw_prices AS r
JOIN medians AS m USING (asin)
ORDER BY r.asin, r.date;

CREATE INDEX ON market.daily_prices (price_date);

ANALYZE market.products;
ANALYZE market.daily_prices;
