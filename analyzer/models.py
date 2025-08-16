from django.db import models
from pgvector.django import VectorField

class UploadedDocument(models.Model):
    file = models.FileField(upload_to='documents/')
    uploaded_at = models.DateTimeField(auto_now_add=True)

class RegulationDocument(models.Model):
    file = models.FileField(upload_to='regulations/')
    uploaded_at = models.DateTimeField(auto_now_add=True)

class RegulationText(models.Model):
    regulation = models.ForeignKey(RegulationDocument, on_delete=models.CASCADE)
    text = models.TextField()
    embedding = VectorField(dimensions=384)
    created_at = models.DateTimeField(auto_now_add=True)
    
    def __str__(self):
        return self.text[:100] 

class AnalysisResult(models.Model):
    document = models.ForeignKey(UploadedDocument, on_delete=models.CASCADE)
    page = models.IntegerField()
    text = models.TextField()
    prompt = models.TextField(blank=True, null=True)
    relevant_regulations = models.JSONField(blank=True, null=True)
    ai_analysis = models.JSONField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Analysis Result for {self.document.file.name}, Page {self.page}"
    class Meta:
        ordering = ['document', 'page']
