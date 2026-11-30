from psycopg.types.json import Jsonb


def retrieve(conn, run_id):
    return conn.execute(
        """SELECT r.run_id, r.verdict, r.note, r.snapshot, r.created_at, u.username AS reviewer
        FROM reviews r JOIN users u ON u.id=r.reviewer_id WHERE r.run_id=%s""", (run_id,),
    ).fetchone()


def create(conn, run_id, actor_id, data, snapshot):
    conn.execute(
        "INSERT INTO reviews(run_id,reviewer_id,verdict,note,snapshot) VALUES (%s,%s,%s,%s,%s)",
        (run_id, actor_id, data.verdict.value, data.note, Jsonb(snapshot)),
    )
    return retrieve(conn, run_id)
