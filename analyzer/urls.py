from django.urls import path
from analyzer.views import DocumentsView, DocumentAnalysisView

urlpatterns = [
    path("documents/", DocumentsView.as_view()),
    path("documents/<int:document_id>/analysis/", DocumentAnalysisView.as_view()),
]
