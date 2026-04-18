import asyncio
from aiogram import Bot, Dispatcher, types, F
from aiogram.filters import Command, Filter, BaseFilter
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from django.conf import settings
from debts.models import Family, FamilyMember, Debt, AdminTelegram, PaidDebt
from asgiref.sync import sync_to_async
from datetime import datetime, date, time
from decimal import Decimal
import pytz

ADMIN_ID = 1212795522  # Sizning Telegram ID

# O'zbekiston vaqti uchun timezone
UZ_TZ = pytz.timezone('Asia/Tashkent')

class AdminFilter(Filter):
    async def __call__(self, message: Message) -> bool:
        return message.from_user.id == ADMIN_ID

@sync_to_async
def fetch_families():
    return list(Family.objects.all())

async def get_families_keyboard():
    families = await fetch_families()
    keyboard = []
    for family in families:
        keyboard.append([InlineKeyboardButton(text=family.name, callback_data=f"family_{family.id}")])
    keyboard.append([InlineKeyboardButton(text="➕ Oila qo'shish", callback_data="add_family")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

@sync_to_async
def fetch_members(family_id):
    return list(FamilyMember.objects.filter(family_id=family_id))

async def get_members_keyboard(family_id):
    members = await fetch_members(family_id)
    keyboard = []
    for member in members:
        keyboard.append([InlineKeyboardButton(text=member.name, callback_data=f"member_{member.id}")])
    keyboard.append([InlineKeyboardButton(text="➕ A'zo qo'shish", callback_data=f"add_member_{family_id}")])
    keyboard.append([InlineKeyboardButton(text="⬅️ Ortga", callback_data="back_families")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

@sync_to_async
def fetch_family_members(family):
    return list(family.members.all())

@sync_to_async
def fetch_member_debts(member):
    return list(member.debts.all())

async def get_debts_text(family):
    members = await fetch_family_members(family)
    text = f"<b>{family.name}</b> oilasi\n"
    total_qarz = 0
    total_tolov = 0
    for member in members:
        debts = await fetch_member_debts(member)
        member_debt = sum(d.amount for d in debts)
        text += f"{member.name}: {member_debt} so'm\n"
        for d in debts:
            dt = d.date
            if d.amount > 0:
                text += f"  🟢 {dt.strftime('%Y-%m-%d %H:%M')}: {d.amount} so'm\n"
                total_qarz += d.amount
            elif d.amount < 0:
                text += f"  🔵 {dt.strftime('%Y-%m-%d %H:%M')}: {-d.amount} so'm (qarzi to'langan)\n"
                total_tolov += -d.amount
    text += f"\n<b>Jami qarz:</b> {total_qarz} so'm\n"
    text += f"<b>Jami to'langan:</b> {total_tolov} so'm"
    return text, member_debt

@sync_to_async
def is_admin(user_id):
    return AdminTelegram.objects.filter(telegram_id=user_id).exists()

@sync_to_async
def get_family(family_id):
    return Family.objects.get(id=family_id)

@sync_to_async
def get_member(member_id):
    return FamilyMember.objects.get(id=member_id)

@sync_to_async
def create_debt(member, amount):
    return Debt.objects.create(member=member, amount=amount)

async def start_handler(message: Message):
    if not await is_admin(message.from_user.id):
        await message.answer("Sizga ruxsat yo'q.")
        return
    keyboard = await get_families_keyboard()
    await message.answer("Qaysi oilani ko'rmoqchisiz?", reply_markup=keyboard)

async def get_family_actions_keyboard(family):
    keyboard = [
        [InlineKeyboardButton(text="Qarz yozish", callback_data=f"adddebt_{family.id}")],
        [InlineKeyboardButton(text="Qarz to'lash", callback_data=f"paychoose_{family.id}")],
        [InlineKeyboardButton(text="📊 Tarix", callback_data=f"history_{family.id}")],
        [InlineKeyboardButton(text="⬅️ Ortga", callback_data="back_families")],
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

async def family_callback_handler(callback: CallbackQuery):
    family_id = int(callback.data.split('_')[1])
    family = await get_family(family_id)
    text, total = await get_debts_text(family)
    keyboard = await get_family_actions_keyboard(family)
    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")

@sync_to_async
def fetch_pay_members(family_id):
    members = FamilyMember.objects.filter(family_id=family_id)
    result = []
    for member in members:
        debts = member.debts.all()
        member_debt = sum(d.amount for d in debts)
        if member_debt > 0:
            result.append((member.id, member.name, member_debt))
    return result

async def get_pay_members_keyboard(family_id):
    members = await fetch_pay_members(family_id)
    keyboard = []
    for member_id, name, debt in members:
        keyboard.append([InlineKeyboardButton(text=f"{name} ({debt} so'm)", callback_data=f"paydebt_{member_id}")])
    keyboard.append([InlineKeyboardButton(text="⬅️ Ortga", callback_data=f"family_{family_id}")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

async def payfamily_callback_handler(callback: CallbackQuery):
    family_id = int(callback.data.split('_')[1])
    family = await get_family(family_id)
    members = await fetch_family_members(family)
    text = f"<b>{family.name}</b> oilasi qarzlari:\n"
    total = 0
    for member in members:
        debts = await fetch_member_debts(member)
        member_debt = sum(d.amount for d in debts)
        total += member_debt
        text += f"{member.name}: {member_debt} so'm\n"
    text += f"\n<b>Jami qarz:</b> {total} so'm\n"
    text += "\nQarz to'lash uchun: ism va miqdorni yozing. (masalan: matluba apka 20000)"
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Ortga", callback_data=f"family_{family_id}")]
        ]
    )
    # Sessionga family_id saqlaymiz
    debt_pay_session[callback.from_user.id] = family_id
    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")

# Ortga handlerlari
async def back_families_handler(callback: CallbackQuery):
    keyboard = await get_families_keyboard()
    await callback.message.edit_text("Qaysi oilani ko'rmoqchisiz?", reply_markup=keyboard)

async def back_members_handler(callback: CallbackQuery):
    family_id = int(callback.data.split('_')[2])
    keyboard = await get_members_keyboard(family_id)
    await callback.message.edit_text("Qaysi a'zoni tanlaysiz?", reply_markup=keyboard)

async def adddebt_callback_handler(callback: CallbackQuery):
    family_id = int(callback.data.split('_')[1])
    family = await get_family(family_id)
    keyboard = await get_members_keyboard(family_id)
    await callback.message.edit_text(
        f"Qaysi a'zoga qarz yozamiz?",
        reply_markup=keyboard
    )

# Session uchun oddiy dict (faqat admin uchun)
session = {}

@sync_to_async
def get_member_family_id(member_id):
    return FamilyMember.objects.get(id=member_id).family_id

async def member_callback_handler(callback: CallbackQuery):
    member_id = int(callback.data.split('_')[1])
    session[callback.from_user.id] = member_id
    member = await get_member(member_id)
    family_id = await get_member_family_id(member_id)
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Ortga", callback_data=f"adddebt_{family_id}")]
        ]
    )
    await callback.message.edit_text(
        f"Qancha qarz yozamiz?\n({member.name})\nMasalan: 50000\nQarz miqdorini kiriting:",
        reply_markup=keyboard
    )

async def debt_amount_handler(message: Message):
    if not await is_admin(message.from_user.id):
        return
    member_id = session.get(message.from_user.id)
    if not member_id:
        await message.answer("Avval a'zoni tanlang.")
        return
    try:
        amount = Decimal(str(message.text.replace(',', '.')))
    except Exception:
        await message.answer("Faqat son kiriting. Masalan: 50000")
        return
    member = await get_member(member_id)
    await create_debt(member, amount)
    del session[message.from_user.id]
    now = datetime.now(UZ_TZ).strftime('%Y-%m-%d %H:%M')
    await message.answer(f"✅ {member.name} ga {amount} so'm qarz yozildi!\nSana: {now}")
    keyboard = await get_families_keyboard()
    await message.answer("Qaysi oilani ko'rmoqchisiz?", reply_markup=keyboard)

# Oila qo'shish jarayonini boshlovchi handler
dialog_state = {}

async def add_family_callback_handler(callback: CallbackQuery):
    dialog_state[callback.from_user.id] = 'add_family'
    await callback.message.edit_text("Yangi oila nomini kiriting:")

async def add_family_name_handler(message: Message):
    if dialog_state.get(message.from_user.id) == 'add_family':
        name = message.text.strip()
        from asgiref.sync import sync_to_async
        @sync_to_async
        def create_family(name):
            return Family.objects.create(name=name)
        await create_family(name)
        del dialog_state[message.from_user.id]
        keyboard = await get_families_keyboard()
        await message.answer(f"Oila '{name}' qo'shildi!", reply_markup=keyboard)

# A'zo qo'shish jarayonini boshlovchi handler
async def add_member_callback_handler(callback: CallbackQuery):
    family_id = int(callback.data.split('_')[2])
    dialog_state[callback.from_user.id] = f'add_member_{family_id}'
    keyboard = await get_members_keyboard(family_id)
    await callback.message.edit_text("Yangi a'zo nomini kiriting:", reply_markup=keyboard)

async def add_member_name_handler(message: Message):
    state = dialog_state.get(message.from_user.id)
    if state and state.startswith('add_member_'):
        family_id = int(state.split('_')[2])
        name = message.text.strip()
        from asgiref.sync import sync_to_async
        @sync_to_async
        def create_member(family_id, name):
            family = Family.objects.get(id=family_id)
            return FamilyMember.objects.create(family=family, name=name)
        await create_member(family_id, name)
        del dialog_state[message.from_user.id]
        keyboard = await get_members_keyboard(family_id)
        await message.answer(f"A'zo '{name}' qo'shildi!", reply_markup=keyboard)

class AddMemberStateFilter(BaseFilter):
    async def __call__(self, message: Message) -> bool:
        state = dialog_state.get(message.from_user.id)
        return state is not None and state.startswith('add_member_')

class AddFamilyStateFilter(BaseFilter):
    async def __call__(self, message: Message) -> bool:
        return dialog_state.get(message.from_user.id) == 'add_family'

class DebtSessionFilter(BaseFilter):
    async def __call__(self, message: Message) -> bool:
        return session.get(message.from_user.id) is not None

# Qarzni FIFO bo'yicha to'lash
@sync_to_async
def pay_member_debt_fifo(member, amount):
    debts = Debt.objects.filter(member=member, amount__gt=0).order_by('date', 'id')
    left = Decimal(str(amount))
    for debt in debts:
        if left <= 0:
            break
        if debt.amount <= left:
            left -= debt.amount
            debt.amount = Decimal('0')
        else:
            debt.amount -= left
            left = Decimal('0')
        debt.save()
    if left > 0:
        Debt.objects.create(member=member, amount=-left)
    # PaidDebt ga ham yozamiz
    PaidDebt.objects.create(family=member.family, member=member, amount=amount)
    return amount

# Sessionlar
debt_pay_session = {}
debt_payall_session = {}

async def paydebt_callback_handler(callback: CallbackQuery):
    member_id = int(callback.data.split('_')[1])
    debt_pay_session[callback.from_user.id] = member_id
    member = await get_member(member_id)
    await callback.message.edit_text(f"{member.name} uchun qancha to'lash kerak? Masalan: 20000")

async def paydebt_amount_handler(message: Message):
    member_id = debt_pay_session.get(message.from_user.id)
    if not member_id:
        return
    try:
        amount = Decimal(str(message.text.replace(',', '.')))
    except Exception:
        await message.answer("Faqat son kiriting. Masalan: 20000")
        return
    member = await get_member(member_id)
    await pay_member_debt_fifo(member, amount)
    del debt_pay_session[message.from_user.id]
    now = datetime.now(UZ_TZ).strftime('%Y-%m-%d %H:%M')
    await message.answer(f"🔵 {member.name} uchun {amount} so'm qarz FIFO bo'yicha to'landi!\nSana: {now}")
    keyboard = await get_families_keyboard()
    await message.answer("Qaysi oilani ko'rmoqchisiz?", reply_markup=keyboard)

async def payall_callback_handler(callback: CallbackQuery):
    family_id = int(callback.data.split('_')[1])
    debt_payall_session[callback.from_user.id] = family_id
    await callback.message.edit_text("Obshiy qarzni to'lash uchun summa kiriting. Masalan: 100000")

@sync_to_async
def pay_family_debt_fifo(family, amount):
    members = FamilyMember.objects.filter(family=family)
    left = amount
    for member in members:
        debts = Debt.objects.filter(member=member, amount__gt=0).order_by('date', 'id')
        for debt in debts:
            if left <= 0:
                break
            if debt.amount <= left:
                left -= debt.amount
                debt.amount = 0
            else:
                debt.amount -= left
                left = 0
            debt.save()
        if left <= 0:
            break
    if left > 0:
        # Agar ortiqcha to'lov bo'lsa, oxirgi a'zoga minus yoziladi
        last_member = members.last()
        if last_member:
            Debt.objects.create(member=last_member, amount=-left)
    return amount

async def payall_amount_handler(message: Message):
    family_id = debt_payall_session.get(message.from_user.id)
    if not family_id:
        return
    try:
        amount = Decimal(str(message.text.replace(',', '.')))
    except Exception:
        await message.answer("Faqat son kiriting. Masalan: 100000")
        return
    family = await get_family(family_id)
    await pay_family_debt_fifo(family, amount)
    del debt_payall_session[message.from_user.id]
    now = datetime.now(UZ_TZ).strftime('%Y-%m-%d %H:%M')
    await message.answer(f"🔵 Obshiy {amount} so'm qarz FIFO bo'yicha to'landi!\nSana: {now}")
    keyboard = await get_families_keyboard()
    await message.answer("Qaysi oilani ko'rmoqchisiz?", reply_markup=keyboard)

@sync_to_async
def fetch_paid_debts(family):
    return list(PaidDebt.objects.filter(family=family).select_related('member').order_by('-date'))

async def history_callback_handler(callback: CallbackQuery):
    family_id = int(callback.data.split('_')[1])
    family = await get_family(family_id)
    members = await fetch_family_members(family)
    text = f"<b>{family.name}</b> oilasi TARIXI:\n"
    all_debts = []
    total_qarz = 0
    total_tolov = 0
    # Qarzlar va to'lovlar (Debt modelidan)
    for member in members:
        debts = await fetch_member_debts(member)
        for d in debts:
            dt = d.date
            if d.amount > 0:
                all_debts.append((dt, member.name, d.amount, '🟢 olgan'))
                total_qarz += d.amount
            elif d.amount < 0:
                all_debts.append((dt, member.name, -d.amount, '🔵 qarzi to\'langan'))
                total_tolov += -d.amount
    # PaidDebt modelidan ham to'lovlar
    paid_debts = await fetch_paid_debts(family)
    for pd in paid_debts:
        dt = pd.date
        if isinstance(dt, datetime):
            dt = dt.astimezone(UZ_TZ)
        who = pd.member.name if pd.member else 'Obshiy'
        all_debts.append((dt, who, pd.amount, '🟣 to\'lov (PaidDebt)'))
        total_tolov += pd.amount
    # Sana/soat bo'yicha sort
    def to_datetime(dt):
        if isinstance(dt, datetime):
            # Agar offset-aware bo'lsa, offsetni olib tashla
            if dt.tzinfo is not None and dt.utcoffset() is not None:
                return dt.replace(tzinfo=None)
            return dt
        elif isinstance(dt, date):
            return datetime.combine(dt, time.min)
        return dt
    all_debts.sort(key=lambda x: to_datetime(x[0]), reverse=True)
    for date, name, amount, typ in all_debts:
        if hasattr(date, 'strftime'):
            date_str = date.strftime('%Y-%m-%d %H:%M')
        else:
            date_str = str(date)
        text += f"{date_str} | {name} {typ}: {amount} so'm\n"
    text += f"\n<b>Jami qarz:</b> {total_qarz} so'm\n<b>Jami to'langan:</b> {total_tolov} so'm"
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Ortga", callback_data=f"family_{family_id}")]
        ]
    )
    await callback.message.edit_text(text, reply_markup=keyboard, parse_mode="HTML")

class PayAllSessionFilter(BaseFilter):
    async def __call__(self, message: Message) -> bool:
        return debt_payall_session.get(message.from_user.id) is not None

class PayDebtSessionFilter(BaseFilter):
    async def __call__(self, message: Message) -> bool:
        return debt_pay_session.get(message.from_user.id) is not None

# Qarz to'lash tugmasi bosilganda: a'zolar tugmalari chiqadi va sessionga family_id saqlanadi
debt_paychoose_session = {}

async def paychoose_callback_handler(callback: CallbackQuery):
    family_id = int(callback.data.split('_')[1])
    debt_paychoose_session[callback.from_user.id] = family_id
    keyboard = await get_paychoose_members_keyboard(family_id)
    await callback.message.edit_text("Qancha to'laysiz? Avval a'zoni tanlang yoki to'g'ridan-to'g'ri summa yozing:", reply_markup=keyboard)

# FIFO bo'yicha oiladagi barcha qarzlarni qoplash
def get_family_debts_fifo(family_id):
    debts = Debt.objects.filter(member__family_id=family_id, amount__gt=0).order_by('date', 'id')
    return debts

@sync_to_async
def pay_family_debts_fifo_amount(family_id, amount):
    debts = get_family_debts_fifo(family_id)
    left = Decimal(str(amount))
    for debt in debts:
        if left <= 0:
            break
        if debt.amount <= left:
            left -= debt.amount
            debt.amount = Decimal('0')
        else:
            debt.amount -= left
            left = Decimal('0')
        debt.save()
    if left > 0 and debts.exists() and debts.last() is not None:
        last_debt = debts.last()
        Debt.objects.create(member=last_debt.member, amount=-left)
    # PaidDebt ga obshiy to'lov sifatida yozamiz
    family = Family.objects.get(id=family_id)
    PaidDebt.objects.create(family=family, member=None, amount=amount)
    return amount

class PayChooseSessionFilter(BaseFilter):
    async def __call__(self, message: Message) -> bool:
        return debt_paychoose_session.get(message.from_user.id) is not None

async def paychoose_amount_handler(message: Message):
    family_id = debt_paychoose_session.get(message.from_user.id)
    if not family_id:
        return
    try:
        amount = Decimal(str(message.text.replace(',', '.')))
    except Exception:
        await message.answer("Faqat son kiriting. Masalan: 100000")
        return
    await pay_family_debts_fifo_amount(family_id, amount)
    del debt_paychoose_session[message.from_user.id]
    now = datetime.now(UZ_TZ).strftime('%Y-%m-%d %H:%M')
    await message.answer(f"🔵 Obshiy {amount} so'm qarz FIFO bo'yicha to'landi!\nSana: {now}")
    keyboard = await get_families_keyboard()
    await message.answer("Qaysi oilani ko'rmoqchisiz?", reply_markup=keyboard)

async def paydebtchoose_callback_handler(callback: CallbackQuery):
    member_id = int(callback.data.split('_')[1])
    debt_pay_session[callback.from_user.id] = member_id
    member = await get_member(member_id)
    family_id = await get_member_family_id(member_id)
    keyboard = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Ortga", callback_data=f"paychoose_{family_id}")]
        ]
    )
    await callback.message.edit_text(f"{member.name} uchun qancha to'laysiz? Masalan: 20000", reply_markup=keyboard)

