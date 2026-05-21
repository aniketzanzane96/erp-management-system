from django.urls import path
from . import views

urlpatterns = [
    path('', views.create_order, name='create_order'),
    path('get-warehouses/', views.get_product_warehouses, name='get_product_warehouses'),
]