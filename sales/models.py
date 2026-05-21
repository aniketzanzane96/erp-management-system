from django.db import models
from inventory.models import Product

class Order(models.Model):
    STATUS_CHOICES = (
        ('pending',   'Pending'),
        ('shipped',   'Shipped'),
        ('delivered', 'Delivered'),
    )

    full_name  = models.CharField(max_length=200)
    email      = models.EmailField()
    
    # ✅ Ab ye CharField nahi, Product se linked hai
    product    = models.ForeignKey(
        Product,
        on_delete=models.PROTECT,  # product delete nahi hoga agar order hai
        null=True, blank=True
    )
    
    quantity   = models.IntegerField(default=1)
    price      = models.DecimalField(max_digits=10, decimal_places=2)
    status     = models.CharField(max_length=20, choices=STATUS_CHOICES, default='pending')
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Order #{self.id} - {self.full_name}"