from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status
from analyzer.models import UploadedDocument, AnalysisResult
from analyzer.serializers import UploadedDocumentSerializer, AnalysisResultSerializer
from django.core.files.storage import default_storage
import time
from analyzer.task import process_uploaded_document
from django.db import transaction
from analyzer.utils import analyze_page_with_gemini_new, extract_pdf, extract_text_from_docx, find_most_relevant_regulation, generate_embedding
from pdf2image import pdfinfo_from_path

class DocumentAnalysisView(APIView):
    def get(self, request, document_id):
        try:
            # Check if the document exists
            document = UploadedDocument.objects.get(id=document_id)
            serializer = UploadedDocumentSerializer(document)
            print("Document found:", document)

            # Get the 'pages' query parameter
            pages_param = request.query_params.get('pages')
            if not pages_param:
                all_analyses = AnalysisResult.objects.filter(document=document)
                serializer = AnalysisResultSerializer(all_analyses, many=True)

                file_path = default_storage.path(document.file.name)

                num_pages = 0
                if document.file.name.endswith(".pdf"):
                    info = pdfinfo_from_path(file_path)
                    num_pages = int(info['Pages'])
                elif document.file.name.endswith(".docx"):
                    # todo: fix this
                    num_pages = 0
                else:
                    return Response({"message": f"Error processing document {document_id}: Unsupported file type."}, status=status.HTTP_400_BAD_REQUEST)
                
                analyzed_pages_count = all_analyses.count()

                if analyzed_pages_count < num_pages:
                    process_uploaded_document.delay(document_id)
                    return Response({
                        "message": f"Document {document_id} processing initiated for remaining pages.",
                        "data": serializer.data
                    }, status=status.HTTP_200_OK)

                return Response({ "data": serializer.data }, status=status.HTTP_200_OK)
            else:
                # Parse the pages parameter
                try:
                    requested_pages = list(map(int, pages_param.split(',')))
                    if len(requested_pages) > 5:
                        return Response({"message": "A maximum of 5 pages can be requested at a time"}, status=status.HTTP_400_BAD_REQUEST)
                except ValueError:
                    return Response({"message": "Invalid 'pages' parameter. Must be a comma-separated list of integers."}, status=status.HTTP_400_BAD_REQUEST)

                # Find already analyzed pages
                existing_analyses = AnalysisResult.objects.filter(document=document, page__in=requested_pages)
                analyzed_pages = {a.page for a in existing_analyses}
                pages_to_analyze = set(requested_pages) - analyzed_pages

                file_path = default_storage.path(document.file.name)

                new_analyses = []
                extracted_pages = []
                if pages_to_analyze:
                    # Extract pages based on file type
                    if document.file.name.endswith(".pdf"):
                        extracted_pages = extract_pdf(file_path, pages=list(pages_to_analyze))
                    elif document.file.name.endswith(".docx"):
                        extracted_pages = extract_text_from_docx(file_path)
                    else:
                        return Response({"message": f"Error processing document {document_id}: Unsupported file type."}, status=status.HTTP_400_BAD_REQUEST)
                
                with transaction.atomic():
                    for page_num, page_text in extracted_pages:
                        policy_embedding = generate_embedding(page_text)
                        relevant_regulations_data = find_most_relevant_regulation(policy_embedding)

                        for regulation in relevant_regulations_data:
                            regulation["similarity"] = float(regulation["similarity"])
                        
                        relevant_regulations = [regulation["text"] for regulation in relevant_regulations_data]

                        ai_analysis, ai_prompt = analyze_page_with_gemini_new(page_text, relevant_regulations)

                        analysis = AnalysisResult.objects.create(
                                document=document,
                                page=page_num,
                                text=page_text,
                                prompt=ai_prompt,
                                relevant_regulations=relevant_regulations_data,
                                ai_analysis=ai_analysis,
                        )

                        new_analyses.append(analysis)

                all_analyses = list(existing_analyses) + new_analyses
                serializer = AnalysisResultSerializer(all_analyses, many=True)
                return Response({ "data": serializer.data }, status=status.HTTP_200_OK)

        except UploadedDocument.DoesNotExist:
            return Response({"message": "Document not found"}, status=status.HTTP_404_NOT_FOUND)
        except Exception as e:
            return Response({"message": f"An error occurred: {str(e)}"}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

class DocumentsView(APIView):
    def get(self, request):
        documents = UploadedDocument.objects.all()
        serializer = UploadedDocumentSerializer(documents, many=True)
        return Response(serializer.data, status=status.HTTP_200_OK)
    
    def post(self, request): 
        print("starting extraction")

        if "file" not in request.FILES:
            return Response({"message": "No file uploaded"}, status=status.HTTP_400_BAD_REQUEST)


        file = request.FILES["file"]
        
        # Save the file to the storage backend
        file_path = default_storage.save(f"documents/{file.name}", file)

        # Create the UploadedDocument instance
        document = UploadedDocument.objects.create(file=file)

        # Trigger the Celery task
        process_uploaded_document.delay(document.id)

        return Response({ "message": "Document processing started", "document_id": document.id})