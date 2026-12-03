\getenv app_db_name APP_DB_NAME
\getenv admin_user APP_DB_ADMIN_USER
\connect :"app_db_name"

SET ROLE :"admin_user";

INSERT INTO app.database_type (code, display_name, default_port, sql_dialect) VALUES
    ('postgresql', 'PostgreSQL', 5432, 'postgres'),
    ('mysql', 'MySQL', 3306, 'mysql'),
    ('mariadb', 'MariaDB', 3306, 'mysql'),
    ('sqlite', 'SQLite', NULL, 'sqlite'),
    ('sqlserver', 'Microsoft SQL Server', 1433, 'tsql');

INSERT INTO app.connection_profile (database_type_id, name, host, port, database_name, username, encrypted_password, ssl_mode, is_read_only, created_at, updated_at)
SELECT database_type_id, 'Retail (demo)', 'host.docker.internal', 5433, 'retail', 'nl2sql_agent', NULL, 'prefer', true, TIMESTAMPTZ '2026-01-05 09:00:00+03', TIMESTAMPTZ '2026-01-05 09:00:00+03'
FROM app.database_type
WHERE code = 'postgresql';

CREATE TEMPORARY TABLE seed_table_card (table_name text, summary text, grain text, estimated_row_count bigint);

INSERT INTO seed_table_card VALUES
    ('region', 'Geographic regions of Turkey in which the retailer operates.', 'One row per region.', 4),
    ('city', 'Cities that host stores or customers; each city belongs to one region.', 'One row per city.', 8),
    ('store', 'Sales channels: physical stores with floor area and the single online store (store_type = ''online'', floor_area_m2 is NULL).', 'One row per store.', 12),
    ('category', 'Product categories such as Televizyon, Cep Telefonu, Klima and Isıtıcı.', 'One row per category.', 13),
    ('brand', 'Product brands with their country of origin.', 'One row per brand.', 15),
    ('product', 'Sellable products with category, brand, list price in TRY at launch or January 2025 and launch date.', 'One row per product.', 300),
    ('customer', 'Registered loyalty customers with home city, segment (Bireysel, Premium, Kurumsal) and registration date. email and phone are personal data.', 'One row per customer.', 5000),
    ('campaign', 'Discount campaigns with a discount rate, validity period and an optional category restriction.', 'One row per campaign.', 11),
    ('receipt', 'Sales receipts (orders) issued in 2025 by a store; customer_id is NULL for anonymous in-store sales and campaign_id is set when a campaign discount was applied.', 'One row per receipt.', 49957),
    ('receipt_line', 'Products sold on a receipt with quantity, unit price in TRY at the time of sale and line discount amount.', 'One row per receipt and line number.', 114565),
    ('payment_method', 'Payment methods such as Kredi Kartı, Banka Kartı, Nakit and Kapıda Ödeme.', 'One row per payment method.', 8),
    ('payment', 'Payments that settle a receipt; split payments produce several rows per receipt. installment_count > 1 marks an installment sale.', 'One row per payment.', 53704),
    ('product_return', 'Returned quantities of a receipt line with return timestamp and reason.', 'One row per returned receipt line.', 4341);

INSERT INTO app.table_card (connection_profile_id, schema_name, table_name, summary, grain, estimated_row_count)
SELECT cp.connection_profile_id, 'retail', s.table_name, s.summary, s.grain, s.estimated_row_count
FROM seed_table_card AS s
CROSS JOIN app.connection_profile AS cp
WHERE cp.name = 'Retail (demo)';

