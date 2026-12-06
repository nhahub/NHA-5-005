"""Seed script: ensures default tenant/admin user exist and populates realistic EGP menus."""
import asyncio
import os
import shutil
import sys
from datetime import datetime

# Ensure app is importable
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import app.models  # Register all models and relationships
from sqlalchemy import select
from app.core.database import AsyncSessionLocal, Base, engine
from app.core.security import hash_password
from app.models.tenant import Tenant, User, UserRole
from app.models.restaurant import Restaurant, Location, AIConfig
from app.models.menu import Menu, MenuCategory, MenuItem, ModifierGroup, ModifierOption

SHAWARMA_MODIFIER_OPTIONS = [
    ("إضافة جبنة موتزاريلا", 20.0),
    ("إضافة شيدر صوص", 20.0),
    ("إضافة ثومية زيادة", 10.0),
    ("بدون ثومية", 0.0),
    ("بدون مخلل", 0.0),
    ("بدون بصل", 0.0),
    ("سبايسي حار", 0.0),
]

SHAWARMA_MENU_SPEC = [
    (
        "شاورما فراخ",
        "grill",
        1,
        [
            {
                "name": "صاروخ شاورما فراخ سوري بالثومية",
                "desc": "خبز صاج سوري محمص محشو شاورما فراخ متبلة وثومية ومخلل خيار",
                "price": 75.0,
                "station": "grill",
                "sizes": [],
                "allergens": ["gluten"],
                "mods": True,
            },
            {
                "name": "ساندوتش شاورما فراخ عربي تقطيع",
                "desc": "شاورما فراخ سوري مقطعة بالخبز الصاج مع بطاطس ومخلل وثومية",
                "price": 115.0,
                "station": "grill",
                "sizes": [{"size": "وسط (6 قطع)", "price": 115.0}, {"size": "كبير (10 قطع)", "price": 150.0}],
                "allergens": ["gluten"],
                "mods": True,
            },
            {
                "name": "وجبة فتة شاورما فراخ سوري",
                "desc": "أرز بسمتي مبهر مع شاورما فراخ وعيش محمص وصوص ثومية",
                "price": 130.0,
                "station": "grill",
                "sizes": [{"size": "وسط", "price": 130.0}, {"size": "كبير", "price": 165.0}],
                "allergens": ["gluten", "dairy"],
                "mods": True,
            },
            {
                "name": "بوكس شاورما فراخ عائلي",
                "desc": "4 صواريخ شاورما فراخ + 2 باكت بطاطس + ثومية ومخلل (يكفي 4 أفراد)",
                "price": 390.0,
                "station": "grill",
                "sizes": [],
                "allergens": ["gluten"],
                "mods": True,
            },
        ],
    ),
    (
        "شاورما لحم وميكس",
        "grill",
        2,
        [
            {
                "name": "صاروخ شاورما لحم سوري بالطحينة",
                "desc": "شرائح لحم بقري متبلة على الطريقة السورية مع بقدونس وبصل وطماطم وطحينة",
                "price": 90.0,
                "station": "grill",
                "sizes": [],
                "allergens": ["gluten", "sesame"],
                "mods": True,
            },
            {
                "name": "ساندوتش شاورما لحم عربي تقطيع",
                "desc": "تقطيع عربي شاورما لحم بالصاج مع بطاطس محمرة وصوص طحينة ومخلل",
                "price": 135.0,
                "station": "grill",
                "sizes": [{"size": "وسط (6 قطع)", "price": 135.0}, {"size": "كبير (10 قطع)", "price": 175.0}],
                "allergens": ["gluten", "sesame"],
                "mods": True,
            },
            {
                "name": "وجبة فتة شاورما لحم",
                "desc": "أرز بسمتي مع شاورما لحم وعيش محمص وطحينة وزبادي",
                "price": 155.0,
                "station": "grill",
                "sizes": [{"size": "وسط", "price": 155.0}, {"size": "كبير", "price": 195.0}],
                "allergens": ["gluten", "sesame", "dairy"],
                "mods": True,
            },
            {
                "name": "وجبة شاورما ميكس (فراخ ولحم)",
                "desc": "تشكيلة شاورما فراخ ولحم مع أرز بسمتي وثومية وطحينة ومخلل",
                "price": 150.0,
                "station": "grill",
                "sizes": [{"size": "وسط", "price": 150.0}, {"size": "كبير", "price": 190.0}],
                "allergens": ["gluten", "sesame"],
                "mods": True,
            },
        ],
    ),
    (
        "كريسبي ومشويات",
        "grill",
        3,
        [
            {
                "name": "ساندوتش زنجر فراخ كريسبي",
                "desc": "صدور دجاج مقرمشة مع خس وجبنة شيدر وصوص سبيشال",
                "price": 85.0,
                "station": "fryer",
                "sizes": [],
                "allergens": ["gluten", "dairy"],
                "mods": True,
            },
            {
                "name": "ساندوتش شيش طاووق مشوي",
                "desc": "مكعبات شيش طاووق مشوية على الفحم مع ثومية ومخلل",
                "price": 95.0,
                "station": "grill",
                "sizes": [],
                "allergens": ["gluten"],
                "mods": True,
            },
            {
                "name": "نصف فرخة مشوية على الفحم",
                "desc": "نصف دجاجة متبلة مشوية على الفحم تقدم مع أرز بسمتي وثومية وسلطة",
                "price": 185.0,
                "station": "grill",
                "sizes": [],
                "allergens": ["sesame"],
                "mods": False,
            },
            {
                "name": "ربع كفتة مشوية بالطحينة",
                "desc": "كفتة لحم بلدي مشوية على الفحم مع أرز وسلطة طحينة وعيش",
                "price": 145.0,
                "station": "grill",
                "sizes": [],
                "allergens": ["gluten", "sesame"],
                "mods": False,
            },
        ],
    ),
    (
        "المقبلات والبطاطس",
        "fryer",
        4,
        [
            {
                "name": "بطاطس محمرة سوري",
                "desc": "بطاطس مقرمشة ذهبية مع بهارات سوري وكاتشب",
                "price": 35.0,
                "station": "fryer",
                "sizes": [{"size": "وسط", "price": 35.0}, {"size": "كبير", "price": 55.0}],
                "allergens": [],
                "mods": False,
            },
            {
                "name": "بطاطس بالثومية والموتزاريلا",
                "desc": "بطاطس محمرة مغطاة بصوص الثومية والجبنة الموتزاريلا السايحة",
                "price": 65.0,
                "station": "fryer",
                "sizes": [],
                "allergens": ["dairy"],
                "mods": False,
            },
            {
                "name": "أصابع موتزاريلا مقلية (5 قطع)",
                "desc": "أصابع جبنة موتزاريلا مقرمشة تقدم مع صوص رانش",
                "price": 75.0,
                "station": "fryer",
                "sizes": [],
                "allergens": ["gluten", "dairy"],
                "mods": False,
            },
            {
                "name": "علبة ثومية سوري",
                "desc": "ثومية سوري كريمي محضرة يومياً",
                "price": 25.0,
                "station": "sushi",
                "sizes": [{"size": "وسط", "price": 25.0}, {"size": "كبير", "price": 40.0}],
                "allergens": [],
                "mods": False,
            },
            {
                "name": "حمص بالطحينة وزيت الزيتون",
                "desc": "حمص ناعم بالطحينة والليمون وزيت الزيتون البكر",
                "price": 45.0,
                "station": "sushi",
                "sizes": [],
                "allergens": ["sesame"],
                "mods": False,
            },
        ],
    ),
    (
        "المشروبات والعصائر",
        "bar",
        5,
        [
            {
                "name": "بيبسي كولا",
                "desc": "كانز بيبسي مثلج 330 مل",
                "price": 30.0,
                "station": "bar",
                "sizes": [],
                "allergens": [],
                "mods": False,
            },
            {
                "name": "سفن أب / ميرندا",
                "desc": "مشروب غازي بارد 330 مل",
                "price": 30.0,
                "station": "bar",
                "sizes": [],
                "allergens": [],
                "mods": False,
            },
            {
                "name": "عصير مانجو فريش",
                "desc": "عصير مانجو طبيعي 100%",
                "price": 55.0,
                "station": "bar",
                "sizes": [],
                "allergens": [],
                "mods": False,
            },
            {
                "name": "ليموناضة بالنعناع المثلج",
                "desc": "ليمون طازج مع أوراق النعناع",
                "price": 45.0,
                "station": "bar",
                "sizes": [],
                "allergens": [],
                "mods": False,
            },
            {
                "name": "مياه معدنية",
                "desc": "زجاجة مياه معدنية طبيعية",
                "price": 15.0,
                "station": "bar",
                "sizes": [],
                "allergens": [],
                "mods": False,
            },
        ],
    ),
    (
        "الحلويات الشرقية",
        "sushi",
        6,
        [
            {
                "name": "كنافة بالجبنة سوري ساخنة",
                "desc": "كنافة نابلسية ساخنة بالجبنة العكاوي والقطر والفستق",
                "price": 75.0,
                "station": "sushi",
                "sizes": [],
                "allergens": ["gluten", "dairy", "nuts"],
                "mods": False,
            },
            {
                "name": "بسبوسة بالقشطة والمكسرات",
                "desc": "بسبوسة سمن بلدي محشوة قشطة طازجة ولوز وبندق",
                "price": 65.0,
                "station": "sushi",
                "sizes": [],
                "allergens": ["gluten", "dairy", "nuts"],
                "mods": False,
            },
        ],
    ),
]


