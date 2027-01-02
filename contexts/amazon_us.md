# Amazon US products and prices, Black Friday 2026

Business context for the tables in this warehouse. `describe_table` returns the
section whose heading matches the table name, so each fact sits with the table it
is about. Source: FlyByAPIs (2026), Amazon Products Dataset 2026 (US), CC BY 4.0.

## market.products

One row per product on amazon.com, 5,500 in all. They were sampled from Amazon's Black Friday categories, so they don't represent everything Amazon sells.

- There is no sales, revenue, order, customer, cost or stock level data.
- `bought_last_month` is the rounded figure Amazon shows, such as 1000 for "1K+". It is a rough minimum, not a sales count. Don't multiply it by price to estimate revenue. Empty means Amazon showed no figure.
- Rating, badges, seller and `bought_last_month` are one reading per product, taken on `snapshot_date`. That is 2026-11-27 for 93% of products and a nearby day for the rest.
- `sold_by_amazon` is true when Amazon itself is the seller and false for a third-party seller. It is empty for 7 products.
- `best_seller_rank` is the rank within the product's main category. 1 is the best.
- `brand` is empty for 288 products.
- Different products can share a name. Count and group products by `product_id`.

## market.daily_prices

One row per product per day, read at 06:00 UTC from 2026-11-01 to 2026-12-16. Prices are in US dollars.

- Black Friday is 2026-11-27. Cyber Monday is 2026-11-30.
- `price` is what a buyer would pay. It is empty if the product was unavailable or had no price that day.
- `list_price` is the crossed-out price and `discount_percent` is the badge Amazon showed. Both are empty when there was no reliable crossed-out price. Empty does not mean a discount of zero.
- `is_available` is empty when availability is unknown. Don't count those as unavailable.
- `is_suspect_price` marks 22 prices more than 10 times above or below the product's median, caused by listing swaps. Leave them out of calculations.
- Tracking started unevenly: 4,436 products had a price on 2026-11-01 and 5,268 on 2026-11-05. Start trends at 2026-11-05, and compare the same products at both ends.

Definitions:

- Usual price: a product's median daily price from 2026-11-05 to 2026-11-18, for products with a price on at least 9 of those days.
- Real Black Friday discount: 100 * (1 - price on 2026-11-27 / usual price). Only products with both prices can be compared. Negative means the product cost more than usual.
- Advertised discount: `discount_percent`. It compares the price with the crossed-out price, not with what the product usually cost.
- Typical: the median, because a few products are very expensive.
