from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFileDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from theme import (
    APP_NAME,
    APP_SUBTITLE,
    GITHUB_REPO,
    SUPPORTED_IMAGE_EXTS,
    PhotoDropArea,
    StyledComboBox,
    format_money,
    format_quantity,
    get_banner_style,
    get_pictures_dir,
    make_rounded_pixmap,
    resolve_app_path,
    save_image_copy,
)
from notifications import UpdateDialog
from updater import UpdateCheckWorker, get_current_version


class ProductDialog(QDialog):
    """Modal dialog for adding or editing a warehouse product."""

    def __init__(self, db, theme_name="dark", product=None, parent=None):
        super().__init__(parent)
        self.db = db
        self.theme_name = theme_name
        self.editing = product is not None
        self.setWindowTitle("Edit Product" if self.editing else "Add Product")
        self.setFixedWidth(440)

        self.product_name = product["name"] if product else ""
        self.product_qty = product["quantity"] if product else 0.0
        self.product_unit = product["unit"] if product else "pcs"
        self.product_category = product["category"] if product else "General"
        self.product_buy_price = product.get("buy_price", 0.0) if product else 0.0
        self.product_sell_price = product.get("sell_price", 0.0) if product else 0.0
        self.selected_image_path = product["image_path"] if product else None
        self.image_changed = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(10)

        title = QLabel("Edit Product" if self.editing else "Add New Product")
        title.setObjectName("Title")
        title.setStyleSheet("font-size: 20px;")
        layout.addWidget(title)

        self.error_label = QLabel()
        self.error_label.setStyleSheet(get_banner_style("error", self.theme_name))
        self.error_label.setWordWrap(True)
        self.error_label.hide()
        layout.addWidget(self.error_label)

        # Photo Drop & Browse
        photo_lbl = QLabel("Product Photo (Optional)")
        photo_lbl.setObjectName("FieldLabel")
        layout.addWidget(photo_lbl)

        self.drop_area = PhotoDropArea(self.load_photo, self.choose_photo)
        layout.addWidget(self.drop_area)

        photo_btn_row = QHBoxLayout()
        photo_btn_row.setSpacing(8)

        choose_btn = QPushButton("Browse Pictures...")
        choose_btn.setObjectName("SecondaryButton")
        choose_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        choose_btn.clicked.connect(self.choose_photo)

        self.clear_photo_btn = QPushButton("Remove Photo")
        self.clear_photo_btn.setObjectName("SecondaryButton")
        self.clear_photo_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clear_photo_btn.clicked.connect(self.clear_photo)
        self.clear_photo_btn.hide()

        photo_btn_row.addWidget(choose_btn)
        photo_btn_row.addWidget(self.clear_photo_btn)
        layout.addLayout(photo_btn_row)

        self.photo_status = QLabel()
        self.photo_status.setWordWrap(True)
        self.photo_status.hide()
        layout.addWidget(self.photo_status)

        # Name
        name_label = QLabel("Product Name")
        name_label.setObjectName("FieldLabel")
        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g. Mineral Water 1.5L")
        self.name_input.setText(self.product_name)
        layout.addWidget(name_label)
        layout.addWidget(self.name_input)

        # Category dropdown + Add Category button
        cat_label = QLabel("Category")
        cat_label.setObjectName("FieldLabel")
        layout.addWidget(cat_label)

        cat_row = QHBoxLayout()
        cat_row.setSpacing(8)

        self.category_combo = StyledComboBox()
        self.category_combo.setMaxVisibleItems(8)
        self._populate_categories(select_name=self.product_category)

        add_cat_btn = QPushButton("+ New")
        add_cat_btn.setObjectName("SecondaryButton")
        add_cat_btn.setToolTip("Create a new category")
        add_cat_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        add_cat_btn.clicked.connect(self.add_new_category)

        cat_row.addWidget(self.category_combo, 1)
        cat_row.addWidget(add_cat_btn)
        layout.addLayout(cat_row)

        # Quantity + Unit (pcs / kg)
        qty_label = QLabel("Quantity & Unit")
        qty_label.setObjectName("FieldLabel")
        layout.addWidget(qty_label)

        qty_row = QHBoxLayout()
        qty_row.setSpacing(10)

        self.qty_input = QLineEdit()
        self.qty_input.setPlaceholderText("e.g. 24 or 5.5")
        if self.editing:
            q = round(float(self.product_qty), 2)
            self.qty_input.setText(str(int(q)) if q.is_integer() else f"{q:g}")

        self.unit_combo = StyledComboBox()
        self.unit_combo.addItem("Pieces (pcs)", "pcs")
        self.unit_combo.addItem("Kilograms (kg)", "kg")
        self.unit_combo.setFixedWidth(178)
        idx = self.unit_combo.findData(self.product_unit)
        if idx >= 0:
            self.unit_combo.setCurrentIndex(idx)

        qty_row.addWidget(self.qty_input, 1)
        qty_row.addWidget(self.unit_combo)
        layout.addLayout(qty_row)

        # Buy Price & Sell Price
        price_row = QHBoxLayout()
        price_row.setSpacing(10)

        buy_col = QVBoxLayout()
        buy_col.setSpacing(4)
        buy_lbl = QLabel("Buy Price ($)")
        buy_lbl.setObjectName("FieldLabel")
        self.buy_price_input = QLineEdit()
        self.buy_price_input.setPlaceholderText("e.g. 1.50")
        if self.editing:
            self.buy_price_input.setText(f"{self.product_buy_price:.2f}")
        buy_col.addWidget(buy_lbl)
        buy_col.addWidget(self.buy_price_input)

        sell_col = QVBoxLayout()
        sell_col.setSpacing(4)
        sell_lbl = QLabel("Sell Price ($)")
        sell_lbl.setObjectName("FieldLabel")
        self.sell_price_input = QLineEdit()
        self.sell_price_input.setPlaceholderText("e.g. 2.75")
        if self.editing:
            self.sell_price_input.setText(f"{self.product_sell_price:.2f}")
        sell_col.addWidget(sell_lbl)
        sell_col.addWidget(self.sell_price_input)

        price_row.addLayout(buy_col)
        price_row.addLayout(sell_col)
        layout.addLayout(price_row)

        layout.addSpacing(8)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.setObjectName("SecondaryButton")
        cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        cancel_btn.clicked.connect(self.reject)

        save_btn = QPushButton("Save Changes" if self.editing else "Add Product")
        save_btn.setObjectName("PrimaryButton")
        save_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_btn.clicked.connect(self.validate_and_accept)

        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        layout.addLayout(btn_row)

        self.name_input.returnPressed.connect(self.qty_input.setFocus)
        self.qty_input.returnPressed.connect(self.buy_price_input.setFocus)
        self.buy_price_input.returnPressed.connect(self.sell_price_input.setFocus)
        self.sell_price_input.returnPressed.connect(self.validate_and_accept)

        resolved_img = resolve_app_path(self.selected_image_path)
        if resolved_img and resolved_img.is_file():
            self._show_preview(str(resolved_img))

    def _populate_categories(self, select_name=None):
        self.category_combo.clear()
        for cat in self.db.get_categories():
            self.category_combo.addItem(cat)
        if select_name:
            idx = self.category_combo.findText(select_name, Qt.MatchFlag.MatchFixedString)
            if idx >= 0:
                self.category_combo.setCurrentIndex(idx)

    def add_new_category(self):
        name, ok = QInputDialog.getText(
            self, "New Category", "Enter new category name:"
        )
        if ok and name.strip():
            created = self.db.add_category(name.strip())
            if created:
                self._populate_categories(select_name=created)

    def _show_preview(self, path_str):
        pixmap = make_rounded_pixmap(
            path_str, 180, 96, radius=10, theme_name=self.theme_name
        )
        self.drop_area.setText("")
        self.drop_area.setPixmap(pixmap)
        self.drop_area.repaint()
        self.clear_photo_btn.show()
        QApplication.processEvents()

    def choose_photo(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Product Photo",
            get_pictures_dir(),
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)",
        )
        if file_path:
            self.load_photo(file_path)

    def load_photo(self, file_path):
        path = Path(file_path)
        if not path.is_file() or path.suffix.lower() not in SUPPORTED_IMAGE_EXTS:
            self.photo_status.setStyleSheet(get_banner_style("error", self.theme_name))
            self.photo_status.setText(
                "Photo failed to load: please choose a valid PNG, JPG, WEBP, BMP, or GIF image."
            )
            self.photo_status.show()
            return

        test_pix = QPixmap(str(path))
        if test_pix.isNull():
            self.photo_status.setStyleSheet(get_banner_style("error", self.theme_name))
            self.photo_status.setText(
                "Photo failed to load: the selected image file appears to be corrupted."
            )
            self.photo_status.show()
            return

        self.selected_image_path = str(path)
        self.image_changed = True
        self._show_preview(str(path))
        self.photo_status.setStyleSheet(get_banner_style("success", self.theme_name))
        self.photo_status.setText(f"Photo added successfully: {path.name}")
        self.photo_status.show()
        self.photo_status.repaint()

    def clear_photo(self):
        self.selected_image_path = None
        self.image_changed = True
        self.drop_area.setPixmap(QPixmap())
        self.drop_area.setText("Drag & drop photo here\nor click to browse")
        self.drop_area.repaint()
        self.clear_photo_btn.hide()
        self.photo_status.hide()

    def validate_and_accept(self):
        name = self.name_input.text().strip()
        qty_text = self.qty_input.text().strip().replace(",", ".")
        buy_text = self.buy_price_input.text().strip().replace(",", ".")
        sell_text = self.sell_price_input.text().strip().replace(",", ".")
        unit = self.unit_combo.currentData()
        category = self.category_combo.currentText() or "General"

        if not name or not qty_text:
            self.error_label.setText("Please enter both product name and quantity.")
            self.error_label.show()
            return

        try:
            qty_val = float(qty_text)
        except ValueError:
            self.error_label.setText("Please enter a valid number for quantity.")
            self.error_label.show()
            return

        if qty_val <= 0:
            self.error_label.setText("Quantity must be greater than zero.")
            self.error_label.show()
            return

        if unit == "pcs" and not qty_val.is_integer():
            self.error_label.setText("Quantity for Pieces (pcs) must be a whole number.")
            self.error_label.show()
            return

        try:
            buy_val = float(buy_text) if buy_text else 0.0
            sell_val = float(sell_text) if sell_text else 0.0
        except ValueError:
            self.error_label.setText("Please enter valid numbers for Buy and Sell prices.")
            self.error_label.show()
            return

        if buy_val < 0 or sell_val < 0:
            self.error_label.setText("Prices cannot be negative.")
            self.error_label.show()
            return

        self.product_name = name
        self.product_qty = round(qty_val, 2)
        self.product_unit = unit
        self.product_category = category
        self.product_buy_price = round(buy_val, 2)
        self.product_sell_price = round(sell_val, 2)
        self.accept()


