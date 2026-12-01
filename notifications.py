from time import monotonic

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QApplication,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from theme import THEMES, format_quantity, get_banner_style
from updater import (
    UpdateDownloadWorker,
    UpdateInfo,
    get_current_version,
    launch_restart,
)


class NotificationBellButton(QPushButton):
    """Circular header button with a crisp vector bell icon and unread count badge."""

    def __init__(self, theme_name="dark", parent=None):
        super().__init__(parent)
        self.setObjectName("NotificationButton")
        self.setToolTip("Notifications")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._theme_name = theme_name
        self._unread_count = 0
        self._has_update = False

    def set_theme(self, theme_name):
        self._theme_name = theme_name
        self.update()

    def set_badge_state(self, unread_count, has_update=False):
        self._unread_count = max(0, int(unread_count))
        self._has_update = bool(has_update)
        if self._unread_count > 0:
            self.setToolTip(f"Notifications ({self._unread_count} unread)")
        elif self._has_update:
            self.setToolTip("Notifications (Update available)")
        else:
            self.setToolTip("Notifications")
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        t = THEMES.get(self._theme_name, THEMES["dark"])
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        cx = self.width() / 2.0
        cy = self.height() / 2.0

        icon_color = QColor(t["text"] if (self._unread_count > 0 or self._has_update) else t["text_secondary"])
        pen = QPen(icon_color, 1.8)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)

        # Bell dome & flare
        bell_path = QPainterPath()
        bell_path.moveTo(cx - 5.5, cy - 1.5)
        bell_path.cubicTo(
            cx - 5.5, cy - 6.8,
            cx - 3.2, cy - 8.2,
            cx, cy - 8.2,
        )
        bell_path.cubicTo(
            cx + 3.2, cy - 8.2,
            cx + 5.5, cy - 6.8,
            cx + 5.5, cy - 1.5,
        )
        bell_path.cubicTo(
            cx + 5.5, cy + 2.2,
            cx + 7.2, cy + 3.6,
            cx + 7.6, cy + 4.4,
        )
        bell_path.lineTo(cx - 7.6, cy + 4.4)
        bell_path.cubicTo(
            cx - 7.2, cy + 3.6,
            cx - 5.5, cy + 2.2,
            cx - 5.5, cy - 1.5,
        )
        painter.drawPath(bell_path)

        # Top loop
        painter.drawLine(QPointF(cx, cy - 9.8), QPointF(cx, cy - 8.2))

        # Clapper arc at bottom
        clapper = QPainterPath()
        clapper.moveTo(cx - 2.2, cy + 5.6)
        clapper.quadTo(cx, cy + 8.6, cx + 2.2, cy + 5.6)
        painter.drawPath(clapper)

        # Unread count badge (or subtle dot if update exists)
        if self._unread_count > 0:
            badge_text = "9+" if self._unread_count > 9 else str(self._unread_count)
            badge_w = 18.0 if len(badge_text) > 1 else 16.0
            badge_h = 16.0
            bx = self.width() - badge_w - 1.5
            by = 1.5

            badge_color = QColor("#e11d48") if not self._has_update else QColor(t["accent"])
            painter.setPen(QPen(QColor(t["surface"]), 1.5))
            painter.setBrush(badge_color)
            painter.drawRoundedRect(QRectF(bx, by, badge_w, badge_h), badge_h / 2.0, badge_h / 2.0)

            painter.setPen(QColor("#ffffff"))
            font = QFont()
            font.setPixelSize(9)
            font.setBold(True)
            painter.setFont(font)
            painter.drawText(QRectF(bx, by, badge_w, badge_h), Qt.AlignmentFlag.AlignCenter, badge_text)
        elif self._has_update:
            painter.setPen(QPen(QColor(t["surface"]), 1.5))
            painter.setBrush(QColor(t["accent"]))
            painter.drawEllipse(QRectF(self.width() - 11.5, 3.0, 8.5, 8.5))

        painter.end()


