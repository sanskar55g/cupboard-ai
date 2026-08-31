"""
Creates a sample SQLite database populated with Olist mock data
for immediate local testing and query execution.
"""

import sqlite3
import os


def create_sample_sqlite_db(db_path: str = "examples/olist/olist.db"):
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    if os.path.exists(db_path):
        os.remove(db_path)

    conn = sqlite3.connect(db_path)
    cur = conn.cursor()

    cur.executescript("""
    CREATE TABLE users (
        customer_id VARCHAR(50) PRIMARY KEY,
        customer_unique_id VARCHAR(50),
        customer_zip_code_prefix INT,
        customer_city VARCHAR(100),
        customer_state VARCHAR(20)
    );

    CREATE TABLE products (
        product_id VARCHAR(50) PRIMARY KEY,
        product_category_name VARCHAR(100),
        product_name_lenght INT,
        product_description_lenght INT,
        product_photos_qty INT,
        product_weight_g INT,
        product_length_cm INT,
        product_height_cm INT,
        product_width_cm INT
    );

    CREATE TABLE orders (
        order_id VARCHAR(50) PRIMARY KEY,
        customer_id VARCHAR(50),
        order_status VARCHAR(50),
        order_purchase_timestamp DATETIME,
        order_approved_at DATETIME,
        order_delivered_carrier_date DATETIME,
        order_delivered_customer_date DATETIME,
        order_estimated_delivery_date DATETIME,
        FOREIGN KEY (customer_id) REFERENCES users(customer_id)
    );

    CREATE TABLE order_items (
        order_id VARCHAR(50),
        order_item_id INT,
        product_id VARCHAR(50),
        seller_id VARCHAR(50),
        shipping_limit_date DATETIME,
        price DECIMAL(10,2),
        freight_value DECIMAL(10,2),
        PRIMARY KEY (order_id, order_item_id),
        FOREIGN KEY (order_id) REFERENCES orders(order_id),
        FOREIGN KEY (product_id) REFERENCES products(product_id)
    );

    -- Sample Users
    INSERT INTO users VALUES
        ('c_001', 'u_101', 10001, 'sao paulo', 'SP'),
        ('c_002', 'u_101', 10001, 'sao paulo', 'SP'),
        ('c_003', 'u_102', 20002, 'rio de janeiro', 'RJ'),
        ('c_004', 'u_103', 30003, 'belo horizonte', 'MG'),
        ('c_005', 'u_104', 40004, 'curitiba', 'PR');

    -- Sample Products
    INSERT INTO products VALUES
        ('p_001', 'beleza_saude', 40, 250, 2, 500, 20, 10, 15),
        ('p_002', 'informatica_acessorios', 45, 300, 3, 800, 25, 12, 18),
        ('p_003', 'cama_mesa_banho', 35, 180, 1, 1200, 30, 20, 25),
        ('p_004', 'esporte_lazer', 50, 400, 4, 650, 22, 15, 16);

    -- Sample Orders
    INSERT INTO orders VALUES
        ('o_1001', 'c_001', 'delivered', '2018-05-10 10:30:00', '2018-05-10 11:00:00', '2018-05-11 14:00:00', '2018-05-15 16:00:00', '2018-05-20 00:00:00'),
        ('o_1002', 'c_002', 'delivered', '2018-06-12 14:20:00', '2018-06-12 14:45:00', '2018-06-13 09:00:00', '2018-06-18 12:00:00', '2018-06-22 00:00:00'),
        ('o_1003', 'c_003', 'delivered', '2018-07-01 09:15:00', '2018-07-01 09:30:00', '2018-07-02 10:00:00', '2018-07-06 17:00:00', '2018-07-10 00:00:00'),
        ('o_1004', 'c_004', 'shipped',   '2018-07-15 18:00:00', '2018-07-15 18:30:00', '2018-07-16 11:00:00', NULL,                  '2018-07-25 00:00:00'),
        ('o_1005', 'c_005', 'cancelled', '2018-08-01 11:00:00', '2018-08-01 11:15:00', NULL,                 NULL,                  '2018-08-10 00:00:00');

    -- Sample Order Items
    INSERT INTO order_items VALUES
        ('o_1001', 1, 'p_001', 's_901', '2018-05-15 11:00:00', 120.00, 15.50),
        ('o_1001', 2, 'p_002', 's_902', '2018-05-15 11:00:00', 85.00,  12.00),
        ('o_1002', 1, 'p_003', 's_903', '2018-06-17 14:45:00', 210.00, 25.00),
        ('o_1003', 1, 'p_004', 's_904', '2018-07-05 09:30:00', 350.00, 30.00),
        ('o_1004', 1, 'p_002', 's_902', '2018-07-20 18:30:00', 85.00,  12.00);
    """)

    conn.commit()
    conn.close()
    print(f"✅ Sample database created at: {db_path}")


if __name__ == "__main__":
    create_sample_sqlite_db()