class ProductHistoryDialog(QDialog):
    """Detailed product overview with created date, pricing breakdown, and change history."""

    def __init__(self, db, product, theme_name="dark", parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"{product['name']} — Details & History")
        self.setFixedSize(500, 560)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(14)

        top_row = QHBoxLayout()
        top_row.setSpacing(14)

        thumb = QLabel()
        thumb.setFixedSize(72, 72)
        thumb.setStyleSheet("background: transparent;")
        thumb.setPixmap(
            make_rounded_pixmap(
                product["image_path"], 72, 72, radius=12, theme_name=theme_name
            )
        )

        meta_col = QVBoxLayout()
        meta_col.setSpacing(4)

        title = QLabel(product["name"])
        title.setObjectName("Title")
        title.setStyleSheet("font-size: 20px;")

        cat_badge = QLabel(product["category"])
        cat_badge.setObjectName("CategoryBadge")
        cat_badge.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

        added_txt = product.get("created_at") or "Unknown"
        date_lbl = QLabel(f"Added on: {added_txt}")
        date_lbl.setObjectName("Subtitle")

        meta_col.addWidget(title)
        meta_col.addWidget(cat_badge)
        meta_col.addWidget(date_lbl)

        top_row.addWidget(thumb)
        top_row.addLayout(meta_col, 1)
        layout.addLayout(top_row)

        summary_card = QFrame()
        summary_card.setObjectName("StatCard")
        s_grid = QGridLayout(summary_card)
        s_grid.setContentsMargins(14, 12, 14, 12)
        s_grid.setHorizontalSpacing(14)
        s_grid.setVerticalSpacing(4)

        buy_p = product["buy_price"]
        sell_p = product["sell_price"]
        total_profit = (sell_p - buy_p) * product["quantity"]

        metrics = [
            ("Current Stock", format_quantity(product["quantity"], product["unit"])),
            ("Buy Price", format_money(buy_p)),
            ("Sell Price", format_money(sell_p)),
            ("Est. Profit", format_money(total_profit)),
        ]
        for col_idx, (lbl_txt, val_txt) in enumerate(metrics):
            lbl = QLabel(lbl_txt)
            lbl.setObjectName("StatLabel")
            val = QLabel(val_txt)
            val.setObjectName("ProductName")
            s_grid.addWidget(lbl, 0, col_idx)
            s_grid.addWidget(val, 1, col_idx)

        layout.addWidget(summary_card)

        hist_title = QLabel("Change History")
        hist_title.setObjectName("FieldLabel")
        hist_title.setStyleSheet("font-size: 13px;")
        layout.addWidget(hist_title)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        hist_container = QWidget()
        hist_container.setStyleSheet("background: transparent;")
        hist_layout = QVBoxLayout(hist_container)
        hist_layout.setContentsMargins(0, 0, 4, 0)
        hist_layout.setSpacing(8)

        history = db.get_product_history(product["id"])
        if not history:
            empty_lbl = QLabel("No history recorded yet.")
            empty_lbl.setObjectName("Subtitle")
            empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            hist_layout.addWidget(empty_lbl)
        else:
            for entry in history:
                item_card = QFrame()
                item_card.setObjectName("HistoryItem")
                item_l = QVBoxLayout(item_card)
                item_l.setContentsMargins(12, 9, 12, 9)
                item_l.setSpacing(3)

                head_row = QHBoxLayout()
                act_lbl = QLabel(entry["action"])
                act_lbl.setObjectName("CategoryBadge")
                act_lbl.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

                ts_lbl = QLabel(entry["created_at"])
                ts_lbl.setObjectName("Subtitle")
                ts_lbl.setStyleSheet("font-size: 11px;")

                head_row.addWidget(act_lbl)
                head_row.addStretch()
                head_row.addWidget(ts_lbl)

                det_lbl = QLabel(entry["details"])
                det_lbl.setWordWrap(True)
                det_lbl.setStyleSheet("font-size: 13px; background: transparent;")

                item_l.addLayout(head_row)
                item_l.addWidget(det_lbl)
                hist_layout.addWidget(item_card)

        hist_layout.addStretch()
        scroll.setWidget(hist_container)
        layout.addWidget(scroll, 1)

        close_btn = QPushButton("Close")
        close_btn.setObjectName("PrimaryButton")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)


