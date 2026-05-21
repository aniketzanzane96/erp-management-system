from django import forms
from .models import Order
from inventory.models import Product, InventoryStocks

class OrderForm(forms.ModelForm):

    # Product field override — sirf stock > 0 wale dikhao
    product = forms.ModelChoiceField(
        queryset=Product.objects.filter(
            inventorystocks__quantity__gt=0
        ).distinct(),
        empty_label="-- Select Product --",
        widget=forms.Select(attrs={
            'id': 'id_product',
            'onchange': 'fillPrice(this)'
        })
    )

    class Meta:
        model = Order
        fields = ['full_name', 'email', 'product', 'quantity', 'price', 'status']

        widgets = {
            'full_name': forms.TextInput(attrs={
                'class': 'w-full border rounded-lg px-4 py-2'
            }),
            'email': forms.EmailInput(attrs={
                'class': 'w-full border rounded-lg px-4 py-2'
            }),
            # ❌ 'product' yahan se hata diya — upar ModelChoiceField se handle ho raha hai
            'quantity': forms.NumberInput(attrs={
                'class': 'w-full border rounded-lg px-4 py-2'
            }),
            'price': forms.NumberInput(attrs={
                'class': 'w-full border rounded-lg px-4 py-2'
            }),
            'status': forms.Select(attrs={
                'class': 'w-full border rounded-lg px-4 py-2'
            }),
        }