# pdf2kg

Minimal pipeline to extract a domain knowledge graph from PDF literature and load it into Neo4j.

## Overview
This project has two main steps:
1. PDF -> Triplets (`extraction/pdf_knowledge_extractor.py`):
   - Extracts readable main body text from a PDF (filters headers/footers & small fonts).
   - Cleans and segments the text.
   - Uses a local LLM (via Ollama) to extract domain entities and relations focused on periodontal disease and peri-implantitis.
   - Produces a JSON file containing a list of unique triplets.
2. Triplets -> Neo4j (`extraction/update_kg.py`):
   - Reads the JSON result file.
   - Inserts entities and relationships into a Neo4j graph.

## Triplet Format
Each extracted relation is a 5‑element list:
```
["head_entity", "head_entity_type", "relation", "tail_entity", "tail_entity_type"]
```
The JSON produced by the extractor contains (simplified):
```json
{
  "pdf_path": ".../paper.pdf",
  "total_segments": 12,
  "raw_triplets_count": 85,
  "unique_triplets_count": 53,
  "triplets": [
    ["Periodontitis", "Disease", "associated_with", "Smoking", "RiskFactor"],
    ["Dental implant", "Pathogen", "causes", "Inflammation", "Symptom"]
  ]
}
```

## Requirements
Install Python packages (example):
```
pip install PyMuPDF ollama neo4j
```
Additional components:
- Ollama installed locally (https://ollama.com) and a pulled model matching `model_name` (default in code: `qwen3:8b`). Example: `ollama pull qwen3:8b`.
- A running Neo4j instance (local or remote).
- A helper module `neo4j_db.py` providing `Neo4jConnector` and `insert_relationship` (referenced by `update_kg.py`). Implement or supply this before running ingestion.

## Configuration
Environment variables (optional; defaults shown):
- `NEO4J_USER` (default `neo4j`)
- `NEO4J_PASSWORD` (default `12345678`)

Update paths in scripts:
- In `pdf_knowledge_extractor.py`, set `pdf_path` in `main()`.
- In `update_kg.py`, set `triplets_path` to the JSON file produced by the extractor.

## Usage
### 1. Extract Knowledge Triplets from a PDF
```python
from extraction.pdf_knowledge_extractor import PDFKnowledgeExtractor

extractor = PDFKnowledgeExtractor(model_name="qwen3:8b")
result = extractor.process_pdf(r"C:\path\to\paper.pdf")
if "error" not in result:
    extractor.save_results(result, r"C:\path\to\paper_knowledge_extraction_result.json")
```
Or run the script directly after editing `pdf_path`:
```
python extraction\pdf_knowledge_extractor.py
```

### 2. Load Triplets into Neo4j
Edit `extraction/update_kg.py`:
```python
triplets_path = r"C:\path\to\paper_knowledge_extraction_result.json"
```
Set environment variables (Windows cmd):
```
set NEO4J_USER=neo4j
set NEO4J_PASSWORD=your_password
```
Run:
```
python extraction\update_kg.py
```