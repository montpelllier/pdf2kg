import json
import os

from neo4j_db import Neo4jConnector, insert_relationship

# 1. connect Neo4j
user = os.environ.get("NEO4J_USER", "neo4j")
password = os.environ.get("NEO4J_PASSWORD", "12345678")
connector = Neo4jConnector(user, password)

triplets_path = "PATH"
# 2. read JSON file
with open(triplets_path, "r", encoding="utf-8") as f:
    data = json.load(f)

triplets = data["triplets"]

# 3. insert triplets
for t in triplets:
    if len(t) == 5:
        source, source_type, relation, target, target_type = t
        try:
            insert_relationship(connector, source, source_type, target, target_type, relation)
        except Exception as e:
            print(f"❌ Skip {t}, error: {e}")

connector.close()
