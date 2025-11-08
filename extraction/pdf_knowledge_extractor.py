import json
import re
from typing import List, Dict

import fitz
import ollama


def extract_nonthinking_answer(response_text: str) -> str:
    final_answer = re.sub(r"<think>.*?</think>\s*", "", response_text, flags=re.DOTALL)

    return final_answer.strip()


class PDFKnowledgeExtractor:
    """PDF knowledge graph extractor, integrating text extraction, cleaning, segmentation and LLM entity relation extraction"""

    def __init__(self, model_name):
        self.model_name = model_name
        self.entity_categories = ["Disease", "Pathogen", "Symptom", "Treatment", "RiskFactor"]

    def extract_text_from_pdf(self, pdf_path: str, font_threshold=9, top_margin=50, bottom_margin=50) -> str:
        """
        Extract and clean main text from PDF

        Args:
            pdf_path: PDF file path
            font_threshold: Font size threshold, text smaller than this might be headers/footers
            top_margin: Top page margin
            bottom_margin: Bottom page margin

        Returns:
            Cleaned text
        """
        text = ""
        try:
            with fitz.open(pdf_path) as doc:
                for page in doc:
                    blocks = page.get_text("dict")["blocks"]
                    for block in blocks:
                        # Only process text blocks
                        if block.get('type', 1) != 0:
                            continue

                        x0, y0, x1, y1 = block['bbox']

                        # Get font size (use first span's font size as representative)
                        fontsize = 0
                        if block.get('lines'):
                            for line in block['lines']:
                                if line.get('spans'):
                                    fontsize = line['spans'][0].get('size', 0)
                                    break

                        # Cleaning rules: filter small fonts and headers/footers
                        if fontsize < font_threshold:
                            continue
                        if y0 < top_margin or y1 > page.rect.height - bottom_margin:
                            continue

                        # Extract text content
                        block_text = ""
                        for line in block.get('lines', []):
                            line_text = " ".join(span.get('text', '') for span in line.get('spans', []))
                            block_text += line_text + " "

                        # Filter text ending with pure numbers (might be page numbers)
                        block_text = block_text.strip()
                        if block_text and not (block_text.endswith('.') and block_text[:-1].isdigit()):
                            text += block_text + "\n"

        except Exception as e:
            print(f"PDF extraction error: {e}")
            return ""

        return text

    def clean_text(self, text: str) -> str:
        """
        Further clean text

        Args:
            text: Raw text

        Returns:
            Cleaned text
        """
        # Remove excessive whitespace characters
        text = re.sub(r'\s+', ' ', text)

        # Remove page numbers and other numbers
        text = re.sub(r'^\d+$', '', text, flags=re.MULTILINE)

        # Remove overly short lines (might be noise)
        lines = text.split('\n')
        cleaned_lines = [line.strip() for line in lines if len(line.strip()) > 10]

        return '\n'.join(cleaned_lines)

    def segment_text(self, text: str, max_length=1500) -> List[str]:
        """
        Segment text, each segment not exceeding specified length

        Args:
            text: Input text
            max_length: Maximum length per segment

        Returns:
            List of text segments
        """
        # Split by periods
        sentences = re.split(r'[.!?]+', text)
        segments = []
        current_segment = ""

        for sentence in sentences:
            sentence = sentence.strip()
            if not sentence:
                continue

            # If adding this sentence would exceed length, save current segment first
            if len(current_segment) + len(sentence) > max_length and current_segment:
                segments.append(current_segment.strip())
                current_segment = sentence + ". "
            else:
                current_segment += sentence + ". "

        # Add the last segment
        if current_segment.strip():
            segments.append(current_segment.strip())

        return segments

    def generate_kg_extraction_prompt(self, text: str) -> str:
        """
        Generate knowledge graph extraction prompt

        Args:
            text: Text to be extracted

        Returns:
            Formatted prompt
        """
        prompt = f"""
You are a dental medicine expert, especially skilled in periodontal disease and peri-implantitis.

### Instructions:
- Only extract **entities and relations** related to periodontal disease or peri-implantitis
- Entities must belong to one of the following categories:
{', '.join(self.entity_categories)}
- For each relation, identify:
  - Head entity and its category
  - Relation/verb
  - Tail entity and its category
- Ignore irrelevant or generic entities (like "patient", "doctor")
- Output strictly in **JSON triplet list** format:
[
  ["head_entity", "head_entity_type", "relation", "tail_entity", "tail_entity_type"],
  ...
]
- Do not include explanations, preambles, or additional text

### Text:
{text}

### Output:
"""
        return prompt

    def extract_entities_relations_with_llm(self, text_segment: str) -> List[List[str]]:
        """
        Extract entities and relations using LLM

        Args:
            text_segment: Text segment

        Returns:
            List of triplets, format: [head_entity, head_entity_type, relation, tail_entity, tail_entity_type]
        """
        prompt = self.generate_kg_extraction_prompt(text_segment)
        response = ollama.generate(model=self.model_name, prompt=prompt)
        result_text = response['response']
        result_text = extract_nonthinking_answer(result_text)
        print(f"LLM response: {result_text[:200]}...")

        try:
            # Try to parse JSON
            # Find JSON array part
            json_match = re.search(r'\[.*\]', result_text, re.DOTALL)
            if json_match:
                json_str = json_match.group()
                triplets = json.loads(json_str)

                # Validate format
                valid_triplets = []
                for triplet in triplets:
                    if isinstance(triplet, list) and len(triplet) == 5:
                        valid_triplets.append(triplet)

                return valid_triplets
            else:
                print(f"No valid JSON format found: {result_text}")
                return []

        except Exception as e:
            print(f"LLM extraction error: {e}")
            return []

    def process_pdf(self, pdf_path: str) -> Dict:
        """
        Complete PDF processing workflow

        Args:
            pdf_path: PDF file path

        Returns:
            Dictionary containing extraction results
        """
        print(f"Starting PDF processing: {pdf_path}")

        # 1. Extract text
        print("1. Extracting text from PDF...")
        raw_text = self.extract_text_from_pdf(pdf_path)
        if not raw_text:
            return {"error": "Unable to extract text from PDF"}

        # 2. Clean text
        print("2. Cleaning text...")
        cleaned_text = self.clean_text(raw_text)

        # 3. Segment text
        print("3. Segmenting text...")
        segments = self.segment_text(cleaned_text)
        print(f"Split into {len(segments)} segments")

        # 4. Extract entities and relations
        print("4. Extracting entities and relations using LLM...")
        all_triplets = []

        for i, segment in enumerate(segments):
            print(f"Processing segment {i + 1}/{len(segments)}...")
            triplets = self.extract_entities_relations_with_llm(segment)
            all_triplets.extend(triplets)

        # 5. Deduplicate and statistics
        unique_triplets = []
        seen = set()
        for triplet in all_triplets:
            triplet_tuple = tuple(triplet)
            if triplet_tuple not in seen:
                seen.add(triplet_tuple)
                unique_triplets.append(triplet)

        result = {
            "pdf_path": pdf_path,
            "total_segments": len(segments),
            "raw_triplets_count": len(all_triplets),
            "unique_triplets_count": len(unique_triplets),
            "triplets": unique_triplets,
            "segments_sample": segments[:2] if segments else []  # Save first two segments as sample
        }

        print(f"Extraction completed: {len(unique_triplets)} unique triplets")
        return result

    def save_results(self, result: Dict, output_path: str):
        """
        Save extraction results to JSON file

        Args:
            result: Extraction results
            output_path: Output file path
        """
        try:
            with open(output_path, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)
            print(f"Results saved to: {output_path}")
        except Exception as e:
            print(f"File saving error: {e}")


def main():
    """Example usage"""
    extractor = PDFKnowledgeExtractor(model_name="qwen3:8b")

    # Example PDF path - please modify according to actual situation
    pdf_path = r"YOUR PDF PATH"

    # Check if file exists
    import os
    if not os.path.exists(pdf_path):
        print(f"PDF file does not exist: {pdf_path}")
        print("Please modify pdf_path to actual PDF file path")
        return

    # Process PDF
    result = extractor.process_pdf(pdf_path)

    # Display result summary
    if "error" not in result:
        print("\n=== Extraction Result Summary ===")
        print(f"Processed document: {result['pdf_path']}")
        print(f"Total segments: {result['total_segments']}")
        print(f"Extracted triplets: {result['unique_triplets_count']}")

        # Display first few triplets
        if result['triplets']:
            print("\nFirst 5 triplet examples:")
            for i, triplet in enumerate(result['triplets'][:5]):
                print(f"{i + 1}. {triplet}")

        # Save results
        output_path = pdf_path.replace('.pdf', '_knowledge_extraction_result.json')
        extractor.save_results(result, output_path)
    else:
        print(f"Processing failed: {result['error']}")


if __name__ == "__main__":
    main()
