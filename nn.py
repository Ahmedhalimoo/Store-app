import tkinter as tk
from tkinter import ttk, messagebox, filedialog
import sqlite3
import os
from datetime import datetime, timedelta
from PIL import Image, ImageTk, ImageDraw, ImageFont
import json
import subprocess
import tempfile
import platform
import arabic_reshaper
from bidi.algorithm import get_display
import random
import string
import threading
import time

# ============================================================
# Database
# ============================================================
DB_PATH = "computer_store.db"
SETTINGS_FILE = "settings.json"

class Database:
    def __init__(self):
        self.conn = sqlite3.connect(DB_PATH)
        self.cursor = self.conn.cursor()
        self.create_tables()

    def create_tables(self):
        # Products table with cost_price, return_period, status, image
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS products (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT,
                cost_price REAL DEFAULT 0,
                price REAL NOT NULL,
                quantity INTEGER DEFAULT 0,
                barcode TEXT UNIQUE,
                description TEXT,
                return_period INTEGER DEFAULT 14,
                profit_margin REAL DEFAULT 0,
                status TEXT DEFAULT 'new',
                image_path TEXT,
                min_stock_alert INTEGER DEFAULT 5
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS customers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT,
                email TEXT,
                address TEXT,
                total_spent REAL DEFAULT 0,
                total_orders INTEGER DEFAULT 0,
                stars INTEGER DEFAULT 0,
                created_at TEXT
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS sales (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                invoice_number TEXT UNIQUE,
                customer_id INTEGER,
                total_amount REAL,
                discount_percent REAL DEFAULT 0,
                discount_amount REAL DEFAULT 0,
                tax_percent REAL DEFAULT 14,
                tax_amount REAL DEFAULT 0,
                final_amount REAL,
                payment_method TEXT,
                customer_name TEXT,
                customer_phone TEXT,
                visa_last4 TEXT,
                date TEXT,
                time TEXT,
                return_status TEXT DEFAULT 'active',
                shift_id INTEGER,
                FOREIGN KEY (customer_id) REFERENCES customers(id),
                FOREIGN KEY (shift_id) REFERENCES shifts(id)
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS sale_items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sale_id INTEGER,
                product_id INTEGER,
                product_name TEXT,
                quantity INTEGER,
                unit_price REAL,
                total_price REAL,
                return_qty INTEGER DEFAULT 0,
                FOREIGN KEY (sale_id) REFERENCES sales(id)
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                type TEXT,
                amount REAL,
                description TEXT,
                date TEXT,
                time TEXT,
                color TEXT DEFAULT 'normal',
                shift_id INTEGER,
                FOREIGN KEY (shift_id) REFERENCES shifts(id)
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                password TEXT NOT NULL,
                full_name TEXT,
                role TEXT DEFAULT 'user',
                is_active INTEGER DEFAULT 1,
                created_at TEXT,
                permissions TEXT DEFAULT '{}',
                screens TEXT DEFAULT '[]'
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS returns (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                return_number TEXT UNIQUE,
                sale_id INTEGER,
                product_id INTEGER,
                product_name TEXT,
                quantity INTEGER,
                unit_price REAL,
                total_refund REAL,
                return_type TEXT DEFAULT 'partial',
                reason TEXT,
                date TEXT,
                time TEXT,
                user_id INTEGER,
                FOREIGN KEY (sale_id) REFERENCES sales(id),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS shifts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                user_name TEXT,
                start_time TEXT,
                end_time TEXT,
                status TEXT DEFAULT 'open',
                opening_balance REAL DEFAULT 0,
                closing_balance REAL DEFAULT 0,
                expected_balance REAL DEFAULT 0,
                difference REAL DEFAULT 0,
                total_sales REAL DEFAULT 0,
                total_returns REAL DEFAULT 0,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS shift_denominations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                shift_id INTEGER,
                denomination REAL,
                count INTEGER,
                total REAL,
                FOREIGN KEY (shift_id) REFERENCES shifts(id)
            )
        """)
        self.cursor.execute("""
            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_id INTEGER,
                old_quantity INTEGER,
                new_quantity INTEGER,
                difference INTEGER,
                date TEXT,
                time TEXT,
                user_id INTEGER,
                notes TEXT,
                FOREIGN KEY (product_id) REFERENCES products(id),
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)
        self.conn.commit()
        self.create_default_admin()

    def create_default_admin(self):
        admin = self.fetchone("SELECT id FROM users WHERE username = ?", ("admin",))
        if not admin:
            self.execute("""
                INSERT INTO users (username, password, full_name, role, is_active, created_at, permissions, screens)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, ("admin", "admin123", "Administrator", "admin", 1, 
                   datetime.now().strftime("%Y-%m-%d %H:%M"),
                   '{"all": true}',
                   '["sales", "products", "customers", "reports", "transactions", "settings", "returns", "inventory", "shifts"]'))

    def execute(self, query, params=()):
        self.cursor.execute(query, params)
        self.conn.commit()
        return self.cursor

    def fetchall(self, query, params=()):
        self.cursor.execute(query, params)
        return self.cursor.fetchall()

    def fetchone(self, query, params=()):
        self.cursor.execute(query, params)
        return self.cursor.fetchone()

# ============================================================
# Translation System
# ============================================================
class TranslationManager:
    def __init__(self):
        self.current_lang = "ar"
        self.translations = {
            "ar": {
                "store_name": "مركز المهندس",
                "login": "تسجيل الدخول",
                "username": "اسم المستخدم",
                "password": "كلمة المرور",
                "remember_me": "تذكرني",
                "sales": "صفحة البيع",
                "products": "المنتجات",
                "customers": "العملاء",
                "reports": "التقارير",
                "transactions": "المعاملات",
                "returns": "المرتجعات",
                "settings": "الإعدادات",
                "inventory": "الجرد",
                "shifts": "الورديات",
                "logout": "تسجيل الخروج",
                "search": "بحث",
                "add": "إضافة",
                "save": "حفظ",
                "delete": "حذف",
                "edit": "تعديل",
                "print": "طباعة",
                "export_pdf": "حفظ كـ PDF",
                "export_excel": "حفظ كـ Excel",
                "cancel": "إلغاء",
                "confirm": "تأكيد",
                "close": "إغلاق",
                "total": "الإجمالي",
                "subtotal": "الإجمالي الفرعي",
                "tax": "الضريبة",
                "discount": "الخصم",
                "final_amount": "الصافي",
                "payment_method": "طريقة الدفع",
                "cash": "نقدي",
                "visa": "فيزا",
                "bank_transfer": "تحويل بنكي",
                "vodafone_cash": "فودافون كاش",
                "customer": "العميل",
                "product": "المنتج",
                "quantity": "الكمية",
                "price": "السعر",
                "barcode": "الباركود",
                "category": "الفئة",
                "stock": "المخزن",
                "cost_price": "سعر الشراء",
                "profit_margin": "هامش الربح",
                "profit_amount": "صافي الربح",
                "return_period": "فترة الإرجاع",
                "status": "الحالة",
                "new": "جديد",
                "returned": "مرتجع",
                "demo": "demo",
                "date": "التاريخ",
                "time": "الوقت",
                "actions": "الإجراءات",
                "add_to_cart": "أضف للسلة",
                "remove": "إزالة",
                "clear_cart": "إفراغ السلة",
                "complete_sale": "اتمام عملية البيع",
                "sale_completed": "تمت عملية البيع بنجاح",
                "invoice": "فاتورة",
                "return": "مرتجع",
                "return_reason": "سبب الإرجاع",
                "return_type": "نوع الإرجاع",
                "partial_return": "إرجاع جزئي",
                "full_return": "إرجاع كلي",
                "process_return": "تنفيذ الإرجاع",
                "return_processed": "تم تنفيذ الإرجاع",
                "elgible_for_return": "مؤهل للإرجاع",
                "not_elgible": "غير مؤهل للإرجاع",
                "days_remaining": "يوم متبقي",
                "shift_open": "فتح وردية",
                "shift_close": "إغلاق وردية",
                "shift_opened": "تم فتح الوردية",
                "shift_closed": "تم إغلاق الوردية",
                "check_balance": "Check Balance",
                "expected": "المتوقع",
                "actual": "الفعلي",
                "difference": "الفرق",
                "shortage": "عجز",
                "surplus": "زيادة",
                "denomination": "الفئة",
                "count": "العدد",
                "inventory_page": "صفحة الجرد",
                "inventory_date": "تاريخ الجرد",
                "inventory_user": "مسؤول الجرد",
                "inventory_notes": "ملاحظات الجرد",
                "signature": "التوقيع",
                "total_products": "إجمالي المنتجات",
                "low_stock_alert": "تنبيه النقص",
                "min_stock": "الحد الأدنى",
                "change_password": "تغيير كلمة المرور",
                "current_password": "كلمة المرور الحالية",
                "new_password": "كلمة المرور الجديدة",
                "confirm_password": "تأكيد كلمة المرور",
                "password_changed": "تم تغيير كلمة المرور",
                "password_mismatch": "كلمات المرور غير متطابقة",
                "wrong_password": "كلمة المرور غير صحيحة",
                "language": "اللغة",
                "arabic": "العربية",
                "english": "الإنجليزية",
                "theme": "السمة",
                "clock_style": "شكل الساعة",
                "analog": "تناظرية",
                "digital": "رقمية",
                "background_image": "صورة الخلفية",
                "window_opacity": "شفافية النافذة",
                "receipt_settings": "إعدادات الإيصال",
                "watermark": "العلامة المائية",
                "watermark_opacity": "شفافية العلامة المائية",
                "users_management": "إدارة المستخدمين",
                "role": "الدور",
                "admin": "مدير",
                "user": "مستخدم",
                "active": "نشط",
                "inactive": "معطل",
                "screens_access": "الشاشات المسموح بها",
                "product_image": "صورة المنتج",
                "choose_image": "اختر صورة",
                "product_status": "حالة المنتج",
                "demo_status": "حالة Demo",
                "convert_status": "تحويل الحالة",
                "from": "من",
                "to": "إلى",
                "period": "الفترة",
                "from_date": "من تاريخ",
                "to_date": "إلى تاريخ",
                "search_invoice": "البحث عن فاتورة",
                "invoice_number": "رقم الفاتورة",
                "return_number": "رقم المرتجع",
                "sale_date": "تاريخ البيع",
                "return_date": "تاريخ الإرجاع",
                "returned_by": "نفذ الإرجاع",
                "available_qty": "الكمية المتاحة",
                "returned_qty": "الكمية المرتجعة",
                "alert": "تنبيه",
                "shift_alert": "تنبيه وردية",
                "user_closed_shift": "قام المستخدم بإغلاق الوردية",
                "with_shortage": "بعجز",
                "with_surplus": "بزيادة",
                "view_details": "عرض التفاصيل",
                "product_code": "كود المنتج",
                "product_name": "اسم المنتج",
                "total_available": "إجمالي العدد المتاح",
                "comments": "ملاحظات",
                "inventory_officer": "مسؤول الجرد",
                "inventory_total": "إجمالي الجرد",
                "low_stock_products": "منتجات قاربت على النفاد",
                "stock_alert_threshold": "حد تنبيه المخزون",
                "item": "صنف",
                "items": "أصناف",
                "qty": "الكمية",
                "unit_price": "سعر الوحدة",
                "total_price": "الإجمالي",
                "add_product": "إضافة منتج",
                "edit_product": "تعديل منتج",
                "delete_product": "حذف منتج",
                "product_added": "تم إضافة المنتج",
                "product_updated": "تم تحديث المنتج",
                "product_deleted": "تم حذف المنتج",
                "confirm_delete": "هل تريد الحذف؟",
                "yes": "نعم",
                "no": "لا",
                "close_program": "إغلاق البرنامج",
                "restart_required": "إعادة تشغيل البرنامج مطلوبة",
                "settings_saved": "تم حفظ الإعدادات",
                "error": "خطأ",
                "warning": "تنبيه",
                "success": "تم بنجاح",
                "info": "معلومات",
                "print_receipt": "طباعة الإيصال",
                "save_receipt": "حفظ الإيصال",
                "receipt_preview": "معاينة الإيصال",
                "printer": "الطابعة",
                "default_printer": "الطابعة الافتراضية",
                "receipt_width": "عرض الإيصال",
                "receipt_height": "ارتفاع الإيصال",
                "show_logo": "إظهار اللوجو",
                "custom_text": "نص مخصص",
                "return_policy": "سياسة الإرجاع",
                "thanks": "شكراً لزيارتكم",
                "welcome": "أهلاً بك",
                "goodbye": "مع السلامة",
                "system_title": "نظام إدارة محل مستلزمات الكمبيوتر",
                "computer_store": "محل مستلزمات الكمبيوتر",
                "engineer_center": "مركز المهندس",
            },
            "en": {
                "store_name": "Engineer Center",
                "login": "Login",
                "username": "Username",
                "password": "Password",
                "remember_me": "Remember Me",
                "sales": "Sales",
                "products": "Products",
                "customers": "Customers",
                "reports": "Reports",
                "transactions": "Transactions",
                "returns": "Returns",
                "settings": "Settings",
                "inventory": "Inventory",
                "shifts": "Shifts",
                "logout": "Logout",
                "search": "Search",
                "add": "Add",
                "save": "Save",
                "delete": "Delete",
                "edit": "Edit",
                "print": "Print",
                "export_pdf": "Save as PDF",
                "export_excel": "Save as Excel",
                "cancel": "Cancel",
                "confirm": "Confirm",
                "close": "Close",
                "total": "Total",
                "subtotal": "Subtotal",
                "tax": "Tax",
                "discount": "Discount",
                "final_amount": "Final Amount",
                "payment_method": "Payment Method",
                "cash": "Cash",
                "visa": "Visa",
                "bank_transfer": "Bank Transfer",
                "vodafone_cash": "Vodafone Cash",
                "customer": "Customer",
                "product": "Product",
                "quantity": "Quantity",
                "price": "Price",
                "barcode": "Barcode",
                "category": "Category",
                "stock": "Stock",
                "cost_price": "Cost Price",
                "profit_margin": "Profit Margin",
                "profit_amount": "Net Profit",
                "return_period": "Return Period",
                "status": "Status",
                "new": "New",
                "returned": "Returned",
                "demo": "Demo",
                "date": "Date",
                "time": "Time",
                "actions": "Actions",
                "add_to_cart": "Add to Cart",
                "remove": "Remove",
                "clear_cart": "Clear Cart",
                "complete_sale": "Complete Sale",
                "sale_completed": "Sale Completed Successfully",
                "invoice": "Invoice",
                "return": "Return",
                "return_reason": "Return Reason",
                "return_type": "Return Type",
                "partial_return": "Partial Return",
                "full_return": "Full Return",
                "process_return": "Process Return",
                "return_processed": "Return Processed",
                "elgible_for_return": "Eligible for Return",
                "not_elgible": "Not Eligible",
                "days_remaining": "Days Remaining",
                "shift_open": "Open Shift",
                "shift_close": "Close Shift",
                "shift_opened": "Shift Opened",
                "shift_closed": "Shift Closed",
                "check_balance": "Check Balance",
                "expected": "Expected",
                "actual": "Actual",
                "difference": "Difference",
                "shortage": "Shortage",
                "surplus": "Surplus",
                "denomination": "Denomination",
                "count": "Count",
                "inventory_page": "Inventory Page",
                "inventory_date": "Inventory Date",
                "inventory_user": "Inventory Officer",
                "inventory_notes": "Inventory Notes",
                "signature": "Signature",
                "total_products": "Total Products",
                "low_stock_alert": "Low Stock Alert",
                "min_stock": "Min Stock",
                "change_password": "Change Password",
                "current_password": "Current Password",
                "new_password": "New Password",
                "confirm_password": "Confirm Password",
                "password_changed": "Password Changed",
                "password_mismatch": "Passwords do not match",
                "wrong_password": "Wrong password",
                "language": "Language",
                "arabic": "Arabic",
                "english": "English",
                "theme": "Theme",
                "clock_style": "Clock Style",
                "analog": "Analog",
                "digital": "Digital",
                "background_image": "Background Image",
                "window_opacity": "Window Opacity",
                "receipt_settings": "Receipt Settings",
                "watermark": "Watermark",
                "watermark_opacity": "Watermark Opacity",
                "users_management": "Users Management",
                "role": "Role",
                "admin": "Admin",
                "user": "User",
                "active": "Active",
                "inactive": "Inactive",
                "screens_access": "Allowed Screens",
                "product_image": "Product Image",
                "choose_image": "Choose Image",
                "product_status": "Product Status",
                "demo_status": "Demo Status",
                "convert_status": "Convert Status",
                "from": "From",
                "to": "To",
                "period": "Period",
                "from_date": "From Date",
                "to_date": "To Date",
                "search_invoice": "Search Invoice",
                "invoice_number": "Invoice Number",
                "return_number": "Return Number",
                "sale_date": "Sale Date",
                "return_date": "Return Date",
                "returned_by": "Returned By",
                "available_qty": "Available Quantity",
                "returned_qty": "Returned Quantity",
                "alert": "Alert",
                "shift_alert": "Shift Alert",
                "user_closed_shift": "User closed shift",
                "with_shortage": "with shortage",
                "with_surplus": "with surplus",
                "view_details": "View Details",
                "product_code": "Product Code",
                "product_name": "Product Name",
                "total_available": "Total Available",
                "comments": "Comments",
                "inventory_officer": "Inventory Officer",
                "inventory_total": "Inventory Total",
                "low_stock_products": "Low Stock Products",
                "stock_alert_threshold": "Stock Alert Threshold",
                "item": "Item",
                "items": "Items",
                "qty": "Qty",
                "unit_price": "Unit Price",
                "total_price": "Total Price",
                "add_product": "Add Product",
                "edit_product": "Edit Product",
                "delete_product": "Delete Product",
                "product_added": "Product Added",
                "product_updated": "Product Updated",
                "product_deleted": "Product Deleted",
                "confirm_delete": "Are you sure you want to delete?",
                "yes": "Yes",
                "no": "No",
                "close_program": "Close Program",
                "restart_required": "Restart Required",
                "settings_saved": "Settings Saved",
                "error": "Error",
                "warning": "Warning",
                "success": "Success",
                "info": "Info",
                "print_receipt": "Print Receipt",
                "save_receipt": "Save Receipt",
                "receipt_preview": "Receipt Preview",
                "printer": "Printer",
                "default_printer": "Default Printer",
                "receipt_width": "Receipt Width",
                "receipt_height": "Receipt Height",
                "show_logo": "Show Logo",
                "custom_text": "Custom Text",
                "return_policy": "Return Policy",
                "thanks": "Thank You",
                "welcome": "Welcome",
                "goodbye": "Goodbye",
                "system_title": "Computer Store Management System",
                "computer_store": "Computer Store",
                "engineer_center": "Engineer Center",
            }
        }

    def set_language(self, lang):
        self.current_lang = lang

    def get(self, key):
        return self.translations.get(self.current_lang, self.translations["ar"]).get(key, key)

    def get_display_text(self, text):
        if self.current_lang == "ar":
            return reshape_arabic(text)
        return text

# ============================================================
# Settings Manager
# ============================================================
class SettingsManager:
    def __init__(self):
        self.default_settings = {
            "store_name": "مركز المهندس",
            "store_address": "",
            "store_phone": "",
            "store_logo": "",
            "currency": "ج.م",
            "tax_rate": 14,
            "theme": "default",
            "contrast": "normal",
            "background_image": "",
            "window_opacity": 100,
            "language": "ar",
            "clock_style": "digital",
            "receipt_fields": ["store_name", "store_address", "store_phone", "date", "time", "items", "subtotal", "tax", "discount", "final", "payment_method", "thanks"],
            "receipt_custom_text": "",
            "receipt_font_size": 14,
            "receipt_show_logo": True,
            "receipt_width": 350,
            "receipt_height": 500,
            "receipt_watermark": "",
            "receipt_watermark_opacity": 30,
            "contrast_percent": 100,
            "return_policy_text": "يمكن إرجاع المنتجات خلال فترة الضمان المحددة لكل منتج. يرجى الاحتفاظ بالإيصال.",
            "return_period_default": 14,
            "stock_alert_threshold": 5,
            "window_width": 1280,
            "window_height": 1024,
            "fixed_window_size": True
        }
        self.settings = self.load_settings()

    def load_settings(self):
        if os.path.exists(SETTINGS_FILE):
            try:
                loaded = json.load(open(SETTINGS_FILE, "r", encoding="utf-8"))
                merged = self.default_settings.copy()
                merged.update(loaded)
                return merged
            except:
                return self.default_settings.copy()
        return self.default_settings.copy()

    def save_settings(self):
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, ensure_ascii=False, indent=2)

    def get(self, key, default=None):
        return self.settings.get(key, default)

    def set(self, key, value):
        self.settings[key] = value
        self.save_settings()

# ============================================================
# Arabic Text Helper
# ============================================================
def reshape_arabic(text):
    if not text:
        return text
    try:
        reshaped = arabic_reshaper.reshape(str(text))
        return get_display(reshaped)
    except:
        return str(text)

# ============================================================
# Clock Widget
# ============================================================
class ClockWidget:
    def __init__(self, parent, style="digital", colors=None, lang_manager=None):
        self.parent = parent
        self.style = style
        self.colors = colors or {"primary": "#2c3e50", "bg": "#ecf0f1", "text": "#2c3e50"}
        self.lang = lang_manager
        self.frame = tk.Frame(parent, bg=self.colors["bg"])
        self.time_label = tk.Label(self.frame, font=("Arial", 14, "bold"), bg=self.colors["bg"], fg=self.colors["primary"])
        self.time_label.pack()
        self.date_label = tk.Label(self.frame, font=("Arial", 11), bg=self.colors["bg"], fg=self.colors["text"])
        self.date_label.pack()
        self.update_clock()

    def update_clock(self):
        now = datetime.now()
        if self.style == "analog":
            self.draw_analog_clock(now)
        else:
            time_str = now.strftime("%H:%M:%S")
            date_str = now.strftime("%Y-%m-%d")
            if self.lang and self.lang.current_lang == "ar":
                date_str = reshape_arabic(date_str)
            self.time_label.config(text=time_str)
            self.date_label.config(text=date_str)
        self.parent.after(1000, self.update_clock)

    def draw_analog_clock(self, now):
        # For simplicity, we'll use digital with AM/PM for analog style
        time_str = now.strftime("%I:%M:%S %p")
        date_str = now.strftime("%Y-%m-%d")
        self.time_label.config(text=time_str)
        self.date_label.config(text=date_str)

    def set_style(self, style):
        self.style = style

# ============================================================
# Scrollable Frame
# ============================================================
class ScrollableFrame:
    def __init__(self, parent, width=1280, height=1024):
        self.canvas = tk.Canvas(parent, width=width, height=height, bg="#ecf0f1")
        self.scrollbar_y = tk.Scrollbar(parent, orient="vertical", command=self.canvas.yview)
        self.scrollbar_x = tk.Scrollbar(parent, orient="horizontal", command=self.canvas.xview)
        self.scrollable_frame = tk.Frame(self.canvas, bg="#ecf0f1")

        self.scrollable_frame.bind(
            "<Configure>",
            lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        )

        self.canvas.create_window((0, 0), window=self.scrollable_frame, anchor="nw")
        self.canvas.configure(yscrollcommand=self.scrollbar_y.set, xscrollcommand=self.scrollbar_x.set)

        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar_y.pack(side="right", fill="y")
        self.scrollbar_x.pack(side="bottom", fill="x")

        # Mouse wheel binding
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _on_mousewheel(self, event):
        self.canvas.yview_scroll(int(-1*(event.delta/120)), "units")

    def get_frame(self):
        return self.scrollable_frame

# ============================================================
# Invoice Number Generator
# ============================================================
def generate_invoice_number():
    date_part = datetime.now().strftime("%Y%m%d")
    random_part = ''.join(random.choices(string.digits, k=5))
    return f"INV-{date_part}-{random_part}"

def generate_return_number():
    date_part = datetime.now().strftime("%Y%m%d")
    random_part = ''.join(random.choices(string.digits, k=6))
    return f"RET-{date_part}-{random_part}"


# ============================================================
# Login Window
# ============================================================
class LoginWindow:
    def __init__(self, root, on_login_success):
        self.root = root
        self.on_login_success = on_login_success
        self.db = Database()
        self.settings = SettingsManager()
        self.lang = TranslationManager()
        self.lang.set_language(self.settings.get("language", "ar"))
        self.current_user = None

        self.root.title(f"{self.lang.get('login')} - {self.lang.get('system_title')}")
        self.root.geometry("500x600")
        self.root.resizable(False, False)

        self.setup_ui()
        self.apply_background()
        self.center_window()

    def center_window(self):
        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        x = (self.root.winfo_screenwidth() // 2) - (width // 2)
        y = (self.root.winfo_screenheight() // 2) - (height // 2)
        self.root.geometry(f'{width}x{height}+{x}+{y}')

    def apply_background(self):
        bg_path = self.settings.get("background_image")
        if bg_path and os.path.exists(bg_path):
            try:
                img = Image.open(bg_path)
                img = img.resize((500, 600), Image.Resampling.LANCZOS)
                self.bg_photo = ImageTk.PhotoImage(img)
                bg_label = tk.Label(self.root, image=self.bg_photo)
                bg_label.place(x=0, y=0, relwidth=1, relheight=1)
            except:
                pass

    def setup_ui(self):
        main_frame = tk.Frame(self.root, bg='#2c3e50', bd=0)
        main_frame.place(relx=0.5, rely=0.5, anchor="center", width=400, height=500)

        logo_label = tk.Label(main_frame, text="🖥️", font=("Arial", 60), bg='#2c3e50', fg='white')
        logo_label.pack(pady=20)

        store_name = self.settings.get("store_name", self.lang.get("store_name"))
        tk.Label(main_frame, text=store_name, font=("Arial", 18, "bold"), 
                bg='#2c3e50', fg='white').pack(pady=10)

        form_frame = tk.Frame(main_frame, bg='#2c3e50')
        form_frame.pack(pady=20, padx=30, fill="x")

        tk.Label(form_frame, text=f"{self.lang.get('username')}:", font=("Arial", 12), 
                bg='#2c3e50', fg='white').pack(anchor="e" if self.lang.current_lang == "ar" else "w", pady=5)
        self.username_entry = tk.Entry(form_frame, font=("Arial", 12), width=30, 
                                       justify="right" if self.lang.current_lang == "ar" else "left")
        self.username_entry.pack(fill="x", pady=5)
        self.username_entry.focus()

        tk.Label(form_frame, text=f"{self.lang.get('password')}:", font=("Arial", 12), 
                bg='#2c3e50', fg='white').pack(anchor="e" if self.lang.current_lang == "ar" else "w", pady=5)
        self.password_entry = tk.Entry(form_frame, font=("Arial", 12), width=30, 
                                       show="*", justify="right" if self.lang.current_lang == "ar" else "left")
        self.password_entry.pack(fill="x", pady=5)

        self.remember_var = tk.BooleanVar(value=False)
        tk.Checkbutton(form_frame, text=self.lang.get("remember_me"), variable=self.remember_var,
                      font=("Arial", 10), bg='#2c3e50', fg='white',
                      selectcolor='#2c3e50', activebackground='#2c3e50',
                      activeforeground='white').pack(anchor="e" if self.lang.current_lang == "ar" else "w", pady=5)

        btn_frame = tk.Frame(main_frame, bg='#2c3e50')
        btn_frame.pack(pady=20)

        tk.Button(btn_frame, text=self.lang.get("login"), font=("Arial", 14, "bold"),
                 bg="#27ae60", fg="white", bd=0, padx=40, pady=10,
                 cursor="hand2", command=self.login).pack(pady=10)

        self.root.bind("<Return>", lambda e: self.login())

        self.load_saved_credentials()

    def load_saved_credentials(self):
        try:
            if os.path.exists("login_remember.json"):
                data = json.load(open("login_remember.json", "r", encoding="utf-8"))
                self.username_entry.insert(0, data.get("username", ""))
                self.password_entry.insert(0, data.get("password", ""))
                self.remember_var.set(True)
        except:
            pass

    def save_credentials(self):
        if self.remember_var.get():
            data = {
                "username": self.username_entry.get(),
                "password": self.password_entry.get()
            }
            with open("login_remember.json", "w", encoding="utf-8") as f:
                json.dump(data, f)
        else:
            if os.path.exists("login_remember.json"):
                os.remove("login_remember.json")

    def login(self):
        username = self.username_entry.get().strip()
        password = self.password_entry.get().strip()

        if not username or not password:
            messagebox.showwarning(self.lang.get("warning"), self.lang.get("username") + " / " + self.lang.get("password"))
            return

        user = self.db.fetchone(
            "SELECT * FROM users WHERE username = ? AND password = ? AND is_active = 1",
            (username, password)
        )

        if user:
            self.current_user = {
                "id": user[0],
                "username": user[1],
                "full_name": user[3],
                "role": user[4],
                "permissions": json.loads(user[7]) if user[7] else {},
                "screens": json.loads(user[8]) if user[8] else []
            }
            self.save_credentials()
            self.root.destroy()
            self.on_login_success(self.current_user)
        else:
            messagebox.showerror(self.lang.get("error"), self.lang.get("wrong_password"))


# ============================================================
# Main Application
# ============================================================
class ComputerStoreApp:
    def __init__(self, root, current_user=None):
        self.root = root
        self.db = Database()
        self.settings = SettingsManager()
        self.lang = TranslationManager()
        self.lang.set_language(self.settings.get("language", "ar"))
        self.cart = []
        self.current_customer = None
        self.current_user = current_user or {"role": "admin", "permissions": {"all": True}, "screens": ["all"]}
        self.current_shift = None

        # Fixed window size 1280x1024
        self.root.title(f"{self.lang.get('system_title')} - {self.settings.get('store_name')}")
        self.root.geometry(f"{self.settings.get('window_width', 1280)}x{self.settings.get('window_height', 1024)}")

        if self.settings.get("fixed_window_size", True):
            self.root.minsize(1280, 1024)

        self.apply_theme()
        self.apply_window_opacity()

        self.create_menu()
        self.create_main_frame()
        self.show_sales_page()

        self.update_window_icon()
        self.apply_background_image()

        # Add clock widget
        self.create_clock_widget()

        # Check for open shift
        self.check_open_shift()

        # Check for low stock alerts
        self.check_low_stock()

        self.root.bind("<Escape>", self.on_escape_key)
        self.root.bind("<Return>", self.on_enter_key)
        self.root.bind("<KP_Enter>", self.on_enter_key)
        self.root.bind("<Configure>", self.on_window_resize)

        # Check shift alerts periodically
        self.check_shift_alerts()

    def check_open_shift(self):
        if self.current_user:
            shift = self.db.fetchone(
                "SELECT * FROM shifts WHERE user_id = ? AND status = 'open' ORDER BY id DESC LIMIT 1",
                (self.current_user["id"],)
            )
            if shift:
                self.current_shift = {
                    "id": shift[0],
                    "user_id": shift[1],
                    "start_time": shift[3],
                    "status": shift[5]
                }

    def create_clock_widget(self):
        self.clock_frame = tk.Frame(self.root, bg=self.colors["menu_bg"], height=60)
        self.clock_frame.pack(side="top", fill="x", before=self.menu_frame if hasattr(self, 'menu_frame') else None)

        # Store name and logo
        self.header_info_frame = tk.Frame(self.clock_frame, bg=self.colors["menu_bg"])
        self.header_info_frame.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=10)

        self.header_logo = tk.Label(self.header_info_frame, bg=self.colors["menu_bg"])
        self.header_logo.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.update_header_logo()

        self.header_store_label = tk.Label(self.header_info_frame, 
                                          text=self.settings.get("store_name", self.lang.get("store_name")),
                                          font=("Arial", 14, "bold"), bg=self.colors["menu_bg"], fg="white")
        self.header_store_label.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        # Date and Time
        self.header_date_label = tk.Label(self.clock_frame, font=("Arial", 12), 
                                         bg=self.colors["menu_bg"], fg="#bdc3c7")
        self.header_date_label.pack(side="left" if self.lang.current_lang == "ar" else "right", padx=10)

        self.header_time_label = tk.Label(self.clock_frame, font=("Arial", 14, "bold"), 
                                         bg=self.colors["menu_bg"], fg="white")
        self.header_time_label.pack(side="left" if self.lang.current_lang == "ar" else "right", padx=10)

        # User info
        if self.current_user:
            role_text = self.lang.get("admin") if self.current_user.get("role") == "admin" else self.lang.get("user")
            user_text = f"👤 {self.current_user.get('full_name', '')} | {role_text}"
            self.header_user_label = tk.Label(self.clock_frame, text=user_text,
                                             font=("Arial", 10), bg=self.colors["menu_bg"], fg="#bdc3c7")
            self.header_user_label.pack(side="left" if self.lang.current_lang == "ar" else "right", padx=10)

        # Shift status
        if self.current_shift:
            shift_text = f"🟢 {self.lang.get('shift_open')} #{self.current_shift['id']}"
        else:
            shift_text = f"🔴 {self.lang.get('shift_close')}"
        self.header_shift_label = tk.Label(self.clock_frame, text=shift_text,
                                          font=("Arial", 10), bg=self.colors["menu_bg"], fg="#2ecc71" if self.current_shift else "#e74c3c")
        self.header_shift_label.pack(side="left" if self.lang.current_lang == "ar" else "right", padx=10)

        self.update_clock()

    def update_clock(self):
        now = datetime.now()
        time_str = now.strftime("%H:%M:%S")
        date_str = now.strftime("%Y-%m-%d")

        if self.settings.get("clock_style", "digital") == "analog":
            time_str = now.strftime("%I:%M:%S %p")

        self.header_time_label.config(text=time_str)
        self.header_date_label.config(text=date_str)
        self.root.after(1000, self.update_clock)

    def update_header_logo(self):
        logo_path = self.settings.get("store_logo")
        if logo_path and os.path.exists(logo_path):
            try:
                img = Image.open(logo_path)
                img = img.resize((40, 40))
                photo = ImageTk.PhotoImage(img)
                self.header_logo.config(image=photo)
                self.header_logo.image = photo
            except:
                self.header_logo.config(text="🖥️", font=("Arial", 20), fg="white")
        else:
            self.header_logo.config(text="🖥️", font=("Arial", 20), fg="white")

    def check_shift_alerts(self):
        if self.current_user and self.current_user.get("role") == "admin":
            # Check for shifts closed with shortage or surplus
            alerts = self.db.fetchall(
                "SELECT s.id, s.user_name, s.difference, s.end_time FROM shifts s "
                "WHERE s.status = 'closed' AND s.difference != 0 AND s.alert_shown = 0 "
                "ORDER BY s.id DESC LIMIT 5"
            )
            for alert in alerts:
                diff = alert[2]
                alert_type = self.lang.get("with_shortage") if diff < 0 else self.lang.get("with_surplus")
                messagebox.showwarning(
                    self.lang.get("shift_alert"),
                    f"{self.lang.get('user_closed_shift')}: {alert[1]}\n"
                    f"{self.lang.get('difference')}: {abs(diff):.2f} {alert_type}"
                )
                self.db.execute("UPDATE shifts SET alert_shown = 1 WHERE id = ?", (alert[0],))
        self.root.after(30000, self.check_shift_alerts)

    def check_low_stock(self):
        threshold = self.settings.get("stock_alert_threshold", 5)
        low_stock = self.db.fetchall(
            "SELECT name, quantity, min_stock_alert FROM products WHERE quantity <= ? AND status = 'new'",
            (threshold,)
        )
        if low_stock:
            products_text = "\n".join([f"- {p[0]}: {p[1]} ({self.lang.get('min_stock')}: {p[2] or threshold})" for p in low_stock])
            messagebox.showwarning(
                self.lang.get("low_stock_alert"),
                f"{self.lang.get('low_stock_products')}:\n{products_text}"
            )

    def on_window_resize(self, event=None):
        if event and event.widget == self.root:
            width = self.root.winfo_width()
            height = self.root.winfo_height()
            self.update_background_size(width, height)

    def update_background_size(self, width, height):
        bg_path = self.settings.get("background_image")
        if bg_path and os.path.exists(bg_path) and hasattr(self, 'bg_label'):
            try:
                img = Image.open(bg_path)
                img = img.resize((width, height), Image.Resampling.LANCZOS)
                self.bg_photo = ImageTk.PhotoImage(img)
                self.bg_label.config(image=self.bg_photo)
            except:
                pass

    def apply_window_opacity(self):
        try:
            opacity = float(self.settings.get("window_opacity", 100))
            alpha = opacity / 100.0
            alpha = max(0.1, min(1.0, alpha))
            self.root.attributes("-alpha", alpha)
        except:
            pass

    def apply_theme(self):
        theme = self.settings.get("theme", "default")
        contrast = self.settings.get("contrast", "normal")

        themes = {
            "default": {
                "primary": "#2c3e50",
                "secondary": "#3498db",
                "accent": "#e74c3c",
                "success": "#27ae60",
                "warning": "#f39c12",
                "bg": "#ecf0f1",
                "white": "#ffffff",
                "text": "#2c3e50",
                "menu_bg": "#2c3e50"
            },
            "dark": {
                "primary": "#1a1a2e",
                "secondary": "#16213e",
                "accent": "#e94560",
                "success": "#0f3460",
                "warning": "#533483",
                "bg": "#0f0f23",
                "white": "#1a1a2e",
                "text": "#eaeaea",
                "menu_bg": "#1a1a2e"
            },
            "blue": {
                "primary": "#0d47a1",
                "secondary": "#1976d2",
                "accent": "#ff5722",
                "success": "#4caf50",
                "warning": "#ff9800",
                "bg": "#e3f2fd",
                "white": "#ffffff",
                "text": "#0d47a1",
                "menu_bg": "#0d47a1"
            },
            "green": {
                "primary": "#1b5e20",
                "secondary": "#2e7d32",
                "accent": "#d32f2f",
                "success": "#388e3c",
                "warning": "#f57c00",
                "bg": "#e8f5e9",
                "white": "#ffffff",
                "text": "#1b5e20",
                "menu_bg": "#1b5e20"
            },
            "purple": {
                "primary": "#4a148c",
                "secondary": "#7b1fa2",
                "accent": "#ff6f00",
                "success": "#689f38",
                "warning": "#fbc02d",
                "bg": "#f3e5f5",
                "white": "#ffffff",
                "text": "#4a148c",
                "menu_bg": "#4a148c"
            },
            "orange": {
                "primary": "#e65100",
                "secondary": "#f57c00",
                "accent": "#c62828",
                "success": "#2e7d32",
                "warning": "#ffa000",
                "bg": "#fff3e0",
                "white": "#ffffff",
                "text": "#e65100",
                "menu_bg": "#e65100"
            },
            "teal": {
                "primary": "#00695c",
                "secondary": "#00897b",
                "accent": "#c62828",
                "success": "#2e7d32",
                "warning": "#ff8f00",
                "bg": "#e0f2f1",
                "white": "#ffffff",
                "text": "#00695c",
                "menu_bg": "#00695c"
            },
            "red": {
                "primary": "#b71c1c",
                "secondary": "#d32f2f",
                "accent": "#ff6f00",
                "success": "#388e3c",
                "warning": "#fbc02d",
                "bg": "#ffebee",
                "white": "#ffffff",
                "text": "#b71c1c",
                "menu_bg": "#b71c1c"
            }
        }

        contrast_multipliers = {
            "normal": 1.0,
            "high": 1.3,
            "low": 0.8
        }

        base_theme = themes.get(theme, themes["default"])
        mult = contrast_multipliers.get(contrast, 1.0)

        try:
            contrast_percent = float(self.settings.get("contrast_percent", 100))
            mult = mult * (contrast_percent / 100.0)
        except:
            pass

        self.colors = base_theme.copy()

        if contrast == "high":
            self.colors["text"] = "#000000"
            self.colors["bg"] = "#ffffff"

        self.root.configure(bg=self.colors["bg"])

    def update_window_icon(self):
        logo_path = self.settings.get("store_logo")
        if logo_path and os.path.exists(logo_path):
            try:
                img = Image.open(logo_path)
                img = img.resize((32, 32))
                photo = ImageTk.PhotoImage(img)
                self.root.iconphoto(True, photo)
                self.root._icon_photo = photo
            except:
                pass

    def apply_background_image(self):
        bg_path = self.settings.get("background_image")
        if bg_path and os.path.exists(bg_path):
            try:
                width = self.root.winfo_width()
                height = self.root.winfo_height()
                if width < 100:
                    width = 1280
                    height = 1024
                img = Image.open(bg_path)
                img = img.resize((width, height), Image.Resampling.LANCZOS)
                self.bg_photo = ImageTk.PhotoImage(img)

                if not hasattr(self, 'bg_label'):
                    self.bg_label = tk.Label(self.root, image=self.bg_photo)
                    self.bg_label.place(x=0, y=0, relwidth=1, relheight=1)
                else:
                    self.bg_label.config(image=self.bg_photo)

                self.bg_label.lower()
            except:
                if hasattr(self, 'bg_label'):
                    self.bg_label.destroy()
                    delattr(self, 'bg_label')

    def apply_background_to_dialog(self, dialog):
        bg_path = self.settings.get("background_image")
        if bg_path and os.path.exists(bg_path):
            try:
                dialog_width = 500
                dialog_height = 600
                img = Image.open(bg_path)
                img = img.resize((dialog_width, dialog_height), Image.Resampling.LANCZOS)
                dialog.bg_photo = ImageTk.PhotoImage(img)
                bg_label = tk.Label(dialog, image=dialog.bg_photo)
                bg_label.place(x=0, y=0, relwidth=1, relheight=1)
                bg_label.lower()
            except:
                pass

    def create_menu(self):
        self.menu_frame = tk.Frame(self.root, bg=self.colors["menu_bg"], width=200)
        self.menu_frame.pack(side="right" if self.lang.current_lang == "ar" else "left", fill="y")
        self.menu_frame.pack_propagate(False)

        self.logo_label = tk.Label(self.menu_frame, bg=self.colors["menu_bg"])
        self.logo_label.pack(pady=20)
        self.update_logo_display()

        self.store_name_label = tk.Label(
            self.menu_frame, 
            text=self.settings.get("store_name"),
            font=("Arial", 12, "bold"),
            bg=self.colors["menu_bg"],
            fg="white",
            wraplength=180
        )
        self.store_name_label.pack(pady=5)

        if self.current_user:
            role_text = self.lang.get("admin") if self.current_user.get("role") == "admin" else self.lang.get("user")
            tk.Label(self.menu_frame, text=f"👤 {self.current_user.get('full_name', '')}",
                    font=("Arial", 10), bg=self.colors["menu_bg"], fg="#bdc3c7").pack(pady=2)
            tk.Label(self.menu_frame, text=f"🛡️ {role_text}",
                    font=("Arial", 9), bg=self.colors["menu_bg"], fg="#bdc3c7").pack(pady=2)

        all_buttons = [
            ("🛒 " + self.lang.get("sales"), self.show_sales_page, "sales"),
            ("📦 " + self.lang.get("products"), self.show_products_page, "products"),
            ("👥 " + self.lang.get("customers"), self.show_customers_page, "customers"),
            ("📊 " + self.lang.get("reports"), self.show_reports_page, "reports"),
            ("💰 " + self.lang.get("transactions"), self.show_transactions_page, "transactions"),
            ("🔄 " + self.lang.get("returns"), self.show_returns_page, "returns"),
            ("📋 " + self.lang.get("inventory"), self.show_inventory_page, "inventory"),
            ("🕐 " + self.lang.get("shifts"), self.show_shifts_page, "shifts"),
            ("⚙️ " + self.lang.get("settings"), self.show_settings_page, "settings"),
        ]

        user_screens = self.current_user.get("screens", []) if self.current_user else ["all"]

        for text, command, screen_key in all_buttons:
            if "all" in user_screens or screen_key in user_screens or self.current_user.get("role") == "admin":
                btn = tk.Button(
                    self.menu_frame,
                    text=text,
                    font=("Arial", 11),
                    bg=self.colors["secondary"],
                    fg="white",
                    bd=0,
                    pady=12,
                    cursor="hand2",
                    command=command,
                    activebackground=self.colors["primary"],
                    activeforeground="white",
                    relief=tk.RAISED,
                    padx=5
                )
                btn.pack(fill="x", padx=10, pady=5)
                btn.bind("<Enter>", lambda e, b=btn: b.config(bg=self.colors["primary"]))
                btn.bind("<Leave>", lambda e, b=btn: b.config(bg=self.colors["secondary"]))

        tk.Button(self.menu_frame, text="🚪 " + self.lang.get("logout"), font=("Arial", 11),
                 bg="#c0392b", fg="white", bd=0, pady=12, cursor="hand2",
                 command=self.logout,
                 activebackground="#a93226",
                 relief=tk.RAISED).pack(fill="x", padx=10, pady=5)

    def logout(self):
        if messagebox.askyesno(self.lang.get("confirm"), self.lang.get("logout") + "?"):
            self.root.destroy()
            new_root = tk.Tk()
            LoginWindow(new_root, lambda user: self.restart_app(user))
            new_root.mainloop()

    def restart_app(self, user):
        new_root = tk.Tk()
        ComputerStoreApp(new_root, user)
        new_root.mainloop()

    def update_logo_display(self):
        logo_path = self.settings.get("store_logo")
        if logo_path and os.path.exists(logo_path):
            try:
                img = Image.open(logo_path)
                img = img.resize((120, 120))
                photo = ImageTk.PhotoImage(img)
                self.logo_label.config(image=photo)
                self.logo_label.image = photo
            except:
                self.logo_label.config(text="🖼️", font=("Arial", 40), fg="white")
        else:
            self.logo_label.config(text="🖥️", font=("Arial", 40), fg="white")

    def create_main_frame(self):
        self.main_frame = tk.Frame(self.root, bg=self.colors["bg"])
        self.main_frame.pack(side="left" if self.lang.current_lang == "ar" else "right", fill="both", expand=True)

    def clear_main_frame(self):
        for widget in self.main_frame.winfo_children():
            widget.destroy()

    def on_escape_key(self, event=None):
        for widget in self.root.winfo_children():
            if isinstance(widget, tk.Toplevel):
                widget.destroy()
                return

    def on_enter_key(self, event=None):
        focused = self.root.focus_get()
        if isinstance(focused, tk.Button):
            focused.invoke()
        elif isinstance(focused, tk.Entry):
            focused.tk_focusNext().focus()
        elif hasattr(self, 'cart') and self.cart:
            try:
                self.complete_sale()
            except:
                pass


    # ==================== Sales Page ====================
    def show_sales_page(self):
        self.clear_main_frame()

        header = tk.Label(
            self.main_frame,
            text="🛒 " + self.lang.get("sales"),
            font=("Arial", 20, "bold"),
            bg=self.colors["bg"],
            fg=self.colors["primary"]
        )
        header.pack(pady=10)

        content_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        content_frame.pack(fill="both", expand=True, padx=20, pady=10)

        # Right side: Add products
        right_frame = tk.LabelFrame(content_frame, text=self.lang.get("add_to_cart"), font=("Arial", 12, "bold"), bg=self.colors["white"])
        right_frame.pack(side="right" if self.lang.current_lang == "ar" else "left", fill="both", expand=True, padx=5)

        search_frame = tk.Frame(right_frame, bg=self.colors["white"])
        search_frame.pack(fill="x", padx=10, pady=10)

        tk.Label(search_frame, text="🔍 " + self.lang.get("search") + " (" + self.lang.get("barcode") + "/" + self.lang.get("product_name") + "/" + self.lang.get("price") + "):", 
                font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.search_entry = tk.Entry(search_frame, font=("Arial", 11), width=30)
        self.search_entry.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.search_entry.bind("<KeyRelease>", lambda e: self.search_products())

        # Product image preview label
        self.product_image_preview = tk.Label(right_frame, bg=self.colors["white"], text="📷")
        self.product_image_preview.pack(pady=5)

        self.products_tree = ttk.Treeview(right_frame, columns=("barcode", "id", "name", "price", "qty", "status"), show="headings", height=10)
        self.products_tree.heading("barcode", text=self.lang.get("barcode"))
        self.products_tree.heading("id", text="#")
        self.products_tree.heading("name", text=self.lang.get("product_name"))
        self.products_tree.heading("price", text=self.lang.get("price"))
        self.products_tree.heading("qty", text=self.lang.get("stock"))
        self.products_tree.heading("status", text=self.lang.get("status"))
        self.products_tree.column("barcode", width=100)
        self.products_tree.column("id", width=40)
        self.products_tree.column("name", width=180)
        self.products_tree.column("price", width=80)
        self.products_tree.column("qty", width=60)
        self.products_tree.column("status", width=80)
        self.products_tree.pack(fill="both", expand=True, padx=10, pady=5)
        self.products_tree.bind("<Double-1>", lambda e: self.add_to_cart())
        self.products_tree.bind("<ButtonRelease-1>", lambda e: self.show_product_image_preview())

        qty_frame = tk.Frame(right_frame, bg=self.colors["white"])
        qty_frame.pack(fill="x", padx=10, pady=5)
        tk.Label(qty_frame, text=self.lang.get("quantity") + ":", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.qty_spin = tk.Spinbox(qty_frame, from_=1, to=100, width=10, font=("Arial", 11))
        self.qty_spin.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(qty_frame, text="➕ " + self.lang.get("add_to_cart"), font=("Arial", 11), bg=self.colors["success"], fg="white",
                  bd=0, padx=15, pady=5, cursor="hand2", command=self.add_to_cart).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=10)

        # Left side: Cart and invoice
        left_frame = tk.Frame(content_frame, bg=self.colors["bg"])
        left_frame.pack(side="left" if self.lang.current_lang == "ar" else "right", fill="both", expand=True, padx=5)

        # Customer selection
        customer_frame = tk.LabelFrame(left_frame, text=self.lang.get("customer"), font=("Arial", 12, "bold"), bg=self.colors["white"])
        customer_frame.pack(fill="x", pady=5)

        self.customer_var = tk.StringVar(value=self.lang.get("cash"))
        tk.Label(customer_frame, text=self.lang.get("customer") + ":", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.customer_combo = ttk.Combobox(customer_frame, textvariable=self.customer_var, font=("Arial", 11), width=25, state="readonly")
        self.customer_combo.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(customer_frame, text="➕ " + self.lang.get("add"), font=("Arial", 10), bg=self.colors["secondary"], fg="white",
                  bd=0, padx=10, pady=3, cursor="hand2", command=self.add_new_customer_dialog).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        # Cart
        cart_frame = tk.LabelFrame(left_frame, text="🛒 " + self.lang.get("sales"), font=("Arial", 12, "bold"), bg=self.colors["white"])
        cart_frame.pack(fill="both", expand=True, pady=5)

        self.cart_tree = ttk.Treeview(cart_frame, columns=("name", "qty", "price", "total", "action"), show="headings", height=8)
        self.cart_tree.heading("name", text=self.lang.get("product_name"))
        self.cart_tree.heading("qty", text=self.lang.get("quantity"))
        self.cart_tree.heading("price", text=self.lang.get("price"))
        self.cart_tree.heading("total", text=self.lang.get("total"))
        self.cart_tree.heading("action", text="")
        self.cart_tree.column("name", width=150)
        self.cart_tree.column("qty", width=60)
        self.cart_tree.column("price", width=80)
        self.cart_tree.column("total", width=80)
        self.cart_tree.column("action", width=40)
        self.cart_tree.pack(fill="both", expand=True, padx=10, pady=5)
        self.cart_tree.bind("<Double-1>", lambda e: self.remove_from_cart())

        # Cart control buttons (+ and -)
        cart_control_frame = tk.Frame(cart_frame, bg=self.colors["white"])
        cart_control_frame.pack(fill="x", padx=10, pady=5)

        tk.Button(cart_control_frame, text="➕", font=("Arial", 12, "bold"), bg="#27ae60", fg="white",
                  bd=0, width=3, cursor="hand2", command=self.increase_cart_qty).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(cart_control_frame, text="➖", font=("Arial", 12, "bold"), bg="#e74c3c", fg="white",
                  bd=0, width=3, cursor="hand2", command=self.decrease_cart_qty).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        # Invoice summary
        summary_frame = tk.LabelFrame(left_frame, text=self.lang.get("total"), font=("Arial", 12, "bold"), bg=self.colors["white"])
        summary_frame.pack(fill="x", pady=5)

        self.subtotal_label = tk.Label(summary_frame, text=f"{self.lang.get('subtotal')}: 0.00 {self.settings.get('currency')}", 
                                      font=("Arial", 12, "bold"), bg=self.colors["white"], fg=self.colors["primary"])
        self.subtotal_label.pack(pady=3)

        # Tax
        tax_frame = tk.Frame(summary_frame, bg=self.colors["white"])
        tax_frame.pack(fill="x", padx=10, pady=3)
        tk.Label(tax_frame, text=self.lang.get("tax") + " (%):", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.tax_entry = tk.Entry(tax_frame, font=("Arial", 11), width=8)
        self.tax_entry.insert(0, str(self.settings.get("tax_rate")))
        self.tax_entry.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(tax_frame, text="💾 " + self.lang.get("save"), font=("Arial", 10), bg=self.colors["warning"], fg="white",
                  bd=0, padx=10, pady=2, cursor="hand2", command=self.calculate_total).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        self.tax_amount_label = tk.Label(summary_frame, text=f"{self.lang.get('tax')}: 0.00 {self.settings.get('currency')}", 
                                        font=("Arial", 11), bg=self.colors["white"], fg="#8e44ad")
        self.tax_amount_label.pack(pady=2)

        # Discount
        discount_frame = tk.Frame(summary_frame, bg=self.colors["white"])
        discount_frame.pack(fill="x", padx=10, pady=3)
        tk.Label(discount_frame, text=self.lang.get("discount") + " (%):", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.discount_entry = tk.Entry(discount_frame, font=("Arial", 11), width=8)
        self.discount_entry.insert(0, "0")
        self.discount_entry.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(discount_frame, text="💾 " + self.lang.get("save"), font=("Arial", 10), bg=self.colors["warning"], fg="white",
                  bd=0, padx=10, pady=2, cursor="hand2", command=self.calculate_total).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        self.discount_amount_label = tk.Label(summary_frame, text=f"{self.lang.get('discount')}: 0.00 {self.settings.get('currency')}", 
                                             font=("Arial", 11), bg=self.colors["white"], fg=self.colors["accent"])
        self.discount_amount_label.pack(pady=2)

        self.final_label = tk.Label(summary_frame, text=f"{self.lang.get('final_amount')}: 0.00 {self.settings.get('currency')}", 
                                     font=("Arial", 14, "bold"), bg=self.colors["white"], fg=self.colors["accent"])
        self.final_label.pack(pady=5)

        # Payment method
        payment_frame = tk.Frame(summary_frame, bg=self.colors["white"])
        payment_frame.pack(fill="x", padx=10, pady=5)
        tk.Label(payment_frame, text=self.lang.get("payment_method") + ":", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.payment_var = tk.StringVar(value=self.lang.get("cash"))
        self.payment_combo = ttk.Combobox(payment_frame, textvariable=self.payment_var, 
                     values=[self.lang.get("cash"), self.lang.get("visa"), self.lang.get("bank_transfer"), self.lang.get("vodafone_cash")], 
                     font=("Arial", 11), width=15, state="readonly")
        self.payment_combo.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.payment_combo.bind("<<ComboboxSelected>>", self.on_payment_change)

        # Payment info frame
        self.payment_info_frame = tk.Frame(summary_frame, bg=self.colors["white"])
        self.payment_info_frame.pack(fill="x", padx=10, pady=5)

        tk.Label(self.payment_info_frame, text=self.lang.get("customer") + ":", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.pay_name_entry = tk.Entry(self.payment_info_frame, font=("Arial", 11), width=15)
        self.pay_name_entry.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        tk.Label(self.payment_info_frame, text=self.lang.get("phone") + ":", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.pay_phone_entry = tk.Entry(self.payment_info_frame, font=("Arial", 11), width=15)
        self.pay_phone_entry.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        self.payment_info_frame.pack_forget()

        # Visa last 4 digits frame
        self.visa_frame = tk.Frame(summary_frame, bg=self.colors["white"])
        tk.Label(self.visa_frame, text="آخر 4 أرقام الفيزا:", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.visa_last4_entry = tk.Entry(self.visa_frame, font=("Arial", 11), width=8)
        self.visa_last4_entry.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.visa_frame.pack_forget()

        # Buttons
        btn_frame = tk.Frame(summary_frame, bg=self.colors["white"])
        btn_frame.pack(fill="x", padx=10, pady=10)

        tk.Button(btn_frame, text="🗑️ " + self.lang.get("clear_cart"), font=("Arial", 11), bg="#95a5a6", fg="white",
                  bd=0, padx=15, pady=8, cursor="hand2", command=self.clear_cart).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(btn_frame, text="✅ " + self.lang.get("complete_sale"), font=("Arial", 12, "bold"), bg=self.colors["success"], fg="white",
                  bd=0, padx=20, pady=10, cursor="hand2", command=self.complete_sale).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        self.load_products()
        self.load_customers_combo()

    def show_product_image_preview(self):
        selected = self.products_tree.selection()
        if not selected:
            return
        item = self.products_tree.item(selected[0])
        product_id = item["values"][1]
        product = self.db.fetchone("SELECT image_path FROM products WHERE id = ?", (product_id,))
        if product and product[0] and os.path.exists(product[0]):
            try:
                img = Image.open(product[0])
                img = img.resize((100, 100))
                photo = ImageTk.PhotoImage(img)
                self.product_image_preview.config(image=photo, text="")
                self.product_image_preview.image = photo
            except:
                self.product_image_preview.config(image="", text="📷")
        else:
            self.product_image_preview.config(image="", text="📷")

    def increase_cart_qty(self):
        selected = self.cart_tree.selection()
        if not selected:
            return
        idx = self.cart_tree.index(selected[0])
        product_id = self.cart[idx]["product_id"]
        product = self.db.fetchone("SELECT quantity FROM products WHERE id = ?", (product_id,))
        stock = product[0] if product else 0

        if self.cart[idx]["qty"] < stock:
            self.cart[idx]["qty"] += 1
            self.cart[idx]["total"] = self.cart[idx]["price"] * self.cart[idx]["qty"]
            self.refresh_cart()
            self.calculate_total()
            # Reselect the item
            if idx < len(self.cart_tree.get_children()):
                self.cart_tree.selection_set(self.cart_tree.get_children()[idx])
        else:
            messagebox.showwarning(self.lang.get("warning"), self.lang.get("stock") + ": " + str(stock))

    def decrease_cart_qty(self):
        selected = self.cart_tree.selection()
        if not selected:
            return
        idx = self.cart_tree.index(selected[0])
        if self.cart[idx]["qty"] > 1:
            self.cart[idx]["qty"] -= 1
            self.cart[idx]["total"] = self.cart[idx]["price"] * self.cart[idx]["qty"]
            self.refresh_cart()
            self.calculate_total()
            # Reselect the item
            if idx < len(self.cart_tree.get_children()):
                self.cart_tree.selection_set(self.cart_tree.get_children()[idx])
        else:
            self.cart.pop(idx)
            self.refresh_cart()
            self.calculate_total()

    def on_payment_change(self, event=None):
        method = self.payment_var.get()
        if method in [self.lang.get("visa"), self.lang.get("bank_transfer"), self.lang.get("vodafone_cash")]:
            self.payment_info_frame.pack(fill="x", padx=10, pady=5)
            if method == self.lang.get("visa") and hasattr(self, 'visa_frame'):
                self.visa_frame.pack(fill="x", padx=10, pady=5)
            elif hasattr(self, 'visa_frame'):
                self.visa_frame.pack_forget()
        else:
            self.payment_info_frame.pack_forget()
            if hasattr(self, 'visa_frame'):
                self.visa_frame.pack_forget()

    def complete_sale(self):
        if not self.cart:
            messagebox.showwarning(self.lang.get("warning"), self.lang.get("clear_cart"))
            return

        # Check if shift is open
        if not self.current_shift:
            if not messagebox.askyesno(self.lang.get("warning"), "لا توجد وردية مفتوحة. هل تريد فتح وردية جديدة؟"):
                return
            self.open_shift_dialog()
            return

        payment_method = self.payment_var.get()
        pay_name = ""
        pay_phone = ""
        visa_last4 = ""

        if payment_method in [self.lang.get("visa"), self.lang.get("bank_transfer"), self.lang.get("vodafone_cash")]:
            pay_name = self.pay_name_entry.get().strip()
            pay_phone = self.pay_phone_entry.get().strip()
            if not pay_name or not pay_phone:
                messagebox.showwarning(self.lang.get("warning"), f"{self.lang.get('customer')} / {self.lang.get('phone')}")
                return

        if payment_method == self.lang.get("visa"):
            visa_last4 = self.visa_last4_entry.get().strip()
            if not visa_last4 or len(visa_last4) != 4 or not visa_last4.isdigit():
                messagebox.showwarning(self.lang.get("warning"), "آخر 4 أرقام الفيزا")
                return

        subtotal, tax_percent, tax_amount, discount_percent, discount_amount, final = self.calculate_total()

        customer_id = None
        customer_name = self.customer_var.get()
        if customer_name != self.lang.get("cash"):
            try:
                customer_id = int(customer_name.split("ID:")[1].replace(")", ""))
            except:
                pass

        invoice_number = generate_invoice_number()
        now = datetime.now()

        self.db.execute(
            "INSERT INTO sales (invoice_number, customer_id, total_amount, discount_percent, discount_amount, tax_percent, tax_amount, final_amount, payment_method, customer_name, customer_phone, visa_last4, date, time, shift_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (invoice_number, customer_id, subtotal, discount_percent, discount_amount, tax_percent, tax_amount, final, payment_method, pay_name, pay_phone, visa_last4, now.strftime("%Y-%m-%d"), now.strftime("%H:%M"), self.current_shift["id"] if self.current_shift else None)
        )
        sale_id = self.db.cursor.lastrowid

        for item in self.cart:
            self.db.execute(
                "INSERT INTO sale_items (sale_id, product_id, product_name, quantity, unit_price, total_price) VALUES (?, ?, ?, ?, ?, ?)",
                (sale_id, item["product_id"], item["name"], item["qty"], item["price"], item["total"])
            )
            self.db.execute("UPDATE products SET quantity = quantity - ? WHERE id = ?", (item["qty"], item["product_id"]))

        if customer_id:
            self.db.execute(
                "UPDATE customers SET total_spent = total_spent + ?, total_orders = total_orders + 1 WHERE id = ?",
                (final, customer_id)
            )
            self.update_customer_stars(customer_id, final)

        self.db.execute(
            "INSERT INTO transactions (type, amount, description, date, time, shift_id) VALUES (?, ?, ?, ?, ?, ?)",
            ("إيراد", final, f"فاتورة مبيعات #{invoice_number}", now.strftime("%Y-%m-%d"), now.strftime("%H:%M"), self.current_shift["id"] if self.current_shift else None)
        )

        # Update shift total
        if self.current_shift:
            self.db.execute("UPDATE shifts SET total_sales = total_sales + ? WHERE id = ?", (final, self.current_shift["id"]))

        self.show_print_dialog(sale_id, invoice_number, subtotal, tax_percent, tax_amount, discount_percent, discount_amount, final, now, pay_name, pay_phone, visa_last4)

        self.clear_cart()
        self.load_products()

    def show_print_dialog(self, sale_id, invoice_number, subtotal, tax_percent, tax_amount, discount_percent, discount_amount, final, now, pay_name, pay_phone, visa_last4):
        dialog = tk.Toplevel(self.root)
        dialog.title(f"{self.lang.get('print')} {self.lang.get('invoice')} #{invoice_number}")
        dialog.geometry("500x700")
        dialog.transient(self.root)
        self.apply_background_to_dialog(dialog)

        preview_frame = tk.LabelFrame(dialog, text=self.lang.get("receipt_preview"), font=("Arial", 12, "bold"))
        preview_frame.pack(fill="both", expand=True, padx=10, pady=5)

        receipt_img = self.create_sale_receipt_image(sale_id, invoice_number, subtotal, tax_percent, tax_amount, discount_percent, discount_amount, final, now, pay_name, pay_phone, visa_last4)

        preview_img = receipt_img.copy()
        preview_img.thumbnail((400, 500))
        photo = ImageTk.PhotoImage(preview_img)

        img_label = tk.Label(preview_frame, image=photo)
        img_label.image = photo
        img_label.pack(pady=5)

        printer_frame = tk.LabelFrame(dialog, text=self.lang.get("printer"), font=("Arial", 12, "bold"))
        printer_frame.pack(fill="x", padx=10, pady=5)

        printers = self.get_available_printers()
        printer_var = tk.StringVar(value=printers[0] if printers else self.lang.get("default_printer"))

        tk.Label(printer_frame, text=self.lang.get("printer") + ":", font=("Arial", 11)).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        printer_combo = ttk.Combobox(printer_frame, textvariable=printer_var, values=printers, font=("Arial", 11), width=30, state="readonly")
        printer_combo.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        btn_frame = tk.Frame(dialog)
        btn_frame.pack(fill="x", padx=10, pady=10)

        def do_print():
            try:
                self.print_receipt(receipt_img, printer_var.get())
                messagebox.showinfo(self.lang.get("success"), self.lang.get("print_receipt"))
                dialog.destroy()
            except Exception as e:
                messagebox.showerror(self.lang.get("error"), f"{self.lang.get('error')}: {str(e)}")

        def save_as_image():
            filename = f"invoice_{invoice_number}_{datetime.now().strftime('%Y%m%d_%H%M')}.png"
            receipt_img.save(filename, "PNG", dpi=(300, 300))
            messagebox.showinfo(self.lang.get("success"), f"{self.lang.get('save_receipt')}: {filename}")

        def save_as_pdf():
            filename = f"invoice_{invoice_number}_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
            receipt_img.convert("RGB").save(filename, "PDF", resolution=300.0)
            messagebox.showinfo(self.lang.get("success"), f"PDF: {filename}")

        tk.Button(btn_frame, text="🖨️ " + self.lang.get("print"), font=("Arial", 12, "bold"), bg=self.colors["success"], fg="white",
                  bd=0, padx=20, pady=10, cursor="hand2", command=do_print).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(btn_frame, text="💾 " + self.lang.get("save_receipt"), font=("Arial", 11), bg=self.colors["secondary"], fg="white",
                  bd=0, padx=15, pady=8, cursor="hand2", command=save_as_image).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(btn_frame, text="📄 " + self.lang.get("export_pdf"), font=("Arial", 11), bg=self.colors["warning"], fg="white",
                  bd=0, padx=15, pady=8, cursor="hand2", command=save_as_pdf).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

    def get_available_printers(self):
        printers = []
        system = platform.system()
        try:
            if system == "Windows":
                import win32print
                printers_info = win32print.EnumPrinters(win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS)
                printers = [p[2] for p in printers_info]
            elif system in ["Linux", "Darwin"]:
                result = subprocess.run(["lpstat", "-p"], capture_output=True, text=True)
                for line in result.stdout.split("\n"):
                    if line.startswith("printer"):
                        printers.append(line.split()[1])
        except:
            pass
        if not printers:
            printers = [self.lang.get("default_printer")]
        return printers

    def print_receipt(self, img, printer_name):
        system = platform.system()
        temp_file = tempfile.NamedTemporaryFile(suffix=".png", delete=False)
        img.save(temp_file.name, "PNG", dpi=(300, 300))
        temp_file.close()
        try:
            if system == "Windows":
                import win32print
                import win32ui
                from PIL import ImageWin
                hprinter = win32print.OpenPrinter(printer_name)
                try:
                    hdc = win32ui.CreateDC()
                    hdc.CreatePrinterDC(printer_name)
                    hdc.StartDoc("Receipt")
                    hdc.StartPage()
                    dib = ImageWin.Dib(img)
                    dib.draw(hdc.GetHandleOutput(), (0, 0, img.width, img.height))
                    hdc.EndPage()
                    hdc.EndDoc()
                finally:
                    win32print.ClosePrinter(hprinter)
            else:
                subprocess.run(["lp", "-d", printer_name, temp_file.name], check=True)
        finally:
            os.unlink(temp_file.name)


    def create_sale_receipt_image(self, sale_id, invoice_number, subtotal, tax_percent, tax_amount, discount_percent, discount_amount, final, now, pay_name, pay_phone, visa_last4):
        width = self.settings.get("receipt_width", 350)
        height = self.settings.get("receipt_height", 500)
        item_count = len(self.cart)
        height = max(height, 400 + item_count * 30)
        scale = 2

        img = Image.new("RGB", (width * scale, height * scale), "white")
        draw = ImageDraw.Draw(img)

        try:
            font_paths = [
                "arial.ttf", "Arial.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/System/Library/Fonts/Helvetica.ttc",
                "C:/Windows/Fonts/arial.ttf",
                "C:/Windows/Fonts/tahoma.ttf"
            ]
            font = None; font_bold = None; font_title = None; font_small = None
            for fp in font_paths:
                if os.path.exists(fp):
                    try:
                        font = ImageFont.truetype(fp, 14 * scale)
                        font_bold = ImageFont.truetype(fp, 16 * scale)
                        font_title = ImageFont.truetype(fp, 20 * scale)
                        font_small = ImageFont.truetype(fp, 12 * scale)
                        break
                    except:
                        continue
            if font is None:
                font = ImageFont.load_default()
                font_bold = ImageFont.load_default()
                font_title = ImageFont.load_default()
                font_small = ImageFont.load_default()
        except:
            font = ImageFont.load_default()
            font_bold = ImageFont.load_default()
            font_title = ImageFont.load_default()
            font_small = ImageFont.load_default()

        y_pos = 20 * scale

        # ===== WATERMARK =====
        watermark_text = self.settings.get("receipt_watermark", "")
        if not watermark_text:
            watermark_text = self.settings.get("store_name", "مركز المهندس")

        if watermark_text:
            try:
                bbox = draw.textbbox((0, 0), watermark_text, font=font_title)
                text_w = bbox[2] - bbox[0]
                text_h = bbox[3] - bbox[1]
            except:
                text_w = 200; text_h = 30

            x = (width * scale - text_w) // 2
            y = (height * scale - text_h) // 2

            watermark = Image.new("RGBA", (width * scale, height * scale), (255, 255, 255, 0))
            watermark_draw = ImageDraw.Draw(watermark)
            opacity_val = self.settings.get("receipt_watermark_opacity", 30)
            opacity = int(255 * (opacity_val / 100.0))

            # Fix watermark text direction for Arabic
            display_text = reshape_arabic(watermark_text) if self.lang.current_lang == "ar" else watermark_text
            watermark_draw.text((x, y), display_text, fill=(200, 200, 200, opacity), font=font_title)
            img = Image.alpha_composite(img.convert("RGBA"), watermark).convert("RGB")
            draw = ImageDraw.Draw(img)

        # Logo
        if self.settings.get("receipt_show_logo", True):
            logo_path = self.settings.get("store_logo")
            if logo_path and os.path.exists(logo_path):
                try:
                    logo = Image.open(logo_path)
                    logo = logo.resize((80 * scale, 80 * scale))
                    img.paste(logo, ((width * scale - 80 * scale) // 2, y_pos))
                    y_pos += 90 * scale
                except:
                    pass

        store_name = self.settings.get("store_name", "مركز المهندس")
        display_store = reshape_arabic(store_name) if self.lang.current_lang == "ar" else store_name
        draw.text((width * scale // 2, y_pos), display_store, fill="black", font=font_title, anchor="mm")
        y_pos += 35 * scale

        draw.text((width * scale // 2, y_pos), "=" * 30, fill="black", font=font, anchor="mm")
        y_pos += 25 * scale

        receipt_fields = self.settings.get("receipt_fields", [])

        if "store_address" in receipt_fields:
            address = self.settings.get("store_address", "")
            if address:
                addr_text = f"{self.lang.get('address')}: {address}" if self.lang.current_lang == "en" else f"العنوان: {address}"
                draw.text((width * scale // 2, y_pos), reshape_arabic(addr_text) if self.lang.current_lang == "ar" else addr_text, fill="black", font=font_small, anchor="mm")
                y_pos += 20 * scale

        if "store_phone" in receipt_fields:
            phone = self.settings.get("store_phone", "")
            if phone:
                phone_text = f"{self.lang.get('phone')}: {phone}" if self.lang.current_lang == "en" else f"التليفون: {phone}"
                draw.text((width * scale // 2, y_pos), reshape_arabic(phone_text) if self.lang.current_lang == "ar" else phone_text, fill="black", font=font_small, anchor="mm")
                y_pos += 20 * scale

        inv_text = f"{self.lang.get('invoice')} #{invoice_number}"
        draw.text((width * scale // 2, y_pos), reshape_arabic(inv_text) if self.lang.current_lang == "ar" else inv_text, fill="black", font=font_bold, anchor="mm")
        y_pos += 25 * scale

        if "date" in receipt_fields:
            date_text = f"{self.lang.get('date')}: {now.strftime('%Y-%m-%d')}"
            draw.text((width * scale // 2, y_pos), reshape_arabic(date_text) if self.lang.current_lang == "ar" else date_text, fill="black", font=font, anchor="mm")
            y_pos += 20 * scale

        if "time" in receipt_fields:
            time_text = f"{self.lang.get('time')}: {now.strftime('%H:%M')}"
            draw.text((width * scale // 2, y_pos), reshape_arabic(time_text) if self.lang.current_lang == "ar" else time_text, fill="black", font=font, anchor="mm")
            y_pos += 25 * scale

        draw.text((width * scale // 2, y_pos), "=" * 30, fill="black", font=font, anchor="mm")
        y_pos += 25 * scale

        if "items" in receipt_fields:
            items_header = f"{self.lang.get('product_name')}{' '*15}{self.lang.get('qty')}{' '*6}{self.lang.get('price')}{' '*8}{self.lang.get('total')}"
            draw.text((width * scale // 2, y_pos), reshape_arabic(items_header) if self.lang.current_lang == "ar" else items_header, fill="black", font=font_bold, anchor="mm")
            y_pos += 25 * scale
            draw.text((width * scale // 2, y_pos), "=" * 30, fill="black", font=font, anchor="mm")
            y_pos += 20 * scale

            for item in self.cart:
                name = item['name'][:20]
                line = f"{name:<20} {item['qty']:<6} {item['price']:<8.2f} {item['total']:<8.2f}"
                draw.text((width * scale // 2, y_pos), reshape_arabic(line) if self.lang.current_lang == "ar" else line, fill="black", font=font, anchor="mm")
                y_pos += 22 * scale
            y_pos += 10 * scale

        draw.text((width * scale // 2, y_pos), "=" * 30, fill="black", font=font, anchor="mm")
        y_pos += 25 * scale

        if "subtotal" in receipt_fields:
            sub_text = f"{self.lang.get('subtotal')}: {subtotal:>12.2f} {self.settings.get('currency')}"
            draw.text((width * scale // 2, y_pos), reshape_arabic(sub_text) if self.lang.current_lang == "ar" else sub_text, fill="black", font=font_bold, anchor="mm")
            y_pos += 22 * scale

        if "tax" in receipt_fields:
            tax_text = f"{self.lang.get('tax')} ({tax_percent}%): {tax_amount:>12.2f} {self.settings.get('currency')}"
            draw.text((width * scale // 2, y_pos), reshape_arabic(tax_text) if self.lang.current_lang == "ar" else tax_text, fill="black", font=font, anchor="mm")
            y_pos += 22 * scale
            after_tax_text = f"{self.lang.get('subtotal')} {self.lang.get('after')} {self.lang.get('tax')}: {(subtotal + tax_amount):>12.2f} {self.settings.get('currency')}"
            draw.text((width * scale // 2, y_pos), reshape_arabic(after_tax_text) if self.lang.current_lang == "ar" else after_tax_text, fill="black", font=font, anchor="mm")
            y_pos += 22 * scale

        if "discount" in receipt_fields and discount_amount > 0:
            disc_text = f"{self.lang.get('discount')} ({discount_percent}%): {discount_amount:>12.2f} {self.settings.get('currency')}"
            draw.text((width * scale // 2, y_pos), reshape_arabic(disc_text) if self.lang.current_lang == "ar" else disc_text, fill="black", font=font, anchor="mm")
            y_pos += 22 * scale

        if "final" in receipt_fields:
            draw.text((width * scale // 2, y_pos), "=" * 30, fill="black", font=font, anchor="mm")
            y_pos += 25 * scale
            final_text = f"{self.lang.get('final_amount')}: {final:>12.2f} {self.settings.get('currency')}"
            draw.text((width * scale // 2, y_pos), reshape_arabic(final_text) if self.lang.current_lang == "ar" else final_text, fill="black", font=font_bold, anchor="mm")
            y_pos += 25 * scale

        if "payment_method" in receipt_fields:
            draw.text((width * scale // 2, y_pos), "=" * 30, fill="black", font=font, anchor="mm")
            y_pos += 25 * scale
            pay_text = f"{self.lang.get('payment_method')}: {self.payment_var.get()}"
            draw.text((width * scale // 2, y_pos), reshape_arabic(pay_text) if self.lang.current_lang == "ar" else pay_text, fill="black", font=font, anchor="mm")
            y_pos += 22 * scale

            if pay_name:
                name_text = f"{self.lang.get('customer')}: {pay_name}"
                draw.text((width * scale // 2, y_pos), reshape_arabic(name_text) if self.lang.current_lang == "ar" else name_text, fill="black", font=font, anchor="mm")
                y_pos += 22 * scale
            if pay_phone:
                phone_text = f"{self.lang.get('phone')}: {pay_phone}"
                draw.text((width * scale // 2, y_pos), reshape_arabic(phone_text) if self.lang.current_lang == "ar" else phone_text, fill="black", font=font, anchor="mm")
                y_pos += 22 * scale
            if visa_last4:
                visa_text = f"{self.lang.get('visa')}: ****{visa_last4}"
                draw.text((width * scale // 2, y_pos), reshape_arabic(visa_text) if self.lang.current_lang == "ar" else visa_text, fill="black", font=font, anchor="mm")
                y_pos += 22 * scale

        custom_text = self.settings.get("receipt_custom_text", "")
        if custom_text:
            y_pos += 15 * scale
            draw.text((width * scale // 2, y_pos), reshape_arabic(custom_text) if self.lang.current_lang == "ar" else custom_text, fill="black", font=font_small, anchor="mm")
            y_pos += 22 * scale

        return_policy = self.settings.get("return_policy_text", "")
        if return_policy:
            y_pos += 15 * scale
            draw.text((width * scale // 2, y_pos), reshape_arabic(return_policy) if self.lang.current_lang == "ar" else return_policy, fill="black", font=font_small, anchor="mm")
            y_pos += 22 * scale

        if "thanks" in receipt_fields:
            y_pos += 20 * scale
            draw.text((width * scale // 2, y_pos), "=" * 30, fill="black", font=font, anchor="mm")
            y_pos += 25 * scale
            thanks_text = self.lang.get("thanks")
            draw.text((width * scale // 2, y_pos), reshape_arabic(thanks_text) if self.lang.current_lang == "ar" else thanks_text, fill="black", font=font_bold, anchor="mm")
            y_pos += 25 * scale
            draw.text((width * scale // 2, y_pos), reshape_arabic(store_name) if self.lang.current_lang == "ar" else store_name, fill="black", font=font, anchor="mm")

        img = img.resize((width, height), Image.Resampling.LANCZOS)
        return img

    def load_products(self):
        for item in self.products_tree.get_children():
            self.products_tree.delete(item)
        products = self.db.fetchall("SELECT barcode, id, name, price, quantity, status FROM products WHERE status = 'new' ORDER BY name")
        for p in products:
            status_display = self.lang.get(p[5]) if p[5] in ["new", "returned", "demo"] else p[5]
            # Color code low stock
            stock_alert = self.settings.get("stock_alert_threshold", 5)
            tag = ''
            if p[4] <= stock_alert:
                tag = 'low_stock'
            self.products_tree.insert("", "end", values=(p[0], p[1], p[2], p[3], p[4], status_display), tags=(tag,))
        self.products_tree.tag_configure('low_stock', background='#ffcccc')

    def search_products(self):
        search = self.search_entry.get()
        for item in self.products_tree.get_children():
            self.products_tree.delete(item)
        try:
            price_search = float(search)
            products = self.db.fetchall(
                "SELECT barcode, id, name, price, quantity, status FROM products WHERE (name LIKE ? OR barcode LIKE ? OR price = ?) AND status = 'new' ORDER BY name",
                (f"%{search}%", f"%{search}%", price_search)
            )
        except:
            products = self.db.fetchall(
                "SELECT barcode, id, name, price, quantity, status FROM products WHERE (name LIKE ? OR barcode LIKE ?) AND status = 'new' ORDER BY name",
                (f"%{search}%", f"%{search}%")
            )
        for p in products:
            status_display = self.lang.get(p[5]) if p[5] in ["new", "returned", "demo"] else p[5]
            stock_alert = self.settings.get("stock_alert_threshold", 5)
            tag = ''
            if p[4] <= stock_alert:
                tag = 'low_stock'
            self.products_tree.insert("", "end", values=(p[0], p[1], p[2], p[3], p[4], status_display), tags=(tag,))
        self.products_tree.tag_configure('low_stock', background='#ffcccc')

    def add_to_cart(self):
        selected = self.products_tree.selection()
        if not selected:
            messagebox.showwarning(self.lang.get("warning"), self.lang.get("select_product"))
            return

        item = self.products_tree.item(selected[0])
        barcode, product_id, name, price, stock, status = item["values"]
        qty = int(self.qty_spin.get())

        if qty > stock:
            messagebox.showerror(self.lang.get("error"), f"{self.lang.get('stock')}: {stock}")
            return

        for i, cart_item in enumerate(self.cart):
            if cart_item["product_id"] == product_id:
                new_qty = cart_item["qty"] + qty
                if new_qty > stock:
                    messagebox.showerror(self.lang.get("error"), f"{self.lang.get('stock')}: {stock}")
                    return
                self.cart[i]["qty"] = new_qty
                self.cart[i]["total"] = self.cart[i]["price"] * new_qty
                self.refresh_cart()
                self.calculate_total()
                return

        self.cart.append({
            "product_id": product_id,
            "name": name,
            "price": float(price),
            "qty": qty,
            "total": float(price) * qty
        })
        self.refresh_cart()
        self.calculate_total()

    def refresh_cart(self):
        for item in self.cart_tree.get_children():
            self.cart_tree.delete(item)
        for item in self.cart:
            self.cart_tree.insert("", "end", values=(item["name"], item["qty"], f"{item['price']:.2f}", f"{item['total']:.2f}", "❌"))

    def remove_from_cart(self):
        selected = self.cart_tree.selection()
        if selected:
            idx = self.cart_tree.index(selected[0])
            self.cart.pop(idx)
            self.refresh_cart()
            self.calculate_total()

    def clear_cart(self):
        self.cart = []
        self.refresh_cart()
        self.calculate_total()

    def calculate_total(self):
        subtotal = sum(item["total"] for item in self.cart)
        try:
            tax_percent = float(self.tax_entry.get() or 0)
        except:
            tax_percent = 0
        tax_amount = subtotal * (tax_percent / 100)
        after_tax = subtotal + tax_amount

        try:
            discount_percent = float(self.discount_entry.get() or 0)
        except:
            discount_percent = 0
        discount_amount = after_tax * (discount_percent / 100)
        final = after_tax - discount_amount

        self.subtotal_label.config(text=f"{self.lang.get('subtotal')}: {subtotal:.2f} {self.settings.get('currency')}")
        self.tax_amount_label.config(text=f"{self.lang.get('tax')} ({tax_percent}%): {tax_amount:.2f} {self.settings.get('currency')}")
        self.discount_amount_label.config(text=f"{self.lang.get('discount')} ({discount_percent}%): {discount_amount:.2f} {self.settings.get('currency')}")
        self.final_label.config(text=f"{self.lang.get('final_amount')}: {final:.2f} {self.settings.get('currency')}")

        return subtotal, tax_percent, tax_amount, discount_percent, discount_amount, final

    def load_customers_combo(self):
        customers = self.db.fetchall("SELECT id, name FROM customers ORDER BY name")
        self.customer_combo["values"] = [self.lang.get("cash")] + [f"{c[1]} (ID:{c[0]})" for c in customers]

    def add_new_customer_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title(self.lang.get("add") + " " + self.lang.get("customer"))
        dialog.geometry("400x350")
        dialog.transient(self.root)
        self.apply_background_to_dialog(dialog)

        tk.Label(dialog, text=self.lang.get("customer") + ":", font=("Arial", 11)).pack(pady=5)
        name_entry = tk.Entry(dialog, font=("Arial", 11), width=30)
        name_entry.pack()

        tk.Label(dialog, text=self.lang.get("phone") + ":", font=("Arial", 11)).pack(pady=5)
        phone_entry = tk.Entry(dialog, font=("Arial", 11), width=30)
        phone_entry.pack()

        tk.Label(dialog, text="البريد الإلكتروني:", font=("Arial", 11)).pack(pady=5)
        email_entry = tk.Entry(dialog, font=("Arial", 11), width=30)
        email_entry.pack()

        tk.Label(dialog, text="العنوان:", font=("Arial", 11)).pack(pady=5)
        address_entry = tk.Entry(dialog, font=("Arial", 11), width=30)
        address_entry.pack()

        def save():
            name = name_entry.get().strip()
            if not name:
                messagebox.showwarning(self.lang.get("warning"), self.lang.get("customer"))
                return
            self.db.execute(
                "INSERT INTO customers (name, phone, email, address, created_at) VALUES (?, ?, ?, ?, ?)",
                (name, phone_entry.get(), email_entry.get(), address_entry.get(), datetime.now().strftime("%Y-%m-%d %H:%M"))
            )
            self.load_customers_combo()
            dialog.destroy()
            messagebox.showinfo(self.lang.get("success"), self.lang.get("customer") + " " + self.lang.get("added"))

        tk.Button(dialog, text="💾 " + self.lang.get("save"), font=("Arial", 12), bg=self.colors["success"], fg="white",
                  bd=0, padx=20, pady=5, command=save).pack(pady=20)

    def update_customer_stars(self, customer_id, sale_amount):
        customer = self.db.fetchone("SELECT total_spent FROM customers WHERE id = ?", (customer_id,))
        if customer:
            total_spent = customer[0]
            stars = min(5, int(total_spent // 1000))
            self.db.execute("UPDATE customers SET stars = ? WHERE id = ?", (stars, customer_id))


    # ==================== Products Page ====================
    def show_products_page(self):
        self.clear_main_frame()

        header = tk.Label(self.main_frame, text="📦 " + self.lang.get("products"), font=("Arial", 20, "bold"), bg=self.colors["bg"], fg=self.colors["primary"])
        header.pack(pady=10)

        btn_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        btn_frame.pack(fill="x", padx=20, pady=5)

        tk.Button(btn_frame, text="➕ " + self.lang.get("add_product"), font=("Arial", 11), bg=self.colors["success"], fg="white",
                  bd=0, padx=15, pady=5, cursor="hand2", command=self.add_product_dialog).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(btn_frame, text="🗑️ " + self.lang.get("delete"), font=("Arial", 11), bg=self.colors["accent"], fg="white",
                  bd=0, padx=15, pady=5, cursor="hand2", command=self.delete_product).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(btn_frame, text="🔄 " + self.lang.get("convert_status"), font=("Arial", 11), bg=self.colors["warning"], fg="white",
                  bd=0, padx=15, pady=5, cursor="hand2", command=self.convert_product_status_dialog).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        search_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        search_frame.pack(fill="x", padx=20, pady=5)
        tk.Label(search_frame, text="🔍 " + self.lang.get("search") + ":", font=("Arial", 11), bg=self.colors["bg"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.prod_search = tk.Entry(search_frame, font=("Arial", 11), width=30)
        self.prod_search.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.prod_search.bind("<KeyRelease>", lambda e: self.load_products_table())

        # Low stock alert section
        alert_frame = tk.LabelFrame(self.main_frame, text="⚠️ " + self.lang.get("low_stock_alert"), font=("Arial", 12, "bold"), bg="#ffebee")
        alert_frame.pack(fill="x", padx=20, pady=5)

        self.low_stock_tree = ttk.Treeview(alert_frame, columns=("name", "qty", "min_stock"), show="headings", height=3)
        self.low_stock_tree.heading("name", text=self.lang.get("product_name"))
        self.low_stock_tree.heading("qty", text=self.lang.get("stock"))
        self.low_stock_tree.heading("min_stock", text=self.lang.get("min_stock"))
        self.low_stock_tree.pack(fill="x", padx=10, pady=5)
        self.load_low_stock_alert()

        table_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        table_frame.pack(fill="both", expand=True, padx=20, pady=10)

        self.prod_tree = ttk.Treeview(table_frame, columns=("barcode", "id", "name", "category", "cost", "price", "margin", "profit", "qty", "return_days", "status", "image"), show="headings", height=20)
        self.prod_tree.heading("barcode", text=self.lang.get("barcode"))
        self.prod_tree.heading("id", text="#")
        self.prod_tree.heading("name", text=self.lang.get("product_name"))
        self.prod_tree.heading("category", text=self.lang.get("category"))
        self.prod_tree.heading("cost", text=self.lang.get("cost_price"))
        self.prod_tree.heading("price", text=self.lang.get("price"))
        self.prod_tree.heading("margin", text=self.lang.get("profit_margin"))
        self.prod_tree.heading("profit", text=self.lang.get("profit_amount"))
        self.prod_tree.heading("qty", text=self.lang.get("stock"))
        self.prod_tree.heading("return_days", text=self.lang.get("return_period"))
        self.prod_tree.heading("status", text=self.lang.get("status"))
        self.prod_tree.heading("image", text=self.lang.get("product_image"))
        self.prod_tree.column("barcode", width=100)
        self.prod_tree.column("id", width=40)
        self.prod_tree.column("name", width=150)
        self.prod_tree.column("category", width=80)
        self.prod_tree.column("cost", width=80)
        self.prod_tree.column("price", width=80)
        self.prod_tree.column("margin", width=80)
        self.prod_tree.column("profit", width=80)
        self.prod_tree.column("qty", width=60)
        self.prod_tree.column("return_days", width=80)
        self.prod_tree.column("status", width=80)
        self.prod_tree.column("image", width=80)
        self.prod_tree.pack(fill="both", expand=True)
        self.prod_tree.bind("<Double-1>", lambda e: self.edit_product_dialog())

        self.load_products_table()

    def load_low_stock_alert(self):
        for item in self.low_stock_tree.get_children():
            self.low_stock_tree.delete(item)
        threshold = self.settings.get("stock_alert_threshold", 5)
        low_stock = self.db.fetchall(
            "SELECT name, quantity, min_stock_alert FROM products WHERE quantity <= ? AND status = 'new' ORDER BY quantity",
            (threshold,)
        )
        for p in low_stock:
            self.low_stock_tree.insert("", "end", values=(p[0], p[1], p[2] or threshold))

    def load_products_table(self):
        for item in self.prod_tree.get_children():
            self.prod_tree.delete(item)
        search = self.prod_search.get() if hasattr(self, 'prod_search') else ""
        products = self.db.fetchall(
            "SELECT barcode, id, name, category, cost_price, price, profit_margin, quantity, return_period, status, image_path FROM products WHERE name LIKE ? ORDER BY name",
            (f"%{search}%",)
        )
        for p in products:
            margin_display = f"{p[6]:.1f}%" if p[6] else "0%"
            profit_amount = (p[5] - p[4]) * p[7] if p[4] and p[5] else 0
            status_display = self.lang.get(p[9]) if p[9] in ["new", "returned", "demo"] else p[9]
            has_image = "✅" if p[10] and os.path.exists(p[10]) else "❌"
            stock_alert = self.settings.get("stock_alert_threshold", 5)
            tag = ''
            if p[7] <= stock_alert:
                tag = 'low_stock'
            self.prod_tree.insert("", "end", values=(p[0], p[1], p[2], p[3] or "", f"{p[4]:.2f}", f"{p[5]:.2f}", margin_display, f"{profit_amount:.2f}", p[7], f"{p[8]} {self.lang.get('days')}", status_display, has_image), tags=(tag,))
        self.prod_tree.tag_configure('low_stock', background='#ffcccc')

    def add_product_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title(self.lang.get("add_product"))
        dialog.geometry("500x650")
        dialog.transient(self.root)
        self.apply_background_to_dialog(dialog)

        # Product image
        self.temp_product_image = None
        self.product_image_label = tk.Label(dialog, text="📷 " + self.lang.get("product_image"), font=("Arial", 11))
        self.product_image_label.pack(pady=5)

        tk.Button(dialog, text="📁 " + self.lang.get("choose_image"), font=("Arial", 11), 
                 bg=self.colors["secondary"], fg="white", bd=0, padx=15, pady=5,
                 cursor="hand2", command=lambda: self.choose_product_image(dialog)).pack(pady=5)

        fields = [
            (self.lang.get("barcode") + ":", "barcode"),
            (self.lang.get("product_name") + ":", "name"),
            (self.lang.get("category") + ":", "category"),
            (self.lang.get("cost_price") + ":", "cost_price"),
            (self.lang.get("price") + ":", "price"),
            (self.lang.get("quantity") + ":", "qty"),
            ("الوصف:", "desc"),
        ]
        entries = {}
        for label, key in fields:
            tk.Label(dialog, text=label, font=("Arial", 11)).pack(pady=3)
            entry = tk.Entry(dialog, font=("Arial", 11), width=30)
            entry.pack()
            entries[key] = entry

        tk.Label(dialog, text=self.lang.get("return_period") + " (" + self.lang.get("days") + "):", font=("Arial", 11)).pack(pady=3)
        return_spin = tk.Spinbox(dialog, from_=1, to=365, width=10, font=("Arial", 11))
        return_spin.delete(0, "end")
        return_spin.insert(0, str(self.settings.get("return_period_default", 14)))
        return_spin.pack()

        tk.Label(dialog, text=self.lang.get("min_stock") + ":", font=("Arial", 11)).pack(pady=3)
        min_stock_spin = tk.Spinbox(dialog, from_=0, to=1000, width=10, font=("Arial", 11))
        min_stock_spin.delete(0, "end")
        min_stock_spin.insert(0, str(self.settings.get("stock_alert_threshold", 5)))
        min_stock_spin.pack()

        def save():
            try:
                cost = float(entries["cost_price"].get() or 0)
                price = float(entries["price"].get() or 0)
                margin = ((price - cost) / cost * 100) if cost > 0 else 0
                qty = int(entries["qty"].get())

                self.db.execute(
                    "INSERT INTO products (barcode, name, category, cost_price, price, quantity, description, return_period, profit_margin, status, image_path, min_stock_alert) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (entries["barcode"].get(), entries["name"].get(), entries["category"].get(), cost, price,
                     qty, entries["desc"].get(), int(return_spin.get()), margin, 'new', self.temp_product_image,
                     int(min_stock_spin.get()))
                )
                self.load_products_table()
                self.load_low_stock_alert()
                dialog.destroy()
                messagebox.showinfo(self.lang.get("success"), self.lang.get("product_added"))
            except Exception as e:
                messagebox.showerror(self.lang.get("error"), str(e))

        tk.Button(dialog, text="💾 " + self.lang.get("save"), font=("Arial", 12), bg=self.colors["success"], fg="white",
                  bd=0, padx=20, pady=5, command=save).pack(pady=15)

    def choose_product_image(self, dialog):
        file_path = filedialog.askopenfilename(filetypes=[("Image files", "*.png *.jpg *.jpeg *.gif *.bmp")])
        if file_path:
            self.temp_product_image = file_path
            try:
                img = Image.open(file_path)
                img = img.resize((100, 100))
                photo = ImageTk.PhotoImage(img)
                self.product_image_label.config(image=photo, text="")
                self.product_image_label.image = photo
            except:
                pass

    def edit_product_dialog(self):
        selected = self.prod_tree.selection()
        if not selected:
            messagebox.showwarning(self.lang.get("warning"), self.lang.get("select_product"))
            return
        product_id = self.prod_tree.item(selected[0])["values"][1]
        product = self.db.fetchone("SELECT * FROM products WHERE id = ?", (product_id,))
        if not product:
            return

        dialog = tk.Toplevel(self.root)
        dialog.title(self.lang.get("edit_product"))
        dialog.geometry("500x650")
        dialog.transient(self.root)
        self.apply_background_to_dialog(dialog)

        # Product image
        self.temp_product_image = product[11] if len(product) > 11 else None
        self.product_image_label = tk.Label(dialog, text="📷 " + self.lang.get("product_image"), font=("Arial", 11))
        self.product_image_label.pack(pady=5)

        if self.temp_product_image and os.path.exists(self.temp_product_image):
            try:
                img = Image.open(self.temp_product_image)
                img = img.resize((100, 100))
                photo = ImageTk.PhotoImage(img)
                self.product_image_label.config(image=photo, text="")
                self.product_image_label.image = photo
            except:
                pass

        tk.Button(dialog, text="📁 " + self.lang.get("choose_image"), font=("Arial", 11), 
                 bg=self.colors["secondary"], fg="white", bd=0, padx=15, pady=5,
                 cursor="hand2", command=lambda: self.choose_product_image(dialog)).pack(pady=5)

        fields = [
            (self.lang.get("barcode") + ":", "barcode", product[6] or ""),
            (self.lang.get("product_name") + ":", "name", product[1]),
            (self.lang.get("category") + ":", "category", product[2] or ""),
            (self.lang.get("cost_price") + ":", "cost_price", str(product[3] or 0)),
            (self.lang.get("price") + ":", "price", str(product[4])),
            (self.lang.get("quantity") + ":", "qty", str(product[5])),
            ("الوصف:", "desc", product[7] or "")
        ]
        entries = {}
        for label, key, val in fields:
            tk.Label(dialog, text=label, font=("Arial", 11)).pack(pady=3)
            entry = tk.Entry(dialog, font=("Arial", 11), width=30)
            entry.insert(0, val)
            entry.pack()
            entries[key] = entry

        tk.Label(dialog, text=self.lang.get("return_period") + " (" + self.lang.get("days") + "):", font=("Arial", 11)).pack(pady=3)
        return_spin = tk.Spinbox(dialog, from_=1, to=365, width=10, font=("Arial", 11))
        return_spin.delete(0, "end")
        return_spin.insert(0, str(product[8] or 14))
        return_spin.pack()

        tk.Label(dialog, text=self.lang.get("min_stock") + ":", font=("Arial", 11)).pack(pady=3)
        min_stock_spin = tk.Spinbox(dialog, from_=0, to=1000, width=10, font=("Arial", 11))
        min_stock_spin.delete(0, "end")
        min_stock_spin.insert(0, str(product[12] if len(product) > 12 and product[12] else self.settings.get("stock_alert_threshold", 5)))
        min_stock_spin.pack()

        def save():
            try:
                cost = float(entries["cost_price"].get() or 0)
                price = float(entries["price"].get() or 0)
                margin = ((price - cost) / cost * 100) if cost > 0 else 0

                self.db.execute(
                    "UPDATE products SET barcode=?, name=?, category=?, cost_price=?, price=?, quantity=?, description=?, return_period=?, profit_margin=?, image_path=?, min_stock_alert=? WHERE id=?",
                    (entries["barcode"].get(), entries["name"].get(), entries["category"].get(), cost, price,
                     int(entries["qty"].get()), entries["desc"].get(), int(return_spin.get()), margin, 
                     self.temp_product_image, int(min_stock_spin.get()), product_id)
                )
                self.load_products_table()
                self.load_low_stock_alert()
                dialog.destroy()
                messagebox.showinfo(self.lang.get("success"), self.lang.get("product_updated"))
            except Exception as e:
                messagebox.showerror(self.lang.get("error"), str(e))

        tk.Button(dialog, text="💾 " + self.lang.get("save"), font=("Arial", 12), bg=self.colors["success"], fg="white",
                  bd=0, padx=20, pady=5, command=save).pack(pady=15)

    def delete_product(self):
        selected = self.prod_tree.selection()
        if not selected:
            messagebox.showwarning(self.lang.get("warning"), self.lang.get("select_product"))
            return
        product_id = self.prod_tree.item(selected[0])["values"][1]
        if messagebox.askyesno(self.lang.get("confirm"), self.lang.get("confirm_delete")):
            self.db.execute("DELETE FROM products WHERE id = ?", (product_id,))
            self.load_products_table()
            self.load_low_stock_alert()

    def convert_product_status_dialog(self):
        selected = self.prod_tree.selection()
        if not selected:
            messagebox.showwarning(self.lang.get("warning"), self.lang.get("select_product"))
            return
        product_id = self.prod_tree.item(selected[0])["values"][1]
        product = self.db.fetchone("SELECT name, status FROM products WHERE id = ?", (product_id,))
        if not product:
            return

        dialog = tk.Toplevel(self.root)
        dialog.title(self.lang.get("convert_status"))
        dialog.geometry("400x300")
        dialog.transient(self.root)
        self.apply_background_to_dialog(dialog)

        tk.Label(dialog, text=f"{self.lang.get('product_name')}: {product[0]}", font=("Arial", 12, "bold")).pack(pady=10)
        tk.Label(dialog, text=f"{self.lang.get('current_status')}: {self.lang.get(product[1]) if product[1] in ['new', 'returned', 'demo'] else product[1]}", font=("Arial", 11)).pack(pady=5)

        tk.Label(dialog, text=self.lang.get("new_status") + ":", font=("Arial", 11)).pack(pady=5)
        status_var = tk.StringVar(value=product[1])
        status_combo = ttk.Combobox(dialog, textvariable=status_var, values=["new", "returned", "demo"], font=("Arial", 11), state="readonly")
        status_combo.pack()

        def convert():
            new_status = status_var.get()
            if new_status == product[1]:
                dialog.destroy()
                return

            # If converting to new, add to available quantity
            # If converting from new, remove from available quantity
            if product[1] == "new" and new_status != "new":
                # Moving from new to other status - reduce available stock
                pass  # Quantity stays the same but status changes
            elif product[1] != "new" and new_status == "new":
                # Moving to new - now available for sale
                pass

            self.db.execute("UPDATE products SET status = ? WHERE id = ?", (new_status, product_id))
            self.load_products_table()
            dialog.destroy()
            messagebox.showinfo(self.lang.get("success"), f"{self.lang.get('status')}: {self.lang.get(new_status)}")

        tk.Button(dialog, text="💾 " + self.lang.get("save"), font=("Arial", 12), bg=self.colors["success"], fg="white",
                  bd=0, padx=20, pady=5, command=convert).pack(pady=20)


    # ==================== Customers Page ====================
    def show_customers_page(self):
        self.clear_main_frame()

        header = tk.Label(self.main_frame, text="👥 " + self.lang.get("customers"), font=("Arial", 20, "bold"), bg=self.colors["bg"], fg=self.colors["primary"])
        header.pack(pady=10)

        btn_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        btn_frame.pack(fill="x", padx=20, pady=5)

        tk.Button(btn_frame, text="➕ " + self.lang.get("add") + " " + self.lang.get("customer"), font=("Arial", 11), bg=self.colors["success"], fg="white",
                  bd=0, padx=15, pady=5, cursor="hand2", command=self.add_customer_page_dialog).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        search_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        search_frame.pack(fill="x", padx=20, pady=5)
        tk.Label(search_frame, text="🔍 " + self.lang.get("search") + ":", font=("Arial", 11), bg=self.colors["bg"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.cust_search = tk.Entry(search_frame, font=("Arial", 11), width=30)
        self.cust_search.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.cust_search.bind("<KeyRelease>", lambda e: self.load_customers_table())

        table_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        table_frame.pack(fill="both", expand=True, padx=20, pady=10)

        self.cust_tree = ttk.Treeview(table_frame, columns=("id", "name", "phone", "spent", "orders", "stars"), show="headings", height=20)
        self.cust_tree.heading("id", text="#")
        self.cust_tree.heading("name", text=self.lang.get("customer"))
        self.cust_tree.heading("phone", text=self.lang.get("phone"))
        self.cust_tree.heading("spent", text=self.lang.get("total"))
        self.cust_tree.heading("orders", text=self.lang.get("orders"))
        self.cust_tree.heading("stars", text="⭐ " + self.lang.get("stars"))
        self.cust_tree.pack(fill="both", expand=True)
        self.cust_tree.bind("<Double-1>", lambda e: self.edit_customer_dialog())

        self.load_customers_table()

    def add_customer_page_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title(self.lang.get("add") + " " + self.lang.get("customer"))
        dialog.geometry("450x400")
        dialog.transient(self.root)
        self.apply_background_to_dialog(dialog)

        tk.Label(dialog, text=self.lang.get("customer") + ":", font=("Arial", 11)).pack(pady=5)
        name_entry = tk.Entry(dialog, font=("Arial", 11), width=35)
        name_entry.pack()

        tk.Label(dialog, text=self.lang.get("phone") + ":", font=("Arial", 11)).pack(pady=5)
        phone_entry = tk.Entry(dialog, font=("Arial", 11), width=35)
        phone_entry.pack()

        tk.Label(dialog, text="البريد الإلكتروني:", font=("Arial", 11)).pack(pady=5)
        email_entry = tk.Entry(dialog, font=("Arial", 11), width=35)
        email_entry.pack()

        tk.Label(dialog, text="العنوان:", font=("Arial", 11)).pack(pady=5)
        address_entry = tk.Entry(dialog, font=("Arial", 11), width=35)
        address_entry.pack()

        def save():
            name = name_entry.get().strip()
            if not name:
                messagebox.showwarning(self.lang.get("warning"), self.lang.get("customer"))
                return
            self.db.execute(
                "INSERT INTO customers (name, phone, email, address, created_at) VALUES (?, ?, ?, ?, ?)",
                (name, phone_entry.get(), email_entry.get(), address_entry.get(), datetime.now().strftime("%Y-%m-%d %H:%M"))
            )
            self.load_customers_table()
            dialog.destroy()
            messagebox.showinfo(self.lang.get("success"), self.lang.get("customer") + " " + self.lang.get("added"))

        tk.Button(dialog, text="💾 " + self.lang.get("save"), font=("Arial", 12), bg=self.colors["success"], fg="white",
                  bd=0, padx=20, pady=5, command=save).pack(pady=20)

    def edit_customer_dialog(self):
        selected = self.cust_tree.selection()
        if not selected:
            messagebox.showwarning(self.lang.get("warning"), self.lang.get("select_customer"))
            return
        customer_id = self.cust_tree.item(selected[0])["values"][0]
        customer = self.db.fetchone("SELECT * FROM customers WHERE id = ?", (customer_id,))
        if not customer:
            return

        dialog = tk.Toplevel(self.root)
        dialog.title(self.lang.get("edit") + " " + self.lang.get("customer"))
        dialog.geometry("450x400")
        dialog.transient(self.root)
        self.apply_background_to_dialog(dialog)

        tk.Label(dialog, text=self.lang.get("customer") + ":", font=("Arial", 11)).pack(pady=5)
        name_entry = tk.Entry(dialog, font=("Arial", 11), width=35)
        name_entry.insert(0, customer[1])
        name_entry.pack()

        tk.Label(dialog, text=self.lang.get("phone") + ":", font=("Arial", 11)).pack(pady=5)
        phone_entry = tk.Entry(dialog, font=("Arial", 11), width=35)
        phone_entry.insert(0, customer[2] or "")
        phone_entry.pack()

        tk.Label(dialog, text="البريد الإلكتروني:", font=("Arial", 11)).pack(pady=5)
        email_entry = tk.Entry(dialog, font=("Arial", 11), width=35)
        email_entry.insert(0, customer[3] or "")
        email_entry.pack()

        tk.Label(dialog, text="العنوان:", font=("Arial", 11)).pack(pady=5)
        address_entry = tk.Entry(dialog, font=("Arial", 11), width=35)
        address_entry.insert(0, customer[4] or "")
        address_entry.pack()

        def save():
            name = name_entry.get().strip()
            if not name:
                messagebox.showwarning(self.lang.get("warning"), self.lang.get("customer"))
                return
            self.db.execute(
                "UPDATE customers SET name=?, phone=?, email=?, address=? WHERE id=?",
                (name, phone_entry.get(), email_entry.get(), address_entry.get(), customer_id)
            )
            self.load_customers_table()
            dialog.destroy()
            messagebox.showinfo(self.lang.get("success"), self.lang.get("customer") + " " + self.lang.get("updated"))

        tk.Button(dialog, text="💾 " + self.lang.get("save"), font=("Arial", 12), bg=self.colors["success"], fg="white",
                  bd=0, padx=20, pady=5, command=save).pack(pady=20)

    def load_customers_table(self):
        for item in self.cust_tree.get_children():
            self.cust_tree.delete(item)
        search = self.cust_search.get() if hasattr(self, 'cust_search') else ""
        customers = self.db.fetchall(
            "SELECT id, name, phone, total_spent, total_orders, stars FROM customers WHERE name LIKE ? ORDER BY total_spent DESC",
            (f"%{search}%",)
        )
        for c in customers:
            stars_display = "⭐" * c[5] + "☆" * (5 - c[5])
            self.cust_tree.insert("", "end", values=(c[0], c[1], c[2], f"{c[3]:.2f}", c[4], stars_display))

    # ==================== Inventory Page ====================
    def show_inventory_page(self):
        self.clear_main_frame()

        header = tk.Label(self.main_frame, text="📋 " + self.lang.get("inventory"), font=("Arial", 20, "bold"), bg=self.colors["bg"], fg=self.colors["primary"])
        header.pack(pady=10)

        # Header info frame
        info_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        info_frame.pack(fill="x", padx=20, pady=5)

        # Store name and logo
        logo_label = tk.Label(info_frame, bg=self.colors["bg"])
        logo_label.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=10)
        logo_path = self.settings.get("store_logo")
        if logo_path and os.path.exists(logo_path):
            try:
                img = Image.open(logo_path)
                img = img.resize((60, 60))
                photo = ImageTk.PhotoImage(img)
                logo_label.config(image=photo)
                logo_label.image = photo
            except:
                logo_label.config(text="🖥️", font=("Arial", 30))
        else:
            logo_label.config(text="🖥️", font=("Arial", 30))

        store_label = tk.Label(info_frame, text=self.settings.get("store_name", self.lang.get("store_name")),
                              font=("Arial", 16, "bold"), bg=self.colors["bg"], fg=self.colors["primary"])
        store_label.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=10)

        # Date, time, user
        now = datetime.now()
        date_label = tk.Label(info_frame, text=f"{self.lang.get('date')}: {now.strftime('%Y-%m-%d')} | {self.lang.get('time')}: {now.strftime('%H:%M:%S')}",
                             font=("Arial", 12), bg=self.colors["bg"], fg=self.colors["text"])
        date_label.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=10)

        user_label = tk.Label(info_frame, text=f"{self.lang.get('user')}: {self.current_user.get('full_name', '')}",
                             font=("Arial", 12), bg=self.colors["bg"], fg=self.colors["text"])
        user_label.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=10)

        # Inventory table
        table_frame = tk.LabelFrame(self.main_frame, text=self.lang.get("inventory_page"), font=("Arial", 14, "bold"), bg=self.colors["white"])
        table_frame.pack(fill="both", expand=True, padx=20, pady=10)

        self.inventory_tree = ttk.Treeview(table_frame, columns=("code", "name", "qty", "status"), show="headings", height=20)
        self.inventory_tree.heading("code", text=self.lang.get("product_code"))
        self.inventory_tree.heading("name", text=self.lang.get("product_name"))
        self.inventory_tree.heading("qty", text=self.lang.get("total_available"))
        self.inventory_tree.heading("status", text=self.lang.get("status"))
        self.inventory_tree.column("code", width=100)
        self.inventory_tree.column("name", width=250)
        self.inventory_tree.column("qty", width=120)
        self.inventory_tree.column("status", width=100)
        self.inventory_tree.pack(fill="both", expand=True, padx=10, pady=5)

        self.load_inventory_table()

        # Total products
        total_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        total_frame.pack(fill="x", padx=20, pady=5)

        total_products = self.db.fetchone("SELECT COUNT(*) FROM products")[0]
        total_qty = self.db.fetchone("SELECT COALESCE(SUM(quantity), 0) FROM products WHERE status = 'new'")[0]

        self.total_label = tk.Label(total_frame, text=f"{self.lang.get('total_products')}: {total_products} | {self.lang.get('total_available')}: {total_qty}",
                                   font=("Arial", 14, "bold"), bg=self.colors["bg"], fg=self.colors["primary"])
        self.total_label.pack()

        # Comments and signature
        comments_frame = tk.LabelFrame(self.main_frame, text=self.lang.get("comments"), font=("Arial", 12, "bold"), bg=self.colors["white"])
        comments_frame.pack(fill="x", padx=20, pady=5)

        self.inventory_comments = tk.Text(comments_frame, font=("Arial", 11), height=3, width=80)
        self.inventory_comments.pack(padx=10, pady=5)

        signature_frame = tk.LabelFrame(self.main_frame, text=self.lang.get("signature") + " - " + self.lang.get("inventory_officer"), 
                                       font=("Arial", 12, "bold"), bg=self.colors["white"])
        signature_frame.pack(fill="x", padx=20, pady=5)

        self.inventory_signature = tk.Entry(signature_frame, font=("Arial", 11), width=40)
        self.inventory_signature.pack(padx=10, pady=5)

        # Buttons
        btn_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        btn_frame.pack(fill="x", padx=20, pady=10)

        tk.Button(btn_frame, text="🖨️ " + self.lang.get("print"), font=("Arial", 12, "bold"), bg=self.colors["success"], fg="white",
                  bd=0, padx=20, pady=10, cursor="hand2", command=self.print_inventory).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(btn_frame, text="💾 " + self.lang.get("save_receipt"), font=("Arial", 11), bg=self.colors["secondary"], fg="white",
                  bd=0, padx=15, pady=8, cursor="hand2", command=self.save_inventory_image).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(btn_frame, text="📄 " + self.lang.get("export_pdf"), font=("Arial", 11), bg=self.colors["warning"], fg="white",
                  bd=0, padx=15, pady=8, cursor="hand2", command=self.save_inventory_pdf).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

    def load_inventory_table(self):
        for item in self.inventory_tree.get_children():
            self.inventory_tree.delete(item)
        products = self.db.fetchall("SELECT barcode, name, quantity, status FROM products ORDER BY name")
        for p in products:
            status_display = self.lang.get(p[3]) if p[3] in ["new", "returned", "demo"] else p[3]
            self.inventory_tree.insert("", "end", values=(p[0] or "N/A", p[1], p[2], status_display))

    def create_inventory_image(self):
        width = 800
        row_height = 30
        products = self.db.fetchall("SELECT barcode, name, quantity, status FROM products ORDER BY name")
        total_rows = len(products) + 15  # Header + rows + summary
        height = max(600, total_rows * row_height)
        scale = 2

        img = Image.new("RGB", (width * scale, height * scale), "white")
        draw = ImageDraw.Draw(img)

        try:
            font_paths = [
                "arial.ttf", "Arial.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/System/Library/Fonts/Helvetica.ttc",
                "C:/Windows/Fonts/arial.ttf",
                "C:/Windows/Fonts/tahoma.ttf"
            ]
            font = None; font_bold = None; font_title = None; font_small = None
            for fp in font_paths:
                if os.path.exists(fp):
                    try:
                        font = ImageFont.truetype(fp, 14 * scale)
                        font_bold = ImageFont.truetype(fp, 16 * scale)
                        font_title = ImageFont.truetype(fp, 20 * scale)
                        font_small = ImageFont.truetype(fp, 12 * scale)
                        break
                    except:
                        continue
            if font is None:
                font = ImageFont.load_default()
                font_bold = ImageFont.load_default()
                font_title = ImageFont.load_default()
                font_small = ImageFont.load_default()
        except:
            font = ImageFont.load_default()
            font_bold = ImageFont.load_default()
            font_title = ImageFont.load_default()
            font_small = ImageFont.load_default()

        y_pos = 20 * scale

        # Store name
        store_name = self.settings.get("store_name", self.lang.get("store_name"))
        draw.text((width * scale // 2, y_pos), reshape_arabic(store_name) if self.lang.current_lang == "ar" else store_name, fill="black", font=font_title, anchor="mm")
        y_pos += 40 * scale

        # Logo
        logo_path = self.settings.get("store_logo")
        if logo_path and os.path.exists(logo_path):
            try:
                logo = Image.open(logo_path)
                logo = logo.resize((60 * scale, 60 * scale))
                img.paste(logo, ((width * scale - 60 * scale) // 2, y_pos))
                y_pos += 70 * scale
            except:
                pass

        # Title
        title = self.lang.get("inventory_page")
        draw.text((width * scale // 2, y_pos), reshape_arabic(title) if self.lang.current_lang == "ar" else title, fill="black", font=font_bold, anchor="mm")
        y_pos += 30 * scale

        # Date, time, user
        now = datetime.now()
        info_text = f"{self.lang.get('date')}: {now.strftime('%Y-%m-%d')} | {self.lang.get('time')}: {now.strftime('%H:%M:%S')} | {self.lang.get('user')}: {self.current_user.get('full_name', '')}"
        draw.text((width * scale // 2, y_pos), reshape_arabic(info_text) if self.lang.current_lang == "ar" else info_text, fill="black", font=font_small, anchor="mm")
        y_pos += 30 * scale

        draw.text((width * scale // 2, y_pos), "=" * 50, fill="black", font=font, anchor="mm")
        y_pos += 25 * scale

        # Table headers
        headers = [self.lang.get("product_code"), self.lang.get("product_name"), self.lang.get("total_available"), self.lang.get("status")]
        col_widths = [150, 300, 150, 150]
        x_positions = [20 * scale]
        for w in col_widths[:-1]:
            x_positions.append(x_positions[-1] + w * scale)

        for i, header in enumerate(headers):
            draw.text((x_positions[i] + col_widths[i] * scale // 2, y_pos), 
                     reshape_arabic(header) if self.lang.current_lang == "ar" else header, 
                     fill="black", font=font_bold, anchor="mm")
        y_pos += 25 * scale

        draw.text((width * scale // 2, y_pos), "=" * 50, fill="black", font=font, anchor="mm")
        y_pos += 20 * scale

        # Table rows
        total_qty = 0
        for p in products:
            status_display = self.lang.get(p[3]) if p[3] in ["new", "returned", "demo"] else p[3]
            values = [p[0] or "N/A", p[1], str(p[2]), status_display]
            for i, val in enumerate(values):
                draw.text((x_positions[i] + col_widths[i] * scale // 2, y_pos), 
                         reshape_arabic(val) if self.lang.current_lang == "ar" else val, 
                         fill="black", font=font, anchor="mm")
            y_pos += 22 * scale
            total_qty += p[2]

        y_pos += 10 * scale
        draw.text((width * scale // 2, y_pos), "=" * 50, fill="black", font=font, anchor="mm")
        y_pos += 25 * scale

        # Summary
        total_products = len(products)
        summary_text = f"{self.lang.get('total_products')}: {total_products} | {self.lang.get('total_available')}: {total_qty}"
        draw.text((width * scale // 2, y_pos), reshape_arabic(summary_text) if self.lang.current_lang == "ar" else summary_text, fill="black", font=font_bold, anchor="mm")
        y_pos += 30 * scale

        # Comments
        comments = self.inventory_comments.get("1.0", "end-1c").strip()
        if comments:
            y_pos += 15 * scale
            draw.text((width * scale // 2, y_pos), reshape_arabic(f"{self.lang.get('comments')}: {comments}") if self.lang.current_lang == "ar" else f"{self.lang.get('comments')}: {comments}", fill="black", font=font_small, anchor="mm")
            y_pos += 25 * scale

        # Signature
        signature = self.inventory_signature.get().strip()
        if signature:
            y_pos += 15 * scale
            sig_text = f"{self.lang.get('signature')}: {signature}"
            draw.text((width * scale // 2, y_pos), reshape_arabic(sig_text) if self.lang.current_lang == "ar" else sig_text, fill="black", font=font, anchor="mm")
            y_pos += 25 * scale

        draw.text((width * scale // 2, y_pos), "=" * 50, fill="black", font=font, anchor="mm")
        y_pos += 25 * scale
        thanks = self.lang.get("thanks")
        draw.text((width * scale // 2, y_pos), reshape_arabic(thanks) if self.lang.current_lang == "ar" else thanks, fill="black", font=font_bold, anchor="mm")

        img = img.resize((width, height), Image.Resampling.LANCZOS)
        return img

    def print_inventory(self):
        try:
            receipt_img = self.create_inventory_image()
            self.print_receipt(receipt_img, self.get_available_printers()[0])
            messagebox.showinfo(self.lang.get("success"), self.lang.get("print_receipt"))
        except Exception as e:
            messagebox.showerror(self.lang.get("error"), str(e))

    def save_inventory_image(self):
        try:
            receipt_img = self.create_inventory_image()
            filename = f"inventory_{datetime.now().strftime('%Y%m%d_%H%M')}.png"
            receipt_img.save(filename, "PNG", dpi=(300, 300))
            messagebox.showinfo(self.lang.get("success"), f"{self.lang.get('save_receipt')}: {filename}")
        except Exception as e:
            messagebox.showerror(self.lang.get("error"), str(e))

    def save_inventory_pdf(self):
        try:
            receipt_img = self.create_inventory_image()
            filename = f"inventory_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
            receipt_img.convert("RGB").save(filename, "PDF", resolution=300.0)
            messagebox.showinfo(self.lang.get("success"), f"PDF: {filename}")
        except Exception as e:
            messagebox.showerror(self.lang.get("error"), str(e))


    # ==================== Returns Page ====================
    def show_returns_page(self):
        self.clear_main_frame()

        header = tk.Label(self.main_frame, text="🔄 " + self.lang.get("returns"), font=("Arial", 20, "bold"), bg=self.colors["bg"], fg=self.colors["primary"])
        header.pack(pady=10)

        # Search by date range and invoice
        search_frame = tk.LabelFrame(self.main_frame, text=self.lang.get("search_invoice"), font=("Arial", 12, "bold"), bg=self.colors["white"])
        search_frame.pack(fill="x", padx=20, pady=5)

        tk.Label(search_frame, text=self.lang.get("from_date") + ":", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.return_from_date = tk.Entry(search_frame, font=("Arial", 11), width=12)
        self.return_from_date.insert(0, (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d"))
        self.return_from_date.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        tk.Label(search_frame, text=self.lang.get("to_date") + ":", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.return_to_date = tk.Entry(search_frame, font=("Arial", 11), width=12)
        self.return_to_date.insert(0, datetime.now().strftime("%Y-%m-%d"))
        self.return_to_date.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        tk.Label(search_frame, text=self.lang.get("invoice_number") + ":", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.return_search = tk.Entry(search_frame, font=("Arial", 11), width=20)
        self.return_search.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(search_frame, text="🔍 " + self.lang.get("search"), font=("Arial", 11), bg=self.colors["secondary"], fg="white",
                  bd=0, padx=15, pady=3, cursor="hand2", command=self.search_sale_for_return).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=10)

        # Sales list in date range
        sales_frame = tk.LabelFrame(self.main_frame, text="الفواتير في الفترة", font=("Arial", 12, "bold"), bg=self.colors["white"])
        sales_frame.pack(fill="x", padx=20, pady=5)

        self.sales_list_tree = ttk.Treeview(sales_frame, columns=("id", "invoice", "date", "customer", "amount", "status"), show="headings", height=6)
        self.sales_list_tree.heading("id", text="#")
        self.sales_list_tree.heading("invoice", text=self.lang.get("invoice_number"))
        self.sales_list_tree.heading("date", text=self.lang.get("date"))
        self.sales_list_tree.heading("customer", text=self.lang.get("customer"))
        self.sales_list_tree.heading("amount", text=self.lang.get("amount"))
        self.sales_list_tree.heading("status", text=self.lang.get("status"))
        self.sales_list_tree.pack(fill="x", padx=10, pady=5)
        self.sales_list_tree.bind("<Double-1>", lambda e: self.select_sale_for_return())

        # Sale details
        self.sale_details_frame = tk.LabelFrame(self.main_frame, text="تفاصيل الفاتورة", font=("Arial", 12, "bold"), bg=self.colors["white"])
        self.sale_details_frame.pack(fill="x", padx=20, pady=5)

        self.sale_info_label = tk.Label(self.sale_details_frame, text="ابحث عن فاتورة لعرض التفاصيل", 
                                       font=("Arial", 12), bg=self.colors["white"], fg="gray")
        self.sale_info_label.pack(pady=10)

        # Items to return
        self.return_items_frame = tk.LabelFrame(self.main_frame, text="المنتجات المتاحة للإرجاع", font=("Arial", 12, "bold"), bg=self.colors["white"])
        self.return_items_frame.pack(fill="both", expand=True, padx=20, pady=5)

        self.return_tree = ttk.Treeview(self.return_items_frame, 
                                       columns=("item_id", "name", "qty", "price", "returned", "return_qty", "eligible"), 
                                       show="headings", height=8)
        self.return_tree.heading("item_id", text="#")
        self.return_tree.heading("name", text=self.lang.get("product_name"))
        self.return_tree.heading("qty", text=self.lang.get("qty"))
        self.return_tree.heading("price", text=self.lang.get("price"))
        self.return_tree.heading("returned", text=self.lang.get("returned_qty"))
        self.return_tree.heading("return_qty", text="كمية الإرجاع")
        self.return_tree.heading("eligible", text=self.lang.get("status"))
        self.return_tree.column("item_id", width=40)
        self.return_tree.column("name", width=150)
        self.return_tree.column("qty", width=80)
        self.return_tree.column("price", width=80)
        self.return_tree.column("returned", width=80)
        self.return_tree.column("return_qty", width=100)
        self.return_tree.column("eligible", width=100)
        self.return_tree.pack(fill="both", expand=True, padx=10, pady=5)

        # Return type and reason
        self.return_type_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        self.return_type_frame.pack(fill="x", padx=20, pady=5)

        tk.Label(self.return_type_frame, text=self.lang.get("return_type") + ":", font=("Arial", 11), bg=self.colors["bg"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.return_type_var = tk.StringVar(value="partial")
        tk.Radiobutton(self.return_type_frame, text=self.lang.get("partial_return"), variable=self.return_type_var, 
                      value="partial", font=("Arial", 11), bg=self.colors["bg"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Radiobutton(self.return_type_frame, text=self.lang.get("full_return"), variable=self.return_type_var, 
                      value="full", font=("Arial", 11), bg=self.colors["bg"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        tk.Label(self.return_type_frame, text=self.lang.get("return_reason") + ":", font=("Arial", 11), bg=self.colors["bg"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=20)
        self.return_reason = tk.Entry(self.return_type_frame, font=("Arial", 11), width=30)
        self.return_reason.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        # Return button
        tk.Button(self.main_frame, text="🔄 " + self.lang.get("process_return"), font=("Arial", 14, "bold"), 
                 bg=self.colors["accent"], fg="white", bd=0, padx=30, pady=10,
                 cursor="hand2", command=self.process_return).pack(pady=20)

        # Returns history
        history_frame = tk.LabelFrame(self.main_frame, text="سجل المرتجعات التفصيلي", font=("Arial", 12, "bold"), bg=self.colors["white"])
        history_frame.pack(fill="both", expand=True, padx=20, pady=5)

        self.returns_history_tree = ttk.Treeview(history_frame, 
                                                columns=("return_num", "sale_id", "invoice", "product", "product_id", "qty", "refund", "type", "reason", "returned_by", "sale_date", "return_date"), 
                                                show="headings", height=8)
        self.returns_history_tree.heading("return_num", text=self.lang.get("return_number"))
        self.returns_history_tree.heading("sale_id", text="رقم الفاتورة")
        self.returns_history_tree.heading("invoice", text=self.lang.get("invoice_number"))
        self.returns_history_tree.heading("product", text=self.lang.get("product_name"))
        self.returns_history_tree.heading("product_id", text=self.lang.get("product_code"))
        self.returns_history_tree.heading("qty", text=self.lang.get("qty"))
        self.returns_history_tree.heading("refund", text=self.lang.get("refund"))
        self.returns_history_tree.heading("type", text=self.lang.get("return_type"))
        self.returns_history_tree.heading("reason", text=self.lang.get("return_reason"))
        self.returns_history_tree.heading("returned_by", text=self.lang.get("returned_by"))
        self.returns_history_tree.heading("sale_date", text=self.lang.get("sale_date"))
        self.returns_history_tree.heading("return_date", text=self.lang.get("return_date"))
        self.returns_history_tree.pack(fill="both", expand=True, padx=10, pady=5)

        self.load_returns_history()
        self.current_sale_for_return = None
        self.load_sales_list()

    def load_sales_list(self):
        for item in self.sales_list_tree.get_children():
            self.sales_list_tree.delete(item)
        from_date = self.return_from_date.get()
        to_date = self.return_to_date.get()
        sales = self.db.fetchall(
            "SELECT id, invoice_number, date, customer_name, final_amount, return_status FROM sales WHERE date BETWEEN ? AND ? ORDER BY date DESC",
            (from_date, to_date)
        )
        for s in sales:
            status_display = self.lang.get(s[5]) if s[5] in ['active', 'returned_full', 'returned_partial'] else s[5]
            self.sales_list_tree.insert("", "end", values=(s[0], s[1], s[2], s[3] or self.lang.get("cash"), f"{s[4]:.2f}", status_display))

    def select_sale_for_return(self):
        selected = self.sales_list_tree.selection()
        if not selected:
            return
        sale_id = self.sales_list_tree.item(selected[0])["values"][0]
        self.search_sale_for_return_by_id(sale_id)

    def search_sale_for_return(self):
        search = self.return_search.get().strip()
        if not search:
            self.load_sales_list()
            return

        # Search by invoice number (full or partial)
        if search.startswith("INV-"):
            sale = self.db.fetchone("SELECT id FROM sales WHERE invoice_number = ?", (search,))
        else:
            # Search partial number
            sale = self.db.fetchone("SELECT id FROM sales WHERE invoice_number LIKE ? ORDER BY id DESC LIMIT 1", (f"%-{search}",))

        if not sale:
            messagebox.showwarning(self.lang.get("warning"), self.lang.get("invoice_not_found"))
            return

        self.search_sale_for_return_by_id(sale[0])

    def search_sale_for_return_by_id(self, sale_id):
        sale = self.db.fetchone("SELECT * FROM sales WHERE id = ?", (sale_id,))
        if not sale:
            messagebox.showwarning(self.lang.get("warning"), self.lang.get("invoice_not_found"))
            return

        self.current_sale_for_return = sale

        sale_date = datetime.strptime(sale[13], "%Y-%m-%d")
        days_passed = (datetime.now() - sale_date).days

        items = self.db.fetchall("SELECT * FROM sale_items WHERE sale_id = ?", (sale[0],))

        self.sale_info_label.config(
            text=f"{self.lang.get('invoice')}: {sale[1]} | {self.lang.get('customer')}: {sale[10] or self.lang.get('cash')} | {self.lang.get('date')}: {sale[13]} | {self.lang.get('total')}: {sale[8]:.2f} {self.settings.get('currency')}",
            fg=self.colors["primary"]
        )

        for item in self.return_tree.get_children():
            self.return_tree.delete(item)

        for item in items:
            product = self.db.fetchone("SELECT return_period FROM products WHERE id = ?", (item[2],))
            return_period = product[0] if product else 14
            is_eligible = days_passed <= return_period
            remaining_qty = item[4] - (item[7] or 0)

            if remaining_qty > 0 and is_eligible:
                self.return_tree.insert("", "end", values=(item[0], item[3], remaining_qty, f"{item[5]:.2f}", item[7] or 0, "1", self.lang.get("elgible_for_return")))
            elif remaining_qty > 0:
                self.return_tree.insert("", "end", values=(item[0], item[3], remaining_qty, f"{item[5]:.2f}", item[7] or 0, "0", f"⚠️ {days_passed} {self.lang.get('days')}"))

    def process_return(self):
        if not self.current_sale_for_return:
            messagebox.showwarning(self.lang.get("warning"), self.lang.get("select_invoice"))
            return

        sale_id = self.current_sale_for_return[0]
        return_type = self.return_type_var.get()
        reason = self.return_reason.get().strip()

        selected = self.return_tree.selection()
        if not selected:
            messagebox.showwarning(self.lang.get("warning"), self.lang.get("select_product"))
            return

        total_refund = 0
        now = datetime.now()
        return_number = generate_return_number()

        for sel in selected:
            values = self.return_tree.item(sel)["values"]
            item_id = values[0]
            product_name = values[1]
            available_qty = int(values[2])
            unit_price = float(values[3])
            already_returned = int(values[4] or 0)
            return_qty = int(values[5])

            # Validate return quantity doesn't exceed available
            max_return = available_qty - already_returned
            if return_qty <= 0 or return_qty > max_return:
                messagebox.showwarning(self.lang.get("warning"), f"{self.lang.get('invalid_qty')}: {product_name} (max: {max_return})")
                return

            item_total = return_qty * unit_price
            total_refund += item_total

            item_data = self.db.fetchone("SELECT product_id FROM sale_items WHERE id = ?", (item_id,))
            product_id = item_data[0] if item_data else None

            self.db.execute(
                "INSERT INTO returns (return_number, sale_id, product_id, product_name, quantity, unit_price, total_refund, return_type, reason, date, time, user_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (return_number, sale_id, product_id, product_name, return_qty, unit_price, item_total, return_type, reason, 
                 now.strftime("%Y-%m-%d"), now.strftime("%H:%M"), self.current_user["id"] if self.current_user else None)
            )

            self.db.execute(
                "UPDATE sale_items SET return_qty = return_qty + ? WHERE id = ?",
                (return_qty, item_id)
            )

            # Don't add returned quantity back to products - it goes to a separate status
            if product_id:
                # Create a returned product record or update status
                self.db.execute(
                    "UPDATE products SET status = 'returned' WHERE id = ?",
                    (product_id,)
                )

        if return_type == "full":
            self.db.execute("UPDATE sales SET return_status = 'returned_full' WHERE id = ?", (sale_id,))
            transaction_color = 'red'
        else:
            self.db.execute("UPDATE sales SET return_status = 'returned_partial' WHERE id = ?", (sale_id,))
            transaction_color = 'yellow'

        self.db.execute(
            "INSERT INTO transactions (type, amount, description, date, time, color, shift_id) VALUES (?, ?, ?, ?, ?, ?, ?)",
            ("مصروف", total_refund, f"{self.lang.get('return')} {return_number} - {self.lang.get('invoice')} #{self.current_sale_for_return[1]} - {reason}", 
             now.strftime("%Y-%m-%d"), now.strftime("%H:%M"), transaction_color, self.current_shift["id"] if self.current_shift else None)
        )

        messagebox.showinfo(self.lang.get("success"), f"{self.lang.get('return_processed')}\n{self.lang.get('return_number')}: {return_number}\n{self.lang.get('refund')}: {total_refund:.2f} {self.settings.get('currency')}")
        self.load_returns_history()
        self.search_sale_for_return_by_id(sale_id)

    def load_returns_history(self):
        for item in self.returns_history_tree.get_children():
            self.returns_history_tree.delete(item)
        returns = self.db.fetchall(
            """SELECT r.return_number, r.sale_id, s.invoice_number, r.product_name, r.product_id, r.quantity, 
                      r.total_refund, r.return_type, r.reason, u.full_name, s.date, r.date 
               FROM returns r 
               LEFT JOIN sales s ON r.sale_id = s.id 
               LEFT JOIN users u ON r.user_id = u.id 
               ORDER BY r.id DESC LIMIT 100"""
        )
        for r in returns:
            type_display = self.lang.get("partial_return") if r[7] == "partial" else self.lang.get("full_return")
            self.returns_history_tree.insert("", "end", values=(r[0], r[1], r[2], r[3], r[4], r[5], f"{r[6]:.2f}", type_display, r[8], r[9] or "N/A", r[10], r[11]))


    # ==================== Shifts Page ====================
    def show_shifts_page(self):
        self.clear_main_frame()

        header = tk.Label(self.main_frame, text="🕐 " + self.lang.get("shifts"), font=("Arial", 20, "bold"), bg=self.colors["bg"], fg=self.colors["primary"])
        header.pack(pady=10)

        # Shift control buttons
        btn_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        btn_frame.pack(fill="x", padx=20, pady=5)

        if not self.current_shift:
            tk.Button(btn_frame, text="🟢 " + self.lang.get("shift_open"), font=("Arial", 14, "bold"), bg="#27ae60", fg="white",
                      bd=0, padx=30, pady=10, cursor="hand2", command=self.open_shift_dialog).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        else:
            tk.Button(btn_frame, text="🔴 " + self.lang.get("shift_close"), font=("Arial", 14, "bold"), bg="#e74c3c", fg="white",
                      bd=0, padx=30, pady=10, cursor="hand2", command=self.close_shift_dialog).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        # Current shift info
        if self.current_shift:
            shift_info = self.db.fetchone("SELECT * FROM shifts WHERE id = ?", (self.current_shift["id"],))
            if shift_info:
                info_frame = tk.LabelFrame(self.main_frame, text="الوردية الحالية", font=("Arial", 12, "bold"), bg=self.colors["white"])
                info_frame.pack(fill="x", padx=20, pady=5)

                tk.Label(info_frame, text=f"{self.lang.get('shift_open')}: {shift_info[3]}", font=("Arial", 11), bg=self.colors["white"]).pack(anchor="e" if self.lang.current_lang == "ar" else "w", padx=10, pady=2)
                tk.Label(info_frame, text=f"{self.lang.get('user')}: {shift_info[2]}", font=("Arial", 11), bg=self.colors["white"]).pack(anchor="e" if self.lang.current_lang == "ar" else "w", padx=10, pady=2)
                tk.Label(info_frame, text=f"{self.lang.get('total_sales')}: {shift_info[10]:.2f} {self.settings.get('currency')}", font=("Arial", 11), bg=self.colors["white"]).pack(anchor="e" if self.lang.current_lang == "ar" else "w", padx=10, pady=2)

        # Shifts history
        history_frame = tk.LabelFrame(self.main_frame, text="سجل الورديات", font=("Arial", 12, "bold"), bg=self.colors["white"])
        history_frame.pack(fill="both", expand=True, padx=20, pady=10)

        self.shifts_tree = ttk.Treeview(history_frame, 
                                       columns=("id", "user", "start", "end", "status", "sales", "returns", "expected", "actual", "diff"), 
                                       show="headings", height=10)
        self.shifts_tree.heading("id", text="#")
        self.shifts_tree.heading("user", text=self.lang.get("user"))
        self.shifts_tree.heading("start", text=self.lang.get("shift_open"))
        self.shifts_tree.heading("end", text=self.lang.get("shift_close"))
        self.shifts_tree.heading("status", text=self.lang.get("status"))
        self.shifts_tree.heading("sales", text=self.lang.get("total_sales"))
        self.shifts_tree.heading("returns", text=self.lang.get("total_returns"))
        self.shifts_tree.heading("expected", text=self.lang.get("expected"))
        self.shifts_tree.heading("actual", text=self.lang.get("actual"))
        self.shifts_tree.heading("diff", text=self.lang.get("difference"))
        self.shifts_tree.pack(fill="both", expand=True, padx=10, pady=5)

        self.load_shifts_history()

    def open_shift_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title(self.lang.get("shift_open"))
        dialog.geometry("400x250")
        dialog.transient(self.root)
        self.apply_background_to_dialog(dialog)

        tk.Label(dialog, text=self.lang.get("user") + ":", font=("Arial", 12)).pack(pady=5)
        user_label = tk.Label(dialog, text=self.current_user.get("full_name", ""), font=("Arial", 12, "bold"))
        user_label.pack()

        tk.Label(dialog, text="الرصيد الافتتاحي:", font=("Arial", 12)).pack(pady=5)
        opening_entry = tk.Entry(dialog, font=("Arial", 12), width=20)
        opening_entry.insert(0, "0")
        opening_entry.pack()

        def open_shift():
            now = datetime.now()
            self.db.execute(
                "INSERT INTO shifts (user_id, user_name, start_time, status, opening_balance) VALUES (?, ?, ?, ?, ?)",
                (self.current_user["id"], self.current_user.get("full_name", ""), now.strftime("%Y-%m-%d %H:%M"), "open", float(opening_entry.get() or 0))
            )
            shift_id = self.db.cursor.lastrowid
            self.current_shift = {
                "id": shift_id,
                "user_id": self.current_user["id"],
                "start_time": now.strftime("%Y-%m-%d %H:%M"),
                "status": "open"
            }
            dialog.destroy()
            messagebox.showinfo(self.lang.get("success"), self.lang.get("shift_opened"))
            self.show_shifts_page()
            self.update_clock()  # Refresh header

        tk.Button(dialog, text="🟢 " + self.lang.get("shift_open"), font=("Arial", 14, "bold"), bg="#27ae60", fg="white",
                  bd=0, padx=30, pady=10, command=open_shift).pack(pady=20)

    def close_shift_dialog(self):
        if not self.current_shift:
            return

        dialog = tk.Toplevel(self.root)
        dialog.title(self.lang.get("shift_close"))
        dialog.geometry("600x700")
        dialog.transient(self.root)
        self.apply_background_to_dialog(dialog)

        # Calculate expected balance
        shift_id = self.current_shift["id"]
        shift_data = self.db.fetchone("SELECT * FROM shifts WHERE id = ?", (shift_id,))

        total_sales = self.db.fetchone("SELECT COALESCE(SUM(final_amount), 0) FROM sales WHERE shift_id = ?", (shift_id,))[0]
        total_returns = self.db.fetchone("SELECT COALESCE(SUM(total_refund), 0) FROM returns WHERE sale_id IN (SELECT id FROM sales WHERE shift_id = ?)", (shift_id,))[0]
        opening_balance = shift_data[6] if shift_data else 0
        expected_balance = opening_balance + total_sales - total_returns

        tk.Label(dialog, text=self.lang.get("check_balance"), font=("Arial", 16, "bold")).pack(pady=10)

        info_frame = tk.Frame(dialog)
        info_frame.pack(pady=10)

        tk.Label(info_frame, text=f"{self.lang.get('expected')}: {expected_balance:.2f} {self.settings.get('currency')}", 
                font=("Arial", 14), fg="#2c3e50").pack(pady=5)

        # Denominations
        tk.Label(dialog, text="فئات النقدية:", font=("Arial", 12, "bold")).pack(pady=5)

        denominations_frame = tk.Frame(dialog)
        denominations_frame.pack(pady=5)

        denominations = [200, 100, 50, 20, 10, 5, 1, 0.5, 0.25]
        self.denomination_entries = {}

        for i, denom in enumerate(denominations):
            row = tk.Frame(denominations_frame)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=f"{denom} {self.settings.get('currency')}:", font=("Arial", 11), width=15).pack(side="right" if self.lang.current_lang == "ar" else "left")
            entry = tk.Entry(row, font=("Arial", 11), width=10)
            entry.insert(0, "0")
            entry.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
            self.denomination_entries[denom] = entry
            tk.Label(row, text="x", font=("Arial", 11)).pack(side="right" if self.lang.current_lang == "ar" else "left")
            total_label = tk.Label(row, text="0.00", font=("Arial", 11, "bold"), fg="#27ae60", width=10)
            total_label.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

            def update_total(d=denom, e=entry, l=total_label):
                try:
                    count = int(e.get() or 0)
                    total = count * d
                    l.config(text=f"{total:.2f}")
                except:
                    l.config(text="0.00")

            entry.bind("<KeyRelease>", lambda event, d=denom, e=entry, l=total_label: update_total(d, e, l))

        tk.Label(dialog, text="الرصيد الفعلي:", font=("Arial", 14, "bold")).pack(pady=10)
        self.actual_balance_label = tk.Label(dialog, text="0.00", font=("Arial", 16, "bold"), fg="#e74c3c")
        self.actual_balance_label.pack()

        def calculate_actual():
            actual = 0
            for denom, entry in self.denomination_entries.items():
                try:
                    count = int(entry.get() or 0)
                    actual += count * denom
                except:
                    pass
            self.actual_balance_label.config(text=f"{actual:.2f}")
            return actual

        tk.Button(dialog, text="🧮 حساب", font=("Arial", 12), bg=self.colors["secondary"], fg="white",
                  bd=0, padx=20, pady=5, command=calculate_actual).pack(pady=10)

        def close_shift():
            actual = calculate_actual()
            difference = actual - expected_balance
            now = datetime.now()

            self.db.execute(
                "UPDATE shifts SET end_time = ?, status = 'closed', closing_balance = ?, expected_balance = ?, difference = ?, total_sales = ?, total_returns = ? WHERE id = ?",
                (now.strftime("%Y-%m-%d %H:%M"), actual, expected_balance, difference, total_sales, total_returns, shift_id)
            )

            # Save denominations
            for denom, entry in self.denomination_entries.items():
                try:
                    count = int(entry.get() or 0)
                    if count > 0:
                        self.db.execute(
                            "INSERT INTO shift_denominations (shift_id, denomination, count, total) VALUES (?, ?, ?, ?)",
                            (shift_id, denom, count, count * denom)
                        )
                except:
                    pass

            # Add transaction record
            self.db.execute(
                "INSERT INTO transactions (type, amount, description, date, time, shift_id) VALUES (?, ?, ?, ?, ?, ?)",
                ("Check Balance", difference, f"{self.lang.get('shift_close')} #{shift_id} - {self.lang.get('difference')}: {difference:.2f}", 
                 now.strftime("%Y-%m-%d"), now.strftime("%H:%M"), shift_id)
            )

            self.current_shift = None
            dialog.destroy()

            if difference != 0:
                alert_type = self.lang.get("shortage") if difference < 0 else self.lang.get("surplus")
                messagebox.showwarning(self.lang.get("shift_alert"), 
                    f"{self.lang.get('difference')}: {abs(difference):.2f} {alert_type}")
            else:
                messagebox.showinfo(self.lang.get("success"), self.lang.get("shift_closed"))

            self.show_shifts_page()
            self.update_clock()

        tk.Button(dialog, text="🔴 " + self.lang.get("shift_close"), font=("Arial", 14, "bold"), bg="#e74c3c", fg="white",
                  bd=0, padx=30, pady=10, command=close_shift).pack(pady=20)

    def load_shifts_history(self):
        for item in self.shifts_tree.get_children():
            self.shifts_tree.delete(item)
        shifts = self.db.fetchall(
            "SELECT id, user_name, start_time, end_time, status, total_sales, total_returns, expected_balance, closing_balance, difference FROM shifts ORDER BY id DESC LIMIT 50"
        )
        for s in shifts:
            status_display = self.lang.get("shift_open") if s[4] == "open" else self.lang.get("shift_close")
            diff_color = ""
            if s[9] and s[9] != 0:
                diff_color = "#ffcccc" if s[9] < 0 else "#ccffcc"
            self.shifts_tree.insert("", "end", values=(s[0], s[1], s[2], s[3] or "", status_display, f"{s[5]:.2f}", f"{s[6]:.2f}", f"{s[7]:.2f}", f"{s[8]:.2f}", f"{s[9]:.2f}"), tags=("diff",) if diff_color else ())
            if diff_color:
                self.shifts_tree.tag_configure("diff", background=diff_color)

    # ==================== Reports Page ====================
    def show_reports_page(self):
        self.clear_main_frame()

        header = tk.Label(self.main_frame, text="📊 " + self.lang.get("reports"), font=("Arial", 20, "bold"), bg=self.colors["bg"], fg=self.colors["primary"])
        header.pack(pady=10)

        # Report type selection
        type_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        type_frame.pack(fill="x", padx=20, pady=5)

        tk.Label(type_frame, text="نوع التقرير:", font=("Arial", 12, "bold"), bg=self.colors["bg"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.report_type_var = tk.StringVar(value="normal")
        tk.Radiobutton(type_frame, text="تقرير عادي", variable=self.report_type_var, 
                      value="normal", font=("Arial", 11), bg=self.colors["bg"],
                      command=self.refresh_report).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Radiobutton(type_frame, text="تقرير تفصيلي", variable=self.report_type_var, 
                      value="detailed", font=("Arial", 11), bg=self.colors["bg"],
                      command=self.refresh_report).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        # Date range selection
        date_frame = tk.LabelFrame(self.main_frame, text="فترة التقرير", font=("Arial", 12, "bold"), bg=self.colors["white"])
        date_frame.pack(fill="x", padx=20, pady=5)

        tk.Label(date_frame, text="من:", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.report_from = tk.Entry(date_frame, font=("Arial", 11), width=12)
        self.report_from.insert(0, datetime.now().strftime("%Y-%m-01"))
        self.report_from.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        tk.Label(date_frame, text="إلى:", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.report_to = tk.Entry(date_frame, font=("Arial", 11), width=12)
        self.report_to.insert(0, datetime.now().strftime("%Y-%m-%d"))
        self.report_to.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        tk.Button(date_frame, text="📊 تحديث التقرير", font=("Arial", 11), bg=self.colors["secondary"], fg="white",
                  bd=0, padx=15, pady=3, cursor="hand2", command=self.refresh_report).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=10)

        # Export buttons
        export_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        export_frame.pack(fill="x", padx=20, pady=5)

        tk.Button(export_frame, text="📄 " + self.lang.get("export_pdf"), font=("Arial", 11), bg=self.colors["accent"], fg="white",
                  bd=0, padx=15, pady=5, cursor="hand2", command=self.save_report_pdf).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(export_frame, text="📊 " + self.lang.get("export_excel"), font=("Arial", 11), bg=self.colors["success"], fg="white",
                  bd=0, padx=15, pady=5, cursor="hand2", command=self.save_report_excel).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        stats_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        stats_frame.pack(fill="x", padx=20, pady=10)

        today = datetime.now().strftime("%Y-%m-%d")
        today_sales = self.db.fetchone("SELECT COALESCE(SUM(final_amount), 0) FROM sales WHERE date = ?", (today,))[0]

        month = datetime.now().strftime("%Y-%m")
        month_sales = self.db.fetchone("SELECT COALESCE(SUM(final_amount), 0) FROM sales WHERE date LIKE ?", (f"{month}%",))[0]

        prod_count = self.db.fetchone("SELECT COUNT(*) FROM products WHERE status = 'new'")[0]
        cust_count = self.db.fetchone("SELECT COUNT(*) FROM customers")[0]

        stats = [
            ("مبيعات اليوم", f"{today_sales:.2f} {self.settings.get('currency')}", self.colors["success"]),
            ("مبيعات الشهر", f"{month_sales:.2f} {self.settings.get('currency')}", self.colors["secondary"]),
            ("عدد المنتجات", str(prod_count), self.colors["warning"]),
            ("عدد العملاء", str(cust_count), self.colors["accent"])
        ]

        for title, value, color in stats:
            card = tk.Frame(stats_frame, bg=color, width=200, height=100)
            card.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=10)
            card.pack_propagate(False)
            tk.Label(card, text=title, font=("Arial", 12), bg=color, fg="white").pack(pady=10)
            tk.Label(card, text=value, font=("Arial", 14, "bold"), bg=color, fg="white").pack()

        # Sales report table - Normal
        self.report_frame_normal = tk.LabelFrame(self.main_frame, text="تفاصيل المبيعات", font=("Arial", 12, "bold"), bg=self.colors["white"])
        self.report_frame_normal.pack(fill="both", expand=True, padx=20, pady=10)

        self.report_tree = ttk.Treeview(self.report_frame_normal, columns=("invoice", "date", "customer", "amount", "payment"), show="headings", height=10)
        self.report_tree.heading("invoice", text=self.lang.get("invoice_number"))
        self.report_tree.heading("date", text=self.lang.get("date"))
        self.report_tree.heading("customer", text=self.lang.get("customer"))
        self.report_tree.heading("amount", text=self.lang.get("amount"))
        self.report_tree.heading("payment", text=self.lang.get("payment_method"))
        self.report_tree.pack(fill="both", expand=True, padx=10, pady=5)

        # Detailed report table - Hidden by default
        self.report_frame_detailed = tk.LabelFrame(self.main_frame, text="تقرير تفصيلي بالمنتجات", font=("Arial", 12, "bold"), bg=self.colors["white"])

        self.detailed_tree = ttk.Treeview(self.report_frame_detailed, 
                                         columns=("invoice", "date", "product", "qty", "unit_price", "total", "customer", "payment"), 
                                         show="headings", height=10)
        self.detailed_tree.heading("invoice", text=self.lang.get("invoice_number"))
        self.detailed_tree.heading("date", text=self.lang.get("date"))
        self.detailed_tree.heading("product", text=self.lang.get("product_name"))
        self.detailed_tree.heading("qty", text=self.lang.get("qty"))
        self.detailed_tree.heading("unit_price", text="سعر الوحدة")
        self.detailed_tree.heading("total", text=self.lang.get("total"))
        self.detailed_tree.heading("customer", text=self.lang.get("customer"))
        self.detailed_tree.heading("payment", text=self.lang.get("payment_method"))
        self.detailed_tree.pack(fill="both", expand=True, padx=10, pady=5)

        # Best products
        best_frame = tk.LabelFrame(self.main_frame, text="🔥 أفضل المنتجات مبيعاً", font=("Arial", 12, "bold"), bg=self.colors["white"])
        best_frame.pack(fill="both", expand=True, padx=20, pady=10)

        best_tree = ttk.Treeview(best_frame, columns=("name", "qty", "revenue"), show="headings", height=8)
        best_tree.heading("name", text=self.lang.get("product_name"))
        best_tree.heading("qty", text="الكمية المباعة")
        best_tree.heading("revenue", text="إجمالي الإيراد")
        best_tree.pack(fill="both", expand=True, padx=10, pady=5)

        best_products = self.db.fetchall("""
            SELECT product_name, SUM(quantity) as qty, SUM(total_price) as revenue 
            FROM sale_items GROUP BY product_name ORDER BY qty DESC LIMIT 10
        """)
        for p in best_products:
            best_tree.insert("", "end", values=p)

        self.refresh_report()

    def refresh_report(self):
        for item in self.report_tree.get_children():
            self.report_tree.delete(item)
        for item in self.detailed_tree.get_children():
            self.detailed_tree.delete(item)

        from_date = self.report_from.get()
        to_date = self.report_to.get()
        report_type = self.report_type_var.get()

        if report_type == "normal":
            self.report_frame_normal.pack(fill="both", expand=True, padx=20, pady=10)
            self.report_frame_detailed.pack_forget()

            sales = self.db.fetchall(
                "SELECT invoice_number, date, customer_name, final_amount, payment_method FROM sales WHERE date BETWEEN ? AND ? ORDER BY date DESC",
                (from_date, to_date)
            )
            for s in sales:
                customer = s[2] if s[2] else self.lang.get("cash")
                self.report_tree.insert("", "end", values=(s[0], s[1], customer, f"{s[3]:.2f}", s[4]))
        else:
            self.report_frame_normal.pack_forget()
            self.report_frame_detailed.pack(fill="both", expand=True, padx=20, pady=10)

            detailed_data = self.db.fetchall("""
                SELECT s.invoice_number, s.date, si.product_name, si.quantity, si.unit_price, si.total_price, 
                       s.customer_name, s.payment_method
                FROM sales s
                JOIN sale_items si ON s.id = si.sale_id
                WHERE s.date BETWEEN ? AND ?
                ORDER BY s.date DESC, s.id DESC
            """, (from_date, to_date))

            for d in detailed_data:
                customer = d[6] if d[6] else self.lang.get("cash")
                self.detailed_tree.insert("", "end", values=(d[0], d[1], d[2], d[3], f"{d[4]:.2f}", f"{d[5]:.2f}", customer, d[7]))

    def save_report_pdf(self):
        try:
            from reportlab.lib.pagesizes import A4
            from reportlab.lib import colors
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

            filename = f"report_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
            doc = SimpleDocTemplate(filename, pagesize=A4)
            elements = []

            styles = getSampleStyleSheet()
            title_style = styles['Heading1']
            title_style.alignment = 1

            report_type = self.report_type_var.get()
            title_text = "تقرير المبيعات التفصيلي" if report_type == "detailed" else "تقرير المبيعات"
            elements.append(Paragraph(f"{title_text} - {self.settings.get('store_name')}", title_style))
            elements.append(Spacer(1, 20))

            elements.append(Paragraph(f"الفترة: من {self.report_from.get()} إلى {self.report_to.get()}", styles['Normal']))
            elements.append(Spacer(1, 10))

            if report_type == "normal":
                data = [["رقم الفاتورة", "التاريخ", "العميل", "المبلغ", "طريقة الدفع"]]
                for item in self.report_tree.get_children():
                    values = self.report_tree.item(item)["values"]
                    data.append([str(v) for v in values])
            else:
                data = [["رقم الفاتورة", "التاريخ", "المنتج", "الكمية", "سعر الوحدة", "الإجمالي", "العميل", "طريقة الدفع"]]
                for item in self.detailed_tree.get_children():
                    values = self.detailed_tree.item(item)["values"]
                    data.append([str(v) for v in values])

            table = Table(data)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(self.colors["primary"])),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 12),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                ('GRID', (0, 0), (-1, -1), 1, colors.black),
            ]))

            elements.append(table)
            doc.build(elements)
            messagebox.showinfo(self.lang.get("success"), f"PDF: {filename}")
        except ImportError:
            messagebox.showerror(self.lang.get("error"), "pip install reportlab")
        except Exception as e:
            messagebox.showerror(self.lang.get("error"), str(e))

    def save_report_excel(self):
        try:
            import openpyxl
            from openpyxl.styles import Font, PatternFill, Alignment

            filename = f"report_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
            wb = openpyxl.Workbook()
            ws = wb.active
            ws.title = "تقرير المبيعات"

            report_type = self.report_type_var.get()
            title_text = "تقرير المبيعات التفصيلي" if report_type == "detailed" else "تقرير المبيعات"

            ws.merge_cells('A1:E1')
            ws['A1'] = f"{title_text} - {self.settings.get('store_name')}"
            ws['A1'].font = Font(size=16, bold=True, color="FFFFFF")
            ws['A1'].fill = PatternFill(start_color="2C3E50", end_color="2C3E50", fill_type="solid")
            ws['A1'].alignment = Alignment(horizontal='center', vertical='center')
            ws.row_dimensions[1].height = 30

            ws.merge_cells('A2:E2')
            ws['A2'] = f"الفترة: من {self.report_from.get()} إلى {self.report_to.get()}"
            ws['A2'].font = Font(size=12)
            ws['A2'].alignment = Alignment(horizontal='center')

            if report_type == "normal":
                headers = ["رقم الفاتورة", "التاريخ", "العميل", "المبلغ", "طريقة الدفع"]
                data_tree = self.report_tree
            else:
                headers = ["رقم الفاتورة", "التاريخ", "المنتج", "الكمية", "سعر الوحدة", "الإجمالي", "العميل", "طريقة الدفع"]
                data_tree = self.detailed_tree

            for col, header in enumerate(headers, 1):
                cell = ws.cell(row=4, column=col, value=header)
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill(start_color="3498DB", end_color="3498DB", fill_type="solid")
                cell.alignment = Alignment(horizontal='center', vertical='center')

            row_num = 5
            for item in data_tree.get_children():
                values = data_tree.item(item)["values"]
                for col, value in enumerate(values, 1):
                    cell = ws.cell(row=row_num, column=col, value=value)
                    cell.alignment = Alignment(horizontal='center')
                    if row_num % 2 == 0:
                        cell.fill = PatternFill(start_color="ECF0F1", end_color="ECF0F1", fill_type="solid")
                row_num += 1

            for i in range(1, len(headers) + 1):
                ws.column_dimensions[chr(64 + i)].width = 18

            wb.save(filename)
            messagebox.showinfo(self.lang.get("success"), f"Excel: {filename}")
        except ImportError:
            messagebox.showerror(self.lang.get("error"), "pip install openpyxl")
        except Exception as e:
            messagebox.showerror(self.lang.get("error"), str(e))


    # ==================== Transactions Page ====================
    def show_transactions_page(self):
        self.clear_main_frame()

        header = tk.Label(self.main_frame, text="💰 " + self.lang.get("transactions"), font=("Arial", 20, "bold"), bg=self.colors["bg"], fg=self.colors["primary"])
        header.pack(pady=10)

        btn_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        btn_frame.pack(fill="x", padx=20, pady=5)

        tk.Button(btn_frame, text="➕ " + self.lang.get("add") + " " + self.lang.get("transaction"), font=("Arial", 11), bg=self.colors["success"], fg="white",
                  bd=0, padx=15, pady=5, cursor="hand2", command=self.add_transaction_dialog).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        table_frame = tk.Frame(self.main_frame, bg=self.colors["bg"])
        table_frame.pack(fill="both", expand=True, padx=20, pady=10)

        self.trans_tree = ttk.Treeview(table_frame, columns=("id", "type", "amount", "desc", "date", "action"), show="headings", height=20)
        self.trans_tree.heading("id", text="#")
        self.trans_tree.heading("type", text=self.lang.get("type"))
        self.trans_tree.heading("amount", text=self.lang.get("amount"))
        self.trans_tree.heading("desc", text=self.lang.get("description"))
        self.trans_tree.heading("date", text=self.lang.get("date"))
        self.trans_tree.heading("action", text="")
        self.trans_tree.column("id", width=50)
        self.trans_tree.column("type", width=80)
        self.trans_tree.column("amount", width=100)
        self.trans_tree.column("desc", width=200)
        self.trans_tree.column("date", width=100)
        self.trans_tree.column("action", width=100)
        self.trans_tree.pack(fill="both", expand=True)
        self.trans_tree.bind("<Double-1>", lambda e: self.show_transaction_receipt())

        self.load_transactions()

    def load_transactions(self):
        for item in self.trans_tree.get_children():
            self.trans_tree.delete(item)
        transactions = self.db.fetchall("SELECT id, type, amount, description, date, time, color FROM transactions ORDER BY id DESC")

        self.trans_tree.tag_configure('yellow', background='#fff3cd')
        self.trans_tree.tag_configure('red', background='#f8d7da')
        self.trans_tree.tag_configure('normal', background='white')

        for t in transactions:
            color_tag = t[6] if t[6] in ['yellow', 'red'] else 'normal'
            self.trans_tree.insert("", "end", values=(t[0], t[1], f"{t[2]:.2f}", t[3], t[4], "📄 PDF"), tags=(color_tag,))

    def add_transaction_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title(self.lang.get("add") + " " + self.lang.get("transaction"))
        dialog.geometry("350x300")
        dialog.transient(self.root)
        self.apply_background_to_dialog(dialog)

        tk.Label(dialog, text=self.lang.get("type") + ":", font=("Arial", 11)).pack(pady=5)
        type_var = tk.StringVar(value="إيراد")
        ttk.Combobox(dialog, textvariable=type_var, values=["إيراد", "مصروف"], font=("Arial", 11), state="readonly").pack()

        tk.Label(dialog, text=self.lang.get("amount") + ":", font=("Arial", 11)).pack(pady=5)
        amount_entry = tk.Entry(dialog, font=("Arial", 11), width=20)
        amount_entry.pack()

        tk.Label(dialog, text=self.lang.get("description") + ":", font=("Arial", 11)).pack(pady=5)
        desc_entry = tk.Entry(dialog, font=("Arial", 11), width=30)
        desc_entry.pack()

        def save():
            try:
                now = datetime.now()
                self.db.execute(
                    "INSERT INTO transactions (type, amount, description, date, time, shift_id) VALUES (?, ?, ?, ?, ?, ?)",
                    (type_var.get(), float(amount_entry.get()), desc_entry.get(), now.strftime("%Y-%m-%d"), now.strftime("%H:%M"), 
                     self.current_shift["id"] if self.current_shift else None)
                )
                self.load_transactions()
                dialog.destroy()
                messagebox.showinfo(self.lang.get("success"), self.lang.get("saved"))
            except Exception as e:
                messagebox.showerror(self.lang.get("error"), str(e))

        tk.Button(dialog, text="💾 " + self.lang.get("save"), font=("Arial", 12), bg=self.colors["success"], fg="white",
                  bd=0, padx=20, pady=5, command=save).pack(pady=15)

    def show_transaction_receipt(self):
        selected = self.trans_tree.selection()
        if not selected:
            return
        trans_id = self.trans_tree.item(selected[0])["values"][0]
        trans = self.db.fetchone("SELECT * FROM transactions WHERE id = ?", (trans_id,))
        if not trans:
            return

        dialog = tk.Toplevel(self.root)
        dialog.title(f"إيصال معاملة #{trans_id}")
        dialog.geometry("500x700")
        dialog.transient(self.root)
        self.apply_background_to_dialog(dialog)

        sale_id = None
        description = trans[3] if trans[3] else ""
        if "فاتورة مبيعات #" in description:
            try:
                sale_id = int(description.split("#")[1])
            except:
                pass

        if sale_id:
            receipt_img = self.create_sale_receipt_from_transaction(sale_id)
        else:
            receipt_img = self.create_receipt_image(trans)

        preview_img = receipt_img.copy()
        preview_img.thumbnail((400, 500))
        photo = ImageTk.PhotoImage(preview_img)

        canvas = tk.Canvas(dialog, width=420, height=500)
        scrollbar = tk.Scrollbar(dialog, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas)

        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )

        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        img_label = tk.Label(scrollable_frame, image=photo)
        img_label.image = photo
        img_label.pack(pady=10)

        canvas.pack(side="left", fill="both", expand=True, padx=10, pady=5)
        scrollbar.pack(side="right", fill="y", pady=5)

        btn_frame = tk.Frame(dialog)
        btn_frame.pack(fill="x", padx=10, pady=10)

        def save_pdf():
            try:
                filename = f"receipt_{trans_id}_{datetime.now().strftime('%Y%m%d_%H%M')}.pdf"
                receipt_img.convert("RGB").save(filename, "PDF", resolution=300.0)
                messagebox.showinfo(self.lang.get("success"), f"PDF: {filename}")
            except Exception as e:
                messagebox.showerror(self.lang.get("error"), str(e))

        def save_image():
            filename = f"receipt_{trans_id}_{datetime.now().strftime('%Y%m%d_%H%M')}.png"
            receipt_img.save(filename, "PNG", dpi=(300, 300))
            messagebox.showinfo(self.lang.get("success"), f"Image: {filename}")

        def print_receipt():
            try:
                printers = self.get_available_printers()
                if printers:
                    self.print_receipt(receipt_img, printers[0])
                    messagebox.showinfo(self.lang.get("success"), self.lang.get("print_receipt"))
            except Exception as e:
                messagebox.showerror(self.lang.get("error"), str(e))

        tk.Button(btn_frame, text="🖨️ " + self.lang.get("print"), font=("Arial", 12, "bold"), bg=self.colors["success"], fg="white",
                  bd=0, padx=20, pady=10, cursor="hand2", command=print_receipt).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(btn_frame, text="💾 " + self.lang.get("save_receipt"), font=("Arial", 11), bg=self.colors["secondary"], fg="white",
                  bd=0, padx=15, pady=8, cursor="hand2", command=save_image).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(btn_frame, text="📄 " + self.lang.get("export_pdf"), font=("Arial", 11), bg=self.colors["accent"], fg="white",
                  bd=0, padx=15, pady=8, cursor="hand2", command=save_pdf).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

    def create_receipt_image(self, trans):
        width = self.settings.get("receipt_width", 350)
        height = self.settings.get("receipt_height", 500)
        scale = 2

        img = Image.new("RGB", (width * scale, height * scale), "white")
        draw = ImageDraw.Draw(img)

        try:
            font_paths = [
                "arial.ttf", "Arial.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
                "/System/Library/Fonts/Helvetica.ttc",
                "C:/Windows/Fonts/arial.ttf",
                "C:/Windows/Fonts/tahoma.ttf"
            ]
            font = None; font_bold = None; font_title = None; font_small = None
            for fp in font_paths:
                if os.path.exists(fp):
                    try:
                        font = ImageFont.truetype(fp, 14 * scale)
                        font_bold = ImageFont.truetype(fp, 16 * scale)
                        font_title = ImageFont.truetype(fp, 20 * scale)
                        font_small = ImageFont.truetype(fp, 12 * scale)
                        break
                    except:
                        continue
            if font is None:
                font = ImageFont.load_default()
                font_bold = ImageFont.load_default()
                font_title = ImageFont.load_default()
                font_small = ImageFont.load_default()
        except:
            font = ImageFont.load_default()
            font_bold = ImageFont.load_default()
            font_title = ImageFont.load_default()
            font_small = ImageFont.load_default()

        y_pos = 20 * scale

        watermark_text = self.settings.get("receipt_watermark", "")
        if not watermark_text:
            watermark_text = self.settings.get("store_name", "مركز المهندس")

        if watermark_text:
            try:
                bbox = draw.textbbox((0, 0), watermark_text, font=font_title)
                text_w = bbox[2] - bbox[0]
                text_h = bbox[3] - bbox[1]
            except:
                text_w = 200; text_h = 30

            x = (width * scale - text_w) // 2
            y = (height * scale - text_h) // 2

            watermark = Image.new("RGBA", (width * scale, height * scale), (255, 255, 255, 0))
            watermark_draw = ImageDraw.Draw(watermark)
            opacity_val = self.settings.get("receipt_watermark_opacity", 30)
            opacity = int(255 * (opacity_val / 100.0))

            # Fix watermark text direction
            display_text = reshape_arabic(watermark_text) if self.lang.current_lang == "ar" else watermark_text
            watermark_draw.text((x, y), display_text, fill=(200, 200, 200, opacity), font=font_title)
            img = Image.alpha_composite(img.convert("RGBA"), watermark).convert("RGB")
            draw = ImageDraw.Draw(img)

        if self.settings.get("receipt_show_logo", True):
            logo_path = self.settings.get("store_logo")
            if logo_path and os.path.exists(logo_path):
                try:
                    logo = Image.open(logo_path)
                    logo = logo.resize((80 * scale, 80 * scale))
                    img.paste(logo, ((width * scale - 80 * scale) // 2, y_pos))
                    y_pos += 90 * scale
                except:
                    pass

        store_name = self.settings.get("store_name", "مركز المهندس")
        draw.text((width * scale // 2, y_pos), reshape_arabic(store_name) if self.lang.current_lang == "ar" else store_name, fill="black", font=font_title, anchor="mm")
        y_pos += 35 * scale

        draw.text((width * scale // 2, y_pos), "=" * 30, fill="black", font=font, anchor="mm")
        y_pos += 25 * scale

        receipt_fields = self.settings.get("receipt_fields", [])

        if "store_address" in receipt_fields:
            address = self.settings.get("store_address", "")
            if address:
                addr_text = f"{self.lang.get('address')}: {address}" if self.lang.current_lang == "en" else f"العنوان: {address}"
                draw.text((width * scale // 2, y_pos), reshape_arabic(addr_text) if self.lang.current_lang == "ar" else addr_text, fill="black", font=font_small, anchor="mm")
                y_pos += 20 * scale

        if "store_phone" in receipt_fields:
            phone = self.settings.get("store_phone", "")
            if phone:
                phone_text = f"{self.lang.get('phone')}: {phone}" if self.lang.current_lang == "en" else f"التليفون: {phone}"
                draw.text((width * scale // 2, y_pos), reshape_arabic(phone_text) if self.lang.current_lang == "ar" else phone_text, fill="black", font=font_small, anchor="mm")
                y_pos += 20 * scale

        trans_text = f"{self.lang.get('transaction')} #{trans[0]}"
        draw.text((width * scale // 2, y_pos), reshape_arabic(trans_text) if self.lang.current_lang == "ar" else trans_text, fill="black", font=font_bold, anchor="mm")
        y_pos += 25 * scale

        if "date" in receipt_fields:
            date_text = f"{self.lang.get('date')}: {trans[4]}"
            draw.text((width * scale // 2, y_pos), reshape_arabic(date_text) if self.lang.current_lang == "ar" else date_text, fill="black", font=font, anchor="mm")
            y_pos += 20 * scale

        if "time" in receipt_fields:
            time_text = f"{self.lang.get('time')}: {trans[5]}"
            draw.text((width * scale // 2, y_pos), reshape_arabic(time_text) if self.lang.current_lang == "ar" else time_text, fill="black", font=font, anchor="mm")
            y_pos += 25 * scale

        draw.text((width * scale // 2, y_pos), "=" * 30, fill="black", font=font, anchor="mm")
        y_pos += 25 * scale

        type_text = f"{self.lang.get('type')}: {trans[1]}"
        draw.text((width * scale // 2, y_pos), reshape_arabic(type_text) if self.lang.current_lang == "ar" else type_text, fill="black", font=font_bold, anchor="mm")
        y_pos += 25 * scale
        amount_text = f"{self.lang.get('amount')}: {trans[2]:.2f} {self.settings.get('currency')}"
        draw.text((width * scale // 2, y_pos), reshape_arabic(amount_text) if self.lang.current_lang == "ar" else amount_text, fill="black", font=font, anchor="mm")
        y_pos += 25 * scale
        desc_text = f"{self.lang.get('description')}: {trans[3]}"
        draw.text((width * scale // 2, y_pos), reshape_arabic(desc_text) if self.lang.current_lang == "ar" else desc_text, fill="black", font=font, anchor="mm")
        y_pos += 25 * scale

        draw.text((width * scale // 2, y_pos), "=" * 30, fill="black", font=font, anchor="mm")
        y_pos += 25 * scale

        custom_text = self.settings.get("receipt_custom_text", "")
        if custom_text:
            y_pos += 15 * scale
            draw.text((width * scale // 2, y_pos), reshape_arabic(custom_text) if self.lang.current_lang == "ar" else custom_text, fill="black", font=font_small, anchor="mm")
            y_pos += 22 * scale

        if "thanks" in receipt_fields:
            y_pos += 20 * scale
            draw.text((width * scale // 2, y_pos), "=" * 30, fill="black", font=font, anchor="mm")
            y_pos += 25 * scale
            thanks_text = self.lang.get("thanks")
            draw.text((width * scale // 2, y_pos), reshape_arabic(thanks_text) if self.lang.current_lang == "ar" else thanks_text, fill="black", font=font_bold, anchor="mm")
            y_pos += 25 * scale
            draw.text((width * scale // 2, y_pos), reshape_arabic(store_name) if self.lang.current_lang == "ar" else store_name, fill="black", font=font, anchor="mm")

        img = img.resize((width, height), Image.Resampling.LANCZOS)
        return img

    def create_sale_receipt_from_transaction(self, sale_id):
        sale = self.db.fetchone("SELECT * FROM sales WHERE id = ?", (sale_id,))
        if not sale:
            return None

        items = self.db.fetchall("SELECT * FROM sale_items WHERE sale_id = ?", (sale_id,))
        cart_items = []
        for item in items:
            cart_items.append({
                "product_id": item[2],
                "name": item[3],
                "price": float(item[5]),
                "qty": item[4],
                "total": float(item[6])
            })

        old_cart = self.cart
        self.cart = cart_items

        sale_datetime = datetime.strptime(f"{sale[13]} {sale[14]}", "%Y-%m-%d %H:%M")

        receipt_img = self.create_sale_receipt_image(
            sale_id=sale_id,
            invoice_number=sale[1],
            subtotal=float(sale[3]),
            tax_percent=float(sale[6]),
            tax_amount=float(sale[7]),
            discount_percent=float(sale[4]),
            discount_amount=float(sale[5]),
            final=float(sale[8]),
            now=sale_datetime,
            pay_name=sale[10] if sale[10] else "",
            pay_phone=sale[11] if sale[11] else "",
            visa_last4=sale[12] if sale[12] else ""
        )

        self.cart = old_cart
        return receipt_img


    # ==================== Settings Page ====================
    def show_settings_page(self):
        self.clear_main_frame()

        header = tk.Label(self.main_frame, text="⚙️ " + self.lang.get("settings"), font=("Arial", 20, "bold"), bg=self.colors["bg"], fg=self.colors["primary"])
        header.pack(pady=10)

        notebook = ttk.Notebook(self.main_frame)
        notebook.pack(fill="both", expand=True, padx=20, pady=10)

        # Tab 1: Store Info
        info_frame = tk.Frame(notebook, bg=self.colors["white"])
        notebook.add(info_frame, text="معلومات المحل")

        logo_frame = tk.Frame(info_frame, bg=self.colors["white"])
        logo_frame.pack(fill="x", padx=20, pady=10)

        self.settings_logo_label = tk.Label(logo_frame, bg=self.colors["white"])
        self.settings_logo_label.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=10)
        self.update_settings_logo()

        tk.Button(logo_frame, text="📁 اختر لوجو", font=("Arial", 11), bg=self.colors["secondary"], fg="white",
                  bd=0, padx=15, pady=5, cursor="hand2", command=self.choose_logo).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=10)

        fields = [
            ("اسم المحل:", "store_name"),
            ("العنوان:", "store_address"),
            ("رقم التليفون:", "store_phone"),
            ("نسبة الضريبة (%):", "tax_rate")
        ]
        self.settings_entries = {}
        for label, key in fields:
            row = tk.Frame(info_frame, bg=self.colors["white"])
            row.pack(fill="x", padx=20, pady=8)
            tk.Label(row, text=label, font=("Arial", 12), bg=self.colors["white"], width=18).pack(side="right" if self.lang.current_lang == "ar" else "left")
            entry = tk.Entry(row, font=("Arial", 12), width=40)
            entry.insert(0, str(self.settings.get(key)))
            entry.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=10)
            self.settings_entries[key] = entry

        tk.Button(info_frame, text="💾 " + self.lang.get("save"), font=("Arial", 14, "bold"), bg=self.colors["success"], fg="white",
                  bd=0, padx=30, pady=10, cursor="hand2", command=self.save_settings).pack(pady=20)

        # Tab 2: Appearance
        appearance_frame = tk.Frame(notebook, bg=self.colors["white"])
        notebook.add(appearance_frame, text="المظهر")

        # Language selection
        lang_frame = tk.LabelFrame(appearance_frame, text="اللغة", font=("Arial", 12, "bold"), bg=self.colors["white"])
        lang_frame.pack(fill="x", padx=20, pady=10)

        tk.Label(lang_frame, text="اختر اللغة:", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.lang_var = tk.StringVar(value=self.settings.get("language", "ar"))
        lang_combo = ttk.Combobox(lang_frame, textvariable=self.lang_var, values=["ar", "en"], 
                                  font=("Arial", 11), width=15, state="readonly")
        lang_combo.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        # Clock style
        clock_frame = tk.LabelFrame(appearance_frame, text="شكل الساعة", font=("Arial", 12, "bold"), bg=self.colors["white"])
        clock_frame.pack(fill="x", padx=20, pady=10)

        tk.Label(clock_frame, text="اختر شكل الساعة:", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.clock_var = tk.StringVar(value=self.settings.get("clock_style", "digital"))
        clock_combo = ttk.Combobox(clock_frame, textvariable=self.clock_var, values=["digital", "analog"], 
                                   font=("Arial", 11), width=15, state="readonly")
        clock_combo.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        theme_frame = tk.LabelFrame(appearance_frame, text="السمة", font=("Arial", 12, "bold"), bg=self.colors["white"])
        theme_frame.pack(fill="x", padx=20, pady=10)

        tk.Label(theme_frame, text="اختر السمة:", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.theme_var = tk.StringVar(value=self.settings.get("theme", "default"))
        theme_combo = ttk.Combobox(theme_frame, textvariable=self.theme_var, 
                                   values=["default", "dark", "blue", "green", "purple", "orange", "teal", "red"], 
                                   font=("Arial", 11), width=15, state="readonly")
        theme_combo.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        contrast_frame = tk.LabelFrame(appearance_frame, text="التباين", font=("Arial", 12, "bold"), bg=self.colors["white"])
        contrast_frame.pack(fill="x", padx=20, pady=10)

        tk.Label(contrast_frame, text="مستوى التباين:", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.contrast_var = tk.StringVar(value=self.settings.get("contrast", "normal"))
        contrast_combo = ttk.Combobox(contrast_frame, textvariable=self.contrast_var, values=["normal", "high", "low"], 
                                      font=("Arial", 11), width=15, state="readonly")
        contrast_combo.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        contrast_percent_frame = tk.LabelFrame(appearance_frame, text="نسبة تباين البرنامج", font=("Arial", 12, "bold"), bg=self.colors["white"])
        contrast_percent_frame.pack(fill="x", padx=20, pady=10)

        self.contrast_percent_var = tk.IntVar(value=self.settings.get("contrast_percent", 100))

        percent_label = tk.Label(contrast_percent_frame, text=f"{self.contrast_percent_var.get()}%", font=("Arial", 14, "bold"), 
                                bg=self.colors["white"], fg=self.colors["primary"])
        percent_label.pack(pady=5)

        def update_percent_label(val):
            percent_label.config(text=f"{int(float(val))}%")

        contrast_scale = tk.Scale(contrast_percent_frame, from_=50, to=200, orient="horizontal",
                                  variable=self.contrast_percent_var, font=("Arial", 10),
                                  bg=self.colors["white"], fg=self.colors["primary"],
                                  troughcolor=self.colors["secondary"], length=300,
                                  command=update_percent_label)
        contrast_scale.pack(padx=20, pady=5)

        tk.Label(contrast_percent_frame, text="50% (أقل تباين) ← → 200% (أعلى تباين)", 
                font=("Arial", 9), bg=self.colors["white"], fg="gray").pack(pady=2)

        # Window Opacity control
        opacity_frame = tk.LabelFrame(appearance_frame, text="شفافية نافذة البرنامج", font=("Arial", 12, "bold"), bg=self.colors["white"])
        opacity_frame.pack(fill="x", padx=20, pady=10)

        self.opacity_var = tk.IntVar(value=self.settings.get("window_opacity", 100))

        opacity_label = tk.Label(opacity_frame, text=f"{self.opacity_var.get()}%", font=("Arial", 14, "bold"), 
                                bg=self.colors["white"], fg=self.colors["primary"])
        opacity_label.pack(pady=5)

        def update_opacity_label(val):
            opacity_label.config(text=f"{int(float(val))}%")

        opacity_scale = tk.Scale(opacity_frame, from_=10, to=100, orient="horizontal",
                                variable=self.opacity_var, font=("Arial", 10),
                                bg=self.colors["white"], fg=self.colors["primary"],
                                troughcolor=self.colors["secondary"], length=300,
                                command=update_opacity_label)
        opacity_scale.pack(padx=20, pady=5)

        tk.Label(opacity_frame, text="10% (شفاف) ← → 100% (غير شفاف)", 
                font=("Arial", 9), bg=self.colors["white"], fg="gray").pack(pady=2)

        # Background image
        bg_frame = tk.LabelFrame(appearance_frame, text="خلفية البرنامج", font=("Arial", 12, "bold"), bg=self.colors["white"])
        bg_frame.pack(fill="x", padx=20, pady=10)

        self.bg_preview_label = tk.Label(bg_frame, bg=self.colors["white"], text="لا توجد خلفية")
        self.bg_preview_label.pack(pady=5)
        self.update_bg_preview()

        btn_bg_frame = tk.Frame(bg_frame, bg=self.colors["white"])
        btn_bg_frame.pack(pady=5)

        tk.Button(btn_bg_frame, text="📁 اختر صورة خلفية", font=("Arial", 11), bg=self.colors["secondary"], fg="white",
                  bd=0, padx=15, pady=5, cursor="hand2", command=self.choose_background).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        tk.Button(btn_bg_frame, text="🗑️ إزالة الخلفية", font=("Arial", 11), bg=self.colors["accent"], fg="white",
                  bd=0, padx=15, pady=5, cursor="hand2", command=self.remove_background).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        # Stock alert threshold
        alert_frame = tk.LabelFrame(appearance_frame, text="حد تنبيه المخزون", font=("Arial", 12, "bold"), bg=self.colors["white"])
        alert_frame.pack(fill="x", padx=20, pady=10)

        tk.Label(alert_frame, text="الحد الأدنى للتنبيه:", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.stock_alert_var = tk.IntVar(value=self.settings.get("stock_alert_threshold", 5))
        stock_alert_spin = tk.Spinbox(alert_frame, from_=1, to=100, width=10, font=("Arial", 11), textvariable=self.stock_alert_var)
        stock_alert_spin.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        tk.Button(appearance_frame, text="💾 تطبيق المظهر", font=("Arial", 14, "bold"), bg=self.colors["success"], fg="white",
                  bd=0, padx=30, pady=10, cursor="hand2", command=self.apply_appearance).pack(pady=20)

        # Tab 3: Receipt Settings
        receipt_frame = tk.Frame(notebook, bg=self.colors["white"])
        notebook.add(receipt_frame, text="إعدادات الإيصال")

        fields_frame = tk.LabelFrame(receipt_frame, text="حقول الإيصال", font=("Arial", 12, "bold"), bg=self.colors["white"])
        fields_frame.pack(fill="x", padx=20, pady=10)

        self.receipt_vars = {}
        all_fields = [
            ("store_name", "اسم المحل"),
            ("store_address", "العنوان"),
            ("store_phone", "رقم التليفون"),
            ("date", "التاريخ"),
            ("time", "الوقت"),
            ("items", "المنتجات"),
            ("subtotal", "الإجمالي"),
            ("tax", "الضريبة"),
            ("discount", "الخصم"),
            ("final", "الصافي"),
            ("payment_method", "طريقة الدفع"),
            ("thanks", "شكراً لزيارتكم")
        ]

        current_fields = self.settings.get("receipt_fields", [])

        for field_key, field_label in all_fields:
            var = tk.BooleanVar(value=field_key in current_fields)
            self.receipt_vars[field_key] = var
            tk.Checkbutton(fields_frame, text=field_label, variable=var, font=("Arial", 11), 
                          bg=self.colors["white"]).pack(anchor="e", padx=20, pady=2)

        custom_frame = tk.LabelFrame(receipt_frame, text="نص مخصص", font=("Arial", 12, "bold"), bg=self.colors["white"])
        custom_frame.pack(fill="x", padx=20, pady=10)

        tk.Label(custom_frame, text="نص إضافي في الإيصال:", font=("Arial", 11), bg=self.colors["white"]).pack(anchor="e", padx=20, pady=5)
        self.custom_text_entry = tk.Entry(custom_frame, font=("Arial", 11), width=50)
        self.custom_text_entry.insert(0, self.settings.get("receipt_custom_text", ""))
        self.custom_text_entry.pack(padx=20, pady=5)

        policy_frame = tk.LabelFrame(receipt_frame, text="سياسة الإرجاع والضمان", font=("Arial", 12, "bold"), bg=self.colors["white"])
        policy_frame.pack(fill="x", padx=20, pady=10)

        tk.Label(policy_frame, text="دباجة الإرجاع في الإيصال:", font=("Arial", 11), bg=self.colors["white"]).pack(anchor="e", padx=20, pady=5)
        self.return_policy_entry = tk.Entry(policy_frame, font=("Arial", 11), width=50)
        self.return_policy_entry.insert(0, self.settings.get("return_policy_text", ""))
        self.return_policy_entry.pack(padx=20, pady=5)

        tk.Label(policy_frame, text="فترة الإرجاع الافتراضية (يوم):", font=("Arial", 11), bg=self.colors["white"]).pack(anchor="e", padx=20, pady=5)
        self.default_return_period = tk.Spinbox(policy_frame, from_=1, to=365, width=10, font=("Arial", 11))
        self.default_return_period.delete(0, "end")
        self.default_return_period.insert(0, str(self.settings.get("return_period_default", 14)))
        self.default_return_period.pack(anchor="e", padx=20, pady=5)

        dim_frame = tk.LabelFrame(receipt_frame, text="أبعاد الإيصال", font=("Arial", 12, "bold"), bg=self.colors["white"])
        dim_frame.pack(fill="x", padx=20, pady=10)

        tk.Label(dim_frame, text="العرض:", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.receipt_width_entry = tk.Entry(dim_frame, font=("Arial", 11), width=8)
        self.receipt_width_entry.insert(0, str(self.settings.get("receipt_width", 350)))
        self.receipt_width_entry.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        tk.Label(dim_frame, text="الارتفاع:", font=("Arial", 11), bg=self.colors["white"]).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
        self.receipt_height_entry = tk.Entry(dim_frame, font=("Arial", 11), width=8)
        self.receipt_height_entry.insert(0, str(self.settings.get("receipt_height", 500)))
        self.receipt_height_entry.pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

        watermark_frame = tk.LabelFrame(receipt_frame, text="العلامة المائية", font=("Arial", 12, "bold"), bg=self.colors["white"])
        watermark_frame.pack(fill="x", padx=20, pady=10)

        tk.Label(watermark_frame, text="نص العلامة المائية:", font=("Arial", 11), bg=self.colors["white"]).pack(anchor="e", padx=20, pady=5)
        self.watermark_entry = tk.Entry(watermark_frame, font=("Arial", 11), width=40)
        self.watermark_entry.insert(0, self.settings.get("receipt_watermark", ""))
        self.watermark_entry.pack(padx=20, pady=5)
        tk.Label(watermark_frame, text="(اتركه فارغاً لاستخدام اسم المحل)", font=("Arial", 9), bg=self.colors["white"], fg="gray").pack(anchor="e", padx=20)

        tk.Label(watermark_frame, text="شفافية العلامة المائية (%):", font=("Arial", 11), bg=self.colors["white"]).pack(anchor="e", padx=20, pady=5)
        self.watermark_opacity_var = tk.StringVar(value=str(self.settings.get("receipt_watermark_opacity", 30)))
        watermark_opacity_entry = tk.Entry(watermark_frame, textvariable=self.watermark_opacity_var, font=("Arial", 11), width=8)
        watermark_opacity_entry.pack(anchor="e", padx=20, pady=5)

        self.show_logo_var = tk.BooleanVar(value=self.settings.get("receipt_show_logo", True))
        tk.Checkbutton(receipt_frame, text="إظهار اللوجو في الإيصال", variable=self.show_logo_var, 
                      font=("Arial", 11), bg=self.colors["white"]).pack(anchor="e", padx=20, pady=5)

        tk.Button(receipt_frame, text="💾 حفظ إعدادات الإيصال", font=("Arial", 14, "bold"), bg=self.colors["success"], fg="white",
                  bd=0, padx=30, pady=10, cursor="hand2", command=self.save_receipt_settings).pack(pady=20)

        # Tab 4: Users Management (Admin only)
        if self.current_user.get("role") == "admin":
            users_frame = tk.Frame(notebook, bg=self.colors["white"])
            notebook.add(users_frame, text="إدارة المستخدمين")

            users_list_frame = tk.LabelFrame(users_frame, text="المستخدمين", font=("Arial", 12, "bold"), bg=self.colors["white"])
            users_list_frame.pack(fill="both", expand=True, padx=20, pady=10)

            self.users_tree = ttk.Treeview(users_list_frame, columns=("id", "username", "name", "role", "status"), show="headings", height=10)
            self.users_tree.heading("id", text="#")
            self.users_tree.heading("username", text="اسم المستخدم")
            self.users_tree.heading("name", text="الاسم الكامل")
            self.users_tree.heading("role", text="الدور")
            self.users_tree.heading("status", text="الحالة")
            self.users_tree.pack(fill="both", expand=True, padx=10, pady=5)
            self.users_tree.bind("<Double-1>", lambda e: self.edit_user_dialog())

            btn_frame = tk.Frame(users_frame, bg=self.colors["white"])
            btn_frame.pack(fill="x", padx=20, pady=5)

            tk.Button(btn_frame, text="➕ إضافة مستخدم", font=("Arial", 11), bg=self.colors["success"], fg="white",
                      bd=0, padx=15, pady=5, cursor="hand2", command=self.add_user_dialog).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)
            tk.Button(btn_frame, text="🗑️ حذف", font=("Arial", 11), bg=self.colors["accent"], fg="white",
                      bd=0, padx=15, pady=5, cursor="hand2", command=self.delete_user).pack(side="right" if self.lang.current_lang == "ar" else "left", padx=5)

            self.load_users_table()

        # Tab 5: Change Password (for all users)
        password_frame = tk.Frame(notebook, bg=self.colors["white"])
        notebook.add(password_frame, text="تغيير كلمة المرور")

        tk.Label(password_frame, text=self.lang.get("change_password"), font=("Arial", 16, "bold"), bg=self.colors["white"]).pack(pady=20)

        tk.Label(password_frame, text=self.lang.get("current_password") + ":", font=("Arial", 12), bg=self.colors["white"]).pack(pady=5)
        current_pass_entry = tk.Entry(password_frame, font=("Arial", 12), width=30, show="*")
        current_pass_entry.pack()

        tk.Label(password_frame, text=self.lang.get("new_password") + ":", font=("Arial", 12), bg=self.colors["white"]).pack(pady=5)
        new_pass_entry = tk.Entry(password_frame, font=("Arial", 12), width=30, show="*")
        new_pass_entry.pack()

        tk.Label(password_frame, text=self.lang.get("confirm_password") + ":", font=("Arial", 12), bg=self.colors["white"]).pack(pady=5)
        confirm_pass_entry = tk.Entry(password_frame, font=("Arial", 12), width=30, show="*")
        confirm_pass_entry.pack()

        def change_password():
            current = current_pass_entry.get().strip()
            new = new_pass_entry.get().strip()
            confirm = confirm_pass_entry.get().strip()

            if not current or not new or not confirm:
                messagebox.showwarning(self.lang.get("warning"), "أدخل جميع الحقول")
                return

            if new != confirm:
                messagebox.showerror(self.lang.get("error"), self.lang.get("password_mismatch"))
                return

            user = self.db.fetchone("SELECT * FROM users WHERE id = ? AND password = ?", 
                                     (self.current_user["id"], current))
            if not user:
                messagebox.showerror(self.lang.get("error"), self.lang.get("wrong_password"))
                return

            self.db.execute("UPDATE users SET password = ? WHERE id = ?", (new, self.current_user["id"]))
            messagebox.showinfo(self.lang.get("success"), self.lang.get("password_changed"))
            current_pass_entry.delete(0, "end")
            new_pass_entry.delete(0, "end")
            confirm_pass_entry.delete(0, "end")

        tk.Button(password_frame, text="🔑 " + self.lang.get("change_password"), font=("Arial", 14, "bold"), 
                 bg=self.colors["success"], fg="white", bd=0, padx=30, pady=10, 
                 cursor="hand2", command=change_password).pack(pady=20)

    def load_users_table(self):
        if hasattr(self, 'users_tree'):
            for item in self.users_tree.get_children():
                self.users_tree.delete(item)
            users = self.db.fetchall("SELECT id, username, full_name, role, is_active FROM users ORDER BY id")
            for u in users:
                status = "✅ نشط" if u[4] else "❌ معطل"
                role_display = "مدير" if u[3] == "admin" else "مستخدم"
                self.users_tree.insert("", "end", values=(u[0], u[1], u[2], role_display, status))

    def add_user_dialog(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("إضافة مستخدم جديد")
        dialog.geometry("500x600")
        dialog.transient(self.root)
        self.apply_background_to_dialog(dialog)

        tk.Label(dialog, text="اسم المستخدم:", font=("Arial", 11)).pack(pady=5)
        username_entry = tk.Entry(dialog, font=("Arial", 11), width=30)
        username_entry.pack()

        tk.Label(dialog, text="كلمة المرور:", font=("Arial", 11)).pack(pady=5)
        password_entry = tk.Entry(dialog, font=("Arial", 11), width=30, show="*")
        password_entry.pack()

        tk.Label(dialog, text="الاسم الكامل:", font=("Arial", 11)).pack(pady=5)
        fullname_entry = tk.Entry(dialog, font=("Arial", 11), width=30)
        fullname_entry.pack()

        tk.Label(dialog, text="الدور:", font=("Arial", 11)).pack(pady=5)
        role_var = tk.StringVar(value="user")
        ttk.Combobox(dialog, textvariable=role_var, values=["admin", "user"], font=("Arial", 11), state="readonly").pack()

        tk.Label(dialog, text="الشاشات المسموح بها:", font=("Arial", 12, "bold")).pack(pady=10)
        screens_frame = tk.Frame(dialog)
        screens_frame.pack(pady=5)

        screen_vars = {}
        screens = [
            ("sales", "صفحة البيع"),
            ("products", "المنتجات"),
            ("customers", "العملاء"),
            ("reports", "التقارير"),
            ("transactions", "المعاملات"),
            ("returns", "المرتجعات"),
            ("inventory", "الجرد"),
            ("shifts", "الورديات"),
            ("settings", "الإعدادات")
        ]

        for key, label in screens:
            var = tk.BooleanVar(value=True)
            screen_vars[key] = var
            tk.Checkbutton(screens_frame, text=label, variable=var, font=("Arial", 10)).pack(anchor="e")

        def save():
            username = username_entry.get().strip()
            password = password_entry.get().strip()
            if not username or not password:
                messagebox.showwarning("تنبيه", "أدخل اسم المستخدم وكلمة المرور")
                return

            selected_screens = [k for k, v in screen_vars.items() if v.get()]

            try:
                self.db.execute(
                    "INSERT INTO users (username, password, full_name, role, is_active, created_at, permissions, screens) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (username, password, fullname_entry.get(), role_var.get(), 1,
                     datetime.now().strftime("%Y-%m-%d %H:%M"),
                     '{}',
                     json.dumps(selected_screens))
                )
                self.load_users_table()
                dialog.destroy()
                messagebox.showinfo("تم", "تم إضافة المستخدم بنجاح")
            except sqlite3.IntegrityError:
                messagebox.showerror("خطأ", "اسم المستخدم موجود بالفعل")
            except Exception as e:
                messagebox.showerror("خطأ", str(e))

        tk.Button(dialog, text="💾 حفظ", font=("Arial", 12), bg=self.colors["success"], fg="white",
                  bd=0, padx=20, pady=5, command=save).pack(pady=20)

    def edit_user_dialog(self):
        selected = self.users_tree.selection()
        if not selected:
            messagebox.showwarning("تنبيه", "اختر مستخدم")
            return
        user_id = self.users_tree.item(selected[0])["values"][0]
        user = self.db.fetchone("SELECT * FROM users WHERE id = ?", (user_id,))
        if not user:
            return

        dialog = tk.Toplevel(self.root)
        dialog.title("تعديل مستخدم")
        dialog.geometry("500x600")
        dialog.transient(self.root)
        self.apply_background_to_dialog(dialog)

        tk.Label(dialog, text="اسم المستخدم:", font=("Arial", 11)).pack(pady=5)
        username_entry = tk.Entry(dialog, font=("Arial", 11), width=30)
        username_entry.insert(0, user[1])
        username_entry.config(state="readonly")
        username_entry.pack()

        tk.Label(dialog, text="كلمة المرور الجديدة (اتركها فارغة للإبقاء على القديمة):", font=("Arial", 11)).pack(pady=5)
        password_entry = tk.Entry(dialog, font=("Arial", 11), width=30, show="*")
        password_entry.pack()

        tk.Label(dialog, text="الاسم الكامل:", font=("Arial", 11)).pack(pady=5)
        fullname_entry = tk.Entry(dialog, font=("Arial", 11), width=30)
        fullname_entry.insert(0, user[3] or "")
        fullname_entry.pack()

        tk.Label(dialog, text="الدور:", font=("Arial", 11)).pack(pady=5)
        role_var = tk.StringVar(value=user[4])
        ttk.Combobox(dialog, textvariable=role_var, values=["admin", "user"], font=("Arial", 11), state="readonly").pack()

        tk.Label(dialog, text="الحالة:", font=("Arial", 11)).pack(pady=5)
        active_var = tk.BooleanVar(value=bool(user[5]))
        tk.Checkbutton(dialog, text="نشط", variable=active_var, font=("Arial", 11)).pack()

        tk.Label(dialog, text="الشاشات المسموح بها:", font=("Arial", 12, "bold")).pack(pady=10)
        screens_frame = tk.Frame(dialog)
        screens_frame.pack(pady=5)

        current_screens = json.loads(user[8]) if user[8] else []
        screen_vars = {}
        screens = [
            ("sales", "صفحة البيع"),
            ("products", "المنتجات"),
            ("customers", "العملاء"),
            ("reports", "التقارير"),
            ("transactions", "المعاملات"),
            ("returns", "المرتجعات"),
            ("inventory", "الجرد"),
            ("shifts", "الورديات"),
            ("settings", "الإعدادات")
        ]

        for key, label in screens:
            var = tk.BooleanVar(value=key in current_screens)
            screen_vars[key] = var
            tk.Checkbutton(screens_frame, text=label, variable=var, font=("Arial", 10)).pack(anchor="e")

        def save():
            selected_screens = [k for k, v in screen_vars.items() if v.get()]

            if password_entry.get().strip():
                self.db.execute(
                    "UPDATE users SET password=?, full_name=?, role=?, is_active=?, screens=? WHERE id=?",
                    (password_entry.get(), fullname_entry.get(), role_var.get(), 
                     1 if active_var.get() else 0, json.dumps(selected_screens), user_id)
                )
            else:
                self.db.execute(
                    "UPDATE users SET full_name=?, role=?, is_active=?, screens=? WHERE id=?",
                    (fullname_entry.get(), role_var.get(), 
                     1 if active_var.get() else 0, json.dumps(selected_screens), user_id)
                )

            self.load_users_table()
            dialog.destroy()
            messagebox.showinfo("تم", "تم تعديل المستخدم بنجاح")

        tk.Button(dialog, text="💾 حفظ التعديلات", font=("Arial", 12), bg=self.colors["success"], fg="white",
                  bd=0, padx=20, pady=5, command=save).pack(pady=20)

    def delete_user(self):
        selected = self.users_tree.selection()
        if not selected:
            messagebox.showwarning("تنبيه", "اختر مستخدم")
            return
        user_id = self.users_tree.item(selected[0])["values"][0]
        if user_id == 1:
            messagebox.showwarning("تنبيه", "لا يمكن حذف المستخدم المدير الافتراضي")
            return
        if messagebox.askyesno("تأكيد", "هل تريد حذف هذا المستخدم؟"):
            self.db.execute("DELETE FROM users WHERE id = ?", (user_id,))
            self.load_users_table()

    def update_settings_logo(self):
        logo_path = self.settings.get("store_logo")
        if logo_path and os.path.exists(logo_path):
            try:
                img = Image.open(logo_path)
                img = img.resize((100, 100))
                photo = ImageTk.PhotoImage(img)
                self.settings_logo_label.config(image=photo)
                self.settings_logo_label.image = photo
            except:
                self.settings_logo_label.config(text="🖼️", font=("Arial", 30))
        else:
            self.settings_logo_label.config(text="🖼️", font=("Arial", 30))

    def update_bg_preview(self):
        bg_path = self.settings.get("background_image")
        if bg_path and os.path.exists(bg_path):
            try:
                img = Image.open(bg_path)
                img = img.resize((150, 100))
                photo = ImageTk.PhotoImage(img)
                self.bg_preview_label.config(image=photo, text="")
                self.bg_preview_label.image = photo
            except:
                self.bg_preview_label.config(text="لا توجد خلفية", image="")
        else:
            self.bg_preview_label.config(text="لا توجد خلفية", image="")

    def choose_logo(self):
        file_path = filedialog.askopenfilename(filetypes=[("Image files", "*.png *.jpg *.jpeg *.gif *.bmp")])
        if file_path:
            self.settings.set("store_logo", file_path)
            self.update_settings_logo()
            self.update_logo_display()
            self.update_window_icon()
            self.update_header_logo()

    def choose_background(self):
        file_path = filedialog.askopenfilename(filetypes=[("Image files", "*.png *.jpg *.jpeg *.gif *.bmp")])
        if file_path:
            self.settings.set("background_image", file_path)
            self.update_bg_preview()
            self.apply_background_image()

    def remove_background(self):
        self.settings.set("background_image", "")
        self.update_bg_preview()
        if hasattr(self, 'bg_label'):
            self.bg_label.destroy()
            delattr(self, 'bg_label')

    def save_settings(self):
        for key, entry in self.settings_entries.items():
            self.settings.set(key, entry.get())
        self.store_name_label.config(text=self.settings.get("store_name"))
        self.header_store_label.config(text=self.settings.get("store_name"))
        messagebox.showinfo(self.lang.get("success"), self.lang.get("settings_saved"))

    def apply_appearance(self):
        self.settings.set("theme", self.theme_var.get())
        self.settings.set("contrast", self.contrast_var.get())
        self.settings.set("language", self.lang_var.get())
        self.settings.set("clock_style", self.clock_var.get())

        contrast_percent = self.contrast_percent_var.get()
        if contrast_percent < 50:
            contrast_percent = 50
        elif contrast_percent > 200:
            contrast_percent = 200
        self.settings.set("contrast_percent", contrast_percent)

        opacity = self.opacity_var.get()
        if opacity < 10:
            opacity = 10
        elif opacity > 100:
            opacity = 100
        self.settings.set("window_opacity", opacity)

        self.settings.set("stock_alert_threshold", self.stock_alert_var.get())

        messagebox.showinfo(self.lang.get("success"), "تم حفظ إعدادات المظهر. يرجى إعادة تشغيل البرنامج لتطبيق التغييرات.")

    def save_receipt_settings(self):
        selected_fields = [k for k, v in self.receipt_vars.items() if v.get()]
        self.settings.set("receipt_fields", selected_fields)
        self.settings.set("receipt_custom_text", self.custom_text_entry.get())
        self.settings.set("receipt_width", int(self.receipt_width_entry.get() or 350))
        self.settings.set("receipt_height", int(self.receipt_height_entry.get() or 500))
        self.settings.set("receipt_show_logo", self.show_logo_var.get())
        self.settings.set("receipt_watermark", self.watermark_entry.get())
        self.settings.set("return_policy_text", self.return_policy_entry.get())
        self.settings.set("return_period_default", int(self.default_return_period.get() or 14))
        try:
            opacity = int(self.watermark_opacity_var.get())
            if opacity < 0:
                opacity = 0
            elif opacity > 100:
                opacity = 100
            self.settings.set("receipt_watermark_opacity", opacity)
        except:
            self.settings.set("receipt_watermark_opacity", 30)
        messagebox.showinfo(self.lang.get("success"), "تم حفظ إعدادات الإيصال بنجاح")


if __name__ == "__main__":
    def start_app(user):
        root = tk.Tk()
        app = ComputerStoreApp(root, user)
        root.mainloop()

    login_root = tk.Tk()
    login = LoginWindow(login_root, start_app)
    login_root.mainloop()