@sync_to_async
def fetch_paychoose_members(family_id):
    members = FamilyMember.objects.filter(family_id=family_id)
    result = []
    for member in members:
        debts = member.debts.all()
        member_debt = sum(d.amount for d in debts)
        if member_debt > 0:
            result.append((member.id, member.name, member_debt))
    return result

async def get_paychoose_members_keyboard(family_id):
    members = await fetch_paychoose_members(family_id)
    keyboard = []
    if members:
        for member_id, name, debt in members:
            keyboard.append([InlineKeyboardButton(text=f"{name} ({debt} so'm)", callback_data=f"paydebtchoose_{member_id}")])
    else:
        keyboard.append([InlineKeyboardButton(text="Qarzdor yo'q", callback_data="no_debt")])
    keyboard.append([InlineKeyboardButton(text="⬅️ Ortga", callback_data=f"family_{family_id}")])
    return InlineKeyboardMarkup(inline_keyboard=keyboard)

def run_bot():
    bot = Bot(token=settings.TELEGRAM_BOT_TOKEN)
    dp = Dispatcher()
    dp.message.register(start_handler, Command("start"))
    dp.callback_query.register(family_callback_handler, F.data.startswith("family_"))
    dp.callback_query.register(paychoose_callback_handler, F.data.startswith("paychoose_"))
    dp.callback_query.register(paydebtchoose_callback_handler, F.data.startswith("paydebtchoose_"))
    dp.callback_query.register(paydebt_callback_handler, F.data.startswith("paydebt_"))
    dp.callback_query.register(payall_callback_handler, F.data.startswith("payall_"))
    dp.callback_query.register(history_callback_handler, F.data.startswith("history_"))
    dp.callback_query.register(adddebt_callback_handler, F.data.startswith("adddebt_"))
    dp.callback_query.register(member_callback_handler, F.data.startswith("member_"))
    dp.callback_query.register(add_family_callback_handler, F.data == "add_family")
    dp.callback_query.register(add_member_callback_handler, F.data.startswith("add_member_"))
    dp.callback_query.register(back_families_handler, F.data == "back_families")
    dp.callback_query.register(back_members_handler, F.data.startswith("back_members_"))
    dp.message.register(add_family_name_handler, AddFamilyStateFilter())
    dp.message.register(add_member_name_handler, AddMemberStateFilter())
    dp.message.register(debt_amount_handler, DebtSessionFilter())
    dp.message.register(paydebt_amount_handler, PayDebtSessionFilter())
    dp.message.register(payall_amount_handler, PayAllSessionFilter())
    dp.message.register(paychoose_amount_handler, PayChooseSessionFilter())
    asyncio.run(dp.start_polling(bot)) 