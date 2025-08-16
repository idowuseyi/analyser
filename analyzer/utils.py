
import json
import docx
import os
from pdf2image import convert_from_path, pdfinfo_from_path
from django.db import transaction
from sentence_transformers import SentenceTransformer
import numpy as np
from multiprocessing import cpu_count
import traceback
import google.generativeai as genai
import pytesseract
from analyzer.models import RegulationDocument, RegulationText

# OpenAI API Key
gemini_client  = genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
gemini_model = genai.GenerativeModel('gemini-1.5-flash') 
embedding_model = SentenceTransformer('all-MiniLM-L6-v2')

def extract_pdf(file_path, pages=None):
    try:
        info = pdfinfo_from_path(file_path)
        num_pages = int(info['Pages'])
        print(f"Total pages in PDF: {num_pages}")
        if pages is None:
            # If no specific pages are provided, process all pages in batches
            batch_size = 50  # Number of pages to process at a time
            extracted_texts = []

            for start_page in range(0, num_pages, batch_size):
                end_page = min(start_page + batch_size, num_pages)
                print(f"Processing pages {start_page + 1} to {end_page}")
                images = convert_from_path(
                    file_path,
                    first_page=start_page + 1,
                    last_page=end_page,
                    dpi=150,
                    fmt='jpeg',
                    thread_count=1
                )

                for i, img in enumerate(images):
                    page_num = start_page + i + 1
                    img_gray = img.convert('L')
                    text = pytesseract.image_to_string(img_gray, lang="eng", config="--psm 6")
                    print(f"Extracted text from page {page_num}")
                    extracted_texts.append((page_num, text))
            
            return extracted_texts
        else:
            extracted_texts = []
            for page_num in pages:
                images = convert_from_path(
                    file_path,
                    first_page=page_num,
                    last_page=page_num,
                    dpi=150,
                    fmt='jpeg',
                    thread_count=1
                )

                img = images[0]
                img_gray = img.convert('L')
                text = pytesseract.image_to_string(img_gray, lang="eng", config="--psm 6")
                print(f"Extracted text from page {page_num}")
                extracted_texts.append((page_num, text))
        
            return extracted_texts
        
    except Exception as e:
        print(f"Error during PDF extraction: {e}")
        print(traceback.format_exc())
        return []  

def extract_text_from_docx(docx_file):
    doc = docx.Document(docx_file)
    return [para.text for para in doc.paragraphs]

def generate_embedding(text):
    """Generates an embedding vector for a given text."""
    embeddings = embedding_model.encode(text)
    return np.array(embeddings)

def store_regulations_from_pdf(pdf_path):
    regulations_text = extract_pdf(pdf_path)

    if not regulations_text:
        print("No text extracted from the PDF.")
        return None

    with transaction.atomic():
        regulation_doc = RegulationDocument.objects.create(file=pdf_path)
        print(f"Regulation document created: {regulation_doc.id}")
        for i, text in enumerate(regulations_text):
            embedding = generate_embedding(text)
            print(f"Generated embedding for page: {i+1}...")
            # Convert the embedding to a list for storage
            RegulationText.objects.create(regulation=regulation_doc, text=text, embedding=embedding)
        

def find_most_relevant_regulation(policy_embedding, top_n=3):
    """Finds the most relevant regulatory section for a policy page using cosine similarity."""
    # Get all regulation texts for a given regulation document id
    regulation_texts = RegulationText.objects.filter(regulation_id=6)

    similarities = []
    # Calculate cosine similarity between the policy embedding and each regulation embedding
    for regulation in regulation_texts:
        reg_embedding = np.array(regulation.embedding)
        similarity = embedding_model.similarity(policy_embedding, reg_embedding)[0][0]
        similarities.append({ "text": regulation.text, "similarity": similarity })

    # Sort by similarity score (highest first)
    similarities.sort(key=lambda x: x["similarity"], reverse=True)

    return similarities[:top_n]