DEFAULT_SHAWARMA_AI_NOTES = {
    "صاروخ شاورما فراخ سوري بالثومية": "يكفي فرداً واحداً، يُلف في خبز صاج محمص طازج ويُقدم معه مخلل خيار سوري.",
    "ساندوتش شاورما فراخ عربي تقطيع": "وجبة مشبعة مقطعة قطع عربي، تقدم في علبة مع بطاطس محمرة وعلبة ثومية ومخلل.",
    "وجبة فتة شاورما فراخ سوري": "تُحضر بأرز بسمتي أصفر وعيش محمص وطبقة ثومية غنية، وتُقدم ساخنة.",
    "بوكس شاورما فراخ عائلي": "عرض التوفير العائلي يكفي ٤ أفراد، يشمل ٤ صواريخ شاورما و٢ بطاطس وثومية ومخلل مجاناً.",
    "صاروخ شاورما لحم سوري بالطحينة": "شاورما لحم بقري متبلة بخلطة دمشقية مع صوص طحينة وبقدونس وسماق.",
    "ساندوتش شاورما لحم عربي تقطيع": "مقطع جاهز للأكل مع بطاطس محمرة وصوص طحينة ومخلل سوري.",
    "وجبة فتة شاورما لحم": "أرز بسمتي مع شاورما لحم بلدي وصوص طحينة بالزبادي وخبز محمص.",
    "وجبة شاورما ميكس (فراخ ولحم)": "تجمع بين شاورما الفراخ واللحم في طبق واحد مع الأرز والثومية والطحينة.",
    "ساندوتش زنجر فراخ كريسبي": "مقرمش وحار قليلاً، يُحضر من صدور دجاج طازجة مع جبنة شيدر وخس.",
    "ساندوتش شيش طاووق مشوي": "خيار صحي مشوي على الفحم قليل الدهون ومناسب لمحبي الأكل الخفيف.",
    "نصف فرخة مشوية على الفحم": "تُشوى طازجة على الفحم خلال ١٥ دقيقة وتكفي فرداً إلى فردين مع الأرز والسلطة.",
    "ربع كفتة مشوية بالطحينة": "لحم بلدي صافي مشوي على الفحم مع أرز بسمتي وعيش وسلطة طحينة.",
    "بطاطس محمرة سوري": "تُقلى طازجة ومقرمشة مع رشة بهارات سوري خاصة.",
    "بطاطس بالثومية والموتزاريلا": "طبق جانبي غني بالجبنة السايحة والثومية، مثالي للمشاركة.",
    "أصابع موتزاريلا مقلية (5 قطع)": "تُقدم ساخنة ومقرمشة مع صوص رانش كريمي.",
    "علبة ثومية سوري": "ثومية سوري أصلية محضرة يومياً، متوفرة بحجم وسط وكبير.",
    "حمص بالطحينة وزيت الزيتون": "مقبلات نباتية صحية بزيت الزيتون البكر وخبز طازج.",
    "بيبسي كولا": "يُقدم مثلجاً بحجم ٣٣٠ مل.",
    "سفن أب / ميرندا": "مشروب غازي مثلج منعش ٣٣٠ مل، متوفر سفن أب أو ميرندا برتقال.",
    "عصير مانجو فريش": "مانجو طبيعي ١٠٠٪ بدون مواد حافظة، مشروب منعش ومفضل مع المشويات.",
    "ليموناضة بالنعناع المثلج": "عصير ليمون طازج مع أوراق النعناع الأخضر المثلج، منعش جداً للهضم.",
    "مياه معدنية": "زجاجة مياه معدنية باردة ٦٠٠ مل.",
    "كنافة بالجبنة سوري ساخنة": "تُخبز طازجة عند الطلب بالجبنة العكاوي والفستق الحلبي وتُقدم ساخنة.",
    "بسبوسة بالقشطة والمكسرات": "محضرة بالسمن البلدي ومحشوة بالقشطة الطازجة والمكسرات المحمصة.",
}