class SettingsDialog(QDialog):
    """Tabbed Settings modal: General, Security, and About."""

    def __init__(
        self,
        db,
        username,
        current_theme,
        avatar_path,
        on_theme_change,
        on_avatar_change,
        on_username_change,
        available_update=None,
        on_update_sync=None,
        update_status_text=None,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setFixedWidth(520)
        self.db = db
        self.username = username
        self.current_theme = current_theme
        self.avatar_path = avatar_path
        self.on_theme_change = on_theme_change
        self.on_avatar_change = on_avatar_change
        self.on_username_change = on_username_change
        self._found_update = available_update
        self.on_update_sync = on_update_sync
        self._update_worker = None
        self.update_status_text = (
            update_status_text
            or (
                f"Version v{available_update.version} is available"
                if available_update
                else f"Up to date (v{get_current_version()})"
            )
        )

        layout = QVBoxLayout(self)
        layout.setContentsMargins(26, 24, 26, 24)
        layout.setSpacing(18)

        title = QLabel("Settings")
        title.setObjectName("Title")
        title.setStyleSheet("font-size: 22px;")
        layout.addWidget(title)

        tabs = QTabWidget()
        tabs.tabBar().setCursor(Qt.CursorShape.PointingHandCursor)
        tabs.addTab(self._build_general_tab(), "General")
        tabs.addTab(self._build_account_tab(), "Security")
        tabs.addTab(self._build_about_tab(), "About")
        layout.addWidget(tabs)

        close_btn = QPushButton("Done")
        close_btn.setObjectName("PrimaryButton")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.accept)
        layout.addWidget(close_btn)

    def _build_general_tab(self):
        tab = QWidget()
        tab.setObjectName("TabPage")
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(14)

        avatar_lbl = QLabel("Profile Photo")
        avatar_lbl.setObjectName("FieldLabel")
        layout.addWidget(avatar_lbl)

        avatar_row = QHBoxLayout()
        avatar_row.setSpacing(18)

        self.avatar_preview = QLabel()
        self.avatar_preview.setFixedSize(72, 72)
        self.avatar_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.avatar_preview.setStyleSheet("background: transparent;")
        self._refresh_avatar_preview()

        avatar_btns = QVBoxLayout()
        avatar_btns.setSpacing(8)

        pick_btn = QPushButton("Change Profile Photo")
        pick_btn.setObjectName("SecondaryButton")
        pick_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        pick_btn.clicked.connect(self.choose_avatar)

        remove_btn = QPushButton("Remove Photo")
        remove_btn.setObjectName("SecondaryButton")
        remove_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        remove_btn.clicked.connect(self.remove_avatar)

        avatar_btns.addWidget(pick_btn)
        avatar_btns.addWidget(remove_btn)

        avatar_row.addWidget(self.avatar_preview)
        avatar_row.addLayout(avatar_btns)
        layout.addLayout(avatar_row)

        self.general_status = QLabel()
        self.general_status.setWordWrap(True)
        self.general_status.hide()
        layout.addWidget(self.general_status)

        layout.addSpacing(8)

        theme_lbl = QLabel("Appearance")
        theme_lbl.setObjectName("FieldLabel")
        layout.addWidget(theme_lbl)

        theme_row = QHBoxLayout()
        theme_row.setSpacing(12)

        self.dark_btn = QPushButton("Dark Theme")
        self.dark_btn.setObjectName("ViewToggle")
        self.dark_btn.setMinimumHeight(38)
        self.dark_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.dark_btn.clicked.connect(lambda: self.select_theme("dark"))

        self.light_btn = QPushButton("Light Theme")
        self.light_btn.setObjectName("ViewToggle")
        self.light_btn.setMinimumHeight(38)
        self.light_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.light_btn.clicked.connect(lambda: self.select_theme("light"))

        theme_row.addWidget(self.dark_btn)
        theme_row.addWidget(self.light_btn)
        layout.addLayout(theme_row)

        layout.addStretch()

        self._update_theme_buttons()
        return tab

    def _build_about_tab(self):
        tab = QWidget()
        tab.setObjectName("TabPage")
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(16)

        # App Info Card
        info_card = QFrame()
        info_card.setObjectName("HistoryItem")
        info_l = QVBoxLayout(info_card)
        info_l.setContentsMargins(18, 16, 18, 16)
        info_l.setSpacing(8)

        header_row = QHBoxLayout()
        header_row.setSpacing(10)

        app_lbl = QLabel(APP_NAME)
        app_lbl.setObjectName("Title")
        app_lbl.setStyleSheet("font-size: 20px;")

        ver_badge = QLabel(f"v{get_current_version()}")
        ver_badge.setObjectName("CategoryBadge")
        ver_badge.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

        header_row.addWidget(app_lbl)
        header_row.addWidget(ver_badge)
        header_row.addStretch()

        sub_lbl = QLabel(APP_SUBTITLE)
        sub_lbl.setObjectName("Subtitle")

        made_by_lbl = QLabel("Made by craftr-dev")
        made_by_lbl.setObjectName("FieldLabel")
        made_by_lbl.setStyleSheet("font-size: 13px;")

        repo_url = f"https://github.com/{GITHUB_REPO}"
        repo_lbl = QLabel(
            f'<a href="{repo_url}" style="color: #818cf8; text-decoration: none;">github.com/{GITHUB_REPO}</a>'
        )
        repo_lbl.setOpenExternalLinks(True)
        repo_lbl.setCursor(Qt.CursorShape.PointingHandCursor)
        repo_lbl.setStyleSheet("font-size: 12px; background: transparent;")

        info_l.addLayout(header_row)
        info_l.addWidget(sub_lbl)
        info_l.addSpacing(4)
        info_l.addWidget(made_by_lbl)
        info_l.addWidget(repo_lbl)
        layout.addWidget(info_card)

        # Updates Card
        upd_card = QFrame()
        upd_card.setObjectName("HistoryItem")
        upd_l = QVBoxLayout(upd_card)
        upd_l.setContentsMargins(18, 14, 18, 14)
        upd_l.setSpacing(10)

        updates_lbl = QLabel("Software Updates")
        updates_lbl.setObjectName("FieldLabel")

        updates_row = QHBoxLayout()
        updates_row.setSpacing(12)

        status_col = QVBoxLayout()
        status_col.setSpacing(2)
        ver_info = QLabel(f"Installed version: v{get_current_version()}")
        ver_info.setObjectName("ProductName")
        ver_info.setStyleSheet("font-size: 13px;")

        self.upd_status_lbl = QLabel(self.update_status_text)
        self.upd_status_lbl.setObjectName("Subtitle")
        self.upd_status_lbl.setStyleSheet("font-size: 12px;")
        self.upd_status_lbl.setWordWrap(True)

        status_col.addWidget(ver_info)
        status_col.addWidget(self.upd_status_lbl)

        self.check_upd_btn = QPushButton("Check for Updates")
        self.check_upd_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.check_upd_btn.clicked.connect(self._on_update_btn_clicked)

        if self._found_update is not None:
            self._set_update_btn_style("PrimaryButton", "Update")
        else:
            self._set_update_btn_style("SecondaryButton", "Check for Updates")

        updates_row.addLayout(status_col, 1)
        updates_row.addWidget(self.check_upd_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        upd_l.addWidget(updates_lbl)
        upd_l.addLayout(updates_row)
        layout.addWidget(upd_card)

        layout.addStretch()
        return tab

    def _set_update_btn_style(self, obj_name, text, enabled=True):
        self.check_upd_btn.setObjectName(obj_name)
        self.check_upd_btn.setText(text)
        self.check_upd_btn.setEnabled(enabled)
        self.check_upd_btn.style().unpolish(self.check_upd_btn)
        self.check_upd_btn.style().polish(self.check_upd_btn)

    def _on_update_btn_clicked(self):
        if self._found_update is not None:
            dlg = UpdateDialog(
                update_info=self._found_update,
                theme_name=self.current_theme,
                parent=self,
            )
            dlg.exec()
            return

        if self._update_worker and self._update_worker.isRunning():
            return

        self._set_update_btn_style("SecondaryButton", "Checking...", enabled=False)
        self.upd_status_lbl.setText("Checking GitHub for updates...")

        worker = UpdateCheckWorker(manual=True, parent=self)
        worker.update_available.connect(self._on_inline_update_found)
        worker.up_to_date.connect(self._on_inline_up_to_date)
        worker.check_failed.connect(self._on_inline_check_failed)
        worker.finished.connect(self._on_inline_worker_finished)
        self._update_worker = worker
        worker.start()

    def _on_inline_worker_finished(self):
        if self._update_worker is not None:
            self._update_worker.deleteLater()
            self._update_worker = None

    def _on_inline_update_found(self, info):
        self._found_update = info
        status_msg = f"Version v{info.version} is available"
        self.upd_status_lbl.setText(status_msg)
        self._set_update_btn_style("PrimaryButton", "Update", enabled=True)
        if self.on_update_sync:
            self.on_update_sync(info, status_msg)

    def _on_inline_up_to_date(self, version):
        self._found_update = None
        status_msg = f"You're on the latest version (v{version})"
        self.upd_status_lbl.setText(status_msg)
        self._set_update_btn_style("SuccessButton", "✓ Up to Date", enabled=True)
        if self.on_update_sync:
            self.on_update_sync(None, f"Up to date (v{version})")

    def _on_inline_check_failed(self, error_msg):
        self.upd_status_lbl.setText(error_msg)
        self._set_update_btn_style("SecondaryButton", "Retry Check", enabled=True)

    def done(self, result):
        if self._update_worker and self._update_worker.isRunning():
            self._update_worker.wait(1500)
        super().done(result)

    def _build_account_tab(self):
        tab = QWidget()
        tab.setObjectName("TabPage")
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(12)

        self.account_status = QLabel()
        self.account_status.setWordWrap(True)
        self.account_status.hide()
        layout.addWidget(self.account_status)

        user_title = QLabel("Change Username")
        user_title.setObjectName("FieldLabel")
        layout.addWidget(user_title)

        user_row = QHBoxLayout()
        user_row.setSpacing(10)
        self.new_user_input = QLineEdit()
        self.new_user_input.setText(self.username)
        self.new_user_input.setPlaceholderText("New username")

        save_user_btn = QPushButton("Save")
        save_user_btn.setObjectName("SecondaryButton")
        save_user_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_user_btn.clicked.connect(self.handle_change_username)

        user_row.addWidget(self.new_user_input, 1)
        user_row.addWidget(save_user_btn)
        layout.addLayout(user_row)

        layout.addSpacing(12)

        pass_title = QLabel("Change Password")
        pass_title.setObjectName("FieldLabel")
        layout.addWidget(pass_title)

        self.old_pass_input = QLineEdit()
        self.old_pass_input.setPlaceholderText("Current password")
        self.old_pass_input.setEchoMode(QLineEdit.EchoMode.Password)

        self.new_pass1_input = QLineEdit()
        self.new_pass1_input.setPlaceholderText("New password")
        self.new_pass1_input.setEchoMode(QLineEdit.EchoMode.Password)

        self.new_pass2_input = QLineEdit()
        self.new_pass2_input.setPlaceholderText("Confirm new password")
        self.new_pass2_input.setEchoMode(QLineEdit.EchoMode.Password)

        save_pass_btn = QPushButton("Update Password")
        save_pass_btn.setObjectName("SecondaryButton")
        save_pass_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        save_pass_btn.clicked.connect(self.handle_change_password)

        layout.addWidget(self.old_pass_input)
        layout.addWidget(self.new_pass1_input)
        layout.addWidget(self.new_pass2_input)
        layout.addSpacing(4)
        layout.addWidget(save_pass_btn)
        layout.addStretch()
        return tab

    def _show_account_msg(self, kind, text):
        self.account_status.setStyleSheet(get_banner_style(kind, self.current_theme))
        self.account_status.setText(text)
        self.account_status.show()

    def handle_change_username(self):
        new_name = self.new_user_input.text().strip()
        if not new_name:
            self._show_account_msg("error", "Username cannot be empty.")
            return
        if new_name == self.username:
            self._show_account_msg("error", "Please enter a different username.")
            return
        if not self.db.update_username(self.username, new_name):
            self._show_account_msg("error", "That username is already taken.")
            return
        self.username = new_name
        self.on_username_change(new_name)
        self._refresh_avatar_preview()
        self._show_account_msg("success", f"Username updated to @{new_name}!")

    def handle_change_password(self):
        old_p = self.old_pass_input.text()
        new_p1 = self.new_pass1_input.text()
        new_p2 = self.new_pass2_input.text()

        if not old_p or not new_p1 or not new_p2:
            self._show_account_msg("error", "Please fill in all password fields.")
            return
        if new_p1 != new_p2:
            self._show_account_msg("error", "New passwords do not match.")
            return
        if not self.db.update_password(self.username, old_p, new_p1):
            self._show_account_msg("error", "Current password is incorrect.")
            return

        self.old_pass_input.clear()
        self.new_pass1_input.clear()
        self.new_pass2_input.clear()
        self._show_account_msg("success", "Password updated successfully!")

    def _refresh_avatar_preview(self):
        initial = self.username[0].upper() if self.username else "U"
        pix = make_rounded_pixmap(
            self.avatar_path,
            72,
            72,
            radius=36,
            theme_name=self.current_theme,
            fallback_text=initial,
        )
        self.avatar_preview.setText("")
        self.avatar_preview.setPixmap(pix)
        self.avatar_preview.repaint()
        QApplication.processEvents()

    def _update_theme_buttons(self):
        self.dark_btn.setProperty("active", self.current_theme == "dark")
        self.light_btn.setProperty("active", self.current_theme == "light")
        for btn in (self.dark_btn, self.light_btn):
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    def select_theme(self, theme_name):
        self.current_theme = theme_name
        self.on_theme_change(theme_name)
        self._update_theme_buttons()
        self._refresh_avatar_preview()

    def choose_avatar(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select Profile Photo",
            get_pictures_dir(),
            "Images (*.png *.jpg *.jpeg *.webp *.bmp *.gif)",
        )
        if not file_path:
            return
        if QPixmap(file_path).isNull():
            self.general_status.setStyleSheet(get_banner_style("error", self.current_theme))
            self.general_status.setText("Failed to load profile photo.")
            self.general_status.show()
            return
        saved = save_image_copy(file_path)
        self.avatar_path = saved
        self.on_avatar_change(saved)
        self._refresh_avatar_preview()
        self.general_status.setStyleSheet(get_banner_style("success", self.current_theme))
        self.general_status.setText("Profile photo updated!")
        self.general_status.show()
        self.general_status.repaint()

    def remove_avatar(self):
        self.avatar_path = None
        self.on_avatar_change(None)
        self._refresh_avatar_preview()
        self.general_status.setStyleSheet(get_banner_style("success", self.current_theme))
        self.general_status.setText("Profile photo removed.")
        self.general_status.show()
