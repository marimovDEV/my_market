from django.core.management.base import BaseCommand
from debts.bot import run_bot

class Command(BaseCommand):
    help = 'Aiogram Telegram botini ishga tushiradi.'

    def handle(self, *args, **options):
        run_bot() 