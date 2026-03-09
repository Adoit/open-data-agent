-- Seed data for integration tests

INSERT INTO customers (id, name, email, created_at) VALUES
    (1, 'Alice Smith', 'alice@example.com', '2025-01-15'),
    (2, 'Bob Jones', 'bob@example.com', '2025-02-20'),
    (3, 'Carol White', NULL, '2025-03-05');

INSERT INTO orders (id, customer_id, amount, status, created_at) VALUES
    (1, 1, 150.00, 'shipped', '2025-04-01'),
    (2, 1, 75.50, 'pending', '2025-04-10'),
    (3, 2, 200.00, 'cancelled', '2025-04-15'),
    (4, 3, 50.00, 'shipped', '2025-04-20');

INSERT INTO products (id, name, price, category) VALUES
    (1, 'Widget A', 29.99, 'widgets'),
    (2, 'Widget B', 49.99, 'widgets'),
    (3, 'Gadget X', 99.99, 'gadgets');