class NotificationPopover(QFrame):
    """In-app notification center dropdown displaying GitHub updates and low-stock alerts."""

    def __init__(
        self,
        parent=None,
        on_install_update=None,
        on_dismiss_update=None,
        on_view_product=None,
        on_restock_product=None,
        on_mark_all_read=None,
    ):
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setFixedWidth(380)

        self.on_install_update = on_install_update
        self.on_dismiss_update = on_dismiss_update
        self.on_view_product = on_view_product
        self.on_restock_product = on_restock_product
        self.on_mark_all_read = on_mark_all_read
        self.last_hide_time = 0.0

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        self.card = QFrame()
        self.card.setObjectName("NotificationPopover")
        outer.addWidget(self.card)

        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(10)

        # Header
        header_row = QHBoxLayout()
        header_row.setSpacing(8)

        title = QLabel("Notifications")
        title.setObjectName("ProductName")
        title.setStyleSheet("font-size: 16px;")

        self.count_pill = QLabel("0")
        self.count_pill.setObjectName("CategoryBadge")
        self.count_pill.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

        self.mark_read_btn = QPushButton("Mark all read")
        self.mark_read_btn.setObjectName("LinkButton")
        self.mark_read_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mark_read_btn.clicked.connect(self._handle_mark_all_read)

        header_row.addWidget(title)
        header_row.addWidget(self.count_pill)
        header_row.addStretch()
        header_row.addWidget(self.mark_read_btn)
        card_layout.addLayout(header_row)

        div1 = QFrame()
        div1.setObjectName("NotificationDivider")
        card_layout.addWidget(div1)

        # Scrollable items area
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setMaximumHeight(340)
        self.scroll.setMinimumHeight(110)

        self.items_container = QWidget()
        self.items_container.setStyleSheet("background: transparent;")
        self.items_layout = QVBoxLayout(self.items_container)
        self.items_layout.setContentsMargins(0, 0, 4, 0)
        self.items_layout.setSpacing(8)
        self.scroll.setWidget(self.items_container)
        card_layout.addWidget(self.scroll)

    def _handle_mark_all_read(self):
        if self.on_mark_all_read:
            self.on_mark_all_read()

    def hideEvent(self, event):
        self.last_hide_time = monotonic()
        super().hideEvent(event)

    def _clear_items(self):
        while self.items_layout.count():
            item = self.items_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

    def populate(
        self,
        update_info,
        update_unread,
        low_stock_items,
        unread_low_keys,
        unread_total,
    ):
        self._clear_items()

        total_items = (1 if update_info else 0) + len(low_stock_items)
        self.count_pill.setText(str(total_items))
        self.count_pill.setVisible(total_items > 0)
        self.mark_read_btn.setVisible(unread_total > 0)

        if update_info is not None:
            self.items_layout.addWidget(self._build_update_card(update_info, update_unread))

        for product in low_stock_items:
            key = (product["id"], "out" if product["quantity"] <= 0 else "low")
            self.items_layout.addWidget(
                self._build_low_stock_card(product, key in unread_low_keys)
            )

        if total_items == 0:
            empty_wrap = QWidget()
            empty_wrap.setStyleSheet("background: transparent;")
            el = QVBoxLayout(empty_wrap)
            el.setContentsMargins(8, 22, 8, 22)
            el.setSpacing(4)
            msg = QLabel("You're all caught up!")
            msg.setObjectName("ProductName")
            msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sub = QLabel("No pending updates or low stock alerts.")
            sub.setObjectName("Subtitle")
            sub.setAlignment(Qt.AlignmentFlag.AlignCenter)
            sub.setWordWrap(True)
            el.addWidget(msg)
            el.addWidget(sub)
            self.items_layout.addWidget(empty_wrap)

        self.items_layout.addStretch()

        # Fit scroll height cleanly to content up to max 340px
        self.items_container.adjustSize()
        desired_h = min(340, max(110, self.items_container.sizeHint().height() + 12))
        self.scroll.setFixedHeight(desired_h)
        self.adjustSize()

    def _build_update_card(self, info: UpdateInfo, is_unread: bool):
        card = QFrame()
        card.setObjectName("NotificationItemUpdate")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(6)
        badge = QLabel("UPDATE AVAILABLE")
        badge.setObjectName("NotifBadgeUpdate")
        badge.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

        ver_lbl = QLabel(f"v{get_current_version()} → v{info.version}")
        ver_lbl.setObjectName("Subtitle")
        ver_lbl.setStyleSheet("font-size: 11px; font-weight: 600;")

        top.addWidget(badge)
        top.addWidget(ver_lbl)
        top.addStretch()
        if is_unread:
            dot = QLabel("●")
            dot.setStyleSheet("color: #6366f1; font-size: 10px; background: transparent;")
            top.addWidget(dot)

        title = QLabel(info.title or f"StockVault v{info.version}")
        title.setObjectName("ProductName")
        title.setStyleSheet("font-size: 14px;")
        title.setWordWrap(True)

        notes_preview = (info.release_notes or "A new GitHub release is ready to install.").strip()
        if len(notes_preview) > 130:
            notes_preview = notes_preview[:127].rstrip() + "..."
        desc = QLabel(notes_preview)
        desc.setObjectName("Subtitle")
        desc.setStyleSheet("font-size: 12px;")
        desc.setWordWrap(True)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)

        install_btn = QPushButton("Install & Restart")
        install_btn.setObjectName("SmallPrimaryButton")
        install_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        install_btn.clicked.connect(self._trigger_install)

        later_btn = QPushButton("Later")
        later_btn.setObjectName("SmallSecondaryButton")
        later_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        later_btn.clicked.connect(self._trigger_dismiss)

        btn_row.addWidget(install_btn)
        btn_row.addWidget(later_btn)
        btn_row.addStretch()

        layout.addLayout(top)
        layout.addWidget(title)
        layout.addWidget(desc)
        layout.addLayout(btn_row)
        return card

    def _build_low_stock_card(self, product: dict, is_unread: bool):
        is_out = product["quantity"] <= 0
        card = QFrame()
        card.setObjectName("NotificationItemDanger" if is_out else "NotificationItemWarn")
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 9, 12, 9)
        layout.setSpacing(5)

        top = QHBoxLayout()
        top.setSpacing(6)

        badge = QLabel("OUT OF STOCK" if is_out else "LOW STOCK")
        badge.setObjectName("NotifBadgeDanger" if is_out else "NotifBadgeWarn")
        badge.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

        cat_lbl = QLabel(product["category"])
        cat_lbl.setObjectName("Subtitle")
        cat_lbl.setStyleSheet("font-size: 11px;")

        top.addWidget(badge)
        top.addWidget(cat_lbl)
        top.addStretch()
        if is_unread:
            dot = QLabel("●")
            dot_color = "#fb7185" if is_out else "#fbbf24"
            dot.setStyleSheet(f"color: {dot_color}; font-size: 10px; background: transparent;")
            top.addWidget(dot)

        name_lbl = QLabel(product["name"])
        name_lbl.setObjectName("ProductName")
        name_lbl.setStyleSheet("font-size: 13px;")
        name_lbl.setWordWrap(True)

        qty_txt = format_quantity(product["quantity"], product["unit"])
        msg_txt = (
            f"Stock depleted ({qty_txt}). Restock needed."
            if is_out
            else f"Only {qty_txt} left in inventory."
        )
        msg_lbl = QLabel(msg_txt)
        msg_lbl.setObjectName("Subtitle")
        msg_lbl.setStyleSheet("font-size: 12px;")

        btn_row = QHBoxLayout()
        btn_row.setSpacing(6)

        view_btn = QPushButton("View")
        view_btn.setObjectName("SmallSecondaryButton")
        view_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        view_btn.clicked.connect(lambda _, p=product: self._trigger_view_product(p))

        restock_btn = QPushButton("Restock")
        restock_btn.setObjectName("SmallPrimaryButton")
        restock_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        restock_btn.clicked.connect(lambda _, p=product: self._trigger_restock_product(p))

        btn_row.addWidget(view_btn)
        btn_row.addWidget(restock_btn)
        btn_row.addStretch()

        layout.addLayout(top)
        layout.addWidget(name_lbl)
        layout.addWidget(msg_lbl)
        layout.addLayout(btn_row)
        return card

    def _trigger_install(self):
        self.hide()
        if self.on_install_update:
            self.on_install_update()

    def _trigger_dismiss(self):
        if self.on_dismiss_update:
            self.on_dismiss_update()

    def _trigger_view_product(self, product):
        self.hide()
        if self.on_view_product:
            self.on_view_product(product)

    def _trigger_restock_product(self, product):
        self.hide()
        if self.on_restock_product:
            self.on_restock_product(product)


