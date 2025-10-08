from flask import Flask, jsonify, request, render_template
import hashlib, json, sqlite3, os
from time import time
from flask_cors import CORS

app = Flask(__name__)
CORS(app)

DB_FILE = "blockchain.db"

# ---- ensure DB/table exists ----
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id TEXT,
            name TEXT,
            manufacturer TEXT,
            location TEXT,
            date TEXT
        )
    ''')
    conn.commit()
    conn.close()

init_db()

# ---- Blockchain class ----
class Blockchain:
    def __init__(self):
        self.chain = []
        # create genesis block
        self.create_block({"message": "Genesis Block"}, previous_hash="0")
        # append blocks from DB (if any)
        self.load_chain_from_db()

    def create_block(self, data, previous_hash):
        block = {
            "index": len(self.chain),
            "timestamp": time(),
            "data": data,
            "previous_hash": previous_hash
        }
        block["hash"] = self.hash_block(block)
        self.chain.append(block)
        return block

    def add_block(self, data):
        prev_hash = self.chain[-1]["hash"] if self.chain else "0"
        return self.create_block(data, prev_hash)

    def hash_block(self, block):
        b = dict(block)
        b.pop("hash", None)
        return hashlib.sha256(json.dumps(b, sort_keys=True).encode()).hexdigest()

    def load_chain_from_db(self):
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT product_id, name, manufacturer, location, date FROM products ORDER BY id")
        rows = c.fetchall()
        conn.close()
        for r in rows:
            data = {"product_id": r[0], "name": r[1], "manufacturer": r[2], "location": r[3], "date": r[4]}
            prev_hash = self.chain[-1]["hash"] if self.chain else "0"
            self.create_block(data, prev_hash)

    def find_first_tampered_index(self):
        conn = sqlite3.connect(DB_FILE)
        c = conn.cursor()
        c.execute("SELECT product_id, name, manufacturer, location, date FROM products ORDER BY id")
        rows = c.fetchall()
        conn.close()

        first_mismatch = None
        # internal chain mismatch
        for i in range(1, len(self.chain)):
            prev = self.chain[i-1]
            curr = self.chain[i]
            if curr["previous_hash"] != prev["hash"] or curr["hash"] != self.hash_block(curr):
                first_mismatch = i
                break

        # check against DB
        for j, row in enumerate(rows):
            chain_index = j + 1
            if chain_index >= len(self.chain):
                first_mismatch = chain_index if first_mismatch is None else min(first_mismatch, chain_index)
                break
            block = self.chain[chain_index]
            db_data = {"product_id": row[0], "name": row[1], "manufacturer": row[2], "location": row[3], "date": row[4]}
            if block["data"] != db_data:
                first_mismatch = chain_index if first_mismatch is None else min(first_mismatch, chain_index)
                break

        return first_mismatch

blockchain = Blockchain()

# ---- routes ----
@app.route("/")
def index():
    return render_template("index.html")

@app.route("/add_product", methods=["POST"])
def add_product():
    data = request.get_json()
    required = ["product_id", "name", "manufacturer", "location", "date"]
    if not all(k in data and data[k] != "" for k in required):
        return jsonify({"error": "missing fields"}), 400

    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("INSERT INTO products (product_id, name, manufacturer, location, date) VALUES (?, ?, ?, ?, ?)",
              (data["product_id"], data["name"], data["manufacturer"], data["location"], data["date"]))
    conn.commit()
    conn.close()

    block = blockchain.add_block(data)
    return jsonify({"message": "Product added to DB and blockchain", "block": block}), 201

@app.route("/chain", methods=["GET"])
def get_chain():
    first_tampered = blockchain.find_first_tampered_index()
    tampered_indexes = list(range(first_tampered, len(blockchain.chain))) if first_tampered is not None else []
    return jsonify({"chain": blockchain.chain, "tampered_indexes": tampered_indexes}), 200

@app.route("/tamper", methods=["POST"])
def tamper():
    data = request.get_json() or {}
    index = int(data.get("index", 2))
    if index < 1 or index >= len(blockchain.chain):
        return jsonify({"error": "invalid index; cannot tamper genesis or out of range"}), 400
    blockchain.chain[index]["data"]["name"] = "FAKE PRODUCT"
    return jsonify({"message": f"Block at index {index} tampered in-memory."}), 200

@app.route("/products", methods=["GET"])
def products():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT * FROM products ORDER BY id")
    rows = c.fetchall()
    conn.close()
    products = [{"id": r[0], "product_id": r[1], "name": r[2], "manufacturer": r[3], "location": r[4], "date": r[5]} for r in rows]
    return jsonify(products), 200

if __name__ == "__main__":
    app.run(debug=True)
