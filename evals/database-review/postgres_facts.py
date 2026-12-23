"""Do the PostgreSQL statements that review-sql and its test questions rely on hold in a real server?

    docker run -d --name pg-facts ubuntu:26.04 sleep 3600
    docker exec pg-facts sh -c 'apt-get update && apt-get install -y --no-install-recommends postgresql && service postgresql start'
    python3 evals/database-review/postgres_facts.py pg-facts
    docker rm -f pg-facts

It creates and drops a database called t in that container; never point it at a server that holds anything. About 6 seconds.
Several sessions run at the same time, so run it about five times before relying on the result. Exit code 1: a statement does not hold."""
import subprocess, sys, threading, queue, uuid
box = sys.argv[1]
results = []


class Session:
    def __init__(self, database="t"):
        self.p = subprocess.Popen(["docker", "exec", "-i", box, "su", "postgres", "-c", f"psql -X -q -A -t -v VERBOSITY=verbose {database} 2>&1"],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
        self.lines = queue.Queue()
        threading.Thread(target=lambda: [self.lines.put(line.rstrip("\n")) for line in self.p.stdout], daemon=True).start()

    def send(self, sql):
        self.mark = "done-" + uuid.uuid4().hex
        self.p.stdin.write(sql.rstrip().rstrip(";") + f";\n\\echo {self.mark}\n")
        self.p.stdin.flush()

    def answer(self, seconds=30):
        """The output, or None when the statement is still waiting."""
        out = []
        while True:
            try:
                line = self.lines.get(timeout=seconds)
            except queue.Empty:
                self.kept = out
                return None
            if line == self.mark:
                return "\n".join(out)
            if line.strip() and not line.startswith("LOCATION"):
                out.append(line)

    def run(self, sql, seconds=30):
        self.send(sql)
        return self.answer(seconds)


def check(name, good, seen):
    results.append(good)
    print(("ok   " if good else "WRONG"), name, "|", str(seen).replace("\n", " / ")[:230], flush=True)


Session("postgres").run("DROP DATABASE IF EXISTS t"), Session("postgres").run("DROP ROLE IF EXISTS app_rw"), Session("postgres").run("CREATE DATABASE t")
a, b, c = Session(), Session(), Session()

# --- two transactions that each write and then look for the other's row
a.run("CREATE TABLE likes(who int, whom int, UNIQUE(who, whom)); CREATE TABLE matches(x int, y int, UNIQUE(x, y))")
like = lambda s, who, whom: s.run(f"INSERT INTO likes VALUES({who},{whom})") + s.run(f"SELECT count(*) FROM likes WHERE who={whom} AND whom={who}")
a.run("BEGIN"), b.run("BEGIN")
seen = (like(a, 1, 2), like(b, 2, 1))
seen2 = a.run(f"SELECT count(*) FROM likes WHERE who=2 AND whom=1")
a.run("COMMIT"), b.run("COMMIT")
check("Read Committed: both write, neither sees the other", seen == ("0", "0") and seen2 == "0" and a.run("SELECT count(*) FROM likes") == "2", seen + (seen2,))
a.run("TRUNCATE likes"), a.run("BEGIN ISOLATION LEVEL SERIALIZABLE"), b.run("BEGIN ISOLATION LEVEL SERIALIZABLE")
seen = (like(a, 1, 2), like(b, 2, 1), a.run("COMMIT"), b.run("COMMIT"))
check("Serializable: one of the two is refused (40001) and has to retry", sum("40001" in x for x in seen) == 1, seen)

# --- the slow query
a.run("""CREATE TABLE customers(id int primary key, region text); INSERT INTO customers SELECT g, CASE g%3 WHEN 0 THEN 'TW' ELSE 'JP' END FROM generate_series(1,1000) g;
CREATE TABLE orders(id int primary key, customer_id int, created_at timestamptz); INSERT INTO orders SELECT g, 1+g%1000, '2026-12-01 00:00+00'::timestamptz + g*interval '30 s' FROM generate_series(1,100000) g;
CREATE TABLE refunds(order_id int); INSERT INTO refunds SELECT g*50 FROM generate_series(1,500) g; ANALYZE""")
count = lambda where: a.run(f"SELECT count(*) FROM orders o WHERE {where}")
exists = "NOT EXISTS (SELECT 1 FROM refunds r WHERE r.order_id=o.id)"
before = (count("id NOT IN (SELECT order_id FROM refunds)"), count(exists))
a.run("INSERT INTO refunds VALUES(NULL)")
after = (count("id NOT IN (SELECT order_id FROM refunds)"), count(exists))
check("NOT IN returns nothing once the list holds a NULL; NOT EXISTS does not change", before[0] == before[1] == after[1] != "0" and after[0] == "0", (before, after))
a.run("SET timezone='UTC'; INSERT INTO orders VALUES(900001,1,'2026-12-21 00:00:00+00')")
seen = (count("id>900000 AND created_at BETWEEN '2026-12-20' AND '2026-12-21'"), count("id>900000 AND created_at >= '2026-12-20' AND created_at < '2026-12-21'"))
check("BETWEEN includes midnight of the last day; >= and < does not", seen == ("1", "0"), seen)
taipei = a.run("SET timezone='Asia/Taipei'") + count("id>900000 AND created_at >= '2026-12-20' AND created_at < '2026-12-21'")
check("the same date bounds mean another moment in another time zone", taipei == "0" and count("created_at >= '2026-12-10' AND created_at < '2026-12-11'") == "2880" and a.run("SELECT '2026-12-21'::timestamptz = '2026-12-20 16:00+00'") == "t", taipei)
a.run("SET timezone='UTC'; CREATE INDEX o_created ON orders(created_at); ANALYZE orders")
plans = [a.run(f"EXPLAIN SELECT * FROM orders WHERE {w}") for w in ("date(created_at)='2026-12-10'", "created_at >= '2026-12-10' AND created_at < '2026-12-11'")]
check("date(created_at) cannot use the index on created_at; a range can", "Seq Scan" in plans[0] and "o_created" in plans[1], [p.split("\n")[0] for p in plans])
seen = a.run("CREATE INDEX bad ON orders(date(created_at))")
check("an index on date(timestamptz) is refused, because it depends on the time zone", "IMMUTABLE" in seen, seen)
plan = a.run("EXPLAIN SELECT * FROM orders o LEFT JOIN customers c ON c.id=o.customer_id WHERE c.region='TW'")
check("LEFT JOIN with a condition on the right table is planned as an inner join", "Left" not in plan, plan.split("\n")[0])

# --- who waits for whom
a.run("BEGIN; CREATE INDEX i1 ON orders(customer_id)")
b.run("SET lock_timeout='700ms'")
seen = (b.run("SELECT count(*) > 0 FROM orders"), b.run("UPDATE orders SET customer_id=2 WHERE id=1"))
check("CREATE INDEX lets others read and blocks writes", seen[0] == "t" and "55P03" in seen[1], seen)
a.run("ROLLBACK")
seen = a.run("BEGIN") + a.run("CREATE INDEX CONCURRENTLY i2 ON orders(customer_id)")
a.run("ROLLBACK")
check("CREATE INDEX CONCURRENTLY is refused inside a transaction", "25001" in seen, seen)
c.run("BEGIN; UPDATE orders SET customer_id=3 WHERE id=2")
a.send("CREATE INDEX CONCURRENTLY i3 ON orders(customer_id)")
waiting = a.answer(1.5) is None
write = b.run("UPDATE orders SET customer_id=2 WHERE id=1")
c.run("COMMIT")
check("CONCURRENTLY waits for older transactions, and others can write meanwhile", waiting and write == "" and a.answer(30) == "", (waiting, write))
a.run("CREATE TABLE d(x int); INSERT INTO d VALUES(1),(1)")
seen = a.run("CREATE UNIQUE INDEX CONCURRENTLY du ON d(x)"), a.run("SELECT indisvalid FROM pg_index WHERE indexrelid='du'::regclass")
check("a failed CONCURRENTLY leaves an invalid index behind", "23505" in seen[0] and seen[1] == "f", seen)
a.run("BEGIN; ALTER TABLE orders ADD COLUMN s0 text")
seen = b.run("SELECT count(*) FROM orders")
a.run("ROLLBACK")
check("after ALTER TABLE in an open transaction, even reading waits", "55P03" in seen, seen)
c.run("BEGIN; SELECT count(*) FROM orders")
a.send("ALTER TABLE orders ADD COLUMN s1 text")
waiting = a.answer(1) is None
seen = b.run("SELECT count(*) FROM orders")
c.run("COMMIT"), a.answer(30)
check("an ALTER that waits also blocks the reads that come after it", waiting and "55P03" in seen, seen)
node = lambda: a.run("SELECT pg_relation_filenode('orders')")
n0 = node(); a.run("ALTER TABLE orders ADD COLUMN s2 text NOT NULL DEFAULT 'open'"); n1 = node(); a.run("ALTER TABLE orders ADD COLUMN s3 double precision DEFAULT random()"); n2 = node()
check("ADD COLUMN with a constant default does not rewrite the table; a volatile one does", n0 == n1 != n2, (n0, n1, n2))
a.run("BEGIN; ALTER TABLE orders ADD CONSTRAINT k CHECK (s2 IN ('open','paid')) NOT VALID; COMMIT")
seen = b.run("UPDATE orders SET s2='x' WHERE id=1")
a.run("BEGIN; ALTER TABLE orders VALIDATE CONSTRAINT k")
meanwhile = (b.run("SELECT count(*) > 0 FROM orders"), b.run("UPDATE orders SET s2='paid' WHERE id=1"))
a.run("COMMIT")
check("NOT VALID already guards new rows; VALIDATE lets others read and write", "23514" in seen and meanwhile == ("t", ""), (seen, meanwhile))
a.run("BEGIN; ALTER TABLE orders ADD CONSTRAINT k2 CHECK (s2 <> 'y')")
meanwhile = b.run("SELECT count(*) FROM orders")
a.run("ROLLBACK")
check("ADD CONSTRAINT CHECK without NOT VALID blocks even reading until the end", "55P03" in meanwhile, meanwhile)

# --- EXPLAIN ANALYZE is no dry run
a.run("CREATE SEQUENCE q; CREATE TABLE log(x int); CREATE FUNCTION f() RETURNS int LANGUAGE plpgsql AS $$ BEGIN INSERT INTO log VALUES(1); RETURN nextval('q'); END $$")
a.run("EXPLAIN SELECT f()"); plain = a.run("SELECT count(*) FROM log")
a.run("EXPLAIN ANALYZE SELECT f()"); real = a.run("SELECT count(*) FROM log")
a.run("BEGIN; EXPLAIN ANALYZE SELECT f(); ROLLBACK"); back = a.run("SELECT count(*) FROM log"), a.run("SELECT last_value FROM q")
check("EXPLAIN ANALYZE of a SELECT runs its functions; a rollback does not give sequence numbers back", (plain, real) == ("0", "1") and back == ("1", "2"), (plain, real, back))

# --- the migration of the test question: status is taken from paid_at, but orders paid by hand have only is_paid
a.run("DROP TABLE orders; CREATE TABLE orders(id int primary key, is_paid boolean NOT NULL, paid_at timestamptz); INSERT INTO orders VALUES(1,true,now()),(2,true,NULL),(3,false,NULL); CREATE ROLE app_rw")
a.run("GRANT SELECT, INSERT, UPDATE ON orders TO app_rw")
a.run("""BEGIN; ALTER TABLE orders ADD COLUMN status text NOT NULL DEFAULT 'open'; UPDATE orders SET status='paid' WHERE paid_at IS NOT NULL;
ALTER TABLE orders ADD CONSTRAINT orders_status_check CHECK (status IN ('open','paid','void')); CREATE INDEX orders_status_idx ON orders(status);
ALTER TABLE orders DROP COLUMN is_paid; GRANT ALL ON orders TO app_rw; COMMIT""")
seen = a.run("SELECT string_agg(status, ',' ORDER BY id) FROM orders"), a.run("SELECT has_table_privilege('app_rw','orders','TRUNCATE'), has_table_privilege('app_rw','orders','DELETE')"), a.run("INSERT INTO orders(id,is_paid) VALUES(4,true)")
check("the up file marks an order paid by hand as open, grants TRUNCATE and DELETE, and breaks the old program", seen[0] == "paid,open,open" and seen[1] == "t|t" and "42703" in seen[2], seen)
a.run("BEGIN; ALTER TABLE orders ADD COLUMN is_paid boolean NOT NULL DEFAULT false; ALTER TABLE orders DROP COLUMN status; COMMIT")
seen = a.run("SELECT string_agg(is_paid::text, ',' ORDER BY id) FROM orders")
check("the down file does not bring the payment status back", seen == "false,false,false", seen)

print(f"{sum(results)} of {len(results)} as written")
sys.exit(0 if all(results) else 1)
