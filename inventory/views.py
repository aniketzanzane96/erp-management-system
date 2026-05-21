from django.shortcuts import render
from django.db.models import Sum
from .models import Product, Category, Brand, InventoryStocks, Warehouse, StockTransaction
from django.http import JsonResponse, HttpResponse
from django.shortcuts import redirect
from sales.models import Order  # pending orders count ke liye
import json
import csv
import io
import openpyxl


LOW_STOCK_THRESHOLD = 50


def inventory_view(request):
    category_id = request.GET.get('category')
    brand_id = request.GET.get('brand')
    stock_status = request.GET.get('stock')

    products = Product.objects.all().select_related('category', 'brand') \
        .annotate(total_stock=Sum('inventorystocks__quantity'))

    if category_id:
        products = products.filter(category_id=category_id)
    if brand_id:
        products = products.filter(brand_id=brand_id)
    if stock_status == 'low':
        products = products.filter(total_stock__lt=LOW_STOCK_THRESHOLD)
    elif stock_status == 'out':
        products = products.filter(total_stock__lte=0)

    low_stock_count = products.filter(total_stock__lt=LOW_STOCK_THRESHOLD).count()

    warehouses = Warehouse.objects.all()
    categories = Category.objects.all()
    brands = Brand.objects.all()

    # ✅ Real pending orders count
    pending_orders = Order.objects.filter(status='pending').count()

    context = {
        "products": products,
        "categories": categories,
        "brands": brands,
        "warehouses": warehouses,
        "low_stock_count": low_stock_count,
        "orders_count": pending_orders,  # ✅ ab real count hai
    }

    return render(request, "inventry.html", context)


def add_category(request):
    if request.method == "POST":
        try:
            name = request.POST.get("name")
            description = request.POST.get("description")
            if not name:
                return JsonResponse({"success": False, "error": "Name required"})
            category = Category.objects.create(name=name, description=description)
            return JsonResponse({"success": True, "id": category.id, "name": category.name})
        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)})
    return JsonResponse({"success": False})


def add_brand(request):
    if request.method == "POST":
        name = request.POST.get("name")
        logo = request.FILES.get("logo")
        if not name:
            return JsonResponse({"success": False, "error": "Name required"})
        brand = Brand.objects.create(name=name, logo=logo)
        return JsonResponse({"success": True, "id": brand.id, "name": brand.name})
    return JsonResponse({"success": False, "error": "Invalid request"})


def add_product(request):
    if request.method == "POST":
        try:
            name        = request.POST.get("name")
            sku         = request.POST.get("sku")
            category_id = request.POST.get("category")
            brand_id    = request.POST.get("brand")
            price       = request.POST.get("price")
            description = request.POST.get("description")
            image       = request.FILES.get("image")

            # ✅ Naye fields
            warehouse_id    = request.POST.get("warehouse")
            initial_stock   = int(request.POST.get("initial_stock") or 0)

            if not all([name, sku, category_id, brand_id, price]):
                return JsonResponse({"success": False, "error": "Missing required fields"})

            category = Category.objects.get(id=category_id)
            brand    = Brand.objects.get(id=brand_id)

            product = Product.objects.create(
                name=name, sku=sku,
                category=category, brand=brand,
                price=price, description=description,
                image=image
            )

            # ✅ InventoryStocks record banao
            if warehouse_id:
                warehouse = Warehouse.objects.get(id=warehouse_id)
                InventoryStocks.objects.create(
                    product=product,
                    warehouse=warehouse,
                    quantity=initial_stock
                )
                # ✅ StockTransaction bhi log karo
                if initial_stock > 0:
                    StockTransaction.objects.create(
                        product=product,
                        warehouse=warehouse,
                        transaction_type='IN',
                        quantity=initial_stock
                    )

            return JsonResponse({"success": True})

        except Exception as e:
            return JsonResponse({"success": False, "error": str(e)})

    return JsonResponse({"success": False, "error": "Invalid Request"})


# ✅ Warehouses ko JS ke liye JSON mein bhejo (dropdown refresh ke liye)
def get_warehouses(request):
    warehouses = list(Warehouse.objects.values('id', 'name'))
    return JsonResponse({"warehouses": warehouses})