async def _backfill_missing_ai_notes(db):
    """Populate default ai_notes on existing seeded items that do not have a note yet."""
    res = await db.execute(select(MenuItem).where((MenuItem.ai_notes == None) | (MenuItem.ai_notes == "")))
    updated = 0
    for item in res.scalars().all():
        note = DEFAULT_SHAWARMA_AI_NOTES.get(item.name)
        if not note and item.description:
            note = f"يُحضر طازجاً عند الطلب: {item.description}"
        if note:
            item.ai_notes = note
            updated += 1
    if updated:
        await db.flush()


async def _seed_bella_napoli(db, tenant_id):
    """Ensure Bella Napoli Pizzeria demo venue exists without duplicating existing menus."""
    rest_res = await db.execute(select(Restaurant).where(Restaurant.slug == "bella-napoli-pizzeria"))
    existing = rest_res.scalar_one_or_none()
    if existing:
        if existing.default_delivery_fee is None:
            existing.default_delivery_fee = 25.0
        return

    rest = Restaurant(
        tenant_id=tenant_id,
        name="Bella Napoli Pizzeria",
        slug="bella-napoli-pizzeria",
        description="أصالة البيتزا الإيطالية والباستا الطازجة المخبوزة في الفرن الحجري على الحطب الإيطالي",
        cuisine_type="بيتزا وباستا إيطالية",
        currency="EGP",
        tax_rate=0.14,
        default_delivery_fee=25.0,
    )
    db.add(rest)
    await db.flush()

    db.add(
        Location(
            restaurant_id=rest.id,
            tenant_id=tenant_id,
            name="فرع المعادي - دجلة",
            address_line1="شارع 233، دجلة المعادي، القاهرة",
            city="القاهرة",
            state="القاهرة",
            zip_code="11728",
            phone="02-25198765",
        )
    )
    db.add(
        AIConfig(
            restaurant_id=rest.id,
            tenant_id=tenant_id,
            ai_name="المساعد الصوتي الذكي من فويس داين",
            voice_id="ar-SA-HamedNeural",
            greeting="أهلاً بكم في بيلا نابولي بيتزيريا! معكم المساعد الصوتي الذكي من فويس داين، تفضلوا بطلبكم.",
            upselling_enabled=True,
        )
    )

    menu = Menu(
        restaurant_id=rest.id,
        tenant_id=tenant_id,
        name="قائمة الطعام الرئيسية",
        is_active=True,
    )
    db.add(menu)
    await db.flush()

    cat = MenuCategory(
        menu_id=menu.id,
        tenant_id=tenant_id,
        name="بيتزا",
        station="grill",
        display_order=1,
    )
    db.add(cat)
    await db.flush()

    db.add(
        MenuItem(
            category_id=cat.id,
            tenant_id=tenant_id,
            name="بيتزا مارجريتا نابوليتان (Margherita)",
            base_price=165.0,
            station="grill",
            size_variants=[
                {"size": "وسط (28 سم)", "price": 165.0},
                {"size": "كبير (34 سم)", "price": 220.0},
            ],
            allergens=["gluten", "dairy"],
            is_available=True,
        )
    )