INSERT INTO app.glossary_term (connection_profile_id, term, definition, sql_expression)
SELECT cp.connection_profile_id, g.term, g.definition, g.sql_expression
FROM (VALUES
    ('revenue', 'Gross sales value before discounts: quantity times unit price over receipt lines, in TRY.', 'SUM(receipt_line.quantity * receipt_line.unit_price)'),
    ('net revenue', 'Sales value after campaign discounts, before returns, in TRY.', 'SUM(receipt_line.quantity * receipt_line.unit_price - receipt_line.discount_amount)'),
    ('average basket', 'Average net revenue per receipt.', 'SUM(receipt_line.quantity * receipt_line.unit_price - receipt_line.discount_amount) / COUNT(DISTINCT receipt.receipt_id)'),
    ('basket size', 'Average number of receipt lines per receipt.', 'COUNT(*)::numeric / COUNT(DISTINCT receipt_line.receipt_id)'),
    ('return rate', 'Share of receipt lines that were (partly) returned.', 'COUNT(product_return.product_return_id)::numeric / COUNT(receipt_line.*)'),
    ('online share', 'Share of receipts issued by the online store.', 'AVG((store.store_type = ''online'')::int)'),
    ('installment sale', 'A payment split into several monthly installments; installment_count greater than 1.', 'payment.installment_count > 1'),
    ('contactless payment', 'An in-store card payment made by tapping the card or phone.', 'payment.is_contactless'),
    ('split payment', 'A receipt settled with more than one payment row, for example gift voucher plus credit card.', 'COUNT(payment.payment_id) > 1 per receipt'),
    ('active customer', 'A registered customer with at least one receipt in the analysed period.', 'COUNT(DISTINCT receipt.customer_id)')
) AS g (term, definition, sql_expression)
CROSS JOIN app.connection_profile AS cp
WHERE cp.name = 'Retail (demo)';