class InAppToast(QFrame):
    """Non-intrusive in-app toast banner floating inside the main window."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("InAppToast")
        self.setFixedWidth(340)
        self._action_callback = None

        self._auto_hide_timer = QTimer(self)
        self._auto_hide_timer.setSingleShot(True)
        self._auto_hide_timer.timeout.connect(self.hide)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 12, 12)
        layout.setSpacing(6)

        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        self.badge_lbl = QLabel("UPDATE")
        self.badge_lbl.setObjectName("NotifBadgeUpdate")
        self.badge_lbl.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)

        self.title_lbl = QLabel()
        self.title_lbl.setObjectName("ProductName")
        self.title_lbl.setStyleSheet("font-size: 13px;")

        close_btn = QPushButton("×")
        close_btn.setObjectName("ToastCloseBtn")
        close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        close_btn.clicked.connect(self.hide)

        top_row.addWidget(self.badge_lbl)
        top_row.addWidget(self.title_lbl, 1)
        top_row.addWidget(close_btn)

        self.body_lbl = QLabel()
        self.body_lbl.setObjectName("Subtitle")
        self.body_lbl.setStyleSheet("font-size: 12px;")
        self.body_lbl.setWordWrap(True)

        action_row = QHBoxLayout()
        action_row.setSpacing(8)

        self.action_btn = QPushButton("Install Update")
        self.action_btn.setObjectName("SmallPrimaryButton")
        self.action_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.action_btn.clicked.connect(self._on_action_clicked)

        dismiss_btn = QPushButton("Dismiss")
        dismiss_btn.setObjectName("SmallSecondaryButton")
        dismiss_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        dismiss_btn.clicked.connect(self.hide)

        action_row.addWidget(self.action_btn)
        action_row.addWidget(dismiss_btn)
        action_row.addStretch()

        layout.addLayout(top_row)
        layout.addWidget(self.body_lbl)
        layout.addLayout(action_row)
        self.hide()

    def _on_action_clicked(self):
        cb = self._action_callback
        self.hide()
        if cb:
            cb()

    def show_toast(
        self,
        title,
        message,
        kind="update",
        badge_text="UPDATE",
        action_text="Install Update",
        on_action=None,
        auto_hide_ms=0,
    ):
        self._auto_hide_timer.stop()
        self._action_callback = on_action
        self.setProperty("kind", kind)
        self.style().unpolish(self)
        self.style().polish(self)

        if kind == "danger":
            self.badge_lbl.setObjectName("NotifBadgeDanger")
        elif kind == "warn":
            self.badge_lbl.setObjectName("NotifBadgeWarn")
        else:
            self.badge_lbl.setObjectName("NotifBadgeUpdate")
        self.badge_lbl.style().unpolish(self.badge_lbl)
        self.badge_lbl.style().polish(self.badge_lbl)

        self.badge_lbl.setText(badge_text)
        self.title_lbl.setText(title)
        self.body_lbl.setText(message)
        if action_text and on_action:
            self.action_btn.setText(action_text)
            self.action_btn.show()
        else:
            self.action_btn.hide()

        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        if auto_hide_ms > 0:
            self._auto_hide_timer.start(auto_hide_ms)

    def reposition(self):
        parent = self.parentWidget()
        if not parent:
            return
        margin_right = 20
        top_offset = 74
        x = max(12, parent.width() - self.width() - margin_right)
        self.move(x, top_offset)


class UpdateDialog(QDialog):
    """Confirmation and live installation dialog for applying a GitHub update."""

    def __init__(self, update_info: UpdateInfo, theme_name="dark", parent=None):
        super().__init__(parent)
        self.update_info = update_info
        self.theme_name = theme_name
        self.worker = None
        self.installing = False

        self.setWindowTitle(f"Update {update_info.title}")
        self.setFixedWidth(480)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 22, 24, 22)
        layout.setSpacing(12)

        badge = QLabel("GITHUB UPDATE")
        badge.setObjectName("NotifBadgeUpdate")
        badge.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        layout.addWidget(badge)

        title = QLabel(f"Install StockVault v{update_info.version}?")
        title.setObjectName("Title")
        title.setStyleSheet("font-size: 20px;")
        layout.addWidget(title)

        ver_sub = QLabel(
            f"Current version: v{get_current_version()}   →   New version: v{update_info.version}"
        )
        ver_sub.setObjectName("Subtitle")
        ver_sub.setStyleSheet("font-size: 13px; font-weight: 600;")
        layout.addWidget(ver_sub)

        notes_lbl = QLabel("Release Notes")
        notes_lbl.setObjectName("FieldLabel")
        layout.addWidget(notes_lbl)

        self.notes_box = QTextEdit()
        self.notes_box.setObjectName("ReleaseNotesBox")
        self.notes_box.setReadOnly(True)
        self.notes_box.setFixedHeight(140)
        self.notes_box.setPlainText(
            update_info.release_notes or "No release notes provided for this version."
        )
        layout.addWidget(self.notes_box)

        safety_note = QLabel(
            "Your database (market.db) and saved images will be preserved. "
            "StockVault will restart automatically once the update finishes."
        )
        safety_note.setObjectName("Subtitle")
        safety_note.setWordWrap(True)
        layout.addWidget(safety_note)

        self.status_banner = QLabel()
        self.status_banner.setWordWrap(True)
        self.status_banner.hide()
        layout.addWidget(self.status_banner)

        self.progress_lbl = QLabel()
        self.progress_lbl.setObjectName("FieldLabel")
        self.progress_lbl.hide()
        layout.addWidget(self.progress_lbl)

        self.progress_bar = QProgressBar()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.hide()
        layout.addWidget(self.progress_bar)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)

        self.cancel_btn = QPushButton("Cancel")
        self.cancel_btn.setObjectName("SecondaryButton")
        self.cancel_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.cancel_btn.clicked.connect(self._handle_cancel)

        self.install_btn = QPushButton("Download & Install")
        self.install_btn.setObjectName("PrimaryButton")
        self.install_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.install_btn.clicked.connect(self._start_install)

        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.install_btn)
        layout.addLayout(btn_row)

    def _start_install(self):
        if self.installing:
            return
        self.installing = True
        self.status_banner.hide()
        self.install_btn.setEnabled(False)
        self.install_btn.setText("Installing...")
        self.progress_lbl.setText("Starting download...")
        self.progress_lbl.show()
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.show()

        self.worker = UpdateDownloadWorker(self.update_info, parent=self)
        self.worker.progress.connect(self._on_progress)
        self.worker.ready_to_restart.connect(self._on_ready_to_restart)
        self.worker.failed.connect(self._on_failed)
        self.worker.start()

    def _on_progress(self, percent, status_text):
        self.progress_lbl.setText(status_text)
        if percent < 0:
            self.progress_bar.setRange(0, 0)
        else:
            if self.progress_bar.maximum() == 0:
                self.progress_bar.setRange(0, 100)
            self.progress_bar.setValue(percent)

    def _on_ready_to_restart(self, restart_spec):
        self.cancel_btn.setEnabled(False)
        self.status_banner.setStyleSheet(get_banner_style("success", self.theme_name))
        self.status_banner.setText("Update applied! Restarting StockVault...")
        self.status_banner.show()
        QApplication.processEvents()
        try:
            launch_restart(restart_spec)
        except Exception as exc:
            self._on_failed(f"Update installed, but automatic restart failed: {exc}")
            return
        QTimer.singleShot(350, self._quit_for_restart)

    def _quit_for_restart(self):
        self.accept()
        app = QApplication.instance()
        if app:
            app.quit()

    def _on_failed(self, error_msg):
        self.installing = False
        self.install_btn.setEnabled(True)
        self.install_btn.setText("Retry Install")
        self.cancel_btn.setEnabled(True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.hide()
        self.progress_lbl.hide()
        self.status_banner.setStyleSheet(get_banner_style("error", self.theme_name))
        self.status_banner.setText(error_msg)
        self.status_banner.show()

    def _handle_cancel(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.cancel_btn.setEnabled(False)
            self.progress_lbl.setText("Cancelling download...")
            return
        self.reject()

    def closeEvent(self, event):
        if self.worker and self.worker.isRunning():
            self.worker.cancel()
            self.worker.wait(1500)
        super().closeEvent(event)