def bulk_import(request):
    if request.method != 'POST':
        return JsonResponse({'success': False, 'error': 'Invalid request'})

    file = request.FILES.get('file')
    if not file:
        return JsonResponse({'success': False, 'error': 'No file uploaded'})

    filename = file.name.lower()

    # ── File parse karo ──
    rows = []

    try:
        if filename.endswith('.csv'):
            # CSV parse
            decoded = file.read().decode('utf-8-sig')  # BOM handle karo
            reader  = csv.DictReader(io.StringIO(decoded))
            for row in reader:
                # Keys strip karo (spaces remove)
                rows.append({k.strip().lower(): v.strip() for k, v in row.items()})

        elif filename.endswith('.xlsx') or filename.endswith('.xls'):
            # Excel parse
            wb   = openpyxl.load_workbook(file, data_only=True)
            ws   = wb.active
            headers = []
            for i, row in enumerate(ws.iter_rows(values_only=True)):
                if i == 0:
                    # Pehli row headers hain
                    headers = [str(h).strip().lower() if h else '' for h in row]
                else:
                    if not any(row):  # Empty row skip
                        continue
                    row_dict = {}
                    for j, val in enumerate(row):
                        if j < len(headers):
                            row_dict[headers[j]] = str(val).strip() if val is not None else ''
                    rows.append(row_dict)
        else:
            return JsonResponse({'success': False, 'error': 'Only CSV or Excel files allowed'})

    except Exception as e:
        return JsonResponse({'success': False, 'error': f'File parse error: {str(e)}'})

    # ── Required columns check ──
    required_cols = {'name', 'sku', 'category', 'brand', 'price', 'warehouse'}
    if rows:
        missing = required_cols - set(rows[0].keys())
        if missing:
            return JsonResponse({
                'success': False,
                'error'  : f'Missing columns: {", ".join(missing)}'
            })

    # ── Har row process karo ──
    success_count = 0
    failed_rows   = []

    for i, row in enumerate(rows, start=2):  # start=2 kyunki row 1 header hai
        name          = row.get('name', '').strip()
        sku           = row.get('sku', '').strip()
        category_name = row.get('category', '').strip()
        brand_name    = row.get('brand', '').strip()
        price_str     = row.get('price', '').strip()
        warehouse_name= row.get('warehouse', '').strip()
        initial_stock = row.get('initial_stock', '0').strip() or '0'
        description   = row.get('description', '').strip()

        # ── Validation ──
        if not name:
            failed_rows.append({'row': i, 'reason': 'Name is missing'})
            continue

        if not sku:
            failed_rows.append({'row': i, 'reason': f'SKU missing for "{name}"'})
            continue

        if not price_str:
            failed_rows.append({'row': i, 'reason': f'Price missing for "{name}"'})
            continue

        try:
            price = float(price_str)
            if price <= 0:
                raise ValueError
        except ValueError:
            failed_rows.append({'row': i, 'reason': f'Invalid price "{price_str}" for "{name}"'})
            continue

        try:
            stock_qty = int(float(initial_stock))
        except ValueError:
            stock_qty = 0

        if not warehouse_name:
            failed_rows.append({'row': i, 'reason': f'Warehouse missing for "{name}"'})
            continue

        # ── Warehouse dhundho ──
        warehouse = Warehouse.objects.filter(
            name__iexact=warehouse_name
        ).first()

        if not warehouse:
            failed_rows.append({
                'row'   : i,
                'reason': f'Warehouse "{warehouse_name}" not found — please create it first'
            })
            continue

        # ── Duplicate SKU check ──
        if Product.objects.filter(sku__iexact=sku).exists():
            failed_rows.append({'row': i, 'reason': f'SKU "{sku}" already exists'})
            continue

        # ── Category — auto-create if not found ──
        if not category_name:
            failed_rows.append({'row': i, 'reason': f'Category missing for "{name}"'})
            continue

        category, _ = Category.objects.get_or_create(
            name__iexact=category_name,
            defaults={'name': category_name}
        )

        # ── Brand — auto-create if not found ──
        if not brand_name:
            failed_rows.append({'row': i, 'reason': f'Brand missing for "{name}"'})
            continue

        brand, _ = Brand.objects.get_or_create(
            name__iexact=brand_name,
            defaults={'name': brand_name}
        )

        # ── Product create karo ──
        try:
            product = Product.objects.create(
                name        = name,
                sku         = sku,
                category    = category,
                brand       = brand,
                price       = price,
                description = description,
            )

            # ── InventoryStocks create karo ──
            InventoryStocks.objects.create(
                product   = product,
                warehouse = warehouse,
                quantity  = stock_qty,
            )

            # ── StockTransaction log karo ──
            if stock_qty > 0:
                StockTransaction.objects.create(
                    product          = product,
                    warehouse        = warehouse,
                    transaction_type = 'IN',
                    quantity         = stock_qty,
                )

            success_count += 1

        except Exception as e:
            failed_rows.append({'row': i, 'reason': f'Error creating "{name}": {str(e)}'})
            continue

    return JsonResponse({
        'success'      : True,
        'imported'     : success_count,
        'failed'       : len(failed_rows),
        'failed_rows'  : failed_rows,
    })