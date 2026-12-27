# Data model

The cleaned data is loaded into `staging`, then reshaped into a star schema in `mart`. The agent can read only `mart`.

```mermaid
erDiagram
    dim_date     ||--o{ fact_sales   : "date_key"
    dim_product  ||--o{ fact_sales   : "product_key"
    dim_customer |o--o{ fact_sales   : "customer_key (nullable)"
    dim_country  ||--o{ fact_sales   : "country_key"
    dim_country  ||--o{ dim_customer : "primary_country_key"

    fact_sales {
        bigint sales_line_id PK
        text invoice_no
        timestamp invoice_timestamp
        int date_key FK
        int product_key FK
        int customer_key FK
        smallint country_key FK
        text line_type
        int quantity
        numeric unit_price
        numeric line_value
    }
    dim_date {
        int date_key PK
        date full_date
        smallint year
        smallint quarter
        smallint month_number
        date month_start
        smallint day_of_week
        boolean is_partial_month
    }
    dim_product {
        int product_key PK
        text stock_code
        text product_description
    }
    dim_customer {
        int customer_key PK
        text customer_id
        smallint primary_country_key FK
        date first_purchase_date
        date first_purchase_month
    }
    dim_country {
        smallint country_key PK
        text country_name
        text market
    }
```

## Tables

| Table | One row per | Rows |
|---|---|---|
| `staging.transactions` | Invoice line in the clean file, including excluded lines and their flags | 1,033,036 |
| `mart.fact_sales` | Product line on an invoice, sale or return | 1,021,272 |
| `mart.dim_date` | Calendar day, 1 December 2009 to 31 December 2011 | 761 |
| `mart.dim_product` | Stock code | 4,740 |
| `mart.dim_customer` | Identified customer | 5,875 |
| `mart.dim_country` | Country, marked as United Kingdom or International | 43 |

## Design decisions

- **Sales and returns share one table.** `line_type` is `sale` or `return`, and return lines are negative, so summing `line_value` gives net sales.
- **Returns come from cancellation invoices.** The data doesn't show whether goods were cancelled before dispatch or sent back, so they are always called "returns and cancellations".
- **Lines without a customer are kept,** with an empty `customer_key` (22.2% of lines). They count toward sales, orders and products. Customer metrics cover identified customers only, who make up 86.9% of gross sales.
- **Country is stored twice.** `fact_sales.country_key` is the country on the invoice, used for sales by country. `dim_customer.primary_country_key` is the customer's most frequent country, used to group customers.
- **First purchase means first seen in the data.** Customers who bought before December 2009 look new in the first months.
- **Only real, priced products count.** Postage, fees, test lines, stock write-offs and zero-price lines stay in `staging` but not in `mart`.

## Metric definitions

| Metric | Definition |
|---|---|
| Gross sales | Sum of `line_value` on sale lines |
| Returns and cancellations | Sum of `line_value` on return lines (negative) |
| Net sales | Sum of `line_value` on all lines |
| Return and cancellation rate | Value of returns and cancellations ÷ gross sales |
| Orders | Distinct `invoice_no` on sale lines |
| Average order value | Gross sales ÷ orders |
| Units sold | Sum of `quantity` on sale lines |
| Customers | Distinct `customer_key` on sale lines |
| Customers with a cancellation | Share of all identified customers with at least one return line |
| Repeat purchase rate | Customers with 2 or more orders ÷ customers with at least 1 |
| Recency | Days from a customer's last order to 10 December 2011, the day after the data ends |
| Month-over-month growth | Change in net sales from the previous month |
| Year-over-year growth | Net sales for December 2010 to November 2011 against December 2009 to November 2010 |
| International share | Net sales outside the United Kingdom ÷ total net sales |
| Sales concentration | Share of net sales from the top 10% or 20% of customers, or the top 20% of products |

Products, countries and customers are ranked by net sales, so that large orders that were later reversed cancel out. December 2011 has only 9 days of data, so monthly trends and growth leave it out.

## Quality checks

`sql/checks/quality_checks.sql` runs at the end of every build and stops it if row counts, sales totals, or customer and product counts don't match, or if a line has the wrong sign or a missing date.