INSERT INTO app.example_query (connection_profile_id, question, sql_text)
SELECT cp.connection_profile_id, e.question, e.sql_text
FROM (VALUES
    ('What was the total net revenue in 2025?',
     'SELECT SUM(rl.quantity * rl.unit_price - rl.discount_amount) AS net_revenue FROM retail.receipt_line AS rl JOIN retail.receipt AS r ON r.receipt_id = rl.receipt_id WHERE r.issued_at >= DATE ''2025-01-01'' AND r.issued_at < DATE ''2026-01-01'';'),
    ('Show net revenue by month.',
     'SELECT date_trunc(''month'', r.issued_at)::date AS month, SUM(rl.quantity * rl.unit_price - rl.discount_amount) AS net_revenue FROM retail.receipt AS r JOIN retail.receipt_line AS rl ON rl.receipt_id = r.receipt_id GROUP BY 1 ORDER BY 1;'),
    ('What is the average basket by store type?',
     'SELECT s.store_type, ROUND(SUM(rl.quantity * rl.unit_price - rl.discount_amount) / COUNT(DISTINCT r.receipt_id), 2) AS average_basket FROM retail.receipt AS r JOIN retail.store AS s ON s.store_id = r.store_id JOIN retail.receipt_line AS rl ON rl.receipt_id = r.receipt_id GROUP BY s.store_type ORDER BY s.store_type;'),
    ('Which 10 products sold the most units?',
     'SELECT p.name AS product, SUM(rl.quantity) AS units_sold FROM retail.receipt_line AS rl JOIN retail.product AS p ON p.product_id = rl.product_id GROUP BY p.name ORDER BY units_sold DESC LIMIT 10;'),
    ('What is the payment method mix by number of payments?',
     'SELECT pm.name AS payment_method, COUNT(*) AS payments, ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER (), 1) AS share_percent FROM retail.payment AS p JOIN retail.payment_method AS pm ON pm.payment_method_id = p.payment_method_id GROUP BY pm.name ORDER BY payments DESC;'),
    ('What is the return rate by category?',
     'SELECT c.name AS category, ROUND(100.0 * COUNT(pr.product_return_id) / COUNT(*), 2) AS return_rate_percent FROM retail.receipt_line AS rl JOIN retail.product AS p ON p.product_id = rl.product_id JOIN retail.category AS c ON c.category_id = p.category_id LEFT JOIN retail.product_return AS pr ON pr.receipt_id = rl.receipt_id AND pr.line_number = rl.line_number GROUP BY c.name ORDER BY return_rate_percent DESC;'),
    ('Which stores issued the most receipts in November 2025?',
     'SELECT s.name AS store, COUNT(*) AS receipts FROM retail.receipt AS r JOIN retail.store AS s ON s.store_id = r.store_id WHERE r.issued_at >= DATE ''2025-11-01'' AND r.issued_at < DATE ''2025-12-01'' GROUP BY s.name ORDER BY receipts DESC;'),
    ('What share of credit card payments were installment sales?',
     'SELECT ROUND(100.0 * AVG((p.installment_count > 1)::int), 1) AS installment_share_percent FROM retail.payment AS p JOIN retail.payment_method AS pm ON pm.payment_method_id = p.payment_method_id WHERE pm.code = ''KK'';'),
    ('Show net revenue by region.',
     'SELECT rg.name AS region, SUM(rl.quantity * rl.unit_price - rl.discount_amount) AS net_revenue FROM retail.receipt AS r JOIN retail.store AS s ON s.store_id = r.store_id JOIN retail.city AS ci ON ci.city_id = s.city_id JOIN retail.region AS rg ON rg.region_id = ci.region_id JOIN retail.receipt_line AS rl ON rl.receipt_id = r.receipt_id GROUP BY rg.name ORDER BY net_revenue DESC;'),
    ('How many active customers are there per segment?',
     'SELECT cu.segment, COUNT(DISTINCT r.customer_id) AS active_customers FROM retail.receipt AS r JOIN retail.customer AS cu ON cu.customer_id = r.customer_id GROUP BY cu.segment ORDER BY active_customers DESC;'),
    ('How did air conditioner and heater unit sales change by month?',
     'SELECT date_trunc(''month'', r.issued_at)::date AS month, SUM(rl.quantity) FILTER (WHERE c.name = ''Klima'') AS air_conditioner_units, SUM(rl.quantity) FILTER (WHERE c.name = ''Isıtıcı'') AS heater_units FROM retail.receipt AS r JOIN retail.receipt_line AS rl ON rl.receipt_id = r.receipt_id JOIN retail.product AS p ON p.product_id = rl.product_id JOIN retail.category AS c ON c.category_id = p.category_id GROUP BY 1 ORDER BY 1;'),
    ('How much discount did each campaign give?',
     'SELECT ca.name AS campaign, COUNT(DISTINCT r.receipt_id) AS receipts, SUM(rl.discount_amount) AS total_discount FROM retail.campaign AS ca JOIN retail.receipt AS r ON r.campaign_id = ca.campaign_id JOIN retail.receipt_line AS rl ON rl.receipt_id = r.receipt_id GROUP BY ca.name, ca.starts_on ORDER BY ca.starts_on;')
) AS e (question, sql_text)
CROSS JOIN app.connection_profile AS cp
WHERE cp.name = 'Retail (demo)';

INSERT INTO app.sensitive_column (table_card_id, column_name, sensitivity, reason)
SELECT tc.table_card_id, s.column_name, 'personal_data', s.reason
FROM (VALUES
    ('email', 'Customer e-mail address; personal contact data that must never be selected or displayed.'),
    ('phone', 'Customer phone number; personal contact data that must never be selected or displayed.')
) AS s (column_name, reason)
JOIN app.table_card AS tc ON tc.schema_name = 'retail' AND tc.table_name = 'customer';

INSERT INTO app.embedding_model (provider, name, dimensions, distance_metric, is_placeholder)
VALUES ('placeholder', 'setseed-random-placeholder-1024', 1024, 'cosine', true);

CREATE FUNCTION pg_temp.placeholder_embedding(seed double precision) RETURNS vector
LANGUAGE plpgsql
AS $$
BEGIN
    PERFORM setseed(seed);
    RETURN (SELECT array_agg(random() * 2 - 1 ORDER BY dimension)::vector(1024) FROM generate_series(1, 1024) AS dimension);
