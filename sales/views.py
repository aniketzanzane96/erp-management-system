from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Sum, F, Q
from django.db.models.functions import TruncMonth
from django.core.paginator import Paginator
from django.db import transaction
from django.http import JsonResponse

from .models import Order
from .forms import OrderForm
from inventory.models import InventoryStocks, StockTransaction, Product


def get_product_warehouses(request):
    product_id = request.GET.get('product_id')
    if not product_id:
        return JsonResponse({'warehouses': []})

    stocks = InventoryStocks.objects.filter(
        product_id=product_id,
        quantity__gt=0
    ).select_related('warehouse', 'product')

    data = [
        {
            'warehouse_id'  : s.warehouse.id,
            'warehouse_name': s.warehouse.name,
            'quantity'      : s.quantity,
            'price'         : str(s.product.price),
        }
        for s in stocks
    ]
    return JsonResponse({'warehouses': data})


def create_order(request):

    form = OrderForm()
    edit_id = request.POST.get('edit_id') if request.method == 'POST' else None

    # =========================
    # DELETE ORDER
    # =========================
    if request.method == 'POST' and 'delete_id' in request.POST:
        order = get_object_or_404(Order, id=request.POST.get('delete_id'))
        order.delete()
        messages.success(request, "Order deleted successfully!")
        return redirect('create_order')

    # =========================
    # UPDATE ORDER
    # =========================
    if request.method == 'POST' and edit_id:
        order = get_object_or_404(Order, id=edit_id)
        order.full_name = request.POST.get('full_name')
        order.email     = request.POST.get('email')
        order.quantity  = request.POST.get('quantity')
        order.price     = request.POST.get('price')
        order.status    = request.POST.get('status')
        order.save()
        messages.success(request, "Order updated successfully!")
        return redirect('create_order')

    # =========================
    # CREATE ORDER
    # =========================
    if request.method == 'POST' and not edit_id:
        form = OrderForm(request.POST)

        if form.is_valid():
            product      = form.cleaned_data['product']
            qty_ordered  = form.cleaned_data['quantity']
            warehouse_id = request.POST.get('warehouse_id')

            if not warehouse_id:
                messages.error(request, "Please select a warehouse!")
            else:
                try:
                    stock = InventoryStocks.objects.get(
                        product=product,
                        warehouse_id=warehouse_id
                    )
                    if qty_ordered > stock.quantity:
                        messages.error(
                            request,
                            f"Only {stock.quantity} units available in selected warehouse!"
                        )
                    else:
                        with transaction.atomic():
                            order = form.save()
                            stock.quantity -= qty_ordered
                            stock.save()
                            StockTransaction.objects.create(
                                product          = product,
                                warehouse        = stock.warehouse,
                                transaction_type = 'OUT',
                                quantity         = qty_ordered,
                            )
                        messages.success(request, "Order created & inventory updated!")
                        return redirect('create_order')

                except InventoryStocks.DoesNotExist:
                    messages.error(request, "Stock record not found for selected warehouse!")

        else:
            messages.error(request, f"Form errors: {form.errors}")

    # =========================
    # FETCH ORDERS
    # =========================
    orders = Order.objects.select_related('product').all().order_by('-created_at')

    query  = request.GET.get('q')
    status = request.GET.get('status')

    if query:
        orders = orders.filter(
            Q(full_name__icontains=query)     |
            Q(email__icontains=query)         |
            Q(product__name__icontains=query) |
            Q(status__icontains=query)
        )
    if status:
        orders = orders.filter(status=status)

    # =========================
    # DASHBOARD STATS
    # =========================
    total_customers = Order.objects.values('email').distinct().count()
    active_orders   = Order.objects.exclude(status='delivered').count()
    total_revenue   = Order.objects.aggregate(
        total=Sum(F('price') * F('quantity'))
    )['total'] or 0
    pending_returns = Order.objects.filter(status='pending').count()

    # =========================
    # MONTHLY SALES
    # =========================
    monthly_sales = (
        Order.objects
        .annotate(month=TruncMonth('created_at'))
        .values('month')
        .annotate(total=Sum(F('price') * F('quantity')))
        .order_by('month')
    )

    max_value = max([m['total'] or 0 for m in monthly_sales], default=1)
    for m in monthly_sales:
        total = m['total'] or 0
        m['percent'] = ((total / max_value) * 100) if max_value else 0

    # =========================
    # PAGINATION
    # =========================
    paginator   = Paginator(orders, 5)
    page_number = request.GET.get('page')
    orders      = paginator.get_page(page_number)

    context = {
        'form'           : form,
        'orders'         : orders,
        'monthly_sales'  : monthly_sales,
        'total_customers': total_customers,
        'active_orders'  : active_orders,
        'total_revenue'  : total_revenue,
        'pending_returns': pending_returns,
    }

    # ✅ Ye hamesha execute hoga — GET aur failed POST dono ke liye
    return render(request, 'sales.html', context)