async def _seed_shawarma_abu_anas(db, tenant_id):
    """Ensure شاورما أبو أنس السوري and its realistic 24-item Syrian menu exist."""
    rest_res = await db.execute(select(Restaurant).where(Restaurant.slug == "restaurant-6dcf4f-5757"))
    existing = rest_res.scalar_one_or_none()
    if existing:
        if existing.default_delivery_fee is None:
            existing.default_delivery_fee = 25.0
        return

    rest = Restaurant(
        tenant_id=tenant_id,
        name="شاورما أبو أنس السوري",
        slug="restaurant-6dcf4f-5757",
        description="أشهى شاورما فراخ ولحم سوري ومشويات على الفحم ومقبلات وحلويات شرقية",
        cuisine_type="سوري ومشاوي",
        currency="EGP",
        tax_rate=0.14,
        default_delivery_fee=25.0,
    )
    db.add(rest)
    await db.flush()

    db.add(
        Location(
            restaurant_id=rest.id,
            tenant_id=tenant_id,
            name="Main Location",
            address_line1="شارع الجيش، المنصورة",
            city="Mansoura",
            state="Dakahlia",
            zip_code="35511",
            phone="050-9988776",
        )
    )
    db.add(
        AIConfig(
            restaurant_id=rest.id,
            tenant_id=tenant_id,
            ai_name="المساعد الصوتي الذكي من فويس داين",
            voice_id="ar-SA-HamedNeural",
            greeting="أهلاً بكم في شاورما أبو أنس السوري! معكم المساعد الصوتي الذكي من فويس داين، تفضلوا بطلبكم.",
            upselling_enabled=True,
        )
    )

    menu = Menu(
        restaurant_id=rest.id,
        tenant_id=tenant_id,
        name="قائمة شاورما أبو أنس السوري",
        description="Full menu for شاورما أبو أنس السوري",
        is_active=True,
    )
    db.add(menu)
    await db.flush()

    for cat_name, cat_station, cat_order, items in SHAWARMA_MENU_SPEC:
        cat = MenuCategory(
            menu_id=menu.id,
            tenant_id=tenant_id,
            name=cat_name,
            station=cat_station,
            display_order=cat_order,
        )
        db.add(cat)
        await db.flush()

        for idx, spec in enumerate(items, start=1):
            item = MenuItem(
                category_id=cat.id,
                tenant_id=tenant_id,
                name=spec["name"],
                description=spec["desc"],
                ai_notes=spec.get("ai_notes") or DEFAULT_SHAWARMA_AI_NOTES.get(spec["name"]),
                base_price=spec["price"],
                station=spec["station"],
                size_variants=spec["sizes"],
                allergens=spec["allergens"],
                display_order=idx,
                is_available=True,
                is_active=True,
            )
            db.add(item)
            await db.flush()

            if spec["mods"]:
                group = ModifierGroup(
                    menu_item_id=item.id,
                    tenant_id=tenant_id,
                    name="إضافات وتعديلات",
                    is_required=False,
                    min_selections=0,
                    max_selections=5,
                    display_order=1,
                )
                db.add(group)
                await db.flush()

                for opt_idx, (opt_name, opt_price) in enumerate(SHAWARMA_MODIFIER_OPTIONS, start=1):
                    db.add(
                        ModifierOption(
                            group_id=group.id,
                            tenant_id=tenant_id,
                            name=opt_name,
                            price_adjustment=opt_price,
                            is_available=True,
                            is_default=False,
                            display_order=opt_idx,
                        )
                    )