END;
$$;

INSERT INTO app.table_card_embedding (table_card_id, embedding_model_id, embedding)
SELECT tc.table_card_id, em.embedding_model_id, pg_temp.placeholder_embedding(0.1 + tc.table_card_id / 1000.0)
FROM app.table_card AS tc
CROSS JOIN app.embedding_model AS em
WHERE em.is_placeholder;

INSERT INTO app.glossary_term_embedding (glossary_term_id, embedding_model_id, embedding)
SELECT gt.glossary_term_id, em.embedding_model_id, pg_temp.placeholder_embedding(0.4 + gt.glossary_term_id / 1000.0)
FROM app.glossary_term AS gt
CROSS JOIN app.embedding_model AS em
WHERE em.is_placeholder;

INSERT INTO app.example_query_embedding (example_query_id, embedding_model_id, embedding)
SELECT eq.example_query_id, em.embedding_model_id, pg_temp.placeholder_embedding(0.7 + eq.example_query_id / 1000.0)
FROM app.example_query AS eq
CROSS JOIN app.embedding_model AS em
WHERE em.is_placeholder;

WITH profile AS (
    SELECT connection_profile_id FROM app.connection_profile WHERE name = 'Retail (demo)'
),
history AS (
    INSERT INTO app.query_history (connection_profile_id, source, question, sql_text, status, row_count, duration_ms, error_message, executed_at)
    SELECT profile.connection_profile_id, h.source, h.question, h.sql_text, h.status, h.row_count, h.duration_ms, h.error_message, h.executed_at
    FROM profile
    CROSS JOIN (VALUES
        ('agent', 'Show net revenue by month.', 'SELECT date_trunc(''month'', r.issued_at)::date AS month, SUM(rl.quantity * rl.unit_price - rl.discount_amount) AS net_revenue FROM retail.receipt AS r JOIN retail.receipt_line AS rl ON rl.receipt_id = r.receipt_id GROUP BY 1 ORDER BY 1 LIMIT 1000;', 'succeeded', 12, 184, NULL, TIMESTAMPTZ '2026-01-12 10:15:04+03'),
        ('manual', NULL, 'SELECT s.name, COUNT(*) AS receipts FROM retail.receipt AS r JOIN retail.store AS s ON s.store_id = r.store_id GROUP BY s.name ORDER BY receipts DESC LIMIT 1000;', 'succeeded', 12, 96, NULL, TIMESTAMPTZ '2026-01-12 10:21:47+03'),
        ('agent', 'List the phone numbers of our premium customers.', 'SELECT cu.full_name, cu.phone FROM retail.customer AS cu WHERE cu.segment = ''Premium'' LIMIT 1000;', 'rejected', NULL, NULL, 'Query references sensitive column retail.customer.phone.', TIMESTAMPTZ '2026-01-12 10:30:12+03')
    ) AS h (source, question, sql_text, status, row_count, duration_ms, error_message, executed_at)
    RETURNING query_history_id, status
)
INSERT INTO app.validation_result (query_history_id, rule_code, passed, message)
SELECT history.query_history_id, v.rule_code, NOT (history.status = 'rejected' AND v.rule_code = 'sensitive_columns'),
       CASE WHEN history.status = 'rejected' AND v.rule_code = 'sensitive_columns' THEN 'Column retail.customer.phone is flagged as personal data.' ELSE v.message END
FROM history
CROSS JOIN (VALUES
    ('single_statement', 'Exactly one statement.'),
    ('read_only', 'Statement is a read-only SELECT.'),
    ('known_objects', 'All referenced tables and columns exist.'),
    ('sensitive_columns', 'No sensitive columns referenced.'),
    ('row_limit', 'Row limit of 1000 applied.')
) AS v (rule_code, message);

RESET ROLE;