def analyze_page_with_gemini(page_text, regulations):
    """
    Analyze a page of policy text with the relevant regulations using Gemini.
    """
    # Prepare the prompt for the model
    prompt = f"""
    Analyze the following policy document page using the provided government regulations as additional context.
        
    Policy Document Page Content: 
    {page_text}

    Government Regulations: 
    """

    for i, regulation in enumerate(regulations):
        prompt += f"Regulation {i+1}: {regulation}\n"

    # prompt += """
    # Identify any inconsistencies or areas for improvement. Provide feedback on a page by page basis.
        
    # Output:
    # Analysis: [Analysis results]
    # Suggestions: [Suggestions for improvement]
    # """

    prompt += """
    Identify any inconsistencies or areas for improvement. Provide feedback on a page-by-page basis.
    
    Format the response strictly as a valid JSON object with the following keys:
    - "analysis": A detailed analysis of the policy page.
    - "suggestions": A list of suggested improvements or clarifications.
    - "compliance": An assessment of whether the policy aligns with the regulations (e.g., "Compliant", "Partially Compliant", "Non-Compliant").
    
    Ensure that the response is a valid JSON object with properly escaped characters.
    
    Example Output:
    ```json
    {
        "analysis": "[Analysis results]",
        "suggestions": [
            "Suggestion 1",
            "Suggestion 2"
        ],
        "compliance": "[Compliance status]"
    }
    ```
    """

    response = gemini_model.generate_content(prompt)

     
    json_string = extract_json_string(response.text)
    
    if json_string:
        try:
            json_response = json.loads(json_string)
        except json.JSONDecodeError:
            json_response = {
                "analysis": "Error processing JSON from AI output.",
                "suggestions": "Could not parse AI output as valid JSON.",
                "compliance": "Unknown",
                "text": response.text
            }
    else:
        json_response = {
            "analysis": "Error processing AI output.",
            "suggestions": "AI output did not match expected JSON format.",
            "compliance": "Unknown",
            "text": response.text
        }
    
    return json_response, prompt

def analyze_page_with_gemini_new(page_text, regulations):
    """
    Analyzes a page of policy text against relevant regulations using Gemini,
    following the specified structured output format.
    """
    # Prepare the prompt for the model
    prompt = f"""
    You are a regulatory compliance analysis engine. Your task is to compare the following input document page against a database of regulatory documents.

    Input Document Page Content:
    {page_text}

    Relevant Regulatory Documents:
    """

    for i, regulation in enumerate(regulations):
        prompt += f"Regulation {i+1}: {regulation}\n"

    prompt += """

    For the given input document page, perform the following steps:
    1. Document Segmentation: Analyze the document at multiple levels: lines, paragraphs, and the full text provided.
    2. Comparison Against Regulations: Identify all references and requirements from the provided relevant regulatory documents. For every segment (line, paragraph, full text), determine if it complies with these regulatory standards.
    3. Detection of Conflicts, Gaps, Omissions, and Needed Improvements: Compare each segment with the corresponding regulatory text(s) and highlight:
        - Conflicts: Where the content directly contradicts the regulation.
        - Gaps and Omissions: Missing information or requirements according to the regulation.
        - Improvements: Areas where the language or detail is insufficient.
    4. Structured, Actionable Output: Generate your results as a JSON array of bullet points. For each issue, include:
        - "issue_type": "[Conflict/Gap/Omission/Improvement]"
        - "location": "Sentence X in Paragraph Y" (or similar, specify the relevant segment)
        - "description": "Describe how this part of the document diverges from or is missing regulatory requirements..."
        - "suggestion": "Provide a precise recommendation on how to amend this text, referencing the related regulation where applicable."

    Example Structure:
    ```json
    [
        {
            "issue_type": "Conflict",
            "location": "Sentence 2 in Paragraph 1",
            "description": "The document states [incorrect information] which contradicts [specific part of Regulation X].",
            "suggestion": "Revise the sentence to align with [correct information] as stated in Regulation X."
        },
        {
            "issue_type": "Gap",
            "location": "Paragraph 3",
            "description": "This paragraph does not address the requirement for [missing element] as mandated by [specific part of Regulation Y].",
            "suggestion": "Add a sentence or section detailing [missing element] as required by Regulation Y."
        }
    ]
    ```

    Apply this process to the attached document page and provide a detailed compliance analysis in the specified JSON format.
    """

    response = gemini_model.generate_content(prompt)

    json_string = extract_json_string(response.text)

    if json_string:
        try:
            json_response = json.loads(json_string)
        except json.JSONDecodeError:
            json_response = {
                "error": "Error processing JSON from AI output.",
                "raw_output": response.text
            }
    else:
        json_response = {
            "error": "AI output did not match expected JSON format.",
            "raw_output": response.text
        }

    return json_response, prompt

def extract_json_string(input_string):
    """
    Removes the "```json\n" prefix and "\n```\n" suffix from a string to extract a valid JSON string.
    """
    if input_string.startswith("```json\n") and input_string.endswith("\n```\n"):
        return input_string[8:-5]  # Slice the string to remove the prefix and suffix
    else:
        return None