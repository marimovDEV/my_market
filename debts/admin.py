from .models import Family, FamilyMember, Debt, AdminTelegram, PaidDebt
from django.contrib import admin

# Register your models here.
admin.site.register(Family)
admin.site.register(FamilyMember)
admin.site.register(Debt)
admin.site.register(AdminTelegram)

@admin.register(PaidDebt)
class PaidDebtAdmin(admin.ModelAdmin):
    list_display = ("family", "member", "amount", "date", "comment")
    list_filter = ("family", "member")
    search_fields = ("family__name", "member__name", "amount", "comment")
