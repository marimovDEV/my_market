from django.db import models

# Create your models here.

class Family(models.Model):
    name = models.CharField(max_length=100, unique=True)

    def __str__(self):
        return self.name

class FamilyMember(models.Model):
    family = models.ForeignKey(Family, on_delete=models.CASCADE, related_name='members')
    name = models.CharField(max_length=100)

    def __str__(self):
        return f"{self.name} ({self.family.name})"

class Debt(models.Model):
    member = models.ForeignKey(FamilyMember, on_delete=models.CASCADE, related_name='debts')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    date = models.DateField(auto_now_add=True)

    def __str__(self):
        return f"{self.member.name}: {self.amount} so'm ({self.date})"

class AdminTelegram(models.Model):
    telegram_id = models.BigIntegerField(unique=True)
    comment = models.CharField(max_length=100, blank=True)

    def __str__(self):
        return str(self.telegram_id)

class PaidDebt(models.Model):
    family = models.ForeignKey(Family, on_delete=models.CASCADE, related_name='paid_debts')
    member = models.ForeignKey(FamilyMember, on_delete=models.SET_NULL, null=True, blank=True, related_name='paid_debts')
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    date = models.DateTimeField(auto_now_add=True)
    comment = models.CharField(max_length=255, blank=True)

    def __str__(self):
        who = self.member.name if self.member else 'Obshiy'
        return f"{self.family.name} - {who}: {self.amount} so'm ({self.date})"
