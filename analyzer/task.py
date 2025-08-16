from celery import shared_task
from analyzer.utils import extract_pdf, extract_text_from_docx, generate_embedding, find_most_relevant_regulation, analyze_page_with_gemini
from analyzer.models import UploadedDocument, AnalysisResult
from django.core.files.storage import default_storage
    
@shared_task
def process_batch(document_id, batch_pages, batch_start):
    try:
        document = UploadedDocument.objects.get(id=document_id)

        for _, page in enumerate(batch_pages, start=batch_start + 1):
            page_num, policy_text = page
            # Check if the page has already been analyzed
            if AnalysisResult.objects.filter(document=document, page=page_num).exists():
                print(f"Page {page_num} already analyzed. Skipping.")
                continue
            # 35 page 50
            print(f"processing page: {page_num}")
            policy_embedding = generate_embedding(policy_text)
            relevant_regulations_data = find_most_relevant_regulation(policy_embedding)

            
            # Ensure similarity scores are converted to float
            for regulation in relevant_regulations_data:
                regulation["similarity"] = float(regulation["similarity"])  # Convert Tensor to float if necessary

  
            relevant_regulations = [regulation["text"] for regulation in relevant_regulations_data]
            ai_analysis, ai_prompt = analyze_page_with_gemini(policy_text, relevant_regulations)

            AnalysisResult.objects.create(
                document=document,
                page=page_num,
                text=policy_text,
                prompt=ai_prompt,
                relevant_regulations=relevant_regulations_data,
                ai_analysis=ai_analysis,
            )
        return f"Batch from {batch_start + 1} to {batch_start + len(batch_pages)} processed successfully."
    except Exception as e:
        return f"Error processing batch from {batch_start + 1}: {str(e)}"


@shared_task
def process_uploaded_document(document_id):
    print(f"document_id: {document_id}")

    try:
        document = UploadedDocument.objects.get(id=document_id)

        file_path = default_storage.path(document.file.name)
        if document.file.name.endswith(".pdf"):
            pages = extract_pdf(file_path)
        elif document.file.name.endswith(".docx"):
            pages = extract_text_from_docx(file_path)
        else:
            return f"Error processing document {document_id}: Unsupported file type."
        
        batch_size = 50
        pages_count = len(pages)
        print(f"Total pages to process: {pages_count}")

        for batch_start in range(0, pages_count, batch_size):
            batch_end = min(batch_start + batch_size, pages_count)
            batch_pages = pages[batch_start:batch_end]
            print(f"Processing batch {batch_start + 1} to {batch_end}")
            process_batch.apply_async(args=[document_id, batch_pages, batch_start]) # offload each batch to another task.
        return f"Document {document_id} processing initiated for all batches."
    except UploadedDocument.DoesNotExist:
        return f"Error processing document {document_id}: Document not found."
    except Exception as e:
        return f"Error processing document {document_id}: {str(e)}"
    