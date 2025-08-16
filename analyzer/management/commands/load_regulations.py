from django.core.management.base import BaseCommand
from analyzer.utils import store_regulations_from_pdf

class Command(BaseCommand):
    help = "Load regulations from a PDF file"

    def add_arguments(self, parser):
        parser.add_argument("pdf_path", type=str, help="Path to the regulations PDF file")

    def handle(self, *args, **kwargs):
        pdf_path = kwargs["pdf_path"]
        store_regulations_from_pdf(pdf_path)
        self.stdout.write(self.style.SUCCESS("Successfully loaded regulations into database"))
