-- Olist E-Commerce Database Schema DDL
-- Tables: users, products, orders, order_items

CREATE TABLE users (
    customer_id VARCHAR(50) PRIMARY KEY COMMENT 'Unique ID per order (can differ for same person)',
    customer_unique_id VARCHAR(50) COMMENT 'Actual person ID (consistent across orders)',
    customer_zip_code_prefix INT COMMENT 'Postal code prefix',
    customer_city VARCHAR(100) COMMENT 'Customer city',
    customer_state VARCHAR(20) COMMENT 'Customer state (e.g., SP, RJ)'
);

CREATE TABLE products (
    product_id VARCHAR(50) PRIMARY KEY COMMENT 'Unique product identifier',
    product_category_name VARCHAR(100) COMMENT 'Product category (in Portuguese)',
    product_name_lenght INT COMMENT 'Name length (characters)',
    product_description_lenght INT COMMENT 'Description length (characters)',
    product_photos_qty INT COMMENT 'Number of photos',
    product_weight_g INT COMMENT 'Weight in grams',
    product_length_cm INT COMMENT 'Length in cm',
    product_height_cm INT COMMENT 'Height in cm',
    product_width_cm INT COMMENT 'Width in cm'
);

CREATE TABLE orders (
    order_id VARCHAR(50) PRIMARY KEY COMMENT 'Unique order identifier',
    customer_id VARCHAR(50) COMMENT 'Links to users.customer_id',
    order_status VARCHAR(50) COMMENT 'Status: delivered, shipped, cancelled, created, approved',
    order_purchase_timestamp DATETIME COMMENT 'When order was placed',
    order_approved_at DATETIME COMMENT 'When payment was approved',
    order_delivered_carrier_date DATETIME COMMENT 'When handed to carrier',
    order_delivered_customer_date DATETIME COMMENT 'When delivered to customer',
    order_estimated_delivery_date DATETIME COMMENT 'Expected delivery date',
    FOREIGN KEY (customer_id) REFERENCES users(customer_id)
);

CREATE TABLE order_items (
    order_id VARCHAR(50) COMMENT 'Links to orders.order_id',
    order_item_id INT COMMENT 'Line item number (1, 2, 3...)',
    product_id VARCHAR(50) COMMENT 'Links to products.product_id',
    seller_id VARCHAR(50) COMMENT 'Seller identifier',
    shipping_limit_date DATETIME COMMENT 'Deadline to ship',
    price DECIMAL(10,2) COMMENT 'Item price',
    freight_value DECIMAL(10,2) COMMENT 'Shipping cost',
    PRIMARY KEY (order_id, order_item_id),
    FOREIGN KEY (order_id) REFERENCES orders(order_id),
    FOREIGN KEY (product_id) REFERENCES products(product_id)
);
