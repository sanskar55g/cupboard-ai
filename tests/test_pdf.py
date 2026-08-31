"""
Test script for generating sample PDF from markdown.
"""

from rag_generator.pdf_generator import PDFGenerator

with open("tests/sample_rag.md", "w", encoding="utf-8") as f:
    f.write("""# Olist E-Commerce Database — RAG Context

Purpose: This document provides the complete schema, relationships, and business logic for the Olist e-commerce database. Use this context to generate accurate, secure SQL queries from natural language.

---

## 1. Database Schema

### users
Customer information and location data.

| Column | Type | Key | Description |
| :--- | :--- | :--- | :--- |
| `customer_id` | VARCHAR(50) | PK | Unique ID per order (can differ for same person) |
| `customer_unique_id` | VARCHAR(50) | | Actual person ID (consistent across orders) |
| `customer_zip_code_prefix` | INT | | Postal code prefix |
| `customer_city` | VARCHAR(100) | | Customer's city |
| `customer_state` | VARCHAR(20) | | Customer's state (e.g., SP, RJ) |

```sql
CREATE TABLE users (
    customer_id VARCHAR(50) PRIMARY KEY,
    customer_unique_id VARCHAR(50),
    customer_zip_code_prefix INT,
    customer_city VARCHAR(100),
    customer_state VARCHAR(20)
);
```

### products
Product catalog with dimensions and categories.

| Column | Type | Key | Description |
| :--- | :--- | :--- | :--- |
| `product_id` | VARCHAR(50) | PK | Unique product identifier |
| `product_category_name` | VARCHAR(100) | | Product category (in Portuguese) |
| `product_name_lenght` | INT | | Name length (characters) - Note: Preserved typo |
| `product_description_lenght` | INT | | Description length (characters) |

## 2. 🔗 Table Relationships

```text
┌─────────────┐       ┌─────────────┐       ┌─────────────┐
│    users    │       │   orders    │       │ order_items │
├─────────────┤       ├─────────────┤       ├─────────────┤
│ customer_id │◄──────│ customer_id │       │  order_id   │──────┐
│    (PK)     │  1:N  │    (FK)     │  1:N  │  (PK, FK)   │      │
└─────────────┘       └─────────────┘       └─────────────┘      │
                                                   │             │
                                                   │ 1:N         │
                                                   ▼             │
                                            ┌─────────────┐      │
                                            │  products   │      │
                                            ├─────────────┤      │
                                            │ product_id  │◄─────┘
                                            │    (PK)     │ 1:N
                                            └─────────────┘
```

| From Table | To Table | Join Condition |
| :--- | :--- | :--- |
| users | orders | `users.customer_id = orders.customer_id` |
| orders | order_items | `orders.order_id = order_items.order_id` |
| products | order_items | `products.product_id = order_items.product_id` |

## 3. 📐 Business Term Definitions

| Term | Definition | SQL Formula |
| :--- | :--- | :--- |
| **Revenue** | Total sales including shipping | `SUM(oi.price + oi.freight_value)` |
| **Net Revenue** | Sales excluding shipping | `SUM(oi.price)` |
| **Shipping Cost** | Total freight charges | `SUM(oi.freight_value)` |
| **Best Customer** | Highest total spending | `SUM(price + freight_value) GROUP BY customer_id ORDER BY ... DESC LIMIT 1` |

## 4. 💡 Example Queries (Few-Shot Learning)

Q: "How many customers did we gain last week?"
```sql
SELECT COUNT(DISTINCT customer_id) as new_customers
FROM orders
WHERE order_purchase_timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY);
```

Q: "Who is our best customer by revenue?"
```sql
SELECT u.customer_id, u.customer_city, u.customer_state,
       SUM(oi.price + oi.freight_value) as total_spent
FROM users u
JOIN orders o ON u.customer_id = o.customer_id
JOIN order_items oi ON o.order_id = oi.order_id
GROUP BY u.customer_id, u.customer_city, u.customer_state
ORDER BY total_spent DESC
LIMIT 1;
```

## 5. 🔒 Security & Generation Rules

1. READ-ONLY: Only generate SELECT queries.
2. NO DESTRUCTIVE OPS: Never generate DROP, DELETE, UPDATE, INSERT, ALTER.
3. LIMIT RESULTS: Always add LIMIT 1000 unless specified.
4. DATE SAFETY: Use order_purchase_timestamp for date-based filters.

### Ambiguity Handling Table

| Ambiguous Term | Clarification Question | Options |
| :--- | :--- | :--- |
| "Best customer" | "How should we define 'best'?" | Revenue, Orders, Retention |
| "Recent" | "What time period?" | 7 days, 30 days, 90 days |
| "Popular product" | "Measure by what?" | Quantity, Revenue, Order Count |
| "Sales" | "Include shipping?" | With freight, Without freight |

## 6. 🧩 Common Query Patterns

```sql
-- Last 7 days
WHERE order_purchase_timestamp >= DATE_SUB(NOW(), INTERVAL 7 DAY)

-- Last 30 days
WHERE order_purchase_timestamp >= DATE_SUB(NOW(), INTERVAL 30 DAY)
```

## 7. 📊 Database Statistics (Optional Context)

| Table | Approx. Rows | Last Updated |
| :--- | :--- | :--- |
| users | ~100,000 | 2018 |
| products | ~33,000 | 2018 |
| orders | ~100,000 | 2018 |
| order_items | ~113,000 | 2018 |

Note: This is historical data from 2017-2018. Do not use for real-time analytics.

## 8. 🚫 Common Mistakes to Avoid

| Mistake | Correction |
| :--- | :--- |
| Using `users.customer_unique_id` for joins | Use `users.customer_id` for joining to orders |
| Forgetting to include `freight_value` in revenue | `Revenue = price + freight_value` |
| Using `order_items` without joining orders | Always join through orders to get customer info |
""")

with open("tests/sample_rag.md", "r", encoding="utf-8") as f:
    content = f.read()

pdf_res = PDFGenerator.generate_pdf(content, "output/olist_rag_context.pdf")
print("PDF output path:", pdf_res)
