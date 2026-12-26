# Online retailer, UK

Business context for the tables in this warehouse. `describe_table` returns the
section whose heading matches the table name, so each fact sits with the table it
is about. The definitions come from `docs/data_model.md` and
`docs/business_questions.md`.

## mart.fact_sales

One row per product line on an invoice, not one row per order.

- `line_type` is `sale` or `return`. Return lines have negative quantities and values.
- Return lines come from cancellation invoices. The data doesn't show whether goods were cancelled before dispatch or sent back, so call them "returns and cancellations".
- `customer_key` is empty on 22% of lines. Keep those lines for sales, order and product metrics. Customer metrics cover identified customers only, who account for 86.9% of gross sales.
- `country_key` is the country on the invoice. Use it for sales by country.
- Values are in GBP. There is no cost, profit or inventory data.

Metric definitions:

- Gross sales: sum of `line_value` on sale lines.
- Net sales: sum of `line_value` on all lines. Rankings of products, countries and customers use net sales, so that large orders that were later reversed cancel out.
- Orders: distinct `invoice_no` on sale lines.
- Average order value: gross sales / orders.
- Units sold: sum of `quantity` on sale lines.
- Return and cancellation rate: value of returns and cancellations / gross sales.
- Customers: distinct `customer_key` on sale lines.
- Customers with a cancellation: share of all identified customers with at least one return line.
- Month-over-month growth: change in net sales from the previous month.
- Year-over-year growth: net sales for December 2010 to November 2011 against December 2009 to November 2010, the two complete 12-month periods.
- International share: net sales outside the United Kingdom / total net sales.
- Repeat purchase rate: customers with 2 or more orders / customers with at least 1 order.
- Recency: days from a customer's last order to 2011-12-10, the day after the data ends.
- Sales concentration: share of net sales from the top 10% or 20% of customers, or the top 20% of products.

## mart.dim_date

One row per calendar day from 2009-12-01 to 2011-12-31.

- Sales run from 2009-12-01 to 2011-12-09, so December 2011 has only 9 days of data. It is marked `is_partial_month`. Exclude it from monthly trends and growth comparisons.
- If a question names its own period, such as 2010 or 2011, use all the data in that period and mention the missing days.

## mart.dim_product

One row per product. There is no product category. Any grouping based on descriptions is your own, so say so.

## mart.dim_customer

One row per identified customer.

- `first_purchase_date` is the first purchase seen in the data. Customers who bought before December 2009 look new in the first months.
- `first_purchase_date` is empty for 23 customers who appear only on return lines.
- `primary_country_key` is the customer's most frequent country. Use it to group customers, not to measure sales by country.

## mart.dim_country

One row per country. `market` is `United Kingdom` or `International`.
