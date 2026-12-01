import sys
from pathlib import Path
from time import monotonic

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QAction, QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from database import Database
from dialogs import ProductDialog, ProductHistoryDialog, SettingsDialog
from notifications import (
    InAppToast,
    NotificationBellButton,
    NotificationPopover,
    UpdateDialog,
)
from theme import (
    APP_NAME,
    APP_SUBTITLE,
    StyledCheckBox,
    StyledComboBox,
    build_stylesheet,
    cleanup_unused_images,
    format_money,
    format_quantity,
    get_banner_style,
    is_low_stock,
    make_rounded_pixmap,
    migrate_legacy_images,
    resolve_app_path,
    save_image_copy,
)
from updater import UpdateCheckWorker, get_current_version


class ClickableCategoryCard(QFrame):
    """Category card that navigates to the category's products when clicked."""

    def __init__(self, category_name, on_open_category, parent=None):
        super().__init__(parent)
        self.category_name = category_name
        self.on_open_category = on_open_category
        self.setObjectName("CategoryCard")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.on_open_category(self.category_name)
        super().mousePressEvent(event)


class StockVaultApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"{APP_NAME} — {APP_SUBTITLE}")
        self.setMinimumSize(780, 620)
        self.resize(1000, 680)

        self.db = Database()
        migrate_legacy_images(self.db)
        cleanup_unused_images(self.db)
        self.theme_name = self.db.get_setting("theme", "dark")
        self.current_user = None
        self.active_section = "inventory"
        self.view_mode = "list"
        self._all_products = []
        self._filtered_products = []
        self._last_grid_cols = 0
        self._last_cat_cols = 0

        # Notifications & GitHub update state
        self._available_update = None
        self._dismissed_update_tag = None
        self._update_unread = False
        self._pending_update_toast = False
        self._is_checking_updates = False
        self._update_status_text = f"Up to date (v{get_current_version()})"
        self._update_check_worker = None

        self._low_stock_products = []
        self._unread_low_stock_keys = set()
        self._known_low_stock_keys = set()
        self._low_stock_initialized = False

        self.stack = QStackedWidget()
        self.setCentralWidget(self.stack)

        self.login_page = self.build_login_page()
        self.signup_page = self.build_signup_page()
        self.warehouse_page = self.build_warehouse_page()

        self.stack.addWidget(self.login_page)
        self.stack.addWidget(self.signup_page)
        self.stack.addWidget(self.warehouse_page)

        self.notification_popover = NotificationPopover(
            parent=self,
            on_install_update=self.open_update_dialog,
            on_dismiss_update=self.dismiss_update_notification,
            on_view_product=self.focus_product_from_notification,
            on_restock_product=self.restock_product_from_notification,
            on_mark_all_read=self.mark_all_notifications_read,
        )
        self.in_app_toast = InAppToast(self)

        self.apply_theme(self.theme_name)

        remembered_user = (self.db.get_setting("remembered_user", "") or "").strip()
        if remembered_user and self.db.user_exists(remembered_user):
            self.current_user = remembered_user
            self.show_warehouse()
        else:
            if remembered_user:
                self.db.set_setting("remembered_user", "")
            self.show_login()

        # Automatic GitHub update check on startup and every 30 minutes
        QTimer.singleShot(1500, lambda: self.check_for_updates(manual=False))
        self._update_timer = QTimer(self)
        self._update_timer.setInterval(30 * 60 * 1000)
        self._update_timer.timeout.connect(lambda: self.check_for_updates(manual=False))
        self._update_timer.start()

    def apply_theme(self, theme_name):
        self.theme_name = theme_name
        self.db.set_setting("theme", theme_name)
        app = QApplication.instance()
        if app:
            app.setStyleSheet(build_stylesheet(theme_name))
        self.signup_status.setStyleSheet(get_banner_style("error", theme_name))
        self.notification_btn.set_theme(theme_name)
        self._update_avatar_button()
        if self.stack.currentWidget() == self.warehouse_page:
            self.render_products()
            self.render_categories()

    # ---------- LOGIN PAGE ----------
    def build_login_page(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setObjectName("Card")
        card.setFixedWidth(400)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(12)

        title = QLabel(APP_NAME)
        title.setObjectName("Title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        subtitle = QLabel(f"Sign in to {APP_SUBTITLE}")
        subtitle.setObjectName("Subtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.login_status = QLabel()
        self.login_status.setWordWrap(True)
        self.login_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.login_status.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum
        )
        self.login_status.setMinimumHeight(40)
        self.login_status.hide()

        user_lbl = QLabel("Username")
        user_lbl.setObjectName("FieldLabel")
        self.login_user = QLineEdit()
        self.login_user.setPlaceholderText("Enter your username")

        pass_lbl = QLabel("Password")
        pass_lbl.setObjectName("FieldLabel")
        self.login_pass = QLineEdit()
        self.login_pass.setPlaceholderText("Enter your password")
        self.login_pass.setEchoMode(QLineEdit.EchoMode.Password)

        self.remember_me_checkbox = StyledCheckBox("Remember me")

        login_btn = QPushButton("Log In")
        login_btn.setObjectName("PrimaryButton")
        login_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        login_btn.clicked.connect(self.handle_login)

        signup_btn = QPushButton("Don't have an account? Sign Up")
        signup_btn.setObjectName("SecondaryButton")
        signup_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        signup_btn.clicked.connect(self.show_signup)

        self.login_user.returnPressed.connect(self.login_pass.setFocus)
        self.login_pass.returnPressed.connect(self.handle_login)

        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(4)
        layout.addWidget(self.login_status)
        layout.addWidget(user_lbl)
        layout.addWidget(self.login_user)
        layout.addWidget(pass_lbl)
        layout.addWidget(self.login_pass)
        layout.addSpacing(2)
        layout.addWidget(self.remember_me_checkbox)
        layout.addSpacing(6)
        layout.addWidget(login_btn)
        layout.addWidget(signup_btn)

        outer.addWidget(card)
        return page

    # ---------- SIGN UP PAGE ----------
    def build_signup_page(self):
        page = QWidget()
        outer = QVBoxLayout(page)
        outer.setAlignment(Qt.AlignmentFlag.AlignCenter)

        card = QFrame()
        card.setObjectName("Card")
        card.setFixedWidth(400)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(32, 32, 32, 32)
        layout.setSpacing(10)

        title = QLabel("Create Account")
        title.setObjectName("Title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        subtitle = QLabel(f"Sign up to start tracking with {APP_NAME}")
        subtitle.setObjectName("Subtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)

        self.signup_status = QLabel()
        self.signup_status.setWordWrap(True)
        self.signup_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.signup_status.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum
        )
        self.signup_status.setMinimumHeight(40)
        self.signup_status.hide()

        user_lbl = QLabel("Username")
        user_lbl.setObjectName("FieldLabel")
        self.signup_user = QLineEdit()
        self.signup_user.setPlaceholderText("Choose a username")

        pass1_lbl = QLabel("Password")
        pass1_lbl.setObjectName("FieldLabel")
        self.signup_pass1 = QLineEdit()
        self.signup_pass1.setPlaceholderText("Create a password")
        self.signup_pass1.setEchoMode(QLineEdit.EchoMode.Password)

        pass2_lbl = QLabel("Confirm Password")
        pass2_lbl.setObjectName("FieldLabel")
        self.signup_pass2 = QLineEdit()
        self.signup_pass2.setPlaceholderText("Re-enter your password")
        self.signup_pass2.setEchoMode(QLineEdit.EchoMode.Password)

        create_btn = QPushButton("Sign Up")
        create_btn.setObjectName("PrimaryButton")
        create_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        create_btn.clicked.connect(self.handle_signup)

        back_btn = QPushButton("Back to Log In")
        back_btn.setObjectName("SecondaryButton")
        back_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        back_btn.clicked.connect(lambda: self.show_login())

        self.signup_user.returnPressed.connect(self.signup_pass1.setFocus)
        self.signup_pass1.returnPressed.connect(self.signup_pass2.setFocus)
        self.signup_pass2.returnPressed.connect(self.handle_signup)

        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(4)
        layout.addWidget(self.signup_status)
        layout.addWidget(user_lbl)
        layout.addWidget(self.signup_user)
        layout.addWidget(pass1_lbl)
        layout.addWidget(self.signup_pass1)
        layout.addWidget(pass2_lbl)
        layout.addWidget(self.signup_pass2)
        layout.addSpacing(8)
        layout.addWidget(create_btn)
        layout.addWidget(back_btn)

        outer.addWidget(card)
        return page

    # ---------- MAIN WAREHOUSE PAGE ----------
    def build_warehouse_page(self):
        page = QWidget()
        root_layout = QVBoxLayout(page)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        header = QFrame()
        header.setObjectName("HeaderBar")
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(24, 12, 24, 12)
        header_layout.setSpacing(14)

        brand_col = QVBoxLayout()
        brand_col.setSpacing(0)
        brand = QLabel(APP_NAME)
        brand.setObjectName("Title")
        brand.setStyleSheet("font-size: 19px;")
        brand_sub = QLabel(APP_SUBTITLE)
        brand_sub.setObjectName("Subtitle")
        brand_sub.setStyleSheet("font-size: 11px;")
        brand_col.addWidget(brand)
        brand_col.addWidget(brand_sub)

        self.nav_inventory_btn = QPushButton("Inventory")
        self.nav_inventory_btn.setObjectName("NavTab")
        self.nav_inventory_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nav_inventory_btn.clicked.connect(lambda: self.set_section("inventory"))

        self.nav_categories_btn = QPushButton("Categories")
        self.nav_categories_btn.setObjectName("NavTab")
        self.nav_categories_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.nav_categories_btn.clicked.connect(lambda: self.set_section("categories"))

        self.notification_btn = NotificationBellButton(theme_name=self.theme_name)
        self.notification_btn.clicked.connect(self.open_notifications_popover)

        self.avatar_btn = QPushButton("U")
        self.avatar_btn.setObjectName("AvatarButton")
        self.avatar_btn.setToolTip("Account & Settings")
        self.avatar_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.avatar_btn.clicked.connect(self.open_profile_menu)

        header_layout.addLayout(brand_col)
        header_layout.addSpacing(18)
        header_layout.addWidget(self.nav_inventory_btn)
        header_layout.addWidget(self.nav_categories_btn)
        header_layout.addStretch()
        header_layout.addWidget(self.notification_btn)
        header_layout.addWidget(self.avatar_btn)

        root_layout.addWidget(header)

        self.content_stack = QStackedWidget()
        self.inventory_subpage = self._build_inventory_subpage()
        self.categories_subpage = self._build_categories_subpage()
        self.content_stack.addWidget(self.inventory_subpage)
        self.content_stack.addWidget(self.categories_subpage)

        root_layout.addWidget(self.content_stack, 1)

        self._update_nav_styles()
        self._update_toggle_styles()
        return page

    def _build_inventory_subpage(self):
        subpage = QWidget()
        body = QVBoxLayout(subpage)
        body.setContentsMargins(24, 18, 24, 20)
        body.setSpacing(14)

        # Warehouse + Financial KPI Cards
        stats_row = QHBoxLayout()
        stats_row.setSpacing(10)

        self.total_products_val = QLabel("0")
        self.total_products_val.setObjectName("StatValue")
        stats_row.addWidget(self.make_stat_card("Total Products", self.total_products_val))

        self.low_stock_val = QLabel("0")
        self.low_stock_val.setObjectName("StatValue")
        stats_row.addWidget(self.make_stat_card("Low Stock Alerts", self.low_stock_val))

        self.inventory_cost_val = QLabel("$0.00")
        self.inventory_cost_val.setObjectName("StatValue")
        stats_row.addWidget(self.make_stat_card("Inventory Cost", self.inventory_cost_val))

        self.potential_rev_val = QLabel("$0.00")
        self.potential_rev_val.setObjectName("StatValue")
        stats_row.addWidget(self.make_stat_card("Potential Revenue", self.potential_rev_val))

        self.est_profit_val = QLabel("$0.00")
        self.est_profit_val.setObjectName("StatValue")
        stats_row.addWidget(self.make_stat_card("Est. Profit", self.est_profit_val))

        body.addLayout(stats_row)

        # Toolbar: Search + Category Filter + Sort + List/Grid + Green "+ Add Product"
        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search products...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self.apply_filters)

        self.category_filter = StyledComboBox()
        self.category_filter.setFixedWidth(155)
        self.category_filter.currentTextChanged.connect(self.apply_filters)

        self.sort_combo = StyledComboBox()
        self.sort_combo.setFixedWidth(168)
        self.sort_combo.addItem("Name: A–Z", "name_asc")
        self.sort_combo.addItem("Name: Z–A", "name_desc")
        self.sort_combo.addItem("Price: High → Low", "price_desc")
        self.sort_combo.addItem("Price: Low → High", "price_asc")
        self.sort_combo.addItem("Date: Newest", "date_desc")
        self.sort_combo.addItem("Date: Oldest", "date_asc")
        self.sort_combo.currentIndexChanged.connect(self.apply_filters)

        self.list_view_btn = QPushButton("☰  List")
        self.list_view_btn.setObjectName("ViewToggle")
        self.list_view_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.list_view_btn.clicked.connect(lambda: self.set_view_mode("list"))

        self.grid_view_btn = QPushButton("⊞  Grid")
        self.grid_view_btn.setObjectName("ViewToggle")
        self.grid_view_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.grid_view_btn.clicked.connect(lambda: self.set_view_mode("grid"))

        add_btn = QPushButton("+  Add Product")
        add_btn.setObjectName("AddProductToolbarBtn")
        add_btn.setToolTip("Add a new product to inventory")
        add_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_btn.clicked.connect(self.open_add_product)

        toolbar.addWidget(self.search_input, 1)
        toolbar.addWidget(self.category_filter)
        toolbar.addWidget(self.sort_combo)
        toolbar.addWidget(self.list_view_btn)
        toolbar.addWidget(self.grid_view_btn)
        toolbar.addWidget(add_btn)
        body.addLayout(toolbar)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.products_container = QWidget()
        self.products_container.setStyleSheet("background: transparent;")
        self.scroll_area.setWidget(self.products_container)

        body.addWidget(self.scroll_area)
        return subpage

    def _build_categories_subpage(self):
        subpage = QWidget()
        body = QVBoxLayout(subpage)
        body.setContentsMargins(24, 18, 24, 20)
        body.setSpacing(14)

        top_bar = QHBoxLayout()
        top_bar.setSpacing(12)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title = QLabel("Categories")
        title.setObjectName("Title")
        title.setStyleSheet("font-size: 20px;")
        subtitle = QLabel("Click any category to view its products, or use ⋮ to manage")
        subtitle.setObjectName("Subtitle")
        title_col.addWidget(title)
        title_col.addWidget(subtitle)

        add_cat_btn = QPushButton("+  New Category")
        add_cat_btn.setObjectName("AddProductToolbarBtn")
        add_cat_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_cat_btn.clicked.connect(self.add_category_prompt)

        top_bar.addLayout(title_col)
        top_bar.addStretch()
        top_bar.addWidget(add_cat_btn)
        body.addLayout(top_bar)

        self.cat_scroll_area = QScrollArea()
        self.cat_scroll_area.setWidgetResizable(True)
        self.cat_scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self.categories_container = QWidget()
        self.categories_container.setStyleSheet("background: transparent;")
        self.cat_scroll_area.setWidget(self.categories_container)

        body.addWidget(self.cat_scroll_area)
        return subpage

    def make_stat_card(self, label_text, value_widget):
        card = QFrame()
        card.setObjectName("StatCard")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(14, 11, 14, 11)
        layout.setSpacing(2)

        lbl = QLabel(label_text)
        lbl.setObjectName("StatLabel")
        layout.addWidget(lbl)
        layout.addWidget(value_widget)
        return card

    def _update_nav_styles(self):
        self.nav_inventory_btn.setProperty("active", self.active_section == "inventory")
        self.nav_categories_btn.setProperty("active", self.active_section == "categories")
        for btn in (self.nav_inventory_btn, self.nav_categories_btn):
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def set_section(self, section):
        self.active_section = section
        self._update_nav_styles()
        if section == "inventory":
            self.content_stack.setCurrentWidget(self.inventory_subpage)
            self.refresh_products()
        else:
            self.content_stack.setCurrentWidget(self.categories_subpage)
            self._last_cat_cols = 0
            self.render_categories()

    def _update_avatar_button(self):
        if not self.current_user:
            return
        avatar_path = self.db.get_user_avatar(self.current_user)
        resolved_avatar = resolve_app_path(avatar_path)
        if resolved_avatar and resolved_avatar.is_file():
            pix = make_rounded_pixmap(
                avatar_path, 36, 36, radius=18, theme_name=self.theme_name
            )
            self.avatar_btn.setText("")
            self.avatar_btn.setIcon(QIcon(pix))
            self.avatar_btn.setIconSize(pix.size())
        else:
            self.avatar_btn.setIcon(QIcon())
            self.avatar_btn.setText(self.current_user[0].upper())
        self.avatar_btn.repaint()

    def _create_styled_menu(self):
        menu = QMenu(self)
        menu.setWindowFlags(
            menu.windowFlags()
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        return menu

    def open_profile_menu(self):
        menu = self._create_styled_menu()

        user_action = QAction(f"Signed in as @{self.current_user}", self)
        user_action.setEnabled(False)
        menu.addAction(user_action)
        menu.addSeparator()

        settings_action = QAction("Settings", self)
        settings_action.triggered.connect(self.open_settings)
        menu.addAction(settings_action)

        menu.addSeparator()

        logout_action = QAction("Log Out", self)
        logout_action.triggered.connect(self.handle_logout)
        menu.addAction(logout_action)

        pos = self.avatar_btn.mapToGlobal(self.avatar_btn.rect().bottomRight())
        pos.setX(pos.x() - menu.sizeHint().width())
        menu.exec(pos)

    def open_settings(self):
        avatar_path = self.db.get_user_avatar(self.current_user)

        def on_avatar_change(new_path):
            self.db.set_user_avatar(self.current_user, new_path)
            cleanup_unused_images(self.db)
            self._update_avatar_button()

        def on_username_change(new_name):
            old_name = self.current_user
            self.current_user = new_name
            if self.db.get_setting("remembered_user", "") == old_name:
                self.db.set_setting("remembered_user", new_name)
            self._update_avatar_button()

        def on_update_sync(info, status_text):
            self._available_update = info
            self._update_status_text = status_text
            if info is not None:
                self._dismissed_update_tag = None
                self._update_unread = True
            else:
                self._update_unread = False
            self._refresh_notification_ui()

        dialog = SettingsDialog(
            db=self.db,
            username=self.current_user,
            current_theme=self.theme_name,
            avatar_path=avatar_path,
            on_theme_change=self.apply_theme,
            on_avatar_change=on_avatar_change,
            on_username_change=on_username_change,
            available_update=self._available_update,
            on_update_sync=on_update_sync,
            update_status_text=self._update_status_text,
            parent=self,
        )
        dialog.exec()

    # ---------- NOTIFICATIONS & GITHUB UPDATES ----------
    def _active_update_for_display(self):
        if (
            self._available_update
            and self._available_update.tag_name != self._dismissed_update_tag
        ):
            return self._available_update
        return None

    def _unread_notification_count(self):
        update_count = 1 if (self._active_update_for_display() and self._update_unread) else 0
        return update_count + len(self._unread_low_stock_keys)

    def _refresh_notification_ui(self):
        active_upd = self._active_update_for_display()
        unread_total = self._unread_notification_count()
        self.notification_btn.set_badge_state(
            unread_total, has_update=active_upd is not None
        )
        if self.notification_popover.isVisible():
            self._populate_notifications_popover()

    def _populate_notifications_popover(self):
        active_upd = self._active_update_for_display()
        self.notification_popover.populate(
            update_info=active_upd,
            update_unread=self._update_unread,
            low_stock_items=self._low_stock_products,
            unread_low_keys=self._unread_low_stock_keys,
            unread_total=self._unread_notification_count(),
        )

    def open_notifications_popover(self):
        if self.notification_popover.isVisible():
            self.notification_popover.hide()
            return
        if monotonic() - self.notification_popover.last_hide_time < 0.2:
            return
        self._populate_notifications_popover()
        pos = self.notification_btn.mapToGlobal(self.notification_btn.rect().bottomRight())
        pos.setX(pos.x() - self.notification_popover.width())
        pos.setY(pos.y() + 8)
        self.notification_popover.move(pos)
        self.notification_popover.show()

    def mark_all_notifications_read(self):
        self._update_unread = False
        self._unread_low_stock_keys.clear()
        self._refresh_notification_ui()

    def dismiss_update_notification(self):
        if self._available_update:
            self._dismissed_update_tag = self._available_update.tag_name
            self._update_unread = False
            if self.in_app_toast.isVisible() and self.in_app_toast.property("kind") == "update":
                self.in_app_toast.hide()
            self._refresh_notification_ui()

    def focus_product_from_notification(self, product):
        key = (product["id"], "out" if product["quantity"] <= 0 else "low")
        self._unread_low_stock_keys.discard(key)
        self._refresh_notification_ui()
        self.set_section("inventory")
        self.category_filter.setCurrentIndex(0)
        self.search_input.setText(product["name"])

    def restock_product_from_notification(self, product):
        key = (product["id"], "out" if product["quantity"] <= 0 else "low")
        self._unread_low_stock_keys.discard(key)
        self._refresh_notification_ui()
        self.set_section("inventory")
        latest = next((p for p in self._all_products if p["id"] == product["id"]), product)
        self.open_edit_product(latest)

    def _sync_low_stock_notifications(self):
        low_items = [p for p in self._all_products if is_low_stock(p)]
        low_items.sort(key=lambda p: (0 if p["quantity"] <= 0 else 1, p["quantity"], p["name"].lower()))
        current_keys = {
            (p["id"], "out" if p["quantity"] <= 0 else "low") for p in low_items
        }
        # Remove alerts for products that were restocked or deleted
        self._unread_low_stock_keys &= current_keys

        if not self._low_stock_initialized:
            self._unread_low_stock_keys = set(current_keys)
            self._known_low_stock_keys = set(current_keys)
            self._low_stock_initialized = True
        else:
            newly_triggered = current_keys - self._known_low_stock_keys
            self._unread_low_stock_keys |= newly_triggered
            self._known_low_stock_keys = set(current_keys)
            if (
                newly_triggered
                and self.stack.currentWidget() == self.warehouse_page
                and not (
                    self.in_app_toast.isVisible()
                    and self.in_app_toast.property("kind") == "update"
                )
            ):
                triggered_product = next(
                    (
                        p
                        for p in low_items
                        if (p["id"], "out" if p["quantity"] <= 0 else "low") in newly_triggered
                    ),
                    None,
                )
                if triggered_product:
                    is_out = triggered_product["quantity"] <= 0
                    qty_txt = format_quantity(
                        triggered_product["quantity"], triggered_product["unit"]
                    )
                    self.in_app_toast.show_toast(
                        title=triggered_product["name"],
                        message=(
                            f"Stock depleted ({qty_txt})."
                            if is_out
                            else f"Running low — only {qty_txt} remaining."
                        ),
                        kind="danger" if is_out else "warn",
                        badge_text="OUT OF STOCK" if is_out else "LOW STOCK",
                        action_text="Restock",
                        on_action=lambda p=triggered_product: self.restock_product_from_notification(p),
                        auto_hide_ms=6000,
                    )

        self._low_stock_products = low_items
        self._refresh_notification_ui()

    def _show_update_toast(self, info):
        self.in_app_toast.show_toast(
            title=f"StockVault v{info.version} Available",
            message=f"Update from v{get_current_version()} to v{info.version} is ready from GitHub.",
            kind="update",
            badge_text="UPDATE",
            action_text="Install & Restart",
            on_action=self.open_update_dialog,
            auto_hide_ms=0,
        )

    def check_for_updates(self, manual=False):
        if self._is_checking_updates:
            return
        self._is_checking_updates = True
        self._update_status_text = "Checking GitHub..."
        self._refresh_notification_ui()

        worker = UpdateCheckWorker(manual=manual, parent=self)
        worker.update_available.connect(
            lambda info, m=manual: self._on_update_available(info, m)
        )
        worker.up_to_date.connect(
            lambda ver, m=manual: self._on_up_to_date(ver, m)
        )
        worker.check_failed.connect(
            lambda err, m=manual: self._on_update_check_failed(err, m)
        )
        worker.finished.connect(self._on_update_worker_finished)
        self._update_check_worker = worker
        worker.start()

    def _on_update_worker_finished(self):
        if self._update_check_worker is not None:
            self._update_check_worker.deleteLater()
            self._update_check_worker = None

    def _on_update_available(self, info, manual):
        self._is_checking_updates = False
        is_new_tag = (
            self._available_update is None
            or self._available_update.tag_name != info.tag_name
        )
        self._available_update = info
        if manual:
            self._dismissed_update_tag = None
        self._update_status_text = f"Update v{info.version} ready"

        if info.tag_name != self._dismissed_update_tag:
            if is_new_tag or manual:
                self._update_unread = True
                if self.stack.currentWidget() == self.warehouse_page:
                    self._show_update_toast(info)
                else:
                    self._pending_update_toast = True

        self._refresh_notification_ui()

    def _on_up_to_date(self, version, manual):
        self._is_checking_updates = False
        self._available_update = None
        self._update_unread = False
        self._pending_update_toast = False
        self._update_status_text = f"Up to date (v{version})"
        self._refresh_notification_ui()

        if (
            manual
            and self.stack.currentWidget() == self.warehouse_page
            and not self.notification_popover.isVisible()
        ):
            self.in_app_toast.show_toast(
                title="You're Up to Date",
                message=f"StockVault v{version} is the latest release on GitHub.",
                kind="update",
                badge_text="UP TO DATE",
                action_text=None,
                on_action=None,
                auto_hide_ms=4000,
            )

    def _on_update_check_failed(self, error_msg, manual):
        self._is_checking_updates = False
        if manual:
            self._update_status_text = error_msg
            if (
                self.stack.currentWidget() == self.warehouse_page
                and not self.notification_popover.isVisible()
            ):
                self.in_app_toast.show_toast(
                    title="Update Check Failed",
                    message=error_msg,
                    kind="warn",
                    badge_text="ERROR",
                    action_text="Retry",
                    on_action=lambda: self.check_for_updates(manual=True),
                    auto_hide_ms=6000,
                )
        elif not self._available_update:
            self._update_status_text = "Could not reach GitHub"
        self._refresh_notification_ui()

    def open_update_dialog(self):
        if not self._available_update:
            return
        self.in_app_toast.hide()
        dialog = UpdateDialog(
            update_info=self._available_update,
            theme_name=self.theme_name,
            parent=self,
        )
        dialog.exec()

    def _update_toggle_styles(self):
        self.list_view_btn.setProperty("active", self.view_mode == "list")
        self.grid_view_btn.setProperty("active", self.view_mode == "grid")
        for btn in (self.list_view_btn, self.grid_view_btn):
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def set_view_mode(self, mode):
        if self.view_mode == mode:
            return
        self.view_mode = mode
        self._last_grid_cols = 0
        self._update_toggle_styles()
        self.render_products()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if hasattr(self, "in_app_toast") and self.in_app_toast.isVisible():
            self.in_app_toast.reposition()
        if self.stack.currentWidget() != self.warehouse_page:
            return
        if (
            self.active_section == "inventory"
            and self.view_mode == "grid"
            and self._filtered_products
        ):
            cols = self._calculate_grid_columns(self.scroll_area, 224)
            if cols != self._last_grid_cols:
                self.render_products()
        elif self.active_section == "categories":
            cols = self._calculate_grid_columns(self.cat_scroll_area, 230)
            if cols != self._last_cat_cols:
                self.render_categories()

    def _calculate_grid_columns(self, scroll_widget, card_width):
        available = max(card_width + 14, scroll_widget.viewport().width() - 16)
        spacing = 14
        return max(1, (available + spacing) // (card_width + spacing))

    # ---------- CATEGORIES ACTIONS & RENDER ----------
    def add_category_prompt(self):
        name, ok = QInputDialog.getText(
            self, "New Category", "Enter new category name:"
        )
        if ok and name.strip():
            self.db.add_category(name.strip())
            self._refresh_category_filter()
            self.render_categories()

    def open_category_menu(self, category_name, anchor_btn):
        menu = self._create_styled_menu()

        rename_action = QAction("Rename Category", self)
        rename_action.triggered.connect(lambda: self.rename_category_prompt(category_name))
        menu.addAction(rename_action)

        menu.addSeparator()

        delete_action = QAction("Delete Category", self)
        if category_name.lower() == "general":
            delete_action.setEnabled(False)
        else:
            delete_action.triggered.connect(
                lambda: self.delete_category_prompt(category_name)
            )
        menu.addAction(delete_action)

        pos = anchor_btn.mapToGlobal(anchor_btn.rect().bottomRight())
        pos.setX(pos.x() - menu.sizeHint().width())
        menu.exec(pos)

    def view_category_products(self, category_name):
        self.set_section("inventory")
        idx = self.category_filter.findText(category_name)
        if idx >= 0:
            self.category_filter.setCurrentIndex(idx)

    def rename_category_prompt(self, old_name):
        new_name, ok = QInputDialog.getText(
            self, "Rename Category", f"New name for '{old_name}':", text=old_name
        )
        if ok and new_name.strip():
            if not self.db.rename_category(old_name, new_name.strip()):
                QMessageBox.warning(
                    self,
                    "Rename Failed",
                    "A category with that name already exists or the name is unchanged.",
                )
                return
            self.refresh_products()
            self.render_categories()

    def delete_category_prompt(self, category_name):
        reply = QMessageBox.question(
            self,
            "Delete Category",
            f"Delete category '{category_name}'?\n\nAny products in this category will be moved to 'General'.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.delete_category(category_name)
            self.refresh_products()
            self.render_categories()

    def _build_category_card(self, cat_name, prod_count, total_value):
        card = ClickableCategoryCard(cat_name, self.view_category_products)
        card.setFixedWidth(230)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(16, 14, 14, 16)
        layout.setSpacing(10)

        top_row = QHBoxLayout()
        top_row.setSpacing(6)

        name_lbl = QLabel(cat_name)
        name_lbl.setObjectName("ProductName")
        name_lbl.setWordWrap(True)

        dots_btn = QPushButton("⋮")
        dots_btn.setObjectName("MenuDotsButton")
        dots_btn.setToolTip("Category options")
        dots_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        dots_btn.clicked.connect(
            lambda _, c=cat_name, b=dots_btn: self.open_category_menu(c, b)
        )

        top_row.addWidget(name_lbl, 1)
        top_row.addWidget(dots_btn, 0, Qt.AlignmentFlag.AlignTop)

        count_txt = "1 product" if prod_count == 1 else f"{prod_count} products"
        count_lbl = QLabel(count_txt)
        count_lbl.setObjectName("CategoryBadge")
        count_lbl.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

        val_lbl = QLabel(f"Stock value: {format_money(total_value)}")
        val_lbl.setObjectName("Subtitle")

        layout.addLayout(top_row)
        layout.addWidget(count_lbl)
        layout.addWidget(val_lbl)
        return card

    def render_categories(self):
        categories = self.db.get_categories()
        products = self.db.get_products()

        container = QWidget()
        container.setStyleSheet("background: transparent;")

        cols = self._calculate_grid_columns(self.cat_scroll_area, 230)
        self._last_cat_cols = cols

        layout = QGridLayout(container)
        layout.setContentsMargins(0, 0, 4, 0)
        layout.setHorizontalSpacing(14)
        layout.setVerticalSpacing(14)
        layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)

        for idx, cat_name in enumerate(categories):
            cat_prods = [p for p in products if p["category"] == cat_name]
            cat_val = sum(p["quantity"] * p["sell_price"] for p in cat_prods)
            card = self._build_category_card(cat_name, len(cat_prods), cat_val)
            layout.addWidget(card, idx // cols, idx % cols)

        self.cat_scroll_area.setWidget(container)
        self.categories_container = container

    # ---------- NAVIGATION & ACTIONS ----------
    def show_login(self, success_msg=None):
        self.login_user.clear()
        self.login_pass.clear()
        self.remember_me_checkbox.setChecked(False)
        if success_msg:
            self.login_status.setStyleSheet(get_banner_style("success", self.theme_name))
            self.login_status.setText(success_msg)
            self.login_status.show()
        else:
            self.login_status.hide()
        self.stack.setCurrentWidget(self.login_page)
        self.login_user.setFocus()

    def show_signup(self):
        self.signup_user.clear()
        self.signup_pass1.clear()
        self.signup_pass2.clear()
        self.signup_status.hide()
        self.stack.setCurrentWidget(self.signup_page)
        self.signup_user.setFocus()

    def show_warehouse(self):
        self._update_avatar_button()
        self.search_input.clear()
        self._low_stock_initialized = False
        self.set_section("inventory")
        self.stack.setCurrentWidget(self.warehouse_page)
        if self._pending_update_toast and self._active_update_for_display():
            self._pending_update_toast = False
            self._show_update_toast(self._active_update_for_display())
        self._refresh_notification_ui()

    def set_login_error(self, msg):
        self.login_status.setStyleSheet(get_banner_style("error", self.theme_name))
        self.login_status.setText(msg)
        self.login_status.show()

    def handle_login(self):
        username = self.login_user.text().strip()
        password = self.login_pass.text()

        if not username or not password:
            self.set_login_error("Please enter both username and password.")
            return

        if self.db.verify_user(username, password):
            self.current_user = username
            if self.remember_me_checkbox.isChecked():
                self.db.set_setting("remembered_user", username)
            else:
                self.db.set_setting("remembered_user", "")
            self.show_warehouse()
        else:
            self.set_login_error("Invalid username or password.")

    def handle_signup(self):
        username = self.signup_user.text().strip()
        pass1 = self.signup_pass1.text()
        pass2 = self.signup_pass2.text()

        if not username or not pass1 or not pass2:
            self.signup_status.setText("Please fill in all fields.")
            self.signup_status.show()
            return

        if pass1 != pass2:
            self.signup_status.setText("Passwords do not match.")
            self.signup_status.show()
            return

        if not self.db.create_user(username, pass1):
            self.signup_status.setText("That username is already taken.")
            self.signup_status.show()
            return

        self.show_login("Account created successfully! You can now log in.")

    def handle_logout(self):
        self.current_user = None
        self.db.set_setting("remembered_user", "")
        self.in_app_toast.hide()
        self.notification_popover.hide()
        self.show_login()

    def closeEvent(self, event):
        self._update_timer.stop()
        if self._update_check_worker and self._update_check_worker.isRunning():
            self._update_check_worker.wait(1500)
        super().closeEvent(event)

    def open_add_product(self):
        dialog = ProductDialog(db=self.db, theme_name=self.theme_name, parent=self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            saved_img = (
                save_image_copy(dialog.selected_image_path)
                if dialog.selected_image_path
                else None
            )
            self.db.add_product(
                dialog.product_name,
                dialog.product_qty,
                dialog.product_unit,
                dialog.product_category,
                dialog.product_buy_price,
                dialog.product_sell_price,
                saved_img,
            )
            cleanup_unused_images(self.db)
            self.refresh_products()

    def open_edit_product(self, product):
        dialog = ProductDialog(
            db=self.db, theme_name=self.theme_name, product=product, parent=self
        )
        while dialog.exec() == QDialog.DialogCode.Accepted:
            img_path = product["image_path"]
            if dialog.image_changed:
                img_path = (
                    save_image_copy(dialog.selected_image_path)
                    if dialog.selected_image_path
                    else None
                )
            ok = self.db.update_product(
                product["id"],
                dialog.product_name,
                dialog.product_qty,
                dialog.product_unit,
                dialog.product_category,
                dialog.product_buy_price,
                dialog.product_sell_price,
                img_path,
            )
            if ok:
                cleanup_unused_images(self.db)
                self.refresh_products()
                break
            dialog.error_label.setText("Another product with that name already exists.")
            dialog.error_label.show()

    def open_product_history(self, product):
        dialog = ProductHistoryDialog(
            db=self.db, product=product, theme_name=self.theme_name, parent=self
        )
        dialog.exec()

    def change_quantity(self, product_id, direction):
        self.db.adjust_quantity(product_id, direction)
        self.refresh_products()

    def remove_product(self, product):
        reply = QMessageBox.question(
            self,
            "Delete Product",
            f"Are you sure you want to delete '{product['name']}'?\n\nThis action cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if reply == QMessageBox.StandardButton.Yes:
            self.db.delete_product(product["id"])
            cleanup_unused_images(self.db)
            self.refresh_products()

    def _refresh_category_filter(self):
        current = self.category_filter.currentText() or "All Categories"
        self.category_filter.blockSignals(True)
        self.category_filter.clear()
        self.category_filter.addItem("All Categories")
        for cat in self.db.get_categories():
            self.category_filter.addItem(cat)
        idx = self.category_filter.findText(current)
        self.category_filter.setCurrentIndex(idx if idx >= 0 else 0)
        self.category_filter.blockSignals(False)

    def _update_stats(self, products):
        low_count = sum(1 for p in products if is_low_stock(p))
        total_cost = sum(p["quantity"] * p["buy_price"] for p in products)
        total_rev = sum(p["quantity"] * p["sell_price"] for p in products)
        est_profit = total_rev - total_cost

        self.total_products_val.setText(str(len(products)))
        self.low_stock_val.setText(str(low_count))
        self.low_stock_val.setObjectName("StatValueWarn" if low_count > 0 else "StatValue")
        self.low_stock_val.style().unpolish(self.low_stock_val)
        self.low_stock_val.style().polish(self.low_stock_val)

        self.inventory_cost_val.setText(format_money(total_cost))
        self.potential_rev_val.setText(format_money(total_rev))
        self.est_profit_val.setText(format_money(est_profit))
        if est_profit > 0:
            self.est_profit_val.setObjectName("StatValueGreen")
        elif est_profit < 0:
            self.est_profit_val.setObjectName("StatValueRed")
        else:
            self.est_profit_val.setObjectName("StatValue")
        self.est_profit_val.style().unpolish(self.est_profit_val)
        self.est_profit_val.style().polish(self.est_profit_val)

    def refresh_products(self):
        self._all_products = self.db.get_products()
        self._refresh_category_filter()
        self._sync_low_stock_notifications()
        self.apply_filters()

    def apply_filters(self):
        query = self.search_input.text().strip().lower()
        selected_cat = self.category_filter.currentText()
        sort_mode = self.sort_combo.currentData() or "name_asc"

        if selected_cat and selected_cat != "All Categories":
            cat_products = [p for p in self._all_products if p["category"] == selected_cat]
        else:
            cat_products = self._all_products

        self._update_stats(cat_products)

        filtered = []
        for p in cat_products:
            if query and query not in p["name"].lower() and query not in p["category"].lower():
                continue
            filtered.append(p)

        if sort_mode == "name_asc":
            filtered.sort(key=lambda p: p["name"].lower())
        elif sort_mode == "name_desc":
            filtered.sort(key=lambda p: p["name"].lower(), reverse=True)
        elif sort_mode == "price_desc":
            filtered.sort(key=lambda p: (p["sell_price"], p["name"].lower()), reverse=True)
        elif sort_mode == "price_asc":
            filtered.sort(key=lambda p: (p["sell_price"], p["name"].lower()))
        elif sort_mode == "date_desc":
            filtered.sort(key=lambda p: (p["created_at"], p["id"]), reverse=True)
        elif sort_mode == "date_asc":
            filtered.sort(key=lambda p: (p["created_at"], p["id"]))

        self._filtered_products = filtered
        self.render_products()

    def _make_action_controls(self, product):
        pid = product["id"]

        minus_btn = QPushButton("−")
        minus_btn.setObjectName("QtyButton")
        minus_btn.setToolTip("Decrease stock")
        minus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        minus_btn.clicked.connect(lambda: self.change_quantity(pid, -1))

        qty_lbl = QLabel(format_quantity(product["quantity"], product["unit"]))
        qty_lbl.setObjectName("QtyLabel")
        qty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

        plus_btn = QPushButton("+")
        plus_btn.setObjectName("QtyButton")
        plus_btn.setToolTip("Increase stock")
        plus_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        plus_btn.clicked.connect(lambda: self.change_quantity(pid, 1))

        info_btn = QPushButton("ℹ")
        info_btn.setObjectName("InfoButton")
        info_btn.setToolTip("Details & history")
        info_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        info_btn.clicked.connect(lambda: self.open_product_history(product))

        edit_btn = QPushButton("✎")
        edit_btn.setObjectName("EditButton")
        edit_btn.setToolTip("Edit product")
        edit_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        edit_btn.clicked.connect(lambda: self.open_edit_product(product))

        trash_btn = QPushButton("🗑")
        trash_btn.setObjectName("TrashButton")
        trash_btn.setToolTip("Delete product")
        trash_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        trash_btn.clicked.connect(lambda: self.remove_product(product))

        return minus_btn, qty_lbl, plus_btn, info_btn, edit_btn, trash_btn

    def _build_stepper(self, minus_btn, qty_lbl, plus_btn):
        qty_lbl.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        box = QFrame()
        box.setObjectName("QtyStepper")
        box.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        h = QHBoxLayout(box)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(4)
        h.addWidget(minus_btn)
        h.addWidget(qty_lbl)
        h.addWidget(plus_btn)
        return box

    def _build_list_row(self, product):
        row = QFrame()
        row.setObjectName("ProductRow")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(10)

        thumb = QLabel()
        thumb.setFixedSize(48, 48)
        thumb.setStyleSheet("background: transparent;")
        thumb.setPixmap(
            make_rounded_pixmap(
                product["image_path"], 48, 48, radius=10, theme_name=self.theme_name
            )
        )

        info_col = QVBoxLayout()
        info_col.setContentsMargins(0, 0, 0, 0)
        info_col.setSpacing(4)
        name_lbl = QLabel(product["name"])
        name_lbl.setObjectName("ProductName")

        meta_row = QHBoxLayout()
        meta_row.setContentsMargins(0, 0, 0, 0)
        meta_row.setSpacing(8)

        cat_badge = QLabel(product["category"])
        cat_badge.setObjectName("CategoryBadge")
        cat_badge.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

        price_lbl = QLabel(
            f"Buy {format_money(product['buy_price'])}  ·  Sell {format_money(product['sell_price'])}"
        )
        price_lbl.setObjectName("PriceTag")

        meta_row.addWidget(cat_badge)
        meta_row.addWidget(price_lbl)
        meta_row.addStretch()

        info_col.addWidget(name_lbl)
        info_col.addLayout(meta_row)

        minus_btn, qty_lbl, plus_btn, info_btn, edit_btn, trash_btn = self._make_action_controls(product)
        stepper_box = self._build_stepper(minus_btn, qty_lbl, plus_btn)

        layout.addWidget(thumb)
        layout.addLayout(info_col)
        layout.addStretch(1)
        layout.addWidget(stepper_box)
        layout.addSpacing(8)
        layout.addWidget(info_btn)
        layout.addWidget(edit_btn)
        layout.addWidget(trash_btn)
        return row

    def _build_grid_card(self, product):
        card = QFrame()
        card.setObjectName("ProductCard")
        card.setFixedWidth(224)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        thumb = QLabel()
        thumb.setFixedSize(204, 108)
        thumb.setStyleSheet("background: transparent;")
        thumb.setPixmap(
            make_rounded_pixmap(
                product["image_path"], 204, 108, radius=10, theme_name=self.theme_name
            )
        )

        cat_badge = QLabel(product["category"])
        cat_badge.setObjectName("CategoryBadge")
        cat_badge.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

        name_lbl = QLabel(product["name"])
        name_lbl.setObjectName("ProductName")
        name_lbl.setWordWrap(True)

        price_lbl = QLabel(
            f"Buy {format_money(product['buy_price'])} · Sell {format_money(product['sell_price'])}"
        )
        price_lbl.setObjectName("PriceTag")

        minus_btn, qty_lbl, plus_btn, info_btn, edit_btn, trash_btn = self._make_action_controls(product)
        stepper_box = self._build_stepper(minus_btn, qty_lbl, plus_btn)

        action_row = QHBoxLayout()
        action_row.setContentsMargins(0, 0, 0, 0)
        action_row.setSpacing(5)
        action_row.addStretch()
        action_row.addWidget(info_btn)
        action_row.addWidget(edit_btn)
        action_row.addWidget(trash_btn)
        action_row.addStretch()

        controls = QHBoxLayout()
        controls.setContentsMargins(0, 2, 0, 0)
        controls.addStretch()
        controls.addWidget(stepper_box)
        controls.addStretch()

        layout.addWidget(thumb)
        layout.addWidget(cat_badge)
        layout.addWidget(name_lbl)
        layout.addWidget(price_lbl)
        layout.addLayout(controls)
        layout.addLayout(action_row)
        return card

    def render_products(self):
        container = QWidget()
        container.setStyleSheet("background: transparent;")

        if not self._filtered_products:
            layout = QVBoxLayout(container)
            layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty = QFrame()
            empty.setObjectName("EmptyCard")
            empty.setFixedWidth(380)
            empty_layout = QVBoxLayout(empty)
            empty_layout.setContentsMargins(24, 32, 24, 32)
            empty_layout.setSpacing(8)

            if self._all_products:
                title_txt = "No matching products"
                hint_txt = "Try a different search term or switch the category filter."
            else:
                title_txt = "Your warehouse is empty"
                hint_txt = "Click '+ Add Product' in the toolbar to add your first item."

            msg = QLabel(title_txt)
            msg.setObjectName("ProductName")
            msg.setAlignment(Qt.AlignmentFlag.AlignCenter)

            hint = QLabel(hint_txt)
            hint.setObjectName("Subtitle")
            hint.setWordWrap(True)
            hint.setAlignment(Qt.AlignmentFlag.AlignCenter)

            empty_layout.addWidget(msg)
            empty_layout.addWidget(hint)
            layout.addWidget(empty)
        elif self.view_mode == "list":
            layout = QVBoxLayout(container)
            layout.setContentsMargins(0, 0, 4, 0)
            layout.setSpacing(10)
            for product in self._filtered_products:
                layout.addWidget(self._build_list_row(product))
            layout.addStretch()
        else:
            cols = self._calculate_grid_columns(self.scroll_area, 224)
            self._last_grid_cols = cols
            layout = QGridLayout(container)
            layout.setContentsMargins(0, 0, 4, 0)
            layout.setHorizontalSpacing(14)
            layout.setVerticalSpacing(14)
            layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)

            for idx, product in enumerate(self._filtered_products):
                r = idx // cols
                c = idx % cols
                layout.addWidget(self._build_grid_card(product), r, c)

        self.scroll_area.setWidget(container)
        self.products_container = container


def main():
    app = QApplication(sys.argv)
    window = StockVaultApp()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