async def seed(reset: bool = False):
    """Seed the database with default tenant, owner user, and realistic EGP menu data."""
    db_file = os.path.join(os.path.dirname(os.path.abspath(__file__)), "restaurant_ai.db")

    if reset and os.path.exists(db_file):
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = f"{db_file}.backup_{ts}"
        shutil.copy2(db_file, backup_path)
        print(f"  Backed up existing DB to: {backup_path}")

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with AsyncSessionLocal() as db:
        tenant_res = await db.execute(select(Tenant).where(Tenant.slug == "demo-group"))
        tenant = tenant_res.scalar_one_or_none()
        if not tenant:
            tenant = Tenant(name="Demo Restaurant Group", slug="demo-group")
            db.add(tenant)
            await db.flush()

        user_res = await db.execute(select(User).where(User.email == "admin@burgpalace.com"))
        user = user_res.scalar_one_or_none()
        if not user:
            user = User(
                tenant_id=tenant.id,
                email="admin@burgpalace.com",
                hashed_password=hash_password("password123"),
                full_name="Restaurant Admin",
                role=UserRole.RESTAURANT_OWNER,
            )
            db.add(user)
            await db.flush()

        await _seed_bella_napoli(db, tenant.id)
        await _seed_shawarma_abu_anas(db, tenant.id)
        await _backfill_missing_ai_notes(db)
        await db.commit()


if __name__ == "__main__":
    do_reset = "--reset" in sys.argv
    asyncio.run(seed(reset=do_reset))
